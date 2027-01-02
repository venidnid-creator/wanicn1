# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แผง «WANIC สร้างเอง ทีละส่วน» (owner 30 Dec «คลิก เลือก วาง ให้มีทุกวัสดุ เริ่มจากกริด ให้ผู้ใช้ได้หัดสร้างเอง» …
«เสาเข็ม ไปจนถึง หลังคา»): a row of the parts in the order a building goes up, under it the chosen part's types as
pictures (as the footing panel), its sizes, where it goes (a point, or every node / line of the grid built here),
«สร้าง» — and the BOQ of every piece built so. The work is :mod:`core.wanic_selfbuild`."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from core import wanic_selfbuild as S
from core.wanic_ui import safe

TITLE = "สร้างเอง ทีละส่วน"


from core.history import Command as _Command  # noqa: E402


class _WallCutCommand(_Command):
    """A wall built here given its openings, undoably: the mesh, the quantities and the holes come back on undo."""

    def __init__(self, group, mesh, qty, cut):
        self.group, self.mesh, self.qty, self.cut = group, mesh, qty, cut
        self._old = None

    def do(self, scene):
        e = self.group.ext[S.EXT]
        self._old = (self.group.mesh, e.get("qty"), e.get("cut"))
        self.group.mesh = self.mesh
        e["qty"], e["cut"] = self.qty, self.cut
        scene.version += 1

    def undo(self, scene):
        if self._old is not None:
            e = self.group.ext[S.EXT]
            self.group.mesh, e["qty"], e["cut"] = self._old[0], self._old[1], self._old[2]
            scene.version += 1

#: which fields each part shows: (key, label, kind, lo, hi, step)
FIELDS = {
    "grid": [("sx", "ระยะกริดแนว x (ม. คั่นด้วย ,)", "text"), ("sy", "ระยะกริดแนว y (ม. คั่นด้วย ,)", "text"),
             ("ext", "เส้นกริดยื่นเลยแนวนอกสุด", "m", 0.3, 5.0, 0.1)],
    "pile": [("pile_b", "ขนาดเสาเข็ม", "m", 0.10, 1.20, 0.01), ("pile_len", "ความยาวเข็ม", "m", 1.0, 40.0, 0.5),
             ("foot_depth", "ฐานรากลึกจากดินเดิม (หัวเข็มอยู่ใต้ท้องฐาน)", "m", 0.3, 6.0, 0.05)],
    "footing": [("w", "ฐานแผ่ กว้าง", "m", 0.40, 6.0, 0.05), ("l", "ฐานแผ่ ยาว", "m", 0.40, 6.0, 0.05),
                ("pile_b", "ขนาดเสาเข็ม (ฐานรากเข็ม)", "m", 0.10, 0.60, 0.01), ("mesh", "เหล็กตะแกรงล่าง", "text"),
                ("foot_depth", "ฐานรากลึกจากดินเดิม (ท้องฐาน)", "m", 0.3, 6.0, 0.05)],
    "stump": [("stump_b", "ตอม่อ กว้าง", "m", 0.15, 1.0, 0.05),
              ("foot_depth", "ฐานรากลึกจากดินเดิม (ท้องฐาน)", "m", 0.3, 6.0, 0.05),
              ("floor_lift", "ระดับพื้นชั้น 1 สูงจากดินเดิม (หลังคานคอดิน)", "m", 0.0, 3.0, 0.05),
              ("gb_b", "คานคอดิน กว้าง", "m", 0.15, 0.6, 0.05), ("gb_h", "คานคอดิน ลึก", "m", 0.20, 1.2, 0.05)],
    "column": [("floor_lift", "ระดับพื้นชั้น 1 สูงจากดินเดิม", "m", 0.0, 3.0, 0.05), ("col_b", "เสา กว้าง / เส้นผ่าศูนย์กลาง", "m", 0.10, 1.5, 0.05), ("col_h", "เสา ลึก (ผืนผ้า)", "m", 0.10, 1.5, 0.05),
               ("col_len", "เสา สูง", "m", 0.5, 12.0, 0.1)],
    "beam": [("b_b", "คาน กว้าง", "m", 0.10, 1.0, 0.05), ("b_h", "คาน ลึก", "m", 0.20, 1.5, 0.05),
             ("level", "หลังคาน สูงจากพื้นชั้น 1", "m", 0.0, 30.0, 0.1)],
    "slab": [("slab_t", "พื้น หนา", "m", 0.05, 0.40, 0.01), ("level", "หลังพื้น สูงจากพื้นชั้น 1 (พื้นวางบนดิน = พื้นชั้น 1)", "m", 0.0, 30.0, 0.1),
             ("bay", "ช่องที่ (แกน x, แกน y เช่น 1, 2)", "text"),
             ("tile", "กระเบื้อง + ปูนรองพื้น (กก./ตร.ม.)", "kg", 0.0, 500.0, 5.0),
             ("dl", "น้ำหนักคงที่อื่นบนพื้น DL (กก./ตร.ม.)", "kg", 0.0, 2000.0, 10.0),
             ("ll", "น้ำหนักจร LL (กก./ตร.ม. — ต่ำกว่ากฎกระทรวงใช้ค่ากฎกระทรวง)", "kg", 0.0, 2000.0, 10.0)],
    "deck": [("deck_L", "ระยะยื่น (≤ 3.00)", "m", 0.30, 3.0, 0.05),
             ("deck_lvl", "ระดับ: 0 = แนวคานคอดิน (พื้นชั้น 1) · 1 = แนวคาน", "n", 0, 1, 1),
             ("deck_from", "ตั้งแต่ช่องที่ (0 = ทั้งด้าน)", "n", 0, 50, 1), ("deck_to", "ถึงช่องที่ (0 = ถึงช่องสุดท้าย)", "n", 0, 50, 1),
             ("deck_t", "พื้นยื่น หนา", "m", 0.08, 0.30, 0.01),
             ("dk_tile", "กระเบื้อง + ปูนรองพื้น (กก./ตร.ม.)", "kg", 0.0, 500.0, 5.0),
             ("dk_dl", "น้ำหนักคงที่อื่นบนพื้น DL (กก./ตร.ม.)", "kg", 0.0, 2000.0, 10.0),
             ("dk_ll", "น้ำหนักจร LL (กก./ตร.ม. — ต่ำกว่ากฎกระทรวงใช้ค่ากฎกระทรวง)", "kg", 0.0, 2000.0, 10.0),
             ("b_b", "คานยื่น กว้าง (แนวคาน)", "m", 0.10, 1.0, 0.05), ("b_h", "คานยื่น ลึก (แนวคาน)", "m", 0.20, 1.5, 0.05),
             ("gb_b", "คานยื่น กว้าง (แนวคานคอดิน)", "m", 0.15, 0.6, 0.05), ("gb_h", "คานยื่น ลึก (แนวคานคอดิน)", "m", 0.20, 1.2, 0.05),
             ("level", "หลังคาน สูงจากพื้นชั้น 1 (ระดับ 1)", "m", 0.0, 30.0, 0.1)],
    "stair": [("stair_w", "บันได กว้าง (≥ 0.80)", "m", 0.80, 3.0, 0.05), ("riser", "ลูกตั้ง (≤ 0.20)", "m", 0.10, 0.20, 0.005),
              ("going", "ลูกนอน (≥ 0.22)", "m", 0.22, 0.40, 0.01), ("stair_h", "ความสูงชั้น", "m", 0.5, 6.0, 0.05),
              ("stair_t", "ท้องบันได หนา", "m", 0.08, 0.30, 0.01)],
    "wall": [("floor_lift", "ระดับพื้นชั้น 1 สูงจากดินเดิม", "m", 0.0, 3.0, 0.05), ("wall_t", "ผนัง หนา", "m", 0.05, 0.40, 0.01), ("wall_h", "ผนัง สูง", "m", 0.5, 6.0, 0.05)],
    "opening": [("door_w", "ประตู กว้าง (ต่อบาน)", "m", 0.6, 1.5, 0.05), ("door_h", "ประตู สูง", "m", 1.8, 3.0, 0.05),
                ("win_w", "หน้าต่าง กว้าง", "m", 0.4, 3.0, 0.05), ("win_h", "หน้าต่าง สูง", "m", 0.3, 2.5, 0.05),
                ("sill", "ขอบล่างหน้าต่างสูงจากพื้น", "m", 0.0, 2.0, 0.05)],
    "ceiling": [("ceil_h", "ฝ้าสูงจากพื้นชั้น 1 (ฝ้าเพดาน)", "m", 2.0, 6.0, 0.05),
                ("overhang", "ชายคายื่น (ฝ้าชายคา)", "m", 0.0, 2.0, 0.05),
                ("level", "ระดับหลังอะเส สูงจากพื้นชั้น 1 (ฝ้าชายคา)", "m", 0.5, 30.0, 0.1)],
    "roof_frame": [("pitch", "ความชันหลังคา (องศา)", "deg", 3.0, 60.0, 1.0), ("overhang", "ชายคายื่น", "m", 0.0, 2.0, 0.05),
                   ("level", "ระดับหลังอะเส สูงจากพื้นชั้น 1", "m", 0.5, 30.0, 0.1),
                   ("rafter_sp", "จันทันห่าง", "m", 0.4, 2.0, 0.05), ("purlin_sp", "แปห่าง", "m", 0.15, 1.5, 0.01)],
    "roof": [("pitch", "ความชันหลังคา (องศา)", "deg", 0.0, 60.0, 1.0), ("overhang", "ชายคายื่น", "m", 0.0, 2.0, 0.05),
             ("level", "ระดับหลังอะเส สูงจากพื้นชั้น 1", "m", 0.5, 30.0, 0.1)],
}
#: the parts that stand on a point / on the grid's nodes (the rest run along the grid's lines or over it)
AT_NODES = ("pile", "footing", "stump", "column")   # ตอม่อ too (owner 1 Jan: one stump only was built)
POINT_ONLY = ("stair", "opening")


def _type_icon(part: str, key: str, px: int = 44) -> QIcon:
    """The type's picture: the grid's bays, the pile's section, the column's section — else the part's own icon."""
    if part == "footing":
        from plugins.wanic_rebar_tool import type_icon
        return type_icon(key, px)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    ink = QColor("#2E4E8F")
    if part == "grid":
        sx, sy = S.GRID_PRESET.get(key, ([3, 2.2, 3.4], [2.6, 3.6]))
        X, Y = [0.0], [0.0]
        for d in sx:
            X.append(X[-1] + d)
        for d in sy:
            Y.append(Y[-1] + d)
        k = (px - 10) / max(X[-1], Y[-1])
        ox, oy = (px - X[-1] * k) / 2, (px - Y[-1] * k) / 2
        p.setPen(QPen(ink, 1.2, Qt.DashLine))
        for x in X:
            p.drawLine(QPointF(ox + x * k, 3), QPointF(ox + x * k, px - 3))
        for y in Y:
            p.drawLine(QPointF(3, px - oy - y * k), QPointF(px - 3, px - oy - y * k))
        p.setPen(QPen(QColor("#C0392B"), 1))
        p.setBrush(QColor("#C0392B"))
        for x in X:
            for y in Y:
                p.drawEllipse(QPointF(ox + x * k, px - oy - y * k), 1.6, 1.6)
    elif part in ("pile", "column"):
        b = 1.0
        if part == "pile":
            poly = S._pile_poly(key, b)
        elif key == "round":
            poly = S._circle(b / 2)
        elif key == "rect":
            poly = [(-0.35, -0.5), (0.35, -0.5), (0.35, 0.5), (-0.35, 0.5)]
        else:
            poly = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
        k = px * 0.7
        p.setPen(QPen(QColor("#4A525A"), 1.4))
        p.setBrush(QColor("#9DA3AA") if key != "steel" else QColor("#6F777F"))
        p.drawPolygon(QPolygonF([QPointF(px / 2 + x * k, px / 2 - y * k) for x, y in poly]))
        if key in ("hex", "steel"):
            p.setBrush(QColor("white"))
            p.drawPolygon(QPolygonF([QPointF(px / 2 + x * k * 0.55, px / 2 - y * k * 0.55) for x, y in poly]))
    else:
        _draw_type(p, part, key, px)
    p.end()
    return QIcon(pm)


def _draw_type(p, part, key, px):
    """A small picture of each type: the roof's shape, the grid lines a beam or wall row runs on, the slab's bays,
    the stair's plan, the opening's elevation."""
    ink, red, conc = QColor("#4A525A"), QColor("#C0392B"), QColor("#B9BEC4")
    roof, wall = QColor("#B5523B"), QColor("#D9C9A8")
    m = px * 0.12
    W = px - 2 * m

    def Q(x, y):                                       # 0..1 box → pixels (y up)
        return QPointF(m + x * W, px - m - y * W)

    def poly(pts, brush, pen=ink):
        p.setPen(QPen(pen, 1.2))
        p.setBrush(brush)
        p.drawPolygon(QPolygonF([Q(*q) for q in pts]))
    if part in ("roof", "roof_frame"):
        fill = roof if part == "roof" else QColor(0, 0, 0, 0)
        poly([(0.1, 0.0), (0.9, 0.0), (0.9, 0.35), (0.1, 0.35)], wall)
        if key == "gable":
            poly([(0.0, 0.35), (1.0, 0.35), (0.5, 0.85)], fill)
        elif key == "hip":
            poly([(0.0, 0.35), (1.0, 0.35), (0.72, 0.75), (0.28, 0.75)], fill)
        elif key == "shed":
            poly([(0.0, 0.35), (1.0, 0.35), (1.0, 0.75)], fill)
        else:
            poly([(0.05, 0.35), (0.95, 0.35), (0.95, 0.45), (0.05, 0.45)], QColor("#9DA3AA"))
        if part == "roof_frame":
            p.setPen(QPen(ink, 0.8))
            for t in (0.2, 0.35, 0.5, 0.65, 0.8):
                p.drawLine(Q(t, 0.35), Q(0.5 if key != "shed" else 1.0, 0.85 if key == "gable" else 0.75))
    elif part in ("beam", "wall", "stump") and key not in ("stump",):
        X, Y = (0.0, 0.33, 0.67, 1.0), (0.0, 0.5, 1.0)
        p.setPen(QPen(QColor("#9AA5B4"), 0.8, Qt.DashLine))
        for x in X:
            p.drawLine(Q(x, 0), Q(x, 1))
        for y in Y:
            p.drawLine(Q(0, y), Q(1, y))
        col = red if part != "wall" else QColor("#8C6A3C")
        p.setPen(QPen(col, 3 if part == "wall" else 2.4))
        k = {"gb": "all", "gb_out": "out"}.get(key, key)
        if k in ("all", "x"):
            for x in X:
                p.drawLine(Q(x, 0), Q(x, 1))
        if k in ("all", "y"):
            for y in Y:
                p.drawLine(Q(0, y), Q(1, y))
        if k == "out":
            p.drawLine(Q(0, 0), Q(1, 0))
            p.drawLine(Q(1, 0), Q(1, 1))
            p.drawLine(Q(1, 1), Q(0, 1))
            p.drawLine(Q(0, 1), Q(0, 0))
    elif part == "stump":
        poly([(0.1, 0.0), (0.9, 0.0), (0.9, 0.2), (0.1, 0.2)], conc)
        poly([(0.38, 0.2), (0.62, 0.2), (0.62, 0.8), (0.38, 0.8)], QColor("#9DA3AA"))
        poly([(0.0, 0.8), (1.0, 0.8), (1.0, 0.95), (0.0, 0.95)], conc)
    elif part == "slab":
        p.setPen(QPen(QColor("#9AA5B4"), 0.8, Qt.DashLine))
        for x in (0.0, 0.5, 1.0):
            p.drawLine(Q(x, 0), Q(x, 1))
        for y in (0.0, 0.5, 1.0):
            p.drawLine(Q(0, y), Q(1, y))
        if key == "bay":
            poly([(0.0, 0.0), (0.5, 0.0), (0.5, 0.5), (0.0, 0.5)], conc)
        else:
            poly([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)], conc if key != "ground" else QColor("#C8B48A"))
        if key == "plank":
            p.setPen(QPen(ink, 0.8))
            for t in (0.2, 0.4, 0.6, 0.8):
                p.drawLine(Q(t, 0), Q(t, 1))
    elif part == "deck":
        poly([(0.0, 0.35), (1.0, 0.35), (1.0, 1.0), (0.0, 1.0)], QColor("#E4E7EB"))
        sd = {"y0": (0.0, 0.0, 1.0, 0.35), "y1": (0.0, 0.65, 1.0, 1.0), "x0": (0.0, 0.0, 0.35, 1.0),
              "x1": (0.65, 0.0, 1.0, 1.0)}[key]
        if key == "y1":
            poly([(0.0, 0.0), (1.0, 0.0), (1.0, 0.65), (0.0, 0.65)], QColor("#E4E7EB"))
        elif key in ("x0", "x1"):
            poly([(0.35 if key == "x0" else 0.0, 0.0), (1.0 if key == "x0" else 0.65, 0.0),
                  (1.0 if key == "x0" else 0.65, 1.0), (0.35 if key == "x0" else 0.0, 1.0)], QColor("#E4E7EB"))
        poly([(sd[0], sd[1]), (sd[2], sd[1]), (sd[2], sd[3]), (sd[0], sd[3])], QColor("#C9A27A"))
        p.setPen(QPen(ink, 1.6))
        for t in (0.0, 0.5, 1.0):
            if key in ("y0", "y1"):
                p.drawLine(Q(t, sd[1]), Q(t, sd[3]))
            else:
                p.drawLine(Q(sd[0], t), Q(sd[2], t))
    elif part == "stair":
        steps = 6
        if key == "straight":
            for i in range(steps):
                poly([(0.3, i / steps), (0.7, i / steps), (0.7, (i + 1) / steps), (0.3, (i + 1) / steps)], conc)
        elif key == "L":
            for i in range(3):
                poly([(0.1, i * 0.2), (0.4, i * 0.2), (0.4, (i + 1) * 0.2), (0.1, (i + 1) * 0.2)], conc)
            poly([(0.1, 0.6), (0.4, 0.6), (0.4, 0.9), (0.1, 0.9)], QColor("#9DA3AA"))
            for i in range(3):
                poly([(0.4 + i * 0.18, 0.6), (0.58 + i * 0.18, 0.6), (0.58 + i * 0.18, 0.9), (0.4 + i * 0.18, 0.9)], conc)
        else:
            for i in range(3):
                poly([(0.1, i * 0.2), (0.45, i * 0.2), (0.45, (i + 1) * 0.2), (0.1, (i + 1) * 0.2)], conc)
                poly([(0.55, i * 0.2), (0.9, i * 0.2), (0.9, (i + 1) * 0.2), (0.55, (i + 1) * 0.2)], conc)
            poly([(0.1, 0.6), (0.9, 0.6), (0.9, 0.9), (0.1, 0.9)], QColor("#9DA3AA"))
    elif part == "opening":
        poly([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)], wall)
        wood, glass = QColor("#8B5A2B"), QColor("#A8D0E6")
        if key == "door":
            poly([(0.3, 0.0), (0.7, 0.0), (0.7, 0.8), (0.3, 0.8)], wood)
        elif key == "door2":
            poly([(0.15, 0.0), (0.5, 0.0), (0.5, 0.8), (0.15, 0.8)], wood)
            poly([(0.5, 0.0), (0.85, 0.0), (0.85, 0.8), (0.5, 0.8)], wood)
        elif key == "window":
            poly([(0.15, 0.35), (0.5, 0.35), (0.5, 0.8), (0.15, 0.8)], glass)
            poly([(0.5, 0.35), (0.85, 0.35), (0.85, 0.8), (0.5, 0.8)], glass)
        else:
            poly([(0.15, 0.65), (0.85, 0.65), (0.85, 0.85), (0.15, 0.85)], glass)
            p.setPen(QPen(ink, 0.8))
            for t in (0.3, 0.45, 0.6, 0.75):
                p.drawLine(Q(t, 0.65), Q(t, 0.85))
    else:
        from plugins.wanic_build_bar import _icon
        p.drawPixmap(3, 3, _icon(part, px - 6).pixmap(px - 6, px - 6))


def _spin(lo, hi, step, val, suffix=" ม.", dec=2):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    w.setSuffix(suffix)
    return w


class SelfBuildPanel(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.d = S.defaults()
        from core import wanic_rebar_tool as T
        self.d.update({k: v for k, v in T.default_spec().items() if k in ("w", "l", "mesh", "col_main", "tie")})
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        head = QLabel("<b>WANIC สร้างเอง ทีละส่วน</b> — เลือกส่วนของอาคาร (กริด → หลังคา) เลือกรูปแบบ กำหนดขนาด "
                      "แล้วกด «สร้าง» · เริ่มจากกริด แล้ววางเสาเข็ม ฐานราก เสา คาน … ตามจุดตัดกริด")
        head.setWordWrap(True)
        lay.addWidget(head)
        # the parts, in the order a building goes up
        prow = QGridLayout()
        self.parts = QButtonGroup(self)
        self.parts.setExclusive(True)
        from plugins.wanic_build_bar import _icon
        for i, part in enumerate(S.ORDER):
            b = QToolButton()
            b.setIcon(_icon(part, 28))
            b.setIconSize(QSize(28, 28))
            b.setText(S.PARTS[part][0])
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setMinimumWidth(64)
            self.parts.addButton(b, i)
            prow.addWidget(b, i // 4, i % 4)             # 4 a row: the dock is narrow
        lay.addLayout(prow)
        self.parts.idToggled.connect(lambda _i, on: on and self._part_changed())
        self.type_box = QGridLayout()
        lay.addLayout(self.type_box)
        self.types = QButtonGroup(self)
        self.types.setExclusive(True)
        self.form = QFormLayout()
        lay.addLayout(self.form)
        self.widgets = {}
        self.where = QComboBox()
        self.where.addItem("วางที่จุด (X Y Z ด้านล่าง)", "point")
        self.where.addItem("วางทุกจุดตัดกริด (กริดล่าสุดที่สร้าง)", "grid")
        self.x = _spin(-100000, 100000, 0.5, 0.0)
        self.y = _spin(-100000, 100000, 0.5, 0.0)
        self.z = _spin(-1000, 1000, 0.1, 0.0)
        self.along_y = QComboBox()
        self.along_y.addItem("ตามแนวแกน x (ผนังแนว A B C …)", False)
        self.along_y.addItem("ตามแนวแกน y (ผนังแนว 1 2 3 …)", True)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        b = QPushButton("🧱 สร้าง")
        b.clicked.connect(lambda _=False: safe(self, self.make))
        lay.addWidget(b)
        b2 = QPushButton("📍 ใช้จุดที่เลือกในโมเดลเป็นตำแหน่ง")
        b2.clicked.connect(lambda _=False: safe(self, self.at_selection))
        lay.addWidget(b2)
        # owner 31 Dec «ทำปุ่มคำนวณโครงสร้าง»: the set built here through the program's own calculation
        bc = QPushButton("🧮 คำนวณโครงสร้าง (ทั้งชุดที่สร้างเอง)")
        bc.setToolTip("ส่งกริดและขนาดที่เลือกไว้เข้าแผง «ออกแบบอาคาร» คำนวณตามมาตรฐาน วสท. มยผ. ไล่น้ำหนักหลังคา → เสาเข็ม "
                      "ปรับขนาดที่ไม่ผ่าน (เพิ่มเหล็กก่อน แล้วขยายหน้าตัด) สร้างโมเดลใหม่ตามผลคำนวณ — ชิ้นที่สร้างเองซ่อนไว้ ย้อนกลับได้")
        bc.clicked.connect(lambda _=False: safe(self, self.calc_structure))
        lay.addWidget(bc)
        from PySide6.QtWidgets import QPlainTextEdit
        self.calc_out = QPlainTextEdit()
        self.calc_out.setReadOnly(True)
        self.calc_out.setPlaceholderText("ผลคำนวณโครงสร้างจะแสดงที่นี่")
        self.calc_out.setMinimumHeight(160)
        lay.addWidget(self.calc_out)
        lay.addWidget(QLabel("<b>ปริมาณงาน (BOQ)</b> ทุกชิ้นที่สร้างด้วยแผงนี้ (ไม่รวมที่ซ่อน) — รวมตามรายการ"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["รายการ", "หน่วย", "ปริมาณ"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setMinimumHeight(180)
        lay.addWidget(self.table, 1)
        b3 = QPushButton("📤 ส่งออก BOQ CSV…")
        b3.clicked.connect(lambda _=False: safe(self, self.export_csv))
        lay.addWidget(b3)
        self.parts.button(0).setChecked(True)

    # ---- the page of a part ------------------------------------------------------------------------------------
        # owner 2 Jan «ให้เพิ่มปุ่มการทำงานทุกปุ่ม รัน 1 2 3 ทุกงาน ว่าเริ่มงานจากจุดไหน»: every button numbered
        from core import wanic_steps as _ST
        self.steps_missing = _ST.apply(self, "selfbuild")
    def part(self) -> str:
        return S.ORDER[max(self.parts.checkedId(), 0)]

    def show_part(self, part: str):
        i = S.ORDER.index(part)
        if self.parts.button(i).isChecked():
            self._part_changed()
        else:
            self.parts.button(i).setChecked(True)

    def _types_of(self, part):
        if part == "footing":
            from core import wanic_rebar_tool as T
            return [(k, n.replace("ฐานรากเข็ม ", "เข็ม ").replace(" (ไม่มีเสาเข็ม)", "").split(" (")[0]) for k, n, _ in T.TYPES]
        return S.PARTS[part][2]

    def _part_changed(self):
        part = self.part()
        try:                                              # the point kept from page to page (read before the rows go)
            keep = (self.x.value(), self.y.value(), self.z.value())
        except RuntimeError:
            keep = (0.0, 0.0, 0.0)
        while self.type_box.count():
            w = self.type_box.takeAt(0).widget()
            if w is not None:                              # gone at once, not at the next idle moment
                self.types.removeButton(w)
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for i, (key, name) in enumerate(self._types_of(part)):
            b = QToolButton()
            b.setIcon(_type_icon(part, key))
            b.setIconSize(QSize(44, 44))
            b.setText(name)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setMinimumWidth(88)
            b.setProperty("key", key)
            self.types.addButton(b, i)
            self.type_box.addWidget(b, i // 3, i % 3)
        if self.types.buttons():
            self.types.buttons()[0].setChecked(True)
        while self.form.rowCount():
            self.form.removeRow(0)
        self.widgets = {}
        for f in FIELDS.get(part, []):
            key, label, kind = f[0], f[1], f[2]
            val = self.d.get(key, "")
            if kind == "text":
                w = QLineEdit(str(val))
            else:
                w = _spin(f[3], f[4], f[5], float(val or 0.0),
                          {"deg": " °", "kg": " กก./ตร.ม.", "n": ""}.get(kind, " ม."),
                          {"deg": 1, "kg": 0, "n": 0}.get(kind, 2))
            self.widgets[key] = w
            self.form.addRow(label, w)
        # rebuilt on every page (removeRow deletes the widgets it holds)
        self.where = QComboBox()
        self.where.addItem("วางที่จุด (X Y Z ด้านล่าง)", "point")
        self.where.addItem("วางทุกจุดตัดกริด (กริดล่าสุดที่สร้าง)", "grid")
        if part in AT_NODES:
            self.where.setCurrentIndex(1 if S.grids(self.app.scene) else 0)
            self.form.addRow("ตำแหน่ง", self.where)
        x0, y0, z0 = keep
        self.x, self.y, self.z = _spin(-100000, 100000, 0.5, x0), _spin(-100000, 100000, 0.5, y0), _spin(-1000, 1000, 0.1, z0)
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        for w in (self.x, self.y, self.z):
            h.addWidget(w)
        self.form.addRow("จุด X Y Z" + (" (มุมซ้ายล่างของกริด · Z = ระดับดินเดิม)" if part == "grid" else " (Z = ระดับดินเดิม)"), row)
        if part == "opening":
            self.along_y = QComboBox()
            self.along_y.addItem("อยู่ในผนังแนวแกน x (ผนังแนว A B C …)", False)
            self.along_y.addItem("อยู่ในผนังแนวแกน y (ผนังแนว 1 2 3 …)", True)
            self.form.addRow("แนวผนัง", self.along_y)
        self.types.buttonToggled.connect(lambda *_a: self._update_info())
        for w in self.widgets.values():
            (w.textChanged if isinstance(w, QLineEdit) else w.valueChanged).connect(lambda *_a: self._update_info())
        self._update_info()
        self.refresh()

    def type_key(self) -> str:
        b = self.types.checkedButton()
        return b.property("key") if b is not None else ""

    def spec(self) -> dict:
        sp = dict(self.d)
        for k, w in self.widgets.items():
            sp[k] = w.text() if isinstance(w, QLineEdit) else w.value()
            self.d[k] = sp[k]                               # one value for every page (a level set once holds)
        sp["type"] = self.type_key()
        if self.part() == "grid" and sp["type"] == "custom":
            sp["own"] = True
        sp["at"] = (self.x.value(), self.y.value(), self.z.value())
        sp["where"] = self.where.currentData() if self.part() in AT_NODES else "point"
        if self.part() == "opening":
            sp["along_y"] = bool(self.along_y.currentData())
        return sp

    def _update_info(self):
        part = self.part()
        g = S.grids(self.app.scene)
        t = [f"<b>{S.PARTS[part][0]}</b>"]
        if part == "grid":
            try:
                xs, ys = S.grid_lines(self.spec())
                t.append(f"{len(xs) - 1} × {len(ys) - 1} ช่อง · {xs[-1] - xs[0]:.2f} × {ys[-1] - ys[0]:.2f} ม. · "
                         f"จุดตัดกริด {len(xs) * len(ys)} จุด (แกน 1 2 3 … ตามแนว x, A B C … ตามแนว y)")
            except ValueError as e:
                t.append(f"<span style='color:#B01E33'>{e}</span>")
        elif part not in POINT_ONLY:
            t.append(f"กริดล่าสุด: {len(g[-1][0]) - 1} × {len(g[-1][1]) - 1} ช่อง" if g else
                     "<span style='color:#B01E33'>ยังไม่มีกริด — สร้างกริดก่อน (หรือวางที่จุด)</span>")
        if part == "stair":
            t.append(S.SOURCE_STAIR)
        t.append(f"ขนาดเริ่มต้น: {S.SOURCE_DEFAULTS}")
        if part not in ("grid",):
            t.append(S.NOT_DESIGNED)
        self.info.setText(" · ".join(t))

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
        part = self.part()
        grids = S.grids(self.app.scene)
        groups = S.build(part, self.spec(), grids[-1] if grids else None)
        cmds = []
        try:
            from plugins.wanic_building import _LayersCommand
            cmds.append(_LayersCommand(sorted({g.layer for g in groups if getattr(g, "layer", None)}), ()))
        except Exception:                                  # noqa: BLE001 - layers by name still work
            pass
        # an opening cuts the wall it stands in, whichever was built first (owner 31 Dec)
        for g, mesh, qty, cut in S.rework_walls(list(getattr(self.app.scene, "groups", []) or []) + list(groups)):
            if any(g is n_ for n_ in groups):
                g.mesh = mesh
                g.ext[S.EXT].update(qty=qty, cut=cut)
            else:
                cmds.append(_WallCutCommand(g, mesh, qty, cut))
        cmds += [InsertGroupCommand(g) for g in groups]
        vp = self.app.viewport
        vp.history.execute(CompoundCommand(cmds))
        n = getattr(vp, "notify_scene_changed", None)
        if callable(n):
            n()
        vp.update()
        self.refresh()
        self._update_info()
        f = getattr(vp, "flash_status", None)
        if callable(f):
            f(f"สร้าง{S.PARTS[part][0]} {len(groups)} ชิ้นแล้ว")
        return groups

    def calc_structure(self):
        """The set built here as the building panel's job, designed to pass and checked (wanic_autodesign,
        wanic_building.recalc_all), the model built again from the result — the self-built pieces hidden (undoable).
        Returns {"before", "after", "lines", "used", "text"}."""
        import copy
        import os
        from core import wanic_autodesign as AU
        from core import wanic_building as B
        d, used = S.to_building_data(self.app.scene)
        bad0, _r = B.recalc_all(copy.deepcopy(d))
        d2 = copy.deepcopy(d)
        out = AU.design(d2)
        d2["auto_designed"] = True
        bad, _r = B.recalc_all(d2)
        pn = getattr(getattr(self.app, "window", None), "_wanic_building", None)
        rebuilt = False
        if pn is not None:
            try:
                had = any(f.get("rooms") for f in (pn.data().get("floors") or []))
            except Exception:                              # noqa: BLE001 - no building document yet
                had = False
            if had and self.isVisible() and not os.environ.get("WANIC_OFFLINE"):
                # review 31 Dec: a building already designed in «ออกแบบอาคาร» is replaced by this set — asked first
                ans = QMessageBox.question(
                    self, TITLE, "ในแผง «ออกแบบอาคาร» มีอาคารที่ออกแบบไว้แล้ว — การคำนวณชุดที่สร้างเองจะแทนที่อาคารนั้น "
                                 "(ย้อนกลับด้วย Undo ได้เฉพาะการซ่อนชิ้นที่สร้างเอง)\n\nต้องการแทนที่หรือไม่?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
                if ans != QMessageBox.Yes:
                    return {"before": len(bad0), "after": len(bad), "lines": out.get("lines") or [], "used": used,
                            "text": "ยกเลิก — ไม่แทนที่อาคารเดิม", "rebuilt": False}
            pn._write(d2)
            # the rebuild deletes what earlier builds made: the pieces built here are kept out of it (they were lost —
            # the grid, the stairs, the doors and windows with them), then hidden, undoably
            from core import wanic_building as B_
            from core.history import HideCommand
            mine = [g for g in getattr(self.app.scene, "groups", []) or []
                    if (getattr(g, "ext", None) or {}).get(S.EXT) and not getattr(g, "hidden", False)]
            kept = []
            for g in mine:
                rec = (g.ext or {}).get(B_.EXT_KEY)
                if rec and rec.get("part") in ("structure", "roof"):
                    kept.append((rec, rec["part"]))
                    rec["part"] = "selfbuild"
            try:
                pn.build(("structure", "roof"))
            finally:
                for rec, part in kept:
                    rec["part"] = part
            # the stair stays: the design makes none (a one-storey set)
            hide = [g for g in mine if g in self.app.scene.groups and (g.ext.get(S.EXT) or {}).get("part") != "stair"]
            if hide:
                self.app.viewport.history.execute(HideCommand(hide, True))
            rebuilt = True
        n_rooms = len(d["floors"][0]["rooms"])
        t = [f"คำนวณโครงสร้างชุดที่สร้างเอง: กริด {len(d['selfbuild']['xs']) - 1} × {len(d['selfbuild']['ys']) - 1} ช่อง "
             f"({n_rooms} ห้อง) ชั้นเดียว",
             "", "ขนาดที่ผู้ใช้เลือก (ใช้เป็นค่าเริ่ม):"]
        t += [f"  • {a}: {b}" + (f" — {c}" if c != "จากชิ้นที่สร้างเอง" else "") for a, b, c in used]
        t += ["", f"ตรวจด้วยขนาดที่เลือก: ไม่ผ่าน {len(bad0)} รายการ",
              f"โปรแกรมปรับให้ผ่าน {len(out.get('lines') or [])} รายการ (เพิ่มเหล็กก่อน แล้วขยายหน้าตัดทีละ 5 ซม.):"]
        t += [f"  • {ln}" for ln in out.get("lines") or []]
        t += ["", ("✓ หลังปรับ: ผ่านทุกรายการ" if not bad else
                   f"✗ หลังปรับ: ยังไม่ผ่าน {len(bad)} รายการ — " + ", ".join(m.name for m in bad[:8]))]
        t.append("โมเดลสร้างใหม่ตามผลคำนวณแล้ว (ชิ้นที่สร้างเองซ่อนไว้ กด Undo ย้อนได้) · รายการคำนวณ แบบ และ BOQ "
                 "ฉบับเต็ม: แผง «ออกแบบอาคาร»" if rebuilt else "ยังไม่ได้สร้างโมเดลใหม่ (ไม่พบแผง «ออกแบบอาคาร»)")
        t.append("ที่มาของการคำนวณ: ตัวคำนวณโครงสร้างของโปรแกรม (มาตรฐาน วสท. / มยผ. ตามรายการคำนวณ) — เหมือนแผง «ออกแบบอาคาร»")
        txt = "\n".join(t)
        self.calc_out.setPlainText(txt)
        if self.isVisible() and not os.environ.get("WANIC_OFFLINE"):
            QMessageBox.information(self, TITLE, txt[:3000])
        self.refresh()
        return {"before": len(bad0), "after": len(bad), "lines": out.get("lines") or [], "used": used, "text": txt,
                "rebuilt": rebuilt}

    def sync_walls(self) -> int:
        """The walls built here kept to the openings that are there now (review 31 Dec): a door or window erased —
        or brought back by Undo — leaves no hole behind / cuts it again. Derived from the scene each time, so the
        history needs no step of its own. Returns how many walls changed."""
        if getattr(self, "_syncing", False):
            return 0
        self._syncing = True
        try:
            n = 0
            for g, mesh, qty, cut in S.rework_walls(list(getattr(self.app.scene, "groups", []) or [])):
                g.mesh = mesh
                g.ext[S.EXT].update(qty=qty, cut=cut)
                n += 1
            if n:
                sc = self.app.scene
                sc.version = getattr(sc, "version", 0) + 1
            return n
        finally:
            self._syncing = False

    def refresh(self):
        try:
            self.sync_walls()
        except Exception:                                   # noqa: BLE001 - the walls as they are
            pass
        rows = S.totals(S.boq(self.app.scene))
        self.table.setRowCount(len(rows))
        for i, (item, unit, q) in enumerate(rows):
            for j, v in enumerate((item, unit, f"{q:,.3f}")):
                self.table.setItem(i, j, QTableWidgetItem(v))

    def export_csv(self):
        rows = S.boq(self.app.scene)
        if not rows:
            QMessageBox.information(self, TITLE, "ยังไม่มีชิ้นที่สร้างด้วยแผงนี้ในโมเดล")
            return None
        path, _ = QFileDialog.getSaveFileName(self, "ส่งออก BOQ สร้างเอง", "BOQ สร้างเอง.csv", "CSV (*.csv)")
        if not path:
            return None
        import csv
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["ชิ้น", "รายการ", "หน่วย", "ปริมาณ"])
            for r in rows:
                w.writerow([r[0], r[1], r[2], f"{r[3]:.3f}"])
            w.writerow([])
            w.writerow(["รวม", "รายการ", "หน่วย", "ปริมาณ"])
            for item, unit, q in S.totals(rows):
                w.writerow(["", item, unit, f"{q:.3f}"])
        return path


def setup(app) -> None:
    from PySide6.QtWidgets import QFrame, QScrollArea
    from core import wanic_tabs
    panel = SelfBuildPanel(app)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidget(panel)
    dock = app.add_panel(TITLE, scroll, icon=wanic_tabs.icon_key(TITLE), start_hidden=True)
    app.window._wanic_selfbuild = panel

    def show(part=None):
        app.show_panel(dock)
        dock.raise_()
        if part:
            panel.show_part(part)
        panel.refresh()
    app.window._wanic_selfbuild_show = show
    app.on_document_changed(lambda *_a: safe(panel, panel.refresh))
    app.add_menu_action("WANIC สร้างเอง ทีละส่วน (กริด → หลังคา)…", show,
                        tip="คลิก เลือก วาง: กริด เสาเข็ม ฐานราก ตอม่อ คานคอดิน เสา คาน พื้น บันได ผนัง ประตูหน้าต่าง "
                            "โครงหลังคา หลังคา — ฝึกสร้างเอง พร้อม BOQ")
