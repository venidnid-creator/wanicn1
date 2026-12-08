# SPDX-License-Identifier: GPL-3.0-or-later
"""บันได คสล. — straight / L / two-flight."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import wanic_building as B  # noqa: E402
from core import wanic_calc as C  # noqa: E402
from core import wanic_rc as R  # noqa: E402
from core import wanic_stair as ST  # noqa: E402


def _house(typ="U", **kw):
    d = B.default_data()
    R.apply_grid(d, [4.9, 4.9], [4.9, 2.0], 2)
    d["floors"][0].setdefault("stairs", []).append(dict({"id": "s1", "x": 7.35, "y": 2.45, "dir": 1,
                                                          "type": typ, "turn": "left"}, **kw))
    return d


@pytest.mark.parametrize("typ,nf,nl", [("straight", 1, 0), ("L", 2, 1), ("U", 2, 1)])
def test_layout(typ, nf, nl):
    s = B.settings_of(B.default_data())
    lay = B.stair_layout({"x": 5, "y": 5, "dir": 0, "type": typ}, s)
    assert len(lay["flights"]) == nf and len(lay["landings"]) == nl
    assert sum(f["n"] for f in lay["flights"]) == lay["n"]
    xs = [q[0] for q in lay["rect"]]
    ys = [q[1] for q in lay["rect"]]
    assert abs((min(xs) + max(xs)) / 2 - 5) < 1e-9 and abs((min(ys) + max(ys)) / 2 - 5) < 1e-9
    if nl:
        assert abs(lay["landings"][0]["z"] - lay["flights"][1]["z0"]) < 1e-9


def test_turn_side():
    s = B.settings_of(B.default_data())
    left = B.stair_layout({"x": 0, "y": 0, "dir": 0, "type": "L", "turn": "left"}, s)
    right = B.stair_layout({"x": 0, "y": 0, "dir": 0, "type": "L", "turn": "right"}, s)
    assert left["flights"][1]["d"] == (0.0, 1.0) and right["flights"][1]["d"] == (0.0, -1.0)
    u = B.stair_layout({"x": 0, "y": 0, "dir": 0, "type": "U"}, s)
    assert u["flights"][1]["d"][0] == -1.0
    # owner 8 Dec (picture 2): the upper flight starts at the landing's edge and sits on it — its concrete
    # from the landing's soffit up to the floor above, never lifted over its wood treads
    f1, f2 = u["flights"]
    assert abs(f2["p0"][0] - (f1["p0"][0] + f1["L"])) < 1e-9
    tl = B.landing_t(u, float(s["stair_t"]))
    zs = []
    for g in B.stair_members({"x": 0, "y": 0, "dir": 0, "type": "U"}, s, 0.0)[:2]:
        z = [v.position[2] if not callable(getattr(v.position, "z", None)) else v.position.z()
             for v in g.mesh.vertices]
        zs.append((min(z), max(z)))
    assert abs(zs[0][0]) < 1e-6 and abs(zs[0][1] - u["landings"][0]["z"]) < 1e-3
    assert abs(zs[1][0] - (u["landings"][0]["z"] - tl)) < 2e-3 and abs(zs[1][1] - u["H"]) < 2e-3


def test_plan_model_and_boq():
    s = B.settings_of(B.default_data())
    pl = B.stair_plan({"x": 0, "y": 0, "dir": 1, "type": "U"}, s)
    assert len(pl["polys"]) == 3 and len(pl["walk"]) == 4 and len(pl["treads"]) == 17 - 2
    from core import wanic_quantities as Q
    vols = {}
    for typ in ("straight", "U"):
        d = _house(typ)
        g = B.stair_members(d["floors"][0]["stairs"][0], B.settings_of(d), 0.0)
        # flights + landing + คานรับบันไดขั้นแรก (+ คานชานพัก and its 2 posts)
        assert len(g) == (2 if typ == "straight" else 7)
        assert any("คานรับบันไดขั้นแรก" in x.name for x in g)
        vols[typ] = sum(ln["net"] for ln in Q.compute(d)["lines"]
                        if ln["group"] == "stair" and ln["unit"] == "ลบ.ม.")
    assert vols["U"] > vols["straight"] > 0          # the landing adds concrete


def test_design_and_checks():
    d = _house("U")
    dz = ST.designs(d)[0]
    assert dz["geo"][0][3] and len(dz["flights"]) == 2 and dz["beam"]
    assert dz["wu_inc"] > dz["wu_land"]
    # a riser over 20 cm fails the law check
    d2 = _house("straight")
    d2["settings"]["riser_max"] = 0.25
    d2["settings"]["floor_h"] = 2.0
    dz2 = ST.designs(d2)[0]
    assert not dz2["members"][0].ok or dz2["layout"]["R"] <= 0.20


def test_suggest_makes_it_pass():
    d = _house("straight")
    stp = d["floors"][0]["stairs"][0]
    b_ = C.basis(d)
    s = B.settings_of(d)
    assert not all(m.ok for m in ST.design(stp, s, b_)["members"])
    ch, _beam, tips = ST.suggest(stp, s, b_)
    assert ch and tips
    assert all(m.ok for m in ST.design(dict(stp, **ch), s, b_)["members"])
    done = ST.apply_all(d)
    assert done and all(m.ok for dz in ST.designs(d) for m in dz["members"])


def test_in_the_calculation_and_advice():
    from core import wanic_advice as AD
    d = _house("straight")
    res = C.analyse(d)
    st = [m for m in res["members"] if m.group == "stair"]
    assert st and res["stairs"]
    bad = next(m for m in st if not m.ok)
    tips = AD.advice_by_member(res, d)
    assert bad.name in tips
    fix = AD.member_fix(res, d, bad)
    assert fix["target"] == "stair" and fix["changes"]
    from core.wanic_fix_view import apply
    apply(d, fix, {k: v for k, v in fix["changes"].items()})
    assert all(m.ok for m in C.analyse(d)["members"] if m.group == "stair")


def test_railing_inset_and_joined():
    """ค1: the balusters stand 5 cm in from the stair's edge, and the rail is
    one continuous line (every piece starts where the last ended), ending
    on the opening's corner upstairs."""
    import math
    s = B.settings_of(B.default_data())
    for typ in ("straight", "U", "L"):
        st = {"x": 5.0, "y": 5.0, "dir": 1, "type": typ, "w": 1.0}
        r = B.stair_railing(st, s)
        lay = B.stair_layout(st, s)
        f = lay["flights"][0]
        (x, y), (dx, dy) = f["p0"], f["d"]
        nx, ny = dy, -dx
        bal = r["posts"][1]                               # the first tread's baluster
        off = abs((bal[0][0] - x) * nx + (bal[0][1] - y) * ny)
        assert abs(off - (0.5 - B.RAIL_INSET)) < 1e-6, (typ, off)
        well = r["rails"][:r["well"]]
        for (a, b), (c, _d) in zip(well, well[1:]):
            assert math.dist(b, c) < 1e-6, typ              # no gap between the rail's pieces


def test_every_storey_reaches_the_next_and_rails_both_sides_10cm_in():
    """owner 30 Nov: a 4-storey house with one stair gets a stair on every storey; rails on both
    sides, the balusters 10 cm in from the concrete edge; SB1 never doubles a floor beam."""
    import copy as _c
    from core import wanic_building as B
    d = B.default_data()
    rooms = [dict(id="r1", name="บันได", x=0, y=0, w=4, d=5), dict(id="r2", name="ห้อง", x=4, y=0, w=5, d=5)]
    d["floors"] = [dict(_c.deepcopy(d["floors"][0]), rooms=_c.deepcopy(rooms), stairs=[]) for _ in range(4)]
    d["floors"][0]["stairs"] = [{"id": "s1", "x": 1.6, "y": 2.4, "type": "U"}]
    E = B.elements(d)
    assert [e["floor"] for e in E["stairs"]] == [0, 1, 2] and sorted(B.holes_by_floor(E)) == [1, 2, 3]
    assert B.RAIL_INSET == 0.10
    st = {"id": "s2", "x": 0.6, "y": 2.5, "type": "straight"}
    rl = B.stair_railing(st, d["settings"], bounds=(0, 0, 9, 5))
    assert len(rl["rails"]) >= 3                     # the open side, then the other side too
    cols = B.stair_cols(E, 0)
    sb1 = [b for b in B.stair_beams(st, d["settings"], 0.0, cols) if b["mark"] == "SB1"]
    f0 = B.stair_layout(st, d["settings"])["flights"][0]
    on = B._on_beam(sb1[0]["p0"][:2], sb1[0]["p1"][:2], 0.15, cols.beams) if sb1 else True
    assert (not sb1) or not on
    assert f0["n"] > 0


def test_the_way_onto_the_next_flight_is_open_and_the_bathroom_set_clears_its_door():
    """owner 30 Nov: the guard rail round the opening blocked the way up — open in front of the
    next stair's foot; the bathroom's fittings out of the door's way."""
    import copy as _c
    from core import wanic_building as B
    from core import wanic_catalog as CAT
    d = B.default_data()
    rooms = [dict(id="r1", name="ห้อง", x=0, y=0, w=5, d=5), dict(id="r2", name="ห้อง", x=5, y=0, w=4, d=5)]
    d["floors"] = [dict(_c.deepcopy(d["floors"][0]), rooms=_c.deepcopy(rooms), stairs=[]) for _ in range(3)]
    d["floors"][0]["stairs"] = [{"id": "s1", "x": 3.9, "y": 2.6, "type": "U"}]
    E = B.elements(d)
    s = d["settings"]
    st = E["stairs"][0]["st"]
    full = B.well_railing(st, s, B.building_outline(E))
    opened = B.well_railing(st, s, B.building_outline(E), B.next_stairs_of(E, 1))
    assert sum(math.dist(a, b) for a, b in opened) < sum(math.dist(a, b) for a, b in full) - 0.5
    for c, x, y, _dr in CAT.bathroom_layout(2.4, 2.4, ops=[("door", 1.2, 2.4, 0.7)]):
        assert not (abs(x - 1.2) < 0.45 and y > 2.4 - 0.85), c
