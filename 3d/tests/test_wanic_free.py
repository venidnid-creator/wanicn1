# SPDX-License-Identifier: GPL-3.0-or-later
"""เขียนแบบอิสระ: คาน/เสา/ผนัง จากเส้นที่วาด (ตรง เอียง โค้ง)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QVector3D  # noqa: E402

from core import wanic_building as B  # noqa: E402
from core import wanic_calc as C  # noqa: E402
from core import wanic_free as FR  # noqa: E402
from core import wanic_rc as R  # noqa: E402


class _V:
    def __init__(self, p):
        self.position = QVector3D(*p)


class _E:
    def __init__(self, a, b, curve=None):
        self.v0, self.v1, self.curve, self.soft = a, b, curve, False


def _edges(pts, curve=None, verts=None):
    verts = verts if verts is not None else {}
    vs = [verts.setdefault(p, _V(p)) for p in pts]
    return [_E(a, b, curve) for a, b in zip(vs, vs[1:])], verts


def _house():
    d = B.default_data()
    R.apply_grid(d, [4.9, 4.9], [4.9, 2.0], 2)
    return d


def test_chains_and_auto_split():
    verts = {}
    e1, verts = _edges([(9.8, 0, 3.0), (12.8, 0, 4.0)], verts=verts)
    e2, verts = _edges([(12.8, 0, 4.0), (12.8, 0, 0.0)], verts=verts)
    arc = [(5 + math.cos(t / 8 * math.pi), math.sin(t / 8 * math.pi), 3.0) for t in range(9)]
    e3, _ = _edges(arc, curve=3)
    chains = FR.chains_from_edges(e1 + e2 + e3)
    assert len(chains) == 2 and sum(c["curved"] for c in chains) == 1
    d = _house()
    n = FR.add_from_chains(d, chains, "auto")
    assert n == {"beams": 2, "columns": 1, "walls": 0}
    col = d["free"]["columns"][0]
    assert (col["x"], col["z0"], col["z1"]) == (12.8, 0.0, 4.0)
    assert any(b["curved"] for b in d["free"]["beams"])


def test_walls_and_model():
    d = _house()
    wall = [(2.45 + 2.45 * math.cos(math.pi - t * math.pi / 12), -1.0 - math.sin(t * math.pi / 12), 0.0)
            for t in range(13)]
    e, _ = _edges(wall, curve=1)
    FR.add_from_chains(d, FR.chains_from_edges(e), "wall", t=0.10)
    w = d["free"]["walls"][0]
    assert w["curved"] and 5.4 < FR.length2(w["pts"]) < 5.8          # half an ellipse 4.90 × 1.00 m
    d["free"]["beams"] = [{"pts": [[9.8, 0, 3.0], [12.8, 0, 4.0]], "mark": "B1"}]
    d["free"]["columns"] = [{"x": 12.8, "y": 0, "z0": 0, "z1": 4.0, "mark": "C1"}]
    _out, count = B.structure_members(d)
    base = B.structure_members(_house())[1]
    assert count["beam"] == base["beam"] + 1 and count["column"] == base["column"] + 1
    assert count["wall"] == base["wall"] + 1


def test_calculation_takes_the_load_to_the_columns():
    d = _house()
    d["calc"] = {"method": "SDM"}                     # the factored self weight (1.4) checked below
    d["free"] = {"beams": [{"pts": [[9.8, 0, 3.0], [12.8, 0, 4.0]], "mark": "B1", "w": 500}],
                 "columns": [{"x": 12.8, "y": 0, "z0": 0, "z1": 4.0, "mark": "C1"}], "walls": []}
    res = C.analyse(d)
    names = [m.name for m in res["members"]]
    assert any("คานเอียงอิสระ" in n for n in names) and any("อิสระ ที่ (12.80, 0.00)" in n for n in names)
    assert any("F1 ใต้เสาอิสระ" in n for n in names)
    base = dict(C.analyse(_house())["columns"])
    now = dict(res["columns"])
    assert now[(9.8, 0.0)] > base[(9.8, 0.0)]                 # its reaction reached the grid column
    beam = next(m for m in res["members"] if "คานเอียงอิสระ" in m.name)
    # self weight per horizontal metre on a slope: ÷ cos
    L3, Lh = math.hypot(3, 1), 3.0
    assert abs(beam.diagram.spans[0].w - (1.4 * 0.2 * 0.4 * 2400 * L3 / Lh + 1.4 * 500)) < 5


def test_boq_and_sheets():
    from core import wanic_drawings as D
    from core import wanic_quantities as Q
    d = _house()
    d["free"] = {"beams": [{"pts": [[9.8, 0, 3.0], [12.8, 0, 4.0]], "mark": "B1"}],
                 "columns": [{"x": 12.8, "y": 0, "z0": 0, "z1": 4.0, "mark": "C1"}],
                 "walls": [{"pts": [[0, -1], [2.45, -2], [4.9, -1]], "z": 0, "h": 0, "t": 0.1, "curved": True}]}
    desc = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any("เขียนอิสระ" in t for t in desc)
    sheets = D.build_set(d)
    txt = " ".join(t for s in sheets for t in s.texts())
    assert "(อิสระ)" in txt and "เอียง" in txt
    D.dxf_bytes(sheets).decode("cp874")


def test_lines_drawn_on_the_model_keep_their_place():
    """The building stands lifted by its floor lift (±0.00 at z = lift in
    the model): a line drawn on the model at +3.60 is the +3.00 level."""
    d = _house()
    lift = B.floor_lift(B.settings_of(d))
    chains = [{"pts": [(9.8, 0.0, 3.0 + lift), (12.8, 0.0, 4.0 + lift)], "closed": False, "curved": False}]
    FR.model_to_building(chains, d)
    FR.add_from_chains(d, chains, "beam")
    assert d["free"]["beams"][0]["pts"][0][2] == 3.0
    g = FR.members(d)[0][0]
    B.lift_groups([g], lift)
    zs = [v.position.z() for v in g.mesh.vertices]
    if getattr(g, "xform", None) is not None:
        zs = [g.xform.map(v.position).z() for v in g.mesh.vertices]
    assert abs(max(zs) - (4.0 + lift)) < 0.05                      # its top back where it was drawn


def test_free_beam_on_a_main_beam_loads_it():
    """The owner: a free beam resting on a main beam (not on a column)
    hands its reaction to that main beam as a point load — every free
    beam's weight reaches the main frame and its check."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 4.0], 2)
    H = float(B.settings_of(d)["floor_h"])

    def main_beam(res):
        return next(m for m in res["members"] if m.group == "beam" and m.diagram is not None
                    and getattr(m.diagram, "level", None) == 1 and getattr(m.diagram, "axis", "") == "x"
                    and abs(getattr(m.diagram, "line", -1) - 0.0) < 1e-6)
    before = main_beam(C.analyse(d))
    # a free beam from the middle of beam y = 0 to the middle of beam y = 4 (x = 2, between columns)
    d["free"] = {"beams": [{"pts": [[2.0, 0.0, H], [2.0, 4.0, H]], "mark": "B1", "curved": False, "w": 500.0}],
                 "columns": [], "walls": []}
    res = C.analyse(d)
    after = main_beam(res)
    assert any(abs(a - 2.0) < 1e-6 for sp in after.diagram.spans for a, _P in sp.P)
    assert after.diagram.Mmax > before.diagram.Mmax                 # the main beam carries it
    assert any("อิสระ" in m.name for m in res["members"])           # and the free beam is checked


def test_a_cantilever_has_the_bars_of_a_normal_beam():
    import pytest
    """Owner, 1 Dec: «คานยื่นอิสระ ให้มีเหล็กเสริม … ถอด BOQ ได้เหมือนคานปกติ» — the same pieces in the 3-D,
    the take-off and the cutting list; the top bars anchored back into the beam it springs from."""
    from core import wanic_building as B
    from core import wanic_cutting as CT
    from core import wanic_free as FR
    from core import wanic_rc as R
    from core import wanic_rebar3d as RB
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4)]
    base = R.takeoff(B.elements(d))["kg"]
    d["free"] = {"beams": [{"pts": [[4, 2, 3.0], [5.5, 2, 3.0]], "mark": "B1", "cant": True, "added": True}]}
    E = B.elements(d)
    pcs = FR.beam_bar_pieces(d)
    top = next(p for p in pcs if "บน" in p["label"])
    assert top["length"] == pytest.approx(R.lap_length(top["bar"]) + 1.5 - R.COVER["beam"] - 0.006
                                          + R.beam_end_leg(top["bar"], 0.4), abs=0.02)
    kg = sum(p["bar"].kg_m * p["length"] * p["count"] for p in pcs) * (1 + R.WASTE)
    assert R.takeoff(E)["kg"] - base == pytest.approx(kg, rel=0.01)
    rows = [r for r in CT.items(E) if "คานยื่น" in r.mark]
    assert {r.bar for r in rows} >= {"เหล็กล่าง", "เหล็กปลอก"} and sum(r.count for r in rows) == sum(p["count"] for p in pcs)
    assert any(p["rings"] for p in pcs) and all(len(p["paths"]) == p["count"] for p in pcs if p["paths"])


def test_free_beam_carries_the_slab_and_splits_the_panel():
    """Owner, 2 Dec: «คานอิสระทุกตัว พื้นทุกตัว … ติดกับอาคารเดิม ให้นำไปคำนวณโครงสร้างด้วย» — a free beam
    across a room takes the slab either side, hands it to the main beams, and the two half panels are
    checked as slabs of their own."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_free as FR
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 4.0], 2)
    H = float(B.settings_of(d)["floor_h"])
    d["free"] = {"beams": [{"pts": [[2.0, 0.0, H], [2.0, 4.0, H]], "mark": "B1", "curved": False, "w": 0.0}]}
    b_ = C.basis_of(d) if hasattr(C, "basis_of") else None
    res = C.analyse(d)
    fb = next(m for m in res["members"] if m.group == "beam" and "อิสระ" in m.name)
    assert "รวมน้ำหนักพื้น" in fb.note
    halves = [m for m in res["members"] if m.group == "slab" and "แบ่งด้วยคานอิสระ" in m.name]
    assert len(halves) == 2 and all("2.00×4.00" in m.name for m in halves)
    _ = b_, FR


def test_a_failing_free_beam_is_sized_on_its_own():
    """Owner, 2 Dec: «คานอิสระ … เมื่อนำไปคำนวณโครงสร้างแล้ว ให้รับน้ำหนักได้ด้วย» — the auto design gives the
    free beam its own section and bars until it passes; the main beams' mark is not touched by it."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_free as FR
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 4.0], 2)
    H = float(B.settings_of(d)["floor_h"])
    d["free"] = {"beams": [{"pts": [[8.0, 2.0, H], [10.0, 2.0, H]], "mark": "B1", "cant": True, "w": 1500.0}]}
    res = C.analyse(d)
    before = max(m.ratio for m in res["members"] if "อิสระ" in m.name)
    lib0 = dict(B.library_of(d)["B1"])
    lines = FR.free_fixes(d, res["basis"])
    after = max(m.ratio for m in C.analyse(d)["members"] if "อิสระ" in m.name)
    assert before > 1.0 >= after and lines and "ผ่าน" in lines[0]
    assert d["free"]["beams"][0].get("top") and B.library_of(d)["B1"] == lib0


def test_inventory_counts_items_free_beams_and_beams_on_free_beams():
    """owner, 4 Dec: «คำนวณโครงสร้างใหม่ทุกรายการ» first says how many items, free beams, beams on free beams."""
    from core import wanic_building as B_
    from core import wanic_free as F_
    from core import wanic_rc as R_
    d = B_.default_data()
    R_.apply_grid(d, [4.0, 4.0], [4.0], 1)
    d["free"] = {"beams": [{"pts": [[0.0, 0.0, 3.0], [0.0, 4.0, 3.0]], "mark": "B1"},
                           {"pts": [[2.0, 9.0, 3.0], [2.0, 6.0, 3.0]], "mark": "B1"},
                           {"pts": [[0.0, 6.0, 3.0], [4.0, 6.0, 3.0]], "mark": "B1"}]}
    inv = F_.inventory(d)
    assert inv["free"] == 3 and inv["on_free"] == 1
    assert dict(inv["rows"])["เสา"] == 6 and inv["total"] >= 3 + 6
    txt = F_.inventory_text(inv)
    assert "คานอิสระ 3 รายการ" in txt and "วางบนคานอิสระ 1 รายการ" in txt
