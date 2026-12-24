# SPDX-License-Identifier: GPL-3.0-or-later
"""หมุดดาวเทียม: the tables and worked forms of the Department of Lands' regulation of 2553."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_landsurvey as D
from core import wanic_satpeg as P


def deg(d, m, s):
    return d + m / 60 + s / 3600


def test_the_form_75_on_page_39():
    pegs = [("a", 939241.056, 568222.840, None, None), ("b", 939394.144, 568154.859, None, None), ("c", 939539.292, 568047.634, None, None)]
    F = D.factors([p[1:3] for p in pegs], 72, 47, "Indian 1975")
    assert F["C"] == pytest.approx(.999988804, abs=3e-7) and F["K"] == pytest.approx(.999657450, abs=3e-8)
    t = P.triangle(pegs, F["CK"], 100)
    for r, az, dist, ang in zip(t, (deg(336, 3, 20), deg(323, 32, 44), deg(149, 34, 1)), (167.563, 180.522, 346.015),
                                (deg(6, 29, 19), deg(167, 29, 24), deg(6, 1, 17))):
        assert r["az"] == pytest.approx(az, abs=1.5 / 3600) and r["angle"] == pytest.approx(ang, abs=1.5 / 3600)
        assert r["ground"] == pytest.approx(dist, abs=.0015) and not r["why"]
    assert [len(r["why"]) for r in P.triangle(pegs, F["CK"], 200)] == [1, 1, 0]
    a = t[0]
    bad = [("a", *pegs[0][1:3], a["angle"] + 31 / 3600, a["ground"] * 1.00021), *pegs[1:]]
    assert len(P.triangle(bad, F["CK"], 100)[0]["why"]) == 2
    ok = [("a", *pegs[0][1:3], a["angle"] - 29 / 3600, a["ground"] * 1.00019), *pegs[1:]]
    assert not P.triangle(ok, F["CK"], 100)[0]["why"]


def test_the_form_78_on_page_44_and_the_two_sessions():
    a, b = (2024057.473, 321893.955), (2024309.835, 321808.105)
    r = P.check_azimuth((a, b), (a, b))
    assert r["first"] == pytest.approx(deg(341, 12, 45), abs=.5 / 3600) and r["passes"]
    far = P.check_azimuth((a, b), (a, (b[0], b[1] + .03)))
    assert 20 < far["sec"] < 25 and not far["passes"]
    n = P.check_azimuth(((0, 0), (1000, -.02)), ((0, 0), (1000, .02)))          # either side of north
    assert n["sec"] == pytest.approx(8.25, abs=.01) and min(n["mean"], 360 - n["mean"]) < 1e-9


def test_the_times_and_limits_of_annex_4():
    assert [P.least_minutes("rapid_net", k, f) for f in (1, 2) for k in (5, 5.1, 10, 10.1)] == [20, 30, 30, None, 10, 20, 20, None]
    assert P.least_minutes("static", 40, 2) == 60 and P.least_minutes("rapid_one", 10, 2) == 20 and P.least_minutes("azimuth", 1, 2) == 40
    assert P.receiver_error("static", 5) == pytest.approx(.010) and P.receiver_error("rtk_one", 5) == pytest.approx(.015)
    good = dict(freq=2, sats=5, mask=15, rate=1, minutes=60, gdop=8, times=2, gap=60, ctrl_h=3, ctrl_v=4, lines=3, sd=.03, res_h=.1, res_v=.1)
    worse = dict(freq=0, sats=4, mask=14, rate=16, minutes=2, gdop=8.1, times=1, gap=59, ctrl_h=2, ctrl_v=3, lines=2, sd=.051, res_h=.11, res_v=.16)
    for m in P.METHODS:
        assert all(x[3] for x in P.check_session(m, 4, good)), m
        assert not any(x[3] for x in P.check_session(m, 4, worse, False)), m
    assert len(P.check_session("static", 4, good)) == 13 and P.check_session("rtk_one", 4, good, False)[-1][3] is False


def test_base_and_loop():
    for name, lim in (("D20674/1", .05), ("D20674", .10), ("D50053", .12), ("E020001", .15)):
        assert P.check_base(name, (0, 0), (0, lim))["passes"] and not P.check_base(name, (0, 0), (0, lim + .001))["passes"]
    with pytest.raises(ValueError):
        P.check_base("A1", (0, 0), (0, 0))
    assert P.check_base("A1", (0, 0), (0, .11), "rapid")["passes"]
    assert P.loop([(1000, 0, 0), (0, 1000, 0), (-1000, -1000, .034)])["passes"]
    assert not P.loop([(1000, 0, 0), (0, 1000, 0), (-1000, -1000, .035)])["passes"]


def test_the_codes_of_annex_2():
    for code, kind, province in (("D00091", "static", ""), ("D01324", "static", ""), ("D02293", "static", ""), ("D03324", "static", ""),
                                 ("D05020", "static", ""), ("D10053", "static", ""), ("D50053", "rapid", ""), ("T5900001", "rapid", "สระบุรี"),
                                 ("V0800001", "rtk", "ชลบุรี"), ("E020001", "rtk", "กาญจนบุรี"), ("200447", "static", ""),
                                 ("D11145/1", "witness", ""), ("e224614", "rtk", "นครศรีธรรมราช"), ("CHK02001", "rtk", "กาญจนบุรี")):
        r = P.decode(code)
        assert (r["kind"], r["province"]) == (kind, province), code
    assert not any(P.decode(c) for c in ("O020001", "D020001", "I020001", "E760001", "E800001", "V080001", "D1005", "E020001/1", "D11145/12", ""))
    assert len(P.PROVINCES) == 78 and P.PROVINCES[75] == "พะเยา" and P.PROVINCES[60] == "สุพรรณบุรี" and P.PROVINCES[34] == "พระนคร"


def test_the_tab(tmp_path):
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    html = p.peg()
    assert "ผ่านเกณฑ์ทุกข้อ" in html and "สระบุรี" in html and "336°03′" in html
    f = tmp_path / "a.pdf"
    p.save_peg(str(f))
    assert f.stat().st_size > 5000
    p.pg_work["pegs"].setValue(80)
    p.pg_work["km"].setValue(17.6)
    p.pg_old.item(0, 2).setText("182 15 05")
    html = p.peg()
    assert "11 วันทำการ" in html and "ห้ามใช้เป็นหมุดออก" in html
    p.pg_method.setCurrentIndex(3)
    assert not p.pg_val["lines"].isEnabled() and p.pg_fixed.isEnabled()
    p.pg_fixed.setCurrentIndex(1)
    p.pg_use.setCurrentIndex(3)
    p.pg_base.item(0, 4).setText("938252.800")
    html = p.peg()
    assert all(x in html for x in ("ไม่ใช่ Fixed (", "น้อยกว่า 200 ม.", "ต่างจากค่าที่ทราบ"))
    p.peg_clear()
    assert "การรับสัญญาณ" in p.peg()
    from core import wanic_survey_std as STD
    assert "ปริมาณงานขั้นต่ำ" in STD.html() and "เส้นโครงงานหมุดหลักฐานแผนที่หลัก" in STD.html()
    assert "หมุดหลักฐานแผนที่โดยระบบดาวเทียม" in STD.html()


def test_the_rules_of_2547():
    assert P.check_old_pegs(359.999, .007, 1000, 1000.1)["passes"]                # 28.8″ across north, 1:10,000
    assert not P.check_old_pegs(10, 10 + 31 / 3600, 1000, 1000)["passes"] and not P.check_old_pegs(10, 10, 1000, 1000.11)["passes"]
    r = P.probable_error([10, 10 + 6 / 3600, 10 + 3 / 3600])                      # Σv² = 18, n(n−1) = 6
    assert r["mean"] == pytest.approx(10 + 3 / 3600) and r["pe"] == pytest.approx(.6745 * 3 ** .5, abs=1e-6)
    star = [100 + (k % 2) * 2 / 3600 for k in range(16)]
    assert not P.check_astro("star", star)["why"] and len(P.check_astro("star", star[:15])["why"]) == 1
    sun = [100, 100 + 4 / 3600, 100 + 8 / 3600]
    assert not P.check_astro("sun", sun, [x + 60 / 3600 for x in sun])["why"]
    assert len(P.check_astro("sun", sun, [x + 61 / 3600 for x in sun])["why"]) == 1
    assert P.working_days({"rtk": 6, "static": 3, "pegs": 8, "km": 3.2})["total"] == pytest.approx(5.5)
    assert P.working_days({"rtk": 6, "static": 3, "pegs": 8, "km": 3.2}, 2)["days"] == 3
    from core import wanic_survey_std as STD
    c = STD.TRAVERSE_CLASSES
    t = {"angular_misclosure_sec": 49.0, "ratio": 10000.0}
    assert STD.check_traverse(t, 25, c["dol_main"])["passes"] and not STD.check_traverse({**t, "ratio": 9999}, 25, c["dol_main"])["passes"]
    assert not STD.check_traverse({**t, "angular_misclosure_sec": 51}, 25, c["dol_main"])["passes"]
    assert "ภาคของทิศ" in STD.check_traverse(t, 31, c["dol_minor"])["notes"][-1]
