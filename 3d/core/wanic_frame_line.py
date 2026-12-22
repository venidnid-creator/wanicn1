# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""การวิเคราะห์โครงข้อแข็งตามแนวกริด (owner, 15 Dec: the real engineer set «ไม้ขาว» pp. 8–46 — every
grid line a plane frame, «MODEL», «LOADING DL / LL / WL», then for each load combination the
deflection, the reactions, the shear, the moment and the axial force of the whole frame).

Each grid line along X (y = const) and along Y (x = const) is a plane frame:

- the columns on the line, fixed at the footing (level 0), floor k from level k to k + 1;
- the beams of the line at each level joined rigidly to them (the ground beams carry their walls
  straight to the footings and are left out, the base being fixed);
- the loads the beam design already found, unfactored and split (``Span.wd / wl / Pd / Pl / Ud / Ul``:
  the slab panels, the walls, the beams' own weight, the free beams resting on them …), the columns'
  own weight at their ends;
- the wind of มยผ. 1311-50 / กฎกระทรวง 2566 level by level (:mod:`wanic_lateral`), this line's share by
  its number of columns, pushing the line's first joint of each level.

Direct stiffness method, Euler–Bernoulli members, three degrees of freedom a joint, gross sections
(the gravity analysis), Ec = 15,100√fc′. The member loads enter as fixed-end forces.

Load combinations (กฎกระทรวงกำหนดการออกแบบโครงสร้างอาคาร พ.ศ. 2566 ข้อ 6–7, as the ไม้ขาว set
writes them): หน่วยแรงใช้งาน U1 = DL + LL, U2 = DL + 0.75LL + 0.75W, U3 = 0.6DL + W; กำลัง
U4 = 1.4DL + 1.7LL, U5 = 0.75(1.4DL + 1.7LL) + 1.6W = 1.05DL + 1.275LL + 1.6W, U6 = 0.9DL + 1.6W
(the set prints «1.9DL» — a slip for 0.9DL, the case of the light axial load).
"""
from __future__ import annotations

import math

COMBOS = {"WSD": (("U1", "DL + LL", 1.0, 1.0, 0.0), ("U2", "DL + 0.75LL + 0.75W", 1.0, 0.75, 0.75),
                  ("U3", "0.6DL + W", 0.6, 0.0, 1.0)),
          "SDM": (("U4", "1.4DL + 1.7LL", 1.4, 1.7, 0.0), ("U5", "1.05DL + 1.275LL + 1.6W", 1.05, 1.275, 1.6),
                  ("U6", "0.9DL + 1.6W", 0.9, 0.0, 1.6))}
NSTA = 11                                   # stations a member for its diagrams


def _fef(L: float, loads: list) -> tuple:
    """Fixed-end forces (V1, M1, V2, M2) in the member's local axes of the transverse loads
    ``loads`` [(a, P)] (P > 0 acting in −y, a from end 1)."""
    V1 = M1 = V2 = M2 = 0.0
    for a, P in loads:
        a = min(max(a, 0.0), L)
        b = L - a
        V1 += P * b * b * (3 * a + b) / L ** 3
        V2 += P * a * a * (a + 3 * b) / L ** 3
        M1 += P * a * b * b / L ** 2
        M2 -= P * a * a * b / L ** 2
    return V1, M1, V2, M2


def _point_loads(sp, dl: float, ll: float) -> list:
    """A span's loads as points (a, P): the uniform ones in 40 pieces, the part-length in 20."""
    L = float(sp.L)
    pts = []
    w = dl * float(sp.wd) + ll * float(sp.wl)
    if abs(w) > 1e-12 and L > 0:
        n = 40
        pts += [((k + 0.5) * L / n, w * L / n) for k in range(n)]
    for lst, f in ((sp.Pd, dl), (sp.Pl, ll)):
        pts += [(float(a), f * float(P)) for a, P in lst if f]
    for lst, f in ((sp.Ud, dl), (sp.Ul, ll)):
        for a, b, q in lst:
            if f and b - a > 1e-9:
                n = 20
                pts += [(a + (k + 0.5) * (b - a) / n, f * q * (b - a) / n) for k in range(n)]
    return pts


def model(data, res=None) -> list:
    """The frames of the building: [{"dir", "line", "nodes", "members", "fixed", "wind", "cols"}];
    a member is {"i", "j", "kind" "beam"/"column", "E", "A", "I", "name", "spans": [(lo, hi, span)]}."""
    from core import wanic_building as B
    from core import wanic_calc as C
    E_ = B.elements(data or {})
    lib, H = E_["lib"], float(E_["H"])
    if res is None:
        res = C.analyse(data)
    b_ = res["basis"]
    fc = float(b_.get("fc", 240) or 240)
    Ec = 15100.0 * math.sqrt(max(fc, 1.0)) * 1e4            # kg/m²
    cols = [c for c in E_["columns"] if int(c.get("floor", 0)) >= 0]
    if not cols:
        return []
    nlev = max(int(c["floor"]) for c in cols) + 1
    winds = _winds(data)
    base_cols = [c for c in cols if int(c["floor"]) == 0]
    carry = {(int(lv), round(p[0], 3), round(p[1], 3)): (ax_, round(c_, 3))
             for (lv, p), (ax_, c_) in (E_.get("carry") or {}).items()}
    out = []
    for d_, ax in (("X", 0), ("Y", 1)):
        lines = sorted({round((c["x"], c["y"])[1 - ax], 3) for c in cols})
        n_tot = max(1, len(base_cols))
        for ln in lines:
            on = [c for c in cols if abs((c["x"], c["y"])[1 - ax] - ln) < 1e-3]
            if len(on) < 2:
                continue
            nodes, idx = [], {}

            def node(pos, lev, nodes=nodes, idx=idx):
                k = (round(pos, 3), lev)
                if k not in idx:
                    idx[k] = len(nodes)
                    nodes.append((pos, lev * H))
                return idx[k]
            mem = []
            loads = {}
            for c in on:
                f = int(c["floor"])
                sp = lib.get(c["mark"]) or {}
                b, h = float(sp.get("b", 0.2) or 0.2), float(sp.get("h", 0.2) or 0.2)
                bend = b if ax == 0 else h                   # the side across which this frame bends it
                other = h if ax == 0 else b
                pos = (c["x"], c["y"])[ax]
                i, j = node(pos, f), node(pos, f + 1)
                mem.append({"i": i, "j": j, "kind": "column", "E": Ec, "A": b * h, "I": other * bend ** 3 / 12,
                            "name": f"{c['mark']} ชั้น {f + 1}", "spans": []})
                wsw = b * h * H * float(b_.get("concrete", 2400.0))
                for n_ in (i, j):
                    loads.setdefault(n_, [0.0, 0.0])[0] += wsw / 2   # [dead, live] down at the joint
            axis = "x" if ax == 0 else "y"
            for run in res.get("beam_runs") or []:
                if run["axis"] != axis or abs(run["line"] - ln) > 1e-3 or run["ground"]:
                    continue
                lev = int(run["level"])
                if lev <= 0 or lev > nlev:
                    continue
                spec = lib.get(run["mark"]) or {}
                b, h = float(spec.get("b", 0.2) or 0.2), float(spec.get("h", 0.4) or 0.4)
                for (lo, hi), sp in run["segs"]:
                    if hi - lo < 1e-6:
                        continue
                    mem.append({"i": node(lo, lev), "j": node(hi, lev), "kind": "beam", "E": Ec, "A": b * h,
                                "I": b * h ** 3 / 12, "name": run["mark"], "spans": [(lo, hi, sp)]})
            if not any(m["kind"] == "beam" for m in mem):
                continue
            # the beams across the line hand their end reactions to it (the «Ny» of the ไม้ขาว model):
            # at a joint as a joint load, along a beam of the line as a point load on that beam
            other = "y" if axis == "x" else "x"
            for run in res.get("beam_runs") or []:
                if run["axis"] != other or run["ground"]:
                    continue
                lev = int(run["level"])
                if lev <= 0 or lev > nlev:
                    continue
                at = float(run["line"])                        # where it meets this frame, along it
                for (lo, hi), sp in run["segs"]:
                    L_ = hi - lo
                    if L_ < 1e-6:
                        continue
                    for end, x_end in ((0, lo), (1, hi)):
                        if abs(x_end - ln) > 1e-3:
                            continue
                        if sp.cant and ((sp.cant == "L") != (end == 1)):
                            continue                           # the free end of a cantilever
                        R = []
                        for dl_, ll_ in ((1.0, 0.0), (0.0, 1.0)):
                            pts_ = _point_loads(sp, dl_, ll_)
                            tot = sum(P for _a, P in pts_)
                            if sp.cant:
                                R.append(tot)
                            else:
                                R.append(sum(P * (a if end == 1 else L_ - a) for a, P in pts_) / L_ or 0.0)
                            if not sp.cant:
                                R[-1] = R[-1] if tot else 0.0
                        k_ = (round(at, 3), lev)
                        if k_ in idx:
                            jl = loads.setdefault(idx[k_], [0.0, 0.0])
                            jl[0] += R[0]
                            jl[1] += R[1]
                            continue
                        for m in mem:
                            if m["kind"] != "beam":
                                continue
                            (xa, za), (xb, zb) = nodes[m["i"]], nodes[m["j"]]
                            if abs(za - lev * H) < 1e-6 and xa < at < xb:
                                m.setdefault("extra", []).append((at - xa, R[0], R[1]))
                                break
            fixed = {i for (p_, lev), i in idx.items() if lev == 0}
            # columns on the drawing's grid (settings.column_grid): a joint of this line with no column under
            # it, where the line rests on a beam across it (คานซอยวางบนคาน), is held up by that beam — a roller
            # (vertical only); a joint the line itself carries runs on as one beam
            colpos = {(round((c["x"], c["y"])[ax], 3), int(c["floor"]) + 1) for c in on} | \
                {(round((c["x"], c["y"])[ax], 3), int(c["floor"])) for c in on}
            rollers = set()
            for (p_, lev), i in idx.items():
                if lev == 0 or (p_, lev) in colpos:
                    continue
                pt = (p_, ln) if ax == 0 else (ln, p_)
                car = carry.get((lev, round(pt[0], 3), round(pt[1], 3)))
                if car and car != (axis, round(ln, 3)):
                    rollers.add(i)
            share = sum(1 for c in on if int(c["floor"]) == 0) / n_tot
            # the floor spreads the level's wind over the column heads of the line (a rigid diaphragm)
            heads = {}
            for c in on:
                lev = int(c["floor"]) + 1
                heads.setdefault(lev, set()).add(idx[(round((c["x"], c["y"])[ax], 3), lev)])
            F = winds.get(d_) or []
            wind = {}
            for lev, ks in heads.items():
                if lev - 1 < len(F):
                    for k_ in ks:
                        wind[k_] = wind.get(k_, 0.0) + F[lev - 1] * share / len(ks)
            loads = {k_: v for k_, v in loads.items() if k_ not in fixed}
            out.append({"dir": d_, "line": ln, "nodes": nodes, "members": mem, "fixed": fixed, "rollers": rollers,
                        "wind": wind, "joint_loads": loads, "share": share,
                        "name": f"แนว{'แกน X' if d_ == 'X' else 'แกน Y'} {'y' if d_ == 'X' else 'x'} = {ln:.2f} ม."})
    return out


def _winds(data) -> dict:
    """The level forces of the wind (kg, level 1 … n) along X and along Y."""
    try:
        from core import wanic_building as B
        from core import wanic_lateral as LT
        p = LT.params_of(data)
        lv = LT.level_weights(data)
        Lx, Ly = LT.plan_size(data)
        s_ = B.settings_of(data or {})
        rise = 0.0
        if s_.get("roof") in B.ROOF_TYPES:
            rise = min(Lx, Ly) / 2 * math.tan(math.radians(float(s_.get("pitch", 20) or 20)))
        return {"X": list(LT.wind(p, lv, Ly, rise / 2)["F"]), "Y": list(LT.wind(p, lv, Lx, rise / 2)["F"])}
    except Exception:                                   # noqa: BLE001 - no wind: gravity only
        return {}


def solve(fr: dict, dl: float, ll: float, wl: float) -> dict:
    """The frame under dl·DL + ll·LL + wl·W → {"disp", "members": [{"N", "V", "M", "xs"}], "react"}."""
    import numpy as np
    from core.wanic_frame import _local_k, _rot
    nodes, mem = fr["nodes"], fr["members"]
    n = len(nodes)
    K = np.zeros((3 * n, 3 * n))
    Fv = np.zeros(3 * n)
    geo = []
    for m in mem:
        (x1, z1), (x2, z2) = nodes[m["i"]], nodes[m["j"]]
        L = math.hypot(x2 - x1, z2 - z1)
        c, s = (x2 - x1) / L, (z2 - z1) / L
        T = _rot(c, s)
        dofs = [3 * m["i"], 3 * m["i"] + 1, 3 * m["i"] + 2, 3 * m["j"], 3 * m["j"] + 1, 3 * m["j"] + 2]
        k = _local_k(L, m["E"], m["A"], m["I"])
        K[np.ix_(dofs, dofs)] += T.T @ k @ T
        pts = []
        for lo, hi, sp in m["spans"]:
            pts += [(a, P) for a, P in _point_loads(sp, dl, ll)]
        pts += [(a, dl * Pd + ll * Pl) for a, Pd, Pl in m.get("extra", [])]
        V1, M1, V2, M2 = _fef(L, pts) if pts else (0.0, 0.0, 0.0, 0.0)
        fef = np.array([0.0, V1, M1, 0.0, V2, M2])
        Fv[dofs] -= T.T @ fef
        geo.append((L, T, dofs, k, fef, pts))
    for node_, (d, l_) in fr["joint_loads"].items():
        Fv[3 * node_ + 1] -= dl * d + ll * l_
    for node_, H_ in fr["wind"].items():
        Fv[3 * node_] += wl * H_
    rol = fr.get("rollers") or set()
    free = [d for d in range(3 * n) if d // 3 not in fr["fixed"] and not (d % 3 == 1 and d // 3 in rol)]
    U = np.zeros(3 * n)
    U[free] = np.linalg.solve(K[np.ix_(free, free)], Fv[free])
    out = []
    react = {}
    for m, (L, T, dofs, k, fef, pts) in zip(mem, geo):
        f = k @ (T @ U[dofs]) + fef                   # local end forces (N1, V1, M1, N2, V2, M2)
        xs = [L * t / (NSTA - 1) for t in range(NSTA)]
        V, M = [], []
        for x in xs:
            left = [(a, P) for a, P in pts if a < x - 1e-12]
            V.append(float(f[1]) - sum(P for _a, P in left))
            M.append(-float(f[2]) + float(f[1]) * x - sum(P * (x - a) for a, P in left))
        # the deflection across the member: v'' = M/EI, v(0) and v(L) the joints' own (local y)
        ul = T @ U[dofs]
        th, v = [0.0], [0.0]
        EI = m["E"] * m["I"]
        for q in range(1, NSTA):
            dx = xs[q] - xs[q - 1]
            th.append(th[-1] + (M[q] + M[q - 1]) / 2 / EI * dx)
            v.append(v[-1] + (th[-1] + th[-2]) / 2 * dx)
        v1, v2 = float(ul[1]), float(ul[4])
        dv = [v1 + vi - v[-1] * x / L + (v2 - v1) * x / L for x, vi in zip(xs, v)]
        out.append({"N": float(f[0]), "V": V, "M": M, "xs": xs, "L": L, "f": [float(q_) for q_ in f],
                    "v": dv, "u1": float(ul[0]), "u2": float(ul[3])})
        if m["i"] in fr["fixed"]:
            g = T.T @ f                                  # global end forces at end 1
            r = react.setdefault(m["i"], [0.0, 0.0, 0.0])
            r[0] += float(g[0])
            r[1] += float(g[1])
            r[2] += float(g[2])
    return {"disp": [tuple(U[3 * k:3 * k + 3]) for k in range(n)], "members": out, "react": react}


def analyse(data, res=None) -> list:
    """Every frame under the combinations of the design method: [{"frame", "cases": [(id, text, sol)]}]."""
    from core import wanic_calc as C
    if res is None:
        res = C.analyse(data)
    meth = "SDM" if res["basis"].get("method", "SDM") == "SDM" else "WSD"
    out = []
    for fr in model(data, res):
        cases = []
        try:
            for cid, txt, dl, ll, wl in COMBOS["WSD"] + COMBOS["SDM"]:
                cases.append((cid, txt, solve(fr, dl, ll, wl)))
        except Exception:                               # noqa: BLE001 - a line that is not a frame
            continue
        out.append({"frame": fr, "cases": cases, "method": meth})
    return out


def peak(sol) -> dict:
    """The largest values of a solved case: M+, M−, V, N (compression +), sway (m)."""
    Ms = [v for m in sol["members"] for v in m["M"]]
    return {"Mp": max(Ms + [0.0]), "Mn": min(Ms + [0.0]),
            "V": max(abs(v) for m in sol["members"] for v in m["V"]),
            "N": max(m["N"] for m in sol["members"]),
            "sway": max(abs(d[0]) for d in sol["disp"])}


# ------------------------------------------------------------------ the pages

def _labeler(bk):
    """Labels that never sit on one another: each tries a few heights near its point and is left
    out when every one is taken (the owner: no text over another on any page)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFontMetricsF
    from core.wanic_calc_book import _font
    placed = []

    def put(cx, cy, t, px, col, steps=(0.0, -3.4, 3.4, -6.8, 6.8, -10.2, 10.2)):
        fm = QFontMetricsF(_font(px * bk.mm))
        wd = fm.horizontalAdvance(t) / bk.mm + 1.0
        ht = fm.height() / bk.mm + 0.4
        for dy in steps:
            r = QRectF(cx - wd / 2, cy + dy - ht / 2, wd, ht)
            if all(not r.intersects(q) for q in placed):
                placed.append(r)
                bk.text(r.x(), r.y(), r.width(), r.height(), t, px, col, Qt.AlignCenter)
                return True
        return False
    return put, placed

def _draw_frame(bk, fr, sol, box, what: str, title: str):
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QColor, QPen, QPolygonF
    mm, p = bk.mm, bk.p
    x0, y0, w, h = box
    p.setPen(QPen(QColor("#D1D5DB"), 1))
    p.drawRect(QRectF(x0 * mm, y0 * mm, w * mm, h * mm))
    bk.text(x0 + 2, y0 + 1, w - 4, 5, title, 4.8, QColor("#111827"))
    put, placed = _labeler(bk)
    placed.append(QRectF(x0, y0, w, 6.5))                 # the title row
    xs = [n[0] for n in fr["nodes"]]
    zs = [n[1] for n in fr["nodes"]]
    X0, X1, Z1 = min(xs), max(xs), max(zs)
    sc = min((w - 24) / max(X1 - X0, 1e-6), (h - 20) / max(Z1, 1e-6))
    ox = x0 + (w - (X1 - X0) * sc) / 2
    oz = y0 + h - 8

    def P(x, z):
        return QPointF((ox + (x - X0) * sc) * mm, (oz - z * sc) * mm)
    ink, grey = QColor("#111827"), QColor("#9CA3AF")
    col = {"V": QColor("#2563EB"), "M": QColor("#DC2626"), "N": QColor("#7C3AED"), "D": QColor("#16A34A"),
           "R": QColor("#16A34A")}[what]
    for m in fr["members"]:
        p.setPen(QPen(grey if what != "R" else ink, 0.9))
        p.drawLine(P(*fr["nodes"][m["i"]]), P(*fr["nodes"][m["j"]]))
    for i in fr["fixed"]:
        x, z = fr["nodes"][i]
        q = P(x, z)
        p.setPen(QPen(ink, 0.8))
        p.drawLine(QPointF(q.x() - 1.8 * mm, q.y()), QPointF(q.x() + 1.8 * mm, q.y()))
        for k in range(4):
            p.drawLine(QPointF(q.x() - 1.8 * mm + k * 1.2 * mm, q.y()),
                       QPointF(q.x() - 2.6 * mm + k * 1.2 * mm, q.y() + 0.9 * mm))
    if what == "D":
        mx = max((abs(q) for s_ in sol["members"] for q in s_["v"]), default=0.0)
        mx = max(mx, max((abs(d[0]) for d in sol["disp"]), default=0.0))
        amp = (min(w, h) * 0.08 / mx) if mx > 1e-12 else 0.0
        p.setPen(QPen(col, 1.0))
        for m, s_ in zip(fr["members"], sol["members"]):
            (a, b), (c, d) = fr["nodes"][m["i"]], fr["nodes"][m["j"]]
            L = s_["L"]
            ux, uz = (c - a) / L, (d - b) / L
            pts = []
            for x, vy in zip(s_["xs"], s_["v"]):
                ua = s_["u1"] + (s_["u2"] - s_["u1"]) * x / L      # along the member
                gx, gz = ux * ua - uz * vy, uz * ua + ux * vy
                q = P(a + ux * x, b + uz * x)
                pts.append(QPointF(q.x() + gx * amp * mm, q.y() - gz * amp * mm))
            for q0, q1 in zip(pts, pts[1:]):
                p.drawLine(q0, q1)
        for lev_top in sorted({round(z, 3) for z in zs})[1:]:
            ks = [k for k, n in enumerate(fr["nodes"]) if abs(n[1] - lev_top) < 1e-3]
            if ks:
                u = max(sol["disp"][k][0] for k in ks)
                put(ox + (X1 - X0) * sc + 12, oz - lev_top * sc, f"เซ {u * 1000:.2f} มม.", 3.4, col)
        bm = [min(s_["v"]) for m, s_ in zip(fr["members"], sol["members"]) if m["kind"] == "beam"]
        if bm:
            put(x0 + 30, y0 + 9, f"คานแอ่นตัวลงสูงสุด {-min(bm) * 1000:.2f} มม.", 3.6, col)
        return
    if what == "R":
        for i, (Rx, Rz, Mz) in sorted(sol["react"].items()):
            x, z = fr["nodes"][i]
            q = P(x, z)
            p.setPen(QPen(col, 1.0))
            p.drawLine(QPointF(q.x(), q.y() + 7 * mm), q)
            p.drawPolygon(QPolygonF([q, QPointF(q.x() - 0.8 * mm, q.y() + 1.6 * mm),
                                     QPointF(q.x() + 0.8 * mm, q.y() + 1.6 * mm)]))
            put(q.x() / mm, oz - 4.0, f"Rz {Rz:,.0f}", 3.2, col, (0.0, -3.4, -6.8, -10.2, -13.6))
            put(q.x() / mm, oz + 2.4, f"Rx {Rx:,.0f} · M {Mz:,.0f}", 2.8, col, (0.0, 3.0, -17.0, -20.4))
        return
    vals = [abs(v) for s in sol["members"] for v in (s[what] if what != "N" else [s["N"]])]
    big = max(vals + [1e-9])
    amp = min(w, h) * 0.07 / big
    for m, s in zip(fr["members"], sol["members"]):
        (a, b), (c, d) = fr["nodes"][m["i"]], fr["nodes"][m["j"]]
        L = s["L"]
        ux, uz = (c - a) / L, (d - b) / L
        ny, nz = -uz, ux                                  # local y
        sgn = -1.0 if what == "M" else 1.0                # the moment on the tension side
        series = s[what] if what != "N" else [s["N"]] * len(s["xs"])
        pts = []
        for x, v in zip(s["xs"], series):
            px, pz = a + ux * x, b + uz * x
            q = P(px, pz)
            pts.append(QPointF(q.x() + ny * sgn * v * amp * mm, q.y() - nz * sgn * v * amp * mm))
        poly = [P(a, b)] + pts + [P(c, d)]
        fill = QColor(col)
        fill.setAlpha(45)
        p.setPen(QPen(col, 0.7))
        p.setBrush(fill)
        p.drawPolygon(QPolygonF(poly))
        p.setBrush(QColor(0, 0, 0, 0))
        # the end values, and the largest inside a beam
        picks = {0, len(series) - 1} if m["kind"] == "beam" else {0}
        if m["kind"] == "beam":
            picks.add(max(range(len(series)), key=lambda k: abs(series[k])))
        if what == "N":
            picks = {len(series) // 2}
        for k in sorted(picks):
            v = series[k]
            if abs(v) < big * 0.04:
                continue
            q = pts[k]
            put(q.x() / mm, q.y() / mm, f"{v:,.0f}", 3.0, col)


def pages(bk, data, res, limit_lines: int = 2) -> int:
    """The summary of every frame, then the most loaded line of each direction drawn for each
    combination: one page a case with the deflection, the reactions, the shear, the moment and the
    axial force — the way the ไม้ขาว set prints its SUT Structure output."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor
    try:
        frames = analyse(data, res)
    except Exception:                                   # noqa: BLE001 - no numpy / no frame
        return 0
    if not frames:
        return 0
    blue = QColor("#1D4ED8")
    bk.page("โครงข้อแข็งตามแนวกริด (Plane Frame) — สรุป", "Frame-0")
    bk.text(10, 29, 384, 9, "แต่ละแนวกริดเป็นโครงข้อแข็งระนาบ: เสายึดแน่นที่ฐานราก · คานแต่ละชั้นต่อแข็งกับเสา · น้ำหนักบรรทุก"
            "ที่คานรับจากพื้น ผนัง และน้ำหนักตัวเอง (ค่าเดียวกับการออกแบบคาน) · น้ำหนักเสา · แรงลมตามชั้นแบ่งตามจำนวนเสา"
            "ในแนว · วิธี Stiffness Method หน้าตัดเต็ม Ec = 15,100√fc′", 4.4, blue,
            Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
    bk.text(10, 38, 384, 5, "ชุดน้ำหนัก (กฎกระทรวง 2566 ข้อ 6–7): " + " · ".join(
        f"{cid} = {txt}" for cid, txt, *_r in COMBOS["WSD"] + COMBOS["SDM"]), 4.4, blue)
    head = ("แนวกริด", "ชุด", "M+ สูงสุด (กก.-ม.)", "M− สูงสุด (กก.-ม.)", "V สูงสุด (กก.)", "N เสาสูงสุด (กก.)",
            "การเซ (มม.)")
    rows = [head]
    for f_ in frames:
        for cid, _txt, sol in f_["cases"]:
            if cid not in ("U1", "U4", "U5", "U6"):
                continue
            k = peak(sol)
            rows.append((f_["frame"]["name"], cid, f"{k['Mp']:,.0f}", f"{-k['Mn']:,.0f}", f"{k['V']:,.0f}",
                         f"{k['N']:,.0f}", f"{k['sway'] * 1000:.2f}"))
    room = int((bk.H / bk.mm - 80) / 6.4)
    bk.table(10, 44, [92, 16, 52, 52, 46, 52, 34], rows[:room], 6.4)
    n = 1
    if len(rows) > room:
        bk.text(10, 44 + 6.4 * room + 2, 380, 5, f"… อีก {len(rows) - room} แถว (ค่าสูงสุดของทุกแนวอยู่ในตาราง"
                f"แผ่นถัดไปของแต่ละแนวที่วาดไว้)", 4.4)
    # the most loaded line of each direction
    pick = []
    for d_ in ("X", "Y"):
        cand = [f_ for f_ in frames if f_["frame"]["dir"] == d_]
        cand.sort(key=lambda f_: -max(abs(peak(s)["Mn"]) + peak(s)["Mp"] for _c, _t, s in f_["cases"]))
        pick += cand[:max(1, limit_lines // 2)]
    meth = frames[0]["method"]
    for f_ in pick:
        fr = f_["frame"]
        for cid, txt, sol in f_["cases"]:
            if cid not in [c[0] for c in COMBOS[meth]]:
                continue
            bk.page(f"โครงข้อแข็ง {fr['dir']} {'y' if fr['dir'] == 'X' else 'x'}={fr['line']:.2f} · {cid} = {txt}",
                    f"Frame-{fr['dir']}{fr['line']:.1f}-{cid}")
            n += 1
            W, Hh = 190, 70
            boxes = ((10, 30, W, Hh, "D", "1 การโก่งตัวและการเซ (Deflection) — ไม่ตามมาตราส่วน"),
                     (204, 30, W, Hh, "R", "2 แรงปฏิกิริยาที่ฐาน (Reaction) กก. · กก.-ม."),
                     (10, 102, W, Hh, "V", "3 แรงเฉือน (Shear) กก."),
                     (204, 102, W, Hh, "M", "4 โมเมนต์ดัด (Moment) กก.-ม. — วาดด้านรับแรงดึง"),
                     (10, 174, W, Hh, "N", "5 แรงตามแนวแกน (Axial) กก. — แรงอัด +"))
            for x0, y0, w, h, what, ttl in boxes:
                _draw_frame(bk, fr, sol, (x0, y0, w, h), what, ttl)
            k = peak(sol)
            Rsum = sum(r[1] for r in sol["react"].values())
            bk.text(206, 178, 186, 60, f"แรงตามแนวแกนเสาสูงสุด N = {k['N']:,.0f} กก. · ΣRz = {Rsum:,.0f} กก. · "
                    f"M+ {k['Mp']:,.0f} · M− {-k['Mn']:,.0f} กก.-ม. · V {k['V']:,.0f} กก. · "
                    f"เซสูงสุด {k['sway'] * 1000:.2f} มม. · ส่วนแบ่งแรงลมของแนวนี้ {fr['share'] * 100:.0f} %",
                    4.6, blue, Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
    return n
