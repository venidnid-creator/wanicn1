"""ตรวจทาน BOQ ตามหลักเกณฑ์กรมบัญชีกลาง และเทียบกับโมเดล (ข้อ 19).

Every BOQ line already carries the rule it was measured by (``ref``); this re-checks each line against
the numbers of :mod:`core.wanic_std2569` ([G] กรมบัญชีกลาง แนวทางและวิธีปฏิบัติ … 2569 ส่วนที่ 4):

* G p.10 — quantities to 2 decimals; quantity = net × (1 + waste %);
* G p.64 — excavation ≤ 2 m deep 30 %; sand / soil bedding by hand 25 / 30 / 35 %;
* G p.66 — the waste of each bar size (RB6 5 % … DB25 15 %) and the tie wire 30 kg per 1,000 kg of bars;
* G p.69 — roofing 3 % (gable/shed) or 5 % (hip);
* every line names its rule and has a price or is marked as still to be priced;

and, given the model's parts, the concrete of each element in the model against the bill (trade practice:
the take-off is the model, so the two must agree).  :func:`review` returns rows ``(ok, item, text)`` and a
summary; :func:`store` keeps the result in the job (``data["boq_review"]``) so it is saved with the file.
"""
from __future__ import annotations

import datetime
import re

from core import wanic_std2569 as S

SOURCE = "หลักเกณฑ์การคำนวณราคากลางงานก่อสร้าง กรมบัญชีกลาง 2569 ส่วนที่ 4 (หน้า 10, 63–72) · ว480"
_BAR = re.compile(r"เหล็กเสริม\s+((?:RB|DB)\d+)")
CONCRETE_GROUPS = {"ฐานราก": ("footing",), "เสาตอม่อ": ("stump",), "เสา": ("column",), "คาน": ("beam",),
                   "พื้น": ("slab",), "บันได": ("stair", "stair_beam", "porch_step")}
MODEL_TOL = 0.03                     # the model and the bill agree within 3 %


def _num(v) -> float:
    try:
        return float(v or 0.0)
    except (TypeError, ValueError):
        return 0.0


def check_lines(lines) -> list:
    """[(ok, item, text)] of the rules every line must keep."""
    out = []
    bars_kg = 0.0
    wire = None
    for ln in lines or []:
        desc, unit = str(ln.get("desc", "")), str(ln.get("unit", ""))
        net, w, q = _num(ln.get("net")), _num(ln.get("waste")), _num(ln.get("qty"))
        if q <= 0:
            continue
        if abs(q - round(q, 2)) > 1e-9:
            out.append((False, desc, f"ปริมาณ {q} ไม่ปัดทศนิยม 2 ตำแหน่ง (หลักเกณฑ์ หน้า 10)"))
        if net > 0 and abs(round(net * (1 + w / 100.0), 2) - q) > 0.011:
            out.append((False, desc, f"ปริมาณ {q:,.2f} ≠ สุทธิ {net:,.3f} × (1 + {w:g}%) = "
                                     f"{net * (1 + w / 100.0):,.2f}"))
        m = _BAR.search(desc)
        if m and unit == "กก.":
            need = S.REBAR_WASTE.get(m.group(1).upper())
            bars_kg += q
            if need is not None and abs(w - need) > 1e-6:
                out.append((False, desc, f"เผื่อ {w:g}% ไม่ตรงหลักเกณฑ์ {m.group(1)} = {need}% (หน้า 66)"))
        if desc.startswith("ลวดผูกเหล็ก") or desc.endswith(": ลวดผูกเหล็ก"):
            wire = (wire or 0.0) + q
        if "ขุดดิน" in desc and unit == "ลบ.ม." and w and "ลึก ≤ 2" in str(ln.get("ref", "")) \
                and abs(w - S.EXCAVATION_WASTE) > 1e-6:
            out.append((False, desc, f"ขุดดินลึกไม่เกิน 2 ม. ต้องเผื่อ {S.EXCAVATION_WASTE:g}% (หน้า 64) — ใช้ {w:g}%"))
        if "บดอัดด้วยแรงคน" in desc:
            mat = next((k for k in S.BEDDING_WASTE if desc.startswith(k)), None)
            if mat and abs(w - S.BEDDING_WASTE[mat]) > 1e-6:
                out.append((False, desc, f"{mat}รองพื้นบดอัดด้วยแรงคน เผื่อ {S.BEDDING_WASTE[mat]:g}% (หน้า 64) "
                                         f"— ใช้ {w:g}%"))
        if "4.2 ข้อ 1" in str(ln.get("ref", "")) and unit == "ตร.ม." and w and \
                w not in tuple(S.ROOFING_WASTE.values()):
            out.append((False, desc, f"วัสดุมุงเผื่อ {w:g}% — หลักเกณฑ์ 3% (จั่ว/เพิง) หรือ 5% (ปั้นหยา) (หน้า 69)"))
        if not str(ln.get("ref") or "").strip() and not str(ln.get("basis") or "").strip():
            out.append((False, desc, "ไม่ระบุวิธีวัด/หลักเกณฑ์ที่ใช้ถอดปริมาณ"))
    if bars_kg > 0:
        need = round(bars_kg * S.TIE_WIRE_PER_TONNE / 1000.0, 2)
        if wire is None:
            out.append((False, "ลวดผูกเหล็ก", f"ไม่มีรายการลวดผูกเหล็ก — ต้องมี {need:,.2f} กก. (30 กก./ตัน หน้า 66)"))
        elif abs(wire - need) > 0.011:
            out.append((False, "ลวดผูกเหล็ก", f"{wire:,.2f} กก. ≠ เหล็กเสริม {bars_kg:,.2f} กก. × 30/1,000 = {need:,.2f}"))
        else:
            out.append((True, "ลวดผูกเหล็ก", f"{wire:,.2f} กก. = เหล็กเสริม {bars_kg:,.2f} กก. × 30/1,000"))
    return out


def bill_concrete(lines) -> dict:
    """{element: m³} of the bill's structural concrete (the «คอนกรีตโครงสร้าง … — element» lines)."""
    out: dict = {}
    for ln in lines or []:
        desc = str(ln.get("desc", ""))
        if not desc.startswith("คอนกรีตโครงสร้าง") or " — " not in desc or ln.get("unit") != "ลบ.ม.":
            continue
        part = desc.split(" — ", 1)[1]
        key = next((k for k in CONCRETE_GROUPS if part.startswith(k)), None)
        if key is None and part.startswith("คาน"):
            key = "คาน"
        if key is None and part.startswith("พื้น"):
            key = "พื้น"
        if key:
            out[key] = out.get(key, 0.0) + _num(ln.get("net") or ln.get("qty"))
    return out


def model_concrete(groups) -> dict:
    """{element: m³} of the model's concrete parts (their volumes as they stand)."""
    from core import wanic_building as B
    from core import wanic_partprice as PP
    kinds = {k: name for name, ks in CONCRETE_GROUPS.items() for k in ks}
    out: dict = {}

    def walk(g):
        yield g
        for k in getattr(g, "children", None) or []:
            yield from walk(k)
    for top in groups or []:
        for g in walk(top):
            rec = ((getattr(g, "ext", None) or {}).get(B.EXT_KEY)) or {}
            name = kinds.get(rec.get("kind", ""))
            if name and not getattr(g, "children", None):
                out[name] = out.get(name, 0.0) + PP._vol(g)
    return out


def check_model(lines, groups) -> list:
    bill, model = bill_concrete(lines), model_concrete(groups)
    out = []
    for name in CONCRETE_GROUPS:
        b, m = bill.get(name, 0.0), model.get(name, 0.0)
        if b <= 0 and m <= 0:
            continue
        ok = abs(b - m) <= MODEL_TOL * max(b, m) + 0.02
        out.append((ok, f"คอนกรีต{name}", f"ในโมเดล {m:,.2f} ลบ.ม. · ใน BOQ {b:,.2f} ลบ.ม."
                                          + ("" if ok else f" — ต่างกันเกิน {MODEL_TOL:.0%}")))
    return out


def review(result, groups=None) -> dict:
    lines = (result or {}).get("lines") or []
    rows = check_lines(lines)
    if groups is not None:
        rows += check_model(lines, groups)
    priced = [ln for ln in lines if _num(ln.get("qty")) > 0]
    miss = [ln for ln in priced if ln.get("missing")]
    if miss:
        rows.append((False, "ราคา", f"{len(miss)} จาก {len(priced)} รายการยังไม่มีราคาวัสดุหรือค่าแรง "
                                    "— ดูแบบ ปร.4 รายการที่ยังไม่มีราคา (สืบราคา)"))
    bad = sum(1 for ok, *_ in rows if not ok)
    return {"date": datetime.date.today().isoformat(), "lines": len(priced), "issues": bad,
            "rows": [list(r) for r in rows], "source": SOURCE}


def store(data: dict, rev: dict) -> dict:
    data["boq_review"] = rev
    return data


def html(rev: dict) -> str:
    rows = rev.get("rows") or []
    head = (f"<b>ตรวจทาน BOQ {rev.get('date', '')}</b> — {rev.get('lines', 0)} รายการ · "
            + (f"<span style='color:#B71C1C'>พบ {rev['issues']} ข้อ</span>" if rev.get("issues") else
               "<span style='color:#1B5E20'>ผ่านทุกข้อ</span>") + f"<br><small>{rev.get('source', '')}</small>")
    body = "".join(f"<br>{'✔' if ok else '⚠'} <b>{item}</b>: {text}" for ok, item, text in rows)
    return head + (body or "<br>✔ ทุกรายการปัดทศนิยม เผื่อ และอ้างหลักเกณฑ์ถูกต้อง")
