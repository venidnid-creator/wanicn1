# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แผง «WANIC เหล็กเสริมฐานราก» (owner, 20 Dec, ข้อ 62): pick a footing type from its icon — a spread footing
or a pile cap of 1 to 6 piles (the triangle, the pentagon, the hexagon) — set its bars, and put it in the model
with all its bars at the point given; the BOQ of every such footing in the model, to CSV. The work is
:mod:`core.wanic_rebar_tool`."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from core import wanic_rebar_tool as T
from core.wanic_ui import safe

TITLE = "เหล็กเสริมฐานราก"


def type_icon(key: str, px: int = 44) -> QIcon:
    """The footing's plan: its outline, its piles and a hint of the mesh."""
    sp = T.default_spec()
    sp["type"] = key
    lay = T.layout(sp)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    xs = [q[0] for q in lay["outline"]]
    ys = [q[1] for q in lay["outline"]]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    k = (px - 6) / span

    def P(x, y):
        return QPointF(px / 2 + x * k, px / 2 - y * k)
    p.setPen(QPen(QColor("#4A525A"), 1.4))
    p.setBrush(QColor("#D5D8DB"))
    p.drawPolygon(QPolygonF([P(*q) for q in lay["outline"]]))
    p.setPen(QPen(QColor("#8C4B26"), 1))
    for i in range(1, 6):
        x = min(xs) + (max(xs) - min(xs)) * i / 6
        y = min(ys) + (max(ys) - min(ys)) * i / 6
        c = T.chord(lay["outline"], y, True)
        if c:
            p.drawLine(P(c[0] + 0.05, y), P(c[1] - 0.05, y))
        c = T.chord(lay["outline"], x, False)
        if c:
            p.drawLine(P(x, c[0] + 0.05), P(x, c[1] - 0.05))
    p.setPen(QPen(QColor("#333333"), 1))
    p.setBrush(QColor("#9DA3AA"))
    b = float(sp["pile_b"])
    for x, y in lay["piles"]:
        p.drawRect(P(x - b / 2, y + b / 2).x(), P(x - b / 2, y + b / 2).y(), b * k, b * k)
    p.setBrush(QColor("#C0392B"))
    p.drawRect(P(-0.1, 0.1).x(), P(-0.1, 0.1).y(), 0.2 * k, 0.2 * k)
    p.end()
    return QIcon(pm)


def _spin(lo, hi, dec, val, suffix="", step=0.05):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    if suffix:
        w.setSuffix(suffix)
    return w


class RebarToolPanel(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        d = T.default_spec()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        head = QLabel("<b>WANIC เหล็กเสริมฐานราก</b> — เลือกรูปแบบฐานราก กำหนดเหล็ก แล้วกดสร้าง "
                      "(คอนกรีตโปร่งแสง เหล็กตะแกรง เหล็กรัดรอบ เหล็กยืน เหล็กปลอก ครบ)")
        head.setWordWrap(True)
        lay.addWidget(head)
        grid = QGridLayout()
        self.types = QButtonGroup(self)
        self.types.setExclusive(True)
        self.buttons = {}
        for i, (key, name, _n) in enumerate(T.TYPES):
            b = QToolButton()
            b.setIcon(type_icon(key))
            b.setIconSize(QSize(44, 44))
            b.setText(name.replace("ฐานรากเข็ม ", "เข็ม ").replace(" (ไม่มีเสาเข็ม)", "").split(" (")[0])
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setToolTip(name)
            b.setMinimumWidth(78)
            self.types.addButton(b, i)
            self.buttons[key] = b
            grid.addWidget(b, i // 4, i % 4)
        self.buttons[d["type"]].setChecked(True)
        self.types.idToggled.connect(lambda _i, on: on and self._type_changed())
        lay.addLayout(grid)
        f = QFormLayout()
        self.pile_b = _spin(0.10, 0.60, 2, d["pile_b"], " ม.", 0.01)
        self.w = _spin(0.40, 6.0, 2, d["w"], " ม.")
        self.l_ = _spin(0.40, 6.0, 2, d["l"], " ม.")
        self.t = _spin(0.0, 2.0, 2, 0.0, " ม.")
        self.t.setSpecialValueText("ตามมาตรฐาน (อัตโนมัติ)")
        self.mesh = QLineEdit(d["mesh"])
        self.ring = QLineEdit(d["ring"])
        self.col_b = _spin(0.15, 1.5, 2, d["col_b"], " ม.")
        self.col_h = _spin(0.15, 1.5, 2, d["col_h"], " ม.")
        self.col_main = QLineEdit(d["col_main"])
        self.tie = QLineEdit(d["tie"])
        self.stump = _spin(0.0, 4.0, 2, d["stump"], " ม.")
        f.addRow("ขนาดเสาเข็ม", self.pile_b)
        row = QHBoxLayout()
        row.addWidget(self.w)
        row.addWidget(QLabel("×"))
        row.addWidget(self.l_)
        f.addRow("ขนาดฐานแผ่ (กว้าง × ยาว)", row)
        f.addRow("ความหนาฐานราก", self.t)
        f.addRow("เหล็กตะแกรงล่าง", self.mesh)
        f.addRow("เหล็กรัดรอบ", self.ring)
        row2 = QHBoxLayout()
        row2.addWidget(self.col_b)
        row2.addWidget(QLabel("×"))
        row2.addWidget(self.col_h)
        f.addRow("ตอม่อ (กว้าง × ลึก)", row2)
        f.addRow("เหล็กยืนตอม่อ", self.col_main)
        f.addRow("เหล็กปลอกตอม่อ", self.tie)
        f.addRow("ความสูงตอม่อเหนือฐาน", self.stump)
        self.x = _spin(-100000, 100000, 3, 0.0, " ม.", 0.5)
        self.y = _spin(-100000, 100000, 3, 0.0, " ม.", 0.5)
        self.z = _spin(-1000, 1000, 3, 0.0, " ม.", 0.1)
        row3 = QHBoxLayout()
        for w_ in (self.x, self.y, self.z):
            row3.addWidget(w_)
        f.addRow("ตำแหน่ง X Y Z (ศูนย์กลางเสา, ท้องฐาน)", row3)
        lay.addLayout(f)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        b = QPushButton("🔩 สร้างฐานรากพร้อมเหล็กเสริม")
        b.clicked.connect(lambda _=False: safe(self, self.make))
        lay.addWidget(b)
        b2 = QPushButton("📍 ใช้จุดที่เลือกในโมเดลเป็นตำแหน่ง")
        b2.clicked.connect(lambda _=False: safe(self, self.at_selection))
        lay.addWidget(b2)
        lay.addWidget(QLabel("<b>ปริมาณงาน (BOQ)</b> ฐานรากที่สร้างด้วยแผงนี้ — วัดจากเหล็กและคอนกรีตที่สร้างจริง"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ฐานราก", "รายการ", "หน่วย", "ปริมาณ"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setMinimumHeight(200)
        lay.addWidget(self.table, 1)
        b3 = QPushButton("📤 ส่งออก BOQ CSV…")
        b3.clicked.connect(lambda _=False: safe(self, self.export_csv))
        lay.addWidget(b3)
        for w_ in (self.pile_b, self.w, self.l_, self.t, self.stump, self.col_b, self.col_h):
            w_.valueChanged.connect(self._update_info)
        for w_ in (self.mesh, self.ring, self.col_main, self.tie):
            w_.textChanged.connect(self._update_info)
        self._type_changed()

    def type_key(self) -> str:
        return T.TYPES[max(self.types.checkedId(), 0)][0]

    def spec(self) -> dict:
        return {"type": self.type_key(), "pile_b": self.pile_b.value(), "w": self.w.value(), "l": self.l_.value(),
                "t": self.t.value() or None, "mesh": self.mesh.text(), "ring": self.ring.text(),
                "col_b": self.col_b.value(), "col_h": self.col_h.value(), "col_main": self.col_main.text(),
                "tie": self.tie.text(), "stump": self.stump.value(),
                "at": (self.x.value(), self.y.value(), self.z.value()), "piles_shown": True}

    def _type_changed(self):
        spread = self.type_key() == "spread"
        self.w.setEnabled(spread)
        self.l_.setEnabled(spread)
        self.pile_b.setEnabled(not spread)
        self._update_info()

    def _update_info(self, *_):
        from core import wanic_rc as R
        sp = self.spec()
        bad = [n for n, v in (("เหล็กตะแกรง", sp["mesh"]), ("เหล็กรัดรอบ", sp["ring"]), ("เหล็กยืน", sp["col_main"]),
                              ("เหล็กปลอก", sp["tie"])) if R.parse_bar(v) is None]
        if bad:
            self.info.setText("<span style='color:#B01E33'>เขียนเหล็กไม่ถูก: " + ", ".join(bad) +
                              " — เช่น DB16@0.15, 4-DB16, RB6@0.15</span>")
            return
        lay = T.layout(sp)
        a = T.area(lay["outline"])
        txt = (f"<b>{T.TYPE_NAME[sp['type']]}</b> · กว้าง {lay['w']:.2f} × ยาว {lay['l']:.2f} ม. · หนา {lay['t']:.2f} ม. · "
               f"พื้นที่ {a:.3f} ตร.ม.")
        if lay["n"]:
            txt += (f" · เข็มห่าง {lay['s']:.2f} ม. (≥ 3 เท่าขนาดเข็ม) · ศูนย์เข็มถึงขอบ {lay['e']:.2f} ม. "
                    "(กฎกระทรวงฐานราก 2566 ข้อ 21–22)")
        self.info.setText(txt)

    def at_selection(self):
        sel = list(self.app.scene.selection)
        pts = []
        for e in sel:
            if hasattr(e, "position"):
                pts.append(e.position)
            elif hasattr(e, "v0"):
                pts += [e.v0.position, e.v1.position]
            elif hasattr(e, "vertices"):
                pts += [v.position if hasattr(v, "position") else v for v in e.vertices]
        if not pts:
            QMessageBox.information(self, TITLE, "เลือกจุด เส้น หรือพื้นผิวในโมเดลก่อน — ใช้ศูนย์กลางของสิ่งที่เลือก")
            return
        self.x.setValue(sum(p.x() for p in pts) / len(pts))
        self.y.setValue(sum(p.y() for p in pts) / len(pts))
        self.z.setValue(min(p.z() for p in pts))

    def make(self):
        from core.history import CompoundCommand, InsertGroupCommand
        from core import wanic_rc as R
        sp = self.spec()
        if any(R.parse_bar(v) is None for v in (sp["mesh"], sp["ring"], sp["col_main"], sp["tie"])):
            QMessageBox.warning(self, TITLE, "เขียนเหล็กไม่ถูก — เช่น DB16@0.15, 4-DB16, RB6@0.15")
            return None
        groups = T.build(sp)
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
        f = getattr(vp, "flash_status", None)
        if callable(f):
            f(f"สร้าง{T.TYPE_NAME[sp['type']]} พร้อมเหล็กเสริม {len(groups) - 1} กลุ่มแล้ว")
        return groups

    def items(self):
        return [(f"{r['title']} @ ({r['at'][0]:.2f}, {r['at'][1]:.2f})", r["boq"]) for r in T.footings(self.app.scene)]

    def refresh(self):
        rows = [(t, *x) for t, b in self.items() for x in b]
        self.table.setRowCount(len(rows))
        for i, (t, item, unit, q) in enumerate(rows):
            for j, v in enumerate((t, item, unit, f"{q:,.3f}")):
                self.table.setItem(i, j, QTableWidgetItem(v))

    def export_csv(self):
        items = self.items()
        if not items:
            QMessageBox.information(self, TITLE, "ยังไม่มีฐานรากที่สร้างด้วยแผงนี้ในโมเดล")
            return
        path, _ = QFileDialog.getSaveFileName(self, "ส่งออก BOQ ฐานราก", "BOQ ฐานราก.csv", "CSV (*.csv)")
        if not path:
            return
        from pathlib import Path
        from core import wanic_road_profile as RP
        Path(path).write_text(RP.boq_csv(items), encoding="utf-8")


def setup(app) -> None:
    from PySide6.QtWidgets import QFrame, QScrollArea
    from core import wanic_tabs
    panel = RebarToolPanel(app)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidget(panel)
    dock = app.add_panel(TITLE, scroll, icon=wanic_tabs.icon_key(TITLE), start_hidden=True)
    app.window._wanic_rebar_tool = panel
    app.on_document_changed(lambda *_a: safe(panel, panel.refresh))

    def show():
        app.show_panel(dock)
        dock.raise_()
        panel.refresh()
    app.add_menu_action("WANIC เหล็กเสริมฐานราก…", show,
                        tip="ฐานแผ่ และฐานรากเข็ม 1–6 ต้น (สามเหลี่ยม ห้าเหลี่ยม หกเหลี่ยม) พร้อมเหล็กเสริม และ BOQ")
