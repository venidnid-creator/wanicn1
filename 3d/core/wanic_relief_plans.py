"""ข.4 บ้านช่วยเหลือผู้ประสบภัย (owner, 25 Dec «เพิ่มเติม อาคารช่วยเหลือ ผู้ประสบภัย หลังละ 40000 บาท … ถึง 100000 บาท
อย่างละ 5 หลัง สร้างเมนูใหม่ ให้มีห้องน้ำด้วยครับ»; the budget = materials + labour of the BOQ, a concrete post-and-beam
house on a raised floor — measured: 40,000–100,000 cannot build even the legal 8 ตร.ม. bedroom + bathroom, so the owner:
«ถ้าราคาไม่ได้ ให้ปรับเป็นราคาที่เป็นไปได้ 2 แสน ถึง 4 แสน» → 11 budgets, 200,000–400,000 every 20,000 บาท).

The program's own designs (not copied): 5 plans for every budget, each with a bathroom (ห้องน้ำรวมส้วม ≥ 1.50 ตร.ม.)
and a bedroom of the law (กฎกระทรวงฉบับที่ 55 ข้อ 20: ≥ 8 ตร.ม., narrow side ≥ 2.50 ม.). The spec is the lean one of
a relief house so the money goes to the floor area: no ceiling, a metal-sheet roof (R7), 7 cm concrete-block walls,
no fascia board, no gutters, no furniture, the floor raised 0.80 ม. above the ground (floods).

The size of each plan is set for its budget from :data:`RATE` (บาท/ตร.ม. of the program's BOQ for this spec, measured
— see :func:`rate_note`); the house the user builds is checked against the budget with the BOQ in the province chosen
(:func:`budget_check`, shown in the BOQ window)."""

from __future__ import annotations

BED, BATH, KITCHEN, PORCH, LIVING = "ห้องนอน", "ห้องน้ำ", "ห้องครัว", "ระเบียง", "ห้องนั่งเล่น"

BUDGETS = tuple(range(200000, 400001, 20000))        # 11 budgets, 2 แสน – 4 แสน
GROUP = "rel_house"
GROUPS = {GROUP: "บ้านช่วยเหลือผู้ประสบภัย (งบ 200,000–400,000 บาท)"}
REL_GROUPS = tuple(GROUPS)
CATEGORY = "แบบของโปรแกรม WANICNSURVEY — บ้านช่วยเหลือผู้ประสบภัย (ออกแบบใหม่ ไม่ได้คัดลอกแบบของหน่วยงานใด)"

#: บาท per ตร.ม. under the roof (materials + labour, before Factor F) — only the first guess of the sizing; the areas
#: used are :data:`AREAS`, measured with the program's BOQ (tools: calibrate in the tests' notes)
RATE = 17000.0
#: (budget, plan) → (ตร.ม. asked, with a kitchen corner, ตร.ม. drawn, BOQ บาท measured) the plan is drawn at: the largest whose BOQ (materials + labour, ส่วนกลาง สนค. prices, the
#: items it has no row for at the program's reference prices) stays within the budget — measured 25 Dec 2569
AREAS = {
    (200000, 1): (13.75, False, 11.4, 199933), (200000, 2): (12.0, False, 12.0, 199346), (200000, 3): (12.0, False, 11.75, 196098), (200000, 4): (11.75, False, 12.0, 199165), (200000, 5): (12.0, False, 11.84, 194971),
    (220000, 1): (17.25, False, 13.8, 215304), (220000, 2): (11.25, True, 11.84, 219766), (220000, 3): (11.25, True, 11.75, 217099), (220000, 4): (14.25, False, 14.62, 216608), (220000, 5): (11.25, True, 11.84, 216256),
    (240000, 1): (13.75, True, 14.1, 235718), (240000, 2): (14.5, True, 14.62, 238471), (240000, 3): (14.5, True, 14.1, 235114), (240000, 4): (15.5, False, 15.75, 224723), (240000, 5): (14.5, True, 14.46, 235685),
    (260000, 1): (14.75, True, 15.28, 257285), (260000, 2): (16.12, True, 15.75, 247153), (260000, 3): (16.12, True, 16.45, 252361), (260000, 4): (21.0, False, 21.38, 256447), (260000, 5): (16.94, True, 16.45, 251173),
    (280000, 1): (19.5, True, 19.98, 279874), (280000, 2): (18.56, True, 18.75, 274769), (280000, 3): (19.38, True, 18.8, 278861), (280000, 4): (24.25, False, 24.75, 277714), (280000, 5): (19.38, True, 19.5, 275020),
    (300000, 1): (23.0, True, 23.5, 299345), (300000, 2): (21.0, True, 21.0, 292267), (300000, 3): (21.0, True, 21.38, 293341), (300000, 4): (25.5, False, 26.12, 292729), (300000, 5): (21.81, True, 21.8, 294703),
    (320000, 1): (25.5, True, 25.85, 314478), (320000, 2): (23.44, True, 23.38, 318351), (320000, 3): (25.06, True, 25.0, 317145), (320000, 4): (29.75, False, 30.25, 316198), (320000, 5): (24.25, True, 24.23, 318052),
    (340000, 1): (30.25, True, 29.69, 337954), (340000, 2): (25.88, True, 25.87, 336804), (340000, 3): (27.5, True, 27.56, 332405), (340000, 4): (31.0, False, 31.62, 324657), (340000, 5): (27.5, True, 26.77, 337272),
    (360000, 1): (30.5, True, 30.88, 347762), (360000, 2): (28.31, True, 28.12, 355708), (360000, 3): (29.12, True, 28.88, 345488), (360000, 4): (32.5, True, 33.0, 359705), (360000, 5): (29.0, True, 28.26, 346784),
    (380000, 1): (33.25, True, 33.75, 374592), (380000, 2): (30.75, True, 30.88, 370552), (380000, 3): (32.5, False, 33.06, 374541), (380000, 4): (33.75, True, 34.38, 370634), (380000, 5): (29.12, True, 29.69, 375443),
    (400000, 1): (35.25, True, 35.44, 386824), (400000, 2): (34.0, True, 33.75, 392108), (400000, 3): (35.5, False, 36.0, 393575), (400000, 4): (36.5, True, 37.12, 398452), (400000, 5): (34.0, True, 33.75, 397096),
}

#: the lean spec of a relief house (settings of wanic_building, options of the BOQ)
SETTINGS = {"floor_h": 2.80, "floor_lift": 0.80, "ceiling_type": "none", "tile": "R7", "ext_wall": "6.6",
            "int_wall": "6.6", "fascia": False, "gutters": False, "soffit": False, "skirting": False,
            "cornice": False, "overhang": 0.5, "walk_w": 0.0, "building_kind": "house"}
OPTIONS = {"furniture": False, "wall_recipe": "6.6"}

#: plan 1 (the owner's picture) has its stepped roof (mini2) from this budget; below it a single slope
STEP_ROOF_FROM = 260000

BED_MIN = (2.5, 3.2)                                  # 8.00 ตร.ม., narrow side 2.50 ม. (ข้อ 20)
BATH_W, BATH_D = 1.2, 1.5                             # 1.80 ตร.ม. (≥ 1.50, width ≥ 0.90)


def _q(v, step=0.25):
    return round(round(v / step) * step, 2)


def _dims(area, extra_d=0.0, min_w=BED_MIN[0] + BATH_W, min_d=BED_MIN[1]):
    """(W, D): a rectangle of about ``area`` (with a strip ``extra_d`` deep added to D), never below the minimums."""
    D = min(max(min_d, _q((max(area, 1.0) / 1.35) ** 0.5 - extra_d * 0.5)), 6.0)
    W = max(min_w, _q(area / (D + extra_d)))
    return W, D


def plan(kind: int, area: float, kitchen: bool = True) -> tuple:
    """See :func:`_plan`; ``kitchen=False`` (a tight budget): no kitchen corner — its strip becomes a porch
    (an open veranda costs less than a kitchen's sink, tiles and pipes)."""
    t, rooms, roof, style = _plan(kind, area)
    if kitchen or not any(r[0] == KITCHEN for r in rooms):
        return t, rooms, roof, style
    if kind == 1:                                     # plan 1: no strip beside the bathroom at all
        rooms = [r for r in rooms if r[0] != KITCHEN]
    else:
        rooms = [(PORCH,) + tuple(r[1:]) if r[0] == KITCHEN else r for r in rooms]
    return (t.replace(" + มุมครัวหลัง", " + ชานหลัง").replace(" + มุมครัว", "").replace("ครัว-ห้องน้ำ", "ชาน-ห้องน้ำ")
            .replace("ครัว", "ชาน"), rooms, roof, style)


def _plan(kind: int, area: float) -> tuple:
    """(title, rooms, roof, style) of plan ``kind`` (1–5) of about ``area`` ตร.ม. under the roof. The smallest of every
    plan is a bedroom of the law with a bathroom (about 12 ตร.ม.); a porch, a kitchen, a living room or a second
    bedroom comes in only when the area allows."""
    bw, bd = BATH_W, BATH_D
    if kind == 1:          # ตามภาพของเจ้าของ (25 Dec «น่าจะหลังประมาณนี้»): ห้องหน้า (ประตู + หน้าต่าง) ห้องน้ำหลัง
        # ชานข้างโล่งจอดรถจักรยานยนต์ (กว้าง 1.50–2.50 ม. เมื่อพื้นที่พอ) หลังคาเพิงต่างระดับ ผนังขาว กรอบดำ
        base = BED_MIN[0] * (BED_MIN[1] + bd)
        a0 = BED_MIN[0]
        D = max(BED_MIN[1], _q(BED_MIN[1] + (area - 30.0) / 12.0)) if area > 30.0 else BED_MIN[1]
        T = D + bd
        p = min(2.5, max(0.0, (area - a0 * T) / T))
        p = _q(p) if p >= 1.5 else 0.0
        a = max(a0, _q((area - p * T) / T))
        rooms = [(BED, 0, 0, a, D), (BATH, 0, D, bw, bd)]
        if a - bw >= 0.9:
            rooms.append((KITCHEN, bw, D, a - bw, bd))
        if p:
            rooms.append((PORCH, a, 0, p, T))
        return ("บ้านมินิมอล ห้องนอน + ห้องน้ำหลัง" + (" + ชานข้างจอดรถจักรยานยนต์" if p else ""), rooms, "mini2",
                "modern")
    if kind == 2:          # ห้องน้ำด้านหน้า (ติดทางเข้า) + มุมครัวด้านหลัง
        W, D = _dims(area)
        a = W - bw
        rooms = [(BED, 0, 0, a, D), (BATH, a, 0, bw, bd), (KITCHEN, a, bd, bw, D - bd)]
        return ("ห้องนอน + ห้องน้ำหน้า + มุมครัวหลัง", rooms, "gable", "general")
    if kind == 3:          # ห้องน้ำ-ครัว เป็นแถบด้านหลัง; ห้องนั่งเล่นด้านหน้าเมื่อพื้นที่พอ
        W, D = _dims(area, extra_d=bd, min_w=BED_MIN[0])
        W = max(W, bw + 1.3)
        rooms = []
        if W >= 2 * BED_MIN[0] + 0.5:
            a = _q(W - BED_MIN[0] - max(0.0, (W - 2 * BED_MIN[0]) / 2))
            rooms += [(LIVING, 0, 0, a, D), (BED, a, 0, W - a, D)]
            title = "ห้องนั่งเล่น + ห้องนอน + ครัว-ห้องน้ำด้านหลัง"
        else:
            rooms += [(BED, 0, 0, W, D)]
            title = "ห้องนอน + ครัว-ห้องน้ำด้านหลัง"
        rooms += [(KITCHEN, 0, D, W - bw, bd), (BATH, W - bw, D, bw, bd)]
        return (title, rooms, "gable", "general")
    if kind == 4:          # ระเบียงหน้า (ลึกขึ้นตามพื้นที่ ถึง 2.00 ม.) + ห้องนอน + ห้องน้ำ
        base = (BED_MIN[0] + bw) * BED_MIN[1]
        W0, D = _dims(min(area, base + 4.0))
        P = _q(min(2.0, max(0.0, (area - W0 * D) / W0)))
        W = max(W0, _q(area / (D + P))) if area > W0 * (D + 2.0) else W0
        a = W - bw
        rooms = ([(PORCH, 0, 0, W, P)] if P >= 0.75 else []) + [(BED, 0, P if P >= 0.75 else 0, a, D)]
        y = P if P >= 0.75 else 0
        rooms += [(BATH, a, y + D - bd, bw, bd)] + ([(KITCHEN, a, y, bw, D - bd)] if D - bd >= 0.9 else [])
        return (("ระเบียงหน้า + " if P >= 0.75 else "") + "ห้องนอน + มุมครัว + ห้องน้ำ", rooms, "gable", "general")
    # kind 5: ห้องน้ำกลาง — a second room on the other side once it fits (2 ห้องนอน when ≥ 8 ตร.ม.)
    W, D = _dims(area)
    a = max(BED_MIN[0], _q(min(W - bw, (W - bw) / 2 if W - bw >= 2 * BED_MIN[0] else W - bw)))
    rooms = [(BED, 0, 0, a, D), (KITCHEN, a, 0, bw, D - bd), (BATH, a, D - bd, bw, bd)]
    rest = W - a - bw
    title = "ห้องนอน + ห้องน้ำกลาง"
    if rest >= 1.5:
        second = BED if rest >= BED_MIN[0] and rest * D >= 8.0 else LIVING
        rooms.append((second, a + bw, 0, rest, D))
        title = ("2 ห้องนอน" if second == BED else "ห้องนอน + ห้องนั่งเล่น") + " + ห้องน้ำกลาง"
    return (title, rooms, "hip", "general")


def area_of(rooms) -> float:
    return round(sum(r[3] * r[4] for r in rooms), 2)


def _d(budget: int, kind: int, rate: float = None):
    rate = rate or RATE
    a = AREAS.get((budget, kind)) or (budget / rate, True)
    title, rooms, roof, style = plan(kind, a[0], a[1])
    if kind == 1 and budget < STEP_ROOF_FROM:          # the stepped roof of the picture costs ≈ 12,000 บาท more
        roof = "shed"
    code = f"REL-{budget // 1000}-{kind}"            # REL-200-1 … REL-400-5
    detail = (f"งบ {budget:,} บาท (ค่าวัสดุ + ค่าแรง) · {title} · พื้นที่ {area_of(rooms):.2f} ตร.ม. · "
              "เสา-คาน ค.ส.ล. ยกพื้น 0.80 ม. หลังคาเหล็กรีดลอน ผนังคอนกรีตบล็อก ไม่มีฝ้า")
    e = dict(code=code, group=GROUP, title=f"บ้านผู้ประสบภัย งบ {budget:,} บาท แบบที่ {kind}: {title}",
             category=CATEGORY, area=area_of(rooms), floors=1, price=budget, detail=detail, url="", pdf=[], boq=[],
             image="")
    L = dict(sheet="แบบของโปรแกรม", roof=roof, style=style, lift=SETTINGS["floor_lift"], use="",
             settings=dict(SETTINGS), boq_options=dict(OPTIONS), floors=[rooms], budget=budget,
             note=("บ้านช่วยเหลือผู้ประสบภัย: งบตามยอดรวม BOQ (ค่าวัสดุ + ค่าแรง) — ตรวจกับราคาจังหวัดที่เลือกด้วย "
                   "หน้าต่าง BOQ (บรรทัด 💰) ก่อนใช้งาน"))
    return code, e, L


_ALL = [_d(b, k) for b in BUDGETS for k in range(1, 6)]
ENTRIES = [e for _c, e, _l in _ALL]
LAYOUTS = {c: L for c, _e, L in _ALL}


def budget_of(code) -> int:
    return int((LAYOUTS.get(code) or {}).get("budget") or 0)


def budget_check(code, total: float, missing: int = 0) -> tuple:
    """(ok, text) — the BOQ total (materials + labour) of the house against its budget (``code`` or the budget)."""
    b = int(code) if isinstance(code, (int, float)) else budget_of(code)
    if not b:
        return True, ""
    if total <= 0:
        return False, "ยังไม่มีราคาวัสดุ — เลือกจังหวัดและดึงราคาก่อน จึงตรวจงบได้"
    ok = total <= b + 1e-6
    txt = (f"งบ {b:,} บาท · BOQ (ค่าวัสดุ + ค่าแรง) {total:,.0f} บาท — "
           + ("อยู่ในงบ" if ok else f"เกินงบ {total - b:,.0f} บาท — เลือกแบบงบสูงขึ้น หรือลดขนาดห้องในผัง"))
    if missing:
        txt += f" · ยังไม่มีราคา {missing} รายการ (ยอดจริงจะสูงกว่านี้)"
    return ok, txt

