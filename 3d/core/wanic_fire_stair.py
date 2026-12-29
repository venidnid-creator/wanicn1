# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""บันไดหนีไฟเหล็กภายนอก ด้านหลังตึกแถว / บ้านแถว (owner 29 Dec «ทำทางเลือกที่ 1 บันไดหนีไฟเหล็กด้านหลังเลยครับ»).

A row of four storeys (or three with a roof deck over 16 m²) must have a fire stair besides its own (กฎกระทรวง
ฉบับที่ 55 ข้อ 27); a unit 4 m wide has no room inside for one, so each unit gets an outside steel stair in its back
yard, against the back wall of the upper floors:

* two lanes 0.60 m clear (ข้อ 29: an outside fire stair ≥ 0.60 m), the flights going up one way in the lane by the
  wall and back the other way in the outer lane (a switchback), a landing across both lanes at every floor (ข้อ 28);
* risers ≤ 0.20 m, goings 0.15 m (≈ 53° — under 60°, ข้อ 28) or narrower down to 0.10 m to fit the unit (a row of at
  most four storeys may be steeper, ข้อ 28);
* it runs down to the ground (ข้อ 29); the back wall it passes is solid masonry (fire-resisting, ข้อ 29); a fire
  door 0.80 × 1.90 m at every landing, opening out, self-closing, no sill (ข้อ 31);
* channel stringers and landing beams, square-tube posts on concrete pads, checker-plate treads and landings, a pipe
  hand-rail 0.90 m — every size chosen by its check (allowable stress, the building's Fy), billed from the model.

Its members join the stair chapter of the calculation (group «stair»), its pieces the 3-D (kind «fire_stair») and
its lines the BOQ — the calc book, the model and the bill are one."""
from __future__ import annotations

import math

TAG = "บันไดหนีไฟเหล็ก"
LANE = 0.60                         # ข้อ 29 — clear width of an outside fire stair
GAP = 0.05                          # between the two lanes (the inner stringers)
LANDING_L = 0.80                    # along the wall, ≥ the stair's width (ข้อ 24 by analogy) and the door's 0.80
RISER_MAX = 0.20
GOING = 0.15
GOING_MIN = 0.10
WALL_GAP = 0.05                     # from the back wall
RAIL_H = 0.90
DOOR_W, DOOR_H = 0.80, 1.90         # ข้อ 31
DL_PLATE = 7850 * 0.0045            # checker plate 4.5 mm, kg/m² (steel 7,850 kg/m³ × thickness)
LL_FIRE = 300.0                     # kg/m² — บันได (กฎกระทรวง 2566 ข้อ 11), raised by the building's use in basis
PAD = 0.60                          # the post's concrete pad, m square
PAD_T = 0.25
PAD_DF = 0.80
STRINGERS = ("[ 100×50×5×7.5", "[ 125×65×6×8", "[ 150×75×6.5×10", "[ 180×75×7×10.5", "[ 200×80×7.5×11")
POSTS = ("▭ 75×45×3.2", "▭ 100×50×3.2", "▭ 100×50×4.5", "▭ 125×75×3.2", "▭ 125×75×4")
RAIL = 'ø 1 1/2" (48.6×2.3)'


def _storeys(data) -> list:
    return [f for f in (data or {}).get("floors") or [] if f.get("rooms")]


def _units(data) -> int:
    d = data or {}
    return int(d.get("units") or (d.get("settings") or {}).get("row_units") or 0)


def wanted(data) -> bool:
    """Auto (unless the user set it): a row of units with no room inside for a fire stair, where ข้อ 27 asks one."""
    own = (data or {}).get("fire_escape") or {}
    if own.get("on") is not None:
        return bool(own.get("on"))
    if _units(data) < 1:
        return False
    from core import wanic_fire_law as FL
    if not FL.needed(data)[0]:
        return False
    floors = (data or {}).get("floors") or []
    return not any(st.get("fire") for st in (floors[0].get("stairs") or [] if floors else []))


def _unit_boxes(data) -> list:
    """[(x0, x1, y_back_upper, y_back_ground)] — each unit's width and the back of its upper floors and its yard."""
    floors = _storeys(data)
    if len(floors) < 2:
        return []
    g = floors[0]["rooms"]
    up = floors[1]["rooms"]
    X0 = min(float(r["x"]) for r in g)
    X1 = max(float(r["x"]) + float(r["w"]) for r in g)
    n = max(_units(data), 1)
    w = (X1 - X0) / n
    out = []
    for u in range(n):
        a, b = X0 + u * w, X0 + (u + 1) * w

        def back(rooms):
            ys = [float(r["y"]) + float(r["d"]) for r in rooms
                  if float(r["x"]) < b - 1e-6 and float(r["x"]) + float(r["w"]) > a + 1e-6]
            return max(ys) if ys else None
        out.append((a, b, back(up), back(g)))
    return out


def layout(data) -> dict:
    """The stairs' geometry: {"ok", "why", "units": [{x0, x1, yw, ...}], "n" risers a storey, "R", "g", "angle",
    "H" storey, "levels" storeys, "run", "depth"}."""
    from core import wanic_building as B
    s = B.settings_of(data or {})
    H = float(s.get("floor_h") or 3.0)
    levels = len(_storeys(data))
    n = max(2, math.ceil(H / RISER_MAX - 1e-9))
    R = H / n
    boxes = _unit_boxes(data)
    out = {"ok": False, "why": "", "units": [], "n": n, "R": R, "H": H, "levels": levels,
           "depth": 2 * LANE + GAP, "g": GOING, "run": 0.0, "angle": 0.0}
    if not boxes:
        out["why"] = "อาคารชั้นเดียว"
        return out
    width = min(b - a for a, b, _u, _g in boxes)
    g = min(GOING, (width - 2 * WALL_GAP - 2 * LANDING_L) / (n - 1))
    if g < GOING_MIN - 1e-9:
        out["why"] = f"คูหากว้าง {width:.2f} ม. ไม่พอวางบันไดหนีไฟ (ต้องการ ≥ {2 * LANDING_L + 2 * WALL_GAP + (n - 1) * GOING_MIN:.2f} ม.)"
        return out
    out.update(g=g, run=(n - 1) * g, angle=math.degrees(math.atan2(R, g)))
    for a, b, yu, yg in boxes:
        if yu is None or yg is None:
            continue
        room = yg - yu
        if room < out["depth"] + WALL_GAP - 1e-9:
            out["why"] = f"ลานหลังลึก {room:.2f} ม. ไม่พอ (ต้องการ ≥ {out['depth'] + WALL_GAP:.2f} ม.)"
            return out
        xa = a + WALL_GAP + LANDING_L                    # the foot of the first flight
        out["units"].append({"x0": a, "x1": b, "yw": yu + WALL_GAP, "xa": xa, "xb": xa + out["run"]})
    out["ok"] = bool(out["units"])
    return out


def design(data, b_=None) -> dict:
    """The members, chosen by their checks: stringer, landing beam, post, pad."""
    from core import wanic_calc as C
    from core import wanic_steel as STL
    from core import wanic_steel_tables as T
    b_ = b_ or C.basis(data or {})
    lay = layout(data)
    if not lay["ok"]:
        return {"lay": lay, "members": [], "ok": False}
    Fy = float(b_.get("fy_steel", 2450.0))
    E = float(b_.get("e_steel", 2.04e6))
    ll = max(LL_FIRE, C.room_live(b_, {"name": "บันได"})[0])
    dl = DL_PLATE + 15.0                                # plate + the rail and the stringers' share, kg/m² of plan
    q = dl + ll
    Lh = lay["run"]
    w = q * LANE / 2                                    # each stringer: half the lane, kg/m of plan
    M = w * Lh ** 2 / 8
    V = w * Lh / 2
    slope = math.hypot(Lh, lay["H"])

    def channel_ok(lbl, span, M_, wserv):
        A, Ix, _Iy, Zx, _Zy, kg, _rx, _ry, _f = T.row(lbl)
        fb = M_ * 100 / Zx
        dmax = 5 * (wserv / 100) * (span * 100) ** 4 / (384 * E * Ix)
        return max(fb / (0.60 * Fy), dmax / (span * 100 / 360)), fb, dmax, kg
    st = next((x for x in STRINGERS if channel_ok(x, Lh, M, w)[0] <= 1.0), STRINGERS[-1])
    r_st, fb_st, d_st, kg_st = channel_ok(st, Lh, M, w)
    # landing beam: across both lanes, the landing's load and one flight's end reaction
    Lb = lay["depth"]
    wl = q * LANDING_L / 2
    Ml = wl * Lb ** 2 / 8 + 2 * V * Lb / 4
    lb = next((x for x in STRINGERS if channel_ok(x, Lb, Ml, wl)[0] <= 1.0), STRINGERS[-1])
    r_lb, fb_lb, d_lb, kg_lb = channel_ok(lb, Lb, Ml, wl)
    # posts: the two outer corners of each landing carry it down to the ground; each post one quarter of every
    # landing and flight above it
    per_level = q * (lay["depth"] * LANDING_L + LANE * Lh)
    P = per_level * (lay["levels"] - 1) / 2
    Hp = lay["H"] * (lay["levels"] - 1)
    Lu = lay["H"]                                       # braced at every landing
    def post_ok(lbl):
        A, _Ix, _Iy, _Zx, _Zy, kg, rx, ry, _f = T.row(lbl)
        klr = Lu * 100 / min(rx, ry)
        Fa = STL.Fa_of(klr, Fy)
        return (P / A) / Fa, klr, Fa, kg, A
    po = next((x for x in POSTS if post_ok(x)[0] <= 1.0 and post_ok(x)[1] <= 200), POSTS[-1])
    r_po, klr, Fa, kg_po, A_po = post_ok(po)
    soil = float(b_.get("soil", 10.0)) * 1000.0         # kg/m²
    qpad = (P + PAD * PAD * PAD_T * 2400 + PAD * PAD * (PAD_DF - PAD_T) * 1800) / (PAD * PAD)
    r_pad = qpad / soil
    title = TAG
    mem = [
        C.Member("stair", f"{title} · แม่บันได {st}", f"M = {M:,.0f} กก.-ม. · V = {V:,.0f} กก. (ช่วงราบ {Lh:.2f} ม.)",
                 f"fb {fb_st:,.0f} ≤ 0.60Fy {0.60 * Fy:,.0f} กก./ตร.ซม. · Δ {d_st * 10:.1f} มม. ≤ L/360", r_st,
                 f"w = {w:,.0f} กก./ม. (DL {dl:.0f} + LL {ll:.0f} กก./ตร.ม. × ½ × {LANE:.2f} ม.) · ลาดยาว {slope:.2f} ม."
                 f" · ลูกตั้ง {lay['R'] * 100:.1f} ซม. ลูกนอน {lay['g'] * 100:.1f} ซม. ({lay['angle']:.0f}°)",
                 dl=f"แผ่นเหล็กลาย 4.5 มม. {DL_PLATE:.1f} + ราว/แม่บันได 15 กก./ตร.ม.",
                 ll=f"{ll:g} กก./ตร.ม. (บันได กฎกระทรวง 2566 ข้อ 11)"),
        C.Member("stair", f"{title} · คานชานพัก {lb}", f"M = {Ml:,.0f} กก.-ม. (ยาว {Lb:.2f} ม.)",
                 f"fb {fb_lb:,.0f} ≤ 0.60Fy {0.60 * Fy:,.0f} กก./ตร.ซม.", r_lb,
                 f"ชานพัก {Lb:.2f} × {LANDING_L:.2f} ม. ทุกชั้น + แรงปลายแม่บันได 2 × {V:,.0f} กก."),
        C.Member("stair", f"{title} · เสา {po}", f"P = {P:,.0f} กก. (สูง {Hp:.2f} ม. ค้ำทุกชั้น)",
                 f"fa {P / A_po:,.0f} ≤ Fa {Fa:,.0f} กก./ตร.ซม. · kL/r {klr:.0f} ≤ 200", r_po,
                 f"เสามุมนอกชานพัก 2 ต้น/คูหา รับ ½ ของชานพักและแม่บันไดทุกชั้น"),
        C.Member("stair", f"{title} · ฐานรากเสา {PAD:.2f}×{PAD:.2f}×{PAD_T:.2f} ม.",
                 f"q = {qpad / 1000:.2f} ตัน/ตร.ม.", f"ดินรับได้ {soil / 1000:.1f} ตัน/ตร.ม.", r_pad,
                 f"ลึก {PAD_DF:.2f} ม. · รวมน้ำหนักฐานและดินถม"),
    ]
    return {"lay": lay, "ok": True, "members": mem, "stringer": st, "kg_st": kg_st, "landing_beam": lb,
            "kg_lb": kg_lb, "post": po, "kg_po": kg_po, "P": P, "Hp": Hp, "slope": slope}


def checks(data, b_=None) -> list:
    if not wanted(data):
        return []
    d = design(data, b_)
    if not d["ok"]:
        from core import wanic_calc as C
        return [C.Member("stair", f"{TAG}: วางไม่ได้", d["lay"]["why"], "-", 9.9,
                         "ต้องจัดบันไดหนีไฟเอง (กฎกระทรวง 55 ข้อ 27)", None)]
    return d["members"]


def stairs_for_law(data) -> list:
    """The fire stairs as wanic_fire_law reads them: [{width, angle, outside}]."""
    if not wanted(data):
        return []
    lay = layout(data)
    if not lay["ok"]:
        return []
    return [{"w": LANE, "angle": lay["angle"], "outside": True} for _u in lay["units"]]


# ---- the 3-D model -------------------------------------------------------------------------------
def members(data) -> list:
    """The fire stairs in 3-D (part «structure», kind «fire_stair»): pads, posts, stringers, treads, landings, the
    hand-rails and the fire doors."""
    if not wanted(data):
        return []
    d = design(data)
    if not d["ok"]:
        return []
    from core import wanic_building as B
    lay = d["lay"]
    gz = -B.floor_lift(B.settings_of(data))
    steel = {"color": (0.20, 0.22, 0.26)}
    plate = {"color": (0.45, 0.47, 0.50)}
    rail = {"color": (0.85, 0.20, 0.12)}
    door = {"color": (0.70, 0.12, 0.10)}
    conc = {"color": (0.80, 0.79, 0.76)}
    H, n, g, R = lay["H"], lay["n"], lay["g"], lay["R"]
    out = []
    info = [("ชนิด", TAG), ("กฎหมาย", "กฎกระทรวง 55 ข้อ 27–31"), ("แม่บันได", d["stringer"]), ("เสา", d["post"])]

    def put(bx, name, what):
        grp = bx.group(f"{name} · {TAG}", "structure", "fire_stair", TAG, "IfcStair")
        if grp is not None:
            B._tag(grp, "structure", "fire_stair", TAG, info + [("ส่วน", what)], key=name)
            out.append(grp)
    pads, posts, strs, treads, lands, rails, doors = (B._Boxes((0.0, 0.0), (1.0, 0.0), gz) for _ in range(7))
    t = 0.0045
    for u in lay["units"]:
        yw = u["yw"]
        y_in0, y_in1 = yw, yw + LANE                    # lane by the wall
        y_out0, y_out1 = yw + LANE + GAP, yw + 2 * LANE + GAP
        xL0, xL1 = u["xa"] - LANDING_L, u["xa"]          # the left landings
        xR0, xR1 = u["xb"], u["xb"] + LANDING_L          # the right landings
        yo = y_out1
        for x in (xL0 + 0.05, xR1 - 0.05):              # the outer corner posts, ground to the top landing
            pads.box(x - PAD / 2, x + PAD / 2, yo - PAD / 2, yo + PAD / 2, -PAD_DF, -PAD_DF + PAD_T, conc)
            posts.box(x - 0.05, x + 0.05, yo - 0.05, yo + 0.05, 0.0, H * (lay["levels"] - 1), steel)
        for k in range(lay["levels"] - 1):              # flight k from level k to k + 1
            up = k % 2 == 0
            y0, y1 = (y_in0, y_in1) if up else (y_out0, y_out1)
            z0 = k * H
            for i in range(n - 1):                      # the treads
                x = u["xa"] + i * g if up else u["xb"] - (i + 1) * g
                z = z0 + (i + 1) * R
                treads.box(x, x + g, y0, y1, z - t, z, plate)
            for yy in (y0, y1 - 0.05):                  # the two stringers, stepped to follow the slope
                for i in range(n - 1):
                    x = u["xa"] + i * g if up else u["xb"] - (i + 1) * g
                    z = z0 + (i + 1) * R
                    strs.box(x, x + g, yy, yy + 0.05, z - R - 0.10, z - t, steel)
            # the landing at level k + 1, at the end the flight arrives
            lx0, lx1 = (xR0, xR1) if up else (xL0, xL1)
            zl = (k + 1) * H
            lands.box(lx0, lx1, yw, y_out1, zl - 0.15, zl, plate)
            doors.box((lx0 + lx1) / 2 - DOOR_W / 2, (lx0 + lx1) / 2 + DOOR_W / 2, yw - WALL_GAP - 0.06,
                      yw - WALL_GAP - 0.01, zl, zl + DOOR_H, door)
            for x in (lx0, lx1):                        # the landing's rail posts and top rail (outer side)
                rails.box(x - 0.02, x + 0.02, y_out1 - 0.04, y_out1, zl, zl + RAIL_H, rail)
            rails.box(lx0, lx1, y_out1 - 0.04, y_out1, zl + RAIL_H - 0.04, zl + RAIL_H, rail)
            # the flight's outer rail, along the slope (stepped)
            for i in range(0, n - 1, 2):
                x = u["xa"] + i * g if up else u["xb"] - (i + 2) * g
                z = z0 + (i + 1) * R
                rails.box(x, x + 2 * g, y1 - 0.04, y1, z + RAIL_H - 0.04, z + RAIL_H, rail)
    put(pads, "ฐานรากเสาบันไดหนีไฟ", f"ฐาน {PAD:.2f}×{PAD:.2f}×{PAD_T:.2f} ม.")
    put(posts, "เสาบันไดหนีไฟ", d["post"])
    put(strs, "แม่บันไดหนีไฟ", d["stringer"])
    put(treads, "ลูกนอนแผ่นเหล็กลาย", "แผ่นเหล็กลาย 4.5 มม.")
    put(lands, "ชานพักบันไดหนีไฟ", f"คาน {d['landing_beam']} + แผ่นเหล็กลาย")
    put(rails, "ราวกันตกบันไดหนีไฟ", f"ท่อเหล็ก {RAIL} สูง {RAIL_H:.2f} ม.")
    put(doors, "ประตูหนีไฟ", f"{DOOR_W:.2f}×{DOOR_H:.2f} ม. วัสดุทนไฟ เปิดออก ปิดได้เอง")
    return out


# ---- the bill -------------------------------------------------------------------------------------
def bill_rows(data) -> list:
    """The fire stairs' BOQ lines (wanic_quantities' row dicts, as wanic_boxing.bill_rows)."""
    if not wanted(data):
        return []
    d = design(data)
    if not d["ok"]:
        return []
    from core import wanic_steel_tables as T
    lay = d["lay"]
    nu, fl = len(lay["units"]), lay["levels"] - 1
    rows = []

    def line(desc, qty, unit, **kw):
        rows.append({"kind": "line", "desc": f"{TAG}: {desc}", "qty": qty, "unit": unit, **kw})
    st_m = nu * fl * 2 * d["slope"]
    lb_m = nu * fl * 2 * (lay["depth"] + LANDING_L)
    po_m = nu * 2 * d["Hp"]
    plate_m2 = nu * fl * (LANE * lay["g"] * (lay["n"] - 1) + lay["depth"] * LANDING_L)   # treads + landing
    rail_m = nu * fl * (d["slope"] + LANDING_L + 2 * RAIL_H)
    rail_kg_m = T.row(RAIL)[5]
    for lbl, kg_, how in (
            (f"แม่บันได {d['stringer']}", st_m * d["kg_st"],
             f"{nu} คูหา × {fl} ช่วง × 2 ตัว × {d['slope']:.2f} ม. × {d['kg_st']:g} กก./ม."),
            (f"คานชานพัก {d['landing_beam']}", lb_m * d["kg_lb"],
             f"{nu} คูหา × {fl} ชาน × รอบ 2 × ({lay['depth']:.2f} + {LANDING_L:.2f}) ม. × {d['kg_lb']:g} กก./ม."),
            (f"เสา {d['post']}", po_m * d["kg_po"], f"{nu} คูหา × 2 ต้น × {d['Hp']:.2f} ม. × {d['kg_po']:g} กก./ม."),
            ("ลูกนอนและชานพัก แผ่นเหล็กลาย 4.5 มม.", plate_m2 * DL_PLATE,
             f"{plate_m2:.2f} ตร.ม. × {DL_PLATE:.1f} กก./ตร.ม. (7,850 × 0.0045)"),
            (f"ราวกันตก ท่อเหล็ก {RAIL} สูง {RAIL_H:.2f} ม.", rail_m * rail_kg_m,
             f"{rail_m:.2f} ม. × {rail_kg_m:g} กก./ม.")):
        line(lbl, kg_, "กก.", waste=5.0, mat_key="เหล็กรูปพรรณ (ทั่วไป)", lab_code="1.11.1", basis=how,
             ref="ว480 1.11.1")
    paint = 0.40 * (st_m + lb_m + po_m) + 2 * plate_m2 + 0.15 * rail_m
    line("ทาสีกันสนิมและสีจริง", paint, "ตร.ม.", mat_key="สีกันสนิม", lab_code="2.8.3",
         basis="ผิวเหล็กแม่บันได คานชานพัก เสา แผ่นเหล็กลาย ราว")
    line(f"ประตูหนีไฟ วัสดุทนไฟ {DOOR_W:.2f}×{DOOR_H:.2f} ม. เปิดออก มีโช้คปิดเอง (กฎกระทรวง 55 ข้อ 31)", nu * fl, "ชุด",
         mat_key="ประตูหนีไฟ", basis=f"{nu} คูหา × {fl} ชั้น")
    dig = nu * 2 * (PAD + 0.6) ** 2 * PAD_DF
    rows.append({"kind": "concrete", "desc": f"{TAG}: ฐานรากเสา {PAD:.2f}×{PAD:.2f}×{PAD_T:.2f} ม.",
                 "qty": nu * 2 * PAD * PAD * PAD_T, "basis": f"{nu * 2} ฐาน"})
    line("งานขุดดินฐานรากเสา", dig, "ลบ.ม.", lab_code="1.3.1c", basis=f"{nu * 2} ฐาน × ({PAD:.2f} + 0.60)² × {PAD_DF:.2f} ม.",
         ref="ว480 1.1")
    return rows


# ---- the sheet -------------------------------------------------------------------------------------
def sheet(sh, data):
    """แบบขยายบันไดหนีไฟเหล็ก: the plan of one unit's stair (1:50), the section along the wall with every landing,
    the member table and the law's notes."""
    from core import wanic_drawings as D
    d = design(data)
    if not d["ok"]:
        return
    lay = d["lay"]
    u = lay["units"][0]
    x0, y0, x1, y1 = D.drawing_area()
    sh.scale = "1:50"
    sc = 50
    run, dep, H, lv = lay["run"], lay["depth"], lay["H"], lay["levels"]
    Ltot = run + 2 * LANDING_L
    # plan (top left)
    v = D.View(sh, sc, (u["xa"] - LANDING_L, u["yw"]), (x0 + 15, y1 - 70))
    sh.line(v(u["x0"], u["yw"] - WALL_GAP), v(u["x1"], u["yw"] - WALL_GAP), "wall", 0.6)
    sh.text((v(u["x0"], u["yw"])[0], v(u["x0"], u["yw"])[1] - 6), "ผนังก่ออิฐทึบด้านหลังอาคาร (วัสดุทนไฟ)", 2.2)
    for ya, yb, label in ((u["yw"], u["yw"] + LANE, "ช่องขึ้น (ชั้นคี่)"),
                          (u["yw"] + LANE + GAP, u["yw"] + dep, "ช่องขึ้น (ชั้นคู่)")):
        sh.rect(*v(u["xa"], ya), *v(u["xb"], yb), "wall", 0.35)
        for i in range(lay["n"]):
            x = u["xa"] + i * lay["g"]
            sh.line(v(x, ya), v(x, yb), "wall", 0.13)
        c = v((u["xa"] + u["xb"]) / 2, (ya + yb) / 2)
        sh.text((c[0], c[1] - 1), label, 2.0, "center")
    for xa_, xb_ in ((u["xa"] - LANDING_L, u["xa"]), (u["xb"], u["xb"] + LANDING_L)):
        sh.rect(*v(xa_, u["yw"]), *v(xb_, u["yw"] + dep), "struct", 0.45)
        c = v((xa_ + xb_) / 2, u["yw"] + dep / 2)
        sh.text((c[0], c[1] - 1), "ชานพัก", 2.0, "center")
    D.caption(sh, (x0 + 15 + v.len(Ltot) / 2, y1 - 70 - 14), "แปลนบันไดหนีไฟเหล็ก (ต่อคูหา)", "1:50")
    # section (right)
    s0 = (x0 + 250, y0 + 40)                             # clear of the notes under the plan
    k = 1000.0 / 100                                    # the section at 1:100
    def P(x, z):
        return (s0[0] + x * k, s0[1] + z * k)
    sh.line(P(-0.3, 0), P(Ltot + 0.3, 0), "wall", 0.5)
    for lvl in range(lv):
        sh.line(P(-0.3, lvl * H), P(-0.1, lvl * H), "dim", 0.2)
        sh.text((P(-0.4, lvl * H)[0] - 2, P(0, lvl * H)[1]), f"+{lvl * H:.2f}", 2.0, "right")
    for kf in range(lv - 1):
        up = kf % 2 == 0
        a, b = (LANDING_L, LANDING_L + run) if up else (LANDING_L + run, LANDING_L)
        sh.line(P(a, kf * H), P(b, (kf + 1) * H), "struct", 0.5)
        la = (LANDING_L + run, Ltot) if up else (0.0, LANDING_L)
        sh.line(P(la[0], (kf + 1) * H), P(la[1], (kf + 1) * H), "struct", 0.6)
    for x in (0.05, Ltot - 0.05):
        sh.line(P(x, 0), P(x, (lv - 1) * H), "struct", 0.4)
    sh.text((P(Ltot / 2, 0)[0], P(0, (lv - 1) * H)[1] + 8), "รูปด้านบันไดหนีไฟ (สลับช่วงขึ้นทุกชั้น)", 2.6, "center",
            bold=True)
    sh.text((P(Ltot / 2, 0)[0], P(0, (lv - 1) * H)[1] + 4), "มาตราส่วน 1:100", 2.0, "center")
    # table and notes (bottom left)
    rows = [f"แม่บันได {d['stringer']} 2 ตัว/ช่วง · ลาดยาว {d['slope']:.2f} ม.",
            f"คานชานพัก {d['landing_beam']} รอบชานพัก {dep:.2f} × {LANDING_L:.2f} ม.",
            f"เสา {d['post']} 2 ต้น/คูหา สูง {d['Hp']:.2f} ม. บนฐาน คสล. {PAD:.2f}×{PAD:.2f}×{PAD_T:.2f} ม. ลึก {PAD_DF:.2f} ม.",
            f"ลูกนอน/ชานพัก แผ่นเหล็กลาย 4.5 มม. · ลูกตั้ง {lay['R'] * 100:.1f} ซม. ลูกนอน {lay['g'] * 100:.1f} ซม. "
            f"({lay['angle']:.0f}°) · {lay['n']} ขั้นต่อชั้น",
            f"ราวกันตกท่อเหล็ก {RAIL} สูง {RAIL_H:.2f} ม. · ทาสีกันสนิม 2 เที่ยว สีจริง 2 เที่ยว",
            "กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543): ข้อ 27 มีบันไดหนีไฟนอกจากบันไดปกติ · ข้อ 28 ลาดชันน้อยกว่า 60° ชานพักทุกชั้น",
            "ข้อ 29 บันไดหนีไฟภายนอกกว้าง ≥ 0.60 ม. ผนังที่พาดผ่านเป็นผนังทึบวัสดุทนไฟ ทอดถึงพื้นชั้นล่าง",
            f"ข้อ 31 ประตูหนีไฟวัสดุทนไฟ กว้าง ≥ {DOOR_W:.2f} ม. สูง ≥ {DOOR_H:.2f} ม. เปิดออก มีอุปกรณ์ปิดเอง ไม่มีธรณี",
            "ขนาดเหล็กตามรายการคำนวณ (วิธีหน่วยแรงใช้งาน) — วิศวกรผู้ลงนามตรวจการยึดชานพักกับโครงสร้างอาคาร"]
    yy = y1 - 105                                        # under the plan's caption
    for t_ in rows:
        D.fit(sh, (x0 + 15, yy), t_, 2.3, 95, "left")
        yy -= 5.5


def sheets(data, add):
    """Hand the fire stair's sheet to ``add(group, title, fn, scale)`` (wanic_drawings.build_set)."""
    if wanted(data) and design(data)["ok"]:
        add("A", "แบบขยายบันไดหนีไฟเหล็ก", lambda sh, _a: sheet(sh, data), "1:50")
