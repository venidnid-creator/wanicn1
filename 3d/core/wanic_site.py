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
            name = " ".join(p for p in parts if not _isnum(p)) or f"หมุด {len(out) + 1}"
            out.append((name, nums[-2], nums[-1]))
    return out


def _isnum(s):
    try:
        float(s)
        return True
    except ValueError:
        return False
