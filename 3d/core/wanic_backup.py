# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบ็กอัพชีต (Back-up sheet) of the building take-off — owner, 26 Dec: «ไว้ตรวจสอบความถูกต้อง ตั้งแต่เสาเข็ม
ถึง หลังคา».

Every member the BOQ measured, in the order it is built (piles → footings → stumps → ground beams → columns
→ beams → slabs → stairs … → roof): where it is on the grid, its sizes and the arithmetic, the quantity. Each
part ends with its sum and the BOQ line it must equal (net, before the allowance), marked ✔ when they agree.
The rows come from ``wanic_quantities.compute`` itself (``result["backup"]``), booked as each line is; lines
the take-off measures as a whole (walls, finishes, roof sheets …) are listed with the way they were measured.

Pure data: no Qt.
"""
from __future__ import annotations

#: (section key, Thai title) in building order
SECTIONS = (
    ("pile", "1. เสาเข็ม"),
    ("dig", "2. งานขุดดินฐานราก"),
    ("sand", "3. ทรายรองก้นหลุม"),
    ("lean", "4. คอนกรีตหยาบรองก้นหลุม"),
    ("footing", "5. คอนกรีตฐานราก"),
    ("footing_form", "6. ไม้แบบฐานราก"),
    ("stump", "7. เสาตอม่อ"),
    ("ground_beam", "8. คานคอดิน"),
    ("column", "9. เสา"),
    ("beam", "10. คานชั้นบน"),
    ("roof_beam", "11. คานหลังคา"),
    ("slab", "12. พื้น"),
)
#: what is left, by the BOQ's หมวด, measured line by line
REST_TITLE = "13. รายการอื่นตามหมวดงาน (ถอดทั้งรายการ)"
TOL = 0.011                    # the BOQ keeps 2 decimals: a sum within a hundredth agrees


def _lines_for(lines, name):
    """The BOQ lines a backup part adds up to: the exact description, or (a pile line) its start."""
    exact = [ln for ln in lines if ln["desc"] == name or ln["desc"].endswith(" " + name)]
    if exact:
        return exact
    return [ln for ln in lines if ln["desc"].startswith(name)]


def build(result) -> list:
    """``[{"title", "rows": [...], "checks": [...]}]`` — one part per section that has members, then the
    rest of the bill. A row: ``{"no", "item", "where", "how", "qty", "unit"}``; a check: ``{"line", "sum",
    "boq", "waste", "qty", "unit", "ok"}``."""
    lines = list((result or {}).get("lines") or [])
    rows = list((result or {}).get("backup") or [])
    used: set = set()
    parts = []
    for key, title in SECTIONS:
        mine = [r for r in rows if r["sec"] == key]
        if not mine:
            continue
        out_rows = [{"no": i, "item": r["item"], "where": r["where"], "how": r["how"],
                     "qty": round(r["qty"], 3), "unit": r["unit"]} for i, r in enumerate(mine, 1)]
        checks = []
        for name in dict.fromkeys(r["line"] for r in mine):
            tot = sum(r["qty"] for r in mine if r["line"] == name)
            unit = next(r["unit"] for r in mine if r["line"] == name)
            hit = [ln for ln in _lines_for(lines, name) if ln["unit"] == unit]
            used.update(id(ln) for ln in hit)
            boq = sum(float(ln["net"]) for ln in hit)
            checks.append({"line": " + ".join(ln["desc"] for ln in hit) or name, "sum": round(tot, 3),
                           "boq": round(boq, 3), "waste": hit[0]["waste"] if len(hit) == 1 else None,
                           "qty": round(sum(float(ln["qty"]) for ln in hit), 2), "unit": unit,
                           "ok": bool(hit) and abs(tot - boq) <= TOL + 1e-9 * max(abs(boq), 1)})
        parts.append({"title": title, "rows": out_rows, "checks": checks, "sec": key,
                      "dims": mine[0].get("dims") or {}, "mark": mine[0]["item"]})
    groups = (result or {}).get("groups") or []
    rest = []
    for _k, th, rws in groups:
        for ln in rws:
            if id(ln) in used:
                continue
            rest.append({"no": len(rest) + 1, "item": ln["desc"], "where": th, "how": ln.get("basis") or "",
                         "qty": round(float(ln["net"]), 3), "unit": ln["unit"],
                         "waste": ln["waste"], "total": ln["qty"]})
    if rest:
        parts.append({"title": REST_TITLE, "rows": rest, "checks": []})
    return parts


def summary(parts) -> tuple[int, int]:
    """(checks that agree, checks)."""
    cks = [c for p in parts for c in p["checks"]]
    return sum(1 for c in cks if c["ok"]), len(cks)
