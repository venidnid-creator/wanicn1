# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สมุดสนามงานวงรอบ: the readings of one station reduced to the angle and the distance a traverse needs.

Two ways of booking, from the owner's field-book forms (23 Dec), whose worked examples are the tests:

* LLRR — each set reads A left, B left, B right, A right; the angle is B − A on each face, and the mean of all.
* DRDR (โรงเรียนแผนที่ กรมแผนที่ทหาร) — each set reads A direct, A reverse, B reverse, B direct, and the second
  set starts on B, so it measures the rest of the circle: the two angles must sum to 360° and share the misclosure.

The zenith pairs must sum to 360°; half the misclosure goes to each face. HD = SD · sin Z.
"""
from __future__ import annotations

import math

#: (target, face) in the order of the numbers printed on the forms
LLRR = (("A", "L"), ("B", "L"), ("B", "R"), ("A", "R"))
DRDR_1 = (("A", "D"), ("A", "R"), ("B", "R"), ("B", "D"))
DRDR_2 = (("B", "D"), ("B", "R"), ("A", "R"), ("A", "D"))
ORDERS = {"LLRR": LLRR + LLRR, "DRDR": DRDR_1 + DRDR_2}
BLUNDER_DEG = 1.0               # two faces further apart than this are a misreading, not an error to average


def _diff(a, b) -> float:
    """a − b in −180…180."""
    return (a - b + 180.0) % 360.0 - 180.0


def _mean(a, b, what) -> float:
    """The mean of two angles on the circle (359°59′59″ and 0°00′01″ → 0°)."""
    d = _diff(b, a)
    if abs(d) > BLUNDER_DEG:
        raise ValueError(f"{what}: ค่าอ่านสองหน้ากล้องต่างกัน {abs(d):.2f}° — ตรวจค่าอ่านหรือลำดับการจด")
    return (a + d / 2.0) % 360.0


def _sets(readings):
    if not readings or len(readings) % 4:
        raise ValueError("ค่าอ่านจานองศาราบต้องครบชุดละ 4 ค่า")
    return [readings[i:i + 4] for i in range(0, len(readings), 4)]


def llrr(readings) -> dict:
    """The angle to the right A → B of one or more sets of four readings (°)."""
    sets = []
    for i, (la, lb, rb, ra) in enumerate(_sets(readings), 1):
        left, right = (lb - la) % 360.0, (rb - ra) % 360.0
        sets.append({"left": left, "right": right, "mean": _mean(left, right, f"ชุดที่ {i}")})
    first = sets[0]["mean"]
    for i, s in enumerate(sets[1:], 2):
        _mean(first, s["mean"], f"ชุดที่ 1 กับชุดที่ {i}")
    angle = (first + sum(_diff(s["mean"], first) for s in sets) / len(sets)) % 360.0
    return {"sets": sets, "angle": angle}


def drdr(readings) -> dict:
    """The angle A → B, and B → A of the second set, closed on 360° (°)."""
    sets = _sets(readings)
    if len(sets) != 2:
        raise ValueError("แบบ DRDR ต้องมีค่าอ่าน 2 ชุด (8 ค่า)")
    (a_d, a_r, b_r, b_d), (b2_d, b2_r, a2_r, a2_d) = sets
    a, b = _mean(a_d, a_r - 180.0, "ชุดที่ 1 ที่หมาย A"), _mean(b_d, b_r - 180.0, "ชุดที่ 1 ที่หมาย B")
    b2, a2 = _mean(b2_d, b2_r - 180.0, "ชุดที่ 2 ที่หมาย B"), _mean(a2_d, a2_r - 180.0, "ชุดที่ 2 ที่หมาย A")
    ab, ba = (b - a) % 360.0, (a2 - b2) % 360.0
    mis = ab + ba - 360.0
    if abs(mis) > BLUNDER_DEG:
        raise ValueError(f"ผลรวมมุมสองชุด {ab + ba:.3f}° ไม่ใช่ 360° — ตรวจค่าอ่านหรือลำดับการจด")
    return {"directions": (a, b, b2, a2), "raw": (ab, ba), "misclosure_sec": mis * 3600.0,
            "correction_sec": -mis * 1800.0, "angle": ab - mis / 2.0, "explement": ba - mis / 2.0}


def zenith(pairs) -> dict:
    """The zenith angle from (left, right) circle readings (°), each pair closed on 360°."""
    if not pairs:
        raise ValueError("ต้องมีค่าอ่านจานองศาดิ่งอย่างน้อย 1 คู่ (หน้าซ้ายและหน้าขวา)")
    out = []
    for i, (left, right) in enumerate(pairs, 1):
        mis = left + right - 360.0
        if abs(mis) > BLUNDER_DEG:
            raise ValueError(f"มุมดิ่งคู่ที่ {i}: ผลรวม {left + right:.3f}° ไม่ใช่ 360° — ตรวจค่าอ่าน")
        out.append({"misclosure_sec": mis * 3600.0, "z": left - mis / 2.0})
    return {"pairs": out, "z": sum(p["z"] for p in out) / len(out)}


def distance(slopes, z, hi=0.0, ht=0.0) -> dict:
    """Horizontal distance and height difference (ground to ground) from the slope distances (m) and Z (°)."""
    if not slopes or min(slopes) <= 0:
        raise ValueError("ต้องมีระยะลาดอย่างน้อย 1 ค่า และมากกว่า 0")
    sd = sum(slopes) / len(slopes)
    r = math.radians(z)
    return {"sd": sd, "spread_mm": (max(slopes) - min(slopes)) * 1000.0, "hd": sd * math.sin(r),
            "dh": sd * math.cos(r) + hi - ht}
