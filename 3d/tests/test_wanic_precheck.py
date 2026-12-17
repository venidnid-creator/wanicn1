# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ตรวจความครบถ้วนก่อนคำนวณโครงสร้าง (owner, 3 Dec): model built and complete? cantilevers counted, the
missing made, then «ข้อมูลครบ พร้อมคำนวณโครงสร้าง»."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B
from core import wanic_precheck as PC
from core import wanic_rc as R

_KEEP = []


def _job(n=2):
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], n)
    return d


def test_a_complete_building_is_ready():
    d = _job(1)
    rep = PC.check(d)
    assert rep.ok and rep.floors == 1
    names = [it.name for it in rep.items]
    for want in ("ฐานราก (ฐานแผ่)", "ตอม่อ", "คานคอดิน", "เสา ชั้น 1", "คานรับหลังคา", "พื้น ค.ส.ล.", "หลังคา",
                 "คานยื่น", "พื้นยื่น"):
        assert want in names


def test_missing_parts_are_named_and_made_and_cantilevers_counted():
    d = _job(2)
    d["settings"]["roof"] = "nothing"
    d["cantilevers"] = [{"level": 1, "x": 0.0, "y": 0.0, "dir": "-x", "L": 1.5}]
    d["floors"][1]["rooms"].append({"name": "ระเบียง", "x": -1.5, "y": 0.0, "w": 1.5, "d": 3.0})
    rep = PC.check(d, built=False)
    assert not rep.ok
    assert {"หลังคา", "บันได", "โมเดล 3 มิติ"} <= set(rep.missing)
    # the balcony hangs past floor 1 (17 Dec «ทุกชิ้นส่วน … การถ่ายโหลด»): its two side beams cantilever out,
    # the hand-drawn one on (0, 0) being one of them (not a second beam on top of it)
    assert rep.cant_beams == 2 and rep.cant_slabs == 1
    done = PC.fill(d, rep)
    assert any("บันได" in t for t in done) and any("หลังคา" in t for t in done)
    assert PC.check(d).ok


def test_no_plan_is_not_a_model():
    rep = PC.check(B.default_data(), built=False)
    assert not rep.ok and rep.missing == ["แปลนพื้น (ห้อง)"]


def test_the_button_checks_first_then_calculates(monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    from views.main_window import MainWindow
    said = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: said.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: said.append(a[2]))
    asked = []                                          # ง4: the inventory, then «คำนวณทุกรายการตอนนี้หรือไม่?»
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.Yes)
    win = MainWindow(defer_extensions=True)
    _KEEP.append(win)
    win.show()
    QApplication.processEvents()
    win.load_extensions()
    QApplication.processEvents()
    bp = win._wanic_building
    bp._write(_job(1))
    bp.recalc_structure()                              # not built yet: the model is made, then calculated
    assert said and "ข้อมูลยังไม่ครบ" in said[-1] and "สร้างโมเดล 3 มิติ" in said[-1]
    assert "พร้อมคำนวณโครงสร้าง" in said[-1] and "คานยื่น 0 ชุด" in said[-1]
    assert B.generated(win.viewport.scene, ("structure",))
    said.clear()
    bp.recalc_structure()
    assert said[-1].startswith("✅ ข้อมูลครบ พร้อมคำนวณโครงสร้าง")
