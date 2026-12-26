"""ไม้แบบหล่อคอนกรีตในโมเดล 3 มิติ (owner, 3 Dec: «ผมต้องการเลเยอร์มีไม้แบบแสดงด้วย คิดเป็น ตร.ม. และคิดไม้คร่าว
ตะปู ฯลฯ ตามหลักเกณฑ์ราคากลาง»).

The forms as they are built round every structural concrete member, by the same rules the BOQ measures
them with (หลักเกณฑ์ราคากลาง พ.ศ. 2569 เล่ม 2 หมวดงานอาคาร ข้อ 3 «งานแบบหล่อคอนกรีต»):

* ฐานราก — the four sides, 2 × (กว้าง + ยาว) × หนา;
* ตอม่อ / เสา — round the column, 2 × (กว้าง + ลึก) × the height under the beams;
* คาน — the soffit between the column faces and the two sides, less the slab on top (a ground beam: the
  two sides only, it lies on sand);
* พื้นหล่อในที่ — the soffit between the beams (a slab on the ground and precast planks: none).

Each face is a 20 mm black plywood board (ไม้อัดดำ) with its 1½" × 3" battens (ไม้คร่าว) at 0.50 m behind
it, and the props (ไม้ค้ำยันยูคาลิปตัส Ø 3") under the beams and slabs at 1.5 a metre / a square metre.
:func:`quantities` gives the areas and, by ข้อ 3.1.1 A(0.133) + B(0.774) + C(0.25), the plywood sheets,
the battens (ลบ.ฟ.) and the nails (กก.); ข้อ 3.1.2–3.1.3 the props.
"""
from __future__ import annotations

import math

PART = "formwork"
PLY = 0.020                         # ไม้อัดดำ หนา 20 มม.
BAT = (0.038, 0.075)                # ไม้คร่าว 1½" × 3"
BAT_SP = 0.50
PROP_R = 0.038                      # ยูคาลิปตัส Ø 3"
COLORS = {"ply": (0.72, 0.47, 0.24), "batten": (0.55, 0.35, 0.17), "prop": (0.64, 0.57, 0.44)}
#: ข้อ 3.1.1: per m² of formwork — ไม้อัดดำ 20 มม. (แผ่น), ไม้ยาง 1½"×3" (ลบ.ฟ.), ตะปู 3" (กก.)
RECIPE = (("ไม้อัดดำ หนา 20 มม.", 0.133, "แผ่น"), ("ไม้ยาง (ไม้คร่าว) 1½\"×3\"", 0.774, "ลบ.ฟ."),
          ("ตะปูตอกไม้ 3\"", 0.25, "กก."))
PROPS_PER_M = 1.5
PROPS_PER_M2 = 1.5


def _faces(data):
    """Every form face: {"kind", "what", "box" (x0, y0, z0, x1, y1, z1) of the board, "area", "normal"
    (the axis the board faces along: "x" / "y" / "z"), "props": m of beam soffit or m² of slab soffit}."""
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    out = []
    if not E["n"]:
        return out, E
    col_b = float((lib.get("C1") or {}).get("b", 0.2))
    half_c = col_b / 2

    def side_boxes(x0, y0, x1, y1, z0, z1, what, kind):
        """The four vertical faces round a rectangle (the boards just outside it)."""
        if z1 - z0 < 0.02:
            return
        for (a, b, c, d, nrm, sg) in ((x0 - PLY, y0, x0, y1, "x", -1), (x1, y0, x1 + PLY, y1, "x", 1),
                                      (x0, y0 - PLY, x1, y0, "y", -1), (x0, y1, x1, y1 + PLY, "y", 1)):
            L = (d - b) if nrm == "x" else (c - a)
            out.append({"kind": kind, "what": what, "box": (a, b, z0, c, d, z1), "area": L * (z1 - z0),
                        "normal": nrm, "out": sg, "props": 0.0})
    # footings: the four sides
    for f in E["footings"]:
        sp = lib.get(f["mark"]) or {}
        w, l_ = float(sp.get("w", 1.0)), float(sp.get("l", sp.get("w", 1.0)))
        side_boxes(f["x"] - w / 2, f["y"] - l_ / 2, f["x"] + w / 2, f["y"] + l_ / 2, float(f["z0"]), float(f["z1"]),
                   f"ฐานราก {f['mark']}", "footing")
    # beams first (their soffits set the columns' clear heights)
    beam_bottom: dict = {}
    for e in E["beams"]:
        sp = lib.get(e["mark"]) or {}
        b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
        z = float(e["z"])
        for p_ in (e["p0"], e["p1"]):
            k_ = (round(p_[0], 3), round(p_[1], 3), round(z, 3))
            beam_bottom[k_] = max(beam_bottom.get(k_, 0.0), h)
    for e in E["beams"]:
        sp = lib.get(e["mark"]) or {}
        b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
        (x0, y0), (x1, y1) = e["p0"], e["p1"]
        z = float(e["z"])
        horiz = abs(y1 - y0) < 1e-6
        lo, hi = (min(x0, x1), max(x0, x1)) if horiz else (min(y0, y1), max(y0, y1))
        a_ = lo + half_c
        b_ = hi - (0.0 if e.get("cant") else half_c)
        if b_ - a_ < 0.05:
            continue
        c_ = y0 if horiz else x0
        from core import wanic_quantities as Q_
        t_side = Q_.slab_t_sides(E, lib, e)              # a side with no slab on it: formed full depth
        zb = z - h
        what = f"{'คานคอดิน' if e.get('ground') else 'คาน'} {e['mark']}"
        for sg in (-1, 1):
            zs = z - t_side[0 if sg < 0 else 1]          # the side up to the slab's soffit
            if horiz:
                box = (a_, c_ + sg * b / 2 if sg > 0 else c_ - b / 2 - PLY, zb,
                       b_, c_ + b / 2 + PLY if sg > 0 else c_ - b / 2, zs)
                nrm = "y"
            else:
                box = (c_ + b / 2 if sg > 0 else c_ - b / 2 - PLY, a_, zb,
                       c_ + b / 2 + PLY if sg > 0 else c_ - b / 2, b_, zs)
                nrm = "x"
            out.append({"kind": "beam_side", "what": what, "box": box, "area": (b_ - a_) * (zs - zb),
                        "normal": nrm, "out": sg, "props": 0.0})
        if not e.get("ground"):                           # the soffit, and the props under it
            box = (a_, c_ - b / 2, zb - PLY, b_, c_ + b / 2, zb) if horiz else \
                (c_ - b / 2, a_, zb - PLY, c_ + b / 2, b_, zb)
            out.append({"kind": "beam_soffit", "what": what, "box": box, "area": (b_ - a_) * b,
                        "normal": "z", "props": b_ - a_})
    # stumps and columns: round them under the beams
    for role, items in (("stump", E["stumps"]), ("column", E["columns"])):
        for c in items:
            sp = lib.get(c["mark"]) or {}
            b, h = float(sp.get("b", 0.2)), float(sp.get("h", sp.get("b", 0.2)))
            z0, z1 = float(c["z0"]), float(c["z1"])
            under = beam_bottom.get((round(c["x"], 3), round(c["y"], 3), round(z1, 3)), 0.0)
            side_boxes(c["x"] - b / 2, c["y"] - h / 2, c["x"] + b / 2, c["y"] + h / 2, z0, z1 - under,
                       f"{'ตอม่อ' if role == 'stump' else 'เสา'} {c['mark']}", role)
    # cast-in-place suspended slabs: the soffit between the beams
    bw = float((lib.get("B1") or {}).get("b", 0.2)) / 2
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"]) or {}
        if sp.get("ground") or B.is_precast(sp):
            continue
        if int(sl.get("floor", 0)) == 0 and B.floor_lift(E["settings"]) < 0.30:
            continue                                        # on the ground: no soffit form
        rm = sl["room"]
        t = float(sp.get("t", 0.10))
        x0, y0 = float(rm["x"]) + bw, float(rm["y"]) + bw
        x1, y1 = float(rm["x"]) + float(rm["w"]) - bw, float(rm["y"]) + float(rm["d"]) - bw
        if x1 - x0 < 0.1 or y1 - y0 < 0.1:
            continue
        z = float(sl.get("z", 0.0)) - float(sl.get("drop", 0.0)) - t
        out.append({"kind": "slab_soffit", "what": f"พื้น {sl['mark']} {rm.get('name', '')}".strip(),
                    "box": (x0, y0, z - PLY, x1, y1, z), "area": (x1 - x0) * (y1 - y0), "normal": "z",
                    "props": (x1 - x0) * (y1 - y0)})
    return out, E


def quantities(data) -> dict:
    """{"area" m², "by" {kind: m²}, "materials" [(name, qty, unit)] by ข้อ 3.1.1, "props" ต้น (ข้อ 3.1.2–3.1.3)}."""
    faces, _E = _faces(data)
    by: dict = {}
    props = 0.0
    for f in faces:
        by[f["kind"]] = by.get(f["kind"], 0.0) + f["area"]
        if f["kind"] == "beam_soffit":
            props += f["props"] * PROPS_PER_M
        elif f["kind"] == "slab_soffit":
            props += f["props"] * PROPS_PER_M2
    area = sum(by.values())
    return {"area": area, "by": by, "props": props,
            "materials": [(n, area * q, u) for n, q, u in RECIPE]}


def groups(data) -> list:
    """3-D: the plywood boards, their battens and the props, three groups on the layer «ไม้แบบ»."""
    from core import wanic_building as B
    faces, E = _faces(data)
    if not faces:
        return []
    bp, bb, bq = (B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0) for _ in range(3))
    ply, bat, prp = ({"color": COLORS[k]} for k in ("ply", "batten", "prop"))
    gl = float(E.get("GL", 0.0))
    for f in faces:
        x0, y0, z0, x1, y1, z1 = f["box"]
        bp.box(x0, x1, y0, y1, z0, z1, ply)
        bt, bd = BAT
        if f["normal"] in ("x", "y"):                       # vertical battens behind a side board
            L = (x1 - x0) if f["normal"] == "y" else (y1 - y0)
            n = max(int(L / BAT_SP), 1)
            for i in range(n + 1):
                t = i * L / n
                if f["normal"] == "y":
                    xa = min(max(x0 + t - bt / 2, x0), x1 - bt)
                    ya, yb = (y1, y1 + bd) if f["out"] > 0 else (y0 - bd, y0)
                    bb.box(xa, xa + bt, ya, yb, z0, z1, bat)
                else:
                    ya = min(max(y0 + t - bt / 2, y0), y1 - bt)
                    xa, xb = (x1, x1 + bd) if f["out"] > 0 else (x0 - bd, x0)
                    bb.box(xa, xb, ya, ya + bt, z0, z1, bat)
        else:                                                # joists under a soffit, props under them
            along_x = (x1 - x0) >= (y1 - y0)
            L = (y1 - y0) if along_x else (x1 - x0)
            n = max(int(L / BAT_SP), 1)
            for i in range(n + 1):
                t = i * L / n
                if along_x:
                    ya = min(max(y0 + t - bt / 2, y0), y1 - bt)
                    bb.box(x0, x1, ya, ya + bt, z0 - bd, z0, bat)
                else:
                    xa = min(max(x0 + t - bt / 2, x0), x1 - bt)
                    bb.box(xa, xa + bt, y0, y1, z0 - bd, z0, bat)
            # props: 1.5 per m of beam soffit / per m² of slab soffit, down to the floor below
            zf = _floor_below(E, z0, gl)
            if f["kind"] == "beam_soffit":
                Lb = max(x1 - x0, y1 - y0)
                k = max(int(round(Lb * PROPS_PER_M)), 1)
                for i in range(k):
                    t = (i + 0.5) * Lb / k
                    cx = x0 + t if along_x else (x0 + x1) / 2
                    cy = (y0 + y1) / 2 if along_x else y0 + t
                    bq.frustum(cx, cy, PROP_R, PROP_R, PROP_R, PROP_R, zf, z0 - bd, prp)
            else:
                sp_ = 1.0 / math.sqrt(PROPS_PER_M2)
                nx_, ny_ = max(int((x1 - x0) / sp_), 1), max(int((y1 - y0) / sp_), 1)
                for i in range(nx_):
                    for j in range(ny_):
                        cx = x0 + (i + 0.5) * (x1 - x0) / nx_
                        cy = y0 + (j + 0.5) * (y1 - y0) / ny_
                        bq.frustum(cx, cy, PROP_R, PROP_R, PROP_R, PROP_R, zf, z0 - bd, prp)
    q = quantities(data)
    out = []
    for boxes, kind, label, ifc in ((bp, "form_ply", f"ไม้แบบ ไม้อัดดำ 20 มม. · {q['area']:,.2f} ตร.ม.", "IfcCovering"),
                                    (bb, "form_batten", "ไม้คร่าว (ไม้ยาง 1½\"×3\") @0.50 ม.", "IfcMember"),
                                    (bq, "form_prop", f"ไม้ค้ำยันยูคาลิปตัส Ø 3\" · {q['props']:,.0f} ต้น", "IfcMember")):
        g = boxes.group(label, PART, kind, "ไม้แบบ", ifc)
        if g is None:
            continue
        g.ext[B.EXT_KEY]["info"] = [["ชนิด", label],
                                    ["พื้นที่ไม้แบบรวม", f"{q['area']:,.2f} ตร.ม."]] + \
            [[n, f"{v:,.2f} {u}"] for n, v, u in q["materials"]] + \
            [["ไม้ค้ำยัน", f"{q['props']:,.0f} ต้น (1.5 ต่อท้องคาน 1 ม. / ท้องพื้น 1 ตร.ม.)"],
             ["อ้างอิง", "หลักเกณฑ์ราคากลาง 2569 เล่ม 2 ข้อ 3.1.1 A(0.133)+B(0.774)+C(0.25) · ข้อ 3.1.2–3.1.3"]]
        g.layer = "ไม้แบบ"
        out.append(g)
    # the same lift as the built members (B.build raises the building so the ground is z = 0) — without it the
    # forms stood floor_lift below their footings and columns (owner 26 Dec, test build 2026.12.26.1)
    B.lift_groups(out, B.floor_lift(B.settings_of(data)))
    return out


def _floor_below(E, z, gl) -> float:
    """The floor the props stand on: the slab one storey below, or the ground."""
    H = float(E["H"])
    k = int(math.floor((z + 1e-6) / H)) if H else 0
    return max(k * H - 0.0, gl - 0.05) if k > 0 else gl - 0.05
