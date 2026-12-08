# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""โรงจอดรถแยกจากตัวอาคาร — the owner, 8 Dec «บ้านทุกทรงให้เพิ่มเติมโรงจอดรถ โดยถามผู้ใช้ว่าต้องการโรงจอดรถ
หรือไม่ แยกออกจากตัวอาคาร» · «คุณออกแบบโรงจอดรถมาได้เลย สวย ๆ».

A modern free-standing car port beside the house (on its right, its front in line with the house's
front, clear of the house's eave), whatever the house's roof:

- a concrete floor 0.10 m on compacted sand, two wheel stops per car;
- steel box columns 100×100×3.2 mm on pad footings 0.80 × 0.80 × 0.20 m, 0.80 m down — two rows along
  the depth (three for two cars), set 0.50 m in from the front and back so the roof floats past them;
- sloped beams 150×50×3.2 mm on each row, C-purlins 75×45×15×2.3 mm @ ≤ 0.80 m across them;
- a nearly flat lean-to (5°) of metal sheet with insulation, high at the front, draining to the back into
  a box gutter and a downpipe;
- a slim light fascia all round (the clean line of the modern houses), the frame dark;
- a screen of wood-look slats (ระแนงไม้เทียม) along the back.

Everything is pure: the 3-D and the BOQ read the same numbers (:func:`layout`, :func:`quantities`).
"""
from __future__ import annotations

import math

KINDS = {"none": "ไม่มีโรงจอดรถ", "1": "โรงจอดรถแยกจากตัวอาคาร 1 คัน (3.50 × 6.00 ม.)",
         "2": "โรงจอดรถแยกจากตัวอาคาร 2 คัน (6.00 × 6.00 ม.)"}
SIZE = {"1": (3.50, 6.00), "2": (6.00, 6.00)}
SIDES = {"right": "ด้านขวาของบ้าน", "left": "ด้านซ้ายของบ้าน"}
TAG = "โรงจอดรถ"             # every BOQ line of the car port carries it (BOQ แยกรายอาคาร)
CLEAR = 1.00                 # from the house's eave to the car port's roof edge
OVER = 0.30                  # the car port's roof past its frame, every side
SET_IN = 0.50                # the columns in from the front and the back
PITCH = 5.0
SLAB_T = 0.10
CLEAR_H = 2.50               # under the beams at the low (back) end
COL = (0.10, 0.0032)         # box 100×100×3.2
BEAM = (0.15, 0.05, 0.0032)  # box 150×50×3.2
PURLIN_H, PURLIN_KG, PURLIN_SP = 0.075, 3.25, 0.80
FOOT = (0.80, 0.20, 0.80)    # side, thickness, depth to its underside
FASCIA_H = 0.30
SLAT = (0.10, 0.03, 0.02)    # height, gap, thickness

SHEET_TEXT = "หลังคาโรงจอดรถ เหล็กรีดลอน (Metal Sheet) 0.47 มม. บุฉนวนกันความร้อน PU"
FRAME_TEXT = "โครงโรงจอดรถ เหล็กกล่อง (เสา 100×100×3.2 · คาน 150×50×3.2) + แป C 75×45×15×2.3 ทาสีกันสนิม + สีจริง"
FASCIA_TEXT = "เชิงชายโรงจอดรถ แผ่นไฟเบอร์ซีเมนต์เรียบ สูง 0.30 ม. ทาสี"
SLAT_TEXT = "ผนังระแนงไม้เทียม (ไฟเบอร์ซีเมนต์ลายไม้) 0.10 ม. เว้นร่อง 3 ซม. ด้านหลังโรงจอดรถ พร้อมโครงคร่าว"
MESH_TEXT = "ตะแกรงเหล็กสำเร็จรูป (Wire Mesh) Ø 4 มม. @ 0.20 ม."
STOP_TEXT = "กันล้อคอนกรีตสำเร็จรูป"


def kind_of(data) -> str:
    k = str(((data or {}).get("settings") or {}).get("carport") or "none")
    return k if k in KINDS else "none"


def side_of(data) -> str:
    v = str(((data or {}).get("settings") or {}).get("carport_side") or "right")
    return v if v in SIDES else "right"


def box_kg(b, h, t) -> float:
    """Weight of a steel box b × h × t (m) per metre."""
    return 7850.0 * (2 * (b + h) - 4 * t) * t


def layout(data) -> dict | None:
    """Where the car port stands and its frame: None when there is none (or the plan has no rooms, or it
    already has a car port room of its own — มินิมอล ชุดที่ 3)."""
    k = kind_of(data)
    if k == "none":
        return None
    from core import wanic_building as B
    floors = (data or {}).get("floors") or []
    rooms = [r for f in floors[:1] for r in (f.get("rooms") or [])]
    if not rooms or any(str(r.get("name", "")).startswith(("ที่จอดรถ", "โรงจอดรถ")) for r in rooms):
        return None
    s = B.settings_of(data)
    hx0 = min(float(r["x"]) for r in rooms)
    hx1 = max(float(r["x"]) + float(r["w"]) for r in rooms)
    hy0 = min(float(r["y"]) for r in rooms)
    W, D = SIZE[k]
    ov_house = float(s.get("overhang") or 0.0) if s.get("roof", "gable") != "none" else 0.0
    side = side_of(data)
    x0 = (hx1 + ov_house + CLEAR + OVER) if side == "right" else (hx0 - ov_house - CLEAR - OVER - W)
    y0 = hy0
    tan = math.tan(math.radians(PITCH))
    xs = [x0 + COL[0] / 2, x0 + W - COL[0] / 2]
    if W > 4.0:
        xs.insert(1, x0 + W / 2)
    ys = [y0 + SET_IN, y0 + D - SET_IN]
    # the top of the beams at the back column row: the clear height under them + the beam
    z_back = SLAB_T + CLEAR_H + BEAM[0]

    def beam_top(y):                                  # high at the front (y0), falling to the back
        return z_back + (ys[1] - y) * tan
    return {"kind": k, "x0": x0, "y0": y0, "W": W, "D": D, "xs": xs, "ys": ys, "tan": tan,
            "beam_top": beam_top, "cars": int(k), "side": side, "house_x": (hx0, hx1)}


def quantities(data) -> dict | None:
    L = layout(data)
    if L is None:
        return None
    W, D, xs, ys = L["W"], L["D"], L["xs"], L["ys"]
    n_col = len(xs) * len(ys)
    col_h = sum(L["beam_top"](y) - BEAM[0] - SLAB_T for y in ys) * len(xs)
    beam_len = (D + 2 * OVER - 0.10) / math.cos(math.radians(PITCH)) * len(xs)
    n_pur = int(math.ceil((D + 2 * OVER - 0.10) / PURLIN_SP)) + 1
    pur_len = n_pur * (W + 2 * OVER - 0.04)
    kg = (col_h * box_kg(COL[0], COL[0], COL[1]) + beam_len * box_kg(BEAM[0], BEAM[1], BEAM[2])
          + pur_len * PURLIN_KG)
    sheet = (W + 2 * OVER) * (D + 2 * OVER) / math.cos(math.radians(PITCH))
    fascia = 2 * (W + 2 * OVER) + 2 * (D + 2 * OVER) / math.cos(math.radians(PITCH))
    slat_h = 2.40 - 0.30
    return {"cars": L["cars"], "W": W, "D": D, "cols": n_col,
            "dig": n_col * (FOOT[0] + 0.2) ** 2 * FOOT[2],
            "conc_foot": n_col * FOOT[0] ** 2 * FOOT[1],
            "conc_ped": n_col * 0.25 ** 2 * (FOOT[2] - FOOT[1] + SLAB_T),
            "form": n_col * (4 * FOOT[0] * FOOT[1] + 4 * 0.25 * (FOOT[2] - FOOT[1])),
            "slab": W * D * SLAB_T, "slab_area": W * D, "sand": W * D * 0.05,
            "steel_kg": kg * 1.05, "sheet": sheet, "fascia": fascia,
            "gutter": W + 2 * OVER, "downpipe": L["beam_top"](ys[1]) + 0.10,
            "slats": (W - 0.10) * slat_h, "stops": 2 * L["cars"],
            # the bars: a DB12 @ 0.15 mat each way in every footing, 4-DB12 in every pedestal
            "db12_m": n_col * (2 * (int(FOOT[0] / 0.15) + 1) * (FOOT[0] - 0.10 + 0.20)
                               + 4 * (FOOT[2] - FOOT[1] + SLAB_T + 0.30)),
            "rb6_m": n_col * 4 * 0.25 * 4, "mesh": W * D}


def members(data) -> list:
    """The car port as 3-D groups (part «structure», kind «carport»), the ground at −floor_lift as the
    building's (``B.build`` lifts them with the rest)."""
    from core import wanic_building as B
    L = layout(data)
    if L is None:
        return []
    gz = -B.floor_lift(B.settings_of(data))
    x0, y0, W, D, xs, ys, tan, top = L["x0"], L["y0"], L["W"], L["D"], L["xs"], L["ys"], L["tan"], L["beam_top"]
    conc = {"color": (0.80, 0.79, 0.76)}
    floor = {"color": (0.72, 0.71, 0.68)}
    steel = {"color": (0.16, 0.17, 0.19)}
    sheet = {"color": (0.30, 0.32, 0.35)}
    white = {"color": (0.94, 0.94, 0.92)}
    wood = {"color": (0.70, 0.48, 0.30), "mat": "ไม้เทียมลายไม้"}
    pvc = {"color": (0.90, 0.90, 0.88)}
    out = []
    size = f"{W:.2f} × {D:.2f} ม."
    info = [("ชนิด", KINDS[L["kind"]]), ("ขนาด", size),
            ("ตำแหน่ง", f"แยกจากตัวอาคาร ห่างชายคาบ้าน {CLEAR:.2f} ม.")]

    def put(bx, name, ifc, what):
        g = bx.group(f"{name} · โรงจอดรถ {size}", "structure", "carport", "โรงจอดรถ", ifc)
        if g is not None:
            B._tag(g, "structure", "carport", "โรงจอดรถ", info + [("ส่วน", what)], key=name)
            out.append(g)
    # the floor, its footings and the wheel stops
    fb = B._Boxes((x0, y0), (1.0, 0.0), gz)
    for x in xs:
        for y in ys:
            dx, dy = x - x0, y - y0
            fb.box(dx - FOOT[0] / 2, dx + FOOT[0] / 2, dy - FOOT[0] / 2, dy + FOOT[0] / 2,
                   -FOOT[2], -FOOT[2] + FOOT[1], conc)
            fb.box(dx - 0.125, dx + 0.125, dy - 0.125, dy + 0.125, -FOOT[2] + FOOT[1], 0.0, conc)
    fb.box(0.0, W, 0.0, D, 0.0, SLAB_T, floor)
    for c in range(L["cars"]):
        cx = W / L["cars"] * (c + 0.5)
        for side in (-1, 1):
            a = cx + side * 0.55
            fb.box(a - 0.30, a + 0.30, D - 1.00, D - 0.85, SLAB_T, SLAB_T + 0.10, conc)
    put(fb, "พื้นคอนกรีตและฐานราก", "IfcSlab", "พื้น คสล. หนา 0.10 ม. ฐานรากเสา 0.80×0.80×0.20 ม. กันล้อ")
    # the steel frame: columns, sloped beams, purlins
    sb = B._Boxes((x0, y0), (1.0, 0.0), gz)
    c2 = COL[0] / 2
    for x in xs:
        for y in ys:
            dx, dy = x - x0, y - y0
            sb.box(dx - 0.10, dx + 0.10, dy - 0.10, dy + 0.10, SLAB_T, SLAB_T + 0.01, steel)   # base plate
            sb.box(dx - c2, dx + c2, dy - c2, dy + c2, SLAB_T, top(y) - BEAM[0], steel)
    bm = B._Boxes((x0, y0), (0.0, 1.0), gz)               # s along the depth, d = −x from x0
    a0, a1 = -OVER + 0.05, D + OVER - 0.05
    for x in xs:
        d_ = -(x - x0)
        bm.prism([(a0, top(y0 + a0) - BEAM[0]), (a1, top(y0 + a1) - BEAM[0]),
                  (a1, top(y0 + a1)), (a0, top(y0 + a0))], d_ - BEAM[1] / 2, d_ + BEAM[1] / 2, steel)
    n_pur = int(math.ceil((a1 - a0) / PURLIN_SP))
    for i in range(n_pur + 1):
        a = a0 + (a1 - a0) * i / n_pur
        a = min(max(a, a0 + 0.03), a1 - 0.03)
        z = top(y0 + a)
        bm.prism([(a - 0.0225, z), (a + 0.0225, z), (a + 0.0225, z + PURLIN_H), (a - 0.0225, z + PURLIN_H)],
                 -(W + OVER) + 0.02, OVER - 0.02, steel)
    put(sb, "เสาเหล็กกล่อง", "IfcColumn", "เสาเหล็กกล่อง 100×100×3.2 มม. บนเพลทฐานเสา")
    put(bm, "คานและแปเหล็ก", "IfcBeam", "คานเหล็กกล่อง 150×50×3.2 มม. แป C 75×45×15×2.3 มม.")
    # the roof sheet on the purlins
    rf = B._Boxes((x0, y0), (0.0, 1.0), gz)
    e0, e1 = -OVER, D + OVER
    z0_, z1_ = top(y0 + e0) + PURLIN_H, top(y0 + e1) + PURLIN_H
    rf.prism([(e0, z0_), (e1, z1_), (e1, z1_ + 0.03), (e0, z0_ + 0.03)], -(W + OVER), OVER, sheet)
    # the box gutter along the back edge and its downpipe
    rf.box(e1 - 0.02, e1 + 0.12, -(W + OVER), OVER, z1_ - 0.12, z1_ - 0.10, pvc)
    for d_ in (-(W + OVER), OVER - 0.01):
        rf.box(e1 - 0.02, e1 + 0.12, d_, d_ + 0.01, z1_ - 0.12, z1_ + 0.02, pvc)
    rf.box(e1 + 0.10, e1 + 0.12, -(W + OVER), OVER, z1_ - 0.12, z1_ + 0.02, pvc)
    put(rf, "หลังคาเมทัลชีทและรางน้ำ", "IfcRoof", SHEET_TEXT)
    dpx = x0 + W + OVER - 0.15 if L["side"] == "right" else x0 - OVER + 0.15
    dp = B._Boxes((dpx, y0 + e1 + 0.05), (1.0, 0.0), gz)
    dp.frustum(0.0, 0.0, 0.04, 0.04, 0.04, 0.04, SLAB_T - 0.10, z1_ - 0.12, pvc, n=12)
    put(dp, "ท่อลงน้ำ PVC Ø3\"", "IfcPipeSegment", "ท่อลงน้ำ PVC Ø 3\" พร้อมแคลมป์")
    # the fascia all round: level along the front and the back, sloped along the sides
    fa = B._Boxes((x0, y0), (1.0, 0.0), gz)
    zt0, zt1 = z0_ + 0.06, z1_ + 0.06
    fa.box(-OVER - 0.02, W + OVER + 0.02, -OVER - 0.02, -OVER, zt0 - FASCIA_H, zt0, white)
    side = B._Boxes((x0, y0), (0.0, 1.0), gz)
    for d_ in (OVER, -(W + OVER) - 0.02):
        side.prism([(e0, zt0 - FASCIA_H), (e1, zt1 - FASCIA_H), (e1, zt1), (e0, zt0)], d_, d_ + 0.02, white)
    put(fa, "เชิงชายหน้า", "IfcCovering", FASCIA_TEXT)
    put(side, "เชิงชายข้าง", "IfcCovering", FASCIA_TEXT)
    # the slat screen along the back, between the outer columns, just in front of the back row
    sc = B._Boxes((x0, y0), (1.0, 0.0), gz)
    yb = ys[1] - y0 - c2 - 0.03
    z = 0.30
    while z + SLAT[0] <= 2.40 + 1e-6:
        sc.box(0.05, W - 0.05, yb - SLAT[2], yb, z, z + SLAT[0], wood)
        z += SLAT[0] + SLAT[1]
    put(sc, "ผนังระแนงไม้เทียม", "IfcCovering", SLAT_TEXT)
    return out
