# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สรุปโครงสร้าง (owner 29 Dec «เพิ่มความสามารถด้านการคำนวณโครงสร้าง … ให้ใช้งานได้ง่ายขึ้น»): from one
analysis of the model —

* the use ratio (demand / capacity, the calc book's own figure) of every member, banded in colours, so the
  3-D model can be painted by how hard each piece works (green → red, red = does not pass);
* a table per kind of member: how many, the highest ratio, how many fail, the worst one;
* the pieces of the model counted as concrete work and steel work;
* the reinforcing steel weighed per bar size (RB6 … DB25), from the same cutting list as the BOQ.

Nothing here changes the model; the panel paints and restores the colours (undoable)."""
from __future__ import annotations

import math
import re

#: (upper ratio, colour (r, g, b) 0–1, label) — the bands of the ratio map, low to high
BANDS = (
    (0.50, (0.09, 0.64, 0.29), "≤ 0.50 เหลือกำลังมาก"),
    (0.70, (0.52, 0.80, 0.09), "0.51 – 0.70"),
    (0.90, (0.92, 0.70, 0.03), "0.71 – 0.90"),
    (1.00, (0.98, 0.45, 0.09), "0.91 – 1.00 ใกล้เต็มกำลัง"),
    (math.inf, (0.86, 0.15, 0.15), "> 1.00 ไม่ผ่าน"),
)
NO_RESULT = (0.62, 0.64, 0.68)                        # a piece with no calculation of its own

#: the calc's member group → Thai heading, in load-path order (roof → footings)
GROUP_TH = {"roof": "โครงหลังคาเหล็ก", "slab": "พื้น", "stair": "บันได", "beam": "คาน",
            "column": "เสา / ตอม่อ", "footing": "ฐานราก", "pile": "เสาเข็ม"}

#: 3-D kinds of each work (the Model Explorer of the reference: งานคอนกรีต / งานเหล็กรูปพรรณ)
CONCRETE = {"footing": "ฐานราก", "pile": "เสาเข็ม", "stump": "ตอม่อ", "column": "เสา", "beam": "คาน",
            "slab": "พื้น", "stair": "บันได", "band": "เสาเอ็น / ทับหลัง"}
STEEL = {"rafter": "จันทัน", "purlin": "แป", "tiebeam": "ขื่อ", "post": "ตุ๊กตา", "strut": "ค้ำยัน",
         "brace": "ค้ำยัน", "wallplate": "อะเส", "ridge": "อกไก่", "headplate": "เพลทหัวเสา",
         "gable_frame": "โครงจั่ว", "carport": "โรงจอดรถ", "dome": "โครงโดม", "boxing": "โครงค่ายมวย"}

_XY = re.compile(r"ที่ \((-?\d+(?:\.\d+)?), (-?\d+(?:\.\d+)?)\)")


def band_of(ratio):
    """(colour, label) of a ratio; ``None`` → the grey of no result."""
    if ratio is None:
        return NO_RESULT, "ไม่มีผลคำนวณ"
    for top, col, label in BANDS:
        if ratio <= top + 1e-9:
            return col, label
    return BANDS[-1][1], BANDS[-1][2]


def _ratio(m):
    r = getattr(m, "ratio", None)
    try:
        return float(r) if r is not None else None
    except (TypeError, ValueError):
        return None


def records(res) -> list:
    """[{group, mark, xy, base, name, ratio}] of every member that has a ratio."""
    out = []
    for m in (res or {}).get("members") or []:
        r = _ratio(m)
        if r is None:
            continue
        name = str(m.name)
        mk = _XY.search(name)
        out.append({"group": m.group, "mark": name.split()[0] if name.split() else "",
                    "xy": (float(mk.group(1)), float(mk.group(2))) if mk else None,
                    "base": name.split(" —")[0].strip(), "name": name, "ratio": r, "m": m})
    return out


def by_group(res) -> list:
    """[(Thai heading, count, highest ratio, failing, worst name)] per kind of member, roof → footings."""
    acc = {}
    for r in records(res):
        a = acc.setdefault(r["group"], [0, 0.0, 0, ""])
        a[0] += 1
        if r["ratio"] > a[1]:
            a[1], a[3] = r["ratio"], r["name"]
        if r["ratio"] > 1.0 + 1e-9:
            a[2] += 1
    order = list(GROUP_TH)
    return [(GROUP_TH.get(g, g), *acc[g]) for g in sorted(acc, key=lambda g: order.index(g) if g in order else 99)]


def worst(res, n=10) -> list:
    """The ``n`` members working hardest: [(ratio, Thai group, name)]."""
    rs = sorted(records(res), key=lambda r: -r["ratio"])[:n]
    return [(r["ratio"], GROUP_TH.get(r["group"], r["group"]), r["name"]) for r in rs]


_KIND_GROUP = {"footing": "footing", "pile": "footing", "stump": "column", "column": "column",
               "beam": "beam", "slab": "slab", "stair": "stair"}


def members_of_piece(wb: dict, centre, recs) -> list:
    """The calc records a 3-D piece (its ``wanic_building`` ext and plan centre) stands for: the members of its mark
    at its place (columns, stumps, footings), else every member of its mark (beams, slabs), a roof piece by its
    section, a stair by the stair calculation."""
    kind = wb.get("kind")
    mark = str(wb.get("mark") or "")
    if wb.get("part") == "roof" or kind in STEEL:
        key = str(wb.get("key") or mark)
        hit = [r for r in recs if r["group"] == "roof" and r["base"] and
               (key.startswith(r["base"]) or r["base"].startswith(key))]
        if not hit and key.split():
            hit = [r for r in recs if r["group"] == "roof" and r["base"].split()[:1] == key.split()[:1]]
        return hit
    grp = _KIND_GROUP.get(kind)
    if grp == "stair":                                  # a stair is one calculation (flights, landing beam)
        return [r for r in recs if r["group"] == "stair"]
    if grp is None or not mark:
        return []
    same = [r for r in recs if r["group"] == grp and r["mark"] == mark]
    placed = [r for r in same if r["xy"] is not None]
    if centre is not None and placed:
        best = min(placed, key=lambda r: math.dist(r["xy"], centre))
        if math.dist(best["xy"], centre) < 0.35:
            return [r for r in placed if math.dist(r["xy"], best["xy"]) < 1e-6]
    return same


def ratio_of_piece(wb: dict, centre, recs) -> float | None:
    """The highest ratio of the members a 3-D piece stands for (``members_of_piece``), or None."""
    hit = members_of_piece(wb, centre, recs)
    return max(r["ratio"] for r in hit) if hit else None


def _kind_th(wb: dict) -> str:
    k = wb.get("kind")
    return CONCRETE.get(k) or STEEL.get(k) or ("โครงหลังคา" if wb.get("part") == "roof" else str(k or "ชิ้นส่วน"))


def piece_report(wb: dict, centre, res) -> str:
    """Thai text of what the calculation says about one 3-D piece: its kind and mark, then each member it stands
    for — the check, the force and the capacity, the ratio with its band and pass / fail, the loads (DL, LL), the
    beam's moment and shear — the same figures as the calc book."""
    head = f"{_kind_th(wb)} {wb.get('mark') or wb.get('key') or ''}".strip()
    hit = members_of_piece(wb, centre, records(res))
    if not hit:
        return (f"{head}\nชิ้นนี้ไม่มีรายการคำนวณของตัวเอง (เช่น ผนัง ประตู หน้าต่าง เสาเอ็น หรือชิ้นตกแต่ง) "
                "— เลือกเสา คาน พื้น ฐานราก บันได หรือโครงหลังคา")
    worst = max(r["ratio"] for r in hit)
    lines = [head, f"อัตราส่วนสูงสุด {worst:.2f} · {band_of(worst)[1]} · "
                   f"{'ผ่าน' if worst <= 1.0 + 1e-9 else 'ไม่ผ่าน — กด «คำนวณโครงสร้างใหม่ทุกรายการ»'}", ""]
    for r in sorted(hit, key=lambda r: -r["ratio"])[:12]:
        m = r["m"]
        lines.append(f"• {r['name']}")
        lines.append(f"    แรงที่เกิด: {getattr(m, 'demand', '') or '-'}")
        lines.append(f"    กำลังที่รับได้: {getattr(m, 'capacity', '') or '-'}")
        lines.append(f"    อัตราส่วน {r['ratio']:.2f} ({band_of(r['ratio'])[1]})"
                     + (" — ผ่าน" if r["ratio"] <= 1.0 + 1e-9 else " — ไม่ผ่าน"))
        dg = getattr(m, "diagram", None)
        if dg is not None and getattr(dg, "Mmax", None) is not None:
            lines.append(f"    M+ สูงสุด {dg.Mmax:,.0f} กก.-ม. · M− {dg.Mmin:,.0f} กก.-ม. · V สูงสุด {dg.Vmax:,.0f} กก.")
        for lab, key in (("น้ำหนักคงที่ (DL)", "dl"), ("น้ำหนักจร (LL)", "ll"), ("หมายเหตุ", "note")):
            v = str(getattr(m, key, "") or "").strip()
            if v:
                lines.append(f"    {lab}: {v}")
    if len(hit) > 12:
        lines.append(f"… อีก {len(hit) - 12} รายการ (ดูในรายการคำนวณ)")
    return "\n".join(lines)


def centre_of(g):
    """The plan centre (x, y) of a 3-D piece, or None."""
    try:
        vs = [(v.x(), v.y()) for f in g.mesh.faces for v in f.vertices]
    except Exception:                                   # noqa: BLE001 - a piece with no mesh
        return None
    if not vs:
        return None
    xs, ys = [p[0] for p in vs], [p[1] for p in vs]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def ratio_colours(groups, res) -> dict:
    """{id(group): (colour, ratio or None)} of every structural / roof-frame piece — the ratio map."""
    from core import wanic_building as B
    recs = records(res)
    out = {}
    for g in groups:
        wb = (getattr(g, "ext", None) or {}).get(B.EXT_KEY) or {}
        k = wb.get("kind")
        if not (k in _KIND_GROUP or k in STEEL):
            continue
        r = ratio_of_piece(wb, centre_of(g), recs)
        out[id(g)] = (band_of(r)[0], r)
    return out


def piece_counts(groups) -> dict:
    """{"คอนกรีต": {Thai kind: n}, "เหล็กรูปพรรณ": {…}} of the generated 3-D pieces."""
    from core import wanic_building as B
    out = {"งานคอนกรีต": {}, "งานเหล็กรูปพรรณ": {}}
    for g in groups:
        wb = (getattr(g, "ext", None) or {}).get(B.EXT_KEY) or {}
        k = wb.get("kind")
        if k in CONCRETE and wb.get("part") in ("structure", None, "stair", "carport"):
            d = out["งานคอนกรีต"]
            name = CONCRETE[k]
        elif k in STEEL:
            d = out["งานเหล็กรูปพรรณ"]
            name = STEEL[k]
        else:
            continue
        d[name] = d.get(name, 0) + 1
    return out


def _dia(size: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", str(size))
    return float(m.group(1)) if m else 0.0


def rebar_by_size(data) -> list:
    """[(size, total length m, weight kg)] of the reinforcing bars, small to large, and the total row last —
    the same cutting list the BOQ and the cutting sheet use."""
    from core import wanic_building as B
    from core import wanic_cutting as CUT
    E = B.elements(data)
    acc = {}
    for it in CUT.items(E):
        size, L, n = it.size, float(it.length), int(it.count)
        a = acc.setdefault(size, [0.0, 0.0])
        a[0] += L * n
        a[1] += L * n * CUT.kg_m(size)
    rows = [(s, round(v[0], 1), round(v[1], 1)) for s, v in sorted(acc.items(), key=lambda kv: (kv[0][:2] != "RB",
                                                                                                 _dia(kv[0])))]
    rows.append(("รวม", round(sum(r[1] for r in rows), 1), round(sum(r[2] for r in rows), 1)))
    return rows


def text_report(data, res=None) -> str:
    """The whole summary as plain lines (the panel's copy button, and the tests)."""
    from core import wanic_calc as C
    res = res if res is not None else C.analyse(data)
    lines = ["สรุปผลคำนวณโครงสร้าง (อัตราส่วนการใช้งาน = แรงที่เกิด / กำลังที่รับได้ · ≤ 1.00 ผ่าน)"]
    for th, n, top, bad, nm in by_group(res):
        lines.append(f"• {th}: {n} รายการ · สูงสุด {top:.2f}" + (f" · ไม่ผ่าน {bad}" if bad else " · ผ่านทั้งหมด")
                     + f" ({nm})")
    lines.append("ชิ้นที่รับแรงมากที่สุด:")
    for r, th, nm in worst(res, 5):
        lines.append(f"  {r:.2f}  {th} — {nm}")
    try:
        rb = rebar_by_size(data)
        lines.append("เหล็กเสริมตามขนาด: " + " · ".join(f"{s} {kg:,.0f} กก." for s, _L, kg in rb))
    except Exception:                                   # noqa: BLE001 - a model with no concrete
        pass
    return "\n".join(lines)
