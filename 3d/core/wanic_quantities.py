# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — ถอดปริมาณงานอาคารตามหลักเกณฑ์กรมบัญชีกลาง พ.ศ. 2569
"""Bill of quantities of a WANIC ออกแบบอาคาร plan, measured the way the
2569 criteria say (:mod:`core.wanic_std2569`) rather than from the 3D mesh:

* earthwork from each footing's plan size and depth, +30 % (≤ 2 m) or
  0.50 m each side (> 2 m); backfill = excavation − footings − stumps;
* concrete by element (area × length), no overlaps: columns run floor to
  floor, beams between column faces, slabs between beams;
* formwork in m² (sides of footings, columns, beams; soffits of suspended
  beams and slabs) priced by A(0.133) + B(0.774) + C(0.25), props 1.5 per
  metre of beam soffit / m² of slab soffit;
* reinforcing bars measured straight from the library's bar schedule,
  summed by size, then each size's waste; tie wire 30 kg per tonne;
* walls centre-to-centre of columns less the column width, floor to floor
  less the beam above, less the openings; plaster and paint on each face
  (inside / outside priced apart);
* the steel roof frame by section, +3 % (gable) / +5 % (hip), counted in
  6 m pieces, then kilograms; roofing on the slope with 3 % / 5 % waste.

Every line keeps the arithmetic it came from (``basis``) and the page or
ว480 item it follows (``ref``), and its quantity is rounded to 2 decimals.

พัฒนาและรับรองโดย นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ
"""
from __future__ import annotations

import math
import re

from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_profiles as P
from core import wanic_recipes2569 as RC
from core import wanic_std2569 as S
from core import wanic_w480 as W480
from core.wanic_sign import footer

GROUPS = [
    ("prep", "หมวดงานเตรียมพื้นที่"),
    ("earth", "หมวดงานดินและฐานราก"),
    ("column", "หมวดงานเสาตอม่อและเสา"),
    ("beam", "หมวดงานคาน"),
    ("slab", "หมวดงานพื้น"),
    ("stair", "หมวดงานบันได"),
    ("rebar", "หมวดงานเหล็กเสริมคอนกรีต"),
    ("wall", "หมวดงานผนัง ฉาบปูน และทาสี"),
    ("opening", "หมวดงานประตู-หน้าต่าง"),
    ("sanitary", "หมวดงานสุขภัณฑ์และอุปกรณ์"),
    ("finish", "หมวดงานพื้นผิวและฝ้าเพดาน"),
    ("roof", "หมวดงานหลังคา"),
    ("plumbing", "หมวดงานระบบประปาและสุขาภิบาล"),
    ("electric", "หมวดงานระบบไฟฟ้า"),
    ("hvac", "หมวดงานระบบปรับอากาศและระบายอากาศ"),
    ("external", "หมวดงานภายนอกอาคาร"),
    ("misc", "หมวดงานอื่นๆ"),
]
GROUP_TH = dict(GROUPS)

#: the structural concrete the BOQ prices: cube 280 = cylinder fc′ 240, the strength the calc designs with
#: (owner, 15 Dec «ใช้คอนกรีตลูกบาศก์ 280»)
CONCRETE = "คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)"

DEFAULT_OPTIONS = {"finishes": True, "paint": True, "roofing": "tile",
                   "ready_mix": True, "wall_recipe": "6.1",
                   "plaster_recipe": "7.2", "floor_recipe": "9.30",
                   "slab_sand": 0.05, "gb_sand": 0.05, "boq_by": "cat15",
                   # จากตารางถอดแบบของ อ.โสภณ (owner 27 Dec «นำไปปรับใช้ 100 เปอร์เซ็น»): ระยะเผื่อขุดที่ผู้ใช้
                   # กำหนดเอง (0 = ตามหลักเกณฑ์), คิดระยะต่อทาบเหล็กยืนเสา, พลาสติกรองใต้พื้นวางบนดิน,
                   # ทดสอบความสมบูรณ์เสาเข็ม (ร้อยละของจำนวนเข็ม, 0 = ไม่คิด)
                   "dig_offset": 0.0, "col_lap": False, "ground_plastic": True, "pile_test_pct": 0.0,
                   # งานผนังเพิ่มเติม (ตารางถอดแบบงานสถาปัตย์): วอลเปเปอร์ในห้องที่ชื่อขึ้นต้นด้วยคำที่กรอก (คั่นด้วย
                   # จุลภาค, ว่าง = ไม่มี), ฉาบผิวบาง (Skim Coat) ทับฉาบภายในทั้งหมด, ตะแกรงกรงไก่ที่รอยต่อผนังกับเสา/คาน
                   "wallpaper_rooms": "", "skim_coat": False, "chicken_wire": False,
                   # เฟอร์นิเจอร์ (owner, 27 Nov): billed as ครุภัณฑ์ (หมวด 16 — no Factor F, + VAT 7 %),
                   # labour (fitting, delivery) a share of the material bought, at most 30 %
                   "furniture": True, "furn_lab_pct": 30.0}
FURN_LAB_MAX = 30.0
#: the bathroom pieces built into the walls and pipes — หมวดสุขภัณฑ์, not หมวด 16 ครุภัณฑ์ (review 28 Dec: the rain
#: shower and the shower niche were billed as furniture)
BATH_BUILT_IN = ("GP", "WZ", "RSH", "NCH")
FURN_KEY = "ครุภัณฑ์: "                 # the price key of a furniture piece: «ครุภัณฑ์: <name>»



#: สีน้ำ 1 แกลลอน (3.785 ลิตร) ทาได้ประมาณ 35 ตร.ม. ต่อเที่ยว; ระบบมาตรฐาน รองพื้น 1 เที่ยว + ทับหน้า 2 เที่ยว
#: (owner 26 Dec, the paint maker's guide «สี 1 แกลลอนทาได้กี่ตารางเมตร» — a mid value, the surface decides)
PAINT_M2_PER_GAL = 35.0
PAINT_GAL_L = 3.785


def paint_gallons(area: float, coats: int) -> int:
    """Whole gallons of water paint for ``coats`` coats over ``area`` m² (rounded up)."""
    return int(math.ceil(max(float(area), 0.0) * coats / PAINT_M2_PER_GAL - 1e-9)) if area > 0 else 0


def paint_buy(area: float) -> str:
    """The order beside a painted area: primer 1 coat, topcoat 2 coats, at 35 m² a coat a gallon."""
    if area <= 0:
        return ""
    p1, p2 = paint_gallons(area, 1), paint_gallons(area, 2)
    return (f" · สั่งซื้อ: รองพื้น {p1} กล. + ทับหน้า {p2} กล. (สีน้ำ {PAINT_M2_PER_GAL:g} ตร.ม./เที่ยว/กล. "
            f"{PAINT_GAL_L:g} ลิตร; ถัง 9 ลิตร = 2.5 กล.)")

def options_of(data) -> dict:
    o = dict(DEFAULT_OPTIONS)
    o.update((data or {}).get("boq_options") or {})
    return o


#: A material priced by the kilogram above this (baht) was read from a list
#: that prices it by the tonne (rebar, cement, wire …): it is per tonne.
KG_PER_TONNE_ABOVE = 400.0
_KG_KEYS = None


def kg_keys() -> set:
    """Every price key whose unit is the kilogram (the standard keys and
    the 2569 recipe materials)."""
    global _KG_KEYS
    if _KG_KEYS is None:
        keys = {k for k, u in S.PRICE_KEYS if u == "กก."}
        for rc in RC.RECIPES:
            keys |= {it["name"] for it in rc.get("items", []) if it.get("unit") == "กก."}
        _KG_KEYS = keys
    return _KG_KEYS


def sane_price(key: str, value: float) -> float:
    """The price per the key's unit: a per-kilogram price that is really a
    per-tonne one (21,400 for a steel bar that costs 21.40 บาท/กก.) is
    divided by 1,000 — the mistake that put เสาเอ็น at 31,711 บาท/ม."""
    v = float(value)
    if key in kg_keys() and v > KG_PER_TONNE_ABOVE:
        return v / 1000.0
    return v


def prices_of(data) -> dict:
    p = S.empty_prices()
    obec = bool((data or {}).get("obec"))
    src = (data or {}).get("price_src") or {}
    p.update({k: float(v) for k, v in S.MARKET_REF.items()})   # what the commerce lists do not price (owner, 8 Dec)
    p.update({k: sane_price(k, v) for k, v in ((data or {}).get("prices") or {})
              .items() if _isnum(v)
              # a สพฐ. price counts only in a สพฐ. job (ง6)
              and (obec or src.get(k) != "สพฐ.")})
    return p


def labour_of(data) -> dict:
    """ว480 rates, with the user's overrides (code → baht)."""
    out = {}
    try:                                  # every ว480 row by its code (the first row of the code) …
        from core import wanic_w480 as W
        for r in W.ROWS:
            if r[0] not in out and _isnum(r[4]):
                out[r[0]] = float(r[4])
    except Exception:                     # noqa: BLE001 — the table below still prices
        pass
    out.update({k: float(v[2]) for k, v in S.LABOUR.items()})   # … the house's own picks over it
    obec = bool((data or {}).get("obec"))
    lsrc = (data or {}).get("labour_src") or {}
    for k, v in ((data or {}).get("labour") or {}).items():
        if _isnum(v) and (obec or k not in lsrc):
            out[S.ALIASES.get(k, k)] = float(v)
    return out


def _isnum(v) -> bool:
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------

class _Bill:
    def __init__(self, prices, labour, zero=False):
        self.lines = []
        self.prices = prices
        self.labour = labour
        self.zero = zero                              # no province yet: every price 0

    def add(self, group, desc, net, unit, *, waste=0.0, mat=None,
            mat_key="", lab_code="", lab=None, basis="", ref="", note="", only=None):
        if net is None or net <= 1e-9:
            return None                               # only what the model has (qty > 0)
        qty = S.q2(net * (1 + waste / 100.0))
        # ทุกรายการต้องมีทั้งราคาวัสดุและค่าแรง (the owner): a line needs both,
        # except the ones that are one side by nature — a labour item (ค่าแรง…,
        # ขุดดิน, ทำความสะอาด), or a material whose labour is in another line
        # (the roof sheets and their caps, props, tie wire); a missing one is
        # «ยังไม่มีราคา» (orange) until it is priced
        side = only or one_sided(desc, unit, ref)
        need_mat = side not in ("lab", "none")
        need_lab = side not in ("mat", "none")
        mat = 0.0 if mat is None else mat
        if mat_key and not mat:
            mat = float(self.prices.get(mat_key) or 0.0)
        if not lab_code and lab is None and need_lab:
            # a line with no ว480 code still has its labour price: typed in the
            # «ค่าแรง» table under «ค่าแรง: <the line>» (the owner — both prices)
            lab_code = OWN_LAB + (mat_key or desc)
        if lab is None:
            lab = float(self.labour.get(lab_code, 0.0)) if lab_code else 0.0
        if self.zero:
            mat = lab = 0.0
        missing = ([] if not need_mat or float(mat) > 0 else ["ค่าวัสดุ"]) + \
            ([] if not need_lab or float(lab) > 0 else ["ค่าแรง"])
        if side in ("lab", "mat") and not note:
            note = "ค่าแรงอย่างเดียว" if side == "lab" else "ค่าวัสดุอย่างเดียว (ค่าแรงรวมในรายการที่เกี่ยวข้อง)"
        ln = {"group": group, "desc": desc, "net": net, "waste": waste,
              "qty": qty, "unit": unit, "mat": round(float(mat), 2),
              "lab": round(float(lab), 2), "mat_key": mat_key,
              "lab_code": lab_code, "basis": basis, "ref": ref,
              "note": note, "missing": missing}
        ln["mat_total"] = round(qty * ln["mat"], 2)
        ln["lab_total"] = round(qty * ln["lab"], 2)
        ln["total"] = round(ln["mat_total"] + ln["lab_total"], 2)
        self.lines.append(ln)
        return ln


OWN_LAB = "ค่าแรง: "                  # the key of a labour price with no ว480 code
LAB_ONLY = ("ค่าแรง", "งานขุดดิน", "งานถมดิน", "ทำความสะอาด", "ตัดกระเบื้อง", "ถางป่า", "วางผังอาคาร")
MAT_ONLY = ("ไม้ค้ำยัน", "ลวดผูกเหล็ก")


def one_sided(desc, unit, ref) -> str | None:
    """«lab» / «mat» for a line that is one side by nature, else None (both)."""
    d = str(desc or "")
    if "ใช้ดินที่ขุด" in d:
        return "none"                                 # the dug soil back: no material, labour in the dig
    if d.startswith(LAB_ONLY):
        return "lab"
    if d.startswith(MAT_ONLY) or "ค่าแรงรวม" in str(ref or "") or "ค่าแรงอยู่" in str(ref or ""):
        return "mat"
    if unit == "แผ่น" and ("กระเบื้อง" in d or d.startswith("ครอบ")):
        return "mat"                                  # sheets / caps: labour in «ค่าแรงมุง…»
    return None


#: Recipe item names that mean a price-list key under another name.
ALIASES = {"เหล็กเสริม RB Ø 6 มม.": "RB6", "เหล็กเสริม RB Ø 9 มม.": "RB9",
           "ตะปู": "ตะปูตอกไม้ 3\"", "น้ำผสมคอนกรีต": None}
#: A material the province's list seldom names, priced as the one that does
#: the same job when it has no price of its own: plaster is laid with the
#: mixed cement «สำหรับงานก่อ ฉาบ» (มอก. 80), the plaster admixture as the
#: masonry one.
FALLBACKS = {"ปูนซีเมนต์ผสม (Silica Cement)": "ปูนซีเมนต์ผสม (มอก. 80/2566)",
             "น้ำยาผสมปูนฉาบ": "น้ำยาผสมปูนก่อ"}


def _recipe_prices(rc, prices) -> tuple[dict, list]:
    """The price of every material of recipe ``rc`` as the bill uses it (aliases, fallbacks, formwork per m²)
    and the names whose price is far from its rough figure (left out, named)."""
    p = dict(prices)
    for name, key in ALIASES.items():
        if not p.get(name):
            p[name] = prices.get(key, 0.0) if key else 0.0164
    for name, key in FALLBACKS.items():
        if not p.get(name) and p.get(key):
            p[name] = p[key]
    # «ไม้แบบคิด 50 %» is formwork per m² (A·B·C formula).
    for it in rc["items"]:
        if it["name"].startswith("ไม้แบบ") and it["unit"] == "ตร.ม.":
            p.setdefault(it["name"], S.formwork_unit_price(prices))
    # a price far from its rough figure is a wrong row or unit (review 28 Dec: the half-brick wall at
    # 1,120 บาท/ตร.ม.) — left out and named, not multiplied into the wall
    from core import wanic_province as PV_
    odd = [it["name"] for it in rc["items"] if p.get(it["name"]) and not PV_.plausible(it["name"], float(p[it["name"]]))]
    for nm_ in odd:
        p[nm_] = 0.0
    return p, odd


def recipe_breakdown(code, prices) -> dict | None:
    """วัสดุมวลรวมต่อหน่วย (owner 28 Dec, the 2560/2569 tables «จำนวน … @ … บาท = … บาท»): every material of
    recipe ``code`` — quantity per unit of work, unit price, amount — and the total, for the แบ็กอัพชีต. A
    material with no price, or a price set aside as implausible, is named in ``flag`` and counts 0."""
    rc = RC.find(code)
    if rc is None:
        return None
    p, odd = _recipe_prices(rc, prices)
    rows, total = [], 0.0
    for it in rc["items"]:
        q = it.get("qty")
        pr = it.get("price", p.get(it["name"]))
        flag = ""
        if q is None:
            flag = "ตามผู้ผลิต (สูตรไม่กำหนดจำนวน)"
        elif it["name"] in odd:
            flag = "ราคาผิดปกติ (ตรวจหน่วย/รายการ) — ไม่นำมาคิด"
            pr = float(prices.get(it["name"]) or 0.0)
        elif not pr:
            flag = "ยังไม่มีราคา"
        amt = round(float(q) * float(pr), 2) if (q is not None and pr and not flag) else 0.0
        total += amt
        rows.append({"name": it["name"], "qty": q, "unit": it["unit"], "price": float(pr or 0.0),
                     "amount": amt, "flag": flag})
    return {"code": code, "name": rc["name"], "unit": rc["unit"], "group": rc.get("group", ""),
            "page": rc.get("page"), "rows": rows, "total": round(total, 2)}


def recipe_price(code, prices) -> tuple[float, str]:
    rc = RC.find(code)
    if rc is None:
        return 0.0, f"ไม่พบสูตร {code}"
    p, odd = _recipe_prices(rc, prices)
    cost, missing = RC.unit_cost(rc, p)
    note = ("ราคาผิดปกติ (ตรวจหน่วย/รายการ): " + ", ".join(odd[:3]) + " · ") if odd else ""
    if missing:
        note += "ยังไม่มีราคา: " + ", ".join(missing[:3]) + \
            (" …" if len(missing) > 3 else "")
    return cost, note


def _area3(poly) -> float:
    nx = ny = nz = 0.0
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)


def _perimeter(fam, params) -> float:
    outer, _holes = P.profile_outline(fam, params)
    return sum(math.hypot(outer[i][0] - outer[i - 1][0],
                          outer[i][1] - outer[i - 1][1])
               for i in range(len(outer)))


# ---------------------------------------------------------------------------

def priced(data) -> dict:
    """The bill as the user sees and sends it: every price 0 until the
    province is chosen (ราคากลางต้องเป็นของจังหวัดที่ก่อสร้าง); each line says
    what it still lacks (``missing``), the totals how many lack a price."""
    return compute(data, gate=True)


def missing_lines(result) -> list:
    """The lines with no price yet, the BOQ shows them orange."""
    return [ln for ln in (result or {}).get("lines") or [] if ln.get("missing")]


#: a bill line's layer(s) (core.wanic_building.VIEW_KINDS) by its words: (words, kinds) — the first that matches
_LINE_KINDS = [
    (("โรงจอดรถ",), ("carport",)),                       # the car port's own lines (wanic_carport)
    (("โดมคลุม", "ค่ายมวย"), ("dome", "boxing")),         # the dome's and the boxing camp's own lines
    (("ลวดผูกเหล็ก", "เหล็กเสริม DB", "เหล็กเสริม RB"), None),          # already the shown members' bars
    (("หน้าบ้าน",), ("porch_step", "porch_rail")),
    (("เสาเข็ม",), ("pile", "footing")),
    (("— ฐานราก", "ฐานราก", "ก้นหลุม", "ถมดินคืน"), ("footing",)),
    (("เสาตอม่อ",), ("stump",)),
    (("คานคอดิน",), ("ground_beam",)),
    (("— คานชั้นบน", "— คานหลังคา", "คานอิสระ"), ("beam",)),
    (("— เสา", "เสา (เขียนอิสระ)"), ("column",)),
    (("ท้องพื้น",), ("slab",)),
    (("— พื้น", "พื้นวางบนดิน", "พื้นชั้นบน", "พื้นสำเร็จรูป"), ("slab",)),
    (("ผิวบันได",), ("stair_finish",)),
    (("ฝ้าหลุม",), ("coffer",)),
    (("ไฟ LED เส้น",), ("led_cove",)),
    (("ราวบันได",), ("stair_rail", "stair")),
    (("บันได",), ("stair", "stair_beam", "stair_post")),
    (("ช่องระบายอากาศฝ้าชายคา",), ("soffit_vent",)),
    (("ฝ้าชายคา",), ("soffit", "soffit_frame")),
    (("ฝ้า",), ("ceiling", "ceiling_frame")),
    (("โครงหลังคา", "ทาสีกันสนิมโครงหลังคา", "ประกับ"), ("rafter", "purlin", "ridge", "hip", "valley",
                                                          "wallplate", "tiebeam", "fishplate", "postcap")),
    (("เพลทหัวดั้ง",), ("postcap", "post")),
    (("เพลทหัวเสา", "J-bolt"), ("headplate",)),
    (("เสาเอ็นผนังหน้าจั่ว", "เสาเอ็นผนังปลายเพิง", "เสาเอ็นผนังใต้หลังคา"), ("gable", "gable_board", "infill")),
    (("ครอบ",), ("cap",)),
    (("มุง", "กระเบื้องคอนกรีต", "เมทัลชีท", "หลังคาเพิ่มเติม"), ("tiles", "skin", "sheet")),
    (("รางน้ำ",), ("eave_gutter", "gutter")),
    (("ท่อลงน้ำ",), ("downspout",)),
    (("เชิงชาย", "ปิดนก", "ปั้นลม"), ("fascia",)),
    (("ผนัง",), ("wall",)),
    (("ฉาบปูน", "ทาสี"), ("plaster",)),
    (("กระเบื้อง", "ปูพื้น"), ("slab", "plaster")),
    (("ประตู", "หน้าต่าง", "ช่องแสง"), ("opening",)),
    (("ดวงโคม", "หลอด"), ("light",)),
    (("โคมไฟติดผนังภายนอก",), ("light_out",)),
    (("สวิตช์", "เต้ารับ"), ("outlet",)),
    (("สาย IEC", "ท่อร้อยสาย", "กิ๊บจับท่อ", "กล่องพักสาย", "บ็อกลอย", "กล่องแปดเหลี่ยม", "ท่ออ่อนร้อยสาย",
      "รางเดินสาย", "คอนเนคเตอร์ท่อ"), ("conduit", "outlet", "light")),
    (("ตู้ควบคุม", "เบรกเกอร์"), ("panel",)),
    (("หลักดิน",), ("ground_rod",)),
    (("มาตรวัดน้ำ",), ("meter", "pipe_supply")),
    (("ก๊อกสนาม",), ("tap",)),
    (("ท่อประปา", "ประตูน้ำ"), ("pipe_supply", "fixture")),
    (("ท่อระบายน้ำ", "เจาะ/เชื่อมต่อท่อ"), ("drain_pipe",)),
    (("บ่อพัก",), ("manhole",)),
    (("ถังบำบัด",), ("septic",)),
    (("ทางเท้า",), ("walkway",)),
    (("ปรับอากาศ", "คอยล์"), ("ac",)),
    (("รั้ว",), ("fence", "gate")),
]

#: the concrete members (a formwork material line stays while one of them shows)
_CONCRETE = ("footing", "stump", "column", "ground_beam", "beam", "slab", "stair", "stair_beam")


def line_shown(ln, view) -> bool:
    """BOQ ตามโมเดล (owner, 4 Dec «แสดงเฉพาะปริมาณงานที่มีในโมเดลเท่านั้น … ที่ซ่อนแล้วไม่ให้แสดง»): is the line's
    member in the model and shown? General lines (site preparation, cleaning …) always stay."""
    if ln.get("cat") in (1, 15):
        return True
    if ln.get("furniture"):
        return "furniture" in view or "fixture" in view
    d = str(ln.get("desc") or "")
    if d.startswith("วัสดุไม้แบบ") or d.startswith("ไม้แบบ") and "—" not in d:
        return any(k in view for k in _CONCRETE)
    if ln.get("cat") == 11 and not any(w in d for w in ("ท่อประปา", "ประตูน้ำ", "มาตรวัดน้ำ", "ก๊อกสนาม")):
        return "fixture" in view
    for words, kinds in _LINE_KINDS:
        if any(w in d for w in words):
            return True if kinds is None else any(k in view for k in kinds)
    return True


class _RoofPart:
    """A bill whose lines carry the roof's name (หลังคาสูง / หลังคาต่ำ) — the price stays the material's."""

    def __init__(self, bill, label):
        self.bill, self.label = bill, label

    def add(self, group, desc, *a, **k):
        if not self.label:
            return self.bill.add(group, desc, *a, **k)
        if not k.get("mat_key") and k.get("mat") is None and not k.get("lab_code"):
            k["mat_key"] = desc
        return self.bill.add(group, f"{desc} · {self.label}", *a, **k)


def compute(data, gate: bool = False) -> dict:
    """``{"lines", "groups", "totals", "rebar", "notes"}`` for the plan.
    ``gate``: no province chosen → no material price and no labour rate."""
    E = B.elements(data)
    s, lib, H, n = E["settings"], E["lib"], E["H"], E["n"]
    o = options_of(data)
    prices, labour = prices_of(data), labour_of(data)
    dig_off = max(float(o.get("dig_offset") or 0.0), 0.0)

    def _exc(w_, l_, dd_):
        """One pit: the rule of หลักเกณฑ์ 4.1 ข้อ 1, or the user's own allowance each side (BOQ option)."""
        if dig_off > 0:
            v_ = (w_ + 2 * dig_off) * (l_ + 2 * dig_off) * dd_
            return v_, v_, f"เผื่อด้านข้างตามที่กำหนด {dig_off:.2f} ม."
        return S.excavation(w_, l_, dd_)
    zero = gate and not str((data or {}).get("province") or "")
    if zero:
        prices = S.empty_prices()
        labour = {k: 0.0 for k in labour}
    bill = _Bill(prices, labour, zero)
    need: dict[str, str] = {}

    used: dict = {}                                     # the recipes priced into this bill (แบ็กอัพชีต)

    def rprice(code, prices_):
        used.setdefault(code, prices_)
        rc = RC.find(code)
        for it in (rc or {}).get("items", []):
            if "price" not in it:
                need.setdefault(it["name"], it["unit"])
        return recipe_price(code, prices_)
    notes = []
    rebar: dict[str, float] = {}

    # BOQ ตามโมเดล (owner, 4 Dec): with ``data["_view"]`` (the layers present and shown) only those members'
    # bars count — each bar is booked to the member being billed (``cur``)
    view = (data or {}).get("_view")
    view = None if view is None else set(view)
    cur = {"k": None}
    rebar_by: dict = {}
    # แบ็กอัพชีต (owner 26 Dec): every member as measured — where it is, how, how much — booked as the BOQ
    # is, so the sheet and the bill are the same numbers (wanic_backup prints and checks them)
    backup: list = []
    _gx, _gy = _grid_axes(E)

    def bk(sec, item, where, how, qty, unit, line, **dims):
        backup.append({"sec": sec, "item": item, "where": where, "how": how,
                       "qty": float(qty), "unit": unit, "line": line, "dims": dims})

    _book = bk                     # the roof's own code uses the name «bk» for a bolt weight

    def at(x, y):
        return _grid_at(_gx, _gy, x, y)

    def rb(label, size, n, piece):
        """A set of bars of the last member booked: ``n`` pieces ``piece`` m long (the BOQ's own count)."""
        if backup and n and piece > 0:
            backup[-1].setdefault("bars", []).append({"label": label, "size": size, "n": int(n),
                                                      "len": float(piece)})

    def bars(size_len):
        for size, length in size_len:
            if view is not None and cur["k"] is not None and cur["k"] not in view:
                continue
            rebar[size] = rebar.get(size, 0.0) + length
            rebar_by.setdefault(cur["k"], {})
            rebar_by[cur["k"]][size] = rebar_by[cur["k"]].get(size, 0.0) + length

    from core import wanic_dome as DM_q
    from core import wanic_boxing as BX_q
    if not n and not DM_q.enabled(data) and not BX_q.enabled(data):              # a dome alone (owner 28 Dec) has no rooms: billed all the same
        return {"lines": [], "groups": [], "totals": _totals([]),
                "rebar": {}, "need": {}, "notes": ["ยังไม่มีห้องในแปลน"],
                "province": str((data or {}).get("province") or ""),
                "price_month": str((data or {}).get("price_month") or ""),
                "price_ref": price_ref(str((data or {}).get("province") or ""),
                                       str((data or {}).get("price_month")
                                           or ""))}

    form_price = S.formwork_unit_price(prices)
    multi = n > 1
    conc_lab = ("1.7b" if multi else "1.7a") if o["ready_mix"] else \
        ("1.6.2b" if multi else "1.6.2a")
    conc_mat = prices.get(CONCRETE, 0.0) if o["ready_mix"] else \
        rprice("2.3", prices)[0]
    conc_desc = "คอนกรีตโครงสร้าง " + ("ผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)" if
                                       o["ready_mix"] else "ค.4 (ผสมเอง)")
    form_total = [0.0]

    def concrete(group, what, vol, basis):
        bill.add(group, f"{conc_desc} — {what}", vol, "ลบ.ม.",
                 mat=conc_mat, lab_code=conc_lab, basis=basis,
                 ref="หลักเกณฑ์ 4.1 ข้อ 2.3 · ว480 " + conc_lab[:3])

    def formwork(group, what, area, basis):
        form_total[0] += area
        return bill.add(group, f"ไม้แบบหล่อคอนกรีต — {what}", area, "ตร.ม.",
                        mat=form_price, lab_code="1.8.1b", basis=basis,
                        ref="หลักเกณฑ์ 4.1 ข้อ 3.1.1 A(0.133)+B(0.774)+C(0.25)"
                            " · ว480 1.8.1")

    def props(group, what, count, basis):
        bill.add(group, f"ไม้ค้ำยัน — {what}", math.ceil(count - 1e-9), "ต้น",     # whole posts (review 23 Dec)
                 mat_key=S.PROP_NAME, basis=basis,
                 ref="หลักเกณฑ์ 4.1 ข้อ 3.1.2–3.1.3 (1.5 ท่อน)",
                 note="ค่าแรงรวมในงานไม้แบบ")

    # --- 1. Earthwork and footings ----------------------------------------
    cur["k"] = "footing"
    g = "earth"
    by_mark: dict[str, int] = {}
    for e in E["footings"]:
        by_mark[e["mark"]] = by_mark.get(e["mark"], 0) + 1
    exc_net = exc_tot = 0.0
    exc_basis, sand = [], 0.0
    lean = conc_f = form_f = 0.0
    deepest = 0.0
    f_basis, pile_n = [], {}
    for mark, cnt in by_mark.items():
        f = lib[mark]
        w, l, t = float(f["w"]), float(f["l"]), float(f["t"])
        depth = float(f["depth"])
        deepest = max(deepest, depth)
        dig_depth = depth if depth <= S.EXCAVATION_DEEP else \
            depth + float(f.get("sand") or 0) + float(f.get("lean") or 0)
        net, tot, how = _exc(w, l, dig_depth)
        exc_net += net * cnt
        exc_tot += tot * cnt
        exc_basis.append(f"{mark}: {w:g}×{l:g}×{dig_depth:g} × {cnt} ({how})")
        sand += w * l * float(f.get("sand") or 0) * cnt
        lean += w * l * float(f.get("lean") or 0) * cnt
        conc_f += w * l * t * cnt
        form_f += 2 * (w + l) * t * cnt
        f_basis.append(f"{mark}: {w:g}×{l:g}×{t:g} × {cnt}")
        sp = S.parse_bar(f.get("bars", ""))
        if sp and sp[2]:
            _n, size, spc = sp
            from core import wanic_rc as RC_                # the calc book's and the drawings' count
            nx, ny = RC_.mesh_count(l, spc), RC_.mesh_count(w, spc)
            bars([(size, (nx * w + ny * l) * cnt)])
        for k_, (lab_, n_, size_, len_) in _footing_more(f).items():
            bars([(size_, n_ * len_ * cnt)])
        if int(f.get("piles") or 0) > 0:
            pile_n[mark] = pile_n.get(mark, 0) + int(f["piles"]) * cnt
    for e in E["footings"]:
        f = lib[e["mark"]]
        w, l, t = float(f["w"]), float(f["l"]), float(f["t"])
        depth = float(f["depth"])
        dig_depth = depth if depth <= S.EXCAVATION_DEEP else \
            depth + float(f.get("sand") or 0) + float(f.get("lean") or 0)
        net, tot, how = _exc(w, l, dig_depth)
        wh = at(e["x"], e["y"]) if not e.get("nodes") else " + ".join(at(*nd) for nd in e["nodes"])
        fd = dict(w=w, l=l, t=t, depth=dig_depth, sand=float(f.get("sand") or 0), lean=float(f.get("lean") or 0),
                  piles=int(f.get("piles") or 0), pile_len=float(f.get("pile_len") or 0))
        if fd["piles"] > 0:                       # ผังเข็ม: ระยะห่างและระยะถึงขอบ (owner 26 Dec, the reference card)
            pts_ = B.pile_points(f, 0.0, 0.0)
            pb_ = float(f.get("pile_b") or 0.18)
            sp_min = min((math.dist(a_, b_) for i_, a_ in enumerate(pts_) for b_ in pts_[i_ + 1:]), default=0.0)
            ed_min = min((min(w / 2 - abs(px), l / 2 - abs(py)) for px, py in pts_), default=0.0)
            need_s, need_e = 3 * pb_, B.pile_edge(pb_) - pb_ / 2
            fd.update(pile_b=pb_, pile_xy=pts_, pile_s=sp_min, pile_edge=ed_min,
                      pile_check=(f"ผังเข็ม: เข็ม {pb_:g} ม. · " + (
                          f"ระยะห่างน้อยสุด {sp_min:.3f} ม. (เกณฑ์ ≥ 3D = {need_s:.3f}) · " if len(pts_) > 1 else
                          "เข็มเดี่ยวกลางฐาน · ")
                          + f"ศูนย์เข็มถึงขอบฐานน้อยสุด {ed_min:.3f} ม. "
                          + ("✓ ผ่านเกณฑ์" if (len(pts_) < 2 or sp_min >= need_s - 1e-6) and ed_min >= need_e - 1e-6
                             else "✘ ตรวจสอบ")))
        if int(f.get("piles") or 0) > 0:
            bk("pile", e["mark"], wh, f"{int(f['piles'])} ต้น/ฐาน · ยาว {float(f['pile_len']):g} ม.",
               int(f["piles"]), "ต้น", "เสาเข็ม", **fd)
        bk("dig", e["mark"], wh, f"{w:g}×{l:g}×{dig_depth:g} ({how})",
           net if depth <= S.EXCAVATION_DEEP else tot, "ลบ.ม.", "งานขุดดินฐานราก", **fd)
        if float(f.get("sand") or 0):
            bk("sand", e["mark"], wh, f"{w:g}×{l:g}×{float(f['sand']):g}", w * l * float(f["sand"]), "ลบ.ม.",
               "ทรายรองก้นหลุม", **fd)
        if float(f.get("lean") or 0):
            bk("lean", e["mark"], wh, f"{w:g}×{l:g}×{float(f['lean']):g}", w * l * float(f["lean"]), "ลบ.ม.",
               "คอนกรีตหยาบรองก้นหลุม", **fd)
        bk("footing", e["mark"], wh, f"{w:g}×{l:g}×{t:g}", w * l * t, "ลบ.ม.", "— ฐานราก", **fd)
        sp_ = S.parse_bar(f.get("bars", ""))
        if sp_ and sp_[2]:
            from core import wanic_rc as RC_
            rb("เหล็กวางตามแนวกว้าง", sp_[1], RC_.mesh_count(l, sp_[2]), w)
            rb("เหล็กวางตามแนวยาว", sp_[1], RC_.mesh_count(w, sp_[2]), l)
        for k_, (lab_, n_, size_, len_) in _footing_more(f).items():
            rb(lab_, size_, n_, len_)
        bk("footing_form", e["mark"], wh, f"2×({w:g}+{l:g})×{t:g}", 2 * (w + l) * t, "ตร.ม.",
           "ไม้แบบหล่อคอนกรีต — ฐานราก", **fd)
    code = S.excavation_labour_code(exc_tot, deepest)
    shallow = deepest <= S.EXCAVATION_DEEP and not dig_off
    exc = bill.add(g, "งานขุดดินฐานราก", exc_net if shallow else exc_tot,
                   "ลบ.ม.", waste=S.EXCAVATION_WASTE if shallow else 0.0,
                   lab_code=code, basis="; ".join(exc_basis),
                   ref="หลักเกณฑ์ 4.1 ข้อ 1 (ลึก ≤ 2 ม. เผื่อ 30% / ลึกเกิน "
                       "2 ม. เผื่อข้างละ 0.50 ม.) · ว480 1.3.1")
    gl = float(E.get("GL", 0.0))
    stump_below = sum(float(lib[e["mark"]]["b"]) * float(lib[e["mark"]]["h"])
                      * max(min(e["z1"], gl) - e["z0"], 0.0) for e in E["stumps"])
    if exc:
        bill.add(g, "งานถมดินคืน (ใช้ดินที่ขุด)",
                 exc["qty"] - conc_f - stump_below, "ลบ.ม.",
                 basis=f"ดินขุด {exc['qty']:.2f} − ฐานราก {conc_f:.2f} − "
                       f"เสาตอม่อ {stump_below:.2f}",
                 ref="หลักเกณฑ์ 4.1 ข้อ 1 (การถมคืน)",
                 note="ค่าแรงรวมใน ว480 1.3 (ขุดหลุมฐานรากและถมคืน)")
        # แบ็กอัพชีต (owner 27 Dec «มีงานถมดินคืนหรือไม่ หาไม่เจอ»): each hole — its dug soil as the bill
        # books it, less the footing — then each stump's part below the ground, as the line above
        base = exc_net if shallow else exc_tot
        ratio = exc["qty"] / base if base > 1e-9 else 1.0
        fill_line = "งานถมดินคืน (ใช้ดินที่ขุด)"
        for e in E["footings"]:
            f = lib[e["mark"]]
            w, l, t = float(f["w"]), float(f["l"]), float(f["t"])
            depth = float(f["depth"])
            dd = depth if depth <= S.EXCAVATION_DEEP else depth + float(f.get("sand") or 0) + float(f.get("lean") or 0)
            n_, t_, _h = _exc(w, l, dd)
            dug = (n_ if shallow else t_) * ratio
            wh = at(e["x"], e["y"]) if not e.get("nodes") else " + ".join(at(*nd) for nd in e["nodes"])
            bk("fill", e["mark"], wh, f"ดินขุด {dug:.3f}" + (f" (รวมเผื่อ {(ratio - 1) * 100:.0f}%)" if ratio > 1 else "")
               + f" − ฐานราก {w:g}×{l:g}×{t:g} = {w * l * t:.3f}", dug - w * l * t, "ลบ.ม.", fill_line,
               w=w, l=l, t=t, depth=dd, dug=dug, ratio=ratio)
        for e in E["stumps"]:
            below = float(lib[e["mark"]]["b"]) * float(lib[e["mark"]]["h"]) * max(min(e["z1"], gl) - e["z0"], 0.0)
            if below > 1e-9:
                bk("fill", e["mark"], at(e["x"], e["y"]),
                   f"หักเสาตอม่อใต้ดิน {float(lib[e['mark']]['b']):g}×{float(lib[e['mark']]['h']):g}×"
                   f"{max(min(e['z1'], gl) - e['z0'], 0.0):.2f}", -below, "ลบ.ม.", fill_line, stump=True)
    for mark, cnt in pile_n.items():
        f = lib[mark]
        nm = f.get("pile_name") or f"เสาเข็ม {float(f['pile_b']):g}×{float(f['pile_b']):g}"
        # its own price key (16 Dec): the pile of that size and length is priced once in the price table
        bill.add(g, f"{nm} ยาว {float(f['pile_len']):g} ม. ({mark}{' · ' + f['pile'] if f.get('pile') else ''})",
                 cnt, "ต้น", mat_key=f"{nm} ยาว {float(f['pile_len']):g} ม.",
                 basis=f"{f['piles']} ต้น/ฐาน", ref="หลักเกณฑ์ 4.1 ข้อ 1",
                 note="ค่าแรงตอกเข็มตาม ว480 1.1–1.2 (ขึ้นกับจำนวน/พื้นที่)")
        # ตัดหัวเสาเข็ม (ตารางของ อ.โสภณ / ว480 1.2.1.15): every pile is cut to the footing's underside
        pb_ = float(f["pile_b"])
        bored = "เจาะ" in str(nm)
        spec_ = f"ศก. {pb_:.2f} ม." if bored else f"ขนาด {pb_:.2f} x {pb_:.2f} ม."
        cut_rate = W480.rate("1.2.1.15", spec_)
        bill.add(g, f"ตัดหัวเสาเข็ม {nm} ({mark})", cnt, "ต้น", lab=cut_rate, only="lab",
                 basis=f"{f['piles']} ต้น/ฐาน — ทุกต้นตัดหัวถึงระดับใต้ฐานราก",
                 ref=f"ว480 1.2.1.15 ตัดหัวเสาเข็มคอนกรีต — {'เสาเข็มเจาะ ' if bored else 'เสาเข็ม คอร. '}{spec_}",
                 note="ค่าแรงอย่างเดียว" + ("" if cut_rate else " · ไม่มีขนาดนี้ในบัญชี ว480 — กรอกค่าแรงเอง"))
    pile_all = sum(pile_n.values())
    pct_ = max(float(o.get("pile_test_pct") or 0.0), 0.0)
    if pile_all and pct_:
        n_test = int(math.ceil(pile_all * min(pct_, 100.0) / 100.0 - 1e-9))
        bill.add(g, "ทดสอบความสมบูรณ์เสาเข็ม (Seismic Integrity Test)", n_test, "ต้น",
                 mat_key="ทดสอบความสมบูรณ์เสาเข็ม (Seismic Integrity Test) ต่อต้น", only="mat",
                 basis=f"เสาเข็มทั้งหมด {pile_all} ต้น × {pct_:g}% (ตามที่ผู้ใช้กำหนด) ปัดขึ้น",
                 ref="ราคาผู้รับทดสอบ (ไม่มีในบัญชีค่าแรง ว480)")
    bill.add(g, "ทรายรองก้นหลุม (บดอัดด้วยแรงคน)", sand, "ลบ.ม.",
             waste=S.BEDDING_WASTE["ทราย"], mat_key="ทรายหยาบ",
             lab_code="1.5", basis="กว้าง×ยาว×หนาทราย × จำนวนฐาน",
             ref="หลักเกณฑ์ 4.1 ข้อ 2.1 (เผื่อ 25%) · ว480 1.5")
    lean_price, lean_note = rprice("1.1", prices)
    bill.add(g, "คอนกรีตหยาบรองก้นหลุม 1:3:5", lean, "ลบ.ม.",
             mat=lean_price, lab_code="1.6.1",
             basis="กว้าง×ยาว×หนา × จำนวนฐาน",
             ref="หลักเกณฑ์ 4.1 ข้อ 2.2 · สูตรวัสดุ 1.1 · ว480 1.6.1",
             note=lean_note)
    concrete(g, "ฐานราก", conc_f, "; ".join(f_basis))
    formwork(g, "ฐานราก", form_f, "2×(กว้าง+ยาว)×หนา × จำนวนฐาน")

    # --- 2. Stumps and columns --------------------------------------------
    g = "column"
    gb_h = float(lib["GB1"]["h"])
    from core import wanic_rc as RC_
    from core import wanic_seismic_detail as SD_
    seis_ = SD_.applies(data)                       # the column ties closer at the ends (seismic manual)
    for kind, rows, label in (("stump", E["stumps"], "เสาตอม่อ"),
                              ("column", E["columns"], "เสา")):
        cur["k"] = kind
        vol = area = 0.0
        basis = {}
        for e in rows:
            c = lib[e["mark"]]
            b, h = float(c["b"]), float(c["h"])
            height = e["z1"] - e["z0"]
            vol += b * h * height
            bk(kind, e["mark"], at(e["x"], e["y"]) + ("" if kind == "stump" else f" ชั้น {e['floor'] + 1}"),
               f"{b:g}×{h:g}×{height:.2f}", b * h * height, "ลบ.ม.", f"— {label}", b=b, h=h, H=height)
            if kind == "stump":
                clear = height - gb_h
            else:
                lvl = e["floor"] + 1
                above = [lib[bm["mark"]]["h"] for bm in E["beams"]
                         if bm["level"] == lvl and (
                             (abs(bm["p0"][0] - e["x"]) < 1e-6 and
                              abs(bm["p0"][1] - e["y"]) < 1e-6) or
                             (abs(bm["p1"][0] - e["x"]) < 1e-6 and
                              abs(bm["p1"][1] - e["y"]) < 1e-6))]
                clear = height - (max(above) if above else 0.0)
            area += 2 * (b + h) * max(clear, 0.0)
            key = (e["mark"], round(height, 3))
            basis[key] = basis.get(key, 0) + 1
            sp = S.parse_bar(c.get("main", ""))
            if sp and sp[0]:
                bars([(sp[1], sp[0] * height)])
                rb("เหล็กยืน", sp[1], sp[0], height)
                # การต่อทาบเหล็กแกน (ตารางของ อ.โสภณ, BOQ option): the bars lap the storey above — the top
                # storey's columns have none; the lap is the drawings' and the cutting list's R.lap_length
                if o.get("col_lap") and (kind == "stump" or e["floor"] < n - 1):
                    lp_ = RC_.lap_length(RC_.parse_bar(f"{sp[0]}-{sp[1]}"))
                    bars([(sp[1], sp[0] * lp_)])
                    rb(f"ระยะต่อทาบเหล็กยืน {lp_:.2f} ม.", sp[1], sp[0], lp_)
            tp = S.parse_bar(c.get("tie", ""))
            if tp and tp[2]:
                nt_ = RC_.column_tie_count(height, tp[2], True) if seis_ else S.bar_count(height, tp[2])
                bars([(tp[1], nt_ * 2 * (b + h))])
                rb(f"เหล็กปลอก @{tp[2]:g}", tp[1], nt_, 2 * (b + h))
        txt = "; ".join(f"{m}: {lib[m]['b']:g}×{lib[m]['h']:g}×{hh:g} × {k}"
                        for (m, hh), k in basis.items())
        concrete(g, label, vol, txt)
        formwork(g, label, area, "2×(กว้าง+ลึก)×ความสูงใต้ท้องคาน")

    # --- 3. Beams --------------------------------------------------------
    g = "beam"
    for which, title in (("ground", "คานคอดิน"), ("mid", "คานชั้นบน"),
                         ("roof", "คานหลังคา")):
        cur["k"] = "ground_beam" if which == "ground" else "beam"
        vol = area = soffit = sand_gb = 0.0
        basis = {}
        for e in E["beams"]:
            kind = "ground" if e["ground"] else "roof" if e["roof"] else "mid"
            if kind != which:
                continue
            bm = lib[e["mark"]]
            b, h = float(bm["b"]), float(bm["h"])
            L = math.hypot(e["p1"][0] - e["p0"][0], e["p1"][1] - e["p0"][1])
            c0_, c1_ = (B.tip_cut(E, lib, e, q_) for q_ in (e["p0"], e["p1"]))
            clear = max(L - (_col_half(E, lib, e["p0"], e["level"]) if c0_ is None else c0_) -
                        (_col_half(E, lib, e["p1"], e["level"]) if c1_ is None else c1_), 0.0)
            vol += b * h * clear
            basis[e["mark"]] = basis.get(e["mark"], 0.0) + clear
            bk({"ground": "ground_beam", "mid": "beam", "roof": "roof_beam"}[which], e["mark"],
               f"{at(*e['p0'])} → {at(*e['p1'])}" + {"ground": "", "mid": f" (รับพื้นชั้น {e['level'] + 1})",
                                                     "roof": " (ระดับหลังคา)"}[which],
               f"{b:g}×{h:g}× (ศูนย์–ศูนย์ {L:.2f} − ครึ่งเสา = {clear:.2f})", b * h * clear, "ลบ.ม.",
               f"— {title}", b=b, h=h, L=L, clear=clear)
            if kind == "ground":
                area += 2 * h * clear
                sand_gb += b * clear * float(o["gb_sand"])
            else:
                ta, tb = slab_t_sides(E, lib, e)
                area += (b + (h - ta) + (h - tb)) * clear
                soffit += clear
            for key_, lab_ in (("top", "เหล็กบน"), ("bot", "เหล็กล่าง"), ("web", "เหล็กข้าง")):
                sp = S.parse_bar(bm.get(key_, ""))      # «web»: เหล็กข้างรับแรงบิด
                if sp and sp[0]:
                    bars([(sp[1], sp[0] * L)])
                    rb(lab_, sp[1], sp[0], L)
            tp = S.parse_bar(bm.get("stir", ""))
            if tp and tp[2]:
                from core import wanic_rc as RC_            # the calc book's count: closer over 2h at the ends
                n_all = RC_.stirrup_count(clear, bm)
                bars([(tp[1], n_all * 2 * (b + h))])
                # ปลอกช่วงปลาย / ช่วงกลาง (ตารางของ อ.โสภณ): the same count, told apart — over 2h from each
                # support at the closer spacing, the rest at the spacing of the beam
                zone_, e_ = RC_.end_stirrups(bm)
                zone_ = min(zone_, clear / 3)
                n_end = min(2 * int(math.ceil(zone_ / e_ - 1e-9)), n_all)
                if n_end and n_end < n_all and e_ < tp[2] - 1e-9:
                    rb(f"เหล็กปลอกช่วงปลาย @{e_:g} (ช่วง 2h จากหัวเสา ทั้ง 2 ข้าง)", tp[1], n_end, 2 * (b + h))
                    rb(f"เหล็กปลอกช่วงกลาง @{tp[2]:g}", tp[1], n_all - n_end, 2 * (b + h))
                else:
                    rb(f"เหล็กปลอก @{tp[2]:g}", tp[1], n_all, 2 * (b + h))
            # เหล็กเสริมพิเศษ (ตารางของ อ.โสภณ; the typical beam detail): «top_x» over each support L/4 into
            # the span, «bot_x» at mid span stopping L/5 from the supports — when the beam's library has them
            for key_, lab_ in (("top_x", "เหล็กเสริมพิเศษบน เหนือหัวเสา (L/4 ทั้ง 2 ปลาย)"),
                               ("bot_x", "เหล็กเสริมพิเศษล่าง กลางช่วง (หยุดห่างหัวเสา L/5)")):
                xp = S.parse_bar(bm.get(key_, "") or "")
                if xp and xp[0]:
                    if key_ == "top_x":
                        n_x, len_x = 2 * xp[0], clear / 4 + (L - clear) / 2
                    else:
                        n_x, len_x = xp[0], clear * 0.6
                    bars([(xp[1], n_x * len_x)])
                    rb(lab_, xp[1], n_x, len_x)
        if not vol:
            continue
        txt = "; ".join(f"{m}: {lib[m]['b']:g}×{lib[m]['h']:g}× ยาวสุทธิ "
                        f"{L_:.2f} ม." for m, L_ in basis.items())
        if sand_gb:
            bill.add(g, f"ทรายรองใต้{title}", sand_gb, "ลบ.ม.",
                     waste=S.BEDDING_WASTE["ทราย"], mat_key="ทรายหยาบ",
                     lab_code="1.4", basis="กว้าง×ยาวสุทธิ×หนาทราย",
                     ref="หลักเกณฑ์ 4.1 ข้อ 2.1 (เผื่อ 25%) · ว480 1.4")
        concrete(g, title, vol, txt + " (ความยาวระหว่างหน้าเสา)")
        formwork(g, title, area,
                 "ข้าง 2×ลึก" if which == "ground"
                 else "ท้อง + ข้าง 2×(ลึก−หนาพื้น)")
        if soffit:
            props(g, title, soffit * S.PROPS_PER_M_BEAM,
                  f"ท้องคานยาว {soffit:.2f} ม. × 1.5")

    # --- 3b. เขียนแบบอิสระ: free beams and columns ----------------------
    from core import wanic_free as FR
    fr = FR.free_of(data)
    for key, g_, title in (("beams", "beam", "คานอิสระ / คานยื่น (เขียนอิสระ)"), ("columns", "column", "เสา (เขียนอิสระ)")):
        cur["k"] = "beam" if key == "beams" else "column"
        vol = area = 0.0
        txt = []
        for el in fr[key]:
            spec = FR.spec_of(el, lib, "B1" if key == "beams" else "C1")
            b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
            L = FR.length3(el["pts"]) if key == "beams" else float(el["z1"]) - float(el["z0"])
            vol += b * h * L
            area += (b + 2 * h if key == "beams" else 2 * (b + h)) * L
            txt.append(f"{el.get('mark')} {b:g}×{h:g}×{L:.2f}")
            if key == "beams":
                continue                               # the bars: FR.beam_bar_pieces below (= 3-D, cutting)
            main = [spec.get("main", "")]
            for t_ in main:
                sp = S.parse_bar(t_ or "")
                if sp and sp[0]:
                    bars([(sp[1], sp[0] * L)])
            tp = S.parse_bar(spec.get("tie", "") or "")
            if tp and tp[2]:
                bars([(tp[1], S.bar_count(L, tp[2]) * 2 * (b + h))])
        if key == "beams":
            bars([(f"{pc['bar'].kind}{pc['bar'].d}", pc["length"] * pc["count"])
                  for pc in FR.beam_bar_pieces(data)])
        if vol:
            concrete(g_, title, vol, "; ".join(txt) + " (ยาวตามแนวจริง) · สร้างเพิ่มเติม")
            formwork(g_, title, area, ("ท้อง + ข้าง 2 ด้าน" if key == "beams" else "รอบเสา") + " · สร้างเพิ่มเติม")
    # สร้างเพิ่มเติม (owner, 30 Nov): the roofs and footings added by hand — marked so in the bill
    aq = FR.added_quantities(data)
    cur["k"] = "footing"
    if aq["footings"]:
        bill.add("earth", "งานขุดดินฐานรากเพิ่มเติม", aq["ft_dig"], "ลบ.ม.", lab_code="1.3.1c",
                 basis=f"{aq['footings']} ฐาน (เผื่อข้างละ 0.15 ม.)", ref="ว480 1.1", note="สร้างเพิ่มเติม")
        concrete("earth", "ฐานรากเพิ่มเติม", aq["ft_conc"], f"{aq['footings']} ฐาน · สร้างเพิ่มเติม")
        formwork("earth", "ฐานรากเพิ่มเติม", aq["ft_form"], "ข้างฐาน · สร้างเพิ่มเติม")
        bars(aq["ft_bars"])
    if aq["roofs"]:
        bill.add("roof", f"หลังคาเพิ่มเติม {FR.ROOF_SHEET} พร้อมอุปกรณ์ยึด", aq["roof_area"], "ตร.ม.",
                 mat_key="หลังคาเมทัลชีท 0.35 มม.", basis="พื้นที่ตามความลาด", note="สร้างเพิ่มเติม")
        bill.add("roof", "แปหลังคาเพิ่มเติม เหล็กรูปพรรณ ทาสีกันสนิม", round(aq["purlin_kg"] * 1.05, 2), "กก.",
                 mat_key="เหล็กรูปพรรณ (ทั่วไป)", lab_code="1.11.1",
                 basis=f"แปยาวรวม {aq['purlin_m']:.2f} ม. (เผื่อ 5%)", ref="ว480 1.11.1", note="สร้างเพิ่มเติม")

    # --- 4. Slabs --------------------------------------------------------
    cur["k"] = "slab"
    g = "slab"
    slab_row: dict = {}
    ground_rows: list = []
    holes = B.holes_by_floor(E)                       # ช่องบันได: not cast, not tiled, no ceiling
    # the ground floor's slab on the ground beams (S2 «วางบนคาน») is cast with the upper ones: said so in the
    # heading (review 23 Dec: «พื้นชั้นบน» on a bill that held the ground floor's slab too)
    _g1 = any(e["floor"] == 0 and not (int(lib[e["mark"]].get("ground") or 0)) for e in E["slabs"])
    for ground, title in ((True, "พื้นวางบนดิน"),
                          (False, "พื้นวางบนคาน ชั้น 1 และพื้นชั้นบน" if _g1 else "พื้นชั้นบน")):
        vol = soffit = sand_s = 0.0
        basis = {}
        planks: dict = {}                             # พื้นสำเร็จรูป: mark → area
        dowels: dict = {}                             # mark → number of dowels
        for e in E["slabs"]:
            sl = lib[e["mark"]]
            on_ground = bool(int(sl.get("ground") or 0)) and e["floor"] == 0
            if on_ground != ground:
                continue
            if not ground and B.is_precast(sl):
                rm = e["room"]
                bw = float(lib[ROLE_beam(e["floor"], n)]["b"])
                area = max(float(rm["w"]) - bw, 0) * max(float(rm["d"]) - bw, 0)
                area = max(area - B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                              holes.get(e["floor"]) or []), 0.0)
                planks[e["mark"]] = planks.get(e["mark"], 0.0) + area
                vol += area * float(sl.get("topping") or 0.05)      # the cast-in-place topping only
                basis[e["mark"]] = basis.get(e["mark"], 0.0) + area
                sp = S.parse_bar(sl.get("bars", ""))
                if sp and sp[2]:
                    w_, d_ = float(rm["w"]), float(rm["d"])
                    bars([(sp[1], S.bar_count(d_, sp[2]) * w_ + S.bar_count(w_, sp[2]) * d_)])
                dw = S.parse_bar(sl.get("dowel", "") or "")
                if dw and dw[2]:                       # เหล็กหนวดกุ้ง: round the planks into the beams
                    w_, d_ = float(rm["w"]), float(rm["d"])
                    cnt = 2 * (S.bar_count(w_, dw[2]) + S.bar_count(d_, dw[2]))
                    bars([(dw[1], cnt * float(sl.get("dowel_L") or 1.50))])
                    dowels[e["mark"]] = dowels.get(e["mark"], 0) + cnt
                continue
            rm = e["room"]
            bw = float(lib[ROLE_beam(e["floor"], n)]["b"])
            area = max(float(rm["w"]) - bw, 0) * max(float(rm["d"]) - bw, 0)
            if e.get("cant_slab"):                    # พื้นยื่น: from the beam's face out, its full length
                dx_ = B.CANT_DIRS[rm["cant_slab"]][0]
                area = (max(float(rm["w"]) - bw / 2, 0) * float(rm["d"]) if dx_ else
                        float(rm["w"]) * max(float(rm["d"]) - bw / 2, 0))
            area = max(area - B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                          holes.get(e["floor"]) or []), 0.0)
            t = float(sl["t"])
            vol += area * t
            basis[e["mark"]] = basis.get(e["mark"], 0.0) + area
            bk("slab", e["mark"], f"{rm.get('name', '')} ชั้น {e['floor'] + 1}",
               f"({float(rm['w']):g}−{bw:g})×({float(rm['d']):g}−{bw:g}) = {area:.2f} ตร.ม. × {t:g}"
               + (" (พื้นยื่น/หักช่องเปิดแล้ว)" if e.get("cant_slab") else ""), area * t, "ลบ.ม.", f"— {title}",
               w=float(rm["w"]), d=float(rm["d"]), bw=bw, t=t, area=area)
            slab_row[id(e)] = backup[-1]
            if ground:
                ground_rows.append((e, area))
                sand_s += area * float(o["slab_sand"])
            else:
                soffit += area
            sp = S.parse_bar(sl.get("bars", ""))
            if sp and sp[2]:
                w_, d_ = float(rm["w"]), float(rm["d"])
                bars([(sp[1], S.bar_count(d_, sp[2]) * w_ +
                       S.bar_count(w_, sp[2]) * d_)])
                short_x = w_ <= d_
                rb(f"เหล็กล่าง @{sp[2]:g} แนวกว้าง ({'แนวสั้น' if short_x else 'แนวยาว'})", sp[1],
                   S.bar_count(d_, sp[2]), w_)
                rb(f"เหล็กล่าง @{sp[2]:g} แนวยาว ({'แนวยาว' if short_x else 'แนวสั้น'})", sp[1],
                   S.bar_count(w_, sp[2]), d_)
        if not vol:
            continue
        for m_, a_ in planks.items():
            nm = f"แผ่นพื้นคอนกรีตสำเร็จรูป ({m_}) วางบนคาน"
            bill.add(g, nm, a_, "ตร.ม.", mat_key=f"แผ่นพื้นสำเร็จรูป {m_} (ราคาผู้ผลิต รวมขนส่ง)",
                     basis="พื้นที่สุทธิระหว่างคาน (หักช่องเปิด)",
                     ref="ราคาผู้ผลิต · ค่าแรงวางแผ่นตามท้องตลาด")
            # the topping's wire mesh sits on mortar spacers (ลูกปูนหนุน) ~4 a square metre; the dowels
            bill.add(g, f"ลูกปูนหนุนเหล็กตะแกรง topping ({m_})", round(a_ * 4), "ลูก",
                     mat_key="ลูกปูนหนุนเหล็ก", basis=f"พื้นที่ {a_:.2f} ตร.ม. × 4 ลูก/ตร.ม.",
                     note="ตะแกรง " + str(lib[m_].get("bars", "RB6@0.20")) + " ใน topping หนา "
                          f"{float(lib[m_].get('topping') or 0.05) * 100:.0f} ซม.")
            if dowels.get(m_):
                bill.add(g, f"เหล็กหนวดกุ้ง {lib[m_].get('dowel')} ยาว {float(lib[m_].get('dowel_L') or 1.5):.2f} ม. "
                            f"({m_}) — เสียบในคานและทาบบน topping", dowels[m_], "เส้น",
                         basis="รวมในน้ำหนักเหล็กเสริม (หมวดเหล็กเสริม)", note="นับจำนวนเพื่อตรวจสอบ ไม่คิดราคาซ้ำ")
        txt = "; ".join(f"{m}: พื้นที่สุทธิ {a:.2f} ตร.ม. × หนา "
                        f"{(float(lib[m].get('topping') or 0.05) if B.is_precast(lib[m]) else float(lib[m]['t'])):g}"
                        + (" (topping บนพื้นสำเร็จรูป)" if B.is_precast(lib[m]) else "")
                        for m, a in basis.items())
        if sand_s:
            bill.add(g, "ทรายรองพื้น (บดอัดด้วยแรงคน)", sand_s, "ลบ.ม.",
                     waste=S.BEDDING_WASTE["ทราย"], mat_key="ทรายหยาบ",
                     lab_code="1.4", basis="พื้นที่พื้นสุทธิ × หนาทราย",
                     ref="หลักเกณฑ์ 4.1 ข้อ 2.1 (เผื่อ 25%) · ว480 1.4")
        concrete(g, title, vol, txt + " (พื้นที่ระหว่างคาน)")
        if soffit:
            formwork(g, title, soffit, "ท้องพื้นสุทธิ")
            props(g, title, soffit * S.PROPS_PER_M2_SLAB,
                  f"ท้องพื้น {soffit:.2f} ตร.ม. × 1.5")

    # เหล็กบนเหนือคาน (the slab detail: Ln/3 at an inner edge, Ln/4 hooked at an outer one) — the drawings',
    # the 3-D's and the cutting list's own pieces (R.slab_top_pieces), now in the bill too; with เหล็กคอม้า
    # the cranked bottom bars' extra length
    from core import wanic_rc as R_
    cur["k"] = "slab"
    bw_top = float(lib.get("B1", {}).get("b", 0.2))
    for sl_, _e, _n, Lin, hooked, bar_, cnt_ in R_.slab_top_pieces(E):
        len_ = Lin + bw_top / 2 + (R_.hook_90(bar_) if hooked else 0.0)
        size_ = f"{bar_.kind}{bar_.d}"
        bars([(size_, cnt_ * len_)])
        row_ = slab_row.get(id(sl_))
        if row_ is not None:
            row_.setdefault("bars", []).append({"label": "เหล็กบนเหนือคาน " + ("ริมนอก Ln/4 งอฉากลง" if hooked
                                                                            else "ต่อเนื่อง Ln/3"),
                                                "size": size_, "n": int(cnt_), "len": float(len_)})
    for bb in R_.slab_bent_bars(E):
        more = float(bb["len"]) - float(bb["L"])
        if more > 1e-9:
            size_ = f"{bb['bar'].kind}{bb['bar'].d}"
            bars([(size_, bb["nb"] * more)])
            row_ = slab_row.get(id(bb["sl"]))
            if row_ is not None:
                row_.setdefault("bars", []).append({"label": f"เหล็กคอม้า แนว {bb['axis'].upper()} (ยาวเพิ่มจากเหล็กตรง)",
                                                    "size": size_, "n": int(bb["nb"]), "len": more})
    # พลาสติกรองพื้น (ตารางของ อ.โสภณ «พลาสติก»): under every slab on the ground, over its sand bed
    if o.get("ground_plastic") and ground_rows:
        pa_ = sum(a_ for _e, a_ in ground_rows)
        bill.add("slab", "แผ่นพลาสติกรองพื้นกันความชื้น (PE) ใต้พื้นวางบนดิน", pa_, "ตร.ม.", waste=5.0,
                 mat_key="แผ่นพลาสติก PE กันความชื้น รองใต้พื้น (ต่อ ตร.ม.)", only="mat",
                 basis="พื้นที่พื้นวางบนดินสุทธิ (เผื่อทับซ้อนรอยต่อ 5%)",
                 ref="ตารางถอดแบบงานพื้น (พลาสติกรองพื้น) · ค่าแรงรวมในงานเทพื้น")
        for e_, a_ in ground_rows:
            rm_ = e_["room"]
            bk("plastic", e_["mark"], f"{rm_.get('name', '')} ชั้น {e_['floor'] + 1}", f"พื้นที่สุทธิ {a_:.2f} ตร.ม.",
               a_, "ตร.ม.", "แผ่นพลาสติกรองพื้นกันความชื้น (PE) ใต้พื้นวางบนดิน", area=a_)

    # --- 5. Stairs -------------------------------------------------------
    cur["k"] = "stair"
    g = "stair"
    vol = area = 0.0
    for e in E["stairs"]:
        lay = B.stair_layout(e["st"], s)
        w = lay["w"]
        ts = float(s["stair_t"])
        for fi, f in enumerate(lay["flights"]):
            nr, L, Hs = f["n"], f["L"], f["n"] * lay["R"]
            tl_ = B.landing_t(lay, ts)
            fill = dict(d=tl_ * 1000 if f["z0"] > 1e-6 else 0.0,           # as the 3D model: full at the
                        tl=0.0 if fi == len(lay["flights"]) - 1 else tl_ * 1000)  # landing joints
            sec = P.section_area("stair", dict(L=L * 1000, H=Hs * 1000, n=nr, t=ts * 1000, **fill))
            vol += sec * w
            _st = f"บันไดชั้น {e['floor'] + 1}"
            bk("stair", f"ช่วงบันไดที่ {fi + 1}", _st,
               f"หน้าตัด {sec:.4f} ตร.ม. × กว้าง {w:g} ({nr} ลูกตั้ง สูง {lay['R'] * 100:.1f} ซม. · "
               f"ลูกนอน {L / max(nr - 1, 1) * 100:.1f} ซม. · ท้องหนา {ts:g})", sec * w, "ลบ.ม.",
               f"{conc_desc} — บันได", n=nr, R=lay["R"], T=L / max(nr - 1, 1), w=w, t=ts, L=L, H=Hs,
               riser_a=nr * lay["R"] * w, tread_a=max(nr - 1, 0) * (L / max(nr - 1, 1)) * w)
            slope = math.hypot(L, Hs)
            area += slope * w + 2 * sec + nr * (Hs / nr) * w
        for ld in lay["landings"]:
            xs = [q[0] for q in ld["pts"]]
            ys = [q[1] for q in ld["pts"]]
            a_ = (max(xs) - min(xs)) * (max(ys) - min(ys))
            vol += a_ * B.landing_t(lay, ts)
            bk("stair", "ชานพัก", f"บันไดชั้น {e['floor'] + 1}",
               f"{max(xs) - min(xs):.2f} × {max(ys) - min(ys):.2f} = {a_:.2f} ตร.ม. × หนา {B.landing_t(lay, ts):g}",
               a_ * B.landing_t(lay, ts), "ลบ.ม.", f"{conc_desc} — บันได", landing=a_)
            area += a_ + 2 * (max(xs) - min(xs) + max(ys) - min(ys)) * ts
        z_ = e["floor"] * E["H"]
        for sb in B.stair_beams(e["st"], s, z_, B.stair_cols(E, e["floor"])):       # คานรับบันได SB1 / SB2
            Lb = math.dist(sb["p0"][:2], sb["p1"][:2])
            vol += sb["b"] * sb["h"] * Lb
            bk("stair", sb.get("mark", "คานรับบันได"), f"บันไดชั้น {e['floor'] + 1}",
               f"{sb['b']:g}×{sb['h']:g}×{Lb:.2f}", sb["b"] * sb["h"] * Lb, "ลบ.ม.", f"{conc_desc} — บันได")
            area += (sb["b"] + 2 * sb["h"]) * Lb
            bars([("DB12", 4 * Lb), ("RB6", S.bar_count(Lb, 0.15) * 2 * (sb["b"] + sb["h"]))])
            rb("เหล็กยืน", "DB12", 4, Lb)
            rb("เหล็กปลอก @0.15", "RB6", S.bar_count(Lb, 0.15), 2 * (sb["b"] + sb["h"]))
        for sp_ in B.stair_posts(e["st"], s, z_, B.stair_cols(E, e["floor"])):      # เสารับคานชานพัก
            Hp = sp_["p1"][2] - sp_["p0"][2]
            vol += sp_["b"] ** 2 * Hp
            bk("stair", "เสารับชานพัก", f"บันไดชั้น {e['floor'] + 1}",
               f"{sp_['b']:g}×{sp_['b']:g}×{Hp:.2f}", sp_["b"] ** 2 * Hp, "ลบ.ม.", f"{conc_desc} — บันได")
            area += 4 * sp_["b"] * Hp
            bars([("DB12", 4 * Hp), ("RB6", S.bar_count(Hp, 0.15) * 4 * sp_["b"])])
            rb("เหล็กยืน", "DB12", 4, Hp)
            rb("เหล็กปลอก @0.15", "RB6", S.bar_count(Hp, 0.15), 4 * sp_["b"])
    from core import wanic_stair as ST_
    _pcs = ST_.bar_pieces(data)
    bars([(f"{pc['bar'].kind}{pc['bar'].d}", pc["length"] * pc["count"]) for pc in _pcs])
    _srows = [r_ for r_ in backup if r_["sec"] == "stair"]   # แบ็กอัพ: the stair's bars on its flight / landing
    _flights = [r_ for r_ in _srows if r_["item"].startswith("ช่วงบันได")]
    _lands = [r_ for r_ in _srows if r_["item"] == "ชานพัก"]
    _per_stair = [len(B.stair_layout(e["st"], s)["flights"]) for e in E["stairs"]]
    _land_per = [len(B.stair_layout(e["st"], s)["landings"]) for e in E["stairs"]]
    for pc in _pcs:
        si = int(pc.get("stair") or 0)
        m_ = re.search(r"ช่วงที่ (\d+)", pc["label"])
        if m_:
            k_ = sum(_per_stair[:si]) + int(m_.group(1)) - 1
            tgt = _flights[k_] if k_ < len(_flights) else None
        else:
            k_ = sum(_land_per[:si])
            tgt = _lands[k_] if k_ < len(_lands) else (_srows[-1] if _srows else None)
        if tgt is not None:
            tgt.setdefault("bars", []).append({"label": pc["label"].split(" ช่วงที่")[0],
                                               "size": f"{pc['bar'].kind}{pc['bar'].d}",
                                               "n": int(pc["count"]), "len": float(pc["length"])})
    if vol:
        concrete(g, "บันได", vol, "พื้นที่หน้าตัดขั้นบันได × กว้าง + ชานพัก + คาน/เสารับบันได")
        formwork(g, "บันได", area, "ท้องบันได + ข้าง 2 ด้าน + ลูกตั้ง")
    outline = B.building_outline(E)
    # as the 3D: the rails stop at a column's face, no baluster inside a column (B.railing_members)

    def _cut(e_, a, b, up=0):
        return sum(math.dist(p[:2], q[:2]) for p, q in B.clear_of_boxes(a, b, B.col_boxes(E, e_["floor"] + up, 0.03)))

    def _slope(a, b):
        L2 = math.dist(a[:2], b[:2])
        return math.dist(a, b) / L2 if L2 > 1e-9 else 1.0
    rail = sum(_cut(e, a, b) * _slope(a, b) for e in E["stairs"]
               for a, b in B.stair_railing(e["st"], s, B.floor_bounds(E, e["floor"]))["rails"]) + sum(
        _cut(e, a, b, 1) for e in E["stairs"] if e["floor"] + 1 < E["n"]
        for a, b in B.well_railing(e["st"], s, outline, B.next_stairs_of(E, e["floor"] + 1)))
    if rail:                                          # ราวบันได as the standard plans
        posts = sum(1 for e in E["stairs"] for pp in B.stair_railing(e["st"], s, B.floor_bounds(E, e["floor"]))["posts"]
                    if not B._in_boxes(pp[0], B.col_boxes(E, e["floor"], 0.03)))
        bill.add(g, B.RAIL_TEXT, rail, "ม.", waste=5.0, mat_key="ราวบันไดไม้เนื้อแข็ง 2\"x4\"",
                 basis=f"ราวบันไดตามแนวลาด + ราวกันตกรอบช่องบันไดชั้นบน รวม {rail:.2f} ม. · "
                       f"ลูกกรงบันได {posts} ต้น (ทุกขั้น) สูง {B.RAIL_H:.2f} ม.",
                 ref="แบบมาตรฐานกรมโยธาธิการและผังเมือง (แบบขยายบันได)")

    # --- 6. Reinforcing bars by size --------------------------------------
    cur["k"] = None
    g = "rebar"
    total_kg = 0.0
    for size in sorted(rebar, key=lambda k: (k[:2], int(k[2:]))):
        length = rebar[size]
        kg = length * S.REBAR_KG_M[size]
        w = float(S.REBAR_WASTE[size])
        ln = bill.add(g, f"เหล็กเสริม {size}", kg, "กก.", waste=w,
                      mat_key=size,
                      lab=labour.get(S.rebar_labour_key(size), 0.0) / 1000.0,
                      lab_code=S.rebar_labour_key(size),
                      basis=f"ยาวรวม {length:.2f} ม. × {S.REBAR_KG_M[size]} "
                            f"กก./ม.",
                      ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w:g}%) · ว480 "
                          f"{S.rebar_labour_key(size)} (บาท/ตัน ÷ 1,000)")
        if ln:
            total_kg += ln["qty"]
    bill.add(g, "ลวดผูกเหล็ก", total_kg * S.TIE_WIRE_PER_TONNE / 1000.0,
             "กก.", mat_key="ลวดผูกเหล็ก",
             basis=f"เหล็กเสริมรวม {total_kg:,.2f} กก. × 30/1,000",
             ref="หลักเกณฑ์ 4.1 ข้อ 4 (30 กก./ตัน)",
             note="ค่าแรงรวมในงานผูกเหล็ก")

    # --- 7. Walls, plaster, wall tiles, paint ----------------------------
    g = "wall"
    col_b = float(lib["C1"]["b"])
    tiles: dict[str, float] = {}
    if s.get("walls"):
        wall_a = ext_face = int_face = 0.0
        by_type: dict = {}
        band_w = float(s.get("band", 0.10))
        for wl in E["walls"]:
            ops = sum(op_w * op_h for op_w, op_h, _sl in
                      (B.opening_size(op, s) for op in wl["openings"]))
            bh = float(lib[wl["beam"]]["h"])
            # a floor of precast planks sits on the beams: the wall stands that much shorter (owner, 1 Dec)
            pc_t = max((float(lib[e_["mark"]].get("t", 0.10)) for e_ in E["slabs"]
                        if e_["floor"] == wl["floor"] and B.is_precast(lib[e_["mark"]])), default=0.0)
            a = S.wall_area(wl["L"], col_b, H - pc_t, bh, ops)
            net = a
            if band_w > 0:
                for op in wl["openings"]:
                    ow, oh, sill = B.opening_size(op, s)
                    net -= band_w * B.band_length(
                        ow, oh, sill, op.get("type", "door") != "window",
                        band_w, H - bh)
                net = max(net, 0.0)
            wall_a += a
            sp = B.wall_spec(s, bool(wl["exterior"]))
            key = (bool(wl["exterior"]), sp["recipe"])
            by_type[key] = by_type.get(key, 0.0) + net
            _rc = RC.find(sp["recipe"])
            _side = "ผนังภายนอก" if wl["exterior"] else "ผนังภายใน"
            _ops = [B.opening_size(op, s) for op in wl["openings"]]
            _names = [str(op.get("style") or op.get("type") or "") for op in wl["openings"]]
            bk("wall", _side, f"{at(*wl['p0'])} → {at(*wl['p1'])} ชั้น {wl['floor'] + 1}",
               f"({wl['L']:.2f} − เสา {col_b:g}) × (สูง {H - pc_t:.2f} − คาน {bh:g})"
               + (f" − ช่องเปิด {', '.join(_names)} {ops:.2f} ตร.ม." if ops else "")
               + (f" − เสาเอ็น/ทับหลัง {a - net:.2f}" if a - net > 1e-6 else ""), net, "ตร.ม.",
               f"{_side} — " + (_rc["name"] if _rc else B.WALL_TYPES[sp["recipe"]][0]),
               L=float(wl["L"]), H=H - pc_t, col=col_b, beam=bh, ops=[(w_, h_, sl_) for w_, h_, sl_ in _ops],
               names=_names, band=band_w, net=net, gross=(float(wl["L"]) - col_b) * (H - pc_t - bh),
               ext=bool(wl["exterior"]))
            if wl["exterior"]:
                ext_face += a
                int_face += a
            else:
                int_face += 2 * a
        # Brick infill from the top ring beam up to the roof on gable ends
        # and the sides of a shed roof (outside plaster on one face).
        clad = B.cladding_quantities(data) if s.get("roof") in B.ROOF_TYPES else {"area": 0.0}
        if clad["area"]:
            # ปิดหน้าจั่วด้วยแผ่น (owner, 2 Dec): the boards and their frame — no brick infill then
            bill.add("roof", f"ปิดหน้าจั่ว {B.CLAD_BOARD}", round(clad["area"] * 1.05, 2), "ตร.ม.",
                     mat_key="แผ่นไฟเบอร์ซีเมนต์ 10 มม.", basis=f"พื้นที่หน้าจั่ว {clad['area']:.2f} ตร.ม. (เผื่อ 5%)",
                     ref="งานหลังคา")
            bill.add("roof", 'โครงเหล็กกล่อง 1"×2" × 1.2 มม. ปิดหน้าจั่ว ทาสีกันสนิม',
                     round(clad["frame_kg"] * 1.05, 2), "กก.", mat_key=S.TUBE_KEY, lab_code="1.11.1",
                     basis=f"ยาว {clad['frame_m']:.2f} ม. @0.60 ม. (เผื่อ 5%)", ref="ว480 1.11.1")
            lines_ = B.roof_lines(data)
            sl_a = sum(c["area"] for c in B.gable_cladding(lines_, s) if B.slat_gable(c, lines_, s))
            if sl_a > 0:                 # GW: the low gable's board under tan wood slats (27 Dec)
                bill.add("roof", f"ปิดหน้าจั่ว {B.CLAD_SLAT}", round(sl_a * 1.05, 2), "ตร.ม.",
                         mat_key="ระแนงไม้เทียม (ไฟเบอร์ซีเมนต์)", basis=f"หน้าจั่วหน้า {sl_a:.2f} ตร.ม. (เผื่อ 5%)",
                         ref="งานหลังคา")
            gg_ = B.gable_glass(data, lines_)
            if gg_:
                bill.add("roof", B.GLASS_TEXT, round(sum(g_["area"] for g_ in gg_), 2), "ตร.ม.",
                         mat_key="กระจกใส 6 มม. กรอบอลูมิเนียม", basis=f"{len(gg_)} ช่อง ใต้ปั้นลมจั่วใหญ่",
                         ref="งานหลังคา")
        if s.get("roof") in B.ROOF_TYPES and not clad["area"]:
            for inf in B.gable_infill(data):
                a = float(inf["area"])
                wall_a += a
                sp = B.wall_spec(s, True)
                key = (True, sp["recipe"])
                by_type[key] = by_type.get(key, 0.0) + a
                _rc = RC.find(sp["recipe"])
                bk("wall", "ผนังหน้าจั่ว", f"{at(*inf['p0'])} → {at(*inf['p1'])}",
                   "ใต้หลังคาเหนือคานหลังคา (พื้นที่ตามแนวลาดหลังคา)", a, "ตร.ม.",
                   "ผนังภายนอก — " + (_rc["name"] if _rc else B.WALL_TYPES[sp["recipe"]][0]), gable=True)
                ext_face += a
        # free walls (เขียนอิสระ, straight or curved): interior brick, plaster both faces
        from core import wanic_free as FR
        for wl in FR.free_of(data)["walls"]:
            hh = float(wl.get("h") or 0.0) or H - float(lib["B1"]["h"])
            a = FR.length2(wl["pts"]) * hh
            wall_a += a
            sp = B.wall_spec(s, bool(wl.get("exterior")))
            key = (bool(wl.get("exterior")), sp["recipe"])
            by_type[key] = by_type.get(key, 0.0) + a
            _rc = RC.find(sp["recipe"])
            _side = "ผนังภายนอก" if wl.get("exterior") else "ผนังภายใน"
            bk("wall", f"{_side} (เขียนอิสระ)", f"{at(*wl['pts'][0])} → {at(*wl['pts'][-1])}",
               f"ยาว {FR.length2(wl['pts']):.2f} × สูง {hh:.2f}", a, "ตร.ม.",
               f"{_side} — " + (_rc["name"] if _rc else B.WALL_TYPES[sp["recipe"]][0]))
            int_face += a if wl.get("exterior") else 2 * a
            ext_face += a if wl.get("exterior") else 0.0
        # Wall tiles inside rooms that have them (bathroom, kitchen …).
        # the same pieces the model lays (owner 25 Dec «ปริมาณงานที่ถอดแบบถูกต้องทุกชิ้น»): the clear room's
        # walls to the tiles' height, round the doors and under the windows
        from core import wanic_tiling as TL
        for e in B.room_slabs(E):
            rm = e["room"]
            fin = CAT.finish_of(rm, None, s)
            area = TL.wall_tile_area(E, rm, e["floor"], fin)
            if area > 0:
                tiles[fin["wall_tile"]] = tiles.get(fin["wall_tile"], 0.0) + area
                x0_, y0_, x1_, y1_ = B.room_inner(E, rm, e["floor"])
                per_ = 2 * ((x1_ - x0_) + (y1_ - y0_))
                th_ = TL.tile_height(E, fin)
                _rct = RC.find(fin["wall_tile"])
                bk("wall_tile", f"{rm.get('name') or 'ห้อง'} ชั้น {e['floor'] + 1}",
                   f"ห้องสุทธิ {x1_ - x0_:.2f} × {y1_ - y0_:.2f} ม.",
                   f"รอบห้อง {per_:.2f} × สูงบุ {th_:.2f} = {per_ * th_:.2f} − ช่องเปิด {per_ * th_ - area:.2f}",
                   area, "ตร.ม.", _rct["name"] if _rct else f"ผนังบุกระเบื้อง (สูตร {fin['wall_tile']})",
                   per=per_, th=th_, gross=per_ * th_, net=area, w=x1_ - x0_, d=y1_ - y0_)
        tile_a = sum(tiles.values())
        # เสาเอ็น–ทับหลัง ค.ส.ล. round every opening (4 sides; a door has
        # none at the floor), as the 3D band.
        band = float(s.get("band", 0.10))
        band_m = 0.0
        # เอ็นทับหลังแยกขนาด (ตารางถอดแบบของ อ.โสภณ: 0.10×0.10, 0.10×0.20, 0.15×0.20 …): the band is as
        # thick as the wall it is cast in — each opening's wall found by the opening itself
        ext_of = {id(op_): bool(wl_["exterior"]) for wl_ in E["walls"] for op_ in wl_["openings"]}
        band_by: dict = {}
        band_txt = ("(เสาเอ็นและคานทับหลังรอบประตู-หน้าต่าง และเอ็นทับหลังกลางผนัง)" if s.get("wall_bands")
                    else "(เสาเอ็นและคานทับหลังรอบประตู-หน้าต่าง)")
        if band > 0:
            for op in E["openings"]:
                above = "RB1" if op["floor"] == n - 1 else "B1"
                wh = H - float(lib[above]["h"])
                m_ = B.band_length(op["w"], op["h"], op["sill"], op["type"] != "window", band, wh)
                band_m += m_
                ext_ = ext_of.get(id(op.get("op")))
                t_ = (B.wall_spec(s, ext_)["t"] if ext_ is not None else
                      max(B.wall_spec(s, True)["t"], B.wall_spec(s, False)["t"]))
                band_by[round(float(t_), 3)] = band_by.get(round(float(t_), 3), 0.0) + m_
                if m_ > 0:
                    bk("lintel", str(op.get("op", {}).get("style") or op["type"]),
                       f"{at(float(op['op']['x']), float(op['op']['y']))} ชั้น {op['floor'] + 1}",
                       f"รอบช่อง {op['w']:.2f}×{op['h']:.2f} ม. ({'ประตู ไม่มีด้านพื้น' if op['type'] != 'window' else '4 ด้าน'})",
                       m_, "ม.", f"เอ็นทับหลัง ค.ส.ล. ขนาด {t_:.2f}×{band:.2f} ม. {band_txt}",
                       t=float(t_), band=band, w=float(op["w"]), h=float(op["h"]))
        # เอ็นทับหลังกลางผนัง (review 28 Dec): the full-length bands the out-of-plane check asks for, as the 3D
        if band > 0 and s.get("wall_bands"):
            half_ = float(lib["C1"]["b"]) / 2
            for wl_ in E["walls"]:
                ext_ = bool(wl_.get("exterior"))
                lv_ = B.mid_band_levels(s, ext_)
                if not lv_:
                    continue
                wh_ = H - float(lib[wl_["beam"]]["h"])
                ops_ = [(sd_, *B.opening_size(op_, s)) for sd_, op_ in B._openings_on(wl_["p0"], wl_["p1"], wl_["openings"])]
                m_ = sum(b_ - a_ for a_, b_, _z in B.mid_band_spans(float(wl_["L"]), half_, wh_, ops_, lv_, band))
                if m_ <= 0:
                    continue
                t_ = float(B.wall_spec(s, ext_)["t"])
                band_m += m_
                band_by[round(t_, 3)] = band_by.get(round(t_, 3), 0.0) + m_
                bk("lintel", "เอ็นทับหลังกลางผนัง", f"{at(*wl_['p0'])} → {at(*wl_['p1'])} ชั้น {wl_['floor'] + 1}",
                   f"ยาว {float(wl_['L']):.2f} ม. · ระดับ " + ", ".join(f"{z:.2f}" for z in lv_) + " ม. เว้นช่องเปิด",
                   m_, "ม.", f"เอ็นทับหลัง ค.ส.ล. ขนาด {t_:.2f}×{band:.2f} ม. {band_txt}",
                   t=t_, band=band, w=float(wl_["L"]), h=0.0)
        wall_a -= band_m * band
        for (ext, code), area in sorted(by_type.items(), key=lambda kv: not kv[0][0]):
            wp, wnote = rprice(code, prices)
            rc = RC.find(code)
            side = "ผนังภายนอก" if ext else "ผนังภายใน"
            bill.add(g, f"{side} — " + (rc["name"] if rc else B.WALL_TYPES[code][0]),
                     area, "ตร.ม.", mat=wp, lab_code=S.wall_labour_code(code),
                     basis="(ยาวศูนย์–ศูนย์เสา − กว้างเสา)×(สูงพื้นถึงพื้น − "
                           "ลึกคาน) − ช่องเปิด − เสาเอ็น/ทับหลัง",
                     ref=f"หลักเกณฑ์ 4.2 ข้อ 3.1 · สูตรวัสดุ {code}"
                         " · ว480 2.3.1", note=wnote)
        for t_, m_ in sorted(band_by.items()):
            full = t_ >= 0.15
            code = "4.2" if full else "4.1"
            bp_, bn_ = rprice(code, prices)
            bill.add(g, f"เอ็นทับหลัง ค.ส.ล. ขนาด {t_:.2f}×{band:.2f} ม. {band_txt}",
                     m_, "ม.", mat=bp_, lab_code="2.3.1f" if full else "2.3.1e",
                     basis=f"รอบช่องเปิดทั้ง 4 ด้าน (ประตูไม่มีด้านพื้น) · หนาเท่าผนัง {t_:.2f} ม. กว้าง {band:.2f} ม.",
                     ref=f"สูตรวัสดุ {code} · ว480 2.3.1", note=bn_)
        pp, pnote = rprice(o["plaster_recipe"], prices)
        bill.add(g, "ฉาบปูนเรียบ ผนังภายใน", int_face - tile_a, "ตร.ม.",
                 mat=pp, lab_code="2.3.1.2a",
                 basis="พื้นที่ผนังด้านภายในทุกด้าน − ส่วนที่บุกระเบื้อง",
                 ref=f"หลักเกณฑ์ 4.2 ข้อ 3.2 · สูตรวัสดุ "
                     f"{o['plaster_recipe']} · ว480 2.3.1.2", note=pnote)
        po = B.wall_spec(s, True)["po"]
        bill.add(g, f"ฉาบปูนเรียบ ผนังภายนอก (หนา {po * 100:g} ซม.)", ext_face,
                 "ตร.ม.", mat=pp * (po / 0.015 if po > 0 else 1.0),
                 lab_code="2.3.1.2b", basis="พื้นที่ผนังด้านนอกอาคาร",
                 ref=f"หลักเกณฑ์ 4.2 ข้อ 3.2 · สูตรวัสดุ "
                     f"{o['plaster_recipe']} · ว480 2.3.1.2", note=pnote)
        if tile_a:
            bp, bnote = rprice("7.1", prices)
            bill.add(g, "ฉาบปูนทรายรองพื้น (สำหรับบุกระเบื้องผนัง)", tile_a,
                     "ตร.ม.", mat=bp, lab_code="2.3.1.2d",
                     basis="เท่าพื้นที่บุกระเบื้อง",
                     ref="หลักเกณฑ์ 4.2 ข้อ 3.2 · สูตรวัสดุ 7.1 · ว480 2.3.1.2",
                     note=bnote)
            for code, area in tiles.items():
                rc = RC.find(code)
                name = rc["name"] if rc else f"ผนังบุกระเบื้อง (สูตร {code})"
                tp, tnote = rprice(code, prices)
                bill.add(g, name, area, "ตร.ม.", mat=tp,
                         lab_code=CAT.wall_tile_labour_code(name),
                         basis="ผนังรอบห้อง (ผิวฉาบถึงผิวฉาบ) × ความสูงบุ − ช่องเปิด (ตามชิ้นในโมเดล)",
                         ref=f"หลักเกณฑ์ 4.2 ข้อ 3.3 · สูตรวัสดุ {code} · "
                             "ว480 2.3.1.3", note=tnote)
        # ฉาบปูนโครงสร้าง เสา คาน ขอบช่องเปิด + จับเซี้ยม 3 ซม. (owner, 16 Dec)
        from core import wanic_arris as AR
        aq = AR.quantities(E, s, B)
        pi_ = B.wall_spec(s, False)["pi"] or 0.015
        for key, what, code in (("col_int", "เสา ค.ส.ล. ภายใน", "2.3.1.2c"),
                                ("col_ext", "เสา ค.ส.ล. ภายนอก", "2.3.1.2e"),
                                ("beam_int", "คาน ค.ส.ล. ภายใน", "2.3.1.2c"),
                                ("beam_ext", "คาน ค.ส.ล. ภายนอก", "2.3.1.2e")):
            ext_ = key.endswith("ext")
            bill.add(g, f"ฉาบปูนโครงสร้าง {what} (รวมงานขับเซี้ยม)", aq[key], "ตร.ม.",
                     mat=pp * ((po if ext_ else pi_) / 0.015), lab_code=code,
                     basis=("(4 × กว้างเสา − ส่วนที่ผนังชน) × (สูงเสา − ลึกคาน)" if key.startswith("col")
                            else "(ยาวผนัง − กว้างเสา) × ลึกคาน ทั้งสองด้านของผนัง"),
                     ref=f"ว480 2.3.1.2 ฉาบปูนโครงสร้าง (รวมงานขับเซี้ยม) · สูตรวัสดุ {o['plaster_recipe']}",
                     note=pnote)
        bill.add(g, "ฉาบปูนขอบช่องเปิด ประตู-หน้าต่าง (ข้างช่อง-หลังวงกบ รวมงานขับเซี้ยม)", aq["reveal"],
                 "ตร.ม.", mat=pp, lab_code="2.3.1.2c",
                 basis="เส้นรอบช่องเปิด (ประตูไม่มีด้านพื้น) × ความหนาผนังรวมปูนฉาบ",
                 ref=f"ว480 2.3.1.2 (รวมงานขับเซี้ยม) · สูตรวัสดุ {o['plaster_recipe']}", note=pnote)
        edge_mat, edge_txt, edge_basis = AR.edge_rate(s, prices, pp, pi_)
        for key, what in (("col_edge", "มุมเสา (จับเหลี่ยมเสา)"),
                          ("open_edge", "ขอบช่องเปิด ประตู-หน้าต่าง ทั้งสองด้านผนัง")):
            bill.add(g, f"จับเซี้ยม {what}: {edge_txt} กว้างด้านละ {AR.EDGE_W * 100:.0f} ซม.",
                     aq[key], "ม.", mat=edge_mat, only="mat", basis=edge_basis,
                     ref="ว480 2.3.1.2 — ค่าแรงรวมในฉาบปูนโครงสร้าง (รวมงานขับเซี้ยม)",
                     note="ค่าวัสดุอย่างเดียว (ค่าแรงรวมในฉาบปูนโครงสร้าง/ขอบช่องเปิด)")
        struct_int = aq["col_int"] + aq["beam_int"] + aq["reveal"]
        struct_ext = aq["col_ext"] + aq["beam_ext"]
        # วอลเปเปอร์ (ตารางถอดแบบงานสถาปัตย์ «งาน WallPaper»): the rooms named in the option, every wall round
        # the clear room up to the ceiling, round the doors and the windows (as the model's tiles are measured)
        from core import wanic_tiling as TL_
        wp_words = [w_.strip() for w_ in str(o.get("wallpaper_rooms") or "").split(",") if w_.strip()]
        wp_a = 0.0
        if wp_words:
            for e in B.room_slabs(E):
                rm = e["room"]
                if not str(rm.get("name") or "").startswith(tuple(wp_words)):
                    continue
                fin_ = CAT.finish_of(rm, None, s)
                if fin_.get("wall_tile") and float(fin_.get("tile_h") or 0) > 0:
                    continue                            # a tiled room has no wallpaper
                a_ = TL_.wall_tile_area(E, rm, e["floor"], {"wall_tile": "wallpaper", "tile_h": E["H"]})
                if a_ > 0:
                    wp_a += a_
                    bk("wallpaper", rm.get("name") or "ห้อง", f"ชั้น {e['floor'] + 1}",
                       "รอบห้องสุทธิ × สูงถึงฝ้า − ช่องเปิด", a_, "ตร.ม.", "ติดวอลเปเปอร์ผนัง (รวมกาวและรองพื้นกันชื้น)")
            bill.add(g, "ติดวอลเปเปอร์ผนัง (รวมกาวและรองพื้นกันชื้น)", wp_a, "ตร.ม.", waste=10.0,
                     mat_key="วอลเปเปอร์ (ต่อ ตร.ม.)",
                     basis="ห้อง: " + ", ".join(wp_words) + " — รอบห้องสุทธิ × สูงถึงฝ้า − ช่องเปิด (เผื่อต่อลาย 10%)",
                     ref="ตารางถอดแบบงานผนัง (งาน WallPaper) · ราคาผู้ขาย")
        if o.get("skim_coat"):
            sk_a = int_face - tile_a
            bill.add(g, "ฉาบผิวบาง (Skim Coat) ทับผิวฉาบภายใน", sk_a, "ตร.ม.", waste=5.0,
                     mat_key="ปูนฉาบผิวบาง Skim Coat (ต่อ ตร.ม.)",
                     basis="เท่าพื้นที่ฉาบเรียบผนังภายใน (หักส่วนที่บุกระเบื้อง)",
                     ref="ตารางถอดแบบงานผนัง (งานฉาบผิวบาง)")
        if o.get("chicken_wire"):
            cw_m = 0.0
            for wl in E["walls"]:
                bh_ = float(lib[wl["beam"]]["h"])
                hh_ = H - bh_
                faces = 2
                # two joints at the columns and one under the beam, on each plastered face
                cw_m += faces * (2 * hh_ + max(float(wl["L"]) - col_b, 0.0))
            bill.add(g, "ตะแกรงกรงไก่ กว้าง 0.20 ม. ที่รอยต่อผนังก่อกับเสา-คาน ค.ส.ล. (กันร้าว)", cw_m, "ม.",
                     waste=5.0, mat_key="ตะแกรงกรงไก่ กว้าง 0.20 ม. (ต่อ ม.)", only="mat",
                     basis="ทุกแนวผนัง 2 ด้าน: ข้างเสา 2 แนว × สูงใต้คาน + ใต้ท้องคาน ยาวสุทธิ",
                     ref="ตารางถอดแบบงานผนัง (เหล็กตะแกรงกรงไก่) · ค่าแรงรวมในงานฉาบ")
        if o["paint"]:
            # สีทาบ้าน (owner, 17 Dec «ทาสี … และคิดค่า Boq ด้วย ทุกหลัง»): each line names its colour, and the
            # band along the foot of the outside walls is its own line in its own colour
            from core import wanic_paint as PA
            sc = PA.scheme(s)
            plinth_a = 0.0
            if sc or s.get("minimal"):
                for wl in E["walls"]:
                    if wl["exterior"] and wl["floor"] == 0:
                        doors = sum(B.opening_size(op, s)[0] for op in wl["openings"]
                                    if op.get("type", "door") != "window")
                        plinth_a += max(0.0, wl["L"] - col_b - doors) * B.MINI_PLINTH
            plinth_a = min(plinth_a, ext_face)
            inn = f" สี{sc['inside_name']}" if sc else ""
            wall_n = f" สี{sc['wall_name']}" if sc else (" สีขาว" if s.get("minimal") else "")
            acc_n = sc["accent_name"] if sc else "เทาเข้ม"
            from_ = f" · โทนสี «{sc['name']}» ({sc['mood']}) ตามภาพบ้าน" if sc else ""
            bill.add(g, f"ทาสีน้ำอะครีลิค ภายใน{inn} (รองพื้น 1 + จริง 2 เที่ยว)",
                     int_face - tile_a + struct_int - wp_a, "ตร.ม.",
                     mat_key="สีน้ำอะครีลิค ภายใน (ต่อ ตร.ม.)",
                     lab_code="2.8.1a", basis="เท่าพื้นที่ฉาบเรียบภายใน + ฉาบโครงสร้างภายใน"
                     + (" − ผนังที่ติดวอลเปเปอร์" if wp_a else "") + from_
                     + paint_buy(int_face - tile_a + struct_int - wp_a),
                     ref="สูตรวัสดุ 10.2 · ว480 2.8.1")
            bill.add(g, f"ทาสีน้ำอะครีลิค ภายนอก{wall_n} (รองพื้น 1 + จริง 2 เที่ยว)",
                     ext_face + struct_ext - plinth_a, "ตร.ม.",
                     mat_key="สีน้ำอะครีลิค ภายนอก (ต่อ ตร.ม.)",
                     lab_code="2.8.1b", basis="เท่าพื้นที่ฉาบภายนอก + ฉาบโครงสร้างภายนอก"
                     + (" − แถบสีฐานผนัง" if plinth_a else "") + from_ + paint_buy(ext_face + struct_ext - plinth_a),
                     ref="สูตรวัสดุ 10.1 · ว480 2.8.1")
            if plinth_a > 0:
                bill.add(g, f"ทาสีน้ำอะครีลิค ภายนอก แถบสีฐานผนัง สี{acc_n} สูง {B.MINI_PLINTH:.2f} ม. "
                            "(รองพื้น 1 + จริง 2 เที่ยว)", plinth_a, "ตร.ม.",
                         mat_key="สีน้ำอะครีลิค ภายนอก (ต่อ ตร.ม.)", lab_code="2.8.1b",
                         basis=f"(ยาวผนังภายนอกชั้นล่าง − กว้างเสา − กว้างประตู) × {B.MINI_PLINTH:.2f} ม." + from_,
                         ref="สูตรวัสดุ 10.1 · ว480 2.8.1")

    # --- 8. Doors and windows: frame, leaves, hardware, glass ------------
    g = "opening"
    sets: dict[tuple, int] = {}
    for op in E["openings"]:
        code, _spec = CAT.opening_type(op["op"])
        key = (code, round(op["w"], 3), round(op["h"], 3))
        sets[key] = sets.get(key, 0) + 1
    for op in E["openings"]:                       # แบ็กอัพ: ประตู-หน้าต่างทีละช่อง ตามตำแหน่ง (owner 26 Dec)
        code, _spec = CAT.opening_type(op["op"])
        sp_ = CAT.OPENING_TYPES[code]
        w, h = round(op["w"], 3), round(op["h"], 3)
        tag = f"{code} {sp_['name']} {w:.2f}×{h:.2f} ม."
        bk("opening", code, f"{at(op['op'].get('x', 0.0), op['op'].get('y', 0.0))} ชั้น {op['floor'] + 1}",
           f"กว้าง {w:.2f} × สูง {h:.2f} = {w * h:.2f} ตร.ม. · ขอบรอบช่อง {2 * (w + h):.2f} ม."
           + (f" · ขอบล่างสูงจากพื้น {op['sill']:.2f} ม." if op.get("sill") else ""), 1, "ชุด",
           f"{tag} — ชุดอลูมิเนียมพร้อมกระจกและอุปกรณ์" if sp_["frame"] == "alu" else f"{tag} — วงกบ",
           w=w, h=h, sill=float(op.get("sill") or 0.0), door=sp_["kind"] == "door", name=sp_["name"],
           frame=sp_.get("frame"), leaf=sp_.get("leaf"), leaves=int(sp_.get("leaves") or 1),
           slide=bool(sp_.get("slide")), colour=sp_.get("colour"), glass=float(sp_.get("glass") or 0.0))
    for (code, w, h), cnt in sorted(sets.items()):
        spec = CAT.OPENING_TYPES[code]
        door = spec["kind"] == "door"
        area = w * h
        tag = f"{code} {spec['name']} {w:.2f}×{h:.2f} ม."
        ref = "หลักเกณฑ์ 4.2 ข้อ 5.1–5.2"
        extra = CAT.opening_extras(spec, w, h)
        if spec["frame"] == "alu":
            bill.add(g, f"{tag} — ชุดอลูมิเนียมพร้อมกระจกและอุปกรณ์", cnt, "ชุด",
                     mat_key=f"{tag} (ชุดอลูมิเนียม)",
                     basis="นับตามแบบ" + (f" · {extra}" if extra else ""),
                     ref=ref, note="ราคาวัสดุพร้อมติดตั้งจากการสืบราคา")
            continue
        fl = "2.5.2a" if door else "2.5.2b"
        bill.add(g, f"{tag} — วงกบ", cnt, "ชุด", mat_key=f"{tag} — วงกบ",
                 lab=area * labour.get(fl, 0.0),
                 basis=f"นับตามแบบ · ค่าแรง {area:.2f} ตร.ม./ชุด",
                 ref=f"{ref} · ว480 2.5.2")
        if spec["leaves"] and spec["leaf"] != "none":
            lc = ("2.5.3b" if spec["leaf"] == "prefab" else "2.5.3") \
                if door else "2.5.3c"
            leaf_a = area / spec["leaves"]
            bill.add(g, f"{tag} — บาน", cnt * spec["leaves"], "บาน",
                     mat_key=f"{tag} — บาน", lab=leaf_a * labour.get(lc, 0.0),
                     basis=f"{spec['leaves']} บาน/ชุด · ค่าแรง {leaf_a:.2f} "
                           "ตร.ม./บาน", ref=f"{ref} · ว480 2.5.3")
        if spec["slide"]:
            sc = "2.5.5" if door else "2.5.6"
            bill.add(g, f"{tag} — อุปกรณ์บานเลื่อน (ราง ลูกล้อ กุญแจ มือจับ)",
                     cnt, "ชุด", mat_key=f"{tag} — อุปกรณ์", lab_code=sc,
                     basis="นับตามแบบ", ref=f"{ref} · ว480 {sc}")
        elif door:
            bill.add(g, f"{tag} — อุปกรณ์ (ลูกบิด กุญแจ บานพับ กันชน)", cnt,
                     "ชุด", mat_key=f"{tag} — อุปกรณ์", lab_code="2.5.4",
                     basis="นับตามแบบ", ref=f"{ref} · ว480 2.5.4")
        grid_m = CAT.grid_length(spec, w, h)        # not «bars»: that is the rebar tally of this function
        if grid_m > 0:
            bill.add(g, f"{tag} — ลูกฟักกระจก (ซี่ตกแต่ง)", grid_m * cnt, "ม.",
                     mat_key=f"{tag} — ลูกฟักกระจก", basis=f"{grid_m:.2f} ม./ชุด × {cnt}",
                     ref=f"{ref} · ราคาตลาด")
        side_a = CAT.side_glass_area(spec, w, h) if not spec["glass"] else 0.0
        if side_a > 0:
            # the side lights and the transom of a set with solid leaves (ประตูทางเข้าหลัก, ข้อ 57)
            gl = "กระจกฝ้า/ลอนลูกฟูก 5 มม." if spec.get("frost") else "กระจกใส 5 มม."
            bill.add(g, f"{tag} — {gl} (ช่องแสงข้าง/บน)", side_a * CAT.SQFT_PER_M2 * cnt, "ตร.ฟ.",
                     mat_key=gl, lab_code="2.5.7",
                     basis=f"{side_a:.2f} ตร.ม. × 10.764 × {cnt}",
                     ref=f"{ref} (กระจกคิดเป็น ตร.ฟ.) · ว480 2.5.7")
        if spec["glass"] > 0:
            sqft = area * spec["glass"] * CAT.SQFT_PER_M2
            gl = "กระจกฝ้า/ลอนลูกฟูก 5 มม." if spec.get("frost") else "กระจกใส 5 มม."
            bill.add(g, f"{tag} — {gl}", sqft * cnt, "ตร.ฟ.",
                     mat_key=gl, lab_code="2.5.7",
                     basis=f"{area * spec['glass']:.2f} ตร.ม. × 10.764 × {cnt}",
                     ref=f"{ref} (กระจกคิดเป็น ตร.ฟ.) · ว480 2.5.7")

    # --- 9. Sanitary ware --------------------------------------------------
    g = "sanitary"
    fx: dict[str, int] = {}
    # a bathroom with none placed gets the standard set for its size — the one the drawings draw in it
    # (owner 27 Dec, the takeoff tables «สุขภัณฑ์รายห้อง»: the bill and the drawings the same pieces)
    from core import wanic_drawings as DR_
    from core import wanic_std_sheets as STD_
    std_fx: list = []
    for k_, rm_ in DR_.bathrooms(E):
        if not any(f_["floor"] == k_ and DR_._inside(f_["fx"], rm_) for f_ in E["fixtures"]):
            # its floor drain is the MEP's own (one in every wet room, «ตะแกรงกันกลิ่น ฟลอร์เดรน»): not twice
            std_fx += [dict(f_, std=True, room=rm_) for f_ in STD_.bath_fixtures(E, k_, rm_)
                       if (f_.get("fx") or {}).get("type") != "FD"]
    all_fx = list(E["fixtures"]) + std_fx
    rooms_all = [(f_["floor"], r_) for f_ in E["slabs"] for r_ in [f_["room"]]]
    for e in all_fx:
        t = e["fx"].get("type")
        if t in CAT.SANITARY:
            fx[t] = fx.get(t, 0) + 1
            rm_ = e.get("room") or next((r_ for k_, r_ in rooms_all if k_ == e["floor"] and DR_._inside(e["fx"], r_)),
                                         None)
            bk("sanitary", CAT.SANITARY[t][0], f"{(rm_ or {}).get('name', 'ห้อง')} ชั้น {e['floor'] + 1}",
               "ชุดมาตรฐานตามขนาดห้อง (ตามแบบขยายห้องน้ำ)" if e.get("std") else "วางในโมเดล", 1, "ชุด",
               CAT.SANITARY[t][0])
    for t, cnt in fx.items():
        name, item, _rate, *_r = CAT.SANITARY[t]
        n_std = sum(1 for e in std_fx if e["fx"].get("type") == t)
        bill.add(g, name, cnt, "ชุด", mat_key=name, lab_code=item,
                 basis="นับตามแบบ" + (f" (รวมชุดมาตรฐาน {n_std} ชุด ในห้องน้ำที่ยังไม่ได้วาง — ตามแบบขยายห้องน้ำ)"
                                      if n_std else ""), ref=f"ว480 {item}")
    # the bathroom pieces the model lays besides the fittings (owner 27 Dec «ทุกวัสดุ ต้องมีใน Boq»): the glass
    # shower screen and the stepped-down wet zone — priced from the price table only (unpriced until filled in)
    wet: dict[str, int] = {}
    for e in E["fixtures"]:
        t = (e.get("fx") or {}).get("type")
        if t in BATH_BUILT_IN:
            wet[t] = wet.get(t, 0) + 1
    for t, cnt in sorted(wet.items()):
        name = CAT.DECOR[t][0]
        bill.add(g, name, cnt, "ชุด", mat_key=name,
                 basis=f"นับตามโมเดล {cnt} ชุด (ห้องน้ำแยกส่วนเปียก)" if t == "GP" else
                       f"นับตามโมเดล {cnt} จุด (พื้นลดระดับ + ขอบกันน้ำ + รางระบายน้ำ ใต้ฝักบัว)" if t == "WZ" else
                       f"นับตามโมเดล {cnt} ชุด (อุปกรณ์ห้องน้ำติดตั้งกับผนัง/ท่อ — หมวดสุขภัณฑ์ ไม่ใช่ครุภัณฑ์)",
                 ref="นับตามแบบ")

    # --- 10. Floors and ceilings by room ----------------------------------
    g = "finish"
    if o["finishes"]:
        wt = float(s["wall_t"])
        ceiling = 0.0
        for e in B.room_slabs(E):
            rm = e["room"]
            if not CAT.finish_of(rm, o["floor_recipe"])["ceiling"]:
                continue
            a = max(float(rm["w"]) - wt, 0) * max(float(rm["d"]) - wt, 0)
            ceiling += max(a - B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                           holes.get(e["floor"]) or []), 0.0)
        # ปูนทรายปรับระดับ + กระเบื้องพื้น ห้องละสี + กันซึม (owner, 16 Dec «เพิ่มวัสดุ ปูน + ปูกระเบื้อง และวัสดุที่
        # เกี่ยวข้องกับการปูกระเบื้อง ในห้องแต่ละห้อง ตามการใช้งาน โดยให้ผู้ใช้เลือกสีได้ และให้มี Boq ด้วย»)
        from core import wanic_tiling as TL
        tq = TL.quantities(E, o["floor_recipe"], holes)
        for e in B.room_slabs(E):                 # แบ็กอัพ: ผิวพื้นทีละห้อง (owner 26 Dec), the same area as tq
            rm = e["room"]
            fin = CAT.finish_of(rm, o["floor_recipe"], s)
            x0, y0, x1, y1 = B.room_inner(E, rm, e["floor"])
            a0 = max(x1 - x0, 0.0) * max(y1 - y0, 0.0)
            hole_ = B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                holes.get(e["floor"]) or []) if holes else 0.0
            a = max(a0 - hole_, 0.0)
            code, col = fin["floor"], fin["floor_color"]
            rc = RC.find(code)
            nm = (rc["name"] if rc else f"พื้น (สูตร {code})") + (
                f" สี{col}" if code not in ("9.3", "9.4", "9.5", "9.6") else "")
            bk("floor", f"{rm.get('name') or 'ห้อง'} ชั้น {e['floor'] + 1}", nm.split(" (")[0][:40],
               f"{x1 - x0:.2f} × {y1 - y0:.2f} = {a0:.2f}" + (f" − ช่องบันได {hole_:.2f}" if hole_ else ""),
               a, "ตร.ม.", nm, w=x1 - x0, d=y1 - y0, hole=hole_, area=a, ceil=False)
        for code, a in sorted(tq["screed"].items()):
            rc = RC.find(code)
            name = rc["name"] if rc else f"ปูนทรายรองพื้น (สูตร {code})"
            fp, fnote = rprice(code, prices)
            bill.add(g, name, a, "ตร.ม.", mat=fp, lab_code="2.4.1",
                     basis="พื้นที่ริมผนังถึงริมผนัง ใต้กระเบื้องปูแห้ง · " + TL.materials_text(code, a),
                     ref=f"หลักเกณฑ์ 4.2 ข้อ 4.2 · สูตรวัสดุ {code} · ว480 2.4.1", note=fnote)
        for (code, col), a in sorted(tq["floor"].items()):
            rc = RC.find(code)
            name = rc["name"] if rc else f"พื้น (สูตร {code})"
            fp, fnote = rprice(code, prices)
            lc = CAT.floor_labour_code(code, name)
            colour = f" สี{col}" if code not in ("9.3", "9.4", "9.5", "9.6") else ""
            bill.add(g, name + colour, a, "ตร.ม.", mat=fp, lab_code=lc,
                     basis="พื้นที่ริมผนังถึงริมผนัง · " + TL.materials_text(code, a),
                     ref=f"หลักเกณฑ์ 4.2 ข้อ 4.2 · สูตรวัสดุ {code} · "
                         f"ว480 {lc[:5]}", note=fnote)
        if tq["waterproof"]:
            bill.add(g, CAT.WATERPROOF_TEXT, tq["waterproof"], "ตร.ม.", waste=5.0, mat_key=CAT.WATERPROOF_TEXT,
                     basis="พื้นห้องน้ำ + ผนังรอบห้องสูง 0.30 ม. ก่อนเทปูนทรายปรับระดับ")
        deck = sum(float(e["room"]["w"]) * float(e["room"]["d"]) for e in E["slabs"] if e.get("roof_slab"))
        if deck > 0:
            bill.add(g, CAT.ROOF_WATERPROOF_TEXT, deck, "ตร.ม.", waste=5.0, mat_key=CAT.ROOF_WATERPROOF_TEXT,
                     basis="พื้นที่พื้นหลังคา ค.ส.ล. ทั้งแผ่น ลาดเอียง 1:100 สู่ท่อระบายน้ำ")
        # interior ceilings by type (dry rooms / wet rooms), with the
        # frame, wall angle and hangers (ครบชุด) in the material price
        ceil: dict = {}
        cper: dict = {}
        soffit_a = 0.0
        for e in B.room_slabs(E):
            rm, k = e["room"], e["floor"]
            ct = B.ceiling_on(E, rm, k)
            if ct == "none" or not CAT.finish_of(rm, o["floor_recipe"])["ceiling"]:
                if k < E["n"] - 1 and B.ceiling_type(s, rm) != "none":   # no board: the slab soffit is finished
                    x0, y0, x1, y1 = B.room_inner(E, rm, k)
                    soffit_a = soffit_a + (x1 - x0) * (y1 - y0) - B.hole_area((x0, y0, x1, y1),
                                                                              holes.get(k + 1) or [])
                continue
            x0, y0, x1, y1 = B.room_inner(E, rm, k)
            hole_ = B.hole_area((x0, y0, x1, y1), holes.get(k + 1) or [])
            ceil[ct] = ceil.get(ct, 0.0) + (x1 - x0) * (y1 - y0) - hole_
            bk("ceiling", f"{rm.get('name') or 'ห้อง'} ชั้น {k + 1}", B.CEILING_TYPES[ct][0][:40],
               f"{x1 - x0:.2f} × {y1 - y0:.2f} = {(x1 - x0) * (y1 - y0):.2f}"
               + (f" − ช่องบันได {hole_:.2f}" if hole_ else "") + f" · ฉากริมผนัง {2 * ((x1 - x0) + (y1 - y0)):.2f} ม.",
               (x1 - x0) * (y1 - y0) - hole_, "ตร.ม.", B.CEILING_TYPES[ct][0],
               w=x1 - x0, d=y1 - y0, hole=hole_, area=(x1 - x0) * (y1 - y0) - hole_, ceil=True)
            cper[ct] = cper.get(ct, 0.0) + 2 * ((x1 - x0) + (y1 - y0))
        for ct, area in ceil.items():
            name, lab, frame, sub, main = B.CEILING_TYPES[ct]
            bill.add(g, name, area, "ตร.ม.",
                     mat_key=f"{name} (วัสดุครบชุด)",
                     lab=float(W480.rate(lab)) if lab != "2.2.2" else None,
                     lab_code=lab,
                     basis=f"พื้นที่ห้องระหว่างผิวผนัง · โครงซอย @{sub:.2f} ม. "
                           f"โครงหลัก/ลวดแขวน @{main:.2f} ม. ฉากริมผนัง {cper[ct]:.1f} ม.",
                     ref=f"หลักเกณฑ์ 4.2 ข้อ 2.1 · สูตรวัสดุ 5.42 · ว480 {lab}")
        if soffit_a > 0:                              # ฝ้าเฉพาะชั้นบนสุด: below, the slab's soffit
            pp_, pn_ = rprice(o["plaster_recipe"], prices)
            bill.add(g, "ฉาบปูนเรียบท้องพื้น ค.ส.ล. (ชั้นที่ไม่มีฝ้า)", soffit_a, "ตร.ม.", mat=pp_,
                     lab_code="2.3.1.2a", basis="พื้นที่ห้องชั้นล่างที่ไม่มีฝ้า (ฝ้าเฉพาะชั้นบนสุด)",
                     ref=f"หลักเกณฑ์ 4.2 ข้อ 3.2 · สูตรวัสดุ {o['plaster_recipe']} · ว480 2.3.1.2", note=pn_)
            if o["paint"]:
                bill.add(g, "ทาสีน้ำอะครีลิค ท้องพื้น (รองพื้น 1 + จริง 2 เที่ยว)", soffit_a, "ตร.ม.",
                         mat_key="สีน้ำอะครีลิค ภายใน (ต่อ ตร.ม.)", lab_code="2.8.1a",
                         basis="เท่าพื้นที่ฉาบท้องพื้น", ref="สูตรวัสดุ 10.2 · ว480 2.8.1")
        # skirting / cornice (ปุ่มบัวผนัง)
        # บัวเชิงผนัง by type (each room its own — dragged onto it — or the house's)
        sk_len: dict = {}
        for e in B.room_slabs(E):
            sk = B.room_skirting(s, e["room"])
            if sk and B._has_trim(E, e["room"], "skirting", e["floor"]):
                L_ = B.trim_length(E, e["room"], e["floor"])
                sk_len[sk] = sk_len.get(sk, 0.0) + L_
                bk("trim", "บัวเชิงผนัง", f"{e['room'].get('name', '')} ชั้น {e['floor'] + 1}",
                   "รอบห้องตามผิวผนัง หักช่องประตู", L_, "ม.", B.SKIRTING_TYPES[sk][0])
        for sk, L in sk_len.items():
            name, lab, _h, _t, rate = B.SKIRTING_TYPES[sk]
            bill.add(g, name, L, "ม.", mat_key=f"{name} (วัสดุ)", lab=float(rate),
                     lab_code=lab, basis="รอบห้องตามผิวผนัง หักช่องประตู "
                                         "(ห้องที่บุกระเบื้องผนังสูง ≥ 1.20 ม. ไม่มีบัว)",
                     ref=f"ว480 {lab}")
        if s.get("cornice"):
            name, lab, _h, _t = B.CORNICE
            L = 0.0
            for e in B.room_slabs(E):
                if B._has_trim(E, e["room"], "cornice", e["floor"]):
                    x0, y0, x1, y1 = B.room_inner(E, e["room"], e["floor"])
                    L += 2 * ((x1 - x0) + (y1 - y0))
                    bk("trim", "บัวฝ้าเพดาน", f"{e['room'].get('name', '')} ชั้น {e['floor'] + 1}",
                       f"2 × ({x1 - x0:.2f} + {y1 - y0:.2f})", 2 * ((x1 - x0) + (y1 - y0)), "ม.", name)
            bill.add(g, name, L, "ม.", mat_key=f"{name} (วัสดุ)", lab_code=lab,
                     basis="รอบห้องที่มีฝ้า", ref="ว480 2.2.5")

    # งานตกแต่งภายใน (core.wanic_interior): ฝ้าหลุม + LED, ผิวบันได — the model's own geometry
    if s.get("interior", True):
        from core import wanic_interior as INT
        INT.bill(E, bill)

    # มินิมอล ชุดที่ 4 (owner, 8 Dec): the wall under the roof clad in wood-look boards; a canopy over each
    # outside door of the ground floor — the same pieces the model shows
    if s.get("siding"):
        from core import wanic_w480 as W4
        a_sid = sum(float(inf.get("area") or 0.0) for inf in B.gable_infill(data))
        if a_sid > 0:
            bill.add("roof", B.SIDING_TEXT, a_sid, "ตร.ม.", waste=10.0, mat_key=f"{B.SIDING_TEXT} (วัสดุ)",
                     lab_code="2.2.1", lab=W4.rate("2.2.1", "ซ้อนเกล็ด") or None,
                     basis="ผนังใต้หลังคาด้านนอก (จากคานบนถึงใต้จันทัน)", ref="ว480 2.2.1 (ตีซ้อนเกล็ด)")
    # มินิมอล ชุดที่ 4 ชุดสมบูรณ์ (owner, 8 Dec · MB D23/D24/D28/D35): the entry frame, the slats, the fins, the
    # vent and the porch canopy roof — the same pieces the model shows (wanic_minimal)
    from core import wanic_minimal as MN
    for desc_, q_, unit_, lab_, basis_, mk_ in MN.quantities(data):
        bill.add("roof" if "หลังคา" in desc_.split(" ")[0] else "wall", desc_, q_, unit_,
                 waste=5.0 if unit_ not in ("ชุด", "กก.") else 0.0, mat_key=mk_ or f"{desc_} (วัสดุ)",
                 lab_code=lab_, basis=basis_, ref=("ว480 " + lab_) if lab_ else "")
    if s.get("canopy"):
        import math as _m
        a_can, n_can = 0.0, 0
        canopies = B.canopy_doors(E)
        for wl in E["walls"]:
            if wl["floor"] != 0 or not wl.get("exterior"):
                continue
            for op in wl["openings"]:
                if op.get("type", "door") == "window" or id(op) not in canopies:
                    continue
                w_, _h, _s = B.opening_size(op, s)
                a_can += (w_ + 2 * B.CANOPY_OVER) * B.CANOPY_DEPTH / _m.cos(_m.radians(B.CANOPY_PITCH))
                n_can += 1
        if a_can > 0:
            bill.add("roof", B.CANOPY_TEXT, a_can, "ตร.ม.", waste=5.0, mat_key=f"{B.CANOPY_TEXT} (วัสดุ)",
                     lab_code="2.1.8", basis=f"{n_can} ชุด ยื่น {B.CANOPY_DEPTH:.2f} ม. กว้างประตู + "
                                              f"{B.CANOPY_OVER:.2f} ม. ข้างละ", ref="ว480 2.1.8")

    # --- 11. Roof --------------------------------------------------------
    g = "roof"
    lines = B.roof_lines(data)
    if lines:
        # มินิมอล ชุด 2 (owner, 8 Dec «หลังคาแยกกัน … ทุกอย่างต้องแยกกันเป็นอิสระ»): each level's frame,
        # covering, fascia and caps billed on their own lines; the gutters and soffits once
        full = lines
        parts = B.split_roof_lines(full, s) if full.get("split") else [("", full)]
        for i_part, (r_label, lines) in enumerate(parts):
            bl = _RoofPart(bill, r_label)
            # a มะนิลา is hipped (its waste and tiling are the hip's)
            roof = "hip" if s["roof"] == "manila" else "gable" if s["roof"] == "nordic" else s["roof"]
            tcode, tile = CAT.roof_tile(s)
            per: dict[str, float] = {}
            for kind in ("ridge", "hip", "rafter", "post"):
                n2 = 2 if s.get(f"dbl_{kind}") else 1          # วางคู่: 2 ตัว
                for path in lines[kind]:
                    per[s[kind]] = per.get(s[kind], 0.0) + n2 * P.path_length(path)
            for path in lines.get("valleys") or []:          # ตะเฆ่ราง
                n2 = 2 if s.get("dbl_valley") else 1
                per[s["hip"]] = per.get(s["hip"], 0.0) + n2 * P.path_length(path)
            for pl in lines["purlin"]:
                per[s["purlin"]] = per.get(s["purlin"], 0.0) + \
                    P.path_length(pl["path"], pl["closed"])
            for key, kind in (("wallplate", "plate"), ("tiebeam", "tie"),
                              ("tiebeam", "rbeam"), ("strut", "strut"),
                              ("strut", "brace")):    # อะเส ขื่อ คานรับดั้ง ตุ๊กตา ค้ำยัน
                n2 = 2 if kind == "plate" and s.get("dbl_wallplate") else 1
                for path in lines.get(kind) or []:
                    per[s[key]] = per.get(s[key], 0.0) + n2 * P.path_length(path)
            paint_a = 0.0
            for label, length in per.items():
                fam, params = B.steel_lookup(label)
                kgm = P.weight_per_m(fam, params)
                with_w, pieces = S.steel_pieces(length, roof)
                kg = pieces * S.STEEL_BAR_LENGTH * kgm
                _book("roof_steel", label + (f" · {r_label}" if r_label else ""), "โครงหลังคา",
                   f"ยาวรวม {length:.2f} ม. + เผื่อ {S.STEEL_ROOF_WASTE.get(roof, 3.0):g}% = {with_w:.2f} ม. → "
                   f"{pieces} ท่อน × 6 ม. × {kgm:.2f} กก./ม.", kg, "กก.",
                   f"โครงหลังคาเหล็ก {label}" + (f" · {r_label}" if r_label else ""),
                   length=length, pieces=pieces, kgm=kgm, per=_perimeter(fam, params), fam=fam)
                bl.add(g, f"โครงหลังคาเหล็ก {label}", kg, "กก.",
                         mat_key="เหล็กรูปพรรณ (ทั่วไป)", lab_code="1.11.1",
                         basis=f"ยาว {length:.2f} ม. + {S.STEEL_ROOF_WASTE.get(roof, 3.0):g}%"
                               f" = {with_w:.2f} ม. → {pieces} ท่อน × 6 ม. × "
                               f"{kgm:.2f} กก./ม.",
                         ref="หลักเกณฑ์ 4.1 ข้อ 6.3 · ว480 1.11.1")
                paint_a += pieces * S.STEEL_BAR_LENGTH * _perimeter(fam, params)
            heads = len(lines.get("heads") or []) if s.get("head_plate", True) and \
                (lines.get("plate") or lines.get("tie")) else 0
            if heads:
                pk, bk = B.head_plate_kg()
                hp = B.HEAD_PLATE
                bl.add(g, f"เพลทหัวเสา PL {hp['b'] * 1000:.0f}×{hp['b'] * 1000:.0f}×"
                            f"{hp['t'] * 1000:.0f} มม.", heads * pk, "กก.",
                         mat_key=S.PLATE_KEY, lab_code="1.11.3",
                         basis=f"{heads} หัวเสา × {pk:.2f} กก.",
                         ref="ว480 1.11.3 (ตัดประกอบ/เชื่อม)")
                bl.add(g, f"J-bolt {hp['n']}-{hp['bolt']} ฝังหัวเสา {hp['embed']:.2f} ม.",
                         heads * bk, "กก.", mat_key=hp["bolt"],
                         lab=labour.get("1.10.2", 0.0) / 1000.0, lab_code="1.10.2",
                         basis=f"{heads} หัวเสา × {hp['n']} เส้น × "
                               f"{hp['embed'] + hp['hook'] + hp['stick']:.2f} ม. × 0.888 กก./ม.",
                         ref="ว480 1.10.2 (บาท/ตัน ÷ 1,000)")
                paint_a += heads * 2 * hp["b"] * hp["b"]
            nb = len(B.plate_bolts(data, lines)) if heads else 0
            if nb:
                from core import wanic_calc as C_
                pb = C_.PLATE_BOLT
                lb = pb["embed"] + pb["hook"] + pb["stick"] + 0.05
                bl.add(g, f"J-bolt {pb['bolt']} ยึดอะเสกับคานรับหลังคา", nb * lb * 0.888, "กก.", mat_key=pb["bolt"],
                         lab=labour.get("1.10.2", 0.0) / 1000.0, lab_code="1.10.2",
                         basis=f"{nb} ตัว × {lb:.2f} ม. × 0.888 กก./ม. (ระยะยึดตามรายการคำนวณ)",
                         ref="ว480 1.10.2 (บาท/ตัน ÷ 1,000)")
            if s.get("fish_plate", True):
                fj = B.fish_joints(lines, s)
                pieces = B.fish_plate_pieces(fj)              # the plates the model lays (owner 25 Dec)
                if pieces:
                    lp_, hp_, tp_ = B.FISH_PLATE
                    bl.add(g, f"เหล็กประกับหางปลา PL {lp_ * 1000:.0f}×{hp_ * 1000:.0f}×{tp_ * 1000:.0f} มม. "
                                "(ยึดจันทันกับอะเส ตะเฆ่ อกไก่)", B.fish_plates_kg(fj), "กก.",
                             mat_key=S.PLATE_KEY, lab_code="1.11.3",
                             basis=f"{len(fj)} จุด · {len(pieces)} แผ่น (แผ่นสันยาว 2 เท่า สูง +4 ซม.) "
                                   f"× หนา {tp_ * 1000:.0f} มม. × 7,850 กก./ลบ.ม.",
                             ref="ว480 1.11.3 (ตัดประกอบ/เชื่อม)")
                    paint_a += sum(2 * L_ * H_ for L_, H_ in pieces)
                nc = len(B.post_heads(lines))
                if nc:
                    cb, ct = B.POST_CAP
                    bl.add(g, f"เพลทหัวดั้ง PL {cb * 1000:.0f}×{cb * 1000:.0f}×{ct * 1000:.0f} มม. + เหล็กหางปลา 2 แผ่น",
                             nc * B.post_cap_kg(), "กก.", mat_key=S.PLATE_KEY, lab_code="1.11.3",
                             basis=f"{nc} หัวดั้ง × {B.post_cap_kg():.2f} กก.",
                             ref="ว480 1.11.3 (ตัดประกอบ/เชื่อม)")
                    paint_a += nc * 2 * (cb * cb + 2 * B.FISH_PLATE[0] * B.FISH_PLATE[1])
            bl.add(g, "ทาสีกันสนิมโครงหลังคาเหล็ก", paint_a, "ตร.ม.",
                     mat_key="สีกันสนิม", lab_code="2.8.3",
                     basis="เส้นรอบรูปหน้าตัด × ความยาวทุกท่อน",
                     ref="หลักเกณฑ์ 4.1 ข้อ 6.4 · ว480 2.8.3")
            eave = sum(P.path_length(p) for p in lines["eave"])
            if s.get("roof") == "manila":                  # เชิงชายตีนจั่วมะนิลา (the 3-D boards)
                eave += sum(math.dist(t[0], t[1]) for t in lines.get("gable") or [] if len(t) >= 3)
            barge = sum(P.path_length(p) for p in lines["barge"])
            if s.get("fascia", True):
                fk = "เชิงชายไม้สำเร็จรูป 1\"×8\" + ทับเชิงชาย 1\"×6\""
                bl.add(g, "เชิงชาย + ทับเชิงชาย ไม้สำเร็จรูป (ไม้เทียม)", eave,
                         "ม.", mat_key=fk, lab_code="2.1.10a",
                         basis="ความยาวตามแนวชายคาทุกด้าน" + (" + ตีนจั่วมะนิลา" if s.get("roof") == "manila" else ""),
                         ref="ว480 2.1.10 (เชิงชาย + ทับเชิงชาย)")
                bl.add(g, "ปั้นลม + ทับปั้นลม ไม้สำเร็จรูป (ไม้เทียม)", barge,
                         "ม.", mat_key=fk, lab_code="2.1.10a",
                         basis="ความยาวตามแนวลาดหน้าจั่ว",
                         ref="ว480 2.1.10")
                if tcode != "R7":
                    bl.add(g, "ปิดนก (P.V.C) สำเร็จรูป", eave, "ม.",
                             mat_key="ปิดนก P.V.C สำเร็จรูป", lab_code="2.1.10b",
                             basis="ความยาวตามแนวชายคา", ref="ว480 2.1.10")
            slope = sum(_area3(p) for p in lines["skin"])
            waste = S.ROOFING_WASTE.get(roof, 3.0)
            for i_pl, pl_ in enumerate(lines["skin"], 1):      # แบ็กอัพ: ผืนหลังคาทีละผืน (owner 26 Dec)
                a3 = _area3(pl_)
                a2 = abs(sum(pl_[k][0] * pl_[(k + 1) % len(pl_)][1] - pl_[(k + 1) % len(pl_)][0] * pl_[k][1]
                             for k in range(len(pl_)))) / 2
                ang = math.degrees(math.acos(min(1.0, a2 / a3))) if a3 > 1e-9 else 0.0
                _book("roof", f"ผืนหลังคาที่ {i_pl}" + (f" · {r_label}" if r_label else ""), tile["name"],
                   f"พื้นที่ราบ {a2:.2f} ÷ cos {ang:.1f}° = พื้นที่ลาด {a3:.2f} ตร.ม.", a3, "ตร.ม.",
                   (tile["name"] if tile["unit"] == "ตร.ม." else f"ค่าแรงมุง{tile['name']}")
                   + (f" · {r_label}" if r_label else ""), flat=a2, slope=a3, deg=ang)
            la, lr, lv = tile["lab"]
            if la == "2.1.1" and roof == "hip":
                la = "2.1.1h"
            if tile["unit"] == "ตร.ม.":
                bl.add(g, tile["name"], slope, "ตร.ม.", waste=waste,
                         mat_key=tile["name"], lab_code=la,
                         basis="พื้นที่ตามแนวลาดเอียง",
                         ref=f"หลักเกณฑ์ 4.2 ข้อ 1.4 · ว480 {la[:5]}")
            else:
                per = CAT.tiles_per_m2(tile, s)
                ew, el = tile["eff"]
                bl.add(g, tile["name"], slope * per, "แผ่น", waste=waste,
                         mat_key=tile["name"],
                         basis=f"พื้นที่ลาดเอียง {slope:.2f} ตร.ม. × {per:.2f} แผ่น/"
                               f"ตร.ม. ตามคู่มือผู้ผลิต (ระยะใช้งาน {ew:.2f}×{el:.2f} ม./แผ่น)",
                         ref=f"หลักเกณฑ์ 4.2 ข้อ 1.1 (เผื่อ {waste:g}%)")
                bl.add(g, f"ค่าแรงมุง{tile['name']}", slope, "ตร.ม.",
                         lab_code=la, basis="พื้นที่ตามแนวลาดเอียง",
                         ref=f"หลักเกณฑ์ 4.2 ข้อ 1.4 · ว480 {la[:5]}")
            if s.get("sarking"):                        # owner 27 Dec «ทุกวัสดุ ต้องมีใน Boq»: the sheet the calc weighs
                bl.add(g, "แผ่นสะท้อนความร้อนกันน้ำรั่วใต้กระเบื้อง (Sarking)", slope, "ตร.ม.", waste=waste,
                         mat_key="แผ่นสะท้อนความร้อนใต้กระเบื้อง (Sarking)",
                         basis="พื้นที่ตามแนวลาดเอียง (ปูใต้แปทั้งผืน ทับซ้อนตามผู้ผลิต)",
                         ref=f"หลักเกณฑ์ 4.2 ข้อ 1.4 (เผื่อ {waste:g}%)")
            # Special cap pieces where ridges, hips and verges meet (SCG/CPAC).
            if s.get("caps", True):                     # every roof, as the model draws them (owner 25 Dec)
                from core import wanic_roofclip as RCL
                acc = RCL.accessories(lines)
                for key in ("gable_end", "verge_end", "hip_end", "two_way",
                            "three_way", "four_way"):
                    if acc.get(key):
                        nm = f"{CAT.ACCESSORIES[key]} ({tile['name'].split(' ')[0]})"
                        bl.add(g, nm, acc[key], "แผ่น", mat_key=nm,
                                 basis="นับจากจุดต่อของสัน ตะเข้ และปั้นลม",
                                 ref="หลักเกณฑ์ 4.2 ข้อ 1.2 (ค่าแรงรวมในงานครอบ)")
            if i_part == 0 and s.get("gutters", True):
                runs = B.gutter_runs(full, s)
                glen = sum(math.hypot(b_[0] - a_[0], b_[1] - a_[1]) for a_, b_, _n in runs)
                if glen > 0.05:
                    bill.add(g, "รางน้ำชายคาไวนิล/สังกะสี 6\" พร้อมตะขอแขวนและข้อต่อ", glen, "ม.",
                             mat_key="รางน้ำชายคา 6\" (รวมตะขอ/ข้อต่อ)", lab_code="2.1.10c",
                             basis="ความยาวแนวชายคาที่น้ำไหลลง", ref="ว480 2.1.10")
                    spouts = B.downspout_count(runs)                  # the 3-D's own (joined gutters)
                    h_sp = E["n"] * E["H"] + B.floor_lift(s)
                    bill.add(g, "ท่อลงน้ำ (งวงช้าง) PVC Ø 3\" พร้อมแคลมป์และข้องอ", spouts * h_sp, "ม.",
                             mat_key="ท่อลงน้ำ PVC 3\" (รวมแคลมป์/ข้องอ)",
                             basis=f"{spouts} จุด × สูง {h_sp:.2f} ม.", ref="มยผ. 1201")
            valley = float(full.get("valley") or 0.0)
            if i_part == 0 and valley > 0.05:
                bill.add(g, "รางน้ำตะเข้สำเร็จรูป (สแตนเลส)", valley, "ม.",
                         mat_key="รางน้ำตะเข้สำเร็จรูป (สแตนเลส)",
                         lab_code="2.1.10c", basis="ความยาวแนวตะเข้ราง (หลังคาตัว L/T)",
                         ref="ว480 2.1.10")
                cut = {"2.1.3": "2.1.3c", "2.1.7": "2.1.7r"}.get(tile["lab"][0])
                if cut:
                    bill.add(g, "ตัดกระเบื้องตะเข้ราง", valley, "ม.", lab_code=cut,
                             basis="ความยาวแนวตะเข้ราง", ref=f"ว480 {cut[:5]}")
            if i_part == 0 and full.get("split") and s.get("fascia", True):
                # มินิมอล ชุด 2: the boards closing the slot between the two roofs (the 3-D's own)
                closing = sum(float(((g_.ext or {}).get(B.EXT_KEY) or {}).get("len") or 0.0)
                              for g_ in B.step_closures(full, s))
                if closing > 0.05:
                    bill.add(g, "เชิงชาย/ปั้นลม ปิดช่องระหว่างหลังคาสูงกับหลังคาต่ำ ไม้สำเร็จรูป (ไม้เทียม)",
                             closing, "ม.", mat_key="เชิงชายไม้สำเร็จรูป 1\"×8\" + ทับเชิงชาย 1\"×6\"",
                             lab_code="2.1.10a", basis="ความยาวแผ่นปิดหน้า ข้าง และหัวหลังคาต่ำ ตามโมเดล",
                             ref="ว480 2.1.10")
            if i_part == 0 and s.get("soffit", True):
                soffit = B.soffit_area(data)
                if soffit > 0.01:
                    sp_, snote = rprice("5.41", prices)
                    mm_ = (data or {}).get("model_measure") or {}
                    nfix = int(mm_.get("soffit_fix") or 0) if mm_.get("sig") == B.geo_sig(data) else 0
                    bill.add(g, "ฝ้าชายคาระแนงไม้เทียม โครงคร่าวเหล็กชุบสังกะสี "
                                "พร้อมมุ้งกันแมลงและอุปกรณ์ยึดใต้จันทัน", soffit, "ตร.ม.", mat=sp_,
                             lab_code="2.2.1c",
                             basis="พื้นที่ใต้ชายคา จากหน้าคานถึงเชิงชาย" + (
                                 f" · อุปกรณ์ยึด (ตัวยึดโครงซีลาย + เพลทยึด + สกรูปลายสว่าน) {nfix} จุดตามโมเดล "
                                 "รวมในราคาต่อ ตร.ม." if nfix else " · อุปกรณ์ยึดรวมในราคาต่อ ตร.ม."),
                             ref="หลักเกณฑ์ 4.2 ข้อ 2.1 · สูตรวัสดุ 5.41 · "
                                 "ว480 2.2.1 (ฝ้าตีเว้นร่อง ไม้เทียม)", note=snote)
                    nv = B.soffit_vent_count(data)
                    if nv:
                        bill.add(g, f"ช่องระบายอากาศฝ้าชายคา ตะแกรงอลูมิเนียม + มุ้งกันแมลง "
                                    f"{B.SOFFIT_VENT[0] * 100:.0f}×{B.SOFFIT_VENT[1] * 100:.0f} ซม.", nv, "ชุด",
                                 mat_key="ตะแกรงระบายอากาศอลูมิเนียม", only="mat",
                                 basis=f"ทุก {B.SOFFIT_VENT[2]:.2f} ม. ตามแนวชายคา ตามโมเดล",
                                 ref="ค่าแรงรวมในงานฝ้าชายคา")
            if s.get("caps", True):
                ridge = sum(P.path_length(p) for p in lines["ridge"])
                hips = sum(P.path_length(p) for p in lines["hip"])
                cap_unit = "ม." if tile["unit"] == "ตร.ม." else "แผ่น"
                for label, length, lc in (("ครอบสัน", ridge, lr),
                                          ("ครอบตะเข้สัน", hips, lr),
                                          ("ครอบข้าง/ครอบปั้นลม", barge, lv)):
                    if length <= 0:
                        continue
                    if cap_unit == "แผ่น":
                        each = tile["verge"] if lc == lv else tile["cap"]
                        pieces = length / each
                        bl.add(g, f"{label} — {tile['cap_name']}", pieces,
                                 "แผ่น", waste=3.0, mat_key=tile["cap_name"],
                                 basis=f"ยาว {length:.2f} ม. × {1 / each:.1f} แผ่น/ม.",
                                 ref="หลักเกณฑ์ 4.2 ข้อ 1.2 (เผื่อ 3%)")
                    else:
                        bl.add(g, f"{label} — {tile['cap_name']}", length, "ม.",
                                 waste=3.0, mat_key=tile["cap_name"],
                                 basis=f"ยาว {length:.2f} ม.",
                                 ref="หลักเกณฑ์ 4.2 ข้อ 1.2 (เผื่อ 3%)")
                    bl.add(g, f"ค่าแรง{label}", length, "ม.", lab_code=lc,
                             basis="ความยาวตามแนวสัน/ตะเข้/ปั้นลม",
                             ref=f"ว480 {lc[:5]}")

    # รั้วและประตูรั้ว (owner, 27 Nov — studied from the DPT house set): the same lines the 3-D
    # and the fence sheet use (wanic_fence)
    from core import wanic_fence as FE
    fc = FE.fence_of(data)
    if fc:
        g = "external"
        fq = FE.quantities(fc)
        bill.add(g, "งานขุดดินฐานรากเสารั้ว และคานคอดินรั้ว", fq["dig"], "ลบ.ม.", lab_code="1.3.1c",
                 basis=f"ฐาน {fq['posts']} ต้น + คานยาว {fq['length']:.2f} ม.", ref="ว480 1.1")
        concrete(g, "ฐานรากเสารั้ว", fq["conc_foot"], f"{fq['posts']} ฐาน × 0.60×0.60×0.20 ม.")
        concrete(g, "เสารั้ว", fq["conc_post"], f"{fq['posts']} ต้น × 0.20×0.20 ม.")
        concrete(g, "คานคอดินรั้ว", fq["conc_beam"], f"ยาวสุทธิ × 0.15×0.30 ม.")
        formwork(g, "เสา ฐาน คานรั้ว", fq["form"], "ผิวข้างเสา ฐาน และคานรั้ว")
        side = "ผนังเตี้ยรั้ว (ก่ออิฐครึ่งแผ่น ฉาบ 2 ด้าน)" if fc["kind"] == "steel" else \
            "ผนังรั้วคอนกรีตบล็อก ฉาบเรียบ 2 ด้าน"
        bill.add(g, f"รั้ว: {side}", fq["wall"], "ตร.ม.", mat_key=f"รั้ว: {side}",
                 basis=f"ยาวสุทธิ × สูง {FE.LOW_WALL if fc['kind'] == 'steel' else fc['h']:.2f} ม.",
                 ref="ว480 งานก่อ-ฉาบ", note="กรอกราคาต่อ ตร.ม. ในฐานข้อมูลราคา")
        if fc["kind"] == "steel":
            bill.add(g, "รั้ว: เหล็กกล่อง 1\"×1\" @0.15 ปลายตัด 45° + ราว 2\"×2\" 3.2 มม.", fq["steel_kg"], "กก.",
                     mat_key="เหล็กรูปพรรณ (ทั่วไป)", lab_code="1.11.1",
                     basis="ซี่เหล็กตลอดแนวรั้ว + ราวบน-ล่าง", ref="ว480 1.11.1")
            bill.add(g, "รั้ว: ทาสีกันสนิม + สีน้ำมันเหล็กรั้ว", fq["paint"], "ตร.ม.",
                     mat_key="รั้ว: ทาสีเหล็ก", basis="ผิวเหล็กโดยประมาณ")
        bill.add(g, f"ประตูรั้วบานเลื่อน กว้าง {fq['gate_w']:.2f} ม. (เหล็กกล่อง + แผ่นเหล็ก 4 มม. + ล้อ Ø3\" + "
                    "ราง + กลอน)", 1, "ชุด", mat_key="ประตูรั้วบานเลื่อน",
                 basis=f"น้ำหนักเหล็กโดยประมาณ {fq['gate_kg']:.0f} กก.", note="กรอกราคาชุดในฐานข้อมูลราคา")
    # โรงจอดรถแยกจากตัวอาคาร (owner, 8 Dec): the lines the 3-D draws (wanic_carport)
    from core import wanic_carport as CP
    cq = CP.quantities(data)
    if cq:
        g = "external"
        tag = f"โรงจอดรถ {cq['cars']} คัน"
        bill.add(g, f"{tag}: งานขุดดินฐานรากเสา", cq["dig"], "ลบ.ม.", lab_code="1.3.1c",
                 basis=f"{cq['cols']} ฐาน × 1.00×1.00×0.80 ม.", ref="ว480 1.1")
        concrete(g, f"{tag}: ฐานรากเสา", cq["conc_foot"], f"{cq['cols']} ฐาน × 0.80×0.80×0.20 ม.")
        concrete(g, f"{tag}: ตอม่อรับเสาเหล็ก", cq["conc_ped"], f"{cq['cols']} ต้น × 0.25×0.25 ม.")
        concrete(g, f"{tag}: พื้นวางบนดิน หนา 0.10 ม.", cq["slab"],
                 f"{cq['W']:.2f} × {cq['D']:.2f} × 0.10 ม.")
        formwork(g, f"{tag}: ฐานรากและตอม่อ", cq["form"], "ผิวข้างฐานรากและตอม่อ")
        bill.add(g, f"{tag}: ทรายรองพื้น หนา 0.05 ม.", cq["sand"], "ลบ.ม.", waste=25.0, mat_key="ทรายหยาบ",
                 basis="ใต้พื้นทั้งแผ่น")
        bill.add(g, f"{tag}: {CP.layout(data)['frame_text']}", cq["steel_kg"], "กก.", mat_key="เหล็กรูปพรรณ (ทั่วไป)",
                 lab_code="1.11.1", basis="เสา + คาน + แป × น้ำหนักต่อเมตร (เผื่อ 5%)", ref="ว480 1.11.1")
        bill.add(g, f"{tag}: {CP.SHEET_TEXT}", cq["sheet"], "ตร.ม.", waste=5.0,
                 mat_key=f"{CP.SHEET_TEXT} (วัสดุ)", lab_code="2.1.8", basis="พื้นที่ตามลาด รวมชายคา 0.30 ม.",
                 ref="ว480 2.1.8")
        bill.add(g, f"{tag}: {CP.FASCIA_TEXT}", cq["fascia"], "ม.", waste=5.0, mat_key=f"{CP.FASCIA_TEXT} (วัสดุ)",
                 lab_code="2.1.10a", basis="ความยาวรอบหลังคา", ref="ว480 2.1.10")
        bill.add(g, f"{tag}: รางน้ำ + ท่อลงน้ำ PVC Ø 3\"", cq["gutter"] + cq["downpipe"], "ม.",
                 mat_key="รางน้ำชายคา 6\" (รวมตะขอ/ข้อต่อ)", lab_code="2.1.10c",
                 basis="รางน้ำด้านหลัง + ท่อลง 1 จุด", ref="ว480 2.1.10")
        bill.add(g, f"{tag}: {CP.SLAT_TEXT}", cq["slats"], "ตร.ม.", waste=10.0, mat_key=f"{CP.SLAT_TEXT} (วัสดุ)",
                 lab_code="2.2.1", basis="กว้างโรงจอดรถ × สูง 2.10 ม.", ref="ว480 2.2.1")
        bill.add(g, f"{tag}: {CP.STOP_TEXT}", cq["stops"], "ชิ้น", mat_key=CP.STOP_TEXT,
                 only="mat", basis="2 ชิ้นต่อคัน", note="ราคาต่อชิ้น รวมติดตั้ง")
        cp_kg = 0.0
        for size, m_ in (("DB12", cq["db12_m"]), ("RB6", cq["rb6_m"])):
            w_ = float(S.REBAR_WASTE[size])
            cp_kg += S.q2(m_ * S.REBAR_KG_M[size] * (1 + w_ / 100.0))
            bill.add(g, f"{tag}: เหล็กเสริม {size} ฐานรากและตอม่อ", m_ * S.REBAR_KG_M[size], "กก.", waste=w_,
                     mat_key=size, lab=labour.get(S.rebar_labour_key(size), 0.0) / 1000.0,
                     lab_code=S.rebar_labour_key(size),
                     basis=f"ยาวรวม {m_:.2f} ม. × {S.REBAR_KG_M[size]} กก./ม.", ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w_:g}%)")
        # ลวดผูกเหล็ก 30 กก./ตัน of every bar [G p.66] — the car port's bars too (ข้อ 19 review)
        bill.add(g, f"{tag}: ลวดผูกเหล็ก", cp_kg * S.TIE_WIRE_PER_TONNE / 1000.0, "กก.", mat_key="ลวดผูกเหล็ก",
                 basis=f"เหล็กเสริม {cp_kg:,.2f} กก. × 30/1,000", ref="หลักเกณฑ์ 4.1 ข้อ 4 (30 กก./ตัน)",
                 note="ค่าแรงรวมในงานผูกเหล็ก")
        bill.add(g, f"{tag}: {CP.MESH_TEXT} พื้น", cq["mesh"], "ตร.ม.", waste=5.0, mat_key=CP.MESH_TEXT,
                 only="mat", basis="พื้นที่พื้นทั้งแผ่น", note="ค่าแรงรวมในงานเทคอนกรีตพื้น")
    # โดมคลุมสนามกีฬา (owner 28 Dec): the dome's own lines, priced from the price list only
    from core import wanic_dome as DM
    for dd in (DM.design(j) for j in DM.jobs(data)):     # the dome and the boxing camp's arched truss, each billed
        if not dd["problems"]:
            g = "external"
            dq, dL = dd["qty"], dd["L"]
            tag = DM.title(dd)
            ft = dd["footing"]
            bill.add(g, f"{tag}: งานขุดดินฐานราก", dq["dig_m3"], "ลบ.ม.", lab_code="1.3.1c",
                     basis=f"{dq['columns']} ฐาน × ({ft['a']:.2f} + 0.60)² × ลึก {ft['Df']:.2f} ม.", ref="ว480 1.1")
            bill.add(g, f"{tag}: ทรายหยาบรองก้นหลุม หนา 0.05 ม.", dq["lean_m3"], "ลบ.ม.", waste=25.0,
                     mat_key="ทรายหยาบ", basis=f"{dq['columns']} ฐาน × ({ft['a']:.2f} + 0.10)² × 0.05 ม.")
            concrete(g, f"{tag}: ฐานรากเสา", dq["footing_m3"],
                     f"{dq['columns']} ฐาน × {ft['a']:.2f}×{ft['a']:.2f}×{ft['t']:.2f} ม.")
            concrete(g, f"{tag}: ตอม่อรับเสาเหล็ก 0.40×0.40 ม.", dq["stub_m3"],
                     f"{dq['columns']} ต้น × 0.40×0.40 × {ft['Df'] - ft['t']:.2f} ม.")
            concrete(g, f"{tag}: พื้นสนาม หนา {float(dd['p']['floor_t']):.2f} ม.", dq["floor_m3"],
                     f"{dL['length']:.2f} × {dL['clear_w']:.2f} × {float(dd['p']['floor_t']):.2f} ม.")
            formwork(g, f"{tag}: ฐานรากและตอม่อ", dq["columns"] * (4 * ft["a"] * ft["t"] + 4 * 0.40 *
                                                                  max(ft["Df"] - ft["t"], 0.0)),
                     "ผิวข้างฐานรากและตอม่อ")
            bill.add(g, f"{tag}: งานถมดินคืนบดอัด", dq["fill_m3"], "ลบ.ม.", lab_code="1.3.1c",
                     basis="ดินขุด − คอนกรีตฐานราก ตอม่อ ทรายรอง (ใช้ดินที่ขุด)", ref="ว480 1.1")
            for lbl, kg_, how in (
                    (f"โครงถักโค้ง {dq['frames']} ชุด (คอร์ดบน {dd['truss']['pick']['top'].label} · คอร์ดล่าง "
                     f"{dd['truss']['pick']['bottom'].label} · โครงข่าย {dd['truss']['pick']['web'].label})",
                     dq["truss_kg"], f"{dd['truss']['weight']:,.1f} กก./ชุด × {dq['frames']} ชุด"),
                    (f"แป {dd['purlin']['label']} @ {dd['purlin']['spacing']:.2f} ม.", dq["purlin_kg"],
                     f"{dd['purlin']['n']} แนว × {dL['length']:.2f} ม. × {dd['purlin']['kg_m']:.2f} กก./ม."),
                    (f"เสา {dd['column']['sec'].label} สูง {dL['col_h']:.2f} ม.", dq["column_kg"],
                     f"{dq['columns']} ต้น × {dL['col_h']:.2f} ม. × {dd['column']['sec'].kg_m:g} กก./ม.")):
                bill.add(g, f"{tag}: {lbl}", kg_, "กก.", waste=5.0, mat_key="เหล็กรูปพรรณ (ทั่วไป)",
                         lab_code="1.11.1", basis=how, ref="ว480 1.11.1")
            bill.add(g, f"{tag}: แผ่นเหล็กฐานเสา {dd['plate']['N']:g}×{dd['plate']['B']:g} ซม. หนา "
                        f"{dd['plate']['t']:g} มม.", dq["plate_kg"], "กก.", waste=5.0, mat_key=S.PLATE_KEY,
                     lab_code="1.11.1", basis=f"{dq['columns']} แผ่น", ref="ว480 1.11.1")
            bill.add(g, f"{tag}: สลักยึดฐานเสา {dd['plate']['bolts']}", dq["bolts"], "ตัว",
                     mat_key="สลักยึดฐานเสา (Anchor Bolt)", only="mat", basis=f"4 ตัว × {dq['columns']} ฐาน",
                     note="ค่าแรงรวมในงานติดตั้งโครงเหล็ก")
            bill.add(g, f"{tag}: ค้ำยันทแยง เหล็กเส้นกลม Ø{dd['brace']['rod']} มม. พร้อมเกลียวเร่ง", dq["rod_kg"],
                     "กก.", waste=5.0, mat_key="เหล็กรูปพรรณ (ทั่วไป)", lab_code="1.11.1",
                     basis=f"ช่วงหัว-ท้าย {dd['brace']['bays']} ช่วงต่อปลาย ด้านข้างและหลังคา", ref="ว480 1.11.1")
            bill.add(g, f"{tag}: ทาสีกันสนิมโครงเหล็ก", dq["paint_m2"], "ตร.ม.", mat_key="สีกันสนิม",
                     lab_code="2.8.3", basis="เส้นรอบรูปชิ้นส่วน × ความยาว (โครงถัก เสา แป)")
            bill.add(g, f"{tag}: {DM.SHEET_TEXT}", dq["sheet_m2"], "ตร.ม.", waste=5.0,
                     mat_key=f"{DM.SHEET_TEXT} (วัสดุ)", lab_code="2.1.8",
                     basis=f"ความยาวโค้ง × ยาวอาคาร {dL['length']:.2f} + 0.60 ม.", ref="ว480 2.1.8")
            dm_kg = 0.0
            for size, m_ in sorted(dq["bars"].items()):
                w_ = float(S.REBAR_WASTE[size])
                dm_kg += S.q2(m_ * S.REBAR_KG_M[size] * (1 + w_ / 100.0))
                bill.add(g, f"{tag}: เหล็กเสริม {size} ฐานรากและตอม่อ", m_ * S.REBAR_KG_M[size], "กก.", waste=w_,
                         mat_key=size, lab=labour.get(S.rebar_labour_key(size), 0.0) / 1000.0,
                         lab_code=S.rebar_labour_key(size),
                         basis=f"ยาวรวม {m_:.2f} ม. × {S.REBAR_KG_M[size]} กก./ม.",
                         ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w_:g}%)")
            bill.add(g, f"{tag}: ลวดผูกเหล็ก", dm_kg * S.TIE_WIRE_PER_TONNE / 1000.0, "กก.", mat_key="ลวดผูกเหล็ก",
                     basis=f"เหล็กเสริม {dm_kg:,.2f} กก. × 30/1,000", ref="หลักเกณฑ์ 4.1 ข้อ 4 (30 กก./ตัน)",
                     note="ค่าแรงรวมในงานผูกเหล็ก")
            bill.add(g, f"{tag}: ทาสีเส้นสนาม", dq["line_m"], "ม.", mat_key="สีทาเส้นสนามกีฬา", only="mat",
                     basis="เส้นขอบสนาม (เส้นอื่นตามกติกาของกีฬา)", note="ราคาต่อเมตร รวมค่าแรง")
    # ค่ายมวย (owner 29 Dec): the portal frame's lines and the inside's (the arched truss is billed as the dome above)
    from core import wanic_boxing as BXQ
    from core import wanic_fire_stair as FSQ           # บันไดหนีไฟเหล็กด้านหลังตึกแถว (owner 29 Dec)
    bx_kg = 0.0
    for r_ in BXQ.bill_rows(data) + FSQ.bill_rows(data):
        g = r_.get("group") or "external"                # the camp's lines in their own trades (review 30 Dec)
        if r_["kind"] == "concrete":
            concrete(g, r_["desc"], r_["qty"], r_["basis"])
        elif r_["kind"] == "formwork":
            formwork(g, r_["desc"], r_["qty"], r_["basis"])
        elif r_["kind"] == "rebar":
            size, m_ = r_["size"], r_["m"]
            w_ = float(S.REBAR_WASTE[size])
            bx_kg += S.q2(m_ * S.REBAR_KG_M[size] * (1 + w_ / 100.0))
            bill.add(g, r_["desc"], m_ * S.REBAR_KG_M[size], "กก.", waste=w_, mat_key=size,
                     lab=labour.get(S.rebar_labour_key(size), 0.0) / 1000.0, lab_code=S.rebar_labour_key(size),
                     basis=f"ยาวรวม {m_:.2f} ม. × {S.REBAR_KG_M[size]} กก./ม.", ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w_:g}%)")
        else:
            kw = {k: r_[k] for k in ("waste", "mat_key", "lab_code", "basis", "ref", "note", "only") if k in r_}
            if r_.get("recipe"):                           # a unit-material recipe (wall, plaster), as the house's
                kw["mat"], rn_ = rprice(r_["recipe"], prices)
                if rn_:
                    kw["note"] = " · ".join(x for x in (kw.get("note"), rn_) if x)
            bill.add(g, r_["desc"], r_["qty"], r_["unit"], **kw)
        for pc in r_.get("pieces") or []:               # the back-up sheet: each piece at its grid place
            unit_ = {"concrete": "ลบ.ม.", "formwork": "ตร.ม."}.get(r_["kind"], r_.get("unit", ""))
            bk(pc["sec"], pc["item"], pc["where"], pc["how"], pc["qty"], unit_, r_["desc"], **pc["dims"])
    if bx_kg:
        bill.add("rebar", f"{BXQ.TAG}: ลวดผูกเหล็ก", bx_kg * S.TIE_WIRE_PER_TONNE / 1000.0, "กก.",
                 mat_key="ลวดผูกเหล็ก", basis=f"เหล็กเสริม {bx_kg:,.2f} กก. × 30/1,000",
                 ref="หลักเกณฑ์ 4.1 ข้อ 4 (30 กก./ตัน)", note="ค่าแรงรวมในงานผูกเหล็ก")
    # สระว่ายน้ำของพูลวิลล่า (owner, 16 Dec «มีสระว่ายน้ำ มีอุปกรณ์ในสระว่ายน้ำ»): the lines the 3-D draws (wanic_pool)
    from core import wanic_pool as PL
    pq = PL.quantities(data)
    if pq:
        g = "external"
        tag = f"{PL.TAG} {pq['W']:.2f}×{pq['D']:.2f} ม. ลึก {pq['depth']:.2f} ม."
        bill.add(g, f"{tag}: งานขุดดินสระและบ่อเครื่องกรอง", pq["dig"], "ลบ.ม.", lab_code="1.3.1c",
                 basis="ผิวนอกสระ + 0.50 ม. รอบ × ลึกถึงใต้คอนกรีตหยาบ", ref="ว480 1.1")
        bill.add(g, f"{tag}: ทรายรองพื้น หนา 0.05 ม.", pq["sand"], "ลบ.ม.", waste=25.0, mat_key="ทรายหยาบ",
                 basis="ใต้พื้นสระทั้งแผ่น")
        concrete(g, f"{tag}: คอนกรีตหยาบรองพื้น หนา 0.05 ม.", pq["lean"], "ใต้พื้นสระ เลยขอบ 0.10 ม.")
        concrete(g, f"{tag}: พื้นสระ คสล. หนา 0.20 ม.", pq["conc_slab"], f"{pq['W'] + 0.4:.2f} × {pq['D'] + 0.4:.2f} × 0.20 ม.")
        concrete(g, f"{tag}: ผนังสระ คสล. หนา 0.20 ม.", pq["conc_wall"], "ความยาวรอบ × สูงถึงขอบสระ")
        concrete(g, f"{tag}: บ่อเครื่องกรอง คสล.", pq["conc_pit"], f"ภายใน {PL.PIT[0]:.2f}×{PL.PIT[1]:.2f}×{PL.PIT[2]:.2f} ม.")
        formwork(g, f"{tag}: ผนังสระและบ่อเครื่องกรอง", pq["form"], "ผิวผนังทั้งสองด้าน")
        w_ = float(S.REBAR_WASTE["DB12"])
        bill.add(g, f"{tag}: เหล็กเสริม DB12 @ 0.20 ม. 2 ชั้น พื้นและผนัง", pq["db12_m"] * S.REBAR_KG_M["DB12"], "กก.",
                 waste=w_, mat_key="DB12", lab=labour.get(S.rebar_labour_key("DB12"), 0.0) / 1000.0,
                 lab_code=S.rebar_labour_key("DB12"),
                 basis=f"ยาวรวม {pq['db12_m']:.2f} ม. (รวมระยะทาบ 10%) × {S.REBAR_KG_M['DB12']} กก./ม.",
                 ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w_:g}%)")
        pl_kg = S.q2(pq["db12_m"] * S.REBAR_KG_M["DB12"] * (1 + w_ / 100.0))
        bill.add(g, f"{tag}: ลวดผูกเหล็ก", pl_kg * S.TIE_WIRE_PER_TONNE / 1000.0, "กก.", mat_key="ลวดผูกเหล็ก",
                 basis=f"เหล็กเสริม {pl_kg:,.2f} กก. × 30/1,000", ref="หลักเกณฑ์ 4.1 ข้อ 4 (30 กก./ตัน)",
                 note="ค่าแรงรวมในงานผูกเหล็ก")
        bill.add(g, f"{tag}: {PL.WATERPROOF_TEXT}", pq["waterproof"], "ตร.ม.", waste=5.0, mat_key=PL.WATERPROOF_TEXT,
                 basis="ผิวภายในสระ พื้น + ผนัง")
        bill.add(g, f"{tag}: {PL.MOSAIC_TEXT}", pq["mosaic"], "ตร.ม.", waste=8.0, mat_key=PL.MOSAIC_TEXT,
                 basis="ผิวภายในสระ พื้น + ผนัง")
        bill.add(g, f"{tag}: {PL.COPING_TEXT}", pq["coping"], "ม.", waste=5.0, mat_key=PL.COPING_TEXT,
                 basis="ความยาวรอบขอบสระ")
        bill.add(g, f"{tag}: ดินถมบดอัดใต้ลานสระ", pq["deck_fill"], "ลบ.ม.", waste=20.0, mat_key="ดินถม",
                 basis="พื้นที่ลานสระ × ความสูงจากดินเดิมถึงใต้พื้นลาน (ลานต่ำกว่าพื้นบ้าน 0.15 ม.)")
        concrete(g, f"{tag}: พื้นลานสระ คสล. หนา 0.10 ม.", pq["deck_conc"], "พื้นที่ลานสระ × 0.10 ม.")
        bill.add(g, f"{tag}: {PL.DECK_WPC}", pq["deck"], "ตร.ม.", waste=8.0, mat_key=PL.DECK_WPC,
                 basis="พื้นที่ลานสระ หักขอบสระ")
        bill.add(g, f"{tag}: ท่อ PVC ชั้น 13.5 Ø 2\" ระบบกรองพร้อมข้อต่อ", pq["pipe"], "ม.", waste=10.0,
                 mat_key="ท่อ PVC ชั้น 13.5 Ø 2\"", basis="สกิมเมอร์/หัวดูด → บ่อเครื่อง → หัวจ่าย")
        for desc, key in PL.EQUIP:
            n_ = pq["equip"].get(key, 0)
            bill.add(g, f"{tag}: {desc}", n_, "ชุด", mat_key=desc, only="mat",
                     basis="ตามที่วางในแบบ 3 มิติ" + (f" · {PL.ladder_treads(PL.layout(data))} ขั้น ห่างไม่เกิน 0.28 ม."
                                                    if key == "ladder" and PL.layout(data) else ""),
                     note="ราคาต่อชุด รวมติดตั้ง")
    # ทางลาดรถขึ้น (owner, 9 Dec «ให้มีสโลบ ทางรถขึ้นไปจอดด้วย»): the wedges the 3-D draws (wanic_carport.ramps)
    for r_ in CP.ramps(data):
        own = CP.layout(data) is not None and r_["rise"] == CP.SLAB_T and r_["side"] == "front" \
            and abs(r_["x0"] - CP.layout(data)["x0"]) < 1e-6
        tag_ = f"โรงจอดรถ {CP.layout(data)['cars']} คัน: " if own else ""
        concrete("external", f"{tag_}{CP.RAMP_TEXT}", r_["edge"] * r_["len"] * r_["rise"] / 2,
                 f"{r_['edge']:.2f} × {r_['len']:.2f} × {r_['rise']:.2f} ม. ÷ 2 (ลาด 1 : {CP.RAMP_RUN:g})")
    # ทางลาดผู้ใช้รถเข็นของอาคารสาธารณะ (owner 17 Dec, แบบอารยสถาปัตย์ของกรมโยธาฯ): the pieces the 3-D draws
    from core import wanic_access as AC
    aq = AC.quantities(data)
    if aq["area"]:
        concrete("external", AC.TEXT, aq["conc"], "พื้นหนา 0.10 ม. × กว้าง 1.20 ม. ตามความยาวลาด + ยกขอบ 2 ข้าง + ชานพัก")
        bill.add("external", "ทรายถมใต้ทางลาดและชานพัก บดอัดแน่น", aq["fill"], "ลบ.ม.", waste=20.0,
                 mat_key="ทรายถม", basis="ความสูงเฉลี่ยใต้พื้น × พื้นที่", ref="ว480 งานดิน")
        bill.add("external", "ทางลาดผู้ใช้รถเข็น: ผิวพื้นขัดหยาบกันลื่น", aq["area"], "ตร.ม.",
                 mat_key="กระเบื้องปูพื้นภายนอก (กันลื่น)", basis="พื้นทางลาด + ชานพัก", note="ราคาต่อ ตร.ม.")
        w_ = float(S.REBAR_WASTE[AC.BARS])
        bill.add("external", f"ทางลาดผู้ใช้รถเข็น: เหล็กเสริม {AC.BARS}@{AC.BAR_SP:.2f} ม. สองทาง",
                 aq["bar_m"] * S.REBAR_KG_M[AC.BARS], "กก.", waste=w_, mat_key=AC.BARS,
                 lab=labour.get(S.rebar_labour_key(AC.BARS), 0.0) / 1000.0, lab_code=S.rebar_labour_key(AC.BARS),
                 basis=f"พื้นที่ {aq['area']:.2f} ตร.ม. × 2 ทาง ÷ {AC.BAR_SP:.2f} = {aq['bar_m']:.2f} ม. × "
                       f"{S.REBAR_KG_M[AC.BARS]} กก./ม.", ref=f"หลักเกณฑ์ 4.1 ข้อ 4 (เผื่อ {w_:g}%)")
        bill.add("external", f"ทางลาดผู้ใช้รถเข็น: {AC.RAIL_TEXT}", aq["rail"], "ม.", waste=5.0,
                 mat_key="ราวจับ", basis=f"ราวทุกเส้น 2 ข้าง ตามความยาวลาด + ราวจับยื่นปลาย {AC.RAIL_OVER:.2f} ม.",
                 note="ราคาต่อเมตร รวมขาตั้ง " + str(aq["posts"]) + " ต้น")
    # เสาเอ็นเหล็กกล่องผนังหน้าจั่ว (owner, 30 Nov) — the studs the 3-D and the calculation use
    studs = B.gable_studs(data)
    if studs:                                   # a gable clad in board has its own frame, no studs (as the model)
        try:
            s_ = B.settings_of(data)
            if s_.get("gable_clad", True) and B.gable_cladding(B.roof_lines(data), s_):
                studs = []
        except Exception:                       # noqa: BLE001 - no roof lines: the studs as they are
            pass
    if studs:
        kg = sum((st_["zt"] - st_["z0"]) * st_["kg_m"] for st_ in studs)
        bill.add("roof", f"เสาเอ็น{B.stud_wall(data)} เหล็กกล่อง " + " / ".join(sorted({st_["name"] for st_ in studs})) +
                 " เชื่อมเพลทหัวเสา ทาสีกันสนิม",
                 round(kg * 1.05, 2), "กก.", mat_key=S.TUBE_KEY, lab_code="1.11.1",
                 basis=f"{len(studs)} ต้น ยาวรวม {sum(st_['zt'] - st_['z0'] for st_ in studs):.2f} ม. "
                       "× น้ำหนักต่อเมตร (เผื่อ 5%)", ref="ว480 1.11.1")
    # ห้องหน้าบ้าน (owner, 30 Nov): the entry steps and the railings, the lines the 3-D draws
    from core import wanic_porch as PO
    pq = PO.quantities(data)
    if pq["rooms"]:
        g = "external"
        if pq["steps"]:
            if pq.get("waist"):                      # ท้องบันไดเรียบ บนคานรับเชิงบันได (owner 18 Dec)
                concrete(g, f"บันไดขึ้นบ้าน ท้องบันไดหนา {pq['waist'] * 100:.0f} ซม. ({pq['risers']} ลูกตั้ง)",
                         pq["conc"], "รูปตัดขั้น + ท้องบันได × กว้าง + คานรับเชิงบันได "
                                     f"{PO.TOE[0]:.2f}×{PO.TOE[1]:.2f} ม.")
                formwork(g, "บันไดขึ้นบ้าน (ท้องบันได)", pq["form"], "ท้องบันได + ข้าง 2 ด้าน + ลูกตั้ง + คานรับเชิง")
            else:
                concrete(g, f"บันไดขึ้นหน้าบ้าน ({pq['risers']} ลูกตั้ง)", pq["conc"],
                         f"ขั้นบันไดตัน กว้าง × ลูกนอน {PO.GOING:.2f} ม. × สูงถึงดิน")
                formwork(g, "บันไดขึ้นหน้าบ้าน", pq["form"], "ข้างขั้นบันได 2 ด้าน + ลูกตั้ง")
            bars([(f"{pc['bar'].kind}{pc['bar'].d}", pc["length"] * pc["count"]) for pc in PO.bar_pieces(data)])
            if not pq.get("wood_steps"):                 # a ready-made set: wood-look boards (wanic_minimal)
              bill.add(g, "บันไดขึ้นหน้าบ้าน: ปูกระเบื้องลูกนอน-ลูกตั้ง", pq["tread_area"], "ตร.ม.",
                       mat_key="กระเบื้องปูพื้นภายนอก (กันลื่น)", basis="ลูกนอน + ลูกตั้ง ทุกขั้น",
                       ref="ว480 งานปูกระเบื้อง", note="ราคาต่อ ตร.ม.")
        if pq["rail"]:
            bill.add(g, "ราวกันตก/ราวจับหน้าบ้าน เหล็กกล่องดำ สูง 0.90 ม. (ราว 2\"x2\" ซี่ 1\"x1\" @0.12 ม.) "
                        "พร้อมทาสี", pq["rail"], "ม.", mat_key="ราวกันตกเหล็กกล่อง (ม.)",
                     basis="ยาวตามขอบที่เปิดโล่ง + ราวจับบันได 2 ข้าง", ref="ว480 1.11.1",
                     note="ราคาต่อเมตร รวมติดตั้ง")
    # Formwork labour tier by the project's total formwork area.
    tier = "1.8.1a" if form_total[0] >= 5000 else "1.8.1b"
    for ln in bill.lines:
        if ln["lab_code"].startswith("1.8.1"):
            ln["lab_code"] = tier
            ln["lab"] = round(labour.get(tier, 0.0), 2)
            ln["lab_total"] = round(ln["qty"] * ln["lab"], 2)
            ln["total"] = round(ln["mat_total"] + ln["lab_total"], 2)
    province = str((data or {}).get("province") or "")
    month = str((data or {}).get("price_month") or "")
    src = (data or {}).get("price_src") or {}
    where = (data or {}).get("price_note") or {}
    items = (data or {}).get("price_item") or {}
    unpriced = set()
    if province:
        for ln in bill.lines:
            k = ln["mat_key"]
            if not k:
                continue
            note = market_note(province, src.get(k), prices.get(k) or 0,
                               where.get(k, ""), items.get(k, ""))
            if note:
                ln["note"] = (ln["note"] + " · " if ln["note"] else "") + note
                if not prices.get(k):
                    unpriced.add(k)
        lsrc = (data or {}).get("labour_src") or {}
        if (data or {}).get("obec"):
            for ln in bill.lines:
                it = lsrc.get(ln["lab_code"])
                if it and ln["lab"]:
                    ln["note"] = (ln["note"] + " · " if ln["note"] else "") + \
                        f"ไม่มีในบัญชี ว480 — ใช้ค่าแรง สพฐ. ({it})"
            notes.append("งานของ สพฐ.: ค่าแรงใช้บัญชี ว480 กรมบัญชีกลางก่อน ราคาวัสดุใช้"
                         f"พาณิชย์จังหวัด{province}ก่อน — ที่ไม่มีจึงใช้บัญชี สพฐ. "
                         "(หมายเหตุบอกรหัสในบัญชี แก้ไขได้)")
        if unpriced:
            notes.append(f"ไม่พบราคาที่จังหวัด{province}ประกาศ {len(unpriced)} "
                         "รายการ — กด «🔎 ค้นหาราคาที่ขาดอัตโนมัติ» (จังหวัดข้างเคียง → ภาคเดียวกัน → ส่วนกลาง "
                         "พร้อมแหล่งที่มา) ที่ยังไม่มีให้สืบราคาตามท้องตลาด ณ จังหวัดนี้ แล้วกรอกใน"
                         "แท็บ «ฐานข้อมูลราคา»")
    if not province:
        notes.append("ยังไม่ได้เลือกจังหวัด — เลือกจังหวัดด้านบนเพื่อใช้ราคาวัสดุ"
                     "ของสำนักงานพาณิชย์จังหวัดนั้น")
    if not any(prices.values()):
        notes.append("ยังไม่มีราคาวัสดุ — กรอกราคาจากสำนักงานพาณิชย์จังหวัด "
                     "(หรือกด «ราคาตัวอย่าง» เพื่อทดลอง)")
    notes.append("ขนาดชิ้นส่วนและเหล็กเสริมเป็นค่าเริ่มต้น — "
                 "วิศวกรผู้ออกแบบต้องกำหนดตามแบบจริง")
    from core import wanic_mep as MEP

    def _mep_add(group, desc, qty, unit, **kw):
        return bill.add(group, desc, qty, unit, **kw)
    MEP.bill(data, E, _mep_add, labour)
    # วัตถุที่คัดลอกในโมเดล (owner, 27 Nov): more material and price, as built anew
    from core import wanic_copies as CP
    CP.copy_lines((data or {}).get("copies") or [], list(bill.lines), bill.add)
    if form_total[0]:
        # วัสดุในไม้แบบ (owner, 3 Dec «คิดไม้คร่าว ตะปู ฯลฯ ตามหลักเกณฑ์ราคากลาง»): what the m² of formwork above
        # holds by ข้อ 3.1.1 — shown for checking, priced in those lines already (not counted twice)
        A_ = form_total[0]
        for k, q_, u in S.FORMWORK_RECIPE:
            bill.add("slab" if any(ln["group"] == "slab" for ln in bill.lines) else "beam",
                     f"วัสดุไม้แบบ (ปริมาณในไม้แบบรวม {A_:,.2f} ตร.ม.) — {k}", A_ * q_, u,
                     basis=f"{A_:,.2f} ตร.ม. × {q_:g} {u}/ตร.ม.", only="none",
                     ref="หลักเกณฑ์ราคากลาง 2569 เล่ม 2 ข้อ 3.1.1 A(0.133)+B(0.774)+C(0.25)",
                     note="รวมอยู่ในราคาไม้แบบต่อ ตร.ม. แล้ว — แสดงปริมาณเพื่อตรวจสอบ ไม่คิดราคาซ้ำ")
    from core import wanic_categories as CG
    for ln in bill.lines:
        ln["cat"] = CG.line_category(ln["group"], ln["desc"])
    # the items typed in for หมวด 16–19 (ครุภัณฑ์ วัสดุ)
    for it in (data or {}).get("extra_items") or []:
        try:
            cat = int(it.get("cat", 16))
            qty = float(it.get("qty") or 0)
        except (TypeError, ValueError):
            continue
        if cat not in CG.EXTRA or qty <= 0:
            continue
        ln = bill.add("extra", str(it.get("desc") or CG.NAME[cat]), qty,
                      str(it.get("unit") or "ชุด"), mat=float(it.get("mat") or 0),
                      lab=float(it.get("lab") or 0),
                      ref=CG.CATEGORIES[cat - 1][3], note=str(it.get("note") or ""))
        if ln is not None:
            ln["cat"] = cat
            ln["extra_id"] = it.get("id", "")
    # เฟอร์นิเจอร์และเครื่องใช้ในโมเดล → หมวด 16 ครุภัณฑ์: no Factor F, VAT 7 %, labour ≤ 30 % of
    # the material (the owner — editable in the options)
    if o.get("furniture", True):
        from core import wanic_catalog as CATF
        pct = min(max(float(o.get("furn_lab_pct", FURN_LAB_MAX) or 0.0), 0.0), FURN_LAB_MAX)
        counts: dict = {}
        for e in E["fixtures"]:
            t = (e.get("fx") or {}).get("type")
            if (t in CATF.FURNITURE and t not in BATH_BUILT_IN) or t == "PL":     # PL: the plant pots, decor too
                counts[t] = counts.get(t, 0) + 1
        for t, n_ in sorted(counts.items(), key=lambda kv: CATF.DECOR[kv[0]][0]):
            name = CATF.DECOR[t][0]
            key = FURN_KEY + name
            need.setdefault(key, "ชุด")                   # listed in the price table to be typed in
            mp = 0.0 if zero else float(prices.get(key) or 0.0)
            ln = bill.add("extra", f"ครุภัณฑ์: {name}", n_, "ชุด", mat=mp, mat_key=key,
                          lab=round(mp * pct / 100.0, 2),
                          basis=f"เฟอร์นิเจอร์ในโมเดล {n_} ชุด · ค่าแรงติดตั้ง/ขนส่ง {pct:g} % ของค่าวัสดุ",
                          ref="หมวด 16 ครุภัณฑ์ — ไม่คูณ Factor F · บวกภาษีมูลค่าเพิ่ม 7 %",
                          note="กรอกราคาในแท็บฐานข้อมูลราคา (ชื่อ «" + key + "»)")
            if ln is not None:
                ln["cat"] = 16
                ln["furniture"] = t
    if view is not None:                                  # BOQ ตามโมเดล: only what is in it and shown
        gone = [ln for ln in bill.lines if not line_shown(ln, view)]
        bill.lines[:] = [ln for ln in bill.lines if line_shown(ln, view)]
        if gone:                                          # the back-up sheet leaves out the hidden members too
            from core import wanic_backup as BK_          # (review 29 Dec: «ไม่ตรงกับ BOQ» on the hidden layers)
            backup[:] = [r for r in backup if BK_._lines_for(bill.lines, r["line"]) or
                         not BK_._lines_for(gone, r["line"])]
    # BOQ แยกรายอาคาร (owner, 8 Dec «แยก BOQ ออกแต่ละอาคาร»): the car port on its own, the buildings without it
    scope = (data or {}).get("_scope")
    if scope in ("carport", "main", "dome", "boxing"):
        from core import wanic_carport as CP_
        from core import wanic_dome as DM_
        from core import wanic_boxing as BX_
        own = {"carport": CP_.TAG, "dome": DM_.TAG, "boxing": BX_.TAG}

        def _keep(ln):
            d_ = ln["desc"]
            if scope == "main":
                return CP_.TAG not in d_ and DM_.TAG not in d_ and BX_.TAG not in d_
            return own[scope] in d_
        bill.lines[:] = [ln for ln in bill.lines if _keep(ln)]
    groups = []
    if o.get("boq_by", "cat15") == "cat15":
        # the 15 หมวดงาน (งานเตรียมพื้นที่ … งานอื่นๆ)
        for no, _name, _icon, _ex in CG.CATEGORIES:
            rows = [ln for ln in bill.lines if ln["cat"] == no]
            if rows:
                groups.append((f"c{no}", CG.title(no), rows))
    else:
        for key, th in GROUPS:
            rows = [ln for ln in bill.lines if ln["group"] == key]
            if rows:
                groups.append((key, th, rows))
        for no in CG.EXTRA:
            rows = [ln for ln in bill.lines if ln.get("cat") == no]
            if rows:
                groups.append((f"c{no}", CG.title(no), rows))
    for ln in bill.lines:
        if ln["mat_key"]:
            need.setdefault(ln["mat_key"], S.price_unit(ln["mat_key"]) or
                            ln["unit"])
    if form_total[0]:
        for k, _q, u in S.FORMWORK_RECIPE:
            need.setdefault(k, u)
    # แบบนำเข้าไม่สมบูรณ์ (owner, 3 Dec): what the program added says so on its lines and in the notes
    from core import wanic_import_fill as IF
    IF.boq_notes(data, bill.lines, notes)
    recipes = [b_ for b_ in (recipe_breakdown(c_, p_) for c_, p_ in used.items()) if b_]
    return {"lines": bill.lines, "groups": groups, "need": need, "backup": backup, "rebar_by": rebar_by,
            "recipes": recipes,
            "totals": _totals(bill.lines), "rebar": rebar, "notes": notes,
            "province": province, "price_month": month,
            "price_ref": price_ref(province, month),
            "footer": footer("WANIC ออกแบบอาคาร"),
            "zero": zero, "missing": sum(1 for ln in bill.lines if ln.get("missing"))}


#: ชื่อยี่ห้อในชื่อสินค้าของบัญชีราคา (owner 16 Dec «ลบชื่อยี่ห้อ» · «ไม่ต้องโฆษณาปูน»): «ตรา…» and the brand
#: words the lists carry — the price is still matched on the full title, only the note leaves them out
BRAND_WORDS = ("ซีแพคโมเนีย", "ซีแพค", "CPAC", "SCG", "เอสซีจี")


def strip_brand(text: str) -> str:
    import re
    t = re.sub(r"(^|\s)ตรา\s*\S+", " ", str(text or ""))       # «ตราช้าง» — not «อัตรา»
    for w in BRAND_WORDS:
        t = re.sub(r"\s*" + re.escape(w), "", t, flags=re.I)
    return re.sub(r"\s{2,}", " ", t).strip()


def market_note(province: str, src, price: float, where: str = "",
                item: str = "") -> str:
    """The หมายเหตุ of a line's material price: the commerce office's item
    it came from (without its brand), or that the province does not announce one."""
    item = strip_brand(item)
    if src == "พาณิชย์" and price:
        return f"ราคาพาณิชย์จ.{province}: {item}" if item else ""
    if src == "ข้างเคียง" and price:
        return (f"ไม่พบราคาที่จังหวัด{province}ประกาศ — ใช้ราคาพาณิชย์จังหวัดข้างเคียง"
                + (f" ({item})" if item else ""))
    if src == "จังหวัดอื่น" and price:
        return (f"ไม่พบราคาที่จังหวัด{province}และจังหวัดข้างเคียงประกาศ — ราคาพาณิชย์จังหวัดที่ใกล้ที่สุดที่มีเป็นราคาอ้างอิง"
                + (f" ({item})" if item else "")
                + " · ต้องสืบราคาในท้องที่และจัดทำบันทึกการสืบราคา (ประกาศหลักเกณฑ์ราคากลาง 2569 ข้อ 9.3.3)")
    if src == "ร้านค้า" and price:
        return (f"ไม่พบราคาที่จังหวัด{province}ประกาศ — ใช้ราคาร้านค้า"
                + (f" ({where})" if where else "") + " · แนบบันทึกการสืบราคา (ข้อ 9.3.3)")
    if src == "สพฐ." and price:
        return (f"ไม่พบราคาที่จังหวัด{province}ประกาศ — ใช้ราคาวัสดุ สพฐ."
                + (f" ({item})" if item else ""))
    if src == "ตัวอย่าง" and price:
        return "ราคาตัวอย่าง — ไม่ใช่ราคาที่จังหวัดประกาศ"
    if not price:
        return (f"ไม่พบราคาที่จังหวัด{province}ประกาศ — ต้องใช้ราคาตามท้องตลาด "
                f"ณ จังหวัด{province}")
    if src in ("ท้องตลาด", "กรอกเอง", None):
        return (f"ไม่พบราคาที่จังหวัด{province}ประกาศ — ใช้ราคาตามท้องตลาด"
                + (f" ({where})" if where else ""))
    return ""


def price_ref(province: str, month: str = "") -> str:
    """``ราคาวัสดุ: สำนักงานพาณิชย์จังหวัด… ประจำเดือน …`` (or "")."""
    if not province:
        return ""
    office = ("สำนักงานพาณิชย์จังหวัด" + province if province != "กรุงเทพมหานคร"
              else "กระทรวงพาณิชย์ (กรุงเทพมหานคร)")
    return f"ราคาวัสดุ: {office}" + (f" ประจำเดือน {month}" if month else "")


def _footing_more(f) -> dict:
    """เหล็กรัดรอบ และ เหล็กเสริมพิเศษ ของฐานราก (ตารางถอดแบบของ อ.โสภณ): from the footing's library
    fields «ring» (e.g. «2-DB12» = 2 rings round at the cover 7.5 cm, lapped) and «extra» (e.g. «4-DB16» =
    4 more bars each way over the full width) — none when the fields are empty.
    {key: (label, n, size, length)}"""
    from core import wanic_rc as R_
    out = {}
    w, l = float(f.get("w") or 0), float(f.get("l") or 0)
    rg = R_.parse_bar(str(f.get("ring") or ""))
    if rg and rg.n:
        per = 2 * (max(w - 0.15, 0) + max(l - 0.15, 0)) + R_.lap_length(rg)
        out["ring"] = ("เหล็กรัดรอบ", int(rg.n), f"{rg.kind}{rg.d}", per)
    ex = R_.parse_bar(str(f.get("extra") or ""))
    if ex and ex.n:
        out["extra_w"] = ("เหล็กเสริมพิเศษ แนวกว้าง", int(ex.n), f"{ex.kind}{ex.d}", w)
        out["extra_l"] = ("เหล็กเสริมพิเศษ แนวยาว", int(ex.n), f"{ex.kind}{ex.d}", l)
    return out


def _grid_axes(E):
    """The grid lines as the drawings name them: x → 1, 2, 3 …; y → A, B, C …"""
    try:
        pts = B.foot_nodes(E)
    except Exception:                                  # pragma: no cover - no footings
        pts = []
    return sorted({round(p[0], 3) for p in pts}), sorted({round(p[1], 3) for p in pts})


def _axis(i: int) -> str:
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    return letters[i] if i < len(letters) else f"A{i - len(letters) + 1}"


def _grid_at(xs, ys, x, y) -> str:
    """«B-3» on the grid; a point off it: the nearest lines and the offset (m)."""
    def near(vals, v):
        if not vals:
            return None, 0.0
        i = min(range(len(vals)), key=lambda k: abs(vals[k] - v))
        return i, v - vals[i]
    i, dx = near(xs, float(x))
    j, dy = near(ys, float(y))
    if i is None or j is None:
        return f"({float(x):.2f}, {float(y):.2f})"
    t = f"{_axis(j)}-{i + 1}"
    off = [f"{d:+.2f}" for d in (dx, dy) if abs(d) > 0.005]
    return t + (f" ({', '.join(off)} ม.)" if off else "")


def ROLE_beam(floor, n) -> str:  # noqa: N802 — reads as a lookup
    return B.ROLE_DEFAULT["GB" if floor == 0 else "B"]


def _col_half(E, lib, p, level) -> float:
    """Half the width of the column standing at ``p`` for a beam level."""
    rows = E["stumps"] if level == 0 else [
        c for c in E["columns"] if c["floor"] == level - 1]
    for c in rows:
        if abs(c["x"] - p[0]) < 1e-6 and abs(c["y"] - p[1]) < 1e-6:
            return float(lib[c["mark"]]["b"]) / 2
    return float(lib["C1"]["b"]) / 2


def slab_t_sides(E, lib, beam) -> tuple:
    """The slab thickness on each side of a suspended beam, (−side, +side) across its line (−y/+y for a
    beam along x, −x/+x along y): 0 where no slab meets it — the outer face of an edge beam is formed
    full depth (owner 25 Dec «ตรวจสอบ ไม้แบบ ว่าถูกต้อง ตามหลักหรือไม่»)."""
    if beam.get("roof") or beam.get("ground"):
        return 0.0, 0.0
    from core import wanic_building as B
    k = beam["level"]
    (x0, y0), (x1, y1) = beam["p0"], beam["p1"]
    b = float((lib.get(beam["mark"]) or {}).get("b", 0.2))
    horiz = abs(y1 - y0) <= abs(x1 - x0)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    out = []
    for sg in (-1, 1):
        px, py = (mx, my + sg * (b / 2 + 0.15)) if horiz else (mx + sg * (b / 2 + 0.15), my)
        ts = [float((lib.get(e["mark"]) or {}).get("t", 0.10)) for e in E["slabs"]
              if e["floor"] == k and B.room_at([e["room"]], px, py) is not None]
        out.append(max(ts) if ts else 0.0)
    return tuple(out)


def _slab_t_at(E, lib, beam) -> float:
    """Slab thickness meeting a suspended beam (0 under a roof)."""
    if beam["roof"]:
        return 0.0
    k = beam["level"]
    ts = [float(lib[e["mark"]]["t"]) for e in E["slabs"] if e["floor"] == k]
    return max(ts) if ts else 0.0


VAT_PCT = 7.0


def _totals(lines) -> dict:
    """Material, labour, the ค่างานต้นทุน (หมวด 1–15 and 17), Factor F
    (กรมบัญชีกลาง ว 481, งานก่อสร้างอาคาร: no advance payment, no
    retention, VAT 7 % — the usual case; the takeoff can set others), and
    what is priced without F: ครุภัณฑ์จัดซื้อ + VAT 7 %, วัสดุ, วัสดุคงทน.
    ``with_f`` is the whole price: work × F + those."""
    from core import wanic_categories as CG
    mat = round(sum(ln["mat_total"] for ln in lines), 2)
    lab = round(sum(ln["lab_total"] for ln in lines), 2)
    no_f = [ln for ln in lines if ln.get("cat") in CG.NO_F]
    cost = round(sum(ln["total"] for ln in lines) - sum(ln["total"] for ln in no_f), 2)
    buy = round(sum(ln["total"] for ln in no_f if ln.get("cat") in CG.ADD_VAT), 2)
    buy_vat = round(buy * VAT_PCT / 100.0, 2)
    supply = round(sum(ln["total"] for ln in no_f if ln.get("cat") not in CG.ADD_VAT), 2)
    F, note = factor_f(cost)
    after_f = round(cost * F, 2)
    return {"mat": mat, "lab": lab, "total": round(mat + lab, 2), "work": cost,
            "F": F, "f_note": note, "after_f": after_f, "equip": buy,
            "equip_vat": buy_vat, "supply": supply,
            "no_f": round(buy + buy_vat + supply, 2),
            "with_f": round(after_f + buy + buy_vat + supply, 2)}


def factor_f(cost: float) -> tuple[float, str]:
    """(Factor F, how it was found) for a building whose ค่างานต้นทุน is
    ``cost`` baht — 1.0 for nothing to price."""
    if cost <= 0:
        return 1.0, ""
    from core import wanic_factor_f as FF
    try:
        r = FF.lookup(cost, kind="building")
        return r.value, r.note()
    except ValueError as e:                        # pragma: no cover - table gap
        return 1.0, str(e)


# ---------------------------------------------------------------------------
# Hand-off to WANIC ถอดปริมาณ (ปร.1–ปร.4)
# ---------------------------------------------------------------------------

def to_rates(result) -> list[dict]:
    """The BOQ as manual-quantity price lines for the takeoff, one category
    per หมวด, so its ปร.1–ปร.4 workbook prints them."""
    from core.wanic_takeoff import new_rate
    out = []
    gi = 0
    for _key, th, rows in result["groups"]:
        gi += 1
        for li, ln in enumerate(rows, 1):
            note = ln["ref"]
            if ln["waste"]:
                note = f"เผื่อ {ln['waste']:g}% · " + note
            if ln["note"]:
                note += " · " + ln["note"]
            if ln.get("missing") and "ยังไม่มีราคา" not in note:
                note = "⚠ ยังไม่มีราคา · " + note           # exported before priced (owner 20 Dec): marked
            cat = ln.get("cat")
            section = ("equip" if cat == 16 else "supply" if cat == 18 else
                       "durable" if cat == 19 else "work")
            out.append(new_rate(
                id=f"std{gi}.{li}", category=th, code=f"{gi}.{li}",
                desc=ln["desc"], by="all", value="", qty="manual",
                manual_qty=ln["qty"], unit=ln["unit"], mat=ln["mat"],
                lab=ln["lab"], note=note, section=section,
                missing=list(ln.get("missing") or [])))      # ปร.1 shows the dashed cells (owner 30 Dec)
    return out


#: where a material price came from (``data["price_src"]``), in the words of the status
SOURCE_TH = {"พาณิชย์": "พาณิชย์จังหวัดที่ก่อสร้าง", "ข้างเคียง": "พาณิชย์จังหวัดข้างเคียง",
             "ส่วนกลาง": "ราคาส่วนกลาง (กรุงเทพมหานคร)", "จังหวัดอื่น": "พาณิชย์จังหวัดอื่น (ใกล้ที่สุดที่มี)",
             "สพฐ.": "บัญชีราคา สพฐ.", "ร้านค้า": "ราคาร้านค้า (สืบราคา พร้อมแหล่งที่มา)",
             "ท้องตลาด": "สืบราคาท้องตลาด/กรอกเอง", "กรอกเอง": "สืบราคาท้องตลาด/กรอกเอง",
             "ตัวอย่าง": "ราคาตัวอย่าง (ไม่ใช่ราคาจริง)",
             "อ้างอิง": "ราคาอ้างอิงท้องตลาด (พาณิชย์ไม่มีรายการนี้ — แก้เป็นราคาสืบจริงได้)"}


def price_status(data, result) -> dict:
    """การหาราคาวัสดุตอนนี้ (owner, 27 Nov — «หลังจากนำข้อมูลเข้ามาทั้ง 2 กรณีแล้ว ยังมีอีกกี่รายการ
    ที่ยังไม่ได้บันทึก»): of the materials the bill needs, how many are priced and from where
    (the province, which neighbouring provinces, central, typed in) and how many are still
    missing — as kinds of material and as BOQ lines (one line may need several materials,
    one material may be in several lines)."""
    data = data or {}
    prices = prices_of(data)
    src = data.get("price_src") or {}
    item = data.get("price_item") or {}
    need = list((result or {}).get("need") or {})
    by: dict = {}
    neighbours: dict = {}
    missing = []
    for k in need:
        if not float(prices.get(k) or 0) > 0:
            missing.append(k)
            continue
        th = SOURCE_TH.get(src.get(k) or ("อ้างอิง" if k in S.MARKET_REF and k not in (data.get("prices") or {})
                                         else None), "สืบราคาท้องตลาด/กรอกเอง")
        by[th] = by.get(th, 0) + 1
        if src.get(k) in ("ข้างเคียง", "จังหวัดอื่น"):
            nb = str(item.get(k, "")).split(":", 1)[0].replace("จ.", "").strip() or "ไม่ระบุ"
            neighbours[nb] = neighbours.get(nb, 0) + 1
    lines = missing_lines(result)
    return {"province": str(data.get("province") or ""), "need": len(need), "priced": len(need) - len(missing),
            "by": by, "neighbours": neighbours, "missing": missing, "lines": len((result or {}).get("lines") or []),
            "missing_lines": len(lines), "missing_line_names": [ln["desc"] for ln in lines]}


def status_rows(st: dict) -> list:
    """The status as rows (for the CSV and the window)."""
    rows = [["สถานะการหาราคาวัสดุ (ณ วันที่บันทึก)"],
            ["จังหวัดที่ก่อสร้าง", st["province"] or "ยังไม่ได้เลือก"],
            ["วัสดุที่ต้องมีราคา (ชนิด)", st["need"]],
            ["มีราคาแล้ว (ชนิด)", st["priced"]]]
    for th, n in sorted(st["by"].items(), key=lambda t: -t[1]):
        rows.append(["  — " + th, n])
    for nb, n in sorted(st["neighbours"].items(), key=lambda t: -t[1]):
        rows.append(["      จังหวัด" + nb, n])
    rows += [["ยังไม่มีราคา (ชนิด)", len(st["missing"])],
             ["บรรทัด BOQ ทั้งหมด", st["lines"]],
             ["บรรทัด BOQ ที่ยังไม่มีราคา (แถวสีส้ม)", st["missing_lines"]],
             ["หมายเหตุ", "วัสดุ 1 ชนิดอาจอยู่หลายบรรทัด และ 1 บรรทัดอาจใช้วัสดุหลายชนิด — "
                          "ตัวเลขชนิดกับบรรทัดจึงไม่เท่ากัน · บรรทัดจะหายจากสีส้มเมื่อวัสดุทุกชนิดของบรรทัดนั้นมีราคา"]]
    if st["missing"]:
        rows.append(["วัสดุที่ยังไม่มีราคา", " · ".join(st["missing"])])
    return rows


def csv_text(result, status: dict | None = None) -> str:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    if status is not None:
        for r in status_rows(status):
            w.writerow(r)
        w.writerow([])
    w.writerow(["หมวด", "ลำดับ", "รายการ", "ปริมาณสุทธิ", "เผื่อ %",
                "ปริมาณ", "หน่วย", "ค่าวัสดุ/หน่วย", "ค่าวัสดุ",
                "ค่าแรง/หน่วย", "ค่าแรง", "รวม", "ที่มา", "การคำนวณ", "หมายเหตุ", "สถานะราคา"])
    for gi, (_k, th, rows) in enumerate(result["groups"], 1):
        for li, ln in enumerate(rows, 1):
            w.writerow([th, f"{gi}.{li}", ln["desc"], f"{ln['net']:.4f}",
                        f"{ln['waste']:g}", f"{ln['qty']:.2f}", ln["unit"],
                        f"{ln['mat']:.2f}", f"{ln['mat_total']:.2f}",
                        f"{ln['lab']:.2f}", f"{ln['lab_total']:.2f}",
                        f"{ln['total']:.2f}", ln["ref"], ln["basis"], ln.get("note", ""),
                        ("ยังไม่มี" + "และ".join(ln["missing"])) if ln.get("missing") else "มีราคาแล้ว"])
    t = result["totals"]
    w.writerow(["", "", "รวมค่างานต้นทุน", "", "", "", "", "",
                f"{t['mat']:.2f}", "", f"{t['lab']:.2f}", f"{t['total']:.2f}",
                "", ""])
    w.writerow([result.get("footer", footer())])
    return buf.getvalue()


def parts_summary(results) -> list:
    """ใบสรุปรายอาคาร: [(label, material, labour, cost, Factor F, with F)] of every building, then the sum
    (owner, 8 Dec «แยก BOQ ออกแต่ละอาคาร»: one page that adds them up)."""
    rows = []
    for lab, res_ in results:
        t = (res_ or {}).get("totals") or _totals([])
        rows.append((lab, t["mat"], t["lab"], t["total"], t["F"], t["with_f"]))
    if rows:
        rows.append(("รวมทุกอาคาร", *(round(sum(r[i] for r in rows), 2) for i in (1, 2, 3)), None,
                     round(sum(r[5] for r in rows), 2)))
    return rows


def parts_notes(results) -> list:
    """The summary's warnings: every building with lines still unpriced (review 23 Dec)."""
    out = []
    for lab, res_ in results:
        n = int((res_ or {}).get("missing") or 0)
        if n:
            out.append(f"⚠ {lab}: ยังไม่มีราคาวัสดุ {n} รายการ — ยอดรวมยังไม่ครบ ยังไม่ใช่ราคากลาง")
    return out


SUMMARY_HEAD = ("อาคาร", "ค่าวัสดุ (บาท)", "ค่าแรง (บาท)", "ค่างานต้นทุน (บาท)", "Factor F", "ราคารวม Factor F (บาท)")


def parts_summary_csv(rows, title: str = "", notes=()) -> str:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"สรุปราคาค่าก่อสร้างแยกรายอาคาร {title}".strip()])
    w.writerow(SUMMARY_HEAD)
    for r in rows:
        w.writerow([r[0]] + [("" if v is None else f"{v:.4f}" if i == 3 else f"{v:.2f}")
                             for i, v in enumerate(r[1:], 0)])
    for t in notes or ():
        w.writerow([t])
    return buf.getvalue()


def boq_parts(data) -> list:
    """BOQ แยกรายอาคาร (owner, 8 Dec): ``[(label, data)]`` — every separate building of the plan (without the
    car port), then the car port when there is one; one entry = the job is one building."""
    import copy as _copy
    from core import wanic_carport as CP
    n = len(B.buildings(data))
    out = []
    from core import wanic_dome as DM0
    from core import wanic_boxing as BX0
    alone = not any(f.get("rooms") for f in (data or {}).get("floors") or []) and \
        (DM0.enabled(data) or BX0.enabled(data))       # a dome or a boxing camp with no house: no «อาคารหลัก»
    for k in range(0 if alone else max(n, 1)):
        d = B.building_data(data, k) if n > 1 else _copy.deepcopy(data)
        d["_scope"] = "main"
        out.append((f"อาคาร {k + 1}" if n > 1 else "อาคารหลัก", d))
    if CP.layout(data) is not None:
        d = _copy.deepcopy(data)
        d["_scope"] = "carport"
        d["extra_items"], d["copies"] = [], []
        out.append(("โรงจอดรถ", d))
    from core import wanic_dome as DM
    from core import wanic_boxing as BX
    if ((data or {}).get("dome") or {}).get("on"):
        d = _copy.deepcopy(data)
        d["_scope"] = "dome"
        d["extra_items"], d["copies"] = [], []
        out.append(("โดมคลุมสนาม", d))
    if BX.enabled(data):
        d = _copy.deepcopy(data)
        d["_scope"] = "boxing"
        d["extra_items"], d["copies"] = [], []
        out.append((BX.TAG, d))
    return out
