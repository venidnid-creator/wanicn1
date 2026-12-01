# SPDX-License-Identifier: GPL-3.0-or-later
"""ผังบริเวณจากหมุดโฉนด (owner, 1 Dec): area in ไร่-งาน-วา, setbacks to every edge, the fence on the
pegs with its gate on the road, the site plan's tables."""
import math

import pytest

from core import wanic_building as B
from core import wanic_drawings as D
from core import wanic_fence as FE
from core import wanic_site as SI

E0, N0 = 700120.0, 1520040.0
PEGS = [("ส.1", E0, N0), ("ส.2", E0 + 52.0, N0 + 1.5), ("ส.3", E0 + 60.5, N0 - 14.0), ("ส.4", E0 + 3.5, N0 - 17.0)]


def _data(fence="steel", rot=3.0):
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4), dict(name="ห้องนั่งเล่น", x=4, y=0, w=5, d=4)]
    d["settings"]["fence"] = fence
    d["drawing_info"] = {"site_lot": {"pts": [[e, n] for _, e, n in PEGS], "names": [p[0] for p in PEGS],
                                      "origin": [E0 + 4.5, N0 - 15.0], "rot": rot, "road_edge": 3, "road_w": 6.0}}
    return d


def test_area_in_rai_ngan_wa():
    assert SI.rai_ngan_wa(1600 + 400 * 2 + 4 * 24.8) == (1, 2, 24.8)
    c = SI.checks(_data())
    assert c["lot_area"] == pytest.approx(899.125, abs=0.01)
    assert c["rng"] == (0, 2, 24.8)


def test_setback_to_every_edge_and_the_two_metre_rule():
    c = SI.checks(_data())
    assert c["inside"]
    d = [round(e["dist"], 2) for e in c["edges"]]
    assert len(d) == 4 and c["edges"][3]["road"]
    side = c["edges"][2]                                  # ส.3-ส.4: 1.94 m from the rear wall
    assert side["dist"] < 2.0 and not side["ok"]
    assert c["edges"][0]["ok"]


def test_survey_to_building_and_back():
    s = SI.site_of(_data())
    for p in s["pts"]:
        q = SI.to_survey(s, SI.to_building(s, p))
        assert q == pytest.approx(p)


def test_the_fence_follows_the_pegs_and_the_gate_is_on_the_road():
    d = _data()
    fc = FE.fence_of(d)
    lot = SI.lot_of(d)
    total = sum(math.dist(a, b) for a, b in fc["runs"]) + math.dist(*fc["gate_seg"])
    perim = sum(math.dist(lot[i], lot[(i + 1) % 4]) for i in range(4))
    assert total == pytest.approx(perim, abs=0.01)
    ga, gb = fc["gate_seg"]
    ra, rb = lot[3], lot[0]
    for g in (ga, gb):                                    # on the road edge
        assert SI._seg_dist(g, ra, rb)[0] < 1e-6
    assert FE.quantities(fc)["gate_w"] == pytest.approx(4.0)
    assert FE.members(d)                                   # the 3-D builds


def test_pegs_pasted_from_a_survey():
    t = "ส.1 700120.000 1520040.000\n700172,1520041.5\n\nหมุด ก  700180.5\t1520026"
    p = SI.parse_pegs(t)
    assert [x[0] for x in p] == ["ส.1", "หมุด 2", "หมุด ก"]
    assert p[1][1:] == (700172.0, 1520041.5)


def test_the_site_plan_draws_the_deed():
    d = _data()
    sheets = D.build_set(d, {"project": "t"}, ("A",))
    sh = next(s for s in sheets if s.title.startswith("ผังบริเวณ"))
    t = " ".join(sh.texts())
    assert "เนื้อที่ดิน 0 ไร่ 2 งาน 24.8 ตารางวา" in t
    assert "700,172.000" in t and "ส.4-ส.1 ถนน" in t
    assert "(น้อยกว่า 2.00)" in t


def test_without_pegs_the_old_site_plan():
    d = _data()
    d["drawing_info"] = {}
    assert SI.lot_of(d) is None and "gate_seg" not in (FE.fence_of(d) or {})
