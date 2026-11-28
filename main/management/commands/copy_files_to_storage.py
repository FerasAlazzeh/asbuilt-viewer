"""
Copy uploaded files from local disk into the configured file storage (e.g. after switching to S3).

    AWS_STORAGE_BUCKET_NAME=my-bucket python manage.py copy_files_to_storage --dry-run
    AWS_STORAGE_BUCKET_NAME=my-bucket python manage.py copy_files_to_storage

Files keep the same path, so the database needs no changes. Files already in the storage are skipped.
"""
from django.conf import settings
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management.base import BaseCommand, CommandError

from main.models import DocumentFile


class Command(BaseCommand):
    help = 'Copy uploaded files from a local folder (default: MEDIA_ROOT) into the configured file storage.'

    def add_arguments(self, parser):
        parser.add_argument('--source', default=settings.MEDIA_ROOT,
                            help='Local folder the files are in (default: MEDIA_ROOT).')
        parser.add_argument('--dry-run', action='store_true', help='List what would be copied without copying.')

    def handle(self, *args, source, dry_run, **options):
        local = FileSystemStorage(location=source)
        backend = settings.STORAGES['default']['BACKEND']
        if backend.endswith('FileSystemStorage') and local.location == FileSystemStorage().location:
            raise CommandError('File storage is still this local folder. Set AWS_STORAGE_BUCKET_NAME '
                               '(see "File storage" in the README) to copy into S3.')

        copied = skipped = missing = 0
        for name in DocumentFile.objects.values_list('file', flat=True).order_by('file'):
            if not local.exists(name):
                missing += 1
                self.stderr.write(f'missing locally: {name}')
            elif default_storage.exists(name):
                skipped += 1
            else:
                copied += 1
                self.stdout.write(f'{"would copy" if dry_run else "copying"}: {name}')
                if not dry_run:
                    with local.open(name, 'rb') as f:
                        saved = default_storage.save(name, f)
                    if saved != name:
                        raise CommandError(f'{name} was saved as {saved}; the database would no longer match.')

        verb = 'Would copy' if dry_run else 'Copied'
        self.stdout.write(self.style.SUCCESS(
            f'{verb} {copied} file(s); {skipped} already in storage; {missing} missing locally.'))
