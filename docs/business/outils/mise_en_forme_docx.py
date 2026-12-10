"""Met en forme les tableaux du business plan Word produit par pandoc (largeurs, bordures)."""
import sys
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
d = Document(sys.argv[1])
total = 16.5
for t in d.tables:
    n = len(t.columns)
    first = 6.0 if n > 2 else 8.0
    rest = (total - first) / max(1, n - 1)
    tblPr = t._tbl.tblPr
    for gc, w in zip(t._tbl.tblGrid.findall(qn('w:gridCol')), [first] + [rest] * (n - 1)):
        gc.set(qn('w:w'), str(int(w * 567)))
    for old in tblPr.findall(qn('w:tblW')):
        old.set(qn('w:type'), 'dxa'); old.set(qn('w:w'), str(int(total * 567)))
    borders = OxmlElement('w:tblBorders')
    for e in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        b = OxmlElement(f'w:{e}'); b.set(qn('w:val'), 'single'); b.set(qn('w:sz'), '4'); b.set(qn('w:color'), 'BBBBBB')
        borders.append(b)
    tblPr.append(borders)
    for i, row in enumerate(t.rows):
        for j, cell in enumerate(row.cells):
            cell.width = Cm(first if j == 0 else rest)
            for p in cell.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9)
                    if i == 0:
                        r.font.bold = True
            if i == 0:
                shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:fill'), 'EEF3F2')
                cell._tc.get_or_add_tcPr().append(shd)
d.save(sys.argv[1])
