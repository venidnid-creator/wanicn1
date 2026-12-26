# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รูปประกอบแบ็กอัพชีต (owner 26 Dec): «มีรูปภาพประกอบแต่ละอย่าง สำหรับผู้ที่ไม่มีความรู้ด้านช่าง จะได้สื่อสาร
เข้าใจตรงกัน».

One small picture a part of the back-up sheet: the member drawn plainly (a cut through the ground, a beam
between two columns, a room's floor seen from above), the sizes of the first member of the part written on
it, and one line in everyday words of what is measured. PNG bytes, drawn with Qt off the screen.
"""
from __future__ import annotations

W, H = 560, 230                       # px: the picture in the sheet (about 10 rows high)

#: colours plain enough to print in black and white too
SOIL = "#c9a77c"
SOIL_DUG = "#efe3cf"
CONC = "#b8bcc2"
SAND = "#f1dd92"
LEAN = "#8f949b"
FORM = "#c58b4a"
PILE = "#9aa0a8"
INK = "#202020"
MARK = "#c0392b"


def _app():
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None:              # tests / a script: an off-screen one
        import os
        import sys
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app.keep = QGuiApplication(sys.argv[:1])
    return QGuiApplication.instance()


class _Pic:
    def __init__(self):
        from PySide6.QtGui import QImage, QPainter, QColor
        _app()
        self.img = QImage(W, H, QImage.Format_ARGB32)
        self.img.fill(QColor("white"))
        self.p = QPainter(self.img)
        self.p.setRenderHint(QPainter.Antialiasing)

    def font(self, px, bold=False):
        from core.wanic_calc_book import _font
        self.p.setFont(_font(px, bold))

    def box(self, x, y, w, h, fill, edge=INK, width=1.5, dash=False):
        from PySide6.QtGui import QColor, QPen, QBrush
        from PySide6.QtCore import Qt, QRectF
        pen = QPen(QColor(edge), width)
        if dash:
            pen.setStyle(Qt.DashLine)
        self.p.setPen(pen)
        self.p.setBrush(QBrush(QColor(fill)) if fill else Qt.NoBrush)
        self.p.drawRect(QRectF(x, y, w, h))

    def line(self, x0, y0, x1, y1, col=INK, width=1.5, dash=False):
        from PySide6.QtGui import QColor, QPen
        from PySide6.QtCore import Qt, QPointF
        pen = QPen(QColor(col), width)
        if dash:
            pen.setStyle(Qt.DashLine)
        self.p.setPen(pen)
        self.p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    def text(self, x, y, t, px=15, bold=False, col=INK, align="l"):
        from PySide6.QtGui import QColor
        from PySide6.QtCore import QRectF, Qt
        self.font(px, bold)
        self.p.setPen(QColor(col))
        fl = {"l": Qt.AlignLeft, "c": Qt.AlignHCenter, "r": Qt.AlignRight}[align] | Qt.AlignVCenter
        x0 = x if align == "l" else x - 300 if align == "c" else x - 600
        self.p.drawText(QRectF(x0, y - 12, 600, 24), fl, t)

    def dim(self, x0, y0, x1, y1, t, off=0, px=14):
        """A dimension line with ticks and its text (red, so it reads as a size, not a part)."""
        horiz = abs(y1 - y0) < abs(x1 - x0)
        if horiz:
            y0 = y1 = y0 + off
        else:
            x0 = x1 = x0 + off
        self.line(x0, y0, x1, y1, MARK, 1.2)
        for (x, y) in ((x0, y0), (x1, y1)):
            if horiz:
                self.line(x, y - 5, x, y + 5, MARK, 1.2)
            else:
                self.line(x - 5, y, x + 5, y, MARK, 1.2)
        if horiz:
            self.text((x0 + x1) / 2, y0 - 11, t, px, col=MARK, align="c")
        else:
            self.text(x0 + 8, (y0 + y1) / 2, t, px, col=MARK)

    def say(self, title, words):
        """The part's name and one sentence for anyone: at the top."""
        self.text(10, 14, title, 17, True)
        self.text(10, H - 14, words, 14)

    def png(self) -> bytes:
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        self.p.end()
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        self.img.save(buf, "PNG")
        return bytes(ba.data())


def _m(v) -> str:
    return f"{float(v):.2f} ม."


def _ground(pc, y, x0=20, x1=W - 20):
    pc.line(x0, y, x1, y, "#5b7f3a", 3)
    pc.text(x1 - 4, y - 10, "ระดับดินเดิม", 12, col="#5b7f3a", align="r")


def _hole(pc, d, title, words, fill_layer=None):
    """A cut through the ground: the hole, the footing at its bottom and (``fill_layer``) the layer shown."""
    w, l, t, depth = d.get("w", 1), d.get("l", 1), d.get("t", 0.3), d.get("depth", 1.5)
    gy, sc = 55, 120 / max(depth, 0.5)
    hw = min(w * sc, 260)
    x0 = 150
    pc.box(20, gy, W - 40, depth * sc + 15, SOIL, edge=SOIL)
    pc.box(x0, gy, hw, depth * sc, SOIL_DUG, dash=(fill_layer != "dig"), edge=INK)
    _ground(pc, gy)
    by = gy + depth * sc
    sand, lean = d.get("sand", 0.05), d.get("lean", 0.05)
    ys = by - sand * sc * 3
    if sand:
        pc.box(x0, ys, hw, sand * sc * 3, SAND)
    yl = ys - lean * sc * 3
    if lean:
        pc.box(x0, yl, hw, lean * sc * 3, LEAN)
    pc.box(x0 + hw * 0.1, yl - t * sc, hw * 0.8, t * sc, CONC)
    pc.box(x0 + hw * 0.42, gy - 10, hw * 0.16, yl - t * sc - gy + 10, CONC)
    if fill_layer == "dig":
        pc.dim(x0, gy, x0 + hw, gy, f"กว้าง {_m(w)} (ยาว {_m(l)})", off=-14)
        pc.dim(x0 + hw, gy, x0 + hw, by, f"ลึก {_m(depth)}", off=14)
    elif fill_layer == "sand":
        pc.text(x0 + hw + 22, ys + 4, f"← ทรายหนา {sand * 100:.0f} ซม.", 14, True)
    elif fill_layer == "lean":
        pc.text(x0 + hw + 22, yl + 4, f"← คอนกรีตหยาบหนา {lean * 100:.0f} ซม.", 14, True)
    pc.say(title, words)


def picture(sec: str, d: dict, item: str = "") -> bytes | None:
    """PNG of the part ``sec`` drawn with the sizes ``d`` of its first member (``item`` its mark)."""
    pc = _Pic()
    ex = f" (ตัวอย่าง {item})" if item else ""
    if sec == "pile":
        n, L = int(d.get("piles") or 1), float(d.get("pile_len") or 6)
        gy = 60
        _ground(pc, gy)
        pc.box(170, gy + 10, 220, 34, CONC)
        k = max(min(n, 6), 1)
        for i in range(k):
            x = 185 + i * (190 / max(k - 1, 1)) if k > 1 else 272
            pc.box(x, gy + 44, 12, 95, PILE)
        pc.dim(400, gy + 44, 400, gy + 139, f"ยาว {L:g} ม. ต่อต้น")
        pc.text(20, gy + 90, f"{n} ต้น ใต้ฐาน 1 ฐาน", 15, True)
        pc.say("เสาเข็ม" + ex, "นับจำนวนเสาเข็มใต้ฐานรากทุกฐาน แล้วรวมทั้งอาคาร (หน่วย: ต้น)")
    elif sec == "dig":
        _hole(pc, d, "งานขุดดินฐานราก" + ex,
              "ขุดหลุมกว้าง × ยาว × ลึก ทุกฐาน (ลึกไม่เกิน 2 ม. เผื่อดินพังร้อยละ 30)", "dig")
    elif sec == "sand":
        _hole(pc, d, "ทรายรองก้นหลุม" + ex, "ทรายบดอัดที่ก้นหลุม = กว้าง × ยาว × ความหนาทราย ทุกฐาน", "sand")
    elif sec == "lean":
        _hole(pc, d, "คอนกรีตหยาบรองก้นหลุม" + ex,
              "คอนกรีตบาง ๆ ใต้ฐาน กันดินปนคอนกรีต = กว้าง × ยาว × ความหนา", "lean")
    elif sec in ("footing", "footing_form"):
        w, l, t = float(d.get("w", 1)), float(d.get("l", 1)), float(d.get("t", 0.3))
        s = 115 / max(w, l)
        # seen from above (left) and cut through (right)
        pc.box(40, 55, l * s, w * s, CONC if sec == "footing" else "white",
               edge=FORM if sec == "footing_form" else INK, width=4 if sec == "footing_form" else 1.5)
        pc.text(40, 44, "มองจากด้านบน", 12)
        pc.dim(40, 55 + w * s, 40 + l * s, 55 + w * s, f"ยาว {_m(l)}", off=22)
        pc.dim(40 + l * s, 55, 40 + l * s, 55 + w * s, f"กว้าง {_m(w)}", off=10)
        ts = min(max(t * s * 2, 22), 60)
        sw = min(l * s * 0.9, 150)
        pc.box(330, 120 - ts / 2, sw, ts, CONC)
        if sec == "footing_form":
            pc.line(330, 120 - ts / 2, 330, 120 + ts / 2, FORM, 6)
            pc.line(330 + sw, 120 - ts / 2, 330 + sw, 120 + ts / 2, FORM, 6)
        pc.text(330, 120 - ts / 2 - 14, "มองด้านข้าง", 12)
        pc.dim(330 + sw, 120 - ts / 2, 330 + sw, 120 + ts / 2, f"หนา {_m(t)}", off=10)
        if sec == "footing":
            pc.say("คอนกรีตฐานราก" + ex, "ปริมาตรคอนกรีต = กว้าง × ยาว × หนา ของฐานทุกฐาน (หน่วย: ลูกบาศก์เมตร)")
        else:
            pc.say("ไม้แบบฐานราก" + ex, "ไม้แบบ (สีน้ำตาล) กั้นรอบข้างฐาน = เส้นรอบฐาน × ความหนา (หน่วย: ตารางเมตร)")
    elif sec in ("stump", "column"):
        b, h, Hh = float(d.get("b", 0.25)), float(d.get("h", 0.25)), float(d.get("H", 3))
        x, top, span = 230, 48, 130
        if sec == "stump":
            gy = top + 22
            _ground(pc, gy)
            pc.box(120, top - 6, 330, 14, "#d6dade")
            pc.text(460, top + 1, "คานคอดิน", 12)
            pc.box(x - 50, top + span, 130, 16, CONC)
            pc.text(x + 90, top + span + 8, "ฐานราก", 12)
        else:
            pc.box(120, top - 14, 330, 14, CONC)
            pc.text(460, top - 7, "คานชั้นบน", 12)
            pc.box(120, top + span, 330, 10, CONC)
            pc.text(460, top + span + 5, "พื้นชั้นล่าง", 12)
        pc.box(x, top, 30, span, CONC, width=2)
        pc.dim(x + 30, top, x + 30, top + span, f"สูง {_m(Hh)}", off=24)
        pc.text(x - 130, top + span / 2, f"หน้าตัด {b * 100:.0f}×{h * 100:.0f} ซม.", 14, True)
        if sec == "stump":
            pc.say("เสาตอม่อ" + ex, "เสาสั้นจากหลังฐานรากถึงใต้คานคอดิน = กว้าง × ยาว × สูง ทุกต้น")
        else:
            pc.say("เสา" + ex, "เสาแต่ละชั้น วัดจากพื้นถึงพื้นชั้นถัดไป = กว้าง × ยาว × สูง ทุกต้น")
    elif sec in ("ground_beam", "beam", "roof_beam"):
        b, h = float(d.get("b", 0.2)), float(d.get("h", 0.4))
        L, clear = float(d.get("L", 4)), float(d.get("clear", 3.75))
        x0, x1, y = 90, 470, 95
        cw = max((L - clear) / 2 / max(L, 0.1) * (x1 - x0), 8)
        for x in (x0, x1):
            pc.box(x - cw, 50, 2 * cw, 120, CONC, width=2)
            pc.line(x, 40, x, 180, "#2e6fb5", 1, dash=True)
        pc.box(x0 + cw, y, x1 - x0 - 2 * cw, 30, "#d6dade", width=2)
        pc.dim(x0, 185, x1, 185, f"ศูนย์กลางเสาถึงศูนย์กลางเสา {_m(L)}")
        pc.dim(x0 + cw, 78, x1 - cw, 78, f"ยาวสุทธิระหว่างหน้าเสา {_m(clear)}")
        pc.text((x0 + x1) / 2, y + 15, f"หน้าตัด {b * 100:.0f}×{h * 100:.0f} ซม.", 13, True, align="c")
        name = {"ground_beam": "คานคอดิน", "beam": "คานชั้นบน", "roof_beam": "คานหลังคา"}[sec]
        pc.say(name + ex, "คิดเฉพาะช่วงระหว่างหน้าเสา (ไม่นับส่วนที่อยู่ในเสา) = กว้าง × ลึก × ยาวสุทธิ")
    elif sec == "slab":
        w, dd, bw, t = float(d.get("w", 3)), float(d.get("d", 3)), float(d.get("bw", 0.2)), float(d.get("t", 0.1))
        s = 110 / max(w, dd)
        x0, y0 = 60, 45
        pc.box(x0, y0, w * s, dd * s, "#d6dade", width=2)
        g = bw / 2 * s
        pc.box(x0 + g, y0 + g, w * s - 2 * g, dd * s - 2 * g, CONC)
        pc.dim(x0, y0 + dd * s, x0 + w * s, y0 + dd * s, f"ห้อง {_m(w)}", off=22)
        pc.dim(x0 + w * s, y0, x0 + w * s, y0 + dd * s, f"{_m(dd)}", off=10)
        pc.text(x0 + w * s + 70, 70, "สีเทาเข้ม = พื้นที่คิดคอนกรีต", 14)
        pc.text(x0 + w * s + 70, 95, f"(หักครึ่งคานรอบห้อง {bw * 100:.0f} ซม.)", 14)
        pc.text(x0 + w * s + 70, 125, f"หนา {t * 100:.0f} ซม.", 15, True)
        pc.say("พื้น" + ex, "พื้นแต่ละห้อง = (กว้าง − คาน) × (ยาว − คาน) × ความหนา (หักช่องบันได)")
    else:
        pc.p.end()
        return None
    return pc.png()
