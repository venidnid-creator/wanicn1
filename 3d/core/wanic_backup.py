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
    ("fill", "6.1 งานถมดินคืน (ใช้ดินที่ขุด)"),
    ("stump", "7. เสาตอม่อ"),
    ("ground_beam", "8. คานคอดิน"),
    ("column", "9. เสา"),
    ("beam", "10. คานชั้นบน"),
    ("roof_beam", "11. คานหลังคา"),
    ("slab", "12. พื้น"),
    ("plastic", "12.1 แผ่นพลาสติกรองใต้พื้นวางบนดิน"),
    ("stair", "13. บันได"),
    ("wall", "14. งานก่อผนัง"),
    ("lintel", "14.1 เอ็นทับหลัง ค.ส.ล. (แยกขนาด)"),
    ("wall_tile", "15. วัสดุกรุผนัง (บุกระเบื้อง)"),
    ("wallpaper", "15.1 วอลเปเปอร์ (รายห้อง)"),
    ("opening", "16. ประตู-หน้าต่าง"),
    ("sanitary", "16.1 สุขภัณฑ์ (รายห้อง)"),
    ("floor", "17. ผิวพื้น"),
    ("ceiling", "18. ฝ้าเพดาน"),
    ("trim", "18.1 บัวเชิงผนัง + บัวฝ้าเพดาน (รายห้อง)"),
    ("roof_steel", "19. โครงหลังคาเหล็ก"),
    ("roof", "20. ผืนหลังคา (มุงหลังคา)"),
)
#: what is left, by the BOQ's หมวด, measured line by line
REST_TITLE = "21. รายการอื่นตามหมวดงาน (ถอดทั้งรายการ)"
#: the bars of a part as the BOQ books them (``result["rebar_by"]``: member kind → size → metres)
REBAR_KIND = {"footing": ("footing",), "stump": ("stump",), "column": ("column",),
              "ground_beam": ("ground_beam",), "beam": ("beam",), "roof_beam": ("beam",), "slab": ("slab",),
              "stair": ("stair",)}
#: the BOQ groups whose lines are the material roll-up of a part (owner 26 Dec: «ตารางสรุปผลรวม»)
ROLLUP_GROUP = {"wall": "wall", "stair": "stair", "opening": "opening", "roof": "roof"}
TOL = 0.011                    # the BOQ keeps 2 decimals: a sum within a hundredth agrees


def _lines_for(lines, name):
    """The BOQ lines a backup part adds up to: the exact description, or (a pile line) its start."""
    exact = [ln for ln in lines if ln["desc"] == name or ln["desc"].endswith(" " + name)]
    if exact:
        return exact
    return [ln for ln in lines if ln["desc"].startswith(name)]


def _kgm(size: str) -> float:
    from core import wanic_std2569 as S
    import re
    m = re.match(r"([A-Za-z]+)(\d+)", str(size))
    return S.kg_per_m(m.group(1), int(m.group(2))) if m else 0.0


def bars_of(rows) -> dict:
    """``{size: metres}`` of the members ``rows``."""
    out: dict = {}
    for r in rows:
        for b in r.get("bars") or []:
            out[b["size"]] = out.get(b["size"], 0.0) + b["n"] * b["len"]
    return out


def rebar_table(metres: dict) -> list:
    """``[(size, metres, kg, 10 m bars)]`` by size (the stock length of a bar: 10 m)."""
    import math
    return [(sz, round(m, 2), round(m * _kgm(sz), 2), math.ceil(m / 10.0 - 1e-9))
            for sz, m in sorted(metres.items(), key=lambda kv: (kv[0][:2], int("".join(c for c in kv[0] if
                                                                                c.isdigit()) or 0)))]


def _f(v, nd=3) -> str:
    return f"{float(v):.{nd}f}"


def card_lines(sec: str, r: dict, count: int) -> list:
    """The arithmetic of one member of a type, step by step (the card beside its picture)."""
    d = r.get("dims") or {}
    out = []
    if sec == "fill":
        if d.get("stump"):
            return ["หักปริมาตรเสาตอม่อส่วนที่อยู่ใต้ระดับดิน (กว้าง × ยาว × ความสูงใต้ดิน)"]
        w, l, t = d.get("w", 0), d.get("l", 0), d.get("t", 0)
        return [f"ดินขุดของหลุม {d.get('dug', 0):.3f} ลบ.ม." + (f" (ตามบัญชี รวมเผื่อ {(d.get('ratio', 1) - 1) * 100:.0f}%)"
                                                            if d.get("ratio", 1) > 1 else ""),
                f"− คอนกรีตฐานราก {w:g} × {l:g} × {t:g} = {w * l * t:.3f} ลบ.ม.",
                f"= ดินถมคืน {d.get('dug', 0) - w * l * t:.3f} ลบ.ม./ฐาน · แล้วหักเสาตอม่อใต้ดินทุกต้น (แถวด้านล่าง)"]
    if sec in ("footing", "footing_form", "dig", "sand", "lean", "pile"):
        w, l, t = d.get("w", 0), d.get("l", 0), d.get("t", 0)
        A, P = w * l, 2 * (w + l)
        out += [f"ขนาด กว้าง {w:g} × ยาว {l:g} × หนา {t:g} ม. · จำนวน {count} ฐาน",
                f"พื้นที่แปลน = {w:g} × {l:g} = {_f(A, 4)} ตร.ม. · เส้นรอบรูป = 2 × ({w:g} + {l:g}) = {_f(P)} ม.",
                f"คอนกรีต/ฐาน = {_f(A, 4)} × {t:g} = {_f(A * t, 4)} ลบ.ม. · ไม้แบบ/ฐาน = {_f(P)} × {t:g} = "
                f"{_f(P * t)} ตร.ม.",
                f"ทรายรองก้นหลุม/ฐาน = {_f(A, 4)} × {d.get('sand', 0):g} = {_f(A * d.get('sand', 0), 4)} ลบ.ม. · "
                f"คอนกรีตหยาบ/ฐาน = {_f(A, 4)} × {d.get('lean', 0):g} = {_f(A * d.get('lean', 0), 4)} ลบ.ม.",
                f"ขุดดินลึก {d.get('depth', 0):g} ม."]
        if d.get("piles"):
            out.append(f"เสาเข็ม {d['piles']} ต้น/ฐาน × {count} ฐาน = {d['piles'] * count} ต้น · ยาว "
                       f"{d.get('pile_len', 0):g} ม./ต้น")
            if d.get("pile_check"):
                out.append(d["pile_check"])
    elif sec in ("stump", "column"):
        b, h, H = d.get("b", 0), d.get("h", 0), d.get("H", 0)
        out += [f"หน้าตัด {b:g} × {h:g} ม. · สูง {H:.2f} ม. · จำนวน {count} ต้น",
                f"คอนกรีต/ต้น = {b:g} × {h:g} × {H:.2f} = {_f(b * h * H, 4)} ลบ.ม.",
                f"ไม้แบบ 4 ด้าน/ต้น = 2 × ({b:g} + {h:g}) × ความสูงใต้ท้องคาน (ไม่นับช่วงที่คานคร่อม)"]
    elif sec in ("ground_beam", "beam", "roof_beam"):
        b, h = d.get("b", 0), d.get("h", 0)
        out += [f"หน้าตัด กว้าง {b:g} × ลึก {h:g} ม. · จำนวน {count} ช่วง",
                f"ตัวอย่างช่วงแรก: ศูนย์–ศูนย์ {d.get('L', 0):.2f} − ครึ่งเสาสองข้าง = ยาวสุทธิ {d.get('clear', 0):.2f} ม.",
                f"คอนกรีต/ช่วง = {b:g} × {h:g} × {d.get('clear', 0):.2f} = {_f(b * h * d.get('clear', 0), 4)} ลบ.ม.",
                (f"ไม้แบบ/ช่วง (ข้าง 2 ด้าน) = 2 × {h:g} × {d.get('clear', 0):.2f} = {_f(2 * h * d.get('clear', 0), 2)} ตร.ม."
                 if sec == "ground_beam" else
                 f"ไม้แบบ/ช่วง (ข้าง 2 ด้าน + ท้องคาน, หักส่วนที่พื้นทับ) ≈ ({b:g} + 2 × {h:g}) × {d.get('clear', 0):.2f}")]
    elif sec == "slab":
        w, dd, bw, t = d.get("w", 0), d.get("d", 0), d.get("bw", 0), d.get("t", 0)
        out += [f"ห้อง {w:g} × {dd:g} ม. · หักครึ่งคานรอบห้อง (คานกว้าง {bw:g}) · หนา {t:g} ม. · {count} แผ่น",
                f"พื้นที่สุทธิ = ({w:g} − {bw:g}) × ({dd:g} − {bw:g}) = {_f(d.get('area', 0))} ตร.ม.",
                f"คอนกรีต = {_f(d.get('area', 0))} × {t:g} = {_f(d.get('area', 0) * t, 4)} ลบ.ม.",
                f"ไม้แบบท้องพื้น = {_f(d.get('area', 0), 2)} ตร.ม. (พื้นชั้นบน) · ขอบพื้นอยู่ในไม้แบบคาน",
                f"จำนวนเหล็กแต่ละแนว = (ด้านตั้งฉาก ÷ ระยะเรียง) + 1 · ยาวต่อเส้น = ด้านที่วางตาม"]
    elif sec == "wall":
        if d.get("gross") is not None:
            ops = d.get("ops") or []
            oa = sum(w_ * h_ for w_, h_, _s in ops)
            out += [f"ผนังยาว (ศูนย์–ศูนย์เสา) {d.get('L', 0):.2f} − เสา {d.get('col', 0):g} = "
                    f"{d.get('L', 0) - d.get('col', 0):.2f} ม. · สูง {d.get('H', 0):.2f} − คาน {d.get('beam', 0):g} = "
                    f"{d.get('H', 0) - d.get('beam', 0):.2f} ม.",
                    f"พื้นที่เต็มผนัง = {_f(d['gross'], 2)} ตร.ม. − ช่องเปิด {len(ops)} ช่อง {_f(oa, 2)} ตร.ม."
                    + (f" ({', '.join(d.get('names') or [])})" if ops else ""),
                    f"− เสาเอ็น/ทับหลังกว้าง {d.get('band', 0) * 100:.0f} ซม. รอบช่องเปิด = พื้นที่ก่อสุทธิ "
                    f"{_f(d.get('net', 0), 2)} ตร.ม."]
    elif sec == "stair" and d.get("n"):
        out += [f"ลูกตั้ง {d['n']} ขั้น × สูง {d['R']:.3f} ม. × กว้าง {d['w']:g} ม. = {_f(d['riser_a'], 2)} ตร.ม.",
                f"ลูกนอน {d['n'] - 1} ขั้น × ลึก {d['T']:.3f} ม. × กว้าง {d['w']:g} ม. = {_f(d['tread_a'], 2)} ตร.ม.",
                f"ยาวราบ {d['L']:.2f} ม. · สูง {d['H']:.2f} ม. · ท้องบันไดหนา {d['t']:g} ม.",
                f"ยาวแนวเฉียง = √({d['L']:.2f}² + {d['H']:.2f}²) = {(d['L'] ** 2 + d['H'] ** 2) ** 0.5:.2f} ม. · "
                f"ไม้แบบท้องบันได = {d['w']:g} × {(d['L'] ** 2 + d['H'] ** 2) ** 0.5:.2f} = "
                f"{d['w'] * (d['L'] ** 2 + d['H'] ** 2) ** 0.5:.2f} ตร.ม. + ข้าง 2 ด้าน + ลูกตั้ง"]
    elif sec == "wall_tile" and d.get("per"):
        out += [f"ห้องสุทธิ (ผิวฉาบถึงผิวฉาบ) {d['w']:.2f} × {d['d']:.2f} ม. → รอบห้อง 2 × ({d['w']:.2f} + {d['d']:.2f}) = "
                f"{d['per']:.2f} ม.",
                f"พื้นที่ผนังรวม = {d['per']:.2f} × สูงบุ {d['th']:.2f} = {d['gross']:.2f} ตร.ม.",
                f"หักช่องเปิด {d['gross'] - d['net']:.2f} ตร.ม. → พื้นที่กรุสุทธิ {d['net']:.2f} ตร.ม."]
    elif sec in ("floor", "ceiling") and d.get("w") is not None:
        out += [f"ห้องสุทธิ (ผิวฉาบถึงผิวฉาบ) กว้าง {d['w']:.2f} × ยาว {d['d']:.2f} = {d['w'] * d['d']:.2f} ตร.ม."
                + (f" − ช่องบันได {d['hole']:.2f}" if d.get("hole") else "") + f" = {d['area']:.2f} ตร.ม."]
        if sec == "ceiling":
            out.append(f"ฉากริมผนัง (เส้นรอบห้อง) = 2 × ({d['w']:.2f} + {d['d']:.2f}) = {2 * (d['w'] + d['d']):.2f} ม.")
    elif sec == "opening" and d.get("w"):
        out += [f"{d['name']} · {count} ชุด",
                f"พื้นที่ต่อชุด = {d['w']:.2f} × {d['h']:.2f} = {d['w'] * d['h']:.2f} ตร.ม. · รวม {count} ชุด = "
                f"{d['w'] * d['h'] * count:.2f} ตร.ม. (หักออกจากพื้นที่ก่อผนัง)",
                f"ขอบรอบช่องต่อชุด = 2 × ({d['w']:.2f} + {d['h']:.2f}) = {2 * (d['w'] + d['h']):.2f} ม. · รวม "
                f"{2 * (d['w'] + d['h']) * count:.2f} ม."]
    elif sec == "roof" and d.get("flat") is not None:
        out += [f"พื้นที่ราบ (มองจากบน) {_f(d['flat'], 2)} ตร.ม. · ความชัน {d['deg']:.1f}°",
                f"พื้นที่ลาดจริง = {_f(d['flat'], 2)} ÷ cos {d['deg']:.1f}° = {_f(d['slope'], 2)} ตร.ม."]
    elif sec == "roof_steel" and d.get("kgm"):
        out += [f"ยาวรวมตามแบบ {d['length']:.2f} ม. → {d['pieces']} ท่อน × 6 ม. × {d['kgm']:.2f} กก./ม. = "
                f"{d['pieces'] * 6 * d['kgm']:.2f} กก. = {d['pieces'] * 6 * d['kgm'] / 1000:.3f} ตัน"]
        if d.get("per"):
            out.append(f"ทาสีกันสนิม = เส้นรอบรูป {d['per']:.3f} ตร.ม./ม. × {d['pieces']} ท่อน × 6 ม. = "
                       f"{d['per'] * d['pieces'] * 6:.2f} ตร.ม. (หน้าตัดเปิด ทาทั้งผิวนอกและผิวใน)")
    for b in r.get("bars") or []:
        out.append(f"{b['label']} {b['size']} × {b['n']} เส้น × ยาว {b['len']:.2f} ม. = {b['n'] * b['len']:.2f} ม. "
                   f"= {b['n'] * b['len'] * _kgm(b['size']):.2f} กก.")
    return out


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
                     "qty": round(r["qty"], 3), "unit": r["unit"],
                     "kg": round(sum(b["n"] * b["len"] * _kgm(b["size"]) for b in r.get("bars") or []), 2)
                     if r.get("bars") else None} for i, r in enumerate(mine, 1)]
        # a card a member type: its picture and arithmetic (the first member of the type as the example)
        cards = []
        for mark in dict.fromkeys(r["item"] for r in mine):
            same = [r for r in mine if r["item"] == mark]
            cards.append({"mark": mark, "count": len(same), "dims": same[0].get("dims") or {},
                          "lines": card_lines(key, same[0], len(same)), "row": same[0]})
        checks = []
        for name in dict.fromkeys(r["line"] for r in mine):
            tot = sum(r["qty"] for r in mine if r["line"] == name)
            unit = next(r["unit"] for r in mine if r["line"] == name)
            hit = [ln for ln in _lines_for(lines, name) if ln["unit"] == unit]
            used.update(id(ln) for ln in hit)
            boq = sum(float(ln["net"]) for ln in hit)
            checks.append({"line": " + ".join(ln["desc"] for ln in hit) or name, "descs": [ln["desc"] for ln in hit],
                           "sum": round(tot, 3),
                           "boq": round(boq, 3), "waste": hit[0]["waste"] if len(hit) == 1 else None,
                           "qty": round(sum(float(ln["qty"]) for ln in hit), 2), "unit": unit,
                           "ok": bool(hit) and abs(tot - boq) <= TOL + 1e-9 * max(abs(boq), 1)})
        # the bars of the part against the BOQ's own (member kind, by size)
        rebar = rebar_table(bars_of(mine))
        if key in REBAR_KIND and rebar:
            boq_m: dict = {}
            for k_ in REBAR_KIND[key]:
                for sz, m in ((result or {}).get("rebar_by") or {}).get(k_, {}).items():
                    boq_m[sz] = boq_m.get(sz, 0.0) + m
            if key in ("beam", "roof_beam"):        # both on «beam»: checked once, on the two together
                both = bars_of([r for r in rows if r["sec"] in ("beam", "roof_beam")])
            else:
                both = bars_of(mine)
            if key != "beam" or not any(r["sec"] == "roof_beam" for r in rows):
                for sz in sorted(set(both) | set(boq_m)):
                    a_, b_ = both.get(sz, 0.0), boq_m.get(sz, 0.0)
                    checks.append({"line": f"เหล็กเสริม {sz} ({'คานชั้นบน + คานหลังคา' if key == 'roof_beam' else title})",
                                   "sum": round(a_, 2), "boq": round(b_, 2), "waste": None, "qty": round(b_, 2),
                                   "unit": "ม.", "ok": abs(a_ - b_) <= 0.05 + 1e-6 * b_})
        roll = []
        if key in ROLLUP_GROUP:
            roll = [(ln["desc"], ln["qty"], ln["unit"]) for ln in lines if ln.get("group") == ROLLUP_GROUP[key]]
        parts.append({"title": title, "rows": out_rows, "checks": checks, "sec": key, "cards": cards,
                      "rebar": rebar, "rollup": roll,
                      "totals": {u: round(sum(r["qty"] for r in mine if r["unit"] == u), 3)
                                 for u in dict.fromkeys(r["unit"] for r in mine)},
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
    return renumber(parts)


def renumber(parts) -> list:
    """The parts a job has, numbered 1, 2, 3 … with no gaps (review 28 Dec: «ไม่มีหมวด 1, 10, 13» in a
    house on spread footings, one storey, no stair); a sub-part (6.1) stays under the part before it."""
    import re
    major, minor = 0, 0
    for p_ in parts:
        m = re.match(r"(\d+)(\.\d+)?\.?\s+(.*)", p_["title"])
        if not m:
            continue
        if m.group(2) and major:
            minor += 1
            p_["title"] = f"{major}.{minor} {m.group(3)}"
        else:
            major, minor = major + 1, 0
            p_["title"] = f"{major}. {m.group(3)}"
    return parts


def summary(parts) -> tuple[int, int]:
    """(checks that agree, checks)."""
    cks = [c for p in parts for c in p["checks"]]
    return sum(1 for c in cks if c["ok"]), len(cks)


# ── ตารางถอดแบบแยกหมวด (owner 27 Dec, from two take-off workbooks «ชุดนี้เข้าใจได้ง่าย») ──────────────────
# One table a trade, one row a member type (or a wall, a room, an opening), every quantity in its own column,
# then a summary of the bill: ก่อนเผื่อ · %เผื่อ · ปริมาณ · ราคาต่อหน่วย · รวม. The numbers are the back-up rows
# themselves, so every column total equals its part of the แบ็กอัพชีต (and so the BOQ).

def _by_mark(rows, key=lambda r: r["item"]):
    out: dict = {}
    for r in rows:
        out.setdefault(key(r), []).append(r)
    return out


def _bar_text(r) -> str:
    return " · ".join(f"{b['n']}-{b['size']} {b['label']}" for b in r.get("bars") or [])


def _kg(rows) -> float:
    return round(sum(b["n"] * b["len"] * _kgm(b["size"]) for r in rows for b in r.get("bars") or []), 2)


def _floor_of(where: str) -> str:
    i = where.find("ชั้น")
    return where[i:].split(" (")[0].strip() if i >= 0 else ""


def _mat(line: str) -> str:
    return line.split(" — ", 1)[1] if " — " in line else line.lstrip("— ").strip()


def _table(title, head, rows, sums=()):
    total = None
    if rows and sums:
        total = ["รวม"] + [""] * (len(head) - 1)
        for i in sums:
            total[i] = round(sum(float(r[i] or 0) for r in rows if isinstance(r, list)), 3)
    return {"title": title, "head": list(head), "rows": rows, "total": total, "flags": []}


_MAT_TH = {"alu": "อลูมิเนียม", "wood": "ไม้", "upvc": "uPVC", "pvc": "PVC", "steel": "เหล็ก", "glass": "กระจก"}
_COLOUR_TH = {"black": "ดำ", "white": "ขาว", "wood": "ไม้สีธรรมชาติ", "wood_dark": "ไม้สีเข้ม", "grey": "เทา",
              "silver": "อลูมิเนียมสีเงิน", "bronze": "ชา/บรอนซ์", "natural": "สีอลูมิเนียมธรรมชาติ"}


def _leaf_text(d) -> str:
    """ชนิดบาน (ตารางถอดแบบประตู-หน้าต่าง): the leaf's material, how it opens, how many, the glass."""
    how = "บานเลื่อน" if d.get("slide") else ("บานเปิด" if d.get("door") or (d.get("leaves") or 1) else "บานติดตาย")
    g = f" กระจก {d.get('glass', 0) * 100:.0f}%" if d.get("glass") else ""
    return f"{how} {d.get('leaves') or 1} บาน {_MAT_TH.get(d.get('leaf'), d.get('leaf') or '')}{g}".strip()


def _plaster_kind(r, d) -> str:
    """The plaster and paint of a wall run (ตารางถอดแบบงานผนัง «ประเภทผนังฉาบ»)."""
    if "หน้าจั่ว" in str(r.get("item")):
        return "ฉาบภายนอกด้านเดียว"
    return "ฉาบ+สี ภายใน+ภายนอก" if d.get("ext") else "ฉาบ+สี ภายใน 2 ด้าน"


def _faces(r, d) -> list:
    """[inside m², outside m²] of a wall run's faces as the plaster lines take them (before the tiled part
    of a room is taken off — the bill's «ฉาบปูนเรียบ ผนังภายใน» line is less by the wall tiles)."""
    face = round((d.get("gross") or r["qty"]) - sum(w_ * h_ for w_, h_, _s in d.get("ops") or []), 3)
    if "หน้าจั่ว" in str(r.get("item")):
        return [0, round(r["qty"], 3)]
    return [face, face] if d.get("ext") else [round(2 * face, 3), 0]


def tables(result) -> list:
    """``[{"title", "head", "rows", "total"}]`` — the take-off as tables by trade (see above)."""
    rows = list((result or {}).get("backup") or [])
    sec = {}
    for r in rows:
        sec.setdefault(r["sec"], []).append(r)
    out = []
    # ก. ฐานราก — ขนาด · เสาเข็ม · ขุดดิน · ทราย · คอนกรีตหยาบ · คอนกรีต · ไม้แบบ · เหล็ก
    if sec.get("footing"):
        per = {k: _by_mark(sec.get(k) or []) for k in ("pile", "dig", "sand", "lean", "footing", "footing_form")}
        per["fill"] = _by_mark([r for r in sec.get("fill") or [] if not (r.get("dims") or {}).get("stump")])
        t = []
        for mark, ms in per["footing"].items():
            d = ms[0].get("dims") or {}
            q = {k: round(sum(r["qty"] for r in per[k].get(mark, [])), 4) for k in per}
            t.append([mark, len(ms), d.get("w", 0), d.get("l", 0), d.get("t", 0), d.get("depth", 0),
                      d.get("piles", 0), d.get("piles", 0) * len(ms), q["dig"], q["fill"], q["sand"], q["lean"],
                      q["footing"], q["footing_form"], _kg(ms), _bar_text(ms[0])])
        out.append(_table("ก. ฐานราก", ("ชื่อฐาน", "จำนวน (ฐาน)", "กว้าง (ม.)", "ยาว (ม.)", "หนา (ม.)",
                                         "ลึกขุด (ม.)", "เข็ม/ฐาน (ต้น)", "เข็มรวม (ต้น)", "ขุดดิน (ลบ.ม.)",
                                         "ถมดินคืน ก่อนหักตอม่อ (ลบ.ม.)", "ทรายรอง (ลบ.ม.)", "คอนกรีตหยาบ (ลบ.ม.)",
                                         "คอนกรีต (ลบ.ม.)", "ไม้แบบ (ตร.ม.)", "เหล็ก (กก.)", "เหล็กเสริม/ฐาน"),
                          t, (1, 7, 8, 9, 10, 11, 12, 13, 14)))
    # ข. เสาตอม่อ และ เสา — แยกชั้น
    below = _by_mark([r for r in sec.get("fill") or [] if (r.get("dims") or {}).get("stump")])
    for key, title in (("stump", "ข. เสาตอม่อ"), ("column", "ค. เสา (แยกชั้น)")):
        if not sec.get(key):
            continue
        t = []
        for (mark, fl), ms in _by_mark(sec[key], lambda r: (r["item"], _floor_of(r["where"]))).items():
            d = ms[0].get("dims") or {}
            row = [mark, fl or "-", len(ms), d.get("b", 0), d.get("h", 0), round(d.get("H", 0), 3),
                   round(sum(r["qty"] for r in ms), 4)]
            if key == "stump":                          # หักออกจากดินถมคืน
                row.append(round(-sum(r["qty"] for r in below.get(mark, [])), 4))
            t.append(row + [_kg(ms), _bar_text(ms[0])])
        head = ["ชื่อ", "ชั้น", "จำนวน (ต้น)", "กว้าง (ม.)", "ยาว (ม.)", "สูง (ม.)", "คอนกรีต (ลบ.ม.)"]
        if key == "stump":
            head.append("ส่วนใต้ดิน หักจากดินถม (ลบ.ม.)")
        out.append(_table(title, head + ["เหล็ก (กก.)", "เหล็กยืน · เหล็กปลอก/ต้น"], t,
                          (2, 6, 7, 8) if key == "stump" else (2, 6, 7)))
    # ง. คาน — คานคอดิน · คานชั้นบน · คานหลังคา
    kinds = (("ground_beam", "คานคอดิน"), ("beam", "คานชั้นบน"), ("roof_beam", "คานหลังคา"))
    t = []
    for key, kname in kinds:
        for mark, ms in _by_mark(sec.get(key) or []).items():
            d = ms[0].get("dims") or {}
            t.append([mark, kname, len(ms), d.get("b", 0), d.get("h", 0),
                      round(sum((r.get("dims") or {}).get("clear", 0) for r in ms), 3),
                      round(sum(r["qty"] for r in ms), 4), _kg(ms), _bar_text(ms[0])])
    if t:
        out.append(_table("ง. คาน", ("ชื่อคาน", "ชนิดคาน", "จำนวน (ช่วง)", "กว้าง (ม.)", "ลึก (ม.)",
                                     "ยาวสุทธิรวม (ม.)", "คอนกรีต (ลบ.ม.)", "เหล็ก (กก.)", "เหล็กเสริม (ช่วงแรก)"),
                          t, (2, 5, 6, 7)))
    if sec.get("slab"):
        t = [[r["item"], r["where"], _mat(r["line"]), (r.get("dims") or {}).get("w", 0),
              (r.get("dims") or {}).get("d", 0), (r.get("dims") or {}).get("t", 0),
              round((r.get("dims") or {}).get("area", 0), 3), round(r["qty"], 4), _kg([r]), _bar_text(r)]
             for r in sec["slab"]]
        out.append(_table("จ. พื้น คสล.", ("ชื่อพื้น", "ตำแหน่ง", "ชนิดพื้น", "กว้าง (ม.)", "ยาว (ม.)",
                                          "หนา (ม.)", "พื้นที่สุทธิ (ตร.ม.)", "คอนกรีต (ลบ.ม.)", "เหล็ก (กก.)",
                                          "เหล็กเสริม"), t, (6, 7, 8)))
    if sec.get("stair"):
        t = []
        for r in sec["stair"]:
            d = r.get("dims") or {}
            t.append([r["item"], r["where"], d.get("n", 0), round(d.get("R", 0), 3), round(d.get("T", 0), 3),
                      d.get("w", 0), d.get("t", 0), round(r["qty"], 4), _kg([r])])
        out.append(_table("ฉ. บันได", ("ช่วงบันได", "ตำแหน่ง", "ลูกตั้ง (ขั้น)", "สูงลูกตั้ง (ม.)",
                                       "ลึกลูกนอน (ม.)", "กว้าง (ม.)", "ท้องหนา (ม.)", "คอนกรีต (ลบ.ม.)",
                                       "เหล็ก (กก.)"), t, (7, 8)))
    if sec.get("wall"):
        t = []
        for r in sec["wall"]:
            d = r.get("dims") or {}
            ops = d.get("ops") or []
            oa = round(sum(w_ * h_ for w_, h_, _s in ops), 3)
            t.append([r["where"], r["item"], round(d.get("L", 0) - d.get("col", 0), 3),
                      round(d.get("H", 0) - d.get("beam", 0), 3), round(d.get("gross") or 0, 3),
                      ", ".join(d.get("names") or []) or "-", oa,
                      round((d.get("gross") or 0) - oa - (d.get("net") or r["qty"]), 3) if d.get("gross") else 0,
                      round(r["qty"], 3), _plaster_kind(r, d)] + _faces(r, d) + [_mat(r["line"])])
        out.append(_table("ช. ผนัง", ("ตำแหน่ง/แนวผนัง", "ชนิดผนัง", "ยาวสุทธิ (ม.)", "สูงสุทธิ (ม.)",
                                     "พื้นที่เต็ม (ตร.ม.)", "ช่องเปิด", "หักช่องเปิด (ตร.ม.)",
                                     "หักเสาเอ็น/ทับหลัง (ตร.ม.)", "พื้นที่ก่อสุทธิ (ตร.ม.)",
                                     "ประเภทงานฉาบ/สี", "ฉาบ+ทาสีภายใน (ตร.ม.)", "ฉาบ+ทาสีภายนอก (ตร.ม.)",
                                     "วัสดุก่อ"),
                          t, (4, 6, 7, 8, 10, 11)))
    if sec.get("wall_tile"):
        t = [[r["item"], round((r.get("dims") or {}).get("w", 0), 3), round((r.get("dims") or {}).get("d", 0), 3),
              round((r.get("dims") or {}).get("per", 0), 3), (r.get("dims") or {}).get("th", 0),
              round((r.get("dims") or {}).get("gross", 0) - r["qty"], 3), round(r["qty"], 3), r["line"]]
             for r in sec["wall_tile"]]
        out.append(_table("ซ. วัสดุกรุผนัง (บุกระเบื้อง)", ("ห้อง", "กว้าง (ม.)", "ยาว (ม.)", "รอบห้อง (ม.)",
                                                          "สูงบุ (ม.)", "หักช่องเปิด (ตร.ม.)",
                                                          "พื้นที่กรุสุทธิ (ตร.ม.)", "วัสดุ"), t, (3, 5, 6)))
    if sec.get("floor") or sec.get("ceiling"):
        fl, ce = _by_mark(sec.get("floor") or []), _by_mark(sec.get("ceiling") or [])
        t = []
        for room in dict.fromkeys(list(fl) + list(ce)):
            f, c = (fl.get(room) or [None])[0], (ce.get(room) or [None])[0]
            d = ((f or c).get("dims") or {})
            t.append([room, round(d.get("w", 0), 3), round(d.get("d", 0), 3),
                      round(sum(r["qty"] for r in fl.get(room, [])), 3),
                      round(sum(r["qty"] for r in ce.get(room, [])), 3),
                      round(2 * (d.get("w", 0) + d.get("d", 0)), 3) if c else 0,
                      f"พื้น: {f['line'] if f else '-'} / ฝ้า: {c['line'] if c else '-'}"])
        out.append(_table("ฌ. ผิวพื้น + ฝ้าเพดาน (รายห้อง)", ("ห้อง", "กว้าง (ม.)", "ยาว (ม.)",
                                                            "พื้นที่พื้น (ตร.ม.)", "พื้นที่ฝ้า (ตร.ม.)",
                                                            "ฉากริมฝ้า (ม.)", "วัสดุผิวพื้น / ฝ้าเพดาน"),
                          t, (3, 4, 5)))
    if sec.get("opening"):
        t = []
        for mark, ms in _by_mark(sec["opening"]).items():
            d = ms[0].get("dims") or {}
            w, h, n = d.get("w", 0), d.get("h", 0), round(sum(r["qty"] for r in ms))
            t.append([mark, "ประตู" if d.get("door") else "หน้าต่าง", _MAT_TH.get(d.get("frame"), d.get("frame") or "-"),
                      _leaf_text(d), _COLOUR_TH.get(d.get("colour"), d.get("colour") or "-"), w, h,
                      round(w * h, 3), n, round(w * h * n, 3), round(2 * (w + h) * n, 3),
                      d.get("name") or _mat(ms[0]["line"])])
        out.append(_table("ญ. ประตู-หน้าต่าง", ("สัญลักษณ์", "ชนิด", "ชนิดวงกบ", "ชนิดบาน", "สีกรอบ/สีบาน",
                                               "กว้าง (ม.)", "สูง (ม.)", "พื้นที่/ชุด (ตร.ม.)", "จำนวน (ชุด)",
                                               "พื้นที่รวม (ตร.ม.)", "ขอบรอบช่อง/เซี้ยม (ม.)", "รายละเอียด"),
                          t, (8, 9, 10)))
    if sec.get("roof_steel"):
        t = []
        for r in sec["roof_steel"]:
            d = r.get("dims") or {}
            t.append([r["item"], round(d.get("length", 0), 2), d.get("pieces", 0), round(d.get("kgm", 0), 3),
                      round(r["qty"], 2), round(d.get("per", 0) * d.get("pieces", 0) * 6, 2)])
        out.append(_table("ฎ. โครงหลังคาเหล็ก", ("ขนาดเหล็ก", "ยาวรวมตามแบบ (ม.)", "จำนวน (ท่อน 6 ม.)",
                                                "น้ำหนัก (กก./ม.)", "น้ำหนักรวม (กก.)", "พื้นที่ทาสี (ตร.ม.)"),
                          t, (1, 2, 4, 5)))
    if sec.get("roof"):
        t = [[r["item"], round((r.get("dims") or {}).get("flat", 0), 3),
              round((r.get("dims") or {}).get("deg", 0), 1), round(r["qty"], 3), r["where"]] for r in sec["roof"]]
        out.append(_table("ฏ. วัสดุมุงหลังคา", ("ผืนหลังคา", "พื้นที่ราบ (ตร.ม.)", "ความชัน (องศา)",
                                               "พื้นที่ตามแนวลาด (ตร.ม.)", "วัสดุมุง"), t, (1, 3)))
    # ฐ. สรุป — every line of the bill by หมวด (the workbooks' Summary sheet)
    t, flags, n = [], [], 0
    for _k, th, rws in (result or {}).get("groups") or []:
        if rws:
            t.append({"sub": th})                       # the หมวดงาน as a heading row (the DetailBOQ layout)
        for ln in rws:
            if ln.get("missing"):                       # a line still without a price: shown light orange
                flags.append(len(t))
            n += 1
            t.append([n, round(float(ln["net"]), 3), ln["unit"], ln.get("waste") or 0,
                      round(float(ln["qty"]), 2), float(ln.get("mat") or 0), float(ln.get("lab") or 0),
                      round(float(ln.get("mat_total") or 0), 2), round(float(ln.get("lab_total") or 0), 2),
                      round(float(ln.get("total") or 0), 2), ln["desc"]])
    if t:
        out.append(_table("ฐ. ตารางสรุปปริมาณวัสดุและราคา (ทุกรายการตามหมวดงาน)",
                          ("ลำดับ", "ปริมาณก่อนเผื่อ", "หน่วย", "% เผื่อ", "ปริมาณ", "ค่าวัสดุ/หน่วย",
                           "ค่าแรง/หน่วย", "รวมค่าวัสดุ", "รวมค่าแรง", "รวมเป็นเงิน", "รายละเอียด"),
                          t, (7, 8, 9)))
        out[-1]["flags"] = flags
    return out
