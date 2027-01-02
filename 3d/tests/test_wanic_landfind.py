"""Owner 31 Dec: «เมื่อผู้ใช้กดปุ่ม ให้โปรแกรมไปหาตำแหน่งที่ดินและสร้างพื้นที่ได้ด้วย» — a LandsMaps point, a Google
Maps link or a deed's sheet number ties the pegs, then the pegs and ground are made and Google Earth goes there."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")             # the street-map tiles: the tests give their own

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


def test_the_report_names_the_sheets_and_maps_two_km_around(tmp_path, monkeypatch):
    """Owner 31 Dec: «แผ่นระวาง เลขอะไร» and a 2 km map with the roads, streams and rivers (street-map tiles; the
    report still comes without the internet)."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QColor, QImage
    from core import wanic_parcel as P
    from plugins.wanic_survey import SurveyPanel
    sh = P.land_sheets(7.912345, 98.354321)
    assert sh["label"] == "4624 I 2874" and sh["l7018"] == "4624 I"
    assert P.same_sheet("4624 I 2874", sh) and P.same_sheet("4624 1 2874-07", sh)
    assert P.same_sheet("4624 II 2874", sh) is False and P.same_sheet("", sh) is None
    urls = []

    def fake(url, timeout):
        urls.append(url)
        im = QImage(256, 256, QImage.Format_RGB32)
        im.fill(QColor("#F4F1E8"))
        b = QBuffer()
        b.open(QBuffer.WriteOnly)
        im.save(b, "PNG")
        return bytes(b.data())
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.ld_doc["fields"] = {"rawang": "4624 I 2874"}
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    sp._report_opener = fake
    n1 = sp.landdoc_report(str(tmp_path / "a.pdf"))
    assert urls and any("World_Street_Map" in u for u in urls) and any("World_Imagery" in u for u in urls)
    sp._report_opener = None                                      # WANIC_OFFLINE: no picture, same pages
    assert sp.landdoc_report(str(tmp_path / "b.pdf")) == n1


def test_five_radii_and_the_close_ones_on_the_satellite_picture(tmp_path):
    """Owner 31 Dec: 2 km, 500 m, 100 m, then 50 m and 10 m «จะได้สมจริง» — the satellite picture for the close ones;
    a zoom with no picture (the same placeholder for every tile) falls back one level."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QColor, QImage
    from plugins.wanic_survey import SurveyPanel
    asked = []

    def png(colour, size=256):
        im = QImage(size, size, QImage.Format_RGB32)
        im.fill(QColor(colour))
        b = QBuffer()
        b.open(QBuffer.WriteOnly)
        im.save(b, "PNG")
        return bytes(b.data())
    blank = png("#CCCCCC", 8)

    def fake(url, timeout):
        z = int(url.split("/tile/")[1].split("/")[0])
        asked.append(("World_Imagery" in url, z))
        if "World_Imagery" in url and z >= 20:
            return blank
        x = int(url.rsplit("/", 1)[1])
        return png(f"#{(z * 37) % 256:02x}{x % 256:02x}40")            # each tile its own picture
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    sp._report_opener = fake
    sp.landdoc_report(str(tmp_path / "r.pdf"))
    imagery = sorted({z for sat, z in asked if sat})
    assert imagery == [19, 20]                          # 20 tried, the placeholder seen, 19 used
    assert any(not sat for sat, _z in asked)            # the street map for the wide ones


def test_the_report_is_a_book_with_a_cover_and_contents(tmp_path):
    """Owner 31 Dec «เพิ่มหน้าปกและสารบัญให้เป็นรูปเล่ม»; «ตัดภาพที่ 6 ทิ้ง» — no 10 m map."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_parcel_report as PR
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.landdoc_find("7.912345, 98.354321", open_=False)
    res = sp.parcel_run()
    info = {"doc": {}, "geo": __import__("core.wanic_parcel", fromlist=["geo"]).geo(res, 47, "WGS84"), "zone": 47,
            "datum": "WGS84"}
    plain = PR.write(str(tmp_path / "plain.pdf"), res, dict(info))
    book = PR.write(str(tmp_path / "book.pdf"), res, dict(info, book=True))
    assert book == plain                                # the body's pages, numbered the same
    from PySide6.QtPdf import QPdfDocument
    d = QPdfDocument()
    d.load(str(tmp_path / "book.pdf"))
    assert d.pageCount() == plain + 2                   # + the cover and the contents
    toc = PR._body(PR._Rep(str(tmp_path / "t.pdf"), dict(info, project="", engineer="", qualification="")), res,
                   dict(info, project="", engineer="", qualification=""), None)
    heads = [h for h, _n in PR.contents(toc)]
    assert heads[0] == "ข้อมูลแปลง เอกสารที่ดิน และเลขระวาง"
    assert any("รัศมี 50 ม." in h for h in heads) and not any("รัศมี 10 ม." in h for h in heads)
    assert PR.thai_date(__import__("datetime").date(2026, 12, 31)) == "31 ธันวาคม 2569"


def test_an_unreadable_known_peg_does_not_stop_the_report():
    """Owner 1 Jan (screenshot): «อ่านหมุดที่รู้พิกัดไม่ได้: «4625»» stopped «ส่งออกรายงานแปลง». Now the box is read as a
    sheet / lat-long when it is one, else left out with a note; a sheet number without its scale is asked for."""
    import pytest
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sp.pa_k1.setText("4625")
    assert sp._pa_known() == {} and "ระวางแผนที่ L7018" in sp.ld_out.toPlainText()   # a map sheet, not a peg
    assert sp._ld_tie("4625 II") is False and "4625 II อำเภอถลาง" in sp.ld_out.toPlainText()
    sp.parcel_run()                                                 # no error: local coordinates
    assert sp._ld_real(ask=False) is False                          # «4625» alone is not a tie (imagery asks)
    sp.pa_k1.setText("4625 II 2400-2 (1:1000)")
    assert list(sp._pa_known()) == ["A"]
    with pytest.raises(ValueError, match="มาตราส่วน"):
        sp._ld_tie("4625 II 2400-2")
    sp.pa_k1.clear()


def test_the_deeds_road_along_a_side_and_its_sheet_scale():
    """Owner 1 Jan: «โฉนดมีทางสาธารณะ แต่ไม่สร้าง» — a road built from the side the deed draws it on (outside the
    parcel, half its width off the side); the deed's «มาตราส่วนในระวาง ๑:๑๐๐๐» completes a sheet typed without it."""
    import math
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_landdoc as LD
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    labs = sp.road_sides()
    assert len(labs) == 4 and labs[0][0].startswith("A → B")
    sp.ld_road_w.setValue(6.0)
    (g, roads), = sp.landdoc_road_sides([0])
    pts = g.ext["wanic_site_road"]["pts"]
    pegs = sp.landdoc_pegs()
    side_y = pegs[1][2] - pegs[0][2]                                  # model coordinates: from the first peg
    ys = [p[1] for p in pts]
    inside = sum(1 for p in pts if 0 < p[1] - side_y < 30) + sum(1 for p in pts if 0 < side_y - p[1] < 30)
    assert all(abs(abs(y - side_y) - 3.0) < 1e-6 for y in ys)         # 3 m off the side (half of 6 m)
    assert math.dist(pts[0], pts[1]) > 40                              # past both ends
    two = sp.landdoc_road_sides([0, 3])
    assert len(two) == 2
    t = "ระวาง 4625 II 2498-2   เลขที่ดิน 56\nมาตราส่วนในระวาง ๑: ๑๐๐๐"
    sp.ld_doc = LD.parse_text(t)
    assert sp._with_sheet_scale("4625 II 2498-2") == "4625 II 2498-2 (1:1000)"
    sp.pa_k1.setText("4625 II 2498-2")
    assert list(sp._pa_known()) == [pegs[0][0]]
    sp.pa_k1.clear()


def test_a_deed_photo_is_read_checked_and_used_everywhere(tmp_path):
    """Owner 1 Jan «ต้องอ่านให้หมดทุกข้อมูล และนำมาใช้ให้ผู้ใช้ทำงานง่ายที่สุด» · «อ้างอิงได้ตามประกาศจังหวัด ผังเมือง L7018
    ข้อมูลให้สัมพันธ์กัน» · «N E Z หรือค่าพิกัดอื่น … ที่ดินอยู่ในตำแหน่งใดของประเทศไทย» · «เชื่อมต่อไปยัง Google»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_landdoc as LD
    # what OCR made of the owner's Phuket deed photo (the words kept, the small print mangled)
    ocr = ("ตําแหน่งที่สิน Aa ะรา\" 4625112498-2 are\nAwa ไม้ขาว ถลาง จงหว 2 A ภูเก็ต\n(หนึ่งไร่สามงานท้าสิบ\n"
           "มาคราสวนเนระวาง ๑:๑๐๐๐\n0839 1301 1ก\n0282]| =e ถนนสายบ้านทุ่งตา=บ้านบ่อสอม\n0073")
    doc = LD.parse_text(ocr)
    f = doc["fields"]
    assert doc["rnw"] == (1, 3, 50.0)
    assert f["rawang"] == "4625 II 2498-2" and f["rawang_scale"] == "1000"
    assert f["province"] == "ภูเก็ต" and f["amphoe"] == "ถลาง"
    assert f["roads"] == ["ถนนสายบ้านทุ่งตา – บ้านบ่อสอม"] and "1301" in f["peg_names"]
    sp = SurveyPanel()
    sp.ld_doc = dict(doc, how="OCR")
    used = sp.landdoc_review(ask=False, edits={"tambon": "ไม้ขาว", "peg_names": "0929 0856 1301 0073 0282 1044"})
    out = sp.ld_out.toPlainText()
    assert used["tambon"] == "ไม้ขาว" and sp.ld_road_name.text() == "ถนนสายบ้านทุ่งตา – บ้านบ่อสอม"
    assert (sp.ld_rai.value(), sp.ld_ngan.value(), sp.ld_wa.value()) == (1, 3, 50.0)
    assert "4625 II" in out and "L7018" in out and "UTM WGS 84 โซน 47" in out and "Indian 1975" in out
    assert "ละติจูด 8.1" in out and "google.com/maps" in out and "ประกาศจังหวัดภูเก็ต" in out
    url = sp.landdoc_maps(open_=False)                             # no pegs yet: the deed's place on Google Maps
    assert url and "8.1" in url and "98.3" in url
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["0929", "0856", "1301", "0073"])
    assert sp.pa_k1.text().startswith("0929, ") and sp._real_quiet()   # tied from the deed's sheet


def test_every_tab_fills_from_the_parcel_when_opened():
    """Owner 1 Jan «เมื่อแสดงเนื้อที่แล้ว เมนูย่อยต่าง ๆ ให้แสดงข้อมูลได้เลย โดยอ้างอิงจากเนื้อที่ที่สร้างแล้ว»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424700.0, 899800.0), ("B", 424771.0, 899802.0), ("C", 424780.0, 899770.0),
                ("D", 424705.0, 899765.0)])
    names = {sp.tabs.tabText(i): i for i in range(sp.tabs.count())}
    sp.tabs.setCurrentIndex(names["ทิศ มุม ปรับแก้ รายงาน"])
    assert "A" in sp.pa_out.toPlainText()
    sp.tabs.setCurrentIndex(names["เนื้อที่"])
    assert "ตร.ม." in sp.a_out.toPlainText() and sp.a_tab.item(0, 0).text() == "A"
    sp.tabs.setCurrentIndex(names["แผนที่ / เส้นโครง"])
    assert abs(sp.m_E.value() - 424739.0) < 1 and "กลางแปลง" in sp.m_out.toPlainText()
    sp.tabs.setCurrentIndex(names["พิกัด / UTM"])
    assert abs(sp.c_N.value() - 899784.25) < 1
    sp.tabs.setCurrentIndex(names["รายงานแปลงที่ดิน"])
    assert sp.lr_corners.item(0, 0).text() == "A"
    sp.tabs.setCurrentIndex(names["วงรอบ"])                           # owner 1 Jan: it showed a 100 m sample (6 ไร่)
    from core import wanic_survey as S
    pts = [(e, n) for _m, e, n in sp.landdoc_pegs()]
    out = sp.t_out.toPlainText()
    assert S.rai_text(S.area(pts)) in out and "6 ไร่" not in out
    import re
    e1 = float(re.search(r"^\s+1\s+E ([\d,.]+)", out, re.M).group(1).replace(",", ""))
    assert abs(e1 - 424771.0) < 0.01 and "มุมคลาดเคลื่อน +0.0″" in out   # the traverse comes back onto the pegs
    from PySide6.QtWidgets import QTableWidgetItem
    sp.t_tab.setItem(0, 0, QTableWidgetItem("90 00 10"))              # a measured angle typed in
    sp.tabs.setCurrentIndex(names["เนื้อที่"])
    sp.tabs.setCurrentIndex(names["วงรอบ"])
    assert sp.t_tab.item(0, 0).text() == "90 00 10"                   # kept: the parcel did not change
    sp.ld_fill([("A", 424700.0, 899800.0), ("B", 424772.0, 899802.0), ("C", 424780.0, 899770.0),
                ("D", 424705.0, 899765.0)])
    sp.tabs.setCurrentIndex(names["เนื้อที่"])
    sp.tabs.setCurrentIndex(names["วงรอบ"])
    assert sp.t_tab.item(0, 0).text() != "90 00 10"                   # a new parcel: filled again


def test_zoning_window_opens_on_the_parcel():
    import math
    """Owner 1 Jan (screenshot: E N empty): «เมื่อนำเข้ามา ให้แสดงข้อมูลได้เลย» — the window takes the deed's
    province and the parcel's middle (tied from the sheet), and reads the notices' maps at once."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_landdoc as LD
    sp = SurveyPanel()
    sp.ld_doc = LD.parse_text("ระวาง 4625 II 2498-2  เลขที่ดิน 56\nจังหวัด ภูเก็ต\nมาตราส่วนในระวาง ๑:๑๐๐๐")
    sp.landdoc_use({"rawang": "4625 II 2498-2", "rawang_scale": "1000", "province": "ภูเก็ต"})
    dlg = sp.zoning_open(show=False)
    assert dlg.province() == "ภูเก็ต" and abs(dlg.e.value() - 424417) < 5 and abs(dlg.n.value() - 900051) < 5
    assert dlg.where.get("env_label")                                   # the notice's area read at once
    sp.ld_rai.setValue(1)
    sp.landdoc_trace([(0, 0), (70, 0), (70, 35), (0, 35)], ["A", "B", "C", "D"])
    dlg2 = sp.zoning_open(show=False)                                   # tied pegs: their middle
    assert abs(dlg2.e.value() - 424417) < 60
    from core import wanic_survey as S
    u = S.to_utm(8.1424932, 98.31371527, "WGS84")                      # LandsMaps' own point for this deed
    assert math.dist((u["E"], u["N"]), (dlg.e.value(), dlg.n.value())) < 250   # the sheet is 500 m: in it
    dlg.deleteLater()
    dlg2.deleteLater()


def test_landsmaps_box_places_the_parcel_exactly():
    """Owner 1 Jan (LandsMaps screenshot «ต้องการแบบนี้ครับ»): the «ข้อมูลแปลงที่ดิน» box pasted → the fields, the
    area, and the pegs tied on «ค่าพิกัดแปลง»; the road button with no line offers the parcel's sides."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 0.0, 0.0), ("B", 71.0, 2.2), ("C", 80.5, -33.7), ("D", 11.0, -35.1)])
    box = ("ข้อมูลแปลงที่ดิน\nเลขโฉนดที่ดิน xxxx87\nหน้าสำรวจ xxxx75\nเลขที่ดิน xxxx56\nระวาง 4625 II 2498-02 (1000)\n"
           "ตำบล ไม้ขาว\nอำเภอ ถลาง\nจังหวัด ภูเก็ต\nเนื้อที่ 1 ไร่ 3 งาน 50.5 ตารางวา\nค่าพิกัดแปลง 8.14249320,98.31371527\n")
    info = sp.landdoc_landsmaps(box)
    f = sp.ld_doc["fields"]
    assert f["rawang"] == "4625 II 2498-2" and f["rawang_scale"] == "1000" and f["tambon"] == "ไม้ขาว"
    assert "deed" not in f or "x" not in f["deed"]                       # the hidden digits are not taken
    assert (sp.ld_rai.value(), sp.ld_ngan.value(), sp.ld_wa.value()) == (1, 3, 50.5)
    assert info["latlon"] == (8.1424932, 98.31371527) and sp._real_quiet() and sp._real_quiet_table()
    pegs = sp.landdoc_pegs()                                           # owner 1 Jan: the table itself on real N E
    assert 424300 < pegs[0][1] < 424500 and 900000 < pegs[0][2] < 900200
    assert "ตารางหมุดเป็นพิกัดจริงแล้ว" in sp.ld_out.toPlainText()
    assert "อยู่ในกรอบระวาง ✓" in sp.ld_out.toPlainText()               # checked against the deed's sheet
    from core import wanic_parcel as PA
    fr = PA.deed_links({"rawang": "4625 II 2498-2", "rawang_scale": "1000"})["frame"]
    assert PA.in_sheet(fr, 8.1424932, 98.31371527)["inside"] and not PA.in_sheet(fr, 8.20, 98.31)["inside"]
    assert "8.14249320, 98.31371527" in sp.ld_out.toPlainText()
    got = []
    sp.landdoc_road_sides = lambda sides=None: got.append("sides") or []
    sp.landdoc_road()                                                  # no line selected (no model): the sides
    assert got == ["sides"]


def test_a_sheet_gives_its_frame_n_e_and_a_dem_z():
    """Owner 1 Jan «เมื่อรู้ว่าเป็นแผ่นระวางแผ่นไหนแล้ว ค่า N E Z ก็หาได้จากระวาง»: the L7018 sheet's frame in UTM, and Z
    from the elevation tiles (a tile made here: terrarium height = R·256 + G + B/256 − 32768)."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage
    from core import wanic_parcel as PA
    fr = PA.sheet_frame_text(PA.l7018_of("4625 II"))
    assert "N 884,373 E 417,348" in fr[1] and "N 911,970 E 444,934" in fr[2]
    img = QImage(256, 256, QImage.Format_RGB32)
    img.fill(QColor(128, 15, 128))                                  # 32768 + 15 + 0.5 − 32768 = 15.5 m
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    png = bytes(buf.data())
    assert abs(PA.dem_height(8.1424932, 98.31371527, fetch=lambda _u: png) - 15.5) < 1e-6
    assert "15.5 ม." in PA.z_line(8.14, 98.31, fetch=lambda _u: png)
    assert "ต่ออินเทอร์เน็ต" in PA.z_line(8.14, 98.31)             # offline in the tests


def test_rings_round_the_parcel_and_the_waters_way(monkeypatch):
    """Owner 1 Jan «รัศมีจากขอบที่ดินทุกทาง 50 100 150 200 เมตร เพื่อใช้ในการดูทิศทางไหลของน้ำ»."""
    import math
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_parcel as PA
    sp = SurveyPanel()
    sp.ld_fill([("A", 424400.0, 900100.0), ("B", 424471.0, 900102.0), ("C", 424480.0, 900067.0),
                ("D", 424405.0, 900065.0)])
    assert [sp.ld_radius.itemData(i) for i in range(sp.ld_radius.count())] == [50, 100, 150, 200]
    lines = sp.radius_rings(200)
    assert "50 ม. · 100 ม. · 150 ม. · 200 ม." in lines[0]
    r200 = dict(sp._rings)[200.0]
    d = min(math.dist(p, (71.0, 2.0)) for p in r200)                  # from corner B (model: first peg = 0, 0)
    assert 199 < d < 201
    h = {"f": lambda la, lo: 20.0 + (lo - 98.31) * 111_320}            # rises to the east: water runs west
    w = PA.water_flow((8.14, 98.31), 100, height=h["f"])
    assert w["dir_th"] == "ตะวันตก" and abs(w["slope_pct"] - 100.0) < 3   # the fake is per degree, not per metre
    monkeypatch.setattr(PA, "water_flow", lambda ll, r: w)
    out = sp.flow_arrow(100)
    assert "ไปทางทิศตะวันตก" in out[0]


def test_grid_spot_heights_tied_to_the_pegs(tmp_path):
    """Owner 1 Jan: spot heights every 1–5 m in the picture's radius, another colour than the pegs, N E on the pegs'
    grid, Z moved to the pegs' surveyed Z; shown/hidden; CSV + contour DXF."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424400.0, 900100.0, 18.0), ("B", 424471.0, 900102.0, None), ("C", 424480.0, 900067.0, None),
                ("D", 424405.0, 900065.0, None)])
    assert [sp.ld_grid.itemData(i) for i in range(sp.ld_grid.count())] == [1, 2, 3, 4, 5]
    dem = lambda la, lo: 10.0 + (lo - 98.3) * 1000                    # noqa: E731 - a tilted ground
    g = sp.landdoc_grid(spacing=5, radius=50, height=dem)
    gp = g.ext["wanic_grid_points"]
    pts = gp["points"]
    assert len(pts) > 500 and all(abs((E - 424400.0) / 5 - round((E - 424400.0) / 5)) < 1e-6 for _n, E, _N, _Z in pts)
    f0 = next(iter(g.mesh.faces))
    assert f0.attrs["color"] == (1.0, 0.45, 0.05)                      # orange: made by the program
    import math
    near = min(pts, key=lambda p: math.dist((p[1], p[2]), (424400.0, 900100.0)))
    assert abs(near[3] - 18.0) < 0.5                                   # Z held to peg A's surveyed 18.00 m
    arr = sp._grid_arrows.ext["wanic_grid_points"]["field"]            # owner 1 Jan: arrows of the water's way
    assert arr and all(abs(az - 270.0) < 1.0 for _e, _n, az, _s in arr)  # the ground rises east: west everywhere
    assert "ลูกศรทิศทางน้ำไหล" in sp.ld_out.toPlainText() and "ไปทิศตะวันตก" in sp.ld_out.toPlainText()
    hid = []
    sp._show = lambda gs, on: hid.append(([g.name for g in gs if g is not None], on))
    sp.ld_flow_show.setChecked(False)                                  # owner 1 Jan: a switch each
    sp.ld_grid_show.setChecked(False)
    assert hid[0][1] is False and hid[0][0][0].startswith("ลูกศรทิศทางน้ำไหล")
    assert hid[1][1] is False and hid[1][0][0].startswith("จุดระดับตาราง")
    out = sp.grid_export(str(tmp_path / "pts.csv"))
    csv_ = (tmp_path / "pts.csv").read_text(encoding="utf-8-sig")
    assert csv_.startswith("name,N,E,Z,ตำแหน่ง,ระยะถึงแนวเขต (ม.)")
    assert ",ในแปลง," in csv_ and ",นอกแปลง,-" in csv_                  # each spot: in or out, and how far
    assert out[1].endswith("เส้นชั้นความสูง.dxf")
    import pytest
    with pytest.raises(ValueError, match="จุดมากเกินไป"):
        sp.landdoc_grid(spacing=1, radius=200, height=dem)


def test_roads_traced_from_a_street_map_and_the_fill_advice():
    """Owner 1 Jan: roads from the map with red edges; a compass; «ถมดินสูงประมาณกี่เซนติเมตร น้ำจะได้ไม่ท่วมบ้าน»."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage, QPainter, QPen
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_site_imagery as SIM
    img = QImage(400, 300, QImage.Format_RGB32)
    img.fill(QColor(243, 240, 207))                                   # the street map's ground
    p = QPainter(img)
    p.setPen(QPen(QColor(255, 255, 255), 9))
    p.drawLine(20, 150, 380, 150)                                     # a road across
    p.drawLine(200, 150, 200, 290)                                    # and one to the south
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    lines = SIM.road_lines(bytes(buf.data()))
    total = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for ln in lines for a, b in zip(ln, ln[1:]))
    assert 2 <= len(lines) <= 3 and total > 450                       # the T: whole, not in pieces
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424400.0, 900100.0, 20.00), ("B", 424471.0, 900102.0, None), ("C", 424480.0, 900067.0, None),
                ("D", 424405.0, 900065.0, None)])
    g, _r = sp.landdoc_road([(0.0, -40.0), (80.0, -40.0)])
    mats = {f.attrs.get("mat") for f in g.mesh.faces}
    assert {"ผิวถนน", "ขอบถนน"} <= mats                                # the red edges on the road
    dem = lambda la, lo: 12.0 + (la - 8.139) * 2000                    # noqa: E731 - lower to the south
    sp.landdoc_grid(spacing=2, radius=50, height=dem)
    assert any(t == "น. (N)" for _p, t in sp._compass(50, (424400.0, 900100.0), lambda e, n: (e, n),
                                                     [("A", 424400.0, 900100.0)]))
    sp.fill_road.setValue(20.20)                                      # the road surveyed 20.20 m
    r = sp.fill_advice(height=dem)
    assert abs(r["target"] - 20.50) < 1e-6 and r["why"].startswith("หลังถนน")
    assert r["fill_mean_m"] > 0 and "ถมดินสูงเฉลี่ยประมาณ" in sp.ld_out.toPlainText()


def test_road_names_and_numbers_from_the_map_text():
    """Owner 1 Jan «หากมีชื่อซอยให้ใส่ด้วย» · «เลขถนนให้ใส่ด้วย»: what the map prints along a road → its name."""
    from core import wanic_site_imagery as SIM
    assert SIM.road_name("Phuket 3034 Rural Rd") == "ทางหลวงชนบท ภก. 3034"
    assert SIM.road_name("ทางหลวงชนบท ภก. 3016") == "ทางหลวงชนบท ภก. 3016"
    assert SIM.road_name("ชอยบ่อสอมไม้ขาว") == "ซอยบ่อสอมไม้ขาว"            # OCR's ช for ซ
    assert SIM.road_name("Soi Bo Som Mai Khao") == "Soi Bo Som Mai Khao"
    assert SIM.road_name("ทางหลวงหมายเลข 402") == "ทางหลวงหมายเลข 402"
    assert SIM.road_name("~~ 7 ;;") == ""


def test_road_names_table_sets_names_and_numbers():
    """Owner 1 Jan: the soi's name and the road's number on each road built."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424400.0, 900100.0), ("B", 424471.0, 900102.0), ("C", 424480.0, 900067.0)])
    sp.ld_road_name.setText("ถนนตามแผนที่ 1")
    a = sp.landdoc_road([(0.0, -40.0), (80.0, -40.0)])
    sp.ld_road_name.setText("ถนนตามแผนที่ 2")
    b = sp.landdoc_road([(-20.0, -60.0), (-20.0, 40.0)])
    sp._made_roads = [a, b]
    out = sp.road_names_edit([("ทางหลวงชนบท ภก.", "3034"), ("ซอยบ่อสอมไม้ขาว", "")])
    assert out == ["ทางหลวงชนบท ภก. 3034", "ซอยบ่อสอมไม้ขาว"]
    assert "ทางหลวงชนบท ภก. 3034 กว้าง" in a[0].name and a[0].name.startswith("ถนนนอกแปลง: ")


def test_takua_pa_factory_table():
    """Owner 1 Jan «ทำได้เลย 2»: the Takua Pa notice's factory table (บัญชีท้ายประกาศ, pages 13–36) in the check."""
    from core import wanic_zoning as Z
    fl = Z.factory_list("พังงา", "เมืองตะกั่วป่า")
    assert fl and len(fl["list"]) == 153 and len({r["no"] for r in fl["list"]}) == 62
    r = {(x["no"], x["sub"]): x for x in fl["list"]}
    assert r[(12, 3)]["allow"] == {"สีเหลือง": [2], "สีส้ม": [2], "สีเขียว": [2, 3]}     # read off page 19
    assert r[(20, 1)]["allow"]["สีแดง"] == [2]
    out = Z.factory_check("พังงา", "สีเหลือง", "น้ำแข็ง", None, "", "เมืองตะกั่วป่า")
    assert out[0][0] == "ห้าม" and "ลำดับ 14" in out[0][1]
    assert Z.factory_check("พังงา", "สีเขียว", "12 (3)", 2, "", "เมืองตะกั่วป่า")[0][0] == "ได้"
    assert Z.factory_check("พังงา", "สีเหลือง", "การผลิตเชือก", 2, "1.3", "เมืองตะกั่วป่า")[0][0] == "ห้าม"   # ได้* only 1.12
    assert Z.factory_check("พังงา", "สีเหลือง", "การผลิตเชือก", 2, "1.12", "เมืองตะกั่วป่า")[0][0] == "ได้"
    assert Z.factory_check("พังงา", "สีส้ม", "น้ำดื่ม", 2, "2.9", "เมืองตะกั่วป่า")[0][0] == "ห้าม"      # 2.1–2.7 only
    msgs = [t for _s, t in Z.check("พังงา", "สีเหลือง", "โรงงาน", area="เมืองตะกั่วป่า")]
    assert any("บัญชีโรงงานท้ายประกาศ" in t for t in msgs)


def test_zoning_colour_on_the_parcel_and_what_may_be_built():
    """Owner 1 Jan «ทำได้เลย 1»: the plan's colour on the parcel, and each building use checked against the notice."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("A", 424400.0, 900100.0), ("B", 424471.0, 900102.0), ("C", 424480.0, 900067.0), ("D", 424405.0, 900065.0)])
    g = sp.zoning_on_parcel("ภูเก็ต", "สีเขียว")
    z = g.ext["wanic_zoning_parcel"]
    assert g.mesh.faces[0].attrs["mat"] == "สีผังเมือง" and g.mesh.faces[0].attrs["color"][1] > 0.5   # green
    states = {u: a for a, u, _t in z["uses"]}
    assert states["อาคารขนาดใหญ่"] == "✗"                               # ข้อ 12: ห้ามอาคารขนาดใหญ่
    assert "สร้างอะไรได้บ้าง" in sp.ld_out.toPlainText()
    sp.zoning_on_parcel("ภูเก็ต", "สีเขียว")                              # again: replaced, not doubled
    assert sum(1 for x in app.scene.groups if (x.ext or {}).get("wanic_zoning_parcel")) == 1


def test_province_control_pegs_import_near_and_traverse_start(tmp_path, monkeypatch):
    """Owner 1 Jan «ทำได้เลย 7»: the province's control pegs from a list file, the nearest to the parcel, the start."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from core import wanic_controlpegs as CP
    f = tmp_path / "pegs.csv"
    f.write_text("ชื่อหมุด,N,E,Z\nD10001,900250.000,424300.000,18.520\nD10002,900900.000,425100.000,22.100\n"
                 "D10003,905000.000,430000.000,40.000\n", encoding="utf-8")
    r = CP.import_list("ภูเก็ต", f, issued="2026-01-15")
    assert r == {"added": 3, "updated": 0, "kept": 0, "count": 3}
    g = tmp_path / "new.txt"
    g.write_text("D10002  900900.500  425100.000  22.150\n", encoding="utf-8")       # a newer issue, one peg updated
    r = CP.import_list("ภูเก็ต", g, issued="2027-01-01")
    assert r["updated"] == 1 and r["count"] == 3 and CP.pegs("ภูเก็ต")["D10002"]["was"]["N"] == 900900.0
    near = CP.near("ภูเก็ต", 424400.0, 900100.0, k=2)
    assert [x[0] for x in near] == ["D10001", "D10002"] and abs(near[0][2] - __import__("math").hypot(100, 150)) < 1e-6
    assert "ตรวจว่ามีประกาศ" in CP.due("ภูเก็ต", today=__import__("datetime").date(2028, 3, 1))
    assert CP.due("ภูเก็ต", today=__import__("datetime").date(2027, 3, 1)) == ""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424400.0, 900100.0), ("B", 424471.0, 900102.0), ("C", 424480.0, 900067.0)])
    sp._parcel_centre = lambda: (424450.0, 900090.0, 47, "WGS84")
    sp._job_province = lambda: "ภูเก็ต"
    pa, _pb = sp.control_pegs_use("D10001", "D10002")
    assert sp.t_E.value() == 424300.0 and sp.t_az.text() == CP.azimuth_dms((424300.0, 900250.0), (425100.0, 900900.5))


def test_peg_names_from_the_sketch_and_azimuth_bearing_at_every_peg():
    """Owner 1 Jan (report review): the deed's number and sheet were taken for pegs — the names come from the
    sketch, each clicked peg named after the number beside it; the report gives the azimuth and bearing at each peg."""
    from core import wanic_landdoc as LD
    from core import wanic_parcel as P
    f = LD.deed_more("โฉนดที่ดิน เลขที่ ๕๖๖๘๗ หน้าสำรวจ ๔๘๗๕\nระวาง 4625 II 2498-2\nมาตราส่วนในระวาง ๑:๑๐๐๐ รูปแผนที่\n"
                     "0839 1301\n0282\n0073\nร44๕3\nออก ณ วันที่ สิบสอง")
    assert f["peg_names"] == ["0839", "1301", "0282", "0073"]        # not 5668/4875/4625/2498/1000, nor «44๕3»
    labels = [("0929", 306, 907), ("1301", 615, 906), ("1044", 237, 1026), ("0282", 237, 1059), ("0728", 327, 1104),
              ("0073", 587, 1100)]
    clicks = [(288, 915), (520, 913), (615, 916), (588, 1048), (325, 1049), (293, 1043), (290, 1017)]
    assert LD.names_by_labels(clicks, labels) == ["0929", "", "1301", "0073", "0728", "0282", "1044"]
    sides = P._sides(["A", "B", "C"], [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)])
    st = {s["name"]: s for s in P.stations(sides)}
    assert st["B"]["back_to"] == "A" and st["B"]["back_dms"].startswith("270") and st["B"]["back_bearing"].endswith("90°00′00″ W")
    assert st["B"]["fore_to"] == "C" and st["B"]["fore_dms"].startswith("0") and st["B"]["fore_bearing"].startswith("N 0")


def test_subdivide_the_parcel_and_take_a_public_way(tmp_path):
    """Owner 1 Jan «ปุ่มแบ่งที่ดิน และปุ่มหักเป็นทางสาธารณะ … แบ่งกี่แปลง ทางกว้างกี่เมตร มีกี่ด้าน จากขอบที่ดิน»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_subdivide as SD
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("0282", 0.0, 0.0), ("1044", -1.305, 2.911), ("0929", -1.573, 33.934), ("0856", 68.169, 34.703),
                ("1301", 86.374, 33.699), ("0073", 78.978, -1.205), ("0728", 8.902, -1.740)])
    r = sp.subdivide(4, 6.0, [5], 5)                                   # the way along the south side 0073 → 0728
    assert abs(r["area"] - 3000.0) < 0.05 and r["way_area"] > 400
    assert abs(sum(x["area"] for x in r["lots"]) + r["way_area"] - r["area"]) < 0.05
    assert max(x["area"] for x in r["lots"]) - min(x["area"] for x in r["lots"]) < 0.05       # equal lots
    assert all(x["front"] > 5 for x in r["lots"])                     # every lot reaches the way
    assert "หักทางสาธารณะกว้าง 6.00 ม." in sp.ld_out.toPlainText()
    N = r["pegs"]                                                     # new pegs, the deed's kept, shared noted
    assert [q[0] for q in N["new"]] == [f"ม{i}" for i in range(1, 9)]
    assert N["rings"]["ทางสาธารณะ"][0][0] == "1044" and "0073" in [q[0] for q in N["rings"]["ทางสาธารณะ"]]
    assert N["shared"]["ม2"] == ["แปลงที่ 1", "แปลงที่ 2", "ทางสาธารณะ"]
    assert len(sp.landdoc_pegs()) == 7                                # the parcel itself keeps the deed's pegs
    assert sp.ld_multi.item(1, 1).text() == ", ".join(q[0] for q in N["rings"]["แปลงที่ 2"])
    out = sp.landdoc_report_many(str(tmp_path))                       # a report for every lot and the way
    assert [o[0] for o in out] == ["แปลงที่ 1", "แปลงที่ 2", "แปลงที่ 3", "แปลงที่ 4", "ทางสาธารณะ"]
    peg_g = [x for x in app.scene.groups if x.name.startswith("หมุดใหม่")]
    assert peg_g and any(f.attrs.get("mat") == "หมุดใหม่ (แบ่งแยก)" for f in peg_g[0].mesh.faces)
    sp.ld_fill([("0282", 0.0, 0.0), ("1044", -1.305, 2.911), ("0929", -1.573, 33.934), ("0856", 68.169, 34.703),
                ("1301", 86.374, 33.699), ("0073", 78.978, -1.205), ("0728", 8.902, -1.740)])
    sp.subdivide(3, 0.0)                                              # again: replaced, no way
    g = [x for x in app.scene.groups if (x.ext or {}).get("wanic_subdivide")]
    assert len(g) == 4                                                # 3 lots + their new pegs
    assert SD.subdivide([(0, 0), (100, 0), (100, 100), (0, 100)], 12)["notes"][0] == SD.LAW_ALLOT


def test_roads_built_on_the_parcel_stay_inside_it():
    """Owner 1 Jan «การสร้างถนน ให้สร้างในที่ดิน ในแปลงเท่านั้น ห้ามออกนอกแปลงที่ดิน»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from shapely.geometry import Point, Polygon
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    pegs = [("0282", 0.0, 0.0), ("1044", -1.305, 2.911), ("0929", -1.573, 33.934), ("0856", 68.169, 34.703),
            ("1301", 86.374, 33.699), ("0073", 78.978, -1.205), ("0728", 8.902, -1.740)]
    sp.ld_fill(pegs)
    sp.ld_road_w.setValue(6.0)
    P = Polygon([(e, n) for _m, e, n in pegs]).buffer(0.01)
    made = sp.landdoc_road_sides([1, 2])                         # the west and the north sides
    assert len(made) == 2
    area = 0.0
    for g, _r in made:
        for f in g.mesh.faces:
            assert all(P.contains(Point(v.x(), v.y())) for v in f.vertices), f.attrs.get("mat")
            if f.attrs.get("mat") == "ผิวถนน":
                area += Polygon([(v.x(), v.y()) for v in f.vertices]).area
    assert area > 6.0 * 60                                       # the strips are really there, 6 m wide
    g, _r = sp.landdoc_road([(-20.0, -15.0), (100.0, -15.0)])    # a line the user draws: the road as drawn
    xs = [v.x() for f in g.mesh.faces for v in f.vertices]
    assert min(xs) < -19.0 and max(xs) > 99.0


def test_the_line_drawn_last_is_the_road_line_without_selecting_it():
    """Owner 1 Jan: a line drawn over the picture (even off the road's middle) is taken as the road's line."""
    from PySide6.QtGui import QVector3D as V
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel, _selected_chain
    app = _App(Scene())
    m = app.scene.mesh
    for a, b in (((0, -20, 0), (40, -22, 0)), ((40, -22, 0), (90, -30, 0))):     # two strokes of one line
        m.add_edge(V(*a), V(*b))
    pts = _selected_chain(app.scene)
    assert isinstance(pts, list) and len(pts) == 3
    sp = SurveyPanel(app)
    sp.ld_road_w.setValue(7.0)
    g, _r = sp.landdoc_road()
    assert "กว้าง 7.00 ม." in g.name and "ยาว" in g.name


def test_a_road_is_split_into_the_part_inside_and_the_part_outside_the_parcel():
    """Owner 1 Jan «แยกกัน ระหว่าง ถนนในแปลง กับ ถนนนอกแปลง»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0), ("D", 0.0, 30.0)])
    sp.ld_road_w.setValue(6.0)
    g, _r = sp.landdoc_road([(-30.0, 15.0), (80.0, 15.0)])       # through the parcel and out both sides
    parts = [x for x in app.scene.groups if (x.ext or {}).get("wanic_site_road")]
    where = {x.ext["wanic_site_road"]["where"]: x.ext["wanic_site_road"] for x in parts}
    assert set(where) == {"ถนนในแปลง", "ถนนนอกแปลง"}
    assert abs(where["ถนนในแปลง"]["length"] - 50.0) < 1e-6 and abs(where["ถนนนอกแปลง"]["length"] - 60.0) < 1e-6
    assert abs(where["ถนนในแปลง"]["area"] - 300.0) < 0.5
    assert g.name.startswith("ถนนในแปลง: ")


def test_the_coordinates_tab_shows_the_parcel_not_the_sample():
    """Owner 1 Jan screenshot: the UTM boxes had the parcel, the latitude/longitude the sample (Bangkok)."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_survey as S
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("0282", 424362.438, 900100.308), ("0929", 424360.919, 900134.207), ("1301", 424448.828, 900133.946),
                ("0073", 424441.526, 900099.037)])
    i = next(k for k in range(sp.tabs.count()) if sp.tabs.tabText(k).startswith("พิกัด"))
    assert sp.fill_from_parcel(i)
    la = S.parse_angle(sp.c_lat.text())
    lo = S.parse_angle(sp.c_lon.text())
    assert 8.13 < la < 8.15 and 98.31 < lo < 98.32                   # Mai Khao, Phuket — not 13°45′ / 100°30′
    assert "1,521" not in sp.c_out.toPlainText()
    u = S.to_utm(la, lo, "WGS84", 47)
    assert abs(u["E"] - sp.c_E.value()) < 0.02 and abs(u["N"] - sp.c_N.value()) < 0.02


def test_geodesy_survey1_fieldbook_and_map_tabs_fill_from_the_parcel():
    """Owner 1 Jan (tab by tab screenshots): no tab keeps its sample (Bangkok, the course book) once a parcel is in."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_survey as S
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("0282", 424362.438, 900100.308), ("0929", 424360.919, 900134.207), ("1301", 424448.828, 900133.946),
                ("0073", 424441.526, 900099.037)])

    def tab(prefix):
        return next(k for k in range(sp.tabs.count()) if sp.tabs.tabText(k).startswith(prefix))
    assert sp.fill_from_parcel(tab("ยีออเดซี"))
    assert 8.13 < S.parse_angle(sp.g_p1[0].text()) < 8.15 and "Vincenty" in sp.g_out.toPlainText()
    assert sp.fill_from_parcel(tab("งานสำรวจ 1"))
    assert sp.s1["brg"].text().split(", ")[0] == "357.43"
    assert sp.fill_from_parcel(tab("สมุดสนาม"))
    assert "ตั้งกล้องที่หมุด 0282" in sp.f_out.toPlainText()
    assert sp.fill_from_parcel(tab("แผนที่"))
    assert sp.m_land.text() != "4936II9400"


def test_the_level_tab_carries_the_pegs_heights():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424362.4, 900100.3, 15.20), ("B", 424360.9, 900134.2, 15.85), ("C", 424448.8, 900133.9, 16.10)])
    k = next(i for i in range(sp.tabs.count()) if sp.tabs.tabText(i) == "ระดับ")
    assert sp.fill_from_parcel(k)
    assert abs(sp.l_rl.value() - 15.20) < 1e-9 and "16.1000" in sp.l_out.toPlainText()


def test_level_book_level_line_gnss_fill_and_example_banner():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424362.4, 900100.3, 15.20), ("B", 424360.9, 900134.2, 15.85), ("C", 424448.8, 900133.9, 16.10)])

    def tab(prefix):
        return next(k for k in range(sp.tabs.count()) if sp.tabs.tabText(k).startswith(prefix))
    assert sp.fill_from_parcel(tab("สมุดระดับ")) and abs(sp.b_start.value() - 15.2) < 1e-9
    assert sp.fill_from_parcel(tab("สายระดับ")) and sp.v_tab.item(0, 0).text() == "B"
    assert sp.fill_from_parcel(tab("ความสูง GNSS")) and sp.n_tab.item(0, 1).text().startswith("8 ")
    k = tab("ข่ายงาน CPM")
    assert sp.fill_from_parcel(k) == ""
    assert getattr(sp.tabs.widget(k).widget(), "_example_banner", None) is not None


def test_the_points_tab_lists_the_parcels_pegs():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 424362.4, 900100.3, 15.20), ("B", 424360.9, 900134.2, 15.85), ("C", 424448.8, 900133.9, 16.10)])
    k = next(i for i in range(sp.tabs.count()) if sp.tabs.tabText(i).startswith("จุดสำรวจ"))
    assert sp.fill_from_parcel(k)
    assert sp.p_in.toPlainText().splitlines()[0] == "A,900100.300,424362.400,15.200" and sp.p_bm.text() == "A"


def test_the_setout_tab_places_the_parcels_pegs_from_the_first():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("0282", 424362.438, 900100.308), ("0929", 424360.919, 900134.207), ("1301", 424448.828, 900133.946),
                ("0073", 424441.526, 900099.037)])
    k = next(i for i in range(sp.tabs.count()) if sp.tabs.tabText(i).startswith("วางผัง"))
    assert sp.fill_from_parcel(k)
    assert sp.o_tab.item(1, 0).text() == "0073" and sp.o_res.rowCount() >= 2
    assert sp.o_res.item(0, 0).text() == "0929" and abs(float(sp.o_res.item(0, 2).text()) - 33.933) < 0.01


def test_map_roads_curved_at_every_bend_and_joined_without_overlap():
    """Owner 1 Jan «ไม่ให้ถนนล้ำกัน … จุดที่มีโค้ง ให้โค้งสวยงาม … คำนวณระยะเข้าโค้ง … ความเร็วรถได้ไม่เกินกี่ กม./ชม.»."""
    import math
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from core import wanic_road as RD
    from core import wanic_road_curves as RC
    from core import wanic_site_imagery as SIM
    from plugins.wanic_survey import SurveyPanel
    sm, cv = RC.fillet([(0, 0), (0, 50), (50, 80), (100, 80)])
    assert len(cv) == 2 and cv[0]["dir"] == "ขวา"
    c = cv[0]
    assert abs(c["T"] - c["R"] * math.tan(math.radians(c["delta"]) / 2)) < 1e-9
    assert abs(math.dist(c["pc"], c["pt"]) - c["LC"]) < 1e-6
    assert c["V0"] == RD.entry_speed(c["R"], 0.0) and c["V0"] >= 20
    turns = [abs((math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) - math.degrees(math.atan2(q[0] - b[0], q[1] - b[1]))
                  + 540) % 360 - 180) for a, b, q in zip(sm, sm[1:], sm[2:])]
    assert max(turns) < 12.0                                    # no sharp corner left on the line
    sp = SurveyPanel()
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0)])
    sp.ld_road_w.setValue(6.0)
    r1, r2 = [(-100.0, -20.0), (100.0, -20.0)], [(0.0, -100.0), (0.0, 60.0)]      # a cross-roads
    s1, s2 = Polygon(SIM.road_strip(r1, 6.0)), Polygon(SIM.road_strip(r2, 6.0))
    net = unary_union([s1, s2])
    g1, _ = sp.landdoc_road(r1, outside=True, edge_of=net)
    g2, _ = sp.landdoc_road(r2, outside=True, cut=s1, edge_of=net)
    surf = lambda g: unary_union([Polygon([(v.x(), v.y()) for v in f.vertices]) for p in sp._road_parts[id(g)]  # noqa: E731
                                  for f in p.mesh.faces if f.attrs.get("mat") == "ผิวถนน"])
    a1, a2 = surf(g1), surf(g2)
    assert a1.intersection(a2).area < 0.01                      # no overlap at the junction
    assert abs(a1.area + a2.area - net.area) < 0.5
    reds = [Polygon([(v.x(), v.y()) for v in f.vertices]) for p in sp._road_parts[id(g2)] for f in p.mesh.faces
            if f.attrs.get("mat") == "ขอบถนน"]
    from shapely.geometry import Point as _Pt
    assert reds and all(net.boundary.distance(_Pt(x, y)) <= 0.21 for r in reds
                        for x, y in r.exterior.coords)         # red only on the network's outline


def test_curve_start_and_end_marked_with_the_angle_radius_and_length():
    """Owner 1 Jan «ให้มีจุดเริ่มต้นโค้ง และจุดสิ้นสุดโค้ง … ทำสัญลักษณ์ไว้ด้วย … ให้รายงานว่าโค้งกี่องศา»."""
    import math
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_road_curves as RC
    from plugins.wanic_survey import SurveyPanel
    sm, cv = RC.fillet([(0, 0), (0, 50), (50, 80), (100, 80)])
    c = cv[0]
    assert abs((c["sta_pt"] - c["sta_pc"]) - c["L"]) < 0.5            # PC→PT along the road = the curve's length
    assert abs(c["sta_pc"] - (50 - c["T"])) < 0.5
    lines = RC.curve_lines("ถนน", cv)
    assert "มุมโค้ง Δ 59°02′" in lines[1] and "เริ่มโค้ง PC 0+" in lines[1] and "สิ้นสุดโค้ง PT 0+" in lines[1]

    class G:
        ext = {"wanic_site_road": {"curves": cv}}
    sp = SurveyPanel()
    m, labels = sp._curve_marks([(G(), [])])
    mats = [f.attrs["mat"] for f in m.faces]
    assert mats.count("จุดเริ่มโค้ง PC") == 2 and mats.count("จุดสิ้นสุดโค้ง PT") == 2
    assert [t for _p, t in labels][:2] == ["PC1", "PT1"] and labels[2][1].startswith("โค้ง 1: Δ 59°02′")


def test_road_centre_stations_every_chosen_interval():
    """Owner 1 Jan: «จุดกึ่งกลางถนนทุกเส้น ระยะเลือกได้ 5 10 15 20 25 30 เมตร … แต่ละ sta»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0)])
    sp.landdoc_road([(0.0, -20.0), (0.0, 50.0), (40.0, 80.0)], outside=True)        # 70 + 50 = 120 m
    assert [sp.ld_sta_step.itemData(i) for i in range(sp.ld_sta_step.count())] == [5, 10, 15, 20, 25, 30]
    out = sp.road_stations(True, 25)
    assert [round(s, 3) for _n, s, _x, _y in out] == [0, 25, 50, 75, 100, 120]
    assert abs(out[3][2] - 4.0) < 1e-6 and abs(out[3][3] - 53.0) < 1e-6    # 0+075: 5 m along the 2nd side (3-4-5)
    g = [x for x in app.scene.groups if (x.ext or {}).get("wanic_road_sta")]
    assert len(g) == 1 and "0+075.00" in [t.text for t in sp._sta_labels]
    sp.road_stations(True, 10)                                                    # again: replaced
    assert len([x for x in app.scene.groups if (x.ext or {}).get("wanic_road_sta")]) == 1
    sp.road_stations(False)
    assert not [x for x in app.scene.groups if (x.ext or {}).get("wanic_road_sta")]


def test_every_road_curve_is_in_the_parcel_report(tmp_path):
    """Owner 1 Jan «ทุกโค้ง ให้มีในรายงานด้วยครับ ตามมาตรฐานงานทาง ทช.»."""
    import subprocess
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_road_curves as RC
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    sm, cv = RC.fillet([(0, -20), (0, 50), (50, 80), (100, 80)])
    g, _r = sp.landdoc_road(sm, outside=True)
    g.ext["wanic_site_road"]["curves"] = cv
    sp._made_roads = [(g, _r)]
    assert len(sp.road_curves_all()) == 2
    p = tmp_path / "r.pdf"
    sp.landdoc_report(str(p))
    txt = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout
    assert "59°02" in txt and "2-104" in txt and "PC" in txt and "0+0" in txt
    assert "Deflection" in txt and "AASHTO" in txt and "5729.577951" in txt
    # owner 2 Jan «รายงาน ให้แยกปุ่ม 3 ปุ่ม»: the parcel alone, the roads alone, both
    pp, pr = tmp_path / "parcel.pdf", tmp_path / "road.pdf"
    n_par = sp.landdoc_report(str(pp), scope="parcel")
    n_road = sp.landdoc_report(str(pr), scope="road")
    t_par = subprocess.run(["pdftotext", str(pp), "-"], capture_output=True, text=True).stdout
    t_road = subprocess.run(["pdftotext", str(pr), "-"], capture_output=True, text=True).stdout
    assert "59°02" not in t_par and "Deflection" not in t_par and "C² × K²" in t_par
    assert "59°02" in t_road and "Deflection" in t_road and "C² × K²" not in t_road and "AASHTO" in t_road
    # owner 2 Jan «ให้อธิบายสูตร วิธีหาโค้งในรายงานด้วย»: the letters and the steps, worked with the first curve
    # (plain words only: on Windows the PDF's Greek and maths glyphs do not come back out as text)
    assert "Point of Curvature" in t_road and "Point of Tangency" in t_road and "Deflection" in t_road
    from core import wanic_road_curves as RC
    st = RC.explain_steps(cv[0], 25)
    assert [n for n, _w, _x in st] == [str(i) for i in range(1, 10)] and "ไม่เกิน" in st[-1][2]
    n_both = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True).stdout
    assert n_par + n_road < int([ln.split()[-1] for ln in n_both.splitlines() if ln.startswith("Pages")][0]) + 4
    assert len(sp.ld_report_btns) == 3
    sp2 = SurveyPanel()                                                     # no roads: a clear message
    import pytest
    with pytest.raises(ValueError, match="ยังไม่มีถนน"):
        sp2.landdoc_report(str(tmp_path / "x.pdf"), scope="road")


def test_a_secondary_track_is_brown_and_joins_the_main_road():
    """Owner 1 Jan: the small tracks on the picture built as a way of another colour, joined to the main road."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0)])
    sp.ld_road_w.setValue(6.0)
    sp.landdoc_road([(-100.0, -20.0), (100.0, -20.0)], outside=True)          # the main road
    g, _r = sp.landdoc_track([(10.0, -10.0), (10.0, 30.0), (40.0, 60.0)], width=4.0)   # starts 10 m off the road
    r = g.ext["wanic_site_road"]
    assert abs(r["pts"][0][1] - (-20.0)) < 1e-6                                # carried onto the road's centre line
    faces = [f for p in sp._road_parts[id(g)] for f in p.mesh.faces]
    assert {f.attrs["mat"] for f in faces} >= {"ผิวทางรอง (ทางดิน)"} and "ผิวถนน" not in {f.attrs["mat"] for f in faces}
    main = [x for x in app.scene.groups if str((x.ext or {}).get("wanic_site_road", {}).get("where", "")).startswith("ถนน")]
    ms = unary_union([Polygon([(v.x(), v.y()) for v in f.vertices]) for x in main for f in x.mesh.faces
                      if f.attrs.get("mat") == "ผิวถนน"])
    ts = unary_union([Polygon([(v.x(), v.y()) for v in f.vertices]) for f in faces if f.attrs["mat"].startswith("ผิวทาง")])
    assert ms.intersection(ts).area < 0.05 and ts.area > 4.0 * 40              # beside, not over, the main road
    assert "ทางรองต่อต้นทางเข้าถนนหลัก" in sp.ld_out.toPlainText()
    g2, _r2 = sp.landdoc_track([(80.0, 80.0), (46.0, 62.0)], width=4.0)      # ends 6 m from the first track
    assert "ปลายทางเข้าทางรอง" in sp.ld_out.toPlainText()


def test_curve_elements_and_setout_match_the_worked_examples():
    """The owner's reference (circular curve, arc definition, set-out every 12.5 m): both worked examples."""
    import math
    from core import wanic_road_curves as RC
    D = 6 + 6 / 60 + 52.90 / 3600
    c = {"R": 1000.0, "delta": D, "sta_pc": 2235.738 - 1000 * math.tan(math.radians(D) / 2)}
    e = RC.elements(c)
    assert RC.dms_s(e["Dc"]) == "5°43′46.48″"
    assert [round(e[k], 3) for k in ("T", "E", "M", "Lc", "LC")] == [53.411, 1.425, 1.423, 106.722, 106.671]
    assert RC.sta(e["sta_pc"], 3) == "2+182.327" and round(e["sta_pt"], 2) == 2289.05
    rows = RC.stakeout(c, 12.5)
    assert [RC.dms_s(r[3]) for r in rows[1:4]] == ["0°08′53.55″", "0°30′22.71″", "0°51′51.86″"]
    assert [round(r[4], 3) for r in rows[1:4]] == [5.173, 17.673, 30.172]
    assert rows[-1][0] == "PT" and RC.dms_s(rows[-1][3]) == "3°03′26.45″" and round(rows[-1][4], 3) == 106.671
    D = 16 + 24 / 60 + 25.38 / 3600                              # example 2: Dc = 15°
    R = 5729.577951 / 15
    c = {"R": R, "delta": D, "sta_pc": 430.994 - R * math.tan(math.radians(D) / 2)}
    e = RC.elements(c)
    assert [round(e[k], 3) for k in ("T", "Lc", "LC")] == [55.067, 109.380, 109.007]
    assert round(e["E"], 3) == 3.949 and round(e["M"], 3) == 3.909
    assert RC.sta(e["sta_pc"], 3) == "0+375.927" and RC.sta(e["sta_pt"], 3) == "0+485.307"
    assert RC.speed_work(130)["V"] == 50


def test_an_isolated_track_keeps_a_thin_edge_not_a_filled_one():
    """A track touching no road: its edge band is a ring — built as holeless pieces, so the way is not painted over."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from shapely.geometry import Polygon
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0)])
    g, _r = sp.landdoc_track([(100.0, 100.0), (100.0, 160.0)], width=4.0)
    faces = [f for p in sp._road_parts[id(g)] for f in p.mesh.faces]
    edge = sum(Polygon([(v.x(), v.y()) for v in f.vertices]).area for f in faces if f.attrs["mat"] == "ขอบทางรอง")
    assert 0.0 < edge < 0.25 * 4.0 * 60.0                   # a 0.2 m band round 60 × 4 m ≈ 0.4 × 128 = 51 m²


def test_curve_and_station_marks_are_annotations_not_materials():
    """Review 2 Jan: the PC/PT and STA marks are marks (IfcAnnotation, as the pegs), not take-off materials."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from tests.test_wanic_building import _App
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_road_curves as RC
    app = _App(Scene())
    sp = SurveyPanel(app)
    sp.ld_fill([("A", 0.0, 0.0), ("B", 50.0, 0.0), ("C", 50.0, 30.0)])
    sm, cv = RC.fillet([(0, -20), (0, 50), (50, 80), (100, 80)])
    g, _r = sp.landdoc_road(sm, outside=True)
    g.ext["wanic_site_road"]["curves"] = cv
    sp._curve_marks([(g, _r)])
    sp.road_stations(True, 25)
    marks = [x for x in app.scene.groups if (x.ext or {}).get("wanic_curve_marks") or (x.ext or {}).get("wanic_road_sta")]
    assert len(marks) == 2 and all((x.ifc or {}).get("class") == "IfcAnnotation" for x in marks)


def test_subdivision_listed_as_the_2566_regulation():
    """Owner 2 Jan (ระเบียบกรมที่ดิน 2566 sent): areas to 0.1 ตร.ว. (ข้อ 13.1), the parts add up to the whole (ข้อ 13.3),
    the listing «เนื้อที่รวม … แยก … คงเหลือ», the way as «แบ่งหักที่สาธารณประโยชน์» (ข้อ 19)."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_fill([("A", 0.0, 0.0), ("B", 41.3, 0.0), ("C", 41.3, 29.7), ("D", 0.0, 29.7)])
    r = sp.subdivide(3, 6.0, [0], 2)
    dv = r["official"]
    assert abs(dv["sum"] - dv["whole"]) < 1e-9 and dv["passes"]
    assert all(abs(wa * 10 - round(wa * 10)) < 1e-9 for _n, _a, wa, _ok in dv["rows"])
    txt = sp.ld_out.toPlainText()
    assert "เนื้อที่รวม" in txt and "แบ่งหักที่สาธารณประโยชน์" in txt and "คงเหลือ" in txt and "ข้อ 19" in txt


def test_report_has_pages_as_the_dol_forms_25_ng_and_25_jo(tmp_path):
    """Owner 2 Jan «ในรายงานสรุป ผมต้องการให้มีรายงานคล้ายกับ ร.ว. ๒๕ และอื่นๆ ด้วย»: the coordinates as ร.ว. ๒๕ ง and the
    area as ร.ว. ๒๕ จ, the area on the form equal to the report's."""
    import subprocess
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(0, 0), (40, 0), (40, 30), (0, 30)], ["A", "B", "C", "D"])
    p = tmp_path / "r.pdf"
    sp.landdoc_report(str(p))
    txt = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout
    assert "C² × K²" in txt and "WANICNSURVEY" in txt                   # (Thai words come out split by pdftotext)
    assert "ร.ว. ๒๕" not in txt and "(ร.ว." not in txt                  # owner 2 Jan: no state form code on a private sheet
    assert "1,200.000" in txt                                             # 40 × 30 on the form


def test_map_scale_ratio():
    """Owner 2 Jan «เพิ่มเติมมาตราส่วนด้วย»: the printed scale 1 : N to two significant figures."""
    from core import wanic_parcel_report as PR
    assert [PR.scale_ratio(x) for x in (0.487, 0.6, 12.345, 2.0)] == [490, 600, 12000, 2000]
    t = PR.scale_words(630)                                   # «เพิ่มคำอธิบาย มาตราส่วน 1:630 หมายถึงอะไร»
    assert "1 ซม. เท่ากับระยะจริง 630 ซม. (6.30 ม.)" in t and "5 ซม. คือระยะจริงประมาณ 31.5 ม." in t
