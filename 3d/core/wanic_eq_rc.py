# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""โครงต้านแรงดัด คสล. ความเหนียวปานกลาง (IMF) และพิเศษ (SMF) — รายละเอียดตาม ACI 318-19 บทที่ 18
(มยผ. 1301/1302-61 ให้ใช้ระบบโครงสร้างและค่า R ตามระดับความเหนียว — ระบบที่เลือกต้องมีรายละเอียดนี้).

Run on the building's own frame when ``wanic_lateral.params_of(data)["system"]`` is ``rc_imf`` or
``rc_smf`` (the ordinary frame, ``rc_omf``, needs none of it):

* คาน (18.4.2 IMF / 18.6 SMF) — the section's proportions, the steel ratio, the positive steel at the
  face (≥ ⅓ / ½ of the negative), the hoop zone 2h from each face and its spacing, and the design shear
  from the end moments: Ve = (M₁ + M₂)/ln + wu·ln/2 with wu = 1.2D + 1.0L, the moments Mn (IMF) or
  Mpr at 1.25 fy (SMF, Vc = 0 when the sway shear is at least half of Ve);
* เสา (18.4.3 / 18.7) — the least side and its ratio (SMF), 1–6 % steel, the zone lo and its hoop
  spacing, Ash (SMF), the design shear from the column moments, and strong column – weak beam
  ΣMnc ≥ 1.2 ΣMnb at every joint (SMF);
* จุดต่อคาน-เสา (18.4.4.7 / 18.8) — Vj = α·fy·(As top + As bottom of the beams) − Vcol (α 1.0 IMF,
  1.25 SMF), φVn = 0.85·γ·√fc′·Aj with γ by the faces the beams confine (Table 18.8.4.3), and the
  column depth ≥ 20 db of the beam bars through it (SMF, 18.8.2.3).

Units inside: N, mm, MPa; the library keeps m and the bars as ``2-DB16``; the calc's fc and fy are ksc.
"""
from __future__ import annotations

import math

KSC = 0.0980665                  # 1 ksc in MPa
SYSTEMS = ("rc_imf", "rc_smf")


def applies(data) -> bool:
    from core import wanic_lateral as LT
    p = LT.params_of(data)
    return bool(p.get("eq_on")) and p.get("system") in SYSTEMS


def system_of(data) -> str:
    from core import wanic_lateral as LT
    return str(LT.params_of(data).get("system") or "rc_omf")


# ---------------------------------------------------------------- sections

def bar_points(b, h, cover, bar, tie_d):
    """The main bars of a tied column, b × h (mm), placed round the perimeter: the four corners, the rest
    shared out along the faces (the longer faces first). [(x, y)] from the bottom-left corner."""
    n = max(int(bar.n), 4)
    e = cover + tie_d + bar.d / 2.0
    xs, ys = (e, b - e), (e, h - e)
    pts = [(xs[0], ys[0]), (xs[1], ys[0]), (xs[0], ys[1]), (xs[1], ys[1])]
    rest = n - 4
    nb = nh = 0                                # extra bars per face along b and along h
    while rest > 0:
        if (b >= h and nb <= nh) or (h > b and nh < nb):
            nb += 1
        else:
            nh += 1
        rest -= 2
    for k in range(1, nb + 1):
        x = xs[0] + (xs[1] - xs[0]) * k / (nb + 1)
        pts += [(x, ys[0]), (x, ys[1])]
    for k in range(1, nh + 1):
        y = ys[0] + (ys[1] - ys[0]) * k / (nh + 1)
        pts += [(xs[0], y), (xs[1], y)]
    return pts[:max(n, 4)] if n >= 4 else pts


def section_Mn(b, h, layers, fc, fy, P=0.0) -> float:
    """Nominal moment (N·mm) of a b × h section bent about the axis across b, the compression face at
    y = h, for the axial load P (N, + compression); ``layers`` [(y from the bottom, As mm²)]. Whitney
    block β1 (ACI 22.2.2.4), εcu 0.003, Es 200 GPa."""
    beta = 0.85 if fc <= 28 else max(0.65, 0.85 - 0.05 * (fc - 28) / 7)
    Es = 200000.0

    def forces(c):
        a = min(beta * c, h)
        Cc = 0.85 * fc * a * b
        F, M = Cc, Cc * (h / 2 - a / 2)
        for y, As in layers:
            dd = h - y                                  # depth of the layer from the compression face
            eps = 0.003 * (c - dd) / c
            fs = max(-fy, min(fy, eps * Es))
            if dd < a:                                  # the bar sits in the block: its concrete counted once
                fs -= 0.85 * fc
            F += fs * As
            M += fs * As * (h / 2 - dd)
        return F, M

    lo, hi = 1e-3, 3.0 * h
    for _ in range(80):
        c = (lo + hi) / 2
        F, _M = forces(c)
        if F > P:
            hi = c
        else:
            lo = c
    return max(forces((lo + hi) / 2)[1], 0.0)


def beam_Mn(b, h, c_top, c_bot, As_top, As_bot, fc, fy, sag: bool) -> float:
    """Mn (N·mm) of a beam, ``c_top`` / ``c_bot`` the distances (mm) from the faces to the bar centres:
    sagging (the bottom bars in tension, the top face in compression) or hogging."""
    if sag:
        return section_Mn(b, h, [(h - c_top, As_top), (c_bot, As_bot)], fc, fy)
    return section_Mn(b, h, [(c_top, As_top), (h - c_bot, As_bot)], fc, fy)    # turned over


def column_Mn(spec, fc, fy, P, depth="h") -> float:
    """Mn (N·mm) of a tied column of the library at the axial P (N), bent so that ``depth`` ("b" or "h")
    is the lever arm."""
    from core import wanic_rc as R
    b, h = float(spec.get("b", 0.2)) * 1000, float(spec.get("h", 0.2)) * 1000
    bar, tie = R.parse_bar(spec.get("main")), R.parse_bar(spec.get("tie"))
    if not bar or not bar.n:
        return 0.0
    cover = R.cover_of(spec, "column") * 1000
    pts = bar_points(b, h, cover, bar, tie.d if tie else 6)
    A = math.pi * bar.d ** 2 / 4
    if depth == "b":                       # lever across b: swap the axes
        b, h = h, b
        pts = [(y, x) for x, y in pts]
    layers = {}
    for _x, y in pts:
        layers[round(y, 3)] = layers.get(round(y, 3), 0.0) + A
    return section_Mn(b, h, sorted(layers.items()), fc, fy, P)


# ---------------------------------------------------------------- the frame

def _basis(data):
    from core import wanic_calc as C
    g = C.analyse(data)
    b_ = g["basis"]
    fc = float(b_.get("fc", 240) or 240) * KSC
    fy = float(b_.get("fy_db", 4000) or 4000) * KSC
    fyt = float(b_.get("fy_rb", 2400) or 2400) * KSC
    return g, fc, fy, fyt


def _bars(spec, key):
    from core import wanic_rc as R
    return R.parse_bar(spec.get(key))


def _area(bar) -> float:
    return bar.n * math.pi * bar.d ** 2 / 4 if bar and bar.n else 0.0


def _col_at(E):
    """{(x, y, floor): column} of the frame."""
    return {(round(c["x"], 3), round(c["y"], 3), int(c.get("floor", 0))): c for c in E["columns"]}


def beam_rows(data, g=None, fc=None, fy=None, fyt=None) -> list:
    """One row per frame-beam span (both ends on columns): [{"mark", "where", "checks": [(ok, text)]}]."""
    from core import wanic_building as B
    from core import wanic_rc as R
    from core import wanic_seismic_detail as SD
    if g is None:
        g, fc, fy, fyt = _basis(data)
    smf = system_of(data) == "rc_smf"
    E = B.elements(data)
    lib = E["lib"]
    cols = _col_at(E)
    out = []
    seen = set()
    for run in g.get("beam_runs") or []:
        if run.get("ground"):
            continue                                    # ground tie beams: 18.13, not the frame
        mark = run.get("mark")
        sp = lib.get(mark) or {}
        lvl = int(run.get("level", 0))
        for (a0, a1), span in run.get("segs") or []:
            line = float(run.get("line", 0.0))
            p0 = (a0, line) if run.get("axis") == "x" else (line, a0)
            p1 = (a1, line) if run.get("axis") == "x" else (line, a1)
            f_ = lvl - 1                                  # the storey whose columns carry this level
            c0 = cols.get((round(p0[0], 3), round(p0[1], 3), f_))
            c1 = cols.get((round(p1[0], 3), round(p1[1], 3), f_))
            if not (c0 and c1):
                continue                                  # a secondary beam: not part of the frame
            key = (mark, lvl, round(span.L, 2))
            if key in seen:
                continue
            seen.add(key)
            along = "b" if run.get("axis") == "x" else "h"        # the column side along the beam
            out.append(_beam_row(sp, mark, run["name"], span, float((lib.get(c0["mark"]) or {}).get(along, 0.2)),
                                 float((lib.get(c1["mark"]) or {}).get(along, 0.2)), fc, fy, fyt, smf, SD))
    return out


def _beam_row(sp, mark, where, span, w0, w1, fc, fy, fyt, smf, SD):
    from core import wanic_rc as R
    b, h = float(sp.get("b", 0.2)) * 1000, float(sp.get("h", 0.4)) * 1000
    top, bot, st = _bars(sp, "top"), _bars(sp, "bot"), _bars(sp, "stir")
    cover = R.cover_of(sp, "beam") * 1000
    sd = st.d if st else 6
    dt = cover + sd + (top.d if top else 12) / 2
    db_ = cover + sd + (bot.d if bot else 12) / 2
    d = h - db_
    ln = max(span.L * 1000 - (w0 + w1) / 2 * 1000, 1.0)                 # face to face
    At, Ab = _area(top), _area(bot)
    ch = []
    nm = "SMF" if smf else "IMF"
    if smf:
        ch.append((ln >= 4 * d - 1e-6, f"ช่วงสุทธิ ln {ln / 1000:.2f} ม. ≥ 4d = {4 * d / 1000:.2f} ม. (18.6.2.1a)"))
        bmin = min(0.3 * h, 250.0)
        ch.append((b >= bmin - 1e-6, f"กว้าง {b / 10:.0f} ซม. ≥ min(0.3h, 25 ซม.) = {bmin / 10:.1f} ซม. (18.6.2.1b)"))
        rho = max(At, Ab) / (b * d) if b * d else 0
        ch.append((rho <= 0.025 + 1e-9, f"ρ {rho * 100:.2f} % ≤ 2.5 % (18.6.3.1)"))
        ch.append(((top and top.n >= 2) and (bot and bot.n >= 2),
                   "เหล็กบนและล่างต่อเนื่องอย่างน้อย 2 เส้น (18.6.3.1)"))
        ch.append((Ab >= 0.5 * At - 1e-6, f"เหล็กล่างที่หน้าเสา {Ab:.0f} ≥ ½ เหล็กบน {0.5 * At:.0f} มม.² (18.6.3.2)"))
    else:
        ch.append((Ab >= At / 3 - 1e-6, f"เหล็กล่างที่หน้าเสา {Ab:.0f} ≥ ⅓ เหล็กบน {At / 3:.0f} มม.² (18.4.2.2)"))
    # the hoop zone and its spacing
    dmin = min(top.d if top else 99, bot.d if bot else 99)
    if smf:
        s_req = min(d / 4, 6 * dmin, 150.0)
        cl = "18.6.4.4"
    else:
        s_req = min(d / 4, 8 * dmin, 24 * sd, 300.0)
        cl = "18.4.2.4"
    zone, s_e = R.end_stirrups(sp)                    # what the drawings and the schedule give
    s_end = s_e * 1000
    ch.append((s_end <= s_req + 0.5, f"ปลอกช่วงปลาย @{s_end / 10:.1f} ≤ {s_req / 10:.1f} ซม. (min d/4, "
                                     f"{'6' if smf else '8'}db{'' if smf else ', 24ds, 30 ซม.'}{', 15 ซม.' if smf else ''}) — {cl}"))
    ch.append((zone * 1000 >= 2 * h - 1e-6, f"ช่วงปลอกถี่ {zone:.2f} ม. ≥ 2h = {2 * h / 1000:.2f} ม. "
                                                   f"จากหน้าเสา ปลอกแรก ≤ 5 ซม. ({cl})"))
    # design shear from the end moments
    k = 1.25 if smf else 1.0
    Msag = beam_Mn(b, h, dt, db_, At, Ab, fc, k * fy, True)
    Mhog = beam_Mn(b, h, dt, db_, At, Ab, fc, k * fy, False)
    wu = (1.2 * span.wd + 1.0 * span.wl) * 9.80665 / 1000.0          # kg/m → N/mm
    Vsway = (Msag + Mhog) / ln
    Ve = Vsway + wu * ln / 2
    Av = 2 * math.pi * sd ** 2 / 4
    Vs = Av * fyt * d / s_end
    Vc = 0.0 if (smf and Vsway >= 0.5 * Ve) else 0.17 * math.sqrt(fc) * b * d
    phiVn = 0.75 * (Vc + min(Vs, 0.66 * math.sqrt(fc) * b * d))
    ch.append((phiVn >= Ve - 1e-6,
               f"Ve = ({'Mpr' if smf else 'Mn'}⁺ + {'Mpr' if smf else 'Mn'}⁻)/ln + wu·ln/2 = "
               f"({Msag / 9.80665e6:.2f} + {Mhog / 9.80665e6:.2f}) ตัน-ม./{ln / 1000:.2f} + "
               f"{wu * 1000 / 9.80665:.0f}·{ln / 1000:.2f}/2 = {Ve / 9806.65:.2f} ตัน ≤ φVn {phiVn / 9806.65:.2f} ตัน"
               f"{' (Vc = 0)' if Vc == 0 else ''} ({'18.6.5' if smf else '18.4.2.3'})"))
    return {"mark": mark, "where": where, "system": nm, "checks": ch,
            "ok": all(o for o, _t in ch), "Mpr": (Msag, Mhog)}


def column_rows(data, g=None, fc=None, fy=None, fyt=None) -> list:
    """One row per column mark and storey."""
    from core import wanic_building as B
    from core import wanic_rc as R
    from core import wanic_seismic_detail as SD
    if g is None:
        g, fc, fy, fyt = _basis(data)
    smf = system_of(data) == "rc_smf"
    E = B.elements(data)
    lib = E["lib"]
    H = float(E["settings"]["floor_h"]) * 1000
    P_of = {(round(c["x"], 3), round(c["y"], 3), c["floor"]): c["P"] for c in g.get("cards") or []}
    out, seen = [], set()
    for c in E["columns"]:
        key = (c["mark"], int(c.get("floor", 0)))
        if key in seen:
            continue
        seen.add(key)
        sp = lib.get(c["mark"]) or {}
        b, h = float(sp.get("b", 0.2)) * 1000, float(sp.get("h", 0.2)) * 1000
        main, tie = _bars(sp, "main"), _bars(sp, "tie")
        cover = R.cover_of(sp, "column") * 1000
        td = tie.d if tie else 6
        As = _area(main)
        rho = As / (b * h) if b * h else 0
        hb = max((float((lib.get(e["mark"]) or {}).get("h", 0.4)) for e in E["beams"]
                  if not e.get("ground") and e.get("level") == c.get("floor", 0) + 1), default=0.4) * 1000
        lu = max(H - hb, 1.0)
        ch = []
        if smf:
            ch.append((min(b, h) >= 300 - 1e-6, f"ด้านแคบ {min(b, h) / 10:.0f} ซม. ≥ 30 ซม. (18.7.2.1a)"))
            ch.append((min(b, h) / max(b, h) >= 0.4 - 1e-9, f"สัดส่วนด้าน {min(b, h) / max(b, h):.2f} ≥ 0.4 (18.7.2.1b)"))
        ch.append((0.01 - 1e-9 <= rho <= 0.06 + 1e-9, f"เหล็กยืน {rho * 100:.2f} % (1–6 %, {'18.7.4.1' if smf else '10.6.1.1'})"))
        lo_req = max(h, b, lu / 6, 450.0)
        dmin = main.d if main else 12
        if smf:
            hx = max((max(b, h) - 2 * cover) / 2, 1.0)            # the bars held by the hoop and the cross-ties
            so = min(max(100 + (350 - hx) / 3, 100.0), 150.0)
            s_req = min(min(b, h) / 4, 6 * dmin, so)
            cl = "18.7.5.1–18.7.5.3"
        else:
            s_req = min(8 * dmin, 24 * td, min(b, h) / 2, 300.0)
            cl = "18.4.3.3"
        s_end = R.COL_END_S * 1000                               # the end zone the drawings give
        ch.append((R.COL_END_ZONE * 1000 >= lo_req - 1e-6,
                   f"ช่วงปลอกถี่ lo {R.COL_END_ZONE:.2f} ม. ≥ max(h, lu/6, 45 ซม.) = {lo_req / 1000:.2f} ม. ({cl})"))
        ch.append((s_end <= s_req + 0.5, f"ปลอกในช่วง lo @{s_end / 10:.1f} ≤ {s_req / 10:.1f} ซม. ({cl})"))
        if smf:
            bc = min(b, h) - 2 * cover
            Ach = (b - 2 * cover) * (h - 2 * cover)
            need = max(0.3 * (b * h / Ach - 1) * fc / fyt, 0.09 * fc / fyt) * s_end * bc
            legs = 2 + max(0, (int(main.n) - 4) // 4) if main else 2
            Ash = legs * math.pi * td ** 2 / 4
            ch.append((Ash >= need - 1e-6, f"Ash {Ash:.0f} ≥ {need:.0f} มม.² ({legs} ขา Ø{td}, Table 18.7.5.4 (a)(b))"))
        # design shear from the column ends
        P = (P_of.get((round(c["x"], 3), round(c["y"], 3), c.get("floor", 0))) or 0.0) * 9.80665
        k = 1.25 if smf else 1.0
        Mn = column_Mn(sp, fc, k * fy, P, "h")
        Ve = 2 * Mn / lu
        d = h - cover - td - dmin / 2
        legs = 2
        Vs = legs * math.pi * td ** 2 / 4 * fyt * d / s_end
        Vc = 0.17 * (1 + P / (14 * b * h)) * math.sqrt(fc) * b * d
        phiVn = 0.75 * (Vc + min(Vs, 0.66 * math.sqrt(fc) * b * d))
        ch.append((phiVn >= Ve - 1e-6, f"Ve = 2·{'Mpr' if smf else 'Mn'}/lu = 2·{Mn / 9.80665e6:.2f}/{lu / 1000:.2f} = "
                                       f"{Ve / 9806.65:.2f} ตัน ≤ φVn {phiVn / 9806.65:.2f} ตัน "
                                       f"({'18.7.6' if smf else '18.4.3.1'})"))
        out.append({"mark": c["mark"], "where": f"ชั้น {int(c.get('floor', 0)) + 1}", "system": "SMF" if smf else "IMF",
                    "checks": ch, "ok": all(o for o, _t in ch)})
    return out


def joint_rows(data, g=None, fc=None, fy=None, fyt=None) -> list:
    """Every beam-column joint of the frame above the ground: its shear, its γ, the bar-depth rule (SMF)
    and strong column – weak beam (SMF)."""
    from core import wanic_building as B
    from core import wanic_rc as R
    if g is None:
        g, fc, fy, fyt = _basis(data)
    smf = system_of(data) == "rc_smf"
    E = B.elements(data)
    lib = E["lib"]
    H = float(E["settings"]["floor_h"]) * 1000
    nfl = len(E.get("floors") or [1])
    P_of = {(round(c["x"], 3), round(c["y"], 3), c["floor"]): c["P"] for c in g.get("cards") or []}
    cols = _col_at(E)
    out, seen = [], set()
    for (x, y, f_), c in sorted(cols.items()):
        lvl = f_ + 1
        arms = {}
        for e in E["beams"]:
            if e.get("ground") or int(e.get("level", -1)) != lvl:
                continue
            for p_, q_ in ((e["p0"], e["p1"]), (e["p1"], e["p0"])):
                if abs(p_[0] - x) < 1e-3 and abs(p_[1] - y) < 1e-3:
                    dx, dy = q_[0] - p_[0], q_[1] - p_[1]
                    side = ("+x" if dx > 0 else "-x") if abs(dx) > abs(dy) else ("+y" if dy > 0 else "-y")
                    arms[side] = e["mark"]
        if not arms:
            continue
        cs = lib.get(c["mark"]) or {}
        bc, hc = float(cs.get("b", 0.2)) * 1000, float(cs.get("h", 0.2)) * 1000
        top_col = (round(x, 3), round(y, 3), f_ + 1) in cols
        faces = len(arms)
        for axis in ("x", "y"):
            pair = [arms.get(f"+{axis}"), arms.get(f"-{axis}")]
            pair_ = [m for m in pair if m]
            if not pair_:
                continue
            bs = [lib.get(m) or {} for m in pair_]
            # the side of the column along the beam is the joint's depth
            hcol = bc if axis == "x" else hc
            wcol = hc if axis == "x" else bc
            k = 1.25 if smf else 1.0
            T = 0.0
            Mb = 0.0
            dbmax = 0
            for sp in bs:
                top, bot = _bars(sp, "top"), _bars(sp, "bot")
                # both beams: one pulls its top bars, the other its bottom bars; one beam: the larger of the two
                T += k * fy * (_area(top) + _area(bot) if len(pair_) == 2 else max(_area(top), _area(bot)))
                dbmax = max(dbmax, top.d if top else 0, bot.d if bot else 0)
                bb, hh = float(sp.get("b", 0.2)) * 1000, float(sp.get("h", 0.4)) * 1000
                cover = R.cover_of(sp, "beam") * 1000
                st = _bars(sp, "stir")
                sd = st.d if st else 6
                dt = cover + sd + (top.d if top else 12) / 2
                dbb = cover + sd + (bot.d if bot else 12) / 2
                Mb += beam_Mn(bb, hh, dt, dbb, _area(top), _area(bot), fc, fy, False)
            # the column shear the same moments put on it: ΣM (≈ T·0.9 d) over the storey height
            Vcol = (T * 0.9 * max(float(bs[0].get("h", 0.4)) * 1000 - 60, 1.0)) / H
            Vj = T - Vcol
            bw = min(float(sp.get("b", 0.2)) * 1000 for sp in bs)
            bj = min(wcol, bw + hcol, bw + 2 * max((wcol - bw) / 2, 0.0)) if bw < wcol else wcol
            Aj = hcol * bj
            # γ — Table 18.8.4.3 (MPa): continuous column 1.7 / 1.25 / 1.0, not continuous 1.25 / 1.0 / 0.7
            if faces >= 4:
                gam = 1.7 if top_col else 1.25
                kind = "ภายใน (4 ด้าน)"
            elif faces == 3 or (faces == 2 and len(pair_) == 2):
                gam = 1.25 if top_col else 1.0
                kind = "ขอบ (3 ด้าน)" if faces == 3 else "ต่อเนื่อง 2 ด้านตรงข้าม"
            else:
                gam = 1.0 if top_col else 0.7
                kind = "มุม"
            phiVn = 0.85 * gam * math.sqrt(fc) * Aj
            key = (c["mark"], lvl, axis, kind)
            if key in seen:
                continue
            seen.add(key)
            ch = [(phiVn >= Vj - 1e-6,
                   f"Vj = {k:g}fy·ΣAs − Vcol = {T / 9806.65:.2f} − {Vcol / 9806.65:.2f} = {Vj / 9806.65:.2f} ตัน ≤ "
                   f"φVn = 0.85·{gam:g}·√fc′·Aj ({hcol / 10:.0f}×{bj / 10:.0f} ซม.) = {phiVn / 9806.65:.2f} ตัน "
                   f"({'18.8.4' if smf else '18.4.4.7'})")]
            if smf and len(pair_) == 2 and dbmax:
                ch.append((hcol >= 20 * dbmax - 1e-6,
                           f"ความลึกเสาตามแนวคาน {hcol / 10:.0f} ซม. ≥ 20db = {20 * dbmax / 10:.0f} ซม. (18.8.2.3)"))
            if smf:
                P = (P_of.get((round(x, 3), round(y, 3), f_)) or 0.0) * 9.80665
                Mc = column_Mn(cs, fc, fy, P, "b" if axis == "x" else "h")
                if top_col:
                    up = cols[(round(x, 3), round(y, 3), f_ + 1)]
                    Pu_ = (P_of.get((round(x, 3), round(y, 3), f_ + 1)) or 0.0) * 9.80665
                    Mc += column_Mn(lib.get(up["mark"]) or {}, fc, fy, Pu_, "b" if axis == "x" else "h")
                if lvl < nfl or top_col:
                    ch.append((Mc >= 1.2 * Mb - 1e-6, f"เสาแข็งแรงกว่าคาน ΣMnc {Mc / 9.80665e6:.2f} ≥ 1.2ΣMnb "
                                                      f"{1.2 * Mb / 9.80665e6:.2f} ตัน-ม. (18.7.3.2)"))
            out.append({"mark": f"{c['mark']} ({x:.2f}, {y:.2f})", "where": f"ระดับ {lvl} · แนว {axis.upper()} · {kind}",
                        "system": "SMF" if smf else "IMF", "checks": ch, "ok": all(o for o, _t in ch)})
    return out


def report(data) -> dict:
    """{"beams", "columns", "joints", "system", "ok"} — empty when the frame is ordinary."""
    if not applies(data):
        return {"beams": [], "columns": [], "joints": [], "system": system_of(data), "ok": True}
    g, fc, fy, fyt = _basis(data)
    bm = beam_rows(data, g, fc, fy, fyt)
    cl = column_rows(data, g, fc, fy, fyt)
    jt = joint_rows(data, g, fc, fy, fyt)
    return {"beams": bm, "columns": cl, "joints": jt, "system": system_of(data),
            "ok": all(r["ok"] for r in bm + cl + jt)}
