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


# ---------------------------------------------------------------------------
# levelling, run forward and back (วิชาการระดับ โรงเรียนแผนที่ กรมแผนที่ทหาร, บทที่ 6–7)
# ---------------------------------------------------------------------------

def run(backsights, foresights) -> float:
    """The height difference of one run: ΣBS − ΣFS (m)."""
    if not backsights or len(backsights) != len(foresights):
        raise ValueError(f"จำนวนไม้หลัง ({len(backsights)}) และไม้หน้า ({len(foresights)}) ต้องเท่ากัน")
    return math.fsum(backsights) - math.fsum(foresights)


def level_section(forward, back, km, c_mm) -> dict:
    """One section levelled both ways: the discrepancy against C √K and the mean, with the sign of the forward run."""
    if km <= 0:
        raise ValueError("ระยะของตอนการระดับต้องมากกว่า 0 กม.")
    diff, allow = (forward + back) * 1000.0, c_mm * math.sqrt(km)
    return {"forward": forward, "back": back, "km": km, "diff_mm": diff, "allowance_mm": allow,
            "passes": abs(diff) <= allow + 1e-9, "mean": (forward - back) / 2.0}


def level_line(start_rl, close_rl, sections, c_section, c_line) -> dict:
    """A line of sections (name of the far mark, km, forward, back) between two known marks, its misclosure
    shared in proportion to the distance."""
    if not sections:
        raise ValueError("ต้องมีตอนการระดับอย่างน้อย 1 ตอน")
    secs = [dict(level_section(f, b, km, c_section), name=name) for name, km, f, b in sections]
    K = math.fsum(s["km"] for s in secs)
    raw = start_rl + math.fsum(s["mean"] for s in secs)
    mis = raw - close_rl
    rl = start_rl
    for s in secs:
        s["corr"] = -mis * s["km"] / K
        rl += s["mean"] + s["corr"]
        s["rl"] = rl
    allow = c_line * math.sqrt(K)
    return {"sections": secs, "km": K, "raw_close": raw, "misclosure_mm": mis * 1000.0, "allowance_mm": allow,
            "corr_per_km": -mis / K, "passes": abs(mis) * 1000.0 <= allow + 1e-9,
            "sections_pass": all(s["passes"] for s in secs)}


def three_wire(setups, start_rl=0.0, close_rl=None, c_mm=None) -> dict:
    """A run read on the three wires: each set-up is (BS upper, middle, lower, FS upper, middle, lower) in m.
    The reading is the mean of the wires and the sight 100 × (upper − lower); the two half intervals of a sight
    should be equal (``diff`` in mm). The misclosure on ``close_rl`` is shared by the length of the sights."""
    if not setups:
        raise ValueError("ต้องมีการตั้งกล้องอย่างน้อย 1 ครั้ง")
    out = []
    for i, wires in enumerate(setups, 1):
        row = {}
        for key, (u, m, lo) in (("bs", wires[:3]), ("fs", wires[3:])):
            if not u > m > lo:
                raise ValueError(f"ตั้งกล้องครั้งที่ {i} {key.upper()}: ต้องเป็น สายใยบน > กลาง > ล่าง — ตรวจค่าอ่าน")
            row[key] = (u + m + lo) / 3.0
            row[key + "_dist"] = 100.0 * (u - lo)
            row[key + "_diff_mm"] = round(((u - m) - (m - lo)) * 1000.0, 6) + 0.0      # no «-0.0»
        row["dh"] = row["bs"] - row["fs"]
        out.append(row)
    db, df = math.fsum(r["bs_dist"] for r in out), math.fsum(r["fs_dist"] for r in out)
    K = (db + df) / 1000.0
    dh = math.fsum(r["dh"] for r in out)
    mis = None if close_rl is None else start_rl + dh - close_rl
    rl, run_m = start_rl, 0.0
    for r in out:
        rl += r["dh"]
        run_m += r["bs_dist"] + r["fs_dist"]
        r["rl_raw"] = rl
        r["rl"] = rl - (mis or 0.0) * run_m / (K * 1000.0)
    allow = c_mm * math.sqrt(K) if c_mm else None
    return {"setups": out, "dh": dh, "bs_m": db, "fs_m": df, "km": K, "allowance_mm": allow,
            "misclosure_mm": None if mis is None else mis * 1000.0,
            "passes": None if mis is None or allow is None else abs(mis) * 1000.0 <= allow + 1e-9}


def profile(rows, start_rl) -> dict:
    """Profile levelling by the height of instrument: rows of (station, BS, IFS, FS), None where not read.
    The first row is the bench mark's BS; a turning point has both its FS and the new BS."""
    if not rows or rows[0][1] is None:
        raise ValueError("แถวแรกต้องเป็นหมุดเริ่มที่มีค่าไม้หลัง (BS)")
    out, hi, rl, sb, sf = [], None, float(start_rl), 0.0, 0.0
    for i, (name, bs, ifs, fs) in enumerate(rows):
        if ifs is not None and (bs is not None or fs is not None):
            raise ValueError(f"{name}: จุดที่มี IFS ต้องไม่มี BS หรือ FS ในแถวเดียวกัน")
        if i:
            read = ifs if ifs is not None else fs
            if read is None or hi is None:
                raise ValueError(f"{name}: ไม่มีค่าไม้หน้า (IFS หรือ FS) หรือยังไม่มีค่าไม้หลังหลังย้ายกล้อง")
            z = hi - read
        else:
            if ifs is not None or fs is not None:
                raise ValueError("แถวแรกต้องมีเฉพาะค่าไม้หลัง (BS)")
            z = rl
        if fs is not None:
            rl, hi = z, None
            sf += fs
        if bs is not None:
            hi = z + bs
            sb += bs
        out.append({"name": name, "rl": z, "hi": hi if bs is not None else None})
    if rows[-1][3] is None:
        raise ValueError("แถวสุดท้ายต้องเป็นจุดปิดที่มีค่าไม้หน้า (FS)")
    return {"rows": out, "sum_bs": sb, "sum_fs": sf, "close": rl}
