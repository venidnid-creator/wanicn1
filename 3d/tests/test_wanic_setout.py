# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The worked examples of the owner's lessons: การรังวัดเส้นทาง 10–14, หน่วยที่ 6, หน่วยที่ 2–3, Network Diagram 5."""
from __future__ import annotations

import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_setout as X


def dms(d, m=0, s=0.0):
    return d + m / 60 + s / 3600


def near(a, b, tol=6e-4):
    assert abs(a - b) <= tol, (a, b)


def test_simple_curve_table_3_2_1():
    R = X.radius(22, "D", 69.5)
    near(R, 260.435)
    T = R * math.tan(math.radians(69.5 / 2))
    c = X.curve(X.sta("10+800.50") - T, 69.5, R)
    for k, v in dict(T=180.670, E=56.532, M=46.449, L=315.909, LC=296.894, pc=10619.830, pt=10935.739).items():
        near(c[k], v, 1.1e-3)
    r = c["rows"]
    assert len(r) == 16 and X.sta_text(r[1][1]) == "10+625.000"
    near(r[1][3], dms(0, 34, 7.32), 0.2 / 3600)
    near(r[2][4], dms(3, 19, 7.32), 0.2 / 3600)
    near(r[2][5], 24.990)
    mid = next(x for x in r if x[0] == "กึ่งกลางโค้ง")
    near(mid[2], 2.784, 1.1e-3)
    near(mid[4], 69.5 / 4, 1e-9)
    near(r[-1][2], 10.739, 1.1e-3)
    near(r[-1][4], 34.75, 1e-9)                         # Σ deflection = Δ/2


def test_curve_from_the_external_distance_and_coordinates():
    assert round(X.radius(X.radius(13.20, "E", 36.5), "R", 36.5), 1) == round(5729.578 / 22.98995895, 1)
    c = X.curve(X.sta("4+678.900") - 82.145, 36.5, 5729.578 / 23, 25, -1, (1000.0, 2000.0), 30.0)
    near(c["pt"], 4755.451, 1.1e-3)
    near(c["rows"][-1][5], 5.451, 1.1e-3)
    n, e = c["rows"][-1][7:]                            # the P.T. lies T from the P.I. on the tangent out
    near(math.hypot(n - 1000, e - 2000), c["T"], 1e-6)
    near(math.degrees(math.atan2(e - 2000, n - 1000)), 30 - 36.5, 1e-6)
    for a, b in zip(c["rows"], c["rows"][1:]):
        if "กึ่งกลางโค้ง" not in (a[0], b[0]):
            near(math.hypot(b[7] - a[7], b[8] - a[8]), b[5], 1e-6)


def test_compound_curve_table_4_1_1():
    d1, d2 = dms(91, 24, 12), dms(87, 24, 30)
    R1 = X.radius(25, "E", d1)
    r = X.two_curves(342.034, d1, 1, d2, 1, 59.325 + 82.565, R1)
    a, b = r["curves"]
    assert "ผสม" in r["kind"] and r["gap"] == 0
    near(a["R"], 57.890, 2e-3)
    near(a["T"], 59.325, 2e-3)
    near(a["pt"], 375.060, 2e-3)
    near(b["R"], 86.387, 3e-3)
    near(b["E"], 33.111, 2e-3)
    near(b["pt"], 506.850, 3e-3)
    near(b["rows"][1][5], 24.854, 1.1e-3)
    near(b["rows"][-1][5], 6.848, 3e-3)


def test_reversed_curves():
    r = X.two_curves(1000, 40, 1, 30, -1, 200)
    a, b = r["curves"]
    near(a["R"], 200 / (math.tan(math.radians(20)) + math.tan(math.radians(15))), 1e-9)
    assert a["R"] == b["R"] and "กลับ" in r["kind"]
    near(X.two_curves(1000, 40, 1, 30, -1, 400, 300, 300)["gap"], 400 - 300 * (200 / a["R"]), 1e-6)
    with pytest.raises(ValueError):
        X.two_curves(1000, 40, 1, 30, -1, 100, 300, 300)
    p = X.parallel_reverse(10, 80)                      # and it does land on the other tangent
    c = X.two_curves(0, p["delta"], 1, p["delta"], -1, p["dist"], pi_ne=(0.0, 0.0), az=0.0)["curves"]
    s, e = c[0]["rows"][0][7:], c[1]["rows"][-1][7:]
    near(e[0] - s[0], 80, 1e-6)
    near(e[1] - s[1], 10, 1e-6)


def test_vertical_curves_tables_4_9_11():
    r = X.vertical(X.sta("10+500"), 100, 1, -2, 200)
    near(r["e"], -0.750, 1e-9)
    for got, want in zip(r["rows"], (99.000, 99.203, 99.313, 99.329, 99.250, 99.078, 98.812, 98.453, 98.000)):
        near(got[5], want, 1.1e-3)
    near(r["turn"][1], 10400 + 200 / 3, 1e-6)
    r = X.vertical(2400, 10, -3.2, 4, 150)
    for got, want in zip(r["rows"], (12.400, 11.750, 11.400, 11.350, 11.600, 12.150, 13.000)):
        near(got[5], want, 6e-4)                        # the book rounds 0.150 to 0.145 at x = 25
    r = X.vertical(87.579, 14.170, -0.330, -5.266, 50, 5)
    assert r["turn"] is None and r["crest"]
    got = {round(x[1], 3): x[5] for x in r["rows"]}
    for s, z in ((62.579, 14.252), (75, 14.135), (87.579, 13.862), (100, 13.437), (112.579, 12.853)):
        near(got[s], z, 1.6e-3)


def test_superelevation_of_lesson_14():
    r = X.superelevation(10077.498, 10358.828, 1, 80, 716.1972, 6, 0.02, None, 100)
    assert (r["S"], r["e"]) == (195, 0.04)
    for k, v in dict(runout=23.4, runoff=23.4, Ls=46.8).items():
        near(r[k], v, 1e-9)
    want = (("NC", 10054.098, 99.94, 100, 99.94), ("HC", 10077.498, 100, 100, 99.94),
            ("FC", 10089.198, 100.06, 100, 99.94), ("FS", 10100.898, 100.12, 100, 99.88))
    for g, w in zip(r["rows"], want):
        assert g[0] == w[0]
        for a, b in zip(g[1:], w[1:]):
            near(a, b, 1e-6)
    near(r["rows"][4][1], 10335.428, 1e-6)
    near(r["rows"][-1][1], 10382.228, 1e-6)
    with pytest.raises(ValueError):
        X.superelevation(0, 40, 1, 80, 716, 6, 0.02, None, 100)


def test_setting_out_the_piles_and_the_staff():
    r = X.polar((500, 100), (500, 80), [("6", 504, 96), ("3", 507, 96)])["points"]
    near(r[0][1], 45, 1e-9)
    near(r[0][2], 5.657)
    near(r[1][1], dms(60, 15, 18.43), 0.01 / 3600)
    near(r[1][2], 8.062)
    near(X.staff_reading(0, 1.6, 0.5), 1.1, 1e-9)


def test_grid_volumes():
    r = X.grid_volume(X.parse_grid("3.0 3.4 3.3\n4.6 4.5 4.4\n5.8 5.7 5.8 5.6\n5.9 5.7 5.5 5.6\n6.4 6.5 6.2 6.1"), 5, 5)
    near(r["net"], 1326.25, 1e-6)
    assert [round(s, 6) for s in r["sums"]] == [24.4, 42.4, 5.8, 21.4] and r["cut"] == pytest.approx(r["net"])
    r = X.grid_volume(X.parse_grid("3.16,3.23,3.40,3.35,-\n3.12,3.16,3.19,3.18,3.22\n3.11,3.24,3.17,3.14,3.16\n"
                                   "3.20,3.10,3.15,3.21,3.12"), 5, 5)
    near(r["net"], 875.9375, 1e-6)
    r = X.grid_volume([[1, 1], [-1, -1]], 10, 10)       # half in cut, half in fill
    near(r["cut"], 25, 1e-9)
    near(r["fill"], 25, 1e-9)


EX4 = [("A", 3, ""), ("B", 4, ""), ("C", 5, "A"), ("D", 4, "A"), ("E", 6, "B"), ("F", 7, "C"), ("I", 6, "DE"),
       ("J", 4, "E"), ("K", 8, "B"), ("L", 5, "FIJK")]
EXB = [("A", 6, ""), ("B", 4, "A"), ("C", 7, "B"), ("D", 2, "A"), ("E", 4, "D"), ("F", 10, "E"), ("G", 2, ""),
       ("H", 10, "G"), ("I", 6, "HJ"), ("J", 13, ""), ("K", 9, "A"), ("L", 3, "CK"), ("M", 5, "LI")]
L5A = [("A", 5, ""), ("B", 2, "A"), ("C", 8, "A"), ("D", 8, "A"), ("E", 4, "B"), ("F", 6, "CD"), ("G", 2, "EF")]
L5C = [("A", 5, ""), ("B", 7, "A"), ("C", 8, "A"), ("D", 11, "A"), ("E", 6, "BC"), ("F", 4, "C"), ("G", 7, "DF"),
       ("H", 6, "EG")]


@pytest.mark.parametrize("rows, days, paths, floats", (
    (EX4, 21, ["BEIL"], dict(A=(1, 0), C=(1, 0), D=(3, 3), F=(1, 1), J=(2, 2), K=(4, 4), L=(0, 0))),
    (EXB, 25, ["ABCLM"], dict(D=(3, 0), F=(3, 3), G=(2, 0), H=(2, 1), I=(1, 1), J=(1, 0), K=(2, 2))),
    (L5A, 21, ["ACFG", "ADFG"], dict(B=(8, 0), E=(8, 8))),
    (L5C, 30, ["ACFGH"], dict(B=(6, 1), D=(1, 1), E=(5, 5)))))
def test_networks(rows, days, paths, floats):
    r = X.network([(n, "", d, list(p)) for n, d, p in rows])
    assert r["days"] == days and ["".join(p) for p in r["paths"]] == paths
    by = {t["name"]: t for t in r["tasks"]}
    assert {n: (by[n]["tf"], by[n]["ff"]) for n in floats} == floats


def test_networks_that_cannot_be():
    for bad in ([("A", "", 1, ["B"]), ("B", "", 1, ["A"])], [("A", "", 1, ["Z"])], [("A", "", 1, []), ("A", "", 1, [])]):
        with pytest.raises(ValueError):
            X.network(bad)


def test_the_tabs():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.curve()
    assert p.k_tab.rowCount() == 16 and p.k_tab.item(1, 1).text() == "10+625.000" and "180.670" in p.k_out.toPlainText()
    for i in range(1, 5):
        p.k_mode.setCurrentIndex(i)
        if p.k_mode.currentData() == "both":
            p.k_v1.setValue(40)
        p.curve()
        assert "P.C.2" in [p.k_tab.item(r, 0).text() for r in range(p.k_tab.rowCount())]
    p.vertical()
    p.superelevation()
    assert p.vc_tab.item(4, 5).text() == "99.250" and p.e_tab.item(3, 2).text() == "100.120"
    p.setout()
    p.staff()
    p.grid_volume()
    assert p.o_res.item(1, 2).text() == "8.062" and "1.100" in p.o_fs.text() and "875.938" in p.o_vol.toPlainText()
    p.network()
    assert "12 วัน" in p.w_out.toPlainText() and p.w_out.toPlainText().count("สายวิกฤต") == 5
