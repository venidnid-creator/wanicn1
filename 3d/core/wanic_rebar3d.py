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


def _bar(mesh, a, b, dia_mm):
    """A square prism of side ≈ the bar's diameter from a to b."""
    fr = _frame(a, b)
    if fr is None:
        return 0
    u, v = fr
    r = max(dia_mm, 6) / 2000.0
    A, Bp = QVector3D(*a), QVector3D(*b)
    ca = [A + u * (sx * r) + v * (sy * r) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    cb = [Bp + u * (sx * r) + v * (sy * r) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    mesh.add_face(list(reversed(ca)))
    mesh.add_face(cb)
    for i in range(4):
        j = (i + 1) % 4
        mesh.add_face([ca[i], ca[j], cb[j], cb[i]])
    return 1


def _ring(mesh, pts, dia_mm):
    """A closed tie / stirrup through the corner points."""
    n = 0
    for i in range(len(pts)):
        n += _bar(mesh, pts[i], pts[(i + 1) % len(pts)], dia_mm)
    return n


def _stirrup(mesh, pts, dia_mm, corner=3):
    """A closed stirrup / tie with its two 135° seismic hooks at ``corner`` (มยผ. 1103-52: 6 d, at least
    75 mm, bent into the core along the diagonal — owner, 2 Dec «เหล็กปลอก … ให้งอ 135 องศา»)."""
    n = _ring(mesh, pts, dia_mm)
    c = pts[corner % 4]
    p1, p2 = pts[(corner + 1) % 4], pts[(corner - 1) % 4]

    def unit(p, q):
        v = [q[i] - p[i] for i in range(3)]
        L = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / L for x in v]
    u1, u2 = unit(c, p1), unit(c, p2)
    dg = [u1[i] + u2[i] for i in range(3)]
    Ld = math.sqrt(sum(x * x for x in dg)) or 1.0
    dg = [x / Ld for x in dg]
    tail = max(6 * dia_mm / 1000.0, 0.075)
    r = 1.5 * dia_mm / 1000.0
    for u in (u1, u2):
        a = tuple(c[i] + u[i] * r for i in range(3))
        n += _bar(mesh, a, tuple(a[i] + dg[i] * tail for i in range(3)), dia_mm)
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
            if foot is not None:                      # down onto the footing mesh, 90° outwards
                zf, hook = foot
                zb = zf + main.d / 1000.0
                n += _bar(mesh_m, (x + px, y + py, zb),
                          (x + px + px / l_ * hook, y + py + py / l_ * hook, zb), main.d)
            else:
                zb = z0
            zt = z1 - 0.02
            if up is not None and up > 0:
                zt = z1 + up                          # lapped into the column above
            elif up is not None and up < 0:
                zt = z1 - 0.05                        # under the roof beam's top bars
            n += _bar(mesh_m, (x + px, y + py, zb), (x + px, y + py, zt), main.d)
            if up is not None and up < 0:             # the top: 90° hook inwards into the beam
                n += _bar(mesh_m, (x + px, y + py, zt),
                          (x + px - px / l_ * (-up), y + py - py / l_ * (-up), zt), main.d)
    if tie:
        s = tie.s or 0.15
        z = (foot[0] + 0.10) if foot is not None else z0 + 0.05
        cross = R.column_cross_ties(b, h, cover, main) if main else []
        k_ = 0
        while z < z1 - 0.03:
            n += _stirrup(mesh_t, [(x - cx, y - cy, z), (x + cx, y - cy, z), (x + cx, y + cy, z),
                                   (x - cx, y + cy, z)], tie.d, corner=k_ % 4)   # hooks staggered round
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
            cv = R.cover_of(sp, "column" if role == "column" else "stump") + 0.006
            main = R.parse_bar(sp.get("main"))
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
        cv = R.cover_of(sp, "beam") + 0.006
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
                n += _bar(mm, a_, b_, bar.d)
                if out0:
                    n += _bar(mm, a_, (a_[0], a_[1], z + leg), bar.d)
                if out1:
                    n += _bar(mm, b_, (b_[0], b_[1], z + leg), bar.d)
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
                                (px + nx * hw, py + ny * hw, zt), (px - nx * hw, py - ny * hw, zt)], st.d)
                t += s_end if (t < zone or t > L - zone) else s_mid
    # บันได (owner, 2 Dec): the stairs' bars as designed (ST.bar_pieces) — and the porch steps'
    from core import wanic_stair as ST_
    from core import wanic_porch as PO_
    ms_ = Mesh()
    ns_ = 0
    for pc in ST_.bar_pieces(data) + PO_.bar_pieces(data):
        for path in pc["paths"]:
            for p_, q_ in zip(path, path[1:]):
                ns_ += _bar(ms_, p_, q_, pc["bar"].d)
    if ns_:
        out.append(_group(ms_, "stair_bars", "บันได", "เหล็กเสริมบันได", COLORS["main"]))
    # คานอิสระ / คานยื่น (owner, 1 Dec): the same bars as a normal beam's (FR.beam_bar_pieces)
    from core import wanic_free as FR
    for pc in FR.beam_bar_pieces(data):
        for path in pc["paths"]:
            for p_, q_ in zip(path, path[1:]):
                n += _bar(mm, p_, q_, pc["bar"].d)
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
            n += _bar(mm, (px, ya, z), (px, yb, z), bar.d)
            n += _bar(mm, (px, ya, z), (px, ya, z + up), bar.d)
            n += _bar(mm, (px, yb, z), (px, yb, z + up), bar.d)
        z2 = z + bar.d / 1000.0
        for j in range(ny_):
            py = y - l_ / 2 + cv + (l_ - 2 * cv) * (j / (ny_ - 1) if ny_ > 1 else 0.5)
            xa, xb = x - w / 2 + cv, x + w / 2 - cv
            n += _bar(mm, (xa, py, z2), (xb, py, z2), bar.d)
            n += _bar(mm, (xa, py, z2), (xa, py, z2 + up), bar.d)
            n += _bar(mm, (xb, py, z2), (xb, py, z2 + up), bar.d)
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
                for p_, q_ in zip(pts, pts[1:]):
                    n += _bar(mm, p_, q_, bar.d)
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
                for p_, q_ in zip(pts, pts[1:]):
                    n += _bar(mm, p_, q_, bar.d)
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
            nt += _bar(mt_, q0, q1, bar.d)
            if hooked:
                nt += _bar(mt_, q0, (q0[0], q0[1], zt - R.hook_90(bar)), bar.d)
    if n:
        out.append(_group(mm, "slab_mesh", "พื้น", "เหล็กเสริมพื้น", COLORS["mesh"]))
    if nt:
        out.append(_group(mt_, "slab_top", "พื้น", "เหล็กบนพื้นเหนือคาน (Ln/3 ใน · Ln/4 ริมนอก)", COLORS["tie"]))
    # the same lift as the built members (B.build: the ground at z = 0 in the model)
    B.lift_groups(out, B.floor_lift(B.settings_of(data)))
    return out


#: the built concrete kinds that hold bars (made see-through while the bars show)
CONCRETE_KINDS = ("footing", "stump", "column", "beam", "slab", "stair")
