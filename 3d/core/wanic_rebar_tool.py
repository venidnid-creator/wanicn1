# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เครื่องมือสร้างเหล็กเสริมฐานราก (owner, 20 Dec, ข้อ 62: «งานโครงสร้าง ให้มีการสร้างเหล็กในเอ็กเทนชั่นแบบนี้» with
the picture of a rebar extension's pile caps — square, triangle, pentagon, hexagon — and «รูปแบบฐานราก»).

A footing of a chosen type is put in the model on its own, with its bars: the concrete (see-through), the bottom
mesh both ways cut to the cap's outline and turned up at the ends, a ring bar round the cap, the column's starter
bars down to the mesh and turned out, and the ties. Every size comes from the program's own rules, not a guess:
the pile spacing and edge distance of :func:`core.wanic_building.pile_cap_size` / ``pile_edge`` (กฎกระทรวง
ฐานราก 2566 ข้อ 21–22, ACI 318 13.4.2.1), the cover of :data:`core.wanic_rc.COVER`, the weights of มอก. 20 / 24
(:attr:`core.wanic_rc.Bar.kg_m`), the lap of :data:`core.wanic_rc.LAP_D`. The cap of 3, 5 and 6 piles is the
hull round its piles at the edge distance with the corners cut square to the corner (a chamfer through the
point ``e`` beyond the pile), as such caps are cast; 1, 2 and 4 piles and a spread footing are rectangles.

The BOQ is measured from the very bars and concrete built: concrete, lean concrete, sand, formwork round the
sides, and the bars by size in metres and kilograms (+ the cutting waste of :data:`core.wanic_rc.WASTE`)."""
from __future__ import annotations

import math

from core import wanic_building as B
from core import wanic_rc as R

EXT_KEY = "wanic_rebar_tool"
TYPES = [
    ("spread", "ฐานแผ่ (ไม่มีเสาเข็ม)", 0),
    ("p1", "ฐานรากเข็ม 1 ต้น", 1),
    ("p2", "ฐานรากเข็ม 2 ต้น", 2),
    ("p3", "ฐานรากเข็ม 3 ต้น (สามเหลี่ยม)", 3),
    ("p4", "ฐานรากเข็ม 4 ต้น", 4),
    ("p5", "ฐานรากเข็ม 5 ต้น (ห้าเหลี่ยม)", 5),
    ("p6", "ฐานรากเข็ม 6 ต้น (หกเหลี่ยม)", 6),
]
PILES = {k: n for k, _t, n in TYPES}
LEAN = 0.05                     # คอนกรีตหยาบรองพื้น
SAND = 0.05                     # ทรายรองพื้น
COLOURS = {"concrete": (0.78, 0.78, 0.76), "mesh": (0.55, 0.30, 0.15), "ring": (0.55, 0.30, 0.15),
           "main": (0.72, 0.16, 0.12), "tie": (0.90, 0.45, 0.10), "pile": (0.66, 0.66, 0.64)}


def default_spec() -> dict:
    return {"type": "p3", "pile_b": 0.22, "w": 1.50, "l": 1.50, "t": None, "mesh": "DB16@0.15",
            "ring": "RB9", "col_b": 0.20, "col_h": 0.20, "col_main": "4-DB16", "tie": "RB6@0.15",
            "stump": 1.00, "at": (0.0, 0.0, 0.0), "piles_shown": True}


# -- the outline ---------------------------------------------------------------------------------------------------
def _hull(pts):
    pts = sorted(set((round(x, 9), round(y, 9)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def _line_x(p, d, q, f):
    """Intersection of p + t·d and q + u·f."""
    den = d[0] * f[1] - d[1] * f[0]
    if abs(den) < 1e-12:
        return None
    t = ((q[0] - p[0]) * f[1] - (q[1] - p[1]) * f[0]) / den
    return (p[0] + t * d[0], p[1] + t * d[1])


def chamfered_hull(points, e: float) -> list:
    """The cap round ``points`` (CCW hull) at ``e`` from each edge, every corner cut square to its bisector at
    ``e`` beyond the pile — CCW outline."""
    h = _hull(points)
    n = len(h)
    lines = []                                         # (point, direction) of each offset edge
    for i in range(n):
        a, b = h[i], h[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        nx, ny = dy / L, -dx / L                       # outward for a CCW hull
        lines.append(((a[0] + nx * e, a[1] + ny * e), (dx / L, dy / L), (nx, ny)))
    out = []
    for i in range(n):
        prev, cur = lines[i - 1], lines[i]
        c = h[i]
        bx, by = prev[2][0] + cur[2][0], prev[2][1] + cur[2][1]
        bl = math.hypot(bx, by)
        bx, by = bx / bl, by / bl                      # the corner's outward bisector
        q = (c[0] + bx * e, c[1] + by * e)             # the chamfer through e beyond the pile
        f = (-by, bx)
        p1 = _line_x(prev[0], prev[1], q, f)
        p2 = _line_x(q, f, cur[0], cur[1])
        out.extend([p1, p2])
    return out


def _rect(w, l_):
    return [(-w / 2, -l_ / 2), (w / 2, -l_ / 2), (w / 2, l_ / 2), (-w / 2, l_ / 2)]


def layout(spec) -> dict:
    """{"outline": CCW [(x, y)] about the column, "piles": [(x, y)], "t", "w", "l", "e", "s", "n"}."""
    n = PILES.get(spec.get("type"), 0)
    b = float(spec.get("pile_b") or 0.22)
    if n == 0:
        w, l_ = float(spec.get("w") or 1.5), float(spec.get("l") or spec.get("w") or 1.5)
        t = float(spec.get("t") or 0.30)
        return {"outline": _rect(w, l_), "piles": [], "t": t, "w": w, "l": l_, "e": 0.0, "s": 0.0, "n": 0}
    cap = B.pile_cap_size(n, b)
    e, s = cap["e"], cap["s"]
    t = float(spec.get("t") or cap["t"])
    if n == 3:                                         # an equilateral triangle, its centroid on the column
        r = s / math.sqrt(3.0)
        piles = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in (90, 210, 330)]
    elif n == 5:                                       # a regular pentagon at the spacing
        r = s / (2 * math.sin(math.pi / 5))
        piles = [(r * math.cos(math.radians(90 + 72 * i)), r * math.sin(math.radians(90 + 72 * i)))
                 for i in range(5)]
    elif n == 6:                                       # a regular hexagon at the spacing
        piles = [(s * math.cos(math.radians(60 * i)), s * math.sin(math.radians(60 * i))) for i in range(6)]
    else:
        f = {"piles": n, "w": cap["w"], "l": cap["l"], "pile_e": e}
        piles = B.pile_points(f, 0.0, 0.0)
    if n in (3, 5, 6):
        outline = chamfered_hull(piles, e)
    else:
        outline = _rect(cap["w"], cap["l"])
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    return {"outline": outline, "piles": piles, "t": t, "w": max(xs) - min(xs), "l": max(ys) - min(ys),
            "e": e, "s": s, "n": n}


def area(poly) -> float:
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                     for i in range(len(poly)))


def perimeter(poly) -> float:
    return sum(math.dist(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def offset(poly, d) -> list:
    """The CCW polygon moved ``d`` inwards (a convex polygon)."""
    n = len(poly)
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        nx, ny = -dy / L, dx / L                       # inward for CCW
        lines.append(((a[0] + nx * d, a[1] + ny * d), (dx / L, dy / L)))
    return [_line_x(lines[i - 1][0], lines[i - 1][1], lines[i][0], lines[i][1]) for i in range(n)]


def chord(poly, y, along_x=True):
    """(lo, hi) of the convex polygon on the line y = const (``along_x``) or x = const; None off it."""
    vals = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        a_, b_ = (a, b) if along_x else ((a[1], a[0]), (b[1], b[0]))
        if (a_[1] - y) * (b_[1] - y) <= 0 and abs(b_[1] - a_[1]) > 1e-12:
            t = (y - a_[1]) / (b_[1] - a_[1])
            vals.append(a_[0] + t * (b_[0] - a_[0]))
    if len(vals) < 2:
        return None
    return min(vals), max(vals)


# -- the bars ------------------------------------------------------------------------------------------------------
def bars(spec) -> dict:
    """Every bar as a polyline [(x, y, z)] about the column foot (z 0 = the cap bottom), by role, with its
    Bar — {"mesh_x", "mesh_y", "ring", "main", "tie"} → (Bar, [polylines]) — and the layout."""
    lay = layout(spec)
    t = lay["t"]
    cv = R.COVER["footing"]
    cvb = 0.075 if lay["n"] else cv                    # over the pile heads (R.mesh_bottom_cover's rule)
    if lay["n"]:
        cvb = R.mesh_bottom_cover({"piles": lay["n"], "pile_b": spec.get("pile_b")})
    mesh = R.parse_bar(spec.get("mesh")) or R.parse_bar("DB16@0.15")
    inner = offset(lay["outline"], cv)
    up = max(t - cv - cvb, 0.05)
    out = {}
    d1 = mesh.d / 1000.0
    for role, along_x, z in (("mesh_x", True, cvb + d1 / 2), ("mesh_y", False, cvb + 1.5 * d1)):
        ys = [p[1] if along_x else p[0] for p in inner]
        lo, hi = min(ys), max(ys)
        k = R.mesh_count(hi - lo, mesh.s, cover=0.0)
        lines = []
        for i in range(k):
            yy = lo + (hi - lo) * (i / (k - 1) if k > 1 else 0.5)
            yy = min(max(yy, lo + 0.005), hi - 0.005)
            c = chord(inner, yy, along_x)
            if c is None or c[1] - c[0] < 0.10:
                continue
            a, b = c
            if along_x:
                lines.append([(a, yy, z + up), (a, yy, z), (b, yy, z), (b, yy, z + up)])
            else:
                lines.append([(yy, a, z + up), (yy, a, z), (yy, b, z), (yy, b, z + up)])
        out[role] = (mesh, lines)
    ring = R.parse_bar(spec.get("ring") or "RB9") or R.parse_bar("RB9")
    rz = cvb + up * 0.6
    rp = offset(lay["outline"], cv - (mesh.d + ring.d) / 2000.0)
    out["ring"] = (ring, [[(x, y, rz) for x, y in rp] + [(rp[0][0], rp[0][1], rz)]])
    main = R.parse_bar(spec.get("col_main") or "4-DB16") or R.parse_bar("4-DB16")
    bc, hc = float(spec.get("col_b") or 0.2), float(spec.get("col_h") or 0.2)
    ccv = R.COVER["stump"]
    top = t + float(spec.get("stump") or 0.0)
    lap = max(R.LAP_D.get(R.DB_GRADE if main.kind == "DB" else "RB", 36) * main.d / 1000.0, 0.30)
    zf = cvb + 2 * d1 + main.d / 2000.0
    n = max(main.n, 4)
    xs_, ys_ = bc / 2 - ccv, hc / 2 - ccv
    corners = [(-xs_, -ys_), (xs_, -ys_), (xs_, ys_), (-xs_, ys_)]
    pts = list(corners)
    extra = n - 4
    for i in range(extra):                             # the rest along the two long faces
        side = i % 2
        j = i // 2 + 1
        m = (extra + 1) // 2 + 1
        x = -xs_ + 2 * xs_ * j / m
        pts.append((x, -ys_ if side == 0 else ys_))
    # the foot of each bar on the mesh (owner 31 Dec «เหล็กยืน … วางเฉียงไปหามุมเสา ความยาวไม่น้อยกว่ามาตรฐาน»): out
    # from the column's centre through the bar — the corner bars along the diagonals to the corners — 12 d and at
    # least 0.30 m (มยผ. 1103-52 ข้อ 5.3.4.1, R.foot_leg), never past the footing's side less its cover
    xs_o = [q[0] for q in lay["outline"]]
    ys_o = [q[1] for q in lay["outline"]]
    mains = []
    for x, y in pts[:n]:
        l_ = math.hypot(x, y) or 1.0
        ux_, uy_ = x / l_, y / l_
        room = min(((max(xs_o) if ux_ > 0 else -min(xs_o)) - cv - abs(x)) / abs(ux_) if abs(ux_) > 1e-9 else 9.9,
                   ((max(ys_o) if uy_ > 0 else -min(ys_o)) - cv - abs(y)) / abs(uy_) if abs(uy_) > 1e-9 else 9.9)
        leg = R.foot_leg(main, max(room, 0.0))
        mains.append([(x + ux_ * leg, y + uy_ * leg, zf), (x, y, zf), (x, y, top + lap)])
    out["main"] = (main, mains)
    tie = R.parse_bar(spec.get("tie") or "RB6@0.15") or R.parse_bar("RB6@0.15")
    tx, ty = bc / 2 - ccv + main.d / 1000.0, hc / 2 - ccv + main.d / 1000.0
    ties = []
    z = zf + 0.10
    while z < top - 0.05 + 1e-9:
        ties.append([(-tx, -ty, z), (tx, -ty, z), (tx, ty, z), (-tx, ty, z), (-tx, -ty, z)])
        z += tie.s or 0.15
    out["tie"] = (tie, ties)
    return {"lay": lay, "bars": out, "top": top, "cvb": cvb}


def _length(line) -> float:
    return sum(math.dist(line[i], line[i + 1]) for i in range(len(line) - 1))


def boq(spec) -> list:
    """[(item, unit, qty)] measured from the built footing."""
    got = bars(spec)
    lay = got["lay"]
    A = area(lay["outline"])
    P = perimeter(lay["outline"])
    t = lay["t"]
    bc, hc = float(spec.get("col_b") or 0.2), float(spec.get("col_h") or 0.2)
    rows = [
        ("งานขุดดินฐานราก (เผื่อทำงานรอบละ 0.30 ม.)", "ลบ.ม.",
         (A + P * 0.30 + math.pi * 0.09) * (t + LEAN + SAND + float(spec.get("stump") or 0.0))),
        (f"ทรายรองพื้นหนา {SAND * 100:g} ซม.", "ลบ.ม.", A * SAND),
        (f"คอนกรีตหยาบรองพื้นหนา {LEAN * 100:g} ซม.", "ลบ.ม.", A * LEAN),
        (f"คอนกรีตฐานราก {TYPE_NAME[spec.get('type', 'p3')]} หนา {t:.2f} ม.", "ลบ.ม.", A * t),
        ("คอนกรีตตอม่อ", "ลบ.ม.", bc * hc * float(spec.get("stump") or 0.0)),
        ("ไม้แบบข้างฐานราก", "ตร.ม.", P * t),
        ("ไม้แบบตอม่อ", "ตร.ม.", 2 * (bc + hc) * float(spec.get("stump") or 0.0)),
    ]
    if lay["n"]:
        rows.append((f"เสาเข็ม {spec.get('pile_b', 0.22):g} ม.", "ต้น", float(lay["n"])))
    by: dict = {}
    for role, (bar, lines) in got["bars"].items():
        key = f"{bar.kind}{bar.d}"
        L = sum(_length(ln) for ln in lines)
        e = by.setdefault(key, [0.0, bar])
        e[0] += L
    for key in sorted(by, key=lambda k: (k[:2], int(k[2:]))):
        L, bar = by[key]
        kg = L * bar.kg_m * (1 + R.WASTE)
        rows.append((f"เหล็กเสริม {key} (ยาวรวม {L:,.2f} ม. · {bar.kg_m:.3f} กก./ม. · เผื่อตัด {R.WASTE:.0%})",
                     "กก.", kg))
    total_kg = sum(q for it, u, q in rows if u == "กก." and it.startswith("เหล็กเสริม"))
    rows.append(("ลวดผูกเหล็ก", "กก.", total_kg / 1000.0 * R.TIE_WIRE_KG_PER_T))
    return rows


TYPE_NAME = {k: t for k, t, _n in TYPES}


# -- the model -----------------------------------------------------------------------------------------------------
def _prism(mesh, poly, z0, z1, x0=0.0, y0=0.0, zb=0.0):
    from PySide6.QtGui import QVector3D
    V = lambda x, y, z: QVector3D(x0 + x, y0 + y, zb + z)  # noqa: E731
    n = len(poly)
    mesh.add_face([V(x, y, z0) for x, y in reversed(poly)])
    mesh.add_face([V(x, y, z1) for x, y in poly])
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        mesh.add_face([V(a[0], a[1], z0), V(b[0], b[1], z0), V(b[0], b[1], z1), V(a[0], a[1], z1)])


def build(spec) -> list:
    """The footing's groups: concrete, piles (heads), and one group of bars per role."""
    from core.mesh import Mesh
    from core.group import Group
    from core import wanic_rebar3d as RB
    got = bars(spec)
    lay = got["lay"]
    x0, y0, zb = (list(spec.get("at") or (0, 0, 0)) + [0, 0, 0])[:3]
    tag = {"type": spec.get("type"), "spec": {k: v for k, v in spec.items() if k != "at"}, "at": [x0, y0, zb]}
    out = []
    m = Mesh()
    _prism(m, lay["outline"], 0.0, lay["t"], x0, y0, zb)
    bc, hc = float(spec.get("col_b") or 0.2), float(spec.get("col_h") or 0.2)
    if float(spec.get("stump") or 0.0) > 0:
        _prism(m, _rect(bc, hc), lay["t"], got["top"], x0, y0, zb)
    g = Group(m, f"{TYPE_NAME[spec.get('type', 'p3')]} (คอนกรีต)")
    g.material = {"color": COLOURS["concrete"], "opacity": RB.CONCRETE_OPACITY}
    g.layer = "ฐานราก"
    g.ext = {EXT_KEY: dict(tag, role="concrete", boq=boq(spec), title=TYPE_NAME[spec.get("type", "p3")])}
    out.append(g)
    if lay["piles"] and spec.get("piles_shown", True):
        pm = Mesh()
        b = float(spec.get("pile_b") or 0.22)
        for px, py in lay["piles"]:
            _prism(pm, [(px - b / 2, py - b / 2), (px + b / 2, py - b / 2), (px + b / 2, py + b / 2),
                        (px - b / 2, py + b / 2)], -1.0, R.pile_embed({"piles": lay["n"]}), x0, y0, zb)
        g = Group(pm, "หัวเสาเข็ม")
        g.material = {"color": COLOURS["pile"]}
        g.layer = "เสาเข็ม"
        g.ext = {EXT_KEY: dict(tag, role="pile")}
        out.append(g)
    names = {"mesh_x": "เหล็กตะแกรงล่าง แนว X", "mesh_y": "เหล็กตะแกรงล่าง แนว Y", "ring": "เหล็กรัดรอบ",
             "main": "เหล็กยืนตอม่อ", "tie": "เหล็กปลอกตอม่อ"}
    col = {"mesh_x": "mesh", "mesh_y": "mesh", "ring": "ring", "main": "main", "tie": "tie"}
    for role, (bar, lines) in got["bars"].items():
        if not lines:
            continue
        mm = Mesh()
        for ln in lines:
            pts = [(x0 + x, y0 + y, zb + z) for x, y, z in ln]
            closed = role in ("ring", "tie")
            RB._poly(mm, pts[:-1] if closed else pts, bar.d, closed=closed)
        g = Group(mm, f"{names[role]} {bar.kind}{bar.d}")
        g.material = {"color": COLOURS[col[role]]}
        g.layer = "เหล็กเสริม"
        g.ext = {EXT_KEY: dict(tag, role=role, bar=f"{bar.kind}{bar.d}", count=len(lines))}
        out.append(g)
    return out


def footings(scene) -> list:
    """[{title, boq, at}] of every footing this tool put in the model (its concrete group)."""
    out = []
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT_KEY)
        if e and e.get("role") == "concrete" and not getattr(g, "hidden", False):
            out.append({"title": e["title"], "boq": e["boq"], "at": e["at"], "group": g})
    return out
