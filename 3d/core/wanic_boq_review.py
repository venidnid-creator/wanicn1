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


def _leaves(groups):
    def walk(g):
        ch = getattr(g, "children", None) or []
        if not ch:
            yield g
        for k in ch:
            yield from walk(k)
    for top in groups or []:
        yield from walk(top)


def _rec(g) -> dict:
    from core import wanic_building as B
    return ((getattr(g, "ext", None) or {}).get(B.EXT_KEY)) or {}


def _row(rec, key):
    return next((r[1] for r in rec.get("info") or [] if r and len(r) > 1 and r[0] == key), None)


def check_objects(groups) -> list:
    """owner 25 Dec «การถอดแบบวัตถุในโมเดล มีชื่อทุกวัตถุ มีปริมาณงาน»: every object of the model has a name, a
    kind and a quantity in its own unit (ลบ.ม. ตร.ม. ม. กก. ชุด …)."""
    from core import wanic_partprice as PP
    leaves = list(_leaves(groups))
    PP.annotate_units(leaves)
    no_name = [g for g in leaves if not (getattr(g, "name", "") or "").strip()]
    no_kind = [g for g in leaves if not _rec(g).get("kind")]
    vague = sorted({_rec(g).get("kind", "") for g in leaves
                    if str(_row(_rec(g), "ปริมาณ") or "").strip() in ("", "1 ชิ้น") and _rec(g).get("kind")
                    and _rec(g).get("kind") not in NOT_WORK})
    return [(not no_name and not no_kind, "ชื่อวัตถุ",
             f"วัตถุในโมเดล {len(leaves)} ชิ้น · ไม่มีชื่อ {len(no_name)} · ไม่มีชนิดงาน {len(no_kind)}"),
            (not vague, "ปริมาณของวัตถุ", "ทุกชิ้นมีปริมาณในหน่วยของงาน" if not vague else
             "ยังนับเป็น «ชิ้น» ไม่มีหน่วยงาน: " + ", ".join(vague))]


#: objects that are no work item of the bill (the ground's grass, the grid lines)
NOT_WORK = ("grass", "grid", "gridline", "label", "dim")


def _sum_area(leaves, kinds, by=None):
    from core import wanic_partprice as PP
    out: dict = {}
    for g in leaves:
        rec = _rec(g)
        if rec.get("kind") not in kinds:
            continue
        a = PP._num(_row(rec, "พื้นที่"))
        if a is None:
            a = PP._area(g, up_only=rec.get("kind") in PP.AREA_UP) if rec.get("kind") != "wall" else PP._area(g)
        key = by(g, rec) if by else ""
        out[key] = out.get(key, 0.0) + a
    return out


def check_model_items(lines, groups) -> list:
    """The model's own quantities against the bill, item by item (owner 25 Dec): walls, wall and floor tiles,
    every door and window by its code, the pipes, the fish plates."""
    from core import wanic_building as B
    from core import wanic_partprice as PP
    leaves = list(_leaves(groups))
    out = []

    def cmp(item, m, b, unit, tol=MODEL_TOL, why=""):
        if m <= 0 and b <= 0:
            return
        ok = abs(m - b) <= tol * max(m, b) + 0.02
        out.append((ok, item, f"ในโมเดล {m:,.2f} {unit} · ใน BOQ {b:,.2f} {unit}" +
                    ("" if ok else f" — ต่างกันเกิน {tol:.0%}" + (f" ({why})" if why else ""))))
    net = lambda ln: _num(ln.get("net") or ln.get("qty"))
    # walls (the bill net of the lintel bands: the model's wall pieces stop at them too)
    m = sum(_sum_area(leaves, ("wall", "infill")).values())       # one face of each wall piece + the gable brick
    b = sum(net(ln) for ln in lines if str(ln.get("desc", "")).startswith(("ผนังภายนอก — ", "ผนังภายใน — ")))
    cmp("ผนังก่อ", m, b, "ตร.ม.")
    m = sum(_sum_area(leaves, ("wall_tile",)).values())
    b = sum(net(ln) for ln in lines if "บุกระเบื้อง" in str(ln.get("desc", ""))
            and not str(ln.get("desc", "")).startswith("ฉาบ"))
    cmp("กระเบื้องผนัง", m, b, "ตร.ม.")
    fl = _sum_area(leaves, ("floor_tile",),
                   by=lambda g, rec: (str(_row(rec, "ชนิด") or "").strip(), str(_row(rec, "สี") or "").strip()))
    for (name, colour), m in sorted(fl.items()):
        b = sum(net(ln) for ln in lines if name and str(ln.get("desc", "")).strip().startswith(name)
                and (not colour or str(ln.get("desc", "")).strip().endswith("สี" + colour)))
        cmp(f"กระเบื้องพื้น {name[:34]}… สี{colour}", m, b, "ตร.ม.")
    # doors and windows, each code: as many in the bill as in the model
    import re
    codes: dict = {}
    for g in leaves:
        rec = _rec(g)
        if rec.get("kind") in ("door", "window"):
            mm = re.match(r"([DW]\d+[A-Z]?)\s", (getattr(g, "name", "") or ""))
            if mm:
                codes[mm.group(1)] = codes.get(mm.group(1), 0) + 1
    for code, n in sorted(codes.items()):
        b = max([net(ln) for ln in lines if str(ln.get("desc", "")).startswith(code + " ")] or [0.0])
        cmp(f"ประตู/หน้าต่าง {code}", float(n), b, "ชุด", tol=0.0)
    # the pipes the model laid (the bill takes them × 1.05)
    meas = B.model_measure(groups)
    for key, head in (("supply", "ท่อประปา PVC"), ("grey", "ท่อน้ำทิ้ง PVC"), ("soil", "ท่อโสโครก PVC"),
                      ("treated", "ท่อน้ำที่ผ่านการบำบัด"), ("vent", "ท่ออากาศ PVC")):
        mine = [ln for ln in lines if str(ln.get("desc", "")).startswith(head)]
        b = sum(net(ln) for ln in mine)
        est = any("ตามท่อในโมเดล" not in str(ln.get("basis", "")) for ln in mine) or not mine
        cmp(head, float(meas.get(key) or 0.0) * 1.05, b, "ม.",
            why="BOQ ยังคิดจากค่าประมาณ — คำนวณ BOQ ใหม่หลังสร้างโมเดล" if est else "สร้างโมเดลใหม่หลังแก้ผัง")
    # fish plates (kg)
    m = sum(PP._vol(g) * PP.STEEL_KG_M3 for g in leaves if _rec(g).get("kind") == "fishplate")
    b = sum(net(ln) for ln in lines if str(ln.get("desc", "")).startswith("เหล็กประกับหางปลา"))
    cmp("เหล็กประกับหางปลา", m, b, "กก.")
    return out


#: every material kind the model lays, and the words its BOQ line(s) carry (owner 27 Dec «ทุกวัสดุ ต้องมีใน Boq») —
#: None: matched by the part's own name (the façade pieces: each is its own line)
MODEL_BOQ_WORDS = {
    "footing": ('ฐานราก',),
    "stump": ('ตอม่อ',),
    "column": ('เสา',),
    "beam": ('คาน',),
    "slab": ('พื้น',),
    "wall": ('ผนังภายนอก — ', 'ผนังภายใน — '),
    "plaster": ('ฉาบปูน',),
    "plinth": ('แถบสีฐานผนัง',),
    "band": ('เสาเอ็น',),
    "window": ('W',),
    "door": ('D',),
    "ceiling": ('ฝ้า',),
    "ceiling_frame": ('โครงคร่าว',),
    "screed": ('ปูนทรายรองพื้น', 'ปูนทราย'),
    "floor_tile": ('พื้นปู', 'ปูนทรายพื้น'),
    "wall_tile": ('บุกระเบื้อง',),
    "coffer": ('ฝ้าหลุม',),
    "led_cove": ('LED เส้น',),
    "light": ('ดวงโคม', 'โคม'),
    "ac": ('เครื่องปรับอากาศ',),
    "ac_out": ('เครื่องปรับอากาศ',),
    "ac_bracket": ('แผ่นยึดคอยล์เย็น',),
    "light_out": ('โคมไฟติดผนังภายนอก',),
    "outlet": ('สวิตช์', 'เต้ารับ'),
    "panel": ('ตู้ควบคุมไฟฟ้า',),
    "ground_rod": ('หลักดิน',),
    "fan": ('พัดลมระบายอากาศ',),
    "tap": ('ก๊อกสนาม',),
    "meter": ('มาตรวัดน้ำ',),
    "septic": ('ถังบำบัด',),
    "manhole": ('บ่อ',),
    "pipe_drain": ('ท่อน้ำทิ้ง', 'ท่อน้ำที่ผ่านการบำบัด'),
    "pipe_supply": ('ท่อประปา',),
    "grease": ('บ่อดักไขมัน',),
    "walkway": ('ทางเท้า',),
    "drain_pipe": ('ท่อระบายน้ำ ค.ส.ล.',),
    "sign": ('ป้ายประชาสัมพันธ์',),
    "conduit": ('EMT',),
    "porch_step": ('บันไดขึ้นหน้าบ้าน',),
    "porch_rail": ('ราวกันตก/ราวจับหน้าบ้าน',),
    "ridge": ('โครงหลังคาเหล็ก',),
    "hip": ('โครงหลังคาเหล็ก',),
    "valley": ('โครงหลังคาเหล็ก',),
    "rafter": ('โครงหลังคาเหล็ก',),
    "post": ('โครงหลังคาเหล็ก',),
    "wallplate": ('โครงหลังคาเหล็ก',),
    "tiebeam": ('โครงหลังคาเหล็ก',),
    "rbeam": ('โครงหลังคาเหล็ก',),
    "strut": ('โครงหลังคาเหล็ก',),
    "brace": ('โครงหลังคาเหล็ก',),
    "headplate": ('เพลทหัวเสา', 'J-bolt'),
    "fishplate": ('เหล็กประกับหางปลา',),
    "postcap": ('เพลทหัวดั้ง',),
    "purlin": ('โครงหลังคาเหล็ก',),
    "fascia": ('เชิงชาย', 'ปั้นลม'),
    "skin": ('กระเบื้อง', 'หลังคา'),
    "tiles": ('กระเบื้อง', 'เหล็กรีดลอน', 'เมทัลชีท'),
    "gutter": ('รางน้ำตะเข้',),
    "cap": ('ครอบ',),
    "eave_gutter": ('รางน้ำชายคา',),
    "downspout": ('ท่อลงน้ำ',),
    "downspout_hanger": ('ท่อลงน้ำ',),
    "soffit_fix": ('อุปกรณ์ยึด',),
    "soffit_vent": ('ช่องระบายอากาศฝ้าชายคา',),
    "soffit": ('ฝ้าชายคา',),
    "soffit_frame": ('ฝ้าชายคา',),
    "barge": ('ปั้นลม',),
    "infill": ('ผนังภายนอก — ', 'ไม้ฝา'),
    "gable_board": ('ปิดหน้าจั่ว',),
    "gable_glass": ('ช่องแสงหน้าจั่ว',),
    "gable_frame": ('ปิดหน้าจั่ว',),
    "pool": ('สระ',),
    "pool_equip": ('สระ',),
    "carport": ('ทางลาดรถ', 'โรงจอดรถ'),
    "facade": None,
    "furniture": None, "fixture": None,
    "pile": ('เสาเข็ม',), "ground_beam": ('คานคอดิน',), "rebar": ('เหล็กเสริม',), "formwork": ('ไม้แบบ',),
    "fence": ('รั้ว',), "gate": ('ประตูรั้ว',), "sheet": ('หลังคาเพิ่มเติม',),
    "opening": ('ประตู', 'หน้าต่าง', 'บาน'), "trim": ('บัว',), "skirting": ('บัว',), "cornice": ('บัว',),
    "canopy": ('กันสาด', 'หลังคาระเบียง'),
    "stair": ('บันได',),
    "stair_beam": ('คาน',),
    "stair_rail": ('ราวบันได',),
    "stair_finish": ('ผิวบันได',),
    "access": ('ทางลาดผู้ใช้รถเข็น',),
    "stair_post": ('เสา',),
    "gable": ('ปิดหน้าจั่ว',)
}
#: façade parts whose BOQ line words differ from the model's name
FACADE_WORDS = {"ระแนงไม้ตกแต่ง": "ระแนงไม้", "เสาระเบียงกรุหิน": "กรุหินธรรมชาติ", "แผ่นผนังไม้หลังระแนง": "แผ่นผนังไม้", "ผนังซุ้มโค้งระเบียง": "ผนังซุ้มโค้ง",
                "ผนังบล็อกช่องลม": "ผนังบล็อกช่องลม", "เคาน์เตอร์ไม้ระเบียง": "เคาน์เตอร์ไม้",
                "โซนเปียกฝักบัว พื้นลดระดับ 5 ซม. ขอบหินกันน้ำ + รางระบายน้ำ": "โซนเปียกฝักบัว"}


def check_model_kinds(lines, groups) -> list:
    """Every material of the model has its line in the BOQ (owner 27 Dec «ทุกวัสดุ ต้องมีใน Boq»): one row, and the
    kinds (or façade parts) still missing named."""
    descs = [str(ln.get("desc", "")) + " " + str(ln.get("basis", "")) for ln in lines]
    miss, unknown = [], []
    for g in _leaves(groups):
        rec = _rec(g)
        k = rec.get("kind")
        if not k or k in NOT_WORK:
            continue
        if k not in MODEL_BOQ_WORDS:
            unknown.append(k)
            continue
        words = MODEL_BOQ_WORDS[k]
        if words is None:
            head = (getattr(g, "name", "") or "").split(" ·")[0].strip()
            words = (FACADE_WORDS.get(head, head),)
        if not any(any(w in d for w in words) for d in descs):
            miss.append(k if MODEL_BOQ_WORDS[k] is not None else f"{k}: {words[0]}")
    miss, unknown = sorted(set(miss)), sorted(set(unknown))
    ok = not miss and not unknown
    return [(ok, "วัสดุในโมเดลครบใน BOQ", "ทุกวัสดุในโมเดลมีรายการใน BOQ" if ok else
             "ยังไม่มีใน BOQ: " + ", ".join(miss + [f"{u} (ชนิดใหม่ ยังไม่ได้จับคู่)" for u in unknown]))]


def review(result, groups=None) -> dict:
    lines = (result or {}).get("lines") or []
    rows = check_lines(lines)
    if groups is not None:
        rows += check_objects(groups)
        rows += check_model(lines, groups)
        rows += check_model_items(lines, groups)
        rows += check_model_kinds(lines, groups)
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
