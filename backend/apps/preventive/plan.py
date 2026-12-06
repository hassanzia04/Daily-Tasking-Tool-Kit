"""Where each truck stands in its service plan.

Current km = the latest dashboard km we know (a service entry or a manual
reading — the "anchor") + the km the IVMS logged since that day. The IVMS
odometer is only ever used as a difference between two of its own readings,
so its offset from the dashboard (often 5–10k km) never matters, and a new
anchor recalibrates the truck.
"""
from datetime import timedelta

from apps.core.access import is_workshop, scope_queryset, user_workshop_id
from apps.fleet.models import Vehicle

from .models import (
    FIRST_SERVICE, OdometerReading, OneOffJob, OneOffJobStatus, PreventiveSettings,
    ServicePlan, ServiceRecord, TelematicsReading, milestone_label,
)
from .telematics import DASHBOARD_ODOMETER_PROVIDERS

AVERAGE_OVER_DAYS = 30


def pm_trucks(user=None):
    """Trucks in the plan — department switched on — that this user may see.
    Outsourced Maintenance users only get the trucks assigned to their workshop."""
    trucks = Vehicle.objects.filter(
        type='truck',
        retired_on__isnull=True,
        department__preventive_maintenance=True,
        department__is_active=True,
    ).select_related('make', 'department', 'pm_settings__workshop', 'telematics_unit')
    if user is None:
        return trucks
    if is_workshop(user):
        workshop_id = user_workshop_id(user)
        return trucks.filter(pm_settings__workshop_id=workshop_id) if workshop_id else trucks.none()
    return scope_queryset(trucks, user)


class PlanBook:
    """Service plans by make, with the default plan as fallback."""

    def __init__(self):
        plans = list(ServicePlan.objects.select_related('make').prefetch_related('tasks'))
        self.by_make = {p.make_id: p for p in plans if p.make_id}
        self.default = next((p for p in plans if p.make_id is None), None)

    def for_vehicle(self, vehicle):
        return self.by_make.get(vehicle.make_id, self.default)


def _settings(vehicle):
    return getattr(vehicle, 'pm_settings', None)


def _unit(vehicle):
    unit = getattr(vehicle, 'telematics_unit', None)
    settings = _settings(vehicle)
    if unit is None or (settings is not None and not settings.use_telematics):
        return None
    return unit


def latest_anchor(services, readings):
    """Most recent dashboard km: {'kind', 'date', 'km', 'label'} or None."""
    candidates = [
        (s.service_date, s.updated_at, {'kind': 'service', 'date': s.service_date,
                                        'km': s.odometer_km, 'label': s.label})
        for s in services
    ] + [
        (r.reading_date, r.created_at, {'kind': 'reading', 'date': r.reading_date,
                                        'km': r.odometer_km, 'label': 'Manual reading'})
        for r in readings
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda c: (c[0], c[1]))[2]


def _ivms_reading_on(vehicle, unit, on_date):
    """IVMS odometer at the end of on_date (its last reading on or before it)."""
    return (TelematicsReading.objects
            .filter(vehicle=vehicle, provider=unit.provider, unit_id=unit.external_id,
                    reading_date__lte=on_date)
            .order_by('-reading_date').first())


def _ivms_latest(vehicle, unit):
    return (TelematicsReading.objects
            .filter(vehicle=vehicle, provider=unit.provider, unit_id=unit.external_id)
            .order_by('-reading_date').first())


def _direct_km(out, vehicle, unit, anchor, latest):
    """CueTrans-style units: the IVMS odometer is the current km.

    A manual reading still wins — km after it counts from it (km driven since,
    per the IVMS) — so a user can correct a unit that is off. A service or manual
    reading newer than the IVMS's last report is used as is. Returns True when
    `out` is filled in."""
    if anchor is not None and anchor['date'] > latest.reading_date:
        return False                      # caller uses the newer recorded km
    if anchor is not None and anchor['kind'] == 'reading':
        base = _ivms_reading_on(vehicle, unit, anchor['date'])
        if base is not None:
            return False                  # caller counts from the manual reading
    km = int(latest.odometer_km)
    if anchor is not None and km < anchor['km']:
        out.update(km=anchor['km'], as_of=anchor['date'], warning=(
            f"{unit.get_provider_display()} odometer ({km:,} km on {latest.reading_date:%d %b %Y}) is "
            f"below the last recorded km ({anchor['km']:,}) — check the unit, or enter a current reading."))
        return True
    out.update(km=km, as_of=latest.reading_date, ivms_direct=True,
               ivms_km_since=km - anchor['km'] if anchor is not None else None)
    return True


def estimate_km(vehicle, services, readings):
    """{'km', 'as_of', 'anchor', 'ivms_km_since', 'ivms_direct', 'ivms_provider', 'warning', 'avg_km_per_day'}"""
    anchor = latest_anchor(services, readings)
    unit = _unit(vehicle)
    out = {'km': None, 'as_of': None, 'anchor': anchor, 'ivms_km_since': None, 'ivms_direct': False,
           'ivms_provider': unit.get_provider_display() if unit else None,
           'warning': '', 'avg_km_per_day': None}
    latest = _ivms_latest(vehicle, unit) if unit else None

    if latest is not None:
        month_ago = _ivms_reading_on(vehicle, unit, latest.reading_date - timedelta(days=AVERAGE_OVER_DAYS))
        if month_ago is not None and latest.reading_date > month_ago.reading_date:
            days = (latest.reading_date - month_ago.reading_date).days
            driven = float(latest.odometer_km - month_ago.odometer_km)
            if driven >= 0:
                out['avg_km_per_day'] = round(driven / days)

    if latest is not None and unit.provider in DASHBOARD_ODOMETER_PROVIDERS:
        if _direct_km(out, vehicle, unit, anchor, latest):
            return out

    if anchor is None:
        if latest is not None:
            out.update(km=int(latest.odometer_km), as_of=latest.reading_date,
                       warning='No dashboard km recorded yet — this is the raw IVMS odometer, '
                               'which can differ from the dashboard. Enter a reading to calibrate.')
        return out

    out.update(km=anchor['km'], as_of=anchor['date'])
    if latest is None or latest.reading_date <= anchor['date']:
        return out
    base = _ivms_reading_on(vehicle, unit, anchor['date'])
    if base is None:
        out['warning'] = (f"IVMS history does not go back to {anchor['date']:%d %b %Y}, so km driven "
                          f"since then is not counted. Enter a current reading.")
        return out
    since = int(round(float(latest.odometer_km - base.odometer_km)))
    if since < 0:
        out['warning'] = ('The IVMS odometer went backwards (unit replaced or reset?). '
                          'Enter a current reading.')
        return out
    out.update(km=anchor['km'] + since, as_of=latest.reading_date, ivms_km_since=since)
    return out


def next_service(plan, done, current_km):
    """Next milestone not yet done (after the last one done), or None without a plan."""
    if plan is None or (not done and current_km is None):
        return None       # nothing known yet — a guess would mislead
    done_targets = [plan.target_km(m) for m in done]
    last_target = max(done_targets) if done_targets else None
    reach = max([current_km or 0] + done_targets) + (plan.interval_km or 0)
    for milestone in plan.milestones(reach):
        target = plan.target_km(milestone)
        if milestone in done:
            continue
        if last_target is not None:
            if target > last_target:
                return milestone
        elif target >= current_km:
            # No history: start from the next milestone ahead of the truck
            return milestone
    return None


def status_for(remaining_km, due_soon_km):
    if remaining_km is None:
        return 'unknown'
    if remaining_km < 0:
        return 'overdue'
    if remaining_km <= due_soon_km:
        return 'due_soon'
    return 'ok'


def _plan_data(plan):
    if plan is None:
        return None
    return {
        'id': plan.id,
        'name': plan.make.name if plan.make else 'Default',
        'first_service_km': plan.first_service_km,
        'interval_km': plan.interval_km,
        'tasks': [{'name': t.name, 'at_km': t.at_km, 'repeat': t.repeat} for t in plan.tasks.all()],
    }


def build_plan(trucks, today):
    """Rows for the plan screen and Excel export, plus the milestone columns."""
    trucks = list(trucks)
    ids = [t.id for t in trucks]
    cfg = PreventiveSettings.get()
    plans = PlanBook()

    services, readings = {}, {}
    for s in ServiceRecord.objects.filter(vehicle_id__in=ids).select_related('workshop'):
        services.setdefault(s.vehicle_id, []).append(s)
    for r in OdometerReading.objects.filter(vehicle_id__in=ids):
        readings.setdefault(r.vehicle_id, []).append(r)

    jobs = list(OneOffJob.objects.filter(is_active=True))
    job_status = {}
    for js in OneOffJobStatus.objects.filter(vehicle_id__in=ids, job__in=jobs):
        job_status.setdefault(js.vehicle_id, {})[js.job_id] = {
            'done': js.done, 'done_date': js.done_date, 'remarks': js.remarks}

    columns = set()
    task_columns = {}     # milestone_km → task names shown under it
    rows = []
    for truck in trucks:
        plan = plans.for_vehicle(truck)
        truck_services = services.get(truck.id, [])
        done = {s.milestone_km: s for s in truck_services}
        est = estimate_km(truck, truck_services, readings.get(truck.id, []))
        nxt = next_service(plan, done, est['km'])

        next_data = None
        remaining = None
        if nxt is not None:
            due_km = plan.target_km(nxt)
            remaining = due_km - est['km'] if est['km'] is not None else None
            projected = None
            if remaining is not None and remaining > 0 and est['avg_km_per_day']:
                projected = (est['as_of'] or today) + timedelta(days=round(remaining / est['avg_km_per_day']))
            next_data = {
                'milestone_km': nxt, 'label': milestone_label(nxt), 'due_km': due_km,
                'remaining_km': remaining, 'projected_date': projected,
                'tasks': [t.name for t in plan.tasks.all() if t.applies_to(nxt)],
            }
            columns.add(nxt)

        last = max(truck_services, key=lambda s: (plan.target_km(s.milestone_km) if plan else s.milestone_km,
                                                  s.service_date), default=None)
        for s in truck_services:
            columns.add(s.milestone_km)
            for name in s.tasks_done or []:
                task_columns.setdefault(s.milestone_km, [])
                if name not in task_columns[s.milestone_km]:
                    task_columns[s.milestone_km].append(name)

        settings = _settings(truck)
        unit = getattr(truck, 'telematics_unit', None)
        rows.append({
            'id': truck.id,
            'reg_no': truck.reg_no,
            'make': truck.make.name if truck.make_id else '',
            'department': truck.department.name,
            'department_id': truck.department_id,
            'workshop_id': settings.workshop_id if settings else None,
            'workshop_name': settings.workshop.name if settings and settings.workshop else None,
            'comments': settings.comments if settings else '',
            'use_telematics': settings.use_telematics if settings else True,
            'telematics': {
                'provider': unit.get_provider_display(), 'name': unit.external_name,
                'last_trip_at': unit.last_trip_at,
            } if unit else None,
            'plan': _plan_data(plan),
            'current_km': est['km'],
            'current_as_of': est['as_of'],
            'anchor': est['anchor'],
            'ivms_km_since': est['ivms_km_since'],
            'ivms_direct': est['ivms_direct'],
            'ivms_provider': est['ivms_provider'],
            'avg_km_per_day': est['avg_km_per_day'],
            'warning': est['warning'],
            'last_service': {
                'milestone_km': last.milestone_km, 'label': last.label,
                'date': last.service_date, 'km': last.odometer_km,
            } if last else None,
            'next_service': next_data,
            'status': 'no_plan' if plan is None else status_for(remaining, cfg.due_soon_km),
            'no_history': not truck_services,
            'services': {
                str(s.milestone_km): {
                    'id': s.id, 'date': s.service_date, 'km': s.odometer_km,
                    'workshop': s.workshop_id, 'workshop_name': s.workshop.name if s.workshop else None,
                    'tasks_done': s.tasks_done or [], 'remarks': s.remarks,
                } for s in truck_services
            },
            'jobs': {str(k): v for k, v in job_status.get(truck.id, {}).items()},
        })

    # Plan tasks show as columns under the milestones they belong to
    for plan in [p for p in list(plans.by_make.values()) + [plans.default] if p]:
        for milestone in columns:
            for task in plan.tasks.all():
                if task.applies_to(milestone):
                    names = task_columns.setdefault(milestone, [])
                    if task.name not in names:
                        names.append(task.name)

    ordered = sorted(columns)
    return {
        'due_soon_km': cfg.due_soon_km,
        'columns': [{'milestone_km': m, 'label': milestone_label(m),
                     'tasks': task_columns.get(m, [])} for m in ordered],
        'jobs': [{'id': j.id, 'name': j.name, 'description': j.description} for j in jobs],
        'trucks': rows,
    }


STATUS_ORDER = {'overdue': 0, 'due_soon': 1, 'ok': 2, 'unknown': 3, 'no_plan': 4}
STATUS_LABELS = {'overdue': 'Overdue', 'due_soon': 'Due soon', 'unknown': 'No km',
                 'no_plan': 'No plan', 'ok': 'OK'}


def sort_rows(rows):
    """Most urgent first, then fewest km to go."""
    def key(r):
        remaining = (r['next_service'] or {}).get('remaining_km')
        return (STATUS_ORDER.get(r['status'], 9), remaining if remaining is not None else 10**9, r['reg_no'])
    return sorted(rows, key=key)
