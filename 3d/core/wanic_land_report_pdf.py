# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รายงานสำรวจแปลงที่ดิน — the client's report as an A4 PDF: cover, one-page summary, location, boundary plan, tables,
heights, slopes, sections, earthwork, photographs, how it was measured and what comes next."""
from __future__ import annotations

import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QPen, QPolygonF)

from core import wanic_land_report as L
from core.wanic_calc_book import latin_digits
from core.wanic_landcheck import _clip, inside
from core.wanic_sitemap import nice_bar

NAVY, TEAL, GOLD = QColor("#0E2A3B"), QColor("#1F7A6D"), QColor("#E0A030")
INK, GREY, PALE, LINE = QColor("#1B2733"), QColor("#66727E"), QColor("#F3F6F7"), QColor("#D5DCE0")
WHITE, RED, BLUE = QColor("#FFFFFF"), QColor("#C2412D"), QColor("#2F6DB5")
RAMP = ((0, (74, 137, 104)), (.25, (142, 181, 112)), (.5, (232, 214, 140)), (.75, (205, 150, 92)), (1, (150, 92, 66)))
BANDS = [QColor(c) for c in ("#4E9F6E", "#A5CE74", "#F1D867", "#EFA24A", "#DB6540", "#9C2F35")]
MID, LEFT, RIGHT = Qt.AlignCenter, Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
SCALES = (50, 100, 200, 250, 400, 500, 750, 1000, 1250, 1500, 2000, 2500, 4000, 5000, 7500, 10000, 15000, 20000, 25000, 50000)


SERVICES = (("แผนที่เส้นชั้นความสูงฉบับเต็ม", "แบบไฟล์ DXF พร้อมต้นไม้ อาคาร ถนน และสาธารณูปโภค สำหรับผู้ออกแบบ"),
            ("แบบปรับระดับและงานดิน", "เลือกระดับที่ประหยัด คิดปริมาณตัด–ถม และตรวจปริมาณดินที่ถมจริง"),
            ("วางผังอาคารและถนน", "ปักตำแหน่งเสา แนวรั้ว และระดับอ้างอิงให้ผู้รับเหมา"),
            ("ผังระบายน้ำและทางเข้า", "กำหนดแนวราง ท่อ และความลาดจากระดับจริงของแปลง"),
            ("ภาพถ่ายทางอากาศด้วยโดรน", "ภาพถ่ายต่อเนื่องและแบบจำลอง 3 มิติของแปลงและพื้นที่รอบข้าง"),
            ("ติดตามความก้าวหน้า", "สำรวจซ้ำเป็นงวด เทียบกับแบบ พร้อมรายงานปริมาณงาน"))


def satellite(land, zone, datum="WGS84", opener=None, progress=None) -> list:
    """The close picture and the vicinity for ``write(maps=)``; pictures that did not come are left out."""
    from core import wanic_sitemap as M
    pos = L.position(land, zone, datum)
    if not pos:
        return []
    out = []
    for title, far, px in (("ภาพถ่ายดาวเทียมของแปลง", 0, 1600), ("ที่ตั้งและบริเวณโดยรอบ", 1, 1600)):
        pts = pos["corners"]
        if far:                                                   # about 1.5 km to each side
            la, lo = pos["mid"]
            pts = [(la - .0135, lo - .014), (la + .0135, lo + .014)]
        view = M.fit_view(pts, 180, 108, max_px=px, margin=.45 if not far else 0)
        got = M.fetch_tiles(view, opener=opener, progress=progress)
        if len(got) < .6 * len(view.tiles()):
            continue
        img = QImage(math.ceil(view.w_px), math.ceil(view.h_px), QImage.Format_RGB32)
        img.fill(QColor("#DDE3E6"))
        p = QPainter(img)
        for (x, y), data in got.items():
            t = QImage.fromData(data)
            if not t.isNull():
                p.drawImage(QPointF(*view.tile_offset(x, y)), t)
        p.end()
        ring = [(a / view.w_mm, 1 - b / view.h_mm) for a, b in (view.to_box(*q) for q in pos["corners"])]
        out.append((title, img, ring, M.SOURCES["esri"][2]))
    return out


def tint(t: float) -> tuple:
    t = min(max(t, 0.0), 1.0)
    for (a, ca), (b, cb) in zip(RAMP, RAMP[1:]):
        if t <= b:
            u = (t - a) / (b - a)
            return tuple(x + u * (y - x) for x, y in zip(ca, cb))
    return RAMP[-1][1]


class Report:
    """The page is 210 × 297 units (mm) whatever the resolution."""

    def __init__(self, path, info: dict):
        self.w = QPdfWriter(str(path))
        self.w.setResolution(300)
        self.w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0),
                                         QPageLayout.Millimeter))
        self.w.setTitle(f"รายงานสำรวจแปลงที่ดิน {info.get('project', '')}".strip())
        self.p = QPainter(self.w)
        if not self.p.isActive():
            raise OSError("เขียนไฟล์รายงานไม่ได้ — ปิดไฟล์เดิมที่เปิดค้างไว้ หรือเลือกโฟลเดอร์อื่น")
        self.p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.mm = self.w.width() / 210.0
        self.info, self.n = info, 1

    # -- drawing in millimetres
    def r(self, x, y, w, h) -> QRectF:
        return QRectF(x * self.mm, y * self.mm, w * self.mm, h * self.mm)

    def at(self, x, y) -> QPointF:
        return QPointF(x * self.mm, y * self.mm)

    def pen(self, color, w=.2, style=Qt.SolidLine):
        q = QPen(color, w * self.mm, style)
        q.setJoinStyle(Qt.RoundJoin)
        return q

    def font(self, size, bold=False) -> QFont:
        f = QFont()
        f.setFamilies(["TH Sarabun New", "TH SarabunPSK", "Laksaman", "Tahoma", "Loma"])
        f.setPixelSize(max(1, round(size * self.mm)))
        f.setBold(bold)
        return latin_digits(f)

    def box(self, x, y, w, h, fill=None, line=None, radius=0.0, lw=.2):
        self.p.setPen(self.pen(line, lw) if line else Qt.NoPen)
        self.p.setBrush(fill if fill is not None else Qt.NoBrush)
        self.p.drawRoundedRect(self.r(x, y, w, h), radius * self.mm, radius * self.mm)

    def text(self, x, y, w, h, t, size=4.0, color=INK, align=LEFT, bold=False, wrap=False) -> float:
        """Text in its box, made smaller until it fits; the height used."""
        flags = int(align) | (int(Qt.TextWordWrap) if wrap else 0)
        while True:
            f = self.font(size, bold)
            b = QFontMetricsF(f).boundingRect(QRectF(0, 0, w * self.mm, 1e6 if wrap else h * self.mm), flags, str(t))
            if (b.width() <= w * self.mm + 1 and b.height() <= h * self.mm * (1.0 if wrap else 3)) or size < 1.6:
                break
            size *= .94
        self.p.setFont(f)
        self.p.setPen(color)
        self.p.drawText(self.r(x, y, w, h), flags, str(t))
        return b.height() / self.mm

    def tag(self, x, y, t, size=2.8, color=INK, angle=0.0, bold=False, back=True):
        """A label centred on a point of a map, on a pale ground so lines do not cross it."""
        f = self.font(size, bold)
        m = QFontMetricsF(f)
        b = m.boundingRect(str(t))
        self.p.save()
        self.p.translate(self.at(x, y))
        self.p.rotate(angle)
        c = QRectF(-b.width() / 2 - .5 * self.mm, -b.height() * .42, b.width() + self.mm, b.height() * .84)
        if back:
            self.p.setPen(Qt.NoPen)
            self.p.setBrush(QColor(255, 255, 255, 205))
            self.p.drawRoundedRect(c, .5 * self.mm, .5 * self.mm)
        self.p.setFont(f)
        self.p.setPen(color)
        self.p.drawText(c, int(Qt.AlignCenter), str(t))
        self.p.restore()

    # -- pages
    def page(self, title: str, sub: str = ""):
        self.w.newPage()
        self.n += 1
        self.box(0, 0, 210, 20, NAVY)
        self.box(0, 20, 210, 1.2, GOLD)
        self.text(15, 3.5, 130, 9, title, 6.4, WHITE, bold=True)
        self.text(15, 11.8, 130, 6, sub, 3.6, QColor("#BFD0DA"))
        self.text(140, 5, 55, 10, self.info.get("project", ""), 3.8, WHITE, RIGHT)
        self.p.setPen(self.pen(LINE))
        self.p.drawLine(self.at(15, 283), self.at(195, 283))
        self.text(15, 284, 140, 6, f"{self.info['engineer']} · {self.info['qualification']}"
                  + (f" · โทร. {self.info['phone']}" if self.info.get("phone") else ""), 3.3, GREY)
        self.text(165, 284, 30, 6, f"หน้า {self.n}", 3.3, GREY, RIGHT)
        if self.info.get("sample"):
            self.p.save()
            self.p.translate(self.at(105, 160))
            self.p.rotate(-50)
            self.p.setFont(self.font(34, True))
            self.p.setPen(QColor(194, 65, 45, 24))
            self.p.drawText(self.r(-140, -30, 280, 60), int(Qt.AlignCenter), "ตัวอย่าง")
            self.p.restore()

    def head(self, x, y, t, w=180):
        self.box(x, y + .8, 1.4, 5.4, GOLD)
        self.text(x + 3.4, y, w - 4, 7, t, 4.9, NAVY, bold=True)

    def table(self, x, y, widths, heads, rows, h=6.2, size=3.5, aligns=None):
        self.box(x, y, sum(widths), h + .8, NAVY)
        cx = x
        for w, t in zip(widths, heads):
            self.text(cx + 1, y, w - 2, h + .8, t, size, WHITE, MID, True)
            cx += w
        y += h + .8
        for i, row in enumerate(rows):
            if i % 2:
                self.box(x, y, sum(widths), h, PALE)
            cx = x
            for k, (w, t) in enumerate(zip(widths, row)):
                self.text(cx + 1.2, y, w - 2.4, h, t, size, INK, aligns[k] if aligns else RIGHT if k else MID)
                cx += w
            y += h
            self.p.setPen(self.pen(LINE, .12))
            self.p.drawLine(self.at(x, y), self.at(x + sum(widths), y))
        return y


class Map:
    """The parcel, north up, at a round scale in a box of the page."""

    def __init__(self, rep: Report, land, x, y, w, h, margin=14.0):
        xs, ys = [p[0] for p in land.ring], [p[1] for p in land.ring]
        need = max((max(xs) - min(xs)) / (w - 2 * margin), (max(ys) - min(ys)) / (h - 2 * margin))      # m per mm
        self.scale = next((s for s in SCALES if s / 1000 >= need), math.ceil(need) * 1000)
        self.k = 1000 / self.scale
        self.rep, self.land, self.box = rep, land, (x, y, w, h)
        self.c = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        self.o = x + w / 2, y + h / 2

    def xy(self, p) -> tuple:
        return self.o[0] + (p[0] - self.c[0]) * self.k, self.o[1] - (p[1] - self.c[1]) * self.k

    def q(self, p) -> QPointF:
        return self.rep.at(*self.xy(p))

    def poly(self, ring) -> QPolygonF:
        return QPolygonF([self.q(p) for p in ring])

    def frame(self, grid=True):
        r, (x, y, w, h) = self.rep, self.box
        r.box(x, y, w, h, WHITE, LINE, 0, .3)
        if not grid:
            return
        step = next(s for s in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000) if s * self.k >= 24)
        E0, N0 = self.land.origin
        r.p.setPen(r.pen(QColor("#E3E9EC"), .15))
        left, top = self.c[0] - w / 2 / self.k + E0, self.c[1] + h / 2 / self.k + N0
        e = math.ceil(left / step) * step
        while (e - left) * self.k < w:
            px = x + (e - left) * self.k
            r.p.setPen(r.pen(QColor("#E3E9EC"), .15))
            r.p.drawLine(r.at(px, y), r.at(px, y + h))
            if 9 < px - x < w - 30:
                r.text(px - 14, y + h - 4.2, 28, 4, f"E {e:,.0f}", 2.4, GREY, MID)
            e += step
        n = math.floor(top / step) * step
        while (top - n) * self.k < h:
            py = y + (top - n) * self.k
            r.p.setPen(r.pen(QColor("#E3E9EC"), .15))
            r.p.drawLine(r.at(x, py), r.at(x + w, py))
            if 26 < py - y < h - 14:
                r.p.save()
                r.p.translate(r.at(x + 2.6, py))
                r.p.rotate(-90)
                r.text(-14, -2, 28, 4, f"N {n:,.0f}", 2.4, GREY, MID)
                r.p.restore()
            n -= step

    def dress(self):
        """North arrow and scale bar."""
        r, (x, y, w, h) = self.rep, self.box
        ax, ay = x + w - 10, y + 13
        r.p.setPen(r.pen(NAVY, .3))
        r.p.setBrush(NAVY)
        r.p.drawPolygon(QPolygonF([r.at(ax, ay - 7), r.at(ax - 3, ay + 4), r.at(ax, ay + 1.5)]))
        r.p.setBrush(WHITE)
        r.p.drawPolygon(QPolygonF([r.at(ax, ay - 7), r.at(ax + 3, ay + 4), r.at(ax, ay + 1.5)]))
        r.text(ax - 5, ay + 4.2, 10, 5, "N", 4, NAVY, MID, True)
        bar = nice_bar(1 / self.k, 34)
        bx, by = x + 6, y + 8
        r.box(bx - 2, by - 6, bar * self.k + 18, 10.5, QColor(255, 255, 255, 225), None, 1)
        for i in range(2):
            r.box(bx + i * bar * self.k / 2, by - 1, bar * self.k / 2, 1.3, NAVY if i == 0 else WHITE, NAVY, 0, .15)
        r.text(bx - 2, by - 5.6, 60, 4, f"มาตราส่วน 1:{self.scale:,}", 2.9, NAVY, bold=True)
        r.text(bx - 2, by + .4, 5, 4, "0", 2.5, INK, MID)
        r.text(bx + bar * self.k - 6, by + .4, 18, 4, f"{bar:g} ม.", 2.5, INK, MID)

    def outline(self, w=.7, color=NAVY):
        self.rep.p.setPen(self.rep.pen(color, w))
        self.rep.p.setBrush(Qt.NoBrush)
        self.rep.p.drawPolygon(self.poly(self.land.ring))

    def pegs(self, names=True, size=2.9, z=False):
        r = self.rep
        ring = self.land.ring
        cx, cy = sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
        last = None
        for (name, _N, _E, Z, _t), p in zip(self.land.corners, ring):
            x, y = self.xy(p)
            r.p.setPen(r.pen(WHITE, .3))
            r.p.setBrush(RED)
            r.p.drawEllipse(r.at(x, y), 1.05 * r.mm, 1.05 * r.mm)
            if not names or (last and math.dist(last, (x, y)) < 5):
                continue
            last = x, y
            d = math.hypot(p[0] - cx, p[1] - cy) or 1
            r.tag(x + (p[0] - cx) / d * 5.6, y - (p[1] - cy) / d * 4.6, f"{name}" + (f"  {Z:.2f}" if z else ""), size, RED, bold=True)

    def raster(self, px=900):
        """Height tint and hill shade as one picture, painted inside the parcel only."""
        import numpy as np
        r, ring = self.rep, self.land.ring
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        s = max(x1 - x0, y1 - y0) / px
        w, h = max(int((x1 - x0) / s), 2), max(int((y1 - y0) / s), 2)
        gx, gy = np.linspace(x0, x1, w), np.linspace(y1, y0, h)
        z = L.heights(self.land, np.column_stack([np.tile(gx, h), np.repeat(gy, w)])).reshape(h, w)
        lo, hi = self.land.zmin[0], self.land.zmax[0]
        t = np.clip(np.nan_to_num((z - lo) / max(hi - lo, 1e-6)), 0, 1)
        rgb = np.stack([np.interp(t, [a for a, _c in RAMP], [c[i] for _a, c in RAMP]) for i in range(3)], axis=-1)
        ex = min(max(.25 * max(x1 - x0, y1 - y0) / max(hi - lo, 1e-6) / 3, 1), 12)
        dy, dx = np.gradient(np.nan_to_num(z, nan=lo) * ex, (y0 - y1) / (h - 1), (x1 - x0) / (w - 1))
        n = np.sqrt(dx * dx + dy * dy + 1)
        shade = np.clip((.5 * dx - .5 * dy + .7071) / n, 0, 1)                # light from the north-west, 45° up
        rgb = np.clip(rgb * (.62 + .53 * shade[..., None]), 0, 255).astype(np.uint8)
        img = QImage(rgb.tobytes(), w, h, 3 * w, QImage.Format_RGB888).copy()
        path = QPainterPath()
        path.addPolygon(self.poly(ring))
        path.closeSubpath()
        r.p.save()
        r.p.setClipPath(path)
        r.p.drawImage(QRectF(self.q((x0, y1)), self.q((x1, y0))), img)
        r.p.restore()

    def contours(self, step, labels=True, color=QColor("#5A3A24")):
        r = self.rep
        placed = [self.xy(e[1:]) for e in (self.land.zmin, self.land.zmax)]
        for level, lines in L.contours(self.land, step).items():
            major = round(level / step) % 5 == 0
            r.p.setPen(r.pen(color, .38 if major else .16))
            for a, b in lines:
                r.p.drawLine(self.q(a), self.q(b))
            if not labels or not (major or self.land.zmax[0] - self.land.zmin[0] < 7 * step):
                continue
            best = None
            for a, b in lines:                      # a place clear of the other labels, away from the edge
                m = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                x, y = self.xy(m)
                edge = min(L._off(p, q, m) for p, q in zip(self.land.ring, self.land.ring[1:] + self.land.ring[:1])) * self.k
                gap = min((math.dist((x, y), q) for q in placed), default=60)
                score = min(edge, 12) + min(gap, 25) + min(math.dist(a, b) * self.k, 8)
                if gap > 13 and edge > 4 and (best is None or score > best[0]):
                    best = score, x, y, math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
            if best:
                _s, x, y, ang = best
                ang = (ang + 90) % 180 - 90
                placed.append((x, y))
                r.tag(x, y, f"{level:g}" if step >= 1 else f"{level:.2f}", 2.5, color, ang, True)


def view3d(rep: Report, land, x, y, w, h, wire=False, n=46) -> float:
    """The parcel as a block of ground seen from its low side; how many times the heights are stretched."""
    import numpy as np
    xs, ys = [p[0] for p in land.ring], [p[1] for p in land.ring]
    size = max(max(xs) - min(xs), max(ys) - min(ys))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    rise = max(land.zmax[0] - land.zmin[0], 1e-6)
    ex = min(max(round(.2 * size / rise, 1), 1.0), 20.0)
    look = land.trend[1] if land.trend[0] > .3 else 200.0           # stand downhill, look up
    a = math.radians(look + 28)
    ux, uy = -math.cos(a), math.sin(a)                                # to the right on the page
    dx, dy = -math.sin(a), -math.cos(a)                               # away from the eye
    tilt = math.sin(math.radians(34)), math.cos(math.radians(34))
    base = land.zmin[0] - max(.05 * size / ex, rise * .15)

    def flat(px, py, z):
        px, py = px - cx, py - cy
        return px * ux + py * uy, (px * dx + py * dy) * tilt[0] + (z - base) * ex * tilt[1], px * dx + py * dy
    s = size / n
    cells = []
    i0, j0 = math.floor(min(xs) / s), math.floor(min(ys) / s)
    for j in range(j0, math.floor(max(ys) / s) + 1):
        for i in range(i0, math.floor(max(xs) / s) + 1):
            c = [(i * s, j * s), ((i + 1) * s, j * s), ((i + 1) * s, (j + 1) * s), (i * s, (j + 1) * s)]
            part = _clip(land.ring if L._area(land.ring) > 0 else land.ring[::-1], c)
            if len(part) > 2 and abs(L._area(part)) > s * s * 1e-4:
                cells.append(part)
    node = [p for c in cells for p in c]
    rim = []
    for p, q in zip(land.ring, land.ring[1:] + land.ring[:1]):
        m = max(1, round(math.dist(p, q) / s))
        rim += [((p[0] + (q[0] - p[0]) * k / m, p[1] + (q[1] - p[1]) * k / m),
                 (p[0] + (q[0] - p[0]) * (k + 1) / m, p[1] + (q[1] - p[1]) * (k + 1) / m)) for k in range(m)]
    z = L.ground(land, node + [p for e in rim for p in e])
    faces, at = [], 0
    for c in cells:
        zs = z[at:at + len(c)]
        at += len(c)
        f = [flat(*p, float(v)) for p, v in zip(c, zs)]
        # shade from the cell's own plane
        M = np.column_stack([np.array(c) - np.mean(c, axis=0), np.ones(len(c))])
        g = np.linalg.lstsq(M, zs, rcond=None)[0] * ex
        light = max(0, (.5 * g[0] - .5 * g[1] + .7071) / math.sqrt(g[0] ** 2 + g[1] ** 2 + 1))
        t = tint((float(np.mean(zs)) - land.zmin[0]) / rise)
        faces.append((sum(q[2] for q in f) / len(f), [q[:2] for q in f],
                      QColor(*(int(min(255, v * (.55 + .62 * light))) for v in t))))
    for (p, q) in rim:
        zp, zq = float(z[at]), float(z[at + 1])
        at += 2
        f = [flat(*p, zp), flat(*q, zq), flat(*q, base), flat(*p, base)]
        nx, ny = q[1] - p[1], -(q[0] - p[0])
        if L._area(land.ring) < 0:
            nx, ny = -nx, -ny
        if nx * dx + ny * dy > 0:                                      # faces away: hidden behind the ground
            continue
        side = (nx * ux + ny * uy) / math.hypot(nx, ny)
        c = 118 + 26 * side
        faces.append(((f[0][2] + f[1][2]) / 2 - s * .6, [q_[:2] for q_ in f], QColor(int(c), int(c * .78), int(c * .6))))
    faces.sort(key=lambda f: -f[0])
    al = [q for f in faces for q in f[1]]
    lo = min(q[0] for q in al), min(q[1] for q in al)
    hi = max(q[0] for q in al), max(q[1] for q in al)
    k = min(w / (hi[0] - lo[0]), h / (hi[1] - lo[1]))
    ox, oy = x + (w - (hi[0] - lo[0]) * k) / 2, y + (h + (hi[1] - lo[1]) * k) / 2

    def on(q):
        return rep.at(ox + (q[0] - lo[0]) * k, oy - (q[1] - lo[1]) * k)
    for _d, f, c in faces:
        rep.p.setPen(rep.pen(c, .12))
        rep.p.setBrush(c)
        rep.p.drawPolygon(QPolygonF([on(q) for q in f]))
    step = L.interval(land)
    for level, lines in L.contours(land, step).items():
        rep.p.setPen(rep.pen(QColor(255, 255, 255, 150) if wire else QColor(80, 50, 30, 130),
                             .3 if round(level / step) % 5 == 0 else .13))
        for p, q in lines:
            rep.p.drawLine(on(flat(*p, level)), on(flat(*q, level)))
    if not wire:
        for (name, *_r), p, v in zip(land.corners, land.ring, L.ground(land, land.ring)):
            q = on(flat(*p, float(v)))
            rep.p.setPen(rep.pen(RED, .3))
            rep.p.drawLine(q, QPointF(q.x(), q.y() - 5 * rep.mm))
            rep.tag(q.x() / rep.mm, q.y() / rep.mm - 6.4, name, 2.9, RED, bold=True)
        # which way is north, on the ground
        cxy = rep.at(x + 11, y + h - 9)
        nx, ny = uy, -dy * tilt[0]
        m = math.hypot(nx, ny) or 1
        tip = QPointF(cxy.x() + nx / m * 7 * rep.mm, cxy.y() + ny / m * 7 * rep.mm)
        rep.p.setPen(rep.pen(NAVY, .6))
        rep.p.drawLine(cxy, tip)
        rep.tag((tip.x() + nx / m * 3 * rep.mm) / rep.mm, (tip.y() + ny / m * 3 * rep.mm) / rep.mm, "N", 3.6, NAVY, bold=True, back=False)
    return ex


def _bars(r, x, y, w, rows, total):
    """Rows of (colour, name, area, note) as bars of their share."""
    for c, name, a, note in rows:
        share = a / total * 100
        r.box(x, y + 1, 5, 4.6, c, None, .6)
        r.text(x + 7, y, 40, 6.6, name, 3.6, INK, bold=True)
        r.box(x + 48, y + 1.7, 44, 3.2, PALE, None, .8)
        if share > .05:
            r.box(x + 48, y + 1.7, max(44 * share / 100, .8), 3.2, c, None, .8)
        r.text(x + 93, y, 14, 6.6, f"{share:.1f} %", 3.4, INK, RIGHT)
        r.text(x + 109, y, w - 109, 6.6, note, 3.2, GREY)
        y += 7.4
    return y


def _area_text(m2):
    a = L.rai_text(m2).split()
    return f"{a[0]}–{a[2]}–{a[4]}"


def write(path, land, info: dict, *, zone=None, datum="WGS84", deed=0.0, road=None, maps=(), photos=(), services=()) -> int:
    """The report; the number of pages. ``maps``: (title, QImage, (x, y) of the corners as shares of the picture, credit);
    ``photos``: (QImage, caption). info: project, client, place, date, deed_no, engineer, qualification, licence, phone,
    contact, datum_note, bench, method, accuracy, note, sample."""
    info = {"project": "", "engineer": "", "qualification": "", **{k: v for k, v in info.items() if v}}
    pos = L.position(land, zone, datum)
    r = Report(path, info)
    try:
        _cover(r, land, pos)
        _summary(r, land, pos, zone, datum, deed, road)
        if maps:
            _maps(r, land, pos, maps)
        _boundary(r, land, zone, datum)
        _tables(r, land, pos)
        _heights(r, land)
        _slopes(r, land)
        _sections(r, land)
        _earth(r, land, road)
        for i in range(0, len(photos), 4):
            _photos(r, photos[i:i + 4], i)
        _closing(r, land, pos, zone, datum, services)
        return r.n
    finally:
        r.p.end()


def _cover(r, land, pos):
    p, i = r.p, r.info
    g = QLinearGradient(r.at(0, 0), r.at(60, 297))
    g.setColorAt(0, QColor("#0A1F2D"))
    g.setColorAt(.6, QColor("#123B4E"))
    g.setColorAt(1, QColor("#1D6A62"))
    p.fillRect(r.r(0, 0, 210, 297), g)
    r.box(18, 24, 16, 1.4, GOLD)
    r.text(18, 28, 174, 8, "รายงานการสำรวจ", 6.4, QColor("#C9DADF"))
    r.text(18, 37, 174, 18, i["project"] or "แปลงที่ดิน", 14, WHITE, bold=True)
    r.text(18, 57, 174, 14, i.get("place", ""), 5.2, QColor("#DCE8EA"), Qt.AlignLeft | Qt.AlignTop, wrap=True)
    view3d(r, land, 16, 76, 178, 108, wire=True, n=70)
    cards = ((_area_text(land.area), "ไร่–งาน–ตารางวา"), (f"{land.zmax[0] - land.zmin[0]:.2f} ม.", "ความสูงต่างกันในแปลง"),
             (f"{land.slope_mean:.1f} %", "ความลาดเฉลี่ย"),
             (L.compass(land.trend[1]) if land.trend[0] >= .3 else "เกือบราบ", "ลาดลงไปทางทิศ" if land.trend[0] >= .3 else "ลักษณะพื้นที่"))
    for k, (v, t) in enumerate(cards):
        x = 18 + k * 44.2
        r.box(x, 194, 41.4, 27, QColor(255, 255, 255, 26), QColor(255, 255, 255, 70), 2, .2)
        r.box(x, 194, 41.4, 1.1, GOLD)
        r.text(x + 2, 199, 37.4, 10, v, 6.6, WHITE, MID, True)
        r.text(x + 2, 210, 37.4, 7, t, 3.5, QColor("#C9DADF"), MID)
    p.setPen(r.pen(QColor(255, 255, 255, 70), .2))
    p.drawLine(r.at(18, 234), r.at(192, 234))
    rows = [("จัดทำสำหรับ", i.get("client", "")), ("เอกสารสิทธิ", i.get("deed_no", "")), ("วันที่สำรวจ", i.get("date", ""))]
    y = 239
    for a, b in rows:
        if b:
            r.text(18, y, 28, 7, a, 3.8, QColor("#9FB9C2"))
            r.text(46, y, 62, 7, b, 4.2, WHITE, bold=True)
            y += 8
    r.text(112, 239, 80, 6, "สำรวจและจัดทำโดย", 3.8, QColor("#9FB9C2"), RIGHT)
    r.text(112, 245.5, 80, 8, i["engineer"], 5.4, WHITE, RIGHT, True)
    r.text(112, 254, 80, 6, i["qualification"] + (f" · {i['licence']}" if i.get("licence") else ""), 3.9, QColor("#DCE8EA"), RIGHT)
    r.text(112, 260.5, 80, 6, " · ".join(t for t in (f"โทร. {i['phone']}" if i.get("phone") else "", i.get("contact", "")) if t),
           3.9, QColor("#DCE8EA"), RIGHT)
    if i.get("sample"):
        r.box(150, 24, 42, 9, RED, None, 1.5)
        r.text(150, 24, 42, 9, "ตัวอย่าง — ข้อมูลสมมติ", 3.7, WHITE, MID, True)


def _summary(r, land, pos, zone, datum, deed, road):
    r.page("สรุปแปลงที่ดินในหน้าเดียว", "ตัวเลขสำคัญและความหมายสำหรับเจ้าของแปลง")
    cards = [(f"{land.area:,.2f}", "ตารางเมตร", L.rai_text(land.area)), (f"{land.perimeter:,.2f}", "เมตร", "ความยาวรอบแปลง"),
             (f"{land.zmean:.2f}", "ม. ระดับเฉลี่ย", f"ต่ำสุด {land.zmin[0]:.2f} · สูงสุด {land.zmax[0]:.2f}"),
             (f"{land.slope_mean:.1f} %", "ความลาดเฉลี่ย", f"ชันที่สุด {land.slope_max:.1f} %")]
    for k, (v, unit, sub) in enumerate(cards):
        x = 15 + k * 45.6
        r.box(x, 28, 43.2, 27, PALE, None, 1.6)
        r.box(x, 28, 1.3, 27, TEAL)
        r.text(x + 3, 30, 39, 10, v, 7, NAVY, bold=True)
        r.text(x + 3, 39.5, 39, 6, unit, 3.6, TEAL, bold=True)
        r.text(x + 3, 46, 39, 6, sub, 3.4, GREY)
    m = Map(r, land, 15, 60, 86, 84, 11)
    m.frame(False)
    m.raster(500)
    m.contours(L.interval(land), False)
    m.outline()
    m.dress()
    m.pegs(size=2.8)
    r.head(106, 60, "ที่ตั้งและข้อมูลแปลง", 89)
    i = r.info
    rows = [("ที่ตั้ง", i.get("place", "")), ("เอกสารสิทธิ", i.get("deed_no", ""))]
    if deed:
        rows.append(("เนื้อที่ตามเอกสาร", L.rai_text(deed)))
    if pos:
        rows += [("ละติจูด (WGS84)", f"{L.dms(pos['mid'][0])}  ({pos['mid'][0]:.6f})"),
                 ("ลองจิจูด (WGS84)", f"{L.dms(pos['mid'][1])}  ({pos['mid'][1]:.6f})"),
                 ("ระบบพิกัด", f"UTM โซน {zone} เหนือ · {datum}"),
                 ("เนื้อที่บนพื้นดินจริง", f"{pos['ground_area']:,.2f} ตร.ม. (ตัวคูณรวม {pos['k']:.6f})")]
    else:
        rows.append(("ระบบพิกัด", "พิกัดฉากสมมติของโครงการ"))
    rows.append(("ระดับอ้างอิง", i.get("bench", "")))
    y = 69
    for a, b in rows:
        if b:
            long = QFontMetricsF(r.font(3.6)).horizontalAdvance(b) > 56 * r.mm
            h = 11 if long else 7
            r.text(106, y, 32, 7, a, 3.5, GREY)
            r.text(138, y + (.8 if long else 0), 57, h, b, 3.6, INK, (Qt.AlignLeft | Qt.AlignTop) if long else LEFT, wrap=long)
            y += h + .6
            r.p.setPen(r.pen(LINE, .12))
            r.p.drawLine(r.at(106, y), r.at(195, y))
    y = 152
    r.head(15, y, "แปลงนี้บอกอะไรเรา")
    y += 10
    found = L.findings(land, deed, road, pos and pos["ground_area"])
    room = min((281 - y) / len(found), 20)
    for k, (a, b) in enumerate(found, 1):
        r.box(15, y, 180, room - 2, PALE, None, 1.4)
        r.p.setBrush(TEAL)
        r.p.setPen(Qt.NoPen)
        r.p.drawEllipse(r.at(22, y + (room - 2) / 2), 3.6 * r.mm, 3.6 * r.mm)
        r.text(18, y + (room - 2) / 2 - 4, 8, 8, str(k), 4.2, WHITE, MID, True)
        r.text(29, y, 36, room - 2, a, 4.0, NAVY, bold=True, wrap=True)
        r.text(66, y + .8, 126, room - 3.6, b, 3.8, INK, wrap=True)
        y += room


def _maps(r, land, pos, maps):
    r.page("ที่ตั้งแปลง", "ภาพถ่ายดาวเทียมและตำแหน่งบนแผนที่")
    y, h = 28, (281 - 28 - 16 * len(maps)) / len(maps)
    for title, img, ring, credit in maps:
        r.head(15, y, title)
        y += 9
        q = r.r(15, y, 180, h)
        s = max(q.width() / img.width(), q.height() / img.height())
        w, hh = img.width() * s, img.height() * s
        o = QPointF(q.center().x() - w / 2, q.center().y() - hh / 2)
        r.p.save()
        r.p.setClipRect(q)
        r.p.drawImage(QRectF(o.x(), o.y(), w, hh), img)
        if ring:
            poly = QPolygonF([QPointF(o.x() + a * w, o.y() + b * hh) for a, b in ring])
            b = poly.boundingRect()
            if max(b.width(), b.height()) < 6 * r.mm:                     # too small to see: a pin
                r.p.setPen(r.pen(WHITE, .7))
                r.p.setBrush(RED)
                r.p.drawEllipse(b.center(), 2.6 * r.mm, 2.6 * r.mm)
            else:
                r.p.setBrush(QColor(224, 160, 48, 46))
                r.p.setPen(r.pen(WHITE, 1.3))
                r.p.drawPolygon(poly)
                r.p.setPen(r.pen(RED, .7))
                r.p.drawPolygon(poly)
        r.p.restore()
        r.box(15, y, 180, h, None, LINE, 0, .3)
        r.text(15, y + h + .4, 180, 5, credit, 2.7, GREY, RIGHT)
        y += h + 7


def _boundary(r, land, zone, datum):
    r.page("แผนผังแนวเขต", "หมุดเขต ความยาวด้าน และอะซิมุทกริด")
    m = Map(r, land, 15, 28, 180, 218, 24)
    m.frame()
    r.p.setBrush(QColor(31, 122, 109, 26))
    r.p.setPen(Qt.NoPen)
    r.p.drawPolygon(m.poly(land.ring))
    m.outline(.8)
    ccw = L._area(land.ring) > 0
    for s, a, b in zip(land.sides, land.ring, land.ring[1:] + land.ring[:1]):
        L_mm = s["length"] * m.k
        if L_mm < 17:
            continue
        x, y = m.xy(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        ang = math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0]))
        out = (b[1] - a[1], -(b[0] - a[0])) if ccw else (-(b[1] - a[1]), b[0] - a[0])
        ox, oy = out[0] / s["length"], -out[1] / s["length"]
        ang = (ang + 90) % 180 - 90
        r.tag(x + ox * 3.2, y + oy * 3.2, f"{s['length']:.3f} ม.", 3.1, INK, ang, True, False)
        if L_mm >= 26:
            r.tag(x - ox * 3.2, y - oy * 3.2, L.dms(s["az"]), 2.6, GREY, ang, False, False)
        if s["next"] and L_mm >= 34:
            r.tag(x + ox * 8.4, y + oy * 8.4, s["next"], 3.0, TEAL, ang, True, False)
    m.pegs(size=3.3)
    cx, cy = m.xy(L._centroid(land.ring))
    if inside(L._centroid(land.ring), land.ring):
        r.text(cx - 35, cy - 9, 70, 9, f"{land.area:,.2f} ตร.ม.", 5.6, NAVY, MID, True)
        r.text(cx - 35, cy, 70, 7, L.rai_text(land.area), 4, TEAL, MID, True)
    m.dress()
    r.box(15, 250, 180, 29, PALE, None, 1.6)
    r.text(20, 252, 170, 25, "ความยาวและอะซิมุทคำนวณจากพิกัดบนระนาบ" + (f" UTM โซน {zone} ({datum})" if zone else "พิกัดสมมติ")
           + " อะซิมุทนับตามเข็มนาฬิกาจากทิศเหนือกริด · ด้านที่สั้นเกินกว่าจะเขียนตัวเลขได้ ดูในตารางหน้าถัดไป\n"
           "แผนผังนี้แสดงผลการสำรวจเพื่อใช้ออกแบบและวางแผน ไม่ใช่การรังวัดสอบเขตตามประมวลกฎหมายที่ดิน", 3.6, GREY, wrap=True)


def _tables(r, land, pos):
    first = [[c[0], f"{c[1]:,.3f}", f"{c[2]:,.3f}", f"{c[3]:.3f}"] + ([f"{q[0]:.7f}", f"{q[1]:.7f}"] if pos else [])
             for c, q in zip(land.corners, pos["corners"] if pos else land.corners)]
    second = [[f"{s['from']} – {s['to']}", f"{s['length']:.3f}", L.dms(s["az"]), f"{s['dz']:+.3f}", f"{s['slope']:+.2f}", s["faces"], s["next"] or "-"]
              for s in land.sides]
    spots = [[n, f"{N:,.3f}", f"{E:,.3f}", f"{Z:.3f}"] for n, N, E, Z in land.points[len(land.corners):]]
    left = 0

    def flow(title, widths, heads, rows, aligns=None):
        nonlocal left, y
        while rows:
            if left < 7 + 8 + 7 * min(len(rows), 4):
                r.page("ตารางพิกัดและระดับ", "ค่า N (เหนือ) E (ตะวันออก) Z (ระดับ) หน่วยเมตร")
                y, left = 28.0, 252.0
            r.head(15, y, title)
            n = min(len(rows), int((left - 9 - 7) // 6.2))
            end = r.table(15, y + 9, widths, heads, rows[:n], aligns=aligns)
            left -= end - y + 7
            y = end + 7
            rows, title = rows[n:], title if title.endswith("(ต่อ)") else title + " (ต่อ)"
    y = 0.0
    if pos:
        flow("พิกัดหมุดเขต", (22, 35, 33, 24, 33, 33), ("หมุด", "N", "E", "Z", "ละติจูด", "ลองจิจูด"), first)
    else:
        flow("พิกัดหมุดเขต", (45, 45, 45, 45), ("หมุด", "N", "E", "Z"), first)
    flow("ด้านของแปลง", (26, 23, 29, 22, 20, 28, 32), ("ด้าน", "ยาว (ม.)", "อะซิมุท", "ต่างระดับ", "ลาด (%)", "หันไปทางทิศ", "ติดกับ"),
         second, (MID, RIGHT, RIGHT, RIGHT, RIGHT, MID, MID))
    # spot heights two to a row: a page holds eighty
    pairs = [a + (spots[k + 1] if k + 1 < len(spots) else [""] * 4) for k, a in list(enumerate(spots))[::2]]
    flow("จุดระดับในแปลง", (17, 27, 26, 20) * 2, ("จุด", "N", "E", "Z") * 2, pairs, (MID, RIGHT, RIGHT, RIGHT) * 2)


def _heights(r, land):
    step = L.interval(land)
    r.page("ความสูงของพื้นที่", f"เส้นชั้นความสูงทุก {step:g} ม. · สีบอกระดับจากต่ำไปสูง")
    m = Map(r, land, 15, 28, 180, 176, 15)
    m.frame()
    m.raster()
    m.contours(step)
    m.outline()
    m.pegs(z=True)
    for (z, x, y), t, c in ((land.zmax, "สูงสุด", RED), (land.zmin, "ต่ำสุด", BLUE)):
        px, py = m.xy((x, y))
        r.p.setPen(r.pen(WHITE, .4))
        r.p.setBrush(c)
        d = -1 if t == "สูงสุด" else 1
        r.p.drawPolygon(QPolygonF([r.at(px, py + d * 2.2), r.at(px - 2, py - d * 1.4), r.at(px + 2, py - d * 1.4)]))
        inward = 7 if px < m.o[0] else -7
        r.tag(px + inward, py + (4 if py < m.o[1] else -4), f"{t} {z:.2f}", 2.9, c, bold=True)
    m.dress()
    g = QLinearGradient(r.at(20, 0), r.at(105, 0))
    for t, c in RAMP:
        g.setColorAt(t, QColor(*c))
    r.head(15, 209, "ระดับพื้นดิน")
    r.p.setPen(Qt.NoPen)
    r.p.setBrush(g)
    r.p.drawRect(r.r(20, 219, 85, 5))
    for k in range(5):
        r.text(10 + k * 21.25, 224.5, 20, 5, f"{land.zmin[0] + (land.zmax[0] - land.zmin[0]) * k / 4:.2f}", 3.2, INK, MID)
    r.text(20, 232, 85, 6, f"ระดับเฉลี่ย {land.zmean:.3f} ม. · ต่างกัน {land.zmax[0] - land.zmin[0]:.3f} ม.", 3.8, NAVY, bold=True)
    r.text(20, 239, 85, 22, f"ผิวดินสร้างจากจุดสำรวจ {len(land.points):,} จุด ต่อเป็นโครงข่ายสามเหลี่ยม {len(land.tris):,} รูป "
           f"เฉลี่ยหนึ่งจุดต่อ {land.area / len(land.points):,.0f} ตร.ม.", 3.6, GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True)
    r.head(112, 209, "พื้นที่ในแต่ละช่วงระดับ", 83)
    lo, hi = land.zmin[0], land.zmax[0]
    n = 5 if hi - lo > .05 else 1
    y = 219
    for k in range(n)[::-1]:
        a, b = lo + (hi - lo) * k / n, lo + (hi - lo) * (k + 1) / n
        s = 0.0
        for p in land.pieces:
            part = L.half(p.ring, lambda q, p=p: p.z(q) - a, True) if k else p.ring
            if k < n - 1 and len(part) > 2:
                part = L.half(part, lambda q, p=p: p.z(q) - b, False)
            s += L._area(part) if len(part) > 2 else 0
        share = min(s / land.area, 1)
        c = QColor(*(int(v) for v in tint((k + .5) / n)))
        r.text(112, y, 30, 7, f"{a:.2f} – {b:.2f}", 3.4, INK)
        r.box(143, y + 1.4, 36, 4.2, PALE, None, .8)
        r.box(143, y + 1.4, max(36 * share, .6), 4.2, c, None, .8)
        r.text(180, y, 15, 7, f"{share * 100:.0f} %", 3.4, INK, RIGHT)
        y += 8
    r.text(15, 268, 180, 12, "อ่านแผนที่: เส้นชั้นความสูงชิดกันหมายถึงพื้นที่ชัน เส้นห่างกันหมายถึงพื้นที่ค่อนข้างราบ", 3.6, TEAL, bold=True)


def _slopes(r, land):
    r.page("ความลาดเอียงและทิศทางน้ำ", "สีบอกความชัน · ลูกศรชี้ทิศที่พื้นดินลาดลง")
    m = Map(r, land, 15, 28, 180, 144, 13)
    m.frame()
    r.p.save()
    path = QPainterPath()
    path.addPolygon(m.poly(land.ring))
    path.closeSubpath()
    r.p.setClipPath(path)
    for p in land.pieces:
        c = BANDS[L.slope_band(p.slope)]
        r.p.setPen(r.pen(c, .1))
        r.p.setBrush(c)
        r.p.drawPolygon(m.poly(p.ring))
    r.p.restore()
    m.contours(L.interval(land), False, QColor(60, 60, 60, 110))
    m.outline()
    gap = 11 / m.k
    xs, ys = [p[0] for p in land.ring], [p[1] for p in land.ring]
    y = min(ys) + gap / 2
    while y < max(ys):
        x = min(xs) + gap / 2
        while x < max(xs):
            q = (x, y)
            if inside(q, land.ring) and min(L._off(a, b, q) for a, b in zip(land.ring, land.ring[1:] + land.ring[:1])) * m.k > 4:
                near = next((p for p in land.pieces if inside(q, p.ring)), None)
                if near and near.slope >= L.FLAT:
                    a = math.radians(near.aspect)
                    dx, dy = math.sin(a), -math.cos(a)
                    px, py = m.xy(q)
                    r.p.setPen(r.pen(NAVY, .35))
                    r.p.setBrush(NAVY)
                    r.p.drawLine(r.at(px - dx * 3, py - dy * 3), r.at(px + dx * 2, py + dy * 2))
                    r.p.drawPolygon(QPolygonF([r.at(px + dx * 3.2, py + dy * 3.2), r.at(px + dx * 1.2 - dy * 1.1, py + dy * 1.2 + dx * 1.1),
                                               r.at(px + dx * 1.2 + dy * 1.1, py + dy * 1.2 - dx * 1.1)]))
            x += gap
        y += gap
    m.pegs()
    m.dress()
    r.head(15, 177, "ช่วงความลาดชัน")
    ends = [s[0] for s in L.SLOPES[1:]]
    names = [f"{s[1]} {s[0]}–{e} %" for s, e in zip(L.SLOPES, ends)] + [f"{L.SLOPES[-1][1]} > {L.SLOPES[-1][0]} %"]
    y = _bars(r, 15, 187, 180, [(BANDS[k], names[k], land.slopes[k], L.SLOPES[k][2]) for k in range(6)], land.area)
    r.head(15, 235, "พื้นดินหันไปทางไหน")
    cx, cy, R = 42, 262, 15
    top = max(max(land.aspects), 1e-9)
    r.p.setPen(r.pen(LINE, .2))
    r.p.setBrush(Qt.NoBrush)
    for f in (.5, 1):
        r.p.drawEllipse(r.at(cx, cy), R * f * r.mm, R * f * r.mm)
    for k, a in enumerate(land.aspects):
        if a > 0:
            rr = R * math.sqrt(a / top)
            q = r.r(cx - rr, cy - rr, 2 * rr, 2 * rr)
            r.p.setPen(r.pen(WHITE, .2))
            r.p.setBrush(TEAL)
            r.p.drawPie(q, int((90 - k * 45 - 21) * 16), int(42 * 16))
    for t, dx, dy in (("เหนือ", 0, -1), ("ใต้", 0, 1), ("ออก", 1.2, 0), ("ตก", -1.2, 0)):
        r.text(cx + dx * (R + 3) - 6, cy + dy * (R + 2.6) - 2.5, 12, 5, t, 3.0, GREY, MID)
    order = sorted(range(8), key=lambda k: -land.aspects[k])[:3]
    lines = [f"ทิศ{L.DIRECTIONS[k]}  {land.aspects[k] / land.area * 100:.0f} % ของพื้นที่" for k in order if land.aspects[k] > land.area * .005]
    if land.flat > land.area * .005:
        lines.append(f"ราบ (ลาดน้อยกว่า {L.FLAT:g} %)  {land.flat / land.area * 100:.0f} % ของพื้นที่")
    for k, t in enumerate(lines):
        r.text(74, 245 + k * 7, 60, 7, "• " + t, 3.8, INK)
    r.box(138, 244, 57, 34, PALE, None, 1.6)
    r.text(141, 246, 51, 7, "ภาพรวมทั้งแปลง", 3.8, TEAL, bold=True)
    r.text(141, 253, 51, 9, f"ลาด {land.trend[0]:.1f} %", 6.4, NAVY, bold=True)
    r.text(141, 262, 51, 13, f"ลงไปทางทิศ{L.compass(land.trend[1])}\n(อะซิมุท {land.trend[1]:.0f}°)" if land.trend[0] >= .3 else "ไม่มีทิศลาดเด่นชัด", 3.6, INK, wrap=True)


def _sections(r, land):
    r.page("รูปตัดและมุมมอง 3 มิติ", "เห็นภาพพื้นดินจริงก่อนตัดสินใจออกแบบ")
    r.box(15, 28, 180, 106, PALE, None, 2)
    ex = view3d(r, land, 22, 45, 166, 82)
    r.text(20, 30, 150, 6, f"ภาพ 3 มิติจากด้านต่ำ — ขยายความสูง {ex:g} เท่าเพื่อให้เห็นชัด" if ex > 1 else "ภาพ 3 มิติจากด้านต่ำ", 3.6, GREY)
    az = L.long_axis(land)
    cuts = [L.section(land, az), L.section(land, (az + 90) % 180)]
    m = Map(r, land, 152, 141, 43, 43, 5)
    m.frame(False)
    m.raster(200)
    m.outline(.4)
    y = 141
    for cut, name in zip(cuts, ("ก", "ข")):
        a, b = m.xy(cut["a"]), m.xy(cut["b"])
        r.p.setPen(r.pen(RED if name == "ก" else BLUE, .5, Qt.DashLine))
        r.p.drawLine(r.at(*a), r.at(*b))
        r.tag(*a, name, 2.8, RED if name == "ก" else BLUE, bold=True)
        r.tag(*b, name + "′", 2.8, RED if name == "ก" else BLUE, bold=True)
    for cut, name, c in zip(cuts, ("ก", "ข"), (RED, BLUE)):
        w = 128 if name == "ก" else 172
        zs = [z for _d, z in cut["line"] if z is not None]
        d = cut["length"]
        r.head(15, y, f"รูปตัด {name}–{name}′", w)
        r.text(60, y, w - 45, 7, f"ยาว {d:.2f} ม. · {'ลง' if zs[-1] < zs[0] else 'ขึ้น'} {abs(zs[-1] - zs[0]):.2f} ม. "
               f"ไปทางทิศ{L.compass(cut['az'])}", 3.6, GREY, RIGHT if name == "ข" else LEFT)
        x0, y0, W, H = 27, y + 10, w - 15, 46
        lo, hi = min(zs), max(zs)
        step = next(s for s in (.05, .1, .2, .25, .5, 1, 2, 5, 10, 20, 50, 100) if (hi - lo) / s <= 4)
        lo, hi = math.floor(lo / step - .4) * step, math.ceil(hi / step + 1e-9) * step
        hi = max(hi, lo + step)

        def at(t, z):
            return r.at(x0 + t / d * W, y0 + H - (z - lo) / (hi - lo) * H)
        k = 0
        while lo + k * step <= hi + 1e-9:
            z = lo + k * step
            r.p.setPen(r.pen(LINE, .15))
            r.p.drawLine(at(0, z), at(d, z))
            r.text(12, y0 + H - (z - lo) / (hi - lo) * H - 2.5, 14, 5, f"{z:.2f}", 3.0, GREY, RIGHT)
            k += 1
        run = []
        for q in [*cut["line"], (0, None)]:
            if q[1] is not None:
                run.append(q)
            elif len(run) > 1:
                r.p.setPen(Qt.NoPen)
                r.p.setBrush(QColor(176, 128, 84, 90))
                r.p.drawPolygon(QPolygonF([at(*v) for v in run] + [at(run[-1][0], lo), at(run[0][0], lo)]))
                r.p.setPen(r.pen(c, .6))
                r.p.drawPolyline(QPolygonF([at(*v) for v in run]))
                run = []
            else:
                run = []
        for k in range(5):
            r.text(x0 + W * k / 4 - 8, y0 + H + .6, 16, 5, f"{d * k / 4:.1f}", 3.0, GREY, MID)
        y += 71
    r.text(15, 277, 180, 5, "แกนนอนเป็นระยะทาง แกนตั้งเป็นระดับ หน่วยเมตร · มาตราส่วนตั้งและนอนไม่เท่ากันเพื่อให้เห็นความต่างระดับ", 3.1, GREY)


def _earth(r, land, road):
    r.page("งานดินเบื้องต้น", "ถมหรือตัดเท่าไรถึงจะได้ระดับที่ต้องการ")
    bal = L.earthwork(land, land.zmean)
    lo, hi = land.zmin[0], land.zmax[0]
    r.box(15, 28, 180, 32, NAVY, None, 2)
    r.text(21, 31, 100, 7, "ระดับที่ดินตัดเท่ากับดินถมพอดี", 4.2, QColor("#C9DADF"))
    r.text(21, 38, 80, 13, f"{bal['level']:.2f} ม.", 10.5, WHITE, bold=True)
    r.text(21, 51, 110, 7, "ปรับที่ระดับนี้ไม่ต้องซื้อดินเข้าหรือขนดินออก", 3.8, QColor("#C9DADF"))
    r.text(125, 33, 64, 9, f"ตัด {bal['cut']:,.0f} ลบ.ม.", 5.6, GOLD, RIGHT, True)
    r.text(125, 43, 64, 9, f"ถม {bal['fill']:,.0f} ลบ.ม.", 5.6, QColor("#8FD3C4"), RIGHT, True)
    r.head(15, 66, "เปรียบเทียบระดับปรับพื้นที่")
    levels = {round(v, 3): t for t, v in (("เท่าจุดต่ำสุด", lo), ("สมดุลตัด–ถม", land.zmean), ("เท่าจุดสูงสุด", hi))}
    levels[round(hi + .5, 3)] = "สูงกว่าจุดสูงสุด 0.50 ม."
    if road is not None:
        levels[round(road, 3)] = "เท่าถนนหน้าแปลง"
        levels[round(road + .3, 3)] = "สูงกว่าถนน 0.30 ม."
    rows, bars = [], []
    for v in sorted(levels):
        w = L.earthwork(land, v if v != round(land.zmean, 3) else land.zmean)
        net = w["net"]
        rows.append([levels[v], f"{v:.2f}", f"{w['cut']:,.0f}", f"{w['fill']:,.0f}",
                     "สมดุล" if abs(net) < max(1, land.area * .002) else f"{'ซื้อเข้า' if net > 0 else 'ขนออก'} {abs(net):,.0f}"])
        bars.append((levels[v], w))
    y = r.table(15, 76, (56, 26, 30, 30, 38), ("ระดับที่ปรับ", "ระดับ (ม.)", "ดินตัด (ลบ.ม.)", "ดินถม (ลบ.ม.)", "ดินสุทธิ (ลบ.ม.)"), rows, 7.6, 3.8,
                (LEFT, RIGHT, RIGHT, RIGHT, RIGHT))
    y += 8
    r.head(15, y, "ปริมาณดินตัดและดินถม")
    y += 10
    top = max(max(w["cut"], w["fill"]) for _t, w in bars) or 1
    for t, w in bars:
        r.text(15, y, 48, 8, t, 3.6, INK, RIGHT)
        c, f = w["cut"] / top * 62, w["fill"] / top * 62
        r.box(129 - c, y + 1.2, c, 5.6, GOLD)
        r.box(129, y + 1.2, f, 5.6, TEAL)
        y += 9
    r.p.setPen(r.pen(NAVY, .4))
    r.p.drawLine(r.at(129, y - 9 * len(bars)), r.at(129, y))
    r.text(67, y, 60, 6, "◀ ดินตัด", 3.5, QColor("#9A6B12"), RIGHT, True)
    r.text(131, y, 60, 6, "ดินถม ▶", 3.5, TEAL, bold=True)
    y += 12
    r.box(15, y, 180, 32, PALE, None, 1.6)
    r.text(20, y + 2, 170, 28, "ปริมาตรทั้งหมดเป็นปริมาตรแน่นในที่ คิดปรับเรียบเต็มแปลงและผนังดินตั้งตรงที่แนวเขต ยังไม่รวมการยุบตัวของดินถม "
           "ลาดดินหรือกำแพงกันดินที่ขอบแปลง และการลอกหน้าดิน ปริมาณสั่งดินจริงต้องคิดจากแบบปรับระดับและชนิดดินที่ใช้", 3.8, INK, wrap=True)


def _photos(r, photos, first):
    r.page("ภาพถ่ายสถานที่", "สภาพพื้นที่ในวันที่สำรวจ")
    one = len(photos) <= 2
    w, h = (180, 112) if one else (87.5, 112)
    for k, (img, cap) in enumerate(photos):
        x, y = (15, 28 + k * 126) if one else (15 + k % 2 * 92.5, 28 + k // 2 * 126)
        r.box(x, y, w, h, PALE)
        s = min(w * r.mm / img.width(), h * r.mm / img.height())
        q = r.r(x, y, w, h)
        iw, ih = img.width() * s, img.height() * s
        r.p.drawImage(QRectF(q.center().x() - iw / 2, q.center().y() - ih / 2, iw, ih), img)
        r.text(x, y + h + 1, w, 9, f"ภาพที่ {first + k + 1}  {cap}", 3.8, INK, wrap=True)


def _closing(r, land, pos, zone, datum, services):
    i = r.info
    r.page("วิธีสำรวจและขั้นตอนต่อไป", "ที่มาของตัวเลข ขอบเขตการใช้ และงานที่ทำต่อได้")
    r.head(15, 28, "วิธีสำรวจและความถูกต้อง")
    rows = [("ระบบพิกัด", f"UTM โซน {zone} เหนือ พื้นหลักฐาน {datum}" if zone else "พิกัดฉากสมมติของโครงการ"),
            ("ระดับอ้างอิง", i.get("bench")), ("วิธีและเครื่องมือ", i.get("method")), ("ความถูกต้อง", i.get("accuracy")),
            ("จำนวนจุดสำรวจ", f"{len(land.points):,} จุด (หมุดเขต {len(land.corners)} จุด)"), ("หมายเหตุ", i.get("note"))]
    y = 37
    for a, b in rows:
        if b:
            h = min(max(QFontMetricsF(r.font(3.8)).boundingRect(QRectF(0, 0, 140 * r.mm, 1e6), int(Qt.TextWordWrap), b).height() / r.mm, 5) + 2, 22)
            r.text(15, y, 38, h, a, 3.7, GREY, Qt.AlignLeft | Qt.AlignTop)
            r.text(53, y, 142, h, b, 3.8, INK, Qt.AlignLeft | Qt.AlignTop, wrap=True)
            y += h + .4
    y += 3
    r.head(15, y, "ขอบเขตการใช้รายงาน")
    r.text(18.4, y + 8, 176.6, 24, "รายงานนี้แสดงสภาพพื้นที่ในวันที่สำรวจ ใช้ประกอบการวางแผน ออกแบบ และประมาณงานเบื้องต้น ไม่ใช่การรังวัดสอบเขต "
           "และไม่ใช้แทนเอกสารสิทธิ งานถม กำแพงกันดิน และฐานราก ต้องให้วิศวกรโยธาผู้มีใบอนุญาตออกแบบและลงนามก่อนก่อสร้าง", 3.7, INK,
           Qt.AlignLeft | Qt.AlignTop, wrap=True)
    y += 34
    services = [s for s in services if s[0]][:6]
    if services:
        r.head(15, y, "เราทำต่อให้คุณได้")
        y += 9
        h = min(24.0, (228 - y) / ((len(services) + 1) // 2) - 3)
        for k, (a, b) in enumerate(services):
            x, yy = 15 + k % 2 * 91.5, y + k // 2 * (h + 3)
            r.box(x, yy, 88.5, h, PALE, None, 1.6)
            r.box(x, yy, 1.4, h, GOLD)
            r.text(x + 5, yy + 1.5, 81, 7, a, 4.3, NAVY, bold=True)
            r.text(x + 5, yy + 8.6, 81, h - 9.6, b, 3.5, GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True)
    r.box(15, 234, 104, 44, NAVY, None, 2)
    r.text(21, 237, 92, 8, "ปรึกษางานต่อ ติดต่อได้โดยตรง", 4.8, WHITE, bold=True)
    r.text(21, 247, 92, 8, i["engineer"], 4.8, GOLD, bold=True)
    r.text(21, 255, 92, 20, "\n".join(t for t in (i["qualification"], f"โทร. {i['phone']}" if i.get("phone") else "", i.get("contact", "")) if t),
           4.0, QColor("#DCE8EA"), Qt.AlignLeft | Qt.AlignTop, wrap=True)
    r.p.setPen(r.pen(GREY, .2, Qt.DotLine))
    r.p.drawLine(r.at(130, 256), r.at(190, 256))
    r.text(124, 257, 72, 6, f"({i['engineer']})", 3.9, INK, MID)
    r.text(124, 263, 72, 6, i["qualification"], 3.7, GREY, MID)
    if i.get("licence"):
        r.text(124, 268.5, 72, 5, i["licence"], 3.4, GREY, MID)
    r.text(124, 273.5, 72, 5, "วันที่ ........ / ........ / ........", 3.4, GREY, MID)
