# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รายงานสำรวจแปลงที่ดิน — the arithmetic behind the client's report, no Qt.

The ground is the triangulated surface through every surveyed point (corners and spot heights). Each triangle is cut by
the parcel, so areas by height, slope and direction, and the cut and fill to a level, are exact sums over the pieces and
add up to the parcel's area. Slopes are per cent; directions are grid azimuths, clockwise from north, downhill."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.wanic_landcheck import _area, _clip, inside
from core.wanic_landsurvey import check_deed
from core.wanic_survey import combined_factor, dms, from_utm, rai_text, shift, to_utm

#: The report's own slope bands: (from %, name, what it means to somebody about to build).
SLOPES = ((0, "ราบ", "ก่อสร้างได้สะดวก ต้องวางแนวระบายน้ำ"),
          (2, "ลาดเล็กน้อย", "เหมาะกับการก่อสร้าง ระบายน้ำได้เองดี"),
          (5, "ลาดปานกลาง", "ควรปรับระดับหรือแบ่งขั้นดิน"),
          (12, "ลาดชัน", "ต้องออกแบบขั้นดินและป้องกันการกัดเซาะ"),
          (20, "ชันมาก", "ต้องมีวิศวกรออกแบบเสถียรภาพลาดดิน"),
          (35, "สูงชัน", "มีข้อจำกัดการใช้ที่ดิน ให้ตรวจสอบกับหน่วยงานก่อน"))
FLAT = 1.0                       # %: below it a direction of slope means nothing
DIRECTIONS = ("เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้", "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก", "ตะวันตกเฉียงเหนือ")
MAX_POINTS = 6000


def compass(az: float) -> str:
    return DIRECTIONS[int(((az % 360) + 22.5) // 45) % 8]


def slope_band(pct: float) -> int:
    return max(i for i, s in enumerate(SLOPES) if pct + 1e-9 >= s[0])


@dataclass
class Piece:
    ring: list                   # (x, y) of the triangle's part inside the parcel
    area: float
    plane: tuple                 # z = a x + b y + c
    thin: bool = False           # a sliver of a triangle: its slope says nothing about the ground

    def z(self, p) -> float:
        return self.plane[0] * p[0] + self.plane[1] * p[1] + self.plane[2]

    @property
    def slope(self) -> float:
        return math.hypot(self.plane[0], self.plane[1]) * 100

    @property
    def aspect(self) -> float:
        return math.degrees(math.atan2(-self.plane[0], -self.plane[1])) % 360


@dataclass
class Land:
    corners: list                # (name, N, E, Z, neighbour of the side to the next corner)
    points: list                 # every surveyed point (name, N, E, Z), corners first
    origin: tuple                # (E, N) taken off: the figures below are small
    ring: list                   # the corners, (x, y)
    pts: list                    # (x, y, z) of the surface
    tris: list
    pieces: list
    area: float
    perimeter: float
    sides: list
    zmin: tuple                  # (z, x, y)
    zmax: tuple
    zmean: float
    slope_mean: float
    slope_max: float
    slopes: list                 # area of each band of SLOPES
    aspects: list                # area facing each of DIRECTIONS
    flat: float                  # area too flat to face anywhere
    trend: tuple                 # (slope %, azimuth) of the best plane through the whole parcel
    bare: list = field(default_factory=list)      # sides with no heights along them


def _centroid(ring):
    a = _area(ring)
    if abs(a) < 1e-12:
        return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
    x0, y0 = ring[0]
    x = y = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        x1, x2, y1, y2 = x1 - x0, x2 - x0, y1 - y0, y2 - y0
        c = x1 * y2 - x2 * y1
        x += (x1 + x2) * c
        y += (y1 + y2) * c
    return x0 + x / (6 * a), y0 + y / (6 * a)


def _crosses(ring) -> bool:
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            c, d = ring[j], ring[(j + 1) % n]
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                return True
    return False


def analyse(corners, spots=()) -> Land:
    """corners: (name, N, E, Z[, neighbour]) round the parcel; spots: (name, N, E, Z) of other ground points, inside the
    parcel or near it."""
    import numpy as np

    from core.terrain_build import delaunay
    corners = [(str(c[0]), float(c[1]), float(c[2]), float(c[3]), str(c[4]) if len(c) > 4 else "") for c in corners]
    if len(corners) < 3:
        raise ValueError("ต้องมีหมุดเขตอย่างน้อย 3 หมุด")
    if len(corners) + len(spots) > MAX_POINTS:
        raise ValueError(f"จุดสำรวจเกิน {MAX_POINTS:,} จุด — ลดความถี่ของจุดก่อน")
    E0, N0 = math.floor(min(c[2] for c in corners)), math.floor(min(c[1] for c in corners))
    ring = [(c[2] - E0, c[1] - N0) for c in corners]
    for i, p in enumerate(ring):
        if math.dist(p, ring[i - 1]) < 0.001:
            raise ValueError(f"หมุด {corners[i - 1][0]} และ {corners[i][0]} อยู่ที่เดียวกัน")
    if _crosses(ring):
        raise ValueError("เส้นเขตตัดกันเอง — เรียงหมุดตามลำดับรอบแปลง")
    if _area(ring) < 0:                                   # clockwise on the ground: turned for the arithmetic only
        turned = ring[::-1]
    else:
        turned = ring
    A = abs(_area(ring))
    if A < 1:
        raise ValueError("เนื้อที่แปลงน้อยเกินไป — ตรวจพิกัดหมุดเขต")
    pts, seen, allp = [], set(), []
    for name, N, E, Z in [c[:4] for c in corners] + [(str(s[0]), float(s[1]), float(s[2]), float(s[3])) for s in spots]:
        allp.append((name, N, E, Z))
        key = (round(E - E0, 3), round(N - N0, 3))
        if key not in seen:
            seen.add(key)
            pts.append((E - E0, N - N0, Z))
    tris = [t for t in delaunay([p[:2] for p in pts])]
    pieces = []
    for i, j, k in tris:
        a, b, c = pts[i], pts[j], pts[k]
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-9:
            continue
        tri = [a[:2], b[:2], c[:2]] if det > 0 else [a[:2], c[:2], b[:2]]
        part = _clip(turned, tri)
        area = _area(part) if len(part) > 2 else 0
        if area < 1e-6:
            continue
        gx = ((b[2] - a[2]) * (c[1] - a[1]) - (c[2] - a[2]) * (b[1] - a[1])) / det
        gy = ((b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])) / det
        long = max(math.dist(a[:2], b[:2]), math.dist(b[:2], c[:2]), math.dist(c[:2], a[:2]))
        pieces.append(Piece(part, area, (gx, gy, a[2] - gx * a[0] - gy * a[1]), abs(det) / long < long * .12))
    got = sum(p.area for p in pieces)
    if abs(got - A) > max(0.01, A * 1e-4):
        raise ValueError("สร้างผิวดินไม่ครบแปลง — ตรวจพิกัดหมุดเขตและจุดระดับ")
    corner_z = [(p.z(q), *q) for p in pieces for q in p.ring]
    bands, faces, flat = [0.0] * len(SLOPES), [0.0] * 8, 0.0
    for p in pieces:
        bands[slope_band(p.slope)] += p.area
        if p.slope < FLAT:
            flat += p.area
        else:
            faces[int((p.aspect + 22.5) // 45) % 8] += p.area
    mean = sum(p.area * p.z(_centroid(p.ring)) for p in pieces) / got
    # the best plane, each piece weighted by its area
    M = np.array([[*_centroid(p.ring), 1.0] for p in pieces])
    w = np.sqrt([p.area for p in pieces])
    z = np.array([p.z(m) for p, m in zip(pieces, M[:, :2])])
    if len(pieces) >= 3:
        a, b, _c = np.linalg.lstsq(M * w[:, None], z * w, rcond=None)[0]
    else:
        a = sum(p.area * p.plane[0] for p in pieces) / got
        b = sum(p.area * p.plane[1] for p in pieces) / got
    sides = []
    ccw = turned is ring
    for i, (p, q) in enumerate(zip(ring, ring[1:] + ring[:1])):
        az = math.degrees(math.atan2(q[0] - p[0], q[1] - p[1])) % 360
        dz = corners[(i + 1) % len(corners)][3] - corners[i][3]
        L = math.dist(p, q)
        sides.append({"from": corners[i][0], "to": corners[(i + 1) % len(corners)][0], "az": az, "length": L, "dz": dz,
                      "slope": dz / L * 100, "faces": compass(az + 90 if ccw else az - 90), "next": corners[i][4]})
    big = [p for p in pieces if p.area > A * 1e-4 and not p.thin] or pieces
    return Land(corners, allp, (E0, N0), ring, pts, tris, pieces, A, sum(s["length"] for s in sides), sides,
                min(corner_z), max(corner_z), mean, sum(p.slope * p.area for p in pieces) / got, max(p.slope for p in big),
                bands, faces, flat, (math.hypot(a, b) * 100, math.degrees(math.atan2(-a, -b)) % 360),
                _bare_sides(corners, ring, pts, A))


def _bare_sides(corners, ring, pts, A) -> list:
    """Sides with a long stretch and no height near it: the ground there is only a guess."""
    out, gap = [], max(20.0, 2.5 * math.sqrt(A / len(pts)))
    for i, (p, q) in enumerate(zip(ring, ring[1:] + ring[:1])):
        L = math.dist(p, q)
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        on = sorted([0.0, L] + [t for t, off in (((x - p[0]) * ux + (y - p[1]) * uy, abs((y - p[1]) * ux - (x - p[0]) * uy))
                                                 for x, y, _z in pts) if 0 < t < L and off < 1.0])
        if max(b - a for a, b in zip(on, on[1:])) > gap:
            out.append(f"{corners[i][0]}–{corners[(i + 1) % len(ring)][0]}")
    return out


def half(ring, value, keep_above: bool):
    """The part of ``ring`` where ``value(p)`` (linear in the plan) is ≥ 0, or ≤ 0."""
    s = 1 if keep_above else -1
    out = []
    for p, q in zip(ring, ring[1:] + ring[:1]):
        a, b = value(p) * s, value(q) * s
        if a >= 0:
            out.append(p)
        if a * b < 0:
            t = a / (a - b)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def earthwork(land: Land, level: float) -> dict:
    """Cut and fill to one flat level (compact volumes, vertical at the boundary)."""
    out = {}
    for key, above in (("cut", True), ("fill", False)):
        v = a = 0.0
        for p in land.pieces:
            part = half(p.ring, lambda q, p=p: p.z(q) - level, above)
            if len(part) > 2:
                s = _area(part)
                a += s
                v += s * abs(p.z(_centroid(part)) - level) if s > 1e-12 else 0
        out[key], out[key + "_area"] = v, a
    out["level"], out["net"] = level, out["fill"] - out["cut"]
    return out


def interval(land: Land) -> float:
    """A contour interval that gives about eight to fifteen lines."""
    rise = max(land.zmax[0] - land.zmin[0], 1e-6)
    for step in (.05, .1, .2, .25, .5, 1, 2, 5, 10, 20, 50):
        if rise / step <= 14:
            return step
    return 100.0


def contours(land: Land, step: float) -> dict:
    """{level: [((x, y), (x, y)), …]} inside the parcel."""
    out = {}
    first = math.ceil(land.zmin[0] / step - 1e-9)
    for k in range(first, math.floor(land.zmax[0] / step + 1e-9) + 1):
        level = k * step
        at = level + 1e-7 * step                          # never exactly through a corner
        lines = []
        for p in land.pieces:
            hits = []
            for a, b in zip(p.ring, p.ring[1:] + p.ring[:1]):
                u, v = p.z(a) - at, p.z(b) - at
                if u * v < 0:
                    t = u / (u - v)
                    hits.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            hits.sort(key=lambda q, p=p: -p.plane[1] * q[0] + p.plane[0] * q[1])    # in order along the line
            lines += [(a, b) for a, b in zip(hits[::2], hits[1::2]) if math.dist(a, b) > 1e-6]
        if lines:
            out[round(level, 6)] = lines
    return out


def heights(land: Land, xy):
    """z of many places (an n × 2 array); nan outside the surveyed surface."""
    import numpy as np
    xy = np.asarray(xy, float)
    out = np.full(len(xy), np.nan)
    P = np.array(land.pts)
    for t in land.tris:
        a, b, c = P[list(t)]
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        near = np.nonzero((xy[:, 0] >= lo[0] - 1e-6) & (xy[:, 0] <= hi[0] + 1e-6)
                          & (xy[:, 1] >= lo[1] - 1e-6) & (xy[:, 1] <= hi[1] + 1e-6))[0]
        if not len(near):
            continue
        det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(det) < 1e-9:
            continue
        q = xy[near] - a[:2]
        u = (q[:, 0] * (c[1] - a[1]) - (c[0] - a[0]) * q[:, 1]) / det
        v = ((b[0] - a[0]) * q[:, 1] - q[:, 0] * (b[1] - a[1])) / det
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        out[near[ok]] = a[2] + u[ok] * (b[2] - a[2]) + v[ok] * (c[2] - a[2])
    return out


def ground(land: Land, xy):
    """:func:`heights` for places in the parcel: one a hair outside the triangles, on the boundary itself, takes the
    height of the nearest piece of ground."""
    z = heights(land, xy)
    for i, v in enumerate(z):
        if v != v:
            p = xy[i]
            near = min(land.pieces, key=lambda q: min(_off(a, b, p) for a, b in zip(q.ring, q.ring[1:] + q.ring[:1])))
            z[i] = near.z(p)
    return z


def _off(a, b, p) -> float:
    """Distance from ``p`` to the segment a–b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = dx * dx + dy * dy
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d)) if d else 0
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def fill_heights(corners, spots) -> tuple:
    """Corners whose Z is None take it from the surface through the other points; (corners, names filled)."""
    from types import SimpleNamespace

    from core.terrain_build import delaunay
    blank = [i for i, c in enumerate(corners) if c[3] is None]
    if not blank:
        return list(corners), []
    known = list({(round(q[1], 3), round(q[2], 3)): q for q in [*spots, *(c for c in corners if c[3] is not None)]}.values())
    if len(known) < 3:
        raise ValueError("หมุดเขตยังไม่มีค่าระดับ Z — กรอก Z ของหมุด หรือใส่จุดระดับรอบแปลงก่อน")
    E0, N0 = known[0][2], known[0][1]
    pts = [(q[2] - E0, q[1] - N0, q[3]) for q in known]
    z = heights(SimpleNamespace(pts=pts, tris=delaunay([q[:2] for q in pts])), [(corners[i][2] - E0, corners[i][1] - N0) for i in blank])
    out = list(corners)
    for i, v in zip(blank, z):
        if v != v:
            raise ValueError(f"หมุด {corners[i][0]} ไม่มีค่าระดับ และอยู่นอกแนวจุดระดับ — กรอก Z ของหมุดนี้")
        out[i] = (*corners[i][:3], float(v), *corners[i][4:])
    return out, [corners[i][0] for i in blank]


def section(land: Land, az: float, n: int = 240) -> dict:
    """The ground along the line through the parcel's middle on azimuth ``az``: [(distance, z or None)], both ends."""
    import numpy as np
    cx, cy = _centroid(land.ring)
    d = math.sin(math.radians(az)), math.cos(math.radians(az))
    cut = []
    for a, b in zip(land.ring, land.ring[1:] + land.ring[:1]):
        u = (a[0] - cx) * d[1] - (a[1] - cy) * d[0]
        v = (b[0] - cx) * d[1] - (b[1] - cy) * d[0]
        if (u < 0) != (v < 0):
            t = u / (u - v)
            q = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            cut.append((q[0] - cx) * d[0] + (q[1] - cy) * d[1])
    s = np.linspace(min(cut), max(cut), n)
    xy = np.column_stack([cx + s * d[0], cy + s * d[1]])
    z = ground(land, xy)
    line = [(float(t - s[0]), float(h) if i in (0, n - 1) or inside(p, land.ring) else None)
            for i, (t, h, p) in enumerate(zip(s, z, xy))]
    return {"az": az, "line": line, "a": tuple(xy[0]), "b": tuple(xy[-1]), "length": float(s[-1] - s[0])}


def long_axis(land: Land) -> float:
    """Azimuth of the parcel's longest spread, 0 to 180."""
    best = max(((math.dist(p, q), p, q) for p in land.ring for q in land.ring), key=lambda t: t[0])
    _d, p, q = best
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1])) % 180


def where(land: Land, x: float, y: float) -> str:
    """«ใกล้หมุด B2» or «ด้านทิศเหนือของแปลง» for a place in the parcel."""
    size = math.sqrt(land.area)
    d, i = min((math.dist((x, y), p), i) for i, p in enumerate(land.ring))
    if d < size * .12:
        return f"ใกล้หมุด {land.corners[i][0]}"
    cx, cy = _centroid(land.ring)
    if math.dist((x, y), (cx, cy)) < size * .15:
        return "กลางแปลง"
    return "ด้านทิศ" + compass(math.degrees(math.atan2(x - cx, y - cy)))


def position(land: Land, zone, datum="WGS84") -> dict | None:
    """Latitude, longitude (WGS84) of the middle and corners, the grid factors and the area on the ground."""
    if not zone:
        return None
    E0, N0 = land.origin

    def ll(x, y):
        la, lo = from_utm(E0 + x, N0 + y, zone, datum)
        return shift(la, lo, 0, datum, "WGS84")[:2]
    mid = ll(*_centroid(land.ring))
    if not (5 <= mid[0] <= 21 and 97 <= mid[1] <= 106.5):
        raise ValueError("พิกัดอยู่นอกประเทศไทย — ตรวจค่า N, E และโซน หรือเลือก «พิกัดสมมติ»")
    la, lo = from_utm(E0 + _centroid(land.ring)[0], N0 + _centroid(land.ring)[1], zone, datum)
    k = to_utm(la, lo, datum, zone)["k"] * combined_factor(la, lo, land.zmean, datum)["ef"]
    return {"mid": mid, "corners": [ll(*p) for p in land.ring], "k": k, "ground_area": land.area / k ** 2}


def findings(land: Land, deed_m2: float = 0.0, road: float | None = None, ground: float | None = None) -> list:
    """What the figures say, in plain Thai: (heading, sentence). ``ground``: the area on the ground, when known."""
    out = []
    rise = land.zmax[0] - land.zmin[0]
    band = slope_band(land.slope_mean)
    name, means = SLOPES[band][1:]
    out.append(("สภาพพื้นที่", f"ความลาดเฉลี่ย {land.slope_mean:.1f} % จัดเป็นพื้นที่{name} — {means}"))
    out.append(("ความสูงต่ำ", f"จุดสูงสุด {land.zmax[0]:.2f} ม. อยู่{where(land, *land.zmax[1:])} · จุดต่ำสุด {land.zmin[0]:.2f} ม. "
                f"อยู่{where(land, *land.zmin[1:])} · ต่างกัน {rise:.2f} ม."))
    if land.trend[0] >= 0.3:
        out.append(("ทิศทางน้ำ", f"พื้นที่ลาดลงโดยรวมไปทางทิศ{compass(land.trend[1])} ({land.trend[0]:.1f} %) "
                    "น้ำผิวดินจะไหลไปด้านนั้น ควรวางรางหรือท่อระบายน้ำไว้รับ"))
    else:
        out.append(("ทิศทางน้ำ", "พื้นที่เกือบราบ ไม่มีทิศลาดเด่นชัด ต้องกำหนดความลาดผิวดินและทางระบายน้ำเอง"))
    if deed_m2:
        c = check_deed(ground or land.area, deed_m2)
        out.append(("เนื้อที่เทียบเอกสารสิทธิ", f"สำรวจได้{'มาก' if c['diff'] >= 0 else 'น้อย'}กว่าเอกสาร {abs(c['diff']) / 4:,.1f} ตารางวา "
                    + ("ไม่เกิน" if c["passes"] else "เกิน") + f"เกณฑ์เฉลี่ยของกรมที่ดิน ({c['allow'] / 4:,.1f} ตารางวา ระเบียบ พ.ศ. 2566)"
                    + ("" if c["passes"] else " ควรยื่นรังวัดสอบเขตกับสำนักงานที่ดิน")))
    if road is not None:
        w = earthwork(land, road)
        low = road - land.zmean
        out.append(("ระดับเทียบถนน", f"ดินเดิมเฉลี่ย{'ต่ำ' if low >= 0 else 'สูง'}กว่าถนนหน้าแปลง {abs(low):.2f} ม. · ปรับทั้งแปลงให้เท่าถนน "
                    f"ถม {w['fill']:,.0f} ลบ.ม. ตัด {w['cut']:,.0f} ลบ.ม. (ปริมาตรแน่น)"))
    long = max(land.sides, key=lambda s: s["length"])
    out.append(("การวางตัวของแปลง", f"ด้านยาวที่สุด {long['length']:.2f} ม. ({long['from']}–{long['to']}) หันออกไปทางทิศ{long['faces']}"
                + (f" ติด{long['next']}" if long["next"] else "")))
    return out


def example() -> tuple:
    """An invented parcel (corners, spots, info) to try the report with; the place and the figures are made up."""
    import random

    def f(x, y):
        return (312 + 4.2 * math.exp(-((x - 20) ** 2 + (y - 95) ** 2) / 4200) + .018 * y - .012 * x
                + .35 * math.sin(x / 17) * math.cos(y / 21))
    ring = [(4, 2), (66, -6), (92, 38), (84, 104), (38, 122), (-3, 88)]
    beside = ("ทางสาธารณประโยชน์", "ที่ดินข้างเคียง", "ลำราง", "ที่ดินข้างเคียง", "ที่ดินข้างเคียง", "ที่ดินข้างเคียง")
    E0, N0 = 498200, 2060300
    corners = [(f"B{i}", N0 + y, E0 + x, round(f(x, y), 3), t) for i, ((x, y), t) in enumerate(zip(ring, beside), 1)]
    rnd, spots = random.Random(3), []
    for i in range(-1, 10):
        for j in range(-1, 13):
            x, y = i * 10.5 + rnd.uniform(-2, 2), j * 10 + rnd.uniform(-2, 2)
            if inside((x, y), ring):
                spots.append((str(len(spots) + 1), round(N0 + y, 3), round(E0 + x, 3), round(f(x, y), 3)))
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):            # along the boundary, as it should be measured
        m = round(math.dist((x1, y1), (x2, y2)) / 15)
        for k in range(1, m):
            x, y = x1 + (x2 - x1) * k / m, y1 + (y2 - y1) * k / m
            spots.append((str(len(spots) + 1), round(N0 + y, 3), round(E0 + x, 3), round(f(x, y), 3)))
    return corners, spots, {"project": "แปลงตัวอย่าง เชิงดอย", "client": "(ชื่อลูกค้า)", "place": "ต.ตัวอย่าง อ.ตัวอย่าง จ.ตัวอย่าง",
                            "deed_no": "(เลขที่เอกสารสิทธิ)", "date": "(วันที่สำรวจ)", "bench": "หมุด BM.1 ค่าระดับ 312.500 ม. รทก. (สมมติ)",
                            "method": "กล้องประมวลผลรวมและเครื่องรับ GNSS แบบ RTK (ตัวอย่าง)", "accuracy": "ทางราบ ±2 ซม. ทางดิ่ง ±3 ซม. (ตัวอย่าง)"}


__all__ = ["analyse", "contours", "earthwork", "findings", "interval", "position", "section", "dms", "rai_text"]
