"""The formwork stands where its concrete is (owner 26 Dec: «ตำแหน่งไม้แบบ อยู่ไม่ตรงกับฐานราก และเสา»)."""
from core import wanic_building as B, wanic_formwork3d as F, wanic_house_gallery as G


def _zrange(gs, kind=None):
    zs = []
    for g in gs:
        rec = (g.ext or {}).get(B.EXT_KEY) or {}
        if kind and rec.get("kind") != kind:
            continue
        m = g.mesh
        v = getattr(m, "vertices", None)
        if v is None:
            v = getattr(m, "positions", None)
        if v is not None and len(v):
            zs += [float(p.position.z()) for p in v]
    return min(zs), max(zs)


def test_the_forms_are_lifted_like_the_building():
    d = G.house_data("H1")
    assert B.floor_lift(B.settings_of(d)) > 0.3
    built, _ = B.build(d, ("structure",))
    foot = [g for g in built if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "footing"]
    lo_c, hi_c = _zrange(foot)
    lo_f, hi_f = _zrange(F.groups(d))
    # the lowest board is the footing's side, not floor_lift under it
    assert abs(lo_f - lo_c) < 0.10, (lo_f, lo_c)
    assert hi_f > lo_c
