# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ถนนตามมาตรฐาน ทช. / ทล. ในแผงโปรไฟล์ (ข้อ 56).

The owner, 19–20 Dec: «เพิ่มถนน คสล ถนนลาดยาง มีชั้นทางให้เลือก ตามมาตรฐาน ทช และ ทล … มีไหล่ทาง มีวัสดุ
ตามมาตรฐาน … มีเหล็กเดือย เหล็กยึด ให้ครบ ทั้ง 3 เหล็ก เหล็กตะแกรง ไม้แบบ … เมื่อสร้างถนนในโมเดล จัดให้มี boq ด้วย».

A road is swept along the selected line(s) like any profile: every pavement layer is a group of its own
(named and coloured by its material, on a layer named after it), the shoulders in their material, and on a
concrete road the slab's side forms, the dowels across every contraction joint, the tie bars along the
longitudinal joint and the mesh (longitudinal and transverse bars) — placed as the road panel's joint sheet
draws them (mesh 5 cm above the slab's bottom, dowels and ties at mid-depth, ทถ-2-202 tables in
:mod:`core.wanic_pavement`). The layer thicknesses are those of the standard tables already in the program:
the DRR (ทช.) sheets by ADT and CBR (ทถ-2-201, -302, -303) and the DRR / DOH (ทล.) structures of
:data:`core.wanic_road.PAVEMENTS`. The bill of quantities is measured from the very pieces placed, so the
model and the BOQ cannot disagree; allowances are the road panel's (:data:`core.wanic_road_detail.ALLOW`).
No prices: the quantities go to the price sheets.
"""
from __future__ import annotations

import math

from core import wanic_pavement as V
from core import wanic_road as WR
from core import wanic_road_detail as WD

EXT_KEY = "wanic_road_profile"
LAYER_PREFIX = "ถนน: "

#: the DRR standard tables chosen by traffic and subgrade: key → (name, kind)
TABLES = {
    "drr-rc1-t": ("ทช. ถนน คสล. ประเภท 1 ตามตาราง ADT / CBR (ทถ-2-201(1))", "concrete"),
    "drr-rc2-t": ("ทช. ถนน คสล. ประเภท 2 พื้นทางหินคลุก ตามตาราง ADT / CBR (ทถ-2-201(2))", "concrete"),
    "drr-ac-t": ("ทช. ถนนลาดยาง AC ตามตาราง ADT / CBR (ทถ-2-303)", "asphalt"),
    "drr-dbst-t": ("ทช. ถนนลาดยาง DBST ตามตาราง ADT / CBR (ทถ-2-302)", "asphalt"),
}
#: shoulder materials (the top layer's band beyond the carriageway)
SHOULDERS = (("same", "ผิวเดียวกับผิวจราจร"), ("หินคลุก", "ไหล่ทางหินคลุก"), ("ลูกรัง", "ไหล่ทางลูกรัง"))
FORM_T = 0.025                     # m, a side form board
MESH_ABOVE_BOTTOM = 0.05           # m, as the joint sheet draws it
EDGE_COVER = 0.05                  # m, bars stop this short of a slab edge or joint (as the bay's steel)
STEEL_COLOUR = (0.45, 0.30, 0.22)
DOWEL_COLOUR = (0.60, 0.62, 0.66)
TIE_COLOUR = (0.30, 0.45, 0.70)
SEAL_COLOUR = (0.12, 0.12, 0.13)
FORM_COLOUR = (0.76, 0.58, 0.36)


def options() -> list:
    """[(key, name)] for the picker: the ADT / CBR tables first, then the ready structures."""
    return [(k, v[0]) for k, v in TABLES.items()] + [
        (k, v[0]) for k, v in WR.PAVEMENTS.items() if k != "custom"]


def default_spec() -> dict:
    return {"standard": "drr-rc1-t", "adt": 1000.0, "cbr": 4.0, "years": 10, "width": 6.0, "shoulder": 1.0,
            "crown": 2.0, "shoulder_slope": 4.0, "edge_hv": 1.5, "shoulder_material": "หินคลุก",
            "slab_length": 10.0, "fc": 280.0, "steel": True, "forms": True, "thick": None, "path": []}


def standard_layers(spec: dict):
    """([(name, thickness m, colour)], note) of the chosen standard, the user's thicknesses applied."""
    key = spec.get("standard", "drr-rc1-t")
    if key in TABLES:
        adt, cbr = float(spec.get("adt", 0)), float(spec.get("cbr", 4))
        std = {"drr-rc1-t": lambda: V.drr_rc_standard(adt, cbr, 1),
               "drr-rc2-t": lambda: V.drr_rc_standard(adt, cbr, 2),
               "drr-ac-t": lambda: V.drr_ac_standard(adt, cbr, int(spec.get("years", 10))),
               "drr-dbst-t": lambda: V.drr_dbst_standard(adt, cbr)}[key]()
        if std is None:
            raise ValueError(f"ปริมาณจราจร ADT {adt:,.0f} คัน/วัน เกินตาราง {TABLES[key][0]} — "
                             "ใช้แผงออกแบบถนน (คำนวณ) หรือเลือกโครงสร้างชั้นทางอื่น")
        raw = [(n, t, None) for n, t in std["layers"]]
        note = f"{std['sheet']} · ADT ไม่เกิน {std['adt']:,} คัน/วัน · CBR {std['cbr']} %"
    elif key in WR.PAVEMENTS:
        raw = [(n, t, tuple(c)) for n, t, c in WR.PAVEMENTS[key][2]]
        note = WR.PAVEMENTS[key][0]
    else:
        raise ValueError(f"ไม่รู้จักมาตรฐาน {key}")
    thick = spec.get("thick") or []
    out = []
    for i, (n, t, c) in enumerate(raw):
        if i < len(thick) and thick[i] is not None:
            t = float(thick[i])
        if t > 0:
            out.append((n, float(t), c or WR.layer_colour(n, i)))
    if not out:
        raise ValueError("ไม่มีชั้นทาง")
    return out, note


def is_concrete(layers) -> bool:
    return WD.is_concrete([(n, t) for n, t, _c in layers])


# ---------------------------------------------------------------------------
# the cross-section
# ---------------------------------------------------------------------------

def surface(spec: dict) -> list:
    """The finished surface across the axis, (offset, z), offset + to the right."""
    from core.road import profile as P
    t = P.Template(float(spec["width"]), 1.0, float(spec.get("edge_hv", 1.5)), float(spec.get("crown", 0.0)),
                   float(spec.get("shoulder", 0.0)), float(spec.get("shoulder_slope", 4.0)))
    return t.top(0.0)


def z_on(top: list, o: float) -> float:
    if o <= top[0][0]:
        return top[0][1]
    for (a, za), (b, zb) in zip(top, top[1:]):
        if o <= b + 1e-12:
            return za + (zb - za) * (o - a) / (b - a) if b > a else za
    return top[-1][1]


def _cut(top: list, lo: float, hi: float) -> list:
    pts = [(lo, z_on(top, lo))]
    pts += [(o, z) for o, z in top if lo + 1e-9 < o < hi - 1e-9]
    pts.append((hi, z_on(top, hi)))
    return pts


def _band(top, lo, hi, d0, d1, hv, slope_lo, slope_hi):
    """The outline between depths d0 and d1 under the finish from ``lo`` to ``hi``; an end that is not
    square widens downwards at 1 : hv (the shoulder edge running on into the side slope)."""
    up = [(o, z - d0) for o, z in _cut(top, lo, hi)]
    dn = [(o, z - d1) for o, z in _cut(top, lo, hi)]
    if slope_lo:
        up[0] = (up[0][0] - d0 * hv, up[0][1])
        dn[0] = (dn[0][0] - d1 * hv, dn[0][1])
    if slope_hi:
        up[-1] = (up[-1][0] + d0 * hv, up[-1][1])
        dn[-1] = (dn[-1][0] + d1 * hv, dn[-1][1])
    return up + list(reversed(dn))


def area2d(loop) -> float:
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(loop, loop[1:] + loop[:1]))


def section_parts(spec: dict) -> list:
    """[{name, outline [(o, z)], colour, kind, layer_index}] across the road, top layer first."""
    layers, _note = standard_layers(spec)
    top = surface(spec)
    hw = float(spec["width"]) / 2.0
    sh = float(spec.get("shoulder", 0.0))
    hs = hw + sh
    hv = float(spec.get("edge_hv", 1.5))
    mat = spec.get("shoulder_material", "same")
    out, depth = [], 0.0
    for i, (name, t, colour) in enumerate(layers):
        d0, d1 = depth, depth + t
        depth = d1
        rigid = WR.rigid_layer(name)
        if i == 0 and sh > 0 and mat != "same":
            out.append({"name": name, "outline": _band(top, -hw, hw, d0, d1, hv, False, False),
                        "colour": colour, "kind": "surface", "layer_index": i, "t": t})
            sname = dict(SHOULDERS).get(mat, mat)
            scol = WR.layer_colour(mat, i)
            out.append({"name": sname, "outline": _band(top, -hs, -hw, d0, d1, hv, True, False),
                        "colour": scol, "kind": "shoulder", "layer_index": i, "t": t, "side": "ซ้าย"})
            out.append({"name": sname, "outline": _band(top, hw, hs, d0, d1, hv, False, True),
                        "colour": scol, "kind": "shoulder", "layer_index": i, "t": t, "side": "ขวา"})
        else:
            out.append({"name": name, "outline": _band(top, -hs, hs, d0, d1, hv, not rigid, not rigid),
                        "colour": colour, "kind": "surface" if i == 0 else "layer", "layer_index": i, "t": t})
    for p in out:
        if area2d(p["outline"]) < 0:
            p["outline"] = list(reversed(p["outline"]))
        p["area"] = area2d(p["outline"])
    return out


# ---------------------------------------------------------------------------
# along the line
# ---------------------------------------------------------------------------

def _clean(path) -> list:
    out = []
    for p in path:
        q = tuple(float(c) for c in p)
        if not out or math.dist(q, out[-1]) > 1e-7:
            out.append(q)
    return out


def _hdir(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    return (dx / n, dy / n) if n > 1e-12 else None


def frames(path) -> list:
    """[(point, right vector (x, y) scaled by the mitre)] at every vertex; offsets go along «right»."""
    n = len(path)
    dirs = [_hdir(path[i], path[i + 1]) for i in range(n - 1)]
    out = []
    for i, p in enumerate(path):
        t0 = dirs[i - 1] if i > 0 else None
        t1 = dirs[i] if i < n - 1 else None
        t0 = t0 or t1
        t1 = t1 or t0
        mx, my = t0[0] + t1[0], t0[1] + t1[1]
        m = math.hypot(mx, my)
        if m < 1e-9:
            raise ValueError("เส้นย้อนกลับ 180°")
        mx, my = mx / m, my / m
        c = max(mx * t1[0] + my * t1[1], 0.2)           # mitre, at most 5×
        out.append((p, (my / c, -mx / c)))
    return out


def length_of(path) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def loft_faces(path, outline) -> list:
    """Faces (lists of 3-D points) of ``outline`` (o, z; counter-clockwise) swept along ``path``."""
    fr = frames(path)
    rings = [[(p[0] + r[0] * o, p[1] + r[1] * o, p[2] + z) for o, z in outline] for p, r in fr]
    faces = []
    n = len(outline)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(n):
            a, b = r0[k], r0[(k + 1) % n]
            faces.append([a, r1[k], r1[(k + 1) % n], b])
    faces.append(list(rings[0]))                       # the start cap faces back along the line
    faces.append(list(reversed(rings[-1])))
    return faces


def point_at(path, s: float):
    """(point, tangent (x, y), right (x, y)) at distance ``s`` along the line."""
    acc = 0.0
    for a, b in zip(path, path[1:]):
        L = math.dist(a, b)
        if s <= acc + L + 1e-9 or b is path[-1]:
            f = 0.0 if L < 1e-12 else min(max((s - acc) / L, 0.0), 1.0)
            p = tuple(a[i] + (b[i] - a[i]) * f for i in range(3))
            t = _hdir(a, b) or (1.0, 0.0)
            return p, t, (t[1], -t[0])
        acc += L
    a, b = path[-2], path[-1]
    t = _hdir(a, b) or (1.0, 0.0)
    return path[-1], t, (t[1], -t[0])


def sub_path(path, s0: float, s1: float) -> list:
    out = [point_at(path, s0)[0]]
    acc = 0.0
    for a, b in zip(path, path[1:]):
        acc += math.dist(a, b)
        if s0 + 1e-6 < acc < s1 - 1e-6:
            out.append(b)
    out.append(point_at(path, s1)[0])
    return _clean(out)


def bar_faces(a, b, size) -> list:
    """A square bar ``size`` thick from ``a`` to ``b`` (3-D points): six faces."""
    d = [b[i] - a[i] for i in range(3)]
    L = math.sqrt(sum(c * c for c in d))
    if L < 1e-9:
        return []
    d = [c / L for c in d]
    p = (d[1], -d[0], 0.0) if abs(d[2]) < 0.999 else (1.0, 0.0, 0.0)
    pn = math.sqrt(sum(c * c for c in p))
    p = [c / pn for c in p]
    q = [d[1] * p[2] - d[2] * p[1], d[2] * p[0] - d[0] * p[2], d[0] * p[1] - d[1] * p[0]]
    h = size / 2.0

    def corner(base, sp, sq):
        return tuple(base[i] + p[i] * sp * h + q[i] * sq * h for i in range(3))
    ra = [corner(a, *s) for s in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    rb = [corner(b, *s) for s in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    faces = [list(reversed(ra)), rb]
    for k in range(4):
        faces.append([ra[k], ra[(k + 1) % 4], rb[(k + 1) % 4], rb[k]])
    return faces


def _bar_size(d_mm: float) -> float:
    return max(d_mm, 4.0) / 1000.0


# ---------------------------------------------------------------------------
# the road: pieces and quantities
# ---------------------------------------------------------------------------

def _steel(spec, layers):
    """The ทถ-2-202 steel of the slab: ((Ø, @) longitudinal, (Ø, @) transverse, dowel (Ø, length, @))."""
    ds = _design(spec, layers, 0.0)
    lo, tr, _t = WD.steel_choice(ds)
    row = next((r for r in V.DOWELS if ds.slab_cm <= r[0] + 1e-6), V.DOWELS[-1])
    return (WD._dia_spacing(lo[0]), WD._dia_spacing(tr[0]), (row[1], row[2] / 100.0, row[3] / 100.0),
            lo[0], tr[0])


def _design(spec, layers, length):
    s = WR.Settings(width=float(spec["width"]), crown=float(spec.get("crown", 0.0)),
                    shoulder=float(spec.get("shoulder", 0.0)),
                    shoulder_slope=float(spec.get("shoulder_slope", 4.0)),
                    fill_hv=float(spec.get("edge_hv", 1.5)), layers=[[n, t, c] for n, t, c in layers])
    ds = WD.Design(s, None, length)
    ds.fc = float(spec.get("fc", 280.0))
    ds.slab_length = float(spec.get("slab_length", 10.0))
    return ds


def pieces(spec: dict) -> dict:
    """Everything a road along ``spec['path']`` is made of:
    {"parts": [(name, layer, faces, colour)], "boq": [(item, unit, qty)], "length", "note", "layers"}."""
    path = _clean(spec.get("path") or [])
    if len(path) < 2 or length_of(path) < 0.5:
        raise ValueError("เส้นทางสั้นเกินไป — เลือกเส้นอย่างน้อย 1 เส้น ยาวไม่น้อยกว่า 0.50 ม.")
    layers, note = standard_layers(spec)
    L = length_of(path)
    secs = section_parts(spec)
    top = surface(spec)
    hw = float(spec["width"]) / 2.0
    sh = float(spec.get("shoulder", 0.0))
    concrete = is_concrete(layers)
    parts, boq = [], []
    A = WD.ALLOW
    fin_w = 2 * (hw + sh)
    boq.append(("งานปรับเกลี่ยและบดอัดแน่นพื้นทาง (ดินเดิม)", "ตร.ม.", fin_w * L))
    vol_by: dict = {}
    for p in secs:
        nm = p["name"] if p["kind"] != "shoulder" else f"{p['name']} ({p['side']})"
        parts.append((nm, LAYER_PREFIX + p["name"], loft_faces(path, p["outline"]), p["colour"]))
        vol_by.setdefault(p["name"], [0.0, p]).__setitem__(0, vol_by[p["name"]][0] + p["area"] * L)
    for name, (vol, p) in vol_by.items():
        t = p["t"]
        if any(w in name for w in ("AC", "แอสฟัลต์", "DBST", "ลาดยาง", "SST")) and p["kind"] != "shoulder":
            boq.append((f"{name} หนา {t * 100:g} ซม.", "ตร.ม.", vol / t))
        elif WR.rigid_layer(name) or "คอนกรีต" in name:
            boq.append((f"คอนกรีต fc' {float(spec.get('fc', 280)):,.0f} กก./ตร.ซม. {name} หนา {t * 100:g} ซม. "
                        f"(เผื่อ {A['concrete']:.0%})", "ลบ.ม.", vol * (1 + A["concrete"])))
        elif "ทราย" in name:
            boq.append((f"{name} หนา {t * 100:g} ซม. (เผื่อยุบตัว {A['sand']:.0%})", "ลบ.ม.",
                        vol * (1 + A["sand"])))
        else:
            boq.append((f"{name} หนา {t * 100:g} ซม. (เผื่อบดอัด {A['laterite']:.0%})", "ลบ.ม.",
                        vol * (1 + A["laterite"])))
    if not concrete:
        # the prime coat under the lowest bituminous layer, a tack coat under each one above it —
        # over the area each layer covers in the model (the shoulders too when they carry the surface)
        bit = [(vol_by[n][0] / t, n) for n, t, _c in layers
               if n in vol_by and any(w in n for w in ("AC", "แอสฟัลต์", "DBST", "ลาดยาง", "SST"))]
        if bit:
            boq.append(("PRIME COAT (บนชั้นพื้นทาง)", "ตร.ม.", bit[-1][0]))
        if len(bit) > 1:
            boq.append(("TACK COAT (ระหว่างชั้นแอสฟัลต์)", "ตร.ม.", sum(a for a, _n in bit[:-1])))
        return {"parts": parts, "boq": boq, "length": L, "note": note, "layers": layers, "concrete": False}

    t = layers[0][1]
    (d_l, s_l), (d_t, s_t), (dd, dl, dsp), lo_txt, tr_txt = _steel(spec, layers)
    bay = float(spec.get("slab_length", 10.0))
    joints = [k * bay for k in range(1, int(L / bay + 1e-9) + 1) if k * bay < L - 0.5]
    long_joint = 2 * hw > 4.5
    lanes = [(-hw, 0.0), (0.0, hw)] if long_joint else [(-hw, hw)]
    boq.append(("แผ่นพลาสติกรองใต้แผ่นคอนกรีต (ซ้อนทับ 10%)", "ตร.ม.", 2 * hw * L * (1 + A["plastic"])))
    if spec.get("forms", True):
        form = []
        for side in (-1, 1):
            ze = z_on(top, side * hw)
            o0, o1 = sorted((side * hw, side * (hw + FORM_T)))
            form += loft_faces(path, [(o0, ze - t), (o1, ze - t), (o1, ze), (o0, ze)])
        parts.append(("ไม้แบบข้าง", "ไม้แบบ", form, FORM_COLOUR))
    boq.append(("ไม้แบบข้างแผ่นคอนกรีต 2 × ยาว × หนา", "ตร.ม.", 2 * L * t))
    kg = WD.BAR_KG
    steel_on = bool(spec.get("steel", True))
    # the mesh: longitudinal bars per bay, transverse bars across, 5 cm above the slab's bottom
    edges = [0.0] + joints + [L]
    mesh_faces, n_long_m, n_trans = [], 0.0, 0
    zb = MESH_ABOVE_BOTTOM - t
    for s0, s1 in zip(edges, edges[1:]):
        a0, a1 = s0 + EDGE_COVER, s1 - EDGE_COVER
        if a1 <= a0:
            continue
        sub = sub_path(path, a0, a1)
        o = -hw + EDGE_COVER
        while o <= hw - EDGE_COVER + 1e-9:
            n_long_m += a1 - a0
            if steel_on:
                h = _bar_size(d_l)
                z = z_on(top, o) + zb
                mesh_faces += loft_faces(sub, [(o - h / 2, z - h / 2), (o + h / 2, z - h / 2),
                                               (o + h / 2, z + h / 2), (o - h / 2, z + h / 2)])
            o += s_l
        s = a0
        while s <= a1 + 1e-9:
            n_trans += 1
            if steel_on:
                p, _tg, r = point_at(path, s)
                xs = [o_ for o_, _z in _cut(top, -hw + EDGE_COVER, hw - EDGE_COVER)]
                pts = [(p[0] + r[0] * o_, p[1] + r[1] * o_, p[2] + z_on(top, o_) + zb + _bar_size(d_l))
                       for o_ in xs]
                for a, b in zip(pts, pts[1:]):
                    mesh_faces += bar_faces(a, b, _bar_size(d_t))
            s += s_t
    trans_len = 2 * hw - 2 * EDGE_COVER
    kg_mesh = n_long_m * kg.get(d_l, 0.00617 * d_l ** 2) + n_trans * trans_len * kg.get(d_t, 0.00617 * d_t ** 2)
    if steel_on and mesh_faces:
        parts.append((f"เหล็กตะแกรง {lo_txt} / {tr_txt}", "เหล็กเสริม", mesh_faces, STEEL_COLOUR))
    boq.append((f"เหล็กเสริมตะแกรง {lo_txt} / {tr_txt} (เผื่อ {A['steel']:.0%})", "กก.",
                kg_mesh * (1 + A["steel"])))
    # dowels across every contraction joint, mid-depth, along the line
    dow, n_dow = [], 0
    for s in joints:
        p, tg, r = point_at(path, s)
        for a, b in lanes:
            o = a + 0.15
            while o <= b - 0.15 + 1e-9:
                n_dow += 1
                if steel_on:
                    z = p[2] + z_on(top, o) - t / 2
                    c = (p[0] + r[0] * o, p[1] + r[1] * o, z)
                    dow += bar_faces((c[0] - tg[0] * dl / 2, c[1] - tg[1] * dl / 2, z),
                                     (c[0] + tg[0] * dl / 2, c[1] + tg[1] * dl / 2, z), _bar_size(dd))
                o += dsp
    if steel_on and dow:
        parts.append((f"เหล็กเดือย Dowel RB{dd} ยาว {dl:.2f} ม. @ {dsp:.2f} ม.", "เหล็กเดือย", dow, DOWEL_COLOUR))
    boq.append((f"เหล็กเดือย Dowel RB{dd} ยาว {dl:.2f} ม. @ {dsp:.2f} ม.", "ท่อน", float(n_dow)))
    dow_kg = n_dow * dl * kg.get(dd, 0.00617 * dd ** 2)
    boq.append(("เหล็กเดือย Dowel (น้ำหนัก)", "กก.", dow_kg))
    # tie bars along the longitudinal joint
    tie, n_tie = [], 0
    td, tl, ts = V.TIE_BAR[0], V.TIE_BAR[1] / 100.0, V.TIE_BAR[2] / 100.0
    if long_joint:
        s = ts / 2
        while s < L:
            n_tie += 1
            if steel_on:
                p, _tg, r = point_at(path, s)
                z = p[2] + z_on(top, 0.0) - t / 2
                tie += bar_faces((p[0] - r[0] * tl / 2, p[1] - r[1] * tl / 2, z),
                                 (p[0] + r[0] * tl / 2, p[1] + r[1] * tl / 2, z), _bar_size(td))
            s += ts
    if steel_on and tie:
        parts.append((f"เหล็กยึด Tie bar DB{td} ยาว {tl:.2f} ม. @ {ts:.2f} ม.", "เหล็กยึด", tie, TIE_COLOUR))
    tie_kg = n_tie * tl * kg[12]
    if n_tie:
        boq.append((f"เหล็กยึด Tie bar DB{td} ยาว {tl:.2f} ม. @ {ts:.2f} ม.", "ท่อน", float(n_tie)))
        boq.append(("เหล็กยึด Tie bar (น้ำหนัก)", "กก.", tie_kg))
    boq.append(("ลวดผูกเหล็ก (20 กก./ตัน)", "กก.", (kg_mesh * (1 + A["steel"]) + dow_kg + tie_kg) * WD.WIRE_PER_KG))
    # the sawn joints, sealed: a dark strip 1 cm wide on the surface across every contraction joint and
    # along the longitudinal joint — the joints read in the model (the concrete's volume untouched)
    jw, jh = 0.01, 0.003
    seal_faces = []
    for s in joints:
        p, tg, r = point_at(path, s)
        xs = [o_ for o_, _z in _cut(top, -hw, hw)]
        for o0, o1 in zip(xs, xs[1:]):
            a = (p[0] + r[0] * o0, p[1] + r[1] * o0, p[2] + z_on(top, o0) + jh / 2)
            b = (p[0] + r[0] * o1, p[1] + r[1] * o1, p[2] + z_on(top, o1) + jh / 2)
            seal_faces += bar_faces(a, b, jw)
    if long_joint:
        h = jw / 2
        seal_faces += loft_faces(path, [(-h, z_on(top, 0.0) - 0.0005), (h, z_on(top, 0.0) - 0.0005),
                                        (h, z_on(top, 0.0) + jh), (-h, z_on(top, 0.0) + jh)])
    if seal_faces:
        parts.append(("ยาแนวรอยต่อ", LAYER_PREFIX + "รอยต่อ", seal_faces, SEAL_COLOUR))
    seal = len(joints) * 2 * hw + (L if long_joint else 0.0)
    boq.append((f"รอยต่อหดตัว ตัดร่อง ยาแนว (รอยต่อขวาง {len(joints)} แนว"
                + (" + รอยต่อตามยาว" if long_joint else "") + ")", "ม.", seal))
    boq.append(("ยาแนวรอยต่อ (ร่อง 1 × 2 ซม.)", "ลิตร", seal * WD.SEAL_L_PER_M))
    return {"parts": parts, "boq": boq, "length": L, "note": note, "layers": layers, "concrete": True,
            "joints": len(joints), "dowels": n_dow, "ties": n_tie}


def build(spec: dict):
    """The road's groups (a list) — or a Thai reason (str) when it cannot be built."""
    try:
        got = pieces(spec)
    except ValueError as e:
        return str(e)
    import uuid

    import numpy as np

    from core.group import Group
    from core.mesh import Mesh
    rid = uuid.uuid4().hex[:8]
    title = spec.get("name") or ("ถนน คสล." if got["concrete"] else "ถนนลาดยาง")
    groups = []
    for i, (name, layer, faces, colour) in enumerate(got["parts"]):
        if not faces:
            continue
        mesh = Mesh()
        pos = np.asarray([c for f in faces for c in f], dtype=np.float64)
        mesh.add_faces_bulk(pos, np.asarray([len(f) for f in faces], dtype=np.int64),
                            np.ones(len(faces), dtype=np.int64), None)
        g = Group(mesh, name=f"{title} · {name}")
        g.material = {"color": tuple(colour)}
        g.layer = layer
        rec = {"road": rid, "part": name}
        if i == 0:
            rec.update(spec={k: v for k, v in spec.items()}, boq=[list(r) for r in got["boq"]],
                       length=got["length"], note=got["note"], title=title)
        g.ext = {EXT_KEY: rec}
        groups.append(g)
    return groups


def record(group):
    ext = getattr(group, "ext", None) or {}
    rec = ext.get(EXT_KEY)
    return rec if isinstance(rec, dict) else None


def roads(scene) -> list:
    """[{title, length, note, boq, groups}] of every road in the model."""
    from core.purge import iter_groups
    by: dict = {}
    for g in iter_groups(scene.groups):
        rec = record(g)
        if rec is None:
            continue
        r = by.setdefault(rec["road"], {"groups": []})
        r["groups"].append(g)
        if "boq" in rec:
            r.update(title=rec.get("title", ""), length=rec.get("length", 0.0), note=rec.get("note", ""),
                     boq=[tuple(x) for x in rec["boq"]], spec=rec.get("spec"))
    return [r for r in by.values() if "boq" in r]


def boq_csv(items) -> str:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ถนน", "รายการ", "หน่วย", "ปริมาณ"])
    for title, rows in items:
        for item, unit, q in rows:
            w.writerow([title, item, unit, f"{q:.3f}"])
    return "﻿" + buf.getvalue()
