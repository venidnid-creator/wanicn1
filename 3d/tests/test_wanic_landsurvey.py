# SPDX-License-Identifier: GPL-3.0-or-later
"""รังวัดที่ดิน: the worked forms and tables printed in the Department of Lands' regulations."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_landsurvey as D

V58, V59 = (1536888.854, 667264.690), (1537008.350, 667270.642)
V60, V61 = (1537073.125, 667176.287), (1536958.045, 667210.404)
CK = D.factors([V58, V59, V60, V61], 1.805, 47)


def dms(d, m, s):
    return d + m / 60 + s / 3600


def test_the_factors_and_the_pairs_page_22():
    assert CK["C"] == pytest.approx(.99999, abs=1.1e-5) and CK["K"] == pytest.approx(.99994, abs=6e-6)
    for a, b, grid, ground, meas, diff in ((V58, V59, 119.644, 119.651, 119.670, .019), (V60, V61, 120.031, 120.037, 120.068, .031)):
        r = D.check_pair(a, b, meas, CK["CK"])
        assert r["grid"] == pytest.approx(grid, abs=.0015) and r["ground"] == pytest.approx(ground, abs=.0015)
        assert r["diff"] == pytest.approx(diff, abs=.0015) and r["allow"] == pytest.approx(.040, abs=.0005) and r["passes"]
    assert not D.check_pair(V58, V59, 119.70, CK["CK"])["passes"]
    near = (V58[0] + 70, V58[1])
    assert not D.check_pair(V58, near, 70.004, CK["CK"])["passes"] and D.check_pair(V58, near, 70.004, CK["CK"], True)["passes"]
    assert not D.check_pair(V58, (V58[0] + 40, V58[1]), 40.002, CK["CK"], True)["passes"]


def test_the_ties_page_24():
    for st, bs, ang, dist, az, N, E in ((V59, V58, dms(4, 27, 47), 55.963, dms(187, 18, 52), 1536952.845, 667263.517),
                                        (V59, V58, dms(6, 44, 58), 38.463, dms(189, 36, 3), 1536970.428, 667264.227),
                                        (V59, V58, dms(41, 2, 39), 51.513, dms(223, 53, 44), 1536971.232, 667234.928),
                                        (V61, V60, dms(117, 2, 30), 24.049, dms(100, 31, 42), 1536953.651, 667234.047)):
        t = D.tie(st, bs, ang, dist, CK["CK"])
        assert t["az"] == pytest.approx(az, abs=1.5 / 3600)
        assert (t["N"], t["E"]) == pytest.approx((N, E), abs=.0021)


def test_the_area_page_27():
    ring = [(1536971.232, 667234.928), (1536970.599, 667234.896), (1536953.651, 667234.047), (1536953.356, 667244.842),
            (1536953.137, 667252.839), (1536952.845, 667263.517), (1536970.428, 667264.227), (1536970.727, 667253.314),
            (1536970.947, 667245.317)]
    r = D.area([(str(i), *p) for i, p in enumerate(ring)], CK["CK"])
    assert r["double"] == pytest.approx(1034.551, abs=.01) and r["grid"] == pytest.approx(517.275, abs=.01)
    assert r["ground"] / 4 - 100 == pytest.approx(29.33, abs=.01) and r["text"].startswith("0 ไร่ 1 งาน 29.3")
    assert r["rows"][1][5] == pytest.approx(-22616579.645, abs=1) and r["rows"][-1][1] == pytest.approx(.285)
    back = D.area([(str(i), *p) for i, p in enumerate(ring[::-1])], CK["CK"])
    assert back["grid"] == pytest.approx(r["grid"])


def shots(*pts, pdop=2.0, rms=.6, fixed=True, sec=60):
    return [{"N": n, "E": e, "pdop": pdop, "rms": rms, "fixed": fixed, "sec": sec} for n, e in pts]


def test_the_limits_of_2562():
    N, E = V58
    ok = D.check_peg("V2410958", shots(V58, (N + .03, E), (N, E + .02)))
    assert ok["passes"] and ok["N"] == pytest.approx(N + .01) and ok["named"] and D.good_name("CHK02001")
    bad = D.check_peg("A1", shots(V58, (N + .03, E + .03), pdop=5.1, rms=3.1, fixed=False, sec=59))
    assert len(bad["why"]) == 6 and not bad["named"]
    assert D.check_known(V58, (N, E + .04))["passes"] and not D.check_known(V58, (N, E + .041))["passes"]
    # the note's own examples: 100 m 5 cm, 200 m 6 cm, 400 m 8 cm; the larger of the two surveys' allowances
    assert [round(D.peg_allowance(x) * 100, 6) for x in (0, 100, 200, 400)] == [4, 5, 6, 8]
    assert D.check_old(V58, (N + .07, E), 0, 400)["passes"] and not D.check_old(V58, (N + .07, E), 100, 200)["passes"]
    assert D.tie_faults(100, 119) == [] and len(D.tie_faults(120, 119)) == 1 and len(D.tie_faults(201, 119)) == 2
    assert D.project_name(3, 12, 2560, 111) == "601203-0111"
    assert D.check_line(1999, 20) == [] and len(D.check_line(2001, 21)) == 2
    assert D.check_uav_plan(7, 80, 70) == [] and len(D.check_uav_plan(7.1, 79, 69)) == 3
    with pytest.raises(ValueError):
        D.factors([(1000, 1000)], 0, 47)


def test_the_tables_at_the_end_of_2566():
    for d, e in ((10, .043), (20, .054), (30, .063), (40, .072), (50, .080), (100, .115), (150, .146), (200, .175), (250, .203), (300, .229)):
        assert D.side_allowance(d) == pytest.approx(e, abs=.00101)
    for a, e in ((10, .1), (20, .1), (30, .2), (40, .2), (50, .3), (100, .4), (150, .6), (200, .7), (250, .8), (300, .9)):
        assert D.area_allowance(a * 4) / 4 == pytest.approx(e, abs=.0501)
    assert D.official_area(400 * 4 + .2) == "1 ไร่ 0 งาน 0.1 ตารางวา" and D.official_area(1599.9) == "1 ไร่ 0 งาน 0.0 ตารางวา"


def test_the_tab(tmp_path):
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.d_deed.setText("0-1-29.3")
    html = p.dol()
    assert "ผ่านเกณฑ์ทุกข้อ" in html and "1,536,952.84" in html and "0 ไร่ 1 งาน 29." in html and "เนื้อที่เดิมถูกต้อง" in html
    f = tmp_path / "a.pdf"
    p.save_dol(str(f))
    assert f.stat().st_size > 5000
    p.d_parts.setText("แยก 1 = 200.15; แยก 2 = 150.40; คงเหลือ = 166.78")
    assert "ผ่านเกณฑ์ทุกข้อ" in p.dol() and "คงเหลือ" in p.dol()
    p.d_parts.setText("แยก 1 = 200; คงเหลือ = 200")
    assert "ไม่เท่าแปลงรวม" in p.dol()
    # a peg moved by 9 cm from its old place, a tie longer than its baseline, a side measured wrong
    for c, v in ((5, "1536952.935"), (6, "667263.517"), (7, "150")):
        p.d_ties.item(0, c).setText(v)
    p.d_ties.item(3, 4).setText("130")
    p.d_ring.item(0, 3).setText("17.90")
    p.d_chk.setText("V2410958, 1536888.854, 667264.790")
    html = p.dol()
    assert all(x in html for x in ("พิกัดต่างจากเดิมเกินเกณฑ์", "ยาวกว่าเส้นฐาน", "ระยะรอบแปลงเกินเกณฑ์", "เครื่องรับคลาดเคลื่อน"))
    p.dol_clear()
    with pytest.raises(ValueError):
        p.dol()


def test_the_larger_scale_sheets():
    from core import wanic_mapping as M
    a = M.from_land_sheet("4936II9400")
    e, n = a["E"], a["N"]
    assert M.land_part(e + 1, n + 1999, 1000) == 1 and M.land_part(e + 1999, n + 1, 1000) == 16
    assert M.land_part(e + 1, n + 1, 2000) == 3 and M.land_part(e + 1999, n + 1, 500) == 64
    for scale, k in ((2000, 3), (1000, 11), (500, 37)):
        r = M.from_land_sheet(f"4936 II 9400-{k} (1:{scale})")
        assert M.land_part(r["E"] + 5, r["N"] + 5, scale) == k == M.land_part(r["E"], r["N"], scale)
    for bad in ("4936II9400-17 (1:1000)", "4936II9400-1 (1:4000)"):
        with pytest.raises(ValueError):
            M.from_land_sheet(bad)


def test_a_division_adds_up_to_the_whole():
    r = D.divide(400, [("a", 133.333), ("b", 133.333), ("c", 133.334)])          # 33.3 + 33.3 + 33.3 is a tenth short
    assert r["gap"] == 1 and r["passes"] and r["sum"] == pytest.approx(400) and sorted(round(x[2], 1) for x in r["rows"]) == [133.2, 133.2, 133.6]
    r = D.divide(400, [("a", 100.2), ("b", 100.2), ("c", 199.6)])                # 25.1 + 25.1 + 49.9 is a tenth over
    assert r["gap"] == -1 and r["passes"] and r["sum"] == pytest.approx(400)
    assert not D.divide(400, [("a", 200), ("b", 190)])["passes"]
    with pytest.raises(ValueError):
        D.divide(400, [("a", 0), ("b", 400)])


def test_post_processing_occupations():
    """RTK ภาคผนวก ข ข้อ ๒ (๖) as replaced by (ฉบับที่ ๒) 2566 ข้อ ๖: no communication signal — at least 20 minutes,
    twice; peg names of six trailing digits allowed (ข้อ ๓)."""
    from core import wanic_landsurvey as LS
    shot = {"N": 1000.0, "E": 500.0, "pdop": 2.0, "rms": 1.0, "fixed": True, "sec": 1200}
    assert not LS.check_peg("V0800001", [dict(shot, sec=600), shot], post=True)["passes"]      # 10 min: no longer enough
    assert LS.good_name("V08000001") and LS.good_name("V0800001") and not LS.good_name("V080000012")
    assert LS.check_peg("V0800001", [shot, dict(shot, N=1000.01)], post=True)["passes"]
    r = LS.check_peg("V0800001", [dict(shot, sec=300), shot], post=True)
    assert not r["passes"] and any("20 นาที" in w for w in r["why"])
    assert not LS.check_peg("V0800001", [shot, shot])["passes"]           # on the network: three times


def test_the_dol_catalogue_and_its_status():
    """Owner 2 Jan «รวบรวมข้อมูล ใส่เข้าไปในโปรแกรม» + the rule: repealed → the new one only; amended → both."""
    from core import wanic_landsurvey as LS
    from core import wanic_survey_std as SS
    titles = [t for _k, t, _s, _n, _u in LS.DOL_CATALOG]
    assert len(titles) >= 19 and all(u.startswith(("https://www.dol.go.th/", "https://ratchakitcha.soc.go.th/")) for *_x, u in LS.DOL_CATALOG)
    repealed = [t for _k, t, st, _n, _u in LS.DOL_CATALOG if st.startswith("ยกเลิก")]
    assert len(repealed) == 1 and "๒๕๕๘" in repealed[0]                   # RTK Network 2558, by RTK 2562 ข้อ ๓
    assert LS.RTK in LS.in_force() and LS.DEED in LS.in_force() and LS.DETAIL in LS.in_force()
    page = SS.html()
    assert "กฎหมายและระเบียบการรังวัดของกรมที่ดินทั้งหมด" in page and "ยกเลิกแล้ว" in page and LS.DOL_MAP_PAGE in page
