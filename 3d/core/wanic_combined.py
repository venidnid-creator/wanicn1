# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ฐานรากร่วม: two columns on one footing when their single footings would
overlap (ข12, from WanicnDesign).

A rectangle centred on the resultant of the two column loads, so the soil
pressure is uniform; the length keeps each column the projection of its
single footing, the width from the allowable soil pressure [SOIL]. Along
the length it is a beam loaded up by the soil and down by the columns;
across, a band under each column (c + d wide) cantilevers from the column
face [STATICS], [วสท. 1007-34 / ACI 318 §13.3].

Checks (SDM, ksc and cm): one-way shear at d from the column faces
Vu ≤ 0.85·0.53√f'c·b·d, punching at d/2 round each column
Vu ≤ 0.85·1.06√f'c·bo·d; the steel As = Mu / (0.9·fy·0.9d), at least
0.0018·b·t, DB12 at 0.10–0.25 m.
"""
from __future__ import annotations

import math

GAP = 0.30                     # clear distance up to which two footings are combined, m (10 Dec review: two
#                                footings 10 cm apart cannot be dug and formed apart — one combined footing)
COVER = 0.075                  # to the bar centre, m
BAR_AREA = 1.131               # DB12, cm²
STEP = 0.05


def _up(v, step=STEP):
    return math.ceil(v / step - 1e-9) * step


def overlap(p1, s1, p2, s2) -> bool:
    """Two footings (centre, (w, l)) closer than GAP clear."""
    return abs(p1[0] - p2[0]) < (s1[0] + s2[0]) / 2 + GAP + 1e-9 and \
        abs(p1[1] - p2[1]) < (s1[1] + s2[1]) / 2 + GAP + 1e-9


def pairs(sq: dict) -> tuple:
    """``sq`` {(x, y): (w, l)} → ([(a, b)] pairs to combine, [notes]) — a
    footing overlapping two others is left for the engineer (a footing for
    more than two columns is not designed here)."""
    keys = sorted(sq)
    hits = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:] if overlap(a, sq[a], b, sq[b])]
    count = {}
    for a, b in hits:
        count[a] = count.get(a, 0) + 1
        count[b] = count.get(b, 0) + 1
    out, notes = [], []
    for a, b in hits:
        if count[a] > 1 or count[b] > 1:
            notes.append(f"ฐานราก ({a[0]:.2f}, {a[1]:.2f}) และ ({b[0]:.2f}, {b[1]:.2f}) ซ้อนกัน แต่ฐานรากร่วม"
                         "เกินสองเสายังไม่รองรับ — วิศวกรออกแบบเอง")
            continue
        if abs(a[0] - b[0]) > 1e-6 and abs(a[1] - b[1]) > 1e-6:
            notes.append(f"ฐานราก ({a[0]:.2f}, {a[1]:.2f}) และ ({b[0]:.2f}, {b[1]:.2f}) ซ้อนกันในแนวทแยง — "
                         "วิศวกรออกแบบเอง")
            continue
        out.append((a, b))
    return out, notes


def _moments(L, up, downs):
    pos = neg = 0.0
    for k in range(401):
        x = L * k / 400
        m = sum(P * (x - a) for a, P in up if a < x) - sum(P * (x - a) for a, P in downs if a < x)
        pos, neg = max(pos, m), min(neg, m)
    return pos, -neg


def _shear(x, up, downs):
    return sum(P for a, P in up if a < x) - sum(P for a, P in downs if a < x)


def _bars(Mu, b, t, d_cm, fy) -> tuple:
    """(text, As cm²) — the bar spacing for Mu kg·m on a width b m: DB12, and a bigger bar when DB12 at
    0.10 m is not enough (10 Dec: the top bars of a 2.50 m pair came out 13.01 for 13.37 cm² needed)."""
    As = Mu * 100 / (0.9 * fy * 0.9 * d_cm) if Mu > 0 else 0.0
    As = max(As, 0.0018 * b * 100 * t * 100)
    for db in (12, 16, 20, 25):
        a_ = math.pi * (db / 10) ** 2 / 4
        s = b * a_ / As if As else 0.25
        s = max(0.10, min(0.25, math.floor(s / 0.025 + 1e-9) * 0.025))
        if b / s * a_ >= As - 1e-9:
            break
    return f"DB{db}@{s:.3f}".rstrip("0").rstrip("."), As


def check(s, xr, L, B_, t, Pu1, Pu2, c1, c2, fc=240.0) -> dict:
    """The shear of a combined footing L long, B_ wide, t thick whose centre
    is ``xr`` from column 1 (the columns ``s`` apart): the worst one-way
    shear V1 against φVc1 at d from the column faces, the worst punching V2
    against φVc2 at d/2 round a column; M+ / M- along the length (kg, kg·m)."""
    rt = math.sqrt(fc)
    d = (t - COVER) * 100                               # cm
    start = xr - L / 2
    qu = (Pu1 + Pu2) / (B_ * L)
    up = [(L * (k + 0.5) / 80, (Pu1 + Pu2) / 80) for k in range(80)]
    downs = [(-start, Pu1), (s - start, Pu2)]
    V1 = max([abs(_shear(x, up, downs)) for c, xc in ((c1, -start), (c2, s - start))
              for x in (xc - c / 2 - d / 100, xc + c / 2 + d / 100) if 0 < x < L] + [0.0])
    V2, Vc2 = 0.0, 1.0
    for Pi, c in ((Pu1, c1), (Pu2, c2)):
        v = Pi - qu * (c + d / 100) ** 2
        cap = 0.85 * 1.06 * rt * 4 * (c * 100 + d) * d
        if v / cap > V2 / Vc2:
            V2, Vc2 = v, cap
    m_pos, m_neg = _moments(L, up, downs)
    return {"V1": V1, "Vc1": 0.85 * 0.53 * rt * B_ * 100 * d, "V2": max(V2, 0.0), "Vc2": Vc2,
            "Mpos": m_pos, "Mneg": m_neg, "d": d}


def design(p1, p2, Pu1, Pu2, D_, c1, c2, qa_t, conc=2400.0, fc=240.0, fy=4000.0,
           s1=(1.0, 1.0), s2=(1.0, 1.0), t0=0.30, b_max=None, depth=None) -> dict:
    """The combined footing of columns at ``p1``, ``p2`` (m) with factored
    loads Pu1, Pu2 (kg; service = Pu / D_), column sides c1, c2 (m), single
    footings s1, s2 (w, l): {"w", "l", "t", "cx", "cy", "bars", "bars_tr",
    "top", "q", "ok", "notes", "Mpos", "Mneg"} — w along x, l along y."""
    s = math.dist(p1, p2)
    along_x = abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1])
    ux, uy = ((p2[0] - p1[0]) / s, (p2[1] - p1[1]) / s) if s else (1.0, 0.0)
    P1, P2 = Pu1 / D_, Pu2 / D_
    P = P1 + P2 or 1.0
    xr = P2 * s / P                                     # the resultant, from column 1
    e1 = max((s1[0] if along_x else s1[1]) / 2, c1 / 2 + 0.15)
    e2 = max((s2[0] if along_x else s2[1]) / 2, c2 / 2 + 0.15)
    L0 = L = _up(2 * max(xr + e1, s - xr + e2))
    t = max(t0, 0.30)
    B_ = max(c1, c2) + 0.30

    def gross(B_, L, t):
        """The service load on the soil: the columns, the footing and the soil back-filled over it
        (owner, 15 Dec: the allowable bearing is gross — as wanic_calc.analyse checks it; 16 Dec the
        owner's CF2–CF5 failed at 115–120 % because the size left the back-fill out)."""
        return P + B_ * L * t * conc + _soil(B_, L, t, c1, c2, depth)

    ok = False
    for _round in range(6):                            # size for bearing, thicken for shear, size again
        L = max(L0, L) if b_max else L0
        for _ in range(12):
            B_ = max(_up(gross(B_, L, t) / (qa_t * 1000.0 * L)), max(c1, c2) + 0.30)
        # the footing next door across the line leaves only ``b_max`` (10 Dec: two combined footings 2.00 m
        # apart overlapped): narrower, and longer along the columns for the same bearing
        if b_max and B_ > b_max + 1e-9:
            B_ = max(math.floor(b_max / STEP + 1e-9) * STEP, max(c1, c2) + 0.30)
            for _ in range(12):
                L = max(L, _up(gross(B_, L, t) / (qa_t * 1000.0 * B_)))
        t_was = t
        ok = False
        for _ in range(40):
            ck = check(s, xr, L, B_, t, Pu1, Pu2, c1, c2, fc)
            if ck["V1"] <= ck["Vc1"] and ck["V2"] <= ck["Vc2"]:
                ok = True
                break
            if t >= 1.50:
                break
            t = round(t + 0.05, 2)
        if t == t_was and gross(B_, L, t) / (B_ * L) <= qa_t * 1000.0 + 1e-6:
            break
    d = (t - COVER) * 100
    start = xr - L / 2
    up = [(L * (k + 0.5) / 80, (Pu1 + Pu2) / 80) for k in range(80)]
    downs = [(-start, Pu1), (s - start, Pu2)]
    m_pos, m_neg = _moments(L, up, downs)
    bars, _as = _bars(max(m_pos, m_neg), B_, t, d, fy)
    m_tr = max(Pi / B_ * ((B_ - c) / 2) ** 2 / 2 for Pi, c in ((Pu1, c1), (Pu2, c2)))
    bars_tr, _ = _bars(m_tr, max(c1, c2) + d / 100, t, d, fy)
    top = _bars(m_neg, B_, t, d, fy)[0] if m_neg > max(50.0, 0.05 * m_pos) else ""
    q = gross(B_, L, t) / (B_ * L) / 1000.0
    cx, cy = p1[0] + ux * xr, p1[1] + uy * xr
    notes = [f"แรงลัพธ์ห่างเสาแรก {xr:.2f} ม. · ยาว {L:.2f} กว้าง {B_:.2f} หนา {t:.2f} ม. · "
             f"q = {q:.2f} ตัน/ตร.ม. · M+ {m_pos:,.0f} M- {abs(m_neg):,.0f} กก.-ม."]
    if not ok:
        notes.append("ความหนาไม่พอรับแรงเฉือน (ถึง 1.50 ม.) — วิศวกรออกแบบเอง")
    if top:
        notes.append(f"มีเหล็กบน {top} ช่วงระหว่างเสา")
    w, l_ = (L, B_) if along_x else (B_, L)
    return {"w": round(w, 2), "l": round(l_, 2), "t": round(t, 2), "cx": round(cx, 3), "cy": round(cy, 3),
            "bars": bars if along_x else bars_tr, "bars_y": bars_tr if along_x else bars, "top": top,
            "q": q, "ok": ok and q <= qa_t + 1e-6, "notes": notes, "Mpos": m_pos, "Mneg": m_neg,
            "along_x": along_x}


# ---- ฐานรากร่วมบนเสาเข็ม (ค3, owner 3 Dec) -------------------------------------------------------------

def _soil(B_, L, t, c1, c2, depth) -> float:
    """The backfill over the cap, kg (owner 15 Dec «ทำ»: 1.8 t/m³ from the cap's top to the ground)."""
    if depth is None:
        return 0.0
    return max(B_ * L - c1 * c1 - c2 * c2, 0.0) * max(float(depth) - t, 0.0) * 1800.0


def design_piles(p1, p2, Pu1, Pu2, D_, c1, c2, pile_b, qa_pile, conc=2400.0, fc=240.0, fy=4000.0,
                 e1=None, e2=None, depth=None) -> dict:
    """One pile cap for two columns whose own caps would overlap: the piles the two loads and the cap
    need (``qa_pile`` kg each), laid in one or two rows along the line of the columns, centred on the
    resultant, spacing ≥ 3b (≥ 0.60 m), the pile centres ≥ b/2 + 0.15 m in from the edge; the cap
    thick enough for shear as a beam between the columns. {"w", "l", "t", "cx", "cy", "piles",
    "pile_xy" [(dx, dy) from the centre], "bars", "bars_y", "top", "ok", "notes", "along_x"}."""
    s_col = math.dist(p1, p2)
    along_x = abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1])
    ux, uy = ((p2[0] - p1[0]) / s_col, (p2[1] - p1[1]) / s_col) if s_col else (1.0, 0.0)
    P1, P2 = Pu1 / D_, Pu2 / D_
    P = P1 + P2 or 1.0
    xr = P2 * s_col / P                                 # the resultant, from column 1
    sp = max(3.0 * pile_b, 0.60)
    e = max(pile_b / 2 + 0.15, 0.25)
    e1 = max(e1 or 0.0, c1 / 2 + 0.15)
    e2 = max(e2 or 0.0, c2 / 2 + 0.15)
    n, rows, L, B_, t = 2, 1, 0.0, 0.0, 0.50
    for _ in range(20):
        rows = 1 if n <= 3 else 2
        per = math.ceil(n / rows)
        L = _up(max((per - 1) * sp + 2 * e, 2 * max(xr + e1, s_col - xr + e2)))
        B_ = _up(max((rows - 1) * sp + 2 * e, max(c1, c2) + 0.30))
        t = 0.50 if n <= 4 else 0.60 if n <= 6 else 0.75
        need = math.ceil((P + B_ * L * t * conc + _soil(B_, L, t, c1, c2, depth)) / qa_pile - 1e-9) \
            if qa_pile > 0 else 99
        if need <= n:
            break
        n = need
    per = math.ceil(n / rows)
    gap = min(sp * 1.5, (L - 2 * e) / max(per - 1, 1)) if per > 1 else 0.0
    gap = max(gap, sp)
    xy = []
    for r in range(rows):
        k = per if r < rows - 1 else n - per * (rows - 1)
        off = (r - (rows - 1) / 2) * sp
        for i in range(k):
            a = (i - (k - 1) / 2) * gap
            xy.append((round(a, 3), round(off, 3)) if along_x else (round(off, 3), round(a, 3)))
    ok = False
    for _ in range(30):                                  # thick enough to carry the two columns as a beam
        ck = check(s_col, xr, L, B_, t, Pu1, Pu2, c1, c2, fc)
        if ck["V1"] <= ck["Vc1"] and ck["V2"] <= ck["Vc2"]:
            ok = True
            break
        if t >= 1.50:
            break
        t = round(t + 0.05, 2)
    d = (t - COVER) * 100
    start = xr - L / 2
    up = [(L * (k + 0.5) / 80, (Pu1 + Pu2) / 80) for k in range(80)]
    m_pos, m_neg = _moments(L, up, [(-start, Pu1), (s_col - start, Pu2)])
    bars, _as = _bars(max(m_pos, m_neg), B_, t, d, fy)
    m_tr = max(Pi / B_ * ((B_ - c) / 2) ** 2 / 2 for Pi, c in ((Pu1, c1), (Pu2, c2)))
    bars_tr, _ = _bars(m_tr, max(c1, c2) + d / 100, t, d, fy)
    top = _bars(m_neg, B_, t, d, fy)[0] if m_neg > max(50.0, 0.05 * m_pos) else ""
    cx, cy = p1[0] + ux * xr, p1[1] + uy * xr
    w, l_ = (L, B_) if along_x else (B_, L)
    per_pile = (P + B_ * L * t * conc + _soil(B_, L, t, c1, c2, depth)) / n
    notes = [f"ฐานรากร่วมบนเสาเข็ม {n} ต้น ({rows} แถว ระยะ {gap:.2f} ม.) · แรงต่อต้น {per_pile / 1000:,.2f} ตัน "
             f"≤ {qa_pile / 1000:,.2f} ตัน · ฐาน {w:.2f}×{l_:.2f} หนา {t:.2f} ม."]
    if not ok:
        notes.append("ความหนาไม่พอรับแรงเฉือน (ถึง 1.50 ม.) — วิศวกรออกแบบเอง")
    return {"w": round(w, 2), "l": round(l_, 2), "t": round(t, 2), "cx": round(cx, 3), "cy": round(cy, 3),
            "piles": n, "pile_xy": xy, "bars": bars if along_x else bars_tr, "bars_y": bars_tr if along_x else bars,
            "top": top, "ok": ok and per_pile <= qa_pile + 1e-6, "notes": notes, "along_x": along_x}
