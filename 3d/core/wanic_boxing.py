# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ค่ายมวย (owner 29 Dec «งานใหม่ สร้างโมเดล ค่ายมวย · จัดทำค่ายมวย 3 ขนาด เล็ก กลาง ใหญ่ · เพิ่มโครงแบบนี้อีกอย่างละชุด»):
a boxing gym in three sizes, each with one of two roofs —

* ``portal``: a steel portal frame (โครงข้อแข็ง) of rolled H/WF sections, pinned at the bases, the roof 1:10, frames
  @ 6.00 m — the frame analysed by the direct stiffness method (wanic_frame.solve) under D + L, 0.75(D + L + W) and
  0.6D + W (ASD), each member checked for axial + bending (wanic_steel.column_check, the amplification included),
  the eave drift ≤ H/150 and the rafter ≤ L/180; the footings hold the vertical load, the uplift and the outward
  thrust (sliding μ = 0.45 with FS 1.5);
* ``arch``: the arched truss of the sports dome (wanic_dome) on columns 4.00 m high, running 1.50 m past each column
  line as a cantilever, trusses @ 5.00 m — the reference carports of the owner's pictures; the dome's engine
  designs it all (truss, purlins, columns, plates, footings, bracing).

Inside, by size: the boxing ring(s) 7.00 × 7.00 m on a platform 0.90 m high (WBC/IBA: 4.90–6.10 m inside the ropes,
the apron round it), the heavy bags on their own steel rail (a 50 kg bag × 3 for the swing), the changing room and
toilets, the office/shop, the trainers' room and the store (the plan of the owner's picture: rooms at the ends,
the entrance 6.00 m wide in the middle). No names from the reference pictures.
"""
from __future__ import annotations

import math

from core import wanic_steel as ST

TAG = "ค่ายมวย"

#: size → name, width (column lines), the frames' bays (portal @ 6.00, arch @ 5.00), rings, bags, rooms
SIZES = {
    "S": dict(name="ขนาดเล็ก", W=12.0, L=24.0, eave=5.0, rings=1, bags=6,
              rooms=[("ห้องน้ำ / ล็อกเกอร์", "front", "left", 6.0), ("ห้องเก็บอุปกรณ์", "front", "right", 6.0)]),
    "M": dict(name="ขนาดกลาง", W=16.0, L=36.0, eave=6.0, rings=1, bags=8,
              rooms=[("ห้องน้ำ / ล็อกเกอร์", "front", "left", 6.0), ("ต้อนรับ / ออฟฟิศ", "front", "right", 6.0),
                     ("ห้องเก็บอุปกรณ์", "back", "right", 6.0)]),
    "L": dict(name="ขนาดใหญ่", W=20.0, L=54.0, eave=6.0, rings=2, bags=12,
              rooms=[("ห้องน้ำ / ล็อกเกอร์ ชาย-หญิง-ผู้พิการ", "front", "left", 12.0),
                     ("ต้อนรับ / ออฟฟิศ / ร้านอุปกรณ์", "front", "right", 12.0),
                     ("ห้องเทรนเนอร์", "back", "left", 6.0), ("ห้องเก็บอุปกรณ์", "back", "right", 6.0)]),
}
FRAMES = {"portal": "โครงข้อแข็งเหล็กรูปพรรณ (Portal Frame)", "arch": "โครงถักโค้งยื่นปลาย (Arch Truss)"}
DEFAULTS = {"on": False, "size": "L", "frame": "portal", "floor_t": 0.10}

ENTRY = 6.00               # the way in, between the rooms at the front (and the way out at the back)
RING = 7.00                # the ring's platform (the apron round the ropes)
RING_H = 0.90
ROOM_WALL_H = 3.00         # the rooms' block walls (no ceiling: under the main roof)
BAG_RAIL_H = 3.00          # the bags' rail, its posts @ 3.00 m
BAG_KG = 50.0
BAG_IMPACT = 3.0           # a swinging bag on its chain (a punch, a kick)
SLOPE = 0.10               # the portal roof, 1:10 (5.71°)
SHEET_DL = 5.0
COLLATERAL = 8.0           # lamps, fans, cables hung from the frames, kg/m² of plan
DRIFT = 150.0              # the eave drift H/150 under the wind (a frame with light cladding)
DEFL = 180.0               # the rafter L/180
MU = 0.45                  # the footing's friction on the soil
#: the price keys of the camp's steel (review 30 Dec): each its own row of the province's list, never another's
WF_KEY = "เหล็ก WF/H รีดร้อน (Wide Flange)"
C_KEY = "เหล็กรูปพรรณ (ทั่วไป)"             # the lipped channel: the province's «เหล็กตัวซี» row
PLATE_KEY = "เหล็กแผ่นดำ (เพลท/ประกับ)"
PIPE_KEY = "เหล็กท่อกลม (ท่อเหล็กดำ)"
ARCH = dict(col_h=4.0, overhang=1.5, bay_max=5.0, rise_ratio=0.08)   # the reference carports


def params_of(data) -> dict:
    p = {**DEFAULTS, **((data or {}).get("boxing") or {})}
    if p["size"] not in SIZES:
        p["size"] = "L"
    if p["frame"] not in FRAMES:
        p["frame"] = "portal"
    return p


def enabled(data) -> bool:
    return bool(params_of(data)["on"])


def arch_on(data) -> bool:
    p = params_of(data)
    return bool(p["on"]) and p["frame"] == "arch"


def dome_params(data) -> dict:
    """The dome's parameters for the arched-truss camp (wanic_dome.params_of reads them when the dome is off)."""
    p = params_of(data)
    sz = SIZES[p["size"]]
    return {"on": True, "court": "boxing", "span_fix": sz["W"], "length_fix": sz["L"], "length": sz["L"],
            "width": sz["W"], "runoff": 0.0, "count": 1, "size_name": sz["name"], "floor_t": p["floor_t"], **ARCH}


# ---- the inside: rings, bags, rooms --------------------------------------------------------------

def layout(p) -> dict:
    """Plan in metres: x along the building (0 = the front), y across (0 = the left column line)."""
    sz = SIZES[p["size"]]
    W, Lb = sz["W"], sz["L"]
    side = (W - ENTRY) / 2
    rooms = []
    for name, end, lr, depth in sz["rooms"]:
        x0 = 0.0 if end == "front" else Lb - depth
        y0 = 0.0 if lr == "left" else W - side
        rooms.append({"name": name, "x": x0, "y": y0, "w": depth, "d": side})
    front = max([r["w"] for r in rooms if r["x"] == 0.0] + [0.0])
    back = max([r["w"] for r in rooms if r["x"] > 0.0] + [0.0])
    free0, free1 = front + 1.5, Lb - back - 1.5
    # the rings in the far half, the bags in two rows in the near half (the owner's plan)
    n = sz["rings"]
    zone = (free0 + free1) / 2
    rings = []
    gap = 2.0
    width_rings = n * RING + (n - 1) * gap
    rx0 = free1 - width_rings
    for k in range(n):
        rings.append((rx0 + k * (RING + gap), (W - RING) / 2, RING))
    nb = sz["bags"]
    per = math.ceil(nb / 2)
    bx0, bx1 = free0, min(zone, rx0 - 2.0)
    step = (bx1 - bx0) / max(per, 1)
    bags = []
    for row, y in enumerate((W * 0.22, W * 0.78)):
        for k in range(per if row == 0 else nb - per):
            bags.append((bx0 + step * (k + 0.5), y))
    rails = [(bx0, bx1, W * 0.22), (bx0, bx1, W * 0.78)]
    return {"W": W, "L": Lb, "rooms": rooms, "rings": rings, "bags": bags, "rails": rails, "size": sz,
            "bag_zone": (bx0, bx1, W * 0.22 - 1.2, W * 0.78 + 1.2)}


def _rail(span_post, fy):
    """The bags' rail: a steel pipe between posts @ ``span_post``, a bag (× impact) at mid-span, Fb = 0.6Fy."""
    from core import wanic_truss as T
    P = BAG_KG * BAG_IMPACT
    for D, t in ((76.3, 3.2), (89.1, 3.2), (101.6, 3.2), (114.3, 3.5), (139.8, 4.5)):
        s = T._pipe(D, t)
        Do, Di = D / 10, (D - 2 * t) / 10
        S = math.pi * (Do ** 4 - Di ** 4) / (32 * Do)
        M = P * span_post / 4 + s.kg_m * span_post ** 2 / 8
        r = M * 100 / S / (0.6 * fy)
        if r <= 1.0:
            return s, r, M
    return s, r, M


# ---- the portal frame ---------------------------------------------------------------------------

def beam_column(sec, P, M, Lx, Kx, Ly, Lb, fy, Cb=1.0):
    """ASD (AISC 1989 H1, as wanic_steel): fa/Fa + Cm·fb/((1 − fa/F′e)·Fb) ≤ 1 — Fa from the larger of
    Kx·Lx/rx (in the frame's plane, sway) and Ly/ry (out of it, braced at ``Ly``), Fb by the unbraced flange ``Lb``,
    F′e in the plane; fa/Fa + fb/Fb when fa/Fa ≤ 0.15. ``Cb`` 1.75 for a column pinned at its base (the moment
    from nought to its largest, AISC F1-3). Returns (ratio, text)."""
    klx = Kx * Lx * 100 / sec.rx
    kly = Ly * 100 / sec.ry
    klr = max(klx, kly)
    Fa = ST.Fa_of(klr, fy)
    fa = P / sec.A
    fb = abs(M) * 100 / sec.Sx
    Fb = ST.Fb_of(sec, Lb * 100, fy, Cb)
    if fa / Fa > 0.15:
        Fe = 12 * math.pi ** 2 * ST.E / (23 * klx ** 2)
        r = fa / Fa + 0.85 * fb / ((1 - fa / Fe) * Fb) if fa < Fe else 9.9
    else:
        r = fa / Fa + fb / Fb
    if klr > 200:
        r = max(r, 9.9)
    return r, f"fa {fa:,.0f}/Fa {Fa:,.0f} · fb {fb:,.0f}/Fb {Fb:,.0f} · KL/r {klr:.0f}"


def _frame(sec, W, H, rise, loads, n_seg=6):
    """Solve the portal (pinned bases): ``loads`` = {"roof": q kg/m vertical on plan (+ down), "wind_l": kg/m on
    the windward column (+ to the right), "wind_r": kg/m on the leeward column (+ to the right)}. Returns the
    member forces (N, M max) for columns and rafters, the reactions and the drift / sag."""
    from core import wanic_frame as FR
    E = ST.E
    A, I = sec.A, sec.Ix                                  # cm², cm⁴ → use kg, cm units
    nodes, mem = [], []

    def add(x, z):
        nodes.append((x * 100, z * 100))
        return len(nodes) - 1
    base_l = add(0, 0)
    col_l = [base_l] + [add(0, H * k / n_seg) for k in range(1, n_seg + 1)]
    raf_l = [col_l[-1]] + [add(W / 2 * k / n_seg, H + rise * k / n_seg) for k in range(1, n_seg + 1)]
    raf_r = [raf_l[-1]] + [add(W / 2 + W / 2 * k / n_seg, H + rise * (1 - k / n_seg)) for k in range(1, n_seg + 1)]
    col_r = [raf_r[-1]] + [add(W, H * (1 - k / n_seg)) for k in range(1, n_seg + 1)]
    chains = {"col_l": col_l, "raf_l": raf_l, "raf_r": raf_r, "col_r": col_r}
    for ch in chains.values():
        for a, b in zip(ch, ch[1:]):
            mem.append((a, b, E, A, I))
    F = {}

    def put(n, fx, fz):
        f = F.get(n, (0.0, 0.0, 0.0))
        F[n] = (f[0] + fx, f[1] + fz, f[2])
    q = loads.get("roof", 0.0) / 100.0                    # kg/cm on plan
    for ch in (chains["raf_l"], chains["raf_r"]):
        for a, b in zip(ch, ch[1:]):
            dx = abs(nodes[b][0] - nodes[a][0])
            put(a, 0.0, -q * dx / 2)
            put(b, 0.0, -q * dx / 2)
    for key, ch in (("wind_l", chains["col_l"]), ("wind_r", chains["col_r"])):
        w = loads.get(key, 0.0) / 100.0
        for a, b in zip(ch, ch[1:]):
            dz = abs(nodes[b][1] - nodes[a][1])
            put(a, w * dz / 2, 0.0)
            put(b, w * dz / 2, 0.0)
    disp, forces = FR.solve(nodes, mem, fixed=set(), loads=F, pinned=(base_l, col_r[-1]))
    out = {}
    k = 0
    for name, ch in chains.items():
        Ns, Ms = [], []
        for _a, _b in zip(ch, ch[1:]):
            f = forces[k]
            k += 1
            Ns += [f[0], -f[3]]                          # + compression (the end forces push into the member)
            Ms += [abs(f[2]), abs(f[5])]
        out[name] = {"N": max(Ns), "M": max(Ms) / 100.0}   # the largest compression kg, kg·m
    out["drift"] = max(abs(disp[col_l[-1]][0]), abs(disp[col_r[0]][0]))   # cm
    out["sag"] = abs(disp[raf_l[-1]][1] - (disp[col_l[-1]][1] + disp[col_r[0]][1]) / 2)
    # the base reactions from the base members' end forces (the column chains start at the bases)
    fl, fr = forces[0], forces[len(col_l) - 1 + len(raf_l) - 1 + len(raf_r) - 1 + len(col_r) - 2]
    # the left column runs up from its base, the right one down to its base: the reactions (H along x, V up)
    out["R_l"] = (-fl[1], fl[0])
    out["R_r"] = (fr[4], -fr[3])
    return out


def design(data, basis=None) -> dict:
    """The portal-frame camp (for the arched truss the dome's engine is used: wanic_dome.design)."""
    from core import wanic_calc as C
    from core import wanic_dome as DM
    p = params_of(data)
    b_ = basis or C.basis(data or {})
    sz = SIZES[p["size"]]
    W, Lb, H = sz["W"], sz["L"], sz["eave"]
    bays = max(1, math.ceil(Lb / 6.0 - 1e-9))
    bay = Lb / bays
    rise = W / 2 * SLOPE
    fy, E = float(b_["fy_steel"]), float(b_["e_steel"])
    terrain = b_.get("terrain", "urban")
    h_top = H + rise
    wind = float(b_["wind"]) if terrain == "manual" else C.wind_by_law(terrain if terrain != "manual" else "urban",
                                                                        h_top)
    live = float(b_["ll_roof"])
    # purlins @ 1.00 m on the slope (the reference: C 150×50×20×3.2 @ 1.00)
    n_pur = 2 * (math.ceil(math.hypot(W / 2, rise) / 1.0 - 1e-9) + 1)
    sp_ = math.hypot(W / 2, rise) / (n_pur / 2 - 1)
    uplift = 0.9 * wind                                  # the roof's suction (ASCE 7-16 รูป 27.3-1, θ ≤ 10°: −0.9)
    pl = DM._purlin(bay, sp_, SHEET_DL, live, uplift, fy, E)
    dead = SHEET_DL * math.hypot(1, SLOPE) + COLLATERAL + pl[3] * n_pur / W
    best = None
    for sec in sorted(ST.BEAMS, key=lambda s: s.kg_m):
        if sec.d < 20:
            continue
        sw = sec.kg_m                                    # its own weight along the rafter ≈ on plan
        qD = dead * bay + sw
        qL = live * bay
        qW = -uplift * bay
        c1 = _frame(sec, W, H, rise, {"roof": qD + qL})
        c2 = _frame(sec, W, H, rise, {"roof": 0.75 * (qD + qL + qW), "wind_l": 0.75 * 0.8 * wind * bay,
                                       "wind_r": 0.75 * 0.5 * wind * bay})
        c3 = _frame(sec, W, H, rise, {"roof": 0.6 * qD + qW, "wind_l": 0.8 * wind * bay, "wind_r": 0.5 * wind * bay})
        ws = _frame(sec, W, H, rise, {"wind_l": 0.8 * wind * bay, "wind_r": 0.5 * wind * bay})
        ls = _frame(sec, W, H, rise, {"roof": qL})
        cases = (c1, c2, c3)
        lr = math.hypot(W / 2, rise)
        fly = 2 * sp_                                    # the fly braces on every second purlin
        rc = [beam_column(sec, max(c[k]["N"], 0.0), c[k]["M"], H, 2.0, H, H, fy, 1.75)[0]
              for c in cases for k in ("col_l", "col_r")]
        rr = [beam_column(sec, max(c[k]["N"], 0.0), c[k]["M"], lr, 1.0, fly, fly, fy)[0]
              for c in cases for k in ("raf_l", "raf_r")]
        r_drift = ws["drift"] / (H * 100 / DRIFT)
        r_sag = ls["sag"] / (W * 100 / DEFL)
        ratio = max(rc + rr + [r_drift, r_sag])
        best = dict(sec=sec, cases=cases, wind_case=ws, rc=max(rc), rr=max(rr), drift=ws["drift"], sag=ls["sag"],
                    r_drift=r_drift, r_sag=r_sag, ratio=ratio, lr=lr)
        if ratio <= 1.0:
            break
    sec = best["sec"]
    # the reactions per column: the gravity case, the uplift case, the thrust
    Vd = max(abs(c["R_l"][1]) for c in best["cases"])
    Hd = max(abs(c["R_l"][0]) for c in best["cases"] + (best["wind_case"],))
    Vup = max(0.0, -min(c["R_l"][1] for c in best["cases"]))
    stub_h = 1.50
    ft = DM._footing(Vd, Hd * stub_h, Vup, float(b_["soil"]), stub_h)
    slide = Hd * 1.5 / max(MU * ft["N"], 1e-9)
    while slide > 1.0 and ft["a"] < DM.FOOT_MAX:        # the outward thrust: a bigger footing holds it by friction
        ft = DM._footing(Vd, Hd * stub_h, Vup, float(b_["soil"]), stub_h)
        ft = {**ft}
        a2 = round(ft["a"] + 0.05, 2)
        t2 = max(0.30, round(math.ceil(a2 / 5 / 0.05 - 1e-9) * 0.05, 2))
        N2 = Vd + a2 * a2 * t2 * 2400 + a2 * a2 * (stub_h - t2) * 1800
        ft.update(a=a2, t=t2, N=N2, q=N2 / a2 ** 2 + 6 * Hd * stub_h / a2 ** 3)
        slide = Hd * 1.5 / (MU * N2)
        if slide <= 1.0:
            break
    ft["slide"] = slide
    ft.update(DM._footing_bars(ft, Vd, Hd * stub_h, float(b_["fc"]), float(b_.get("fy_db", 4000))))
    plate = ST.base_plate(sec, Vd, 0.0, float(b_["fc"]), fy)
    bolt_v = Hd / 4                                       # the thrust shared by 4 bolts
    # X-bracing in the end bays (roof and walls): the wind on the gable (eave to ridge) to the eave struts
    gable = W * (H + rise / 2) * 0.8 * wind
    rods = (12, 15, 19, 25)                                # the SR24 sizes sold (and priced) in Thailand
    T_ = gable / 2 / 2 * math.hypot(bay, H) / bay           # half each side, two rods in tension
    rod = next((r for r in rods if T_ <= 0.6 * 2400 * math.pi * (r / 20) ** 2 * 0.75), rods[-1])
    rail, r_rail, M_rail = _rail(BAG_RAIL_H, fy)
    con = connections(sec, best, Vd, Hd, Vup, plate, ft, b_)
    Mb = C.Member
    g = "boxing"
    ms = [
        Mb(g, f"แปค่ายมวย {pl[0]} @ {sp_:.2f} ม. ช่วง {bay:.2f} ม.", pl[2], "0.6Fy · L/180", pl[1], "", None),
        Mb(g, f"เสาโครงข้อแข็ง {sec.label} สูง {H:.2f} ม. (ฐานหมุน Kx = 2.0)", "แรงอัด + โมเมนต์ (3 กรณี)",
           "fa/Fa + 0.85fb/((1 − fa/Fe)Fb) ≤ 1", best["rc"], "", None),
        Mb(g, f"จันทันโครงข้อแข็ง {sec.label} ช่วง {W:.2f} ม. ลาด 1:10", "โมเมนต์ที่หัวเสา/สันจั่ว (3 กรณี)",
           "fa/Fa + fb/Fb ≤ 1 (ค้ำปีกล่างทุกแป)", best["rr"], "เสริม Haunch ที่หัวเสาและสันจั่ว", None),
        Mb(g, "การเซของหัวเสาจากแรงลม", f"{best['drift'] * 10:.1f} มม.", f"H/{DRIFT:g} = {H * 1000 / DRIFT:.0f} มม.",
           best["r_drift"], "", None),
        Mb(g, "การแอ่นตัวของจันทันจากน้ำหนักจร", f"{best['sag'] * 10:.1f} มม.", f"L/{DEFL:g} = {W * 1000 / DEFL:.0f} มม.",
           best["r_sag"], "", None),
        Mb(g, f"แผ่นเหล็กฐานเสา {plate['N']:g}×{plate['B']:g} ซม. หนา {plate['t']:g} มม.",
           f"{plate['fp']:.1f} กก./ตร.ซม.", f"{plate['fp_all']:.1f} กก./ตร.ซม.", plate["fp"] / plate["fp_all"],
           f"สลัก {plate['bolts']} · แรงเฉือนต่อตัว {bolt_v:,.0f} กก.", None),
        Mb(g, f"ฐานรากค่ายมวย {ft['a']:.2f}×{ft['a']:.2f}×{ft['t']:.2f} ม.", f"q {ft['q'] / 1000:.2f} ตัน/ตร.ม.",
           f"{ft['q_all'] / 1000:.2f} ตัน/ตร.ม.", ft["q"] / ft["q_all"], "", None),
        Mb(g, "ฐานรากต้านแรงถีบออกของโครงข้อแข็ง (การเลื่อนไถล)", f"H {Hd:,.0f} กก. × 1.5",
           f"μN = {MU:g} × {ft['N']:,.0f} กก.", slide, "", None),
        Mb(g, f"เหล็กเสริมฐานรากค่ายมวย {ft['bars']} @ {ft['spacing']:.2f} ม. สองทาง",
           f"As {ft['As']:.2f} ตร.ซม.", "WSD วสท. 1007-34", max(ft["shear"], ft["v1"] / ft["vc"], ft["vp"] / ft["vpc"]),
           "", None),
        Mb(g, f"ค้ำยันทแยง Ø{rod} มม. (ช่วงหัว-ท้าย)", f"{T_:,.0f} กก.", "0.6Fy × 0.75A (เกลียว)",
           T_ / (0.6 * 2400 * math.pi * (rod / 20) ** 2 * 0.75), "", None),
        Mb(g, f"ราวแขวนกระสอบทราย {rail.label} เสา @ {BAG_RAIL_H:.2f} ม.", f"M {M_rail:,.0f} กก.-ม.",
           f"กระสอบ {BAG_KG:g} กก. × {BAG_IMPACT:g} (แรงเหวี่ยง)", r_rail, "", None),
    ] + [Mb(g, *row, None) for row in con["rows"]]
    # the loads on each, unfactored (review 30 Dec: the DL / LL columns read «-»)
    qD_ = dead * bay + sec.kg_m
    for m in ms:
        if m.name.startswith("แป"):
            m.dl = f"{SHEET_DL * math.hypot(1, SLOPE):.1f} แผ่น + {pl[3]:.2f} กก./ม. แป"
            m.ll = f"{live:g} กก./ตร.ม. (ข้อ 11)"
        elif m.name.startswith("ราว"):
            m.dl, m.ll = f"กระสอบ {BAG_KG:g} กก.", f"× {BAG_IMPACT:g} แรงเหวี่ยง"
        elif m.name.startswith("ค้ำยัน") or m.name.startswith("การเซ"):
            m.dl, m.ll = "-", f"ลม {wind:g} กก./ตร.ม."
        else:
            m.dl = f"{qD_:,.0f} กก./ม. ต่อโครง ({dead:.1f} กก./ตร.ม. × {bay:.2f} ม. + น้ำหนักเหล็ก)"
            m.ll = f"{live * bay:,.0f} กก./ม. ต่อโครง ({live:g} × {bay:.2f})"
    return {"p": p, "sz": sz, "W": W, "L": Lb, "H": H, "bays": bays, "bay": bay, "rise": rise, "sec": sec,
            "best": best, "purlin": {"label": pl[0], "spacing": sp_, "n": n_pur, "kg_m": pl[3]}, "footing": ft,
            "plate": plate, "rod": rod, "wind": wind, "uplift": uplift, "dead": dead, "live": live,
            "V": Vd, "Hthrust": Hd, "Vup": Vup, "rail": rail, "members": ms, "lay": layout(p), "con": con}


#: A307 / A36 anchor rods, ASD (AISC 1989 Table J3.2): tension 20 ksi, shear 10 ksi, tension with shear 26 − 1.8fv
BOLT_FT, BOLT_FV, BOLT_FT0, BOLT_K = 1406.0, 703.0, 1828.0, 1.8
WELD_FU = 4920.0           # E70 electrodes (70 ksi): the fillet's shear 0.3Fu on its throat 0.707a


def connections(sec, best, Vd, Hd, Vup, plate, ft, b_) -> dict:
    """The joints the drawings show (review 30 Dec: «ยังไม่มีการคำนวณตอม่อ Haunch รอยต่อ สลักยึดฐาน»): the pedestal
    under each column (axial + the thrust's moment, the uplift held by its bars), the haunch at the knee (twice the
    rafter's depth there), the rafter's flanges welded to the column and the anchor rods (the thrust's shear and
    the uplift's tension together). Returns {"rows": [(name, demand, capacity, ratio, note)], ...}."""
    from core import wanic_dome as DM
    import re
    fc = float(b_["fc"])
    fy = float(b_["fy_steel"])
    fs = min(0.5 * float(b_.get("fy_db", 4000)), 1700.0)
    rows = []
    # the pedestal under each column, designed (review 30 Dec: 0.40 × 0.40 8-DB16 held 151 % of the thrust's moment
    # at ภูเก็ต): more bars first up to ρ 4 %, then a section 5 cm larger (owner 16 Dec)
    h_st = max(float(ft.get("Df", 1.50)) - float(ft["t"]), 0.0)
    st = design_stub(Vd, Hd * h_st, Vup, fc, fs)
    rows.append((f"ตอม่อรับเสาเหล็ก {st['a']:.2f}×{st['a']:.2f} ม. {st['bars']} ปลอก {st['ties']}",
                 f"P {Vd:,.0f} กก. · M = H × {h_st:.2f} = {Hd * h_st:,.0f} กก.-ม.",
                 f"Pa {st['Pa']:,.0f} กก. · Ma {st['Ma']:,.0f} กก.-ม. (P/Pa + M/Ma ≤ 1)", st["ratio"],
                 f"ρ {st['rho']:.1%}"))
    rows.append((f"ตอม่อรับแรงยก (เหล็กยืน {st['bars']})", f"ยก {Vup:,.0f} กก.", f"As·fs = {st['T']:,.0f} กก.",
                 st["r_up"], "เหล็กยืนงอเข้าฐานราก"))
    # the knee: the largest column-head moment of the three cases, the haunch twice the rafter's depth
    M_k = max(c[k]["M"] for c in best["cases"] for k in ("col_l", "col_r"))
    S_h = 2 * sec.Sx
    r_h = M_k * 100 / S_h / (0.6 * fy)
    rows.append((f"Haunch หัวเสา (ลึก 2 × {sec.d * 10:.0f} มม. ตัดจาก {sec.label})",
                 f"M หัวเสา {M_k:,.0f} กก.-ม. · fb = M / (2Sx)", f"0.60Fy = {0.6 * fy:,.0f} กก./ตร.ซม.", r_h, ""))
    # the rafter's flanges to the column: fillet welds both sides of each flange, a = the flange (≤ 12 mm)
    a_w = min(sec.tf, 1.2)
    F_f = M_k * 100 / (sec.d - sec.tf)
    cap_w = 0.3 * WELD_FU * 0.707 * a_w * 2 * sec.bf
    rows.append((f"รอยเชื่อมปีกจันทันกับเสา (เชื่อมพอก E70 ขนาด {a_w * 10:.0f} มม. สองข้างปีก)",
                 f"แรงที่ปีก M/(d − tf) = {F_f:,.0f} กก.", f"0.3Fu × 0.707a × 2bf = {cap_w:,.0f} กก.", F_f / cap_w, ""))
    # the anchor rods
    m_ = re.search(r"(\d+)-Ø(\d+)", str(plate.get("bolts") or "4-Ø16"))
    nb_, dbb = (int(m_.group(1)), int(m_.group(2))) if m_ else (4, 16)
    Ab = math.pi * (dbb / 10) ** 2 / 4
    fv, ft_ = Hd / nb_ / Ab, Vup / nb_ / Ab
    Ft = min(BOLT_FT, BOLT_FT0 - BOLT_K * fv)
    r_b = max(fv / BOLT_FV, ft_ / Ft if Ft > 0 else 9.9)
    rows.append((f"สลักยึดฐานเสา {nb_}-Ø{dbb} มม. (A307)",
                 f"fv {fv:,.0f} · ft {ft_:,.0f} กก./ตร.ซม.",
                 f"Fv {BOLT_FV:,.0f} · Ft {Ft:,.0f} (26 − 1.8fv ≤ 20 ksi)", r_b, "ปลายฝังงอ 90° ยาวฝัง 40 ซม."))
    return {"rows": rows, "M_knee": M_k, "weld": a_w * 10, "bolt_d": dbb, "stub": st}


STUB_BARS_STEPS = ((8, 16), (8, 20), (12, 20), (12, 25), (16, 25))


def design_stub(P, M, up, fc, fs) -> dict:
    """The least pedestal (5 cm steps from 0.40 m) and its bars holding the column's ``P`` with the thrust's moment
    ``M`` (P/Pa + M/Ma ≤ 1, WSD: Pa = 0.85Ag(0.25fc′ + fs·ρg), Ma = As(one face)·fs·j·d) and the uplift by its bars."""
    a = 0.40
    while True:
        side = a * 100
        Ag = side * side
        for n_b, db in STUB_BARS_STEPS:
            a_b = math.pi * (db / 10) ** 2 / 4
            As = n_b * a_b
            if As / Ag > 0.04 + 1e-9:
                break
            Pa = 0.85 * Ag * (0.25 * fc + fs * As / Ag)
            d_ = side - 5.0 - 0.9 - db / 20
            Ma = (n_b // 4 + 1) * a_b * fs * 0.89 * d_ / 100
            r = P / Pa + M / Ma
            T = As * fs
            last = {"a": round(a, 2), "n": n_b, "db": db, "bars": f"{n_b}-DB{db}", "ties": "RB9 @ 0.15",
                    "Pa": Pa, "Ma": Ma, "ratio": r, "T": T, "r_up": up / T, "rho": As / Ag}
            if r <= 1.0 and up <= T:
                return last
        if a >= 0.80 - 1e-9:
            return last                               # the largest tried: its ratio shows it fails
        a = round(a + 0.05, 2)


def checks(data, b_) -> list:
    """The camp's members for the calculation: the portal frame here; the arched truss by wanic_dome (group dome)."""
    p = params_of(data)
    if not p["on"] or p["frame"] != "portal":
        return []
    return design(data, b_)["members"]


def frame_xs(d) -> list:
    return [round(i * d["bay"], 4) for i in range(d["bays"] + 1)]


# ---- the 3-D model -------------------------------------------------------------------------------

def members(data) -> list:
    """The camp as 3-D groups (part «structure», kind «boxing»): for the portal frame its footings, columns, rafters
    with their haunches, purlins, sheet and bracing; for either frame the floor, the rings, the bags on their rails
    and the rooms' walls (the arched truss itself is the dome's: wanic_dome.members)."""
    if not enabled(data):
        return []
    from core import wanic_building as B
    from core import wanic_dome as DM
    p = params_of(data)
    lay = layout(p)
    ox, oy = DM.origin(DM.camp_view(data))        # past the dome when both are in the job
    gz = -B.floor_lift(B.settings_of(data))
    W, Lb = lay["W"], lay["L"]
    conc = {"color": (0.80, 0.79, 0.76)}
    floor = {"color": (0.62, 0.62, 0.60)}
    steel = {"color": (0.22, 0.27, 0.40)}
    purl = {"color": (0.85, 0.78, 0.35)}
    sheet = {"color": (0.70, 0.72, 0.74)}
    rod_c = {"color": (0.70, 0.30, 0.18)}
    ring_c = {"color": (0.12, 0.30, 0.62)}
    rope = {"color": (0.85, 0.12, 0.12)}
    bag_c = {"color": (0.55, 0.10, 0.10)}
    wall = {"color": (0.92, 0.91, 0.88)}
    mat = {"color": (0.18, 0.18, 0.20)}
    sz = lay["size"]
    title = f"{TAG} {sz['name']} ({FRAMES[p['frame']]})"
    info = [("ชนิด", title), ("ขนาด", f"{W:.2f} × {Lb:.2f} ม.")]
    out = []

    def put(bx, name, ifc, what):
        g = bx.group(f"{name} · {TAG}", "structure", "boxing", TAG, ifc)
        if g is not None:
            B._tag(g, "structure", "boxing", TAG, info + [("ส่วน", what)], key=name)
            out.append(g)
    if p["frame"] == "portal":
        d = design(data)
        sec, ft, pl = d["sec"], d["footing"], d["plate"]
        H, rise, xs = d["H"], d["rise"], frame_xs(d)
        a, t_, Df = ft["a"], ft["t"], ft["Df"]
        sa = d["con"]["stub"]["a"]                    # the pedestal as designed (review 30 Dec)
        fb = B._Boxes((ox, oy), (1.0, 0.0), gz)
        for x in xs:
            for y in (0.0, W):
                fb.box(x - a / 2, x + a / 2, y - a / 2, y + a / 2, -Df, -Df + t_, conc)
                fb.box(x - sa / 2, x + sa / 2, y - sa / 2, y + sa / 2, -Df + t_, 0.05, conc)
        put(fb, "ฐานรากและตอม่อ", "IfcFooting", f"ฐานราก {a:.2f}×{a:.2f}×{t_:.2f} ม. ตอม่อ {sa:.2f}×{sa:.2f} ม. "
                                                f"{d['con']['stub']['bars']}")
        hd, hb, tw, tf = sec.d / 200, sec.bf / 200, sec.tw / 200, sec.tf / 100
        cb = B._Boxes((ox, oy), (1.0, 0.0), gz)
        for x in xs:
            for y in (0.0, W):
                cb.box(x - pl["B"] / 200, x + pl["B"] / 200, y - pl["N"] / 200, y + pl["N"] / 200, 0.05,
                       0.05 + pl["t"] / 1000, steel)
                z0 = 0.05 + pl["t"] / 1000
                inner = 1.0 if y == 0.0 else -1.0
                for yy0, yy1 in ((y - hd, y - hd + tf), (y + hd - tf, y + hd)):
                    cb.box(x - hb, x + hb, yy0, yy1, z0, H, steel)
                cb.box(x - tw, x + tw, y - hd + tf, y + hd - tf, z0, H, steel)
        put(cb, "เสาเหล็ก H บนแผ่นฐาน", "IfcColumn", f"เสา {sec.label} มม. สูง {H:.2f} ม.")
        # the rafters in the frame's plane (s = y across, z up), each as its depth, the haunches at the knees and
        # the ridge (span/10 long, as deep again at the column)
        rb = B._Boxes((ox, oy), (0.0, 1.0), gz)             # s = y, d = −(x − ox)
        dz = sec.d / 100
        hl = W / 10
        for x in xs:
            def zt(y):
                return H + rise * (1 - abs(y - W / 2) / (W / 2))
            for y0, y1 in ((-0.0, W / 2), (W / 2, W)):
                rb.prism([(y0, zt(y0) - dz), (y1, zt(y1) - dz), (y1, zt(y1)), (y0, zt(y0))], -x - hb, -x + hb,
                         steel)
            for y0, y1 in ((0.0, hl), (W, W - hl)):         # the knee haunches
                rb.prism([(y0, zt(y0) - 2 * dz), (y1, zt(y1) - dz), (y0, zt(y0) - dz)], -x - tw, -x + tw, steel)
            m_ = W / 2
            rb.prism([(m_ - hl / 2, zt(m_ - hl / 2) - dz), (m_, zt(m_) - 1.6 * dz), (m_ + hl / 2, zt(m_ + hl / 2) - dz)],
                     -x - tw, -x + tw, steel)
        put(rb, "จันทันโครงข้อแข็งและ Haunch", "IfcBeam", f"จันทัน {sec.label} มม. เสริม Haunch ที่หัวเสาและสันจั่ว")
        # purlins on the rafters, along the building
        pb = B._Boxes((ox, oy), (1.0, 0.0), gz)
        H_, B_ = (float(v) / 1000 for v in d["purlin"]["label"].split(" ")[1].split("×")[:2])
        n_half = d["purlin"]["n"] // 2
        for k in range(n_half):
            for side in (0, 1):
                f = k / max(n_half - 1, 1)
                y = (W / 2) * f if side == 0 else W - (W / 2) * f
                y = min(max(y, 0.05), W - 0.05)
                z = H + rise * (1 - abs(y - W / 2) / (W / 2))
                pb.box(-0.30, Lb + 0.30, y - B_ / 2, y + B_ / 2, z, z + H_, purl)
        put(pb, "แปเหล็ก", "IfcMember", f"แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม.")
        sb = B._Boxes((ox, oy), (0.0, 1.0), gz)
        e = 0.30
        for y0, y1 in ((-e, W / 2), (W / 2, W + e)):
            def zs(y):
                return H + rise * (1 - abs(y - W / 2) / (W / 2)) + H_ + 0.005
            sb.prism([(y0, zs(y0)), (y1, zs(y1)), (y1, zs(y1) + 0.01), (y0, zs(y0) + 0.01)], -(Lb + e), e, sheet)
        put(sb, "หลังคาเหล็กรีดลอน", "IfcRoof", "หลังคาเหล็กรีดลอน (Metal Sheet) 0.47 มม.")
        br = B._Boxes((ox, oy), (1.0, 0.0), gz)
        rr = d["rod"] / 2000
        for k in (0, d["bays"] - 1):
            xa, xb = xs[k], xs[k + 1]
            for y in (0.0, W):
                for (p_, q_) in (((xa, 0.3), (xb, H)), ((xa, H), (xb, 0.3))):
                    for i in range(12):
                        s0 = p_[0] + (q_[0] - p_[0]) * i / 12
                        s1 = p_[0] + (q_[0] - p_[0]) * (i + 1) / 12
                        zz = p_[1] + (q_[1] - p_[1]) * (i + 0.5) / 12
                        br.box(s0, s1, y - rr, y + rr, zz - rr, zz + rr, rod_c)
        put(br, "ค้ำยันทแยง", "IfcMember", f"เหล็กเส้นกลม Ø{d['rod']} มม. พร้อมเกลียวเร่ง")
        fl = B._Boxes((ox, oy), (1.0, 0.0), gz)
        ft_ = float(p["floor_t"])
        fl.box(0.0, Lb, 0.0, W, -ft_ + 0.05, 0.05, floor)
        put(fl, "พื้นคอนกรีต", "IfcSlab", f"พื้นคอนกรีต หนา {ft_:.2f} ม.")
    # the inside (either frame): rings, bags on rails, the mats under the bags, the rooms' walls
    rg = B._Boxes((ox, oy), (1.0, 0.0), gz)
    for x0, y0, s in lay["rings"]:
        rg.box(x0, x0 + s, y0, y0 + s, 0.05, 0.05 + RING_H, ring_c)
        for cx, cy in ((x0 + 0.3, y0 + 0.3), (x0 + s - 0.3, y0 + 0.3), (x0 + 0.3, y0 + s - 0.3),
                       (x0 + s - 0.3, y0 + s - 0.3)):
            rg.box(cx - 0.06, cx + 0.06, cy - 0.06, cy + 0.06, 0.05 + RING_H, 0.05 + RING_H + 1.55, steel)
        for h in (0.45, 0.80, 1.15, 1.50):
            z = 0.05 + RING_H + h
            a0, a1 = x0 + 0.3, x0 + s - 0.3
            b0, b1 = y0 + 0.3, y0 + s - 0.3
            for (u0, u1, v0, v1) in ((a0, a1, b0 - 0.02, b0 + 0.02), (a0, a1, b1 - 0.02, b1 + 0.02),
                                     (a0 - 0.02, a0 + 0.02, b0, b1), (a1 - 0.02, a1 + 0.02, b0, b1)):
                rg.box(u0, u1, v0, v1, z - 0.02, z + 0.02, rope)
        for k in range(3):                                  # the steps up to the apron
            rg.box(x0 - 0.9 + 0.3 * k, x0 - 0.6 + 0.3 * k, y0 + s / 2 - 0.6, y0 + s / 2 + 0.6, 0.05,
                   0.05 + RING_H * (k + 1) / 3, ring_c)
    put(rg, "เวทีมวย", "IfcFurnishingElement", f"เวทีมวย {RING:.2f}×{RING:.2f} ม. สูง {RING_H:.2f} ม. เชือก 4 เส้น")
    bg = B._Boxes((ox, oy), (1.0, 0.0), gz)
    for x, y in lay["bags"]:
        bg.frustum(x, y, 0.18, 0.18, 0.18, 0.18, 0.70, 1.90, bag_c, n=14)
        bg.box(x - 0.01, x + 0.01, y - 0.01, y + 0.01, 1.90, BAG_RAIL_H, steel)
    for x0, x1, y in lay["rails"]:
        bg.box(x0, x1, y - 0.04, y + 0.04, BAG_RAIL_H, BAG_RAIL_H + 0.08, steel)
        n_p = max(1, math.ceil((x1 - x0) / BAG_RAIL_H - 1e-9))
        for k in range(n_p + 1):
            xp = x0 + (x1 - x0) * k / n_p
            bg.box(xp - 0.04, xp + 0.04, y - 0.04, y + 0.04, 0.05, BAG_RAIL_H, steel)
    bx0, bx1, by0, by1 = lay["bag_zone"]
    bg.box(bx0, bx1, by0, by0 + 2.4, 0.05, 0.07, mat)
    bg.box(bx0, bx1, by1 - 2.4, by1, 0.05, 0.07, mat)
    put(bg, "กระสอบทรายและราวแขวน", "IfcFurnishingElement",
        f"กระสอบทราย {len(lay['bags'])} ลูก บนราวเหล็กท่อ เสา @ {BAG_RAIL_H:.2f} ม. · แผ่นยางปูพื้น")
    wl = B._Boxes((ox, oy), (1.0, 0.0), gz)
    t = 0.10
    for r in lay["rooms"]:
        x0, y0, w, dd = r["x"], r["y"], r["w"], r["d"]
        inner_y = y0 + dd if y0 == 0.0 else y0                 # the side toward the way in
        inner_x = x0 + w if x0 == 0.0 else x0                   # the side toward the hall
        wl.box(min(inner_x, inner_x + (t if x0 > 0 else -t)), max(inner_x, inner_x + (t if x0 > 0 else -t)),
               y0, y0 + dd, 0.05, ROOM_WALL_H, wall)
        door = (x0 + w / 2 - 0.45, x0 + w / 2 + 0.45)
        ya, yb = sorted((inner_y, inner_y + (-t if y0 == 0.0 else t)))
        wl.box(x0, door[0], ya, yb, 0.05, ROOM_WALL_H, wall)
        wl.box(door[1], x0 + w, ya, yb, 0.05, ROOM_WALL_H, wall)
        wl.box(door[0], door[1], ya, yb, 2.10, ROOM_WALL_H, wall)
        # the two outer sides too (review 30 Dec: a toilet open to the outside) — on the column lines
        outer_y = y0 if y0 == 0.0 else y0 + dd
        outer_x = x0 if x0 == 0.0 else x0 + w
        oy0, oy1 = sorted((outer_y, outer_y + (t if y0 == 0.0 else -t)))
        ox0, ox1 = sorted((outer_x, outer_x + (t if x0 == 0.0 else -t)))
        wl.box(x0, x0 + w, oy0, oy1, 0.05, ROOM_WALL_H, wall)
        wl.box(ox0, ox1, y0, y0 + dd, 0.05, ROOM_WALL_H, wall)
    put(wl, "ผนังห้อง", "IfcWall", f"ผนังก่อคอนกรีตบล็อก หนา {t:.2f} ม. สูง {ROOM_WALL_H:.2f} ม. ฉาบสองด้าน")
    # the toilets: the fixtures, the floor drains, the manhole and the septic tank — as the SN sheet and the BOQ
    tl = toilet_layout(p)
    if tl is not None:
        from core import wanic_catalog as CAT
        white = {"color": (0.96, 0.96, 0.95)}
        tank_c = {"color": (0.20, 0.45, 0.30)}
        sx = B._Boxes((ox, oy), (1.0, 0.0), gz)
        for t_, x, y in tl["fx"]:
            k = "WC1" if t_ == "WCA" else t_
            _n, _i, _r, fw, fd_, z0, fh = CAT.SANITARY[k][:7]
            y_a, y_b = sorted((y - tl["inw"] * fd_ / 2, y + tl["inw"] * fd_ / 2))
            sx.box(x - fw / 2, x + fw / 2, y_a, y_b, 0.05 + z0, 0.05 + z0 + fh, white)
        for x, y in tl["fd"]:
            sx.box(x - 0.05, x + 0.05, y - 0.05, y + 0.05, 0.05, 0.06, steel)
        mx, my = tl["mh"]
        sx.box(mx - 0.30, mx + 0.30, my - 0.30, my + 0.30, -0.60, 0.05, conc)
        tx, ty = tl["tank"]
        sx.frustum(tx, ty, 0.68, 0.68, 0.68, 0.68, -1.90, 0.0, tank_c, n=16)
        put(sx, "สุขภัณฑ์และถังบำบัด", "IfcSanitaryTerminal",
            f"สุขภัณฑ์ {len(tl['fx'])} ชุด · ฟลอร์เดรน {len(tl['fd'])} · ถังบำบัด {tl['septic']['litres']:,} ลิตร × "
            f"{tl['septic']['count']}")
    return out


# ---- the bill -------------------------------------------------------------------------------------

def bill_rows(data) -> list:
    """The camp's own BOQ lines as dicts for wanic_quantities (kind «line» → bill.add, «concrete» / «formwork» →
    its helpers): the portal frame's footings, steel, sheet and paint; for either frame the rings, the bags, their
    rails, the mats and the rooms' walls."""
    if not enabled(data):
        return []
    from core import wanic_dome as DM
    p = params_of(data)
    lay = layout(p)
    sz = lay["size"]
    tag = f"{TAG} {sz['name']}"
    rows = []

    def line(desc, qty, unit, **kw):
        rows.append({"kind": "line", "desc": f"{tag}: {desc}", "qty": qty, "unit": unit, **kw})
    if p["frame"] == "portal":
        d = design(data)
        ft, pl, sec = d["footing"], d["plate"], d["sec"]
        cols = 2 * (d["bays"] + 1)
        a, t_, Df = ft["a"], ft["t"], ft["Df"]
        st_ = d["con"]["stub"]
        sa = st_["a"]
        dig = cols * (a + 0.60) ** 2 * Df
        conc_f = cols * a * a * t_
        stub = cols * sa ** 2 * max(Df - t_, 0.0)
        lean = cols * (a + 0.10) ** 2 * 0.05
        line("งานขุดดินฐานราก", dig, "ลบ.ม.", group="earth", lab_code="1.3.1c", basis=f"{cols} ฐาน × ({a:.2f} + 0.60)² × {Df:.2f} ม.",
             ref="ว480 1.1")
        line("ทรายหยาบรองก้นหลุม หนา 0.05 ม.", lean, "ลบ.ม.", waste=25.0, group="earth", mat_key="ทรายหยาบ",
             basis=f"{cols} ฐาน × ({a:.2f} + 0.10)² × 0.05 ม.")
        rows.append({"kind": "concrete", "group": "earth", "desc": f"{tag}: ฐานรากเสา", "qty": conc_f,
                     "basis": f"{cols} ฐาน × {a:.2f}×{a:.2f}×{t_:.2f} ม."})
        rows.append({"kind": "concrete", "group": "column", "desc": f"{tag}: ตอม่อรับเสาเหล็ก {sa:.2f}×{sa:.2f} ม.", "qty": stub,
                     "basis": f"{cols} ต้น × {sa:.2f}² × {Df - t_:.2f} ม."})
        rows.append({"kind": "formwork", "group": "earth", "desc": f"{tag}: ฐานรากและตอม่อ",
                     "qty": cols * (4 * a * t_ + 4 * sa * max(Df - t_, 0.0)), "basis": "ผิวข้างฐานรากและตอม่อ"})
        line("งานถมดินคืนบดอัด", max(dig - conc_f - stub - lean, 0.0), "ลบ.ม.", group="earth", lab_code="1.3.1c",
             basis="ดินขุด − คอนกรีต − ทรายรอง (ใช้ดินที่ขุด)", ref="ว480 1.1")
        ft_ = float(p["floor_t"])
        rows.append({"kind": "concrete", "group": "slab", "desc": f"{tag}: พื้นคอนกรีต หนา {ft_:.2f} ม.", "qty": d["W"] * d["L"] * ft_,
                     "basis": f"{d['W']:.2f} × {d['L']:.2f} × {ft_:.2f} ม."})
        line(f"ตะแกรงเหล็ก Wire Mesh Ø4 @0.20 พื้น", d["W"] * d["L"], "ตร.ม.", waste=5.0, group="slab",
             mat_key="ตะแกรงเหล็กสำเร็จรูป (Wire Mesh) Ø 4 มม. @ 0.20 ม.", only="mat", basis="พื้นที่พื้นทั้งแผ่น",
             note="ค่าแรงรวมในงานเทคอนกรีตพื้น")
        frames = d["bays"] + 1
        lr = math.hypot(d["W"] / 2, d["rise"])
        # the back-up sheet's pieces at their grid places (review 30 Dec: «ตรงกับ BOQ 0/0», the place a หมวด)
        grid = [f"{r_}-{i + 1}" for i in range(frames) for r_ in ("A", "B")]
        fdims = dict(w=a, l=a, t=t_, depth=Df, sand=0.05, lean=0.0)

        def each(sec, item, how, q, **dims):
            return [{"sec": sec, "item": item, "where": g_, "how": how, "qty": q, "dims": dims} for g_ in grid]
        piece_rows = {
            "งานขุดดินฐานราก": each("dig", "F1", f"({a:.2f} + 0.60)² × {Df:.2f}", (a + 0.60) ** 2 * Df, **fdims),
            "ทรายหยาบรองก้นหลุม หนา 0.05 ม.": each("sand", "F1", f"({a:.2f} + 0.10)² × 0.05", (a + 0.10) ** 2 * 0.05,
                                                  **fdims),
            "ฐานรากเสา": each("footing", "F1", f"{a:.2f} × {a:.2f} × {t_:.2f}", a * a * t_, **fdims),
            "ฐานรากและตอม่อ": each("footing_form", "F1", f"4 × {a:.2f} × {t_:.2f} + 4 × {sa:.2f} × {Df - t_:.2f}",
                                   4 * a * t_ + 4 * sa * max(Df - t_, 0.0), **fdims),
            "งานถมดินคืนบดอัด": each("fill", "F1", "ดินขุด − คอนกรีตฐาน − ตอม่อ − ทรายรอง",
                                     (a + 0.60) ** 2 * Df - a * a * t_ - sa * sa * max(Df - t_, 0.0)
                                     - (a + 0.10) ** 2 * 0.05, dug=(a + 0.60) ** 2 * Df, **fdims),
        }
        col_kg = cols * d["H"] * sec.kg_m
        raf_kg = frames * 2 * lr * sec.kg_m
        haunch_kg = frames * (2 * d["W"] / 10 + d["W"] / 10) * sec.kg_m * 0.5
        purl_kg = d["purlin"]["n"] * d["L"] * d["purlin"]["kg_m"]
        plate_kg = cols * pl["N"] * pl["B"] * pl["t"] / 10 * 7.85 / 1000
        rod_m = 2 * (2 * 2 * math.hypot(d["bay"], d["H"]) + 2 * 2 * math.hypot(d["bay"], lr))
        rod_kg = rod_m * 0.00617 * d["rod"] ** 2
        # each steel by its own price (review 30 Dec: the WF, the plate and the rod were priced as an angle): the
        # rolled WF/H, the plate, the round bar by the province's own rows — none there → orange, market price
        for lbl, kg_, how, key_, grp in (
                (f"เสา {sec.label} สูง {d['H']:.2f} ม.", col_kg, f"{cols} ต้น × {d['H']:.2f} ม. × {sec.kg_m:g} กก./ม.",
                 WF_KEY, "column"),
                (f"จันทัน {sec.label}", raf_kg, f"{frames} โครง × 2 × {lr:.2f} ม. × {sec.kg_m:g} กก./ม.", WF_KEY, "roof"),
                (f"เหล็กเสริม Haunch หัวเสาและสันจั่ว (ตัดจาก {sec.label})", haunch_kg,
                 f"{frames} โครง × 3 × {d['W'] / 10:.2f} ม. × ½ หน้าตัด", WF_KEY, "roof"),
                (f"แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม.", purl_kg,
                 f"{d['purlin']['n']} แนว × {d['L']:.2f} ม. × {d['purlin']['kg_m']:.2f} กก./ม.", C_KEY, "roof"),
                (f"แผ่นเหล็กฐานเสา {pl['N']:g}×{pl['B']:g} ซม. หนา {pl['t']:g} มม.", plate_kg, f"{cols} แผ่น",
                 PLATE_KEY, "column"),
                (f"ค้ำยันทแยง เหล็กเส้นกลม Ø{d['rod']} มม. พร้อมเกลียวเร่ง", rod_kg,
                 f"ช่วงหัว-ท้าย ด้านข้างและหลังคา ยาวรวม {rod_m:.1f} ม.", f"RB{d['rod']}", "roof")):
            line(lbl, kg_, "กก.", waste=5.0, mat_key=key_, lab_code="1.11.1", basis=how, ref="ว480 1.11.1", group=grp)
        line(f"สลักยึดฐานเสา {pl['bolts']}", 4 * cols, "ตัว", group="column", mat_key="สลักยึดฐานเสา (Anchor Bolt)", only="mat",
             basis=f"4 ตัว × {cols} ฐาน", note="ค่าแรงรวมในงานติดตั้งโครงเหล็ก")
        perim = 2 * (sec.d + 2 * sec.bf) / 100
        paint = perim * (cols * d["H"] + frames * 2 * lr) + 0.40 * purl_kg / max(d["purlin"]["kg_m"], 1)
        line("ทาสีกันสนิมโครงเหล็ก", paint, "ตร.ม.", group="roof", mat_key="สีกันสนิม", lab_code="2.8.3",
             basis="เส้นรอบรูปเสา จันทัน แป × ความยาว")
        sheet = 2 * (lr + 0.30) * (d["L"] + 0.60)
        line("หลังคาเหล็กรีดลอน (Metal Sheet) 0.47 มม.", sheet, "ตร.ม.", waste=5.0, group="roof",
             mat_key="หลังคาเหล็กรีดลอน (Metal Sheet) 0.47 มม.", lab_code="2.1.8",
             basis=f"2 × ({lr:.2f} + 0.30) × ({d['L']:.2f} + 0.60) ม.", ref="ว480 2.1.8")
        line("ครอบสันหลังคาเหล็กรีดลอน", d["L"] + 0.60, "ม.", waste=5.0, group="roof", mat_key="ครอบสันหลังคาเหล็กรีดลอน",
             basis="ยาวตลอดสันจั่ว")
        bars = {}
        ft_bars = 2 * ft["n"] * (a - 0.15 + 2 * 12 * ft["db"] / 1000) * cols
        bars[f"DB{ft['db']}"] = ft_bars
        k_ = f"DB{st_['db']}"
        bars[k_] = bars.get(k_, 0.0) + st_["n"] * (Df + 0.30) * cols
        bars["RB9"] = (math.ceil((Df - t_) / 0.15) + 1) * (4 * (sa - 0.08) + 0.20) * cols
        for size, m_ in sorted(bars.items()):
            rows.append({"kind": "rebar", "group": "rebar", "desc": f"{tag}: เหล็กเสริม {size} ฐานรากและตอม่อ", "size": size, "m": m_})
        piece_rows[f"ตอม่อรับเสาเหล็ก {sa:.2f}×{sa:.2f} ม."] = each(
            "stump", f"ตอม่อ {sa:.2f}", f"{sa:.2f} × {sa:.2f} × {Df - t_:.2f}", sa * sa * max(Df - t_, 0.0),
            b=sa, h=sa, H=max(Df - t_, 0.0))
        piece_rows[f"เสา {sec.label} สูง {d['H']:.2f} ม."] = each(
            "roof_steel", sec.label, f"{d['H']:.2f} ม. × {sec.kg_m:g} กก./ม.", d["H"] * sec.kg_m)
        piece_rows[f"จันทัน {sec.label}"] = [
            {"sec": "roof_steel", "item": sec.label, "where": f"แนว {i + 1} (A–B)", "how": f"2 × {lr:.2f} ม. × {sec.kg_m:g}",
             "qty": 2 * lr * sec.kg_m, "dims": {}} for i in range(frames)]
        for r_ in rows:
            name = r_["desc"].split(": ", 1)[-1]
            if name in piece_rows:
                r_["pieces"] = piece_rows[name]
    # the inside (either frame)
    n_r, n_b = len(lay["rings"]), len(lay["bags"])
    line(f"เวทีมวยมาตรฐาน {RING:.2f}×{RING:.2f} ม. สูง {RING_H:.2f} ม. (โครงเหล็ก พื้นไม้อัด โฟม ผ้าใบ เชือก 4 เส้น "
         "เสามุม 4 ต้น บันได)", n_r, "ชุด", group="misc", mat_key="เวทีมวยมาตรฐาน 7.00 × 7.00 ม.", only="mat",
         basis=f"{n_r} เวที", note="ราคาติดตั้งรวม (ตามใบเสนอราคา)")
    line("กระสอบทรายแขวน (Heavy Bag) สูง 1.20 ม. พร้อมโซ่แขวน", n_b, "ลูก", group="misc", mat_key="กระสอบทรายแขวน พร้อมโซ่",
         only="mat", basis=f"{n_b} ลูก")
    rail, _r, _m = _rail(BAG_RAIL_H, 2400.0)
    rail_m = sum(x1 - x0 for x0, x1, _y in lay["rails"])
    posts = sum(math.ceil((x1 - x0) / BAG_RAIL_H - 1e-9) + 1 for x0, x1, _y in lay["rails"])
    line(f"ราวแขวนกระสอบทราย เหล็กท่อ {rail.label} พร้อมเสา @ {BAG_RAIL_H:.2f} ม.",
         (rail_m + posts * BAG_RAIL_H) * rail.kg_m, "กก.", waste=5.0, mat_key=PIPE_KEY, group="misc",
         lab_code="1.11.1", basis=f"ราว {rail_m:.2f} ม. + เสา {posts} ต้น × {BAG_RAIL_H:.2f} ม. × {rail.kg_m:.2f} กก./ม.")
    bx0, bx1, by0, by1 = lay["bag_zone"]
    line("แผ่นยางปูพื้นโซนกระสอบทราย หนา 20 มม.", 2 * (bx1 - bx0) * 2.4, "ตร.ม.", waste=5.0, group="finish",
         mat_key="แผ่นยางปูพื้นยิม หนา 20 มม.", only="mat", basis=f"2 แถว × {bx1 - bx0:.2f} × 2.40 ม.")
    wall_m2 = 0.0
    for r in lay["rooms"]:                         # all four sides (the model's walls, review 30 Dec)
        wall_m2 += 2 * (r["w"] + r["d"]) * ROOM_WALL_H - 0.9 * 2.1
    # the walls and their plaster priced by the 2569 unit-material recipes as the house's walls are (6.6 block 7 cm,
    # 7.2 plaster) — the backup sheet and the BOQ the same figure (review 30 Dec)
    line("ผนังก่อคอนกรีตบล็อก หนา 0.07 ม. (ห้องในค่ายมวย)", wall_m2, "ตร.ม.", group="wall", recipe="6.6",
         lab_code="2.3.1c7", basis="ผนังรอบห้องทั้ง 4 ด้าน สูง 3.00 ม. หักช่องประตู",
         ref="หลักเกณฑ์ 4.2 ข้อ 3.1 · สูตรวัสดุ 6.6 · ว480 2.3.1")
    line("ฉาบปูนเรียบ ผนังห้อง สองด้าน", 2 * wall_m2, "ตร.ม.", group="wall", recipe="7.2", lab_code="2.3.1.2a",
         basis="ผนังสองด้าน", ref="หลักเกณฑ์ 4.2 ข้อ 3.2 · สูตรวัสดุ 7.2 · ว480 2.3.1.2")
    line("ทาสีผนังภายใน สองด้าน", 2 * wall_m2, "ตร.ม.", group="wall", mat_key="สีน้ำอะครีลิค ภายใน (ต่อ ตร.ม.)",
         lab_code="2.8.3", basis="ผนังสองด้าน")
    line("ประตูไม้ 0.90 × 2.10 ม. พร้อมวงกบและอุปกรณ์", len(lay["rooms"]), "ชุด", group="opening",
         mat_key="ประตูไม้ 0.90 × 2.10 ม.", basis="ห้องละ 1 บาน")
    rows += toilet_rows(p, tag)
    return rows


# ---- the job's facts for the calc book's own pages (review 30 Dec) -----------------------------------------------

def job_facts(data) -> list:
    """Each stand-alone building of the job (the sports dome, the boxing camp) as the calc book's project, control
    and fire pages read it: ``{"name", "use", "W", "L", "area", "eave", "top", "span", "structure"}`` — light, from
    the layouts (no design run). [] when the job has neither (a house)."""
    from core import wanic_dome as DM
    out = []
    if DM.own_on(data):
        lay = DM.layout(DM.params_of(data))
        out.append({"name": "โดมคลุมสนามกีฬา", "use": "อาคารกีฬา (โดมคลุมสนาม)", "W": lay["span"], "L": lay["length"],
                    "area": lay["span"] * lay["length"], "eave": lay["col_h"], "top": lay["col_h"] + lay["rise"],
                    "span": lay["span"], "structure": "โครงถักโค้งเหล็กรูปพรรณ บนเสาเหล็ก ฐานราก ค.ส.ล."})
    p = params_of(data)
    if p["on"]:
        sz = SIZES[p["size"]]
        if p["frame"] == "portal":
            W, L, eave = sz["W"], sz["L"], sz["eave"]
            top, how = eave + W / 2 * SLOPE, "โครงข้อแข็งเหล็กรูปพรรณ (Portal Frame) ฐานราก ค.ส.ล."
        else:
            lay = DM.layout(DM.params_of(DM.camp_view(data)))
            W, L, eave = lay["span"], lay["length"], lay["col_h"]
            top, how = eave + lay["rise"], "โครงถักโค้งเหล็กรูปพรรณ ยื่นปลาย ฐานราก ค.ส.ล."
        out.append({"name": f"{TAG}{sz['name']}", "use": "อาคารกีฬา (ค่ายมวย / ยิมฝึกซ้อม)", "W": W, "L": L,
                    "area": W * L, "eave": eave, "top": top, "span": W, "structure": how})
    return out


# ---- the toilets / changing room (review 30 Dec: «ยังไม่มีแบบสุขาภิบาลของห้องน้ำ/ล็อกเกอร์») -------------------------

#: the fixtures by size, along the room's outer wall (the accessible WC with its grab bars in the large camp)
TOILET_SETS = {"S": ("WC1", "WC1", "UR", "LV", "LV", "SH", "SH"),
               "M": ("WC1", "WC1", "WC1", "UR", "UR", "LV", "LV", "SH", "SH", "SH"),
               "L": ("WCA", "WC1", "WC1", "WC1", "UR", "UR", "UR", "LV", "LV", "LV", "SH", "SH", "SH", "SH")}
SLOT = {"WC1": 1.20, "WCA": 1.80, "UR": 0.80, "LV": 0.90, "SH": 1.20}
SUPPLY_DROP = 1.00         # the riser from the wall's pipe to each fixture
MH_OUT = 1.50              # the manhole outside the front wall, the tank past it
TANK_OUT = 3.00


def users_of(lay) -> int:
    """The users at one time the tank is sized for: one at each bag, four at each ring, four staff (a design
    assumption, written on the sheet and in the BOQ)."""
    return len(lay["bags"]) + 4 * len(lay["rings"]) + 4


def toilet_layout(p) -> dict | None:
    """The toilet room's fixtures and pipes in plan (m): ``fx`` = [(type, x, y)] along the outer wall, the floor
    drains, the soil / waste / supply runs as polylines, the manhole and the septic tank, and their lengths."""
    from core import wanic_sanitary as SAN
    lay = layout(p)
    room = next((r for r in lay["rooms"] if r["name"].startswith("ห้องน้ำ")), None)
    if room is None:
        return None
    x0, y0, w, d = room["x"], room["y"], room["w"], room["d"]
    outer = y0 if y0 <= 1e-9 else y0 + d                 # the wall on the column line
    inw = 1.0 if y0 <= 1e-9 else -1.0                    # into the room
    yy = lambda off: outer + inw * off                   # noqa: E731
    # the WCs and urinals along the outer wall, the basins and showers along the opposite wall (its door kept clear)
    fx, fd = [], []
    door = (x0 + w / 2 - 0.70, x0 + w / 2 + 0.70)
    xa, xb = x0 + 0.40, x0 + 0.40
    for t in TOILET_SETS[p["size"]]:
        s_ = SLOT[t]
        if t in ("WC1", "WCA", "UR"):
            if xa + s_ > x0 + w - 0.30:
                continue
            fx.append((t, xa + s_ / 2, yy(0.45 if t != "UR" else 0.30)))
            xa += s_
        else:
            if xb + s_ > door[0] and xb < door[1]:
                xb = door[1]
            if xb + s_ > x0 + w - 0.30:
                continue
            fx.append((t, xb + s_ / 2, yy(d - 0.30)))
            if t == "SH":
                fd.append((xb + s_ / 2, yy(d - 0.80)))
            xb += s_
    fd.append((x0 + w / 2, yy(d / 2)))                   # the room's own floor drain
    soil_x = max([x_ for t, x_, _y in fx if t in ("WC1", "WCA", "UR")] + [x0])
    grey_x = max([x_ for t, x_, _y in fx if t in ("LV", "SH")] + [x0])
    mh = (x0 - MH_OUT, yy(1.0))
    tank = (x0 - TANK_OUT, yy(1.0))
    soil = [(soil_x, yy(0.25)), (x0, yy(0.25)), (mh[0], yy(0.25)), mh, tank]
    # the basins' and showers' waste along their wall, across the front wall to the manhole
    grey = [(grey_x, yy(d - 0.15)), (x0 + 0.15, yy(d - 0.15)), (x0 + 0.15, yy(0.55)), (mh[0], yy(0.55)), mh]
    fd_branch = sum(min(abs(fy - yy(d - 0.15)), abs(fy - yy(0.55))) for _fx, fy in fd)
    ends = [x_ for _t, x_, _y in fx]
    supply = [(x0 - 0.5, yy(0.15)), (max(ends), yy(0.15))]
    supply_b = [(x0 + 0.10, yy(0.15)), (x0 + 0.10, yy(d - 0.10)), (max(ends), yy(d - 0.10))]
    ln = lambda pts: sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))   # noqa: E731
    users = users_of(lay)
    return {"room": room, "fx": fx, "fd": fd, "soil": soil, "grey": grey, "supply": supply, "mh": mh, "tank": tank,
            "supply_b": supply_b,
            "L_soil": ln(soil), "L_grey": ln(grey) + fd_branch,
            "L_supply": ln(supply) + ln(supply_b) + SUPPLY_DROP * len(fx),
            "users": users, "septic": SAN.septic_pick(users), "outer": outer, "inw": inw}


def toilet_rows(p, tag) -> list:
    """The toilets' BOQ lines (sanitary ware by ว480 2.6, the pipes by 3.7 / 3.8, the tank) — what the SN sheet draws
    and the model shows."""
    from core import wanic_catalog as CAT
    tl = toilet_layout(p)
    if tl is None:
        return []
    rows = []
    cnt = {}
    for t, _x, _y in tl["fx"]:
        k = "WC1" if t == "WCA" else t
        cnt[k] = cnt.get(k, 0) + 1
        if t == "WCA":
            cnt["GB"] = cnt.get("GB", 0) + 2
    cnt["FD"] = len(tl["fd"])
    for k, n in cnt.items():
        name, item = CAT.SANITARY[k][0], CAT.SANITARY[k][1]
        rows.append({"kind": "line", "group": "sanitary", "desc": f"{tag}: {name}", "qty": n, "unit": "ชุด",
                     "mat_key": name, "lab_code": item, "basis": f"นับตามแบบ SN ห้องน้ำ {n} ชุด", "ref": f"ว480 {item}"})
    for desc, q, key, basis in (
            ("ท่อโสโครก PVC ชั้น 8.5 ขนาด Ø 4\" พร้อมข้อต่อ", tl["L_soil"], "ท่อ PVC 4\" ชั้น 8.5 (รวมข้อต่อ)",
             "แนวท่อตามแบบ: โถส้วม/โถปัสสาวะ → บ่อตรวจ → ถังบำบัด"),
            ("ท่อน้ำทิ้ง PVC ชั้น 8.5 ขนาด Ø 2\" พร้อมข้อต่อ", tl["L_grey"], "ท่อ PVC 2\" ชั้น 8.5 (รวมข้อต่อ)",
             "แนวท่อตามแบบ: อ่างล้างหน้า ฝักบัว ฟลอร์เดรน → บ่อตรวจ"),
            ("ท่อประปา PVC ชั้น 13.5 ขนาด Ø ½\" พร้อมข้อต่อ", tl["L_supply"], "ท่อ PVC ประปา ½\" ชั้น 13.5 (รวมข้อต่อ)",
             f"แนวท่อตามผนัง + ท่อขึ้นจุดใช้น้ำ {len(tl['fx'])} × {SUPPLY_DROP:.2f} ม.")):
        rows.append({"kind": "line", "group": "plumbing", "desc": f"{tag}: {desc}", "qty": q * 1.05, "unit": "ม.",
                     "mat_key": key, "lab_code": "3.7" if "8.5" in desc else "3.8",
                     "basis": f"{basis} ยาว {q:.2f} ม. × 1.05 (ข้อต่อ เศษตัด)", "ref": "ว480 3.7 / 3.8"})
    st = tl["septic"]
    rows.append({"kind": "line", "group": "plumbing", "desc": f"{tag}: ถังบำบัดน้ำเสียสำเร็จรูป {st['litres']:,} ลิตร",
                 "qty": st["count"], "unit": "ชุด", "mat_key": f"ถังบำบัดน้ำเสียสำเร็จรูป {st['litres']:,} ลิตร (พร้อมติดตั้ง)",
                 "only": "mat", "basis": f"ผู้ใช้พร้อมกัน {tl['users']} คน (กระสอบ + 4 คนต่อเวที + เจ้าหน้าที่ 4 คน — "
                                         "สมมติฐานการออกแบบ แก้ตามจริงได้)", "ref": "มยผ. 1201"})
    rows.append({"kind": "line", "group": "plumbing", "desc": f"{tag}: บ่อตรวจท่อโสโครก ค.ส.ล. 0.40×0.40 ม. พร้อมฝาปิด",
                 "qty": 1, "unit": "บ่อ", "mat_key": "บ่อตรวจ ค.ส.ล. 0.40×0.40 ม. พร้อมฝา", "only": "mat",
                 "basis": "ก่อนเข้าถังบำบัด 1 บ่อ (ตามแบบ)", "ref": "มยผ. 1201"})
    return rows
