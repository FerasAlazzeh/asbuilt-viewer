"""A tiny writer for real (AutoCAD R12 ASCII) DXF files, so the sample CAD files open in CAD viewers."""


class Dxf:
    def __init__(self):
        self.entities = []

    def line(self, x1, y1, x2, y2, layer='0'):
        self.entities.append(f'0\nLINE\n8\n{layer}\n10\n{x1:.3f}\n20\n{y1:.3f}\n30\n0.0\n'
                             f'11\n{x2:.3f}\n21\n{y2:.3f}\n31\n0.0\n')

    def circle(self, x, y, r, layer='0'):
        self.entities.append(f'0\nCIRCLE\n8\n{layer}\n10\n{x:.3f}\n20\n{y:.3f}\n30\n0.0\n40\n{r:.3f}\n')

    def text(self, x, y, height, value, layer='TEXT'):
        value = value.replace('\n', ' ')
        self.entities.append(f'0\nTEXT\n8\n{layer}\n10\n{x:.3f}\n20\n{y:.3f}\n30\n0.0\n40\n{height:.3f}\n1\n{value}\n')

    def to_bytes(self):
        body = ''.join(self.entities)
        return f'0\nSECTION\n2\nENTITIES\n{body}0\nENDSEC\n0\nEOF\n'.encode('ascii', 'replace')


def track_plan_dxf(sheet):
    """Track centerlines, curbs, stationing and poles in feet, matching the sheet's content."""
    dxf = Dxf()
    length = 1200.0
    for y in (-60.0, 60.0):
        dxf.line(0, y, length, y, 'CURB')
    for y in (-7.0, 7.0):
        dxf.line(0, y, length, y, 'TRACK-CL')
    station = sheet.get('station', 1000)
    for x in range(0, int(length) + 1, 100):
        dxf.line(x, -3, x, 3, 'STATIONING')
        dxf.text(x, -12, 2.5, f'{(station + x) // 100}+{(station + x) % 100:02d}', 'STATIONING')
    for x in range(30, int(length), 120):
        dxf.circle(x, 45, 1.0, 'OCS-POLE')
        dxf.circle(x, -45, 1.0, 'OCS-POLE')
    dxf.text(0, 75, 6, sheet['number'] + '  ' + sheet['title'].upper())
    dxf.text(0, 66, 3, 'SAMPLE DATA - FICTIONAL - NOT FOR CONSTRUCTION')
    return dxf.to_bytes()
