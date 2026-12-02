"""Owner, 2 Dec: «การเดินสายไฟ ให้เดินร้อยท่อ ปลั๊ก สวิตช์ ให้เรียบร้อย พร้อมกับตู้คอนซูมเมอร์ … ไม่เจาะผนัง»."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_building as B  # noqa: E402
from core import wanic_mep as M  # noqa: E402
from core import wanic_wiring as W  # noqa: E402


def _house():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนั่งเล่น", x=0, y=0, w=4.0, d=4.0),
                               dict(id="r2", name="ห้องนอน", x=4.0, y=0, w=3.5, d=4.0)]
    d["floors"][0]["openings"] = [dict(id="o1", type="door", style="D1", x=2.0, y=0.0, w=0.9, h=2.0),
                                  dict(id="o2", type="door", style="D2", x=4.0, y=2.0, w=0.8, h=2.0)]
    return d


def test_every_device_is_reached_by_surface_conduit():
    d = _house()
    E = B.elements(d)
    lay = W.layout(d, E)
    assert lay["length"] > 0 and lay["clips"] >= math.ceil(lay["length"])
    rooms = M.plan(d, E)
    tops = [(dv["p"], dv["box"][5]) for r in rooms for dv in M.room_devices(E, r)]
    for (x, y), top in tops:
        # a straight drop ends on the top of each surface box
        assert any(abs(q[2] - top) < 1e-6 and math.hypot(q[0] - x, q[1] - y) < 0.05
                   for _p, q, _n, _u in lay["segs"]), (x, y)
    # nothing is cut into a wall: every piece lies on the room side of the faces
    for rec in rooms:
        x0, y0, x1, y1 = B.room_inner(E, rec["room"], rec["floor"])
        name = f"{rec['room']['name']} ชั้น 1"
        for p, q, n, use in lay["segs"]:
            if n == name and use != "main":
                for pt in (p, q):
                    assert x0 < pt[0] < x1 and y0 < pt[1] < y1


def test_the_model_and_the_bill_measure_the_same_conduit():
    d = _house()
    E = B.elements(d)
    groups = W.members(d, E)
    assert groups and all(k == "conduit" for _g, k in groups)
    rows = []
    M.bill(d, E, lambda g, desc, qty, unit, **kw: rows.append((desc, qty)), None)
    conduit = next(q for desc, q in rows if desc == W.CONDUIT)
    lay = W.layout(d, E)
    acs = sum(1 for r in M.plan(d, E) if r["ac"]) + sum(1 for r in M.plan(d, E) if r["heater"])
    assert abs(conduit - (lay["length"] * 1.05 + acs * 15.0)) < 1e-6
    assert not any("PVC สีเหลือง" in desc for desc, _q in rows)
