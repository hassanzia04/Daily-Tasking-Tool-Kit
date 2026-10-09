"""Excel export in the layout of the Services Tracking Sheet.

Sl No | Truck No. | Current Reading <date> | one-off jobs | Next Service | Km to Go |
Status | PLAN/COMMENTS | 1st Free Service (Date, KM) | 20K Service (Date, KM) | …
Extra tasks (e.g. Hub Greasing) get their own column under the service they belong to.
"""
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .plan import STATUS_LABELS

THIN = Side(style='thin', color='999999')
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal='center', vertical='center', wrap_text=True)
HEADER_FILL = PatternFill('solid', fgColor='1F2937')
HEADER_FONT = Font(bold=True, color='FFFFFF')
STATUS_FILLS = {
    'overdue': PatternFill('solid', fgColor='F8B4B4'),
    'due_soon': PatternFill('solid', fgColor='FCE38A'),
    'ok': PatternFill('solid', fgColor='BBF7D0'),
}
JOB_FILLS = {True: PatternFill('solid', fgColor='BBF7D0'), False: PatternFill('solid', fgColor='FCE38A')}


def _date(value):
    return value.strftime('%d.%m.%Y') if value else None


def build_workbook(data, today):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Services Tracking Sheet'

    single = [('Sl No', 6), ('Truck No.', 12), (f'Current Reading {today:%d.%m.%Y}', 14)]
    single += [(job['name'], 14) for job in data['jobs']]
    single += [('Next Service', 16), ('Km to Go', 10), ('Status', 11), ('PLAN/COMMENTS', 32)]

    # Row 1 title, rows 3-4 headers (single columns span both rows)
    ws.cell(row=1, column=1, value='MAINTENANCE & SERVICES TRACKING SHEET').font = Font(bold=True, size=14)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)

    col = 1
    for title, width in single:
        ws.cell(row=3, column=col, value=title)
        ws.merge_cells(start_row=3, start_column=col, end_row=4, end_column=col)
        ws.column_dimensions[get_column_letter(col)].width = width
        col += 1

    service_cols = []   # (milestone key, field, column)
    for column in data['columns']:
        start = col
        subs = [('Date', 'date', 11), ('KM', 'km', 10)] + [(t, ('task', t), 12) for t in column['tasks']]
        for title, field, width in subs:
            ws.cell(row=4, column=col, value=title)
            ws.column_dimensions[get_column_letter(col)].width = width
            service_cols.append((str(column['milestone_km']), field, col))
            col += 1
        ws.cell(row=3, column=start, value=column['label'].upper() if column['milestone_km'] else column['label'])
        ws.merge_cells(start_row=3, start_column=start, end_row=3, end_column=col - 1)
    last_col = col - 1

    for r in (3, 4):
        for c in range(1, last_col + 1):
            cell = ws.cell(row=r, column=c)
            cell.fill, cell.font, cell.alignment, cell.border = HEADER_FILL, HEADER_FONT, CENTER, BORDER

    row = 5
    for n, truck in enumerate(data['trucks'], start=1):
        nxt = truck['next_service'] or {}
        values = [n, truck['reg_no'], truck['current_km']]
        values += [_job_text(truck['jobs'].get(str(job['id']))) for job in data['jobs']]
        values += [nxt.get('label'), nxt.get('remaining_km'),
                   STATUS_LABELS.get(truck['status'], truck['status']), truck['comments'] or None]
        for c, value in enumerate(values, start=1):
            ws.cell(row=row, column=c, value=value)

        for key, field, c in service_cols:
            service = truck['services'].get(key)
            if not service:
                continue
            if field == 'date':
                value = _date(service['date'])
            elif field == 'km':
                value = service['km']
            else:
                value = 'Done' if field[1] in service['tasks_done'] else None
            ws.cell(row=row, column=c, value=value)

        for c in range(1, last_col + 1):
            cell = ws.cell(row=row, column=c)
            cell.border = BORDER
            cell.alignment = Alignment(horizontal='left' if c == len(single) else 'center',
                                       vertical='center', wrap_text=c == len(single))
            if isinstance(cell.value, int) and c > 2:
                cell.number_format = '#,##0'
        status_cell = ws.cell(row=row, column=len(single) - 1)
        if truck['status'] in STATUS_FILLS:
            status_cell.fill = STATUS_FILLS[truck['status']]
        for i, job in enumerate(data['jobs']):
            status = truck['jobs'].get(str(job['id']))
            ws.cell(row=row, column=4 + i).fill = JOB_FILLS[bool(status and status['done'])]
        row += 1

    ws.freeze_panes = ws.cell(row=5, column=3)
    ws.row_dimensions[3].height = 30

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _job_text(status):
    if status and status['done']:
        return 'Done'
    return 'PENDING'
