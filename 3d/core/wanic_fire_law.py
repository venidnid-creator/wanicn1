# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""บันไดหนีไฟ และระยะถึงบันได — กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) ข้อ 25, 27–31, as the DPT's «คู่มือการปฏิบัติตาม
กฎหมายว่าด้วยการควบคุมอาคาร สำหรับเจ้าพนักงานท้องถิ่น» quotes them (pp. 125–131) — owner 29 Dec «นำข้อกำหนด
เหล่านี้ใส่ในโปรแกรม».

* ข้อ 25 — the stairs of an อาคารอยู่อาศัยรวม at most 40 m from the farthest point of each floor (measured here
  along the two axes, |dx| + |dy|, the way a corridor runs — on the safe side of the straight line);
* ข้อ 27 — four storeys and up (to 23 m), or three storeys with a roof deck over 16 m² above the third: a fire
  stair of fire-resisting material besides the building's own, reached without obstruction;
* ข้อ 28 — a fire stair steeper than 60° only in a row of shophouses / row houses of four storeys at most, with a
  landing at every floor;
* ข้อ 29 — an outside fire stair at least 0.60 m clear (the wall it passes solid and fire-resisting);
* ข้อ 30 — an inside fire stair at least 0.80 m clear, walled in fire-resisting material, 1.4 m² of openings to
  the outside on every floor;
* ข้อ 31 — fire doors at least 0.80 × 1.90 m, opening out, self-closing, no sill.

A building over 23 m is an อาคารสูง (กฎกระทรวง ฉบับที่ 33): its own rules — said, not checked here."""
from __future__ import annotations

import math

HIGH_RISE = 23.0                 # ม. — over it an อาคารสูง (กฎกระทรวง ฉบับที่ 33)
ROOF_DECK_MAX = 16.0             # ตร.ม. — a roof deck larger than this over the third storey (ข้อ 27)
REACH_MAX = 40.0                 # ม. — the farthest point of a floor to a stair, อาคารอยู่อาศัยรวม (ข้อ 25)
OUTSIDE_W = 0.60                 # ข้อ 29
INSIDE_W = 0.80                  # ข้อ 30
STEEP_DEG = 60.0                 # ข้อ 28
DOOR_W, DOOR_H = 0.80, 1.90      # ข้อ 31
VENT_M2 = 1.4                    # ข้อ 30: the openings to the outside on every floor of an inside fire stair
SOURCE = "กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543)"


def _storeys(data) -> list:
    return [f for f in (data or {}).get("floors") or [] if f.get("rooms")]


def _height(data) -> float:
    from core import wanic_building as B
    s = B.settings_of(data or {})
    return float(s.get("floor_h") or 3.0) * len(_storeys(data))


def _deck_area(data) -> float:
    """The roof deck's area (the slab over the top storey used as a deck, or rooms named ดาดฟ้า)."""
    from core import wanic_building as B
    out = 0.0
    for f in (data or {}).get("floors") or []:
        for r in f.get("rooms") or []:
            name = str(r.get("name") or "")
            if name == B.ROOF_SLAB_NAME or "ดาดฟ้า" in name:
                out += float(r.get("w") or 0) * float(r.get("d") or 0)
    return out


def fire_stairs(data) -> list:
    """The fire-escape stairs of the ground floor (one per escape)."""
    from core import wanic_stair_auto as SA
    floors = (data or {}).get("floors") or []
    return [st for st in (floors[0].get("stairs") or [] if floors else [])
            if st.get("fire") or str(st.get("id", "")).startswith(SA.FIRE_ID)]


def needed(data) -> tuple:
    """(needed, why) — ข้อ 27."""
    n = len(_storeys(data))
    h = _height(data)
    if n >= 4 and h <= HIGH_RISE + 1e-9:
        return True, f"อาคาร {n} ชั้น สูง {h:.2f} ม. (สี่ชั้นขึ้นไป ไม่เกิน {HIGH_RISE:.0f} ม.)"
    if n == 3 and _deck_area(data) > ROOF_DECK_MAX + 1e-9:
        return True, f"อาคาร 3 ชั้น มีดาดฟ้า {_deck_area(data):.1f} ตร.ม. (เกิน {ROOF_DECK_MAX:.0f} ตร.ม.)"
    return False, ""


def _is_row(data, use) -> bool:
    units = (data or {}).get("units") or ((data or {}).get("settings") or {}).get("row_units")
    return bool(units) or use == "shophouse"


def checks(data, b_=None) -> list:
    """[(clause, ok, text, fix)] of the fire-escape rules that apply to this building (none for a low house)."""
    from core import wanic_building as B
    from core import wanic_calc as C
    b_ = b_ or C.basis(data or {})
    use = str((b_ or {}).get("use") or "house")
    out = []
    n = len(_storeys(data))
    h = _height(data)
    if h > HIGH_RISE + 1e-9:
        out.append(("กฎกระทรวง ฉบับที่ 33", False,
                    f"อาคารสูง {h:.2f} ม. (เกิน {HIGH_RISE:.0f} ม.) — ใช้กฎหมายอาคารสูง ต้องให้วิศวกรออกแบบบันไดหนีไฟ "
                    "ระบบป้องกันอัคคีภัย", "ให้วิศวกรผู้มีใบอนุญาตออกแบบตามกฎกระทรวง ฉบับที่ 33"))
    need, why = needed(data)
    fs = fire_stairs(data)
    from core import wanic_fire_stair as FS
    steel = FS.stairs_for_law(data)                    # the outside steel stairs behind a row (wanic_fire_stair)
    if need:
        have = len(fs) + len(steel)
        out.append(("ข้อ 27", bool(have),
                    f"{why}: ต้องมีบันไดหนีไฟทำด้วยวัสดุทนไฟอย่างน้อยหนึ่งแห่ง นอกจากบันไดปกติ"
                    + (f" — มี {have} แห่ง" + (" (บันไดหนีไฟเหล็กภายนอกด้านหลังทุกคูหา)" if steel else "")
                       if have else " — ยังไม่มี"),
                    "" if have else "เพิ่มบันไดหนีไฟ: «วางบันไดอัตโนมัติ» ติ๊ก «บันไดหนีไฟ» (ทางเดินไปถึงต้องไม่มีสิ่งกีดขวาง)"))
    for sx in steel[:1]:                                # one row for the identical stairs of every unit
        out.append(("ข้อ 29", sx["w"] >= OUTSIDE_W - 1e-9,
                    f"บันไดหนีไฟเหล็กภายนอกกว้าง {sx['w']:.2f} ม. (ไม่น้อยกว่า {OUTSIDE_W:.2f} ม.) ทอดถึงพื้นชั้นล่าง "
                    "ผนังด้านหลังที่บันไดพาดผ่านเป็นผนังก่ออิฐทึบ (วัสดุทนไฟ)", ""))
        steep_ok = sx["angle"] < STEEP_DEG or (_is_row(data, use) and n <= 4)
        out.append(("ข้อ 28", steep_ok, f"ความลาดชัน {sx['angle']:.1f}° (น้อยกว่า {STEEP_DEG:.0f}°) มีชานพักทุกชั้น",
                    "" if steep_ok else "ลดลูกตั้ง/เพิ่มลูกนอนบันไดหนีไฟ"))
        out.append(("ข้อ 31", True, f"ประตูหนีไฟทุกชั้น กว้าง {DOOR_W:.2f} ม. สูง {DOOR_H:.2f} ม. วัสดุทนไฟ เปิดออก "
                    "ปิดได้เอง ไม่มีธรณี", ""))
    s = B.settings_of(data or {})
    for st in fs:
        try:
            lay = B.stair_layout(st, s)
        except Exception:                               # noqa: BLE001 - a stair the layout cannot read
            continue
        w = float(B.stair_width(st, s))
        outside = bool(st.get("outside"))
        need_w = OUTSIDE_W if outside else INSIDE_W
        clause = "ข้อ 29" if outside else "ข้อ 30"
        out.append((clause, w >= need_w - 1e-9,
                    f"บันไดหนีไฟ{'ภายนอก' if outside else 'ภายใน'}กว้าง {w:.2f} ม. (ไม่น้อยกว่า {need_w:.2f} ม.)"
                    + ("" if outside else f" · ผนังทึบวัสดุทนไฟโดยรอบ ช่องระบายอากาศสู่ภายนอกชั้นละ ≥ {VENT_M2:g} ตร.ม."),
                    "" if w >= need_w - 1e-9 else f"ขยายบันไดหนีไฟเป็น {need_w:.2f} ม."))
        ang = math.degrees(math.atan2(float(lay["R"]), float(lay["g"])))
        steep_ok = ang < STEEP_DEG or (_is_row(data, use) and n <= 4)
        out.append(("ข้อ 28", steep_ok, f"ความลาดชันบันไดหนีไฟ {ang:.1f}° (น้อยกว่า {STEEP_DEG:.0f}°"
                    + (" — ตึกแถว/บ้านแถวไม่เกิน 4 ชั้น เกินได้ มีชานพักทุกชั้น)" if _is_row(data, use) else ")"),
                    "" if steep_ok else "ลดลูกตั้ง/เพิ่มลูกนอนบันไดหนีไฟ"))
        out.append(("ข้อ 31", True, f"ประตูหนีไฟวัสดุทนไฟ กว้าง ≥ {DOOR_W:.2f} ม. สูง ≥ {DOOR_H:.2f} ม. เปิดออกสู่ภายนอก "
                    "ปิดได้เอง ไม่มีธรณี (ระบุในแบบ)", ""))
    if use == "condo" and not _is_row(data, use):
        far = reach(data)
        if far is not None:
            out.append(("ข้อ 25", far <= REACH_MAX + 1e-9,
                        f"ระยะจากจุดไกลสุดของชั้นถึงบันได {far:.1f} ม. (ไม่เกิน {REACH_MAX:.0f} ม. วัดตามแนวทางเดิน)",
                        "" if far <= REACH_MAX + 1e-9 else "เพิ่มบันไดอีกแห่ง หรือย้ายบันไดให้ใกล้กึ่งกลางอาคาร"))
    return out


def reach(data):
    """The farthest any room corner of any floor is from the nearest stair of that floor (|dx| + |dy|, m);
    None when the building has no stair."""
    from core import wanic_building as B
    s = B.settings_of(data or {})
    floors = (data or {}).get("floors") or []
    worst = None
    for k, f in enumerate(floors):
        rooms = f.get("rooms") or []
        own = list(f.get("stairs") or []) + (list(floors[k - 1].get("stairs") or []) if k else [])
        pts = []
        for st in own:
            try:
                pts.append(tuple(sum(p[i] for p in B.stair_layout(st, s)["rect"]) / 4 for i in (0, 1)))
            except Exception:                           # noqa: BLE001
                continue
        if not rooms or not pts:
            continue
        for r in rooms:
            for cx, cy in B.room_corners(r):
                d_ = min(abs(cx - px) + abs(cy - py) for px, py in pts)
                worst = d_ if worst is None else max(worst, d_)
    return worst


def fails(data, b_=None) -> list:
    """[(topic, text)] of the rules that fail — for the calc book's cover and «แก้ให้ผ่าน» (wanic_extra_checks)."""
    return [(f"บันไดหนีไฟ {SOURCE} {cl}", f"{text}" + (f" → {fix}" if fix else ""))
            for cl, ok, text, fix in checks(data, b_) if not ok]
