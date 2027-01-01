# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข้อ 61 (owner, 20 Dec): «WANIC สร้างทีละส่วน» — icons from the grid and the piles to the roof; a click puts
that part in the model (the building designed and built the first time, the rest kept hidden), a second click
takes it out; nothing deleted, all undoable."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox

from core import wanic_building as B
from core.scene import Scene
from tests.test_wanic_building import _App

_app = QApplication.instance() or QApplication([])


def _setup(monkeypatch):
    from plugins.wanic_build_bar import BuildBar
    from plugins.wanic_building import BuildingPanel
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    scene = Scene()
    app = _App(scene)
    win = QMainWindow()
    app.window = win
    panel = BuildingPanel(app)
    win._wanic_building = panel
    for x, y in ((1.5, 1.5), (4.6, 1.4)):
        panel.place_room(x, y)
    bb = BuildBar(app)
    bar = bb.build()
    return app, panel, bb, bar, win


def _shown(bb, kinds):
    kind = bb._kind_of()
    return [g for g in bb._groups() if kind(g) in kinds and not g.hidden]


def test_the_icons_grid_to_roof(monkeypatch):
    from plugins import wanic_build_bar as WB
    app, panel, bb, bar, win = _setup(monkeypatch)
    keys = [s[0] for s in WB.STEPS if s]
    assert keys[:3] == ["grid", "pile", "footing"] and "roof" in keys and keys.index("roof_frame") < keys.index("roof")
    assert len(bar.actions()) == len(keys) + 1                       # and one separator
    assert all(not bb.actions[k].icon().isNull() for k in keys)
    assert bar.objectName() == WB.OBJECT_NAME


def test_a_click_builds_that_part_only_then_takes_it_out(monkeypatch):
    app, panel, bb, bar, win = _setup(monkeypatch)
    assert not bb._groups()
    bb.actions["column"].setChecked(True)                           # builds the building, shows the columns
    assert bb._groups()
    kind = bb._kind_of()
    shown = [g for g in bb._groups() if not g.hidden]
    assert shown and all(kind(g) in ("column", "stair_post") for g in shown)
    bb.actions["footing"].setChecked(True)
    assert _shown(bb, ("footing",))
    bb.actions["roof"].setChecked(True)
    assert _shown(bb, ("tiles", "skin", "fascia"))
    bb.actions["column"].setChecked(False)
    assert not _shown(bb, ("column",))
    app.viewport.history.undo()                                      # undoable
    assert _shown(bb, ("column",))
    bb.run("all")
    assert not [g for g in B.generated(app.scene, B.VIEW_PARTS) if g.hidden]
    assert all(a.isChecked() for k, a in bb.actions.items() if a.isCheckable())


def test_ceiling_and_the_trades_have_their_own_buttons(monkeypatch):
    """Owner, 25 Dec «เพิ่มเติม ให้มีฝ้า และ จุดอื่น ๆ ด้วยครับ จะได้ดูง่ายขึ้น»."""
    from plugins import wanic_build_bar as WB
    app, panel, bb, bar, win = _setup(monkeypatch)
    keys = [s[0] for s in WB.STEPS if s]
    for k in ("ceiling", "electric", "plumbing", "aircon", "site"):
        assert k in keys and keys.index("roof") < keys.index(k) < keys.index("rebar")
    bb.actions["ceiling"].setChecked(True)
    kind = bb._kind_of()
    shown = [g for g in bb._groups() if not g.hidden]
    assert shown and all(kind(g) in WB.CEILING for g in shown)


def test_hide_what_is_selected_then_bring_it_back(monkeypatch):
    """Owner, 25 Dec «กดเลือก วัสดุ และ กดปุ่มให้หาย กดอีกที่ให้ปรากฎ»."""
    app, panel, bb, bar, win = _setup(monkeypatch)
    assert "hide_sel" in bb.actions
    bb.actions["all"].trigger()
    g = next(g for g in bb._groups() if not g.hidden)
    app.scene.selection.clear()
    app.scene.selection.add(g)
    assert bb.hide_or_show() == 1 and g.hidden
    assert bb.hide_or_show() == -1 and not g.hidden          # nothing selected: back again
    assert bb.hide_or_show() == 0                            # nothing hidden by it: only a hint


def test_boxing_camp_and_football_pitch_buttons(monkeypatch):
    """Owner 29 Dec «เพิ่มปุ่มสร้าง ค่ายมวย กับ สนามฟุตบอล»: two icons on the bar; each opens its building's window
    ticked on, the football one on the 11-a-side pitch."""
    app, panel, bb, bar, win = _setup(monkeypatch)
    assert not bb.actions["boxing"].icon().isNull() and not bb.actions["football"].icon().isNull()
    assert bb.actions["boxing"].text() == "ค่ายมวย" and bb.actions["football"].text() == "สนามฟุตบอล"
    bx = bb.open_building("boxing", run=False)
    assert bx.on.isChecked()
    fb = bb.open_building("football", run=False)
    assert fb.on.isChecked() and fb.court.currentData() == "football"


def test_ok_builds_the_camp_or_the_pitch_without_a_house(monkeypatch):
    """«กดแล้วโมเดลสร้าง ใช่หรือไม่» (owner 29 Dec): OK in the window opened from the bar puts the building in the
    model at once, also in an empty job (no rooms)."""
    from PySide6.QtWidgets import QDialog
    from plugins.wanic_build_bar import BuildBar
    from plugins.wanic_building import BuildingPanel, DomeDialog
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    for key, kind in (("boxing", "boxing"), ("football", "dome")):
        scene = Scene()
        app = _App(scene)
        win = QMainWindow()
        app.window = win
        panel = BuildingPanel(app)
        win._wanic_building = panel
        bb = BuildBar(app)
        bb.build()

        def ok(self):
            if isinstance(self, DomeDialog):
                self.sp["runoff"].setValue(3.0)          # the user's own run-off (never filled in by the program)
            self.save()
            return QDialog.Accepted
        monkeypatch.setattr(QDialog, "exec", ok)
        bb.open_building(key)
        gs = B.generated(scene)
        assert gs, key
        assert any(((g.ext or {}).get(B.EXT_KEY) or {}).get("part") == kind or kind in str(g.name) or
                   "ค่ายมวย" in str(g.name) or "โดม" in str(g.name) for g in gs), key


def test_rebar_of_a_self_built_set_calculates_it_first(monkeypatch):
    """Owner 1 Jan «เหล็กเสริมไม่แสดง»: pieces built one by one had no bars and the icon only said «no rooms»; now
    the set is calculated (built again from the result) and the bars are shown."""
    from plugins.wanic_build_bar import BuildBar
    from plugins.wanic_building import BuildingPanel
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    app = _App(Scene())
    win = QMainWindow()
    app.window = win
    panel = BuildingPanel(app)
    win._wanic_building = panel
    sb = SelfBuildPanel(app)
    win._wanic_selfbuild = sb
    sb.types.buttons()[0].setChecked(True)
    sb.make()
    for part in ("footing", "column", "beam"):
        sb.show_part(part)
        sb.where.setCurrentIndex(1) if part != "beam" else None
        sb.make()
    bb = BuildBar(app)
    bb.build()
    assert not bb._designed() and bb._from_selfbuild()
    bb.run("rebar")
    assert bb._designed() and panel.rebar_btn.isChecked()
    assert any(getattr(g, "name", "").startswith(("เหล็ก", "DB", "RB")) or "rebar" in str((g.ext or {})).lower()
               for g in app.scene.groups if not g.hidden)
