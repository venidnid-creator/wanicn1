# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ผังเมืองและข้อกำหนดการใช้ที่ดินรายจังหวัด (owner 29 Dec «เมื่อผู้ใช้ได้เลือกจังหวัดแล้ว … หาประกาศ อย่างน้อย
2 ฉบับ … ในประกาศแต่ละฉบับจะมีค่า N E Z … ให้ตั้งค่าอัปเดตไว้แต่ละจังหวัด หากมีประกาศใหม่ให้แจ้ง และอัปเดตได้
เลย โดยให้ดูว่าประกาศเดิมได้ยกเลิกหรือไม่ หากไม่ยกเลิกให้ปรับปรุง หากยกเลิกใช้ประกาศใหม่» and «ผังเมืองจะอธิบาย
ว่าที่ดินที่ผู้ใช้นำมาอยู่ในพื้นที่สีอะไร สามารถก่อสร้างอะไรได้บ้าง สูงกี่เมตร ระยะร่นกี่เมตร … ให้อ้างอิงกฎหมาย»).

Per province the documents that rule what may be built (``resources/standards/zoning_<province>.json``):

* the comprehensive plan (กฎกระทรวงให้ใช้บังคับผังเมืองรวม…) — each colour's main uses, the share other uses may
  take, the uses it forbids, the article's own text;
* the environmental protection area notice (ประกาศกระทรวงทรัพยากรธรรมชาติฯ เรื่อง กำหนดเขตพื้นที่และมาตรการ
  คุ้มครองสิ่งแวดล้อม…) where the province has one — its areas by distance from the shore and height above
  mean sea level (the parcel's E N and Z), each area's height, coverage and open-space rules.

Every document carries its gazette reference, its dates and its status. A document past its term is reported for the
user to check (the program does not guess whether it was extended). A new document the user adds either replaces the
ones it cancels (they are kept, marked «ยกเลิก») or amends them (both apply, the newer first). The user's own records
sit in ``zoning_user.json`` in the program's data folder, so an update needs no new installer.

Nothing here is a legal opinion: every finding names the document and the article, and the sheet says to confirm with
the local planning office (สำนักงานโยธาธิการและผังเมืองจังหวัด).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "resources" / "standards"
STATUS = ("ใช้บังคับ", "ยกเลิก", "หมดอายุ", "ไม่ทราบ")
LANDSMAPS = "https://landsmaps.dol.go.th/"
#: the uses the user picks for the building, each with the words the regulations write them in
USES = {
    "บ้านเดี่ยว/บ้านแฝด (อยู่อาศัย)": ("การอยู่อาศัย",),
    "ห้องแถว/ตึกแถว": ("ห้องแถว", "ตึกแถว"),
    "อาคารอยู่อาศัยรวม (อพาร์ตเมนต์/คอนโด)": ("อาคารอยู่อาศัยรวม",),
    "อาคารขนาดใหญ่": ("อาคารขนาดใหญ่",),
    "อาคารพาณิชย์/ร้านค้า": ("พาณิชยกรรม",),
    "โรงแรม/ที่พักเพื่อการท่องเที่ยว": ("โรงแรม", "การท่องเที่ยว"),
    "โรงงาน": ("โรงงาน",),
    "คลังสินค้า/โกดัง": ("คลังสินค้า", "สถานที่เก็บสินค้า"),
    "ตลาด": ("ตลาด",),
    "สถานีบริการน้ำมันเชื้อเพลิง": ("สถานีบริการน้ำมัน", "น้ำมันเชื้อเพลิง"),
    "อาคารจอดรถ": ("อาคารจอดรถ",),
    "จัดสรรที่ดิน": ("จัดสรรที่ดิน",),
    "โรงมหรสพ": ("โรงมหรสพ",),
    "สุสาน/ฌาปนสถาน": ("สุสาน", "ฌาปนสถาน"),
    "เลี้ยงสัตว์เพื่อการค้า": ("เลี้ยงม้า", "สัตว์"),
}


def _user_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(Path.home(), ".local", "share")
    return Path(base) / "WANICNSURVEY" / "zoning_user.json"


def _norm(s: str) -> str:
    import re
    return re.sub(r"[\s\u0e48-\u0e4c.]", "", str(s or ""))


@lru_cache(maxsize=None)
def _shipped(province: str) -> dict:
    p = DATA / f"zoning_{province}.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def provinces() -> list:
    """The provinces the program carries documents for."""
    out = {p.stem[len("zoning_"):] for p in DATA.glob("zoning_*.json")}
    out.update(_user().keys())
    return sorted(out)


def _user() -> dict:
    p = _user_file()
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _today() -> _dt.date:
    return _dt.date.today()


def _date(s):
    try:
        return _dt.date.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None


def documents(province: str, today=None) -> list:
    """Every document of ``province``, newest first, each with its current ``state`` (and why)."""
    today = today or _today()
    docs = [dict(d, origin="โปรแกรม") for d in (_shipped(province).get("documents") or [])]
    for d in (_user().get(province) or {}).get("documents") or []:
        docs = [x for x in docs if x["id"] != d["id"]] + [dict(d, origin="ผู้ใช้")]
    cancelled = {c: d["id"] for d in docs for c in d.get("cancels") or []}
    for d in docs:
        end = _date(d.get("expires"))
        if d["id"] in cancelled:
            d["state"], d["why"] = "ยกเลิก", f"ยกเลิกโดย {cancelled[d['id']]}"
        elif d.get("status") == "ยกเลิก":
            d["state"], d["why"] = "ยกเลิก", d.get("note") or ""
        elif end and end < today:
            d["state"] = "หมดอายุ"
            d["why"] = (f"ครบกำหนด {end.isoformat()} — ตรวจที่ราชกิจจานุเบกษาว่ามีการขยายเวลาหรือฉบับใหม่ "
                        "แล้วเพิ่มในโปรแกรม")
        else:
            d["state"], d["why"] = d.get("status") or "ใช้บังคับ", ""
    return sorted(docs, key=lambda d: str(d.get("effective") or d.get("signed") or ""), reverse=True)


def add_document(province: str, doc: dict, cancels: bool) -> dict:
    """A new document the user found (owner: «หากไม่ยกเลิกให้ปรับปรุง หากยกเลิกใช้ประกาศใหม่»): ``cancels`` —
    it replaces the documents of the same kind (they stay, marked ยกเลิก); otherwise it amends them (both apply).
    Saved in the user's own file; returns the document as stored."""
    d = dict(doc)
    d.setdefault("id", f"{d.get('kind', 'เอกสาร')} {d.get('signed') or d.get('effective') or ''}".strip())
    same = [x["id"] for x in documents(province) if x.get("kind") == d.get("kind") and x["id"] != d["id"]
            and x["state"] != "ยกเลิก"]
    if cancels:
        d["cancels"] = sorted(set(d.get("cancels") or []) | set(same))
    else:
        d["amends"] = sorted(set(d.get("amends") or []) | set(same))
    u = _user()
    rec = u.setdefault(province, {})
    rec["documents"] = [x for x in rec.get("documents") or [] if x["id"] != d["id"]] + [d]
    p = _user_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def plan_zones(province: str) -> list:
    """The colours of the province's comprehensive plan in force (the newest not cancelled)."""
    live = [d for d in documents(province) if d.get("kind") == "ผังเมืองรวม" and d["state"] != "ยกเลิก"]
    zs = []
    for d in live:
        for z in (_shipped(province).get("plan_zones") or {}).get(d["id"]) or []:
            zs.append(dict(z, doc=d["id"]))
        for z in ((_user().get(province) or {}).get("plan_zones") or {}).get(d["id"]) or []:
            zs.append(dict(z, doc=d["id"]))
        if zs:
            break
    return zs


def env_zones(province: str) -> list:
    """The areas of the environmental protection notice in force: [{"no", "rule": text, "within": m from the
    shore or None, "above": m above MSL or None, "height", "coverage", "open"}]."""
    live = [d for d in documents(province) if d.get("kind") == "เขตคุ้มครองสิ่งแวดล้อม" and d["state"] != "ยกเลิก"]
    for d in live:
        zs = (_shipped(province).get("env_zones") or {}).get(d["id"]) or []
        if zs:
            return [dict(z, doc=d["id"]) for z in zs]
    return []


def env_zone_of(province: str, shore_m=None, z_msl=None, city: str = ""):
    """The environmental area a parcel falls in: the height above MSL (Z) first (the shore areas read «เว้นแต่
    พื้นที่บริเวณที่ 5 และ 6»), then the city's own sub-areas (``city`` ก/ข/ค as the user reads the notice's
    boundary text), then the distance from the shore, else the rest of the island; None without data."""
    zs = env_zones(province)
    if not zs:
        return None
    if z_msl is not None:
        for z in zs:
            lo, hi = z.get("z_from"), z.get("z_to")
            if lo is not None and float(z_msl) > float(lo) - 1e-9 and (hi is None or float(z_msl) <= float(hi)):
                return z
    if city:
        z = next((z for z in zs if z.get("city") == city), None)
        if z:
            return z
    if shore_m is not None:
        for z in zs:
            w0, w1 = z.get("from"), z.get("within")
            if w1 is not None and float(w0 or 0) <= float(shore_m) < float(w1):
                return z
    if shore_m is not None or z_msl is not None:
        return next((z for z in zs if z.get("from") is None and z.get("z_from") is None and not z.get("city")), None)
    return None


def check(province: str, colour: str, use: str, height=None, shore_m=None, z_msl=None, city: str = "") -> list:
    """What the documents say of building ``use`` on land of ``colour``: [(state, text)] — state «ห้าม» / «ได้» /
    «ตรวจ» / «ข้อมูล»; each text names the document and its article."""
    out = []
    docs = documents(province)
    if not docs:
        return [("ตรวจ", f"ยังไม่มีเอกสารผังเมืองของจังหวัด{province}ในโปรแกรม — เพิ่มประกาศด้วยปุ่ม «เพิ่มประกาศ»")]
    for d in docs:
        if d["state"] in ("หมดอายุ", "ไม่ทราบ"):
            out.append(("ตรวจ", f"{d['title']}: {d['state']} — {d['why']}"))
    z = next((z for z in plan_zones(province) if _norm(z.get("colour")) == _norm(colour)), None)
    words = USES.get(use, (use,))
    if z is None:
        out.append(("ตรวจ", f"ไม่พบที่ดิน{colour}ในผังเมืองรวมที่บันทึกไว้ — ตรวจสีจากแผนที่ผังเมือง (LandsMaps ชั้น "
                            "«ผังเมือง») แล้วเลือกใหม่"))
    else:
        head = f"{z['doc']} {z.get('article', '')}: ที่ดิน{z['colour']} = ประเภท{z['name']}"
        out.append(("ข้อมูล", head + (f" — ใช้ประโยชน์หลักเพื่อ{z['main_uses']}" if z.get("main_uses") else "")))
        if z.get("other_pct") is not None:
            out.append(("ข้อมูล", f"กิจการอื่นใช้เพิ่มได้ไม่เกินร้อยละ {z['other_pct']} ของที่ดินประเภทนี้ในแต่ละบริเวณ"))
        hit = [p for p in z.get("prohibited") or [] if any(w in p for w in words)]
        allow_main = any(w in (z.get("main_uses") or "") for w in words)
        for p in hit:
            exc = " (มีข้อยกเว้น — อ่านข้อความเต็ม)" if "เว้นแต่" in p else ""
            out.append(("ห้าม", f"ห้าม: {p}{exc}"))
        if not hit:
            out.append(("ได้" if allow_main else "ตรวจ",
                        f"{use}: {'อยู่ในการใช้ประโยชน์หลักของที่ดินประเภทนี้' if allow_main else 'ไม่อยู่ในรายการห้าม — เป็นกิจการอื่น ใช้ได้ภายในสัดส่วนข้างต้น'}"))
    ez = env_zone_of(province, shore_m, z_msl, city)
    if ez is not None:
        rule = ez.get("rule") or ""
        out.append(("ข้อมูล", f"{ez['doc']} {ez.get('article', '')}: บริเวณที่ {ez['no']} — {rule}"))
        if ez.get("forbid"):
            out.append(("ห้าม", f"บริเวณที่ {ez['no']}: ห้ามก่อสร้าง เว้นแต่กรณีที่ประกาศยกเว้น (อ่านข้อความเต็ม)"))
        if height is not None and ez.get("height") is not None and float(height) > float(ez["height"]):
            out.append(("ห้าม", f"อาคารสูง {float(height):.2f} ม. เกินที่ประกาศกำหนด {float(ez['height']):g} ม. "
                                f"ในบริเวณที่ {ez['no']}"))
        if shore_m is not None and float(shore_m) < 20.0 and ez.get("from") == 0:
            out.append(("ห้าม", f"ห่างแนวชายฝั่งทะเล {float(shore_m):.2f} ม. < 20 ม. (ข้อ 6 (1))"))
        for t in (_shipped(province).get("env_notes") or {}).get(ez["doc"]) or []:
            out.append(("ข้อมูล", t))
    elif env_zones(province) and shore_m is None and z_msl is None:
        out.append(("ตรวจ", "จังหวัดนี้มีประกาศเขตคุ้มครองสิ่งแวดล้อม — กรอกระยะจากชายฝั่งและค่าระดับ Z ของแปลง"))
    out.append(("ข้อมูล", "ผลนี้ช่วยตรวจเบื้องต้น — ยืนยันกับสำนักงานโยธาธิการและผังเมืองจังหวัดก่อนยื่นขออนุญาต"))
    return out


def parse_landsmaps(text: str):
    """«8.03380725,98.33003732» (ค่าพิกัดแปลง on LandsMaps) → (lat, lon), or None."""
    import re
    m = re.search(r"(-?\d{1,2}\.\d+)\s*[, ]\s*(-?\d{2,3}\.\d+)", str(text or ""))
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    if not (5.0 <= lat <= 21.0 and 97.0 <= lon <= 106.0):
        return None
    return lat, lon
