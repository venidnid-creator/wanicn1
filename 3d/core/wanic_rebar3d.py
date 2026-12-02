# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เหล็กเสริมในโมเดล 3 มิติ — the owner (27 พ.ย. 69): «เพิ่มปุ่มแสดงเหล็กเสริมในอาคาร ให้วัสดุที่มีเหล็กเสริม
อยู่ด้านในคอนกรีตลดความเข้มของแสงลงให้เห็นเหล็กเสริม ใส่เหล็กเสริมตามโครงสร้างวิศวกรรม เช่น เสา ฐานราก คาน».

The bars come from the same marks the calc book, the S sheets, the BOQ and the cutting list use
(``wanic_rc``): the covers ``R.cover_of``, the main bars and ties of columns and stumps, the top and
bottom bars and the stirrups of beams (2h zones at ``R.end_stirrups``, counts by ``R.stirrup_count``),
the footing mesh (``R.mesh_count``) and the slab bars both ways. Each bar is a square prism of its
diameter; one group per member, tagged part «rebar» (built and removed by the button, never billed —
the BOQ counts the bars from the marks)."""
from __future__ import annotations

import math

from PySide6.QtGui import QVector3D

from core import wanic_building as B
from core import wanic_rc as R

PART = "rebar"
#: bar colours: main bars rust red, ties/stirrups dark orange, meshes brown
COLORS = {"main": (0.72, 0.16, 0.12), "tie": (0.90, 0.45, 0.10), "mesh": (0.55, 0.30, 0.15)}
#: the concrete's opacity while the bars show
CONCRETE_OPACITY = 0.22


def _frame(a, b):
    d = QVector3D(b[0] - a[0], b[1] - a[1], b[2] - a[2])
    L = d.length()
    if L < 1e-6:
        return None
    d /= L
    up = QVector3D(0, 0, 1) if abs(d.z()) < 0.9 else QVector3D(1, 0, 0)
    u = QVector3D.crossProduct(d, up).normalized()
    v = QVector3D.crossProduct(d, u).normalized()
    return u, v


#: the bar's round section drawn with this many sides (owner, 2 Dec «เหล็กเสริมทุกชนิดต้องโค้งมน สวยงาม ไม่หัก»)
SIDES = 8


def _bar(mesh, a, b, dia_mm):
    """A round bar (an 8-sided prism) of the bar's diameter from a to b."""
    fr = _frame(a, b)
    if fr is None:
        return 0
    u, v = fr
    r = max(dia_mm, 6) / 2000.0
    A, Bp = QVector3D(*a), QVector3D(*b)
    ring = [(math.cos(2 * math.pi * (k + 0.5) / SIDES), math.sin(2 * math.pi * (k + 0.5) / SIDES))
            for k in range(SIDES)]
    ca = [A + u * (cx * r) + v * (cy * r) for cx, cy in ring]
    cb = [Bp + u * (cx * r) + v * (cy * r) for cx, cy in ring]
    mesh.add_face(list(reversed(ca)))
    mesh.add_face(cb)
    for i in range(SIDES):
        j = (i + 1) % SIDES
        mesh.add_face([ca[i], ca[j], cb[j], cb[i]])
    return 1


def bend_radius(dia_mm: float) -> float:
    """The bend's centre-line radius (m): the pin 4 d for bars up to 16 mm, 6 d above (มยผ. 1103 / ACI 318
    ตาราง 25.3.1 — stirrups and ties 4 d), plus half the bar."""
    pin = (4.0 if dia_mm <= 16 else 6.0) * dia_mm
    return (pin / 2 + dia_mm / 2) / 1000.0


def _poly(mesh, pts, dia_mm, closed=False):
    """A bent bar through ``pts``: straight runs joined by round bends of :func:`bend_radius` — never a
    sharp kink. A closed one (a stirrup) bends round every corner."""
    P = [tuple(p) for p in pts]
    if closed:
        P = P + [P[0], P[1]]
    if len(P) < 2:
        return 0
    rc = bend_radius(dia_mm)

    def sub(p, q):
        return [p[i] - q[i] for i in range(3)]

    def norm(v):
        L = math.sqrt(sum(x * x for x in v))
        return ([x / L for x in v], L) if L > 1e-9 else ([0.0, 0.0, 0.0], 0.0)
    out_pts = [P[0]] if not closed else []
    arcs = []
    for k in range(1, len(P) - 1):
        a, c, b = P[k - 1], P[k], P[k + 1]
        u1, L1 = norm(sub(a, c))
        u2, L2 = norm(sub(b, c))
        if L1 < 1e-6 or L2 < 1e-6:
            continue
        cos_t = max(-1.0, min(1.0, sum(u1[i] * u2[i] for i in range(3))))
        th = math.acos(cos_t)                               # the angle between the two legs
        if th > math.pi - 1e-3:                             # straight on: no bend
            arcs.append([c])
            continue
        t = min(rc / math.tan(th / 2), 0.45 * L1, 0.45 * L2)
        r_ = t * math.tan(th / 2)
        p1 = [c[i] + u1[i] * t for i in range(3)]
        p2 = [c[i] + u2[i] * t for i in range(3)]
        bis, _l = norm([u1[i] + u2[i] for i in range(3)])
        ctr = [c[i] + bis[i] * (r_ / math.sin(th / 2)) for i in range(3)]
        sweep = math.pi - th
        nseg = max(2, int(math.ceil(sweep / (math.pi / 8))))
        e1, _l = norm(sub(p1, ctr))
        e2, _l = norm(sub(p2, ctr))
        arc = []
        for j in range(nseg + 1):                           # slerp between the two radii
            f = j / nseg
            w1 = math.sin((1 - f) * sweep) / math.sin(sweep)
            w2 = math.sin(f * sweep) / math.sin(sweep)
            arc.append(tuple(ctr[i] + (e1[i] * w1 + e2[i] * w2) * r_ for i in range(3)))
        arcs.append(arc)
    for arc in arcs:
        out_pts += arc
    if not closed:
        out_pts.append(P[-1])
    else:
        out_pts.append(out_pts[0])
    n = 0
    for p, q in zip(out_pts, out_pts[1:]):
        n += _bar(mesh, p, q, dia_mm)
    return min(n, 1)


def _ring(mesh, pts, dia_mm):
    """A closed tie / stirrup through the corner points, its corners bent round."""
    return _poly(mesh, pts, dia_mm, closed=True)


def _stirrup(mesh, pts, dia_mm, corner=3, bar_mm=12.0):
    """A closed stirrup / tie round the main bars, with its two 135° seismic hooks at ``corner`` (owner,
    2 Dec «เหล็กปลอกทุกชนิด ต้องรัดอยู่ด้านนอกเหล็กยืน และงอ 135 องศาตามมาตรฐาน»).

    ``pts`` are the four corner bars' centres: the tie runs round the OUTSIDE of them — its centre line a
    bar radius plus a tie radius out from them — and at the hook corner both ends wrap the corner bar and
    run into the core along the diagonal (135° from the legs), 6 d long and at least 75 mm (มยผ. 1103-52 /
    ACI 318 ข้อ 25.3.2), the two tails side by side."""
    def unit(p, q):
        v = [q[i] - p[i] for i in range(3)]
        L = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / L for x in v]
    off = (bar_mm + dia_mm) / 2000.0                     # bar radius + tie radius
    ring = []
    for k in range(4):
        c = pts[k]
        u1, u2 = unit(c, pts[(k + 1) % 4]), unit(c, pts[(k - 1) % 4])
        ring.append(tuple(c[i] - (u1[i] + u2[i]) * off for i in range(3)))
    n = _ring(mesh, ring, dia_mm)
    k = corner % 4
    c = pts[k]                                           # the corner bar the hooks wrap
    u1, u2 = unit(c, pts[(k + 1) % 4]), unit(c, pts[(k - 1) % 4])
    dg = [u1[i] + u2[i] for i in range(3)]
    Ld = math.sqrt(sum(x * x for x in dg)) or 1.0
    dg = [x / Ld for x in dg]
    side = [u1[i] - u2[i] for i in range(3)]
    Ls = math.sqrt(sum(x * x for x in side)) or 1.0
    side = [x / Ls for x in side]
    tail = max(6 * dia_mm / 1000.0, 0.075)
    rb, rt = bar_mm / 2000.0, dia_mm / 2000.0
    for sg in (1, -1):
        # from the leg, round the bar (the bend) and on along the diagonal into the core
        leg_end = tuple(c[i] - (u1[i] + u2[i]) * off + (u1 if sg > 0 else u2)[i] * (rb + rt) * 2.2
                        for i in range(3))
        start = tuple(c[i] + dg[i] * (rb + rt) + side[i] * sg * rt for i in range(3))
        n += _poly(mesh, [leg_end, start, tuple(start[i] + dg[i] * tail for i in range(3))], dia_mm)
    return n


def _group(mesh, kind, mark, label, color):
    from core.group import Group
    for e in getattr(mesh, "edges", []) or []:
        try:
            e.soft = True                          # no black outline over every bar: its colour shows
        except AttributeError:
            pass
    g = Group(mesh, name=label)
    g.material = {"color": color}
    return B._tag(g, PART, kind, mark, [("ชนิด", label)], key=label)


def _col_bars(mesh_m, mesh_t, x, y, z0, z1, b, h, cover, main, tie, foot=None, up=None):
    """Main bars round the section, ties along the height. ``foot`` = (z of the footing mesh,
    hook length): the stump's bars run down into the footing onto its mesh and turn 90° outwards
    there (the standard footing detail — owner, 27 Nov), with ties inside the footing too.
    ``up``: the bars go on into the column above by the lap length (a float, m), or — at the top
    of the building (``-hook``) — stop under the roof beam's top bars and turn 90° inwards: the bars
    of every storey join (owner, 27 Nov: «เหล็กยืนต้องเชื่อมต่อกันทุกชุด»)."""
    n = 0
    cx, cy = b / 2 - cover, h / 2 - cover
    if main and main.n:
        per = R.column_bar_points(b, h, cover, main.n)      # corners first, then the faces evenly
        for px, py in per:
            l_ = math.hypot(px, py) or 1.0
            path = []
            if foot is not None:                      # down onto the footing mesh, 90° outwards
                zf, hook = foot
                zb = zf + main.d / 1000.0
                path.append((x + px + px / l_ * hook, y + py + py / l_ * hook, zb))
            else:
                zb = z0
            zt = z1 - 0.02
            if up is not None and up > 0:
                zt = z1 + up                          # lapped into the column above
            elif up is not None and up < 0:
                zt = z1 - 0.05                        # under the roof beam's top bars
            path += [(x + px, y + py, zb), (x + px, y + py, zt)]
            if up is not None and up < 0:             # the top: 90° hook inwards into the beam
                path.append((x + px - px / l_ * (-up), y + py - py / l_ * (-up), zt))
            n += _poly(mesh_m, path, main.d)          # one bar, its bends round
    if tie:
        s = tie.s or 0.15
        z = (foot[0] + 0.10) if foot is not None else z0 + 0.05
        cross = R.column_cross_ties(b, h, cover, main) if main else []
        k_ = 0
        while z < z1 - 0.03:
            n += _stirrup(mesh_t, [(x - cx, y - cy, z), (x + cx, y - cy, z), (x + cx, y + cy, z),
                                   (x - cx, y + cy, z)], tie.d, corner=k_ % 4,   # hooks staggered round
                          bar_mm=main.d if main else 12.0)
            k_ += 1
            for (ax, ay), (bx, by) in cross:                 # ปลอกกากบาท through the middle bars
                n += _bar(mesh_t, (x + ax, y + ay, z + 0.005), (x + bx, y + by, z + 0.005), tie.d)
            z += s
    return n


def rebar_groups(data) -> list:
    """The bars of every footing, stump, column, beam and slab as groups (part «rebar»)."""
    from core.mesh import Mesh
    E = B.elements(data)
    lib = E["lib"]
    out = []
    if not E["n"]:
        return out
    # columns and stumps
    for role, items in (("column", E["columns"]), ("stump", E["stumps"])):
        mm, mt = Mesh(), Mesh()
        n = 0
        feet = {(round(f["x"], 3), round(f["y"], 3)): f for f in E["footings"]}
        cols_at = {(round(c["x"], 3), round(c["y"], 3), int(c["floor"])) for c in E["columns"]}
        for c in items:
            sp = lib.get(c["mark"]) or {}
            b, h = float(sp.get("b", 0.2)), float(sp.get("h", sp.get("b", 0.2)))
            main = R.parse_bar(sp.get("main"))
            tie_ = R.parse_bar(sp.get("tie"))
            # the bars' centres in from the face by the cover, the tie and half the bar: the tie outside them
            cv = R.cover_of(sp, "column" if role == "column" else "stump") + \
                ((tie_.d if tie_ else 6) + (main.d if main else 12) / 2) / 1000.0
            foot = None
            f = feet.get((round(c["x"], 3), round(c["y"], 3))) if role == "stump" else None
            if f is not None and main:
                fb = R.parse_bar((lib.get(f["mark"]) or {}).get("bars"))
                zf = float(f["z0"]) + R.COVER["footing"] + 2 * ((fb.d if fb else 12) / 1000.0)
                fw = float((lib.get(f["mark"]) or {}).get("w", 1.0))
                room = fw / 2 - R.COVER["footing"] - b / 2 + cv
                foot = (zf, R.foot_leg(main, room))                  # 90° leg ≥ 12 d, ≥ 0.30 m (มยผ. 1103-52)
            up = None
            if main:
                above = (role == "stump" and (round(c["x"], 3), round(c["y"], 3), 0) in cols_at) or \
                    (role == "column" and (round(c["x"], 3), round(c["y"], 3), int(c["floor"]) + 1) in cols_at)
                up = R.lap_length(main) if above else -max(12 * main.d / 1000.0, 0.15)
            n += _col_bars(mm, mt, c["x"], c["y"], float(c["z0"]), float(c["z1"]), b, h, cv,
                           main, R.parse_bar(sp.get("tie")), foot, up)
        if n:
            th = "เสา" if role == "column" else "ตอม่อ"
            out.append(_group(mm, role + "_main", th, f"เหล็กยืน{th}", COLORS["main"]))
            out.append(_group(mt, role + "_tie", th, f"เหล็กปลอก{th}", COLORS["tie"]))
    # beams: top and bottom bars the whole span, stirrups 2h at each end closer; at an outer end
    # (no beam going on in line) the bars run to the column's far side and turn: the top bars down
    # to the bottom bars, the bottom bars up 12 d (owner, 1 Dec «ปลายคานต้องลงมาอีก»)
    mm, mt = Mesh(), Mesh()
    n = 0
    ends: dict = {}
    for e in E["beams"]:
        for p_ in (e["p0"], e["p1"]):
            ends.setdefault((round(p_[0], 3), round(p_[1], 3), round(float(e["z"]), 3)), []).append(e)

    def goes_on(e, p_):
        horiz = abs(e["p0"][1] - e["p1"][1]) < 1e-6
        for o in ends.get((round(p_[0], 3), round(p_[1], 3), round(float(e["z"]), 3)), []):
            if o is not e and (abs(o["p0"][1] - o["p1"][1]) < 1e-6) == horiz:
                return True
        return False
    col_half = float((lib.get("C1") or {}).get("b", 0.2)) / 2
    for e in E["beams"]:
        sp = lib.get(e["mark"]) or {}
        b, h = float(sp.get("b", 0.2)), float(sp.get("h", 0.4))
        st_ = R.parse_bar(sp.get("stir"))
        mb_ = max((b_.d for b_ in (R.parse_bar(sp.get("top")), R.parse_bar(sp.get("bot"))) if b_), default=12)
        cv = R.cover_of(sp, "beam") + ((st_.d if st_ else 6) + mb_ / 2) / 1000.0   # bars inside the stirrup
        (x0, y0), (x1, y1) = e["p0"], e["p1"]
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 0.1:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        zt = float(e["z"]) - cv
        zb = float(e["z"]) - h + cv
        out0, out1 = not goes_on(e, e["p0"]), not goes_on(e, e["p1"])
        ext = col_half - cv
        for text, z, top in ((sp.get("top"), zt, True), (sp.get("bot"), zb, False)):
            bar = R.parse_bar(text)
            if not bar or not bar.n:
                continue
            leg = R.beam_end_leg(bar, h, top) * (-1 if top else 1)
            for i in range(bar.n):
                off = -b / 2 + cv + (b - 2 * cv) * (i / (bar.n - 1) if bar.n > 1 else 0.5)
                a_ = (x0 + nx * off - (ux * ext if out0 else 0), y0 + ny * off - (uy * ext if out0 else 0), z)
                b_ = (x1 + nx * off + (ux * ext if out1 else 0), y1 + ny * off + (uy * ext if out1 else 0), z)
                path = ([(a_[0], a_[1], z + leg)] if out0 else []) + [a_, b_] + \
                    ([(b_[0], b_[1], z + leg)] if out1 else [])
                n += _poly(mm, path, bar.d)
        st = R.parse_bar(sp.get("stir"))
        if st:
            zone, s_end = R.end_stirrups(sp)
            s_mid = st.s or 0.15
            zone = min(zone, L / 3)
            t = 0.05
            while t < L - 0.03:
                px, py = x0 + ux * t, y0 + uy * t
                hw = b / 2 - cv
                n += _stirrup(mt, [(px - nx * hw, py - ny * hw, zb), (px + nx * hw, py + ny * hw, zb),
                                (px + nx * hw, py + ny * hw, zt), (px - nx * hw, py - ny * hw, zt)], st.d,
                              bar_mm=max((b_.d for b_ in (R.parse_bar(sp.get("top")), R.parse_bar(sp.get("bot")))
                                          if b_), default=12.0))
                t += s_end if (t < zone or t > L - zone) else s_mid
    # บันได (owner, 2 Dec): the stairs' bars as designed (ST.bar_pieces) — and the porch steps'
    from core import wanic_stair as ST_
    from core import wanic_porch as PO_
    ms_ = Mesh()
    ns_ = 0
    for pc in ST_.bar_pieces(data) + PO_.bar_pieces(data):
        for path in pc["paths"]:
            ns_ += _poly(ms_, path, pc["bar"].d)
    if ns_:
        out.append(_group(ms_, "stair_bars", "บันได", "เหล็กเสริมบันได", COLORS["main"]))
    # คานอิสระ / คานยื่น (owner, 1 Dec): the same bars as a normal beam's (FR.beam_bar_pieces)
    from core import wanic_free as FR
    for pc in FR.beam_bar_pieces(data):
        for path in pc["paths"]:
            n += _poly(mm, path, pc["bar"].d)
        for ring in pc["rings"]:
            n += _stirrup(mt, ring, pc["bar"].d)
    if n:
        out.append(_group(mm, "beam_main", "คาน", "เหล็กบน-ล่างคาน", COLORS["main"]))
        out.append(_group(mt, "beam_stir", "คาน", "เหล็กปลอกคาน", COLORS["tie"]))
    # footings: the mesh both ways, at the cover above the bottom
    mm = Mesh()
    n = 0
    for f in E["footings"]:
        sp = lib.get(f["mark"]) or {}
        w, l_ = float(sp.get("w", 1.0)), float(sp.get("l", sp.get("w", 1.0)))
        bar = R.parse_bar(sp.get("bars"))
        if not bar or not bar.s:
            continue
        cv = R.COVER["footing"]
        z = float(f["z0"]) + cv
        x, y = float(f["x"]), float(f["y"])
        nx_ = R.mesh_count(w, bar.s)
        ny_ = R.mesh_count(l_, bar.s)
        t_ = float(sp.get("t", 0.3))
        up = max(t_ - 2 * cv, 0.05)                 # the mesh bars turn up at the sides (standard detail)
        for i in range(nx_):
            px = x - w / 2 + cv + (w - 2 * cv) * (i / (nx_ - 1) if nx_ > 1 else 0.5)
            ya, yb = y - l_ / 2 + cv, y + l_ / 2 - cv
            n += _poly(mm, [(px, ya, z + up), (px, ya, z), (px, yb, z), (px, yb, z + up)], bar.d)
        z2 = z + bar.d / 1000.0
        for j in range(ny_):
            py = y - l_ / 2 + cv + (l_ - 2 * cv) * (j / (ny_ - 1) if ny_ > 1 else 0.5)
            xa, xb = x - w / 2 + cv, x + w / 2 - cv
            n += _poly(mm, [(xa, py, z2 + up), (xa, py, z2), (xb, py, z2), (xb, py, z2 + up)], bar.d)
        # เหล็กรัดรอบ (as S-09): a ring round the turned-up ends, half way up
        rc = cv - 0.012
        zr = z + up * 0.6
        n += _ring(mm, [(x - w / 2 + rc, y - l_ / 2 + rc, zr), (x + w / 2 - rc, y - l_ / 2 + rc, zr),
                        (x + w / 2 - rc, y + l_ / 2 - rc, zr), (x - w / 2 + rc, y + l_ / 2 - rc, zr)], 9)
    if n:
        out.append(_group(mm, "footing_mesh", "ฐานราก", "เหล็กตะแกรงฐานราก", COLORS["mesh"]))
    # slabs: both ways at the cover above the soffit
    mm = Mesh()
    n = 0
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"]) or {}
        bar = R.parse_bar(sp.get("bars"))
        if not bar or not bar.s:
            continue
        rm = sl["room"]
        t = float(sp.get("t", 0.10))
        z = float(sl.get("z", 0.0)) - t + R.COVER["slab"] + bar.d / 2000.0
        if B.is_precast(sp):
            # พื้นสำเร็จรูป: the topping's mesh half way up it, and the dowels (หนวดกุ้ง) from the beams
            z = float(sl.get("z", 0.0)) - float(sp.get("topping") or 0.05) / 2
            dw = R.parse_bar(sp.get("dowel"))
            if dw and dw.s:
                x0_, y0_ = float(rm["x"]), float(rm["y"])
                x1_, y1_ = x0_ + float(rm["w"]), y0_ + float(rm["d"])
                Ld = float(sp.get("dowel_L") or 1.50)
                edges_ = (((x0_, y0_), (x1_, y0_), (0, 1)), ((x1_, y0_), (x1_, y1_), (-1, 0)),
                          ((x1_, y1_), (x0_, y1_), (0, -1)), ((x0_, y1_), (x0_, y0_), (1, 0)))
                for (ax, ay), (bx_, by_), (nx_, ny_) in edges_:
                    L_ = math.dist((ax, ay), (bx_, by_))
                    k_ = 0
                    tt = 0.05
                    while tt <= L_ - 0.05 + 1e-6 and k_ < 200:
                        px = ax + (bx_ - ax) / L_ * tt
                        py = ay + (by_ - ay) / L_ * tt
                        n += _bar(mm, (px, py, z + 0.01), (px + nx_ * min(Ld, 1.2), py + ny_ * min(Ld, 1.2), z + 0.01), dw.d)
                        tt += dw.s
                        k_ += 1
        x0, y0 = float(rm["x"]), float(rm["y"])
        x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
        c = 0.05
        k = 0
        bent = {bb["axis"]: bb for bb in R.slab_bent_bars(E) if bb["sl"] is sl}
        zs = float(sl.get("z", 0.0)) - t                         # the soffit
        x = x0 + c
        i_ = 0
        while x <= x1 - c + 1e-6 and k < 400:
            if "y" in bent and i_ % 2 == 1 and (i_ // 2) < bent["y"]["nb"]:   # คอม้า, every other bar
                pts = [(x, y0 + u, zs + zz) for u, zz in bent["y"]["shape"]]
                n += _poly(mm, pts, bar.d)
            else:
                n += _bar(mm, (x, y0 + c, z), (x, y1 - c, z), bar.d)
            x += bar.s
            k += 1
            i_ += 1
        y = y0 + c
        i_ = 0
        while y <= y1 - c + 1e-6 and k < 800:
            if "x" in bent and i_ % 2 == 1 and (i_ // 2) < bent["x"]["nb"]:
                pts = [(x0 + u, y, zs + zz + bar.d / 1000.0) for u, zz in bent["x"]["shape"]]
                n += _poly(mm, pts, bar.d)
            else:
                n += _bar(mm, (x0 + c, y, z + bar.d / 1000.0), (x1 - c, y, z + bar.d / 1000.0), bar.d)
            y += bar.s
            k += 1
            i_ += 1
    # the top bars over the beams (R.slab_top_pieces): Ln/3 into the slab at an inner edge, Ln/4 with
    # a 90° hook down into the beam at an outer edge — the same pieces the take-off counts
    mt_ = Mesh()
    nt = 0
    bw_ = float((lib.get("B1") or {}).get("b", 0.2))
    for sl, (a, b), nrm, Lin, hooked, bar, cnt in R.slab_top_pieces(E):
        sp = lib.get(sl["mark"]) or {}
        zt = float(sl.get("z", 0.0)) - R.COVER["slab"] - bar.d / 2000.0
        L_ = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L_, (b[1] - a[1]) / L_
        step = 2 if R.bentup_on(E) else 1        # คอม้า: the cranked bars between these
        for i in range(cnt):
            t = 0.05 + i * bar.s * step
            if t > L_ - 0.05 + 1e-6:
                break
            px, py = a[0] + ux * t, a[1] + uy * t
            q0 = (px - nrm[0] * bw_ / 2, py - nrm[1] * bw_ / 2, zt)
            q1 = (px + nrm[0] * Lin, py + nrm[1] * Lin, zt)
            nt += _poly(mt_, ([(q0[0], q0[1], zt - R.hook_90(bar))] if hooked else []) + [q0, q1], bar.d)
    if n:
        out.append(_group(mm, "slab_mesh", "พื้น", "เหล็กเสริมพื้น", COLORS["mesh"]))
    if nt:
        out.append(_group(mt_, "slab_top", "พื้น", "เหล็กบนพื้นเหนือคาน (Ln/3 ใน · Ln/4 ริมนอก)", COLORS["tie"]))
    # the same lift as the built members (B.build: the ground at z = 0 in the model)
    B.lift_groups(out, B.floor_lift(B.settings_of(data)))
    return out


#: the built concrete kinds that hold bars (made see-through while the bars show)
CONCRETE_KINDS = ("footing", "stump", "column", "beam", "slab", "stair", "porch_step")
