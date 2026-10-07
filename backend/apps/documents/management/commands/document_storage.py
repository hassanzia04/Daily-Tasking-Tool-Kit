import os

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.management.base import BaseCommand, CommandError

from apps.documents.models import Document, SourceFile
from apps.documents.services import page_image_name
from apps.documents.storage import OCIStorage, get_oci_client, oci_enabled


class Command(BaseCommand):
    help = ('Document storage tools. --check: confirm the OCI bucket is reachable. '
            '--copy-local: copy files stored on local disk into the OCI bucket.')

    def add_arguments(self, parser):
        parser.add_argument('--check', action='store_true', help='Test the OCI connection and bucket')
        parser.add_argument('--copy-local', action='store_true',
                            help='Copy files from PRIVATE_MEDIA_ROOT into OCI (skips ones already there)')
        parser.add_argument('--dry-run', action='store_true', help='With --copy-local: list, copy nothing')

    def handle(self, *args, check=False, copy_local=False, dry_run=False, **options):
        if not (check or copy_local):
            raise CommandError('Use --check and/or --copy-local.')
        if not oci_enabled():
            raise CommandError('OCI_NAMESPACE is not set — documents are on local disk '
                               f'({settings.PRIVATE_MEDIA_ROOT}).')
        if check:
            self.check()
        if copy_local:
            self.copy_local(dry_run)

    def check(self):
        client = get_oci_client()
        namespace = client.get_namespace().data
        self.stdout.write(f'Instance Principals OK — tenancy namespace: {namespace}')
        if namespace != settings.OCI_NAMESPACE:
            self.stdout.write(self.style.WARNING(
                f'OCI_NAMESPACE is "{settings.OCI_NAMESPACE}" but the tenancy reports "{namespace}".'))
        client.get_bucket(namespace_name=settings.OCI_NAMESPACE, bucket_name=settings.OCI_BUCKET_NAME)
        storage, probe = OCIStorage(), '_storage_check.txt'
        storage._save(probe, ContentFile(b'ok'))
        ok = storage._open(probe).read() == b'ok'
        storage.delete(probe)
        if not ok:
            raise CommandError('Wrote a test object but could not read it back.')
        self.stdout.write(self.style.SUCCESS(
            f'Bucket "{settings.OCI_BUCKET_NAME}" ({settings.OCI_REGION}): write, read and delete OK'))

    def copy_local(self, dry_run):
        local = FileSystemStorage(location=os.path.abspath(settings.PRIVATE_MEDIA_ROOT))
        remote = OCIStorage()
        names = [d.file.name for d in Document.objects.exclude(file='')]
        for source in SourceFile.objects.exclude(file=''):
            names.append(source.file.name)
            names += [page_image_name(source.id, n) for n in range(1, source.page_count + 1)]

        copied = skipped = missing = 0
        for name in names:
            if not local.exists(name):
                missing += 1
                continue
            if remote.exists(name):
                skipped += 1
                continue
            if not dry_run:
                with local.open(name, 'rb') as f:
                    remote._save(name, ContentFile(f.read()))
            copied += 1
        verb = 'Would copy' if dry_run else 'Copied'
        self.stdout.write(self.style.SUCCESS(
            f'{verb} {copied} file(s); {skipped} already in OCI; {missing} not on local disk.'))
