# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เขียนแบบอิสระ — columns, beams and walls from lines drawn in the model:
any straight, sloping (inclined) or curved chain of edges becomes a beam,
a vertical edge a column, a chain at floor level a wall (straight or
curved). They live in ``data["free"]``:

    {"beams":   [{"pts": [[x, y, z], …], "mark": "B1", "curved": bool, "w": kg/m}],
     "columns": [{"x", "y", "z0", "z1", "mark": "C1"}],
     "walls":   [{"pts": [[x, y], …], "z", "h", "t", "curved", "exterior"}]}

(metres, the building's own coordinates) and the model, the BOQ, the plans
and the calculation all read them from here."""
from __future__ import annotations

import math

TOL = 0.05                                   # m: a beam end on a column


# ---- from the selected edges ---------------------------------------------------------------

def chains_from_edges(edges) -> list:
    """The selected edges as separate chains, split where three or more
    meet: [{"pts": [(x, y, z), …], "closed", "curved"}]."""
    edges = [e for e in edges if hasattr(e, "v0") and hasattr(e, "v1")]
    adj: dict = {}
    for e in edges:
        adj.setdefault(e.v0, []).append(e)
        adj.setdefault(e.v1, []).append(e)
    used: set = set()

    def other(e, v):
        return e.v1 if e.v0 is v else e.v0

    def walk(v, e):
        verts, es = [v], []
        while True:
            used.add(e)
            es.append(e)
            v = other(e, v)
            verts.append(v)
            nxt = [x for x in adj[v] if x not in used]
            if len(adj[v]) != 2 or not nxt:
                return verts, es
            e = nxt[0]

    out = []
    starts = [v for v, es in adj.items() if len(es) != 2]
    for v in starts:
        for e in adj[v]:
            if e not in used:
                out.append(walk(v, e))
    for e in edges:                                   # closed loops
        if e not in used:
            out.append(walk(e.v0, e))
    res = []
    for verts, es in out:
        pts = [(round(p.position.x(), 4), round(p.position.y(), 4), round(p.position.z(), 4)) for p in verts]
        closed = len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-6
        if closed:
            pts = pts[:-1]
        curved = any(getattr(e, "curve", None) is not None or getattr(e, "soft", False) for e in es)
        res.append({"pts": pts, "closed": closed, "curved": curved})
    return res


def model_to_building(chains, data) -> list:
    """Lines drawn on the model are in model metres, where the building
    stands lifted by its floor lift (ground at z = 0, ±0.00 at z = lift);
    the free members are kept in the building's own levels (±0.00 = the
    ground-floor finish), so take the lift off every z."""
    from core import wanic_building as B
    lift = B.floor_lift(B.settings_of(data))
    for ch in chains:
        ch["pts"] = [(p[0], p[1], round(p[2] - lift, 4)) for p in ch["pts"]]
    return chains


def is_vertical(p, q) -> bool:
    return abs(q[2] - p[2]) > 0.05 and math.hypot(q[0] - p[0], q[1] - p[1]) < 0.02


def add_from_chains(data, chains, kind="auto", mark=None, t=0.10, h=None, w_extra=0.0) -> dict:
    """Put the chains into ``data["free"]`` as ``kind`` (beam / column /
    wall; ``auto``: vertical → column, the rest → beam). Returns the counts."""
    free = dict(data.get("free") or {})
    beams, cols, walls = (list(free.get(k) or []) for k in ("beams", "columns", "walls"))
    n = {"beams": 0, "columns": 0, "walls": 0}
    if kind == "auto":                                # vertical pieces out of a chain → columns
        split = []
        for ch in chains:
            run = [ch["pts"][0]]
            for p, q in zip(ch["pts"], ch["pts"][1:]):
                if is_vertical(p, q):
                    if len(run) > 1:
                        split.append({"pts": run, "closed": False, "curved": ch["curved"]})
                    split.append({"pts": [p, q], "closed": False, "curved": False})
                    run = [q]
                else:
                    run.append(q)
            if len(run) > 1:
                split.append({"pts": run, "closed": ch["closed"] and len(run) == len(ch["pts"]),
                              "curved": ch["curved"]})
        chains = split
    for ch in chains:
        pts = ch["pts"]
        if len(pts) < 2:
            continue
        segs = list(zip(pts, pts[1:]))
        if kind == "column" or (kind == "auto" and all(is_vertical(p, q) for p, q in segs)):
            for p, q in segs:
                if is_vertical(p, q):
                    cols.append({"x": p[0], "y": p[1], "z0": min(p[2], q[2]), "z1": max(p[2], q[2]),
                                 "mark": mark or "C1"})
                    n["columns"] += 1
        elif kind == "wall":
            z = min(p[2] for p in pts)
            walls.append({"pts": [[p[0], p[1]] for p in pts] + ([[pts[0][0], pts[0][1]]] if ch["closed"] else []),
                          "z": z, "h": float(h or 0.0), "t": float(t), "curved": bool(ch["curved"]),
                          "exterior": False})
            n["walls"] += 1
        else:
            beams.append({"pts": [list(p) for p in pts] + ([list(pts[0])] if ch["closed"] else []),
                          "mark": mark or "B1", "curved": bool(ch["curved"]), "w": float(w_extra)})
            n["beams"] += 1
    data["free"] = {"beams": beams, "columns": cols, "walls": walls}
    return n


def spec_of(el, lib, default="B1") -> dict:
    """The element's section: its library mark, with its own b × h when it was drawn in the model."""
    spec = dict(lib.get(el.get("mark"), lib[default]))
    if el.get("b") and el.get("h"):
        spec.update(b=float(el["b"]), h=float(el["h"]))
    for k_ in ("top", "bot", "stir"):                       # its own bars, sized for it by the auto design
        if el.get(k_):
            spec[k_] = el[k_]
    return spec


#: the free beam's own sizes the auto design tries, smallest first (owner, 2 Dec «คานอิสระ … ให้รับน้ำหนักได้»)
FREE_BARS = ("2-DB12", "3-DB12", "2-DB16", "3-DB16", "4-DB16", "3-DB20", "4-DB20", "5-DB20")


def free_fixes(data, b_) -> list:
    """Every free beam that does not pass gets its own section and bars — the least that passes (width
    0.20 → 0.30, depth in 5 cm steps to 1.00 m, the bars of :data:`FREE_BARS`, stirrups RB9@0.15 → DB10@0.10),
    stored on the beam itself so the main beams' mark keeps its size. Returns the lines for the summary."""
    from core import wanic_calc as C
    from core import wanic_building as B
    lib = B.library_of(data)
    f = (data.get("free") or {})
    beams = f.get("beams") or []
    lines = []
    limit = C.use_limit(b_) if hasattr(C, "use_limit") else 1.0

    def ratio_of(i):
        out = []
        analyse_free(data, b_, out, {}, {})
        tag = f"#{i + 1}"
        rs = [m.ratio for m in out if m.group == "beam" and tag in m.name.split(" · ")[0]]
        return max(rs) if rs else 0.0
    for i, bm in enumerate(beams):
        if len(bm.get("pts") or []) < 2:
            continue
        if ratio_of(i) <= limit + 1e-9:
            continue
        spec = spec_of(bm, lib, "B1")
        b0, h0 = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        found = None
        for w in sorted({max(b0, 0.20), max(b0, 0.25), max(b0, 0.30)}):
            for k in range(0, 13):
                h = round(h0 + 0.05 * k, 2)
                if h > 1.0:
                    break
                for bars in FREE_BARS:
                    for stir in ("RB9@0.15", "RB9@0.10", "DB10@0.10"):
                        bm.update(b=w, h=h, top=bars, bot=bars, stir=stir)
                        if ratio_of(i) <= limit + 1e-9:
                            found = (w, h, bars, stir)
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        if found:
            w, h, bars, stir = found
            lines.append(f"คานอิสระ #{i + 1}: {w * 100:g}×{h * 100:g} ซม. เหล็กบน-ล่าง {bars} ปลอก {stir} — ผ่าน")
        else:
            lines.append(f"คานอิสระ #{i + 1}: ยังไม่ผ่านแม้ขนาด 30×100 ซม. — ต้องเพิ่มเสา/จุดรองรับ")
    return lines


def free_of(data) -> dict:
    f = (data or {}).get("free") or {}
    return {"beams": [b for b in f.get("beams") or [] if len(b.get("pts") or []) >= 2],
            "columns": [c for c in f.get("columns") or [] if "x" in c],
            "walls": [w for w in f.get("walls") or [] if len(w.get("pts") or []) >= 2],
            "roofs": [r for r in f.get("roofs") or [] if "x0" in r],
            "footings": [ft for ft in f.get("footings") or [] if "x" in ft]}


# ---- สร้างเพิ่มเติม (owner, 30 Nov): a roof and a footing added by hand ---------------------
#
#   roofs:    {"x0", "y0", "x1", "y1", "z" (the low edge's top), "fall": "x+"/"x-"/"y+"/"y-",
#              "slope" (%), "sheet", "purlin" (section), "sp" (purlin spacing m), "added": True}
#   footings: {"x", "y", "w", "l", "t", "depth", "bars", "added": True}

ROOF_SHEET = "เมทัลชีท 0.35 มม. (ลอนสแลน)"
ADDED = "สร้างเพิ่มเติม"


def roof_geometry(r) -> dict:
    """The added roof's plane: {"pts" 4 corners (x, y, z), "len" along the fall (slope), "span"
    across, "purlins": [((x, y, z), (x, y, z))], "area" (slope m²)}."""
    x0, y0, x1, y1 = (float(r[k]) for k in ("x0", "y0", "x1", "y1"))
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    z = float(r.get("z") or 0.0)
    k = float(r.get("slope") or 10.0) / 100.0
    fall = str(r.get("fall") or "y-")
    along_y = fall[0] == "y"
    run = (y1 - y0) if along_y else (x1 - x0)
    span = (x1 - x0) if along_y else (y1 - y0)
    hi = z + k * run

    def zz(x, y):
        u = (y - y0) / run if along_y else (x - x0) / run
        if fall.endswith("-"):
            return z + k * run * u                     # low at the start side (− fall)
        return hi - k * run * u
    pts = [(x0, y0, zz(x0, y0)), (x1, y0, zz(x1, y0)), (x1, y1, zz(x1, y1)), (x0, y1, zz(x0, y1))]
    sp = float(r.get("sp") or 1.0)
    n = max(int(math.ceil(run / sp - 1e-9)), 1)
    purl = []
    for i in range(n + 1):
        u = run * i / n
        if along_y:
            purl.append(((x0, y0 + u, zz(x0, y0 + u)), (x1, y0 + u, zz(x1, y0 + u))))
        else:
            purl.append(((x0 + u, y0, zz(x0 + u, y0)), (x0 + u, y1, zz(x0 + u, y1))))
    L = run * math.sqrt(1 + k * k)
    return {"pts": pts, "len": L, "span": span, "purlins": purl, "area": L * span, "run": run, "k": k}


# ---- geometry ------------------------------------------------------------------------------

def length3(pts) -> float:
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def length2(pts) -> float:
    return sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:]))


def describe_beam(b) -> str:
    pts = b["pts"]
    rise = abs(pts[-1][2] - pts[0][2]) if len(pts[0]) > 2 else 0.0
    kind = "คานโค้ง" if b.get("curved") else ("คานเอียง" if rise > 0.02 else "คาน")
    return kind


def column_points(data) -> list:
    """(x, y) of every column the building has — grid and free."""
    from core import wanic_building as B
    E = B.elements(data)
    pts = {(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"]}
    pts |= {(round(float(c["x"]), 3), round(float(c["y"]), 3)) for c in free_of(data)["columns"]}
    return sorted(pts)


def supports_of(b, cols) -> list:
    """Indices of the beam's points that rest on a column; the two ends
    always count (on a column, a wall or another beam)."""
    pts = b["pts"]
    idx = {0, len(pts) - 1}
    for i, p in enumerate(pts):
        if any(math.hypot(p[0] - x, p[1] - y) <= TOL for x, y in cols):
            idx.add(i)
    return sorted(idx)


# ---- the model -----------------------------------------------------------------------------

def members(data) -> list:
    """[(group, kind)] for the 3D model."""
    from core import wanic_building as B
    lib = B.library_of(data)
    s = B.settings_of(data)
    f = free_of(data)
    out = []
    for i, b in enumerate(f["beams"]):
        spec = spec_of(b, lib, "B1")                     # drawn in the model: its own size
        bw, bh = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        name = f"{describe_beam(b)} (เขียนอิสระ) {b.get('mark')} {bw * 100:g}×{bh * 100:g} ซม. ยาว {length3(b['pts']):.2f} ม."
        g = B._member("structure", "beam", b.get("mark") or "B1", "rect", dict(b=B._mm(bw), h=B._mm(bh)),
                      [tuple(p) for p in b["pts"]], anchor="tc", ifc="IfcBeam", name=name,
                      info=[("ชนิด", f"{describe_beam(b)} ค.ส.ล. (เขียนอิสระ)"), ("เบอร์", b.get("mark")),
                            ("ขนาด", f"{bw * 100:g}×{bh * 100:g} ซม."), ("ยาว", f"{length3(b['pts']):.2f} ม."),
                            ("คอนกรีต", f"{bw * bh * length3(b['pts']):.3f} ลบ.ม."),
                            ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (คาน)")])
        if g is not None:
            out.append((g, "beam"))
    for c in f["columns"]:
        spec = dict(lib.get(c.get("mark"), lib["C1"]))
        if c.get("b") and c.get("h"):
            spec.update(b=float(c["b"]), h=float(c["h"]))
        cb, ch = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
        z0, z1 = float(c["z0"]), float(c["z1"])
        g = B._member("structure", "column", c.get("mark") or "C1", "rect", dict(b=B._mm(cb), h=B._mm(ch)),
                      [(float(c["x"]), float(c["y"]), z0), (float(c["x"]), float(c["y"]), z1)], ifc="IfcColumn",
                      name=f"เสา (เขียนอิสระ) {c.get('mark')} {cb * 100:g}×{ch * 100:g} ซม. สูง {z1 - z0:.2f} ม.",
                      info=[("ชนิด", "เสา ค.ส.ล. (เขียนอิสระ)"), ("เบอร์", c.get("mark")),
                            ("ตำแหน่ง", f"({float(c['x']):.2f}, {float(c['y']):.2f})"),
                            ("คอนกรีต", f"{cb * ch * (z1 - z0):.3f} ลบ.ม.")])
        if g is not None:
            out.append((g, "column"))
    for wl in f["walls"]:
        t = float(wl.get("t") or 0.10)
        h = float(wl.get("h") or 0.0) or float(s["floor_h"]) - float(lib["B1"].get("h", 0.4))
        z = float(wl.get("z") or 0.0)
        L = length2(wl["pts"])
        kind = "ผนังโค้ง" if wl.get("curved") else "ผนัง"
        g = B._member("structure", "wall", f"{kind} (เขียนอิสระ)", "rect", dict(b=B._mm(t), h=B._mm(h)),
                      [(p[0], p[1], z) for p in wl["pts"]], anchor="bc", ifc="IfcWall",
                      name=f"{kind} (เขียนอิสระ) หนา {t * 100:g} ซม. สูง {h:.2f} ม. ยาว {L:.2f} ม.",
                      info=[("ชนิด", f"{kind} ก่ออิฐฉาบปูน (เขียนอิสระ)"), ("ยาว", f"{L:.2f} ม."),
                            ("สูง", f"{h:.2f} ม."), ("พื้นที่", f"{L * h:.2f} ตร.ม."),
                            ("รายการ BOQ", "หมวด 6 งานผนัง/ฉาบ")])
        if g is not None:
            out.append((g, "wall"))
    for r in f["roofs"]:
        geo = roof_geometry(r)
        pts = geo["pts"]
        cx = sum(p[0] for p in pts) / 4
        cy = sum(p[1] for p in pts) / 4
        # the sheet: one plane down the fall, as wide as the roof, on top of the purlins
        fall = str(r.get("fall") or "y-")
        (a0, a1), (b0, b1) = geo["purlins"][0], geo["purlins"][-1]
        lo = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2, (a0[2] + a1[2]) / 2 + 0.10)
        hi = ((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2, (b0[2] + b1[2]) / 2 + 0.10)
        _ = fall
        g = B._member("roof", "sheet", "หลังคาเพิ่มเติม", "rect", dict(b=B._mm(geo["span"]), h=5.0), [lo, hi],
                      anchor="bc", ifc="IfcRoof",
                      name=f"หลังคาเพิ่มเติม ({ADDED}) {r.get('sheet') or ROOF_SHEET} {geo['area']:.2f} ตร.ม. "
                           f"ลาด {r.get('slope', 10)} %")
        if g is not None:
            out.append((g, "sheet"))
        lab = r.get("purlin") or "C 100×50×20×2.3"
        for a_, b_ in geo["purlins"]:
            pg = B._member("roof", "purlin", "แป", "rect", dict(b=50.0, h=B._mm(0.10)),
                           [a_, b_], anchor="tc", ifc="IfcMember",
                           name=f"แปหลังคาเพิ่มเติม {lab} ({ADDED})")
            if pg is not None:
                out.append((pg, "purlin"))
        _ = cx, cy
    for ft in f["footings"]:
        w, l_, t = float(ft.get("w") or 1.0), float(ft.get("l") or ft.get("w") or 1.0), float(ft.get("t") or 0.30)
        dp = float(ft.get("depth") or 1.5)
        gz = -B.floor_lift(s)
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
        x, y = float(ft["x"]), float(ft["y"])
        bx.box(x - w / 2, x + w / 2, y - l_ / 2, y + l_ / 2, -dp, -dp + t, {"color": (0.78, 0.77, 0.74)})
        g = bx.group(f"ฐานรากเพิ่มเติม ({ADDED}) {w:.2f}×{l_:.2f}×{t:.2f} ม. ลึก {dp:.2f} ม. เหล็ก {ft.get('bars') or 'DB12@0.15'}",
                     "structure", "footing", "ฐานรากเพิ่มเติม", "IfcFooting")
        if g is not None:
            out.append((g, "footing"))
    return out


def added_quantities(data) -> dict:
    """What the added roofs and footings take: {"roof_area", "purlin_m", "purlin_kg", "ft_conc", "ft_form",
    "ft_dig", "ft_bars": [(dia, m)], "ft_lean"}."""
    from core import wanic_profiles as PF
    f = free_of(data)
    q = {"roof_area": 0.0, "purlin_m": 0.0, "purlin_kg": 0.0, "ft_conc": 0.0, "ft_form": 0.0, "ft_dig": 0.0,
         "ft_bars": [], "ft_lean": 0.0, "roofs": len(f["roofs"]), "footings": len(f["footings"])}
    for r in f["roofs"]:
        geo = roof_geometry(r)
        q["roof_area"] += geo["area"]
        m = sum(math.dist(a, b) for a, b in geo["purlins"])
        q["purlin_m"] += m
        try:
            from core import wanic_building as B
            fam, p = B.steel_lookup(r.get("purlin") or "C 100×50×20×2.3")
            q["purlin_kg"] += m * PF.weight_per_m(fam, p)
        except Exception:                            # noqa: BLE001 - a light C section
            q["purlin_kg"] += m * 3.5
    for ft in f["footings"]:
        w, l_, t = float(ft.get("w") or 1.0), float(ft.get("l") or ft.get("w") or 1.0), float(ft.get("t") or 0.30)
        dp = float(ft.get("depth") or 1.5)
        q["ft_conc"] += w * l_ * t
        q["ft_form"] += 2 * (w + l_) * t
        q["ft_dig"] += (w + 0.3) * (l_ + 0.3) * dp
        q["ft_lean"] += w * l_ * 0.05
        from core import wanic_rc as R
        bar = R.parse_bar(ft.get("bars") or "DB12@0.15")
        if bar and bar.s:
            n1, n2 = R.mesh_count(min(w, l_), bar.s), R.mesh_count(max(w, l_), bar.s)
            q["ft_bars"].append((f"{bar.kind}{bar.d}", n1 * (max(w, l_) - 0.1) + n2 * (min(w, l_) - 0.1)))
    for k in ("roof_area", "purlin_m", "purlin_kg", "ft_conc", "ft_form", "ft_dig", "ft_lean"):
        q[k] = round(q[k], 3)
    return q


def check_added(data, b_) -> list:
    """The calculation of the added roofs (the purlin across its span under the sheet, the wind
    and a person) and footings (the soil under what stands on it)."""
    from core import wanic_calc as C
    out = []
    f = free_of(data)
    for r in f["roofs"]:
        geo = roof_geometry(r)
        sec = C.section(r.get("purlin") or "C 100×50×20×2.3")
        sp = float(r.get("sp") or 1.0)
        L = geo["span"] if geo["span"] < 4.0 else geo["span"] / math.ceil(geo["span"] / 4.0)   # rafter / beam every ≤ 4 m
        # sheet + roof live load: หลังคา 50 กก./ตร.ม. กฎกระทรวง 2566 ข้อ 11 (owner 17 Dec «ตามมาตรฐาน และ กฎหมาย
        # กฎกระทรวง» — was 30)
        w = (5.0 + float(b_.get("ll_roof", 50.0) or 50.0)) * sp + sec["kg_m"]
        M = w * L * L / 8.0
        Ma = 0.6 * b_["fy_steel"] * 1e4 * sec["S"]
        out.append(C.Member("roof", f"แปหลังคาเพิ่มเติม {r.get('purlin') or 'C 100×50×20×2.3'} @{sp:.2f} ม. ({ADDED})",
                            f"M = {M:,.1f} กก.-ม. (ช่วง {L:.2f} ม.)", f"Ma = 0.6Fy·S = {Ma:,.1f} กก.-ม.",
                            M / Ma if Ma else 9.9, f"น้ำหนัก {w:,.1f} กก./ม."))
        out[-1].dl = f"{5.0 * sp + sec['kg_m']:,.1f} กก./ม. (แผ่นมุง 5 กก./ตร.ม. × {sp:.2f} ม. + แปเอง)"
        out[-1].ll = (f"{float(b_.get('ll_roof', 50.0) or 50.0) * sp:,.1f} กก./ม. (หลังคา "
                      f"{float(b_.get('ll_roof', 50.0) or 50.0):g} กก./ตร.ม. กฎกระทรวง 2566 ข้อ 11)")
    for ft in f["footings"]:
        w, l_ = float(ft.get("w") or 1.0), float(ft.get("l") or ft.get("w") or 1.0)
        x, y = float(ft["x"]), float(ft["y"])
        P = 0.0
        for c in f["columns"]:                            # a free column standing on it
            if abs(float(c["x"]) - x) <= w / 2 and abs(float(c["y"]) - y) <= l_ / 2:
                P += float(c.get("load") or 0.0)
        P += float(ft.get("load") or 0.0)
        q = (P + w * l_ * float(ft.get("t") or 0.3) * 2400.0) / (w * l_) / 1000.0
        qa = float(b_["soil"])
        out.append(C.Member("footing", f"ฐานรากเพิ่มเติม ที่ ({x:.2f}, {y:.2f}) {w:.2f}×{l_:.2f} ม. ({ADDED})",
                            f"q = {q:.2f} ตัน/ตร.ม. (น้ำหนักที่ลง {P / 1000:.2f} ตัน)", f"qa = {qa:g} ตัน/ตร.ม.",
                            q / qa if qa else 9.9, "กรอกน้ำหนักที่ลงฐานได้ในชิ้นส่วน (load กก.)"))
        out[-1].dl = (f"{(P + w * l_ * float(ft.get('t') or 0.3) * 2400.0) / 1000:,.2f} ตัน (น้ำหนักที่กรอก/จากเสา + ฐาน "
                      "ค.ส.ล. 2,400 กก./ลบ.ม.)")
        out[-1].ll = "รวมอยู่ในน้ำหนักที่กรอก (load กก.) — ใส่ตามกฎกระทรวง 2566 ข้อ 11"
    return out


# ---- the calculation ------------------------------------------------------------------------

def free_reactions(data, b_) -> list:
    """The factored reactions of the free beams at the supports that are
    not a column — an end on a main beam (คานอิสระวางบนคานหลัก):
    [((x, y, z), R kg, DL share)] — the calculation puts them on the main
    beam under each as a point load."""
    from core import wanic_calc as C
    got = []
    analyse_free(data, b_, [], {}, {}, reacts=got)
    _ = C
    return got


def slab_on_free(data, b_, b) -> dict:
    """The slab a free beam carries (owner, 2 Dec: «คานอิสระทุกตัว พื้นทุกตัว … ติดกับอาคารเดิม ให้นำไป
    คำนวณโครงสร้างด้วย»): a straight free beam inside a room at a floor splits that room's slab in two
    panels; each panel hands the beam its share by the same rule as the main beams (S/3 across the
    short way, S/6·(3 − m²) along the long way). Returns {"wu", "wd", "wl", "room", "mark", "panels":
    [(a, b)], "t", "dead"} — empty when the beam carries no suspended slab."""
    from core import wanic_building as B
    from core import wanic_calc as C
    pts = b.get("pts") or []
    if b.get("cant") or len(pts) < 2:
        return {}
    (x0, y0), (x1, y1) = pts[0][:2], pts[-1][:2]
    if abs(x1 - x0) > 1e-6 and abs(y1 - y0) > 1e-6:
        return {}                                            # a slanting beam: carries no slab panel
    horiz = abs(y1 - y0) <= 1e-6
    H = float(B.settings_of(data)["floor_h"]) or 3.0
    lvl = int(round(float(pts[0][2] if len(pts[0]) > 2 else 0.0) / H))
    E = B.elements(data)
    lib = B.library_of(data)
    D_, L_ = C.factors(b_)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    for sl in E["slabs"]:
        rm = sl["room"]
        if sl.get("floor", 0) != lvl:
            continue
        rx0, ry0 = float(rm["x"]), float(rm["y"])
        rx1, ry1 = rx0 + float(rm["w"]), ry0 + float(rm["d"])
        if not (rx0 + 1e-6 < mx < rx1 - 1e-6 and ry0 + 1e-6 < my < ry1 - 1e-6):
            continue
        spc = lib.get(sl["mark"], {})
        if sl.get("ground") or spc.get("ground") or B.is_precast(spc):
            return {}                                        # on the soil / planks span beam to beam
        t = float(spc.get("t", 0.10))
        dead = t * b_["concrete"] + b_["finish"]
        run = abs(x1 - x0) if horiz else abs(y1 - y0)       # the beam's length across the room
        if horiz:
            sides = (my - ry0, ry1 - my)
        else:
            sides = (mx - rx0, rx1 - mx)
        coef = 0.0
        panels = []
        for dd in sides:
            S_, Lr = min(run, dd), max(run, dd)
            if S_ <= 1e-6:
                continue
            m_ = S_ / Lr
            along_long = run >= dd                            # the beam on the panel's long side
            # พื้นทางเดียว (S/L < 0.5): half the short span onto the long beam, wS/2 (as wanic_calc)
            coef += (S_ / 2.0 if m_ < 0.5 else S_ / 6.0 * (3 - m_ * m_)) if along_long else S_ / 3.0
            panels.append((round(run if horiz else dd, 3), round(dd if horiz else run, 3)))
        ll_rm = C.room_live(b_, rm)[0]                       # กฎกระทรวง 2566 ข้อ 11 by the room's use
        return {"wu": (D_ * dead + L_ * ll_rm) * coef, "wd": dead * coef, "wl": ll_rm * coef,
                "coef": coef, "room": rm, "mark": sl["mark"], "panels": panels, "t": t, "dead": dead,
                "floor": lvl}
    return {}


def split_panel_checks(data, b_, out) -> None:
    """The slab panels a free beam makes (the room's slab cut in two): each checked as a slab of its
    own by the วสท. coefficient method, the free beam side continuous."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_rc as R
    lib = B.library_of(data)
    D_, L_ = C.factors(b_)
    E = B.elements(data)
    for i, b in enumerate(free_of(data)["beams"]):
        sl = slab_on_free(data, b_, b)
        if not sl:
            continue
        spc = lib.get(sl["mark"], {})
        rooms = [s_["room"] for s_ in E["slabs"] if s_.get("floor", 0) == sl["floor"]]
        disc0 = C.discontinuous_edges(sl["room"], rooms)
        for pa, pb in sl["panels"]:
            a, b2 = sorted((float(pa), float(pb)))
            if a <= 0.05:
                continue
            disc = max(0, min(disc0, 3))                     # the free beam's edge is continuous
            ll_rm, ll_why = C.room_live(b_, sl["room"])          # กฎกระทรวง 2566 ข้อ 11 by the room's use
            wu = D_ * sl["dead"] + L_ * ll_rm
            m_ = a / b2
            if m_ < 0.5:
                Mu, kind = wu * a * a / (10.0 if disc <= 2 else 8.0), "พื้นทางเดียว"
            else:
                Mu, kind = C.slab_moment(m_, disc) * wu * a * a, f"พื้นสองทาง กรณี {disc + 1} (m = {m_:.2f})"
            bar = R.parse_bar(spc.get("bars"))
            t = sl["t"]
            d = t - R.slab_cover(spc) - (bar.d / 2000.0 if bar else 0.005)
            cap = 0.0
            if bar and bar.s:
                As = bar.area / bar.s
                if b_["method"] == "SDM":
                    aa = As * C.fy_of(bar, b_) / (0.85 * b_["fc"] * 100)
                    cap = C.phi(b_, "flex") * As * C.fy_of(bar, b_) * (d * 100 - aa / 2) / 100
                else:
                    cap = As * C.fs_of(bar, b_) * 0.875 * d * 100 / 100
            tmin = C.slab_tmin(a, b2, m_ < 0.5, disc, C.fy_of(bar, b_) if bar else b_["fy_rb"])
            out.append(C.Member("slab", f"{sl['mark']} {sl['room'].get('name', '')} {a:.2f}×{b2:.2f} ม. "
                                        f"(แบ่งด้วยคานอิสระ {b.get('mark') or 'B1'} #{i + 1})",
                                f"Mu = {Mu:,.1f} กก.-ม./ม. ({kind})", f"φMn = {cap:,.1f} กก.-ม./ม.",
                                max(Mu / cap if cap else 9.9, tmin / t if t else 9.9),
                                f"wu = {wu:,.0f} กก./ตร.ม. · หนาขั้นต่ำ {tmin * 100:.1f} ซม. · "
                                "แผ่นพื้นวางบนคานอิสระ — ขอบด้านคานอิสระต่อเนื่อง",
                                qty=wu, qty_unit="กก./ตร.ม. (คน/ของวางเพิ่ม)", qty_factor=L_))
            out[-1].dl = f"{sl['dead']:,.0f} กก./ตร.ม. (พื้น ค.ส.ล. {t:.2f} × 2,400 + ผิวพื้น/ฝ้า)"
            out[-1].ll = C.ll_text(b_, ll_rm, ll_why)
            out[-1].strength = Mu / cap if cap else 9.9
            out[-1].picture = {"kind": "slab", "a": a, "b": b2, "t": t, "qd": sl["dead"], "ql": ll_rm,
                               "qu": wu, "fd": D_, "fl": L_, "Mu": Mu, "cap": cap, "one_way": m_ < 0.5,
                               "disc": disc, "mark": sl["mark"]}


def analyse_free(data, b_, out, col_load, col_lv, reacts=None) -> list:
    """Free beams and columns into the calculation: each beam continuous
    over its supports, the load per horizontal metre (its own weight ÷ cos
    on a slope, the extra load, a free wall standing on it), the reactions
    to the columns below; free columns checked for axial load + minimum
    eccentricity. Returns the free-column loads [((x, y), Pu)]."""
    from core import wanic_building as B
    from core import wanic_calc as C
    lib = B.library_of(data)
    s = B.settings_of(data)
    D_, L_ = C.factors(b_)
    conc = b_["concrete"]
    f = free_of(data)
    cols = column_points(data)
    free_load: dict = {}
    free_dl: dict = {}                                       # the same, unfactored dead / live (DL, LL)
    free_ll: dict = {}
    for i, b in enumerate(f["beams"]):
        mark = b.get("mark") or "B1"
        spec = spec_of(b, lib, "B1")
        bw, bh = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        pts = b["pts"]
        if b.get("cant"):
            # คานยื่น (owner, 1 Dec): fixed in the beam it springs from, free at the tip
            L = length2(pts) or 1e-3
            w = D_ * bw * bh * conc + D_ * float(b.get("w") or 0.0)
            Mu, Vu = w * L * L / 2.0, w * L
            cap = C.beam_capacity(spec, b_, b_["fc"])
            hmin = L / 8.0                                            # ACI 9.5(a): a cantilever ≥ L/8
            r = max(Mu / cap["top"] if cap["top"] else 9.9, Vu / cap["V"] if cap["V"] else 9.9, hmin / bh)
            out.append(C.Member("beam", f"คานยื่นอิสระ {mark} #{i + 1} · ยื่น {L:.2f} ม."
                                        + (f" จาก{b['from']}" if b.get("from") else ""),
                                f"Mu− {Mu:,.0f} กก.-ม. (ที่โคน) · Vu {Vu:,.0f} กก.",
                                f"φMn บน {cap['top']:,.0f} · φVn {cap['V']:,.0f} · ลึก ≥ L/8 = {hmin * 100:.0f} ซม.",
                                r, f"w = {w:,.0f} กก./ม. · เหล็กบนยึดเข้าคานที่ยื่นออก ≥ ระยะฝัง Ld",
                                None, qty=w / ((D_ + L_) / 2.0), qty_unit="กก. ต่อเมตรของคาน"))
            out[-1].dl = (f"{w / D_:,.0f} กก./ม. (คาน {bw * 100:.0f}×{bh * 100:.0f} ซม. × {conc:,.0f} + น้ำหนักที่กรอก "
                          f"{float(b.get('w') or 0.0):,.0f}) · รวม {w / D_ * L / 1000:,.2f} ตัน")
            out[-1].ll = "ไม่มีพื้นบนคานยื่นนี้ — ถ้ามีคน/ของ ใส่น้ำหนักเพิ่ม (กฎกระทรวง 2566 ข้อ 11)"
            if reacts is not None:
                p0 = pts[0]
                reacts.append(((p0[0], p0[1], p0[2]), Vu))
            continue
        sup = supports_of(b, cols)
        spans = []
        sdl, sll = [], []                                    # per span, unfactored kg/m
        slab_ = slab_on_free(data, b_, b)                   # the slab either side of it
        for a, c in zip(sup, sup[1:]):
            seg = pts[a:c + 1]
            Lh = length2(seg) or 1e-3
            L3 = length3(seg)
            w = D_ * bw * bh * conc * L3 / Lh + (D_ * float(b.get("w") or 0.0)) + float(slab_.get("wu") or 0.0)
            for wl in f["walls"]:                      # a free wall standing on this beam
                if all(any(math.hypot(p[0] - q[0], p[1] - q[1]) < TOL for q in seg) for p in wl["pts"][:2]):
                    hh = float(wl.get("h") or 0.0) or float(s["floor_h"]) - bh
                    w += D_ * b_["wall_kg_m2"] * hh
            wl_ = float(slab_.get("wl") or 0.0)
            sll.append(wl_)
            sdl.append(max(w - L_ * wl_, 0.0) / D_)
            spans.append(C.Span(Lh, w))
        res = C.solve_beam(spans)
        cap = C.beam_capacity(spec, b_, b_["fc"])
        sdm = b_["method"] == "SDM"
        res.caps = {"M+": cap["bot"], "M-": cap["top"], "V": cap["V"], "Vc": cap["Vc"],
                    "lab_M": "φMn" if sdm else "Ma", "lab_V": "φVn" if sdm else "Va",
                    "lab_Vc": "φVc" if sdm else "vc·bd"}
        res.mark, res.spec, res.level, res.axis, res.line = mark, spec, 1, "x", 0.0
        res.ground, res.z, res.free = False, float(pts[0][2]), True
        r = max(res.Mmax / cap["bot"] if cap["bot"] else 9.9,
                -res.Mmin / cap["top"] if cap["top"] and res.Mmin < 0 else 0.0,
                res.Vmax / cap["V"] if cap["V"] else 9.9)
        kind = describe_beam(b)
        note = f"w = {', '.join(f'{sp.w:,.0f}' for sp in spans)} กก./ม. (ต่อเมตรแนวราบ)"
        if slab_:
            note += (f" · รวมน้ำหนักพื้น {slab_['mark']} {slab_['room'].get('name', '')} สองข้าง "
                     f"{slab_['wu']:,.0f} กก./ม. (ช่วงรับ {slab_['coef']:.2f} ม.) — แรงปฏิกิริยาส่งเข้าคาน/เสาที่รองรับ")
        if b.get("curved"):
            note += " · คานโค้งมีแรงบิด — ให้วิศวกรตรวจแรงบิดและเหล็กปลอกปิด"
        out.append(C.Member("beam", f"{kind}อิสระ {mark} #{i + 1} · ยาว {length3(pts):.2f} ม. · {len(spans)} ช่วง",
                            f"Mu+ {res.Mmax:,.0f} · Mu− {max(0.0, -res.Mmin):,.0f} กก.-ม. · Vu {res.Vmax:,.0f} กก.",
                            f"{res.caps['lab_M']} ล่าง {cap['bot']:,.0f} · บน {cap['top']:,.0f} · {res.caps['lab_V']} {cap['V']:,.0f}",
                            r, note, res, qty=max(sp.w for sp in spans) / ((D_ + L_) / 2.0),
                            qty_unit="กก. ต่อเมตรของคาน"))
        out[-1].dl = (f"สูงสุด {max(sdl):,.0f} กก./ม. (คาน {bw * 100:.0f}×{bh * 100:.0f} ซม. × {conc:,.0f} + พื้น + ผนัง "
                      f"+ ที่กรอก) · รวม {sum(d_ * sp.L for d_, sp in zip(sdl, spans)) / 1000:,.2f} ตัน")
        out[-1].ll = (f"สูงสุด {max(sll):,.0f} กก./ม. (จากพื้น กฎกระทรวง 2566 ข้อ 11) · รวม "
                      f"{sum(l_ * sp.L for l_, sp in zip(sll, spans)) / 1000:,.2f} ตัน")
        fac_ = sum(sp.w * sp.L for sp in spans)
        sh_d = sum(D_ * d_ * sp.L for d_, sp in zip(sdl, spans)) / fac_ if fac_ else 1.0
        for idx, R_ in zip(sup, res.reactions):
            p = pts[idx]
            k_ = next(((x, y) for x, y in cols if math.hypot(p[0] - x, p[1] - y) <= TOL), None)
            if k_ is None:
                if reacts is not None:               # an end on a main beam: its load goes there
                    reacts.append(((p[0], p[1], p[2]), R_))
                continue
            free_load[k_] = free_load.get(k_, 0.0) + R_
            free_dl[k_] = free_dl.get(k_, 0.0) + R_ * sh_d / D_
            free_ll[k_] = free_ll.get(k_, 0.0) + (R_ * (1 - sh_d) / L_ if L_ else 0.0)
            col_load[k_] = col_load.get(k_, 0.0) + R_
            col_lv[(k_, 1)] = col_lv.get((k_, 1), 0.0) + R_
    loads = []
    for c in f["columns"]:
        spec = spec_of(c, lib, "C1")
        k_ = (round(float(c["x"]), 3), round(float(c["y"]), 3))
        Hc = float(c["z1"]) - float(c["z0"])
        Pu = free_load.get(k_, 0.0) + D_ * float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * Hc
        hh = max(float(spec.get("b", 0.2)), float(spec.get("h", 0.2)))
        Mu = Pu * (0.015 + 0.03 * hh)
        if b_["method"] == "SDM":
            curve = C.pm_curve(spec, b_)
            r = C.pm_ratio(curve, Mu, Pu)
            dia = C.PMResult(curve, Mu, Pu)
            capt = "ตรวจด้วยแผนภาพ P-M"
        else:
            cap = C.column_capacity(spec, b_, b_["fc"])
            r, dia, capt = Pu / cap if cap else 9.9, None, f"P ยอมให้ {cap / 1000:,.2f} ตัน"
        out.append(C.Member("column", f"{c.get('mark') or 'C1'} อิสระ ที่ ({k_[0]:.2f}, {k_[1]:.2f}) สูง {Hc:.2f} ม.",
                            f"Pu = {Pu / 1000:,.2f} ตัน · Mu = {Mu:,.0f} กก.-ม.", capt, r,
                            "รับแรงจากคานอิสระ — ฐานรากใต้เสาใช้เบอร์ F1 (ตรวจในตารางฐานราก)", dia,
                            qty=Pu / ((D_ + L_) / 2.0) / 1000.0, qty_unit="ตัน ต่อเสา 1 ต้น"))
        own_c = float(spec.get("b", 0.2)) * float(spec.get("h", 0.2)) * conc * Hc
        out[-1].dl = f"{(free_dl.get(k_, 0.0) + own_c) / 1000:,.2f} ตัน (จากคานอิสระ + เสาเอง)"
        out[-1].ll = f"{free_ll.get(k_, 0.0) / 1000:,.2f} ตัน (จากพื้น กฎกระทรวง 2566 ข้อ 11)"
        loads.append((k_, Pu))
    return loads


# ---- เหล็กเสริมคานอิสระ / คานยื่น (owner, 1 Dec: «คานยื่นอิสระ ให้มีเหล็กเสริม … ถอด BOQ ได้เหมือนคานปกติ») ----

def _off(p, q, side, z_off):
    """p→q's horizontal normal × side, z shifted: a point beside p."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy) or 1.0
    return (p[0] - dy / L * side, p[1] + dx / L * side, p[2] + z_off)


def beam_bar_pieces(data) -> list:
    """Every free beam's bars as the normal beams': [{"beam" i, "mark", "label", "bar" (R.Bar), "shape",
    "length" one bar, "count", "paths" [[(x, y, z)…] one polyline per bar], "rings" [[4 points]…]}].
    A cantilever's top bars run back into what it springs from the anchorage ``R.lap_length`` and turn
    down at the tip (``R.beam_end_leg``); its bottom bars turn up 12 d at the tip. A free beam between
    supports: both ends as a normal beam's outer end. Stirrups by ``R.stirrup_count`` (2h zones). The
    3-D, the take-off, the cutting list and the BOQ read these."""
    from core import wanic_building as B
    from core import wanic_rc as R
    lib = B.library_of(data)
    col_half = float((lib.get("C1") or {}).get("b", 0.2)) / 2
    out = []
    for i, bm in enumerate(free_of(data)["beams"]):
        spec = spec_of(bm, lib, "B1")
        b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        cv = R.cover_of(spec, "beam") + 0.006
        pts = [tuple(float(v) for v in p) for p in bm["pts"]]
        if len(pts) < 2 or length2(pts) < 0.1:
            continue
        cant = bool(bm.get("cant"))
        mark = bm.get("mark") or "B1"
        p0, p1 = pts[0], pts[1]
        q0, q1 = pts[-2], pts[-1]
        d0 = math.dist(p0[:2], p1[:2]) or 1.0
        d1 = math.dist(q0[:2], q1[:2]) or 1.0
        u0 = ((p1[0] - p0[0]) / d0, (p1[1] - p0[1]) / d0)
        u1 = ((q1[0] - q0[0]) / d1, (q1[1] - q0[1]) / d1)
        for key, top in (("top", True), ("bot", False)):
            bar = R.parse_bar(spec.get(key))
            if not bar or not bar.n:
                continue
            leg = R.beam_end_leg(bar, h, top)
            if cant:
                back = R.lap_length(bar) if top else 0.15          # anchored into the beam it springs from
                e0, e1 = back, -cv                                  # to the tip, less the cover
                leg0, leg1 = 0.0, leg
            else:
                e0 = e1 = col_half - cv
                leg0 = leg1 = leg
            zo = -cv if top else -h + cv
            paths = []
            for k in range(bar.n):
                side = -b / 2 + cv + (b - 2 * cv) * (k / (bar.n - 1) if bar.n > 1 else 0.5)
                line = []
                for j, p in enumerate(pts):                 # each point beside the path, square to it
                    a1, a2 = (p, pts[j + 1]) if j + 1 < len(pts) else (pts[j - 1], p)
                    dx, dy = a2[0] - a1[0], a2[1] - a1[1]
                    Lh = math.hypot(dx, dy) or 1.0
                    line.append((p[0] - dy / Lh * side, p[1] + dx / Lh * side, p[2] + zo))
                a_ = (line[0][0] - u0[0] * e0, line[0][1] - u0[1] * e0, line[0][2])
                b_ = (line[-1][0] + u1[0] * e1, line[-1][1] + u1[1] * e1, line[-1][2])
                poly = [a_] + line[1:-1] + [b_]
                sg = -1.0 if top else 1.0
                if leg0:
                    poly = [(a_[0], a_[1], a_[2] + sg * leg0)] + poly
                if leg1:
                    poly = poly + [(b_[0], b_[1], b_[2] + sg * leg1)]
                paths.append(poly)
            ln = sum(math.dist(p, q) for p, q in zip(paths[0], paths[0][1:]))
            what = ("เหล็กบน ฝังเข้าคานต้น " + f"{R.lap_length(bar):.2f} ม." if top else "เหล็กล่าง") if cant \
                else ("เหล็กบน" if top else "เหล็กล่าง")
            shape = (f"งอ{'ลง' if top else 'ขึ้น'} 90° ปลายยื่น {leg:.2f} ม." if cant
                     else f"งอ{'ลง' if top else 'ขึ้น'} 90° {leg:.2f} ม. 2 ปลาย")
            out.append({"beam": i, "mark": mark, "cant": cant, "label": what, "bar": bar, "shape": shape,
                        "length": ln, "count": bar.n, "paths": paths, "rings": []})
        st = R.parse_bar(spec.get("stir"))
        if st and st.s:
            L = length2(pts)
            rings = []
            zone, s_end = R.end_stirrups(spec)
            zone = min(zone, L / 3)
            hw = b / 2 - cv
            acc = 0.0
            segs = list(zip(pts, pts[1:]))
            t = 0.05
            cnt = R.stirrup_count(L, spec)
            while t < L - 0.03 and len(rings) < cnt:
                acc = 0.0
                for p, q in segs:                                    # the point at t along the path
                    sl = math.dist(p[:2], q[:2])
                    if acc + sl >= t - 1e-9 or (p, q) == segs[-1]:
                        f = (t - acc) / sl if sl else 0.0
                        c = (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, p[2] + (q[2] - p[2]) * f)
                        dx, dy = (q[0] - p[0]) / (sl or 1), (q[1] - p[1]) / (sl or 1)
                        break
                    acc += sl
                nx, ny = -dy, dx
                zt, zb = c[2] - cv, c[2] - h + cv
                rings.append([(c[0] - nx * hw, c[1] - ny * hw, zb), (c[0] + nx * hw, c[1] + ny * hw, zb),
                              (c[0] + nx * hw, c[1] + ny * hw, zt), (c[0] - nx * hw, c[1] - ny * hw, zt)])
                t += s_end if (t < zone or (not cant and t > L - zone)) else (st.s or 0.15)
            out.append({"beam": i, "mark": mark, "cant": cant, "label": "เหล็กปลอก", "bar": st,
                        "shape": "ปลอกปิด ขอ 135°", "length": 2 * (b + h - 4 * R.COVER["beam"]) + 0.20,
                        "count": len(rings), "paths": [], "rings": rings})
    return out


# ---- คำนวณโครงสร้างใหม่ทุกรายการ (owner, 4 Dec): what will be calculated, counted first ----------------------

def _on_segment(p, a, b, tol=TOL) -> bool:
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    L2 = (bx - ax) ** 2 + (by - ay) ** 2
    if L2 < 1e-12:
        return math.hypot(p[0] - ax, p[1] - ay) <= tol
    t = max(0.0, min(1.0, ((p[0] - ax) * (bx - ax) + (p[1] - ay) * (by - ay)) / L2))
    return math.hypot(p[0] - ax - t * (bx - ax), p[1] - ay - t * (by - ay)) <= tol


def beams_on_free(data) -> list:
    """Indices of the free beams with an end resting on another free beam (not on a column)."""
    f = free_of(data)
    cols = column_points(data)
    out = []
    for i, b in enumerate(f["beams"]):
        for p in (b["pts"][0], b["pts"][-1]):
            if any(math.hypot(p[0] - x, p[1] - y) <= TOL for x, y in cols):
                continue
            if any(j != i and any(_on_segment(p, o["pts"][k], o["pts"][k + 1]) for k in range(len(o["pts"]) - 1))
                   for j, o in enumerate(f["beams"])):
                out.append(i)
                break
    return out


def inventory(data) -> dict:
    """What the model holds to calculate — only what is in it: {"rows": [(Thai name, n)], "total", "free",
    "on_free"} (the free beams, and those of them resting on another free beam)."""
    from core import wanic_building as B
    E = B.elements(data)
    f = free_of(data)
    gb = sum(1 for b in E["beams"] if b.get("ground"))
    rb = sum(1 for b in E["beams"] if b.get("roof"))
    rows = [("ฐานราก", len(E["footings"]) + len(f["footings"])), ("ตอม่อ", len(E["stumps"])),
            ("คานคอดิน", gb), ("เสา", len(E["columns"]) + len(f["columns"])),
            ("คานชั้นบน", len(E["beams"]) - gb - rb), ("คานหลังคา", rb), ("พื้น", len(E["slabs"])),
            ("บันได", len(E["stairs"]))]
    rows = [(k, n) for k, n in rows if n]
    free = len(f["beams"])
    on = len(beams_on_free(data))
    total = sum(n for _k, n in rows) + free
    return {"rows": rows, "total": total, "free": free, "on_free": on}


def inventory_text(inv) -> str:
    lines = [f"รายการที่จะคำนวณตามโมเดล {inv['total']} รายการ (คำนวณเฉพาะที่มีในโมเดลเท่านั้น):"]
    lines += [f"• {k} {n} รายการ" for k, n in inv["rows"]]
    lines.append(f"• งานคานอิสระ {inv['free']} รายการ")
    lines.append(f"• งานคานที่วางบนคานอิสระ {inv['on_free']} รายการ")
    return "\n".join(lines)
