"""การถอดแบบจากโมเดล (owner 25 Dec «การถอดแบบวัตถุ ในโมเดล มีชื่อทุกวัตถุ มีปริมาณงาน ที่ถอดแบบถูกต้องทุกชิ้น
ก่อนที่จะนำไปคำนวณราคาวัสดุและราคาค่าแรง»): every object of the model has a name, a kind and a quantity in its
unit, and the bill's quantities are the model's own — walls, tiles, doors and windows, pipes, fish plates, stairs."""
from __future__ import annotations

import pytest

from core import wanic_boq_review as RV
from core import wanic_building as B
from core import wanic_house_gallery as G
from core import wanic_house_render as HR
from core import wanic_partprice as PP
from core import wanic_quantities as Q


@pytest.fixture(scope="module")
def relief():
    d = HR.furnished(G.house_data("REL-300-3"))
    groups, _c = B.build(d)
    return d, groups


def _line(lines, head):
    return [ln for ln in lines if str(ln["desc"]).startswith(head)]


def test_every_object_has_a_name_a_kind_and_a_quantity(relief):
    _d, groups = relief
    rows = {item: (ok, text) for ok, item, text in RV.check_objects(groups)}
    assert rows["ชื่อวัตถุ"][0], rows["ชื่อวัตถุ"][1]
    assert rows["ปริมาณของวัตถุ"][0], rows["ปริมาณของวัตถุ"][1]


def test_the_bill_is_the_models_own_quantities(relief):
    d, groups = relief
    lines = Q.priced(d)["lines"]
    rows = RV.check_model(lines, groups) + RV.check_model_items(lines, groups)
    bad = [(item, text) for ok, item, text in rows if not ok]
    assert not bad, bad
    items = {item for _ok, item, _t in rows}
    assert {"ผนังก่อ", "กระเบื้องผนัง", "ท่อประปา PVC", "เหล็กประกับหางปลา"} <= items


def test_water_points_are_the_fittings_not_the_furniture(relief):
    d, _groups = relief
    E = B.elements(d)
    from core import wanic_mep as M
    n_fx = sum(1 for e in E["fixtures"] if str(e["fx"].get("type", "")) in M.SUPPLY_TYPES)
    kitchens = sum(1 for e in B.room_slabs(E) if "ครัว" in str(e["room"].get("name", "")))
    sinks = sum(1 for e in E["fixtures"] if str(e["fx"].get("type", "")) in ("SK1", "SK2"))
    valves = _line(Q.priced(d)["lines"], "ประตูน้ำ/สต๊อปวาล์ว")
    assert valves and valves[0]["net"] == n_fx + max(kitchens - sinks, 0) + 2
    assert any(str(e["fx"].get("type")) in ("BED", "WR") for e in E["fixtures"])     # furniture is there, not billed


def test_the_pipes_are_measured_on_the_model_and_fall_back_when_the_plan_changes(relief):
    d, _groups = relief
    mm = d.get("model_measure") or {}
    assert mm.get("sig") == B.geo_sig(d) and mm.get("supply", 0) > 0
    supply = _line(Q.priced(d)["lines"], "ท่อประปา PVC")
    assert supply and "ตามท่อในโมเดล" in supply[0]["basis"]
    assert abs(sum(ln["net"] for ln in supply) - mm["supply"] * 1.05) < 0.05
    assert _line(Q.priced(d)["lines"], "ท่อน้ำที่ผ่านการบำบัด")
    stale = dict(d, model_measure=dict(mm, sig="0000"))
    old = _line(Q.priced(stale)["lines"], "ท่อประปา PVC")
    assert old and "ตามท่อในโมเดล" not in old[0]["basis"]


def test_the_panel_shows_each_kind_in_its_unit(relief):
    _d, groups = relief
    leaves = list(RV._leaves(groups))
    PP.annotate_units(leaves)
    unit = {}
    for g in leaves:
        k = RV._rec(g).get("kind")
        q = str(RV._row(RV._rec(g), "ปริมาณ") or "")
        unit.setdefault(k, q)
    assert unit["window"].endswith("ชุด") and unit["window"].startswith("1 ")
    assert unit["wall_tile"].endswith("ตร.ม.") and unit["floor_tile"].endswith("ตร.ม.")
    assert unit["screed"].endswith("ตร.ม.") and unit["gable_frame"].endswith("กก.")


def test_a_door_on_an_open_way_is_neither_drawn_nor_billed():
    d = HR.furnished(G.house_data("HIP-1-069"))
    E = B.elements(d)
    on_walls = {id(op) for wl in E["walls"] for op in wl["openings"]}
    assert all(id(o["op"]) in on_walls for o in E["openings"])
    drawn = sum(len(f["openings"]) for f in d["floors"])
    assert len(E["openings"]) < drawn                      # the living room's door on the open way is left out


def test_a_stepped_outline_has_its_true_volume():
    """The waist stair's outline has inside corners: each side must face out, so the model reads its own
    volume right (area × width)."""
    from core import wanic_porch as PO
    prof = [(0.0, 0.0), (0.3, 0.0), (0.3, -0.2), (0.6, -0.2), (0.6, -0.4), (0.0, -0.4)]
    bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    bx.prism(prof, -0.5, 0.5, {"color": (0.8, 0.8, 0.8)})
    g = bx.group("ทดสอบ", "structure", "porch_step", "บันได", "IfcStair")
    assert abs(PP._vol(g) - PO._area(prof) * 1.0) < 1e-6


def test_the_review_button_checks_the_model_after_building(monkeypatch):
    """«ตรวจทาน BOQ» in the panel: after the model is built it takes the bill on the model's measure and
    shows the item-by-item rows (no model ≠ BOQ finding)."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BoqDialog, BuildingPanel
    from tests.test_wanic_building import _App
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    for x, y in ((1.5, 1.5), (4.6, 1.4)):
        panel.place_room(x, y)
    assert panel.place_opening(1.5, 0.05, "door")
    panel.build(("structure", "roof"))
    assert panel.data().get("model_measure", {}).get("sig") == B.geo_sig(panel.data())
    dlg = BoqDialog(panel)
    dlg.review_boq()
    rev = panel.data()["boq_review"]
    rows = rev["rows"]
    items = {r[1] for r in rows}
    assert {"ชื่อวัตถุ", "ปริมาณของวัตถุ", "ผนังก่อ"} <= items
    bad = [r for r in rows if not r[0] and r[1] != "ราคา"]
    assert not bad, bad


def test_the_vent_is_drawn_and_billed_from_the_model(relief):
    """ท่ออากาศ (owner 25 Dec «ทำที่ยังไม่ได้ทำ»): Ø 2" off the soil main, up against the outside wall clear of
    its windows and doors, out of the wall under the eaves — the BOQ takes the model's length."""
    d, groups = relief
    vg = [g for g in RV._leaves(groups) if (g.name or "").startswith("ท่ออากาศ PVC Ø 2\"")]
    assert len(vg) == 1
    mm = d["model_measure"]
    assert mm.get("vent", 0) > 2.0
    line = _line(Q.priced(d)["lines"], "ท่ออากาศ PVC Ø 2\"")
    assert line and "ตามท่อในโมเดล" in line[0]["basis"] and abs(line[0]["net"] - mm["vent"] * 1.05) < 0.02
    assert not _line(Q.priced(d)["lines"], "ท่ออากาศ PVC Ø 1½")


def test_the_vent_riser_stands_clear_of_windows_and_doors():
    from core import wanic_mep as M
    d = HR.furnished(G.house_data("H3"))
    E = B.elements(d)
    s = B.settings_of(d)
    got = []
    real = M.drain_routes

    def spy(*a, **k):
        r = real(*a, **k)
        got.extend(k.get("vents") or (a[6] if len(a) > 6 else []))
        return r
    M.drain_routes = spy
    try:
        M.members(d)
    finally:
        M.drain_routes = real
    risers = [(a[0], a[1]) for a, b in got if abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6
              and abs(a[2] - b[2]) > 0.5]
    assert len(risers) >= 2
    for x, y in risers:
        for wl in E["walls"]:
            (x0, y0), (x1, y1) = wl["p0"], wl["p1"]
            ux, uy = (x1 - x0) / wl["L"], (y1 - y0) / wl["L"]
            t = (x - x0) * ux + (y - y0) * uy
            if not wl["exterior"] or abs(-(x - x0) * uy + (y - y0) * ux) > 0.5 or not -0.1 <= t <= wl["L"] + 0.1:
                continue
            for op in wl["openings"]:
                ow = B.opening_size(op, s)[0]
                to = (float(op["x"]) - x0) * ux + (float(op["y"]) - y0) * uy
                assert abs(t - to) >= ow / 2 + 0.05, (x, y, op)


def test_the_screen_pit_is_drawn_and_billed_once(relief):
    """บ่อพักตะแกรง SP (the SN sheets' screen pit): in the model on the treated-water line, once in the bill; the
    last manhole before the public drain is its own pit, once each."""
    d, groups = relief
    lines = Q.priced(d)["lines"]
    leaves = list(RV._leaves(groups))
    assert len(_line(lines, "บ่อพักตะแกรง")) == 1 and _line(lines, "บ่อพักตะแกรง")[0]["net"] == 1
    assert sum(1 for g in leaves if (g.name or "").startswith("บ่อพักตะแกรง SP")) == 1
    assert len(_line(lines, "บ่อพักสุดท้าย")) == 1
    assert sum(1 for g in leaves if (g.name or "").startswith("บ่อพักสุดท้าย")) == 1
    tank_vent = _line(lines, "ท่ออากาศถังบำบัด")
    assert tank_vent and tank_vent[0]["unit"] == "ม."
