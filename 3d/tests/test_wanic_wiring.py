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


def test_an_open_porch_has_its_devices_on_the_columns_and_no_hanging_conduit():
    """Owner, 2 Dec: «สายไฟฟ้าของอาคารทุกทรงจะไม่วางแบบนี้ จะวางยึดติดกับผนัง หรือเสาคอนกรีต»."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.0, d=4.0),
                               dict(id="r2", name="ระเบียง", x=4.0, y=0, w=3.0, d=4.0)]
    E = B.elements(d)
    porch = next(r for r in M.plan(d, E) if r["room"]["name"] == "ระเบียง")
    for dv in M.room_devices(E, porch):
        if not M.has_wall(E, 0, *dv["p"]):
            assert dv.get("on_column")
    lay = W.layout(d, E)
    zc = B.soffit_z(E, porch["room"], 0) - 0.009
    for p, q, name, use in lay["segs"]:
        if name.startswith("ระเบียง") and use == "trunk":
            assert abs(p[2] - (zc - W.R)) < 1e-6          # on the ceiling / the beam's soffit


def test_circuits_junctions_flex_and_wireway():
    """owner 10 Dec «เพิ่มเติมงานระบบไฟฟ้า และจุดต่อ นำไปประยุกต์ใช้» (Electrical Studio pictures): the runs are
    named by their circuit (LP-01-nn as in the panel), each lamp has an octagon box and a flexible conduit,
    each branch off the trunk a junction box, the unit's home runs rise in a wireway — and the bill counts
    exactly what the model draws."""
    d = _house()
    E = B.elements(d)
    lay = W.layout(d, E)
    lamps = sum(len(M.lamp_points(E, r)) for r in M.plan(d, E))
    assert len(lay["lampboxes"]) == lamps > 0
    assert len(lay["tags"]) == len(lay["segs"])
    assert all(c in {cc["no"] for cc in lay["circuits"]} for c in lay["tags"] if c)
    # a box where every lamp feed leaves the trunk
    for p, q, _n, use in lay["segs"]:
        if use == "lamp" and abs(p[2] - q[2]) > 1e-6:
            assert any(abs(p[0] - j[0]) < 0.12 and abs(p[1] - j[1]) < 0.12 for j in lay["jboxes"])
    assert lay["wireway"] and lay["wireway_m"] > 0
    names = [g.name for g, _k in W.members(d, E)]
    assert any(n.startswith("LP-01-01 ") for n in names)
    assert any("Wireway" in n for n in names)
    rows = {}
    M.bill(d, E, lambda g, desc, qty, unit, **kw: rows.__setitem__(desc, qty), None)
    assert rows[next(k for k in rows if k.startswith("กล่องแปดเหลี่ยม"))] == lamps
    assert rows[next(k for k in rows if k.startswith("กล่องพักสาย"))] == len(lay["jboxes"])
    assert abs(rows[next(k for k in rows if k.startswith("รางเดินสาย"))] - lay["wireway_m"]) < 1e-9
    assert abs(rows[next(k for k in rows if k.startswith("ท่ออ่อน"))] - lay["flex_m"] * 1.10) < 1e-9
