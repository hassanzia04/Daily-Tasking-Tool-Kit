import io
import zipfile
from datetime import date as date_type, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.permissions import IsAuthenticated

from apps.core.access import scoped_department_ids
from apps.core.models import Department
from apps.core.permissions import HODWriteAccess, NotWorkshop
from apps.drivers.models import Driver
from apps.fleet.models import Vehicle

from . import pdfs
from .compliance import asset_compliance
from .models import Document, DocumentType, SourceFile
from .serializers import (
    ComplianceOverrideSerializer, ConfirmInput, DocumentInput, DocumentSerializer,
    DocumentTypeSerializer, PartInput, SourceFileSerializer,
)
from .services import finish_if_done, open_without_reading, page_image_name, save_document


def pdf_response(data, filename, inline=False):
    response = HttpResponse(data, content_type='application/pdf')
    response['Content-Disposition'] = f'{"inline" if inline else "attachment"}; filename="{filename}"'
    return response


def _scope_documents(queryset, user):
    ids = scoped_department_ids(user)
    if ids is None:
        return queryset
    return queryset.filter(Q(driver__department_id__in=ids) | Q(vehicle__department_id__in=ids))


class DocumentTypeViewSet(viewsets.ModelViewSet):
    """Operations and HOD add/edit types (Management reads). "Blocks trips" and
    deleting stay with HOD — they decide what can stop a trip."""
    serializer_class = DocumentTypeSerializer

    def get_permissions(self):
        if self.action == 'destroy':
            return [IsAuthenticated(), HODWriteAccess()]
        return super().get_permissions()

    def perform_create(self, serializer):
        from apps.core.access import is_hod
        if not is_hod(self.request.user):
            serializer.validated_data['blocks_trips'] = False
        serializer.save()

    def perform_update(self, serializer):
        from apps.core.access import is_hod
        if 'blocks_trips' in serializer.validated_data and not is_hod(self.request.user)                 and serializer.validated_data['blocks_trips'] != serializer.instance.blocks_trips:
            raise ValidationError({'blocks_trips': 'Only HOD can change whether a document blocks trips.'})
        serializer.save()

    def get_queryset(self):
        queryset = DocumentType.objects.annotate(document_count=Count('documents'))
        if self.request.query_params.get('active_only'):
            queryset = queryset.filter(is_active=True)
        return queryset

    def destroy(self, request, *args, **kwargs):
        if self.get_object().documents.exists():
            return Response({'error': 'Documents are filed under this type — mark it inactive instead.'}, status=400)
        return super().destroy(request, *args, **kwargs)


class SourceFileViewSet(viewsets.ModelViewSet):
    """Inbox: uploads, their page images, and the review → confirm flow."""
    serializer_class = SourceFileSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ['get', 'post', 'patch', 'delete']

    def get_queryset(self):
        queryset = SourceFile.objects.select_related('uploaded_by')
        ids = scoped_department_ids(self.request.user)
        if ids is not None:
            queryset = queryset.filter(Q(department_id__in=ids) | Q(uploaded_by=self.request.user))
        status_param = self.request.query_params.get('status')
        if status_param == 'open':
            queryset = queryset.exclude(status='completed')
        elif status_param:
            queryset = queryset.filter(status=status_param)
        return queryset

    def create(self, request, *args, **kwargs):
        files = request.FILES.getlist('files')
        if not files:
            raise ValidationError({'files': 'Choose at least one PDF or photo.'})
        limit = settings.DOCUMENT_UPLOAD_MAX_MB * 1024 * 1024
        ids = scoped_department_ids(request.user)
        department = Department.objects.get(id=next(iter(ids))) if ids and len(ids) == 1 else None

        # "Skip the AI reader": straight to review, filed by hand
        skip_reader = str(request.data.get('read', 'true')).lower() in ('false', '0', 'no')
        created, errors = [], []
        for upload in files:
            if upload.size > limit:
                errors.append(f'{upload.name}: larger than {settings.DOCUMENT_UPLOAD_MAX_MB} MB.')
                continue
            try:
                data = pdfs.to_pdf_bytes(upload.read(), upload.content_type, upload.name)
            except pdfs.UnreadableFile as exc:
                errors.append(str(exc))
                continue
            name = upload.name if upload.name.lower().endswith('.pdf') else f'{upload.name}.pdf'
            source = SourceFile(original_name=upload.name, uploaded_by=request.user,
                                department=department, page_count=pdfs.page_count(data))
            if skip_reader:
                source.status = 'processing'   # keeps the worker off it while pages render
            source.file.save(pdfs.safe_filename(name), ContentFile(data), save=False)
            source.save()
            if skip_reader:
                source, _ = open_without_reading(source)
            created.append(source)
        return Response({'created': SourceFileSerializer(created, many=True).data, 'errors': errors},
                        status=status.HTTP_201_CREATED if created else status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, *args, **kwargs):
        # Only the editable suggestion drafts — saved as the user works through review
        source = self.get_object()
        suggestions = request.data.get('suggestions')
        if not isinstance(suggestions, list):
            raise ValidationError({'suggestions': 'Expected a list.'})
        locked = {s['id']: s for s in source.suggestions if s.get('state') == 'confirmed'}
        source.suggestions = [locked.get(s.get('id'), s) for s in suggestions] + \
            [s for sid, s in locked.items() if sid not in {x.get('id') for x in suggestions}]
        source.save(update_fields=['suggestions'])
        return Response(self.get_serializer(source).data)

    def destroy(self, request, *args, **kwargs):
        source = self.get_object()
        storage = source.file.storage
        for page in range(1, source.page_count + 1):
            storage.delete(page_image_name(source.id, page))
        source.file.delete(save=False)
        source.delete()
        return Response(status=204)

    @action(detail=True, methods=['get'], url_path=r'pages/(?P<page>\d+)')
    def page(self, request, pk=None, page=None):
        source = self.get_object()
        name = page_image_name(source.id, int(page))
        if not source.file.storage.exists(name):
            return Response({'error': 'Page image not ready.'}, status=404)
        return FileResponse(source.file.storage.open(name, 'rb'), content_type='image/jpeg')

    @action(detail=True, methods=['get'])
    def original(self, request, pk=None):
        source = self.get_object()
        return pdf_response(source.file.read(), pdfs.safe_filename(source.original_name), inline=True)

    @action(detail=True, methods=['post'])
    def reprocess(self, request, pk=None):
        source = self.get_object()
        if source.documents.exists():
            raise ValidationError({'error': 'Documents were already confirmed from this upload.'})
        source.status, source.suggestions, source.error = 'queued', [], ''
        source.save(update_fields=['status', 'suggestions', 'error'])
        return Response(self.get_serializer(source).data)

    @action(detail=True, methods=['post'])
    def manual(self, request, pk=None):
        """Review by hand: don't wait for the reader (API or worker down)."""
        source, opened = open_without_reading(self.get_object())
        if not opened and source.status == 'failed':
            raise ValidationError({'error': source.error or 'This file could not be opened.'})
        return Response(self.get_serializer(source).data)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated, NotWorkshop])
    def preview(self, request, pk=None):
        """The PDF a suggestion would produce — lets the user check crops before confirming."""
        source = self.get_object()
        ser = PartInput(data=request.data.get('parts') or [], many=True)
        ser.is_valid(raise_exception=True)
        parts = ser.validated_data
        if not parts:
            raise ValidationError({'parts': 'Pick at least one page.'})
        try:
            data = pdfs.extract_document(source.file.read(), parts)
        except ValueError as exc:
            raise ValidationError({'parts': str(exc)})
        return pdf_response(data, 'preview.pdf', inline=True)

    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        source = self.get_object()
        ser = ConfirmInput(data=request.data, context={'request': request})
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            pdf_bytes = pdfs.extract_document(source.file.read(), d['parts'])
        except ValueError as exc:
            raise ValidationError({'parts': str(exc)})
        document = save_document(
            doc_type=d['document_type'], asset=d['asset'], user=request.user, pdf_bytes=pdf_bytes,
            number=d['number'], issue_date=d.get('issue_date'), expiry_date=d.get('expiry_date'),
            expiry_source='printed', endorsements=d['endorsements'], source=source,
            parts=d['parts'], notes=d['notes'],
        )
        sid = d.get('suggestion_id')
        for s in source.suggestions:
            if s.get('id') == sid:
                s.update(state='confirmed', document=document.id)
        source.save(update_fields=['suggestions'])
        finish_if_done(source)
        return Response({
            'document': DocumentSerializer(document).data,
            'filed_as_history': not document.is_current,
            'source': self.get_serializer(source).data,
        }, status=201)

    @action(detail=True, methods=['post'])
    def skip(self, request, pk=None):
        source = self.get_object()
        ids = set(request.data.get('suggestion_ids') or [])
        for s in source.suggestions:
            if s.get('id') in ids and s.get('state') == 'pending':
                s['state'] = 'skipped'
        source.save(update_fields=['suggestions'])
        finish_if_done(source)
        return Response(self.get_serializer(source).data)


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ['get', 'post', 'patch', 'delete']

    def get_queryset(self):
        queryset = _scope_documents(Document.objects.select_related(
            'document_type', 'driver__department', 'vehicle__department', 'created_by', 'source',
        ).prefetch_related('endorsements'), self.request.user)
        p = self.request.query_params
        # Lists show current documents unless history is asked for; single
        # documents (downloads, edits) are reachable either way
        if self.action == 'list' and p.get('history') not in ('true', '1'):
            queryset = queryset.filter(is_current=True)
        for field in ('driver', 'vehicle', 'document_type', 'source'):
            if p.get(field):
                queryset = queryset.filter(**{f'{field}_id': p[field]})
        if p.get('department'):
            queryset = queryset.filter(Q(driver__department_id=p['department']) |
                                       Q(vehicle__department_id=p['department']))
        if p.get('applies_to'):
            queryset = queryset.filter(document_type__applies_to=p['applies_to'])
        if p.get('expiring_within'):
            queryset = queryset.filter(
                expiry_date__lte=date_type.today() + timedelta(days=int(p['expiring_within'])))
        return queryset.order_by('expiry_date', 'id')

    def create(self, request, *args, **kwargs):
        """Manual entry: a single document, no AI — also the fallback when the reader is down."""
        upload = request.FILES.get('file')
        if not upload:
            raise ValidationError({'file': 'Attach the document (PDF or photo).'})
        ser = DocumentInput(data=request.data, context={'request': request})
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            pdf_bytes = pdfs.to_pdf_bytes(upload.read(), upload.content_type, upload.name)
        except pdfs.UnreadableFile as exc:
            raise ValidationError({'file': str(exc)})
        sides = d['document_type'].sides
        if sides and sides > 1 and pdfs.page_count(pdf_bytes) < sides and not d['all_sides']:
            raise ValidationError({'file': (
                f'{d["document_type"].name} has {sides} sides but this file has one page. '
                f'Attach both sides, or tick "Both sides are on this page".')})
        document = save_document(
            doc_type=d['document_type'], asset=d['asset'], user=request.user, pdf_bytes=pdf_bytes,
            number=d['number'], issue_date=d.get('issue_date'), expiry_date=d.get('expiry_date'),
            expiry_source='manual', endorsements=d['endorsements'], notes=d['notes'],
        )
        return Response({'document': DocumentSerializer(document).data,
                         'filed_as_history': not document.is_current}, status=201)

    def perform_destroy(self, document):
        # Removing the current document (e.g. filed against the wrong truck)
        # brings back the one it replaced
        previous = Document.objects.filter(superseded_by=document).order_by('-expiry_date').first()
        was_current = document.is_current
        document.file.delete(save=False)
        document.delete()
        if was_current and previous:
            previous.is_current, previous.superseded_by = True, None
            previous.save(update_fields=['is_current', 'superseded_by', 'updated_at'])

    @action(detail=True, methods=['get'])
    def file(self, request, pk=None):
        document = self.get_object()
        return pdf_response(document.file.read(), document.file.name.rsplit('/', 1)[-1],
                            inline=request.query_params.get('inline') in ('true', '1'))

    # POST only to carry the id list — it is a download, so read-only roles may use it
    @action(detail=False, methods=['post'], permission_classes=[IsAuthenticated, NotWorkshop])
    def bundle(self, request):
        """Selected documents as one PDF (bookmarked) or a ZIP of separate files."""
        ids = request.data.get('ids') or []
        docs = list(_scope_documents(Document.objects.filter(id__in=ids), request.user)
                    .select_related('document_type', 'driver', 'vehicle')
                    .order_by('vehicle__reg_no', 'driver__full_name', 'document_type__sort_order'))
        if not docs:
            raise ValidationError({'ids': 'Select at least one document.'})
        if request.data.get('format') == 'zip':
            out = io.BytesIO()
            with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
                for d in docs:
                    zf.writestr(d.file.name.rsplit('/', 1)[-1], d.file.read())
            response = HttpResponse(out.getvalue(), content_type='application/zip')
            response['Content-Disposition'] = f'attachment; filename="documents-{date_type.today()}.zip"'
            return response
        merged = pdfs.merge([(f'{d.asset_label} — {d.document_type.name}', d.file.read()) for d in docs])
        return pdf_response(merged, f'documents-{date_type.today()}.pdf')


def _assets_from_params(request):
    def ids(name):
        return [int(x) for x in (request.query_params.get(name) or '').split(',') if x.strip().isdigit()]
    scope = scoped_department_ids(request.user)
    drivers = Driver.objects.select_related('department').filter(id__in=ids('drivers'))
    vehicles = Vehicle.objects.select_related('department').filter(id__in=ids('vehicles'))
    if scope is not None:
        drivers, vehicles = drivers.filter(department_id__in=scope), vehicles.filter(department_id__in=scope)
    return list(vehicles.order_by('type', 'reg_no')) + list(drivers.order_by('full_name'))


class AssetComplianceView(APIView):
    """Required documents and their status for drivers/vehicles (?drivers=1,2&vehicles=3)."""

    def get(self, request):
        types = list(DocumentType.objects.filter(is_active=True))
        result = []
        for asset in _assets_from_params(request):
            is_driver = hasattr(asset, 'civil_id')
            result.append({
                'kind': 'driver' if is_driver else asset.type,
                'id': asset.id,
                'label': asset.full_name if is_driver else asset.reg_no,
                'rows': [{
                    'document_type': r['type'].id,
                    'document_type_name': r['type'].name,
                    'opal_only': r['type'].opal_only,
                    'status': r['status'],
                    'document': DocumentSerializer(r['document']).data if r['document'] else None,
                } for r in asset_compliance(asset, types=types)],
            })
        return Response(result)


class CompliancePackView(APIView):
    """One PDF for a driver, vehicle, or truck + trailer: cover sheet, then each
    current document with a bookmark."""

    def get(self, request):
        assets = _assets_from_params(request)
        if not assets:
            raise ValidationError({'error': 'Choose at least one driver or vehicle.'})
        types = list(DocumentType.objects.filter(is_active=True))
        sections, entries = [], []
        for asset in assets:
            label = asset.full_name if hasattr(asset, 'civil_id') else f'{asset.reg_no} ({asset.get_type_display()})'
            rows = asset_compliance(asset, types=types)
            sections.append((label, [(r['type'].name, r['document'].number if r['document'] else '',
                                      r['document'].expiry_date if r['document'] else None, r['status'])
                                     for r in rows]))
            entries += [(f'{label} — {r["type"].name}', r['document'].file.read())
                        for r in rows if r['document']]
        title = 'Compliance Pack — ' + ', '.join(
            a.full_name if hasattr(a, 'civil_id') else a.reg_no for a in assets)
        merged = pdfs.merge([('Cover sheet', pdfs.cover_sheet(sections, title=title))] + entries)
        name = pdfs.safe_filename('Compliance-Pack', *[getattr(a, 'reg_no', None) or a.full_name for a in assets],
                                  str(date_type.today()))
        return pdf_response(merged, f'{name}.pdf')


class ComplianceDashboardView(APIView):
    """Drivers/vehicles × document types with each cell's status.

    ?kind=truck|trailer|driver (default truck)  ?department=<id>
    """

    def get(self, request):
        from .compliance import compliance_matrix, tracked_assets
        kind = request.query_params.get('kind', 'truck')
        if kind not in ('truck', 'trailer', 'driver'):
            raise ValidationError({'kind': 'Use truck, trailer or driver.'})
        scope = scoped_department_ids(request.user)
        dept = request.query_params.get('department')
        ids = scope
        if dept:
            dept = int(dept)
            if scope is not None and dept not in scope:
                raise ValidationError({'department': 'You do not have access to this department.'})
            ids = {dept}
        drivers, vehicles = tracked_assets(ids)
        if kind == 'driver':
            vehicles = vehicles.none()
        else:
            drivers, vehicles = drivers.none(), vehicles.filter(type=kind)
        types, rows = compliance_matrix(drivers, vehicles,
                                        types=DocumentType.objects.filter(is_active=True, applies_to=kind))

        summary = {'assets': len(rows), 'compliant': 0, 'expired': 0, 'expiring': 0, 'missing': 0}
        out = []
        for row in rows:
            a = row['asset']
            cells = {}
            for type_id, cell in row['cells'].items():
                d = cell['document']
                cells[type_id] = {
                    'status': cell['status'],
                    'document': d.id if d else None,
                    'number': d.number if d else '',
                    'expiry_date': d.expiry_date if d else None,
                }
                if cell['status'] in ('expired', 'invalid'):
                    summary['expired'] += 1
                elif cell['status'] == 'expiring':
                    summary['expiring'] += 1
                elif cell['status'] == 'missing':
                    summary['missing'] += 1
            if row['worst'] >= 2:
                summary['compliant'] += 1
            out.append({
                'id': a.id, 'kind': row['kind'],
                'label': a.full_name if row['kind'] == 'driver' else a.reg_no,
                'department': a.department.name, 'department_id': a.department_id,
                'opal': bool(a.opal_certified or a.department.opal_only),
                'worst': row['worst'], 'cells': cells,
            })
            # Owner/Driver details only for departments that have them turned on
            if row['kind'] != 'driver':
                shown = a.department.owner_details
                out[-1].update({
                    'owner_details': shown,
                    'owner_name': a.owner_name if shown else '',
                    'owner_phone': a.owner_phone if shown else '',
                })
        # Show the Owner/Driver columns when any department on screen uses them
        owner_departments = Department.objects.filter(owner_details=True, is_active=True)
        if ids is not None:
            owner_departments = owner_departments.filter(id__in=ids)
        return Response({
            'types': [{'id': t.id, 'name': t.name, 'opal_only': t.opal_only, 'mandatory': t.mandatory}
                      for t in types],
            'rows': out,
            'summary': summary,
            'owner_details': kind != 'driver' and owner_departments.exists(),
        })


class ExpiryDigestView(APIView):
    """GET: the department's digest as HTML (preview). POST: send it now (HOD)."""

    def _department(self, request):
        from apps.core.access import in_scope
        try:
            dept = Department.objects.get(id=request.query_params.get('department') or request.data.get('department'))
        except (Department.DoesNotExist, ValueError, TypeError):
            raise ValidationError({'department': 'Choose a department.'})
        if not in_scope(request.user, dept):
            raise ValidationError({'department': 'You do not have access to this department.'})
        return dept

    def get(self, request):
        from . import digest
        dept = self._department(request)
        data = digest.collect(dept)
        return HttpResponse(digest.build_html(dept, data), content_type='text/html; charset=utf-8')

    def post(self, request):
        from apps.core.access import is_hod
        from . import digest
        if not is_hod(request.user):
            return Response({'error': 'Only HOD can send the digest.'}, status=403)
        dept = self._department(request)
        if not dept.recipient_list():
            raise ValidationError({'error': f'{dept.name} has no expiry alert recipients — add them under Masters → Departments.'})
        try:
            sent, recipients, data = digest.send(dept, only_if_needed=False)
        except Exception as exc:
            return Response({'error': f'Email failed: {exc}'}, status=502)
        return Response({'detail': f'Sent to {len(recipients)} recipient(s).', 'recipients': recipients,
                         'counts': data['counts']})


class ComplianceSettingsView(APIView):
    """Trip document check: off | warn | block. Everyone reads; HOD changes it."""

    def get(self, request):
        from .models import ComplianceSettings
        s = ComplianceSettings.get()
        return Response({'trip_check': s.trip_check, 'updated_at': s.updated_at,
                         'updated_by': s.updated_by.username if s.updated_by else None})

    def patch(self, request):
        from apps.core.access import is_hod
        from .models import ComplianceSettings, TRIP_CHECK_CHOICES
        if not is_hod(request.user):
            return Response({'error': 'Only HOD can change the trip check.'}, status=403)
        value = request.data.get('trip_check')
        if value not in dict(TRIP_CHECK_CHOICES):
            raise ValidationError({'trip_check': 'Use off, warn or block.'})
        s = ComplianceSettings.get()
        s.trip_check, s.updated_by = value, request.user
        s.save()
        return self.get(request)


class ComplianceOverrideViewSet(viewsets.ModelViewSet):
    """Per-trip overrides. Operations request one for a blocked trip; HOD approves
    or rejects. An approved override lets exactly one matching trip through."""
    serializer_class = ComplianceOverrideSerializer
    http_method_names = ['get', 'post', 'delete']

    def get_permissions(self):
        from apps.core.permissions import OPERATIONS_PERMISSIONS
        return [p() for p in OPERATIONS_PERMISSIONS]

    def get_queryset(self):
        from .models import ComplianceOverride
        from apps.core.scoping import Scope
        qs = Scope(self.request.user).overrides(ComplianceOverride.objects.select_related(
            'driver', 'truck', 'trailer', 'project', 'requested_by', 'decided_by', 'trip'))
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        return qs

    def perform_create(self, serializer):
        from apps.core.departments import ensure_operational
        from . import trip_check
        d = serializer.validated_data
        if d.get('trailer') and d['trailer'].type != 'trailer':
            raise ValidationError({'trailer': 'Choose a trailer.'})
        for field in ('truck', 'trailer', 'driver'):
            ensure_operational(d.get(field), d['date'], field, self.request.user)
        issues = trip_check.trip_issues(d['date'], d['driver'], d['truck'], d.get('trailer'), d.get('project'))
        if not issues:
            raise ValidationError({'error': 'Nothing to override — the documents for this trip are in order.'})
        pending = serializer.Meta.model.objects.filter(
            date=d['date'], driver=d['driver'], truck=d['truck'], trailer=d.get('trailer'),
            status__in=['pending', 'approved'])
        if pending.exists():
            raise ValidationError({'error': f'An override for this trip is already {pending.first().get_status_display().lower()}.'})
        serializer.save(requested_by=self.request.user, issues=issues)

    def destroy(self, request, *args, **kwargs):
        override = self.get_object()
        if override.status != 'pending' or (override.requested_by != request.user and not _hod(request)):
            return Response({'error': 'Only a pending request can be withdrawn, by its requester or HOD.'}, status=400)
        override.delete()
        return Response(status=204)

    def _decide(self, request, status_value):
        from django.utils import timezone
        if not _hod(request):
            return Response({'error': 'Only HOD can decide overrides.'}, status=403)
        override = self.get_object()
        if override.status != 'pending':
            raise ValidationError({'error': f'This request is already {override.get_status_display().lower()}.'})
        note = str(request.data.get('note') or '').strip()
        if status_value == 'rejected' and not note:
            raise ValidationError({'note': 'Give a reason for rejecting.'})
        override.status, override.decision_note = status_value, note
        override.decided_by, override.decided_at = request.user, timezone.now()
        override.save()
        return Response(self.get_serializer(override).data)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        return self._decide(request, 'approved')

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        return self._decide(request, 'rejected')


def _hod(request):
    from apps.core.access import is_hod
    return is_hod(request.user)
