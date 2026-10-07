"""Daily document expiry digest — one email per department to its alert recipients."""
import os
from datetime import date as date_type
from html import escape

from django.conf import settings
from django.core.mail import send_mail

from .compliance import compliance_matrix, tracked_assets


def collect(department, on_date=None):
    """{'expired': [...], 'due_7': [...], 'due_30': [...], 'missing': [(label, kind, [type names])], 'counts': {...}}

    due_30 means "inside the type's warning period" (30 days unless HOD changed it).
    """
    on_date = on_date or date_type.today()
    drivers, vehicles = tracked_assets([department.id])
    types, rows = compliance_matrix(drivers, vehicles, on_date)
    type_by_id = {t.id: t for t in types}

    out = {'expired': [], 'due_7': [], 'due_30': [], 'missing': [], 'valid_assets': 0, 'total_assets': len(rows)}
    for row in rows:
        asset = row['asset']
        label = asset.full_name if row['kind'] == 'driver' else asset.reg_no
        missing = []
        for type_id, cell in row['cells'].items():
            t, doc, status = type_by_id[type_id], cell['document'], cell['status']
            if status == 'missing':
                missing.append(t.name)
                continue
            if status not in ('expired', 'expiring', 'invalid'):
                continue
            item = {
                'asset': label, 'kind': row['kind'], 'type': t.name, 'number': doc.number,
                'expiry': doc.expiry_date, 'blocks_trips': t.blocks_trips,
                'days': (doc.expiry_date - on_date).days if doc.expiry_date else None,
                'note': 'No accepted category' if status == 'invalid' else '',
            }
            if status in ('expired', 'invalid'):
                out['expired'].append(item)
            elif item['days'] is not None and item['days'] <= 7:
                out['due_7'].append(item)
            else:
                out['due_30'].append(item)
        if missing:
            out['missing'].append((label, row['kind'], sorted(missing)))
        if row['worst'] >= 2:
            out['valid_assets'] += 1

    for key in ('expired', 'due_7', 'due_30'):
        out[key].sort(key=lambda i: (i['days'] if i['days'] is not None else -99999, i['asset']))
    out['counts'] = {k: len(out[k]) for k in ('expired', 'due_7', 'due_30')}
    out['counts']['missing'] = sum(len(m[2]) for m in out['missing'])
    return out


def has_anything(data):
    return any(data['counts'].values())


# ── HTML (table-based, inline styles — matches the daily operations email) ───

FONT = 'font-family:Arial,sans-serif;'
CELL = f'padding:7px 10px;border-bottom:1px solid #2a2a2a;{FONT}font-size:13px;'
KIND = {'truck': 'Truck', 'trailer': 'Trailer', 'driver': 'Driver'}


def _tile(label, value, colour):
    return (f'<td width="150" bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:14px;text-align:center;">'
            f'<p style="color:#888888;font-size:10px;text-transform:uppercase;letter-spacing:0.08em;margin:0 0 6px 0;{FONT}">{label}</p>'
            f'<p style="color:{colour};font-size:28px;font-weight:bold;margin:0;{FONT}">{value}</p></td>')


def _items_section(title, colour, items, on_date):
    if not items:
        return ''
    rows = ''
    for i in items:
        if i['days'] is None:
            when = i['note'] or 'No expiry date'
        elif i['days'] < 0:
            when = f'{-i["days"]} day{"s" if i["days"] != -1 else ""} ago'
        elif i['days'] == 0:
            when = 'Today'
        else:
            when = f'in {i["days"]} day{"s" if i["days"] != 1 else ""}'
        expiry = i['expiry'].strftime('%d %b %Y') if i['expiry'] else '—'
        block = ' &#x26D4;' if i['blocks_trips'] else ''
        rows += (f'<tr><td style="{CELL}color:#e0e0e0;font-weight:bold;">{escape(i["asset"])}'
                 f'<br><span style="color:#666666;font-size:11px;font-weight:normal;">{KIND[i["kind"]]}</span></td>'
                 f'<td style="{CELL}color:#e0e0e0;">{escape(i["type"])}{block}'
                 f'<br><span style="color:#666666;font-size:11px;">{escape(i["number"] or "")}</span></td>'
                 f'<td style="{CELL}color:#bbbbbb;white-space:nowrap;">{expiry}</td>'
                 f'<td style="{CELL}color:{colour};white-space:nowrap;">{when}</td></tr>')
    return f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:{colour};font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;{FONT}">{title} ({len(items)})</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>
  </td></tr>
'''


MISSING_LIMIT = 40   # keeps the email short while documents are still being entered


def _missing_section(missing, app_url):
    if not missing:
        return ''
    more = len(missing) - MISSING_LIMIT
    missing = missing[:MISSING_LIMIT]
    rows = ''.join(
        f'<tr><td style="{CELL}color:#e0e0e0;font-weight:bold;white-space:nowrap;">{escape(label)}'
        f'<br><span style="color:#666666;font-size:11px;font-weight:normal;">{KIND[kind]}</span></td>'
        f'<td style="{CELL}color:#bbbbbb;">{escape(", ".join(names))}</td></tr>'
        for label, kind, names in missing)
    if more > 0:
        rows += (f'<tr><td colspan="2" style="{CELL}color:#888888;">+ {more} more — '
                 f'<a href="{app_url}/documents/compliance" style="color:#E1C233;">see the compliance dashboard</a></td></tr>')
    return f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:16px;">
      <p style="color:#9E9E9E;font-size:11px;text-transform:uppercase;letter-spacing:0.1em;margin:0 0 12px 0;{FONT}">Not on file</p>
      <table width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>
  </td></tr>
'''


def build_html(department, data, on_date=None, app_url=None):
    on_date = on_date or date_type.today()
    app_url = (app_url or os.environ.get('APP_URL', 'http://localhost')).rstrip('/')
    c = data['counts']
    all_clear = '' if has_anything(data) else f'''  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:20px;text-align:center;">
      <p style="color:#66BB6A;font-size:15px;margin:0;{FONT}">All documents are in date.</p></td></tr>
'''
    return f'''<!DOCTYPE html>
<html><head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background-color:#0f0f0f;" bgcolor="#0f0f0f">
<table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0f0f0f" style="background-color:#0f0f0f;">
<tr><td align="center" style="padding:24px 16px;">
<table width="640" cellpadding="0" cellspacing="0" border="0" style="width:640px;max-width:640px;">
  <tr><td bgcolor="#1a1a2e" style="background-color:#1a1a2e;padding:24px;text-align:center;">
      <p style="color:#E1C233;font-size:11px;text-transform:uppercase;letter-spacing:0.15em;margin:0 0 8px 0;{FONT}">Document Expiry Digest</p>
      <h1 style="color:#ffffff;font-size:22px;font-weight:bold;margin:0 0 4px 0;{FONT}">{escape(department.name)}</h1>
      <p style="color:#888888;font-size:12px;margin:0;{FONT}">{on_date:%d %b %Y} &middot; {data['valid_assets']} of {data['total_assets']} drivers/vehicles fully in date</p>
  </td></tr>
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
      {_tile('Expired', c['expired'], '#EF5350')}<td width="8"></td>
      {_tile('Due in 7 days', c['due_7'], '#FFA726')}<td width="8"></td>
      {_tile('Due in 30 days', c['due_30'], '#FFD54F')}<td width="8"></td>
      {_tile('Not on file', c['missing'], '#9E9E9E')}
  </tr></table></td></tr>
{all_clear}{_items_section('Expired', '#EF5350', data['expired'], on_date)}{_items_section('Expiring within 7 days', '#FFA726', data['due_7'], on_date)}{_items_section('Expiring soon', '#FFD54F', data['due_30'], on_date)}{_missing_section(data['missing'], app_url)}
  <tr><td height="16" style="font-size:0;line-height:0;">&nbsp;</td></tr>
  <tr><td style="text-align:center;padding:8px;">
      <a href="{app_url}/documents/compliance" style="color:#E1C233;font-size:13px;{FONT}">Open the compliance dashboard</a>
      <p style="color:#555555;font-size:11px;margin:10px 0 0 0;{FONT}">&#x26D4; = blocks trips once expired. Auto-generated by The Daily Tasking Tool.</p>
  </td></tr>
</table></td></tr></table>
</body></html>'''


def subject(department, data, on_date=None):
    on_date = on_date or date_type.today()
    c = data['counts']
    bits = [f'{c["expired"]} expired' if c['expired'] else '', f'{c["due_7"] + c["due_30"]} expiring' if c['due_7'] + c['due_30'] else '']
    summary = ', '.join(b for b in bits if b) or 'all in date'
    return f'Document Expiry — {department.name} — {on_date:%d %b %Y} ({summary})'


def send(department, on_date=None, recipients=None, only_if_needed=True):
    """Returns (sent: bool, recipients, data)."""
    recipients = recipients or department.recipient_list()
    data = collect(department, on_date)
    if not recipients or (only_if_needed and not has_anything(data)):
        return False, recipients, data
    send_mail(
        subject=subject(department, data, on_date),
        message='Please view this email in an HTML-capable email client.',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
        html_message=build_html(department, data, on_date),
        fail_silently=False,
    )
    return True, recipients, data
