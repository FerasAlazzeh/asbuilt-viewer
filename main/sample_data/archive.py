"""
The sample archive: six fictional contracts for the fictional Bay City Transit Authority, each with a
drawing set, specifications and RFIs, plus a few reports. Everything is invented; documents are
marked "SAMPLE DATA - FICTIONAL - NOT FOR CONSTRUCTION".
"""
import io
import random

from django.core.files.base import ContentFile

from ..models import Dimension, Document, DocumentFile, DocumentType, FileKind, Value
from . import pages as letter
from .dxf import track_plan_dxf
from .sheets import render_sheet

# sheet kind -> drawing number prefix
PREFIX = {'cover': 'T', 'notes': 'G', 'track': 'TK', 'ocs': 'E', 'streetscape': 'C', 'structural': 'S',
          'signals': 'SG', 'single_line': 'E', 'building': 'A'}
PLAN_KINDS = {'track', 'ocs', 'streetscape', 'signals'}
CAD_KINDS = {'track', 'ocs', 'streetscape', 'signals', 'structural', 'building'}

CONTRACTS = [
    dict(code='C-2101', name='Embarcadero Track Replacement', year=2016, engineer='R. SAMPLE, PE',
         lines=['F Market', 'T Third'], facility=None, spec='track', signed=False,
         street='The Embarcadero', segments=[('Mission St', 'Howard St'), ('Howard St', 'Folsom St'),
                                             ('Folsom St', 'Harrison St')],
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('track', 'Track Plan Sta 10+00 to 22+00', 'Rail'),
                 ('track', 'Track Plan Sta 22+00 to 34+00', 'Rail'),
                 ('track', 'Track Plan Sta 34+00 to 46+00', 'Special Trackwork'),
                 ('ocs', 'OCS Layout Sta 10+00 to 28+00', 'OCS'), ('ocs', 'OCS Layout Sta 28+00 to 46+00', 'OCS'),
                 ('structural', 'Track Slab Sections and Details', 'Foundations'),
                 ('streetscape', 'Pavement Restoration Plan', 'Streetscape')]),
    dict(code='C-2154', name='Market Street OCS Rehabilitation', year=2018, engineer='L. EXAMPLE, PE',
         lines=['F Market'], facility=None, spec='ocs', signed=True,
         street='Market St', segments=[('1st St', '2nd St'), ('2nd St', '3rd St'), ('3rd St', '4th St'),
                                       ('4th St', '5th St')],
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('ocs', 'OCS Layout 1st St to 2nd St', 'OCS'), ('ocs', 'OCS Layout 2nd St to 3rd St', 'OCS'),
                 ('ocs', 'OCS Layout 3rd St to 4th St', 'OCS'), ('ocs', 'OCS Layout 4th St to 5th St', 'OCS'),
                 ('structural', 'OCS Pole Foundation Details', 'Foundations'),
                 ('single_line', 'Feeder Single-Line Diagram', 'Feeders')]),
    dict(code='C-2208', name='Green Division Maintenance Shop Upgrades', year=2019, engineer='M. PLACEHOLDER, PE',
         lines=['J Church', 'K Ingleside'], facility='Green Division', spec='building', signed=False,
         street=None, segments=[],
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('building', 'Maintenance Shop Floor Plan', 'Building'),
                 ('building', 'Inspection Pit Plan', 'Building'),
                 ('structural', 'Pit Wall Sections', 'Foundations'),
                 ('single_line', 'Shop Power Single-Line Diagram', 'Feeders')]),
    dict(code='C-2240', name='Sunset Tunnel Seismic Retrofit', year=2020, engineer='K. TESTCASE, SE',
         lines=['N Judah'], facility='Sunset Tunnel East Portal', spec='structural', signed=True,
         street='Duboce Ave', segments=[('Church St', 'Noe St')], record_set=True,
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('structural', 'East Portal Wall Retrofit Sections', 'Seismic Retrofit'),
                 ('structural', 'Tunnel Liner Strengthening Details', 'Seismic Retrofit'),
                 ('structural', 'Portal Foundation Details', 'Foundations'),
                 ('track', 'Track Protection Plan', 'Rail'),
                 ('ocs', 'Temporary OCS Support Plan', 'OCS')]),
    dict(code='C-2275', name='Taraval Streetscape and Boarding Islands', year=2021, engineer='D. FICTIONAL, PE',
         lines=['L Taraval'], facility=None, spec='civil', signed=False,
         street='Taraval St', segments=[('19th Ave', '22nd Ave'), ('22nd Ave', '26th Ave'),
                                        ('26th Ave', '30th Ave'), ('30th Ave', '35th Ave')],
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('streetscape', 'Streetscape Plan 19th Ave to 22nd Ave', 'Streetscape'),
                 ('streetscape', 'Streetscape Plan 22nd Ave to 26th Ave', 'Streetscape'),
                 ('streetscape', 'Streetscape Plan 26th Ave to 30th Ave', 'Streetscape'),
                 ('streetscape', 'Drainage Plan 30th Ave to 35th Ave', 'Drainage'),
                 ('track', 'Track Plan 19th Ave to 26th Ave', 'Rail'),
                 ('track', 'Track Plan 26th Ave to 35th Ave', 'Rail')]),
    dict(code='C-2310', name='Van Ness Substation Modernization', year=2022, engineer='S. NOTREAL, PE',
         lines=['J Church', 'N Judah', 'K Ingleside'], facility='Van Ness Substation', spec='electrical',
         signed=True, street='Van Ness Ave', segments=[('Market St', 'Mission St')],
         sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                 ('single_line', 'Substation Single-Line Diagram', 'Substation'),
                 ('single_line', 'Rectifier and DC Switchgear Diagram', 'Substation'),
                 ('building', 'Substation Equipment Layout', 'Building'),
                 ('signals', 'Train Control Interface Plan', 'Train Control')]),
]

# sub-discipline -> discipline
DISCIPLINES = {'Rail': 'Track', 'Special Trackwork': 'Track', 'OCS': 'Traction Power', 'Feeders': 'Traction Power',
               'Substation': 'Traction Power', 'Streetscape': 'Civil', 'Drainage': 'Civil',
               'Foundations': 'Structural', 'Seismic Retrofit': 'Structural', 'Building': 'Architectural',
               'Train Control': 'Signals'}

REPORTS = [
    ('C-2240', 'Geotechnical', 'Geotechnical Investigation Report', 'geotech', 'Foundations'),
    ('C-2208', 'Hazardous Materials', 'Hazardous Materials Survey', 'hazmat', 'Building'),
    ('C-2275', 'Traffic Study', 'Transit Signal Priority Traffic Study', 'study', 'Streetscape'),
    ('C-2154', 'Structural Assessment', 'OCS Pole Condition Assessment', 'study', 'OCS'),
]

RFIS = {
    'C-2101': [('Rail fastening spacing on 82 ft curve', 'Special Trackwork',
                'Drawing TK-103 shows fastener spacing of 30 inches, but Section 34 11 26 requires 24 inches on '
                'curves under 100 ft radius. Which governs?', 'Use 24 inch spacing throughout the curve.',
                'Section 34 11 26 governs. Install fasteners at 24 inches on center on the 82 ft curve.'),
               ('Storm drain conflict at Sta 14+50', 'Rail',
                'Existing 18 inch storm drain at Sta 14+50 is 2 ft higher than shown and conflicts with the '
                'crossover ballast section.', 'Shift crossover 4 ft east.',
                'Approved. Shift the crossover 4 ft east and record the change on the as-built drawings.')],
    'C-2154': [('Pole P-23 foundation conflicts with sewer', 'Foundations',
                'Potholing shows a 12 inch sewer within the footprint of the pole P-23 foundation.',
                'Relocate pole 3 ft west and add a span wire turnbuckle.',
                'Relocate P-23 3 ft west. Revised foundation detail attached as Sketch SK-07.'),
               ('Feeder conduit size at manhole MH-4', 'Feeders',
                'The single-line diagram calls for 4 inch conduit but manhole MH-4 has only 3 inch knockouts.',
                'Core new 4 inch openings.', 'Core new 4 inch openings and seal per Detail 5/E-501.'),
               ('Contact wire height at 3rd St crossing', 'OCS',
                'Clearance survey shows 18 ft 2 in to the contact wire, below the 18 ft 6 in minimum.',
                'Raise the cross-span attachment 6 inches.', 'Raise attachment height. No cost impact.')],
    'C-2208': [('Pit drain invert elevation', 'Building',
                'Pit 2 drain invert on Sheet A-102 is 0.4 ft lower than the existing sewer connection.',
                'Add a sump pump.', 'Provide a duplex sump pump; see revised plumbing sheet.')],
    'C-2240': [('Rebar congestion at portal wall', 'Seismic Retrofit',
                'Detail 3/S-301 shows #9 bars at 6 inches each way plus dowels, leaving under 1 inch clear.',
                'Substitute #8 bars at 5 inches.', 'Substitution accepted. Maintain the same steel area.'),
               ('Liner core sample strength', 'Seismic Retrofit',
                'Core samples from the tunnel liner tested at 2,400 psi, below the 3,000 psi assumed in design.',
                'Request engineer review of anchor capacity.',
                'Increase anchor embedment to 10 inches. Revised detail issued in Addendum 3.')],
    'C-2275': [('Boarding island ramp slope', 'Streetscape',
                'Field-measured ramp slope at the 22nd Ave island is 8.9%, exceeding the 8.33% maximum.',
                'Extend the ramp 2 ft.', 'Extend the ramp to meet 8.33% maximum. Record on as-builts.'),
               ('Catch basin relocation at 30th Ave', 'Drainage',
                'New catch basin at 30th Ave conflicts with the existing gas service.',
                'Move basin 5 ft north.', 'Approved as suggested.')],
    'C-2310': [('Rectifier transformer delivery delay', 'Substation',
                'Manufacturer has advised a 14 week delay in rectifier transformer delivery.',
                'Install temporary power to keep the existing substation in service.',
                'Approved. Maintain existing substation in service until cutover.'),
               ('Axle counter cable routing', 'Train Control',
                'Cable tray shown on SG-101 is full. Request alternate routing for axle counter cables.',
                'Install a new 2 inch conduit along the north wall.', 'Approved. Add conduit per sketch SK-12.')],
}

GENERAL_NOTES = [
    'All work shall conform to the Standard Specifications of the Authority and these Special Provisions.',
    'The Contractor shall verify all existing dimensions and conditions in the field before starting work.',
    'Locations of existing underground utilities are approximate. Pothole utilities before excavation.',
    'Maintain revenue service on at least one track at all times unless a shutdown is approved in writing.',
    'Protect existing OCS poles, signal equipment and survey monuments. Replace in kind if damaged.',
    'All concrete shall have a minimum 28-day compressive strength of 4,000 psi unless otherwise noted.',
    'Reinforcing steel shall conform to ASTM A706 Grade 60.',
    'Restore all pavement, striping and curb ramps disturbed by the work to match existing.',
    'Coordinate all track shutdowns with Rail Operations a minimum of 14 days in advance.',
    'As-built changes shall be marked in red on a field set and submitted at substantial completion.',
]

KEYNOTES = {
    'track': ['REMOVE EXISTING RAIL, TIES AND BALLAST.', 'INSTALL 115 RE RAIL ON CONCRETE TIES AT 30" O.C.',
              'PROTECT EXISTING OCS POLE IN PLACE.', 'INSTALL INSULATED JOINT, SEE DETAIL 4/TK-501.',
              'RESTORE PAVEMENT TO MATCH EXISTING.'],
    'ocs': ['REMOVE EXISTING WOOD POLE AND FOUNDATION.', 'INSTALL NEW STEEL POLE ON DRILLED PIER, SEE S-501.',
            'TRANSFER SPAN WIRE TO NEW POLE.', 'INSTALL SECTION INSULATOR.', 'BOND POLE TO GROUND ROD.'],
    'streetscape': ['CONSTRUCT ADA BOARDING ISLAND PER DETAIL 2/C-501.', 'INSTALL DETECTABLE WARNING SURFACE.',
                    'RELOCATE CATCH BASIN.', 'PLANT STREET TREE IN 4\'x6\' WELL.', 'INSTALL HIGH-VISIBILITY CROSSWALK.'],
    'signals': ['INSTALL WAYSIDE SIGNAL ON NEW FOUNDATION.', 'INSTALL AXLE COUNTER HEAD.',
                'PULL TRAIN CONTROL CABLE IN EXISTING DUCT.', 'TEST AND COMMISSION INTERLOCKING.'],
}

RED_LINES = ['AS-BUILT: CROSSOVER SHIFTED 4 FT EAST TO CLEAR STORM DRAIN', 'FIELD CHANGE: 2 ADDITIONAL TIES',
             'AS-BUILT: POLE RELOCATED 3 FT WEST (RFI 001)', 'FIELD CHANGE: FOOTING DEEPENED 18 IN',
             'AS-BUILT: CATCH BASIN MOVED 5 FT NORTH', 'NOT INSTALLED - DELETED BY CCO 7',
             'AS-BUILT: CONDUIT ROUTED ALONG NORTH WALL', 'FIELD VERIFIED - NO CHANGE']

PEOPLE = ['JRL', 'MKT', 'DSW', 'PGH', 'ACN', 'RBV', 'LTE', 'KMO', 'SHW', 'EPD']


def describe_sheets(contract, rng):
    """The sheets of a contract's drawing set, as dicts the renderer understands."""
    year = contract['year']
    counters, sheets = {}, []
    entries = contract['sheets']
    for i, (kind, title, sub) in enumerate(entries, 1):
        prefix = PREFIX[kind]
        counters[prefix] = counters.get(prefix, 100 if kind not in ('cover', 'notes') else 0) + 1
        number = f"{contract['code'].replace('-', '')}-{prefix}-{counters[prefix]:03d}"
        segment = contract['segments'][(i - 3) % len(contract['segments'])] if contract['segments'] else None
        cross = list(segment) + ['Midblock'] if segment else ['A St', 'B St', 'C St']
        sheets.append(dict(
            kind=kind, title=title, sub=sub, number=number, index=i, count=len(entries),
            project=contract['name'], contract=contract['code'], engineer=contract['engineer'],
            signed=False, date=f'03/{year}', as_built_date=f'{rng.randint(1, 12):02d}/{rng.randint(1, 28):02d}/{year + 2}',
            scale={'cover': 'NONE', 'notes': 'NONE', 'single_line': 'NONE', 'signals': 'NTS'}.get(kind, '1" = 20\''),
            revisions=[('0', f'03/{year}', 'ISSUED FOR BID'), ('1', f'{rng.randint(4, 9):02d}/{year}', 'ADDENDUM 1'),
                       ('A', f'{rng.randint(1, 12):02d}/{year + 2}', 'AS-BUILT')],
            designed=rng.choice(PEOPLE), drawn=rng.choice(PEOPLE), checked=rng.choice(PEOPLE),
            approved=rng.choice(PEOPLE),
            streets={'main': contract['street'] or contract['facility'] or 'Site', 'cross': cross},
            segment=segment if kind in PLAN_KINDS else None,
            station=1000 + 1200 * max(0, i - 3), first_pole=10 + 20 * i,
            keynotes=rng.sample(KEYNOTES.get(kind, KEYNOTES['track']), 4),
            notes=rng.sample(GENERAL_NOTES, 8),
            red_lines=rng.sample(RED_LINES, rng.choice([1, 2])),
            section='ABC'[i % 3], section_title=title.upper(),
        ))
    rows = [(s['number'], s['title']) for s in sheets]
    for s in sheets:
        s['index_rows'] = rows
    return sheets


def jpeg(image, name, quality=82):
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=quality, optimize=True)
    return ContentFile(buffer.getvalue(), name=name)


def pdf(images, name, resolution=92, scale=1.0):
    if scale != 1.0:
        images = [im.resize((int(im.width * scale), int(im.height * scale))) for im in images]
    buffer = io.BytesIO()
    images[0].save(buffer, 'PDF', save_all=True, append_images=images[1:], resolution=resolution * scale)
    return ContentFile(buffer.getvalue(), name=name)


class ArchiveBuilder:
    """Creates the configuration, tag values and documents of the sample archive."""

    def __init__(self, contracts, log=print, seed=2024):
        self.contracts = contracts
        self.log = log
        self.seed = seed

    # -------------------------------------------------------------- configuration and tags

    def configure(self):
        from ..management.commands.seed_demo import DIMENSIONS, DOCUMENT_TYPES

        self.types, self.kinds = {}, {}
        for order, (type_name, file_kinds) in enumerate(DOCUMENT_TYPES.items()):
            home = 'bottom-right' if type_name == 'Drawing' else 'sheet'
            self.types[type_name], _ = DocumentType.objects.update_or_create(
                name=type_name, defaults={'order': order, 'home_position': home})
            for kind_order, (kind_name, viewable) in enumerate(file_kinds):
                self.kinds[type_name, kind_name], _ = FileKind.objects.get_or_create(
                    document_type=self.types[type_name], name=kind_name,
                    defaults={'viewable': viewable, 'order': kind_order})
        self.dims = {}
        for order, (name, parent, required, multiple, type_names) in enumerate(DIMENSIONS):
            self.dims[name], _ = Dimension.objects.get_or_create(name=name, defaults={
                'parent': self.dims.get(parent), 'required': required, 'multiple': multiple, 'order': order})
            self.dims[name].document_types.set([self.types[t] for t in type_names])

    def value(self, dimension, name, code='', parent=None):
        return Value.objects.get_or_create(dimension=self.dims[dimension], name=name, parent=parent,
                                           defaults={'code': code})[0]

    def street_values(self, contract):
        """Street -> From Street -> To Street values for the contract's segments."""
        if not contract['street']:
            return None, []
        street = self.value('Street', contract['street'])
        segments = []
        for a, b in contract['segments']:
            frm = self.value('From Street', a, parent=street)
            segments.append(self.value('To Street', b, parent=frm))
        return street, segments

    def contract_tags(self, contract):
        tags = [self.value('Contract', contract['name'], code=contract['code'])]
        tags += [self.value('Service Line', line) for line in contract['lines']]
        return tags

    def discipline(self, sub):
        parent = self.value('Discipline', DISCIPLINES[sub])
        return self.value('Sub-discipline', sub, parent=parent)

    def create(self, type_name, title, date, tags, files):
        document = Document.objects.create(document_type=self.types[type_name], title=title, date=date)
        document.values.set({v.pk: v for tag in tags for v in tag.path()}.values())
        for kind_name, content in files:
            DocumentFile.objects.create(document=document, kind=self.kinds[type_name, kind_name], file=content)
        return document

    # -------------------------------------------------------------- documents

    def build(self):
        import datetime

        self.configure()
        count = 0
        for contract in self.contracts:
            rng = random.Random(f"{self.seed}-{contract['code']}")
            date = datetime.date(contract['year'] + 2, rng.randint(1, 12), rng.randint(1, 28))
            base = self.contract_tags(contract)
            street, segments = self.street_values(contract)
            facility = [self.value('Facility', contract['facility'])] if contract['facility'] else []
            sheets = describe_sheets(contract, rng)
            self.log(f"{contract['code']} {contract['name']}: {len(sheets)} sheets")
            record_set = []
            for sheet in sheets:
                image = render_sheet(sheet, random.Random(sheet['number']))
                files = [('As-Built', jpeg(image, sheet['number'] + '.jpg'))]
                if contract['signed']:
                    signed = render_sheet(dict(sheet, signed=True), random.Random(sheet['number']), as_built=False)
                    files.append(('Signed and Sealed', pdf([signed], sheet['number'] + '-SIGNED.pdf', scale=0.8)))
                    if contract.get('record_set'):
                        record_set.append(signed)
                if sheet['kind'] in CAD_KINDS and rng.random() < 0.6:
                    files.append(('CAD', ContentFile(track_plan_dxf(sheet), name=sheet['number'] + '.dxf')))
                tags = base + facility
                if sheet['sub']:
                    tags.append(self.discipline(sheet['sub']))
                if sheet['segment'] and segments:
                    tags.append(segments[contract['segments'].index(sheet['segment'])])
                elif street:
                    tags.append(street)
                self.create('Drawing', sheet['number'], date, tags, files)
                count += 1
            if record_set:
                # the whole signed set as one multi-page PDF, as consultants often deliver it
                self.create('Drawing', contract['code'].replace('-', '') + '-RECORD-SET', date, base + facility,
                            [('As-Built', pdf(record_set, contract['code'] + '-record-set.pdf', scale=0.8))])
                count += 1

            # specifications
            spec_files = [('Conformed', pdf(letter.specification_pages(contract['code'], contract['name'],
                                                                       contract['spec'], f"March {contract['year']}",
                                                                       'Conformed'),
                                            'conformed-specifications.pdf', resolution=150))]
            if contract['year'] % 2 == 0:
                spec_files.append(('Bid Set', pdf(letter.specification_pages(
                    contract['code'], contract['name'], contract['spec'], f"January {contract['year']}", 'Bid Set'),
                    'bid-set-specifications.pdf', resolution=150)))
            self.create('Specs', f"{contract['code']} Specifications", datetime.date(contract['year'], 3, 1),
                        base + ([street] if street else []), spec_files)
            count += 1

            # RFIs
            for n, (subject, sub, question, suggestion, response) in enumerate(RFIS.get(contract['code'], []), 1):
                asked = datetime.date(contract['year'] + 1, rng.randint(1, 12), rng.randint(1, 20))
                answered = asked + datetime.timedelta(days=rng.randint(3, 14))
                page = letter.rfi_page(contract['code'], contract['name'], n, subject, question, suggestion,
                                       response, asked.strftime('%m/%d/%Y'), answered.strftime('%m/%d/%Y'))
                self.create('RFP-RFI-RFQ', f"{contract['code']} RFI {n:03d} - {subject}", asked,
                            [base[0], self.discipline(sub)], [('File', pdf([page], f'rfi-{n:03d}.pdf', resolution=150))])
                count += 1

        # reports
        by_code = {c['code']: c for c in self.contracts}
        for code, report_type, title, kind, sub in REPORTS:
            contract = by_code.get(code)
            if contract is None:
                continue
            rng = random.Random(f'{self.seed}-{code}-{title}')
            date_text = f"June {contract['year']}"
            if kind == 'geotech':
                images = letter.geotechnical_report_pages(code, contract['name'], date_text, rng)
            elif kind == 'hazmat':
                images = letter.hazmat_survey_pages(code, contract['name'], date_text, rng)
            else:
                images = letter.study_report_pages(code, contract['name'], date_text, rng, title, report_type.lower())
            self.create('Report', f'{code} {title}', datetime.date(contract['year'], 6, 1),
                        [self.contract_tags(contract)[0], self.value('Report Type', report_type), self.discipline(sub)],
                        [('Report', pdf(images, 'report.pdf', resolution=150))])
            count += 1
        return count


# ------------------------------------------------------------------ loose files for trying uploads

NEW_CONTRACT = dict(code='C-2342', name='Judah Street Rail Replacement', year=2023, engineer='T. SAMPLE, PE',
                    lines=['N Judah'], facility=None, spec='track', signed=False, street='Judah St',
                    segments=[('19th Ave', '22nd Ave'), ('22nd Ave', '28th Ave'), ('28th Ave', '34th Ave')],
                    sheets=[('cover', 'Title Sheet', None), ('notes', 'General Notes', None),
                            ('track', 'Track Plan 19th Ave to 22nd Ave', 'Rail'),
                            ('track', 'Track Plan 22nd Ave to 28th Ave', 'Rail'),
                            ('track', 'Track Plan 28th Ave to 34th Ave', 'Rail'),
                            ('ocs', 'OCS Layout 19th Ave to 28th Ave', 'OCS'),
                            ('ocs', 'OCS Layout 28th Ave to 34th Ave', 'OCS'),
                            ('streetscape', 'Boarding Island Plan', 'Streetscape')])

UPLOADS_README = """Sample files for trying uploads (all fictional)
================================================

new-contract-C-2342/
    The drawing set for a contract that isn't in the archive yet. In the admin, open
    "Upload documents", choose Document type: Drawing, File kind: As-Built, Contract:
    "C-2342 - Judah Street Rail Replacement" (already created for you) and any other tags,
    then drop in the .jpg files. Each becomes a document named after its file.
    There is also a .pdf (a two-sheet set) and .dxf CAD files to try other file kinds.

signed-sheets-for-C-2101/
    Signed and sealed PDFs for drawings that already exist. Upload them with File kind
    "Signed and Sealed": they are added to the existing drawings instead of creating new ones.
    Upload them a second time to see them skipped.

Or open any drawing in the admin and drag these files onto its Files section.
"""


def export_uploads(directory, builder, log=print):
    """Write loose sample files to `directory` (not loaded into the archive) for trying the upload pages."""
    import pathlib

    directory = pathlib.Path(directory)
    new_dir = directory / 'new-contract-C-2342'
    signed_dir = directory / 'signed-sheets-for-C-2101'
    new_dir.mkdir(parents=True, exist_ok=True)
    signed_dir.mkdir(parents=True, exist_ok=True)
    (directory / 'README.txt').write_text(UPLOADS_README)

    # make the new contract's tag values exist so it can be picked when uploading
    builder.contract_tags(NEW_CONTRACT)
    builder.street_values(NEW_CONTRACT)

    rng = random.Random('uploads')
    sheets = describe_sheets(NEW_CONTRACT, rng)
    images = []
    for sheet in sheets:
        image = render_sheet(sheet, random.Random(sheet['number']))
        images.append(image)
        image.save(new_dir / f"{sheet['number']}.jpg", 'JPEG', quality=82, optimize=True)
        if sheet['kind'] in ('track', 'ocs'):
            (new_dir / f"{sheet['number']}.dxf").write_bytes(track_plan_dxf(sheet))
    (new_dir / 'C2342-TK-SET.pdf').write_bytes(pdf(images[2:4], 'set.pdf', scale=0.8).read())

    c2101 = next(c for c in CONTRACTS if c['code'] == 'C-2101')
    for sheet in describe_sheets(c2101, random.Random(f"{builder.seed}-C-2101"))[2:6]:
        signed = render_sheet(dict(sheet, signed=True), random.Random(sheet['number']), as_built=False)
        (signed_dir / f"{sheet['number']}.pdf").write_bytes(pdf([signed], 'x.pdf', scale=0.8).read())
    log(f'Wrote sample upload files to {directory}')
