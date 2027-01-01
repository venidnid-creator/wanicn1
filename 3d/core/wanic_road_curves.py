# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves on a traced road (owner 1 Jan «จุดที่มีโค้ง ให้โค้งสวยงาม ไม่เป็นเส้นตรง เพราะจะต้องคำนวณระยะเข้าโค้ง ตามหลักทำโค้ง
ถนน ว่าใช้ความเร็วรถได้ไม่เกินกี่กิโลเมตร/ชม. คุณคำนวณแต่ละโค้งมาได้เลย»): every bend of a centre line becomes a simple
circular curve — the largest radius (rounded as a designer writes it) whose tangents fit in the straights either side —
with its elements Δ T L E M and the speed it takes, V = √(127 R (e + f)) with f the side friction of ทถ-2-104 (the same
rule as the road-design tab, core.wanic_road.entry_speed)."""
from __future__ import annotations

import math

MIN_DEFLECTION = 8.0           # degrees: a smaller turn of a traced line is the picture's noise, not a curve
TANGENT_SHARE = 0.48           # a tangent takes at most this share of each straight (two curves never overlap)


def _az(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _dms(x: float) -> str:
    t = round(abs(x) * 3600.0)
    d, r = divmod(int(t), 3600)
    m, s = divmod(r, 60)
    return f"{d}°{m:02d}′{s:02d}″"


def fillet(points, e_pct: float = 0.0, step: float = 2.0, simplify: float = 0.0):
    """``points`` the road's centre line [(x, y)] (m) → (smooth line [(x, y)], curves [dict]). Each curve: {"no",
    "pi", "delta", "dir" (ซ้าย/ขวา), "R", "T", "L", "E", "M", "LC", "pc", "pt", "V" km/h at ``e_pct`` % superelevation,
    "V0" at no superelevation}."""
    from core import wanic_road as RD
    pts = [tuple(map(float, p[:2])) for p in points]
    if simplify and len(pts) > 2:
        # a traced line wobbles pixel by pixel: its real turning points (PI) are kept, the wobble is not a curve
        from core import wanic_site_imagery as SIM
        pts = [tuple(p) for p in SIM._simplify(pts, float(simplify))]
    if len(pts) < 3:
        return pts, []
    # the usable straight either side of a PI: half of each neighbouring segment (the next curve takes the rest)
    out = [pts[0]]
    curves = []
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        turn = (_az(b, c) - _az(a, b) + 540.0) % 360.0 - 180.0
        if abs(turn) < MIN_DEFLECTION:
            out.append(b)
            continue
        half = math.radians(abs(turn)) / 2.0
        t_max = TANGENT_SHARE * min(math.dist(a, b), math.dist(b, c))
        R = RD.nice_radius(t_max / math.tan(half))
        while R > 1.0 and R * math.tan(half) > t_max:
            R -= 1.0
        if R < 3.0:
            out.append(b)                                 # too tight for a curve: an angle point
            continue
        T = R * math.tan(half)
        L = R * math.radians(abs(turn))
        E = R * (1.0 / math.cos(half) - 1.0)
        M = R * (1.0 - math.cos(half))
        LC = 2.0 * R * math.sin(half)
        u1 = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
        u2 = ((c[0] - b[0]) / math.dist(b, c), (c[1] - b[1]) / math.dist(b, c))
        pc = (b[0] - u1[0] * T, b[1] - u1[1] * T)
        pt = (b[0] + u2[0] * T, b[1] + u2[1] * T)
        sgn = -1.0 if turn > 0 else 1.0                   # the centre on the inside of the turn (y up, azimuth from N)
        nx, ny = (-u1[1] * sgn, u1[0] * sgn)
        cen = (pc[0] + nx * R, pc[1] + ny * R)
        a0 = math.atan2(pc[1] - cen[1], pc[0] - cen[0])
        a1 = math.atan2(pt[1] - cen[1], pt[0] - cen[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        n = max(4, int(math.ceil(L / step)))
        out.append(pc)
        out += [(cen[0] + R * math.cos(a0 + da * k / n), cen[1] + R * math.sin(a0 + da * k / n)) for k in range(1, n)]
        out.append(pt)
        curves.append({"no": len(curves) + 1, "pi": b, "delta": abs(turn), "dir": "ขวา" if turn > 0 else "ซ้าย",
                       "R": R, "T": T, "L": L, "E": E, "M": M, "LC": LC, "pc": pc, "pt": pt,
                       "V": RD.entry_speed(R, e_pct), "V0": RD.entry_speed(R, 0.0)})
    out.append(pts[-1])
    # the chainage of every PC and PT along the road (from its first point)
    ch, acc = [0.0], 0.0
    for p, q in zip(out, out[1:]):
        acc += math.dist(p, q)
        ch.append(acc)
    for c in curves:
        for k in ("pc", "pt"):
            j = min(range(len(out)), key=lambda i: math.dist(out[i], c[k]))
            c["sta_" + k] = ch[j]
    return out, curves


def sta(m) -> str:
    """A chainage as a station «0+123.45»."""
    if m is None:
        return "-"
    km, r = divmod(float(m), 1000.0)
    return f"{int(km)}+{r:06.2f}"


def curve_lines(name: str, curves, e_pct: float = 0.0, origin=(0.0, 0.0)) -> list:
    """The table of a road's curves for the panel's output."""
    if not curves:
        return [f"  {name}: ไม่มีโค้ง (แนวตรง หรือหักมุมน้อยกว่า {MIN_DEFLECTION:g}°)"]
    out = [f"  {name}: {len(curves)} โค้ง"]
    for c in curves:
        out.append(f"    โค้งที่ {c['no']} เลี้ยว{c['dir']} · มุมโค้ง Δ {_dms(c['delta'])} · รัศมี R {c['R']:,.0f} ม. · "
                   f"ความยาวโค้ง L {c['L']:,.2f} ม. · เริ่มโค้ง PC {sta(c.get('sta_pc'))} (E {c['pc'][0] + origin[0]:,.2f}, "
                   f"N {c['pc'][1] + origin[1]:,.2f}) → สิ้นสุดโค้ง PT {sta(c.get('sta_pt'))} (E {c['pt'][0] + origin[0]:,.2f}, "
                   f"N {c['pt'][1] + origin[1]:,.2f}) · T {c['T']:,.2f} · "
                   f"E {c['E']:,.2f} · M {c['M']:,.2f} · คอร์ด {c['LC']:,.2f} ม. · "
                   f"PI (E {c['pi'][0] + origin[0]:,.2f}, N {c['pi'][1] + origin[1]:,.2f}) → "
                   f"ความเร็วไม่เกิน {c['V0']:.0f} กม./ชม. (ไม่ยกโค้ง)"
                   + (f" · {c['V']:.0f} กม./ชม. เมื่อยกโค้ง e = {e_pct:g}%" if e_pct else ""))
    return out


SOURCE = ("ความเร็วผ่านโค้ง V = √(127 R (e + f)) — f แรงเสียดทานด้านข้างตามมาตรฐาน ทถ-2-104 (ค่า AASHTO ตามความเร็ว) "
          "ปัดลงทีละ 5 กม./ชม. · ส่วนโค้ง T = R tan(Δ/2) · L = R Δ · E = R (sec(Δ/2) − 1) · M = R (1 − cos(Δ/2))")
