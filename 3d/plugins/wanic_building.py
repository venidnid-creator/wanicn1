# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — "WANIC ออกแบบอาคาร" (room plan → frame → roof → BOQ).
# Developed for WANICNSURVEY by นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ, 2569.
"""วางผังห้อง แล้วสร้างโครงสร้างและโครงหลังคาอัตโนมัติ.

A plan canvas (one floor at a time, the floor below shown faintly) where
rectangular rooms are placed, dragged with snapping, rotated and resized;
then one click builds footings, stumps, columns, beams, slabs and walls,
and a gable or hip steel roof with its covering. Rebuilding replaces what
the previous build made (one undo step); the price lines go straight into
WANIC ถอดปริมาณ. The layout engine is :mod:`core.wanic_building`.
"""
from __future__ import annotations

from core.wanic_ui import safe as _safe

import copy
import json
import os

import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMenu, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QTextEdit, QVBoxLayout, QWidget,
)

from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_downloads as WD
from core.wanic_sign import label_html

TITLE = "ออกแบบอาคาร"
#: a BOQ line or a price with no price yet — to be filled in before the export
ORANGE_BG = QColor("#FDBA74")
ORANGE_INK = QColor("#431407")
NAVY = QColor("#0F2A44")
ROOM = QColor(64, 170, 110, 70)
ROOM_EDGE = QColor(30, 120, 70)
SEL = QColor("#E8772E")
GHOST = QColor(120, 130, 140, 60)
FOOT = QColor(150, 120, 210, 90)
FOOT_EDGE = QColor(120, 90, 190)
AXIS = QColor(90, 120, 160)
AXIS_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def fixture_size(fx) -> tuple[float, float]:
    spec = CAT.SANITARY.get(fx.get("type"))
    w, d = (spec[3], spec[4]) if spec else (0.4, 0.4)
    return (d, w) if int(fx.get("dir", 0)) % 2 else (w, d)


def axis_name(i: int) -> str:
    """A, B, … Z, AA, AB … (I and O skipped, as on drawings)."""
    n = len(AXIS_LETTERS)
    out = ""
    i += 1
    while i > 0:
        i, r = divmod(i - 1, n)
        out = AXIS_LETTERS[r] + out
    return out



#: the owner (30 Nov): «ห้องเหมือนกัน สีเหมือนกัน ห้องไม่เหมือนกัน สีต่างกัน» — soft tints, one per
#: room type; a name we do not know gets its own tint from the name (always the same one)
ROOM_TINTS = {
    "ห้องนอน": "#BFDDBF", "ห้องนอนใหญ่": "#A9D4A9", "ห้องน้ำ": "#BFDDEE", "ห้องส้วม": "#BFDDEE",
    "ห้องอาบน้ำ": "#A8D0EA", "ห้องครัว": "#F4D9A8", "ห้องนั่งเล่น": "#F3E3B5", "ห้องรับแขก": "#F3E3B5",
    "ห้องทานอาหาร": "#F2CFAE", "ห้องทำงาน": "#D9CCEB", "ห้องประชุม": "#D2C3EA", "ห้องเก็บของ": "#DCD6CC",
    "ทางเดิน": "#E8E3D6", "บันได": "#E3DACB", "ห้องหน้าบ้าน": "#F6D2C2", "ระเบียง": "#F6D2C2",
    "ห้องซักล้าง": "#C9E4E1", "ห้องสันทนาการ": "#F1C9D6", "ห้องต้อนรับ": "#F0D6B8", "โรงจอดรถ": "#D6D6D6",
}


def room_fill(name):
    """The plan's tint of a room by its type (alpha 120 so the grid shows through)."""
    from PySide6.QtGui import QColor
    nm = (name or "").strip()
    key = next((k for k in sorted(ROOM_TINTS, key=len, reverse=True) if nm.startswith(k)), None)
    if key:
        c = QColor(ROOM_TINTS[key])
    else:
        h = sum(ord(ch) * (i + 7) for i, ch in enumerate(nm)) % 360
        c = QColor.fromHsl(h, 120, 205)
    c.setAlpha(150)
    return c

class _SkirtChip(QLabel):
    """A skirting type to drag onto a room of the plan."""

    def __init__(self, key, text):
        super().__init__(text)
        self.key = key
        c = B.SKIRTING_COLORS.get(key, (1.0, 1.0, 1.0))
        col = QColor.fromRgbF(*c)
        fg = "#111827" if col.lightness() > 120 else "#FFFFFF"
        self.setStyleSheet(f"background:{col.name()};color:{fg};border:1px solid #9CA3AF;"
                           "border-radius:5px;padding:3px 7px;")
        self.setToolTip("ลากไปวางบนห้องในผัง (ห้องที่เลือกไว้หลายห้อง: วางบนห้องใดห้องหนึ่ง)")
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, ev):               # noqa: N802 - Qt override
        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QDrag
        drag = QDrag(self)
        md = QMimeData()
        md.setData(PlanCanvas.SKIRT_MIME, self.key.encode())
        drag.setMimeData(md)
        drag.setPixmap(self.grab())
        drag.exec(Qt.CopyAction)


class PlanCanvas(QWidget):
    """The plan of one floor, in metres (x right, y up)."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setMinimumHeight(320)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.scale = 40.0                       # pixels per metre
        self.origin = QPointF(40, 280)          # screen point of (0, 0)
        self.selected = None                    # room / item id
        self.multi: set = set()                 # several selected rooms
        self._drag = None                       # ("rooms", …) or ("stair", …)
        self._band = None                       # rubber band (start, now)
        self._pan = None
        self._hover = None
        self.setAcceptDrops(True)                # บัวเชิงผนัง dragged onto a room

    # ---- coordinates ------------------------------------------------------
    def _paint_symbol(self, p, op, seg, rooms, st, w, color):
        """สัญลักษณ์ประตู-หน้าต่าง: the leaf and its arc on the side it opens
        to, sliding arrows, awning V, louvres (core.wanic_opening_sym)."""
        from core import wanic_opening_sym as OS
        try:
            sym = OS.symbol(op, seg[0], seg[1], rooms, float(st["wall_t"]), w)
        except Exception:                             # noqa: BLE001 - a symbol never breaks the plan
            return
        p.save()
        pen = QPen(color, 1.4)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for a, b in sym["lines"]:
            p.drawLine(self.to_screen(*a), self.to_screen(*b))
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        for a, b in sym["dashed"]:
            p.drawLine(self.to_screen(*a), self.to_screen(*b))
        thin = QPen(color, 1.0, Qt.DashLine)
        p.setPen(thin)
        for (cx, cy), r, a0, a1 in sym["arcs"]:
            n = max(8, int((a1 - a0) / 6))
            pts = [self.to_screen(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                                  cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
            p.drawPolyline(QPolygonF(pts))
        p.setPen(QPen(color, 1.4))
        for a, b in sym["arrows"]:
            ta, tb = self.to_screen(*a), self.to_screen(*b)
            p.drawLine(ta, tb)
            d = tb - ta
            L = math.hypot(d.x(), d.y()) or 1.0
            ux, uy = d.x() / L, d.y() / L
            for s_ in (1, -1):
                p.drawLine(tb, tb - QPointF(ux * 7 - s_ * uy * 4, uy * 7 + s_ * ux * 4))
        if sym["label"] and self.scale >= 28:
            pos, text = sym["label"]
            q = self.to_screen(*pos)
            f = p.font()
            f.setPointSizeF(max(7.0, f.pointSizeF() * 0.85))
            p.setFont(f)
            p.drawText(QRectF(q.x() - 40, q.y() - 8, 80, 16), Qt.AlignCenter, text)
        p.restore()

    def to_screen(self, x, y) -> QPointF:
        return QPointF(self.origin.x() + x * self.scale,
                       self.origin.y() - y * self.scale)

    def to_world(self, pt):
        return ((pt.x() - self.origin.x()) / self.scale,
                (self.origin.y() - pt.y()) / self.scale)

    def rooms(self):
        return self.panel.rooms()

    SKIRT_MIME = "application/x-wanic-skirting"

    def dragEnterEvent(self, ev):                # noqa: N802 - Qt override
        if ev.mimeData().hasFormat(self.SKIRT_MIME):
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev):                 # noqa: N802 - Qt override
        if ev.mimeData().hasFormat(self.SKIRT_MIME):
            x, y = self.to_world(ev.position())
            rm = self.room_at(x, y)
            self._hover = rm["id"] if rm else None
            self.update()
            ev.acceptProposedAction()

    def dropEvent(self, ev):                     # noqa: N802 - Qt override
        if not ev.mimeData().hasFormat(self.SKIRT_MIME):
            return
        key = bytes(ev.mimeData().data(self.SKIRT_MIME)).decode()
        x, y = self.to_world(ev.position())
        rm = self.room_at(x, y)
        if rm is None:
            self.panel.status.setText("วางบัวบนห้องในผัง — ปล่อยเมาส์ในห้องที่ต้องการ")
            return
        ids = self.selected_rooms() if self.is_selected(rm["id"]) else {rm["id"]}
        self.panel.set_room_skirting(ids or {rm["id"]}, key)
        ev.acceptProposedAction()

    def room_at(self, x, y):
        for rm in reversed(self.rooms()):
            if (rm["x"] <= x <= rm["x"] + rm["w"]
                    and rm["y"] <= y <= rm["y"] + rm["d"]):
                return rm
        return None

    def fit(self):
        rooms = self.rooms() + self.panel.rooms(self.panel.floor - 1)
        fp = B.footprint(rooms) or (0, 0, 10, 8)
        w = max(fp[2] - fp[0], 4.0) + 3
        h = max(fp[3] - fp[1], 4.0) + 3
        self.scale = max(8.0, min(self.width() / w, self.height() / h))
        cx, cy = (fp[0] + fp[2]) / 2, (fp[1] + fp[3]) / 2
        self.origin = QPointF(self.width() / 2 - cx * self.scale,
                              self.height() / 2 + cy * self.scale)
        self.update()

    # ---- painting -----------------------------------------------------------
    def is_selected(self, rid) -> bool:
        return rid == self.selected or rid in self.multi

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#FBFAF6"))
        data = self.panel.data()
        st = B.settings_of(data)
        lib = B.library_of(data)
        grid = float(st.get("grid", 0.5)) or 0.5
        x0, y1 = self.to_world(QPointF(0, 0))
        x1, y0 = self.to_world(QPointF(self.width(), self.height()))
        step = grid
        while step * self.scale < 8:
            step *= 2
        p.setPen(QPen(QColor(225, 222, 212), 1))
        i = math.floor(x0 / step)
        while i * step <= x1:
            sx = self.to_screen(i * step, 0).x()
            p.drawLine(QPointF(sx, 0), QPointF(sx, self.height()))
            i += 1
        j = math.floor(y0 / step)
        while j * step <= y1:
            sy = self.to_screen(0, j * step).y()
            p.drawLine(QPointF(0, sy), QPointF(self.width(), sy))
            j += 1
        o = self.to_screen(0, 0)
        p.setPen(QPen(QColor(200, 60, 60), 1))
        p.drawLine(o, o + QPointF(30, 0))
        p.setPen(QPen(QColor(60, 150, 60), 1))
        p.drawLine(o, o + QPointF(0, -30))
        rooms = self.rooms()
        self._paint_axes(p, rooms)

        def rect_of(rm):
            a = self.to_screen(rm["x"], rm["y"] + rm["d"])
            return QRectF(a.x(), a.y(), rm["w"] * self.scale,
                          rm["d"] * self.scale)

        for rm in self.panel.rooms(self.panel.floor - 1):
            p.setPen(QPen(GHOST, 1, Qt.DashLine))
            p.setBrush(GHOST)
            p.drawRect(rect_of(rm))
        f = QFont(self.font())
        f.setPointSizeF(max(7.0, min(11.0, self.scale / 5)))
        p.setFont(f)
        # Footings under the ground floor (purple, sized by their mark).
        if self.panel.floor == 0 and self.panel.show_footings():
            for x, y in B.nodes(rooms):
                fm = B.node_mark(data, lib, x, y, "F")
                fw, fl = float(lib[fm]["w"]), float(lib[fm]["l"])
                q = self.to_screen(x, y)
                r = QRectF(q.x() - fw * self.scale / 2,
                           q.y() - fl * self.scale / 2,
                           fw * self.scale, fl * self.scale)
                p.setPen(QPen(FOOT_EDGE, 1))
                p.setBrush(FOOT)
                p.drawRect(r)
                if self.scale >= 25:
                    p.setPen(FOOT_EDGE)
                    cm = B.node_mark(data, lib, x, y, "C")
                    p.drawText(r.topRight() + QPointF(2, 10), f"{fm}/{cm}")
        for rm in rooms:
            r = rect_of(rm)
            sel = self.is_selected(rm["id"])
            p.setPen(QPen(SEL if sel else ROOM_EDGE, 2.5 if sel else 1.5))
            p.setBrush(QColor(232, 119, 46, 40) if sel else room_fill(rm.get("name")))
            p.drawRect(r)
            sk = B.room_skirting(B.settings_of(self.panel.data()), rm)
            if sk:                                   # บัว: a coloured line inside the walls
                c_ = B.SKIRTING_COLORS.get(sk, (0.8, 0.8, 0.8))
                p.setPen(QPen(QColor.fromRgbF(*c_).darker(130), 3))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r.adjusted(4, 4, -4, -4))
            p.setPen(NAVY)
            st_ = B.settings_of(self.panel.data())
            mark = B.slab_mark(lib, rm, self.panel.floor, B.floor_lift(st_) >= 0.30, st_.get("slab_system", "cast"))
            p.drawText(r, Qt.AlignCenter,
                       f"{rm.get('name', '')}\n{rm['w']:g} × {rm['d']:g} ม."
                       f"\n{mark}")
        # Stairs: the flight's outline, its treads and the way up.
        storeys = len(B.stacked(self.panel.data())[0])
        for stp in self.panel.items("stairs"):
            sel = self.is_selected(stp["id"])
            if not B.stair_used(stp, st, storeys, self.panel.floor):
                continue            # one storey: no flight is built, none drawn
            pl = B.stair_plan(stp, st)
            p.setPen(QPen(SEL if sel else NAVY, 2 if sel else 1.2))
            p.setBrush(QColor(255, 255, 255, 200))
            for poly in pl["polys"]:
                p.drawPolygon(QPolygonF([self.to_screen(*q) for q in poly]))
            for a_, b_ in pl["treads"]:
                p.drawLine(self.to_screen(*a_), self.to_screen(*b_))
            wk = [self.to_screen(*q) for q in pl["walk"]]
            p.setPen(QPen(QColor("#B01E33"), 1.6))
            p.drawPolyline(QPolygonF(wk))
            p.drawText(wk[-1] + QPointF(4, -4), "ขึ้น")
        # Doors and windows on the walls.
        segs = B.segments(rooms)
        for op in self.panel.items("openings"):
            w, _h, _sill = B.opening_size(op, st)
            hit = B.snap_to_segment(op["x"], op["y"], segs, 0.1)
            if hit is None:
                continue
            (p0, p1) = hit[2]
            L = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) or 1.0
            ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
            a = self.to_screen(op["x"] - ux * w / 2, op["y"] - uy * w / 2)
            b = self.to_screen(op["x"] + ux * w / 2, op["y"] + uy * w / 2)
            sel = self.is_selected(op["id"])
            color = QColor("#3BA3D8") if op.get("type") == "window" \
                else QColor("#E8772E")
            p.setPen(QPen(SEL if sel else color,
                          max(5.0, st["wall_t"] * self.scale * 1.6),
                          Qt.SolidLine, Qt.FlatCap))
            p.drawLine(a, b)
            self._paint_symbol(p, op, hit[2], rooms, st, w, SEL if sel else color.darker(130))
            if self.scale >= 20:
                code, _spec = CAT.opening_type(op)
                p.setPen(QColor("#5A3A00") if op.get("type") != "window"
                         else QColor("#0B4F75"))
                mid = (a + b) / 2
                p.drawText(mid + QPointF(4, -6), code)
        # Sanitary ware.
        for fx in self.panel.items("fixtures"):
            w, d = fixture_size(fx)
            q = self.to_screen(fx["x"], fx["y"])
            r = QRectF(q.x() - w * self.scale / 2, q.y() - d * self.scale / 2,
                       max(w * self.scale, 4), max(d * self.scale, 4))
            sel = self.is_selected(fx["id"])
            p.setPen(QPen(SEL if sel else QColor("#2F6C8F"), 1.4))
            p.setBrush(QColor(255, 255, 255, 230))
            if fx.get("type", "").startswith(("WC", "LV", "BT", "SK")):
                p.drawRoundedRect(r, 3, 3)
            else:
                p.drawRect(r)
            if self.scale >= 25:
                p.drawText(r.bottomLeft() + QPointF(0, 10), fx.get("type", ""))
        # Columns where the build will put them, sized by their mark.
        p.setPen(Qt.NoPen)
        for x, y in B.nodes(rooms):
            cm = lib[B.node_mark(data, lib, x, y, "C", self.panel.floor)]
            cw = max(4.0, float(cm["b"]) * self.scale)
            ch = max(4.0, float(cm["h"]) * self.scale)
            q = self.to_screen(x, y)
            p.setBrush(SEL if self.selected == B.node_key(x, y) else NAVY)
            p.drawRect(QRectF(q.x() - cw / 2, q.y() - ch / 2, cw, ch))
        self._paint_extras(p)
        if self._band is not None:
            a, b = self._band
            p.setPen(QPen(QColor("#3B6FB6"), 1, Qt.DashLine))
            p.setBrush(QColor(59, 111, 182, 30))
            p.drawRect(QRectF(a, b).normalized())
        if self._hover is not None:
            p.setPen(QColor(85, 101, 122))
            extra = f" · เลือก {len(self.multi)} ห้อง" if self.multi else ""
            p.drawText(QPointF(6, self.height() - 6),
                       f"X {self._hover[0]:.2f} · Y {self._hover[1]:.2f} ม. · "
                       f"ชั้น {self.panel.floor + 1}{extra}")
        p.end()

    def _paint_extras(self, p):
        """The axis being dragged (เลื่อนแนวคาน), the free beams of this floor
        and the one being drawn."""
        if self._drag is not None and self._drag[0] == "axis":
            _k, which, old, new = self._drag
            p.setPen(QPen(QColor("#DC2626"), 2, Qt.DashLine))
            if which == "x":
                sx = self.to_screen(new, 0).x()
                p.drawLine(QPointF(sx, 0), QPointF(sx, self.height()))
            else:
                sy = self.to_screen(0, new).y()
                p.drawLine(QPointF(0, sy), QPointF(self.width(), sy))
            p.setPen(QColor("#DC2626"))
            p.drawText(QPointF(8, self.height() - 8), f"เลื่อนแนว {old:.2f} → {new:.2f} ม. (ปล่อยเมาส์)")
        d = self.panel.data()
        s_ = B.settings_of(d)
        H = float(s_["floor_h"])
        # คานอิสระ / คานยื่นของชั้นนี้ (owner, 2 Dec «ให้มีเส้นคานอิสระแสดงอยู่ ผู้ใช้จะได้ทราบว่าได้สร้างคานแล้ว»)
        lbf = QFont(self.font())
        lbf.setPointSizeF(max(7.0, lbf.pointSizeF() - 1))
        for bm in self.panel.floor_free_beams():
            pts = bm.get("drawn") or bm.get("pts") or []          # line meets line in the plan (owner, 2 Dec)
            cant = bool(bm.get("cant"))
            col = QColor("#7C3AED") if cant else QColor("#2563EB")
            pen = QPen(col, 5)
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            for a, b in zip(pts, pts[1:]):
                p.drawLine(self.to_screen(a[0], a[1]), self.to_screen(b[0], b[1]))
            L_ = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
            st0 = self.to_screen(pts[0][0], pts[0][1])
            vert = abs(pts[-1][0] - pts[0][0]) < abs(pts[-1][1] - pts[0][1])
            p.setFont(lbf)
            p.setPen(col)
            p.drawText(QPointF(st0.x() + (8 if vert else 2), st0.y() + (14 if not vert else -4)),
                       f"{'คานยื่น' if cant else 'คานอิสระ'} {bm.get('mark') or 'B1'} {L_:.2f} ม.")
        st_ = getattr(self, "_fb_start", None)
        if st_ is not None:
            p.setPen(QPen(QColor("#2563EB"), 2, Qt.DashLine))
            q = self.to_screen(*st_)
            p.drawEllipse(q, 4, 4)
            if self._hover and isinstance(self._hover, tuple):
                p.drawLine(q, self.to_screen(*self._hover))

    def _paint_axes(self, p, rooms):
        """Grid lines 1, 2, 3 … / A, B, C … through the column lines, with
        the spacing between them written along the top and the left."""
        pts = B.nodes(rooms)
        if not pts:
            return
        xs = sorted({x for x, _y in pts})
        ys = sorted({y for _x, y in pts}, reverse=True)
        f = QFont(self.font())
        f.setPointSizeF(8.0)
        p.setFont(f)
        top, left = 18.0, 24.0
        p.setPen(QPen(AXIS, 1, Qt.DashDotLine))
        for i, x in enumerate(xs):
            sx = self.to_screen(x, 0).x()
            p.drawLine(QPointF(sx, top + 14), QPointF(sx, self.height()))
        for j, y in enumerate(ys):
            sy = self.to_screen(0, y).y()
            p.drawLine(QPointF(left + 14, sy), QPointF(self.width(), sy))
        p.setPen(QPen(AXIS, 1))
        p.setBrush(QColor("#FFFFFF"))
        for i, x in enumerate(xs):
            sx = self.to_screen(x, 0).x()
            p.drawEllipse(QPointF(sx, top), 8, 8)
            p.drawText(QRectF(sx - 8, top - 8, 16, 16), Qt.AlignCenter,
                       str(i + 1))
            if i:
                px = self.to_screen(xs[i - 1], 0).x()
                p.drawText(QRectF(px, top + 10, sx - px, 14), Qt.AlignCenter,
                           f"{x - xs[i - 1]:.2f} m")
        for j, y in enumerate(ys):
            sy = self.to_screen(0, y).y()
            p.drawEllipse(QPointF(left, sy), 8, 8)
            p.drawText(QRectF(left - 8, sy - 8, 16, 16), Qt.AlignCenter,
                       axis_name(j))
            if j:
                py = self.to_screen(0, ys[j - 1]).y()
                p.save()
                p.translate(left + 18, (py + sy) / 2)
                p.rotate(-90)
                p.drawText(QRectF(-30, -7, 60, 14), Qt.AlignCenter,
                           f"{ys[j - 1] - y:.2f} m")
                p.restore()

    # ---- mouse ----------------------------------------------------------------
    def mousePressEvent(self, ev):
        x, y = self.to_world(ev.position())
        if ev.button() == Qt.MiddleButton:
            self._pan = (ev.position(), QPointF(self.origin))
            return
        rm = self.room_at(x, y)
        item = self.panel.item_at(x, y)
        node = self.panel.node_at(x, y)
        tool = self.panel.tool()
        ctrl = bool(ev.modifiers() & Qt.ControlModifier)
        if ev.button() == Qt.RightButton:
            fb = self.panel.free_beam_at(x, y, 6.0 / max(self.scale, 1e-6))
            if fb is not None:                       # owner, 2 Dec: «คานให้สามารถคลิกขวาลบได้ เหมือนประตู»
                m = QMenu(self)
                m.addAction("ลบคานนี้ (Delete)", lambda i=fb: (self.panel.delete_free_beam(i), self.update()))
                m.addAction("แก้เบอร์ / น้ำหนักเพิ่ม… (ชิ้นส่วนเขียนอิสระ)", self.panel.open_free_view)
                m.exec(ev.globalPosition().toPoint())
                return
        if ev.button() == Qt.RightButton and item is None and node is None and rm is None:
            self._empty_menu((x, y), ev.globalPosition().toPoint())
            return
        if ev.button() == Qt.LeftButton:
            ax_ = self._axis_hit(ev.position())
            if ax_ is not None:                      # เลื่อนแนวคาน: drag the grid bubble
                self._drag = ("axis", ax_[0], ax_[1], ax_[1])
                self.setCursor(Qt.SizeHorCursor if ax_[0] == "x" else Qt.SizeVerCursor)
                return
        if ev.button() == Qt.LeftButton and tool == "freebeam":
            # เส้นคานอิสระ (owner, 1 Dec): snapped (grid ½, nodes, room edges), straight along x or y
            g_ = float(B.settings_of(self.panel.data())["grid"]) or 0.5
            q = (round(x / (g_ / 4)) * (g_ / 4), round(y / (g_ / 4)) * (g_ / 4))
            if node is not None:
                q = (float(node[0]), float(node[1]))
            else:
                q = self.panel.snap_to_room_edges(q, tol=g_ / 4)
            st0 = getattr(self, "_fb_start", None)
            if st0 is None:
                self._fb_start = q
                self.panel.status.setText("เส้นคานอิสระ: คลิกจุดปลาย — ในห้อง: วางริมถึงริมห้อง · ออกนอกห้อง: "
                                          "คานยื่น (ระบุความยาวและคานที่ยื่นออกไป) · Esc ยกเลิก")
            else:
                if abs(q[0] - st0[0]) >= abs(q[1] - st0[1]):
                    q = (q[0], st0[1])
                else:
                    q = (st0[0], q[1])
                self.panel.place_free_beam(st0, q)
                self._fb_start = None
            self.update()
            return
        if ev.button() == Qt.RightButton:
            if item is not None:
                self.selected = item["id"]
                self.update()
                self._item_menu(item, ev.globalPosition().toPoint())
            elif node is not None and (tool == "node" or rm is None):
                self.selected = B.node_key(*node)
                self.update()
                self._node_menu(node, ev.globalPosition().toPoint())
            elif rm is not None:
                if not self.is_selected(rm["id"]):
                    self.multi = set()
                self.selected = rm["id"]
                self.update()
                self._menu(rm, ev.globalPosition().toPoint())
            return
        if ev.button() != Qt.LeftButton:
            return
        if tool == "node":
            if node is not None:
                self.selected = B.node_key(*node)
                self.update()
                self.panel.edit_node(node)
            return
        if tool == "fixture" and item is None:
            self.selected = self.panel.place_fixture(x, y)
            self.update()
            return
        if item is not None and item["id"].startswith(("s", "x")):
            self.selected = item["id"]
            self._drag = ("stair", item["id"], x - item["x"], y - item["y"])
            self.update()
            return
        if tool in ("door", "window"):
            got = self.panel.place_opening(x, y, tool)
            if got:
                self.selected = got
            self.update()
            return
        if tool == "stair":
            self.selected = self.panel.place_stair(x, y)
            self.update()
            return
        if item is not None:
            self.selected = item["id"]
        elif rm is not None:
            if ctrl:                                # toggle in the selection
                ids = self.multi | ({self.selected} if self.selected and
                                    self.selected.startswith("r") else set())
                ids ^= {rm["id"]}
                self.multi = ids
                self.selected = rm["id"] if rm["id"] in ids else None
                self.update()
                return
            if rm["id"] not in self.multi:
                self.multi = set()
            self.selected = rm["id"]
            ids = self.multi | {rm["id"]}
            self._drag = ("rooms", rm["id"], ids, (x, y),
                          copy.deepcopy(self.rooms()))
            self._moved = None
        elif tool == "select" or ctrl:
            self.selected = None
            self.multi = set()
            self._band = (ev.position(), ev.position())
        else:
            self.multi = set()
            self.selected = self.panel.place_room(x, y)
        self.update()

    def mouseMoveEvent(self, ev):
        x, y = self.to_world(ev.position())
        self._hover = (x, y)
        if self._pan is not None:
            start, org = self._pan
            self.origin = org + (ev.position() - start)
        elif self._band is not None:
            self._band = (self._band[0], ev.position())
        elif self._drag is not None and self._drag[0] == "axis":
            g_ = float(B.settings_of(self.panel.data())["grid"]) or 0.5
            v_ = x if self._drag[1] == "x" else y
            self._drag = (self._drag[0], self._drag[1], self._drag[2], round(v_ / (g_ / 2)) * (g_ / 2))
        elif self._drag is not None and self._drag[0] == "stair":
            _k, sid, dx, dy = self._drag
            g = float(B.settings_of(self.panel.data())["grid"]) or 0.5
            step = 0.05 if sid.startswith("x") else g / 2
            nx = round((x - dx) / step) * step
            ny = round((y - dy) / step) * step
            self.panel.preview_stair(sid, nx, ny)
        elif self._drag is not None:
            _k, anchor, ids, (sx, sy), rooms = self._drag
            orig = {r["id"]: (r["x"], r["y"]) for r in rooms}
            a = next(r for r in rooms if r["id"] == anchor)
            ax, ay = orig[anchor]
            others = [r for r in self.panel.rooms() if r["id"] not in ids]
            grid = B.settings_of(self.panel.data())["grid"]
            moved = dict(a, x=ax + x - sx, y=ay + y - sy)
            snapped = B.snap_room(moved, others, grid)
            dx, dy = snapped["x"] - ax, snapped["y"] - ay
            out = []
            for r in rooms:
                if r["id"] in ids:
                    ox, oy = orig[r["id"]]
                    r = dict(r, x=B._r(ox + dx), y=B._r(oy + dy))
                out.append(r)
            self._drag = ("rooms", anchor, ids, (sx, sy), rooms)
            self._moved = out
            self.panel.preview_rooms(out)
        self.update()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            self._pan = None
            return
        if self._band is not None:
            a, b = self._band
            self._band = None
            ax, ay = self.to_world(a)
            bx, by = self.to_world(b)
            lo_x, hi_x = sorted((ax, bx))
            lo_y, hi_y = sorted((ay, by))
            self.multi = {rm["id"] for rm in self.rooms()
                          if rm["x"] < hi_x and rm["x"] + rm["w"] > lo_x
                          and rm["y"] < hi_y and rm["y"] + rm["d"] > lo_y}
            # and every door, window, fixture, furniture and stair whose centre is in the box
            for kind in ("openings", "fixtures", "stairs"):
                for it in self.panel.items(kind):
                    if lo_x <= float(it["x"]) <= hi_x and lo_y <= float(it["y"]) <= hi_y:
                        self.multi.add(it["id"])
            self.selected = next((i for i in self.multi if str(i).startswith("r")), next(iter(self.multi), None))
            n_r = sum(1 for i in self.multi if str(i).startswith("r"))
            if self.multi:
                self.panel.status.setText(f"เลือก {n_r} ห้อง + {len(self.multi) - n_r} ชิ้น — กด Delete เพื่อลบ")
            self.update()
            return
        if self._drag is not None and self._drag[0] == "axis":
            _k, which, old, new = self._drag
            self._drag = None
            self.unsetCursor()
            if abs(new - old) > 1e-6:
                self.panel.move_axis(which, old, new)
            self.update()
            return
        if self._drag is not None and self._drag[0] == "stair":
            self._drag = None
            self.panel.commit_stair()
        elif self._drag is not None:
            moved = getattr(self, "_moved", None)
            self._drag = None
            self._moved = None
            if moved is not None:
                self.panel.set_rooms(moved)
            else:
                self.panel.preview_rooms(None)

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.RightButton:          # cancel: back to select
            self.panel.set_tool("select")
            self.selected = None
            self.multi = set()
            self.update()
            return
        x, y = self.to_world(ev.position())
        item = self.panel.item_at(x, y)
        if item is not None:
            self.panel.edit_item(item["id"])
            return
        rm = self.room_at(x, y)
        if rm is not None:
            self.panel.edit_room(rm["id"])

    def wheelEvent(self, ev):
        k = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        pos = ev.position()
        wx, wy = self.to_world(pos)
        self.scale = max(4.0, min(400.0, self.scale * k))
        self.origin = QPointF(pos.x() - wx * self.scale,
                              pos.y() + wy * self.scale)
        self.update()

    def selected_rooms(self) -> set:
        ids = {i for i in self.multi if str(i).startswith("r")}
        if self.selected and self.selected.startswith("r"):
            ids.add(self.selected)
        return ids

    def keyPressEvent(self, ev):
        sel = self.selected or ""
        ctrl = bool(ev.modifiers() & Qt.ControlModifier)
        key = ev.key()
        if ctrl and key == Qt.Key_Z:
            self.panel.undo()
        elif ctrl and key == Qt.Key_Y:
            self.panel.redo()
        elif ctrl and key == Qt.Key_C:
            self.panel.copy_rooms(self.selected_rooms())
        elif ctrl and key == Qt.Key_V:
            got = self.panel.paste_rooms(self._hover)
            if got:
                self.multi, self.selected = set(got), got[0]
        elif ctrl and key == Qt.Key_A:
            self.multi = {rm["id"] for rm in self.rooms()}
        elif key == Qt.Key_Escape:
            self._fb_start = None
            self.selected, self.multi = None, set()
            self.panel.set_tool("select")
        elif key in (Qt.Key_Delete, Qt.Key_Backspace) and (sel or self.multi):
            rooms = self.selected_rooms()
            items = {i for i in self.multi | ({sel} if sel else set())
                     if i and not str(i).startswith(("r", "N:"))}
            if rooms or len(items) > 1:
                self.panel.delete_rooms(rooms, items)
            elif sel and not sel.startswith("N:"):
                self.panel.delete_item(sel)
            self.selected, self.multi = None, set()
        elif key == Qt.Key_R and sel:
            if sel.startswith("r"):
                self.panel.rotate_room(sel)
            elif sel.startswith(("s", "x")):
                self.panel.rotate_stair(sel)
        else:
            super().keyPressEvent(ev)
            return
        self.update()

    def _axis_hit(self, pos):
        """("x" | "y", value) of the grid bubble under ``pos`` (เลื่อนแนวคาน)."""
        pts = B.nodes(self.rooms())
        if not pts:
            return None
        top, left = 18.0, 24.0
        for x in sorted({q[0] for q in pts}):
            if math.hypot(pos.x() - self.to_screen(x, 0).x(), pos.y() - top) <= 10:
                return ("x", x)
        for y in sorted({q[1] for q in pts}):
            if math.hypot(pos.x() - left, pos.y() - self.to_screen(0, y).y()) <= 10:
                return ("y", y)
        return None

    def _empty_menu(self, at_world, at):
        m = QMenu(self)
        n = len(getattr(self.panel, "_clip", None) or [])
        a1 = m.addAction(f"วาง {n} ห้องที่ตำแหน่งนี้ (Ctrl+V)", lambda: self._paste(at_world))
        a2 = m.addAction(f"วาง {n} ห้องที่ตำแหน่งเดิม (เช่น คัดลอกไปอีกชั้น)", lambda: self._paste("same"))
        for a in (a1, a2):
            a.setEnabled(n > 0)
        m.exec(at)

    def _paste(self, where):
        got = self.panel.paste_rooms(where)
        if got:
            self.multi, self.selected = set(got), got[0]
        self.update()

    def _menu(self, rm, at):
        m = QMenu(self)
        ids = self.selected_rooms() or {rm["id"]}
        m.addAction("แก้ไขชื่อ/ขนาด/เบอร์พื้น…",
                    lambda: self.panel.edit_room(rm["id"]))
        m.addAction("หมุน 90° (R)", lambda: self.panel.rotate_room(rm["id"]))
        m.addAction("ทำสำเนา", lambda: self.panel.duplicate_room(rm["id"]))
        m.addAction(f"คัดลอก {len(ids)} ห้อง (Ctrl+C)",
                    lambda: self.panel.copy_rooms(ids))
        n_ = len(getattr(self.panel, "_clip", None) or [])
        if n_:
            m.addAction(f"วาง {n_} ห้องที่ตำแหน่งเดิม (Ctrl+V)", lambda: self._paste("same"))
        m.addSeparator()
        m.addAction(f"ลบ {len(ids)} ห้อง (Delete)",
                    lambda: self.panel.delete_rooms(ids))
        m.exec(at)

    def _node_menu(self, node, at):
        m = QMenu(self)
        m.addAction("กำหนดเบอร์ฐานราก / ตอม่อ / เสา…",
                    lambda: self.panel.edit_node(node))
        m.addAction("กลับเป็นค่าเริ่มต้น (F1 / PC1 / C1)",
                    lambda: self.panel.reset_node(node))
        m.exec(at)

    def _item_menu(self, item, at):
        m = QMenu(self)
        m.addAction("แก้ไขขนาด…", lambda: self.panel.edit_item(item["id"]))
        if item["id"].startswith(("s", "x")):
            m.addAction("หมุน 90° (R)", lambda: self.panel.rotate_stair(item["id"]))
        m.addSeparator()
        m.addAction("ลบ (Delete)", lambda: self.panel.delete_item(item["id"]))
        m.exec(at)


class ItemDialog(QDialog):
    """Size of a door, window or stair (blank = the panel's default)."""

    def __init__(self, item, s, parent=None):
        super().__init__(parent)
        f = QFormLayout(self)
        self.fields = {}
        self.choice = None
        if item["id"].startswith("x"):
            self.setWindowTitle("แก้ไขสุขภัณฑ์")
            self.choice = ("type", QComboBox())
            for code, spec in CAT.SANITARY.items():
                self.choice[1].addItem(f"{code} — {spec[0]}", code)
            self.choice[1].setCurrentIndex(max(
                self.choice[1].findData(item.get("type")), 0))
            f.addRow("ชนิด", self.choice[1])
            rows = []
        elif item["id"].startswith("s"):
            self.setWindowTitle("แก้ไขบันได")
            rows = [("w", "ความกว้างบันได", B.stair_width({}, s))]
        else:
            win = item.get("type") == "window"
            self.setWindowTitle("แก้ไขหน้าต่าง" if win else "แก้ไขประตู")
            code, _spec = CAT.opening_type(item)
            self.choice = ("style", QComboBox())
            for c, spec in CAT.types_of("window" if win else "door"):
                self.choice[1].addItem(opening_icon(spec, 40), f"{c} — {spec['name']}", c)
            self.choice[1].setCurrentIndex(max(self.choice[1].findData(code),
                                               0))
            f.addRow("แบบ", self.choice[1])
            w, h, sill = B.opening_size(item, s)
            rows = [("w", "กว้าง", w), ("h", "สูง", h)]
            if win:
                rows.append(("sill", "ความสูงขอบล่าง", sill))
        for k, label, v in rows:
            sp = _spin(0.0 if k == "sill" else 0.3, 10.0,
                       float(item.get(k) if item.get(k) is not None else v))
            self.fields[k] = sp
            f.addRow(label, sp)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


def opening_icon(spec, size=96):
    """A small elevation of a door / window type (frame, leaves, fixed
    glass, slide arrows, swing marks) as an icon."""
    from PySide6.QtGui import QIcon, QPixmap
    pm = QPixmap(size, size)
    pm.fill(QColor(255, 255, 255, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    w, h = float(spec.get("w", 1)), float(spec.get("h", 2))
    k = (size - 10) / max(w, h)
    bw, bh = w * k, h * k
    ox, oy = (size - bw) / 2, (size - bh) / 2

    def R(x0, y0, x1, y1):
        return QRectF(ox + x0 * bw, oy + (1 - y1) * bh, (x1 - x0) * bw, (y1 - y0) * bh)
    alu = spec.get("frame") == "alu"
    frame = QColor("#9AA4AE") if alu else QColor("#7A4E2D")
    if spec.get("colour") in CAT.COLORS:
        frame = QColor.fromRgbF(*CAT.COLORS[spec["colour"]])
        if spec["colour"] == "white":
            frame = QColor("#D9DCDF")          # a white frame on a white icon
    leaf_c = QColor("#C08A5A")
    if spec.get("leaf") == "prefab":
        leaf_c = QColor("#ECEAE4")
    if spec.get("colour") in CAT.COLORS:
        leaf_c = QColor.fromRgbF(*CAT.COLORS[spec["colour"]])
        if spec["colour"] == "white":
            leaf_c = QColor("#F1F1EE")
        elif spec["colour"] in ("wood", "teak"):
            leaf_c = leaf_c.lighter(120)
    for x0, y0, x1, y1, what in CAT.opening_sketch(spec):
        r = R(x0, y0, x1, y1)
        if what in ("arch", "round"):
            from PySide6.QtGui import QPainterPath
            path = QPainterPath()
            if what == "round":
                path.addEllipse(r)
            else:
                rad = r.width() / 2
                path.moveTo(r.left(), r.bottom())
                path.lineTo(r.left(), r.top() + rad)
                path.arcTo(QRectF(r.left(), r.top(), r.width(), 2 * rad), 180, -180)
                path.lineTo(r.right(), r.bottom())
                path.closeSubpath()
            p.fillPath(path, frame)
            inner = r.adjusted(5, 5, -5, -5)
            ip = QPainterPath()
            if what == "round":
                ip.addEllipse(inner)
            else:
                rad = inner.width() / 2
                ip.moveTo(inner.left(), inner.bottom())
                ip.lineTo(inner.left(), inner.top() + rad)
                ip.arcTo(QRectF(inner.left(), inner.top(), inner.width(), 2 * rad), 180, -180)
                ip.lineTo(inner.right(), inner.bottom())
                ip.closeSubpath()
            p.fillPath(ip, QColor("#BFE3F2"))
            p.setPen(QPen(frame, 2))
            c = inner.center()
            p.drawLine(QPointF(c.x(), inner.top()), QPointF(c.x(), inner.bottom()))
            if what == "round":
                p.drawLine(QPointF(inner.left(), c.y()), QPointF(inner.right(), c.y()))
            else:
                yy = inner.top() + inner.width() / 2
                p.drawLine(QPointF(inner.left(), yy), QPointF(inner.right(), yy))
            continue
        if what == "bar":
            p.fillRect(r, QColor("#8E969E") if spec.get("colour") == "white" else frame)
            continue
        if what == "frame":
            p.fillRect(r, frame)
        elif what == "glass" and float(spec.get("glass") or 0) < 0.5:
            # a solid leaf with a glass strip (the minimal / service doors): the leaf, the strip up its middle
            p.fillRect(r, leaf_c)
            gs = r.adjusted(r.width() * 0.38, r.height() * 0.12, -r.width() * 0.38, -r.height() * 0.12)
            p.fillRect(gs, QColor("#E4EEF2") if spec.get("frost") else QColor("#BFE3F2"))
            p.setPen(QPen(QColor("#5B3A1E"), 1))
            p.drawRect(r)
        elif what in ("glass", "fixed"):
            p.fillRect(r, (QColor("#E4EEF2") if spec.get("frost") else QColor("#BFE3F2")) if what == "glass"
                       else QColor("#D8EEF6"))
            p.setPen(QPen(QColor("#5B6B78"), 1))
            p.drawRect(r)
        elif what == "leaf":
            p.fillRect(r, leaf_c)
            p.setPen(QPen(QColor("#5B3A1E"), 1))
            p.drawRect(r)
            if spec.get("panels"):
                # raised panels (ลูกฟัก): two columns of three
                pen_ = QPen(leaf_c.darker(150), 1)
                p.setPen(pen_)
                cw_, chh = r.width() * 0.34, r.height() * 0.27
                for ci in (0, 1):
                    for ri in range(3):
                        p.drawRect(QRectF(r.left() + r.width() * (0.11 + 0.44 * ci), r.top() + r.height() *
                                          (0.05 + 0.32 * ri), cw_, chh))
        elif what == "arrow":
            p.setPen(QPen(QColor("#1F4E79"), 1.6))
            cy = r.center().y()
            p.drawLine(QPointF(r.left() + 4, cy), QPointF(r.right() - 4, cy))
            p.drawLine(QPointF(r.right() - 4, cy), QPointF(r.right() - 9, cy - 4))
            p.drawLine(QPointF(r.right() - 4, cy), QPointF(r.right() - 9, cy + 4))
        elif what in ("swing_r", "swing_l"):
            p.setPen(QPen(QColor("#1F4E79"), 1, Qt.DashLine))
            hx = r.right() if what == "swing_r" else r.left()
            fx = r.left() if what == "swing_r" else r.right()
            p.drawLine(QPointF(fx, r.top()), QPointF(hx, r.center().y()))
            p.drawLine(QPointF(fx, r.bottom()), QPointF(hx, r.center().y()))
    p.end()
    return QIcon(pm)


class OpeningPicker(QDialog):
    """Pick a door or window type from thumbnails — the catalog's
    elevation of each set with its standard size."""

    def __init__(self, parent, kind, current=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QScrollArea
        self.setWindowTitle({"window": "เลือกแบบหน้าต่าง", "door": "เลือกแบบประตู"}
                            .get(kind, "เลือกแบบประตู-หน้าต่าง"))
        self.code = current
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>คลิกเลือกแบบ</b> — ขนาดมาตรฐานตามแคตตาล็อก "
                             "(แก้ขนาดได้ภายหลัง) · ลูกศร = บานเลื่อน · เส้นประ = "
                             "บานเปิด (ด้านบานพับ)"))
        types = CAT.types_of(kind) if kind else \
            CAT.types_of("door") + CAT.types_of("window")
        # grouped as the catalogue chart: the standard sets first, then each family (มินิมอล นอร์ดิก สเปน …);
        # about two hundred of each (owner, 10 Dec) — a style box shows one family at a time
        self._groups: dict = {}
        for code, spec in types:
            self._groups.setdefault(spec.get("family") or "มาตรฐาน", []).append((code, spec))
        top = QHBoxLayout()
        top.addWidget(QLabel("ทรง/สไตล์"))
        self.fam = QComboBox()
        self.fam.addItem(f"ทั้งหมด ({len(types)} แบบ)", "")
        for fam, items in self._groups.items():
            self.fam.addItem(f"{fam} ({len(items)} แบบ)", fam)
        cur_fam = (CAT.OPENING_TYPES.get(current or "", {}) or {}).get("family") or "มาตรฐาน"
        self.fam.setCurrentIndex(max(0, self.fam.findData(cur_fam)))
        top.addWidget(self.fam, 1)
        lay.addLayout(top)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        lay.addWidget(self.area, 1)
        self._current = current
        self.fam.currentIndexChanged.connect(lambda _i: self._fill())
        self._fill()
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        scr = self.screen().availableGeometry() if self.screen() else None
        self.resize(780, min(600, int(scr.height() * 0.85)) if scr is not None else 560)

    def _fill(self):
        inner = QWidget()
        g = QGridLayout(inner)
        want = self.fam.currentData()
        row = 0
        for fam, items in self._groups.items():
            if want and fam != want:
                continue
            hd = QLabel(f"<b>{fam}</b> · {len(items)} แบบ")
            g.addWidget(hd, row, 0, 1, 4)
            row += 1
            for i, (code, spec) in enumerate(items):
                b = self._button(code, spec, self._current)
                g.addWidget(b, row + i // 4, i % 4)
            row += (len(items) + 3) // 4
        self.area.setWidget(inner)

    def _button(self, code, spec, current):
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QToolButton
        b = QToolButton()
        b.setIcon(opening_icon(spec, 110))
        b.setIconSize(QSize(110, 110))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        # the family is the heading above; the button shows the set's own name
        name = spec["name"].split(": ", 1)[-1] if spec.get("family") else spec["name"]
        b.setText(f"{code} {name}\n{spec['w']:.2f}×{spec['h']:.2f} ม.")
        b.setToolTip(f"{code} {spec['name']}")
        b.setMinimumSize(170, 170)
        b.setCheckable(True)
        b.setChecked(code == current)
        b.clicked.connect(lambda _=False, c=code: self._pick(c))
        return b

    def _pick(self, code):
        self.code = code
        self.accept()


class _RenderJobs:
    """The 3-D pictures of the sample houses, made one after another off the screen's thread (a house takes a
    few seconds): ``ask(key, fn)`` runs ``fn`` and ``done`` gives (key, result) back on the screen's thread.
    WANIC_RENDER_SYNC makes them at once (the tests)."""
    _one = None

    @classmethod
    def get(cls):
        if cls._one is None:
            cls._one = cls()
        return cls._one

    def __init__(self):
        from PySide6.QtCore import QObject, Signal

        class _Sig(QObject):
            done = Signal(str, object)
        self.sig = _Sig()
        self.done = self.sig.done
        self.jobs = []
        self.thread = None

    def ask(self, key, fn, first=False):
        if os.environ.get("WANIC_RENDER_SYNC"):
            try:
                res = fn()
            except Exception:                            # noqa: BLE001 - no picture, the card keeps its sketch
                res = None
            self.done.emit(key, res)
            return
        self.jobs = [j for j in self.jobs if j[0] != key]
        if first:
            self.jobs.insert(0, (key, fn))
        else:
            self.jobs.append((key, fn))
        if self.thread is None or not self.thread.is_alive():
            import threading
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def drop(self, prefix):
        self.jobs = [j for j in self.jobs if not j[0].startswith(prefix)]

    def _run(self):
        while self.jobs:
            key, fn = self.jobs.pop(0)
            try:
                res = fn()
            except Exception:                            # noqa: BLE001
                res = None
            self.done.emit(key, res)


def _house_card(plan, shot, h=270):
    """The furnished plans (every floor) and the 3-D picture of a house side by side on one card, both
    ``h`` pixels high."""
    from PySide6.QtCore import QPointF
    wp = max(1, round(plan.width() * h / max(1, plan.height())))
    ws = max(1, round(shot.width() * h / max(1, shot.height())))
    img = QImage(wp + 3 + ws, h, QImage.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    p.drawImage(QPointF(0, 0), plan.scaled(wp, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    p.drawImage(QPointF(wp + 3, 0), shot.scaled(ws, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    p.end()
    return img


class HousePicker(QDialog):
    """แบบบ้าน 1,600 หลัง (owner, 15 Dec «ทุกทรงอย่างละ 100 หลัง ทั้ง 1 ชั้นและ 2 ชั้น … รูปภาพที่ให้ผู้ใช้เลือกให้เป็นรูป
    ลักษณะนี้ จะได้ดึงดูดผู้ใช้»): the roof family and the storeys filter the catalogue, 12 houses a page, each
    card the site plan beside the 3-D picture of the house (rendered in the background, kept on disk)."""
    PAGE = 12

    def __init__(self, parent, style, roof, current=None):
        super().__init__(parent)
        from core import wanic_house_catalog as HC
        self.setWindowTitle("เลือกแบบบ้าน — 8 ทรงหลังคา × (ชั้นเดียว 100 + 2 ชั้น 100) หลัง · บ้านแถว 2 / 3 / 4 คูหา "
                            "อย่างละ 100 แบบ · พูลวิลล่า 2–6 ห้องนอน อย่างละ 100 หลัง")
        self.code, self.style0, self.roof0 = current, style, roof
        self.page = 0
        self.buttons = {}
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.fam = QComboBox()
        for k_, (tn, _r, _s) in HC.FAMILIES.items():
            self.fam.addItem(f"ทรง{tn}", k_)
        for k_, (tn, _u) in HC.ROW_FAMILIES.items():
            self.fam.addItem(f"{tn} (หลายทรงหลังคา)", k_)
        for k_, (tn, _u) in HC.POOL_FAMILIES.items():
            self.fam.addItem(f"{tn} มีสระว่ายน้ำ (หลายทรงหลังคา)", k_)
        for k_, (tn, _u) in HC.WOOD_FAMILIES.items():
            self.fam.addItem(f"{tn} (ขาว-ไม้ สีโดดเด่น)", k_)
        for k_, (tn, _u) in HC.UPOOL_FAMILIES.items():
            self.fam.addItem(f"{tn} ({len(HC.UPOOL_BEDS)} แบบ)", k_)
        for k_, v_ in HC.SET_FAMILIES.items():
            self.fam.addItem(f"{v_[0]} ({v_[2]} แบบ)", k_)
        self.fam.addItem("แบบเริ่มต้น H1–H4", "")
        self.storeys = QComboBox()
        for t_, v_ in (("ชั้นเดียว", 1), ("2 ชั้น", 2), ("ทั้ง 1 และ 2 ชั้น", 0)):
            self.storeys.addItem(t_, v_)
        fam0 = HC.family_of(current, roof)
        self.fam.setCurrentIndex(max(0, self.fam.findData(fam0)))
        e0 = HC.catalog().get(current or "")
        self.storeys.setCurrentIndex(max(0, self.storeys.findData(e0["storeys"] if e0 else 1)))
        self.prev_b, self.next_b = QPushButton("◀ ก่อนหน้า"), QPushButton("ถัดไป ▶")
        self.page_l = QLabel()
        top.addWidget(QLabel("ทรงหลังคา / บ้านแถว / พูลวิลล่า"))
        top.addWidget(self.fam)
        top.addWidget(QLabel("จำนวนชั้น"))
        top.addWidget(self.storeys)
        top.addStretch(1)
        top.addWidget(self.prev_b)
        top.addWidget(self.page_l)
        top.addWidget(self.next_b)
        lay.addLayout(top)
        lay.addWidget(QLabel("คลิกเลือกแบบบ้าน — ซ้าย: ผังบริเวณ (ด้านหน้าอยู่ล่าง) · ขวา: ภาพ 3 มิติของบ้าน (กำลังเรนเดอร์ "
                             "จะแสดงภาพร่างไว้ก่อน) · ทุกหลังไม่เกิน 2 ชั้น ช่วงคานไม่ถึง 5 ม. ไม่เป็นงานวิศวกรรมควบคุม"))
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        area.setWidget(self.inner)
        lay.addWidget(area, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.jobs = _RenderJobs.get()
        self.jobs.done.connect(self._rendered)
        self.fam.currentIndexChanged.connect(lambda _i: self._filter())
        self.storeys.currentIndexChanged.connect(lambda _i: self._filter())
        self.prev_b.clicked.connect(lambda _=False: self._go(-1))
        self.next_b.clicked.connect(lambda _=False: self._go(1))
        scr = self.screen().availableGeometry() if self.screen() else None
        self.resize(min(1500, int(scr.width() * 0.92)) if scr is not None else 1400,
                    min(860, int(scr.height() * 0.88)) if scr is not None else 800)
        self.cols = max(1, min(3, (self.width() - 40) // 590))
        codes = self.codes()
        if current in codes:
            self.page = codes.index(current) // self.PAGE
        self._show()

    def codes(self):
        from core import wanic_house_catalog as HC
        from core import wanic_house_gallery as G
        fam, n = self.fam.currentData(), self.storeys.currentData() or None
        if not fam:
            return [c for c in G.SAMPLES if n is None or len(G.SAMPLES[c]["floors"]) == n]
        return HC.codes(fam, n)

    def _filter(self):
        self.page = 0
        self._show()

    def _go(self, step):
        n = max(1, -(-len(self.codes()) // self.PAGE))
        self.page = (self.page + step) % n
        self._show()

    def _show(self):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon, QPixmap
        from PySide6.QtWidgets import QToolButton
        from core import wanic_house_gallery as G
        from core import wanic_house_render as R
        self.jobs.drop("pick|")
        while self.grid.count():
            w_ = self.grid.takeAt(0).widget()
            if w_ is not None:
                w_.deleteLater()
        self.buttons = {}
        codes = self.codes()
        pages = max(1, -(-len(codes) // self.PAGE))
        self.page_l.setText(f"หน้า {self.page + 1}/{pages} · {len(codes)} แบบ")
        page = codes[self.page * self.PAGE:(self.page + 1) * self.PAGE]
        two = any(len(G.house_data(c)["floors"]) > 1 for c in page)
        self.cols = max(1, min(3, (self.width() - 40) // (830 if two else 590)))
        for i, code in enumerate(page):
            sm = G.sample_of(code)
            style = self.style0 if code in G.SAMPLES else sm["style"]
            roof = self.roof0 if code in G.SAMPLES else sm["roof"]
            plan = G.plans_image(code, style, (240 * len(G.house_data(code)["floors"]), 280))
            sketch = G.view_image(code, style, roof, (300, 240))
            b = QToolButton()
            card = _house_card(plan, sketch)
            b.setIcon(QIcon(QPixmap.fromImage(card)))
            b.setIconSize(card.size())
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            # the design's name first (owner 20 Dec), its code short under it
            b.setText(f"{sm['name']}\n{G.STYLES[style]['name']} · {G.ROOFS.get(roof, roof)} · "
                      f"แบบ {code.replace('WANICNSURVEY-', '')}")
            b.setToolTip(f"{code} · {sm['name']}")
            b.setCheckable(True)
            b.setChecked(code == self.code)
            b.clicked.connect(lambda _=False, c=code: self._pick(c))
            self.grid.addWidget(b, i // self.cols, i % self.cols)
            self.buttons[code] = (b, plan)
            d = G.house_data(code, style, roof)
            self.jobs.ask(f"pick|{code}", lambda c=code, d_=d: R.cached(c, d_, (300, 240)))

    def _rendered(self, key, img):
        from PySide6.QtGui import QIcon, QPixmap
        if not key.startswith("pick|") or img is None:
            return
        got = self.buttons.get(key[5:])
        if got:
            try:
                got[0].setIcon(QIcon(QPixmap.fromImage(_house_card(got[1], img))))
            except RuntimeError:                         # the card went with its page
                pass

    def done(self, r):
        try:
            self.jobs.drop("pick|")
            self.jobs.done.disconnect(self._rendered)
        except (RuntimeError, TypeError):
            pass
        super().done(r)

    def _pick(self, code):
        self.code = code
        self.accept()


class RoomDialog(QDialog):
    def __init__(self, room, parent=None, slabs=()):
        super().__init__(parent)
        self.setWindowTitle("แก้ไขห้อง")
        f = QFormLayout(self)
        self.name = QComboBox()
        self.name.setEditable(True)
        self.name.addItems(B.ROOM_TYPES)
        self.name.setCurrentText(room.get("name", ""))
        self.w = QDoubleSpinBox()
        self.d = QDoubleSpinBox()
        for sp, v in ((self.w, room["w"]), (self.d, room["d"])):
            sp.setRange(0.5, 100.0)
            sp.setDecimals(2)
            sp.setSingleStep(0.5)
            sp.setSuffix(" ม.")
            sp.setValue(float(v))
        self.slab = QComboBox()
        self.slab.addItem("ตามชั้น (S1 ชั้นล่าง / S2 ชั้นบน)", "")
        for m in slabs:
            self.slab.addItem(m, m)
        self.slab.setCurrentIndex(max(self.slab.findData(room.get("slab", "")),
                                      0))
        f.addRow("ชื่อ/ประเภทห้อง", self.name)
        f.addRow("กว้าง X", self.w)
        f.addRow("ลึก Y", self.d)
        f.addRow("เบอร์พื้น", self.slab)
        # Finishes (default: by room type — ห้องน้ำ gets tiles to 2.00 m).
        from core import wanic_recipes2569 as RC
        own = room.get("finish") or {}
        fin = CAT.finish_of(room)
        self.floor_fin = QComboBox()
        self.floor_fin.addItem("ตามประเภทห้อง", None)
        self.tile = QComboBox()
        self.tile.addItem("ตามประเภทห้อง", None)
        self.tile.addItem("ไม่บุกระเบื้อง", "")
        for rc in RC.RECIPES:
            if rc["code"].startswith("9.") and rc["items"]:
                self.floor_fin.addItem(f"{rc['code']} {rc['name'][:60]}",
                                       rc["code"])
            if rc["code"].startswith("7.") and "บุ" in rc["name"] and \
                    rc["items"]:
                self.tile.addItem(f"{rc['code']} {rc['name'][:60]}",
                                  rc["code"])
        self.floor_fin.setCurrentIndex(max(self.floor_fin.findData(
            own.get("floor")), 0) if "floor" in own else 0)
        self.tile.setCurrentIndex(max(self.tile.findData(
            own.get("wall_tile")), 0) if "wall_tile" in own else 0)
        self.tile_h = _spin(0.0, 4.0, fin["tile_h"], 0.1)
        self.ceiling = QCheckBox("มีฝ้าเพดาน")
        self.ceiling.setChecked(fin["ceiling"])
        # สีกระเบื้อง ปูนทรายปรับระดับ กันซึม (owner, 16 Dec «ให้ผู้ใช้เลือกสีได้»)
        self.floor_color = QComboBox()
        self.wall_color = QComboBox()
        for cb, key in ((self.floor_color, "floor_color"), (self.wall_color, "wall_color")):
            cb.addItem("ตามประเภทห้อง", None)
            for nm in CAT.FLOOR_COLORS:
                cb.addItem(nm, nm)
            cb.setCurrentIndex(max(cb.findData(own.get(key)), 0) if key in own else 0)
        self.screed = QComboBox()
        self.screed.addItem("ตามประเภทห้อง", None)
        self.screed.addItem("9.1 ปูนทรายรองพื้น หนา 3 ซม.", "9.1")
        self.screed.addItem("9.2 ปูนทรายรองพื้น หนา 4 ซม. (ห้องเปียก)", "9.2")
        self.screed.addItem("ไม่มี", "")
        self.screed.setCurrentIndex(max(self.screed.findData(own.get("screed")), 0)
                                    if "screed" in own else 0)
        self.waterproof = QCheckBox("ทากันซึมพื้น + ผนังสูง 0.30 ม.")
        self.waterproof.setChecked(bool(fin["waterproof"]))
        f.addRow("พื้นผิว", self.floor_fin)
        f.addRow("สีกระเบื้องพื้น", self.floor_color)
        f.addRow("ปูนทรายปรับระดับ", self.screed)
        f.addRow(self.waterproof)
        f.addRow("ผนังบุกระเบื้อง", self.tile)
        f.addRow("สีกระเบื้องผนัง", self.wall_color)
        f.addRow("บุสูง", self.tile_h)
        f.addRow(self.ceiling)
        hint = QLabel(f"ตอนนี้: พื้น {fin['floor']} สี{fin['floor_color']} · ปูนทราย "
                      f"{fin['screed'] or '-'} · กระเบื้องผนัง "
                      f"{fin['wall_tile'] or '-'} สูง {fin['tile_h']:g} ม. · "
                      f"ฝ้า {'มี' if fin['ceiling'] else 'ไม่มี'}")
        hint.setStyleSheet("color: palette(mid);")
        f.addRow(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class NodeDialog(QDialog):
    """The footing, stump and column marks at one column point."""

    def __init__(self, data, node, parent=None):
        super().__init__(parent)
        lib = B.library_of(data)
        x, y = node
        self.setWindowTitle(f"เสาที่ X {x:.2f} · Y {y:.2f} ม.")
        f = QFormLayout(self)
        self.box = {}
        for role, kind, th in (("F", "footing", "ฐานราก"),
                               ("PC", "stump", "เสาตอม่อ"),
                               ("C", "column", "เสา")):
            c = QComboBox()
            for m in B.marks_of(lib, kind):
                spec = lib[m]
                size = (f"{spec['w']:g}×{spec['l']:g}×{spec['t']:g} ม."
                        if kind == "footing" else
                        f"{spec['b']:g}×{spec['h']:g} ม.")
                c.addItem(f"{m}  ({size})", m)
            c.setCurrentIndex(max(c.findData(
                B.node_mark(data, lib, x, y, role)), 0))
            self.box[role] = c
            f.addRow(th, c)
        hint = QLabel("เพิ่ม/แก้เบอร์ได้ที่กลุ่ม «คลังชิ้นส่วน» ด้านล่าง")
        hint.setStyleSheet("color: palette(mid);")
        f.addRow(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def marks(self) -> dict:
        return {k: c.currentData() for k, c in self.box.items()}


def _spin(lo, hi, val, step=0.05, dec=2, suffix=" ม."):
    sp = QDoubleSpinBox()
    sp.setRange(lo, hi)
    sp.setDecimals(dec)
    sp.setSingleStep(step)
    sp.setSuffix(suffix)
    sp.setValue(val)
    return sp


class LibraryBox(QGroupBox):
    """คลังชิ้นส่วน: choose a mark, edit its sizes and bars, add new marks."""

    def __init__(self, panel):
        super().__init__("คลังชิ้นส่วน — ฐานราก เสาตอม่อ เสา คาน พื้น (เบอร์ F / PC / C / "
                         "GB / B / RB / S)")
        self.panel = panel
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.mark = QComboBox()
        self.mark.currentIndexChanged.connect(lambda _i: self._show())
        row.addWidget(self.mark, 1)
        self.kind = QComboBox()
        for k, th in B.LIB_KINDS.items():
            self.kind.addItem(th, k)
        row.addWidget(self.kind)
        add = QPushButton("＋ เบอร์ใหม่")
        add.setToolTip("เพิ่มเบอร์ใหม่ของชนิดที่เลือก (คัดลอกขนาดจากเบอร์แรก)")
        add.clicked.connect(lambda _=False: _safe(self, self.add_mark))
        row.addWidget(add)
        lay.addLayout(row)
        self.form = QFormLayout()
        lay.addLayout(self.form)
        self.edits = {}
        b = QPushButton("💾 บันทึกเบอร์นี้")
        b.clicked.connect(lambda _=False: _safe(self, self.save))
        lay.addWidget(b)
        hint = QLabel("เหล็กเสริมเขียนแบบ 4-DB12 (จำนวน-ขนาด) หรือ RB6@0.15 (ระยะห่าง ม.) "
                      "· ใช้คิดน้ำหนักเหล็กตามหลักเกณฑ์ (ยาวตามแนวเส้นตรง + เผื่อตามขนาด) "
                      "· กำหนดเบอร์รายต้น: เครื่องมือ «📍 กำหนดเบอร์เสา/ฐานราก» แล้วคลิกที่เสา")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: palette(mid);")
        lay.addWidget(hint)

    def refresh(self):
        lib = B.library_of(self.panel.data())
        cur = self.mark.currentData()
        self.mark.blockSignals(True)
        self.mark.clear()
        for kind, th in B.LIB_KINDS.items():
            for m in B.marks_of(lib, kind):
                self.mark.addItem(f"{m} — {th}", m)
        i = self.mark.findData(cur)
        self.mark.setCurrentIndex(max(i, 0))
        self.mark.blockSignals(False)
        self._show()

    def _show(self):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.edits = {}
        m = self.mark.currentData()
        lib = B.library_of(self.panel.data())
        if not m or m not in lib:
            return
        spec = lib[m]
        for key, th in B.LIB_FIELDS[spec["kind"]]:
            e = QLineEdit(str(spec.get(key, "")))
            self.edits[key] = e
            self.form.addRow(th, e)

    def save(self):
        m = self.mark.currentData()
        if not m:
            return
        lib = B.library_of(self.panel.data())
        spec = dict(lib[m])
        for key, e in self.edits.items():
            text = e.text().strip()
            if key in ("bars", "main", "tie", "top", "bot", "stir", "ring", "extra", "top_x", "bot_x"):
                spec[key] = text
                continue
            try:
                spec[key] = float(text) if "." in text or key not in (
                    "piles", "ground") else int(text)
            except ValueError:
                QMessageBox.warning(self, TITLE, f"«{text}» ไม่ใช่ตัวเลข")
                return
        self.panel.set_library(m, spec)

    def add_mark(self):
        kind = self.kind.currentData()
        lib = B.library_of(self.panel.data())
        have = B.marks_of(lib, kind)
        prefix = {"footing": "F", "stump": "PC", "column": "C", "beam": "B",
                  "slab": "S"}[kind]
        n = 1
        while f"{prefix}{n}" in lib:
            n += 1
        new = f"{prefix}{n}"
        spec = dict(lib[have[0]]) if have else {"kind": kind}
        self.panel.set_library(new, spec)
        self.mark.setCurrentIndex(max(self.mark.findData(new), 0))


from core.history import Command as _Command  # noqa: E402


class _LayersCommand(_Command):
    """Create the layers a build's parts carry (named after the parts) and
    drop the ones an earlier build made that nothing carries any more —
    one undoable step with the build."""

    def __init__(self, names, stale):
        self.names = list(names)
        self.stale = set(stale)
        self.added, self.removed = [], []

    def do(self, scene):
        from core.layers import Layer, layer_of
        from core.purge import iter_groups
        self.added, self.removed = [], []
        for n in self.names:
            if scene.layer(n) is None:
                ly = Layer(n)
                scene.layers.append(ly)
                self.added.append(ly)
        if self.stale:
            used = {layer_of(g) for g in iter_groups(scene.groups)}
            for ly in list(scene.layers):
                if ly.name in self.stale and ly.name not in used:
                    self.removed.append((scene.layers.index(ly), ly))
                    scene.layers.remove(ly)
        scene.version += 1

    def undo(self, scene):
        for ly in self.added:
            if ly in scene.layers:
                scene.layers.remove(ly)
        for i, ly in sorted(self.removed, key=lambda p: p[0]):
            scene.layers.insert(min(i, len(scene.layers)), ly)
        scene.version += 1


class ShopPriceDialog(QDialog):
    """สืบราคาร้านค้า กึ่งอัตโนมัติ: one missing material at a time — open the shop's search page, read the
    price there, type it here; the price per BOQ unit and its source go into the project."""

    def __init__(self, boq, d, need):
        from PySide6.QtWidgets import QDoubleSpinBox, QFormLayout, QListWidget
        from core import wanic_shopprice as SP
        super().__init__(boq)
        self.boq, self.SP, self.need, self.saved = boq, SP, need, 0
        self.d = d
        self.setWindowTitle("สืบราคาร้านค้า (กึ่งอัตโนมัติ) — แจ้งแหล่งที่มาทุกรายการ")
        self.resize(980, 620)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.head = QLabel()
        left.addWidget(self.head)
        # owner 31 Dec «ถ้าไม่มีในพาณิชย์จังหวัดและจังหวัดข้างเคียง … ให้มีราคาที่ขาดอยู่ทั้งหมดถ้าเป็นไปได้ และมีปุ่มนำราคา
        # ไปใช้ในโครงการนี้ … โดยมีหมายเหตุว่าเอาราคามาจากแหล่งใด»: every missing item looked for in สนค.'s lists —
        # the province, the bordering provinces (lowest, ข้อ 9.3.2), then every other province nearest first and
        # ส่วนกลาง as a reference (ข้อ 9.3.3) — shown here, then put into the project with its source
        self.found = {}
        self.find_btn = QPushButton("🔎 ค้นราคาที่ขาดทั้งหมด (สนค. ทุกจังหวัด + ร้านค้า)")
        self.find_btn.setToolTip("ค้นจากราคาวัสดุก่อสร้าง สนค. กระทรวงพาณิชย์ (index.tpso.go.th): จังหวัดที่ก่อสร้างเดือน"
                                 "ล่าสุด → จังหวัดข้างเคียง (ราคาต่ำสุด ข้อ 9.3.2) → จังหวัดอื่นใกล้ที่สุดและส่วนกลาง "
                                 "(ราคาอ้างอิง ข้อ 9.3.3) → ร้านค้าที่อนุญาตให้โปรแกรมอ่านราคา (บุญถาวร boonthavorn.com) — ไม่เดาราคา "
                                 "ตรวจชื่อสินค้าก่อนกดนำไปใช้ · ที่ยังไม่พบให้สืบราคาร้านค้าด้านขวา")
        self.find_btn.clicked.connect(lambda _=False: _safe(self, self.find_all))
        left.addWidget(self.find_btn)
        self.apply_btn = QPushButton("✅ นำราคาไปใช้ในโครงการนี้")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(lambda _=False: _safe(self, self.apply_all))
        left.addWidget(self.apply_btn)
        self.items = QListWidget()
        left.addWidget(self.items, 1)
        lay.addLayout(left, 2)
        right = QVBoxLayout()
        steps = QLabel("<b>ขั้นตอน</b> 1) เลือกรายการทางซ้าย 2) กดปุ่มร้าน — เบราว์เซอร์เปิดหน้าค้นหาของร้าน "
                       "3) เลือกสาขาในจังหวัดบนหน้าเว็บ (ไม่มีสาขาจึงใช้จังหวัดข้างเคียง) 4) กรอกราคาที่เห็นด้านล่าง "
                       "5) กด «บันทึกราคา» — โปรแกรมไม่เดาราคาเอง")
        steps.setWordWrap(True)
        right.addWidget(steps)
        f = QFormLayout()
        self.key = QLabel()
        self.key.setWordWrap(True)
        f.addRow("รายการใน BOQ", self.key)
        self.q = QLineEdit()
        f.addRow("คำค้นหา", self.q)
        shops = QHBoxLayout()
        for name, _t in SP.SHOPS + [(SP.LOCAL, "")]:
            b = QPushButton(name if name != SP.LOCAL else "ร้านในจังหวัด (ค้นเว็บ)")
            b.clicked.connect(lambda _=False, n=name: _safe(self, self.open_shop, n))
            shops.addWidget(b)
        f.addRow("เปิดหน้าร้าน", shops)
        self.shop = QComboBox()
        self.shop.setEditable(True)
        self.shop.addItems([n for n, _t in SP.SHOPS] + ["ร้านวัสดุในพื้นที่ (พิมพ์ชื่อร้าน)"])
        f.addRow("ร้านที่ได้ราคา", self.shop)
        self.branch = QLineEdit()
        self.branch.setPlaceholderText("เช่น ฉะเชิงเทรา / บางปะกง")
        f.addRow("สาขา", self.branch)
        self.prov = QComboBox()
        for p, lab in SP.places(d.get("province") or ""):
            self.prov.addItem(lab, p)
        f.addRow("จังหวัดของร้าน", self.prov)
        self.product = QLineEdit()
        self.product.setPlaceholderText("ชื่อสินค้าตามหน้าร้าน (คัดลอกมาวางได้)")
        f.addRow("ชื่อสินค้า", self.product)
        self.price = QDoubleSpinBox()
        self.price.setRange(0, 10_000_000)
        self.price.setDecimals(2)
        f.addRow("ราคาที่ร้าน (บาท)", self.price)
        self.unit = QLineEdit()
        self.unit.setPlaceholderText("หน่วยขาย เช่น ถุง ม้วน ท่อน แกลลอน")
        f.addRow("ต่อหน่วยขาย", self.unit)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 1_000_000)
        self.amount.setDecimals(4)
        self.amount_lab = QLabel()
        f.addRow("1 หน่วยขาย =", self.amount)
        f.addRow("", self.amount_lab)
        self.url = QLineEdit()
        self.url.setPlaceholderText("ลิงก์หน้าสินค้า (คัดลอกจากเบราว์เซอร์)")
        f.addRow("ลิงก์", self.url)
        self.result = QLabel()
        self.result.setWordWrap(True)
        f.addRow("ราคาต่อหน่วย BOQ", self.result)
        right.addLayout(f)
        row = QHBoxLayout()
        ok = QPushButton("💾 บันทึกราคา แล้วไปรายการถัดไป")
        ok.clicked.connect(lambda _=False: _safe(self, self.save_one))
        skip = QPushButton("ข้ามรายการนี้")
        skip.clicked.connect(lambda _=False: self.items.setCurrentRow(min(self.items.currentRow() + 1,
                                                                          self.items.count() - 1)))
        close = QPushButton("ปิด")
        close.clicked.connect(self.accept)
        row.addWidget(ok)
        row.addWidget(skip)
        row.addWidget(close)
        right.addLayout(row)
        lay.addLayout(right, 3)
        for w in (self.price, self.amount):
            w.valueChanged.connect(lambda _v: self._show())
        self.product.textChanged.connect(lambda _t: self._guess_amount())
        self.unit.textChanged.connect(lambda _t: self._guess_amount())
        self.items.currentRowChanged.connect(lambda _r: self._pick())
        self._fill()

    def _boq_unit(self, k):
        from core import wanic_std2569 as S
        return self.need.get(k) or S.price_unit(k)

    def _fill(self):
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QListWidgetItem
        left = self.SP.todo(self.d, self.need)
        self.items.clear()
        hit = 0
        for k in left:
            f = self.found.get(k)
            it = QListWidgetItem(f"✓ {k} — {f[0]:,.2f} บาท · {f[2]}" if f else k)
            it.setData(_Qt.UserRole, k)
            if f:
                hit += 1
                it.setForeground(QColor(20, 110, 50))
            self.items.addItem(it)
        self.head.setText(f"<b>ยังไม่มีราคา {len(left)} รายการ</b> (จังหวัด{self.d.get('province')})"
                          + (f" · ค้นพบแล้ว {hit} รายการ (สีเขียว) — กด «นำราคาไปใช้ในโครงการนี้»" if hit else ""))
        self.apply_btn.setEnabled(bool(hit))
        from core import wanic_steps as _ST
        _ST.set_text(self.apply_btn, f"✅ นำราคาไปใช้ในโครงการนี้ ({hit} รายการ)" if hit else "✅ นำราคาไปใช้ในโครงการนี้")
        if left:
            self.items.setCurrentRow(0)

    def current(self):
        from PySide6.QtCore import Qt as _Qt
        it = self.items.currentItem()
        return (it.data(_Qt.UserRole) or it.text()) if it else ""

    def find_all(self, search=None):
        """Look for every missing item in สนค.'s lists (``search``: for tests); the finds are listed, not yet used."""
        import threading
        import time
        from PySide6.QtWidgets import QApplication, QProgressDialog
        from core import wanic_province as P
        from core import wanic_quantities as Q
        from core import wanic_std2569 as S
        keys = self.SP.todo(self.d, self.need)
        if not keys:
            return {}
        units = {k: self._boq_unit(k) for k in keys}
        state = {"text": "เชื่อมต่อ สนค. กระทรวงพาณิชย์ …", "done": False}
        def official_then_shop():
            got = P.search_missing(self.d.get("province") or "", keys, units, Q.prices_of(self.d),
                                   progress=lambda t: state.__setitem__("text", t))
            rest = [k for k in keys if k not in got]
            if rest:                                    # the shop that lets programs read it (บุญถาวร)
                state["text"] = f"ค้นร้านค้า (บุญถาวร) อีก {len(rest)} รายการ …"
                got.update(self.SP.shop_auto(rest, units, self.d.get("province") or ""))
            return got
        run = search or official_then_shop

        def work():
            try:
                state["result"] = run()
            except Exception as e:                      # noqa: BLE001
                state["error"] = e
            state["done"] = True
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(0.3)
        if not state["done"]:
            box = QProgressDialog(state["text"], "ยกเลิก", 0, 0, self)
            box.setWindowTitle("ค้นราคาที่ขาด — สนค. กระทรวงพาณิชย์")
            box.setMinimumDuration(0)
            box.show()
            t0 = time.monotonic()
            while not state["done"]:
                if box.wasCanceled():
                    box.close()
                    return {}
                box.setLabelText(f"{state['text']}  ({time.monotonic() - t0:.0f} วินาที)")
                QApplication.processEvents()
                th.join(0.1)
            box.close()
        if state.get("error") is not None:
            QMessageBox.warning(self, TITLE, f"ค้นราคาไม่สำเร็จ — {state['error']}")
            return {}
        self.found = {k: v for k, v in (state.get("result") or {}).items() if k in keys}
        self._fill()
        miss = len(keys) - len(self.found)
        self.boq.panel.status.setText(f"ค้นพบราคา {len(self.found)} จาก {len(keys)} รายการ"
                                      + (f" · ไม่มีในบัญชี สนค. จังหวัดใดเลย {miss} รายการ — สืบราคาร้านค้าทีละรายการ"
                                         if miss else ""))
        return self.found

    def apply_all(self):
        """«นำราคาไปใช้ในโครงการนี้»: the found prices into the project, each with where it came from."""
        n = self.SP.apply_found(self.d, self.found, set(self.SP.todo(self.d, self.need)))
        if not n:
            return 0
        self.boq.panel._write(self.d)
        self.saved += n
        self.found = {}
        self._fill()
        return n

    def _pick(self):
        k = self.current()
        self.key.setText(f"<b>{k}</b> — หน่วย BOQ: {self._boq_unit(k)}" if k else "")
        self.q.setText(self.SP.query(k) if k else "")
        for w in (self.product, self.unit, self.url):
            w.clear()
        self.price.setValue(0)
        self.amount.setValue(0)
        self._show()

    def _guess_amount(self):
        k = self.current()
        if not k:
            return
        a = self.SP.pack_amount(self.product.text(), self.unit.text(), self._boq_unit(k))
        if a and self.unit.text().strip():
            self.amount.setValue(a)
        self._show()

    def _show(self):
        k = self.current()
        bu = self._boq_unit(k) if k else ""
        self.amount_lab.setText(f"{bu} (ปริมาณในหน่วยของ BOQ ต่อ 1 หน่วยขาย — โปรแกรมเติมให้เมื่อชื่อสินค้าบอกขนาด "
                                "เช่น 25 กก./ถุง ยาว 4 เมตร; ถ้าไม่บอกให้กรอกเองตามฉลากสินค้า)")
        try:
            v = self.SP.per_unit(self.price.value(), self.amount.value())
            self.result.setText(f"<b>{v:,.2f} บาท/{bu}</b>")
        except ValueError:
            self.result.setText("— กรอกราคาและปริมาณต่อหน่วยขาย —")

    def open_shop(self, name):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        url = self.SP.search_url(name, self.q.text().strip(), self.d.get("province") or "")
        if name != self.SP.LOCAL:
            self.shop.setCurrentText(name)
        if not os.environ.get("WANIC_OFFLINE"):
            QDesktopServices.openUrl(QUrl(url))
        return url

    def save_one(self):
        k = self.current()
        if not k:
            return 0.0
        if not self.shop.currentText().strip() or not self.product.text().strip():
            QMessageBox.information(self, TITLE, "กรอกชื่อร้านและชื่อสินค้า — เพื่อแจ้งแหล่งที่มา")
            return 0.0
        try:
            v = self.SP.record(self.d, k, self.shop.currentText().strip(), self.branch.text().strip(),
                               self.prov.currentData() or self.d.get("province"), self.product.text().strip(),
                               self.price.value(), self.unit.text().strip() or self._boq_unit(k),
                               self.amount.value(), self._boq_unit(k), self.url.text().strip())
        except ValueError as e:
            QMessageBox.information(self, TITLE, str(e))
            return 0.0
        self.boq.panel._write(self.d)
        self.saved += 1
        r = self.items.currentRow()
        self._fill()
        if self.items.count():
            self.items.setCurrentRow(min(r, self.items.count() - 1))
        return v


def fill_district_box(cb, prov, cur=""):
    """The districts of ``prov`` in the combo ``cb``; a province with one value for all says so."""
    from core import wanic_seismic_map as SM
    cb.clear()
    names = SM.districts(prov) if prov else []
    cb.addItem("— เลือกจังหวัดก่อน —" if not prov else "— เลือกอำเภอ —" if names else "ใช้ค่าเดียวทั้งจังหวัด", "")
    for k in names:
        cb.addItem(f"อ.{k}", k)
    cb.setCurrentIndex(max(cb.findData(cur), 0))
    cb.setEnabled(bool(names))


class BoqDialog(QDialog):
    """BOQ ตามหลักเกณฑ์ 2569: the bill by หมวด, the price list, options."""

    COLS = ["ลำดับ", "รายการ", "ปริมาณสุทธิ", "เผื่อ %", "ปริมาณ", "หน่วย",
            "ค่าวัสดุ/หน่วย", "ค่าวัสดุ", "ค่าแรง/หน่วย", "ค่าแรง", "รวม (บาท)",
            "ที่มา / หมายเหตุ"]

    def _filter_missing(self):
        """«แสดงเฉพาะรายการที่ยังไม่มีราคา»: priced lines (and groups left
        empty) hidden; off — everything shows."""
        on = getattr(self, "only_missing", None) is not None and self.only_missing.isChecked()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            left = 0
            for j in range(top.childCount()):
                ch = top.child(j)
                missing = ch.background(1).color() == ORANGE_BG
                ch.setHidden(on and not missing)
                left += 0 if ch.isHidden() else 1
            top.setHidden(on and left == 0)

    def private_est(self):
        """ประมาณราคางานเอกชน: the same quantities in eight categories,
        the contractor's waste, overhead and profit, VAT."""
        from core.wanic_private_est_view import PrivateEstDialog
        d = self.panel.data()
        dlg = PrivateEstDialog(self, d)
        if dlg.exec() == PrivateEstDialog.Accepted:
            d["private_est"] = dlg.params()
            self.panel._write(d)

    def __init__(self, panel):
        super().__init__(panel)
        from PySide6.QtWidgets import QTabWidget
        self.panel = panel
        self.setWindowTitle("BOQ ตามหลักเกณฑ์กรมบัญชีกลาง พ.ศ. 2569 — WANIC ออกแบบอาคาร")
        from core import wanic_quantities as Q
        self.bldg = -1                                   # -1 = every building together
        self.result = Q.priced(panel.boq_data())
        # the export buttons stay on the screen whatever its height (owner 29 Dec «ปรับให้เห็นปุ่มส่งออก ปร. ด้วยครบ»):
        # all above them scrolls when the screen is lower than it
        whole = QVBoxLayout(self)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        self.body_area = QScrollArea()
        self.body_area.setWidgetResizable(True)
        self.body_area.setFrameShape(QScrollArea.NoFrame)
        self.body_area.setWidget(body)
        whole.addWidget(self.body_area, 1)
        # อาคารแยก (owner, 27 Nov · 8 Dec «แยก BOQ ออกแต่ละอาคาร»): a BOQ of its own for every building and the
        # car port; Excel/CSV save one file per building beside the combined one
        self.parts_labels = [lab for lab, _d in Q.boq_parts(panel.data())]
        n_b = len(self.parts_labels)
        if n_b > 1:
            row_b = QHBoxLayout()
            row_b.addWidget(QLabel(f"<b>โครงการนี้มี {n_b} อาคาร ({' · '.join(self.parts_labels)})</b> — BOQ ของ:"))
            self.bldg_box = QComboBox()
            self.bldg_box.addItem("ทุกอาคารรวมกัน", -1)
            for k, lab in enumerate(self.parts_labels):
                self.bldg_box.addItem(lab, k)
            self.bldg_box.currentIndexChanged.connect(lambda _i: self._pick_building())
            row_b.addWidget(self.bldg_box)
            row_b.addStretch(1)
            lay.addLayout(row_b)
        # a newer labour list / Factor F table / rules from กรมบัญชีกลาง:
        # said here, at the top of the BOQ (checked in the background)
        self.std_note = QLabel()
        self.std_note.setWordWrap(True)
        self.std_note.setStyleSheet("background:#FDECEA;color:#B71C1C;padding:6px;"
                                    "border-radius:6px;font-weight:bold")
        self.std_note.hide()
        lay.addWidget(self.std_note)
        self._check_standards()
        self._province_bar(lay)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self._bill_tab()
        self._price_tab()
        self._w480_tab()
        self._option_tab()
        # a tall page scrolls inside its own tab — it never makes the bill taller than the screen
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            if i and page.minimumSizeHint().height() > 420:
                name = self.tabs.tabText(i)
                sc = QScrollArea()
                sc.setWidgetResizable(True)
                sc.setFrameShape(QScrollArea.NoFrame)
                self.tabs.removeTab(i)
                sc.setWidget(page)
                self.tabs.insertTab(i, sc, name)
        self.tabs.setCurrentIndex(0)
        row = QGridLayout()
        row.setSpacing(4)
        self.export_buttons = []
        for i, (text, color, fn) in enumerate((
                ("📤 ส่งเข้า ถอดปริมาณ (ปร.1–ปร.4)", "#2E7D4F", self.send),
                ("📊 บันทึก Excel (ปร.1–ปร.4 + BOQ + แบ็กอัพชีต)", "#0F2A44",
                 self.save_xlsx),
                # owner 27 Dec «แบ็กอัฟชีสอยู่ เมนูไหน ผมหาไม่เจอ»: its own button too
                ("📋 แบ็กอัพชีต (Excel A4)", "#5B3A8E", self.save_backup),
                ("📄 บันทึก CSV", "#3B6FB6", self.save_csv),
                ("💼 ประมาณราคาเอกชน 8 หมวด", "#7C3AED", self.private_est),
                ("📅 แผนงานก่อสร้าง (CPM)", "#B45309", self.schedule),
                ("🔎 ตรวจทาน BOQ", "#0E7490", self.review_boq))):
            b = QPushButton(text)
            b.setStyleSheet(f"QPushButton{{background:{color};color:white;"
                            "font-weight:bold;padding:6px;border-radius:6px}}")
            b.clicked.connect(lambda _=False, f=fn: _safe(self, f))
            row.addWidget(b, i // 4, i % 4)
            self.export_buttons.append(b)
        close = QPushButton("ปิด")
        close.clicked.connect(self.accept)
        row.addWidget(close, 1, 3)
        whole.addLayout(row)
        sig = QLabel(label_html("WANIC ออกแบบอาคาร · BOQ ตามหลักเกณฑ์ 2569"))
        whole.addWidget(sig)
        self.recompute()
        scr = self.screen().availableGeometry() if self.screen() else None
        w_, h_ = (1180, 760) if scr is None else (min(1500, int(scr.width() * 0.95)), min(960, int(scr.height() * 0.92)))
        self.resize(w_, h_)
        # owner 2 Jan (เพชรบุรี: 173 of 179 materials without a price): the province picked in the house panel's
        # «ขั้นที่ 2» never fetched its prices — that happened only when the province was changed here. On opening,
        # a province with no saved book (or last month's not yet) is fetched, then the neighbours and the central list
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self, lambda: _safe(self, self._prices_on_open))

    def _prices_on_open(self):
        from core import wanic_province as P
        d = self.panel.data()
        prov = d.get("province") or ""
        if not prov or os.environ.get("WANIC_OFFLINE"):
            return
        need = list((self.result or {}).get("need") or {})
        have = d.get("prices") or {}
        if need and sum(1 for k in need if float(have.get(k) or 0) > 0) >= 0.5 * len(need) \
                and d.get("price_month") == P.last_month():
            return
        # once a month for the province (review 2 Jan: a province whose list prices under half the bill was fetched
        # again — itself, its neighbours, Bangkok — on every opening); the saved books are used every time
        tried = f"{prov}|{P.last_month()}"
        fetch = d.get("price_tried") != tried
        self._fetch_failed = False
        book = P.load_book(prov)
        if fetch and (not book or book.get("month") != P.last_month() or not have):
            self.fetch_prices(auto=True)
        online = fetch and not self._fetch_failed             # the service did not answer: no more tries now
        # what the province's list lacks: the bordering provinces' lists, then the central (Bangkok) list — fetched
        # when not saved yet, quietly; each price marked with where it came from
        self.fill_neighbours(auto=True, fetch=online)
        self.fill_central(auto=True, fetch=online)
        if fetch and not self._fetch_failed:
            d2 = self.panel.data()
            d2["price_tried"] = tried
            self.panel._write(d2)

    def review_boq(self):
        """ข้อ 19: the bill against กรมบัญชีกลาง's measuring rules and against the model; kept with the job."""
        from core import wanic_boq_review as RV
        groups = None
        try:
            groups = [g for g in B.generated(self.panel.app.scene) if not g.hidden] or None
        except Exception:                                       # noqa: BLE001 -- no model yet
            groups = None
        if groups is not None:
            self.recompute()                     # the bill on the model's latest measure (the pipes, 25 Dec)
        rev = RV.review(self.result, groups)
        if groups is None:
            rev["rows"].append([True, "โมเดล", "ยังไม่ได้สร้างโมเดล 3 มิติ — ตรวจเฉพาะหลักเกณฑ์ (สร้างโมเดลแล้วตรวจอีกครั้ง"
                                               "เพื่อเทียบปริมาณคอนกรีตกับโมเดล)"])
        d = self.panel.data()
        RV.store(d, rev)
        self.panel._write(d)
        box = QMessageBox(self)
        box.setWindowTitle("ตรวจทาน BOQ — หลักเกณฑ์กรมบัญชีกลาง และโมเดล")
        box.setTextFormat(Qt.RichText)
        box.setText(RV.html(rev) + "<br><br><small>บันทึกผลตรวจไว้ในงานนี้แล้ว (บันทึกไปกับไฟล์)</small>")
        box.exec()

    def schedule(self):
        """แผนงานก่อสร้าง CPM · S-Curve · งวดงาน (ข12) from this BOQ; the values kept with the job."""
        from core.wanic_schedule_view import ScheduleDialog
        d = self.panel.data()
        dlg = ScheduleDialog(self, self.result, d)
        dlg.exec()
        d = self.panel.data()
        d["schedule"] = dlg.values()
        self.panel._write(d)

    def _check_standards(self):
        import threading

        from core import wanic_standards as STD
        if os.environ.get("WANIC_OFFLINE"):
            return
        box = {}

        def work():
            try:
                box["lines"] = STD.changes(STD.fetch())
            except Exception:                       # noqa: BLE001 -- offline
                box["lines"] = []
        th = threading.Thread(target=work, daemon=True)
        th.start()
        timer = QTimer(self)

        def poll():
            if th.is_alive():
                return
            timer.stop()
            if box.get("lines"):
                self.std_note.setText("⚠ แจ้งเพื่อทราบ: " + "<br>".join(box["lines"]))
                self.std_note.show()
        timer.timeout.connect(poll)
        timer.start(400)

    # ---- province -----------------------------------------------------------
    def _province_bar(self, lay):
        from PySide6.QtWidgets import QFrame, QLineEdit
        from core import wanic_province as P
        box = QFrame()
        box.setStyleSheet("QFrame{background:rgba(46,125,79,0.12);"
                          "border-radius:6px}")
        g = QGridLayout(box)
        g.setContentsMargins(8, 6, 8, 6)
        d = self.panel.data()
        self.province = QComboBox()
        self.province.setMinimumWidth(190)
        self.province.setToolTip("ราคาวัสดุตามหลักเกณฑ์ราคากลาง: ใช้ราคาของสำนักงาน"
                                 "พาณิชย์จังหวัดที่ก่อสร้าง (เดือนก่อนหน้า)")
        self.province.addItem("— เลือกจังหวัด —", "")
        saved = set(P.books())
        for region, names in P.REGIONS.items():
            self.province.insertSeparator(self.province.count())
            for name in names:
                mark = "  ✓" if name in saved else ""
                self.province.addItem(f"{name}{mark}", name)
                self.province.setItemData(self.province.count() - 1, region,
                                          Qt.ToolTipRole)
        cur = d.get("province") or ""
        self.province.setCurrentIndex(max(self.province.findData(cur), 0))
        self.province.currentIndexChanged.connect(
            lambda _i: _safe(self, self.choose_province))
        self.month = QLineEdit(d.get("price_month") or P.last_month())
        self.month.setMaximumWidth(110)
        self.month.setToolTip("ประจำเดือนของราคา (ใช้เดือนล่าสุดที่ประกาศ)")
        self.month.editingFinished.connect(
            lambda: _safe(self, self._write, "price_month",
                          self.month.text().strip()))
        title = QLabel("<b>📍 จังหวัดที่ก่อสร้าง</b>")
        g.addWidget(title, 0, 0)
        g.addWidget(self.province, 0, 1)
        g.addWidget(QLabel("ราคา ณ เดือน"), 0, 2)
        g.addWidget(self.month, 0, 3)
        # อำเภอ (owner 28 Dec «เพิ่มช่องให้ เลือกอำเภอ หลังจากเลือกจังหวัดแล้ว ข้อมูลจะได้ไม่คาดเคลื่อน»): Ss, S1 of
        # มยผ. 1301/1302-61 ตารางที่ 1.4-1 by the district, not the province's largest
        self.district = QComboBox()
        self.district.setMinimumWidth(150)
        self.district.setToolTip("ค่าแผ่นดินไหว Ss, S1 ตามอำเภอ (มยผ. 1301/1302-61 ตารางที่ 1.4-1) — "
                                 "ยังไม่เลือก โปรแกรมใช้ค่าสูงสุดของจังหวัด")
        self._fill_districts()
        self.district.currentIndexChanged.connect(lambda _i: _safe(self, self.choose_district))
        g.addWidget(QLabel("อำเภอ"), 0, 4)
        g.addWidget(self.district, 0, 5)
        self.cover = QLabel()
        self.cover.setWordWrap(True)
        g.addWidget(self.cover, 1, 0, 1, 7)       # full width: a narrow column made the bar six lines tall
        for col, (text, tip, fn) in enumerate((
                ("🔄 ดึงราคาจากกระทรวงพาณิชย์ (ออนไลน์)",
                 "ดึงราคาวัสดุก่อสร้างเฉลี่ยรายจังหวัดเดือนล่าสุด จาก MOC Open Data "
                 "(dataapi.moc.go.th) — ต้องต่ออินเทอร์เน็ต", self.fetch_prices),
                ("📥 นำเข้าราคาพาณิชย์จังหวัด (Excel/CSV/PDF/Word)…",
                 "ไฟล์ตารางราคาวัสดุก่อสร้างของสำนักงานพาณิชย์จังหวัด (.xlsx / .csv / .pdf / .docx) — "
                 "จับคู่ชื่อวัสดุกับรายการในใบ BOQ ให้อัตโนมัติ", self.import_prices),
                ("📋 วางตารางราคาที่คัดลอกจากเว็บ",
                 "คัดลอกตารางราคาจากหน้าเว็บกระทรวงพาณิชย์ (Ctrl+C) แล้วกดปุ่มนี้",
                 self.paste_prices),
                ("🌐 เปิดเว็บราคาจังหวัด (สนค.)", P.PRICE_SITE,
                 self.open_price_site),
                ("🗺 เติมราคาจังหวัดข้างเคียง เฉพาะที่ขาด",
                 "รายการที่พาณิชย์จังหวัดไม่มีราคา ใช้ราคาที่จังหวัดที่มีพรมแดนติดกันประกาศ — "
                 "เติมเฉพาะช่องที่ว่าง พร้อมหมายเหตุบอกจังหวัด", self.fill_neighbours),
                ("🏛 เติมราคาส่วนกลาง (กรุงเทพฯ) เฉพาะที่ขาด",
                 "รายการที่พาณิชย์จังหวัดไม่มีราคา ใช้ราคาวัสดุก่อสร้างส่วนกลาง (กรุงเทพมหานคร) — "
                 "ที่ยังไม่มีอีกให้สืบราคาท้องถิ่นแล้วกรอกเอง", self.fill_central),
                ("🔎 ค้นหาราคาที่ขาดอัตโนมัติ (แจ้งแหล่งที่มา)",
                 "รายการที่ยังไม่มีราคา ค้นจากราคาวัสดุก่อสร้าง สนค. กระทรวงพาณิชย์: จังหวัดที่ก่อสร้าง → "
                 "จังหวัดข้างเคียง → จังหวัดในภาคเดียวกัน → ส่วนกลาง — เติมเฉพาะช่องที่ว่าง หมายเหตุบอกจังหวัดและเดือน "
                 "ไม่เดาราคาเอง", self.search_missing),
                ("🏪 สืบราคาร้านค้า (กึ่งอัตโนมัติ)…",
                 "รายการที่ยังไม่มีราคา: โปรแกรมเปิดหน้าค้นหาของร้านวัสดุในเบราว์เซอร์ให้ทีละรายการ — เลือกสาขาในจังหวัด "
                 "(ไม่มีจึงใช้จังหวัดข้างเคียง) กรอกราคาที่เห็น โปรแกรมแปลงเป็นหน่วยของ BOQ และบันทึกแหล่งที่มา "
                 "(ร้าน สาขา จังหวัด วันที่ ลิงก์)", self.shop_prices))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, f=fn: _safe(self, f))
            g.addWidget(b, 2 + col // 4, [0, 2, 4, 6][col % 4], 1, 2 if col % 4 < 3 else 1)
        # ง3/ง6: บัญชี สพฐ. — the second source, for a สพฐ. job ONLY
        self.obec_btn = QPushButton("🏫 ใช้ราคาวัสดุและบัญชีค่าแรง สพฐ.เท่านั้น")
        self.obec_btn.setCheckable(True)
        self.obec_btn.setChecked(bool(d.get("obec")))
        self.obec_btn.setToolTip(
            "เฉพาะงานของ สพฐ. เท่านั้น ห้ามใช้กับหน่วยงานอื่น — ค่าแรงใช้บัญชี ว480 "
            "กรมบัญชีกลางก่อน ราคาวัสดุใช้พาณิชย์จังหวัดก่อน ที่ไม่มีจึงเติมจากบัญชี สพฐ.")
        self.obec_btn.setStyleSheet("QPushButton:checked{background:#1D4ED8;color:white;"
                                    "font-weight:bold}")
        self.obec_btn.clicked.connect(lambda on: _safe(self, self.obec_toggle, on))
        attach = QPushButton("📎 แนบบัญชี สพฐ. (PDF/CSV)…")
        attach.setToolTip("แนบหนังสือบัญชีราคาค่าวัสดุและค่าแรงงาน สพฐ. — โปรแกรมจำไว้"
                          "จนกว่าจะแนบฉบับใหม่หรือลบ")
        attach.clicked.connect(lambda _=False: _safe(self, self.obec_attach))
        drop = QPushButton("🗑 ลบบัญชี สพฐ.")
        drop.clicked.connect(lambda _=False: _safe(self, self.obec_delete))
        self.obec_label = QLabel()
        self.obec_label.setWordWrap(True)
        g.addWidget(self.obec_btn, 4, 0, 1, 2)
        g.addWidget(attach, 4, 2, 1, 2)
        g.addWidget(drop, 4, 4)
        g.addWidget(self.obec_label, 4, 5, 1, 2)
        self._obec_text()
        lay.addWidget(box)

    # ---- บัญชี สพฐ. (ง3/ง6) ------------------------------------------------
    def _obec_text(self):
        from core import wanic_obec as O
        st = O.load_store()
        on = bool(self.panel.data().get("obec"))
        if not st:
            t = "<span style='color:#6B7280'>ยังไม่ได้แนบบัญชี สพฐ.</span>"
        else:
            t = (f"บัญชีที่แนบ: <b>{st['name']}</b> ({len(st['items'])} รายการ)")
        if on:
            t += "<br><span style='color:#1D4ED8'><b>งานนี้เป็นงานของ สพฐ.</b></span>"
        self.obec_label.setText(t)
        self.obec_btn.setChecked(on)

    def obec_toggle(self, on):
        from PySide6.QtWidgets import QMessageBox
        from core import wanic_obec as O
        d = self.panel.data()
        if on:
            if not O.load_store():
                self.obec_attach()
                if not O.load_store():
                    self.obec_btn.setChecked(False)
                    return
            ok = QMessageBox.question(
                self, O.NAME,
                "บัญชีราคาค่าวัสดุและค่าแรงงาน สพฐ. ใช้ได้เฉพาะงานของ สำนักงานคณะกรรมการ"
                "การศึกษาขั้นพื้นฐาน (สพฐ.) เท่านั้น ห้ามใช้กับหน่วยงานอื่นเด็ดขาด\n\n"
                "งานนี้เป็นงานของ สพฐ. ใช่หรือไม่?\n\n"
                "(ค่าแรงใช้บัญชี ว480 กรมบัญชีกลางก่อน ราคาวัสดุใช้พาณิชย์จังหวัดก่อน "
                "เฉพาะรายการที่ไม่มีจึงเติมจากบัญชี สพฐ. พร้อมหมายเหตุ)")
            if ok != QMessageBox.Yes:
                self.obec_btn.setChecked(False)
                return
            d["obec"] = True
            self.panel._write(d)
            self.recompute()
            msg = "งานของ สพฐ.: เติมราคาจากบัญชี สพฐ. เฉพาะรายการที่ไม่มีราคาแล้ว"
        else:
            n = O.strip(d)
            d["obec"] = False
            self.panel._write(d)
            self.recompute()
            msg = f"ไม่ใช่งานของ สพฐ.: เอาราคาจากบัญชี สพฐ. ออก {n} รายการ"
        self._fill_prices()
        self._obec_text()
        self.panel.status.setText(msg)

    def obec_attach(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from core import wanic_obec as O
        path, _f = QFileDialog.getOpenFileName(
            self, "แนบ" + O.NAME, "", "บัญชีราคา (*.pdf *.csv *.txt)")
        if not path:
            return
        items = O.read_file(path)
        if not items:
            QMessageBox.warning(self, O.NAME, "ไม่พบรายการ (รหัส รายการ หน่วย ค่าวัสดุ "
                                "ค่าแรง) ในไฟล์นี้")
            return
        O.save_store(items, os.path.basename(path))
        d = self.panel.data()
        if d.get("obec"):
            O.strip(d)                              # the new book replaces the old
            self.panel._write(d)
            self.recompute()
            self._fill_prices()
        self._obec_text()
        self.panel.status.setText(f"แนบบัญชี สพฐ. แล้ว {len(items)} รายการ — "
                                  "โปรแกรมจำไว้จนกว่าจะแนบใหม่หรือลบ")

    def obec_delete(self):
        from PySide6.QtWidgets import QMessageBox
        from core import wanic_obec as O
        if not O.load_store():
            return
        if QMessageBox.question(self, O.NAME, "ลบบัญชี สพฐ. ที่แนบไว้?") != QMessageBox.Yes:
            return
        O.clear_store()
        d = self.panel.data()
        O.strip(d)
        d["obec"] = False
        self.panel._write(d)
        self.recompute()
        self._fill_prices()
        self._obec_text()

    def _need_keys(self):
        from core import wanic_std2569 as S
        need = list((getattr(self, "result", {}) or {}).get("need") or {})
        return need + [k for k, _u in S.PRICE_KEYS if k not in need]

    def _show_cover(self):
        from core import wanic_province as P
        from core import wanic_quantities as Q
        d = self.panel.data()
        prov = d.get("province") or ""
        need = list((self.result or {}).get("need") or {})
        n, missing = P.coverage(Q.prices_of(d), need)
        if not prov:
            text = ("<span style='color:#C2410C'><b>ยังไม่ได้เลือกจังหวัด — ราคาทุกรายการเป็น 0</b> "
                    "(ราคากลางต้องเป็นของจังหวัดที่ก่อสร้าง) · เลือกจังหวัดก่อน</span>")
            if d.get("budget"):
                text += (f"<br><span style='color:#B26A00'><b>💰 งบ {int(d['budget']):,} บาท (ค่าวัสดุ + ค่าแรง) — "
                         "เลือกจังหวัดแล้วโปรแกรมตรวจยอด BOQ กับงบให้</b></span>")
            self.cover.setText(text)
            return
        else:
            col = "#2E7D4F" if not missing else "#B26A00"
            text = (f"<span style='color:{col}'><b>มีราคา {n}/{len(need)} "
                    f"รายการ</b></span>")
            if missing:
                text += (" — ขาด: " + ", ".join(missing[:4]) +
                         (f" และอีก {len(missing) - 4}" if len(missing) > 4
                          else ""))
        st = Q.price_status(d, self.result)
        if st["by"]:
            text += ("<br><span style='font-size:11px'>ที่มา: " +
                     " · ".join(f"{th} {n}" for th, n in sorted(st["by"].items(), key=lambda t: -t[1])) +
                     ((" (จังหวัด" + ", ".join(f"{nb} {n}" for nb, n in st["neighbours"].items()) + ")")
                      if st["neighbours"] else "") + " ชนิด</span>")
        left = len(Q.missing_lines(self.result))
        text += (f"<br><span style='background:#FDBA74;color:#7C2D12'>&nbsp;<b>ยังไม่มีราคา {left} รายการ "
                 "(แถวสีส้ม)</b> — พาณิชย์จังหวัดไม่มี → กด «🗺 เติมราคาจังหวัดข้างเคียง» แล้ว «🏛 ส่วนกลาง» "
                 "ที่ยังขาดให้สืบราคาท้องถิ่นกรอกเอง "
                 "(ดับเบิลคลิกแถวสีส้ม) · ส่งออกได้เลย รายการที่ขาดมีหมายเหตุ «ยังไม่มีราคา»&nbsp;</span>" if left else
                 "<br><span style='color:#2E7D4F'><b>✓ ราคาครบทุกรายการ — ส่งออก ปร.1–ปร.4 ได้</b></span>")
        if d.get("budget"):                          # บ้านผู้ประสบภัย: the BOQ against its budget (owner 25 Dec)
            from core import wanic_relief_plans as RL
            tot = float(((self.result or {}).get("totals") or {}).get("total") or 0)
            ok, btxt = RL.budget_check(int(d["budget"]), tot, left)
            text += f"<br><span style='color:{'#2E7D4F' if ok else '#B91C1C'}'><b>💰 {btxt}</b></span>"
        self.cover.setText(text)

    def _fill_districts(self):
        d = self.panel.data()
        prov = d.get("province") or ""
        cur = str(((d.get("lateral") or {}).get("district")) or "")
        self.district.blockSignals(True)
        self.district.clear()
        fill_district_box(self.district, prov, cur)
        self.district.blockSignals(False)

    def choose_district(self):
        d = self.panel.data()
        lat = dict(d.get("lateral") or {})
        dist = self.district.currentData() or ""
        if dist == str(lat.get("district") or ""):
            return
        if dist:
            lat["district"] = dist
            lat.pop("Ss", None)                    # the district's own values, not one typed before
            lat.pop("S1", None)
        else:
            lat.pop("district", None)
        d["lateral"] = lat
        self.panel._write(d)
        self.recompute()
        self.panel.status.setText(f"ค่าแผ่นดินไหวตาม อ.{dist} จ.{d.get('province')}" if dist else
                                  "ยังไม่เลือกอำเภอ — ใช้ค่าสูงสุดของจังหวัด")

    def choose_province(self):
        from core import wanic_province as P
        prov = self.province.currentData() or ""
        d = self.panel.data()
        if prov == (d.get("province") or ""):
            return
        old = d.get("province") or ""
        if old and any(float(v or 0) for v in (d.get("prices") or {}).values()):
            P.save_book(old, d.get("prices") or {}, d.get("price_month", ""),
                        src=d.get("price_src"), item=d.get("price_item"))
        d["province"] = prov
        lat_ = dict(d.get("lateral") or {})
        lat_.pop("district", None)                 # another province: its own districts
        d["lateral"] = lat_
        book = P.load_book(prov) if prov else None
        if book:
            d["prices"] = dict(book["prices"])
            d["price_src"] = dict(book.get("src") or {})
            d["price_item"] = dict(book.get("item") or {})
            d["price_month"] = book.get("month") or self.month.text().strip()
            msg = (f"ใช้ราคาวัสดุจังหวัด{prov} ประจำเดือน {d['price_month']} "
                   f"({len(d['prices'])} รายการ, บันทึกเมื่อ {book.get('updated')})")
        else:
            d["prices"], d["price_src"], d["price_item"] = {}, {}, {}
            d["price_month"] = self.month.text().strip() or P.last_month()
            msg = (f"ยังไม่มีราคาของจังหวัด{prov} ในเครื่องนี้ — กด «นำเข้าราคา"
                   "พาณิชย์จังหวัด» หรือคัดลอกตารางจากเว็บมาวาง" if prov else
                   "ยกเลิกการเลือกจังหวัด")
        self.month.setText(d["price_month"])
        self.panel._write(d)
        self._fill_districts()
        self.recompute()
        self._fill_prices()
        self.panel.status.setText(msg)
        # No prices yet, or older than last month: fetch them now.
        if prov and (not book or book.get("month") != P.last_month()):
            self.fetch_prices(auto=True)
        if prov:
            # review 28 Dec (จ.พังงา: concrete 280 and 110 lines with no price): the empty items from the
            # bordering provinces' books first, then the central list — each marked with where it came from
            self.fill_neighbours(auto=True)
            self.fill_central(auto=True)

    def fetch_prices(self, auto=False):
        """Latest average prices of the province from MOC Open Data."""
        from core import wanic_province as P
        prov = self.panel.data().get("province") or ""
        if not prov:
            QMessageBox.information(self, TITLE, "เลือกจังหวัดก่อน")
            return 0
        self.cover.setText(f"กำลังดึงราคาวัสดุจังหวัด{prov} จากกระทรวงพาณิชย์…")
        try:
            items, month, _url = self._fetch_in_background(prov)
        except P.FetchError as e:
            self._show_cover()
            text = (f"{e}\n\nบริการข้อมูลของกระทรวงพาณิชย์ไม่ตอบในขณะนี้ — ใช้ราคาจาก"
                    "เว็บ สนค. แทนได้:\n1) กด «🌐 เปิดเว็บราคาจังหวัด (สนค.)» "
                    f"แล้วเลือกจังหวัด{prov}\n2) กด «ดาวน์โหลดข้อมูล» เป็น Excel\n"
                    "3) กลับมากด «📥 นำเข้าราคาพาณิชย์จังหวัด» (หรือคัดลอกตารางจากเว็บ "
                    "แล้วกด «📋 วางตาราง»)\nโปรแกรมใช้เดือนที่อยู่ในไฟล์ให้เอง")
            if auto:
                # on its own (opening the BOQ, a province picked): a line on the panel, never a box each time
                self.panel.status.setText(f"{e} — ดึงราคาจังหวัด{prov}ไม่ได้ในขณะนี้ กด «ดึงราคาพาณิชย์» ภายหลังได้")
                self._fetch_failed = True
                return 0
            QMessageBox.warning(self, TITLE, text)
            return 0
        asked = self.month.text().strip()
        if month:
            self.month.setText(month)
        latest = month == asked
        origin = (f"กระทรวงพาณิชย์ จังหวัด{prov} ราคาเดือน {month}" +
                  ("" if latest else f" (เดือน {asked} ยังไม่ประกาศ — ใช้เดือน"
                   "ล่าสุดที่จังหวัดประกาศ)"))
        return self._apply_items(items, origin, quiet=auto)

    def _fetch_in_background(self, prov):
        """Run :func:`fetch_online` off the UI thread, with a cancellable
        progress box; the MOC server can take a minute or more."""
        import threading
        import time
        from PySide6.QtWidgets import QApplication, QProgressDialog
        from core import wanic_province as P
        from core import wanic_std2569 as S
        state = {"text": "เชื่อมต่อกระทรวงพาณิชย์ …", "done": False}
        keys = self._need_keys()
        need = dict((self.result or {}).get("need") or {})
        units = {k: need.get(k) or S.price_unit(k) for k in keys}
        target = P.parse_month(self.month.text()) or P.parse_month(
            P.last_month())

        def work():
            say = (lambda t: state.__setitem__("text", t))
            try:
                # สนค. (index.tpso.go.th): the province's whole list in one request; the older
                # MOC Open Data service when สนค. does not answer
                try:
                    state["result"] = P.fetch_tpso(prov, target, progress=say)
                except P.FetchError:
                    state["result"] = P.fetch_online(prov, keys=keys, units=units, target=target, progress=say)
            except Exception as e:                      # noqa: BLE001
                state["error"] = e
            state["done"] = True
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(0.3)
        if not state["done"]:
            box = QProgressDialog(state["text"], "ยกเลิก", 0, 0, self)
            box.setWindowTitle("ดึงราคาวัสดุ — กระทรวงพาณิชย์")
            box.setWindowModality(Qt.WindowModal)
            box.setMinimumDuration(0)
            box.show()
            t0 = time.monotonic()
            while not state["done"]:
                if box.wasCanceled():
                    box.close()
                    raise P.FetchError("ยกเลิกการดึงราคาแล้ว")
                box.setLabelText(f"{state['text']}  ({time.monotonic() - t0:.0f} วินาที)"
                                 "\nเซิร์ฟเวอร์กระทรวงพาณิชย์อาจตอบช้า กรุณารอสักครู่")
                QApplication.processEvents()
                th.join(0.1)
            box.close()
        err = state.get("error")
        if isinstance(err, P.FetchError):
            raise err
        if err is not None:
            raise P.FetchError(f"ดึงราคาไม่สำเร็จ — {err}")
        return state["result"]

    def _apply_items(self, items, origin, quiet=False):
        from core import wanic_province as P
        from core import wanic_quantities as Q
        if not items:
            QMessageBox.warning(self, TITLE, "ไม่พบแถวราคาในข้อมูล — ต้องมีชื่อวัสดุ "
                                "และราคาต่อหน่วยในแต่ละแถว")
            return 0
        d = self.panel.data()
        from core import wanic_std2569 as S
        keys = self._need_keys() + [k for k in (d.get("prices") or {})]
        need = dict((self.result or {}).get("need") or {})
        units = {k: need.get(k) or S.price_unit(k) for k in keys}
        got = P.match(items, keys, units)
        prices = dict(d.get("prices") or {})
        src = dict(d.get("price_src") or {})
        item = dict(d.get("price_item") or {})
        for k, (price, name) in got.items():
            prices[k] = price
            src[k] = "พาณิชย์"
            item[k] = name
        d["prices"], d["price_src"], d["price_item"] = prices, src, item
        d["price_month"] = self.month.text().strip()
        self.panel._write(d)
        prov = d.get("province") or ""
        if prov:
            P.save_book(prov, prices, d["price_month"], src=src, item=item)
            i = self.province.findData(prov)
            if i >= 0 and "✓" not in self.province.itemText(i):
                self.province.setItemText(i, f"{prov}  ✓")
        self.recompute()
        self._fill_prices()
        need = list(self.result.get("need") or {})
        n, missing = P.coverage(Q.prices_of(d), need)
        lines = [f"{origin}: อ่านได้ {len(items)} แถว จับคู่กับวัสดุในใบ BOQ ได้ "
                 f"{len(got)} รายการ", f"มีราคาครบ {n}/{len(need)} รายการที่แบบนี้ใช้"]
        if missing:
            lines.append("ยังขาด (กรอกเองในแท็บ «ฐานข้อมูลราคา»): " +
                         ", ".join(missing[:12]) +
                         (" …" if len(missing) > 12 else ""))
        if not prov:
            lines.append("ยังไม่ได้เลือกจังหวัด — ราคานี้ใช้กับงานนี้เท่านั้น "
                         "(เลือกจังหวัดก่อนเพื่อเก็บไว้ใช้ครั้งต่อไป)")
        if quiet:
            self.panel.status.setText(" · ".join(lines[:2]))
        else:
            QMessageBox.information(self, TITLE, "\n".join(lines))
        return len(got)

    def paste_prices(self):
        from PySide6.QtWidgets import QApplication
        from core import wanic_province as P
        text = QApplication.clipboard().text() if QApplication.clipboard() \
            else ""
        if not text.strip():
            QMessageBox.information(
                self, TITLE, "คลิปบอร์ดว่าง — เปิดหน้าราคาวัสดุก่อสร้างของจังหวัด "
                "เลือกตาราง แล้วกด Ctrl+C ก่อน")
            return 0
        rows = P.rows_from_text(text)
        month = P.detect_month(rows)
        if month:
            self.month.setText(month)
        return self._apply_items(P.parse_rows(rows), "ตารางที่วาง")

    def open_price_site(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from core import wanic_province as P
        prov = self.panel.data().get("province") or ""
        if not os.environ.get("WANIC_OFFLINE"):
            QDesktopServices.openUrl(QUrl(P.PRICE_SITE))
        self.panel.status.setText(
            f"เลือกจังหวัด{prov or '…'} บนเว็บ → «ดาวน์โหลดข้อมูล» เป็น Excel → "
            "กลับมากด «📥 นำเข้าราคาพาณิชย์จังหวัด»")

    # ---- tabs ---------------------------------------------------------------
    def _bill_tab(self):
        from PySide6.QtWidgets import QListWidget, QSplitter, QTreeWidget
        w = QWidget()
        outer = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("<b>จัดหมวดใบ BOQ</b>"))
        self.boq_by = QComboBox()
        self.boq_by.addItem("15 หมวดงาน (เตรียมพื้นที่ … งานอื่นๆ)", "cat15")
        self.boq_by.addItem("หมวดตามหลักเกณฑ์การถอดแบบ 2569", "rule")
        cur = (self.panel.data().get("boq_options") or {}).get("boq_by", "cat15")
        self.boq_by.setCurrentIndex(max(self.boq_by.findData(cur), 0))
        self.boq_by.currentIndexChanged.connect(
            lambda _i: _safe(self, self._set_boq_by))
        bar.addWidget(self.boq_by)
        bar.addStretch(1)
        outer.addLayout(bar)
        split = QSplitter(Qt.Horizontal)
        self.cats = QListWidget()
        self.cats.setMinimumWidth(230)
        self.cats.setMaximumWidth(300)
        self.cats.setToolTip("เลือกหมวดงานเพื่อดูเฉพาะหมวดนั้น — «ทั้งหมด» แสดงทุกหมวด")
        self.cats.currentRowChanged.connect(lambda _r: self._filter_cat())
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(self.cats, 1)
        add_x = QPushButton("➕ เพิ่มครุภัณฑ์/วัสดุ (หมวด 16–19)")
        add_x.setToolTip("ครุภัณฑ์จัดซื้อ (+VAT 7% ไม่คูณ F) · ครุภัณฑ์จัดจ้าง (คูณ F) · "
                         "วัสดุ และวัสดุคงทน (ไม่คูณ F) — รายการที่ไม่คูณ F แสดงใน ปร.4 "
                         "ข้อ 2 ค่าครุภัณฑ์จัดซื้อ")
        add_x.clicked.connect(lambda _=False: _safe(self, self.add_extra))
        del_x = QPushButton("🗑 ลบรายการหมวด 16–19 ที่เลือก")
        del_x.clicked.connect(lambda _=False: _safe(self, self.remove_extra))
        lv.addWidget(add_x)
        lv.addWidget(del_x)
        split.addWidget(left)
        right = QWidget()
        v = QVBoxLayout(right)
        v.setContentsMargins(0, 0, 0, 0)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        outer.addWidget(split, 1)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(self.COLS))
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setAlternatingRowColors(True)
        widths = [52, 330, 90, 56, 90, 56, 90, 100, 90, 100, 110, 420]
        for i, px in enumerate(widths):
            self.tree.setColumnWidth(i, px)
        self.tree.itemDoubleClicked.connect(lambda it, _c: _safe(self, lambda: self.goto_price(it)))
        # ตัวตรวจราคา: the lines already priced hidden — only what is left to price
        from PySide6.QtWidgets import QCheckBox as _QCB
        self.only_missing = _QCB("แสดงเฉพาะรายการที่ยังไม่มีราคา (ซ่อนรายการที่มีราคาแล้ว)")
        self.only_missing.toggled.connect(lambda _on: self._filter_missing())
        v.addWidget(self.only_missing)
        v.addWidget(self.tree, 1)
        self.total = QLabel()
        self.total.setWordWrap(True)
        v.addWidget(self.total)
        self.tabs.addTab(w, "ใบ BOQ")

    def _price_tab(self):
        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem
        from core import wanic_std2569 as S
        w = QWidget()
        v = QVBoxLayout(w)
        note = QLabel("ราคาวัสดุ: ใช้ราคาจากสำนักงานพาณิชย์จังหวัด (ราคาไม่รวม VAT) · "
                      "ค่าแรง: บัญชีค่าแรงงาน ว480 ลงวันที่ 26 มิ.ย. 2569 (แก้ได้) · "
                      "ค่าวัสดุมวลรวมคิดจากสูตรต่อหน่วยในหลักเกณฑ์ (เผื่อเสียหายแล้ว)")
        note.setWordWrap(True)
        v.addWidget(note)
        h = QHBoxLayout()
        self.prices = QTableWidget(0, 5)
        self.prices.setHorizontalHeaderLabels(["วัสดุ (รายการที่ใช้ในแบบนี้อยู่บน)", "หน่วย",
                                               "ราคา/หน่วย (บาท)", "ที่มา",
                                               "แหล่งราคาท้องตลาด / หมายเหตุ"])
        self.prices.setColumnWidth(0, 330)
        self.prices.setColumnWidth(3, 150)
        self.prices.setColumnWidth(4, 220)
        self.labour = QTableWidget(0, 4)
        self.labour.setHorizontalHeaderLabels(["ข้อ ว480", "รายการ", "หน่วย",
                                               "ค่าแรง/หน่วย (บาท)"])
        self.labour.setColumnWidth(1, 300)
        h.addWidget(self.prices, 1)
        h.addWidget(self.labour, 1)
        v.addLayout(h, 1)
        row = QHBoxLayout()
        for text, fn in (("🔎 หาราคาท้องตลาด (แถวที่เลือก)", self.search_market),
                         ("ราคาตัวอย่าง (ทดลองใช้)", self.sample_prices),
                         ("ล้างราคาวัสดุ", self.clear_prices),
                         ("ค่าแรงตาม ว480", self.reset_labour),
                         ("ส่งออกราคา CSV…", self.export_prices),
                         ("🖨 พิมพ์ ปร.4 เฉพาะที่ยังไม่มีราคา…", self.print_missing),
                         ("💾 บันทึกราคาและคำนวณใหม่", self.save_prices)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: _safe(self, f))
            row.addWidget(b)
        v.addLayout(row)
        self.tabs.addTab(w, "ฐานข้อมูลราคา")
        self._QTI = QTableWidgetItem
        self._S = S
        self._fill_prices()

    def _w480_tab(self):
        """The whole ว480 list (1,465 rows), searchable — to look a labour
        rate up for an item the bill does not make by itself."""
        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem
        from core import wanic_w480 as W
        w = QWidget()
        v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(QLabel("<b>บัญชีค่าแรงงาน ว480 (26 มิ.ย. 2569) ครบทั้งบัญชี</b> — ค้นหา:"))
        self.w480_q = QLineEdit()
        self.w480_q.setPlaceholderText("เช่น ฉาบปูน ภายนอก · มวลเบา 0.10 · 2.4.6 · PVC")
        self.w480_q.textChanged.connect(lambda _t: self._fill_w480())
        top.addWidget(self.w480_q, 1)
        v.addLayout(top)
        self.w480 = QTableWidget(0, 6)
        self.w480.setHorizontalHeaderLabels(["ลำดับที่", "รายการ", "ขนาด/ชนิด", "หน่วย",
                                             "ค่าแรง/หน่วย (บาท)", "หมายเหตุ/เงื่อนไข"])
        for i, px in enumerate((70, 300, 280, 60, 110, 330)):
            self.w480.setColumnWidth(i, px)
        self.w480.setEditTriggers(QTableWidget.NoEditTriggers)
        v.addWidget(self.w480, 1)
        foot = QLabel(f"{W.SOURCE} · ค่าแรงที่ไม่มีในบัญชีคิดร้อยละ "
                      f"{W.UNLISTED[0] * 100:.0f}–{W.UNLISTED[1] * 100:.0f} ของค่าวัสดุ")
        foot.setWordWrap(True)
        v.addWidget(foot)
        self._W, self._QTI_ = W, QTableWidgetItem
        self.tabs.addTab(w, "ค่าแรง ว480 (ทั้งบัญชี)")
        self._fill_w480()

    def _fill_w480(self):
        W, QTI = self._W, self._QTI_
        q = self.w480_q.text().strip()
        rows = W.search(q, limit=2000) if q else list(W.ROWS)
        self.w480.setRowCount(len(rows))
        for r, row in enumerate(rows):
            code, item, spec, unit, rate, note, page = row
            for c, text in enumerate((code, item, spec, unit, f"{rate:,.2f}", note)):
                it = QTI(text)
                if c == 4:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                it.setToolTip(f"{W.label(row)}\nหน้า {page}")
                self.w480.setItem(r, c, it)

    def _fill_prices(self):
        from core import wanic_quantities as Q
        S, QTI = self._S, self._QTI
        d = self.panel.data()
        prices = Q.prices_of(d)
        src = d.get("price_src") or {}
        where_note = d.get("price_note") or {}
        prov = d.get("province") or ""
        need = dict(getattr(self, "result", {}).get("need") or {})
        keys = list(need) + [k for k, _u in S.PRICE_KEYS if k not in need]
        keys += sorted(k for k in prices if k not in keys)
        self._units = {k: need.get(k) or S.price_unit(k) for k in keys}
        self._shown = {}
        self.prices.setRowCount(len(keys))
        warn = ORANGE_BG
        for r, k in enumerate(keys):
            v = float(prices.get(k) or 0)
            self._shown[k] = v
            where = src.get(k, "ท้องตลาด") if v > 0 else (
                f"ไม่พบราคาที่จ.{prov}ประกาศ" if prov else "— ไม่มีราคา")
            if where == "พาณิชย์":
                where = f"พาณิชย์จ.{prov}" if prov else "ไฟล์พาณิชย์"
            elif where == "ส่วนกลาง":
                where = "ราคาส่วนกลาง (กรุงเทพฯ)"
            elif where == "ข้างเคียง":
                nb_ = str((d.get("price_item") or {}).get(k, "")).split(":")[0]
                where = f"{nb_} (ข้างเคียง)" if nb_ else "จังหวัดข้างเคียง"
            elif where == "ร้านค้า":
                where = "ร้านค้า: " + str((d.get("price_note") or {}).get(k, ""))[:60]
            elif where == "จังหวัดอื่น":
                nb_ = str((d.get("price_item") or {}).get(k, "")).split(":")[0]
                where = f"{nb_} (จังหวัดอื่น ใกล้ที่สุดที่มี)" if nb_ else "จังหวัดอื่น"
            elif where == "กรอกเอง":
                where = "ท้องตลาด"
            elif where == "สพฐ.":
                where = "บัญชี สพฐ. (งานของ สพฐ.)"
            a, b, c = QTI(k), QTI(self._units.get(k, "")), QTI(where)
            for it in (a, b, c):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.prices.setItem(r, 0, a)
            self.prices.setItem(r, 1, b)
            self.prices.setItem(r, 2, QTI(f"{v:g}"))
            if (d.get("price_item") or {}).get(k):
                c.setToolTip(d["price_item"][k])
            self.prices.setItem(r, 3, c)
            self.prices.setItem(r, 4, QTI(where_note.get(k, "")))
            if v <= 0 and k in need:
                for col in range(5):
                    self.prices.item(r, col).setBackground(warn)
                    self.prices.item(r, col).setForeground(ORANGE_INK)
        labour = Q.labour_of(d)
        codes = list(S.LABOUR)
        # the lines with no ว480 code: their own labour rows (typed in here)
        own = {}
        for ln in (getattr(self, "result", None) or {}).get("lines") or []:
            k_ = ln.get("lab_code") or ""
            if k_.startswith(Q.OWN_LAB) and k_ not in own:
                own[k_] = ln.get("unit", "")
                labour.setdefault(k_, 0.0)
        codes += list(own)
        self.labour.setRowCount(len(codes))
        for r, c in enumerate(codes):
            if c in own:
                desc, unit, cond = c[len(Q.OWN_LAB):], own[c], "ไม่มีในบัญชี ว480 — กรอกค่าแรงเอง"
                obec_it = (d.get("labour_src") or {}).get(c) if d.get("obec") else ""
                if obec_it and labour.get(c):
                    cond = f"ไม่มีในบัญชี ว480 — ใช้ค่าแรง สพฐ. {obec_it}"
            else:
                desc, unit, _rate, cond = S.LABOUR[c]
            cells = [c, f"{desc} ({cond})", unit]
            for col, text in enumerate(cells):
                it = QTI(text)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.labour.setItem(r, col, it)
            self.labour.setItem(r, 3, QTI(f"{labour[c]:g}"))
            if not float(labour[c] or 0):
                for col in range(4):
                    self.labour.item(r, col).setBackground(ORANGE_BG)
                    self.labour.item(r, col).setForeground(ORANGE_INK)

    def _option_tab(self):
        from core import wanic_quantities as Q
        from core import wanic_recipes2569 as RC
        w = QWidget()
        f = QFormLayout(w)
        o = Q.options_of(self.panel.data())
        self.opt = {}
        for key, th in (("finishes", "คิดงานปูพื้นและฝ้าเพดาน"),
                        ("paint", "คิดงานทาสีผนัง"),
                        ("ready_mix", "คอนกรีตผสมเสร็จ (ไม่ติ๊ก = ผสมเองตามสูตร ค.3)")):
            c = QCheckBox(th)
            c.setChecked(bool(o[key]))
            self.opt[key] = c
            f.addRow(c)
        roof_note = QLabel("วัสดุมุงหลังคา เลือกที่กลุ่ม «หลังคา» ในแท็บออกแบบอาคาร")
        roof_note.setStyleSheet("color: palette(mid);")
        f.addRow(roof_note)
        self.recipe = {}
        for key, prefix, th in (("plaster_recipe", "7.", "ฉาบปูน (สูตรวัสดุ)"),
                                ("floor_recipe", "9.", "พื้นผิว (สูตรวัสดุ)")):
            c = QComboBox()
            for rc in RC.RECIPES:
                if rc["code"].startswith(prefix) and rc["items"]:
                    c.addItem(f"{rc['code']} {rc['name'][:70]}", rc["code"])
            c.setCurrentIndex(max(c.findData(o[key]), 0))
            self.recipe[key] = c
            f.addRow(th, c)
        self.sand = {}
        for key, th in (("slab_sand", "ทรายรองใต้พื้นวางบนดิน หนา (ม.)"),
                        ("gb_sand", "ทรายรองใต้คานคอดิน หนา (ม.)")):
            sp = _spin(0.0, 0.5, float(o[key]), 0.01)
            self.sand[key] = sp
            f.addRow(th, sp)
        # ตัวเลือกจากตารางถอดแบบของ อ.โสภณ (owner 27 Dec «นำไปปรับใช้ 100 เปอร์เซ็น»)
        for key, th in (("col_lap", "คิดระยะต่อทาบเหล็กยืนเสาทุกชั้น (ไม่ติ๊ก = รวมในเผื่อเหล็กตามหลักเกณฑ์)"),
                        ("ground_plastic", "แผ่นพลาสติกรองใต้พื้นวางบนดิน"),
                        ("skim_coat", "ฉาบผิวบาง (Skim Coat) ทับผิวฉาบภายในทั้งหมด"),
                        ("chicken_wire", "ตะแกรงกรงไก่ที่รอยต่อผนังก่อกับเสา-คาน (กันร้าว)")):
            c = QCheckBox(th)
            c.setChecked(bool(o.get(key)))
            self.opt[key] = c
            f.addRow(c)
        for key, lo, hi, step, th in (("dig_offset", 0.0, 1.0, 0.05,
                                       "ระยะเผื่อขุดด้านข้างฐานราก (ม.) — 0 = ตามหลักเกณฑ์ (เผื่อ 30% / 0.50 ม.)"),
                                      ("pile_test_pct", 0.0, 100.0, 5.0,
                                       "ทดสอบความสมบูรณ์เสาเข็ม (% ของจำนวนเข็ม) — 0 = ไม่คิด")):
            sp = _spin(lo, hi, float(o.get(key) or 0.0), step)
            self.sand[key] = sp
            f.addRow(th, sp)
        self.wallpaper = QLineEdit(str(o.get("wallpaper_rooms") or ""))
        self.wallpaper.setPlaceholderText("เช่น ห้องนอน, ห้องนั่งเล่น (ว่าง = ไม่มีวอลเปเปอร์)")
        f.addRow("ติดวอลเปเปอร์ในห้อง (ชื่อห้องขึ้นต้นด้วย)", self.wallpaper)
        # เฟอร์นิเจอร์ → หมวด 16 ครุภัณฑ์ (owner, 27 Nov): no Factor F, VAT 7 %, labour ≤ 30 %
        self.furn = QCheckBox("คิดเฟอร์นิเจอร์ในโมเดลเป็นครุภัณฑ์ (หมวด 16 — ไม่คูณ Factor F · บวกภาษี 7 %)")
        self.furn.setChecked(bool(o.get("furniture", True)))
        f.addRow(self.furn)
        self.furn_pct = _spin(0.0, 30.0, float(o.get("furn_lab_pct", 30.0)), 1.0)
        self.furn_pct.setSuffix(" %")
        self.furn_pct.setToolTip("ค่าแรงติดตั้ง/ขนส่งเฟอร์นิเจอร์ คิดเป็นร้อยละของค่าวัสดุที่ซื้อ — ไม่เกิน 30 %")
        f.addRow("ค่าแรงเฟอร์นิเจอร์ (% ของค่าวัสดุ ไม่เกิน 30)", self.furn_pct)
        b = QPushButton("💾 บันทึกตัวเลือกและคำนวณใหม่")
        b.clicked.connect(lambda _=False: _safe(self, self.save_options))
        f.addRow(b)
        src = QLabel("ที่มา: หลักเกณฑ์การคำนวณราคากลางงานก่อสร้าง พ.ศ. 2569 ส่วนที่ 4 "
                     "(การคำนวณปริมาณงาน การเผื่อ) และวัสดุมวลรวมของงานก่อสร้างอาคาร "
                     f"({len(RC.RECIPES)} สูตร แยกข้อความอัตโนมัติ — ตรวจทานกับเล่มก่อนใช้งานจริง)")
        src.setWordWrap(True)
        src.setStyleSheet("color: palette(mid);")
        f.addRow(src)
        self.tabs.addTab(w, "ตัวเลือก")

    # ---- data ---------------------------------------------------------------
    def add_extra(self, item=None):
        """A line of หมวด 16–19 (ครุภัณฑ์จัดซื้อ/จัดจ้าง วัสดุ วัสดุคงทน),
        typed in: what, how many, the unit, its price and installation."""
        from core import wanic_categories as CG
        if item is None:
            dlg = QDialog(self)
            dlg.setWindowTitle("เพิ่มครุภัณฑ์ / วัสดุ")
            f = QFormLayout(dlg)
            cat = QComboBox()
            for no in CG.EXTRA:
                cat.addItem(f"{no}. {CG.NAME[no]} — {CG.CATEGORIES[no - 1][3]}", no)
            desc = QLineEdit()
            qty = QDoubleSpinBox()
            qty.setRange(0, 1e6)
            qty.setDecimals(2)
            qty.setValue(1.0)
            unit = QLineEdit("ชุด")
            mat = QDoubleSpinBox()
            mat.setRange(0, 1e9)
            mat.setDecimals(2)
            lab = QDoubleSpinBox()
            lab.setRange(0, 1e9)
            lab.setDecimals(2)
            f.addRow("หมวด", cat)
            f.addRow("รายการ", desc)
            f.addRow("จำนวน", qty)
            f.addRow("หน่วย", unit)
            f.addRow("ราคา/หน่วย (บาท)", mat)
            f.addRow("ค่าติดตั้ง/หน่วย (บาท)", lab)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            f.addRow(bb)
            if dlg.exec() != QDialog.Accepted or not desc.text().strip():
                return
            item = {"cat": cat.currentData(), "desc": desc.text().strip(),
                    "qty": qty.value(), "unit": unit.text().strip() or "ชุด",
                    "mat": mat.value(), "lab": lab.value()}
        import uuid
        d = self.panel.data()
        items = list(d.get("extra_items") or [])
        items.append(dict(item, id=item.get("id") or uuid.uuid4().hex[:8]))
        d["extra_items"] = items
        self.panel._write(d)
        self.recompute()

    def remove_extra(self):
        it = self.tree.currentItem()
        xid = it.data(0, Qt.UserRole) if it is not None else None
        if not xid:
            QMessageBox.information(self, TITLE, "เลือกรายการของหมวด 16–19 ในตารางก่อน "
                                    "(รายการที่ถอดจากโมเดลลบไม่ได้)")
            return
        d = self.panel.data()
        d["extra_items"] = [x for x in (d.get("extra_items") or []) if x.get("id") != xid]
        self.panel._write(d)
        self.recompute()

    def _set_boq_by(self):
        d = self.panel.data()
        o = dict(d.get("boq_options") or {})
        o["boq_by"] = self.boq_by.currentData()
        d["boq_options"] = o
        self.panel._write(d)
        self.recompute()

    def _fill_cats(self):
        from PySide6.QtWidgets import QListWidgetItem
        from core import wanic_categories as CG
        row = max(self.cats.currentRow(), 0)
        self.cats.blockSignals(True)
        self.cats.clear()
        lines = self.result.get("lines") or []
        tot = sum(ln["total"] for ln in lines)
        it = QListWidgetItem(f"📋 ทั้งหมด  ·  {tot:,.0f} บาท")
        it.setData(Qt.UserRole, None)
        self.cats.addItem(it)
        if self.boq_by.currentData() == "cat15":
            for no, name, icon, ex in CG.CATEGORIES:
                rows = [ln for ln in lines if ln.get("cat") == no]
                t = sum(ln["total"] for ln in rows)
                it = QListWidgetItem(f"{icon} {no}. {name}" +
                                     (f"  ·  {t:,.0f}" if rows else "  ·  —"))
                it.setData(Qt.UserRole, CG.title(no))
                it.setToolTip(f"{name}: {ex}\n{len(rows)} รายการ · {t:,.2f} บาท")
                if not rows:
                    it.setForeground(QColor("#99A"))
                self.cats.addItem(it)
        else:
            for _k, th, rows in self.result["groups"]:
                t = sum(ln["total"] for ln in rows)
                it = QListWidgetItem(f"{th}  ·  {t:,.0f}")
                it.setData(Qt.UserRole, th)
                self.cats.addItem(it)
        self.cats.setCurrentRow(min(row, self.cats.count() - 1))
        self.cats.blockSignals(False)
        self._filter_cat()

    def goto_price(self, it):
        """An orange row of the bill: to its price (material) or its rate
        (labour) in «ฐานข้อมูลราคา», ready to be typed in."""
        key = it.data(1, Qt.UserRole) if it is not None else None
        if not key:
            return
        what = it.data(2, Qt.UserRole) or "mat"
        self.tabs.setCurrentIndex(1)
        table = self.labour if what == "lab" else self.prices
        for r in range(table.rowCount()):
            cell = table.item(r, 0)
            if cell is not None and cell.text() == key:
                col = 3 if what == "lab" else 2
                table.setCurrentCell(r, col)
                table.scrollToItem(table.item(r, col))
                table.editItem(table.item(r, col))
                return

    def missing_text(self) -> str:
        """What still blocks the export, in words ('' when nothing does)."""
        from core import wanic_quantities as Q
        d = self.panel.data()
        if not d.get("province"):
            return "ยังไม่ได้เลือกจังหวัดที่ก่อสร้าง — ราคาทุกรายการยังเป็น 0"
        miss = Q.missing_lines(self.result)
        if not miss:
            return ""
        names = ", ".join(ln["desc"][:40] for ln in miss[:8])
        return (f"ยังไม่มีราคา {len(miss)} รายการ (แถวสีส้ม) เช่น {names}"
                + (" …" if len(miss) > 8 else ""))

    def _ready_to_export(self) -> bool:
        """ราคายังไม่ครบ (owner 20 Dec «ปลดล็อคการส่งออก ปร.1-4 … ให้ทำเครื่องหมายรายการที่ยังไม่มีราคา»): told
        why, then the choice — export now with every unpriced line marked «ยังไม่มีราคา» in its remark (and
        the ปร.4 of the items to price), or go to the first orange row."""
        self.recompute()
        why = self.missing_text()
        if not why:
            return True
        # owner 25 Dec «แม้ว่าจะมีค่าวัสดุค่าแรงไม่ครบให้ส่งออก … เพื่อให้ผู้ใช้ไปตรวจสอบ»: no question — exported,
        # every unpriced line marked «ยังไม่มีราคา» in its remark; the status line says what is still missing
        self.panel.status.setText("ส่งออกแล้ว — " + why + " · รายการเหล่านี้มีหมายเหตุ «ยังไม่มีราคา» ให้ตรวจสอบ")
        return True

    def fill_neighbours(self, auto=False, fetch=False):
        """ง4: the materials the province's commerce office has no price of, from the
        provinces bordering it — only the empty items, each with its province in the note
        (the neighbour's saved book, or fetched online when there is none)."""
        from core import wanic_province as P
        d = self.panel.data()
        prov = d.get("province") or ""
        if not prov:
            if not auto:
                QMessageBox.information(self, TITLE, "เลือกจังหวัดที่ก่อสร้างก่อน")
            return 0
        from core import wanic_std2569 as S
        keys = self._need_keys()
        need = dict((self.result or {}).get("need") or {})
        prices = dict(d.get("prices") or {})
        src = dict(d.get("price_src") or {})
        item = dict(d.get("price_item") or {})
        n, used = 0, []
        for nb in P.neighbours(prov):
            if all(float(prices.get(k) or 0) for k in keys):
                break
            book = P.load_book(nb)
            if book is None and (not auto or fetch) and not os.environ.get("WANIC_OFFLINE"):
                try:
                    items, month, _u = self._fetch_in_background(nb)
                    got = P.match(items, keys, {k: need.get(k) or S.price_unit(k) for k in keys})
                    book = {"prices": {k: v for k, (v, _nm) in got.items()}, "month": month,
                            "item": {k: nm for k, (_v, nm) in got.items()}}
                    P.save_book(nb, book["prices"], month, item=book["item"])
                except P.FetchError:
                    book = None
            if not book:
                continue
            took = 0
            for k, v in (book.get("prices") or {}).items():
                if float(v or 0) > 0 and not float(prices.get(k) or 0):
                    prices[k] = float(v)
                    src[k] = "ข้างเคียง"
                    nm = (book.get("item") or {}).get(k, "")
                    item[k] = f"จ.{nb}" + (f": {nm}" if nm else "")
                    took += 1
            if took:
                used.append(f"{nb} {took}")
                n += took
        if n:
            d["prices"], d["price_src"], d["price_item"] = prices, src, item
            self.panel._write(d)
            self.recompute()
            self._fill_prices()
        more = 0
        if not auto and not os.environ.get("WANIC_OFFLINE") and \
                any(not float(prices.get(k) or 0) for k in keys):
            # owner 31 Dec «ใช้จังหวัดข้างเคียง»: what the saved books lack, from สนค.'s newest lists — the
            # province's own, then the bordering provinces' lowest (หลักเกณฑ์ราคากลาง 2569 ข้อ 9.3.2), then
            # further away as a reference marked for a price survey (ข้อ 9.3.3)
            more = self.search_missing(auto=True) or 0
        if not auto:
            self.panel.status.setText(
                (f"เติมราคาจังหวัดข้างเคียง {n} รายการ ({', '.join(used)})" if n else "สมุดราคาจังหวัดข้างเคียงไม่มีรายการที่ขาด")
                + (f" · ค้นจาก สนค. เพิ่ม {more} รายการ (จังหวัดเดียวกันเดือนล่าสุด → ข้างเคียงต่ำสุด ข้อ 9.3.2 → "
                   "จังหวัดอื่นเป็นราคาอ้างอิง ข้อ 9.3.3)" if more else "")
                + " — เฉพาะช่องที่ว่าง หมายเหตุบอกจังหวัดและเดือน")
        return n + more

    def search_missing(self, auto=False):
        """เจ้าของ 22 ธ.ค. «หาไม่มีในราคาพาณิชย์จังหวัด ให้โปรแกรมหาราคาวัสดุในจังหวัดมาใส่ได้เลย โดยแจ้ง
        แหล่งที่มา»: every empty material from สนค.'s lists — the province, its neighbours, its region,
        ส่วนกลาง — each price with its province and month in the note; nothing is guessed."""
        import threading
        import time
        from PySide6.QtWidgets import QApplication, QProgressDialog
        from core import wanic_province as P
        from core import wanic_quantities as Q
        from core import wanic_std2569 as S
        d = self.panel.data()
        prov = d.get("province") or ""
        if not prov:
            if not auto:
                QMessageBox.information(self, TITLE, "เลือกจังหวัดที่ก่อสร้างก่อน")
            return 0
        keys = self._need_keys()
        need = dict((self.result or {}).get("need") or {})
        units = {k: need.get(k) or S.price_unit(k) for k in keys}
        have = Q.prices_of(d)
        target = P.parse_month(self.month.text()) or P.parse_month(P.last_month())
        state = {"text": "เชื่อมต่อ สนค. กระทรวงพาณิชย์ …", "done": False}

        def work():
            try:
                state["result"] = P.search_missing(prov, keys, units, have, target,
                                                   progress=lambda t: state.__setitem__("text", t))
            except Exception as e:                      # noqa: BLE001
                state["error"] = e
            state["done"] = True
        th = threading.Thread(target=work, daemon=True)
        th.start()
        th.join(0.3)
        if not state["done"]:
            box = QProgressDialog(state["text"], "ยกเลิก", 0, 0, self)
            box.setWindowTitle("ค้นหาราคาวัสดุที่ขาด — สนค. กระทรวงพาณิชย์")
            box.setWindowModality(Qt.WindowModal)
            box.setMinimumDuration(0)
            box.show()
            t0 = time.monotonic()
            while not state["done"]:
                if box.wasCanceled():
                    box.close()
                    self.panel.status.setText("ยกเลิกการค้นหาราคาแล้ว")
                    return 0
                box.setLabelText(f"{state['text']}  ({time.monotonic() - t0:.0f} วินาที)")
                QApplication.processEvents()
                th.join(0.1)
            box.close()
        if state.get("error") is not None:
            if not auto:
                QMessageBox.warning(self, TITLE, f"ค้นหาราคาไม่สำเร็จ — {state['error']}")
            return 0
        got = state.get("result") or {}
        d = self.panel.data()
        prices = dict(d.get("prices") or {})
        src = dict(d.get("price_src") or {})
        item = dict(d.get("price_item") or {})
        by: dict = {}
        for k, (price, name, where, how, p_) in got.items():
            if float(prices.get(k) or 0) > 0:
                continue
            prices[k] = price
            src[k] = how
            item[k] = (f"จ.{p_}: {name} — {where}" if how in ("ข้างเคียง", "จังหวัดอื่น") else f"{name} — {where}")
            by[where] = by.get(where, 0) + 1
        if by:
            d["prices"], d["price_src"], d["price_item"] = prices, src, item
            self.panel._write(d)
            self.recompute()
            self._fill_prices()
        n = sum(by.values())
        lines = [f"ค้นพบราคา {n} รายการ จากราคาวัสดุก่อสร้าง สนค. กระทรวงพาณิชย์ (index.tpso.go.th):"]
        lines += [f"  • {w}: {c} รายการ" for w, c in sorted(by.items(), key=lambda x: -x[1])]
        lines.append(self.missing_text() or "ราคาครบทุกรายการแล้ว")
        msg = "\n".join(lines)
        self.panel.status.setText(lines[0] + " " + " · ".join(x.strip() for x in lines[1:4]))
        if not auto:
            QMessageBox.information(self, TITLE, msg)
        return n

    def fill_central(self, auto=False, fetch=False):
        """ราคาส่วนกลาง (กรุงเทพมหานคร) for the materials the province's
        commerce office has no price of — as the central price list stands in
        when a province does not publish one; what is still missing stays
        orange for a local survey."""
        from core import wanic_province as P
        d = self.panel.data()
        if not d.get("province"):
            if not auto:
                QMessageBox.information(self, TITLE, "เลือกจังหวัดที่ก่อสร้างก่อน")
            return 0
        central = "กรุงเทพมหานคร"
        book = P.load_book(central)
        if book is None and (not auto or fetch) and not os.environ.get("WANIC_OFFLINE"):
            try:
                items, month, _u = self._fetch_in_background(central)
            except P.FetchError as e:
                if not auto:
                    QMessageBox.warning(self, TITLE, f"ดึงราคาส่วนกลางไม่ได้: {e}")
                return 0
            from core import wanic_std2569 as S
            keys = self._need_keys()
            need = dict((self.result or {}).get("need") or {})
            got = P.match(items, keys, {k: need.get(k) or S.price_unit(k) for k in keys})
            book = {"prices": {k: v for k, (v, _n) in got.items()}, "month": month}
            P.save_book(central, book["prices"], month)
        if not book:
            return 0
        prices = dict(d.get("prices") or {})
        src = dict(d.get("price_src") or {})
        n = 0
        for k, v in (book.get("prices") or {}).items():
            if float(v or 0) > 0 and not float(prices.get(k) or 0):
                prices[k] = float(v)
                src[k] = "ส่วนกลาง"
                n += 1
        if n:
            d["prices"], d["price_src"] = prices, src
            self.panel._write(d)
            self.recompute()
            self._fill_prices()
        msg = (f"เติมราคาส่วนกลาง (กรุงเทพมหานคร) {n} รายการที่จังหวัดไม่มี — "
               + (self.missing_text() or "ราคาครบทุกรายการแล้ว"))
        self.panel.status.setText(msg)
        if not auto:
            QMessageBox.information(self, TITLE, msg)
        return n

    def _filter_cat(self):
        it = self.cats.currentItem()
        want = it.data(Qt.UserRole) if it is not None else None
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            top.setHidden(bool(want) and top.text(1) != want)

    def _scoped(self, d):
        """The job, or one building of it (``self.bldg``)."""
        if getattr(self, "bldg", -1) < 0:
            return d
        from core import wanic_quantities as Q
        parts = Q.boq_parts(d)
        return parts[self.bldg][1] if self.bldg < len(parts) else d

    def _pick_building(self):
        self.bldg = int(self.bldg_box.currentData())
        self.recompute()
        if self.bldg >= 0:
            self.result.setdefault("notes", []).insert(
                0, f"BOQ ของ{self.parts_labels[self.bldg]} เท่านั้น (BOQ แยกรายอาคาร) — งานส่วนกลางของโครงการ "
                   "(ครุภัณฑ์ที่กรอกเพิ่ม วัตถุคัดลอก) อยู่กับอาคารแรก")

    def recompute(self):
        from PySide6.QtWidgets import QTreeWidgetItem
        from core import wanic_obec as O
        from core import wanic_quantities as Q
        self.panel.sync_copies()
        d = self.panel.data()
        self.result = Q.priced(self.panel.boq_data(self._scoped(d)))
        if d.get("obec") and d.get("province"):
            st = O.load_store()
            got = O.fill(d, self.result, st.get("items") or [])
            if got["mat"] or got["lab"]:            # only the empty items
                self.panel._write(d)
                self.result = Q.priced(self.panel.boq_data(self._scoped(d)))
                if hasattr(self, "labour"):
                    self._fill_prices()
        self.tree.clear()
        bold = QFont(self.font())
        bold.setBold(True)
        for gi, (_k, th, rows) in enumerate(self.result["groups"], 1):
            top = QTreeWidgetItem([str(gi), th])
            for c in range(2):
                top.setFont(c, bold)
            tm = sum(r["mat_total"] for r in rows)
            tl = sum(r["lab_total"] for r in rows)
            top.setText(7, f"{tm:,.2f}")
            top.setText(9, f"{tl:,.2f}")
            top.setText(10, f"{tm + tl:,.2f}")
            top.setFont(10, bold)
            self.tree.addTopLevelItem(top)
            for li, ln in enumerate(rows, 1):
                it = QTreeWidgetItem([
                    f"{gi}.{li}", ln["desc"], f"{ln['net']:,.3f}",
                    f"{ln['waste']:g}" if ln["waste"] else "",
                    f"{ln['qty']:,.2f}", ln["unit"], f"{ln['mat']:,.2f}",
                    f"{ln['mat_total']:,.2f}", f"{ln['lab']:,.2f}",
                    f"{ln['lab_total']:,.2f}", f"{ln['total']:,.2f}",
                    ln["ref"] + (f" · {ln['note']}" if ln["note"] else "")])
                tip = f"{ln['basis']}\n{ln['ref']}" + (
                    f"\n{ln['note']}" if ln["note"] else "")
                for c in range(len(self.COLS)):
                    it.setToolTip(c, tip)
                    if 2 <= c <= 10 and c != 5:
                        it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
                if ln.get("extra_id"):
                    it.setData(0, Qt.UserRole, ln["extra_id"])
                if ln["note"]:
                    it.setForeground(1, QColor("#B26A00"))
                if ln.get("missing"):                       # ยังไม่มีราคา: orange, to be filled in
                    for c in range(len(self.COLS)):
                        it.setBackground(c, ORANGE_BG)
                        it.setForeground(c, ORANGE_INK)
                    lack = " และ ".join(ln["missing"])
                    it.setToolTip(1, f"ยังไม่มี{lack} — ดับเบิลคลิกเพื่อกรอกราคา\n{tip}")
                    it.setData(1, Qt.UserRole, ln.get("mat_key") or ln.get("lab_code") or "")
                    it.setData(2, Qt.UserRole, "lab" if ln["missing"] == ["ค่าแรง"] else "mat")
                top.addChild(it)
            top.setExpanded(True)
        self._filter_missing()
        t = self.result["totals"]
        notes = " · ".join(self.result["notes"])
        if hasattr(self, "cover"):
            self._show_cover()
        ref = self.result.get("price_ref") or ""
        self.total.setText(
            (f"<span style='color:#2E7D4F'>{ref}</span><br>" if ref else "") +
            f"ค่างานต้นทุน {t.get('work', t['total']):,.2f} บาท × Factor F "
            f"{t.get('F', 1.0):.4f} = {t.get('after_f', t['total']):,.2f}"
            + (f" + ครุภัณฑ์จัดซื้อ/วัสดุ (ไม่คูณ F) {t['no_f']:,.2f}" if t.get("no_f") else "")
            + f" — <b>รวมทั้งสิ้น {t.get('with_f', t['total']):,.2f} บาท (รวม Factor F แล้ว)</b><br>"
            f"<span style='color:#B26A00'>{notes}</span>")
        if hasattr(self, "cats"):
            self._fill_cats()

    def _write(self, key, value):
        d = self.panel.data()
        d[key] = value
        self.panel._write(d)

    def save_prices(self):
        prices, labour = {}, {}
        for r in range(self.prices.rowCount()):
            k = self.prices.item(r, 0).text()
            try:
                prices[k] = float(self.prices.item(r, 2).text().replace(",", ""))
            except (ValueError, AttributeError):
                prices[k] = 0.0
        S = self._S
        for r in range(self.labour.rowCount()):
            c = self.labour.item(r, 0).text()
            try:
                v = float(self.labour.item(r, 3).text().replace(",", ""))
            except (ValueError, AttributeError):
                continue
            base = float(S.LABOUR[c][2]) if c in S.LABOUR else 0.0
            if abs(v - base) > 1e-9:
                labour[c] = v
        d = self.panel.data()
        src = dict(d.get("price_src") or {})
        shown = getattr(self, "_shown", {})
        for k, v in prices.items():
            if abs(v - float(shown.get(k, 0) or 0)) > 1e-9:
                src[k] = "ท้องตลาด"
        notes = {}
        for r in range(self.prices.rowCount()):
            it = self.prices.item(r, 4)
            if it is not None and it.text().strip():
                notes[self.prices.item(r, 0).text()] = it.text().strip()
        # a สพฐ. labour typed over is the user's own now
        lsrc = dict(d.get("labour_src") or {})
        for c in list(lsrc):
            if abs(float(labour.get(c, 0) or 0) -
                   float((d.get("labour") or {}).get(c, 0) or 0)) > 1e-9:
                lsrc.pop(c)
        d["labour_src"] = lsrc
        d["prices"], d["labour"], d["price_src"] = prices, labour, src
        d["price_note"] = notes
        d["price_month"] = self.month.text().strip()
        self.panel._write(d)
        if d.get("province"):
            from core import wanic_province as P
            P.save_book(d["province"], prices, d["price_month"], src=src,
                        item=d.get("price_item"))
        self.recompute()
        self._fill_prices()

    def sample_prices(self):
        d = self.panel.data()
        keys = set(self._S.SAMPLE_PRICES) | set(self.result.get("need") or {})
        # only where there is no price yet: the province's, the central and the
        # typed prices stay (a sample never replaces a real price)
        prices = dict(d.get("prices") or {})
        src = dict(d.get("price_src") or {})
        for k in keys:
            v = self._S.sample_price(k)
            if v > 0 and not float(prices.get(k) or 0):
                prices[k] = v
                src[k] = "ตัวอย่าง"
        d["prices"], d["price_src"] = prices, src
        self.panel._write(d)
        self.recompute()
        self._fill_prices()
        self.recompute()
        self.panel.status.setText("ใส่ราคาตัวอย่างแล้ว — ไม่ใช่ราคาทางราชการ "
                                  "ให้แทนด้วยราคาพาณิชย์จังหวัดก่อนใช้งานจริง")

    def clear_prices(self):
        d = self.panel.data()
        d["prices"], d["price_src"] = {}, {}
        self.panel._write(d)
        self._fill_prices()
        self.recompute()

    def reset_labour(self):
        self._write("labour", {})
        self._fill_prices()
        self.recompute()

    def shop_prices(self):
        """สืบราคาร้านค้า (owner 25 Dec, «ทำแบบกึ่งอัตโนมัติ»)."""
        d = self.panel.data()
        if not d.get("province"):
            QMessageBox.information(self, TITLE, "เลือกจังหวัดที่ก่อสร้างก่อน")
            return None
        need = dict((self.result or {}).get("need") or {})
        dlg = ShopPriceDialog(self, d, need)
        dlg.exec()
        if dlg.saved:
            self.recompute()
            self._fill_prices()
            self.panel.status.setText(f"บันทึกราคาร้านค้า {dlg.saved} รายการ พร้อมแหล่งที่มา — "
                                      + (self.missing_text() or "ราคาครบทุกรายการแล้ว"))
        return dlg

    def search_market(self):
        """Open a web search for the selected material's shop price in the
        province (the criteria: no announced price → the market price)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from core import wanic_province as P
        prov = self.panel.data().get("province") or ""
        r = self.prices.currentRow()
        if r < 0 or not prov:
            QMessageBox.information(self, TITLE, "เลือกจังหวัด แล้วคลิกแถววัสดุที่ต้องการ"
                                    "หาราคาท้องตลาดก่อน")
            return ""
        item = self.prices.item(r, 0).text()
        url = P.market_search_url(item, prov)
        if not os.environ.get("WANIC_OFFLINE"):
            QDesktopServices.openUrl(QUrl(url))
        self.panel.status.setText(
            f"หาราคา «{item}» ที่จังหวัด{prov} — ได้ราคาแล้วกรอกในช่องราคา และใส่"
            "ชื่อร้าน/แหล่งที่มาในช่อง «แหล่งราคาท้องตลาด» แล้วกดบันทึก")
        return url

    def import_prices(self, path=None, of=None):
        """นำเข้าไฟล์ราคา สนค. (``path``/``of``: for tests). The file's own province is asked (สนค.'s download
        says only the month): the project's province → its prices; another province (owner 31 Dec sent พังงา's
        list for a ภูเก็ต house) → only what is still missing, marked as that province's (ข้อ 9.3.2 / 9.3.3)."""
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from core import wanic_province as P
        if not path:
            start = os.path.join(os.path.expanduser("~"), "Downloads")
            path, _f = QFileDialog.getOpenFileName(
                self, "นำเข้าราคาวัสดุ สำนักงานพาณิชย์จังหวัด (ไฟล์ที่ดาวน์โหลดจากเว็บ)",
                start if os.path.isdir(start) else "",
                "ตารางราคา (*.xlsx *.csv *.txt *.pdf *.docx);;ทุกไฟล์ (*)")
        if not path:
            return 0
        try:
            items, month = P.read_table(path)
        except (ValueError, OSError, KeyError) as e:
            QMessageBox.warning(self, TITLE, f"อ่านไฟล์ไม่ได้: {e}")
            return 0
        home = self.panel.data().get("province") or ""
        if of is None and home:
            names = [home] + [p for p in P.neighbours(home)] + [p for p in P.PROVINCES
                                                                if p != home and p not in P.neighbours(home)]
            labels = [f"{p}" + (" (จังหวัดที่ก่อสร้าง)" if p == home else " (ข้างเคียง)" if p in P.neighbours(home)
                                else "") for p in names]
            ask = QInputDialog(self)                    # an instance, not getItem: exec() is the one place it waits
            ask.setWindowTitle(TITLE)
            ask.setLabelText("ไฟล์นี้เป็นราคาของจังหวัดใด? (ไฟล์ สนค. ไม่ได้ระบุจังหวัด)")
            ask.setComboBoxItems(labels)
            ask.setComboBoxEditable(False)
            ask.setTextValue(labels[0])
            if ask.exec() != QInputDialog.Accepted:
                return 0
            lab = ask.textValue()
            of = names[labels.index(lab)] if lab in labels else home
        if of and home and of != home:
            return self._apply_other(items, of, month, os.path.basename(path))
        if month:
            self.month.setText(month)
        return self._apply_items(items, os.path.basename(path) +
                                 (f" (ราคาเดือน {month})" if month else ""))

    def _apply_other(self, items, of, month, origin):
        """Another province's list: the missing prices only, each noted with that province and month."""
        from core import wanic_province as P
        from core import wanic_quantities as Q
        from core import wanic_shopprice as SP
        from core import wanic_std2569 as S
        d = self.panel.data()
        home = d.get("province") or ""
        need = dict((self.result or {}).get("need") or {})
        have = Q.prices_of(d)
        keys = [k for k in self._need_keys() if not float(have.get(k) or 0) > 0]
        got = P.match(items, keys, {k: need.get(k) or S.price_unit(k) for k in keys})
        near = of in P.neighbours(home)
        how = "ข้างเคียง" if near else "จังหวัดอื่น"
        where = (f"สนค. จังหวัด{of}" + (f" เดือน {month}" if month else "") + f" (ไฟล์ {origin}) — "
                 + ("จังหวัดข้างเคียง ข้อ 9.3.2" if near else "จังหวัดอื่น ราคาอ้างอิง ข้อ 9.3.3"))
        n = SP.apply_found(d, {k: (p, name, where, how, of) for k, (p, name) in got.items()})
        self.panel._write(d)
        self.recompute()
        self._fill_prices()
        self.panel.status.setText(f"{origin}: ราคาจังหวัด{of} อ่านได้ {len(items)} แถว — ใช้เติมราคาที่ขาด {n} รายการ "
                                  f"(ไม่แทนราคาจังหวัด{home}) · " + (self.missing_text() or "ราคาครบทุกรายการแล้ว"))
        return n

    def print_missing(self):
        """แบบ ปร.4 เฉพาะรายการที่ยังไม่มีราคาวัสดุ (owner, 30 Nov) → PDF, for the price survey."""
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from core import wanic_drawings as D
        d = self.panel.data()
        info = dict(d.get("drawing_info") or {})
        st = d.get("settings") or {}
        info.setdefault("preparer", st.get("preparer") or "นายเวนิช ธัมมะวงษ์")
        info.setdefault("preparer_role", st.get("preparer_role") or "วิศวกรสำรวจ")
        pages = D.build_missing_prices(d, info)
        if not pages:
            QMessageBox.information(self, TITLE, "ทุกรายการมีราคาวัสดุแล้ว — ไม่มีรายการที่ต้องสืบราคา")
            return
        path, _f = QFileDialog.getSaveFileName(self, "พิมพ์ ปร.4 รายการที่ยังไม่มีราคา",
                                               "ปร.4 รายการที่ยังไม่มีราคาวัสดุ.pdf", "PDF (*.pdf)")
        if not path:
            return
        render_pdf(pages, path)
        QMessageBox.information(self, TITLE, f"บันทึกแล้ว {len(pages)} แผ่น:\n{path}")

    def export_prices(self):
        import csv
        import io
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_quantities as Q
        path, _f = QFileDialog.getSaveFileName(self, "ส่งออกราคา",
                                               "ราคาวัสดุ.csv", "CSV (*.csv)")
        if not path:
            return
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["วัสดุ", "หน่วย", "ราคา/หน่วย"])
        for k, v in Q.prices_of(self.panel.data()).items():
            w.writerow([k, self._S.price_unit(k), f"{v:g}"])
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write(buf.getvalue())

    def save_options(self):
        o = {k: c.isChecked() for k, c in self.opt.items()}
        o.update({k: c.currentData() for k, c in self.recipe.items()})
        o.update({k: sp.value() for k, sp in self.sand.items()})
        o["wallpaper_rooms"] = self.wallpaper.text().strip()
        o["furniture"] = self.furn.isChecked()
        o["furn_lab_pct"] = min(self.furn_pct.value(), 30.0)
        self._write("boq_options", o)
        self.recompute()

    # ---- output -------------------------------------------------------------
    def send(self):
        from core import wanic_province as P
        from core import wanic_quantities as Q
        if not self._ready_to_export():
            return
        why = self.missing_text()
        n = self.panel.send_standard_boq(self.result)
        d = self.panel.data()
        need = list(self.result.get("need") or {})
        have, missing = P.coverage(Q.prices_of(d), need)
        prov = d.get("province") or ""
        head = (f"ส่ง {n} รายการเข้าแท็บ «ถอดปริมาณ» แล้ว (แทนชุดเดิมที่ส่งจากหน้านี้)")
        info = (f"ราคาวัสดุจังหวัด{prov} ประจำเดือน {d.get('price_month', '')} — "
                f"มีราคา {have}/{len(need)} รายการ" if prov else
                "⚠ ยังไม่ได้เลือกจังหวัด — ราคากลางต้องใช้ราคาวัสดุของจังหวัดที่ก่อสร้าง")
        if prov and missing:
            info += f" (ขาด {len(missing)} รายการ ค่าวัสดุของรายการนั้นเป็น 0)"
        if why:                                       # owner 25 Dec: sent anyway, for the user to check
            info += "\n⚠ " + why + " — มีหมายเหตุ «ยังไม่มีราคา» ให้ตรวจสอบและกรอกราคา"
        QMessageBox.information(
            self, TITLE, f"{head}\n{info}\n\nกด «ข้อมูลราคากลาง (ปร.)» ที่แท็บ "
            "ถอดปริมาณ เพื่อกำหนด Factor F แล้วส่งออก ปร.1–ปร.4")

    def save_backup(self):
        """แบ็กอัพชีต alone: every member from the piles to the roof, as measured, A4 portrait (Excel)."""
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_savedir as SD
        from core import wanic_takeoff as T
        if not self._ready_to_export():
            return
        if (self.result or {}).get("backup") is None:
            QMessageBox.information(self, TITLE, "ยังไม่มีข้อมูลแบ็กอัพชีต — กด «สร้าง/อัปเดตโมเดล» แล้วเปิด BOQ ใหม่")
            return
        name = B.file_stem(self.panel.data() if hasattr(self, "panel") else {})
        path, _f = QFileDialog.getSaveFileName(self, "บันทึกแบ็กอัพชีต",
                                               SD.default_path(f"{name} แบ็กอัพชีต.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        td = self.panel.takeoff_data()
        st = dict(T.DEFAULT_SETTINGS)
        st.update(T.settings_of(td) or {})
        try:
            with open(path, "wb") as fh:
                fh.write(T._xlsx([T.backup_sheet(self.result, st)]))
        except OSError as e:
            QMessageBox.warning(self, TITLE, f"บันทึกไฟล์ไม่สำเร็จ: {e}\nกรุณาเลือกโฟลเดอร์ Documents หรือ Desktop")
            return
        self.panel.status.setText(f"บันทึกแบ็กอัพชีตแล้ว: {path}")
        QMessageBox.information(self, TITLE, f"บันทึกแบ็กอัพชีตแล้ว:\n{path}")

    def save_xlsx(self):
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_quantities as Q
        from core import wanic_takeoff as T
        if not self._ready_to_export():
            return
        path, _f = QFileDialog.getSaveFileName(
            self, "บันทึก Excel", f"{B.file_stem(self.panel.data() if hasattr(self, 'panel') else {})} BOQ ปร.xlsx",
            "Excel (*.xlsx)")
        if not path:
            return
        td = self.panel.takeoff_data()
        td["rates"] = Q.to_rates(self.result)
        prov = self.result.get("province") or ""
        if prov:
            st = td.setdefault("settings", {})
            if not str(st.get("location") or "").strip():
                st["location"] = ("กรุงเทพมหานคร" if prov == "กรุงเทพมหานคร"
                                  else f"จังหวัด{prov}")
            st["price_ref"] = self.result.get("price_ref", "")
        res = T.compute([], td)
        with open(path, "wb") as fh:
            fh.write(T.boq_xlsx_bytes(res, T.settings_of(td), backup=self.result,
                                      status=Q.price_status(self.panel.data(), self.result)))
        done = [path] + self._save_each(path, "xlsx")
        self.panel.status.setText(f"บันทึก {path} แล้ว" + (f" + แยกรายอาคาร {len(done) - 1} ไฟล์" if len(done) > 1 else ""))
        self._calc_note()

    def _each_results(self):
        """[(label, priced result)] of every building on its own — when the BOQ shows them all together and
        the job has more than one building (the car port counts as one)."""
        from core import wanic_quantities as Q
        if getattr(self, "bldg", -1) >= 0 or len(getattr(self, "parts_labels", ())) < 2:
            return []
        out = []
        for lab, sd in Q.boq_parts(self.panel.data()):
            out.append((lab, Q.priced(self.panel.boq_data(sd))))
        return out

    def _save_each(self, path, ext):
        """BOQ แยกรายอาคาร: beside the combined file, one file a building («…_อาคาร 1.xlsx», «…_โรงจอดรถ.xlsx»)."""
        import os
        from core import wanic_quantities as Q
        from core import wanic_takeoff as T
        out = []
        base = path[: -len(ext) - 1] if path.lower().endswith("." + ext) else path
        each = self._each_results()
        if each:                                     # ใบสรุปรวม: every building's totals and their sum
            rows = Q.parts_summary(each)
            title = str((self.panel.data().get("settings") or {}).get("project") or "")
            p_ = f"{base}_สรุปรายอาคาร.{ext}"
            try:
                if ext == "xlsx":
                    with open(p_, "wb") as fh:
                        fh.write(T.parts_summary_xlsx_bytes(rows, title, Q.parts_notes(each)))
                else:
                    with open(p_, "w", encoding="utf-8-sig", newline="") as fh:
                        fh.write(Q.parts_summary_csv(rows, title, Q.parts_notes(each)))
                    # a CSV keeps no layout: the summary ready to print beside it (owner 2 Jan)
                    px = f"{base}_สรุปรายอาคาร พิมพ์ A4.xlsx"
                    with open(px, "wb") as fh:
                        fh.write(T.parts_summary_xlsx_bytes(rows, title, Q.parts_notes(each)))
                    out.append(px)
                out.append(p_)
            except OSError:
                pass
        for lab, res_ in each:
            p_ = f"{base}_{lab.replace(' ', '')}.{ext}"
            try:
                if ext == "xlsx":
                    td = self.panel.takeoff_data()
                    td["rates"] = Q.to_rates(res_)
                    st = td.setdefault("settings", {})
                    st["project"] = f"{st.get('project') or 'โครงการ'} — {lab}"
                    with open(p_, "wb") as fh:
                        fh.write(T.boq_xlsx_bytes(T.compute([], td), T.settings_of(td), backup=res_,
                                                  status=Q.price_status(self.panel.data(), res_)))
                else:
                    st_ = Q.price_status(self.panel.data(), res_)
                    with open(p_, "w", encoding="utf-8-sig", newline="") as fh:
                        fh.write(Q.csv_text(res_, st_))
                    # the same table ready to print, A4 and A3 (owner 27 Dec «จัดรูปให้สวยงาม … ทุกชุดที่ส่งออก»)
                    px = f"{base}_{lab.replace(' ', '')} พิมพ์ A4-A3.xlsx"
                    with open(px, "wb") as fh:
                        fh.write(T.detail_boq_xlsx_bytes(res_, st_, f"BOQ รายละเอียด — {lab}"))
                    out.append(px)
            except OSError:
                continue
            if os.path.exists(p_):
                out.append(p_)
        return out

    def _calc_note(self):
        """The owner: a changed model is calculated again, every item, with its BOQ."""
        note = self.panel.calc_note() if hasattr(self.panel, "calc_note") else ""
        if note:
            QMessageBox.information(self, TITLE, "บันทึก BOQ แล้ว" + note)

    def save_csv(self):
        """บันทึก CSV — always (also before every price is in): on top, how the price search
        stands — priced in the province, from which neighbouring provinces, central, typed in,
        and how many materials and BOQ lines are still without a price (owner, 27 Nov)."""
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_quantities as Q
        self.recompute()
        st = Q.price_status(self.panel.data(), self.result)
        path, _f = QFileDialog.getSaveFileName(self, "บันทึก CSV", __import__("core.wanic_savedir", fromlist=["x"]).default_path("BOQ.csv"),
                                               "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write(Q.csv_text(self.result, st))
        # CSV keeps no layout: beside it the same table ready to print, A4 and A3 (owner 27 Dec)
        from core import wanic_takeoff as T
        base = path[:-4] if path.lower().endswith(".csv") else path
        try:
            with open(f"{base} พิมพ์ A4-A3.xlsx", "wb") as fh:
                fh.write(T.detail_boq_xlsx_bytes(self.result, st))
        except OSError:
            pass
        self._save_each(path, "csv")
        left = len(st["missing"])
        self.panel.status.setText(
            f"บันทึก CSV แล้ว — มีราคา {st['priced']}/{st['need']} ชนิด"
            + (f" · จังหวัดข้างเคียง {sum(st['neighbours'].values())} ชนิด" if st["neighbours"] else "")
            + (f" · ยังขาด {left} ชนิด ({st['missing_lines']} บรรทัด BOQ)" if left or st["missing_lines"]
               else " · ราคาครบทุกรายการ"))
        self._calc_note()


def render_pdf(sheets, path: str, paper: str = "A3", progress=None) -> int:
    """Print the drawing set (:mod:`core.wanic_drawings`) to a PDF, one A3
    landscape page per sheet; ``paper="A4"``: the same sheet shrunk whole
    onto A4 landscape (×0.707, A4 is A3 halved) so all of it shows on an
    office printer. Returns the page count."""
    from PySide6.QtCore import QMarginsF, QPointF
    from PySide6.QtGui import (QPageLayout, QPageSize, QPdfWriter)
    from core import wanic_drawings as D
    W, H = D.PAPER
    wr = QPdfWriter(path)
    wr.setResolution(300)
    a4 = str(paper).upper() == "A4"
    wr.setPageSize(QPageSize(QPageSize.A4 if a4 else QPageSize.A3))
    wr.setPageOrientation(QPageLayout.Landscape)
    wr.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    wr.setTitle("แบบก่อสร้าง — WANICNSURVEY")
    wr.setCreator("WANICNSURVEY · นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ")
    k = wr.resolution() / 25.4 * (a4_factor() if a4 else 1.0)
    painter = QPainter(wr)
    painter.setRenderHint(QPainter.Antialiasing, True)

    def P(x, y):
        return QPointF(x * k, (H - y) * k)
    fonts = {}

    def font(h, bold):
        key = (round(h, 2), bold)
        if key not in fonts:
            f = QFont("Tahoma")
            f.setStyleHint(QFont.SansSerif)
            # ฉ2: no contextual glyph swaps (+ - = beside digits): a PDF whose every glyph
            # is a character — read back into CAD (PDFIMPORT) or searched as text
            for tag in ("calt", "case", "liga", "locl"):     # locl: 0-9 never become ๐-๙
                try:
                    f.setFeature(QFont.Tag(tag), 0)
                except Exception:                         # noqa: BLE001 — an older Qt
                    pass
            f.setPixelSize(max(1, int(round(h * k * 1.3))))
            f.setBold(bool(bold))
            fonts[key] = f
        return fonts[key]
    try:
        for i, sh in enumerate(sheets):
            if callable(progress):
                progress(i, len(sheets), sh.title)
            if i:
                wr.newPage()
            paint_sheet(painter, sh, P, k, font)
            if a4:                                  # say so: the printed scale is A3's
                painter.setFont(font(1.9, False))
                painter.setPen(QColor(90, 90, 90))
                painter.drawText(P(16.0, 9.0), "พิมพ์ A4 ย่อจาก A3 — มาตราส่วนในแบบ × 0.707")
    finally:
        painter.end()
    return len(sheets)


def a4_factor() -> float:
    """A3 → A4 landscape: 297/420 (the sheet keeps its proportions)."""
    return 297.0 / 420.0


CUT_SIZE = (900, 600)                               # the cut-away pictures of the sample-house panel


def paint_sheet(painter, sh, P, k, font):
    """Paint a sheet's items: ``P(x, y)`` paper mm → device point, ``k``
    device units per mm, ``font(h, bold)`` a QFont for a text height."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QBrush, QPolygonF
    for it in sh.items:
        if it[0] == "image":
            x0, y0, x1, y1 = it[1]
            img = QImage.fromData(it[3])
            if not img.isNull():
                painter.drawImage(QRectF(P(x0, y1), P(x1, y0)), img)
    for it in sh.items:
        kind = it[0]
        if kind == "fill" and it[2] not in ("mask", "maskt"):
            g = int(255 * it[3])
            rgb = it[4] if len(it) > 4 else (g, g, g)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(*rgb)))
            painter.drawPolygon(QPolygonF([P(*p) for p in it[1]]))
    painter.setBrush(Qt.NoBrush)
    for it in sh.items:
        kind = it[0]
        colors = getattr(sh, "colors", None) or {}
        if kind == "fill" and it[2] in ("mask", "maskt"):   # a white patch (see-through on a picture)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 165 if it[2] == "maskt" else 255)))
            painter.drawPolygon(QPolygonF([P(*p) for p in it[1]]))
            painter.setBrush(Qt.NoBrush)
            continue
        if kind in ("line", "poly"):
            dash = it[4] if kind == "line" else it[5]
            pen = QPen(QColor(*colors.get(it[2], (0, 0, 0))),
                       max(0.13, it[3]) * k)
            pen.setStyle(Qt.DashLine if dash else Qt.SolidLine)
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            if kind == "line":
                x0, y0, x1, y1 = it[1]
                painter.drawLine(P(x0, y0), P(x1, y1))
            else:
                pts = QPolygonF([P(*p) for p in it[1]])
                if it[4]:
                    painter.drawPolygon(pts)
                else:
                    painter.drawPolyline(pts)
        elif kind == "circle":
            cx, cy, r = it[1]
            painter.setPen(QPen(QColor(*colors.get(it[2], (0, 0, 0))),
                                max(0.13, it[3]) * k))
            painter.drawEllipse(P(cx, cy), r * k, r * k)
        elif kind == "arc":
            cx, cy, r, a0, a1 = it[1]
            painter.setPen(QPen(QColor(0, 0, 0), max(0.13, it[3]) * k))
            c = P(cx, cy)
            painter.drawArc(QRectF(c.x() - r * k, c.y() - r * k,
                                   2 * r * k, 2 * r * k),
                            int(a0 * 16), int((a1 - a0) * 16))
        elif kind == "text":
            (x, y), t, h, al, _layer, bold, ang = it[1:]
            f = font(h, bold)
            painter.setFont(f)
            painter.setPen(QColor(*colors.get(_layer, (0, 0, 0))))
            w = painter.fontMetrics().horizontalAdvance(t)
            dx = 0 if al == "left" else -w / 2 if al == "center" else -w
            p = P(x, y)
            painter.save()
            painter.translate(p)
            if ang:
                painter.rotate(-ang)
            painter.drawText(QPointF(dx, 0), t)
            painter.restore()


class SiteLotDialog(QDialog):
    """ที่ดินตามโฉนด (owner, 1–2 Dec, the site-plan workflow of his video): the lot by its peg coordinates, by its
    sides (length + bearing), or by the deed's area (ไร่-งาน-ตร.ว.) and a shape — «ปรับให้ได้เนื้อที่ตามโฉนด»
    fits it to the deed; the deed number and a photo / scan of the deed (shown on the site plan); the road edge;
    the building set back from the road and the left side. A preview draws the lot and the building."""

    MODES = (("pegs", "พิกัดหมุดหลักเขต (E N)"), ("sides", "ความยาวด้าน + ภาคทิศ (จากโฉนด/รังวัด)"),
             ("area", "เนื้อที่ตามโฉนด ไร่-งาน-ตร.ว. + รูปร่าง"),
             ("trace", "คลิกตามแปลงบนภาพโฉนด (ภาพด้านขวา)"))

    def __init__(self, panel, lot, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QPlainTextEdit, QStackedWidget
        from core import wanic_site as SI
        self.panel = panel
        self.setWindowTitle("ที่ดินตามโฉนด — ผังบริเวณ")
        self.setMinimumWidth(820)
        lot = dict(lot or {})
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        root.addLayout(left, 3)
        # ค้นจาก LandsMaps (owner, 2 Dec): จังหวัด อำเภอ เลขที่ดิน from the deed → the parcel's ไร่-งาน-ตร.ว.
        from core import wanic_province as PV
        from PySide6.QtWidgets import QGroupBox
        lm = QGroupBox("1) ค้นแปลงที่ดินจาก LandsMaps (กรมที่ดิน)")
        fl = QFormLayout(lm)
        self.province = QComboBox()
        self.province.setEditable(True)
        self.province.addItems(PV.PROVINCES)
        self.province.setCurrentText(str(lot.get("province") or ""))
        self.amphoe = QLineEdit(str(lot.get("amphoe") or ""))
        self.amphoe.setPlaceholderText("อำเภอตามโฉนด เช่น ตะกั่วทุ่ง")
        self.deed_no = QLineEdit(str(lot.get("deed_no") or ""))
        self.deed_no.setPlaceholderText("เลขที่โฉนด (มุมขวาบนของโฉนด)")
        row = QHBoxLayout()
        row.addWidget(QLabel("จังหวัด")); row.addWidget(self.province, 1)
        row.addWidget(QLabel("อำเภอ")); row.addWidget(self.amphoe, 1)
        fl.addRow(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("โฉนดเลขที่")); row.addWidget(self.deed_no, 1)
        go = QPushButton("🌐 เปิด LandsMaps")
        go.setToolTip("เปิดเว็บ landsmaps.dol.go.th และคัดลอก «จังหวัด อำเภอ เลขที่» ไว้ให้วางในช่องค้นหา")
        go.clicked.connect(self._open_landsmaps)
        row.addWidget(go)
        fl.addRow(row)
        self.lm_text = QPlainTextEdit()
        self.lm_text.setPlaceholderText("ค้นแปลงในเว็บแล้ว คลุมข้อความในกล่อง «ข้อมูลแปลงที่ดิน» ทั้งหมด → คัดลอก → วางที่นี่\n"
                                        "โปรแกรมอ่าน เนื้อที่ ไร่-งาน-ตร.ว. ตำบล อำเภอ จังหวัด ระวาง และพิกัดแปลงให้เอง")
        self.lm_text.setFixedHeight(70)
        self.lm_text.setPlainText(str(lot.get("lm_text") or ""))
        fl.addRow(self.lm_text)
        self.lm_msg = QLabel("")
        self.lm_msg.setWordWrap(True)
        fl.addRow(self.lm_msg)
        left.addWidget(lm)
        self._lm = dict(lot.get("landsmaps") or {})
        f = QFormLayout()
        left.addLayout(f)
        self.mode = QComboBox()
        for k_, th in self.MODES:
            self.mode.addItem(th, k_)
        self.mode.setCurrentIndex(max(self.mode.findData(lot.get("mode") or "pegs"), 0))
        f.addRow("กำหนดที่ดินจาก", self.mode)
        self.stack = QStackedWidget()
        # 1 pegs
        self.pegs = QPlainTextEdit()
        self.pegs.setPlaceholderText("บรรทัดละหมุด: ชื่อ E N  เช่น\nส.1 700120.000 1520040.000")
        self.pegs.setPlainText(lot.get("pegs_text") or "\n".join(
            f"{n} {p[0]:.3f} {p[1]:.3f}" for n, p in zip(lot.get("names") or [], lot.get("pts") or [])
        ) if (lot.get("mode") or "pegs") == "pegs" else (lot.get("pegs_text") or ""))
        self.stack.addWidget(self.pegs)
        # 2 sides
        self.sides = QPlainTextEdit()
        self.sides.setPlaceholderText("บรรทัดละด้าน (เริ่มจากหมุดที่ 1 วนรอบ): ยาว ภาคทิศ  เช่น\n"
                                      "20.00 90°00'00\"\n30.00 0°00'00\"\n20.00 270\n30.00 180")
        self.sides.setPlainText(lot.get("sides_text") or "")
        self.stack.addWidget(self.sides)
        # 3 area
        w3 = QWidget()
        f3 = QFormLayout(w3)
        self.rai = QSpinBox(); self.rai.setRange(0, 9999)
        self.ngan = QSpinBox(); self.ngan.setRange(0, 3)
        self.wa = _spin(0, 99.9, 50.0, 1.0, 1, " ตร.ว.")
        a_ = lot.get("rnw") or [0, 0, 50.0]
        self.rai.setValue(int(a_[0])); self.ngan.setValue(int(a_[1])); self.wa.setValue(float(a_[2]))
        row = QHBoxLayout()
        for w_, t_ in ((self.rai, "ไร่"), (self.ngan, "งาน"), (self.wa, "")):
            row.addWidget(w_)
            if t_:
                row.addWidget(QLabel(t_))
        f3.addRow("เนื้อที่ตามโฉนด", row)
        self.shape = QComboBox()
        for k_, th in SI.SHAPES.items():
            self.shape.addItem(th, k_)
        self.shape.setCurrentIndex(max(self.shape.findData(lot.get("shape") or "rect"), 0))
        f3.addRow("รูปร่างที่ดิน", self.shape)
        self.frontw = _spin(0.0, 500.0, float(lot.get("front_w") or 0.0), 0.5)
        self.frontw.setSpecialValueText("อัตโนมัติ (ลึก 1.5 เท่า)")
        f3.addRow("หน้ากว้างติดถนน", self.frontw)
        self.stack.addWidget(w3)
        # 4 trace on the deed's photo (owner, 2 Dec «ทำทั้ง 2 อย่างเลย»)
        w4 = QWidget()
        f4 = QFormLayout(w4)
        hint = QLabel("เลือกภาพโฉนดด้านล่าง แล้วคลิกมุมแปลงบนภาพด้านขวาตามลำดับหมุด 1 → 2 → 3 … "
                      "(คลิกขวา = ลบจุดล่าสุด) · ระบุความยาวด้านหมุด 1-2 ตามโฉนดเพื่อกำหนดมาตราส่วน "
                      "หรือติ๊ก «ปรับให้ได้เนื้อที่ตามโฉนด»")
        hint.setWordWrap(True)
        f4.addRow(hint)
        self.side12 = _spin(0.0, 2000.0, float(lot.get("side12") or 0.0), 0.5, 2)
        self.side12.setSpecialValueText("ไม่ระบุ (ใช้เนื้อที่ตามโฉนด)")
        f4.addRow("ความยาวด้าน หมุด 1-2", self.side12)
        self.north = _spin(-360.0, 360.0, float(lot.get("north_img") or 0.0), 1.0, 1, " °")
        f4.addRow("ทิศเหนือในภาพ (ตามเข็มจากด้านบนภาพ)", self.north)
        clr_ = QPushButton("ล้างจุดที่คลิก")
        clr_.clicked.connect(lambda: (self.trace_px.clear(), self._update()))
        f4.addRow(clr_)
        self.trace_px = [tuple(q) for q in lot.get("trace_px") or []]
        self.stack.addWidget(w4)
        left.addWidget(self.stack)
        self.fit = QCheckBox("ปรับให้ได้เนื้อที่ตามโฉนด (ขยาย/ย่อแปลงให้เนื้อที่เท่าโฉนด)")
        self.fit.setChecked(bool(lot.get("fit")))
        left.addWidget(self.fit)
        f2 = QFormLayout()
        left.addLayout(f2)
        row = QHBoxLayout()
        self.img = QLineEdit(str(lot.get("deed_img") or ""))
        self.img.setPlaceholderText("ภาพถ่าย/สแกนโฉนด (แสดงประกอบในผังบริเวณ)")
        b_ = QPushButton("เลือกภาพโฉนด…")
        b_.clicked.connect(self._pick_img)
        row.addWidget(self.img, 1)
        row.addWidget(b_)
        f2.addRow("ภาพโฉนด", row)
        self.road_edge = QSpinBox(); self.road_edge.setRange(1, 99)
        self.road_edge.setValue(int(lot.get("road_edge") or 0) + 1)
        self.road_w = _spin(2.0, 60.0, float(lot.get("road_w") or 6.0), 0.5)
        self.road_name = QLineEdit(str(lot.get("road_name") or "ถนนสาธารณะ"))
        row = QHBoxLayout()
        row.addWidget(QLabel("ด้านที่"))
        row.addWidget(self.road_edge)
        row.addWidget(QLabel("กว้าง"))
        row.addWidget(self.road_w)
        row.addWidget(self.road_name, 1)
        f2.addRow("ถนนติดที่ดิน", row)
        # ข้อ 42 กฎกระทรวงฉบับที่ 55: a public water beside the lot (0 = none)
        self.water_edge = QSpinBox(); self.water_edge.setRange(0, 99)
        we = lot.get("water_edge")
        self.water_edge.setValue(0 if we in (None, "", -1) else int(we) + 1)
        self.water_edge.setSpecialValueText("ไม่มี")
        self.water_w = _spin(0.0, 500.0, float(lot.get("water_w") or 0.0), 0.5)
        self.water_large = QCheckBox("บึง ทะเลสาบ ทะเล")
        self.water_large.setChecked(bool(lot.get("water_large")))
        row = QHBoxLayout()
        row.addWidget(QLabel("ด้านที่"))
        row.addWidget(self.water_edge)
        row.addWidget(QLabel("กว้าง"))
        row.addWidget(self.water_w)
        row.addWidget(self.water_large, 1)
        f2.addRow("แหล่งน้ำสาธารณะ", row)
        self.front = _spin(0.0, 200.0, float(lot.get("set_front") or 3.0), 0.5)
        self.lside = _spin(0.0, 500.0, float(lot.get("set_left") or 2.0), 0.5)
        row = QHBoxLayout()
        row.addWidget(QLabel("จากแนวถนน"))
        row.addWidget(self.front)
        row.addWidget(QLabel("จากหมุดต้นด้านถนน"))
        row.addWidget(self.lside)
        law = QPushButton("⚖️ ตามกฎหมาย")
        law.setToolTip("ตั้งระยะร่นขั้นต่ำตามกฎกระทรวงฉบับที่ 55 ข้อ 41 (ถนนสาธารณะ) และข้อ 50 "
                       "(ผนังมีช่องเปิด 2 ม. / 3 ม.) แล้ววางอาคารตามนั้น")
        law.clicked.connect(self._legal_setbacks)
        row.addWidget(law)
        f2.addRow("วางอาคาร ระยะร่น", row)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        left.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        clr = bb.addButton("ไม่ใช้ที่ดินตามโฉนด", QDialogButtonBox.ResetRole)
        clr.clicked.connect(self._clear)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        left.addWidget(bb)
        self.preview = _LotPreview(self)
        root.addWidget(self.preview, 2)
        self._cleared = False
        for w_ in (self.pegs, self.sides):
            w_.textChanged.connect(self._update)
        self.lm_text.textChanged.connect(self._read_landsmaps)
        self.img.textChanged.connect(lambda _t: self._update())
        for w_ in (self.rai, self.ngan, self.wa, self.frontw, self.road_edge, self.road_w, self.front, self.lside,
                   self.side12, self.north):
            w_.valueChanged.connect(self._update)
        self.shape.currentIndexChanged.connect(self._update)
        self.fit.toggled.connect(self._update)
        self.mode.currentIndexChanged.connect(lambda i: (self.stack.setCurrentIndex(i), self._update()))
        self.stack.setCurrentIndex(self.mode.currentIndex())
        self._update()

    def _open_landsmaps(self):
        """LandsMaps opens in the browser; what to type in its search bar is on the clipboard."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices, QGuiApplication
        from core import wanic_site as SI
        q = SI.landsmaps_query(self.province.currentText(), self.amphoe.text(), self.deed_no.text())
        if q:
            QGuiApplication.clipboard().setText(q)
        QDesktopServices.openUrl(QUrl(SI.LANDSMAPS_URL))
        self.lm_msg.setText(("คัดลอก «" + q + "» ไว้แล้ว — " if q else "") +
                            "ในเว็บ: เลือกจังหวัด อำเภอ กรอกเลขที่ กด «ค้นหา» แล้วคัดลอกกล่องข้อมูลแปลงมาวางด้านบน")

    def _read_landsmaps(self):
        """The parcel box pasted: the deed's area into ไร่-งาน-ตร.ว., the place names, and the lot fitted to it."""
        from core import wanic_site as SI
        info = SI.parse_landsmaps(self.lm_text.toPlainText())
        self._lm = info
        if not info:
            self.lm_msg.setText("")
            return
        if info.get("province") and not self.province.currentText().strip():
            self.province.setCurrentText(info["province"])
        if info.get("amphoe") and not self.amphoe.text().strip():
            self.amphoe.setText(info["amphoe"])
        if info.get("rnw"):
            r_, g_, w_ = info["rnw"]
            for w__, v in ((self.rai, int(r_)), (self.ngan, int(g_)), (self.wa, float(w_))):
                w__.blockSignals(True)
                w__.setValue(v)
                w__.blockSignals(False)
            if self.mode.currentData() != "area":
                self.fit.setChecked(True)               # the drawn shape takes the deed's area
        bits = []
        if info.get("rnw"):
            bits.append("เนื้อที่ {} ไร่ {} งาน {:g} ตร.ว. ({:,.2f} ตร.ม.)".format(*info["rnw"], info["area"]))
        for k_, th in (("tambon", "ต."), ("amphoe", "อ."), ("province", "จ."), ("rawang", "ระวาง")):
            if info.get(k_):
                bits.append(f"{th} {info[k_]}")
        if info.get("latlon"):
            bits.append("พิกัด {:.6f}, {:.6f}".format(*info["latlon"]))
        self.lm_msg.setText("อ่านได้: " + " · ".join(bits) + " — รูปร่างแปลงใช้จากภาพโฉนด/หมุด/ด้าน ปรับให้ได้เนื้อที่นี้")
        self._update()

    def _legal_setbacks(self):
        from core import wanic_site as SI
        d = self.panel.data()
        E = None
        try:
            E = B.elements(d)
        except Exception:                                  # noqa: BLE001 - a plan still being drawn
            pass
        tall = bool(E) and E["n"] * E["H"] > 9.0
        row_ = bool((d.get("settings") or {}).get("row_units"))
        big = bool(E) and SI.is_big(E["n"], E["n"] * E["H"], row_)
        we = self.water_edge.value()
        law = SI.legal_setbacks(self.road_w.value(), tall, big=big, row=row_,
                                water_w=self.water_w.value() if we else None,
                                water_large=bool(we) and self.water_large.isChecked())
        pts, _n = self._pts()
        where = ""
        if len(pts) >= 3:
            # the nearest place to the road where every side keeps its distance (a narrow lot: further in)
            r = SI.legal_place(pts, (self.road_edge.value() - 1) % len(pts), self._bbox(), law["front"], law["side"])
            if r:
                self.front.setValue(r["front"])
                self.lside.setValue(max(r["left"], 0.0))
                where = (f" → วางอาคารห่างแนวถนน {r['front']:.2f} ม. ด้านข้างเหลือน้อยสุด {r['side']:.2f} ม. ผ่าน"
                         if r["ok"] else
                         f" → ที่ดินแคบเกินกว่าจะเว้นด้านข้าง {law['side']:.2f} ม. ได้ทุกด้าน — วางที่ด้านข้างเหลือ"
                         f"มากสุด {r['side']:.2f} ม. (ด้านที่น้อยกว่าต้องเป็นผนังทึบ ≥ 0.50 ม. หรือลดหน้ากว้างอาคาร)")
        else:
            self.front.setValue(law["front"])
            self.lside.setValue(max(self.lside.value(), law["side"]))
        self.lm_msg.setText("ระยะร่นตามกฎหมาย: " + " · ".join(law["notes"]) + where)

    def _pick_img(self):
        from PySide6.QtWidgets import QFileDialog
        path, _f = QFileDialog.getOpenFileName(self, "เลือกภาพโฉนด", "", "ภาพ (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.img.setText(path)

    def _clear(self):
        self._cleared = True
        self.accept()

    def _pts(self):
        from core import wanic_site as SI
        m = self.mode.currentData()
        names = None
        if m == "pegs":
            pg = SI.parse_pegs(self.pegs.toPlainText())
            pts, names = [(p[1], p[2]) for p in pg], [p[0] for p in pg]
        elif m == "sides":
            sd = SI.parse_sides(self.sides.toPlainText())
            pts = SI.lot_from_sides(sd)
            self._mis = SI.misclosure(sd) if len(sd) >= 3 else 0.0
        elif m == "trace":
            pts = SI.from_image(self.trace_px, self.side12.value(), self.north.value()) \
                if len(self.trace_px) >= 3 else []
            if pts and self.side12.value() <= 0:                  # no side given: the deed's area sets the scale
                pts = SI.fit_area(pts, SI.area_of_rnw(self.rai.value(), self.ngan.value(), self.wa.value()))
        else:
            A = SI.area_of_rnw(self.rai.value(), self.ngan.value(), self.wa.value())
            pts = SI.lot_from_area(A, self.shape.currentData(), self.frontw.value())
        if len(pts) >= 3 and self.fit.isChecked() and m != "area":
            pts = SI.fit_area(pts, SI.area_of_rnw(self.rai.value(), self.ngan.value(), self.wa.value()))
        return pts, names or [f"หมุด {i + 1}" for i in range(len(pts))]

    def _bbox(self):
        d = self.panel.data()
        rooms = [r for f_ in d.get("floors") or [] for r in (f_.get("rooms") or [])][:999]
        if not rooms:
            return (0.0, 0.0, 8.0, 8.0)
        return (min(float(r["x"]) for r in rooms), min(float(r["y"]) for r in rooms),
                max(float(r["x"]) + float(r["w"]) for r in rooms), max(float(r["y"]) + float(r["d"]) for r in rooms))

    def result_lot(self):
        from core import wanic_site as SI
        if self._cleared:
            return None
        pts, names = self._pts()
        if len(pts) < 3:
            return None
        re_ = (self.road_edge.value() - 1) % len(pts)
        org, rot = SI.place(pts, re_, self._bbox(), self.front.value(), self.lside.value())
        return {"mode": self.mode.currentData(), "pts": [[p[0], p[1]] for p in pts], "names": names,
                "pegs_text": self.pegs.toPlainText(), "sides_text": self.sides.toPlainText(),
                "rnw": [self.rai.value(), self.ngan.value(), self.wa.value()], "shape": self.shape.currentData(),
                "front_w": self.frontw.value(), "fit": self.fit.isChecked(),
                "deed_no": self.deed_no.text().strip(), "deed_img": self.img.text().strip(),
                "origin": [org[0], org[1]], "rot": rot, "road_edge": re_, "road_w": self.road_w.value(),
                "road_name": self.road_name.text().strip() or "ถนนสาธารณะ",
                "water_edge": (self.water_edge.value() - 1) % len(pts) if self.water_edge.value() else None,
                "water_w": self.water_w.value(), "water_large": self.water_large.isChecked(),
                "set_front": self.front.value(), "set_left": self.lside.value(),
                "trace_px": [list(q) for q in self.trace_px], "side12": self.side12.value(),
                "north_img": self.north.value(), "province": self.province.currentText().strip(),
                "amphoe": self.amphoe.text().strip(), "lm_text": self.lm_text.toPlainText(),
                "landsmaps": {k_: (list(v) if isinstance(v, tuple) else v) for k_, v in (self._lm or {}).items()}}

    def nudge(self, de, dn):
        """The building dragged in the preview by (de, dn) metres: the setbacks follow."""
        from core import wanic_site as SI
        pts, _n = self._pts()
        if len(pts) < 3:
            return
        _a, u, inw = SI.road_frame(pts, (self.road_edge.value() - 1) % len(pts))
        self.lside.setValue(max(self.lside.value() + de * u[0] + dn * u[1], 0.0))
        self.front.setValue(max(self.front.value() + de * inw[0] + dn * inw[1], 0.0))

    def add_trace(self, x, y, remove=False):
        if remove:
            if self.trace_px:
                self.trace_px.pop()
        else:
            self.trace_px.append((x, y))
        self._update()

    def _update(self):
        from core import wanic_site as SI
        self._mis = 0.0
        pts, _n = self._pts()
        if len(pts) < 3:
            self.msg.setText("ยังไม่ครบ 3 หมุด/ด้าน" + (f" — คลิกแล้ว {len(self.trace_px)} จุด"
                                                          if self.mode.currentData() == "trace" else ""))
            self.preview.set(None, None)
            return
        A = abs(SI.area(pts))
        r_, g_, w_ = SI.rai_ngan_wa(A)
        deed = SI.area_of_rnw(self.rai.value(), self.ngan.value(), self.wa.value())
        t = f"เนื้อที่ {r_} ไร่ {g_} งาน {w_:.1f} ตร.ว. ({A:,.2f} ตร.ม.)"
        if self.mode.currentData() != "area" and deed > 0:
            t += f" · ต่างจากโฉนด {A - deed:+,.2f} ตร.ม."
        if self._mis:
            t += f" · ระยะปิดวงรอบคลาด {self._mis:.3f} ม. (กระจายตามความยาวด้านแล้ว)"
        self.msg.setText(t)
        lot = self.result_lot()
        self.preview.set(lot, self._bbox())


class PdfPlanDialog(QDialog):
    """นำเข้าแบบแปลน PDF (owner, 3 Dec): each page with what was read from it drawn over its picture, which page is
    which floor, and — where a page could not be read by itself (lettering drawn as outlines, a scanned sheet) —
    tracing over it: the scale from one known dimension, the rooms dragged corner to corner (snapping to the
    drawing's own lines), the doors and windows clicked on the rooms' edges, a reference point shared by the
    floors. Every room and opening can be removed with a right click and traced again."""

    TOOLS = (("room", "▭ ห้อง (ลากมุมถึงมุม)"), ("door", "🚪 ประตู"), ("window", "🪟 หน้าต่าง"),
             ("scale", "📏 ตั้งมาตราส่วน (คลิก 2 จุด)"), ("ref", "⊕ จุดกริด 1-A (จุดอ้างอิงชั้น)"),
             ("elec", "💡 ไฟฟ้า (คลิกตามสัญลักษณ์ในแบบ)"), ("fixture", "🚽 สุขภัณฑ์ / เฟอร์นิเจอร์"),
             ("stair", "🪜 บันได (ลากจากขั้นแรกไปทางขึ้น)"),
             ("run", "〰 แนวท่อ/สาย (คลิกทีละจุด คลิกขวาจบเส้น)"))
    ELEC = (("light", "ดวงโคม"), ("switch", "สวิตช์"), ("outlet", "เต้ารับ (ปลั๊ก)"), ("ac", "เครื่องปรับอากาศ"),
            ("panel", "ตู้คอนซูมเมอร์"))
    #: a mark on the picture for each kind
    MARK = {"light": "◎", "switch": "S", "outlet": "⊖", "ac": "AC", "panel": "▣"}

    def __init__(self, panel, path, pages, parent=None):
        super().__init__(parent or panel)
        from PySide6.QtWidgets import QButtonGroup, QRadioButton
        from core import wanic_pdfplan as PP
        self.setWindowTitle("นำเข้าแบบแปลน PDF — แยกชั้น · ลากผังบนแบบ")
        self.resize(1320, 820)
        self.path, self.pages = path, pages
        self._PP = PP
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        root.addLayout(left, 2)
        PP.auto_pick(pages)                                   # the sheets that make the most of the model
        sheets = self._sheet_tab(pages)
        f = QFormLayout()
        self.floor_cb = QComboBox()
        self.floor_cb.addItem("ไม่ใช้", None)
        for k in range(60):                                   # as many storeys as the drawing has
            self.floor_cb.addItem(f"ชั้น {k + 1}", k)
        self.floor_cb.currentIndexChanged.connect(self._set_floor)
        f.addRow("หน้านี้เป็น", self.floor_cb)
        self.scale_lbl = QLabel("")
        f.addRow("มาตราส่วน", self.scale_lbl)
        tb = QGroupBox("เครื่องมือลากผัง")
        tl = QVBoxLayout(tb)
        tl.addLayout(f)
        self.tool_group = QButtonGroup(self)
        for i, (key, text) in enumerate(self.TOOLS):
            rb = QRadioButton(text)
            rb.setProperty("tool", key)
            self.tool_group.addButton(rb, i)
            tl.addWidget(rb)
            if key == "room":
                rb.setChecked(True)
        row = QHBoxLayout()
        row.addWidget(QLabel("ชื่อห้อง"))
        self.room_name = QComboBox()
        self.room_name.setEditable(True)
        self.room_name.addItems(list(B.ROOM_NAMES) if hasattr(B, "ROOM_NAMES") else
                                ["ห้องนั่งเล่น", "ห้องนอน", "ห้องน้ำ", "ห้องครัว", "ห้องรับประทานอาหาร", "ห้องเก็บของ",
                                 "ระเบียง", "ที่จอดรถ", "บันได", "ห้องอเนกประสงค์"])
        row.addWidget(self.room_name, 1)
        tl.addLayout(row)
        # กริดตามแบบ: the dimension chain of the drawing typed in, from grid 1 / A (the point ⊕ clicked)
        self.grid_x = QLineEdit()
        self.grid_x.setPlaceholderText("ระยะกริดแนวนอน 1→2→3 เช่น 3.50 3.00")
        self.grid_y = QLineEdit()
        self.grid_y.setPlaceholderText("ระยะกริดแนวตั้ง A→B→C เช่น 1.50 4.00 2.20 3.00")
        for w_ in (self.grid_x, self.grid_y):
            w_.textChanged.connect(lambda _t: self.view.update())
            tl.addWidget(w_)
        row = QHBoxLayout()
        row.addWidget(QLabel("ไฟฟ้า"))
        self.elec_kind = QComboBox()
        for k_, th in self.ELEC:
            self.elec_kind.addItem(th, k_)
        row.addWidget(self.elec_kind, 1)
        tl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("สุขภัณฑ์/เฟอร์นิเจอร์"))
        self.fx_kind = QComboBox()
        for k_, v in CAT.SANITARY.items():
            self.fx_kind.addItem(f"{k_} {v[0][:34]}", k_)
        for k_, v in CAT.DECOR.items():
            self.fx_kind.addItem(f"{k_} {v[0][:34]}", k_)
        row.addWidget(self.fx_kind, 1)
        tl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("แนวท่อ/สาย"))
        from core import wanic_runs as RN
        self.run_kind = QComboBox()
        for k_, v in RN.RUN_TYPES.items():
            self.run_kind.addItem(v[0], k_)
        row.addWidget(self.run_kind, 1)
        tl.addLayout(row)
        self.auto_like = QCheckBox("🔎 วางที่สัญลักษณ์แบบเดียวกันทุกหน้าที่เป็นชั้นให้อัตโนมัติ")
        self.auto_like.setChecked(True)
        self.auto_like.setToolTip("วาง 1 จุดบนสัญลักษณ์ในแบบ (ดวงโคม ปลั๊ก สุขภัณฑ์ …) แล้วโปรแกรมหาสัญลักษณ์ที่เหมือนกัน "
                                  "ทุกตำแหน่ง ทุกมุมหมุน ในหน้าที่เลือกเป็นชั้น แล้ววางให้ — คลิกขวาลบตัวที่ไม่ต้องการ")
        tl.addWidget(self.auto_like)
        row = QHBoxLayout()
        row.addWidget(QLabel("กว้างประตู/หน้าต่าง"))
        self.open_w = _spin(0.4, 4.0, 0.9, 0.05, 2)
        row.addWidget(self.open_w)
        tl.addLayout(row)
        hint = QLabel("ล้อเมาส์ = ซูม · ปุ่มกลาง/Shift+ลาก = เลื่อน · คลิกขวา = ลบห้อง/ช่องเปิดที่ชี้ · "
                      "จุดที่ลากดูดเข้าเส้นของแบบเอง")
        hint.setWordWrap(True)
        tl.addWidget(hint)
        from PySide6.QtWidgets import QTabWidget
        tabs = QTabWidget()
        tabs.addTab(sheets, "📑 เลือกแผ่น")
        tabs.addTab(tb, "✏ ลากผังบนแบบ")
        tabs.addTab(self._spec_form(panel), "หลังคา → เสาเข็ม")
        self.tabs = tabs
        left.addWidget(tabs, 1)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("สร้างโมเดล 3 มิติ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        left.addWidget(bb)
        self.view = _PdfTraceView(self)
        root.addWidget(self.view, 4)
        self.listw.currentCellChanged.connect(lambda r, _c, _pr, _pc: self._show(r))
        first = next((i for i, p in enumerate(pages) if p.floor is not None), 0)
        self.listw.setCurrentRow(first)
        self._sheet_summary()

    def _sheet_tab(self, pages):
        """📑 เลือกแผ่น (owner, 3 Dec «ในการเลือกแผ่นเพื่อขึ้นโมเดล จะต้องเลือกแผ่นได้ จึงจะขึ้นโมเดลได้มากที่สุด»):
        every sheet a row — its picture, ☑ use it, its number and kind, the floor it is, what was found on it —
        chosen for the most of the model at the start, changed one by one or many at once."""
        from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QWidget
        PP = self._PP

        class _Sheets(QTableWidget):
            def setCurrentRow(self, r):            # noqa: N802 - the list's spelling, kept for callers
                self.setCurrentCell(r, 2)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        tip = QLabel("ติ๊ก ☑ แผ่นที่จะใช้ขึ้นโมเดล แล้วเลือกชั้น — แปลนพื้นเป็นผังของชั้น แบบไฟฟ้า (EE) / "
                     "สุขาภิบาล (SN) ของชั้นเดียวกันเพิ่มดวงโคม ปลั๊ก สุขภัณฑ์ แนวท่อ · คลิกแถวเพื่อดูแผ่นด้านขวา")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        row = QHBoxLayout()
        for text, fn, tip_ in (("✨ เลือกอัตโนมัติ", self._auto_sheets, "แปลนพื้นทุกชั้น + แบบไฟฟ้า/สุขาภิบาลของชั้นนั้น"),
                               ("☑ ทุกแผ่นที่มีผัง", self._all_plans, "ทุกแผ่นที่อ่านพบห้อง"),
                               ("☐ ล้าง", self._no_sheets, "ไม่ใช้ทุกแผ่น")):
            b = QPushButton(text)
            b.setToolTip(tip_)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("แผ่นที่เลือก (Ctrl/Shift+คลิก) เป็น"))
        self.bulk_floor = QComboBox()
        self.bulk_floor.addItem("ไม่ใช้", None)
        for k in range(60):
            self.bulk_floor.addItem(f"ชั้น {k + 1}", k)
        self.bulk_floor.setCurrentIndex(1)
        row.addWidget(self.bulk_floor)
        b = QPushButton("ตั้ง")
        b.clicked.connect(self._set_selected)
        row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        t = _Sheets(len(pages), 5)
        t.setHorizontalHeaderLabels(["ใช้", "แผ่น", "ชื่อแผ่น · ชนิด", "ชั้น", "พบในแผ่น"])
        t.verticalHeader().hide()
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setWordWrap(True)
        hh = t.horizontalHeader()
        for c, mode in enumerate((QHeaderView.ResizeToContents, QHeaderView.ResizeToContents, QHeaderView.Stretch,
                                  QHeaderView.ResizeToContents, QHeaderView.Stretch)):
            hh.setSectionResizeMode(c, mode)
        t.verticalHeader().setDefaultSectionSize(64)
        self.listw = t
        self._thumbs = self._thumbnails(pages)
        for r, p in enumerate(pages):
            self._fill_sheet(r, p)
        t.itemChanged.connect(self._sheet_checked)
        lay.addWidget(t, 1)
        self.sheet_info = QLabel("")
        self.sheet_info.setWordWrap(True)
        self.sheet_info.setStyleSheet("color:#2E7D4F;")
        lay.addWidget(self.sheet_info)
        return w

    def _thumbnails(self, pages):
        """A small picture of every sheet (the pages of a big set told apart at a glance)."""
        from PySide6.QtGui import QImage, QPixmap
        out = {}
        try:
            import pymupdf
            with pymupdf.open(self.path) as doc:
                for p in pages:
                    pg = doc[p.index]
                    z = 110.0 / max(pg.rect.width, pg.rect.height, 1.0)
                    pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                    out[p.index] = QPixmap.fromImage(img)
        except Exception:                                    # noqa: BLE001 - pictures are a help, not a need
            pass
        return out

    def _fill_sheet(self, r, p):
        from PySide6.QtWidgets import QTableWidgetItem
        PP = self._PP
        t = self.listw
        t.blockSignals(True)
        use = QTableWidgetItem()
        use.setFlags(use.flags() | Qt.ItemIsUserCheckable)
        use.setCheckState(Qt.Checked if p.floor is not None else Qt.Unchecked)
        t.setItem(r, 0, use)
        pic = QTableWidgetItem(f"หน้า {p.index + 1}")
        if p.index in self._thumbs:
            pic.setData(Qt.DecorationRole, self._thumbs[p.index])
        t.setItem(r, 1, pic)
        kind = getattr(p, "kind", None) or PP.sheet_kind(p)
        code = PP.sheet_code(p)
        name = " · ".join(x for x in (code, (p.title or "")[:40], PP.SHEET_KINDS.get(kind, "")) if x)
        t.setItem(r, 2, QTableWidgetItem(name))
        cb = QComboBox()
        cb.addItem("—", None)
        for k in range(60):
            cb.addItem(f"ชั้น {k + 1}", k)
        cb.setCurrentIndex(max(cb.findData(p.floor), 0))
        cb.currentIndexChanged.connect(lambda _i, row=r, c=cb: self._row_floor(row, c.currentData()))
        t.setCellWidget(r, 3, cb)
        doors = sum(1 for o in p.openings if o["type"] == "door")
        found = [f"ห้อง {len(p.rooms)}" if p.rooms else "", f"ประตู {doors}" if doors else "",
                 f"หน้าต่าง {len(p.openings) - doors}" if len(p.openings) > doors else "",
                 f"ไฟฟ้า {len(p.elec)}" if p.elec else "", f"สุขภัณฑ์ {len(p.fixtures)}" if p.fixtures else "",
                 f"บันได {len(p.stairs)}" if p.stairs else "", f"แนวท่อ {len(p.runs)}" if p.runs else "",
                 "ภาพสแกน — ลากผังเอง" if p.raster else ""]
        t.setItem(r, 4, QTableWidgetItem(" · ".join(x for x in found if x) or "—"))
        t.blockSignals(False)

    def _row_floor(self, r, floor):
        if not 0 <= r < len(self.pages):
            return
        self.pages[r].floor = floor
        self._fill_sheet(r, self.pages[r])
        if r == self.listw.currentRow():
            self._show(r)
        self._sheet_summary()

    def _sheet_checked(self, item):
        if item.column() != 0:
            return
        r = item.row()
        p = self.pages[r]
        if item.checkState() == Qt.Checked and p.floor is None:
            f = self._PP._floor_of(p.title or "")
            used = {q.floor for q in self.pages if q.floor is not None and q.rooms}
            if f is None:
                f = 0
                while p.rooms and f in used:
                    f += 1
            self._row_floor(r, f)
        elif item.checkState() != Qt.Checked and p.floor is not None:
            self._row_floor(r, None)

    def _set_selected(self):
        rows = sorted({i.row() for i in self.listw.selectedIndexes()})
        for r in rows:
            self._row_floor(r, self.bulk_floor.currentData())

    def _auto_sheets(self):
        self._PP.auto_pick(self.pages)
        self._refill_sheets()

    def _all_plans(self):
        for p in self.pages:
            if p.rooms and p.floor is None:
                p.floor = self._PP._floor_of(p.title or "") or 0
        self._refill_sheets()

    def _no_sheets(self):
        for p in self.pages:
            p.floor = None
        self._refill_sheets()

    def _refill_sheets(self):
        for r, p in enumerate(self.pages):
            self._fill_sheet(r, p)
        self._show(self.listw.currentRow())
        self._sheet_summary()

    def _sheet_summary(self):
        """What the model is built of: each floor's sheets — and a floor with no plan said."""
        by: dict = {}
        for p in self.pages:
            if p.floor is not None:
                by.setdefault(p.floor, []).append(p)
        if not by:
            self.sheet_info.setText("ยังไม่ได้เลือกแผ่น — กด «✨ เลือกอัตโนมัติ» หรือติ๊ก ☑ แผ่นแปลนพื้น")
            return
        parts, gaps = [], []
        for f in range(max(by) + 1):
            ps = by.get(f, [])
            if not ps:
                gaps.append(f"ชั้น {f + 1}")
                continue
            plan = any(p.rooms for p in ps)
            parts.append(f"ชั้น {f + 1}: " + ", ".join(f"หน้า {p.index + 1}" for p in ps)
                         + ("" if plan else " (ยังไม่มีห้อง — ลากผังเอง)"))
        txt = f"จะขึ้นโมเดล {len(by)} ชั้น จาก {sum(len(v) for v in by.values())} แผ่น — " + " · ".join(parts)
        if gaps:
            txt += f" · ยังไม่มีแผ่น: {', '.join(gaps)} (โปรแกรมจะใช้ผังชั้นล่างให้)"
        self.sheet_info.setText(txt)

    def _spec_form(self, panel):
        """หลังคา → เสาเข็ม: what the plans do not show, typed from the drawing's sections and schedules — filled
        with what the building has now, the roof's shape guessed from the roof plan."""
        PP = self._PP
        d = panel.data()
        s_ = B.settings_of(d)
        lib = B.library_of(d)
        w = QWidget()
        f = QFormLayout(w)
        self.spec = {}
        self.spec_extra = {}
        self.spec_found = None              # None: not read yet (read on OK, ข3)
        # อ่านค่าจากแบบ (owner, 3 Dec «อ่านตั้งแต่เสาเข็มถึงหลังคา»): the sheets' own values put in the fields
        rd = QPushButton("🔎 อ่านค่าจากแบบ — เสาเข็ม ฐานราก ตอม่อ เสา คาน พื้น ระดับชั้น หลังคา")
        rd.setStyleSheet("QPushButton{background:#0F766E;color:white;font-weight:bold;padding:6px;border-radius:5px}")
        rd.setToolTip("อ่านหมายเลขแผ่น มาตราส่วน และค่าโครงสร้างจากแผ่น S / รูปด้าน / รูปตัด / รายการประกอบแบบ — "
                      "แบบที่ตัวอักษรเป็นเส้นอ่านจากภาพ (OCR) ใช้เวลาประมาณ 1–3 นาที")
        rd.clicked.connect(lambda _=False: self.read_spec())
        f.addRow(rd)
        self.spec_lbl = QLabel("กดปุ่มด้านบนให้โปรแกรมอ่านค่าจากแบบ หรือกรอกเองตามรูปตัดและตารางโครงสร้าง")
        self.spec_lbl.setWordWrap(True)
        self.spec_lbl.setStyleSheet("background:#ECFDF5;color:#065F46;border-radius:5px;padding:5px;")
        f.addRow(self.spec_lbl)
        roof = QComboBox()
        for k_, th in B.ROOF_TYPES.items():
            roof.addItem(th, k_)
        guess = PP.roof_guess(self.path, self.pages)
        self.roof_found = guess is not None
        roof.setCurrentIndex(max(roof.findData(guess or B.stored_settings(d).get("roof")), 0))
        self.spec["roof"] = roof
        f.addRow(PP.SPEC_FIELDS["roof"] + (" (จากแปลนหลังคา)" if guess else ""), roof)
        tile = QComboBox()
        for k_, t_ in CAT.ROOF_TILES.items():
            tile.addItem(t_["name"], k_)
        tile.setCurrentIndex(max(tile.findData(s_.get("tile")), 0))
        self.spec["tile"] = tile
        f.addRow(PP.SPEC_FIELDS["tile"], tile)
        for k_, lo, hi, st in (("pitch", 5, 60, 1), ("overhang", 0, 3, 0.05), ("floor_h", 2.4, 6, 0.05),
                               ("floor_lift", 0, 2, 0.05), ("slab_t", 0.08, 0.3, 0.01), ("col", 0.15, 0.6, 0.05),
                               ("stump", 0.15, 0.6, 0.05), ("footing_depth", 0.8, 4, 0.1)):
            sp = _spin(lo, hi, float(s_.get(k_, 0) or 0), st, 2, "")
            self.spec[k_] = sp
            f.addRow(PP.SPEC_FIELDS[k_], sp)
        for k_, mark in (("b", "B1"), ("gb", "GB1"), ("rb", "RB1")):
            e = QLineEdit(f"{float(lib[mark]['b']) * 100:g}×{float(lib[mark]['h']) * 100:g}")
            e.setPlaceholderText("ซม. เช่น 20×40")
            self.spec[k_] = e
            f.addRow(PP.SPEC_FIELDS[k_], e)
        F1 = lib["F1"]
        e = QLineEdit(f"{float(F1['w']) * 100:g}×{float(F1.get('l', F1['w'])) * 100:g}×{float(F1['t']) * 100:g}")
        e.setPlaceholderText("ซม. เช่น 120×120×35")
        self.spec["footing"] = e
        f.addRow(PP.SPEC_FIELDS["footing"], e)
        fd = QComboBox()
        for k_, th in (("auto", "ให้โปรแกรมเลือกตามดิน"), ("spread", "ฐานแผ่"), ("pile", "ฐานรากบนเสาเข็ม")):
            fd.addItem(th, k_)
        fd.setCurrentIndex(max(fd.findData(str(d.get("foundation") or "auto")), 0))
        self.spec["foundation"] = fd
        f.addRow(PP.SPEC_FIELDS["foundation"], fd)
        for k_, lo, hi, st, v in (("piles", 1, 9, 1, int(F1.get("piles") or 2)),
                                  ("pile_b", 0.12, 0.6, 0.01, float(F1.get("pile_b") or 0.18)),
                                  ("pile_len", 2, 30, 0.5, float(F1.get("pile_len") or 6.0))):
            sp = QSpinBox() if k_ == "piles" else _spin(lo, hi, v, st, 2, "")
            if k_ == "piles":
                sp.setRange(lo, hi)
                sp.setValue(v)
            self.spec[k_] = sp
            f.addRow(PP.SPEC_FIELDS[k_], sp)
        note = QLabel("กรอกตามรูปตัดและตารางโครงสร้างในแบบ (หน่วย ม. / ซม.) — ใช้กับทุกชั้นที่นำเข้า "
                      "แล้วโปรแกรมคำนวณตรวจสอบและแก้ให้ผ่านได้ตามปกติ")
        note.setWordWrap(True)
        f.addRow(note)
        from PySide6.QtWidgets import QScrollArea as _SA
        sa = _SA()
        sa.setWidget(w)
        sa.setWidgetResizable(True)
        return sa

    #: the fields the reader fills: key → the found value's key
    _READ_KEYS = ("pitch", "floor_h", "floor_lift", "slab_t", "col", "b", "gb", "rb", "footing", "foundation",
                  "pile_b", "pile_len")

    def read_spec(self, ocr=None) -> dict:
        """อ่านค่าจากแบบ: :mod:`core.wanic_spec_read` over the sheets (OCR where the letters are lines),
        the fields set from what it found, the label saying each value's page."""
        from core import wanic_spec_read as SR
        from core import wanic_ocr as O
        from PySide6.QtWidgets import QApplication, QProgressDialog
        box = None
        if not os.environ.get("WANIC_OFFLINE"):
            box = QProgressDialog("กำลังอ่านค่าจากแบบ…", "หยุด", 0, 100, self)
            box.setWindowTitle(TITLE)
            box.setMinimumDuration(0)
            box.setValue(0)

        def prog(i, n, what):
            if box is None:
                return True
            box.setLabelText(what)
            box.setValue(int(100 * i / max(1, n)))
            QApplication.processEvents()
            return not box.wasCanceled()
        before = [p.scale for p in self.pages]
        try:
            found = SR.read(self.path, self.pages, prog, ocr)
        except Exception as e:                           # noqa: BLE001 - said, never a crash
            found = {}
            self.spec_lbl.setText(f"อ่านค่าจากแบบไม่ได้: {e}")
        finally:
            if box is not None:
                box.close()
        self.spec_found = found
        # ข6: a plan read at 1:100 whose title block (OCR) gives another scale — read again at that scale
        redone = []
        for i_, (p_, old_) in enumerate(zip(list(self.pages), before)):
            if (abs(p_.scale - old_) > 1e-6 and not getattr(p_, "calibrated", False)
                    and p_.floor is not None):           # only the floor plans (not the 1:20 details)
                new_ = p_.scale
                p_.scale = old_
                self.pages[i_] = self._PP.reread(self.path, p_, new_)
                redone.append(f"หน้า {p_.index + 1} 1:{old_:g} → 1:{new_:g}")
        if redone:
            try:
                self._show(self.listw.currentRow())
            except Exception:                            # noqa: BLE001 - the view follows on the next pick
                pass
        cur = self.spec_values()
        new = SR.to_spec(found, cur)
        for k_ in self._READ_KEYS:
            w_ = self.spec.get(k_)
            if w_ is None or k_ not in new or new[k_] == cur.get(k_):
                continue
            if isinstance(w_, QComboBox):
                w_.setCurrentIndex(max(w_.findData(new[k_]), 0))
            elif isinstance(w_, QLineEdit):
                w_.setText(str(new[k_]))
            else:
                w_.setValue(float(new[k_]))
            w_.setStyleSheet("background:#D1FAE5; color:#064E3B; font-weight:bold;")
        for k_ in ("fc", "fy"):
            if k_ in found:
                self.spec_extra[k_] = found[k_]["value"]
        # ข4: each footing size at its column of the footing plan
        at_txt = ""
        if found.get("footing_at"):
            try:
                rel = self._PP.footing_labels(self.path, found["footing_at"]["page"] - 1,
                                              found["footing_at"]["value"])
            except Exception:                            # noqa: BLE001 - one size for all, as before
                rel = []
            if rel:
                self.spec_extra["footing_at"] = rel
                if found.get("footing_t_by"):
                    self.spec_extra["footing_t_by"] = [(a, b, t) for (a, b), t in found["footing_t_by"]["value"].items()]
                at_txt = (f"• ฐานรากรายตำแหน่ง: {len(rel)} ต้น "
                          f"{len({(w, l) for _x, _y, w, l in rel})} ขนาด (หน้า {found['footing_at']['page']})")
        names = {"pile_b": "เสาเข็มขนาด", "pile_len": "เสาเข็มยาว", "footing_wl": "ฐานราก", "col": "เสา",
                 "gb": "คานคอดิน", "b": "คาน", "footing_t": "ฐานรากหนา", "footing_t_by": "ความหนาฐานรากแต่ละขนาด", "rb": "คานหลังคา", "slab_t": "พื้นหนา", "floor_lift": "พื้นชั้น 1",
                 "floor_h": "ความสูงชั้น", "pitch": "ความชันหลังคา", "fc": "คอนกรีต fc′ (กก./ตร.ซม.)",
                 "fy": "เหล็ก fy (กก./ตร.ซม.)", "sections": "หน้าตัดคาน", "levels": "ระดับในรูปด้าน/รูปตัด"}
        lines = []
        for k_, nm in names.items():
            if k_ in found:
                v = found[k_]
                pg = f" (หน้า {v['page']})" if v.get("page", 0) > 0 else ""
                val = v["value"]
                if k_ in ("footing_wl", "footing_t_by") or k_ in ("sections", "levels"):
                    val = v["text"]
                lines.append(f"• {nm}: {val}{pg}")
        if at_txt:
            lines.append(at_txt)
        coded = sum(1 for p in self.pages if getattr(p, "code", ""))
        miss = [nm for k_, nm in (("pile_b", "เสาเข็ม"), ("footing_wl", "ฐานราก"), ("col", "เสา"),
                                  ("b", "คาน"), ("floor_h", "ความสูงชั้น")) if k_ not in found]
        head = (f"อ่านจากแบบได้ {len(lines)} รายการ · หมายเลขแผ่น {coded} แผ่น"
                + ("" if O.available() else " · (เครื่องนี้ไม่มีตัวอ่าน OCR — อ่านได้เฉพาะแบบที่มีตัวอักษร)"))
        if redone:
            head += "\nอ่านแปลนใหม่ตามมาตราส่วนในหัวกระดาษ: " + ", ".join(redone)
        self.spec_lbl.setText(head + "\n" + "\n".join(lines)
                              + ("\nยังไม่พบในแบบ: " + ", ".join(miss) + " — ใช้ค่าในช่อง (ตรวจ/แก้ได้)" if miss else "")
                              + "\nช่องสีเขียว = ค่าที่อ่านจากแบบ ตรวจก่อนกด OK")
        if hasattr(self, "_refill_sheets"):
            try:
                self._refill_sheets()
            except Exception:                            # noqa: BLE001 - the list follows on the next change
                pass
        return found

    def spec_values(self) -> dict:
        out = dict(getattr(self, "spec_extra", {}) or {})
        for k_, w in self.spec.items():
            if isinstance(w, QComboBox):
                out[k_] = w.currentData()
            elif isinstance(w, QLineEdit):
                out[k_] = w.text()
            else:
                out[k_] = w.value()
        return out

    # ---- state -------------------------------------------------------------------------------
    def tool(self) -> str:
        b = self.tool_group.checkedButton()
        return b.property("tool") if b is not None else "room"

    def page(self):
        i = self.listw.currentRow()
        return self.pages[i] if 0 <= i < len(self.pages) else None

    def assign(self) -> dict:
        return {p.index: p.floor for p in self.pages
                if p.rooms or p.elec or p.fixtures or p.stairs or p.runs}

    def accept(self):
        if not any(p.rooms and p.floor is not None for p in self.pages):
            QMessageBox.information(self, TITLE, "ยังไม่มีแผ่นแปลนพื้นที่เลือกเป็นชั้น — ติ๊ก ☑ แผ่นในแท็บ «📑 เลือกแผ่น» (หรือกด «✨ เลือกอัตโนมัติ») หรือลากห้องบนแบบก่อน")
            return
        # ข3 (owner 3 Dec): the values read from the drawing without a press — once, before the build
        if getattr(self, "spec_found", None) is None and self.auto_read_spec():
            try:
                self.read_spec()
            except Exception:                            # noqa: BLE001 - the fields as they are
                pass
            # ข2: the rooms still called «ห้อง» named from the Thai written in them (lettering as lines)
            from core import wanic_ocr as O
            if O.thai_available():
                for p_ in self.pages:
                    if p_.floor is not None and p_.rooms and not getattr(p_, "has_text", False):
                        try:
                            self._PP.name_rooms_thai(self.path, p_)
                        except Exception:                # noqa: BLE001 - the names as they are
                            pass
        super().accept()

    def auto_read_spec(self) -> bool:
        """Read on OK when the user did not press «อ่านค่าจากแบบ»: always in the app; in a test only with
        WANIC_SPEC_AUTO (the OCR takes a minute on a full set)."""
        if os.environ.get("WANIC_OFFLINE"):
            return bool(os.environ.get("WANIC_SPEC_AUTO"))
        return True

    def _set_floor(self, _i):
        p = self.page()
        if p is not None:
            p.floor = self.floor_cb.currentData()
            self._refresh_line()

    def _refresh_line(self):
        p = self.page()
        if p is None:
            return
        i = self.listw.currentRow()
        if 0 <= i < len(self.pages):
            self._fill_sheet(i, p)
            self._sheet_summary()
        self.scale_lbl.setText(f"1:{p.scale:,.1f}" + ("" if getattr(p, "calibrated", False) or p.rooms else
                                                      " (ยังไม่ได้ตั้ง — ใช้ «ตั้งมาตราส่วน»)"))
        notes = [n for n in p.notes if not (p.rooms and n.startswith("ไม่พบห้อง"))]
        self.info.setText("\n".join(notes[-2:]))
        self.view.update()

    def _show(self, i):
        p = self.page()
        if p is None:
            return
        self.floor_cb.blockSignals(True)
        self.floor_cb.setCurrentIndex(max(self.floor_cb.findData(p.floor), 0))
        self.floor_cb.blockSignals(False)
        self.view.load(self.path, p)
        self._refresh_line()

    # ---- edits from the view (shown-page points) -----------------------------------------------------
    def k(self, p) -> float:
        return self._PP.PT_M * p.scale

    def to_m(self, p, x, y):
        return x * self.k(p), (self.view.H - y) * self.k(p)

    def add_room(self, a, b):
        p = self.page()
        (x0, y0), (x1, y1) = self.to_m(p, *a), self.to_m(p, *b)
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return
        name = self.room_name.currentText().strip() or "ห้อง"
        if not getattr(p, "is_auto", False):
            # traced by hand: the edges on 5 cm from the first room's corner (drawings are dimensioned so),
            # and onto an edge of a room already traced when within 12 cm — rooms meet line on line
            o = (p.rooms[0]["x"], p.rooms[0]["y"]) if p.rooms else (x0, y0)
            ex = sorted({v for r in p.rooms for v in (r["x"], r["x"] + r["w"])})
            ey = sorted({v for r in p.rooms for v in (r["y"], r["y"] + r["d"])})

            gxs, gys = self.grid_lines()
            ex = sorted(set(ex) | set(gxs))
            ey = sorted(set(ey) | set(gys))

            def fix(v, org, edges):
                near = min(edges, key=lambda e: abs(e - v), default=None)
                if near is not None and abs(near - v) <= 0.12:
                    return near
                return org + round((v - org) / 0.05) * 0.05
            x0, x1 = fix(x0, o[0], ex), fix(x1, o[0], ex)
            y0, y1 = fix(y0, o[1], ey), fix(y1, o[1], ey)
        p.rooms.append({"name": name, "x": round(x0, 3), "y": round(y0, 3),
                        "w": round(x1 - x0, 3), "d": round(y1 - y0, 3)})
        if p.floor is None:
            used = {q.floor for q in self.pages if q is not p and q.rooms}
            p.floor = next(k for k in range(20) if k not in used)
            self._show(self.listw.currentRow())
        self._refresh_line()

    def add_opening(self, pt, kind):
        p = self.page()
        x, y = self.to_m(p, *pt)
        best = None
        for r in p.rooms:                                   # the nearest room edge
            x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"]
            for ex, ey, d_ in ((min(max(x, x0), x1), y0, abs(y - y0)), (min(max(x, x0), x1), y1, abs(y - y1)),
                               (x0, min(max(y, y0), y1), abs(x - x0)), (x1, min(max(y, y0), y1), abs(x - x1))):
                if best is None or d_ < best[2]:
                    best = (ex, ey, d_)
        if best is None or best[2] > 0.6:
            self.info.setText("คลิกให้ใกล้ขอบห้อง (ลากห้องก่อน)")
            return
        w = self.open_w.value() if kind == "door" or self.open_w.value() != 0.9 else 1.2
        style = ("D1" if w >= 0.85 else "D2" if w >= 0.75 else "D3") if kind == "door" else "W1"
        p.openings.append({"type": kind, "style": style, "x": round(best[0], 3), "y": round(best[1], 3),
                           "w": round(w, 2), "h": 2.0 if kind == "door" else 1.1})
        self._refresh_line()

    def run_point(self, pt):
        """One more point of the run being traced (a new run on the first)."""
        p = self.page()
        x, y = self.to_m(p, *pt)
        cur = getattr(self, "_run", None)
        if cur is None or cur.get("page") is not p:
            cur = {"page": p, "type": self.run_kind.currentData(), "pts": []}
            self._run = cur
        if cur["pts"]:                                   # square to the last point, as pipes are laid
            lx, ly = cur["pts"][-1]
            if abs(x - lx) < abs(y - ly) * 0.27:
                x = lx
            elif abs(y - ly) < abs(x - lx) * 0.27:
                y = ly
        cur["pts"].append([round(x, 3), round(y, 3)])
        self.view.update()

    def run_end(self):
        """The run being traced finished (right click): kept when it has two points or more."""
        cur = getattr(self, "_run", None)
        self._run = None
        if cur and len(cur["pts"]) >= 2:
            cur["page"].runs.append({"type": cur["type"], "pts": cur["pts"]})
            self._refresh_line()
            return True
        return False

    def add_stair(self, a, b, kind=None):
        """A stair dragged over its symbol from the first step towards the way up: its middle, the way up,
        its width (the drag's short side); a long narrow one straight, a squat one two flights (U)."""
        p = self.page()
        (x0, y0), (x1, y1) = self.to_m(p, *a), self.to_m(p, *b)
        dx_, dy_ = x1 - x0, y1 - y0
        L, W_ = max(abs(dx_), abs(dy_)), min(abs(dx_), abs(dy_))
        if L < 1.0 or W_ < 0.6:
            self.info.setText("ลากบันไดให้คลุมทั้งชุด (ยาว ≥ 1.0 ม. กว้าง ≥ 0.6 ม.)")
            return
        up = (0 if dx_ > 0 else 2) if abs(dx_) >= abs(dy_) else (1 if dy_ > 0 else 3)
        typ = kind or ("straight" if L >= 2.2 * W_ else "U")
        w = W_ if typ == "straight" else W_ / 2
        p.stairs.append({"x": round((x0 + x1) / 2, 3), "y": round((y0 + y1) / 2, 3), "dir": up,
                         "w": round(min(max(w, 0.8), 2.0), 2), "type": typ})
        self._refresh_line()

    def add_elec(self, pt, kind=None, like=None):
        p = self.page()
        kind = kind or self.elec_kind.currentData()
        x, y = self.to_m(p, *pt)
        self._put(p, "elec", kind, x, y)
        if self.auto_like.isChecked() if like is None else like:
            self._find_like(p, pt, "elec", kind, 0.25)
        self._refresh_line()

    def add_fixture(self, pt, code=None, like=None):
        """A fitting / piece of furniture at the symbol's middle; it stands against the room's nearest wall
        (along it), as the model places them."""
        p = self.page()
        code = code or self.fx_kind.currentData()
        x, y = self.to_m(p, *pt)
        self._put(p, "fixture", code, x, y)
        if self.auto_like.isChecked() if like is None else like:
            spec = CAT.SANITARY.get(code) or CAT.DECOR.get(code)
            size = max(float(spec[3]), float(spec[4])) if spec and code in CAT.SANITARY else \
                max(float(spec[1]), float(spec[2])) if spec else 0.6
            self._find_like(p, pt, "fixture", code, min(max(0.55 * size, 0.25), 1.3))
        self._refresh_line()

    def _put(self, p, what, kind, x, y) -> bool:
        """One item on page ``p`` (building metres) unless the same kind is already there."""
        lst = p.elec if what == "elec" else p.fixtures
        if any(it["type"] == kind and math.hypot(it["x"] - x, it["y"] - y) < 0.25 for it in lst):
            return False
        if what == "elec":
            lst.append({"type": kind, "x": round(x, 3), "y": round(y, 3)})
            return True
        r = next((r for r in p.rooms if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["d"]), None)
        dir_ = 0
        if r is not None:
            dy_ = min(y - r["y"], r["y"] + r["d"] - y)
            dx_ = min(x - r["x"], r["x"] + r["w"] - x)
            dir_ = 0 if dy_ <= dx_ else 1                    # its long side along the nearer wall
        lst.append({"type": kind, "x": round(x, 3), "y": round(y, 3), "dir": dir_})
        return True

    def _segs(self, p):
        """The page's line pieces, read once (item 2: «อ่านสัญลักษณ์อัตโนมัติ»)."""
        from core import wanic_pdfsym as SY
        cache = self.__dict__.setdefault("_sym_cache", {})
        if p.index not in cache:
            cache[p.index] = SY.Index(SY.page_segments(self.path, p.index))
        return cache[p.index]

    def _find_like(self, p, pt, what, kind, radius_m):
        """The symbol under the point as a template; the same symbol everywhere on this page and on every page
        chosen as a floor — each copy gets the same item."""
        from core import wanic_pdfsym as SY
        k0 = self.k(p)
        tpl = SY.template(self._segs(p), pt[0], pt[1], radius_m / k0)
        if len(tpl) < 3:
            self.info.setText("ไม่พบเส้นของสัญลักษณ์ตรงจุดที่วาง — วางเฉพาะจุดนี้")
            return 0
        n = 0
        pages = [q for q in self.pages if q is p or (q.floor is not None and not q.raster)]
        import pymupdf
        with pymupdf.open(self.path) as doc:
            heights = {q.index: doc[q.index].rect.height for q in pages}
        for q in pages:
            Hq = heights[q.index]
            for (x, y, _th) in SY.find_like(self._segs(q), tpl, 0.85):
                kq = self.k(q)
                n += self._put(q, what, kind, x * kq, (Hq - y) * kq)
        self.info.setText(f"🔎 พบสัญลักษณ์เดียวกันอีก {n} ตำแหน่ง ใน {len(pages)} หน้า — วางให้แล้ว (คลิกขวาลบที่ไม่ใช่)")
        return n

    def remove_at(self, pt):
        p = self.page()
        x, y = self.to_m(p, *pt)
        for rn in list(p.runs):                             # a run under the pointer
            for (ax, ay), (bx, by) in zip(rn["pts"], rn["pts"][1:]):
                L2 = (bx - ax) ** 2 + (by - ay) ** 2 or 1e-9
                t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L2))
                if math.hypot(x - ax - (bx - ax) * t, y - ay - (by - ay) * t) <= 0.15:
                    p.runs.remove(rn)
                    self._refresh_line()
                    return
        for lst in (p.elec, p.fixtures, p.stairs):        # the small things first
            for it in list(lst):
                if math.hypot(it["x"] - x, it["y"] - y) <= (0.6 if lst is p.stairs else 0.3):
                    lst.remove(it)
                    self._refresh_line()
                    return
        for o in list(p.openings):
            if math.hypot(o["x"] - x, o["y"] - y) <= max(o["w"] / 2, 0.3):
                p.openings.remove(o)
                self._refresh_line()
                return
        for r in reversed(list(p.rooms)):
            if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["d"]:
                p.rooms.remove(r)
                self._refresh_line()
                return

    def edit_at(self, pt, values=None):
        """Double click on a room: its name and its exact size typed from the drawing's dimensions (the left
        and bottom edges stay)."""
        p = self.page()
        x, y = self.to_m(p, *pt)
        r = next((r for r in reversed(p.rooms) if r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["d"]),
                 None)
        if r is None:
            return
        if values is None:
            dlg = QDialog(self)
            dlg.setWindowTitle("แก้ไขห้อง")
            fl = QFormLayout(dlg)
            nm = QLineEdit(r["name"])
            ww = _spin(0.5, 50.0, r["w"], 0.05, 2)
            dd = _spin(0.5, 50.0, r["d"], 0.05, 2)
            fl.addRow("ชื่อห้อง", nm)
            fl.addRow("กว้าง (ตามแบบ)", ww)
            fl.addRow("ลึก (ตามแบบ)", dd)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            fl.addRow(bb)
            if dlg.exec() != QDialog.Accepted:
                return
            values = (nm.text().strip() or r["name"], ww.value(), dd.value())
        r["name"], r["w"], r["d"] = values[0], round(float(values[1]), 3), round(float(values[2]), 3)
        self._refresh_line()

    def grid_lines(self):
        """(xs, ys) of the typed grid in building metres from the page's ⊕ point, or ([], [])."""
        p = self.page()
        ref = getattr(p, "ref", None)
        if not ref:
            return [], []

        def run(text, start):
            out = [start]
            for t in re.split(r"[\s,;]+", text.strip()):
                try:
                    v = float(t)
                except ValueError:
                    continue
                if v > 0:
                    out.append(out[-1] + v)
            return out if len(out) > 1 else []
        return run(self.grid_x.text(), ref[0]), run(self.grid_y.text(), ref[1])

    def set_ref(self, pt):
        p = self.page()
        p.ref = self.to_m(p, *pt)
        self._refresh_line()

    def calibrate(self, a, b, metres=None):
        """Two points of a known dimension → the page's scale; what was traced keeps its place on the paper."""
        p = self.page()
        d_pt = math.dist(a, b)
        if d_pt < 3:
            return
        if metres is None:
            from PySide6.QtWidgets import QInputDialog
            metres, ok = QInputDialog.getDouble(self, "ตั้งมาตราส่วน", "ระยะจริงระหว่าง 2 จุด (ม.) เช่น กริด 1–3:",
                                                3.0, 0.1, 500.0, 2)
            if not ok:
                return
        new = metres / (d_pt * self._PP.PT_M)
        f = new / p.scale
        for r in p.rooms:
            for k_ in ("x", "y", "w", "d"):
                r[k_] = round(r[k_] * f, 3)
        for o in p.openings:
            for k_ in ("x", "y"):
                o[k_] = round(o[k_] * f, 3)
            o["w"] = round(o["w"] * f, 2) if o.get("auto") else o["w"]
        for it in p.elec + p.fixtures + p.stairs:
            it["x"], it["y"] = round(it["x"] * f, 3), round(it["y"] * f, 3)
        for rn in p.runs:
            rn["pts"] = [[round(x_ * f, 3), round(y_ * f, 3)] for x_, y_ in rn["pts"]]
        if getattr(p, "ref", None):
            p.ref = (p.ref[0] * f, p.ref[1] * f)
        p.scale = new
        p.calibrated = True
        # the same scale for the other pages not set by hand (one set, one scale)
        for q in self.pages:
            if q is not p and not getattr(q, "calibrated", False) and not q.rooms:
                q.scale = new
        p.notes.append(f"มาตราส่วนจากระยะ {metres:g} ม. = 1:{new:,.1f}")
        self._refresh_line()


class _PdfTraceView(QWidget):
    """The page's picture, what was read / traced over it, and the mouse for the dialog's tools."""

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.img = None
        self.H = 1.0
        self.dpi = 100
        self.zoom = 1.0
        self.off = QPointF(0, 0)
        self.snap_x, self.snap_y = [], []
        self._drag = None
        self._pan = None
        self._clicks = []
        self.setMouseTracking(True)
        self.setMinimumSize(600, 500)
        self._hover = None

    def load(self, path, page):
        """The page rendered upright, and the drawing's own axis lines for snapping (shown-page points)."""
        from PySide6.QtGui import QImage
        self.page = page
        try:
            import pymupdf
            with pymupdf.open(path) as doc:
                pg = doc[page.index]
                self.H = pg.rect.height
                self.dpi = 110 if pg.rect.width < 1800 else 70
                pix = pg.get_pixmap(dpi=self.dpi)
                self.img = QImage(pix.samples, pix.width, pix.height, pix.stride,
                                  QImage.Format_RGB888 if pix.n == 3 else QImage.Format_RGBA8888).copy()
                M = pg.rotation_matrix
                xs, ys = set(), set()
                for d in pg.get_drawings():
                    for it in d.get("items") or []:
                        if it[0] != "l":
                            continue
                        a, b = it[1] * M, it[2] * M
                        if abs(a.x - b.x) < 0.05 and abs(a.y - b.y) > 4:
                            xs.add(round(a.x, 1))
                        elif abs(a.y - b.y) < 0.05 and abs(a.x - b.x) > 4:
                            ys.add(round(a.y, 1))
                self.snap_x, self.snap_y = sorted(xs), sorted(ys)
                # first choice: the walls' centre lines (the middle of each double line) — a room dragged
                # onto them sits on the grid exactly as drawn
                km = self.dlg.k(page)
                self.wall_x = sorted({round(w.c / km, 1) for w in page.walls if w.axis == "y"})
                self.wall_y = sorted({round(self.H - w.c / km, 1) for w in page.walls if w.axis == "x"})
        except Exception:                                  # noqa: BLE001 - shown blank
            self.img = None
        self.fit()

    def fit(self):
        if self.img is None:
            return
        s = self.img.width() / (self.H * 0 + self.img.width()) if self.img.width() else 1.0
        _ = s
        self.zoom = min(self.width() / max(self.img.width(), 1), self.height() / max(self.img.height(), 1))
        self.off = QPointF(0, 0)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.zoom <= 0:
            self.fit()

    # page points ↔ widget pixels
    def _ppx(self) -> float:
        return self.dpi / 72.0 * self.zoom

    def to_w(self, x, y) -> QPointF:
        k = self._ppx()
        return QPointF(x * k + self.off.x(), y * k + self.off.y())

    def to_pt(self, pos):
        k = self._ppx()
        return ((pos.x() - self.off.x()) / k, (pos.y() - self.off.y()) / k)

    def snapped(self, pos):
        x, y = self.to_pt(pos)
        tol = 7.0 / self._ppx()

        def near(v, arr):
            if not arr:
                return v
            import bisect
            i = bisect.bisect_left(arr, v)
            best = min((arr[j] for j in (i - 1, i) if 0 <= j < len(arr)), key=lambda q: abs(q - v))
            return best if abs(best - v) <= tol else v
        gx_m, gy_m = self.dlg.grid_lines()
        if gx_m or gy_m:                                    # the typed grid first: exact as dimensioned
            km = self.dlg.k(self.page)
            gx = sorted(v / km for v in gx_m)
            gy = sorted(self.H - v / km for v in gy_m)
            tol2 = 0.35 / km
            sx = min(gx, key=lambda q: abs(q - x), default=None)
            sy = min(gy, key=lambda q: abs(q - y), default=None)
            if sx is not None and abs(sx - x) <= tol2:
                x_ = sx
            else:
                x_ = None
            if sy is not None and abs(sy - y) <= tol2:
                y_ = sy
            else:
                y_ = None
            if x_ is not None or y_ is not None:
                return (x_ if x_ is not None else near(x, self.snap_x)), (y_ if y_ is not None else near(y, self.snap_y))
        wx = near(x, getattr(self, "wall_x", []))
        wy = near(y, getattr(self, "wall_y", []))
        return (wx if wx != x else near(x, self.snap_x)), (wy if wy != y else near(y, self.snap_y))

    # ---- painting ------------------------------------------------------------------------------
    def paintEvent(self, _e):
        from PySide6.QtGui import QColor, QFont, QPainter, QPen
        qp = QPainter(self)
        qp.fillRect(self.rect(), QColor(70, 70, 74))
        if self.img is None:
            qp.end()
            return
        k = self._ppx()
        qp.save()
        qp.translate(self.off)
        qp.scale(self.zoom, self.zoom)
        qp.drawImage(0, 0, self.img)
        qp.restore()
        p = self.page
        km = self.dlg.k(p)

        def W(xm, ym):                                      # building metres → widget
            return self.to_w(xm / km, self.H - ym / km)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setFont(QFont("Tahoma", 9, QFont.Bold))
        for r in p.rooms:
            a, b = W(r["x"], r["y"] + r["d"]), W(r["x"] + r["w"], r["y"])
            rr = QRectF(a, b).normalized()
            qp.fillRect(rr, QColor(255, 80, 80, 45))
            qp.setPen(QPen(QColor(220, 40, 40), 2))
            qp.drawRect(rr)
            qp.drawText(rr.adjusted(4, 2, 0, 0), Qt.AlignLeft | Qt.AlignTop,
                        f"{r['name']}\n{r['w']:.2f}×{r['d']:.2f}")
        for o in p.openings:
            c = W(o["x"], o["y"])
            qp.setPen(QPen(QColor(30, 110, 230) if o["type"] == "door" else QColor(20, 150, 70), 4))
            qp.drawEllipse(c, 6, 6)
        gx_m, gy_m = self.dlg.grid_lines()
        if gx_m or gy_m:
            qp.setPen(QPen(QColor(0, 150, 220), 1, Qt.DashDotLine))
            for i, v in enumerate(gx_m):
                a, b_ = W(v, min(gy_m or [0]) - 1.5), W(v, max(gy_m or [0]) + 1.5)
                qp.drawLine(a, b_)
                qp.drawText(a + QPointF(-4, 14), str(i + 1))
            for j, v in enumerate(gy_m):
                a, b_ = W(min(gx_m or [0]) - 1.5, v), W(max(gx_m or [0]) + 1.5, v)
                qp.drawLine(a, b_)
                qp.drawText(a + QPointF(-14, 4), chr(ord("A") + j))
        qp.setFont(QFont("Tahoma", 8, QFont.Bold))
        for el in p.elec:
            c = W(el["x"], el["y"])
            qp.setPen(QPen(QColor(230, 150, 0), 2))
            qp.setBrush(QColor(255, 230, 120, 200))
            qp.drawEllipse(c, 7, 7)
            qp.setBrush(Qt.NoBrush)
            qp.setPen(QPen(QColor(80, 40, 0), 1))
            qp.drawText(QRectF(c.x() - 9, c.y() - 7, 18, 14), Qt.AlignCenter, self.dlg.MARK.get(el["type"], "?"))
        from core import wanic_runs as RN
        runs = list(p.runs) + ([getattr(self.dlg, "_run")] if getattr(self.dlg, "_run", None) and
                               self.dlg._run.get("page") is p else [])
        for rn in runs:
            col = RN.RUN_TYPES[rn["type"]][2]
            qp.setPen(QPen(QColor(int(col[0] * 255), int(col[1] * 255), int(col[2] * 255)), 3))
            pts_ = [W(x_, y_) for x_, y_ in rn["pts"]]
            for a_, b_ in zip(pts_, pts_[1:]):
                qp.drawLine(a_, b_)
            if pts_:
                qp.drawText(pts_[0] + QPointF(4, -4), RN.LABEL[rn["type"]])
        for st in p.stairs:
            c = W(st["x"], st["y"])
            qp.setPen(QPen(QColor(120, 60, 200), 2))
            qp.drawText(QRectF(c.x() - 30, c.y() - 9, 60, 18), Qt.AlignCenter,
                        f"🪜 {'→↑←↓'[st['dir']]} {st['w']:.2f}")
        for fx in p.fixtures:
            c = W(fx["x"], fx["y"])
            qp.setPen(QPen(QColor(0, 140, 160), 2))
            qp.setBrush(QColor(160, 230, 240, 190))
            qp.drawRect(QRectF(c.x() - 9, c.y() - 7, 18, 14))
            qp.setBrush(Qt.NoBrush)
            qp.setPen(QPen(QColor(0, 60, 70), 1))
            qp.drawText(QRectF(c.x() - 14, c.y() - 7, 28, 14), Qt.AlignCenter, str(fx["type"])[:3])
        if getattr(p, "ref", None):
            c = W(*p.ref)
            qp.setPen(QPen(QColor(200, 0, 200), 2))
            qp.drawLine(c + QPointF(-10, 0), c + QPointF(10, 0))
            qp.drawLine(c + QPointF(0, -10), c + QPointF(0, 10))
            qp.drawEllipse(c, 6, 6)
        if self._drag is not None and self._hover is not None:
            a = self.to_w(*self._drag)
            b = self.to_w(*self._hover)
            qp.setPen(QPen(QColor(255, 140, 0), 2, Qt.DashLine))
            if self.dlg.tool() == "scale":
                qp.drawLine(a, b)
            else:
                qp.drawRect(QRectF(a, b).normalized())
        if self._hover is not None:
            h = self.to_w(*self._hover)
            qp.setPen(QPen(QColor(255, 140, 0), 1))
            qp.drawLine(h + QPointF(-8, 0), h + QPointF(8, 0))
            qp.drawLine(h + QPointF(0, -8), h + QPointF(0, 8))
        _ = k
        qp.end()

    # ---- mouse -------------------------------------------------------------------------------
    def wheelEvent(self, e):
        f = 1.2 if e.angleDelta().y() > 0 else 1 / 1.2
        pos = e.position()
        before = self.to_pt(pos)
        self.zoom *= f
        k = self._ppx()
        self.off = QPointF(pos.x() - before[0] * k, pos.y() - before[1] * k)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and e.modifiers() & Qt.ShiftModifier):
            self._pan = (e.position(), QPointF(self.off))
            return
        if e.button() == Qt.RightButton:
            if self.dlg.tool() == "run" and getattr(self.dlg, "_run", None):
                self.dlg.run_end()                         # right click ends the run being traced
            else:
                self.dlg.remove_at(self.to_pt(e.position()))
            self.update()
            return
        if e.button() != Qt.LeftButton:
            return
        pt = self.snapped(e.position())
        t = self.dlg.tool()
        if t in ("door", "window"):
            self.dlg.add_opening(pt, t)
        elif t == "elec":
            self.dlg.add_elec(self.to_pt(e.position()))        # where the symbol is, not snapped to lines
        elif t == "fixture":
            self.dlg.add_fixture(self.to_pt(e.position()))
        elif t == "run":
            self.dlg.run_point(pt)
        elif t == "ref":
            self.dlg.set_ref(pt)
        else:
            self._drag = pt
        self.update()

    def mouseMoveEvent(self, e):
        if self._pan is not None:
            p0, o0 = self._pan
            self.off = o0 + (e.position() - p0)
            self.update()
            return
        self._hover = self.snapped(e.position())
        self.update()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = None
            self.dlg.edit_at(self.to_pt(e.position()))

    def mouseReleaseEvent(self, e):
        if self._pan is not None:
            self._pan = None
            return
        if self._drag is None or e.button() != Qt.LeftButton:
            return
        b = self.snapped(e.position())
        a, self._drag = self._drag, None
        if self.dlg.tool() == "scale":
            self.dlg.calibrate(a, b)
        elif self.dlg.tool() == "stair":
            self.dlg.add_stair(a, b)
        else:
            self.dlg.add_room(a, b)
        self.update()


class _LotPreview(QWidget):
    """The lot, its road edge and the building as placed, to scale — drag the building to move it (the setbacks
    follow); in the «คลิกตามแปลงบนภาพโฉนด» mode the deed's photo, clicked peg by peg."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(340, 380)
        self.dlg = parent
        self.lot, self.bbox = None, None
        self._map = None                      # (e0, n0, k) of the plan view
        self._img = None
        self._img_path = ""
        self._drag = None

    def set(self, lot, bbox):
        self.lot, self.bbox = lot, bbox
        self.update()

    def _tracing(self):
        return self.dlg is not None and self.dlg.mode.currentData() == "trace"

    def _image(self):
        path = self.dlg.img.text().strip() if self.dlg is not None else ""
        if path != self._img_path:
            self._img_path = path
            self._img = QImage(path) if path else None
            if self._img is not None and self._img.isNull():
                self._img = None
        return self._img

    def _img_rect(self, im):
        k = min((self.width() - 10) / im.width(), (self.height() - 30) / im.height())
        return 5.0, 25.0, k

    def mousePressEvent(self, ev):
        pos = ev.position()
        if self._tracing():
            im = self._image()
            if im is None:
                return
            ox, oy, k = self._img_rect(im)
            x, y = (pos.x() - ox) / k, (pos.y() - oy) / k
            if 0 <= x <= im.width() and 0 <= y <= im.height():
                self.dlg.add_trace(x, y, ev.button() == Qt.RightButton)
            return
        if ev.button() == Qt.LeftButton and self._map is not None:
            self._drag = pos
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        if self._drag is None or self._map is None:
            return
        pos = ev.position()
        k = self._map[2]
        de, dn = (pos.x() - self._drag.x()) / k, -(pos.y() - self._drag.y()) / k
        if abs(de) + abs(dn) >= 0.05:
            self._drag = pos
            self.dlg.nudge(round(de / 0.05) * 0.05, round(dn / 0.05) * 0.05)

    def mouseReleaseEvent(self, _ev):
        self._drag = None
        self.unsetCursor()

    def paintEvent(self, _ev):
        from PySide6.QtGui import QPainter, QPolygonF
        from core import wanic_site as SI
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#FBFAF6"))
        if self._tracing():
            im = self._image()
            if im is None:
                p.drawText(self.rect(), Qt.AlignCenter, "เลือกภาพโฉนดก่อน (ปุ่ม «เลือกภาพโฉนด…»)")
                return
            ox, oy, k = self._img_rect(im)
            p.drawImage(QRectF(ox, oy, im.width() * k, im.height() * k), im)
            pts = [QPointF(ox + x * k, oy + y * k) for x, y in self.dlg.trace_px]
            p.setPen(QPen(QColor("#DC2626"), 2))
            if len(pts) >= 2:
                p.drawPolyline(QPolygonF(pts + ([pts[0]] if len(pts) >= 3 else [])))
            for i, q in enumerate(pts):
                p.setBrush(QColor("#DC2626"))
                p.drawEllipse(q, 4, 4)
                p.drawText(q + QPointF(6, -6), str(i + 1))
            p.setBrush(Qt.NoBrush)
            p.setPen(QColor("#111827"))
            p.drawText(QPointF(8, 16), f"คลิกมุมแปลงตามลำดับหมุด · คลิกขวาลบจุดล่าสุด ({len(pts)} จุด)")
            return
        if not self.lot:
            self._map = None
            p.drawText(self.rect(), Qt.AlignCenter, "ตัวอย่างผังบริเวณ")
            return
        s = {"origin": tuple(self.lot["origin"]), "rot": self.lot["rot"]}
        lot = [tuple(q) for q in self.lot["pts"]]
        x0, y0, x1, y1 = self.bbox
        bld = [SI.to_survey(s, q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        allp = lot + bld
        e0, e1 = min(q[0] for q in allp), max(q[0] for q in allp)
        n0, n1 = min(q[1] for q in allp), max(q[1] for q in allp)
        k = min((self.width() - 40) / max(e1 - e0, 1e-6), (self.height() - 50) / max(n1 - n0, 1e-6))
        self._map = (e0, n0, k)

        def V(q):
            return QPointF(20 + (q[0] - e0) * k, self.height() - 20 - (q[1] - n0) * k)
        p.setPen(QPen(QColor("#15803D"), 2))
        p.drawPolygon(QPolygonF([V(q) for q in lot]))
        re_ = self.lot["road_edge"]
        p.setPen(QPen(QColor("#DC2626"), 4))
        p.drawLine(V(lot[re_]), V(lot[(re_ + 1) % len(lot)]))
        p.setPen(QPen(QColor("#1E3A8A"), 1.5))
        p.setBrush(QColor(30, 58, 138, 60))
        p.drawPolygon(QPolygonF([V(q) for q in bld]))
        p.setBrush(Qt.NoBrush)
        p.setPen(QColor("#111827"))
        names = self.lot.get("names") or []
        for i, q in enumerate(lot):
            v_ = V(q)
            t_ = names[i] if i < len(names) else str(i + 1)
            dx_ = -p.fontMetrics().horizontalAdvance(t_) - 4 if v_.x() > self.width() * 0.6 else 4
            p.drawText(v_ + QPointF(dx_, -4 if v_.y() > 40 else 14), t_)
        p.drawText(QPointF(8, 16), "เส้นแดง = ด้านติดถนน · ลากอาคาร (สีน้ำเงิน) เพื่อเลื่อน")
        p.drawText(QPointF(8, 32), f"ร่นจากถนน {self.lot.get('set_front', 0):.2f} ม. · "
                                   f"จากหมุดต้น {self.lot.get('set_left', 0):.2f} ม.")


class DomeDialog(QDialog):
    """โดมคลุมสนามกีฬา (owner 28 Dec): the court by its sport's rules, the run-off the user's own, the columns and the
    arch — the design shown as it is typed, «แก้ไขให้ผ่าน» raises what the sizing cannot (the clear height)."""

    FIELDS = (("length", "ความยาวสนาม", 5.0, 150.0, 0.1, " ม."), ("width", "ความกว้างสนาม", 5.0, 100.0, 0.1, " ม."),
              ("runoff", "ระยะว่างรอบสนาม (Run-off)", 0.0, 20.0, 0.1, " ม."),
              ("count", "จำนวนสนาม (เรียงตามยาว)", 1, 6, 1, " สนาม"),
              ("col_h", "ความสูงเสา (พื้นถึงฐานโครงถัก)", 3.0, 20.0, 0.1, " ม."),
              ("rise_ratio", "ความสูงโค้ง ÷ ช่วงพาด", 0.08, 0.40, 0.01, ""),
              ("bay_max", "ระยะห่างโครงถักไม่เกิน", 3.0, 10.0, 0.25, " ม."),
              ("floor_t", "พื้นสนามคอนกรีตหนา", 0.08, 0.25, 0.01, " ม."))

    def __init__(self, panel):
        super().__init__(panel)
        from core import wanic_dome as DM
        self.panel, self.DM = panel, DM
        self.setWindowTitle("โดมคลุมสนามกีฬา — โครงถักโค้ง")
        d = panel.data()
        p = DM.params_of(d)
        v = QVBoxLayout(self)
        self.on = QCheckBox("มีโดมคลุมสนามในงานนี้ (คิดในรายการคำนวณ และ BOQ แยกอาคาร «โดมคลุมสนาม»)")
        self.on.setChecked(DM.enabled(d))
        v.addWidget(self.on)
        f = QFormLayout()
        self.court = QComboBox()
        for k_, c_ in DM.COURTS.items():
            self.court.addItem(c_[0], k_)
        self.court.setCurrentIndex(max(0, self.court.findData(p["court"])))
        f.addRow("ชนิดสนาม", self.court)
        self.rule = QLabel("")
        self.rule.setWordWrap(True)
        self.rule.setMinimumHeight(self.rule.fontMetrics().lineSpacing() * 3 + 4)   # the rule never cut in half
        f.addRow("ตามกติกา", self.rule)
        self.sp = {}
        for key, th, lo, hi, st, suf in self.FIELDS:
            w = _spin(lo, hi, float(p[key]), st, 0 if key == "count" else 2, suf)
            if key == "runoff":                         # owner 29 Dec: «0.00 ม.» read as filled in — say it is not
                w.setSpecialValueText("— ยังไม่ได้กรอก (ต้องกรอก) —")
                w.setToolTip("ระยะว่างรอบเส้นสนามถึงเสา/ขอบพื้น ตามกติกาหรือที่ผู้ออกแบบกำหนด — โปรแกรมไม่ใส่ค่าให้เอง "
                             "(ดูกติกาของกีฬานั้นหรือมาตรฐานสนามที่ใช้) · ฟุตบอล: FIFA Stadium Guidelines — สนามใหญ่ "
                             "5 ม. หลังเส้นประตู 4 ม. ข้างเส้นข้าง สนามเล็ก 4/3 ม. ต่ำสุด 2 ม. (เจ้าของโปรแกรมแนะนำ 5 ม.)")
            w.valueChanged.connect(lambda _v: self._later())
            self.sp[key] = w
            f.addRow(th, w)
        self.fam = QComboBox()
        from core import wanic_truss as T
        for k_, th_ in T.FAMILY_TH.items():
            self.fam.addItem(th_, k_)
        self.fam.setCurrentIndex(max(0, self.fam.findData(p["family"])))
        f.addRow("ชิ้นส่วนโครงถัก", self.fam)
        v.addLayout(f)
        self.court.currentIndexChanged.connect(self._court_changed)
        self.fam.currentIndexChanged.connect(lambda _i: self._later())
        # one design after the typing stops (owner 30 Dec: «Not Responding» — every step of a spin box ran the whole
        # design of a 108 m dome)
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self.update_view)
        self.out = QTextEdit()
        self.out.setReadOnly(True)
        self.out.setMinimumHeight(220)
        v.addWidget(self.out, 1)
        row = QHBoxLayout()
        fixb = QPushButton("🛠 แก้ไขให้ผ่าน")
        fixb.clicked.connect(self.fix)
        row.addWidget(fixb)
        row.addStretch(1)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("ตกลง")
        bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._court_changed(keep=True)

    def params(self) -> dict:
        out = {k: (int(w.value()) if k == "count" else float(w.value())) for k, w in self.sp.items()}
        out.update(court=self.court.currentData(), family=self.fam.currentData(), on=self.on.isChecked())
        return out

    def _court_changed(self, _i=None, keep=False):
        c = self.DM.COURTS[self.court.currentData()]
        self.rule.setText(c[5])
        if not keep and c[3][0]:
            self.sp["length"].setValue(c[3][0])
            self.sp["width"].setValue(c[3][1])
        if not keep and c[4] and self.sp["col_h"].value() < c[4]:
            self.sp["col_h"].setValue(c[4])
        self.update_view()

    def _later(self):
        if hasattr(self, "out"):
            self.out.setPlainText("กำลังคำนวณ… (รอพิมพ์ค่าเสร็จ)")
        if hasattr(self, "_timer"):
            self._timer.start()
        else:
            self.update_view()

    def update_view(self):
        d = dict(self.panel.data(), dome=self.params())
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication as _QA
        _QA.setOverrideCursor(_Qt.WaitCursor)
        try:
            r = self.DM.design(d)
        except Exception as e:                            # noqa: BLE001 — told, the dialog stays usable
            self.out.setPlainText(f"คำนวณไม่สำเร็จ: {e}")
            return
        finally:
            _QA.restoreOverrideCursor()
        if r["problems"]:
            self.out.setPlainText("ยังออกแบบไม่ได้:\n• " + "\n• ".join(r["problems"]))
            return
        L_ = r["L"]
        lines = [f"อาคารกว้าง (ช่วงพาด) {L_['span']:.2f} ม. · ยาว {L_['length']:.2f} ม. · {L_['bays']} ช่วง @ "
                 f"{L_['bay']:.2f} ม. · โครงถักลึก {L_['depth']:.2f} ม. สูงโค้ง {L_['rise']:.2f} ม.",
                 f"ลม {r['wind']:g} กก./ตร.ม. · แรงยก {r['uplift']:,.0f} กก./ตร.ม. · SDS {r['SDS']:.3f}", ""]
        for m in r["members"]:
            lines.append(f"{'✓' if m.ok else '✗'} {m.name} — ใช้ {m.ratio * 100:,.0f} %")
        q = r["qty"]
        lines += ["", f"เหล็กรูปพรรณรวม {q['steel_kg']:,.0f} กก. · หลังคา {q['sheet_m2']:,.0f} ตร.ม. · "
                      f"ฐานราก {q['columns']} ฐาน คอนกรีต {q['footing_m3'] + q['stub_m3']:,.2f} ลบ.ม."]
        self.out.setPlainText("\n".join(lines))

    def fix(self):
        d = dict(self.panel.data(), dome=self.params())
        lines = self.DM.fix(d)
        if "col_h" in d["dome"]:
            self.sp["col_h"].setValue(float(d["dome"]["col_h"]))
        self.update_view()
        if not lines:
            QMessageBox.information(self, TITLE, "ไม่มีรายการที่ต้องแก้เพิ่ม — ขนาดเหล็ก ความลึกโครงถัก และฐานราก "
                                                 "โปรแกรมเลือกให้ผ่านทุกครั้งที่คำนวณ")
        else:
            QMessageBox.information(self, TITLE, "\n".join(lines))

    def save(self):
        d = self.panel.data()
        d["dome"] = self.params()
        if d["dome"].get("on"):
            try:
                probs = self.DM.design(d)["problems"]
            except Exception:                            # noqa: BLE001 - saved as it is, the calc shows the rest
                probs = []
            if probs:                                    # owner 29 Dec «มาไม่ครบ»: never an OK that builds nothing
                QMessageBox.information(self, TITLE, "ยังสร้างโดมไม่ได้ — กรอกให้ครบก่อนกดตกลง:\n\n"
                                        + "\n".join(f"• {t}" for t in probs))
                return
        self.panel._write(d)
        self.accept()


class BoxingDialog(QDialog):
    """ค่ายมวย (owner 29 Dec): three sizes, each with a steel portal frame or the arched truss (1.50 m past the
    columns); the rings, the bags and the rooms by the size — the design shown as it is picked."""

    def __init__(self, panel):
        super().__init__(panel)
        from core import wanic_boxing as BX
        self.panel, self.BX = panel, BX
        self.setWindowTitle("ค่ายมวย — 3 ขนาด · โครงข้อแข็ง / โครงถักโค้ง")
        d = panel.data()
        p = BX.params_of(d)
        v = QVBoxLayout(self)
        self.on = QCheckBox("มีค่ายมวยในงานนี้ (คิดในรายการคำนวณ แบบ และ BOQ แยกอาคาร «ค่ายมวย»)")
        self.on.setChecked(bool(p["on"]))
        v.addWidget(self.on)
        f = QFormLayout()
        self.size = QComboBox()
        for k_, s_ in BX.SIZES.items():
            self.size.addItem(f"{s_['name']} {s_['W']:g} × {s_['L']:g} ม. · เวที {s_['rings']} · กระสอบ {s_['bags']}", k_)
        self.size.setCurrentIndex(max(0, self.size.findData(p["size"])))
        f.addRow("ขนาด", self.size)
        self.frame = QComboBox()
        for k_, th_ in BX.FRAMES.items():
            self.frame.addItem(th_, k_)
        self.frame.setCurrentIndex(max(0, self.frame.findData(p["frame"])))
        f.addRow("โครงหลังคา", self.frame)
        v.addLayout(f)
        self.size.currentIndexChanged.connect(lambda _i: self.update_view())
        self.frame.currentIndexChanged.connect(lambda _i: self.update_view())
        self.on.toggled.connect(lambda _b: self.update_view())
        self.out = QTextEdit()
        self.out.setReadOnly(True)
        self.out.setMinimumHeight(240)
        v.addWidget(self.out, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("ตกลง")
        bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.update_view()

    def params(self) -> dict:
        return {"on": self.on.isChecked(), "size": self.size.currentData(), "frame": self.frame.currentData()}

    def update_view(self):
        d = dict(self.panel.data(), boxing=dict(self.params(), on=True))
        d.pop("dome", None)
        try:
            if self.frame.currentData() == "portal":
                r = self.BX.design(d)
                ms = r["members"]
                head = (f"ค่ายมวย {r['W']:.2f} × {r['L']:.2f} ม. · {r['bays']} ช่วง @ {r['bay']:.2f} ม. · เสา {r['H']:.2f} ม. · "
                        f"หน้าตัด {r['sec'].label} · ลม {r['wind']:g} กก./ตร.ม.")
            else:
                from core import wanic_dome as DM
                r = DM.design(DM.camp_view(d))
                ms = r["members"]
                L_ = r["L"]
                head = (f"ค่ายมวยโครงถักโค้ง {L_['span']:.2f} × {L_['length']:.2f} ม. · ยื่นปลาย {L_['overhang']:.2f} ม. · "
                        f"{L_['bays']} ช่วง @ {L_['bay']:.2f} ม. · เสา {L_['col_h']:.2f} ม.")
        except Exception as e:                            # noqa: BLE001 — told, the dialog stays usable
            self.out.setPlainText(f"คำนวณไม่สำเร็จ: {e}")
            return
        lines = [head, ""] + [f"{'✓' if m.ok else '✗'} {m.name} — ใช้ {m.ratio * 100:,.0f} %" for m in ms]
        self.out.setPlainText("\n".join(lines))

    def save(self):
        d = self.panel.data()
        d["boxing"] = self.params()
        self.panel._write(d)
        self.accept()


class SignersDialog(QDialog):
    """หัวกระดาษ: each architect/engineer's name and licence number (เลขทะเบียน), who drew the set,
    the owner's and the office's address, and the revision — what the title block prints."""

    KEYS = ("signers", "licences", "drawn_by", "owner_addr", "office_addr", "revision", "rev_note")

    def __init__(self, cur, parent=None):
        super().__init__(parent)
        from core import wanic_drawings as D
        self.setWindowTitle("หัวกระดาษแบบ — ผู้ลงนามและเลขทะเบียน")
        cur = dict(cur or {})
        f = QFormLayout(self)
        self.rows = {}
        for l1, l2, who in D.SIGN_ROLES:
            key = l1 + l2
            n = QLineEdit(str((cur.get("signers") or {}).get(key, "")))
            n.setPlaceholderText(f"ชื่อ{who}")
            lic = QLineEdit(str((cur.get("licences") or {}).get(key, "")))
            lic.setPlaceholderText("เลขทะเบียน เช่น ภ-สถ. 12345 / สย. 12345")
            row = QHBoxLayout()
            row.addWidget(n, 3)
            row.addWidget(lic, 2)
            f.addRow(f"{l1}{l2}", row)
            self.rows[key] = (n, lic)
        self.edits = {}
        for key, th, default in (("drawn_by", "ผู้เขียนแบบ", D.NAME),
                                 ("owner_addr", "ที่อยู่เจ้าของอาคาร", ""),
                                 ("office_addr", "ที่อยู่ / โทร. สำนักงาน", ""),
                                 ("revision", "แก้ไขครั้งที่", ""),
                                 ("rev_note", "รายการแก้ไข", "")):
            e = QLineEdit(str(cur.get(key) or default))
            self.edits[key] = e
            f.addRow(th, e)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("ตกลง")
        bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def result(self) -> dict:
        out = {"signers": {k: n.text().strip() for k, (n, _l) in self.rows.items() if n.text().strip()},
               "licences": {k: l_.text().strip() for k, (_n, l_) in self.rows.items() if l_.text().strip()}}
        out.update({k: e.text().strip() for k, e in self.edits.items()})
        return {k: v for k, v in out.items() if v not in ("", {})}


class DrawingDialog(QDialog):
    """Project data for the title block, the sheet families, PDF / DXF."""

    GROUPS = [("G", "ปกแบบ และหน้าสารบัญ"), ("A", "แบบสถาปัตยกรรม (A)"), ("S", "แบบวิศวกรรมโครงสร้าง (S)"),
              ("SN", "แบบวิศวกรรมสุขาภิบาล (SN)"), ("EE", "แบบวิศวกรรมไฟฟ้า (EE)"),
              ("M", "แบบวิศวกรรมเครื่องกล (M)"),
              ("BOQ", "ต่อท้ายเล่มด้วยแบบ ปร.1 (แบบแสดงรายการ ปริมาณงาน และราคา ค่างานต้นทุน)")]

    def __init__(self, panel, with_3d=False):
        super().__init__(panel)
        self.panel = panel
        self.with_3d = bool(with_3d)
        self.setWindowTitle("ส่งออก PDF แบบ 2D + ภาพ 3D ทุกแผ่น — WANIC ออกแบบอาคาร"
                            if self.with_3d else "ส่งออกแบบก่อสร้าง 2D — WANIC ออกแบบอาคาร")
        info = dict(panel.data().get("drawing_info") or {})
        tk = (panel.takeoff_data().get("settings") or {})
        f = QFormLayout(self)
        self.fields = {}
        for key, th, default in (
                ("project", "ชื่อโครงการ", tk.get("project") or "บ้านพักอาศัย"),
                ("owner", "เจ้าของอาคาร / หน่วยงาน", tk.get("owner") or ""),
                ("location", "สถานที่ก่อสร้าง", tk.get("location") or (
                    "จังหวัด" + panel.data().get("province")
                    if panel.data().get("province") else "")),
                ("office", "ชื่อสำนักงาน (หัวตาราง)", "WANICNSURVEY"),
                ("drawing_no", "เลขที่แบบ", tk.get("drawing_no") or ""),
                # แผนที่สังเขป (review 28 Dec «แผนที่ทั่วไป ไม่มีชื่อถนนจริง»): what the surveyor knows of the place
                ("map_road", "แผนที่สังเขป: ถนนหน้าที่ดิน (ชื่อจริง)", ""),
                ("map_side", "แผนที่สังเขป: ซอย/ถนนแยก", ""),
                ("map_marks", "แผนที่สังเขป: จุดอ้างอิงใกล้เคียง (คั่นด้วย ,)", ""),
                ("map_latlon", "พิกัดที่ตั้ง (ละติจูด, ลองจิจูด)", "")):
            e = QLineEdit(str(info.get(key) or default))
            self.fields[key] = e
            f.addRow(th, e)
        # หัวกระดาษ (owner 15 Dec «Title block คุณออกแบบมาได้เลย»): signers + licence numbers, drawn by,
        # addresses, revision — in a window of their own so this one stays short
        self._sign = {k: info.get(k) for k in SignersDialog.KEYS if info.get(k) not in (None, "", {})}
        self.sign_btn = QPushButton("✎ ผู้ลงนาม · เลขทะเบียน · ผู้เขียนแบบ · ที่อยู่ · แก้ไขครั้งที่…")
        self.sign_btn.clicked.connect(self._edit_sign)
        f.addRow("หัวกระดาษ (Title block)", self.sign_btn)
        self.setback = _spin(0.5, 20.0, float(info.get("setback") or 3.0), 0.5)
        f.addRow("ระยะร่นรอบอาคาร (ผังบริเวณ)", self.setback)
        # ที่ดินตามโฉนด (owner, 1–2 Dec «ผังบริเวณ»): its own window — pegs, sides, or the deed's area
        self._site = dict(info.get("site_lot") or {}) or None
        self.site_btn = QPushButton()
        self.site_btn.clicked.connect(self._edit_site)
        self._site_label()
        f.addRow("ที่ดินตามโฉนด (ผังบริเวณ)", self.site_btn)
        self.checks = {}
        for g, th in self.GROUPS:
            c = QCheckBox(th)
            saved = info.get("groups") or [x for x, _t in self.GROUPS]
            c.setChecked(g in saved or (g == "G" and "G" not in saved))
            self.checks[g] = c
            f.addRow(c)
        self.prices = QCheckBox("แสดงราคาใน ปร.1 (ไม่ติ๊ก = เว้นช่องราคาว่างแบบเล่มกรมโยธาฯ)")
        self.prices.setChecked(bool(info.get("boq_prices", True)))
        f.addRow(self.prices)
        self.axo = QCheckBox("รูปตัดทัศนียภาพ 3 มิติ (ตัดอาคารเห็นโครงสร้างภายใน · ใช้เวลาเพิ่มเล็กน้อย)")
        self.axo.setChecked(True)
        f.addRow(self.axo)
        self.simple_sec = QCheckBox("รูปตัดสถาปัตย์แบบเรียบง่าย (หลังคาไม่แสดงโครง · «โครงหลังคา ดูแบบวิศวกรรมโครงสร้าง»)")
        self.simple_sec.setChecked(True)
        f.addRow(self.simple_sec)
        self.pic3d = QCheckBox("ภาพทัศนียภาพ 3 มิติประกอบแผ่นอื่น ๆ (วางมุมที่ว่างของแผ่น)")
        self.pic3d.setChecked(self.with_3d)
        f.addRow(self.pic3d)
        # อาคารแยก (owner, 27 Nov): «ชุดแบบแปลน PDF/DXF แยกตามอาคาร»
        self.n_bldg = len(B.buildings(panel.data()))
        if self.n_bldg > 1:
            self.bldg_box = QComboBox()
            self.bldg_box.addItem(f"แยกชุดละอาคาร — ทุกอาคาร ({self.n_bldg} ชุด)", "each")
            self.bldg_box.addItem("รวมทุกอาคารเป็นชุดเดียว", "all")
            for k in range(self.n_bldg):
                self.bldg_box.addItem(f"อาคาร {k + 1} เท่านั้น", k)
            f.addRow(f"แปลนมีอาคารแยก {self.n_bldg} อาคาร", self.bldg_box)
        self.pdf = QCheckBox("PDF (พิมพ์ A3)")
        self.pdf.setChecked(True)
        self.dxf = QCheckBox("DXF (เปิดใน WANICNSURVEY CAD / AutoCAD — ทุกแผ่นเรียงกัน)")
        self.dxf.setChecked(True)
        f.addRow(self.pdf)
        f.addRow(self.dxf)
        note = QLabel("หัวกระดาษแต่ละแผ่นมีช่องลงนามสถาปนิก/วิศวกร และช่องลงนามผู้จัดทำ"
                      "โปรแกรม · ขนาดชิ้นส่วนและงานระบบเป็นค่าเริ่มต้นจากโปรแกรม "
                      "ผู้ออกแบบต้องตรวจสอบและลงนามก่อนใช้งานจริง")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(mid);")
        f.addRow(note)
        row = QHBoxLayout()
        go = QPushButton("📐 ส่งออกแบบ")
        go.setStyleSheet("QPushButton{background:#8A5A00;color:white;"
                         "font-weight:bold;padding:6px;border-radius:6px}")
        go.clicked.connect(lambda _=False: _safe(self, self.export))
        close = QPushButton("ปิด")
        close.clicked.connect(self.reject)
        row.addStretch(1)
        row.addWidget(go)
        row.addWidget(close)
        f.addRow(row)
        f.addRow(QLabel(label_html("WANIC ออกแบบอาคาร · แบบก่อสร้าง 2D")))
        self.saved = []

    def _model_picture(self, w=1840, h=1000):
        """The building as the 3D model shows it (PNG bytes) for the cover:
        a three-quarter view from the front right, the whole building in the
        frame — the camera is put back as it was. None without a 3D view or
        before anything is built."""
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        from PySide6.QtGui import QVector3D
        vp = getattr(self.panel.app, "viewport", None)
        cam = getattr(vp, "camera", None)
        if cam is None or not hasattr(vp, "render_image"):
            return None
        groups = [g for g in B.generated(self.panel.app.scene) if not g.hidden]
        pts = [v.position for g in groups for v in g.mesh.vertices]
        if not pts:
            return None
        lo = QVector3D(min(p.x() for p in pts), min(p.y() for p in pts),
                       min(p.z() for p in pts))
        hi = QVector3D(max(p.x() for p in pts), max(p.y() for p in pts),
                       max(p.z() for p in pts))
        keep = {k: getattr(cam, k) for k in ("yaw", "pitch", "distance", "perspective",
                                              "two_point", "aspect")}
        keep["target"] = QVector3D(cam.target)
        try:
            cam.yaw, cam.pitch = math.radians(-38.0), math.radians(18.0)
            cam.perspective, cam.two_point = True, True
            cam.aspect = w / h
            cam.fit_box(lo, hi, 1.08)
            img = vp.render_image(w, h, overlays=False)
        except Exception:                               # noqa: BLE001
            img = None
        finally:
            for k, v in keep.items():
                setattr(cam, k, v)
            vp.update()
        if img is None or img.isNull():
            return None
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        return bytes(ba)

    def _site_label(self):
        from core import wanic_site as SI
        st = self._site or {}
        if st.get("pts") and len(st["pts"]) >= 3:
            r_, g_, w_ = SI.rai_ngan_wa(abs(SI.area([tuple(q) for q in st["pts"]])))
            txt = f"✎ {len(st['pts'])} หมุด · {r_}-{g_}-{w_:.1f} ไร่-งาน-ตร.ว." + \
                (f" · โฉนด {st['deed_no']}" if st.get("deed_no") else "")
        else:
            txt = "✎ กำหนดที่ดิน… (ยังไม่กำหนด = แปลงสมมติรอบอาคาร)"
        from core import wanic_steps as _ST
        _ST.set_text(self.site_btn, txt)

    def _edit_site(self):
        dlg = SiteLotDialog(self.panel, self._site or {}, self)
        if dlg.exec() == QDialog.Accepted:
            self._site = dlg.result_lot()
            self._site_label()

    def _edit_sign(self):
        dlg = SignersDialog(self._sign, self)
        if dlg.exec() == QDialog.Accepted:
            self._sign = dlg.result()

    def info(self) -> dict:
        i = {k: e.text().strip() for k, e in self.fields.items()}
        i.update(self._sign or {})
        i["setback"] = self.setback.value()
        i["takeoff_pages"] = bool(getattr(self.panel, "_takeoff_pages", False))
        i["site_lot"] = self._site or None
        if not i["site_lot"]:                              # the deed's pegs already in the model (owner 30 Dec)
            try:
                from core import wanic_site as SI
                i["site_lot"] = SI.lot_from_model(self.panel.app.scene.groups, self.panel.data())
            except Exception:                              # noqa: BLE001 — the assumed lot round the building
                i["site_lot"] = None
        i["groups"] = [g for g, c in self.checks.items() if c.isChecked()]
        i["boq_prices"] = self.prices.isChecked()
        i["axo_sections"] = self.axo.isChecked() if hasattr(self, "axo") else True
        i["simple_sections"] = self.simple_sec.isChecked() if hasattr(self, "simple_sec") else True
        st = self.panel.takeoff_data().get("settings") or {}
        i["preparer"] = st.get("preparer") or "นายเวนิช ธัมมะวงษ์"
        i["preparer_role"] = st.get("preparer_role") or "วิศวกรสำรวจ"
        return i

    def export(self):
        import os
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_drawings as D
        info = self.info()
        d = self.panel.data()
        d["drawing_info"] = info
        # owner 27 Dec «ใน pdf เส้นกริด ซ้อนกันหลายแผ่น»: two column lines a few cm apart drew two grid lines and two
        # bubbles on top of each other on every plan — they are one line (the same merge as «สร้าง/อัปเดตโมเดล»)
        merged = B.merge_close_lines(d)
        self.panel._write(d)
        if merged:
            self.panel.status.setText("รวมแนวเสาที่ห่างกันไม่ถึง 0.25 ม. เป็นแนวเดียวก่อนส่งออกแบบ: " +
                                      " · ".join(f"{ax.upper()} {a:.2f} → {b:.2f} ม." for ax, a, b in merged[:6])
                                      + " — กด «สร้าง/อัปเดตโมเดล» ให้โมเดลตรงกัน")
        if not info["groups"]:
            QMessageBox.information(self, TITLE, "เลือกหมวดแบบอย่างน้อย 1 หมวด")
            return []
        if "G" in info["groups"]:
            pic = self._model_picture()
            if pic:
                info["cover_image"] = pic
        if self.with_3d:
            # plans, elevations and sections: the 2-D drawing on the left,
            # its 3-D view with dimension lines on the right of the sheet
            info["side3d"] = True
        if getattr(self, "pic3d", None) is not None and self.pic3d.isChecked():
            small = self._model_picture(1200, 672)
            if small:
                info["plan_picture"] = small
        # which jobs: the whole plan, or every building / one building alone
        how = self.bldg_box.currentData() if getattr(self, "n_bldg", 1) > 1 else "all"
        whole = self.panel.data()
        if how == "all":
            jobs = [("", None)]
        elif how == "each":
            jobs = [(f"_อาคาร{k + 1}", k) for k in range(self.n_bldg)]
        else:
            jobs = [(f"_อาคาร{int(how) + 1}", int(how))]
        boq_warn = ""
        if "BOQ" in info["groups"]:                    # owner 25 Dec: the BOQ goes out with the drawings anyway
            from core import wanic_quantities as Q
            pd_ = self.panel.data()
            left = len(Q.missing_lines(Q.priced(pd_)))
            if not pd_.get("province") or left:
                boq_warn = ("\n⚠ แผ่น BOQ (ปร.1): " + ("ยังไม่ได้เลือกจังหวัดที่ก่อสร้าง ราคาเป็น 0"
                                                     if not pd_.get("province") else f"ยังไม่มีราคา {left} รายการ")
                            + " — รายการที่ขาดมีหมายเหตุ «ยังไม่มีราคา» ให้ตรวจสอบ")
        # the owner (25 พ.ย. 69): a changed model is calculated again, every item, before its drawings
        note = self.panel.calc_note() if hasattr(self.panel, "calc_note") else ""
        whole = self.panel.data()
        # where first, then the work with its progress (owner 27 Dec «ปุ่มส่งออกแบบ รันนานมาก ไม่แสดง เอาต์พุต»:
        # the window stood «Not Responding» for minutes with nothing to say and asked for the file only after)
        from core import wanic_savedir as SD
        name = B.file_stem(whole, info.get("project") or "แบบก่อสร้าง")
        path, _f = QFileDialog.getSaveFileName(
            self, "บันทึกแบบก่อสร้าง", SD.default_path(f"{name}.pdf"),
            "PDF (*.pdf);;DXF (*.dxf)")
        if not path:
            return []
        from PySide6.QtWidgets import QApplication, QProgressDialog
        from PySide6.QtCore import Qt as _Qt
        dlg = QProgressDialog("กำลังเตรียมแบบ…", "ยกเลิก", 0, 100, self)
        dlg.setWindowTitle("ส่งออกแบบก่อสร้าง")
        dlg.setWindowModality(_Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setMinimumWidth(460)
        dlg.setValue(0)
        n_jobs = len(jobs) * (1 + int(self.pdf.isChecked()) + int(self.dxf.isChecked()))
        step = {"k": 0}

        class _Stop(Exception):
            pass

        def tick(what):
            def f(i, n, title):
                base = step["k"] / max(n_jobs, 1)
                dlg.setValue(min(99, int(100 * (base + (i + 1) / max(n, 1) / max(n_jobs, 1)))))
                dlg.setLabelText(f"{what} {i + 1}/{n}: {title}")
                QApplication.processEvents()
                if dlg.wasCanceled():
                    raise _Stop()
            return f
        sets = []
        self.saved = []
        try:
            for suffix, k in jobs:
                dk = whole if k is None else B.building_data(whole, k)
                info_k = dict(info)
                if k is not None:
                    info_k["project"] = f"{info.get('project') or ''} — อาคาร {k + 1}".strip(" —")
                info_k["progress"] = tick("จัดทำแผ่น")
                sh_k = D.build_set(dk, info_k, info["groups"])
                step["k"] += 1
                if sh_k:
                    sets.append((suffix, sh_k))
            if not sets:
                dlg.close()
                QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง")
                return []
            sheets = [s_ for _sfx, sh_k in sets for s_ in sh_k]
            stem = os.path.splitext(path)[0]
            if self.with_3d:
                stem += "_3D"
            for suffix, sh_k in sets:
                if self.pdf.isChecked():
                    render_pdf(sh_k, stem + suffix + ".pdf", progress=tick("พิมพ์ PDF หน้า"))
                    step["k"] += 1
                    self.saved.append(stem + suffix + ".pdf")
                if self.dxf.isChecked():
                    dlg.setLabelText("บันทึก DXF…")
                    QApplication.processEvents()
                    raw_ = D.dxf_bytes(sh_k)
                    with open(stem + suffix + ".dxf", "wb") as fh:
                        fh.write(raw_)
                    step["k"] += 1
                    self.saved.append(stem + suffix + ".dxf")
                    try:                          # review 28 Dec: R2010 as well, for the CADs that read R12 badly
                        with open(stem + suffix + "_R2010.dxf", "wb") as fh:
                            fh.write(D.dxf_r2010(raw_))
                        self.saved.append(stem + suffix + "_R2010.dxf")
                    except Exception:             # noqa: BLE001 — the R12 file stands
                        pass
        except _Stop:
            dlg.close()
            self.panel.status.setText("ยกเลิกการส่งออกแบบ")
            return self.saved
        except OSError as e:
            dlg.close()
            QMessageBox.warning(self, TITLE, f"บันทึกไฟล์ไม่สำเร็จ: {e}\nกรุณาเลือกโฟลเดอร์ Documents หรือ Desktop")
            return self.saved
        dlg.setValue(100)
        dlg.close()
        groups = ", ".join(
            f"{'ปร.1' if g == 'BOQ' else g} "
            f"{sum(1 for s in sheets if s.group == g)} แผ่น"
            for g in info["groups"])
        self.panel.status.setText(f"ส่งออกแบบ {len(sheets)} แผ่น ({groups})")
        QMessageBox.information(
            self, TITLE, f"ส่งออกแบบก่อสร้าง {len(sheets)} แผ่น ({groups})\n" +
            "\n".join(self.saved) + note + boq_warn)
        return self.saved


class BuildingPanel(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.floor = 0
        self._preview = None
        self._stair_preview = None
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        head = QLabel("<b>WANIC ออกแบบอาคาร</b> — วางผังห้อง แล้วสร้างโครงสร้าง"
                      "และหลังคาอัตโนมัติ")
        head.setWordWrap(True)
        lay.addWidget(head)

        # Floor bar.
        fb = QHBoxLayout()
        self.floor_box = QComboBox()
        self.floor_box.currentIndexChanged.connect(self._floor_changed)
        fb.addWidget(QLabel("ชั้น"))
        fb.addWidget(self.floor_box, 1)
        for text, tip, fn in (
                ("＋ ชั้นใหม่", "เพิ่มชั้นใหม่ด้านบน (ว่าง)", self.add_floor),
                ("⧉ คัดลอกชั้นนี้ขึ้นไป", "สร้างชั้นใหม่ด้านบนที่มีห้องเหมือนชั้นนี้",
                 self.copy_floor),
                ("✕ ลบชั้น", "ลบชั้นที่เลือก", self.delete_floor),
                ("🪜 บันไดอัตโนมัติ…", "เลือกตำแหน่งบันได (กลาง/ซ้าย/ขวา × หน้า/หลัง) — โปรแกรมออกแบบจำนวนขั้น "
                 "ลูกตั้ง ลูกนอน ชานพัก ตามกฎกระทรวง 55 แล้ววางทุกชั้น", self.auto_stairs)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, f=fn: _safe(self, f))
            fb.addWidget(b)
        lay.addLayout(fb)

        # Room palette: a room type and a standard size, chosen apart.
        rp = QGridLayout()
        self.room_name = QComboBox()
        self.room_name.setEditable(True)
        self.room_name.addItems(B.ROOM_TYPES)
        self.size_box = QComboBox()
        for w, d in B.ROOM_SIZES:
            self.size_box.addItem(f"{w:g} × {d:g} ม.", (w, d))
        self.size_box.addItem("กำหนดเอง", None)
        self.size_box.currentIndexChanged.connect(self._preset_changed)
        self.room_w = _spin(0.5, 100, 3.0, 0.5)
        self.room_d = _spin(0.5, 100, 3.0, 0.5)
        rot = QPushButton("↻ หมุน 90°")
        rot.setToolTip("สลับกว้าง/ลึก ของห้องที่จะวาง (ห้องที่เลือกบนผังกด R)")
        rot.clicked.connect(lambda _=False: _safe(self, self._swap_size))
        rp.addWidget(QLabel("ประเภทห้อง"), 0, 0)
        rp.addWidget(self.room_name, 0, 1, 1, 3)
        rp.addWidget(QLabel("ขนาดมาตรฐาน"), 1, 0)
        rp.addWidget(self.size_box, 1, 1, 1, 2)
        rp.addWidget(rot, 1, 3)
        rp.addWidget(QLabel("กว้าง X"), 2, 0)
        rp.addWidget(self.room_w, 2, 1)
        rp.addWidget(QLabel("ลึก Y"), 2, 2)
        rp.addWidget(self.room_d, 2, 3)
        lay.addLayout(rp)
        hint = QLabel("คลิกที่ว่าง = วางห้อง · ลากห้อง = ย้าย (ดูดติดขอบห้องอื่นและกริด) · "
                      "Ctrl+คลิก / ลากครอบ (เครื่องมือ «เลือก») = เลือกหลายห้อง · "
                      "Ctrl+C / Ctrl+V = คัดลอก/วาง · Ctrl+Z / Ctrl+Y = ย้อน/ทำซ้ำ · "
                      "ดับเบิลคลิก = แก้ขนาด · R = หมุน · Delete = ลบ · "
                      "ดับเบิลคลิกขวา/Esc = ยกเลิกคำสั่ง · ล้อเมาส์ = ซูม · "
                      "ปุ่มกลาง = เลื่อน")
        # the keys and mouse, on request: the panel stays short (no scrolling)
        help_btn = QPushButton("❓ วิธีใช้ผัง (เมาส์ · คีย์ลัด)")
        help_btn.setToolTip(hint.text().replace(" · ", "\n"))
        help_btn.clicked.connect(lambda _=False, t=hint.text(): QMessageBox.information(
            self, TITLE, "• " + t.replace(" · ", "\n• ")))
        hint.deleteLater()
        rp.addWidget(help_btn, 3, 0, 1, 4)
        # พาเลตห้อง: one click picks the type and its size, the next click on the plan places it, furnished
        pal = QGridLayout()
        pal.setSpacing(3)
        for i, (nm, icon, sz) in enumerate(B.ROOM_PALETTE):
            b = QPushButton(f"{icon} {nm}")
            b.setToolTip(f"เลือก «{nm}» {sz[0]:g}×{sz[1]:g} ม. แล้วคลิกบนผังเพื่อวาง — พร้อมเครื่องเรือน/สุขภัณฑ์")
            b.clicked.connect(lambda _=False, n_=nm, z_=sz: _safe(self, lambda: self.pick_room_type(n_, z_)))
            pal.addWidget(b, i // 3, i % 3)
        rp.addLayout(pal, 4, 0, 1, 4)
        self.auto_furnish = QCheckBox("วางเครื่องเรือน/สุขภัณฑ์ในห้องที่วางอัตโนมัติ")
        self.auto_furnish.setChecked(True)
        rp.addWidget(self.auto_furnish, 5, 0, 1, 2)
        # ใส่ประตู หน้าต่าง อัตโนมัติ (owner 18 Dec image 461): every room placed gets its doors and windows by the
        # rules of the ready-made houses, in the doors / windows of the house's style
        self.auto_ops = QCheckBox("ใส่ประตู หน้าต่าง อัตโนมัติ (ตามทรงบ้าน)")
        self.auto_ops.setToolTip("ทุกครั้งที่วางห้อง โปรแกรมใส่ประตูเข้าห้องจากโถง/ทางเดิน ประตูหน้าบ้านจากระเบียง "
                                 "ประตูหลังจากครัว และหน้าต่างผนังนอก ตามแบบประตูหน้าต่างของสไตล์บ้านที่เลือก — "
                                 "ประตูหน้าต่างที่วางเองยังอยู่ครบ")
        self.auto_ops.setChecked(False)
        rp.addWidget(self.auto_ops, 5, 2, 1, 2)

        tl = QHBoxLayout()
        tl.addWidget(QLabel("เครื่องมือ"))
        self.tool_box = QComboBox()
        for k, v in (("room", "🟩 วางห้อง"),
                     ("select", "↖ เลือก / ลากครอบ"),
                     ("node", "📍 กำหนดเบอร์เสา/ฐานราก (คลิกที่เสา)"),
                     ("door", "🚪 ประตู (คลิกที่แนวผนัง)"),
                     ("window", "🪟 หน้าต่าง (คลิกที่แนวผนัง)"),
                     ("stair", "🪜 บันได (คลิกวาง · ลากย้าย · R หมุน)"),
                     ("fixture", "🚽 สุขภัณฑ์ (คลิกวาง · ลากย้าย · R หมุน)"),
                     ("freebeam", "➖ เส้นคานอิสระ (คานซอย ริมถึงริม · คานยื่น ระบุความยาว)")):
            self.tool_box.addItem(v, k)
        tl.addWidget(self.tool_box, 1)
        lay.addLayout(tl)
        # Door / window type and size for the next one placed.
        self.op_row = QWidget()
        og = QGridLayout(self.op_row)
        og.setContentsMargins(0, 0, 0, 0)
        self.op_style = QComboBox()
        self.op_style.currentIndexChanged.connect(lambda _i: self._style_changed())
        self.op_w = _spin(0.3, 6.0, 0.9)
        self.op_h = _spin(0.3, 4.0, 2.0)
        self.op_sill = _spin(0.0, 3.0, 0.9)
        self.op_sill.setToolTip("หน้าต่าง: หัวบานแนวเดียวกับหัวประตู (ความสูงหัวบาน "
                                "2.00 ม.) — ขอบล่าง = 2.00 − ความสูงบาน")
        self.op_h.valueChanged.connect(
            lambda v: self.tool() == "window" and self.op_sill.setValue(
                B.window_sill(B.settings_of(self.data()), v)))
        og.addWidget(QLabel("แบบ"), 0, 0)
        og.addWidget(self.op_style, 0, 1, 1, 4)
        pick = QPushButton("🖼 เลือกจากรูป…")
        pick.setToolTip("เลือกแบบประตู/หน้าต่างจากรูปตัวอย่าง (บานเปิด เปิดคู่ "
                        "บานเลื่อน 2/4 บาน เลื่อน+ติดตาย ช่องแสงบน ติดตายข้าง …)")
        pick.clicked.connect(lambda _=False: _safe(self, self.pick_opening))
        og.addWidget(pick, 0, 5)
        for c, (lab, sp) in enumerate((("กว้าง", self.op_w), ("สูง", self.op_h),
                                       ("ขอบล่าง", self.op_sill))):
            og.addWidget(QLabel(lab), 1, c * 2)
            og.addWidget(sp, 1, c * 2 + 1)
        self.op_swing = QComboBox()
        self.op_swing.addItem("เปิดเข้าใน", "in")
        self.op_swing.addItem("เปิดออกนอก", "out")
        self.op_swing.setToolTip("ทิศทางการเปิดบานประตู/หน้าต่าง (ผนังภายนอก: เข้าใน = เข้าอาคาร · "
                                 "ผนังภายใน: เข้าใน = เข้าห้องที่คลิก) — ในผังเส้นโค้งอยู่ฝั่งที่บานเปิดไป "
                                 "และมีคำว่า «เปิดเข้า/เปิดออก» · หน้าต่างบานเปิดปกติเปิดออกนอก")
        self.op_hinge = QComboBox()
        self.op_hinge.addItem("บานพับซ้าย", "left")
        self.op_hinge.addItem("บานพับขวา", "right")
        og.addWidget(QLabel("ทิศทางเปิด"), 3, 0)
        og.addWidget(self.op_swing, 3, 1, 1, 2)
        og.addWidget(self.op_hinge, 3, 3, 1, 3)
        self.op_size = QComboBox()
        self.op_size.setToolTip("ขนาดประตู/หน้าต่างที่ผลิตและขายทั่วไป (กว้าง × สูง) — "
                                "เลือกแล้วช่องกว้าง/สูงเปลี่ยนตาม แก้ต่อเองได้")
        self.op_size.activated.connect(lambda _i: _safe(self, self._size_chosen))
        og.addWidget(QLabel("ขนาดมาตรฐาน"), 2, 0)
        og.addWidget(self.op_size, 2, 1, 1, 5)
        chk = QPushButton("🔍 ตรวจประตู/หน้าต่างซ้อนกัน")
        chk.setToolTip("ตรวจทุกชั้นว่ามีประตู/หน้าต่างวางขี่หรือซ้อนกันบนผนังเดียวกันหรือไม่ "
                       "แล้วเสนอให้ลบอันที่วางทีหลังออก")
        chk.clicked.connect(lambda _=False: _safe(self, self.check_overlaps))
        og.addWidget(chk, 4, 0, 1, 6)
        lay.addWidget(self.op_row)
        # Sanitary ware.
        self.fx_row = QWidget()
        fg = QHBoxLayout(self.fx_row)
        fg.setContentsMargins(0, 0, 0, 0)
        self.fx_type = QComboBox()
        for code, spec in CAT.SANITARY.items():
            self.fx_type.addItem(f"{code} — {spec[0]}", code)
        for code, spec in CAT.DECOR.items():
            self.fx_type.addItem(f"{code} — {spec[0]}", code)
        fg.addWidget(self.fx_type, 1)
        bset = QPushButton("🛁 ชุดห้องน้ำ/ห้องนอน/ครัวมาตรฐาน")
        bset.setToolTip("วางสุขภัณฑ์ชุดมาตรฐานในห้องน้ำ (และซิงค์ในห้องครัว) ทุกห้องของชั้นนี้"
                        "ที่ยังไม่มี — ห้องที่เลือกอยู่จะถูกใส่ก่อน")
        bset.clicked.connect(lambda _=False: _safe(self, self.fill_standard_sets))
        fg.addWidget(bset)
        bre = QPushButton("✨ จัดห้องน้ำใหม่ตามขนาดห้อง")
        bre.setToolTip("จัดวางสุขภัณฑ์ในห้องน้ำทุกห้องของชั้นนี้ใหม่อัตโนมัติตามความกว้าง-ยาว: "
                       "โซนเปียก (ฝักบัว+ฉากกระจก หรืออ่างอาบน้ำตั้งพื้นเมื่อห้องใหญ่พอ) "
                       "ชักโครก อ่างล้างหน้า 1–2 อ่างบนเคาน์เตอร์ กระจก ราวแขวนผ้า ฟลอร์เดรน "
                       "ต้นไม้ประดับ — แทนที่ของเดิมในห้องน้ำ")
        bre.clicked.connect(lambda _=False: _safe(self, lambda: self.fill_standard_sets(True)))
        fg.addWidget(bre)
        bpic = QPushButton("🖼 ภาพ 3 มิติห้องน้ำ/ห้องนอน…")
        bpic.setToolTip("ภาพมุมสูงแบบตัดหลังคาและฝ้าออก ของทุกห้องน้ำ ห้องนอน ห้องครัวในชั้นนี้ — "
                        "เห็นตำแหน่งสุขภัณฑ์ เฟอร์นิเจอร์ และเครื่องใช้ไฟฟ้า (บันทึกเป็นภาพได้)")
        bpic.clicked.connect(lambda _=False: _safe(self, self.room_pictures))
        fg.addWidget(bpic)
        lay.addWidget(self.fx_row)
        self.tool_box.currentIndexChanged.connect(lambda _i: self._tool_changed())
        self.canvas = PlanCanvas(self)
        lay.addWidget(self.canvas, 1)
        cb = QHBoxLayout()
        for text, fn in (("⤢ พอดีหน้าจอ", self.canvas.fit),
                         ("↶ ย้อน", self.undo), ("↷ ทำซ้ำ", self.redo),
                         ("🗑 ล้างห้องชั้นนี้", self.clear_floor)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: _safe(self, f))
            cb.addWidget(b)
        self.foot_chk = QCheckBox("แสดงฐานราก")
        self.foot_chk.setChecked(True)
        self.foot_chk.toggled.connect(lambda _v: self.canvas.update())
        cb.addWidget(self.foot_chk)
        # เส้นคานอิสระ (owner, 1 Dec — the space beside «แสดงฐานราก»): sub-beams edge to edge in a
        # room, cantilevers out of it — snapped, no footing, calculated and billed
        fb_btn = QPushButton("➖ เส้นคานอิสระ")
        fb_btn.setToolTip("คลิกจุดเริ่ม-จุดปลาย: ในห้อง = คานซอยริมถึงริม · ออกนอกห้อง = คานยื่น (ระบุความยาว "
                          "และคานที่ยื่นออกไป) · สแนปเส้นห้อง/กริด ไม่มีฐานราก · คำนวณโครงสร้างและ BOQ")
        fb_btn.clicked.connect(lambda _=False: self.set_tool("freebeam"))
        cb.addWidget(fb_btn)
        cb.addStretch(1)
        lay.addLayout(cb)

        # Build buttons — one per job; the less used ones on its ▾ menu.
        bb = QGridLayout()

        def btn(text, tip, fn, r, c, color, menu=None, span=1):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton{{background:{color};color:white;"
                            "font-weight:bold;padding:6px;border-radius:6px}}")
            if menu:
                m = QMenu(b)
                for label, f in menu:
                    m.addAction(label, lambda f=f: _safe(self, f))
                b.setMenu(m)                          # a click opens the menu
            else:
                b.clicked.connect(lambda _=False: _safe(self, fn))
            bb.addWidget(b, r, c, 1, span)
            return b
        self.build_btn = btn("✅ สร้าง/อัปเดตโมเดล", "ฐานราก ตอม่อ เสา คาน พื้น ผนัง ทุกชั้น + หลังคา "
                             "— เฉพาะโครงสร้าง / เฉพาะหลังคา: คลิกขวาที่ปุ่มนี้",
                             lambda: self.build(("structure", "roof")), 0, 0, "#2E7D4F")
        self.build_btn.setContextMenuPolicy(Qt.CustomContextMenu)

        def _build_menu(at):
            m = QMenu(self.build_btn)
            m.addAction("🏗 เฉพาะโครงสร้าง", lambda: _safe(self, lambda: self.build(("structure",))))
            m.addAction("🏠 เฉพาะหลังคา", lambda: _safe(self, lambda: self.build(("roof",))))
            m.exec(self.build_btn.mapToGlobal(at))
        self.build_btn.customContextMenuRequested.connect(_build_menu)
        # owner, 2 Dec: «สร้าง/อัปเดตโมเดล … ให้สร้างเฉพาะโมเดลที่สร้างขึ้นมาใหม่ เพื่อให้การรันเร็วขึ้น»
        self.update_btn = btn("⚡ อัปเดตเฉพาะส่วนที่เปลี่ยน",
                              "หลังจากสร้างโมเดลแล้ว: คงชิ้นที่ไม่เปลี่ยนไว้ในโมเดล ลบเฉพาะชิ้นที่เปลี่ยน/หายไป "
                              "และสร้างเฉพาะชิ้นใหม่ — เร็วกว่าสร้างใหม่ทั้งหลัง",
                              lambda: self.build(("structure", "roof"), incremental=True), 1, 0, "#3E8E5F")
        btn("▦ สร้างผังจากกริด…", "กำหนดระยะแกน 1-2-3 / A-B-C และจำนวนชั้น — ห้องทุกช่อง เสาทุกจุดตัด "
            "คานตามแนวกริด (เหมือนปุ่ม «โหมดกริด» ในแท็บ คสล.)", self.open_grid, 0, 1, "#2E6E7E")
        # นำเข้าแบบแปลน PDF (owner, 3 Dec «เมื่อนำเข้าแล้วให้สร้างเป็นโมเดล 3D … แยกเป็นชั้น ๆ»)
        btn("📄 นำเข้าแบบแปลน PDF / DXF / DWG…", "อ่านแบบแปลนพื้นจากไฟล์ PDF หรือไฟล์ CAD (DXF / DWG — แยกแปลนแต่ละชุดใน "
            "Model space ให้เอง มาตราส่วนตามหน่วยของไฟล์) เป็นห้อง ประตู หน้าต่าง "
            "แยกชั้นตามชื่อแปลน «ชั้น 1, ชั้น 2 …» แล้วสร้างโมเดล 3 มิติ — คำนวณโครงสร้าง BOQ แบบก่อสร้างต่อได้ทุกอย่าง",
            self.open_pdf_plan, 1, 1, "#4A5A8A")
        btn("📊 BOQ ตามหลักเกณฑ์ 2569…",
            "ถอดปริมาณตามหลักเกณฑ์กรมบัญชีกลาง (เผื่อตามมาตรฐาน ค่าแรง ว480) "
            "แล้วส่งเข้า ปร.1–ปร.4 · ประมาณราคาเอกชน 8 หมวด อยู่ในหน้าต่างนี้", None, 2, 0, "#7B3FA0",
            menu=(("📊 BOQ ตามหลักเกณฑ์ 2569 (ปร.1–ปร.4 · ราคาเอกชน 8 หมวด)…", self.open_boq),
                  ("📋 แบ็กอัพชีต (ถอดแบบรายชิ้น · Excel A4)…", self.save_backup_sheet),
                  ("🔌 งานระบบรายห้อง (ไฟฟ้า แอร์ น้ำอุ่น ขนาดสาย)…", self.open_mep),
                  ("💰 ผูกรายการราคากับชิ้นส่วนโมเดล (แท็บ ถอดปริมาณ)", self.send_rates)))
        btn("📐 ส่งออกแบบ…",
            "แบบก่อสร้างจากโมเดล กระดาษ A3 พร้อมตารางชื่อแบบ (PDF / DXF)", None, 2, 1, "#8A5A00",
            menu=(("📐 แบบก่อสร้างครบชุด 2D (A · S · SN · EE · M)…", self.open_drawings),
                  ("🧾 แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ…", self.open_drawings_takeoff),
                  ("✂ รูปตัดอาคาร (แนว X / แนว Y)…", self.export_sections),
                  ("🧮 ส่งออกโครงอาคารเป็น STAAD.Pro (.std)…", self.export_staad),
                  ("🖼 PDF แบบ 2D + ภาพ 3D…", self.open_drawings_3d)))
        # แสดงอาคาร 4D (owner, 3 Dec «เพิ่มอีก 1 ปุ่ม … แสดงอาคารที่สร้างให้โมเดลในรูป 4D สวยๆ อลังการ»)
        b4 = btn("🎬 แสดงอาคาร 4D (แผนงาน)",
                 "เล่นการก่อสร้างอาคารที่สร้างไว้ทีละขั้นตามแผนงาน CPM จาก BOQ: เข็ม ฐานราก ตอม่อ คานคอดิน "
                 "เสา คาน พื้น ทีละชั้น → โครงหลังคา มุงหลังคา → ก่อผนัง ฉาบ → งานระบบ ประตูหน้าต่าง ฝ้า ทาสี "
                 "งานภายนอก — แสดงวันที่ งานที่ทำ ความก้าวหน้า มูลค่างานสะสม กล้องหมุนรอบอาคาร",
                 self.show_4d, 3, 0, "#C2410C")
        b4.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #B91C1C,"
                         "stop:0.5 #EA580C,stop:1 #D97706);color:white;font-weight:bold;font-size:13px;"
                         "padding:8px;border-radius:7px}QPushButton:hover{background:#F97316}")
        # 5D (owner 20 Dec «เพิ่มปุ่ม 5D»): the model, the plan and the money together
        b5 = btn("💰 แสดงอาคาร 5D (แผนงาน + ค่าก่อสร้าง)",
                 "5D = โมเดล 3 มิติ + เวลา (แผนงาน CPM) + ค่าก่อสร้าง (BOQ ที่มีราคา): เล่นการก่อสร้างทีละวัน "
                 "พร้อมเงินที่จ่ายแล้ว เงินสัปดาห์นี้ เงินคงเหลือ และงานที่กำลังจ่ายเงินพร้อมมูลค่า "
                 "— ดูกระแสเงินสดและ S-Curve ได้ที่ «แผนงานก่อสร้าง»",
                 lambda: self.show_4d("cost"), 4, 0, "#047857", span=2)
        b5.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #065F46,"
                         "stop:0.5 #059669,stop:1 #10B981);color:white;font-weight:bold;font-size:13px;"
                         "padding:8px;border-radius:7px}QPushButton:hover{background:#34D399}")
        # แบ็กอัพชีต on the panel itself (owner 27 Dec «สร้างปุ่ม แบ็กอัฟชีพ ขี้นมาใหม่ เพื่อให้ใช้งานได้ง่ายขึ้น»)
        bk = btn("📋 แบ็กอัพชีต (ถอดแบบรายชิ้น · Excel A4)",
                 "บันทึกแบ็กอัพชีต การถอดแบบคำนวณปริมาณงานทุกชิ้น ตั้งแต่เสาเข็มถึงหลังคา — ตำแหน่ง ขนาด "
                 "วิธีคิด และปริมาณ ตรงกับ BOQ พิมพ์ A4 ได้ทันที (ไม่ต้องเปิดหน้าต่าง BOQ)",
                 self.save_backup_sheet, 5, 0, "#5B3A8E", span=2)
        bk.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #4C1D95,"
                         "stop:0.5 #6D28D9,stop:1 #7C3AED);color:white;font-weight:bold;font-size:13px;"
                         "padding:8px;border-radius:7px}QPushButton:hover{background:#8B5CF6}")
        # ลำดับขั้นตอนการก่อสร้าง (owner, 3 Dec «การสร้าง ให้สร้างจากเสาเข็มถึงหลังคา»)
        bs = btn("🏗 ก่อสร้างทีละขั้น (เสาเข็ม → หลังคา)",
                 "สร้างโมเดลขึ้นทีละขั้นตามลำดับการก่อสร้าง จากล่างขึ้นบน ทีละชั้น: ปักผัง → เสาเข็ม → ฐานราก "
                 "→ ตอม่อ → คานคอดิน → พื้นชั้นล่าง → เสา คาน พื้น ชั้น 1, 2, … → คานรับหลังคา → โครงหลังคา "
                 "→ มุงหลังคา → ก่อผนัง ฉาบ ทีละชั้น → งานระบบ ประตูหน้าต่าง ฝ้า พื้น ทาสี งานภายนอก",
                 self.show_sequence, 3, 1, "#0F766E")
        bs.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #115E59,"
                         "stop:0.5 #0D9488,stop:1 #0891B2);color:white;font-weight:bold;font-size:13px;"
                         "padding:8px;border-radius:7px}QPushButton:hover{background:#14B8A6}")
        lay.addLayout(bb)
        # The structure on its own, coloured by kind (as engineers check a
        # frame), and the standard looks at it: 3D, plan, four elevations.
        vb = QGroupBox("มุมมองโครงสร้าง")
        vl = QGridLayout(vb)
        vl.setSpacing(3)
        self.frame_btn = QPushButton("🦴 แสดงเฉพาะโครงสร้าง (สีตามชนิด)")
        self.frame_btn.setCheckable(True)
        self.frame_btn.setToolTip(
            "ซ่อนผนัง ประตู-หน้าต่าง หลังคา แล้วระบายสีโครงสร้าง: ฐานราก/ตอม่อ ม่วง · "
            "คานคอดิน ส้ม · คานชั้นบน/คานหลังคา น้ำเงิน · เสา เทาเข้ม · พื้น เขียว "
            "— กดอีกครั้งเพื่อกลับเป็นปกติ")
        self.frame_btn.toggled.connect(
            lambda on: _safe(self, lambda: self.frame_view(on)))
        vl.addWidget(self.frame_btn, 0, 0, 1, 2)
        # แสดงเหล็กเสริม (owner, 27 Nov): the concrete see-through, the bars of the marks inside
        self.rebar_btn = QPushButton("🔩 แสดงเหล็กเสริม")
        self.rebar_btn.setCheckable(True)
        self.rebar_btn.setToolTip(
            "คอนกรีตโปร่งแสง เห็นเหล็กเสริมด้านใน — เสา ตอม่อ (เหล็กยืน + เหล็กปลอก) · คาน (เหล็กบน-ล่าง + ปลอก "
            "ช่วง 2h ถี่) · ฐานราก (ตะแกรง 2 ทาง) · พื้น — ตามเบอร์ในรายการคำนวณ · กดอีกครั้งเพื่อซ่อน")
        self.rebar_btn.toggled.connect(
            lambda on: _safe(self, lambda: self.rebar_view(on)))
        vl.addWidget(self.rebar_btn, 0, 2, 1, 2)
        # แสดงไม้แบบ (owner, 3 Dec «ผมต้องการเลเยอร์มีไม้แบบแสดงด้วย»): the forms on the layer «ไม้แบบ»
        self.form_btn = QPushButton("🪵 แสดงไม้แบบ")
        self.form_btn.setCheckable(True)
        self.form_btn.setToolTip(
            "ไม้แบบหล่อคอนกรีตรอบฐานราก ตอม่อ เสา คาน และท้องพื้น — ไม้อัดดำ 20 มม. ไม้คร่าว 1½\"×3\" @0.50 ม. "
            "ไม้ค้ำยัน 1.5 ต้น/ม. ท้องคาน · 1.5 ต้น/ตร.ม. ท้องพื้น · พื้นที่ตรงกับ BOQ (หลักเกณฑ์ราคากลาง 2569 ข้อ 3.1)")
        self.form_btn.toggled.connect(lambda on: _safe(self, lambda: self.formwork_view(on)))
        vl.addWidget(self.form_btn, 3, 0, 1, 4)
        # อัตราส่วนการใช้งาน (owner 29 Dec «เพิ่มความสามารถด้านการคำนวณโครงสร้าง … ให้ใช้งานได้ง่ายขึ้น»): every
        # structural piece painted by how hard it works (demand ÷ capacity of the calc book), and a summary window
        self.ratio_btn = QPushButton("🌡 ระบายสีตามอัตราส่วนการใช้งาน")
        self.ratio_btn.setCheckable(True)
        self.ratio_btn.setToolTip(
            "ระบายสีโครงสร้างและโครงหลังคาตามอัตราส่วน แรงที่เกิด ÷ กำลังที่รับได้ (ตามรายการคำนวณ): "
            "เขียว ≤ 0.50 · เขียวอ่อน ≤ 0.70 · เหลือง ≤ 0.90 · ส้ม ≤ 1.00 · แดง > 1.00 ไม่ผ่าน · เทา ไม่มีผลคำนวณ "
            "— ซ่อนชิ้นอื่นไว้ กดอีกครั้งเพื่อกลับเป็นปกติ")
        self.ratio_btn.toggled.connect(lambda on: _safe(self, lambda: self.ratio_view(on)))
        vl.addWidget(self.ratio_btn, 4, 0, 1, 2)
        sum_btn = QPushButton("📊 สรุปโครงสร้าง…")
        sum_btn.setToolTip("ตารางอัตราส่วนสูงสุดและจำนวนที่ไม่ผ่านของแต่ละชนิด (หลังคา → พื้น → คาน → เสา → ฐานราก) "
                           "· 25 ชิ้นที่รับแรงมากที่สุด · จำนวนชิ้นงานคอนกรีต/งานเหล็ก · น้ำหนักเหล็กเสริมแยกขนาด")
        sum_btn.clicked.connect(lambda _=False: _safe(self, self.struct_summary))
        vl.addWidget(sum_btn, 4, 2, 1, 2)
        # แผนภาพโมเมนต์ / แรงเฉือนบนโมเดล (owner 29 Dec «ทำแผนภาพโมเมนต์ต่อ»): every beam's diagram in the chosen case
        from core import wanic_moment3d as M3
        self.diag_case = QComboBox()
        for key, text in M3.COMBOS:
            self.diag_case.addItem(text, key)
        self.diag_case.setToolTip("กรณีน้ำหนัก: กรณีออกแบบ = ตัวเลขเดียวกับรายการคำนวณ (SDM 1.4D+1.7L · WSD D+L) · "
                                  "D + L น้ำหนักใช้งาน · D น้ำหนักคงที่ · L น้ำหนักจร")
        self.diag_kind = QComboBox()
        for key, text in M3.KINDS:
            self.diag_kind.addItem(text, key)
        self.diag_btn = QPushButton("📈 แผนภาพบนโมเดล")
        self.diag_btn.setCheckable(True)
        self.diag_btn.setToolTip(
            "วาดแผนภาพโมเมนต์ดัด (หรือแรงเฉือน) ของคานทุกแนวบนโมเดล 3 มิติ ในระนาบดิ่งของคาน "
            "— โมเมนต์วาดด้านที่รับแรงดึง: แดง บวก (ท้องคาน) ใต้คาน · น้ำเงิน ลบ (บนคาน ที่หัวเสา) เหนือคาน · "
            "ค่าสูงสุดแต่ละแนวเขียนกำกับ · มาตราส่วนเดียวทั้งอาคาร · เปลี่ยนกรณีแล้ววาดใหม่ทันที · กดอีกครั้งเพื่อลบ")
        self.diag_btn.toggled.connect(lambda on: _safe(self, lambda: self.moment_view(on)))
        for w_ in (self.diag_case, self.diag_kind):
            w_.currentIndexChanged.connect(
                lambda _i: _safe(self, lambda: self.moment_view(True)) if self.diag_btn.isChecked() else None)
        vl.addWidget(self.diag_case, 5, 0, 1, 2)
        vl.addWidget(self.diag_kind, 5, 2)
        vl.addWidget(self.diag_btn, 5, 3)
        looks = QGridLayout()
        looks.setSpacing(3)
        vl.addLayout(looks, 1, 0, 2, 4)
                # ผลคำนวณชิ้นที่เลือก: click a column / beam / slab / footing / roof piece, then this — what the calc book
        # says about it (force, capacity, ratio, loads, M and V), the same figures as the book
        piece_btn = QPushButton("🔍 ผลคำนวณชิ้นที่เลือก")
        piece_btn.setToolTip("คลิกเลือกเสา คาน พื้น ฐานราก บันได หรือโครงหลังคาในโมเดลก่อน แล้วกดปุ่มนี้ — "
                             "แสดงแรงที่เกิด กำลังที่รับได้ อัตราส่วน ผ่าน/ไม่ผ่าน น้ำหนัก DL/LL "
                             "(ตัวเลขเดียวกับรายการคำนวณ)")
        piece_btn.clicked.connect(lambda _=False: _safe(self, self.piece_result))
        vl.addWidget(piece_btn, 8, 0, 1, 4)
        for i, (key, text) in enumerate((("iso", "3D"), ("top", "2D (บน)"),
                                         ("front", "รูปด้านหน้า"),
                                         ("back", "รูปด้านหลัง"),
                                         ("left", "รูปด้านซ้าย"),
                                         ("right", "รูปด้านขวา"))):
            b = QPushButton(text)
            b.setToolTip("มุมมองมาตรฐาน — รูปด้านเป็นภาพขนาน (ไม่มีทัศนมิติ)")
            b.clicked.connect(lambda _=False, k=key: _safe(self, lambda: self.look(k)))
            looks.addWidget(b, i // 3, i % 3)
        # see through the walls and roof (0–100 %), and everything back —
        # hiding one object is Edit ▸ Hide of the program itself
        ol = QHBoxLayout()
        ol.setContentsMargins(0, 0, 0, 0)
        # โปร่งใส (owner, 8 Dec «แก้ไขความโปร่งใส ให้เป็นแบบใส่เครื่องหมายถูก»): a tick box — ticked, the whole
        # model clear like the concrete of «แสดงเหล็กเสริม» (the bars inside seen), the slider fine-tunes it
        self.opacity_chk = QCheckBox("🪟 โปร่งใส")
        self.opacity_chk.setToolTip("ติ๊กเพื่อให้ทั้งโมเดลโปร่งใส เห็นเหล็กเสริมและชิ้นส่วนด้านใน "
                                    "(เหมือนคอนกรีตในโหมดแสดงเหล็กเสริม) · ติ๊กออกเพื่อกลับเป็นทึบ · "
                                    "เลื่อนแถบเพื่อปรับความใส")
        self.opacity_chk.toggled.connect(lambda on: _safe(self, lambda: self.transparent(on)))
        ol.addWidget(self.opacity_chk)
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setSingleStep(5)
        self.opacity_slider.setPageStep(10)
        self.opacity_slider.setValue(0)
        self.opacity_slider.setToolTip(
            "เลื่อนความโปร่งใสของวัตถุในโมเดล 0–100 % ผิวเป็นสีกระจกใส (0 = ทึบปกติ, 100 = กระจกใสที่สุด) "
            "— ไม่ได้แก้ไขวัตถุ แค่การแสดงผล")
        self.opacity_label = QLabel("0 %")
        self.opacity_label.setMinimumWidth(42)
        self.opacity_slider.valueChanged.connect(
            lambda v: _safe(self, lambda: self.set_transparency(v)))
        ol.addWidget(self.opacity_slider, 1)
        ol.addWidget(self.opacity_label)
        show_all = QPushButton("👁 แสดงทั้งหมด")
        show_all.setToolTip("ทุกวัตถุที่ซ่อนไว้กลับมาที่เดิม (รวมชิ้นที่ซ้อนอยู่ในกลุ่ม) เปิดทุกเลเยอร์ "
                            "ความโปร่งใสกลับเป็น 0 และออกจากมุมมองเฉพาะโครงสร้าง · "
                            "ซ่อนวัตถุที่เลือก: เมนู Edit ▸ Hide")
        show_all.clicked.connect(lambda _=False: _safe(self, self.show_everything))
        ol.addWidget(show_all)
        vl.addLayout(ol, 6, 0, 1, 4)              # below the ratio (4) and moment-diagram (5) rows (owner 29 Dec)
        toggles = QPushButton("☑ เปิด-ปิดโครงสร้างทีละรายการ…")
        toggles.setToolTip("รายการทุกชนิดในโมเดลแยกตามชั้น (เสาเข็ม ฐานราก ตอม่อ คานคอดิน เสาชั้น 1 … ผนัง "
                           "อะเส จันทัน อกไก่ แป วัสดุมุง …) ติ๊กเพื่อแสดง/ซ่อน — ตรวจทีละรายการได้ง่าย")
        toggles.clicked.connect(lambda _=False: _safe(self, self.open_toggles))
        vl.addWidget(toggles, 7, 0, 1, 4)
        lay.addWidget(vb)
        rm = QPushButton("ลบสิ่งที่สร้างโดย ออกแบบอาคาร")
        rm.clicked.connect(lambda _=False: _safe(self, self.remove_built))
        lay.addWidget(rm)
        # สร้างเพิ่มเติม (owner, 30 Nov): what the generator did not make, added by hand — in the
        # calculation, the BOQ (marked «สร้างเพิ่มเติม») and the model
        addrow = QWidget()
        ah = QHBoxLayout(addrow)
        ah.setContentsMargins(0, 0, 0, 0)
        ah.addWidget(QLabel("สร้างเพิ่มเติม:"))
        for text, kind in (("➕ ผนัง", "wall"), ("➕ คาน", "beam"), ("➕ เสา", "column"),
                           ("➕ หลังคา", "roof"), ("➕ ฐานราก", "footing")):
            b_ = QPushButton(text)
            b_.setToolTip("เพิ่มชิ้นส่วนนอกเหนือจากที่โปรแกรมสร้าง — นำไปคำนวณโครงสร้าง คิดค่าวัสดุและค่าแรง "
                          "และหมายเหตุ «สร้างเพิ่มเติม» ใน BOQ")
            b_.clicked.connect(lambda _=False, k=kind: _safe(self, lambda: self.add_extra(k)))
            ah.addWidget(b_)
        lay.addWidget(addrow)
        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        # the owner (25 พ.ย. 69): a changed model is calculated again, every item
        self.stale_row = QWidget()
        sr = QHBoxLayout(self.stale_row)
        sr.setContentsMargins(0, 0, 0, 0)
        self.stale_lbl = QLabel()
        self.stale_lbl.setWordWrap(True)
        self.stale_lbl.setStyleSheet("background:#FEF3C7; color:#92400E; border-radius:6px; padding:6px;")
        sr.addWidget(self.stale_lbl, 1)
        b = QPushButton("🔄 คำนวณโครงสร้างใหม่ทุกรายการ")
        b.setToolTip("ตรวจก่อนว่ามีโมเดลจริงและครบตามหลักวิศวกรรมอาคาร (ฐานราก/เสาเข็ม ตอม่อ คานคอดิน เสา คาน "
                     "ทุกชั้น คานรับหลังคา พื้น บันได หลังคา) นับคานยื่น พื้นยื่น — ขาดอะไรโปรแกรมเติมให้ "
                     "แล้วคำนวณทุกรายการ")
        b.clicked.connect(lambda _=False: _safe(self, self.recalc_structure))
        sr.addWidget(b)
        self.stale_row.setVisible(False)
        lay.addWidget(self.stale_row)

        # สร้างบ้านจากแบบตัวอย่าง (owner, 15 Dec «1.เลือกทรงหลังคา 2.เลือกสไตล์ 3.ตัวอย่างบ้านที่จะสร้าง … กดให้
        # สร้างขึ้นทันที») — at most 2 storeys, every room with its doors and windows, furnished and designed
        from core import wanic_house_gallery as HG
        hg = QGroupBox("🏡 สร้างอาคารจากแบบตัวอย่าง")
        hgf = QFormLayout(hg)
        # แยกเป็นสัดส่วน (owner 25 Dec «จุดนี้เกิดความสับสนของผู้ใช้ ผมต้องการให้แยกเป็นสัดส่วน ชัดเจน ให้ผู้ใช้เข้าใจได้ง่าย»):
        # ขั้นที่ 1 เลือกแบบ — ก. บ้านพักอาศัย หรือ ข. แบบสำเร็จรูป (อย่างใดอย่างหนึ่ง) · ขั้นที่ 2 จังหวัดและปรับเพิ่ม (ใช้กับทุกแบบ)
        # · ขั้นที่ 3 ภาพและปุ่มสร้าง; the box in use is framed
        step1 = QLabel("<b>ขั้นที่ 1 เลือกแบบ</b> — เลือก <b>ก.</b> หรือ <b>ข.</b> อย่างใดอย่างหนึ่ง "
                       "(เลือกอีกฝั่ง ฝั่งเดิมจะถูกยกเลิกให้เอง)")
        step1.setWordWrap(True)
        self.hg_box_a = QGroupBox("ก. บ้านพักอาศัย (ไม่เกิน 2 ชั้น): บ้านเดี่ยว บ้านแถว พูลวิลล่า มินิมอล")
        fa = QFormLayout(self.hg_box_a)
        self.hg_box_b = QGroupBox("ข. แบบสำเร็จรูป: แบบกรมโยธาฯ · อาคารราชการ · อาคารพาณิชย์ โรงงาน · บ้านผู้ประสบภัย")
        fb = QFormLayout(self.hg_box_b)
        box_c = QGroupBox("ขั้นที่ 2 ที่ตั้งและปรับเพิ่ม (ใช้กับทุกแบบ)")
        fc = QFormLayout(box_c)
        box_d = QGroupBox("ขั้นที่ 3 ดูภาพ แล้วกดสร้าง")
        fd = QFormLayout(box_d)
        self.hg_using = QLabel()
        self.hg_using.setWordWrap(True)
        self.hg_roof = QComboBox()
        for k_, v_ in HG.ROOFS.items():
            self.hg_roof.addItem(v_, k_)
        self.hg_style = QComboBox()
        for k_, v_ in HG.STYLES.items():
            self.hg_style.addItem(v_["name"], k_)
        smp = QWidget()
        sml = QHBoxLayout(smp)
        sml.setContentsMargins(0, 0, 0, 0)
        # ประเภท (owner 16 Dec «เพิ่มห้องแถว 2 ห้อง 3 ห้อง 4 ห้อง …», «เปลี่ยนเป็นบ้านแถว และเพิ่มเติมบ้าน พูลวิลล่า»)
        from core import wanic_house_catalog as HC_
        self.hg_kind = QComboBox()
        self.hg_kind.addItem("บ้านเดี่ยว", "house")
        for k_, (tn_, _u) in HC_.ROW_FAMILIES.items():
            self.hg_kind.addItem(tn_, k_)
        for k_, (tn_, _u) in HC_.POOL_FAMILIES.items():
            self.hg_kind.addItem(tn_, k_)
        for k_, (tn_, _u) in HC_.WOOD_FAMILIES.items():
            self.hg_kind.addItem(tn_, k_)
        for k_, (tn_, _u) in HC_.UPOOL_FAMILIES.items():
            self.hg_kind.addItem(tn_, k_)
        for k_, v_ in HC_.SET_FAMILIES.items():
            self.hg_kind.addItem(v_[0], k_)
        self.hg_kind.setToolTip("บ้านเดี่ยว 1,600 หลัง บ้านแถว 2 / 3 / 4 คูหา อย่างละ 100 แบบ หรือพูลวิลล่า 2–6 ห้องนอน "
                                "อย่างละ 100 หลัง มีสระว่ายน้ำพร้อมอุปกรณ์ (หลายทรงหลังคา) มินิมอลขาว-ไม้ 1–5 ห้องนอน อย่างละ 50 หลัง มินิมอลเทา-ขาว 1–3 ห้องนอน อย่างละ 15 หลัง เพิงหมาแหงนเทาเข้ม 1–3 ห้องนอน ตัวแอลและตัวไอ อย่างละ 15 หลัง บ้านจั่วขาวหน้าต่างโค้ง 1–3 ห้องนอน อย่างละ 10 หลัง "
                                "บ้านจั่วซ้อนขาว-ไม้ระแนง มินิมอลต่างระดับขาว-ไม้ฝา และหมาแหงนตลอดแนวขาว-ไม้ฝา 1–4 ห้องนอน อย่างละ 15 หลัง "
                                "พูลวิลล่าตัวยู สระกลางบ้าน 2–8 ห้องนอน อย่างละ 1 หลัง "
                                "— ทุกแบบไม่เกิน 2 ชั้น ช่วงคานไม่ถึง 5 ม. ไม่เป็นงานวิศวกรรมควบคุม")
        self.hg_floors = QComboBox()
        for t_, v_ in (("ทุกแบบ", 0), ("ชั้นเดียว", 1), ("2 ชั้น", 2)):
            self.hg_floors.addItem(t_, v_)
        self.hg_sample = QComboBox()
        self._fill_house_samples()
        pick_ = QPushButton("🖼 เลือกจากรูป…")
        pick_.setToolTip("ดูแบบบ้าน 1,600 หลัง (8 ทรงหลังคา × ชั้นเดียว 100 + 2 ชั้น 100) เป็นรูป: ผังบริเวณคู่กับ"
                         "ภาพ 3 มิติ แล้วคลิกเลือก")
        pick_.clicked.connect(lambda _=False: _safe(self, self.pick_house))
        sml.addWidget(self.hg_kind)
        sml.addWidget(self.hg_floors)
        sml.addWidget(self.hg_sample, 1)
        sml.addWidget(pick_)
        fa.addRow("1. ทรงหลังคา", self.hg_roof)
        # 1.1 แบบกรมโยธาธิการและผังเมือง · 1.2 อาคารราชการ (owner 16 Dec «ให้มีเฉพาะแบบอาคาร ของกรมโยธาธิการและ
        # ผังเมืองที่แจกให้กับประชาชน ทุกแบบเข้ามาอยู่ในนี้», «เพิ่ม 1.2 อาคารราชการ …») — wanic_public_plans
        from core import wanic_public_plans as PP_
        self._pub_code = None
        self.hg_pub = {}
        for key_, groups_, first_ in (("dpt", PP_.DPT_GROUPS, "— เลือกแบบของกรมโยธาธิการและผังเมือง (103 แบบ) —"),
                                      ("gov", PP_.GOV_GROUPS, "— เลือกอาคารราชการ —"),
                                      ("biz", PP_.BIZ_GROUPS, "— เลือกอู่ซ่อมรถ โรงรับซื้อของเก่า โกดัง ร้านกาแฟ "
                                                              "ร้านสะดวกซื้อ —"),
                                      ("rel", PP_.REL_GROUPS, "— เลือกงบ 200,000–400,000 บาท (55 แบบ มีห้องน้ำทุกแบบ) —")):
            cbx = QComboBox()
            cbx.addItem(first_, "")
            for g_ in groups_:
                es_ = PP_.entries(g_)
                if not es_:
                    continue
                cbx.insertSeparator(cbx.count())
                cbx.addItem(f"【{PP_.GROUPS[g_]}】", "")
                cbx.setItemData(cbx.count() - 1, 0, Qt.UserRole - 1)      # a heading, not a choice
                for e_ in es_:
                    cbx.addItem("   " + PP_.label(e_), e_["code"])
            cbx.setMaxVisibleItems(24)
            cbx.currentIndexChanged.connect(lambda _i, k=key_: self._house_public_changed(k))
            self.hg_pub[key_] = cbx
        self.hg_pub_info = QLabel()
        self.hg_pub_info.setWordWrap(True)
        self.hg_pub_info.setOpenExternalLinks(True)
        self.hg_pub_info.setStyleSheet("color:#1F4E79;")
        self.hg_pub_info.setVisible(False)
        fb.addRow("ข.1 แบบกรมโยธาฯ", self.hg_pub["dpt"])
        fb.addRow("ข.2 อาคารราชการ", self.hg_pub["gov"])
        # 1.3 (owner 25 Dec «เพิ่ม โรงงาน ซ่อม รถ โรงงานรับซื้อของเก่า โกดัง ร้านกาแฟ … ร้านสะดวกซื้อ หลายแบบ»
        # + «เพิ่มเป็นเมนูใหม่ ได้เลย») — wanic_biz_plans
        fb.addRow("ข.3 อาคารพาณิชย์ โรงงาน", self.hg_pub["biz"])
        # ข.4 (owner 25 Dec «อาคารช่วยเหลือ ผู้ประสบภัย … อย่างละ 5 หลัง สร้างเมนูใหม่ ให้มีห้องน้ำด้วย» + «ปรับเป็น
        # ราคาที่เป็นไปได้ 2 แสน ถึง 4 แสน») — wanic_relief_plans
        fb.addRow("ข.4 บ้านช่วยเหลือผู้ประสบภัย", self.hg_pub["rel"])
        fb.addRow("", self.hg_pub_info)
        fa.addRow("2. สไตล์", self.hg_style)
        fa.addRow("3. แบบบ้าน", smp)
        # 4. จังหวัดที่สร้าง (owner 16 Dec «ให้นำรายการคำนวณโครงสร้างของแต่ละจังหวัดเข้ามาใช้ เพื่อความปลอดภัยของ
        # ผู้อยู่อาศัย»): the province's wind zone (มยผ. 1311-50) and seismic area (กฎกระทรวง 2564) go into the
        # design of the house, and its material prices into the BOQ
        from core import wanic_province as PV_
        pvw = QWidget()
        pvv = QVBoxLayout(pvw)
        pvv.setContentsMargins(0, 0, 0, 0)
        self.hg_prov = QComboBox()
        self.hg_prov.addItem("— เลือกจังหวัดที่สร้าง —", "")
        for region_, names_ in PV_.REGIONS.items():
            self.hg_prov.insertSeparator(self.hg_prov.count())
            for name_ in names_:
                self.hg_prov.addItem(name_, name_)
                self.hg_prov.setItemData(self.hg_prov.count() - 1, region_, Qt.ToolTipRole)
        self.hg_prov.setCurrentIndex(max(self.hg_prov.findData(self.data().get("province") or ""), 0))
        self.hg_prov.setToolTip("แรงลมตามเขตลมของจังหวัด (มยผ. 1311-50) และแผ่นดินไหวตามบริเวณของจังหวัด "
                                "(กฎกระทรวง 2564 · ประกาศ มท. 2567) ใช้ออกแบบเสา คาน ฐานราก "
                                "· ราคาวัสดุใช้ของพาณิชย์จังหวัด")
        self.hg_prov_info = QLabel()
        self.hg_prov_info.setWordWrap(True)
        self.hg_prov_info.setStyleSheet("color:#1F5E3A;")
        # อำเภอ (owner 29 Dec «ยังไม่แสดงอำเภอ แสดงจุดนี้»): the same district as the BOQ window's
        self.hg_dist = QComboBox()
        self.hg_dist.setToolTip("ค่าแผ่นดินไหว Ss, S1 ตามอำเภอ (มยผ. 1301/1302-61 ตารางที่ 1.4-1) — "
                                "ยังไม่เลือก โปรแกรมใช้ค่าสูงสุดของจังหวัด")
        self._hg_place = None                        # (province, district) of the job last shown here
        prow = QHBoxLayout()
        prow.setContentsMargins(0, 0, 0, 0)
        prow.addWidget(self.hg_prov, 1)
        prow.addWidget(QLabel("อำเภอ"))
        prow.addWidget(self.hg_dist, 1)
        pvv.addLayout(prow)
        fc.addRow("จังหวัดที่สร้าง", pvw)
        fc.addRow(self.hg_prov_info)                 # across the box: as tall as its lines need
        self.hg_prov.currentIndexChanged.connect(lambda _i: self._house_province_changed())
        self.hg_dist.currentIndexChanged.connect(lambda _i: _safe(self, self._house_district_changed))
        self._sync_house_place(self.data())
        # ปรับเพิ่มให้พอใจ (owner, 15 Dec «ให้ผู้ใช้เลือกให้พอใจ»): the car port and the plan left for right
        opt = QWidget()
        opl = QHBoxLayout(opt)
        opl.setContentsMargins(0, 0, 0, 0)
        self.hg_car = QComboBox()
        for t_, v_ in (("โรงจอดรถตามแบบ", None), ("ไม่มีโรงจอดรถ", ""), ("โรงจอดรถ 1 คัน", "1"),
                       ("โรงจอดรถ 2 คัน", "2")):
            self.hg_car.addItem(t_, v_)
        self.hg_mirror = QCheckBox("กลับผังซ้าย–ขวา")
        opl.addWidget(self.hg_car)
        opl.addWidget(self.hg_mirror)
        opl.addStretch(1)
        fc.addRow("ปรับเพิ่ม", opt)
        # 5. ผังบริเวณคู่กับภาพ 3 มิติ — ดูได้ทั้ง 4 ด้าน (owner, 15 Dec «เพิ่มรูปภาพให้เห็นทั้ง 4 ด้านด้วย»)
        pv = QWidget()
        pvl = QHBoxLayout(pv)
        pvl.setContentsMargins(0, 0, 0, 0)
        self.hg_plan = QLabel()
        self.hg_plan.setToolTip("ผังบริเวณ (ด้านหน้าอยู่ล่าง)")
        self.hg_preview = QLabel()
        self.hg_preview.setAlignment(Qt.AlignCenter)
        self.hg_preview.setMinimumSize(380, 250)
        self.hg_preview.setToolTip("ภาพ 3 มิติของบ้านที่จะสร้าง — กดปุ่มด้านล่างเพื่อดูแต่ละด้าน")
        pvl.addWidget(self.hg_plan)
        pvl.addWidget(self.hg_preview, 1)
        fd.addRow(self.hg_using)
        fd.addRow("ผังบริเวณ / ภาพ", pv)
        sides = QWidget()
        sdl = QHBoxLayout(sides)
        sdl.setContentsMargins(0, 0, 0, 0)
        from core import wanic_house_render as HR
        self.hg_side_b = []
        self._hg_side, self._hg_views, self._hg_key = 0, None, None
        for k_, (nm_, _az) in enumerate(HR.SIDES):
            b_ = QPushButton(nm_)
            b_.setCheckable(True)
            b_.setChecked(k_ == 0)
            b_.clicked.connect(lambda _=False, k=k_: self._house_side(k))
            sdl.addWidget(b_)
            self.hg_side_b.append(b_)
        self.hg_cut_bs = []                          # the cut-away pictures, ก-ก through a bathroom and ข-ข
        for k_, (nm_, tip_) in enumerate((("✂ รูปตัด ก-ก", "ภาพ 3 มิติ ตัดผ่านห้องน้ำ เห็นห้องภายใน สุขภัณฑ์ เฟอร์นิเจอร์"),
                                          ("✂ รูปตัด ข-ข", "ภาพ 3 มิติ ตัดอีกแนวตั้งฉากกัน ผ่านห้องนอน/ห้องใหญ่"))):
            cb_ = QPushButton(nm_)
            cb_.setCheckable(True)
            cb_.setEnabled(False)
            cb_.setToolTip(tip_ + " — กดที่ภาพเพื่อดูขยายทั้ง 2 รูป")
            cb_.clicked.connect(lambda _=False, k=k_: _safe(self, lambda: self._house_sections(k)))
            sdl.addWidget(cb_)
            self.hg_cut_bs.append(cb_)
        self.hg_cut_b = self.hg_cut_bs[0]
        self._hg_cut, self._hg_cut_k = None, None
        sheet_b = QPushButton("📄 แผ่นแบบ 4 ด้าน + ผัง + งบประมาณ…")
        sheet_b.setToolTip("ภาพ 4 ด้าน ผังห้อง ขนาด ห้องนอน/ห้องน้ำ พื้นที่ และงบก่อสร้างโดยประมาณ ในแผ่นเดียว "
                           "(บันทึกเป็นรูปได้)")
        sheet_b.clicked.connect(lambda _=False: _safe(self, self.house_sheet))
        sdl.addWidget(sheet_b)
        self.hg_side_b_sheet = sheet_b
        fd.addRow("", sides)
        self._hg_pending = None
        self.hg_preview.installEventFilter(self)
        _RenderJobs.get().done.connect(self._house_rendered)
        go_h = QPushButton("🏗 สร้างบ้านทันที")
        go_h.setStyleSheet("background:#2E7D4F; color:white; font-weight:bold; padding:6px;")
        go_h.setToolTip("วางห้อง ประตู หน้าต่าง ห้องนอน ห้องน้ำ ทางเดิน บันได (บ้าน 2 ชั้น) เฟอร์นิเจอร์และสุขภัณฑ์ "
                        "ตามแบบที่เลือก ออกแบบโครงสร้างให้ผ่าน แล้วสร้างโมเดล 3 มิติทันที — แทนผังเดิม")
        go_h.clicked.connect(lambda _=False: _safe(self, self.build_sample_house))
        fd.addRow(go_h)
        for w_ in (step1, self.hg_box_a, self.hg_box_b, box_c, box_d):
            hgf.addRow(w_)
        self.hg_style.currentIndexChanged.connect(lambda _i: self._house_style_changed())
        self.hg_roof.currentIndexChanged.connect(lambda _i: self._house_roof_changed())
        self.hg_floors.currentIndexChanged.connect(lambda _i: self._house_roof_changed())
        self.hg_kind.currentIndexChanged.connect(lambda _i: self._house_kind_changed())
        self.hg_sample.currentIndexChanged.connect(lambda _i: self._house_sample_picked())
        self.hg_car.currentIndexChanged.connect(lambda _i: self._house_preview())
        self.hg_mirror.toggled.connect(lambda _on: self._house_preview())
        self._house_style_changed()
        self._house_mark_in_use()
        lay.addWidget(hg)

        # Settings.
        self.fields = {}
        st = QGroupBox("ชั้นและผนัง")
        sf = QFormLayout(st)

        def num(key, label, lo, hi, step=0.05, dec=2, suffix=" ม."):
            sp = _spin(lo, hi, float(B.DEFAULT_SETTINGS[key]), step, dec,
                       suffix)
            sp.editingFinished.connect(self._save_settings)
            self.fields[key] = sp
            sf.addRow(label, sp)

        def pair(k1, k2, label):
            row = QHBoxLayout()
            for k in (k1, k2):
                sp = _spin(0.05, 5, float(B.DEFAULT_SETTINGS[k]))
                sp.editingFinished.connect(self._save_settings)
                self.fields[k] = sp
                row.addWidget(sp)
            sf.addRow(label, row)
        num("floor_h", "ความสูงชั้น (พื้นถึงพื้น)", 2.0, 10.0, 0.1)
        num("floor_lift", "พื้นชั้น 1 สูงจากดินเดิม (ใต้ถุนเดินท่อ 0.50–0.80)", 0.0, 3.0, 0.05)
        num("grid", "ระยะกริดผัง", 0.05, 5.0, 0.05)
        self.walls = QCheckBox("สร้างผนังก่ออิฐรอบห้อง")
        self.walls.toggled.connect(lambda _v: self._save_settings())
        sf.addRow(self.walls)
        self.combos, self.checks = {}, {}

        def combo(key, label, items):
            c = QComboBox()
            for data_, text in items:
                c.addItem(text, data_)
            c.currentIndexChanged.connect(lambda _i: self._save_settings())
            self.combos[key] = c
            sf.addRow(label, c)

        def check(key, text, tip=""):
            c = QCheckBox(text)
            c.setToolTip(tip)
            c.toggled.connect(lambda _v: self._save_settings())
            self.checks[key] = c
            sf.addRow(c)
        walls_items = [(k, f"{k} {v[0]} (เนื้อผนัง {v[1] * 100:g} ซม.)")
                       for k, v in B.WALL_TYPES.items()]
        combo("ext_wall", "ผนังภายนอก", walls_items)
        combo("int_wall", "ผนังภายใน", walls_items)
        pl = [(v, f"{v * 100:g} ซม.") for v in B.PLASTER_T]
        combo("ext_plaster_t", "ฉาบปูนผนังภายนอก หนา", pl)
        combo("plaster_t", "ฉาบปูนผนังภายใน หนา", pl)
        from core import wanic_arris as AR
        combo("edge_bead", "จับเซี้ยม มุมเสา-ขอบช่องเปิด", [(k, v[0]) for k, v in AR.METHODS.items()])
        combo("edge_mortar", "ปูนจับเซี้ยม", list(AR.MORTARS.items()))
        check("wall_flush", "ผนังภายนอกชิดผิวนอกเสา (ผนังภายในอยู่กึ่งกลางเสา)",
              "ตามแบบมาตรฐาน มยผ./วสท.: ผิวนอกผนังก่อเสมอผิวนอกเสาและคาน "
              "เพื่อให้ฉาบปูนต่อเนื่องไม่มีบ่า")
        check("plaster_3d", "สร้างผิวฉาบปูนเป็นชิ้นแยก (เลเยอร์ฉาบภายใน/ภายนอก)")
        check("grid_3d", "แสดงเส้นกริดบนพื้นดิน (1, 2, 3 … ซ้ายไปขวา · A, B, C … หน้าไปหลัง พร้อมระยะ)",
              "เส้นกริดเดียวกับแบบแปลน นับจากมุมหน้าซ้ายของอาคาร ช่วยให้อ่านตำแหน่งเสา/คานในโมเดลได้ง่าย")
        combo("layer_mode", "เลเยอร์อัตโนมัติ",
              [("name", "ตามชื่อชิ้นส่วน (เช่น เสา C1 20×20 ซม. · ชั้น 1 · D-3)"),
               ("type", "ตามชนิดและขนาด (เช่น เสา C1 20×20 ซม.)"),
               ("floor", "ตามชนิดและชั้น (เช่น เสา C1 20×20 ซม. · ชั้น 1)"),
               ("category", "ตามหมวดงาน 15 หมวด (เช่น 04 งานโครงสร้างคอนกรีต)"),
               ("", "ไม่แยกเลเยอร์")])
        num("band", "เสาเอ็น-ทับหลังรอบประตู/หน้าต่าง (0 = ไม่มี)", 0.0, 0.3, 0.01)
        check("slot_snap", "วางประตู/หน้าต่าง 3 ตำแหน่ง (กลางช่วง · ชิดเสาซ้าย/ขวา 25 ซม.)",
              "คลิกใกล้ตำแหน่งใด โปรแกรมวางที่ตำแหน่งมาตรฐานที่ใกล้ที่สุด — หัวหน้าต่าง"
              "แนวเดียวกับหัวประตู")
        lay.addWidget(st)
        fin = QGroupBox("ฝ้า บัวผนัง และงานระบบ")
        sf_keep = sf
        sf = QFormLayout(fin)
        combo("ceiling_type", "ฝ้าภายใน (ทุกห้อง)",
              [("cline", "ยิปซัมบอร์ดฉาบเรียบ โครงซีลาย (ว480 2.2.3)"),
               ("tbar", "ยิปซัมบอร์ด โครง T-bar (ว480 2.2.4)"),
               ("none", "ไม่มีฝ้า")])
        trim = QHBoxLayout()
        self.skirt_btn = QPushButton("🧱 บัวเชิงผนัง")
        self.skirt_btn.setCheckable(True)
        self.skirt_btn.setToolTip("ติด/ไม่ติดบัวเชิงผนังทุกห้อง (ห้องที่บุกระเบื้องผนังสูง "
                                  "≥ 1.20 ม. ไม่ต้องมีบัว) — คิดใน BOQ ตาม ว480 2.4.17")
        self.skirt_btn.toggled.connect(lambda on: self._toggle_trim("skirting", on))
        self.cornice_btn = QPushButton("〰 บัวฝ้า")
        self.cornice_btn.setCheckable(True)
        self.cornice_btn.setToolTip("ติด/ไม่ติดบัวฝ้า (ไม้มอบฝ้าสำเร็จรูป) รอบห้องที่มีฝ้า "
                                    "— ว480 2.2.5")
        self.cornice_btn.toggled.connect(lambda on: self._toggle_trim("cornice", on))
        trim.addWidget(self.skirt_btn)
        trim.addWidget(self.cornice_btn)
        sf.addRow("บัวผนัง", trim)
        combo("skirting_type", "ชนิดบัวเชิงผนัง",
              [(k, v[0]) for k, v in B.SKIRTING_TYPES.items()])
        # บัวหลายแบบ: drag a chip onto a room in the plan (each room its own)
        from views.tray import FlowLayout
        chips = QWidget()
        cl = FlowLayout(chips, spacing=3)
        for key_, spec_ in list(B.SKIRTING_TYPES.items()) + [("none", ("ไม่มีบัว",))]:
            cl.addWidget(_SkirtChip(key_, spec_[0].replace("บัวเชิงผนัง", "").split(" สูง")[0].strip() or spec_[0]))
        sf.addRow("ลากไปวางในห้อง", chips)
        check("mep", "งานระบบตามห้อง: ไฟฟ้า ปรับอากาศ สุขาภิบาล ภายนอก (หมวด 1, 11–15)",
              "แอร์ในห้องนอน/ห้องนั่งเล่น (800/900 BTU ต่อ ตร.ม.) ติดใต้ฝ้า 15 ซม. · "
              "ดวงโคม 1 ชุด/9 ตร.ม. · เต้ารับ สวิตช์ ตู้ไฟ หลักดิน (วสท.) · ท่อประปา "
              "ท่อน้ำทิ้ง ฟลอร์เดรน ถังบำบัด (มยผ.) · ท่อระบายน้ำรอบอาคาร ทางเท้า")
        check("head_plate", "เพลทหัวเสา 200×200×9 มม. + J-bolt 4-DB12 ฝัง 60 ซม.")
        check("struts", "ตุ๊กตาและค้ำยันในโครงถัก (ดั้ง-ขื่อ-จันทัน)")
        combo("truss", "แบบโครงถัก", list(B.TRUSS_TYPES.items()))
        num("walk_w", "ทางเท้ารอบอาคาร กว้าง (จากผิวเสา)", 0.0, 3.0, 0.05)
        num("drain_off", "ท่อระบายน้ำห่างอาคาร (จากผิวเสา)", 0.4, 5.0, 0.1)
        num("users", "ผู้ใช้อาคาร — ขนาดถังบำบัด บ่อดักไขมัน", 0, 200, 1, 0, " คน")
        self.fields["users"].setSpecialValueText("อัตโนมัติ (ห้องนอน × 2 คน ขั้นต่ำ 4)")
        sf = sf_keep
        lay.addWidget(fin)
        self.library = LibraryBox(self)
        lay.addWidget(self.library)

        # the stairs' defaults (width, riser, going, waist) are set in «บันได คสล.…» (แท็บ คสล.)

        rf = QGroupBox("หลังคา")
        rff = QFormLayout(rf)
        self.roof = QComboBox()
        for k, v in list(B.ROOF_TYPES.items()) + [(B.FLAT_ROOF, B.FLAT_ROOF_NAME), ("none", "ไม่สร้างหลังคา")]:
            self.roof.addItem(v, k)
        self.roof.currentIndexChanged.connect(lambda _i: self._nordic_defaults())
        self.roof.currentIndexChanged.connect(lambda _i: self._save_settings())
        rff.addRow("แบบหลังคา", self.roof)
        fm = QWidget()
        fml = QHBoxLayout(fm)
        fml.setContentsMargins(0, 0, 0, 0)
        for text, preset in (("โครงเหล็กรูปพรรณ", B.STEEL_FRAME), ("โครงไม้", B.TIMBER_FRAME)):
            b = QPushButton(text)
            b.setToolTip("ตั้งขนาดชิ้นส่วนโครงหลังคาทั้งชุดตามแบบมาตรฐาน — แก้รายชิ้นได้ด้านล่าง")
            b.clicked.connect(lambda _=False, pr=preset: self._frame_preset(pr))
            fml.addWidget(b)
        rff.addRow("วัสดุโครงหลังคา", fm)
        self.roof_mode = QComboBox()
        self.roof_mode.addItem("ตามรูปผัง (ตัว L / T มีราง)", "plan")
        self.roof_mode.addItem("คลุมกรอบสี่เหลี่ยมทั้งหลัง", "bbox")
        self.roof_mode.currentIndexChanged.connect(
            lambda _i: self._save_settings())
        rff.addRow("รูปหลังคา", self.roof_mode)
        # ชุดบ้านมินิมอลสำเร็จรูป (owner, 8 Dec «มินิมอลต้องเป็นแบบนี้ จัดชุดมาได้เลย» · MB D23 D24 D28 D35)
        from core import wanic_minimal as MN
        hs = QWidget()
        hsl = QHBoxLayout(hs)
        hsl.setContentsMargins(0, 0, 0, 0)
        self.house_set = QComboBox()
        for code_, (title_, _r, _o) in MN.SETS.items():
            self.house_set.addItem(title_, code_)
        go_ = QPushButton("🏠 วางชุดนี้")
        go_.setToolTip("วางผังห้อง ประตู หน้าต่าง หลังคามินิมอลชุดที่ 4 ซุ้มกรอบหน้า ระแนงไม้ ครีบ ช่องลม "
                       "และหลังคาระเบียง ตามแบบอ้างอิง — แทนผังชั้น 1 เดิม แก้ไขต่อได้ทุกส่วน")
        go_.clicked.connect(lambda _=False: _safe(self, lambda: self.load_house_set(self.house_set.currentData())))
        hsl.addWidget(self.house_set, 1)
        hsl.addWidget(go_)
        rff.addRow("ชุดบ้านมินิมอล", hs)
        # ล็อครูปแบบชุด (owner, 8 Dec «ล็อครูปแบบไว้เลยว่าชุดอะไร»): the set's roof, colours and facade stay
        self.set_lock = QCheckBox("🔒 ล็อครูปแบบชุด")
        self.set_lock.setToolTip("ล็อกหลังคา สี ซุ้มกรอบ ระแนง ครีบ ช่องลม และหลังคาระเบียงตามชุดที่วาง "
                                 "— เปลี่ยนรูปหลังคาหรือสีได้เมื่อเอาเครื่องหมายออก")
        self.set_lock.toggled.connect(lambda on: _safe(self, lambda: self._lock_set(on)))
        self.set_name = QLabel("")
        self.set_name.setWordWrap(True)
        lk_ = QWidget()
        lkl = QHBoxLayout(lk_)
        lkl.setContentsMargins(0, 0, 0, 0)
        lkl.addWidget(self.set_lock)
        lkl.addWidget(self.set_name, 1)
        rff.addRow("", lk_)
        # เพิงหมาแหงน: which side the rain runs off (owner, 27 Nov)
        self.shed_drain = QComboBox()
        for k_, th_ in B.SHED_DRAIN.items():
            self.shed_drain.addItem(f"น้ำฝนไหลออก{th_}", k_)
        self.shed_drain.setToolTip("หลังคาเพิงหมาแหงน (ลาดเดียว): ชายคาต่ำอยู่ด้านที่เลือก ทุกส่วนของหลังคาเป็นระนาบเดียว "
                                   "น้ำไม่ไหลลงหลังคาส่วนอื่น")
        self.shed_drain.currentIndexChanged.connect(lambda _i: self._save_settings())
        rff.addRow("ทิศน้ำฝน (ลาดเดียว)", self.shed_drain)
        sf_backup = sf
        sf = rff
        num("pitch", "ความชัน", 5.0, 60.0, 1.0, 1, "°")
        num("overhang", "ชายคายื่น", 0.0, 3.0, 0.1)
        num("rafter_sp", "ระยะจันทัน (ไม่เกิน)", 0.3, 3.0, 0.01)
        self.fields["rafter_sp"].setToolTip("ระยะที่กำหนดเป็นระยะสูงสุด — ช่วงที่หารไม่ลงตัว "
                                            "โปรแกรมแบ่งเท่ากันให้ชิดขึ้นเล็กน้อย เช่น 0.98 0.97 ม. · "
                                            f"หลังคามินิมอล ชุด 1–4: ไม่เกิน {B.MINI_RAFTER_SP:.2f} ม. "
                                            "(ใส่ค่าที่น้อยกว่าเพื่อให้จันทันถี่ขึ้น)")
        # owner 26 Dec «ระยะจันทัน สั่งแล้ว ไม่ขยับ»: on a minimal roof a larger value was cut to 0.80 without a word
        self.fields["rafter_sp"].editingFinished.connect(self._rafter_cap)
        self.roof.currentIndexChanged.connect(lambda _i: self._rafter_cap())
        num("purlin_sp", "ระยะแป ตามแนวลาด (ไม่เกิน)", 0.2, 2.0, 0.01)
        self.fields["purlin_sp"].setToolTip("ระยะสูงสุดตามระยะซ้อนทับของกระเบื้อง (ซีแพคโมเนีย "
                                            "0.32 ม.) — แบ่งเท่ากันจากแปตัวล่างถึงแปตัวบนชิดสัน")
        num("solar_kg", "แผงโซลาร์เซลล์บนหลังคา", 0.0, 60.0, 1.0, 0, " กก./ตร.ม.")
        self.fields["solar_kg"].setToolTip("น้ำหนักแผงโซลาร์ + รางยึด (ทั่วไป 12–20 กก./ตร.ม.) — รวมเป็น "
                                           "น้ำหนักบรรทุกคงที่ของแป จันทัน อเส ไปจนถึงฐานราก; 0 = ไม่มีแผง")
        check("sarking", "มีแผ่นรองใต้กระเบื้อง (sarking) 6 กก./ตร.ม.",
              "แผ่นสะท้อนความร้อน/รองรับน้ำรั่วใต้ระแนง — รวมเป็นน้ำหนักคงที่ของแป จันทัน ลงถึงฐานราก")
        check("roof_ceiling", "ฝ้าติดใต้จันทัน (ฝ้าเอียง) 25 กก./ตร.ม.",
              "ฝ้า + โครงฝ้ายึดกับโครงหลังคา — รวมเป็นน้ำหนักคงที่ของแป จันทัน ลงถึงฐานราก")
        pf = QComboBox()
        pf.addItem("หันปากแปขึ้นทางอกไก่ (มาตรฐาน)", "ridge")
        pf.addItem("หันปากแปลงทางชายคา", "eave")
        pf.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["purlin_face"] = pf
        rff.addRow("การวางแป", pf)
        # รั้วและประตูรั้วรอบที่ดิน (owner, 27 Nov)
        from core import wanic_fence as FE_
        fen = QComboBox()
        for k_, th_ in FE_.KINDS.items():
            fen.addItem(th_, k_)
        fen.setToolTip("รั้วตามแนวเขตที่ดินของผังบริเวณ (ระยะร่นรอบอาคาร) — เสา คสล. ทุก 3 ม. คานคอดินรั้ว "
                       "ประตูรั้วบานเลื่อนกลางด้านหน้า · คิดใน BOQ หมวดงานภายนอก และมีแผ่นแบบขยายรั้ว")
        fen.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["fence"] = fen
        rff.addRow("รั้วรอบที่ดิน", fen)
        # โรงจอดรถแยกจากตัวอาคาร (owner, 8 Dec): every roof type — asked on the first build
        from core import wanic_carport as CP_
        cpt = QComboBox()
        for k_, th_ in CP_.KINDS.items():
            cpt.addItem(th_, k_)
        cpt.setToolTip("โรงจอดรถโมเดิร์นตั้งแยกข้างบ้าน (ด้านขวา ห่างชายคาบ้าน 1.00 ม.) — เสา-คานเหล็กกล่องสีเข้ม "
                       "หลังคาเมทัลชีทบุฉนวน ลาด 5° เชิงชายเรียบสีขาว ระแนงไม้เทียมด้านหลัง พื้น คสล. กันล้อ "
                       "· คิดใน BOQ หมวดงานภายนอก")
        cpt.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["carport"] = cpt
        rff.addRow("โรงจอดรถ", cpt)
        cps = QComboBox()
        for k_, th_ in CP_.SIDES.items():
            cps.addItem(th_, k_)
        cps.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["carport_side"] = cps
        rff.addRow("ตำแหน่งโรงจอดรถ", cps)
        # ระยะห่างบ้าน–โรงจอดรถ (owner, 8 Dec «ระยะห่างประมาณ 4-5 เมตร»)
        cpg = _spin(CP_.GAP_RANGE[0], CP_.GAP_RANGE[1], CP_.GAP, 0.25, 2, " ม.")
        cpg.setToolTip("ระยะจากผนังบ้านถึงขอบพื้นโรงจอดรถ (ค่าเริ่มต้น 4.50 ม.) — ไม่น้อยกว่าพ้นชายคาบ้าน")
        cpg.editingFinished.connect(self._save_settings)
        self.fields["carport_gap"] = cpg
        rff.addRow("ระยะห่างโรงจอดรถจากบ้าน", cpg)
        # โดมคลุมสนามกีฬา (owner 28 Dec): its own window
        dmb = QPushButton("🏟 โดมคลุมสนามกีฬา…")
        dmb.setToolTip("โครงถักโค้งบนเสาเหล็ก H คลุมสนามฟุตซอล ฟุตบอล บาสเกตบอล วอลเลย์บอล แบดมินตัน หรือลาน"
                       "อเนกประสงค์ ขนาดตามกติกา — คำนวณ แป โครงถัก เสา แผ่นฐาน ฐานราก ค้ำยัน · BOQ แยกอาคาร")
        dmb.clicked.connect(lambda: _safe(self, lambda: DomeDialog(self).exec()))
        rff.addRow("โดมคลุมสนาม", dmb)
        bxb = QPushButton("🥊 ค่ายมวย (3 ขนาด)…")
        bxb.setToolTip("ค่ายมวยขนาดเล็ก กลาง ใหญ่ — โครงข้อแข็งเหล็กหรือโครงถักโค้ง พร้อมเวที กระสอบทราย ห้องน้ำ")
        bxb.clicked.connect(lambda: _safe(self, lambda: BoxingDialog(self).exec()))
        rff.addRow("ค่ายมวย", bxb)
        # ระบบพื้น (owner, 1 Dec): cast in place or precast planks — the wet rooms always cast in place
        sls = QComboBox()
        for k_, th_ in B.SLAB_SYSTEMS.items():
            sls.addItem(th_, k_)
        sls.setToolTip("พื้นสำเร็จรูป: แผ่นวางบนคาน + คอนกรีตทับหน้า (topping) 5 ซม. ตะแกรง RB6@0.20 บนลูกปูนหนุน "
                       "เหล็กหนวดกุ้ง DB12@0.20 ยาว 1.50 ม. เสียบในคาน · ห้องน้ำ/ห้องอาบน้ำหล่อในที่เสมอ · "
                       "ผนังชั้นนั้นหักความสูงตามความหนาพื้น (BOQ) · กำหนดรายห้องได้ด้วย")
        sls.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["slab_system"] = sls
        rff.addRow("ระบบพื้น", sls)
        # เหล็กคอม้า (owner's list): the standard's cranked slab bars, or separate top bars
        bnt = QComboBox()
        bnt.addItem("เหล็กบนแยก Ln/3 (ต่อเนื่อง) · Ln/4 (ริมนอก)", "0")
        bnt.addItem("เหล็กคอม้า: เหล็กล่างสลับเส้นงอขึ้นที่ Ln/5", "1")
        bnt.setToolTip("คอม้า: เหล็กล่างทุกเส้นเว้นเส้น งอขึ้น 45° ที่ Ln/5 จากหน้าคาน แล้ววิ่งเป็นเหล็กบนเหนือคาน "
                       "(ต่อเนื่องเข้าพื้นข้างเคียง Ln/3 · ริมนอกงอลงในคาน) — เหล็กบนแยกเหลือครึ่งเดียว · "
                       "3 มิติ BOQ รายการตัดเหล็ก และแบบขยายพื้น ใช้รูปเดียวกัน")
        bnt.currentIndexChanged.connect(lambda _i: self._save_settings())
        self.combos["slab_bentup"] = bnt
        rff.addRow("การเสริมเหล็กพื้น", bnt)
        num("fence_h", "ความสูงรั้ว", 1.0, 3.0, 0.1)
        num("gate_w", "ประตูรั้วกว้าง", 2.0, 8.0, 0.1)
        sf = sf_backup
        labels = [lab for lab, _f, _p in B.steel_presets()]
        self.steel = {}
        for key, th in (("ridge", "อกไก่"), ("hip", "ตะเฆ่สัน"),
                        ("rafter", "จันทัน"), ("purlin", "แป"), ("post", "ดั้ง"),
                        ("wallplate", "อะเส"), ("tiebeam", "ขื่อ / คานรับดั้ง"),
                        ("strut", "ตุ๊กตา / ค้ำยัน")):
            c = QComboBox()
            c.addItems(labels)
            for i, (lab, fam, prm) in enumerate(B.steel_presets()):
                from core import wanic_profiles as P
                c.setItemData(i, f"{lab} — {P.weight_per_m(fam, prm):.2f} กก./ม.",
                              Qt.ToolTipRole)
            c.currentIndexChanged.connect(lambda _i: self._save_settings())
            self.steel[key] = c
            if key in B.DOUBLE_KINDS:
                # วางเดี่ยว / วางคู่: one C, or two back to back (a box)
                roww = QWidget()
                rl = QHBoxLayout(roww)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.addWidget(c, 1)
                dbl = QCheckBox("วางคู่")
                dbl.setToolTip(f"{th}: ติ๊ก = เหล็กตัวซี 2 ตัวประกบหลังชนกัน (วางคู่) · "
                               "ไม่ติ๊ก = ตัวเดียว (วางเดี่ยว) — น้ำหนักใน BOQ คิดตามจริง")
                dbl.toggled.connect(lambda _v: self._save_settings())
                self.checks[f"dbl_{key}"] = dbl
                rl.addWidget(dbl)
                rff.addRow(th, roww)
                if key == "hip":
                    dv = QCheckBox("วางคู่")
                    dv.setToolTip("ตะเฆ่ราง: ติ๊ก = เหล็กตัวซี 2 ตัวประกบหลังชนกัน (วางคู่)")
                    dv.toggled.connect(lambda _v: self._save_settings())
                    self.checks["dbl_valley"] = dv
                    rff.addRow("ตะเฆ่ราง (ขนาดเดียวกับตะเฆ่สัน)", dv)
            else:
                rff.addRow(th, c)
        self.skin = QCheckBox("สร้างแผ่นหลังคา (คิดพื้นที่มุงหลังคา)")
        self.skin.toggled.connect(lambda _v: self._save_settings())
        rff.addRow(self.skin)
        self.tile = QComboBox()
        for code, spec in CAT.ROOF_TILES.items():
            per = CAT.tiles_per_m2(spec)
            extra = "" if spec["unit"] == "ตร.ม." else f" (~{per:.1f} แผ่น/ตร.ม.)"
            self.tile.addItem(f"{code} {spec['name']}{extra}", code)
        self.tile.currentIndexChanged.connect(lambda _i: self._tile_changed())
        rff.addRow("วัสดุมุง", self.tile)
        self.tile_note = QLabel("")
        self.tile_note.setWordWrap(True)
        self.tile_note.setStyleSheet("color:#1F4E79; font-size:11px")
        rff.addRow(self.tile_note)
        self.tile_color = QComboBox()
        for name, rgb in CAT.TILE_COLORS.items():
            self.tile_color.addItem(name, name)
            if rgb:
                from PySide6.QtGui import QPixmap
                pm = QPixmap(14, 14)
                pm.fill(QColor.fromRgbF(*rgb))
                from PySide6.QtGui import QIcon
                self.tile_color.setItemIcon(self.tile_color.count() - 1,
                                            QIcon(pm))
        self.tile_color.currentIndexChanged.connect(
            lambda _i: self._save_settings())
        rff.addRow("สีกระเบื้อง", self.tile_color)
        self.tiles_3d = QCheckBox("แสดงลอนกระเบื้องเป็นแผ่น ๆ ในโมเดล 3D")
        self.tiles_3d.toggled.connect(lambda _v: self._save_settings())
        rff.addRow(self.tiles_3d)
        self.caps = QCheckBox("ครอบสัน ครอบตะเข้สัน ครอบข้าง")
        self.caps.toggled.connect(lambda _v: self._save_settings())
        rff.addRow(self.caps)
        self.fascia = QCheckBox("สร้างเชิงชาย (และปั้นลมหน้าจั่ว)")
        self.fascia.toggled.connect(lambda _v: self._save_settings())
        rff.addRow(self.fascia)
        sf_keep = sf
        sf = rff
        num("tiles_m2", "จำนวนแผ่น/ตร.ม. ตามคู่มือผู้ผลิต (เปลี่ยนตามวัสดุมุง)",
            0.0, 40.0, 0.1, 1, "")
        num("fascia_h", "เชิงชาย หน้ากว้าง", 0.10, 0.40, 0.025)
        num("fascia_t", "เชิงชาย หนา", 0.01, 0.06, 0.005)
        num("hip_cap_out", "ครอบตะเข้สันยื่นพ้นชายคา", 0.0, 0.30, 0.01)
        sf = sf_keep
        lay.addWidget(rf)
        note = QLabel("ขนาดชิ้นส่วนและเหล็กเสริมเป็นค่าเริ่มต้น — วิศวกรผู้ออกแบบต้องกำหนด"
                      "ตามแบบจริง (โปรแกรมไม่ได้ออกแบบ/ตรวจกำลังโครงสร้าง) · "
                      "หลังคาตามรูปผังซ้อนกันตรงรางน้ำ · ชั้นที่ไม่มีห้องจะถูกข้าม")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(mid);")
        lay.addWidget(note)
        sig = QLabel(label_html("WANIC ออกแบบอาคาร"))
        sig.setWordWrap(True)
        lay.addWidget(sig)

        self._preset_changed()
        self._tool_changed()
        self.refresh()
        QTimer.singleShot(0, self.canvas.fit)

    # ---- document data -------------------------------------------------------
        # owner 2 Jan «ให้เพิ่มปุ่มการทำงานทุกปุ่ม รัน 1 2 3 ทุกงาน ว่าเริ่มงานจากจุดไหน»: every button numbered
        from core import wanic_steps as _ST
        self.steps_missing = _ST.apply(self, "building")
    def data(self) -> dict:
        d = self.app.document_data(None) or B.default_data()
        d.setdefault("floors", [B.new_floor()])
        if not d["floors"]:
            d["floors"] = [B.new_floor()]
        d["settings"] = B.stored_settings(d)
        return d

    def _selection_box(self):
        """(lo, hi) in the building's own coordinates (ground floor ±0.00) of what is selected in
        the 3-D model — groups, faces or edges — or None."""
        sc = getattr(self.app, "scene", None)
        sel = list(getattr(sc, "selection", None) or [])
        if not sel:
            return None
        from core.outliner import world_bounds
        los, his = [], []
        for ent in sel:
            # the formwork and the bars are views, not parts to build from
            if ((getattr(ent, "ext", None) or {}).get(B.EXT_KEY) or {}).get("part") in ("formwork", "rebar"):
                continue
            bb = None
            if hasattr(ent, "mesh") and hasattr(ent, "name"):
                try:
                    bb = world_bounds(sc.groups, ent)
                except Exception:                    # noqa: BLE001 - a loose entity
                    bb = None
            if bb is None:
                vs = []
                for attr in ("vertices", "verts"):
                    vs += list(getattr(ent, attr, None) or [])
                for attr in ("v0", "v1"):
                    if getattr(ent, attr, None) is not None:
                        vs.append(getattr(ent, attr))
                ps = [getattr(v, "position", v) for v in vs]
                ps = [p for p in ps if hasattr(p, "x")]
                if ps:
                    bb = ((min(p.x() for p in ps), min(p.y() for p in ps), min(p.z() for p in ps)),
                          (max(p.x() for p in ps), max(p.y() for p in ps), max(p.z() for p in ps)))
            if bb:
                los.append(bb[0])
                his.append(bb[1])
        if not los:
            return None
        lift = B.floor_lift(B.settings_of(self.data()))
        lo = (min(p[0] for p in los), min(p[1] for p in los), min(p[2] for p in los) - lift)
        hi = (max(p[0] for p in his), max(p[1] for p in his), max(p[2] for p in his) - lift)
        return lo, hi

    def extra_from_box(self, kind, lo, hi) -> dict:
        """The added piece read off a box drawn in the 3-D model (owner, 1 Dec: «อิงจากการสร้างใน
        โมเดล เช่น ผนังคอนกรีต กว้าง .10 ยาว 2.5 สูง 3»): its size and place exactly as modelled."""
        dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        along_x = dx >= dy
        if kind == "wall":
            t = min(dx, dy)
            pts = [[lo[0], cy], [hi[0], cy]] if along_x else [[cx, lo[1]], [cx, hi[1]]]
            return {"pts": pts, "z": lo[2], "h": dz, "t": round(t, 3), "added": True, "from_model": True}
        if kind == "beam":
            pts = [[lo[0], cy, hi[2]], [hi[0], cy, hi[2]]] if along_x else [[cx, lo[1], hi[2]], [cx, hi[1], hi[2]]]
            return {"pts": pts, "mark": "B1", "b": round(min(dx, dy), 3), "h": round(dz, 3), "added": True,
                    "from_model": True}
        if kind == "column":
            return {"x": cx, "y": cy, "z0": lo[2], "z1": hi[2], "mark": "C1", "b": round(dx, 3), "h": round(dy, 3),
                    "added": True, "from_model": True}
        if kind == "footing":
            return {"x": cx, "y": cy, "w": round(dx, 3), "l": round(dy, 3), "t": round(dz, 3),
                    "depth": round(max(-lo[2] - B.floor_lift(B.settings_of(self.data())), dz), 3),
                    "bars": "DB12@0.15", "added": True, "from_model": True}
        slope = 100.0 * dz / max(dx if along_x else dy, 0.1)
        return {"x0": lo[0], "y0": lo[1], "x1": hi[0], "y1": hi[1], "z": lo[2], "fall": "x-" if along_x else "y-",
                "slope": round(max(slope, 3.0), 1), "sp": 1.0, "added": True, "from_model": True}

    def add_extra(self, kind):
        """One added piece into ``data["free"]``: read off what is selected in the 3-D model when
        something is (its size and place as drawn), else a dialog (the floor, the points, the size)."""
        import os
        box = self._selection_box()
        if box is not None:
            el = self.extra_from_box(kind, *box)
            key = {"wall": "walls", "beam": "beams", "column": "columns", "roof": "roofs", "footing": "footings"}[kind]
            d = self.data()
            fr = dict(d.get("free") or {})
            fr[key] = list(fr.get(key) or []) + [el]
            d["free"] = fr
            self._write(d)
            lo, hi = box
            self.status.setText(f"สร้างเพิ่มเติมจากชิ้นที่เลือกในโมเดล: {kind} ขนาด {hi[0] - lo[0]:.2f}×{hi[1] - lo[1]:.2f}×"
                                f"{hi[2] - lo[2]:.2f} ม. — กด «สร้าง/อัปเดตโมเดล» แล้วคำนวณใหม่ทุกรายการ")
            return el
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QComboBox
        d = self.data()
        st = B.settings_of(d)
        H = float(st["floor_h"])
        dlg = QDialog(self)
        dlg.setWindowTitle({"wall": "เพิ่มผนัง", "beam": "เพิ่มคาน", "column": "เพิ่มเสา", "roof": "เพิ่มหลังคา",
                            "footing": "เพิ่มฐานราก"}[kind] + " (สร้างเพิ่มเติม)")
        f = QFormLayout(dlg)

        def spin(v, lo=-200.0, hi=200.0, step=0.05):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(2)
            sp.setSingleStep(step)
            sp.setValue(v)
            sp.setSuffix(" ม.")
            return sp
        fl = QComboBox()
        for k in range(len(d.get("floors") or [])):
            fl.addItem(f"ชั้น {k + 1}", k)
        fl.setCurrentIndex(min(self.floor, fl.count() - 1))
        f.addRow("ชั้น", fl)
        w = {}
        if kind in ("wall", "beam", "roof"):
            for key, lab, v in (("x0", "X เริ่ม", 0.0), ("y0", "Y เริ่ม", 0.0), ("x1", "X สิ้นสุด", 3.0), ("y1", "Y สิ้นสุด", 0.0 if kind != "roof" else 3.0)):
                w[key] = spin(v)
                f.addRow(lab, w[key])
        else:
            w["x"], w["y"] = spin(0.0), spin(0.0)
            f.addRow("X", w["x"])
            f.addRow("Y", w["y"])
        if kind == "wall":
            w["h"], w["t"] = spin(H - 0.4, 0.3, 10), spin(0.10, 0.05, 0.4, 0.01)
            f.addRow("สูง", w["h"])
            f.addRow("หนา", w["t"])
        elif kind == "beam":
            w["z"] = spin(H, -3, 60)
            f.addRow("ระดับหลังคาน (จากพื้นชั้นที่เลือก)", w["z"])
        elif kind == "column":
            w["h"] = spin(H, 0.3, 20)
            f.addRow("สูง", w["h"])
        elif kind == "roof":
            w["z"] = spin(H - 0.4, -3, 60)
            f.addRow("ระดับขอบล่าง (จากพื้นชั้นที่เลือก)", w["z"])
            fall = QComboBox()
            for k_, t_ in (("y-", "ลาดลงด้าน Y น้อย"), ("y+", "ลาดลงด้าน Y มาก"), ("x-", "ลาดลงด้าน X น้อย"), ("x+", "ลาดลงด้าน X มาก")):
                fall.addItem(t_, k_)
            f.addRow("ทิศลาด", fall)
            w["slope"] = QDoubleSpinBox()
            w["slope"].setRange(3, 60)
            w["slope"].setValue(10)
            w["slope"].setSuffix(" %")
            f.addRow("ความลาด", w["slope"])
        elif kind == "footing":
            w["w"], w["l"], w["t"], w["depth"] = spin(1.0, 0.4, 6), spin(1.0, 0.4, 6), spin(0.30, 0.15, 1.5, 0.05), spin(1.5, 0.3, 5)
            for key, lab in (("w", "กว้าง"), ("l", "ยาว"), ("t", "หนา"), ("depth", "ลึกจากดิน")):
                f.addRow(lab, w[key])
            w["load"] = QDoubleSpinBox()
            w["load"].setRange(0, 200000)
            w["load"].setValue(3000)
            w["load"].setSuffix(" กก.")
            f.addRow("น้ำหนักที่ลงฐาน", w["load"])
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if os.environ.get("WANIC_OFFLINE") or dlg.exec() != QDialog.Accepted:
            return None
        k = fl.currentData()
        z0 = k * H
        v = {key: sp.value() for key, sp in w.items()}
        fr = dict(d.get("free") or {})
        if kind == "wall":
            el = {"pts": [[v["x0"], v["y0"]], [v["x1"], v["y1"]]], "z": z0, "h": v["h"], "t": v["t"], "added": True}
            key = "walls"
        elif kind == "beam":
            el = {"pts": [[v["x0"], v["y0"], z0 + v["z"]], [v["x1"], v["y1"], z0 + v["z"]]], "mark": "B1", "added": True}
            key = "beams"
        elif kind == "column":
            el = {"x": v["x"], "y": v["y"], "z0": z0, "z1": z0 + v["h"], "mark": "C1", "added": True}
            key = "columns"
        elif kind == "roof":
            el = {"x0": v["x0"], "y0": v["y0"], "x1": v["x1"], "y1": v["y1"], "z": z0 + v["z"],
                  "fall": fall.currentData(), "slope": v["slope"], "sp": 1.0, "added": True}
            key = "roofs"
        else:
            el = {"x": v["x"], "y": v["y"], "w": v["w"], "l": v["l"], "t": v["t"], "depth": v["depth"],
                  "load": v["load"], "bars": "DB12@0.15", "added": True}
            key = "footings"
        fr[key] = list(fr.get(key) or []) + [el]
        d["free"] = fr
        self._write(d)
        self.status.setText(f"สร้างเพิ่มเติมแล้ว: {dlg.windowTitle()} — กด «สร้าง/อัปเดตโมเดล» แล้วคำนวณใหม่ทุกรายการ")
        return el

    def load_house_set(self, code):
        """Put one of the ready-made minimal houses (wanic_minimal.SETS) on the plan: its rooms, doors and
        windows replace the ground floor; the roof becomes มินิมอล ชุดที่ 4 with the facade kit."""
        from core import wanic_minimal as MN
        if code not in MN.SETS:
            return None
        d = self.data()
        if any(f.get("rooms") for f in d.get("floors") or []) and not os.environ.get("WANIC_OFFLINE"):
            if QMessageBox.question(self, TITLE, f"วางชุด {code} แทนผังเดิม?") != QMessageBox.Yes:
                return None
        new = MN.set_data(code)
        d["floors"] = new["floors"]
        d["settings"] = dict(d.get("settings") or {})
        d["settings"].update(MN.set_settings(code))
        d["settings"].pop("minimal", None)
        self.floor = 0
        self._write(d)
        self.status.setText(f"วางชุดบ้าน {MN.SETS[code][0]} แล้ว — กด «สร้าง/อัปเดตโมเดล»")
        return d

    # ---- แบบบ้านตัวอย่าง (owner, 15 Dec) -------------------------------------------------------------
    def _house_public_changed(self, key):
        """1.1 / 1.2 chosen: that design is the house to build (step 2 on as for any sample); the other list and
        the sample list's choice step aside. A design whose plan is not read in yet shows its picture and link."""
        from PySide6.QtGui import QPixmap
        from core import wanic_public_plans as PP
        cb = self.hg_pub[key]
        code = cb.currentData() or ""
        if code:
            for k_, other in self.hg_pub.items():       # one list chosen at a time (1.1 / 1.2 / 1.3)
                if k_ != key:
                    other.blockSignals(True)
                    other.setCurrentIndex(0)
                    other.blockSignals(False)
        self._pub_code = code if code and PP.has_layout(code) else None
        self._house_mark_in_use()
        e = PP.entry(code) if code else None
        if not e:
            self.hg_pub_info.setVisible(False)
            self._house_preview()
            return
        lines = PP.source_lines(code)
        if e.get("detail"):
            lines.insert(1, e["detail"])
        link = (f'<a href="{e["url"]}">เปิดแบบต้นฉบับ (แบบแปลน รายการ ประมาณราคา)</a>' if e.get("url")
                else "" if code.startswith(("BIZ-", "REL-")) else "แบบต้นฉบับ: ชุดแบบที่ได้รับมา (ไม่มีลิงก์เผยแพร่)")
        if not PP.has_layout(code):
            lines.append("ผังห้องของแบบนี้ยังไม่ได้ถอดเข้าโปรแกรม (แบบต้นฉบับเป็นภาพสแกน) — ยังสร้างโมเดลไม่ได้")
        self.hg_pub_info.setText("<br>".join(lines[:1] + lines[2:]) + "<br>" + link)
        self.hg_pub_info.setVisible(True)
        if self._pub_code:
            L = PP.LAYOUTS[code]
            for cbx, v in ((self.hg_style, L.get("style")), (self.hg_roof, L.get("roof"))):
                i = cbx.findData(v)
                if v and i >= 0:
                    cbx.blockSignals(True)
                    cbx.setCurrentIndex(i)
                    cbx.blockSignals(False)
            self._house_preview()
        else:
            pm = QPixmap(PP.thumb_path(code))
            if not pm.isNull():
                self.hg_preview.setPixmap(pm.scaled(self.hg_preview.size(), Qt.KeepAspectRatio,
                                                    Qt.SmoothTransformation))
            self.hg_plan.clear()

    def _house_choice(self):
        from core import wanic_house_gallery as HG
        if getattr(self, "_pub_code", None):         # 1.1 / 1.2: a design of the DPT or an agency
            return self._pub_code, self.hg_style.currentData() or HG.DEFAULT_STYLE, self.hg_roof.currentData()
        return (self.hg_sample.currentData() or HG.DEFAULT_SAMPLE, self.hg_style.currentData() or HG.DEFAULT_STYLE,
                self.hg_roof.currentData())

    def _house_province_changed(self):
        """The line under «4. จังหวัดที่สร้าง»: what the province brings to the structure."""
        from core import wanic_house_gallery as HG
        cb = getattr(self, "hg_prov", None)
        if cb is None:
            return
        prov = cb.currentData() or ""
        self.hg_dist.blockSignals(True)
        fill_district_box(self.hg_dist, prov)
        self.hg_dist.blockSignals(False)
        self.hg_prov_info.setText(HG.province_design_text(prov))

    def _house_district_changed(self):
        """The district picked in ขั้นที่ 2: its Ss, S1 on the line below; a plan already in that province takes
        them at once (as in the BOQ window), a new house takes them when it is made."""
        from core import wanic_house_gallery as HG
        prov, dist = self.hg_prov.currentData() or "", self.hg_dist.currentData() or ""
        self.hg_prov_info.setText(HG.province_design_text(prov, dist))
        d = self.data()
        if prov and prov == (d.get("province") or "") and any(f.get("rooms") for f in d.get("floors") or []):
            if self._set_district(d, dist):
                self._hg_place = (prov, dist)
                self._write(d)

    def _set_district(self, d, dist) -> bool:
        """``d`` in the district: its own Ss, S1 instead of typed ones; "" = the province's largest."""
        lat = dict(d.get("lateral") or {})
        if dist == str(lat.get("district") or ""):
            return False
        if dist:
            lat["district"] = dist
            lat.pop("Ss", None)
            lat.pop("S1", None)
        else:
            lat.pop("district", None)
        d["lateral"] = lat
        return True

    def _sync_house_place(self, d):
        """ขั้นที่ 2 follows the job's province and district when they change elsewhere (a file opened, the BOQ
        window); a choice made here and not yet built stays."""
        from core import wanic_house_gallery as HG
        place = (d.get("province") or "", str((d.get("lateral") or {}).get("district") or ""))
        if place == self._hg_place:
            return
        self._hg_place = place
        for cb in (self.hg_prov, self.hg_dist):
            cb.blockSignals(True)
        self.hg_prov.setCurrentIndex(max(self.hg_prov.findData(place[0]), 0))
        fill_district_box(self.hg_dist, *place)
        for cb in (self.hg_prov, self.hg_dist):
            cb.blockSignals(False)
        self.hg_prov_info.setText(HG.province_design_text(*place))

    def _set_province(self, d, prov):
        """``d`` moved to ``prov``: the old province's prices kept in its book, the new one's loaded (the BOQ
        dialog fetches what is missing); the old site's own lateral values (district Ss/S1, wind group)
        dropped so the new province's apply."""
        from core import wanic_province as P
        old = d.get("province") or ""
        if not prov or prov == old:
            return
        if old and any(float(v or 0) for v in (d.get("prices") or {}).values()):
            P.save_book(old, d.get("prices") or {}, d.get("price_month", ""),
                        src=d.get("price_src"), item=d.get("price_item"))
        d["province"] = prov
        d.pop("lateral", None)
        book = P.load_book(prov)
        if book:
            d["prices"] = dict(book["prices"])
            d["price_src"] = dict(book.get("src") or {})
            d["price_item"] = dict(book.get("item") or {})
            d["price_month"] = book.get("month") or P.last_month()
        else:
            d["prices"], d["price_src"], d["price_item"] = {}, {}, {}

    def _house_extra(self) -> dict:
        """The user's own choices on top of the sample (car port, mirrored plan)."""
        car = getattr(self, "hg_car", None)
        mir = getattr(self, "hg_mirror", None)
        return {"carport": car.currentData() if car is not None else None,
                "mirror": bool(mir.isChecked()) if mir is not None else False}

    def _fill_house_samples(self, keep=None):
        """H1–H4 and the catalogue houses of the roof family chosen (and the storeys)."""
        from core import wanic_house_catalog as HC
        from core import wanic_house_gallery as HG
        cb = self.hg_sample
        n = self.hg_floors.currentData() if hasattr(self, "hg_floors") else 0
        kind = self.hg_kind.currentData() if hasattr(self, "hg_kind") else "house"
        fam = HC.family_of(None, self.hg_roof.currentData()) if kind == "house" else kind
        keep = keep or cb.currentData()
        cb.blockSignals(True)
        cb.clear()
        for k_, v_ in (HG.SAMPLES.items() if kind == "house" else ()):
            if not n or len(v_["floors"]) == n:
                cb.addItem(f"{k_} · {v_['name']}", k_)
        for c_ in HC.codes(fam, n or None):
            cb.addItem(f"{c_} · {HC.catalog()[c_]['name']}", c_)
        i = cb.findData(keep)
        cb.setCurrentIndex(i if i >= 0 else 0)
        cb.blockSignals(False)

    def _house_kind_changed(self):
        """บ้านเดี่ยว / บ้านแถว / พูลวิลล่า: the list of that kind; a row or a villa brings its own roof and style."""
        self._fill_house_samples()
        self._house_sample_changed(roof_too=True)

    def _house_mark_in_use(self):
        """Frame the box of ขั้นที่ 1 that the build will use, and say it in ขั้นที่ 3."""
        if not hasattr(self, "hg_box_a"):
            return
        pub = next((c for c in self.hg_pub.values() if c.currentData()), None)
        on = "QGroupBox{border:2px solid #2E7D4F; border-radius:4px; margin-top:8px; font-weight:bold;}" \
             "QGroupBox::title{color:#2E7D4F; subcontrol-origin:margin; left:8px;}"
        off = "QGroupBox{color:#777;}"
        self.hg_box_a.setStyleSheet(off if pub else on)
        self.hg_box_b.setStyleSheet(on if pub else off)
        if pub:
            txt = pub.currentText().strip()
            self.hg_using.setText(f"✔ จะสร้าง: <b>ข. {txt}</b>" + ("" if self._pub_code else
                                  " — ผังห้องยังไม่ได้ถอดเข้าโปรแกรม จึงสร้างไม่ได้ ให้เลือกแบบอื่น"))
        else:
            self.hg_using.setText(f"✔ จะสร้าง: <b>ก. {self.hg_sample.currentText().strip()}</b>")

    def _house_roof_changed(self):
        self._fill_house_samples()
        self._house_sample_changed(roof_too=False)

    def _house_sample_picked(self):
        """A house of «3. แบบบ้าน» picked: 1.1 / 1.2 step aside."""
        self._pub_code = None
        for c in getattr(self, "hg_pub", {}).values():
            c.blockSignals(True)
            c.setCurrentIndex(0)
            c.blockSignals(False)
        if hasattr(self, "hg_pub_info"):
            self.hg_pub_info.setVisible(False)
        self._house_sample_changed()

    def _house_sample_changed(self, roof_too=True):
        """A catalogue house brings its own style (and roof of its family)."""
        from core import wanic_house_catalog as HC
        e = HC.catalog().get(self.hg_sample.currentData() or "")
        if e:
            for cb, v in ((self.hg_style, e["style"]),) + (((self.hg_roof, e["roof"]),) if roof_too else ()):
                i = cb.findData(v)
                if i >= 0 and cb.currentIndex() != i:
                    cb.blockSignals(True)
                    cb.setCurrentIndex(i)
                    cb.blockSignals(False)
        self._house_preview()
        self._house_mark_in_use()

    def _house_style_changed(self):
        """A style brings its usual roof to the H1–H4 samples (the user can still choose another)."""
        from core import wanic_house_gallery as HG
        st = HG.STYLES.get(self.hg_style.currentData()) or HG.STYLES[HG.DEFAULT_STYLE]
        if (self.hg_sample.currentData() or HG.DEFAULT_SAMPLE) in HG.SAMPLES:
            i = self.hg_roof.findData(st["roof"])
            if i >= 0:
                self.hg_roof.blockSignals(True)
                self.hg_roof.setCurrentIndex(i)
                self.hg_roof.blockSignals(False)
                self._fill_house_samples()
        self._house_preview()

    def _house_preview(self):
        """The site plan now, the four 3-D sides when rendered (in the background, kept on disk)."""
        from PySide6.QtGui import QPixmap
        from core import wanic_house_gallery as HG
        from core import wanic_house_render as HR
        lbl = getattr(self, "hg_preview", None)
        if lbl is None:
            return
        try:
            code, style, roof = self._house_choice()
            ex = self._house_extra()
            nf = len(HG.house_data(code, style, **ex)["floors"])
            self.hg_plan.setPixmap(QPixmap.fromImage(HG.plans_image(code, style, (210 * nf, 250), **ex)))
            lbl.setPixmap(QPixmap.fromImage(HG.view_image(code, style, roof, (380, 250), **ex)))
            self._hg_views = None
            self._hg_key = self._house_key()
            self._hg_cut, self._hg_cut_k = None, None
            for b_ in getattr(self, "hg_cut_bs", []):
                b_.setChecked(False)
            for b_ in self.hg_side_b + getattr(self, "hg_cut_bs", []):
                b_.setEnabled(False)
            d = HG.house_data(code, style, roof, **ex)
            _RenderJobs.get().drop("panel|")
            job = (self._hg_key, lambda c=code, d_=d: HR.cached(c, d_, (380, 250), sides=True))
            cut = (self._hg_key + "|cut", lambda c=code, d_=d: HR.cached_sections(c, d_, CUT_SIZE))
            if lbl.isVisible() or os.environ.get("WANIC_RENDER_SYNC"):
                self._hg_pending = None
                _RenderJobs.get().ask(*job, first=True)
                _RenderJobs.get().ask(*cut)
            else:                                    # rendered when the picture is first shown
                self._hg_pending = (job, cut)
        except Exception as e:                       # noqa: BLE001 - a picture never stops the panel
            lbl.setText(f"(แสดงรูปไม่ได้: {e})")
        # owner 2 Jan: «จะสร้าง: ก. H1 …» stayed while a gallery house (a pool villa) was shown and built — the line
        # follows every preview, whatever changed the house
        self._house_mark_in_use()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is getattr(self, "hg_preview", None) and ev.type() == QEvent.MouseButtonPress and \
                getattr(self, "_hg_cut_k", None) is not None and getattr(self, "_hg_cut", None):
            _safe(self, self._house_sections_big)
            return True
        if obj is getattr(self, "hg_preview", None) and ev.type() == QEvent.Show and \
                getattr(self, "_hg_pending", None):
            (job, cut), self._hg_pending = self._hg_pending, None
            _RenderJobs.get().ask(*job, first=True)
            _RenderJobs.get().ask(*cut)
        return super().eventFilter(obj, ev)

    def _house_key(self):
        code, style, roof = self._house_choice()
        ex = self._house_extra()
        return f"panel|{code}|{style}|{roof}|{ex['carport']}|{int(ex['mirror'])}"

    def _house_rendered(self, key, res):
        if not res or not str(key).startswith(str(getattr(self, "_hg_key", None))):
            return
        try:
            if key == self._hg_key + "|cut":                 # the cut-away pictures are ready
                self._hg_cut = res
                for b_ in getattr(self, "hg_cut_bs", []):
                    b_.setEnabled(True)
                return
            if key != self._hg_key:
                return
            self._hg_views = res
            for b_ in self.hg_side_b:
                b_.setEnabled(True)
            if getattr(self, "_hg_cut_k", None) is None:     # a cut-away stays up while shown
                self._house_side(self._hg_side)
        except RuntimeError:                         # the panel is gone
            pass

    def _house_side(self, k):
        """Show side ``k`` (หน้า ขวา หลัง ซ้าย) of the house."""
        from PySide6.QtGui import QPixmap
        self._hg_side = k
        self._hg_cut_k = None
        for i, b_ in enumerate(self.hg_side_b):
            b_.setChecked(i == k)
        for b_ in getattr(self, "hg_cut_bs", []):
            b_.setChecked(False)
        if self._hg_views:
            self.hg_preview.setPixmap(QPixmap.fromImage(self._hg_views[k][1]))

    def _house_sections(self, k=0):
        """«✂ รูปตัด ก-ก / ข-ข»: the house chosen cut open in 3-D — ก-ก through a bathroom, ข-ข the other
        way (owner, 16 Dec «เพิ่มปุ่มรูปตัดอาคารให้ตัดผ่านห้องน้ำ … อย่างน้อยให้เห็น 2 รูป» · «ผมหมายถึงการสร้าง
        รูปตัดให้สวยๆ แบบนี้ครับ ไม่ใช่รูปตัดใน pdf»), rendered in the background with the four sides."""
        from PySide6.QtGui import QPixmap
        if not self._hg_cut:
            from core import wanic_house_gallery as HG
            from core import wanic_house_render as HR
            code, style, roof = self._house_choice()
            self._hg_cut = HR.cached_sections(code, HG.house_data(code, style, roof, **self._house_extra()),
                                              CUT_SIZE)
        if not self._hg_cut or k >= len(self._hg_cut):
            self.hg_preview.setText("(ยังไม่มีรูปตัดของแบบนี้)")
            return None
        self._hg_cut_k = k
        for b_ in self.hg_side_b:
            b_.setChecked(False)
        for i, b_ in enumerate(self.hg_cut_bs):
            b_.setEnabled(True)
            b_.setChecked(i == k)
        img = self._hg_cut[k][1]
        sz = self.hg_preview.size()
        self.hg_preview.setPixmap(QPixmap.fromImage(img).scaled(max(sz.width(), 380), max(sz.height(), 250),
                                                                 Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return img

    def _house_sections_big(self):
        """Both cut-away pictures of the panel at a readable size, side by side."""
        from PySide6.QtGui import QPixmap
        dlg = QDialog(self)
        dlg.setWindowTitle(" · ".join(t for t, _i in self._hg_cut))
        lay_ = QVBoxLayout(dlg)
        row = QHBoxLayout()
        for _t, img in self._hg_cut:
            lb = QLabel()
            lb.setPixmap(QPixmap.fromImage(img.scaledToWidth(720, Qt.SmoothTransformation)))
            row.addWidget(lb)
        lay_.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("ปิด")
        bb.rejected.connect(dlg.reject)
        lay_.addWidget(bb)
        if not os.environ.get("WANIC_OFFLINE"):
            dlg.exec()
        return dlg

    def house_sheet(self, show=True):
        """The sheet of the house chosen (4 sides, the plan, the boxes) — shown with «บันทึกรูป…»."""
        from PySide6.QtGui import QPixmap
        from core import wanic_house_gallery as HG
        from core import wanic_house_render as HR
        code, style, roof = self._house_choice()
        ex = self._house_extra()
        d = HG.house_data(code, style, roof, **ex)
        # its own sharp pictures (owner, 16 Dec «รูปภาพหลายภาพยังมั่ว ๆ ให้ภาพชัด ๆ»): the panel's small ones blown
        # up were blurred — the sides rendered for the sheet (kept on disk) and the plan at twice the size
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            views_ = HR.cached(code, d, HR.SHEET_VIEW, sides=True)
            nf = len(d["floors"])
            img = HR.sheet(code, d, views_, HG.plans_image(code, style, (840, 1480 if nf > 1 else 1040), **ex))
        finally:
            QGuiApplication.restoreOverrideCursor()
        if not show:
            return img
        dlg = QDialog(self)
        dlg.setWindowTitle(f"แผ่นแบบ {code}")
        lay_ = QVBoxLayout(dlg)
        lb = QLabel()
        lb.setPixmap(QPixmap.fromImage(img.scaledToWidth(1300, Qt.SmoothTransformation)))
        lay_.addWidget(lb)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Save).setText("บันทึกรูป…")
        bb.button(QDialogButtonBox.Close).setText("ปิด")

        def save():
            from PySide6.QtWidgets import QFileDialog
            fn, _f = QFileDialog.getSaveFileName(dlg, "บันทึกแผ่นแบบ", f"{code}.png", "PNG (*.png)")
            if fn:
                img.save(fn)
        bb.accepted.connect(save)
        bb.rejected.connect(dlg.reject)
        lay_.addWidget(bb)
        dlg.exec()
        return img

    def pick_house(self):
        code, style, roof = self._house_choice()
        dlg = HousePicker(self, style, roof, code)
        if dlg.exec() and dlg.code:
            self.choose_house(dlg.code)

    def choose_house(self, code):
        """Put ``code`` on the panel: its roof (family), its storeys, its style."""
        from core import wanic_house_catalog as HC
        e = HC.catalog().get(code)
        self._pub_code = None                              # a house picked here: 1.1 / 1.2 step aside
        for c in getattr(self, "hg_pub", {}).values():
            c.blockSignals(True)
            c.setCurrentIndex(0)
            c.blockSignals(False)
        if e:
            for cb, v in ((self.hg_roof, e["roof"]), (self.hg_style, e["style"]), (self.hg_kind, HC.kind_of(code))):
                i = cb.findData(v)
                if i >= 0:
                    cb.blockSignals(True)
                    cb.setCurrentIndex(i)
                    cb.blockSignals(False)
            j = self.hg_floors.findData(0)
            self.hg_floors.blockSignals(True)
            self.hg_floors.setCurrentIndex(j)
            self.hg_floors.blockSignals(False)
        self._fill_house_samples(keep=code)
        self._house_preview()

    def build_sample_house(self, code=None, style=None, roof=None, build=True):
        """«สร้างบ้านทันที»: the sample in the style under the roof replaces the plan — rooms, doors,
        windows, the stair of a 2-storey house — every room furnished (bathrooms, kitchen, bedrooms …),
        then the structure is designed to pass and the 3-D model built."""
        from core import wanic_house_gallery as HG
        c0, s0, r0 = self._house_choice()
        code, style, roof = code or c0, style or s0, roof or r0
        d = self.data()
        cbp = getattr(self, "hg_prov", None)
        prov = (cbp.currentData() if cbp is not None else "") or d.get("province") or ""
        if not prov and not os.environ.get("WANIC_OFFLINE"):
            QMessageBox.information(self, TITLE, "เลือก «ขั้นที่ 2 จังหวัดที่สร้าง» ก่อน — แรงลมและแผ่นดินไหวของจังหวัด"
                                                 "ใช้ออกแบบโครงสร้างให้ปลอดภัย")
            return None
        if any(f.get("rooms") for f in d.get("floors") or []) and not os.environ.get("WANIC_OFFLINE"):
            if QMessageBox.question(self, TITLE, f"สร้างบ้านแบบ {code} แทนผังเดิม?") != QMessageBox.Yes:
                return None
        self._set_province(d, prov)
        if getattr(self, "hg_dist", None) is not None and prov == (self.hg_prov.currentData() or ""):
            self._set_district(d, self.hg_dist.currentData() or "")
        new = HG.house_data(code, style, roof, **self._house_extra())
        for k_ in ("floors", "settings", "title"):
            d[k_] = new[k_]
        if new.get("budget"):                        # บ้านผู้ประสบภัย: its budget and lean BOQ (owner 25 Dec)
            d["budget"] = new["budget"]
            d["boq_options"] = dict(d.get("boq_options") or {}, **(new.get("boq_options") or {}))
        else:
            d.pop("budget", None)
        # what belonged to the old plan's geometry goes; prices, province and the title block stay
        for k_ in ("library", "auto_designed", "combined_footings", "calc_stamp", "calc_at", "free",
                   "extra_items", "copies", "gable"):
            d.pop(k_, None)                          # the new house is designed afresh on «สร้าง»
        self.floor = 0
        self._write(d)
        n_fx = 0
        for k_ in range(len(d["floors"])):           # sanitary ware, kitchen, beds … room by room
            self.floor = k_
            try:
                self.fill_standard_sets()
            except Exception:                        # noqa: BLE001 - an empty room never stops the house
                pass
            n_fx += len((self.data()["floors"][k_]).get("fixtures") or [])
        self.floor = 0
        self._write(self.data())
        sm = HG.sample_of(code)
        self.status.setText(f"สร้างบ้าน {code} · {sm['name']} · {HG.STYLES[style]['name']} · "
                            f"{HG.ROOFS.get(roof, roof)} — ห้อง ประตู หน้าต่าง เฟอร์นิเจอร์ {n_fx} ชิ้น ครบแล้ว"
                            + (f" · จังหวัด{prov}" if prov else ""))
        if build:
            self.build(("structure", "roof"))
        return self.data()

    def _lock_set(self, on):
        """Lock / free the look of the ready-made set on the plan."""
        d = self.data()
        st = d.setdefault("settings", {})
        if not st.get("house_set") or bool(st.get("set_lock", True)) == bool(on):
            return
        st["set_lock"] = bool(on)
        self._write(d)

    def _show_set(self, st):
        """The set's name and its lock on the panel."""
        from core import wanic_minimal as MN
        lk, nm = getattr(self, "set_lock", None), getattr(self, "set_name", None)
        if lk is None or nm is None:
            return
        code = str((st or {}).get("house_set") or "")
        on = code in MN.SETS
        lk.blockSignals(True)
        lk.setEnabled(on)
        lk.setChecked(on and st.get("set_lock") is not False)
        lk.blockSignals(False)
        if on:
            nm.setText(f"ชุด {code} — {MN.KITS[code]['name']}"
                       + ("" if st.get("set_lock") is not False else " (ปลดล็อกแล้ว)"))
        else:
            nm.setText("ยังไม่ได้วางชุด")

    def _write(self, d):
        self._loading = True
        try:
            self.app.set_document_data(d)
        finally:
            self._loading = False
        self.refresh()

    def rooms(self, floor=None):
        if floor is None:
            floor = self.floor
            if self._preview is not None:
                return self._preview
        floors = self.data()["floors"]
        if floor < 0 or floor >= len(floors):
            return []
        return floors[floor].get("rooms") or []

    def preview_rooms(self, rooms):
        self._preview = rooms
        self.canvas.update()

    def set_rooms(self, rooms):
        self._preview = None
        d = self.data()
        f = d["floors"][self.floor]
        B.drop_left_behind(f, rooms)
        f["rooms"] = rooms
        self._write(d)

    def _next_id(self, d):
        ids = [int(str(r.get("id", "r0"))[1:] or 0)
               for f in d["floors"] for r in f.get("rooms") or []
               if str(r.get("id", "")).startswith("r")
               and str(r.get("id", ""))[1:].isdigit()]
        return f"r{max(ids, default=0) + 1}"

    # ---- rooms ------------------------------------------------------------------
    def _preset_changed(self, *_):
        size = self.size_box.currentData()
        if size:
            self.room_w.setValue(size[0])
            self.room_d.setValue(size[1])

    def _swap_size(self):
        w, d = self.room_w.value(), self.room_d.value()
        self.room_w.setValue(d)
        self.room_d.setValue(w)

    def set_tool(self, key):
        self.tool_box.setCurrentIndex(max(self.tool_box.findData(key), 0))

    def show_footings(self) -> bool:
        return self.foot_chk.isChecked()

    def undo(self):
        h = self.app.viewport.history
        if getattr(h, "can_undo", lambda: True)():
            h.undo()
        self.app.viewport.update()
        self.refresh()

    def redo(self):
        h = self.app.viewport.history
        if getattr(h, "can_redo", lambda: True)():
            h.redo()
        self.app.viewport.update()
        self.refresh()

    def place_room(self, x, y):
        d = self.data()
        rooms = d["floors"][self.floor]["rooms"]
        w, dd = self.room_w.value(), self.room_d.value()
        rm = {"id": self._next_id(d), "name": self.room_name.currentText()
              .strip() or "ห้อง", "x": x - w / 2, "y": y - dd / 2, "w": w, "d": dd}
        rm = B.snap_room(rm, rooms, d["settings"]["grid"])
        rooms.append(rm)
        if getattr(self, "auto_ops", None) is not None and self.auto_ops.isChecked():
            from core import wanic_house_gallery as HG
            try:
                HG.auto_openings(d, self.floor)
            except Exception:                            # noqa: BLE001 - the room stands without them
                pass
        self._write(d)
        # the room's own set with it (owner, 7 Dec «ให้มีอุปกรณ์ในห้องที่คลิกวาง»)
        if getattr(self, "auto_furnish", None) is None or self.auto_furnish.isChecked():
            try:
                self.fill_standard_sets(only=rm["id"])
            except Exception:                            # noqa: BLE001 - the room stands without its set
                pass
        return rm["id"]

    def pick_room_type(self, name, size=None):
        """The palette (owner, 7 Dec «จากเดิมที่พิมพ์ใส่ เป็นให้มีเมนูให้เลือก และกดคลิกวางได้»): the type and its
        usual size set, the tool on «วางห้อง» — the next click on the plan places it, furnished."""
        self.room_name.setCurrentText(name)
        if size:
            i = self.size_box.findData(tuple(size))
            if i >= 0:
                self.size_box.setCurrentIndex(i)
            else:
                self.size_box.setCurrentIndex(self.size_box.count() - 1)
            self.room_w.setValue(size[0])
            self.room_d.setValue(size[1])
        i = self.tool_box.findData("room")
        if i >= 0:
            self.tool_box.setCurrentIndex(i)
        self.status.setText(f"คลิกบนผังเพื่อวาง «{name}» {self.room_w.value():g}×{self.room_d.value():g} ม. "
                            "พร้อมเครื่องเรือน/สุขภัณฑ์ของห้อง (ลากย้าย · R หมุน · ดับเบิลคลิกแก้ขนาด)")

    def _edit(self, rid, fn):
        d = self.data()
        rooms = d["floors"][self.floor]["rooms"]
        for i, rm in enumerate(rooms):
            if rm["id"] == rid:
                res = fn(rooms, i, rm)
                if res is not False:
                    self._write(d)
                return

    def edit_room(self, rid):
        lib = B.library_of(self.data())

        def fn(rooms, i, rm):
            dlg = RoomDialog(rm, self, B.marks_of(lib, "slab"))
            if dlg.exec() != QDialog.Accepted:
                return False
            rm.update(name=dlg.name.currentText().strip() or rm.get("name", ""),
                      w=dlg.w.value(), d=dlg.d.value())
            if dlg.slab.currentData():
                rm["slab"] = dlg.slab.currentData()
            else:
                rm.pop("slab", None)
            fin = {}
            if dlg.floor_fin.currentData() is not None:
                fin["floor"] = dlg.floor_fin.currentData()
            if dlg.tile.currentData() is not None:
                fin["wall_tile"] = dlg.tile.currentData()
            base = CAT.finish_of(dict(rm, finish={}))
            if abs(dlg.tile_h.value() - base["tile_h"]) > 1e-6:
                fin["tile_h"] = dlg.tile_h.value()
            if dlg.ceiling.isChecked() != base["ceiling"]:
                fin["ceiling"] = dlg.ceiling.isChecked()
            for key, cb in (("floor_color", dlg.floor_color), ("wall_color", dlg.wall_color),
                            ("screed", dlg.screed)):
                if cb.currentData() is not None:
                    fin[key] = cb.currentData()
            if dlg.waterproof.isChecked() != bool(base["waterproof"]):
                fin["waterproof"] = dlg.waterproof.isChecked()
            if fin:
                rm["finish"] = fin
            else:
                rm.pop("finish", None)
        self._edit(rid, fn)
        # ชุดห้องน้ำอัตโนมัติ: a room just named ห้องน้ำ / ห้องครัว gets its standard set
        rm_ = next((r for r in self.rooms() if r["id"] == rid), None)
        if rm_ is not None and str(rm_.get("name") or "").startswith(("ห้องน้ำ", "ห้องครัว")):
            self.fill_standard_sets()

    def rotate_room(self, rid):
        def fn(rooms, i, rm):
            cx, cy = rm["x"] + rm["w"] / 2, rm["y"] + rm["d"] / 2
            rm["w"], rm["d"] = rm["d"], rm["w"]
            rm.update(B.snap_room(dict(rm, x=cx - rm["w"] / 2,
                                       y=cy - rm["d"] / 2),
                                  [o for o in rooms if o is not rm],
                                  self.data()["settings"]["grid"]))
        self._edit(rid, fn)

    def duplicate_room(self, rid):
        def fn(rooms, i, rm):
            new = dict(rm, id=self._next_id(self.data()), x=rm["x"] + rm["w"])
            rooms.append(B.snap_room(new, rooms, self.data()["settings"]["grid"]))
        self._edit(rid, fn)

    def delete_room(self, rid):
        def fn(rooms, i, rm):
            del rooms[i]
        self._edit(rid, fn)

    def delete_rooms(self, ids, items=()):
        """The rooms ``ids`` and the items ``items`` (openings, fixtures, stairs) in one step; the
        fixtures and furniture that stood inside a deleted room go with it, and so do openings
        left on no room's edge (owner, 30 Nov: «ลากคลุมและลบได้» — no orphans left behind)."""
        ids, items = set(ids), set(items)
        if not ids and not items:
            return
        d = self.data()
        f = d["floors"][self.floor]
        gone = [r for r in f["rooms"] if r["id"] in ids]
        f["rooms"] = [r for r in f["rooms"] if r["id"] not in ids]

        def inside(r, x, y):
            return r["x"] - 1e-6 <= x <= r["x"] + r["w"] + 1e-6 and r["y"] - 1e-6 <= y <= r["y"] + r["d"] + 1e-6

        def orphan(x, y):
            return any(inside(r, x, y) for r in gone) and not any(inside(r, x, y) for r in f["rooms"])
        f["fixtures"] = [fx for fx in f.get("fixtures") or []
                         if fx["id"] not in items and not orphan(float(fx["x"]), float(fx["y"]))]
        f["openings"] = [op for op in f.get("openings") or []
                         if op["id"] not in items and not orphan(float(op["x"]), float(op["y"]))]
        f["stairs"] = [st for st in f.get("stairs") or [] if st["id"] not in items]
        self._write(d)

    def copy_rooms(self, ids):
        rooms = [copy.deepcopy(r) for r in self.rooms() if r["id"] in set(ids)]
        self._clip = rooms
        if rooms:
            self.status.setText(f"คัดลอก {len(rooms)} ห้องแล้ว — Ctrl+V เพื่อวาง "
                                "(ที่ตำแหน่งเมาส์)")
        return len(rooms)

    def paste_rooms(self, at=None):
        rooms = getattr(self, "_clip", None) or []
        if not rooms:
            return []
        d = self.data()
        fp = B.footprint(rooms)
        if at == "same":                              # the same place (another floor)
            dx, dy = 0.0, 0.0
        elif at is not None:
            dx, dy = at[0] - fp[0], at[1] - fp[1]
        else:
            dx, dy = fp[2] - fp[0], 0.0
        g = float(d["settings"]["grid"]) or 0.5
        dx, dy = round(dx / g) * g, round(dy / g) * g
        target = d["floors"][self.floor]["rooms"]
        out = []
        for r in rooms:
            nid = self._next_id(d)
            new = dict(copy.deepcopy(r), id=nid, x=B._r(r["x"] + dx),
                       y=B._r(r["y"] + dy))
            target.append(new)
            out.append(nid)
        self._write(d)
        return out

    def move_axis(self, which, old, new):
        """เลื่อนแนวคาน: the grid line at ``old`` (x or y) goes to ``new`` on
        every floor — the room edges on it, the doors and windows on it, so
        the beams and columns on that line move with it."""
        d = self.data()
        k = "x" if which == "x" else "y"
        size = "w" if which == "x" else "d"
        bad = []
        for f in d["floors"]:
            for rm in f.get("rooms") or []:
                a, b = float(rm[k]), float(rm[k]) + float(rm[size])
                if abs(a - old) < 1e-6 and b - new < 0.5:
                    bad.append(rm.get("name") or rm["id"])
                if abs(b - old) < 1e-6 and new - a < 0.5:
                    bad.append(rm.get("name") or rm["id"])
        if bad:
            self.status.setText(f"เลื่อนแนวไม่ได้ — ห้องจะแคบกว่า 0.50 ม.: {', '.join(bad[:4])}")
            return False
        for f in d["floors"]:
            for rm in f.get("rooms") or []:
                a, b = float(rm[k]), float(rm[k]) + float(rm[size])
                if abs(a - old) < 1e-6:
                    rm[k] = B._r(new)
                    rm[size] = B._r(b - new)
                elif abs(b - old) < 1e-6:
                    rm[size] = B._r(new - a)
            for op in f.get("openings") or []:
                if abs(float(op.get(k, 1e9)) - old) < 1e-6:
                    op[k] = B._r(new)
        self._write(d)
        self.status.setText(f"เลื่อนแนว{'ตั้ง' if which == 'x' else 'นอน'} {old:.2f} → {new:.2f} ม. ทุกชั้น "
                            "(ห้อง ผนัง ประตู-หน้าต่าง เสา และคานในแนวนี้ตามไปด้วย) — Ctrl+Z ย้อนได้")
        return True

    def snap_to_room_edges(self, q, tol=0.125):
        """``q`` pulled onto the nearest room edge line (x or y) within ``tol``."""
        x, y = q
        bx, by = None, None
        for rm in self.rooms():
            for ex in (float(rm["x"]), float(rm["x"]) + float(rm["w"])):
                if abs(ex - x) <= tol and (bx is None or abs(ex - x) < abs(bx - x)):
                    bx = ex
            for ey in (float(rm["y"]), float(rm["y"]) + float(rm["d"])):
                if abs(ey - y) <= tol and (by is None or abs(ey - y) < abs(by - y)):
                    by = ey
        return (bx if bx is not None else x, by if by is not None else y)

    def place_free_beam(self, a, b, length=None, level=None):
        """เส้นคานอิสระ (owner, 1 Dec): inside a room the beam runs from edge to edge of the room
        (คานซอย) at this floor's slab; out of the room it is a cantilever (คานยื่น) from the room's
        edge — its length and the beam level it springs from (คานคอดิน, คานชั้น 2 … คานหลังคา) asked
        (``length``/``level`` given: no questions). No footing; in the calculation and the BOQ."""
        import os
        if math.dist(a, b) < 0.05:
            return False
        rooms = self.rooms()
        horiz = abs(b[0] - a[0]) >= abs(b[1] - a[1])
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

        def inside(p, rm, m=1e-6):
            return float(rm["x"]) - m <= p[0] <= float(rm["x"]) + float(rm["w"]) + m and \
                float(rm["y"]) - m <= p[1] <= float(rm["y"]) + float(rm["d"]) + m
        home = next((rm for rm in rooms if inside(a, rm, 0.01) and inside(b, rm, 0.01)), None) or \
            next((rm for rm in rooms if inside(mid, rm, 0.01)), None)
        d = self.data()
        s = B.settings_of(d)
        H = float(s["floor_h"])
        n = len(d.get("floors") or [])
        # owner, 2 Dec: «ลากเส้นแล้ว ให้มีความยาวเท่ากับคานปกติ … ลากอยู่ที่จุดไหนให้สร้าง ณ จุดนั้น» — a
        # line whose middle is in a room is a beam of that bay: from grid line to grid line (the column
        # lines either side of the middle, within the room), on the line where it was drawn; an end
        # drawn a little past the room's edge does not make it a cantilever
        if home is not None and inside(mid, home, 0.01):
            # supports (owner, 2 Dec «ต้องไม่ล้ำคอนกรีต … เส้นชนเส้น»): the room's edges, and every beam across
            # the drawn line inside the room — a concrete beam of this level, or a free beam drawn before
            H_ = float(B.settings_of(d)["floor_h"])
            cross = []                                    # (position along the line, half width)
            try:
                E_ = B.elements(d)
                lib_ = E_["lib"]
                for e in E_["beams"]:
                    if e["level"] != self.floor:
                        continue
                    (ax, ay), (bx, by) = e["p0"], e["p1"]
                    hw = float(lib_.get(e["mark"], {}).get("b", 0.2)) / 2
                    if horiz and abs(ax - bx) < 1e-6 and min(ay, by) - 1e-6 <= mid[1] <= max(ay, by) + 1e-6:
                        cross.append((ax, hw))
                    if not horiz and abs(ay - by) < 1e-6 and min(ax, bx) - 1e-6 <= mid[0] <= max(ax, bx) + 1e-6:
                        cross.append((ay, hw))
            except Exception:                         # noqa: BLE001 - a plan still being drawn
                pass
            for fb in self.floor_free_beams():
                if fb.get("cant") or len(fb.get("pts") or []) < 2:
                    continue
                (ax, ay), (bx, by) = fb["pts"][0][:2], fb["pts"][-1][:2]
                # its own width (the auto design may have widened it), not the mark's
                try:
                    from core import wanic_free as FR_
                    hw = float(FR_.spec_of(fb, B.library_of(d), "B1").get("b", 0.2)) / 2
                except Exception:                          # noqa: BLE001
                    hw = self._beam_half(self.floor)
                if horiz and abs(ax - bx) < 1e-6 and min(ay, by) - 1e-6 <= mid[1] <= max(ay, by) + 1e-6:
                    cross.append((ax, hw))
                if not horiz and abs(ay - by) < 1e-6 and min(ax, bx) - 1e-6 <= mid[0] <= max(ax, bx) + 1e-6:
                    cross.append((ay, hw))
            if horiz:
                lo_, hi_, c_ = float(home["x"]), float(home["x"]) + float(home["w"]), mid[0]
            else:
                lo_, hi_, c_ = float(home["y"]), float(home["y"]) + float(home["d"]), mid[1]
            hb0 = self._beam_half(self.floor)
            # the room's edges are beams too: their own half width where a beam runs on that line (an edge
            # beam of another mark — คานคอดิน, คานหลังคา — is not B1's width)
            edge_hw = {round(v, 4): w for v, w in cross}
            sup = [(lo_, edge_hw.get(round(lo_, 4), hb0)), (hi_, edge_hw.get(round(hi_, 4), hb0))] + \
                [(v, w) for v, w in cross if lo_ + 1e-6 < v < hi_ - 1e-6]
            left_ = max((q for q in sup if q[0] <= c_ + 1e-6), key=lambda q: q[0])
            right_ = min((q for q in sup if q[0] > left_[0] + 0.3), key=lambda q: q[0], default=(hi_, hb0))
            g0, g1 = left_[0], right_[0]
            if horiz:
                a2, b2 = (g0, mid[1]), (g1, mid[1])
            else:
                a2, b2 = (mid[0], g0), (mid[0], g1)
            drawn = [[a2[0], a2[1]], [b2[0], b2[1]]]      # the plan draws centre line to centre line
            if horiz:
                a2, b2 = (g0 + left_[1], mid[1]), (g1 - right_[1], mid[1])
            else:
                a2, b2 = (mid[0], g0 + left_[1]), (mid[0], g1 - right_[1])
            return self.add_free_beam(a2, b2, z=self.floor * H, drawn=drawn)
        # a cantilever: from the edge of the room it leaves, outward
        root_room = next((rm for rm in rooms if inside(a, rm, 0.01)), None)
        if root_room is None:
            self.status.setText("คานยื่นต้องเริ่มจากในห้องหรือขอบห้อง — คลิกจุดเริ่มที่ขอบห้อง")
            return False
        sgn = 1.0 if (b[0] - a[0] if horiz else b[1] - a[1]) > 0 else -1.0
        if horiz:
            ex = float(root_room["x"]) + (float(root_room["w"]) if sgn > 0 else 0.0)
            root = (ex, a[1])
            drawn = abs(b[0] - ex)
        else:
            ey = float(root_room["y"]) + (float(root_room["d"]) if sgn > 0 else 0.0)
            root = (a[0], ey)
            drawn = abs(b[1] - ey)
        levels = ["คานคอดิน (±0.00)"] + [f"คานชั้น {k + 1} (+{k * H:.2f})" for k in range(1, n)] + \
            [f"คานหลังคา (+{n * H:.2f})"]
        if length is None or level is None:
            if os.environ.get("WANIC_OFFLINE"):
                length, level = (length or max(drawn, 1.0)), (level if level is not None else self.floor)
            else:
                from PySide6.QtWidgets import QInputDialog
                lv, ok = QInputDialog.getItem(self, "คานยื่น", "ยื่นจากคาน:", levels, min(self.floor, len(levels) - 1),
                                              False)
                if not ok:
                    return False
                level = levels.index(lv)
                length, ok = QInputDialog.getDouble(self, "คานยื่น", "ความยาวคานยื่น (ม.):", round(max(drawn, 0.5), 2),
                                                    0.3, 6.0, 2)
                if not ok:
                    return False
        hb = self._beam_half(level)                          # out from the beam's outer face
        line0 = root
        root = (root[0] + sgn * hb, root[1]) if horiz else (root[0], root[1] + sgn * hb)
        tip = (root[0] + sgn * length, root[1]) if horiz else (root[0], root[1] + sgn * length)
        return self.add_free_beam(root, tip, z=int(level) * H, cant=True, drawn=[list(line0), list(tip)],
                                  name=levels[int(level)].split(" (")[0])

    def floor_free_beams(self) -> list:
        """The free beams drawn on this floor: at its own level (คานซอย, คานยื่น) or the old
        convention (the slab above)."""
        d = self.data()
        H = float(B.settings_of(d)["floor_h"])
        out = []
        for bm in ((d.get("free") or {}).get("beams") or []):
            pts = bm.get("pts") or []
            if len(pts) >= 2 and (abs(float(pts[0][2]) - self.floor * H) < 0.3
                                  or abs(float(pts[0][2]) - (self.floor + 1) * H) < 0.3
                                  and not bm.get("cant")):
                out.append(bm)
        return out

    def free_beam_at(self, x, y, tol=0.15):
        """The index (in data["free"]["beams"]) of this floor's free beam under (x, y), else None."""
        d = self.data()
        allb = (d.get("free") or {}).get("beams") or []
        mine = self.floor_free_beams()
        best, bi = tol, None
        for i, bm in enumerate(allb):
            if not any(bm == m for m in mine):
                continue
            pts = bm["pts"]
            for a, b in zip(pts, pts[1:]):
                vx, vy = b[0] - a[0], b[1] - a[1]
                L2 = vx * vx + vy * vy or 1e-12
                t = max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / L2))
                dd = math.hypot(x - (a[0] + vx * t), y - (a[1] + vy * t))
                if dd <= best:
                    best, bi = dd, i
        return bi

    def delete_free_beam(self, i) -> bool:
        d = self.data()
        free = dict(d.get("free") or {})
        beams = list(free.get("beams") or [])
        if i is None or not 0 <= i < len(beams):
            return False
        gone = beams.pop(i)
        free["beams"] = beams
        d["free"] = free
        self._write(d)
        self.status.setText(f"ลบ{'คานยื่น' if gone.get('cant') else 'คานอิสระ'} {gone.get('mark') or 'B1'} แล้ว — "
                            "กด «สร้าง/อัปเดตโมเดล»")
        return True

    def open_free_view(self):
        self.status.setText("แก้เบอร์/น้ำหนักคานอิสระ: แผง «ออกแบบโครงสร้าง คสล.» ▸ ขั้น 9 ▸ «ชิ้นส่วนเขียนอิสระ…»")

    def _beam_half(self, level) -> float:
        """Half the width of the beams at a level (คานคอดิน GB1 at ±0.00, else B1): a free beam stops at
        their faces (owner, 2 Dec «คานที่สร้าง ต้องไม่ล้ำคานอื่น»)."""
        lib = B.library_of(self.data())
        spec = lib.get("GB1" if int(level) == 0 else "B1") or lib.get("B1") or {}
        return float(spec.get("b", 0.2)) / 2

    def add_free_beam(self, a, b, z=None, cant=False, name=None, drawn=None):
        """คานอิสระ on this floor: from ``a`` to ``b`` (plan, m) at the top of
        the floor (under the slab above), mark B1 — in the model, the plans,
        the BOQ and the calculation (data["free"])."""
        if math.dist(a, b) < 0.3:
            self.status.setText("คานสั้นเกินไป (น้อยกว่า 0.30 ม.)")
            return False
        d = self.data()
        s = B.settings_of(d)
        H = float(s["floor_h"])
        if z is None:
            z = self.floor * H                       # the slab this floor stands on (คานซอย)
        free = dict(d.get("free") or {})
        beams = list(free.get("beams") or [])
        beams.append({"pts": [[a[0], a[1], z], [b[0], b[1], z]], "mark": "B1", "curved": False, "w": 0.0,
                      "cant": bool(cant), "from": name or "", "added": True,
                      **({"drawn": drawn} if drawn else {})})
        free["beams"] = beams
        d["free"] = free
        self._write(d)
        self.status.setText(f"เพิ่ม{'คานยื่น' if cant else 'คานซอย'} B1 ยาว {math.dist(a, b):.2f} ม. ระดับ {z:+.2f} "
                            "— กด «สร้าง/อัปเดตโมเดล» · แก้เบอร์/น้ำหนักได้ที่ «ชิ้นส่วนเขียนอิสระ…»")
        return True

    def clear_floor(self):
        d = self.data()
        d["floors"][self.floor] = B.new_floor()
        self._write(d)

    # ---- doors, windows, stairs -------------------------------------------------
    def tool(self):
        return self.tool_box.currentData() or "room"

    def items(self, kind, floor=None):
        floor = self.floor if floor is None else floor
        floors = self.data()["floors"]
        if floor < 0 or floor >= len(floors):
            return []
        out = list(floors[floor].get(kind) or [])
        if kind in ("stairs", "fixtures") and self._stair_preview is not None:
            sid, x, y = self._stair_preview
            out = [dict(st, x=x, y=y) if st["id"] == sid else st for st in out]
        return out

    def item_at(self, x, y):
        s = self.data()["settings"]
        best = None
        for op in self.items("openings"):
            dist = ((op["x"] - x) ** 2 + (op["y"] - y) ** 2) ** 0.5
            w = B.opening_size(op, s)[0]
            if dist <= max(0.25, w / 2) and (best is None or dist < best[0]):
                best = (dist, op)
        if best:
            return best[1]
        for fx in self.items("fixtures"):
            w, d = fixture_size(fx)
            if abs(fx["x"] - x) <= max(w / 2, 0.12) and \
                    abs(fx["y"] - y) <= max(d / 2, 0.12):
                return fx
        storeys = len(B.stacked(self.data())[0])
        for stp in self.items("stairs"):
            if not B.stair_used(stp, s, storeys, self.floor):
                continue
            xs = [q[0] for q in B.stair_rect(stp, s)]
            ys = [q[1] for q in B.stair_rect(stp, s)]
            if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys):
                return stp
        return None

    def _item_id(self, d, prefix):
        n = 0
        for f in d["floors"]:
            for k in ("openings", "stairs", "fixtures"):
                for it in f.get(k) or []:
                    sid = str(it.get("id", ""))
                    if sid[1:].isdigit():
                        n = max(n, int(sid[1:]))
        return f"{prefix}{n + 1}"

    def place_opening(self, x, y, kind):
        d = self.data()
        f = d["floors"][self.floor]
        s = B.settings_of(d)
        style = self.op_style.currentData() if self.tool() == kind else None
        if style is None or CAT.OPENING_TYPES[style]["kind"] != kind:
            style = CAT.DEFAULT_STYLE[kind]
            spec = CAT.OPENING_TYPES[style]
            w, h = spec["w"], spec["h"]
            sill = B.window_sill(s, h)
        else:
            w, h, sill = self.op_w.value(), self.op_h.value(), \
                self.op_sill.value()
        segs = B.segments(f.get("rooms") or [])
        if s.get("slot_snap", True):
            col_b = float(B.library_of(d)["C1"]["b"])
            hit = B.snap_opening(x, y, w, segs, col_b)
        else:
            hit = B.snap_to_segment(x, y, segs)
        if hit is None:
            self.status.setText("คลิกให้ใกล้แนวผนัง (ขอบห้อง) เพื่อวางประตู/หน้าต่าง")
            return None
        oid = self._item_id(d, "o")
        op = {"id": oid, "type": kind, "style": style, "x": hit[0],
              "y": hit[1], "w": w, "h": h}
        if kind == "window":
            op["sill"] = sill
        if hasattr(self, "op_swing"):
            op["swing"] = self.op_swing.currentData()      # in / out (a window: out by default)
            op["hinge"] = self.op_hinge.currentData()      # left / right
        clash = B.opening_overlaps(op, f.get("openings"), f.get("rooms"), s)
        if clash:
            ans = self.ask_overlap(op, clash)
            if ans == "cancel":
                self.status.setText("ยกเลิกการวาง — ตำแหน่งนี้ซ้อนกับประตู/หน้าต่างเดิม")
                return None
            if ans == "replace":
                ids = {o.get("id") for o in clash}
                f["openings"] = [o for o in f.get("openings") or [] if o.get("id") not in ids]
        f.setdefault("openings", []).append(op)
        self._write(d)
        self.refit_rooms_at(op["x"], op["y"])
        if clash and ans == "keep":
            self.status.setText("⚠ วางซ้อนกับ " + ", ".join(
                B.opening_name(o, s) for o in clash) + " — คลิกขวาที่ชิ้นที่ไม่ใช้เพื่อลบออก")
        return oid

    def ask_overlap(self, op, clash):
        """Warn that a door/window rides over others on the wall: «replace»
        (delete the old ones), «keep» (both) or «cancel». Without a window
        on screen (tests, scripts) the new one is kept and the status warns."""
        s = B.settings_of(self.data())
        names = "\n".join(f"• {B.opening_name(o, s)} ({o.get('id', '')})" for o in clash)
        if not self.isVisible():
            return "keep"
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("ประตู/หน้าต่างซ้อนกัน")
        box.setText(f"ตำแหน่งที่เลือกซ้อน/ขี่กับช่องเปิดเดิมบนผนังเดียวกัน:\n{names}\n\n"
                    "ต้องการลบช่องเปิดเดิมออกแล้ววางอันใหม่หรือไม่?")
        rep = box.addButton("ลบอันเดิม แล้ววางใหม่", QMessageBox.AcceptRole)
        keep = box.addButton("วางซ้อนไว้ก่อน", QMessageBox.ActionRole)
        box.addButton("ยกเลิก", QMessageBox.RejectRole)
        box.exec()
        b = box.clickedButton()
        return "replace" if b is rep else "keep" if b is keep else "cancel"

    def check_overlaps(self):
        """Scan every floor for doors/windows riding over each other; offer
        to delete the later one of each pair."""
        d = self.data()
        s = B.settings_of(d)
        pairs = []
        for k, f in enumerate(d["floors"]):
            ops = f.get("openings") or []
            for i, op in enumerate(ops):
                for o in B.opening_overlaps(op, ops[:i], f.get("rooms"), s):
                    pairs.append((k, o, op))
        if not pairs:
            self.status.setText("✓ ไม่พบประตู/หน้าต่างซ้อนกัน")
            return 0
        lines = "\n".join(f"ชั้น {k + 1}: {B.opening_name(a, s)} ({a.get('id')}) ↔ "
                          f"{B.opening_name(b, s)} ({b.get('id')})" for k, a, b in pairs)
        ok = (not self.isVisible()) or QMessageBox.question(
            self, "ประตู/หน้าต่างซ้อนกัน",
            f"พบช่องเปิดซ้อนกัน {len(pairs)} คู่:\n{lines}\n\nลบอันที่วางทีหลังของแต่ละคู่ออกหรือไม่?"
        ) == QMessageBox.Yes
        if not ok:
            self.status.setText(f"⚠ พบช่องเปิดซ้อนกัน {len(pairs)} คู่")
            return len(pairs)
        drop = {(k, b.get("id")) for k, _a, b in pairs}
        for k, f in enumerate(d["floors"]):
            f["openings"] = [o for o in f.get("openings") or [] if (k, o.get("id")) not in drop]
        self._write(d)
        self.status.setText(f"ลบช่องเปิดที่ซ้อนกันออก {len(drop)} ชิ้น")
        return len(pairs)

    def _tool_changed(self):
        t = self.tool()
        self.op_row.setVisible(t in ("door", "window"))
        self.fx_row.setVisible(t == "fixture")
        if t in ("door", "window"):
            self.op_style.blockSignals(True)
            self.op_style.clear()
            for code, spec in CAT.types_of(t):
                self.op_style.addItem(opening_icon(spec, 40),
                                      f"{code} — {spec['name']}", code)
            self.op_style.blockSignals(False)
            self._style_changed()
            self.op_sill.setEnabled(t == "window")
            # a window opens outward, a door inward — as most are built
            self.op_swing.setCurrentIndex(self.op_swing.findData("out" if t == "window" else "in"))

    def set_room_skirting(self, ids, key):
        """บัวเชิงผนังของห้อง (dragged onto the plan): ``key`` a type, or «none»."""
        d = self.data()
        n = 0
        for rm in d["floors"][self.floor]["rooms"]:
            if rm["id"] in ids:
                rm["skirting"] = key
                n += 1
        self._write(d)
        name = "ไม่มีบัว" if key == "none" else B.SKIRTING_TYPES[key][0]
        self.status.setText(f"{name} → {n} ห้อง — กด «สร้าง/อัปเดตโมเดล» เพื่อแสดงใน 3D (คิดใน BOQ แยกตามชนิด)")

    def _toggle_trim(self, key, on):
        if self._loading:
            return
        d = self.data()
        d["settings"][key] = bool(on)
        self._write(d)
        self.status.setText(("ติด" if on else "เอาออก") +
                            ("บัวเชิงผนัง" if key == "skirting" else "บัวฝ้า") +
                            " — กด «สร้าง/อัปเดตโครงสร้าง» เพื่อแสดงใน 3D")

    def pick_opening(self):
        kind = self.tool() if self.tool() in ("door", "window") else None
        dlg = OpeningPicker(self, kind, self.op_style.currentData())
        if dlg.exec() and dlg.code:
            want = CAT.OPENING_TYPES[dlg.code]["kind"]
            if self.tool() != want:
                j = self.tool_box.findData(want)
                if j >= 0:
                    self.tool_box.setCurrentIndex(j)
            i = self.op_style.findData(dlg.code)
            if i >= 0:
                self.op_style.setCurrentIndex(i)
            self.status.setText(f"แบบ {dlg.code} {CAT.OPENING_TYPES[dlg.code]['name']}"
                                " — คลิกบนผนังในผังเพื่อวาง")

    def _fill_sizes(self, spec):
        kind = (spec or {}).get("kind") or (self.tool() if self.tool() in ("door", "window")
                                            else "door")
        self.op_size.blockSignals(True)
        self.op_size.clear()
        if spec:
            self.op_size.addItem(f"ตามแบบ {spec['w']:.2f} × {spec['h']:.2f} ม.",
                                 (spec["w"], spec["h"]))
        for w, h, what in CAT.STANDARD_SIZES.get(kind, []):
            self.op_size.addItem(f"{w:.2f} × {h:.2f} ม. — {what}", (w, h))
        self.op_size.blockSignals(False)

    def _size_chosen(self):
        wh = self.op_size.currentData()
        if not wh:
            return
        self.op_w.setValue(wh[0])
        self.op_h.setValue(wh[1])
        self.status.setText(f"ขนาด {wh[0]:.2f} × {wh[1]:.2f} ม. — คลิกบนผนังในผังเพื่อวาง")

    def _style_changed(self):
        spec = CAT.OPENING_TYPES.get(self.op_style.currentData())
        if hasattr(self, "op_size"):
            self._fill_sizes(spec)
        if spec:
            self.op_w.setValue(spec["w"])
            self.op_h.setValue(spec["h"])
            self.op_sill.setValue(B.window_sill(B.settings_of(self.data()), spec["h"])
                                  if spec["kind"] == "window" else 0.0)

    def place_fixture(self, x, y, kind=None):
        d = self.data()
        f = d["floors"][self.floor]
        kind = kind or self.fx_type.currentData() or "WC1"
        fid = self._item_id(d, "x")
        f.setdefault("fixtures", []).append(
            {"id": fid, "type": kind, "x": B._r(round(x / 0.05) * 0.05),
             "y": B._r(round(y / 0.05) * 0.05), "dir": 0})
        self._write(d)
        return fid

    def fill_standard_sets(self, relayout=False, only=None, refit=False):
        """Lay out every bathroom on this floor by its size (shower or
        freestanding bath, WC, one or two basins, mirror, rail, drain …) and
        put a sink into every kitchen — rooms that have no fittings yet, or
        every bathroom again when ``relayout``. ``refit``: the room ``only`` laid out again (a door or
        window was put in, a stair placed) — its set kept clear of them; a stair room, or a room
        that takes no fixtures (owner, 8 Dec), is emptied."""
        d = self.data()
        f = d["floors"][self.floor]
        fx = f.setdefault("fixtures", [])
        added = 0
        removed = 0
        for rm in f.get("rooms") or []:
            if only is not None and rm.get("id") != only:
                continue
            name = rm.get("name") or ""
            rx0, ry0 = float(rm["x"]), float(rm["y"])
            rx1, ry1 = rx0 + float(rm["w"]), ry0 + float(rm["d"])
            stair_in = any(rx0 - 1e-6 <= float(st_.get("x", 1e9)) <= rx1 + 1e-6
                           and ry0 - 1e-6 <= float(st_.get("y", 1e9)) <= ry1 + 1e-6
                           for st_ in f.get("stairs") or [])
            if stair_in or not CAT.holds_fixtures(name):
                # the stair alone in its room · a hall, corridor, balcony … left empty
                keep = [it for it in fx if not (rx0 + 1e-6 < float(it["x"]) < rx1 - 1e-6
                                                and ry0 + 1e-6 < float(it["y"]) < ry1 - 1e-6)]
                removed += len(fx) - len(keep)
                fx[:] = keep
                continue
            bath = name.startswith("ห้องน้ำ")
            bed = name.startswith(CAT.FURNISHED)       # bedrooms, offices, meeting, recreation, reception …
            kit = True if (bath or bed) else [("WM", 0.20, 0.85)] \
                if name.startswith(("ห้องซักล้าง", "ซักล้าง", "ลานซักล้าง")) else None
            if not kit:
                continue
            x0, y0 = float(rm["x"]), float(rm["y"])
            w, dd = float(rm["w"]), float(rm["d"])

            def inside(it):
                return x0 <= it["x"] <= x0 + w and y0 <= it["y"] <= y0 + dd
            if any(inside(it) for it in fx):
                if not ((relayout and bath) or refit):
                    continue
                fx[:] = [it for it in fx if not inside(it)]
            if bed:                                   # its own set, clear of its doors and windows
                st_ = B.settings_of(d)
                ops = []
                for op in f.get("openings") or []:
                    ox, oy = float(op["x"]) - x0, float(op["y"]) - y0
                    if -0.06 <= ox <= w + 0.06 and -0.06 <= oy <= dd + 0.06 and \
                            (abs(ox) < 0.06 or abs(ox - w) < 0.06 or abs(oy) < 0.06 or abs(oy - dd) < 0.06):
                        ops.append((op.get("type", "door"), ox, oy, B.opening_size(op, st_)[0]))
                for code, px, py, dir_ in CAT.furnish(name, w, dd, ops):
                    fx.append({"id": self._item_id(d, "x"), "type": code,
                               "x": B._r(x0 + px), "y": B._r(y0 + py), "dir": dir_})
                    added += 1
                continue
            if bath:                                  # turned clear of its doors
                st_ = B.settings_of(d)
                ops = []
                for op in f.get("openings") or []:
                    ox, oy = float(op["x"]) - x0, float(op["y"]) - y0
                    if -0.06 <= ox <= w + 0.06 and -0.06 <= oy <= dd + 0.06 and \
                            (abs(ox) < 0.06 or abs(ox - w) < 0.06 or abs(oy) < 0.06 or abs(oy - dd) < 0.06):
                        ops.append((op.get("type", "door"), ox, oy, B.opening_size(op, st_)[0]))
                for code, px, py, dir_ in CAT.bathroom_layout(w, dd, ops=ops):
                    fx.append({"id": self._item_id(d, "x"), "type": code,
                               "x": B._r(x0 + px), "y": B._r(y0 + py), "dir": dir_})
                    added += 1
                continue
            for code, fu, fv in kit:
                fx.append({"id": self._item_id(d, "x"), "type": code,
                           "x": B._r(x0 + w * fu), "y": B._r(y0 + dd * fv),
                           "dir": 0})
                added += 1
        if added or removed:
            self._write(d)
        if refit:
            return added
        self.status.setText(f"วางสุขภัณฑ์และเฟอร์นิเจอร์ชุดมาตรฐาน {added} ชิ้น (ตามประเภทห้อง หลบประตู-หน้าต่าง)"
                            if added else
                            "ไม่มีห้องที่ยังว่าง (ตั้งชื่อห้อง เช่น «ห้องน้ำ» «ห้องนอน» «ห้องทำงาน» «ห้องประชุม» "
                            "«ห้องสันทนาการ» «ห้องต้อนรับ» «ห้องครัว»)")
        return added

    def refit_rooms_at(self, x, y, tol=0.06):
        """The rooms at/around (x, y) laid out again (owner, 8 Dec): their sets clear of a door or window
        just put in, a room a stair was put into emptied but for the stair."""
        if getattr(self, "auto_furnish", None) is not None and not self.auto_furnish.isChecked():
            return
        for rm in list(self.rooms()):
            x0, y0 = float(rm["x"]), float(rm["y"])
            if x0 - tol <= x <= x0 + float(rm["w"]) + tol and y0 - tol <= y <= y0 + float(rm["d"]) + tol:
                try:
                    self.fill_standard_sets(only=rm["id"], refit=True)
                except Exception:                            # noqa: BLE001 - the room keeps its set
                    pass

    def room_pictures(self, save_dir=None):
        """ภาพ 3 มิติการจัดวาง: every bathroom / bedroom / kitchen of this
        floor seen from above at an angle, the roof, the ceilings, the lights
        and the floors above taken away — the fittings, the furniture and the
        appliances in place. Shown in a window (and saved to ``save_dir``)."""
        from PySide6.QtGui import QVector3D
        from core.history import HideCommand
        d = self.data()
        rooms = [rm for rm in d["floors"][self.floor].get("rooms") or []
                 if str(rm.get("name") or "").startswith(("ห้องน้ำ", "ห้องนอน", "ห้องครัว"))]
        if not rooms:
            self.status.setText("ชั้นนี้ไม่มีห้องน้ำ/ห้องนอน/ห้องครัว (ตั้งชื่อห้องก่อน)")
            return []
        if not B.generated(self.app.scene):
            self.build(("structure", "roof"))
        E = B.elements(d)
        H, lift = E["H"], B.floor_lift(E["settings"])
        groups = B.generated(self.app.scene)
        zcut = (self.floor + 1) * H + lift - 0.30
        hide = []
        for g in groups:
            wb = (g.ext or {}).get(B.EXT_KEY) or {}
            try:
                zmin = min(v.position.z() for v in g.mesh.vertices)
            except ValueError:
                continue
            if wb.get("part") == "roof" or wb.get("kind") in ("ceiling", "ceiling_frame", "light") or zmin > zcut:
                if not getattr(g, "hidden", False):
                    hide.append(g)
        vp = self.app.viewport
        if hide:
            vp.history.execute(HideCommand(hide, True))
        cam = vp.camera
        saved = (cam.eye(), cam.eye() + cam.forward())
        shots = []
        try:
            for rm in rooms:
                cx, cy = rm["x"] + rm["w"] / 2, rm["y"] + rm["d"] / 2
                z0 = self.floor * H + lift
                span = max(rm["w"], rm["d"], 2.8)            # a small bathroom: from higher up
                eye = QVector3D(cx - span * 0.35, cy - span * 0.70, z0 + span * 1.45 + 1.0)
                cam.place(eye, QVector3D(cx, cy, z0 + 0.5))
                vp.repaint()
                img = vp.grab()
                shots.append((rm.get("name") or "ห้อง", img))
                if save_dir:
                    img.save(f"{save_dir}/{len(shots):02d}_{rm.get('name') or 'room'}.png")
        finally:
            cam.place(*saved)
            if hide:
                vp.history.execute(HideCommand(hide, False))
            vp.update()
        dlg = QDialog(self)
        dlg.setWindowTitle(f"ภาพ 3 มิติการจัดวาง — ชั้น {self.floor + 1}")
        grid = QGridLayout(dlg)
        for i, (name, img) in enumerate(shots):
            lab = QLabel()
            lab.setPixmap(img.scaledToWidth(420, Qt.SmoothTransformation))
            cap = QLabel(f"<b>{name}</b>")
            grid.addWidget(cap, (i // 2) * 2, i % 2)
            grid.addWidget(lab, (i // 2) * 2 + 1, i % 2)
        dlg.show()
        self._pictures = dlg
        self.status.setText(f"ภาพ 3 มิติ {len(shots)} ห้อง (ชั้น {self.floor + 1})")
        return shots

    def place_stair(self, x, y):
        d = self.data()
        f = d["floors"][self.floor]
        g = float(d["settings"]["grid"]) or 0.5
        sid = self._item_id(d, "s")
        f.setdefault("stairs", []).append(
            {"id": sid, "x": round(x / (g / 2)) * (g / 2),
             "y": round(y / (g / 2)) * (g / 2), "dir": 1})
        self._write(d)
        self.refit_rooms_at(f["stairs"][-1]["x"], f["stairs"][-1]["y"], tol=0.0)
        n, L, _H = B.stair_geometry({}, d["settings"])
        if len(B.stacked(d)[0]) < 2 and not B.settings_of(d).get("stair_w"):
            self.status.setText("อาคาร 1 ชั้น: ค่าเริ่มต้นความกว้างบันได = 0 จึงไม่สร้างบันไดนี้ "
                                "(เพิ่มชั้นที่ 2 หรือกำหนดความกว้างบันได)")
        else:
            self.status.setText(f"บันได {n} ลูกตั้ง ระยะราบ {L:.2f} ม. — ลากเพื่อย้าย "
                                "กด R เพื่อหมุนทิศขึ้น")
        return sid

    def preview_stair(self, sid, x, y):
        self._stair_preview = (sid, x, y)
        self.canvas.update()

    def commit_stair(self):
        if self._stair_preview is None:
            return
        sid, x, y = self._stair_preview
        self._stair_preview = None
        d = self.data()
        f = d["floors"][self.floor]
        for st in (f.get("stairs") or []) + (f.get("fixtures") or []):
            if st["id"] == sid:
                st["x"], st["y"] = x, y
        self._write(d)
        if str(sid).startswith("s"):
            self.refit_rooms_at(x, y, tol=0.0)

    def _with_item(self, iid, fn):
        d = self.data()
        f = d["floors"][self.floor]
        for kind in ("openings", "stairs", "fixtures"):
            lst = f.setdefault(kind, [])
            for i, it in enumerate(lst):
                if it["id"] == iid:
                    if fn(lst, i, it) is not False:
                        self._write(d)
                    return

    def delete_item(self, iid):
        def fn(lst, i, it):
            del lst[i]
        self._with_item(iid, fn)

    def rotate_stair(self, iid):
        def fn(lst, i, it):
            it["dir"] = (int(it.get("dir", 1)) + 1) % 4
        self._with_item(iid, fn)

    def edit_item(self, iid):
        s = self.data()["settings"]

        def fn(lst, i, it):
            dlg = ItemDialog(it, s, self)
            if dlg.exec() != QDialog.Accepted:
                return False
            for k, sp in dlg.fields.items():
                it[k] = sp.value()
            if dlg.choice is not None:
                it[dlg.choice[0]] = dlg.choice[1].currentData()
            if str(it.get("id", "")).startswith("o"):
                f = self.data()["floors"][self.floor]
                clash = B.opening_overlaps(it, lst, f.get("rooms"), B.settings_of(self.data()))
                if clash and self.ask_overlap(it, clash) == "replace":
                    ids = {o.get("id") for o in clash}
                    lst[:] = [o for o in lst if o.get("id") not in ids]
        self._with_item(iid, fn)

    # ---- column points and the member library ---------------------------------
    def node_at(self, x, y, reach=None):
        """The column point nearest (x, y) on this floor, or None."""
        reach = reach if reach is not None else max(0.25, 12.0 /
                                                     self.canvas.scale)
        best = None
        for nx, ny in B.nodes(self.rooms()):
            dist = ((nx - x) ** 2 + (ny - y) ** 2) ** 0.5
            if dist <= reach and (best is None or dist < best[0]):
                best = (dist, (nx, ny))
        return None if best is None else best[1]

    def set_node_marks(self, node, marks):
        d = self.data()
        assign = dict(d.get("assign") or {})
        key = B.node_key(*node)
        rec = {k: v for k, v in (marks or {}).items()
               if v and v != B.ROLE_DEFAULT[k]}
        if rec:
            assign[key] = rec
        else:
            assign.pop(key, None)
        d["assign"] = assign
        self._write(d)

    def edit_node(self, node):
        dlg = NodeDialog(self.data(), node, self)
        if dlg.exec() == QDialog.Accepted:
            self.set_node_marks(node, dlg.marks())

    def reset_node(self, node):
        self.set_node_marks(node, {})

    def set_library(self, mark, spec):
        d = self.data()
        lib = dict(d.get("library") or {})
        lib[mark] = dict(spec)
        d["library"] = lib
        self._write(d)
        self.status.setText(f"บันทึกเบอร์ {mark} แล้ว — กด «สร้าง/อัปเดต» เพื่อปรับโมเดล")

    # ---- 2D drawing set -----------------------------------------------------------
    def export_staad(self):
        """ส่งออก STAAD.Pro (owner 10 Dec «DEFINE_LOAD»): the RC frame, DL/LL from the calculation, wind and
        seismic per level, the กฎกระทรวง 2566 combinations 101–125 / 201–222 (:mod:`wanic_staad`)."""
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_staad as ST
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องก่อน")
            return ""
        path, _f = QFileDialog.getSaveFileName(self, "บันทึกไฟล์ STAAD.Pro", "โครงอาคาร.std", "STAAD.Pro (*.std)")
        if not path:
            return ""
        ST.write(d, path, str((d.get("drawing_info") or {}).get("project") or "WANIC BUILDING")[:60])
        m = ST.model(d)
        self.status.setText(f"ส่งออก STAAD.Pro: {len(m['joints'])} จุดต่อ · {len(m['members'])} ชิ้นส่วน · "
                            f"ชุดน้ำหนัก 101–125 (หน่วยแรงที่ยอมให้) / 201–222 (กำลัง) — {path}")
        return path

    def export_sections(self):
        """The building sections alone (รูปตัดอาคาร), floor by floor."""
        import os
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_drawings as D
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องก่อน")
            return []
        info = dict(d.get("drawing_info") or {})
        info.setdefault("project", "บ้านพักอาศัย")
        info["axo_sections"] = True
        from PySide6.QtWidgets import QApplication
        self.status.setText("กำลังสร้างรูปตัดทัศนียภาพ 3 มิติ (ลบเส้นที่ถูกบัง) …")
        QApplication.processEvents()
        sheets = D.build_sections(d, info)
        if not sheets:
            return []
        path, _f = QFileDialog.getSaveFileName(
            self, "บันทึกรูปตัดอาคาร", "รูปตัดอาคาร.pdf", "PDF (*.pdf);;DXF (*.dxf)")
        if not path:
            return []
        stem = os.path.splitext(path)[0]
        render_pdf(sheets, stem + ".pdf")
        with open(stem + ".dxf", "wb") as fh:
            fh.write(D.dxf_bytes(sheets))
        cuts = ", ".join(t for s in sheets for t in [s.title])
        self.status.setText(f"รูปตัดอาคาร {len(sheets)} แผ่น: {cuts} → {stem}.pdf / .dxf")
        return [stem + ".pdf", stem + ".dxf"]

    def open_drawings(self, with_3d=False):
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]) and not B.stand_alone_job(d):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องก่อน")
            return
        dlg = DrawingDialog(self, with_3d=with_3d)
        dlg.exec()
        self._warn_book_site()

    def _warn_book_site(self):
        """แบบ/BOQ กับรายการคำนวณต้องเป็นจังหวัดเดียวกัน (review 30 Dec): say so when the province (its wind) moved
        after the calc book was printed."""
        from core import wanic_province as PV
        w = PV.book_site_warning(self.data())
        if w:
            QMessageBox.warning(self, TITLE, w)

    def open_drawings_takeoff(self):
        """แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ (owner, 2 Dec): the set, every plan followed by what the program
        took off for it — the marks, their quantities, the BOQ lines and what still has no price."""
        self._takeoff_pages = True
        try:
            self.open_drawings()
        finally:
            self._takeoff_pages = False

    def open_drawings_3d(self):
        """The same set as a PDF, a 3D picture of the building on each sheet."""
        self.open_drawings(with_3d=True)

    # ---- standard BOQ -------------------------------------------------------------
    def open_mep(self):
        """งานระบบรายห้อง: lights, sockets, AC, water heater and wire sizes,
        room by room — kept on the rooms, into the model, sheets and BOQ."""
        from core.wanic_mep_view import MepRoomsDialog
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง")
            return
        dlg = MepRoomsDialog(self, d)
        if dlg.exec() != MepRoomsDialog.Accepted:
            return
        n = dlg.apply(d)
        self._write(d)
        self.status.setText(f"บันทึกงานระบบรายห้องแล้ว ({n} ห้องที่กำหนดเอง) — กด «✅ สร้าง/อัปเดตโมเดล» "
                            "เพื่อดูในโมเดล · แบบไฟฟ้า/ปรับอากาศ และ BOQ ใช้ค่าใหม่แล้ว")

    def open_grid(self):
        """โหมดกริด of the RC panel, from here: a new user starts on one panel."""
        rc = getattr(self.app.window, "_wanic_rc", None)
        if rc is None:
            QMessageBox.information(self, TITLE, "ไม่พบแผง «ออกแบบโครงสร้าง คสล.»")
            return
        rc.edit_grid()

    def view_layers(self):
        """The layers present in the built model and shown (core.wanic_building.VIEW_KINDS keys) — None when
        nothing is built (the BOQ is then the whole plan)."""
        gs = B.generated(self.app.scene, ("structure", "roof"))
        if not gs:
            return None
        E = B.elements(self.data())
        lift = B.floor_lift(E["settings"])
        return sorted({B.view_key(g, E["H"], lift)[0] for g in gs if not getattr(g, "hidden", False)})

    def boq_data(self, d=None):
        """BOQ ตามโมเดล (owner, 4 Dec): the plan with the layers shown in the model, for the bill and ปร.1–ปร.4."""
        import copy as _copy
        d = _copy.deepcopy(self.data() if d is None else d)
        v = self.view_layers()
        if v is not None:
            d["_view"] = v
        return d

    def save_backup_sheet(self):
        """แบ็กอัพชีต straight from the panel: the take-off computed as the BOQ window does, then saved."""
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]) and not B.stand_alone_job(d):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องก่อน")
            return
        dlg = BoqDialog(self)
        try:
            dlg.save_backup()
        finally:
            dlg.deleteLater()

    def open_boq(self):
        d = self.data()
        if not any(f.get("rooms") for f in d["floors"]) and not B.stand_alone_job(d):
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องก่อน")
            return
        dlg = BoqDialog(self)
        dlg.exec()
        self._warn_book_site()

    def takeoff_data(self) -> dict:
        import json
        from core.wanic_takeoff import default_data as tk_default
        cur = (getattr(self.app.scene, "plugin_data", {}) or {}).get(
            B.TAKEOFF_KEY)
        return json.loads(json.dumps(cur)) if cur else tk_default()

    def send_standard_boq(self, result=None) -> int:
        """Put the standard BOQ into WANIC ถอดปริมาณ, replacing the lines an
        earlier send made (ids ``std…``)."""
        from core import wanic_quantities as Q
        from core.history import SetPluginDataCommand
        result = result or Q.priced(self.boq_data())
        tk = self.takeoff_data()
        tk["rates"] = [r for r in tk.get("rates", [])
                       if not str(r.get("id", "")).startswith("std")]
        new = Q.to_rates(result)
        tk["rates"] += new
        prov = result.get("province") or ""
        if prov:
            st = tk.setdefault("settings", {})
            if not str(st.get("location") or "").strip():
                st["location"] = ("กรุงเทพมหานคร" if prov == "กรุงเทพมหานคร"
                                  else f"จังหวัด{prov}")
            st["price_ref"] = result.get("price_ref", "")
        # review 31 Dec: ปร.1 (ก) «ขนาดหรือเนื้อที่อาคาร 0.00 ตารางเมตร» — the building's floor area when none was typed
        st = tk.setdefault("settings", {})
        try:
            if not float(st.get("area_m2") or 0):
                st["area_m2"] = round(B.floor_area_m2(self.data()), 2)
        except (TypeError, ValueError):
            pass
        self.app.viewport.history.execute(
            SetPluginDataCommand(B.TAKEOFF_KEY, tk))
        n = getattr(self.app.viewport, "notify_scene_changed", None)
        if callable(n):
            n()
        self.status.setText(f"ส่ง BOQ ตามหลักเกณฑ์ {len(new)} รายการเข้า «ถอดปริมาณ» แล้ว")
        return len(new)

    # ---- floors -----------------------------------------------------------------
    def add_floor(self):
        d = self.data()
        d["floors"].append(B.new_floor())
        self.floor = len(d["floors"]) - 1
        self._write(d)

    def auto_stairs(self, auto: bool = False):
        """บันไดอัตโนมัติ: where the stair goes, the program designs it and
        puts it on every floor (``auto``: offered by the program — only when
        the building has two storeys and no stair yet)."""
        from core import wanic_stair_auto as SA
        from core.wanic_stair_auto_view import StairAutoDialog
        d = self.data()
        if auto and not SA.needs_stairs(d):
            return
        if not any(f.get("rooms") for f in d["floors"]):
            if not auto:
                QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — วางห้องชั้นล่างก่อน")
            return
        if len(d["floors"]) < 2:
            if not auto:
                QMessageBox.information(self, TITLE, "อาคารชั้นเดียวไม่ต้องมีบันได — เพิ่มชั้นก่อน (＋ ชั้นใหม่ / ⧉ คัดลอกชั้น)")
            return
        dlg = StairAutoDialog(self, d)

        def done(code):
            if code != StairAutoDialog.Accepted:
                return
            d2 = self.data()
            if dlg.fire.isChecked():
                n = SA.apply_fire(d2, dlg.stair)
            elif dlg.only_floor:                      # «สร้างเฉพาะชั้นนี้»
                n = SA.apply_one(d2, dlg.stair, dlg.floor)
            else:
                n = SA.apply(d2, dlg.stair)
            self._write(d2)
            if SA.needs_fire_stair(d2):
                QTimer.singleShot(0, self, lambda: QMessageBox.information(
                    self, TITLE, "อาคาร 4 ชั้นขึ้นไป ต้องมีบันไดหนีไฟอีกอย่างน้อย 1 แห่ง (กฎกระทรวง 55 ข้อ 27) — "
                    "กด «🪜 บันไดอัตโนมัติ…» อีกครั้ง ติ๊ก «บันไดหนีไฟ» แล้วเลือกตำแหน่งอีกด้านของอาคาร"))
            span = f"ชั้น {dlg.floor + 1}→{dlg.floor + 2}" if dlg.only_floor else f"ชั้น 1→{n + 1}"
            self.status.setText(f"สร้างบันไดอัตโนมัติ {n} ชุด ({span}) ที่ {SA.PLACES[dlg.where()]} — "
                                + " · ".join(dlg.rep["lines"][:2]))
        dlg.finished.connect(done)
        dlg.open()                                   # never blocks
        self._stair_dialog = dlg

    def copy_floor(self, ask: bool = True, openings=None, baths=None):
        """⧉ คัดลอกชั้นนี้ขึ้นไป: a new floor above with the same rooms — it
        asks whether the doors and windows and the bathroom fittings go up
        too (``ask`` False: ``openings`` / ``baths`` say)."""
        d = self.data()
        src = d["floors"][self.floor]
        n_op = len(src.get("openings") or [])
        n_fx = len(src.get("fixtures") or [])
        if ask and (n_op or n_fx):
            from PySide6.QtWidgets import QCheckBox
            dlg = QDialog(self)
            dlg.setWindowTitle("คัดลอกชั้นนี้ขึ้นไป")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel(f"สร้างชั้น {self.floor + 2} ที่มีห้องเหมือนชั้น {self.floor + 1} "
                                 f"({len(src.get('rooms') or [])} ห้อง) — คัดลอกอะไรไปด้วย?"))
            c_op = QCheckBox(f"ประตู-หน้าต่าง ({n_op} ชุด)")
            c_op.setChecked(True)
            c_fx = QCheckBox(f"สุขภัณฑ์ห้องน้ำ / ห้องครัว ({n_fx} ชิ้น)")
            c_fx.setChecked(True)
            c_op.setEnabled(n_op > 0)
            c_fx.setEnabled(n_fx > 0)
            lay.addWidget(c_op)
            lay.addWidget(c_fx)
            note = QLabel("ห้องน้ำที่ไม่ได้คัดลอกสุขภัณฑ์ จะได้ชุดมาตรฐานตามขนาดห้องอัตโนมัติ · "
                          "บันไดไม่คัดลอก (ถามตำแหน่งบันไดต่อ)")
            note.setWordWrap(True)
            note.setStyleSheet("color:#6B7280")
            lay.addWidget(note)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.button(QDialogButtonBox.Ok).setText("สร้างชั้น")
            bb.button(QDialogButtonBox.Cancel).setText("ยกเลิก")
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            if dlg.exec() != QDialog.Accepted:
                return False
            openings, baths = c_op.isChecked(), c_fx.isChecked()
        openings = bool(n_op) if openings is None else bool(openings)
        baths = bool(n_fx) if baths is None else bool(baths)
        nid = int(self._next_id(d)[1:])
        new = []
        for rm in copy.deepcopy(src["rooms"]):
            new.append(dict(rm, id=f"r{nid}"))
            nid += 1
        floor = {"rooms": new, "openings": [], "stairs": []}
        d["floors"].insert(self.floor + 1, floor)
        if openings:
            for op in copy.deepcopy(src.get("openings") or []):
                floor["openings"].append(dict(op, id=self._item_id(d, "o")))
        if baths:
            floor["fixtures"] = []
            for fx in copy.deepcopy(src.get("fixtures") or []):
                floor["fixtures"].append(dict(fx, id=self._item_id(d, "x")))
        self.floor += 1
        self._write(d)
        if not baths:                                # ชุดห้องน้ำอัตโนมัติ
            self.fill_standard_sets()
        QTimer.singleShot(0, self, lambda: _safe(self, lambda: self.auto_stairs(auto=True)))
        return True

    def delete_floor(self):
        d = self.data()
        if len(d["floors"]) <= 1:
            d["floors"] = [B.new_floor()]
        else:
            del d["floors"][self.floor]
            self.floor = max(0, self.floor - 1)
        self._write(d)

    def _floor_changed(self, i):
        if self._loading or i < 0:
            return
        self.floor = i
        self.canvas.selected = None
        self.canvas.update()

    # ---- settings -----------------------------------------------------------------
    def _tile_changed(self):
        """A new roofing: its pieces per m² from the maker's manual into the
        field, its laying data under the list."""
        code = self.tile.currentData()
        spec = CAT.ROOF_TILES.get(code)
        if spec is None:
            return
        self.tile_note.setText(CAT.maker_note(spec, code))
        if not self._loading and "tiles_m2" in self.fields:
            self.fields["tiles_m2"].setValue(CAT.maker_per_m2(spec, code))
        self._save_settings()

    def _save_settings(self):
        if self._loading:
            return
        d = self.data()
        s = d["settings"]
        old_roof = s.get("roof")                      # the roof before this change (a changed roof frees a set)
        for k, sp in self.fields.items():
            s[k] = sp.value()
        s["walls"] = self.walls.isChecked()
        s["skin"] = self.skin.isChecked()
        s["fascia"] = self.fascia.isChecked()
        s["caps"] = self.caps.isChecked()
        s["tile"] = self.tile.currentData()
        s["tile_color"] = self.tile_color.currentData()
        s["tiles_3d"] = self.tiles_3d.isChecked()
        s["roof"] = self.roof.currentData()
        s["roof_mode"] = self.roof_mode.currentData()
        s["shed_drain"] = self.shed_drain.currentData()
        for k, c in self.steel.items():
            s[k] = c.currentText()
        for k, c in self.combos.items():
            if k == "carport" and c.currentData() == "none" and "carport" not in s:
                continue                                    # not answered yet: asked on the first build
            if c.currentData() is not None:
                s[k] = c.currentData()
        for k, c in self.checks.items():
            s[k] = c.isChecked()
        s["wall_t"] = round(B.wall_spec(s, True)["T"], 4)
        from core import wanic_minimal as MN_
        lk_ = MN_.locked(s)                           # a locked ready-made set keeps its look
        if lk_ and s.get("roof") != old_roof and s.get("roof") != lk_.get("roof"):
            # every roof can be changed once built (owner 27 Dec «ทุกทรงหลังคา … เมื่อผู้ใช้ต้องการเปลียนหลังคา ให้สามารถ
            # เปลียนได้ เมื่อกดปุ่มอับเดส»): a new roof chosen frees the set's lock instead of being put back
            s["set_lock"] = False
            lk_ = {}
            self.status.setText("เปลี่ยนทรงหลังคาแล้ว — ปลดล็อกรูปแบบชุดให้อัตโนมัติ กด «สร้าง/อัปเดตโมเดล»")
        s.update(B.roof_change_settings(old_roof, s))
        if any(s.get(k_) != v_ for k_, v_ in lk_.items()):
            s.update(lk_)
            self.status.setText(f"ชุด {s.get('house_set')} ล็อครูปแบบอยู่ — เอาเครื่องหมาย «🔒 ล็อครูปแบบชุด» "
                                "ออกก่อนจึงเปลี่ยนหลังคา/สีได้")
        if s != self.data()["settings"]:
            self._write(d)
        elif lk_:
            self.refresh()

    def refresh(self):
        d = self.data()
        self._loading = True
        try:
            if getattr(self, "hg_dist", None) is not None:
                self._sync_house_place(d)
            self.floor = min(self.floor, len(d["floors"]) - 1)
            self.floor_box.clear()
            for i, f in enumerate(d["floors"]):
                n = len(f.get("rooms") or [])
                self.floor_box.addItem(f"ชั้น {i + 1}  ({n} ห้อง)")
            self.floor_box.setCurrentIndex(self.floor)
            s = d["settings"]
            self._show_set(s)
            for k, sp in self.fields.items():
                sp.setValue(float(s[k]))
            self.walls.setChecked(bool(s["walls"]))
            for k, c in self.combos.items():
                v = s.get(k, B.DEFAULT_SETTINGS.get(k))
                i = c.findData(v)
                if i < 0 and isinstance(v, float):
                    i = next((j for j in range(c.count())
                              if isinstance(c.itemData(j), float)
                              and abs(c.itemData(j) - v) < 1e-6), -1)
                c.setCurrentIndex(max(i, 0))
            for k, c in self.checks.items():
                c.setChecked(bool(s.get(k, B.DEFAULT_SETTINGS.get(k))))
            self.skirt_btn.setChecked(bool(s.get("skirting")))
            self.cornice_btn.setChecked(bool(s.get("cornice")))
            self.skin.setChecked(bool(s["skin"]))
            self.fascia.setChecked(bool(s.get("fascia", True)))
            self.caps.setChecked(bool(s.get("caps", True)))
            self.tile.setCurrentIndex(max(self.tile.findData(
                s.get("tile", CAT.DEFAULT_TILE)), 0))
            code = self.tile.currentData()
            if code in CAT.ROOF_TILES:
                self.tile_note.setText(CAT.maker_note(CAT.ROOF_TILES[code], code))
                if not float(s.get("tiles_m2") or 0) and "tiles_m2" in self.fields:
                    self.fields["tiles_m2"].setValue(CAT.maker_per_m2(CAT.ROOF_TILES[code], code))
            self.tile_color.setCurrentIndex(max(self.tile_color.findData(
                s.get("tile_color", "ตามวัสดุ")), 0))
            self.tiles_3d.setChecked(bool(s.get("tiles_3d", True)))
            self._loading_roof = True                      # a stored file: keep its own eave and tiles
            self.roof.setCurrentIndex(max(self.roof.findData(s["roof"]), 0))
            self._loading_roof = False
            self.roof_mode.setCurrentIndex(
                max(self.roof_mode.findData(s.get("roof_mode", "plan")), 0))
            self.shed_drain.setCurrentIndex(max(self.shed_drain.findData(s.get("shed_drain", "back")), 0))
            self.shed_drain.setEnabled(s.get("roof") == "shed" or s.get("roof") in B.MINIMAL)
            for k, c in self.steel.items():
                i = c.findText(s[k])
                c.setCurrentIndex(max(i, 0))
            self.library.refresh()
        finally:
            self._loading = False
        self._show_stale(d)
        self.canvas.update()

    def _show_stale(self, d=None):
        d = d if d is not None else self.data()
        has = any(f.get("rooms") for f in d.get("floors") or [])
        stale = has and not B.calc_current(d)
        if stale:
            self.stale_lbl.setText(
                "⚠ โมเดลเปลี่ยนหลังคำนวณโครงสร้างครั้งล่าสุด — ต้องคำนวณใหม่ทุกรายการ ให้รายการคำนวณ "
                "แบบ PDF/DXF และ BOQ ตรงกัน" + (f" (คำนวณล่าสุด {d['calc_at']})" if d.get("calc_at") else ""))
        self.stale_row.setVisible(stale)
        return stale

    def precheck_structure(self):
        """ตรวจก่อนคำนวณ (owner, 3 Dec): the model built? complete by the rules of building engineering
        (footings/piles, stumps, ground beams, columns and beams of every floor, roof beams, slabs, stair,
        roof)? how many cantilever beams and slabs? What is missing is made, the model rebuilt.
        Returns (report, the Thai text heading the result)."""
        from core import wanic_precheck as PC
        d = self.data()
        built = bool(B.generated(self.app.scene, ("structure",)))
        rep = PC.check(d, built)
        if not any(it.count for it in rep.items[:1]):
            return rep, ("✘ ยังไม่มีโมเดล — ยังไม่มีผังห้อง วาดห้องในแผงนี้ หรือ «นำเข้าแบบแปลน PDF / DXF / DWG» "
                         "แล้วกด «สร้าง/อัปเดตโมเดล» ก่อนคำนวณโครงสร้าง")
        head = (f"ตรวจโมเดลก่อนคำนวณ ({rep.floors} ชั้น) · คานยื่น {rep.cant_beams} ชุด · พื้นยื่น {rep.cant_slabs} ชุด\n"
                + rep.text())
        if rep.ok:
            return rep, "✅ ข้อมูลครบ พร้อมคำนวณโครงสร้าง\n" + head
        done = PC.fill(d, rep)
        self._write(d)
        try:
            self.build(("structure", "roof"))
        except Exception:                                # noqa: BLE001 - the model follows on the next build
            pass
        after = PC.check(self.data(), bool(B.generated(self.app.scene, ("structure",))))
        msg = ("⚠ ข้อมูลยังไม่ครบ — ขาด: " + ", ".join(rep.missing) + "\n" + head
               + ("\n\nโปรแกรมเติมให้แล้ว:\n" + "\n".join(f"• {t}" for t in done) if done else ""))
        msg += ("\n\n✅ เติมครบแล้ว พร้อมคำนวณโครงสร้าง" if after.ok else
                "\n\n✘ ยังขาด: " + ", ".join(after.missing) + " — แก้ในแผงนี้ แล้วกดคำนวณอีกครั้ง")
        return after, msg

    def recalc_structure(self):
        """Every item of the structure again; stamped when all pass — after the model is checked
        complete (and completed) by :meth:`precheck_structure`."""
        rep, pre = self.precheck_structure()
        if not any(it.count for it in rep.items[:1]):
            QMessageBox.warning(self, TITLE, pre)
            return None
        if rep.missing:
            QMessageBox.warning(self, TITLE, pre)
            return None
        # the owner (4 Dec): first say what the model holds to calculate — items, free beams, beams on free beams
        from core import wanic_free as FR
        inv_txt = FR.inventory_text(FR.inventory(self.data()))
        self.last_inventory = inv_txt
        if self.isVisible() and not os.environ.get("WANIC_OFFLINE"):
            ans = QMessageBox.question(self, TITLE, inv_txt + "\n\nคำนวณทุกรายการตอนนี้หรือไม่?",
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ans != QMessageBox.Yes:
                return None
        pre += "\n\n" + inv_txt + "\n\n"
        d = self.data()
        bad, _res = B.recalc_all(d)
        fixed = []
        if bad:
            # the owner (30 Nov): «กรณีคำนวณไม่ผ่าน ผมต้องการให้คุณแก้ปัญหาให้ผ่าน» — the standard's
            # fixes at once (more bars, bigger sections, the fire cover, piles where the footings
            # crowd), the model rebuilt, every item calculated again
            from core import wanic_autodesign as AU
            try:
                out = AU.design(d)
                fixed = list(out.get("lines") or [])
                self._write(d)
                try:
                    self.build(("structure", "roof"))
                except Exception:                    # noqa: BLE001 - the model follows on the next build
                    pass
                d = self.data()
                bad, _res = B.recalc_all(d)
            except Exception as e:                   # noqa: BLE001 - shown, never a crash
                fixed = [f"แก้อัตโนมัติไม่ได้: {e}"]
        if bad:
            names = "\n".join(f"• {m.name} (ใช้กำลัง {m.ratio * 100:.0f} %)" for m in bad[:12])
            more = f"\n… และอีก {len(bad) - 12} รายการ" if len(bad) > 12 else ""
            did = ("\n\nปรับให้แล้ว:\n" + "\n".join(f"• {t}" for t in fixed[:10])) if fixed else ""
            QMessageBox.warning(self, TITLE, pre + f"คำนวณใหม่และแก้อัตโนมัติแล้ว — ยังไม่ผ่าน {len(bad)} รายการ\n\n{names}{more}"
                                f"{did}\n\nดูทางเลือกเพิ่มในแผง «คำนวณโครงสร้าง» (ปุ่ม «แก้ให้ผ่าน»)")
            return bad
        self._write(d)
        if fixed:
            QMessageBox.information(self, TITLE, pre + "คำนวณใหม่ทุกรายการ — ที่ไม่ผ่านแก้ให้ผ่านตามมาตรฐาน วสท. แล้ว:\n\n"
                                    + "\n".join(f"• {t}" for t in fixed[:14])
                                    + ("\n…" if len(fixed) > 14 else "") + "\n\nย้อนกลับได้ด้วยปุ่ม «ย้อน»")
            return []
        QMessageBox.information(self, TITLE, pre + "คำนวณโครงสร้างใหม่ทุกรายการแล้ว — ผ่านทุกรายการ "
                                "แบบและ BOQ ที่ส่งออกต่อจากนี้ตรงกับรายการคำนวณ")
        return []

    def calc_note(self) -> str:
        """Before an export: every item calculated again for the model as it is;
        the text to add to the export's message ('' when all pass)."""
        d = self.data()
        if not any(f.get("rooms") for f in d.get("floors") or []) or B.calc_current(d):
            return ""
        bad, _res = B.recalc_all(d)
        if not bad:
            self._write(d)
            return ""
        self._show_stale(d)
        return (f"\n\n⚠ คำนวณโครงสร้างใหม่ทุกรายการแล้ว ยังไม่ผ่าน {len(bad)} รายการ "
                f"(เช่น {', '.join(m.name for m in bad[:3])}) — แบบนี้ยังใช้ยื่นไม่ได้ "
                "แก้ในแผง «คำนวณโครงสร้าง» ก่อน")

    def _frame_preset(self, preset):
        """โครงเหล็ก / โครงไม้: every roof member's section at once."""
        self._loading = True
        try:
            for k, label in preset.items():
                c = self.steel.get(k)
                if c is not None:
                    i = c.findText(label)
                    if i >= 0:
                        c.setCurrentIndex(i)
        finally:
            self._loading = False
        self._save_settings()

    def schedule(self):
        if not self._loading and self.canvas._drag is None:
            QTimer.singleShot(0, self.refresh)

    # ---- building -------------------------------------------------------------------
    @staticmethod
    def _fingerprint(g) -> tuple:
        """What a built piece is: its name, kind, colour and every vertex (mm) — the same piece built again
        has the same fingerprint, a changed one does not."""
        import hashlib
        h = hashlib.blake2b(digest_size=16)
        h.update(str(getattr(g, "name", "")).encode())
        h.update(str(((g.ext or {}).get(B.EXT_KEY) or {}).get("kind", "")).encode())
        h.update(str((getattr(g, "material", None) or {}).get("color", "")).encode())
        mesh = getattr(g, "mesh", None)
        if mesh is not None:
            for v in getattr(mesh, "vertices", []) or []:
                p_ = v.position
                h.update(f"{round(p_.x() * 1000)},{round(p_.y() * 1000)},{round(p_.z() * 1000)};".encode())
        for ch in getattr(g, "children", []) or []:
            h.update(BuildingPanel._fingerprint(ch)[0].encode())
        return (h.hexdigest(),)

    def _rafter_cap(self) -> None:
        """Show the rafter spacing the model really uses: a minimal roof (ชุด 1–4) takes no more than
        MINI_RAFTER_SP — a larger value is set back in the field and said so, never dropped silently."""
        f = (getattr(self, "fields", None) or {}).get("rafter_sp")
        roof = getattr(self, "roof", None)
        if f is None or roof is None or roof.currentData() not in B.MINIMAL:
            return
        if f.value() > B.MINI_RAFTER_SP + 1e-6:
            f.blockSignals(True)
            f.setValue(B.MINI_RAFTER_SP)
            f.blockSignals(False)
            st = getattr(self, "status", None)
            if st is not None:
                st.setText(f"หลังคามินิมอล: ระยะจันทันไม่เกิน {B.MINI_RAFTER_SP:.2f} ม. — ใช้ {B.MINI_RAFTER_SP:.2f} ม. "
                           "(ใส่ค่าที่น้อยกว่าเพื่อให้จันทันถี่ขึ้น แล้วกด «สร้าง/อัปเดตโมเดล»)")
            self._save_settings()

    def _nordic_defaults(self) -> None:
        """ทรงนอร์ดิก picked: a metal-sheet skin (the usual Nordic roof) and the gable ends boarded — the
        steep pitch and short eaves are kept by the settings themselves."""
        if self.roof.currentData() != "nordic" or not hasattr(self, "tile") or getattr(self, "_loading_roof", False):
            return
        i = self.tile.findData("R7")
        if i >= 0:
            self.tile.setCurrentIndex(i)
        ov = (getattr(self, "fields", {}) or {}).get("overhang")
        if ov is not None:                              # a short eave to start with — free to change after
            ov.setValue(B.NORDIC_OVERHANG)

    def _ask_carport(self, d) -> bool:
        """โรงจอดรถ (owner, 8 Dec «ถามผู้ใช้ว่าต้องการโรงจอดรถหรือไม่ แยกออกจากตัวอาคาร»): asked once, on the
        first build of a house that has not answered yet; True when the answer was saved."""
        st = d.get("settings") or {}
        if "carport" in st or not self.isVisible():
            return False
        import os
        from PySide6.QtWidgets import QApplication
        if os.environ.get("PYTEST_CURRENT_TEST") or QApplication.platformName() in ("offscreen", "minimal"):
            return False                     # nobody to answer (tests, a headless run): no car port, as before
        box = QMessageBox(self)
        box.setWindowTitle(TITLE)
        box.setIcon(QMessageBox.Question)
        box.setText("ต้องการโรงจอดรถหรือไม่?\n\nโรงจอดรถตั้งแยกจากตัวอาคาร (ด้านขวาของบ้าน) "
                    "โครงเหล็กกล่อง หลังคาเมทัลชีท ระแนงไม้เทียม พื้น คสล. — คิดใน BOQ ด้วย\n"
                    "(เปลี่ยนภายหลังได้ที่ «โรงจอดรถ» ในกลุ่มหลังคา)")
        b1 = box.addButton("1 คัน", QMessageBox.AcceptRole)
        b2 = box.addButton("2 คัน", QMessageBox.AcceptRole)
        b3 = box.addButton("3 คัน", QMessageBox.AcceptRole)
        no = box.addButton("ไม่ต้องการ", QMessageBox.RejectRole)
        box.setDefaultButton(no)
        picked = {"ans": "none"}                # the owner, 8 Dec «เลือกที่จอดรถ 1 คัน ไม่แสดงผล»: the answer
        by_text = {"1 คัน": "1", "2 คัน": "2", "3 คัน": "3", "ไม่ต้องการ": "none"}
        for b_, v_ in ((b1, "1"), (b2, "2"), (b3, "3"), (no, "none")):   # is kept from the click itself,
            b_.clicked.connect(lambda _=False, v=v_: picked.__setitem__("ans", v))  # not looked up after
        # the owner, 15 Dec: «ไม่ต้องการ» (RejectRole) — Qt deletes the buttons once the box closes, so nothing
        # is read from them after exec() (that raised «Internal C++ object … already deleted»)
        box.buttonClicked.connect(lambda b: picked.__setitem__("ans", by_text.get(b.text(), picked["ans"])))
        box.exec()
        ans = picked["ans"]
        d.setdefault("settings", {})["carport"] = ans
        self._write(d)
        cb = getattr(self, "combos", {}).get("carport")
        if cb is not None:
            cb.blockSignals(True)
            cb.setCurrentIndex(max(0, cb.findData(ans)))
            cb.blockSignals(False)
        return True

    def build(self, parts, incremental=False):
        from core.history import (CompoundCommand, DeleteGroupCommand,
                                  InsertGroupCommand)
        # a value typed and not yet left (a spin box still in edit) is the one built with (owner 27 Dec
        # «เมื่อมีการแก้ไข ระยะแป และจันทัน ให้ แป และ จันทัน ขยับ ตาม ระยะที่แก้ไข เมื่อกดปุ่ม อัปเดต»)
        for sp_ in (getattr(self, "fields", None) or {}).values():
            try:
                sp_.interpretText()
            except Exception:                        # noqa: BLE001
                pass
        self._save_settings()
        d = self.data()
        merged = []
        if "structure" in parts:
            try:                                     # two column lines a few cm apart become one (owner 27 Dec)
                merged = B.merge_close_lines(d)
                if merged:
                    self._write(d)
                    d = self.data()
            except Exception:                        # noqa: BLE001 - built as it is
                merged = []
            try:                                     # a porch with its steps up to a blank wall gets its door
                from core import wanic_house_gallery as _HG
                if _HG.porch_doors(d):
                    self._write(d)
                    d = self.data()
            except Exception:                        # noqa: BLE001 - built as it is
                pass
        stand_alone = B.stand_alone_job(d)              # a sports dome / boxing camp is a building with no rooms
        if not any(f.get("rooms") for f in d["floors"]) and not stand_alone:
            QMessageBox.information(self, TITLE, "ยังไม่มีห้องในผัง — คลิกบนผังเพื่อ"
                                    "วางห้องก่อน")
            return
        if "structure" in parts and any(f.get("rooms") for f in d["floors"]) and self._ask_carport(d):
            d = self.data()
        designed, redesigned, still_bad = [], [], []
        if "structure" in parts and B.needs_first_design(d):
            # owner, 9 Dec (ข้อ 1): the structure is built the first time already designed to pass — the
            # starting sizes are only a seed; the user's own sizes (a library) are never changed here
            from core import wanic_autodesign as AU
            import copy as _copy
            d2 = _copy.deepcopy(d)
            try:
                designed = AU.design(d2)["lines"]
            except Exception:                        # noqa: BLE001 - the plain sizes then, never a crash
                designed = []
            d2["auto_designed"] = True
            B.recalc_all(d2)                         # stamped: the next build with no change skips the check
            self._write(d2)
            d = self.data()
        elif "structure" in parts and B.auto_pass_due(d):
            # owner, 29 Dec «ต้องการให้โปรแกรมคำนวณให้ผ่านตั้งแต่ครั้งแรกเลย จะได้ไม่ต้องเสียเวลาไปแก้ไขอีก»: a
            # model changed since it last passed (rooms, spans, storeys, roof, loads) is checked on every build and
            # what fails is designed to pass at once (more bars first, then a larger section) — undoable
            from core import wanic_autodesign as AU
            import copy as _copy
            d2 = _copy.deepcopy(d)
            try:
                bad, _r = B.recalc_all(d2)
                if bad:
                    out = AU.design(d2)
                    redesigned = list(out.get("lines") or [])
                    still_bad, _r = B.recalc_all(d2)
                d2["auto_designed"] = True
                self._write(d2)
                d = self.data()
            except Exception:                        # noqa: BLE001 - built as it is, the calc panel shows the rest
                redesigned, still_bad = [], []
        groups, count = B.build(d, parts)
        old = B.generated(self.app.scene, parts, copies=False)   # the user's copies stay
        old += B.generated(self.app.scene, ("rebar",))             # the bars of the old sizes go
        from core import wanic_formwork3d as _F
        forms = B.generated(self.app.scene, (_F.PART,))
        old += forms                    # and the forms of the old plan (owner 26 Dec: they stayed in the old place)
        if getattr(self, "rebar_btn", None) is not None and self.rebar_btn.isChecked():
            self.rebar_btn.blockSignals(True)
            self.rebar_btn.setChecked(False)
            self.rebar_btn.blockSignals(False)
        if not groups and not old:
            self.status.setText("ไม่มีอะไรให้สร้าง")
            return
        mode = B.settings_of(d).get("layer_mode", "name")
        by_layer = B.assign_layers(groups, mode)
        kept = 0
        if incremental and old:
            # keep what is built already and has not changed; take out the changed and the gone, add the new
            have: dict = {}
            for g in old:
                have.setdefault(self._fingerprint(g), []).append(g)
            fresh = []
            for g in groups:
                lst = have.get(self._fingerprint(g))
                if lst:
                    lst.pop()
                    kept += 1
                else:
                    fresh.append(g)
            old = [g for lst in have.values() for g in lst]
            groups = fresh
        stale = {g.layer for g in old if getattr(g, "layer", None)}
        cmds = [DeleteGroupCommand(g) for g in old]
        cmds += [InsertGroupCommand(g) for g in groups]
        cmds.append(_LayersCommand(list(by_layer), stale - set(by_layer)))
        self.app.viewport.history.execute(CompoundCommand(cmds))
        self.app.scene.selection.clear()
        vp = self.app.viewport
        n = getattr(vp, "notify_scene_changed", None)
        if callable(n):
            n()
        vp.update()
        if d.get("model_measure") and d.get("model_measure") != self.data().get("model_measure"):
            self._write(d)                         # the pipes the model laid, for the BOQ (owner 25 Dec)
        if forms and "structure" in parts:
            try:
                self.formwork_view(True)           # the forms shown before: shown again on the new structure
            except Exception:                      # noqa: BLE001
                pass
        stack, skipped = B.stacked(d)
        msg = (f"สร้างเสร็จ {len(stack)} ชั้น — {B.summary(count)}"
               + (f" (แทนของเดิม {len(old)} ชิ้น)" if old and not incremental else ""))
        if incremental:
            msg = (f"อัปเดตเฉพาะส่วนที่เปลี่ยน: คงไว้ {kept} ชิ้น · สร้างใหม่ {len(groups)} ชิ้น · "
                   f"ลบออก {len(old)} ชิ้น")
        if merged:
            msg += ("\nรวมแนวเสาที่ห่างกันไม่ถึง 0.25 ม. เป็นแนวเดียว: " +
                    " · ".join(f"แนว {ax.upper()} {a:.2f} → {b:.2f} ม." for ax, a, b in merged[:6]))
        if designed:
            msg += (f"\nออกแบบให้ผ่านอัตโนมัติครั้งแรก ({len(designed)} รายการ) — ดูผลที่ «ออกแบบโครงสร้าง คสล.» ขั้น 9")
        if redesigned:
            msg += (f"\nโมเดลเปลี่ยน — คำนวณใหม่และปรับให้ผ่านอัตโนมัติแล้ว ({len(redesigned)} รายการ: "
                    + " · ".join(str(t) for t in redesigned[:4]) + (" …" if len(redesigned) > 4 else "")
                    + ") ย้อนกลับได้ด้วยปุ่ม «ย้อน»")
        if still_bad:
            msg += (f"\nยังไม่ผ่าน {len(still_bad)} รายการหลังปรับอัตโนมัติ — ดูแผง «คำนวณโครงสร้าง» (ปุ่ม «แก้ให้ผ่าน»)")
        if skipped:
            msg += (f"\nหมายเหตุ: ข้ามชั้นที่ยังไม่มีห้อง {skipped} ชั้น — ชั้นที่มีห้อง"
                    "เรียงต่อกันจากพื้นดินขึ้นไป")
        self.status.setText(msg)
        f = getattr(vp, "flash_status", None)
        if callable(f):
            f(msg)

    #: Colours of the frame view, by kind (and a ground beam its own).
    FRAME_COLORS = {"footing": (0.70, 0.58, 0.95), "stump": (0.70, 0.58, 0.95),
                    "pile": (0.55, 0.45, 0.85), "column": (0.33, 0.38, 0.46),
                    "slab": (0.62, 0.90, 0.72), "stair": (0.62, 0.90, 0.72),
                    "ground_beam": (0.96, 0.55, 0.18), "beam": (0.24, 0.50, 0.92)}
    FRAME_KINDS = ("footing", "stump", "pile", "column", "beam", "slab", "stair")

    def hide_selected(self) -> None:
        """«ซ่อนวัตถุที่เลือก»: the objects selected in the model disappear
        (hidden, not deleted — undoable, and «แสดงวัตถุที่ซ่อนกลับคืน» puts
        them back where they were)."""
        from core.history import HideCommand
        scene = self.app.scene
        sel = [e for e in list(getattr(scene, "selection", []) or [])
               if hasattr(e, "hidden") or hasattr(e, "attrs")]
        if not sel:
            self.status.setText("ยังไม่ได้เลือกวัตถุ — คลิกเลือกวัตถุในโมเดลก่อน "
                                "แล้วกด «ซ่อนวัตถุที่เลือก»")
            return
        self.app.viewport.history.execute(HideCommand(sel, True))
        self.app.viewport.update()
        self.status.setText(f"ซ่อน {len(sel)} วัตถุแล้ว — กด «แสดงวัตถุที่ซ่อนกลับคืน» "
                            "เพื่อให้กลับมา")

    def show_everything(self) -> None:
        """«แสดงวัตถุที่ซ้อนอยู่»: every object in the model shown again —
        hidden ones (nested in groups too) unhidden, every layer turned on,
        the frame-only view left and the model opaque again."""
        from core.history import HideCommand
        from core.purge import iter_groups
        scene = self.app.scene
        if getattr(self, "frame_btn", None) is not None and self.frame_btn.isChecked():
            self.frame_btn.setChecked(False)          # restores the colours
        hidden = [g for g in iter_groups(scene.groups) if getattr(g, "hidden", False)]
        hidden += [f for f in scene.mesh.faces if f.attrs.get("hidden")]
        if hidden:
            self.app.viewport.history.execute(HideCommand(hidden, hidden=False))
        layers_on = 0
        for ly in getattr(scene, "layers", []) or []:
            if not getattr(ly, "visible", True):
                ly.visible = True
                layers_on += 1
        if getattr(self, "opacity_slider", None) is not None:
            self.opacity_slider.setValue(0)
        scene.version += 1
        win = getattr(self.app, "window", None)
        panel = getattr(getattr(win, "tray", None), "layers", None)
        if panel is not None and hasattr(panel, "refresh"):
            panel.refresh()
        self.app.viewport.update()
        self.status.setText(f"วัตถุที่ซ่อนกลับมาที่เดิมแล้ว {len(hidden)} ชิ้น · "
                            f"เปิดเลเยอร์ {layers_on} ชั้น")

    def sync_copies(self) -> int:
        """The copies in the model → ``data["copies"]`` (the BOQ bills them); written
        only when they changed. Returns how many there are."""
        from core import wanic_copies as CP
        try:
            recs = CP.records(self.app.scene)
        except Exception:                             # noqa: BLE001 - no scene (tests)
            return 0
        d = self.data()
        if (d.get("copies") or []) != recs:
            d["copies"] = recs
            self._write(d)
        return len(recs)

    def open_toggles(self) -> None:
        """เปิด-ปิดโครงสร้าง: a switch for every kind of member (floor by floor) — every material of the model on
        its own layer, the formwork and the bars too (owner, 4 Dec), and two ticks: hide all / show all."""
        from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout as _H, QListWidget, QListWidgetItem,
                                       QVBoxLayout as _V)
        from core.history import HideCommand
        groups = B.generated(self.app.scene, B.VIEW_PARTS)
        if not groups:
            self.status.setText("ยังไม่มีชิ้นส่วนที่สร้างไว้ — กด «สร้าง/อัปเดตโมเดล» ก่อน")
            return
        d = self.data()
        E = B.elements(d)

        def cats_now():
            return B.view_categories(B.generated(self.app.scene, B.VIEW_PARTS), E["H"],
                                     B.floor_lift(E["settings"]), E["n"])
        cats = cats_now()
        dlg = QDialog(self)
        dlg.setWindowTitle("เปิด-ปิดโครงสร้าง")
        lay = _V(dlg)
        head = QLabel("ติ๊กเพื่อแสดง เอาติ๊กออกเพื่อซ่อน — ไม่ได้ลบ แค่การแสดงผล (เลิกทำได้) · "
                      "ไม้แบบ / เหล็กเสริม: ติ๊กเพื่อสร้างและแสดงบนเลเยอร์ของตัวเอง")
        head.setWordWrap(True)
        lay.addWidget(head)
        ticks = _H()
        hide_all = QCheckBox("ซ่อนทั้งหมด")
        show_all = QCheckBox("แสดงทั้งหมด")
        ticks.addWidget(hide_all)
        ticks.addWidget(show_all)
        ticks.addStretch(1)
        lay.addLayout(ticks)
        lst = QListWidget()
        have = {key[0] for key, _l, _g in cats}
        rows = list(cats)
        for part, label in (("formwork", "ไม้แบบ"), ("rebar", "เหล็กเสริม")):
            if part not in have:                         # not built yet: a switch that builds it
                rows.append(((part, None), f"{label} (ยังไม่สร้าง — ติ๊กเพื่อสร้าง)", []))
        for key, label, gs in rows:
            it = QListWidgetItem(f"{label}  ({len(gs)} ชิ้น)" if gs else label)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            shown = any(not getattr(g, "hidden", False) for g in gs)
            it.setCheckState(Qt.Checked if shown else Qt.Unchecked)
            it.setData(Qt.UserRole, key)
            lst.addItem(it)
        lay.addWidget(lst, 1)
        by = {key: gs for key, _l, gs in cats}
        busy = {"on": False}

        def apply(item):
            if busy["on"]:
                return
            key = item.data(Qt.UserRole)
            hide = item.checkState() != Qt.Checked
            # fresh: copies made while the window is open are switched with their kind
            by.update({k: gs for k, _l, gs in cats_now()})
            gs = by.get(key) or []
            if not gs and not hide and key[0] in ("formwork", "rebar"):
                label = "ไม้แบบ" if key[0] == "formwork" else "เหล็กเสริม"
                try:
                    (self.formwork_view if key[0] == "formwork" else self.rebar_view)(True)
                except Exception as e:                   # noqa: BLE001 - say it, never a silent nothing (owner 26 Dec)
                    QMessageBox.warning(dlg, TITLE, f"สร้าง{label}ไม่สำเร็จ: {e}")
                by.update({k: gs for k, _l, gs in cats_now()})
                # the built groups are keyed by kind ((rebar, column) …), not by the (rebar, None) switch
                n_ = sum(len(v) for k, v in by.items() if k and k[0] == key[0])
                busy["on"] = True
                item.setText(f"{label}  ({n_} ชิ้น)" if n_ else f"{label} (ยังไม่สร้าง — ติ๊กเพื่อสร้าง)")
                if not n_:
                    item.setCheckState(Qt.Unchecked)
                busy["on"] = False
                self.app.viewport.update()
                return
            self.app.viewport.history.execute(HideCommand(gs, hide))
            self.app.viewport.update()
        lst.itemChanged.connect(apply)

        def set_all(on):
            busy["on"] = True
            try:
                for i in range(lst.count()):
                    it = lst.item(i)
                    if on and not by.get(it.data(Qt.UserRole)):
                        continue                         # «แสดงทั้งหมด» shows what is built, builds nothing
                    it.setCheckState(Qt.Checked if on else Qt.Unchecked)
                hide_all.setChecked(not on)
                show_all.setChecked(on)
            finally:
                busy["on"] = False
            self.app.viewport.history.execute(HideCommand(B.generated(self.app.scene, B.VIEW_PARTS), not on))
            self.app.viewport.update()
        hide_all.clicked.connect(lambda c: set_all(False) if c else None)
        show_all.clicked.connect(lambda c: set_all(True) if c else None)
        row = _H()
        b3 = QPushButton("ปิด")
        b3.clicked.connect(dlg.accept)
        row.addStretch(1)
        row.addWidget(b3)
        lay.addLayout(row)
        dlg.resize(440, 660)
        dlg.show()
        self._toggle_dialog = dlg
        self._toggle_list = lst
        self._toggle_all = (hide_all, show_all)

    #: the «โปร่งใส» tick's level: as clear as the concrete of the rebar view (RB.CONCRETE_OPACITY 0.22)
    CLEAR_PCT = 78

    def transparent(self, on: bool) -> None:
        """The «🪟 โปร่งใส» tick box: the model clear (CLEAR_PCT, the rebar view's concrete) or solid again."""
        sl = getattr(self, "opacity_slider", None)
        if sl is None:
            self.set_transparency(self.CLEAR_PCT if on else 0)
            return
        if on and sl.value() == 0:
            sl.setValue(self.CLEAR_PCT)
        elif not on and sl.value() != 0:
            sl.setValue(0)

    def set_transparency(self, pct: int) -> None:
        """The model's faces see-through by ``pct`` % (0 = solid)."""
        pct = max(0, min(100, int(pct)))
        chk = getattr(self, "opacity_chk", None)
        if chk is not None and chk.isChecked() != (pct > 0):
            chk.blockSignals(True)
            chk.setChecked(pct > 0)
            chk.blockSignals(False)
        self.app.viewport.model_opacity = 1.0 - pct / 100.0
        if getattr(self, "opacity_label", None) is not None:
            self.opacity_label.setText(f"{pct} %")
        self.app.viewport.update()

    def show_sequence(self) -> None:
        """ก่อสร้างทีละขั้น: the built model put up in the strict build order, piles → roof, floor by floor."""
        self.show_4d("sequence")

    def show_4d(self, mode: str = "plan") -> None:
        """แสดงอาคาร 4D: the built model put up day by day on the project's CPM plan, played over the 3D
        view (core.wanic_4d_view); everything is put back as it was when it closes. ``mode="sequence"``:
        one build step after the other from the piles to the roof (core.wanic_4d.SEQUENCE)."""
        from core.wanic_4d_view import open_player
        if not B.generated(self.app.scene):
            self.status.setText("ยังไม่มีอาคารที่สร้างไว้ — กด «✅ สร้าง/อัปเดตโมเดล» ก่อน แล้วจึงแสดง 4D")
            return
        from PySide6.QtWidgets import QWidget
        vp = self.app.viewport
        if not isinstance(vp, QWidget) or getattr(vp, "camera", None) is None:
            self.status.setText("แสดง 4D ได้ในหน้าต่างโมเดล 3 มิติเท่านั้น")
            return
        pl = open_player(vp, self.data(), mode)
        if mode == "cost":
            self.status.setText(f"💰 5D: {pl.tl.days:.0f} วันทำงาน · งบ {pl.tl.value:,.0f} บาท · "
                                f"{len(pl.tl.pieces)} ชิ้นส่วน — ▶ เล่น / ⏸ หยุด / ลากแถบเวลา · ✕ ปิด")
            return
        if mode == "sequence":
            self.status.setText(f"🏗 ก่อสร้างทีละขั้น {len(pl.tl.steps)} ขั้น จากเสาเข็มถึงหลังคา · "
                                f"{len(pl.tl.pieces)} ชิ้นส่วน — ▶ เล่น / ⏸ หยุด / ลากแถบเวลา · ✕ ปิด")
            return
        self.status.setText(f"🎬 4D: {pl.tl.days:.0f} วันทำงาน · {len(pl.tl.pieces)} ชิ้นส่วน "
                            "— ▶ เล่น / ⏸ หยุด / ลากแถบเวลา · ✕ ปิดแล้วกลับเป็นปกติ")

    def frame_view(self, on: bool) -> None:
        """Show the concrete frame alone, coloured by kind — or the whole
        building again. Undoable, and a rebuild starts from normal colours."""
        from core.history import (CompoundCommand, HideCommand,
                                  SetGroupMaterialCommand)
        groups = B.generated(self.app.scene)
        if not groups:
            self.status.setText("ยังไม่มีชิ้นส่วนที่สร้างไว้ — กด «สร้างทั้งหมด» ก่อน")
            return
        frame, rest, cmds = [], [], []
        for g in groups:
            wb = (g.ext or {}).get(B.EXT_KEY) or {}
            (frame if wb.get("part") == "structure" and
             wb.get("kind") in self.FRAME_KINDS else rest).append(g)
        if on:
            for g in frame:
                wb = g.ext[B.EXT_KEY]
                key = wb.get("kind")
                if key == "beam" and str(wb.get("mark", "")).startswith("GB"):
                    key = "ground_beam"
                ext = dict(g.ext)
                ext["wanic_frame_view"] = {"material": getattr(g, "material", None)}
                g.ext = ext
                cmds.append(SetGroupMaterialCommand(
                    g, {"color": self.FRAME_COLORS.get(key, (0.6, 0.6, 0.6))}))
            cmds.append(HideCommand(rest, True))
            msg = (f"มุมมองโครงสร้าง: {len(frame)} ชิ้น (ซ่อน {len(rest)} ชิ้น) — "
                   "ม่วง ฐานราก/ตอม่อ · ส้ม คานคอดิน · น้ำเงิน คาน · เทา เสา · เขียว พื้น")
        else:
            for g in frame:
                old = ((g.ext or {}).get("wanic_frame_view") or {})
                if old:
                    cmds.append(SetGroupMaterialCommand(g, old.get("material")))
            cmds.append(HideCommand(groups, False))
            msg = "กลับมุมมองปกติ — แสดงทุกชิ้นส่วน"
        self.app.viewport.history.execute(CompoundCommand(cmds))
        self.app.viewport.update()
        self.status.setText(msg)

    def ratio_view(self, on: bool) -> int:
        """The structure painted by its use ratio (on) — or the normal colours and every piece back. Undoable;
        returns how many pieces were painted."""
        from core import wanic_calc as C
        from core import wanic_struct_summary as S
        from core.history import CompoundCommand, HideCommand, SetGroupMaterialCommand
        groups = B.generated(self.app.scene)
        if not groups:
            self.status.setText("ยังไม่มีชิ้นส่วนที่สร้างไว้ — กด «สร้าง/อัปเดตโมเดล» ก่อน")
            return 0
        cmds = []
        if on:
            res = C.analyse(self.data())
            cols = S.ratio_colours(groups, res)
            shown = [g for g in groups if id(g) in cols]
            for g in shown:
                ext = dict(g.ext)
                ext.setdefault("wanic_ratio_view", {"material": getattr(g, "material", None)})
                g.ext = ext
                cmds.append(SetGroupMaterialCommand(g, {"color": cols[id(g)][0]}))
            cmds.append(HideCommand([g for g in groups if id(g) not in cols], True))
            bad = sum(1 for v in cols.values() if v[1] is not None and v[1] > 1.0 + 1e-9)
            msg = (f"อัตราส่วนการใช้งาน: {len(shown)} ชิ้น · " +
                   (f"แดง ไม่ผ่าน {bad} ชิ้น — กด «คำนวณโครงสร้างใหม่ทุกรายการ»" if bad else "ผ่านทุกชิ้น") +
                   " · เขียว ≤0.50 · เขียวอ่อน ≤0.70 · เหลือง ≤0.90 · ส้ม ≤1.00 · แดง >1.00 · เทา ไม่มีผลคำนวณ")
            n = len(shown)
        else:
            for g in groups:
                old = (g.ext or {}).get("wanic_ratio_view")
                if old:
                    cmds.append(SetGroupMaterialCommand(g, old.get("material")))
                    ext = dict(g.ext)
                    ext.pop("wanic_ratio_view", None)
                    g.ext = ext
            cmds.append(HideCommand(groups, False))
            msg = "กลับมุมมองปกติ — แสดงทุกชิ้นส่วน"
            n = 0
        self.app.viewport.history.execute(CompoundCommand(cmds))
        self.app.viewport.update()
        self.status.setText(msg)
        return n

    def moment_view(self, on: bool) -> int:
        """The beams' moment / shear diagrams on the model (on, in the chosen case) — or none. Undoable; returns how
        many diagram pieces show. The frame view comes on with them so the beams are seen."""
        from core import wanic_calc as C
        from core import wanic_moment3d as M3
        from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand
        scene = self.app.scene
        cmds = [DeleteGroupCommand(g) for g in B.generated(scene, (M3.PART,))]
        n = 0
        if on:
            if not B.generated(scene):
                self.status.setText("ยังไม่มีโครงสร้างที่สร้างไว้ — กด «สร้าง/อัปเดตโมเดล» ก่อน")
                return 0
            d = self.data()
            groups, info = M3.diagram_groups(d, C.analyse(d), self.diag_case.currentData() or "U",
                                             self.diag_kind.currentData() or "M")
            cmds += [InsertGroupCommand(g) for g in groups]
            n = len(groups)
            msg = M3.status_text(info)
        else:
            msg = "ลบแผนภาพบนโมเดลแล้ว"
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
        if on and not self.frame_btn.isChecked():
            self.frame_btn.setChecked(True)
        self.app.viewport.update()
        self.status.setText(msg)
        return n

    def selected_pieces(self) -> list:
        """The generated pieces behind what is selected in the model: a selected group itself, or the generated
        group whose mesh holds a selected face / edge."""
        scene = self.app.scene
        sel = list(getattr(scene, "selection", None) or [])
        last = getattr(scene, "last_selected", None)
        if last in sel:                                 # the last click first
            sel.remove(last)
            sel.insert(0, last)
        gen = B.generated(scene)
        ids = {id(g) for g in gen}
        out = []
        for ent in sel:
            g = ent if id(ent) in ids else None
            if g is None:
                for h in gen:
                    try:
                        m = h.mesh
                        if ent in getattr(m, "faces", ()) or ent in getattr(m, "edges", ()):
                            g = h
                            break
                    except Exception:                   # noqa: BLE001 - a group with no mesh
                        continue
            if g is not None and g not in out:
                out.append(g)
        return out

    def piece_result(self) -> str:
        """«ผลคำนวณชิ้นที่เลือก»: what the calculation says about the selected piece(s), in a window; returns the
        text (also when nothing is selected — then the hint)."""
        from core import wanic_calc as C
        from core import wanic_struct_summary as S
        pieces = self.selected_pieces()
        if not pieces:
            txt = "ยังไม่ได้เลือกชิ้นส่วน — คลิกเสา คาน พื้น ฐานราก บันได หรือโครงหลังคาในโมเดลก่อน แล้วกดปุ่มนี้อีกครั้ง"
            self.status.setText(txt)
            return txt
        res = C.analyse(self.data())
        txt = "\n\n".join(S.piece_report((g.ext or {}).get(B.EXT_KEY) or {}, S.centre_of(g), res)
                           for g in pieces[:6])
        if len(pieces) > 6:
            txt += f"\n\n… เลือกไว้อีก {len(pieces) - 6} ชิ้น (แสดง 6 ชิ้นแรก)"
        self.status.setText(txt.split("\n")[1] if "\n" in txt else txt)
        if not getattr(self, "_quiet_dialogs", False):
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QVBoxLayout
            dlg = QDialog(self)
            dlg.setWindowTitle("ผลคำนวณชิ้นที่เลือก")
            lay = QVBoxLayout(dlg)
            view = QPlainTextEdit(txt)
            view.setReadOnly(True)
            lay.addWidget(view)
            bb = QDialogButtonBox()
            bb.addButton("ปิด", QDialogButtonBox.RejectRole)
            copy = bb.addButton("คัดลอก", QDialogButtonBox.ActionRole)
            copy.clicked.connect(lambda: __import__("PySide6.QtWidgets", fromlist=["QApplication"])
                                 .QApplication.clipboard().setText(txt))
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            dlg.resize(620, 480)
            dlg.exec()
        return txt

    def struct_summary(self) -> None:
        """The summary window of one analysis of the model (wanic_struct_summary)."""
        from core import wanic_calc as C
        from plugins.wanic_struct_summary_ui import StructSummaryDialog
        d = self.data()
        dlg = StructSummaryDialog(d, C.analyse(d), B.generated(self.app.scene), self,
                                  paint=lambda on: self.ratio_btn.setChecked(on))
        dlg.exec()

    def rebar_view(self, on: bool) -> int:
        """The bars inside the concrete (on) — or the concrete solid again and the bars gone.
        Undoable; returns how many bar groups show."""
        from core import wanic_rebar3d as RB
        from core.history import (CompoundCommand, DeleteGroupCommand, InsertGroupCommand,
                                  SetGroupMaterialCommand)
        scene = self.app.scene
        groups = B.generated(scene)
        cmds = [DeleteGroupCommand(g) for g in B.generated(scene, (RB.PART,))]
        conc = [g for g in groups if ((g.ext or {}).get(B.EXT_KEY) or {}).get("part") == "structure"
                and ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") in RB.CONCRETE_KINDS]
        n = 0
        if on:
            if not conc:
                self.status.setText("ยังไม่มีโครงสร้างที่สร้างไว้ — กด «สร้าง/อัปเดตโมเดล» ก่อน")
                return 0
            bars = RB.rebar_groups(self.data())
            for g in conc:
                ext = dict(g.ext)
                ext.setdefault("wanic_rebar_view", {"material": getattr(g, "material", None)})
                g.ext = ext
                mat = dict(getattr(g, "material", None) or {"color": (0.75, 0.75, 0.72)})
                mat["opacity"] = RB.CONCRETE_OPACITY
                cmds.append(SetGroupMaterialCommand(g, mat))
            cmds += [InsertGroupCommand(g) for g in bars]
            n = len(bars)
            msg = (f"แสดงเหล็กเสริม {n} กลุ่ม — คอนกรีตโปร่งแสง · แดง เหล็กยืน/เหล็กบน-ล่าง · "
                   "ส้ม เหล็กปลอก · น้ำตาล ตะแกรงฐานราก/พื้น (ตามเบอร์ในรายการคำนวณ)")
        else:
            for g in conc:
                old = (g.ext or {}).get("wanic_rebar_view")
                if old is not None:
                    cmds.append(SetGroupMaterialCommand(g, old.get("material")))
                    ext = dict(g.ext)
                    ext.pop("wanic_rebar_view", None)
                    g.ext = ext
            msg = "ซ่อนเหล็กเสริมแล้ว — คอนกรีตทึบตามเดิม"
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
        self.app.viewport.update()
        self.status.setText(msg)
        return n

    def open_pdf_plan(self, path=None):
        """แปลน PDF → the floors, rooms, doors and windows of this building, then the model built."""
        from PySide6.QtWidgets import QFileDialog
        from core import wanic_pdfplan as PP
        if path is None:
            path, _f = QFileDialog.getOpenFileName(self, "นำเข้าแบบแปลน PDF / DXF / DWG", "",
                                                   "แบบแปลน (*.pdf *.dxf *.dwg);;PDF (*.pdf);;DXF / DWG (*.dxf *.dwg)")
            if not path:
                return None
        src = path
        try:
            if str(path).lower().endswith((".dxf", ".dwg")):
                from core import wanic_cadplan as CP     # CAD: each drawing a page at its exact scale
                path, pages = CP.read(path)
            else:
                pages = PP.read(path)
        except Exception as e:                           # noqa: BLE001 - shown, never a crash
            QMessageBox.warning(self, TITLE, f"อ่านไฟล์ {os.path.basename(str(src))} ไม่ได้: {e}")
            return None
        dlg = PdfPlanDialog(self, path, pages)
        if not os.environ.get("WANIC_OFFLINE") and dlg.exec() != QDialog.Accepted:
            return None
        try:
            d = PP.to_building(dlg.pages, self.data(), dlg.assign())
            PP.apply_spec(d, dlg.spec_values())
        except ValueError as e:
            QMessageBox.warning(self, TITLE, str(e))
            return None
        # แบบต้นฉบับไม่สมบูรณ์ (owner, 3 Dec): the program makes what is missing, and says what
        from core import wanic_import_fill as IF
        kind = os.path.splitext(str(src))[1].lstrip(".").upper() or "PDF"
        added = IF.complete(d, dlg.pages, getattr(dlg, "roof_found", None), kind)
        # ขนาดที่แบบไม่ได้เขียนเป็นตัวเลข (owner, 3 Dec): estimated close, said, sized for good by the calculation
        try:
            from core import wanic_estimate as ES
            sf_ = getattr(dlg, "spec_found", None) or {}
            found_ = set(sf_) | set(getattr(dlg, "spec_extra", None) or {})
            found_ |= {str(r[0]) for r in ((sf_.get("sections") or {}).get("value") or [])}
            for ln in ES.estimate_missing(d, found_):
                added.append({"kind": "estimate", "floor": None, "what": ln.split(" (")[0], "detail": ln,
                              "style": None})
            d.setdefault("drawing_info", {})["import_added"] = added
        except Exception:                                # noqa: BLE001 - the import stands without the estimate
            pass
        self.import_added = added
        self._write(d)
        self.floor = 0
        try:
            self.build(("structure", "roof"))
        except Exception:                                # noqa: BLE001 - the model follows on the next build
            pass
        # สร้าง 3D จากเสาเข็มถึงหลังคา (owner, 3 Dec): the model just made goes up step by step, floor by floor
        if not os.environ.get("WANIC_OFFLINE"):
            try:
                self.show_4d("sequence")
            except Exception:                            # noqa: BLE001 - the model is there either way
                pass
        if added:
            msg = IF.report(added, kind)
            if not os.environ.get("WANIC_OFFLINE"):
                box = QMessageBox(QMessageBox.Information, TITLE, msg.split("\n")[0], QMessageBox.Ok, self)
                box.setInformativeText("\n".join(msg.split("\n")[1:]))
                box.exec()
        n = sum(len(f["rooms"]) for f in d["floors"])
        n_fix = sum(1 for a in added if a["kind"] == "fix")
        head = " · ".join(x for x in ((f"สร้างเพิ่ม {len(added) - n_fix} รายการ" if len(added) > n_fix else ""),
                                       (f"แก้ไขให้แล้ว {n_fix} รายการ" if n_fix else "")) if x)
        self.status.setText((f"ไฟล์ไม่สมบูรณ์ — {head} (ดูหมายเหตุ BOQ) · " if added else "") +
                            f"นำเข้าแบบแปลน {kind}: {len(d['floors'])} ชั้น · {n} ห้อง — สร้างโมเดลแล้ว "
                            "คำนวณโครงสร้าง / BOQ / ส่งออกแบบ ได้ทันที (ความสูงชั้นและวัสดุตั้งได้ในแผงนี้)")
        return d

    def formwork_view(self, on: bool) -> int:
        """The formwork (on) on its own layer «ไม้แบบ» — or gone. Undoable; returns how many groups show."""
        from core import wanic_formwork3d as F
        from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand
        scene = self.app.scene
        cmds = [DeleteGroupCommand(g) for g in B.generated(scene, (F.PART,))]
        n = 0
        if on:
            gs = F.groups(self.data())
            if not gs:
                self.status.setText("ยังไม่มีโครงสร้าง — กด «สร้าง/อัปเดตโมเดล» ก่อน")
                return 0
            cmds += [InsertGroupCommand(g) for g in gs]
            cmds.append(_LayersCommand(["ไม้แบบ"], set()))
            q = F.quantities(self.data())
            n = len(gs)
            msg = (f"ไม้แบบ {q['area']:,.2f} ตร.ม. · " + " · ".join(f"{nm} {v:,.2f} {u}" for nm, v, u in q["materials"])
                   + f" · ไม้ค้ำยัน {q['props']:,.0f} ต้น (หลักเกณฑ์ราคากลาง 2569 ข้อ 3.1)")
        else:
            msg = "ซ่อนไม้แบบแล้ว"
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
        self.app.viewport.update()
        self.status.setText(msg)
        return n

    def look(self, key: str) -> None:
        """A standard view of the model; elevations and the plan in
        parallel projection, like a drawing."""
        cam = getattr(self.app.viewport, "camera", None)
        if cam is None:
            return
        cam.set_view(key)
        if hasattr(cam, "set_projection"):
            cam.set_projection("perspective" if key == "iso" else "parallel")
        win = getattr(self.app, "window", None)
        fit = getattr(win, "_on_zoom_extents", None)
        if callable(fit):
            fit()
        self.app.viewport.update()

    def remove_built(self):
        from core.history import CompoundCommand, DeleteGroupCommand
        old = B.generated(self.app.scene)
        if not old:
            self.status.setText("ยังไม่มีชิ้นส่วนที่สร้างไว้")
            return
        self.app.viewport.history.execute(
            CompoundCommand([DeleteGroupCommand(g) for g in old]))
        self.app.viewport.update()
        self.status.setText(f"ลบแล้ว {len(old)} ชิ้น (กด Undo เพื่อเอากลับ)")

    def send_rates(self):
        from core.history import SetPluginDataCommand
        from core.wanic_takeoff import default_data as tk_default
        scene = self.app.scene
        cur = (getattr(scene, "plugin_data", {}) or {}).get(B.TAKEOFF_KEY)
        import json
        tk = json.loads(json.dumps(cur)) if cur else tk_default()
        tk.setdefault("rates", [])
        have = {(r.get("by"), r.get("value"), r.get("qty"), r.get("desc"))
                for r in tk["rates"]}
        added = 0
        for r in B.takeoff_rates(self.data()):
            k = (r["by"], r["value"], r["qty"], r["desc"])
            if k in have:
                continue
            r["id"] = f"wb{len(tk['rates']) + 1}_{added}"
            tk["rates"].append(r)
            added += 1
        self.app.viewport.history.execute(
            SetPluginDataCommand(B.TAKEOFF_KEY, tk))
        vp = self.app.viewport
        n = getattr(vp, "notify_scene_changed", None)
        if callable(n):
            n()
        self.status.setText(f"เพิ่มรายการราคา {added} รายการในแท็บ «ถอดปริมาณ» "
                            "แล้ว — กรอกราคาวัสดุ/ค่าแรงต่อหน่วยที่นั่น")
        win = self.app.window
        dock = None
        for name, dk in (getattr(win, "extension_panels", lambda: {})()
                         or {}).items():
            if name.endswith(B.TAKEOFF_KEY):
                dock = dk
        if dock is not None:
            try:
                win.set_tray_shown(dock, True)
                dock.raise_()
            except Exception:
                pass


def _join_tray(window, dock) -> None:
    tray = getattr(window, "tray", None)
    try:
        if (tray is None or dock.isFloating() or dock.isHidden()
                or window.tabifiedDockWidgets(dock)
                or window.dockWidgetArea(dock) != window.dockWidgetArea(tray)):
            return
        window.tabifyDockWidget(tray, dock)
        tray.raise_()
    except Exception:
        pass


def setup(app) -> None:
    try:                                   # saves start in Documents\WANICNSURVEY, not Program Files
        from core import wanic_savedir
        wanic_savedir.ensure()
    except Exception:
        pass
    panel = BuildingPanel(app)
    from core import wanic_tabs
    dock = app.add_panel(TITLE, panel, icon=wanic_tabs.icon_key(TITLE))
    app.window._wanic_building = panel
    app.on_document_changed(panel.schedule)

    def show():
        app.show_panel(dock)
        dock.raise_()
        panel.refresh()
        QTimer.singleShot(0, panel.canvas.fit)

    app.add_menu_action("WANIC ออกแบบอาคาร…", show,
                        tip="วางผังห้อง แล้วสร้างฐานราก เสา คาน พื้น ผนัง "
                            "และโครงหลังคาอัตโนมัติ")
    QTimer.singleShot(0, lambda: _join_tray(app.window, dock))
    QTimer.singleShot(0, lambda: _downloads_corner(app.window))


def _downloads_corner(win) -> None:
    """The download count in the top-right corner of the main window
    (beside the menus): every release's installer downloads from GitHub,
    and the latest release's. Read off the UI thread; the last answer is
    kept so the corner still shows it offline. A newer release is only
    announced (ติดต่อผู้พัฒนาเพื่อรับรุ่นใหม่) — no download from here."""
    import threading

    from PySide6.QtCore import QSettings
    if win is None or getattr(win, "_wanic_downloads", None) is not None:
        return
    bar = win.menuBar() if hasattr(win, "menuBar") else None
    if bar is None:
        return
    lab = QLabel()
    lab.setObjectName("wanicDownloads")
    lab.setTextFormat(Qt.RichText)
    lab.setStyleSheet("QLabel#wanicDownloads{background:#0F2A44;color:#FFFFFF;"
                      "border-radius:9px;padding:2px 10px;margin:2px 6px;}")
    st = QSettings("WANICNSURVEY", "downloads")
    cached = None
    try:
        raw = st.value("cache")
        cached = json.loads(raw) if raw else None
    except Exception:                               # noqa: BLE001
        cached = None
    lab.setText(WD.text(cached, offline=bool(cached)))
    lab.setToolTip(WD.tooltip(cached))
    bar.setCornerWidget(lab, Qt.TopRightCorner)
    lab.show()
    win._wanic_downloads = lab
    if os.environ.get("WANIC_OFFLINE"):
        return
    box = {"busy": False}
    marks = QSettings(*WD.SETTINGS)
    timer = QTimer(lab)

    def start(count):
        # fresh numbers each time the program opens and every 10 minutes;
        # this opening counted once (a computer once, ever)
        if box["busy"]:
            return
        box.update(busy=True, info=None, done=False)
        ver = WD.version() if count else ""

        def work():
            try:
                if ver:
                    WD.ping(marks, ver, opening=False)
                box["info"] = WD.fetch()
            except Exception as e:                  # noqa: BLE001 -- offline
                box["error"] = str(e)
            box["done"] = True
        threading.Thread(target=work, daemon=True).start()
        timer.start(500)

    def poll():
        if not box.get("done"):
            return
        timer.stop()
        box["busy"] = False
        info = box.get("info")
        if info:
            lab.setText(WD.text(info, version=WD.version()))
            lab.setToolTip(WD.tooltip(info))
            try:
                st.setValue("cache", json.dumps(info))
            except Exception:                       # noqa: BLE001
                pass
    timer.timeout.connect(poll)
    start(True)
    again = QTimer(lab)
    again.timeout.connect(lambda: start(False))
    again.start(10 * 60 * 1000)
