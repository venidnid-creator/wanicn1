"""ว651 reads every kind of ราคากลาง PDF: text with or without ruling lines, a turned page (e-GP), a table
printed in two halves (the columns past the paper on later pages), and a scan (OCR, when tesseract is there)."""
import shutil
from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")

from readwanicn import procure as P          # noqa: E402
from readwanicn import pdfread as PR         # noqa: E402

FONT = str(Path(__file__).resolve().parent.parent / "assets" / "Laksaman.ttf")
HEAD = ["ลำดับที่", "รายการ", "หน่วย", "จำนวน", "ราคาต่อหน่วย", "ราคาทุน", "FN", "ราคากลาง"]
LINES = [["", "1. งานทาง", "", "", "", "", "", ""],
         ["1", "1.1 งานดินถมคันทาง", "ลบ.ม.", "8,964.000", "150.60", "1,349,978.40", "1.3352", "1,802,491.15"],
         ["2", "1.2 งานทรายรองใต้ผิวทางคอนกรีต", "ลบ.ม.", "622.500", "991.16", "616,997.10", "1.3352", "823,814.52"],
         ["3", "1.3 ผิวทางคอนกรีตหนา 0.15 ม.", "ตร.ม.", "12,450.000", "370.22", "4,609,239.00", "1.3352", "6,154,255.91"]]
X = [30, 75, 300, 345, 410, 480, 560, 610, 700]        # column edges (landscape A4)


def _page(doc, width=842, height=595, rotate=0, cols=None, rules=True, title=True):
    cols = cols if cols is not None else range(len(HEAD))
    pg = doc.new_page(width=height, height=width) if rotate else doc.new_page(width=width, height=height)
    if rotate:
        pg.set_rotation(rotate)
    pg.insert_font(fontname="th", fontfile=FONT)
    m = pg.derotation_matrix if rotate else pymupdf.Matrix(1, 1)

    def put(x, y, s, size=10):
        p = pymupdf.Point(x, y) * m
        pg.insert_text(p, s, fontname="th", fontsize=size, rotate=rotate)

    if title:
        put(200, 40, "แบบสรุปราคากลางงานก่อสร้างทาง สะพาน และท่อเหลี่ยม", 14)
        put(30, 70, "ชื่อโครงการ/งานก่อสร้าง     โครงการก่อสร้างถนนคอนกรีตเสริมเหล็ก หมู่ที่ 15")
        put(30, 90, "หน่วยงานเจ้าของโครงการ     องค์การบริหารส่วนตำบลตัวอย่าง")
    xs = [X[c] for c in cols] + [X[max(cols) + 1]]
    xs = [x - xs[0] + 30 for x in xs]                   # a later page starts at the margin again
    x0 = xs[0]
    for r, row in enumerate([HEAD] + LINES):
        y = 130 + r * 22
        for k, c in enumerate(cols):
            put(xs[k] + 3, y, row[c])
    if rules:
        for x in xs:
            a, b = pymupdf.Point(x - x0 + xs[0], 115) * m, pymupdf.Point(x - x0 + xs[0], 130 + 22 * len(LINES) + 8) * m
            pg.draw_line(a, b)
        for r in range(len(LINES) + 2):
            y = 115 + r * 22 if r < len(LINES) + 1 else 130 + 22 * len(LINES) + 8
            pg.draw_line(pymupdf.Point(xs[0], y) * m, pymupdf.Point(xs[-1], y) * m)
    return pg


def _check(p):
    assert P.r2(p.mid_price) == 8780561.58 and len(p.leaves) == 3, (p.mid_price, len(p.leaves))
    assert [it.unit for it in p.leaves] == ["ลบ.ม.", "ลบ.ม.", "ตร.ม."]
    assert p.work_type == "road"


@pytest.mark.parametrize("rules", [True, False])
def test_text_pdf_with_and_without_ruling_lines(tmp_path, rules):
    doc = pymupdf.open()
    _page(doc, rules=rules)
    f = tmp_path / "bill.pdf"
    doc.save(f)
    p = P.read_bill(f)
    _check(p)
    assert p.agency == "องค์การบริหารส่วนตำบลตัวอย่าง"


def test_turned_landscape_page_like_egp(tmp_path):
    doc = pymupdf.open()
    _page(doc, rotate=90)
    f = tmp_path / "egp.pdf"
    doc.save(f)
    assert pymupdf.open(f)[0].rotation == 90
    _check(P.read_bill(f))


def test_table_printed_in_two_halves(tmp_path):
    """«down, then over»: page 1 the left columns (with รายการ), page 2 ราคาทุน … ราคากลาง at the same heights."""
    doc = pymupdf.open()
    _page(doc, width=595, height=842, cols=range(0, 5))
    pg = _page(doc, width=595, height=842, cols=range(5, 8), title=False)
    assert "รายการ" not in pg.get_text()
    f = tmp_path / "halves.pdf"
    doc.save(f)
    _check(P.read_bill(f))


def test_spaces_before_thai_marks_and_ocr_numbers():
    assert PR.fix_spaces("ต ำบลบางปู คูระบายน ้ำ") == "ตำบลบางปู คูระบายน้ำ"
    assert PR.fix_number("20.760.26") == "20,760.26" and PR.fix_number("ว 2.000.00") == "2,000.00"
    assert PR.fix_number("561.19.") == "561.19" and PR.fix_number("งานดิน") == "งานดิน"
    assert PR.heading("หนวย") == "หน่วย" and PR.heading("ลำดoaับที") == "ลำดับที่" and PR.heading("1.2 งานดิน") == "1.2 งานดิน"


def test_scan_figures_put_right_by_the_line_itself():
    it = P.Item(name="2.6 งานสกัดท่อ", unit="งาน", qty=100, cost=2000, price=2000, factor=1.3624, mid=2724.8,
                code="2.6")
    it2 = P.Item(name="1.2 งานดิน", unit="ลบม", qty=50.4, cost=20760.26, price=411.91, factor=1.3624, mid=28283.78)
    fixes = P.repair_numbers([it, it2])
    assert it.qty == 1 and it2.unit == "ลบ.ม." and any("จำนวน 100 → 1" in f for f in fixes)


@pytest.mark.skipif(not shutil.which("tesseract") and not __import__("readwanicn.boqread").boqread.tesseract_path(),
                    reason="no OCR program")
def test_scanned_pdf_by_ocr(tmp_path):
    doc = pymupdf.open()
    _page(doc)
    pix = doc[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    scan = pymupdf.open()
    pg = scan.new_page(width=842, height=595)
    pg.insert_image(pg.rect, pixmap=pix)
    f = tmp_path / "scan.pdf"
    scan.save(f)
    p = P.read_bill(f)
    assert p.read_ocr == 1
    assert P.r2(p.mid_price) == 8780561.58 and len(p.leaves) == 3, (p.mid_price, [(i.name, i.mid) for i in p.leaves])
