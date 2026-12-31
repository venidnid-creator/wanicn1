"""Owner 31 Dec: «เมื่อผู้ใช้กดปุ่ม ให้โปรแกรมไปหาตำแหน่งที่ดินและสร้างพื้นที่ได้ด้วย» — a LandsMaps point, a Google
Maps link or a deed's sheet number ties the pegs, then the pegs and ground are made and Google Earth goes there."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PEGS = [("หมุด 1", 0.0, 0.0), ("หมุด 2", 40.0, 0.0), ("หมุด 3", 40.0, 30.0), ("หมุด 4", 0.0, 30.0)]


def test_latlon_and_links_are_read():
    from core import wanic_parcel as P
    assert P.parse_latlon("7.912345, 98.354321") == (7.912345, 98.354321)
    assert P.parse_latlon("98.354321, 7.912345") == (7.912345, 98.354321)
    assert P.parse_latlon("https://www.google.com/maps/place/x/@7.9,98.3,17z/data=!3d7.912345!4d98.354321") \
        == (7.912345, 98.354321)
    assert P.parse_latlon("https://maps.google.com/?q=7.91,98.35") == (7.91, 98.35)
    assert P.parse_latlon("หมุด 1, 432400, 871500") is None
    assert P.parse_latlon("40.7, -74.0") is None                     # outside Thailand


def test_the_middle_of_the_parcel_goes_to_the_point():
    from core import wanic_parcel as P, wanic_survey as S
    loc = P.locate("7.912345, 98.354321", PEGS)
    (nm, (E, N)), = loc["known"].items()
    u = S.to_utm(7.912345, 98.354321, "WGS84")
    assert nm == "หมุด 1" and abs(E + 20 - u["E"]) < 1e-6 and abs(N + 15 - u["N"]) < 1e-6
    assert loc["datum"] == "WGS84" and loc["zone"] == 47 and loc["approx_m"] == 0
    assert P.locate("หมุด 1, 432400, 871500", PEGS) is None              # a peg's UTM: the old way


def test_a_sheet_number_gives_an_approximate_place():
    from core import wanic_parcel as P, wanic_mapping as M, wanic_survey as S
    u = S.to_utm(7.912345, 98.354321, "Indian 1975")
    no = M.land_sheet(u["E"], u["N"], u["zone"])["no"]               # «4624I2874»
    loc = P.locate(f"{no[:4]} {no[4:-4]} {no[-4:]}", PEGS)
    (_nm, (E, N)), = loc["known"].items()
    assert loc["datum"] == "Indian 1975" and abs(E + 20 - 429000) < 1e-6 and abs(N + 15 - 875000) < 1e-6
    assert loc["approx_m"] > 1000 and "โดยประมาณ" in loc["how"]
    sub = P.locate(f"{no}-07 (1:1000)", PEGS)
    assert sub["approx_m"] < 400


def test_the_button_ties_makes_and_opens_earth(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    out = sp.landdoc_find("7.912345, 98.354321", open_=False)
    assert out is not None and "98.35" in out[1]
    assert sp.ld_datum.currentText() == "WGS84" and sp.ld_zone.currentData() == 47
    assert sp.pa_k1.text().startswith("A, ")
    assert "ตำแหน่งแปลง" in sp.ld_out.toPlainText()


def test_the_parcel_report_has_the_document_the_place_and_the_sources(tmp_path):
    """Owner 31 Dec: a report button in the land document tab — all the survey of the parcel and its sources."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_parcel_report as PR
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.ld_doc["fields"] = {"deed": "1234", "parcel": "56", "province": "ภูเก็ต"}
    p0 = tmp_path / "local.pdf"
    assert sp.landdoc_report(str(p0)) >= 4 and p0.stat().st_size > 5000
    assert "ยังไม่ผูกพิกัดจริง" in sp.ld_out.toPlainText()
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    p1 = tmp_path / "real.pdf"
    n = sp.landdoc_report(str(p1))
    assert n >= 7 and p1.stat().st_size > p0.stat().st_size
    res = sp.parcel_run()
    heads = [h for h, _b in PR.sources(res, {"doc": sp.ld_doc, "geo": [1]}, True)]
    assert {"เนื้อที่จากพิกัด", "เกณฑ์ชั้นงาน", "ตำแหน่งแปลง", "UTM ↔ ละติจูด/ลองจิจูด", "ระวางแผนที่"} <= set(heads)


def test_pegs_already_on_utm_are_not_moved():
    """Review 31 Dec: «หาตำแหน่ง» on pegs from a CSV (real UTM) compares, never shifts them."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_survey as S
    sp = SurveyPanel()
    u = S.to_utm(7.912345, 98.354321, "WGS84")
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    for i, (e, n) in enumerate(((0, 0), (40, 0), (40, 30), (0, 30))):
        sp.ld_tab.item(i, 1).setText(f"{u['E'] + e:.3f}")
        sp.ld_tab.item(i, 2).setText(f"{u['N'] + n:.3f}")
    before = sp.landdoc_pegs()
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    assert sp.landdoc_pegs() == before and not sp.pa_k1.text()
    assert "ไม่เลื่อนหมุด" in sp.ld_out.toPlainText() and "25.0 ม." in sp.ld_out.toPlainText()


def test_a_sheet_number_with_an_arabic_quarter():
    from core import wanic_parcel as P
    a, b = P.locate("4624 I 2874", PEGS), P.locate("4624 1 2874", PEGS)
    assert a and b and a["known"] == b["known"]
