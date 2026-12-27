"""แค็ตตาล็อกแบบบ้าน 1,600 หลัง + บ้านแถว 300 แบบ (2 / 3 / 4 คูหา อย่างละ 100, owner 16 Dec) + พูลวิลล่า 500 หลัง
(2–6 ห้องนอน อย่างละ 100, owner 16 Dec) (owner, 15 Dec «สร้างตัวอย่างมา ทุกทรงอย่างละ 100 หลัง ทั้งทรง ปั้นหยา มินิมอล จั่ว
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
# บ้านแถว 2 / 3 / 4 คูหา (owner 16 Dec «เพิ่มห้องแถว 2 ห้อง 3 ห้อง 4 ห้อง หลังคาหลายๆ ทรง อย่าง 100 แบบ»,
# then «เปลี่ยนเป็นบ้านแถว»: a row of homes with front and back yards, กฎกระทรวงฉบับที่ 55 ข้อ 1, 3, 36)
# ---------------------------------------------------------------------------

#: row family → (Thai name, units)
ROW_FAMILIES = {"row2": ("บ้านแถว 2 คูหา", 2), "row3": ("บ้านแถว 3 คูหา", 3), "row4": ("บ้านแถว 4 คูหา", 4)}
#: the roofs a row takes in turn — every roof of the program
ROW_ROOFS = ("hip", "gable", "mini1", "shed", "manila", "double", "nordic", "mini2", "thai", "mini3", "mini4")
ROW_STYLES = ("modern", "muji", "tropical", "classic", "general", "colonial", "cottage", "mint", "mediterranean",
              "nordic")
ROW_PER = {1: 60, 2: 40}                         # 100 rows of each number of units
ROW_UNIT_MAX = 8.5                               # a unit at most 8.50 m wide (the frontage of a บ้านแถว)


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
            e["name"] = (f"{tname} {'ชั้นเดียว' if n == 1 else '2 ชั้น'} · คูหาละ {sm['bed'] // units} นอน "
                         f"{sm['bath'] // units} น้ำ · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
            out[code] = e
    return out


# ---------------------------------------------------------------------------
# พูลวิลล่า 2 / 3 / 4 / 5 / 6 ห้องนอน (owner 16 Dec «เพิ่มเติมบ้าน พูลวิลล่า 2 ห้องนอน … 6 ห้องนอน ไม่เกิน 2 ชั้น
# มาอย่างละ 100 หลัง หลังคา หลายๆ ทรง มีสระว่ายน้ำ มีอุปกรณ์ในสระว่ายน้ำ»)
# ---------------------------------------------------------------------------

#: pool villa family → (Thai name, bedrooms)
POOL_FAMILIES = {f"pool{n}": (f"พูลวิลล่า {n} ห้องนอน", n) for n in (2, 3, 4, 5, 6)}
#: one-storey / two-storey villas of each family (a big villa mostly upstairs)
POOL_PER = {2: {1: 70, 2: 30}, 3: {1: 70, 2: 30}, 4: {1: 50, 2: 50}, 5: {1: 30, 2: 70}, 6: {1: 30, 2: 70}}
POOL_ROOFS = ("mini1", "hip", "gable", "mini2", "shed", "nordic", "manila", "mini3", "double", "thai", "mini4")
POOL_STYLES = ("modern", "tropical", "muji", "mediterranean", "colonial", "woodshed", "mint", "nordic", "classic",
               "cottage", "nordic_dark")
#: the room widths (base, most) along the bar of the villa
_VW = {LIVING: (4.0, 4.75), DINING: (3.5, 4.75), KITCHEN: (3.0, 4.0), MASTER: (4.0, 4.75), BED: (3.0, 4.75),
       BATH: (2.0, 3.0), STAIR: (2.0, 2.0), STORE: (1.5, 3.0), STUDY: (3.0, 4.5)}


def _villa_rows(beds, storeys, lw, bw, v=0, rot=0):
    """The rooms of every row of every floor, by name and width: [[front, back] per floor]."""
    W = dict((k, v[0]) for k, v in _VW.items())
    W[LIVING], W[BED] = lw, bw
    commons = 1 if beds <= 3 else 2

    def add_beds(front, back, n):
        for _k in range(n):
            (front if sum(w for _n, w in front) <= sum(w for _n, w in back) else back).append([BED, W[BED]])
    if storeys == 1:
        front = [[LIVING, W[LIVING]], [MASTER, W[MASTER]], [BATH, W[BATH]]]
        back = [[DINING, W[DINING]], [KITCHEN, W[KITCHEN]]] + [[BATH, W[BATH]] for _k in range(commons)]
        if v:                                          # the master's bathroom first, the kitchen first
            front[1], front[2] = front[2], front[1]
            back[0], back[1] = back[1], back[0]
        add_beds(front, back, beds - 1)
        return [[front, back]]
    down = 0 if beds <= 3 else 1 if beds <= 5 else 2
    gf = [[LIVING, W[LIVING]]]
    gb = [[DINING, W[DINING]], [KITCHEN, W[KITCHEN]], [BATH, W[BATH]]]
    add_beds(gf, gb, down)
    gb.append([STAIR, W[STAIR]])
    if v:
        gb[0], gb[1] = gb[1], gb[0]
    uf = [[MASTER, W[MASTER]], [BATH, W[BATH]]] if not v else [[BED, W[BED]], [BATH, W[BATH]], [MASTER, W[MASTER]]]
    ub = [[BATH, W[BATH]]]
    add_beds(uf, ub, beds - 1 - down - (1 if v else 0))
    if commons > 1:
        ub.append([BATH, W[BATH]])
    if rot:                                            # the upstairs rooms in another order (their walls on
        k_ = rot % len(uf)                             # the ground floor's: one column line)
        uf = uf[k_:] + uf[:k_]
        k_ = rot % len(ub)
        ub = ub[k_:] + ub[:k_]
    ub.append([STAIR, W[STAIR]])
    return [[gf, gb], [uf, ub]]


def _fill_row(row, L, k_room):
    """Widen the rooms of a row (not the stair) to the length L, a study or a store first when the row is
    far short; False when it cannot be done."""
    short = _r(L - sum(w for _n, w in row))
    fillers = (STUDY, STORE) if k_room == 0 else (STORE, STUDY)
    for f in fillers:
        lo, hi = _VW[f]
        room = sum(_VW[n][1] - w for n, w in row)
        if short > room + 1e-6 and short >= lo - 1e-6:
            at = len(row) - 1 if row[-1][0] == STAIR else len(row)
            row.insert(at, [f, lo])
            short = _r(short - lo)
    while short > 1e-6:
        grew = False
        for it in sorted(row, key=lambda it: it[1] - _VW[it[0]][0]):
            if short <= 1e-6:
                break
            if it[1] + 0.25 <= _VW[it[0]][1] + 1e-6:
                step = min(0.25, short)
                it[1] = _r(it[1] + step)
                short = _r(short - step)
                grew = True
        if not grew:
            return False
    return True


def _snap(cuts, ref, row):
    """Move the walls of a row onto the walls ``ref`` of another row within 0.75 m (one column line), the
    rooms either side still inside their sizes."""
    xs = [0.0] + list(itertools.accumulate(w for _n, w in row))
    for i in range(1, len(xs) - 1):
        near = [c for c in ref if abs(c - xs[i]) <= 0.75 + 1e-9]
        if not near:
            continue
        c = min(near, key=lambda v: abs(v - xs[i]))
        a, b = _r(c - xs[i - 1]), _r(xs[i + 1] - c)
        (na, _wa), (nb, _wb) = row[i - 1], row[i]
        if na == STAIR or nb == STAIR:
            continue
        if _VW[na][0] - 1e-6 <= a <= _VW[na][1] + 1e-6 and _VW[nb][0] - 1e-6 <= b <= _VW[nb][1] + 1e-6:
            xs[i] = c
            row[i - 1][1], row[i][1] = a, b
    return xs


def _villa(beds, storeys, lw, bw, F, K, v=0, rot=0):
    """(floors, prefer, pool) of a pool villa: the long bar of the owner's pictures — the porch in front of
    the living room, the rooms of the front row, a 1.20 m hall the whole length, the rooms of the back row
    (dining room, kitchen, bathrooms, the stair at the end) opening onto the pool deck behind; or None."""
    rows = [[[list(it) for it in r] for r in fl] for fl in _villa_rows(beds, storeys, lw, bw, v, rot)]
    L = _r(max(sum(w for _n, w in r) for fl in rows for r in fl))
    for k, fl in enumerate(rows):
        for r in fl:
            if not _fill_row(r, L, k):
                return None
    # one column line: the back row's walls on the front row's, the upper floor's on the ground floor's
    ref_f = _snap(None, [], rows[0][0])
    _snap(None, ref_f, rows[0][1])
    for fl in rows[1:]:
        for j in (0, 1):
            ref = [0.0] + list(itertools.accumulate(w for _n, w in rows[0][j]))
            _snap(None, ref, fl[j])
    h = 1.2
    y_f, y_h, y_b = 1.5, _r(1.5 + F), _r(1.5 + F + h)
    floors, prefer = [], {}
    for k, (front, back) in enumerate(rows):
        g = []
        x = 0.0
        for n, w in front:
            g.append((n, _r(x), y_f, _r(w), F))
            if n == BATH:
                prefer[(k, len(g) - 1)] = MASTER       # the bathroom beside the master bedroom is its own
            x += w
        lw_ = rows[0][0][0][1]                         # the balcony over the porch, as wide as it
        g.insert(0, (PORCH, 0.0, 0.0, _r(lw_), 1.5))
        prefer = {(kk, i + 1 if kk == k else i): v for (kk, i), v in prefer.items()}
        g.append((HALL, 0.0, y_h, L, h))
        x = 0.0
        for n, w in back:
            g.append((n, _r(x), y_b, _r(w), K))
            x += w
        floors.append(g)
    if any(max(w, d) > MAX_SIDE + 1e-6 for fl in floors for n, _x, _y, w, d in fl if n != HALL):
        return None
    if any(sum(1 for r in fl if r[0] == STAIR) != (1 if storeys == 2 else 0) for fl in floors):
        return None
    if storeys == 2:
        if not rows[1][0][0][0].startswith(BED) or rows[1][0][0][1] < 1.5:
            return None                                # the balcony opens from a bedroom
        st = [[r for r in fl if r[0] == STAIR][0] for fl in floors]
        if abs(st[0][1] - st[1][1]) > 1e-6:
            return None
    return floors, prefer


#: the pools a villa takes in turn: (length, width, depth) m — the owner's picture 5.80 × 4.00, kept well
#: under 100 ลบ.ม. (กฎกระทรวงฉบับที่ 55 ข้อ 51: no ระยะร่น for the pool itself)
POOL_SIZES = ((5.0, 2.5, 1.20), (6.0, 3.0, 1.35), (7.0, 3.0, 1.40), (8.0, 3.5, 1.40), (10.0, 4.0, 1.50),
              (12.0, 4.0, 1.50))


def _pool_entries(plans):
    from core import wanic_house_gallery as G
    out = {}
    for fam, (tname, beds) in POOL_FAMILIES.items():
        for n in (1, 2):
            ok = plans[(beds, n)]
            rng = random.Random(f"wanic-{fam}-{n}")
            order = list(range(len(ok)))
            rng.shuffle(order)
            for k in range(POOL_PER[beds][n]):
                floors, prefer = ok[order[k % len(order)]]
                if k >= len(ok):
                    floors = _mirror(floors)
                W = max(x + w for _n, x, _y, w, _d in floors[0])
                # the pool grows with the house: 2 bedrooms 5–6 m … 6 bedrooms 10–12 m, as long as the house allows
                want = POOL_SIZES[beds - 2:beds]
                sizes = [p for p in want if p[0] <= W - 1.0 + 1e-6] or \
                    [p for p in POOL_SIZES if p[0] <= W - 1.0 + 1e-6][-1:] or POOL_SIZES[:1]
                pl, pw, pd = sizes[k % len(sizes)]
                code = f"WANICNSURVEY-{fam.upper()}-{n}-{k + 1:03d}"
                e = dict(floors=floors, prefer=prefer, style=POOL_STYLES[(k * 5 + beds) % len(POOL_STYLES)],
                         roof=POOL_ROOFS[(k * 3 + beds + n) % len(POOL_ROOFS)], family=fam, storeys=n,
                         carport="2" if k % 4 == 1 else "1" if k % 4 == 3 else "",
                         pool={"w": pl, "d": pw, "depth": pd})
                sm = G.summary_of(e)
                e["name"] = (f"{tname} {'ชั้นเดียว' if n == 1 else '2 ชั้น'} {sm['bath']} ห้องน้ำ · สระ {pl:.1f} × {pw:.1f} ม."
                             + (f" จอดรถ {e['carport']} คัน" if e["carport"] else "")
                             + f" · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
                out[code] = e
    return out


#: พูลวิลล่าตัวยู (owner 27 Dec, the picture «เพิ่มบ้านพูลวิลล่า 2 ห้องนอน ถึง 8 ห้องนอน มีสระว่ายน้ำตามรูป อย่างละหลัง»):
#: one house for each number of bedrooms, its own menu item
UPOOL_FAMILIES = {"upool": ("พูลวิลล่าตัวยู สระกลางบ้าน 2–8 ห้องนอน", 0)}
UPOOL_BEDS = (2, 3, 4, 5, 6, 7, 8)
_UW, _UH = 3.3, 1.2                 # a wing: its rooms 3.30 m wide, the hall 1.20 m on the courtyard side
_UBED, _UBATH, _UBAR = 3.5, 2.0, 4.5


def _uvilla(beds):
    """(floors, prefer, pool, court) of a U villa: two wings of bedrooms reaching to the front, the bar of the
    living room, the dining room and the kitchen across the back, the pool on its deck in the courtyard
    between the wings (as the picture). A bathroom after every second bedroom of a wing."""
    left, right = (beds + 1) // 2, beds // 2

    def wing(k):
        seq = []
        for i in range(k):
            seq.append(MASTER if (i == 0 and not seq and k == left) else BED)
            if i % 2 == 1 or i == k - 1:
                seq.append(BATH)
        return seq
    wl, wr = wing(left), wing(right)
    depth = lambda seq: sum(_UBED if n != BATH else _UBATH for n in seq)
    Lw = _r(max(depth(wl), depth(wr), 7.0))
    # the pool grows with the house, the courtyard its width plus the deck both sides
    pw = min(3.0 + 0.5 * (beds - 2), 5.0)
    pl = min(_r(Lw - 2 * 1.5), 12.0)
    C = _r(pw + 2 * 1.8)
    W = _r(2 * (_UW + _UH) + C)
    g = []
    for side, seq in ((0, wl), (1, wr)):
        xr = 0.0 if side == 0 else _r(W - _UW)
        xh = _UW if side == 0 else _r(W - _UW - _UH)
        y, cuts = 0.0, [0.0]
        for n in seq:
            d = _UBED if n != BATH else _UBATH
            g.append((n, xr, _r(y), _UW, d))
            y += d
            cuts.append(_r(y))
        while y < Lw - 1e-6:                           # the shorter wing: store rooms to the bar (≤ 4.80 m each)
            d = min(Lw - y, MAX_SIDE)
            if 0 < Lw - y - d < 1.5:
                d = (Lw - y) / 2
            g.append((STORE, xr, _r(y), _UW, _r(d)))
            y += _r(d)
            cuts.append(_r(y))
        # the corridor in lengths as the rooms beside it (27 Dec: one 18 m corridor left the courtyard wall
        # without a column between its ends — every column of the house grew to 75 cm and still failed)
        cuts[-1] = Lw
        for a_, b_ in zip(cuts, cuts[1:]):
            if b_ - a_ > 1e-6:
                g.append((HALL, xh, a_, _UH, _r(b_ - a_)))
    # the bar: the kitchen behind the left wing, the living room (in pieces under 4.80 m) and the dining room
    xs = [0.0, _r(_UW + _UH)]
    mid = W - 2 * (_UW + _UH)
    n_ = max(int(-(-mid // MAX_SIDE)), 1)
    for k in range(n_):
        xs.append(_r(_UW + _UH + mid * (k + 1) / n_))
    xs.append(W)
    names = [KITCHEN] + [LIVING] * n_ + [DINING]
    for nm, a, b_ in zip(names, xs, xs[1:]):
        g.append((nm, a, Lw, _r(b_ - a), _UBAR))
    court = (_r(_UW + _UH), 0.0, _r(W - _UW - _UH), Lw)
    return [g], {}, {"w": pw, "d": pl, "depth": 1.40 if beds < 6 else 1.50, "court": list(court)}


def _upool_entries():
    from core import wanic_house_gallery as G
    out = {}
    for beds in UPOOL_BEDS:
        floors, prefer, pool = _uvilla(beds)
        code = f"WANICNSURVEY-UPOOL-1-{beds:03d}"
        e = dict(floors=floors, prefer=prefer, style="upool", roof="hip", family="upool", storeys=1,
                 carport="2", pool=pool)
        sm = G.summary_of(e)
        e["name"] = (f"พูลวิลล่าตัวยู {beds} ห้องนอน ชั้นเดียว {sm['bath']} ห้องน้ำ · สระกลางบ้าน "
                     f"{pool['w']:.1f} × {pool['d']:.1f} ม. จอดรถ 2 คัน · {sm['W']:.2f} × {sm['D']:.2f} ม. · "
                     f"{sm['area']:.0f} ตร.ม.")
        out[code] = e
    return out


def _villa_cols_apart(floors, gap=1.0) -> bool:
    """The upper floor's walls on the ground floor's walls of the same row, or at least ``gap`` from them
    (the columns go down to the ground): no two columns so close that their footings run into one combined
    footing too wide to design (16 Dec: 9 two-storey villas had a CF 8 m wide)."""
    if len(floors) < 2:
        return True
    for y in sorted({_y for n, _x, _y, _w, _d in floors[0] if n not in (PORCH, HALL)}):
        xs = sorted({_r(v) for fl in floors for n, x, yy, w, _d in fl if n not in (PORCH, HALL) and abs(yy - y) < 1e-6
                     for v in (x, x + w)})
        if any(b - a < gap - 1e-6 for a, b in zip(xs, xs[1:])):
            return False
    return True


def _villa_plans():
    """{(beds, storeys): [(floors, prefer)]} every villa plan that meets the room law."""
    from core import wanic_house_gallery as G
    out = {}
    for beds in (2, 3, 4, 5, 6):
        for n in (1, 2):
            got, seen = [], set()
            for lw, bw, F, K, w_, rot in itertools.product((4.0, 4.5), (3.0, 3.5, 4.0), (3.5, 4.0, 4.5),
                                                           (3.0, 3.5, 4.0), (0, 1), (0, 1, 2, 3) if n == 2 else (0,)):
                v = _villa(beds, n, lw, bw, F, K, w_, rot)
                if not v or not _villa_cols_apart(v[0]):
                    continue
                key = repr(v[0])
                if key in seen:
                    continue
                e = dict(floors=v[0], prefer=v[1], style="modern", roof="hip", family="pool", storeys=n,
                         carport="", name="")
                if G.room_law(G.house_data(e)):
                    continue
                seen.add(key)
                got.append(v)
            out[(beds, n)] = got
    return out


# ---------------------------------------------------------------------------
# มินิมอลขาว-ไม้ 1 / 2 / 3 / 4 / 5 ห้องนอน (owner 17 Dec, the pictures of the white house with wood-look walls:
# «เพิ่มมินิมอลเข้าไปอีก อย่างละ 50 หลัง 1 -5 ห้องนอน» · «สีให้โดดเด่น ด้วยครับ เวลาสร้างในโมเดล»)
# ---------------------------------------------------------------------------

#: family → (Thai name, bedrooms)
WOOD_FAMILIES = {f"wood{n}": (f"มินิมอลขาว-ไม้ {n} ห้องนอน", n) for n in (1, 2, 3, 4, 5)}
WOOD_PER = 50
#: the roofs of the pictures (a gable of charcoal tiles, a lower gable in front) in turn
WOOD_ROOFS = ("gable", "double", "gable", "manila")


def _wood_entries(plans, villas):
    from core import wanic_minimal as MN
    from core import wanic_house_gallery as G
    out = {}
    for fam, (tname, beds) in WOOD_FAMILIES.items():
        ok = [p for p in plans[1] if G.summary_of(dict(floors=p[0], prefer=p[1]))["bed"] == beds]
        if beds >= 5 or len(ok) < 10:
            ok += [p for p in villas.get((beds, 1), [])]
        rng = random.Random(f"wanic-{fam}-1")
        order = list(range(len(ok)))
        rng.shuffle(order)
        for k in range(WOOD_PER):
            floors, prefer = ok[order[k % len(order)]]
            if k >= len(ok):
                floors = _mirror(floors)
            code = f"WANICNSURVEY-{fam.upper()}-1-{k + 1:03d}"
            car = "2" if k % 7 == 3 else "1" if k % 3 == 1 else ""
            e = dict(floors=floors, prefer=prefer, style="whitewood", roof=WOOD_ROOFS[k % len(WOOD_ROOFS)],
                     family=fam, storeys=1, carport=car, facade=MN.FACADE_KITS[k % len(MN.FACADE_KITS)])
            sm = G.summary_of(e)
            e["name"] = (f"{tname} ชั้นเดียว {sm['bath']} ห้องน้ำ · ไม้{MN.KITS[e['facade']]['wood'][0]}"
                         + (f" จอดรถ {car} คัน" if car else "")
                         + f" · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
            out[code] = e
    return out


# ---------------------------------------------------------------------------
# the sets of 20–21 Dec (the owner's pictures):
#  58 «เพิ่มบ้าน 1 ห้องนอน 2 ห้องนอน 3 ห้องนอน อย่างละ 15 หลัง» — grey-white minimal (AP style)
#  59 «เพิ่มบ้านทรงนี้เข้าไป 1 ถึง 3 ห้องนอน แบบตัวแอล และตัว i อย่างละ 15 แบบ» — the dark lean-to cabin
#  60 «เอาบ้านทรางนี้เพิ่ม อย่างละ 10 หลัง 1 ถึง 3 ห้องนอน» — the white gable T16A
# ---------------------------------------------------------------------------

#: family → (Thai name, bedrooms, houses, style, roofs in turn, facade kit, plan shape "L" / "I" / None)
SET_FAMILIES = {}
for _n in (1, 2, 3):
    SET_FAMILIES[f"grey{_n}"] = (f"มินิมอลเทา-ขาว {_n} ห้องนอน", _n, 15, "greywhite",
                                 ("mini1", "hip", "mini4", "mini2"), None, None)
for _n in (1, 2, 3):
    for _sh, _t in (("L", "ตัวแอล"), ("I", "ตัวไอ")):
        SET_FAMILIES[f"cabin{_n}{_sh.lower()}"] = (f"เพิงหมาแหงนเทาเข้ม {_n} ห้องนอน {_t}", _n, 15, "darkcabin",
                                                  ("shed",), None, _sh)
for _n in (1, 2, 3):
    SET_FAMILIES[f"arch{_n}"] = (f"บ้านจั่วขาวหน้าต่างโค้ง {_n} ห้องนอน", _n, 10, "t16", ("double", "gable"), "T16", None)

# the sets of 27 Dec (the owner's pictures «เพิ่มบ้านทรงนี้ 1 ถึง 4 ห้องนอน … แยกเมนู» · «ทรงนี้ด้วย»)
for _n in (1, 2, 3, 4):
    SET_FAMILIES[f"gwood{_n}"] = (f"บ้านจั่วซ้อนขาว-ไม้ระแนง {_n} ห้องนอน", _n, 15, "gwood", ("double",), "GW", "L")
for _n in (1, 2, 3, 4):
    SET_FAMILIES[f"mwood{_n}"] = (f"มินิมอลต่างระดับขาว-ไม้ฝา {_n} ห้องนอน", _n, 15, "mwood", ("mini4",), "MW", "L")
for _n in (1, 2, 3, 4):
    SET_FAMILIES[f"swood{_n}"] = (f"หมาแหงนตลอดแนวขาว-ไม้ฝา {_n} ห้องนอน", _n, 15, "swood", ("shed",), "SW", "L")
#: the first plan of a set (the plan of its picture): the porch on the front left, the bedroom under the low
#: gable on the front right (6.50 × 7.50 ม. · 2 ห้องนอน 1 ห้องน้ำ)
SET_PLANS = {
    "gwood2": [([[("ระเบียง", 0.0, 0.0, 3.0, 1.5), ("ห้องนั่งเล่น", 0.0, 1.5, 3.0, 3.0), ("ห้องครัว", 0.0, 4.5, 3.0, 3.0),
                  ("ห้องนอนใหญ่", 3.0, 0.0, 3.5, 3.0), ("โถงทางเดิน", 3.0, 3.0, 1.5, 1.5), ("ห้องน้ำ", 4.5, 3.0, 2.0, 1.5),
                  ("ห้องนอน", 3.0, 4.5, 3.5, 3.0)]], {})],
}
# 1, 3 and 4 bedrooms (owner 27 Dec «ทำงานที่ยังไม่ได้ทำให้เสร็จ»): the picture's plan grown or shrunk the same
# way — the porch and the living room on the left, the master bedroom on the front under the low gable, the
# bathroom off the hall behind it, the other bedrooms to the right and at the back
SET_PLANS["gwood1"] = [([[("ระเบียง", 0.0, 0.0, 3.0, 1.5), ("ห้องนั่งเล่น", 0.0, 1.5, 3.0, 3.0), ("ห้องครัว", 0.0, 4.5, 3.0, 2.5),
                          ("ห้องนอนใหญ่", 3.0, 0.0, 3.5, 3.0), ("โถงทางเดิน", 3.0, 3.0, 1.5, 1.5), ("ห้องน้ำ", 4.5, 3.0, 2.0, 1.5),
                          ("ห้องรับประทานอาหาร", 3.0, 4.5, 3.5, 2.5)]], {})]
# deeper than wide, as the picture's house: the ridge runs front to back and both gables face the street
_G3 = [("ระเบียง", 0.0, 0.0, 3.0, 1.5), ("ห้องนั่งเล่น", 0.0, 1.5, 3.0, 3.0), ("ห้องรับประทานอาหาร", 0.0, 4.5, 3.0, 3.0),
       ("ห้องครัว", 0.0, 7.5, 3.0, 3.0), ("ห้องนอนใหญ่", 3.0, 0.0, 4.5, 3.0),
       ("โถงทางเดิน", 3.0, 3.0, 1.2, 1.5), ("โถงทางเดิน", 3.0, 4.5, 1.2, 3.0), ("โถงทางเดิน", 3.0, 7.5, 1.2, 3.0),
       ("ห้องน้ำ", 4.2, 3.0, 3.3, 1.5), ("ห้องนอน", 4.2, 4.5, 3.3, 3.0), ("ห้องนอน", 4.2, 7.5, 3.3, 3.0)]
SET_PLANS["gwood3"] = [([list(_G3)], {})]
SET_PLANS["gwood4"] = [([_G3 + [("โถงทางเดิน", 3.0, 10.5, 1.2, 3.0), ("ห้องนอน", 4.2, 10.5, 3.3, 3.0),
                                ("ห้องน้ำ", 0.0, 10.5, 3.0, 1.5), ("ห้องเก็บของ", 0.0, 12.0, 3.0, 1.5)]], {})]
for _n in (1, 2, 3, 4):
    SET_PLANS[f"mwood{_n}"] = SET_PLANS[f"swood{_n}"] = SET_PLANS[f"gwood{_n}"]


def shape_of(floors) -> str:
    """"I" when the ground floor (car port aside) fills its bounding rectangle, else "L"."""
    rs = [(x, y, w, d) for n, x, y, w, d in floors[0] if "ที่จอด" not in n]
    x0, y0 = min(r[0] for r in rs), min(r[1] for r in rs)
    x1, y1 = max(r[0] + r[2] for r in rs), max(r[1] + r[3] for r in rs)
    return "I" if sum(r[2] * r[3] for r in rs) > 0.97 * (x1 - x0) * (y1 - y0) else "L"


def _as_l(floors):
    """An I plan made an L: a terrace 1.50 m out in front of its left half (the cabin's front porch)."""
    fl = floors[0]
    W = max(x + w for _n, x, _y, w, _d in fl)
    dy = 1.5
    moved = [(n, x, _r(y + dy), w, d) for n, x, y, w, d in fl]
    return [[("ระเบียง", 0.0, 0.0, min(_r(W / 2), MAX_SIDE), dy)] + moved] + [[(n, x, _r(y + dy), w, d) for n, x, y, w, d in f_]
                                                             for f_ in floors[1:]]


def _set_entries(plans, villas):
    from core import wanic_house_gallery as G
    pool = plans[1] + [p for (b, n), ps in villas.items() if n == 1 for p in ps]
    out = {}
    for fam, (tname, beds, per, style, roofs, kit, shape) in SET_FAMILIES.items():
        ok = [p for p in pool if G.summary_of(dict(floors=p[0], prefer=p[1]))["bed"] == beds]
        if shape:
            got = [p for p in ok if shape_of(p[0]) == shape]
            if not got and shape == "L":             # no L plan of that many bedrooms: the I plans with a terrace
                got = [(_as_l(f), pr) for f, pr in ok if shape_of(f) == "I"]
            ok = got
        own = SET_PLANS.get(fam, [])
        rng = random.Random(f"wanic-{fam}-1")
        order = list(range(len(ok)))
        rng.shuffle(order)
        for k in range(per):
            if k < len(own):
                floors, prefer = own[k]
            else:
                j = k - len(own)
                floors, prefer = ok[order[j % len(order)]]
                if j >= len(ok):
                    floors = _mirror(floors)
            code = f"WANICNSURVEY-{fam.upper()}-1-{k + 1:03d}"
            car = "1" if k % 3 == 1 else ""
            e = dict(floors=floors, prefer=prefer, style=style, roof=roofs[k % len(roofs)], family=fam,
                     storeys=1, carport=car, set=True)
            if kit:
                e["facade"] = kit
            sm = G.summary_of(e)
            e["name"] = (f"{tname} ชั้นเดียว {sm['bath']} ห้องน้ำ" + (f" จอดรถ {car} คัน" if car else "")
                         + f" · {sm['W']:.2f} × {sm['D']:.2f} ม. · {sm['area']:.0f} ตร.ม.")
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
    villas = _villa_plans()
    _CACHE.update(_pool_entries(villas))
    _CACHE.update(_wood_entries(plans, villas))
    _CACHE.update(_set_entries(plans, villas))
    _CACHE.update(_upool_entries())
    return _CACHE


def codes(family=None, storeys=None) -> list:
    return [c for c, e in catalog().items()
            if (family is None or e["family"] == family) and (storeys is None or e["storeys"] == storeys)]


def is_row(code) -> bool:
    return bool((catalog().get(code or "") or {}).get("units"))


def is_wood(code) -> bool:
    return bool((catalog().get(code or "") or {}).get("facade"))


def is_pool(code) -> bool:
    return bool((catalog().get(code or "") or {}).get("pool"))


def kind_of(code) -> str:
    """"house", the row family ("row2" …) or the pool villa family ("pool2" …) of a catalogue code (the
    panel's «ประเภท»)."""
    e = catalog().get(code or "") or {}
    return e["family"] if e.get("units") or e.get("pool") or e.get("facade") or e.get("set") else "house"


def family_of(code=None, roof=None) -> str:
    """The roof family of a catalogue house, else of a roof (mini1–mini4 → minimal)."""
    e = catalog().get(code or "")
    if e:
        return e["family"]
    for fam, (_t, roofs, _s) in FAMILIES.items():
        if roof in roofs:
            return fam
    return "hip"
