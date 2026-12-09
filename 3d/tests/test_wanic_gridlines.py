"""Owner, 9 Dec «ต้องการให้มีเส้นกริดในโมเดลด้วย ผู้ใช้จะได้เข้าใจได้ง่าย»: the plan's grid on the ground of the
3-D model, numbered 1, 2, 3 … left to right and A, B, C … front to back (from the front-left corner)."""
import os

os.environ.setdefault("WANIC_OFFLINE", "1")

from core import wanic_building as B
from core import wanic_gridlines as GL
from core import wanic_minimal as MN


def _names(gs):
    return [dict(((g.ext or {}).get(B.EXT_KEY) or {}).get("info") or []).get("แนว") for g in gs]


def test_one_line_per_grid_named_like_the_drawings():
    d = MN.set_data("D24")
    xs, ys = GL.lines(d)
    gs = GL.members(d)
    names = [n for n in _names(gs) if n]
    assert names == [str(i + 1) for i in range(len(xs))] + [B.axis_name(j) for j in range(len(ys))]
    assert all(((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "grid" for g in gs)
    # 1 at the left, A at the front
    assert xs[0] == min(xs) and ys[0] == min(ys)


def test_lies_on_the_ground_and_can_be_turned_off():
    d = MN.set_data("D24")
    lift = B.floor_lift(B.settings_of(d))
    for g in GL.members(d):
        zs = [v.position.z() for v in g.mesh.vertices]
        assert -lift < min(zs) and max(zs) < -lift + 0.10      # lifted clear of the grass (no z-fight)
    d["settings"]["grid_3d"] = False
    assert GL.members(d) == []


def test_in_the_build_with_its_own_layer():
    d = MN.set_data("D24")
    groups, _c = B.build(d, ("structure",))
    grid = [g for g in groups if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "grid"]
    assert len(grid) == len(GL.members(d))
    assert "grid" in {k for k, _t, _f in B.VIEW_KINDS}
