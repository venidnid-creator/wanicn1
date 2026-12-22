# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Every object made in the model gets its own layer and its price (owner, 8 Dec «เมื่อมีการสร้างวัตถุใด ๆ
ผมต้องการให้สร้างเลเยอร์ออโต้ได้เลย และให้มีราคาค่าแรงตาม ว480 ด้วย สำหรับราคาวัสดุ ให้เป็นไปตามแต่ละจังหวัด
ในการค้นหาราคาพาณิชย์จังหวัด» · «หากมีการเลือกใช้บัญชี สพฐ. ให้มีทั้งค่าแรงและค่าวัสดุ»).

* :func:`auto_layer` — an object inserted on no layer (Layer 0) goes on a layer named for what it is
  (a WANIC โปรไฟล์ member by its family, a building part by its kind, any other group by its name),
  created when the model does not have it yet.
* :func:`price_rows` — the rows the Properties panel shows for an object that carries no price of its own:
  quantity, material price per unit from the job's price list (the province's พาณิชย์จังหวัด prices, the
  ones the BOQ uses), labour per unit from ว480, the amounts. In a สพฐ. job both the material and the labour
  come from the สพฐ. list (:func:`core.wanic_quantities.prices_of` / ``labour_of`` keep its rows then).
"""
from __future__ import annotations

DEFAULT_LAYER = "Layer 0"
BUILDING_KEY = "wanic_building"
STEEL_KEY = "เหล็กรูปพรรณ (ทั่วไป)"
STEEL_LAB = "1.11.1"
CONCRETE_LAB = "1.7a"


def _profile(g):
    from core import wanic_profiles as P
    return P.member_record(g)


def layer_for(g) -> str:
    """The layer an object belongs on, by what it is."""
    rec = _profile(g)
    if rec is not None:
        from core import wanic_profiles as P
        fam = P.FAMILIES.get(rec.get("family") or "", {})
        return str(fam.get("name") or "โปรไฟล์")
    wb = ((getattr(g, "ext", None) or {}).get(BUILDING_KEY)) or {}
    if wb.get("kind"):
        try:
            from core import wanic_building as B
            n = B.layer_name(g, "name")
            if n:
                return n
        except Exception:                             # noqa: BLE001 — the name below still serves
            pass
    name = str(getattr(g, "name", "") or "").split(" · ")[0].strip()
    return name or "วัตถุ"


def auto_layer(scene, g) -> str | None:
    """Put ``g`` on its own layer when it has none (Layer 0) — the layer made when missing. Returns the
    layer name, or None when the object already had a layer of its own."""
    cur = getattr(g, "layer", None)
    if cur and cur != DEFAULT_LAYER:
        return None
    name = layer_for(g)
    if not name or name == DEFAULT_LAYER:
        return None
    layers = getattr(scene, "layers", None)
    missing = layers is not None and name not in {getattr(ly, "name", None) for ly in layers}
    if missing and _a_copy(scene, g):
        # a copy of something already in the model (Paste, another copy of a component): it takes the layer
        # named for it when there is one, but makes none — a new layer redoes every placement of a big model
        return None
    g.layer = name
    if missing:
        try:
            from core.layers import Layer
        except ImportError:                           # pragma: no cover — older layer module
            from core.insert import Layer  # type: ignore
        layers.append(Layer(name))
    return name


def _a_copy(scene, g) -> bool:
    """Whether ``g`` shares its mesh with an object at the top of the model (an instance copy)."""
    if getattr(g, "xform", None) is None:
        return False
    mesh = g.mesh
    return any(o is not g and o.mesh is mesh for o in (getattr(scene, "groups", None) or ()))


def job_data(scene) -> dict:
    """The job's price settings (province, prices, labour, สพฐ.) kept by WANIC ออกแบบอาคาร."""
    data = (getattr(scene, "plugin_data", {}) or {}).get(BUILDING_KEY)
    return data if isinstance(data, dict) else {}


def _rates(data):
    from core import wanic_quantities as Q
    return Q.prices_of(data), Q.labour_of(data)


#: an object that is not a profile member is priced by what its name, layer or material say it is
#: (owner, 8 Dec — «ทำให้ครบทั้งหมด»: every object, not only the profile members)
_KINDS = [
    (("เหล็ก", "steel", "Steel", "STEEL"), "steel"),
    (("ไม้", "wood", "Wood", "timber", "Timber"), "wood"),
    (("คอนกรีต", "คสล", "ค.ส.ล", "concrete", "Concrete", "CONCRETE", "ฐานราก", "ตอม่อ", "เสา", "คาน", "พื้น"),
     "concrete"),
]
WOOD_KEY = "ไม้ยาง 1½\"×3\""          # the job's timber price (ลบ.ฟ.)
WOOD_LAB = None                       # ว480 has no timber-framing item: the labour typed in the BOQ
FT3 = 35.3147                         # cubic feet a cubic metre


def _words(g) -> str:
    mat = (getattr(g, "material", None) or {})
    return " ".join(str(x) for x in (getattr(g, "name", ""), getattr(g, "layer", ""),
                                      mat.get("mat", "") if isinstance(mat, dict) else ""))


def _volume(g):
    try:
        from core.bim import face_set_volume
        v = face_set_volume(list(g.mesh.faces))
    except Exception:                                  # noqa: BLE001 — not a closed solid
        v = None
    return abs(float(v)) if v else None


def quantity(g):
    """(what, qty, unit, material key, labour code) of an object, or None."""
    rec = _profile(g)
    if rec is None:
        return _generic(g)
    from core import wanic_profiles as P
    fam = rec.get("family") or ""
    params = rec.get("params") or {}
    L = float(rec.get("length") or 0.0)
    if L <= 0:
        return None
    if (P.FAMILIES.get(fam) or {}).get("steel"):
        kg = P.weight_per_m(fam, params) * L
        return (f"{P.FAMILIES[fam]['name']} {rec.get('label', '')}".strip(), kg, "กก.", STEEL_KEY, STEEL_LAB)
    from core import wanic_quantities as Q
    v = float(rec.get("area") or 0.0) * L
    return (f"คอนกรีต {rec.get('label', '')}".strip(), v, "ลบ.ม.", Q.CONCRETE, CONCRETE_LAB)


def _generic(g):
    """Any other object: by its kind (its words) and its solid volume; a component of no known kind is
    priced by the set (its name the price key, typed in the BOQ's price list)."""
    if (((getattr(g, "ext", None) or {}).get(BUILDING_KEY)) or {}).get("kind"):
        return None                                   # a building part: its own prices (wanic_partprice)
    words = _words(g)
    kind = next((k for ws, k in _KINDS if any(w in words for w in ws)), None)
    vol = _volume(g)
    name = str(getattr(g, "name", "") or "วัตถุ").split(" · ")[0].strip() or "วัตถุ"
    if kind and vol:
        if kind == "steel":
            return (f"{name} (เหล็ก)", vol * 7850.0, "กก.", STEEL_KEY, STEEL_LAB)
        if kind == "wood":
            return (f"{name} (ไม้)", vol * FT3, "ลบ.ฟ.", WOOD_KEY, WOOD_LAB)
        from core import wanic_quantities as Q
        return (f"{name} (คอนกรีต)", vol, "ลบ.ม.", Q.CONCRETE, CONCRETE_LAB)
    is_comp = getattr(g, "is_component", None)
    if callable(is_comp) and is_comp():
        return (name, 1.0, "ชุด", name, "")
    return None


def price_rows(g, data) -> list:
    """The price rows of an object (empty when it is not one that can be priced this way)."""
    q = quantity(g)
    if q is None:
        return []
    what, qty, unit, mat_key, lab_code = q
    prices, labour = _rates(data)
    mat = float(prices.get(mat_key) or 0.0)
    lab = float(labour.get(lab_code) or 0.0) if lab_code else 0.0
    obec = bool((data or {}).get("obec"))
    prov = str((data or {}).get("province") or "")
    src = ("บัญชี สพฐ." if obec else f"พาณิชย์จังหวัด{prov}" if prov else "ยังไม่ได้เลือกจังหวัด")
    lab_src = "บัญชี สพฐ." if obec and lab_code in ((data or {}).get("labour_src") or {}) else "ว480"
    return [["— ราคา —", what],
            ["ปริมาณ", f"{qty:,.3f} {unit}"],
            ["ราคาวัสดุ/หน่วย", (f"{mat:,.2f} บาท/{unit} ({src})" if mat else
                                 f"ยังไม่มีราคา ({src} — เลือกจังหวัด/ใส่ราคาใน BOQ)")],
            ["ค่าแรง/หน่วย", (f"{lab:,.2f} บาท/{unit} ({lab_src} {lab_code})" if lab_code else
                              "ไม่มีรายการใน ว480 — ใส่ค่าแรงใน BOQ" if lab_code is None else
                              "รวมในราคาชุด (ติดตั้ง/ขนส่ง)")],
            ["ค่าวัสดุ", f"{qty * mat:,.2f} บาท"],
            ["ค่าแรง", f"{qty * lab:,.2f} บาท"],
            ["รวม", f"{qty * (mat + lab):,.2f} บาท (ยังไม่คูณ Factor F)"]]


def info_rows(g, scene) -> list:
    """Rows for the Properties panel of an object that is not a WANIC building part."""
    rec = _profile(g)
    lay = ["เลเยอร์", str(getattr(g, "layer", "") or DEFAULT_LAYER)]
    if rec is None:
        if (((getattr(g, "ext", None) or {}).get(BUILDING_KEY)) or {}).get("kind"):
            return []
        vol = _volume(g)
        rows = [["ชนิด", "วัตถุทั่วไป"], lay]
        if vol:
            rows.append(["ปริมาตร", f"{vol:,.4f} ลบ.ม."])
        pr = price_rows(g, job_data(scene))
        if not pr:
            rows.append(["ราคา", "ตั้งชื่อหรือเลเยอร์ตามวัสดุ (คอนกรีต · เหล็ก · ไม้) เพื่อคิดราคาตาม "
                                 "พาณิชย์จังหวัด/ว480 — หรือทำเป็นคอมโพเนนต์เพื่อคิดราคาเป็นชุด"])
        return rows + pr
    rows = [["ชนิด", "ชิ้นส่วนโปรไฟล์"], ["หน้าตัด", str(rec.get("label") or "")],
            ["ความยาว", f"{float(rec.get('length') or 0):,.3f} ม."], lay]
    return rows + price_rows(g, job_data(scene))
