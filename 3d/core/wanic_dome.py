# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""โดมคลุมสนามกีฬา (owner 28 Dec «เพิ่มโครงถัก สนามฟุตบอล ตามมาตรฐานในประเทศไทย»): an open building — no walls —
of ARCHED steel trusses on steel H columns, over a court whose size follows the rules of its sport.

The load path, every step checked (ASD, as the rest of the program):
  metal-sheet roof → purlins (lipped C, simple span between the trusses) → the arched truss (wanic_truss: pinned at
  one column, on slotted holes at the other, so no outward thrust on the columns; D + L and 0.6D − W uplift, the
  bottom chord braced every second node against the uplift) → the H column (a cantilever fixed at its base: the
  truss's reaction, the wind on the roof's side and the earthquake by the province) → the base plate and anchor
  bolts → the spread footing (soil pressure P/A ± 6M/a³, the uplift held by the footing and the soil above it) →
  the soil. Along the building the wind on the arch's end face goes to round-bar X-bracing in the end bays.

Court sizes: the rules each sport is played by in Thailand (the international federations'). The run-off round the
court is the user's to type — never a value made up here. Units: kg, m."""
from __future__ import annotations

import math

from core import wanic_steel as ST
from core import wanic_truss as T

#: key → (Thai name, length range (m), width range (m), default (L, W), least clear height (m) or None, source)
COURTS = {
    "futsal": ("สนามฟุตซอล", (25.0, 42.0), (16.0, 25.0), (40.0, 20.0), 4.0,
               "กติกาฟุตซอล FIFA ข้อ 1: ยาว 25–42 ม. กว้าง 16–25 ม. (นานาชาติ 38–42 × 20–25 ม.) · เพดานสูง ≥ 4 ม."),
    "football": ("สนามฟุตบอล 11 คน", (90.0, 120.0), (45.0, 90.0), (105.0, 68.0), None,
                 "กติกาฟุตบอล IFAB ข้อ 1: ยาว 90–120 ม. กว้าง 45–90 ม. (นานาชาติ 100–110 × 64–75 ม.)"),
    "basketball": ("สนามบาสเกตบอล", (28.0, 28.0), (15.0, 15.0), (28.0, 15.0), 7.0,
                   "กติกาบาสเกตบอล FIBA ข้อ 2: 28 × 15 ม. · ที่ว่างเหนือสนาม ≥ 7 ม."),
    "volleyball": ("สนามวอลเลย์บอล", (18.0, 18.0), (9.0, 9.0), (18.0, 9.0), 7.0,
                   "กติกาวอลเลย์บอล FIVB ข้อ 1: 18 × 9 ม. · ที่ว่างเหนือพื้นสนาม ≥ 7 ม."),
    "badminton": ("สนามแบดมินตัน", (13.40, 13.40), (6.10, 6.10), (13.40, 6.10), None,
                  "กติกาแบดมินตัน BWF ข้อ 1: 13.40 × 6.10 ม. (ประเภทคู่)"),
    "multi": ("ลานอเนกประสงค์", (5.0, 150.0), (5.0, 100.0), (0.0, 0.0), None, "ขนาดตามที่ผู้ใช้กำหนด"),
    # ค่ายมวยโครงถักโค้ง (owner 29 Dec): the building's size from wanic_boxing, no court lines of a sport
    "boxing": ("ค่ายมวย", (5.0, 150.0), (5.0, 60.0), (0.0, 0.0), None, "ผังค่ายมวยตามขนาดที่เลือก (เวทีมวย 7.00 × 7.00 ม.)"),
}

DEFAULTS = {"court": "futsal", "length": 0.0, "width": 0.0, "runoff": 0.0, "count": 1,
            "col_h": 6.0,             # the column's height, ground floor to the truss's bearing
            "overhang": 0.0,          # the arch run on past each column line as a cantilever (m)
            "rise_ratio": 0.15,       # the arch's rise / span
            "bay_max": 6.0,           # the most between two trusses (the purlins' span)
            "family": "pipe",         # the truss members: pipe / box / lc
            "floor_t": 0.10}          # the court floor slab (concrete on compacted fill)

SHEET_DL = 5.0                 # metal sheet 0.47 มม. kg/m² of roof
COLLATERAL = 5.0               # lamps, cables, sprinkler pipes hung from the trusses, kg/m² of plan
COL_ALLOW = 0.30               # the column's depth between the court's clear width and the trusses' span
K_COL = 2.1                    # a column fixed at its base, free at its top (a cantilever), as the car port
R_OCCS = 1.25                  # ASCE 7-16 ตาราง 12.2-1 G.: steel ordinary cantilever column system, R = 1.25
PURLINS = ("C 100×50×20×2.3", "C 100×50×20×3.2", "C 125×50×20×3.2", "C 150×50×20×3.2",
           "C 150×65×20×3.2", "C 200×75×20×3.2")
BRACE_RODS = (12, 16, 20, 25)  # round bar X-bracing, mm (SR24)
FOOT_MAX = 4.00
SHEET_TEXT = "หลังคาโดม เหล็กรีดลอน (Metal Sheet) 0.47 มม. ดัดโค้งตามโครงถัก"
PAINT_TEXT = "ทาสีกันสนิม 2 เที่ยว + สีจริง 2 เที่ยว (โครงเหล็ก)"


def params_of(data) -> dict:
    """data["dome"] with the court's default size filled in — or, when the dome is off and the boxing camp is on
    with the arched truss, the boxing camp's building (wanic_boxing.dome_params)."""
    own = (data or {}).get("dome") or {}
    if not own.get("on"):
        from core import wanic_boxing as BX
        if BX.arch_on(data):
            own = BX.dome_params(data)
    p = {**DEFAULTS, **own}
    c = COURTS.get(p["court"]) or COURTS["futsal"]
    if not float(p["length"] or 0):
        p["length"] = c[3][0]
    if not float(p["width"] or 0):
        p["width"] = c[3][1]
    return p


def court_problems(p) -> list:
    """What is wrong with the court as typed (Thai sentences); [] when it can be designed."""
    c = COURTS.get(p["court"])
    out = []
    if c is None:
        return [f"ไม่รู้จักชนิดสนาม {p['court']}"]
    if p.get("span_fix"):                                  # a building of a given size (the boxing camp)
        return []
    L, W = float(p["length"]), float(p["width"])
    if L <= 0 or W <= 0:
        out.append("กรอกความยาวและความกว้างของสนาม")
    else:
        if not c[1][0] - 1e-6 <= L <= c[1][1] + 1e-6:
            out.append(f"{c[0]} ยาว {L:g} ม. นอกช่วงตามกติกา {c[1][0]:g}–{c[1][1]:g} ม.")
        if not c[2][0] - 1e-6 <= W <= c[2][1] + 1e-6:
            out.append(f"{c[0]} กว้าง {W:g} ม. นอกช่วงตามกติกา {c[2][0]:g}–{c[2][1]:g} ม.")
        if p["court"] in ("futsal", "football") and L <= W:
            out.append("สนามต้องยาวกว่ากว้าง (เส้นข้างยาวกว่าเส้นประตู)")
    if float(p["runoff"] or 0) <= 0:
        out.append("กรอกระยะว่างรอบสนาม (Run-off) — โปรแกรมไม่ใส่ค่าให้เอง")
    return out


def layout(p) -> dict:
    """The building over the court(s): the courts side by side along the length, the run-off all round."""
    n = max(1, int(p.get("count") or 1))
    L, W, ro = float(p["length"]), float(p["width"]), float(p["runoff"])
    clear_w = W + 2 * ro
    span = round(clear_w + COL_ALLOW, 2)
    length = n * L + (n + 1) * ro
    if p.get("span_fix"):                                  # the boxing camp: column lines and length as given
        span, length = float(p["span_fix"]), float(p["length_fix"])
        clear_w, n = span - COL_ALLOW, 0
    bays = max(1, math.ceil(length / float(p["bay_max"]) - 1e-9))
    bay = length / bays
    rise = round(span * float(p["rise_ratio"]), 2)
    depth = max(0.60, math.ceil(span / 25 / 0.05 - 1e-9) * 0.05)
    panels = max(6, math.ceil(span / 1.5))
    panels += panels % 2
    xs = [round(i * bay, 4) for i in range(bays + 1)]        # the frames along the building (x)
    courts = [(ro + k * (L + ro), ro + COL_ALLOW / 2, L, W) for k in range(n)]   # x0, y0, L, W
    return {"span": span, "length": round(length, 3), "bays": bays, "bay": bay, "rise": rise, "depth": depth,
            "panels": panels, "xs": xs, "courts": courts, "col_h": float(p["col_h"]), "clear_w": clear_w}


def arch(span, rise, panels, depth, overhang=0.0):
    """The arched truss on its two column lines (x = 0 and x = span): with an ``overhang`` the arch runs on
    past each column as a cantilever, a whole number of panels (the reference carports: 1.50 m each side) — its
    supports moved in to the column lines, and the truss lowered so they sit at y = 0 (the column's head).
    Returns (truss, the overhang as built)."""
    w = span / panels
    n_oh = int(round(overhang / w)) if overhang > 0.05 else 0
    oh = n_oh * w
    S = span + 2 * oh
    t = T.make("arch", S, rise, panels + 2 * n_oh, depth)
    if not n_oh:
        return t, 0.0
    n = panels + 2 * n_oh
    ys = t.nodes[n_oh][1]
    t.nodes = [(x - oh, y - ys) for x, y in t.nodes]
    t.supports = {n_oh: "pin", n_oh + panels: "roller"}
    return t, oh


def _arc_ratio(span, rise) -> float:
    """The arch's length over its span (the roof area per m² of plan)."""
    R = (span * span / 4 + rise * rise) / (2 * rise)
    return 2 * R * math.asin(span / 2 / R) / span


def _pick_truss(t, span, bay, dead, live, uplift, family):
    """The lightest section per chord group passing D + L and 0.6D − W (the bottom chord in compression under the
    uplift braced every second node: KL = 2 × panel)."""
    cat = catalog(family)
    self_w = 10.0
    for _r in range(4):
        down = T.roof_loads(t, span, bay, dead, live, self_w)
        up = {nd: (0.0, -fy_ * 0.6 * dead / max(dead + live, 1e-9) + 0.0) for nd, (_fx, fy_) in
              T.roof_loads(t, span, bay, dead, 0.0, self_w).items()}
        # 0.6 × (dead + self) down, the uplift on the plan area each top node gathers up
        top = sorted(t.top, key=lambda i: t.nodes[i][0])
        for k, nd in enumerate(top):
            xl = t.nodes[top[k - 1]][0] if k else t.nodes[nd][0]
            xr = t.nodes[top[k + 1]][0] if k + 1 < len(top) else t.nodes[nd][0]
            fx, fy_ = up.get(nd, (0.0, 0.0))
            up[nd] = (fx, -abs(fy_) * 0.0 + fy_ + uplift * bay * (xr - xl) / 2)
        res_d, res_u = T.solve(t, down), T.solve(t, up)
        pick = {}
        for grp in ("top", "bottom", "web"):
            idx = [i for i, m in enumerate(t.members) if m[2] == grp]
            for sec in cat:
                if all(_member_ok(sec, res_d["force"][i], res_d["length"][i], grp) and
                       _member_ok(sec, res_u["force"][i], res_u["length"][i], grp) for i in idx):
                    pick[grp] = sec
                    break
            else:
                pick[grp] = cat[-1]
        tot = sum(res_d["length"])
        new_w = sum(pick[m[2]].kg_m * L_ for m, L_ in zip(t.members, res_d["length"])) / max(tot, 1e-9)
        if abs(new_w - self_w) < 0.5:
            break
        self_w = new_w
    rows = []
    for i, ((_a, _b, g), Nd, Nu, L_) in enumerate(zip(t.members, res_d["force"], res_u["force"], res_d["length"])):
        r_ = max(_ratio(pick[g], Nd, L_, g), _ratio(pick[g], Nu, L_, g))
        rows.append((i + 1, g, L_, Nd, Nu, r_))
    weight = sum(pick[m[2]].kg_m * L_ for m, L_ in zip(t.members, res_d["length"]))
    return pick, rows, weight, res_d, res_u


#: the larger STK400 pipes (JIS G 3444 / มอก. 107) a wide arch needs past the roof-truss list
BIG_PIPES = ((165.2, 5.0), (190.7, 5.3), (216.3, 5.8), (216.3, 8.2), (267.4, 6.6), (318.5, 6.9), (318.5, 10.3),
             (355.6, 11.1), (406.4, 12.7))


def catalog(family):
    """The truss sections of ``family``, lightest first — pipes with the big ones added."""
    cat = list(T.CATALOG[family])
    if family == "pipe":
        cat += [T._pipe(D, t_) for D, t_ in BIG_PIPES]
    return sorted(cat, key=lambda s: s.kg_m)


def _kl(L_, grp, N):
    return L_ * (2.0 if (grp == "bottom" and N < 0) else 1.0)


def _ratio(sec, N, L_, grp) -> float:
    cap, klr = T.allowable(sec, _kl(L_, grp, N), N < 0)
    r_ = abs(N) / cap if cap else 9.9
    if klr > (200 if N < 0 else 300):
        r_ = max(r_, 9.9)
    return r_


def _member_ok(sec, N, L_, grp) -> bool:
    return _ratio(sec, N, L_, grp) <= 1.0 + 1e-9


def _purlin(span, spacing, dead, live, uplift, fy, E):
    """(label, ratio, text, kg_m): the lightest C whose bending (0.6Fy, sag rods at mid-span) and deflection L/180
    pass under D + L and the uplift."""
    from core import wanic_calc as C
    last = None
    for lbl in PURLINS:
        s = C.section(lbl)
        w_d = (dead + live) * spacing + s["kg_m"]
        w_u = uplift * spacing - 0.6 * (dead * spacing + s["kg_m"])
        M = max(w_d, abs(w_u)) * span ** 2 / 8
        Ma = 0.6 * fy * 1e4 * s["S"]
        dfl = 5 * w_d * span ** 4 / (384 * E * 1e4 * s["I"])
        r_ = max(M / Ma, dfl / (span / 180))
        last = (lbl, r_, f"M = {M:,.0f} / Ma = {Ma:,.0f} กก.-ม. · แอ่น {dfl * 1000:.1f} / {span / 180 * 1000:.1f} มม. "
                         f"(ช่วง {span:.2f} ม. @ {spacing:.2f} ม.)", s["kg_m"])
        if r_ <= 1.0:
            break
    return last


def _footing(P, M, up, soil_t, Df, conc=2400.0, gam_s=1800.0):
    """The least square spread footing (5 cm steps, thickness by the side) holding P and M on the soil and the uplift
    ``up`` by its weight and the soil above it (× 0.9 ÷ 1.5). Returns dict."""
    a = 1.00
    while True:
        t = max(0.30, round(math.ceil(a / 5 / 0.05 - 1e-9) * 0.05, 2))
        Wf = a * a * t * conc
        Ws = a * a * max(Df - t, 0.0) * gam_s
        N = P + Wf + Ws
        e = M / N if N else 0.0
        q_max = N / (a * a) + 6 * M / a ** 3
        q_ok = q_max <= soil_t * 1000 + 1e-6 and e <= a / 6 + 1e-9
        hold = 0.9 * (Wf + Ws)
        up_ok = up <= hold / 1.5 + 1e-6
        if (q_ok and up_ok) or a >= FOOT_MAX - 1e-9:
            return {"a": round(a, 2), "t": t, "Df": Df, "q": q_max, "q_all": soil_t * 1000, "e": e, "hold": hold,
                    "up": up, "ok": q_ok and up_ok, "N": N}
        a = round(a + 0.05, 2)


STUB = 0.40                    # the pedestal under the steel column (its plate 37.5 cm and the bolts' edge distance)
STUB_BARS = "8-DB16"
STUB_TIES = "RB9 @ 0.15"


def _footing_bars(ft, P, M, fc, fy):
    """The footing's bottom mesh, both ways (WSD วสท. 1007-34): the soil's net pressure on the strip beyond the
    stub's face, M = q·a·c²/2, As = M / (fs·j·d), fs = 0.5fy (≤ 1,700), at least 0.0018·a·t; DB12 or DB16 at a
    spacing of 0.10–0.25 m. The one-way shear at d from the face and the punching shear checked."""
    a, t = ft["a"], ft["t"]
    d = t - 0.075 - 0.008
    q_net = P / (a * a) + 6 * M / a ** 3                    # kg/m², the footing's own weight left out (it rests on the soil)
    c = (a - STUB) / 2
    Mf = q_net * a * c * c / 2                              # kg·m across the whole width
    fs = min(0.5 * fy, 1700.0)
    j = 0.875
    As = Mf * 100 / (fs * j * d * 100)                      # cm²
    As = max(As, 0.0018 * a * 100 * t * 100)
    for db, area in ((12, 1.131), (16, 2.011)):
        n = max(math.ceil(As / area), math.ceil(a / 0.25) + 1)
        sp = (a - 0.15) / max(n - 1, 1)
        if sp >= 0.10:
            break
    vc = 0.29 * math.sqrt(fc)                               # WSD one-way shear, ksc
    V1 = q_net * a * max(c - d, 0.0)
    v1 = V1 / (a * 100 * d * 100)
    b0 = 4 * (STUB + d)
    Vp = q_net * (a * a - (STUB + d) ** 2)
    vp = Vp / (b0 * 100 * d * 100)
    vpc = 0.53 * math.sqrt(fc)
    return {"bars": f"{n}-DB{db}", "n": n, "db": db, "spacing": round(sp, 3), "As": As, "Mf": Mf,
            "shear": max(v1 / vc, vp / vpc), "v1": v1, "vc": vc, "vp": vp, "vpc": vpc}


def design(data, basis=None) -> dict:
    """Everything of the dome: {"p", "L" (layout), "problems", "members": [wanic_calc.Member], "truss", "purlin",
    "column", "plate", "footing", "brace", "qty"} — "members" empty when the court cannot be designed."""
    from core import wanic_calc as C
    p = params_of(data)
    probs = court_problems(p)
    out = {"p": p, "problems": probs, "members": []}
    if probs:
        return out
    b_ = basis or C.basis(data or {})
    L = layout(p)
    out["L"] = L
    fy, E = float(b_["fy_steel"]), float(b_["e_steel"])
    span, bay, rise = L["span"], L["bay"], L["rise"]
    h_top = L["col_h"] + L["depth"] + rise
    terrain = b_.get("terrain", "urban")
    wind = float(b_["wind"]) if terrain == "manual" else C.wind_by_law(terrain if terrain != "manual" else "urban", h_top)
    ar = _arc_ratio(span, rise)
    dead = SHEET_DL * ar + COLLATERAL                       # per m² of plan, the purlins added by the pick below
    live = float(b_["ll_roof"])
    r_ = rise / span
    uplift = (0.7 + r_) * wind                              # ASCE 7-16 รูป 27.3-3: arched roof, centre half −(0.7 + r)
    # purlins at the top-chord nodes
    # the truss deepened 10 cm at a time (to span/10) until its heaviest members pass — a shallow arch truss over
    # a wide court needs more depth, not ever bigger pipes
    depth = L["depth"]
    while True:
        t, oh = arch(span, rise, L["panels"], depth, float(p.get("overhang") or 0.0))
        top = sorted(t.top, key=lambda i: t.nodes[i][0])
        sp_ = max(math.dist(t.nodes[a_], t.nodes[b2]) for a_, b2 in zip(top, top[1:]))
        pl = _purlin(bay, sp_, SHEET_DL, live, uplift, fy, E)
        n_purl = len(top)
        dead_t = dead + pl[3] * n_purl / span               # the purlins' weight per m² of plan
        pick, rows, w_truss, res_d, res_u = _pick_truss(t, span + 2 * oh, bay, dead_t, live, uplift, p["family"])
        if max(r[5] for r in rows) <= 1.0 or depth >= span / 10 - 1e-9:
            break
        depth = round(depth + 0.10, 2)
    L["depth"] = depth
    L["overhang"] = oh
    h_top = L["col_h"] + max(y for _x, y in t.nodes)
    Rd = max(abs(r[1]) for r in res_d["reactions"].values())
    Rup = max((-r[1] for r in res_u["reactions"].values()), default=0.0)
    # the column: a cantilever — the wind on the roof's side face (rise + depth) over a bay, half to each column,
    # or the earthquake on the roof's mass, whichever is larger
    H_w = wind * bay * (rise + L["depth"]) / 2
    try:
        from core import wanic_lateral as LT
        SDS = float(LT.design_sds_sd1(data or {})["SDS"])
    except Exception:                                      # noqa: BLE001 — no earthquake data for the place
        SDS = 0.0
    W_roof = Rd - live * bay * span / 2                     # dead load on a column top
    Cs = SDS / R_OCCS if SDS else 0.0
    H_e = 0.7 * Cs * max(W_roof, 0.0)                       # ASD: 0.7E
    H = max(H_w, H_e)
    hc = L["col_h"]
    M = H * hc
    col = ST.pick(ST.COLUMNS, lambda s: ST.column_check(s, Rd + s.kg_m * hc, M * 0.75 if H == H_w else M,
                                                         hc, fy, K_COL))
    plate = ST.base_plate(col.sec, Rd + col.sec.kg_m * hc, M, float(b_["fc"]), fy)
    ft = _footing(Rd + col.sec.kg_m * hc, M, max(Rup - col.sec.kg_m * hc, 0.0), float(b_["soil"]), 1.50)
    ft.update(_footing_bars(ft, Rd + col.sec.kg_m * hc, M, float(b_["fc"]), float(b_.get("fy_db", 4000))))
    # the end bays' X-bracing: the wind on the arch's end face (2/3 rise × span + depth × span) shared by both ends'
    # braces, each bay's two crossing rods, one in tension
    A_end = (2 / 3 * rise + L["depth"]) * span
    F_end = wind * A_end / 2
    diag = math.hypot(bay, hc)
    # one braced bay at each end, more (the next bays in) until the rods hold; a rod Ø25 at most
    for nb in range(1, max(1, L["bays"] // 2) + 1):
        Tr = F_end * diag / bay / (2 * nb)                  # each side's braced bays share the end's wind
        rod = next((d for d in BRACE_RODS if 0.6 * 2400 * math.pi * (d / 10) ** 2 / 4 >= Tr), BRACE_RODS[-1])
        rod_r = Tr / (0.6 * 2400 * math.pi * (rod / 10) ** 2 / 4)
        if rod_r <= 1.0:
            break
    Mb = C.Member
    w_ = "ค่ายมวย" if p["court"] == "boxing" else "โดม"     # the word in the members' names
    ms = []
    LLT = f"หลังคา {live:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · ลม {wind:g} กก./ตร.ม. (กฎกระทรวง 2566 สูง {h_top:.1f} ม.)"
    ms.append(Mb("dome", f"แป{w_} {pl[0]} @ {sp_:.2f} ม.", pl[2].split(" · ")[0], "ASD 0.6Fy · แอ่น L/180", pl[1],
                 pl[2] + f" · แรงยกลม {uplift:,.0f} กก./ตร.ม. (−(0.7 + r)·q, r = {r_:.2f})", None))
    worst = max(rows, key=lambda r: r[5])
    ms.append(Mb("dome", f"โครงถักโค้ง ช่วง {span:.2f} ม. สูงโค้ง {rise:.2f} ม. ลึก {L['depth']:.2f} ม.",
                 f"N = {worst[3]:,.0f} (D+L) / {worst[4]:,.0f} (0.6D−W) กก. ชิ้นที่ {worst[0]} ({worst[1]})",
                 f"คอร์ดบน {pick['top'].label} · คอร์ดล่าง {pick['bottom'].label} · โครงข่าย {pick['web'].label}",
                 worst[5], f"น้ำหนักโครง {w_truss:,.0f} กก./ชุด · " + LLT, None))
    ms.append(Mb("dome", f"เสา{w_} {col.sec.label} สูง {hc:.2f} ม. (ยื่นจากฐาน)",
                 f"P = {Rd:,.0f} กก. · H = {H:,.0f} กก. ({'ลม' if H == H_w else 'แผ่นดินไหว'}) · M = {M:,.0f} กก.-ม.",
                 col.text, col.ratio,
                 f"D + 0.75L + 0.75W · K = {K_COL:g} · แผ่นดินไหว SDS = {SDS:.3f} R = {R_OCCS:g} → 0.7Cs·W = {H_e:,.0f} กก.",
                 None))
    fp = plate
    ms.append(Mb("dome", f"แผ่นเหล็กฐานเสา {fp['N']:g}×{fp['B']:g} ซม. หนา {fp['t']:g} มม.",
                 f"f = {fp['fp']:,.1f} กก./ตร.ซม.", f"0.35fc′ = {fp['fp_all']:,.1f} กก./ตร.ซม.",
                 fp["fp"] / fp["fp_all"], f"สลักยึด {fp['bolts']}", None))
    ms.append(Mb("dome", f"ฐานราก{w_} {ft['a']:.2f}×{ft['a']:.2f}×{ft['t']:.2f} ม. ลึก {ft['Df']:.2f} ม.",
                 f"q = {ft['q'] / 1000:,.2f} ตัน/ตร.ม. · แรงยก {ft['up']:,.0f} กก.",
                 f"ดินรับได้ {ft['q_all'] / 1000:g} ตัน/ตร.ม. · กันยก 0.9W/1.5 = {ft['hold'] / 1.5:,.0f} กก.",
                 max(ft["q"] / ft["q_all"], ft["up"] / (ft["hold"] / 1.5) if ft["hold"] else 0.0),
                 f"e = {ft['e']:.2f} ≤ a/6 = {ft['a'] / 6:.2f} ม.", None))
    ms.append(Mb("dome", f"เหล็กเสริมฐานราก{w_} {ft['bars']} @ {ft['spacing']:.2f} ม. สองทาง",
                 f"M = {ft['Mf']:,.0f} กก.-ม. · As ต้องการ {ft['As']:.2f} ตร.ซม. · v = {ft['v1']:.2f} / vp = {ft['vp']:.2f}",
                 f"As ใช้ {ft['n'] * (1.131 if ft['db'] == 12 else 2.011):.2f} ตร.ซม. · vc = {ft['vc']:.2f} / "
                 f"{ft['vpc']:.2f} กก./ตร.ซม.",
                 max(ft["As"] / (ft["n"] * (1.131 if ft["db"] == 12 else 2.011)), ft["shear"]),
                 f"WSD วสท. 1007-34 · ตอม่อ {STUB:.2f}×{STUB:.2f} ม. {STUB_BARS} ปลอก {STUB_TIES}", None))
    ms.append(Mb("dome", f"ค้ำยันทแยง เหล็กเส้นกลม Ø{rod} มม. ({'ช่วงหัว-ท้าย' if nb == 1 else f'{nb} ช่วงที่หัวและท้าย'})", f"T = {Tr:,.0f} กก.",
                 f"0.6Fy·A = {0.6 * 2400 * math.pi * (rod / 10) ** 2 / 4:,.0f} กก.", rod_r,
                 f"ลมด้านหัวโดม {F_end:,.0f} กก. ต่อปลาย", None))
    c = COURTS[p["court"]]
    clear_need = c[4]
    if clear_need:
        ms.append(Mb("dome", f"ความสูงใต้โครงหลังคาที่ขอบสนาม ≥ {clear_need:g} ม. ({c[0]})", f"{hc:.2f} ม.",
                     f"{clear_need:g} ม.", clear_need / hc if hc else 9.9, c[5], None))
    for m in ms:
        m.dl = m.dl if hasattr(m, "dl") else ""
    out.update(members=ms, truss={"pick": pick, "rows": rows, "weight": w_truss, "t": t, "Rd": Rd, "Rup": Rup},
               purlin={"label": pl[0], "spacing": sp_, "n": n_purl, "kg_m": pl[3]},
               column={"sec": col.sec, "P": Rd, "H": H, "M": M}, plate=plate, footing=ft,
               brace={"rod": rod, "T": Tr, "bays": nb}, wind=wind, uplift=uplift, SDS=SDS, dead=dead_t, live=live)
    out["qty"] = quantities(out)
    return out


def _perimeter(sec) -> float:
    """Outside perimeter (m) of a truss section by its label (Dia.D x t / □H x B x t / CHxBxCxt)."""
    lb = sec.label
    nums = [float(x) for x in lb.replace("Dia.", "").replace("□", "").replace("▭", "").replace("C", "").split("x")]
    if lb.startswith("Dia."):
        return math.pi * nums[0] / 1000
    if lb.startswith("C"):
        return 2 * (nums[0] + 2 * nums[1] + 2 * nums[2]) / 1000
    return 2 * (nums[0] + nums[1]) / 1000


def quantities(d) -> dict:
    """The take-off of the whole dome (plain numbers; the BOQ lines are made from these)."""
    L, p = d["L"], d["p"]
    frames = L["bays"] + 1
    cols = 2 * frames
    hc = L["col_h"]
    t_kg = d["truss"]["weight"] * frames
    tt = d["truss"]["t"]
    top_ = sorted(tt.top, key=lambda i: tt.nodes[i][0])
    arc = sum(math.dist(tt.nodes[a], tt.nodes[b]) for a, b in zip(top_, top_[1:]))
    purl_kg = d["purlin"]["kg_m"] * d["purlin"]["n"] * L["length"]
    col_kg = d["column"]["sec"].kg_m * hc * cols
    pl = d["plate"]
    plate_kg = pl["N"] * pl["B"] * pl["t"] / 10 * 7.85e-3 * cols          # cm × cm × cm × kg/cm³
    rod = d["brace"]["rod"]
    nb = d["brace"]["bays"]
    rod_len = nb * (4 * 2 * math.hypot(L["bay"], hc) + 4 * 2 * math.hypot(L["bay"], arc / 4))   # side and roof X, both ends
    rod_kg = rod_len * 0.00617 * rod * rod
    steel = t_kg + purl_kg + col_kg + plate_kg + rod_kg
    # the painted surface: each member's outside perimeter × its length
    pk, rows = d["truss"]["pick"], d["truss"]["rows"]
    per_t = sum(_perimeter(pk[g]) * L_ for _n, g, L_, *_r in rows) * frames
    s_c = d["column"]["sec"]
    per_c = (2 * s_c.d + 4 * s_c.bf - 2 * s_c.tw) / 100 * hc * cols
    H_, B_, C_ = (float(x) for x in d["purlin"]["label"].split(" ")[1].split("×")[:3])
    per_p = 2 * (H_ + 2 * B_ + 2 * C_) / 1000 * d["purlin"]["n"] * L["length"]
    paint = per_t + per_c + per_p
    ft = d["footing"]
    a, t_, Df = ft["a"], ft["t"], ft["Df"]
    dig = (a + 0.6) ** 2 * Df * cols
    conc_f = a * a * t_ * cols
    stub = 0.40 * 0.40 * max(Df - t_, 0.0) * cols
    lean = (a + 0.1) ** 2 * 0.05 * cols
    floor = L["length"] * L["clear_w"] * float(p["floor_t"])
    area_roof = arc * (L["length"] + 0.60)                    # 0.30 m past the end frames
    lines = sum(2 * (c[2] + c[3]) for c in L["courts"])
    # bars: the footing's mesh both ways (90° hooks 12 db up each end), the stub's 8 bars with 0.30 m feet, its ties
    hook = 12 * ft["db"] / 1000
    mesh_m = 2 * ft["n"] * (a - 0.15 + 2 * hook) * cols
    stub_h = max(Df - t_, 0.0) + 0.05
    stub_m = 8 * (stub_h + t_ - 0.075 + 0.30) * cols
    n_tie = math.ceil(stub_h / 0.15) + 1
    tie_m = n_tie * (4 * (STUB - 0.08) + 0.20) * cols
    bars = {"DB16": stub_m, "RB9": tie_m}
    bars[f"DB{ft['db']}"] = bars.get(f"DB{ft['db']}", 0.0) + mesh_m     # the boundary lines (the rest by the sport's markings)
    return {"frames": frames, "columns": cols, "truss_kg": t_kg, "purlin_kg": purl_kg, "column_kg": col_kg,
            "plate_kg": plate_kg, "rod_kg": rod_kg, "steel_kg": steel, "paint_m2": paint,
            "sheet_m2": area_roof, "dig_m3": dig, "footing_m3": conc_f, "stub_m3": stub, "lean_m3": lean,
            "fill_m3": max(dig - conc_f - stub - lean, 0.0), "floor_m3": floor, "floor_m2": L["length"] * L["clear_w"],
            "line_m": lines, "bolts": 4 * cols, "bars": bars}


def boq_rows(d) -> list:
    """[(group, description, qty, unit, price key)] for the bill (prices from the price list only)."""
    q = d["qty"]
    L, p = d["L"], d["p"]
    c = COURTS[p["court"]][0]
    tag = f"โดมคลุม{c}"
    pk = d["truss"]["pick"]
    return [
        ("earth", f"{tag}: ขุดดินฐานราก", q["dig_m3"], "ลบ.ม.", "ค่าแรงขุดดิน"),
        ("earth", f"{tag}: ถมดินคืนบดอัด", q["fill_m3"], "ลบ.ม.", "ทรายถม"),
        ("concrete", f"{tag}: คอนกรีตหยาบรองฐาน หนา 5 ซม.", q["lean_m3"], "ลบ.ม.", "คอนกรีตหยาบ"),
        ("concrete", f"{tag}: คอนกรีตฐานราก {d['footing']['a']:.2f}×{d['footing']['a']:.2f}×{d['footing']['t']:.2f} ม. "
                     f"× {q['columns']} ฐาน", q["footing_m3"], "ลบ.ม.", "คอนกรีต 240 กก./ตร.ซม."),
        ("concrete", f"{tag}: คอนกรีตตอม่อ 0.40×0.40 ม.", q["stub_m3"], "ลบ.ม.", "คอนกรีต 240 กก./ตร.ซม."),
        ("concrete", f"{tag}: พื้นสนามคอนกรีต หนา {float(p['floor_t']) * 100:g} ซม.", q["floor_m3"], "ลบ.ม.",
         "คอนกรีต 240 กก./ตร.ซม."),
        ("steel", f"{tag}: โครงถักโค้ง {q['frames']} ชุด (คอร์ดบน {pk['top'].label} · คอร์ดล่าง "
                  f"{pk['bottom'].label} · โครงข่าย {pk['web'].label})", q["truss_kg"], "กก.", "เหล็กรูปพรรณ (ทั่วไป)"),
        ("steel", f"{tag}: แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม.", q["purlin_kg"], "กก.",
         "เหล็กรูปพรรณ (ทั่วไป)"),
        ("steel", f"{tag}: เสา {d['column']['sec'].label} สูง {L['col_h']:.2f} ม. × {q['columns']} ต้น", q["column_kg"],
         "กก.", "เหล็กรูปพรรณ (ทั่วไป)"),
        ("steel", f"{tag}: แผ่นเหล็กฐานเสา {d['plate']['N']:g}×{d['plate']['B']:g} ซม. หนา {d['plate']['t']:g} มม.",
         q["plate_kg"], "กก.", "เหล็กแผ่นดำ (เพลท/ประกับ)"),
        ("steel", f"{tag}: สลักยึดฐานเสา {d['plate']['bolts']}", q["bolts"], "ตัว", "สลักเกลียวยึดฐานเสา (Anchor Bolt)"),
        ("steel", f"{tag}: ค้ำยันทแยง เหล็กเส้นกลม Ø{d['brace']['rod']} มม. พร้อมเกลียวเร่ง", q["rod_kg"], "กก.",
         "เหล็กเส้นกลม SR24"),
        ("steel", f"{tag}: {PAINT_TEXT}", q["paint_m2"], "ตร.ม.", "สีกันสนิม"),
        ("roof", f"{tag}: {SHEET_TEXT}", q["sheet_m2"], "ตร.ม.", "แผ่นเหล็กรีดลอน (Metal Sheet) 0.47 มม."),
        ("floor", f"{tag}: ทาสีเส้นสนาม กว้าง 8 ซม. (เส้นขอบสนาม)", q["line_m"], "ม.", "สีตีเส้นสนาม"),
    ]


def fix(data) -> list:
    """«แก้ไขให้ผ่าน» for what the sizing loop cannot change by itself: the columns raised to the sport's least
    clear height. Returns the lines that say what changed."""
    p = params_of(data)
    need = COURTS[p["court"]][4]
    out = []
    if need and float(p["col_h"]) < need - 1e-9:
        data.setdefault("dome", {})["col_h"] = need
        out.append(f"เสาโดม: สูง {float(p['col_h']):.2f} → {need:.2f} ม. (ที่ว่างเหนือสนาม{COURTS[p['court']][0][4:]} "
                   f"≥ {need:g} ม.)")
    return out


TAG = "โดมคลุม"                # every BOQ line of the dome carries it (BOQ แยกรายอาคาร)


def enabled(data) -> bool:
    if ((data or {}).get("dome") or {}).get("on"):
        return True
    from core import wanic_boxing as BX
    return BX.arch_on(data)


def title(d) -> str:
    """«โดมคลุมสนามฟุตซอล» / «ค่ายมวย (โครงถักโค้ง) ขนาดใหญ่» — the name the BOQ, the model and the book use."""
    if d["p"]["court"] == "boxing":
        return f"ค่ายมวย (โครงถักโค้ง) {d['p'].get('size_name', '')}".strip()
    return f"โดมคลุม{COURTS[d['p']['court']][0]}"


def checks(data, b_) -> list:
    """The dome's members for the calculation (group «dome»); one failing line when the court is not complete."""
    out = []
    for j in jobs(data):
        d = design(j, b_)
        if d["problems"]:
            from core import wanic_calc as C
            out.append(C.Member("dome", "โดมคลุมสนาม: ข้อมูลยังไม่ครบ", " · ".join(d["problems"]), "-", 9.9,
                                "กรอกในแผง «โดมคลุมสนาม»", None))
        else:
            out.extend(d["members"])
    return out


# ---- the 3-D model -------------------------------------------------------------------------------
GAP_HOUSE = 6.00               # from the house's plan to the dome when both are in the job


def own_on(data) -> bool:
    """The sports dome itself is in the job (not only the boxing camp's arched truss)."""
    return bool(((data or {}).get("dome") or {}).get("on"))


def camp_shift(data) -> float:
    """How far the boxing camp stands past the dome along x when both are in the job (the dome's length, its
    footing and GAP_HOUSE clear) — 0 with no dome or a dome whose data is not complete."""
    if not own_on(data):
        return 0.0
    try:
        d = design(data)
    except Exception:                                   # noqa: BLE001 - no shift rather than no camp
        return 0.0
    if d["problems"]:
        return 0.0
    return round(float(d["L"]["length"]) + float(d["footing"]["a"]) + GAP_HOUSE, 2)


def camp_view(data) -> dict:
    """The job as the boxing camp's arched truss sees it: the dome's own entry set aside (so params_of reads the
    camp), the camp moved past the dome. Owner 29 Dec «มาไม่ครบ»: with the dome ticked as well, the one engine
    served the dome and the camp lost its frame, roof and floor."""
    d = dict(data or {})
    d["_camp_dx"] = camp_shift(data)
    d["dome"] = {}
    return d


def jobs(data) -> list:
    """Every arched-truss building of the job, each as the engine reads it: the dome, then the boxing camp."""
    from core import wanic_boxing as BX
    out = []
    if own_on(data):
        out.append(data)
    if BX.arch_on(data):
        out.append(camp_view(data))
    return out


def origin(data) -> tuple:
    """Where the dome stands: (0, 0) alone, else beside the house (past its largest x, GAP_HOUSE clear); the boxing
    camp (camp_view) a further ``_camp_dx`` past the dome."""
    dx = float((data or {}).get("_camp_dx") or 0.0)
    rooms = [r for f in (data or {}).get("floors") or [] for r in f.get("rooms") or []]
    if not rooms:
        return dx, 0.0
    return max(r["x"] + r["w"] for r in rooms) + GAP_HOUSE + dx, min(r["y"] for r in rooms)


def members(data) -> list:
    """Every arched-truss building of the job in 3-D (the dome, the boxing camp's arched truss)."""
    return [g for j in jobs(data) for g in _members_one(j)]


def _members_one(data) -> list:
    """The dome as 3-D groups (part «structure», kind «dome»): footings, stubs, the court floor and its lines, the
    H columns on their plates, the arched trusses, the purlins, the end-bay X-bracing and the curved roof sheet."""
    if not enabled(data):
        return []
    d = design(data)
    if d["problems"]:
        return []
    from core import wanic_building as B
    L, ft = d["L"], d["footing"]
    ox, oy = origin(data)
    gz = -B.floor_lift(B.settings_of(data))
    span, length, hc = L["span"], L["length"], L["col_h"]
    conc = {"color": (0.80, 0.79, 0.76)}
    court = {"color": (0.22, 0.45, 0.33)}
    line = {"color": (0.97, 0.97, 0.97)}
    steel = {"color": (0.30, 0.33, 0.37)}
    sheet = {"color": (0.78, 0.80, 0.82)}
    c_name = COURTS[d["p"]["court"]][0]
    size = f"{span:.2f} × {length:.2f} ม."
    info = [("ชนิด", title(d)), ("ขนาด", size)]
    out = []

    def put(bx, name, ifc, what):
        g = bx.group(f"{name} · {title(d)}", "structure", "dome", "โดมคลุมสนาม", ifc)
        if g is not None:
            B._tag(g, "structure", "dome", "โดมคลุมสนาม", info + [("ส่วน", what)], key=name)
            out.append(g)
    ys = (0.0, span)
    fb = B._Boxes((ox, oy), (1.0, 0.0), gz)
    a, t_, Df = ft["a"], ft["t"], ft["Df"]
    for x in L["xs"]:
        for y in ys:
            fb.box(x - a / 2, x + a / 2, y - a / 2, y + a / 2, -Df, -Df + t_, conc)
            fb.box(x - STUB / 2, x + STUB / 2, y - STUB / 2, y + STUB / 2, -Df + t_, 0.05, conc)
    put(fb, "ฐานรากและตอม่อ", "IfcFooting", f"ฐานราก {a:.2f}×{a:.2f}×{t_:.2f} ม. ตอม่อ {STUB:.2f}×{STUB:.2f} ม.")
    ft_ = float(d["p"]["floor_t"])
    fl = B._Boxes((ox, oy), (1.0, 0.0), gz)
    fl.box(0.0, length, COL_ALLOW / 2, span - COL_ALLOW / 2, -ft_ + 0.05, 0.05, court)
    put(fl, "พื้นสนามคอนกรีต", "IfcSlab", f"พื้นคอนกรีต หนา {ft_:.2f} ม.")
    ln = B._Boxes((ox, oy), (1.0, 0.0), gz)
    w8 = 0.08
    for cx, cy, cl, cw in L["courts"]:
        for s0, s1, d0, d1 in ((cx, cx + cl, cy, cy + w8), (cx, cx + cl, cy + cw - w8, cy + cw),
                               (cx, cx + w8, cy, cy + cw), (cx + cl - w8, cx + cl, cy, cy + cw),
                               (cx + cl / 2 - w8 / 2, cx + cl / 2 + w8 / 2, cy, cy + cw)):
            ln.box(s0, s1, d0, d1, 0.05, 0.053, line)
    put(ln, "เส้นสนาม", "IfcCovering", "เส้นขอบสนามและเส้นกึ่งกลาง กว้าง 8 ซม.")
    sec = d["column"]["sec"]
    cb = B._Boxes((ox, oy), (1.0, 0.0), gz)
    hb, hd, tw, tf = sec.bf / 100 / 2, sec.d / 100 / 2, sec.tw / 100 / 2, sec.tf / 100
    pl = d["plate"]
    for x in L["xs"]:
        for y in ys:
            cb.box(x - pl["B"] / 200, x + pl["B"] / 200, y - pl["N"] / 200, y + pl["N"] / 200, 0.05,
                   0.05 + pl["t"] / 1000, steel)
            z0 = 0.05 + pl["t"] / 1000
            for yy0, yy1 in ((y - hd, y - hd + tf), (y + hd - tf, y + hd)):        # the flanges across y
                cb.box(x - hb, x + hb, yy0, yy1, z0, hc, steel)
            cb.box(x - tw, x + tw, y - hd + tf, y + hd - tf, z0, hc, steel)      # the web
    put(cb, "เสาเหล็ก H บนแผ่นฐาน", "IfcColumn", f"เสา {sec.label} มม. แผ่นฐาน {pl['N']:g}×{pl['B']:g} ซม. "
                                               f"หนา {pl['t']:g} มม.")
    # the trusses: every member as a bar of its section's depth in the frame's plane (s across, z up)
    t = d["truss"]["t"]
    pk = d["truss"]["pick"]
    tb = B._Boxes((ox, oy), (0.0, 1.0), gz)                 # s = y, d = −(x − ox)
    for x in L["xs"]:
        for a_, b_, g_ in t.members:
            (s1, z1), (s2, z2) = t.nodes[a_], t.nodes[b_]
            z1, z2 = z1 + hc, z2 + hc
            r_ = _perimeter(pk[g_]) / math.pi / 2              # half the section's width
            Lm = math.hypot(s2 - s1, z2 - z1) or 1.0
            ns, nz = -(z2 - z1) / Lm * r_, (s2 - s1) / Lm * r_
            tb.prism([(s1 + ns, z1 + nz), (s2 + ns, z2 + nz), (s2 - ns, z2 - nz), (s1 - ns, z1 - nz)],
                     -x - r_, -x + r_, steel)
    put(tb, "โครงถักโค้ง", "IfcBeam", f"คอร์ดบน {pk['top'].label} · คอร์ดล่าง {pk['bottom'].label} · "
                                      f"โครงข่าย {pk['web'].label}")
    # the purlins on the top-chord nodes, along the building
    pb = B._Boxes((ox, oy), (1.0, 0.0), gz)
    H_, B_ = (float(v) / 1000 for v in d["purlin"]["label"].split(" ")[1].split("×")[:2])
    r_top = _perimeter(pk["top"]) / math.pi / 2
    for nd in t.top:
        s, z = t.nodes[nd]
        pb.box(-0.30, length + 0.30, s - B_ / 2, s + B_ / 2, hc + z + r_top, hc + z + r_top + H_, steel)
    put(pb, "แปเหล็ก", "IfcMember", f"แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม.")
    # the roof sheet over the purlins, the arch in short straight pieces
    rf = B._Boxes((ox, oy), (0.0, 1.0), gz)
    top = sorted(t.top, key=lambda i: t.nodes[i][0])
    pts = [(t.nodes[i][0], t.nodes[i][1] + hc + r_top + H_) for i in top]
    for (s1, z1), (s2, z2) in zip(pts, pts[1:]):
        rf.prism([(s1, z1), (s2, z2), (s2, z2 + 0.01), (s1, z1 + 0.01)], -(length + 0.30), 0.30, sheet)
    put(rf, "หลังคาเหล็กรีดลอนโค้ง", "IfcRoof", SHEET_TEXT)
    # the X-bracing in the end bays: the side walls (column lines) and the roof (on the top chord's quarter points)
    br = B._Boxes((ox, oy), (1.0, 0.0), gz)
    rr = d["brace"]["rod"] / 2000
    nb = d["brace"]["bays"]
    bays = sorted(set(list(range(nb)) + list(range(L["bays"] - nb, L["bays"]))))
    for k in bays:
        xa, xb = L["xs"][k], L["xs"][k + 1]
        for y in ys:
            for (p, q) in (((xa, 0.3), (xb, hc)), ((xa, hc), (xb, 0.3))):
                n_ = 12
                for i in range(n_):
                    s0 = p[0] + (q[0] - p[0]) * i / n_
                    s1_ = p[0] + (q[0] - p[0]) * (i + 1) / n_
                    zz = p[1] + (q[1] - p[1]) * (i + 0.5) / n_
                    br.box(s0, s1_, y - rr, y + rr, zz - rr, zz + rr, steel)
    put(br, "ค้ำยันทแยง", "IfcMember", f"เหล็กเส้นกลม Ø{d['brace']['rod']} มม. พร้อมเกลียวเร่ง")
    return out
