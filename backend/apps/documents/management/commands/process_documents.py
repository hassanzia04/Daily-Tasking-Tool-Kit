import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.documents.services import claim_next_source, process_source

SCHEDULE_EVERY = 60   # seconds between checks for due daily emails


class Command(BaseCommand):
    help = ('Background worker: reads queued document uploads with the AI reader and, '
            'with --loop, sends the daily emails at the times set in Admin and refreshes '
            'truck km from the IVMS for the maintenance plan.')

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true',
                            help='Keep running: poll for uploads and send scheduled emails')
        parser.add_argument('--interval', type=int, default=5, help='Seconds between polls')

    def handle(self, *args, loop=False, interval=5, **options):
        self.stdout.write('Document worker started' if loop else 'Processing queued uploads')
        next_schedule_check = 0
        while True:
            close_old_connections()
            if loop and time.monotonic() >= next_schedule_check:
                next_schedule_check = time.monotonic() + SCHEDULE_EVERY
                self.run_schedule()
            try:
                source = claim_next_source()
            except Exception as exc:          # DB not migrated yet / restarting
                if not loop:
                    raise
                self.stderr.write(f'Waiting for the database: {exc}'.splitlines()[0])
                time.sleep(interval * 3)
                continue
            if source:
                self.stdout.write(f'Reading {source.original_name} (#{source.id})')
                source = process_source(source)
                self.stdout.write(
                    f'  → {source.get_status_display()}: {len(source.suggestions)} suggestion(s), '
                    f'{source.ai_input_tokens} in / {source.ai_output_tokens} out tokens'
                    + (f' — {source.error}' if source.error else ''))
                continue
            if not loop:
                return
            time.sleep(interval)

    def run_schedule(self):
        from apps.core.scheduler import run_due_jobs
        from apps.preventive.sync import run_due_sync
        try:
            for job, outcome in run_due_jobs().items():
                self.stdout.write(f'Scheduled {job}: {outcome}')
        except Exception as exc:              # never let email problems stop document reading
            self.stderr.write(f'Scheduler error: {exc}'.splitlines()[0])
        try:
            outcome = run_due_sync()
            if outcome:
                self.stdout.write(f'IVMS km refresh: {outcome}')
        except Exception as exc:
            self.stderr.write(f'IVMS km refresh error: {exc}'.splitlines()[0])
