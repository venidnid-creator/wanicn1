# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สำรวจด้วยโดรน / ภาพถ่ายทางอากาศ — flight planning and the accuracy check.

Sources (the owner's documents): วสท. 012033-19 (H = GSD·f·IW / (100·SW), control points by class of camera, their accuracy
¼ of the map's, accuracy of the map 2.4 X and 1.96 X); กรมโยธาธิการและผังเมือง (overlap ≥ 75 %, sidelap ≥ 60 %, table 1-2,
map classes 1–3); «การรังวัดด้วยภาพดิจิทัล» chapters 2 and 4 and Paine & Kiser, Aerial Photography and Image
Interpretation, chapters 2 and 6 (points and heights on photographs, their accuracy); «การสำรวจด้วยภาพถ่ายทางอากาศ» (strips and photographs, worked examples); NSSDA (FGDC-STD-007.3).
"""
from __future__ import annotations

import math

#: The ceiling without a permit that วสท. 012033-19 quotes from the Ministry of Transport's announcement of 2558.
CEILING = 90.0

#: class → (name, horizontal and vertical accuracy at 95 % in GSD, least control points of one flight, their spacing m).
#: Where วสท. and กรมโยธาธิการฯ differ (2.4 or 2 GSD horizontal) the larger is used.
GRADES = {"consumer": ("ทั่วไป (Consumer) — ชัตเตอร์แบบ Rolling", 5.0, 6.0, 9, 500),
          "professional": ("มืออาชีพ (Professional) — ชัตเตอร์แบบ Global", 2.4, 3.5, 5, 1000),
          "survey": ("งานสำรวจ (Survey) — Global + RTK/PPK", 2.4, 3.0, 3, 2000)}


def _need(**kw):
    for v in kw.values():
        if not v > 0:
            raise ValueError("ค่าของกล้อง ความสูงบิน ขนาดพื้นที่ และความเร็วต้องมากกว่า 0")


def height(gsd_cm, f, sw, iw):
    _need(a=gsd_cm, b=f, c=sw, d=iw)
    return gsd_cm * f * iw / (sw * 100)


def gsd(h, f, sw, iw):
    _need(a=h, b=f, c=sw, d=iw)
    return h * sw * 100 / (f * iw)


def gsd_for(horizontal_cm, vertical_cm, grade):
    """The largest GSD that gives both accuracies (95 %)."""
    _need(a=horizontal_cm, b=vertical_cm)
    _n, h, v, _c, _d = GRADES[grade]
    return min(horizontal_cm / h, vertical_cm / v)


def _ceil(x):
    return math.ceil(x - 1e-9)


def layout(length, width, along, across, overlap, sidelap, speed, extra=2) -> dict:
    """Strips along ``length``; a photograph covers ``along`` × ``across`` m. ``extra`` photographs beyond each end."""
    _need(a=length, b=width, c=along, d=across, e=speed)
    if not (0 <= overlap < 100 and 0 <= sidelap < 100):
        raise ValueError("ส่วนซ้อนและส่วนเกยต้องอยู่ระหว่าง 0 ถึงน้อยกว่า 100 %")
    B, W = along * (1 - overlap / 100), across * (1 - sidelap / 100)
    strips = _ceil(width / W) + 1
    per = _ceil(length / B) + 1 + 2 * extra
    run = (per - 1) * B
    dist = strips * run + (strips - 1) * W
    return {"base": B, "spacing": W, "strips": strips, "per_strip": per, "photos": strips * per,
            "interval": B / speed, "distance": dist, "minutes": dist / speed / 60}


def plan(*, f, sw, sh, iw, ih, h, length, width, overlap=80, sidelap=70, speed=8, grade="professional", battery=20) -> dict:
    """A drone flight: the long side of the picture across the line of flight."""
    _need(a=sh, b=ih, c=battery)
    g = gsd(h, f, sw, iw)
    r = layout(length, width, g * ih / 100, g * iw / 100, overlap, sidelap, speed)
    _n, ah, av, least, gap = GRADES[grade]
    # a control point at every corner and not more than ``gap`` apart both ways
    gcp = max(least, (_ceil(length / gap) + 1) * (_ceil(width / gap) + 1)) if max(length, width) > gap else least
    r.update(h=h, gsd=g, along=g * ih / 100, across=g * iw / 100, acc_h=g * ah, acc_v=g * av, gcp=gcp, gcp_gap=gap,
             gcp_acc_h=g * ah / 4, gcp_acc_v=g * av / 4, target=(g * 15, g * 25), flights=_ceil(r["minutes"] / battery),
             shutter=g / 100 / speed)
    warn = []
    if h > CEILING:
        warn.append(f"สูงเกิน {CEILING:g} ม. — ต้องได้รับอนุญาตก่อนบิน")
    if overlap < 75:
        warn.append("ส่วนซ้อนน้อยกว่า 75 % (เกณฑ์กรมโยธาธิการและผังเมือง / กรมที่ดิน)")
    if sidelap < 60:
        warn.append("ส่วนเกยน้อยกว่า 60 % (เกณฑ์กรมโยธาธิการและผังเมือง / กรมที่ดิน)")
    r["warn"] = warn
    return r


def accuracy(rows) -> dict:
    """rows: (name, N, E, Z on the map, N, E, Z surveyed). Differences are map − survey."""
    if not rows:
        raise ValueError("ต้องมีจุดตรวจสอบอย่างน้อย 1 จุด")
    d = [(r[0], r[1] - r[4], r[2] - r[5], r[3] - r[6]) for r in rows]
    n = len(d)
    rms = [math.sqrt(sum(x[i] ** 2 for x in d) / n) for i in (1, 2, 3)]
    mean = [sum(x[i] for x in d) / n for i in (1, 2, 3)]
    rn, re, rz = rms
    r = math.hypot(rn, re)
    lo, hi = min(rn, re), max(rn, re)
    # NSSDA: 1.7308 RMSEr when the two are equal, 2.4477 · ½(RMSEx + RMSEy) when the ratio is 0.6–1
    h95 = 1.7308 * r if hi == 0 or lo / hi > 1 - 1e-9 else 2.4477 * 0.5 * (rn + re)
    return {"rows": d, "n": n, "mean": mean, "rmse_n": rn, "rmse_e": re, "rmse_z": rz, "rmse_r": r,
            "h95": h95, "v95": 1.96 * rz, "ratio_ok": hi == 0 or lo / hi >= 0.6}


def map_class(rmse, limit):
    """1, 2 or 3 (once, twice, three times the limit of class 1) or None."""
    for k in (1, 2, 3):
        if rmse <= k * limit + 1e-12:
            return k
    return None


# -- measuring on vertical photographs -----------------------------------------------------------------------------

def ground_point(x, y, f, E0, N0, Z0, Z, turn=0.0) -> tuple:
    """Ground E, N of an image point (mm) of a truly vertical photograph taken from E0, N0, Z0; ``turn`` = κ, degrees
    from the ground E axis to the photograph's x axis, counter-clockwise. Eq. 2-31, 2-32."""
    if not f > 0 or not Z0 > Z:
        raise ValueError("โฟกัสต้องมากกว่า 0 และจุดเปิดถ่ายต้องสูงกว่าพื้นดิน")
    k, a = (Z0 - Z) / f, math.radians(turn)
    return E0 + k * (x * math.cos(a) - y * math.sin(a)), N0 + k * (x * math.sin(a) + y * math.cos(a))


def lean_height(d, r, H) -> float:
    """Height of an upright thing from how far its top leans out: h = d·H / r, r from the photograph's centre to the
    image of the top, H the flying height above its foot."""
    if not (r > 0 and H > 0 and 0 <= d < r):
        raise ValueError("ระยะ r และความสูงบินต้องมากกว่า 0 และ d ต้องไม่ติดลบและน้อยกว่า r")
    return d * H / r


def parallax_height(dp, pb, H) -> float:
    """Height from a stereo pair: h = H·dP / (Pb + dP), Pb the parallax of the foot, H above the foot."""
    if not (pb > 0 and H > 0 and pb + dp > 0):
        raise ValueError("พารัลแลกซ์ที่ฐานและความสูงบินต้องมากกว่า 0")
    return H * dp / (pb + dp)


def stereo_accuracy(f, H, base, sx) -> dict:
    """f mm, H and base m, sx = σ of an image coordinate in µm: σ of position H/f·σx, of height H²/(b·f)·1.4σx (eq.
    4-33, 4-36) and the book's rule of thumb 0.15 ‰ of H for ordinary points."""
    _need(a=f, b=H, c=base, d=sx)
    s = sx * 1e-6
    return {"xy": H / (f / 1000) * s, "z": H * H / (base * f / 1000) * 1.4 * s, "z_rule": 0.15e-3 * H}
