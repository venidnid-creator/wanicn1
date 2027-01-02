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
    assert wb.count("_xlnm.Print_Titles") >= 2             # the header on every page
    assert "สถานะราคา" in wb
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


def test_the_sheet_scrolls_the_status_is_one_line_and_its_own_page():
    """Owner 2 Jan «เลื่อนเซลล์ลงไม่ได้»: the frozen rows over the table are the title, one status line and the header;
    the counts were off screen in a wide merged cell — the status page reads them at the left, one material a row."""
    res, st = _book()
    sh = T.detail_boq_sheet(res, st, 9)
    assert sh.freeze == 3 and sh.print_rows == "$3:$3"
    assert sum(sh.heights.get(r, 22) for r in range(1, sh.freeze + 1)) < 200
    ps = T.price_status_sheet(st, "BOQ")
    vals = [r[2][0] for r in ps.rows if len(r) > 2 and r[0][0] == "วัสดุที่ต้องมีราคา (ชนิด)"]
    assert vals == [f"{st['need']:,}"]
    assert sum(1 for r in ps.rows if isinstance(r[0][0], int)) == len(st["missing"])
    assert max(ps.heights.values()) < 120


def test_the_building_summary_is_ready_to_print():
    """Owner 2 Jan (the summary CSV opened raw): the summary sheet framed, its header repeated, fitted to A4."""
    import zipfile as Z
    rows = [("อาคารหลัก", 12570.2, 609566.36, 622136.56, 1.3067, 812945.84),
            ("โรงจอดรถ", 29079.3, 23603.29, 52682.59, 1.3073, 68871.95),
            ("รวมทุกอาคาร", 41649.5, 633169.65, 674819.15, None, 881817.79)]
    sh = T.parts_summary_sheet(rows, "", ["⚠ อาคารหลัก: ยังไม่มีราคาวัสดุ 194 รายการ"])
    assert sh.freeze == 3 and sh.print_rows == "$3:$3" and "A1:F1" in sh.merges and "&P" in sh.footer
    z = Z.ZipFile(io.BytesIO(T.parts_summary_xlsx_bytes(rows, "", [])))
    x = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert 'paperSize="9"' in x and 'fitToWidth="1"' in x and 'state="frozen"' in x


def test_prices_on_open_are_quiet_and_once_a_month(monkeypatch, tmp_path):
    """Review 2 Jan: opening the BOQ fetches the province's prices by itself — never a warning box when the service
    does not answer, and not again on the next opening once this month's were fetched."""
    import os
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from core import wanic_province as P
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, BoqDialog
    from tests.test_wanic_building import _App
    monkeypatch.setenv("WANIC_PRICE_DIR", str(tmp_path))
    boxes, calls = [], []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: boxes.append(a))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)

    def down(*a, **k):
        calls.append(a[0])
        raise P.FetchError("ไม่ตอบ")
    monkeypatch.setattr(P, "fetch_tpso", down)
    monkeypatch.setattr(P, "fetch_online", down)
    bp = BuildingPanel(_App(Scene()))
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    d["province"] = "เพชรบุรี"
    bp._write(d)
    monkeypatch.delenv("WANIC_OFFLINE", raising=False)
    dl = BoqDialog(bp)
    dl._prices_on_open()
    assert not boxes and calls.count("เพชรบุรี") >= 1
    n = len(calls)
    assert all(c == "เพชรบุรี" for c in calls)               # the service is down: no neighbour after it
    # a month fetched: the next opening does not fetch again
    monkeypatch.setattr(P, "fetch_tpso", lambda prov, *a, **k: (calls.append(prov), ([], P.last_month(), ""))[1])
    dl._prices_on_open()
    m = len(calls)
    dl._prices_on_open()
    assert len(calls) == m and m > n
    os.environ["WANIC_OFFLINE"] = "1"
