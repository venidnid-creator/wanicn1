# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สระว่ายน้ำของพูลวิลล่า — the owner, 16 Dec «เพิ่มเติมบ้าน พูลวิลล่า … มีสระว่ายน้ำ มีอุปกรณ์ในสระว่ายน้ำ».

A skimmer pool behind the house, in front of the dining room's sliding door, on a deck:

- an RC shell (floor and walls 0.20 m, DB12 @ 0.20 m both faces) on lean concrete 0.05 m and sand, a
  cementitious waterproofing inside, glass mosaic tiles, a stone coping 0.30 m all round;
- the deck: a concrete slab 0.10 m with wood-look decking, from the house's back wall round the pool;
- in the pool: entry steps at one end (3 steps 0.30 × 0.25 m), a stainless ladder at the other, 2
  skimmers, return inlets every ≤ 3 m, a main drain, LED underwater lights on the long wall, a depth mark;
- the plant: a concrete equipment pit beside the pool with a sand filter, a pump with its strainer, a control
  box with a timer and an RCD, PVC pipes from the skimmers and the drain and back to the inlets;
- by the pool: an outdoor shower, two sun loungers and an umbrella.

Not a controlled pool (กฎกระทรวงฉบับที่ 55 ข้อ 51: a pool of 100 ลบ.ม. or more is set apart; the catalogue's
are well under). The 3-D, the BOQ and the check read the same numbers (:func:`layout`, :func:`quantities`).
"""
from __future__ import annotations

import math

TAG = "สระว่ายน้ำ"
GAP = 2.00                   # the deck between the house's back wall and the pool's coping
DECK = 1.50                  # the deck past the pool, the other three sides
WALL_T = 0.20
FLOOR_T = 0.20
LEAN_T = 0.05
COPING = 0.30
TOP = 0.15                   # the coping above the ground, at the least
DECK_STEP = 0.15             # the deck this much under the house's floor
FREEBOARD = 0.15             # the water below the coping
STEP = (0.30, 0.25)          # tread, rise of the entry steps
PIT = (1.50, 1.20, 1.00)     # the equipment pit, inside: length, width, depth
VOL_MAX = 100.0              # ข้อ 51
SHELL_TEXT = "สระว่ายน้ำ คสล. พื้นและผนังหนา 0.20 ม. เสริม DB12 @ 0.20 ม. 2 ชั้น"
WATERPROOF_TEXT = "กันซึมสระว่ายน้ำ ซีเมนต์กันซึมชนิดยืดหยุ่น 2 ชั้น"
MOSAIC_TEXT = "กระเบื้องโมเสคแก้วสระว่ายน้ำ 25×25 มม. พร้อมยาแนวอีพ็อกซี"
COPING_TEXT = "ขอบสระหินทรายกว้าง 0.30 ม. ขอบมน"
DECK_WPC = "พื้นไม้เทียม WPC Decking 25×145 มม. บนตงอลูมิเนียม"
DECK_TEXT = "พื้นลานสระ คสล. หนา 0.10 ม. ปูไม้เทียมลายไม้ (WPC Decking)"
EQUIP = (("สกิมเมอร์ (Skimmer) ABS พร้อมฝา", "skimmer"),
         ("หัวจ่ายน้ำกลับ (Return Inlet) สแตนเลส", "inlet"),
         ("หัวดูดน้ำพื้นสระ (Main Drain) พร้อมตะแกรงกันดูด", "drain"),
         ("ไฟใต้น้ำ LED 12V 18W พร้อมหม้อแปลง", "light"),
         ("บันไดลงสระสแตนเลส 3 ขั้น", "ladder"),
         ("ถังกรองทราย (Sand Filter) Ø 0.50 ม. พร้อมวาล์ว 6 ทาง", "filter"),
         ("ปั๊มสระว่ายน้ำ 1 HP พร้อมตะกร้ากรองหยาบ", "pump"),
         ("ตู้ควบคุมปั๊มและไฟใต้น้ำ (Timer + RCD 30 mA)", "control"),
         ("ฝักบัวอาบน้ำภายนอก สแตนเลส", "shower"),
         ("เตียงอาบแดด (Sun Lounger)", "lounger"),
         ("ร่มสนามพร้อมฐาน", "umbrella"),
         ("ชุดอุปกรณ์ทำความสะอาดสระ (แปรง สวิง หัวดูดตะกอน สายยาง)", "kit"))


def spec_of(data) -> dict | None:
    v = ((data or {}).get("settings") or {}).get("pool")
    if not isinstance(v, dict):
        return None
    try:
        w, d, h = float(v.get("w") or 0), float(v.get("d") or 0), float(v.get("depth") or 1.4)
    except (TypeError, ValueError):
        return None
    if w < 2.0 or d < 1.5:
        return None
    return {"w": w, "d": d, "depth": min(max(h, 0.9), 2.0)}


def layout(data) -> dict | None:
    """Where the pool lies (plan coordinates of the rooms, y from the front): its water ``x0 y0 W D``, the
    deck, the steps, the pit; None when there is no pool."""
    sp = spec_of(data)
    if sp is None:
        return None
    floors = (data or {}).get("floors") or []
    rooms = [r for f in floors[:1] for r in (f.get("rooms") or [])]
    if not rooms:
        return None
    hx0 = min(float(r["x"]) for r in rooms)
    hx1 = max(float(r["x"]) + float(r["w"]) for r in rooms)
    hy1 = max(float(r["y"]) + float(r["d"]) for r in rooms)
    W, D, depth = sp["w"], sp["d"], sp["depth"]
    # the pool in front of the dining room's door: its end on the dining room's outer side
    din = [r for r in rooms if str(r.get("name", "")).startswith("ห้องรับประทานอาหาร")] or \
        [r for r in rooms if str(r.get("name", "")).startswith("ห้องนั่งเล่น")]
    mid = (hx0 + hx1) / 2
    if din and float(din[0]["x"]) + float(din[0]["w"]) / 2 > mid:
        x0 = float(din[0]["x"]) + float(din[0]["w"]) - W
    else:
        x0 = float(din[0]["x"]) if din else hx0
    x0 = min(max(x0, hx0 + COPING), max(hx1 - W - COPING, hx0 + COPING))
    y0 = hy1 + GAP
    left = (x0 + W / 2) < mid                       # the pit on the open side
    pit_x = (x0 + W + COPING + 0.60) if left else (x0 - COPING - 0.60 - PIT[0])
    deck = (min(hx0, x0 - COPING - DECK), hy1, max(hx1, x0 + W + COPING + DECK), y0 + D + COPING + DECK)
    # the deck and the coping a step under the house's floor (the sliding door steps out onto it)
    from core import wanic_building as B
    z_top = max(TOP, B.floor_lift(B.settings_of(data)) - DECK_STEP)
    z_water = z_top - FREEBOARD
    z_bot = z_water - depth
    inlets = max(2, int(math.ceil(2 * (W + D) / 3.0)))
    return {"x0": x0, "y0": y0, "W": W, "D": D, "depth": depth, "z_top": z_top, "z_water": z_water,
            "z_bot": z_bot, "deck": deck, "house": (hx0, hx1, hy1), "pit": (pit_x, y0 + 0.3), "left": left,
            "inlets": inlets, "lights": 1 if W <= 6.0 else 2, "skimmers": 1 if W * D <= 20.0 else 2,
            "volume": W * D * depth}


def quantities(data) -> dict | None:
    L = layout(data)
    if L is None:
        return None
    W, D = L["W"], L["D"]
    h_in = L["z_top"] - L["z_bot"]                  # inside, coping to floor
    Wo, Do = W + 2 * WALL_T, D + 2 * WALL_T
    dig_d = h_in - L["z_top"] + FLOOR_T + LEAN_T + 0.05
    dx0, dy0, dx1, dy1 = L["deck"]
    deck = (dx1 - dx0) * (dy1 - dy0) - (W + 2 * COPING) * (D + 2 * COPING)
    walls = 2 * (W + D + 2 * WALL_T) * WALL_T * (h_in + FLOOR_T)
    slab = Wo * Do * FLOOR_T
    inner = W * D + 2 * (W + D) * h_in
    n_steps = 3
    steps = 1.20 * STEP[0] * STEP[1] * (1 + 2 + 3)       # 3 steps, the lowest the longest
    # the bars: DB12 @ 0.20 each way, both faces, of the floor and the walls (+ 40d laps, a 10 % allowance)
    lap = 1.10
    bars_floor = 2 * ((Do / 0.20 + 1) * Wo + (Wo / 0.20 + 1) * Do)
    perim = 2 * (Wo + Do)
    bars_wall = 2 * ((h_in + FLOOR_T) / 0.20 + 1) * perim + 2 * (perim / 0.20) * (h_in + FLOOR_T + 0.40)
    pit_conc = ((PIT[0] + 0.2) * (PIT[1] + 0.2) - PIT[0] * PIT[1]) * PIT[2] + (PIT[0] + 0.2) * (PIT[1] + 0.2) * 0.10
    return {"W": W, "D": D, "depth": L["depth"], "volume": L["volume"], "area": W * D,
            "dig": (Wo + 1.0) * (Do + 1.0) * dig_d + (PIT[0] + 0.6) * (PIT[1] + 0.6) * (PIT[2] + 0.15),
            "lean": (Wo + 0.2) * (Do + 0.2) * LEAN_T, "sand": (Wo + 0.2) * (Do + 0.2) * 0.05,
            "conc_slab": slab, "conc_wall": walls, "conc_steps": steps,
            "conc_pit": pit_conc, "form": 2 * perim * (h_in + FLOOR_T) + 2 * (PIT[0] + PIT[1]) * 2 * PIT[2],
            "db12_m": (bars_floor + bars_wall) * lap, "waterproof": inner, "mosaic": inner + n_steps * 1.2 *
            sum(STEP), "coping": 2 * (W + D + 2 * COPING), "deck": deck, "deck_conc": deck * 0.10,
            "deck_fill": deck * max(L["z_top"] - 0.13, 0.0),
            "pipe": 2 * (W + D) + 2 * abs(L["pit"][0] - L["x0"]) + 6.0,
            "equip": {"skimmer": L["skimmers"], "inlet": L["inlets"], "drain": 1, "light": L["lights"],
                      "ladder": 1, "filter": 1, "pump": 1, "control": 1, "shower": 1, "lounger": 2,
                      "umbrella": 1, "kit": 1}}


def checks(data) -> list:
    """[(what, ok, text)] — the size against ข้อ 51 and the walls against the water and the soil (a
    cantilever wall 0.20 m, DB12 @ 0.20 m, the earth outside with the pool empty)."""
    L = layout(data)
    if L is None:
        return []
    out = [("ปริมาตรสระ", L["volume"] < VOL_MAX,
            f"{L['volume']:.1f} ลบ.ม. < {VOL_MAX:g} ลบ.ม. (กฎกระทรวงฉบับที่ 55 ข้อ 51)")]
    h = L["z_top"] - L["z_bot"]
    # the earth outside an empty pool: Ka = 1/3, γ = 1.8 t/m³ plus 1 t/m² on the deck; strength design 1.6
    ka, gam, q = 1 / 3, 1.8, 1.0
    Mu = 1.6 * (ka * gam * h ** 3 / 6 + ka * q * h ** 2 / 2)          # t-m per m
    d = WALL_T - 0.04 - 0.006
    As = 1.131 / 0.20                                                  # cm² per m (DB12 @ 0.20)
    fy, fc = 4000.0, 240.0
    a = As * fy / (0.85 * fc * 100)
    Mn = 0.9 * As * fy * (d * 100 - a / 2) / 1e5                      # t-m per m
    out.append(("ผนังสระรับแรงดันดิน (สระว่าง)", Mu <= Mn,
                f"Mu = {Mu:.2f} ≤ φMn = {Mn:.2f} ตัน-ม./ม. (ผนัง {WALL_T:.2f} ม. DB12 @ 0.20 ม., สูง {h:.2f} ม.)"))
    return out


def members(data) -> list:
    """The pool, its deck and its equipment as 3-D groups (part «structure», kinds «pool» and
    «pool_equip»), the ground at −floor_lift as the building's (``B.build`` lifts them with the rest)."""
    from core import wanic_building as B
    L = layout(data)
    if L is None:
        return []
    gz = -B.floor_lift(B.settings_of(data))
    x0, y0, W, D = L["x0"], L["y0"], L["W"], L["D"]
    zt, zw, zb = L["z_top"], L["z_water"], L["z_bot"]
    conc = {"color": (0.78, 0.77, 0.74)}
    tile = {"color": (0.20, 0.62, 0.78), "mat": "กระเบื้องโมเสคแก้ว"}
    water = {"color": (0.35, 0.75, 0.92), "opacity": 0.45}
    stone = {"color": (0.88, 0.85, 0.78), "mat": "หินทราย"}
    wood = {"color": (0.62, 0.45, 0.30), "mat": "ไม้เทียม WPC"}
    steel = {"color": (0.82, 0.83, 0.85), "mat": "สแตนเลส"}
    white = {"color": (0.95, 0.95, 0.93)}
    dark = {"color": (0.18, 0.19, 0.20)}
    lamp = {"color": (0.95, 0.98, 1.00)}
    blue = {"color": (0.20, 0.38, 0.62)}
    fabric = {"color": (0.93, 0.90, 0.82)}
    size = f"{W:.2f} × {D:.2f} ม. ลึก {L['depth']:.2f} ม."
    info = [("ขนาด", size), ("ปริมาตรน้ำ", f"{L['volume']:.1f} ลบ.ม."),
            ("ตำแหน่ง", f"หลังบ้าน ห่างผนังบ้าน {GAP:.2f} ม.")]
    out = []

    def put(bx, name, kind, ifc, what):
        g = bx.group(f"{name} · {TAG} {size}", "structure", kind, TAG, ifc)
        if g is not None:
            B._tag(g, "structure", kind, TAG, info + [("ส่วน", what)], key=name)
            out.append(g)
    t = WALL_T
    # the shell: the floor, the four walls, the lean concrete
    sh = B._Boxes((x0, y0), (1.0, 0.0), gz)
    sh.box(-t - 0.10, W + t + 0.10, -t - 0.10, D + t + 0.10, zb - FLOOR_T - LEAN_T, zb - FLOOR_T, conc)
    sh.box(-t, W + t, -t, D + t, zb - FLOOR_T, zb, conc)
    for a, b, c, e in ((-t, W + t, -t, 0.0), (-t, W + t, D, D + t), (-t, 0.0, 0.0, D), (W, W + t, 0.0, D)):
        sh.box(a, b, c, e, zb, zt - 0.04, conc)
    put(sh, "โครงสร้างสระ คสล.", "pool", "IfcSlab", SHELL_TEXT)
    # the tiles inside and the steps
    tl = B._Boxes((x0, y0), (1.0, 0.0), gz)
    k = 0.012
    tl.box(0.0, W, 0.0, D, zb, zb + k, tile)
    for a, b, c, e in ((0.0, W, 0.0, k), (0.0, W, D - k, D), (0.0, k, 0.0, D), (W - k, W, 0.0, D)):
        tl.box(a, b, c, e, zb, zt - 0.04, tile)
    for i in range(3):                               # the entry steps at the x0 end, 1.20 m wide
        z_ = zw - (i + 1) * STEP[1]
        tl.box(0.0, (3 - i) * STEP[0], D / 2 - 0.60, D / 2 + 0.60, zb, z_ + STEP[1], tile)
    # the dark lane line on the floor and the depth marks on the coping
    tl.box(0.30, W - 0.30, D / 2 - 0.10, D / 2 + 0.10, zb + k, zb + k + 0.003, blue)
    put(tl, "กระเบื้องโมเสคและขั้นบันไดลงสระ", "pool", "IfcCovering", MOSAIC_TEXT)
    # the water
    wt = B._Boxes((x0, y0), (1.0, 0.0), gz)
    wt.box(k, W - k, k, D - k, zb + k, zw, water)
    put(wt, "น้ำในสระ", "pool", "IfcSpace", f"ระดับน้ำต่ำกว่าขอบสระ {FREEBOARD:.2f} ม.")
    # the coping
    cp = B._Boxes((x0, y0), (1.0, 0.0), gz)
    c_ = COPING
    for a, b, c, e in ((-c_, W + c_, -c_, 0.0), (-c_, W + c_, D, D + c_), (-c_, 0.0, 0.0, D), (W, W + c_, 0.0, D)):
        cp.box(a, b, c, e, zt - 0.04, zt, stone)
    put(cp, "ขอบสระหินทราย", "pool", "IfcCovering", COPING_TEXT)
    # the deck round the pool, level with the coping
    dx0, dy0, dx1, dy1 = L["deck"]
    dk = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
    px0, px1, py0, py1 = x0 - c_, x0 + W + c_, y0 - c_, y0 + D + c_
    for a, b, c, e in ((dx0, dx1, dy0, py0), (dx0, dx1, py1, dy1), (dx0, px0, py0, py1), (px1, dx1, py0, py1)):
        dk.box(a, b, c, e, 0.0, zt - 0.03, conc)
        dk.box(a, b, c, e, zt - 0.03, zt - 0.005, wood)
    put(dk, "ลานสระไม้เทียม", "pool", "IfcSlab", DECK_TEXT)
    # in the pool: the skimmers, the inlets, the drain, the lights, the ladder
    eq = B._Boxes((x0, y0), (1.0, 0.0), gz)
    for i in range(L["skimmers"]):
        sx = W * (i + 1) / (L["skimmers"] + 1)
        eq.box(sx - 0.15, sx + 0.15, D - 0.01, D + 0.20, zw - 0.15, zw + 0.03, white)
        eq.box(sx - 0.15, sx + 0.15, D + 0.02, D + 0.26, zt, zt + 0.01, white)       # the lid
    n_in = L["inlets"]
    for i in range(n_in):
        sx = W * (i + 0.5) / n_in
        on = 0.01 if i % 2 == 0 else D - 0.06
        eq.frustum(sx, on + 0.025, 0.035, 0.025, 0.035, 0.025, zw - 0.35, zw - 0.30, steel, n=10)
    eq.box(W / 2 - 0.25, W / 2 + 0.25, D / 2 - 0.25, D / 2 + 0.25, zb + k, zb + k + 0.02, dark)  # main drain
    for i in range(L["lights"]):
        sx = W * (i + 1) / (L["lights"] + 1)
        eq.frustum(sx, 0.02, 0.15, 0.015, 0.15, 0.015, zw - 0.60, zw - 0.30, lamp, n=16)
    # the ladder at the far end: two tubes bent over the coping, three treads
    lx = W - 0.35
    for dy in (D / 2 - 0.25, D / 2 + 0.25):
        eq.box(lx - 0.02, lx + 0.02, dy - 0.02, dy + 0.02, zb + 0.30, zt + 0.80, steel)
        eq.box(lx - 0.02, W + 0.40, dy - 0.02, dy + 0.02, zt + 0.76, zt + 0.80, steel)
        eq.box(W + 0.36, W + 0.40, dy - 0.02, dy + 0.02, zt, zt + 0.80, steel)
    for i in range(3):
        z_ = zw - 0.25 - i * 0.28
        eq.box(lx - 0.07, lx + 0.02, D / 2 - 0.25, D / 2 + 0.25, z_ - 0.02, z_, steel)
    put(eq, "อุปกรณ์ในสระ", "pool_equip", "IfcFlowTerminal",
        "สกิมเมอร์ หัวจ่ายน้ำกลับ หัวดูดพื้นสระ ไฟใต้น้ำ LED บันไดสแตนเลส")
    # the equipment pit and the plant in it
    pt = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
    ex, ey = L["pit"]
    pt.box(ex - 0.10, ex + PIT[0] + 0.10, ey - 0.10, ey + PIT[1] + 0.10, -PIT[2] - 0.10, -PIT[2], conc)
    for a, b, c, e in ((ex - 0.10, ex, ey, ey + PIT[1]), (ex + PIT[0], ex + PIT[0] + 0.10, ey, ey + PIT[1]),
                       (ex - 0.10, ex + PIT[0] + 0.10, ey - 0.10, ey), (ex - 0.10, ex + PIT[0] + 0.10,
                                                                         ey + PIT[1], ey + PIT[1] + 0.10)):
        pt.box(a, b, c, e, -PIT[2], zt, conc)
    pt.box(ex, ex + PIT[0], ey, ey + PIT[1], zt - 0.04, zt, {"color": (0.45, 0.46, 0.47)})   # the lid
    put(pt, "บ่อเครื่องกรองสระ", "pool", "IfcSlab", f"บ่อ คสล. ภายใน {PIT[0]:.2f}×{PIT[1]:.2f}×{PIT[2]:.2f} ม. ฝาเหล็ก")
    pl = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
    pl.frustum(ex + 0.40, ey + 0.60, 0.25, 0.25, 0.25, 0.25, -PIT[2], -0.20, blue, n=18)       # the sand filter
    pl.frustum(ex + 0.40, ey + 0.60, 0.06, 0.06, 0.06, 0.06, -0.20, -0.08, dark, n=10)        # its valve
    pl.box(ex + 0.85, ex + 1.35, ey + 0.35, ey + 0.65, -PIT[2], -PIT[2] + 0.28, dark)          # the pump
    pl.frustum(ex + 1.10, ey + 0.85, 0.10, 0.10, 0.10, 0.10, -PIT[2], -PIT[2] + 0.30, dark, n=12)
    pl.box(ex + 0.95, ex + 1.35, ey + PIT[1] - 0.05, ey + PIT[1], -0.60, -0.15, white)       # the control box
    # the PVC pipes under the deck: the skimmers and the drain to the pit, the pit back to the inlets
    pz = zb - 0.10
    pipe = {"color": (0.92, 0.92, 0.90)}
    side_x = x0 + W if L["left"] else x0
    pl.box(min(side_x, ex), max(side_x, ex + PIT[0]), ey + 0.20, ey + 0.26, -0.50, -0.44, pipe)
    pl.box(x0, x0 + W, y0 + D + 0.08, y0 + D + 0.14, -0.50, -0.44, pipe)
    pl.box(x0, x0 + W, y0 - 0.14, y0 - 0.08, -0.40, -0.34, pipe)
    pl.box(x0 + W / 2 - 0.03, x0 + W / 2 + 0.03, y0 + D / 2, y0 + D + 0.14, pz - 0.06, pz, pipe)
    put(pl, "ระบบกรองและท่อสระ", "pool_equip", "IfcPump",
        "ถังกรองทราย ปั๊ม 1 HP ตู้ควบคุม (Timer + RCD) ท่อ PVC ชั้น 13.5")
    # by the pool: the shower, two sun loungers, the umbrella
    by = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
    sx_ = (x0 - c_ - 0.60) if L["left"] else (x0 + W + c_ + 0.60)
    sx_ = min(max(sx_, dx0 + 0.3), dx1 - 0.3)
    sy_ = y0 + 0.30
    by.frustum(sx_, sy_, 0.025, 0.025, 0.025, 0.025, zt, zt + 2.20, steel, n=10)
    by.box(sx_ - 0.02, sx_ + 0.30, sy_ - 0.02, sy_ + 0.02, zt + 2.16, zt + 2.20, steel)
    by.frustum(sx_ + 0.30, sy_, 0.12, 0.12, 0.12, 0.12, zt + 2.10, zt + 2.14, steel, n=14)
    ly = y0 + D + c_ + 0.25
    for i in range(2):
        lx0 = x0 + W / 2 - 1.60 + i * 1.00
        by.box(lx0, lx0 + 0.70, ly, ly + 1.20, zt + 0.25, zt + 0.32, fabric)
        by.box(lx0, lx0 + 0.70, ly + 0.95, ly + 1.20, zt + 0.32, zt + 0.80, fabric)          # the back rest
        for xx in (lx0 + 0.05, lx0 + 0.60):
            for yy in (ly + 0.05, ly + 1.10):
                by.box(xx, xx + 0.05, yy, yy + 0.05, zt, zt + 0.25, wood)
    ux = x0 + W / 2 + 0.90
    by.frustum(ux, ly + 0.60, 0.25, 0.25, 0.25, 0.25, zt, zt + 0.08, dark, n=14)
    by.frustum(ux, ly + 0.60, 0.02, 0.02, 0.02, 0.02, zt + 0.08, zt + 2.40, wood, n=8)
    by.frustum(ux, ly + 0.60, 1.20, 1.20, 0.05, 0.05, zt + 2.10, zt + 2.50, fabric, n=16)
    put(by, "ฝักบัว เตียงอาบแดด ร่ม", "pool_equip", "IfcFurnishingElement",
        "ฝักบัวอาบน้ำภายนอก เตียงอาบแดด 2 ตัว ร่มสนามพร้อมฐาน")
    return out


def lawn_hole(data):
    """(x0, y0, x1, y1) of the deck — no grass under it (wanic_mep's lawn)."""
    L = layout(data)
    return L["deck"] if L else None
