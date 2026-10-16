"""Daily service reminder email for the maintenance plan.

  Due soon — a truck within the reminder distance (1,000 km by default) of its
             next service. Sent ONCE per truck and service.
  Overdue  — a truck past its service km. Repeated EVERY DAY until the service
             is recorded.

One email covering every department in the plan, to the recipients an admin
picks in Admin → Email Settings. Nothing is sent on days with nothing new to
remind and nothing overdue. The worker sends it (apps/core/scheduler.py).
"""
import os
from html import escape

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import ServiceReminderSent
from .plan import build_plan, pm_trucks

FONT = 'font-family:Arial,sans-serif;'
CELL = f'padding:7px 10px;border-bottom:1px solid #2a2a2a;{FONT}font-size:13px;'
RED, AMBER = '#EF5350', '#FFA726'


def collect(today, reminder_km):
    """{'due': [...], 'overdue': [...]} — plan rows, most urgent first."""
    rows = build_plan(pm_trucks(), today)['trucks']
    reminded = set(ServiceReminderSent.objects.values_list('vehicle_id', 'milestone_km'))
    due, overdue = [], []
    for row in rows:
        nxt = row['next_service']
        remaining = nxt and nxt['remaining_km']
        if remaining is None:
            continue
        if remaining < 0:
            overdue.append(row)
        elif remaining <= reminder_km and (row['id'], nxt['milestone_km']) not in reminded:
            due.append(row)
    overdue.sort(key=lambda r: (r['next_service']['remaining_km'], r['reg_no']))
    due.sort(key=lambda r: (r['next_service']['remaining_km'], r['reg_no']))
    return {'due': due, 'overdue': overdue}


def has_anything(data):
    return bool(data['due'] or data['overdue'])


def _km(value):
    return f'{value:,}' if value is not None else '—'


def _rows(items, overdue):
    out = ''
    for r in items:
        nxt = r['next_service']
        remaining = nxt['remaining_km']
        gap = f'{_km(-remaining)} km over' if overdue else f'{_km(remaining)} km to go'
        when = ''
        if not overdue and nxt.get('projected_date'):
            when = f'<br><span style="color:#666666;font-size:11px;">~{nxt["projected_date"]:%d %b}</span>'
        tasks = f' + {escape(", ".join(nxt["tasks"]))}' if nxt['tasks'] else ''
        as_of = f'{r["current_as_of"]:%d %b}' if r['current_as_of'] else ''
        out += (
            f'<tr><td style="{CELL}color:#e0e0e0;font-weight:bold;white-space:nowrap;">{escape(r["reg_no"])}'
            f'<br><span style="color:#666666;font-size:11px;font-weight:normal;">{escape(r["department"])}'
            f'{" · " + escape(r["workshop_name"]) if r["workshop_name"] else ""}</span></td>'
            f'<td style="{CELL}color:#e0e0e0;">{escape(nxt["label"])}{tasks}'
            f'<br><span style="color:#666666;font-size:11px;">at {_km(nxt["due_km"])} km</span></td>'
            f'<td style="{CELL}color:#bbbbbb;white-space:nowrap;">{_km(r["current_km"])} km'
            f'<br><span style="color:#666666;font-size:11px;">{as_of}</span></td>'
            f'<td style="{CELL}color:{RED if overdue else AMBER};white-space:nowrap;font-weight:bold;">{gap}{when}</td></tr>')
    return out


def _section(title, colour, items, overdue):
    if not items:
        return ''
    return f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:{colour};font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;{FONT}">{title} ({len(items)})</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">{_rows(items, overdue)}</table>
  </td></tr>
'''


def _tile(label, value, colour):
    return (f'<td width="300" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:14px;text-align:center;">'
            f'<p style="color:#888888;font-size:10px;text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px 0;{FONT}">{label}</p>'
            f'<p style="color:{colour};font-size:28px;font-weight:bold;margin:0;{FONT}">{value}</p></td>')


def build_html(data, today, reminder_km, app_url=None):
    app_url = (app_url or os.environ.get('APP_URL', 'http://localhost')).rstrip('/')
    nothing = '' if has_anything(data) else f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:20px;text-align:center;">
      <p style="color:#66BB6A;font-size:15px;margin:0;{FONT}">No trucks overdue and none newly within {_km(reminder_km)} km.</p></td></tr>
'''
    return f'''<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background-color:#0f0f0f;" bgcolor="#0f0f0f">
<table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0f0f0f" style="background-color:#0f0f0f;">
<tr><td align="center" style="padding:24px 16px;">
<table width="640" cellpadding="0" cellspacing="0" border="0" style="width:640px;max-width:640px;">
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:24px;text-align:center;">
      <p style="color:#E1C233;font-size:11px;text-transform:uppercase;letter-spacing:0.15em;margin:0 0 8px 0;{FONT}">Maintenance Plan</p>
      <h1 style="color:#ffffff;font-size:22px;font-weight:bold;margin:0 0 4px 0;{FONT}">Service Reminders</h1>
      <p style="color:#888888;font-size:12px;margin:0;{FONT}">{today:%d %b %Y}</p>
  </td></tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
      {_tile('Overdue', len(data['overdue']), RED)}<td width="8"></td>
      {_tile(f'Due within {_km(reminder_km)} km', len(data['due']), AMBER)}
  </tr></table></td></tr>
{nothing}{_section('Overdue — service past due', RED, data['overdue'], True)}{_section(f'Due within {_km(reminder_km)} km', AMBER, data['due'], False)}
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td style="text-align:center;padding:8px;">
      <a href="{app_url}/maintenance-plan" style="color:#E1C233;font-size:13px;{FONT}">Open the maintenance plan</a>
      <p style="color:#555555;font-size:11px;margin:10px 0 0 0;{FONT}">Overdue trucks are repeated every day until the service is recorded.
      Trucks coming due are listed once. Km = last dashboard reading + IVMS km since.
      Auto-generated by The Daily Tasking Tool.</p>
  </td></tr>
</table></td></tr></table>
</body></html>'''


def subject(data, today, reminder_km):
    bits = []
    if data['overdue']:
        bits.append(f'{len(data["overdue"])} overdue')
    if data['due']:
        bits.append(f'{len(data["due"])} due within {_km(reminder_km)} km')
    return f'Service Reminders — {today:%d %b %Y} ({", ".join(bits) or "nothing due"})'


def send(today, recipients, reminder_km):
    """Send today's email. Returns a note for the scheduler's status line."""
    if not recipients:
        return 'skipped — no recipients set in Admin'
    data = collect(today, reminder_km)
    if not has_anything(data):
        return 'nothing to report'
    send_mail(
        subject=subject(data, today, reminder_km),
        message='Please view this email in an HTML-capable email client.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
        html_message=build_html(data, today, reminder_km),
        fail_silently=False,
    )
    # Only after a successful send — a failed day retries with the same trucks
    with transaction.atomic():
        for row in data['due']:
            ServiceReminderSent.objects.get_or_create(
                vehicle_id=row['id'], milestone_km=row['next_service']['milestone_km'],
                defaults={'sent_on': today})
    return f'sent to {len(recipients)} recipient(s): {len(data["overdue"])} overdue, {len(data["due"])} due soon'
