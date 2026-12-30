# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข้อ 55 (owner, 19–20 Dec): เมนูงานสำรวจ — UTM / Mercator / datum against PROJ (pyproj, when installed),
geodesics, the traverse and levelling of the lecture notes' worked examples, ไร่-งาน-วา, geophysics,
the standards with their sources, the launcher's «งานสำรวจ» and the panel itself."""
from __future__ import annotations

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_survey as S
from core import wanic_survey_std as STD

PTS = ((13.7563, 100.5018), (18.7883, 98.9853), (7.0084, 100.4747), (15.2287, 104.8564), (12.5684, 102.0))


def _pyproj():
    return pytest.importorskip("pyproj")


def test_utm_both_datums_match_proj():
    pp = _pyproj()
    for dat, (_ell, geo, utm) in S.DATUMS.items():
        for lat, lon in PTS:
            u = S.to_utm(lat, lon, dat)
            t = pp.Transformer.from_crs(geo, utm[S.THAI_ZONES.index(u["zone"])], always_xy=True)
            E, N = t.transform(lon, lat)
            assert abs(u["E"] - E) < 1e-4 and abs(u["N"] - N) < 1e-4, (dat, lat, lon)
            la, lo = S.from_utm(u["E"], u["N"], u["zone"], dat)
            assert abs(la - lat) < 1e-10 and abs(lo - lon) < 1e-10


def test_scale_factor_and_convergence_match_proj():
    pp = _pyproj()
    for lat, lon in PTS:
        u = S.to_utm(lat, lon)
        f = pp.Proj(f"EPSG:{u['epsg']}").get_factors(lon, lat)
        assert abs(u["k"] - f.meridional_scale) < 1e-9
        assert abs(u["convergence"] - f.meridian_convergence) < 1e-7


def test_datum_shift_matches_proj_and_comes_back():
    pp = _pyproj()
    for code in S.INDIAN75_TO_WGS84:
        if isinstance(code, int):
            t = pp.Transformer.from_pipeline(f"urn:ogc:def:coordinateOperation:EPSG::{code}")   # lat, lon order
        else:
            x, y, z = S.INDIAN75_TO_WGS84[code][2:5]
            t = pp.Transformer.from_crs(f"+proj=longlat +a=6377276.345 +rf=300.8017 +towgs84={x},{y},{z}", "EPSG:4326")
            t = type("T", (), {"transform": staticmethod(lambda la, lo, t=t: t.transform(lo, la))})
        for lat, lon in PTS:
            la2, lo2 = t.transform(lat, lon)
            got = S.indian75_to_wgs84(lat, lon, 0.0, code)
            assert abs(got[0] - la2) < 1e-8 and abs(got[1] - lo2) < 1e-8, code
            back = S.wgs84_to_indian75(got[0], got[1], got[2], code)
            assert abs(back[0] - lat) < 1e-9 and abs(back[1] - lon) < 1e-9


def test_mercator_and_web_mercator_match_proj():
    pp = _pyproj()
    t = pp.Transformer.from_crs(4326, 3857, always_xy=True)
    t2 = pp.Transformer.from_crs(4326, 3395, always_xy=True)          # World Mercator (EPSG 9804)
    for lat, lon in PTS:
        x, y = t.transform(lon, lat)
        wx, wy = S.web_mercator(lat, lon)
        assert abs(wx - x) < 1e-4 and abs(wy - y) < 1e-4
        x, y = t2.transform(lon, lat)
        mx, my, _k = S.mercator(lat, lon)
        assert abs(mx - x) < 1e-4 and abs(my - y) < 1e-4


def test_geodesic_matches_proj_and_direct_inverts_it():
    pp = _pyproj()
    g = pp.Geod(ellps="WGS84")
    (a1, b1), (a2, b2) = PTS[0], PTS[1]
    az, baz, s = g.inv(b1, a1, b2, a2)
    s2, f, _r = S.inverse(a1, b1, a2, b2)
    assert abs(s - s2) < 1e-4 and abs((az % 360) - f) < 1e-7
    la, lo = S.direct(a1, b1, f, s2)[:2]
    assert abs(la - a2) < 1e-9 and abs(lo - b2) < 1e-9


def test_zone_of_thailand_and_combined_factor():
    assert S.zone_of(100.5) == 47 and S.zone_of(102.1) == 48 and S.central_meridian(47) == 99.0
    cf = S.combined_factor(13.75, 99.0, 0.0)
    assert abs(cf["k"] - 0.9996) < 1e-9 and abs(cf["ef"] - 1.0) < 1e-12
    hi = S.combined_factor(13.75, 99.0, 1000.0)
    assert hi["cf"] < cf["cf"] and abs(hi["ef"] - S.mean_radius(13.75) / (S.mean_radius(13.75) + 1000)) < 1e-12


def test_angles_both_ways():
    assert abs(S.parse_angle("13 45 22.68") - (13 + 45 / 60 + 22.68 / 3600)) < 1e-12
    assert abs(S.parse_angle("-1°30′") + 1.5) < 1e-12
    assert S.dms(90.0).startswith("90°")


def test_traverse_lecture_example_class_4():
    """The notes' p. 74: a 5-station loop with 539°56′ of angles fails class 4 (1′√5 = 134″)."""
    cls = STD.TRAVERSE_CLASSES["4"]
    assert abs(STD.angle_allowance_sec(cls, 5) - 134.16) < 0.01
    r = {"angular_misclosure_sec": -240.0, "ratio": 2700.0}
    out = STD.check_traverse(r, 5, cls)
    assert not out["passes"]
    r["angular_misclosure_sec"] = 0.0
    assert STD.check_traverse(r, 5, cls)["passes"]
    assert not STD.check_traverse({"angular_misclosure_sec": 0.0, "ratio": 2400.0}, 5, cls)["passes"]


def test_traverse_square_closes_and_adjusts():
    r = S.traverse((1000.0, 1000.0), 0.0, [90.0, 90.0, 90.0, 90.0], [100.0, 100.0, 100.0, 100.0])
    assert abs(r["angular_misclosure_sec"]) < 1e-6 and r["linear_misclosure"] < 1e-6
    assert abs(S.area(r["points"][:-1]) - 10000.0) < 1e-6
    r = S.traverse((1000.0, 1000.0), 0.0, [90.0, 90 + 5 / 3600, 90 - 5 / 3600, 90.0],
                   [100.0, 100.01, 99.99, 100.02])
    e, n = r["points"][-1]
    assert abs(e - 1000.0) < 1e-9 and abs(n - 1000.0) < 1e-9             # Bowditch closes it on the start
    assert r["ratio"] > 5000 and STD.check_traverse(r, 4, STD.TRAVERSE_CLASSES["3"])["passes"]


def test_levelling_allowance_of_the_notes():
    """The notes' p. 85: 25√K for class 4, K = 0.8 km → 22.4 mm."""
    r = S.levelling(10.0, [1.523, 1.402], [1.211, 1.706], 10.0 + 0.312 - 0.304 + 0.010, 0.8,
                    STD.LEVEL_CLASSES["4"]["c_mm"])
    assert abs(r["allowance_mm"] - 22.36) < 0.01
    assert abs(r["misclosure_mm"] + 10.0) < 1e-6 and r["passes"]
    assert [c["c_mm"] for c in STD.LEVEL_CLASSES.values()] == [4.0, 8.0, 12.0, 25.0]


def test_area_in_rai_ngan_wa():
    assert S.rai_ngan_wa(1600.0) == (1, 0, 0.0)
    r, n, w = S.rai_ngan_wa(1600 + 400 * 2 + 4 * 37.5)
    assert (r, n) == (1, 2) and abs(w - 37.5) < 1e-9
    assert "1 ไร่" in S.rai_text(1600.0)
    assert abs(S.area([(0, 0), (40, 0), (40, 40), (0, 40)]) - 1600.0) < 1e-12


def test_geophysics_formulas():
    assert abs(S.normal_gravity(0.0) - 978032.677) < 0.01                     # GRS80 γe
    assert abs(S.normal_gravity(90.0) - 983218.637) < 0.01                    # GRS80 γp
    assert abs(S.bouguer_slab(100.0, 2670.0) - 2 * math.pi * S.G_NEWTON * 2670 * 100 * 1e5) < 1e-9
    a = S.gravity_anomaly(978100.0, 13.75, 10.0)
    assert abs(a["free_air"] - (978100.0 - S.normal_gravity(13.75) + 3.086)) < 1e-9
    assert abs(S.apparent_resistivity("wenner", 2.0, a=10.0) - 2 * math.pi * 10 * 2) < 1e-9
    assert abs(S.refraction_depth(500.0, 2000.0, ti=0.02) - 0.02 * 500 * 2000 / (2 * math.sqrt(2000 ** 2 - 500 ** 2))) < 1e-9


def test_standards_carry_their_sources():
    for c in list(STD.TRAVERSE_CLASSES.values()) + list(STD.LEVEL_CLASSES.values()):
        assert "หน้า" in c["source"]
    assert all("หน้า" in page for _t, _i, page in STD.DOL_RULES)
    assert STD.plot_tolerance_mm(0.5) == 1.0 and STD.plot_tolerance_mm(3) == 2.0 and STD.plot_tolerance_mm(9) == 3.0
    assert STD.sheet_mm_to_ground_m(1.0) == 4.0
    h = STD.html()
    assert STD.DOL_LAW_URL in h and "๑ : ๔,๐๐๐" in h and "25√K" in h


def test_the_panel_works_and_the_launcher_opens_it():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import TITLE, SurveyPanel
    from core import wanic_tabs
    assert wanic_tabs.icon_key(TITLE) == "wanic_survey" and wanic_tabs.short_name(TITLE) == "สำรวจ"
    p = SurveyPanel()
    assert p.tabs.count() == 27                          # + «ทิศ มุม ปรับแก้ รายงาน», «งานสำรวจ 1» (30 Dec)
    p.points()                                   # ข้อ 64: the instrument's Z moved onto รทก. through the BM
    out = p.p_out.toPlainText()
    assert "+81.6530" in out and "Z 101.2610" in out and "Z 101.5030" in out
    p.geo_to_grid()
    assert "UTM WGS84 โซน 47N" in p.c_out.toPlainText()
    p.c_E.setValue(662000.0)
    p.c_N.setValue(1521000.0)
    p.grid_to_geo()
    assert "φ" in p.c_out.toPlainText()
    p.geodesy()
    assert "Vincenty" in p.g_out.toPlainText()
    p.traverse()
    assert "ผ่าน" in p.t_out.toPlainText() and "ไร่" in p.t_out.toPlainText()
    p.level()
    assert "ค่าคลาดเคลื่อนปิด" in p.l_out.toPlainText()
    p.area()
    assert "1 ไร่" in p.a_out.toPlainText()
    p.gravity()
    p.resist()
    p.refraction()
    assert "ม." in p.g_phys_out.toPlainText()
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location(
        "wanic_launcher", pathlib.Path(__file__).resolve().parents[2] / "launcher" / "launcher.py")
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    assert L.TEXT["th"]["nav"][6] == "งานสำรวจ"


def test_points_onto_the_datum():
    pts = S.parse_points("PT,N,E,Z\n1\t1000\t2000\t19.608\n12 1010 2005 19.000\n3,1020,2010,20.5")
    assert [p[0] for p in pts] == ["1", "12", "3"]
    r = S.link_to_bm(pts, "1", 101.261)
    assert abs(r["diff"] - 81.653) < 1e-9 and abs(r["points"][2][3] - 102.153) < 1e-9
    assert S.points_csv(r["points"]).splitlines()[0] == "1,1000.0000,2000.0000,101.2610"
    import pytest
    with pytest.raises(ValueError):
        S.link_to_bm(pts, "BM9", 10.0)


def test_every_indian_1975_shift_offered_agrees_within_metres():
    """EPSG:1812 was the default and lands ~180 m from the Survey Department's shift; nothing like it comes back."""
    from core import wanic_road as R
    assert S.INDIAN75_TO_WGS84[S.DEFAULT_SHIFT][2:5] == R.INDIAN1975_TO_WGS84
    for lat, lon in PTS:
        ref = S.indian75_to_wgs84(lat, lon)
        for code in S.INDIAN75_TO_WGS84:
            got = S.indian75_to_wgs84(lat, lon, 0.0, code)
            assert S.inverse(*ref[:2], *got[:2])[0] < 5.0, code
    e, n = 662000.0, 1521000.0                                   # and the road program puts a grid point there too
    la, lo = S.from_utm(e, n, 47, "Indian 1975")
    assert S.inverse(*S.shift(la, lo, 0.0, "Indian 1975", "WGS84")[:2], *R.utm_to_wgs84(e, n, 47, "Indian1975"))[0] < 0.01


def test_gnss_heights_absolute_and_relative():
    rows = [("BM01", 13.0964, 101.1722, 32.115, -28.5, 60.58), ("G1", 13.12, 101.18, 35.42, -28.46, None),
            ("G2", 13.2, 101.2, 38.905, -28.39, 67.27)]
    r = S.gnss_levels(rows)
    a, b, c = r["points"]
    assert abs(a["H_abs"] - 60.615) < 1e-9 and abs(a["H_rel"] - 60.58) < 1e-9 and a["check"] is None
    assert abs(r["offset"] + 0.035) < 1e-9
    assert abs(b["H_rel"] - (60.58 + 3.305 - 0.04)) < 1e-9 and not b["far"]
    assert abs(c["H_rel"] - 67.26) < 1e-9 and abs(c["check"] + 0.01) < 1e-9 and c["far"]
    assert S.gnss_levels(rows[1:2])["ref"] is None
    with pytest.raises(ValueError):
        S.gnss_levels([("G1", 13.12, 101.18, 35.42, 28.46, None)])          # the sign of N forgotten


def test_tgm2017_files_and_the_tab():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    lat, lon = S.parse_angle("13d5'47\""), S.parse_angle("101d10'20\"")     # the coordinates of the lecture's list
    assert S.tgm_input([("BM01", lat, lon)]) == "BM01\t13.09638889\t101.17222222\n"
    assert S.tgm_output("BM01   13.09638889  101.17222222   -28.123\n\n") == {"BM01": -28.123}
    with pytest.raises(ValueError):
        S.tgm_output("nothing here")
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.gnss()
    assert "60.615" in p.n_out.toPlainText() and "63.845" in p.n_out.toPlainText()
    p.gnss_fill({"BM01": -28.123})
    assert p.n_tab.item(0, 4).text() == "-28.1230" and p.n_tab.item(1, 4).text() == ""     # no example N left
    p.c_datum.setCurrentText("Indian 1975")
    p.c_to.setCurrentText("WGS84")
    p.c_E.setValue(662000)
    p.c_N.setValue(1521000)
    p.grid_to_geo()
    assert "UTM WGS84" in p.c_out.toPlainText()


def test_no_two_tabs_share_a_widget_name():
    """A name used by two tabs sends one tab's result to the other (level line / vertical curve, 23 Dec)."""
    import ast
    import inspect
    from plugins.wanic_survey import SurveyPanel
    owner = {}
    for name, fn in vars(SurveyPanel).items():
        if not name.startswith("_tab_"):
            continue
        tree = ast.parse("if 1:\n" + inspect.getsource(fn))
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and getattr(n.value, "id", "") == "self":
                assert owner.setdefault(n.attr, name) == name, (n.attr, owner[n.attr], name)


def test_the_state_land_standard_kmr_102_2551():
    """ΔX −204.5, ΔY −837.9, ΔZ −294.8 from WGS84 to Indian 1975: the default to within its rounding."""
    a = S.to_xyz(13.75, 100.5, 0, S.WGS84)
    b = S.to_xyz(*S.wgs84_to_indian75(13.75, 100.5, 0, "KMR102"), S.EVEREST_1830)
    assert all(abs(y - x - d) < 1e-3 for x, y, d in zip(a, b, (-204.5, -837.9, -294.8)))
    c = S.to_xyz(*S.wgs84_to_indian75(13.75, 100.5, 0), S.EVEREST_1830)
    assert 0.02 < math.dist(b, c) < 0.04
