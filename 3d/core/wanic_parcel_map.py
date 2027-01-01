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
    # the province's water, roads, streams, contours round the parcel (owner 30 Dec), under it
    prov_ = info.get("province") if real else ""
    feat = set()
    if prov_:
        if _water(g, m, (mx0, my0, mx1, my1), prov_, cx, cy, k):
            feat.add("water")
        feat |= draw_features(g, m, (mx0, my0, mx1, my1), prov_, labels=False)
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
    y = legend_features(g, cx0, y, feat - {"place", "roadname"})
    y += 2.0
    rows = [(nm, f"{q[0]:,.3f}", f"{q[1]:,.3f}") for nm, q in zip(names, pts)]
    y = _table(g, cx0, y, (26, 37, 41), ("หมุด", "E (ม.)", "N (ม.)"), rows, 2.4) + 4
    rows = [(f"ด.{s['i'] + 1}", f"{s['from']}-{s['to']}", f"{s['len']:,.2f}", s["az_dms"])
            for s in res["sides"]]
    y = _table(g, cx0, y, (12, 36, 20, 36), ("ด้าน", "จาก-ถึง", "ยาว (ม.)", "อะซิมุท"), rows, 2.3) + 4
    _title_block(g, cx0, max(y, 228.0), res, info, sc)


ROAD, STREAM, CONTOUR, WATER = QColor("#5F6B75"), QColor("#2E8BC9"), QColor("#B0793C"), QColor(170, 210, 240)


def draw_features(g, m, box, prov, boxes=None, labels=True):
    """The province's roads (double line), streams (blue), contours (brown) and named places / road names in
    the map's box (mx0, my0, mx1, my1) — clipped to it; ``boxes`` the labels already placed. Returns the kinds
    drawn (for the legend)."""
    from core import wanic_zoning as Z
    if not prov:
        return set()
    L = Z.zone_lines(prov)
    if not L:
        return set()
    mx0, my0, mx1, my1 = box
    p = g.p
    p.save()
    p.setClipRect(g.r(mx0, my0, mx1 - mx0, my1 - my0))
    seen = set()

    def poly(arr):
        q = [m((float(a), float(b))) for a, b in arr]
        xs_, ys_ = [c[0] for c in q], [c[1] for c in q]
        if max(xs_) < mx0 or min(xs_) > mx1 or max(ys_) < my0 or min(ys_) > my1:
            return None
        return QPolygonF([g.at(*c) for c in q])
    for kind, col, w in (("contour", CONTOUR, 0.14), ("stream", STREAM, 0.35)):
        for arr in L.get(kind) or []:
            pl = poly(arr)
            if pl is None:
                continue
            p.setPen(g.pen(col, w))
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(pl)
            seen.add(kind)
    roads = [pl for pl in (poly(a) for a in L.get("road") or []) if pl is not None]
    for col, w in ((ROAD, 0.9), (QColor("white"), 0.55)):          # the road: a casing and its white middle
        p.setPen(g.pen(col, w))
        p.setBrush(Qt.NoBrush)
        for pl in roads:
            p.drawPolyline(pl)
    if roads:
        seen.add("road")
    p.restore()
    if labels:
        boxes = boxes if boxes is not None else []
        for t, e, n, k in L.get("_labels") or []:
            a = m((float(e), float(n)))
            if not (mx0 + 4 < a[0] < mx1 - 4 and my0 + 3 < a[1] < my1 - 3):
                continue
            w_ = g.width(t, 2.3) + 1.2
            bx = (a[0] - w_ / 2, a[1] - 1.8, a[0] + w_ / 2, a[1] + 1.8)
            if _boxes_hit(bx, boxes):
                continue
            boxes.append(bx)
            if k == "place":
                p.setPen(g.pen(RED, 0.25))
                p.setBrush(RED)
                p.drawEllipse(g.at(a[0], a[1] + 2.6), 0.7 * g.mm, 0.7 * g.mm)
                g.text(a[0], a[1], t, 2.3, RED, "c", True, mask=True)
                seen.add("place")
            else:
                g.text(a[0], a[1], t, 2.2, ROAD, "c", False, mask=True)
                seen.add("roadname")
    return seen


def legend_features(g, x, y, kinds):
    """The legend rows of the features drawn; returns the next y."""
    rows = [("road", "ถนน ทางหลวง ซอย"), ("stream", "คลอง ลำน้ำ ลำห้วย"), ("water", "แหล่งน้ำ อ่างเก็บน้ำ / ทะเล"),
            ("contour", "เส้นชั้นความสูง"), ("place", "สถานที่สำคัญ (ตามรายการในผังเมืองรวม)")]
    for k, lab in rows:
        if k not in kinds:
            continue
        if k == "road":
            g.line((x, y), (x + 9, y), ROAD, 0.9)
            g.line((x, y), (x + 9, y), QColor("white"), 0.55)
        elif k == "stream":
            g.line((x, y), (x + 9, y), STREAM, 0.35)
        elif k == "contour":
            g.line((x, y), (x + 9, y), CONTOUR, 0.14)
        elif k == "water":
            g.rect(x, y - 2, 9, 4, INK, 0.15, WATER)
        elif k == "place":
            g.p.setPen(g.pen(RED, 0.25))
            g.p.setBrush(RED)
            g.p.drawEllipse(g.at(x + 4.5, y), 0.7 * g.mm, 0.7 * g.mm)
        g.text(x + 13, y, lab, 2.5)
        y += 5.2
    return y


def _water(g, m, box, prov, cx, cy, k):
    """The sea and the reservoirs from the environmental map, light blue, under everything (a page without it)."""
    import numpy as np
    from PySide6.QtGui import QImage as _QI
    from core import wanic_zoning as Z
    maps = Z._zone_maps(prov) if prov else {}
    if "env" not in maps:
        return False
    cls, meta = maps["env"]
    mx0, my0, mx1, my1 = box
    ox, oy = (mx0 + mx1) / 2, (my0 + my1) / 2
    E0, E1 = cx - (ox - mx0) / k, cx + (mx1 - ox) / k
    N0, N1 = cy - (my1 - oy) / k, cy + (oy - my0) / k
    px = float(meta["px"])
    c0, c1 = max(0, int((E0 - meta["e0"]) / px)), min(cls.shape[1], int((E1 - meta["e0"]) / px) + 1)
    r0, r1 = max(0, int((meta["n0"] - N1) / px)), min(cls.shape[0], int((meta["n0"] - N0) / px) + 1)
    if c1 <= c0 or r1 <= r0:
        return False
    sub = cls[r0:r1, c0:c1]
    names = meta["classes"]
    wet = np.isin(sub, [names.index(n) + 1 for n in ("8", "น้ำ") if n in names])
    if not wet.any():
        return False
    rgb = np.zeros(sub.shape + (4,), np.uint8)
    rgb[wet] = (WATER.red(), WATER.green(), WATER.blue(), 255)
    img = _QI(rgb.data, rgb.shape[1], rgb.shape[0], rgb.shape[1] * 4, _QI.Format_RGBA8888).copy()
    a, b = m((meta["e0"] + c0 * px, meta["n0"] - r0 * px)), m((meta["e0"] + c1 * px, meta["n0"] - r1 * px))
    tw, th_ = int(abs(b[0] - a[0]) * g.mm), int(abs(b[1] - a[1]) * g.mm)
    if tw > img.width() and th_ > 0:
        img = img.scaled(tw, th_, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    g.p.save()
    g.p.setClipRect(g.r(mx0, my0, mx1 - mx0, my1 - my0))
    g.p.drawImage(g.r(a[0], a[1], b[0] - a[0], b[1] - a[1]), img)
    g.p.restore()
    return True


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
    tgt = sc * 0.06                                                  # at most about 60 mm of paper
    L_m = _nice(tgt)
    if L_m > tgt * 1.05:
        L_m = _nice(tgt / 2.5) if _nice(tgt / 2.5) * 2.5 <= tgt * 1.05 else _nice(tgt / 2)
        L_m = max(L_m, 1.0)
        while L_m * 2 <= tgt:
            L_m *= 2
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
    for i, (key, prov) in enumerate(pages(res, info)):
        if i:
            w.newPage()
        if key == "parcel":
            draw(p, w.width() / W, res, info)
        else:
            draw_zone(p, w.width() / W, res, dict(info, province=prov), key)
    p.end()
    return str(path)


def write_png(path, res, info, dpi: int = 200) -> list:
    """The sheets as PNG: ``path`` the parcel, ``…_ผังเมือง.png`` and ``…_สิ่งแวดล้อม.png`` beside it."""
    mm = dpi / 25.4
    out = []
    stem = str(path)[:-4] if str(path).lower().endswith(".png") else str(path)
    for key, prov in pages(res, info):
        img = QImage(int(W * mm), int(H * mm), QImage.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        if key == "parcel":
            draw(p, mm, res, info)
        else:
            draw_zone(p, mm, res, dict(info, province=prov), key)
        p.end()
        f = stem + {"parcel": "", "plan": "_ผังเมือง", "env": "_สิ่งแวดล้อม"}[key] + ".png"
        img.save(f)
        out.append(f)
    return out


# ---- the zoning pages (owner 30 Dec: «ให้มีสีตามผังเมือง และประกาศกระทรวงทรัพยากรธรรมชาติ … มีคำอธิบายว่าอยู่บริเวณไหน
# ก่อสร้างอะไรได้บ้าง … อ้างอิงมาจากจังหวัด»): the province's own maps at the end of its notices, round the parcel ----
def _wrap_lines(g, text, size, width):
    out, cur = [], ""
    for ch in str(text):
        if g.width(cur + ch, size) > width and cur:
            cut = max(cur.rfind(" "), cur.rfind("·"))
            if cut > len(cur) * 0.5:
                out.append(cur[:cut + 1].rstrip())
                cur = cur[cut + 1:].lstrip() + ch
            else:
                out.append(cur)
                cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def zone_findings(province: str, res: dict, use: str = "บ้านเดี่ยว") -> dict:
    """Where the parcel is and what may be built on it, from the province's notices: {"where": Z.locate at the
    parcel's inner point, "plan": [text], "env": [text], "check": Z.check lines}."""
    from core import wanic_zoning as Z
    t_ = res.get("tie")
    pts = t_["pts"] if t_ else res["pts"]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    inner = max(((x_, y_) for x_ in [min(xs) + (max(xs) - min(xs)) * i / 16 for i in range(1, 16)]
                 for y_ in [min(ys) + (max(ys) - min(ys)) * j / 16 for j in range(1, 16)] if _inside(pts, x_, y_)),
                key=lambda q: min(_seg_d(q, pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))),
                default=(sum(xs) / len(xs), sum(ys) / len(ys)))
    w = Z.locate(province, *inner)
    plan, env = [], []
    z = next((z for z in Z.plan_zones(province) if Z._norm(z.get("colour")) == Z._norm(w.get("colour"))), None)
    if z:
        plan.append(f"แปลงอยู่ใน ที่ดิน{z['colour']} = ประเภท{z['name']} ({z['doc']} {z.get('article', '')})")
        if z.get("main_uses"):
            plan.append(f"ใช้ประโยชน์หลักเพื่อ {z['main_uses']}")
        if z.get("other_pct") is not None:
            plan.append(f"กิจการอื่นได้ไม่เกินร้อยละ {z['other_pct']} ของ{z.get('other_of') or 'ที่ดินประเภทนี้'}"
                        + (f" ({z['amended_by']})" if z.get("amended_by") else ""))
        pro = list(z.get("prohibited") or [])
        if pro:
            plan.append("ห้ามใช้ประโยชน์ที่ดินเพื่อ: " + " · ".join(pro[:8]) + (" · …(ดูข้อความเต็มในกฎกระทรวง)"
                                                                               if len(pro) > 8 else ""))
    elif w.get("colour"):
        plan.append(f"แปลงอยู่ในที่ดิน{w['colour']} ({w.get('plan_doc', '')})")
    else:
        ext_ = Z.plan_map_extent(province)
        if ext_:
            # owner 1 Jan: say what the map the program has covers, and where the parcel is
            plan.append(f"แผนที่ผังเมืองที่มีในโปรแกรม ({ext_[4]}) ครอบคลุมเฉพาะ N {ext_[2]:,.0f}–{ext_[3]:,.0f} · "
                        f"E {ext_[0]:,.0f}–{ext_[1]:,.0f} — แปลงอยู่ที่ N {inner[1]:,.0f} E {inner[0]:,.0f} นอกแผนที่นี้ "
                        "ใช้ข้อกำหนดของผังเมืองรวมที่ใช้บังคับในพื้นที่ ตรวจสีที่ดินจาก LandsMaps ชั้น «ผังเมือง» "
                        "แล้วเลือกสีในหน้าตรวจผังเมือง")
        else:
            plan.append("ยังไม่มีแผนที่ผังเมืองของจังหวัดนี้ในโปรแกรม — ตรวจสีที่ดินจาก LandsMaps ชั้น «ผังเมือง»")
    ez = next((e for e in Z.env_zones(province) if str(e.get("no")) == str(w.get("env_no"))), None)
    if ez:
        env.append(f"แปลงอยู่ใน บริเวณที่ {w.get('env_label')} ({ez['doc']} {ez.get('article', '')})")
        env.append(ez.get("rule") or "")
        if ez.get("forbid"):
            env.append("ห้ามก่อสร้าง ดัดแปลง หรือเปลี่ยนการใช้อาคาร เว้นแต่กรณีที่ประกาศยกเว้น")
    elif w.get("env_no") == "8":
        env.append("แปลงอยู่ใน บริเวณที่ 8 ตามแผนที่ท้ายประกาศ — อ่านข้อกำหนดของบริเวณที่ 8 ในประกาศ")
    elif w.get("env_label"):
        env.append(f"แปลงอยู่ในบริเวณที่ {w['env_label']} ({w.get('env_doc', '')})")
    else:
        env.append("ยังไม่มีแผนที่ท้ายประกาศเขตคุ้มครองสิ่งแวดล้อมของจังหวัดนี้ในโปรแกรม")
    if w.get("shore_m") is not None:
        env.append(f"ห่างแนวชายฝั่งทะเลประมาณ {w['shore_m']:,.0f} ม.")
    chk = Z.check(province, w.get("colour") or "", use, shore_m=w.get("shore_m"), env_no=w.get("env_no") or "")
    return {"where": w, "plan": plan, "env": env, "check": chk, "inner": inner}


def distances(province: str, res: dict, reach: float = 5000.0) -> list:
    """From the parcel's boundary — its nearest point — to the sea's edge and to every named place within
    ``reach`` m (owner 30 Dec: «เส้นระยะจากทะเลมาถึงแปลงว่ากี่เมตร และสถานที่สำคัญ เช่น โรงเรียน วัด กี่เมตร»):
    [{"name", "kind" sea/place, "from": (E, N) on the parcel, "to": (E, N), "d": m}], nearest first."""
    import numpy as np
    from core import wanic_zoning as Z
    t_ = res.get("tie")
    pts = t_["pts"] if t_ else res["pts"]
    n = len(pts)
    edge = []                                                        # the boundary, a point every 2 m
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        k = max(1, int(math.dist(a, b) / 2.0))
        edge += [(a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k) for j in range(k)]
    E = np.array(edge, float)
    out = []

    def nearest(q):
        d = np.hypot(E[:, 0] - q[0], E[:, 1] - q[1])
        i = int(d.argmin())
        return (float(E[i, 0]), float(E[i, 1])), float(d[i])
    maps = Z._zone_maps(province) if province else {}
    if "env" in maps:
        cls, meta = maps["env"]
        names = meta["classes"]
        if "8" in names:
            px = float(meta["px"])
            cx, cy = float(E[:, 0].mean()), float(E[:, 1].mean())
            c0 = max(0, int((cx - reach - meta["e0"]) / px))
            c1 = min(cls.shape[1], int((cx + reach - meta["e0"]) / px) + 1)
            r0 = max(0, int((meta["n0"] - cy - reach) / px))
            r1 = min(cls.shape[0], int((meta["n0"] - cy + reach) / px) + 1)
            sub = cls[r0:r1, c0:c1] == names.index("8") + 1
            if sub.any() and not sub.all():
                # the sea's edge: a sea pixel beside one that is not
                edge_px = sub & ~(np.roll(sub, 1, 0) & np.roll(sub, -1, 0) & np.roll(sub, 1, 1) & np.roll(sub, -1, 1))
                ys, xs = np.nonzero(edge_px)
                if ys.size:
                    se = meta["e0"] + (c0 + xs + 0.5) * px
                    sn = meta["n0"] - (r0 + ys + 0.5) * px
                    best = None
                    for k0 in range(0, len(E), 64):                   # boundary points in chunks
                        blk = E[k0:k0 + 64]
                        d = np.hypot(blk[:, 0:1] - se[None, :], blk[:, 1:2] - sn[None, :])
                        j = int(d.argmin())
                        bi, si = divmod(j, d.shape[1])
                        if best is None or d[bi, si] < best[0]:
                            best = (float(d[bi, si]), (float(blk[bi, 0]), float(blk[bi, 1])),
                                    (float(se[si]), float(sn[si])))
                    if best and best[0] <= reach:
                        out.append({"name": "ชายฝั่งทะเล", "kind": "sea", "from": best[1], "to": best[2],
                                    "d": best[0]})
    seen = set()
    for t, e, nn, k in (Z.zone_lines(province).get("_labels") or []) if province else []:
        if k != "place" or t in seen:
            continue
        seen.add(t)
        f, d = nearest((float(e), float(nn)))
        if d <= reach:
            out.append({"name": t, "kind": "place", "from": f, "to": (float(e), float(nn)), "d": d})
    return sorted(out, key=lambda r: r["d"])


def _dist_lines(g, m, box, rows):
    """A dimension line from the parcel to each target, its length on it; one off the map ends at the frame."""
    mx0, my0, mx1, my1 = box
    for i, r in enumerate(rows):
        a, b = m(r["from"]), m(r["to"])
        col = WATER.darker(160) if r["kind"] == "sea" else RED
        # clip b to the frame
        bx_, by_ = b
        t = 1.0
        for lim, ax in ((mx0, 0), (mx1, 0), (my0, 1), (my1, 1)):
            da = b[ax] - a[ax]
            if abs(da) > 1e-9:
                tt = (lim - a[ax]) / da
                if 0 < tt < t:
                    t = tt
        q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        g.line(a, q, col, 0.3, Qt.DashLine)
        ang = math.atan2(q[1] - a[1], q[0] - a[0])
        for s_ in (-1, 1):                                          # an arrowhead at the target end
            g.line(q, (q[0] - 2.2 * math.cos(ang + s_ * 0.35), q[1] - 2.2 * math.sin(ang + s_ * 0.35)), col, 0.3)
        mid = ((a[0] + q[0]) / 2, (a[1] + q[1]) / 2)
        deg = -math.degrees(ang)
        if deg > 90 or deg < -90:
            deg += 180
        lab = f"{r['d']:,.0f} ม." + ("" if t >= 1.0 else f" → {r['name']}")
        g.text(mid[0], mid[1] - 1.6, lab, 2.4, col, "c", True, deg, mask=True)


def draw_zone(p: QPainter, mm: float, res: dict, info: dict, key: str):
    """One zoning page: the province's map (``key`` "plan" — the comprehensive plan's land use colours, or "env" —
    the environmental protection areas) round the parcel at a round scale, the parcel in red on it, the classes in
    view in a legend, where the parcel is and what may be built there, the source documents."""
    import numpy as np
    from PySide6.QtGui import QImage as _QI
    from core import wanic_zoning as Z
    prov = info.get("province") or Z.chosen_province()
    g = _Pen(p, mm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.fillRect(g.r(0, 0, W, H), QColor("white"))
    g.rect(8, 8, W - 16, H - 16, INK, 0.6)
    maps = Z._zone_maps(prov) if prov else {}
    title = {"plan": "แผนที่แสดงที่ตั้งแปลงที่ดินในผังเมืองรวม", "env": "แผนที่แสดงที่ตั้งแปลงที่ดินในเขตคุ้มครองสิ่งแวดล้อม"}[key]
    g.text(W / 2 - 64, 15.5, title, 5.6, INK, "c", True)
    g.text(W / 2 - 64, 22.0, f"จังหวัด{prov or '-'}" + (f" · {info['project']}" if info.get("project") else ""),
           3.4, INK, "c")
    mx0, my0, mx1, my1 = 26.0, 30.0, 282.0, 274.0
    t_ = res.get("tie")
    pts = t_["pts"] if t_ else res["pts"]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    want = max(span * 8.0, 1200.0)                                  # the parcel and some way round it
    need = want / (my1 - my0) * 1000.0
    sc = next((s for s in SCALES if s >= need), 50000)
    k = 1000.0 / sc
    ox, oy = (mx0 + mx1) / 2, (my0 + my1) / 2
    E0, E1 = cx - (ox - mx0) / k, cx + (mx1 - ox) / k
    N0, N1 = cy - (my1 - oy) / k, cy + (oy - my0) / k

    def m(q):
        return (ox + (q[0] - cx) * k, oy - (q[1] - cy) * k)
    present = []
    if key in maps:
        cls, meta = maps[key]
        px = float(meta["px"])
        c0 = max(0, int((E0 - meta["e0"]) / px))
        c1 = min(cls.shape[1], int((E1 - meta["e0"]) / px) + 1)
        r0 = max(0, int((meta["n0"] - N1) / px))
        r1 = min(cls.shape[0], int((meta["n0"] - N0) / px) + 1)
        if c1 > c0 and r1 > r0:
            sub = cls[r0:r1, c0:c1]
            names = meta["classes"]
            cols = meta.get("colours") or {}
            rgb = np.full(sub.shape + (4,), 255, np.uint8)
            rgb[..., 3] = 0
            yy, xx = np.indices(sub.shape)
            for i, nm in enumerate(names):
                hit = sub == i + 1
                if not hit.any() or nm == "แถบสีน้ำตาลอ่อน":
                    continue
                c = cols.get(nm) or [0.8, 0.8, 0.8]
                base = np.array([int(v * 255) for v in c[:3]], np.uint8)
                rgb[hit, :3] = base
                rgb[hit, 3] = 255
                if len(c) >= 6:                                    # hatched: stripes 20 m wide
                    hp = max(1, int(round(20.0 / px)))
                    st = (((xx + yy) // hp) % 2 == 0) & hit
                    rgb[st, :3] = np.array([int(v * 255) for v in c[3:6]], np.uint8)
                present.append(nm)
            img = _QI(rgb.data, rgb.shape[1], rgb.shape[0], rgb.shape[1] * 4, _QI.Format_RGBA8888).copy()
            ex0, ny1 = meta["e0"] + c0 * px, meta["n0"] - r0 * px
            a, b = m((ex0, ny1)), m((ex0 + (c1 - c0) * px, ny1 - (r1 - r0) * px))
            p.save()
            p.setClipRect(g.r(mx0, my0, mx1 - mx0, my1 - my0))
            p.setOpacity(0.85)
            # scaled up smoothly to the page (the classes stay as they are — only the drawing's edges are soft)
            tw, th_ = int(abs(b[0] - a[0]) * mm), int(abs(b[1] - a[1]) * mm)
            if tw > 0 and th_ > 0 and (tw > img.width() or th_ > img.height()):
                img = img.scaled(tw, th_, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(g.r(a[0], a[1], b[0] - a[0], b[1] - a[1]), img)
            p.restore()
    feat = set()
    if key == "plan" and _water(g, m, (mx0, my0, mx1, my1), prov, cx, cy, k):
        feat.add("water")
    if key == "env" and any(n in present for n in ("8", "น้ำ")):
        feat.add("water")
    if key == "plan" and "ขาว" in present:
        feat.add("road")
    feat |= draw_features(g, m, (mx0, my0, mx1, my1), prov)
    # the grid ticks on the neat line
    step = _nice((E1 - E0) / 6.0)
    e = math.ceil(E0 / step) * step
    while e < E1:
        x = ox + (e - cx) * k
        g.line((x, my0), (x, my1), GRID, 0.1, Qt.DashLine)
        g.text(x, my0 - 3.6, f"{e:,.0f}", 2.3, INK, "c")
        g.text(x, my1 + 3.6, f"{e:,.0f}", 2.3, INK, "c")
        e += step
    n_ = math.ceil(N0 / step) * step
    while n_ < N1:
        y = oy - (n_ - cy) * k
        g.line((mx0, y), (mx1, y), GRID, 0.1, Qt.DashLine)
        g.text(mx0 - 2.4, y, f"{n_:,.0f}", 2.3, INK, "r")
        g.text(mx1 + 2.4, y, f"{n_:,.0f}", 2.3, INK, "l")
        n_ += step
    g.rect(mx0, my0, mx1 - mx0, my1 - my0, INK, 0.5)
    dist_rows = distances(prov, res) if prov else []
    near = [r for r in dist_rows if r["kind"] == "sea"][:1] + [r for r in dist_rows if r["kind"] == "place"][:6]
    _dist_lines(g, m, (mx0, my0, mx1, my1), near)
    # the parcel: red, bold, with a ring and its name so it reads at this scale
    p.setPen(g.pen(RED, 0.7))
    p.setBrush(Qt.NoBrush)
    p.drawPolygon(QPolygonF([g.at(*m(q)) for q in pts]))
    cc = m((cx, cy))
    rr = max(span * k * 0.9, 6.0)
    p.setPen(g.pen(RED, 0.35, Qt.DashLine))
    p.drawEllipse(g.at(*cc), rr * mm, rr * mm)
    g.text(cc[0] + rr * 0.75 + 1.5, cc[1] - rr * 0.75 - 1.5, "แปลงที่ดิน", 3.0, RED, "l", True, mask=True)
    # the margin column
    cx0 = 300.0
    _north(g, cx0 + 14, 42)
    _scale_bar(g, cx0 + 32, 40, sc)
    y = 60.0
    g.text(cx0, y, "สัญลักษณ์", 3.4, INK, "l", True)
    g.line((cx0, y + 2.4), (cx0 + 22, y + 2.4), INK, 0.3)
    y += 7.0
    g.line((cx0, y), (cx0 + 9, y), RED, 0.7)
    g.text(cx0 + 13, y, "แนวเขตแปลงที่ดิน", 2.5)
    y += 5.2
    meta = maps[key][1] if key in maps else {}
    cols = meta.get("colours") or {}
    plan_names = {}
    try:
        plan_names = {z["colour"]: z["name"] for z in Z.plan_zones(prov)}
    except Exception:                                               # noqa: BLE001
        pass
    for nm in present:
        c = cols.get(nm) or [0.8, 0.8, 0.8]
        g.rect(cx0, y - 2.0, 9, 4, INK, 0.15, QColor(*[int(v * 255) for v in c[:3]]))
        if len(c) >= 6:
            for t in range(3):
                g.line((cx0 + 1 + t * 3, y + 2.0), (cx0 + 3 + t * 3, y - 2.0),
                       QColor(*[int(v * 255) for v in c[3:6]]), 0.5)
        if nm == "ขาว":
            continue                                               # the plan's roads: in «ถนน» below
        lab = (f"{nm} — {plan_names.get(nm, '')}" if key == "plan" else
               ("พื้นที่น้ำ/แหล่งน้ำ" if nm == "น้ำ" else f"บริเวณที่ {nm}"))
        for j, ln in enumerate(_wrap_lines(g, lab, 2.4, 92)[:2]):
            g.text(cx0 + 13, y + j * 3.2, ln, 2.4)
        y += 5.2 + (3.2 if g.width(lab, 2.4) > 92 else 0)
        if y > 120:
            break
    y = legend_features(g, cx0, y + 1.0, feat)
    if near:
        g.line((cx0, y), (cx0 + 9, y), RED, 0.3, Qt.DashLine)
        g.text(cx0 + 13, y, "เส้นระยะจากแนวเขตแปลง (ม.)", 2.5)
        y += 5.2
        y = _table(g, cx0, y + 1.0, (70, 24), ("ระยะจากแปลงถึง", "ระยะ (ม.)"),
                   [(r["name"], f"{r['d']:,.0f}") for r in near], 2.3) + 2.0
    # where the parcel is and what may be built there
    y = max(y + 4, 150.0)
    fz = zone_findings(prov, res, info.get("use") or "บ้านเดี่ยว") if prov else {"plan": [], "env": [], "check": []}
    g.text(cx0, y, "ที่ตั้งแปลงและสิ่งที่ก่อสร้างได้", 3.4, INK, "l", True)
    g.line((cx0, y + 2.4), (cx0 + 50, y + 2.4), INK, 0.3)
    y += 7.0
    body = fz["plan"] if key == "plan" else fz["env"]
    if key == "plan":
        body = body + [t for s_, t in fz["check"] if s_ in ("ได้", "ห้าม") and "บริเวณที่" not in t][:3]
    else:
        body = body + [t for s_, t in fz["check"] if s_ == "ห้าม" and "บริเวณที่" in t][:2]
    for t in body:
        for ln in _wrap_lines(g, "• " + t, 2.5, 104):
            if y > 262:
                break
            g.text(cx0, y, ln, 2.5)
            y += 3.6
        y += 1.0
    note = ("ที่มา: " + (meta.get("title") or "แผนที่ท้ายประกาศของจังหวัด") +
            " — อ่านจากแผนที่ ความละเอียดประมาณ ±10–25 ม. เป็นข้อมูลเบื้องต้น ยืนยันกับสำนักงานโยธาธิการและผังเมืองจังหวัด"
            " / สำนักงานทรัพยากรธรรมชาติและสิ่งแวดล้อมจังหวัดก่อนยื่นขออนุญาต")
    yy = 266.0
    for ln in _wrap_lines(g, note, 2.1, 104)[:4]:
        g.text(cx0, yy, ln, 2.1, GRID)
        yy += 2.9
    g.text(mx0, my1 + 8.0, f"พิกัดฉาก UTM โซน {info.get('zone') or 47} WGS 84 · ช่วงกริด {step:,.0f} ม. · มาตราส่วน "
           f"1 : {sc:,}", 2.4, INK)


def pages(res, info) -> list:
    """The sheets of the map file: the parcel, then — when the province has the maps and the pegs are on real
    coordinates — its town plan and its environmental areas."""
    from core import wanic_zoning as Z
    out = [("parcel", None)]
    prov = info.get("province") or Z.chosen_province()
    t_ = res.get("tie")
    pts = t_["pts"] if t_ else res["pts"]
    cx = sum(q[0] for q in pts) / len(pts)
    cy = sum(q[1] for q in pts) / len(pts)
    if prov and 100_000 < cx < 900_000 and 100_000 < cy < 2_500_000:
        maps = Z._zone_maps(prov)
        for key in ("plan", "env"):
            if key in maps:
                out.append((key, prov))
    return out
