"""Upload → read → suggest → confirm.

process_source() runs in the worker (manage.py process_documents). It renders
page images, asks the AI reader what is on them, matches plates/civil IDs to
drivers and vehicles, and stores the result as editable suggestions.
confirm_document() turns one reviewed suggestion into a Document.
"""
import logging
import uuid
from datetime import date as date_type, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.core.access import scoped_department_ids
from apps.drivers.models import Driver
from apps.fleet.models import Vehicle

from . import pdfs
from .compliance import calculated_expiry, endorsement_expiry
from .matching import driver_index, match_driver, match_vehicles, vehicle_index
from .models import Document, DocumentEndorsement, DocumentType, SourceFile
from .reader import ReaderError, read_pages

log = logging.getLogger(__name__)


def page_image_name(source_id, page):
    return f'sources/pages/{source_id}/p{page:03d}.jpg'


def parse_date(value):
    try:
        return date_type.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _scoped(queryset, user):
    ids = scoped_department_ids(user)
    return queryset if ids is None else queryset.filter(department_id__in=ids)


# ── Processing ────────────────────────────────────────────────────────────────

def render_pages(source, overwrite=True):
    """Page images for review. overwrite=False keeps images already saved
    (the worker may be rendering the same upload at the same time)."""
    data = source.file.open('rb').read()
    pages = []
    for index in range(pdfs.page_count(data)):
        jpeg, width, height, blank = pdfs.page_preview(data, index)
        name = page_image_name(source.id, index + 1)
        if overwrite or not source.file.storage.exists(name):
            source.file.storage.delete(name)
            source.file.storage.save(name, ContentFile(jpeg))
        pages.append({'page': index + 1, 'width': width, 'height': height, 'blank': blank})
    return pages


def _page_jpeg(source, page):
    with source.file.storage.open(page_image_name(source.id, page), 'rb') as f:
        return f.read()


def _clean_part(part, page_total):
    page = int(part.get('page') or 0)
    if not 1 <= page <= page_total:
        return None
    box = [int(v) for v in (part.get('box') or [])]
    if len(box) != 4 or box[2] <= box[0] or box[3] <= box[1]:
        box = []
    else:
        box = [max(0, min(1000, v)) for v in box]
        if box == [0, 0, 1000, 1000]:
            box = []
    rotation = int(part.get('rotation') or 0)
    return {'page': page, 'box': box, 'rotation': rotation if rotation in (0, 90, 180, 270) else 0}


def build_suggestions(source, ai_documents):
    """AI output → editable suggestions with driver/vehicle matched (or not)."""
    types = list(DocumentType.objects.filter(is_active=True))
    by_name = {}
    for t in types:
        by_name.setdefault(t.name.lower(), []).append(t)

    def pick_type(name, kind):
        # "Mulkiya" exists for trucks and trailers — the matched vehicle decides
        candidates = by_name.get((name or '').strip().lower(), [])
        return next((t for t in candidates if t.applies_to == kind), candidates[0] if candidates else None)
    vehicles = vehicle_index(_scoped(Vehicle.objects.select_related('department'), source.uploaded_by))
    drivers = driver_index(_scoped(Driver.objects.all(), source.uploaded_by))
    current = {}
    for d in Document.objects.filter(is_current=True).values('id', 'document_type_id', 'driver_id', 'vehicle_id', 'expiry_date', 'number'):
        current[(d['document_type_id'], d['driver_id'], d['vehicle_id'])] = d

    suggestions = []
    for doc in ai_documents:
        doc_type = pick_type(doc.get('document_type'), 'driver' if doc.get('subject') == 'driver' else 'truck')
        parts = [p for p in (_clean_part(p, source.page_count) for p in doc.get('parts') or []) if p]
        endorsements = [{'name': (e.get('name') or '').strip(),
                         'expiry_date': str(parse_date(e.get('expiry_date')) or '')}
                        for e in doc.get('endorsements') or [] if (e.get('name') or '').strip()]
        issue = parse_date(doc.get('issue_date'))
        expiry = parse_date(doc.get('expiry_date'))
        expiry_source = 'printed' if expiry and doc.get('expiry_printed') else ('calculated' if expiry else '')
        if doc_type and doc_type.accepted_list():
            # Category cards: the expiry is the latest *accepted* category (e.g. DDP
            # Professional), never whatever single date the reader picked
            parsed_endorsements = [{**e, 'expiry_date': parse_date(e['expiry_date'])} for e in endorsements]
            expiry = endorsement_expiry(doc_type, parsed_endorsements)
            expiry_source = 'printed' if expiry else ''
        elif doc_type and not expiry:
            expiry = calculated_expiry(doc_type, issue)
            expiry_source = 'calculated' if expiry else ('none' if doc_type.expiry_rule == 'none' else '')

        base = {
            'state': 'pending',
            'document_type': doc_type.id if doc_type else None,
            'type_as_read': doc.get('document_type') or '',
            'title_as_printed': doc.get('title_as_printed') or '',
            'subject': doc.get('subject') if doc.get('subject') in ('driver', 'vehicle') else
                       ('driver' if doc_type and doc_type.applies_to == 'driver' else 'vehicle'),
            'number': (doc.get('number') or '').strip(),
            'issue_date': str(issue or ''),
            'expiry_date': str(expiry or ''),
            'expiry_source': expiry_source,
            'endorsements': endorsements,
            'parts': parts,
            'confidence': doc.get('confidence') or 'low',
            'notes': doc.get('notes') or '',
            'person_name': doc.get('person_name') or '',
        }

        targets = []
        if base['subject'] == 'vehicle':
            matches = match_vehicles(doc.get('plates') or [], vehicles)
            for plate, vehicle in matches or [({}, None)]:
                targets.append({'vehicle': vehicle.id if vehicle else None, 'driver': None,
                                'printed_ids': [plate.get('as_printed') or plate.get('latin') or ''],
                                'read_as': plate.get('latin') or '',
                                'asset_label': vehicle.reg_no if vehicle else '',
                                'asset_kind': vehicle.type if vehicle else ''})
        else:
            driver, printed = match_driver(doc.get('civil_ids') or [], drivers)
            targets.append({'driver': driver.id if driver else None, 'vehicle': None,
                            'printed_ids': printed, 'read_as': ', '.join(printed),
                            'asset_label': driver.full_name if driver else '',
                            'asset_kind': 'driver' if driver else ''})

        for target in targets:
            s = {'id': uuid.uuid4().hex[:12], **base, **target}
            if target['asset_kind'] and doc_type:
                variant = pick_type(doc_type.name, target['asset_kind'])
                s['document_type'] = variant.id if variant else s['document_type']
            existing = current.get((s['document_type'], s['driver'], s['vehicle'])) if s['document_type'] else None
            s['current_document'] = existing['id'] if existing else None
            s['current_expiry'] = str(existing['expiry_date'] or '') if existing else ''
            s['current_number'] = existing['number'] if existing else ''
            suggestions.append(s)
    return suggestions


def process_source(source):
    """Render, read and match one upload. Never raises for AI problems — the
    upload still goes to review so the team can file it by hand."""
    now = timezone.now()
    # Only if nobody opened it by hand since the worker claimed it
    if not SourceFile.objects.filter(pk=source.pk, status__in=['queued', 'processing']).update(
            status='processing', processing_started_at=now, error=''):
        return source
    source.status, source.processing_started_at, source.error = 'processing', now, ''
    try:
        pages = render_pages(source)
    except Exception as exc:
        log.exception('Rendering source %s failed', source.id)
        source.status, source.error = 'failed', f'Could not read this file: {exc}'
        source.processed_at = timezone.now()
        source.save(update_fields=['status', 'error', 'processed_at'])
        return source

    source.pages = pages
    source.page_count = len(pages)
    to_read = [p['page'] for p in pages if not p['blank']]
    documents, errors = [], []
    types = list(DocumentType.objects.filter(is_active=True))
    chunk = max(1, settings.DOCUMENT_AI_MAX_PAGES_PER_CALL)
    for start in range(0, len(to_read), chunk):
        batch = to_read[start:start + chunk]
        try:
            result, usage = read_pages([(n, _page_jpeg(source, n)) for n in batch], types)
        except ReaderError as exc:
            errors.append(str(exc))
            continue
        source.ai_model = usage['model']
        source.ai_input_tokens += usage['input']
        source.ai_output_tokens += usage['output']
        documents.extend(result.get('documents') or [])
        blank_pages = {p['page'] for p in result.get('pages') or [] if p.get('blank')}
        for p in source.pages:
            if p['page'] in blank_pages:
                p['blank'] = True

    with transaction.atomic():
        latest = SourceFile.objects.select_for_update().get(pk=source.pk)
        if latest.status != 'processing':
            # The team opened it by hand while the reader was busy — their work wins
            log.info('Source %s was opened by hand during reading; reader result dropped', source.id)
            return latest
        source.suggestions = build_suggestions(source, documents)
        source.error = ' '.join(dict.fromkeys(errors))
        source.status = 'review'
        source.processed_at = timezone.now()
        source.save()
    return source


MANUAL_NOTE = 'Not read by the AI reader — file each document by hand.'


def open_without_reading(source):
    """Send an upload straight to review with no reader suggestions, so work
    carries on when the AI reader or the worker is down. The pages are rendered
    here, in the request — no API call needed."""
    with transaction.atomic():
        source = SourceFile.objects.select_for_update().get(pk=source.pk)
        if source.status not in ('queued', 'processing'):
            return source, False
        try:
            pages = render_pages(source, overwrite=False)
        except Exception as exc:
            log.exception('Rendering source %s failed', source.id)
            source.status, source.error = 'failed', f'Could not read this file: {exc}'
            source.processed_at = timezone.now()
            source.save(update_fields=['status', 'error', 'processed_at'])
            return source, False
        source.pages, source.page_count = pages, len(pages)
        source.suggestions, source.error = [], MANUAL_NOTE
        source.status = 'review'
        source.processed_at = timezone.now()
        source.save()
    return source, True


def claim_next_source():
    """Worker: take the oldest queued upload (or one stuck in processing for 15+ min)."""
    stale = timezone.now() - timedelta(minutes=15)
    with transaction.atomic():
        source = (SourceFile.objects.select_for_update(skip_locked=True)
                  .filter(status='queued').order_by('created_at').first()
                  or SourceFile.objects.select_for_update(skip_locked=True)
                  .filter(status='processing', processing_started_at__lt=stale).first())
        if source:
            source.status = 'processing'
            source.processing_started_at = timezone.now()
            source.save(update_fields=['status', 'processing_started_at'])
    return source


# ── Confirming ────────────────────────────────────────────────────────────────

def _file_label(asset, doc_type, expiry):
    label = asset.reg_no if hasattr(asset, 'reg_no') else asset.full_name
    return pdfs.safe_filename(label, doc_type.name, f'exp-{expiry}' if expiry else None) + '.pdf'


@transaction.atomic
def save_document(*, doc_type, asset, user, pdf_bytes, number='', issue_date=None,
                  expiry_date=None, expiry_source='manual', endorsements=(), source=None,
                  parts=(), notes=''):
    """Create a Document and keep exactly one current document per asset + type.

    A newer (or same-expiry) document replaces the current one, which becomes
    history. An older one is filed straight into history.
    """
    if expiry_date is None:
        parsed = [{'name': e['name'], 'expiry_date': e.get('expiry_date')} for e in endorsements]
        expiry_date = endorsement_expiry(doc_type, parsed) or calculated_expiry(doc_type, issue_date)
        if expiry_date:
            expiry_source = 'printed' if doc_type.accepted_list() else 'calculated'
        else:
            expiry_source = 'none'

    is_driver = hasattr(asset, 'civil_id')
    field = 'driver' if is_driver else 'vehicle'
    current = (Document.objects.select_for_update()
               .filter(**{field: asset}, document_type=doc_type, is_current=True).first())
    newer = current is None or (expiry_date or date_type.max) >= (current.expiry_date or date_type.min)

    document = Document(
        document_type=doc_type, number=number, issue_date=issue_date,
        expiry_date=expiry_date, expiry_source=expiry_source, source=source,
        parts=list(parts), notes=notes, created_by=user, is_current=newer,
        **{field: asset},
    )
    document.file.save(_file_label(asset, doc_type, expiry_date), ContentFile(pdf_bytes), save=False)
    document.save()
    DocumentEndorsement.objects.bulk_create([
        DocumentEndorsement(document=document, name=e['name'], expiry_date=e.get('expiry_date'))
        for e in endorsements
    ])
    if newer and current:
        current.is_current = False
        current.superseded_by = document
        current.save(update_fields=['is_current', 'superseded_by', 'updated_at'])
    return document


def finish_if_done(source):
    if source.status == 'review' and source.suggestions and \
            all(s.get('state') in ('confirmed', 'skipped') for s in source.suggestions):
        source.status = 'completed'
        source.save(update_fields=['status'])
