"""แค็ตตาล็อกแบบบ้าน 1,600 หลัง + ห้องแถว 300 แบบ (2 / 3 / 4 ห้อง อย่างละ 100, owner 16 Dec) (owner, 15 Dec «สร้างตัวอย่างมา ทุกทรงอย่างละ 100 หลัง ทั้งทรง ปั้นหยา มินิมอล จั่ว
นอดิก เพิงหมาแหงน มะลิลา ทรงไทย จั่วซ้อน … ทั้ง 1 ชั้นและ 2 ชั้น … และไม่เข้าข่ายวิศวกรรมควบคุม»).

Eight roof families × (100 one-storey + 100 two-storey houses). Every plan is made by rule, the same for every
run (the code says which house it is: ``WANICNSURVEY-HIP-1-001`` … ``WANICNSURVEY-DOUBLE-2-100``):

* one storey — the side-hall house: the front porch, the living room, a dining room and the kitchen in one
  column, a 1.20 m hall, the bedrooms and the bathrooms in the other column (1–4 bedrooms, 1–2 bathrooms), left
  or right handed;
* two storeys — the stair beside the hall (the 2 × 3 m U stair of the 3.00 m storey) in two patterns: the
  front bedroom with the hall behind it (balcony, 3 bedrooms upstairs) or the full-depth hall (master bedroom,
  2 bedrooms upstairs).

Not งานวิศวกรรมควบคุม (กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 ข้อ ๑): at most 2 storeys, the storey 3.00 m
(under 4 m) and every room side at most 4.80 m (a room corner is a column, so no beam spans 5 m or more —
the hall's long sides have the room corners of both columns along them). ``wanic_calc_plans.control_work``
checks the built house the same way (the tests run it on houses of every family).
"""
from __future__ import annotations

import itertools
import random

#: family → (Thai name, the roofs of the family, the styles that suit it)
FAMILIES = {
    "hip": ("ปั้นหยา", ("hip",), ("classic", "tropical", "general", "colonial", "modern", "mediterranean")),
    "minimal": ("มินิมอล", ("mini1", "mini2", "mini3", "mini4"), ("modern", "woodshed", "muji", "colonial", "mint")),
    "gable": ("จั่ว", ("gable",), ("muji", "cottage", "mint", "modern", "general", "mediterranean")),
    "nordic": ("นอร์ดิก", ("nordic",), ("nordic", "cottage", "chapel", "mint", "nordic_dark")),
    "shed": ("เพิงหมาแหงน", ("shed",), ("modern", "woodshed", "muji", "general")),
    "manila": ("มะนิลา", ("manila",), ("tropical", "general", "classic", "colonial")),
    "thai": ("ทรงไทย", ("thai",), ("tropical", "classic", "general")),
    "double": ("จั่วซ้อน", ("double",), ("mint", "modern", "nordic", "cottage", "muji", "mediterranean")),
}
PER = 100                                   # houses per family per number of storeys
#: the smallest rooms of a house — กฎกระทรวงฉบับที่ 55 (พ.ศ. 2543) แก้ไขถึงฉบับที่ 68 (the owner's copy, 16 Dec):
#: ข้อ 20 ห้องนอนด้านแคบ ≥ 2.50 ม. พื้นที่ ≥ 8 ตร.ม.; ข้อ 21 ช่องทางเดินอาคารอยู่อาศัย ≥ 1.00 ม.; ข้อ 22 ระยะดิ่ง
#: (พื้นถึงพื้น) ห้องพักอาศัย/บ้านแถว/ครัว ≥ 2.60 ม., ระเบียง ≥ 2.20 ม., ห้องน้ำ ห้องส้วม (พื้นถึงเพดาน) ≥ 2.00 ม.;
#: ข้อ 3 บ้านแถวแต่ละคูหากว้าง (ศูนย์กลางเสา) ≥ 4.00 ม. ลึก 4–24 ม. พื้นที่ชั้นล่าง ≥ 24 ตร.ม.; ข้อ 4 ไม่เกิน 10 คูหา
#: ยาวไม่เกิน 40 ม. — and two design minimums not in that text (ห้องน้ำรวมส้วม ≥ 1.50 ตร.ม. กว้าง ≥ 0.90 ม.;
#: ช่องเปิดสู่ภายนอก ≥ 10 % ของพื้นที่ห้อง)
ROOM_LAW = {"bed_area": 8.0, "bed_side": 2.5, "bath_area": 1.5, "bath_side": 0.9, "living_clear": 2.6,
            "wet_clear": 2.0, "porch_clear": 2.2, "hall": 1.0, "row_front": 4.0, "row_depth": (4.0, 24.0),
            "row_ground": 24.0, "row_units": 10, "row_len": 40.0, "vent": 0.10}
MAX_SIDE = 4.80                             # the longest room side (beam span < 5 m)

HALL, LIVING, PORCH, STAIR = "โถงทางเดิน", "ห้องนั่งเล่น", "ระเบียง", "บันได"
BED, MASTER, BATH, KITCHEN, DINING, STORE, STUDY = ("ห้องนอน", "ห้องนอนใหญ่", "ห้องน้ำ", "ห้องครัว",
                                                     "ห้องรับประทานอาหาร", "ห้องเก็บของ", "ห้องทำงาน")


def _r(v):
    return round(float(v) + 1e-9, 2)


def _split(total, names, first=1.25, lines=(), y0=1.5):
    """Depths of the rooms of a column that fill ``total`` (the first one a little deeper, to 0.25 m), the
    walls moved onto the wall ``lines`` of the other column when one is within 0.75 m (a wall beside a wall:
    one column line, no short beam between two columns close together), or None."""
    w = [first] + [1.0] * (len(names) - 1)
    out = [round(total * k / sum(w) / 0.25) * 0.25 for k in w]
    out[-1] = total - sum(out[:-1])
    y, cuts = y0, []
    for v in out[:-1]:
        y += v
        near = [ln for ln in lines if abs(ln - y) <= 0.75 + 1e-9]
        cuts.append(min(near, key=lambda ln: abs(ln - y)) if near else y)
    ys = [y0] + cuts + [y0 + total]
    out = [_r(b - a) for a, b in zip(ys, ys[1:])]
    if any(v > MAX_SIDE + 1e-6 or v < 2.5 - 1e-6 for v in out):
        return None
    return out


def _mirror(floors):
    W = max(x + w for fl in floors for _n, x, _y, w, _d in fl)
    return [[(n, _r(W - x - w), y, w, d) for n, x, y, w, d in fl] for fl in floors]


# ---------------------------------------------------------------------------
# one storey: the side-hall house
# ---------------------------------------------------------------------------

def _one(a, b, beds, baths, deep, extra):
    """(floors, prefer) of the side-hall house, or None when a room would be too long or too small."""
    h = 1.2
    xp = a + h                                         # the private column
    rows = []                                          # (kind, depth) from the front
    bd = (4.0, 3.5, 3.0)[deep] if beds > 1 else 4.0
    rows.append((MASTER, 4.0 if deep == 0 else 3.5))
    rows.append(("bath", 2.0))
    for _k in range(min(beds, 3) - 1):
        rows.append((BED, bd))
    if beds == 1:
        rows.append((STUDY, 3.0))
    D = _r(sum(d for _k, d in rows))
    lines = list(itertools.accumulate(d for _k, d in rows))[:-1]
    pub = [LIVING] + ([DINING] if extra else []) + [KITCHEN] + ([BED] if beds == 4 else [])
    deps = _split(D - 1.5, pub, lines=lines)
    while deps is None and len(pub) < 5:
        pub.insert(-1 if beds == 4 else len(pub), STORE if DINING in pub else DINING)
        deps = _split(D - 1.5, pub, lines=lines)
    if deps is None:
        return None
    rooms = [(PORCH, 0.0, 0.0, a, 1.5)]
    y = 1.5
    for n, dd in zip(pub, deps):
        rooms.append((n, 0.0, _r(y), a, dd))
        y += dd
    rooms.append((HALL, a, 1.5, h, _r(D - 1.5)))
    y = 0.0
    prefer = {}
    for kind, dd in rows:
        if kind == "bath":
            if baths >= 2:
                rooms.append((BATH, _r(xp), _r(y), _r(b / 2), dd))
                rooms.append((BATH, _r(xp + b / 2), _r(y), _r(b - b / 2), dd))
                prefer[len(rooms) - 1] = MASTER        # the outer bathroom belongs to the master bedroom
            else:
                rooms.append((BATH, _r(xp), _r(y), 2.0, dd))
                rooms.append((STORE, _r(xp + 2.0), _r(y), _r(b - 2.0), dd))
        else:
            rooms.append((kind, _r(xp), _r(y), b, dd))
        y += dd
    return [rooms], prefer


def _small(a, b, beds, d):
    """The small house of the owner's pictures (15 Dec, 6 × 7 m, 2 bedrooms 1 bathroom, 37–56 ตร.ม.): no
    hall — the bedrooms and the bathroom in one column open off the living room and the kitchen in the
    other, the porch in front of the living room."""
    rows = [(BED if k else MASTER, d) for k in range(beds)] + [(BATH, 2.0)]
    D = _r(sum(dd for _n, dd in rows))
    lines = list(itertools.accumulate(dd for _n, dd in rows))[:-1]
    pub = [LIVING, KITCHEN] if D - 1.5 >= 5.0 - 1e-9 else [LIVING]
    deps = _split(D - 1.5, pub, lines=[ln for ln in lines if ln > 1.5], first=1.1)
    if deps is None:
        return None
    rooms, y = [], 0.0
    for n, dd in rows:
        rooms.append((n, 0.0, _r(y), b, dd))
        y += dd
    rooms.append((PORCH, b, 0.0, a, 1.5))
    y = 1.5
    for n, dd in zip(pub, deps):
        rooms.append((n, b, _r(y), a, dd))
        y += dd
    return [rooms], {}


def _one_storey_plans():
    out = []
    for a, b, beds, d, mir in itertools.product((3.0, 3.5, 4.0), (2.8, 3.0, 3.2), (1, 2), (3.0, 3.5),
                                                (False, True)):
        got = _small(a, b, beds, d)
        if got:
            out.append((_mirror(got[0]) if mir else got[0], got[1]))
    for a, b, beds, baths, deep, extra, mir in itertools.product(
            (3.5, 4.0, 4.5), (3.0, 3.5, 4.0), (1, 2, 3, 4), (1, 2), (0, 1, 2), (False, True), (False, True)):
        if beds == 1 and baths == 2 or beds >= 3 and baths == 1 or beds == 1 and deep:
            continue
        got = _one(a, b, beds, baths, deep, extra)
        if not got:
            continue
        floors, prefer = got
        out.append((_mirror(floors) if mir else floors, prefer))
    return out


# ---------------------------------------------------------------------------
# two storeys
# ---------------------------------------------------------------------------

def _two_a(a, c, f, s, outer):
    """The front bedroom with the hall and the stair behind it; upstairs the balcony, 3 bedrooms, 2 baths.
    The living room ends on the hall's back wall (one column line across the house); ``outer`` puts the
    stair on the outside wall and the bathroom beside the living room."""
    D = _r(f + 1.5 + 3.0 + s)
    xs, xb = (_r(a + c - 2.0), a) if outer else (a, _r(a + 2.0))
    g = [(PORCH, 0.0, 0.0, a, 1.5), (LIVING, 0.0, 1.5, a, f), (KITCHEN, 0.0, _r(f + 1.5), a, _r(D - f - 1.5)),
         (BED, a, 0.0, c, f), (HALL, a, f, c, 1.5), (STAIR, xs, _r(f + 1.5), 2.0, 3.0),
         (BATH, xb, _r(f + 1.5), _r(c - 2.0), 3.0)]
    prefer = {}
    if s:
        g.append((STORE, a, _r(f + 4.5), c, s))
        prefer[(0, len(g) - 1)] = KITCHEN
    # ห้องนอน ≥ 8 ตร.ม. ด้านแคบ ≥ 2.50 ม. (กฎกระทรวงฉบับที่ 55 ข้อ 20): a narrower bathroom when 1.50 m would leave less
    bw = 1.5 if (a - 1.5) * f >= ROOM_LAW["bed_area"] - 1e-6 else 1.25
    u = [(PORCH, 0.0, 0.0, a, 1.5), (BED, 0.0, 1.5, _r(a - bw), f), (BATH, _r(a - bw), 1.5, bw, _r(f - 1.5)),
         (BED, a, 0.0, c, f), (HALL, _r(a - bw), f, _r(c + bw), 1.5), (STAIR, xs, _r(f + 1.5), 2.0, 3.0),
         (BATH, xb, _r(f + 1.5), _r(c - 2.0), 3.0), (MASTER, 0.0, _r(f + 1.5), a, _r(D - f - 1.5))]
    if s:
        u.append((STORE, a, _r(f + 4.5), c, s))
        prefer[(1, len(u) - 1)] = MASTER
    return [g, u], prefer


def _two_b(a, D, L):
    """The full-depth hall beside the living room, the stair at the front of the other column; upstairs the
    master bedroom over the living room and 2 bedrooms."""
    c, h = 3.0, 1.2
    xr = _r(a + h)
    r1 = L                                      # here L is the ground-floor bedroom's depth
    L = 4.5                                     # the living room under the master bedroom (one wall line)
    if D - 4.0 - r1 < 2.0 - 1e-9:
        return None
    g = [(PORCH, 0.0, 0.0, a, 1.5), (LIVING, 0.0, 1.5, a, L), (DINING, 0.0, _r(1.5 + L), a, _r(D - 1.5 - L)),
         (HALL, a, 0.0, h, D), (STAIR, xr, 0.0, c, 2.0), (BATH, xr, 2.0, c, 2.0), (BED, xr, 4.0, c, r1),
         (KITCHEN, xr, _r(4.0 + r1), c, _r(D - 4.0 - r1))]
    M = 4.5
    rest = _r(D - 1.5 - M)
    bd = 2.0                                    # the upstairs bathroom; 1.50 m deep when the 2 bedrooms behind
    if c * (D - 4.0) / 2 < ROOM_LAW["bed_area"] - 1e-6:     # it would be under 8 ตร.ม. (กฎกระทรวงฉบับที่ 55 ข้อ 20)
        bd = 1.5
    y0 = _r(2.0 + bd)
    half = _r(round((D - y0) / 2 / 0.25) * 0.25)
    u = [(PORCH, 0.0, 0.0, a, 1.5), (MASTER, 0.0, 1.5, a, M), (BATH, 0.0, _r(1.5 + M), _r(a / 2), rest),
         (STORE, _r(a / 2), _r(1.5 + M), _r(a - a / 2), rest), (HALL, a, 0.0, h, D), (STAIR, xr, 0.0, c, 2.0),
         (BATH, xr, 2.0, c, bd), (BED, xr, y0, c, half), (BED, xr, _r(y0 + half), c, _r(D - y0 - half))]
    if any(max(w, d) > MAX_SIDE + 1e-6 for fl in (g, u) for n, _x, _y, w, d in fl if n != HALL):
        return None
    return [g, u], {(1, 2): MASTER}


def _two_storey_plans():
    out = []
    for a, c, f, s, k, mir in itertools.product((4.0, 4.5), (3.5, 4.0), (3.0, 3.5, 4.0), (0.0, 1.5),
                                                (False, True), (False, True)):
        got = _two_a(a, c, f, s, k)
        if got:
            out.append((_mirror(got[0]) if mir else got[0], got[1]))
    for a, D, L, mir in itertools.product((3.5, 4.0, 4.5), (9.0, 10.0), (3.0, 3.5), (False, True)):
        got = _two_b(a, D, L)
        if got:
            out.append((_mirror(got[0]) if mir else got[0], got[1]))
    return out


# ---------------------------------------------------------------------------
# the catalogue
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# ห้องแถว 2 / 3 / 4 ห้อง (owner 16 Dec «เพิ่มห้องแถว 2 ห้อง 3 ห้อง 4 ห้อง หลังคาหลายๆ ทรง อย่าง 100 แบบ»)
# ---------------------------------------------------------------------------

#: row family → (Thai name, units)
ROW_FAMILIES = {"row2": ("ห้องแถว 2 ห้อง", 2), "row3": ("ห้องแถว 3 ห้อง", 3), "row4": ("ห้องแถว 4 ห้อง", 4)}
#: the roofs a row takes in turn — every roof of the program
ROW_ROOFS = ("hip", "gable", "mini1", "shed", "manila", "double", "nordic", "mini2", "thai", "mini3", "mini4")
ROW_STYLES = ("modern", "muji", "tropical", "classic", "general", "colonial", "cottage", "mint", "mediterranean",
              "nordic")
ROW_PER = {1: 60, 2: 40}                         # 100 rows of each number of units
ROW_UNIT_MAX = 8.5                               # a unit at most 8.50 m wide (the frontage of a ห้องแถว)


def _row(floors, units):
    """(floors, unit_of) — ``units`` copies of one unit plan side by side, every other one mirrored (the
    owner's picture: the living rooms back to back, the bedrooms at the ends), one party wall between two
    units; ``unit_of[k][i]`` the unit of room i of floor k."""
    W = max(x + w for fl in floors for _n, x, _y, w, _d in fl)
    mir = _mirror(floors)
    out = [[] for _ in floors]
    unit_of = [[] for _ in floors]
    for u in range(units):
        src = mir if u % 2 == 0 else floors
        for k, fl in enumerate(src):
            for n, x, y, w, d in fl:
                out[k].append((n, _r(x + u * W), y, w, d))
                unit_of[k].append(u)
    return out, unit_of


def _row_lit(floors) -> bool:
    """Every room people live in of a row unit reaches the front or the back of the unit (a window there) or
    opens onto the porch — the side walls are party walls between units, no window there (ช่องเปิด ≥ 10 %
    of the room)."""
    from core import wanic_house_gallery as G
    for fl in floors:
        rooms = [{"name": n, "x": x, "y": y, "w": w, "d": d} for n, x, y, w, d in fl]
        for r in rooms:
            if not r["name"].startswith(G._LIVED):
                continue
            fb = [e for e in G._free(r, rooms) if e[4] in ("front", "back") and e[3] - e[2] >= 1.6 - 1e-6]
            porch = [q for q in rooms if q["name"] == PORCH and (G.shared(r, q) or (0, 0, 0, 0))[3] -
                     (G.shared(r, q) or (0, 0, 0, 0))[2] >= 1.2 - 1e-6]
            if not fb and not porch:
                return False
    return True


def _row_entries(fam, tname, units, plans):
    from core import wanic_house_gallery as G
    out = {}
    for n in (1, 2):
        ok = [p for p in plans[n] if max(x + w for _n, x, _y, w, _d in p[0][0]) <= ROW_UNIT_MAX + 1e-6
              and _row_lit(p[0])]
        rng = random.Random(f"wanic-{fam}-{n}")
        order = list(range(len(ok)))
        rng.shuffle(order)
        for k in range(ROW_PER[n]):
            unit, prefer = ok[order[k % len(order)]]
            floors, unit_of = _row(unit, units)
            code = f"WANICNSURVEY-{fam.upper()}-{n}-{k + 1:03d}"
            e = dict(floors=floors, prefer=prefer, units=units, unit_of=unit_of,
                     style=ROW_STYLES[(k * 7 + units) % len(ROW_STYLES)],
                     roof=ROW_ROOFS[(k + units) % len(ROW_ROOFS)], family=fam, storeys=n, carport="")
            sm = G.summary_of(e)
            e["name"] = (f"{tname} {'ชั้นเดียว' if n == 1 else '2 ชั้น'} · ห้องละ {sm['bed'] // units} นอน "
                         f"{sm['bath'] // units} น้ำ · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
            out[code] = e
    return out


_CACHE = {}


def catalog() -> dict:
    """{code: entry} of all 1,600 houses; entry = name, floors, prefer, style, roof, family, storeys."""
    if _CACHE:
        return _CACHE
    from core import wanic_house_gallery as G
    plans = {1: _one_storey_plans(), 2: _two_storey_plans()}
    for fam, (tname, roofs, styles) in FAMILIES.items():
        for n in (1, 2):
            rng = random.Random(f"wanic-{fam}-{n}")
            pairs = [(i, st) for i in range(len(plans[n])) for st in styles]
            rng.shuffle(pairs)
            seen_plans = set()
            pick = []
            for i, st in pairs:                 # every plan once before any plan twice
                if i not in seen_plans:
                    seen_plans.add(i)
                    pick.append((i, st))
                if len(pick) == PER:
                    break
            for i, st in pairs:
                if len(pick) == PER:
                    break
                if (i, st) not in pick:
                    pick.append((i, st))
            for k, (i, st) in enumerate(pick):
                floors, prefer = plans[n][i]
                code = f"WANICNSURVEY-{fam.upper()}-{n}-{k + 1:03d}"
                roof = roofs[k % len(roofs)]
                # a car port beside one house in three (the owner's pictures: «1 ที่จอดรถ», «2 จอดรถ»)
                car = "2" if k % 7 == 3 else "1" if k % 3 == 1 else ""
                e = dict(floors=floors, prefer=prefer, style=st, roof=roof, family=fam, storeys=n, carport=car)
                sm = G.summary_of(e)
                e["name"] = (f"{tname} {'ชั้นเดียว' if n == 1 else '2 ชั้น'} {sm['bed']} ห้องนอน {sm['bath']} ห้องน้ำ"
                             + (f" จอดรถ {car} คัน" if car else "")
                             + f" · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
                _CACHE[code] = e
    for fam, (tname, units) in ROW_FAMILIES.items():
        _CACHE.update(_row_entries(fam, tname, units, plans))
    return _CACHE


def codes(family=None, storeys=None) -> list:
    return [c for c, e in catalog().items()
            if (family is None or e["family"] == family) and (storeys is None or e["storeys"] == storeys)]


def is_row(code) -> bool:
    return bool((catalog().get(code or "") or {}).get("units"))


def kind_of(code) -> str:
    """"house" or the row family ("row2" …) of a catalogue code (the panel's «ประเภท»)."""
    e = catalog().get(code or "") or {}
    return e["family"] if e.get("units") else "house"


def family_of(code=None, roof=None) -> str:
    """The roof family of a catalogue house, else of a roof (mini1–mini4 → minimal)."""
    e = catalog().get(code or "")
    if e:
        return e["family"]
    for fam, (_t, roofs, _s) in FAMILIES.items():
        if roof in roofs:
            return fam
    return "hip"
