"""Owner, 25 Dec «ตรวจสอบ ไม้แบบ ว่าถูกต้อง ตามหลักหรือไม่»: the outer face of an edge beam has no slab on it."""
from core import wanic_building as B, wanic_formwork3d as F, wanic_quantities as Q


def _house():
    d = B.default_data()
    d["settings"].update(storeys=2)
    rooms = [dict(name="ห้องนั่งเล่น", x=0, y=0, w=4, d=4), dict(name="ห้องนอน", x=4, y=0, w=4, d=4)]
    d["floors"] = [{"rooms": rooms}, {"rooms": [dict(r) for r in rooms]}]
    return d


def test_an_edge_beam_is_formed_full_depth_outside_and_to_the_slab_inside():
    d = _house()
    E = B.elements(d)
    lib = E["lib"]
    mids = [e for e in E["beams"] if not e["ground"] and not e["roof"]]
    assert mids
    edge = next(e for e in mids if abs(e["p0"][1]) < 1e-6 and abs(e["p1"][1]) < 1e-6)    # the front, y = 0
    inner = next(e for e in mids if abs(e["p0"][0] - 4) < 1e-6 and abs(e["p1"][0] - 4) < 1e-6)
    ta, tb = Q.slab_t_sides(E, lib, edge)
    assert ta == 0.0 and tb > 0                       # outside (−y) no slab, inside the slab
    assert all(t > 0 for t in Q.slab_t_sides(E, lib, inner))
    faces, _E = F._faces(d)
    h = float(lib[edge["mark"]]["h"])
    z = float(edge["z"])
    sides = [f for f in faces if f["kind"] == "beam_side" and f["normal"] == "y"
             and abs(f["box"][1] - (-float(lib[edge["mark"]]["b"]) / 2 - F.PLY)) < 1e-6 and abs(f["box"][5] - z) < 1e-6]
    assert sides and all(abs((f["box"][5] - f["box"][2]) - h) < 1e-6 for f in sides)
