"""
Load a realistic sample archive (all fictional) to try the product end to end:

    python manage.py load_sample_archive                 # needs an empty archive
    python manage.py load_sample_archive --reset         # replaces ALL documents and setup
    python manage.py load_sample_archive --small         # 2 contracts instead of 6, faster

It also writes loose files to sample-uploads/ for trying "Upload documents" and drag and drop.
"""
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from main.models import Dimension, Document, DocumentType, Value
from main.sample_data.archive import CONTRACTS, ArchiveBuilder, export_uploads


class Command(BaseCommand):
    help = 'Load a realistic, fictional sample archive of engineering documents.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true',
                            help='Delete ALL documents, tag values, dimensions and document types first.')
        parser.add_argument('--small', action='store_true', help='Load 2 contracts instead of 6.')
        parser.add_argument('--uploads-dir', default='sample-uploads',
                            help='Where to write loose files for trying uploads (default: sample-uploads).')
        parser.add_argument('--no-uploads', action='store_true', help="Don't write the loose upload files.")

    def handle(self, *args, reset, small, uploads_dir, no_uploads, **options):
        if Document.objects.exists() and not reset:
            raise CommandError('The archive already has documents. Use --reset to replace everything with the '
                               'sample archive (this deletes all documents, tag values and setup).')
        started = time.time()
        with transaction.atomic():
            if reset:
                deleted = Document.objects.count()
                Document.objects.all().delete()
                while Value.objects.exists():  # children first: values protect their parent values
                    Value.objects.filter(children__isnull=True).delete()
                Dimension.objects.update(parent=None)
                Dimension.objects.all().delete()
                DocumentType.objects.all().delete()
                self.stdout.write(f'Removed {deleted} existing documents and all setup.')
            builder = ArchiveBuilder(CONTRACTS[:2] if small else CONTRACTS, log=self.stdout.write)
            count = builder.build()
            if not no_uploads:
                export_uploads(uploads_dir, builder, log=self.stdout.write)
        self.stdout.write(self.style.SUCCESS(
            f'Loaded {count} documents ({Value.objects.count()} tag values) in {time.time() - started:.0f}s.'))
