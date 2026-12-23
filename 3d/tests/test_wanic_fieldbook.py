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
    with pytest.raises(ValueError):              # distances ahead and back do not mix in one traverse
        p.fieldbook_to_traverse()
    p.fieldbook_restart()
    p.fieldbook_to_traverse()
    assert _cells(p.t_tab) == [["154 28 17.12", "284.221"]]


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


#: the owner's field book of 3 Jun 2022: station, readings, zenith pair, HD to the back station
LOOP = (("0 0 0|126 40 56|306 40 56|180 0 1|90 0 0|216 40 58|36 40 57|270 0 2", "90 8 52|269 51 12", 43.131),
        ("0 0 0|98 1 14|278 1 14|180 0 5|90 0 0|188 1 12|8 1 10|270 0 1", "89 53 7|270 7 0", 62.727),
        ("0 0 0|101 6 31|281 6 32|180 0 4|90 0 0|191 6 30|11 6 32|270 0 2", "90 14 44|269 45 24", 34.359),
        ("0 0 0|145 11 22|325 11 24|180 0 6|90 0 0|235 11 20|55 11 22|270 0 4", "89 55 45|270 4 29", 45.122),
        ("0 0 0|68 59 47|248 59 47|180 0 2|90 0 0|158 59 46|338 59 48|270 0 2", "89 54 3|270 6 9", 52.613))


def test_a_real_loop_booked_with_back_distances_closes():
    import math

    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    QApplication.instance() or QApplication([])
    from core import wanic_survey as S
    from plugins.wanic_survey import SurveyPanel, _cells
    p = SurveyPanel()
    for circle, vert, hd in LOOP:
        for r, t in enumerate(circle.split("|")):
            p.f_h.setItem(r, 2, QTableWidgetItem(t))
        for c, t in enumerate(vert.split("|")):
            p.f_v.setItem(0, c, QTableWidgetItem(t))
        z = F.zenith([[P(t) for t in vert.split("|")]])["z"]
        p.f_sd.setText(repr(hd / math.sin(math.radians(z))))          # the book gives HD
        p.fieldbook_to_traverse()
    rows = _cells(p.t_tab)
    assert [r[1] for r in rows] == ["62.727", "34.359", "45.122", "52.613", "43.131"]
    r = S.traverse((1000, 1000), 0.0, [P(a) for a, _ in rows], [float(d) for _, d in rows])
    assert abs(r["angular_misclosure_sec"] + 17.75) < 0.05            # as written in the book
    assert r["linear_misclosure"] < 0.003 and r["ratio"] > 90000


def test_three_wire_book():
    from plugins.wanic_survey import SurveyPanel as SP
    r = F.three_wire([[float(t) for t in row] for row in SP.B_WIRES], 100.0, 100.0, 12)
    for s, bs, fs in zip(r["setups"], (1.000, 1.490, 1.156, 1.713, 1.449), (1.135, 1.396, 1.235, 1.814, 1.227)):
        assert abs(s["bs"] - bs) < 6e-4 and abs(s["fs"] - fs) < 6e-4
    assert abs(r["bs_m"] - 117.2) < 0.11 and abs(r["fs_m"] - 118.0) < 0.11 and abs(r["km"] - 0.235) < 5e-4
    assert abs(r["dh"] - 0.001) < 1e-3 and abs(r["allowance_mm"] - 5.8) < 0.05 and r["passes"]
    assert [round(s["bs_diff_mm"]) for s in r["setups"]] == [0, -2, -1, -1, 2]
    assert abs(r["setups"][-1]["rl"] - 100.0) < 1e-9
    with pytest.raises(ValueError):
        F.three_wire([[1.0, 1.1, 0.9, 1.2, 1.1, 1.0]])


def test_profile_book():
    from plugins.wanic_survey import SurveyPanel as SP
    rows = [(n, *(float(t) if t else None for t in rest)) for n, *rest in SP.B_PROFILE]
    r = F.profile(rows, 270.273)
    z = {s["name"]: s["rl"] for s in r["rows"]}
    assert abs(z["TP15"] - 272.159) < 1e-9 and abs(z["BM7"] - 273.596) < 1e-9
    assert abs(z["2+000"] - 271.08) < 6e-3 and abs(z["2+225"] - 272.83) < 6e-3
    assert abs(z["2+100"] - 272.131) < 1e-9       # the book prints 271.13, a slip: 273.141 − 1.01
    assert abs(r["sum_bs"] - 4.845) < 1e-9 and abs(r["sum_fs"] - 1.522) < 1e-9
    for bad in ([("A", None, None, None)], rows[:-1], rows[:1] + [("X", None, None, None)] + rows[1:]):
        with pytest.raises(ValueError):
            F.profile(bad, 0.0)


def test_the_level_book_tab():
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.level_book()
    assert "ผ่าน ✓" in p.b_out.toPlainText()
    p.b_tab.setItem(5, 0, QTableWidgetItem("1.2"))
    with pytest.raises(ValueError):              # a half-filled set-up is refused, not skipped
        p.level_book()
    p.b_mode.setCurrentIndex(1)
    p.level_book()
    assert "BM7: ค่าระดับ 273.596" in p.b_out.toPlainText() and "-4.0 มม." in p.b_out.toPlainText()
