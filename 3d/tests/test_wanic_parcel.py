# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec: one set of pegs → directions, angles, azimuths, bearings, closure, adjustment, tie, report."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_parcel as P  # noqa: E402

RECT = [("ก", 0.0, 0.0), ("ข", 100.0, 0.0), ("ค", 100.0, 50.0), ("ง", 0.0, 50.0)]
PEGS = [("หมุด 1", 0.0, 0.0), ("หมุด 2", 2.448, 3.427), ("หมุด 3", 29.376, 6.854), ("หมุด 4", 54.835, 7.344),
        ("หมุด 5", 64.627, 11.261), ("หมุด 6", 70.992, 23.011), ("หมุด 7", 79.805, 37.210),
        ("หมุด 8", 82.742, 44.064), ("หมุด 9", 95.0, 60.0), ("หมุด 10", 98.0, 85.0), ("หมุด 11", 30.0, 98.0)]


def test_rectangle_both_ways():
    for pegs in (RECT, list(reversed(RECT))):
        r = P.analyse(pegs)
        assert abs(r["area"] - 5000.0) < 1e-9
        assert all(abs(a["interior"] - 90.0) < 1e-9 for a in r["angles"])
        assert abs(r["angle_mis_sec"]) < 1e-6 and r["closure"]["linear"] < 1e-9
        faces = {s["from"]: s["face"] for s in r["sides"]}
    r = P.analyse(RECT)
    assert [s["face"] for s in r["sides"]] == ["ใต้", "ตะวันออก", "เหนือ", "ตะวันตก"]
    assert r["sides"][0]["bearing"] == "N 90°00′00″ E" and r["sides"][1]["az_dms"] == "0°00′00″"
    assert P.dms(1620.0, wrap=False) == "1,620°00′00″"


def test_closure_and_both_adjustments_close_the_loop():
    for m in ("bowditch", "transit"):
        r = P.analyse(PEGS, m)
        c = r["closure"]
        assert abs(sum(c["cE"]) + c["fE"]) < 1e-9 and abs(sum(c["cN"]) + c["fN"]) < 1e-9
        assert c["linear"] < 0.02 and r["ratio_ok"] and r["angle_ok"]
        assert max(abs(a[0] - p[0]) + abs(a[1] - p[1]) for a, p in zip(c["adjusted"], r["pts"])) < 0.02
    assert abs(r["area"] - 5928.4648) < 1e-3 and r["area_rai"] == "3 ไร่ 2 งาน 82.1 ตารางวา"


def test_tie_one_and_two_pegs():
    r = P.analyse(RECT, known={"ก": (430000.0, 870000.0)})
    assert r["tie"]["pts"][2] == (430100.0, 870050.0)
    r = P.analyse(RECT, known={"ก": (430000.0, 870000.0), "ข": (430000.0, 869900.0)})   # turned 90° clockwise
    t = r["tie"]
    assert abs(t["rot"] - 90.0) < 1e-9 and abs(t["scale"] - 1.0) < 1e-12
    assert abs(t["pts"][2][0] - 430050.0) < 1e-6 and abs(t["pts"][2][1] - 869900.0) < 1e-6


def test_report_pdf(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_parcel_report as PR
    r = P.analyse(PEGS, known={"หมุด 1": (430000.0, 870000.0)}, deed_m2=5928.8)
    n = PR.write(tmp_path / "r.pdf", r, {"project": "ทดสอบ"}, ["ผังเมือง: ทดสอบ"])
    assert n >= 4 and (tmp_path / "r.pdf").stat().st_size > 5000
    assert any("กฎเข็มทิศ" in t for t in P.lines(r))


def test_csv_import_makes_the_map(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    f = tmp_path / "pegs.csv"
    f.write_text("ชื่อ,E,N\n" + "\n".join(f"{n},{e + 432400:.3f},{y + 871500:.3f}" for n, e, y in PEGS),
                 encoding="utf-8")
    p = SurveyPanel(None)
    res = p.landdoc_csv(str(f), str(tmp_path / "map.pdf"))
    assert len(p.landdoc_pegs()) == 11 and abs(res["area"] - 5928.4648) < 1e-3
    assert (tmp_path / "map.pdf").stat().st_size > 5000 and (tmp_path / "map.png").stat().st_size > 5000
    assert P.parse_csv("P1,871500.2,432400.1\nP2,871503,432402\nP3,871510,432420")[0][1] == 432400.1   # N, E order


def test_map_has_the_province_zoning_pages(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_parcel_map as PM
    r = P.analyse(PEGS, known={"หมุด 1": (424000.0, 868000.0)})
    files = PM.write_png(tmp_path / "m.png", r, {"province": "ภูเก็ต"}, 60)
    assert len(files) == 3 and all(Path(f).stat().st_size > 5000 for f in files)
    f = PM.zone_findings("ภูเก็ต", r)
    assert f["where"].get("env_no") and any("บริเวณที่" in t for t in f["env"])
    assert any("ที่ดินสี" in t for t in f["plan"])
    assert len(PM.pages(P.analyse(PEGS), {"province": "ภูเก็ต"})) == 1        # local coordinates: the parcel only


def test_distances_to_the_sea_and_places():
    from core import wanic_parcel_map as PM, wanic_zoning as Z
    r = P.analyse(PEGS, known={"หมุด 1": (423000.0, 873250.0)})
    rows = PM.distances("ภูเก็ต", r)
    sea = [x for x in rows if x["kind"] == "sea"][0]
    assert 500 < sea["d"] < 700 and Z.locate("ภูเก็ต", *sea["to"]).get("env_no") == "8"
    assert any(x["kind"] == "place" and "โรงเรียน" in x["name"] for x in rows)
    assert [x["d"] for x in rows] == sorted(x["d"] for x in rows)


def test_google_earth_maps_and_the_conversion_page(tmp_path):
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    from core import wanic_parcel_report as PR
    r = P.analyse(PEGS, known={"หมุด 1": (432538.0, 871667.0)})
    g = P.geo(r)
    assert len(g) == 11 and abs(g[0][3] - 7.8853) < 1e-3 and abs(g[0][4] - 98.3880) < 1e-3   # Thalang Road
    assert "<Polygon>" in P.kml(g) and P.kml(g).count("<Point>") == 11
    assert P.maps_url(g).startswith("https://www.google.com/maps/search/?api=1&query=7.88")
    assert P.earth_url(g).startswith("https://earth.google.com/web/@7.88")
    p = SurveyPanel(None)
    for i, (n, e, y) in enumerate(PEGS):
        for c, t in enumerate((n, str(e), str(y))):
            p.ld_tab.setItem(i, c, QTableWidgetItem(t))
    p.pa_k1.setText("หมุด 1, 432538, 871667")
    path, url = p.parcel_earth(str(tmp_path / "a.kml"), open_=False)
    assert (tmp_path / "a.kml").read_text(encoding="utf-8").count("<Placemark>") == 12
    assert p.parcel_maps(open_=False).startswith("https://www.google.com/maps")
    n = PR.write(tmp_path / "r.pdf", r, {"geo": g, "zone": 47, "datum": "WGS84"}, [])
    assert n >= 4


def test_landdoc_tab_google_buttons(tmp_path):
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel(None)
    for i, (n, e, y) in enumerate(PEGS):
        for c, t in enumerate((n, f"{e + 432400:.3f}", f"{y + 871500:.3f}")):   # UTM already: no question
            p.ld_tab.setItem(i, c, QTableWidgetItem(t))
    path, url = p.landdoc_earth(str(tmp_path / "e.kml"), open_=False)
    k = (tmp_path / "e.kml").read_text(encoding="utf-8")
    assert "<Polygon>" in k and "clampToGround" in k and k.count("<Point>") == 11
    assert p.landdoc_maps(open_=False).startswith("https://www.google.com/maps")


def test_utm_steps_match_the_conversion():
    from core import wanic_survey as S
    st = P.utm_steps(432538.0, 871667.0, 47, "WGS84")
    lat, lon = S.from_utm(432538.0, 871667.0, 47, "WGS84")[:2]
    res = [c for a, b, c in st if a == "ผล (WGS 84)"][0]
    assert res == f"{lat:.7f}, {lon:.7f}"
    assert any("Google Earth" == a for a, _b, _c in st) and any("Google Maps" == a for a, _b, _c in st)
    assert any(a.startswith("9.") for a, _b, _c in P.utm_steps(432538.0, 871667.0, 47, "Indian 1975"))
    rows = P.geo(P.analyse(PEGS, known={"หมุด 1": (432538.0, 871667.0)}))
    t = P.utm_steps_text(rows)
    assert "ตรวจกลับ" in t[-2] and "+0.0000" in t[-2]


def test_order_achieved():
    r = P.analyse(PEGS)
    assert r["achieved"] == "ชั้นที่ 2 ประเภท 2"          # 1″ and 1:44,672 here: 2nd order class II
    g = {x["order"]: x for x in r["grades"]}
    assert not g["ชั้นที่ 2 ประเภท 1"]["ok_ratio"] and g["ชั้นที่ 2 ประเภท 2"]["ok"]
    assert any("สรุป: อยู่ในเกณฑ์งาน" in t for t in P.lines(r))


def test_main_class_and_sources():
    r = P.analyse(PEGS)
    assert P.main_class(r["achieved"]) == "ชั้นที่ 2"
    t = P.lines(r)
    assert any(x.startswith("สรุป: อยู่ในเกณฑ์งานชั้นที่ 2 (ประเภท 2)") for x in t)
    assert any("FGCC" in x and "1984" in x for x in t)


def test_l7018_sheets_match_the_index():
    """Sheet numbers read off the L7018 index the owner sent (30 Dec): Bangkok/Pathum Thani, Phuket, Chiang Rai."""
    from core import wanic_parcel as P
    assert P.map_sheet(14.02, 100.6)["name50"] == "5137 III"
    assert P.map_sheet(13.9, 100.6)["name50"] == "5136 IV"
    assert P.map_sheet(13.9, 100.6)["name250"] == "ND47-12"
    assert P.map_sheet(14.02, 100.6)["name250"] == "ND47-08"
    ph = P.map_sheet(7.89, 98.39)
    assert ph["sheet"] == "4624" and ph["name250"] == "NB47-02"
    cr = P.map_sheet(19.91, 99.83)
    assert cr["sheet"] == "4948" and cr["name250"] == "NE47-03"
    assert P.map_sheet(16.1, 103.1)["name250"].startswith("NE48-")
    rows = [("1", 0, 0, 13.9, 100.6), ("2", 0, 0, 13.9, 100.76)]
    sh = P.map_sheets(rows)
    assert [a.split(" ")[0] + " " + a.split(" ")[1] for a, _b, _v in sh] == ["5136 IV", "5136 I"]
    assert sh[0][0] == "5136 IV อำเภอบางเขน (หรือ อ.บางเขน)" or sh[0][0] == "5136 IV อำเภอบางเขน"
    txt = "\n".join(P.sheets_text(rows))
    assert "L7018" in txt and "⌊(λ − 75°) × 2⌋" in txt


def test_location_map_sheet_label():
    from core import wanic_drawings as D
    assert D.map_sheet_label("7.89, 98.39") == "ระวางแผนที่ L7018 4624 I จังหวัดภูเก็ต · ระวาง 1:250,000 NB47-02 จ. ภูเก็ต (ดัชนีระวาง กรมแผนที่ทหาร)"
    assert D.map_sheet_label("") == "" and D.map_sheet_label("40.0, 10.0") == ""


def test_l7018_sheet_names():
    """The official index (owner 30 Dec: L7018IndexEPSG3395, updated 16 Jun 2566 — 830 frames, Thai and English
    names; its south-west quarters are labelled «II», put right by position) over the 8 Aug 2560 index."""
    from core import wanic_parcel as P
    i = P.sheet_info("4624 I")
    assert i["names"][0] == "จังหวัดภูเก็ต" and i["amphoe"] == ["กะทู้", "เมืองภูเก็ต"]
    assert P.sheet_title("4948 III").startswith("4948 III อำเภอแม่สรวย")      # labelled «4948 II» in the file
    assert P.sheet_title("4948 II").startswith("4948 II อำเภอป่าแดด") or "ป่าแดด" in P.sheet_title("4948 II")
    assert P._sheet_table()["4933 I"]["e"] == "Amphoe Pran Buri"
    t = P._sheet_table()
    assert sum(1 for v in t.values() if v.get("f")) == 830 and sum(1 for v in t.values() if v.get("n")) >= 830
    assert P.sheet250_title("NB47-02") == "NB47-02 จ. ภูเก็ต"


def test_moved_coastal_sheet():
    """4830 I สถานีมาบอำมฤต is printed a quarter east of its 15′ place: the frame, not the grid, answers."""
    from core import wanic_parcel as P
    m = P.map_sheet(10.9, 99.55)
    assert m["name50"] == "4830 I" and m["moved_from_grid"] == "4930 IV" and m["framed"]
    assert any(a == "กรอบระวางเลื่อน" for a, _b, _c in P.sheet_steps(10.9, 99.55))
    assert P.grid_sheet(10.9, 99.55)["name50"] == "4930 IV"
    assert P.map_sheet(7.89, 98.39)["name50"] == "4624 I" and not P.map_sheet(7.89, 98.39).get("moved_from_grid")
    # 5 m south of a sheet edge: the grid answers (the file's ordinary frames sit ~106 m off it — a digitising offset)
    assert P.map_sheet(13.99995, 100.6)["name50"] == "5136 IV" and not P.map_sheet(13.99995, 100.6)["framed"]
    assert len(P._special_frames()) == 50


def test_headerless_deep_south_reads_by_the_sheets():
    """«ไฟล์ไม่มีหัวคอลัมน์จากภาคใต้ตอนล่าง อาจสลับ E/N» (owner 31 Dec): eastings larger than the northings — the way
    round that lies on a sheet of Thailand's L7018 index is taken (Narathiwat), not «the larger is N»."""
    from core import wanic_parcel as P
    rows = [(None, [820000.0 + d, 710000.0 + d, 5.0]) for d in (0.0, 30.0, 60.0, 15.0)]
    cols = P._guess_cols(rows)
    assert cols["e"] == 0 and cols["n"] == 1
    assert P._on_thai_sheet(820000, 710000) and not P._on_thai_sheet(710000, 820000)
