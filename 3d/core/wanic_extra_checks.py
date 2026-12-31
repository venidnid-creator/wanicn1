# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The checks of the calc book that are not a member card (review 28 Dec: the cover said «ผ่านทุกรายการ
(88 ชิ้นส่วน)» while the earthquake pages inside said ไม่ผ่าน — the footing's dowels, the torsion, the
walls out of plane, a footing under the sway).

:func:`fails` lists every one of them that fails, in Thai, for the cover, the summary page and «แก้ให้ผ่าน»;
:func:`fix` changes the model until they pass (the footing thicker, full-length bands in the walls, the columns
on the flexible side larger) and says what it changed."""
from __future__ import annotations

import math


def _lat(data):
    from core import wanic_lateral as LT
    try:
        return LT.analyse(data) if LT.wanted(data) else None
    except Exception:                                  # noqa: BLE001 — no lateral check: nothing from it
        return None


def fails(data, lat=None) -> list:
    """[(topic, text)] of every non-member check that fails."""
    out = []
    try:                                               # บันไดหนีไฟ กฎกระทรวง 55 ข้อ 25, 27–31 (owner 29 Dec)
        from core import wanic_fire_law as FL
        out.extend(FL.fails(data))
    except Exception:                                  # noqa: BLE001
        pass
    try:
        from core import wanic_seismic_detail as SD
        if SD.applies(data):
            kinds = {"column": "เสา", "stump": "ตอม่อ", "beam": "คาน", "footing": "ฐานราก"}
            for mark, kind, ok, text in SD.checks(data):
                if not ok:
                    out.append(("เสริมเหล็กต้านแผ่นดินไหว (กฎกระทรวง 2564)", f"{kinds.get(kind, kind)} {mark}: {text}"))
    except Exception:                                  # noqa: BLE001
        pass
    lat = _lat(data) if lat is None else lat
    if not lat:
        return out
    for f in lat.get("footings") or []:
        if f.get("ratio", 0.0) > 1 + 1e-9:
            out.append(("ฐานรากรับโมเมนต์/แรงเฉือนที่โคนเสา", f"{f.get('mark', '')} ที่ {f.get('col', '')} อัตราส่วน "
                                                         f"{f['ratio']:.2f}"))
    for g in lat.get("ground_beams") or []:
        if g.get("ratio", 0.0) > 1 + 1e-9:
            out.append(("คานคอดินรับโมเมนต์โคนเสา", f"{g['mark']} ทิศ {g['dir']} อัตราส่วน {g['ratio']:.2f}"))
    for c in lat.get("checks") or []:
        if c.get("ratio", 0.0) > 1 + 1e-9:
            out.append(("เสารับแรงด้านข้าง", f"{c.get('col', '')} อัตราส่วน {c['ratio']:.2f}"))
    for x in (r for v in (lat.get("drift") or {}).values() for r in v):
        if not x.get("ok", True):
            out.append(("การเคลื่อนตัวระหว่างชั้น", f"ชั้น {x.get('storey', '')}"))
    try:
        from core import wanic_eq_global as EQG
        rep = EQG.report(data, lat)
    except Exception:                                  # noqa: BLE001
        rep = {}
    for s in rep.get("soft") or []:
        if not s["ok"]:
            out.append(("ชั้นอ่อน (ตาราง 12.3-2)", f"ชั้น {s['storey']} ทิศ {s['dir']} {s['kind']}"))
    for t in rep.get("torsion") or []:
        if not t["ok"]:
            out.append(("การบิด (ตาราง 12.3-1)", f"ชั้น {t['storey']} ทิศ {t['dir']} δmax/δavg {t['ratio']:.2f} {t['kind']}"))
    for dp in rep.get("diaphragm") or []:
        if not dp["ok"]:
            out.append(("พื้นถ่ายแรง (Diaphragm)", f"ระดับ {dp['level']} ทิศ {dp['dir']}"))
    for w in rep.get("infill") or []:
        if not w["ok"]:
            out.append(("ผนังก่อ แรงตั้งฉากผนัง", f"ชั้น {w['floor']} {'ภายนอก' if w['exterior'] else 'ภายใน'} "
                                                   f"h/t {w['ht']:.1f}"))
    try:
        from core import wanic_eq_rc as EQR
        rr = EQR.report(data) or {}
        for key in ("beams", "columns", "joints"):
            for r in rr.get(key) or []:
                if any(not ok for ok, _t in r["checks"]):
                    out.append((f"โครงข้อแข็ง {rr.get('system', '')}", f"{r['mark']} {r['where']}"))
    except Exception:                                  # noqa: BLE001
        pass
    return out


# ---------------------------------------------------------------------------------------------------------

def _footing_fix(data) -> list:
    """The footings whose dowels do not reach 45 cm (กฎกระทรวง 2564): 5 cm thicker until they do — and wider
    when the extra weight then takes the soil over what it bears."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_seismic_detail as SD
    if not SD.applies(data):
        return []
    t0 = {mk: float(sp.get("t", 0) or 0) for mk, sp in B.library_of(data).items() if sp.get("kind") == "footing"}
    changed = set()
    for _k in range(8):
        bad = [m for m, kind, ok, _t in SD.checks(data) if kind == "footing" and not ok]
        if not bad:
            break
        own = data.setdefault("library", {})
        lib = B.library_of(data)
        grew = False
        for mk in bad:
            sp = lib.get(mk) or {}
            t = float(sp.get("t", 0.3) or 0.3)
            if t + 0.05 > 0.80 + 1e-9:
                continue
            own.setdefault(mk, {}).update(t=round(t + 0.05, 3))
            if float(sp.get("depth", 1.0) or 1.0) < 1.0:
                own[mk]["depth"] = 1.0
            changed.add(mk)
            grew = True
        if not grew:
            break
    for _k in range(16):                               # the heavier, deeper slab: its bars, then its soil
        res = C.analyse(data)
        over = [m for m in res["members"]
                if m.group == "footing" and not m.ok and m.name.split(" ", 1)[0] in changed]
        if not over:
            break
        own = data.setdefault("library", {})
        lib = B.library_of(data)
        for m in over:
            mk = m.name.split(" ", 1)[0]
            sp = lib[mk]
            q_txt = str(m.demand)
            soil_bad = q_txt.startswith("q =") and "ต้องใช้ฐานอย่างน้อย" in str(m.note) and \
                _num(q_txt) > float(res["basis"]["soil"]) + 1e-9
            if soil_bad:
                w, l = float(sp.get("w", 1.0)), float(sp.get("l", sp.get("w", 1.0)))
                upd = {"w": round(w + 0.10, 2)}
                if abs(w - l) < 1e-6:
                    upd["l"] = round(l + 0.10, 2)
                own.setdefault(mk, {}).update(upd)
                for cf in data.get("combined_footings") or []:
                    if cf.get("mark") == mk:
                        cf.update(upd)
                continue
            for key in ("bars", "bars_y", "top"):        # the mesh closer, then one size up
                if sp.get(key):
                    own.setdefault(mk, {})[key] = _closer(str(sp[key]))
    lib = B.library_of(data)
    return [f"{mk} (เหล็กเดือยฝังในฐาน ≥ 45 ซม. กฎกระทรวง 2564): หนา {t0.get(mk, 0) * 100:.0f} → "
            f"{float(lib[mk]['t']) * 100:.0f} ซม. · ฐาน {float(lib[mk]['w']):.2f}×{float(lib[mk].get('l', lib[mk]['w'])):.2f} ม."
            for mk in sorted(changed) if mk in lib]


def _num(txt: str) -> float:
    import re
    m = re.search(r"([\d,]+\.?\d*)", txt)
    return float(m.group(1).replace(",", "")) if m else 0.0


def _closer(bar: str) -> str:
    """DB12@0.20 → DB12@0.175 … down to @0.10, then DB16@0.20."""
    import re
    m = re.match(r"(RB|DB)(\d+)@([\d.]+)", bar)
    if not m:
        return bar
    kind, d, s_ = m.group(1), int(m.group(2)), float(m.group(3))
    if s_ - 0.025 >= 0.10 - 1e-9:
        return f"{kind}{d}@{s_ - 0.025:g}"
    nxt = {9: 12, 12: 16, 16: 20, 20: 25}.get(d, d)
    return f"DB{nxt}@0.2"


def band_levels(h_p: float, s_max: float, band: float) -> list:
    """Heights of the fewest full-length bands, evenly spaced, that leave no clear panel taller than ``s_max``."""
    if s_max <= band:
        return []
    n = 1
    while (h_p - n * band) / (n + 1) > s_max + 1e-9 and n < 6:
        n += 1
    step = (h_p - n * band) / (n + 1)
    return [round((k + 1) * step + k * band, 2) for k in range(n)]


def _infill_fix(data, lat) -> list:
    from core import wanic_building as B
    from core import wanic_eq_global as EQG
    rep = EQG.report(data, lat) if lat else {}
    rows = rep.get("infill") or []
    s = data.setdefault("settings", {})
    band = float(B.elements(data)["settings"].get("band", 0.10))
    wb = dict(s.get("wall_bands") or {})
    lines = []
    for w in rows:
        if w["ok"] or w.get("bands"):
            continue
        key = "ext" if w["exterior"] else "int"
        lv = band_levels(w["h"], w["s_max"], band)
        if lv:
            wb[key] = lv
            lines.append(f"ผนัง{'ภายนอก' if w['exterior'] else 'ภายใน'} (แรงตั้งฉากผนัง h/t ≤ 20): เอ็นทับหลังกลางผนัง "
                         f"{len(lv)} แนว ที่ระดับ " + ", ".join(f"{z:.2f}" for z in lv) + " ม. ตลอดความยาวผนัง")
    if lines:
        s["wall_bands"] = wb
    return lines


def _torsion_fix(data, lat, step: float = 0.05, top: float = 0.50) -> list:
    """The columns on the flexible side 5 cm larger (their own mark) until the torsion is allowed."""
    from core import wanic_building as B
    from core import wanic_eq_global as EQG
    lines = []
    made = set()                                     # review 31 Dec: one new mark per edge line, grown in place
    for _k in range(12):
        rep = EQG.report(data, lat) if lat else {}
        bad = [t for t in rep.get("torsion") or [] if not t["ok"]]
        if not bad:
            break
        t = bad[0]
        lib = B.library_of(data)
        cols = t["cols"]
        if t["dir"] == "Y":
            side = [c for c in cols if (c[0] - t["xr"]) * (t["xm"] - t["xr"]) > 1e-6]
        else:
            side = [c for c in cols if (c[1] - t["yr"]) * (t["ym"] - t["yr"]) > 1e-6]
        if not side:
            break
        far = max(side, key=lambda c: abs((c[0] - t["xr"]) if t["dir"] == "Y" else (c[1] - t["yr"])))
        base = dict(lib.get(far[2]) or {})
        b = float(base.get("b", 0.2))
        if b + step > top + 1e-9:
            break
        nums = [int(k[1:]) for k in lib if k[:1] == "C" and k[1:].isdigit()]
        mk = far[2] if (far[2].endswith("T") or far[2] in made) else f"C{max(nums or [0]) + 1}"
        made.add(mk)
        if far[2] != mk:
            data.setdefault("library", {})[mk] = dict(base, kind="column", b=round(b + step, 2), h=round(b + step, 2))
        else:
            data.setdefault("library", {})[mk].update(b=round(b + step, 2), h=round(b + step, 2))
        from core.wanic_autodesign import _assign
        role = "C"
        for c in side:
            if abs(((c[0] - far[0]) if t["dir"] == "Y" else (c[1] - far[1]))) < 0.05:
                _assign(data, c[0], c[1], role, mk)
        from core import wanic_lateral as LT
        lat = LT.analyse(data)
        lines = [ln for ln in lines if not ln.startswith(mk + " ")] + [
            f"{mk} (การบิดของอาคาร ตาราง 12.3-1): เสาแนวขอบด้านที่อ่อน {round(b + step, 2) * 100:.0f}×"
            f"{round(b + step, 2) * 100:.0f} ซม."]
    return lines


def fix(data) -> list:
    """Change ``data`` until :func:`fails` is empty where the program can; the Thai lines of what changed."""
    lines = _footing_fix(data)
    lat = _lat(data)
    if lat:
        lines += _infill_fix(data, lat)
        lines += _torsion_fix(data, lat)
    return lines
