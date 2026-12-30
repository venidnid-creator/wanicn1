# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แผนที่แสดงแปลงที่ดิน (owner 30 Dec: «เพิ่มปุ่มรองรับ .csv เมื่อนำเข้ามาให้สร้างเป็นรูปแผนที่ มีค่าพิกัด และ
สัญลักษณ์มาตรฐานตามการทำแผนที่ ให้ลูกค้าพอใจ» — the gazette's map as the example): A3 landscape, the parcel at a
round scale inside a neat line with the UTM grid ticked and labelled on the frame (the northing and easting in
the gazette's way, the two leading figures small), the pegs with their names, every side's length and azimuth,
the north arrow, the scale bar and the representative fraction, the legend, the peg and side tables and the
title block — to PDF and to PNG, one drawing for both."""
from __future__ import annotations

import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, \
    QPolygonF

from core import wanic_parcel as P

W, H = 420.0, 297.0                              # A3 landscape, mm
INK, GRID, FILL, RED = QColor("#1B2733"), QColor("#8C99A6"), QColor(214, 232, 200), QColor("#C2412D")
SCALES = (100, 200, 250, 500, 750, 1000, 1500, 2000, 2500, 4000, 5000, 10000, 20000, 25000, 50000)


class _Pen:
    def __init__(self, p: QPainter, mm: float):
        self.p, self.mm = p, mm

    def at(self, x, y):
        return QPointF(x * self.mm, y * self.mm)

    def r(self, x, y, w, h):
        return QRectF(x * self.mm, y * self.mm, w * self.mm, h * self.mm)

    def pen(self, c, w=0.25, style=Qt.SolidLine):
        q = QPen(c)
        q.setWidthF(max(w * self.mm, 0.5))
        q.setStyle(style)
        return q

    def font(self, size, bold=False):
        f = QFont("Tahoma")
        f.setPixelSize(max(1, int(size * self.mm)))
        f.setBold(bold)
        return f

    def line(self, a, b, c=INK, w=0.25, style=Qt.SolidLine):
        self.p.setPen(self.pen(c, w, style))
        self.p.drawLine(self.at(*a), self.at(*b))

    def rect(self, x, y, w, h, c=INK, lw=0.25, fill=None):
        self.p.setPen(self.pen(c, lw))
        self.p.setBrush(fill if fill is not None else Qt.NoBrush)
        self.p.drawRect(self.r(x, y, w, h))

    def text(self, x, y, t, size=2.6, c=INK, align="l", bold=False, angle=0.0, mask=False):
        """Text with its anchor at (x, y): align l/c/r, vertically centred; turned by ``angle`` (° counter-clockwise)."""
        f = self.font(size, bold)
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(str(t)) / self.mm
        h = fm.height() / self.mm
        dx = {"l": 0.0, "c": -w / 2, "r": -w}[align]
        self.p.save()
        self.p.translate(self.at(x, y))
        self.p.rotate(-angle)
        if mask:
            self.p.setPen(Qt.NoPen)
            self.p.setBrush(QColor(255, 255, 255, 235))
            self.p.drawRect(self.r(dx - 0.6, -h / 2, w + 1.2, h))
        self.p.setFont(f)
        self.p.setPen(c)
        self.p.drawText(self.r(dx, -h / 2, w + 2, h), int(Qt.AlignLeft | Qt.AlignVCenter), str(t))
        self.p.restore()
        return w, h

    def width(self, t, size, bold=False):
        return QFontMetricsF(self.font(size, bold)).horizontalAdvance(str(t)) / self.mm


def _nice(step):
    for k in (1, 2, 2.5, 5, 10):
        m = 10 ** math.floor(math.log10(step))
        if k * m >= step:
            return k * m
    return step


def _boxes_hit(b, boxes):
    return any(b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3] for q in boxes)


def _seg_box(a, b, bx):
    for i in range(17):
        t = i / 16
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if bx[0] < x < bx[2] and bx[1] < y < bx[3]:
            return True
    return False


def draw(p: QPainter, mm: float, res: dict, info: dict):
    """The whole sheet on ``p`` (``mm`` device units a millimetre)."""
    g = _Pen(p, mm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.fillRect(g.r(0, 0, W, H), QColor("white"))
    g.rect(8, 8, W - 16, H - 16, INK, 0.6)                           # the border
    # the map's box (left) and the margin column (right)
    mx0, my0, mx1, my1 = 26.0, 30.0, 282.0, 274.0
    t_ = res.get("tie")
    pts = t_["pts"] if t_ else res["pts"]
    names = res["names"]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    spanx, spany = max(xs) - min(xs), max(ys) - min(ys)
    room_x, room_y = (mx1 - mx0) * 0.80, (my1 - my0) * 0.80
    need = max(spanx / room_x, spany / room_y) * 1000.0               # 1 : need fits
    sc = next((s for s in SCALES if s >= need), int(math.ceil(need / 1000.0)) * 1000)
    k = 1000.0 / sc                                                   # mm a metre
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    ox, oy = (mx0 + mx1) / 2, (my0 + my1) / 2

    def m(q):
        return (ox + (q[0] - cx) * k, oy - (q[1] - cy) * k)
    E0, E1 = cx - (ox - mx0) / k, cx + (mx1 - ox) / k
    N0, N1 = cy - (my1 - oy) / k, cy + (oy - my0) / k
    # title
    g.text(W / 2 - 64, 15.5, info.get("title") or "แผนที่แสดงแปลงที่ดิน", 6.0, INK, "c", True)
    sub = " · ".join(x for x in (info.get("project"), info.get("place")) if x)
    if sub:
        g.text(W / 2 - 64, 22.0, sub, 3.4, INK, "c")
    # the grid, the neat line and the ticks labelled on the frame (as the gazette's map)
    step = _nice(max(E1 - E0, N1 - N0) / 6.0)
    real = t_ is not None or (100_000 < cx < 900_000 and 100_000 < cy < 2_500_000)
    e = math.ceil(E0 / step) * step
    while e < E1:
        x = ox + (e - cx) * k
        g.line((x, my0), (x, my1), GRID, 0.12, Qt.DashLine)
        for yy, d in ((my0, -1.6), (my1, 1.6)):
            g.line((x, yy), (x, yy + d), INK, 0.3)
        lab = f"{e:,.0f}" if not real else f"{int(e) // 1000 % 1000:03d}{int(e) % 1000:03d}"
        g.text(x, my0 - 3.6, lab, 2.3, INK, "c")
        g.text(x, my1 + 3.6, lab, 2.3, INK, "c")
        e += step
    n_ = math.ceil(N0 / step) * step
    while n_ < N1:
        y = oy - (n_ - cy) * k
        g.line((mx0, y), (mx1, y), GRID, 0.12, Qt.DashLine)
        for xx, d in ((mx0, -1.6), (mx1, 1.6)):
            g.line((xx, y), (xx + d, y), INK, 0.3)
        lab = f"{n_:,.0f}"
        g.text(mx0 - 2.4, y, lab, 2.3, INK, "r", angle=0.0)
        g.text(mx1 + 2.4, y, lab, 2.3, INK, "l")
        n_ += step
    g.rect(mx0, my0, mx1 - mx0, my1 - my0, INK, 0.5)
    g.text(mx0, my1 + 8.0, ("พิกัดฉาก UTM โซน " + str(info.get("zone") or 47) + f" {info.get('datum') or 'WGS 84'}"
                            if real else "พิกัดฉากท้องถิ่น (ยังไม่ผูกพิกัดจริง)") + f" · ช่วงกริด {step:,.0f} ม.",
           2.4, INK)
    # the parcel
    poly = QPolygonF([g.at(*m(q)) for q in pts])
    p.setPen(g.pen(INK, 0.55))
    p.setBrush(FILL)
    p.drawPolygon(poly)
    segs = [(m(pts[i]), m(pts[(i + 1) % len(pts)])) for i in range(len(pts))]
    boxes = []
    for q in pts:                                                     # the pegs: ⊕ (หมุดหลักเขต)
        a = m(q)
        p.setPen(g.pen(INK, 0.3))
        p.setBrush(QColor("white"))
        p.drawEllipse(g.at(*a), 1.1 * mm, 1.1 * mm)
        g.line((a[0] - 1.6, a[1]), (a[0] + 1.6, a[1]), INK, 0.2)
        g.line((a[0], a[1] - 1.6), (a[0], a[1] + 1.6), INK, 0.2)
        boxes.append((a[0] - 1.4, a[1] - 1.4, a[0] + 1.4, a[1] + 1.4))

    def place(anchor, d, text, size, angle=0.0, c=INK, bold=False, steps=(3.0, 4.5, 6.0, 8.0, 10.0, 13.0, 16.0)):
        w = g.width(text, size, bold) + 1.0
        h = size * 1.45
        L = math.hypot(*d) or 1.0
        ux, uy = d[0] / L, d[1] / L
        ca, sa = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
        bw, bh = w * ca + h * sa, w * sa + h * ca
        pick = None
        for st in steps:
            q = (anchor[0] + ux * (st + bw / 2 * abs(ux)), anchor[1] + uy * (st + bh / 2 * abs(uy)))
            bx = (q[0] - bw / 2, q[1] - bh / 2, q[0] + bw / 2, q[1] + bh / 2)
            if not _boxes_hit(bx, boxes) and not any(_seg_box(a, b, bx) for a, b in segs):
                pick = (q, bx)
                break
        if pick is None:
            q = (anchor[0] + ux * (steps[-1] + bw / 2), anchor[1] + uy * (steps[-1] + bh / 2))
            pick = (q, (q[0] - bw / 2, q[1] - bh / 2, q[0] + bw / 2, q[1] + bh / 2))
            g.line(anchor, q, GRID, 0.12)
        boxes.append(pick[1])
        g.text(pick[0][0], pick[0][1], text, size, c, "c", bold, angle, mask=True)

    ccw = P.signed_area(pts) > 0
    for i, q in enumerate(pts):                                       # the pegs' names, out along the bisector
        a_, b_ = pts[i - 1], pts[(i + 1) % len(pts)]
        la, lb = math.dist(q, a_) or 1, math.dist(q, b_) or 1
        bx_, by_ = (q[0] - a_[0]) / la + (q[0] - b_[0]) / lb, (q[1] - a_[1]) / la + (q[1] - b_[1]) / lb
        if math.hypot(bx_, by_) < 1e-9:
            bx_, by_ = q[0] - cx, q[1] - cy
        eps = 1e-3 * max(spanx, spany, 1.0) / (math.hypot(bx_, by_) or 1.0)
        if _inside(pts, q[0] + bx_ * eps, q[1] + by_ * eps):     # outward is where the lot is not
            bx_, by_ = -bx_, -by_
        place(m(q), (bx_, -by_), names[i], 2.7, 0.0, INK, True)
    for s in res["sides"]:                                            # lengths and azimuths, outside each side
        a, b = m(pts[s["i"]]), m(pts[(s["i"] + 1) % len(pts)])
        ang = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
        if ang > 90 or ang < -90:
            ang += 180
        fa = math.radians(s["face_az"])
        full = f"{s['len']:,.2f} ม.  {s['az_dms']}"
        txt = full if g.width(full, 2.3) + 3 < math.dist(a, b) else f"ด.{s['i'] + 1}"
        place(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (math.sin(fa), -math.cos(fa)), txt, 2.3, ang, INK, False,
              steps=(1.2, 2.5, 4.0, 6.0, 8.0, 11.0))
    # the area in the middle of the parcel
    inner = max(((x_, y_) for x_ in [min(xs) + (spanx) * i / 24 for i in range(1, 24)]
                 for y_ in [min(ys) + (spany) * j / 24 for j in range(1, 24)]
                 if _inside(pts, x_, y_)),
                key=lambda q: min(_seg_d(q, pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))),
                default=(cx, cy))
    a = m(inner)
    g.text(a[0], a[1] - 2.2, f"เนื้อที่ {res['area_rai']}", 3.2, INK, "c", True, mask=True)
    g.text(a[0], a[1] + 2.4, f"({res['area']:,.2f} ตร.ม.)", 2.6, INK, "c", mask=True)
    # the margin column: north, scale, legend, tables, title block
    cx0 = 300.0
    _north(g, cx0 + 14, 42)
    _scale_bar(g, cx0 + 32, 40, sc)
    y = 60.0
    g.text(cx0, y, "สัญลักษณ์", 3.4, INK, "l", True)
    g.line((cx0, y + 2.4), (cx0 + 22, y + 2.4), INK, 0.3)
    y += 7.5
    for draw_, lab in ((lambda yy: (g.line((cx0, yy), (cx0 + 9, yy), INK, 0.55)), "แนวเขตที่ดิน"),
                       (lambda yy: _peg(g, p, mm, cx0 + 4.5, yy), "หมุดหลักเขต"),
                       (lambda yy: g.rect(cx0, yy - 2, 9, 4, INK, 0.2, FILL), "พื้นที่แปลงที่ดิน"),
                       (lambda yy: g.line((cx0, yy), (cx0 + 9, yy), GRID, 0.12, Qt.DashLine), "เส้นกริด UTM"),
                       (lambda yy: g.text(cx0 + 4.5, yy, "ด.1", 2.3, INK, "c"), "หมายเลขด้าน (ดูตาราง)")):
        draw_(y)
        g.text(cx0 + 13, y, lab, 2.6)
        y += 6.0
    y += 2.0
    rows = [(nm, f"{q[0]:,.3f}", f"{q[1]:,.3f}") for nm, q in zip(names, pts)]
    y = _table(g, cx0, y, (26, 37, 41), ("หมุด", "E (ม.)", "N (ม.)"), rows, 2.4) + 4
    rows = [(f"ด.{s['i'] + 1}", f"{s['from']}-{s['to']}", f"{s['len']:,.2f}", s["az_dms"])
            for s in res["sides"]]
    y = _table(g, cx0, y, (12, 36, 20, 36), ("ด้าน", "จาก-ถึง", "ยาว (ม.)", "อะซิมุท"), rows, 2.3) + 4
    _title_block(g, cx0, max(y, 228.0), res, info, sc)


def _peg(g, p, mm, x, y):
    p.setPen(g.pen(INK, 0.3))
    p.setBrush(QColor("white"))
    p.drawEllipse(g.at(x, y), 1.1 * mm, 1.1 * mm)
    g.line((x - 1.6, y), (x + 1.6, y), INK, 0.2)
    g.line((x, y - 1.6), (x, y + 1.6), INK, 0.2)


def _north(g, x, y):
    """The north arrow: a split arrowhead, «เหนือ» over it (as the gazette's map)."""
    p = g.p
    p.setPen(g.pen(INK, 0.3))
    p.setBrush(INK)
    p.drawPolygon(QPolygonF([g.at(x, y - 10), g.at(x - 3.2, y + 3), g.at(x, y)]))
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([g.at(x, y - 10), g.at(x + 3.2, y + 3), g.at(x, y)]))
    g.text(x, y - 13.2, "เหนือ", 2.8, INK, "c", True)
    g.text(x, y + 6.4, "ทิศเหนือกริด", 2.2, INK, "c")


def _scale_bar(g, x, y, sc):
    """The representative fraction and a bar in alternate black and white parts (metres)."""
    L_m = _nice(sc * 0.06)                                          # about 60 mm of paper
    k = 1000.0 / sc
    w = L_m * k
    parts = 5 if abs(L_m / 5 - round(L_m / 5)) < 1e-9 else 4         # round figures under each part
    for i in range(parts):
        g.rect(x + w * i / parts, y, w / parts, 1.8, INK, 0.2, INK if i % 2 == 0 else QColor("white"))
        g.text(x + w * i / parts, y + 4.2, f"{L_m * i / parts:,.4g}", 2.2, INK, "c")
    g.text(x + w, y + 4.2, f"{L_m:,.0f} ม.", 2.2, INK, "c")
    g.text(x + w / 2, y - 4.0, f"มาตราส่วน 1 : {sc:,}", 3.0, INK, "c", True)


def _table(g, x, y, widths, heads, rows, size):
    h = size * 1.75
    g.rect(x, y, sum(widths), h, INK, 0.25, QColor("#E8EEF2"))
    cx = x
    for w_, t in zip(widths, heads):
        g.text(cx + w_ / 2, y + h / 2, t, size, INK, "c", True)
        cx += w_
    y += h
    for r in rows:
        cx = x
        for i, (w_, t) in enumerate(zip(widths, r)):
            g.text(cx + (1.2 if i == 0 else w_ - 1.2), y + h / 2, t, size, INK, "l" if i == 0 else "r")
            cx += w_
        g.line((x, y + h), (x + sum(widths), y + h), GRID, 0.12)
        y += h
    g.rect(x, y - h * (len(rows) + 1), sum(widths), h * (len(rows) + 1), INK, 0.25)
    return y


def _title_block(g, x, y, res, info, sc):
    w = 104.0
    rows = [("โครงการ", info.get("project") or "-"), ("ที่ตั้ง", info.get("place") or "-"),
            ("เนื้อที่", f"{res['area_rai']} ({res['area']:,.2f} ตร.ม.)"),
            ("ระบบพิกัด", f"UTM โซน {info.get('zone') or 47} {info.get('datum') or 'WGS 84'}"),
            ("มาตราส่วน", f"1 : {sc:,}"), ("ผู้สำรวจ", info.get("engineer") or "-"),
            ("วันที่", info.get("date") or "-")]
    h = 5.2
    for i, (a, b) in enumerate(rows):
        g.rect(x, y + i * h, 24, h, INK, 0.2, QColor("#F3F6F7"))
        g.rect(x + 24, y + i * h, w - 24, h, INK, 0.2)
        g.text(x + 1.2, y + i * h + h / 2, a, 2.4, INK, "l", True)
        g.text(x + 25.2, y + i * h + h / 2, b, 2.4, INK, "l")


def _inside(pts, x, y):
    c = False
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0:
            c = not c
    return c


def _seg_d(q, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy)


def write_pdf(path, res, info) -> str:
    w = QPdfWriter(str(path))
    w.setResolution(300)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A3), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0),
                                QPageLayout.Millimeter))
    w.setTitle(info.get("title") or "แผนที่แสดงแปลงที่ดิน")
    p = QPainter(w)
    if not p.isActive():
        raise OSError("เขียนไฟล์แผนที่ไม่ได้ — ปิดไฟล์เดิมที่เปิดค้างไว้ หรือเลือกโฟลเดอร์อื่น")
    draw(p, w.width() / W, res, info)
    p.end()
    return str(path)


def write_png(path, res, info, dpi: int = 200) -> str:
    mm = dpi / 25.4
    img = QImage(int(W * mm), int(H * mm), QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    draw(p, mm, res, info)
    p.end()
    img.save(str(path))
    return str(path)
