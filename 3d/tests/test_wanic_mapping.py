# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The tables of the map projection tutorials and the map-reading lessons; the projections against PROJ when installed."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_mapping as M
from core import wanic_setout as X
from core import wanic_survey as S

A = S.parse_angle
CLARKE = S.Ellipsoid("Clarke 1866", 6378206.4, 294.978698214)
OWN = S.Ellipsoid("own", 6377270.0, 298.0)
E30 = S.EVEREST_1830
P, Q = ("14 22 18.86676", "98 09 40.43847"), ("40 30 15.27676", "-99 20 30.58796")
P8, Q8 = ("14 44 18.86676", "98 18 40.35682"), ("30 52 15.15986", "-99 40 30.25489")


# The lesson prints the sphere's 1/cos φ as the scale of the ellipsoidal Mercator (1.0323060; PROJ and this module say
# 1.0320949), and point R of the
# one-parallel Lambert 0.019″ too far north (left out; PROJ agrees with this module, below).
@pytest.mark.parametrize("proj, at, x, y, k", (
    (("MERC", E30, 99), P, -93358.526, 1606192.480, None),
    (("MERC", CLARKE, -98), Q, -149373.456, 4911477.104, None),
    (("TM", E30, 99), P, -90458.219, 1589531.388, 1.0001012),
    (("TM", CLARKE, -98), Q, -113741.432, 4486174.029, 1.0001592),
    (("TM", S.WGS84, 98, 15, 1.000123456, 5000, 5000), ("14 40 02.56897", "98 08 20.98563"), 19991.762, -31803.340, None),
    (("TM", S.WGS84, 98, 15, 1.000123456, 5000, 5000), ("15 51 47.56387", "99 58 23.98652"), 216419.105, 101524.226, None),
    (("LCC", E30, 99, 10, 1.0004, 5e5, 0, 12, 12), P8, 425727.064, 524627.792, 1.0015405),
    (("LCC", CLARKE, -98, 15, 1, 3e5, 0, 18, 18), Q8, 135591.973, 1770796.783, 1.0263142),
    (("LCC", E30, 99, 10, 1, 5e5, 0, 12, 14), P8, 425818.558, 524366.391, 1.0003070),
    (("LCC", CLARKE, -98, 15, 1, 3e5, 0, 18, 20), Q8, 136261.196, 1768092.824, 1.0221381)))
def test_projection_tables(proj, at, x, y, k):
    p = M.Projection(*proj)
    lat, lon = A(at[0]), A(at[1])
    got = p.forward(lat, lon)
    assert abs(got[0] - x) < 0.002 and abs(got[1] - y) < 0.002
    assert k is None or abs(got[2] - k) < 1e-7
    la, lo = p.inverse(got[0], got[1])
    assert abs(la - lat) < 1e-10 and abs(lo - lon) < 1e-10


@pytest.mark.parametrize("proj, x, y, lat, lon", (
    (("MERC", OWN, 96.5, 10, 1, 2e5, 2e5), 254819.682, 1294699.792, "10 00 05.04566", "97 00 00.24456"),
    (("TM", OWN, 96.5, 10, 0.9995, 2e5, 2e5), 342132.055, 839536.814, "15 46 49.80236", "97 49 37.96918"),
    (("LCC", OWN, 96.5, 30, 1, 3e5, 3e5, 40, 38), 168165.135, 1193993.698, "38 00 58.23880", "94 59 54.28035")))
def test_projection_tables_back(proj, x, y, lat, lon):
    la, lo = M.Projection(*proj).inverse(x, y)
    assert abs(la - A(lat)) * 3600 < 1e-4 and abs(lo - A(lon)) * 3600 < 1e-4


def test_projections_match_proj():
    pp = pytest.importorskip("pyproj")
    for kind, text in (("TM", "+proj=tmerc +lat_0=15 +k=0.9996"), ("LCC", "+proj=lcc +lat_0=15 +lat_1=12 +lat_2=18 +k_0=0.9996")):
        t = pp.Transformer.from_crs("EPSG:4326", text + " +lon_0=101 +x_0=500000 +y_0=1000 +ellps=WGS84", always_xy=True)
        p = M.Projection(kind, S.WGS84, 101, 15, 0.9996, 5e5, 1000, 12, 18)
        for lat, lon in ((13.75, 100.5), (18.8, 99.0), (7.0, 100.6), (15.2, 104.9)):
            x, y = t.transform(lon, lat)
            got = p.forward(lat, lon)
            assert abs(got[0] - x) < 1e-3 and abs(got[1] - y) < 1e-3


def test_datum_tutorial():
    """Point A of problems 1 and 2 (the lesson rounds the shift to 0.1 m)."""
    la, lo, _h = S.shift(A("10 11 12.34567"), A("101 11 12.34567"), 0, "WGS84", "Indian 1975")
    u = S.to_utm(la, lo, "Indian 1975", 47)
    assert abs(u["E"] - 739908.338) < 0.1 and abs(u["N"] - 1126568.451) < 0.1
    la, lo, _h = S.shift(A("15 48 12.34567"), A("103 42 12.34567"), 0, "Indian 1954", "Indian 1975")
    u = S.to_utm(la, lo, "Indian 1975", 48)
    assert abs(u["E"] - 361143.365) < 0.1 and abs(u["N"] - 1747488.731) < 0.1
    back = S.shift(la, lo, _h, "Indian 1975", "Indian 1954")
    assert abs(back[0] - A("15 48 12.34567")) < 1e-9


def test_sheet_5138_ii_and_the_next_zone():
    s = M.sheet(14.6, 100.9)
    assert s["no"] == "5138 II"
    want = ((688593.931, 1603746.267), (715544.957, 1603967.176), (688380.540, 1631407.810), (715301.028, 1631632.190))
    for (_n, la, lo), (e, n) in zip(s["corners"], want):
        u = S.to_utm(la, lo)
        assert abs(u["E"] - e) < 0.002 and abs(u["N"] - n) < 0.002
    assert [M.sheet(*p)["no"] for p in ((13.7, 100.6), (14.9, 100.6), (14.9, 100.9))] == ["5136 III", "5138 IV", "5138 I"]
    assert M.sheet(18.79, 98.98)["no"] == "4746 I"                       # อำเภอเมืองเชียงใหม่
    u = S.to_utm(A("15 54 0"), A("102 35 22.67668"), zone=47)
    v = S.to_utm(A("15 54 0"), A("102 35 22.67668"), zone=48)
    assert abs(u["E"] - 884466.091) < 0.002 and abs(v["E"] - 241917.967) < 0.002


def test_mgrs():
    assert M.mgrs(662000, 1521000, 47) == "47P PR 62000 21000"
    for la, lo in ((5.7, 101.0), (7.9, 98.4), (8.05, 99.5), (13.7, 100.5), (15.99, 101.9), (16.01, 104.9), (20.4, 99.9), (15.2, 104.9)):
        u = S.to_utm(la, lo)
        for d in (5, 3, 1):
            r = M.from_mgrs(M.mgrs(u["E"], u["N"], u["zone"], d))
            assert r["zone"] == u["zone"] and 0 <= u["E"] - r["E"] < r["size"] and 0 <= u["N"] - r["N"] < r["size"]
    for bad in ("47P AA 1 1", "47P PR 123", "PR 62 21", "47M PR 62 21"):
        with pytest.raises(ValueError):
            M.from_mgrs(bad)


def test_mgrs_against_a_known_implementation():
    m = pytest.importorskip("mgrs").MGRS()
    for la, lo in ((5.7, 101.0), (13.7, 100.5), (16.01, 104.9), (20.4, 99.9), (18.8, 99.0), (15.2, 102.1)):
        u = S.to_utm(la, lo)
        t = M.mgrs(u["E"], u["N"], u["zone"]).replace(" ", "")
        k = m.toMGRS(la, lo)
        assert t[:5] == k[:5] and abs(int(t[5:10]) - int(k[5:10])) <= 1 and abs(int(t[10:]) - int(k[10:])) <= 1


def test_directions():
    assert [round(M.parse_direction(t), 6) for t in ("N 30 E", "S 25 30 00 E", "S 10 W", "N 45 W", "248")] == \
        [30, 154.5, 190, 315, 248]
    for az in (0, 38, 90, 132, 180, 248, 270, 327):
        assert abs(M.parse_direction(M.bearing(az)) - az) < 1e-9
    d = M.directions(100, "magnetic", 0.5, -8)
    assert abs(d["true"] - 92) < 1e-9 and abs(d["grid"] - 91.5) < 1e-9 and abs(d["magnetic"] - 100) < 1e-9


def test_reciprocal_levelling_and_the_reservoir():
    r = X.reciprocal([1.245], [1.723, 1.724, 1.723, 1.725, 1.724], [1.248, 1.249, 1.247, 1.247, 1.248], [1.726])
    assert abs(r["dh"] + 0.478) < 5e-4
    assert X.end_areas([4300, 6800, 9500, 10900], 10) == 239000


def test_the_lands_department_sheet():
    """4936II9400, the manual's example, and every kind of sheet there and back."""
    r = M.from_land_sheet("4936 II 9400")
    assert (r["zone"], r["E"], r["N"]) == (47, 594000, 1500000)
    assert M.land_sheet(595999.9, 1500000, 47)["no"] == "4936II9400" and M.land_sheet(596000, 1500000, 47)["no"] == "4936II9600"
    for lat in (6.1, 8.9, 13.51, 13.74, 16.3, 19.9):
        for lon in (98.6, 99.99, 100.3, 101.9, 102.1, 104.7):
            z = S.zone_of(lon)
            u = S.to_utm(lat, lon, "Indian 1975", z)
            k = M.land_sheet(u["E"], u["N"], z)
            assert M.from_land_sheet(k["no"]) == k
            assert 0 <= u["E"] - k["E"] < 2000 and 0 <= u["N"] - k["N"] < 2000
    for bad in ("4936II9401", "4936II", "4936V9400", "4936II5000"):
        with pytest.raises(ValueError):
            M.from_land_sheet(bad)


def test_the_land_sheet_in_the_tab():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.from_land()
    assert p.m_E.value() == 595000 and p.m_dat.currentText() == "Indian 1975"
    p.to_mgrs()
    a = p.m_out.toPlainText()
    e, n = [float(x.replace(",", "")) for x in a.splitlines()[0].split()[4::2]]
    p.m_dat.setCurrentText("WGS84")
    p.m_E.setValue(e)
    p.m_N.setValue(n)
    p.to_mgrs()
    assert p.m_land.text() == "4936II9400"
    assert abs(float(p.m_out.toPlainText().splitlines()[1].split()[5].replace(",", "")) - 595000) < 0.01
    assert M.land_sheet(593999.999, 1499999.999, 47)["no"] == "4936II9400"


def test_the_tab():
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.from_mgrs()
    p.to_mgrs()
    assert "47P PR 62000 21000" in p.m_out.toPlainText() and "ระวาง" in p.m_out.toPlainText()
    p.directions()
    assert "154°30′" in p.z_out.toPlainText()
    for i in range(3):
        p.j_kind.setCurrentIndex(i)
        p.project()
        p.unproject()
        assert "14°40′02.57″" in p.j_out.toPlainText()
    p.contour_volume()
    p.reciprocal()
    assert "239,000" in p.o_cv.text() and "0.478" in p.o_rc.text()
    for r, vals in enumerate((("S", "1464618.908", "662746.770"), ("B", "1464000", "662746.770"),
                              ("PI-1", "1533085.142", "662382.441"), ("PI-2", "1533745.626", "662313.652"))):
        for c, t in enumerate(vals):
            p.o_tab.setItem(r, c, QTableWidgetItem(t))
    p.o_ground.setCurrentIndex(1)
    p.o_h.setValue(150)
    p.setout()
    assert p.o_res.item(0, 2).text() == "68467.203"
    assert abs(float(p.o_res.item(0, 3).text()) - 68473.772) < 0.05      # the lesson takes R = 6,360 km
