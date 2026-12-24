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
    """``sq`` {(x, y): (w, l)} → ([(a, b)] pairs to combine, [notes]) — the
    pairs of two columns on a grid line; a cluster of three or more, or two
    on a diagonal, is left to ``multi`` / ``design_group``."""
    keys = sorted(sq)
    # a cluster of three or more (or two on a diagonal) is one footing under them all (design_group, 24 Dec)
    many = {k for g in multi(sq) for k in g}
    hits = [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:] if overlap(a, sq[a], b, sq[b])
            and a not in many and b not in many]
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


# ---- ฐานรากร่วมหลายเสา (owner, 24 Dec «ทำฐานรากร่วมหลายเสาในโปรแกรมเลยครับ») ---------------------------
#
# Three or more columns whose own footings touch (DPT-449 แบบที่ 14: five columns 1 m apart) — or two on a
# diagonal — stand on one rectangular footing, on the soil or on piles, centred on the resultant of the
# column loads so the soil pressure (or the load per pile of a pile grid centred on it) is uniform: a rigid
# footing [STATICS], [วสท. 1007-34 / ACI 318 §13.3]. The slab is checked by full-width sections both ways:
# one-way shear at d from every column face, punching at d/2 round every column (the sides that fall
# outside the footing left out of b0), the moments M+ (bottom bars) and M− (top bars) from a sweep of cuts.

def groups(sq: dict) -> list:
    """``sq`` {(x, y): (w, l)} → the clusters of footings that touch (closer than GAP clear), each a sorted
    list of the column points, linked through any chain of neighbours; only clusters of two or more."""
    keys = sorted(sq)
    parent = {k: k for k in keys}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if overlap(a, sq[a], b, sq[b]):
                parent[find(a)] = find(b)
    comp: dict = {}
    for k in keys:
        comp.setdefault(find(k), []).append(k)
    return [sorted(v) for v in comp.values() if len(v) > 1]


def multi(sq: dict) -> list:
    """The clusters ``pairs`` does not take: three columns or more, or two on a diagonal."""
    out = []
    for g in groups(sq):
        if len(g) == 2 and (abs(g[0][0] - g[1][0]) < 1e-6 or abs(g[0][1] - g[1][1]) < 1e-6):
            continue
        out.append(g)
    return out


#: the longest footing under a group, m: a row longer than this is cut into footings of a few columns each
#: (DPT-364: 13 columns 1.2–1.5 m apart along one line made a 16.65 m cap — past the 8 m a footing can be)
GROUP_LONG = 6.0


def split(g, cs, limit=GROUP_LONG) -> list:
    """A cluster cut along its long side into runs of consecutive columns, each run ≤ ``limit`` long with
    its columns' edges (c/2 + 0.15) and every cut between two columns far enough apart for two footings with
    GAP clear between them; at least two columns a run. One run when it is short enough already."""
    xs = [p[0] for p in g]
    ys = [p[1] for p in g]
    ax = 0 if max(xs) - min(xs) >= max(ys) - min(ys) else 1
    order = sorted(range(len(g)), key=lambda i: (g[i][ax], g[i][1 - ax]))
    e = [cs[i] / 2 + 0.15 for i in range(len(g))]
    span = g[order[-1]][ax] - g[order[0]][ax] + e[order[0]] + e[order[-1]]
    if span <= limit + 1e-9:
        return [list(g)]
    runs, cur = [], [order[0]]
    for i in order[1:]:
        j = cur[-1]
        start = cur[0]
        long_ = g[i][ax] - g[start][ax] + e[start] + e[i]
        can_cut = g[i][ax] - g[j][ax] >= e[i] + e[j] + GAP + 0.10 - 1e-9 and g[i][ax] - g[j][ax] > 1e-6
        if long_ > limit and can_cut and len(cur) >= 2:
            runs.append(cur)
            cur = [i]
        else:
            cur.append(i)
    if len(cur) < 2 and runs:
        runs[-1] += cur
    else:
        runs.append(cur)
    return [sorted(g[i] for i in r) for r in runs]


def _clip(lo, hi, a, b):
    return max(lo, a), min(hi, b)


def group_check(pts, Pus, cs, cx, cy, W, L, t, fc=240.0, pile_xy=None) -> dict:
    """The slab of a footing W (along x) × L (along y) × t centred on (cx, cy) under the columns ``pts``
    (factored loads ``Pus`` kg, sides ``cs`` m): on the soil (uniform pressure ΣPu / W L) or on the piles
    ``pile_xy`` [(dx, dy) from the centre] (each ΣPu / n). {"V1", "Vc1", "V2", "Vc2", "Mx+", "Mx-", "My+",
    "My-", "d"} — kg and kg·m over the full width; Mx is the moment of the cuts across x (bars along x)."""
    rt = math.sqrt(fc)
    d = max(t - COVER, 0.01)
    tot = sum(Pus)
    # a rigid footing: the reactions (piles) or the pressure (soil) linear about the centre — uniform when the
    # centre is the resultant, sloped for a run cut from a long row (centred on its columns, not the load)
    Mx_ = sum(P * (x - cx) for (x, _y), P in zip(pts, Pus))
    My_ = sum(P * (y - cy) for (_x, y), P in zip(pts, Pus))
    if pile_xy:
        sxx = sum(dx * dx for dx, _dy in pile_xy)
        syy = sum(dy * dy for _dx, dy in pile_xy)
        ups = [(cx + dx, cy + dy, tot / len(pile_xy) + (Mx_ * dx / sxx if sxx > 1e-9 else 0.0)
                + (My_ * dy / syy if syy > 1e-9 else 0.0)) for dx, dy in pile_xy]
    else:
        n_ = 40
        dA = W * L / (n_ * n_)
        Ix, Iy = W ** 3 * L / 12, L ** 3 * W / 12
        ups = []
        for i in range(n_):
            for j in range(n_):
                u_, v_ = -W / 2 + W * (i + 0.5) / n_, -L / 2 + L * (j + 0.5) / n_
                ups.append((cx + u_, cy + v_, tot / (n_ * n_) + (Mx_ * u_ / Ix + My_ * v_ / Iy) * dA))
    cols = [(x, y, P, c) for (x, y), P, c in zip(pts, Pus, cs)]
    x0, x1, y0, y1 = cx - W / 2, cx + W / 2, cy - L / 2, cy + L / 2

    def cut(axis, at):
        """(V, M) of everything below ``at`` along ``axis`` (0 = x): up positive, M + = bottom tension."""
        V = M = 0.0
        for u in ups:
            if u[axis] < at:
                V += u[2]
                M += u[2] * (at - u[axis])
        for c_ in cols:
            if c_[axis] < at:
                V -= c_[2]
                M -= c_[2] * (at - c_[axis])
        return V, M
    V1, Vc1 = 0.0, 1.0
    for axis, (lo, hi), width in ((0, (x0, x1), L), (1, (y0, y1), W)):
        cap = 0.85 * 0.53 * rt * width * 100 * d * 100
        for c_ in cols:
            for at in (c_[axis] - c_[3] / 2 - d, c_[axis] + c_[3] / 2 + d):
                if lo < at < hi:
                    v = abs(cut(axis, at)[0])
                    if v / cap > V1 / Vc1:
                        V1, Vc1 = v, cap
    V2, Vc2 = 0.0, 1.0
    for x, y, P, c in cols:
        h = (c + d) / 2
        ax0, ax1 = _clip(x0, x1, x - h, x + h)
        ay0, ay1 = _clip(y0, y1, y - h, y + h)
        bo = sum(ln for ln, inside in (((ay1 - ay0), x - h > x0 + 1e-6), ((ay1 - ay0), x + h < x1 - 1e-6),
                                         ((ax1 - ax0), y - h > y0 + 1e-6), ((ax1 - ax0), y + h < y1 - 1e-6))
                 if inside)
        inner = sum(u[2] for u in ups if ax0 <= u[0] <= ax1 and ay0 <= u[1] <= ay1)
        v = max(P - inner, 0.0)
        cap = 0.85 * 1.06 * rt * max(bo, 1e-3) * 100 * d * 100
        if v / cap > V2 / Vc2:
            V2, Vc2 = v, cap
    out = {"V1": V1, "Vc1": Vc1, "V2": V2, "Vc2": Vc2, "d": d * 100}
    for axis, (lo, hi), tag in ((0, (x0, x1), "Mx"), (1, (y0, y1), "My")):
        pos = neg = 0.0
        for k in range(1, 200):
            m = cut(axis, lo + (hi - lo) * k / 200)[1]
            pos, neg = max(pos, m), min(neg, m)
        for c_ in cols:                                # the column faces themselves
            for at in (c_[axis] - c_[3] / 2, c_[axis] + c_[3] / 2):
                if lo < at < hi:
                    m = cut(axis, at)[1]
                    pos, neg = max(pos, m), min(neg, m)
        out[tag + "+"], out[tag + "-"] = pos, -neg
    return out


def _pile_grid(nx, ny, W, L, e):
    gx = (W - 2 * e) / (nx - 1) if nx > 1 else 0.0
    gy = (L - 2 * e) / (ny - 1) if ny > 1 else 0.0
    return [(round((i - (nx - 1) / 2) * gx, 3), round((j - (ny - 1) / 2) * gy, 3))
            for i in range(nx) for j in range(ny)], gx, gy


def design_group(pts, Pus, D_, cs, qa, *, piles=False, pile_b=0.18, conc=2400.0, fc=240.0, fy=4000.0,
                 depth=1.5, edges=None, t0=None, hold=None) -> dict:
    """One footing under every column of ``pts`` (factored loads ``Pus`` kg, service = Pu / D_, sides ``cs``):
    on the soil (``qa`` t/m², gross: the footing and the back-fill counted) or on piles (``qa`` kg a pile,
    a grid at ≥ 3b / 0.60 m with the centres ≥ b/2 + 0.15 m in from the edge) — centred on the resultant.
    ``edges`` the half sizes of the single footings (each column keeps its own projection); ``hold`` 0 / 1:
    the footing grows across, never along x / y (a run cut from a long row keeps clear of the next). {"w", "l",
    "t", "cx", "cy", "piles", "pile_xy", "bars", "bars_y", "top", "ok", "notes", "along_x", "q"}."""
    Ps = [P / D_ for P in Pus]
    tot = sum(Ps) or 1.0
    xr = sum(P * x for P, (x, _y) in zip(Ps, pts)) / tot
    yr = sum(P * y for P, (_x, y) in zip(Ps, pts)) / tot
    es = [max(float((edges or {}).get(i, 0.0) or 0.0) if not piles else 0.0, c / 2 + 0.15)
          for i, c in enumerate(cs)]
    if hold is not None:                               # held along an axis: the columns' own extent, centred
        es = [c / 2 + 0.15 for c in cs]
    if hold == 0:
        lo_, hi_ = min(x - e for (x, _y), e in zip(pts, es)), max(x + e for (x, _y), e in zip(pts, es))
        xr = (lo_ + hi_) / 2
    if hold == 1:
        lo_, hi_ = min(y - e for (_x, y), e in zip(pts, es)), max(y + e for (_x, y), e in zip(pts, es))
        yr = (lo_ + hi_) / 2
    hx = max(abs(x - xr) + e for (x, _y), e in zip(pts, es))
    hy = max(abs(y - yr) + e for (_x, y), e in zip(pts, es))
    W0, L0 = _up(2 * hx), _up(2 * hy)
    Msx = sum(P * (x - xr) for P, (x, _y) in zip(Ps, pts))       # service moments about the centre
    Msy = sum(P * (y - yr) for P, (_x, y) in zip(Ps, pts))

    def pile_max(G_, xy):
        sxx = sum(dx * dx for dx, _dy in xy)
        syy = sum(dy * dy for _dx, dy in xy)
        return G_ / len(xy) + (abs(Msx) * max(abs(dx) for dx, _ in xy) / sxx if sxx > 1e-9 else 0.0) \
            + (abs(Msy) * max(abs(dy) for _, dy in xy) / syy if syy > 1e-9 else 0.0)

    def q_max(G_, W, L):
        return G_ / (W * L) + 6 * abs(Msx) / (W * W * L) + 6 * abs(Msy) / (W * L * L)
    t = max(t0 or (0.50 if piles else 0.30), 0.50 if piles else 0.30)

    def soil_(W, L, t):
        return max(W * L - sum(c * c for c in cs), 0.0) * max(float(depth) - t, 0.0) * 1800.0

    def gross(W, L, t):
        return tot + W * L * t * conc + soil_(W, L, t)
    pile_xy, n, gx, gy = None, 0, 0.0, 0.0
    W, L = W0, L0
    ok = False
    for _round in range(8):
        if piles:
            sp = max(3.0 * pile_b, 0.60)
            e = max(pile_b / 2 + 0.15, 0.25)
            best = None
            for _ in range(10):
                need = max(math.ceil(gross(W, L, t) / qa - 1e-9), 2) if qa > 0 else 99
                best = None
                for nx in range(1, 9):
                    for ny in range(1, 9):
                        if nx * ny < need:
                            continue
                        Wc = _up(max(W0, (nx - 1) * sp + 2 * e))
                        Lc = _up(max(L0, (ny - 1) * sp + 2 * e))
                        if (hold == 0 and Wc > W0 + 1e-9) or (hold == 1 and Lc > L0 + 1e-9):
                            continue
                        if pile_max(gross(Wc, Lc, t), _pile_grid(nx, ny, Wc, Lc, e)[0]) > qa + 1e-6:
                            continue
                        key = (nx * ny, Wc * Lc)
                        if best is None or key < best[0]:
                            best = (key, nx, ny, Wc, Lc)
                if best is None:
                    break
                if best[3] == W and best[4] == L and best[1] * best[2] >= need:
                    break
                W, L = best[3], best[4]
            if best is None:
                break
            _k, nx, ny, W, L = best
            pile_xy, gx, gy = _pile_grid(nx, ny, W, L, e)
            n = len(pile_xy)
        else:
            for _ in range(40):
                A = gross(W, L, t) / (qa * 1000.0)
                if W * L >= A - 1e-9 and q_max(gross(W, L, t), W, L) <= qa * 1000.0 + 1e-6:
                    break
                A = max(A, W * L * 1.05)
                if hold == 0:
                    L = _up(A / W)
                elif hold == 1:
                    W = _up(A / L)
                else:
                    dlt = (-(W + L) + math.sqrt((W + L) ** 2 + 4 * (A - W * L))) / 4
                    W, L = _up(W + 2 * dlt), _up(L + 2 * dlt)
        t_was = t
        ok = False
        for _ in range(40):
            ck = group_check(pts, Pus, cs, xr, yr, W, L, t, fc, pile_xy)
            if ck["V1"] <= ck["Vc1"] and ck["V2"] <= ck["Vc2"]:
                ok = True
                break
            if t >= 1.50:
                break
            t = round(t + 0.05, 2)
        if t == t_was:
            break
    ck = group_check(pts, Pus, cs, xr, yr, W, L, t, fc, pile_xy)
    d = ck["d"]
    bars, _a = _bars(ck["Mx+"], L, t, d, fy)
    bars_y, _b = _bars(ck["My+"], W, t, d, fy)
    neg = max(ck["Mx-"], ck["My-"])
    top = ""
    if neg > max(50.0, 0.05 * max(ck["Mx+"], ck["My+"])):
        top = _bars(neg, L if ck["Mx-"] >= ck["My-"] else W, t, d, fy)[0]
    G = gross(W, L, t)
    q = G / (W * L) / 1000.0
    notes = [f"ฐานรากร่วม {len(pts)} เสา · แรงลัพธ์ที่ ({xr:.2f}, {yr:.2f}) · ฐาน {W:.2f}×{L:.2f} หนา {t:.2f} ม."]
    if piles:
        per = pile_max(G, pile_xy) if pile_xy else G
        notes.append(f"เสาเข็ม {n} ต้น ({len(set(p[0] for p in pile_xy))}×{len(set(p[1] for p in pile_xy))} "
                     f"ระยะ {max(gx, gy):.2f} ม.) · แรงต้นที่มากที่สุด {per / 1000:,.2f} ≤ {qa / 1000:,.2f} ตัน")
        fit = per <= qa + 1e-6
    else:
        q = q_max(G, W, L) / 1000.0
        notes.append(f"q สูงสุด = {q:.2f} ≤ {qa:g} ตัน/ตร.ม.")
        fit = q <= qa + 1e-6
    if hold is not None:
        notes.append("ตัดจากแนวเสายาว — ฐานอยู่กลางแนวเสาของตัวเอง แรงลัพธ์เยื้อง (คิดแรงเข็ม/แรงดันดินแบบเชิงเส้น)")
    notes.append(f"Mx+ {ck['Mx+']:,.0f} My+ {ck['My+']:,.0f} M− {neg:,.0f} กก.-ม. · เหล็กล่าง {bars} / {bars_y}"
                 + (f" · เหล็กบน {top}" if top else ""))
    if not ok:
        notes.append("ความหนาไม่พอรับแรงเฉือน (ถึง 1.50 ม.) — วิศวกรออกแบบเอง")
    out = {"w": round(W, 2), "l": round(L, 2), "t": round(t, 2), "cx": round(xr, 3), "cy": round(yr, 3),
           "bars": bars, "bars_y": bars_y, "top": top, "ok": ok and fit, "notes": notes,
           "along_x": W >= L, "q": q}
    if piles:
        out.update(piles=n, pile_xy=pile_xy)
    return out


def group_struct(f, spec, E, lib, loads, b_, fc) -> dict:
    """The slab check of a footing under three columns or more (or two on a diagonal), in the keys of
    wanic_calc.combined_struct: the shear, the punching and the bars both ways and on top."""
    from core import wanic_rc as R
    stumps = {(round(s_["x"], 3), round(s_["y"], 3)): s_["mark"] for s_ in E["stumps"]}
    pts = [(round(float(n_[0]), 3), round(float(n_[1]), 3)) for n_ in f["nodes"]]
    cs = [float(lib.get(stumps.get(p_), {}).get("b", 0.2) or 0.2) for p_ in pts]
    Pus = [loads.get(p_, 0.0) for p_ in pts]
    W, L, t = (float(spec.get(k, 0) or 0) for k in ("w", "l", "t"))
    pxy = [tuple(p_) for p_ in spec.get("pile_xy") or []] if int(spec.get("piles") or 0) else None
    ck = group_check(pts, Pus, cs, float(f["x"]), float(f["y"]), W, L, t, fc, pxy)
    d = ck["d"]
    fy = float(b_.get("fy_db", 4000) or 4000)

    def need(M, b):
        return max(M * 100 / (0.9 * fy * 0.9 * d) if M > 0 else 0.0, 0.0018 * b * 100 * t * 100)

    def have(txt, b):
        bar = R.parse_bar(txt or "")
        if bar is None:
            return 0.0, None
        return (b / bar.s * bar.area if bar.s else bar.n * bar.area), bar
    Ax, bar = have(spec.get("bars"), L)
    Ay, _by = have(spec.get("bars_y") or spec.get("bars"), W)
    neg = max(ck["Mx-"], ck["My-"])
    wneg = L if ck["Mx-"] >= ck["My-"] else W
    At, _bt = have(spec.get("top"), wneg)
    big = max(ck["Mx+"], ck["My+"])
    r_x = need(ck["Mx+"], L) / Ax if Ax else 9.9
    r_y = need(ck["My+"], W) / Ay if Ay else 9.9
    r_t = (need(neg, wneg) / At if At else 9.9) if neg > max(50.0, 0.05 * big) else 0.0
    extra = [f"ฐานรากร่วม {len(pts)} เสา: Mx+ {ck['Mx+']:,.0f} กก.-ม. (เหล็กตามแกน x ต้องการ "
             f"{need(ck['Mx+'], L):.2f} มี {Ax:.2f} ซม.²) · My+ {ck['My+']:,.0f} กก.-ม. (ตามแกน y ต้องการ "
             f"{need(ck['My+'], W):.2f} มี {Ay:.2f} ซม.²)"
             + (f" · M− {neg:,.0f} กก.-ม. (เหล็กบน {spec.get('top') or 'ไม่มี'}: ต้องการ {need(neg, wneg):.2f} "
                f"มี {At:.2f} ซม.²)" if r_t else " · ไม่มีโมเมนต์ลบ"),
             f"เฉือนทางเดียว {ck['V1']:,.0f} / {ck['Vc1']:,.0f} กก. · เฉือนทะลุ {ck['V2']:,.0f} / {ck['Vc2']:,.0f} กก."]
    nbar = int(round(Ax / bar.area)) if bar else 0
    return {"Mu": big, "As": need(big, L), "need": nbar, "nbar": nbar, "V1": ck["V1"], "Vc1": ck["Vc1"],
            "V2": ck["V2"], "Vc2": ck["Vc2"], "bar": bar, "d": d / 100,
            "r": max(ck["V1"] / ck["Vc1"] if ck["Vc1"] else 9.9, ck["V2"] / ck["Vc2"] if ck["Vc2"] else 9.9,
                     r_x, r_y, r_t), "bond": {"r": 0.0}, "extra": extra, "r_t": r_t,
            "gov": "แผ่นฐานรากร่วม", "ck": ck}
