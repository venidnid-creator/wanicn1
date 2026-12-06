# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ประมาณชิ้นส่วนที่อ่านจากแบบไม่ได้ (owner, 3 Dec: «แบบที่ไม่ได้เขียนขนาดเสา คาน และจำนวนเสาเข็มเป็นตัวเลข
ให้คุณสร้างโดยวิธีประมาณให้ใกล้เคียง … ชิ้นส่วนอื่น ๆ หากอ่านไม่ได้ ให้ประมาณให้ใกล้เคียงมากที่สุด») —
after an import, every member size the drawing did not give is set from the building itself (storeys, spans,
loads) by the usual rules of thumb, so the model is close before «คำนวณโครงสร้างใหม่ทุกรายการ» sizes it for
good. What the drawing gave is never touched. Each estimate is said, with its reason.
"""
from __future__ import annotations

import math


def _up(v, step):
    return math.ceil(v / step - 1e-9) * step


def _spans(E):
    out = {"floor": [], "ground": [], "roof": []}
    for b in E["beams"]:
        L = math.dist(b["p0"], b["p1"])
        out["ground" if b.get("ground") else "roof" if b.get("roof") else "floor"].append(L)
    return out


def column_size(storeys: int, span: float) -> float:
    """Square RC column side: 0.20 for one or two storeys on spans to 4.5 m, larger with height and span."""
    s = 0.20
    if storeys >= 3 or span > 4.5:
        s = 0.25
    if storeys >= 4 or span > 6.0:
        s = 0.30
    if storeys >= 6 or span > 7.5:
        s = 0.40
    return s


def beam_size(span: float, kind: str = "B") -> tuple:
    """(b, h): depth about span/12 (span/14 for a roof beam), 0.05 steps, width 0.20 (0.25 past 0.60 deep)."""
    lo, div = (0.30, 14.0) if kind == "RB" else (0.40, 12.0)
    h = min(0.80, max(lo, _up(span / div, 0.05)))
    return (0.25 if h > 0.60 else 0.20), round(h, 2)


def slab_t(short: float) -> float:
    """Two-way slab: about short span / 35, not under 0.10."""
    return round(max(0.10, _up(short / 35.0, 0.01)), 2)


def footing_t(w: float) -> float:
    return round(max(0.20, _up(w / 5.0, 0.05)), 2)


def estimate_missing(d: dict, found=()) -> list:
    """Set every size the drawing did not give (``found``: the keys :mod:`core.wanic_spec_read` read, plus
    "footing_t_by" / "footing_at" when those came) and return the Thai lines saying what was estimated."""
    from core import wanic_building as B
    found = set(found or ())
    E = B.elements(d)
    if not E["columns"] and not E["footings"]:
        return []
    lib = d.setdefault("library", {})
    full = B.library_of(d)
    s = d.setdefault("settings", {})
    n = int(E["n"] or 1)
    sp = _spans(E)
    span = max(sp["floor"] + sp["ground"] + sp["roof"] or [4.0])
    out = []

    def put(mark, **kw):
        rec = dict(lib.get(mark) or full.get(mark) or {})
        rec.update(kw)
        lib[mark] = rec
    if "col" not in found and "C1" not in found:
        c = column_size(n, span)
        put("C1", b=c, h=c)
        s["col"] = c
        out.append(f"เสา C1 {c:.2f}×{c:.2f} ม. (ประมาณจาก {n} ชั้น ช่วงเสายาวสุด {span:.2f} ม.)")
        if "stump" not in found and "PC1" not in found:
            put("PC1", b=c, h=c)
            s["stump"] = c
            out.append(f"ตอม่อ PC1 {c:.2f}×{c:.2f} ม. (เท่าเสา)")
    for key, mark, kind, spans in (("b", "B1", "B", sp["floor"]), ("gb", "GB1", "GB", sp["ground"]),
                                   ("rb", "RB1", "RB", sp["roof"])):
        if key in found or mark in found or not spans:
            continue
        L = max(spans)
        b_, h_ = beam_size(L, kind)
        put(mark, b=b_, h=h_)
        s[f"{key}_b"], s[f"{key}_h"] = b_, h_
        out.append(f"คาน {mark} {b_ * 100:g}×{h_ * 100:g} ซม. (ประมาณ ลึก ≈ ช่วง/{14 if kind == 'RB' else 12} "
                   f"ช่วงยาวสุด {L:.2f} ม.)")
    if "slab_t" not in found:
        shorts = [min(r.get("w", 0), r.get("d", 0)) for f in d.get("floors") or [] for r in f.get("rooms") or []]
        short = max([v for v in shorts if v > 0] or [3.0])
        t = slab_t(short)
        s["slab_t"] = t
        for m, v in full.items():
            if v.get("kind") == "slab":
                put(m, t=t)
        out.append(f"พื้นหนา {t:.2f} ม. (ประมาณ ≈ ช่วงสั้น/35 ห้องใหญ่สุด {short:.2f} ม.)")
    # footings: the thickness of each size the sections did not give, and the piles each one needs
    marks = sorted(m for m, v in B.library_of(d).items() if v.get("kind") == "footing")
    if "footing_t" not in found and "footing_t_by" not in found:
        for m in marks:
            w = float(B.library_of(d)[m].get("w") or 1.0)
            put(m, t=footing_t(w))
        out.append("ฐานรากหนา " + ", ".join(f"{m} {B.library_of(d)[m]['t']:.2f}" for m in marks)
                   + " ม. (ประมาณ ≈ ด้านกว้าง/5 ไม่น้อยกว่า 0.20)")
    if B.foundation_mode(d) == "pile" and "piles" not in found:
        out += _piles(d, marks)
    return out


def _piles(d, marks) -> list:
    """The piles of each footing mark from the loads on its columns (the calculation's own column loads,
    the cap's weight in) and the pile's safe load."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_pile as PL
    try:
        res = C.analyse(d)
    except Exception:                                    # noqa: BLE001 - no loads: two piles each
        res = None
    lib = B.library_of(d)
    out = []
    if res is None:
        return out
    b_ = res["basis"]
    D_, _L = C.factors(b_)
    loads = dict(res["columns"])
    conc = b_["concrete"]
    E = B.elements(d)
    need = {}
    for f in E["footings"]:
        if f.get("nodes"):
            continue
        m = B.node_mark(d, lib, f["x"], f["y"], "F")
        spec = lib.get(m) or {}
        P = loads.get((round(f["x"], 3), round(f["y"], 3)), 0.0) / D_
        P += float(spec.get("w") or 1.0) * float(spec.get("l") or spec.get("w") or 1.0) \
            * float(spec.get("t") or 0.3) * conc
        qa = PL.cap_of(spec, d, b_) * 1000.0
        if qa <= 0:
            continue
        need[m] = max(need.get(m, 1), max(1, math.ceil(P / qa - 1e-9)))
    if not need:
        return out
    L = d.setdefault("library", {})
    for m, k in sorted(need.items()):
        rec = dict(L.get(m) or lib.get(m) or {})
        rec["piles"] = int(min(k, 9))
        L[m] = rec
    out.append("เสาเข็มต่อฐาน " + ", ".join(f"{m} {k} ต้น" for m, k in sorted(need.items()))
               + " (ประมาณจากน้ำหนักลงเสาแต่ละต้น ÷ น้ำหนักปลอดภัยต่อต้น)")
    return out
