# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""WANIC ออกแบบถนน: a section survey in, profile / sections / earthworks /
3D model / DXF / CSV out -- and the engine the same as the CAD's."""
from __future__ import annotations

import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import wanic_road as R
from core.road import alignment as A

E0, N0 = 700000.0, 1600000.0


def _survey_text(length=600):
    """Sections every 25 m, a shot every 2 m to 20 m each side, the
    centre shot coded CL, written P,N,E,Z,D the way a Thai file is."""
    axis = [(E0 + k, N0 + 60.0 * math.sin(k / 300.0)) for k in range(0, length + 1, 50)]
    rows, num = [], 1
    for st in A.stations(axis, 25.0):
        for o in range(-20, 21, 2):
            x, y = st.offset_point(o)
            z = 95.0 + 3.0 * math.sin(st.s / 200.0) + 0.03 * o
            rows.append(f"{num},{y:.3f},{x:.3f},{z:.3f},{'CL' if o == 0 else 'N'}")
            num += 1
    return "\n".join(rows), axis


def test_the_engine_is_the_cads_byte_for_byte():
    cad = Path(__file__).resolve().parents[2] / "cad" / "plugins" / "topografia"
    if not cad.is_dir():
        pytest.skip("the CAD sources are not beside this checkout")
    here = Path(R.__file__).parent / "road"
    for name in ("alignment.py", "tin.py", "profile.py"):
        assert (here / name).read_text(encoding="utf-8") == (cad / name).read_text(encoding="utf-8"), name


def test_points_axis_and_analysis():
    text, axis = _survey_text()
    shots = R.parse_points(text)
    assert len(shots) > 500 and shots[0].e < shots[0].n             # N before E, told by size
    assert R.parse_points("P,E,N,Z,D\n" + "1,700000,1600000,95,CL\n2,700010,1600000,96,CL\n")[1].e == 700010
    cl = R.centerline_from_codes(shots)
    assert cl[0] == pytest.approx((E0, N0), abs=1e-3)
    assert A.polyline_length(cl) == pytest.approx(A.polyline_length(axis), rel=0.01)
    tin = R.build_tin(shots)
    pvis = R.auto_pvis(tin, cl)
    assert pvis[0][0] == 0.0 and pvis[-1][0] == pytest.approx(A.polyline_length(cl))
    an = R.analyse(shots, cl, pvis, R.Settings(), tin)
    assert len(an.sections) == int(A.polyline_length(cl) // 25) + 1 or len(an.sections) >= 24
    assert an.sections[-1].design is not None                       # to the very end
    sec = an.sections[4]
    assert sec.s == pytest.approx(100.0) and sec.design and sec.z_ground is not None
    # crowned: the axis 2.5 % above the edges of a 6 m platform
    zc = R.P._z_on(sec.design, 0.0)
    assert zc - R.P._z_on(sec.design, 3.0) == pytest.approx(0.075)
    assert an.fill_total > 0 and an.rows[-1].cut_total == pytest.approx(an.cut_total)
    assert an.curves and all(c.length == pytest.approx(60.0) for c in an.curves)
    # 3D: local coordinates, and the road lofted every 5 m
    ground = R.terrain_mesh(an)
    road = R.corridor_mesh(an)
    assert len(ground) == len(an.tin.triangles) and len(road) > 200
    assert all(abs(c) < 5000 for t in road for p in t for c in p)
    assert "ดินตัดสะสม" in R.earthworks_csv(an).splitlines()[0]
    doc = R.dxf_document(an)
    texts = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    assert "STA. 0+100.000" in texts and any(t.startswith("PVI STA.") for t in texts)
    assert any(t.startswith("ดินถม") for t in texts) and "0+025" in texts


def test_pavement_curves_and_the_500_m_sample():
    sample = Path(__file__).resolve().parents[2] / "samples" / "ทดสอบถนน-500ม.csv"
    if not sample.exists():
        pytest.skip("the sample survey is not beside this checkout")
    shots = R.parse_points(sample.read_text(encoding="utf-8-sig"))
    cl = R.centerline_from_codes(shots)
    pvis = [(0, 92.6, 0), (200, 94.6, 120), (400, 91.8, 100), (499.869, 93.0, 0)]
    plain = R.analyse(shots, cl, pvis, R.Settings(layers=[]))
    concrete = R.analyse(shots, cl, pvis, R.Settings(pavement="drr-rc"))
    asphalt = R.analyse(shots, cl, pvis, R.Settings(pavement="doh-ac"))
    # the curve the file was made with: R = 200 m, 1 rad to the right
    (c,) = concrete.hcurves
    assert c.side == "RT" and c.radius == pytest.approx(200.0, abs=0.05)
    assert c.length == pytest.approx(200.0, abs=0.05) and c.s_pc == pytest.approx(150.0, abs=0.01)
    # 0.60 m of concrete pavement (with its 5 cm of sand) under an 8 m
    # finished width: less fill, more cut
    assert concrete.settings.structure == pytest.approx(0.60)
    assert [n for n, _t, _c in concrete.settings.pavement_layers()][1] == "ชั้นทรายรองพื้น"
    assert concrete.fill_total < plain.fill_total and concrete.cut_total > plain.cut_total
    assert asphalt.settings.structure == pytest.approx(0.80)
    sec = concrete.sections[8]
    assert R.P._z_on(sec.formation, 0.0) == pytest.approx(R.P._z_on(sec.design, 0.0) - 0.60)
    q = concrete.layer_quantities()
    assert q[0][0].startswith("ผิวทางคอนกรีต") and q[0][3] == pytest.approx(0.20 * 8.0 * concrete.length, rel=1e-6)
    polys = R.layer_polygons(sec.design, concrete.settings.template(), concrete.settings.pavement_layers())
    assert len(polys) == 4
    doc = R.dxf_document(concrete)
    texts = [e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"]
    assert "PI-1  STA. 0+259.259" in texts or any(t.startswith("PI-1  STA.") for t in texts)
    assert any(t.startswith("R = 200.0") for t in texts) and any(t.startswith("PC STA. 0+149.99") or
                                                                t.startswith("PC STA. 0+150.00") for t in texts)
    assert all(e.dxf.style == "WANIC-TH" for e in doc.modelspace() if e.dxftype() == "TEXT")
    assert "tahoma" in doc.styles.get("WANIC-TH").dxf.font.lower()
    assert any(l.dxf.name.startswith("WANIC-ชั้นทาง-") for l in doc.layers)


def test_utm_to_google_earth_and_the_place_name(monkeypatch):
    # zone 47 WGS84: the same as the 3D's own georeferencing
    from georef.datum import utm_forward, utm_inverse
    lat, lon = R.utm_to_wgs84(701250.0, 1612480.0, 47)
    assert (lat, lon) == pytest.approx(utm_inverse(701250.0, 1612480.0, 47, True), abs=1e-9)
    assert R.in_thailand(lat, lon)
    e, n = utm_forward(13.7563, 100.5018, 47)                       # Bangkok
    assert R.utm_to_wgs84(e, n, 47) == pytest.approx((13.7563, 100.5018), abs=1e-8)
    # the same grid numbers on Indian 1975 sit a few hundred metres away
    lat2, lon2 = R.utm_to_wgs84(e, n, 47, "Indian1975")
    shift = math.hypot((lat2 - 13.7563) * 110574, (lon2 - 100.5018) * 108100)
    assert 250 < shift < 600
    # zone 48 for the east of the country
    assert 102.0 < R.utm_to_wgs84(300000.0, 1800000.0, 48)[1] < 104.0
    # the KML: axis, road, stations, curves, points -- in lon,lat order
    text, _axis = _survey_text(300)
    shots = R.parse_points(text)
    cl = R.centerline_from_codes(shots)
    an = R.analyse(shots, cl, R.auto_pvis(R.build_tin(shots), cl), R.Settings())
    kml = R.kml_document(cl, an.settings, 47, "WGS84", an, shots, "ต.ทดสอบ อ.ทดสอบ จ.ทดสอบ")
    import xml.etree.ElementTree as ET
    root = ET.fromstring(kml.encode("utf-8"))
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    names = [e.text for e in root.iter("{http://www.opengis.net/kml/2.2}name")]
    assert "แนวศูนย์กลางทาง" in names and "ผิวทาง" in names and "0+100" in names
    first = root.find(".//k:LineString/k:coordinates", ns).text.split()[0].split(",")
    lat0, lon0 = R.utm_to_wgs84(cl[0][0], cl[0][1], 47)
    assert (float(first[1]), float(first[0])) == pytest.approx((lat0, lon0), abs=1e-7)
    assert "ต.ทดสอบ" in kml and "ระดับออกแบบ" in kml
    assert R.earth_web_url(14.5, 100.8).startswith("https://earth.google.com/web/@14.5000000,100.8000000")
    # จังหวัด อำเภอ ตำบล out of OpenStreetMap's answer
    place = R.parse_place({"display_name": "x", "address": {
        "suburb": "ตำบลหน้าพระลาน", "county": "อำเภอเฉลิมพระเกียรติ", "state": "จังหวัดสระบุรี"}})
    assert R.place_text(place) == "ต.หน้าพระลาน อ.เฉลิมพระเกียรติ จ.สระบุรี"


def test_without_a_grade_the_ground_is_still_shown():
    text, _axis = _survey_text(200)
    shots = R.parse_points(text)
    an = R.analyse(shots, R.centerline_from_codes(shots), [], R.Settings())
    assert an.sections and an.sections[0].design is None and not an.rows
    assert an.warnings and R.corridor_mesh(an) == []
    with pytest.raises(ValueError):
        R.analyse(shots, [], [], R.Settings())


def test_every_button_of_the_road_panel(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    from core import wanic_ui
    from core.scene import Scene
    from plugins.wanic_road import RoadPanel
    from tests.test_wanic_buttons import _App, _click_all

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")           # no browser, no Google Earth, no network
    text, _axis = _survey_text(300)
    pts = tmp_path / "survey.csv"
    pts.write_text(text, encoding="utf-8")
    saved, msgs = [], []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(pts), "")))

    def save(parent=None, caption="", name="", flt="", *a, **k):
        saved.append(str(tmp_path / os.path.basename(name)))
        return saved[-1], ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: msgs.append(a)))

    def critical(*a, **k):
        raise AssertionError(a[2] if len(a) > 2 else a)
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(critical))
    wanic_ui.LAST_ERROR.clear()
    scene = Scene()
    app = _App(scene, "wanic_road")
    panel = RoadPanel(app)
    panel.import_points()
    assert len(panel.shots) > 200 and len(panel.axis) >= 2 and len(panel.pvis()) >= 2
    an = panel.analyse()
    assert an is not None and panel.results is not None
    panel.results.profile.resize(1000, 500)
    panel.results.profile.grab()                                   # paints without error
    panel.results.sections.grab()
    assert panel.results.table.rowCount() == len(an.rows) + 1                # + the totals row
    assert panel.results.table.item(len(an.rows), 0).text() == "รวม"
    assert "สรุปปริมาณดิน" in panel.results.earth_sum.text()
    for tab in range(panel.results.tabs.count()):                  # every tab paints
        panel.results.tabs.setCurrentIndex(tab)
        panel.results.grab()
    assert panel.results.curves.rowCount() == len(an.hcurves)
    assert panel.results.pavement.rowCount() == len(an.settings.pavement_layers())
    panel.pavement.setCurrentIndex(panel.pavement.findData("drr-rc"))
    # จ: the layers wait for the design; no «6. สรุปการออกแบบ» → no model
    assert panel.layer_rows() == [] and "ยังไม่ได้ออกแบบ" in panel.structure.text()
    groups = len(scene.groups)
    from PySide6.QtWidgets import QMessageBox as _MB
    warned = []
    monkeypatch.setattr(_MB, "warning", staticmethod(lambda *a, **k: warned.append(a[2])))
    panel.build_model()
    assert len(scene.groups) == groups and "สรุปการออกแบบ" in warned[-1]
    from plugins.wanic_road import PavementDesignDialog as _PD
    dlg = _PD(panel)
    assert dlg.method() == "rn29" and not dlg.tabs.isTabVisible(0)          # คสล.: Road Note 29 only (owner, 2 Dec)
    for k, v in (("adt", 300), ("width", 6.0), ("heavy_pct", 5), ("cbr", 4)):
        dlg.f[("rn", k)].setValue(v)
    assert "6. สรุปการออกแบบ" in dlg.view.toPlainText()
    dlg.apply_layers()
    assert panel.layer_rows()[0][0].startswith("ผิวทางคอนกรีต")
    assert panel.layer_rows()[1][0] == "ชั้นทรายรองพื้น"
    assert panel.layers.item(2, 2).text().startswith("Subbase")          # the English name beside
    assert not panel.layers.cellWidget(0, 1).isEnabled()                 # the design's, not typed here
    panel.build_model()
    assert len(scene.groups) == groups + 2
    # ชุดที่ 2 (owner, 7 Dec): the finished road — the layers of the design, the lines, the signs, start and end
    fr = panel.build_finished()
    fin = [g for g in scene.groups if (g.ext or {}).get("wanic_road", {}).get("finished")]
    names = " ".join(g.name for g in fin)
    assert "ชั้นทรายรองพื้น" in names and "เส้นขอบทาง" in names and "ป้าย" in names and "จุดสิ้นสุด" in names
    panel.build_finished()                                             # again: replaced, not doubled
    assert len([g for g in scene.groups if (g.ext or {}).get("wanic_road", {}).get("finished")]) == len(fin)
    assert any(q[0] == "งานเครื่องหมายจราจร" for q in fr.quantities())
    assert "รายงานถนนที่สร้างเสร็จ" in panel.export_finished_report()
    assert "ถนนที่สร้างเสร็จ 3 มิติ" in panel.kml_text() and "จุดเริ่มต้น" in panel.kml_text()
    from PySide6.QtWidgets import QDialog

    from plugins.wanic_road import PavementDesignDialog, RoadSheetsDialog
    monkeypatch.setattr(RoadSheetsDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(PavementDesignDialog, "exec", lambda self: QDialog.Accepted)
    done = _click_all(panel, skip=("ใช้เส้นที่เลือก",))
    assert any("วิเคราะห์" in t for t in done)
    pdf = [p for p in saved if p.endswith(".pdf") and os.path.exists(p[:-4] + "_แผ่นแบบ.dxf")]
    assert pdf and open(pdf[-1], "rb").read(5) == b"%PDF-"          # the A3 sheet set (+ its DXF)
    assert any(p.endswith(".dxf") and os.path.exists(p) for p in saved)
    assert any(p.endswith(".csv") and os.path.exists(p) for p in saved)
    # ค5: the embankment's slope checked from the road's own highest fill, crest and fill slope
    assert panel.slope_design and panel.slope_design["fs"]["bishop"] > 0
    assert panel.slope_design["n"] == pytest.approx(panel.settings().fill_hv)
    _click_all(panel.results)
    assert not wanic_ui.LAST_ERROR
    assert any(p.endswith(".kml") and os.path.exists(p) for p in saved)
    assert "ละติจูด" in panel.place.text()
    # the place: asked in the background, written in the panel and the document
    monkeypatch.delenv("WANIC_OFFLINE")
    monkeypatch.setattr(R, "reverse_geocode", lambda lat, lon: {
        "province": "สระบุรี", "district": "เฉลิมพระเกียรติ", "subdistrict": "หน้าพระลาน"})
    panel.find_place()
    import time
    for _ in range(50):
        QApplication.processEvents()
        if panel._place:
            break
        time.sleep(0.05)
    assert panel._place == "ต.หน้าพระลาน อ.เฉลิมพระเกียรติ จ.สระบุรี" and "จ.สระบุรี" in panel.place.text()
    assert panel.open_earth_web().startswith("https://earth.google.com/web/@")
    # the document keeps the job: a fresh panel reads it back
    again = RoadPanel(app)
    again.load()
    assert again.pavement.currentData() == "drr-rc" and again.layer_rows() == panel.layer_rows()
    assert again.pave_summary and again.pave_summary["kind"] == "concrete"
    assert again.slope_design == panel.slope_design
    assert len(again.shots) == len(panel.shots) and [c for p in again.pvis() for c in p] == pytest.approx(
        [c for p in panel.pvis() for c in p])


def test_pavement_design_dialog_fills_the_layers_and_prints(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    from core.scene import Scene
    from plugins.wanic_road import PavementDesignDialog, RoadPanel
    from tests.test_wanic_buttons import _App

    QApplication.instance() or QApplication([])
    saved = []

    def save(parent=None, caption="", name="", flt="", *a, **k):
        saved.append(str(tmp_path / os.path.basename(name)))
        return saved[-1], ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    app = _App(Scene(), "wanic_road")
    panel = RoadPanel(app)
    panel.pavement.setCurrentIndex(panel.pavement.findData("drr-ac"))
    dlg = PavementDesignDialog(panel)
    assert dlg.method() == "ai" and not dlg.tabs.isTabVisible(1)          # ลาดยาง: AI 1970 only
    # AI 1970: the manual's example traffic, the automatic layers
    for k, v in (("idt", 11014), ("heavy_pct", 13.94), ("lanes", 4), ("gross_t", 25.5),
                 ("growth_pct", 6.5), ("years", 15), ("cbr", 5)):
        dlg.f[("ai", k)].setValue(v)
    assert "Design Traffic Number" in dlg.view.toPlainText() or "DTN" in dlg.view.toPlainText()
    assert "AASHTO 1993" in dlg.view.toPlainText()                       # ค5: the check beside it
    dlg.apply_layers()
    assert panel.pavement.currentData() == "drr-ac"
    assert panel.layer_rows()[0][0] == "ผิวทางแอสฟัลต์คอนกรีต (AC)"
    assert panel.layer_rows()[0][1] == pytest.approx(0.10)
    dlg.save_pdf()
    assert open(saved[-1], "rb").read(5) == b"%PDF-"
    assert panel.pave_summary["method"] == "ai" and panel.pave_summary["layers"][0][1] == pytest.approx(0.10)
    # Road Note 29: a village road, the DRR standard sheet
    panel.pavement.setCurrentIndex(panel.pavement.findData("drr-rc"))
    assert panel.pave_summary is None and panel.layer_rows() == []        # another type: designed again
    dlg = PavementDesignDialog(panel)
    for k, v in (("adt", 300), ("width", 5.0), ("heavy_pct", 5), ("cbr", 4)):
        dlg.f[("rn", k)].setValue(v)
    dlg.apply_layers()
    assert panel.pavement.currentData() == "drr-rc"
    assert panel.layer_rows()[0][1] >= 0.15
    dlg.apply_standard()
    assert panel.layer_rows()[0][1] == pytest.approx(0.18)               # ทถ-2-201(1) ADT 251–500
    dlg.save_pdf()
    assert saved[-1].endswith("RoadNote29.pdf") and os.path.getsize(saved[-1]) > 1000
    from plugins.wanic_road import rn29_pictures
    pics = rn29_pictures(dlg.result())
    assert set(pics) == {"rn29chart", "rn29trucks"} and not pics["rn29chart"].isNull()
    # the inputs go with the document
    panel.save()
    again = RoadPanel(app)
    again.load()
    assert again.pave_design["method"] == "rn29" and again.pave_design["rn"]["adt"] == 300


def test_a_chain_of_edges_drawn_in_the_model_is_the_axis(monkeypatch):
    from PySide6.QtGui import QVector3D
    from PySide6.QtWidgets import QApplication

    from core.scene import Scene
    from plugins.wanic_road import RoadPanel, _selected_path
    from tests.test_wanic_buttons import _App

    QApplication.instance() or QApplication([])
    scene = Scene()
    assert isinstance(_selected_path(scene), str)
    mesh = scene.mesh if hasattr(scene, "mesh") else None
    if mesh is None:
        pytest.skip("this scene keeps its loose geometry elsewhere")
    a, b, c = (QVector3D(x, y, 0.0) for x, y in ((0, 0), (50, 0), (90, 30)))
    scene.selection = {mesh.add_edge(a, b), mesh.add_edge(b, c)}
    panel = RoadPanel(_App(scene, "wanic_road"))
    panel.origin = (700000.0, 1600000.0, 0.0)
    panel.axis_from_selection()
    ends = {tuple(round(c, 6) for c in panel.axis[0]), tuple(round(c, 6) for c in panel.axis[-1])}
    assert ends == {(700000.0, 1600000.0), (700090.0, 1600030.0)} and len(panel.axis) == 3


def test_cl_code_may_lead_a_longer_description():
    """Field books write ``CL STA 0+020`` / ``CL PC STA 0+220``: the first
    word is the code."""
    from core import wanic_road as R
    for d in ("CL", "cl", "CL12", "CL-3", "CL STA 0+020", "CL PC STA 0+220",
              "ศก STA 0+000", "C/L 5"):
        assert R.is_cl(d), d
    for d in ("CLOSE", "EP-L STA 0+000", "TOE-R", "", "STA CL"):
        assert not R.is_cl(d), d
    text = ("Point,N,E,Z_MSL,Description\n"
            "BM-1,873810.247,424867.877,18.050,หมุดหลักฐาน BM-1\n"
            "1,873805.658,424874.431,17.860,TOE-L STA 0+000\n"
            "5,873801.643,424880.165,18.400,CL STA 0+000\n"
            "14,873818.026,424891.637,19.300,CL STA 0+020\n"
            "23,873834.409,424903.109,20.200,CL STA 0+040\n")
    shots = R.parse_points(text)
    axis = R.centerline_from_codes(shots)
    assert len(axis) == 3


def test_rows_written_n_e_in_an_e_n_file_are_turned_round():
    """A GNSS/RTK export joining two jobs: part E,N and part N,E. The N,E
    rows used to land 700 km away (Google Earth showed the wrong place)."""
    rows = ["9,745911.488,1454500.84,95.615,N",
            "15,745895.682,1454520.734,94.873,CL",
            "18,745884.444,1454543.05,94.085,CL",
            "21,745873.171,1454565.269,93.445,CL"]
    rows += [f"{i},{1454498.7468 + 20 * i},{745906.9425 - 9 * i},95.6,N"
             for i in range(3, 12)]
    shots = R.parse_points("\n".join(rows))
    assert sum(s.swapped for s in shots) == 9
    assert all(744000 < s.e < 747000 and 1454000 < s.n < 1457000
               for s in shots)
    # nothing to turn in a clean file
    clean = R.parse_points("\n".join(rows[:4]))
    assert not any(s.swapped for s in clean)
    assert R.duplicate_names(R.parse_points("1,10,10,1,N\n1,12,11,1,N\n"
                                            "2,14,12,1,N")) == ["1"]


# -- the axis through the field PI stakes ------------------------------------------------

def _true_road(r1=200.0, r2=450.0):
    """POT (0,0) → PI-1 (400,0) → PI-2 (700,300) → POT (700+…), the
    centre line every 10 m along the real tangent-curve-tangent."""
    stakes = [R.PiStake("1", 0.0, 0.0, "POT"), R.PiStake("2", 400.0, 0.0, "PI", radius=r1),
              R.PiStake("3", 700.0, 300.0, "PI", radius=r2),
              R.PiStake("4", 700.0, 700.0, "POT")]
    true = R.alignment_from_pis(stakes, step=1.0)
    cl = [(p.x, p.y) for p in (A.point_at(true.axis, s)
                               for s in range(0, int(A.polyline_length(true.axis)), 10))]
    return true, cl


def test_pi_codes_of_the_field_book():
    assert R.pi_code("PI") == ("PI", None, None)
    assert R.pi_code("PI12") == ("PI", None, None)
    assert R.pi_code("PIE=1.09") == ("PI", "E", 1.09)
    assert R.pi_code("PI R=500") == ("PI", "R", 500.0)
    assert R.pi_code("PIT=35.5") == ("PI", "T", 35.5)
    assert R.pi_code("POT")[0] == "POT" and R.pi_code("EOP")[0] == "POT"
    assert R.pi_code("CL") is None and R.pi_code("PIPE") is None and R.pi_code("N") is None


def test_curves_from_the_field_values_and_from_the_centre_line():
    true, cl = _true_road()
    c1, c2 = true.curves
    assert c1.radius == 200.0 and abs(c1.delta + 45.0) < 1e-9 and c1.side == "LT"
    assert abs(c1.tangent - 200.0 * math.tan(math.radians(22.5))) < 1e-9
    assert abs(c1.s_pc - (400.0 - c1.tangent)) < 1e-6
    # E staked at PI-1, nothing at PI-2: R from E, the other fitted to the CL shots
    rows = "\n".join(f"{k},{x:.3f},{y:.3f},10.0,CL" for k, (x, y) in enumerate(cl, 100))
    rows += (f"\n1,0,0,10,POT\n2,400,0,10,PIE={c1.external:.4f}"
             "\n3,700,300,10,PI\n4,700,700,10,POT")
    shots = R.parse_points(rows, "PENZD")
    stakes = R.pi_stakes(shots)
    assert [s.kind for s in stakes] == ["POT", "PI", "PI", "POT"]
    al = R.alignment_from_pis(stakes, R.centerline_from_codes(shots))
    assert abs(al.curves[0].radius - 200.0) < 0.01 and "E =" in al.stakes[1].source
    assert al.curves[1].radius == 450.0 and "CL" in al.stakes[2].source
    assert not al.notes
    assert abs(A.polyline_length(al.axis) - A.polyline_length(true.axis)) < 0.5


def test_short_tangent_eases_the_curves_and_off_line_cl_is_reported():
    stakes = [R.PiStake("1", 0, 0, "POT"), R.PiStake("2", 100, 0, "PI", radius=2000.0),
              R.PiStake("3", 130, 40, "PI", radius=2000.0), R.PiStake("4", 130, 200, "POT")]
    al = R.alignment_from_pis(stakes, [(50.0, 6.0), (130.0, 150.0)])
    a, b = al.curves
    assert a.tangent + b.tangent <= 50.0 + 1e-6 and a.radius < 2000
    assert any("ซ้อนกัน" in n for n in al.notes) and any("ห่างจากแนว PI" in n for n in al.notes)


def test_an_angle_point_and_the_analysis_keeps_the_designed_curves():
    true, cl = _true_road()
    stakes = R.stakes_of(R.pi_rows(true.stakes))           # saved in the job and read back
    again = R.alignment_from_pis(stakes)
    assert [c.radius for c in again.curves] == [200.0, 450.0]
    flat = [R.PiStake("1", 0, 0, "POT"), R.PiStake("2", 300, 0, "PI"),
            R.PiStake("3", 600, 3, "POT")]
    al = R.alignment_from_pis(flat, [(x, 0.0) for x in range(0, 300, 10)]
                              + [(300 + x, x * 0.01) for x in range(0, 300, 10)])
    assert al.curves[0].radius == 0.0 and "หักมุม" in al.stakes[1].source
    shots = [R.Shot(str(k), x + dx, y + dy, 10.0 + 0.01 * dx)
             for k, (x, y) in enumerate(cl) for dx, dy in ((0, 0), (15, 15), (-15, -15))]
    an = R.analyse(shots, true.axis, [], R.Settings(), hcurves=true.curves)
    assert [round(c.radius) for c in an.hcurves] == [200, 450]


def test_the_panel_designs_through_the_pi_stakes(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    from core.scene import Scene
    from plugins.wanic_road import RoadPanel
    from tests.test_wanic_buttons import _App

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    text, axis = _survey_text(600)
    a, b, c = axis[0], axis[6], axis[-1]          # POT, PI (E,N), POT -- written N,E
    text += (f"\n9001,{a[1]:.3f},{a[0]:.3f},95,POT\n9002,{b[1]:.3f},{b[0]:.3f},95,PI R=800"
             f"\n9003,{c[1]:.3f},{c[0]:.3f},95,POT")
    pts = tmp_path / "survey.csv"
    pts.write_text(text, encoding="utf-8")
    msgs = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(pts), "")))
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: msgs.append(a)))
    app = _App(Scene(), "wanic_road")
    panel = RoadPanel(app)
    panel.import_points()
    assert [s.kind for s in panel.pis] == ["POT", "PI", "POT"] and panel.pis[1].radius == 800
    assert any("หมุด PI 1 หมุด" in str(m) and "R = 800.0" in str(m) for m in msgs)
    assert "ออกแบบผ่านหมุด PI" in panel.info.text()
    an = panel.analyse()
    assert [c.radius for c in an.hcurves] == [800.0]
    # saved in the job and read back; reversed keeps the curve
    other = RoadPanel(app)
    other._last = None
    other.load()
    assert [c.radius for c in other.pi_curves] == [800.0] and len(other.axis) == len(panel.axis)
    panel.reverse_axis()
    assert panel.pis[0].name == "9003" and panel.pi_curves[0].side != an.hcurves[0].side
    panel.axis_from_codes()
    assert not panel.pis


def test_the_site_map_in_the_exported_pdf(tmp_path, monkeypatch):
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

    from core import wanic_sitemap as M
    from core.scene import Scene
    from plugins import wanic_road as WR
    from tests.test_wanic_buttons import _App

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    # tiles stitched into the window, in their places
    v = M.fit_view([(13.15, 101.26), (13.16, 101.27)], 100, 100, max_px=600)
    red = QImage(256, 256, QImage.Format_RGB32)
    red.fill(QColor(200, 0, 0))
    jpg = WR._jpeg(red)
    img = QImage.fromData(WR.stitch(v, {xy: jpg for xy in v.tiles()}))
    assert (img.width(), img.height()) == (round(v.w_px), round(v.h_px))
    assert QColor(img.pixel(img.width() // 2, img.height() // 2)).red() > 150
    assert WR.stitch(v, {}) is None
    # a picture saved from Google Earth Pro goes on the first sheet
    pic = tmp_path / "earth.jpg"
    big = QImage(1266, 882, QImage.Format_RGB32)
    big.fill(QColor(40, 120, 60))
    big.save(str(pic))
    text, _axis = _survey_text(300)
    pts = tmp_path / "survey.csv"
    pts.write_text(text, encoding="utf-8")
    msgs, saved = [], []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(pts), "")))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(
        lambda *a, **k: (saved.append(str(tmp_path / "set.pdf")) or saved[-1], "")))
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: msgs.append(a)))
    built = []
    from core import wanic_road_sheets as RS
    real = RS.build_road_set
    monkeypatch.setattr(RS, "build_road_set", lambda *a, **k: built.append(real(*a, **k)) or built[-1])
    panel = WR.RoadPanel(_App(Scene(), "wanic_road"))
    panel.import_points()
    panel._place = "ต.หน้าพระลาน อ.เฉลิมพระเกียรติ จ.สระบุรี"
    monkeypatch.setattr(WR.RoadSheetsDialog, "exec", lambda self: QDialog.Accepted)
    orig = WR.RoadSheetsDialog.info

    def info(self):
        self.site.setCurrentIndex(self.site.findData("file"))
        self.site_file.setText(str(pic))
        return orig(self)
    monkeypatch.setattr(WR.RoadSheetsDialog, "info", info)
    out = panel.export_sheets()
    loc = built[-1][0]
    assert loc.title == "แผนที่ตั้งโครงการ" and loc.count("image") == 1   # offline: no vicinity tiles
    assert "สระบุรี" in " ".join(loc.texts()) and "Google Earth Pro" in " ".join(loc.texts())
    assert out and open(out[0], "rb").read(5) == b"%PDF-"
    assert os.path.getsize(out[0]) > 20000                                 # the picture is in it


def test_pavement_design_steps_traffic_by_class_and_design_cbr():
    """จ ข้อ 32 (คู่มือ THAI-PAVE กรมทางหลวง): ADT and %HV from the counts by class, the design CBR
    from the tests at a percentile — the manual's own examples."""
    from core import wanic_pavement as V
    adt, hv = V.adt_from_classes(dict(car=1816, van=200, lb=138, mb=500, hb=58, lt=1690, mt=376, ht=141,
                                      ft=457, st=89))
    assert adt == 5465 and hv == pytest.approx(29.66, abs=0.01)
    assert V.design_cbr([8, 6, 5, 4, 3, 7, 9, 10, 4, 5], 90) == pytest.approx(4.0)
    assert V.design_cbr([5], 80) == 5 and V.design_cbr([], 90) == 0

    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_road import PavementDesignDialog, RoadPanel
    from tests.test_wanic_buttons import _App
    panel = RoadPanel(_App(Scene(), "wanic_road"))
    panel.pavement.setCurrentIndex(panel.pavement.findData("drr-ac"))
    dlg = PavementDesignDialog(panel)
    box, spins = dlg._ai_classes
    box.setChecked(True)
    for k, n in (("car", 14567), ("van", 1100), ("hb", 2345), ("lt", 5432), ("mt", 3900), ("ht", 2678)):
        spins[k].setValue(n)
    assert dlg.f[("ai", "idt")].value() == 30022 and not dlg.f[("ai", "idt")].isEnabled()
    assert dlg.f[("ai", "heavy_pct")].value() == pytest.approx(29.72, abs=0.01)
    t, pc = dlg._ai_cbr
    from PySide6.QtWidgets import QTableWidgetItem
    for r, x in enumerate((8, 6, 5, 4, 3, 7, 9, 10, 4, 5)):
        t.setItem(r, 0, QTableWidgetItem(str(x)))
    pc.setCurrentIndex(pc.findData(90.0))
    from PySide6.QtWidgets import QPushButton
    next(b for b in t.parent().findChildren(QPushButton) if "CBR" in b.text()).click()
    assert dlg.f[("ai", "cbr")].value() == pytest.approx(4.0)
    dlg.info["designer"].setText("ผู้ออกแบบทดสอบ")
    assert "ผู้ออกแบบทดสอบ" in dlg.view.toPlainText()
    assert panel.pave_design["ai"]["classes"]["car"] == 14567 and panel.pave_design["ai"]["cbr_pct"] == 90.0


def _y_survey() -> str:
    """A main road north 300 m and a branch leaving it at N 150 east-north-east (CL pins), the ground around."""
    E0, N0 = 700000.0, 1400000.0
    rows, num = [], 1
    cl = [(E0, N0 + 20.0 * k) for k in range(16)] + [(E0 + 13.0 + 18.0 * k, N0 + 150.0 + 6.0 * k) for k in range(9)]
    for x, y in cl:
        rows.append(f"P{num},{x:.3f},{y:.3f},{100.0 + 0.01 * (y - N0):.3f},CL")
        num += 1
    for gx in range(-40, 200, 10):
        for gy in range(-20, 320, 10):
            rows.append(f"G{num},{E0 + gx:.3f},{N0 + gy:.3f},{99.6 + 0.01 * gy + 0.004 * gx:.3f},N")
            num += 1
    return "\n".join(rows)


def test_one_start_two_ends_in_the_panel_and_the_finished_road(tmp_path, monkeypatch):
    """Owner, 7 Dec: 1 start, 2 ends along the CL pins — the main line and a branch, each a finished road."""
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    from core.scene import Scene
    from plugins.wanic_road import PavementDesignDialog, RoadPanel
    from tests.test_wanic_buttons import _App

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    pts = tmp_path / "y.csv"
    pts.write_text(_y_survey(), encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(pts), "")))
    msgs = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: msgs.append(a[2])))
    scene = Scene()
    app = _App(scene, "wanic_road")
    panel = RoadPanel(app)
    panel.import_points()
    assert len(panel.branches) == 1 and "สายแยก 1" in panel.info.text()
    assert any("จุดสิ้นสุด 2 จุด" in m and "เพิ่มหมุด J1" in m for m in msgs)
    panel.save()
    data = app.document_data(None) if callable(getattr(app, "document_data", None)) else None
    if data:
        assert len(data["branches"]) == 1
    assert panel.analyse() is not None
    panel.pavement.setCurrentIndex(panel.pavement.findData("drr-rc"))
    dlg = PavementDesignDialog(panel)
    for k, v in (("adt", 300), ("width", 6.0), ("heavy_pct", 5), ("cbr", 4)):
        dlg.f[("rn", k)].setValue(v)
    dlg.apply_layers()
    assert panel.analyse() is not None                      # the pavement changed: analysed again
    roads = panel.finished_roads()
    assert len(roads) == 2 and roads[1].title == "สายแยก 1"
    assert roads[1].s0 == pytest.approx(panel.analysis.settings.finished_width / 2.0, abs=0.01)
    panel.build_finished()
    names = [g.name for g in scene.groups if (g.ext or {}).get("wanic_road", {}).get("finished")]
    assert any(n.startswith("สายแยก 1 · ชั้นทาง:") for n in names)
    assert any("แยกจากสายหลัก" in n for n in names)
    assert "สายแยก 1" in panel.kml_text() and "สายแยก 1" in panel.export_finished_report()
