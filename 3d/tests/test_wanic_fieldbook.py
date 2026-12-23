# SPDX-License-Identifier: GPL-3.0-or-later
"""The worked examples printed on the owner's field-book forms (LLRR and DRDR)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_fieldbook as F
from core.wanic_survey import parse_angle as P

LLRR = [P(t) for t in ("0 0 10", "65 24 58", "245 25 04", "180 0 02", "90 0 10", "155 24 55", "335 24 52", "270 0 04")]
DRDR = [P(t) for t in ("0 0 20", "180 0 22.5", "334 28 44.5", "154 28 36", "90 0 20", "270 0 25", "115 32 7.5",
                       "295 32 7")]


def near(a, text, sec=0.06):
    assert abs(a - P(text)) * 3600 <= sec


def test_llrr_example():
    r = F.llrr(LLRR)
    near(r["sets"][0]["left"], "65 24 48")
    near(r["sets"][0]["right"], "65 25 02")
    near(r["sets"][0]["mean"], "65 24 55")
    near(r["sets"][1]["mean"], "65 24 46.5")
    near(r["angle"], "65 24 50.7")
    z = F.zenith([(P("74 30 00"), P("285 30 02"))])
    near(90 - z["z"], "15 30 01")
    assert abs(z["pairs"][0]["misclosure_sec"] - 2) < 1e-6
    d = F.distance([50.435, 50.432], z["z"], 1.50, 1.25)
    assert abs(d["sd"] - 50.4335) < 1e-9 and abs(d["hd"] - 48.5993) < 2e-4
    assert abs(d["dh"] - (13.4778 + 0.25)) < 2e-3


def test_drdr_example():
    r = F.drdr(DRDR)
    near(r["raw"][0], "154 28 19.0")
    near(r["raw"][1], "205 31 44.8")
    assert abs(r["misclosure_sec"] - 3.75) < 1e-6 and abs(r["correction_sec"] + 1.875) < 1e-6
    near(r["angle"], "154 28 17.1")
    near(r["explement"], "205 31 42.9")
    assert abs(r["angle"] + r["explement"] - 360) < 1e-10
    z = F.zenith([(P("89 35 33.5"), P("270 24 28")), (P("89 35 39"), P("270 24 26"))])
    near(z["pairs"][0]["z"], "89 35 32.75")
    near(z["pairs"][1]["z"], "89 35 36.5")
    near(z["z"], "89 35 34.6")
    assert abs(F.distance([284.228] * 3, z["z"])["hd"] - 284.2208) < 1e-4


def test_readings_across_north():
    r = F.llrr([P("350 0 0"), P("20 0 0"), P("200 0 4"), P("170 0 0")])
    near(r["angle"], "30 0 2")
    # A read 359°59′59″ direct and 180°00′01″ reverse is 0°
    d = F.drdr([P("359 59 59"), P("180 0 1"), 270.0, 90.0, 90.0, 270.0, 180.0, 0.0])
    near(d["angle"], "90 0 0")


def test_misreadings_are_refused():
    bad = list(LLRR)
    bad[2] += 10
    with pytest.raises(ValueError):
        F.llrr(bad)
    with pytest.raises(ValueError):
        F.llrr(LLRR[:3])
    with pytest.raises(ValueError):
        F.drdr(LLRR)
    with pytest.raises(ValueError):
        F.zenith([(74.5, 200.0)])
    with pytest.raises(ValueError):
        F.distance([], 90.0)


def test_the_tab_reduces_and_feeds_the_traverse():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel, _cells
    p = SurveyPanel()
    p.fieldbook()
    assert "65°24′50.75″" in p.f_out.toPlainText()
    assert p.f_to.currentIndex() == 1            # both forms measure O–A, the back target
    p.f_to.setCurrentIndex(0)
    p.fieldbook_to_traverse()
    p.fieldbook_to_traverse()
    rows = _cells(p.t_tab)
    assert len(rows) == 2 and rows[0] == ["65 24 50.75", "48.599"]
    p.f_method.setCurrentIndex(1)                # only the angle goes over
    p.fieldbook()
    assert "154°28′17.1" in p.f_out.toPlainText()
    p.fieldbook_to_traverse()
    assert p.t_tab.item(2, 0).text() == "154 28 17.12" and not p.t_tab.item(2, 1).text()


def test_drdr_example_of_the_traverse_book():
    r = F.drdr([P(t) for t in ("0 0 10", "180 0 15", "246 35 43", "66 35 38", "90 0 2", "270 0 8", "203 24 37",
                               "23 24 33")])
    near(r["raw"][0], "66 35 28")
    near(r["raw"][1], "293 24 30")
    near(r["angle"], "66 35 29")
    near(r["explement"], "293 24 31")


def test_level_section_and_line_of_the_levelling_book():
    from plugins.wanic_survey import SurveyPanel as SP
    (b1, f1), (b2, f2) = [[[float(x) for x in t.split()] for t in pair] for pair in SP.V_BOOK]
    assert abs(F.run(b1, f1) - 0.039) < 1e-9 and abs(F.run(b2, f2) + 0.036) < 1e-9
    s = F.level_section(F.run(b1, f1), F.run(b2, f2), 0.7, 12)
    assert abs(s["diff_mm"] - 3) < 1e-6 and s["passes"] and abs(s["mean"] - 0.0375) < 1e-9 and round(s["allowance_mm"]) == 10
    r = F.level_line(100.0, 99.85, [(n, float(k), float(a), float(b)) for n, k, a, b in SP.V_LINE], 12, 12)
    assert abs(r["misclosure_mm"] + 15) < 1e-6 and abs(r["allowance_mm"] - 21.4662) < 1e-3 and r["passes"]
    assert abs(r["corr_per_km"] - 0.00469) < 1e-5
    # the book rounds every correction to 0.1 mm before adding
    for sec, rl in zip(r["sections"], (99.6272, 99.6680, 99.5353, 99.8500)):
        assert abs(sec["rl"] - rl) < 1.01e-4
    assert not F.level_line(100.0, 99.80, [("Y", 1.0, -0.1, 0.1)], 12, 12)["passes"]
    with pytest.raises(ValueError):
        F.run([1.0, 2.0], [1.0])


def test_the_level_line_tab():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel, _cells
    p = SurveyPanel()
    p.level_line()
    out = p.v_out.toPlainText()
    assert "99.8500" in out and "ไม่ผ่าน" not in out and "-15.0 มม." in out
    p.level_section()
    assert _cells(p.v_tab) == [["BM.2", "0.7", "+0.0390", "-0.0360"]]
    p.level_line()                               # one section does not reach the closing mark: a warning, not silence
    assert "⚠" in p.v_out.toPlainText()
    p.t_cls.setCurrentIndex(p.t_cls.count() - 1)
    p.traverse()
    assert "1/50,000" in p.t_out.toPlainText()
