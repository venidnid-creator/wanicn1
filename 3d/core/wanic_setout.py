# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""วางโค้ง วางผัง ปริมาตรดิน และข่ายงาน — from the owner's lessons «การรังวัดเส้นทาง» 10–14, «การรังวัดเพื่อการก่อสร้าง»
(หน่วยที่ 6) and «การวางแผนโครงการ» (หน่วยที่ 2–3, Network Diagram 4–5), whose worked examples are the tests.

* the circular curve and its staking table by deflection angles from the P.C.; two curves in a row — compound when
  they turn the same way, reversed when they turn opposite ways; the reversed curve between parallel tangents;
* the symmetrical vertical curve by offsets, y = (x/ℓ)²·e with e = (g2 − g1)·L/800;
* the superelevation transition of the lesson: runoff 1 : S with S = 75 + 1.5V, runout 1 : 2S, half of it before the P.C.
  (the road program designs by แบบ ทถ-2-104 instead);
* polar setting-out from coordinates, the staff reading for a wanted level, the volume of a grid of spot levels;
* the critical path of any list of activities: ES EF LS LF, total and free float.
"""
from __future__ import annotations

import math


# -- stations ---------------------------------------------------------------------------

def sta(text) -> float:
    """«10+800.50» or «10800.5» → 10800.5 m."""
    t = str(text).replace(",", "").replace(" ", "")
    if "+" in t[1:]:
        km, m = t.split("+", 1)
        if float(m) >= 1000:
            raise ValueError(f"STA «{text}» ไม่ถูกต้อง (ส่วนเมตรต้องน้อยกว่า 1,000)")
        return float(km) * 1000.0 + float(m)
    return float(t)


def sta_text(s: float) -> str:
    v = round(abs(s), 3)
    k = int(v // 1000)
    return f"{'-' if s < 0 else ''}{k}+{v - 1000 * k:07.3f}"


def _stations(a, b, step):
    """The whole stations strictly between a and b."""
    if step <= 0:
        raise ValueError("ระยะระหว่างหมุดต้องมากกว่า 0")
    if (b - a) / step > 5000:
        raise ValueError("หมุดมากเกิน 5,000 จุด — เพิ่มระยะระหว่างหมุด")
    k = math.floor(a / step + 1e-9) + 1
    out = []
    while k * step < b - 5e-4:
        if k * step > a + 5e-4:
            out.append(k * step)
        k += 1
    return out


# -- horizontal curves ---------------------------------------------------------------------

def radius(value: float, given: str, delta: float) -> float:
    """R from R itself, the degree of curve D (100 m of arc), the external distance E or the tangent T."""
    if value <= 0:
        raise ValueError("ค่าที่กำหนดของโค้งต้องมากกว่า 0")
    h = math.radians(delta) / 2.0
    if given == "D":
        return 18000.0 / math.pi / value
    if given == "E":
        return value / (1.0 / math.cos(h) - 1.0)
    if given == "T":
        return value / math.tan(h)
    return value


def curve(pc: float, delta: float, R: float, step: float = 25.0, side: int = 1, pi_ne=None, az=None) -> dict:
    """A circular curve from its P.C. station. ``side`` +1 turns right, −1 left. With the N, E of the P.I. and the
    azimuth of the tangent in, every row has its N, E. Rows: (name, sta, arc from the last peg, deflection of that arc,
    total deflection, chord from the last peg, chord from the P.C., N, E); the mid-point is off the chain of pegs."""
    if not 0 < delta < 180:
        raise ValueError("มุมเห Δ ต้องมากกว่า 0° และน้อยกว่า 180°")
    if R <= 0:
        raise ValueError("รัศมีโค้งต้องมากกว่า 0")
    h = math.radians(delta) / 2.0
    c = dict(delta=delta, R=R, side=side, D=18000.0 / math.pi / R, T=R * math.tan(h), L=2 * R * h,
             E=R * (1 / math.cos(h) - 1), M=R * (1 - math.cos(h)), LC=2 * R * math.sin(h), pc=pc, pt=pc + 2 * R * h)
    c["pi"] = pc + c["T"]
    c["mid"] = pc + c["L"] / 2
    ne = None
    if pi_ne is not None and az is not None:
        a = math.radians(az)
        n0, e0 = pi_ne[0] - c["T"] * math.cos(a), pi_ne[1] - c["T"] * math.sin(a)

        def ne(d):
            q, ch = a + side * d, 2 * R * math.sin(d)
            return n0 + ch * math.cos(q), e0 + ch * math.sin(q)

    def row(name, s, last):
        d, t = (s - last) / (2 * R), (s - pc) / (2 * R)
        return (name, s, s - last, math.degrees(d), math.degrees(t), 2 * R * math.sin(d), 2 * R * math.sin(t),
                *(ne(t) if ne else (None, None)))
    rows, last = [row("P.C.", pc, pc)], pc
    mid = False
    for s in _stations(pc, c["pt"], step) + [c["pt"]]:
        if not mid and s > c["mid"] - 5e-4:
            mid = True
            if abs(s - c["mid"]) > 5e-4:
                rows.append(row("กึ่งกลางโค้ง", c["mid"], last))
        rows.append(row("P.T." if s == c["pt"] else "", s, last))
        last = s
    c["rows"] = rows
    return c


def two_curves(pi1: float, d1: float, s1: int, d2: float, s2: int, dist: float, R1=None, R2=None, step=25.0,
               pi_ne=None, az=None) -> dict:
    """Two curves whose P.I. are ``dist`` apart. Neither R: the same R on both, dist = R(tan ½Δ1 + tan ½Δ2). R1 only:
    the second fills what is left, T2 = dist − T1. Both: what is left between them is a straight."""
    t1, t2 = math.tan(math.radians(d1) / 2), math.tan(math.radians(d2) / 2)
    if not (0 < d1 < 180 and 0 < d2 < 180) or dist <= 0:
        raise ValueError("มุมเหต้องอยู่ระหว่าง 0°–180° และระยะระหว่าง P.I. ต้องมากกว่า 0")
    if not R1:
        R1 = R2 = dist / (t1 + t2)
    elif not R2:
        if dist - R1 * t1 <= 0:
            raise ValueError(f"T1 = {R1 * t1:.3f} ม. ยาวกว่าระยะระหว่าง P.I. {dist:.3f} ม. — ลดรัศมีโค้งที่ 1")
        R2 = (dist - R1 * t1) / t2
    gap = dist - R1 * t1 - R2 * t2
    if gap < -5e-4:
        raise ValueError(f"โค้งทั้งสองซ้อนกัน {-gap:.3f} ม. (T1 + T2 ยาวกว่าระยะระหว่าง P.I.) — ลดรัศมี")
    gap = max(gap, 0.0)
    a = curve(pi1 - R1 * t1, d1, R1, step, s1, pi_ne, az)
    ne2 = az2 = None
    if pi_ne is not None and az is not None:
        az2 = az + s1 * d1
        ne2 = (pi_ne[0] + dist * math.cos(math.radians(az2)), pi_ne[1] + dist * math.sin(math.radians(az2)))
    b = curve(a["pt"] + gap, d2, R2, step, s2, ne2, az2)
    return {"kind": "โค้งผสม (Compound curve)" if s1 == s2 else "โค้งกลับทิศทาง (Reversed curve)",
            "gap": gap, "curves": [a, b]}


def parallel_reverse(p: float, d: float) -> dict:
    """The reversed curve of one radius between parallel tangents ``p`` apart, ``d`` long measured along them:
    p = 2R(1 − cos Δ), d = 2R sin Δ."""
    if p <= 0 or d <= 0:
        raise ValueError("ระยะห่างและความยาวต้องมากกว่า 0")
    if p >= d:
        raise ValueError("ระยะห่าง p ต้องน้อยกว่าความยาว d (Δ น้อยกว่า 90°)")
    delta = 2 * math.atan2(p, d)
    R = d / (2 * math.sin(delta))
    return {"delta": math.degrees(delta), "R": R, "dist": 2 * R * math.tan(delta / 2)}


# -- vertical curve ------------------------------------------------------------------------

def vertical(pvi: float, elev: float, g1: float, g2: float, L: float, step: float = 25.0) -> dict:
    """The symmetrical parabola. Rows: (name, sta, x from the P.V.C., level on the first tangent, y, level)."""
    if L <= 0:
        raise ValueError("ความยาวโค้งต้องมากกว่า 0")
    if abs(g2 - g1) < 1e-9:
        raise ValueError("g1 เท่ากับ g2 ไม่ต้องมีโค้งดิ่ง")
    h = L / 2
    pvc, e = pvi - h, (g2 - g1) * L / 800.0
    z0 = elev - g1 * h / 100.0

    def row(name, s):
        x = s - pvc
        t, y = z0 + g1 * x / 100.0, e * (x / h) ** 2
        return name, s, x, t, y, t + y
    marks = {pvc: "P.V.C.", pvi: "P.V.I.", pvc + L: "P.V.T."}
    ss = [s for s in _stations(pvc, pvc + L, step) if abs(s - pvi) > 5e-4]
    r = {"e": e, "K": L / abs(g2 - g1), "pvc": pvc, "pvt": pvc + L, "crest": g2 < g1, "turn": None,
         "rows": [row(marks.get(s, ""), s) for s in sorted(ss + list(marks))]}
    if g1 * g2 < 0:                                     # the grade passes through zero inside the curve
        r["turn"] = row("จุดสูงสุด" if g2 < g1 else "จุดต่ำสุด", pvc + g1 * L / (g1 - g2))
    return r


# -- superelevation ---------------------------------------------------------------------------

def superelevation(pc: float, pt: float, side: int, V: float, R: float, width: float, crown: float,
                   e: float | None, level: float) -> dict:
    """The lesson's transition. ``crown`` and ``e`` in m/m; e = 0.004V²/R rounded up to 0.01 when not given."""
    if min(V, R, width, crown) <= 0:
        raise ValueError("ความเร็ว รัศมี ความกว้าง และลาดหลังทางต้องมากกว่า 0")
    need = 0.004 * V * V / R
    if not e:
        e = math.ceil(need * 100 - 1e-9) / 100
    if e < crown:
        raise ValueError(f"e = {e:.3f} น้อยกว่าลาดหลังทาง {crown:.3f} — โค้งนี้ใช้ลาดหลังทางปกติหรือกำหนด e เอง")
    S = 75 + 1.5 * V
    nc, fs = width / 2 * crown, width / 2 * e
    runout, runoff = 2 * S * nc, S * fs
    Ls = runout + runoff
    a, b = pc - Ls / 2, pt + Ls / 2
    if a + Ls > b - Ls + 1e-6:
        raise ValueError(f"โค้งสั้นเกินไป: ช่วงยกโค้งยาวด้านละ {Ls:.1f} ม. ซ้อนกันก่อนถึงกึ่งกลางโค้ง")
    into = [("NC", a, -nc, -nc), ("HC", a + runout, 0.0, -nc), ("FC", a + runout + S * nc, nc, -nc),
            ("FS", a + Ls, fs, -fs)]
    if fs - nc < 1e-9:
        into.pop(2)
    out = [(n, a + b - s, o, i) for n, s, o, i in reversed(into)]
    rows = [(n, s, *((level + o, level, level + i) if side > 0 else (level + i, level, level + o)))
            for n, s, o, i in into + out]
    return {"S": S, "need": need, "e": e, "nc": nc, "fs": fs, "runout": runout, "runoff": runoff, "Ls": Ls, "rows": rows}


# -- setting-out and levels ------------------------------------------------------------------------

def polar(station, back, points) -> dict:
    """The angle to the right from the back sight (set to 0°) and the distance of each (name, N, E)."""
    def az(p):
        return math.degrees(math.atan2(p[1] - station[1], p[0] - station[0])) % 360
    if math.dist(station, back) < 1e-6:
        raise ValueError("จุดตั้งกล้องกับหมุดธงหลังเป็นจุดเดียวกัน")
    b = az(back)
    out = []
    for n, N, E in points:
        d = math.dist(station, (N, E))
        if d < 1e-6:
            raise ValueError(f"จุด {n} อยู่ที่จุดตั้งกล้องพอดี")
        q = (az((N, E)) - b) % 360
        out.append((n, 0.0 if q > 360 - 1e-9 else q, d, az((N, E))))
    return {"back_az": b, "back_dist": math.dist(station, back), "points": out}


def staff_reading(bm: float, bs: float, target: float) -> float:
    fs = bm + bs - target
    if fs < 0:
        raise ValueError(f"ระดับที่ต้องการสูงกว่าแนวเล็ง {-fs:.3f} ม. — ต้องยกกล้องให้สูงขึ้น")
    return fs


def reciprocal(a1, b1, a2, b2) -> dict:
    """ระดับสอบกลับ: the readings on the staffs A and B from the bank of A, then from the bank of B; every list is averaged.
    The mean of the two apparent differences is free of the line of sight, the curvature and the refraction."""
    if not all((a1, b1, a2, b2)):
        raise ValueError("ต้องมีค่าอ่านไม้ A และ B ของการตั้งกล้องทั้งสองครั้ง")
    m = [sum(v) / len(v) for v in (a1, b1, a2, b2)]
    d1, d2 = m[0] - m[1], m[2] - m[3]
    return {"means": m, "d1": d1, "d2": d2, "dh": (d1 + d2) / 2, "error": (d2 - d1) / 2}


def end_areas(areas, interval: float) -> float:
    """The volume between contours from their areas: d/2 (A1 + An + 2ΣA)."""
    if len(areas) < 2 or interval <= 0:
        raise ValueError("ต้องมีเนื้อที่อย่างน้อย 2 เส้น และช่วงชั้นความสูงมากกว่า 0")
    if min(areas) < 0:
        raise ValueError("เนื้อที่ติดลบไม่ได้")
    return interval / 2 * (areas[0] + areas[-1] + 2 * sum(areas[1:-1]))


def grid_volume(rows, dx: float, dy: float, design: float = 0.0) -> dict:
    """Spot levels on a grid (None where there is none) against a design level: V = A/4 (Σh1 + 2Σh2 + 3Σh3 + 4Σh4) over
    the squares that have all four corners. A square with cut and fill is split by c²/(c+f) and f²/(c+f)."""
    if dx <= 0 or dy <= 0:
        raise ValueError("ขนาดตารางต้องมากกว่า 0")
    n = max((len(r) for r in rows), default=0)
    g = [[(v - design if v is not None else None) for v in list(r) + [None] * (n - len(r))] for r in rows]
    use = [[0] * n for _ in g]
    A, cut, fill, cells = dx * dy, 0.0, 0.0, 0
    for i in range(len(g) - 1):
        for j in range(n - 1):
            q = (g[i][j], g[i][j + 1], g[i + 1][j], g[i + 1][j + 1])
            if None in q:
                continue
            cells += 1
            for a, b in ((i, j), (i, j + 1), (i + 1, j), (i + 1, j + 1)):
                use[a][b] += 1
            c, f = sum(v for v in q if v > 0), -sum(v for v in q if v < 0)
            if c + f:
                cut += A / 4 * c * c / (c + f)
                fill += A / 4 * f * f / (c + f)
    if not cells:
        raise ValueError("ไม่มีช่องตารางที่มีค่าระดับครบ 4 มุม")
    sums = [sum(g[i][j] for i in range(len(g)) for j in range(n) if use[i][j] == k) for k in (1, 2, 3, 4)]
    lost = sum(1 for i in range(len(g)) for j in range(n) if g[i][j] is not None and not use[i][j])
    return {"cells": cells, "area": cells * A, "sums": sums, "cut": cut, "fill": fill, "unused": lost,
            "net": A / 4 * sum(k * s for k, s in zip((1, 2, 3, 4), sums))}


def parse_grid(text) -> list:
    """One row a line, commas, tabs or blanks between; «-» or «x» where there is no level."""
    out = []
    for ln, line in enumerate(text.splitlines(), 1):
        parts = line.replace(",", " ").split()
        if not parts:
            continue
        try:
            out.append([None if p in "-xX" else float(p) for p in parts])
        except ValueError:
            raise ValueError(f"ตารางค่าระดับบรรทัดที่ {ln} อ่านไม่ได้: {line.strip()}") from None
    return out


# -- the network -------------------------------------------------------------------------------------

def network(rows, max_paths: int = 20) -> dict:
    """The critical path method. ``rows`` = [(name, description, duration, [names before it])]."""
    by = {}
    for n, text, d, before in rows:
        if n in by:
            raise ValueError(f"กิจกรรม {n} ซ้ำกัน")
        if d < 0:
            raise ValueError(f"กิจกรรม {n}: ระยะเวลาติดลบไม่ได้")
        by[n] = dict(name=n, text=text, days=d, before=list(dict.fromkeys(before)), after=[])
    if not by:
        raise ValueError("ยังไม่มีกิจกรรม")
    for a in by.values():
        for p in a["before"]:
            if p not in by:
                raise ValueError(f"กิจกรรม {a['name']}: ไม่มีกิจกรรมก่อนหน้าชื่อ {p}")
            by[p]["after"].append(a["name"])
    order, left = [], {n: len(a["before"]) for n, a in by.items()}
    ready = [n for n in by if not left[n]]
    while ready:
        n = ready.pop(0)
        order.append(n)
        for m in by[n]["after"]:
            left[m] -= 1
            if not left[m]:
                ready.append(m)
    if len(order) < len(by):
        raise ValueError("กิจกรรมรอกันเป็นวงกลม: " + ", ".join(n for n in by if n not in order))
    for n in order:
        a = by[n]
        a["es"] = max((by[p]["ef"] for p in a["before"]), default=0)
        a["ef"] = a["es"] + a["days"]
    end = max(a["ef"] for a in by.values())
    for n in reversed(order):
        a = by[n]
        a["lf"] = min((by[m]["ls"] for m in a["after"]), default=end)
        a["ls"] = a["lf"] - a["days"]
        a["tf"] = a["ls"] - a["es"]
        a["ff"] = min((by[m]["es"] for m in a["after"]), default=end) - a["ef"]
        a["critical"] = abs(a["tf"]) < 1e-9
    paths = []

    def walk(n, path):
        if len(paths) >= max_paths:
            return
        a, path = by[n], path + [n]
        nxt = [m for m in a["after"] if by[m]["critical"] and abs(by[m]["es"] - a["ef"]) < 1e-9]
        if abs(a["ef"] - end) < 1e-9 and not nxt:
            paths.append(path)
        for m in nxt:
            walk(m, path)
    for n in by:
        if by[n]["critical"] and not by[n]["before"]:
            walk(n, [])
    return {"days": end, "tasks": list(by.values()), "paths": paths}
