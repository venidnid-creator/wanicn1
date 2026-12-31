# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""WANIC ออกแบบอาคาร: plan → frame → roof → takeoff, and the panel."""
from __future__ import annotations

import copy
import math
import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B
from core import wanic_profiles as P
from core import wanic_takeoff as T
from core.history import CompoundCommand, History, InsertGroupCommand
from core.scene import Scene


def close(a, b, rel=1e-4):
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-9)


def _grid2x2():
    return [dict(id=f"r{i}", name="ห้องนอน", x=x, y=y, w=3.0, d=3.0)
            for i, (x, y) in enumerate(((0, 0), (3, 0), (0, 3), (3, 3)))]


def test_plan_nodes_and_spans():
    rooms = _grid2x2()
    assert len(B.nodes(rooms)) == 9
    assert len(B.segments(rooms)) == 12
    # A T-junction splits the long edge.
    t = [dict(x=0, y=0, w=4, d=3), dict(x=4, y=0, w=4, d=3),
         dict(x=0, y=3, w=3, d=3)]
    assert len(B.nodes(t)) == 9 and len(B.segments(t)) == 11


def test_snap_to_neighbour_edge():
    got = B.snap_room(dict(x=3.12, y=0.2, w=3, d=3),
                      [dict(x=0, y=0, w=3, d=3)])
    assert (got["x"], got["y"]) == (3.0, 0.0)


def test_structure_counts_like_a_one_storey_house():
    d = B.default_data()
    d["floors"][0]["rooms"] = _grid2x2()
    groups, count = B.structure_members(d)
    assert count["footing"] == 9 and count["stump"] == 9
    assert count["column"] == 9 and count["slab"] == 4
    assert count["beam"] == 24                    # 12 GB + 12 RB
    assert count["wall"] == 12
    f1 = [g for g in groups if g.ext["wanic_building"]["mark"] == "F1"][0]
    # the name says what and where it is; the takeoff matches the short key
    assert f1.name.startswith("ฐานราก F1 100×100×30 ซม.") and "A-1" in f1.name
    assert f1.ext["wanic_building"]["key"] == "F1"
    assert ["ตำแหน่ง", "A-1"] in f1.ext["wanic_building"]["info"]
    from core.bim import face_set_volume
    assert close(face_set_volume(list(f1.mesh.faces)), 1.0 * 1.0 * 0.3)


def test_two_storeys_share_floor_beams():
    d = B.default_data()
    d["floors"] = [{"rooms": _grid2x2()}, {"rooms": _grid2x2()}]
    _g, count = B.structure_members(d)
    assert count["column"] == 18 and count["beam"] == 36   # GB, B, RB
    assert count["slab"] == 8


def test_hip_and_gable_roofs_build():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", x=0, y=0, w=8, d=6)]
    for kind in ("hip", "gable"):
        d["settings"]["roof"] = kind
        lines = B.roof_lines(d)
        groups, count = B.roof_members(d)
        assert count["rafter"] == len(lines["rafter"]) > 0
        # (stubs under 15 cm at a hip apex carry nothing and are left out)
        assert count["purlin"] == sum(1 for pl in lines["purlin"]
                                      if P.path_length(pl["path"], pl["closed"]) >= 0.15) > 0
        assert count.get("skin") == 1
        assert count.get("ridge") == 1
        if kind == "hip":
            assert count["hip"] == 4
    d["settings"]["roof"] = "none"
    assert B.roof_members(d) == ([], {})


def test_takeoff_from_a_build():
    scene = Scene()
    hist = History(scene)
    d = B.default_data()
    d["floors"][0]["rooms"] = _grid2x2()
    d["settings"]["floor_lift"] = 0.0          # the slab on the ground
    groups, _c = B.build(d)
    hist.execute(CompoundCommand([InsertGroupCommand(g) for g in groups]))
    assert len(B.generated(scene)) == len(groups)
    data = T.default_data()
    data["rates"] = B.takeoff_rates(d)
    res = T.compute(T.collect_items(scene), data)
    by = {ln["desc"]: ln for ln in res["lines"]}
    assert close(by["คอนกรีตฐานราก F1"]["quantity"], 9 * 0.3)
    # Measured off the model, a slab is what lies between the beam faces
    # (no concrete counted twice); the standard BOQ bills the full panel.
    assert close(by["คอนกรีตพื้นชั้นล่าง S1"]["quantity"], 4 * 2.8 * 2.8 * 0.1)
    assert by["มุงหลังคา (พื้นที่ตามแนวลาด)"]["quantity"] > 36
    assert any(ln["quantity"] > 0 for ln in res["lines"]
               if ln["desc"].startswith("โครงหลังคาเหล็ก จันทัน"))


class _Vp:
    def __init__(self, scene):
        self.scene = scene
        self.history = History(scene)

    def update(self):
        pass


class _App:
    def __init__(self, scene):
        self.scene = scene
        self.viewport = _Vp(scene)
        self.window = object()
        self.key = "wanic_building"

    def document_data(self, default=None):
        import json
        v = scene_data(self.scene).get(self.key)
        return default if v is None else json.loads(json.dumps(v))

    def set_document_data(self, value):
        from core.history import SetPluginDataCommand
        self.viewport.history.execute(SetPluginDataCommand(self.key, value))


def scene_data(scene):
    return getattr(scene, "plugin_data", {}) or {}


def test_panel_places_rooms_builds_and_rebuilds(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel

    def boom(*a, **k):
        raise AssertionError(a)
    monkeypatch.setattr(QMessageBox, "information", boom)
    scene = Scene()
    app = _App(scene)
    panel = BuildingPanel(app)
    panel.resize(500, 900)
    for x, y in ((1.5, 1.5), (4.6, 1.4), (1.4, 4.6), (4.5, 4.5)):
        panel.place_room(x, y)
    rooms = panel.rooms()
    assert len(rooms) == 4
    assert len(B.nodes(rooms)) == 9                 # snapped edge to edge
    panel.build(("structure", "roof"))
    first = len(B.generated(scene))
    assert first > 50
    panel.build(("structure",))                     # replaces, no duplicates
    assert len(B.generated(scene)) == first
    assert panel.place_opening(1.5, 0.05, "door")       # snaps onto the wall
    assert panel.place_opening(9.0, 9.0, "window") is None
    sid = panel.place_stair(1.5, 1.5)
    panel.rotate_stair(sid)
    assert panel.items("stairs")[0]["dir"] == 2
    panel.copy_floor(ask=False)
    assert len(panel.data()["floors"]) == 2
    panel.send_rates()
    tk = scene_data(scene)["wanic_takeoff"]
    assert any(r["value"] == "C1" for r in tk["rates"])
    panel.send_rates()                              # no duplicate lines
    assert len(scene_data(scene)["wanic_takeoff"]["rates"]) == len(tk["rates"])
    panel.remove_built()
    assert B.generated(scene) == []
    app.viewport.history.undo()
    assert len(B.generated(scene)) == first


def test_empty_lower_floors_are_skipped_not_floating():
    d = B.default_data()
    d["floors"] = [B.new_floor(), B.new_floor(),
                   {"rooms": _grid2x2(), "openings": [], "stairs": []}]
    floors, skipped = B.stacked(d)
    assert len(floors) == 1 and skipped == 2
    _g, count = B.structure_members(d)
    assert count["footing"] == 9 and count["column"] == 9
    lines = B.roof_lines(d)
    assert close(lines["z0"], 3.0)                 # on the one storey built


def test_doors_and_windows_cut_the_walls():
    d = B.default_data()
    d["floors"][0]["rooms"] = _grid2x2()
    d["floors"][0]["openings"] = [
        {"id": "o1", "type": "door", "x": 1.5, "y": 0.0},
        {"id": "o2", "type": "window", "x": 0.0, "y": 4.5},
    ]
    _g, count = B.structure_members(d)
    assert count["door"] == 1 and count["window"] == 1
    assert count["band"] == 2                       # concrete round both
    # 12 spans: the door span → 2 sides + 1 over; the window span → 2 sides
    # + 1 under + 1 over.
    assert count["wall"] == 12 - 2 + 3 + 4
    rates = B.takeoff_rates(d)
    assert any(r["qty"] == "count" and r["value"].startswith("D1 ประตู")
               for r in rates)


def test_stair_flight_volume():
    from core import wanic_profiles as P
    from core.bim import face_set_volume
    d = B.default_data()
    d["floors"] = [{"rooms": _grid2x2(), "openings": [],
                    "stairs": [{"id": "s1", "x": 1.5, "y": 1.5, "dir": 1}]},
                   {"rooms": _grid2x2(), "openings": [], "stairs": []}]
    groups, count = B.structure_members(d)
    assert count["stair"] == 2                       # the flight + คานรับบันไดขั้นแรก SB1
    st = [g for g in groups if g.name == "บันได คสล."][0]
    s = B.settings_of(d)
    n, L, H = B.stair_geometry({}, s)
    area = P.section_area("stair", dict(L=L * 1000, H=H * 1000, n=n,
                                        t=s["stair_t"] * 1000))
    assert close(face_set_volume(list(st.mesh.faces)), area * B.stair_width({}, s))


def test_l_shaped_plan_gets_two_roofs_meeting_in_a_valley():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", x=0, y=0, w=8, d=4),
                               dict(id="b", x=0, y=4, w=3, d=4)]
    lines = B.roof_lines(d)
    assert len(lines["rects"]) == 2
    assert len(lines["ridge"]) == 2
    d["settings"]["roof_mode"] = "bbox"
    assert len(B.roof_lines(d)["rects"]) == 1


def test_panel_select_copy_marks_library_and_standard_boq(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BoqDialog, BuildingPanel, axis_name

    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    scene = Scene()
    app = _App(scene)
    panel = BuildingPanel(app)
    panel.resize(500, 900)
    panel.place_room(1.5, 1.5)
    panel.place_room(4.6, 1.4)
    ids = {r["id"] for r in panel.rooms()}
    assert panel.copy_rooms(ids) == 2
    got = panel.paste_rooms((0.0, 3.0))
    assert len(got) == 2 and len(panel.rooms()) == 4
    assert len(B.nodes(panel.rooms())) == 9          # pasted edge to edge
    panel.delete_rooms(set(got))
    assert len(panel.rooms()) == 2
    panel.undo()
    assert len(panel.rooms()) == 4
    panel.redo()
    assert len(panel.rooms()) == 2
    # Marks at a column point and a new library mark.
    node = panel.node_at(0.02, -0.03)
    assert node == (0.0, 0.0)
    spec = dict(B.library_of(panel.data())["F1"], w=1.5, l=1.5)
    panel.set_library("F2", spec)
    panel.set_node_marks(node, {"F": "F2", "PC": "PC1", "C": "C1"})
    assert panel.data()["assign"] == {B.node_key(0, 0): {"F": "F2"}}
    E = B.elements(panel.data())
    assert sorted(e["mark"] for e in E["footings"]).count("F2") == 1
    panel.reset_node(node)
    assert not panel.data()["assign"]
    # The standard BOQ: dialog fills, sending replaces its own lines only.
    dlg = BoqDialog(panel)
    assert dlg.tree.topLevelItemCount() >= 5
    # ง2 ตัวตรวจราคา: «เฉพาะที่ยังไม่มีราคา» hides the priced lines, off — all back
    def shown():
        return sum(1 for i in range(dlg.tree.topLevelItemCount())
                   for j in range(dlg.tree.topLevelItem(i).childCount())
                   if not dlg.tree.topLevelItem(i).child(j).isHidden())
    n_all = shown()
    dlg.only_missing.setChecked(True)
    assert shown() <= n_all
    dlg.only_missing.setChecked(False)
    assert shown() == n_all
    dlg.sample_prices()
    assert dlg.result["totals"]["total"] == 0          # every price 0 until the province is chosen
    d_ = panel.data()
    d_["province"] = "ขอนแก่น"
    panel._write(d_)
    dlg.recompute()
    assert dlg.result["totals"]["total"] > 0
    n = panel.send_standard_boq(dlg.result)
    tk = scene_data(scene)["wanic_takeoff"]
    assert len(tk["rates"]) == n
    panel.send_rates()                                 # model-bound lines
    m = len(scene_data(scene)["wanic_takeoff"]["rates"])
    assert panel.send_standard_boq() == n
    assert len(scene_data(scene)["wanic_takeoff"]["rates"]) == m
    assert axis_name(0) == "A" and axis_name(8) == "J"  # no I
    panel.canvas.grab()                                 # paints axes etc.


def test_panel_door_types_fixtures_fascia(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel

    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    scene = Scene()
    app = _App(scene)
    panel = BuildingPanel(app)
    panel.auto_furnish.setChecked(False)                # the sets laid later, by «ชุดมาตรฐาน»
    panel.resize(500, 900)
    panel.room_name.setCurrentText("ห้องนอน")
    panel.place_room(1.5, 1.5)
    panel.room_name.setCurrentText("ห้องน้ำ")
    panel.room_w.setValue(2.0)
    panel.room_d.setValue(3.0)
    panel.place_room(4.0, 1.5)
    # A sliding window of a chosen size.
    panel.set_tool("window")
    panel.op_style.setCurrentIndex(panel.op_style.findData("W2"))
    panel.op_w.setValue(1.5)
    panel.op_h.setValue(1.2)
    oid = panel.place_opening(1.5, 0.02, "window")
    op = [o for o in panel.items("openings") if o["id"] == oid][0]
    assert op["style"] == "W2" and op["w"] == 1.5 and op["h"] == 1.2
    assert B.opening_name(op, B.settings_of(panel.data())).startswith("W2 ")
    # The standard bathroom set goes into the bathroom only.
    n = panel.fill_standard_sets()                    # laid out by the room's size
    CAT_ = __import__("core.wanic_catalog", fromlist=["x"])
    furn = sum(1 for f in panel.items("fixtures") if f["type"] in CAT_.FURNITURE)   # bedrooms / kitchen
    assert n - furn == len([x for x in CAT_.bathroom_layout(2.0, 3.0) if x[0] not in CAT_.FURNITURE])
    assert panel.fill_standard_sets() == 0            # not twice
    panel.set_tool("fixture")
    fid = panel.place_fixture(1.0, 1.0, "SK1")
    panel.rotate_stair(fid)
    fx = [f for f in panel.items("fixtures") if f["id"] == fid][0]
    assert fx["dir"] == 1
    assert panel.item_at(1.0, 1.0)["id"] == fid
    panel.build(("structure", "roof"))
    kinds = {((g.ext or {}).get("wanic_building") or {}).get("kind")
             for g in B.generated(scene)}
    assert {"fixture", "fascia", "window", "band", "cap", "tiles"} <= kinds
    win = [g for g in B.generated(scene)
           if ((g.ext or {}).get("wanic_building") or {}).get("kind")
           == "window"][0]
    colors = {tuple(f.attrs.get("color", ())) for f in win.mesh.faces}
    assert len(colors) >= 2                           # frame and glass
    assert any(f.attrs.get("opacity") for f in win.mesh.faces)
    panel.canvas.grab()


def test_boq_prices_by_province(monkeypatch, tmp_path):
    """Pick a province, import its commerce-office table, see the prices in
    the bill, switch away and back, then send: ปร. names the province."""
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    QApplication.instance() or QApplication([])
    from core import wanic_province as P
    from plugins.wanic_building import BoqDialog, BuildingPanel

    monkeypatch.setenv("WANIC_PRICE_DIR", str(tmp_path / "books"))
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    msgs = []
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: msgs.append(a[2])))

    def critical(*a, **k):
        raise AssertionError(a[2] if len(a) > 2 else a)
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(critical))
    from core import wanic_ui
    wanic_ui.LAST_ERROR.clear()
    table = tmp_path / "ขอนแก่น.csv"
    table.write_text("รหัส,รายการ,หน่วย,ราคาเดือนก่อน,ราคาเดือนนี้\n"
                     "01,ทรายหยาบ,ลบ.ม.,520,530\n"
                     "05,เหล็กเส้นกลม SR24 ขนาด 6 มม.,กก.,26.5,26\n"
                     "07,เหล็กข้ออ้อย SD40 ขนาด 12 มม.,กก.,24,23.8\n",
                     encoding="utf-8-sig")
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(table), "")))
    from PySide6.QtWidgets import QInputDialog
    asked = []
    monkeypatch.setattr(QInputDialog, "exec",                      # «ไฟล์นี้เป็นราคาของจังหวัดใด?» → the first
                        lambda self: (asked.append(self.comboBoxItems()) or QInputDialog.Accepted))
    scene = Scene()
    app = _App(scene)
    panel = BuildingPanel(app)
    panel.place_room(1.5, 1.5)
    panel.place_room(4.5, 1.5)
    dlg = BoqDialog(panel)
    assert "ยังไม่ได้เลือกจังหวัด" in dlg.cover.text()
    assert dlg.province.count() >= 78
    dlg.province.setCurrentIndex(dlg.province.findData("ขอนแก่น"))
    assert panel.data()["province"] == "ขอนแก่น"
    assert "มีราคา 0/" in dlg.cover.text()
    assert dlg.import_prices() == 3
    d = panel.data()
    assert d["prices"]["ทรายหยาบ"] == 530 and d["prices"]["DB12"] == 23.8
    assert d["price_src"]["RB6"] == "พาณิชย์"
    assert P.load_book("ขอนแก่น")["prices"]["ทรายหยาบ"] == 530
    assert asked and asked[0][0].startswith("ขอนแก่น") and "(ข้างเคียง)" in asked[0][1]
    # owner 31 Dec: a neighbour's list (พังงา's for a ภูเก็ต house) fills only what is missing, marked as its own
    other = tmp_path / "อื่น.csv"
    other.write_text("รหัส,รายการ,หน่วย,ราคา\n01,ทรายหยาบ,ลบ.ม.,999\n02,ทรายละเอียด,ลบ.ม.,610\n",
                     encoding="utf-8-sig")
    nb = P.neighbours("ขอนแก่น")[0]
    assert dlg.import_prices(str(other), of=nb) >= 1
    d = panel.data()
    assert d["prices"]["ทรายหยาบ"] == 530                         # the province's own price stays
    if "ทรายละเอียด" in (dlg.result or {}).get("need", {}):
        assert d["prices"]["ทรายละเอียด"] == 610 and d["price_src"]["ทรายละเอียด"] == "ข้างเคียง"
        assert nb in d["price_note"]["ทรายละเอียด"] and "9.3.2" in d["price_note"]["ทรายละเอียด"]
    assert P.load_book("ขอนแก่น")["prices"]["ทรายหยาบ"] == 530
    rows = {dlg.prices.item(r, 0).text(): dlg.prices.item(r, 3).text()
            for r in range(dlg.prices.rowCount())}
    assert rows["ทรายหยาบ"] == "พาณิชย์จ.ขอนแก่น"
    db12 = [ln for ln in dlg.result["lines"] if ln["mat_key"] == "DB12"]
    assert db12 and db12[0]["mat"] == 23.8
    assert "สำนักงานพาณิชย์จังหวัดขอนแก่น" in dlg.total.text()
    # A typed price is kept as the user's own, in the book too.
    r = [i for i in range(dlg.prices.rowCount())
         if dlg.prices.item(i, 0).text() == "DB16"][0]
    dlg.prices.item(r, 2).setText("23.5")
    dlg.save_prices()
    assert P.load_book("ขอนแก่น")["src"]["DB16"] == "ท้องตลาด"
    # Unannounced materials say so in the หมายเหตุ column.
    notes = []
    for i in range(dlg.tree.topLevelItemCount()):
        top = dlg.tree.topLevelItem(i)
        notes += [top.child(j).text(11) for j in range(top.childCount())]
    assert any("ไม่พบราคาที่จังหวัดขอนแก่นประกาศ" in n for n in notes)
    # Another province has its own (empty) prices; coming back restores.
    dlg.province.setCurrentIndex(dlg.province.findData("เชียงใหม่"))
    assert not any(panel.data()["prices"].values())
    dlg.province.setCurrentIndex(dlg.province.findData("ขอนแก่น"))
    assert panel.data()["prices"]["DB16"] == 23.5
    assert "✓" in dlg.province.itemText(dlg.province.findData("ขอนแก่น"))
    # Rows copied from the web page.
    QApplication.clipboard().setText("ทรายละเอียด\tลบ.ม.\t480\t490")
    assert dlg.paste_prices() == 1
    assert panel.data()["prices"]["ทรายละเอียด"] == 490
    # owner 25 Dec: prices not complete → exported anyway for the user to check, the status says what is missing …
    n_msgs = len(msgs)
    dlg.send()
    assert len(msgs) > n_msgs and "ยังไม่มีราคา" in msgs[-1] and "ส่ง" in msgs[-1]
    # … the rows filled in (every material and labour rate), the export goes
    from core import wanic_quantities as Q
    d_ = panel.data()
    for ln in Q.missing_lines(dlg.result):
        if ln["mat_key"]:
            d_.setdefault("prices", {})[ln["mat_key"]] = 1.0
        if ln["lab_code"]:
            d_.setdefault("labour", {})[ln["lab_code"]] = 1.0
    panel._write(d_)
    dlg.recompute()
    for ln in Q.missing_lines(dlg.result):          # the recipe lines: their materials
        for k in dlg.result.get("need") or {}:
            d_["prices"].setdefault(k, 1.0) if not d_["prices"].get(k) else None
    panel._write(d_)
    dlg.recompute()
    assert not dlg.missing_text(), dlg.missing_text()
    # Sending names the province in the takeoff's ปร. header.
    dlg.send()
    st = scene_data(scene)["wanic_takeoff"]["settings"]
    assert st["location"] == "จังหวัดขอนแก่น"
    assert "สำนักงานพาณิชย์จังหวัดขอนแก่น" in st["price_ref"]
    assert "ขอนแก่น" in msgs[-1]
    assert not wanic_ui.LAST_ERROR


def test_choosing_a_province_fills_the_bill_at_once(monkeypatch, tmp_path):
    """Pick ภูเก็ต: its latest MOC prices arrive and every line reads
    ค่าวัสดุ = ปริมาณ × ค่าวัสดุ/หน่วย, ค่าแรง = ปริมาณ × ค่าแรง/หน่วย,
    รวม = ค่าวัสดุ + ค่าแรง."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from core import wanic_province as P
    from plugins.wanic_building import BoqDialog, BuildingPanel

    monkeypatch.setenv("WANIC_PRICE_DIR", str(tmp_path))
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: 0))
    calls = []

    def fake(province, *a, **k):
        calls.append(province)
        return ([("ทรายหยาบ", "ลบ.ม.", 620.0),
                 ("เหล็กข้ออ้อย SD40 ขนาด 12 มม.", "กก.", 24.4),
                 ("เหล็กเส้นกลม SR24 ขนาด 6 มม.", "กก.", 27.1),
                 ("คอนกรีตผสมเสร็จ 280 ksc. (ลูกบาศก์)", "ลบ.ม.", 2450.0)],
                "ก.ย. 2569", "https://dataapi.moc.go.th/…")
    monkeypatch.setattr(P, "fetch_tpso", fake)            # สนค. is asked first
    panel = BuildingPanel(_App(Scene()))
    panel.place_room(1.5, 1.5)
    panel.place_room(4.5, 1.5)
    dlg = BoqDialog(panel)
    dlg.province.setCurrentIndex(dlg.province.findData("ภูเก็ต"))
    assert calls == ["ภูเก็ต"]
    assert dlg.month.text() == "ก.ย. 2569"
    lines = dlg.result["lines"]
    db12 = [ln for ln in lines if ln["mat_key"] == "DB12"][0]
    assert db12["mat"] == 24.4
    for ln in lines:
        assert abs(ln["mat_total"] - round(ln["qty"] * ln["mat"], 2)) < 0.011
        assert abs(ln["lab_total"] - round(ln["qty"] * ln["lab"], 2)) < 0.011
        assert abs(ln["total"] - (ln["mat_total"] + ln["lab_total"])) < 0.011
    # The tree shows it: the DB12 row's ค่าวัสดุ/หน่วย column.
    found = []
    for i in range(dlg.tree.topLevelItemCount()):
        top = dlg.tree.topLevelItem(i)
        for j in range(top.childCount()):
            if top.child(j).text(1).startswith("เหล็กเสริม DB12"):
                found.append(top.child(j).text(6))
    assert found == ["24.40"]
    # Saved for next time: choosing it again does not fetch again.
    dlg.province.setCurrentIndex(dlg.province.findData("เชียงใหม่"))
    calls.clear()
    monkeypatch.setattr(P, "last_month", lambda *a: "ก.ย. 2569")
    dlg.province.setCurrentIndex(dlg.province.findData("ภูเก็ต"))
    assert calls == [] and panel.data()["prices"]["DB12"] == 24.4


def test_drawing_set_prints_one_a3_page_per_sheet(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_drawings as D
    from plugins.wanic_building import render_pdf
    d = B.default_data()
    d["floors"][0]["rooms"] = _grid2x2()
    d["floors"][0]["openings"] = [dict(id="o1", type="door", x=1.5, y=0.0),
                                  dict(id="o2", type="window", x=4.5, y=0.0)]
    sheets = D.build_set(d, {"project": "ทดสอบ"})
    path = tmp_path / "set.pdf"
    assert render_pdf(sheets, str(path)) == len(sheets) > 10
    data = path.read_bytes()
    assert data[:5] == b"%PDF-"
    assert data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") + \
        data.count(b"/Type/Page") >= len(sheets) or len(data) > 50000


def test_drawing_set_fits_whole_on_a4(tmp_path):
    """PDF on A4: each A3 sheet shrunk whole onto A4 landscape (nothing cut)."""
    import re
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_drawings as D
    from plugins.wanic_building import a4_factor, render_pdf
    d = B.default_data()
    d["floors"][0]["rooms"] = _grid2x2()
    sheets = D.build_set(d, {"project": "ทดสอบ"})[:2]
    path = tmp_path / "a4.pdf"
    assert render_pdf(sheets, str(path), "A4") == 2
    boxes = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", path.read_bytes())
    assert boxes and all(abs(float(w) - 842) < 2 and abs(float(h) - 595) < 2 for w, h in boxes)
    assert abs(a4_factor() * D.PAPER[0] - 297.0) < 1e-9


def test_no_wall_across_an_open_way():
    """ค4: a corridor open to the living room has no wall between them, a
    porch has no outside wall; a bedroom off the corridor keeps its wall."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", name="ห้องนั่งเล่น", x=0, y=0, w=4, d=4),
                               dict(id="b", name="โถงทางเดิน", x=4, y=0, w=2, d=4),
                               dict(id="c", name="ห้องนอน", x=6, y=0, w=3, d=4),
                               dict(id="e", name="ระเบียง", x=0, y=-2, w=4, d=2)]
    E = B.elements(d)
    walls = [(w["p0"], w["p1"]) for w in E["walls"] if w["floor"] == 0]

    def has(x0, y0, x1, y1):
        return any({tuple(p0), tuple(p1)} == {(x0, y0), (x1, y1)} for p0, p1 in walls)
    assert not has(4, 0, 4, 4)                      # living | corridor: open
    assert has(6, 0, 6, 4)                          # corridor | bedroom: a wall (and its door)
    assert not has(0, -2, 4, -2) and not has(0, -2, 0, 0)    # the porch's outside edges
    assert has(0, 0, 4, 0)                          # living | porch: a wall (with its door / windows)


def test_view_switches_by_kind_and_floor():
    """ค6: เปิด-ปิดโครงสร้าง — one switch per kind, per floor where it matters,
    in build order (foundation → roof)."""
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    d["settings"]["roof"] = "hip"
    gs, _c = B.build(d, ("structure", "roof"))
    E = B.elements(d)
    labels = [lab for _k, lab, _g in B.view_categories(gs, E["H"], B.floor_lift(E["settings"]), E["n"])]
    for want in ("ฐานราก", "ตอม่อ", "คานคอดิน", "เสา ชั้น 1", "เสา ชั้น 2", "คานหลังคา", "พื้น ชั้น 1",
                 "พื้น ชั้น 2", "ผนัง ชั้น 1", "อะเส", "จันทัน", "อกไก่", "แป", "วัสดุมุงหลังคา"):
        assert want in labels, want
    assert labels.index("ฐานราก") < labels.index("เสา ชั้น 1") < labels.index("จันทัน") < labels.index("แป")


def test_neighbouring_provinces_fill_only_the_empty_items(monkeypatch, tmp_path):
    """ง4: a bordering province's price fills what the province has not, with a note."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_province as P
    from core import wanic_quantities as Q
    from plugins.wanic_building import BoqDialog, BuildingPanel

    monkeypatch.setenv("WANIC_PRICE_DIR", str(tmp_path / "books"))
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    assert "ขอนแก่น" in P.neighbours("อุดรธานี") and "อุดรธานี" in P.neighbours("ขอนแก่น")
    assert all(p in P.NEIGHBOURS[q] for p in P.PROVINCES for q in P.NEIGHBOURS[p])     # symmetric
    P.save_book("อุดรธานี", {"ทรายหยาบ": 600.0, "DB12": 25.0}, "ต.ค. 2569",
                item={"DB12": "เหล็กข้ออ้อย SD40 12 มม."})
    panel = BuildingPanel(_App(Scene()))
    panel.place_room(1.5, 1.5)
    d = panel.data()
    d["province"] = "ขอนแก่น"
    d["prices"], d["price_src"] = {"ทรายหยาบ": 530.0}, {"ทรายหยาบ": "พาณิชย์"}
    panel._write(d)
    dlg = BoqDialog(panel)
    assert dlg.fill_neighbours() >= 1
    d = panel.data()
    assert d["prices"]["ทรายหยาบ"] == 530.0                        # the province's own stays
    assert d["prices"]["DB12"] == 25.0 and d["price_src"]["DB12"] == "ข้างเคียง"
    assert d["price_item"]["DB12"].startswith("จ.อุดรธานี")
    db12 = next(ln for ln in Q.priced(d)["lines"] if ln["mat_key"] == "DB12")
    assert "จังหวัดข้างเคียง" in db12["note"] and "อุดรธานี" in db12["note"]
    # never saved into the province's own book
    P.save_book("ขอนแก่น", d["prices"], src=d["price_src"])
    assert "DB12" not in P.load_book("ขอนแก่น")["prices"]


def test_a_changed_model_is_calculated_again():
    """The owner (25 พ.ย. 69): when the model changes, every item is calculated
    again, so the calc book, the drawings and the BOQ belong together."""
    from core import wanic_rc as R
    d = R.apply_grid(B.default_data(), [4.0], [4.0], 1)
    assert not B.calc_current(d)
    bad, _res = B.recalc_all(d)
    assert B.calc_current(d) == (not bad)
    d["calc_stamp"] = B.struct_stamp(d)              # as if every item had passed
    d["prices"] = {"DB12": 25.0}                     # a price is not the structure
    d["schedule"] = {"start": "1/1/2570"}
    assert B.calc_current(d)
    d["floors"][0]["rooms"][0]["w"] += 0.5           # the model moved
    assert not B.calc_current(d)
    d["calc_stamp"] = B.struct_stamp(d)
    d["library"] = {"B1": {"stir": "RB6@0.10"}}      # a member changed
    assert not B.calc_current(d)


def test_no_stair_is_built_from_the_top_storey():
    """owner 27 Nov: «บันไดจะไม่สร้างชั้นบนสุด» — a stair left on the top floor (copied with the
    floor, or drawn there) is neither built, drawn nor billed."""
    d = B.default_data()
    room = dict(name="a", x=0, y=0, w=6, d=6)
    stair = {"id": "s1", "x": 1.0, "y": 1.0, "type": "U"}
    d["floors"] = [dict(copy.deepcopy(d["floors"][0]), rooms=[dict(room)], stairs=[dict(stair)])
                   for _ in range(2)]
    E = B.elements(d)
    assert [st["floor"] for st in E["stairs"]] == [0]
    assert not B.stair_used(stair, {}, 2, 1) and B.stair_used(stair, {}, 2, 0)


def _two_buildings():
    d = B.default_data()
    main = [dict(name="a", x=0, y=0, w=5, d=4), dict(name="b", x=5, y=0, w=5, d=4)]
    f0 = copy.deepcopy(d["floors"][0])
    f0["rooms"] = main + [dict(name="c", x=14, y=0, w=5, d=4)]
    f0["openings"] = [{"type": "door", "x": 2.5, "y": 0.0}, {"type": "door", "x": 16.5, "y": 0.0}]
    f1 = copy.deepcopy(d["floors"][0])
    f1["rooms"] = copy.deepcopy(main)
    d["floors"] = [f0, f1]
    d["settings"]["roof"] = "hip"
    return d


def test_separate_buildings_are_split_into_jobs_of_their_own():
    """owner 27 Nov: «กรณีแยกอาคาร ให้แยกรายการคำนวณ … ทั้ง BOQ ทุกอย่าง»."""
    from core import wanic_calc as C
    from core import wanic_quantities as Q
    d = _two_buildings()
    assert len(B.buildings(d)) == 2
    a, b = B.building_data(d, 0), B.building_data(d, 1)
    assert [len(f["rooms"]) for f in a["floors"]] == [2, 2]
    assert [len(f["rooms"]) for f in b["floors"]] == [1, 0]
    assert [len(f["openings"]) for f in a["floors"]][0] == 1 and b["floors"][0]["openings"][0]["x"] == 16.5
    assert B.elements(b)["n"] == 1                               # the annex is a one-storey job
    ca, cb = C.analyse(a), C.analyse(b)
    assert all("x 14" not in m.name for m in ca["members"])
    assert sum(1 for m in cb["members"] if m.group == "column" and "ตอม่อ" not in m.name) == 4
    qa, qb, qall = Q.compute(a), Q.compute(b), Q.compute(d)
    assert 0 < qb["totals"]["work"] < qa["totals"]["work"] <= qall["totals"]["work"]
    assert B.buildings(B.default_data()) == [] or len(B.buildings(B.default_data())) <= 1


def test_the_boq_window_bills_one_building_at_a_time():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BoqDialog, BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    panel._write(_two_buildings())
    dlg = BoqDialog(panel)
    assert dlg.bldg_box.count() == 3                     # all · อาคาร 1 · อาคาร 2
    def conc():                                          # no province yet: prices 0 — compare quantities
        return sum(ln["qty"] for ln in dlg.result["lines"] if ln["desc"].startswith("คอนกรีตโครงสร้าง"))
    whole = conc()
    dlg.bldg_box.setCurrentIndex(2)
    annex = conc()
    dlg.bldg_box.setCurrentIndex(1)
    main = conc()
    assert 0 < annex < main < whole
    assert "อาคาร 1" in dlg.result["notes"][0]


def test_the_drawing_set_is_exported_for_every_building(monkeypatch, tmp_path):
    """owner 27 Nov: «ชุดแบบแปลน PDF/DXF แยกตามอาคาร»."""
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel, DrawingDialog
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(tmp_path / "set.pdf"), "")))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: 0))
    panel = BuildingPanel(_App(Scene()))
    panel._write(_two_buildings())
    dd = DrawingDialog(panel)
    for g, c in dd.checks.items():
        c.setChecked(g in ("A", "S"))
    dd.axo.setChecked(False)
    dd.pic3d.setChecked(False)
    assert dd.bldg_box.count() == 4 and dd.bldg_box.currentData() == "each"
    saved = dd.export()
    names = sorted(os.path.basename(p) for p in saved)
    assert names == ["set_อาคาร1.dxf", "set_อาคาร1.pdf", "set_อาคาร1_R2010.dxf", "set_อาคาร2.dxf",
                     "set_อาคาร2.pdf", "set_อาคาร2_R2010.dxf"]          # review 28 Dec: an R2010 copy beside R12
    assert all(open(p, "rb").read(5) == b"%PDF-" for p in saved if p.endswith(".pdf"))
    dd.bldg_box.setCurrentIndex(1)                       # one set for the whole plan
    assert [os.path.basename(p) for p in dd.export()] == ["set.pdf", "set.dxf", "set_R2010.dxf"]


def test_the_rebar_button_shows_the_bars_of_the_marks_inside_see_through_concrete():
    """owner 27 Nov: «ปุ่มแสดงเหล็กเสริม … คอนกรีตลดความเข้ม ให้เห็นเหล็กเสริม ตามโครงสร้างวิศวกรรม»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_rebar3d as RB
    from plugins.wanic_building import BuildingPanel
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4)]
    bars = RB.rebar_groups(d)
    kinds = {g.ext[B.EXT_KEY]["kind"] for g in bars}
    assert {"column_main", "column_tie", "beam_main", "beam_stir", "footing_mesh"} <= kinds
    built, _c = B.build(d, ("structure",))
    foot = next(g for g in built if g.ext[B.EXT_KEY]["kind"] == "footing")
    zf = [v.position.z() for v in foot.mesh.vertices]
    mesh = next(g for g in bars if g.ext[B.EXT_KEY]["kind"] == "footing_mesh")
    zm = [v.position.z() for v in mesh.mesh.vertices]
    assert min(zf) < min(zm) and max(zm) < max(zf)           # the mesh lies inside its footing
    # the button: bars in, concrete see-through; off: bars out, concrete solid again
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    panel._write(d)
    panel.build(("structure",))
    assert panel.rebar_view(True) == len(bars)
    assert B.generated(scene, ("rebar",))
    conc = [g for g in B.generated(scene) if g.ext[B.EXT_KEY]["kind"] == "column"]
    assert all(g.material and g.material.get("opacity", 1) < 0.5 for g in conc)
    panel.rebar_view(False)
    assert not B.generated(scene, ("rebar",))
    assert all(not (g.material or {}).get("opacity") for g in conc)


def test_the_vertical_bars_join_from_the_footing_to_the_roof():
    """owner 27 Nov: «เหล็กยืนต้องเชื่อมต่อกันทุกชุด» — the stump's bars run on into the column by
    the lap, the column's into the one above, the top ones turn into the roof beam."""
    from core import wanic_rebar3d as RB
    d = B.default_data()
    room = dict(name="a", x=0, y=0, w=4, d=4)
    d["floors"] = [dict(copy.deepcopy(d["floors"][0]), rooms=[dict(room)]) for _ in range(2)]
    bars = {g.ext[B.EXT_KEY]["kind"]: g for g in RB.rebar_groups(d)}
    H = B.elements(d)["H"]

    def zs_at(g, x, y):
        return sorted(v.position.z() for v in g.mesh.vertices
                      if abs(v.position.x() - x) < 0.2 and abs(v.position.y() - y) < 0.2)
    st = zs_at(bars["stump_main"], 0, 0)
    co = zs_at(bars["column_main"], 0, 0)
    assert max(st) > min(co) + 0.25                      # stump bars lap into the ground-floor column
    # the column bars cover every storey without a gap
    lift = B.floor_lift(B.settings_of(d))
    covered = sorted(set(round(z, 2) for z in co))
    assert covered[0] <= lift + 0.01 and covered[-1] >= lift + 2 * H - 0.1


def test_every_room_type_gets_its_own_set_clear_of_doors_and_windows():
    """owner 27 Nov: bedroom set only in bedrooms, sanitary only in bathrooms, an office with desks
    and computers, a coffee corner and seats, a meeting room with its table, display and projector,
    a hotel-style reception — never in front of the way in or a window."""
    from core import wanic_catalog as CAT
    cases = {"ห้องนอน": ({"BED", "NS", "WR"}, 4, 4), "ห้องทำงาน": ({"PC", "COF"}, 5, 4),
             "ห้องประชุม": ({"MT12", "SCR", "PJ"}, 8, 5)}
    # owner 8 Dec: only the listed room types take furniture — a recreation room, a reception … stay empty
    assert CAT.furnish("ห้องสันทนาการ", 6, 5) == [] and CAT.furnish("ห้องต้อนรับ", 5, 4) == []
    for name, (want, w, d) in cases.items():
        ops = [("door", w - 0.6, 0.0, 0.9), ("window", w / 2, d, 1.2)]
        got = CAT.furnish(name, w, d, ops)
        codes = {c for c, *_ in got}
        assert want <= codes, (name, codes)
        if name != "ห้องนอน":
            assert not codes & {"BED", "BED1", "NS"}                  # beds only in bedrooms
        for c, x, y, dr in got:
            _n, pw, pd, z0, ph = CAT.DECOR[c]
            if z0 > 2.0:
                continue                                              # on the ceiling
            sx, sy = (pw, pd) if dr == 0 else (pd, pw)
            # never on the door's way in (its width + 0.15 each side, 1.0 m deep)
            assert not (x - sx / 2 < w - 0.6 + 0.6 and w - 0.6 - 0.6 < x + sx / 2 and y - sy / 2 < 1.0), (name, c)
            if z0 + ph > 1.0 and c not in ("PJ",):                     # nothing tall before the window
                assert not (x - sx / 2 < w / 2 + 0.65 and w / 2 - 0.65 < x + sx / 2 and y + sy / 2 > d - 0.6), (name, c)
    assert CAT.furnish("ห้องน้ำ", 3, 2) == []
    kit = {c for c, *_ in CAT.furnish("ห้องครัว", 4, 3.5, [("door", 0.6, 0.0, 0.9)])}
    assert {"FR", "SK1", "HOB", "KB", "DT"} <= kit


def test_a_bathing_room_without_a_wc_and_its_drains():
    """owner 27 Nov: «ห้องอาบน้ำ ไม่รวมห้องส้วม … มีอ่างอาบน้ำ ฝักบัวมาตรฐาน มีระดับ» and «จัดช่องระบาย
    น้ำดี น้ำเสียให้ด้วย» — bath, shower in a stepped-down wet zone with its drain, no WC; the
    fittings take water and drain through the building's systems."""
    from core import wanic_catalog as CAT
    from core import wanic_mep as M
    got = CAT.furnish("ห้องอาบน้ำ", 3.5, 2.5, [("door", 3.0, 0.0, 0.8), ("window", 1.75, 2.5, 0.6)])
    codes = [c for c, *_ in got]
    # since 1 Dec the luxury set: rain shower, LED mirror, heated towel ladder, lit niche
    assert {"WZ", "RSH", "FD", "GP", "LMR", "TWR", "NCH"} <= set(codes) and ({"BT", "BT2"} & set(codes))
    assert not {"WC1", "WC2", "UR"} & set(codes)
    assert {"SH", "BT2", "LV2", "FD", "SK1"} <= set(M.GREY_TYPES)
    assert {"SH", "BT2", "LV2", "SK1"} <= set(M.SUPPLY_TYPES)
    kit = [c for c, *_ in CAT.furnish("ห้องครัว", 4, 3.5, [("door", 3.4, 0.0, 0.9)])]
    assert "FD" in kit and "SK1" in kit
    assert CAT.finish_of({"name": "ห้องอาบน้ำ"})["wall_tile"]


def test_box_select_takes_rooms_and_their_things_and_delete_leaves_no_orphans(qapp=None):
    """owner 30 Nov: «เพิ่มความสามารถให้เมาส์ ลากคลุมและลบได้» — the band picks the rooms and the
    doors, windows, fixtures in them; Delete removes all; what stood in a deleted room goes too."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel, room_fill
    panel = BuildingPanel(_App(Scene()))
    a = panel.place_room(1.5, 1.5)
    b = panel.place_room(4.5, 1.5)
    d = panel.data()
    f = d["floors"][0]
    f["fixtures"] = [dict(id="x1", type="BED", x=4.5, y=1.5, dir=0)]
    panel._write(d)
    panel.delete_rooms({b})
    f = panel.data()["floors"][0]
    assert [r["id"] for r in f["rooms"]] == [a] and not f["fixtures"]
    assert room_fill("ห้องนอน 2").name() == room_fill("ห้องนอน").name() != room_fill("ห้องน้ำ").name()


def test_moving_a_room_removes_what_it_left_behind_and_the_minimal_roof_stays(qapp=None):
    """owner 8 Dec: «เมื่อย้ายห้องให้ลบออกได้เลยครับ» — the bed, WC and lights of a moved room do not stay
    on the old spot; «เปลี่ยนไปหลังคาทรงมินิมอล แต่โปรแกรมกลับมาทรงหมาแหงน» — the roof list keeps the choice."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    a = panel.place_room(1.5, 1.5)
    panel.place_room(4.5, 1.5)
    d = panel.data()
    f = d["floors"][0]
    ra = next(r for r in f["rooms"] if r["id"] == a)
    cx, cy = ra["x"] + ra["w"] / 2, ra["y"] + ra["d"] / 2
    f["fixtures"] = [dict(id="x1", type="BED", x=cx, y=cy, dir=0), dict(id="x2", type="WC", x=4.5, y=1.5, dir=0)]
    panel._write(d)
    rooms = [dict(r, y=r["y"] + 8.0) if r["id"] == a else r for r in panel.rooms()]
    panel.set_rooms(rooms)
    f = panel.data()["floors"][0]
    assert [x["id"] for x in f["fixtures"]] == ["x2"]
    assert next(r for r in f["rooms"] if r["id"] == a)["y"] == ra["y"] + 8.0
    # the minimal roof: the file and the list keep «มินิมอล», the frame is still worked out as a lean-to
    for k in B.MINIMAL:
        d = panel.data()
        d["settings"]["roof"] = k
        panel._write(d)
        st = panel.data()["settings"]
        assert st["roof"] == k and "minimal" not in st
        assert B.settings_of(panel.data())["roof"] == "shed" and B.settings_of(panel.data())["minimal"] == B.MINIMAL[k]
    # a file saved by the old version (the lean-to written back with its set number) reads as minimal again
    old = dict(B.default_data(), settings=dict(B.DEFAULT_SETTINGS, roof="shed", minimal=3))
    assert B.stored_settings(old)["roof"] == "mini3"
    assert "minimal" not in B.settings_of(dict(B.default_data(), settings=dict(B.DEFAULT_SETTINGS, roof="hip", minimal=2)))


def test_only_the_living_rooms_hold_furniture_and_the_stair_room_has_the_stair_alone():
    """owner 8 Dec: «ห้องที่มีอุปกรณ์ได้ มี ห้องนอน ห้องน้ำ ห้องอาบน้ำ ห้องครัว ห้องประชุม ห้องรับประทานอาหาร
    ห้องนั่งเล่น ห้องนอนใหญ่ ห้องทำงาน ห้องซักล้าง ห้องพระ ที่เหลือต้องเป็นห้องโล่ง ๆ» · «ห้องบันไดจะมีแต่บันได»
    · furniture never over a door's way in · the conduit never across open air."""
    from core import wanic_catalog as CAT
    from core import wanic_wiring as WR
    for n in ("ระเบียง", "ทางเดิน", "ห้องเก็บของ", "ที่จอดรถ", "บันได", "ห้องสันทนาการ", "ห้องต้อนรับ"):
        assert CAT.furnish(n, 5, 5) == [] and not CAT.holds_fixtures(n)
    for n in ("ห้องนอน", "ห้องนอนใหญ่", "ห้องน้ำ", "ห้องอาบน้ำ", "ห้องครัว", "ห้องประชุม", "ห้องรับประทานอาหาร",
              "ห้องนั่งเล่น", "ห้องทำงาน", "ห้องซักล้าง", "ห้องพระ"):
        assert CAT.holds_fixtures(n)
    # a bedroom with a door or window on every wall still gets its bed, clear of the doors
    ops = [("door", 2.5, 0.0, 0.9), ("door", 2.5, 5.0, 0.9), ("door", 5.0, 2.5, 0.9), ("window", 0.0, 2.5, 1.2)]
    assert any(c == "BED" for c, *_ in CAT.furnish("ห้องนอน", 5, 5, ops))
    f = {"rooms": [dict(id="r1", name="บันได", x=0, y=0, w=5, d=5), dict(id="r2", name="ห้องนอน", x=0, y=5, w=5, d=5),
                   dict(id="r3", name="ระเบียง", x=5, y=5, w=2, d=5), dict(id="r4", name="ห้องโถง", x=0, y=10, w=5, d=5)],
         "openings": [dict(id="o1", type="door", x=2.5, y=5.0)],
         "fixtures": [dict(id="x1", type="SOF", x=2.5, y=2.5, dir=0), dict(id="x2", type="BED", x=1.5, y=8.0, dir=0),
                      dict(id="x3", type="WR", x=2.5, y=5.5, dir=0), dict(id="x4", type="OCH", x=6.0, y=7.0, dir=0),
                      dict(id="x5", type="TB", x=2.5, y=12.5, dir=0), dict(id="x6", type="BED", x=9.0, y=9.0, dir=0)]}
    s = B.settings_of(B.default_data())
    kept = [x["id"] for x in B.fixtures_in_use(f, [dict(id="s1", x=2.5, y=2.5)], s)]
    assert kept == ["x2"]
    # the conduit of an L building goes room to room, never across the courtyard
    E = {"floors": [{"rooms": [dict(x=0, y=0, w=3, d=10), dict(x=3, y=7, w=10, d=3)]}]}
    path = WR._indoor_path(E, 0, (1.0, 1.0), (12.0, 8.5))
    for p, q in zip(path, path[1:]):
        assert p[0] == q[0] or p[1] == q[1]
        for i in range(11):
            x, y = p[0] + (q[0] - p[0]) * i / 10, p[1] + (q[1] - p[1]) * i / 10
            assert (x <= 3.05) or (y >= 6.95), (p, q)


def test_added_pieces_go_into_the_calculation_and_the_bill():
    """owner 30 Nov: buttons to add a wall, beam, column, roof, footing — in the calculation, priced,
    «สร้างเพิ่มเติม» in the BOQ."""
    from core import wanic_calc as C
    from core import wanic_free as FR
    from core import wanic_quantities as Q
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้อง", x=0, y=0, w=4.8, d=4.8)]
    d["free"] = {"roofs": [dict(x0=4.8, y0=0, x1=7.8, y1=4.8, z=2.6, fall="x+", slope=10, sp=1.0, added=True)],
                 "footings": [dict(x=7.5, y=2.4, w=1.0, l=1.0, t=0.3, depth=1.2, load=3000, added=True)]}
    names = [m.name for m in C.analyse(d)["members"]]
    assert any("แปหลังคาเพิ่มเติม" in n for n in names) and any("ฐานรากเพิ่มเติม" in n for n in names)
    lines = [ln for ln in Q.compute(d)["lines"] if "เพิ่มเติม" in ln["desc"]]
    assert lines and all("สร้างเพิ่มเติม" in (ln.get("note") or "") + (ln.get("basis") or "") for ln in lines)
    assert len(FR.members(d)) >= 3


def test_free_beam_line_edge_to_edge_and_a_cantilever_from_a_chosen_beam(qapp=None):
    """owner 1 Dec: «เส้นคานอิสระ … ในห้อง ให้วางจากริมถึงริม · นอกห้อง (คานยื่น) ให้ระบุความยาว · สอบถามว่ายื่น
    จากคานไหน» — in the calculation and the BOQ, no footing."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel
    from core import wanic_calc as C
    from core import wanic_quantities as Q
    panel = BuildingPanel(_App(Scene()))
    panel.place_room(1.5, 1.5)
    rm = panel.rooms()[0]
    x0, y0, w = float(rm["x"]), float(rm["y"]), float(rm["w"])
    panel.place_free_beam((x0 + 0.5, y0 + 1.0), (x0 + 1.0, y0 + 1.0))          # a short stroke inside
    fb = panel.data()["free"]["beams"][-1]
    hb0 = panel._beam_half(panel.floor)
    assert abs(fb["pts"][0][0] - (x0 + hb0)) < 1e-9 and abs(fb["pts"][1][0] - (x0 + w - hb0)) < 1e-9 and not fb["cant"]
    panel.place_free_beam((x0 + w, y0 + 1.0), (x0 + w + 1.0, y0 + 1.0), length=1.20, level=0)
    cb = panel.data()["free"]["beams"][-1]
    assert cb["cant"] and abs(cb["pts"][1][0] - (x0 + w + panel._beam_half(0) + 1.20)) < 1e-9 and cb["pts"][0][2] == 0.0
    names = [m.name for m in C.analyse(panel.data())["members"]]
    assert any(n.startswith("คานยื่นอิสระ") for n in names)
    assert any("เขียนอิสระ" in ln["desc"] for ln in Q.compute(panel.data())["lines"])
    # owner, 2 Dec: a line drawn a little past the room's edge is still the bay's beam, at the drawn line
    n0 = len(panel.data()["free"]["beams"])
    panel.place_free_beam((x0 - 0.2, y0 + 2.0), (x0 + w + 0.15, y0 + 2.0))
    fb2 = panel.data()["free"]["beams"][-1]
    assert len(panel.data()["free"]["beams"]) == n0 + 1 and not fb2["cant"]
    hb = panel._beam_half(panel.floor)                   # face to face of the beams it meets
    assert abs(fb2["pts"][0][0] - (x0 + hb)) < 1e-9 and abs(fb2["pts"][1][0] - (x0 + w - hb)) < 1e-9
    assert fb2["pts"][0][1] == y0 + 2.0
    # shown in the plan, picked and deleted with a right click (owner, 2 Dec)
    assert any(b_ == fb2 for b_ in panel.floor_free_beams())
    i = panel.free_beam_at(x0 + w / 2, y0 + 2.0)
    assert i is not None and panel.delete_free_beam(i)
    assert len(panel.data()["free"]["beams"]) == n0


def test_added_pieces_read_off_a_box_drawn_in_the_model(qapp=None):
    """owner 1 Dec: «อิงจากการสร้างในโมเดล เช่น ผนังคอนกรีต กว้าง .10 ยาว 2.5 สูง 3» — the size and place as drawn."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    wl = panel.extra_from_box("wall", (1.0, 2.0, 0.0), (3.5, 2.1, 3.0))
    assert wl["t"] == 0.1 and wl["h"] == 3.0 and wl["pts"] == [[1.0, 2.05], [3.5, 2.05]]
    bm = panel.extra_from_box("beam", (0.0, 0.0, 2.6), (0.2, 4.0, 3.0))
    assert (bm["b"], bm["h"]) == (0.2, 0.4) and bm["pts"][0][2] == 3.0


def test_a_free_beam_stops_at_the_face_of_the_beam_it_meets():
    """Owner, 2 Dec: «คานอิสระ … ต้องไม่ล้ำคอนกรีต · ในเครื่องตอนสร้างให้เส้นชนเส้น» — the concrete stops at the faces
    of the beams it meets (another free beam too); the plan draws the line to their centre lines."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    d = panel.data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.8, d=4.8)]
    panel._write(d)
    panel.place_free_beam((2.4, 0.2), (2.4, 4.6))           # across the room, along y
    v = panel.data()["free"]["beams"][-1]
    hb = panel._beam_half(0)
    assert abs(v["pts"][0][1] - hb) < 1e-9 and abs(v["pts"][1][1] - (4.8 - hb)) < 1e-9
    assert v["drawn"][0][1] == 0.0 and v["drawn"][1][1] == 4.8
    panel.place_free_beam((0.3, 1.5), (2.0, 1.5))           # the left bay: up to the first free beam's face
    h = panel.data()["free"]["beams"][-1]
    assert abs(h["pts"][0][0] - hb) < 1e-9 and abs(h["pts"][1][0] - (2.4 - hb)) < 1e-9
    assert h["drawn"][1][0] == 2.4


def test_incremental_update_keeps_the_unchanged_pieces():
    """«อัปเดตเฉพาะส่วนที่เปลี่ยน»: the same model built again matches piece for piece; a changed
    room only changes some pieces, the rest keep their fingerprint."""
    from collections import Counter
    from plugins.wanic_building import BuildingPanel
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    fp = BuildingPanel._fingerprint
    a, _c = B.build(d, ("structure", "roof"))
    b, _c = B.build(d, ("structure", "roof"))
    assert Counter(fp(g) for g in a) == Counter(fp(g) for g in b)
    d["settings"]["roof"] = "hip" if d["settings"].get("roof") != "hip" else "gable"
    c, _c = B.build(d, ("structure", "roof"))
    same = sum((Counter(fp(g) for g in a) & Counter(fp(g) for g in c)).values())
    assert 0 < same < len(c)


def test_tiles_cover_a_plane_with_a_reflex_corner():
    """Owner, 2 Dec (มะนิลา ตัว L/T): a roof plane with a valley corner is concave — its tiles are clipped
    by convex pieces that together cover the whole plane, none lost."""
    def area(pl):
        return abs(sum(pl[i][0] * pl[(i + 1) % len(pl)][1] - pl[(i + 1) % len(pl)][0] * pl[i][1]
                       for i in range(len(pl)))) / 2
    L = [(0, 0), (6, 0), (6, 2), (2, 2), (2, 5), (0, 5)]
    pcs = B._convex_pieces(L)
    assert len(pcs) >= 2 and abs(sum(area(p) for p in pcs) - area(L)) < 1e-9
    assert B._convex_pieces([(0, 0), (1, 0), (1, 1), (0, 1)]) == [[(0, 0), (1, 0), (1, 1), (0, 1)]]


def test_nordic_roof_is_a_steep_gable_with_short_eaves():
    d = B.default_data()
    d["settings"].update(roof="nordic", pitch=30.0, overhang=1.0)
    s = B.settings_of(d)
    assert s["pitch"] >= B.NORDIC_PITCH and s["overhang"] == 1.0     # the eave is the owner's to set
    assert "nordic" in B.ROOF_TYPES


def test_no_eave_soffit_on_floor_one_where_floor_two_goes_on_up():
    """Owner, 3 Dec: a two-storey house — under the upper floor's walls the lower floor has no roof, and no
    soffit; the lower roofs keep theirs."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", name="ห้องนั่งเล่น", x=0, y=0, w=4.0, d=4.0),
                               dict(id="b", name="ห้องนอน", x=4.0, y=0, w=3.5, d=4.0),
                               dict(id="c", name="ห้องครัว", x=0, y=4.0, w=4.0, d=3.0)]
    d["floors"].append(B.new_floor())
    d["floors"][1]["rooms"] = [dict(id="d", name="ห้องนอน 2", x=0, y=0, w=4.0, d=4.0),
                               dict(id="e", name="ห้องนอน 3", x=4.0, y=0, w=3.5, d=4.0)]
    parts = B.soffit_parts(d)
    low = [cells for cells, z in parts if z < 4.0]
    assert low and all(c[1] > 3.0 for cs in low for c in cs)        # only round the kitchen at the back


def test_switches_every_layer_formwork_and_the_two_ticks(monkeypatch):
    """owner, 4 Dec: the footing switch hides every footing and nothing else, the beams never take a footing,
    every material has a named layer, ไม้แบบ is a layer, and the two ticks hide / show everything."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import BuildingPanel
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    for x, y in ((1.5, 1.5), (4.6, 1.4)):
        panel.place_room(x, y)
    panel.build(("structure", "roof"))
    E = B.elements(panel.data())
    names = {k for k, _t, _f in B.VIEW_KINDS}
    for g in B.generated(scene, B.VIEW_PARTS):
        assert B.view_key(g, E["H"], B.floor_lift(E["settings"]))[0] in names, g.name
    panel.open_toggles()
    lst = panel._toggle_list
    items = {lst.item(i).data(Qt.UserRole): lst.item(i) for i in range(lst.count())}

    def kind_of(g):
        return ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind")
    items[("footing", None)].setCheckState(Qt.Unchecked)
    gs = B.generated(scene)
    assert all(g.hidden for g in gs if kind_of(g) == "footing")
    assert not any(g.hidden for g in gs if kind_of(g) != "footing")
    for k, it in items.items():
        if k[0] == "beam":
            it.setCheckState(Qt.Unchecked)
    items[("footing", None)].setCheckState(Qt.Checked)
    assert not any(g.hidden for g in gs if kind_of(g) == "footing")
    # ไม้แบบ: not built yet — ticking builds it on its own layer
    items[("formwork", None)].setCheckState(Qt.Checked)
    assert B.generated(scene, ("formwork",))
    hide_all, show_all = panel._toggle_all
    hide_all.click()
    assert all(g.hidden for g in B.generated(scene, B.VIEW_PARTS))
    show_all.click()
    assert not any(g.hidden for g in B.generated(scene, B.VIEW_PARTS))
    assert not hide_all.isChecked()


def test_room_palette_picks_places_and_furnishes(monkeypatch):
    """owner, 7 Dec: a menu of room types instead of typing — pick, click on the plan, and the room comes with
    its own furniture / fittings; a short wall still takes a door at either edge."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_catalog as CAT
    from plugins.wanic_building import BuildingPanel
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    panel = BuildingPanel(_App(Scene()))
    names = {n for n, _i, _s in B.ROOM_PALETTE}
    assert {"ห้องนอน", "ห้องน้ำ", "ห้องรับประทานอาหาร", "ห้องครัว", "ที่จอดรถ"} <= names
    for nm, _icon, sz in B.ROOM_PALETTE:
        if nm in ("โถงทางเดิน", "บันได"):
            continue
        if CAT.holds_fixtures(nm):          # owner 8 Dec: the rest (store, car park, balcony …) stay empty
            assert CAT.furnish(nm, *sz) or nm.startswith(("ห้องน้ำ", "ห้องครัว", "ห้องซักล้าง")), nm
        else:
            assert CAT.furnish(nm, *sz) == [], nm
    panel.pick_room_type("ห้องรับประทานอาหาร", (3.5, 3.5))
    assert panel.tool() == "room" and panel.room_w.value() == 3.5
    rid = panel.place_room(2.0, 2.0)
    rm = next(r for r in panel.rooms() if r["id"] == rid)
    fx = panel.data()["floors"][0].get("fixtures") or []
    inside = [it["type"] for it in fx if rm["x"] <= it["x"] <= rm["x"] + rm["w"]
              and rm["y"] <= it["y"] <= rm["y"] + rm["d"]]
    assert "DT" in inside
    panel.pick_room_type("ที่จอดรถ", (3.0, 6.0))
    rid = panel.place_room(8.0, 3.0)
    assert not any(it["type"] == "CAR" for it in panel.data()["floors"][0]["fixtures"])   # owner 8 Dec: empty


def test_boq_follows_the_model_shown(monkeypatch):
    """owner, 4 Dec: the BOQ lists only what is in the model and shown — footings alone: the dig, the
    concrete, the formwork and the bars of the footings, nothing of the hidden members."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_quantities as Q
    from core.history import HideCommand
    from plugins.wanic_building import BuildingPanel
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    for x, y in ((1.5, 1.5), (4.6, 1.4)):
        panel.place_room(x, y)
    full = Q.priced(panel.boq_data())                    # nothing built: the whole plan
    panel.build(("structure", "roof"))
    keep = [g for g in B.generated(scene) if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "footing"]
    panel.app.viewport.history.execute(HideCommand([g for g in B.generated(scene) if g not in keep], True))
    assert panel.view_layers() == ["footing"]
    res = Q.priced(panel.boq_data())
    descs = [ln["desc"] for ln in res["lines"]]
    assert any("ขุดดินฐานราก" in t for t in descs)
    assert any(t.endswith("— ฐานราก") and t.startswith("คอนกรีตโครงสร้าง") for t in descs)
    assert any(t.startswith("ไม้แบบหล่อคอนกรีต — ฐานราก") for t in descs)
    assert any(t.startswith("เหล็กเสริม") for t in descs)
    for bad in ("— เสา", "คานคอดิน", "ผนัง", "ฝ้า", "โครงหลังคา", "ดวงโคม", "ประตู"):
        assert not any(bad in t for t in descs), bad
    kg = sum(ln["qty"] for ln in res["lines"] if ln["desc"].startswith("เหล็กเสริม"))
    kg_full = sum(ln["qty"] for ln in full["lines"] if ln["desc"].startswith("เหล็กเสริม"))
    assert 0 < kg < kg_full


def test_shed_roof_soffit_all_round_and_the_lower_part_closed():
    """Owner, 5 Dec «ทรงนี้ อาคารติดกัน 2 หลัง ฝ้าภายนอกไม่เต็ม ดำเนินการให้เต็มด้วยครับ พร้อมอุปกรณ์ยึดครบชุด»:
    a lean-to's soffit runs round the high side and both verges too, the lower building's under its own
    rafters, with its fixings; the lower building's walls are closed up to its roof."""
    import pytest
    d = B.default_data()
    d["settings"].update(roof="shed", pitch=10.0, overhang=1.0)
    rooms = [dict(name="ห้องนอน", x=0, y=0, w=4, d=6), dict(name="ห้องนั่งเล่น", x=4, y=0, w=4, d=6),
             dict(name="ห้องครัว", x=8, y=0, w=4, d=4)]
    d["floors"] = [{"rooms": rooms}]
    cells = [c for cs, _z in B.soffit_parts(d) for c in cs]
    ring = (10.0 * 8.0 + 4.0 * 6.0) - (8.2 * 6.2 + 4.0 * 4.2)    # the eave outline less the walls' outer faces
    assert sum((c[2] - c[0]) * (c[3] - c[1]) for c in cells) == pytest.approx(ring, abs=0.05)
    assert any(c[1] == pytest.approx(-1.0) and c[3] == pytest.approx(-0.1) for c in cells)   # the high side
    d["floors"].append({"rooms": [dict(name="ห้องนอน", x=0, y=0, w=8, d=6)]})
    lines = B.roof_lines(d)
    parts = B.soffit_parts(d, lines)
    assert len(parts) == 2
    low = min(parts, key=lambda p: p[1])
    assert any(c[0] <= 8.1 and c[2] == pytest.approx(13.0) and c[1] == pytest.approx(-1.0) for c in low[0])
    gs = B.soffit_members(d, lines, B.settings_of(d))
    fix = [g for g in gs if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "soffit_fix"]
    assert fix and "ตัวยึดใต้จันทัน" in fix[0].name
    walls = [w for w in B.gable_infill(d, lines) if w.get("wall") and w["wall"]["floor"] == 0]
    assert walls and max(zt for w in walls for _a, zt in w["prof"]) < 4.3


def _mini(roof):
    d = B.default_data()
    d["settings"].update(roof=roof, overhang=0.8)
    d["floors"] = [{"rooms": [dict(name="ห้องนั่งเล่น", x=0, y=0, w=5, d=4), dict(name="ห้องนอน", x=5, y=0, w=4, d=4),
                              dict(name="ห้องครัว", x=0, y=4, w=5, d=4), dict(name="ห้องนอน", x=5, y=4, w=4, d=4)]}]
    return d


def test_minimal_roofs_three_sets():
    """Owner, 6 Dec: 3 minimalist sets — 1 flat lean-to, 2 two levels ≤ 1 m apart, 3 + a car port."""
    for key in ("mini1", "mini2", "mini3"):
        assert key in B.ROOF_TYPES
        s = B.settings_of(_mini(key))
        assert s["roof"] == "shed" and s["pitch"] <= B.MINI_PITCH and s["tile"] == "R7"
        assert s["fascia_h"] >= B.MINI_FASCIA
    one = B.roof_lines(_mini("mini1"))
    assert len(one["rects"]) == 1
    d2 = _mini("mini2")
    two = B.roof_lines(d2)
    assert len(two["rects"]) == 2 and two["split"] == (1, 4.0)
    zs = sorted({round(a[2], 3) for a, _b in two["eave"]})
    assert len(zs) >= 3                                    # the low eave, the upper roof's two
    step = [w for w in B.gable_infill(d2, two) if w.get("wall") and not w["wall"].get("exterior")]
    assert step, "the step between the two levels is closed by its wall"
    # each level its own soffit (owner, 8 Dec «หลังแยกฝ้าภายนอกตั้งแยกกัน»): two parts meeting at the step
    # wall (the slot under the high overhang is closed by boards, see below)
    sp = B.soffit_parts(d2, two)
    assert len(sp) == 2
    ys = sorted((min(c[1] for c in cells), max(c[3] for c in cells)) for cells, _z in sp)
    assert ys[1][0] == pytest.approx(4.0) and ys[0][1] == pytest.approx(4.0)
    # the low roof's rafters run on under the high overhang up to the step wall
    assert any(min(a[1], b[1]) == pytest.approx(4.0, abs=0.05) for a, b in two["rafter"])
    # two independent roofs (owner, 8 Dec «หลังคาแยกกันวัสดุมุง ทุกอย่าง ก็ต้องแยกกันเป็นอิสระ»): each its
    # own covering, caps, purlins, rafters, plates — in the model and on the bill
    groups, _c = B.roof_members(d2)
    for kind in ("skin", "tiles", "rafter", "purlin", "wallplate", "fascia", "cap"):
        for label in ("หลังคาสูง", "หลังคาต่ำ"):
            assert any(label in g.name for g in groups
                       if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == kind), (kind, label)
    for g in groups:                                   # no plate or sheet runs across the step
        if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") in ("skin", "tiles", "wallplate"):
            ys = [v.position.y() for v in g.mesh.vertices]
            assert max(ys) - min(ys) < 6.0, g.name
    from core import wanic_quantities as Q
    lines_ = Q.compute(d2)["lines"]
    sheets = [ln for ln in lines_ if ln["group"] == "roof" and "เหล็กรีดลอน" in ln["desc"] and ln["unit"] == "ตร.ม."]
    assert {ln["desc"].rsplit(" · ", 1)[-1] for ln in sheets} == {"หลังคาสูง", "หลังคาต่ำ"}
    # the slot between them closed with fascia boards (owner, 8 Dec «ปิดช่องหน้าหลังคาด้วยเชิงชาย»), billed
    closing = B.step_closures(two, B.settings_of(d2))
    assert len(closing) == 4                          # under the high fascia, two sides, the low roof's head
    assert any("ปิดช่องระหว่างหลังคาสูงกับหลังคาต่ำ" in ln["desc"] and ln["net"] > 20 for ln in lines_)
    # no soffit (nor its fixings) hidden inside the closed slot
    for cells, _z in B.soffit_parts(d2, two):
        assert all(not (c[1] > 4.0 + 1e-6 and c[3] <= 4.8 + 1e-6 and c[0] < 0 < c[2]) for c in cells)
    # the two planes: the same slope, the upper one up by shed_step (≤ 1.00 m)
    s2 = B.settings_of(d2)
    assert 0.0 < s2["shed_step"] <= B.MINI_STEP_MAX
    d3 = _mini("mini3")
    assert B.ensure_carport(d3) and not B.ensure_carport(d3)          # once
    cp = [r for r in d3["floors"][0]["rooms"] if r["name"] == "ที่จอดรถ"]
    assert cp and cp[0]["x"] == pytest.approx(9.0) and (cp[0]["w"], cp[0]["d"]) == B.CARPORT[1:]
    assert len(B.roof_lines(d3)["rects"]) == 2                       # the house and the car port, one plane


def test_interior_tray_ceiling_led_and_stair_finish_in_model_and_boq():
    """Owner, 7 Dec: ฝ้าหลุม + LED cove, ผิวบันได — in the model and the bill (the same geometry)."""
    from core import wanic_interior as I
    from core import wanic_quantities as Q
    d = B.default_data()
    d["floors"] = [{"rooms": _grid2x2(), "openings": [], "stairs": [{"id": "s1", "x": 1.5, "y": 1.5, "dir": 1}]},
                   {"rooms": _grid2x2(), "openings": [], "stairs": []}]
    E = B.elements(d)
    area, led = I.coffer_quantities(E)
    tr, ri = I.stair_quantities(E)
    assert area > 0 and led > 0 and tr > 0 and ri > 0
    groups, count = B.structure_members(d)
    kinds = {(g.ext or {}).get(B.EXT_KEY, {}).get("kind") for g in groups}
    assert {"coffer", "led_cove", "stair_finish"} <= kinds
    res = Q.compute(d)
    got = {ln["desc"]: ln for ln in res["lines"]}
    assert got[I.COFFER_TEXT]["net"] == pytest.approx(area) and got[I.LED_TEXT]["net"] == pytest.approx(led)
    assert got[I.TREAD_TEXT]["group"] == "stair" and got[I.RISER_TEXT]["net"] == pytest.approx(ri)
    d["settings"]["interior"] = False
    res = Q.compute(d)
    assert not any(ln["desc"] == I.COFFER_TEXT for ln in res["lines"])


def test_window_catalogue_thirty_sets_arch_and_round_in_3d_and_boq():
    """Owner, 6 Dec: «เพิ่มเติมในส่วนประตู หน้าต่างให้ผู้ใช้เลือก» — the chart's 30 sets in 7 families,
    plus an arched and a round window; each builds in 3D and prices in the bill."""
    from core import wanic_catalog as C
    from core import wanic_quantities as Q
    fam = {}
    for c, sp in C.types_of("window"):
        if sp.get("family") and int(c[1:]) < 101:          # the 6 Dec chart (the 10 Dec styles are W101…)
            fam.setdefault(sp["family"], []).append(c)
    assert {k: len(v) for k, v in fam.items()} == {
        "มินิมอล": 5, "คลาสสิก": 5, "ลอฟต์": 5, "คาเฟ่": 3, "บ้านทั่วไป": 5, "ญี่ปุ่น": 4,
        "ทรอปิคอล": 3, "โค้ง-กลม": 2}
    for sp in C.OPENING_TYPES.values():
        sp["name"].encode("cp874")                       # sheet-safe names
    codes = [c for v in fam.values() for c in v]
    ops, x = [], 1.0
    for i, c in enumerate(codes):
        w = C.OPENING_TYPES[c]["w"]
        ops.append({"id": f"o{i}", "type": "window", "style": c, "x": x + w / 2, "y": 0.0})
        x += w + 1.0
    d = B.default_data()
    d["floors"] = [{"rooms": [dict(name="ห้องนั่งเล่น", x=0, y=0, w=round(x + 1), d=6)], "openings": ops}]
    groups, _n = B.structure_members(d)
    names = [g.name for g in groups if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "window"]
    for c in codes:
        assert any(n.startswith(c + " ") for n in names), c
    # the muntins and the curved sets in the bill
    assert C.grid_length(C.OPENING_TYPES["W36"], 0.90, 0.90) == pytest.approx(2 * 0.90 * 2)
    assert "วงกบกลม" in C.opening_extras(C.OPENING_TYPES["W43"], 0.8, 0.8)
    lines = Q.compute(d)["lines"]
    assert any("W36" in ln["desc"] and "ลูกฟักกระจก" in ln["desc"] for ln in lines)
    assert any("W43" in ln["desc"] and "วงกบกลม" in (ln.get("basis") or "") for ln in lines)


def test_split_roof_corners_flush():
    """Owner, 8 Dec «เอาจุดนี้ออก มันโผล่ออกมา ปิดช่องนี้ให้เรียบร้อย»: at the step the high roof's barge, the
    side closure and the fascia meet flush — the barge is cut plumb at the fascia's outer face (no fascia end
    standing out), the side boards reach the same face, the low roof's barge stops at the step line."""
    groups, _c = B.roof_members(_mini("mini2"))

    def ext(name):
        out = []
        for g in groups:
            if str(g.name).startswith(name):
                ys = [v.position.y() for v in g.mesh.vertices]
                out.append((round(min(ys), 3), round(max(ys), 3)))
        return out
    fascia_hi = max(b for a, b in ext("เชิงชาย · ") if 4.5 < a and b < 5.0)
    hi_barge = [e for e in ext("ปั้นลม · ") if e[0] < 0]
    lo_barge = [e for e in ext("ปั้นลม · ") if e[0] > 3]
    assert hi_barge and all(b == pytest.approx(fascia_hi, abs=1e-3) for _a, b in hi_barge)
    assert lo_barge and all(a == pytest.approx(4.0, abs=1e-3) for a, _b in lo_barge)
    sides = ext("ปั้นลมปิดข้างช่องหลังคา")
    assert len(sides) == 2 and all(a == pytest.approx(4.0) and b == pytest.approx(fascia_hi, abs=1e-3)
                                   for a, b in sides)


def test_minimal_set_four_siding_and_door_canopy():
    """Owner, 8 Dec (MB Design House references): set 4 — two levels like set 2, the wall under the roof clad
    in wood-look boards, a canopy over each outside door; both on the bill."""
    from core import wanic_quantities as Q
    assert "mini4" in B.ROOF_TYPES and B.MINIMAL["mini4"] in B.SPLIT_SETS
    d = _mini("mini4")
    d["floors"][0]["openings"] = [{"room_a": 0, "kind": "door", "x": 2.5, "y": 0.0}]
    s = B.settings_of(d)
    assert s["roof"] == "shed" and s.get("siding") and s.get("canopy")
    assert len(B.roof_lines(d)["rects"]) == 2
    gs = B.build(d)[0]
    kinds = [(g.ext or {}).get(B.EXT_KEY, {}).get("kind") for g in gs]
    assert kinds.count("canopy") == 1
    assert any("กรุไม้ฝาลายไม้" in g.name for g in gs)
    r = Q.compute(d)
    lines = r["lines"]
    sid = [ln for ln in lines if B.SIDING_TEXT in ln["desc"]]
    can = [ln for ln in lines if B.CANOPY_TEXT in ln["desc"]]
    assert sid and sid[0]["net"] > 1.0 and sid[0]["lab_code"] == "2.2.1"
    assert can and can[0]["net"] > 1.0 and can[0]["lab_code"] == "2.1.8"
    # and on the elevations (the 2-D as the 3-D)
    from core import wanic_drawings as D
    texts = " ".join(t for sh in D.build_set(d, {"project": "บ้าน"}, ("A",)) if sh.title.startswith("รูปด้าน")
                     for t in sh.texts())
    assert "กรุไม้ฝาสำเร็จรูปลายไม้" in texts and "กันสาดเมทัลชีท" in texts


def test_a_free_standing_car_port_beside_any_house():
    """Owner, 8 Dec: every roof type may have a car port, asked, standing apart from the house — in the
    model, clear of the house's eave, and on the bill."""
    from core import wanic_carport as CP
    from core import wanic_quantities as Q
    d = _mini("hip")
    assert CP.layout(d) is None and not [g for g in B.build(d)[0] if "โรงจอดรถ" in g.name]
    d["settings"]["carport"] = "2"
    L = CP.layout(d)
    s = B.settings_of(d)
    assert L["x0"] - CP.OVER - float(s["overhang"]) >= 9.0 + CP.CLEAR - 1e-6    # apart from the house
    assert abs(L["x0"] - 9.0 - CP.GAP) < 1e-6 and abs(L["gap"] - 4.5) < 1e-6   # owner «ห่างประมาณ 4-5 เมตร»
    d["settings"]["carport_gap"] = 3.0
    assert abs(CP.layout(d)["x0"] - 12.0) < 1e-6
    d["settings"]["carport_gap"] = 0.5                                          # never under the eave
    assert CP.layout(d)["x0"] - CP.OVER - float(s["overhang"]) >= 9.0 + CP.CLEAR - 1e-6
    d["settings"].pop("carport_gap")
    assert len(L["xs"]) == 3 and len(B.buildings(d)) == 1                        # not a room of the plan
    gs = [g for g in B.build(d)[0] if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "carport"]
    assert len(gs) >= 6 and any("ระแนง" in g.name for g in gs)
    lines = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any(CP.SHEET_TEXT in t for t in lines) and any("โรงจอดรถ 2 คัน: งานขุดดิน" in t for t in lines)
    d["settings"]["carport"] = "1"
    assert len(CP.layout(d)["xs"]) == 2 and CP.quantities(d)["cars"] == 1


def test_the_bill_split_per_building_and_the_car_port_drawn():
    """Owner, 8 Dec «ดำเนินการข้อจำกัดให้ครบ แยก BOQ ออกแต่ละอาคาร»: the car port on either side, its own
    BOQ (the house's without it, the two adding up to the whole), priced where the commerce lists have no
    row, on the site plan and on its own detail sheet."""
    from core import wanic_carport as CP
    from core import wanic_drawings as D
    from core import wanic_quantities as Q
    from core import wanic_std2569 as S
    d = _mini("gable")
    d["settings"]["carport"] = "1"
    right = CP.layout(d)
    d["settings"]["carport_side"] = "left"
    left = CP.layout(d)
    assert right["x0"] > 9.0 and left["x0"] + left["W"] < 0.0
    parts = Q.boq_parts(d)
    assert [lab for lab, _d in parts] == ["อาคารหลัก", "โรงจอดรถ"]
    whole = Q.compute(d)["lines"]
    house, cp = (Q.compute(sd)["lines"] for _lab, sd in parts)
    assert len(house) + len(cp) == len(whole)
    assert cp and all(CP.TAG in ln["desc"] for ln in cp) and not any(CP.TAG in ln["desc"] for ln in house)
    assert any("เหล็กเสริม DB12" in ln["desc"] for ln in cp)
    for key in (f"{CP.SHEET_TEXT} (วัสดุ)", CP.STOP_TEXT, CP.MESH_TEXT):
        assert S.MARKET_REF[key] > 0 and Q.prices_of(d)[key] == S.MARKET_REF[key]
    sheets = D.build_set(d, {"project": "บ้าน"}, ("A",))
    det = [s for s in sheets if s.title == "แบบขยายโรงจอดรถ"]
    assert det and "รูปด้านข้างโรงจอดรถ" in det[0].texts()
    site = next(s for s in sheets if s.title.startswith("ผังบริเวณ"))
    assert "โรงจอดรถ 1 คัน" in site.texts()


def test_the_car_port_calculated_cut_three_cars_and_the_summary_of_buildings():
    """Owner, 8 Dec «ทำให้ครบทั้งหมดก่อน»: the car port in the calc book (purlin, beam, column, footing, the
    wind's lift), its bars in the cutting list as in the BOQ, a size for three cars, and one page adding up
    every building's bill."""
    from core import wanic_calc as C
    from core import wanic_carport as CP
    from core import wanic_cutting as K
    from core import wanic_quantities as Q
    from core import wanic_takeoff as T
    d = _mini("gable")
    d["settings"]["carport"] = "3"
    L = CP.layout(d)
    assert L["W"] == 8.5 and len(L["xs"]) == 4
    assert max(b - a for a, b in zip(L["xs"], L["xs"][1:])) <= CP.BAY + 1e-9
    ms = [m for m in C.analyse(d)["members"] if m.group == "carport"]
    names = " ".join(m.name for m in ms)
    for w in ("แป", "คาน", "เสา", "ฐานราก", "แรงยก"):
        assert w in names
    assert all(m.ok for m in ms)
    E = B.elements(d)
    E["_data"] = d
    cut = [it for it in K.items(E) if it.group == "โรงจอดรถ"]
    db12 = sum(it.length * it.count for it in cut if it.size == "DB12")
    assert cut and db12 == pytest.approx(CP.quantities(d)["db12_m"], abs=0.01 * sum(it.count for it in cut))
    d["settings"]["carport"] = "1"
    each = [(lab, Q.priced(sd)) for lab, sd in Q.boq_parts(d)]
    rows = Q.parts_summary(each)
    assert [r[0] for r in rows] == ["อาคารหลัก", "โรงจอดรถ", "รวมทุกอาคาร"]
    assert rows[-1][3] == pytest.approx(rows[0][3] + rows[1][3])
    assert "รวมทุกอาคาร" in Q.parts_summary_csv(rows)
    assert T.parts_summary_xlsx_bytes(rows)[:2] == b"PK"


def test_the_car_port_in_keeping_with_the_house_and_the_minimal_look():
    """Owner, 8 Dec «บ้านทรงมินิมอลจัดให้สวยตามภาพ · โรงจอดรถให้กลมกลืนกับทรงหลังคาบ้าน»: a lean-to like a
    minimal house's (its pitch, its roof colour, its tall white fascia, white posts), a gable in the tile
    colour for a gable/hip house; the minimal house white on a grey plinth under a light grey roof."""
    from core import wanic_carport as CP
    from core.wanic_catalog import tile_color
    d = _mini("mini4")
    d["settings"]["carport"] = "1"
    s = B.settings_of(d)
    L = CP.layout(d)
    assert L["style"] == "shed" and L["pitch"] == s["pitch"] and L["fascia_h"] == s["fascia_h"]
    assert L["look"]["roof"] == tuple(tile_color(s)) == (0.80, 0.81, 0.82)
    assert L["look"]["frame"][0] > 0.9                       # white posts
    gs = B.build(d)[0]
    kinds = [(g.ext or {}).get(B.EXT_KEY, {}).get("kind") for g in gs]
    assert "plinth" in kinds
    ext = [g for g in gs if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "plaster"
           and "ภายนอก" in g.name]
    assert ext and all(g.material and g.material["color"] == B.MINI_WHITE for g in ext)
    d = _mini("hip")
    d["settings"]["carport"] = "2"
    L = CP.layout(d)
    hs = B.settings_of(d)
    assert L["style"] == "gable" and L["breaks"] == [L["D"] / 2]
    assert L["look"]["roof"] == tuple(tile_color(hs)) and L["beam_lbl"].startswith("H")
    prof = CP.profile(L)
    assert prof[1][1] > prof[0][1] and prof[1][1] > prof[-1][1]      # the ridge in the middle
    assert CP.quantities(d)["gutter"] == pytest.approx(2 * (L["W"] + 2 * CP.OVER))


def _l_house(roof):
    """The owner's video house (8 Dec): an L — a long back block and a front wing with a porch beside it."""
    d = B.default_data()
    d["settings"].update(roof=roof, pitch=10.0, overhang=1.0, shed_drain="front")
    d["floors"] = [{"rooms": [dict(name="ห้องนั่งเล่น", x=0, y=4, w=8, d=5), dict(name="ห้องนอน", x=8, y=4, w=4, d=5),
                              dict(name="ห้องนอน", x=0, y=0, w=4, d=4), dict(name="ระเบียง", x=4, y=0, w=4, d=4)],
                    "openings": [{"type": "door", "x": 6.0, "y": 4.0}, {"type": "door", "x": 10.0, "y": 4.0},
                                 {"type": "door", "x": 12.0, "y": 6.5}, {"type": "window", "x": 2.0, "y": 0.0}]}]
    return d


@pytest.mark.parametrize("roof", ["shed", "mini1", "mini2", "mini4"])
def test_the_eave_soffit_runs_all_round_an_l_house(roof):
    """Owner, 8 Dec «ฝ้าภายนอกไม่ครบ»: every point under the roof's overhang, outside the walls, has a soffit —
    the inner corner of the L too, where a split roof's high level runs on past the end of the low one."""
    d = _l_house(roof)
    s = B.settings_of(d)
    L = B.roof_lines(d)
    cells = [c for cs, _z in B.soffit_parts(d, L, s) for c in cs]
    rooms = d["floors"][0]["rooms"]
    ov = s["overhang"]
    miss = []
    for i in range(-8, 60):
        for j in range(-8, 60):
            x, y = i * 0.25, j * 0.25
            if any(r["x"] - 0.1 <= x <= r["x"] + r["w"] + 0.1 and r["y"] - 0.1 <= y <= r["y"] + r["d"] + 0.1
                   for r in rooms):
                continue
            if not any(r[0] - ov <= x <= r[2] + ov and r[1] - ov <= y <= r[3] + ov for r in L["rects"]):
                continue
            if not any(c[0] <= x <= c[2] and c[1] <= y <= c[3] for c in cells):
                miss.append((x, y))
    assert miss == []


def test_the_step_closures_stop_where_the_low_roof_ends():
    """Owner, 8 Dec «หลังคา มีวัสดุที่เกินมา»: the boards closing the slot between the two levels run only as
    long as the low roof (± its overhang) — none hanging under the high eave past the inner corner."""
    d = _l_house("mini2")
    s = B.settings_of(d)
    L = B.roof_lines(d)
    (_h, _hi), (_l, lo) = B.split_roof_lines(L, s)
    x_end = max(r[2] for r in lo["rects"]) + s["overhang"]
    gs = B.step_closures(L, s)
    assert gs
    for g in gs:
        xs = [v.position.x() for v in g.mesh.vertices]
        assert max(xs) <= x_end + 0.03, g.name


def test_only_the_main_entrance_takes_a_canopy():
    """Owner, 8 Dec (MB references, «วัสดุที่เกินมา»): one canopy, over the front door — none over the side and
    back doors."""
    d = _l_house("mini4")
    E = B.elements(d)
    ids = B.canopy_doors(E)
    fronts = [op for wl in E["walls"] if wl["floor"] == 0 and wl.get("exterior") and (wl.get("out") or (0, 0))[1] < -0.5
              for op in wl["openings"] if op.get("type", "door") != "window"]
    assert len(ids) <= 1 and (not fronts or ids == {id(fronts[0])} or len(ids) == 1)
    gs = B.build(d)[0]
    assert sum(1 for g in gs if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "canopy"
               and str(g.name).startswith("กันสาดหน้าประตู")) <= 1


@pytest.mark.parametrize("code", ["D23", "D23B", "D24", "D28", "D35"])
def test_the_ready_made_minimal_houses(code):
    """Owner, 8 Dec «มินิมอลต้องเป็นแบบนี้ จัดชุดมาได้เลย» (MB D23 D24 D28 D35): the plan, the split lean-to with
    the wood-look band, the entry frame with its slats beside the round window, three fins and a vent on the
    band, the porch (car port) under a canopy roof of its own — the house roof stops at it, no ceiling under
    it, the wall behind it closed up to the roof — the same pieces on the bill and the front elevation."""
    from core import wanic_minimal as MN
    from core import wanic_quantities as Q
    d = MN.set_data(code)
    s = B.settings_of(d)
    assert s["roof"] == "shed" and s.get("minimal") == 4 and s.get("siding")
    rooms = d["floors"][0]["rooms"]
    porch = [r for r in rooms if MN.is_canopied(r)]
    assert porch
    L = B.roof_lines(d)
    for r in porch:
        cx, cy = r["x"] + r["w"] / 2, r["y"] + r["d"] / 2
        assert not any(q[0] < cx < q[2] and q[1] < cy < q[3] for q in L["rects"])
    kit = MN.KITS[code]
    kinds = {pc["kind"] for pc in MN.pieces(d)}
    want = {"frame", "slats", "board", "ring", "porch_roof"} | ({"fins"} if kit["fins"] else set()) | \
        ({"vent"} if kit["vent"] else set()) | ({"breeze"} if any(r["name"] == "ระเบียง" for r in porch) else set())
    assert kinds == want
    assert len([pc for pc in MN.pieces(d) if pc["kind"] == "slats"]) == (2 if kit["slats"] == "both" else 1)
    # the frame stands round the set's own feature window
    fr = MN.front_room(d)
    ops = d["floors"][0]["openings"]
    assert any(o.get("style") == kit["feature"] and abs(o["y"] - fr["y"]) < 1e-6
               and fr["x"] < o["x"] < fr["x"] + fr["w"] for o in ops)
    gs = B.build(d)[0]
    names = [str(g.name) for g in gs]
    show = {"frame": "ซุ้มกรอบหน้า", "slats": "ระแนงไม้ตกแต่ง", "fins": "ครีบตั้งตกแต่ง", "vent": "ช่องระบายอากาศ",
            "porch_roof": "หลังคาระเบียง", "board": "แผ่นผนังไม้หลังระแนง", "ring": "ขอบไม้หน้าต่างกลม",
            "breeze": "เสาบล็อกช่องลม"}
    for k in want:
        assert any(x.startswith(show[k]) for x in names), k
    E = B.elements(d)
    assert all(B.ceiling_on(E, r, 0) == "none" for r in porch)
    # the wall behind the porch closed up to the roof
    inf = B.gable_infill(d, L)
    back = [i for i in inf for r in porch if r["name"] != "ที่จอดรถ"
            if abs(i["p0"][1] - (r["y"] + r["d"])) < 0.2 and abs(i["p1"][1] - i["p0"][1]) < 1e-6
            and min(i["p0"][0], i["p1"][0]) < r["x"] + r["w"] - 0.1 and max(i["p0"][0], i["p1"][0]) > r["x"] + 0.1]
    assert back or all(r["name"] == "ที่จอดรถ" for r in porch)
    lines = Q.compute(d)["lines"]
    texts = [MN.FRAME_TEXT, MN.FRAME_PAINT_TEXT, MN.SLAT_TEXT, MN.ROOF_TEXT, MN.ROOF_STEEL_TEXT,
             MN.ROOF_SOFFIT_TEXT, MN.ROOF_FASCIA_TEXT, MN.ROOF_FLASH_TEXT]
    texts += [MN.FIN_TEXT] if kit["fins"] else []
    texts += [MN.VENT_TEXT] if kit["vent"] else []
    texts += [MN.BOARD_TEXT, MN.RING_TEXT, MN.STEP_TEXT] if code != "D28" else [MN.BOARD_TEXT, MN.RING_TEXT]
    texts += [MN.BREEZE_TEXT] if "breeze" in want else []
    for text in texts:                                  # «ถอด BOQ ได้ทุกรายการ»: every piece on its own line
        assert any(ln["desc"] == text and ln["net"] > 0 for ln in lines), text
    from core import wanic_drawings as D
    front = [sh for sh in D.build_set(d, {"project": "บ้าน"}, ("A",)) if sh.title.startswith("รูปด้านหน้า")]
    tx = " ".join(t for sh in front for t in sh.texts())
    assert "ซุ้มกรอบหน้า" in tx and "หลังคาระเบียง" in tx


def test_the_muji_j11_set():
    """Owner, 8 Dec (MB J11 «Muji เจแปน»): one gable of sage tiles over the whole plan (gable ends at the
    sides), white walls, the front bedroom's frame filled with oak slats round a round window in a white ring,
    a breeze-block pier at each front corner of the porch, a low skirt of the same tiles over the porch and
    wood-look steps; locked like the other sets; every piece on the bill and on the front elevation."""
    from core import wanic_minimal as MN
    from core import wanic_quantities as Q
    d = MN.set_data("J11")
    s = B.settings_of(d)
    assert s["roof"] == "gable" and not s.get("minimal") and s["tile_color"] == "เขียวเซจ" and MN.active(d)
    L = B.roof_lines(d)
    ridge = L["ridge"][0]
    assert abs(ridge[0][1] - ridge[1][1]) < 1e-6 and abs(ridge[0][0] - ridge[1][0]) > 5    # along the 7 m
    ps = MN.pieces(d)
    kinds = [pc["kind"] for pc in ps]
    assert sorted(set(kinds)) == ["board", "breeze", "frame", "porch_roof", "ring", "slats"]
    assert kinds.count("breeze") == 2
    sk = [pc for pc in ps if pc["kind"] == "porch_roof"][0]
    assert sk.get("skirt") and sk["u"] == (0.0, -1.0)
    ev = min(L["eave"], key=lambda e: e[0][1])
    tops = [z for _w, pts in sk["prisms"] for _s, z in pts]
    assert max(tops) <= ev[0][2] + 0.25 and min(tops) < ev[0][2] - 0.3      # tucked under, on down past the eave
    d["settings"]["roof"] = "hip"
    assert B.settings_of(d)["roof"] == "gable"           # locked
    d["settings"]["roof"] = "gable"
    gs = B.build(d)[0]
    names = [str(g.name) for g in gs]
    for nm in ("ชายหลังคาคลุมระเบียง", "ระแนงไม้ตกแต่ง", "ขอบหน้าต่างกลม", "เสาบล็อกช่องลม", "ซุ้มกรอบหน้า"):
        assert any(x.startswith(nm) for x in names), nm
    lines = Q.compute(d)["lines"]
    for text in (MN.SKIRT_TEXT, MN.SKIRT_STEEL_TEXT, MN.SLAT_TEXT, MN.BOARD_TEXT, MN.RING_WHITE_TEXT,
                 MN.BREEZE_TEXT, MN.STEP_TEXT, MN.FRAME_TEXT):
        assert any(ln["desc"] == text and ln["net"] > 0 for ln in lines), text
    assert not any(ln["desc"] == MN.ROOF_TEXT for ln in lines)
    from core import wanic_drawings as D
    front = [sh for sh in D.build_set(d, {"project": "บ้าน"}, ("A",)) if sh.title.startswith("รูปด้านหน้า")]
    tx = " ".join(t for sh in front for t in sh.texts())
    assert "ชายหลังคาคลุมระเบียง" in tx


def test_the_panel_lays_a_ready_made_minimal_house(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from plugins.wanic_building import BuildingPanel
    from core import wanic_minimal as MN
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    assert panel.house_set.count() == len(MN.SETS)
    d = panel.load_house_set("D24")
    assert d and len(panel.rooms()) == len(MN.SETS["D24"][1])
    s = B.settings_of(panel.data())
    assert s.get("minimal") == 4 and s.get("house_set") == "D24"


def test_every_minimal_set_is_its_own_and_locked():
    """Owner, 8 Dec «ล็อครูปแบบไว้เลยว่าชุดอะไร» + «ออกแบบให้เหมือนที่สุด ทั้งสี ยื่น วัสดุ»: every set as its
    reference — white walls, oak wood, light grey roof, the round window in a wood ring — its own plan (D23 ฟ้า:
    the D23 plan in blue-grey), its roof and colours held while locked, free once unlocked."""
    from core import wanic_minimal as MN
    plans = {}
    for code in MN.SETS:
        d = MN.set_data(code)
        rooms = tuple(sorted((r["name"], r["x"], r["y"], r["w"], r["d"]) for r in d["floors"][0]["rooms"]))
        plans.setdefault(rooms, []).append(code)
        assert MN.KITS[code]["feature"] == "W43"
        assert MN.KITS[code]["tile"] == ("เขียวเซจ" if code == "J11" else "เทาอ่อน")
    assert sorted(map(sorted, plans.values())) == [["D23", "D23B"], ["D24"], ["D28"], ["D35"], ["J11"]]
    assert B.band_paint({"house_set": "D23B"})["color"] != B.band_paint({"house_set": "D23"})["color"]
    d = MN.set_data("D23")
    d["settings"].update(roof="gable", tile_color="แดงอิฐ")
    s = B.settings_of(d)
    assert s.get("minimal") == 4 and s["tile_color"] == "เทาอ่อน"
    d["settings"]["set_lock"] = False
    s = B.settings_of(d)
    assert s["roof"] == "gable" and s["tile_color"] == "แดงอิฐ"


def test_the_panel_shows_and_holds_the_locked_set(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from plugins.wanic_building import BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    panel.load_house_set("D35")
    assert panel.set_lock.isChecked() and "D35" in panel.set_name.text()
    assert B.settings_of(panel.data()).get("minimal") == 4
    # owner 27 Dec «ทุกทรงหลังคา … ให้สามารถเปลี่ยนได้»: choosing another roof frees the set and takes the roof
    i = panel.roof.findData("gable")
    panel.roof.setCurrentIndex(i)
    assert panel.data()["settings"]["set_lock"] is False and "ปลดล็อก" in panel.set_name.text()
    assert B.settings_of(panel.data()).get("roof") == "gable"


def test_a_car_port_room_lies_on_the_ground():
    """D28 as its reference: the car port's floor is a slab on the ground (0.10 m over it), not at the
    raised house floor, and the ground beam along its open edges goes down with it — a car drives in."""
    from core import wanic_minimal as MN
    d = MN.set_data("D28")
    E = B.elements(d)
    lift = B.floor_lift(B.settings_of(d))
    park = [e for e in E["slabs"] if e["room"]["name"] == "ที่จอดรถ"][0]
    assert abs(park["drop"] - (lift - B.CARPORT_ABOVE)) < 1e-9 and park["mark"] == B.ROLE_DEFAULT["S1"]
    rm = park["room"]
    low = [e for e in E["beams"] if e["level"] == 0 and e["z"] < 0]
    assert low and all(abs(e["z"] + park["drop"]) < 1e-9 for e in low)
    # the open front edge is down; the edge against the living room stays at the floor
    assert any(e["p0"][1] == rm["y"] == e["p1"][1] for e in low)
    assert not any(e["p0"][0] == e["p1"][0] == rm["x"] + rm["w"] for e in low)


@pytest.mark.parametrize("roof", ["shed", "mini1", "mini2", "mini4"])
def test_no_two_gable_studs_stand_in_one_place(roof):
    """Owner, 25 Dec «เหล็กซ้อนกันหลายจุด ให้มี 1 อัน»: where two under-roof walls meet at a corner, one stud."""
    for d in (_mini(roof), _l_house(roof)):
        st = B.gable_studs(d)
        for i, a in enumerate(st):
            for b in st[i + 1:]:
                assert not (abs(a["x"] - b["x"]) < (a["a"] + b["a"]) / 2 - 1e-6
                            and abs(a["y"] - b["y"]) < (a["a"] + b["a"]) / 2 - 1e-6), (a, b)
