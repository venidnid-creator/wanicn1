# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""The small toolbar icons of the document editor and the spreadsheet, drawn here with QPainter (no
picture files, no borrowed icon set) in the colour of the toolbar's text, so they suit every theme."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

SIZE = 20          # logical size; drawn at twice that for sharp screens
ACCENT = "#E0A800"


def _pen(p: QPainter, color, w=1.6):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)


def _lines(p, x0, x1s, ys):
    for x1, y in zip(x1s, ys):
        p.drawLine(QPointF(x0, y), QPointF(x1, y))


def _page(p, c):
    path = QPainterPath()
    path.moveTo(5, 2.5)
    path.lineTo(12.5, 2.5)
    path.lineTo(16, 6)
    path.lineTo(16, 17.5)
    path.lineTo(5, 17.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawPolyline(QPolygonF([QPointF(12.5, 2.5), QPointF(12.5, 6), QPointF(16, 6)]))


def _arrow(p, x0, y0, x1, y1, head=3.0):
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    import math
    a = math.atan2(y1 - y0, x1 - x0)
    for s in (0.55, -0.55):
        p.drawLine(QPointF(x1, y1), QPointF(x1 - head * math.cos(a + s), y1 - head * math.sin(a + s)))


def _letter(p, c, text, bold=False, italic=False, size=12, rect=QRectF(0, 0, SIZE, SIZE), family="Arial"):
    f = QFont(family)
    f.setPixelSize(size)
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(QColor(c))
    p.drawText(rect, Qt.AlignCenter, text)


def _draw(p: QPainter, name: str, c: str):
    _pen(p, c)
    if name == "new":
        _page(p, c)
    elif name == "open":
        p.drawPolyline(QPolygonF([QPointF(2.5, 16), QPointF(2.5, 4), QPointF(7, 4), QPointF(8.5, 6),
                                  QPointF(15, 6), QPointF(15, 8.5)]))
        p.drawPolygon(QPolygonF([QPointF(2.5, 16), QPointF(5.5, 8.5), QPointF(18, 8.5), QPointF(15, 16)]))
    elif name == "save":
        p.drawRoundedRect(QRectF(3, 3, 14, 14), 1.5, 1.5)
        p.drawRect(QRectF(6, 3, 8, 4.5))
        p.drawRect(QRectF(5.5, 11, 9, 6))
    elif name == "pdf":
        _page(p, c)
        _letter(p, "#C62828", "PDF", True, size=6, rect=QRectF(4, 8, 13, 8))
    elif name == "preview":
        _page(p, c)
        p.drawEllipse(QPointF(10, 11), 3, 3)
        p.drawLine(QPointF(12.2, 13.2), QPointF(15, 16))
    elif name == "print":
        p.drawRect(QRectF(6, 2.5, 8, 5))
        p.drawRoundedRect(QRectF(2.5, 7.5, 15, 7), 1.5, 1.5)
        p.drawRect(QRectF(6, 12, 8, 5.5))
    elif name == "cut":
        p.drawEllipse(QPointF(6, 15), 2.3, 2.3)
        p.drawEllipse(QPointF(14, 15), 2.3, 2.3)
        p.drawLine(QPointF(7.5, 13.2), QPointF(14, 3))
        p.drawLine(QPointF(12.5, 13.2), QPointF(6, 3))
    elif name == "copy":
        p.drawRoundedRect(QRectF(3, 3, 9, 11), 1, 1)
        p.drawRoundedRect(QRectF(8, 6.5, 9, 11), 1, 1)
    elif name == "paste":
        p.drawRoundedRect(QRectF(3.5, 4, 11, 13.5), 1, 1)
        p.drawRect(QRectF(6.5, 2.5, 5, 3))
        p.drawRect(QRectF(9, 9, 8, 9))
    elif name == "paste_text":
        p.drawRoundedRect(QRectF(3.5, 4, 11, 13.5), 1, 1)
        p.drawRect(QRectF(6.5, 2.5, 5, 3))
        _letter(p, c, "T", True, size=9, rect=QRectF(3.5, 6, 11, 11))
    elif name in ("undo", "redo"):
        path = QPainterPath()
        if name == "undo":
            path.moveTo(5, 8)
            path.cubicTo(9, 4, 17, 5, 16, 12)
            path.cubicTo(15.5, 15, 13, 16, 11, 16)
            p.drawPath(path)
            p.drawPolyline(QPolygonF([QPointF(5, 3.5), QPointF(5, 8), QPointF(9.5, 8)]))
        else:
            path.moveTo(15, 8)
            path.cubicTo(11, 4, 3, 5, 4, 12)
            path.cubicTo(4.5, 15, 7, 16, 9, 16)
            p.drawPath(path)
            p.drawPolyline(QPolygonF([QPointF(15, 3.5), QPointF(15, 8), QPointF(10.5, 8)]))
    elif name == "find":
        p.drawEllipse(QPointF(8.5, 8.5), 5, 5)
        _pen(p, c, 2.4)
        p.drawLine(QPointF(12.3, 12.3), QPointF(17, 17))
    elif name == "replace":
        p.drawEllipse(QPointF(7, 7), 4, 4)
        p.drawLine(QPointF(10, 10), QPointF(12.5, 12.5))
        _pen(p, ACCENT, 1.6)
        _arrow(p, 10, 16.5, 17.5, 16.5, 2.5)
    elif name.startswith("align_"):
        k = name[-1]
        widths = (14, 10, 14, 8)
        for i, w in enumerate(widths):
            y = 4.5 + i * 3.7
            w = 14 if k == "j" else w
            x0 = {"l": 3, "c": 10 - w / 2, "r": 17 - w, "j": 3}[k]
            p.drawLine(QPointF(x0, y), QPointF(x0 + w, y))
    elif name == "bold":
        _letter(p, c, "B", True, size=14)
    elif name == "italic":
        _letter(p, c, "I", False, True, size=14)
    elif name == "underline":
        _letter(p, c, "U", size=12, rect=QRectF(0, -2, SIZE, SIZE))
        _pen(p, c)
        p.drawLine(QPointF(5, 17), QPointF(15, 17))
    elif name == "strike":
        _letter(p, c, "S", size=13)
        _pen(p, c)
        p.drawLine(QPointF(3.5, 10), QPointF(16.5, 10))
    elif name == "sup":
        _letter(p, c, "x", size=12, rect=QRectF(0, 3, 14, 16))
        _letter(p, c, "2", size=7, rect=QRectF(11, 1, 8, 9))
    elif name == "sub":
        _letter(p, c, "x", size=12, rect=QRectF(0, 0, 14, 16))
        _letter(p, c, "2", size=7, rect=QRectF(11, 10, 8, 9))
    elif name == "clear":
        _letter(p, c, "T", True, size=13, rect=QRectF(0, -1, 15, 18))
        _pen(p, "#D32F2F", 1.8)
        p.drawLine(QPointF(11, 11), QPointF(17, 17))
        p.drawLine(QPointF(17, 11), QPointF(11, 17))
    elif name in ("ol", "ul"):
        for i in range(3):
            y = 5 + i * 5
            p.drawLine(QPointF(8, y), QPointF(17, y))
            if name == "ul":
                p.setBrush(QColor(c))
                p.drawEllipse(QPointF(4.2, y), 1.2, 1.2)
                p.setBrush(Qt.NoBrush)
            else:
                _letter(p, c, str(i + 1), size=6, rect=QRectF(1, y - 4, 6, 8))
                _pen(p, c)
    elif name in ("indent", "outdent"):
        _lines(p, 9, (17, 17, 17), (6, 10, 14))
        _lines(p, 3, (17, 17), (2.5, 17.5))
        _pen(p, ACCENT, 1.6)
        if name == "indent":
            _arrow(p, 2.5, 10, 7, 10, 2.2)
        else:
            _arrow(p, 7, 10, 2.5, 10, 2.2)
    elif name == "quote":
        _letter(p, c, "\u201C", True, size=20, rect=QRectF(0, 2, SIZE, SIZE))
    elif name == "table":
        p.drawRect(QRectF(2.5, 3.5, 15, 13))
        p.drawLine(QPointF(2.5, 7.8), QPointF(17.5, 7.8))
        p.drawLine(QPointF(2.5, 12.2), QPointF(17.5, 12.2))
        p.drawLine(QPointF(7.5, 3.5), QPointF(7.5, 16.5))
        p.drawLine(QPointF(12.5, 3.5), QPointF(12.5, 16.5))
    elif name == "image":
        p.drawRoundedRect(QRectF(2.5, 3.5, 15, 13), 1.2, 1.2)
        p.drawPolyline(QPolygonF([QPointF(3.5, 15), QPointF(8, 9.5), QPointF(11, 12.5), QPointF(13, 10.5),
                                  QPointF(16.5, 15)]))
        p.drawEllipse(QPointF(13, 7), 1.4, 1.4)
    elif name == "pagebreak":
        _lines(p, 4, (16, 16), (3.5, 16.5))
        p.drawLine(QPointF(4, 3.5), QPointF(4, 7))
        p.drawLine(QPointF(16, 3.5), QPointF(16, 7))
        p.drawLine(QPointF(4, 13), QPointF(4, 16.5))
        p.drawLine(QPointF(16, 13), QPointF(16, 16.5))
        pen = QPen(QColor(ACCENT), 1.4, Qt.DashLine)
        p.setPen(pen)
        p.drawLine(QPointF(2, 10), QPointF(18, 10))
    elif name == "date":
        p.drawRoundedRect(QRectF(3, 4, 14, 13), 1.2, 1.2)
        p.drawLine(QPointF(3, 8), QPointF(17, 8))
        p.drawLine(QPointF(7, 2.5), QPointF(7, 5.5))
        p.drawLine(QPointF(13, 2.5), QPointF(13, 5.5))
    elif name == "symbol":
        _letter(p, c, "Ω", size=14)
    elif name == "thai":
        _letter(p, c, "๑๒", True, size=13, family="Laksaman")
    elif name == "row":
        p.drawRect(QRectF(2.5, 7, 15, 6))
        _lines(p, 2.5, (17.5, 17.5), (3.5, 16.5))
        _pen(p, ACCENT, 2)
        p.drawLine(QPointF(10, 8.5), QPointF(10, 11.5))
        p.drawLine(QPointF(8.5, 10), QPointF(11.5, 10))
    elif name == "column":
        p.drawRect(QRectF(7, 2.5, 6, 15))
        p.drawLine(QPointF(3.5, 2.5), QPointF(3.5, 17.5))
        p.drawLine(QPointF(16.5, 2.5), QPointF(16.5, 17.5))
        _pen(p, ACCENT, 2)
        p.drawLine(QPointF(10, 8.5), QPointF(10, 11.5))
        p.drawLine(QPointF(8.5, 10), QPointF(11.5, 10))
    elif name == "del_row":
        p.drawRect(QRectF(2.5, 7, 15, 6))
        _pen(p, "#D32F2F", 2)
        p.drawLine(QPointF(7.5, 10), QPointF(12.5, 10))
    elif name == "merge":
        p.drawRect(QRectF(2.5, 4, 15, 12))
        pen = QPen(QColor(c), 1, Qt.DotLine)
        p.setPen(pen)
        p.drawLine(QPointF(10, 4), QPointF(10, 16))
        _pen(p, ACCENT, 1.6)
        _arrow(p, 4, 10, 8.5, 10, 2)
        _arrow(p, 16, 10, 11.5, 10, 2)
    elif name in ("sort_az", "sort_za"):
        top, bot = ("A", "Z") if name == "sort_az" else ("Z", "A")
        _letter(p, c, top, True, size=8, rect=QRectF(1, 1, 10, 9))
        _letter(p, c, bot, True, size=8, rect=QRectF(1, 10, 10, 9))
        _pen(p, ACCENT, 1.6)
        _arrow(p, 14.5, 3, 14.5, 17, 2.5)
    elif name == "sum":
        _letter(p, c, "Σ", True, size=16)
    elif name == "fx":
        _letter(p, c, "fx", False, True, size=12)
    elif name == "comma":
        _letter(p, c, "0,0", True, size=9)
    elif name == "percent":
        _letter(p, c, "%", True, size=14)
    elif name == "fill_down":
        p.drawRect(QRectF(4, 2.5, 12, 5))
        _pen(p, ACCENT, 1.8)
        _arrow(p, 10, 8.5, 10, 17, 3)
    elif name == "erase":
        path = QPainterPath()
        path.moveTo(3, 13)
        path.lineTo(10, 6)
        path.lineTo(16, 12)
        path.lineTo(12, 16)
        path.lineTo(6, 16)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(6.5, 9.5), QPointF(12.5, 15.5))
    elif name == "autofit":
        p.drawLine(QPointF(3, 3), QPointF(3, 17))
        p.drawLine(QPointF(17, 3), QPointF(17, 17))
        _pen(p, ACCENT, 1.6)
        _arrow(p, 10, 10, 4.5, 10, 2.2)
        _arrow(p, 10, 10, 15.5, 10, 2.2)
    elif name == "wrap":
        _lines(p, 3, (17, 11), (5, 15))
        path = QPainterPath()
        path.moveTo(3, 10)
        path.lineTo(14, 10)
        path.cubicTo(18, 10, 18, 15, 14, 15)
        p.drawPath(path)
    elif name == "border":
        p.drawRect(QRectF(3, 3, 14, 14))
        pen = QPen(QColor(c), 1, Qt.DotLine)
        p.setPen(pen)
        p.drawLine(QPointF(10, 3), QPointF(10, 17))
        p.drawLine(QPointF(3, 10), QPointF(17, 10))
    else:
        _letter(p, c, "?", size=12)


def icon(name: str, color: str = "#333333") -> QIcon:
    pm = QPixmap(SIZE * 2, SIZE * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    _draw(p, name, color)
    p.end()
    return QIcon(pm)


def color_icon(kind: str, color, text_color: str = "#333333") -> QIcon:
    """«A» over a bar of the chosen colour (text colour), or a marker over it (background colour)."""
    pm = QPixmap(SIZE * 2, SIZE * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if kind == "fg":
        _letter(p, text_color, "A", True, size=13, rect=QRectF(0, -2, SIZE, 17))
    else:
        _pen(p, text_color, 1.4)
        path = QPainterPath()
        path.moveTo(6, 12)
        path.lineTo(11, 3)
        path.lineTo(15, 5)
        path.lineTo(10, 14)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(6, 12), QPointF(5, 14.5))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRect(QRectF(2.5, 15.5, 15, 3.5))
    p.end()
    return QIcon(pm)


NAMES = ("new", "open", "save", "pdf", "preview", "print", "cut", "copy", "paste", "paste_text", "undo", "redo",
         "find", "replace", "align_l", "align_c", "align_r", "align_j", "bold", "italic", "underline", "strike",
         "sup", "sub", "clear", "ol", "ul", "indent", "outdent", "quote", "table", "image", "pagebreak", "date",
         "symbol", "thai", "row", "column", "del_row", "merge", "sort_az", "sort_za", "sum", "fx", "comma",
         "percent", "fill_down", "erase", "autofit", "wrap", "border")
