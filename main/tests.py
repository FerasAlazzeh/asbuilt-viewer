import io
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Dimension, Document, DocumentFile, DocumentType, FileKind, Value

MEDIA = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


class Fixtures:
    """A small configuration: Drawing/Report types, Contract (required, single), Discipline ->
    Sub-discipline, and Report Type (reports only)."""

    @classmethod
    def setUpTestData(cls):
        cls.drawing = DocumentType.objects.create(name='Drawing')
        cls.report = DocumentType.objects.create(name='Report')
        cls.as_built = FileKind.objects.create(document_type=cls.drawing, name='As-Built', viewable=True)
        cls.report_file = FileKind.objects.create(document_type=cls.report, name='Report')

        cls.contract = Dimension.objects.create(name='Contract', required=True, multiple=False, order=0)
        cls.discipline = Dimension.objects.create(name='Discipline', order=1)
        cls.sub = Dimension.objects.create(name='Sub-discipline', parent=cls.discipline, multiple=False, order=2)
        cls.report_type = Dimension.objects.create(name='Report Type', order=3)
        cls.report_type.document_types.set([cls.report])

        cls.c1 = Value.objects.create(dimension=cls.contract, name='Rail', code='C-1')
        cls.c2 = Value.objects.create(dimension=cls.contract, name='OCS', code='C-2')
        cls.electrical = Value.objects.create(dimension=cls.discipline, name='Electrical')
        cls.track = Value.objects.create(dimension=cls.discipline, name='Track')
        cls.ocs = Value.objects.create(dimension=cls.sub, name='OCS', parent=cls.electrical)
        cls.rail = Value.objects.create(dimension=cls.sub, name='Rail', parent=cls.track)
        cls.geo = Value.objects.create(dimension=cls.report_type, name='Geotechnical')

        def doc(title, type_, *values):
            d = Document.objects.create(title=title, document_type=type_)
            d.values.set(values)
            return d

        cls.d1 = doc('A-001', cls.drawing, cls.c1, cls.electrical, cls.ocs)
        cls.d2 = doc('A-002', cls.drawing, cls.c1, cls.track, cls.rail)
        cls.d3 = doc('B-001', cls.drawing, cls.c2, cls.electrical)
        cls.r1 = doc('Geo report', cls.report, cls.c2, cls.geo)
        cls.user = User.objects.create_superuser('admin', 'admin@example.com', 'pw')


class ModelRulesTests(Fixtures, TestCase):
    def test_value_needs_parent_when_dimension_has_one(self):
        with self.assertRaises(ValidationError):
            Value(dimension=self.sub, name='Orphan').full_clean()

    def test_value_parent_must_come_from_parent_dimension(self):
        with self.assertRaises(ValidationError):
            Value(dimension=self.sub, name='Wrong', parent=self.c1).full_clean()

    def test_top_level_value_cannot_have_parent(self):
        with self.assertRaises(ValidationError):
            Value(dimension=self.discipline, name='Nested', parent=self.electrical).full_clean()

    def test_dimension_cannot_be_its_own_ancestor(self):
        self.discipline.parent = self.sub
        with self.assertRaises(ValidationError):
            self.discipline.full_clean()

    def test_value_str_shows_path_and_code(self):
        self.assertEqual(str(self.ocs), 'Electrical › OCS')
        self.assertEqual(str(self.c1), 'C-1 – Rail')

    def test_file_kind_must_match_document_type(self):
        with self.assertRaises(ValidationError):
            DocumentFile(document=self.d1, kind=self.report_file, file='x.pdf').full_clean()


class APITests(Fixtures, TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def titles(self, **params):
        response = self.client.get('/api/documents/', params)
        self.assertEqual(response.status_code, 200)
        return sorted(d['title'] for d in response.json())

    def test_requires_login(self):
        self.assertEqual(APIClient().get('/api/documents/').status_code, 401)

    def test_is_read_only(self):
        self.assertEqual(self.client.post('/api/documents/', {}).status_code, 405)
        self.assertEqual(self.client.delete(f'/api/documents/{self.d1.pk}/').status_code, 405)
        self.assertEqual(self.client.post('/api/dimensions/', {}).status_code, 405)

    def test_filter_by_document_type_and_title_prefix(self):
        self.assertEqual(self.titles(document_type=self.report.pk), ['Geo report'])
        self.assertEqual(self.titles(title='a-'), ['A-001', 'A-002'])

    def test_values_in_different_dimensions_are_anded(self):
        self.assertEqual(self.titles(value=[self.c1.pk, self.electrical.pk]), ['A-001'])

    def test_values_in_same_dimension_are_ored(self):
        self.assertEqual(self.titles(value=[self.ocs.pk, self.rail.pk]), ['A-001', 'A-002'])

    def test_value_matches_documents_tagged_with_descendants(self):
        Document.objects.get(pk=self.d1.pk).values.remove(self.electrical)  # only tagged OCS now
        self.assertEqual(self.titles(value=self.electrical.pk), ['A-001', 'B-001'])

    def test_bad_value_is_rejected(self):
        self.assertEqual(self.client.get('/api/documents/', {'value': 'x'}).status_code, 400)

    def test_values_filter_by_parent(self):
        response = self.client.get('/api/values/', {'parent': self.electrical.pk})
        self.assertEqual([v['name'] for v in response.json()], ['OCS'])

    def test_configuration_endpoints(self):
        types = self.client.get('/api/document-types/').json()
        self.assertEqual(types[0]['file_kinds'][0], {'id': self.as_built.pk, 'name': 'As-Built', 'viewable': True})
        dims = {d['name']: d for d in self.client.get('/api/dimensions/').json()}
        self.assertEqual(dims['Sub-discipline']['parent'], self.discipline.pk)
        self.assertEqual(dims['Report Type']['document_types'], [self.report.pk])



@override_settings(MEDIA_ROOT=MEDIA)
class HomeViewTests(Fixtures, TestCase):
    def setUp(self):
        self.file = DocumentFile.objects.create(document=self.d1, kind=self.as_built, file='a.jpg')
        self.url = f'/api/documents/{self.d1.pk}/files/{self.as_built.pk}/home/'
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_defaults_come_from_the_document_type(self):
        types = {t['name']: t for t in self.client.get('/api/document-types/').json()}
        self.assertEqual((types['Drawing']['home_position'], types['Drawing']['home_zoom']), ('bottom-right', 2.2))
        files = self.client.get(f'/api/documents/{self.d1.pk}/').json()['files']
        self.assertIsNone(files[0]['home'])

    def test_save_and_reset_home_view(self):
        response = self.client.put(self.url, {'x': 0.1, 'y': 0.25, 'zoom': 3}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['home'], {'x': 0.1, 'y': 0.25, 'zoom': 3.0})
        files = self.client.get(f'/api/documents/{self.d1.pk}/').json()['files']
        self.assertEqual(files[0]['home'], {'x': 0.1, 'y': 0.25, 'zoom': 3.0})

        self.assertEqual(self.client.delete(self.url).json(), {'home': None})
        self.file.refresh_from_db()
        self.assertIsNone(self.file.home)

    def test_rejects_values_outside_the_image_or_zoom_range(self):
        for bad in [{'x': 1.5, 'y': 0, 'zoom': 2}, {'x': 0, 'y': -0.1, 'zoom': 2}, {'x': 0, 'y': 0, 'zoom': 9}, {'x': 0}]:
            self.assertEqual(self.client.put(self.url, bad, format='json').status_code, 400, bad)

    def test_unknown_file_is_404(self):
        response = self.client.put(f'/api/documents/{self.d1.pk}/files/{self.report_file.pk}/home/',
                                   {'x': 0, 'y': 0, 'zoom': 2}, format='json')
        self.assertEqual(response.status_code, 404)

    def test_requires_login(self):
        self.assertEqual(APIClient().put(self.url, {'x': 0, 'y': 0, 'zoom': 2}, format='json').status_code, 401)

    def test_logged_in_browser_needs_csrf_token(self):
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.user)
        self.assertEqual(browser.put(self.url, {'x': 0, 'y': 0, 'zoom': 2}, format='json').status_code, 403)

    def test_rest_of_the_api_stays_read_only(self):
        self.assertEqual(self.client.put(f'/api/documents/{self.d1.pk}/', {}, format='json').status_code, 405)

@override_settings(MEDIA_ROOT=MEDIA)
class AdminFormTests(Fixtures, TestCase):
    def setUp(self):
        self.client.force_login(self.user)

    def post(self, **fields):
        data = {
            'document_type': self.drawing.pk, 'title': 'NEW-1', 'date': '',
            'files-TOTAL_FORMS': 0, 'files-INITIAL_FORMS': 0, 'files-MIN_NUM_FORMS': 0, 'files-MAX_NUM_FORMS': 1000,
            f'dimension_{self.contract.pk}': self.c1.pk,
        }
        data.update(fields)
        data = {k: v for k, v in data.items() if v is not None}
        return self.client.post('/admin/main/document/add/', data)

    def test_add_page_has_a_field_per_dimension(self):
        page = self.client.get('/admin/main/document/add/').content.decode()
        for dimension in Dimension.objects.all():
            self.assertIn(f'name="dimension_{dimension.pk}"', page)

    def test_saving_adds_parent_values(self):
        response = self.post(**{f'dimension_{self.sub.pk}': self.ocs.pk})
        self.assertEqual(response.status_code, 302)
        doc = Document.objects.get(title='NEW-1')
        self.assertEqual(set(doc.values.all()), {self.c1, self.ocs, self.electrical})

    def test_required_dimension(self):
        response = self.post(**{f'dimension_{self.contract.pk}': None})
        self.assertContains(response, 'Contract is required.')
        self.assertFalse(Document.objects.filter(title='NEW-1').exists())

    def test_dimension_that_does_not_apply_to_the_type(self):
        response = self.post(**{f'dimension_{self.report_type.pk}': [self.geo.pk]})
        self.assertContains(response, 'Report Type does not apply to Drawing documents.')

    def test_multiple_values_allowed_when_dimension_allows_it(self):
        response = self.post(**{f'dimension_{self.discipline.pk}': [self.electrical.pk, self.track.pk]})
        self.assertEqual(response.status_code, 302)

    def test_single_value_dimension_counts_values_implied_by_sub_values(self):
        self.discipline.multiple = False
        self.discipline.save()
        # Track picked directly, Electrical implied by its sub-discipline OCS: two disciplines
        response = self.post(**{f'dimension_{self.discipline.pk}': self.track.pk,
                                f'dimension_{self.sub.pk}': self.ocs.pk})
        self.assertContains(response, 'Only one Discipline is allowed')

    def test_editing_shows_current_values(self):
        page = self.client.get(f'/admin/main/document/{self.d1.pk}/change/').content.decode()
        self.assertIn(f'<option value="{self.ocs.pk}" selected>', page)


@override_settings(MEDIA_ROOT=MEDIA)
class SeedDemoTests(TestCase):
    def test_seed_demo_loads_and_refuses_twice(self):
        call_command('seed_demo', stdout=open('/dev/null', 'w'))
        self.assertEqual(DocumentType.objects.count(), 4)
        self.assertTrue(Document.objects.filter(title='C-1234-EL-001', files__kind__viewable=True).exists())
        with self.assertRaises(CommandError):
            call_command('seed_demo', stdout=open('/dev/null', 'w'))


class PageTests(TestCase):
    def test_pages_require_login(self):
        for url in ['/asbuilt-viewer/', '/asbuilt-search/']:
            self.assertRedirects(self.client.get(url), '/login/?next=' + url, fetch_redirect_response=False)

    def test_login_returns_to_the_requested_page(self):
        User.objects.create_user('viewer', password='pw')
        response = self.client.post('/login/?next=/asbuilt-search/', {'username': 'viewer', 'password': 'pw'})
        self.assertRedirects(response, '/asbuilt-search/', fetch_redirect_response=False)


@override_settings(MEDIA_ROOT=MEDIA)
class AdminLookTests(Fixtures, TestCase):
    def setUp(self):
        self.client.force_login(self.user)
        DocumentFile.objects.create(document=self.d1, kind=self.as_built,
                                    file=ContentFile(b'jpg', name='A-001.jpg'))

    def test_admin_opens_on_documents(self):
        self.assertRedirects(self.client.get('/admin/'), '/admin/main/document/')

    def test_sidebar_is_grouped(self):
        page = self.client.get('/admin/main/document/').content.decode()
        positions = [page.index(h) for h in ['Open the viewer', 'Setup', 'Tag values', 'Users &amp; access']]
        self.assertEqual(positions, sorted(positions))

    def test_branding_and_viewer_link(self):
        page = self.client.get('/admin/main/document/').content.decode()
        self.assertIn('asbuilt/css/admin.css', page)
        self.assertIn('href="/asbuilt-viewer/"', page)
        self.assertIn('Archive', page)  # app name in breadcrumbs instead of "Main"

    def test_tag_fields_say_which_document_types_they_apply_to(self):
        page = self.client.get(f'/admin/main/document/{self.d1.pk}/change/').content.decode()
        self.assertIn(f'data-document-types="{self.report.pk}"', page)  # Report Type
        self.assertIn('admin-document-form.js', page)

    def test_document_list_shows_thumbnail_and_file_links(self):
        page = self.client.get('/admin/main/document/').content.decode()
        self.assertIn('class="admin-thumb"', page)
        self.assertIn('>As-Built</a>', page)

    def test_change_page_previews_image_and_links_to_viewer(self):
        page = self.client.get(f'/admin/main/document/{self.d1.pk}/change/').content.decode()
        self.assertIn('class="admin-preview"', page)
        self.assertIn(f'href="/asbuilt-viewer/?document={self.d1.pk}"', page)


@override_settings(MEDIA_ROOT=MEDIA)
class BulkUploadTests(Fixtures, TestCase):
    url = '/admin/main/document/bulk-upload/'

    def setUp(self):
        self.client.force_login(self.user)

    def post(self, files, ajax=True, **fields):
        data = {'document_type': self.drawing.pk, 'kind': self.as_built.pk, 'date': '2020-01-02',
                f'dimension_{self.contract.pk}': self.c2.pk, 'files': files}
        data.update(fields)
        data = {k: v for k, v in data.items() if v is not None}
        headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'} if ajax else {}
        return self.client.post(self.url, data, **headers)

    def upload(self, name, content=b'img'):
        return SimpleUploadedFile(name, content, content_type='image/jpeg')

    def test_page_renders_with_a_field_per_dimension(self):
        page = self.client.get(self.url).content.decode()
        for dimension in Dimension.objects.all():
            self.assertIn(f'name="dimension_{dimension.pk}"', page)
        self.assertIn('data-document-type=', page)  # file kind options say their type

    def test_creates_one_document_per_file_titled_from_the_name(self):
        response = self.post([self.upload('C-100.jpg'), self.upload('C-101.JPG')],
                             **{f'dimension_{self.sub.pk}': self.ocs.pk})
        results = response.json()['results']
        self.assertEqual([r['status'] for r in results], ['created', 'created'])
        doc = Document.objects.get(title='C-100')
        self.assertEqual(doc.document_type, self.drawing)
        self.assertEqual(str(doc.date), '2020-01-02')
        self.assertEqual(set(doc.values.all()), {self.c2, self.ocs, self.electrical})  # parent added too
        self.assertEqual(doc.files.get().kind, self.as_built)
        self.assertTrue(Document.objects.filter(title='C-101').exists())

    def test_adds_file_to_existing_document_and_skips_if_it_has_one(self):
        signed = FileKind.objects.create(document_type=self.drawing, name='Signed')
        first = self.post([self.upload('A-001.jpg')], kind=signed.pk).json()['results'][0]
        self.assertEqual(first['status'], 'added')
        self.assertEqual(self.d1.files.get().kind, signed)
        self.assertEqual(set(self.d1.values.all()), {self.c1, self.electrical, self.ocs})  # tags unchanged
        again = self.post([self.upload('A-001.jpg')], kind=signed.pk).json()['results'][0]
        self.assertEqual(again['status'], 'skipped')
        self.assertEqual(self.d1.files.count(), 1)

    def test_tag_rules_are_checked(self):
        response = self.post([self.upload('X.jpg')], **{f'dimension_{self.contract.pk}': None})
        self.assertEqual(response.status_code, 400)
        self.assertIn('Contract is required.', response.json()['errors'][f'dimension_{self.contract.pk}'])
        self.assertFalse(Document.objects.filter(title='X').exists())

    def test_file_kind_must_belong_to_the_type(self):
        response = self.post([self.upload('X.jpg')], kind=self.report_file.pk)
        self.assertEqual(response.status_code, 400)
        self.assertIn('kind', response.json()['errors'])

    def test_works_without_javascript(self):
        response = self.post([self.upload('N-1.jpg'), self.upload('N-2.jpg')], ajax=False)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Created N-1.')
        self.assertContains(response, 'Created N-2.')

    def test_needs_add_permission(self):
        User.objects.create_user('staff', password='pw', is_staff=True)
        self.client.force_login(User.objects.get(username='staff'))
        self.assertEqual(self.client.get(self.url).status_code, 403)


@override_settings(MEDIA_ROOT=MEDIA)
class SampleArchiveTests(TestCase):
    def test_small_sample_archive_loads_and_resets(self):
        call_command('load_sample_archive', '--small', '--no-uploads', stdout=io.StringIO())
        drawings = Document.objects.filter(document_type__name='Drawing')
        self.assertTrue(drawings.filter(title='C2101-TK-101').exists())
        sheet = drawings.get(title='C2101-TK-101')
        self.assertEqual({f.kind.name for f in sheet.files.all()} - {'CAD'}, {'As-Built'})
        self.assertIn('Embarcadero Track Replacement', [v.name for v in sheet.values.all()])
        self.assertTrue(Document.objects.filter(document_type__name='RFP-RFI-RFQ').exists())
        self.assertTrue(Document.objects.filter(document_type__name='Specs').exists())
        # a second load without --reset is refused; with --reset it replaces everything
        with self.assertRaises(CommandError):
            call_command('load_sample_archive', '--small', '--no-uploads', stdout=io.StringIO())
        count = Document.objects.count()
        call_command('load_sample_archive', '--small', '--no-uploads', '--reset', stdout=io.StringIO())
        self.assertEqual(Document.objects.count(), count)
