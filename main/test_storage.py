"""S3 file storage, against a fake S3 (moto). Skipped unless requirements-dev.txt is installed."""
import io
import shutil
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Document, DocumentFile, DocumentType, FileKind

try:
    import boto3
    from moto import mock_aws
except ImportError:  # pragma: no cover
    boto3 = mock_aws = None

BUCKET = 'test-drawings'


def s3_storages(**options):
    return {
        'default': {'BACKEND': 'storages.backends.s3.S3Storage', 'OPTIONS': {
            'bucket_name': BUCKET, 'region_name': 'us-east-1', 'default_acl': None, 'querystring_auth': True,
            'querystring_expire': 3600, 'signature_version': 's3v4', 'file_overwrite': False, **options}},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }


@unittest.skipIf(mock_aws is None, 'S3 tests need requirements-dev.txt (django-storages, moto)')
class S3StorageTests(TestCase):
    def setUp(self):
        self.mock = mock_aws()
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.s3 = boto3.client('s3', region_name='us-east-1')
        self.s3.create_bucket(Bucket=BUCKET)

        self.drawing = DocumentType.objects.create(name='Drawing')
        self.kind = FileKind.objects.create(document_type=self.drawing, name='As-Built', viewable=True)
        self.document = Document.objects.create(document_type=self.drawing, title='A-001')
        self.user = User.objects.create_superuser('admin', 'admin@example.com', 'pw')

    def keys(self):
        return sorted(o['Key'] for o in self.s3.list_objects_v2(Bucket=BUCKET).get('Contents', []))

    def upload(self):
        return DocumentFile.objects.create(document=self.document, kind=self.kind,
                                           file=ContentFile(b'image bytes', name='A-001.jpg'))

    @override_settings(STORAGES=s3_storages())
    def test_upload_goes_to_the_bucket(self):
        self.upload()
        self.assertEqual(self.keys(), ['drawing/a-001/as-built/A-001.jpg'])
        body = self.s3.get_object(Bucket=BUCKET, Key='drawing/a-001/as-built/A-001.jpg')['Body'].read()
        self.assertEqual(body, b'image bytes')

    @override_settings(STORAGES=s3_storages())
    def test_api_returns_expiring_signed_links(self):
        self.upload()
        client = APIClient()
        client.force_authenticate(self.user)
        url = client.get(f'/api/documents/{self.document.pk}/').json()['files'][0]['url']
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        self.assertIn(BUCKET, parsed.netloc + parsed.path)
        self.assertTrue(parsed.path.endswith('/drawing/a-001/as-built/A-001.jpg'))
        self.assertIn('X-Amz-Signature', query)
        self.assertEqual(query['X-Amz-Expires'], ['3600'])

    @override_settings(STORAGES=s3_storages())
    def test_same_name_does_not_overwrite(self):
        self.upload()
        other = Document.objects.create(document_type=self.drawing, title='A-001')
        DocumentFile.objects.create(document=other, kind=self.kind, file=ContentFile(b'second', name='A-001.jpg'))
        self.assertEqual(len(self.keys()), 2)

    @override_settings(STORAGES=s3_storages(location='archive'))
    def test_optional_folder_inside_the_bucket(self):
        self.upload()
        self.assertEqual(self.keys(), ['archive/drawing/a-001/as-built/A-001.jpg'])


@unittest.skipIf(mock_aws is None, 'S3 tests need requirements-dev.txt (django-storages, moto)')
class CopyFilesToStorageTests(TestCase):
    def setUp(self):
        self.local = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.local, ignore_errors=True)
        self.mock = mock_aws()
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.s3 = boto3.client('s3', region_name='us-east-1')
        self.s3.create_bucket(Bucket=BUCKET)

        drawing = DocumentType.objects.create(name='Drawing')
        kind = FileKind.objects.create(document_type=drawing, name='As-Built', viewable=True)
        # two files uploaded while storage was local disk
        with override_settings(MEDIA_ROOT=self.local):
            for title in ['A-001', 'A-002']:
                doc = Document.objects.create(document_type=drawing, title=title)
                DocumentFile.objects.create(document=doc, kind=kind, file=ContentFile(b'x', name=title + '.jpg'))

    def run_command(self, *args):
        out = io.StringIO()
        call_command('copy_files_to_storage', '--source', self.local, *args, stdout=out, stderr=io.StringIO())
        return out.getvalue()

    def keys(self):
        return sorted(o['Key'] for o in self.s3.list_objects_v2(Bucket=BUCKET).get('Contents', []))

    @override_settings(STORAGES=s3_storages())
    def test_dry_run_copies_nothing(self):
        self.assertIn('Would copy 2 file(s)', self.run_command('--dry-run'))
        self.assertEqual(self.keys(), [])

    @override_settings(STORAGES=s3_storages())
    def test_copies_with_the_same_paths_and_skips_existing(self):
        self.assertIn('Copied 2 file(s); 0 already in storage', self.run_command())
        self.assertEqual(self.keys(), ['drawing/a-001/as-built/A-001.jpg', 'drawing/a-002/as-built/A-002.jpg'])
        self.assertIn('Copied 0 file(s); 2 already in storage', self.run_command())

    def test_refuses_when_storage_is_still_the_local_folder(self):
        with override_settings(MEDIA_ROOT=self.local), self.assertRaises(CommandError):
            self.run_command()
