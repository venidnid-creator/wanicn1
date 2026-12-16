# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ปูนทรายปรับระดับ + กระเบื้องพื้น/ผนังรายห้องตามการใช้งาน สีที่ผู้ใช้เลือก และงานฉาบโครงสร้าง + จับเซี้ยม
(owner, 16 Dec) — the 3-D layers and the BOQ lines."""
from __future__ import annotations

import math

from core import wanic_arris as AR
from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_quantities as Q
from core import wanic_tiling as TL


def _house():
    d = B.default_data()
    d["floors"][0]["rooms"] = [
        dict(id="a", name="ห้องนอน", x=0, y=0, w=4, d=3),
        dict(id="b", name="ห้องน้ำ", x=4, y=0, w=2, d=3)]
    d["floors"][0]["openings"] = [
        {"id": "o1", "type": "door", "style": "D3", "x": 4.0, "y": 1.5},
        {"id": "o2", "type": "window", "style": "W1", "x": 2.0, "y": 3.0, "w": 1.5, "h": 1.2}]
    return d


def _lines(r, start):
    return [ln for ln in r["lines"] if ln["desc"].startswith(start)]


def test_defaults_by_use():
    bath = CAT.finish_of({"name": "ห้องน้ำ"})
    assert bath["floor"] == "9.61" and bath["screed"] == "9.2" and bath["waterproof"]
    assert bath["wall_tile"] and bath["tile_h"] == 2.0 and bath["floor_color"] == "เทาอ่อน"
    bed = CAT.finish_of({"name": "ห้องนอน"})
    assert bed["screed"] == "9.1" and not bed["waterproof"] and CAT.is_dry_process(bed["floor"])
    own = CAT.finish_of({"name": "ห้องนอน", "finish": {"floor_color": "ดำ", "screed": ""}})
    assert own["floor_color"] == "ดำ" and own["screed"] == ""


def test_layers_in_the_model_with_the_colour():
    d = _house()
    d["floors"][0]["rooms"][0]["finish"] = {"floor_color": "ลายไม้วอลนัท"}
    E = B.elements(d)
    got = TL.members(E)
    kinds = {k for _g, k in got}
    assert {"screed", "floor_tile", "wall_tile"} <= kinds
    _g, c = B.build(d)
    assert c.get("screed") and c.get("floor_tile") and c.get("wall_tile")
    assert TL.color_of("ลายไม้วอลนัท") == CAT.FLOOR_COLORS["ลายไม้วอลนัท"]


def test_boq_screed_tiles_colour_waterproof():
    d = _house()
    d["floors"][0]["rooms"][0]["finish"] = {"floor_color": "ลายไม้วอลนัท"}
    r = Q.compute(d)
    assert [ln for ln in r["lines"] if ln["desc"].startswith("ปูนทรายรองพื้น") and "(หนา 3 ซม.)" in ln["desc"]]
    assert [ln for ln in r["lines"] if ln["desc"].startswith("ปูนทรายรองพื้น") and "(หนา 4 ซม.)" in ln["desc"]]
    assert [ln for ln in r["lines"] if ln["desc"].endswith("สีลายไม้วอลนัท")]
    wp = _lines(r, CAT.WATERPROOF_TEXT)
    assert wp and wp[0]["mat"] > 0


def test_structure_plaster_and_corner_beads():
    d = _house()
    E = B.elements(d)
    q = AR.quantities(E, d["settings"], B)
    assert q["col_int"] + q["col_ext"] > 0 and q["beam_int"] > 0 and q["reveal"] > 0
    # opening edges on both faces: a door 2h + w, a window 2(h + w)
    per = 0.0
    for wl in E["walls"]:
        for op in wl["openings"]:
            w, h, sill = B.opening_size(op, d["settings"])
            per += 2 * ((2 * h + w) if sill <= 0.05 else 2 * (h + w))
    assert math.isclose(q["open_edge"], per)
    r = Q.compute(d)
    col = _lines(r, "จับเซี้ยม มุมเสา")
    edge = _lines(r, "จับเซี้ยม ขอบช่องเปิด")
    assert col and edge and "3 ซม." in col[0]["desc"]
    assert col[0]["mat"] >= 12.0 and col[0]["lab"] == 0 and not col[0]["missing"]
    sp = _lines(r, "ฉาบปูนโครงสร้าง เสา")
    assert sp and {ln["lab_code"] for ln in _lines(r, "ฉาบปูนโครงสร้าง")} <= {"2.3.1.2c", "2.3.1.2e"}


def test_arris_count_by_walls():
    assert AR._arrises([], True) == 4
    w = {}
    assert AR._arrises([((1, 0), w), ((-1, 0), w)], True) == 0
    assert AR._arrises([((1, 0), w), ((0, 1), w)], True) == 1
    assert AR._arrises([((1, 0), w), ((-1, 0), w)], False) == 4


def test_edge_methods_from_the_owner_clip():
    """ปูนล้วน · เซี้ยม PVC/เหล็ก · ปูนจับเซี้ยมสำเร็จรูป — the BOQ follows the choice (generic names, no brand)."""
    prices = {AR.BEAD: 12.0, AR.BEAD_PVC: 9.0, AR.READY: 4.5}
    steel, t1, _ = AR.edge_rate({}, prices, 100.0)
    pvc, t2, _ = AR.edge_rate({"edge_bead": "pvc"}, prices, 100.0)
    plain, t3, _ = AR.edge_rate({"edge_bead": "mortar"}, prices, 100.0)
    ready, t4, b4 = AR.edge_rate({"edge_mortar": "ready"}, prices, 100.0)
    assert math.isclose(steel, 12 * 1.05 + 100 * 0.06) and math.isclose(pvc, 9 * 1.05 + 100 * 0.06)
    assert math.isclose(plain, 100 * 0.06) and "ปูนล้วน" in t3
    assert math.isclose(ready, 12 * 1.05 + 2 * 0.03 * 0.015 * 1700 * 4.5) and "กก./ม." in b4
    d = _house()
    d["settings"]["edge_bead"] = "pvc"
    assert "เซี้ยม PVC" in _lines(Q.compute(d), "จับเซี้ยม มุมเสา")[0]["desc"]


def test_wall_tiles_have_grout_joints():
    """ร่องยาแนวผนัง (owner, 16 Dec): the wall tile group carries the joints on the tile grid."""
    d = _house()
    E = B.elements(d)
    wall = [g for g, k in TL.members(E) if k == "wall_tile"]
    bare = dict(d)
    import copy
    bare = copy.deepcopy(d)
    bare["floors"][0]["rooms"][1]["finish"] = {"wall_tile": "7.12"}     # mosaic: no joints drawn
    wall2 = [g for g, k in TL.members(B.elements(bare)) if k == "wall_tile"]
    assert wall and wall2
    assert len(wall[0].mesh.faces) > len(wall2[0].mesh.faces) * 3
