# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข้อ 62 (owner, 20 Dec): เหล็กเสริมฐานราก — a spread footing and pile caps of 1–6 piles (triangle, pentagon,
hexagon) with every bar, by the program's own rules; the BOQ measured from what is built; the panel."""
from __future__ import annotations

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from core import wanic_building as B
from core import wanic_rc as R
from core import wanic_rebar_tool as T
from core.bim import face_set_volume
from core.history import History
from core.scene import Scene

_app = QApplication.instance() or QApplication([])


def _spec(**kw):
    s = T.default_spec()
    s.update(kw)
    return s


@pytest.mark.parametrize("key,n", [(k, n) for k, _t, n in T.TYPES])
def test_piles_keep_spacing_and_edge_distance(key, n):
    lay = T.layout(_spec(type=key))
    assert len(lay["piles"]) == n
    if n:
        cap = B.pile_cap_size(n, 0.22)
        for i, a in enumerate(lay["piles"]):
            for b in lay["piles"][i + 1:]:
                assert math.dist(a, b) >= cap["s"] - 1e-6            # ≥ 3 b (กฎกระทรวงฐานราก ข้อ 21)
        poly = lay["outline"]
        for p in lay["piles"]:                                     # every pile ≥ e from every edge
            for i in range(len(poly)):
                a, b = poly[i], poly[(i + 1) % len(poly)]
                d = abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / math.dist(a, b)
                assert d >= cap["e"] - 1e-6
    assert T.area(lay["outline"]) > 0                               # CCW


def test_the_shapes_of_the_picture():
    assert len(T.layout(_spec(type="p3"))["outline"]) == 6            # a triangle, corners cut
    assert len(T.layout(_spec(type="p5"))["outline"]) == 10
    assert len(T.layout(_spec(type="p6"))["outline"]) == 12
    assert len(T.layout(_spec(type="p4"))["outline"]) == 4
    sq = T.layout(_spec(type="spread", w=1.8, l=1.2))
    assert math.isclose(T.area(sq["outline"]), 1.8 * 1.2)


def test_mesh_bars_stay_inside_the_cover():
    got = T.bars(_spec(type="p5"))
    inner = T.offset(got["lay"]["outline"], R.COVER["footing"] - 1e-6)
    for role in ("mesh_x", "mesh_y"):
        bar, lines = got["bars"][role]
        assert bar.d == 16 and lines
        for ln in lines:
            for x, y, _z in ln:
                for i in range(len(inner)):
                    a, b = inner[i], inner[(i + 1) % len(inner)]
                    assert (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= -1e-6
    zs = [p[2] for ln in got["bars"]["mesh_x"][1] for p in ln]
    assert min(zs) >= R.mesh_bottom_cover({"piles": 5})               # over the pile heads


def test_boq_is_the_built_footing():
    sp = _spec(type="p4")
    rows = {r[0]: r[2] for r in T.boq(sp)}
    lay = T.layout(sp)
    conc = next(q for k, q in rows.items() if k.startswith("คอนกรีตฐานราก"))
    assert math.isclose(conc, lay["w"] * lay["l"] * lay["t"])
    gs = T.build(sp)
    assert math.isclose(face_set_volume(list(gs[0].mesh.faces)),
                        conc + 0.2 * 0.2 * sp["stump"], rel_tol=1e-6)
    got = T.bars(sp)
    L16 = sum(T._length(ln) for r in ("mesh_x", "mesh_y", "main") for ln in got["bars"][r][1])
    kg16 = next(q for k, q in rows.items() if k.startswith("เหล็กเสริม DB16"))
    assert math.isclose(kg16, L16 * R.parse_bar("DB16").kg_m * (1 + R.WASTE))
    assert rows["เสาเข็ม 0.22 ม."] == 4
    assert any(k.startswith("ลวดผูกเหล็ก") for k in rows)


def test_column_bars_lap_above_the_stump():
    got = T.bars(_spec(stump=1.0))
    main, lines = got["bars"]["main"]
    lap = max(R.LAP_D[R.DB_GRADE] * 16 / 1000.0, 0.30)
    assert len(lines) == 4 and all(math.isclose(ln[-1][2], got["top"] + lap) for ln in lines)
    tie, ties = got["bars"]["tie"]
    assert tie.d == 6 and len(ties) >= 6


def test_panel_builds_and_lists(monkeypatch):
    from plugins.wanic_rebar_tool import RebarToolPanel

    class _Vp:
        def __init__(self, scene):
            self.scene = scene
            self.history = History(scene)

        def update(self):
            pass

    class _App:
        def __init__(self):
            self.scene = Scene()
            self.viewport = _Vp(self.scene)
    app = _App()
    p = RebarToolPanel(app)
    p.buttons["p6"].setChecked(True)
    p.x.setValue(4.0)
    gs = p.make()
    assert gs and len(T.footings(app.scene)) == 1
    assert T.footings(app.scene)[0]["at"][0] == 4.0
    assert p.table.rowCount() == len(T.boq(p.spec()))
    assert {"ฐานราก", "เหล็กเสริม", "เสาเข็ม"} <= {ly.name for ly in app.scene.layers}
    p.mesh.setText("DB16@")
    assert "ไม่ถูก" in p.info.text()


def test_starter_feet_toward_the_corners():
    """«เหล็กยืน … วางเฉียงไปหามุมเสา ความยาวไม่น้อยกว่ามาตรฐาน» (owner 31 Dec): each foot runs out from the column's
    centre through its bar — the corner bars along the diagonals — 12 d and ≥ 0.30 m, inside the footing."""
    import math
    from core import wanic_rebar_tool as T
    from core import wanic_rc as R
    spec = dict(T.defaults()) if hasattr(T, "defaults") else {}
    spec.update(col_b=0.30, col_h=0.30, col_main="8-DB16")
    got = T.bars(spec)
    main, lines = got["bars"]["main"]
    xs = [q[0] for q in got["lay"]["outline"]]
    for foot, base, _top in lines:
        dx, dy = foot[0] - base[0], foot[1] - base[1]
        leg = math.hypot(dx, dy)
        assert leg >= max(12 * main.d / 1000.0, 0.30) - 1e-9 or abs(foot[0]) >= max(xs) - 0.08
        # along the line from the centre through the bar
        assert abs(dx * base[1] - dy * base[0]) < 1e-9 and dx * base[0] + dy * base[1] > 0
        if abs(abs(base[0]) - abs(base[1])) < 1e-9:                            # a corner bar: on the diagonal
            assert abs(abs(dx) - abs(dy)) < 1e-9
    assert abs(R.foot_leg(main) - 0.30) < 1e-9
