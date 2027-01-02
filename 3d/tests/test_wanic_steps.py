# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Owner 2 Jan «ให้เพิ่มปุ่มการทำงานทุกปุ่ม รัน 1 2 3 ทุกงาน ว่าเริ่มงานจากจุดไหน»: every button of every working panel
has its step number, the plan finds all its buttons, and the order is written on top."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")

import re

import pytest


def _panels():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import json
    from core.history import History, SetPluginDataCommand
    from core.scene import Scene

    class _Vp:
        def __init__(self, scene):
            self.scene, self.history, self.flashed = scene, History(scene), []

        def update(self):
            pass

        def flash_status(self, *a, **k):
            self.flashed.append(a)

    class _App:
        def __init__(self, scene, key):
            self.scene, self.viewport, self.window, self.key = scene, _Vp(scene), object(), key

        def document_data(self, default=None):
            v = (getattr(self.scene, "plugin_data", {}) or {}).get(self.key)
            return default if v is None else json.loads(json.dumps(v))

        def set_document_data(self, value):
            self.viewport.history.execute(SetPluginDataCommand(self.key, value))
    from plugins.wanic_building import BuildingPanel
    from plugins.wanic_rc import RCPanel
    from plugins.wanic_road import RoadPanel
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    from plugins.wanic_survey import SurveyPanel
    return [SurveyPanel(), BuildingPanel(_App(Scene(), "wanic_building")), RoadPanel(_App(Scene(), "wanic_road")),
            RCPanel(_App(Scene(), "wanic_rc")), SelfBuildPanel(_App(Scene(), "wanic_selfbuild"))]


def test_every_button_has_its_step():
    from PySide6.QtWidgets import QLabel, QPushButton
    for w in _panels():
        assert w.steps_missing == [], (type(w).__name__, w.steps_missing)   # the plan matches every button it names
        bs = [b for b in w.findChildren(QPushButton) if b.text().strip()]
        assert bs and all(b.property("wanic_step") for b in bs), type(w).__name__
        for b in bs:
            assert re.match(r"^[ก-ฮ]?\d+(\.\d+)*\.? ", b.text()), b.text()
            assert b.toolTip().startswith("ขั้นที่ "), b.text()
        assert any(lb.objectName() == "wanic_steps_banner" for lb in w.findChildren(QLabel)), type(w).__name__


def test_the_steps_of_the_land_tab_and_of_the_survey_banner():
    from PySide6.QtWidgets import QPushButton
    sp = _panels()[0]
    tx = {b.text() for b in sp.findChildren(QPushButton)}
    assert "1.1 📎 แนบเอกสารที่ดิน…" in tx and "3. คำนวณเนื้อที่ (ไร่ – งาน – ตารางวา)" in tx
    assert any(t.startswith("10.2 ") and "รายงานถนน" in t for t in tx)
    k = next(i for i in range(sp.tabs.count()) if sp.tabs.tabText(i) == "เอกสารที่ดิน → หมุด")
    sp.tabs.setCurrentIndex(k)
    assert "เริ่มที่" in sp.steps_banner.text() and "เอกสารที่ดิน" in sp.steps_banner.text()
    k = next(i for i in range(sp.tabs.count()) if sp.tabs.tabText(i) == "ระดับ")
    sp.tabs.setCurrentIndex(k)
    assert "คำนวณค่าระดับ" in sp.steps_banner.text()


def test_numbering_again_does_not_stack_numbers():
    from PySide6.QtWidgets import QApplication, QPushButton
    QApplication.instance() or QApplication([])
    from core import wanic_steps as ST
    b = QPushButton("📥 นำเข้า CSV…")
    ST.number(b, "1.3")
    ST.number(b, "2")
    assert b.text() == "2. 📥 นำเข้า CSV…" and b.toolTip().count("ขั้นที่") == 1
    assert ST.bare("ก3.8 🏗 สร้างบ้านทันที") == "🏗 สร้างบ้านทันที"


@pytest.mark.parametrize("key", ["survey", "building", "road", "rc", "selfbuild"])
def test_every_plan_has_a_start(key):
    from core import wanic_steps as ST
    secs = ST.PLANS[key]
    assert secs and all(html and entries for _t, html, entries in secs)


def test_a_window_of_the_program_is_numbered_when_it_shows():
    """Owner 2 Jan «ใส่ครับ»: the windows too — 1, 2, 3 in screen order, the «ตกลง» last, ยกเลิก not a step;
    message boxes and the picture pickers left as they are."""
    from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton,
                                   QVBoxLayout)
    QApplication.instance() or QApplication([])
    from core import wanic_steps as ST
    ST.install()
    sp = _panels()[0]
    dlg = QDialog(sp)
    v = QVBoxLayout(dlg)
    a, b, c = QPushButton("คำนวณ"), QPushButton("บันทึก CSV…"), QPushButton("ปิด")
    v.addWidget(a)
    v.addWidget(b)
    v.addWidget(c)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    v.addWidget(bb)
    dlg.show()
    QApplication.processEvents()
    assert a.text() == "1. คำนวณ" and b.text() == "2. บันทึก CSV…"
    assert bb.button(QDialogButtonBox.Ok).text().startswith("3. ")
    assert not bb.button(QDialogButtonBox.Cancel).text()[:1].isdigit() and c.text() == "ปิด"
    assert any(lb.objectName() == "wanic_steps_banner" for lb in dlg.findChildren(QLabel))
    dlg.hide()
    dlg.show()                                             # shown again: not numbered twice
    QApplication.processEvents()
    assert a.text() == "1. คำนวณ"
    dlg.close()
    mb = QMessageBox(QMessageBox.Information, "t", "x", QMessageBox.Ok, sp)
    mb.show()
    QApplication.processEvents()
    assert not any(bt.text()[:1].isdigit() for bt in mb.findChildren(QPushButton))
    mb.close()
    ST.set_text(a, "คำนวณใหม่")
    assert a.text() == "1. คำนวณใหม่"
