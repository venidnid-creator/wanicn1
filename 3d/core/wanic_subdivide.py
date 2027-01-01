# SPDX-License-Identifier: GPL-3.0-or-later
"""แบ่งแปลงที่ดิน และหักเป็นทางสาธารณะ (owner 1 Jan «ให้มีปุ่มแบ่งที่ดินเพิ่ม และปุ่มหักเป็นทางสาธารณะ โดยให้ผู้ใช้
กรอกข้อมูลเองว่าจะแบ่งกี่แปลง ทางสาธารณะกว้างกี่เมตร มีกี่ด้าน จากขอบที่ดิน»): a strip of the given width inside the
parcel along each side chosen is taken off as a public way, then the rest is cut into lots of equal area by lines
square to the front side (the side the lots face), so every lot reaches the way. Areas in m² and ไร่-งาน-ตร.ว."""
from __future__ import annotations

import math

LAW_ALLOT = ("แบ่งที่ดินเป็นแปลงย่อยตั้งแต่ 10 แปลงขึ้นไปเพื่อจำหน่าย เป็นการจัดสรรที่ดิน ต้องได้รับอนุญาตจาก"
             "คณะกรรมการจัดสรรที่ดินจังหวัด — พระราชบัญญัติการจัดสรรที่ดิน พ.ศ. 2543 มาตรา 4 และมาตรา 21")
LAW_WAY = ("ทางที่หักออก: ตรวจขั้นตอนการยกที่ดินให้เป็นทางสาธารณประโยชน์ในการรังวัดแบ่งแยก และความกว้างทางที่ต้องการ "
           "กับสำนักงานที่ดินและองค์กรปกครองส่วนท้องถิ่นก่อนรังวัด — ความกว้างในโปรแกรมเป็นค่าที่ผู้ใช้กรอก")


def rai_text(m2: float) -> str:
    wa = m2 / 4.0
    r, rem = divmod(wa, 400.0)
    g, w = divmod(rem, 100.0)
    if round(w, 1) >= 100.0:
        g, w = g + 1, 0.0
    if g >= 4:
        r, g = r + 1, g - 4
    return f"{int(r)} ไร่ {int(g)} งาน {w:.1f} ตารางวา"


def _strip(a, b, w, inward, L=1e5):
    """The band of width ``w`` on the inside of side a→b, long enough to cover the parcel."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy) or 1.0
    ux, uy = dx / d, dy / d
    nx, ny = inward
    p0 = (a[0] - ux * L, a[1] - uy * L)
    p1 = (b[0] + ux * L, b[1] + uy * L)
    return [p0, p1, (p1[0] + nx * w, p1[1] + ny * w), (p0[0] + nx * w, p0[1] + ny * w)]


def _ring(g):
    """The outer ring of a (multi)polygon's largest part, without the closing point."""
    from shapely.geometry import MultiPolygon
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda x: x.area)
    return [tuple(map(float, c)) for c in list(g.exterior.coords)[:-1]]


def subdivide(ring, lots: int, way_w: float = 0.0, way_sides=(), front: int = None, names=None) -> dict:
    """``ring`` the parcel [(x, y)] (metres, in order round it); ``lots`` how many lots; ``way_w`` the public way's
    width, m (0: none); ``way_sides`` the sides (index i = ring[i] → ring[i + 1]) the way runs along, inside the
    boundary; ``front`` the side the lots face (default: the first way side, else the longest side). {"way",
    "way_area", "lots": [{"name", "ring", "area", "rai", "front", "depth"}], "area", "net", "notes"}."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    n = len(ring)
    if n < 3:
        raise ValueError("ต้องมีหมุดรอบแปลงอย่างน้อย 3 หมุด")
    if int(lots) < 1:
        raise ValueError("จำนวนแปลงต้องอย่างน้อย 1")
    P = Polygon(ring)
    if not P.is_valid or P.area <= 0:
        raise ValueError("รูปแปลงไม่ถูกต้อง (เส้นรอบแปลงตัดกันเอง) — เรียงหมุดรอบแปลงก่อน")
    ccw = P.exterior.is_ccw
    sides = [(ring[i], ring[(i + 1) % n]) for i in range(n)]

    def inward(i):
        a, b = sides[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1.0
        return (-dy / d, dx / d) if ccw else (dy / d, -dx / d)        # left of a CCW loop is inside
    ws = [int(i) % n for i in way_sides or []]
    way = None
    if way_w > 0 and ws:
        way = unary_union([P.intersection(Polygon(_strip(*sides[i], float(way_w), inward(i)))) for i in ws])
        rest = P.difference(way)
        # a hair-thin spike left where the way meets the boundary (floating point) is opened away, corners kept
        rest = rest.buffer(-0.001, join_style=2).buffer(0.001, join_style=2)
    else:
        rest = P
    if rest.is_empty or rest.area < 1.0:
        raise ValueError("ทางสาธารณะกว้างเกินแปลง — ลดความกว้างหรือจำนวนด้าน")
    f = int(front) % n if front is not None else (ws[0] if ws else max(range(n), key=lambda i: LineString(sides[i]).length))
    a, b = sides[f]
    L_ = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    u = ((b[0] - a[0]) / L_, (b[1] - a[1]) / L_)
    nv = inward(f)
    ts = [x * u[0] + y * u[1] for x, y in _ring(rest)]
    t0, t1 = min(ts), max(ts)
    big = 1e5

    def part(ta, tb):
        q = Polygon([(u[0] * ta - nv[0] * big, u[1] * ta - nv[1] * big), (u[0] * tb - nv[0] * big, u[1] * tb - nv[1] * big),
                     (u[0] * tb + nv[0] * big, u[1] * tb + nv[1] * big), (u[0] * ta + nv[0] * big, u[1] * ta + nv[1] * big)])
        return rest.intersection(q)
    A = rest.area
    cuts = [t0]
    for k in range(1, int(lots)):
        lo, hi = cuts[-1], t1
        goal = A * k / int(lots)
        for _i in range(60):                                # bisection on the cut's position
            mid = (lo + hi) / 2
            if part(t0, mid).area < goal:
                lo = mid
            else:
                hi = mid
        cuts.append((lo + hi) / 2)
    cuts.append(t1)
    names = list(names or [])
    out = []
    # the lot's frontage: along the way's inner edge only (not the parcel's own boundary)
    wb = way.boundary.difference(P.boundary.buffer(0.02)) if way is not None else LineString(sides[f])
    for k in range(int(lots)):
        g = part(cuts[k], cuts[k + 1])
        r_ = _ring(g)
        touch = g.boundary.intersection(wb.buffer(0.01)).length if not g.is_empty else 0.0
        out.append({"name": names[k] if k < len(names) and names[k] else f"แปลงที่ {k + 1}", "ring": r_,
                    "area": g.area, "rai": rai_text(g.area), "front": touch,
                    "width": cuts[k + 1] - cuts[k],
                    "depth": max((x * nv[0] + y * nv[1] for x, y in r_), default=0) -
                    min((x * nv[0] + y * nv[1] for x, y in r_), default=0)})
    notes = []
    if int(lots) + 0 >= 10:
        notes.append(LAW_ALLOT)
    if way is not None:
        notes.append(LAW_WAY)
    if way is not None and any(x["front"] < 0.5 for x in out):
        notes.append("มีแปลงที่ไม่ติดทางสาธารณะ — เปลี่ยนด้านหน้าแปลงหรือเพิ่มด้านของทาง")
    return {"way": _ring(way) if way is not None and not way.is_empty else [],
            "way_parts": [[tuple(map(float, c)) for c in list(g.exterior.coords)[:-1]]
                          for g in (getattr(way, "geoms", None) or [way])] if way is not None and not way.is_empty else [],
            "way_area": way.area if way is not None else 0.0, "lots": out, "area": P.area, "net": A,
            "front_side": f, "notes": notes}



def name_pegs(lots_rings, original, prefix: str = "ม", tol: float = 0.01) -> dict:
    """The pegs of the new lots (owner 1 Jan «เมื่อแบ่งแปลงแล้ว ให้สร้างหมุดใหม่ … หมุดใดใช้ร่วมกันให้หมายเหตุว่าใช้
    หมุดร่วมกับแปลงใด»): every corner of every piece (a corner of one lying on another's side is put in that side
    too, so each piece is closed by its own pegs); a corner at an original peg keeps its name, the others are new
    «ม1, ม2, …». ``lots_rings`` {piece name: ring}; ``original`` [(name, x, y)]. {"rings": {piece: [(peg, x, y)]},
    "new": [(peg, x, y)], "shared": {peg: [pieces]}}."""
    pts = []                                             # every corner once

    def key(p):
        for q in pts:
            if math.dist(p, q[1:]) <= tol:
                return q
        return None
    for ring in lots_rings.values():
        for p in ring:
            if key(p) is None:
                pts.append(("", float(p[0]), float(p[1])))
    named, k = [], 0
    for _n, x, y in pts:
        o = next((nm for nm, ox, oy in original if math.dist((x, y), (ox, oy)) <= tol), None)
        if o is None:
            k += 1
            o = f"{prefix}{k}"
        named.append((o, x, y))
    pts = named

    def on_seg(p, a, b):
        ax, ay, bx, by = a[0], a[1], b[0], b[1]
        L2 = (bx - ax) ** 2 + (by - ay) ** 2
        if L2 <= 0:
            return False
        t = ((p[0] - ax) * (bx - ax) + (p[1] - ay) * (by - ay)) / L2
        if t <= 1e-6 or t >= 1 - 1e-6:
            return False
        return math.dist(p, (ax + t * (bx - ax), ay + t * (by - ay))) <= tol
    rings = {}
    for piece, ring in lots_rings.items():
        out = []
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            out.append(min(pts, key=lambda q: math.dist(q[1:], a)))
            mid = [q for q in pts if on_seg(q[1:], a, b)]
            mid.sort(key=lambda q: math.dist(q[1:], a))
            out += mid
        seen, clean = set(), []
        for q in out:
            if q[0] not in seen:
                seen.add(q[0])
                clean.append(q)
        rings[piece] = clean
    shared = {}
    for piece, ring in rings.items():
        for nm, _x, _y in ring:
            shared.setdefault(nm, []).append(piece)
    orig = {nm for nm, _x, _y in original}
    return {"rings": rings, "new": [q for q in pts if q[0] not in orig],
            "shared": {k_: v for k_, v in shared.items() if len(v) > 1}}
