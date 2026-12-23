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


def _poly(mesh, pts, dia_mm, closed=False, radius=None):
    """A bent bar through ``pts``: straight runs joined by round bends of :func:`bend_radius` — never a
    sharp kink. A closed one (a stirrup) bends round every corner."""
    P = [tuple(p) for p in pts]
    if closed:
        P = P + [P[0], P[1]]
    if len(P) < 2:
        return 0
    rc = bend_radius(dia_mm) if radius is None else radius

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
    """A closed stirrup / tie bent from ONE bar round the outside of the main bars (owner, 2 Dec — the
    picture of the usual beam / column stirrup): it starts at ``corner`` with a 135° hook whose tail lies
    in the core along the diagonal, runs round the four sides outside the corner bars, and ends at the
    same corner with the second 135° hook — the two ends lapped there one tie diameter apart (one passes
    over the other), the tails side by side, 6 d long and at least 75 mm (มยผ. 1103-52 / ACI 318 25.3.2).
    ``pts``: the four corner bars' centres. Every bend round (:func:`_poly`)."""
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
    k = corner % 4
    bc = pts[k]                                            # the corner bar the hooks wrap
    u1, u2 = unit(ring[k], ring[(k + 1) % 4]), unit(ring[k], ring[(k - 1) % 4])
    nrm = [u1[1] * u2[2] - u1[2] * u2[1], u1[2] * u2[0] - u1[0] * u2[2], u1[0] * u2[1] - u1[1] * u2[0]]
    Ln = math.sqrt(sum(x * x for x in nrm)) or 1.0
    nrm = [x / Ln for x in nrm]
    dg = [(u1[i] + u2[i]) / math.sqrt(2.0) for i in range(3)]
    tail = max(6 * dia_mm / 1000.0, 0.075)                 # 6 d, at least 75 mm
    lap = dia_mm / 1000.0                                  # the second end one tie over the first

    def at(deg, lift=0.0):                                 # on the circle round the bar, in (u1, u2)
        r_ = math.radians(deg)
        return tuple(bc[i] + off * (math.cos(r_) * u1[i] + math.sin(r_) * u2[i]) + nrm[i] * lift
                     for i in range(3))

    def arc(d0, d1, lift=0.0, step=22.5):
        n_ = max(2, int(math.ceil(abs(d1 - d0) / step)))
        return [at(d0 + (d1 - d0) * j / n_, lift) for j in range(n_ + 1)]
    # first end: the tail in the core, round the outside of the corner bar (135° → 270°), off along side 1
    a1 = arc(135.0, 270.0)
    t1 = tuple(a1[0][i] + dg[i] * tail for i in range(3))
    # last end: down side 4 to the bar, round it (180° → 315°) one tie higher, the tail into the core
    a2 = arc(180.0, 315.0, lap)
    t2 = tuple(a2[-1][i] + dg[i] * tail for i in range(3))
    path = [t1] + a1 + [ring[(k + j) % 4] for j in (1, 2, 3)] + a2 + [t2]
    return _poly(mesh, path, dia_mm, radius=off)           # the other corners wrap their bars too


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


def _col_bars(mesh_m, mesh_t, x, y, z0, z1, b, h, cover, main, tie, foot=None, up=None, crank=None,
              seismic=False):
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
                zt = z1 - 0.08                        # under the roof beams' top bars (both ways)
            if crank:                                     # in by 1.5 bars over the lap, then out 1 : 6
                dd = 1.5 * main.d / 1000.0
                ix = -math.copysign(dd, px) if abs(abs(px) - cx) < 1e-9 else 0.0
                iy = -math.copysign(dd, py) if abs(abs(py) - cy) < 1e-9 else 0.0
                zc = min(zb + crank, zt - 0.1)
                path += [(x + px + ix, y + py + iy, zb), (x + px + ix, y + py + iy, zc),
                         (x + px, y + py, zc + 6 * dd), (x + px, y + py, zt)]
            else:
                path += [(x + px, y + py, zb), (x + px, y + py, zt)]
            if up is not None and up < 0:             # the top: 90° hook inwards along its face (clear of
                if abs(abs(py) - cy) < 1e-9 and abs(px) > 1e-9:          # the beams' bars and end legs)
                    path.append((x + px - math.copysign(-up, px), y + py, zt))
                else:
                    path.append((x + px, y + py - math.copysign(-up, py if abs(py) > 1e-9 else 1.0), zt))
            n += _poly(mesh_m, path, main.d)          # one bar, its bends round
    if tie:
        s = tie.s or 0.15
        z = (foot[0] + 0.10) if foot is not None else z0 + 0.05
        cross = R.column_cross_ties(b, h, cover, main) if main else []
        k_ = 0
        for z in R.column_tie_z(z, z1 - 0.03, s, seismic):
            n += _stirrup(mesh_t, [(x - cx, y - cy, z), (x + cx, y - cy, z), (x + cx, y + cy, z),
                                   (x - cx, y + cy, z)], tie.d, corner=k_ % 4,   # hooks staggered round
                          bar_mm=main.d if main else 12.0)
            k_ += 1
            for (ax, ay), (bx, by) in cross:                 # ปลอกกากบาท through the middle bars
                n += _bar(mesh_t, (x + ax, y + ay, z + 0.005), (x + bx, y + by, z + 0.005), tie.d)
    return n


def rebar_groups(data) -> list:
    """The bars of every footing, stump, column, beam and slab as groups (part «rebar»)."""
    from core.mesh import Mesh
    E = B.elements(data)
    lib = E["lib"]
    out = []
    if not E["n"]:
        return out
    # columns and stumps (ties closer over 50 cm at both ends in the seismic law's area)
    from core import wanic_seismic_detail as SD
    seis_ = SD.applies(data)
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
            # the lap with the bars below (owner, 2 Dec «เหล็กปลอกต้องรัดรอบเหล็กแกน ทุกปลอก»): this storey's
            # bars are cranked in a bar's diameter over the lap (1 : 6), inside the bars coming up from below,
            # every bar inside every tie
            below = role == "column"
            foot = None
            f = feet.get((round(c["x"], 3), round(c["y"], 3))) if role == "stump" else None
            if f is not None and main:
                fb = R.parse_bar((lib.get(f["mark"]) or {}).get("bars"))
                zf = float(f["z0"]) + R.mesh_bottom_cover(lib.get(f["mark"]) or {}) + 2 * ((fb.d if fb else 12) / 1000.0)
                fw = float((lib.get(f["mark"]) or {}).get("w", 1.0))
                room = fw / 2 - R.COVER["footing"] - b / 2 + cv
                foot = (zf, R.foot_leg(main, room))                  # 90° leg ≥ 12 d, ≥ 0.30 m (มยผ. 1103-52)
            up = None
            if main:
                above = (role == "stump" and (round(c["x"], 3), round(c["y"], 3), 0) in cols_at) or \
                    (role == "column" and (round(c["x"], 3), round(c["y"], 3), int(c["floor"]) + 1) in cols_at)
                up = R.lap_length(main) if above else -max(12 * main.d / 1000.0, 0.15)
            n += _col_bars(mm, mt, c["x"], c["y"], float(c["z0"]), float(c["z1"]), b, h, cv,
                           main, R.parse_bar(sp.get("tie")), foot, up,
                           crank=R.lap_length(main) if (below and main) else None, seismic=seis_)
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
    _cm = R.parse_bar((lib.get("C1") or {}).get("main"))
    col_d = _cm.d if _cm else 12
    _ct = R.parse_bar((lib.get("C1") or {}).get("tie"))
    col_cv = R.cover_of(lib.get("C1") or {}, "column") + ((_ct.d if _ct else 6) + col_d / 2) / 1000.0
    _ps = lib.get("PC1") or {}
    _pm, _pt = R.parse_bar(_ps.get("main")), R.parse_bar(_ps.get("tie"))
    stump_cx = float(_ps.get("b", 0.2)) / 2 - R.cover_of(_ps, "stump") - \
        ((_pt.d if _pt else 6) + (_pm.d if _pm else 12) / 2) / 1000.0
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
        # no two bars in one place (owner, 2 Dec «เหล็ก RB DB จะไม่ขี่กันหรือกินเนื้อเหล็ก»): the beams one way
        # keep their bars a bar's diameter inside the other way's where they cross; every beam's bars pass
        # inside the column's bars (a column bar in from the side) and end inside its cage
        y_way = abs(ux) < 0.5
        dz_ = mb_ / 1000.0 if y_way else 0.0
        # the cage the beam passes through: the column's (or the stump's, the smaller) bars from its middle
        cx_col = min(col_half - col_cv, stump_cx if e.get("ground") else 9.0)
        clr = (col_d + mb_) / 2000.0 + 0.0005             # bar to bar, touching
        # y-way bars just inside the cage's corner bars; x-way bars and their end legs one bar further in
        pos = cx_col - clr if y_way else cx_col - 2 * clr
        lat = max(cv, b / 2 - pos)
        # the slab's top bars (two layers) lie over the beam's stirrups
        cv_top = max(cv, R.COVER["slab_ext" if e.get("ground") else "slab"] + 0.019 + ((st_.d if st_ else 6) + mb_ / 2) / 1000.0)
        zt = float(e["z"]) - cv_top - dz_
        zb = float(e["z"]) - h + cv + dz_
        out0, out1 = not goes_on(e, e["p0"]), not goes_on(e, e["p1"])
        ext = cx_col - 2 * clr - (mb_ / 1000.0 if y_way else 0.0)
        for text, z, top in ((sp.get("top"), zt, True), (sp.get("bot"), zb, False)):
            bar = R.parse_bar(text)
            if not bar or not bar.n:
                continue
            leg = R.beam_end_leg(bar, h, top) * (-1 if top else 1)
            for i in range(bar.n):
                off = -b / 2 + lat + (b - 2 * lat) * (i / (bar.n - 1) if bar.n > 1 else 0.5)
                a_ = (x0 + nx * off - (ux * ext if out0 else 0), y0 + ny * off - (uy * ext if out0 else 0), z)
                b_ = (x1 + nx * off + (ux * ext if out1 else 0), y1 + ny * off + (uy * ext if out1 else 0), z)
                path = ([(a_[0], a_[1], z + leg)] if out0 else []) + [a_, b_] + \
                    ([(b_[0], b_[1], z + leg)] if out1 else [])
                n += _poly(mm, path, bar.d)
        web = R.parse_bar(sp.get("web"))                  # เหล็กข้างรับแรงบิด: half on each side face, evenly up
        if web and web.n >= 2:
            k_ = web.n // 2
            for j in range(1, k_ + 1):
                z = zb + (zt - zb) * j / (k_ + 1)
                for off in (-b / 2 + lat, b / 2 - lat):
                    a_ = (x0 + nx * off - (ux * ext if out0 else 0), y0 + ny * off - (uy * ext if out0 else 0), z)
                    b_ = (x1 + nx * off + (ux * ext if out1 else 0), y1 + ny * off + (uy * ext if out1 else 0), z)
                    n += _poly(mm, [a_, b_], web.d)
        st = R.parse_bar(sp.get("stir"))
        if st:
            zone, s_end = R.end_stirrups(sp)
            s_mid = st.s or 0.15
            zone = min(zone, L / 3)
            t = col_half + 0.05                                # from the column's face, not in the joint
            t_end = L - (0.03 if e.get("cant") else col_half + 0.03)
            while t < t_end:
                px, py = x0 + ux * t, y0 + uy * t
                hw = b / 2 - lat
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
        cvb = R.mesh_bottom_cover(sp)                 # on the pile heads under a single pile
        z = float(f["z0"]) + cvb
        x, y = float(f["x"]), float(f["y"])
        nx_ = R.mesh_count(w, bar.s)
        ny_ = R.mesh_count(l_, bar.s)
        t_ = float(sp.get("t", 0.3))
        up = max(t_ - cv - cvb, 0.05)               # the mesh bars turn up at the sides (standard detail)
        for i in range(nx_):
            px = x - w / 2 + cv + (w - 2 * cv) * (i / (nx_ - 1) if nx_ > 1 else 0.5)
            ya, yb = y - l_ / 2 + cv, y + l_ / 2 - cv
            n += _poly(mm, [(px, ya, z + up), (px, ya, z), (px, yb, z), (px, yb, z + up)], bar.d)
        z2 = z + bar.d / 1000.0
        dd_ = bar.d / 1000.0 + bend_radius(bar.d)   # the other way's bars inside the first way's bends
        for j in range(ny_):
            py = y - l_ / 2 + cv + dd_ + (l_ - 2 * cv - 2 * dd_) * (j / (ny_ - 1) if ny_ > 1 else 0.5)
            xa, xb = x - w / 2 + cv + dd_, x + w / 2 - cv - dd_
            n += _poly(mm, [(xa, py, z2 + up), (xa, py, z2), (xb, py, z2), (xb, py, z2 + up)], bar.d)
        # เหล็กรัดรอบ (as S-09): a ring round the turned-up ends, half way up
        rc = cv - (bar.d + 9) / 2000.0 - 0.001           # hugging the turned-up legs, outside them
        zr = z + up * 0.6
        n += _poly(mm, [(x - w / 2 + rc, y - l_ / 2 + rc, zr), (x + w / 2 - rc, y - l_ / 2 + rc, zr),
                        (x + w / 2 - rc, y + l_ / 2 - rc, zr), (x - w / 2 + rc, y + l_ / 2 - rc, zr)], 9,
                   closed=True, radius=(bar.d + 9) / 2000.0)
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
        z = float(sl.get("z", 0.0)) - t + R.slab_cover(sp, sl.get("room")) + bar.d / 2000.0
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
        bw_half = float((lib.get("B1") or {}).get("b", 0.2)) / 2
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
                # the edge bars just clear of the beams' stirrups (not inside the beam)
                xd = min(max(x, x0 + bw_half + 0.02), x1 - bw_half - 0.02)
                n += _bar(mm, (xd, y0 + c, z), (xd, y1 - c, z), bar.d)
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
                yd = min(max(y, y0 + bw_half + 0.02), y1 - bw_half - 0.02)
                n += _bar(mm, (x0 + c, yd, z + bar.d / 1000.0), (x1 - c, yd, z + bar.d / 1000.0), bar.d)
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
        zt = float(sl.get("z", 0.0)) - R.slab_cover(sp, sl.get("room")) - bar.d / 2000.0
        if abs(nrm[0]) > 0.5:                    # the bars running along x lie under the ones along y
            zt -= bar.d / 1000.0
        L_ = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L_, (b[1] - a[1]) / L_
        step = 2 if R.bentup_on(E) else 1        # คอม้า: the cranked bars between these
        # the two slabs over one beam: their bars interleave (half a spacing apart), never on one line
        S_ = bar.s * step
        shift = S_ / 2 if (nrm[0] + nrm[1]) < 0 else 0.0
        along = a[0] * ux + a[1] * uy
        lo_t = col_half + 0.025                  # clear of the columns at the corners
        t0 = lo_t + ((shift - along - lo_t) % S_)
        for i in range(cnt):
            t = t0 + i * S_
            if t > L_ - lo_t + 1e-6:
                t -= cnt * S_ if t - cnt * S_ >= lo_t else 0.0
                if t > L_ - 0.02:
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
CONCRETE_KINDS = ("footing", "stump", "column", "beam", "slab", "stair", "porch_step", "grass")
