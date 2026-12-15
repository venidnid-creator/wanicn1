"""Owner, 9 Dec «ต้องการให้มีเส้นกริดในโมเดลด้วย ผู้ใช้จะได้เข้าใจได้ง่าย»: the plan's grid on the ground of the
3-D model, numbered 1, 2, 3 … left to right and A, B, C … front to back (from the front-left corner)."""
import math
import os

import pytest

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


def test_bubbles_flat_half_size_and_the_names_face_up():
    # owner, 10 Dec «ใส่ตัวอักษรในกริดลายมาด้วย ทำให้กริดลายเล็กลง กึ่งหนึ่ง ตัวอักษรให้ชัด»: the name showed
    # blank — the white disc lay on top of it on some graphics cards, and «A» faced down
    assert GL.R == 0.15
    from core.mesh import Mesh
    for name in ("A", "B", "4", "8", "12", "AA"):
        m = Mesh()
        GL._bubble(m, 0.0, 0.0, 0.0, name, {"k": "ink"}, {"k": "paper"})
        assert all(f.normal().z() > 0.99 for f in m.faces), name          # every face looks up
        zs = {round(v.position.z(), 9) for f in m.faces for v in f.loop}
        assert zs == {0.0}                                                 # one layer, nothing stacked
        ink = [f for f in m.faces if f.attrs.get("k") == "ink"]
        assert len(ink) >= 1 + len(name)                                   # the ring and every letter
        # the name fits inside the white disc
        assert all(math.hypot(v.position.x(), v.position.y()) < GL.R - GL.RING + 1e-9
                   for f in ink[1:] for v in f.loop)


def test_grid_distances_are_in_millimetres():
    """Owner 10 Dec: «เปลี่ยนระยะจากเมตรเป็นมิลลิเมตร» — 3.00 m reads 3000, 1.5 m reads 1500."""
    from core import wanic_gridlines as G
    assert G._mm(3.0) == "3000" and G._mm(1.5) == "1500" and G._mm(4.875) == "4875"


def test_names_and_spacings_need_no_system_font(monkeypatch):
    """Owner 15 Dec «ยังไม่มีตัวอักษร ตัวเลขกำกับ»: on Windows the bubbles and the spacings came out blank
    (the system font gave no outlines). The grid now writes its own 5 × 7 dot font — it shows even when
    the font engine returns nothing."""
    import core.text3d as T
    from core.mesh import Mesh
    monkeypatch.setattr(T, "build_text_mesh", lambda *a, **k: Mesh())
    m = Mesh()
    GL._bubble(m, 0.0, 0.0, 0.0, "A", {"k": "ink"}, {"k": "paper"})
    ink = [f for f in m.faces if f.attrs.get("k") == "ink"]
    assert len(ink) > 5                                        # the ring + the cells of «A»
    d = MN.set_data("D24")
    dims = [g for g in GL.members(d) if g.name == "ระยะเส้นกริด"][0]
    assert len(dims.mesh.faces) > 60                           # lines, dots and the digits of every spacing
    # the cells tile the name's box exactly once: ink + white = the box
    m = Mesh()
    GL._text(m, "3000", 0.0, 0.0, 0.0, 0.22, {"k": "ink"}, fill={"k": "paper"})
    area = sum(abs(f.loop[2].position.x() - f.loop[0].position.x()) * abs(f.loop[2].position.y() - f.loop[0].position.y())
               for f in m.faces)
    assert area == pytest.approx((0.22 / 7 * 23) * 0.22)
