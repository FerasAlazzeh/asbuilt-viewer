"""
Render realistic-looking (but entirely fictional) engineering drawing sheets with Pillow.

Each sheet is an ARCH D (36" x 24") sheet at about 92 dpi: border with zone grid, a title block down
the right side (agency, project, sheet title, drawing number, revisions, sign-offs), and drawn content
for the sheet's kind. As-built sheets get a red RECORD DRAWING stamp and red-line field changes;
signed sheets get an obviously fake "DEMO SEAL".
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

W, H = 3300, 2200           # ARCH D at ~92 dpi
MARGIN = 70
TB_W = 430                  # title block width (right side)
INK = (25, 25, 30)
FAINT = (150, 150, 160)
RED = (205, 30, 35)
BLUE = (30, 70, 160)
AGENCY = 'BAY CITY TRANSIT AUTHORITY'
DISCLAIMER = 'SAMPLE DATA - FICTIONAL - NOT FOR CONSTRUCTION'


@lru_cache(maxsize=None)
def font(size):
    return ImageFont.load_default(size=size)


def text(draw, xy, value, size=22, fill=INK, bold=False, anchor='la', background=None):
    if background:
        x0, y0, x1, y1 = draw.textbbox(xy, value, font=font(size), anchor=anchor)
        draw.rectangle([x0 - 4, y0 - 3, x1 + 4, y1 + 3], fill=background)
    draw.text(xy, value, font=font(size), fill=fill, anchor=anchor, stroke_width=1 if bold else 0, stroke_fill=fill)


def wrap(value, size, width):
    """Split text into lines that fit `width` pixels."""
    words, lines, line = value.split(), [], ''
    for word in words:
        candidate = (line + ' ' + word).strip()
        if font(size).getlength(candidate) <= width:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def arrow(draw, start, end, fill=INK, width=3, head=16):
    draw.line([start, end], fill=fill, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    for side in (-0.45, 0.45):
        draw.line([end, (end[0] - head * math.cos(angle + side), end[1] - head * math.sin(angle + side))],
                  fill=fill, width=width)


def dimension(draw, a, b, label, offset=40, size=20):
    """A dimension line with arrows and a label, offset above a horizontal or beside a vertical span."""
    (x1, y1), (x2, y2) = a, b
    if abs(y1 - y2) < abs(x1 - x2):
        y = min(y1, y2) - offset
        draw.line([(x1, y1), (x1, y - 10)], fill=FAINT, width=1)
        draw.line([(x2, y2), (x2, y - 10)], fill=FAINT, width=1)
        arrow(draw, ((x1 + x2) / 2, y), (x1, y), width=2, head=12)
        arrow(draw, ((x1 + x2) / 2, y), (x2, y), width=2, head=12)
        text(draw, ((x1 + x2) / 2, y - 6), label, size, anchor='mb')
    else:
        x = max(x1, x2) + offset
        draw.line([(x1, y1), (x + 10, y1)], fill=FAINT, width=1)
        draw.line([(x2, y2), (x + 10, y2)], fill=FAINT, width=1)
        arrow(draw, (x, (y1 + y2) / 2), (x, y1), width=2, head=12)
        arrow(draw, (x, (y1 + y2) / 2), (x, y2), width=2, head=12)
        text(draw, (x + 10, (y1 + y2) / 2), label, size, anchor='lm')


def bubble(draw, xy, label, r=34, size=22):
    """A detail / keynote bubble."""
    x, y = xy
    draw.ellipse([x - r, y - r, x + r, y + r], outline=INK, width=3)
    text(draw, (x, y), label, size, anchor='mm', bold=True)


def north_arrow(draw, xy, size=60):
    x, y = xy
    draw.polygon([(x, y - size), (x - size * 0.4, y + size * 0.5), (x, y + size * 0.2)], fill=INK)
    draw.polygon([(x, y - size), (x + size * 0.4, y + size * 0.5), (x, y + size * 0.2)], outline=INK, width=3)
    text(draw, (x, y + size * 0.6), 'N', 30, anchor='mt', bold=True)


def scale_bar(draw, xy, label='SCALE: 1" = 20\''):
    x, y = xy
    for i in range(4):
        fill = INK if i % 2 == 0 else (255, 255, 255)
        draw.rectangle([x + i * 60, y, x + (i + 1) * 60, y + 14], fill=fill, outline=INK, width=2)
    for i, mark in enumerate(['0', '10', '20', '30', '40']):
        text(draw, (x + i * 60, y + 22), mark, 16, anchor='mt')
    text(draw, (x, y - 10), label, 20, anchor='lb', bold=True)


def cloud(draw, box, fill=RED, width=4):
    """A revision cloud (scalloped outline), as drawn around red-line changes."""
    x0, y0, x1, y1 = box
    step = 40
    points = []
    for x in range(int(x0), int(x1), step):
        points.append(((x, y0), 'top'))
    for y in range(int(y0), int(y1), step):
        points.append(((x1, y), 'right'))
    for x in range(int(x1), int(x0), -step):
        points.append(((x, y1), 'bottom'))
    for y in range(int(y1), int(y0), -step):
        points.append(((x0, y), 'left'))
    start = {'top': 180, 'right': 270, 'bottom': 0, 'left': 90}
    for (x, y), side in points:
        dx, dy = {'top': (step / 2, 0), 'right': (0, step / 2), 'bottom': (-step / 2, 0), 'left': (0, -step / 2)}[side]
        cx, cy = x + dx, y + dy
        draw.arc([cx - step / 2, cy - step / 2, cx + step / 2, cy + step / 2], start[side], start[side] + 180,
                 fill=fill, width=width)


# ------------------------------------------------------------------ sheet frame


def frame(sheet):
    """A blank sheet with border, zone grid and title block. Returns (image, draw, drawing area box)."""
    image = Image.new('RGB', (W, H), 'white')
    draw = ImageDraw.Draw(image)
    draw.rectangle([MARGIN, MARGIN, W - MARGIN, H - MARGIN], outline=INK, width=6)
    draw.rectangle([MARGIN + 16, MARGIN + 16, W - MARGIN - 16, H - MARGIN - 16], outline=INK, width=2)
    # zone grid: numbers across the top and bottom, letters down the sides
    cols, rows = 8, 6
    for i in range(cols):
        x = MARGIN + 16 + (W - 2 * MARGIN - 32) * (i + 0.5) / cols
        for y in (MARGIN + 8, H - MARGIN - 8):
            text(draw, (x, y), str(cols - i), 18, anchor='mm')
    for i in range(rows):
        y = MARGIN + 16 + (H - 2 * MARGIN - 32) * (i + 0.5) / rows
        for x in (MARGIN + 8, W - MARGIN - 8):
            text(draw, (x, y), 'FEDCBA'[i], 18, anchor='mm')
    title_block(draw, sheet)
    area = (MARGIN + 50, MARGIN + 50, W - MARGIN - TB_W - 40, H - MARGIN - 50)
    return image, draw, area


def title_block(draw, sheet):
    x0, x1 = W - MARGIN - 16 - TB_W, W - MARGIN - 16
    y0, y1 = MARGIN + 16, H - MARGIN - 16
    draw.line([(x0, y0), (x0, y1)], fill=INK, width=4)
    pad = 18
    y = y0 + pad
    # agency
    text(draw, (x0 + TB_W / 2, y + 8), AGENCY, 22, anchor='mt', bold=True)
    text(draw, (x0 + TB_W / 2, y + 40), 'Engineering Division', 18, anchor='mt')
    y += 80
    draw.line([(x0, y), (x1, y)], fill=INK, width=2)

    # revisions table
    y += pad
    text(draw, (x0 + pad, y), 'REVISIONS', 18, bold=True)
    y += 30
    cols = [x0 + pad, x0 + 70, x0 + 190]
    for label, cx in zip(['REV', 'DATE', 'DESCRIPTION'], cols):
        text(draw, (cx, y), label, 15, fill=FAINT)
    y += 24
    for rev, date, desc in sheet['revisions']:
        draw.line([(x0 + pad, y - 4), (x1 - pad, y - 4)], fill=(220, 220, 225), width=1)
        text(draw, (cols[0], y), rev, 16)
        text(draw, (cols[1], y), date, 16)
        text(draw, (cols[2], y), desc[:22], 16)
        y += 26
    y = max(y + pad, y0 + 420)
    draw.line([(x0, y), (x1, y)], fill=INK, width=2)

    # seal area
    seal_box = (x0 + pad, y + pad, x1 - pad, y + 300)
    if sheet.get('signed'):
        demo_seal(draw, ((seal_box[0] + seal_box[2]) / 2, (seal_box[1] + seal_box[3]) / 2), sheet)
    else:
        text(draw, ((seal_box[0] + seal_box[2]) / 2, (seal_box[1] + seal_box[3]) / 2), 'SEAL', 18,
             fill=(200, 200, 205), anchor='mm')
    y = seal_box[3] + pad
    draw.line([(x0, y), (x1, y)], fill=INK, width=2)

    # sign-offs
    y += pad
    for role, initials in [('DESIGNED', sheet['designed']), ('DRAWN', sheet['drawn']),
                           ('CHECKED', sheet['checked']), ('APPROVED', sheet['approved'])]:
        text(draw, (x0 + pad, y), role, 15, fill=FAINT)
        text(draw, (x0 + 150, y), initials, 18)
        y += 30
    text(draw, (x0 + pad, y), 'DATE', 15, fill=FAINT)
    text(draw, (x0 + 150, y), sheet['date'], 18)
    y += 30
    text(draw, (x0 + pad, y), 'SCALE', 15, fill=FAINT)
    text(draw, (x0 + 150, y), sheet['scale'], 18)
    y += 40
    draw.line([(x0, y), (x1, y)], fill=INK, width=2)

    # project and sheet titles
    y += pad
    for line in wrap(sheet['project'].upper(), 22, TB_W - 2 * pad):
        text(draw, (x0 + pad, y), line, 22, bold=True)
        y += 30
    text(draw, (x0 + pad, y + 4), 'CONTRACT ' + sheet['contract'], 18)
    y += 50
    draw.line([(x0, y), (x1, y)], fill=INK, width=2)
    y += pad
    for line in wrap(sheet['title'].upper(), 24, TB_W - 2 * pad):
        text(draw, (x0 + pad, y), line, 24, bold=True)
        y += 32

    # drawing number box at the very bottom
    box_top = y1 - 190
    draw.line([(x0, box_top), (x1, box_top)], fill=INK, width=4)
    text(draw, (x0 + pad, box_top + 14), 'DRAWING NO.', 15, fill=FAINT)
    text(draw, (x0 + TB_W / 2, box_top + 80), sheet['number'], 40, anchor='mm', bold=True)
    text(draw, (x0 + pad, box_top + 130), f"SHEET {sheet['index']} OF {sheet['count']}", 18)
    text(draw, (x0 + TB_W / 2, y1 - 22), DISCLAIMER, 13, fill=RED, anchor='mb')


def demo_seal(draw, center, sheet):
    """An obviously fictional engineer's seal (so nothing here can be mistaken for a real stamp)."""
    x, y = center
    for r, width in [(120, 4), (100, 2)]:
        draw.ellipse([x - r, y - r, x + r, y + r], outline=BLUE, width=width)
    text(draw, (x, y - 62), 'DEMO SEAL', 18, fill=BLUE, anchor='mm', bold=True)
    text(draw, (x, y - 20), sheet['engineer'], 18, fill=BLUE, anchor='mm')
    text(draw, (x, y + 10), 'PE No. DEMO-' + sheet['contract'][-4:], 16, fill=BLUE, anchor='mm')
    text(draw, (x, y + 52), 'NOT A REAL STAMP', 15, fill=BLUE, anchor='mm')
    # a signature scribble
    sx, sy = x - 90, y + 140
    points = [(sx + i * 9, sy + 14 * math.sin(i * 0.9) - (i % 5) * 2) for i in range(22)]
    draw.line(points, fill=BLUE, width=3)


def as_built_stamp(draw, area, sheet, rng):
    """A red RECORD DRAWING stamp plus a couple of red-line field changes in clouds."""
    x0, y0, x1, y1 = area
    sx, sy = x1 - 520, y0 + 10
    draw.rectangle([sx, sy, sx + 500, sy + 150], outline=RED, width=5)
    text(draw, (sx + 250, sy + 30), 'AS-BUILT', 40, fill=RED, anchor='mm', bold=True)
    text(draw, (sx + 250, sy + 78), 'RECORD DRAWING', 26, fill=RED, anchor='mm')
    text(draw, (sx + 250, sy + 118), f"{sheet['as_built_date']}   VERIFIED BY: {sheet['checked']}", 20,
         fill=RED, anchor='mm')
    # red-line field changes only make sense on plan and detail sheets
    notes = (sheet.get('red_lines') or []) if sheet['kind'] not in ('cover', 'notes') else []
    for note in notes:
        cx = rng.uniform(x0 + 300, x1 - 600)
        cy = rng.uniform(y0 + 300, y1 - 300)
        cloud(draw, (cx - 140, cy - 90, cx + 140, cy + 90))
        lx, ly = cx + 220, cy - 160
        draw.line([(cx + 120, cy - 70), (lx, ly)], fill=RED, width=3)
        for i, line in enumerate(wrap(note, 22, 420)):
            text(draw, (lx + 8, ly - 10 + i * 28), line, 22, fill=RED, background='white')


# ------------------------------------------------------------------ sheet content


def street_corridor(draw, area, rng, streets, vertical_offset=0):
    """Curb lines and cross streets for a plan sheet. Returns the y of the street centerline."""
    x0, y0, x1, y1 = area
    cy = (y0 + y1) / 2 - 120 + vertical_offset
    half = 230
    for y in (cy - half, cy + half):
        draw.line([(x0, y), (x1, y)], fill=INK, width=4)                        # curbs
        draw.line([(x0, y + (-60 if y < cy else 60)), (x1, y + (-60 if y < cy else 60))], fill=FAINT, width=2)
    # cross streets
    gap = (x1 - x0) / (len(streets['cross']) + 1)
    for i, name in enumerate(streets['cross']):
        x = x0 + gap * (i + 1)
        draw.rectangle([x - 110, y0 + 40, x + 110, cy - half], fill='white')
        draw.rectangle([x - 110, cy + half, x + 110, y1 - 260], fill='white')
        for side in (-110, 110):
            draw.line([(x + side, y0 + 40), (x + side, cy - half)], fill=INK, width=4)
            draw.line([(x + side, cy + half), (x + side, y1 - 260)], fill=INK, width=4)
        text(draw, (x, y0 + 30), name.upper(), 26, anchor='mb', bold=True)
    text(draw, (x0 + 30, cy - half - 90), streets['main'].upper(), 34, bold=True)
    return cy


def stationing(draw, area, y, rng, start):
    x0, _, x1, _ = area
    station = start
    for x in range(int(x0 + 60), int(x1 - 60), 220):
        draw.line([(x, y - 18), (x, y + 18)], fill=INK, width=3)
        text(draw, (x, y + 26), f'{station // 100}+{station % 100:02d}', 18, anchor='mt')
        station += 100


def draw_track_plan(draw, area, sheet, rng):
    cy = street_corridor(draw, area, rng, sheet['streets'])
    x0, y0, x1, y1 = area
    for track_y in (cy - 70, cy + 70):
        for rail in (-14, 14):
            draw.line([(x0, track_y + rail), (x1, track_y + rail)], fill=INK, width=3)
        for x in range(int(x0), int(x1), 26):
            draw.line([(x, track_y - 24), (x, track_y + 24)], fill=(185, 185, 195), width=2)   # ties
        draw.line([(x0, track_y), (x1, track_y)], fill=FAINT, width=1)
    # crossover
    a = rng.uniform(x0 + 500, x1 - 900)
    draw.line([(a, cy - 70), (a + 380, cy + 70)], fill=INK, width=4)
    text(draw, (a + 190, cy + 140), 'NO. 6 CROSSOVER', 20, anchor='mt', bold=True)
    stationing(draw, area, cy, rng, sheet['station'])
    text(draw, (x0 + 40, cy - 110), 'OUTBOUND TRACK', 18, fill=FAINT)
    text(draw, (x0 + 40, cy + 100), 'INBOUND TRACK', 18, fill=FAINT)
    # profile strip
    py0, py1 = y1 - 230, y1 - 20
    draw.rectangle([x0, py0, x1, py1], outline=INK, width=2)
    for x in range(int(x0), int(x1), 110):
        draw.line([(x, py0), (x, py1)], fill=(225, 225, 230), width=1)
    for y in range(int(py0), int(py1), 35):
        draw.line([(x0, y), (x1, y)], fill=(225, 225, 230), width=1)
    grade = [(x, py1 - 60 - (x - x0) * rng.uniform(0.02, 0.05)) for x in (x0, (x0 + x1) / 2, x1)]
    draw.line(grade, fill=INK, width=4)
    text(draw, (x0 + 10, py0 + 8), 'PROFILE  TOP OF RAIL', 18, bold=True)
    text(draw, ((x0 + x1) / 2, grade[1][1] - 12), f'+{rng.uniform(0.2, 1.4):.2f}%', 20, anchor='mb')
    keynotes(draw, area, rng, sheet['keynotes'])


def draw_ocs_layout(draw, area, sheet, rng):
    cy = street_corridor(draw, area, rng, sheet['streets'])
    x0, y0, x1, y1 = area
    for track_y in (cy - 70, cy + 70):
        draw.line([(x0, track_y), (x1, track_y)], fill=FAINT, width=2)
        draw.line([(x0, track_y + 5), (x1, track_y + 5)], fill=INK, width=2)      # contact wire
    pole = sheet['first_pole']
    for x in range(int(x0 + 120), int(x1 - 120), 300):
        for side in (-1, 1):
            py = cy + side * 250
            draw.ellipse([x - 16, py - 16, x + 16, py + 16], outline=INK, width=4)
            text(draw, (x, py + side * 40), f'P-{pole}', 18, anchor='mm', bold=True)
            pole += 1
        for dx in range(0, 500, 20):                                                 # span wire (dashed)
            if (dx // 20) % 2 == 0:
                draw.line([(x, cy - 250 + dx), (x, min(cy - 250 + dx + 12, cy + 250))], fill=INK, width=2)
    fy = cy - 330
    draw.line([(x0, fy), (x1, fy)], fill=BLUE, width=4)
    text(draw, (x0 + 40, fy - 12), '2 - 500 KCMIL FEEDER (UNDERGROUND)', 20, fill=BLUE, anchor='lb')
    legend(draw, (x1 - 520, y1 - 330), [('circle', 'STEEL OCS POLE (NEW)'), ('line', '4/0 GROOVED CONTACT WIRE'),
                                        ('dash', 'SPAN WIRE'), ('blue', 'FEEDER')])
    keynotes(draw, area, rng, sheet['keynotes'])


def draw_streetscape(draw, area, sheet, rng):
    cy = street_corridor(draw, area, rng, sheet['streets'])
    x0, y0, x1, y1 = area
    # boarding island with hatch
    bx = rng.uniform(x0 + 300, x1 - 900)
    draw.rectangle([bx, cy - 40, bx + 520, cy + 40], outline=INK, width=4)
    for x in range(int(bx), int(bx + 520), 24):
        draw.line([(x, cy + 40), (x + 40, cy - 40)], fill=FAINT, width=2)
    text(draw, (bx + 260, cy - 60), 'BOARDING ISLAND (ADA)', 20, anchor='mb', bold=True)
    dimension(draw, (bx, cy - 40), (bx + 520, cy - 40), "150'-0\"", offset=90)
    # crosswalks
    for x in [x0 + (x1 - x0) * f for f in (0.33, 0.67)]:
        for i in range(-200, 220, 40):
            draw.rectangle([x - 80, cy + i, x + 80, cy + i + 20], fill=(200, 200, 205))
    # utilities
    for i, (label, color) in enumerate([('W 8"', BLUE), ('SS 12"', (120, 70, 30)), ('G 4"', (190, 140, 0))]):
        y = cy + 260 + i * 34
        for x in range(int(x0), int(x1), 60):
            draw.line([(x, y), (x + 40, y)], fill=color, width=3)
        text(draw, (x0 + 10 + i * 340, y - 6), label, 18, fill=color, anchor='lb', bold=True)
    for x in range(int(x0 + 150), int(x1 - 100), 260):                               # street trees
        draw.ellipse([x - 26, cy - 300 - 26, x + 26, cy - 300 + 26], outline=(40, 120, 60), width=3)
    keynotes(draw, area, rng, sheet['keynotes'])


def draw_structural(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    # section: wall / slab outline with rebar
    sx, sy = x0 + 120, y0 + 260
    draw.rectangle([sx, sy, sx + 900, sy + 120], outline=INK, width=5)                 # slab
    draw.rectangle([sx + 60, sy + 120, sx + 220, sy + 900], outline=INK, width=5)      # wall
    draw.polygon([(sx - 40, sy + 900), (sx + 320, sy + 900), (sx + 320, sy + 1010), (sx - 40, sy + 1010)],
                 outline=INK, width=5)                                                 # footing
    for x in range(int(sx + 30), int(sx + 900), 55):
        draw.ellipse([x - 7, sy + 25 - 7, x + 7, sy + 25 + 7], fill=INK)
        draw.ellipse([x - 7, sy + 95 - 7, x + 7, sy + 95 + 7], fill=INK)
    for y in range(int(sy + 160), int(sy + 880), 60):
        draw.ellipse([sx + 90 - 7, y - 7, sx + 90 + 7, y + 7], fill=INK)
        draw.ellipse([sx + 190 - 7, y - 7, sx + 190 + 7, y + 7], fill=INK)
    dimension(draw, (sx, sy), (sx + 900, sy), "12'-6\"", offset=60)
    dimension(draw, (sx + 220, sy + 120), (sx + 220, sy + 900), "9'-0\"", offset=60)
    text(draw, (sx, sy + 1060), f"SECTION {sheet['section']}  -  {sheet['section_title']}", 26, bold=True)
    text(draw, (sx, sy + 1096), 'SCALE: 1/2" = 1\'-0"', 18)
    # detail callouts
    bx = x0 + 1300
    for i, label in enumerate(['1', '2', '3']):
        cx, cy = bx + i * 420, y0 + 380
        draw.rectangle([cx - 160, cy - 120, cx + 160, cy + 220], outline=FAINT, width=2)
        draw.line([(cx - 120, cy + 40), (cx + 120, cy + 40)], fill=INK, width=6)
        draw.line([(cx, cy - 80), (cx, cy + 160)], fill=INK, width=6)
        for dy in range(-60, 150, 40):
            draw.ellipse([cx - 30 - 6, cy + dy - 6, cx - 30 + 6, cy + dy + 6], fill=INK)
        bubble(draw, (cx, cy + 270), label)
        text(draw, (cx, cy + 320), sheet['number'], 18, anchor='mt')
    notes_block(draw, (bx - 40, y0 + 900, x1 - 40), 'STRUCTURAL NOTES', sheet['notes'][:7], 22)


def draw_signals(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    cy = (y0 + y1) / 2 - 80
    for ty in (cy - 120, cy + 120):
        draw.line([(x0 + 40, ty), (x1 - 40, ty)], fill=INK, width=5)
    for x in [x0 + (x1 - x0) * f for f in (0.3, 0.62)]:
        draw.line([(x, cy - 120), (x + 260, cy + 120)], fill=INK, width=5)
        text(draw, (x + 130, cy + 160), f'SW {rng.randint(10, 49)}', 20, anchor='mt', bold=True)
    for i, x in enumerate(range(int(x0 + 160), int(x1 - 160), 380)):
        for ty, direction in ((cy - 120, -1), (cy + 120, 1)):
            mast = ty + direction * 70
            draw.line([(x, ty + direction * 12), (x, mast)], fill=INK, width=3)
            draw.ellipse([x - 18, mast - 18, x + 18, mast + 18], outline=INK, width=4)
            text(draw, (x + 26, mast), f"{i * 2 + (1 if direction < 0 else 2)}{'L' if direction < 0 else 'R'}",
                 18, anchor='lm', bold=True)
        draw.rectangle([x + 100, cy - 132, x + 124, cy - 108], fill=BLUE)              # axle counters
        draw.rectangle([x + 100, cy + 108, x + 124, cy + 132], fill=BLUE)
    legend(draw, (x0 + 40, y1 - 320), [('circle', 'WAYSIDE SIGNAL'), ('square', 'AXLE COUNTER HEAD'),
                                        ('line', 'TRACK')])
    notes_block(draw, (x0 + 900, y1 - 360, x1 - 40), 'TRAIN CONTROL NOTES', sheet['notes'][:4], 20)


def draw_single_line(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    bus_y = y0 + 760
    draw.line([(x0 + 200, bus_y), (x1 - 200, bus_y)], fill=INK, width=8)
    text(draw, (x0 + 200, bus_y - 20), '600 VDC POSITIVE BUS', 24, anchor='lb', bold=True)
    feeds = int((x1 - x0 - 400) // 330)
    for i in range(feeds):
        x = x0 + 300 + i * 330
        draw.line([(x, bus_y), (x, bus_y + 380)], fill=INK, width=4)
        draw.rectangle([x - 30, bus_y + 120, x + 30, bus_y + 180], outline=INK, width=4)   # breaker
        text(draw, (x + 42, bus_y + 150), f'72-{i + 1}', 18, anchor='lm')
        arrow(draw, (x, bus_y + 380), (x, bus_y + 470), width=4)
        text(draw, (x, bus_y + 490), f'FEEDER {i + 1}', 18, anchor='mt', bold=True)
    for i, label in enumerate(['RECTIFIER 1', 'RECTIFIER 2']):
        x = x0 + 600 + i * 900
        draw.rectangle([x - 120, y0 + 380, x + 120, y0 + 560], outline=INK, width=5)
        text(draw, (x, y0 + 470), label, 22, anchor='mm', bold=True)
        draw.line([(x, y0 + 560), (x, bus_y)], fill=INK, width=4)
        for r in (60, 90):
            draw.ellipse([x - r / 2, y0 + 200 - r / 2, x + r / 2, y0 + 200 + r / 2], outline=INK, width=4)
        draw.line([(x, y0 + 245), (x, y0 + 380)], fill=INK, width=4)
        text(draw, (x + 70, y0 + 200), '12 kV / 590 V', 18, anchor='lm')
    draw.line([(x0 + 400, y0 + 100), (x1 - 400, y0 + 100)], fill=INK, width=6)
    text(draw, (x0 + 400, y0 + 80), '12 kV UTILITY SERVICE', 22, anchor='lb', bold=True)
    notes_block(draw, (x0 + 120, y1 - 330, x1 - 120), 'NOTES', sheet['notes'][:4], 20)


def draw_building_plan(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    bx0, by0, bx1, by1 = x0 + 200, y0 + 260, x1 - 300, y1 - 420
    cols, rows = 7, 4
    for i in range(cols):
        x = bx0 + (bx1 - bx0) * i / (cols - 1)
        draw.line([(x, by0 - 120), (x, by1 + 60)], fill=FAINT, width=1)
        bubble(draw, (x, by0 - 160), str(i + 1), r=28, size=20)
    for j in range(rows):
        y = by0 + (by1 - by0) * j / (rows - 1)
        draw.line([(bx0 - 120, y), (bx1 + 60, y)], fill=FAINT, width=1)
        bubble(draw, (bx0 - 160, y), 'ABCD'[j], r=28, size=20)
    draw.rectangle([bx0, by0, bx1, by1], outline=INK, width=10)
    for i in range(cols):
        for j in range(rows):
            x = bx0 + (bx1 - bx0) * i / (cols - 1)
            y = by0 + (by1 - by0) * j / (rows - 1)
            draw.rectangle([x - 16, y - 16, x + 16, y + 16], fill=INK)                  # columns
    for i in range(1, 4):                                                                 # maintenance pits
        x = bx0 + (bx1 - bx0) * i / 4
        draw.rectangle([x - 70, by0 + 120, x + 70, by1 - 120], outline=INK, width=3)
        text(draw, (x, (by0 + by1) / 2), f'PIT {i}', 22, anchor='mm', bold=True)
    dimension(draw, (bx0, by0), (bx1, by0), "240'-0\"", offset=230)
    text(draw, (bx0, by1 + 120), sheet['title'].upper(), 28, bold=True)
    notes_block(draw, (bx0, by1 + 180, x1 - 300), 'KEYNOTES', sheet['notes'][:3], 20)


def draw_cover(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    text(draw, ((x0 + x1) / 2, y0 + 140), AGENCY, 54, anchor='mm', bold=True)
    for i, line in enumerate(wrap(sheet['project'].upper(), 64, x1 - x0 - 200)):
        text(draw, ((x0 + x1) / 2, y0 + 270 + i * 80), line, 64, anchor='mm', bold=True)
    text(draw, ((x0 + x1) / 2, y0 + 440), 'CONTRACT ' + sheet['contract'], 40, anchor='mm')
    text(draw, ((x0 + x1) / 2, y0 + 510), 'AS-BUILT RECORD SET', 34, anchor='mm', fill=RED, bold=True)
    # vicinity map
    mx0, my0, mx1, my1 = x0 + 80, y0 + 620, x0 + 1150, y1 - 80
    draw.rectangle([mx0, my0, mx1, my1], outline=INK, width=3)
    text(draw, (mx0, my0 - 14), 'VICINITY MAP', 24, anchor='lb', bold=True)
    for k in range(1, 8):
        x = mx0 + (mx1 - mx0) * k / 8
        draw.line([(x, my0), (x, my1)], fill=FAINT, width=3)
        y = my0 + (my1 - my0) * k / 8
        draw.line([(mx0, y), (mx1, y)], fill=FAINT, width=3)
    px, py = mx0 + (mx1 - mx0) * rng.uniform(0.3, 0.6), my0 + (my1 - my0) * rng.uniform(0.3, 0.6)
    draw.rectangle([px, py, px + 260, py + 120], outline=RED, width=6)
    text(draw, (px + 130, py + 150), 'PROJECT LIMITS', 20, fill=RED, anchor='mt', bold=True)
    north_arrow(draw, (mx1 - 70, my0 + 90))
    # sheet index
    ix = x0 + 1300
    text(draw, (ix, my0 - 14), 'SHEET INDEX', 24, anchor='lb', bold=True)
    y = my0 + 10
    for number, title in sheet['index_rows'][:28]:
        text(draw, (ix, y), number, 20, bold=True)
        text(draw, (ix + 240, y), title[:48], 20)
        y += 34


def draw_general_notes(draw, area, sheet, rng):
    x0, y0, x1, y1 = area
    half = (x1 - x0) / 2
    notes_block(draw, (x0 + 40, y0 + 60, x0 + half - 40), 'GENERAL NOTES', sheet['notes'], 22)
    abbreviations = [('ABAN', 'ABANDONED'), ('CL', 'CENTERLINE'), ('CONC', 'CONCRETE'), ('EX', 'EXISTING'),
                     ('OCS', 'OVERHEAD CONTACT SYSTEM'), ('ROW', 'RIGHT OF WAY'), ('STA', 'STATION'),
                     ('TOR', 'TOP OF RAIL'), ('TYP', 'TYPICAL'), ('UON', 'UNLESS OTHERWISE NOTED')]
    y = y0 + 60
    text(draw, (x0 + half + 40, y), 'ABBREVIATIONS', 26, bold=True)
    y += 50
    for short, long_ in abbreviations:
        text(draw, (x0 + half + 40, y), short, 22, bold=True)
        text(draw, (x0 + half + 220, y), long_, 22)
        y += 36
    legend(draw, (x0 + half + 40, y + 60), [('line', 'EXISTING TRACK'), ('circle', 'OCS POLE'),
                                             ('square', 'SIGNAL EQUIPMENT'), ('blue', 'UTILITY LINE')])


# ------------------------------------------------------------------ shared blocks


def notes_block(draw, box, heading, notes, size):
    x0, y, x1 = box
    text(draw, (x0, y), heading, size + 4, bold=True, background='white')
    y += size * 2
    for i, note in enumerate(notes, 1):
        lines = wrap(note, size, x1 - x0 - 50)
        text(draw, (x0, y), f'{i}.', size, bold=True, background='white')
        for line in lines:
            text(draw, (x0 + 46, y), line, size, background='white')
            y += size + 10
        y += 8
    return y


def keynotes(draw, area, rng, notes):
    x0, y0, x1, y1 = area
    for i, note in enumerate(notes[:4], 1):
        x = rng.uniform(x0 + 200, x1 - 700)
        y = rng.uniform(y0 + 160, y1 - 420)
        bubble(draw, (x, y), str(i), r=24, size=18)
    notes_block(draw, (x1 - 640, y1 - 560, x1 - 20), 'KEYNOTES', notes[:4], 18)
    north_arrow(draw, (x0 + 80, y0 + 110))
    scale_bar(draw, (x0 + 180, y0 + 120))


def legend(draw, xy, items):
    x, y = xy
    text(draw, (x, y), 'LEGEND', 22, bold=True)
    y += 40
    for kind, label in items:
        if kind == 'circle':
            draw.ellipse([x, y, x + 26, y + 26], outline=INK, width=3)
        elif kind == 'square':
            draw.rectangle([x, y, x + 24, y + 24], fill=BLUE)
        elif kind == 'dash':
            for dx in range(0, 60, 16):
                draw.line([(x + dx, y + 12), (x + dx + 8, y + 12)], fill=INK, width=3)
        elif kind == 'blue':
            draw.line([(x, y + 12), (x + 60, y + 12)], fill=BLUE, width=4)
        else:
            draw.line([(x, y + 12), (x + 60, y + 12)], fill=INK, width=4)
        text(draw, (x + 80, y + 2), label, 20)
        y += 38


RENDERERS = {
    'cover': draw_cover,
    'notes': draw_general_notes,
    'track': draw_track_plan,
    'ocs': draw_ocs_layout,
    'streetscape': draw_streetscape,
    'structural': draw_structural,
    'signals': draw_signals,
    'single_line': draw_single_line,
    'building': draw_building_plan,
}


def render_sheet(sheet, rng, as_built=True):
    """Render one sheet (a dict describing it) to a PIL image."""
    image, draw, area = frame(sheet)
    RENDERERS[sheet['kind']](draw, area, sheet, rng)
    if as_built:
        as_built_stamp(draw, area, sheet, rng)
    return image
