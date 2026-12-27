"""BOQ รายละเอียด พร้อมพิมพ์ A4 และ A3 (owner 27 Dec «จัดรูปให้สวยงาม พร้อมพิมพ์ออกได้เลย … ทั้ง A3 A4», «ทุกชุดที่ส่งออก»)."""
import io
import re
import zipfile

from core import wanic_house_gallery as G
from core import wanic_quantities as Q
from core import wanic_takeoff as T


def _book():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    res = Q.compute(d)
    return res, Q.price_status(d, res)


def test_two_sheets_ready_to_print_on_a4_and_a3():
    res, st = _book()
    z = zipfile.ZipFile(io.BytesIO(T.detail_boq_xlsx_bytes(res, st, "BOQ — อาคารหลัก")))
    wb = z.read("xl/workbook.xml").decode("utf-8")
    assert "BOQ A4" in wb and "BOQ A3" in wb
    assert wb.count("_xlnm.Print_Titles") == 2             # the header on every page
    s1, s2 = (z.read(f"xl/worksheets/sheet{i}.xml").decode("utf-8") for i in (1, 2))
    assert 'paperSize="9"' in s1 and 'paperSize="8"' in s2
    for s_ in (s1, s2):
        assert 'orientation="landscape"' in s_ and 'fitToWidth="1"' in s_
        assert 'state="frozen"' in s_ and "&amp;P" in s_
        assert 's="21"' in s_ or 's="22"' in s_ or not any(ln.get("missing") for ln in res["lines"])
        assert "รวมค่างานต้นทุน" in s_
    # A4 joins columns so the text stays readable
    assert len(re.findall("<col ", s1)) < len(re.findall("<col ", s2))


def test_every_line_is_on_the_sheet():
    res, st = _book()
    sh = T.detail_boq_sheet(res, st, 9)
    descs = {str(r[1][0]) for r in sh.rows if len(r) > 1}
    assert all(ln["desc"] in descs for ln in res["lines"])


def test_the_excel_book_carries_them_too():
    res, st = _book()
    z = zipfile.ZipFile(io.BytesIO(T.boq_xlsx_bytes(T.compute([], {}), {}, backup=res, status=st)))
    wb = z.read("xl/workbook.xml").decode("utf-8")
    assert "BOQ A4" in wb and "BOQ A3" in wb and "แบ็กอัพชีต" in wb
