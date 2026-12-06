from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.access import can_edit, is_workshop, scoped_department_ids, user_workshop_id
from apps.core.models import Department
from apps.core.permissions import PreventiveAccess, RoleWriteAccess
from apps.fleet.models import VehicleMake
from apps.operations.models import Workshop

from .excel import build_workbook
from .importer import import_sheet
from .models import (
    OdometerReading, OneOffJob, OneOffJobStatus, PreventiveSettings, ServicePlan,
    ServiceRecord, TelematicsUnit, TruckSettings,
)
from .plan import build_plan, pm_trucks, sort_rows
from .serializers import (
    JobStatusInput, OdometerReadingSerializer, OneOffJobSerializer,
    PreventiveSettingsSerializer, ServicePlanSerializer, ServiceRecordSerializer,
    TruckSettingsInput,
)
from .telematics import configured_providers


class PlanWriteAccess(BasePermission):
    """Service entries, readings and job ticks: HOD, Operations and Outsourced
    Maintenance write; Management reads."""
    message = 'Your role has read-only access.'

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or can_edit(request.user)


# Day-to-day plan work — Outsourced Maintenance users included
PLAN_PERMISSIONS = [IsAuthenticated, PreventiveAccess, PlanWriteAccess]
# Rules, jobs, settings, imports — HOD and Operations (RoleWriteAccess shuts out workshop users)
CONFIG_PERMISSIONS = [IsAuthenticated, PreventiveAccess, RoleWriteAccess]


def _plan_trucks(request):
    trucks = pm_trucks(request.user)
    params = request.query_params
    if params.get('department'):
        trucks = trucks.filter(department_id=params['department'])
    if params.get('workshop'):
        trucks = trucks.filter(pm_settings__workshop_id=params['workshop'])
    if params.get('search'):
        trucks = trucks.filter(reg_no__icontains=params['search'].strip())
    return trucks


def _plan_data(request):
    today = timezone.localdate()
    data = build_plan(_plan_trucks(request), today)
    statuses = [s for s in request.query_params.get('status', '').split(',') if s]
    rows = data['trucks']
    if statuses:
        rows = [r for r in rows if r['status'] in statuses]
    data['trucks'] = sort_rows(rows)
    return data, today


class PlanView(APIView):
    """Every truck in the plan with its estimated km, next service and history."""
    permission_classes = PLAN_PERMISSIONS

    def get(self, request):
        data, today = _plan_data(request)
        user = request.user
        departments = Department.objects.filter(preventive_maintenance=True, is_active=True)
        ids = scoped_department_ids(user)
        if ids is not None:
            departments = departments.filter(id__in=ids)
        cfg = PreventiveSettings.get()
        can_configure = can_edit(user) and not is_workshop(user)
        # Outsourced workshops never learn which other workshops we use
        workshops = Workshop.objects.all()
        if is_workshop(user):
            workshops = workshops.filter(id=user_workshop_id(user))
        data.update({
            'today': today,
            'departments': [{'id': d.id, 'name': d.name} for d in departments],
            'workshops': [{'id': w.id, 'name': w.name} for w in workshops],
            'can_configure': can_configure,
            'last_sync_at': cfg.last_sync_at,
            'last_sync_error': cfg.last_sync_error if can_configure else '',
        })
        return Response(data)


class PlanExportView(APIView):
    permission_classes = PLAN_PERMISSIONS

    def get(self, request):
        data, today = _plan_data(request)
        content = build_workbook(data, today)
        response = HttpResponse(
            content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="Maintenance Plan {today:%d.%m.%Y}.xlsx"'
        return response


class ServiceRecordViewSet(viewsets.ModelViewSet):
    serializer_class = ServiceRecordSerializer
    permission_classes = PLAN_PERMISSIONS

    def get_queryset(self):
        qs = ServiceRecord.objects.filter(vehicle__in=pm_trucks(self.request.user)) \
            .select_related('vehicle', 'workshop', 'created_by', 'updated_by')
        if self.request.query_params.get('vehicle'):
            qs = qs.filter(vehicle_id=self.request.query_params['vehicle'])
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class OdometerReadingViewSet(viewsets.ModelViewSet):
    serializer_class = OdometerReadingSerializer
    permission_classes = PLAN_PERMISSIONS
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        qs = OdometerReading.objects.filter(vehicle__in=pm_trucks(self.request.user)) \
            .select_related('vehicle', 'entered_by')
        if self.request.query_params.get('vehicle'):
            qs = qs.filter(vehicle_id=self.request.query_params['vehicle'])
        return qs

    def perform_create(self, serializer):
        serializer.save(entered_by=self.request.user)


def _truck_for(request, pk, in_url=False):
    truck = pm_trucks(request.user).filter(pk=pk).first()
    if truck is None:
        if in_url:
            raise NotFound()          # someone else's truck doesn't exist for this user
        raise ValidationError({'vehicle': 'This truck is not in your preventive maintenance plan.'})
    return truck


class TruckSettingsView(APIView):
    """PATCH workshop / comments / IVMS use for one truck. Outsourced Maintenance
    users may only change the comments."""
    permission_classes = PLAN_PERMISSIONS

    def patch(self, request, pk):
        truck = _truck_for(request, pk, in_url=True)
        ser = TruckSettingsInput(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        if is_workshop(request.user) and set(data) - {'comments'}:
            raise PermissionDenied('You can only change the comments.')
        settings, _ = TruckSettings.objects.get_or_create(vehicle=truck)
        if 'workshop' in data:
            workshop_id = data['workshop']
            if workshop_id and not Workshop.objects.filter(id=workshop_id).exists():
                raise ValidationError({'workshop': 'Unknown workshop.'})
            settings.workshop_id = workshop_id
        if 'comments' in data:
            settings.comments = data['comments']
        if 'use_telematics' in data:
            settings.use_telematics = data['use_telematics']
        settings.updated_by = request.user
        settings.save()
        return Response({'id': truck.id, 'workshop': settings.workshop_id,
                         'comments': settings.comments, 'use_telematics': settings.use_telematics})


class AssignWorkshopView(APIView):
    """Assign many trucks to one workshop (or none) at once."""
    permission_classes = CONFIG_PERMISSIONS

    def post(self, request):
        ids = request.data.get('vehicles') or []
        workshop_id = request.data.get('workshop') or None
        if workshop_id and not Workshop.objects.filter(id=workshop_id).exists():
            raise ValidationError({'workshop': 'Unknown workshop.'})
        trucks = list(pm_trucks(request.user).filter(id__in=ids))
        if not trucks:
            raise ValidationError({'vehicles': 'Select at least one truck.'})
        for truck in trucks:
            settings, _ = TruckSettings.objects.get_or_create(vehicle=truck)
            settings.workshop_id = workshop_id
            settings.updated_by = request.user
            settings.save()
        return Response({'updated': len(trucks)})


class JobStatusView(APIView):
    """Tick a one-off job done (or back to pending) for a truck."""
    permission_classes = PLAN_PERMISSIONS

    def post(self, request):
        ser = JobStatusInput(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        truck = _truck_for(request, data['vehicle'])
        status_obj, _ = OneOffJobStatus.objects.update_or_create(
            job=data['job'], vehicle=truck,
            defaults={
                'done': data['done'],
                'done_date': (data.get('done_date') or timezone.localdate()) if data['done'] else None,
                'remarks': data.get('remarks', ''),
                'updated_by': request.user,
            })
        return Response({'job': status_obj.job_id, 'vehicle': truck.id, 'done': status_obj.done,
                         'done_date': status_obj.done_date, 'remarks': status_obj.remarks})


class ServicePlanViewSet(viewsets.ModelViewSet):
    serializer_class = ServicePlanSerializer
    permission_classes = CONFIG_PERMISSIONS
    pagination_class = None

    def get_queryset(self):
        return ServicePlan.objects.select_related('make').prefetch_related('tasks')


class OneOffJobViewSet(viewsets.ModelViewSet):
    serializer_class = OneOffJobSerializer
    permission_classes = CONFIG_PERMISSIONS
    pagination_class = None
    queryset = OneOffJob.objects.all()


class SettingsView(APIView):
    """Plan settings, IVMS refresh status and which trucks are linked to a unit."""
    permission_classes = CONFIG_PERMISSIONS

    def _data(self, request):
        cfg = PreventiveSettings.get()
        trucks = pm_trucks(request.user)
        units = TelematicsUnit.objects.filter(vehicle__in=trucks).select_related('vehicle')
        linked = {u.vehicle_id for u in units}
        data = PreventiveSettingsSerializer(cfg).data
        if scoped_department_ids(request.user) is not None:
            # IVMS vehicles that matched no truck may belong to any department
            data['last_sync_unmatched'] = []
        return {
            **data,
            'providers': [p.name for p in configured_providers()],
            'units': [{
                'vehicle': u.vehicle_id, 'reg_no': u.vehicle.reg_no,
                'provider': u.get_provider_display(), 'name': u.external_name,
                'last_trip_at': u.last_trip_at,
            } for u in units.order_by('vehicle__reg_no')],
            'trucks_without_ivms': list(
                trucks.exclude(id__in=linked).order_by('reg_no').values_list('reg_no', flat=True)),
        }

    def get(self, request):
        return Response(self._data(request))

    def patch(self, request):
        ser = PreventiveSettingsSerializer(PreventiveSettings.get(), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(self._data(request))


class SyncNowView(APIView):
    """Ask the worker to refresh km from the IVMS within a minute."""
    permission_classes = CONFIG_PERMISSIONS

    def post(self, request):
        if not configured_providers():
            raise ValidationError({'error': 'No IVMS provider is configured (MIX_* or CUETRANS_* settings in .env).'})
        PreventiveSettings.get()
        PreventiveSettings.objects.filter(pk=1).update(sync_requested_at=timezone.now())
        return Response({'detail': 'Refresh requested — km update within a minute or two.'},
                        status=status.HTTP_202_ACCEPTED)


class ImportView(APIView):
    """Upload the tracking sheet. dry_run=true previews without saving."""
    permission_classes = CONFIG_PERMISSIONS
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        file = request.FILES.get('file')
        if file is None:
            raise ValidationError({'file': 'Choose the Excel file.'})
        if not file.name.lower().endswith(('.xlsx', '.xlsm')):
            raise ValidationError({'file': 'Upload an .xlsx file.'})
        dry_run = request.data.get('dry_run') in ('true', '1', True)
        try:
            summary = import_sheet(file, user=request.user, dry_run=dry_run)
        except ValueError as exc:
            raise ValidationError({'file': str(exc)})
        except Exception as exc:     # corrupt / not an Excel file
            raise ValidationError({'file': f'Could not read the sheet: {exc}'})
        return Response(summary)


class TruckMakesView(APIView):
    """Truck makes for the service plan form, with how many plan trucks each has."""
    permission_classes = CONFIG_PERMISSIONS

    def get(self, request):
        trucks = pm_trucks(request.user)
        makes = VehicleMake.objects.filter(vehicle_type='truck').annotate(
            plan_trucks=Count('vehicles', filter=Q(vehicles__in=trucks), distinct=True))
        return Response([{'id': m.id, 'name': m.name, 'plan_trucks': m.plan_trucks} for m in makes])

