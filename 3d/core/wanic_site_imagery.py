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


# ---- roads traced from the street map (owner 1 Jan «ให้สร้างเส้นทางถนนโดยมีเส้นขอบถนนสีแดง ตามรูปภาพ») --------------

def _thin(mask):
    """Zhang–Suen thinning of a boolean image (numpy): the roads' centre lines one pixel wide."""
    import numpy as np
    img = np.pad(mask.astype(np.uint8), 1)
    changed = True
    while changed:
        changed = False
        for step in (0, 1):
            p2 = img[:-2, 1:-1]; p3 = img[:-2, 2:]; p4 = img[1:-1, 2:]; p5 = img[2:, 2:]
            p6 = img[2:, 1:-1]; p7 = img[2:, :-2]; p8 = img[1:-1, :-2]; p9 = img[:-2, :-2]
            c = img[1:-1, 1:-1]
            nb = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            trans = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8) for i in range(8))
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            rm = (c == 1) & (nb >= 2) & (nb <= 6) & (trans == 1) & cond
            if rm.any():
                img[1:-1, 1:-1][rm] = 0
                changed = True
    return img[1:-1, 1:-1].astype(bool)


def _grow(m, r):
    import numpy as np
    out = m.copy()
    for _k in range(r):
        g = out.copy()
        g[1:, :] |= out[:-1, :]; g[:-1, :] |= out[1:, :]; g[:, 1:] |= out[:, :-1]; g[:, :-1] |= out[:, 1:]
        out = g
    return out


def _shrink(m, r):
    return ~_grow(~m, r)


def _simplify(pts, tol):
    """Douglas–Peucker."""
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1e-9
    d = [abs(dy * (p[0] - a[0]) - dx * (p[1] - a[1])) / L for p in pts[1:-1]]
    i = max(range(len(d)), key=d.__getitem__)
    if d[i] <= tol:
        return [a, b]
    return _simplify(pts[:i + 2], tol)[:-1] + _simplify(pts[i + 1:], tol)


def road_lines(png: bytes, min_len_px: int = 25, gap_px: int = 150, raw: bool = False) -> list:
    """The roads of a street-map picture (Esri World Street Map: white roads on a coloured ground) as centre lines in
    its pixels [[(col, row), …], …]: the white pixels thinned, followed from end to end and junction to junction."""
    import io
    import numpy as np
    from PySide6.QtGui import QImage
    img = QImage()
    img.loadFromData(png)
    img = img.convertToFormat(QImage.Format_RGB888)
    w, h = img.width(), img.height()
    arr = np.frombuffer(bytes(img.constBits()), np.uint8)
    arr = arr.reshape(h, img.bytesPerLine())[:, :w * 3].reshape(h, w, 3).astype(int)
    # the ground's colour is the commonest (beige at z19, grey at z17): roads are clearly brighter than it
    mn = arr.min(axis=2)
    bg = int(np.bincount(mn[::4, ::4].ravel(), minlength=256).argmax())
    white = mn >= max(228, bg + 9)
    # a road's name is printed over the road (dark letters, a white halo): the letters are bridged — a closing of the
    # road pixels by a few pixels (grow, then shrink) before the thinning
    grey = (arr.max(axis=2) < 150)                         # the letters
    near = _grow(white, 7)
    white = white | (grey & near)
    white = _shrink(_grow(white, 4), 4) | white
    return mask_lines(white, min_len_px, gap_px, raw)


def mask_lines(white, min_len_px: int = 25, gap_px: int = 150, raw: bool = False) -> list:
    """The centre lines of a mask of linear features (roads, tracks) in its pixels: thinned, followed from end to end
    and junction to junction, the gaps bridged."""
    import numpy as np
    sk = _thin(white)
    ys, xs = np.nonzero(sk)
    pix = set(zip(xs.tolist(), ys.tolist()))
    ring8 = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))

    def crossings(p):
        v = [(p[0] + dx, p[1] + dy) in pix for dx, dy in ring8]
        return sum(1 for i in range(8) if not v[i] and v[(i + 1) % 8])

    def nbrs(p):
        four = [(p[0] + dx, p[1] + dy) for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)) if (p[0] + dx, p[1] + dy) in pix]
        diag = [(p[0] + dx, p[1] + dy) for dx, dy in ((1, -1), (1, 1), (-1, 1), (-1, -1))
                if (p[0] + dx, p[1] + dy) in pix]
        return four + diag                                  # the straight steps first: no false forks
    nodes = {p for p in pix if crossings(p) != 2}
    used = set()
    lines = []

    def walk(a, b):
        path = [a, b]
        used.add(b)
        cur = b
        while cur not in nodes:
            nxt = [q for q in nbrs(cur) if q not in used and q != path[-2]]
            if not nxt:
                break
            cur = nxt[0]
            used.add(cur)
            path.append(cur)
        return path
    for a in sorted(nodes):
        used.add(a)
        for b in nbrs(a):
            if b in used and b not in nodes:
                continue
            if b in nodes and (b, a) in getattr(walk, "pairs", set()):
                continue
            lines.append(walk(a, b))
    left = pix - used                                      # closed loops with no node
    while left:
        a = left.pop()
        used.add(a)
        nb = [q for q in nbrs(a) if q not in used]
        if nb:
            lines.append(walk(a, nb[0]))
        left = pix - used
    lines = _join(lines, 4.0)
    lines = [ln for ln in lines if len(ln) >= 6]
    lines = _bridge(lines, gap_px)
    return [ln if raw else _simplify(ln, 1.5) for ln in lines if len(ln) >= min_len_px]


def _heading(ln, at_end: bool, k: int = 12):
    """The way a line runs out at its end (unit vector, outward)."""
    if at_end:
        a, b = ln[max(0, len(ln) - 1 - k)], ln[-1]
    else:
        a, b = ln[min(len(ln) - 1, k)], ln[0]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    return dx / L, dy / L


def _bridge(lines, gap):
    """The gaps a street map leaves (a road's name written over it, a broken junction — owner 1 Jan «ในเส้นที่ขาดหาย
    ให้โปรแกรมเติมให้เต็มได้เลย ตามค่าความน่าจะเป็นไปได้»): a free end is carried on to the likeliest line — another
    free end ahead of it (both pointing at each other within 35°) joined into one line, else the nearest point of
    another line ahead of it (a T junction) — when it is within ``gap`` px."""
    def free_ends(ls):
        out = []
        for i, ln in enumerate(ls):
            for at_end in (False, True):
                p = ln[-1] if at_end else ln[0]
                touch = any(j != i and min(math.dist(p, q) for q in (o[0], o[-1])) <= 4.0 for j, o in enumerate(ls))
                if not touch:
                    out.append((i, at_end, p))
        return out
    cos35 = math.cos(math.radians(35))
    changed = True
    while changed:
        changed = False
        fe = free_ends(lines)
        best = None
        for i, ae, p in fe:                                   # end to end
            h = _heading(lines[i], ae)
            for j, be, q in fe:
                if j == i:
                    continue
                d = math.dist(p, q)
                if d > gap or d < 1e-6:
                    continue
                v = ((q[0] - p[0]) / d, (q[1] - p[1]) / d)
                hq = _heading(lines[j], be)
                if h[0] * v[0] + h[1] * v[1] >= cos35 and -(hq[0] * v[0] + hq[1] * v[1]) >= cos35:
                    if best is None or d < best[0]:
                        best = (d, i, ae, j, be)
        if best:
            _d, i, ae, j, be = best
            a = lines[i] if ae else lines[i][::-1]
            b = lines[j] if not be else lines[j][::-1]
            lines = [ln for k, ln in enumerate(lines) if k not in (i, j)] + [a + b]
            changed = True
            continue
        for i, ae, p in fe:                                   # end to a line ahead (T junction)
            h = _heading(lines[i], ae)
            hit = None
            for j, o in enumerate(lines):
                if j == i:
                    continue
                for q in o[::2]:
                    d = math.dist(p, q)
                    if d > gap or d < 1e-6:
                        continue
                    v = ((q[0] - p[0]) / d, (q[1] - p[1]) / d)
                    if h[0] * v[0] + h[1] * v[1] >= cos35 and (hit is None or d < hit[0]):
                        hit = (d, q)
            if hit:
                lines[i] = (lines[i] + [hit[1]]) if ae else ([hit[1]] + lines[i])
                changed = True
                break
    return lines


def _join(lines, tol):
    """Pieces that meet end to end (within ``tol`` px, where just two ends meet) joined into one line; tiny spurs at
    a thinned road's steps dropped first."""
    lines = [ln for ln in lines if len(ln) >= 2]
    # a spur: a short piece with one free end
    def ends(ls):
        return [(ln[0], i, 0) for i, ln in enumerate(ls)] + [(ln[-1], i, 1) for i, ln in enumerate(ls)]
    for _k in range(3):
        es = ends(lines)
        keep = []
        for i, ln in enumerate(lines):
            if len(ln) < 6:
                touch = [sum(1 for q, j, _s in es if j != i and math.dist(q, ln[e]) <= tol) for e in (0, -1)]
                if min(touch) == 0:
                    continue
            keep.append(ln)
        lines = keep
    merged = True
    while merged:
        merged = False
        es = ends(lines)
        for q, i, si in es:
            near = [(j, sj) for q2, j, sj in es if j != i and math.dist(q, q2) <= tol]
            if len(near) != 1:
                continue
            j, sj = near[0]
            a = lines[i] if si == 1 else lines[i][::-1]
            b = lines[j] if sj == 0 else lines[j][::-1]
            lines = [ln for k, ln in enumerate(lines) if k not in (i, j)] + [a + b[1:]]
            merged = True
            break
    return lines


def pixels_to_grid(lines, corners, w, h) -> list:
    """Pixel lines → the pegs' grid, with the picture's corners (lower-left, lower-right, upper-right, upper-left)."""
    ll, lr, _ur, ul = corners
    out = []
    for ln in lines:
        q = []
        for c, r in ln:
            u, v = c / max(w - 1, 1), 1.0 - r / max(h - 1, 1)
            q.append((ll[0] + u * (lr[0] - ll[0]) + v * (ul[0] - ll[0]), ll[1] + u * (lr[1] - ll[1]) + v * (ul[1] - ll[1])))
        out.append(q)
    return out



def _ocr_strip(gray, a, b, half=14):
    """The text along the segment a→b of a grey picture (PIL), read both ways up; '' without Tesseract."""
    try:
        from core import wanic_ocr as OCR
        pt = OCR._tesseract()
    except Exception:                                      # noqa: BLE001
        pt = None
    if pt is None:
        return ""
    from PIL import Image
    d = math.dist(a, b)
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    big = gray.crop((int(cx - d / 2 - 40), int(cy - d / 2 - 40), int(cx + d / 2 + 40), int(cy + d / 2 + 40)))
    r = big.rotate(ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
    w, h = r.size
    strip = r.crop((max(0, w // 2 - int(d / 2)), h // 2 - half, min(w, w // 2 + int(d / 2)), h // 2 + half))
    strip = strip.resize((strip.width * 4, strip.height * 4), Image.LANCZOS)
    strip = strip.point(lambda v: 0 if v < 170 else 255)    # the letters black, the road and ground white
    out = []
    for s_ in (strip, strip.rotate(180)):
        try:
            out.append(pt.image_to_string(s_, lang="tha+eng", config="--psm 7").strip())
        except Exception:                                  # noqa: BLE001
            pass
    return " | ".join(t for t in out if t)


def road_name(text: str) -> str:
    """A road's name from what the map prints along it (owner 1 Jan «หากมีชื่อซอยให้ใส่ด้วย» · «เลขถนนให้ใส่ด้วย»):
    a route number first («Phuket 3034 Rural Rd», «ทางหลวงชนบท ภก. 3034» → «ทางหลวงชนบท ภก. 3034»), then a soi/road
    name in Thai («ซอยบ่อสอมไม้ขาว»), then in English («Soi Bo Som Mai Khao»); '' when nothing reads."""
    import re
    t = str(text or "")
    m = re.search(r"(?:ภก|ภ\.ก|Phuket)\D{0,6}(\d{4})", t) or re.search(r"(\d{4})\s*Rural", t)
    if m:
        return f"ทางหลวงชนบท ภก. {m.group(1)}"
    m = re.search(r"(?:ทางหลวง\D{0,12}|Route\s*|Highway\s*|Hwy\.?\s*)(\d{1,4})", t)
    if m:
        return f"ทางหลวงหมายเลข {m.group(1)}"
    m = re.search(r"[ซช]อย\s*([ก-๙]{3,30})", t)
    if m:
        return "ซอย" + m.group(1)
    m = re.search(r"ถนน\s*([ก-๙]{3,30})", t)
    if m:
        return "ถนน" + m.group(1)
    m = re.search(r"\b(Soi|Thanon|Road|Rd\.?)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,4})", t)
    if m:
        return f"{m.group(1)} {m.group(2)}".strip()
    m = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\s+(Rd|Road)\b", t)
    if m:
        return f"{m.group(1)} {m.group(2)}"
    return ""


def _windows(ln, size):
    """Chords of about ``size`` px along a line (a label runs along the road, not along one straight piece)."""
    out, acc, start = [], 0.0, ln[0]
    for a, b in zip(ln, ln[1:]):
        acc += math.dist(a, b)
        if acc >= size:
            out.append((start, b))
            start, acc = b, 0.0
    if acc >= size * 0.5:
        out.append((start, ln[-1]))
    return out


def _label_blobs(png: bytes, dark: int = 170):
    """The map's labels themselves: grey letters (channel spread < 25, brightest channel < ``dark``) grouped by a
    dilation into words, each straightened along its own main axis and read both ways up (eng, tha) — [((x, y),
    text)] in pixels. A second way to the names when reading along the traced road finds none (owner 1 Jan)."""
    import io
    import numpy as np
    from PIL import Image
    try:
        from core import wanic_ocr as OCR
        pt = OCR._tesseract()
    except Exception:                                      # noqa: BLE001
        pt = None
    if pt is None:
        return []
    im = Image.open(io.BytesIO(png)).convert("RGB")
    a = np.asarray(im).astype(int)
    mx, mn = a.max(axis=2), a.min(axis=2)
    blob = _grow((mx < dark) & (mx - mn < 25), 6)
    H, W = blob.shape
    seen = np.zeros((H, W), bool)
    gray = im.convert("L")
    out = []
    for y0, x0 in zip(*np.nonzero(blob)):
        if seen[y0, x0]:
            continue
        st, pts = [(y0, x0)], []
        seen[y0, x0] = True
        while st:
            y, x = st.pop()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W and blob[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True
                        st.append((yy, xx))
        if len(pts) < 400 or len(pts) > 40000:
            continue
        P = np.array(pts, float)
        cy, cx = P[:, 0].mean(), P[:, 1].mean()
        w, v = np.linalg.eigh(np.cov(np.vstack([P[:, 1] - cx, P[:, 0] - cy])))
        ang = math.degrees(math.atan2(v[1, 1], v[0, 1]))
        L, T = 4 * math.sqrt(max(w[1], 0)) + 20, 4 * math.sqrt(max(w[0], 0)) + 14
        if L < 40:
            continue
        R = int(L / 2 + T) + 10
        crop = gray.crop((int(cx - R), int(cy - R), int(cx + R), int(cy + R))).rotate(
            ang, resample=Image.BICUBIC, fillcolor=255)
        c = crop.size[0] // 2
        s_ = crop.crop((int(c - L / 2), int(c - T / 2), int(c + L / 2), int(c + T / 2)))
        s_ = s_.resize((s_.width * 4, s_.height * 4), Image.LANCZOS).point(lambda q: 0 if q < dark - 20 else 255)
        texts = []
        for im_ in (s_, s_.rotate(180)):
            for lang in ("eng", "tha"):
                try:
                    texts.append(pt.image_to_string(im_, lang=lang, config="--psm 7").strip())
                except Exception:                          # noqa: BLE001
                    pass
        out.append(((cx, cy), " | ".join(t for t in texts if t)))
    return out


def road_names(png: bytes, lines) -> list:
    """The name of every traced line (in its pixels) read from the map's labels along it: [name or '']."""
    import io
    from PIL import Image
    gray = Image.open(io.BytesIO(png)).convert("L")
    out = []
    for ln in lines:
        texts = [_ocr_strip(gray, a, b, 11) for a, b in _windows(ln, 190.0)]
        names = [road_name(t) for t in texts]
        names = [n for n in names if n]
        num = [n for n in names if n.startswith("ทางหลวง")]
        thai = [n for n in names if n[:1] >= "ก"]
        out.append((num or thai or names or [""])[0])
    if not all(out):                                       # the labels themselves, placed on the nearest road
        for dark in (170, 205):
            for (px, py), txt in _label_blobs(png, dark):
                nm = road_name(txt)
                if not nm:
                    continue
                d = [min(math.dist((px, py), q) for q in ln) if ln else 1e9 for ln in lines]
                k = min(range(len(lines)), key=lambda i: d[i]) if lines else None
                if k is not None and d[k] < 25 and (not out[k] or (nm.startswith("ทางหลวง") and
                                                                   not out[k].startswith("ทางหลวง"))):
                    out[k] = nm
    return out
