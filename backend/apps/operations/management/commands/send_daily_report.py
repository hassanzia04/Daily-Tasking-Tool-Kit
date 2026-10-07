from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.conf import settings
from django.db.models import Sum, Count, Q, F, ExpressionWrapper, DecimalField
from django.db.models.functions import Coalesce

from apps.operations.models import Trip, SubcontractorTrip, Maintenance
from apps.fleet.models import Vehicle
from apps.core.departments import operational_vehicle_ids, operational_driver_ids
from apps.operations.driver_status import driver_day_breakdown

EFFECTIVE_REVENUE = ExpressionWrapper(
    F('revenue') * F('count'), output_field=DecimalField())
EFFECTIVE_KMS = ExpressionWrapper(
    F('route__estimated_distance') * F('count'), output_field=DecimalField())


def _vor_ids_on_date(vehicle_type, report_date):
    return set(
        Maintenance.objects.filter(
            vehicle__type=vehicle_type,
            vor_date__lte=report_date,
        ).filter(
            Q(fix_date__isnull=True) | Q(fix_date__gte=report_date)
        ).values_list('vehicle_id', flat=True)
    )


def build_report_data(report_date):
    mtd_start = report_date.replace(day=1)

    # Trips offloaded today — used for revenue, KMs, delivered counts
    trips_offloaded = Trip.objects.filter(
        offloading_date=report_date, status='delivery')
    delivery_agg = trips_offloaded.aggregate(
        revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')),
        kms=Coalesce(Sum(EFFECTIVE_KMS), Decimal('0')),
        delivered=Coalesce(Sum('count'), 0),
    )

    # All active trips for today: same-day + carry-forward loading/enroute + delivered today
    active_trips = Trip.objects.filter(
        Q(date=report_date) |
        (Q(date__lt=report_date) & Q(status__in=['loading', 'enroute'])) |
        Q(offloading_date=report_date, status='delivery')
    )

    subcon_trips = SubcontractorTrip.objects.filter(date=report_date)
    sc_offloaded = SubcontractorTrip.objects.filter(
        offloading_date=report_date, status='delivery')
    subcon_revenue = sc_offloaded.aggregate(revenue=Coalesce(
        Sum(EFFECTIVE_REVENUE), Decimal('0')))['revenue']
    subcon_delivered = sc_offloaded.aggregate(
        delivered=Coalesce(Sum('count'), 0))['delivered']

    # Active subcon trips: same-day + carry-forward + delivered today
    active_subcon = SubcontractorTrip.objects.filter(
        Q(date=report_date) |
        (Q(date__lt=report_date) & Q(status__in=['loading', 'enroute'])) |
        Q(offloading_date=report_date, status='delivery')
    )

    amls_revenue = delivery_agg['revenue']
    amls_kms = delivery_agg['kms']
    amls_trucks_on_trip = active_trips.values('truck_id').distinct().count()
    subcon_on_trip = active_subcon.aggregate(total=Coalesce(Sum('count'), 0))['total']
    revenue_per_km = float(amls_revenue) / float(amls_kms) if amls_kms else 0

    # Only vehicles/drivers in a department that logs operations on this date
    op_vehicle_ids = operational_vehicle_ids(report_date)
    op_driver_ids = operational_driver_ids(report_date)
    total_trucks = Vehicle.objects.filter(
        type='truck', id__in=op_vehicle_ids).count()
    vor_truck_ids = _vor_ids_on_date('truck', report_date) & op_vehicle_ids
    truck_ids_on_trip = set(active_trips.values_list('truck_id', flat=True))
    vor_trucks = len(vor_truck_ids)
    idle_trucks = max(0, total_trucks - len(truck_ids_on_trip) - vor_trucks)

    # Same breakdown as DailyReportView — no attendance entry counts as idle,
    # so on trip + idle + leave + unavailable = total
    driver_ids_on_trip = set(active_trips.values_list('driver_id', flat=True))
    breakdown = driver_day_breakdown(report_date, op_driver_ids, driver_ids_on_trip)
    total_drivers = breakdown['total']
    unavailable_drivers = breakdown['unavailable_list']

    mtd_trips = Trip.objects.filter(
        offloading_date__gte=mtd_start, offloading_date__lte=report_date, status='delivery')
    mtd_sc = SubcontractorTrip.objects.filter(
        offloading_date__gte=mtd_start, offloading_date__lte=report_date, status='delivery')
    mtd_amls = mtd_trips.aggregate(trips=Coalesce(
        Sum('count'), 0), revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')))
    mtd_subcon = mtd_sc.aggregate(trips=Coalesce(
        Sum('count'), 0), revenue=Coalesce(Sum(EFFECTIVE_REVENUE), Decimal('0')))

    top_customers = list(
        mtd_trips.values('project__customer__name')
        .annotate(revenue=Sum(EFFECTIVE_REVENUE), trips=Sum('count'))
        .order_by('-revenue')[:3]
    )
    top_drivers = list(
        mtd_trips.values('driver__full_name')
        .annotate(trips=Sum('count'))
        .order_by('-trips')[:3]
    )

    customer_daily = list(
        trips_offloaded
        .values('project__customer__name')
        .annotate(trips=Sum('count'), revenue=Sum(EFFECTIVE_REVENUE))
        .order_by('project__customer__name')
    )
    customer_mtd = list(
        mtd_trips
        .values('project__customer__name')
        .annotate(trips=Sum('count'), revenue=Sum(EFFECTIVE_REVENUE))
        .order_by('-revenue')
    )

    return {
        'date': report_date,
        'amls_trucks_on_trip': amls_trucks_on_trip,
        'subcon_on_trip': subcon_on_trip,
        'amls_delivered': delivery_agg['delivered'],
        'subcon_delivered': subcon_delivered,
        'amls_revenue': amls_revenue,
        'subcon_revenue': subcon_revenue,
        'amls_kms': amls_kms,
        'revenue_per_km': revenue_per_km,
        'total_trucks': total_trucks,
        'vor_trucks': vor_trucks,
        'idle_trucks': idle_trucks,
        'total_drivers': total_drivers,
        'drivers_on_trip': breakdown['counts']['on_trip'],
        'idle_drivers': breakdown['counts']['idle'],
        'leave_drivers': breakdown['counts']['annual_leave'],
        'unavailable_drivers': breakdown['counts']['unavailable'],
        'unavailable_list': unavailable_drivers,
        'mtd_amls_trips': mtd_amls['trips'],
        'mtd_amls_revenue': mtd_amls['revenue'],
        'mtd_subcon_trips': mtd_subcon['trips'],
        'mtd_subcon_revenue': mtd_subcon['revenue'],
        'top_customers': top_customers,
        'top_drivers': top_drivers,
        'customer_daily': customer_daily,
        'customer_mtd': customer_mtd,
    }


def get_ai_summary(d):
    import os
    try:
        import anthropic
        api_key = os.environ.get('ANTHROPIC_API_KEY')
        if not api_key:
            return None
        top_c = ', '.join('{} (OMR {:.0f})'.format(
            c['project__customer__name'], c['revenue'] or 0) for c in d['top_customers']) or 'None'
        top_dr = ', '.join('{} ({} trips)'.format(
            dr['driver__full_name'], dr['trips']) for dr in d['top_drivers']) or 'None'
        context = (
            f"Daily Operations Report — {d['date'].strftime('%d %b %Y')}\n\n"
            f"FLEET: Trucks on trip: AMLS {d['amls_trucks_on_trip']}, Subcon {d['subcon_on_trip']}\n"
            f"Idle: {d['idle_trucks']} | VOR: {d['vor_trucks']} of {d['total_trucks']} total\n\n"
            f"REVENUE: AMLS OMR {d['amls_revenue']:.3f} | Subcon OMR {d['subcon_revenue']:.3f}\n"
            f"KMs: {d['amls_kms']:.0f} km | Revenue/KM: OMR {d['revenue_per_km']:.3f}\n\n"
            f"DRIVERS: Active {d['total_drivers']} | On trip {d['drivers_on_trip']} | Idle {d['idle_drivers']} | Annual leave {d['leave_drivers']} | Unavailable {d['unavailable_drivers']}\n\n"
            f"MTD: AMLS {d['mtd_amls_trips']} trips OMR {d['mtd_amls_revenue']:.3f} | Subcon {d['mtd_subcon_trips']} trips OMR {d['mtd_subcon_revenue']:.3f}\n\n"
            f"TOP CUSTOMERS MTD: {top_c}\nTOP DRIVERS MTD: {top_dr}"
        )
        prompt = (
            "You are an operations analyst for a trucking company in Oman. "
            "Write a concise executive summary (3-4 sentences) of today's operations for the Head of Department. "
            "Highlight what is going well, compate customers contributions MTD and today, flag any concerns (high idle/VOR(Vehicle Off Road) counts, low revenue), "
            "and comment briefly on the MTD trend. Be direct and professional — no bullet points, no redunduncy, just paragraphs.\n\n"
            f"Data:\n{context}"
        )
        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=400,
            messages=[{'role': 'user', 'content': prompt}],
        )
        return message.content[0].text
    except Exception:
        return None


def _seg_bar(segments, total, height=8):
    """Render an email-safe segmented bar using table cells."""
    if not total:
        return ''
    cells = ''
    for val, color in segments:
        pct = max(1, round(val / total * 100)) if val else 0
        if pct:
            cells += f'<td width="{pct}%" style="background:{color};height:{height}px;font-size:0;line-height:0;">&nbsp;</td>'
    remainder = 100 - sum(max(1, round(v / total * 100)) for v, _ in segments if v)
    if remainder > 0:
        cells += f'<td style="background:#2a2a3a;height:{height}px;font-size:0;line-height:0;">&nbsp;</td>'
    return f'<table width="100%" cellpadding="0" cellspacing="0" style="margin:10px 0 6px 0;border-radius:4px;overflow:hidden;"><tr>{cells}</tr></table>'


def build_html_email(d, ai_summary, app_url):
    date_str = d['date'].strftime('%A, %d %B %Y')
    total_revenue = float(d['amls_revenue']) + float(d['subcon_revenue'])
    total_trips = d['amls_delivered'] + d['subcon_delivered']
    mtd_total_revenue = float(d['mtd_amls_revenue']) + float(d['mtd_subcon_revenue'])
    mtd_total_trips = d['mtd_amls_trips'] + d['mtd_subcon_trips']

    fleet_bar = _seg_bar([
        (d['amls_trucks_on_trip'], '#4FC3F7'),
        (d['idle_trucks'],         '#FFA726'),
        (d['vor_trucks'],          '#EF5350'),
    ], d['total_trucks'])

    driver_bar = _seg_bar([
        (d['drivers_on_trip'],      '#4FC3F7'),
        (d['idle_drivers'],         '#FFA726'),
        (d['leave_drivers'],        '#AB47BC'),
        (d['unavailable_drivers'],  '#EF5350'),
    ], d['total_drivers'])

    # ── Unavailable drivers rows ──────────────────────────────────────────────
    unavailable_rows = ''
    for u in d['unavailable_list']:
        unavailable_rows += (
            f'<tr>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #2a2a2a;color:#e0e0e0;font-family:Arial,sans-serif;font-size:13px;">{u["name"]}</td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #2a2a2a;color:#FFA726;font-family:Arial,sans-serif;font-size:13px;">{u["status"]}</td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #2a2a2a;color:#888888;font-family:Arial,sans-serif;font-size:12px;">{u["remarks"] or "—"}</td>'
            f'</tr>'
        )

    # ── Customer rows ─────────────────────────────────────────────────────────
    all_customer_names = list(dict.fromkeys(
        [c['project__customer__name'] for c in d['customer_mtd']] +
        [c['project__customer__name'] for c in d['customer_daily']]
    ))
    daily_map = {c['project__customer__name']: c for c in d['customer_daily']}
    mtd_map   = {c['project__customer__name']: c for c in d['customer_mtd']}
    max_mtd_rev = max((float(c.get('revenue') or 0) for c in d['customer_mtd']), default=1) or 1

    customer_rows = ''
    for name in all_customer_names:
        day = daily_map.get(name, {})
        mtd = mtd_map.get(name, {})
        mtd_rev = float(mtd.get('revenue') or 0)
        bar_pct = max(4, round(mtd_rev / max_mtd_rev * 100))
        mini_bar = (
            f'<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;">'
            f'<tr>'
            f'<td width="{bar_pct}%" bgcolor="#4FC3F7" style="background-color:#4FC3F7;height:5px;font-size:0;line-height:0;">&nbsp;</td>'
            f'<td bgcolor="#2a2a3a" style="background-color:#2a2a3a;height:5px;font-size:0;line-height:0;">&nbsp;</td>'
            f'</tr>'
            f'</table>'
        )
        customer_rows += (
            f'<tr>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #2a2a2a;color:#e0e0e0;font-family:Arial,sans-serif;font-size:13px;">{name}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #2a2a2a;text-align:center;color:#888888;font-family:Arial,sans-serif;font-size:12px;">{day.get("trips") or 0}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #2a2a2a;text-align:right;color:#66BB6A;font-family:Arial,sans-serif;font-size:12px;">OMR {float(day.get("revenue") or 0):.0f}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #2a2a2a;text-align:center;color:#888888;font-family:Arial,sans-serif;font-size:12px;">{mtd.get("trips") or 0}</td>'
            f'<td style="padding:8px 10px;border-bottom:1px solid #2a2a2a;font-family:Arial,sans-serif;font-size:12px;">'
            f'<span style="color:#4FC3F7;">OMR {mtd_rev:.0f}</span>{mini_bar}'
            f'</td>'
            f'</tr>'
        )

    # ── AI block — table-based left border for Outlook ────────────────────────
    ai_block_rows = ''
    if ai_summary:
        ai_block_rows = f'''  <tr>
    <td>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td width="4" bgcolor="#4FC3F7" style="background-color:#4FC3F7;font-size:0;line-height:0;">&nbsp;</td>
          <td bgcolor="#1a2744" style="background-color:#1a2744;padding:16px 20px;">
            <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 10px 0;font-family:Arial,sans-serif;">&#x1F916; AI Summary</p>
            <p style="color:#e0e0e0;font-size:14px;line-height:1.7;margin:0;font-family:Arial,sans-serif;">{ai_summary}</p>
          </td>
        </tr>
      </table>
    </td>
  </tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
'''

    # ── Optional sections ─────────────────────────────────────────────────────
    customer_section = ''
    if customer_rows:
        customer_section = f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr>
    <td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;font-family:Arial,sans-serif;">&#x1F4CA; Customer Performance</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <th style="color:#555555;font-size:11px;text-align:left;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;border-bottom:1px solid #2a2a2a;">Customer</th>
          <th style="color:#555555;font-size:11px;text-align:center;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;border-bottom:1px solid #2a2a2a;">Today</th>
          <th style="color:#555555;font-size:11px;text-align:right;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;border-bottom:1px solid #2a2a2a;">Today Rev</th>
          <th style="color:#555555;font-size:11px;text-align:center;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;border-bottom:1px solid #2a2a2a;">MTD</th>
          <th style="color:#555555;font-size:11px;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;border-bottom:1px solid #2a2a2a;">MTD Revenue</th>
        </tr>
        {customer_rows}
      </table>
    </td>
  </tr>'''

    unavailable_section = ''
    if unavailable_rows:
        unavailable_section = f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr>
    <td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:#EF5350;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;font-family:Arial,sans-serif;">&#x26A0; Unavailable Drivers</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <th style="color:#555555;font-size:11px;text-align:left;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;">Driver</th>
          <th style="color:#555555;font-size:11px;text-align:left;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;">Status</th>
          <th style="color:#555555;font-size:11px;text-align:left;padding:6px 10px;font-weight:normal;font-family:Arial,sans-serif;">Remarks</th>
        </tr>
        {unavailable_rows}
      </table>
    </td>
  </tr>'''

    return f'''<!DOCTYPE html>
<html xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<!--[if mso]><xml><o:OfficeDocumentSettings><o:AllowPNG/><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings></xml><![endif]-->
</head>
<body style="margin:0;padding:0;background-color:#0f0f0f;" bgcolor="#0f0f0f">

<table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0f0f0f" style="background-color:#0f0f0f;">
<tr><td align="center" style="padding:24px 16px;">
<table width="640" cellpadding="0" cellspacing="0" border="0" style="width:640px;max-width:640px;">

  <!-- HEADER -->
  <tr>
    <td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:24px;text-align:center;">
      <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.15em;margin:0 0 8px 0;font-family:Arial,sans-serif;">Daily Operations Report</p>
      <h1 style="color:#ffffff;font-size:22px;font-weight:bold;margin:0 0 4px 0;font-family:Arial,sans-serif;">{date_str}</h1>
      <p style="color:#888888;font-size:12px;margin:0;font-family:Arial,sans-serif;">Auto-generated by The Daily Tasking Tool</p>
    </td>
  </tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>

  {ai_block_rows}

  <!-- KPI ROW -->
  <tr>
    <td>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td width="205" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;text-align:center;vertical-align:top;">
            <p style="color:#888888;font-size:10px;text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px 0;font-family:Arial,sans-serif;">Total Trips Delivered</p>
            <p style="color:#4FC3F7;font-size:30px;font-weight:bold;margin:0;font-family:Arial,sans-serif;">{total_trips}</p>
            <p style="color:#555555;font-size:11px;margin:6px 0 0 0;font-family:Arial,sans-serif;">AMLS&nbsp;{d['amls_delivered']}&nbsp;&nbsp;&middot;&nbsp;&nbsp;Subcon&nbsp;{d['subcon_delivered']}</p>
          </td>
          <td width="8" style="font-size:0;line-height:0;">&nbsp;</td>
          <td width="205" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;text-align:center;vertical-align:top;">
            <p style="color:#888888;font-size:10px;text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px 0;font-family:Arial,sans-serif;">Revenue</p>
            <p style="color:#66BB6A;font-size:30px;font-weight:bold;margin:0;font-family:Arial,sans-serif;">OMR&nbsp;{total_revenue:.0f}</p>
            <p style="color:#555555;font-size:11px;margin:6px 0 0 0;font-family:Arial,sans-serif;">AMLS&nbsp;{float(d['amls_revenue']):.0f}&nbsp;&nbsp;&middot;&nbsp;&nbsp;Subcon&nbsp;{float(d['subcon_revenue']):.0f}</p>
          </td>
          <td width="8" style="font-size:0;line-height:0;">&nbsp;</td>
          <td width="205" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;text-align:center;vertical-align:top;">
            <p style="color:#888888;font-size:10px;text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px 0;font-family:Arial,sans-serif;">KMs Covered</p>
            <p style="color:#ffffff;font-size:30px;font-weight:bold;margin:0;font-family:Arial,sans-serif;">{float(d['amls_kms']):.0f}</p>
            <p style="color:#FFA726;font-size:11px;margin:6px 0 0 0;font-family:Arial,sans-serif;">OMR&nbsp;{d['revenue_per_km']:.3f}&nbsp;/&nbsp;km</p>
          </td>
        </tr>
      </table>
    </td>
  </tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>

  <!-- FLEET & DRIVERS -->
  <tr>
    <td>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td width="314" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;vertical-align:top;">
            <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 8px 0;font-family:Arial,sans-serif;">&#x1F69A; Fleet Status</p>
            {fleet_bar}
            <table width="100%" cellpadding="2" cellspacing="0" border="0">
              <tr>
                <td style="color:#4FC3F7;font-size:11px;font-family:Arial,sans-serif;">&#9679; On Trip: {d['amls_trucks_on_trip']}</td>
                <td style="color:#FFA726;font-size:11px;font-family:Arial,sans-serif;">&#9679; Idle: {d['idle_trucks']}</td>
                <td style="color:#EF5350;font-size:11px;font-family:Arial,sans-serif;">&#9679; VOR: {d['vor_trucks']}</td>
              </tr>
            </table>
            <table width="100%" cellpadding="3" cellspacing="0" border="0" style="margin-top:8px;">
              <tr>
                <td style="color:#666666;font-size:12px;border-top:1px solid #2a2a2a;padding-top:8px;font-family:Arial,sans-serif;">Total Trucks</td>
                <td style="color:#ffffff;font-size:12px;text-align:right;border-top:1px solid #2a2a2a;padding-top:8px;font-family:Arial,sans-serif;">{d['total_trucks']}</td>
              </tr>
              <tr>
                <td style="color:#666666;font-size:12px;font-family:Arial,sans-serif;">Subcon on Trip</td>
                <td style="color:#aaaaaa;font-size:12px;text-align:right;font-family:Arial,sans-serif;">{d['subcon_on_trip']}</td>
              </tr>
            </table>
          </td>
          <td width="8" style="font-size:0;line-height:0;">&nbsp;</td>
          <td width="314" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;vertical-align:top;">
            <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 8px 0;font-family:Arial,sans-serif;">&#x1F464; Driver Status</p>
            {driver_bar}
            <table width="100%" cellpadding="2" cellspacing="0" border="0">
              <tr>
                <td style="color:#4FC3F7;font-size:11px;font-family:Arial,sans-serif;">&#9679; On Trip: {d['drivers_on_trip']}</td>
                <td style="color:#FFA726;font-size:11px;font-family:Arial,sans-serif;">&#9679; Idle: {d['idle_drivers']}</td>
                <td style="color:#AB47BC;font-size:11px;font-family:Arial,sans-serif;">&#9679; Leave: {d['leave_drivers']}</td>
                <td style="color:#EF5350;font-size:11px;font-family:Arial,sans-serif;">&#9679; Unavail: {d['unavailable_drivers']}</td>
              </tr>
            </table>
            <table width="100%" cellpadding="3" cellspacing="0" border="0" style="margin-top:8px;">
              <tr>
                <td style="color:#666666;font-size:12px;border-top:1px solid #2a2a2a;padding-top:8px;font-family:Arial,sans-serif;">Total Active</td>
                <td style="color:#ffffff;font-size:12px;text-align:right;border-top:1px solid #2a2a2a;padding-top:8px;font-family:Arial,sans-serif;">{d['total_drivers']}</td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </td>
  </tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>

  <!-- MTD -->
  <tr>
    <td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:#4FC3F7;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;font-family:Arial,sans-serif;">&#x1F4C5; Month to Date</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td width="308" bgcolor="#0f1a2e" style="background-color:#0f1a2e;padding:14px;text-align:center;">
            <p style="color:#888888;font-size:10px;text-transform:uppercase;margin:0 0 4px 0;font-family:Arial,sans-serif;">AMLS</p>
            <p style="color:#4FC3F7;font-size:22px;font-weight:bold;margin:0;font-family:Arial,sans-serif;">{d['mtd_amls_trips']} trips</p>
            <p style="color:#66BB6A;font-size:13px;margin:4px 0 0 0;font-family:Arial,sans-serif;">OMR {float(d['mtd_amls_revenue']):.0f}</p>
          </td>
          <td width="8" style="font-size:0;line-height:0;">&nbsp;</td>
          <td width="308" bgcolor="#0f1a2e" style="background-color:#0f1a2e;padding:14px;text-align:center;">
            <p style="color:#888888;font-size:10px;text-transform:uppercase;margin:0 0 4px 0;font-family:Arial,sans-serif;">Subcontractor</p>
            <p style="color:#B39DDB;font-size:22px;font-weight:bold;margin:0;font-family:Arial,sans-serif;">{d['mtd_subcon_trips']} trips</p>
            <p style="color:#66BB6A;font-size:13px;margin:4px 0 0 0;font-family:Arial,sans-serif;">OMR {float(d['mtd_subcon_revenue']):.0f}</p>
          </td>
        </tr>
      </table>
      <table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid #2a2a2a;margin-top:12px;">
        <tr>
          <td style="color:#888888;font-size:12px;padding-top:10px;font-family:Arial,sans-serif;">Total Trips</td>
          <td style="color:#ffffff;font-size:13px;font-weight:bold;text-align:right;padding-top:10px;font-family:Arial,sans-serif;">{mtd_total_trips}</td>
        </tr>
        <tr>
          <td style="color:#888888;font-size:12px;padding-top:4px;font-family:Arial,sans-serif;">Total Revenue</td>
          <td style="color:#66BB6A;font-size:13px;font-weight:bold;text-align:right;padding-top:4px;font-family:Arial,sans-serif;">OMR {mtd_total_revenue:.0f}</td>
        </tr>
      </table>
    </td>
  </tr>

  {customer_section}

  {unavailable_section}

  <!-- FOOTER -->
  <tr><td height="24" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr>
    <td align="center" style="padding-bottom:20px;">
      <table cellpadding="0" cellspacing="0" border="0">
        <tr>
          <td bgcolor="#4FC3F7" style="background-color:#4FC3F7;padding:12px 28px;">
            <a href="{app_url}/reports/daily/operations" style="color:#000000;font-size:13px;font-weight:bold;text-decoration:none;font-family:Arial,sans-serif;">View Full Report &rarr;</a>
          </td>
        </tr>
      </table>
      <p style="color:#444444;font-size:11px;margin:16px 0 0 0;font-family:Arial,sans-serif;">The Daily Tasking Tool &middot; {d['date'].strftime('%d %b %Y')}</p>
    </td>
  </tr>

</table>
</td></tr>
</table>

</body>
</html>'''


def deliver_daily_report(report_date, recipient_list):
    """Build and send the daily operations email (used by the scheduler, this command and Send Now)."""
    import os
    app_url = os.environ.get('APP_URL', 'http://localhost')
    data = build_report_data(report_date)
    ai_summary = get_ai_summary(data)
    html = build_html_email(data, ai_summary, app_url)
    send_mail(
        subject=f'Transport Daily Operations Report — {report_date.strftime("%d %b %Y")}',
        message='Please view this email in an HTML-capable email client.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipient_list,
        html_message=html,
        fail_silently=False,
    )


class Command(BaseCommand):
    help = ('Send the daily operations report email. Normally sent automatically by the '
            'worker at the time set in Admin — this command is for manual runs.')

    def add_arguments(self, parser):
        parser.add_argument(
            '--date', type=str, help='Date in YYYY-MM-DD format (default: yesterday)')
        parser.add_argument(
            '--to', type=str, help='Comma-separated recipient emails (overrides settings)')
        parser.add_argument(
            '--force', action='store_true', help="Send even if today's report already went out")

    def handle(self, *args, **options):
        import os
        from apps.core.models import ReportConfig

        if options['date']:
            from datetime import datetime
            report_date = datetime.strptime(options['date'], '%Y-%m-%d').date()
        else:
            report_date = date.today()

        cfg = ReportConfig.get()
        if not options.get('to') and not cfg.enabled:
            self.stdout.write('Daily report is disabled in Admin settings. Skipping.')
            return

        # --to flag > DB config > env fallback
        if options.get('to'):
            recipient_list = [r.strip() for r in options['to'].split(',') if r.strip()]
        else:
            recipient_list = cfg.recipient_list() or [
                r.strip() for r in os.environ.get('REPORT_EMAIL_RECIPIENTS', '').split(',') if r.strip()
            ]

        if not recipient_list:
            self.stderr.write(
                'No recipients configured. Set recipients in the Admin panel, '
                'REPORT_EMAIL_RECIPIENTS in .env, or pass --to')
            return

        # A routine run (no --date/--to) shares the scheduler's once-a-day record,
        # so an old cron line and the worker never both send today's report
        from apps.core import scheduler
        job = scheduler.JOBS[0]
        routine = not options['date'] and not options.get('to')
        if routine and not options['force'] and not scheduler.claim_day(job, report_date, retry=False):
            self.stdout.write("Today's report was already sent. Use --force to send again.")
            return

        self.stdout.write(f'Generating and sending the report for {report_date} to {recipient_list}...')
        try:
            deliver_daily_report(report_date, recipient_list)
        except Exception as exc:
            if routine:
                scheduler.mark_failed(job, exc)
            raise
        if routine:
            scheduler.mark_sent(job, report_date)
        self.stdout.write(self.style.SUCCESS(
            f'Report sent successfully to {recipient_list}'))
