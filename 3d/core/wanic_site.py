# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ผังบริเวณจากแปลงที่ดินจริง (owner, 1 Dec — «ผังบริเวณ», the site plan of another program as the
workflow): the lot is the deed's boundary pegs (หมุดหลักเขต) in survey coordinates (E, N — UTM or any
local grid), the building is placed in it by the survey point of its own origin and the bearing of
its x axis; the road runs along one lot edge.

``data["drawing_info"]["site_lot"]`` = {"pts": [[E, N], …] the pegs in order, "names": ["หมุด 1", …],
"origin": [E, N] where the building's (0, 0) sits, "rot": degrees of the building's x axis
counter-clockwise from East, "road_edge": the index of the edge on the road (peg i → i+1),
"road_w": the road's width (m), "road_name": text}.

Everything here is pure: the site plan, the fence (3-D, BOQ) and the checks read ``lot_of``.
"""
from __future__ import annotations

import math

RAI = 1600.0          # ตร.ม. ต่อไร่
NGAN = 400.0          # ตร.ม. ต่องาน
WA = 4.0              # ตร.ม. ต่อตารางวา
SIDE_MIN = 2.00       # ผนังมีช่องเปิด ห่างแนวเขต (อาคารสูงไม่เกิน 9 ม.)
SIDE_MIN_TALL = 3.00  # สูงเกิน 9 ม.
OPEN_MIN = 0.30       # ที่ว่างไม่น้อยกว่า 30 % (อาคารอยู่อาศัย)


def site_of(data) -> dict | None:
    info = dict((data or {}).get("drawing_info") or {})
    s = info.get("site_lot")
    if not isinstance(s, dict):
        return None
    try:
        pts = [(float(p[0]), float(p[1])) for p in s.get("pts") or []]
    except (TypeError, ValueError, IndexError):
        return None
    if len(pts) < 3 or abs(area(pts)) < 1.0:
        return None
    o = s.get("origin") or pts[0]
    return {"pts": pts, "names": list(s.get("names") or [f"หมุด {i + 1}" for i in range(len(pts))]),
            "origin": (float(o[0]), float(o[1])), "rot": float(s.get("rot") or 0.0),
            "road_edge": int(s.get("road_edge") or 0) % len(pts), "road_w": float(s.get("road_w") or 6.0),
            "road_name": str(s.get("road_name") or "ถนนสาธารณะ")}


def area(pts) -> float:
    """Signed shoelace area (ตร.ม.)."""
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2.0


def rai_ngan_wa(a: float) -> tuple:
    """(ไร่, งาน, ตารางวา) of an area in ตร.ม., the วา to one decimal as on a deed."""
    a = abs(a)
    r = int(a // RAI)
    a -= r * RAI
    g = int(a // NGAN)
    a -= g * NGAN
    w = round(a / WA, 1)
    if w >= 100.0:
        g, w = g + 1, 0.0
    if g >= 4:
        r, g = r + 1, 0
    return r, g, w


def to_building(s: dict, p) -> tuple:
    """A survey point into the building's frame."""
    c, sn = math.cos(math.radians(s["rot"])), math.sin(math.radians(s["rot"]))
    dx, dy = p[0] - s["origin"][0], p[1] - s["origin"][1]
    return (dx * c + dy * sn, -dx * sn + dy * c)


def to_survey(s: dict, p) -> tuple:
    c, sn = math.cos(math.radians(s["rot"])), math.sin(math.radians(s["rot"]))
    return (s["origin"][0] + p[0] * c - p[1] * sn, s["origin"][1] + p[0] * sn + p[1] * c)


def lot_of(data) -> list | None:
    """The lot's pegs in the building's frame, counter-clockwise; None without a lot."""
    s = site_of(data)
    if not s:
        return None
    return [to_building(s, p) for p in s["pts"]]          # the pegs' own order (either way round)


def bearing(a, b) -> float:
    """Survey bearing (azimuth from north, clockwise, degrees) a → b."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def dms(deg: float) -> str:
    d = int(deg)
    m_ = (deg - d) * 60
    m = int(m_)
    s = round((m_ - m) * 60)
    if s == 60:
        m, s = m + 1, 0
    if m == 60:
        d, m = d + 1, 0
    return f"{d}°{m:02d}'{s:02d}\""


def _seg_dist(p, a, b):
    """(distance, foot) from p to the segment a–b."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy or 1e-12
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    f = (a[0] + vx * t, a[1] + vy * t)
    return math.dist(p, f), f


def _inside(p, poly) -> bool:
    x, y = p
    c = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def footprint(E) -> list:
    """The ground floor rooms' corners — the building's outline points."""
    from core import wanic_building as B
    out = []
    for rm in (r for f in E["floors"][:1] for r in f["rooms"]):
        out += [tuple(p) for p in B.room_corners(rm)]
    return out


def checks(data, E=None) -> dict:
    """{"lot_area", "rng" (ไร่, งาน, วา), "built", "open_pct", "open_ok", "inside", "edges":
    [{"i", "a", "b", "len", "bearing", "dist", "from", "foot", "need", "ok", "road"}]} — the
    setback of the building from every lot edge (its nearest corner), the edge on the road
    measured as the road setback."""
    from core import wanic_building as B
    E = E or B.elements(data)
    lot = lot_of(data)
    s = site_of(data)
    if not lot:
        return {}
    pts = footprint(E)
    built = sum(float(r["w"]) * float(r["d"]) for f in E["floors"][:1] for r in f["rooms"])
    la = area(lot)
    tall = E["n"] * E["H"] > 9.0
    need = SIDE_MIN_TALL if tall else SIDE_MIN
    raw = s["pts"]
    road_i = s["road_edge"]
    ccw = la > 0
    la = abs(la)
    edges = []
    n = len(lot)
    for i in range(n):
        a, b = lot[i], lot[(i + 1) % n]
        best = min(((_seg_dist(p, a, b), p) for p in pts), key=lambda t: t[0][0]) if pts else ((0, a), a)
        (d, foot), frm = best
        L = math.dist(a, b) or 1e-9
        out_n = ((b[1] - a[1]) / L, -(b[0] - a[0]) / L) if ccw else (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
        edges.append({"i": i, "a": a, "b": b, "len": math.dist(a, b), "out": out_n,
                      "bearing": bearing(raw[i], raw[(i + 1) % n]), "dist": d, "from": frm, "foot": foot,
                      "need": need, "ok": d >= need - 1e-6, "road": i == road_i})
    return {"lot_area": la, "rng": rai_ngan_wa(la), "built": built,
            "open_pct": (la - built) / la * 100 if la else 0.0, "open_ok": la - built >= OPEN_MIN * la,
            "inside": all(_inside(p, lot) for p in pts), "edges": edges, "tall": tall}


def gate_on_road(data, width: float):
    """The gate's segment on the road edge, centred on the building's projection: ((x, y), (x, y))."""
    from core import wanic_building as B
    from core import wanic_drawings as D
    lot = lot_of(data)
    c = checks(data)
    if not lot or not c:
        return None
    e = next(e for e in c["edges"] if e["road"])
    a, b = e["a"], e["b"]
    L = e["len"]
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    bx = D.bbox(B.elements(data))
    cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
    t = (cx - a[0]) * u[0] + (cy - a[1]) * u[1]
    w = min(width, L - 1.0)
    t = min(max(t, w / 2 + 0.3), L - w / 2 - 0.3)
    return ((a[0] + u[0] * (t - w / 2), a[1] + u[1] * (t - w / 2)),
            (a[0] + u[0] * (t + w / 2), a[1] + u[1] * (t + w / 2)))


def parse_pegs(text: str) -> list:
    """Pegs typed or pasted (from a deed survey / LandsMaps): one per line «name E N» or «E,N» —
    commas, tabs or spaces. Returns [(name, E, N)]."""
    out = []
    for k, line in enumerate((text or "").splitlines()):
        parts = [p for p in line.replace(",", " ").replace("\t", " ").split() if p]
        nums = []
        for p in parts:
            try:
                nums.append(float(p))
            except ValueError:
                pass
        if len(nums) >= 2:
            # the name is everything before the last two numbers («หมุด 1 700120 1520040» → «หมุด 1»)
            idx = [i for i, p in enumerate(parts) if _isnum(p)][-2:]
            name = " ".join(parts[:idx[0]]) or f"หมุด {len(out) + 1}"
            out.append((name, nums[-2], nums[-1]))
    return out


def _isnum(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


# ---- ที่ดินจากโฉนดแบบอื่น (owner, 2 Dec — the site-plan workflow of his video): by the sides (length + bearing),
#      by the deed's area (ไร่-งาน-ตร.ว.) and a shape, fitted to the deed's area; the building set back from the road

def area_of_rnw(rai: float, ngan: float, wa: float) -> float:
    return float(rai) * RAI + float(ngan) * NGAN + float(wa) * WA


def parse_bearing(text) -> float:
    """«90°00'00"» / «90 0 0» / «90.5» → degrees."""
    t = str(text).replace("°", " ").replace("'", " ").replace('"', " ").replace("’", " ").replace("”", " ")
    parts = [p for p in t.split() if p]
    vals = [float(p) for p in parts[:3]]
    while len(vals) < 3:
        vals.append(0.0)
    return vals[0] + vals[1] / 60.0 + vals[2] / 3600.0


def parse_sides(text: str) -> list:
    """One side a line: «ยาว ภาคทิศ» (the bearing in degrees or d°m's", clockwise from north) — [(L, bearing)]."""
    out = []
    for line in (text or "").splitlines():
        line = line.replace(",", " ").replace("\t", " ").strip()
        if not line:
            continue
        head, _sp, rest = line.partition(" ")
        try:
            out.append((float(head), parse_bearing(rest or "0")))
        except ValueError:
            continue
    return out


def lot_from_sides(sides: list) -> list:
    """A traverse round the lot from (0, 0): each side its length and bearing; the misclosure shared along the
    sides in proportion to their lengths (Bowditch / compass rule). The pegs [(E, N)] (n of them)."""
    if len(sides) < 3:
        return []
    pts = [(0.0, 0.0)]
    for L, b in sides:
        e, n = pts[-1]
        pts.append((e + L * math.sin(math.radians(b)), n + L * math.cos(math.radians(b))))
    de, dn = pts[-1]
    tot = sum(L for L, _b in sides) or 1.0
    acc = 0.0
    out = [(0.0, 0.0)]
    for i, (L, _b) in enumerate(sides[:-1]):
        acc += L
        e, n = pts[i + 1]
        out.append((e - de * acc / tot, n - dn * acc / tot))
    return out


def misclosure(sides: list) -> float:
    e = sum(L * math.sin(math.radians(b)) for L, b in sides)
    n = sum(L * math.cos(math.radians(b)) for L, b in sides)
    return math.hypot(e, n)


SHAPES = {"rect": "สี่เหลี่ยมผืนผ้า", "trap": "สี่เหลี่ยมคางหมู (หลังแคบกว่าหน้า)", "square": "สี่เหลี่ยมจัตุรัส"}


def lot_from_area(area_m2: float, shape: str = "rect", front: float = 0.0) -> list:
    """A lot of the deed's area (owner's «ปรับให้ได้เนื้อที่ตามโฉนด»): the road along the first side (the
    south, from the west peg), ``front`` metres wide (0: a square, or 1:1.5 deep)."""
    A = max(float(area_m2), 1.0)
    if shape == "square":
        f = math.sqrt(A)
        return [(0.0, 0.0), (f, 0.0), (f, f), (0.0, f)]
    f = float(front) or math.sqrt(A / 1.5)
    if shape == "trap":
        b = 0.8 * f
        d = 2 * A / (f + b)
        off = (f - b) / 2
        return [(0.0, 0.0), (f, 0.0), (f - off, d), (off, d)]
    return [(0.0, 0.0), (f, 0.0), (f, A / f), (0.0, A / f)]


def fit_area(pts: list, area_m2: float) -> list:
    """Scale the lot about its first peg so its area is the deed's (a traced or measured lot a little off)."""
    a = abs(area(pts))
    if a < 1e-6 or area_m2 <= 0:
        return pts
    k = math.sqrt(area_m2 / a)
    e0, n0 = pts[0]
    return [(e0 + (e - e0) * k, n0 + (n - n0) * k) for e, n in pts]


def road_frame(pts: list, road_edge: int) -> tuple:
    """(the road edge's start peg, along it (unit), inward into the lot (unit)) — the frame the building's
    setbacks are measured in (left along the road, front inward)."""
    n = len(pts)
    a, b = pts[road_edge % n], pts[(road_edge + 1) % n]
    L = math.dist(a, b) or 1.0
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    ccw = area(pts) > 0
    ix, iy = (-uy, ux) if ccw else (uy, -ux)                  # inward, into the lot
    if not ccw:                                               # the building's +y must point inward
        ux, uy = -ux, -uy
        a = b
    return a, (ux, uy), (ix, iy)


def from_image(px_pts: list, side12: float = 0.0, north_deg: float = 0.0) -> list:
    """Pegs clicked on a photo of the deed (pixels, y down) → metres (E, N): scaled so the first side is
    ``side12`` long (0: left at 1 px = 1 m — fit it to the deed's area after), turned so the deed's north
    (``north_deg`` clockwise from the photo's up) is north."""
    if len(px_pts) < 2:
        return []
    q = [(x, -y) for x, y in px_pts]
    k = side12 / (math.dist(q[0], q[1]) or 1.0) if side12 > 0 else 1.0
    t = math.radians(north_deg)                               # turn counter-clockwise by the north's angle
    c, s_ = math.cos(t), math.sin(t)
    x0, y0 = q[0]
    return [((x - x0) * k * c - (y - y0) * k * s_, (x - x0) * k * s_ + (y - y0) * k * c) for x, y in q]


def place(pts: list, road_edge: int, bbox: tuple, front: float, left: float) -> tuple:
    """Where the building goes (owner: «วางอาคารในที่ดิน ระยะร่นจากแนวเขต»): its x axis along the road edge,
    its front ``front`` metres in from the road line and its left side ``left`` metres along from the road
    edge's first peg. ``bbox`` = the building's (x0, y0, x1, y1). Returns (origin (E, N), rot degrees)."""
    a, (ux, uy), (ix, iy) = road_frame(pts, road_edge)
    rot = math.degrees(math.atan2(uy, ux))
    x0, y0 = bbox[0], bbox[1]
    p = (a[0] + ux * left + ix * front, a[1] + uy * left + iy * front)
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    origin = (p[0] - (x0 * c - y0 * s), p[1] - (x0 * s + y0 * c))
    return origin, rot


def side_table(pts: list, names=None) -> list:
    """[(from-to, length, bearing text)] round the lot."""
    n = len(pts)
    names = names or [f"หมุด {i + 1}" for i in range(n)]
    return [(f"{names[i]}-{names[(i + 1) % n]}", math.dist(pts[i], pts[(i + 1) % n]),
             dms(bearing(pts[i], pts[(i + 1) % n]))) for i in range(n)]
