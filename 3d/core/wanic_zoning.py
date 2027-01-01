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
            if d.get("kind") == "ผังเมืองรวม":
                # พ.ร.บ.การผังเมือง พ.ศ. 2562 (ราชกิจจานุเบกษา เล่ม 136 ตอนที่ 71 ก, 29 พ.ค. 2562; มาตรา 2 ใช้บังคับเมื่อพ้น
                # 180 วัน = 25 พ.ย. 2562) มาตรา 111: a plan still in force the day before goes on until a new one
                d["why"] += (" · ถ้ากฎกระทรวงนี้ยังมีผลในวันก่อนที่ พ.ร.บ.การผังเมือง พ.ศ. 2562 ใช้บังคับ (25 พ.ย. 2562) "
                             "ให้ใช้บังคับต่อไปจนกว่าจะมีประกาศกระทรวงมหาดไทยหรือข้อบัญญัติท้องถิ่นให้ใช้ผังเมืองรวมใหม่ในพื้นที่เดียวกัน "
                             "(มาตรา 111) — ยืนยันสถานะกับสำนักงานโยธาธิการและผังเมืองจังหวัด")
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


def plan_areas(province: str) -> list:
    """The separate comprehensive plans of a province, each over its own area (owner 31 Dec: Yala has the plan of
    เมืองเบตง and that of เมืองยะลา, both in force): the ``area`` of each live plan with colours, newest first;
    [""] for a province with one plan."""
    out = []
    for d in documents(province):
        if d.get("kind") != "ผังเมืองรวม" or d["state"] == "ยกเลิก":
            continue
        a = d.get("area") or ""
        has = (_shipped(province).get("plan_zones") or {}).get(d["id"]) or \
            ((_user().get(province) or {}).get("plan_zones") or {}).get(d["id"])
        if (has or plan_zones(province, a)) and a not in out:
            out.append(a)
    return out or [""]


def plan_zones(province: str, area: str = None) -> list:
    """The colours of the province's comprehensive plan in force (the newest not cancelled) — of ``area`` where the
    province has several plans over different areas (:func:`plan_areas`; None: the first)."""
    if area is None:
        area = plan_areas(province)[0]
    live = [d for d in documents(province) if d.get("kind") == "ผังเมืองรวม" and d["state"] != "ยกเลิก"
            and (d.get("area") or "") == (area or "")]
    zs = []
    for d in live:
        for z in (_shipped(province).get("plan_zones") or {}).get(d["id"]) or []:
            zs.append(dict(z, doc=d["id"]))
        for z in ((_user().get(province) or {}).get("plan_zones") or {}).get(d["id"]) or []:
            zs.append(dict(z, doc=d["id"]))
        if zs:
            break
    if not zs and live:
        # the plan in force is known but its text is not in the program yet (owner 31 Dec: เมืองยะลา 2559 replaced
        # the 2554 plan): the colours of the plan it replaced, as a reference only — check() says so
        new = live[0]["id"]
        for d in documents(province):
            if d.get("kind") == "ผังเมืองรวม" and d["state"] == "ยกเลิก" and (d.get("area") or "") == (area or ""):
                old_z = (_shipped(province).get("plan_zones") or {}).get(d["id"]) or \
                    ((_user().get(province) or {}).get("plan_zones") or {}).get(d["id"]) or []
                if old_z:
                    zs = [dict(z, doc=d["id"], ref_only=new) for z in old_z]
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
        # an area drawn only on the notice's map (owner 31 Dec, พังงา 2568: mangroves, forests, the sea, turtle beaches,
        # islands, the rest) is never guessed from the shore distance or the level
        return next((z for z in zs if z.get("from") is None and z.get("z_from") is None and not z.get("city")
                     and not z.get("map")), None)
    return None


@lru_cache(maxsize=None)
def _zone_maps(province: str):
    """The look-up rasters made from the maps at the end of the notices (tools/zoning_map_build.py): {key: (cls,
    meta)}; {} when the province has none."""
    p = DATA / f"zoning_map_{province}.npz"
    if not p.exists():
        return {}
    import numpy as np
    z = np.load(p, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    return {k: (z[k], meta[k]) for k in meta}


@lru_cache(maxsize=None)
def plan_map_extent(province: str):
    """(E west, E east, N south, N north, doc) of the plan's map the program has for ``province``, or None."""
    maps = _zone_maps(province)
    if not maps or "plan" not in maps:
        return None
    cls, meta = maps["plan"]
    h, w = cls.shape
    px = float(meta["px"])
    e0, n0 = float(meta["e0"]), float(meta["n0"])
    return e0, e0 + w * px, n0 - h * px, n0, meta.get("doc", "")


def zone_lines(province: str) -> dict:
    """The map's own lines (roads, streams, contours) as {kind: [N × 2 arrays of E, N]}, and the named places
    [(text, E, N, kind)] under "_labels" — what the notices' maps show, for the parcel's maps."""
    p = DATA / f"zoning_map_{province}.npz"
    if not p.exists():
        return {}
    import numpy as np
    z = np.load(p, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    out = {"_labels": []}
    for key, m in meta.items():
        for kind in m.get("lines") or []:
            xy, idx = z[f"{key}_{kind}_xy"], z[f"{key}_{kind}_idx"]
            out.setdefault(kind, []).extend(xy[idx[i]:idx[i + 1]] for i in range(len(idx) - 1))
        out["_labels"] += [tuple(x) for x in m.get("labels") or []]
    return out


def _pick(cls, meta, e, n, r=3, skip=()):
    """The class of the map at (E, N): the most pixels in a (2r+1)² window (labels, roads and the stripes' gaps
    are not a class), with its share; None off the map."""
    import numpy as np
    px = float(meta["px"])
    col = int((float(e) - float(meta["e0"])) / px)
    row = int((float(meta["n0"]) - float(n)) / px)
    h, w = cls.shape
    if not (0 <= row < h and 0 <= col < w):
        return None
    win = cls[max(0, row - r):row + r + 1, max(0, col - r):col + r + 1].ravel()
    names = meta["classes"]
    win = np.array([c for c in win if c and names[c - 1] not in skip])
    if not win.size:
        return ("", 0.0)
    vals, cnt = np.unique(win, return_counts=True)
    i = int(cnt.argmax())
    return names[int(vals[i]) - 1], float(cnt[i]) / float(cnt.sum())


def _sea_distance(cls, meta, e, n, sea="8", reach=800.0):
    """Metres from (E, N) to the nearest sea pixel within ``reach``; None when farther (or off the map)."""
    import numpy as np
    px = float(meta["px"])
    names = meta["classes"]
    if sea not in names:
        return None
    k = names.index(sea) + 1
    col = (float(e) - float(meta["e0"])) / px
    row = (float(meta["n0"]) - float(n)) / px
    r = int(reach / px) + 1
    r0, c0 = max(0, int(row) - r), max(0, int(col) - r)
    win = cls[r0:int(row) + r + 1, c0:int(col) + r + 1]
    ys, xs = np.nonzero(win == k)
    if not ys.size:
        return None
    d = np.hypot(ys + r0 + 0.5 - row, xs + c0 + 0.5 - col).min() * px
    return float(d) if d <= reach else None


def locate(province: str, e, n) -> dict:
    """The base data of a parcel at UTM (E, N) read from the maps at the end of the notices (owner 30 Dec: «ทำข้อมูล
    แม่แบบ … เมื่อนำเข้าโฉนดที่ดินหรือแปลงที่ดินจะได้มีข้อมูลเบื้องต้น»): {"colour", "plan_doc", "env_no", "env_label",
    "city", "shore_m", "notes": [...]}; keys missing where the map does not cover the point."""
    out = {"notes": []}
    maps = _zone_maps(province)
    if not maps or e is None or n is None or not float(e) or not float(n):
        return out
    if "plan" in maps:
        cls, meta = maps["plan"]
        hit = _pick(cls, meta, e, n, skip=("แถบสีน้ำตาลอ่อน", "ขาว"))
        if hit is None:
            out["notes"].append(f"ตำแหน่งนี้อยู่นอก{meta['title']} — ดูสีที่ดินจาก LandsMaps ชั้น «ผังเมือง»")
        elif hit[0]:
            out["colour"], out["plan_doc"] = hit[0], meta["doc"]
            if hit[1] < 0.7:
                out["notes"].append(f"ใกล้แนวเขตสีที่ดินบนแผนที่ (ตรงกัน {hit[1] * 100:.0f}% ของรอบจุด) — ตรวจขอบเขตจริง")
    if "env" in maps:
        cls, meta = maps["env"]
        hit = _pick(cls, meta, e, n, skip=("น้ำ",))
        if hit is None:
            out["notes"].append(f"ตำแหน่งนี้อยู่นอก{meta['title']}")
        elif hit[0]:
            lab = hit[0]
            out["env_label"] = lab
            out["env_no"] = {"4ก": "4ก", "4ข": "4ข", "4ค": "4ค"}.get(lab, lab.split(" ")[0])
            out["env_doc"] = meta["doc"]
            if lab.startswith("4"):
                out["city"] = lab[1:]
            if hit[1] < 0.7:
                out["notes"].append(f"ใกล้แนวเขตบริเวณบนแผนที่ท้ายประกาศ (ตรงกัน {hit[1] * 100:.0f}% ของรอบจุด) — "
                                    "ตรวจขอบเขตจริง")
            out["shore_m"] = _sea_distance(cls, meta, e, n)
    if len(out) > 1:
        out["notes"].append("อ่านจากแผนที่ท้ายประกาศ (พิกัด UTM โซน 47 WGS 84 ความละเอียดประมาณ ±10–25 ม.) "
                            "— เป็นข้อมูลเบื้องต้น ยืนยันกับสำนักงานโยธาธิการและผังเมืองจังหวัด")
    return out


_LEVEL = {"res_low": "หนาแน่นน้อย", "res_mid": "หนาแน่นปานกลาง", "res_high": "หนาแน่นมาก", "com_comm": "พาณิชยกรรมระดับชุมชน",
          "com_city": "พาณิชยกรรมระดับเมือง", "com_region": "พาณิชยกรรมระดับภาค", "ind_light": "อุตสาหกรรมเบา",
          "ind_heavy": "อุตสาหกรรมหนัก", "warehouse": "คลังสินค้า", "rural": "ชนบทและเกษตรกรรม",
          "rural_cons": "อนุรักษ์ชนบทและเกษตรกรรม"}


@lru_cache(maxsize=None)
def _std2566() -> dict:
    p = DATA / "plan_standard_2566.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def standard_2566(colour: str) -> list:
    """What the planning standard of 2566 (มาตรฐานการวางและจัดทำผังเมืองรวม พ.ศ. 2566, owner 30 Dec) says of a
    colour: its code and class, and the FAR / BCR / OSR the standard gives planners for it, from the smallest town
    (table 3-7) to the largest (3-3) — lines of text; [] for a colour the standard does not list. A planners'
    standard, not the plot's rule: the plan's own regulation governs."""
    d = _std2566()
    c = next((c for c in d.get("classes") or [] if _norm(c[0]) == _norm(colour)), None)
    if c is None:
        return []
    out = [f"มาตรฐานการวางผังเมืองรวม 2566: {c[0]} = ที่ดินประเภท{c[2]} (รหัส {c[1]}) — หน้า 3-7"]
    for key in c[3] or []:
        rows = [(sz, (d["limits"].get(tb) or {}).get(key)) for sz, _pop, tb in d["city_sizes"]]
        rows = [(sz, v) for sz, v in rows if v]
        if not rows:
            continue
        fa = min(v[0] for _s, v in rows), max(v[1] for _s, v in rows)
        bc = max(v[2] for _s, v in rows)
        osr = [v[3] for _s, v in rows if v[3]]
        t = f"  {_LEVEL.get(key, key)}: FAR {fa[0]:g}–{fa[1]:g} ต่อ 1 · BCR ≤ {bc:g} %"
        if osr:
            lo, hi = min(o[0] for o in osr), max(o[1] for o in osr if o[1] is not None) if any(o[1] for o in osr) else None
            t += f" · OSR {lo:g}–{hi:g} %" if hi else f" · OSR ≥ {lo:g} %"
        tabs = ", ".join(tb for _sz, _p, tb in d["city_sizes"] if (d["limits"].get(tb) or {}).get(key))
        t += f" (เมือง{rows[-1][0]}–{rows[0][0]} · ตารางที่ {tabs})"
        out.append(t)
    out.append("  " + d.get("note", "") + " · ที่มา: " + d.get("source", ""))
    return out


def check(province: str, colour: str, use: str, height=None, shore_m=None, z_msl=None, city: str = "",
          env_no: str = "", area: str = None) -> list:
    """What the documents say of building ``use`` on land of ``colour``: [(state, text)] — state «ห้าม» / «ได้» /
    «ตรวจ» / «ข้อมูล»; each text names the document and its article."""
    out = []
    docs = documents(province)
    if not docs:
        return [("ตรวจ", f"ยังไม่มีเอกสารผังเมืองของจังหวัด{province}ในโปรแกรม — เพิ่มประกาศด้วยปุ่ม «เพิ่มประกาศ»")]
    if area is None:
        areas_ = plan_areas(province)
        area = areas_[0]
        if len(areas_) > 1:                            # review 31 Dec: say which plan the answer is of
            out.append(("ตรวจ", f"จังหวัด{province}มีผังเมืองรวมหลายฉบับคนละพื้นที่ ({', '.join(areas_)}) — ผลนี้ใช้ผัง"
                                f"เมืองรวม{area} · เลือกผังของพื้นที่ที่แปลงตั้งอยู่ในหน้าตรวจผังเมือง"))
    for d in docs:
        if d.get("kind") == "ผังเมืองรวม" and (d.get("area") or "") != (area or ""):
            continue                                   # another plan of the province, over another area
        if d["state"] in ("หมดอายุ", "ไม่ทราบ"):
            out.append(("ตรวจ", f"{d['title']}: {d['state']} — {d['why']}"))
    colour, _, areas = str(colour or "").partition("|")     # «สีชมพู|ช. 2»: one of the coded types of a colour
    z = next((z for z in plan_zones(province, area) if _norm(z.get("colour")) == _norm(colour)
              and (not areas or _norm(z.get("areas")) == _norm(areas))), None)
    words = USES.get(use, (use,))
    if z is None:
        out.append(("ตรวจ", f"ไม่พบที่ดิน{colour}ในผังเมืองรวมที่บันทึกไว้ — ตรวจสีจากแผนที่ผังเมือง (LandsMaps ชั้น "
                            "«ผังเมือง») แล้วเลือกใหม่"))
    else:
        if z.get("ref_only"):
            out.append(("ตรวจ", f"ฉบับที่ใช้บังคับคือ {z['ref_only']} — ยังไม่มีข้อความฉบับนี้ในโปรแกรม ข้อกำหนดด้านล่างมาจาก"
                                f"ฉบับเดิม ({z['doc']}) ใช้เป็นข้อมูลอ้างอิงเท่านั้น · นำเข้าไฟล์ฉบับใหม่ด้วยปุ่ม «เพิ่ม/อัปเดตประกาศ»"))
        head = f"{z['doc']} {z.get('article', '')}: ที่ดิน{z['colour']} = ประเภท{z['name']}"
        out.append(("ข้อมูล", head + (f" — ใช้ประโยชน์หลักเพื่อ{z['main_uses']}" if z.get("main_uses") else "")))
        for ln in standard_2566(z["colour"]):              # the planners' standard, as a reference only
            out.append(("ข้อมูล", ln.strip()))
        dn = next((d.get("note") or "" for d in docs if d["id"] == z["doc"]), "")
        if "ข้อ 1 (4)" in dn:                   # a provincial plan gives way to a city / community plan
            out.append(("ตรวจ", next(x for x in dn.split(" · ") if "ข้อ 1 (4)" in x)))
        if z.get("other_pct") is not None:
            of = z.get("other_of") or "ที่ดินประเภทนี้ในแต่ละบริเวณ"
            out.append(("ข้อมูล", f"กิจการอื่นใช้เพิ่มได้ไม่เกินร้อยละ {z['other_pct']} ของ{of}"
                                  + (f" (แก้ไขโดย {z['amended_by']})" if z.get("amended_by") and "ร้อยละ" not in
                                     z["amended_by"] else "")))
        if z.get("conditions") is not None:          # read from the page images: every use of the land type
            for r_ in z["conditions"]:
                out.append(("ข้อมูล", f"เงื่อนไข: {r_}"))
        else:
            for r_ in z.get("other_rules") or other_rules(z.get("text") or ""):
                out.append(("ข้อมูล", f"กิจการอื่น: {r_}"))
        if z.get("amended_by") and "ร้อยละ" in z["amended_by"]:
            out.append(("ข้อมูล", f"แก้ไขโดย {z['amended_by']}"))
        fl = factory_list(province, area) if use == "โรงงาน" else None
        if fl:
            col = fl["cols"].get(z["colour"])
            n_ok = sum(1 for r in fl["list"] if (r["allow"].get(z["colour"]) or []))
            out.append(("ตรวจ", f"บัญชีโรงงานท้ายประกาศ: ที่ดิน{z['colour']} ประกอบกิจการโรงงานได้ {n_ok} รายการ"
                                + (f" (เฉพาะบริเวณหมายเลข {col['areas'][0]}–{col['areas'][1]})" if col and col.get("areas") else "")
                                + " — ค้นหาประเภทโรงงานในช่อง «ประเภทโรงงาน»" if col else
                                f"บัญชีโรงงานท้ายประกาศ: ที่ดิน{z['colour']}ไม่อยู่ในบัญชี — โรงงานทำไม่ได้"))
        hit = [p for p in z.get("prohibited") or [] if any(w in p for w in words)]
        allow_main = any(w in (z.get("main_uses") or "") for w in words)
        for p in hit:
            exc = " (มีข้อยกเว้น — อ่านข้อความเต็ม)" if "เว้นแต่" in p else ""
            out.append(("ห้าม", f"ห้าม: {p}{exc}"))
        if not hit:
            out.append(("ได้" if allow_main else "ตรวจ",
                        f"{use}: {'อยู่ในการใช้ประโยชน์หลักของที่ดินประเภทนี้' if allow_main else 'ไม่อยู่ในรายการห้าม — เป็นกิจการอื่น ใช้ได้' + ('ภายในสัดส่วนข้างต้น' if z.get('other_pct') is not None else 'ตามเงื่อนไขของข้อนี้ (อ่านข้อความเต็ม)')}"))
    ez = next((z for z in env_zones(province) if str(z.get("no")) == str(env_no)), None) if env_no else None
    if ez is None and env_no == "8":
        out.append(("ข้อมูล", "บริเวณที่ 8 ตามแผนที่ท้ายประกาศเขตคุ้มครองสิ่งแวดล้อม (พื้นที่ทะเล) — อ่านข้อกำหนด"
                              "ของบริเวณที่ 8 ในประกาศ"))
    if ez is None and env_no != "8":
        ez = env_zone_of(province, shore_m, z_msl, city)
    if ez is not None:
        rule = ez.get("rule") or ""
        out.append(("ข้อมูล", f"{ez['doc']} {ez.get('article', '')}: บริเวณที่ {ez['no']} — {rule}"))
        if ez.get("forbid"):
            out.append(("ห้าม", f"บริเวณที่ {ez['no']}: ห้ามก่อสร้าง เว้นแต่กรณีที่ประกาศยกเว้น (อ่านข้อความเต็ม)"))
        if height is not None and ez.get("height") is not None and float(height) > float(ez["height"]):
            out.append(("ห้าม", f"อาคารสูง {float(height):.2f} ม. เกินที่ประกาศกำหนด {float(ez['height']):g} ม. "
                                f"ในบริเวณที่ {ez['no']}"))
        if shore_m is not None and float(shore_m) < 20.0 and str(ez.get("no")) == "1":
            out.append(("ห้าม", f"ห่างแนวชายฝั่งทะเล {float(shore_m):.2f} ม. < 20 ม. (ข้อ 6 (1))"))
        for t in (_shipped(province).get("env_notes") or {}).get(ez["doc"]) or []:
            out.append(("ข้อมูล", t))
    elif env_zones(province) and all(z.get("map") for z in env_zones(province)):
        zs_ = env_zones(province)
        out.append(("ตรวจ", f"{zs_[0]['doc']}: แบ่งพื้นที่เป็น {len(zs_)} บริเวณตามแผนที่ท้ายประกาศ — ดูว่าแปลงอยู่บริเวณใด "
                            "(ถามสำนักงานทรัพยากรธรรมชาติและสิ่งแวดล้อมจังหวัด) แล้วเลือกบริเวณ"))
        for z in zs_:
            out.append(("ข้อมูล", f"บริเวณที่ {z['no']} ({z.get('article', '')}): {z.get('rule', '')}"))
        for t in (_shipped(province).get("env_notes") or {}).get(zs_[0]["doc"]) or []:
            out.append(("ข้อมูล", t))
    elif env_zones(province) and shore_m is None and z_msl is None:
        out.append(("ตรวจ", "จังหวัดนี้มีประกาศเขตคุ้มครองสิ่งแวดล้อม — กรอกระยะจากชายฝั่งและค่าระดับ Z ของแปลง"))
    out.append(("ข้อมูล", "ผลนี้ช่วยตรวจเบื้องต้น — ยืนยันกับสำนักงานโยธาธิการและผังเมืองจังหวัดก่อนยื่นขออนุญาต"))
    return out


def factory_list(province: str, area: str = None):
    """The notice's table of factories allowed per land type (บัญชีท้ายประกาศ), or None — {"doc", "source", "cols",
    "terms", "list": [{no, sub, type, name, allow {colour: [classes]}, only, note}]}."""
    fl = _shipped(province).get("factory_lists") or {}
    for doc, v in fl.items():
        if area is None or (area and area in doc):
            return dict(v, doc=doc)
    return None


def _in_range(no: str, rng) -> bool:
    try:
        a, b = (tuple(int(x) for x in str(r).split(".")) for r in rng)
        k = tuple(int(x) for x in str(no).split("."))
    except ValueError:
        return True
    return a <= k <= b


def factory_check(province: str, colour: str, query: str = "", cls=None, plot_no: str = "", area: str = None) -> list:
    """What the table says of a factory on land of ``colour`` (owner 1 Jan: the Takua Pa list imported): [(state,
    text)] for every row matching ``query`` (words of its type/name, or «ลำดับ 12» / «12 (3)»), ``cls`` the factory
    class 1–3 (กฎหมายว่าด้วยโรงงาน) or None for all, ``plot_no`` the land's area number (บริเวณหมายเลข, e.g. 2.8)."""
    import re as _re
    fl = factory_list(province, area)
    if not fl:
        return []
    colour = str(colour or "").partition("|")[0]
    col = fl["cols"].get(colour)
    out = []
    if col is None:
        return [("ห้าม", f"{fl['doc']}: ที่ดิน{colour}ไม่อยู่ในบัญชีโรงงานท้ายประกาศ — ประกอบกิจการโรงงานไม่ได้ "
                         "(เว้นแต่ข้อของที่ดินประเภทนั้นกำหนดไว้)")]
    if col.get("areas") and plot_no and not _in_range(plot_no, col["areas"]):
        return [("ห้าม", f"{fl['doc']}: บัญชีโรงงานให้ที่ดิน{colour}ทำได้เฉพาะบริเวณหมายเลข {col['areas'][0]} ถึง "
                         f"{col['areas'][1]} — บริเวณ {plot_no} ไม่อยู่ในช่วงนี้")]
    q = str(query or "").strip()
    m = _re.match(r"^(?:ลำดับ(?:ที่)?\s*)?(\d+)\s*(?:\(?\s*(\d+)\s*\)?)?$", q)
    rows = fl["list"]
    if m:
        rows = [r for r in rows if r["no"] == int(m.group(1)) and (not m.group(2) or r["sub"] == int(m.group(2)))]
    elif q:
        words = q.split()
        rows = [r for r in rows if all(w in (r["type"] + " " + r["name"]) for w in words)]
    if not rows:
        return [("ตรวจ", f"ไม่พบ «{q}» ในบัญชีโรงงานท้ายประกาศ{fl['doc']} — ประเภทที่ไม่อยู่ในบัญชีประกอบกิจการในที่ดิน"
                         "ประเภทนี้ไม่ได้ · ค้นหาด้วยคำอื่นหรือลำดับที่ตามกฎหมายว่าด้วยโรงงาน")]
    for r in rows[:40]:
        lab = f"ลำดับ {r['no']}" + (f" ({r['sub']}) {r['name']}" if r.get("sub") else f" {r['name']}")
        got = r["allow"].get(colour) or []
        only = ((r.get("only") or {}).get(colour) or {})
        if cls:
            ok = int(cls) in got
            txt = f"{lab}: จำพวกที่ {cls} " + ("ทำได้" if ok else "ทำไม่ได้") + f" ในที่ดิน{colour}"
        else:
            ok = bool(got)
            txt = f"{lab}: ที่ดิน{colour} " + (f"ทำได้จำพวกที่ {', '.join(str(x) for x in got)}" if got else "ทำไม่ได้ทุกจำพวก")
        if ok and only and (not cls or int(cls) in only.get("classes", [])):
            areas = ", ".join(only.get("areas") or [])
            if plot_no and areas and plot_no not in (only.get("areas") or []):
                ok, txt = False, txt + f" — แต่เฉพาะบริเวณหมายเลข {areas} (แปลงอยู่บริเวณ {plot_no})"
            else:
                txt += f" (ได้ * เฉพาะบริเวณหมายเลข {areas})"
        if r.get("note") and not only:
            txt += f" — หมายเหตุ: {r['note']}"
        out.append(("ได้" if ok else "ห้าม", txt))
    if len(rows) > 40:
        out.append(("ข้อมูล", f"พบ {len(rows)} รายการ แสดง 40 รายการแรก — พิมพ์คำค้นให้แคบลง"))
    out.append(("ข้อมูล", f"ที่มา: {fl['source']}"))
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


# ---------------------------------------------------------------------------------------------------------------------
# ประกาศรายจังหวัดจากอินเทอร์เน็ต (owner 29 Dec «ให้ตั้งค่า และให้ผู้ใช้เลือกว่าจะใช้จังหวัดไหน จากนั้นให้โปรแกรมค้นหา
# จากอินเทอร์เน็ต เพื่อนำมาใช้ในโปรแกรม จะทำให้โปรแกรมทำงานเบาลง»): the program ships no province's notices but the
# ones it has read; the user picks the province, the program searches the planning department's document search
# and opens the gazette search in the browser (both sites check for a person: never fetched behind the user's back),
# and the regulation's PDF the user saves is read here — its title, gazette reference, dates, term and every colour's
# uses and prohibitions — and kept as that province's data (cancelling or amending the older one).

DPT_SEARCH = "https://townsquare-search.dpt.go.th/api/document/search"
SEARCH_EVERY_DAYS = 7
_TH_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_MONTHS = {"มกราคม": 1, "กุมภาพันธ์": 2, "มีนาคม": 3, "เมษายน": 4, "พฤษภาคม": 5, "มิถุนายน": 6, "กรกฎาคม": 7,
           "สิงหาคม": 8, "กันยายน": 9, "ตุลาคม": 10, "พฤศจิกายน": 11, "ธันวาคม": 12}
_YEARS = {"หนึ่ง": 1, "สอง": 2, "สาม": 3, "สี่": 4, "ห้า": 5, "หก": 6, "เจ็ด": 7, "แปด": 8, "เก้า": 9, "สิบ": 10}


def _save_user(u: dict) -> None:
    p = _user_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(u, ensure_ascii=False, indent=1), encoding="utf-8")


def chosen_province() -> str:
    """The province the user set to work with ('' = none yet)."""
    return str((_user().get("_settings") or {}).get("province") or "")


def set_province(province: str) -> None:
    u = _user()
    u.setdefault("_settings", {})["province"] = str(province or "")
    _save_user(u)


def _clean(text: str) -> str:
    """Thai digits to Arabic, «ํา» to «ำ», a mark split from its letter joined back, runs of space to one."""
    import re
    t = str(text or "").translate(_TH_DIGITS).replace("\u0e4d\u0e32", "\u0e33")
    t = re.sub(r"[ \t]+(?=[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e])", "", t)
    return re.sub(r"[ \t]+", " ", t)


def _flat(text: str) -> str:
    """For matching only: no spaces, no vowel/tone marks above or below (the PDF text puts them out of order)."""
    import re
    return re.sub(r"[\s\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]", "", _clean(text))


def _iso(day, month_th, year_be) -> str:
    try:
        return _dt.date(int(year_be) - 543, _MONTHS[month_th], int(day)).isoformat()
    except (KeyError, ValueError, TypeError):
        return ""


def other_rules(flat: str) -> list:
    """The conditions on the other uses of a land type when the plan sets them as a list rather than a quota (the
    provincial plans: «สำหรับการใช้ประโยชน์ที่ดินเพื่อกิจการอื่น ให้เป็นไปตามที่กำหนด ดังต่อไปนี้ (1) … (2) ให้มีที่ว่าง
    ไม่น้อยกว่าร้อยละยี่สิบของแปลงที่ดิน») — review 31 Dec: shown in the check, not left to «อ่านข้อความเต็ม»."""
    import re
    m = re.search(r"เพื่อกิจการอื่น\s*ให้เป็นไปตามที่กำหนด\s*ดังต่อไปนี้(.+?)(?=ที่ดินประเภทนี้|$)", flat or "")
    if not m:
        # a single condition: «เพื่อกิจการอื่นให้ดำเนินการ…ได้ในอาคารที่มีความสูงไม่เกิน 16 เมตร» — a quota of the
        # land type («ให้ใช้ได้ไม่เกินร้อยละ… ของที่ดินประเภทนี้») is other_pct's, not this
        one = re.search(r"เพื่อกิจการอื่น\s*ให้(?!ใช้ได้ไม่เกินร้อยละ|ใช้เพิ่มได้)(.+?)(?=ที่ดินประเภทนี้|$)", flat or "")
        if not one:
            return []
        parts = [x.strip() for x in re.split(r"\(\d+\)", "ให้" + one.group(1)) if x.strip()]
        return [x[:400] for x in parts]
    out = []
    for it in re.split(r"\(\d+\)", m.group(1)):
        it = it.strip()
        if it:
            out.append(it[:400])
    return out


def parse_zones(text: str) -> list:
    """The colours of a comprehensive-plan regulation: [{no, areas, colour, name, main_uses, other_pct, prohibited,
    article, text}] — numbered «(1) ที่ดินในบริเวณหมายเลข … ที่กำหนดไว้เป็นสี… ให้เป็นที่ดินประเภท…» and each
    type's article «ข้อ n ที่ดินประเภท… ให้ใช้ประโยชน์ที่ดินเพื่อ… เป็นส่วนใหญ่ … ห้ามใช้ประโยชน์ที่ดินเพื่อ … (1) (2)»."""
    import re
    head = re.compile(r"^\s*(?:(?:หน้า|หนา้|หนา)\s*[๐-๙0-9]+|(?:เล่ม|เลม่|เลม)\s*[๐-๙0-9]+\s*ตอน(?:ที่|พิเศษ)?\s*[๐-๙0-9]+\s*[กขคง]|"
                      r"[๐-๙0-9]{1,2}\s*[ก-๙]+\s*[๐-๙0-9]{4})\s*$")      # the gazette's running head
    lines = [ln for ln in str(text or "").split("\n") if ln.strip() and "ราชกิจจานุเบกษา" not in ln
             and not head.search(ln)]
    t = "\n".join(re.sub(r"\s+", " ", ln).strip() for ln in lines)
    t = re.sub(r"(?<=[\u0e00-\u0e7f]) (?=[\u0e00-\u0e7f])", "", t).translate(_TH_DIGITS).replace("\u0e4d\u0e32", "\u0e33")
    # «ที่ดิน» with its marks out of order in the PDF's text (owner 31 Dec, the 2553 plan of เมืองเบตง: «ท่ดีิน»)
    t = re.sub(r"ท[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]{1,3}ด[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]{0,2}ิ?น",
               lambda m: "ที่ดิน" if sorted(m.group(0)) == sorted("ที่ดิน") else m.group(0), t)
    t = t.replace("\u0e32\u0e4d", "\u0e33")                 # «กาํหนด»: the nikhahit after the sara aa
    # a font with no «ำ» in the PDF's text (owner 31 Dec, ผังเมืองรวมชุมชนโคกกลอย-ท้ายเหมือง 2566: «กาหนด», «น้ามัน»): the
    # words of these notices given their sara am back
    for a_, b_ in (("กาหนด", "กำหนด"), ("จาพวก", "จำพวก"), ("ดาเนิน", "ดำเนิน"), ("จาหน่าย", "จำหน่าย"),
                   ("น้ามัน", "น้ำมัน"), ("น้าตาล", "น้ำตาล"), ("น้าเงิน", "น้ำเงิน"), ("บาบัด", "บำบัด"),
                   ("กาจัด", "กำจัด"), ("น้าเสีย", "น้ำเสีย"), ("น้าทิ้ง", "น้ำทิ้ง"), ("ลาคลอง", "ลำคลอง"),
                   ("แหล่งน้า", "แหล่งน้ำ"), ("แม่น้า", "แม่น้ำ"), ("ต้นน้า", "ต้นน้ำ"), ("ลาธาร", "ลำธาร"),
                   ("บารุง", "บำรุง"), ("จาแนก", "จำแนก"), ("สาหรับ", "สำหรับ"), ("ทาการ", "ทำการ"),
                   ("ตาบล", "ตำบล"), ("อาเภอ", "อำเภอ"), ("ราคาญ", "รำคาญ"), ("ชารุด", "ชำรุด")):
        t = t.replace(a_, b_)
    zones = []
    tz = t.replace("\n", "").replace(") ที่ดิน", ")ที่ดิน")
    for m in re.finditer(r"\((\d+)\)ที่ดินในบริเวณหมายเลข([\d.]+)(?:ถึงหมายเลข|และหมายเลข)?([\d.]*)\s*(?:ที่)?กำหนดไว้เป็น(.+?)"
                         r"ให้เป็นที่ดินประเภท(.+?)(?=\(\d+\)ที่ดินในบริเวณ|ข้อ\d)", tz, re.S):
        zones.append({"no": int(m.group(1)), "areas": f"{m.group(2)}–{m.group(3)}" if m.group(3) else m.group(2),
                      "colour": m.group(4).strip(), "name": m.group(5).strip()})
    # the newer layout (owner 30 Dec, the 2560 plans of Rayong / Nong Khai): «(1) ที่ดินประเภท ช. 1 ถึง ช. 4 ที่กำหนดไว้
    # เป็นสีชมพู ให้เป็นที่ดินประเภทชุมชน …» — a group of coded types, each with its own article «ข้อ n ที่ดินประเภท ช. 1»
    groups = []
    for m in re.finditer(r"\((\d+)\)ที่ดินประเภท([ก-ฮ]{1,2}\.[^()]{0,30}?)ที่กำหนดไว้เป็น(.+?)ให้เป็นที่ดินประเภท"
                         r"(.+?)(?:โดยมีวัตถุประสงค์|มีวัตถุประสงค์|(?=\(\d+\)ที่ดิน|ข้อ\d))", tz, re.S):
        if any(z["no"] == int(m.group(1)) for z in zones):
            continue
        groups.append({"no": int(m.group(1)), "codes": re.sub(r"\s+", " ", m.group(2)).strip(),
                       "prefix": m.group(2).strip().split(".")[0] + ".", "colour": m.group(3).strip(),
                       "name": m.group(4).strip()})

    def _group(code):
        pre = code.replace(" ", "").split(".")[0] + "."
        return next((g for g in groups if g["prefix"] == pre), None)
    words = {"ห้า": 5, "สิบ": 10, "สิบห้า": 15, "ยี่สิบ": 20, "สาม": 3, "หนึ่ง": 1, "สอง": 2, "ยี่สิบห้า": 25,
             "สามสิบ": 30}
    arts = list(re.finditer(r"ข้อ\s*(\d+)\s*ที่ดินประเภท", t))
    for i, a in enumerate(arts):
        end = arts[i + 1].start() if i + 1 < len(arts) else len(t)
        nxt = re.compile(rf"ข้อ\s*{int(a.group(1)) + 1}(?!\d)").search(t, a.end())   # the next article, whatever it is
        if nxt and nxt.start() < end:
            end = nxt.start()
        flat = t[a.start():end].replace("\n", "")
        nm = re.match(r"ข้อ\s*\d+\s*ที่ดินประเภท(.+?)(?=ให้ใช้ประโยชน์ที่ดิน|เป็นที่ดินประเภท|ที่มีวัตถุประสงค์)", flat)
        if not nm:
            continue
        name = nm.group(1).strip()
        uses = re.search(r"ให้ใช้ประโยชน์ที่ดินเพื่อ(.+?)(?:เป็นส่วนใหญ่|สำหรับการใช้ประโยชน์|ที่ดินประเภทนี้|"
                         r"การใช้ประโยชน์ที่ดินเพื่อกิจการ|เท่านั้น)", flat)
        quota = re.search(r"ไม่เกินร้อยละ(\S+?)ของที่ดินประเภทนี้", flat)
        q = None
        if quota:
            w = quota.group(1)
            q = words.get(w) or (int(w) if w.isdigit() else w)
        pro = []
        pm = re.search(r"ห้ามใช้ประโยชน์(?:ใน)?ที่ดินเพื่อกิจการ(?:ตามที่กำหนด)?ดังต่อไปนี้(.+?)(?=ที่ดินประเภทนี้|$)", flat)
        if pm:
            body, marks, k, pos = pm.group(1), [], 1, 0
            while True:                                      # (1) (2) … in order: «ตาม (7) และ (8)» is no item
                j = body.find(f"({k})", pos)
                if j < 0:
                    break
                marks.append(j)
                pos, k = j + 3, k + 1
            for a_, b_ in zip(marks, marks[1:] + [len(body)]):
                item = re.split(r"ถ้ามีการ|ข้อห้ามการ", body[a_:b_].split(")", 1)[1])[0].strip()
                if item:
                    pro.append(item[:1500])
        if not uses:                       # the coded layout states its purpose, not its uses
            uses = re.search(r"มีวัตถุประสงค์เพื่อ(.+?)(?:ที่ดินประเภทนี้|$)", flat) or \
                re.search(r"ให้เป็นไปดังต่อไปนี้(.+?)(?=ข้อ\d|$)", flat)
        rec = {"main_uses": uses.group(1).strip() if uses else "", "other_pct": q, "prohibited": pro,
               "other_rules": other_rules(flat),
               "article": f"ข้อ {a.group(1)}", "text": re.sub(r"\s+", " ", flat).strip()[:6000]}
        z = next((z for z in zones if not z.get("article") and
                  (z["name"].replace(" ", "") == name.replace(" ", "") or z["name"].startswith(name[:18]) or
                   name.startswith(z["name"][:18]))), None)
        cm = re.fullmatch(r"([ก-ฮ]{1,2}\.\s*\d*)", name)
        g = _group(cm.group(1)) if cm else None
        if g and not z:
            code = cm.group(1).strip()
            zones.append({"no": g["no"], "areas": code, "colour": g["colour"], "name": f"{g['name']} ({code})", **rec})
        elif z:
            z.update(rec)
        else:
            zones.append({"no": None, "areas": "", "colour": "", "name": name, **rec})
    for g in groups:                       # a group with no article of its own (its rules sit in the group's text)
        if not any(z["no"] == g["no"] for z in zones):
            zones.append({"no": g["no"], "areas": g["codes"], "colour": g["colour"], "name": g["name"],
                          "main_uses": "", "other_pct": None, "prohibited": [], "article": "", "text": ""})
    return sorted(zones, key=lambda z: (z["no"] is None, z["no"] or 0, str(z.get("areas"))))


def parse_notice(text: str) -> dict:
    """What a regulation / notice says about itself: {"kind", "title", "province", "gazette", "signed", "effective",
    "expires", "years", "cancels_words": the documents it says it cancels (text)} — '' where it does not say."""
    import re
    c = _clean(text)
    f = _flat(text)
    kind = "ผังเมืองรวม" if _flat("ผังเมืองรวม") in f[:4000] else \
        "เขตคุ้มครองสิ่งแวดล้อม" if _flat("คุ้มครองสิ่งแวดล้อม") in f[:6000] else "ประกาศ"
    title = ""
    m = re.search(r"(กฎกระทรวง\s*\n?\s*ให้ใช้บังคับผังเมืองรวม[^\n]+(?:\n\s*พ\.ศ\.\s*\d{4})?)", c)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    else:
        m = re.search(r"(ประกาศ[^\n]{0,40}\n?[^\n]*เรื่อง[^\n]+(?:\n[^\n]+){0,2})", c)
        if m:
            title = re.sub(r"\s+", " ", m.group(1)).strip()[:250]
    prov = ""
    m = re.search(r"ผังเมืองรวม(?:จังหวัด|เมือง|ชุมชน)([ก-๙]+?)(?:\s|พ\.ศ|$)", c)
    if m:
        prov = m.group(1)
    gz = re.search(r"เล่ม\s*(\d+)\s*ตอน(?:ที่|พิเศษ)?\s*(\d+)\s*([กขคง])", c)
    gdate = re.search(r"ราชกิจจานุเบกษา\s*(\d{1,2})\s*([ก-๙]+)\s*(\d{4})", c)
    gazette = ""
    if gz:
        gazette = f"เล่ม {gz.group(1)} ตอน {gz.group(2)} {gz.group(3)}"
    published = _iso(*gdate.groups()) if gdate else ""
    sg = re.search(r"ให้ไว้\s*ณ\s*วันที่\s*(\d{1,2})\s*([ก-๙]+)\s*(?:พ\.ศ\.)?\s*(\d{4})", c)
    signed = _iso(*sg.groups()) if sg else ""
    years = None
    ym = re.search(r"มกำหนด([ก-๙]{2,6}?)ป", f)
    if ym:
        years = {_flat(k): v for k, v in _YEARS.items()}.get(ym.group(1))
    effective = ""
    if _flat("ให้ใช้บังคับเมื่อพ้นกำหนดสิบห้าวัน") in f and published:
        effective = (_dt.date.fromisoformat(published) + _dt.timedelta(days=15)).isoformat()
    elif published:
        effective = published
    expires = ""
    if years and effective:
        e = _dt.date.fromisoformat(effective)
        try:
            expires = e.replace(year=e.year + years).isoformat()
        except ValueError:
            expires = (e + _dt.timedelta(days=365 * years)).isoformat()
    cancels = [re.sub(r"\s+", " ", x).strip()[:200] for x in re.findall(r"ให้ยกเลิก([^\n]+(?:\n[^\n]+)?)", c)[:5]]
    return {"kind": kind, "title": title, "province": prov, "gazette": gazette, "published": published,
            "signed": signed, "effective": effective, "expires": expires, "years": years, "cancels_words": cancels}


def read_pdf_text(path) -> str:
    """The text of a PDF (QtPdf, nothing to install)."""
    from core import wanic_obec as O
    return O.read_pdf(path)


def import_notice(province: str, path=None, text: str = None, cancels=None, url: str = "") -> dict:
    """Read a regulation the user saved (``path`` PDF, or ``text``) and keep it as ``province``'s document: its own
    details, and — a comprehensive plan — every colour. ``cancels`` None: as the document says (it «ให้ยกเลิก»s an
    older one → that one is cancelled; otherwise both apply, the newer first). → {"doc", "zones", "info", "warn"}."""
    text = text if text is not None else read_pdf_text(path)
    info = parse_notice(text)
    warn = []
    if info["province"] and province and _norm(info["province"]) != _norm(province):
        warn.append(f"ประกาศนี้เป็นของ {info['province']} ไม่ใช่ {province} — ตรวจไฟล์อีกครั้ง")
    zones = parse_zones(text) if info["kind"] == "ผังเมืองรวม" else []
    if info["kind"] == "ผังเมืองรวม" and not zones:
        warn.append("อ่านสีของที่ดินในประกาศไม่ได้ (ไฟล์อาจเป็นภาพสแกน) — บันทึกเฉพาะรายละเอียดประกาศไว้")
    year = (info["effective"] or info["published"] or "")[:4]
    doc = {"id": info["title"] or f"{info['kind']} {province} {year}".strip(), "kind": info["kind"],
           "title": info["title"], "gazette": info["gazette"], "published": info["published"],
           "signed": info["signed"], "effective": info["effective"], "expires": info["expires"],
           "status": "ใช้บังคับ", "source": url or (str(path) if path else ""),
           "note": "อ่านจากไฟล์ประกาศที่ผู้ใช้นำเข้า" + (f" · อายุ {info['years']} ปี" if info["years"] else "")}
    cut = bool(info["cancels_words"]) if cancels is None else bool(cancels)
    stored = add_document(province, doc, cut)
    if zones:
        u = _user()
        u.setdefault(province, {}).setdefault("plan_zones", {})[stored["id"]] = zones
        _save_user(u)
    return {"doc": stored, "zones": zones, "info": info, "warn": warn}


def search_links(province: str) -> list:
    """[(label, url)] to open in the browser for the province's documents (the sites ask a person to pass their
    check, so the program does not fetch them itself)."""
    from urllib.parse import quote
    q1 = f"กฎกระทรวงให้ใช้บังคับผังเมืองรวมจังหวัด{province}"
    q2 = f"ประกาศ เขตคุ้มครองสิ่งแวดล้อม {province}"
    return [("ราชกิจจานุเบกษา — กฎกระทรวงผังเมืองรวม",
             "https://www.google.com/search?q=" + quote(q1 + " site:ratchakitcha.soc.go.th")),
            ("ราชกิจจานุเบกษา — เขตคุ้มครองสิ่งแวดล้อม",
             "https://www.google.com/search?q=" + quote(q2 + " site:ratchakitcha.soc.go.th")),
            ("กรมโยธาธิการและผังเมือง — ค้นเอกสาร", "https://townsquare.dpt.go.th/"),
            ("ระบบสารสนเทศผังเมือง (ค้นด้วยชื่อจังหวัด)", "https://www.google.com/search?q=" + quote(q1 + " pdf"))]


def search_online(province: str, timeout: float = 20.0, fetch=None) -> dict:
    """The planning department's document search for the province's plans: {"items": [{title, date, url, category}],
    "new": items not seen before, "error": ''}. ``fetch(url) → bytes`` for the tests; the result is remembered
    (the last check and what was seen), so a check more often than :data:`SEARCH_EVERY_DAYS` is not needed."""
    from urllib.parse import quote
    import urllib.request
    out = {"items": [], "new": [], "error": ""}

    def get(url):
        if fetch is not None:
            return fetch(url)
        req = urllib.request.Request(url, headers={"User-Agent": "WANICNSURVEY"})
        with urllib.request.urlopen(req, timeout=timeout) as r:          # noqa: S310 - a fixed https host
            return r.read()
    seen_ids = set()
    for q in (f"ผังเมืองรวมจังหวัด{province}", f"ผังเมืองรวมเมือง{province}", province):
        try:
            raw = get(f"{DPT_SEARCH}?limit=40&skip=0&query={quote(q)}")
            data = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        except Exception as e:                                           # noqa: BLE001 - offline, the site down
            out["error"] = f"ค้นหาไม่ได้: {e}"
            break
        for d in ((data.get("result") or {}).get("data") or []):
            s = d.get("_source") or {}
            head = str(s.get("data_doc_mainheading") or "")
            tags = str(s.get("meta_doc_tags") or "")
            if _norm(province) not in _norm(head + tags) or d.get("_id") in seen_ids:
                continue
            seen_ids.add(d.get("_id"))
            out["items"].append({"id": d.get("_id"), "title": head, "date": str(s.get("meta_doc_created_datetime") or "")[:10],
                                 "url": s.get("meta_doc_file_path") or "", "category": s.get("meta_doc_category_level2") or ""})
    u = _user()
    rec = u.setdefault("_search", {}).setdefault(province, {})
    before = set(rec.get("seen") or [])
    out["new"] = [i for i in out["items"] if i["id"] not in before]
    if not out["error"]:
        rec["checked"] = _today().isoformat()
        rec["seen"] = sorted(before | {i["id"] for i in out["items"]})
        _save_user(u)
    return out


def search_due(province: str, today=None) -> bool:
    """True when the province was never searched, or not in the last :data:`SEARCH_EVERY_DAYS` days."""
    last = _date(((_user().get("_search") or {}).get(province) or {}).get("checked"))
    return last is None or ((today or _today()) - last).days >= SEARCH_EVERY_DAYS
