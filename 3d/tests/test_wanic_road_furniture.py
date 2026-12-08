# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""DR (ทถ-5) and TS (ทถ-3) sheets drawn from the road."""
import math

import pytest

from core import wanic_drawings as D
from core import wanic_road as R
from core import wanic_road_furniture as RF
from core import wanic_road_sheets as RS
from core.road import alignment as A

E0, N0 = 700000.0, 1400000.0


def _road():
    stakes = [R.PiStake("1", E0, N0, "POT"), R.PiStake("2", E0 + 120, N0 + 600, "PI", radius=120.0),
              R.PiStake("3", E0 - 60, N0 + 1300, "PI", radius=400.0),
              R.PiStake("4", E0 + 40, N0 + 2100, "POT")]
    al = R.alignment_from_pis(stakes, step=2.0)
    rows, num = [], 1
    for st in A.stations(al.axis, 25.0):
        for o in range(-20, 21, 4):
            x, y = st.offset_point(o)
            rows.append(f"{num},{x:.3f},{y:.3f},{95.0 + 4.0 * math.sin(st.s / 100.0) + 0.04 * o:.3f},N")
            num += 1
    shots = R.parse_points("\n".join(rows))
    tin = R.build_tin(shots)
    return R.analyse(shots, al.axis, R.auto_pvis(tin, al.axis), R.Settings(), tin, al.curves), shots


def test_standard_tables_as_the_drawings():
    assert RF.PIPE_T1[600] == (75, 40, 28, 15, 32) and RF.PIPE_T2[1000] == (4.2, 3.2, 65000)
    assert RF.HEADWALL[60][2:4] == (195, 195) and RF.UDRAIN["ข-50"][:4] == (50, 50, 10, 15)
    assert RF.guide_spacing(120) == (7, 13, 21, 42) and RF.guide_spacing(800) == (15, 27, 45, 60)
    assert RF.rail_spacing(120) == 4.0 and RF.rail_spacing(30) == 3.0 and RF.rail_spacing(10) == 2.0
    assert RF.no_pass_distance(60) == 180
    q, v = RF.pipe_capacity(0.60, 0.005)
    assert q == pytest.approx(0.434, abs=0.002) and v == pytest.approx(1.54, abs=0.01)


def test_culverts_at_the_low_points_with_cover():
    an, _ = _road()
    cs = RF.find_culverts(an, {"pipe_d": 0.60})
    assert cs, "the ground's dips get culverts"
    for c in cs:
        assert c.cover >= RF.COVER_MIN - 1e-6                 # lowered into the ground if need be
        assert c.length == int(c.length) and c.length >= an.settings.width + 2 * an.settings.shoulder
        assert c.pipes == c.length * c.rows
    given = RF.find_culverts(an, {"culverts": [(500.0, 1.0, 2)]})
    assert len(given) == 1 and given[0].d == 1.0 and given[0].rows == 2


def test_signs_guide_posts_and_guard_rail_from_the_curves():
    an, _ = _road()
    fu = RF.Furniture(an, {"signs": {"speed": 60}})
    assert any(it[2] == "km" for it in fu.items) and sum(it[2] == "น-1" for it in fu.items) == 2
    assert sum(it[2] == "warn" for it in fu.items) == 4              # two curves, both ways
    assert len(fu.rail) == 1 and len(fu.guide) == 1                    # R 120 rail, R 400 posts
    m = fu.markings()
    assert m["centre"] and m["area"] == pytest.approx((m["edge"] + m["solid"] + m["broken"]) * 0.10)
    an.settings.width = 5.0
    assert not RF.Furniture(an).markings()["centre"]                   # 5 m or less: no centre line


def test_dr_and_ts_sheets_in_the_set():
    an, shots = _analysis = _road()
    S = RS.build_road_set(an, {"drain": {"u_type": "ข-50", "u_length": 400.0}, "signs": {"speed": 60}},
                          shots, ("DR", "TS"))
    # จ38 (the owner): no drainage pipes in the road set, even when asked — signs only
    assert [s.code for s in S] == ["TS-01", "TS-02"]
    assert all(RS.PERMISSION in s.texts() for s in S)                 # จ37: on every sheet
    S = RF.dr_sheets(an, {"drain": {"u_type": "ข-50", "u_length": 400.0}}) + S   # still there on its own
    t = " ".join(x for s in S for x in s.texts())
    for word in ("ทถ-5-101", "ทถ-5-103", "ทถ-5-301", "Manning", "ทถ-3-112", "GUARD RAIL", "หลักกิโลเมตร",
                 "THERMOPLASTIC", "ตารางท่อลอด"):
        assert word in t, word
    for sh in S:
        for it in sh.items:
            pts = [it[1][:2], it[1][2:]] if it[0] == "line" else it[1] if it[0] in ("poly", "fill") else []
            for x, y in pts:
                assert -1 <= x <= D.PAPER[0] + 1 and -1 <= y <= D.PAPER[1] + 1, sh.code


def test_one_start_two_ends_along_the_pins_and_the_sloped_shoulder():
    """Owner, 7 Dec: «เริ่มจากจุดวงกลม … เริ่มต้น 1 จุด และสิ้นสุด 2 จุด ไล่ไปตามเส้นทางเดิม … เพิ่มค่าพิกัดได้
    ให้อ้างอิงจากหมุดเดิม» and «ไหล่ทางให้มีสโลบ ตามมาตรฐาน»."""
    from core import wanic_road_finished as FN
    rows, num = [], 1
    cl = [(E0 + 0.0, N0 + 20.0 * k) for k in range(16)]                      # the main line, north 300 m
    cl += [(E0 + 13.0 + 18.0 * k, N0 + 150.0 + 6.0 * k) for k in range(0, 9)]  # a branch leaving between two pins
    for x, y in cl:
        rows.append(f"P{num},{x:.3f},{y:.3f},{100.0 + 0.01 * (y - N0):.3f},CL")
        num += 1
    for gx in range(-40, 200, 10):
        for gy in range(-20, 320, 10):
            rows.append(f"G{num},{E0 + gx:.3f},{N0 + gy:.3f},{99.6 + 0.01 * gy:.3f},N")
            num += 1
    shots = R.parse_points("\n".join(rows))
    net = R.road_network(shots)
    assert len(net.branches) == 1 and len(net.ends) == 2
    assert net.start == pytest.approx((E0, N0)) and net.main[-1] == pytest.approx((E0, N0 + 300.0))
    assert net.branches[0][-1] == pytest.approx(cl[-1])
    # it left between P8 (N 140) and P9 (N 160): a pin added on the main line, square to the branch
    assert net.added and net.added[0][0].startswith("J1 (P8–P9)")
    q = net.added[0][1]
    assert q[0] == pytest.approx(E0) and 140.0 < q[1] - N0 < 160.0 and net.branches[0][0] == q
    assert net.junctions[0][1] == pytest.approx(q[1] - N0, abs=1e-3)
    # a stray shot beside the road is not an end
    stray = shots + [R.Shot("X", E0 + 2.5, N0 + 60.0, 100.0, "CL")]
    assert len(R.road_network(stray).branches) == 1
    # the sloped edge: asphalt layers widen downwards at the embankment slope; a concrete slab is square with a shoulder wedge
    tin = R.build_tin(shots)
    st = R.Settings()
    an = R.analyse(shots, net.main, R.auto_pvis(tin, net.main), st, tin)
    sec = an.sections[3]
    polys = R.layer_polygons(sec.design, st.template(), st.pavement_layers())
    top_w = polys[0][1][len(polys[0][1]) // 2 - 1][0] - polys[0][1][0][0]
    low = polys[-1][1]
    bot_w = low[len(low) // 2][0] - low[-1][0]
    hv = st.template().fill_hv                         # the embankment's own side slope
    assert bot_w == pytest.approx(top_w + 2 * hv * st.structure, abs=1e-6)
    q0 = an.layer_quantities()
    assert q0[1][2] > q0[0][2]                         # the lower layer's mean width is wider
    st.pavement = "drr-rc"
    an = R.analyse(shots, net.main, R.auto_pvis(tin, net.main), st, tin)
    fr = FN.FinishedRoad(an)
    assert fr.shoulder_slope and any(n.startswith(f"ไหล่ทางหินคลุก ลาดข้าง 1:{hv:g}") for _l, n, _t, _c in fr.parts)
    assert any(d.startswith("ไหล่ทางหินคลุก") for _c, d, _q, _u, _n in fr.quantities())
