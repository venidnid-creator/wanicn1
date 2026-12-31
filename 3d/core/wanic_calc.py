# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""คำนวณโครงสร้าง: the building's loads taken down from the roof to the
piles, with the forces in every member, its shear and moment diagrams, and
a capacity check.

The path of the loads, top down::

    roof covering → purlins (แป) → rafters (จันทัน) → ridge / wall plate
    (อกไก่ / อะเส) and the trusses' posts (ดั้ง) → ring beams → columns
    slabs (two-way / one-way) + walls + self weight → beams → columns
    columns, floor by floor → stumps → footings → soil or piles

Methods (the defaults agreed with the developer; all can be changed):

- reinforced concrete: strength design (SDM, วสท. 011008), U = 1.4D + 1.7L,
  φ = 0.90 bending, 0.85 shear, 0.70 tied columns; working stress (WSD) as
  an option (n = 1 on the loads, the WSD allowables);
- steel and timber roof members: allowable stress (ASD) — Fb = 0.60 Fy for
  steel (SS400, Fy 2 450 ksc), Fb = 120 ksc for hardwood, deflection L/180;
- continuous beams: stiffness method on the column lines (pinned at the
  ends, continuous over the inner columns), uniform loads per span;
- footings: allowable soil pressure, or piles at a safe load each.

This is an engineering aid: every result must be checked and signed by a
licensed civil engineer (วิศวกรโยธา) before it is built.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional

from core import wanic_building as B
from core import wanic_rc as R

#: The design basis (หน่วย: kg, m, ksc = kg/cm²).
DEFAULTS = {
    "method": "WSD",                 # หน่วยแรงใช้งาน fs (owner 20 Dec «ใช้ fs เพื่อความปลอดภัย»); or "SDM"
    "fc": 240.0,                     # fc' cylinder, ksc
    "fy_db": 4000.0, "fy_rb": 2400.0,
    "fy_steel": 2450.0,              # SS400
    "fb_timber": 120.0, "e_timber": 100000.0,
    "e_steel": 2.04e6,
    "concrete": 2400.0,              # kg/m³
    "ll_floor": 200.0,               # บ้านพักอาศัย ห้องต่าง ๆ — กฎกระทรวง 2566 ข้อ 11 (was 150 in ฉบับที่ 6)
    "ll_roof": 50.0,                 # หลังคา — กฎกระทรวง 2566 ข้อ 11 (7)(5)
    #: การระบุมาตรฐานงานก่อสร้างและการควบคุมคุณภาพวัสดุเป็นอย่างดี (กฎกระทรวง 2566 ข้อ 8):
    #: True → φ 0.90 / 0.85 / 0.70; False → the lower set 0.75 / 0.70 / 0.60
    "qc": True,
    #: ลดน้ำหนักบรรทุกจรที่ถ่ายลงเสา ตอม่อ ฐานราก ตามชั้น (กฎกระทรวง 2566 ข้อ 13) — off: the full
    #: live load (the safe side); never for the uses of ข้อ 14 nor a live load over 500 kg/m²
    "ll_reduce": False,
    "wind": 60.0,                    # kg/m² on the roof — set from «terrain» and the height (กฎกระทรวง 2566)
    #: สภาพภูมิประเทศ for the wind pressure: "urban" เขตเมือง · "open" ที่โล่ง ชายทะเล · "manual" the «wind» typed
    "terrain": "urban",
    "finish": 100.0,                 # floor finish + ceiling, kg/m² — tile + mortar 100 (the loads table; 10 Dec review: 50 was low)
    "wall_kg_m2": 180.0,             # half-brick wall plastered both sides
    "soil": 10.0,                    # allowable soil pressure, t/m² (owner 20 Dec: default 10, the user enters the site value)
    "pile_cap": 8.0,                 # safe load per pile, t
    "defl": 180.0,                   # roof member deflection limit L/… (the least; the course's per member below)
    #: per member (course, Lessons 4–5): แป L/240 · จันทัน (and the hips / valleys) L/360 · อกไก่ L/240
    "defl_purlin": 240.0, "defl_rafter": 360.0, "defl_ridge": 240.0,
    #: a member passes when it uses at most this share of its strength: 1.0 = วสท. alone (the
    #: owner, 27 Nov: «ใช้มาตรฐาน วสท.»); 0.5 = a reserve of 1× more (an option)
    "max_use": 1.0,
    # the booklet's signature (editable in «ค่าที่ใช้ออกแบบ…»)
    "engineer": "นายเวนิช ธัมมะวงษ์", "qualification": "วิศวกรสำรวจ",
    "project": "", "owner": "", "place": "",
    # หน้าข้อมูลผู้ออกแบบ + หัวกระดาษทุกหน้า (ตรวจรายการคำนวณตัวอย่าง 9 Dec)
    "license": "", "license_no": "", "education": "", "phone": "", "contact": "",
}
#: what the calc book prints about the job and the designer (cover, header, the designer page)
INFO_KEYS = ("project", "owner", "place", "engineer", "qualification", "license", "license_no", "education",
             "phone", "contact")



def book_info(data) -> dict:
    """The calc book's project box: what was typed in «ค่าที่ใช้ออกแบบ…», else what the drawings carry
    (ชื่อโครงการ เจ้าของ สถานที่ of the export) and the province — the book and the drawings of one job
    name it the same (owner, 10 Dec review: the drawings said «บ้านพักอาศัย … พังงา», the book «-»)."""
    from core import wanic_province as PV
    b_ = basis(data)
    info = {k: b_.get(k, "") for k in INFO_KEYS}
    di = dict((data or {}).get("drawing_info") or {})
    for k, k_di in (("project", "project"), ("owner", "owner"), ("place", "location")):
        if not str(info.get(k) or "").strip() and str(di.get(k_di) or "").strip():
            info[k] = str(di[k_di]).strip()
    for k in ("revision", "rev_note", "revisions"):        # ตารางแก้ไขเอกสารบนปก (REV / REASON FOR REVISION)
        if di.get(k):
            info[k] = di[k]
    prov = PV.site_of(data)
    if not str(info.get("place") or "").strip() and prov:
        info["place"] = "จังหวัด" + prov
    return info

#: แรงลมขั้นต่ำ (kg/m²) by the height of the building — กฎกระทรวง 2566 (course, Lesson 4: the purlins took
#: 50 under the old rule): (height to, urban, open / coastal)
WIND_LAW = ((10.0, 60.0, 100.0), (20.0, 80.0, 120.0), (40.0, 120.0, 160.0), (80.0, 160.0, 200.0))
TERRAINS = (("urban", "เขตเมือง (มีอาคาร/ต้นไม้บัง)"), ("open", "ที่โล่ง ทุ่งนา ชายทะเล"),
            ("manual", "กำหนดค่าเอง"))


def wind_by_law(terrain: str, height: float) -> float:
    """The least wind pressure for a building ``height`` m tall in ``terrain``."""
    col = 2 if terrain == "open" else 1
    for row in WIND_LAW:
        if height <= row[0] + 1e-9:
            return row[col]
    return WIND_LAW[-1][col]


def building_height(data) -> float:
    """Ground to the roof's top, roughly: the used floors × the storey height + the roof (1.5 m)."""
    try:
        used, _sk = B.stacked(data)
        s_ = B.settings_of(data)
        return max(len(used), 1) * float(s_.get("floor_h", 3.0)) + 1.5
    except Exception:                                          # noqa: BLE001
        return 4.5


#: ชุดค่ามาตรฐาน (preset) of the design basis
PRESETS = {
    "sdm": ("วสท. 011008 วิธีกำลัง (SDM) — fc′ 240 · SD40 · U = 1.4D + 1.7L",
            {"method": "SDM", "fc": 240.0, "fy_db": 4000.0, "fy_rb": 2400.0}),
    "wsd": ("ประกาศ มท. 2567 หน่วยแรงใช้งาน (WSD) — fc′ 173 · SD30 · fc 0.375fc′ · fs ≤ 1,500",
            {"method": "WSD", "fc": 173.0, "fy_db": 3000.0, "fy_rb": 2400.0}),
}
#: กฎกระทรวงกำหนดการออกแบบโครงสร้างอาคาร … พ.ศ. 2566 ข้อ 11 — the minimum live load by use (kg/m²)
LIVE_LOADS = [("บ้านพักอาศัย ห้องต่าง ๆ / ระเบียง บันได · ส่วนพักอาศัยของตึกแถว", 200.0),
              ("โรงแรม อาคารชุด หอพัก — ห้องนอน ห้องนั่งเล่น ห้องน้ำ · ดาดฟ้า · ห้องพักคนไข้พิเศษ", 200.0),
              ("สำนักงาน ธนาคาร · ห้องเรียน · ห้องทำงาน (อาคารชุด สถานศึกษา)", 250.0),
              ("ตึกแถว ห้องแถว ส่วนพาณิชย์ / บันได ทางเดิน · ห้องเรียนรวม ห้องประชุมที่นั่งยึดติด · "
               "ลานจอดรถยนต์นั่ง", 300.0),
              ("อาคารพาณิชย์ พื้นที่ขายปลีก · ห้องโถง บันได ทางเดิน (สถานศึกษา สถานพยาบาล อาคารชุด) · "
               "บันไดหนีไฟ · ห้องประชุมที่นั่งไม่ยึดติด", 400.0),
              ("คลังสินค้า โรงงาน · ห้องโถง บันได ทางเดิน (หอประชุม สำนักงานใหญ่) · พื้นที่ขายส่ง · "
               "เวที โรงกีฬา · ทางเดินเชื่อมอาคาร", 500.0),
              ("ห้องเก็บหนังสือของห้องสมุด", 600.0),
              ("ลานจอดรถโดยสาร / รถยนต์บรรทุกเปล่า", 800.0)]
#: กฎกระทรวง 2566 ข้อ 13: the share of the live load taken off by the floor's place counted
#: down from the roof (0 the roof, 1–2 the floors next under it, 3 → 10 % … 7 and lower → 50 %)
LL_REDUCTION = (0.0, 0.0, 0.0, 0.10, 0.20, 0.30, 0.40, 0.50)
#: ข้อ 14: no reduction for these uses, nor where the live load is over 500 kg/m²
LL_NO_REDUCTION = ("โรงมหรสพ ห้องประชุม หอประชุม ห้องสมุด หอสมุด พิพิธภัณฑ์ อัฒจันทร์ คลังสินค้า โรงงาน "
                   "สถานศึกษา สถานพยาบาล ลานจอดรถ")


def ll_reduction(from_roof: int) -> float:
    return LL_REDUCTION[min(max(from_roof, 0), len(LL_REDUCTION) - 1)]


#: ประเภทการใช้อาคาร: (key, ชื่อ, น้ำหนักจรพื้น กก./ตร.ม. ตามข้อ 11, ห้ามลดน้ำหนักจรตามข้อ 14)
OCCUPANCY = (("house", "บ้านพักอาศัย", 200.0, False),
             ("condo", "อาคารชุด หอพัก โรงแรม", 200.0, False),
             ("office", "สำนักงาน ธนาคาร", 250.0, False),
             ("shophouse", "ตึกแถว ห้องแถว (ส่วนพาณิชย์)", 300.0, False),
             ("retail", "อาคารพาณิชย์ พื้นที่ขายปลีก", 400.0, False),
             ("school", "สถานศึกษา (ห้องเรียน)", 250.0, True),
             ("hospital", "สถานพยาบาล", 400.0, True),
             ("assembly", "โรงมหรสพ ห้องประชุม หอประชุม อัฒจันทร์", 400.0, True),
             ("library", "ห้องสมุด หอสมุด พิพิธภัณฑ์ (ห้องเก็บหนังสือ)", 600.0, True),
             ("warehouse", "คลังสินค้า โรงงาน", 500.0, True),
             ("parking", "ลานจอดรถยนต์นั่ง", 300.0, True),
             ("parking_bus", "ลานจอดรถโดยสาร / รถบรรทุกเปล่า", 800.0, True))


#: กฎกระทรวง 2566 ข้อ 11 — the parts of a building that carry more than its rooms (owner 14 Dec, the
#: engineer's set «ไม้ขาว»: ห้องโถง บันได ทางเดิน 400 in an อาคารอยู่อาศัยรวม): (keywords, {use: kg/m²}, default)
ROOM_LIVE = (
    (("ทางเดิน", "โถง", "บันได", "ล็อบบี้", "lobby", "corridor"),
     {"house": 200.0, "condo": 400.0, "office": 300.0, "shophouse": 300.0, "retail": 400.0, "school": 400.0,
      "hospital": 400.0, "assembly": 500.0, "library": 500.0}, 400.0),
    (("เก็บของ", "คลัง", "เก็บเอกสาร", "พัสดุ", "สารบบ", "เก็บหลักฐาน", "เก็บระวาง", "store"), {"house": 200.0}, 500.0),
    (("ห้องเก็บหนังสือ", "ชั้นเก็บหนังสือ"), {}, 600.0),
    (("เวที", "stage"), {"house": 200.0}, 500.0),
    # ห้องประชุม หอประชุม และที่ชุมนุมทางศาสนา (ห้องประชุมที่นั่งไม่ยึดติด) 400 — ที่นั่งยึดติด 300
    (("ห้องประชุม", "หอประชุม", "ห้องสัมมนา", "ละหมาด", "นมัสการ", "โถงพิธี", "อเนกประสงค์", "เอนกประสงค์",
      "meeting"), {"house": 200.0, "shophouse": 300.0}, 400.0),
    (("ครัวกลาง", "ซักรีด", "สโมสร", "ห้องอาหาร", "ภัตตาคาร", "ร้าน", "สันทนาการ", "ฟิตเนส"),
     {"house": 200.0, "school": 300.0, "hospital": 300.0}, 400.0),
    (("ที่จอดรถ", "โรงรถ", "จอดรถ", "parking"), {}, 300.0),
    (("ห้องทำงาน", "สำนักงาน", "office"), {"house": 200.0}, 250.0),
)


def room_live(b_, rm) -> tuple:
    """(kg/m², the reason) of a room's floor: the building's use, raised for the room's own part
    (ห้องโถง บันได ทางเดิน · พื้นที่เก็บของ · พื้นที่บริการ · ที่จอดรถ) by กฎกระทรวง 2566 ข้อ 11."""
    base = float((b_ or {}).get("ll_floor", 200.0) or 200.0)
    ll_user = room_extra(rm)[2]
    law, why = _room_live_law(b_, rm, base)
    if ll_user > law:                                    # the user's live load, never below the law's (review 31 Dec)
        return ll_user, f"{ll_user:g} กก./ตร.ม. (ผู้ใช้กำหนด ≥ {law:g} ตามกฎกระทรวง 2566 ข้อ 11)"
    return law, why


def _room_live_law(b_, rm, base) -> tuple:
    name = str((rm or {}).get("name", "") or "").lower()
    use = str((b_ or {}).get("use") or "house")
    if (rm or {}).get("name") == B.ROOF_SLAB_NAME:          # ข้อ 11 (7): ดาดฟ้า 200, whatever the rooms under it
        return LL_ROOF_DECK, f"ดาดฟ้า {LL_ROOF_DECK:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11)"
    for keys, by_use, dflt in ROOM_LIVE:
        if any(k.lower() in name for k in keys):
            ll = by_use.get(use, dflt)
            if ll > base:
                return ll, f"{rm.get('name', '')} {ll:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11)"
            break
    return base, ""


def room_extra(rm, finish: float = 0.0) -> tuple:
    """The loads a room's floor carries beyond the slab and the building's finish (owner 31 Dec «การปูกระเบื้อง และมี
    น้ำหนักอื่น อยู่บนพื้น DD LL»): (extra dead kg/m², its words, the user's live kg/m² or 0) from the room's
    ``loads`` = {"tile": kg/m² (กระเบื้อง + ปูนทรายรองพื้น), "dl": kg/m² (น้ำหนักบรรทุกคงที่อื่น), "ll": kg/m²,
    "note"} — the user's own figures, said where they come from. The building's ``finish`` (ผิวพื้น/ฝ้า, already in
    every slab's dead load) holds a tile and its mortar: the user's tile takes its place, so only what it weighs
    over the finish is added — never counted twice (review 31 Dec)."""
    q = (rm or {}).get("loads") or {}
    try:
        tile, dl, ll = (float(q.get(k) or 0.0) for k in ("tile", "dl", "ll"))
    except (TypeError, ValueError):
        return 0.0, "", 0.0
    parts = []
    more = 0.0
    if tile:
        more = max(tile - float(finish or 0.0), 0.0)
        parts.append(f"กระเบื้อง+ปูนรองพื้น {tile:,.0f} แทนค่าผิวพื้น {float(finish or 0):,.0f} ที่คิดอยู่แล้ว "
                     f"(เพิ่ม {more:,.0f})" if finish else f"กระเบื้อง+ปูนรองพื้น {tile:,.0f}")
    if dl:
        parts.append(f"น้ำหนักคงที่อื่น {dl:,.0f}" + (f" ({q.get('note')})" if q.get("note") else ""))
    return more + dl, (" + ".join(parts) + " (ผู้ใช้กำหนด)") if parts else "", ll


def ll_text(b_, ll, why="") -> str:
    """The live load of a floor in words, with its clause: the room's own (``why``, from :func:`room_live`)
    or the building's use (กฎกระทรวง 2566 ข้อ 11)."""
    if why:
        return why
    use = str((b_ or {}).get("use") or "house")
    th = next((t for k, t, _ll, _no in OCCUPANCY if k == use), "")
    return f"{ll:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11{' · ' + th if th else ''})"


def beam_dl_ll(spans, mark, bw, h, conc) -> tuple:
    """(DL text, LL text) of a beam line, unfactored: the largest uniform load of its spans (its own weight,
    the slabs, the walls on it), and the point loads (the beams that rest on it, the columns on a cantilever
    tip); the totals the line hands its supports."""
    def tot(sp, w_, P_, U_):
        return float(getattr(sp, w_)) * sp.L + sum(P for _a, P in getattr(sp, P_)) + \
            sum((b - a) * q for a, b, q in getattr(sp, U_))
    wd = max(float(sp.wd) + float(getattr(sp, "dv_d", 0.0)) for sp in spans)
    wl = max(float(sp.wl) + float(getattr(sp, "dv_l", 0.0)) for sp in spans)
    Pd = sum(P for sp in spans for _a, P in sp.Pd)
    Pl = sum(P for sp in spans for _a, P in sp.Pl)
    Td = sum(tot(sp, "wd", "Pd", "Ud") + float(getattr(sp, "dv_d", 0.0)) * sp.L for sp in spans)
    Tl = sum(tot(sp, "wl", "Pl", "Ul") + float(getattr(sp, "dv_l", 0.0)) * sp.L for sp in spans)
    dl = (f"สูงสุด {wd:,.0f} กก./ม. (คาน {mark} {bw * 100:.0f}×{h * 100:.0f} ซม. × {conc:,.0f} = {bw * h * conc:,.0f} "
          f"+ พื้น + ผนัง)" + (f" + จุด {Pd:,.0f} กก." if Pd > 0.5 else "") + f" · รวม {Td / 1000:,.2f} ตัน")
    ll = (f"สูงสุด {wl:,.0f} กก./ม. (จากพื้น กฎกระทรวง 2566 ข้อ 11)" + (f" + จุด {Pl:,.0f} กก." if Pl > 0.5 else "")
          + f" · รวม {Tl / 1000:,.2f} ตัน")
    return dl, ll


def no_reduction_use(b_) -> str:
    """The name of the building's use when ข้อ 14 forbids the reduction, else ""."""
    use = str((b_ or {}).get("use") or "")
    return next((th for k, th, _ll, no in OCCUPANCY if k == use and no), "")


def reduces_live(b_) -> bool:
    return bool((b_ or {}).get("ll_reduce")) and float((b_ or {}).get("ll_floor", 0) or 0) <= 500.0 \
        and not no_reduction_use(b_)


#: also กฎกระทรวง 2566 ข้อ 11: หลังคา 50 · กันสาดคอนกรีต 100 · ดาดฟ้า 200 kg/m²
LL_CANOPY = 100.0
LL_ROOF_DECK = 200.0

#: ตัวคูณลดกำลัง φ — กฎกระทรวง 2566 ข้อ 8: (with the construction standard and
#: the material quality control named, without)
PHI = {"flex": (0.90, 0.75), "tension": (0.90, 0.75), "spiral": (0.75, 0.625), "tied": (0.70, 0.60),
       "shear": (0.85, 0.70), "bearing": (0.70, 0.60)}


def phi(b_: dict, kind: str) -> float:
    """φ of ``kind`` by กฎกระทรวง 2566 ข้อ 8 — the lower set when the
    construction is not specified to a standard with quality control."""
    return PHI[kind][0 if (b_ or {}).get("qc", True) else 1]


def fy_of(bar, b_) -> float:
    """The bar's yield strength from the design basis (SD30 / SD40, SR24)."""
    if bar is None:
        return float(b_.get("fy_db", 4000.0))
    return float(b_.get("fy_rb" if bar.kind == "RB" else "fy_db", bar.fy))


# ---- WSD allowable stresses by ประกาศกระทรวงมหาดไทย 30 ส.ค. 2567 (ราชกิจจาฯ เล่ม 141 ตอนพิเศษ 237 ง
# หน้า 60–61, under กฎกระทรวงการรับน้ำหนัก … 2566) ข้อ (4): concrete in flexure ≤ 45 % fc′ and ≤ 65 ksc unless the
# drawings state a quality-controlled construction with a certified mix design; steel in tension:
# RB ≤ 1,200 · deformed bars fy < 4,000: 50 % fy ≤ 1,500 · fy ≥ 4,000: ≤ 2,000; column steel in compression:
# spiral 40 % fy ≤ 2,100, tied 85 % of that ≤ 1,750 ksc.
#: fc = 0.375fc′ (owner 22 Dec «ใช้ 0.375fc'»): the long-used WSD ratio (ว.ส.ท. / ACI 318-63 ⅜fc′), below the
#: ประกาศ มท. 2567 upper limit 0.45fc′ — the safer side, as the engineer sets the owner sent (ADT 3 ชั้น 90 ksc)
WSD_FC_RATIO = 0.375
WSD_FC_CAP = 65.0


def wsd_fc(fc: float, qc: bool = True) -> float:
    """Allowable concrete stress in flexure (ksc) for fc′ ``fc``."""
    f = WSD_FC_RATIO * fc
    return f if qc else min(f, WSD_FC_CAP)


WSD_FS_SD40 = 1700.0          # fs of SD40 (owner 22 Dec, the ADT engineer set's value)


def wsd_fs(fy: float, kind: str = "DB") -> float:
    """Allowable steel stress in tension (ksc) for yield ``fy``; ``kind`` "RB" for round bars."""
    if kind == "RB":
        return min(0.5 * fy, 1200.0)
    # owner 22 Dec «ใช้ fs 1700 ตามมาตรฐาน rb1200 db 1500»: SD40 1,700 · SD30 1,500 · RB 1,200 (0.5 fy, capped)
    return min(0.5 * fy, 1500.0) if fy < 4000.0 else WSD_FS_SD40


def wsd_fs_col(fy: float) -> float:
    """Column steel in compression as used in P = 0.85·Ag·(0.25fc′ + fs·ρg): 0.40 fy ≤ 2,100,
    and with the 0.85 of a tied column not over 1,750 ksc."""
    return min(0.40 * fy, 2100.0, 1750.0 / 0.85)


def fs_line(b_) -> str:
    """The allowable steel stresses a WSD page works with (owner 22 Dec «ใช้ fs 1700 ตามมาตรฐาน rb1200 db 1500» — SD40 1,700 · SD30 1,500 · RB 1,200):
    main bars DB and the stirrups RB, from the design basis — "" under SDM."""
    if b_.get("method") == "SDM":
        return ""
    fd = wsd_fs(float(b_.get("fy_db", 4000.0)), "DB")
    fr = wsd_fs(float(b_.get("fy_rb", 2400.0)), "RB")
    return f"fs DB = {fd:,.0f} · fs RB = {fr:,.0f} กก./ตร.ซม."


def fs_of(bar, b_) -> float:
    """WSD allowable steel stress of ``bar`` (ประกาศ มท. 2567)."""
    return wsd_fs(fy_of(bar, b_), bar.kind if bar is not None else "DB")


#: the values «ค่าออกแบบอัตโนมัติ» sets (owner, 1 Dec) — from the code set and the use of the building:
#: วสท. 011008 SDM, fc′ 240, SD40 4,000 / SR24 2,400, the floor live load of กฎกระทรวง 2566 ข้อ 11 by
#: the use, roof 50, finishes 100 (10 Dec review; was 50), half-brick wall 180, SS400 2,450; the soil and the piles stay the
#: user's (they come from the site's soil test)
AUTO_KEYS = ("method", "fc", "fy_db", "fy_rb", "ll_floor", "ll_roof", "finish", "wall_kg_m2", "fy_steel")


def is_auto(calc) -> bool:
    """«ค่าออกแบบอัตโนมัติ» on? Its own flag; a file without the flag is automatic unless it already
    carries values typed by hand (those are kept)."""
    calc = calc or {}
    if "auto" in calc:
        return bool(calc["auto"])
    return not any(k in calc and calc[k] != DEFAULTS.get(k) and calc[k] not in _OLD_DEFAULTS.get(k, ())
                   for k in AUTO_KEYS)


#: the defaults of older versions: a file carrying one of them was not typed by hand
_OLD_DEFAULTS = {"finish": (50.0,)}


def auto_values(calc) -> dict:
    calc = calc or {}
    v = dict(PRESETS["sdm"][1])                       # วสท. 011008, วิธีกำลัง
    v["method"] = "WSD"           # owner 20 Dec: designed by the allowable stress fs (the safe side), fc′ 240 · SD40
    use = str(calc.get("use") or "house")
    v["ll_floor"] = next((ll for k, _th, ll, _n in OCCUPANCY if k == use), 200.0)
    v.update(ll_roof=50.0, finish=100.0, wall_kg_m2=180.0, fy_steel=2450.0)
    return v


#: (ค) «ค่าเริ่มต้นที่ใช้ในการออกแบบ ทำให้เป็นออโต้» (owner, 15 Dec): with no use chosen the program reads it
#: from the room names, first match wins — (keywords, use)
USE_HINTS = (
    (("ห้องผู้ป่วย", "ตรวจโรค", "ห้องผ่าตัด", "พยาบาล", "คลินิก", "ward"), "hospital"),
    (("ห้องเรียน", "ห้องปฏิบัติการ", "classroom"), "school"),
    (("หอประชุม", "ห้องประชุมใหญ่", "โรงมหรสพ", "อัฒจันทร์", "auditorium"), "assembly"),
    (("ห้องสมุด", "หอสมุด", "พิพิธภัณฑ์", "library"), "library"),
    (("คลังสินค้า", "โรงงาน", "warehouse"), "warehouse"),
    (("ร้านค้า", "พื้นที่ขาย", "ขายปลีก", "showroom"), "retail"),
    (("หอพัก", "ห้องพัก", "อาคารชุด", "โรงแรม", "dorm"), "condo"),
    (("สำนักงาน", "ห้องทำงานรวม", "office"), "office"),
)


NOT_LODGING = ("รับรอง", "พักผ่อน", "เจ้าหน้าที่", "พนักงาน", "พักครู", "พักแพทย์", "พักพยาบาล", "พักคอย", "พักขยะ")


def guess_use(data) -> str:
    """The use of the building from its room names (USE_HINTS); a house when nothing else matches.
    Rooms called «ห้องพัก …» / «หอพัก» or 6 bedrooms and more on one storey → condo (หอพัก)."""
    names = [str(r.get("name") or "") for f in (data or {}).get("floors") or [] for r in f.get("rooms") or []]
    low = [n.lower() for n in names]
    # ห้องพักรับรอง ห้องพักเจ้าหน้าที่ ห้องพักครู … of an office or a school are not the rooms of a หอพัก
    low = [n for n in low if not ("พัก" in n and any(w in n for w in NOT_LODGING))]
    for keys, use in USE_HINTS:
        if any(k.lower() in n for n in low for k in keys):
            return use
    for f in (data or {}).get("floors") or []:
        if sum("ห้องนอน" in str(r.get("name") or "") for r in f.get("rooms") or []) >= 6:
            return "condo"
    return "house"


#: (ข) the values used last time (owner, 15 Dec) — a new project starts from them; not the project's own
#: names (project, owner, place)
REMEMBER_KEYS = AUTO_KEYS + ("auto", "qc", "ll_reduce", "terrain", "soil", "pile_cap", "max_use",
                             "engineer", "qualification", "license", "license_no", "education", "phone",
                             "contact")


def _last_path():
    import os
    base = os.environ.get("WANIC_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".wanicnsurvey")
    return os.path.join(base, "calc_last.json")


def remember(calc) -> None:
    import json, os
    v = {k: calc[k] for k in REMEMBER_KEYS if k in (calc or {})}
    try:
        p = _last_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(v, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass


def remembered() -> dict:
    import json
    try:
        with open(_last_path(), encoding="utf-8") as fh:
            v = json.load(fh)
        return {k: v[k] for k in REMEMBER_KEYS if k in v} if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def basis(data) -> dict:
    calc_ = (data or {}).get("calc") or {}
    b = {**DEFAULTS, **calc_}
    if is_auto(calc_):
        if not calc_.get("use"):
            calc_ = {**calc_, "use": guess_use(data)}
            b["use"] = calc_["use"]
            b["use_guessed"] = True
        b.update(auto_values(calc_))
        b["auto"] = True
    if "wind" in calc_ and "terrain" not in calc_:           # a file with its own wind typed: kept
        b["terrain"] = "manual"
    if "terrain" not in calc_ and "wind" not in calc_:
        # a coastal typhoon province (wind zone 4A, owner 10 Dec): the roof's wind as open / coastal
        # ground, the same ground the lateral chapter uses — the user's own choice is kept
        try:
            from core import wanic_province as PV
            from core import wanic_lateral as LT
            if LT.wind_zone_of(PV.site_of(data)) == "4A":
                b["terrain"] = "open"
        except Exception:                                    # noqa: BLE001 - no province: the default ground
            pass
    if b.get("terrain", "urban") != "manual":
        b["height"] = building_height(data)
        b["wind"] = wind_by_law(b.get("terrain", "urban"), b["height"])
    b["max_use"] = min(max(float(b.get("max_use") or 1.0), 0.2), 1.0)
    if b.get("_design") and b["max_use"] < 1.0:
        # designing for the reserve: every factored load × 1/max_use — what passes here uses at
        # most max_use of its strength under the real loads (the soil and the piles: their own FS)
        b["load_mult"] = 1.0 / b["max_use"]
    return b


def defl_div(b_, key: str) -> float:
    """L/… of a roof member: its own (course) limit, never looser than the basis «defl»."""
    own = {"purlin": "defl_purlin", "rafter": "defl_rafter", "ridge": "defl_ridge"}.get(key)
    return max(float(b_.get("defl", 180.0)), float(b_.get(own, 0.0) or 0.0) if own else 0.0)


def factors(b) -> tuple:
    k = float(b.get("load_mult") or 1.0)
    return (1.4 * k, 1.7 * k) if b["method"] == "SDM" else (1.0 * k, 1.0 * k)


def use_limit(b) -> float:
    """The share of a member's capacity it may use: max_use (1.0 while designing for it —
    the loads are already raised)."""
    return 1.0 if float(b.get("load_mult") or 1.0) > 1.0 else float(b.get("max_use") or 1.0)


# ---- section properties ------------------------------------------------------------

def section(label: str) -> dict:
    """{"A" m², "I" m⁴ (strong axis), "S" m³, "kg_m", "timber"} of a roof member."""
    from core import wanic_profiles as P
    fam, prm = B.steel_lookup(label)
    outer, holes = P.profile_outline(fam, prm)

    def props(poly):
        a = cx = cy = ixx = iyy = 0.0
        n = len(poly)
        for i in range(n):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % n]
            cr = x0 * y1 - x1 * y0
            a += cr
            cx += (x0 + x1) * cr
            cy += (y0 + y1) * cr
            ixx += (y0 * y0 + y0 * y1 + y1 * y1) * cr
            iyy += (x0 * x0 + x0 * x1 + x1 * x1) * cr
        a /= 2.0
        return a, cx / 6.0, cy / 6.0, ixx / 12.0, iyy / 12.0
    A = Sx_ = Sy = Ixx = Iyy = 0.0
    for poly, sg in [(outer, 1)] + [(h, 1) for h in holes]:
        a, sx, sy, ix, iy = props(poly)
        A += a
        Sx_ += sx
        Sy += sy
        Ixx += ix
        Iyy += iy
    A = abs(A)
    yc = Sy / A if A else 0.0
    xc = Sx_ / A if A else 0.0
    Ixx = abs(Ixx) - A * yc * yc
    Iyy = abs(Iyy) - A * xc * xc
    ys = [y for _, y in outer]
    xs = [x for x, _ in outer]
    c = max(max(ys) - yc, yc - min(ys)) or 1e-6
    cxw = max(max(xs) - xc, xc - min(xs)) or 1e-6
    # the weak axis (แรงดัดแกนรอง: the slope-wise share of the load on a purlin) — the smaller section
    # modulus, at the far fibre (the lips of a channel)
    Iw, Sw = abs(Iyy), abs(Iyy) / cxw
    Is, Ss = abs(Ixx), abs(Ixx) / c
    if Iw > Is:                                   # an outline drawn lying down (□ 100×50): the deep way is strong
        Is, Ss, Iw, Sw = Iw, Sw, Is, Ss
    timber = B.is_timber(label)
    tab = STEEL_TABLE.get(" ".join(label.replace("x", "×").split()))
    if not tab and not timber:
        # มอก. 1227/1228/107 tables (owner 22 Dec «เพิ่มเติมข้อมูลตารางเหล็กครับ»): the rounded corners and
        # fillets of the real section, both axes from the sheet
        from core import wanic_steel_tables as ST
        row = ST.row(label)
        if row:
            a_, ix_, iy_, zx_, zy_, kg_ = row[:6]
            if iy_ > ix_:                         # a section drawn lying down: the deep way is strong
                ix_, iy_, zx_, zy_ = iy_, ix_, zy_, zx_
            return {"A": a_ * 1e-4, "I": ix_ * 1e-8, "S": zx_ * 1e-6, "kg_m": kg_, "timber": False,
                    "label": label, "table": True, "Iy": iy_ * 1e-8, "Sy": zy_ * 1e-6}
    if tab and not timber:                        # the maker's table (round corners) over the outline
        a_, i_, z_, kg_ = tab
        k_ = a_ * 1e-4 / A if A else 1.0          # the weak axis from the outline, scaled to the table's area
        return {"A": a_ * 1e-4, "I": i_ * 1e-8, "S": z_ * 1e-6, "kg_m": kg_, "timber": False, "label": label,
                "table": True, "Iy": Iw * k_, "Sy": Sw * k_}
    return {"A": A, "I": Is, "S": Ss, "kg_m": A * (800.0 if timber else 7850.0),
            "timber": timber, "label": label, "Iy": Iw, "Sy": Sw}


#: มอก. 1228 / JIS G 3350 light lipped channels (A cm², Ix cm⁴, Zx cm³, kg/m) — the outline of square
#: corners gave 3–12 % more than the table (9 Dec review)
STEEL_TABLE = {
    "C 75×45×15×2.3": (3.922, 34.9, 9.32, 3.08),
    "C 100×50×20×2.3": (5.172, 80.7, 16.1, 4.06),
    "C 100×50×20×3.2": (7.007, 107.0, 21.3, 5.50),
    "C 125×50×20×3.2": (7.807, 181.0, 29.0, 6.13),
    "C 150×50×20×3.2": (8.607, 280.0, 37.4, 6.76),
    "C 150×65×20×3.2": (9.567, 332.0, 44.3, 7.51),
    # the deeper sizes of the same tables (15 Dec: the shed roof over a 6 m bay needs more than C 150);
    # the outline gives 2–5 % more, as for the sizes above
    "C 200×75×20×3.2": (11.81, 716.0, 71.6, 9.27),
    "C 200×75×25×4.5": (16.67, 990.0, 99.0, 13.1),
    "C 250×75×25×4.5": (18.92, 1690.0, 135.0, 14.9),
}


#: แผ่นสะท้อนความร้อน/กันน้ำรั่วใต้กระเบื้อง (sarking) and a ceiling fixed under the rafters (ฝ้าเอียง + โครงฝ้า),
#: kg/m² — the roof design handout the owner sent 26 Dec (sarking 6 · ฝ้า+โครงฝ้า 25)
SARKING_KG = 6.0
ROOF_CEILING_KG = 25.0


def tile_weight(s) -> float:
    """kg/m² of the covering (on the slope), from its name, plus the solar panels on it (คู่มือ 21 ขั้น
    ขั้นที่ 5: Solar Cell เป็น Dead Load ของแป — and so of every member under it, down to the footings),
    the sarking under the tiles and a ceiling hung under the rafters when the roof has them."""
    return (_covering(s) + float(s.get("solar_kg") or 0.0)
            + (SARKING_KG if s.get("sarking") else 0.0) + (ROOF_CEILING_KG if s.get("roof_ceiling") else 0.0))


def roof_frame_kg(s) -> float:
    """kg/m² of slope of the roof's own steel (or timber) frame: the purlins at their spacing and the
    rafters at theirs (handout 26 Dec: แป 10 · จันทัน 10 กก. — the members under them carry them too)."""
    out = 0.0
    for key, sp in (("purlin", "purlin_sp"), ("rafter", "rafter_sp")):
        try:
            out += section(s[key])["kg_m"] / max(float(s[sp]), 0.1)
        except (KeyError, TypeError, ValueError):
            pass
    return out


def _covering(s) -> float:
    """kg/m² of the covering alone."""
    from core import wanic_catalog as CAT
    name = (CAT.ROOF_TILES.get(s.get("tile", ""), {}) or {}).get("name", "")
    if "เมทัลชีท" in name or "เหล็ก" in name:
        return 6.0
    if "ดินเผา" in name or "เซรามิก" in name:
        return 55.0
    if "คอนกรีต" in name:
        return 54.0                               # กระเบื้องคอนกรีต (handout 26 Dec: 54 กก./ตร.ม.)
    return 20.0                                   # fibre cement and the like


# ---- beams: the continuous-beam solver ---------------------------------------------------

@dataclass
class Span:
    L: float
    w: float                       # uniform load, kg/m (factored)
    P: list = field(default_factory=list)   # point loads (a, kg)
    U: list = field(default_factory=list)   # part-length uniform loads (a, b, kg/m)
    cant: str = ""                 # "L" / "R": a cantilever (free at the outer end)
    #: the same loads unfactored and split: dead (DL) and live (LL), kg/m and
    #: (a, kg) / (a, b, kg/m) — for the load diagram and the reactions per case
    wd: float = 0.0
    wl: float = 0.0
    Pd: list = field(default_factory=list)
    Pl: list = field(default_factory=list)
    Ud: list = field(default_factory=list)
    Ul: list = field(default_factory=list)


@dataclass
class BeamResult:
    spans: list
    xs: list                       # stations along the whole beam (m)
    V: list                        # shear, kg
    M: list                        # moment, kg·m (sagging +)
    reactions: list                # at each support, kg
    Mmax: float = 0.0
    Mmin: float = 0.0
    Vmax: float = 0.0
    supports: list = field(default_factory=list)   # x of each support (m)


def _span_loads(sp):
    """(total, moment about the left end) of a span's loads."""
    tot = sp.w * sp.L + sum(P for _a, P in sp.P) + sum(w * (b - a) for a, b, w in sp.U)
    mom = sp.w * sp.L ** 2 / 2 + sum(P * a for a, P in sp.P) + sum(w * (b - a) * (a + b) / 2 for a, b, w in sp.U)
    return tot, mom


def _fem(sp):
    """Fixed-end moments (left, right) of a span under all its loads; the
    part-length loads by integrating the point-load formula."""
    L = sp.L
    fl = sp.w * L * L / 12.0
    fr = -fl
    pts = list(sp.P)
    for a, b, w in sp.U:
        k = 40
        h = (b - a) / k
        pts += [(a + h * (i + 0.5), w * h) for i in range(k)]
    for a, P in pts:
        b = L - a
        fl += P * a * b * b / (L * L)
        fr -= P * a * a * b / (L * L)
    return fl, fr


def simple_reactions(spans) -> list:
    """The supports' reactions with every inner span simply supported (end moments 0) and each cantilever
    on its own support — the other half of the envelope a column needs where the continuous beam lifts off
    a support (review 23 Dec: −146 and −934 kg taken off the corner columns)."""
    lc = spans[0] if spans and spans[0].cant == "L" else None
    rc = spans[-1] if len(spans) > (1 if lc else 0) and spans[-1].cant == "R" else None
    inner = spans[(1 if lc else 0):(len(spans) - (1 if rc else 0))]
    out = [0.0] * (len(inner) + 1)
    if lc is not None:
        out[0] += _span_loads(lc)[0]
    for i, sp in enumerate(inner):
        tot, mom_r = _span_loads(sp)
        Rr = mom_r / sp.L if sp.L else tot / 2
        out[i] += tot - Rr
        out[i + 1] += Rr
    if rc is not None:
        out[-1] += _span_loads(rc)[0]
    return out


def _shear_moment(sp, x, Rl, ml):
    """V and M at x along a span from its left reaction and end moment."""
    v = Rl - sp.w * x - sum(P for a, P in sp.P if a < x - 1e-9)
    mm = -ml + Rl * x - sp.w * x * x / 2 - sum(P * (x - a) for a, P in sp.P if a < x)
    for a, b, w in sp.U:
        e = min(max(x, a), b)
        if e > a:
            v -= w * (e - a)
            mm -= w * (e - a) * (x - (a + e) / 2)
    return v, mm


def _stations(sp, n) -> list:
    """n+1 stations along a span; two of them meet at each point load so
    the shear diagram steps there (the count stays n+1)."""
    st = [sp.L * k / n for k in range(n + 1)]
    used = set()
    for a, _P in sorted(sp.P):
        if not (0 < a < sp.L) or n < 4:
            continue
        k = min(max(round(a / sp.L * n), 1), n - 2)
        if k in used or k + 1 in used or k - 1 in used:
            continue
        st[k], st[k + 1] = a, a + 1e-6
        used |= {k, k + 1}
    return st


def load_cases(spans: list, fd: float = 1.4, fl: float = 1.7) -> dict:
    """The beam under its dead load alone and its live load alone
    (service), for the load diagram and the reactions per case:
    {"DL": BeamResult, "LL": BeamResult, "fd", "fl"} — {} when the spans
    carry no split (a hand-made Span)."""
    if not any(sp.wd or sp.wl or sp.Pd or sp.Pl or sp.Ud or sp.Ul for sp in spans):
        return {}
    out = {"fd": fd, "fl": fl}
    for key, w_, P_, U_ in (("DL", "wd", "Pd", "Ud"), ("LL", "wl", "Pl", "Ul")):
        out[key] = solve_beam([Span(sp.L, getattr(sp, w_), list(getattr(sp, P_)), list(getattr(sp, U_)), sp.cant)
                               for sp in spans])
    return out


def solve_beam(spans: list, fixed_ends=(False, False), n=24, springs=None) -> BeamResult:
    """A continuous beam over its supports: stiffness method on the
    rotations (supports do not settle); uniform, part-length uniform and
    point loads per span; a first span marked cant "L" or a last one
    marked "R" is a cantilever (its moment is known, it adds no support).
    Returns the shear and moment along it and the support reactions."""
    lc = spans[0] if spans and spans[0].cant == "L" else None
    rc = spans[-1] if len(spans) > (1 if lc else 0) and spans[-1].cant == "R" else None
    inner = spans[(1 if lc else 0):(len(spans) - (1 if rc else 0))]
    k = len(inner)
    fem = [_fem(sp) for sp in inner]
    ndof = k + 1
    K = [[0.0] * ndof for _ in range(ndof)]
    F = [0.0] * ndof
    EI = 1.0
    for i, sp in enumerate(inner):
        L = sp.L
        kk = [[4 * EI / L, 2 * EI / L], [2 * EI / L, 4 * EI / L]]
        for a in range(2):
            for b in range(2):
                K[i + a][i + b] += kk[a][b]
        F[i] -= fem[i][0]
        F[i + 1] -= fem[i][1]
    # the columns at the supports (QuickDesign «MD»: Hardy Cross with the column stiffness): a
    # rotational spring per support, Σ 4·EIc/h in the beam's EI units — the joint then hands
    # its columns k·θ (``res.joint_M``)
    if springs:
        for j in range(min(ndof, len(springs))):
            K[j][j] += float(springs[j] or 0.0)
    # a cantilever hands its support a known moment (hogging Mc)
    Mc_l = Mc_r = 0.0
    if lc is not None:
        tot, mom = _span_loads(lc)
        Mc_l = tot * lc.L - mom                      # about its right (built-in) end
        F[0] += Mc_l
    if rc is not None:
        _tot, mom = _span_loads(rc)
        Mc_r = mom                                   # about its left (built-in) end
        F[ndof - 1] -= Mc_r
    free = [j for j in range(ndof)
            if k and not ((j == 0 and fixed_ends[0] and lc is None) or
                          (j == ndof - 1 and fixed_ends[1] and rc is None))]
    A = [[K[r][c] for c in free] + [F[r]] for r in free]
    m = len(free)
    for c in range(m):
        piv = max(range(c, m), key=lambda r: abs(A[r][c]))
        A[c], A[piv] = A[piv], A[c]
        for r in range(m):
            if r != c and A[c][c]:
                f = A[r][c] / A[c][c]
                A[r] = [A[r][j] - f * A[c][j] for j in range(m + 1)]
    th = [0.0] * ndof
    for idx, j in enumerate(free):
        th[j] = A[idx][m] / A[idx][idx] if A[idx][idx] else 0.0
    xs, V, M = [], [], []
    reactions = [0.0] * ndof
    x0 = 0.0
    supports = []
    if lc is not None:
        tot, _mom = _span_loads(lc)
        for x in _stations(lc, n):
            v, mm = _shear_moment(lc, x, 0.0, 0.0)
            xs.append(x)
            V.append(v)
            M.append(mm)
        reactions[0] += tot
        x0 = lc.L
    for i, sp in enumerate(inner):
        L = sp.L
        ml = fem[i][0] + 4 * EI / L * th[i] + 2 * EI / L * th[i + 1]     # end moments
        mr = fem[i][1] + 2 * EI / L * th[i] + 4 * EI / L * th[i + 1]
        tot, mom_r = _span_loads(sp)
        Rr = (mom_r - ml - mr) / L
        Rl = tot - Rr
        reactions[i] += Rl
        reactions[i + 1] += Rr
        supports.append(x0)
        for x in _stations(sp, n):
            v, mm = _shear_moment(sp, x, Rl, ml)
            xs.append(x0 + x)
            V.append(v)
            M.append(mm)
        x0 += L
    supports.append(x0)
    if rc is not None:
        tot, _mom = _span_loads(rc)
        reactions[-1] += tot
        for x in _stations(rc, n):
            v, mm = _shear_moment(rc, x, tot, Mc_r)
            xs.append(x0 + x)
            V.append(v)
            M.append(mm)
    out = BeamResult(spans, xs, V, M, reactions, max(M) if M else 0.0, min(M) if M else 0.0,
                     max((abs(v) for v in V), default=0.0), supports)
    out.joint_M = [float((springs[j] if springs and j < len(springs) else 0.0) or 0.0) * th[j]
                   for j in range(ndof)]
    return out


# ---- RC section design (SDM / WSD) ---------------------------------------------------------

beam_depth = R.beam_depth


# ---- WSD (หน่วยแรงใช้งาน): k, j, R of the real section — the course method (fc = 0.375 fc′ by the owner,
# n = Es/Ec, k = 1/(1 + fs/(n·fc)), j = 1 − k/3, R = ½·fc·k·j; Mc = R·b·d²), 9 Dec course review

def wsd_kjr(fc: float, fs: float, qc: bool = True) -> tuple:
    """(n, k, j, R ksc) of a WSD section for fc′ ``fc`` and the steel stress ``fs``."""
    n = 2.04e6 / (15100.0 * math.sqrt(max(fc, 1.0)))
    fcw = wsd_fc(fc, qc)
    k = 1.0 / (1.0 + fs / (n * fcw))
    j = 1.0 - k / 3.0
    return n, k, j, 0.5 * fcw * k * j


def wsd_moment(As: float, Asc: float, fs: float, b_cm: float, d_cm: float, dp_cm: float, fc: float,
               qc: bool = True) -> float:
    """Allowable moment (kg·cm) of a WSD section: tension steel As (cm²) at its real j while the
    concrete holds (M ≤ Mc = Rbd²); past Mc the extra tension steel works only with the compression
    steel Asc at fs′ = 2fs(k − d′/d)/(1 − k) ≤ fs — a doubly reinforced beam."""
    if As <= 0 or d_cm <= 0:
        return 0.0
    _n, k, j, Rr = wsd_kjr(fc, fs, qc)
    Mc = Rr * b_cm * d_cm * d_cm
    As1 = Mc / (fs * j * d_cm)
    if As <= As1:
        return As * fs * j * d_cm
    kp = k - dp_cm / d_cm
    fsc = min(2.0 * fs * kp / (1.0 - k), fs) if kp > 0 else 0.0
    return Mc + min((As - As1) * fs, Asc * fsc) * max(d_cm - dp_cm, 0.0)


def wsd_mc(fc: float, fs: float, b_cm: float, d_cm: float, qc: bool = True) -> float:
    """Mc = R·b·d² (kg·cm) — the moment the concrete alone holds at the balanced steel."""
    return wsd_kjr(fc, fs, qc)[3] * b_cm * d_cm * d_cm


def wsd_j(fc: float, fs: float, qc: bool = True) -> float:
    return wsd_kjr(fc, fs, qc)[2]


def rho_bal(fc: float, fy: float) -> float:
    """ρb of a rectangular section (ACI 318 / วสท.), β1 = 0.85 to 280 ksc, less 0.05 per 70 ksc."""
    b1 = max(0.65, min(0.85, 0.85 - 0.05 * (fc - 280.0) / 70.0))
    return 0.85 * b1 * fc / fy * 6120.0 / (6120.0 + fy)


def need_as(M, b, d, fy, fc, method):
    """Tension steel, cm², for M (kg·m) on b, d (m); inf when the section cannot take it
    (SDM over 0.75ρb, WSD over Mc = Rbd²)."""
    if M <= 0:
        return 0.0
    if method == "SDM":
        Rn = M * 100 / (0.9 * b * 100 * (d * 100) ** 2)
        disc = 1 - 2 * Rn / (0.85 * fc)
        if disc <= 0:
            return float("inf")
        rho = 0.85 * fc / fy * (1 - math.sqrt(disc))
        if rho > 0.75 * rho_bal(fc, fy):
            return float("inf")
        return rho * b * 100 * d * 100
    fs = wsd_fs(fy)
    n = 2.04e6 / (15100 * math.sqrt(fc))
    k = 1 / (1 + fs / (n * wsd_fc(fc)))
    Mc = 0.5 * wsd_fc(fc) * k * (1 - k / 3) * b * 100 * (d * 100) ** 2 / 100
    if M > Mc:
        return float("inf")
    return M * 100 / (fs * (1 - k / 3) * d * 100)


def beam_as_min(As_req, b, d, fy, fc):
    """ACI 318 10.5 / วสท. (รายการคำนวณจริง ไม้ขาว p.55 «14/fy»): As,min = max(0.8√fc′, 14)/fy·bw·d, cm²,
    except that 4/3 of the steel the moment needs is enough (10.5.3); 0 where no moment."""
    if As_req <= 0:
        return 0.0
    amin = max(0.8 * math.sqrt(fc), 14.0) / fy * b * 100 * d * 100
    return min(amin, 4.0 / 3.0 * As_req)


def stir_smax(Vu, cap, fc, bw, b_):
    """The stirrup spacing limit, m (ACI 11.4.5 / วสท.): d/2 ≤ 60 cm, d/4 ≤ 30 cm where Vs > 1.1√fc′·bw·d;
    None where Vu ≤ φVc/2 (no stirrups needed by the shear)."""
    d = cap["d"]
    if Vu <= 0.5 * cap["Vc"]:
        return None
    ph = phi(b_, "shear") if b_["method"] == "SDM" else 1.0
    vs = (Vu - cap["Vc"]) / ph
    if vs > 1.1 * math.sqrt(fc) * bw * 100 * d * 100:
        return min(d / 4, 0.30)
    return min(d / 2, 0.60)


def beam_capacity(spec: dict, b_: dict, fc: float) -> dict:
    """φMn for the bottom and top bars, φVn with the stirrups, kg·m / kg.

    SDM: the tension steel counts up to 0.75 ρb (the section stays under-reinforced -- more steel
    gives no more strength, ``over`` notes it); Vs ≤ 2.1 √fc′ bw d (ACI 11.5.6.9)."""
    bw = float(spec["b"])
    d = beam_depth(spec)
    out = {"over": []}
    for key in ("bot", "top"):
        bar = R.parse_bar(spec.get(key))
        if not bar or not bar.n:
            out[key] = 0.0
            continue
        As = bar.n * bar.area                       # cm²
        fy = fy_of(bar, b_)
        if b_["method"] == "SDM":
            amax = 0.75 * rho_bal(fc, fy) * bw * 100 * d * 100
            if As > amax:
                out["over"].append(key)
                As = amax
            a = As * fy / (0.85 * fc * bw * 100)    # cm
            Mn = As * fy * (d * 100 - a / 2) / 100  # kg·m
            out[key] = phi(b_, "flex") * Mn
        else:                                       # WSD: fs by ประกาศ มท. 2567 (wsd_fs), real k j, Mc = Rbd² (+ As′)
            other = R.parse_bar(spec.get("top" if key == "bot" else "bot"))
            Asc = other.n * other.area if other and other.n else 0.0
            dp = max(float(spec.get("h", 0.4) or 0.4) - d, 0.03)
            out[key] = wsd_moment(As, Asc, fs_of(bar, b_), bw * 100, d * 100, dp * 100, fc, b_.get("qc", True)) / 100
            out.setdefault("Mc", wsd_mc(fc, fs_of(bar, b_), bw * 100, d * 100, b_.get("qc", True)) / 100)
    st = R.parse_bar(spec.get("stir"))
    vc = (0.53 if b_["method"] == "SDM" else 0.29) * math.sqrt(fc) * bw * 100 * d * 100
    vs = 0.0
    if st and st.s:
        vs = 2 * st.area * (fy_of(st, b_) if b_["method"] == "SDM" else fs_of(st, b_)) * d * 100 / (st.s * 100)
        if b_["method"] == "SDM":
            vs = min(vs, 2.1 * math.sqrt(fc) * bw * 100 * d * 100)
        else:                                       # WSD: v = vc + vs ≤ 1.32 √fc′ (the section's limit)
            vs = min(vs, (1.32 - 0.29) * math.sqrt(fc) * bw * 100 * d * 100)
        # Av ≥ 3.5·bw·s/fy where the shear passes half of Vc (ACI 11.5.5 / วสท.)
        out["Av"], out["Av_min"] = 2 * st.area, 3.5 * bw * 100 * st.s * 100 / fy_of(st, b_)
    out["V"] = (phi(b_, "shear") if b_["method"] == "SDM" else 1.0) * (vc + vs)
    out["Vc"] = (phi(b_, "shear") if b_["method"] == "SDM" else 1.0) * vc
    out["d"] = d
    return out


def pile_offset_over(pts: list, dev: float = 0.075) -> float:
    """กฎกระทรวงฐานราก 2566 ข้อ 28: one pile driven ``dev`` off its place (each pile, both ways, both axes);
    the rigid cap's pile loads under the column at the origin, P_i = P/n·(1 + n·(−x̄)(x_i − x̄)/Σ(x − x̄)²)
    per axis — returns the worst pile's extra share of P/n (0.10 = 10 %)."""
    n = len(pts)
    worst = 0.0
    # an axis along which the piles stand in one line carries no moment across it — the ground beams
    # take that one (ข้อ 28 วรรคสอง); only the axes the group spans are checked
    axes = [a for a in (0, 1) if max(p_[a] for p_ in pts) - min(p_[a] for p_ in pts) > 1e-6]
    for k in range(n):
        for ax in axes:
            for sgn in (-1.0, 1.0):
                q = [list(p_) for p_ in pts]
                q[k][ax] += sgn * dev
                f = 1.0
                for a in axes:
                    m = sum(p_[a] for p_ in q) / n
                    I_ = sum((p_[a] - m) ** 2 for p_ in q)
                    if I_ > 1e-9:
                        f_a = max(1 + n * (-m) * (p_[a] - m) / I_ for p_ in q)
                        f = max(f, f_a)
                worst = max(worst, f - 1.0)
    return worst


def punch_vc(fc: float, b0: float, d: float, ph: float, sdm: bool, beta: float = 1.0, alpha: float = 40.0):
    """Two-way (punching) shear strength, ACI 318-05 11.12.2.1 (318-19 22.6.5.2) in kg with b0, d in m —
    the least of (a) 0.53(1 + 2/βc)√fc′·b0·d, (b) 0.27(αs·d/b0 + 2)√fc′·b0·d and (c) 1.06√fc′·b0·d; βc the
    long/short side of the column or pile, αs 40 inside / 30 at an edge / 20 at a corner (the AFES sheet
    5.4–5.5 of the real set). WSD takes half (0.53√fc′, วสท. WSD). Returns (φVc, (φVc1, φVc2, φVc3))."""
    base = math.sqrt(max(fc, 0.0)) * b0 * 100 * d * 100
    k = ph * (1.0 if sdm else 0.5)
    v1 = 0.53 * (1 + 2 / max(beta, 1.0)) * base
    v2 = 0.27 * (alpha * d / b0 + 2) * base if b0 > 0 else v1
    v3 = 1.06 * base
    vs = (k * v1, k * v2, k * v3)
    return min(vs), vs


def crit_b0(px: float, py: float, side: float, w: float, l: float) -> tuple:
    """The punching perimeter of a ``side`` square centred at (px, py) on a w × l footing centred at the
    origin: only the sides inside the footing count (AFES 5.4.2 / 5.5.2 clip b0 at the edges). Returns
    (b0, sides inside, αs 40/30/20)."""
    h = side / 2
    x0, x1 = max(px - h, -w / 2), min(px + h, w / 2)
    y0, y1 = max(py - h, -l / 2), min(py + h, l / 2)
    sides = [(px - h > -w / 2, y1 - y0), (px + h < w / 2, y1 - y0),
             (py - h > -l / 2, x1 - x0), (py + h < l / 2, x1 - x0)]
    b0 = sum(max(ln, 0.0) for inside, ln in sides if inside)
    n_in = sum(1 for inside, _ln in sides if inside)
    return b0, n_in, {4: 40, 3: 30}.get(n_in, 20)


def pile_punch(pts, pb: float, d: float, w: float, l: float, Pp: float, fc: float, ph: float, sdm: bool) -> dict:
    """Punching of each pile up through the cap (AFES 5.5 Pile Punching Shear): the critical square
    (pile + d) round the pile, clipped by the cap's edges — only the sides inside the cap count in b0, αs
    40 / 30 / 20 for 4 / 3 / 2 sides; Vu the whole pile reaction. Returns the worst pile."""
    worst = {"Vu": 0.0, "Vc": 0.0, "b0": 0.0, "alpha": 40, "r": 0.0, "eq": (0.0, 0.0, 0.0), "at": (0.0, 0.0)}
    for px, py in pts:
        b0, n_in, alpha = crit_b0(px, py, pb + d, w, l)
        if n_in < 2 or b0 <= 0:
            continue                                   # a pile at the edge cut off: one-way shear governs
        vc, eq = punch_vc(fc, b0, d, ph, sdm, 1.0, alpha)
        r = Pp / vc if vc else 9.9
        if r >= worst["r"]:
            worst = {"Vu": Pp, "Vc": vc, "b0": b0, "alpha": alpha, "r": r, "eq": eq, "at": (px, py)}
    return worst


def mesh_need(Mu: float, width: float, d: float, t: float, bar, b_: dict, fc: float) -> tuple:
    """The mesh across ``width`` (m) for Mu (kg·m): As by analysis, the least steel min(14/fy·bd, 4/3·As)
    (ACI 10.5.3) and never under the shrinkage steel 0.0018·b·t (ACI 7.12.2). Returns (As_req, As2, As3,
    As4, As_t, As) in cm²."""
    if b_["method"] == "SDM":
        fy = fy_of(bar, b_)
        Rn = Mu * 100 / (phi(b_, "flex") * width * 100 * (d * 100) ** 2) if Mu else 0.0
        disc = 1 - 2 * Rn / (0.85 * fc)
        a2 = float("inf") if disc <= 0 else 0.85 * fc / fy * (1 - math.sqrt(disc)) * width * 100 * d * 100
    else:
        fs = fs_of(bar, b_)
        a2 = Mu * 100 / (fs * wsd_j(fc, fs, b_.get("qc", True)) * d * 100)
    a3 = 1.333 * a2
    a4 = 14.0 / fy_of(bar, b_) * width * 100 * d * 100
    at = 0.0018 * width * 100 * t * 100
    As = a2 if not math.isfinite(a2) else max(min(a4, a3), a2, at)
    return a2, a3, a4, at, As


def pile_cap_struct(spec: dict, Pu: float, c: float, b_: dict, fc: float, pile_b: float) -> dict:
    """The cap on piles (course, Lessons 16–17): each pile hands Pu/n up; the moment at the stump face
    M = Σ P·L₀ (L₀ pile centre → face); one-way shear at d from the face and punching at d/2 take a pile
    whole when outside the section, none inside, and (x + b/2)/b of it across (the course's (x + 15)/30
    for a 30 cm pile); bond u = 3.23√fc′/D; the cap at least twice the pile thick; one pile: the cap is a
    short column — its mesh ≥ 0.5 % of the section."""
    n = int(float(spec.get("piles") or 0))
    w, l, t = (float(spec.get(k, 0) or 0) for k in ("w", "l", "t"))
    bar = R.parse_bar(spec.get("bars"))
    d = t - R.mesh_bottom_cover(spec) - (bar.d / 1000 if bar else 0.012)    # on the pile heads (ข้อ 22)
    z = {"Mu": 0.0, "As": 0.0, "need": 0, "nbar": 0, "V1": 0.0, "Vc1": 0.0, "V2": 0.0, "Vc2": 0.0,
         "bar": bar, "d": d, "r": 9.9, "extra": []}
    if n <= 0 or w <= 0 or l <= 0 or d <= 0:
        return z
    pts = B.pile_points({**spec, "w": w, "l": l, "piles": n}, 0.0, 0.0)
    Pp = Pu / n
    sdm = b_["method"] == "SDM"
    ph = phi(b_, "shear") if sdm else 1.0
    pb = max(pile_b, 0.05)

    def frac(x, crit):                       # the share of a pile (centre x) beyond the section at crit
        return min(max((x - crit) / pb + 0.5, 0.0), 1.0)
    Mu = V1 = 0.0
    width = l
    axes = []
    for ax in (0, 1):                        # both directions; the worse governs
        # the piles on each side of the column separately (the larger side)
        M_ = max(sum(Pp * (p_[ax] - c / 2) for p_ in pts if p_[ax] > c / 2 + 1e-9),
                 sum(Pp * (-p_[ax] - c / 2) for p_ in pts if -p_[ax] > c / 2 + 1e-9), 0.0)
        V_ = max(sum(Pp * frac(p_[ax], c / 2 + d) for p_ in pts),
                 sum(Pp * frac(-p_[ax], c / 2 + d) for p_ in pts))
        axes.append((M_, l if ax == 0 else w))
        if M_ > Mu:
            Mu, width = M_, (l if ax == 0 else w)
        V1 = max(V1, V_)
    fy = fy_of(bar, b_)
    if sdm:
        Rn = Mu * 100 / (phi(b_, "flex") * width * 100 * (d * 100) ** 2) if Mu else 0.0
        disc = 1 - 2 * Rn / (0.85 * fc)
        As = float("inf") if disc <= 0 else 0.85 * fc / fy * (1 - math.sqrt(disc)) * width * 100 * d * 100
    else:
        fs = fs_of(bar, b_)
        Mc = wsd_mc(fc, fs, width * 100, d * 100, b_.get("qc", True)) / 100
        As = float("inf") if Mu > Mc else Mu * 100 / (fs * wsd_j(fc, fs, b_.get("qc", True)) * d * 100)
    if math.isfinite(As):
        As = max(min(14.0 / fy * width * 100 * d * 100, 1.34 * As), As, 0.0018 * width * 100 * t * 100)
    need = math.ceil(As / bar.area) if bar and math.isfinite(As) else 999
    nbar = R.mesh_count(width, bar.s) if bar and bar.s else need
    vf = 0.53 if sdm else 0.29
    Vc1 = ph * vf * math.sqrt(fc) * width * 100 * d * 100
    cr = c / 2 + d / 2
    V2 = sum(Pp * max(frac(abs(p_[0]), cr), frac(abs(p_[1]), cr)) for p_ in pts)
    b0, _n_in, al_ = crit_b0(0.0, 0.0, c + d, w, l)          # clipped at the cap's edges (AFES 5.4.2)
    Vc2 = punch_vc(fc, b0, d, ph, sdm, 1.0, al_)[0] if b0 > 0 else 0.0
    pp_ = pile_punch(pts, pb, d, w, l, Pp, fc, ph, sdm)
    Vface = max(sum(Pp for p_ in pts if p_[0] > c / 2 + 1e-9), sum(Pp for p_ in pts if p_[1] > c / 2 + 1e-9))
    bd = bond(bar, b_, fc, Vface, d, nbar, max(w, l) / 2 - c / 2 - R.COVER["footing"]) \
        if n > 1 else bond(None, b_, fc, 0.0, d, 0, 0.0)
    # F1 on one pile: the cap as thick as twice the pile (course, Lesson 16); a cap on 2 piles or more ≥ 35 cm
    t_min = 2 * pile_b if n == 1 else 0.35
    r_t = t_min / t if t else 9.9
    extra = [f"ฐานหนา {t * 100:.0f} ซม. ≥ " + (f"2 เท่าหน้าตัดเข็ม {t_min * 100:.0f} ซม." if n == 1
                                               else "35 ซม. (ฐานรากเข็มกลุ่ม)")
             + ("" if r_t <= 1 + 1e-9 else " — ไม่ผ่าน เพิ่มความหนาฐาน"),
             f"แรงต่อเข็ม P = {Pp:,.0f} กก. · M = ΣP·L₀ ที่ขอบตอม่อ = {Mu:,.0f} กก.-ม."]
    r_sc = 0.0
    if n == 1:
        # one pile (course, Lesson 16): the cap is a short column on it — Ag its plan, Ast the mesh both ways,
        # P = 0.85·Ag·(0.25fc′ + fs·ρg) (SDM: 0.80φ(0.85fc′(Ag − Ast) + fy·Ast)); ρg ≥ 0.5 % advised
        Ag = w * l * 1e4
        Ast = 2 * nbar * (bar.area if bar else 0.0)
        rg = Ast / Ag if Ag else 0.0
        if sdm:
            Psc = 0.80 * phi(b_, "tied") * (0.85 * fc * (Ag - Ast) + fy * Ast)
        else:
            Psc = 0.85 * Ag * (0.25 * fc + wsd_fs_col(fy_of(bar, b_)) * rg)
        r_sc = Pu / Psc if Psc else 9.9
        extra.append(f"เข็มต้นเดียว: ตรวจฐานแบบเสาสั้น P ยอมให้ {Psc:,.0f} กก. · ρg = {rg * 100:.2f} %"
                     + (" (ACI แนะนำ ≥ 0.5 % — ควรเสริมตะแกรงบนเพิ่ม)" if rg < 0.005 else " ≥ 0.5 %"))
    # กฎกระทรวงฐานราก 2566 ข้อ 22 (2): the concrete beside the edge pile at least half the pile
    side = min(min(w / 2 - abs(p_[0]), l / 2 - abs(p_[1])) for p_ in pts) - pb / 2
    r_e = (pb / 2) / side if side > 1e-6 else 9.9
    if r_e > 1 + 1e-9:
        extra.append(f"คอนกรีตหุ้มขอบเข็ม {max(side, 0) * 100:.1f} ซม. < ครึ่งหน้าตัดเข็ม {pb * 50:.1f} ซม. "
                     "(กฎกระทรวงฐานราก 2566 ข้อ 22) — ขยายฐาน")
    if n > 1:
        # the piles at least 3 × the pile apart, centre to centre (course, Lessons 16–18; กฎกระทรวง ข้อ 21)
        smin = min(math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(pts) for b in pts[i + 1:])
        if smin < 3 * pb - 0.005:
            extra.append(f"ระยะเข็ม {smin:.2f} ม. < 3D = {3 * pb:.2f} ม. — ขยายฐานให้เข็มห่างกันพอ")
        # ข้อ 28: a pile driven 75 mm off its place — the worst pile's load, at most 10 % over the design
        over = pile_offset_over(pts, 0.075)
        extra.append(f"เข็มเยื้องศูนย์ 75 มม. (กฎกระทรวงฐานราก 2566 ข้อ 28): เข็มต้นที่รับมากสุดรับเพิ่ม ≈ "
                     f"{over * 100:.0f} % ของ P/n — ตรวจกับน้ำหนักปลอดภัยของเข็ม × 1.10 ในรายการเสาเข็ม")
    else:
        extra.append(f"เข็มต้นเดียว: เผื่อเข็มเยื้องศูนย์ 75 มม. → M = {Pu * 0.075:,.0f} กก.-ม. ให้คานคอดิน (GB) "
                     "ทั้งสองทิศรับ (กฎกระทรวงฐานราก 2566 ข้อ 28)")
    r_ax = 0.0                                          # both directions (AFES 5.2.2 X and Y)
    if bar and bar.s:
        for M_, wd_ in axes:
            a_ = mesh_need(M_, wd_, d, t, bar, b_, fc)[-1]
            r_ax = max(r_ax, (math.ceil(a_ / bar.area) if math.isfinite(a_) else 999)
                       / max(R.mesh_count(wd_, bar.s), 1))
    if pp_["Vc"]:
        extra.append(f"เฉือนทะลุรอบหัวเข็ม (ACI 11.12.2.1): Vu = {pp_['Vu']:,.0f} ≤ φVc = {pp_['Vc']:,.0f} กก. "
                     f"(b0 {pp_['b0'] * 100:.0f} ซม. αs {pp_['alpha']})"
                     + ("" if pp_["r"] <= 1 + 1e-9 else " — ไม่ผ่าน เพิ่มความหนาฐาน"))
    r_d = B.PILE_CAP_D_MIN / d
    extra.append(f"ความลึกเหนือเหล็กล่าง d = {d * 100:.1f} ซม. {'≥' if r_d <= 1 + 1e-9 else '<'} "
                 f"{B.PILE_CAP_D_MIN * 100:.0f} ซม. (ฐานรากบนเสาเข็ม ACI 318 ข้อ 13.4.2.1)"
                 + ("" if r_d <= 1 + 1e-9 else " — ไม่ผ่าน เพิ่มความหนาฐาน"))
    named = {"เฉือนทางเดียว": V1 / Vc1 if Vc1 else 9.9, "เฉือนทะลุรอบตอม่อ": V2 / Vc2 if Vc2 and n > 1 else 0.0,
             "เหล็กตะแกรง": need / nbar if nbar else 9.9, "แรงยึดเหนี่ยว": bd["r"],
             f"ความหนาฐาน ≥ {t_min * 100:.0f} ซม.": r_t, "ฐานแบบเสาสั้น": r_sc, "คอนกรีตหุ้มขอบเข็ม": r_e,
             "เฉือนทะลุรอบหัวเข็ม": pp_["r"], "เหล็กตะแกรงสองทิศ": r_ax,
             f"ความลึก d ≥ {B.PILE_CAP_D_MIN * 100:.0f} ซม.": r_d}
    gov = max(named, key=named.get)
    r = named[gov]
    return {"Mu": Mu, "As": As, "need": need, "nbar": nbar, "V1": V1, "Vc1": Vc1, "V2": V2, "Vc2": Vc2,
            "bar": bar, "d": d, "r": r, "bond": bd, "extra": extra, "r_t": r_t, "Pp": Pp, "pile_punch": pp_,
            "gov": gov}


# ACI 318-19 13.3.1.2 (วสท. ฐานราก): the depth of a footing on soil above its bottom bars at least 150 mm
# (16 Dec: the owner's Japanese house drew CF2 0.04 m thick)
D_MIN_SOIL = 0.15


def combined_struct(f, spec, E, lib, loads, b_, fc) -> dict:
    """ฐานรากร่วมสองเสาบนดิน (10 Dec review: the model checked only the soil of CF1): the footing as a
    beam along the two columns — M+ (bottom, the cantilevers) and M− (top, between the columns) against
    the mesh and the top bars, one-way shear at d and punching at d/2 round each column (wanic_combined)."""
    from core import wanic_combined as CF
    (ax_, ay_), (bx_, by_) = [tuple(n_) for n_ in f["nodes"]]
    along_x = abs(bx_ - ax_) >= abs(by_ - ay_)
    stumps = {(round(s_["x"], 3), round(s_["y"], 3)): s_["mark"] for s_ in E["stumps"]}
    cs = [float(lib.get(stumps.get((round(x_, 3), round(y_, 3))), {}).get("b", 0.2) or 0.2)
          for x_, y_ in ((ax_, ay_), (bx_, by_))]
    w, l, t = (float(spec.get(k, 0) or 0) for k in ("w", "l", "t"))
    L, Bw = (w, l) if along_x else (l, w)
    Pu1, Pu2 = loads.get((round(ax_, 3), round(ay_, 3)), 0.0), loads.get((round(bx_, 3), round(by_, 3)), 0.0)
    ck = CF.check(math.dist((ax_, ay_), (bx_, by_)), math.dist((ax_, ay_), (f["x"], f["y"])), L, Bw, t,
                  Pu1, Pu2, cs[0], cs[1], fc)
    d = ck["d"]
    fy = float(b_.get("fy_db", 4000) or 4000)

    def need(M):                                       # cm², the same rule as the design (wanic_combined)
        return max(M * 100 / (0.9 * fy * 0.9 * d) if M > 0 else 0.0, 0.0018 * Bw * 100 * t * 100)

    def have(txt):
        bar = R.parse_bar(txt or "")
        if bar is None:
            return 0.0, None
        if bar.s:
            return Bw / bar.s * bar.area, bar
        return bar.n * bar.area, bar
    As_b, bar = have(spec.get("bars") if along_x else spec.get("bars_y") or spec.get("bars"))
    As_t, _bt = have(spec.get("top"))
    r_b = need(ck["Mpos"]) / As_b if As_b else 9.9
    # a negative moment worth top bars: not the few kg·m the slicing of the soil load leaves when the
    # resultant sits between the columns (the design adds top bars the same way, from 50 kg·m)
    neg = ck["Mneg"] > max(50.0, 0.05 * ck["Mpos"])
    r_t = (need(ck["Mneg"]) / As_t if As_t else 9.9) if neg else 0.0
    extra = [f"ความลึกเหนือเหล็กล่าง d = {d:.1f} ซม. {'≥' if d >= D_MIN_SOIL * 100 - 1e-6 else '<'} "
             f"{D_MIN_SOIL * 100:.0f} ซม. (ACI 318 ข้อ 13.3.1.2)",
             f"ฐานรากร่วม: M+ {ck['Mpos']:,.0f} กก.-ม. (เหล็กล่าง ต้องการ {need(ck['Mpos']):.2f} มี {As_b:.2f} ซม.²)"
             + (f" · M− {ck['Mneg']:,.0f} กก.-ม. ระหว่างเสา (เหล็กบน {spec.get('top') or 'ไม่มี'}: ต้องการ "
                f"{need(ck['Mneg']):.2f} มี {As_t:.2f} ซม.²)" if neg else " · ไม่มีโมเมนต์ลบระหว่างเสา")]
    nbar = int(round(As_b / bar.area)) if bar else 0
    return {"Mu": max(ck["Mpos"], ck["Mneg"]), "As": need(max(ck["Mpos"], ck["Mneg"])), "need": nbar,
            "nbar": nbar, "V1": ck["V1"], "Vc1": ck["Vc1"], "V2": ck["V2"], "Vc2": ck["Vc2"], "bar": bar,
            "d": d / 100, "r": max(ck["V1"] / ck["Vc1"] if ck["Vc1"] else 9.9,
                                   ck["V2"] / ck["Vc2"] if ck["Vc2"] else 9.9, r_b, r_t,
                                   D_MIN_SOIL * 100 / d if d > 0 else 9.9),
            "bond": {"r": 0.0}, "extra": extra, "r_t": r_t}


def pile_weight(spec: dict, data, b_) -> float:
    """kg: the piles' own weight under a cap (they hang on it when the column pulls up)."""
    from core import wanic_pile as PL
    try:
        c = PL.capacity(PL.types_of(data, b_)[PL.type_of_spec(spec)])
        sec = PL.SECTIONS.get(PL.types_of(data, b_)[PL.type_of_spec(spec)].get("section"), PL.SECTIONS["I18"])
        return int(spec.get("piles") or 0) * float(sec[3]) * float(c.get("len") or 6.0) * 2400.0
    except Exception:                                   # noqa: BLE001
        return 0.0


def footing_struct(spec: dict, Pu: float, c: float, b_: dict, fc: float, pile_b: Optional[float] = None) -> dict:
    """The slab of a single square/rectangular footing under a column ``c`` wide, factored load Pu (kg):
    bending at the column face, one-way shear at d, punching at d/2 (ACI 318 / วสท.) -- the one formula
    of the calculation (pass/fail in the model) and the calc book's footing card (a 9 Dec review: the
    model checked the soil only). Returns Mu, As, need, nbar, V1, Vc1, V2, Vc2 and ``r`` the largest use."""
    if int(float(spec.get("piles") or 0)) > 0:          # a cap on piles: the piles' reactions (course)
        return pile_cap_struct(spec, Pu, c, b_, fc,
                               float(pile_b if pile_b is not None else spec.get("pile_b") or 0.18))
    w, l, t = (float(spec.get(k, 0) or 0) for k in ("w", "l", "t"))
    A = w * l
    bar = R.parse_bar(spec.get("bars"))
    d = t - R.COVER["footing"] - (bar.d / 1000 if bar else 0.012)
    if A <= 0 or d <= 0:
        return {"Mu": 0.0, "As": 0.0, "need": 0, "nbar": 0, "V1": 0.0, "Vc1": 0.0, "V2": 0.0, "Vc2": 0.0,
                "bar": bar, "d": d, "r": 9.9}
    qu = Pu / A                                               # net factored upward pressure
    arm = (max(w, l) - c) / 2
    Mu = qu * min(w, l) * arm * arm / 2                       # kg·m across the full width
    if b_["method"] == "SDM":
        fy = fy_of(bar, b_)
        Rn = Mu * 100 / (phi(b_, "flex") * min(w, l) * 100 * (d * 100) ** 2)
        disc = 1 - 2 * Rn / (0.85 * fc)
        As = float("inf") if disc <= 0 else 0.85 * fc / fy * (1 - math.sqrt(disc)) * min(w, l) * 100 * d * 100
    else:
        As = Mu * 100 / (fs_of(bar, b_) * wsd_j(fc, fs_of(bar, b_), b_.get("qc", True)) * d * 100)
    # the least steel (course, Lesson 15): As,min = min(14/fy·bd, 1.34·As) for bending, never under the
    # shrinkage steel 0.0018·b·t
    if math.isfinite(As):
        As = max(min(14.0 / fy_of(bar, b_) * min(w, l) * 100 * d * 100, 1.34 * As), As,
                 0.0018 * min(w, l) * 100 * t * 100)
    need = math.ceil(As / bar.area) if bar and math.isfinite(As) else 999
    nbar = R.mesh_count(min(w, l), bar.s) if bar and bar.s else need
    ph = phi(b_, "shear") if b_["method"] == "SDM" else 1.0
    vf = 0.53 if b_["method"] == "SDM" else 0.29
    V1 = qu * min(w, l) * max(arm - d, 0.0)
    Vc1 = ph * vf * math.sqrt(fc) * min(w, l) * 100 * d * 100
    b0, _n_in, al_ = crit_b0(0.0, 0.0, c + d, w, l)          # clipped at the footing's edges (AFES 5.4.2)
    V2 = qu * max(A - min(c + d, w) * min(c + d, l), 0.0)
    # punching: the least of ACI 11-33/34/35 (SDM φ 1.06 √fc′ for a square stump · WSD 0.53 √fc′, วสท. WSD)
    Vc2 = punch_vc(fc, b0, d, ph, b_["method"] == "SDM", 1.0, al_)[0] if b0 > 0 else 0.0
    # การยึดเหนี่ยวและระยะฝัง (ตรวจรายการคำนวณตัวอย่าง 9 Dec): the bars must hold the force at the column face
    # (a cap on piles is a strut-and-tie block checked by the pile design — the spread footing only)
    bd = bond(bar, b_, fc, qu * min(w, l) * arm, d, nbar, arm - R.COVER["footing"]) \
        if not int(float(spec.get("piles") or 0)) else bond(None, b_, fc, 0.0, d, 0, 0.0)
    # the other direction (AFES 5.2.2 checks X and Y): the short arm across the long side
    r_y = 0.0
    if abs(w - l) > 1e-6 and bar and bar.s:
        arm_s = (min(w, l) - c) / 2
        My = qu * max(w, l) * arm_s * arm_s / 2
        As_y = mesh_need(My, max(w, l), d, t, bar, b_, fc)[-1]
        need_y = math.ceil(As_y / bar.area) if math.isfinite(As_y) else 999
        nbar_y = R.mesh_count(max(w, l), bar.s)
        r_y = need_y / nbar_y if nbar_y else 9.9
    named = {"เฉือนทางเดียว": V1 / Vc1 if Vc1 else 9.9,
             "เฉือนทะลุ": V2 / Vc2 if Vc2 else (0.0 if V2 <= 0 else 9.9),
             "เหล็กตะแกรง": need / nbar if nbar else 9.9, "แรงยึดเหนี่ยว": bd["r"], "เหล็กตะแกรงด้านสั้น": r_y,
             f"ความลึก d ≥ {D_MIN_SOIL * 100:.0f} ซม.": D_MIN_SOIL / d}
    gov = max(named, key=named.get)
    return {"Mu": Mu, "As": As, "need": need, "nbar": nbar, "V1": V1, "Vc1": Vc1, "V2": V2, "Vc2": Vc2,
            "bar": bar, "d": d, "r": named[gov], "bond": bd, "gov": gov}


def bond(bar, b_: dict, fc: float, V: float, d: float, n: int, avail: float) -> dict:
    """Bond and anchorage of a footing's (or a cantilever's) bars. ``V`` the shear at the column face (kg,
    factored in SDM), ``d`` m, ``n`` bars across, ``avail`` m from the face to the bar's end.

    WSD (ข้อบัญญัติ กทม. 2522 / วสท. WSD): u = 3.23√fc′/D ≤ 35 ksc for deformed bars (1.72√fc′/D ≤ 11 plain);
    Σo ≥ V/(u·j·d); ld = D·fs/(4u).  SDM (วสท. 011008 / ACI 318): flexural bond is not checked;
    ld = 0.06·Ab·fy/√fc′ ≥ 0.0057·D·fy (cm).  A bar too short to develop straight gets a 90° hook,
    which adds 12D of tail (the drawings bend the mat's ends up)."""
    if bar is None or not bar.d or n <= 0:
        return {"u": 0.0, "so_need": 0.0, "so_have": 0.0, "ld": 0.0, "avail": avail, "hook": False, "r": 0.0}
    D = bar.d / 10.0                                              # cm
    sq = math.sqrt(fc)
    plain = bar.kind == "RB"
    if b_["method"] == "SDM":
        fy = fy_of(bar, b_)
        ld = max(0.06 * bar.area * fy / sq, 0.0057 * D * fy)
        u = so_need = 0.0
        so_have = n * math.pi * D
        r_b = 0.0
    else:
        fs = fs_of(bar, b_)
        u = min(1.72 * sq / D, 11.0) if plain else min(3.23 * sq / D, 35.0)
        so_need = V / (u * 0.875 * d * 100) if u and d > 0 else 0.0
        so_have = n * math.pi * D
        ld = D * fs / (4 * u) if u else 0.0
        r_b = so_need / so_have if so_have else 9.9
    av = avail * 100
    hook = ld > av
    r_l = ld / (av + (12 * D if hook else 0.0)) if av > 0 else 9.9
    return {"u": u, "so_need": so_need, "so_have": so_have, "ld": ld, "avail": av, "hook": hook,
            "r": max(r_b, r_l)}


def _wsd_bend(spec: dict, b_: dict, fc: float, Pr: float, Mr: float, t: float, w: float) -> tuple:
    """One axis of the WSD column (ACI 318-63 ch. 14): bending across the side ``t`` (m) of a section
    ``w`` wide, P/R = ``Pr`` kg and M/R = ``Mr`` kg·m. Returns (ratio, how, compression governs?,
    fb/Fb, e, eb) — the ratio fa/Fa + fb/Fb when compression governs, M/Ma when tension does."""
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    bar = R.parse_bar(spec.get("main"))
    nb = bar.n if bar and bar.n else 0
    Ag = b * h * 1e4
    As = nb * (bar.area if bar else 0.0)
    rg = As / Ag if Ag else 0.0
    fy = fy_of(bar, b_)
    m = fy / (0.85 * fc)
    n_ = 2.04e6 / (15100.0 * math.sqrt(fc))
    dp = (R.cover_of(spec, "stump" if spec.get("kind") == "stump" else "column") + 0.006
          + (bar.d if bar else 12) / 2000.0) * 100                                          # cm
    tc = t * 100
    d = tc - dp
    zi = tc / 2 - dp
    n_face = nb // 4 + 1 if nb >= 4 else max(nb // 2, 1)
    As_face = n_face * (bar.area if bar else 0.0)
    I = w * 100 * tc ** 3 / 12.0 + (2 * n_ - 1) * 2 * As_face * zi * zi                  # cm⁴
    c = tc / 2
    Fa, Fb = 0.34 * (1 + rg * m) * fc, 0.45 * fc
    eb = (0.67 * rg * m + 0.17) * d
    e = Mr * 100 / Pr if Pr > 0 else 0.0
    if Mr <= 0:
        return 0.0, "", True, 0.0, e, eb
    fbFb = Mr * 100 * c / I / Fb
    if e <= eb:
        r_m = Pr / Ag / Fa + fbFb
        return (r_m, f"e = {e:.1f} ≤ eb = {eb:.1f} ซม. (แรงอัดควบคุม): fa/Fa + fb/Fb = {r_m:.2f}",
                True, fbFb, e, eb)
    Pb = 1.0 / (1.0 / (Ag * Fa) + eb * c / (I * Fb))
    Mb = Pb * eb / 100
    M0 = 0.40 * As_face * fy * (d - dp) / 100
    Ma = M0 + (Mb - M0) * min(Pr / Pb, 1.0)
    r_m = Mr / Ma if Ma > 0 else 9.9
    return (r_m, f"e = {e:.1f} > eb = {eb:.1f} ซม. (แรงดึงควบคุม): M ≤ M0 + (Mb − M0)P/Pb = {Ma:,.0f} กก.-ม.",
            False, fbFb, e, eb)


def wsd_column_check(spec: dict, b_: dict, fc: float, P: float, M: float, Lu: float,
                     Mxy: tuple | list | None = None, double: bool = False) -> dict:
    """A tied column by WSD (ACI 318-63 ch. 14 as the course teaches it, Lesson 12–14):
    the long-column factor R = 1.07 − 0.008·lu/r ≤ 1 (no sway, single curvature — the safe side; r = t/√12),
    P/R and M/R; the axial load against P = 0.85·Ag·(0.25fc′ + fs·ρg); with a moment, compression governs
    when e ≤ eb = (0.67ρg·m + 0.17)·d → fa/Fa + fb/Fb ≤ 1 with Fa = 0.34(1 + ρg·m)fc′, Fb = 0.45fc′ and
    I of the transformed section ((2n − 1)·As of the bars); past eb tension governs →
    M ≤ M0 + (Mb − M0)·P/Pb, M0 = 0.40·As·fy·(d − d′) of one face.
    ``M`` (the larger beam moment) is checked about the weak axis (the safe side); ``Mxy`` = (from the
    beams along x — across b, from the beams along y — across h) adds the two-axis check of ACI 318-63
    1404: fa/Fa + fbx/Fb + fby/Fb ≤ 1 when compression governs both ways, else the sum of each axis's
    share Mx/Max + My/May (9 Dec «เสารับโมเมนต์สองแกน»). Returns {r, R, lu_r, e, eb, text, cap}."""
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    t, w = min(b, h), max(b, h)                          # bending about the weak axis (the safe side)
    Ag = b * h * 1e4
    rr = t / math.sqrt(12.0)
    lu_r = Lu * 100.0 / (rr * 100.0) if rr else 99.0
    # the course (Lesson 12, no sway): single curvature R = 1.07 − 0.008·lu/r; double curvature — a frame
    # column held by beams at both ends — R = 1.32 − 0.006·lu/r (9 Dec «แก้ให้เสร็จทุกเรื่อง»)
    Rf = min(1.0, 1.32 - 0.006 * lu_r) if double else min(1.0, 1.07 - 0.008 * lu_r)
    cap = column_capacity(spec, b_, fc)
    if Rf <= 0.05 or cap <= 0:
        return {"r": 9.9, "R": Rf, "lu_r": lu_r, "e": 0.0, "eb": 0.0,
                "text": f"lu/r = {lu_r:.0f} — เสายาวเกินไป ต้องขยายหน้าตัด", "cap": cap}
    Pr, Mr = P / Rf, max(M, 0.0) / Rf
    r_ax = Pr / cap
    r_m, how, _c, _f, e, eb = _wsd_bend(spec, b_, fc, Pr, Mr, t, w)
    r_bi, how_bi = 0.0, ""
    if Mxy and min(float(Mxy[0]), float(Mxy[1])) > 1.0:
        rx = _wsd_bend(spec, b_, fc, Pr, float(Mxy[0]) / Rf, b, h)
        ry = _wsd_bend(spec, b_, fc, Pr, float(Mxy[1]) / Rf, h, b)
        if rx[2] and ry[2]:
            bar = R.parse_bar(spec.get("main"))
            rg = (bar.n * bar.area if bar and bar.n else 0.0) / Ag if Ag else 0.0
            Fa = 0.34 * (1 + rg * fy_of(bar, b_) / (0.85 * fc)) * fc
            r_bi = Pr / Ag / Fa + rx[3] + ry[3]
            how_bi = f"สองแกน fa/Fa + fbx/Fb + fby/Fb = {r_bi:.2f}"
        else:
            def share(r_):          # an axis's own share: its bending part only where compression governs
                return r_[3] if r_[2] else r_[0]
            r_bi = share(rx) + share(ry)
            r_bi = max(r_bi, rx[0], ry[0])
            how_bi = f"สองแกน Mx/Max + My/May = {r_bi:.2f}"
        how_bi = (f" · Mx {float(Mxy[0]):,.0f} / My {float(Mxy[1]):,.0f} กก.-ม. → " + how_bi)
    text = (f"lu/r = {lu_r:.0f} → R = {Rf:.2f}" + (" โค้งสองทาง" if double else " โค้งทางเดียว")
            + (" (เสายาว: P/R, M/R)" if Rf < 1 else " (เสาสั้น)")
            + f" · P/R = {Pr:,.0f} / P ยอมให้ {cap:,.0f} กก." + (f" · {how}" if how else "") + how_bi)
    return {"r": max(r_ax, r_m, r_bi), "R": Rf, "lu_r": lu_r, "e": e, "eb": eb, "text": text, "cap": cap}


def pm_mcap(curve: list, Pu: float) -> float:
    """φMn (kg·m) of the interaction curve at the axial load Pu: 0 past the curve's top."""
    best = 0.0
    for (m0, p0), (m1, p1) in zip(curve, curve[1:]):
        lo, hi = min(p0, p1), max(p0, p1)
        if lo - 1e-9 <= Pu <= hi + 1e-9:
            f = 0.0 if abs(p1 - p0) < 1e-12 else (Pu - p0) / (p1 - p0)
            best = max(best, m0 + (m1 - m0) * f)
    return best


def biaxial_ratio(spec: dict, b_: dict, Pu: float, Mx: float, My: float, alpha: float = 1.15) -> float:
    """SDM two-axis check by the load contour (Bresler / PCA, α = 1.15 the safe value for a tied
    column): (Mux/φMnx)^α + (Muy/φMny)^α ≤ 1, φMn at Pu on each axis's own P-M curve; Mx from
    the beams along x (bending across b), My from the beams along y (across h). Returned as the
    ratio (… )^(1/α), comparable with pm_ratio."""
    if Mx <= 0 and My <= 0:
        return 0.0
    cx = pm_curve(spec, b_, depth="b")
    cy = pm_curve(spec, b_, depth="h")
    mx, my = pm_mcap(cx, Pu), pm_mcap(cy, Pu)
    if (Mx > 0 and mx <= 0) or (My > 0 and my <= 0):
        return 9.9
    s_ = (Mx / mx if mx else 0.0) ** alpha + (My / my if my else 0.0) ** alpha
    return s_ ** (1.0 / alpha)


def column_capacity(spec: dict, b_: dict, fc: float) -> float:
    """φPn (kg) of a tied column, axial only (the usual check of a house column)."""
    b, h = float(spec["b"]), float(spec["h"])
    Ag = b * h * 1e4
    bar = R.parse_bar(spec.get("main"))
    Ast = bar.n * bar.area if bar and bar.n else 0.0
    fy = fy_of(bar, b_)
    if b_["method"] == "SDM":
        return 0.80 * phi(b_, "tied") * (0.85 * fc * (Ag - Ast) + fy * Ast)
    return 0.85 * (0.25 * fc * Ag + wsd_fs_col(fy) * Ast)


# ---- slabs: the coefficient method ---------------------------------------------------------

#: วสท./ACI 318-63 Method 2 — the largest short-span coefficient (negative at a
#: continuous edge, positive at mid-span, negative at a discontinuous edge) for
#: m = S/L of 1.0 0.9 0.8 0.7 0.6 0.5, by the number of discontinuous edges.
SLAB_COEF = {
    0: [(0.033, 0.025, 0.0), (0.040, 0.030, 0.0), (0.048, 0.036, 0.0), (0.055, 0.041, 0.0),
        (0.063, 0.047, 0.0), (0.083, 0.062, 0.0)],
    1: [(0.041, 0.031, 0.021), (0.048, 0.036, 0.024), (0.055, 0.041, 0.027), (0.062, 0.047, 0.031),
        (0.069, 0.052, 0.035), (0.085, 0.064, 0.042)],
    2: [(0.049, 0.037, 0.025), (0.057, 0.043, 0.028), (0.064, 0.048, 0.032), (0.071, 0.054, 0.036),
        (0.078, 0.059, 0.039), (0.090, 0.068, 0.045)],
    3: [(0.058, 0.044, 0.029), (0.066, 0.050, 0.033), (0.074, 0.056, 0.037), (0.082, 0.062, 0.041),
        (0.090, 0.068, 0.045), (0.098, 0.074, 0.049)],
    4: [(0.0, 0.050, 0.033), (0.0, 0.057, 0.038), (0.0, 0.064, 0.043), (0.0, 0.072, 0.047),
        (0.0, 0.080, 0.053), (0.0, 0.083, 0.055)],
}


def slab_moment(m: float, disc: int) -> float:
    """The governing coefficient C (M = C w S²) for m = S/L, interpolated."""
    rows = SLAB_COEF[max(0, min(4, disc))]
    ms = [1.0, 0.9, 0.8, 0.7, 0.6, 0.5]
    m = max(0.5, min(1.0, m))
    for i in range(5):
        if ms[i + 1] - 1e-9 <= m <= ms[i] + 1e-9:
            f = (ms[i] - m) / 0.1
            return max(a + (b - a) * f for a, b in zip(rows[i], rows[i + 1]))
    return max(rows[-1])


def discontinuous_edges(rm, rooms) -> int:
    """How many of a room's four edges have no room on the other side."""
    x0, y0, x1, y1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
    n = 0
    for side in ("l", "r", "b", "t"):
        cont = False
        for o in rooms:
            if o is rm:
                continue
            ox0, oy0, ox1, oy1 = o["x"], o["y"], o["x"] + o["w"], o["y"] + o["d"]
            if side in ("l", "r"):
                edge = x0 if side == "l" else x1
                other = ox1 if side == "l" else ox0
                if abs(edge - other) < 1e-6 and min(y1, oy1) - max(y0, oy0) > 0.5 * (y1 - y0):
                    cont = True
            else:
                edge = y0 if side == "b" else y1
                other = oy1 if side == "b" else oy0
                if abs(edge - other) < 1e-6 and min(x1, ox1) - max(x0, ox0) > 0.5 * (x1 - x0):
                    cont = True
        n += 0 if cont else 1
    return n


# ---- columns: axial load and moment (P-M) ---------------------------------------------------

def pm_curve(spec: dict, b_: dict, steps: int = 40, depth: str = "h") -> list:
    """The column's design interaction curve [(φMn kg·m, φPn kg)…] bending
    across ``depth`` ("h", the side along y — a beam along y bends it; "b",
    the side along x — a beam along x): strain compatibility, the bars half
    on each face."""
    b, h = float(spec["b"]), float(spec["h"])
    if depth == "b":
        b, h = h, b
    bar = R.parse_bar(spec.get("main"))
    fc = b_["fc"]
    n_ = bar.n if bar and bar.n else 4
    As1 = (n_ / 2) * (bar.area if bar else 1.13)          # cm², each face
    fy = fy_of(bar, b_)
    Es = 2.04e6
    B_, H_ = b * 100, h * 100
    dp = (R.cover_of(spec, "column") + 0.006 + (bar.d if bar else 12) / 2000.0) * 100
    d = H_ - dp
    beta = 0.85 if fc <= 280 else max(0.65, 0.85 - 0.05 * (fc - 280) / 70)
    Ag, Ast = B_ * H_, 2 * As1
    P0 = 0.85 * fc * (Ag - Ast) + fy * Ast
    pc_, pf_ = phi(b_, "tied"), phi(b_, "flex")
    pts = [(0.0, 0.80 * pc_ * P0)]
    for i in range(1, steps + 1):
        c = H_ * 1.5 * (1 - i / (steps + 1))
        a = min(beta * c, H_)
        Cc = 0.85 * fc * a * B_
        es1 = 0.003 * (c - dp) / c
        es2 = 0.003 * (c - d) / c
        fs1 = max(-fy, min(fy, es1 * Es))
        fs2 = max(-fy, min(fy, es2 * Es))
        Fs1 = As1 * (fs1 - (0.85 * fc if a > dp else 0.0))
        Fs2 = As1 * fs2
        Pn = Cc + Fs1 + Fs2
        Mn = Cc * (H_ / 2 - a / 2) + Fs1 * (H_ / 2 - dp) - Fs2 * (d - H_ / 2)
        et = -es2
        ph = pc_ if et <= 0.002 else (pf_ if et >= 0.005 else pc_ + (pf_ - pc_) * (et - 0.002) / 0.003)
        q = (ph * Mn / 100.0, min(ph * Pn, 0.80 * pc_ * P0))
        if q[1] < 0:                              # into tension: end on the M axis
            m0, p0 = pts[-1]
            f = p0 / (p0 - q[1]) if p0 != q[1] else 0.0
            pts.append((m0 + (q[0] - m0) * f, 0.0))
            break
        pts.append(q)
    if pts[-1][1] > 0:
        pts.append((pts[-1][0], 0.0))
    # into tension (15 Dec: a column the long bay beside a short one pulls up — the check stopped at
    # P = 0 and read 9.9): a straight line to pure tension φ·As·fy (φ 0.90, กฎกระทรวง 2566 ข้อ 8), on the
    # safe side of the true curve
    pts.append((0.0, -phi(b_, "tension") * Ast * fy))
    return pts


def pm_ratio(curve, Mu, Pu) -> float:
    """How far out the point (Mu, Pu) lies along its ray from the origin:
    ≤ 1.0 inside the curve."""
    Mu = abs(Mu)
    if Mu < 1e-9 and abs(Pu) < 1e-9:
        return 0.0
    ang = math.atan2(Pu, Mu)
    best = None
    for (m0, p0), (m1, p1) in zip(curve, curve[1:]):
        a0, a1 = math.atan2(p0, m0), math.atan2(p1, m1)
        lo, hi = min(a0, a1), max(a0, a1)
        if lo - 1e-9 <= ang <= hi + 1e-9:
            f = 0.0 if abs(a1 - a0) < 1e-12 else (ang - a0) / (a1 - a0)
            rm, rp = m0 + (m1 - m0) * f, p0 + (p1 - p0) * f
            r = math.hypot(rm, rp)
            best = r if best is None else max(best, r)
    if not best:
        return 9.9
    return math.hypot(Mu, Pu) / best


@dataclass
class PMResult:
    curve: list
    Mu: float
    Pu: float

# ---- the whole building ------------------------------------------------------------------

@dataclass
class Member:
    group: str                    # "roof" / "slab" / "beam" / "column" / "footing"
    name: str
    demand: str
    capacity: str
    ratio: float                  # demand / capacity (≤ 1.0 passes)
    note: str = ""
    diagram: object = None        # BeamResult for beams and roof members
    #: the load it carries now in plain units (service), the unit, and the
    #: load factor of an added load — for «รับเพิ่มได้อีก» (reserve)
    qty: float = 0.0
    qty_unit: str = ""
    qty_factor: float = 1.0
    #: the load-behaviour picture of a slab / footing (a dict with "kind"),
    #: drawn by wanic_calc_view.draw_any — the beams and columns use ``diagram``
    picture: object = None

    #: the share of the capacity it may use (basis «max_use»; set by analyse)
    limit: float = 1.0
    #: the loads on it, unfactored (owner 17 Dec «DL และ LL … ตามมาตรฐาน และ กฎหมาย กฎกระทรวง»): the dead load
    #: (น้ำหนักบรรทุกคงที่, the unit weights of the loads table) and the live load (น้ำหนักบรรทุกจร, กฎกระทรวง
    #: 2566 ข้อ 11), each with where it comes from
    dl: str = ""
    ll: str = ""
    #: the strength part of ``ratio`` (moment, shear, axial) when ``ratio`` also holds a
    #: serviceability check (deflection, least thickness) — the reserve applies to strength only
    strength: Optional[float] = None

    @property
    def ok(self) -> bool:
        s_ = self.ratio if self.strength is None else self.strength
        return s_ <= self.limit + 1e-9 and self.ratio <= 1.0 + 1e-9

    @property
    def reserve(self) -> float:
        """How much more load (service, in ``qty_unit``) before the member is
        at its capacity; negative = how much it is over. Loads scale linearly
        with the member's forces, so the extra is qty·(1/ratio − 1); a factored
        increment is turned back to service by ``qty_factor``."""
        r_ = self.ratio if self.strength is None else self.strength
        if not self.qty or r_ <= 0:
            return 0.0
        return self.qty * (1.0 / r_ - 1.0) / max(self.qty_factor, 1e-9)

    def reserve_text(self) -> str:
        """In plain words, for someone who does not build."""
        if not self.qty_unit or not self.qty:
            return ""
        r = self.reserve
        unit = self.qty_unit
        nd = 1 if unit.startswith("ตัน") else 0
        r_ = self.ratio if self.strength is None else self.strength
        pct = (1.0 / r_ - 1.0) * 100 if r_ > 0 else 0.0
        if r >= 0:
            if pct > 500:
                return f"รับเพิ่มได้อีกมาก — มากกว่า 5 เท่าของน้ำหนักที่ลงตอนนี้ ({unit})"
            return f"รับเพิ่มได้อีก ≈ {r:,.{nd}f} {unit} (เผื่ออีก {pct:,.0f}%)"
        return f"เกินกำลังอยู่ ≈ {-r:,.{nd}f} {unit} — ต้องแก้ก่อนก่อสร้าง"

    def plain_text(self) -> str:
        """น้ำหนักที่กระทำ กับ น้ำหนักที่รับได้ in one plain sentence, for
        someone who cannot read a calculation: «น้ำหนักที่ลง ≈ 9.9 ตัน ·
        รับได้ ≈ 21.7 ตัน · ใช้กำลังไป 46 % → ผ่าน»."""
        verdict = "ผ่าน" if self.ok else "ไม่ผ่าน — ต้องแก้ก่อนก่อสร้าง"
        pct = self.ratio * 100.0
        r_ = self.ratio if self.strength is None else self.strength
        if self.qty and self.qty_unit and abs(self.qty_factor - 1.0) < 1e-9 and r_ > 0:
            unit = self.qty_unit
            nd = 1 if unit.startswith("ตัน") else 0
            cap = self.qty / r_
            more = (f"รับเพิ่มได้อีก ≈ {cap - self.qty:,.{nd}f}" if self.ok
                    else f"เกินอยู่ ≈ {self.qty - cap:,.{nd}f}")
            gov = (f" (แรง {r_ * 100:,.0f} % · อัตราส่วน {pct:,.0f} % คุมด้วยเกณฑ์อื่นในช่องกำลัง)"
                   if r_ < self.ratio - 1e-6 else "")
            return (f"น้ำหนักที่กระทำ ≈ {self.qty:,.{nd}f} {unit} · รับได้ ≈ {cap:,.{nd}f} {unit} "
                    f"· ใช้กำลังไป {pct:,.0f} %{gov} → {verdict} · {more}")
        tail = self.reserve_text()
        return f"ใช้กำลังไป {pct:,.0f} % ของที่รับได้ → {verdict}" + (f" · {tail}" if tail else "")


def plain(acting: float, capacity: float, unit: str, what: str = "แรงที่กระทำ", nd: int = 1) -> tuple:
    """(text, ok): «what X unit · รับได้ Y unit · ใช้ไป Z % → ผ่าน»."""
    if capacity <= 0:
        return f"{what} {acting:,.{nd}f} {unit} · ยังไม่มีกำลังที่รับได้ (ตรวจขนาด/เหล็ก)", False
    pct = acting / capacity * 100.0
    ok = acting <= capacity * (1 + 1e-9)
    return (f"{what} {acting:,.{nd}f} {unit} · รับได้ {capacity:,.{nd}f} {unit} · ใช้ไป {pct:,.0f} % → "
            + ("ผ่าน" if ok else "ไม่ผ่าน")), ok


#: plain names of the groups, for the owner's summary
GROUP_PLAIN = {"slab": "พื้น", "beam": "คาน", "column": "เสา", "footing": "ฐานราก", "roof": "โครงหลังคา",
               "stair": "บันได", "carport": "โรงจอดรถ", "dome": "โดมคลุมสนาม", "boxing": "ค่ายมวย"}


def reserve_summary(members) -> list:
    """For each kind of member, the weakest one in plain words:
    [(group, text, ok)] — what the building can still take."""
    out = []
    for g in ("slab", "beam", "column", "footing", "roof", "stair", "carport"):
        ms = [m for m in members if m.group == g and m.qty and m.qty_unit]
        if not ms:
            continue
        weak = max(ms, key=lambda m: m.ratio)
        r = weak.reserve
        nd = 1 if weak.qty_unit.startswith("ตัน") else 0
        if weak.ok:
            txt = (f"{GROUP_PLAIN[g]}: ตัวที่รับน้ำหนักมากที่สุด ({weak.name.split(' ·')[0]}) ยังรับเพิ่มได้อีก "
                   f"≈ {r:,.{nd}f} {weak.qty_unit}")
        else:
            bad = sum(1 for m in ms if not m.ok)
            txt = (f"{GROUP_PLAIN[g]}: ไม่ผ่าน {bad} ชิ้น — ตัวที่หนักที่สุด ({weak.name.split(' ·')[0]}) "
                   f"เกินกำลังอยู่ ≈ {-r:,.{nd}f} {weak.qty_unit}")
        out.append((g, txt, weak.ok))
    return out


def _ok_text(r):
    return "ผ่าน" if r <= 1.0 + 1e-9 else "ไม่ผ่าน"


def _simple(L, w, n=24):
    return solve_beam([Span(L, w)], n=n)


def roof_checks(data, b_, out):
    """Purlins, rafters, the ridge and the wall plate, the posts."""
    s = B.settings_of(data)
    if s.get("roof") not in B.ROOF_TYPES:
        return 0.0
    pitch = math.radians(float(s["pitch"]))
    cosp = math.cos(pitch)
    tile = tile_weight(s)
    sp_r = float(s["rafter_sp"])
    sp_p = float(s["purlin_sp"])
    D_, L_ = factors(b_)
    E = b_["e_steel"]
    # the roof load per m² of slope, and the half span (wall to ridge)
    q_slope = tile + b_["ll_roof"] * cosp
    fl = stacked_floors(data)
    rooms = fl[-1]["rooms"] if fl else []
    if not rooms:
        return 0.0
    half = roof_half(rooms, s)
    shed = s.get("roof") == "shed"
    # เพิงหมาแหงน: one slope across the whole width — the rafters run wall plate (อเส) to wall plate, the way
    # the 3-D lays them: along the slope (the drain side), each part of an L or a split minimal set its own
    sinfo = shed_info(s, rooms) if shed else None
    run = sinfo["run"] if shed else half
    if shed:
        half = run / 2
    chain = {}
    for key, th, span, trib, extra in (
            ("purlin", "แป", sp_r, sp_p, 0.0),
            ("rafter", "จันทัน", None, sp_r, 0.0)):
        sec = section(s[key])
        if key == "rafter":
            # wall plate → strut (half way) → ridge: the longer of the two bays
            span = (run / 2) / cosp if s.get("struts", True) else run / cosp
            if shed:
                # a lean-to's rafter runs wall plate to wall plate, held on the inner beam lines' struts
                # (owner 10 Dec) — its span the longest gap; with no inner line, the strut at mid width
                # (when the 3-D has one) holds it on the tie below, the two sharing the load by stiffness
                span = sinfo["span"] / cosp
                a_ = 0.0 if sinfo["inner"] else shed_share(s, b_, run, pitch)
                red_m, red_d = 1 - 1.25 * a_, 1 - a_
        # the rafters also carry the purlins laid on them (handout 26 Dec: แป 10 กก./ตร.ม. on the rafter)
        frame_ = (section(s["purlin"])["kg_m"] / max(sp_p, 0.1)) if key == "rafter" else 0.0
        w = (q_slope + frame_) * trib + sec["kg_m"]            # kg/m along the member (service), gravity
        chain[key] = (w, span, trib)
        # the gravity load split on the slope (ตรวจรายการคำนวณตัวอย่าง 9 Dec): w·cosθ across the slope
        # bends the strong axis, w·sinθ down the slope bends a purlin's weak axis (Wx / Wy, fbx/Fb + fby/Fb);
        # a rafter is held sideways by the purlins, so only its strong axis bends.
        sinp = math.sin(pitch)
        wn, wt = w * cosp, w * sinp
        # the wind pressing on the slope, ข้อบัญญัติ กทม. 2522: P(n) = p·2sinθ / (1 + sin²θ), added across
        # the slope — กฎกระทรวง 2566 ข้อ 6 (WSD): D + 0.75L + 0.75W at the plain allowable stress (the 0.75
        # takes the place of the old one-third increase; review 15 Dec)
        pn = b_["wind"] * 2 * sinp / (1 + sinp * sinp)
        wn_w = wn + pn * trib                                  # service D + L + W (deflection)
        w_d = (tile + frame_) * trib + sec["kg_m"]
        w_c = w_d + 0.75 * (w - w_d)                           # D + 0.75L
        wn_u2, wt_u2 = w_c * cosp + 0.75 * pn * trib, w_c * sinp
        fb = fb_allow(sec, b_)
        cap = fb * 1e4 * sec["S"]                              # kg·m
        weak = key == "purlin"
        fby = fby_allow(sec, b_) if weak else fb
        capy = fby * 1e4 * sec.get("Sy", sec["S"])
        # เหล็กยึดแป (sag rods, handout 26 Dec: every 3.00 m at most, none needed at a rafter / truss): the
        # weak axis spans between the rods
        n_rod = max(int(math.ceil(span / 3.0 - 1e-9)) - 1, 0) if weak else 0
        span_y = span / (n_rod + 1)
        My = wt * span_y * span_y / 8 if weak else 0.0
        rm_, rd_ = (red_m, red_d) if (shed and key == "rafter") else (1.0, 1.0)
        r_g = (wn * span * span / 8 * rm_) / cap + (My / capy if capy and weak else 0.0)
        My_w = wt_u2 * span_y * span_y / 8 if weak else 0.0
        r_w = (wn_u2 * span * span / 8 * rm_) / cap + (My_w / capy if capy and weak else 0.0)
        w_gov = wn_u2 if r_w > r_g else wn
        if rm_ < 1.0:
            # the strut's push up at mid span, 5/8·wL·α (α the tie's share of the stiffness)
            res = solve_beam([Span(span, w_gov, P=[(span / 2, -(1.0 - rd_) * 0.625 * w_gov * span)])])
        else:
            res = _simple(span, w_gov)
        M = res.Mmax
        Ei = b_["e_timber"] if sec["timber"] else E
        defl = 5 * wn_w * span ** 4 / (384 * Ei * 1e4 * sec["I"]) * rd_ if sec["I"] else 1e9
        dv_ = defl_div(b_, key)
        lim = span / dv_
        r_m = max(r_g, r_w) if cap else 9.9
        V_ = max(wn, wn_u2) * span / 2
        # the rafter's eave (handout 26 Dec «จันทันยื่น 1.20 ม.»): a cantilever past the wall plate — its hogging
        # moment w·a²/2 often governs, it lifts the far end, and the wall plate takes w(L + a) less that end
        ov_ = float(s.get("overhang") or 0.0) if key == "rafter" else 0.0
        if key == "rafter" and shed and sinfo:
            ov_ += float(sinfo.get("notch") or 0.0)     # the rafters over an L's open corner (owner 27 Dec)
        a_ov = ov_ / cosp
        eave_txt = ""
        if key == "rafter":
            wg_ = max(wn, wn_u2)
            R_far = max(w * span / 2 - w * a_ov * a_ov / (2 * span), 0.0)
            chain["rafter_R"] = w * (span + a_ov) - R_far          # onto the wall plate (service)
        if a_ov > 1e-6 and cap:
            Mc = wg_ * a_ov * a_ov / 2
            rc_ = Mc / cap
            r_m = max(r_m, rc_)
            V_ = max(V_, wg_ * a_ov, wg_ * (span + a_ov) - wg_ * span / 2 + wg_ * a_ov * a_ov / (2 * span) - wg_ * a_ov)
            Ei_ = b_["e_timber"] if sec["timber"] else E
            d_tip = (wn_w * a_ov * (4 * a_ov * a_ov * span - span ** 3 + 3 * a_ov ** 3) / (24 * Ei_ * 1e4 * sec["I"])
                     if sec["I"] else 1e9)
            lim_tip = 2 * a_ov / defl_div(b_, key)
            r_m = max(r_m, max(d_tip, 0.0) / lim_tip if lim_tip else 0.0)
            eave_txt = (f" · ชายคายื่น {a_ov:.2f} ม.: M− = w·a²/2 = {Mc:,.1f} กก.-ม. ({rc_:.2f}) · แอ่นปลาย "
                        f"{max(d_tip, 0) * 1000:.1f} ≤ {lim_tip * 1000:.1f} มม. (2a/{defl_div(b_, key):g}) · "
                        f"แรงลงอเส {chain['rafter_R']:,.0f} กก.")
        rod_txt = (f" · เหล็กยึดแป RB9 {n_rod} แนว (แกนรองช่วง {span_y:.2f} ม.)" if n_rod else "")
        Va_ = va_allow(sec, b_)
        r = max(r_m, defl / lim if lim else 0.0, V_ / Va_ if Va_ else 0.0)
        res.caps = {"M+": cap, "M-": cap, "lab_M": "Ma = Fb·S", "defl": (defl, lim)}
        if eave_txt:                                  # the eave's cantilever, for a new size to be checked against
            res.caps["eave"] = (a_ov, wg_, wn_w, span, defl_div(b_, key))
        biax = (f" · My = {My:,.1f} กก.-ม. (แกนรอง, w·sinθ {wt:,.1f} กก./ม.)" if weak else "")
        out.append(Member("roof", f"{th} {s[key]}",
                          f"Mx = {M:,.1f} กก.-ม.{biax} · V = {V_:,.0f} กก. · แอ่น {defl * 1000:.1f} มม. (ช่วง {span:.2f} ม.)"
                          + eave_txt + rod_txt,
                          f"Ma = Fb·Sx {cap:,.1f}" + (f" · Fby·Sy {capy:,.1f}" if weak else "")
                          + f" กก.-ม. · Va = 0.6Fy·Aw/Ω {Va_:,.0f} กก. · ยอมให้ {lim * 1000:.1f} มม. (L/{dv_:g})",
                          r, f"น้ำหนัก {w:,.1f} กก./ม. (ASD) · w·cosθ {wn:,.1f} + ลมกด P(n) {pn:,.1f} กก./ตร.ม. "
                             f"× {trib:.2f} ม. · D+L {r_g:.2f} / D+0.75L+0.75W {r_w:.2f}", res,
                          qty=w / trib if trib else 0.0, qty_unit="กก./ตร.ม. ของหลังคา"))
        out[-1].strength = r_m
        out[-1].dl = f"{w_d:,.1f} กก./ม. (มุงหลังคา {tile:g} กก./ตร.ม. × {trib:.2f} ม. + น้ำหนักตัวเอง {sec['kg_m']:,.1f})"
        out[-1].ll = (f"{w - w_d:,.1f} กก./ม. (หลังคา {b_['ll_roof']:g} กก./ตร.ม. กฎกระทรวง 2566 ข้อ 11) · "
                      f"ลม {b_['wind']:g} กก./ตร.ม.")
        # 0.6D + W (กฎกระทรวง 2566 ข้อ 6): the wind's suction on the slope (Cp 0.7) less 0.6 of the
        # covering's weight, at the plain allowable stress (review 15 Dec: was full D with ⅓ more)
        up = 0.7 * b_["wind"] - 0.6 * tile * cosp
        if up > 0:
            ww = up * trib - 0.6 * sec["kg_m"] * cosp
            resw = _simple(span, max(ww, 0.0))
            capw = cap
            resw.caps = {"M+": capw, "M-": capw, "lab_M": "Ma (0.6D + W)"}
            rw = resw.Mmax / capw if capw else 9.9
            out.append(Member("roof", f"{th} {s[key]} — แรงลม (แรงยก)",
                              f"M = {resw.Mmax:,.1f} กก.-ม. (แรงยกสุทธิ {up:,.1f} กก./ตร.ม.)",
                              f"Ma = {capw:,.1f} กก.-ม.", rw,
                              f"0.6D + W: ลม {b_['wind']:g} กก./ตร.ม. × Cp 0.7 − 0.6 × น้ำหนักวัสดุมุง", resw))

    _roof_anchor(s, b_, out, 0.7 * b_["wind"] - 0.6 * tile * cosp, sp_r, run, cosp, rooms)
    out.append(covering_rules(s))
    # below the rafters every member carries the purlins and the rafters too (handout 26 Dec)
    q_slope = q_slope + roof_frame_kg(s)
    _wall_plate(s, b_, out, rooms, chain, cosp, shed, data)
    aisc_rows(s, b_, out)
    if shed:
        # a lean-to has no ridge, no hips and no king posts: the roof's area is all that is left
        _roof_more(data, b_, out, s, rooms, half, q_slope, cosp, pitch, 0.0, 4.0, 1, area_only=True)
        _shed_frame(b_, out, s, run, q_slope / cosp, pitch, sinfo)
        return q_slope / cosp
    # ridge and wall plate: they carry the rafters between the trusses
    sec = section(s["ridge"])
    # วางคู่ (owner, 1 Dec «ตรวจสอบกรณีใช้อกไก่คู่»): two C back to back — twice S, I and the weight
    nd = 2 if (s.get("dbl_ridge") and not sec["timber"]) else 1
    truss = 4.0
    # the rafters of both slopes hand it (q × the quarter span each side) per metre
    w = q_slope / cosp * (half / 2) * 2 / 2 + sec["kg_m"] * nd
    res = _simple(truss, w)
    cap = fb_allow(sec, b_) * 1e4 * sec["S"] * nd
    Ei = b_["e_timber"] if sec["timber"] else E
    defl = 5 * w * truss ** 4 / (384 * Ei * 1e4 * sec["I"] * nd) if sec["I"] else 1e9
    lim = truss / defl_div(b_, "ridge")
    res.caps = {"M+": cap, "M-": cap, "lab_M": "Ma = Fb·S" + (" × 2 (วางคู่)" if nd == 2 else ""), "defl": (defl, lim)}
    r_m = res.Mmax / cap if cap else 9.9
    out.append(Member("roof", f"อกไก่ {s['ridge']}" + (" (วางคู่)" if nd == 2 else " (วางเดี่ยว)"),
                      f"M = {res.Mmax:,.1f} กก.-ม. · แอ่น {defl * 1000:.1f} มม. (ช่วงโครงถัก {truss:.2f} ม.)",
                      f"Ma = {cap:,.1f} กก.-ม. · ยอมให้ {lim * 1000:.1f} มม. (L/{defl_div(b_, 'ridge'):g})",
                      max(r_m, defl / lim if lim else 0.0),
                      ("2 ตัวประกบหลังชนกัน: S และ I เป็น 2 เท่า" if nd == 2 else "ตัวเดียว"), res,
                      qty=w, qty_unit="กก. ต่อเมตรของอกไก่"))
    out[-1].strength = r_m
    _roof_more(data, b_, out, s, rooms, half, q_slope, cosp, pitch, w, truss, nd)
    return q_slope / cosp                                      # kg/m² of plan, service


#: what the roof design handout (owner, 26 Dec) asks of each covering: the least pitch (degrees), the most
#: rafter spacing (m, concrete tiles on battens — 0.80 on ready-made light-gauge battens), the most
#: purlin spacing (m) — a recommendation to read, not a pass / fail of the calculation
COVER_RULES = (
    ("คอนกรีต", 35.0, 1.00, 0.32, "กระเบื้องคอนกรีต: ระแนง @ 0.30 ม. · จันทัน ≤ 1.00 ม. (ระแนงสำเร็จรูป ≤ 0.80 ม.)"),
    ("ลอนคู่", 15.0, None, 1.00, "กระเบื้องลอนคู่ ยาว 1.20 ม. ทับซ้อน 0.20 ม. → แป ≤ 1.00 ม."),
    ("สังกะสี", 15.0, None, 1.50, "สังกะสี: แป ≤ 1.50 ม."),
    ("เหล็กรีดลอน", 5.0, None, 1.50, "เหล็กรีดลอน (เมทัลชีท): แป ≤ 1.50 ม."),
)
#: the least slope a covering is laid at at all (review 27 Dec: a concrete tile on a 10° lean-to) — below it the
#: covering fails; between it and COVER_RULES' slope it is a recommendation only (concrete tiles: the makers'
#: least slope 17° with an underlay; the corrugated sheets and the metal sheet: their own slope above)
COVER_MIN_PITCH = {"คอนกรีต": 17.0}
#: the covering a lean-to too flat for its tiles is changed to («แก้ให้ผ่าน»)
FLAT_COVER = "R7"


def covering_rules(s):
    """One information row: the pitch and spacings against :data:`COVER_RULES`, and the way the C purlins
    face (the open side up the slope, the load passing near the shear centre: less twist)."""
    from core import wanic_catalog as CAT
    name = (CAT.ROOF_TILES.get(s.get("tile", ""), {}) or {}).get("name", "")
    pitch = float(s.get("pitch") or 0.0)
    warn, note = [], "แปเหล็กตัวซี: วางหันด้านเปิดขึ้นทางสันหลังคา ให้แนวแรงผ่านใกล้ shear center — แปบิดตัวน้อย"
    # review 27 Dec: a covering laid outside its maker's slope / spacing leaks or breaks — it fails (it was
    # shown ⚠ yet «ผ่าน 0.00»); the ratio is the worst of slope needed / slope used and spacing used / allowed
    ratio = 0.0
    for key, pmin, rmax, pmax, txt in COVER_RULES:
        if key in name:
            note = txt + " · " + note
            hard = COVER_MIN_PITCH.get(key, pmin)
            if pitch < hard - 1e-6:
                warn.append(f"✗ มุมเอียง {pitch:g}° < {hard:g}° ต่ำสุดที่ผู้ผลิตให้มุงได้ — น้ำฝนย้อนเข้า: เพิ่มมุมเอียง "
                            f"หรือเปลี่ยนวัสดุมุง (เช่น เมทัลชีท ≥ 5°)")
                ratio = max(ratio, hard / max(pitch, 0.1))
            elif pitch < pmin - 1e-6:
                warn.append(f"⚠ มุมเอียง {pitch:g}° < {pmin:g}° ที่แนะนำ (มุงได้ ควรปูแผ่นกันรั่วใต้กระเบื้อง)")
            if rmax and float(s.get("rafter_sp") or 0) > rmax + 1e-6:
                warn.append(f"⚠ จันทัน @{float(s['rafter_sp']):.2f} > {rmax:.2f} ม.")
                ratio = max(ratio, float(s["rafter_sp"]) / rmax)
            if pmax and float(s.get("purlin_sp") or 0) > pmax + 1e-6:
                warn.append(f"⚠ แป/ระแนง @{float(s['purlin_sp']):.2f} > {pmax:.2f} ม.")
                ratio = max(ratio, float(s["purlin_sp"]) / pmax)
            break
    if s.get("purlin_face") == "eave":
        warn.append("⚠ แปหันปากลงทางชายคา — แนะนำหันขึ้นทางสันหลังคา")
    return Member("roof", f"วัสดุมุง {name or '-'} — มุมเอียงและระยะ",
                  f"มุมเอียง {pitch:g}° · จันทัน @{float(s.get('rafter_sp') or 0):.2f} ม. · "
                  f"แป/ระแนง @{float(s.get('purlin_sp') or 0):.2f} ม.",
                  " · ".join(warn) if warn else "ตามที่ผู้ผลิตกำหนด", ratio, note)


#: จุดยึดหลังคา (10 Dec review: the uplift was only stated): the rafter welded to the wall plate (fillet
#: 4 mm both sides, 2 × 50 mm), the wall plate on the column-head plate on 4 J-bolts DB12 (B.HEAD_PLATE)
SEAT_WELD = (0.4, 10.0)                       # fillet leg (cm), total length (cm)
FU_WELD = 4900.0                              # E70xx electrode, kg/cm²


def _roof_anchor(s, b_, out, up, sp_r, run, cosp, rooms):
    """The roof held down against the wind's uplift (0.6D + W, กฎกระทรวง 2566 ข้อ 6, no ⅓ more): the seat of a rafter (its
    weld to the wall plate) and the column head (the J-bolts into the column). ``up`` the net suction on
    the slope (kg/m², may be ≤ 0); the eave also takes the wind pushing up under it (Cp 0.8)."""
    ov = float(s.get("overhang") or 0.0)
    eave = 0.8 * b_["wind"] * sp_r * ov                          # under the overhang
    lift = max(up * sp_r * (run / 2 + ov) / cosp + eave, 0.0)   # kg at one rafter seat: the lower bay + eave
    leg, Lw = SEAT_WELD
    cap_w = 0.3 * FU_WELD * 0.707 * leg * Lw
    out.append(Member("roof", "จุดยึดจันทันกับอะเส — แรงยกจากลม",
                      f"T = {up:,.1f} × {sp_r:.2f} × ({run / 2:.2f} + {ov:.2f}) / cosθ + 0.8 × {b_['wind']:g} × "
                      f"{sp_r:.2f} × {ov:.2f} = {lift:,.0f} กก./จุด",
                      f"เชื่อม {leg * 10:.0f} มม. ยาวรวม {Lw * 10:.0f} มม.: 0.3·Fu·0.707·t·L = {cap_w:,.0f} กก.",
                      lift / cap_w if cap_w else 9.9,
                      "0.6D + W: แรงยกสุทธิ = ลม × Cp 0.7 − 0.6 × น้ำหนักวัสดุมุง · เชื่อมจันทันกับอะเสสองข้าง (เหล็กประกับหางปลา)"))
    hp = B.HEAD_PLATE
    bay = max([max(float(r["w"]), float(r["d"])) for r in rooms] or [4.0])
    n_seat = max(int(math.ceil(bay / sp_r)), 1)
    T = lift * n_seat                                            # every seat between two columns, on one head
    bar = R.parse_bar(hp["bolt"])
    fy = float(b_.get("fy_db") or 4000.0)
    Ta = 0.5 * fy * bar.area * hp["n"]                           # WSD tension (0.6D + W, no ⅓ more)
    ld = max(0.06 * bar.area * fy / math.sqrt(b_["fc"]), 0.0057 * bar.d / 10 * fy, 30.0) / 100   # m, ACI 318-63
    r_ = max(T / Ta if Ta else 9.9, ld / hp["embed"] if hp["embed"] else 9.9)
    out.append(Member("roof", "เพลทหัวเสา + J-bolt — แรงยกจากลม",
                      f"T = {lift:,.0f} × {n_seat} จุด (ช่วงเสา {bay:.2f} ม.) = {T:,.0f} กก./หัวเสา",
                      f"{hp['n']}-{hp['bolt']} × 0.5fy = {Ta:,.0f} กก. · ฝัง {hp['embed']:.2f} ≥ ld {ld:.2f} ม. · "
                      f"ใช้ค่ามากกว่า: T/Ta {T / Ta * 100 if Ta else 0:.0f} % , ld/ฝัง {ld / hp['embed'] * 100 if hp['embed'] else 0:.0f} %",
                      r_, f"เพลท {hp['b'] * 1000:.0f}×{hp['b'] * 1000:.0f}×{hp['t'] * 1000:.0f} มม. "
                      "ไม่หักน้ำหนักอะเสและเสา (ปลอดภัย)", qty=T, qty_unit="กก. แรงยก",
                      strength=T / Ta if Ta else 9.9))


def _aisc_fa(KLr: float, fy: float, E: float) -> float:
    """AISC ASD allowable axial stress (ksc) at a slenderness KL/r."""
    Cc = math.sqrt(2 * math.pi ** 2 * E / fy)
    if KLr <= Cc:
        x = KLr / Cc
        fs = 5 / 3 + 3 * x / 8 - x ** 3 / 8
        return (1 - x * x / 2) * fy / fs
    return 12 * math.pi ** 2 * E / (23 * KLr * KLr)


def aisc_b4(label: str, fy: float, E: float) -> dict | None:
    """AISC 360-16 Table B4.1 — width-to-thickness of each element of a steel section.
    Returns {"els": [(name, λ, λp, λr flexure, λr compression)], "flex": class, "comp": class,
    "kb": the share of 0.6Fy·S the flexure keeps (F3/F7/F8, 1 when compact), "Q": the axial
    reduction (E7), "lam": the governing λ/λr}, or None (timber, round bar…)."""
    if B.is_timber(label):
        return None
    fam, p = B.steel_lookup(label)
    r = math.sqrt(E / fy)
    els = []
    if fam == "lc":                                   # light lipped channel (มอก. 1228)
        t = p["t"]
        els = [("ปีก (ยึดด้วยลิป)", (p["B"] - 2 * t) / t, 1.12 * r, 1.40 * r, 1.40 * r),
               ("เอว", (p["H"] - 2 * t) / t, 3.76 * r, 5.70 * r, 1.49 * r),
               ("ลิป", (p["C"] - t) / t, 0.38 * r, 1.00 * r, 0.56 * r)]
    elif fam in ("c", "h", "i"):                      # hot-rolled channel / H / I
        bf = p["B"] if fam == "c" else p["B"] / 2
        els = [("ปีก", bf / p["tf"], 0.38 * r, 1.00 * r, 0.56 * r),
               ("เอว", (p["H"] - 2 * p["tf"]) / p["tw"], 3.76 * r, 5.70 * r, 1.49 * r)]
    elif fam == "box":                                # HSS (B4.1b case 17/19, B4.1a case 6)
        t = p["t"]
        els = [("ผนังด้านปีก", (p["B"] - 3 * t) / t, 1.12 * r, 1.40 * r, 1.40 * r),
               ("ผนังด้านเอว", (p["H"] - 3 * t) / t, 2.42 * r, 5.70 * r, 1.40 * r)]
    elif fam == "pipe":                               # round HSS (case 20 / case 9)
        els = [("ผนังท่อ D/t", p["D"] / p["t"], 0.07 * E / fy, 0.31 * E / fy, 0.11 * E / fy)]
    elif fam == "l":                                  # single angle (case 12 / case 3)
        els = [("ขา", max(p["A"], p["B"]) / p["t"], 0.54 * r, 0.91 * r, 0.45 * r)]
    if not els:
        return None
    kb, Q, flex, comp, lam = 1.0, 1.0, "compact", "non-slender", 0.0
    for _n, l_, lp, lr, lc in els:
        lam = max(lam, l_ / lr)
        if l_ > lr:                                   # slender: elastic local buckling, continuous at λr
            flex = "slender"
            kb = min(kb, 0.7 * (lr / l_) ** 2)
        elif l_ > lp:
            if flex == "compact":
                flex = "noncompact"
            kb = min(kb, 1 - 0.3 * (l_ - lp) / (lr - lp))     # My → 0.7My (F3-1 / F7-2 on S)
        if l_ > lc:                                   # E7: a slender element in compression
            comp = "slender"
            Q = min(Q, lc / l_)
    return {"els": els, "flex": flex, "comp": comp, "kb": kb, "Q": Q, "lam": lam, "fam": fam}


def fb_allow(sec, b_) -> float:
    """Allowable bending stress, ksc: timber Fb, or steel 0.60Fy (My/Ω, Ω = 1.67) reduced for local
    buckling by AISC 360 Table B4.1 (noncompact/slender flange or web)."""
    if sec["timber"]:
        return b_["fb_timber"]
    a = aisc_b4(sec.get("label", ""), b_["fy_steel"], b_["e_steel"]) if sec.get("label") else None
    return 0.60 * b_["fy_steel"] * (a["kb"] if a else 1.0)


def fby_allow(sec, b_) -> float:
    """Allowable weak-axis bending stress, ksc. AISC 360 F6 (I/H/channels about the minor axis):
    Mn = Fy·Zy ≤ 1.6Fy·Sy — with compact flanges the classic ASD 0.75Fy (AISC ASD F2-1, used by the
    engineer's set ไม้ขาว p.47 for purlins) stays under it; a noncompact/slender flange or any other
    section (box F7, pipe, angle) keeps fb_allow."""
    if sec["timber"]:
        return b_["fb_timber"]
    a = aisc_b4(sec.get("label", ""), b_["fy_steel"], b_["e_steel"]) if sec.get("label") else None
    if a and a["fam"] in ("lc", "c", "h", "i"):
        n, l_, lp = a["els"][0][:3]
        if l_ <= lp:
            return 0.75 * b_["fy_steel"]
    return fb_allow(sec, b_)


def va_allow(sec, b_) -> float:
    """Allowable shear, kg: steel Vn/Ω = 0.6Fy·Aw / 1.67 (AISC 360 G2, Cv = 1 for the light webs of the
    roof sections), timber Fv·⅔·A with Fv = Fb/12 (วสท. ไม้)."""
    if sec["timber"]:
        return b_["fb_timber"] / 12 * sec["A"] * 1e4 * 2 / 3
    fam, p = B.steel_lookup(sec.get("label", ""))
    k = 1e-2                                          # mm² → cm²
    aw = {"lc": p.get("H", 0) * p.get("t", 0), "c": p.get("H", 0) * p.get("tw", 0),
          "h": p.get("H", 0) * p.get("tw", 0), "i": p.get("H", 0) * p.get("tw", 0),
          "box": 2 * p.get("H", 0) * p.get("t", 0), "l": p.get("A", 0) * p.get("t", 0)}.get(fam)
    Aw = aw * k if aw else sec["A"] * 1e4 / 2
    return 0.6 * b_["fy_steel"] * Aw / 1.67


#: เส้นทางการถ่ายน้ำหนัก (owner 14 Dec: «ให้ข้อมูลมีการเชื่อมโยงกันทั้งหมด ว่ารับแรงมาจากไหน ถ่ายลงอะไร
#: รับน้ำหนักได้ไหม»): each member's name prefix → (what it carries, what it hands its load to)
LOAD_PATH = [
    ("แป", "วัสดุมุง + แผงโซลาร์ + น้ำหนักจร + แรงลม", "จันทัน"),
    ("จันทัน", "แป", "อกไก่ / อเส (หลังคาลาดเดียว: อเส คานภายใน ตุ๊กตา)"),
    ("ตะเฆ่สัน", "จันทันพับ", "อกไก่ / อเส มุมอาคาร"),
    ("ตะเฆ่ราง", "จันทันพับสองลาด", "อกไก่ / อเส"),
    ("อกไก่", "จันทันทั้งสองลาด", "ดั้ง"),
    ("ดั้ง", "อกไก่", "ขื่อ / คานรับดั้ง (ลาดเดียว: ผนังสูง)"),
    ("เสาตอม่อหลังคา", "โครงหลังคาเหล็ก (อเส จันทัน)", "พื้นหลังคา ค.ส.ล. / หัวเสา"),
    ("ตุ๊กตา", "จันทัน", "ขื่อ / คานภายใน"),
    ("ค้ำยัน", "จันทัน", "ขื่อ ที่โคนดั้ง"),
    ("คานรับดั้ง", "ดั้ง", "ขื่อ"),
    ("ขื่อ", "ดั้ง ตุ๊กตา ค้ำยัน (แรงดึงรั้งจันทัน)", "อเส / หัวเสา"),
    ("อเส", "จันทัน (แรงจุดทุกระยะจันทัน)", "หัวเสา / คานหลังคา"),
    ("หน้าตัดเหล็ก", "—", "ตรวจความชะลูดของปีกและเอว (AISC 360)"),
    ("พุก", "แรงลมยก", "คานหลังคา / เสา"),
    ("จุดยึด", "แรงลมยกจันทัน", "อเส"),
    ("เพลท", "แรงลมยกโครงหลังคา", "หัวเสา (J-bolt ฝังในเสา)"),
    ("พื้นที่หลังคา", "—", "ใช้คิดน้ำหนักหลังคารวมลงคาน"),
]
GROUP_PATH = {
    "roof": ("โครงหลังคา", "วัสดุมุง น้ำหนักจร ลม", "คานหลังคา / หัวเสา"),
    "slab": ("พื้น", "น้ำหนักพื้น ผิว ผนังบนพื้น น้ำหนักจร", "คานรอบแผ่นพื้น"),
    "stair": ("บันได", "น้ำหนักบันได น้ำหนักจร", "คาน / ฐานบันได"),
    "beam": ("คาน", "พื้น ผนัง หลังคา คานรอง", "เสา (ปฏิกิริยาปลายคาน)"),
    "column": ("เสา", "คานทุกชั้น + น้ำหนักตัวเอง + โมเมนต์จากลม/แผ่นดินไหว", "ตอม่อ / ฐานราก"),
    "stump": ("ตอม่อ", "เสา + คานคอดิน", "ฐานราก"),
    "footing": ("ฐานราก", "ตอม่อ (P M H)", "ดิน / เสาเข็ม"),
    "pile": ("เสาเข็ม", "ฐานราก", "ดิน (แรงเสียดทาน + แรงแบกทาน)"),
}


def path_order(members) -> list:
    """The members in the order the load goes (owner 20 Dec «ขั้นตอนการคำนวณ เริ่มจาก หลังคา (1) … จนถึงเสาเข็ม»):
    roof → slab → stair → beam (the top storey first) → column (the top storey first) → stump → footing / pile;
    stable within a group (the analysis's own order)."""
    rank = {g: i for i, g in enumerate(GROUP_PATH)}
    rank.setdefault("carport", len(rank))
    rank.setdefault("dome", len(rank))
    rank.setdefault("boxing", len(rank))

    def storey(m):
        g_ = re.search(r"ชั้น (\d+)", m.name)
        if m.group == "column":
            if "ตอม่อ" in m.name:
                return (rank["stump"], 0)
            return (rank["column"], -(int(g_.group(1)) if g_ else 1))
        if m.group == "beam":
            if "ชั้น ดิน" in m.name or "คอดิน" in m.name:
                return (rank["beam"], 1)
            return (rank["beam"], -(int(g_.group(1)) if g_ else 99) if g_ else -99)
        if m.group == "footing" and "เข็ม" in m.name and "ฐาน" not in m.name:
            return (rank["pile"], 0)
        return (rank.get(m.group, len(rank)), 0)
    return [m for _k, _i, m in sorted(((storey(m), i, m) for i, m in enumerate(members)), key=lambda t: (t[0], t[1]))]


def load_path(name: str, group: str) -> tuple:
    """(from, to) of a member, from its name (roof) or its group."""
    if group == "roof":
        for pre, fr, to in LOAD_PATH:
            if name.startswith(pre):
                return fr, to
    g = GROUP_PATH.get(group)
    return (g[1], g[2]) if g else ("", "")


def path_summary(members) -> list:
    """One row a link of the chain roof → … → soil: (link, from, to, count, worst ratio, worst name)."""
    out = []
    for g, (th, fr, to) in GROUP_PATH.items():
        ms = [m for m in members if m.group == g]
        if not ms:
            continue
        w = max(ms, key=lambda m: m.ratio)
        out.append((th, fr, to, len(ms), w.ratio, w.name))
    return out


def aisc_rows(s, b_, out):
    """One row per steel section of the roof frame: Table B4.1 classification (AISC 360-16)."""
    seen = []
    shed = s.get("roof") == "shed"
    keys = ["purlin", "rafter", "wallplate", "tiebeam", "strut"]
    if not shed:
        keys += ["ridge", "post"] + (["hip"] if s.get("roof") in ("hip", "manila", "thai") else [])
    for k in keys:
        lab = s.get(k)
        if isinstance(lab, str) and lab and lab not in seen and not B.is_timber(lab):
            seen.append(lab)
    TH = {"compact": "หน้าตัดอัดแน่น (compact)", "noncompact": "หน้าตัดไม่อัดแน่น (noncompact)",
          "slender": "หน้าตัดชะลูด (slender)"}
    for lab in seen:
        a = aisc_b4(lab, b_["fy_steel"], b_["e_steel"])
        if not a:
            continue
        dem = " · ".join(f"{n} λ = {l_:.1f}" for n, l_, *_ in a["els"])
        cap = " · ".join(f"λp {lp:.1f} / λr {lr:.1f}" for _n, _l, lp, lr, _c in a["els"])
        note = (f"AISC 360-16 ตาราง B4.1: {TH[a['flex']]} รับแรงดัด Fb = 0.60Fy × {a['kb']:.2f}"
                f" · รับแรงอัด {'ชิ้นส่วนชะลูด Q = %.2f (E7)' % a['Q'] if a['comp'] == 'slender' else 'ไม่ชะลูด Q = 1.00'}")
        out.append(Member("roof", f"หน้าตัดเหล็ก {lab}", dem, cap, a["lam"], note))


#: J-bolt ยึดอะเสกับคานรับหลังคา ค.ส.ล. (owner 26 Dec, the roof handout: the plate on the ring beam is held
#: down between the columns): one bent bar into the beam, its pull at 0.5 fy on the bar's area
PLATE_BOLT = {"bolt": "DB12", "d": 1.2, "embed": 0.30, "hook": 0.10, "stick": 0.05}


def _plate_moment(R_, sp_r, L, w_self=0.0):
    """(M kg·m, δ·EI kg·m³) of a plate span L under equal point loads R_ every sp_r — the worse of a load at
    mid-span or two straddling it."""
    best = None
    for off in (0.0, sp_r / 2):
        pts = []
        a = L / 2 - off
        while a > 1e-6:
            a -= sp_r
        a += sp_r
        while a < L - 1e-6:
            pts.append(a)
            a += sp_r
        M = max((sum(R_ * (x * (L - p) / L if x <= p else p * (L - x) / L) for p in pts)
                 + w_self * x * (L - x) / 2) for x in [L / 2] + pts)
        dEI = (sum(R_ * p * (3 * L * L - 4 * p * p) / 48 if p <= L / 2 else
                   R_ * (L - p) * (3 * L * L - 4 * (L - p) ** 2) / 48 for p in pts) + 5 * w_self * L ** 4 / 384)
        if best is None or M > best[0]:
            best = (M, dEI, len(pts))
    return best


def plate_anchor(data, b_=None):
    """The hold-down of the wall plate (อะเส) where it lies on the roof's RC ring beams: the wind's lift at each
    rafter seat (0.6D + W, as :func:`_roof_anchor`), the plate spanning between its anchors under it, and the
    anchor spacing — the column spacing when the plate and the column-head bolts carry it, else the widest
    whole number of rafter bays that does. ``None`` when the roof has no steel wall plate on ring beams.
    The 3-D model, the BOQ and the calc all take the spacing from here."""
    s = B.settings_of(data)
    if not s.get("wall_plate") or s.get("roof") not in B.ROOF_TYPES:
        return None
    try:
        E_ = B.elements(data)
    except Exception:                                  # noqa: BLE001 - a model that cannot be laid out
        return None
    if not any(e.get("roof") for e in E_["beams"]):
        return None
    fl = stacked_floors(data)
    rooms = fl[-1]["rooms"] if fl else []
    if not rooms:
        return None
    b_ = b_ or basis(data)
    pitch = math.radians(float(s["pitch"]))
    cosp = math.cos(pitch)
    tile = tile_weight(s)
    sp_r = max(float(s["rafter_sp"]), 0.2)
    ov = float(s.get("overhang") or 0.0)
    half = roof_half(rooms, s)
    run = shed_info(s, rooms)["run"] if s.get("roof") == "shed" else half
    up = 0.7 * b_["wind"] - 0.6 * tile * cosp
    lift = max(up * sp_r * (run / 2 + ov) / cosp + 0.8 * b_["wind"] * sp_r * ov, 0.0)
    xs = sorted({round(v, 3) for r in rooms for v in (r["x"], r["x"] + r["w"])})
    ys = sorted({round(v, 3) for r in rooms for v in (r["y"], r["y"] + r["d"])})
    L = max([b - a for a, b in zip(xs, xs[1:])] + [b - a for a, b in zip(ys, ys[1:])] + [0.5])
    sec = section(s.get("wallplate") or "C 150×65×20×3.2")
    nd = 2 if (s.get("dbl_wallplate") and not sec["timber"]) else 1
    cap = fb_allow(sec, b_) * 1e4 * sec["S"] * nd
    Ta = 0.5 * b_["fy_db"] * math.pi * PLATE_BOLT["d"] ** 2 / 4
    cands = [L] + [k * sp_r for k in range(int(L / sp_r - 1e-6), 0, -1)]
    pick = None
    for sa in cands:
        M, _d, _n = _plate_moment(lift, sp_r, sa)
        T = lift * max(sa / sp_r, 1.0)
        if M <= cap and (sa >= L - 1e-6 or T <= Ta):
            pick = (sa, M, T)
            break
    if pick is None:
        sa = sp_r
        M, _d, _n = _plate_moment(lift, sp_r, sa)
        pick = (sa, M, lift)
    sa, M, T = pick
    return {"sp": sa, "L": L, "lift": lift, "M": M, "cap": cap, "T": T, "Ta": Ta, "nd": nd, "sec": sec,
            "label": s.get("wallplate") or "C 150×65×20×3.2", "extra": sa < L - 1e-6, "up": up}


def _wall_plate(s, b_, out, rooms, chain, cosp, shed, data=None):
    """อเส (wall plate) — the last link of แป → จันทัน → อเส (course, Lesson 5 · the lean-to chain): the
    rafters at their spacing set their end reactions on it as point loads, the plate spans between the
    columns of the top floor. The point loads are placed where the rafters sit (the worst of a rafter at
    mid-span or two straddling it) and the moment, deflection (L/240) taken from them."""
    if not s.get("wall_plate") or "rafter" not in chain:
        return
    w_r, span_r, sp_r = chain["rafter"]
    pa = plate_anchor(data, b_) if data is not None else None
    if pa:
        # on the ring beam (owner 26 Dec): the rafters' weight goes straight down into the beam (it is in the
        # beam's load already); the plate bends only under the wind's lift, between its J-bolts
        rr = pa["M"] / pa["cap"] if pa["cap"] else 9.9
        rt = pa["T"] / pa["Ta"] if (pa["extra"] and pa["Ta"]) else 0.0
        nd = pa["nd"]
        bolt = (f"J-bolt {PLATE_BOLT['bolt']} ฝังคาน {PLATE_BOLT['embed']:.2f} ม. @ {pa['sp']:.2f} ม. "
                f"(แรงดึง {pa['T']:,.0f} ≤ 0.5fy·A {pa['Ta']:,.0f} กก.)" if pa["extra"]
                else f"ยึดที่หัวเสา @ {pa['L']:.2f} ม. (เพลทหัวเสา + J-bolt)")
        out.append(Member("roof", f"อเส {pa['label']}" + (" (วางคู่)" if nd == 2 else " (วางเดี่ยว)")
                          + (" (เพิงหมาแหงน)" if shed else ""),
                          f"วางบนคานรับหลังคา ค.ส.ล. ตลอดแนว — น้ำหนักจากจันทันลงคาน · แรงยกจากลม "
                          f"{pa['lift']:,.0f} กก./จันทัน @ {sp_r:.2f} ม. · M = {pa['M']:,.1f} กก.-ม. (ช่วงยึด {pa['sp']:.2f} ม.)",
                          f"Ma = Fb·S{' × 2' if nd == 2 else ''} {pa['cap']:,.1f} กก.-ม. · {bolt}",
                          max(rr, rt), "0.6D + W: แรงยกสุทธิ "
                          f"{pa['up']:,.1f} กก./ตร.ม. + ลมดันใต้ชายคา · ช่วงยึดกว้างสุดที่อเสและ J-bolt รับได้",
                          qty=pa["lift"], qty_unit="กก. ต่อจันทัน (แรงยก)"))
        out[-1].strength = max(rr, rt)
        return
    # the rafter's end reaction: a simple bay plate → strut (or plate → plate on a lean-to without struts)
    R_ = chain.get("rafter_R") or w_r * span_r / 2           # with the eave's cantilever (handout 26 Dec)
    lbl = s.get("wallplate") or "C 150×65×20×3.2"
    sec = section(lbl)
    nd = 2 if (s.get("dbl_wallplate") and not sec["timber"]) else 1     # วางคู่: as the 3D and the BOQ
    xs = sorted({round(v, 3) for r in rooms for v in (r["x"], r["x"] + r["w"])})
    ys = sorted({round(v, 3) for r in rooms for v in (r["y"], r["y"] + r["d"])})
    L = max([b - a for a, b in zip(xs, xs[1:])] + [b - a for a, b in zip(ys, ys[1:])] + [0.5])
    E = b_["e_timber"] if sec["timber"] else b_["e_steel"]
    fb = fb_allow(sec, b_)
    best = None
    for off in (0.0, sp_r / 2):                     # a rafter at mid-span, or two either side of it
        pts = []
        a = L / 2 - off
        while a > 1e-6:
            a -= sp_r
        a += sp_r
        while a < L - 1e-6:
            pts.append(a)
            a += sp_r
        M = max((sum(R_ * (x * (L - p) / L if x <= p else p * (L - x) / L) for p in pts)
                 + sec["kg_m"] * nd * x * (L - x) / 2) for x in [L / 2] + pts)
        EI = E * 1e4 * sec["I"] * nd if sec["I"] else 0.0
        dfl = (sum(R_ * p * (3 * L * L - 4 * p * p) / 48 if p <= L / 2 else
                   R_ * (L - p) * (3 * L * L - 4 * (L - p) ** 2) / 48 for p in pts)
               + 5 * sec["kg_m"] * nd * L ** 4 / 384) / EI if EI else 1e9
        if best is None or M > best[0]:
            best = (M, dfl, len(pts))
    M, dfl, n = best
    cap = fb * 1e4 * sec["S"] * nd
    lim = L / defl_div(b_, "ridge")
    res = _simple(L, sec["kg_m"] * nd + R_ / sp_r)
    res.caps = {"M+": cap, "M-": cap, "lab_M": "Ma = Fb·S" + (" × 2 (วางคู่)" if nd == 2 else ""),
                "defl": (dfl, lim), "M": M}
    r_m = M / cap if cap else 9.9
    V_ = (n * R_ + sec["kg_m"] * nd * L) / 2
    Va_ = va_allow(sec, b_) * nd
    out.append(Member("roof", f"อเส {lbl}" + (" (วางคู่)" if nd == 2 else " (วางเดี่ยว)")
                      + (" (เพิงหมาแหงน)" if shed else ""),
                      f"แรงจุดจากจันทัน R = {R_:,.0f} กก. @ {sp_r:.2f} ม. ({n} จุด) · M = {M:,.1f} กก.-ม. · "
                      f"V = {V_:,.0f} กก. · แอ่น {dfl * 1000:.1f} มม. (ช่วงเสา {L:.2f} ม.)",
                      f"Ma = Fb·S{' × 2' if nd == 2 else ''} {cap:,.1f} กก.-ม. · Va = 0.6Fy·Aw/Ω {Va_:,.0f} กก. · "
                      f"ยอมให้ {lim * 1000:.1f} มม. (L/{defl_div(b_, 'ridge'):g})",
                      max(r_m, dfl / lim if lim else 0.0, V_ / Va_ if Va_ else 0.0),
                      f"แป → จันทัน (w {w_r:,.1f} กก./ม. ช่วง {span_r:.2f} ม.) → อเส → เสา · "
                      "แรงจุดวางตำแหน่งที่ให้โมเมนต์มากสุด", res, qty=R_, qty_unit="กก. ต่อจันทัน"))
    out[-1].strength = r_m


def _deck_posts(b_, out, s, rooms, q_plan, ov):
    """เสาตอม่อหลังคา: the steel roof over an RC roof slab stands on a short post at every column — the
    worst post carries the roof over a quarter of each room at its corner (the overhang added at the
    outside), checked as a pin-ended column (AISC ASD, KL/r ≤ 200)."""
    h = B.roof_raise(s)
    if h <= 0 or not rooms:
        return
    lab = s.get("deck_post") or s.get("post") or "C 100×50×20×2.3"
    sec = section(lab)
    x0 = min(r["x"] for r in rooms)
    x1 = max(r["x"] + r["w"] for r in rooms)
    y0 = min(r["y"] for r in rooms)
    y1 = max(r["y"] + r["d"] for r in rooms)
    worst, at = 0.0, None
    g_ = B.grid_of(s)
    if g_:
        # on the column grid: each post takes half the bay either side (the overhang at the outside)
        gx = [v for v in g_[0] if x0 - 1e-6 <= v <= x1 + 1e-6]
        gy = [v for v in g_[1] if y0 - 1e-6 <= v <= y1 + 1e-6]
        for i, x in enumerate(gx):
            wx = ((x - gx[i - 1]) / 2 if i else ov) + ((gx[i + 1] - x) / 2 if i + 1 < len(gx) else ov)
            for j, y in enumerate(gy):
                wy = ((y - gy[j - 1]) / 2 if j else ov) + ((gy[j + 1] - y) / 2 if j + 1 < len(gy) else ov)
                if wx * wy > worst:
                    worst, at = wx * wy, (x, y)
    for x, y in ([] if g_ else B.nodes(rooms)):
        a = 0.0
        for r in rooms:
            if abs(r["x"] - x) < 1e-6 or abs(r["x"] + r["w"] - x) < 1e-6:
                if abs(r["y"] - y) < 1e-6 or abs(r["y"] + r["d"] - y) < 1e-6:
                    wx = r["w"] / 2 + (ov if abs(x - x0) < 1e-6 or abs(x - x1) < 1e-6 else 0.0)
                    wy = r["d"] / 2 + (ov if abs(y - y0) < 1e-6 or abs(y - y1) < 1e-6 else 0.0)
                    a += wx * wy
        if a > worst:
            worst, at = a, (x, y)
    if at is None:
        return
    E = b_["e_steel"]
    P = q_plan * worst + sec["kg_m"] * h
    r_min = math.sqrt(sec.get("Iy", sec["I"]) / sec["A"]) * 100 if sec["A"] else 1.0
    KLr = h * 100 / max(r_min, 1e-3)
    if sec["timber"]:
        Fa = b_["fb_timber"] * 0.6
    else:
        a_ = aisc_b4(sec.get("label", ""), b_["fy_steel"], E)
        Fa = _aisc_fa(KLr, b_["fy_steel"], E) * (a_["Q"] if a_ else 1.0)
    cap = Fa * sec["A"] * 1e4
    r = P / cap if cap else 9.9
    if KLr > 200:
        r = max(r, KLr / 200)
    out.append(Member("roof", f"เสาตอม่อหลังคา {lab}",
                      f"P = q {q_plan:,.0f} กก./ตร.ม. × พื้นที่รับ {worst:.2f} ตร.ม. + น้ำหนักตัวเอง = {P:,.0f} กก. · "
                      f"สูง {h:.2f} ม. เหนือพื้นหลังคา ค.ส.ล. (เสาที่ ({at[0]:.2f}, {at[1]:.2f}))",
                      f"Pa = Fa·A = {cap:,.0f} กก. · KL/r = {KLr:.0f} (≤ 200)", r,
                      "Fa ตาม AISC ASD · ปลายหมุนทั้งสองด้าน (K = 1)", qty=P, qty_unit="กก."))


def roof_half(rooms, s) -> float:
    """Wall to ridge: half the short side of the widest rectangle the roof is laid over (an L / U is roofed
    a rectangle at a time, as the 3-D builds it — 27 Dec: the U pool villa's 17 m box gave hips of 8.5 m
    half span on wings 4.5 m wide). A plain rectangle: half its short side, as before."""
    try:
        rects = B.roof_rects(rooms, s)
    except Exception:                                   # noqa: BLE001 — the box, on the safe side
        rects = []
    if not rects:
        rects = [(min(r["x"] for r in rooms), min(r["y"] for r in rooms),
                  max(r["x"] + r["w"] for r in rooms), max(r["y"] + r["d"] for r in rooms))]
    return max(min(x1 - x0, y1 - y0) for x0, y0, x1, y1 in rects) / 2


def _roof_more(data, b_, out, s, rooms, half, q_slope, cosp, pitch, w_ridge, truss, nd, area_only=False):
    """QuickDesign's roof list, the rest of it: the roof's sloping area, the hip rafters (ตะเฆ่สัน) of a
    hipped roof, the valley rafters (ตะเฆ่ราง) where two roofs meet in an L, and the king posts (ดั้ง)
    under the ridge — each with its load, span, moment, the section's Z against Z = M/Fb, deflection."""
    E = b_["e_steel"]
    q_plan = q_slope / cosp                                   # kg/m² of plan (service)
    x0 = min(r["x"] for r in rooms)
    x1 = max(r["x"] + r["w"] for r in rooms)
    y0 = min(r["y"] for r in rooms)
    y1 = max(r["y"] + r["d"] for r in rooms)
    ov = float(s.get("overhang", 0.6) or 0.0)
    _deck_posts(b_, out, s, rooms, q_plan, ov)
    plan = sum(float(r["w"]) * float(r["d"]) for r in rooms)
    box = (x1 - x0) * (y1 - y0)
    # the outline's perimeter (a rectangle or an L) × the eaves + the corners
    per = 2 * ((x1 - x0) + (y1 - y0))
    area = (plan + per * ov + 4 * ov * ov) / cosp
    out.append(Member("roof", "พื้นที่หลังคา (เอียง)", f"{area:,.2f} ตร.ม. (รวมชายคา {ov:.2f} ม.)",
                      f"น้ำหนักหลังคารวม ≈ {area * q_slope / 1000:,.2f} ตัน", 0.0,
                      f"พื้นที่ผังหลังคา {plan:,.2f} ตร.ม. ÷ cos {math.degrees(pitch):.0f}°",
                      qty=area, qty_unit="ตร.ม."))
    if area_only:
        return
    struts = s.get("struts", True)
    rise = half * math.tan(pitch)
    hipped = s.get("roof") in ("hip", "manila", "thai")
    valley = box - plan > 0.5                                 # an L / U outline: the roofs meet in valleys
    for key, th, on, dk_ in (("hip", "ตะเฆ่สัน", hipped, "dbl_hip"), ("hip", "ตะเฆ่ราง", valley, "dbl_valley")):
        if not on:
            continue
        sec = section(s.get(key) or s["rafter"])
        nd = 2 if (s.get(dk_) and not sec["timber"]) else 1    # วางคู่: as the 3D and the BOQ
        L = math.sqrt(2 * half * half + rise * rise)          # along the hip, corner → ridge end
        # the jack rafters of both slopes rest on it: half the two triangles' load (q·half²/2), growing
        # from nothing at the eaves corner to the most at the ridge (a triangle) — with the strut half
        # way the upper half carries ¾ of it
        W = q_plan * half * half / 2 + sec["kg_m"] * nd * L
        span = L / 2 if struts else L
        W_sp = W * (0.75 if struts else 1.0)
        w_eq = W_sp / span * cosp                             # across the member
        M = 0.1283 * W_sp * cosp * span if not struts else w_eq * span * span / 8
        fb = fb_allow(sec, b_)
        cap = fb * 1e4 * sec["S"] * nd
        Zreq = M * 100 / fb                                   # cm³
        Ei = b_["e_timber"] if sec["timber"] else E
        defl = 5 * w_eq * span ** 4 / (384 * Ei * 1e4 * sec["I"] * nd) if sec["I"] else 1e9
        lim = span / defl_div(b_, "rafter")
        r = max(M / cap if cap else 9.9, defl / lim if lim else 0.0)
        # the hip's eave past the corner column (handout 26 Dec «ช่วงยื่น 1.20√2»): the jack rafters' eave
        # ends over the corner square ov × ov, taken at mid length of the arm (on the safe side)
        a_h = math.sqrt(2 * ov * ov + (ov * math.tan(pitch)) ** 2) if ov > 0 else 0.0   # along the hip
        hip_ov = ""
        if a_h > 0 and cap:
            Wc = q_plan * ov * ov + sec["kg_m"] * nd * a_h
            Mc = Wc * ov * math.sqrt(2) / 2                     # gravity × the plan arm to its centre
            r = max(r, Mc / cap)
            hip_ov = f" · ช่วงยื่นชายคา {a_h:.2f} ม.: M− = {Mc:,.1f} กก.-ม."
        res = _simple(span, w_eq)
        res.caps = {"M+": cap, "M-": cap, "lab_M": "Ma = Fb·S" + (" × 2 (วางคู่)" if nd == 2 else ""),
                    "defl": (defl, lim), "M": M}
        out.append(Member("roof", f"{th} {s.get(key) or s['rafter']}" + (" (วางคู่)" if nd == 2 else " (วางเดี่ยว)"),
                          f"M = {M:,.1f} กก.-ม. · Z ต้องการ = M/Fb = {Zreq:,.2f} ซม.³ · แอ่น {defl * 1000:.1f} มม. "
                          f"(ช่วง {span:.2f} ม.)" + hip_ov,
                          f"Z = {sec['S'] * 1e6 * nd:,.2f} ซม.³{' (2 ตัว)' if nd == 2 else ''} · "
                          f"A = {sec['A'] * 1e4:,.2f} ซม.² · W = {sec['kg_m']:.2f} กก./ม. · "
                          f"ยอมให้ {lim * 1000:.1f} มม.", r,
                          f"น้ำหนักจากจันทันพราง 2 ข้าง {W:,.0f} กก. (q {q_plan:,.0f} กก./ตร.ม. × ½·{half:.2f}²) "
                          f"ยาว {L:.2f} ม." + (" · มีค้ำยันกลางช่วง" if struts else ""), res,
                          qty=w_eq, qty_unit="กก./ม."))
    # ดั้ง: the post under the ridge at each truss, from the ceiling tie up to the ridge
    if s.get("roof") in B.ROOF_TYPES and rise > 0.2:
        sec = section(s.get("post") or "C 100×50×20×2.3")
        P = w_ridge * truss + sec["kg_m"] * rise              # the ridge's reaction per post
        r_min = math.sqrt(sec.get("Iy", sec["I"]) / sec["A"]) * 100 if sec["A"] else 1.0   # cm
        KLr = rise * 100 / max(r_min, 1e-3)
        if sec["timber"]:
            Fa = b_["fb_timber"] * 0.6
        else:
            a_ = aisc_b4(sec.get("label", ""), b_["fy_steel"], E)
            Fa = _aisc_fa(KLr, b_["fy_steel"], E) * (a_["Q"] if a_ else 1.0)
        cap = Fa * sec["A"] * 1e4
        r = P / cap if cap else 9.9
        if KLr > 200:
            r = max(r, KLr / 200)
        out.append(Member("roof", f"ดั้ง {s.get('post') or 'C 100×50×20×2.3'}",
                          f"P = {P:,.0f} กก. (แรงจากอกไก่ช่วงโครงถัก {truss:.2f} ม.) · สูง {rise:.2f} ม.",
                          f"Pa = Fa·A = {cap:,.0f} กก. · KL/r = {KLr:.0f} (≤ 200)", r,
                          f"Fa ตาม AISC ASD ที่ KL/r {KLr:.0f}" + (" · อกไก่วางคู่" if nd == 2 else ""),
                          qty=P, qty_unit="กก."))
        _truss_webs(b_, out, s, half, rise, q_plan, cosp, P, truss, struts)


def _axial_cap(sec, L, b_):
    """(Pa, KL/r) of a member in compression, length L (m) — AISC ASD Fa (steel) / 0.6 Fb (timber)."""
    r_min = math.sqrt(sec.get("Iy", sec["I"]) / sec["A"]) * 100 if sec["A"] else 1.0
    KLr = L * 100 / max(r_min, 1e-3)
    if sec["timber"]:
        Fa = b_["fb_timber"] * 0.6
    else:
        a_ = aisc_b4(sec.get("label", ""), b_["fy_steel"], b_["e_steel"])
        Fa = _aisc_fa(KLr, b_["fy_steel"], b_["e_steel"]) * (a_["Q"] if a_ else 1.0)   # E7 slender
    return Fa * sec["A"] * 1e4, KLr


def truss2d(nodes, members, fixed, loads) -> list:
    """A pin-jointed plane truss by the stiffness method: ``nodes`` [(x, z)], ``members`` [(i, j, EA)],
    ``fixed`` the restrained dof indices (2·node + 0 x / 1 z), ``loads`` {dof: kg}. Returns each
    member's axial force, kg (tension +)."""
    n = 2 * len(nodes)
    K = [[0.0] * n for _ in range(n)]
    geo = []
    for a, b, EA in members:
        (xa, za), (xb, zb) = nodes[a], nodes[b]
        L = math.hypot(xb - xa, zb - za)
        c, s_ = (xb - xa) / L, (zb - za) / L
        k = EA / L
        geo.append((a, b, c, s_, k))
        dofs = (2 * a, 2 * a + 1, 2 * b, 2 * b + 1)
        v = (-c, -s_, c, s_)
        for p_ in range(4):
            for q_ in range(4):
                K[dofs[p_]][dofs[q_]] += k * v[p_] * v[q_]
    free = [d for d in range(n) if d not in fixed]
    A = [[K[r][c_] for c_ in free] + [float(loads.get(r, 0.0))] for r in free]
    m = len(free)
    for col in range(m):                                   # Gaussian elimination, partial pivoting
        piv = max(range(col, m), key=lambda r: abs(A[r][col]))
        A[col], A[piv] = A[piv], A[col]
        if abs(A[col][col]) < 1e-12:
            continue
        for r in range(m):
            if r != col and A[r][col]:
                f = A[r][col] / A[col][col]
                A[r] = [x - f * y for x, y in zip(A[r], A[col])]
    u = [0.0] * n
    for k_, d in enumerate(free):
        u[d] = A[k_][m] / A[k_][k_] if abs(A[k_][k_]) > 1e-12 else 0.0
    return [k * ((u[2 * b] - u[2 * a]) * c + (u[2 * b + 1] - u[2 * a + 1]) * s_) for a, b, c, s_, k in geo]


def _truss_webs(b_, out, s, half, rise, q_plan, cosp, P_post, truss, struts):
    """ขื่อ คานรับดั้ง ตุ๊กตา ค้ำยัน — the king-post truss the 3-D draws under the ridge (owner 10 Dec «ทุกทรงหลังคา
    จะต้องไม่มีวัสดุที่ไม่เกี่ยวข้อง อยู่ในโมเดล»: every member in the model is designed, none «ยังไม่ได้ใช้»).

    The truss as the 3-D builds it (wanic_building._roof_rect): the tie wall to wall, the post at mid span
    from the tie to the ridge, a strut (ตุ๊กตา) at each quarter point up to the rafter half way, a brace
    (ค้ำยัน) from the post's foot to each strut's head — solved as a pin-jointed plane truss
    (:func:`truss2d`, the stiffness method) under the ridge's load on the apex and the rafter's middle
    support on each strut head. Each member is then checked for its own force: the tie in tension plus
    its own weight over a panel, the struts and braces in compression (AISC ASD Fa, KL/r ≤ 200)."""
    L_t = 2 * half
    if L_t < 1.0 or rise < 0.3:
        return
    E = b_["e_steel"]
    fy = b_["fy_steel"]
    name_t = s.get("tiebeam") or s.get("ridge") or "C 150×65×20×3.2"
    name_s = s.get("strut") or s.get("post") or "C 100×50×20×2.3"
    name_r = s.get("rafter") or "C 150×65×20×3.2"
    name_p = s.get("post") or "C 100×50×20×2.3"
    st, ss, sr, sp_ = section(name_t), section(name_s), section(name_r), section(name_p)
    has_webs = bool(struts) and half > 1.2 and rise > 0.7
    sp_r = float(s.get("rafter_sp") or 1.0)
    R_mid = 1.25 * q_plan * sp_r * (half / 2)            # the in-plane rafter's middle support
    nodes = [(0.0, 0.0), (L_t / 4, 0.0), (L_t / 2, 0.0), (3 * L_t / 4, 0.0), (L_t, 0.0),
             (L_t / 4, rise / 2), (L_t / 2, rise), (3 * L_t / 4, rise / 2)]

    def ea(sec):
        return (b_["e_timber"] if sec["timber"] else E) * 1e4 * max(sec["A"], 1e-6)
    mem = [(0, 1, ea(st)), (1, 2, ea(st)), (2, 3, ea(st)), (3, 4, ea(st)),
           (0, 5, ea(sr)), (5, 6, ea(sr)), (6, 7, ea(sr)), (7, 4, ea(sr)), (2, 6, ea(sp_))]
    if has_webs:
        mem += [(1, 5, ea(ss)), (3, 7, ea(ss)), (2, 5, ea(ss)), (2, 7, ea(ss))]
    loads = {2 * 6 + 1: -P_post}
    if has_webs:
        loads.update({2 * 5 + 1: -R_mid, 2 * 7 + 1: -R_mid})
    N = truss2d(nodes, mem, {0, 1, 9}, loads)
    # ขื่อ: tension + its own weight over one panel (L/4)
    Nt = max(N[0:4])
    Lp = L_t / 4
    ft = (b_["fb_timber"] if st["timber"] else 0.60 * fy)
    fb = fb_allow(st, b_)
    M_t = st["kg_m"] * Lp ** 2 / 8
    r_t = (max(Nt, 0.0) / (ft * st["A"] * 1e4) if st["A"] else 9.9) + (M_t / (fb * 1e4 * st["S"]) if st["S"] else 0.0)
    Nc_t = -min(N[0:4])
    if Nc_t > 1e-6:                                      # a tie in compression (a load case that pushes it)
        cap_c, _klr = _axial_cap(st, Lp, b_)
        r_t = max(r_t, Nc_t / cap_c if cap_c else 9.9)
    out.append(Member("roof", f"ขื่อ {name_t}",
                      f"แรงดึง T = {Nt:,.0f} กก. (โครงถักวิเคราะห์แบบข้อหมุน) + M น้ำหนักตัวเอง {M_t:,.1f} กก.-ม. "
                      f"(ช่วงแผง {Lp:.2f} ม.)",
                      f"Ta = 0.60Fy·A = {ft * st['A'] * 1e4:,.0f} กก. · Ma = Fb·S = {fb * 1e4 * st['S']:,.0f} กก.-ม.",
                      r_t, f"ยาว {L_t:.2f} ม. · T/Ta + M/Ma ≤ 1", _simple(Lp, st["kg_m"]), qty=Nt, qty_unit="กก."))
    # คานรับดั้ง: a seat along the ridge on the ties, the posts over the ties — its own weight between the
    # ties, the post's load passing straight through (bearing / shear of the web)
    M_r = st["kg_m"] * truss ** 2 / 8
    Va = 0.40 * fy * st.get("Aw", st["A"] / 2) * 1e4 if not st["timber"] else b_["fb_timber"] * 0.1 * st["A"] * 1e4
    r_r = max(M_r / (fb * 1e4 * st["S"]) if st["S"] else 9.9, P_post / Va if Va else 9.9)
    out.append(Member("roof", f"คานรับดั้ง {name_t}",
                      f"P ดั้ง {P_post:,.0f} กก. ลงตรงขื่อ · M น้ำหนักตัวเอง {M_r:,.1f} กก.-ม. (ช่วง {truss:.2f} ม.)",
                      f"Va = 0.40Fy·Aw = {Va:,.0f} กก. · Ma = {fb * 1e4 * st['S']:,.0f} กก.-ม.", r_r,
                      "ดั้งตั้งตรงแนวขื่อ — คานเป็นที่รองดั้ง", _simple(truss, st["kg_m"]), qty=P_post, qty_unit="กก."))
    if not has_webs:
        return
    for idx, th, L_ in ((range(9, 11), "ตุ๊กตา", rise / 2), (range(11, 13), "ค้ำยัน", math.hypot(L_t / 4, rise / 2))):
        F = [N[k] for k in idx]
        Nc = max(0.0, -min(F))
        Nt_ = max(0.0, max(F))
        cap_c, klr = _axial_cap(ss, L_, b_)
        cap_t = (b_["fb_timber"] if ss["timber"] else 0.60 * fy) * ss["A"] * 1e4
        # the slenderness limit counts too (KL/r ≤ 200): a zero-force member still has to be stiff enough
        r_ = max(Nc / cap_c if cap_c else 9.9, Nt_ / cap_t if cap_t else 0.0, klr / 200)
        if max(Nc, Nt_) < 1.0:
            what = "แรงเป็นศูนย์ตามโครงถักข้อหมุน — ชิ้นส่วนยึดรั้ง ลดช่วงขื่อ/จันทัน"
        else:
            what = f"แรงอัด C = {Nc:,.0f} กก." if Nc >= Nt_ else f"แรงดึง T = {Nt_:,.0f} กก."
        out.append(Member("roof", f"{th} {name_s}", f"{what} · ยาว {L_:.2f} ม.",
                          f"Pa = Fa·A = {cap_c:,.0f} กก. · KL/r = {klr:.0f} (≤ 200) · ใช้ค่ามากกว่า: "
                          f"แรง/กำลัง {max(Nc / cap_c if cap_c else 0, Nt_ / cap_t if cap_t else 0) * 100:.0f} % , "
                          f"KL/r ÷ 200 {klr / 2:.0f} %", r_,
                          f"โครงถักข้อหมุน: แรงอกไก่ {P_post:,.0f} กก. ที่ยอด + จันทันกึ่งกลาง {R_mid:,.0f} กก. ×2",
                          qty=max(Nc, Nt_), qty_unit="กก.",
                          strength=max(Nc / cap_c if cap_c else 9.9, Nt_ / cap_t if cap_t else 0.0)))


def shed_info(s, rooms) -> dict:
    """A lean-to as wanic_building lays it: the plan's rectangles (a split minimal set cut at its step), each
    measured along the slope — ``run`` the longest wall-to-wall run, ``span`` the longest rafter span
    between its supports (the walls and the inner beam lines whose struts hold the rafters,
    :func:`wanic_building.shed_inner_lines`), ``inner`` whether any inner line holds them."""
    try:
        rects = B.roof_rects(rooms, s)
        if int(s.get("minimal") or 0) in B.SPLIT_SETS:
            rects = B._split_level(rects, s, rooms)[0]
        swap, flip = B._shed_frame(s.get("shed_drain", "back"))
        cols = B.nodes(rooms)
        run = span = 0.0
        inner = False
        for rc in rects:
            r = (rc[1], rc[0], rc[3], rc[2]) if swap else tuple(rc)
            if flip:
                r = (r[0], -r[3], r[2], -r[1])
            lines = B.shed_inner_lines(r, cols, swap, flip)
            inner = inner or bool(lines)
            ys = [r[1]] + lines + [r[3]]
            run = max(run, r[3] - r[1])
            span = max([span] + [b - a for a, b in zip(ys, ys[1:])])
        return {"run": run, "span": span, "inner": inner, "notch": shed_notch(rooms, rects, swap, float(s.get("overhang") or 0.0))}
    except Exception:                                  # noqa: BLE001 -- the bounding box's short side
        w_ = min(max(r["x"] + r["w"] for r in rooms) - min(r["x"] for r in rooms),
                 max(r["y"] + r["d"] for r in rooms) - min(r["y"] for r in rooms))
        return {"run": w_, "span": w_, "inner": False}


def shed_notch(rooms, rects, swap, ov=0.0) -> float:
    """How much farther than the overhang a lean-to's rafter reaches past the wall that holds it: over an L's
    open corner the house's rafter runs on under the next part's side barge (owner 27 Dec «ยื่นออกมารับ เฉพาะจุดที่
    วงกลม»), a cantilever of the notch's depth plus the overhang. 0 for a plain rectangle."""
    def along(r):
        return ((float(r["y"]), float(r["y"]) + float(r["d"])) if not swap
                else (float(r["x"]), float(r["x"]) + float(r["w"])))

    def cross(r):
        return ((float(r["x"]), float(r["x"]) + float(r["w"])) if not swap
                else (float(r["y"]), float(r["y"]) + float(r["d"])))
    box = [((rc[0], rc[2]) if not swap else (rc[1], rc[3]), (rc[1], rc[3]) if not swap else (rc[0], rc[2]))
           for rc in rects]
    c_lo, c_hi = min(b[0][0] for b in box) - ov, max(b[0][1] for b in box) + ov
    worst = 0.0
    n = max(int((c_hi - c_lo) / 0.05), 1)
    for i in range(n + 1):
        c = c_lo + (c_hi - c_lo) * i / n
        ext = [b[1] for b in box if b[0][0] - ov + 0.04 <= c <= b[0][1] + ov - 0.04]
        sup = [along(r) for r in rooms if cross(r)[0] - 1e-6 <= c <= cross(r)[1] + 1e-6]
        if not ext or not sup:
            continue
        for gap in (min(a for a, _b in sup) - min(a for a, _b in ext), max(b for _a, b in ext) - max(b for _a, b in sup)):
            if gap <= NOTCH_MAX + 1e-6:      # a deeper one (a warehouse's 10 m past a 2 m wing) is not a rafter's
                worst = max(worst, gap)      # cantilever: the wall plate is carried to the eave line instead
    return max(worst, 0.0)


#: the deepest L notch a lean-to rafter cantilevers across to the next part's barge (owner 27 Dec, CABIN1L: 1.5 m)
NOTCH_MAX = 2.0


def shed_share(s, b_, run, pitch) -> float:
    """α — the tie's share of a lean-to rafter's mid-span load through the strut (0 when the 3-D has no
    strut: the rafter's middle less than 0.3 m above the tie). Deflection compatibility of the rafter and
    the tie, both spanning the full run: P = 5/8·wL·α, α = EIt / (EIr + EIt)."""
    if run * math.tan(pitch) / 2 <= 0.3 or not s.get("struts", True):
        return 0.0
    sr = section(s.get("rafter") or "C 150×65×20×3.2")
    st = section(s.get("tiebeam") or s.get("ridge") or "C 150×65×20×3.2")
    kr = (b_["e_timber"] if sr["timber"] else b_["e_steel"]) * sr["I"]
    kt = (b_["e_timber"] if st["timber"] else b_["e_steel"]) * st["I"]
    return kt / (kr + kt) if kr + kt > 0 else 0.0


def _shed_frame(b_, out, s, run, q_plan, pitch, sinfo=None):
    """The lean-to's frame at each grid line (owner 10 Dec «ทุกทรงหลังคา จะต้องไม่มีวัสดุที่ไม่เกี่ยวข้อง»), as the 3-D
    builds it (wanic_building._roof_shed): a tie (ขื่อ) wall plate to wall plate, a post (ดั้ง) on it at the
    high wall up to the rafter, a strut (ตุ๊กตา) at mid width under the rafter. The rafter is then a beam of
    beam on the walls held at mid span by the strut, which shares the load with the tie below by their
    stiffness (deflection compatibility); the tie is a beam on the two walls with the strut's load at mid
    span plus its own weight."""
    rise = run * math.tan(pitch)
    if run < 1.0 or rise < 0.2:
        return
    fy = b_["fy_steel"]
    name_t = s.get("tiebeam") or s.get("ridge") or "C 150×65×20×3.2"
    name_p = s.get("post") or "C 100×50×20×2.3"
    name_s = s.get("strut") or name_p
    st, sp_, ss = section(name_t), section(name_p), section(name_s)
    sp_r = float(s.get("rafter_sp") or 1.0)
    w = q_plan * sp_r                                     # kg/m of plan along a rafter
    l_ = run / 2
    # the strut ties the rafter's middle to the tie's: the two beams (both run wall to wall) share the
    # load by stiffness — the rafter's mid-span sag under w less P equals the tie's under P,
    # 5wL⁴/384EIr − PL³/48EIr = PL³/48EIt → P = 5/8·wL · EIt/(EIr + EIt)
    inner = bool((sinfo or {}).get("inner"))
    a_ = 0.0 if inner else shed_share(s, b_, run, pitch)
    strut_on = a_ > 0
    R_mid = 0.625 * w * run * a_
    if inner:
        # ตุ๊กตาบนคานภายใน: the rafter continuous over the inner beam lines — the strut takes the middle
        # reaction of two spans, 1.25·w·l (l the longest span), down on to the ring beam
        l_in = float(sinfo["span"])
        P_in = 1.25 * w * l_in
        h_in = run * math.tan(pitch)
        cap, klr = _axial_cap(ss, max(h_in, 0.1), b_)
        out.append(Member("roof", f"ตุ๊กตา {name_s}",
                          f"P = {P_in:,.0f} กก. (จันทันต่อเนื่องบนคานภายใน ช่วง {l_in:.2f} ม.) · สูงไม่เกิน {h_in:.2f} ม.",
                          f"Pa = Fa·A = {cap:,.0f} กก. · KL/r = {klr:.0f} (≤ 200)",
                          max(P_in / cap if cap else 9.9, klr / 200),
                          f"ตุ๊กตาบนคานภายในทุกจันทัน ถ่ายแรงลงคานชั้นบน · w = {w:,.1f} กก./ม.",
                          qty=P_in, qty_unit="กก."))
        run_t = l_in                                     # the tie rests on the inner beam too
    else:
        run_t = run
    R_end = (w * run_t / 2) if inner else (w * run / 2 - R_mid / 2)
    fb = fb_allow(st, b_)
    # ขื่อ: the strut's load at mid span + its own weight, a beam on the two walls
    res = solve_beam([Span(run_t, st["kg_m"], P=[(run_t / 2, R_mid)] if R_mid else [])])
    Ma = fb * 1e4 * st["S"]
    E = b_["e_timber"] if st["timber"] else b_["e_steel"]
    dl = (R_mid * (run_t * 100) ** 3 / (48 * E * st["I"] * 1e8) if st["I"] else 0.0) + \
        (5 * st["kg_m"] / 100 * (run_t * 100) ** 4 / (384 * E * st["I"] * 1e8) if st["I"] else 0.0)
    r_t = max(res.Mmax / Ma if Ma else 9.9, dl / (run_t * 100 / 360))
    out.append(Member("roof", f"ขื่อ {name_t}",
                      f"P ตุ๊กตา {R_mid:,.0f} กก. กลางช่วง + น้ำหนักตัวเอง · M = {res.Mmax:,.1f} กก.-ม. · "
                      f"โก่ง {dl:.2f} ซม.",
                      f"Ma = Fb·S = {Ma:,.0f} กก.-ม. · L/360 = {run_t * 100 / 360:.2f} ซม.", r_t,
                      (f"เพิงหมาแหงน: ขื่อพาดผนังถึงผนัง {run:.2f} ม." if not inner else
                       f"เพิงหมาแหงน: ขื่อวางบนผนังและคานภายใน ช่วงยาวสุด {run_t:.2f} ม."), res, qty=R_mid, qty_unit="กก."))
    for nm, sec, L_, P_, th in ((name_p, sp_, rise, R_end, "ดั้ง"), (name_s, ss, rise / 2, R_mid, "ตุ๊กตา")):
        if th == "ตุ๊กตา" and not strut_on:
            continue
        cap, klr = _axial_cap(sec, L_, b_)
        r_ = max(P_ / cap if cap else 9.9, klr / 200)
        out.append(Member("roof", f"{th} {nm}",
                          (f"P = {P_:,.0f} กก. (จันทันช่วงยาวสุด {run_t:.2f} ม. บนคานภายใน) · สูง {L_:.2f} ม."
                           if inner else
                           f"P = {P_:,.0f} กก. (จันทันพาด {run:.2f} ม. ร่วมกับขื่อตามความแข็ง EI) · สูง {L_:.2f} ม."),
                          f"Pa = Fa·A = {cap:,.0f} กก. · KL/r = {klr:.0f} (≤ 200) · ใช้ค่ามากกว่า: "
                          f"P/Pa {P_ / cap * 100 if cap else 0:.0f} % , KL/r ÷ 200 {klr / 2:.0f} %", r_,
                          ("เสารับจันทันที่ผนังสูง" if th == "ดั้ง" else "รับจันทันกึ่งกลาง ถ่ายลงขื่อ")
                          + f" · w = {w:,.1f} กก./ม.", qty=P_, qty_unit="กก.",
                          strength=P_ / cap if cap else 9.9))


def stacked_floors(data):
    fl, _sk = B.stacked(data)
    return fl


# ---- serviceability and code minimums (ACI 318 / วสท. 011008) --------------------------------

def fy_factor(fy_ksc: float) -> float:
    """ACI Table 9.5(a) is for fy = 60 ksi; other steels × (0.4 + fy/100 000 psi)."""
    return 0.4 + fy_ksc * 14.2233 / 100000.0


def beam_hmin(L: float, cont_l: bool, cont_r: bool, cant: bool, fy: float) -> float:
    """Minimum beam depth that needs no deflection calculation (m)."""
    div = 8.0 if cant else 21.0 if (cont_l and cont_r) else 18.5 if (cont_l or cont_r) else 16.0
    return L / div * fy_factor(fy)


def _ground_slab(out, sl, spc, rm, t, bar, fc):
    """พื้นวางบนดิน (GS, course Lesson 10): ≥ 10 cm, fc′ ≥ 150 ksc, the bars ≥ 0.0025bt (the course's
    figure, either grade — a welded mesh SW485/515 0.0015bt), spaced ≤ 3t, 2.5 cm ≤ cover ≤ t/2; a panel
    ≤ 9 m (else a joint 2–2.5 cm), on compacted soil that is not clay; outside, the edge thickened 1.5t."""
    a, b2 = sorted((float(rm["w"]), float(rm["d"])))
    mesh = bool(bar) and str(spc.get("bars", "")).upper().startswith(("WM", "MESH"))
    rho = 0.0015 if mesh else 0.0025
    As_min = rho * 100 * t * 100
    As = bar.area / bar.s if bar and bar.s else 0.0
    s_max = 3 * t
    r = max(0.10 / t if t else 9.9, As_min / As if As else 9.9,
            (bar.s / s_max) if bar and bar.s else 9.9, 150.0 / fc if fc else 9.9)
    notes = []
    if b2 > 9.0 + 1e-9:
        notes.append(f"แผ่นยาว {b2:.2f} ม. > 9 ม. — เว้นรอยต่อกว้าง 2–2.5 ซม.")
    if any(w_ in str(rm.get("name") or "") for w_ in B.OPEN_OUT_WORDS):
        notes.append(f"พื้นภายนอก: ขอบพื้นหนา ≥ 1.5t = {1.5 * t * 100:.0f} ซม. กันดินไหล")
    out.append(Member("slab", f"{sl['mark']} {rm.get('name', '')} พื้นวางบนดิน {a:.2f}×{b2:.2f} ม.",
                      f"หนา {t * 100:.0f} ซม. · As {As:.2f} ซม.²/ม. · @{(bar.s if bar and bar.s else 0) * 100:.0f} ซม.",
                      f"≥ 10 ซม. · As,min {rho:g}bt = {As_min:.2f} · ระยะ ≤ 3t = {s_max * 100:.0f} ซม. · fc′ ≥ 150",
                      r, "พื้นวางบนดินบดอัดแน่น (ไม่ใช่ดินเหนียว) ระยะหุ้ม 4 ซม. (สัมผัสดิน มยผ. 1101-64 ตาราง 13) ≤ c ≤ t/2 (Lesson 10, มยผ. 1103-64)"
                      + "".join(f" · {x}" for x in notes),
                      qty=t * 100, qty_unit="ซม. (หนา)"))
    out[-1].strength = r
    out[-1].notes = notes


def cant_slab_check(out, sl, spc, rm, b_, E, level_rooms) -> tuple:
    """พื้นยื่น ค.ส.ล. / กันสาด ค.ส.ล. (owner 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»): a strip
    1 m wide fixed at the beam — Mu = wu L²/2 on the top bars, Vu = wu L, the least thickness L/10 (ACI 9.5(a)),
    the beam it hangs from (none on its line: NG), and the moment at its root: taken on by the slab on the far
    side of the beam, else the beam's torsion against the threshold φ·0.265√fc′·Acp²/pcp (ACI 318-99 11.6.1 —
    over it the beam needs torsion bars, not designed here). Returns (wu, dead, ll) kg/m² for the beam."""
    fc, conc = b_["fc"], b_["concrete"]
    D_, L_ = factors(b_)
    t = float(spc.get("t", 0.10))
    Lc = float(rm["cant_L"])
    ax, c, (s0, s1) = rm["hold"]
    span = s1 - s0
    name = str(rm.get("name") or "")
    if "กันสาด" in name:
        ll, ll_why = LL_CANOPY, f"กันสาดคอนกรีต {LL_CANOPY:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11)"
    else:
        ll, ll_why = room_live(b_, rm)
    dead = t * conc + b_["finish"] + room_extra(rm, b_["finish"])[0]
    wu = D_ * dead + L_ * ll
    Mu = wu * Lc * Lc / 2.0
    Vu = wu * Lc
    bar = R.parse_bar(spc.get("bars"))
    d = t - R.slab_cover(spc, rm) - (bar.d / 2000.0 if bar else 0.005)
    if bar and bar.s and d > 0:
        As = bar.area / bar.s
        if b_["method"] == "SDM":
            aa = As * fy_of(bar, b_) / (0.85 * fc * 100)
            cap = phi(b_, "flex") * As * fy_of(bar, b_) * (d * 100 - aa / 2) / 100
        else:
            cap = wsd_moment(As, 0.0, fs_of(bar, b_), 100.0, d * 100, 0.0, fc, b_.get("qc", True)) / 100
    else:
        As, cap = 0.0, 0.0
    Vc = (phi(b_, "shear") * 0.53 if b_["method"] == "SDM" else 0.29) * math.sqrt(fc) * 100 * max(d, 0) * 100
    tmin = slab_tmin(Lc, span, True, 0, fy_of(bar, b_) if bar else b_["fy_rb"], cant=True)
    lvl = sl.get("floor", 0)
    # the beam it hangs from: on its line, along the whole of it
    held = 0.0
    beam = None
    for e in E["beams"]:
        if e["level"] != lvl:
            continue
        (x0, y0), (x1, y1) = e["p0"], e["p1"]
        if ax == "x" and abs(y0 - c) < 1e-3 and abs(y1 - c) < 1e-3:
            a_, b2_ = sorted((x0, x1))
        elif ax == "y" and abs(x0 - c) < 1e-3 and abs(x1 - c) < 1e-3:
            a_, b2_ = sorted((y0, y1))
        else:
            continue
        ov = min(b2_, s1) - max(a_, s0)
        if ov > 0:
            held += ov
            beam = beam or e
    r_hold = 0.0 if held >= span - 0.02 else 9.9
    notes = []
    if r_hold > 1:
        notes.append(f"ไม่มีคานรับตลอดแนว (มีคาน {held:.2f} จาก {span:.2f} ม.) — ต้องวางบนคาน")
    # the moment at the root: a slab on the far side of the beam takes it on (the top bars run into it)
    dx, dy = B.CANT_DIRS[rm["cant_slab"]]
    inner = False
    for r_ in level_rooms.get(lvl, []):
        if r_ is rm or r_.get("cant_slab"):
            continue
        rx0, ry0, rx1, ry1 = r_["x"], r_["y"], r_["x"] + r_["w"], r_["y"] + r_["d"]
        if ax == "x":
            edge = ry1 if dy > 0 else ry0
            if abs(edge - c) < 1e-3 and min(rx1, s1) - max(rx0, s0) >= span - 0.02:
                inner = True
        else:
            edge = rx1 if dx > 0 else rx0
            if abs(edge - c) < 1e-3 and min(ry1, s1) - max(ry0, s0) >= span - 0.02:
                inner = True
    r_tor = 0.0                                  # the torsion itself is the beam's (beam_torsion)
    fy_ = fy_of(bar, b_) if bar else b_["fy_rb"]
    ld = (max(0.06 * bar.area * fy_ / math.sqrt(fc), 0.0057 * bar.d / 10 * fy_, 30.0) / 100) if bar else 0.30
    if inner:
        notes.append(f"โมเมนต์ที่โคนถ่ายเข้าพื้นช่วงในที่ต่อเนื่องข้ามคาน — เหล็กบน {spc.get('bars', '')} "
                     f"ยื่นเข้าพื้นด้านใน ≥ ld = {ld:.2f} ม. (ACI 318-63)")
    elif beam is not None:
        bs = E["lib"].get(beam["mark"], {})
        bw, h = float(bs.get("b", 0.2)) * 100, float(bs.get("h", 0.4)) * 100           # cm
        Tu = (1.4 * dead + 1.7 * ll) * Lc * Lc / 2.0 * span / 2.0                      # kg·m at each support
        Tth = phi(b_, "shear") * 0.265 * math.sqrt(fc) * (bw * h) ** 2 / (2 * (bw + h)) / 100   # kg·m
        over = Tu > Tth
        if over:                                 # the beam's torsion bars: checked with the beam (analyse)
            rm["_tor"] = {"Tu": Tu, "Tth": Tth, "level": lvl, "axis": ax, "line": c, "span": (s0, s1),
                          "mark": beam["mark"], "slab": sl["mark"]}
        notes.append(f"ไม่มีพื้นด้านในถ่วง — คาน {beam['mark']} รับแรงบิด Tu = {Tu:,.0f} กก.-ม. ที่ปลาย "
                     f"(1.4D + 1.7L) เทียบเกณฑ์ไม่ต้องคิดแรงบิด φ·0.265√fc′·Acp²/pcp = {Tth:,.0f} กก.-ม. "
                     "(ACI 318-99 ข้อ 11.6.1)" + (" — เกินเกณฑ์: ตรวจเหล็กปลอกรับแรงบิดในรายการคาน" if over else "")
                     + f" · เหล็กบนงอฝังในคาน ≥ ld = {ld:.2f} ม.")
    r_m = Mu / cap if cap else 9.9
    r_v = Vu / Vc if Vc > 0 else 9.9
    r_t = tmin / t if t else 9.9
    r = max(r_m, r_v, r_t, r_hold, r_tor)
    out.append(Member("slab", f"{sl['mark']} {name} ยื่น {Lc:.2f} ม. ยาว {span:.2f} ม.",
                      f"Mu = wuL²/2 = {Mu:,.1f} กก.-ม./ม. · Vu = {Vu:,.0f} กก./ม.",
                      ("φMn = " if b_["method"] == "SDM" else "M ยอมให้ = ") + f"{cap:,.1f} กก.-ม./ม. (เหล็กบน {spc.get('bars', '')}) · Vc = {Vc:,.0f}", r,
                      f"พื้นยื่นยึดแน่นที่คาน ปลายอิสระ 3 ด้าน · wu = {wu:,.0f} กก./ตร.ม. · หนา {t * 100:.0f} ซม. ≥ L/10 = "
                      f"{tmin * 100:.1f} ซม. (ACI 9.5(a))" + (" — บางกว่า" if r_t > 1 else "")
                      + "".join(f" · {x}" for x in notes),
                      qty=wu, qty_unit="กก./ตร.ม. (คน/ของวางเพิ่ม)", qty_factor=L_))
    out[-1].strength = max(r_m, r_v, r_tor)
    out[-1].notes = notes
    out[-1].dl = (f"{dead:,.0f} กก./ตร.ม. (พื้น ค.ส.ล. {t:.2f} × {conc:,.0f} = {t * conc:,.0f} + ผิว/ฝ้า "
                  f"{b_['finish']:g}) — ถ่ายลงคาน {beam['mark'] if beam else '?'} {dead * Lc:,.0f} กก./ม.")
    out[-1].ll = (ll_why or ll_text(b_, ll, "")) + f" — ถ่ายลงคาน {ll * Lc:,.0f} กก./ม."
    return wu, dead, ll


def beam_torsion(out, tor, spec, res, b_) -> None:
    """The beam a cantilever slab hangs from with no slab behind it (:func:`cant_slab_check`): its torsion by
    ACI 318-99 11.6 (space truss θ = 45°) — the section limit √((Vu/bwd)² + (Tu·ph/1.7Aoh²)²) ≤ φ(Vc/bwd +
    2.12√fc′) (ksc), the closed stirrups At/s = Tu/(2φAo·fyv) per leg on top of the shear's share Av/2s, and
    the longitudinal bars Al = At/s·ph·fyv/fyl spread round the section, over the flexural bars."""
    fc = b_["fc"]
    st = R.parse_bar(spec.get("stir"))
    bw, h = float(spec.get("b", 0.2)) * 100, float(spec.get("h", 0.4)) * 100
    d = R.beam_depth(spec) * 100
    cov = R.cover_of(spec, "beam") * 100
    ds = (st.d if st else 6) / 10.0
    x1, y1 = bw - 2 * cov - ds, h - 2 * cov - ds
    Aoh, ph = max(x1 * y1, 1e-6), 2 * (x1 + y1)
    Ao = 0.85 * Aoh
    ph_ = phi(b_, "shear")
    Tu = tor["Tu"] * 100                                       # kg·cm
    fyv = fy_of(st, b_) if st else b_["fy_rb"]
    fyl = float(b_.get("fy_db") or 4000.0)
    At_s = Tu / (2 * ph_ * Ao * fyv)                           # cm²/cm, one leg
    sdm = b_["method"] == "SDM"
    Vu = res.Vmax * (1.0 if sdm else 1.7)                      # WSD: the service shear × 1.7 (the safe side)
    Vc = 0.53 * math.sqrt(fc) * bw * d
    Vs = max(Vu / ph_ - Vc, 0.0)
    Av_2s = Vs / (fyv * d) / 2.0                               # cm²/cm, one leg
    prov = (st.area / (st.s * 100)) if st and st.s else 0.0
    lhs = math.hypot(Vu / (bw * d), Tu * ph / (1.7 * Aoh * Aoh))
    rhs = ph_ * (Vc / (bw * d) + 2.12 * math.sqrt(fc))
    Al = At_s * ph * fyv / fyl
    Acp = bw * h
    Al_min = max(1.33 * math.sqrt(fc) * Acp / fyl - max(At_s, 0.88 * bw / fyv) * ph * fyv / fyl, 0.0)  # ACI 11.6.5.3
    Al_need = max(Al, Al_min) if Tu > 0 else 0.0
    web = R.parse_bar(spec.get("web"))
    Al_prov = (web.n * web.area) if web and web.n else 0.0
    r_al = (Al_need / Al_prov if Al_prov else 9.9) if Al_need > 1e-6 else 0.0
    r_st = (At_s + Av_2s) / prov if prov else 9.9
    r = max(r_st, lhs / rhs if rhs else 9.9, r_al)
    need_s = (st.area / (At_s + Av_2s) / 100) if st and At_s + Av_2s > 0 else 0.0
    m = Member("beam", f"{tor['mark']} รับแรงบิดจากพื้นยื่น {tor['slab']} (แนว {tor['axis']} = {tor['line']:.2f} ม.)",
               f"Tu = {tor['Tu']:,.0f} กก.-ม. · Vu = {Vu:,.0f} กก. · ต้องการ At/s + Av/2s = {(At_s + Av_2s) * 100:.3f} "
               "ซม.²/ม. ต่อขา",
               f"ปลอกปิด {spec.get('stir', '')} = {prov * 100:.3f} ซม.²/ม. ต่อขา · หน้าตัด {lhs:,.1f} ≤ {rhs:,.1f} กก./ซม.²",
               r, f"ACI 318-99 ข้อ 11.6 (θ = 45°, Ao = 0.85Aoh = {Ao:,.0f} ซม.², ph = {ph:.0f} ซม.) · ปลอกต้องปิดรอบ "
                  "งอขอ 135° · เหล็กยืนรับแรงบิด Al = At/s·ph·fyv/fyl = "
                  f"{Al:.2f} ซม.² (ขั้นต่ำ ข้อ 11.6.5.3 = {Al_min:.2f}) ใช้เหล็กข้าง "
                  f"{spec.get('web') or '—'} = {Al_prov:.2f} ซม.² (เพิ่มจากเหล็กรับโมเมนต์ · ระยะห่าง ≤ 30 ซม. "
                  "· ฝังเข้าเสา ld)"
               + (f" · ปลอกต้องถี่ขึ้นเป็น @{need_s * 100:.0f} ซม." if r_st > 1 and need_s else ""))
    m.strength = r
    m.tor = {"mark": tor["mark"], "need": At_s + Av_2s, "section": lhs / rhs if rhs else 9.9, "Al": Al_need,
             "web_ok": r_al <= 1.0}   # for the autodesign
    m.dl = f"บิดจากพื้นยื่น {tor['slab']} (DL)"
    m.ll = f"บิดจากพื้นยื่น {tor['slab']} (LL ข้อ 11)"
    out.append(m)


def canopy_checks(E, b_) -> tuple:
    """กันสาดเหล็กหน้าประตู (owner 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»), service loads, ASD as the
    roof steel: the sheet (6 กก./ตร.ม., metal sheet in the loads table) on a front tube and the wall, the front tube
    a span between the two arms with its overhangs, each arm a cantilever from the wall carrying half the front tube
    at its tip — Fb = 0.6Fy, the deflection L/«defl»; the wind's lift (b_ wind) less the dead load reverses them; what
    the arms hand the wall (M, V: the anchors' demand, chosen from the anchor maker's table) and the whole load down the
    wall to the ground beam: point loads at the arms. Returns (members, [(axis, line, along, Pd, Pl, text)])."""
    spots = B.canopy_spots(E)
    if not spots:
        return [], []
    fy, Es = float(b_["fy_steel"]), float(b_["e_steel"])
    lim_d = float(b_["defl"])
    sec = section(B.CANOPY_TUBE)
    arm = section(B.CANOPY_ARM)
    Fa = 0.6 * fy * 1e4 * arm["S"]
    EIa = Es * 1e4 * arm["I"]
    cosp = math.cos(math.radians(B.CANOPY_PITCH))
    DL, LL, WIND = 6.0, float(b_["ll_roof"]), float(b_["wind"])
    Fb = 0.6 * fy * 1e4 * sec["S"]                               # kg·m
    EI = Es * 1e4 * sec["I"]                                     # kg·m²
    mem, loads = [], []
    sp = max(spots, key=lambda q: q["W"])                         # every canopy the same frame: the widest checked
    W, D = sp["W"], sp["D"]
    Ls = D / cosp                                                # the arm, along its slope
    gap = W - 2 * 0.10                                           # the arms 0.10 in from each end
    over = 0.10
    # the front tube: half the sheet's span (D/2) on it, its own weight
    wf_d = DL * D / 2 + sec["kg_m"]
    wf_l = LL * D / 2
    wf = wf_d + wf_l
    Mf = max(wf * gap ** 2 / 8 - wf * over ** 2 / 2, wf * over ** 2 / 2)
    df = 5 * wf * gap ** 4 / (384 * EI) if EI else 9.9
    rf = max(Mf / Fb if Fb else 9.9, df / (gap / lim_d))
    llt = f"หลังคา {LL:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · ลม {WIND:g} กก./ตร.ม."
    m = Member("roof", f"กันสาดหน้าประตู · ท่อหน้า {B.CANOPY_TUBE} ช่วง {gap:.2f} ม.",
               f"M = {Mf:,.1f} กก.-ม. · แอ่น {df * 1000:.1f} มม.",
               f"Ma = 0.6Fy·S = {Fb:,.1f} กก.-ม. · ยอมให้ {gap / lim_d * 1000:.1f} มม. (L/{lim_d:g})", rf,
               f"รับแผ่นมุงครึ่งระยะยื่น {D / 2:.2f} ม. · กว้าง {W:.2f} ม. · {len(spots)} ชุด",
               qty=wf, qty_unit="กก./ม.")
    m.strength = Mf / Fb if Fb else 9.9
    m.dl = f"{wf_d:,.1f} กก./ม. (เมทัลชีท {DL:g} กก./ตร.ม. × {D / 2:.2f} ม. + ท่อเอง {sec['kg_m']:.2f})"
    m.ll = f"{wf_l:,.1f} กก./ม. · " + llt
    mem.append(m)
    # each arm: the front tube's reaction at its tip, its own weight
    Pd = wf_d * W / 2
    Pl = wf_l * W / 2
    Ma = (Pd + Pl) * Ls + arm["kg_m"] * Ls ** 2 / 2
    Va = Pd + Pl + arm["kg_m"] * Ls
    da = (Pd + Pl) * Ls ** 3 / (3 * EIa) + arm["kg_m"] * Ls ** 4 / (8 * EIa) if EIa else 9.9
    # the wind's lift on the half canopy each arm takes, less its dead load (no live load with the wind)
    # (half the sheet's lift reaches the front tube, so the arm's tip; the other half the wall directly)
    lift = WIND * W / 2 * D / 2 - Pd
    Mup = max(lift * Ls - arm["kg_m"] * Ls ** 2 / 2, 0.0)
    ra = max(max(Ma, Mup) / Fa if Fa else 9.9, da / (Ls / lim_d))
    m = Member("roof", f"กันสาดหน้าประตู · แขนยื่น {B.CANOPY_ARM} ยื่น {Ls:.2f} ม. (2 แขน/ชุด)",
               f"M = {Ma:,.1f} กก.-ม. · แอ่นปลาย {da * 1000:.1f} มม." + (f" · ลมยก M = {Mup:,.1f}" if Mup else ""),
               f"Ma = 0.6Fy·S = {Fa:,.1f} กก.-ม. · ยอมให้ {Ls / lim_d * 1000:.1f} มม. (L/{lim_d:g})", ra,
               f"ที่ยึดผนัง M {Ma:,.1f} กก.-ม. V {Va:,.1f} กก. · พุกเข้า ค.ส.ล. ตามตารางผู้ผลิต",
               qty=Pd + Pl, qty_unit="กก. ที่ปลายแขน")
    m.strength = max(Ma, Mup) / Fa if Fa else 9.9
    m.dl = f"P {Pd:,.1f} กก. ที่ปลาย (ท่อหน้า + เมทัลชีท) + แขนเอง {sec['kg_m']:.2f} กก./ม."
    m.ll = f"P {Pl:,.1f} กก. ที่ปลาย · " + llt
    mem.append(m)
    # down the wall to the ground beam: the whole canopy, at the two arms
    for q in spots:
        Wq, Dq = q["W"], q["D"]
        pd_ = (DL * Wq * Dq + sec["kg_m"] * (Wq - 0.10) + arm["kg_m"] * 2 * Dq / cosp) / 2
        pl_ = LL * Wq * Dq / 2
        for side in (-1, 1):
            loads.append((q["axis"], q["line"], q["at"] + side * (Wq / 2 - 0.10), pd_, pl_,
                          f"กันสาดหน้าประตู แขนยึดผนังเหนือประตู → ผนัง → คานคอดิน"))
    return mem, loads


def precast_choice(spc: dict, span: float, need: float) -> dict:
    """พื้นสำเร็จรูป: the plank for ``span`` carrying ``need`` (kg/m² laid on top). ``pc_type`` "auto" picks
    the lightest plank + wire set from the maker's table (:mod:`wanic_precast_catalog`), a catalogue
    key (e.g. ``HC60x600/204``) picks its wire set; anything else keeps the typed pc_allow / pc_span.
    Returns {own (plank + topping kg/m²), allow, mx, label, key, wire}."""
    from core import wanic_precast_catalog as PC
    typ = str(spc.get("pc_type") or "manual").strip()
    top = float(spc.get("topping") or 0.05)
    if typ == "auto" or typ in PC.TABLES:
        fam = typ if typ in PC.TABLES else ""
        c = PC.select(span, need, top, family=fam, maker=str(spc.get("pc_maker") or "CPAC"))
        if fam and not c:
            # the chosen plank does not carry it: report the strongest wire set so the card shows NG
            e = PC.TABLES[fam]
            extra = max(round(top * 100) - e["topping"], 0) / 100.0 * PC.CONC
            w_ = max(e["rows"], key=lambda k: PC.allow_at(e, k, span))
            c = {"key": fam, "wire": w_, "kg": e["kg"] + extra, "allow": max(PC.allow_at(e, w_, span) - extra, 0.0),
                 "mx": PC.max_span(e, w_, need + extra), "t": e["t"], "w": e["w"]}
        if c:
            return {"own": c["kg"], "allow": c["allow"] or 1e-6, "mx": c["mx"] or 1e-6, "key": c["key"],
                    "wire": c["wire"], "label": PC.label(c["key"], c["wire"])}
        return {"own": float(spc.get("pc_weight") or 240.0), "allow": 1e-6, "mx": 1e-6, "key": "", "wire": "",
                "label": "ไม่มีแผ่นในตารางผู้ผลิตที่รับได้ — ลดช่วงพาด/เพิ่มคาน"}
    return {"own": float(spc.get("pc_weight") or 240.0), "allow": float(spc.get("pc_allow") or 0),
            "mx": float(spc.get("pc_span") or 0), "key": "", "wire": "", "label": "ค่าจากตารางผู้ผลิตที่กรอกเอง"}


def slab_notes(rm, sl, t: float, dead: float, live: float, wall: float, E=None, s=None) -> list:
    """The course's rules a slab is told about (Lessons 6–7): an outside / roof slab two layers of bars and
    12 cm; a wall standing on the slab wants a beam under it; the live load ≤ 3 × the dead load of a two-way
    slab; a stair opening wants beams around it."""
    out = []
    name = str(rm.get("name") or "")
    if any(w_ in name for w_ in B.OPEN_OUT_WORDS + ("ดาดฟ้า", "หลังคา")):
        out.append("พื้นภายนอก/หลังคา: เสริมเหล็ก 2 ชั้น (บนกันร้าวจากอุณหภูมิ)"
                   + (f" และควรหนา ≥ 12 ซม. (ตอนนี้ {t * 100:.0f})" if t < 0.12 - 1e-9 else ""))
    if wall > 1.0:
        out.append(f"มีผนังก่อวางบนพื้น (+{wall:,.0f} กก./ตร.ม.) — ควรใส่คานรับใต้แนวผนัง กันพื้นแอ่น ผนังร้าว")
    if dead > 0 and live > 3.0 * dead:
        out.append(f"น้ำหนักจร {live:,.0f} > 3 เท่าน้ำหนักคงที่ {dead:,.0f} — เกินขอบเขตวิธีสัมประสิทธิ์")
    if E is not None and s is not None:
        try:
            holes = B.holes_by_floor(E).get(sl.get("floor", 0)) or []
        except Exception:                                      # noqa: BLE001 — a note, never the calc
            holes = []
        x0, y0, x1, y1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
        for hx0, hy0, hx1, hy1 in holes:
            if min(x1, hx1) - max(x0, hx0) > 0.05 and min(y1, hy1) - max(y0, hy0) > 0.05:
                out.append("มีช่องเปิด (บันได) ในพื้น — ใส่คานรอบช่องเปิด กันพื้นฉีกที่มุม")
                break
    return out


def slab_tmin(a: float, b: float, oneway: bool, disc: int, fy: float, cant: bool = False) -> float:
    """Minimum slab thickness (m): one-way per ACI 9.5(a) — simple L/20, one end continuous L/24, both
    L/28, a cantilever L/10; two-way as วสท. practice — perimeter / 180 and never under 9 cm."""
    if oneway or cant:
        div = 10.0 if cant else 20.0 if disc >= 3 else 24.0 if disc == 2 else 28.0
        return max(0.08, a / div * fy_factor(fy))
    return max(0.09, 2 * (a + b) / 180.0)


def ext_neg_moments(spans) -> tuple:
    """ACI coefficient at an exterior end built into a column: −wL²/16
    (the stiffness analysis takes that end as a hinge)."""
    def wbar(sp):
        tot, _m = _span_loads(sp)
        return tot / sp.L if sp.L else 0.0
    left = 0.0 if not spans or spans[0].cant else wbar(spans[0]) * spans[0].L ** 2 / 16.0
    right = 0.0 if not spans or spans[-1].cant else wbar(spans[-1]) * spans[-1].L ** 2 / 16.0
    return left, right


def beam_deflection(L, spec, b_, Mm, Ml, Mr) -> float:
    """Long-term deflection (m) of a span under its service moments
    (kg·m; Mm sagging +, Ml/Mr the end moments, hogging −) — ACI 9.5.2:
    Branson's Ie, Δ = 5L²/(48 Ec Ie)·(Mm − 0.1(Ma + Mb)), × (1 + λ),
    λ = 2 / (1 + 50ρ′)."""
    fc = b_["fc"]
    bw, h = float(spec.get("b", 0.2)) * 100, float(spec.get("h", 0.4)) * 100     # cm
    d = R.beam_depth(spec) * 100
    Ec = 15100.0 * math.sqrt(fc)                                                   # ksc
    n = 2.04e6 / Ec
    bot, top = R.parse_bar(spec.get("bot")), R.parse_bar(spec.get("top"))
    As = bot.n * bot.area if bot and bot.n else 0.5
    As2 = top.n * top.area if top and top.n else 0.0
    Ig = bw * h ** 3 / 12.0
    fr = 2.0 * math.sqrt(fc)
    Mcr = fr * Ig / (h / 2.0)                                                     # kg·cm
    nA = n * As
    kd = (-nA + math.sqrt(max(nA * nA + 2 * bw * nA * d, 0.0))) / bw
    Icr = bw * kd ** 3 / 3.0 + nA * (d - kd) ** 2
    Ma = max(Mm, 1e-6) * 100.0
    Ie = Ig if Ma <= Mcr else min(Ig, (Mcr / Ma) ** 3 * Ig + (1 - (Mcr / Ma) ** 3) * Icr)
    Mnet = max(Mm - 0.1 * (abs(min(Ml, 0.0)) + abs(min(Mr, 0.0))), 0.0) * 100.0
    Lc = L * 100.0
    di = 5.0 * Lc * Lc / (48.0 * Ec * Ie) * Mnet                                 # cm
    lam = 2.0 / (1.0 + 50.0 * As2 / (bw * d))
    return di * (1.0 + lam) / 100.0


def column_magnifier(spec, b_, Pu: float, Lu: float, k: float = 1.0) -> tuple:
    """ACI 10.12 non-sway magnifier: (kLu/r, δns); δns = Cm/(1 − Pu/0.75Pc)
    with Cm = 1.0 (minimum eccentricity), EI = 0.4EcIg/(1 + βd), βd = 0.6;
    no magnification when kLu/r ≤ 22. δ = 9.9 when Pu ≥ 0.75Pc (buckles)."""
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    rmin = 0.3 * min(b, h)
    slender = k * Lu / rmin if rmin else 99.0
    if slender <= 22.0:
        return slender, 1.0
    Ec = 15100.0 * math.sqrt(b_["fc"]) * 1e4                                       # kg/m²
    Ig = max(b, h) * min(b, h) ** 3 / 12.0                                         # m⁴, about the weak axis
    EI = 0.4 * Ec * Ig / 1.6
    Pc = math.pi ** 2 * EI / (k * Lu) ** 2                                         # kg
    if Pu >= 0.75 * Pc:
        return slender, 9.9
    return slender, max(1.0, 1.0 / (1.0 - Pu / (0.75 * Pc)))


def _along(e, axis) -> tuple:
    """A beam segment's (low, high) coordinate along its axis."""
    a, b = (e["p0"][0], e["p1"][0]) if axis == "x" else (e["p0"][1], e["p1"][1])
    return min(a, b), max(a, b)


#: the least / most a size may be before it is surely a typing slip (m) — owner, 9 Dec: a roof beam typed
#: a few cm deep stopped the whole calc with «math domain error»; now it is named and the rest computed
_SIZE_RANGE = {"beam": {"b": (0.10, 1.50), "h": (0.15, 2.50)},
               "column": {"b": (0.10, 1.50), "h": (0.10, 1.50)},
               "stump": {"b": (0.10, 1.50), "h": (0.10, 1.50)},
               "footing": {"w": (0.30, 8.00), "l": (0.30, 8.00), "t": (0.15, 2.00), "depth": (0.30, 6.00)},
               "slab": {"t": (0.05, 0.60)}}
_BAR_KEYS = {"beam": ("top", "bot", "stir"), "column": ("main", "tie"), "stump": ("main", "tie"),
             "footing": ("bars",), "slab": ("bars",)}
_SIZE_TH = {"b": "กว้าง", "h": "ลึก", "w": "กว้าง", "l": "ยาว", "t": "หนา", "depth": "ลึกถึงใต้ฐาน"}


def input_problems(data):
    """(data to compute with, [Member…]): every member size or bar of the library that cannot be right —
    blank, not a number, a few centimetres, or typed in cm — is named as a failing item (ratio 9.9) and the
    standard value used for the rest, so one slip never stops the whole calc."""
    import copy
    lib = B.library_of(data)
    fixed, out = {}, []
    for mark, spec in lib.items():
        kind = spec.get("kind")
        base = B.DEFAULT_LIB.get(mark) or next((v for v in B.DEFAULT_LIB.values() if v.get("kind") == kind), {})
        for k, (lo, hi) in _SIZE_RANGE.get(kind, {}).items():
            raw = spec.get(k)
            try:
                v = float(raw)
                ok = lo - 1e-9 <= v <= hi + 1e-9 and math.isfinite(v)
            except (TypeError, ValueError):
                v, ok = None, False
            if not ok and k in base:
                fixed.setdefault(mark, {})[k] = base[k]
                why = ("ว่างหรือไม่ใช่ตัวเลข" if v is None else
                       f"{v:g} ม. น้อยเกินจริง (ไม่น้อยกว่า {lo:.2f} ม.)" if v < lo else
                       f"{v:g} ม. มากเกินจริง — ใส่เป็นเมตร ไม่ใช่เซนติเมตร (ไม่เกิน {hi:.2f} ม.)")
                out.append(Member(_GROUP_OF.get(kind, "beam"), f"{mark} ค่าที่ใส่ผิด: {_SIZE_TH.get(k, k)}",
                                  f"{_SIZE_TH.get(k, k)} = {raw!r}" if v is None else f"{_SIZE_TH.get(k, k)} = {v:g} ม.",
                                  f"{lo:.2f}–{hi:.2f} ม.", 9.9,
                                  f"{why} — แก้ที่ตารางเบอร์ {mark} (ระหว่างนี้คำนวณด้วย {base[k]:g} ม.)"))
        for k in _BAR_KEYS.get(kind, ()):
            raw = spec.get(k)
            bar = R.parse_bar(raw)
            need_s = k in ("stir", "tie", "bars")
            bad = bar is None or not bar.d or (need_s and not bar.s) or (not need_s and not bar.n)
            if bad and k in base:
                fixed.setdefault(mark, {})[k] = base[k]
                out.append(Member(_GROUP_OF.get(kind, "beam"), f"{mark} ค่าที่ใส่ผิด: เหล็ก {k}",
                                  f"«{raw}» อ่านไม่ได้", "เช่น 2-DB12 · RB6@0.15", 9.9,
                                  f"เขียนเหล็กไม่ถูกแบบ — แก้ที่ตารางเบอร์ {mark} (ระหว่างนี้ใช้ {base[k]})"))
        if kind == "footing":
            try:
                int(float(spec.get("piles") or 0))
            except (TypeError, ValueError):
                fixed.setdefault(mark, {})["piles"] = 0
                out.append(Member("footing", f"{mark} ค่าที่ใส่ผิด: จำนวนเข็ม", f"«{spec.get('piles')}»",
                                  "ตัวเลขจำนวนเต็ม", 9.9, "แก้ที่ตารางเบอร์ฐานราก (ระหว่างนี้คิดเป็นฐานแผ่)"))
    for m in out:                                     # the step of the design list it belongs to
        mk = m.name.split(" ", 1)[0]
        kind = (lib.get(mk) or {}).get("kind")
        m.step = {"footing": "footing", "stump": "stump", "column": "upper", "slab": "slab"}.get(
            kind, "ground" if mk.startswith("GB") else "upper")
    if not fixed:
        return data, out
    d2 = copy.deepcopy(data)
    libd = d2.setdefault("library", {})
    for mark, ch in fixed.items():
        libd[mark] = dict(libd.get(mark) or {k: v for k, v in lib[mark].items()}, **ch)
    return d2, out


def repair_inputs(data) -> list:
    """«แก้ไขให้ผ่าน» starts here: the sizes and bars typed wrong go back to the standard values in
    ``data`` itself (then the design sizes them properly); one line per mark changed."""
    d2, bad = input_problems(data)
    if not bad:
        return []
    data["library"] = d2["library"]
    return [f"{m.name.split(' ', 1)[0]}: {m.demand} ใส่ผิด → ใช้ค่ามาตรฐานแทน" for m in bad]


_GROUP_OF = {"beam": "beam", "column": "column", "stump": "column", "footing": "footing", "slab": "slab"}


def analyse(data) -> dict:
    """Every member's demand and capacity, the beam diagrams, the column
    loads and the footings: {"members": [Member…], "basis", "columns",
    "beams": {name: BeamResult}} — sizes typed wrong are named first, the rest computed with the standard."""
    data_, bad = input_problems(data)
    res = _analyse(data_)
    if bad:
        res["members"] = bad + list(res["members"])
        res["input_problems"] = bad
    return res


def _run_points(segs, axis, c):
    """The run's support points (every span end) as rounded (x, y)."""
    out = []
    for e in segs:
        for p in (e["p0"], e["p1"]):
            k_ = (round(p[0], 3), round(p[1], 3))
            if k_ not in out:
                out.append(k_)
    return out


def _order_carried(runs, carry, col_nodes):
    """The beam runs with every secondary beam before the beam line that carries it (a loop: as they were)."""
    def info(item):
        key, segs = item
        level, _mark, axis, c = key
        lo = min(min(e["p0"][0 if axis == "x" else 1], e["p1"][0 if axis == "x" else 1]) for e in segs)
        hi = max(max(e["p0"][0 if axis == "x" else 1], e["p1"][0 if axis == "x" else 1]) for e in segs)
        return level, axis, round(c, 3), lo, hi
    infos = [info(it) for it in runs]
    deps = []
    for i, (key, segs) in enumerate(runs):
        level, axis, c, _lo, _hi = infos[i]
        need = set()
        for p in _run_points(segs, axis, c):
            car = carry.get((level, p)) if p not in col_nodes else None
            if car is None or car == (axis, c):
                continue
            v = p[0] if car[0] == "x" else p[1]
            for j, (lv2, ax2, c2, lo2, hi2) in enumerate(infos):
                if j != i and lv2 == level and (ax2, c2) == car and lo2 - 1e-6 <= v <= hi2 + 1e-6:
                    need.add(j)
        deps.append(need)
    # a run is solved once every run resting on it is (its reactions are its point loads)
    resting = [set() for _ in runs]
    for i, need in enumerate(deps):
        for j in need:
            resting[j].add(i)
    done, order = set(), []
    while len(order) < len(runs):
        ready = [i for i in range(len(runs)) if i not in done and resting[i] <= done]
        if not ready:
            order += [i for i in range(len(runs)) if i not in done]
            break
        for i in ready:
            done.add(i)
            order.append(i)
    return [runs[i] for i in order]


def _merge_free_joints(segs, spans, axis, c, level, carry, col_nodes):
    """One span across every joint of the run with no column under it that this line carries (a column taken
    off the grid): the loads of the pieces kept where they were."""
    if len(spans) < 2:
        return segs, spans
    groups, cur = [], [0]
    for j in range(len(spans) - 1):
        e = segs[j]
        v = max(e["p0"][0 if axis == "x" else 1], e["p1"][0 if axis == "x" else 1])
        p = ((round(v, 3), round(c, 3)) if axis == "x" else (round(c, 3), round(v, 3)))
        joint_free = p not in col_nodes and carry.get((level, p)) == (axis, round(c, 3)) \
            and not spans[j].cant and not spans[j + 1].cant
        if joint_free:
            cur.append(j + 1)
        else:
            groups.append(cur)
            cur = [j + 1]
    groups.append(cur)
    if all(len(g) == 1 for g in groups):
        return segs, spans
    new_segs, new_spans = [], []
    for g in groups:
        if len(g) == 1:
            new_segs.append(segs[g[0]])
            new_spans.append(spans[g[0]])
            continue
        parts = [spans[i] for i in g]
        Ltot = sum(sp.L for sp in parts)
        same = all(abs(sp.w - parts[0].w) < 1e-6 and abs(sp.wd - parts[0].wd) < 1e-6
                   and abs(sp.wl - parts[0].wl) < 1e-6 for sp in parts)
        same_v = all(abs(getattr(sp, "dv", 0.0) - getattr(parts[0], "dv", 0.0)) < 1e-6 and
                     abs(getattr(sp, "dv_d", 0.0) - getattr(parts[0], "dv_d", 0.0)) < 1e-6 for sp in parts)
        m = Span(Ltot, parts[0].w if same else 0.0, wd=parts[0].wd if same else 0.0,
                 wl=parts[0].wl if same else 0.0)
        m.dv = getattr(parts[0], "dv", 0.0) if same_v else 0.0
        m.dv_d = getattr(parts[0], "dv_d", 0.0) if same_v else 0.0
        m.dv_l = getattr(parts[0], "dv_l", 0.0) if same_v else 0.0
        m.dvU, m.dvU_d, m.dvU_l = [], [], []
        src: dict = {}
        o = 0.0
        for sp in parts:
            if not same:
                if sp.w:
                    m.U.append((o, o + sp.L, sp.w))
                if sp.wd:
                    m.Ud.append((o, o + sp.L, sp.wd))
                if sp.wl:
                    m.Ul.append((o, o + sp.L, sp.wl))
            if not same_v:
                if getattr(sp, "dv", 0.0):
                    m.dvU.append((o, o + sp.L, sp.dv))
                if getattr(sp, "dv_d", 0.0):
                    m.dvU_d.append((o, o + sp.L, sp.dv_d))
                if getattr(sp, "dv_l", 0.0):
                    m.dvU_l.append((o, o + sp.L, sp.dv_l))
            for lst_new, lst in ((m.P, sp.P), (m.Pd, sp.Pd), (m.Pl, sp.Pl)):
                lst_new += [(o + a, P) for a, P in lst]
            for lst_new, lst in ((m.U, sp.U), (m.Ud, sp.Ud), (m.Ul, sp.Ul)):
                lst_new += [(o + a, o + b, w) for a, b, w in lst]
            for lst_new, lst in ((m.dvU, getattr(sp, "dvU", [])), (m.dvU_d, getattr(sp, "dvU_d", [])),
                                 (m.dvU_l, getattr(sp, "dvU_l", []))):
                lst_new += [(o + a, o + b, w) for a, b, w in lst]
            for t, v in getattr(sp, "src", []):
                src[t] = src.get(t, 0.0) + v * sp.L / Ltot
            o += sp.L
        m.src = list(src.items())
        first, last = segs[g[0]], segs[g[-1]]
        i_ = 0 if axis == "x" else 1
        lo = min(first["p0"][i_], first["p1"][i_])
        hi = max(last["p0"][i_], last["p1"][i_])
        e = dict(first)
        e["p0"] = (lo, c) if axis == "x" else (c, lo)
        e["p1"] = (hi, c) if axis == "x" else (c, hi)
        e["merged"] = len(g)
        new_segs.append(e)
        new_spans.append(m)
    return new_segs, new_spans


def _analyse(data) -> dict:
    b_ = basis(data)
    E = B.elements(data)
    lib = E["lib"]
    s = E["settings"]
    D_, L_ = factors(b_)
    fc = b_["fc"]
    conc = b_["concrete"]
    out: list = []
    n_roof0 = len(out)
    roof_q = roof_checks(data, b_, out)                        # kg/m² of plan (service)
    b_["roof_q_used"] = float(roof_q or 0.0)                    # the book's loads page says what was used
    for m_ in out[n_roof0:]:
        if not m_.dl:
            m_.dl = f"มุงหลังคา {tile_weight(s):g} กก./ตร.ม. (ตามลาด) + น้ำหนักโครงหลังคาเอง"
            m_.ll = f"หลังคา {b_['ll_roof']:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · ลม {b_['wind']:g} กก./ตร.ม."
    from core import wanic_carport as CP                       # โรงจอดรถแยกจากตัวอาคาร (owner, 8 Dec)
    out.extend(CP.checks(data, b_))
    from core import wanic_dome as DM_                         # โดมคลุมสนามกีฬา (owner 28 Dec)
    out.extend(DM_.checks(data, b_))
    from core import wanic_boxing as BX_
    out.extend(BX_.checks(data, b_))
    from core import wanic_fire_stair as FS_                   # บันไดหนีไฟเหล็ก (owner 29 Dec, กฎกระทรวง 55 ข้อ 27)
    out.extend(FS_.checks(data, b_))
    from core import wanic_access as AC                        # ทางลาดผู้ใช้รถเข็น (owner 17 Dec)
    out.extend(AC.checks(data, b_))
    floors = E["floors"]
    n = E["n"]
    # -- slabs: the วสท. coefficient method (ACI 318-63 Method 2) by how many
    # of the panel's edges are continuous; one-way slabs by wL²/8 or /10
    slab_q = {}
    level_rooms = {}
    for sl in E["slabs"]:
        level_rooms.setdefault(sl.get("floor", 0), []).append(sl["room"])
    pc_dir = {}                                       # พื้นสำเร็จรูป: id(room) → the span direction
    # walls that stand on a slab with no beam under them (9 Dec review: their weight was lost): spread
    # over the panel they stand in as a partition load, kg/m² of floor
    wall_on_slab: dict = {}
    wall_slab_key: dict = {}                          # the same by (floor, x, y) for the calc book
    beam_lines = [(e["level"], e["p0"], e["p1"]) for e in E["beams"]]
    for wl_ in E["walls"]:
        f_ = wl_.get("floor", 0)
        (x0_, y0_), (x1_, y1_) = wl_["p0"], wl_["p1"]
        Lw = math.dist(wl_["p0"], wl_["p1"])
        if Lw < 1e-3:
            continue
        held = 0.0
        for lv_, (bx0, by0), (bx1, by1) in beam_lines:
            if lv_ != f_:
                continue
            if abs(y0_ - y1_) < 1e-3 and abs(by0 - by1) < 1e-3 and abs(by0 - y0_) < 1e-3:
                held += max(0.0, min(max(x0_, x1_), max(bx0, bx1)) - max(min(x0_, x1_), min(bx0, bx1)))
            elif abs(x0_ - x1_) < 1e-3 and abs(bx0 - bx1) < 1e-3 and abs(bx0 - x0_) < 1e-3:
                held += max(0.0, min(max(y0_, y1_), max(by0, by1)) - max(min(y0_, y1_), min(by0, by1)))
        free_len = Lw - min(held, Lw)
        if free_len < 0.05:
            continue
        mx_, my_ = (x0_ + x1_) / 2, (y0_ + y1_) / 2
        for rm_ in level_rooms.get(f_, []):
            if rm_.get("cant_slab"):
                continue
            if rm_["x"] - 1e-6 <= mx_ <= rm_["x"] + rm_["w"] + 1e-6 and \
                    rm_["y"] - 1e-6 <= my_ <= rm_["y"] + rm_["d"] + 1e-6:
                add_ = b_["wall_kg_m2"] * float(s["floor_h"]) * free_len / max(rm_["w"] * rm_["d"], 1e-6)
                wall_on_slab[id(rm_)] = wall_on_slab.get(id(rm_), 0.0) + add_
                kk_ = (f_, round(rm_["x"], 3), round(rm_["y"], 3))
                wall_slab_key[kk_] = wall_slab_key.get(kk_, 0.0) + add_
                break
    voids = B.holes_by_floor(E)
    for sl in E["slabs"]:
        spc = lib.get(sl["mark"], {})
        rm = sl["room"]
        # the stair well (ช่องบันได): no slab is cast there — the model, the BOQ and the drawings leave it
        # open, and so does the calc (16 Dec review: the pool villa's floor 2 had «S2 บันได 2.00×3.00»)
        a_rm = float(rm["w"]) * float(rm["d"])
        if a_rm > 0 and B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                    voids.get(sl.get("floor", 0)) or []) >= 0.9 * a_rm:
            slab_q[id(rm)] = (0.0, 0.0, 0.0)                  # nothing on the beams round it but the stair
            continue
        if sl.get("cant_slab"):                         # พื้นยื่น ค.ส.ล. (owner 17 Dec)
            slab_q[id(rm)] = cant_slab_check(out, sl, spc, rm, b_, E, level_rooms)
            continue
        ll_rm, ll_why = room_live(b_, rm)
        if B.is_precast(spc):
            # precast planks (ข12): one way between two beams, checked against the supplier's
            # table — the safe superimposed load at the span and the longest span [ผู้ผลิต]
            d_ = B.precast_dir(spc, rm)
            span = float(rm["w"] if d_ == "x" else rm["d"])
            x_dl = room_extra(rm, b_["finish"])[0]
            need = b_["finish"] + ll_rm + x_dl
            pc_ = precast_choice(spc, span, need)
            dead = pc_["own"] + b_["finish"] + x_dl
            allow, mx = pc_["allow"], pc_["mx"]
            r = max(need / allow, span / mx) if allow and mx else 9.9
            top = float(spc.get("topping") or 0.05)
            out.append(Member("slab", f"{sl['mark']} {rm.get('name', '')} พื้นสำเร็จรูป ช่วง {span:.2f} ม. (แนว {d_.upper()})",
                              f"น้ำหนักเพิ่ม {need:,.0f} กก./ตร.ม. · ช่วง {span:.2f} ม.",
                              (f"ผู้ผลิตรับรอง {allow:,.0f} กก./ตร.ม. · ช่วงสูงสุด {mx:.2f} ม." if allow and mx
                               else "ยังไม่ได้กรอกค่ารับน้ำหนัก/ช่วงพาดจากตารางผู้ผลิต"), r,
                              f"แผ่นวางทางเดียวบนคาน 2 ด้าน · {pc_['label']} · น้ำหนักแผ่น+topping {dead - b_['finish']:,.0f} กก./ตร.ม. · "
                              f"topping หนา {top * 100:.0f} ซม. เหล็กเสริมผิวบน {spc.get('bars', 'RB6@0.20')} สองทาง "
                              "(ประกาศ มท. 2567 ข้อ 29)",
                              qty=need, qty_unit="กก./ตร.ม. (น้ำหนักวางเพิ่ม)"))
            out[-1].dl = f"{dead:,.0f} กก./ตร.ม. (แผ่นสำเร็จ+topping {dead - b_['finish']:,.0f} + ผิวพื้น/ฝ้า {b_['finish']:g})"
            out[-1].ll = ll_text(b_, ll_rm, ll_why)
            pc_dir[id(rm)] = d_
            slab_q[id(rm)] = (D_ * dead + L_ * ll_rm, dead, ll_rm)
            continue
        t = float(spc.get("t", 0.10))
        a, b2 = sorted((float(rm["w"]), float(rm["d"])))
        x_dl, x_txt = room_extra(rm, b_["finish"])[:2]
        dead = t * conc + b_["finish"] + wall_on_slab.get(id(rm), 0.0) + x_dl
        wu = D_ * dead + L_ * ll_rm
        disc = discontinuous_edges(rm, level_rooms.get(sl.get("floor", 0), []))
        m_ = a / b2
        if m_ < 0.5:
            # ACI coefficients (course, Lesson 6): simple span wL²/8 · one long edge continuous — the first
            # interior support of two spans wL²/9 · both long edges continuous wL²/10
            div_ = 8.0 if disc >= 3 else 9.0 if disc == 2 else 10.0
            Mu = wu * a * a / div_
            kind = f"พื้นทางเดียว wL²/{div_:.0f}"
        else:
            Mu = slab_moment(m_, disc) * wu * a * a
            kind = f"พื้นสองทาง กรณี {disc + 1} (ขอบไม่ต่อเนื่อง {disc} ด้าน, m = {m_:.2f})"
        bar = R.parse_bar(spc.get("bars"))
        d = t - R.slab_cover(spc, rm) - (bar.d / 2000.0 if bar else 0.005)
        if bar and bar.s:
            As = bar.area / bar.s                                  # cm²/m
            if b_["method"] == "SDM":
                aa = As * fy_of(bar, b_) / (0.85 * fc * 100)
                cap = phi(b_, "flex") * As * fy_of(bar, b_) * (d * 100 - aa / 2) / 100
            else:                       # WSD: real j, never over Mc = Rbd² (course: else a thicker slab)
                cap = wsd_moment(As, 0.0, fs_of(bar, b_), 100.0, d * 100, 0.0, fc, b_.get("qc", True)) / 100
        else:
            cap = 0.0
        # the long-span bars lie on the short-span ones: d less one bar, M = C(m = 1) w S²
        # (ACI 318-63 Method 2 — a 9 Dec review: only the short span was checked)
        r_long = 0.0
        if m_ >= 0.5 and bar and bar.s and cap > 0:
            Ml = max(slab_moment(1.0, disc), 0.0) * wu * a * a
            dl = d - bar.d / 1000.0
            As_ = bar.area / bar.s
            if b_["method"] == "SDM":
                aa = As_ * fy_of(bar, b_) / (0.85 * fc * 100)
                capl = phi(b_, "flex") * As_ * fy_of(bar, b_) * (dl * 100 - aa / 2) / 100
            else:
                capl = wsd_moment(As_, 0.0, fs_of(bar, b_), 100.0, dl * 100, 0.0, fc, b_.get("qc", True)) / 100
            r_long = Ml / capl if capl > 0 else 9.9
        tmin = slab_tmin(a, b2, m_ < 0.5, disc, fy_of(bar, b_) if bar else b_["fy_rb"])
        r_t = tmin / t if t else 9.9
        # shear per metre (course, Lessons 6–8): one way V = wS/2 · two way the short span V = wS/3, the long
        # span V = wS/3·(3 − m²)/2 — against Vc = 0.29√fc′bd (WSD) / φ0.53√fc′bd (SDM)
        Vs_ = wu * a / 2.0 if m_ < 0.5 else wu * a / 3.0 * max(1.0, (3.0 - m_ * m_) / 2.0)
        Vc_ = (phi(b_, "shear") * 0.53 if b_["method"] == "SDM" else 0.29) * math.sqrt(fc) * 100 * max(d, 0) * 100
        r_v = Vs_ / Vc_ if Vc_ > 0 else 9.9
        notes_ = slab_notes(rm, sl, t, dead - b_["finish"] - wall_on_slab.get(id(rm), 0.0) + b_["finish"],
                            ll_rm, wall_on_slab.get(id(rm), 0.0), E, s)
        if not sl.get("ground") and not spc.get("ground"):
            out.append(Member("slab", f"{sl['mark']} {rm.get('name', '')} {a:.2f}×{b2:.2f} ม.",
                              (f"Mu = {Mu:,.1f} กก.-ม./ม. ({kind})" if b_["method"] == "SDM" else
                               f"M = {Mu:,.1f} กก.-ม./ม. ({kind})"),
                              (f"φMn = {cap:,.1f} กก.-ม./ม." if b_["method"] == "SDM" else
                               f"M ยอมให้ = {cap:,.1f} กก.-ม./ม. (fs = {fs_of(bar, b_):,.0f}, ไม่เกิน Mc = Rbd²)"
                               if bar else f"M ยอมให้ = {cap:,.1f} กก.-ม./ม."),
                              max(Mu / cap if cap else 9.9, r_long, r_t, r_v),
                              f"wu = {wu:,.0f} กก./ตร.ม. · หนาขั้นต่ำ (กันแอ่น) {tmin * 100:.1f} ซม."
                              + (f" — บางกว่า ต้องหนา ≥ {math.ceil(tmin * 100 - 1e-6):.0f} ซม." if r_t > 1 else "")
                              + f" · V = {Vs_:,.0f} กก./ม. ≤ Vc {Vc_:,.0f}" + (" — เฉือนไม่ผ่าน เพิ่มความหนา"
                                                                              if r_v > 1 else "")
                              + (f" · น้ำหนักจร {ll_why}" if ll_why else "")
                              + "".join(f" · {x}" for x in notes_),
                              qty=wu, qty_unit="กก./ตร.ม. (คน/ของวางเพิ่ม)", qty_factor=L_))
            out[-1].strength = max(Mu / cap if cap else 9.9, r_long, r_v)
            out[-1].dl = (f"{dead:,.0f} กก./ตร.ม. (พื้น ค.ส.ล. {t:.2f} × {conc:,.0f} = {t * conc:,.0f} + ผิวพื้น/ฝ้า "
                          f"{b_['finish']:g}" + (f" + ผนังบนพื้น {wall_on_slab.get(id(rm), 0.0):,.0f}"
                                                 if wall_on_slab.get(id(rm), 0.0) else "")
                          + (f" + {x_txt}" if x_txt else "") + ")")
            out[-1].ll = ll_text(b_, ll_rm, ll_why)
            out[-1].notes = notes_
            out[-1].picture = {"kind": "slab", "a": a, "b": b2, "t": t, "qd": dead, "ql": ll_rm,
                               "qu": wu, "fd": D_, "fl": L_, "Mu": Mu, "cap": cap, "one_way": m_ < 0.5,
                               "disc": disc, "mark": sl["mark"]}
        else:
            _ground_slab(out, sl, spc, rm, t, bar, fc)
            out[-1].dl = (f"{dead:,.0f} กก./ตร.ม. (พื้น ค.ส.ล. {t:.2f} × {conc:,.0f} + ผิวพื้น {b_['finish']:g}) "
                          "— ถ่ายลงดินบดอัดโดยตรง ไม่ลงคาน")
            out[-1].ll = ll_text(b_, ll_rm, ll_why) + " — ลงดินโดยตรง"
        slab_q[id(rm)] = (D_ * dead + L_ * ll_rm, dead, ll_rm)
    # -- beams: collinear runs on the same level, continuous over the columns
    runs0: dict = {}
    for e in E["beams"]:
        (x0, y0), (x1, y1) = e["p0"], e["p1"]
        horiz = abs(y1 - y0) < 1e-6
        key = (e["level"], e["mark"], "x" if horiz else "y", round(y0 if horiz else x0, 3))
        runs0.setdefault(key, []).append(e)
    # a gap on the line (two separate buildings, owner 27 Nov) ends the continuous beam:
    # each stretch is a beam of its own
    runs = []
    for key, segs in runs0.items():
        ax = key[2]

        def _lo(e, ax=ax):
            return min(e["p0"][0], e["p1"][0]) if ax == "x" else min(e["p0"][1], e["p1"][1])

        def _hi(e, ax=ax):
            return max(e["p0"][0], e["p1"][0]) if ax == "x" else max(e["p0"][1], e["p1"][1])
        segs = sorted(segs, key=_lo)
        cur = [segs[0]]
        for e in segs[1:]:
            if _lo(e) > max(_hi(x) for x in cur) + 0.01:
                runs.append((key, cur))
                cur = []
            cur.append(e)
        runs.append((key, cur))
    split = {k for k, _s in runs if sum(1 for k2, _ in runs if k2 == k) > 1}
    # columns on the drawing's grid only (settings.column_grid): a beam ending on — or crossing — a beam line with no
    # column there rests on that line (a secondary beam): it is solved first and its reaction is a point load
    # on the beam that carries it; the carrying line runs on, continuous, past the node
    carry = E.get("carry") or {}
    col_nodes = {(round(c_["x"], 3), round(c_["y"], 3)) for c_ in E["columns"]} | \
        {(round(st_["x"], 3), round(st_["y"], 3)) for st_ in E["stumps"]}
    carried_at: dict = {}                            # (level, axis, c) → [(along, Pd, Pl, from)]
    can_m, can_loads = canopy_checks(E, b_)          # กันสาดเหล็กหน้าประตู (owner 17 Dec)
    out.extend(can_m)
    for ax_, ln_, at_, pd_, pl_, txt_ in can_loads:
        carried_at.setdefault((0, ax_, round(ln_, 3)), []).append((at_, pd_, pl_, txt_))
    if carry:
        runs = _order_carried(runs, carry, col_nodes)
    # ระเบียงยื่น (owner 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»): the points of a hanging room
    # stand on the tips of cantilever beams — what reaches such a point (the edge beams of its level, the
    # columns and beams above it) is a point load at the tip; so the levels are solved from the roof down,
    # and in each level the cantilever lines after the beams that end on their tips
    hang = {(round(p_[0], 3), round(p_[1], 3)): int(k_) for p_, k_ in (E.get("hang") or {}).items()}
    if hang:
        col_nodes |= set(hang)

        def _tips(item):
            (lv_, _m, _a, _c), sg_ = item
            return any(e_.get("cant") and hang.get((round(e_["p1"][0], 3), round(e_["p1"][1], 3))) == lv_
                       for e_ in sg_)
        runs = sorted(runs, key=lambda it: (-it[0][0], _tips(it)))
    rooms_by_level = {i: (f.get("rooms") or []) for i, f in enumerate(floors)}
    for sl_ in E["slabs"]:                           # พื้นบนคานยื่น: its panels on the beams round them (owner 31 Dec)
        if sl_.get("deck"):
            k_ = int(sl_.get("floor", 0))
            rooms_by_level[k_] = list(rooms_by_level.get(k_, [])) + [sl_["room"]]
    deck_ = [sl_["room"] for sl_ in E["slabs"] if sl_.get("roof_slab")]
    if deck_:                                        # พื้นหลังคา ค.ส.ล. on the roof beams (level n)
        rooms_by_level[n] = deck_
    # a free beam across a room splits its slab (9 Dec review: the room's whole slab still went to the
    # main beams round it as well as half of it to the free beam — counted twice): the main beams
    # take the panel beside them only
    try:
        from core import wanic_free as FR
        Hh_ = float(s["floor_h"]) or 3.0
        for fb in FR.free_of(data)["beams"]:
            pts_ = fb.get("pts") or []
            if fb.get("cant") or len(pts_) < 2:
                continue
            (fx0, fy0), (fx1, fy1) = pts_[0][:2], pts_[-1][:2]
            if abs(fx1 - fx0) > 1e-6 and abs(fy1 - fy0) > 1e-6:
                continue
            lv_ = int(round(float(pts_[0][2] if len(pts_[0]) > 2 else 0.0) / Hh_))
            hz = abs(fy1 - fy0) <= 1e-6
            rms = rooms_by_level.get(lv_)
            if not rms:
                continue
            new_ = []
            for rm in rms:
                rx0, ry0, rx1, ry1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
                lo_f, hi_f = (sorted((fx0, fx1)) if hz else sorted((fy0, fy1)))
                cf = fy0 if hz else fx0
                inside = (ry0 + 0.05 < cf < ry1 - 0.05 and lo_f <= rx0 + 0.05 and hi_f >= rx1 - 0.05) if hz else \
                    (rx0 + 0.05 < cf < rx1 - 0.05 and lo_f <= ry0 + 0.05 and hi_f >= ry1 - 0.05)
                if not inside:
                    new_.append(rm)
                    continue
                par = rm.get("_parent", rm)
                if hz:
                    new_ += [dict(rm, d=cf - ry0, _parent=par), dict(rm, y=cf, d=ry1 - cf, _parent=par)]
                else:
                    new_ += [dict(rm, w=cf - rx0, _parent=par), dict(rm, x=cf, w=rx1 - cf, _parent=par)]
            rooms_by_level[lv_] = new_
    except Exception:                                # noqa: BLE001 - the main frame still calculates
        pass
    # a beam on a grid line across a room (settings.column_grid): the same — the panel each side of it
    for gb_ in (e_ for e_ in E["beams"] if e_.get("grid_beam")):
        lv_ = int(gb_["level"])
        (fx0, fy0), (fx1, fy1) = gb_["p0"], gb_["p1"]
        hz = abs(fy1 - fy0) <= 1e-6
        lo_f, hi_f = (sorted((fx0, fx1)) if hz else sorted((fy0, fy1)))
        cf = fy0 if hz else fx0
        new_ = []
        for rm in rooms_by_level.get(lv_, []):
            rx0, ry0, rx1, ry1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
            inside = (ry0 + 0.05 < cf < ry1 - 0.05 and lo_f <= rx0 + 0.05 and hi_f >= rx1 - 0.05) if hz else \
                (rx0 + 0.05 < cf < rx1 - 0.05 and lo_f <= ry0 + 0.05 and hi_f >= ry1 - 0.05)
            if not inside:
                new_.append(rm)
                continue
            par = rm.get("_parent", rm)
            if hz:
                new_ += [dict(rm, d=cf - ry0, _parent=par), dict(rm, y=cf, d=ry1 - cf, _parent=par)]
            else:
                new_ += [dict(rm, w=cf - rx0, _parent=par), dict(rm, x=cf, w=rx1 - cf, _parent=par)]
        rooms_by_level[lv_] = new_
    walls = E["walls"]
    beams_out = {}
    beam_runs = []
    uplift_env = []                                             # (beam, support, continuous, simple) kg
    up_delta: dict = {}                                         # node → simple − continuous where lifted
    user_loads = list(B.beam_loads(data))
    # คานอิสระวางบนคานหลัก (the owner): an end of a free beam that rests on a
    # main beam (not on a column) hands its reaction to that main beam as a
    # point load — in its diagrams, its check and the columns under it
    try:
        from core import wanic_free as FR
        if FR.free_of(data)["beams"]:
            Hh = float(s["floor_h"])
            for (px, py, pz), R_ in FR.free_reactions(data, b_):
                lvl_ = int(round(pz / Hh))
                for e in E["beams"]:
                    if e["level"] != lvl_:
                        continue
                    (x0, y0), (x1, y1) = e["p0"], e["p1"]
                    horiz = abs(y1 - y0) < 1e-6
                    if horiz and abs(py - y0) < 0.05 and min(x0, x1) - 0.05 < px < max(x0, x1) + 0.05:
                        user_loads.append({"level": lvl_, "axis": "x", "line": y0, "a": px, "b": px,
                                           "P": R_ / D_, "type": "D", "free": True})
                        break
                    if not horiz and abs(px - x0) < 0.05 and min(y0, y1) - 0.05 < py < max(y0, y1) + 0.05:
                        user_loads.append({"level": lvl_, "axis": "y", "line": x0, "a": py, "b": py,
                                           "P": R_ / D_, "type": "D", "free": True})
                        break
    except Exception:                                # noqa: BLE001 - the main frame still calculates
        pass
    col_load: dict = {}
    col_mom: dict = {}
    col_frame: dict = {}                             # the gravity frame's moment into each column
    # the same moments kept per direction (9 Dec «เสารับโมเมนต์สองแกน»): [from the beams along x
    # (bending across b), from the beams along y (across h)] — a corner column takes both at once
    col_mxy: dict = {}

    def _mxy(k_, axis_, m_):
        v_ = col_mxy.setdefault(k_, [0.0, 0.0])
        i_ = 0 if axis_ == "x" else 1
        v_[i_] = max(v_[i_], m_)

    # per level too (9 Dec «แก้ให้เสร็จทุกเรื่อง»): a column takes the beams at its own two ends only —
    # the storey's floor below and above — not the largest of every level over the same point
    col_lvm: dict = {}

    def _mlv(k_, lv_, axis_, m_, side_):
        """The moment the beams at level ``lv_`` hand the column ``side_`` ("below": the storey under
        that level — the stump at level 0; "above": the storey over it)."""
        v_ = col_lvm.setdefault((k_, lv_, side_), [0.0, 0.0])
        i_ = 0 if axis_ == "x" else 1
        v_[i_] = max(v_[i_], m_)

    def colM(k_, f_):
        """(M, [Mx, My]) of the column of storey ``f_`` (−1 the stump) at ``k_``: the beams at its ends."""
        lvs = ((0, "below"),) if f_ < 0 else ((f_, "above"), (f_ + 1, "below"))
        mx_ = max(col_lvm.get((k_,) + lv_, (0.0, 0.0))[0] for lv_ in lvs)
        my_ = max(col_lvm.get((k_,) + lv_, (0.0, 0.0))[1] for lv_ in lvs)
        # double curvature: beams bend it at both ends (a storey column in the frame); a stump (the
        # footing under it) or a column with a beam at one end only — single curvature
        i_ = 0 if mx_ >= my_ else 1
        dbl_ = f_ >= 0 and all(col_lvm.get((k_,) + lv_, (0.0, 0.0))[i_] > 1.0 for lv_ in lvs)
        return max(mx_, my_), [mx_, my_], dbl_

    def _biax(spec_, Pu_, mxy_, dl_):
        """SDM: the two-axis load contour when the beams of both directions bend the column."""
        mx_, my_ = mxy_ or (0.0, 0.0)
        if min(mx_, my_) <= 1.0 or dl_ >= 9.9:
            return 0.0
        return biaxial_ratio(spec_, b_, Pu_, mx_ * dl_, my_ * dl_)
    # the columns and the stumps by place and floor, for the frame's springs
    colspec = {((round(c_["x"], 3), round(c_["y"], 3)), int(c_.get("floor", 0))): lib.get(c_["mark"], {})
               for c_ in E["columns"]}
    stumpspec = {(round(st_["x"], 3), round(st_["y"], 3)): lib.get(st_["mark"], {}) for st_ in E["stumps"]}
    stump_h = max((abs(float(st_["z1"]) - float(st_["z0"])) for st_ in E["stumps"]), default=1.0)
    col_lv: dict = {}
    col_live: dict = {}                              # the factored live part, per column and level
    col_src: dict = {}                               # (column, level) → [what each beam hands it] (the book)
    slab_mark_of = {id(sl_["room"]): sl_["mark"] for sl_ in E["slabs"]}
    cant_by_level: dict = {}
    for sl_ in E["slabs"]:
        if sl_.get("cant_slab"):
            cant_by_level.setdefault(sl_["floor"], []).append(sl_["room"])
    for key, segs in runs:
        level, mark, axis, c = key
        segs.sort(key=lambda e: min(e["p0"][0], e["p1"][0]) if axis == "x" else min(e["p0"][1], e["p1"][1]))
        for e_ in (segs if hang else ()):
            tip_ = (round(e_["p1"][0], 3), round(e_["p1"][1], 3))
            if not e_.get("cant") or hang.get(tip_) != level:
                continue
            # everything at the tip from this level up: the factored reactions less their live part (service
            # DL), the live part, and the columns standing on the tip (their own weight)
            fac_ = sum(v for (kk, lv), v in col_lv.items() if kk == tip_ and lv >= level)
            liv_ = sum(v for (kk, lv), v in col_live.items() if kk == tip_ and lv >= level)
            own_ = sum(float(lib.get(cc["mark"], {}).get("b", 0.2)) * float(lib.get(cc["mark"], {}).get("h", 0.2))
                       * conc * abs(float(cc["z1"]) - float(cc["z0"])) for cc in E["columns"]
                       if (round(cc["x"], 3), round(cc["y"], 3)) == tip_ and int(cc.get("floor", 0)) >= level)
            pl_ = liv_ / L_ if L_ else 0.0
            pd_ = max(fac_ - liv_, 0.0) / D_ + own_
            if pd_ + pl_ > 0.5:
                carried_at.setdefault((level, axis, round(c, 3)), []).append(
                    (tip_[0] if axis == "x" else tip_[1], pd_, pl_,
                     f"ที่ปลายคานยื่น ({tip_[0]:.2f}, {tip_[1]:.2f}): คานขอบ/เสาที่ตั้งบนปลายคาน"))
        spec = lib.get(mark, {})
        bw, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        spans = []
        for e in segs:
            L = math.dist(e["p0"], e["p1"])
            w = D_ * bw * h * conc
            w_dl, w_ll = bw * h * conc, 0.0                   # service DL / LL (kg/m)
            # the slab load for the reactions (shear-equivalent, w·S/4 and w·S/4·(2 − m)) less the
            # moment-equivalent one (w·S/3, w·S/6·(3 − m²)) — 9 Dec review: the columns got the
            # moment-equivalent load, 15 % more than the building weighs (33 % on a triangle)
            dv = dv_d = dv_l = 0.0
            slab_U = []                                  # panels over part of the span (free beams)
            # where the load of this span comes from (service, kg/m of beam as it reaches the supports) —
            # the book's step-by-step load path (owner, 16 Dec «แต่ละจุดที่ส่งถ่ายน้ำหนักให้เขียนขั้น …
            # พื้น 1 ทาง 2 ทาง พาดที่คานชุดไหนก็ให้บวกน้ำหนักรวมกับคานไปด้วย»)
            src = [(f"น้ำหนักคาน {mark} {bw * 100:.0f}×{h * 100:.0f} ซม.", bw * h * conc)]
            # slabs either side (the floor this beam carries: the floor above its level)
            fl = level
            for rm in rooms_by_level.get(fl, []) if (not e.get("roof") or fl == n) else []:
                rx0, ry0, rx1, ry1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
                on = (axis == "x" and abs(ry0 - c) < 1e-6 or abs(ry1 - c) < 1e-6) if axis == "x" else \
                    (abs(rx0 - c) < 1e-6 or abs(rx1 - c) < 1e-6)
                lo = min(e["p0"][0], e["p1"][0]) if axis == "x" else min(e["p0"][1], e["p1"][1])
                hi = max(e["p0"][0], e["p1"][0]) if axis == "x" else max(e["p0"][1], e["p1"][1])
                along = (rx0 - 1e-6 <= lo and hi <= rx1 + 1e-6) if axis == "x" else \
                    (ry0 - 1e-6 <= lo and hi <= ry1 + 1e-6)
                if on and not along and "_parent" in rm:
                    # a panel cut by a free beam over part of this beam: its load over that part
                    pa, pb = (max(rx0, lo), min(rx1, hi)) if axis == "x" else (max(ry0, lo), min(ry1, hi))
                    if pb - pa > 1e-3:
                        q, qd, ql = slab_q.get(id(rm["_parent"]), (0.0, 0.0, 0.0))
                        S_, Lr = min(rm["w"], rm["d"]), max(rm["w"], rm["d"])
                        m_ = S_ / Lr
                        par_ = (axis == "x" and rm["w"] >= rm["d"]) or (axis == "y" and rm["d"] > rm["w"])
                        cf_ = S_ / 3.0 if not par_ else S_ / 6.0 * (3 - m_ * m_)
                        if m_ < 0.5 and par_:
                            cf_ = S_ / 2.0                 # พื้นทางเดียว: half the short span onto each long beam
                        slab_U.append((pa - lo, pb - lo, q * cf_, qd * cf_, ql * cf_))
                        src.append((f"พื้น {slab_mark_of.get(id(rm['_parent']), '')} {rm.get('name', '')} "
                                    f"(ช่วง {pb - pa:.2f} ม.)", (qd + ql) * cf_ * (pb - pa) / max(L, 1e-6)))
                    continue
                if not (on and along):
                    continue
                q, qd, ql = slab_q.get(id(rm.get("_parent", rm)), (D_ * (0.10 * conc + b_["finish"]) + L_ * b_["ll_floor"],
                                                0.10 * conc + b_["finish"], b_["ll_floor"]))
                S_ = min(rm["w"], rm["d"])
                Lr = max(rm["w"], rm["d"])
                m_ = S_ / Lr
                parallel_long = (axis == "x" and rm["w"] >= rm["d"]) or (axis == "y" and rm["d"] > rm["w"])
                coef = S_ / 3.0 if not parallel_long else S_ / 6.0 * (3 - m_ * m_)
                coef_v = S_ / 4.0 if not parallel_long else S_ / 4.0 * (2 - m_)
                if m_ < 0.5 and parallel_long:
                    # พื้นทางเดียว (S/L < 0.5, วสท. / ACI): the slab spans the short way — each long beam takes
                    # half of it, wS/2 (was the two-way share S/4·(2 − m), ~16 % short); the short beams keep
                    # their two-way share as well — the safe side
                    coef = coef_v = S_ / 2.0
                if id(rm.get("_parent", rm)) in pc_dir:   # planks: half the span onto each supporting beam
                    d_ = pc_dir[id(rm.get("_parent", rm))]
                    coef = (rm["w"] / 2.0 if axis == "y" else 0.0) if d_ == "x" else \
                        (rm["d"] / 2.0 if axis == "x" else 0.0)
                    coef_v = coef
                if qd + ql > 0:
                    way_ = "พื้นสำเร็จรูป" if id(rm.get("_parent", rm)) in pc_dir else \
                        "พื้นทางเดียว" if m_ < 0.5 else "พื้นสองทาง"
                    src.append((f"พื้น {slab_mark_of.get(id(rm.get('_parent', rm)), '')} {rm.get('name', '')} "
                                f"{float(rm['w']):.2f}×{float(rm['d']):.2f} ม. ({way_} "
                                f"{qd + ql:,.0f} กก./ตร.ม.)", (qd + ql) * coef_v))
                w += q * coef
                w_dl += qd * coef
                w_ll += ql * coef
                dv += q * (coef_v - coef)
                dv_d += qd * (coef_v - coef)
                dv_l += ql * (coef_v - coef)
            # พื้นยื่น ค.ส.ล. on this beam: its whole load, w·L per metre over the stretch it hangs along
            for rm in cant_by_level.get(level, []):
                ax_, c_, (s0_, s1_) = rm["hold"]
                if ax_ != axis or abs(c_ - c) > 1e-3:
                    continue
                lo_c, hi_c = _along(e, axis)
                pa, pb = max(s0_, lo_c), min(s1_, hi_c)
                if pb - pa > 1e-3:
                    q, qd, ql = slab_q.get(id(rm), (0.0, 0.0, 0.0))
                    Lc_ = float(rm["cant_L"])
                    slab_U.append((pa - lo_c, pb - lo_c, q * Lc_, qd * Lc_, ql * Lc_))
                    src.append((f"พื้นยื่น {slab_mark_of.get(id(rm), '')} {rm.get('name', '')} ยื่น {Lc_:.2f} ม. "
                                f"(ช่วง {pb - pa:.2f} ม.)", (qd + ql) * Lc_ * (pb - pa) / max(L, 1e-6)))
            # the wall standing on it — any wall on the beam's line over the beam (9 Dec review: only a
            # wall drawn with the beam's own two ends counted, a wall over two spans was lost)
            lo_e, hi_e = _along(e, axis)
            wall_U = []
            for wl in walls:
                if wl["floor"] != level:
                    continue
                (wx0, wy0), (wx1, wy1) = wl["p0"], wl["p1"]
                if axis == "x":
                    if abs(wy0 - c) > 1e-3 or abs(wy1 - c) > 1e-3:
                        continue
                    wa, wb = sorted((wx0, wx1))
                else:
                    if abs(wx0 - c) > 1e-3 or abs(wx1 - c) > 1e-3:
                        continue
                    wa, wb = sorted((wy0, wy1))
                a2, b3 = max(wa, lo_e), min(wb, hi_e)
                if b3 - a2 < 1e-3:
                    continue
                ww = b_["wall_kg_m2"] * (float(s["floor_h"]) - h)
                if a2 - lo_e < 1e-3 and hi_e - b3 < 1e-3:
                    w += D_ * ww
                    w_dl += ww
                else:
                    wall_U.append((a2 - lo_e, b3 - lo_e, ww))
                src.append((f"ผนังก่อบนคาน ยาว {b3 - a2:.2f} ม.", ww * (b3 - a2) / max(L, 1e-6)))
            # the roof on the top ring beams — by the plan area each beam carries (the same 45°
            # split as a slab panel: w·S/3 for the moments, w·S/4 for the reactions), the eaves'
            # overhang on the outer beams only (9 Dec review: every ring beam got an eave strip,
            # 31 % more than the roof weighs, the inner beams as much as the outer)
            if e.get("roof") and roof_q:
                fl_ = floors[-1]["rooms"] if floors else []
                mid_ = ((e["p0"][0] + e["p1"][0]) / 2, (e["p0"][1] + e["p1"][1]) / 2)
                for zr_, _nz in B.roof_zones(data):          # the roof this beam carries
                    if any(B._on_edge(r, *mid_) for r in zr_):
                        fl_ = zr_
                        break
                cs_ = math.cos(math.radians(float(s["pitch"])))
                qrd, qrl = (tile_weight(s) + roof_frame_kg(s)) / cs_, b_["ll_roof"]   # per m² of plan, + the frame
                qr = D_ * qrd + L_ * qrl
                lo = min(e["p0"][0], e["p1"][0]) if axis == "x" else min(e["p0"][1], e["p1"][1])
                hi = max(e["p0"][0], e["p1"][0]) if axis == "x" else max(e["p0"][1], e["p1"][1])
                sides = 0
                for rm in fl_:
                    rx0, ry0, rx1, ry1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
                    on = (abs(ry0 - c) < 1e-6 or abs(ry1 - c) < 1e-6) if axis == "x" else \
                        (abs(rx0 - c) < 1e-6 or abs(rx1 - c) < 1e-6)
                    along = (rx0 - 1e-6 <= lo and hi <= rx1 + 1e-6) if axis == "x" else \
                        (ry0 - 1e-6 <= lo and hi <= ry1 + 1e-6)
                    if not (on and along):
                        continue
                    sides += 1
                    S_, Lr = min(rm["w"], rm["d"]), max(rm["w"], rm["d"])
                    m_ = S_ / Lr
                    par = (axis == "x" and rm["w"] >= rm["d"]) or (axis == "y" and rm["d"] > rm["w"])
                    coef = S_ / 3.0 if not par else S_ / 6.0 * (3 - m_ * m_)
                    coef_v = S_ / 4.0 if not par else S_ / 4.0 * (2 - m_)
                    w += qr * coef
                    w_dl += qrd * coef
                    w_ll += qrl * coef
                    src.append((f"หลังคา (โครงหลังคา + วัสดุมุง {qrd + qrl:,.0f} กก./ตร.ม.)", (qrd + qrl) * coef_v))
                    dv += qr * (coef_v - coef)
                    dv_d += qrd * (coef_v - coef)
                    dv_l += qrl * (coef_v - coef)
                if sides == 1:                                   # an outer beam: the eaves too
                    ov = float(s["overhang"])
                    src.append((f"ชายคายื่น {ov:.2f} ม.", (qrd + qrl) * ov))
                    w += qr * ov
                    w_dl += qrd * ov
                    w_ll += qrl * ov
            lo_, hi_ = _along(e, axis)
            sp_ = Span(L, w, wd=w_dl, wl=w_ll)
            sp_.dv, sp_.dv_d, sp_.dv_l = dv, dv_d, dv_l
            sp_.src = src
            for a2, b3, ww in wall_U:                    # a wall over part of the span
                sp_.U.append((a2, b3, D_ * ww))
                sp_.Ud.append((a2, b3, ww))
            for a2, b3, qq, qqd, qql in slab_U:
                sp_.U.append((a2, b3, qq))
                sp_.Ud.append((a2, b3, qqd))
                sp_.Ul.append((a2, b3, qql))
            if e.get("cant"):
                free = e["p1"][0] if axis == "x" else e["p1"][1]
                sp_.cant = "L" if abs(free - lo_) < 1e-6 else "R"
            for q in user_loads:
                if q.get("level", 1) != level or q.get("axis") != axis or abs(float(q.get("line", 0)) - c) > 1e-3:
                    continue
                fac = D_ if q.get("type", "D") == "D" else L_
                imp = B.impact_factor(q)                   # แรงกระแทก กฎกระทรวง 2566 ข้อ 16
                a_, b2_ = sorted((float(q.get("a", 0)), float(q.get("b", q.get("a", 0)))))
                if "P" in q and b2_ - a_ < 1e-9:
                    if lo_ - 1e-9 <= a_ < hi_ - 1e-9 or (abs(a_ - hi_) < 1e-9 and e is segs[-1]):
                        sp_.src.append((f"น้ำหนักเพิ่ม (จุด) {imp * float(q['P']):,.0f} กก.",
                                        imp * float(q["P"]) / max(L, 1e-6)))
                        sp_.P.append((a_ - lo_, fac * imp * float(q["P"])))
                        (sp_.Pd if fac == D_ else sp_.Pl).append((a_ - lo_, imp * float(q["P"])))
                elif "w" in q:
                    ca, cb_ = max(a_, lo_), min(b2_, hi_)
                    if cb_ - ca > 1e-6:
                        sp_.src.append((f"น้ำหนักเพิ่ม {imp * float(q['w']):,.0f} กก./ม. ยาว {cb_ - ca:.2f} ม.",
                                        imp * float(q["w"]) * (cb_ - ca) / max(L, 1e-6)))
                        sp_.U.append((ca - lo_, cb_ - lo_, fac * imp * float(q["w"])))
                        (sp_.Ud if fac == D_ else sp_.Ul).append((ca - lo_, cb_ - lo_, imp * float(q["w"])))
            spans.append(sp_)
        if not spans:
            continue
        if carry or hang or carried_at:
            for v_, pd_, pl_, from_ in carried_at.get((level, axis, round(c, 3)), []):
                for e_, sp_ in zip(segs, spans):
                    lo3, hi3 = _along(e_, axis)
                    if lo3 - 1e-6 <= v_ <= hi3 + 1e-6:
                        a3 = min(max(v_ - lo3, 0.0), sp_.L)
                        sp_.P.append((a3, D_ * pd_ + L_ * pl_))
                        sp_.Pd.append((a3, pd_))
                        sp_.Pl.append((a3, pl_))
                        sp_.src.append((f"{from_} (แรง {pd_ + pl_:,.0f} กก.)" if from_.startswith(("ที่ปลายคานยื่น", "กันสาด"))
                                        else f"คานซอย {from_} วางบนคาน (แรงปฏิกิริยา {pd_ + pl_:,.0f} กก.)",
                                        (pd_ + pl_) / max(sp_.L, 1e-6)))
                        break
            segs, spans = _merge_free_joints(segs, spans, axis, c, level, carry, col_nodes)
        # a cantilever only at the ends of a run
        for j, sp_ in enumerate(spans):
            if sp_.cant == "L" and j != 0 or sp_.cant == "R" and j != len(spans) - 1:
                sp_.cant = ""
        res = solve_beam(spans)
        res.cases = load_cases(spans, D_, L_)
        res.mark, res.spec, res.level, res.axis, res.line = mark, spec, level, axis, c
        res.lo = _along(segs[0], axis)[0] if segs else 0.0            # where the run starts (the key plans)
        res.ground = bool(segs[0].get("ground"))
        res.z = float(segs[0].get("z", 0.0))
        cap = beam_capacity(spec, b_, fc)
        sdm = b_["method"] == "SDM"
        res.caps = {"M+": cap["bot"], "M-": cap["top"], "V": cap["V"], "Vc": cap["Vc"],
                    "lab_M": "φMn" if sdm else "Ma", "lab_V": "φVn" if sdm else "Va",
                    "lab_Vc": "φVc" if sdm else "vc·bd"}
        # the exterior ends built into columns: −wL²/16 at least (an envelope with the hinged analysis)
        mext_l, mext_r = ext_neg_moments(spans)
        res.Mext = (mext_l, mext_r)
        res.Mmin = min(res.Mmin, -mext_l, -mext_r)
        # deflection: ACI 9.5(a) minimum depth, else the long-term deflection ≤ L/240
        avg_ = (D_ + L_) / 2.0
        fy_main = fy_of(R.parse_bar(spec.get("bot")), b_) if R.parse_bar(spec.get("bot")) else b_["fy_db"]
        rd, dnote, worst = 0.0, [], None
        n_st = 24
        for j, sp_ in enumerate(spans):
            cont_l = j > 0 or bool(spans[0].cant and j == 1)
            cont_r = j < len(spans) - 1
            hmin = beam_hmin(sp_.L, cont_l, cont_r, bool(sp_.cant), fy_main)
            if h >= hmin - 1e-9:
                continue
            if sp_.cant:
                rd = max(rd, hmin / h)
                dnote.append(f"ช่วง {j + 1} คานยื่นลึกน้อยกว่า L/8 = {hmin * 100:.0f} ซม.")
                continue
            seg = res.M[j * (n_st + 1):(j + 1) * (n_st + 1)]
            dd = beam_deflection(sp_.L, spec, b_, max(seg) / avg_, seg[0] / avg_, seg[-1] / avg_)
            lim = sp_.L / 240.0
            rd = max(rd, dd / lim)
            if worst is None or dd / lim > worst[0] / worst[1]:
                worst = (dd, lim)
            dnote.append(f"ช่วง {j + 1} ลึก {h * 100:.0f} < {hmin * 100:.0f} ซม. → แอ่นระยะยาว {dd * 1000:.1f} มม. "
                         f"(ยอมให้ L/240 = {lim * 1000:.1f})")
        if worst:
            res.caps["defl"] = worst
        r_str = max(res.Mmax / cap["bot"] if cap["bot"] else 9.9,
                    -res.Mmin / cap["top"] if cap["top"] and res.Mmin < 0 else 0.0,
                    res.Vmax / cap["V"] if cap["V"] else 9.9)
        # Av ≥ 3.5·bw·s/fy where Vu > Vc/2 (course, Lesson 9 / ACI 11.5.5)
        r_av = cap["Av_min"] / cap["Av"] if cap.get("Av") and res.Vmax > 0.5 * cap["Vc"] else 0.0
        if r_av > 1.0:
            dnote.append(f"ปลอก Av {cap['Av']:.2f} < Av,min 3.5bws/fy = {cap['Av_min']:.2f} ตร.ซม. — ปลอกถี่ขึ้น")
            r_str = max(r_str, r_av)    # a minimum: it fails or holds, never a share of the strength (20 Dec)
        # As,min = 14/fy·bw·d (or 4/3 of the need) and the stirrup spacing ≤ d/2 (d/4 at high shear) —
        # รายการคำนวณจริง (ไม้ขาว p.55) checks both on every beam
        for key_, M_ in (("bot", res.Mmax), ("top", -min(res.Mmin, 0.0))):
            bar_ = R.parse_bar(spec.get(key_))
            if not bar_ or not bar_.n or M_ <= 0:
                continue
            Ar = need_as(M_, float(spec["b"]), cap["d"], fy_of(bar_, b_), fc, b_["method"])
            if not math.isfinite(Ar):
                continue
            amin = beam_as_min(Ar, float(spec["b"]), cap["d"], fy_of(bar_, b_), fc)
            Ap = bar_.n * bar_.area
            if amin > Ap + 1e-9:
                r_str = max(r_str, amin / Ap)
                dnote.append(f"เหล็ก{'ล่าง' if key_ == 'bot' else 'บน'} {Ap:.2f} < As,min 14/fy·bd "
                             f"(หรือ 4/3 As) = {amin:.2f} ตร.ซม.")
        st_ = R.parse_bar(spec.get("stir"))
        smax = stir_smax(res.Vmax, cap, fc, float(spec["b"]), b_)
        if st_ and st_.s and smax and st_.s > smax + 1e-9:
            r_str = max(r_str, st_.s / smax)
            dnote.append(f"ระยะปลอก {st_.s * 100:.1f} > Smax {smax * 100:.1f} ซม. (d/2 หรือ d/4)")
        if cap.get("Mc") and max(res.Mmax, -res.Mmin) > cap["Mc"]:
            dnote.append(f"M เกิน Mc = Rbd² {cap['Mc']:,.0f} กก.-ม. — คิดเป็นคานเสริมเหล็กรับแรงอัด (As′)")
        r = max(r_str, rd)
        lvl_name = ("ดิน" if segs[0].get("ground") else
                    "หลังคา" if level >= n or all(e.get("roof") for e in segs) else f"{level + 1}")
        if key in split or (lvl_name == "หลังคา" and level < n):    # which stretch of the line
            a_ = min(min(e["p0"][0 if axis == "x" else 1], e["p1"][0 if axis == "x" else 1]) for e in segs)
            b_r = max(max(e["p0"][0 if axis == "x" else 1], e["p1"][0 if axis == "x" else 1]) for e in segs)
            where = f" ({'x' if axis == 'x' else 'y'} {a_:.2f}–{b_r:.2f})"
        else:
            where = ""
        name = ((f"{mark} ชั้นหลังคา · " if lvl_name == "หลังคา" else f"{mark} ชั้น {lvl_name} · ") +
                f"แนว{'นอน' if axis == 'x' else 'ตั้ง'} {'y' if axis == 'x' else 'x'} = {c:.2f}{where} · "
                f"{len(spans) - sum(1 for sp_ in spans if sp_.cant)} ช่วง"
                + (" + คานยื่น" if any(sp_.cant for sp_ in spans) else "")
                + (" + น้ำหนักเพิ่ม" if any(sp_.P or sp_.U for sp_ in spans) else ""))
        out.append(Member("beam", name,
                          (f"Mu+ {res.Mmax:,.0f} · Mu− {max(0.0, -res.Mmin):,.0f} กก.-ม. · Vu {res.Vmax:,.0f} กก."
                           if b_["method"] == "SDM" else      # WSD: service loads, no «u» (review 27 Dec)
                           f"M+ {res.Mmax:,.0f} · M− {max(0.0, -res.Mmin):,.0f} กก.-ม. · V {res.Vmax:,.0f} กก."),
                          f"{res.caps['lab_M']} ล่าง {cap['bot']:,.0f} · บน {cap['top']:,.0f} · {res.caps['lab_V']} {cap['V']:,.0f}",
                          r, f"w = {', '.join(f'{sp.w:,.0f}' for sp in spans)} กก./ม."
                          + (f" · ปลายริมติดเสา Mu− ≥ wL²/16 = {max(mext_l, mext_r):,.0f}" if max(mext_l, mext_r) else "")
                          + ("".join(f" · {t}" for t in dnote)) + (f" · {fs_line(b_)}" if fs_line(b_) else ""), res,
                          qty=max(sp.w for sp in spans) / ((D_ + L_) / 2.0),
                          qty_unit="กก. ต่อเมตรของคาน"))
        out[-1].strength = r_str
        out[-1].dl, out[-1].ll = beam_dl_ll(spans, mark, bw, h, conc)
        beams_out[name] = res
        # the run as the frame-line analysis takes it (ไม้ขาว pp. 8–46): its segments and their loads
        beam_runs.append({"name": name, "level": level, "axis": axis, "line": c, "mark": mark,
                          "ground": bool(segs[0].get("ground")),
                          "segs": [(_along(e, axis), sp_) for e, sp_ in zip(segs, spans)]})
        # reactions to the columns at the supports
        x = 0.0
        ends = []
        for e, sp_ in zip(segs, spans):
            lo_, hi_ = _along(e, axis)
            if sp_.cant == "L":
                ends.append(hi_)
            elif sp_.cant == "R":
                if not ends:
                    ends.append(lo_)
            else:
                if not ends:
                    ends.append(lo_)
                ends.append(hi_)
        pts = [((v, c) if axis == "x" else (c, v)) for v in ends]
        # the reactions from the shear-equivalent slab load (what the slabs really weigh)
        spans_v = [Span(sp.L, sp.w + getattr(sp, "dv", 0.0), list(sp.P), list(sp.U) + list(getattr(sp, "dvU", [])),
                        sp.cant, sp.wd + getattr(sp, "dv_d", 0.0), sp.wl + getattr(sp, "dv_l", 0.0),
                        list(sp.Pd), list(sp.Pl), list(sp.Ud) + list(getattr(sp, "dvU_d", [])),
                        list(sp.Ul) + list(getattr(sp, "dvU_l", []))) for sp in spans]
        res_v = solve_beam(spans_v)
        simp_ = simple_reactions(spans_v)
        if len(simp_) == len(res_v.reactions):
            # a support the continuous beam lifts off (a negative reaction): the column and the footing take the
            # simple-span reaction instead — never a load taken off them (review 23 Dec)
            for j_, (Rc_, Rs_) in enumerate(zip(res_v.reactions, simp_)):
                if Rc_ < 0:
                    uplift_env.append((name, j_, Rc_, max(Rc_, Rs_)))
                    if j_ < len(pts):                   # the real pull, kept for the footing's uplift check
                        kq_ = (round(pts[j_][0], 3), round(pts[j_][1], 3))
                        up_delta[kq_] = up_delta.get(kq_, 0.0) + max(Rc_, Rs_) - Rc_
            res_v.reactions = [max(Rc_, Rs_) if Rc_ < 0 else Rc_ for Rc_, Rs_ in zip(res_v.reactions, simp_)]
        res.reactions_v = list(res_v.reactions)
        ll_reac = (load_cases(spans_v, D_, L_) or {}).get("LL")
        ll_reac = list(ll_reac.reactions) if ll_reac is not None else [0.0] * len(res_v.reactions)
        dl_reac = (load_cases(spans_v, D_, L_) or {}).get("DL")
        dl_reac = list(dl_reac.reactions) if dl_reac is not None else None
        for j_, (p, Rv, RL) in enumerate(zip(pts, res_v.reactions, ll_reac + [0.0] * len(res_v.reactions))):
            k_ = (round(p[0], 3), round(p[1], 3))
            car_ = carry.get((level, k_)) if k_ not in col_nodes else None
            if car_ is not None and car_ != (axis, round(c, 3)):
                pd_ = dl_reac[j_] if dl_reac is not None and j_ < len(dl_reac) else max(Rv - L_ * RL, 0.0) / D_
                carried_at.setdefault((level,) + car_, []).append(
                    (k_[0] if car_[0] == "x" else k_[1], pd_, RL, f"{mark} แนว{'นอน' if axis == 'x' else 'ตั้ง'} "
                     f"{'y' if axis == 'x' else 'x'} = {c:.2f}"))
                continue
            col_load[k_] = col_load.get(k_, 0.0) + Rv
            col_lv[(k_, level)] = col_lv.get((k_, level), 0.0) + Rv
            col_live[(k_, level)] = col_live.get((k_, level), 0.0) + L_ * RL
            # the spans that rest on this support and what loads them (service)
            pv_ = p[0] if axis == "x" else p[1]
            near_ = []
            for e_, sp2 in zip(segs, spans):
                a3, b4 = _along(e_, axis)
                if abs(a3 - pv_) < 1e-6 or abs(b4 - pv_) < 1e-6:
                    near_.append((a3, b4, getattr(sp2, "src", [])))
            Rs_ = (dl_reac[j_] + RL) if dl_reac is not None and j_ < len(dl_reac) else Rv / ((D_ + L_) / 2.0)
            col_src.setdefault((k_, level), []).append({"beam": name, "mark": mark, "R": Rv, "Rs": Rs_,
                                                        "spans": near_})
        # the frame: the beam line again with the columns above and below each support as rotational
        # springs (QuickDesign «MD», moment distribution with Kc) — what each column really takes from
        # the beams under gravity, exterior and interior (unequal spans, unequal loads); the beam is still
        # designed on the hinged analysis enveloped with −wL²/16 at the ends (the safer of the two)
        md_ok = False
        try:
            Ib = float(spec.get("b", 0.2)) * float(spec.get("h", 0.4)) ** 3 / 12 * 0.35   # cracked beam
            ks, shares, sides = [], [], []
            for p in pts:
                k_ = (round(p[0], 3), round(p[1], 3))
                kk_, sd_ = [], []
                for fl_c, hgt in ((level - 1, float(s["floor_h"])), (level, float(s["floor_h"]))):
                    cs_ = colspec.get((k_, fl_c))
                    if cs_ is None and fl_c == -1:
                        cs_, hgt = stumpspec.get(k_), stump_h
                    if cs_ is None:
                        continue
                    bb_, hh_ = float(cs_.get("b", 0.2)), float(cs_.get("h", 0.2))
                    # the column's depth in the beam's plane: b runs along x (the bars are laid out so),
                    # a beam along x bends the column across b (9 Dec: was the other way round)
                    bend = bb_ if axis == "x" else hh_
                    other = hh_ if axis == "x" else bb_
                    Ic = other * bend ** 3 / 12 * 0.70             # cracked column
                    kk_.append(4 * Ic / max(hgt, 0.3) / Ib)
                    sd_.append("below" if fl_c == level - 1 else "above")
                ks.append(sum(kk_))
                shares.append(max(kk_) / sum(kk_) if kk_ and sum(kk_) else 0.0)
                # each column its own share of the joint's moment, by its stiffness (9 Dec: both took the
                # stiffer one's share, over 100 % together)
                sides.append({sd: kv / sum(kk_) for sd, kv in zip(sd_, kk_)} if kk_ and sum(kk_) else {})
            if any(ks) and len(ks) == len(res.reactions):
                res_f = solve_beam(spans, springs=ks)
                res.joint_M = list(res_f.joint_M)
                for p, mj, sh, sdv in zip(pts, res_f.joint_M, shares, sides):
                    k_ = (round(p[0], 3), round(p[1], 3))
                    col_mom[k_] = max(col_mom.get(k_, 0.0), abs(mj) * sh)
                    col_frame[k_] = max(col_frame.get(k_, 0.0), abs(mj) * sh)
                    _mxy(k_, axis, abs(mj) * sh)
                    for sd, fr_ in sdv.items():
                        _mlv(k_, level, axis, abs(mj) * fr_, sd)
                md_ok = True
        except Exception:                                 # noqa: BLE001 — the coefficient still holds
            pass
        # the moment a beam end hands its column (ACI coefficient wL²/16 at an
        # end built into a column, shared by the columns above and below)
        for p, sp_ in ((pts[0], spans[0]), (pts[-1], spans[-1])):
            k_ = (round(p[0], 3), round(p[1], 3))
            if sp_.cant:                     # the whole cantilever moment, shared above and below
                tot_, mom_ = _span_loads(sp_)
                mc_ = tot_ * sp_.L - mom_ if sp_.cant == "L" else mom_
                col_mom[k_] = max(col_mom.get(k_, 0.0), mc_ / 2.0)
                _mxy(k_, axis, mc_ / 2.0)
                _mlv(k_, level, axis, mc_ / 2.0, "below")
                _mlv(k_, level, axis, mc_ / 2.0, "above")
            else:
                col_mom[k_] = max(col_mom.get(k_, 0.0), sp_.w * sp_.L ** 2 / 16.0 / 2.0)
                _mxy(k_, axis, sp_.w * sp_.L ** 2 / 16.0 / 2.0)
                if not md_ok:            # the frame's own joint moment when it solved, else the coefficient
                    _mlv(k_, level, axis, sp_.w * sp_.L ** 2 / 16.0 / 2.0, "below")
                    _mlv(k_, level, axis, sp_.w * sp_.L ** 2 / 16.0 / 2.0, "above")
    # -- เขียนแบบอิสระ: free beams (reactions into col_load) and free columns
    free_cols = []
    try:
        from core import wanic_free as FR
        if FR.free_of(data)["beams"] or FR.free_of(data)["columns"]:
            free_cols = FR.analyse_free(data, b_, out, col_load, col_lv)
            FR.split_panel_checks(data, b_, out)
    except Exception as e:                           # noqa: BLE001 - never stops the rest
        out.append(Member("beam", "ชิ้นส่วนเขียนอิสระ", f"คำนวณไม่ได้: {e}", "-", 9.9))
    # -- the stairs' weight down to the columns (9 Dec review: the stairs were designed, their weight
    # never reached the columns and the footings): each stair's flights and landing beam, less the slab
    # its opening takes out of the floor above (that slab is counted with the room), shared by the
    # four columns of the room round its opening
    stairs_pre = []
    try:
        from core import wanic_stair as ST
        stairs_pre = ST.designs(data, b_)
        for dz in stairs_pre:
            lay = dz["layout"]
            Wst = sum(sum(f["res"].reactions) for f in dz["flights"]) * float(lay["w"])
            if dz.get("beam"):
                Wst += D_ * dz["beam"]["spec"]["b"] * dz["beam"]["spec"]["h"] * conc * dz["beam"]["L"]
            hx0, hy0, hx1, hy1 = B.stair_hole(dz["st"], s)
            up = int(dz.get("floor", 0)) + 1
            cx_, cy_ = (hx0 + hx1) / 2, (hy0 + hy1) / 2
            room_ = next((rm for rm in (floors[up]["rooms"] if up < len(floors) else floors[-1]["rooms"])
                          if rm["x"] - 1e-6 <= cx_ <= rm["x"] + rm["w"] + 1e-6 and
                          rm["y"] - 1e-6 <= cy_ <= rm["y"] + rm["d"] + 1e-6), None)
            if room_ is None:
                continue
            q_hole = slab_q.get(id(room_), (0.0, 0.0, 0.0))[0] if up < len(floors) else 0.0
            net = Wst - q_hole * (hx1 - hx0) * (hy1 - hy0)
            if net <= 0:
                continue
            corners = [(round(room_["x"] + dx, 3), round(room_["y"] + dy, 3))
                       for dx in (0.0, room_["w"]) for dy in (0.0, room_["d"])]
            if carry:                                 # a corner off the column grid: its share to the nearest column
                corners = [k_ if k_ in col_nodes else min(col_nodes, key=lambda q_, k_=k_: math.dist(q_, k_))
                           for k_ in corners]
            for k_ in corners:
                col_load[k_] = col_load.get(k_, 0.0) + net / 4
                col_lv[(k_, up)] = col_lv.get((k_, up), 0.0) + net / 4
                col_src.setdefault((k_, up), []).append({"beam": "บันได (น้ำหนักบันไดลงมุมช่องบันได)", "mark": "",
                                                         "R": net / 4, "Rs": net / 4 / ((D_ + L_) / 2.0),
                                                         "spans": []})
    except Exception:                                # noqa: BLE001 - never stops the rest
        stairs_pre = []
    # กฎกระทรวง 2566 ข้อ 13: the live load each level hands a column, cut by the level's place
    # under the roof (level n the roof → 0)
    red_on = reduces_live(b_)

    def ll_cut(k_, from_level=0):
        if not red_on:
            return 0.0
        return sum(v * ll_reduction(n - lv) for (kk, lv), v in col_live.items() if kk == k_ and lv >= from_level)
    # the weight of the columns themselves (16 Dec «ดูให้ละเอียดตามมาตรฐาน»): every column at the point from
    # storey f up, each its own section and its own height — was this column's section × floor_h × storeys
    # (an upper CU1 20×20 weighed as a C1 25×25, a 1.60 m stump as a 3.00 m storey ×2)
    own_by = {}
    for c_ in E["columns"]:
        k_ = (round(c_["x"], 3), round(c_["y"], 3))
        sp_ = lib.get(c_["mark"], {})
        own_by.setdefault(k_, []).append((int(c_.get("floor", 0)), float(sp_.get("b", 0.2)) * float(sp_.get("h", 0.2))
                                          * conc * abs(float(c_["z1"]) - float(c_["z0"]))))

    def own_above(k_, f):
        """Service kg of the columns at k_ from storey f up (f = −1: the columns only, the stump apart)."""
        return sum(w for ff, w in own_by.get(k_, ()) if ff >= max(f, 0))

    def svc(nodes_, f):
        """(DL, LL) unfactored kg at the foot of storey f of the columns at ``nodes_``: what the beams of the levels
        above hand them less its live part, the columns' own weight; the live load less the ข้อ 13 cut."""
        fac = sum(v for (kk, lv), v in col_lv.items() if kk in nodes_ and lv >= f + 1)
        liv = sum(v for (kk, lv), v in col_live.items() if kk in nodes_ and lv >= f + 1)
        cut_ = sum(ll_cut(k2, f + 1) for k2 in nodes_)
        return (max(fac - liv, 0.0) / D_ + sum(own_above(k2, f) for k2 in nodes_),
                max(liv - cut_, 0.0) / L_ if L_ else 0.0)

    def svc_text(nodes_, f, extra_dl=0.0, extra_txt=""):
        d_, l_ = svc(nodes_, f)
        return (f"{(d_ + extra_dl) / 1000:,.2f} ตัน (พื้น คาน ผนัง หลังคา ที่ถ่ายลงมา + น้ำหนักเสาเอง"
                + (f" + {extra_txt}" if extra_txt else "") + ")",
                f"{l_ / 1000:,.2f} ตัน (น้ำหนักจรพื้น/หลังคา กฎกระทรวง 2566 ข้อ 11"
                + (" ลดตามข้อ 13" if red_on else "") + ")")
    # -- columns: everything above, per column line (the ground floor's carries it all)
    cols_out = []
    for c_ in E["columns"]:
        if c_.get("floor", 0) != 0:
            continue
        k_ = (round(c_["x"], 3), round(c_["y"], 3))
        spec = lib.get(c_["mark"], {})
        cut = ll_cut(k_)
        Pu = col_load.get(k_, 0.0) - cut + D_ * own_above(k_, 0)
        # the column itself carries the levels above it only (the ground beams go down the stump) — with the
        # same moment a smaller P can govern on the P-M diagram (owner 20 Dec «C1 … ใช้ 103 %» in the load
        # trace): both are checked, the worse is the verdict
        P_col = sum(v for (kk, lv), v in col_lv.items() if kk == k_ and lv >= 1) - ll_cut(k_, 1) + \
            D_ * own_above(k_, 0)
        cap = column_capacity(spec, b_, fc)
        hh = max(float(spec.get("b", 0.2)), float(spec.get("h", 0.2)))
        # slender column: the clear height between the ground beam and the beam above (its real height)
        bh_ = float(lib.get("B1", {}).get("h", 0.4))
        H_c = abs(float(c_.get("z1", 0.0)) - float(c_.get("z0", 0.0))) or float(s["floor_h"])
        Lu = max(H_c - bh_, 0.5)
        best = None
        for P_ in ((Pu, P_col) if 0.0 < P_col < Pu - 1.0 else (Pu,)):
            Mu_ = max(P_ * (0.015 + 0.03 * hh), colM(k_, 0)[0])      # e_min = 15 mm + 0.03 h
            slender_, delta_ = column_magnifier(spec, b_, P_, Lu)
            Mu_ *= delta_
            if b_["method"] == "SDM":
                curve = pm_curve(spec, b_)
                r_ = max(pm_ratio(curve, Mu_, P_), _biax(spec, P_, colM(k_, 0)[1], delta_))
                got = (r_, P_, Mu_, slender_, delta_, curve, None)
            else:
                wc_ = wsd_column_check(spec, b_, fc, P_, colM(k_, 0)[0], Lu, colM(k_, 0)[1], colM(k_, 0)[2])
                got = (wc_["r"], P_, Mu_, slender_, delta_, None, wc_)
            if best is None or got[0] > best[0] + 1e-9:
                best = got
        r, P_gov, Mu, slender, delta, curve, wc_ = best
        if b_["method"] == "SDM":
            dia = PMResult(curve, Mu, P_gov)
            dia.M0, dia.Lu = Mu / delta if delta < 9.9 else Mu / 9.9, Lu   # for the advice: δ again per size
            dia.Mxy = colM(k_, 0)[1]                                      # the two-axis check per size too
            capt = f"φPn {cap / 1000:,.2f} ตัน (แรงอัดล้วน) · ตรวจด้วยแผนภาพ P-M"
        else:
            r, dia = wc_["r"], None
            capt = f"P ยอมให้ {cap / 1000:,.2f} ตัน · R {wc_['R']:.2f} · P+M"
        out.append(Member("column", f"{c_['mark']} ที่ ({c_['x']:.2f}, {c_['y']:.2f})",
                          f"Pu = {P_gov / 1000:,.2f} ตัน · Mu = {Mu:,.0f} กก.-ม."
                          + (" (กรณีน้ำหนักเฉพาะชั้นที่อยู่เหนือขึ้นไป — โมเมนต์คุม)" if P_gov < Pu - 1.0 else ""),
                          capt, r,
                          "Mu = ค่ามากกว่าของ Pu·emin และโมเมนต์จากคาน (ค่ามากกว่าของ wL²/16 แบ่งเสาบน-ล่าง และการกระจายโมเมนต์คาน-เสาตามความแข็งเสา)"
                          + (f" · เสาชะลูด kLu/r = {slender:.0f} > 22 → ขยายโมเมนต์ δ = {delta:.2f} "
                             "(โครงไม่เซ k = 1.0 — ถ้าโครงเซได้ ให้วิศวกรตรวจเพิ่ม)" if delta > 1.0
                             else f" · kLu/r = {slender:.0f} ≤ 22 ไม่ต้องขยายโมเมนต์")
                          + (" — เสาโก่งเดาะ (Pu ≥ 0.75Pc) ต้องขยายหน้าตัด" if delta >= 9.9 else "")
                          + (f" · ลดน้ำหนักจร {cut:,.0f} กก. (กฎกระทรวง 2566 ข้อ 13)" if cut > 0.5 else ""), dia,
                          qty=Pu / ((D_ + L_) / 2.0) / 1000.0, qty_unit="ตัน ต่อเสา 1 ต้น"))
        if b_["method"] != "SDM":       # the WSD demand kept for the auto-design (a size tried again)
            out[-1].wsd = {"P": P_gov, "M": colM(k_, 0)[0], "Lu": Lu, "Mxy": colM(k_, 0)[1], "dbl": colM(k_, 0)[2]}
            out[-1].note = wc_["text"] + " · " + out[-1].note      # the working in full, the table cell short
            if fs_line(b_):
                out[-1].note += (f" · fs เหล็กยืนรับแรงอัด 0.40fy = {wsd_fs_col(float(b_.get('fy_db', 4000.0))):,.0f} · "
                                 f"{fs_line(b_)}")
        out[-1].dl, out[-1].ll = svc_text([k_], -1)     # as Pu: every level's beams at the point
        cols_out.append((k_, Pu))
    # -- the columns of the upper floors whose section or bars differ from the column under them
    # (9 Dec review: only the ground floor's were checked — a smaller C2 upstairs never was)
    # — every storey of an upper band is checked (its moments differ storey to storey); a column the same as
    # the ground floor's at its point is covered by that one (it carries the most)
    below = {(round(c_["x"], 3), round(c_["y"], 3), int(c_.get("floor", 0))): c_ for c_ in E["columns"]}
    for c_ in E["columns"]:
        f = int(c_.get("floor", 0))
        if f == 0:
            continue
        k_ = (round(c_["x"], 3), round(c_["y"], 3))
        ground = below.get((k_[0], k_[1], 0))
        spec = lib.get(c_["mark"], {})
        same_ = ground is not None and lib.get(ground["mark"], {}) == spec
        cut = ll_cut(k_, f + 1)
        Pu = sum(v for (kk, lv), v in col_lv.items() if kk == k_ and lv >= f + 1) - cut + D_ * own_above(k_, f)
        hh = max(float(spec.get("b", 0.2)), float(spec.get("h", 0.2)))
        Mu = max(Pu * (0.015 + 0.03 * hh), colM(k_, f)[0])
        H_c = abs(float(c_.get("z1", 0.0)) - float(c_.get("z0", 0.0))) or float(s["floor_h"])
        Lu = max(H_c - float(lib.get("B1", {}).get("h", 0.4)), 0.5)     # its real height (20 Dec)
        slender, delta = column_magnifier(spec, b_, Pu, Lu)
        Mu *= delta
        cap = column_capacity(spec, b_, fc)
        if same_:
            # the same section as the ground floor's: covered by that one unless its own moment governs
            if b_["method"] == "SDM":
                r_same = max(pm_ratio(pm_curve(spec, b_), Mu, Pu), _biax(spec, Pu, colM(k_, f)[1], delta))
            else:
                r_same = wsd_column_check(spec, b_, fc, Pu, colM(k_, f)[0], Lu, colM(k_, f)[1],
                                          colM(k_, f)[2])["r"]
            if r_same <= use_limit(b_) + 1e-9:
                continue
        if b_["method"] == "SDM":
            curve = pm_curve(spec, b_)
            r, dia = max(pm_ratio(curve, Mu, Pu), _biax(spec, Pu, colM(k_, f)[1], delta)), PMResult(curve, Mu, Pu)
            dia.M0, dia.Lu = (Mu / delta if delta < 9.9 else Mu / 9.9), Lu
            dia.Mxy = colM(k_, f)[1]
            capt = f"φPn {cap / 1000:,.2f} ตัน (แรงอัดล้วน) · ตรวจด้วยแผนภาพ P-M"
        else:
            wc_ = wsd_column_check(spec, b_, fc, Pu, colM(k_, f)[0], Lu, colM(k_, f)[1], colM(k_, f)[2])
            r, dia = wc_["r"], None
            capt = f"P ยอมให้ {cap / 1000:,.2f} ตัน · R {wc_['R']:.2f} · P+M"
        out.append(Member("column", f"{c_['mark']} ชั้น {f + 1} ที่ ({c_['x']:.2f}, {c_['y']:.2f})",
                          f"Pu = {Pu / 1000:,.2f} ตัน · Mu = {Mu:,.0f} กก.-ม.", capt, r,
                          "เสาชั้นบนหน้าตัดเท่าเสาชั้นล่าง (เหล็กยืนอาจน้อยกว่า): รับน้ำหนักจากชั้นที่อยู่เหนือขึ้นไป", dia,
                          qty=Pu / ((D_ + L_) / 2.0) / 1000.0, qty_unit="ตัน ต่อเสา 1 ต้น"))
        if b_["method"] != "SDM":       # the WSD demand kept for the auto-design (a size tried again)
            out[-1].wsd = {"P": Pu, "M": colM(k_, f)[0], "Lu": Lu, "Mxy": colM(k_, f)[1], "dbl": colM(k_, f)[2]}
            out[-1].note = wc_["text"] + " · " + out[-1].note      # the working in full, the table cell short
            if fs_line(b_):
                out[-1].note += (f" · fs เหล็กยืนรับแรงอัด 0.40fy = {wsd_fs_col(float(b_.get('fy_db', 4000.0))):,.0f} · "
                                 f"{fs_line(b_)}")
        out[-1].dl, out[-1].ll = svc_text([k_], f)
    # -- a column where the continuous beam lifts off: designed above on the simple-span reaction, checked here
    #    for the real pull too — its bars in tension (review 23 Dec, owner 15 Dec «math domain error»)
    for kq_, dl_ in up_delta.items():
        Pc_ = dict(cols_out).get(kq_)
        if Pc_ is None or Pc_ - dl_ >= 0:
            continue
        c0_ = next((c for c in E["columns"] if c["floor"] == 0 and (round(c["x"], 3), round(c["y"], 3)) == kq_), None)
        if c0_ is None:
            continue
        sp_c = lib.get(c0_["mark"], {})
        bar_c = R.parse_bar(sp_c.get("main", ""))
        As_c = bar_c.n * bar_c.area if bar_c and bar_c.n else 0.0
        fy_c = float(b_.get("fy_db", 4000.0))
        Tcap = (0.90 * As_c * fy_c) if b_["method"] == "SDM" else (wsd_fs(fy_c, "DB") * As_c)
        Pt_ = Pc_ - dl_
        out.append(Member("column", f"{c0_['mark']} ที่ ({c0_['x']:.2f}, {c0_['y']:.2f}) · แรงดึง (คานต่อเนื่องยกปลาย)",
                          f"Pu = {Pt_ / 1000:,.2f} ตัน (ดึงขึ้น) จากแรงปฏิกิริยาคานต่อเนื่อง",
                          f"เหล็กยืน {sp_c.get('main', '-')} รับแรงดึง {Tcap / 1000:,.2f} ตัน",
                          -Pt_ / Tcap if Tcap else 9.9,
                          "ออกแบบแรงอัดด้วยแรงปฏิกิริยาคานช่วงเดี่ยว (ค่ามากกว่า) และตรวจแรงดึงด้วยคานต่อเนื่อง",
                          qty=-Pt_ / D_ / 1000.0, qty_unit="ตัน แรงดึง"))
    # -- stumps (ตอม่อ): the ground-floor column's load plus its own weight, checked as a short column
    stump_pu = {}
    col_at = dict(cols_out)
    for st_ in E["stumps"]:
        k_ = (round(st_["x"], 3), round(st_["y"], 3))
        if k_ not in col_at:
            continue
        spec = lib.get(st_["mark"], {})
        Ls = abs(float(st_["z1"]) - float(st_["z0"]))
        Pu = col_at[k_] + D_ * float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * Ls
        hh = max(float(spec.get("b", 0.2)), float(spec.get("h", 0.2)))
        Mu = max(Pu * (0.015 + 0.03 * hh), colM(k_, -1)[0])
        slender, delta = column_magnifier(spec, b_, Pu, max(Ls - float(lib.get("GB1", {}).get("h", 0.4)), 0.3))
        Mu *= delta
        cap = column_capacity(spec, b_, fc)
        if b_["method"] == "SDM":
            curve = pm_curve(spec, b_)
            r, dia = max(pm_ratio(curve, Mu, Pu), _biax(spec, Pu, colM(k_, -1)[1], delta)), PMResult(curve, Mu, Pu)
            dia.M0 = Mu / delta if delta < 9.9 else Mu / 9.9
            dia.Lu = max(Ls - float(lib.get("GB1", {}).get("h", 0.4)), 0.3)
            dia.Mxy = colM(k_, -1)[1]
            capt = f"φPn {cap / 1000:,.2f} ตัน (แรงอัดล้วน) · ตรวจด้วยแผนภาพ P-M"
        else:
            wc_ = wsd_column_check(spec, b_, fc, Pu, colM(k_, -1)[0],
                                   max(Ls - float(lib.get("GB1", {}).get("h", 0.4)), 0.3), colM(k_, -1)[1])
            r, dia = wc_["r"], None
            capt = f"P ยอมให้ {cap / 1000:,.2f} ตัน · R {wc_['R']:.2f} · P+M"
        out.append(Member("column", f"{st_['mark']} ตอม่อ ที่ ({st_['x']:.2f}, {st_['y']:.2f})",
                          f"Pu = {Pu / 1000:,.2f} ตัน · Mu = {Mu:,.0f} กก.-ม.", capt, r,
                          f"ตอม่อรับแรงจากเสาชั้นล่าง + น้ำหนักตัวเอง (สูง {Ls:.2f} ม.)", dia,
                          qty=Pu / ((D_ + L_) / 2.0) / 1000.0, qty_unit="ตัน ต่อตอม่อ 1 ต้น"))
        if b_["method"] != "SDM":
            out[-1].wsd = {"P": Pu, "M": colM(k_, -1)[0], "Mxy": colM(k_, -1)[1],
                           "Lu": max(Ls - float(lib.get("GB1", {}).get("h", 0.4)), 0.3)}
            out[-1].note = wc_["text"] + " · " + out[-1].note
        out[-1].dl, out[-1].ll = svc_text([k_], -1, float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * Ls,
                                          "ตอม่อเอง")
        stump_pu[k_] = Pu
    cols_out = [(k_, stump_pu.get(k_, P)) for k_, P in cols_out]
    # -- footings: the service load on the soil or the piles
    avg = (D_ + L_) / 2.0
    def _foot_dl_ll(on_, own_f, soil_f):
        d_, l_ = svc(on_, -1)
        st_ = sum(float(lib.get(s2["mark"], {}).get("b", 0.2)) * float(lib.get(s2["mark"], {}).get("h", 0.2)) * conc
                  * abs(float(s2["z1"]) - float(s2["z0"])) for s2 in E["stumps"]
                  if (round(s2["x"], 3), round(s2["y"], 3)) in on_)
        return (f"{(d_ + st_ + own_f + soil_f) / 1000:,.2f} ตัน (จากเสา {d_ / 1000:,.2f} + ตอม่อ {st_ / 1000:,.2f} + ฐาน "
                f"{own_f / 1000:,.2f} + ดินถม 1,800 กก./ลบ.ม. {soil_f / 1000:,.2f})",
                f"{l_ / 1000:,.2f} ตัน (กฎกระทรวง 2566 ข้อ 11" + (" ลดตามข้อ 13" if red_on else "") + ")")
    for f in E["footings"]:
        k_ = (round(f["x"], 3), round(f["y"], 3))
        spec = lib.get(f["mark"], {})
        on = f.get("nodes") or [k_]                 # ฐานรากร่วม: both columns
        Pu = sum(p for kk, p in cols_out if kk in on)
        P = Pu / D_                       # back to service: ÷ 1.4 (all dead) — never under the real D + L
        w_, l_, t_ = (float(spec.get(k, 0)) for k in ("w", "l", "t"))
        P += w_ * l_ * t_ * conc
        # the soil back-filled over the footing (1.8 t/m³), on the soil or the piles as well (owner, 15 Dec
        # «ทำ»: the allowable bearing taken as gross — the safe side; was net, footing weight only)
        st0_ = next((s_["mark"] for s_ in E["stumps"] if (round(s_["x"], 3), round(s_["y"], 3)) == k_), None)
        cb0_ = float(lib.get(st0_, {}).get("b", 0.2)) if st0_ else float((lib.get("PC1") or {}).get("b", 0.2))
        soil_ = max(w_ * l_ - cb0_ * cb0_ * len(on), 0.0) * max(float(spec.get("depth", 1.5) or 1.5) - t_, 0.0) * 1800.0
        P += soil_
        piles = int(spec.get("piles") or 0)
        fs_ = None
        if not f.get("nodes"):                       # the slab of the footing (ฐานรากร่วม: wanic_combined)
            st_mark = next((s_["mark"] for s_ in E["stumps"]
                            if (round(s_["x"], 3), round(s_["y"], 3)) == k_), None)
            c_w = float(lib.get(st_mark, {}).get("b", 0.2)) if st_mark else 0.2
            pb_ = None
            if int(spec.get("piles") or 0):
                from core import wanic_pile as PL
                pb_ = PL.spec_geometry(spec, data, b_)["pile_b"]
            fs_ = footing_struct(spec, Pu, c_w, b_, fc, pb_)
        elif len(on) > 2 or spec.get("group"):        # ฐานรากร่วมหลายเสา (24 Dec): on the soil or the piles
            from core import wanic_combined as CF
            fs_ = CF.group_struct(f, spec, E, lib, dict(cols_out), b_, fc)
        elif len(on) == 2 and not int(spec.get("piles") or 0):
            fs_ = combined_struct(f, spec, E, lib, dict(cols_out), b_, fc)
        if piles:
            from core import wanic_pile as PL
            pc = PL.cap_of(spec, data, b_)
            pt = PL.type_of_spec(spec)
            cap = piles * pc * 1000
            # กฎกระทรวงฐานราก 2566 ข้อ 28: a pile driven 75 mm off its place — the most loaded pile of the
            # rigid cap at most 10 % over its safe load (an axis the piles stand in one line along, and a
            # single pile, leave that moment to the ground beams — วรรคสอง)
            r28, t28 = 0.0, ""
            if piles > 1 and pc and not f.get("nodes"):
                over_ = pile_offset_over(B.pile_points({**spec, "w": w_, "l": l_, "piles": piles}, 0.0, 0.0), 0.075)
                pmax_ = P / piles * (1.0 + over_)
                r28 = pmax_ / (1.10 * pc * 1000)
                t28 = (f" · เข็มเยื้อง 75 มม. (ข้อ 28): เข็มรับสูงสุด {pmax_ / 1000:,.2f} ตัน "
                       f"{'≤' if r28 <= 1 + 1e-9 else '>'} 1.10 × {pc:,.2f} = {1.10 * pc:,.2f} ตัน")
            elif piles == 1:
                t28 = f" · เข็มต้นเดียวเยื้อง 75 มม. (ข้อ 28): M = {P * 0.075:,.0f} กก.-ม. ให้คานคอดินสองทิศรับ"
            out.append(Member("footing", f"{f['mark']} ที่ ({f['x']:.2f}, {f['y']:.2f}) · เข็ม {piles} ต้น ({pt})",
                              f"P = {P / 1000:,.2f} ตัน (ใช้งาน)",
                              f"เข็ม {pt} {piles} × {pc:,.2f} = {cap / 1000:,.2f} ตัน",
                              max(P / cap if cap else 9.9, r28),
                              f"ต้องใช้เข็มอย่างน้อย {max(1, math.ceil(P / (pc * 1000))) if pc else '-'} ต้น" + t28,
                              qty=P / 1000.0, qty_unit="ตัน ต่อฐาน 1 ฐาน"))
            out[-1].dl, out[-1].ll = _foot_dl_ll(on, w_ * l_ * t_ * conc, soil_)
            out[-1].picture = {"kind": "pile", "P": P, "n": piles, "pc": pc * 1000, "w": w_, "l": l_, "t": t_,
                               "self": w_ * l_ * t_ * conc + soil_, "soil": soil_, "mark": f["mark"]}
        else:
            q = max(P, 0.0) / (w_ * l_) / 1000 if w_ * l_ else 99.0
            need_ = math.sqrt(max(P, 0.0) / 1000 / b_['soil']) if b_['soil'] else 0.0
            out.append(Member("footing", f"{f['mark']} ที่ ({f['x']:.2f}, {f['y']:.2f}) · ฐานแผ่ {w_:.2f}×{l_:.2f} ม.",
                              f"q = {q:,.2f} ตัน/ตร.ม.", f"ดินรับได้ {b_['soil']:g} ตัน/ตร.ม.", q / b_["soil"],
                              f"ต้องใช้ฐานอย่างน้อย {need_:.2f} × {need_:.2f} ม. · q รวมน้ำหนักฐาน "
                              f"{w_ * l_ * t_ * conc / 1000:,.2f} + ดินถมบนฐาน {soil_ / 1000:,.2f} ตัน",
                              qty=P / 1000.0, qty_unit="ตัน ต่อฐาน 1 ฐาน"))
            out[-1].dl, out[-1].ll = _foot_dl_ll(on, w_ * l_ * t_ * conc, soil_)
            out[-1].picture = {"kind": "footing", "P": P, "w": w_, "l": l_, "t": t_, "q": q, "qa": b_["soil"],
                               "self": w_ * l_ * t_ * conc + soil_, "soil": soil_, "mark": f["mark"],
                               "col": float((lib.get("PC1") or {}).get("b", 0.2)),
                               "x": f["x"], "y": f["y"], "spec": dict(spec), "Pu": Pu,
                               "combined": bool(f.get("nodes"))}
        if fs_ is not None:                          # the footing slab: shear, punching, the mesh
            m_ = out[-1]
            if fs_["r"] > m_.ratio + 1e-9 and fs_.get("gov"):
                # the row shows the load on the soil / the piles; say which check of the slab governs
                # (16 Dec review: F1 3.43 t on an 8 t pile read 90 % — its thickness rule)
                m_.capacity = f"{m_.capacity} · ควบคุมโดยแผ่นฐาน: {fs_['gov']} ({fs_['r'] * 100:.0f} %)"
            m_.strength = max(m_.ratio, fs_["r"])
            m_.ratio = m_.strength
            m_.note = (m_.note + " · " if m_.note else "") + (
                f"แผ่นฐาน d = {fs_['d'] * 100:.1f} ซม.: เฉือนทางเดียว {fs_['V1']:,.0f}/{fs_['Vc1']:,.0f} · "
                f"เฉือนทะลุ {fs_['V2']:,.0f}/{fs_['Vc2']:,.0f} กก. · เหล็กตะแกรง {fs_['nbar']} เส้น "
                f"(ต้องการ {fs_['need'] if fs_['need'] < 999 else '—'})") + "".join(
                f" · {x}" for x in fs_.get("extra") or []) + (f" · {fs_line(b_)}" if fs_line(b_) else "")
            if m_.picture is not None:
                m_.picture["struct"] = fs_
        Pu_up = Pu - sum(up_delta.get(kk, 0.0) for kk in on)       # the continuous beam's real pull
        if Pu >= 0 and Pu_up < 0:
            Pu = Pu_up                                               # checked against the pull below
        if Pu < 0:
            # 15 Dec (owner's 3-storey row with a 1.5 m balcony bay beside a 6 m bay): the short end span is
            # lifted by the long one — the column pulls UP on its footing (math domain error before). The
            # footing and the soil over it hold it down, with a factor of safety 1.5.
            T_ = -Pu / D_
            dep_ = float(spec.get("depth", 1.5) or 1.5)
            cb_ = float((lib.get("PC1") or {}).get("b", 0.2))
            wf_ = w_ * l_ * t_ * conc
            ws_ = max(w_ * l_ - cb_ * cb_, 0.0) * max(dep_ - t_, 0.0) * 1800.0
            wp_ = pile_weight(spec, data, b_) if piles else 0.0
            hold = wf_ + ws_ + wp_
            out.append(Member("footing", f"{f['mark']} ที่ ({f['x']:.2f}, {f['y']:.2f}) · แรงถอน (เสาดึงขึ้น)",
                              f"แรงถอน T = {T_ / 1000:,.2f} ตัน × FS 1.5 = {1.5 * T_ / 1000:,.2f} ตัน",
                              f"น้ำหนักฐาน {wf_ / 1000:,.2f} + ดินถม {ws_ / 1000:,.2f}"
                              + (f" + เสาเข็ม {wp_ / 1000:,.2f}" if piles else "") + f" = {hold / 1000:,.2f} ตัน",
                              1.5 * T_ / hold if hold else 9.9,
                              "ช่วงคานสั้นข้างช่วงยาวถูกยกขึ้น — ถ้าไม่ผ่าน ขยายฐานหรือฐานลึกขึ้น "
                              "หรือปรับระยะเสาให้ช่วงใกล้เคียงกัน" + (" · ไม่นับแรงเสียดทานเสาเข็มต้านแรงถอน (ปลอดภัย) "
                              "เหล็กเสาเข็มต้องฝังยึดเข้าฐาน" if piles else ""),
                              qty=T_ / 1000.0, qty_unit="ตัน แรงถอน"))
            out[-1].dl = f"ต้านแรงถอน: ฐาน {wf_ / 1000:,.2f} + ดินถม 1,800 กก./ลบ.ม. {ws_ / 1000:,.2f} ตัน"
            out[-1].ll = "ไม่นับ (กรณีวิกฤต แรงจรไม่ช่วยต้าน)"
    # single footings that overlap: one combined footing is needed (ข12)
    from core import wanic_combined as CF
    single = {(round(f["x"], 3), round(f["y"], 3)): (float(lib.get(f["mark"], {}).get("w", 1) or 1),
                                                     float(lib.get(f["mark"], {}).get("l", 1) or 1))
              for f in E["footings"] if not f.get("nodes")}
    for a, b2 in CF.pairs(single)[0]:
        out.append(Member("footing", f"ฐานรากซ้อนกัน ({a[0]:.2f}, {a[1]:.2f}) กับ ({b2[0]:.2f}, {b2[1]:.2f})",
                          f"ฐานเดี่ยวสองฐานซ้อนกัน / ห่างไม่เกิน {CF.GAP * 100:.0f} ซม.", "ต้องเป็นฐานรากร่วม", 1.5,
                          "กด «แก้ไขให้ผ่าน» เพื่อออกแบบฐานรากร่วม (CF)"))
        out[-1].dl = out[-1].ll = "— (ตรวจระยะฐาน ไม่ใช่แรง — แรงอยู่ที่รายการฐานรากแต่ละฐาน)"
    for g in CF.multi(single):                         # a cluster of three or more (24 Dec)
        out.append(Member("footing", "ฐานรากซ้อนกัน " + " ".join(f"({a[0]:.2f}, {a[1]:.2f})" for a in g),
                          f"ฐานเดี่ยว {len(g)} ฐานซ้อนกัน / ห่างไม่เกิน {CF.GAP * 100:.0f} ซม.",
                          "ต้องเป็นฐานรากร่วมหลายเสา", 1.5, "กด «แก้ไขให้ผ่าน» เพื่อออกแบบฐานรากร่วมหลายเสา (CF)"))
        out[-1].dl = out[-1].ll = "— (ตรวจระยะฐาน ไม่ใช่แรง — แรงอยู่ที่รายการฐานรากแต่ละฐาน)"
    # footings under the free columns that stand on the ground (mark F1)
    grid_feet = {(round(f["x"], 3), round(f["y"], 3)) for f in E["footings"]}
    fspec = lib.get("F1", {})
    for k_, Pu in free_cols:
        if k_ in grid_feet:
            continue
        fw_, fl_, ft_ = (float(fspec.get(k, d)) for k, d in (("w", 1), ("l", 1), ("t", 0.3)))
        P = Pu / D_ + fw_ * fl_ * ft_ * conc \
            + max(fw_ * fl_ - 0.04, 0.0) * max(float(fspec.get("depth", 1.5) or 1.5) - ft_, 0.0) * 1800.0  # back-fill
        piles = int(fspec.get("piles") or 0)
        if piles:
            from core import wanic_pile as PL
            pc = PL.cap_of(fspec, data, b_)
            cap = piles * pc * 1000
            out.append(Member("footing", f"F1 ใต้เสาอิสระ ที่ ({k_[0]:.2f}, {k_[1]:.2f}) · เข็ม {piles} ต้น",
                              f"P = {P / 1000:,.2f} ตัน (ใช้งาน)", f"เข็ม {piles} × {pc:,.2f} = {cap / 1000:,.2f} ตัน",
                              P / cap if cap else 9.9, qty=P / 1000.0, qty_unit="ตัน ต่อฐาน 1 ฐาน"))
        else:
            A_ = float(fspec.get("w", 1)) * float(fspec.get("l", 1))
            q = P / A_ / 1000 if A_ else 99.0
            out.append(Member("footing", f"F1 ใต้เสาอิสระ ที่ ({k_[0]:.2f}, {k_[1]:.2f}) · ฐานแผ่",
                              f"q = {q:,.2f} ตัน/ตร.ม.", f"ดินรับได้ {b_['soil']:g} ตัน/ตร.ม.", q / b_["soil"],
                              qty=P / 1000.0, qty_unit="ตัน ต่อฐาน 1 ฐาน"))
    # column loads floor by floor (for the booklet's column cards): a column
    # of floor f carries the beams of the levels above it; the stump all
    cards = []
    levels = sorted({lv for (_k, lv) in col_lv})
    for c_ in E["stumps"] + E["columns"]:
        k_ = (round(c_["x"], 3), round(c_["y"], 3))
        spec = lib.get(c_["mark"], {})
        f = -1 if c_ in E["stumps"] else int(c_.get("floor", 0))
        P = sum(v for (kk, lv), v in col_lv.items() if kk == k_ and lv >= f + 1) - ll_cut(k_, f + 1)
        P += own_above(k_, f) * D_
        if f < 0:                                     # the stump's own weight on top of the columns over it
            P += float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * abs(float(c_["z1"]) - float(c_["z0"])) * D_
        # the card's verdict is the members' own check (9 Dec «แก้ทั้ง 2 ข้อ»): P with the moment
        # from the beams and the long-column effect — WSD fa/Fa + fb/Fb, SDM the P-M diagram
        H_ = abs(float(c_["z1"]) - float(c_["z0"]))
        Lu_ = max(H_ - float(lib.get("GB1" if f < 0 else "B1", {}).get("h", 0.4)), 0.3 if f < 0 else 0.5)
        M_, mxy_, dbl_ = colM(k_, f)
        if b_["method"] == "SDM":
            hh_ = max(float(spec.get("b", 0.2)), float(spec.get("h", 0.2)))
            _sl, dl_ = column_magnifier(spec, b_, P, Lu_)
            Mu_ = max(P * (0.015 + 0.03 * hh_), M_) * dl_
            r_ = max(pm_ratio(pm_curve(spec, b_), Mu_, P), _biax(spec, P, mxy_, dl_))
            txt_ = f"Mu = {Mu_:,.0f} กก.-ม. (δ = {dl_:.2f}) · ตรวจแผนภาพ P-M"
        else:
            wc_ = wsd_column_check(spec, b_, fc, P, M_, Lu_, mxy_, dbl_)
            r_, txt_ = wc_["r"], wc_["text"]
        dl_c, ll_c = svc([k_], f)        # a stump: the ground beams too (review 23 Dec: P 11.2 t, «DL 2.44 + LL 0.47»)
        if f < 0:
            dl_c += float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * abs(float(c_["z1"]) - float(c_["z0"]))
        cards.append({"mark": c_["mark"], "x": c_["x"], "y": c_["y"], "floor": f, "P": P, "spec": spec,
                      "H": H_, "M": M_, "Lu": Lu_, "r": r_, "check": txt_, "DL": dl_c, "LL": ll_c})
    # one verdict for a column (owner 20 Dec «เสาชั้น 1 C1 … ใช้ 103 %» red in the load trace while the
    # members passed): the card checks the column at its real height — the worse of the two is the verdict,
    # so the calc table, the «แก้ให้ผ่าน» and the printing gate all see what the load trace shows
    col_m = {}
    for m_ in out:
        if m_.group != "column":
            continue
        g_ = re.search(r"ที่ \((-?[\d.]+), (-?[\d.]+)\)", m_.name)
        if not g_ or "ทนไฟ" in m_.name:
            continue
        fl_ = -1 if "ตอม่อ" in m_.name else (int(re.search(r"ชั้น (\d+)", m_.name).group(1)) - 1
                                              if re.search(r"ชั้น (\d+)", m_.name) else 0)
        col_m[(round(float(g_.group(1)), 2), round(float(g_.group(2)), 2), fl_)] = m_
    for cd_ in cards:
        key_ = (round(cd_["x"], 2), round(cd_["y"], 2), int(cd_["floor"]))
        m_ = col_m.get(key_)
        if m_ is not None:
            if cd_["r"] > m_.ratio + 1e-9:
                m_.ratio = cd_["r"]
                m_.note = (f"ตรวจที่ความสูงจริง {cd_['H']:.2f} ม. (Lu {cd_['Lu']:.2f} ม.): {cd_['check']} · "
                           + m_.note)
        elif cd_["r"] > 1.0 + 1e-9 and cd_["floor"] >= 0:
            out.append(Member("column", f"{cd_['mark']} ชั้น {cd_['floor'] + 1} ที่ ({cd_['x']:.2f}, {cd_['y']:.2f})",
                              f"Pu = {cd_['P'] / 1000:,.2f} ตัน · M = {cd_['M']:,.0f} กก.-ม.",
                              f"ความสูงจริง {cd_['H']:.2f} ม.", cd_["r"],
                              f"{cd_['check']} · เสาชั้นนี้รับน้ำหนักจากชั้นที่อยู่เหนือขึ้นไป",
                              qty=cd_["P"] / ((D_ + L_) / 2.0) / 1000.0, qty_unit="ตัน ต่อเสา 1 ต้น"))
    stairs = stairs_pre
    for dz in stairs:
        for m_ in dz["members"]:
            if m_.dl:
                continue
            if "dead_inc" in dz and "ขนาดขั้น" not in m_.name:
                m_.dl = (f"ช่วงลาด {dz['dead_inc']:,.0f} · ชานพัก {dz['dead_land']:,.0f} กก./ตร.ม. "
                         f"(ค.ส.ล. {conc:,.0f} กก./ลบ.ม. + ขั้น + ผิว)")
                m_.ll = f"{dz['ll']:g} กก./ตร.ม. (บันได — ไม่น้อยกว่ากฎกระทรวง 2566 ข้อ 11)"
            elif "ll" in dz and "ขนาดขั้น" not in m_.name:
                m_.dl = "ลูกนอน แม่บันได ราว (ไม้/เหล็ก) ตามที่คิดในรายการ"
                m_.ll = f"{dz['ll']:g} กก./ตร.ม. (บันได — ไม่น้อยกว่ากฎกระทรวง 2566 ข้อ 11)"
            else:
                m_.dl = m_.ll = "— (ตรวจขนาดตามกฎหมาย ไม่ใช่แรง)"
        out.extend(dz["members"])
    try:                                              # บันไดขึ้นบ้านท้องเรียบ (owner 18 Dec): the waist slab
        from core import wanic_porch as PO_
        out.extend(PO_.calc_members(data, b_))
    except Exception:                                 # noqa: BLE001 - never stops the rest
        pass
    # เสาเอ็นเหล็กกล่องผนังหน้าจั่ว (owner, 30 Nov): the wind on the gable wall it holds, a simple
    # span from the column head to the rafters; the wall's own weight down its axis (ASD, Fb 0.6Fy)
    try:
        from core import wanic_building as B_
        wn_ = B_.stud_wall(data)
        for st_ in B_.gable_studs(data):
            h_ = st_["zt"] - st_["z0"]
            w_ = float(b_["wind"]) * st_["trib"]                               # kg/m along the stud
            fy_ = float(b_.get("fy_steel") or 2450.0)
            r_, M_, Ma, P_, Pa = B_.stud_check(st_, float(b_["wind"]), fy_)
            out.append(Member("roof", f"เสาเอ็น{wn_} {st_['name']} ที่ ({st_['x']:.2f}, {st_['y']:.2f})",
                              f"M ลม = {M_:,.1f} กก.-ม. · P = {P_:,.0f} กก. (สูง {h_:.2f} ม. รับผนัง {st_['trib']:.2f} ม.)",
                              f"Ma = 0.6Fy·S = {Ma:,.1f} กก.-ม. · Pa ≈ {Pa:,.0f} กก.", r_,
                              f"แรงลม {b_['wind']:g} กก./ตร.ม. · เชื่อมเพลทหัวเสา · ขนาดเลือกตามแรง (เบาสุดที่ผ่าน)"))
            out[-1].dl = (f"{P_:,.0f} กก. ({wn_} 180 กก./ตร.ม. × {st_['trib']:.2f} × {h_ / 2:.2f} ม. + เสาเอง "
                          f"{st_['kg_m']:,.1f} กก./ม.)")
            out[-1].ll = f"ไม่มี (ผนัง) · ลม {b_['wind']:g} กก./ตร.ม. × {st_['trib']:.2f} ม. = {w_:,.0f} กก./ม."
    except Exception:                                # noqa: BLE001 - never stops the rest
        pass
    # สร้างเพิ่มเติม (owner, 30 Nov): the roofs and footings added by hand
    try:
        from core import wanic_free as FR_
        out.extend(FR_.check_added(data, b_))
    except Exception:                                # noqa: BLE001 - never stops the rest
        pass
    # การทนไฟ (ข12): กฎกระทรวง 2566 ข้อ 22–24, ประกาศ มท. 2567 ตาราง 17 — the least sizes
    try:
        from core import wanic_fire as FI
        for grp, mark, f_, _what, need, have, txt in FI.checks(data):
            if grp == "cover":
                out.append(Member("column", f"{mark} ทนไฟ ระยะหุ้ม ชั้น {f_ + 1}", f"ระยะหุ้ม {have / 10:.1f} ซม.",
                                  f"ต้อง ≥ {need / 10:.0f} ซม. (ตาราง 18)", need / have if have else 9.9, txt))
                out[-1].dl = out[-1].ll = "— (ตรวจการทนไฟตามกฎกระทรวง 2566 ข้อ 22–24 ไม่ใช่แรง)"
                continue
            out.append(Member(grp, f"{mark} ทนไฟ ชั้น {f_ + 1}",
                              f"{'หนา' if grp == 'slab' else 'ด้านแคบ'} {have / 10:.0f} ซม.",
                              f"ต้อง ≥ {need / 10:.0f} ซม. (ตาราง 17)", need / have if have else 9.9, txt))
            out[-1].dl = out[-1].ll = "— (ตรวจการทนไฟตามกฎกระทรวง 2566 ข้อ 22–24 ไม่ใช่แรง)"
    except Exception:                                # noqa: BLE001 - never stops the rest
        pass
    lim_ = use_limit(b_)
    kk_ = float(b_.get("load_mult") or 1.0)
    for m in out:
        # the soil and the piles keep their own safety factors (FS 2.5–3): the reserve is the
        # members' strength (concrete, steel, timber)
        geo = m.group == "footing" and ("ฐานแผ่" in m.name or "เข็ม" in m.name)
        m.limit = 1.0 if geo else lim_
        if kk_ > 1.0 and m.group in ("roof", "carport"):      # the roof is checked on service loads: raised here
            if m.strength is not None:
                m.strength *= kk_
                m.ratio = max(m.ratio, m.strength)
            else:
                m.ratio *= kk_
    for m in out:
        if m.diagram is not None and m.qty:
            try:
                m.diagram.reserve = m.reserve_text()
            except (AttributeError, TypeError):
                pass
    # the beams that hold a cantilever slab with no slab behind it: their torsion (owner 17 Dec)
    for sl_ in E["slabs"]:
        tor = sl_["room"].get("_tor") if sl_.get("cant_slab") else None
        if not tor:
            continue
        run_ = next((r_ for r_ in beam_runs if r_["level"] == tor["level"] and r_["axis"] == tor["axis"]
                     and abs(r_["line"] - tor["line"]) < 1e-3 and r_["mark"] == tor["mark"]
                     and any(lo_ < tor["span"][1] and hi_ > tor["span"][0] for (lo_, hi_), _sp in r_["segs"])), None)
        if run_ is not None and run_["name"] in beams_out:
            beam_torsion(out, tor, lib.get(tor["mark"], {}), beams_out[run_["name"]], b_)
    return {"uplift_env": uplift_env, "up_delta": up_delta, "members": out, "basis": b_, "col_frame": col_frame, "beams": beams_out, "beam_runs": beam_runs, "columns": cols_out, "cards": cards,
            "wall_on_slab": wall_slab_key, "col_src": col_src,
            "stairs": stairs,
            "levels": levels}


def summary(res) -> dict:
    groups = {}
    for m in res["members"]:
        g = groups.setdefault(m.group, [0, 0, 0.0])
        g[0] += 1
        g[1] += 0 if m.ok else 1
        g[2] = max(g[2], m.ratio)
    return groups


#: the usual service load of a Thai RC house per m² of floor (all floors and
#: the roof counted), for the Checkload sanity check
WFLOOR_RANGE = (450.0, 1600.0)


def checkload(data, res) -> dict:
    """Checkload — the load on each ground-floor column three ways:
    Wcol (from the beam reactions, service, tonnes), its tributary area
    over every floor it carries and the roof (m²), Wfloor = Wcol / area
    (kg/m²) and Wcol-Area = area × the building's average Wfloor; a column
    far from the average (or Wfloor outside the usual range) is flagged."""
    E = B.elements(data)
    b_ = res["basis"]
    D_, L_ = factors(b_)
    avg = (D_ + L_) / 2.0
    floors = E["floors"]
    carried = [sl["room"] for sl in E["slabs"]
               if not (sl.get("floor", 0) == 0 and (E["lib"].get(sl["mark"], {}).get("ground")
                                                    or sl["mark"] == "S1"))]
    roof = floors[-1]["rooms"] if floors else []
    area: dict = {}
    for group in (carried, roof):
        for rm in group:
            pts = [p for p in B.nodes([rm]) if B._on_edge(rm, *p)]
            if not pts:
                continue
            share = float(rm["w"]) * float(rm["d"]) / len(pts)
            for p in pts:
                k_ = (round(p[0], 3), round(p[1], 3))
                area[k_] = area.get(k_, 0.0) + share
    rows = []
    for k_, Pu in res["columns"]:
        W = Pu / avg
        A = area.get(k_, 0.0)
        rows.append({"x": k_[0], "y": k_[1], "W": W, "A": A, "Wf": W / A if A else 0.0})
    tot_A = sum(r["A"] for r in rows)
    mean = sum(r["W"] for r in rows) / tot_A if tot_A else 0.0
    marks = {(round(c["x"], 3), round(c["y"], 3)): c["mark"] for c in E["columns"] if c.get("floor", 0) == 0}
    lo, hi = WFLOOR_RANGE
    for r in rows:
        r["mark"] = marks.get((r["x"], r["y"]), "C")
        r["WA"] = r["A"] * mean
        r["diff"] = (r["W"] - r["WA"]) / r["WA"] * 100 if r["WA"] else 0.0
        if not r["A"]:
            r["ok"], r["note"] = False, "ไม่มีพื้นที่รับน้ำหนัก — ตรวจผัง/คานยื่น"
        elif r["Wf"] < lo or r["Wf"] > hi:
            r["ok"], r["note"] = False, (f"Wfloor {'สูง' if r['Wf'] > hi else 'ต่ำ'}กว่าปกติ "
                                         f"({lo:,.0f}–{hi:,.0f}) — ตรวจน้ำหนักที่ใส่")
        elif abs(r["diff"]) > 40:
            r["ok"], r["note"] = True, f"ต่างจากค่าเฉลี่ย {r['diff']:+.0f}% (มีผนัง/คานยื่น/น้ำหนักเพิ่ม)"
        else:
            r["ok"], r["note"] = True, "ปกติ"
    return {"rows": rows, "mean": mean, "area": tot_A, "range": WFLOOR_RANGE,
            "total": sum(r["W"] for r in rows)}
