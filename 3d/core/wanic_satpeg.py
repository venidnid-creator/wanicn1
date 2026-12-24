# SPDX-License-Identifier: GPL-3.0-or-later
"""หมุดดาวเทียม — the Department of Lands' rules for control pegs fixed by satellite: ระเบียบกรมที่ดินว่าด้วยการรังวัด
หมุดหลักฐานแผนที่โดยระบบดาวเทียม พ.ศ. ๒๕๕๓ (the owner's file of 24 Dec, 44 pages). Annex ข the codes of the pegs,
annex ค how far apart they stand, annex ง the limits of each method. Pegs of the RTK GNSS Network now follow the
regulation of 2562 as well (:mod:`core.wanic_landsurvey`). The worked forms ร.ว.๗๕ ก and ๗๘ ก are the tests."""
from __future__ import annotations

import math
import re

from core.wanic_survey_std import PEG_WORK

LAW = "ระเบียบกรมที่ดินว่าด้วยการรังวัดหมุดหลักฐานแผนที่โดยระบบดาวเทียม พ.ศ. ๒๕๕๓"
KM_MAX = 10.0                              # the longest baseline the tables give a time for
CLOSURE = 100000.0                         # ภาคผนวก ง ๑ ข้อ ๒.๙.๒
PAIR_RATIO, PAIR_SEC = 5000.0, 30.0        # ๒.๒ and ๓.๒ ข้อ ๓.๒
AZIMUTH_SEC = 20.0                         # ๔ ข้อ ๓.๓

#: annex ง. mm: the receiver's error, mm + 1 ppm of the baseline. rate: the longest seconds between records.
METHODS = {
    "static": {"name": "สถิต (Static)", "freq": 2, "mm": 5, "rate": 15, "minutes": 60, "ctrl_h": 3, "ctrl_v": 4, "times": 2,
               "lines": 3, "gdop": 8, "sd": .03, "res_h": .10, "res_v": .10, "page": "หน้า ๑๙–๒๐"},
    "rapid_net": {"name": "สถิตอย่างเร็ว — สถานีโครงข่าย", "freq": 1, "mm": 5, "rate": 1, "minutes": None, "ctrl_h": 3, "lines": 3,
                  "gdop": 8, "sd": .05, "res_h": .10, "res_v": .15, "page": "หน้า ๒๐–๒๑"},
    "rapid_one": {"name": "สถิตอย่างเร็ว — สถานีฐานเดี่ยว", "freq": 2, "mm": 10, "rate": 1, "minutes": 20, "fixed": True, "page": "หน้า ๒๒"},
    "rtk_net": {"name": "RTK — สถานีโครงข่าย", "freq": 2, "mm": 10, "rate": 1, "minutes": 3, "fixed": True,
                "page": "หน้า ๒๓ (หมุด RTK Network ใช้เกณฑ์ พ.ศ. ๒๕๖๒ ในแท็บ «รังวัดที่ดิน» ด้วย)"},
    "rtk_one": {"name": "RTK — สถานีฐานเดี่ยว", "freq": 2, "mm": 10, "rate": 1, "minutes": 3, "fixed": True, "page": "หน้า ๒๔"},
    "azimuth": {"name": "รับสัญญาณเพื่อหาภาคของทิศ", "freq": 2, "mm": 5, "rate": 15, "minutes": 40, "times": 2, "gap": 60, "gdop": 8,
                "sd": .03, "page": "หน้า ๒๕"},
}

#: annex ค: (name, pegs in the group, least metres between them)
SPACING = {
    "static": ("Static — คู่หมุดที่ใช้หาอาซิมุท", 3, 400.0),
    "rapid": ("Rapid Static — สถานีฐาน หรือเส้นโครงงานหมุดหลักฐานแผนที่", 3, 200.0),
    "detail": ("Rapid Static — สร้างระวาง เก็บรายละเอียด หรือเส้นโครงงานย่อย", 3, 100.0),
    "rtk": ("RTK", 3, 200.0),
}

#: ๒.๒ ข้อ ๒.๕ and ๓.๒ ข้อ ๒.๔: the base station against another peg, metres
BASE_LIMIT = {"witness": .05, "static": .10, "rapid": .12, "rtk": .15}
KIND_TH = {"witness": "หมุดพยาน", "static": "Static", "rapid": "Rapid Static", "rtk": "RTK"}

PROVINCES = dict(enumerate((
    "กระบี่ กาญจนบุรี กาฬสินธุ์ กำแพงเพชร ขอนแก่น จันทบุรี ฉะเชิงเทรา ชลบุรี ชัยภูมิ ชัยนาท ชุมพร เชียงราย เชียงใหม่ ตรัง ตราด ตาก ธนบุรี "
    "นครนายก นครปฐม นครพนม นครราชสีมา นครศรีธรรมราช นครสวรรค์ นนทบุรี นราธิวาส น่าน บุรีรัมย์ ปทุมธานี ปัตตานี ประจวบคีรีขันธ์ ปราจีนบุรี "
    "พังงา พัทลุง พระนคร พระนครศรีอยุธยา พิษณุโลก พิจิตร เพชรบุรี เพชรบูรณ์ แพร่ ภูเก็ต มหาสารคาม แม่ฮ่องสอน ยะลา ระนอง ระยอง ราชบุรี "
    "ร้อยเอ็ด ลพบุรี เลย ลำปาง ลำพูน ศรีสะเกษ สกลนคร สตูล สมุทรปราการ สมุทรสงคราม สมุทรสาคร สระบุรี สุพรรณบุรี สุราษฎร์ธานี สุรินทร์ "
    "สุโขทัย สงขลา สิงห์บุรี หนองคาย อ่างทอง อุดรธานี อุตรดิตถ์ อุบลราชธานี อุทัยธานี มีนบุรี ธัญบุรี ยโสธร พะเยา").split(), 1))
PROVINCES.update({77: "สระแก้ว", 78: "หนองบัวลำภู", 79: "อำนาจเจริญ"})        # there is no 76, nor บึงกาฬ (2554)

_CODES = (
    (r"D00091", "static", "หมุดร่วมกับโครงข่ายสามเหลี่ยมกรมแผนที่ทหาร หมายเลข 91"),
    (r"D01\d{3}", "static", "หมุดร่วมกับโครงข่ายสามเหลี่ยมกรมแผนที่ทหาร"),
    (r"D02\d{3}", "static", "หมุดร่วมกับวงรอบชั้นที่หนึ่งกรมแผนที่ทหาร"),
    (r"D0[34]\d{3}", "static", "หมุดร่วมกับหน่วยงานอื่น"),
    (r"D05\d{3}", "static", "หมุดควบคุมหลัก (Major Control)"),
    (r"D[1-4]\d{4}", "static", "หมุดดาวเทียม Static"),
    (r"D[5-9]\d{4}", "rapid", "หมุดดาวเทียม Rapid Static จากสถานีโครงข่าย"),
    (r"[TU](\d\d)\d{5}", "rapid", "หมุดดาวเทียม Rapid Static จากสถานีฐานเดี่ยว"),
    (r"[VWX](\d\d)\d{5}", "rtk", "หมุดดาวเทียม RTK จากสถานีโครงข่าย"),
    (r"[A-CE-HK-NP-SYZ](\d\d)\d{4}", "rtk", "หมุดดาวเทียม RTK จากสถานีฐานเดี่ยว"),
    (r"2\d{5}", "static", "หมุดหลักฐานแผนที่ดาวเทียมชนิดมั่นคงถาวร"),
    (r"CHK(\d\d)\d{3}", "rtk", "หมุดตรวจสอบ RTK Network (ระเบียบ พ.ศ. ๒๕๖๒)"),
)


def decode(name: str) -> dict | None:
    """Annex ข: what a peg's code says — kind, words, province — or None for a code the regulation does not have."""
    code, slash, witness = name.strip().upper().partition("/")
    for pattern, kind, text in _CODES:
        m = re.fullmatch(pattern, code)
        if m:
            province = PROVINCES.get(int(m[1])) if m.groups() else ""
            if province is None or slash and (kind != "static" or not re.fullmatch(r"\d", witness)):
                return None
            return {"kind": "witness" if slash else kind, "text": ("หมุดพยานของ " if slash else "") + text, "province": province}
    return None


def least_minutes(method: str, km: float, freq: int) -> float | None:
    """The least time on the peg. None: the table has no time for a baseline of this length."""
    if method.startswith("rapid") and km > KM_MAX:
        return None
    if method == "rapid_net":
        return (20 if km <= 5 else 30) if freq == 1 else (10 if km <= 5 else 20)
    return METHODS[method]["minutes"]


def receiver_error(method: str, km: float) -> float:
    """The error allowed to the receiver, metres."""
    return METHODS[method]["mm"] / 1000 + km / 1000


#: value: (label, unit, «at least» or «at most»)
FIELDS = {
    "freq": ("เครื่องรับ (ความถี่)", "ความถี่", ">"), "sats": ("จำนวนดาวเทียม", "ดวง", ">"), "mask": ("มุมกั้นท้องฟ้า", "°", ">"),
    "rate": ("บันทึกข้อมูลทุก", "วินาที", "<"), "minutes": ("เวลารับสัญญาณ", "นาที", ">"), "gdop": ("GDOP", "", "<"),
    "times": ("จำนวนครั้ง/ช่วงเวลา (ต่างเครื่องรับ)", "ครั้ง", ">"), "gap": ("ช่วงเวลาห่างกัน", "นาที", ">"),
    "ctrl_h": ("หมุดควบคุมทางราบ", "หมุด", ">"), "ctrl_v": ("หมุดควบคุมทางดิ่ง", "หมุด", ">"), "lines": ("เส้นฐานต่อหนึ่งหมุด", "เส้น", ">"),
    "sd": ("ส่วนเบี่ยงเบนมาตรฐานเส้นฐาน", "ม.", "<"), "res_h": ("Residual ทางราบ", "ม.", "<"), "res_v": ("Residual ทางดิ่ง", "ม.", "<"),
}


def fields(method: str) -> list:
    """The values this method is judged by."""
    return [k for k in FIELDS if k in ("sats", "mask") or k in METHODS[method]]


def check_session(method: str, km: float, values: dict, fixed: bool = True) -> list:
    """Annex ง: (label, value, limit in words, passes) of every rule of the method."""
    m, out = METHODS[method], []
    for k in fields(method):
        label, unit, way = FIELDS[k]
        limit = {"sats": 5, "mask": 15}.get(k, m.get(k))
        if k == "minutes":
            limit = least_minutes(method, km, int(values["freq"]))
            if limit is None:
                out.append((label, f"{values[k]:g} {unit}", f"ระเบียบไม่ได้กำหนดเวลาสำหรับเส้นฐานเกิน {KM_MAX:g} กม.", False))
                continue
        v = values[k]
        ok = v >= limit - 1e-9 if way == ">" else 0 < v <= limit + 1e-9 or v == 0 and k in ("sd", "res_h", "res_v")
        out.append((label, f"{v:g} {unit}".strip(), f"{'ไม่น้อยกว่า' if way == '>' else 'ไม่เกิน'} {limit:g} {unit}".strip(), ok))
    if m.get("fixed"):
        out.append(("ผลการคำนวณพิกัด", "Fixed" if fixed else "ไม่ใช่ Fixed", "Ambiguity Fixed", fixed))
    return out


def check_base(name: str, known, measured, kind: str = "") -> dict:
    """๒.๒ ข้อ ๒.๕, ๓.๒ ข้อ ๒.๔: the base station checked on another peg of known (N, E); the kind from its code."""
    if not kind:
        d = decode(name)
        if d is None:
            raise ValueError(f"รหัส «{name}» ไม่ตรงตามระเบียบ ให้ระบุชนิดหมุด")
        kind = d["kind"]
    d, limit = math.dist(known, measured), BASE_LIMIT[kind]
    return {"kind": kind, "d": d, "limit": limit, "passes": d <= limit + 1e-9}


def azimuth(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def turn(a, b) -> float:
    """The angle between two directions, degrees, never more than 180."""
    return abs((a - b + 180) % 360 - 180)


def triangle(pegs, ck: float, least: float) -> list:
    """Form ร.ว.๗๕ ก, the three pegs in turn: ``pegs`` = (name, N, E, measured angle or None, measured metres to the next or
    None). The measured values are on the ground; 1:5,000 and 30″ (๒.๒, ๓.๒ ข้อ ๓.๒)."""
    if len(pegs) != 3:
        raise ValueError("ต้องมีหมุด 3 หมุด")
    out = []
    for i, (name, N, E, angle, dist) in enumerate(pegs):
        before, after = pegs[i - 1], pegs[(i + 1) % 3]
        grid = math.dist((N, E), after[1:3])
        if grid == 0:
            raise ValueError(f"หมุด {name} กับ {after[0]} มีพิกัดเดียวกัน")
        az = azimuth((N, E), after[1:3])
        r = {"name": name, "next": after[0], "az": az, "grid": grid, "ground": grid / ck, "angle": turn(azimuth((N, E), before[1:3]), az), "why": []}
        if r["ground"] < least:
            r["why"].append(f"ห่างจาก {after[0]} น้อยกว่า {least:g} ม.")
        if dist is not None:
            r["d_dist"] = dist - r["ground"]
            r["ratio"] = dist / abs(r["d_dist"]) if r["d_dist"] else math.inf
            if r["ratio"] < PAIR_RATIO:
                r["why"].append(f"ระยะคลาดเคลื่อน 1:{r['ratio']:,.0f}")
        if angle is not None:
            r["d_sec"] = (angle - r["angle"]) * 3600
            if abs(r["d_sec"]) > PAIR_SEC + 1e-6:
                r["why"].append(f"มุมคลาดเคลื่อน {abs(r['d_sec']):.1f}″")
        out.append(r)
    return out


def check_azimuth(first, second) -> dict:
    """๔ ข้อ ๓.๓: the azimuth from two sessions, each ((N, E) from, (N, E) to)."""
    a, b = azimuth(*first), azimuth(*second)
    d = turn(a, b) * 3600
    return {"first": a, "second": b, "sec": d, "mean": (a + ((b - a + 180) % 360 - 180) / 2) % 360, "passes": d <= AZIMUTH_SEC + 1e-6}


def loop(vectors) -> dict:
    """๑ ข้อ ๒.๙.๒: the closure of a polygon of baselines (dX, dY, dZ), each in the direction of travel."""
    if len(vectors) < 3:
        raise ValueError("รูปปิดต้องมีเส้นฐานอย่างน้อย 3 เส้น")
    miss = [sum(c) for c in zip(*vectors)]
    length, e = sum(math.hypot(*v) for v in vectors), math.hypot(*miss)
    ratio = length / e if e else math.inf
    return {"miss": miss, "length": length, "e": e, "ratio": ratio, "passes": ratio >= CLOSURE}


# -- ระเบียบสำนักเทคโนโลยีทำแผนที่ พ.ศ. ๒๕๔๗ (the owner's file of 24 Dec, 7 pages) ----------------------------------

OLD_SEC, OLD_RATIO, SET_SEC = 30.0, 10000.0, 5.0                       # ข้อ ๔๘, ๔๕
#: ข้อ ๔๓–๔๔: (probable error ″, least readings)
ASTRO = {"star": ("ดาว", 2.0, 16), "sun": ("ดวงอาทิตย์", 3.0, 3)}
NOON_SEC = 60.0
#: ข้อ ๓๖–๔๑: least work of one party in a working day. The two of a traverse are one job: the slower holds.
WORK = {
    "sets": ("สร้างหมุดดาวเทียม Static (ชุดละ 4 หมุด)", "ชุด", 1.0), "static": ("รับสัญญาณแบบ Static", "หมุด", 1.5),
    "rtk": ("สร้างและรับสัญญาณ RTK หรือ Fast Static", "หมุด", 4.0), "pegs": ("เส้นโครงงาน: จำนวนหมุด", "หมุด", 8.0),
    "km": ("เส้นโครงงาน: ระยะทาง", "กม.", 1.6), "permanent": ("หมุดถาวรแบบเป็นชุด (ชุดละ 3 หมุด)", "ชุด", 2.0),
    "astro": ("รังวัดภาคของทิศทางดาราศาสตร์", "จุด", 2.0),
}


def check_old_pegs(old_angle, angle, old_dist: float, dist: float) -> dict:
    """ข้อ ๔๘: may old pegs still start or close a traverse?"""
    sec, d = (angle - old_angle + 180) % 360 * 3600 - 648000, dist - old_dist
    if old_dist <= 0 or dist <= 0:
        raise ValueError("ระยะต้องมากกว่า 0")
    ratio = old_dist / abs(d) if d else math.inf
    return {"sec": sec, "d": d, "ratio": ratio, "passes": abs(sec) <= OLD_SEC + 1e-6 and ratio >= OLD_RATIO - 1e-6}


def probable_error(values) -> dict:
    """The mean of repeated azimuths (°) and its probable error, 0.6745 √(Σv² / n(n−1)), in seconds."""
    n = len(values)
    if n < 2:
        raise ValueError("ต้องมีค่าอย่างน้อย 2 ค่า")
    d = [(v - values[0] + 180) % 360 - 180 for v in values]
    m = sum(d) / n
    return {"n": n, "mean": (values[0] + m) % 360, "pe": .6745 * math.sqrt(sum((x - m) ** 2 for x in d) / (n * (n - 1))) * 3600}


def check_astro(body: str, first, second=()) -> dict:
    """ข้อ ๔๓–๔๔: azimuths from stars, one to a face; or from the sun, one to a set, ``first`` in the morning, ``second`` in
    the afternoon."""
    name, limit, least = ASTRO[body]
    out, why = [], []
    for label, values in ((name, first),) if body == "star" else (("ภาคเช้า", first), ("ภาคบ่าย", second)):
        r = {**probable_error(values), "name": label}
        out.append(r)
        if r["n"] < least:
            why.append(f"{label} มี {r['n']} {'หน้า' if body == 'star' else 'ชุด'} ต้องไม่น้อยกว่า {least}")
        if r["pe"] > limit + 1e-6:
            why.append(f"{label} ความคลาดเคลื่อนคาดคะเน {r['pe']:.1f}″ เกิน {limit:g}″")
    noon = turn(out[0]["mean"], out[1]["mean"]) * 3600 if len(out) == 2 else None
    if noon is not None and noon > NOON_SEC + 1e-6:
        why.append(f"ภาคเช้ากับภาคบ่ายต่างกัน {noon:.1f}″ เกิน 1 ลิปดา")
    return {"rows": out, "noon": noon, "limit": limit, "why": why}


def working_days(amounts: dict, parties: int = 1) -> dict:
    """ข้อ ๓๖–๔๒: the longest the work may take, in working days; jobs of several kinds add up by their shares."""
    share = {k: amounts.get(k, 0) / WORK[k][2] for k in WORK}
    line = max(share["pegs"], share["km"])
    total = sum(v for k, v in share.items() if k not in ("pegs", "km")) + line
    return {"share": share, "total": total, "days": math.ceil(total / max(parties, 1) - 1e-9)}


RULES = ((PEG_WORK,
          ("ข้อ ๘ รังวัดภาคของทิศทุกประมาณ ๒๐ หมุด ให้แต่ละช่วงไม่เกิน ๒๕ หมุด · เส้นที่มีไม่เกิน ๓๐ หมุด ไม่ต้องรังวัดภาคของทิศ",
           "ข้อ ๑๙ หมุดถาวรชุดละ ๓ หมุด ห่างกันประมาณ ๒๐๐ ม. เป็นรูปสามเหลี่ยมปิด หมู่บ้านละอย่างน้อย ๑ ชุด",
           "ข้อ ๔๓–๔๔ ความคลาดเคลื่อนคาดคะเนของภาคของทิศ: จากดาวไม่เกิน ๒″ (ไม่น้อยกว่า ๑๖ หน้า) · จากดวงอาทิตย์ไม่เกิน ๓″ (ไม่น้อยกว่า ๓ ชุด) "
           "ภาคเช้ากับภาคบ่ายต่างกันไม่เกิน ๑ ลิปดา",
           "ข้อ ๔๕ มุมแต่ละชุดต่างจากค่าเฉลี่ยทุกชุดไม่เกิน ๕″",
           "ข้อ ๔๖–๔๗ เส้นโครงงานหลัก ๑๐″√N และ ๑ : ๑๐,๐๐๐ · เส้นโครงงานย่อย ๓๐″√N และ ๑ : ๕,๐๐๐",
           "ข้อ ๔๘ หมุดเดิมที่มุมคลาดเคลื่อนเกิน ๓๐″ หรือระยะเกิน ๑ : ๑๐,๐๐๐ ห้ามใช้เป็นหมุดออกหรือเข้าบรรจบ"),
          "หน้า ๑–๗ · ข้อ ๓๖–๔๒ เป็นปริมาณงานขั้นต่ำของหน่วยงานกรมที่ดิน"),
         (LAW,
          ("ข้อ ๙ ที่โล่ง ไม่มีสิ่งกีดขวางเหนือมุมสูง ๑๕ องศา ไม่ใกล้แหล่งน้ำใหญ่ อาคารผิวเรียบ เสาอากาศกำลังสูง หรือสายส่งแรงสูง",
           "ข้อ ๑๔ ภาคของทิศจากหมุด Static และ Rapid Static ใช้กับเส้นโครงงานหลักหรือย่อย · จากหมุด RTK ใช้กับเส้นโครงงานเก็บรายละเอียดเท่านั้น",
           "ภาคผนวก ค Static สร้างหมุดพยานอีก ๒ หมุดเป็นรูปสามเหลี่ยม คู่ที่ใช้หาอาซิมุทห่างไม่น้อยกว่า ๔๐๐ ม. · Rapid Static ๓ หมุด ไม่น้อยกว่า ๒๐๐ ม. "
           "(สร้างระวาง เก็บรายละเอียด หรือเส้นโครงงานย่อย ๑๐๐ ม.) · RTK ๓ หมุด ไม่น้อยกว่า ๒๐๐ ม.",
           "ภาคผนวก ง Static รับสัญญาณไม่น้อยกว่า ๑ ชั่วโมง ๒ ครั้งต่างเครื่องรับ · หมุดควบคุมทางราบ ๓ ทางดิ่ง ๔ หมุด · บรรจบ ๑ : ๑๐๐,๐๐๐ · GDOP ไม่เกิน ๘",
           "ภาคผนวก ง Rapid Static โครงข่าย: ๑ ความถี่ ๒๐ นาที (ไม่เกิน ๕ กม.) ๓๐ นาที (๕–๑๐ กม.) · ๒ ความถี่ ๑๐ และ ๒๐ นาที · สถานีฐานเดี่ยว ๒๐ นาที",
           "ภาคผนวก ง ตรวจสถานีฐาน: หมุดพยาน ๕ ซม. · Static ๑๐ ซม. · Rapid Static ๑๒ ซม. · RTK ๑๕ ซม. · มุมและระยะที่วัดตรง ๓๐″ และ ๑ : ๕,๐๐๐",
           "ภาคผนวก ง ภาคของทิศ: ๒ ช่วงเวลา ช่วงละไม่น้อยกว่า ๔๐ นาที ห่างกันไม่น้อยกว่า ๑ ชั่วโมง ต่างกันไม่เกิน ๒๐″"),
          "หน้า ๒–๓, ๑๕–๒๕"),)


def example() -> dict:
    """The forms ร.ว.๗๕ ก (page 39, renamed to the code of a Rapid Static peg) and ๗๘ ก (page 44); what was measured on the
    ground, the second session, the base checks and the loop are made up."""
    return {"H": 72, "zone": 47, "datum": "Indian 1975",
            "pegs": [("T2200001", 939241.056, 568222.840, "6 29 25", 167.570), ("T2200002", 939394.144, 568154.859, "167 29 15", 180.512),
                     ("T2200003", 939539.292, 568047.634, "6 01 20", 346.030)],
            "base": [("D20674/1", "", 938252.700, 568600.100, 938252.722, 568600.081), ("D20675", "", 936100.250, 566400.420, 936100.291, 566400.382)],
            "azimuth": [("103277 → 103277/1", 2024057.473, 321893.955, 2024309.835, 321808.105),
                        ("103277 → 103277/1", 2024057.478, 321893.951, 2024309.838, 321808.109)],
            "loop": [("1–2", 1523.412, -842.105, 377.268), ("2–3", -2210.034, -1105.447, 911.902), ("3–1", 686.627, 1947.546, -1289.176)],
            "old": [("ก1-12", "182 14 30", "182 14 41", 215.342, 215.351)],
            "astro": [("125 30 10", "125 30 31"), ("125 30 18", "125 30 25"), ("125 30 13", "125 30 36"), ("125 30 16", "125 30 28")]}
