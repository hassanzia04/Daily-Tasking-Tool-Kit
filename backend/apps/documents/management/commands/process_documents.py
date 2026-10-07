import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.documents.services import claim_next_source, process_source


class Command(BaseCommand):
    help = 'Read queued document uploads with the AI reader (run with --loop as the worker).'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true', help='Keep running and poll for new uploads')
        parser.add_argument('--interval', type=int, default=5, help='Seconds between polls')

    def handle(self, *args, loop=False, interval=5, **options):
        self.stdout.write('Document worker started' if loop else 'Processing queued uploads')
        while True:
            close_old_connections()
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
