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
         "2": "โรงจอดรถแยกจากตัวอาคาร 2 คัน (6.00 × 6.00 ม.)",
         "3": "โรงจอดรถแยกจากตัวอาคาร 3 คัน (8.50 × 6.00 ม.)"}
SIZE = {"1": (3.50, 6.00), "2": (6.00, 6.00), "3": (8.50, 6.00)}
BAY = 3.00                   # the most between two rows of columns (the purlins' span)
#: the house roofs a gable car port goes with (the rest — มินิมอล, เพิง — take a lean-to like the house's)
GABLE_HOUSES = ("hip", "gable", "manila", "thai", "double", "nordic")
STYLES = {"shed": "เพิงลาดเดียว (ตามหลังคาบ้าน)", "gable": "หลังคาจั่ว (ตามหลังคาบ้าน)"}
GABLE_PITCH = (15.0, 30.0)   # a gable car port: the house's pitch within these
SIDES = {"right": "ด้านขวาของบ้าน", "left": "ด้านซ้ายของบ้าน"}
TAG = "โรงจอดรถ"             # every BOQ line of the car port carries it (BOQ แยกรายอาคาร)
GAP = 4.50                   # from the house wall to the car port floor (owner, 8 Dec «ระยะห่างประมาณ 4-5 เมตร»)
GAP_RANGE = (1.50, 10.0)
CLEAR = 1.00                 # the least from the house's eave to the car port's roof edge
OVER = 0.30                  # the car port's roof past its frame, every side
SET_IN = 0.50                # the columns in from the front and the back
PITCH = 5.0
SLAB_T = 0.10
CLEAR_H = 2.50               # under the beams at the low (back) end
COL = (0.10, 0.0032)         # box 100×100×3.2
BEAM = (0.15, 0.05, 0.0032)  # box 150×50×3.2
PURLIN_H, PURLIN_KG, PURLIN_SP = 0.075, 3.25, 0.80
#: the least footing thickness: ACI 318-19 13.3.1.2 — a footing on soil at least 150 mm of concrete above its
#: bottom bars: cover 75 + the 2-way mesh DB12 (2 × 12) + 150 = 249 → 0.25 ม. (owner 25 Dec, the permit set:
#: the car port's 0.20 ม. footing had only 10 ซม. above its mesh)
FOOT_T_MIN = 0.25
FOOT = (0.80, FOOT_T_MIN, 0.80)    # side, thickness, depth to its underside (the least; «แก้ไขให้ผ่าน» grows it)
FOOT_MAX = (2.00, 0.40, 1.50)


#: the column sizes «แก้ไขให้ผ่าน» steps through (owner 22 Dec «เสริมเหล็ก … หรือ ขยายหน้าตัด … ให้ถูกต้อง»): box side,
#: wall (m) — มอก. 107 square tubes, lightest first
COL_SIZES = ((0.10, 0.0032), (0.10, 0.0040), (0.10, 0.0045), (0.125, 0.0032), (0.15, 0.0045), (0.15, 0.0060))


def col(data) -> tuple:
    """(side, wall) of the car port's box columns: settings['carport_col'] when the auto design (or the user)
    set it, else COL."""
    v = ((data or {}).get("settings") or {}).get("carport_col")
    try:
        a, t = (float(x) for x in v)
        return (min(max(a, 0.075), 0.30), min(max(t, 0.0023), 0.012))
    except (TypeError, ValueError):
        return COL


def col_label(c) -> str:
    return f"□ {c[0] * 1000:g}×{c[0] * 1000:g}×{c[1] * 1000:g}"


def foot(data) -> tuple:
    """(side, thickness, depth) of the car port's footings: settings['carport_foot'] when the auto
    design (or the user) set it (owner, 16 Dec «แก้ไขให้ผ่าน … ออโต้»), else FOOT."""
    v = ((data or {}).get("settings") or {}).get("carport_foot")
    try:
        a, t, d = (float(x) for x in v)
        t = max(t, FOOT_T_MIN)
        return (max(a, 0.5), t, max(d, t + 0.3))
    except (TypeError, ValueError):
        return FOOT
FASCIA_H = 0.30
SLAT = (0.10, 0.03, 0.02)    # height, gap, thickness

SHEET_TEXT = "หลังคาโรงจอดรถ เหล็กรีดลอน (Metal Sheet) 0.47 มม. บุฉนวนกันความร้อน PU"
FRAME_TEXT = "โครงโรงจอดรถ เหล็กกล่อง (เสา 100×100×3.2 · คาน 150×50×3.2) + แป C 75×45×15×2.3 ทาสีกันสนิม + สีจริง"
FRAME_TEXT_GABLE = ("โครงโรงจอดรถ เสาเหล็กกล่อง 100×100×3.2 · คานจั่วเหล็ก H 150×75×5×7 + แป C 75×45×15×2.3 "
                    "ทาสีกันสนิม + สีจริง")
BEAM_GABLE = (0.15, 0.075, 13.58)                      # H 150×75×5×7: height, flange, kg/m
FASCIA_TEXT = "เชิงชายโรงจอดรถ แผ่นไฟเบอร์ซีเมนต์เรียบ สูง 0.30 ม. ทาสี"
SLAT_TEXT = "ผนังระแนงไม้เทียม (ไฟเบอร์ซีเมนต์ลายไม้) 0.10 ม. เว้นร่อง 3 ซม. ด้านหลังโรงจอดรถ พร้อมโครงคร่าว"
MESH_TEXT = "ตะแกรงเหล็กสำเร็จรูป (Wire Mesh) Ø 4 มม. @ 0.20 ม."
STOP_TEXT = "กันล้อคอนกรีตสำเร็จรูป"
#: ทางลาดรถขึ้น (owner, 9 Dec «ให้มีสโลบ ทางรถขึ้นไปจอดด้วย»): a concrete wedge the car port's full width at
#: its drive-in edge, from the floor's top down to the ground at 1 : RAMP_RUN
RAMP_RUN = 8.0
RAMP_MIN = 0.80
RAMP_TEXT = "ทางลาดรถขึ้น คอนกรีตเสริมตะแกรงเหล็ก ผิวขูดกันลื่น"


def kind_of(data) -> str:
    k = str(((data or {}).get("settings") or {}).get("carport") or "none")
    return k if k in KINDS else "none"


def side_of(data) -> str:
    v = str(((data or {}).get("settings") or {}).get("carport_side") or "right")
    return v if v in SIDES else "right"


def gap_of(data) -> float:
    """The clear gap house wall → car port floor (settings «carport_gap», default 4.50 m)."""
    try:
        v = float(((data or {}).get("settings") or {}).get("carport_gap") or GAP)
    except (TypeError, ValueError):
        v = GAP
    return min(max(v, GAP_RANGE[0]), GAP_RANGE[1])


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
    off = max(gap_of(data), ov_house + CLEAR + OVER)  # never under the house eave
    x0 = (hx1 + off) if side == "right" else (hx0 - off - W)
    y0 = hy0
    # in keeping with the house (owner, 8 Dec «โรงจอดรถให้กลมกลืนกับทรงหลังคาบ้าน»): its roof form, pitch,
    # colours and fascia
    style = "gable" if s.get("roof") in GABLE_HOUSES else "shed"
    hp = float(s.get("pitch") or PITCH)
    pitch = (min(max(hp, GABLE_PITCH[0]), GABLE_PITCH[1]) if style == "gable"
             else min(max(hp, PITCH), 10.0))
    tan = math.tan(math.radians(pitch))
    from core.wanic_catalog import COLORS, tile_color
    mini = bool(s.get("minimal"))
    look = {"roof": tuple(tile_color(s)), "fascia": tuple(COLORS["fascia"]),
            "frame": tuple(COLORS["white"]) if mini else (0.16, 0.17, 0.19),
            "wood": (0.80, 0.60, 0.40) if mini else (0.70, 0.48, 0.30)}
    fascia_h = max(FASCIA_H, float(s.get("fascia_h") or 0.0)) if mini else FASCIA_H
    # rows of columns across the width: two for one car, then one more every ≤ 3.00 m (the purlins' span)
    c_ = col(data)
    n_bay = 1 if W <= 4.0 else int(math.ceil((W - c_[0]) / BAY - 1e-9))
    a, b = x0 + c_[0] / 2, x0 + W - c_[0] / 2
    xs = [a + (b - a) * i / n_bay for i in range(n_bay + 1)]
    ys = [y0 + SET_IN, y0 + D - SET_IN]
    # the top of the beams at the back column row: the clear height under them + the beam
    z_back = SLAB_T + CLEAR_H + BEAM[0]

    ym = y0 + D / 2
    half = (ys[1] - ys[0]) / 2

    def beam_top(y):
        if style == "gable":                          # the ridge across the middle, eaves front and back
            return z_back + (half - abs(y - ym)) * tan
        return z_back + (ys[1] - y) * tan             # high at the front (y0), falling to the back
    return {"gap": abs((x0 - hx1) if side == "right" else (hx0 - x0 - W)), "kind": k, "x0": x0, "y0": y0, "W": W, "D": D, "xs": xs, "ys": ys, "tan": tan,
            "beam_top": beam_top, "cars": int(k), "side": side, "house_x": (hx0, hx1),
            "style": style, "pitch": pitch, "look": look, "fascia_h": fascia_h,
            # the points along the depth where the roof turns (from the front edge, 0 at y0)
            "breaks": [D / 2] if style == "gable" else [],
            # a gable's beams span the slope at up to 30°: the deeper H 150×75 (the lean-to's box 150×50)
            "beam_lbl": "H 150×75×5×7" if style == "gable" else "▭ 150×50×3.2",
            "beam_b": BEAM_GABLE[1] if style == "gable" else BEAM[1],
            "beam_kg": BEAM_GABLE[2] if style == "gable" else box_kg(BEAM[0], BEAM[1], BEAM[2]),
            "col": c_, "col_lbl": col_label(c_),
            "frame_text": (FRAME_TEXT_GABLE if style == "gable" else FRAME_TEXT).replace(
                "100×100×3.2", col_label(c_)[2:])}


def profile(L) -> list:
    """[(b, z)] the top of the beams along the depth, edge to edge (b from the front wall line)."""
    bs = [-OVER] + list(L["breaks"]) + [L["D"] + OVER]
    return [(b, L["beam_top"](L["y0"] + b)) for b in bs]


def quantities(data) -> dict | None:
    L = layout(data)
    F_ = foot(data)
    if L is None:
        return None
    W, D, xs, ys = L["W"], L["D"], L["xs"], L["ys"]
    n_col = len(xs) * len(ys)
    col_h = sum(L["beam_top"](y) - BEAM[0] - SLAB_T for y in ys) * len(xs)
    cosp = math.cos(math.radians(L["pitch"]))
    gable = L["style"] == "gable"
    beam_len = (D + 2 * OVER - 0.10) / cosp * len(xs)
    n_pur = int(math.ceil((D + 2 * OVER - 0.10) / PURLIN_SP)) + 1
    pur_len = n_pur * (W + 2 * OVER - 0.04)
    kg = (col_h * box_kg(L["col"][0], L["col"][0], L["col"][1]) + beam_len * L["beam_kg"]
          + pur_len * PURLIN_KG)
    sheet = (W + 2 * OVER) * (D + 2 * OVER) / cosp
    fascia = 2 * (W + 2 * OVER) + 2 * (D + 2 * OVER) / cosp
    slat_h = 2.40 - 0.30
    return {"cars": L["cars"], "W": W, "D": D, "cols": n_col,
            "dig": n_col * (F_[0] + 0.2) ** 2 * F_[2],
            "conc_foot": n_col * F_[0] ** 2 * F_[1],
            "conc_ped": n_col * 0.25 ** 2 * (F_[2] - F_[1] + SLAB_T),
            "form": n_col * (4 * F_[0] * F_[1] + 4 * 0.25 * (F_[2] - F_[1])),
            "slab": W * D * SLAB_T, "slab_area": W * D, "sand": W * D * 0.05,
            "steel_kg": kg * 1.05, "sheet": sheet, "fascia": fascia,
            "gutter": (W + 2 * OVER) * (2 if gable else 1),
            "downpipe": (L["beam_top"](L["y0"] + D + OVER) + 0.10) * (2 if gable else 1),
            "slats": (W - 0.10) * slat_h, "stops": 2 * L["cars"],
            # the bars: the cutting list's own pieces (bar_pieces)
            "db12_m": sum(p["length"] * p["count"] for p in bar_pieces(data) if p["bar"].d == 12),
            "rb6_m": sum(p["length"] * p["count"] for p in bar_pieces(data) if p["bar"].d == 6),
            "mesh": W * D}


FOOT_BARS, PED_BARS, PED_TIES = "DB12@0.15", "4-DB12", "RB6@0.15"
PED = 0.25                   # the pedestal under each column, square


def bar_pieces(data) -> list:
    """The bars of the car port's footings and pedestals (the cutting list, the BOQ and the drawing read
    them): a DB12 @ 0.15 mat each way bent up at both ends, 4-DB12 in the pedestal with a foot on the mat
    and the anchor bolts' plate on top, RB6 ties @ 0.15."""
    L = layout(data)
    F_ = foot(data)
    if L is None:
        return []
    from core import wanic_rc as R
    n_col = len(L["xs"]) * len(L["ys"])
    cv, cv_p = 0.075, 0.04
    mesh, main, tie = R.parse_bar(FOOT_BARS), R.parse_bar(PED_BARS), R.parse_bar(PED_TIES)
    up = F_[1] - 2 * cv + 0.10
    n_mesh = int((F_[0] - 2 * cv) / mesh.s + 1e-9) + 1
    h_ped = F_[2] - F_[1] + SLAB_T
    leg = 0.20
    n_tie = int(h_ped / tie.s) + 1
    return [
        {"label": "ตะแกรงฐานราก แนว X", "bar": mesh, "shape": "งอขึ้น 2 ปลาย",
         "length": F_[0] - 2 * cv + 2 * up, "count": n_mesh * n_col},
        {"label": "ตะแกรงฐานราก แนว Y", "bar": mesh, "shape": "งอขึ้น 2 ปลาย",
         "length": F_[0] - 2 * cv + 2 * up, "count": n_mesh * n_col},
        {"label": "เหล็กยืนตอม่อ", "bar": main, "shape": f"งอฉาก {leg:.2f} ม. ที่ฐาน",
         "length": h_ped - cv - cv_p + leg, "count": main.n * n_col},
        {"label": "ปลอกตอม่อ", "bar": tie, "shape": "ปลอกปิด ขอ 135°",
         "length": 4 * (PED - 2 * cv_p) + 2 * 0.075, "count": n_tie * n_col},
    ]


def ramps(data) -> list:
    """Every car ramp of the plan: {"x0", "y0", "x1", "y1" (the wedge in plan), "rise", "dir" (outward, a
    unit plan vector), "edge" (its high edge's length), "len"} — the free-standing car port's front edge,
    and the open drive-in edge of a car port room of the ground floor (D28 · มินิมอล ชุดที่ 3)."""
    from core import wanic_building as B
    out = []

    def add(x0, y0, x1, y1, side, rise):
        L_ = max(rise * RAMP_RUN, RAMP_MIN)
        if side == "front":
            r = (x0, y0 - L_, x1, y0, (0.0, -1.0), x1 - x0)
        elif side == "back":
            r = (x0, y1, x1, y1 + L_, (0.0, 1.0), x1 - x0)
        elif side == "left":
            r = (x0 - L_, y0, x0, y1, (-1.0, 0.0), y1 - y0)
        else:
            r = (x1, y0, x1 + L_, y1, (1.0, 0.0), y1 - y0)
        out.append({"x0": r[0], "y0": r[1], "x1": r[2], "y1": r[3], "dir": r[4], "edge": r[5],
                    "rise": rise, "len": L_, "side": side})
    L = layout(data)
    if L is not None:
        add(L["x0"], L["y0"], L["x0"] + L["W"], L["y0"] + L["D"], "front", SLAB_T)
    floors = (data or {}).get("floors") or []
    rooms = list((floors[0].get("rooms") or [])) if floors else []
    s = B.settings_of(data)
    rise = B.CARPORT_ABOVE if B.floor_lift(s) - B.CARPORT_ABOVE > 0.05 else B.floor_lift(s)
    for rm in rooms:
        if not B.is_parking(rm) or rise < 0.02:
            continue
        x0, y0 = float(rm["x"]), float(rm["y"])
        x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
        others = [r_ for r_ in rooms if r_ is not rm]

        def free(side):                       # no other room along the whole of that edge
            n = 8
            for k in range(n):
                t_ = (k + 0.5) / n
                px, py = {"front": (x0 + (x1 - x0) * t_, y0 - 0.05), "back": (x0 + (x1 - x0) * t_, y1 + 0.05),
                          "left": (x0 - 0.05, y0 + (y1 - y0) * t_),
                          "right": (x1 + 0.05, y0 + (y1 - y0) * t_)}[side]
                if any(float(o["x"]) < px < float(o["x"]) + float(o["w"])
                       and float(o["y"]) < py < float(o["y"]) + float(o["d"]) for o in others):
                    return False
            return True
        # a car drives in along the room's length: its short edges first, the front before the back
        long_y = (y1 - y0) >= (x1 - x0)
        order = ("front", "back", "left", "right") if long_y else ("left", "right", "front", "back")
        side = next((sd for sd in order if free(sd)), None)
        if side:
            add(x0, y0, x1, y1, side, rise)
    return out


def ramp_volume(data) -> float:
    return sum(r["edge"] * r["len"] * r["rise"] / 2 for r in ramps(data))


def ramp_members(data) -> list:
    """The car ramps as 3-D groups (part «structure», kind «carport»), the ground at −floor_lift."""
    from core import wanic_building as B
    gz = -B.floor_lift(B.settings_of(data))
    out = []
    conc = {"color": (0.74, 0.73, 0.70), "mat": "คอนกรีต"}
    for i, r in enumerate(ramps(data)):
        # s outward from the high edge, d along it
        if r["side"] == "front":                       # d runs along n = (−u_y, u_x)
            p0, u = (r["x0"], r["y1"]), (0.0, -1.0)
        elif r["side"] == "back":
            p0, u = (r["x1"], r["y0"]), (0.0, 1.0)
        elif r["side"] == "left":
            p0, u = (r["x1"], r["y1"]), (-1.0, 0.0)
        else:
            p0, u = (r["x0"], r["y0"]), (1.0, 0.0)
        bx = B._Boxes(p0, u, gz)
        bx.prism([(0.0, 0.0), (r["len"], 0.0), (0.0, r["rise"])], 0.0, r["edge"], conc)
        name = f"ทางลาดรถขึ้น {r['edge']:.2f} × {r['len']:.2f} ม."
        g = bx.group(name, "structure", "carport", "ทางลาดรถขึ้น", "IfcRamp")
        if g is None:
            continue
        B._tag(g, "structure", "carport", "ทางลาดรถขึ้น",
               [("ชนิด", RAMP_TEXT), ("ขนาด", f"กว้าง {r['edge']:.2f} ม. ยาว {r['len']:.2f} ม."),
                ("ความสูง", f"{r['rise']:.2f} ม. (ลาด 1 : {r['len'] / r['rise']:.0f})")], key=f"ramp{i}")
        out.append(g)
    return out


def members(data) -> list:
    """The car port as 3-D groups (part «structure», kind «carport»), the ground at −floor_lift as the
    building's (``B.build`` lifts them with the rest)."""
    from core import wanic_building as B
    L = layout(data)
    F_ = foot(data)
    if L is None:
        return []
    gz = -B.floor_lift(B.settings_of(data))
    x0, y0, W, D, xs, ys, tan, top = L["x0"], L["y0"], L["W"], L["D"], L["xs"], L["ys"], L["tan"], L["beam_top"]
    conc = {"color": (0.80, 0.79, 0.76)}
    floor = {"color": (0.72, 0.71, 0.68)}
    lk = L["look"]                                     # the house's own colours
    steel = {"color": lk["frame"]}
    sheet = {"color": lk["roof"]}
    white = {"color": lk["fascia"]}
    wood = {"color": lk["wood"], "mat": "ไม้เทียมลายไม้"}
    pvc = {"color": (0.90, 0.90, 0.88)}
    out = []
    size = f"{W:.2f} × {D:.2f} ม."
    info = [("ชนิด", KINDS[L["kind"]]), ("ขนาด", size),
            ("ตำแหน่ง", f"แยกจากตัวอาคาร ห่างผนังบ้าน {L['gap']:.2f} ม.")]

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
            fb.box(dx - F_[0] / 2, dx + F_[0] / 2, dy - F_[0] / 2, dy + F_[0] / 2,
                   -F_[2], -F_[2] + F_[1], conc)
            fb.box(dx - 0.125, dx + 0.125, dy - 0.125, dy + 0.125, -F_[2] + F_[1], 0.0, conc)
    fb.box(0.0, W, 0.0, D, 0.0, SLAB_T, floor)
    for c in range(L["cars"]):
        cx = W / L["cars"] * (c + 0.5)
        for side in (-1, 1):
            a = cx + side * 0.55
            fb.box(a - 0.30, a + 0.30, D - 1.00, D - 0.85, SLAB_T, SLAB_T + 0.10, conc)
    put(fb, "พื้นคอนกรีตและฐานราก", "IfcSlab", "พื้น คสล. หนา 0.10 ม. ฐานรากเสา 0.80×0.80×0.20 ม. กันล้อ")
    # the steel frame: columns, sloped beams, purlins
    sb = B._Boxes((x0, y0), (1.0, 0.0), gz)
    c2 = L["col"][0] / 2
    pl = max(0.10, c2 + 0.05)                             # the base plate, 5 cm past the column
    for x in xs:
        for y in ys:
            dx, dy = x - x0, y - y0
            sb.box(dx - pl, dx + pl, dy - pl, dy + pl, SLAB_T, SLAB_T + 0.01, steel)   # base plate
            sb.box(dx - c2, dx + c2, dy - c2, dy + c2, SLAB_T, top(y) - BEAM[0], steel)
    bm = B._Boxes((x0, y0), (0.0, 1.0), gz)               # s along the depth, d = −x from x0
    a0, a1 = -OVER + 0.05, D + OVER - 0.05
    pts = [a0] + list(L["breaks"]) + [a1]               # where the beams turn (the ridge of a gable)
    for x in xs:
        d_ = -(x - x0)
        for p0, p1 in zip(pts, pts[1:]):
            bm.prism([(p0, top(y0 + p0) - BEAM[0]), (p1, top(y0 + p1) - BEAM[0]),
                      (p1, top(y0 + p1)), (p0, top(y0 + p0))], d_ - L["beam_b"] / 2, d_ + L["beam_b"] / 2, steel)
    n_pur = int(math.ceil((a1 - a0) / PURLIN_SP))
    for i in range(n_pur + 1):
        a = a0 + (a1 - a0) * i / n_pur
        a = min(max(a, a0 + 0.03), a1 - 0.03)
        z = top(y0 + a)
        bm.prism([(a - 0.0225, z), (a + 0.0225, z), (a + 0.0225, z + PURLIN_H), (a - 0.0225, z + PURLIN_H)],
                 -(W + OVER) + 0.02, OVER - 0.02, steel)
    put(sb, "เสาเหล็กกล่อง", "IfcColumn", f"เสาเหล็กกล่อง {L['col_lbl'][2:]} มม. บนเพลทฐานเสา")
    put(bm, "คานและแปเหล็ก", "IfcBeam", f"คานเหล็ก {L['beam_lbl']} มม. แป C 75×45×15×2.3 มม.")
    # the roof sheet on the purlins, in the house's roof colour
    rf = B._Boxes((x0, y0), (0.0, 1.0), gz)
    e0, e1 = -OVER, D + OVER
    prof = [(b, z + PURLIN_H) for b, z in profile(L)]
    for (p0, z0p), (p1, z1p) in zip(prof, prof[1:]):
        rf.prism([(p0, z0p), (p1, z1p), (p1, z1p + 0.03), (p0, z0p + 0.03)], -(W + OVER), OVER, sheet)
    z0_, z1_ = prof[0][1], prof[-1][1]
    # the box gutters at the low edges (the back of a lean-to, both eaves of a gable) and their downpipes
    lows = [(e1, z1_, 1.0)] + ([(e0, z0_, -1.0)] if L["style"] == "gable" else [])
    for e, ze, sg in lows:
        a, b = sorted((e - 0.02 * sg, e + 0.12 * sg))
        rf.box(a, b, -(W + OVER), OVER, ze - 0.12, ze - 0.10, pvc)
        for d_ in (-(W + OVER), OVER - 0.01):
            rf.box(a, b, d_, d_ + 0.01, ze - 0.12, ze + 0.02, pvc)
        c, c_ = sorted((e + 0.10 * sg, e + 0.12 * sg))
        rf.box(c, c_, -(W + OVER), OVER, ze - 0.12, ze + 0.02, pvc)
    put(rf, "หลังคาเมทัลชีทและรางน้ำ", "IfcRoof", SHEET_TEXT)
    dpx = x0 + W + OVER - 0.15 if L["side"] == "right" else x0 - OVER + 0.15
    dp = B._Boxes((dpx, y0), (1.0, 0.0), gz)
    for e, ze, sg in lows:
        dp.frustum(0.0, e + 0.05 * sg, 0.04, 0.04, 0.04, 0.04, SLAB_T - 0.10, ze - 0.12, pvc, n=12)
    put(dp, "ท่อลงน้ำ PVC Ø3\"", "IfcPipeSegment", "ท่อลงน้ำ PVC Ø 3\" พร้อมแคลมป์")
    # the fascia all round, as tall and as white as the house's: level along the eaves, following the
    # roof along the sides (the barge boards of a gable)
    fh = L["fascia_h"]
    fa = B._Boxes((x0, y0), (1.0, 0.0), gz)
    fa.box(-OVER - 0.02, W + OVER + 0.02, -OVER - 0.02, -OVER, z0_ + 0.06 - fh, z0_ + 0.06, white)
    if L["style"] == "gable":
        fa.box(-OVER - 0.02, W + OVER + 0.02, D + OVER, D + OVER + 0.02, z1_ + 0.06 - fh, z1_ + 0.06, white)
    side = B._Boxes((x0, y0), (0.0, 1.0), gz)
    for d_ in (OVER, -(W + OVER) - 0.02):
        for (p0, z0p), (p1, z1p) in zip(prof, prof[1:]):
            side.prism([(p0, z0p + 0.06 - fh), (p1, z1p + 0.06 - fh), (p1, z1p + 0.06), (p0, z0p + 0.06)],
                       d_, d_ + 0.02, white)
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


# ---- the structural check (the calc book's chapter «โรงจอดรถ») ---------------------------------
PURLIN_LBL, BEAM_LBL, COL_LBL = "C 75×45×15×2.3", "▭ 150×50×3.2", "□ 100×100×3.2"
ROOF_DL = 8.0                # metal sheet 0.47 mm + PU foam, kg/m² of slope
SLAT_DL = 12.0               # the wood-look slats and their frame, kg/m²
SOIL_W = 1700.0              # backfill over the footings, kg/m³
K_COL = 2.1                  # a column fixed at its base, free to sway at its top (a cantilever)


def fa_steel(kl_r: float, fy: float, E: float) -> float:
    """AISC ASD allowable axial stress (ksc) at a slenderness KL/r."""
    cc = math.sqrt(2 * math.pi ** 2 * E / fy)
    if kl_r <= cc:
        q = kl_r / cc
        return (1 - q * q / 2) * fy / (5 / 3 + 3 * q / 8 - q ** 3 / 8)
    return 12 * math.pi ** 2 * E / (23 * kl_r ** 2)


def checks(data, b_) -> list:
    """Every member of the car port against its strength — purlin, beam, column, footing, the wind's
    lift — as ``wanic_calc.Member`` of the group «carport» (service loads, ASD: Fb = 0.6 Fy, deflection
    L/«defl», AISC column formula, the soil's allowable pressure)."""
    L = layout(data)
    F_ = foot(data)
    if L is None:
        return []
    from core import wanic_calc as C
    Mb = C.Member
    out = []
    fy, E = float(b_["fy_steel"]), float(b_["e_steel"])
    cosp = math.cos(math.radians(L["pitch"]))
    wind = float(b_["wind"])
    q = ROOF_DL + float(b_["ll_roof"]) * cosp                         # kg/m² of slope
    xs, ys, W, D = L["xs"], L["ys"], L["W"], L["D"]
    bay = max(b - a for a, b in zip(xs, xs[1:]))
    lim_d = float(b_["defl"])

    LLT = f"หลังคา {b_['ll_roof']:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · ลม {wind:g} กก./ตร.ม."

    def flexural(name, span, w, sec, what, trib, unit, cant=0.0, dl="", ll=""):
        """A simple span (with an overhang of ``cant`` past each support) under ``w`` kg/m."""
        M = max(w * span ** 2 / 8 - w * cant ** 2 / 2, w * cant ** 2 / 2)
        cap = 0.6 * fy * 1e4 * sec["S"]
        defl = 5 * w * span ** 4 / (384 * E * 1e4 * sec["I"]) if sec["I"] else 1e9
        lim = span / lim_d
        r_m = M / cap if cap else 9.9
        res = C._simple(span, w)
        res.caps = {"M+": cap, "M-": cap, "lab_M": "Ma = 0.6Fy·S", "defl": (defl, lim)}
        m = Mb("carport", name, f"M = {M:,.1f} กก.-ม. · แอ่น {defl * 1000:.1f} มม. (ช่วง {span:.2f} ม.)",
               f"Ma = {cap:,.1f} กก.-ม. · ยอมให้ {lim * 1000:.1f} มม. (L/{lim_d:g})",
               max(r_m, defl / lim if lim else 0.0), f"{what} · น้ำหนัก {w:,.1f} กก./ม. (ASD)", res,
               qty=w / trib if trib else 0.0, qty_unit=unit)
        m.strength = r_m
        m.dl, m.ll = dl, ll
        out.append(m)
        return M
    # purlins: across the rows of columns, every PURLIN_SP
    sp = C.section(PURLIN_LBL)
    wp = q * PURLIN_SP + sp["kg_m"]
    flexural(f"แปโรงจอดรถ {PURLIN_LBL} @ {PURLIN_SP:.2f} ม.", bay, wp, sp,
             f"หลังคา {ROOF_DL:g} + จร {b_['ll_roof']:g} กก./ตร.ม.", PURLIN_SP, "กก./ตร.ม. ของหลังคา",
             dl=f"{ROOF_DL * PURLIN_SP + sp['kg_m']:,.1f} กก./ม. (มุง {ROOF_DL:g} กก./ตร.ม. × {PURLIN_SP:.2f} ม. + แปเอง)",
             ll=f"{b_['ll_roof'] * cosp * PURLIN_SP:,.1f} กก./ม. · " + LLT)
    # beams: along the depth, carrying a bay of roof, overhanging past the columns at both ends
    sb = C.section(L["beam_lbl"])
    span_b = (ys[1] - ys[0]) / cosp
    cant = (SET_IN + OVER) / cosp
    # the width of roof each row of beams carries: half the bays either side, the edge rows the overhang too
    edge = (xs[0] - L["x0"]) + OVER
    tribs = [((b - a) / 2 if a is not None else edge) + ((c - b) / 2 if c is not None else edge)
             for a, b, c in zip([None] + xs[:-1], xs, xs[1:] + [None])]
    trib = max(tribs)
    row = "แถวกลาง" if len(xs) > 2 and tribs.index(trib) not in (0, len(xs) - 1) else "แถวริม"
    wb = q * trib + sp["kg_m"] * trib / PURLIN_SP + sb["kg_m"]
    flexural(f"คานโรงจอดรถ {L['beam_lbl']} ({row})", span_b, wb, sb,
             f"รับหลังคากว้าง {trib:.2f} ม. ยื่นเลยเสา {cant:.2f} ม.", trib, "กก./ตร.ม. ของหลังคา", cant,
             dl=f"{wb - b_['ll_roof'] * cosp * trib:,.1f} กก./ม. (มุง {ROOF_DL:g} กก./ตร.ม. × {trib:.2f} ม. + แป + คานเอง)",
             ll=f"{b_['ll_roof'] * cosp * trib:,.1f} กก./ม. · " + LLT)
    bay_w = trib
    # columns: the beam's reaction, and the wind on the back screen and the fascia as a sway moment
    COL_LBL_ = L["col_lbl"]
    sc = C.section(COL_LBL_)
    P = wb * (span_b + 2 * cant) / 2
    h = L["beam_top"](ys[0]) - BEAM[0] - SLAB_T
    n_col = len(xs) * len(ys)
    H = wind * ((W - 0.10) * (2.40 - 0.30) + (W + 2 * OVER) * L["fascia_h"]) / n_col
    M = H * h
    A = sc["A"] * 1e4
    r = math.sqrt(sc["I"] / sc["A"]) * 100
    klr = K_COL * h * 100 / r
    fa, Fa = P / A, fa_steel(klr, fy, E)
    fb, Fb = M * 100 / (sc["S"] * 1e6), 0.6 * fy
    # กฎกระทรวง 2566 ข้อ 6: D + 0.75L + 0.75W at the plain allowable (fa counts the roof's L as D: safe)
    ratio = max(fa / Fa, fa / Fa + 0.75 * fb / Fb)
    out.append(Mb("carport", f"เสาโรงจอดรถ {COL_LBL_} สูง {h:.2f} ม.",
                  f"P = {P:,.0f} กก. · M ลม = {M:,.0f} กก.-ม. · KL/r = {klr:.0f} (K = {K_COL:g})",
                  f"Fa = {Fa:,.0f} · Fb = {Fb:,.0f} กก./ตร.ซม. — D + 0.75L + 0.75W: fa/Fa + 0.75·fb/Fb ≤ 1.0",
                  ratio, f"fa = {fa:,.1f} · fb = {fb:,.1f} กก./ตร.ซม. · โคนเสายึดแผ่นเหล็ก + พุก 4 ตัว",
                  qty=P, qty_unit="กก. ต่อเสา"))
    P_l = b_["ll_roof"] * cosp * trib * (span_b + 2 * cant) / 2
    out[-1].dl = f"{P - P_l:,.0f} กก. (หลังคา โครง คาน ที่ถ่ายลงเสา)"
    out[-1].ll = f"{P_l:,.0f} กก. · " + LLT
    # footings: the soil under the column load, and the wind's lift on the open roof (Cp 1.0)
    af = F_[0] ** 2
    wf = (F_[0] ** 2 * F_[1] + 0.25 ** 2 * (F_[2] - F_[1])) * 2400.0
    ws = (af - 0.25 ** 2) * (F_[2] - F_[1]) * SOIL_W
    qa = float(b_["soil"]) * 1000.0
    p_soil = (P + h * sc["kg_m"] + wf + ws) / af
    out.append(Mb("carport", f"ฐานรากโรงจอดรถ {F_[0]:.2f}×{F_[0]:.2f}×{F_[1]:.2f} ม. ลึก {F_[2]:.2f} ม.",
                  f"แรงดันดิน {p_soil / 1000:,.2f} ตัน/ตร.ม.", f"ดินรับได้ {qa / 1000:,.2f} ตัน/ตร.ม.",
                  p_soil / qa if qa else 9.9, f"น้ำหนักเสา + ฐาน + ดินถม · ความลึกเหนือเหล็กล่าง "
                  f"{(F_[1] - 0.075 - 0.024) * 100:.1f} ≥ 15 ซม. (ACI 318 ข้อ 13.3.1.2)",
                  qty=P / 1000.0, qty_unit="ตัน ต่อเสา"))
    out[-1].dl = (f"{(P - P_l + h * sc['kg_m'] + wf + ws) / 1000:,.2f} ตัน (จากเสา + เสาเอง + ฐาน ค.ส.ล. 2,400 + ดินถม)")
    out[-1].ll = f"{P_l / 1000:,.2f} ตัน · " + LLT
    # 0.6D + W (กฎกระทรวง 2566 ข้อ 6): the wind's lift against 0.6 of everything that holds it down
    area_c = bay_w * (span_b + 2 * cant) / 2
    up = 1.0 * wind * area_c                                             # kg, per column
    resist = (wf + ws + h * sc["kg_m"] + (sp["kg_m"] * bay_w / PURLIN_SP + sb["kg_m"]) * (span_b + 2 * cant) / 2
              + ROOF_DL * cosp * area_c)
    out.append(Mb("carport", "ฐานรากโรงจอดรถ — แรงยกจากลม",
                  f"แรงยก W = {up:,.0f} กก.",
                  f"0.6 × น้ำหนักต้าน {resist:,.0f} = {0.6 * resist:,.0f} กก. (ฐาน ดินถม โครง หลังคา)",
                  up / (0.6 * resist) if resist else 9.9,
                  f"0.6D + W: ลม {wind:g} กก./ตร.ม. × Cp 1.0 (หลังคาเปิดโล่ง)"))
    out[-1].dl = f"ต้านแรงยก {resist:,.0f} กก. (ฐาน ดินถม โครง หลังคา) × 0.6"
    out[-1].ll = f"ไม่นับ (กรณีวิกฤต) · ลม {wind:g} กก./ตร.ม. × Cp 1.0"
    return out
