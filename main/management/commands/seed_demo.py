"""
Load an example configuration and sample documents so the viewer has something to show.

The configuration mirrors the original transit-agency setup: drawings, specs, reports and
RFP/RFI/RFQ documents, tagged by contract, facility, discipline -> sub-discipline, service line,
report type and street -> from street -> to street. Everything here can be changed in the admin.
"""
import datetime
import io

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from PIL import Image, ImageDraw

from main.models import Dimension, Document, DocumentFile, DocumentType, FileKind, Value

DOCUMENT_TYPES = {
    # name: [(file kind, opens in viewer)]
    'Drawing': [('As-Built', True), ('Signed and Sealed', True), ('CAD', False)],
    'Specs': [('Conformed', False), ('Bid Set', False)],
    'Report': [('Report', False)],
    'RFP-RFI-RFQ': [('File', False)],
}

# name, parent, required, multiple, document types (empty = all)
DIMENSIONS = [
    ('Contract', None, True, False, []),
    ('Facility', None, False, True, ['Drawing']),
    ('Service Line', None, False, True, ['Drawing', 'Specs', 'Report']),
    ('Discipline', None, False, True, ['Drawing', 'Report', 'RFP-RFI-RFQ']),
    ('Sub-discipline', 'Discipline', False, True, ['Drawing', 'Report', 'RFP-RFI-RFQ']),
    ('Report Type', None, False, False, ['Report']),
    ('Street', None, False, True, ['Drawing', 'Specs']),
    ('From Street', 'Street', False, True, ['Drawing', 'Specs']),
    ('To Street', 'From Street', False, True, ['Drawing', 'Specs']),
]

CONTRACTS = [('C-1234', 'Demo Rail Replacement'), ('C-1300A', 'Demo OCS Upgrade'),
             ('CS-0042', 'Demo Streetscape Project')]
DISCIPLINES = {'Electrical': ['OCS', 'Substation'], 'Track': ['Rail', 'Switches'], 'Civil': ['Streetscape']}
COLORS = [(200, 30, 30), (30, 90, 200), (20, 140, 60)]


def drawing_sheet(label, color, size):
    """A placeholder drawing sheet image with a title block in the bottom-right corner."""
    w, h = size
    image = Image.new('RGB', size, 'white')
    draw = ImageDraw.Draw(image)
    for x in range(0, w, 100):
        draw.line([(x, 0), (x, h)], fill=(225, 225, 235))
    for y in range(0, h, 100):
        draw.line([(0, y), (w, y)], fill=(225, 225, 235))
    draw.rectangle([40, 40, w - 40, h - 40], outline=color, width=6)
    draw.rectangle([w - 500, h - 200, w - 40, h - 40], outline=color, width=4)
    draw.text((w - 480, h - 180), 'DEMO AS-BUILT\n' + label, fill=color)
    draw.line([(200, h // 2), (w - 200, h // 2)], fill=color, width=12)
    draw.line([(w // 2, 150), (w // 2, h - 150)], fill=color, width=12)
    return image


def demo_drawing(label, color, size):
    buffer = io.BytesIO()
    drawing_sheet(label, color, size).save(buffer, 'JPEG')
    return ContentFile(buffer.getvalue(), name=label + '.jpg')


def text_page(title, page, pages, size=(1275, 1650)):
    """A placeholder letter-size document page with a heading and lines of 'text'."""
    image = Image.new('RGB', size, 'white')
    draw = ImageDraw.Draw(image)
    draw.text((110, 110), f'{title}\nPage {page} of {pages}', fill=(20, 20, 20))
    for y in range(260, size[1] - 160, 44):
        draw.line([(110, y), (size[0] - 110 - (y * 37) % 300, y)], fill=(170, 170, 180), width=8)
    return image


def demo_pdf(name, pages):
    """A PDF made from page images."""
    buffer = io.BytesIO()
    pages[0].save(buffer, 'PDF', save_all=True, append_images=pages[1:], resolution=150)
    return ContentFile(buffer.getvalue(), name=name)


def text_pdf(name, title, pages=2):
    return demo_pdf(name, [text_page(title, n, pages) for n in range(1, pages + 1)])


def placeholder_file(name, content):
    return ContentFile(content, name=name)


class Command(BaseCommand):
    help = 'Load an example configuration (document types, dimensions) and sample documents.'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Run even if documents already exist.')

    @transaction.atomic
    def handle(self, *args, force=False, **options):
        if Document.objects.exists() and not force:
            raise CommandError('Documents already exist. Use --force to add the demo data anyway.')

        types, kinds = {}, {}
        for order, (type_name, file_kinds) in enumerate(DOCUMENT_TYPES.items()):
            types[type_name], _ = DocumentType.objects.get_or_create(name=type_name, defaults={'order': order})
            for kind_order, (kind_name, viewable) in enumerate(file_kinds):
                kinds[type_name, kind_name], _ = FileKind.objects.get_or_create(
                    document_type=types[type_name], name=kind_name,
                    defaults={'viewable': viewable, 'order': kind_order})

        dims = {}
        for order, (name, parent, required, multiple, type_names) in enumerate(DIMENSIONS):
            dims[name], _ = Dimension.objects.get_or_create(name=name, defaults={
                'parent': dims.get(parent), 'required': required, 'multiple': multiple, 'order': order})
            dims[name].document_types.set([types[t] for t in type_names])

        def value(dimension, name, code='', parent=None):
            return Value.objects.get_or_create(dimension=dims[dimension], name=name, parent=parent,
                                               defaults={'code': code})[0]

        contracts = [value('Contract', name, code) for code, name in CONTRACTS]
        facilities = [value('Facility', f) for f in ['Green Division', 'Potrero Yard']]
        lines = [value('Service Line', s) for s in ['N Judah', 'T Third', 'F Market']]
        disciplines = {}
        for name, subs in DISCIPLINES.items():
            parent = value('Discipline', name)
            disciplines[name] = (parent, [value('Sub-discipline', s, parent=parent) for s in subs])
        report_type = value('Report Type', 'Geotechnical')
        market = value('Street', 'Market St')
        first = value('From Street', '1st St', parent=market)
        segment_1_2 = value('To Street', '2nd St', code='1234000', parent=first)
        third = value('From Street', '3rd St', parent=market)

        def document(type_name, title, date, values, files):
            doc = Document.objects.create(document_type=types[type_name], title=title, date=date)
            tagged = {v.pk: v for tag in values for v in tag.path()}  # tags imply their parents
            doc.values.set(tagged.values())
            for kind_name, content in files:
                DocumentFile.objects.create(document=doc, kind=kinds[type_name, kind_name], file=content)
            return doc

        sizes = [(1700, 1100), (2200, 1100), (1400, 1100)]  # drawings come in different proportions
        for i, contract in enumerate(contracts):
            date = datetime.date(2015 + i, 5, 1)
            discipline, subs = list(disciplines.values())[i]
            for n in range(1, 4):
                title = f'{contract.code}-{discipline.name[:2].upper()}-{n:03d}'
                files = [('As-Built', demo_drawing(title, COLORS[i], sizes[i]))]
                if n == 1 and i == 0:
                    files.append(('CAD', placeholder_file(title + '.dwg', b'demo')))
                street = third if (i == 2 and n == 2) else segment_1_2
                document('Drawing', title, date,
                         [contract, facilities[i % 2], lines[i], subs[n % len(subs)], street], files)

        # a scanned drawing set delivered as a two-sheet PDF
        sheets = [drawing_sheet(f'C-1300A-TR-004 sheet {n}', COLORS[1], (2200, 1400)) for n in (1, 2)]
        document('Drawing', 'C-1300A-TR-004', datetime.date(2016, 6, 1),
                 [contracts[1], facilities[1], lines[1], disciplines['Track'][1][0], segment_1_2],
                 [('As-Built', demo_pdf('C-1300A-TR-004.pdf', sheets))])

        document('Specs', 'C-1234 Specifications', datetime.date(2015, 1, 1), [contracts[0], lines[0]],
                 [('Conformed', text_pdf('conformed.pdf', 'C-1234 Specifications (conformed)', 3)),
                  ('Bid Set', text_pdf('bid-set.pdf', 'C-1234 Specifications (bid set)', 3))])
        document('Report', 'CS-0042 Geotechnical Report', datetime.date(2017, 2, 1),
                 [contracts[2], disciplines['Civil'][0], report_type], [('Report', text_pdf('geo.pdf', 'Geotechnical Report', 2))])
        document('RFP-RFI-RFQ', 'C-1234 RFI 7', datetime.date(2015, 3, 1),
                 [contracts[0], disciplines['Electrical'][1][0]], [('File', text_pdf('rfi-7.pdf', 'RFI 7', 1))])

        self.stdout.write(self.style.SUCCESS(
            f'Loaded {DocumentType.objects.count()} document types, {Dimension.objects.count()} dimensions, '
            f'{Value.objects.count()} values and {Document.objects.count()} documents.'))
