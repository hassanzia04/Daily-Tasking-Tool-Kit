"""Where every driver was on a given day — shared by the daily report page and
the daily email so their numbers always agree.

Same order as the Daily Attendance report: on a trip → on annual leave →
unavailable (any attendance status other than idle) → otherwise idle. A driver
with no attendance entry counts as idle, so the four buckets add up to the total.
"""
from apps.drivers.models import Driver, DriverLeave

from .models import DriverAttendance


def driver_day_breakdown(report_date, op_driver_ids, driver_ids_on_trip):
    drivers = list(Driver.objects.filter(
        id__in=op_driver_ids, status__in=['active', 'on_leave']
    ).select_related('nationality'))
    leave_ids = set(DriverLeave.objects.filter(
        start_date__lte=report_date, end_date__gte=report_date,
    ).values_list('driver_id', flat=True))
    attendance = {
        a.driver_id: a for a in DriverAttendance.objects.filter(
            date=report_date, driver_id__in=[d.id for d in drivers])
    }

    groups = {'on_trip': [], 'annual_leave': [], 'unavailable': [], 'idle': []}
    for driver in drivers:
        att = attendance.get(driver.id)
        if driver.id in driver_ids_on_trip:
            key = 'on_trip'
        elif driver.id in leave_ids or (att and att.status == 'annual_leave'):
            key = 'annual_leave'
        elif att and att.status != 'idle':
            key = 'unavailable'
        else:
            key = 'idle'
        groups[key].append((driver, att))

    return {
        'total': len(drivers),
        'counts': {k: len(v) for k, v in groups.items()},
        'groups': groups,
        'unavailable_list': sorted(
            [{'name': d.full_name, 'status': a.get_status_display(), 'remarks': a.remarks}
             for d, a in groups['unavailable']],
            key=lambda u: u['name']),
        'by_category': {
            cat: {
                'total': sum(1 for d in drivers if d.nationality.category == cat),
                'on_trip': sum(1 for d, _ in groups['on_trip'] if d.nationality.category == cat),
                'idle': sum(1 for d, _ in groups['idle'] if d.nationality.category == cat),
            } for cat in ('local', 'expat')
        },
    }
