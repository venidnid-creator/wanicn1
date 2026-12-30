# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""การทนไฟของโครงสร้างหลัก — กฎกระทรวง พ.ศ. 2566 ข้อ 21–24 and ประกาศ
กระทรวงมหาดไทย 2567 ข้อ 32 ตาราง 17–18 (ข12, from WanicnDesign).

ข้อ 21: higher than three storeys — the fire escape parts and the main
structure non-combustible. ข้อ 22: a fire-resistance rating is needed for
(1) warehouses, theatres, hotels, condominiums, hospitals; (2) commercial,
industrial, education and public-health buildings over 1,000 m² in all or
on one floor; (3) offices of three storeys or more over 1,000 m²; (4)
high-rise and large buildings and assembly halls. ข้อ 23: floors 1–4 from
the top 1 hour (2 hours for theatres, hospitals, schools, high-rise),
5–14 two hours, 15 and lower three hours for columns and beams (slabs 2);
the roof 1 hour unless the building is no more than 1,000 m². ข้อ 24: the
cover by the Minister's announcement (ตาราง 18).

What the program cannot know (fuel stores, sprinklers, the full meaning of
high-rise and large buildings) stays the designer's; 23 m or higher is
taken as high-rise.
"""
from __future__ import annotations

import math

HIGH_RISE = 23.0
#: the uses of calc["use"] (wanic_calc.OCCUPANCY) in ข้อ 22 (1) / (2) and the 2-hour top floors
GROUP_1 = {"warehouse", "assembly", "condo", "hospital"}
GROUP_2 = {"retail", "shophouse", "warehouse", "school", "hospital"}
TWO_HOURS_TOP = {"assembly", "hospital", "school"}
#: ตาราง 17: the least thickness for 1 / 2 / 3 hours, mm — (slabs and walls, columns)
MIN_THICKNESS = {1: (80, 200), 2: (115, 250), 3: (145, 280)}
#: ตาราง 18 (selected rows): the cover to the column bars for 1 / 2 / 3 hours, mm
COVER_COLUMN = {1: 40, 2: 50, 3: 50}


def requirements(data) -> dict:
    """{"applies", "reasons", "hours": {floor: h}, "roof", "notes", "storeys", "area", "height", "use"}
    — floor 0 is the ground floor."""
    from core import wanic_building as B
    from core import wanic_calc as C
    E = B.elements(data or {})
    b_ = C.basis(data or {})
    n = int(E["n"])
    use = str(b_.get("use") or "")
    xs = [r["x"] for f in E["floors"] for r in f["rooms"]] + [r["x"] + r["w"] for f in E["floors"] for r in f["rooms"]]
    ys = [r["y"] for f in E["floors"] for r in f["rooms"]] + [r["y"] + r["d"] for f in E["floors"] for r in f["rooms"]]
    plan = (max(xs) - min(xs)) * (max(ys) - min(ys)) if xs else 0.0
    area = sum(r["w"] * r["d"] for f in E["floors"] for r in f["rooms"])
    height = n * float(E["H"])
    from core import wanic_boxing as BXf
    facts = BXf.job_facts(data) if not area else []
    if facts:                                         # a dome / boxing camp on its own (review 30 Dec: «0 ชั้น 0 ตร.ม.»)
        n = 1
        area = plan = sum(float(f_["area"]) for f_ in facts)
        height = max(float(f_["top"]) for f_ in facts)
    reasons = []
    if use in GROUP_1:
        reasons.append("ข้อ 22 (1) คลังสินค้า โรงมหรสพ โรงแรม อาคารชุด หรือสถานพยาบาล")
    if use in GROUP_2 and (area > 1000 or plan > 1000):
        reasons.append("ข้อ 22 (2) อาคารพาณิชยกรรม อุตสาหกรรม การศึกษา การสาธารณสุข พื้นที่เกิน 1,000 ตร.ม.")
    if use == "office" and n >= 3 and (area > 1000 or plan > 1000):
        reasons.append("ข้อ 22 (3) สำนักงานสูงตั้งแต่สามชั้น พื้นที่เกิน 1,000 ตร.ม.")
    high = height >= HIGH_RISE
    if high or use == "assembly":
        reasons.append("ข้อ 22 (4) อาคารสูง (≥ 23 ม.) / อาคารขนาดใหญ่ / หอประชุม")
    out = {"applies": bool(reasons), "reasons": reasons, "hours": {}, "roof": 0.0, "notes": [],
           "storeys": n, "area": area, "height": height, "use": use}
    if n > 3:
        out["notes"].append("ข้อ 21 อาคารสูงเกินสามชั้น: ช่องทางหนีไฟและโครงสร้างหลักต้องเป็นวัสดุไม่ติดไฟ")
    for f_ in facts:
        out["notes"].append(f"{f_['name']}: {f_['use']} 1 ชั้น · {f_['W']:.2f} × {f_['L']:.2f} ม. = {f_['area']:,.2f} "
                            f"ตร.ม. · สูงถึงยอดหลังคา {f_['top']:.2f} ม. · {f_['structure']}")
        if f_["area"] > 1000:
            out["notes"].append("พื้นที่เกิน 1,000 ตร.ม.: ถ้าเข้าข่ายข้อ 22 โครงหลังคาต้องทนไฟ 1 ชม. เว้นแต่สูงจากพื้นเกิน 8 ม. "
                                "และมีระบบดับเพลิงอัตโนมัติ (ข้อ 23 (4) (ข)) — เหล็กรูปพรรณต้องหุ้มหรือทาสีกันไฟตามอัตราที่กำหนด")
    if not reasons:
        out["notes"].append("ไม่เข้าข่ายข้อ 22 ตามประเภทการใช้อาคาร พื้นที่ และความสูงในโปรแกรม "
                            "(ผู้ออกแบบต้องยืนยันประเภทและขนาดอาคาร)")
        return out
    top = 2 if (use in TWO_HOURS_TOP or high) else 1
    for f in range(n):
        k = n - f                                     # 1 = the top floor
        out["hours"][f] = top if k <= 4 else (2 if k <= 14 else 3)
    roof_free = area <= 1000 and use not in ("assembly", "hospital")
    out["roof"] = 0.0 if roof_free else 1.0
    out["notes"].append("หลังคาไม่ต้องมีอัตราการทนไฟ (ข้อ 23 (4) (ก) พื้นที่รวมไม่เกิน 1,000 ตร.ม.)" if roof_free else
                        "โครงหลังคาต้องทนไฟ 1 ชม. เว้นแต่สูงจากพื้นเกิน 8 ม. และมีระบบดับเพลิงอัตโนมัติ (ข้อ 23 (4) (ข))")
    out["notes"].append("ระยะหุ้มคอนกรีตตามตาราง 18 (ข้อ 24): คาน/พื้น 20 มม. สำหรับ 1 ชม.; 2–3 ชม. ขึ้นกับความกว้างและการยึดรั้ง")
    return out


def checks(data, cover_col_m: float = 0.035) -> list:
    """[(group, mark, floor, name, need mm, have mm, text)] — the slabs and
    columns under the rating's least size (ตาราง 17) and the column cover
    (ตาราง 18); [] when the building needs no rating."""
    from core import wanic_building as B
    req = requirements(data)
    if not req["applies"]:
        return []
    E = B.elements(data or {})
    lib = E["lib"]
    out, seen = [], set()
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"], {})
        f = int(sl.get("floor", 0))
        if sl.get("ground") or sp.get("ground"):
            continue
        h = req["hours"].get(f)                       # the floor slab of storey f
        t = (float(sp.get("topping") or 0.05) + 0.05) if B.is_precast(sp) else float(sp.get("t", 0.10))
        need = MIN_THICKNESS[h][0] if h else 0
        if h and t * 1000 + 1e-6 < need and (sl["mark"], h) not in seen:
            seen.add((sl["mark"], h))
            out.append(("slab", sl["mark"], f, "พื้น", need, t * 1000,
                        f"ทนไฟ {h} ชม. ต้องหนา ≥ {math.ceil(need / 10)} ซม. (ตาราง 17)"))
    for c in E["columns"]:
        sp = lib.get(c["mark"], {})
        f = int(c.get("floor", 0))
        h = req["hours"].get(f)
        if not h:
            continue
        side = min(float(sp.get("b", 0.2)), float(sp.get("h", 0.2))) * 1000
        need = MIN_THICKNESS[h][1]
        if side + 1e-6 < need and (c["mark"], h) not in seen:
            seen.add((c["mark"], h))
            out.append(("column", c["mark"], f, "เสา", need, side,
                        f"ทนไฟ {h} ชม. ด้านแคบต้อง ≥ {need / 10:.0f} ซม. (ตาราง 17)"))
    from core import wanic_rc as R
    for kind, rows in (("stump", E["stumps"]), ("column", E["columns"])):
        for c in rows:
            sp = lib.get(c["mark"], {})
            f = max(int(c.get("floor", 0)), 0)
            h = req["hours"].get(f)
            if not h:
                continue
            have = R.cover_of(sp, kind) * 1000
            if have + 1e-6 < COVER_COLUMN[h] and (c["mark"], "cover", h) not in seen:
                seen.add((c["mark"], "cover", h))
                out.append(("cover", c["mark"], f, "ระยะหุ้มเสา", COVER_COLUMN[h], have,
                            f"ทนไฟ {h} ชม. ระยะหุ้มเหล็กต้อง ≥ {COVER_COLUMN[h] / 10:.0f} ซม. (ตาราง 18)"))
    return out


#: กฎกระทรวงการแก้ไขอาคาร … อัคคีภัย พ.ศ. 2563 (ราชกิจจานุเบกษา 137 ตอน 98 ก, 3 ธ.ค. 2563) — ข้อ 1 ยกเลิก
#: ฉบับที่ 47 (พ.ศ. 2540); ข้อ 5 lists the buildings that must have the fire-safety systems: อาคารสูง อาคารขนาดใหญ่
#: (พิเศษ) อาคารสาธารณะ อาคารชุมนุมคน อาคารชุด หอพัก อาคารอยู่อาศัยรวม โรงงาน ภัตตาคาร สำนักงาน คลังสินค้า.
FIRE_LAW = ("กฎกระทรวงฉบับที่ 39 (พ.ศ. 2537) และกฎกระทรวงการแก้ไขอาคารที่อาจไม่ปลอดภัยจากอัคคีภัย พ.ศ. 2563 "
            "ข้อ 5 (แทนฉบับที่ 47 พ.ศ. 2540)")
EXIT_USES = {"condo": "อาคารชุด หอพัก อาคารอยู่อาศัยรวม โรงแรม (ข้อ 5)",
             "hospital": "อาคารสาธารณะ — โรงพยาบาล (ข้อ 2, 5)",
             "school": "อาคารสาธารณะ — สถานศึกษา (ข้อ 2, 5)",
             "assembly": "อาคารสาธารณะ/ชุมนุมคน — โรงมหรสพ หอประชุม (ข้อ 2, 5)",
             "library": "อาคารสาธารณะ — หอสมุด (ข้อ 2, 5)",
             "retail": "อาคารสาธารณะ — ตลาด ห้างสรรพสินค้า ศูนย์การค้า (ข้อ 2, 5)",
             "parking": "อาคารสาธารณะ — อาคารจอดรถ (ข้อ 2, 5)",
             "parking_bus": "อาคารสาธารณะ — อาคารจอดรถ สถานีรถ (ข้อ 2, 5)",
             "warehouse": "โรงงาน / คลังสินค้า (ข้อ 2, 5)"}
OFFICE_AREA = 300.0             # «สำนักงาน» ตั้งแต่ 300 ตร.ม. (ข้อ 2)
LARGE_AREA, LARGE_AREA_15M = 2000.0, 1000.0      # «อาคารขนาดใหญ่» (ข้อ 2)
CORRIDOR_WORDS = ("ทางเดิน", "โถง", "บันได", "ล็อบบี้", "lobby", "corridor")
SIGN_LETTER = 0.10              # ข้อ 5 (2): อักษรป้ายบอกชั้น/ทางหนีไฟ ไม่เล็กกว่า 10 ซม.


def floor_area(E) -> tuple:
    """(total of every floor, the largest floor) m² — the rooms of each floor."""
    per = {}
    for sl in E.get("slabs") or []:
        rm = sl["room"]
        per[sl["floor"]] = per.get(sl["floor"], 0.0) + float(rm.get("w") or 0) * float(rm.get("d") or 0)
    return sum(per.values()), max(per.values(), default=0.0)


def exit_lighting(data) -> dict:
    """ไฟส่องสว่างสำรองและป้ายบอกชั้น/ป้ายบอกทางหนีไฟ — กฎกระทรวง พ.ศ. 2563 ข้อ 5 (2) for the buildings of
    ข้อ 5 (uses above, «อาคารขนาดใหญ่» > 2,000 ตร.ม. or ≥ 15 ม. with > 1,000 ตร.ม., สำนักงาน ≥ 300 ตร.ม.,
    อาคารสูง ≥ 23 ม.); also three storeys or more as the engineer's set A01 (A-04) does — stricter than the law,
    kept for safety. {"applies", "why"} — the designer confirms the building's class."""
    from core import wanic_building as B
    from core import wanic_calc as C
    E = B.elements(data or {})
    use = str(C.basis(data or {}).get("use") or "")
    n = int(E["n"])
    height = n * float(E.get("H") or 3.0)
    total, biggest = floor_area(E)
    why = []
    if height >= 23.0:
        why.append(f"อาคารสูง (สูง {height:.1f} ม. ≥ 23 ม.)")
    if max(total, biggest) > LARGE_AREA or (height >= 15.0 and max(total, biggest) > LARGE_AREA_15M):
        why.append(f"อาคารขนาดใหญ่ (พื้นที่รวม {total:,.0f} ตร.ม.)")
    if use in EXIT_USES:
        why.append(EXIT_USES[use])
    if use == "office" and total >= OFFICE_AREA:
        why.append(f"สำนักงาน พื้นที่ {total:,.0f} ตร.ม. (≥ {OFFICE_AREA:.0f} ตร.ม.)")
    if n >= 3 and not why:
        why.append(f"อาคารสูง {n} ชั้น (ตั้งแต่ 3 ชั้น ตามแนวปฏิบัติชุดแบบวิศวกร — เข้มกว่ากฎหมาย)")
    return {"applies": bool(why), "why": why, "law": FIRE_LAW}


def is_corridor(rm) -> bool:
    name = str(rm.get("name") or "").lower()
    return any(w in name for w in CORRIDOR_WORDS)
