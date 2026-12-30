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
OPEN_MIN = 0.30       # ที่ว่างไม่น้อยกว่า 30 ใน 100 ของพื้นที่ชั้นที่มากที่สุด (ข้อ 33 (1), อาคารอยู่อาศัย)
BIG_H = 8.00          # ข้อ 41 วรรคสอง: อาคารสูงเกินสองชั้นหรือเกิน 8 ม. (และห้องแถว ตึกแถว บ้านแถว)
ROW_FRONT, ROW_BACK = 3.00, 2.00   # ข้อ 36: บ้านแถว ที่ว่างด้านหน้า ≥ 3 ม. ด้านหลัง ≥ 2 ม.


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
            "road_name": str(s.get("road_name") or "ถนนสาธารณะ"),
            "water_edge": (int(s["water_edge"]) % len(pts)) if s.get("water_edge") not in (None, "", -1) else None,
            "water_w": float(s.get("water_w") or 0.0), "water_large": bool(s.get("water_large"))}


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
    height = E["n"] * E["H"]
    tall = height > 9.0
    need = SIDE_MIN_TALL if tall else SIDE_MIN
    row = bool((E.get("settings") or {}).get("row_units"))
    big = is_big(E["n"], height, row)
    road_need, road_why = road_setback(s["road_w"], big)
    road_need = max(road_need, need, ROW_FRONT if row else 0.0)
    w_i = s.get("water_edge")
    w_need = water_setback(s["water_w"], s["water_large"])[0] if w_i is not None else None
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
        nd = road_need if i == road_i else (max(need, w_need) if i == w_i else need)
        edges.append({"i": i, "a": a, "b": b, "len": math.dist(a, b), "out": out_n,
                      "bearing": bearing(raw[i], raw[(i + 1) % n]), "dist": d, "from": frm, "foot": foot,
                      "need": nd, "ok": d >= nd - 1e-6, "road": i == road_i, "water": i == w_i})
    # ข้อ 33 (1): ที่ว่าง ≥ 30 ใน 100 ของพื้นที่ชั้นใดชั้นหนึ่งที่มากที่สุด (not of the lot)
    biggest = max([sum(float(r["w"]) * float(r["d"]) for r in f["rooms"]) for f in E["floors"]] or [built])
    open_need = OPEN_MIN * biggest
    front = next((e["dist"] for e in edges if e["road"]), 0.0)
    hmax = height_limit(front, s["road_w"])
    return {"lot_area": la, "rng": rai_ngan_wa(la), "built": built,
            "open_pct": (la - built) / la * 100 if la else 0.0, "open_ok": la - built >= open_need - 1e-6,
            "open": la - built, "open_need": open_need, "biggest": biggest,
            "inside": all(_inside(p, lot) for p in pts), "edges": edges, "tall": tall, "big": big, "row": row,
            "road_need": road_need, "road_why": road_why, "height": height, "height_max": hmax,
            "height_ok": height <= hmax + 1e-6}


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


# ---- LandsMaps (owner, 2 Dec: «ได้หลักฐานที่ดินมาแล้ว ดูว่าโฉนดเลขอะไร อำเภออะไร จังหวัดอะไร จากนั้นเข้าเว็บ
# https://landsmaps.dol.go.th/ กรอกจังหวัด อำเภอ เลขที่ดิน จะได้ทราบว่ามีกี่ไร่ งาน ตารางวา แล้วนำเข้ามาใช้ในผังบริเวณ
# โดยเว้นระยะร่นตามที่กฎหมายกำหนด») ----------------------------------------------------------------------------

LANDSMAPS_URL = "https://landsmaps.dol.go.th/"

_TH_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def _num_th(text: str) -> float | None:
    try:
        return float(str(text).translate(_TH_DIGITS).replace(",", ""))
    except ValueError:
        return None


def parse_landsmaps(text: str) -> dict:
    """The parcel box LandsMaps shows (copied as text): {"deed", "survey", "parcel", "rawang", "tambon",
    "amphoe", "province", "rnw": (ไร่, งาน, ตร.ว.), "area" (ตร.ม.), "latlon": (lat, lon), "price"} — only
    what was found. Works with Thai digits and with the labels on their own lines or beside the values."""
    import re
    t = str(text or "").translate(_TH_DIGITS)
    out: dict = {}

    def after(label, pat=r"([^\n\r]+)"):
        m = re.search(label + r"\s*[:：]?\s*" + pat, t)
        return m.group(1).strip() if m else None
    for key, label in (("deed", r"เลขโฉนดที่ดิน"), ("survey", r"หน้าสำรวจ"), ("parcel", r"เลขที่ดิน"),
                       ("rawang", r"ระวาง"), ("tambon", r"ตำบล"), ("amphoe", r"อำเภอ"), ("province", r"จังหวัด")):
        v = after(label)
        if v:
            out[key] = v.split("  ")[0].strip()
    m = re.search(r"(\d+)\s*ไร่\s*(\d+)\s*งาน\s*([\d.]+)\s*(?:ตารางวา|ตร\.?\s*ว\.?)", t)
    if m:
        r_, g_, w_ = int(m.group(1)), int(m.group(2)), float(m.group(3))
        out["rnw"] = (r_, g_, w_)
        out["area"] = area_of_rnw(r_, g_, w_)
    m = re.search(r"(-?\d{1,2}\.\d{4,})\s*,\s*(-?\d{2,3}\.\d{4,})", t)
    if m:
        out["latlon"] = (float(m.group(1)), float(m.group(2)))
    m = re.search(r"([\d,]+(?:\.\d+)?)\s*บาท\s*(?:ต่อ|/)\s*ตารางวา", t)
    if m:
        out["price"] = _num_th(m.group(1))
    return out


def landsmaps_query(province: str, amphoe: str, deed: str) -> str:
    """What to type in LandsMaps' search bar (จังหวัด · อำเภอ · เลขที่), copied for the owner."""
    return " ".join(p for p in (str(province or "").strip(), str(amphoe or "").strip(),
                                str(deed or "").strip()) if p)


#: ระยะร่นตามกฎหมาย (กฎกระทรวงฉบับที่ 55 พ.ศ. 2543 ออกตาม พ.ร.บ.ควบคุมอาคาร แก้ไขถึงฉบับที่ 68 พ.ศ. 2563 —
#: the owner's copy, 16 Dec)
LAW = ("กฎกระทรวงฉบับที่ 55 (พ.ศ. 2543) แก้ไขถึงฉบับที่ 68 (พ.ศ. 2563): ข้อ 33 ที่ว่าง · ข้อ 36 บ้านแถว · "
       "ข้อ 41 ร่นแนวอาคารจากถนนสาธารณะ · ข้อ 42 แหล่งน้ำสาธารณะ · ข้อ 44 ความสูงไม่เกิน 2 เท่าของระยะถึง"
       "เขตถนนฝั่งตรงข้าม · ข้อ 50 ผนังมีหน้าต่าง ประตู ช่องระบายอากาศ ห่างแนวเขตที่ดิน 2.00 ม. (สูงไม่เกิน 9 ม.) / "
       "3.00 ม. (สูงเกิน 9 ม.) — ตรวจกับข้อบัญญัติท้องถิ่น/ผังเมืองรวมอีกครั้ง")


def is_big(storeys: int, height: float, row: bool = False) -> bool:
    """ข้อ 41 วรรคสอง: สูงเกินสองชั้นหรือเกิน 8 ม., ห้องแถว ตึกแถว บ้านแถว (also commercial and public
    buildings — not drawn by this program's houses)."""
    return int(storeys) > 2 or float(height) > BIG_H + 1e-6 or bool(row)


def road_setback(road_w: float, big: bool = False) -> tuple:
    """ข้อ 41: the building line back from the road's edge (the lot line on the road) for a public road
    of this width: (m from the lot line, why). Every building on a road under 6 m: 3 m from the road's
    centre; a big one (:func:`is_big`): a road under 10 m 6 m from the centre, 10–20 m 1/10 of its width
    from its edge, over 20 m 2 m from its edge; a house on a road of 6 m or more: no ข้อ 41 setback."""
    w = float(road_w or 0.0)
    if big:
        if w < 10.0:
            need = max(6.0 - w / 2.0, 0.0)
            return need, (f"ข้อ 41 (2): ถนนกว้าง {w:.2f} ม. (< 10 ม.) อาคารสูงเกิน 2 ชั้น/8 ม. หรืออาคารแถว: "
                          f"ห่างกึ่งกลางถนน ≥ 6.00 ม. = จากแนวเขต {need:.2f} ม.")
        if w <= 20.0:
            need = w / 10.0
            return need, f"ข้อ 41 (2): ถนนกว้าง {w:.2f} ม. (10–20 ม.): ห่างเขตถนน ≥ 1/10 ของความกว้าง = {need:.2f} ม."
        return 2.0, f"ข้อ 41 (3): ถนนกว้าง {w:.2f} ม. (> 20 ม.): ห่างเขตถนน ≥ 2.00 ม."
    if w < 6.0:
        need = max(3.0 - w / 2.0, 0.0)
        return need, f"ข้อ 41: ถนนกว้าง {w:.2f} ม. (< 6 ม.): ห่างกึ่งกลางถนน ≥ 3.00 ม. = จากแนวเขต {need:.2f} ม."
    return 0.0, f"ข้อ 41: ถนนกว้าง {w:.2f} ม. (≥ 6 ม.) อาคารไม่เกิน 2 ชั้น/8 ม.: ไม่ต้องร่นตามข้อ 41 (ใช้ข้อ 50)"


def water_setback(water_w: float, large: bool = False) -> tuple:
    """ข้อ 42: from the edge of a public water (แม่น้ำ คู คลอง ลำราง): narrower than 10 m 3 m, else 6 m; a
    large one (บึง ทะเลสาบ ทะเล) 12 m. (m, why)."""
    w = float(water_w or 0.0)
    if large:
        return 12.0, "ข้อ 42: แหล่งน้ำสาธารณะขนาดใหญ่ (บึง ทะเลสาบ ทะเล): ร่นจากเขต ≥ 12.00 ม."
    if w < 10.0:
        return 3.0, f"ข้อ 42: แหล่งน้ำกว้าง {w:.2f} ม. (< 10 ม.): ร่นจากเขต ≥ 3.00 ม."
    return 6.0, f"ข้อ 42: แหล่งน้ำกว้าง {w:.2f} ม. (≥ 10 ม.): ร่นจากเขต ≥ 6.00 ม."


def height_limit(front: float, road_w: float) -> float:
    """ข้อ 44: the highest the building may be — twice the level distance from its front to the far line of
    the road (for a gable or hip roof the height is to the top of the highest wall)."""
    return 2.0 * (float(front) + float(road_w or 0.0))


def legal_setbacks(road_w: float, tall: bool = False, big: bool = False, row: bool = False,
                   water_w: float | None = None, water_large: bool = False) -> dict:
    """The least setbacks the law asks of a house with openings in its walls: {"front", "side", "back",
    "water", "notes"} — the front the larger of ข้อ 41, ข้อ 50 and (บ้านแถว) ข้อ 36."""
    opening = SIDE_MIN_TALL if tall else SIDE_MIN
    rs, why = road_setback(road_w, big or row)
    front = max(rs, opening, ROW_FRONT if row else 0.0)
    back = max(opening, ROW_BACK if row else 0.0)
    notes = [why, f"ข้อ 50: ผนังมีช่องเปิดห่างแนวเขต ≥ {opening:.2f} ม. (อาคาร{'สูงเกิน' if tall else 'สูงไม่เกิน'} 9 ม.) "
                  "— ผนังทึบห่าง ≥ 0.50 ม. หรือชิดเขตเมื่อเจ้าของที่ดินข้างเคียงยินยอมเป็นหนังสือ"]
    if row:
        notes.append(f"ข้อ 36: บ้านแถว ที่ว่างด้านหน้า ≥ {ROW_FRONT:.2f} ม. ด้านหลัง ≥ {ROW_BACK:.2f} ม.")
    water = None
    if water_w is not None or water_large:
        water, wwhy = water_setback(water_w or 0.0, water_large)
        notes.append(wwhy)
    notes += [f"ใช้ระยะร่นด้านถนน {front:.2f} ม. · ด้านข้าง {opening:.2f} ม. · ด้านหลัง {back:.2f} ม."
              + (f" · ด้านแหล่งน้ำ {water:.2f} ม." if water is not None else ""), LAW]
    return {"front": front, "side": opening, "back": back, "water": water, "notes": notes}


def _rect_corners(pts, road_edge, bbox, front, left):
    a, (ux, uy), (ix, iy) = road_frame(pts, road_edge)
    W, D = bbox[2] - bbox[0], bbox[3] - bbox[1]
    return [(a[0] + ux * (left + bx) + ix * (front + by), a[1] + uy * (left + bx) + iy * (front + by))
            for bx, by in ((0, 0), (W, 0), (W, D), (0, D))]


def clearances(pts, road_edge, bbox, front, left) -> tuple:
    """(inside the lot, the least distance to the road edge, the least distance to any other edge) of the
    building's rectangle placed at (front, left)."""
    rc = _rect_corners(pts, road_edge, bbox, front, left)
    n = len(pts)
    inside = all(_inside(p, pts) for p in rc)
    d_road, d_side = 1e9, 1e9
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        d = min(_seg_dist(p, a, b)[0] for p in rc)
        for j in range(4):                                     # a lot corner poking at the building's side
            d = min(d, _seg_dist(a, rc[j], rc[(j + 1) % 4])[0])
        if i == road_edge % n:
            d_road = min(d_road, d)
        else:
            d_side = min(d_side, d)
    return inside, d_road, d_side


def legal_place(pts, road_edge, bbox, front_min, side_min, step=0.25) -> dict:
    """The building placed nearest the road where every setback the law asks is met (owner, 2 Dec «เว้นระยะร่น
    ตามที่กฎหมายกำหนด»): the least front ≥ ``front_min`` at which some position along the road keeps ``side_min``
    from every other edge — the middle of those positions. {"front", "left", "ok", "side", "road"}; when no
    place passes, the place with the most side room and ``ok`` False."""
    n = len(pts)
    if n < 3:
        return {}
    a, (ux, uy), (ix, iy) = road_frame(pts, road_edge)
    us = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in pts]
    vs = [(p[0] - a[0]) * ix + (p[1] - a[1]) * iy for p in pts]
    W, D = bbox[2] - bbox[0], bbox[3] - bbox[1]
    lo_u, hi_u = min(us), max(us) - W
    best = None
    f = front_min
    while f + D <= max(vs) + 1e-6:
        good = []
        u = lo_u
        while u <= hi_u + 1e-9:
            ins, dr, ds = clearances(pts, road_edge, bbox, f, u)
            if ins:
                if dr >= front_min - 1e-6 and ds >= side_min - 1e-6:
                    good.append(u)
                if best is None or ds > best[2]:
                    best = (f, u, ds, dr)
            u += step
        if good:
            # the longest run of passing positions, its middle
            runs, cur = [], [good[0]]
            for x in good[1:]:
                if x - cur[-1] <= step + 1e-9:
                    cur.append(x)
                else:
                    runs.append(cur)
                    cur = [x]
            runs.append(cur)
            r = max(runs, key=len)
            mid = (r[0] + r[-1]) / 2
            _i, dr, ds = clearances(pts, road_edge, bbox, f, mid)
            return {"front": round(f, 2), "left": round(mid, 2), "ok": True, "side": ds, "road": dr}
        f += step
    if best is None:
        return {"front": front_min, "left": 0.0, "ok": False, "side": 0.0, "road": 0.0}
    return {"front": round(best[0], 2), "left": round(best[1], 2), "ok": False, "side": best[2], "road": best[3]}


def _turn_of(cols, own, mc, bc) -> float:
    """The building's turn in the model (° counter-clockwise): the columns' grid direction, then the quarter turn
    whose frame columns land nearest the model's; 0 when it stands as made."""
    C = S = 0.0
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            dx, dy = cols[j][0] - cols[i][0], cols[j][1] - cols[i][1]
            d = math.hypot(dx, dy)
            if d < 0.3:
                continue
            a = math.atan2(dy, dx) * 4.0
            C += math.cos(a) / d
            S += math.sin(a) / d
    base = math.degrees(math.atan2(S, C)) / 4.0 if (C or S) else 0.0
    best = None
    for k in range(4):
        th = base + 90.0 * k
        c_, s_ = math.cos(math.radians(th)), math.sin(math.radians(th))
        err = 0.0
        for x, y in own:
            dx, dy = x - bc[0], y - bc[1]
            q = (mc[0] + dx * c_ - dy * s_, mc[1] + dx * s_ + dy * c_)
            err += min((q[0] - a) ** 2 + (q[1] - b) ** 2 for a, b in cols)
        if best is None or err < best[0] - 1e-9:
            best = (err, th)
    th = best[1]
    # then fitted: each frame column to its nearest model column, the least-squares turn (2-D Procrustes), again
    for _ in range(8):
        c_, s_ = math.cos(math.radians(th)), math.sin(math.radians(th))
        num = den = 0.0
        for x, y in own:
            dx, dy = x - bc[0], y - bc[1]
            q = (mc[0] + dx * c_ - dy * s_, mc[1] + dx * s_ + dy * c_)
            a, b = min(cols, key=lambda p: (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2)
            ax, ay = a - mc[0], b - mc[1]
            num += dx * ay - dy * ax
            den += dx * ax + dy * ay
        new = math.degrees(math.atan2(num, den))
        if abs(((new - th + 180.0) % 360.0) - 180.0) < 1e-7:
            th = new
            break
        th = new
    th = ((th + 180.0) % 360.0) - 180.0
    return 0.0 if abs(th) < 1e-6 else th


def lot_from_model(groups, data) -> dict | None:
    """The lot as the model holds it (owner 30 Dec: «เมื่อนำอาคารมาวางในที่ดิน … ระยะร่นจากแนวเขตที่ดินทุกด้าน … ใช้ใน
    ผังบริเวณ»): the deed's pegs the survey tab put in the model (group ext «wanic_landdoc»: the pegs' E N, model
    (0, 0) = the first peg) and where the building stands on them — the mean of its columns in the model against
    the same columns in the building's own frame. A ``site_lot`` dict, or None when the model has no pegs or no
    building. The building is taken as not turned (its x axis east, as it is made); the road edge is the lot edge
    in front of the building (its lowest y), which the «กำหนดที่ดิน» dialog can change."""
    from core import wanic_building as B
    groups = list(groups or [])
    land = next(((g.ext or {}).get("wanic_landdoc") for g in groups if "wanic_landdoc" in (g.ext or {})), None)
    if not land or len(land.get("pegs") or []) < 3:
        return None
    pegs = [(str(p[0]), float(p[1]), float(p[2])) for p in land["pegs"]]
    o = land.get("origin") or [pegs[0][1], pegs[0][2]]
    cols = []
    for g in groups:
        x = (g.ext or {}).get(B.EXT_KEY) or {}
        if x.get("kind") == "column":
            try:
                vs = [(v.x(), v.y()) for f in g.mesh.faces for v in f.vertices]
            except Exception:                              # noqa: BLE001 — a piece without a mesh
                vs = []
            if vs:
                xs, ys = [p[0] for p in vs], [p[1] for p in vs]
                cols.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
    E = B.elements(data)
    own = [(float(c["x"]), float(c["y"])) for c in E["columns"]]
    if not cols or not own:
        return None
    mx, my = sum(p[0] for p in cols) / len(cols), sum(p[1] for p in cols) / len(cols)
    bx, by = sum(p[0] for p in own) / len(own), sum(p[1] for p in own) / len(own)
    # 3-D columns stand once per storey, the frame's once per storey too: the means compare like with like.
    # The building turned in the model (owner 30 Dec): its grid's direction from the columns' own lines (the angle
    # of every pair ×4, so 0/90/180/270 agree), the quarter turn by the best fit of the frame's columns on them
    rot = _turn_of(cols, own, (mx, my), (bx, by))
    c_, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    rbx, rby = bx * c_ - by * s_, bx * s_ + by * c_
    origin = (float(o[0]) + mx - rbx, float(o[1]) + my - rby)
    pts = [(e, n) for _nm, e, n in pegs]
    s = {"pts": pts, "origin": origin, "rot": rot}
    loc = [to_building(s, p) for p in pts]
    # the road: the longest lot edge in front of the building (its midpoint below the building's columns), else the
    # lowest edge
    y_front = min(float(c["y"]) for c in E["columns"])
    n_ = len(loc)
    mids = [((loc[i][1] + loc[(i + 1) % n_][1]) / 2, math.dist(loc[i], loc[(i + 1) % n_])) for i in range(n_)]
    front = [i for i in range(n_) if mids[i][0] < y_front]
    road = max(front, key=lambda i: mids[i][1]) if front else min(range(n_), key=lambda i: mids[i][0])
    return {"pts": [list(p) for p in pts], "names": [nm for nm, _e, _n in pegs], "origin": list(origin),
            "rot": rot, "road_edge": road, "road_w": 6.0, "road_name": "ถนนสาธารณะ", "from_model": True}
