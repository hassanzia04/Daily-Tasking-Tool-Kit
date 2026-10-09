"""Import the existing Services Tracking Sheet (Excel) as plan history.

Reads the header rows to find the columns, so the sheet can grow:
  Truck No. → truck (matched as letters+digits, so "5865 BK" = 5865BK)
  Current Reading <dd.mm.yyyy> → a manual reading on that date
  PLAN/COMMENTS → truck comments
  "1st Free Service", "20K Service" … with Date / KM (and task columns such as
  Hub-Greasing) under them → service entries
  any other single column (e.g. Cruise Control Deactivation) → a one-off job
Existing entries are never overwritten — the summary lists what was skipped.
"""
import re
from datetime import date, datetime

from django.db import transaction
from openpyxl import load_workbook

from apps.core.access import scope_queryset
from apps.documents.matching import normalize_plate
from apps.fleet.models import Vehicle

from .models import (
    FIRST_SERVICE, OdometerReading, OneOffJob, OneOffJobStatus, ServiceRecord,
    TruckSettings, milestone_label,
)
from .plan import PlanBook

DATE_IN_TEXT = re.compile(r'(\d{1,2})[./-](\d{1,2})[./-](\d{4})')
SERVICE_HEADER = re.compile(r'(\d+)\s*k\b', re.I)


def _text(value):
    return re.sub(r'\s+', ' ', str(value)).strip() if value is not None else ''


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    m = DATE_IN_TEXT.search(_text(value))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def parse_km(value):
    if isinstance(value, (int, float)):
        return int(value) if value > 0 else None
    digits = re.sub(r'[^\d.]', '', _text(value))
    try:
        km = int(float(digits)) if digits else None
    except ValueError:
        return None
    return km if km and km > 0 else None


def _service_milestone(title):
    low = title.lower()
    if 'free' in low or low.startswith('1st'):
        return FIRST_SERVICE
    m = SERVICE_HEADER.search(title)
    if m and 'service' in low:
        return int(m.group(1)) * 1000
    return None


def read_layout(ws):
    """Find the header rows and what each column holds."""
    header_row = None
    for row in ws.iter_rows(min_row=1, max_row=15):
        if any('truck' in _text(c.value).lower() for c in row):
            header_row = row[0].row
            break
    if header_row is None:
        raise ValueError('Could not find the header row (a column named "Truck No.").')

    # Group titles fill across their merged cells
    group = {c.column: _text(c.value) for c in ws[header_row]}
    for rng in ws.merged_cells.ranges:
        if rng.min_row == header_row:
            title = _text(ws.cell(row=header_row, column=rng.min_col).value)
            for col in range(rng.min_col, rng.max_col + 1):
                group[col] = title
    sub = {c.column: _text(c.value) for c in ws[header_row + 1]}

    layout = {'truck': None, 'reading': None, 'reading_date': None, 'comments': None,
              'services': {}, 'jobs': {}}
    for col in sorted(group):
        title, low = group[col], group[col].lower()
        if not title:
            continue
        milestone = _service_milestone(title)
        if 'truck' in low:
            layout['truck'] = col
        elif 'trailer' in low or low.startswith('sl') or low in ('s.no', 'sno', 'no', '#'):
            continue
        elif 'reading' in low:
            layout['reading'] = col
            layout['reading_date'] = parse_date(title)
        elif 'plan' in low or 'comment' in low:
            layout['comments'] = col
        elif milestone is not None:
            cols = layout['services'].setdefault(milestone, {'date': None, 'km': None, 'tasks': {}})
            s = sub.get(col, '').lower()
            if s == 'date':
                cols['date'] = col
            elif s in ('km', 'kms', 'reading'):
                cols['km'] = col
            elif s:
                cols['tasks'][col] = sub[col]
        else:
            layout['jobs'][col] = title
    if layout['truck'] is None:
        raise ValueError('No "Truck No." column found.')
    return layout, header_row + 2


def _task_name(raw, plan):
    """Sheet task header → the plan's task name when it looks like the same task
    ("Hub-Gressing" → "Hub Greasing")."""
    clean = _text(raw.replace('-', ' ')).title()
    if plan:
        for task in plan.tasks.all():
            if task.name.lower()[:3] == clean.lower()[:3]:
                return task.name
    return clean


def import_sheet(file, user=None, dry_run=False):
    wb = load_workbook(file, data_only=True)
    ws = wb.active
    layout, first_row = read_layout(ws)
    # Only trucks in the importing user's departments — others count as not found
    candidates = Vehicle.objects.filter(type='truck').select_related('department', 'make')
    if user is not None:
        candidates = scope_queryset(candidates, user)
    trucks = {normalize_plate(v.reg_no): v for v in candidates}
    plans = PlanBook()
    summary = {
        'dry_run': dry_run, 'trucks': 0, 'services_created': 0, 'services_skipped': 0,
        'readings_created': 0, 'comments_set': 0, 'jobs_created': [], 'job_statuses_set': 0,
        'unmatched': [], 'not_in_plan': [], 'warnings': [],
    }

    with transaction.atomic():
        jobs = {}
        for col, name in layout['jobs'].items():
            job = OneOffJob.objects.filter(name__iexact=name).first()
            if job is None:
                job = OneOffJob.objects.create(name=name)
                summary['jobs_created'].append(name)
            jobs[col] = job

        for row in ws.iter_rows(min_row=first_row):
            cells = {c.column: c.value for c in row}
            reg = _text(cells.get(layout['truck']))
            if not reg:
                continue
            truck = trucks.get(normalize_plate(reg))
            if truck is None:
                summary['unmatched'].append(reg)
                continue
            summary['trucks'] += 1
            if not truck.department.preventive_maintenance:
                summary['not_in_plan'].append(truck.reg_no)
            plan = plans.for_vehicle(truck)
            _import_services(truck, cells, layout, plan, user, summary)
            _import_reading(truck, cells, layout, user, summary)
            _import_comments(truck, cells, layout, user, summary)
            for col, job in jobs.items():
                _import_job(truck, job, cells.get(col), user, summary)

        if dry_run:
            transaction.set_rollback(True)
    return summary


def _import_services(truck, cells, layout, plan, user, summary):
    existing = set(ServiceRecord.objects.filter(vehicle=truck).values_list('milestone_km', flat=True))
    for milestone, cols in sorted(layout['services'].items()):
        day = parse_date(cells.get(cols['date'])) if cols['date'] else None
        km = parse_km(cells.get(cols['km'])) if cols['km'] else None
        if day is None and km is None:
            continue
        label = milestone_label(milestone)
        if day is None or km is None:
            summary['warnings'].append(f'{truck.reg_no} {label}: has a '
                                       f'{"date" if day else "km"} but no {"km" if day else "date"} — skipped.')
            continue
        if milestone in existing:
            summary['services_skipped'] += 1
            continue
        tasks = [_task_name(name, plan) for col, name in cols['tasks'].items()
                 if _text(cells.get(col)).lower().startswith('done')]
        ServiceRecord.objects.create(
            vehicle=truck, milestone_km=milestone, service_date=day, odometer_km=km,
            tasks_done=tasks, remarks='Imported from the tracking sheet',
            created_by=user, updated_by=user)
        summary['services_created'] += 1


def _import_reading(truck, cells, layout, user, summary):
    if not layout['reading']:
        return
    km = parse_km(cells.get(layout['reading']))
    if km is None:
        return
    day = layout['reading_date'] or date.today()
    if OdometerReading.objects.filter(vehicle=truck, reading_date=day).exists():
        return
    higher = ServiceRecord.objects.filter(vehicle=truck, service_date__lte=day, odometer_km__gt=km).first()
    if higher:
        summary['warnings'].append(
            f'{truck.reg_no}: current reading {km:,} is below the {higher.label} km '
            f'({higher.odometer_km:,}) — reading skipped.')
        return
    OdometerReading.objects.create(vehicle=truck, reading_date=day, odometer_km=km,
                                   note='Imported from the tracking sheet', entered_by=user)
    summary['readings_created'] += 1


def _import_comments(truck, cells, layout, user, summary):
    if not layout['comments']:
        return
    text = _text(cells.get(layout['comments']))
    if not text:
        return
    settings, _ = TruckSettings.objects.get_or_create(vehicle=truck)
    if settings.comments:
        if settings.comments != text:
            summary['warnings'].append(f'{truck.reg_no}: already has comments — sheet comment not imported.')
        return
    settings.comments = text
    settings.updated_by = user
    settings.save()
    summary['comments_set'] += 1


def _import_job(truck, job, value, user, summary):
    text = _text(value)
    if not text:
        return
    if OneOffJobStatus.objects.filter(job=job, vehicle=truck).exists():
        return
    done = text.lower().startswith('done')
    OneOffJobStatus.objects.create(
        job=job, vehicle=truck, done=done,
        remarks='' if done or text.lower() == 'pending' else text[:255], updated_by=user)
    summary['job_statuses_set'] += 1
