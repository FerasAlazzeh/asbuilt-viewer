"""
Render fictional letter-size documents (specifications, reports, RFIs) as page images with Pillow.
Pages are 8.5" x 11" at 150 dpi, laid out like typical agency documents.
"""
from PIL import Image, ImageDraw

from .sheets import AGENCY, BLUE, DISCLAIMER, FAINT, INK, RED, text, wrap

PW, PH = 1275, 1650
LEFT, RIGHT, TOP, BOTTOM = 130, 1275 - 130, 140, 1650 - 120


def page(header, footer):
    image = Image.new('RGB', (PW, PH), 'white')
    draw = ImageDraw.Draw(image)
    text(draw, (LEFT, 70), header, 18, fill=FAINT)
    draw.line([(LEFT, 100), (RIGHT, 100)], fill=FAINT, width=1)
    draw.line([(LEFT, PH - 95), (RIGHT, PH - 95)], fill=FAINT, width=1)
    text(draw, (LEFT, PH - 80), footer, 18, fill=FAINT)
    text(draw, (RIGHT, PH - 80), DISCLAIMER, 14, fill=RED, anchor='ra')
    return image, draw


def paragraph(draw, y, value, size=24, indent=0, bold=False):
    for line in wrap(value, size, RIGHT - LEFT - indent):
        text(draw, (LEFT + indent, y), line, size, bold=bold)
        y += size + 12
    return y + 8


class Pages:
    """Collects page images, starting a new page when the current one is full."""

    def __init__(self, header, footer_prefix):
        self.header, self.footer_prefix, self.pages = header, footer_prefix, []
        self.new_page()

    def new_page(self):
        self.image, self.draw = page(self.header, f'{self.footer_prefix} - {len(self.pages) + 1}')
        self.pages.append(self.image)
        self.y = TOP

    def need(self, height):
        if self.y + height > BOTTOM:
            self.new_page()

    def paragraph(self, value, size=24, indent=0, bold=False):
        lines = wrap(value, size, RIGHT - LEFT - indent)
        self.need(len(lines) * (size + 12) + 8)
        self.y = paragraph(self.draw, self.y, value, size, indent, bold)

    def heading(self, value, size=28):
        self.need(size * 3)
        self.y += 10
        text(self.draw, (LEFT, self.y), value, size, bold=True)
        self.y += size + 22

    def table(self, columns, rows, widths, size=20):
        x_positions = [LEFT]
        for w in widths[:-1]:
            x_positions.append(x_positions[-1] + w)
        self.need(size * 4)
        self.draw.rectangle([LEFT, self.y - 6, RIGHT, self.y + size + 10], fill=(235, 238, 244))
        for x, label in zip(x_positions, columns):
            text(self.draw, (x + 8, self.y), label, size, bold=True)
        self.y += size + 20
        for row in rows:
            cells = [wrap(str(value), size, w - 16) for value, w in zip(row, widths)]
            height = max(len(c) for c in cells) * (size + 8) + 10
            self.need(height)
            for x, lines in zip(x_positions, cells):
                for i, line in enumerate(lines):
                    text(self.draw, (x + 8, self.y + i * (size + 8)), line, size)
            self.y += height
            self.draw.line([(LEFT, self.y - 4), (RIGHT, self.y - 4)], fill=(225, 225, 230), width=1)
        self.y += 20


def cover_page(title_lines, subtitle, contract, date, extra=()):
    image, draw = page(AGENCY, 'Cover')
    y = 420
    text(draw, (PW / 2, 260), AGENCY, 34, anchor='mm', bold=True)
    for line in title_lines:
        text(draw, (PW / 2, y), line, 46, anchor='mm', bold=True)
        y += 70
    text(draw, (PW / 2, y + 40), subtitle, 34, anchor='mm', fill=BLUE)
    text(draw, (PW / 2, y + 120), 'CONTRACT ' + contract, 30, anchor='mm')
    text(draw, (PW / 2, y + 170), date, 26, anchor='mm', fill=FAINT)
    yy = y + 280
    for line in extra:
        text(draw, (PW / 2, yy), line, 24, anchor='mm')
        yy += 40
    return image


# ------------------------------------------------------------------ specifications

SECTIONS = {
    'track': [('34 11 13', 'Track Rails'), ('34 11 26', 'Track Fastening'), ('34 11 33', 'Concrete Ties')],
    'ocs': [('34 21 16', 'Overhead Contact System'), ('34 21 19', 'OCS Poles and Foundations'),
            ('26 05 19', 'Low-Voltage Conductors')],
    'civil': [('32 13 13', 'Concrete Paving'), ('32 16 13', 'Curbs and Gutters'), ('33 41 00', 'Storm Drainage')],
    'structural': [('03 30 00', 'Cast-in-Place Concrete'), ('03 21 00', 'Reinforcement Bars'),
                   ('31 63 29', 'Drilled Concrete Piers')],
    'building': [('05 12 00', 'Structural Steel Framing'), ('08 33 23', 'Overhead Coiling Doors'),
                 ('22 13 16', 'Sanitary Waste Piping')],
    'electrical': [('26 11 16', 'Traction Power Substations'), ('26 13 13', 'Medium-Voltage Switchgear'),
                   ('34 42 13', 'Train Control Equipment')],
}

ARTICLE_TEXT = {
    'SUMMARY': 'This Section includes furnishing all labor, materials and equipment required for the {title} work '
               'shown on the Contract Drawings and specified herein, complete and ready for revenue service.',
    'REFERENCES': 'The publications listed below form a part of this specification to the extent referenced. '
                  'Use the edition in effect on the date of the Invitation for Bids unless otherwise noted.',
    'SUBMITTALS': 'Submit shop drawings, product data and installation procedures for review at least 30 days before '
                  'the start of fabrication. Do not begin work until submittals are returned marked "No Exceptions".',
    'QUALITY ASSURANCE': 'The Contractor shall employ workers experienced in the installation of systems of similar '
                         'type and scope, and shall maintain records of inspections and tests for the Engineer.',
    'MATERIALS': 'All materials shall be new and of the grade specified. Materials not meeting these requirements '
                 'will be rejected and shall be removed from the site at the Contractor\'s expense.',
    'INSTALLATION': 'Install in accordance with the approved shop drawings and the manufacturer\'s written '
                    'instructions. Protect adjacent facilities and active tracks from damage during the work.',
    'FIELD QUALITY CONTROL': 'Perform field tests in the presence of the Engineer. Record results on the approved '
                             'forms and submit within 48 hours of each test.',
    'MEASUREMENT AND PAYMENT': 'The work of this Section will be measured and paid for at the Contract unit price, '
                               'which shall include full compensation for all labor, materials, tools and equipment.',
}


def specification_pages(contract, project, discipline, date, edition):
    """A specification book: cover, table of contents and three sections."""
    sections = SECTIONS[discipline]
    pages = [cover_page([line for line in wrap(project.upper(), 46, 1000)], edition.upper() + ' SPECIFICATIONS',
                        contract, date)]
    toc = Pages(f'{AGENCY}  |  {contract}  {project}', 'Table of Contents')
    toc.heading('TABLE OF CONTENTS', 32)
    toc.paragraph('DIVISION 00 - PROCUREMENT AND CONTRACTING REQUIREMENTS', 22, bold=True)
    toc.paragraph('00 21 13  Instructions to Bidders', 22, indent=40)
    toc.paragraph('00 72 00  General Conditions', 22, indent=40)
    toc.paragraph('TECHNICAL SPECIFICATIONS', 22, bold=True)
    for number, title in sections:
        toc.paragraph(f'{number}  {title}', 22, indent=40)
    pages += toc.pages
    for number, title in sections:
        book = Pages(f'{AGENCY}  |  {contract}  {project}', f'Section {number}')
        book.heading(f'SECTION {number}', 30)
        book.heading(title.upper(), 30)
        for part, articles in [('PART 1 - GENERAL', ['SUMMARY', 'REFERENCES', 'SUBMITTALS', 'QUALITY ASSURANCE']),
                               ('PART 2 - PRODUCTS', ['MATERIALS']),
                               ('PART 3 - EXECUTION', ['INSTALLATION', 'FIELD QUALITY CONTROL',
                                                       'MEASUREMENT AND PAYMENT'])]:
            book.heading(part, 26)
            for i, article in enumerate(articles, 1):
                book.paragraph(f'{part[5]}.{i:02d}  {article}', 22, bold=True)
                book.paragraph('A.  ' + ARTICLE_TEXT[article].format(title=title.lower()), 22, indent=40)
        book.paragraph(f'END OF SECTION {number}', 22, bold=True)
        pages += book.pages
    return pages


# ------------------------------------------------------------------ reports

def geotechnical_report_pages(contract, project, date, rng, borings=4):
    pages = [cover_page(['GEOTECHNICAL', 'INVESTIGATION REPORT'], project, contract, date,
                        ['Prepared by: Example Geotechnical Consultants (fictional)'])]
    doc = Pages(f'{AGENCY}  |  {contract}  Geotechnical Investigation', 'Report')
    doc.heading('1. INTRODUCTION')
    doc.paragraph(f'This report presents the results of a geotechnical investigation performed for the {project} '
                  'project. The purpose of the investigation was to characterize subsurface conditions and to provide '
                  'recommendations for foundation design and construction.')
    doc.heading('2. SUBSURFACE CONDITIONS')
    doc.paragraph(f'{borings} borings were drilled to depths between 31.5 and 51.5 feet below existing grade. The '
                  'site is underlain by artificial fill over Bay Mud, which in turn overlies dense sand and clay. '
                  'Groundwater was encountered between 6 and 11 feet below grade.')
    soils = ['Artificial fill: loose brown silty sand with gravel and brick fragments',
             'Bay Mud: soft gray silty clay, wet', 'Dense gray clayey sand, wet',
             'Stiff to very stiff olive-gray sandy clay', 'Very dense brown sand with gravel']
    for b in range(1, borings + 1):
        doc.heading(f'BORING LOG B-{b}', 24)
        rows, depth = [], 0
        for soil in soils:
            top, depth = depth, depth + rng.choice([5, 8, 10, 12])
            rows.append([f'{top}-{depth}', soil, rng.randint(2, 48), f'{rng.randint(12, 65)}%'])
        doc.table(['DEPTH (FT)', 'DESCRIPTION', 'N-VALUE', 'MOISTURE'], rows, [180, 600, 120, 115], 18)
    doc.heading('3. RECOMMENDATIONS')
    for rec in ['Support new structures on drilled concrete piers extending at least 10 feet into the dense sand.',
                'Excavations deeper than 5 feet shall be shored. Dewatering will be required below 6 feet.',
                'Monitor adjacent buildings and track for settlement during pier installation.']:
        doc.paragraph('-  ' + rec, indent=20)
    return pages + doc.pages


def hazmat_survey_pages(contract, project, date, rng):
    pages = [cover_page(['HAZARDOUS MATERIALS', 'SURVEY'], project, contract, date,
                        ['Asbestos, lead-based paint and PCB survey (fictional)'])]
    doc = Pages(f'{AGENCY}  |  {contract}  Hazardous Materials Survey', 'Survey')
    doc.heading('1. SUMMARY')
    doc.paragraph('Bulk samples of suspect materials were collected and analyzed by polarized light microscopy for '
                  'asbestos and by flame atomic absorption for lead. Results are summarized below.')
    materials = ['9x9 floor tile, beige', 'Pipe insulation, mechanical room', 'Window glazing compound',
                 'Exterior paint, steel columns', 'Roof mastic', 'Drywall joint compound', 'Light ballast',
                 'Door paint, maintenance bay']
    rows = []
    for i, material in enumerate(materials, 1):
        asbestos = rng.choice(['ND', 'ND', '<1%', '3% chrysotile', '12% chrysotile'])
        lead = rng.choice(['ND', '0.02%', '0.8%', '4.1%'])
        rows.append([f'HM-{i:02d}', material, asbestos, lead])
    doc.heading('2. SAMPLE RESULTS', 26)
    doc.table(['SAMPLE', 'MATERIAL', 'ASBESTOS', 'LEAD'], rows, [130, 560, 200, 125], 18)
    doc.heading('3. RECOMMENDATIONS')
    doc.paragraph('Materials containing more than 1% asbestos shall be removed by a licensed abatement contractor '
                  'before demolition. Painted surfaces with detectable lead shall be handled per lead-safe work '
                  'practices.')
    return pages + doc.pages


def study_report_pages(contract, project, date, rng, title, kind):
    pages = [cover_page([line for line in wrap(title.upper(), 46, 1000)], project, contract, date)]
    doc = Pages(f'{AGENCY}  |  {contract}  {title}', 'Report')
    doc.heading('1. PURPOSE')
    doc.paragraph(f'This {kind} evaluates existing conditions for the {project} project and documents the basis of '
                  'design for the improvements shown on the Contract Drawings.')
    doc.heading('2. FINDINGS')
    rows = [[f'Location {i}', rng.choice(['Good', 'Fair', 'Poor']), f'{rng.randint(5, 95)}',
             rng.choice(['Monitor', 'Repair', 'Replace'])] for i in range(1, 11)]
    doc.table(['LOCATION', 'CONDITION', 'SCORE', 'ACTION'], rows, [300, 240, 160, 315], 18)
    doc.heading('3. CONCLUSIONS')
    doc.paragraph('Elements rated Poor shall be replaced as part of this contract. Elements rated Fair shall be '
                  'repaired and re-inspected within five years.')
    return pages + doc.pages


# ------------------------------------------------------------------ RFIs

def rfi_page(contract, project, number, subject, question, suggestion, response, asked, answered):
    image, draw = page(f'{AGENCY}  |  Request for Information', f'RFI {number:03d}')
    text(draw, (LEFT, TOP), 'REQUEST FOR INFORMATION', 36, bold=True)
    text(draw, (RIGHT, TOP + 6), f'RFI No. {number:03d}', 30, anchor='ra', bold=True)
    y = TOP + 80
    fields = [('Project', project), ('Contract', contract), ('Date submitted', asked),
              ('Response required by', answered), ('To', 'Resident Engineer, ' + AGENCY.title()),
              ('From', 'Example Constructors, Inc. (fictional)'), ('Subject', subject)]
    for label, value in fields:
        text(draw, (LEFT, y), label.upper(), 18, fill=FAINT)
        text(draw, (LEFT + 320, y), value, 22)
        y += 40
    for heading, body, color in [('QUESTION', question, INK), ('CONTRACTOR SUGGESTION', suggestion, INK),
                                 ('RESPONSE', response, BLUE)]:
        y += 20
        text(draw, (LEFT, y), heading, 22, bold=True)
        y += 40
        box_top = y - 10
        for line in wrap(body, 22, RIGHT - LEFT - 40):
            text(draw, (LEFT + 20, y), line, 22, fill=color)
            y += 34
        y = max(y + 20, box_top + 160)
        draw.rectangle([LEFT, box_top, RIGHT, y], outline=FAINT, width=2)
    y += 40
    text(draw, (LEFT, y), f'Responded by: Resident Engineer (fictional)     Date: {answered}', 22)
    y += 50
    for i, label in enumerate(['Cost impact', 'Schedule impact', 'Drawing revision required']):
        draw.rectangle([LEFT + i * 340, y, LEFT + i * 340 + 24, y + 24], outline=INK, width=2)
        text(draw, (LEFT + i * 340 + 36, y), label, 20)
    return image
