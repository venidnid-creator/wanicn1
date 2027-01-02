# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รังวัดที่ดินด้วย RTK GNSS Network — the checks and calculations of the Department of Lands' regulations.

* RTK 2562: ระเบียบกรมที่ดิน ว่าด้วยการรังวัดทำแผนที่โดยวิธีแผนที่ชั้นหนึ่งด้วยระบบโครงข่ายการรังวัดด้วยดาวเทียมแบบจลน์
  (RTK GNSS Network) พ.ศ. ๒๕๖๒, in force 1 Oct 2562. Its ข้อ ๓ repeals the regulation of 2558. The Department's note
  «เอกสารซักซ้อมความเข้าใจ» explains D1, D2 and which allowance to take.
* 2542: การรังวัดและทำแผนที่เพื่อเก็บรายละเอียดแปลงที่ดิน — detail traverses, ties, the area on the ground.
* 2566: การรังวัดสอบเขต แบ่งแยก และรวมโฉนดที่ดิน — the allowance of a side and of an area.
All read on www.dol.go.th/map on 24 Dec. The worked forms (ร.ว.๘๐ ข, ๒๕ ง, ๒๕ จ) and printed tables are the tests.
Metres and degrees; coordinates are UTM."""
from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

from core.wanic_survey import combined_factor, from_utm, to_utm

RTK = "ระเบียบกรมที่ดิน RTK GNSS Network พ.ศ. ๒๕๖๒"
RTK2 = "ระเบียบกรมที่ดิน RTK GNSS Network (ฉบับที่ ๒) พ.ศ. ๒๕๖๖"   # ราชกิจจาฯ เล่ม ๑๔๐ ตอนพิเศษ ๒๔๗ ง ๓ ต.ค. ๒๕๖๖
DETAIL = "ระเบียบกรมที่ดินว่าด้วยการรังวัดและทำแผนที่เพื่อเก็บรายละเอียดแปลงที่ดิน พ.ศ. ๒๕๔๒"
DEED = "ระเบียบกรมที่ดินว่าด้วยการรังวัดสอบเขต แบ่งแยก และรวมโฉนดที่ดิน พ.ศ. ๒๕๖๖"
POSITION = 0.04                            # RTK ภาคผนวก ค, horizontal
PDOP, RMS_CM = 5.0, 3.0                    # RTK ภาคผนวก ข ข้อ ๒ (๒)(๓)
SECONDS, TIMES = 60, 3                     # RTK ภาคผนวก ข ข้อ ๒ (๕) as replaced by RTK2 ข้อ ๖ (same values)
POST_SECONDS, POST_TIMES = 1200, 2         # RTK2 ข้อ ๖ → ภาคผนวก ข ข้อ ๒ (๖): Post-Processing ≥ ๒๐ นาที × ๒ ครั้ง (was 10)
PAIR_MIN, PAIR_LEAST, PAIR_RATIO = 100.0, 50.0, 3000.0       # RTK ข้อ ๙ (๑)–(๓)
TIE_MAX = 200.0                            # RTK ข้อ ๑๐ as replaced by RTK2 ข้อ ๔: ≤ the baseline and ≤ 200 m
LINE_MAX, LINE_PEGS = 2000.0, 20           # 2542 ข้อ ๔


def factors(pts, H, zone, datum="WGS84") -> dict:
    """C (height), K (scale) and their product at the middle of ``pts`` [(N, E), …], mean height ``H``."""
    N = sum(p[0] for p in pts) / len(pts)
    E = sum(p[1] for p in pts) / len(pts)
    la, lo = from_utm(E, N, zone, datum)
    if not (5 <= la <= 21 and 97 <= lo <= 106.5):
        raise ValueError("พิกัดอยู่นอกประเทศไทย — ตรวจค่า N, E และโซน")
    C, K = combined_factor(la, lo, H, datum)["ef"], to_utm(la, lo, datum, zone)["k"]
    return {"C": C, "K": K, "CK": C * K}


def project_name(day: int, month: int, year_be: int, job: int) -> str:
    """RTK ภาคผนวก ข ข้อ ๑ (๑): 3 ธันวาคม 2560, ร.ว.12 no. 111/2560 → 601203-0111."""
    return f"{year_be % 100:02d}{month:02d}{day:02d}-{job:04d}"


def good_name(name: str) -> bool:
    """RTK ข้อ ๙ (๖) as replaced by RTK2 ข้อ ๓: V, W, X + the province's two digits + five more (V0800001), or six
    more once the five are used up (V08000001); CHK + two + three."""
    return bool(re.fullmatch(r"[VWX]\d{7,8}|CHK\d{5}", name.strip().upper()))


def check_known(known, measured) -> dict:
    """RTK ข้อ ๗: the receiver on a check peg of known (N, E), before work."""
    d = math.dist(known, measured)
    return {"dN": measured[0] - known[0], "dE": measured[1] - known[1], "d": d, "passes": d <= POSITION + 1e-9}


def check_peg(name, shots, post: bool = False) -> dict:
    """RTK ภาคผนวก ข: the occupations of one peg, dicts N, E, pdop, rms (cm), fixed, sec. The mean is its position.
    ``post``: recorded where there is no communication signal, processed later (ข้อ ๒ (๖)): ≥ 10 minutes, twice."""
    why = []
    times, secs = (POST_TIMES, POST_SECONDS) if post else (TIMES, SECONDS)
    N, E = (sum(s[k] for s in shots) / len(shots) for k in ("N", "E"))
    d = max((math.dist((a["N"], a["E"]), (b["N"], b["E"])) for a, b in combinations(shots, 2)), default=0.0)
    if len(shots) < times:
        why.append(f"รับสัญญาณ {len(shots)} ครั้ง ต้อง {times} ครั้ง" + (" (Post-Processing)" if post else ""))
    if d > POSITION + 1e-9:
        why.append(f"แต่ละครั้งต่างกันถึง {d * 100:.1f} ซม. เกิน {POSITION * 100:g} ซม.")
    if max(s["pdop"] for s in shots) > PDOP:
        why.append(f"PDOP เกิน {PDOP:g}")
    if max(s["rms"] for s in shots) > RMS_CM:
        why.append(f"RMS เกิน {RMS_CM:g} ซม.")
    if not all(s["fixed"] for s in shots):
        why.append("มีผลที่ไม่ใช่ Fixed")
    if min(s["sec"] for s in shots) < secs:
        why.append(f"รับสัญญาณไม่ถึง {secs // 60} นาที (Post-Processing)" if post else f"รับสัญญาณไม่ถึง {secs} วินาที")
    return {"name": name, "N": N, "E": E, "times": len(shots), "d": d, "why": why, "passes": not why, "named": good_name(name)}


def check_pair(a, b, measured, ck, allowed_short=False) -> dict:
    """RTK ข้อ ๙, form ร.ว.๘๐ ข: the pair's distance from its coordinates against the one measured on the ground."""
    grid = math.dist(a, b)
    ground = grid / ck
    allow = ground / PAIR_RATIO
    diff = abs(measured - ground)
    why = []
    if diff > allow + 1e-9:
        why.append(f"ระยะต่างกัน {diff:.3f} ม. เกิน 1 : 3,000")
    if ground < PAIR_LEAST:
        why.append("คู่หมุดห่างไม่ถึง 50 ม.")
    elif ground < PAIR_MIN and not allowed_short:
        why.append("คู่หมุดห่างไม่ถึง 100 ม. ต้องได้รับอนุญาตจากหัวหน้าฝ่ายรังวัด")
    return {"grid": grid, "ground": ground, "measured": measured, "diff": diff, "allow": allow, "why": why, "passes": not why}


def azimuth(a, b) -> float:
    """Grid azimuth of (N, E) → (N, E), degrees."""
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def tie(station, back, angle, ground, ck) -> dict:
    """Form ร.ว.๒๕ ง: a point by the clockwise angle from the backsight and the ground distance."""
    az = (azimuth(station, back) + angle) % 360
    s = ground * ck
    dN, dE = s * math.cos(math.radians(az)), s * math.sin(math.radians(az))
    return {"az": az, "grid": s, "dN": dN, "dE": dE, "N": station[0] + dN, "E": station[1] + dE,
            "base": math.dist(station, back) / ck}


def tie_faults(ground: float, base: float) -> list:
    """RTK ข้อ ๑๐: what is wrong with the length of a tie, or of the leg to a floating peg."""
    out = []
    if ground > TIE_MAX:
        out.append(f"ระยะโยงยึดเกิน {TIE_MAX:g} ม.")
    if ground > base:
        out.append("ระยะโยงยึดยาวกว่าเส้นฐาน")
    return out


def peg_allowance(D: float = 0.0) -> float:
    """RTK ภาคผนวก ค ข้อ ๓: ±[4 cm + D × 100 / 10,000 cm] of a boundary peg, in metres. D = 0 for a peg occupied by the
    receiver; else the metres measured from the RTK peg to it (D1), through every leg of a detail traverse (D2)."""
    return POSITION + D / 10000.0


def check_old(new, old, D_new: float, D_old: float = 0.0) -> dict:
    """RTK ข้อ ๑๔: within the allowance the old coordinates stay. Of the two surveys' allowances the larger holds
    (เอกสารซักซ้อมความเข้าใจ, หน้า 3)."""
    d, allow = math.dist(new, old), max(peg_allowance(D_new), peg_allowance(D_old))
    return {"d": d, "allow": allow, "passes": d <= allow + 1e-9}


def check_line(length: float, pegs: int) -> list:
    """2542 ข้อ ๔: what is wrong with a detail traverse of this length and number of pegs."""
    out = []
    if length > LINE_MAX:
        out.append(f"เส้นโครงงานยาว {length:,.0f} ม. เกิน 2 กม.")
    if pegs > LINE_PEGS:
        out.append(f"มี {pegs} หมุด เกิน 20 หมุด")
    return out


def side_allowance(D: float) -> float:
    """2542 and 2566, the tables at the end: the allowance (m) of a measured side of ``D`` metres."""
    return (0.00095 * math.sqrt(D / 40) + 0.00035 * (D / 40) + 0.0005) * 40


def area_allowance(m2: float) -> float:
    """2566, the table at the end: the allowance (m²) of an area, from the equal triangle's side."""
    A = m2 / 4                                                          # ตารางวา, the units of the formula
    D = 3.03934 * math.sqrt(A)
    return (0.10825 * (D + side_allowance(D)) ** 2 - A) * 4


def check_deed(m2: float, deed_m2: float) -> dict:
    """2566 ข้อ ๑๓.๒: the area on the ground against the deed's; within the allowance the deed's area is right."""
    allow = area_allowance(m2)
    return {"diff": m2 - deed_m2, "allow": allow, "passes": abs(m2 - deed_m2) <= allow + 1e-9}


def divide(whole_m2: float, parts) -> dict:
    """2566 ข้อ ๑๓.๓: the parcels of a division, (name, m² as computed), in tenths of a ตารางวา whose sum is the whole's.
    Where the rounded figures do not add up, a tenth at a time goes to the parcel it moves least; none may leave its
    computed area by more than the allowance."""
    if any(a <= 0 for _n, a in parts):
        raise ValueError("เนื้อที่แปลงแยกต้องมากกว่า 0")
    calc = [a * 2.5 for _n, a in parts]                                 # tenths of a ตารางวา
    used, whole = [math.floor(c + .5 + 1e-7) for c in calc], math.floor(whole_m2 * 2.5 + .5 + 1e-7)
    gap = whole - sum(used)
    limits = [area_allowance(a) * 2.5 for _n, a in parts]
    fits = abs(whole - sum(calc)) <= sum(limits)
    if fits:
        step = 1 if gap > 0 else -1
        for _k in range(abs(gap)):
            i = max(range(len(used)), key=lambda i: (calc[i] - used[i]) * step / limits[i])
            used[i] += step
    rows = [(n, a, u * .4, abs(u - c) <= lim + 1e-6) for (n, a), u, c, lim in zip(parts, used, calc, limits)]
    return {"rows": rows, "whole": whole * .4, "sum": sum(used) * .4, "gap": gap, "passes": fits and all(r[3] for r in rows)}


def official_area(m2: float) -> str:
    """ไร่–งาน–ตารางวา to one decimal, five rounded up (2566 ข้อ ๑๓.๑)."""
    w = Decimal(repr(round(m2 / 4, 6))).quantize(Decimal("0.1"), ROUND_HALF_UP)
    rai, w = divmod(w, 400)
    ngan, w = divmod(w, 100)
    return f"{int(rai):,} ไร่ {int(ngan)} งาน {w} ตารางวา"


def area(pts, ck) -> dict:
    """Form ร.ว.๒๕ จ: pts [(name, N, E), …] round the parcel; the rows, the grid area and the area on the ground."""
    if len(pts) < 3:
        raise ValueError("ต้องมีหลักเขตอย่างน้อย 3 หลัก")
    rows, total = [], 0.0
    E0 = pts[0][2]                                                      # taken off in the sum: no digits lost
    for (n1, N1, E1), (n2, N2, E2) in zip(pts, pts[1:] + pts[:1]):
        dN = N2 - N1
        rows.append((n2, dN, N2, E2, E1 + E2, dN * (E1 + E2), math.dist((N1, E1), (N2, E2)) / ck))
        total += dN * (E1 + E2 - 2 * E0)
    grid = abs(total) / 2
    if grid < 0.01:
        raise ValueError("เนื้อที่เป็นศูนย์ — ตรวจพิกัดหลักเขต")
    return {"rows": rows, "double": abs(total), "grid": grid, "ground": grid / ck ** 2, "text": official_area(grid / ck ** 2)}


#: for the standards page: (regulation, its rules, where to read it)
RULES = (
    (RTK + " (ใช้ตั้งแต่ ๑ ต.ค. ๒๕๖๒ · ยกเลิกฉบับ พ.ศ. ๒๕๕๘)",
     ("ข้อ ๗ ก่อนรังวัด ตรวจเครื่องรับที่หมุดตรวจสอบ RTK Network ต่างกันในทางราบไม่เกิน ±๔ ซม. · ข้อ ๒๐ ตรวจมาตรฐานเครื่องรับอย่างน้อย ๒ ปีต่อครั้ง",
      "ข้อ ๘ รับสัญญาณที่หมุดดาวเทียมแล้วโยงยึดหลักเขต หรือรับสัญญาณโดยตรงที่หลักเขตที่ดิน (ถ่ายภาพหลักเขตละอย่างน้อย ๑ ภาพ)",
      "ภาคผนวก ข (แก้ไขโดยฉบับที่ ๒ ข้อ ๖) ทุก ๑ วินาที ไม่น้อยกว่า ๖๐ วินาที ต่อเนื่อง ๓ ครั้ง ตั้งเครื่องบนขากล้องตรงศูนย์หมุด "
      "ปิดแล้วเปิดเครื่องใหม่ก่อนทุกครั้ง ต่างกันไม่เกิน ±๔ ซม. ใช้ค่าเฉลี่ย · ตั้งขากล้องไม่ได้: ใช้โพลแบบขาตั้งคู่ (Bipod) "
      "เมื่อหัวหน้าฝ่ายรังวัดอนุญาต พร้อมเหตุผลในหลักฐานการรังวัด "
      "· PDOP ไม่เกิน ๕.๐ · RMS ทางราบไม่เกิน ๓.๐ ซม. · ผล Fixed",
      "ภาคผนวก ข (แก้ไขโดยฉบับที่ ๒ ข้อ ๖) ไม่มีสัญญาณสื่อสาร: แจ้งผู้ดูแลสถานีควบคุมก่อน ประมวลผลภายหลัง (Post-Processing) "
      "ทุก ๑ วินาที ไม่น้อยกว่า ๒๐ นาที ต่อเนื่อง ๒ ครั้ง ต่างกันไม่เกิน ±๔ ซม. ใช้ค่าเฉลี่ย",
      "ข้อ ๙ (๕)(๖) (แก้ไขโดยฉบับที่ ๒ ข้อ ๓) หมุดดาวเทียม RTK Network ใช้แบบตามภาคผนวก จ. (คอนกรีต Ø ๘๐ มม. ยาว ๕๐๐ มม. · "
      "ทองเหลือง · โลหะ) ชื่อหมุด V W X + รหัสจังหวัด + เลข ๕ หลัก (เช่น ชลบุรี V0800001) เต็มแล้วใช้ ๖ หลัก (V08000001)",
      "ข้อ ๙ หมุดไม่น้อยกว่า ๒ หมุด ห่างกันไม่น้อยกว่า ๑๐๐ ม. (ขออนุญาตได้ ไม่น้อยกว่า ๕๐ ม.) ระยะที่วัดกับระยะจากพิกัดต่างกันไม่เกิน ๑ : ๓,๐๐๐",
      "ข้อ ๑๐ (แก้ไขโดยฉบับที่ ๒ ข้อ ๔) ระยะโยงยึดหลักเขตไม่เกินความยาวเส้นฐานของหมุดหลักฐาน และไม่เกิน ๒๐๐ ม. "
      "รังวัดข้ามแนวเส้นฐานของหมุดดาวเทียมหรือหมุดลอยได้",
      "ข้อ ๑๕ (แก้ไขโดยฉบับที่ ๒ ข้อ ๕) ข้างเคียงรับรองเขตไม่ครบ: ทำตามกฎกระทรวงการติดต่อผู้มีสิทธิในที่ดินข้างเคียงฯ "
      "พ.ศ. ๒๕๖๕ และระเบียบกรมที่ดินว่าด้วยการติดต่อหรือการแจ้งผู้มีสิทธิในที่ดินข้างเคียงฯ",
      "ภาคผนวก ค พิกัดเดิมกับใหม่ของหลักเขต: รับสัญญาณโดยตรง ±๔ ซม. · โยงยึด ±[๔ ซม. + D × ๑๐๐ / ๑๐,๐๐๐] "
      "โดย D คือระยะ (ม.) จากหมุดดาวเทียมถึงหลักเขตรวมทุกช่วง · งานเดิมกับงานใหม่เกณฑ์ต่างกันให้ใช้ค่าที่มากกว่า · "
      "ไม่เกินเกณฑ์ให้ใช้พิกัดเดิม (ข้อ ๑๔)",
      "ข้อ ๒๒ สำนักงานช่างรังวัดเอกชนต้องถือปฏิบัติตามระเบียบนี้"),
     "หน้า ๑–๑๒ และเอกสารซักซ้อมความเข้าใจ · ฉบับที่ ๒ พ.ศ. ๒๕๖๖ ราชกิจจานุเบกษา เล่ม ๑๔๐ ตอนพิเศษ ๒๔๗ ง "
     "(๓ ต.ค. ๒๕๖๖) หน้า ๑–๔ — ใช้ร่วมกันแบบปรับปรุง (ฉบับที่ ๒ แก้เฉพาะข้อ ๙ (๕)(๖), ๑๐, ๑๕ และภาคผนวก ข ข้อ ๒ (๕)(๖) "
     "เพิ่มภาคผนวก จ.)"),
    (DETAIL,
     ("ข้อ ๔ เส้นโครงงานเก็บรายละเอียดออกและเข้าบรรจบหมุด ยาวไม่เกิน ๒ กม. ไม่เกิน ๒๐ หมุด",
      "ข้อ ๑๐–๑๑ มุมคลาดเคลื่อนไม่เกิน ๔๕″√N (N = จำนวนหมุดที่ตั้งกล้อง) · ความละเอียดถูกต้องไม่ต่ำกว่า ๑ : ๓,๐๐๐",
      "ข้อ ๒๗ วัดมุมหน้าซ้ายและหน้าขวา ต่างกันไม่เกิน ๑ ลิปดา · วัดระยะราบสองครั้งแล้วเฉลี่ย",
      "ข้อ ๒๙ เนื้อที่จริง = เนื้อที่ในระบบพิกัดฉาก ยู ที เอ็ม ÷ (K² × C²)"), "หน้า ๒–๗"),
    (DEED,
     ("เกณฑ์ระยะรอบแปลง e = {๐.๐๐๐๙๕√(D/๔๐) + ๐.๐๐๐๓๕(D/๔๐) + ๐.๐๐๐๕} × ๔๐ ม. (D = ระยะที่วัดได้ เป็นเมตร)",
      "เกณฑ์เนื้อที่ = ๐.๑๐๘๒๕ (D + e)² − A ตารางวา โดย D = ๓.๐๓๙๓๔√A",
      "ข้อ ๑๓ ใช้เนื้อที่ทศนิยม ๑ ตำแหน่งของตารางวา (๕ ปัดขึ้น) · ต่างจากเนื้อที่เดิมไม่เกินเกณฑ์ ให้ถือว่าเนื้อที่เดิมถูกต้อง",
      "ข้อ ๑๓.๓ ผลรวมเนื้อที่แปลงแยกและแปลงคงเหลือต้องเท่ากับแปลงรวม ปัดทศนิยมได้ตามจำเป็นแต่ต้องไม่เกินเกณฑ์",
      "ข้อ ๑๕.๖ เขียนระยะเป็นเมตร ทศนิยม ๓ ตำแหน่ง ส่วนระยะรอบแปลงใช้ระยะที่วัดได้โดยตรง ทศนิยม ๒ ตำแหน่ง",
      "ข้อ ๒๕–๒๖ ระยะใหม่ต่างจากระยะเดิมไม่เกินเกณฑ์ ให้ถือระยะเดิม · เกินเกณฑ์ให้รังวัดตรวจสอบใหม่"), "หน้า ๓–๖ และบัญชีท้ายระเบียบ"),
    ("ระเบียบกรมที่ดินว่าด้วยการสร้างและการใช้ระวางแผนที่ พ.ศ. ๒๕๔๗",
     ("๑ : ๔,๐๐๐ แปลงส่วนมาก ๑๖ ไร่ขึ้นไป · ๑ : ๒,๐๐๐ แปลง ๔–๑๖ ไร่ · ๑ : ๑,๐๐๐ แปลง ๑–๔ ไร่ · ๑ : ๕๐๐ แปลง ๑ ไร่ลงมา",
      "ระวาง ๑ : ๔,๐๐๐ แบ่งเป็น ๔ แผ่น (๑ : ๒,๐๐๐) ๑๖ แผ่น (๑ : ๑,๐๐๐) หรือ ๖๔ แผ่น (๑ : ๕๐๐) นับจากซ้ายไปขวา บนลงล่าง "
      "เขียนเช่น 5638 II 2606-5 (๑ : ๑,๐๐๐)"), "ข้อ ๒๐ และภาคผนวก ข รูปที่ ๓"),
    ("ระเบียบกรมที่ดินว่าด้วยการทำแผนที่ภาพถ่ายทางอากาศด้วยอากาศยานไร้คนขับ (UAV) พ.ศ. ๒๕๖๔",
     ("แผนที่ ๑ : ๕๐๐ · GSD ไม่เกิน ๗ ซม. · ส่วนซ้อนไม่น้อยกว่า ๘๐ % · ส่วนเกยไม่น้อยกว่า ๗๐ %",
      "จุดควบคุม ๓ จุดต่อเที่ยวบิน ห่างไม่เกิน ๒ กม. ถ้าอากาศยานมีคุณสมบัติครบตามข้อ ๘ มิฉะนั้น ๕ จุด ห่างไม่เกิน ๕๐๐ ม. "
      "· จุดตรวจสอบอย่างน้อย ๔ จุด",
      "ข้อ ๑๔–๑๕ ที่จุดตรวจสอบ RMSE ทางราบไม่เกิน ๑.๔๑๔ เท่าของ GSD · ทางดิ่งไม่เกิน ๒๐ ซม."), "ข้อ ๖–๑๕"),
)


def check_uav_plan(gsd_cm: float, overlap: float, sidelap: float) -> list:
    """UAV 2564 ข้อ ๖: what in a flight plan falls outside it."""
    out = []
    if gsd_cm > 7:
        out.append(f"GSD {gsd_cm:.1f} ซม. เกิน 7 ซม.")
    if overlap < 80:
        out.append(f"ส่วนซ้อน {overlap:g} % ไม่ถึง 80 %")
    if sidelap < 70:
        out.append(f"ส่วนเกย {sidelap:g} % ไม่ถึง 70 %")
    return out


def example() -> dict:
    """The worked forms of the regulation (pages 22–27) without the people in them; the three occupations of each peg are
    made up round its printed position."""
    pegs = (("V2410958", 1536888.854, 667264.690, 3.4), ("V2410959", 1537008.350, 667270.642, 1.7),
            ("V2410960", 1537073.125, 667176.287, 1.8), ("V2410961", 1536958.045, 667210.404, 3.5))
    shots = [(n, f"{N + a:.3f}", f"{E + b:.3f}", p, 0.7, "ใช่", 60) for n, N, E, p in pegs for a, b in ((.004, -.003), (-.006, .005), (.002, -.002))]
    return {"H": 1.805, "zone": 47, "shots": shots, "pairs": [("V2410958", "V2410959", 119.670), ("V2410960", "V2410961", 120.068)],
            "ties": [("V2410959", "V2410958", "4708", "4 27 47", 55.963, "", "", ""), ("V2410959", "V2410958", "3934", "6 44 58", 38.463, "", "", ""),
                     ("V2410959", "V2410958", "4805", "41 02 39", 51.513, "", "", ""), ("V2410961", "V2410960", "0114", "117 02 30", 24.049, "", "", "")],
            "ring": [("4805", "", "", 17.62), ("0114", "", "", 29.48), ("4708", "", "", 17.60), ("3934", "", "", 29.31)]}

# ---- every law and regulation on the Department of Lands' mapping page (owner 2 Jan «รวบรวมข้อมูล ใส่เข้าไปในโปรแกรม»)
#: the rule the owner set (26 Dec, again 2 Jan): the newer one is used; where it repeals the older one in full, the
#: newer one only; where it amends it (or repeals nothing), both — the newer clauses over the older
DOL_MAP_PAGE = "https://www.dol.go.th/map/page-1766047446/"
_B = "https://www.dol.go.th/media/813280638332440576/migration/2025/10/"
#: (kind, title, status, what the program takes from it / why, link)
DOL_CATALOG = (
    ("พระราชบัญญัติ", "พระราชบัญญัติให้ใช้ประมวลกฎหมายที่ดิน พ.ศ. ๒๔๙๗", "ใช้บังคับ",
     "มาตรา ๖๑ ๖๙ ๖๙ ทวิ ๗๙ (ฐานอำนาจของระเบียบการรังวัด)", _B + "uE6v3br0zcC52spwRfKYSkT1.pdf"),
    ("พระราชบัญญัติ", "พระราชบัญญัติแก้ไขเพิ่มเติมประมวลกฎหมายที่ดิน (ฉบับที่ ๑๑) พ.ศ. ๒๕๕๑", "ใช้บังคับ (แก้ไขบางมาตรา)",
     "ใช้ร่วมกับประมวลกฎหมายที่ดิน", _B + "CrBpQMNVFDhT3jaAdWXHwGUZ.pdf"),
    ("พระราชบัญญัติ", "พระราชบัญญัติข้อมูลข่าวสารของราชการ พ.ศ. ๒๕๔๐", "ใช้บังคับ", "ไม่เกี่ยวกับการคำนวณ",
     _B + "gu23ZoMHi7rthvKVnWbDX1ze.pdf"),
    ("กฎกระทรวง", "กฎกระทรวง ฉบับที่ ๕๙ (พ.ศ. ๒๕๖๖) ออกตามความในพระราชบัญญัติให้ใช้ประมวลกฎหมายที่ดิน พ.ศ. ๒๔๙๗",
     "ใช้บังคับ", "ยังไม่ได้อ่านเนื้อความ", _B + "ECXuJs0QhGH1piWxePRL7Mrw.pdf"),
    ("กฎกระทรวง", "กฎกระทรวงแบ่งส่วนราชการกรมที่ดิน กระทรวงมหาดไทย พ.ศ. ๒๕๕๗", "ใช้บังคับ",
     "ฐานอำนาจของระเบียบกรมที่ดิน", _B + "8zXreMy4GNR3xQEW91UbcqZA.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการติดต่อหรือการแจ้งผู้มีสิทธิในที่ดินข้างเคียงให้มาลงชื่อรับรองแนวเขตหรือคัดค้านการรังวัด "
     "พ.ศ. ๒๕๒๑", "ใช้บังคับ", "ระเบียบ RTK ๒๕๖๒ ข้อ ๑๕ อ้างถึง — การแจ้งเจ้าของที่ดินข้างเคียง",
     _B + "xR1HXLi7uKy8goQP6V9zGkqw.PDF"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการแจ้งเจ้าของที่ดินข้างเคียงกรณีรังวัดแบ่งแยกที่ดินที่มีการรังวัดใหม่แล้ว พ.ศ. ๒๕๒๗",
     "ใช้บังคับ", "ระเบียบ RTK ๒๕๖๒ ข้อ ๑๖ อ้างถึง", _B + "9uiKe6czrXSmntoTFC8pbBVJ.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการปรับปรุงระวางแผนที่จากระบบเดิมเป็นระบบพิกัดฉาก ยู ที เอ็ม พ.ศ. ๒๕๓๑", "ใช้บังคับ",
     "ยังไม่ได้อ่านเนื้อความ", _B + "LNiyWZz738XVtHoqMYAh1U6Q.pdf"),
    ("ระเบียบกรมที่ดิน", DETAIL, "ใช้บังคับ", "เส้นโครงงานเก็บรายละเอียด มุม ระยะ เนื้อที่ (แท็บรังวัดที่ดิน)",
     _B + "LPtZA58zv3YcMyfdVKpmnJNS.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการสร้างและการใช้ระวางแผนที่ พ.ศ. ๒๕๔๗ (และคำอธิบาย)", "ใช้บังคับ",
     "มาตราส่วนระวางและการแบ่งแผ่น", _B + "Fzt1eM84b7JRDcZEwNmQXK5P.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการรังวัดหมุดหลักฐานแผนที่โดยระบบดาวเทียม พ.ศ. ๒๕๕๓", "ใช้บังคับ",
     "ระเบียบ RTK ๒๕๖๒ ข้อ ๙ (๖) อ้างถึง — การตั้งชื่อหมุด (แท็บหมุดดาวเทียม)", _B + "U5P1Fm3E7bC9SxMtXiAhHvge.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการรังวัดโดยระบบโครงข่ายการรังวัดด้วยดาวเทียมแบบจลน์ (RTK Network) ในงานรังวัดเฉพาะราย "
     "พ.ศ. ๒๕๕๘", "ยกเลิกแล้ว", "ยกเลิกโดยระเบียบ RTK GNSS Network พ.ศ. ๒๕๖๒ ข้อ ๓ — ไม่ใช้",
     _B + "pJ6t0ZGHqBDfkjFgR2yAbvS4.pdf"),
    ("ระเบียบกรมที่ดิน", RTK, "ใช้บังคับ (มีฉบับแก้ไข)",
     "ใช้ทั้งฉบับ ร่วมกับฉบับที่ ๒ พ.ศ. ๒๕๖๖ (ฉบับแก้ไขไม่ยกเลิกทั้งฉบับ) · เอกสารซักซ้อมความเข้าใจ",
     _B + "0ZJTSoFVGseP1KyHQEUvX8RC.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการรังวัดทำแผนที่โดยวิธีแผนที่ชั้นหนึ่งด้วยระบบ RTK GNSS Network (ฉบับที่ ๒) พ.ศ. ๒๕๖๖",
     "ใช้บังคับ (แก้ไขฉบับ ๒๕๖๒)", "อ่านจากราชกิจจานุเบกษา เล่ม ๑๔๐ ตอนพิเศษ ๒๔๗ ง (๓ ต.ค. ๒๕๖๖) ครบ ๔ หน้า — "
     "ใช้ในโปรแกรมแล้ว: ประมวลผลภายหลัง ๒๐ นาที × ๒ ครั้ง · ชื่อหมุด V W X เลข ๕ หรือ ๖ หลัก · ระยะโยงยึด · ตั้งขากล้อง/ขาตั้งคู่ "
     "(ลิงก์บนเว็บกรมที่ดินเปิดได้ไฟล์ฉบับ ๒๕๖๒)", "https://ratchakitcha.soc.go.th/documents/8339.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการทำแผนที่ภาพถ่ายทางอากาศด้วยอากาศยานไร้คนขับ (UAV) พ.ศ. ๒๕๖๔", "ใช้บังคับ",
     "GSD ส่วนซ้อน ส่วนเกย จุดควบคุม (แท็บโดรน)", _B + "PquQGjZh7v4RfiB893TEtms1.pdf"),
    ("ระเบียบกรมที่ดิน", DEED, "ใช้บังคับ",
     "ยกเลิกระเบียบ พ.ศ. ๒๕๒๗ และฉบับแก้ไข (๒๕๓๐ ๒๕๓๔ ๒๕๓๔ ๒๕๔๔) ทั้งหมด (ข้อ ๓) — ใช้ฉบับนี้ฉบับเดียว: เกณฑ์ระยะ "
     "เนื้อที่ ข้อ ๑๓ และรายการแบ่งแยกข้อ ๑๙ (ปุ่มแบ่งแปลง)", _B + "0CPfEMygZHSWTBD7qudJz4FX.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการตรวจสอบที่ดินที่ขอออกโฉนดที่ดินหรือหนังสือรับรองการทำประโยชน์ตามแบบแจ้งการครอบครองที่ดิน "
     "(ส.ค. ๑) พ.ศ. ๒๕๖๖", "ใช้บังคับ", "ยังไม่ได้อ่านเนื้อความ", _B + "eutiBbwUzV0aAmLs1yHf9Grq.pdf"),
    ("ระเบียบกรมที่ดิน", "ว่าด้วยการตรวจสอบที่ดินเพื่อออกโฉนดที่ดินหรือหนังสือรับรองการทำประโยชน์กรณีเป็นที่ดินที่มีอาณาเขต"
     "ติดต่อคาบเกี่ยวหรืออยู่ในเขตที่ดินของรัฐด้วยวิธีอื่น พ.ศ. ๒๕๖๖", "ใช้บังคับ", "ยังไม่ได้อ่านเนื้อความ",
     _B + "0DaBhpwc7UmxVCGFJNAgK328.pdf"),
    ("ระเบียบกองเทคโนโลยีทำแผนที่", "ว่าด้วยการปฏิบัติงานรังวัดหมุดหลักฐานแผนที่ และปริมาณงานขั้นต่ำ พ.ศ. ๒๕๔๗", "ใช้บังคับ",
     "ยังไม่ได้อ่านเนื้อความ", _B + "JQf0DviT5jtgr8WshowAZ7UC.pdf"),
)
DOL_CATALOG_NOTE = ("รวบรวมจากหน้า «พรบ/กฎ/ระเบียบ/ประกาศ» ของกองเทคโนโลยีทำแผนที่ กรมที่ดิน เมื่อ ๒ ม.ค. ๒๕๗๐ · สถานะ «ยกเลิกแล้ว» "
                    "อ่านจากข้อยกเลิกของฉบับใหม่ · «ใช้บังคับ» คือยังไม่พบฉบับที่ยกเลิก · หลักการ: ฉบับใหม่ยกเลิกฉบับเดิม → "
                    "ใช้ฉบับใหม่เท่านั้น · ฉบับใหม่แก้ไขบางส่วน → ใช้ทั้ง ๒ ฉบับ ข้อความฉบับใหม่แทนข้อความเดิม")


def in_force() -> list:
    """The titles of DOL_CATALOG still in force (none repealed)."""
    return [t for _k, t, st, _n, _u in DOL_CATALOG if not st.startswith("ยกเลิก")]
