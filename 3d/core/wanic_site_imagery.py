# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ภาพจริงของที่ดินลงโมเดลและผังบริเวณ (owner 31 Dec «เมื่อมีโฉนดหรือหลักฐานที่ดิน ให้นำภาพมาวางในรัศมี 50 เมตร
และให้สร้างถนนตามแนวภาพ … ภาพในผังบริเวณจะได้ตรงกับพื้นที่จริง»).

Once the pegs are on real coordinates (UTM, WGS 84 or Indian 1975), the satellite picture of the parcel and 50 m
round it is fetched (Esri World Imagery — the tiles Google Earth / Google Maps show are not open to programs), and
the street map of 250 m round it for the key map. Each picture comes with its four corners in the pegs' own
grid (E, N): the model, the site plan and the key map put it where the ground is. A road is then drawn on the
picture as a centre line and made a road of its width (:func:`road_strip`).
"""
from __future__ import annotations

import math

SOURCE = ("ภาพถ่ายดาวเทียม Esri World Imagery และแผนที่ถนน Esri World Street Map (Web Mercator) — ตำแหน่งภาพจาก"
          "มุมทั้งสี่ของภาพ แปลงละติจูด/ลองจิจูด WGS 84 เป็นพิกัดกริดของหมุด (Karney 2011 · ย้ายพื้นหลักฐานของ"
          "กรมแผนที่ทหารเมื่อหมุดเป็น Indian 1975) · ภาพถ่ายคนละวันกับการรังวัด ใช้ประกอบ ไม่ใช้แทนการรังวัด")


def to_latlon(E, N, zone, datum):
    from core import wanic_survey as S
    la, lo = S.from_utm(E, N, zone, datum)
    if datum != "WGS84":
        la, lo, _h = S.indian75_to_wgs84(la, lo)
    return la, lo


def to_grid(lat, lon, zone, datum):
    from core import wanic_survey as S
    if datum != "WGS84":
        lat, lon, _h = S.wgs84_to_indian75(lat, lon)
    u = S.to_utm(lat, lon, datum, zone)
    return u["E"], u["N"]


def best_tiles(points, source, opener=None, w=1.0, h=1.0, max_px=2048, zooms=(20, 19, 18, 17)):
    """(view, tiles) at the finest zoom that has real pictures — a zoom with none comes back as the same small
    placeholder for every tile («Map data not yet available»), then the next one out is tried."""
    from core import wanic_sitemap as M
    view, got = None, {}
    for z in zooms:
        view = M.fit_view(points, w, h, max_px=max_px, margin=0, max_zoom=min(z, M.MAX_ZOOM + 1))
        got = M.fetch_tiles(view, source, opener=opener)
        blobs = list(got.values())
        blank = len(blobs) > 1 and len(set(blobs)) == 1 and len(blobs[0]) < 4000
        if got and not blank and len(got) >= .6 * len(view.tiles()):
            return view, got
        if not got:
            return view, {}
    return view, {}


def stitch(view, got):
    """The window's picture as PNG bytes."""
    from PySide6.QtCore import QBuffer, QPointF
    from PySide6.QtGui import QColor, QImage, QPainter
    img = QImage(math.ceil(view.w_px), math.ceil(view.h_px), QImage.Format_RGB32)
    img.fill(QColor("#DDE3E6"))
    p = QPainter(img)
    for (x, y), data in got.items():
        t = QImage.fromData(data)
        if not t.isNull():
            p.drawImage(QPointF(*view.tile_offset(x, y)), t)
    p.end()
    b = QBuffer()
    b.open(QBuffer.WriteOnly)
    img.save(b, "PNG")
    return bytes(b.data()), img.width(), img.height()


def picture(pegs, zone, datum, margin=50.0, source="esri", opener=None) -> dict | None:
    """The picture of the parcel and ``margin`` metres round it: {png, w, h, corners [(E, N)] lower-left,
    lower-right, upper-right, upper-left in the pegs' grid, zoom, m_px, source, margin}; None without pictures."""
    from core import wanic_sitemap as M
    es, ns = [e for _m, e, _n in pegs], [n for _m, _e, n in pegs]
    box = [to_latlon(min(es) - margin, min(ns) - margin, zone, datum),
           to_latlon(max(es) + margin, max(ns) + margin, zone, datum),
           to_latlon(min(es) - margin, max(ns) + margin, zone, datum),
           to_latlon(max(es) + margin, min(ns) - margin, zone, datum)]
    w = max(es) - min(es) + 2 * margin
    h = max(ns) - min(ns) + 2 * margin
    zooms = (20, 19, 18, 17) if source == "esri" else (M.MAX_ZOOM, M.MAX_ZOOM - 1, M.MAX_ZOOM - 2)
    view, got = best_tiles(box, source, opener, w, h, zooms=zooms)
    if not got:
        return None
    png, wp, hp = stitch(view, got)
    corners = []
    for px, py in ((view.x0, view.y0 + view.h_px), (view.x0 + view.w_px, view.y0 + view.h_px),
                   (view.x0 + view.w_px, view.y0), (view.x0, view.y0)):
        corners.append(to_grid(*M.lat_lon(px, py, view.z), zone, datum))
    la, _lo = to_latlon(sum(es) / len(es), sum(ns) / len(ns), zone, datum)
    return {"png": png, "w": wp, "h": hp, "corners": corners, "zoom": view.z, "m_px": M.metres_per_px(la, view.z),
            "source": M.SOURCES[source][2], "margin": margin}


def road_strip(pts, width: float) -> list:
    """The road's outline from its centre line [(x, y)] and width: the left side out, the right side back
    (mitred corners, a sharp turn's mitre held to twice the half width)."""
    pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-6]
    if len(pts) < 2:
        raise ValueError("แนวถนนต้องมีอย่างน้อย 2 จุด")
    hw = width / 2.0
    left, right = [], []
    n = len(pts)
    for i in range(n):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        if 0 < i < n - 1:
            d1 = _unit(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
            d2 = _unit(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            nx, ny = _unit(-(d1[1] + d2[1]), d1[0] + d2[0])
            c = max(nx * -d1[1] + ny * d1[0], .5)                # the mitre's length, held
            off = hw / c
        else:
            d = _unit(b[0] - a[0], b[1] - a[1])
            nx, ny = -d[1], d[0]
            off = hw
        left.append((pts[i][0] + nx * off, pts[i][1] + ny * off))
        right.append((pts[i][0] - nx * off, pts[i][1] - ny * off))
    return left + right[::-1]


def _unit(x, y):
    d = math.hypot(x, y)
    return (x / d, y / d) if d > 1e-12 else (1.0, 0.0)


def nearest_edge(lot, road_pts) -> int:
    """The lot edge nearest the road's centre line (the edge the plot fronts)."""
    def seg_d(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
    n = len(lot)
    best, bi = 1e18, 0
    for i in range(n):
        a, b = lot[i], lot[(i + 1) % n]
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        d = min(seg_d(m, road_pts[k], road_pts[k + 1]) for k in range(len(road_pts) - 1))
        if d < best:
            best, bi = d, i
    return bi


def warp(png: bytes, corners_src, clip=None, px_per_m: float = 4.0):
    """The picture re-drawn on another frame: ``corners_src`` its four corners (lower-left, lower-right,
    upper-right, upper-left) in metres of that frame, cut to ``clip`` (x0, y0, x1, y1) when given — returns
    (PNG bytes, (x0, y0, x1, y1)) the axis-aligned box it fills in the frame, at ``px_per_m``; None when the
    picture and the clip do not meet."""
    from PySide6.QtCore import QBuffer, QPointF
    from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF, QTransform
    img = QImage.fromData(png)
    xs, ys = [p[0] for p in corners_src], [p[1] for p in corners_src]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    if clip is not None:
        x0, y0, x1, y1 = max(x0, clip[0]), max(y0, clip[1]), min(x1, clip[2]), min(y1, clip[3])
        if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
            return None
    W = max(1, min(4096, math.ceil((x1 - x0) * px_per_m)))
    H = max(1, min(4096, math.ceil((y1 - y0) * px_per_m)))
    out = QImage(W, H, QImage.Format_ARGB32)
    out.fill(QColor(0, 0, 0, 0))
    k = W / (x1 - x0)

    def dev(p):
        return QPointF((p[0] - x0) * k, (y1 - p[1]) * (H / (y1 - y0)))
    src = QPolygonF([QPointF(0, img.height()), QPointF(img.width(), img.height()), QPointF(img.width(), 0),
                     QPointF(0, 0)])
    dst = QPolygonF([dev(p) for p in corners_src])
    t = QTransform()
    if not QTransform.quadToQuad(src, dst, t):
        raise ValueError("วางภาพไม่ได้")
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setTransform(t)
    p.drawImage(QPointF(0, 0), img)
    p.end()
    b = QBuffer()
    b.open(QBuffer.WriteOnly)
    out.save(b, "PNG")
    return bytes(b.data()), (x0, y0, x1, y1)
