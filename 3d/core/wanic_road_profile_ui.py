# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""«ถนนตามมาตรฐาน ทช. / ทล.» in the Profile panel (ข้อ 56): pick the standard, its layers (editable),
the shoulders and their material, the steel and forms; build along the selected line; the BOQ of every
road in the model. The work is :mod:`core.wanic_road_profile`."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from core import wanic_road_profile as RP

TITLE = "ถนนตามมาตรฐาน"


def _spin(lo, hi, dec, val, suffix="", step=1.0):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    if suffix:
        w.setSuffix(suffix)
    return w


class RoadStandardBox(QGroupBox):
    """``get_path()`` → (points, closed) or a Thai reason; ``app`` has scene and viewport.history."""

    def __init__(self, app, get_path, parent=None):
        super().__init__("ถนน คสล. / ถนนลาดยาง ตามมาตรฐาน ทช. / ทล. — สร้างตามเส้นที่เลือก", parent)
        self.app, self.get_path = app, get_path
        self._busy = False
        d = RP.default_spec()
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.std = QComboBox()
        for k, n in RP.options():
            self.std.addItem(n, k)
        self.adt = _spin(1, 200000, 0, d["adt"], " คัน/วัน", 100)
        self.cbr = _spin(1, 100, 1, d["cbr"], " %")
        self.years = QComboBox()
        self.years.addItem("10 ปี", 10)
        self.years.addItem("7 ปี", 7)
        self.width_ = _spin(2.0, 40.0, 2, d["width"], " ม.", 0.5)
        self.shoulder = _spin(0.0, 5.0, 2, d["shoulder"], " ม.", 0.25)
        self.sh_mat = QComboBox()
        for k, n in RP.SHOULDERS:
            self.sh_mat.addItem(n, k)
        self.sh_mat.setCurrentIndex(self.sh_mat.findData(d["shoulder_material"]))
        self.crown = _spin(0.0, 10.0, 2, d["crown"], " %", 0.5)
        self.sh_slope = _spin(0.0, 10.0, 2, d["shoulder_slope"], " %", 0.5)
        self.edge = _spin(0.0, 4.0, 2, d["edge_hv"], "", 0.25)
        self.bay = _spin(3.0, 20.0, 2, d["slab_length"], " ม.", 0.5)
        self.fc = _spin(150, 450, 0, d["fc"], " กก./ตร.ซม.", 10)
        self.steel = QCheckBox("เหล็กตะแกรง เหล็กเดือย เหล็กยึด ในโมเดล")
        self.steel.setChecked(True)
        self.forms = QCheckBox("ไม้แบบข้างแผ่นคอนกรีต")
        self.forms.setChecked(True)
        f.addRow("มาตรฐานชั้นทาง", self.std)
        row = QHBoxLayout()
        row.addWidget(self.adt)
        row.addWidget(QLabel("CBR"))
        row.addWidget(self.cbr)
        row.addWidget(self.years)
        f.addRow("ปริมาณจราจร ADT", row)
        f.addRow("ผิวจราจรกว้าง (รวม)", self.width_)
        f.addRow("ไหล่ทางกว้างข้างละ", self.shoulder)
        f.addRow("วัสดุไหล่ทาง", self.sh_mat)
        f.addRow("ความลาดผิวจราจร", self.crown)
        f.addRow("ความลาดไหล่ทาง", self.sh_slope)
        f.addRow("ลาดข้างชั้นทาง 1 : z", self.edge)
        f.addRow("ระยะรอยต่อหดตัว (แผ่นคอนกรีต)", self.bay)
        f.addRow("กำลังคอนกรีต fc'", self.fc)
        f.addRow(self.steel)
        f.addRow(self.forms)
        lay.addLayout(f)
        self.layers = QTableWidget(0, 2)
        self.layers.setHorizontalHeaderLabels(["ชั้นทาง", "หนา (ซม.)"])
        self.layers.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.layers.setMinimumHeight(140)
        lay.addWidget(self.layers)
        self.note = QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        self.make_btn = QPushButton("สร้างถนนตามเส้นที่เลือก")
        self.make_btn.clicked.connect(self.make)
        lay.addWidget(self.make_btn)
        lay.addWidget(QLabel("ปริมาณงาน (BOQ) ของถนนในโมเดล — วัดจากชิ้นส่วนที่วางจริง"))
        self.boq = QTableWidget(0, 4)
        self.boq.setHorizontalHeaderLabels(["ถนน", "รายการ", "หน่วย", "ปริมาณ"])
        self.boq.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.boq.setMinimumHeight(180)
        lay.addWidget(self.boq)
        b = QPushButton("ส่งออก BOQ ถนน CSV…")
        b.clicked.connect(self.export_csv)
        lay.addWidget(b)
        for w in (self.std, self.years):
            w.currentIndexChanged.connect(self._reload_layers)
        for w in (self.adt, self.cbr):
            w.valueChanged.connect(self._reload_layers)
        self.layers.itemChanged.connect(self._layers_edited)
        self._reload_layers()

    # ---- the spec --------------------------------------------------------------
    def spec(self) -> dict:
        thick = []
        for r in range(self.layers.rowCount()):
            it = self.layers.item(r, 1)
            try:
                thick.append(float(it.text()) / 100.0 if it else None)
            except ValueError:
                thick.append(None)
        return {"standard": self.std.currentData(), "adt": self.adt.value(), "cbr": self.cbr.value(),
                "years": self.years.currentData(), "width": self.width_.value(),
                "shoulder": self.shoulder.value(), "shoulder_material": self.sh_mat.currentData(),
                "crown": self.crown.value(), "shoulder_slope": self.sh_slope.value(),
                "edge_hv": self.edge.value(), "slab_length": self.bay.value(), "fc": self.fc.value(),
                "steel": self.steel.isChecked(), "forms": self.forms.isChecked(), "thick": thick or None}

    def _reload_layers(self, *_):
        sp = self.spec()
        sp["thick"] = None
        self._busy = True
        self.layers.setRowCount(0)
        try:
            layers, note = RP.standard_layers(sp)
        except ValueError as e:
            self.note.setText(f"<span style='color:#B01E33'>{e}</span>")
            self.make_btn.setEnabled(False)
            self._busy = False
            return
        for n, t, _c in layers:
            r = self.layers.rowCount()
            self.layers.insertRow(r)
            it = QTableWidgetItem(n)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.layers.setItem(r, 0, it)
            self.layers.setItem(r, 1, QTableWidgetItem(f"{t * 100:g}"))
        self._busy = False
        self.make_btn.setEnabled(True)
        self._show_note(note, layers)

    def _layers_edited(self, *_):
        if self._busy:
            return
        try:
            layers, note = RP.standard_layers(self.spec())
        except ValueError as e:
            self.note.setText(f"<span style='color:#B01E33'>{e}</span>")
            return
        self._show_note(note + " · ปรับความหนาเอง", layers)

    def _show_note(self, note, layers):
        total = sum(t for _n, t, _c in layers)
        kind = "ถนนคอนกรีตเสริมเหล็ก" if RP.is_concrete(layers) else "ถนนลาดยาง"
        self.note.setText(f"<b>{kind}</b> · {note} · ชั้นทางรวม {total * 100:g} ซม.")

    # ---- build -----------------------------------------------------------------
    def make(self):
        from core.history import CompoundCommand, InsertGroupCommand
        got = self.get_path()
        if isinstance(got, str):
            QMessageBox.information(self, TITLE, got)
            return
        pts, closed = got
        if closed:
            pts = list(pts) + [pts[0]]
        sp = self.spec()
        sp["path"] = [list(p) for p in pts]
        groups = RP.build(sp)
        if isinstance(groups, str):
            QMessageBox.warning(self, TITLE, groups)
            return
        cmds = []
        try:
            from plugins.wanic_building import _LayersCommand
            cmds.append(_LayersCommand(sorted({g.layer for g in groups if g.layer}), ()))
        except Exception:                                  # noqa: BLE001 - layers by name still work
            pass
        cmds += [InsertGroupCommand(g) for g in groups]
        self.app.viewport.history.execute(CompoundCommand(cmds))
        vp = self.app.viewport
        n = getattr(vp, "notify_scene_changed", None)
        if callable(n):
            n()
        vp.update()
        self.refresh()
        rec = RP.record(groups[0])
        f = getattr(vp, "flash_status", None)
        if callable(f):
            f(f"สร้าง{rec['title']} ยาว {rec['length']:,.2f} ม. แล้ว · {len(groups)} ชิ้นส่วน")
        return groups

    # ---- the BOQ -----------------------------------------------------------------
    def items(self):
        return [(f"{r['title']} ยาว {r['length']:,.2f} ม.", r["boq"]) for r in RP.roads(self.app.scene)]

    def refresh(self):
        rows = [(t, *x) for t, b in self.items() for x in b]
        self.boq.setRowCount(len(rows))
        for i, (t, item, unit, q) in enumerate(rows):
            for j, v in enumerate((t, item, unit, f"{q:,.3f}")):
                self.boq.setItem(i, j, QTableWidgetItem(v))

    def export_csv(self):
        items = self.items()
        if not items:
            QMessageBox.information(self, TITLE, "ยังไม่มีถนนในโมเดล")
            return
        path, _ = QFileDialog.getSaveFileName(self, "ส่งออก BOQ ถนน", "BOQ ถนน.csv", "CSV (*.csv)")
        if not path:
            return
        from pathlib import Path
        try:
            Path(path).write_text(RP.boq_csv(items), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, TITLE, f"บันทึกไม่ได้: {e}")
