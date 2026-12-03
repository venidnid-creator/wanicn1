# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เสถียรภาพลาดคันทาง (ค5, owner 3 Dec — the THAI-SLOPE step of the กรมทางหลวง manual, written here
from the textbook methods, not copied): a road embankment on a foundation soil, a circular slip surface,
the method of slices.

Frame: the road axis at x = 0, the original ground at y = 0, the embankment of height ``H`` with half crest
``b`` and side slope 1:``n`` (V:H) on the right, the foundation layer to depth ``D`` (firm base below).
A slice's weight counts the fill above y = 0 and the foundation soil below it; the pore pressure comes from
a water table ``zw`` below the ground (None: dry); a traffic surcharge ``q`` (kPa) acts on the crest.

* Ordinary (Fellenius)  FS = Σ[c·l + (W·cosα − u·l)·tanφ] / Σ W·sinα
* Bishop simplified     FS = Σ[(c·b + (W − u·b)·tanφ) / mα] / Σ W·sinα,  mα = cosα + sinα·tanφ/FS
* Janbu simplified      FS = f0·Σ[(c·b + (W − u·b)·tanφ) / (cosα·mα)] / Σ W·tanα

The critical circle is searched over a grid of centres and of depths the circle touches, then refined
around the lowest. Checked against Taylor's chart (φ = 0, deep base) and the infinite slope (c = 0).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

GAMMA_W = 9.81
METHODS = (("bishop", "Bishop (Simplified)"), ("ordinary", "Ordinary (Fellenius)"),
           ("janbu", "Janbu (Simplified)"))
# FS ที่ต้องการ (เกณฑ์ที่ใช้ทั่วไปในงานคันทาง)
CASES = (("long", "ระยะยาว (หลังก่อสร้าง)", 1.5), ("const", "ระหว่างก่อสร้าง", 1.3),
         ("quake", "แผ่นดินไหว / น้ำลดลงเร็ว", 1.1))


@dataclass
class Soil:
    name: str
    gamma: float = 18.0          # kN/m³
    c: float = 10.0              # kPa
    phi: float = 25.0            # degrees


@dataclass
class SlopeInput:
    H: float = 3.0               # embankment height, m
    b: float = 4.0               # half crest width (axis to crest edge), m
    n: float = 2.0               # side slope 1:n (V:H)
    D: float = 5.0               # foundation layer depth to firm base, m
    fill: Soil = field(default_factory=lambda: Soil("ดินถมคันทาง", 19.0, 10.0, 28.0))
    found: Soil = field(default_factory=lambda: Soil("ดินฐานราก", 17.0, 15.0, 10.0))
    zw: Optional[float] = None   # water table below ground, m (None: dry)
    q: float = 12.0              # traffic surcharge on the crest, kPa
    case: str = "long"
    slices: int = 30


@dataclass
class Circle:
    xc: float
    yc: float
    R: float
    fs: dict = field(default_factory=dict)       # method → FS
    x0: float = 0.0
    x1: float = 0.0


@dataclass
class SlopeResult:
    inp: SlopeInput
    crit: dict                    # method → Circle (the lowest FS for that method)
    tried: int = 0

    @property
    def fs_required(self) -> float:
        return next(v for k, _t, v in CASES if k == self.inp.case)

    def fs(self, method: str = "bishop") -> float:
        c = self.crit.get(method)
        return c.fs[method] if c else float("inf")

    def ok(self, method: str = "bishop") -> bool:
        return self.fs(method) >= self.fs_required


def surface(inp: SlopeInput, x: float) -> float:
    if x <= inp.b:
        return inp.H
    return max(0.0, inp.H - (x - inp.b) / inp.n)


def _toe(inp: SlopeInput) -> float:
    return inp.b + inp.n * inp.H


def _base(xc, yc, R, x):
    d = R * R - (x - xc) ** 2
    return None if d < 0 else yc - math.sqrt(d)


def _ends(inp, xc, yc, R):
    """Where the circle's lower arc comes out of the ground surface: (x_left, x_right) or None."""
    lo, hi = xc - R + 1e-6, xc + R - 1e-6
    xs = [lo + (hi - lo) * i / 400 for i in range(401)]
    inside = [(_base(xc, yc, R, x) or 1e9) < surface(inp, x) - 1e-6 for x in xs]
    if not any(inside):
        return None
    i0 = inside.index(True)
    i1 = len(inside) - 1 - inside[::-1].index(True)
    if not all(inside[i0:i1 + 1]):
        return None                             # cuts out and in again: not one slip mass

    def root(a, b):
        fa = (_base(xc, yc, R, a) or 1e9) - surface(inp, a)
        for _ in range(40):
            m = (a + b) / 2
            fm = (_base(xc, yc, R, m) or 1e9) - surface(inp, m)
            if (fm < 0) == (fa < 0):
                a, fa = m, fm
            else:
                b = m
        return (a + b) / 2
    xl = root(xs[max(0, i0 - 1)], xs[i0]) if i0 > 0 else xs[0]
    xr = root(xs[i1 + 1], xs[i1]) if i1 < len(xs) - 1 else xs[-1]
    return xl, xr


def slices(inp: SlopeInput, xc, yc, R):
    """[(width, W, alpha, c, phi, u)] of the slip mass, or None."""
    e = _ends(inp, xc, yc, R)
    if e is None:
        return None
    x0, x1 = e
    if x1 - x0 < 0.3 or x1 <= inp.b * 0.5:
        return None
    n = max(8, int(inp.slices))
    w = (x1 - x0) / n
    out = []
    ywt = None if inp.zw is None else -float(inp.zw)
    for i in range(n):
        xm = x0 + (i + 0.5) * w
        ys = surface(inp, xm)
        yb = _base(xc, yc, R, xm)
        if yb is None or yb >= ys:
            continue
        if yb < -inp.D - 1e-6:
            return None                         # through the firm base
        W = inp.fill.gamma * max(0.0, ys - max(yb, 0.0)) * w
        W += inp.found.gamma * max(0.0, min(ys, 0.0) - yb) * w
        if xm <= inp.b:
            W += inp.q * w
        alpha = math.asin(max(-1.0, min(1.0, (xc - xm) / R)))   # the slope falls to the right
        soil = inp.fill if yb >= 0 else inp.found
        u = GAMMA_W * (ywt - yb) if ywt is not None and yb < ywt else 0.0
        out.append((w, W, alpha, soil.c, math.radians(soil.phi), u))
    return (out, x0, x1) if out else None


def fs_ordinary(sl) -> float:
    num = den = 0.0
    for b, W, a, c, ph, u in sl:
        l = b / math.cos(a)
        num += c * l + max(0.0, W * math.cos(a) - u * l) * math.tan(ph)
        den += W * math.sin(a)
    return num / den if den > 1e-9 else float("inf")


def _bishop_terms(sl, F):
    out = []
    for b, W, a, c, ph, u in sl:
        m = math.cos(a) + math.sin(a) * math.tan(ph) / F
        m = max(m, 0.2)                          # the usual guard against a steep entry slice
        out.append((c * b + max(0.0, W - u * b) * math.tan(ph)) / m)
    return out


def fs_bishop(sl) -> float:
    den = sum(W * math.sin(a) for _b, W, a, *_r in sl)
    if den <= 1e-9:
        return float("inf")
    F = max(0.3, fs_ordinary(sl))
    for _ in range(60):
        F2 = sum(_bishop_terms(sl, F)) / den
        if abs(F2 - F) < 1e-5:
            return F2
        F = F2
    return F


def fs_janbu(sl, x0, x1, depth) -> float:
    den = sum(W * math.tan(a) for _b, W, a, *_r in sl)
    if den <= 1e-9:
        return float("inf")
    cs = [c for _b, _W, _a, c, _p, _u in sl]
    ps = [p for *_r, p, _u in sl]
    k = 0.69 if any(cs) and any(ps) else (0.31 if any(ps) else 0.5)
    L = max(1e-6, x1 - x0)
    f0 = 1.0 + k * (depth / L - 1.4 * (depth / L) ** 2)
    F = max(0.3, fs_ordinary(sl))
    for _ in range(60):
        num = 0.0
        for (b, W, a, c, ph, u) in sl:
            m = max(0.2, math.cos(a) + math.sin(a) * math.tan(ph) / F)
            num += (c * b + max(0.0, W - u * b) * math.tan(ph)) / (math.cos(a) * m)
        F2 = f0 * num / den
        if abs(F2 - F) < 1e-5:
            return F2
        F = F2
    return F


def evaluate(inp: SlopeInput, xc, yc, R) -> Optional[Circle]:
    s = slices(inp, xc, yc, R)
    if s is None:
        return None
    sl, x0, x1 = s
    if sum(W * math.sin(a) for _b, W, a, *_r in sl) <= 1e-6:
        return None
    depth = max(surface(inp, x0 + (x1 - x0) * t / 20) - (_base(xc, yc, R, x0 + (x1 - x0) * t / 20) or 0)
                for t in range(1, 20))
    return Circle(xc, yc, R, {"ordinary": fs_ordinary(sl), "bishop": fs_bishop(sl),
                              "janbu": fs_janbu(sl, x0, x1, depth)}, x0, x1)


def _search(inp, xs, ys, depths, best, tried):
    for xc in xs:
        for yc in ys:
            for yt in depths:
                R = yc - yt
                if R <= 0.5:
                    continue
                c = evaluate(inp, xc, yc, R)
                tried[0] += 1
                if c is None:
                    continue
                for m in c.fs:
                    if m not in best or c.fs[m] < best[m].fs[m]:
                        best[m] = c
    return best


def analyse(inp: SlopeInput, coarse: int = 9) -> SlopeResult:
    """The critical circle of each method: a coarse grid, then two finer grids around the lowest."""
    H, D = max(0.1, inp.H), max(0.0, inp.D)
    toe = _toe(inp)
    span = toe - inp.b
    xs = [inp.b - 0.5 * span + (1.5 * span + 0.5 * H) * i / (coarse - 1) for i in range(coarse)]
    ys = [H + 0.2 * H + (2.5 * H + D) * i / (coarse - 1) for i in range(coarse)]
    depths = [H * 0.8 - (H * 0.8 + D) * i / (coarse - 1) for i in range(coarse)]
    tried = [0]
    best = _search(inp, xs, ys, depths, {}, tried)
    for m in list(best):
        step = (max(xs) - min(xs)) / (coarse - 1)
        dstep = (H * 0.8 + D) / (coarse - 1)
        for _round in range(3):
            c = best[m]
            yt = c.yc - c.R
            g = [-1.0, -0.5, 0.0, 0.5, 1.0]
            sub = {}
            _search(inp, [c.xc + step * k for k in g], [c.yc + step * k for k in g],
                    [min(H, max(-D, yt + dstep * k)) for k in g], sub, tried)
            if m in sub and sub[m].fs[m] < c.fs[m]:
                best[m] = sub[m]
            step /= 2.5
            dstep /= 2.5
    return SlopeResult(inp, best, tried[0])


def arc_points(c: Circle, n: int = 40) -> list:
    return [(c.x0 + (c.x1 - c.x0) * i / n, _base(c.xc, c.yc, c.R, c.x0 + (c.x1 - c.x0) * i / n))
            for i in range(n + 1)]


def section_points(inp: SlopeInput) -> list:
    """The ground line from the axis out past the toe (for the picture)."""
    toe = _toe(inp)
    return [(0.0, inp.H), (inp.b, inp.H), (toe, 0.0), (toe + max(3.0, inp.H * 2), 0.0)]


# ---- the calculation sheet --------------------------------------------------------------
def report(res: SlopeResult, project: str = "", signer=None) -> str:
    from core import wanic_pavement as V
    i = res.inp
    signer = signer or V.SIGNER
    req = res.fs_required
    case = next(t for k, t, _v in CASES if k == i.case)
    h = V._CSS + V._head("รายการคำนวณเสถียรภาพลาดคันทาง (Slope Stability)", project)
    h += ("<h3>1. รูปตัดคันทาง</h3><table class='t'>"
          f"<tr><td>ความสูงคันทาง H</td><td>{i.H:.2f} ม.</td></tr>"
          f"<tr><td>ครึ่งความกว้างหลังคันทาง b</td><td>{i.b:.2f} ม.</td></tr>"
          f"<tr><td>ความลาดด้านข้าง</td><td>1 : {i.n:.2f} (ตั้ง : ราบ) = {math.degrees(math.atan(1 / i.n)):.1f}°</td></tr>"
          f"<tr><td>ความหนาชั้นดินฐานราก D</td><td>{i.D:.2f} ม. (ใต้ลงไปเป็นชั้นแข็ง)</td></tr>"
          f"<tr><td>ระดับน้ำใต้ดิน</td><td>{'ไม่มี (แห้ง)' if i.zw is None else f'ลึก {i.zw:.2f} ม. จากผิวดินเดิม'}</td></tr>"
          f"<tr><td>น้ำหนักจราจรบนหลังคันทาง q</td><td>{i.q:.1f} kN/ตร.ม.</td></tr></table>"
          + V._ex("คันทางคือดินที่ถมยกระดับถนน ด้านข้างลาดลงสู่ดินเดิม — ตรวจว่าดินจะไม่เลื่อนไถลเป็นแนวโค้ง"))
    h += ("<h3>2. คุณสมบัติดิน</h3><table class='t'><tr><th>ชั้น</th><th>γ (kN/ลบ.ม.)</th>"
          "<th>c (kPa)</th><th>φ (องศา)</th></tr>")
    for s in (i.fill, i.found):
        h += f"<tr><td>{s.name}</td><td>{s.gamma:.1f}</td><td>{s.c:.1f}</td><td>{s.phi:.1f}</td></tr>"
    h += "</table>" + V._ex("γ น้ำหนักดิน · c แรงยึดเกาะ · φ มุมเสียดทานภายใน (จากผลทดสอบดิน)")
    h += ("<h3>3. วิธีคำนวณ</h3><p>แบ่งมวลดินเหนือแนวเลื่อนวงกลมเป็นแท่ง "
          f"{i.slices} แท่ง หาวงกลมวิกฤต (ค่า FS ต่ำสุด) จากการค้นหา {res.tried:,} วง</p><table class='t'>"
          "<tr><td>Ordinary (Fellenius)</td><td>FS = Σ[c·l + (W·cosα − u·l)·tanφ] / Σ W·sinα</td></tr>"
          "<tr><td>Bishop (Simplified)</td><td>FS = Σ[(c·b + (W − u·b)·tanφ) / mα] / Σ W·sinα ; "
          "mα = cosα + sinα·tanφ / FS</td></tr>"
          "<tr><td>Janbu (Simplified)</td><td>FS = f0·Σ[(c·b + (W − u·b)·tanφ) / (cosα·mα)] / Σ W·tanα</td></tr>"
          "</table>" + V._ex("FS (ค่าความปลอดภัย) = แรงต้านการเลื่อน ÷ แรงที่ทำให้เลื่อน — มากกว่า 1 คือไม่เลื่อน"))
    h += (f"<h3>4. ผลการตรวจสอบ — กรณี{case} ต้องการ FS ≥ {req:.2f}</h3><table class='t'>"
          "<tr><th>วิธี</th><th>จุดศูนย์กลาง x, y (ม.)</th><th>รัศมี R (ม.)</th><th>FS ต่ำสุด</th><th>ผล</th></tr>")
    for m, t in METHODS:
        c = res.crit.get(m)
        if c is None:
            continue
        f = c.fs[m]
        h += (f"<tr><td>{t}</td><td>{c.xc:.2f}, {c.yc:.2f}</td><td>{c.R:.2f}</td><td><b>{f:.3f}</b></td>"
              f"<td>{'ผ่าน' if f >= req else '<span style=color:#b91c1c>ไม่ผ่าน</span>'}</td></tr>")
    h += "</table>"
    if res.ok("bishop"):
        h += f"<p><b>สรุป: ลาดคันทาง 1:{i.n:g} สูง {i.H:.2f} ม. มีเสถียรภาพ (Bishop FS = {res.fs('bishop'):.2f} ≥ {req:.2f})</b></p>"
    else:
        h += (f"<p><b style='color:#b91c1c'>สรุป: ไม่ผ่าน (Bishop FS = {res.fs('bishop'):.2f} &lt; {req:.2f})</b> — "
              "ให้ลาดคันทางให้ลาดน้อยลง (เพิ่ม n) ทำคันดินถ่วง (berm) ปรับปรุงดินฐานราก หรือใช้วัสดุถมที่ดีขึ้น"
              + (f" · ลาด 1:{suggest_n(i):g} ผ่าน" if suggest_n(i) else "") + "</p>")
    return h + V._sign(signer)


def suggest_n(inp: SlopeInput, method: str = "bishop", top: float = 6.0) -> Optional[float]:
    """The steepest side slope 1:n (steps of 0.5) that passes, or None."""
    from dataclasses import replace
    req = next(v for k, _t, v in CASES if k == inp.case)
    n = math.floor(inp.n * 2) / 2 + 0.5
    while n <= top:
        if analyse(replace(inp, n=n), coarse=7).fs(method) >= req:
            return n
        n += 0.5
    return None
