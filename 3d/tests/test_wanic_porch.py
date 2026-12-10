# SPDX-License-Identifier: GPL-3.0-or-later
"""ห้องหน้าบ้าน (owner, 30 Nov): open on its 3 outer sides, entry steps worked out from the floor's
height, handrails and a guard rail — in the 3-D, the BOQ and the plan."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B
from core import wanic_porch as PO
from core import wanic_quantities as Q


def _house():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r3", name="ห้องนอน", x=0, y=2.4, w=4.8, d=4.8),
                               dict(id="r4", name="ห้องหน้าบ้าน", x=0, y=0, w=4.8, d=2.4)]
    return d


def test_open_sides_steps_and_rails():
    d = _house()
    E = B.elements(d)
    porch_walls = [w for w in E["walls"] if w["floor"] == 0 and w["exterior"] and max(w["p0"][1], w["p1"][1]) <= 2.4
                   and not (w["p0"][1] == w["p1"][1] == 2.4)]
    assert not porch_walls                                   # no wall on its open sides
    p = PO.porch_of(d)[0]
    lift = B.floor_lift(d["settings"])
    st = p["steps"]
    assert len(p["open"]) == 3 and st["n"] * st["R"] == lift and st["R"] <= PO.RISER_MAX + 1e-9
    assert st["edge"][2] == (0.0, -1.0)                      # on the front edge
    q = PO.quantities(d)
    assert q["conc"] > 0 and q["rail"] > 2 * 2.4
    kinds = {g.name.split(" ")[0] for g in PO.members(d)}
    assert any("บันไดขึ้นหน้าบ้าน" in g.name for g in PO.members(d)) and kinds
    lines = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any("บันไดขึ้นหน้าบ้าน" in t for t in lines) and any("ราวกันตก/ราวจับหน้าบ้าน" in t for t in lines)


def test_porch_steps_and_muntin_windows_price_together():
    # owner 10 Dec: BOQ / export stopped with «'float' object is not callable» — the window muntin length
    # was stored in «bars», the rebar tally the porch steps call after it (fixed 8 Dec, kept by this test)
    from core import wanic_catalog as C
    d = _house()
    w = C.OPENING_TYPES["W36"]["w"]
    d["floors"][0].setdefault("openings", []).append({"id": "ow", "type": "window", "style": "W36",
                                                      "x": 2.4, "y": 7.2})
    assert C.grid_length(C.OPENING_TYPES["W36"], w, w) > 0
    res = Q.priced(d)
    descs = [ln["desc"] for ln in res["lines"]]
    assert any("ลูกฟักกระจก" in s for s in descs) and any("บันไดขึ้นหน้าบ้าน" in s for s in descs)
