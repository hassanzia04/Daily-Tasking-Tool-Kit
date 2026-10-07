from datetime import date

from django.core.management.base import BaseCommand

from apps.core.models import Department
from apps.documents import digest


class Command(BaseCommand):
    help = "Email each department's document expiry digest to its alert recipients (run daily from cron)."

    def add_arguments(self, parser):
        parser.add_argument('--department', type=int, help='Only this department id')
        parser.add_argument('--date', help='Report as of YYYY-MM-DD (default today)')
        parser.add_argument('--always', action='store_true',
                            help='Send even when nothing is expiring or missing')
        parser.add_argument('--dry-run', action='store_true', help='Print the summary, send nothing')

    def handle(self, *args, department=None, date=None, always=False, dry_run=False, **options):
        on_date = date_type_from(date)
        departments = Department.objects.filter(is_active=True)
        if department:
            departments = departments.filter(id=department)
        for dept in departments:
            if dry_run:
                data = digest.collect(dept, on_date)
                self.stdout.write(f'{dept.name}: {data["counts"]} → {dept.recipient_list() or "no recipients"}')
                continue
            sent, recipients, data = digest.send(dept, on_date, only_if_needed=not always)
            if sent:
                self.stdout.write(self.style.SUCCESS(f'{dept.name}: sent to {", ".join(recipients)} {data["counts"]}'))
            elif not recipients:
                self.stdout.write(f'{dept.name}: skipped — no alert recipients set')
            else:
                self.stdout.write(f'{dept.name}: nothing to report')


def date_type_from(value):
    return date.fromisoformat(value) if value else date.today()
