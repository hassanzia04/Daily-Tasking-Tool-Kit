"""Department membership over time.

Every driver and vehicle has a history of department assignments (start_date
blank = since before tracking began, end_date blank = current). Reports ask
"who was in an operations department on these dates", so moving a truck to a
documents-only department never changes past months.
"""
from datetime import date as date_type, timedelta

from django.db import transaction
from django.db.models import Q
from rest_framework import serializers


def _assignment_model(asset_or_kind):
    from apps.fleet.models import Vehicle, VehicleDepartmentAssignment
    from apps.drivers.models import DriverDepartmentAssignment
    if asset_or_kind == 'vehicle' or isinstance(asset_or_kind, Vehicle):
        return VehicleDepartmentAssignment, 'vehicle'
    return DriverDepartmentAssignment, 'driver'


def _covering(queryset, start, end):
    return queryset.filter(
        Q(start_date__isnull=True) | Q(start_date__lte=end)
    ).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=start)
    )


def _operational_rows(kind, start, end, department_ids=None):
    """department_ids: None = every department; otherwise only those (a user's scope)."""
    model, field = _assignment_model(kind)
    rows = model.objects.filter(department__logs_operations=True)
    if department_ids is not None:
        rows = rows.filter(department_id__in=department_ids)
    return _covering(rows, start, end), field


def operational_ids(kind, start, end=None, department_ids=None):
    """Ids of vehicles/drivers in an operations department at any point in [start, end]."""
    rows, field = _operational_rows(kind, start, end or start, department_ids)
    return set(rows.values_list(f'{field}_id', flat=True))


def operational_vehicle_ids(start, end=None, department_ids=None):
    return operational_ids('vehicle', start, end, department_ids)


def operational_driver_ids(start, end=None, department_ids=None):
    return operational_ids('driver', start, end, department_ids)


def operational_days(kind, start, end, department_ids=None):
    """{asset_id: set of dates in [start, end] it spent in an operations department}."""
    rows, field = _operational_rows(kind, start, end, department_ids)
    days = {}
    for r in rows.values(f'{field}_id', 'start_date', 'end_date'):
        first = max(r['start_date'] or start, start)
        last = min(r['end_date'] or end, end)
        member = days.setdefault(r[f'{field}_id'], set())
        while first <= last:
            member.add(first)
            first += timedelta(days=1)
    return days


def department_on(asset, on_date):
    model, field = _assignment_model(asset)
    row = _covering(model.objects.filter(**{field: asset}), on_date, on_date) \
        .select_related('department').first()
    return row.department if row else None


def serializer_user(serializer):
    request = serializer.context.get('request')
    return request.user if request else None


def ensure_operational(asset, on_date, field_name, user=None):
    """Serializer guard: documents-only drivers/vehicles never enter operations,
    and a user restricted to some departments only logs records for theirs."""
    if asset is None or on_date is None:
        return
    if asset.retired_on and on_date >= asset.retired_on:
        label = getattr(asset, 'reg_no', None) or asset.full_name
        raise serializers.ValidationError({
            field_name: f'{label} was retired on {asset.retired_on:%d/%m/%Y}.'})
    department = department_on(asset, on_date)
    if user is not None:
        from .access import scoped_department_ids
        ids = scoped_department_ids(user)
        if ids is not None and (department is None or department.id not in ids):
            label = getattr(asset, 'reg_no', None) or asset.full_name
            # Don't name the other department — the user has no access to it
            raise serializers.ValidationError({
                field_name: f'{label} is not in your departments on {on_date}.'})
    if department is None or not department.logs_operations:
        label = getattr(asset, 'reg_no', None) or asset.full_name
        where = f'belongs to {department.name}, which' if department else 'is not in a department that'
        raise serializers.ValidationError({
            field_name: f'{label} {where} is tracked for documents only on {on_date}.'
        })


def _operations_after(asset, on_date):
    """Operational records on/after on_date that would be orphaned by moving the
    asset to a documents-only department. Returns a reason string or None."""
    from apps.operations.models import Trip, Maintenance, DriverAttendance
    from apps.fleet.models import Vehicle, TruckTrailerPairing
    from apps.drivers.models import DriverLeave, DriverProjectAssignment

    trip_overlap = (
        Q(date__gte=on_date) | Q(offloading_date__gte=on_date) |
        Q(offloading_date__isnull=True, status__in=['loading', 'enroute'])
    )
    if isinstance(asset, Vehicle):
        if Trip.objects.filter(Q(truck=asset) | Q(trailer=asset)).filter(trip_overlap).exists():
            return 'it has trips on or after this date'
        if Maintenance.objects.filter(vehicle=asset).filter(
                Q(fix_date__isnull=True) | Q(fix_date__gte=on_date)).exists():
            return 'it has maintenance open on or after this date'
        if TruckTrailerPairing.objects.filter(
                Q(truck=asset) | Q(trailer=asset), unpaired_date__isnull=True).exists():
            return 'it has an active truck-trailer pairing — unpair it first'
        return None

    # Idle days (or no entry, which counts as idle) can move with the driver —
    # anything else is work or absence that belongs to the old department.
    trip = Trip.objects.filter(driver=asset).filter(trip_overlap).order_by('date').first()
    if trip:
        return f'the driver has a trip on {trip.date:%d/%m/%Y}'
    attendance = (DriverAttendance.objects.filter(driver=asset, date__gte=on_date)
                  .exclude(status='idle').order_by('date').first())
    if attendance:
        return (f'the driver is marked {attendance.get_status_display()} '
                f'on {attendance.date:%d/%m/%Y} — only idle days can move')
    leave = DriverLeave.objects.filter(driver=asset, end_date__gte=on_date).order_by('start_date').first()
    if leave:
        return f'the driver has leave from {leave.start_date:%d/%m/%Y} to {leave.end_date:%d/%m/%Y}'
    if DriverProjectAssignment.objects.filter(driver=asset, end_date__isnull=True).exists():
        return 'the driver has an active project assignment — close it first'
    return None


def _clear_idle_attendance(asset, on_date, remarks):
    """A driver moving to a documents-only department may only have idle days
    from the transfer date on (checked above). Those rows would sit in a
    department no report reads, so remove them and note it on the transfer."""
    from apps.drivers.models import Driver
    from apps.operations.models import DriverAttendance
    if not isinstance(asset, Driver):
        return remarks
    rows = DriverAttendance.objects.filter(driver=asset, date__gte=on_date, status='idle')
    dates = sorted(rows.values_list('date', flat=True))
    if not dates:
        return remarks
    rows.delete()
    span = f'{dates[0]:%d/%m/%Y}' + (f' to {dates[-1]:%d/%m/%Y}' if len(dates) > 1 else '')
    note = f'Removed {len(dates)} idle attendance entr{"y" if len(dates) == 1 else "ies"} ({span}).'
    return f"{remarks.rstrip(' .')}. {note}" if remarks.strip() else note


@transaction.atomic
def transfer_department(asset, department, on_date, user=None, remarks=''):
    model, field = _assignment_model(asset)
    label = getattr(asset, 'reg_no', None) or asset.full_name

    if asset.retired_on:
        raise serializers.ValidationError(
            {'department': f'{label} is retired — reinstate it before moving it.'})
    if department.id == asset.department_id:
        raise serializers.ValidationError(
            {'department': f'{label} is already in {department.name}.'})
    if on_date > date_type.today():
        raise serializers.ValidationError(
            {'date': 'Transfer date cannot be in the future.'})

    current = model.objects.select_for_update().filter(
        **{field: asset}, end_date__isnull=True).first()
    if current and current.start_date and on_date <= current.start_date:
        raise serializers.ValidationError({
            'date': f'{label} joined {current.department.name} on '
                    f'{current.start_date}; the transfer must be after that.'
        })

    if not department.logs_operations:
        reason = _operations_after(asset, on_date)
        if reason:
            raise serializers.ValidationError({
                'date': f'{label} cannot move to {department.name} from {on_date}: {reason}.'
            })
        remarks = _clear_idle_attendance(asset, on_date, remarks)

    if current:
        current.end_date = on_date - timedelta(days=1)
        current.save(update_fields=['end_date'])
    model.objects.create(**{
        field: asset, 'department': department, 'start_date': on_date,
        'transferred_by': user, 'remarks': remarks,
    })
    asset.department = department
    asset.save()
    return asset


# ── Retiring ──────────────────────────────────────────────────────────────────
# A sold, scrapped or departed driver/vehicle keeps every record. Retiring closes
# its department membership the day before the retirement date, so reports,
# dropdowns, compliance and plans stop counting it from then on — earlier dates
# are untouched. Admins only (see the retire/reinstate actions).

@transaction.atomic
def retire_asset(asset, on_date, user=None, reason=''):
    model, field = _assignment_model(asset)
    label = getattr(asset, 'reg_no', None) or asset.full_name
    asset = type(asset).objects.select_for_update().get(pk=asset.pk)
    if asset.retired_on:
        raise serializers.ValidationError(
            {'date': f'{label} was already retired on {asset.retired_on:%d/%m/%Y}.'})
    if on_date > date_type.today():
        raise serializers.ValidationError({'date': 'Retirement date cannot be in the future.'})
    current = model.objects.select_for_update().filter(**{field: asset}, end_date__isnull=True).first()
    if current and current.start_date and on_date <= current.start_date:
        raise serializers.ValidationError({
            'date': f'{label} joined {current.department.name} on '
                    f'{current.start_date:%d/%m/%Y}; retire it after that.'})
    reason_blocking = _operations_after(asset, on_date)
    if reason_blocking:
        raise serializers.ValidationError(
            {'date': f'{label} cannot be retired from {on_date:%d/%m/%Y}: {reason_blocking}.'})

    reason = _clear_idle_attendance(asset, on_date, (reason or '').strip())
    if current:
        current.end_date = on_date - timedelta(days=1)
        current.save(update_fields=['end_date'])
    asset.retired_on, asset.retired_reason, asset.retired_by = on_date, reason[:255], user
    asset.save(update_fields=['retired_on', 'retired_reason', 'retired_by', 'updated_at'])
    return asset


@transaction.atomic
def reinstate_asset(asset, on_date, user=None):
    """Undo a retirement: back in its last department from on_date."""
    model, field = _assignment_model(asset)
    label = getattr(asset, 'reg_no', None) or asset.full_name
    asset = type(asset).objects.select_for_update().get(pk=asset.pk)
    if not asset.retired_on:
        raise serializers.ValidationError({'date': f'{label} is not retired.'})
    if on_date > date_type.today():
        raise serializers.ValidationError({'date': 'Reinstatement date cannot be in the future.'})
    if on_date < asset.retired_on:
        raise serializers.ValidationError({
            'date': f'{label} was retired on {asset.retired_on:%d/%m/%Y}; '
                    f'reinstate it from that date or later.'})
    note = f'Reinstated — retired on {asset.retired_on:%d/%m/%Y}'
    note += f' ({asset.retired_reason})' if asset.retired_reason else ''
    model.objects.create(**{
        field: asset, 'department_id': asset.department_id, 'start_date': on_date,
        'transferred_by': user, 'remarks': note[:500],
    })
    asset.retired_on, asset.retired_reason, asset.retired_by = None, '', None
    asset.save(update_fields=['retired_on', 'retired_reason', 'retired_by', 'updated_at'])
    return asset
