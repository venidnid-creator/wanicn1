# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The worked examples of วสท. 012033-19 §6.3 and §9.3, the aerial photography manual and the statistics slides."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_adjust as A
from core import wanic_uav as U

CAM = dict(f=16, sw=23.6, iw=6000)


def test_the_standards_example():
    assert round(U.height(6, **CAM)) == 244
    assert round(U.gsd(90, **CAM), 1) == 2.2
    assert round(U.gsd_for(10, 100, "survey"), 1) == 4.2 and round(U.gsd_for(1000, 20, "survey"), 1) == 6.7


def test_the_aerial_photography_example():
    """ข้อ 11–17: 25 × 20 km, 1:25,000, 23 cm, 60/30 %, 300 km/h."""
    r = U.layout(25000, 20000, 5750, 5750, 60, 30, 300 / 3.6)
    assert (r["strips"], r["per_strip"], r["photos"]) == (6, 16, 96)
    assert abs(r["base"] - 2300) < 1e-6 and abs(r["spacing"] - 4025) < 1e-6 and abs(r["interval"] - 27.6) < 0.01


def test_a_drone_plan():
    r = U.plan(sh=15.6, ih=4000, h=90, length=600, width=400, **CAM)
    assert r["photos"] == r["strips"] * r["per_strip"] and not r["warn"] and r["gcp"] == 5
    assert U.plan(sh=15.6, ih=4000, h=120, length=2500, width=900, overlap=60, sidelap=50, **CAM)["gcp"] == 8
    assert len(U.plan(sh=15.6, ih=4000, h=120, length=600, width=400, overlap=60, sidelap=50, **CAM)["warn"]) == 3
    with pytest.raises(ValueError):
        U.plan(sh=15.6, ih=4000, h=0, length=600, width=400, **CAM)


def test_accuracy():
    r = U.accuracy([("1", 10.03, 20.03, 5.05, 10, 20, 5), ("2", 9.97, 19.97, 4.95, 10, 20, 5)])
    assert abs(r["rmse_n"] - .03) < 1e-9 and abs(r["h95"] - 1.7308 * .03 * 2 ** .5) < 1e-9 and abs(r["v95"] - .098) < 1e-9
    assert abs(r["h95"] / r["rmse_n"] - 2.448) < 1e-3                     # the ASPRS table's factor
    assert [U.map_class(x, 0.25) for x in (.25, .4, .75, .8)] == [1, 2, 3, None]


def test_repeated_measurements():
    """99.98 … 100.02: 100.00 ± 0.0071, 0.0139 at 95 %."""
    r = A.repeated([99.98, 99.99, 100.00, 100.01, 100.02])
    assert abs(r["mean"] - 100) < 1e-9 and round(r["sm"], 4) == 0.0071 and round(r["e95"], 4) == 0.0139


def test_the_loop_of_the_slides():
    r = A.level_network({"A": 100}, [("A", "B", 10.60, 1.0), ("B", "C", 5.42, .7), ("C", "D", -8.47, .8), ("D", "A", -7.31, .5)])
    assert r["r"] == 1 and [round(r["levels"][k], 2) for k in "BCD"] == [110.52, 115.88, 107.35]
    r = A.level_network({"BMR.5": 5.6449}, [("BMR.5", "S.8424", 7.37670, 14.726), ("S.8424", "S.15525", -10.00747, 46.657),
                                            ("S.12088-1", "BMR.5", 3.40324, 52.520), ("S.15525", "S.12088-1", -0.74562, 11.222)])
    assert abs(sum(x["v"] for x in r["lines"]) + 0.02685) < 1e-9
    assert abs(r["lines"][0]["v"] + 0.02685 * 14.726 / 125.125) < 1e-9     # shared by length


def test_networks_that_cannot_be_adjusted():
    for fixed, lines in (({}, [("A", "B", 1, 1)]), ({"A": 1}, []), ({"A": 1}, [("A", "B", 1, 0)]),
                         ({"A": 1}, [("A", "B", 1, 1), ("C", "D", 1, 1)]), ({"A": 1, "X": 2}, [("A", "B", 1, 1)])):
        with pytest.raises(ValueError):
            A.level_network(fixed, lines)
    r = A.level_network({"A": 1}, [("A", "B", 1, 1)])
    assert r["r"] == 0 and r["s0"] is None and r["levels"]["B"] == 2


def test_the_tabs():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.uav_gsd()
    assert abs(p.u_h.value() - 169.49) < 0.01                             # 10 cm / 2.4 = 4.17 cm
    p.u_h.setValue(90)
    p.uav_plan()
    assert "2.21" in p.u_out.toPlainText()
    p.uav_check()
    assert "RMSE" in p.u_acc.toPlainText() and "20 จุด" in p.u_acc.toPlainText()
    p.adjust()
    assert "110.52" in p.ls_hts.item(1, 1).text()
    p.repeat()
    assert "0.0071" in p.ls_rep.text()
