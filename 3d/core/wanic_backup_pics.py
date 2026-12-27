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
    elif sec == "fill":
        _hole(pc, d, "งานถมดินคืน (ใช้ดินที่ขุด)" + ex,
              "ดินที่ขุดทั้งหลุม − คอนกรีตฐานราก − เสาตอม่อส่วนใต้ดิน = ดินถมกลับรอบฐาน", "dig")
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
        for px, py in d.get("pile_xy") or []:          # ผังเข็ม: วงกลมในแปลน
            from PySide6.QtCore import QPointF
            from PySide6.QtGui import QColor, QBrush, QPen
            pc.p.setPen(QPen(QColor(INK), 1.2))
            pc.p.setBrush(QBrush(QColor(PILE)))
            r_ = max(float(d.get("pile_b") or 0.18) * s / 2, 4)
            pc.p.drawEllipse(QPointF(40 + (l / 2 + py) * s, 55 + (w / 2 + px) * s), r_, r_)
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
            pc.box(120, top - 6, 230, 14, "#d6dade")
            pc.text(356, top + 1, "คานคอดิน", 12)
            pc.box(x - 50, top + span, 130, 16, CONC)
            pc.text(x + 90, top + span + 8, "ฐานราก", 12)
        else:
            pc.box(120, top - 14, 230, 14, CONC)
            pc.text(356, top - 7, "คานชั้นบน", 12)
            pc.box(120, top + span, 230, 10, CONC)
            pc.text(356, top + span + 5, "พื้นชั้นล่าง", 12)
        pc.box(x, top, 30, span, CONC, width=2)
        bars = d.get("bars") or []
        tie = next((br for br in bars if "ปลอก" in br["label"]), None)
        main = next((br for br in bars if "ยืน" in br["label"]), None)
        if tie:                                        # รูปด้าน: ปลอกตามจำนวนที่ถอด
            k = max(min(int(tie["n"]), 40), 1)
            for i in range(k):
                yy = top + 4 + i * (span - 8) / max(k - 1, 1)
                pc.line(x + 3, yy, x + 27, yy, "#7b3fa0", 1)
        if main:
            pc.line(x + 7, top, x + 7, top + span, MARK, 1.5)
            pc.line(x + 23, top, x + 23, top + span, MARK, 1.5)
        pc.dim(x + 30, top, x + 30, top + span, f"สูง {_m(Hh)}", off=24)
        pc.text(x - 130, top + span / 2, f"หน้าตัด {b * 100:.0f}×{h * 100:.0f} ซม.", 14, True)
        if main:                                       # หน้าตัด: เหล็กยืนรอบปลอก
            from PySide6.QtCore import QPointF
            from PySide6.QtGui import QColor, QBrush, QPen
            sx, sy, sz = 450, 62, 64
            pc.box(sx, sy, sz, sz * h / max(b, 0.01), CONC, width=2)
            hh_ = sz * h / max(b, 0.01)
            pc.box(sx + 7, sy + 7, sz - 14, hh_ - 14, None, edge="#7b3fa0", width=1.5)
            n = int(main["n"])
            per = max(n // 4, 1)
            pts = []
            for i in range(n):                          # round the tie, corners first
                side, j = i % 4, i // 4
                t_ = (j + 1) / (per + 1) if n > 4 else 0.0
                x0_, y0_, x1_, y1_ = sx + 11, sy + 11, sx + sz - 11, sy + hh_ - 11
                corners = [(x0_, y0_), (x1_, y0_), (x1_, y1_), (x0_, y1_)]
                a_, b_ = corners[side], corners[(side + 1) % 4]
                pts.append((a_[0] + (b_[0] - a_[0]) * t_, a_[1] + (b_[1] - a_[1]) * t_))
            pc.p.setPen(QPen(QColor(MARK), 1))
            pc.p.setBrush(QBrush(QColor(MARK)))
            for q in pts:
                pc.p.drawEllipse(QPointF(*q), 3.5, 3.5)
            pc.text(sx + sz / 2, sy - 12, "หน้าตัด", 12, align="c")
            pc.text(sx + sz / 2, sy + hh_ + 14, f"{main['n']}-{main['size']}", 13, True, col=MARK, align="c")
            if tie:
                pc.text(sx + sz / 2, sy + hh_ + 32, f"ปลอก {tie['size']} {tie['n']} ปลอก", 12, col="#7b3fa0",
                        align="c")
        if sec == "stump":
            pc.say("เสาตอม่อ" + ex, "เสาสั้นจากหลังฐานรากถึงใต้คานคอดิน = กว้าง × ยาว × สูง ทุกต้น")
        else:
            pc.say("เสา" + ex, "เสาแต่ละชั้น วัดจากพื้นถึงพื้นชั้นถัดไป = กว้าง × ยาว × สูง ทุกต้น")
    elif sec in ("ground_beam", "beam", "roof_beam"):
        b, h = float(d.get("b", 0.2)), float(d.get("h", 0.4))
        L, clear = float(d.get("L", 4)), float(d.get("clear", 3.75))
        bars = d.get("bars") or []
        x0, x1, y = (70, 400, 95) if bars else (90, 470, 95)
        cw = max((L - clear) / 2 / max(L, 0.1) * (x1 - x0), 8)
        for x in (x0, x1):
            pc.box(x - cw, 50, 2 * cw, 120, CONC, width=2)
            pc.line(x, 40, x, 180, "#2e6fb5", 1, dash=True)
        pc.box(x0 + cw, y, x1 - x0 - 2 * cw, 30, "#d6dade", width=2)
        top = next((br for br in bars if br["label"] == "เหล็กบน"), None)
        bot = next((br for br in bars if br["label"] == "เหล็กล่าง"), None)
        tie = next((br for br in bars if "ปลอก" in br["label"]), None)
        if tie:                                        # รูปด้าน: ปลอกตามจำนวนที่ถอด
            k = max(min(int(tie["n"]), 45), 1)
            for i in range(k):
                xx = x0 + cw + 3 + i * (x1 - x0 - 2 * cw - 6) / max(k - 1, 1)
                pc.line(xx, y + 2, xx, y + 28, "#7b3fa0", 1)
        if top:
            pc.line(x0 - cw + 4, y + 4, x1 + cw - 4, y + 4, MARK, 2)
        if bot:
            pc.line(x0 - cw + 4, y + 26, x1 + cw - 4, y + 26, MARK, 2)
        if top or bot:                                 # หน้าตัด
            from PySide6.QtCore import QPointF
            from PySide6.QtGui import QColor, QBrush, QPen
            sx, sy, sw = 470, 55, 50
            sh_ = min(sw * h / max(b, 0.01), 85)
            pc.box(sx, sy, sw, sh_, CONC, width=2)
            pc.box(sx + 6, sy + 6, sw - 12, sh_ - 12, None, edge="#7b3fa0", width=1.5)
            pc.p.setPen(QPen(QColor(MARK), 1))
            pc.p.setBrush(QBrush(QColor(MARK)))
            for br, yy in ((top, sy + 11), (bot, sy + sh_ - 11)):
                if br:
                    n = int(br["n"])
                    for i in range(n):
                        pc.p.drawEllipse(QPointF(sx + 11 + i * (sw - 22) / max(n - 1, 1), yy), 3.2, 3.2)
            pc.text(sx + sw / 2, sy - 10, "หน้าตัด", 12, align="c")
            if top:
                pc.text(sx + sw / 2, sy + sh_ + 12, f"บน {top['n']}-{top['size']}", 12, True, col=MARK, align="c")
            if bot:
                pc.text(sx + sw / 2, sy + sh_ + 28, f"ล่าง {bot['n']}-{bot['size']}", 12, True, col=MARK, align="c")
            if tie:
                pc.text(sx + sw / 2, sy + sh_ + 44, f"ปลอก {tie['n']} ปลอก", 12, col="#7b3fa0", align="c")
        pc.dim(x0, 185, x1, 185, f"ศูนย์กลางเสาถึงศูนย์กลางเสา {_m(L)}")
        pc.dim(x0 + cw, 78, x1 - cw, 78, f"ยาวสุทธิระหว่างหน้าเสา {_m(clear)}")
        pc.text((x0 + x1) / 2, y + 15, f"หน้าตัด {b * 100:.0f}×{h * 100:.0f} ซม.", 13, True, align="c")
        name = {"ground_beam": "คานคอดิน", "beam": "คานชั้นบน", "roof_beam": "คานหลังคา"}[sec]
        pc.say(name + ex, "คิดเฉพาะช่วงระหว่างหน้าเสา (ไม่นับส่วนที่อยู่ในเสา) = กว้าง × ลึก × ยาวสุทธิ")
    elif sec == "lintel":
        w, h = float(d.get("w", 1.0)), float(d.get("h", 1.2))
        k = 100 / max(w + 0.4, h + 0.4)
        x0, y0 = 120, 40
        pc.box(x0 - 0.2 * k, y0, (w + 0.4) * k, (h + 0.2) * k, "#e8b9a0")
        pc.box(x0 - 0.1 * k, y0, w * k + 0.2 * k, 0.1 * k, CONC)
        pc.box(x0 - 0.1 * k, y0, 0.1 * k, (h + 0.1) * k, CONC)
        pc.box(x0 + w * k, y0, 0.1 * k, (h + 0.1) * k, CONC)
        pc.box(x0, y0 + 0.1 * k, w * k, h * k, "white")
        pc.text(x0 + w * k / 2 - 20, y0 + h * k / 2 + 10, "ช่องเปิด", 12)
        pc.text(320, 70, f"เอ็นทับหลัง {float(d.get('t', 0.1)):.2f}×{float(d.get('band', 0.1)):.2f} ม.", 13, True)
        pc.say("เอ็นทับหลัง ค.ส.ล." + ex, "ยาวรอบช่องเปิด (ประตูไม่มีด้านพื้น) แยกตามขนาด = หนาผนัง × กว้าง 0.10 ม.")
    elif sec == "trim":
        pc.box(60, 40, 260, 110, "white", width=2)
        pc.box(60, 40, 260, 6, "#8a6d4b")
        pc.box(60, 144, 260, 6, "#8a6d4b")
        pc.text(340, 48, "บัวฝ้าเพดาน", 12)
        pc.text(340, 150, "บัวเชิงผนัง", 12)
        pc.say("บัว (รายห้อง)" + ex, "บัวฝ้า = รอบห้องสุทธิ · บัวเชิงผนัง = รอบห้องตามผิวผนัง หักช่องประตู")
    elif sec == "wallpaper":
        pc.box(60, 40, 260, 120, "#d9cbe8", width=2)
        for i in range(1, 6):
            pc.box(60 + i * 43, 40, 1, 120, "#b9a5cf")
        pc.say("วอลเปเปอร์" + ex, "รอบห้องสุทธิ × สูงถึงฝ้า − ช่องเปิด (เผื่อต่อลาย 10%)")
    elif sec == "sanitary":
        pc.box(80, 50, 70, 90, "white", width=2)
        pc.box(200, 70, 90, 50, "white", width=2)
        pc.text(90, 150, "โถส้วม", 12)
        pc.text(205, 130, "อ่างล้างหน้า", 12)
        pc.say("สุขภัณฑ์รายห้อง" + ex, "นับตามโมเดล — ห้องน้ำที่ยังไม่ได้วาง ใช้ชุดมาตรฐานตามขนาดห้อง (ตรงกับแบบขยาย)")
    elif sec == "plastic":
        pc.box(40, 70, 330, 16, CONC)
        pc.box(40, 86, 330, 3, "#3a7bd5")
        pc.box(40, 89, 330, 14, "#e8d9a8")
        pc.text(380, 76, "พื้น ค.ส.ล. วางบนดิน", 12)
        pc.text(380, 88, "แผ่นพลาสติก PE", 12, True)
        pc.text(380, 100, "ทรายรองพื้น", 12)
        pc.say("แผ่นพลาสติกรองพื้นกันความชื้น" + ex,
               "ปูทับทรายรองพื้นก่อนเทพื้นวางบนดิน = พื้นที่พื้นสุทธิ (เผื่อทับซ้อนรอยต่อ 5%)")
    elif sec == "slab":
        w, dd, bw, t = float(d.get("w", 3)), float(d.get("d", 3)), float(d.get("bw", 0.2)), float(d.get("t", 0.1))
        s = 110 / max(w, dd)
        x0, y0 = 60, 45
        pc.box(x0, y0, w * s, dd * s, "#d6dade", width=2)
        g = bw / 2 * s
        pc.box(x0 + g, y0 + g, w * s - 2 * g, dd * s - 2 * g, CONC)
        mesh = [br for br in d.get("bars") or [] if "ตะแกรง" in br["label"] or br["label"].startswith("เหล็กล่าง")]
        for br in mesh:                                # ตะแกรงเหล็ก: lines as many as the take-off counts
            k = max(min(int(br["n"]), 30), 2)
            along_w = "แนวกว้าง" in br["label"]
            for i in range(k):
                if along_w:
                    yy = y0 + g + 3 + i * (dd * s - 2 * g - 6) / (k - 1)
                    pc.line(x0 + g + 2, yy, x0 + w * s - g - 2, yy, MARK, 0.8)
                else:
                    xx = x0 + g + 3 + i * (w * s - 2 * g - 6) / (k - 1)
                    pc.line(xx, y0 + g + 2, xx, y0 + dd * s - g - 2, MARK, 0.8)
        if mesh:
            pc.text(x0 + w * s + 70, 155, f"เส้นแดง = เหล็ก {mesh[0]['size']} {mesh[0]['label'].split()[1]}", 13,
                    col=MARK)
        pc.dim(x0, y0 + dd * s, x0 + w * s, y0 + dd * s, f"ห้อง {_m(w)}", off=22)
        pc.dim(x0 + w * s, y0, x0 + w * s, y0 + dd * s, f"{_m(dd)}", off=10)
        pc.text(x0 + w * s + 70, 70, "สีเทาเข้ม = พื้นที่คิดคอนกรีต", 14)
        pc.text(x0 + w * s + 70, 95, f"(หักครึ่งคานรอบห้อง {bw * 100:.0f} ซม.)", 14)
        pc.text(x0 + w * s + 70, 125, f"หนา {t * 100:.0f} ซม.", 15, True)
        pc.say("พื้น" + ex, "พื้นแต่ละห้อง = (กว้าง − คาน) × (ยาว − คาน) × ความหนา (หักช่องบันได)")
    elif sec == "wall" and d.get("L"):
        L, Hh, col, beam = float(d["L"]), float(d["H"]), float(d.get("col", 0.2)), float(d.get("beam", 0.4))
        s = min(380 / max(L, 0.5), 140 / max(Hh, 0.5))
        x0, y0 = 70, 40
        wl, hh = L * s, Hh * s
        cw, bh = col * s, beam * s
        pc.box(x0, y0 + bh, wl, hh - bh, "#e8c9a6")                       # the brick wall
        for x in (x0 - cw / 2, x0 + wl - cw / 2):
            pc.box(x, y0, cw, hh, CONC, width=2)
        pc.box(x0 - cw / 2, y0, wl + cw, bh, CONC, width=2)
        band = float(d.get("band", 0.1)) * s
        n_ops = list(d.get("ops") or [])
        for i, (ow, oh, sill) in enumerate(n_ops):
            ox = x0 + (i + 1) * wl / (len(n_ops) + 1) - ow * s / 2
            oy = y0 + hh - (sill + oh) * s
            pc.box(ox - band, max(oy - band, y0 + bh), ow * s + 2 * band, oh * s + band + (band if sill else 0), CONC)
            pc.box(ox, oy, ow * s, oh * s, "white", width=2)
            pc.text(ox + ow * s / 2, oy + oh * s / 2, (d.get("names") or [""] * 9)[i] or "ช่องเปิด", 12, align="c")
        pc.dim(x0 + cw / 2, y0 + hh, x0 + wl - cw / 2, y0 + hh, f"ยาวสุทธิ {_m(L - col)}", off=16)
        pc.dim(x0 + wl + cw / 2, y0 + bh, x0 + wl + cw / 2, y0 + hh, f"สูง {_m(Hh - beam)}", off=12)
        pc.say("งานก่อผนัง" + ex, "สีส้ม = ส่วนที่ก่อ · หักเสา คาน ช่องเปิด (สีขาว) และเสาเอ็น-ทับหลัง (สีเทารอบช่อง)")
    elif sec == "wall_tile" and d.get("per"):
        per, th = float(d["per"]), float(d["th"])
        s = min(400 / max(per, 1), 110 / max(th, 0.5))
        x0, y0 = 40, 60
        pc.box(x0, y0, per * s, th * s, "#bfe0e8")
        k = 0.0
        for side in (d.get("w", 0), d.get("d", 0), d.get("w", 0)):
            k += float(side)
            pc.line(x0 + k * s, y0, x0 + k * s, y0 + th * s, INK, 1, dash=True)
        pc.dim(x0, y0 + th * s, x0 + per * s, y0 + th * s, f"รอบห้อง {_m(per)} (คลี่ผนัง 4 ด้าน)", off=18)
        pc.dim(x0 + per * s, y0, x0 + per * s, y0 + th * s, f"สูงบุ {_m(th)}", off=10)
        pc.say("วัสดุกรุผนัง" + ex, "คลี่ผนัง 4 ด้านของห้องออกเป็นแผ่นเดียว = รอบห้อง × ความสูงบุ − ช่องประตู-หน้าต่าง")
    elif sec in ("floor", "ceiling") and d.get("w") is not None:
        w, dd = float(d["w"]), float(d["d"])
        s = 130 / max(w, dd, 0.5)
        x0, y0 = 70, 45
        pc.box(x0, y0, w * s, dd * s, "#e9dcc3" if sec == "floor" else "#f4f4f4", width=2)
        g = 14 if sec == "floor" else 22
        for i in range(1, int(w * s / g) + 1):
            pc.line(x0 + i * g, y0, x0 + i * g, y0 + dd * s, "#aaa", 0.8)
        for j in range(1, int(dd * s / g) + 1):
            pc.line(x0, y0 + j * g, x0 + w * s, y0 + j * g, "#aaa", 0.8)
        pc.dim(x0, y0 + dd * s, x0 + w * s, y0 + dd * s, f"กว้าง {_m(w)}", off=18)
        pc.dim(x0 + w * s, y0, x0 + w * s, y0 + dd * s, f"ยาว {_m(dd)}", off=10)
        pc.text(330, 80, f"พื้นที่ {d['area']:.2f} ตร.ม.", 16, True)
        if sec == "floor":
            pc.say("ผิวพื้น" + ex, "พื้นแต่ละห้องวัดจากผิวผนังถึงผิวผนัง = กว้าง × ยาว (หักช่องบันได)")
        else:
            pc.text(330, 110, f"ฉากริมผนัง {2 * (w + dd):.2f} ม.", 14)
            pc.say("ฝ้าเพดาน" + ex, "ฝ้าแต่ละห้อง = กว้าง × ยาว ระหว่างผิวผนัง · ฉากริมผนัง = เส้นรอบห้อง")
    elif sec == "opening" and d.get("w"):
        w, h, sill = float(d["w"]), float(d["h"]), float(d.get("sill") or 0.0)
        s = 140 / max(h + sill, w, 0.5)
        x0, fy = 200, 185
        pc.line(60, fy, 500, fy, INK, 2)
        pc.text(500, fy + 10, "ระดับพื้น", 12, align="r")
        top = fy - (sill + h) * s
        pc.box(x0, top, w * s, h * s, "#dceaf5", edge="#555", width=4)
        pc.line(x0 + w * s / 2, top, x0 + w * s / 2, top + h * s, "#555", 1.5) if not d.get("door") else None
        pc.dim(x0, top, x0 + w * s, top, f"กว้าง {_m(w)}", off=-14)
        pc.dim(x0 + w * s, top, x0 + w * s, top + h * s, f"สูง {_m(h)}", off=14)
        if sill:
            pc.dim(x0, top + h * s, x0, fy, f"สูงจากพื้น {_m(sill)}", off=-90)
        pc.say(("ประตู" if d.get("door") else "หน้าต่าง") + ex,
               "นับเป็นชุดตามตำแหน่งในแบบ · พื้นที่ช่อง = กว้าง × สูง (นำไปหักออกจากผนัง)")
    elif sec == "stair" and d.get("n"):
        n, R, T = int(d["n"]), float(d["R"]), float(d["T"])
        s = min(380 / max((n - 1) * T, 0.5), 140 / max(n * R, 0.5))
        x0, y0 = 70, 190
        pts = []
        x, y = x0, y0
        for i in range(n):
            pc.line(x, y, x, y - R * s, INK, 2)                            # ลูกตั้ง
            y -= R * s
            if i < n - 1:
                pc.line(x, y, x + T * s, y, "#2e6fb5", 3)                  # ลูกนอน
                x += T * s
            pts.append((x, y))
        pc.line(x0, y0, x, y, "#888", 1.5, dash=True)
        pc.dim(x0, y0, x, y0, f"ยาวราบ {_m(d['L'])}", off=14)
        pc.dim(x, y, x, y0, f"สูง {_m(d['H'])}", off=16)
        pc.text(330, 70, f"ลูกตั้ง (เส้นดำ) {n} ขั้น สูง {R * 100:.1f} ซม.", 14, True)
        pc.text(330, 95, f"ลูกนอน (เส้นฟ้า) {n - 1} ขั้น ลึก {T * 100:.1f} ซม.", 14, True, col="#2e6fb5")
        pc.say("บันได" + ex, "นับขั้น: ลูกตั้ง = จำนวนขั้น × สูง × กว้าง · ลูกนอน = จำนวนขั้น × ลึก × กว้าง")
    elif sec == "roof" and d.get("flat") is not None:
        import math as _mt
        deg = float(d.get("deg") or 0.0)
        x0, y0, run = 80, 175, 260
        rise = run * _mt.tan(_mt.radians(max(min(deg, 60), 3)))
        rise = min(rise, 120)
        pc.line(x0, y0, x0 + run, y0, INK, 2)
        pc.line(x0, y0, x0 + run, y0 - rise, MARK, 4)
        pc.line(x0 + run, y0, x0 + run, y0 - rise, INK, 1, dash=True)
        pc.text(x0 + 40, y0 - 14, f"{deg:.1f}°", 14, True)
        pc.text(x0 + run / 2, y0 + 14, f"พื้นที่ราบ (มองจากบน) {d['flat']:.2f} ตร.ม.", 13, align="c")
        pc.text(x0 + run / 2 - 30, y0 - rise / 2 - 22, f"พื้นที่ลาดจริง {d['slope']:.2f} ตร.ม.", 14, True, col=MARK,
                align="c")
        pc.text(300, 50, "พื้นที่ลาด = พื้นที่ราบ ÷ cos(ความชัน)", 14)
        pc.say("ผืนหลังคา" + ex, "คิดวัสดุมุงตามพื้นที่ลาดจริงของหลังคาแต่ละผืน (ไม่ใช่พื้นที่มองจากบน)")
    elif sec == "roof_steel" and d.get("kgm"):
        # หน้าตัด (รูปตัว C): the painted faces dashed round it
        cx, cy = 40, 70
        pc.box(cx - 4, cy - 4, 52, 88, None, edge=MARK, width=1, dash=True)
        for x_, y_, w_, h_ in ((cx, cy, 8, 80), (cx, cy, 44, 8), (cx, cy + 72, 44, 8), (cx + 36, cy, 8, 16),
                               (cx + 36, cy + 64, 8, 16)):
            pc.box(x_, y_, w_, h_, "#9fb3c8", width=1)
        pc.text(cx + 22, cy + 100, "เส้นประ = ผิวที่ทาสี", 11, col=MARK, align="c")
        pc.box(130, 100, 380, 18, "#9fb3c8", width=2)
        pc.dim(130, 118, 510, 118, "ท่อนละ 6.00 ม.", off=18)
        pc.text(130, 75, f"ยาวรวมตามแบบ {d['length']:.2f} ม. → ใช้ {d['pieces']} ท่อน", 15, True)
        pc.text(130, 170, f"น้ำหนัก = {d['pieces']} ท่อน × 6 ม. × {d['kgm']:.2f} กก./ม.", 14)
        pc.say("โครงหลังคาเหล็ก" + ex, "รวมความยาวเหล็กแต่ละขนาดในโครงหลังคา + เผื่อ แล้วปัดเป็นท่อน 6 ม. คิดเป็นกิโลกรัม")
    else:
        pc.p.end()
        return None
    return pc.png()
