from datetime import date, timedelta
from django.core.management.base import BaseCommand
from apps.core.models import Calendar


class Command(BaseCommand):
    help = 'Populate the Calendar table for a given year range'

    def add_arguments(self, parser):
        parser.add_argument('start_year', type=int, help='Start year e.g. 2020')
        parser.add_argument('end_year', type=int, help='End year e.g. 2030')

    def handle(self, *args, **options):
        start_year = options['start_year']
        end_year = options['end_year']

        current = date(start_year, 1, 1)
        end = date(end_year, 12, 31)
        created = 0
        skipped = 0

        while current <= end:
            month = current.month
            quarter = (month - 1) // 3 + 1
            year = current.year
            quarter_label = f"Q{quarter}-{year}"

            _, was_created = Calendar.objects.get_or_create(
                date=current,
                defaults={
                    'month': month,
                    'quarter': quarter,
                    'year': year,
                    'quarter_label': quarter_label,
                }
            )
            if was_created:
                created += 1
            else:
                skipped += 1

            current += timedelta(days=1)

        self.stdout.write(
            self.style.SUCCESS(
                f'Done. Created: {created} records, Skipped (already existed): {skipped} records.'
            )
        )
