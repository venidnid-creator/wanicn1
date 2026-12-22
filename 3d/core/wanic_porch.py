# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ห้องหน้าบ้าน / ระเบียง (owner, 30 Nov): a porch has no wall on its open sides (the walls
module already leaves ``B.OPEN_OUT_WORDS`` rooms open on the outside); here it gets

- the entry steps from the ground up to the floor on the ground floor — as many risers as the
  floor's height above the ground needs at ≤ ``RISER_MAX`` (the number worked out, never typed),
  treads ``GOING`` deep, ``STEP_W`` wide (less on a short edge), at the middle of the front
  edge (the y0 side, the street side of the site plan), else of its longest open edge;
- a handrail on both sides of the steps and a guard rail (``RAIL_H`` 0.90 m, balusters
  ``BALUSTER_SP``) round every open edge, the steps' opening left free, the balusters
  ``INSET`` in from the slab edge.

Pure: the 3-D, the BOQ and the plan read the same lines (``porch_of``).
"""
from __future__ import annotations

import math

PORCH_WORDS = ("หน้าบ้าน", "ระเบียง", "ชานบ้าน", "ดาดฟ้า")
RISER_MAX = 0.175
GOING = 0.30
STEP_W = 1.50
RAIL_H = 0.90
BALUSTER_SP = 0.12
INSET = 0.10
POST = 0.05                     # 2"×2" posts at the ends and every ~1.5 m
TUBE = 0.025                    # 1"×1" balusters


def is_porch(room) -> bool:
    name = str((room or {}).get("name") or "")
    return any(w in name for w in PORCH_WORDS)


def _open_parts(rm, rooms):
    """The open stretches of the room's 4 edges: [((x, y), (x, y), (nx, ny))] with the outward
    normal — what no other room on the floor shares."""
    x0, y0 = float(rm["x"]), float(rm["y"])
    x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
    edges = [((x0, y0), (x1, y0), (0.0, -1.0)), ((x1, y0), (x1, y1), (1.0, 0.0)),
             ((x1, y1), (x0, y1), (0.0, 1.0)), ((x0, y1), (x0, y0), (-1.0, 0.0))]
    out = []
    for a, b, n in edges:
        horiz = abs(a[1] - b[1]) < 1e-9
        lo, hi = sorted((a[0], b[0]) if horiz else (a[1], b[1]))
        c = a[1] if horiz else a[0]
        cover = []
        for o in rooms:
            if o is rm:
                continue
            ox0, oy0 = float(o["x"]), float(o["y"])
            ox1, oy1 = ox0 + float(o["w"]), oy0 + float(o["d"])
            if horiz and (abs(oy0 - c) < 0.02 or abs(oy1 - c) < 0.02):
                cover.append((max(lo, ox0), min(hi, ox1)))
            if not horiz and (abs(ox0 - c) < 0.02 or abs(ox1 - c) < 0.02):
                cover.append((max(lo, oy0), min(hi, oy1)))
        u = lo
        for c0, c1 in sorted(cv for cv in cover if cv[1] - cv[0] > 0.02):
            if c0 > u + 0.05:
                out.append(((u, c), (c0, c), n) if horiz else ((c, u), (c, c0), n))
            u = max(u, c1)
        if hi > u + 0.05:
            out.append(((u, c), (hi, c), n) if horiz else ((c, u), (c, hi), n))
    return out


def porch_of(data) -> list:
    """[{"floor", "room", "open": [(a, b, n)], "steps": {…} | None, "rails": [(a, b)], "posts": [(x, y)]}]
    — every porch of the building. ``steps``: {"n" risers, "R", "g", "w", "edge" (a, b, n), "mid",
    "treads": [((x, y), (x, y), z)] the nosing lines, "rails": [((x, y, z), (x, y, z))]}."""
    from core import wanic_building as B
    E = B.elements(data)
    s = E["settings"]
    lift = B.floor_lift(s)
    out = []
    for k, f in enumerate(E["floors"]):
        rooms = f.get("rooms") or []
        for rm in rooms:
            if not is_porch(rm):
                continue
            parts = _open_parts(rm, rooms)
            if not parts:
                continue
            steps = None
            if k == 0 and lift > 0.05:
                front = [p for p in parts if p[2] == (0.0, -1.0)]
                edge = max(front or parts, key=lambda p: math.dist(p[0], p[1]))
                L = math.dist(edge[0], edge[1])
                n = max(int(math.ceil(lift / RISER_MAX - 1e-9)), 1)
                w = min(STEP_W, max(L - 0.40, 0.90))
                if s.get("house_set") and s.get("set_lock") is not False:
                    w = max(L - 0.10, 0.90)          # the references: wood steps the porch's whole width
                mid = ((edge[0][0] + edge[1][0]) / 2, (edge[0][1] + edge[1][1]) / 2)
                steps = {"n": n, "R": lift / n, "g": GOING, "w": w, "edge": edge, "mid": mid,
                         "run": (n - 1) * GOING}
            rails = []
            # a set as its references: its low porch on the ground floor open, no guard rail — never upstairs
            # (owner 20 Dec «คุณต้องตรวจสอบทุกหลัง เรืองราวกันตก เพื่อความปลอดภัย»)
            set_ = bool(k == 0 and s.get("house_set") and s.get("set_lock") is not False and lift <= 0.75)
            for a, b, nrm in ([] if set_ else parts):
                horiz = abs(a[1] - b[1]) < 1e-9
                ins = (a[0] - nrm[0] * INSET, a[1] - nrm[1] * INSET), (b[0] - nrm[0] * INSET, b[1] - nrm[1] * INSET)
                pieces = [ins]
                if steps and (a, b, nrm) == steps["edge"]:
                    cu = steps["mid"][0] if horiz else steps["mid"][1]
                    lo, hi = sorted((ins[0][0], ins[1][0]) if horiz else (ins[0][1], ins[1][1]))
                    c = ins[0][1] if horiz else ins[0][0]
                    pieces = []
                    for u0, u1 in ((lo, cu - steps["w"] / 2), (cu + steps["w"] / 2, hi)):
                        if u1 - u0 > 0.10:
                            pieces.append(((u0, c), (u1, c)) if horiz else ((c, u0), (c, u1)))
                rails += pieces
            out.append({"floor": k, "room": rm, "open": parts, "steps": steps, "rails": rails, "z": k * E["H"]})
    return out


def _step_frame(st):
    """(origin at the edge's middle, along the edge u, outward n)."""
    (a, b, n) = st["edge"]
    L = math.dist(a, b) or 1.0
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    return st["mid"], u, n


def quantities(data) -> dict:
    """{"steps": n flights, "risers", "conc" m³, "form" m², "tread_area" m², "rail" m (guard + handrails)}."""
    from core import wanic_building as B
    lift = B.floor_lift(B.settings_of(data))
    q = {"steps": 0, "risers": 0, "conc": 0.0, "form": 0.0, "tread_area": 0.0, "rail": 0.0, "rooms": 0}
    for p in porch_of(data):
        q["rooms"] += 1
        q["rail"] += sum(math.dist(a, b) for a, b in p["rails"])
        st = p["steps"]
        if not st:
            continue
        n, R, g, w = st["n"], st["R"], st["g"], st["w"]
        q["steps"] += 1
        q["risers"] += n
        # a solid block of steps on the ground: each tread full down to the ground
        q["conc"] += sum(w * g * (lift - j * R) for j in range(1, n))
        q["form"] += 2 * sum(g * (lift - j * R) for j in range(1, n)) + n * w * R
        q["tread_area"] += (n - 1) * w * g + n * w * R
        s_ = B.settings_of(data)
        if s_.get("house_set") and s_.get("set_lock") is not False and lift <= 0.75:
            q["wood_steps"] = True                       # a ready-made set: wood-look boards, no handrails
        else:
            q["rail"] += 2 * math.hypot(st["run"] + 0.30, lift)             # both handrails
    for k in ("conc", "form", "tread_area", "rail"):
        q[k] = round(q[k], 3)
    return q


def members(data) -> list:
    """3-D: the steps (concrete, part «structure» kind «porch_step») and the railings (black steel
    square tube, kind «porch_rail»); the ground floor at z 0, the ground at −floor_lift."""
    from core import wanic_building as B
    s = B.settings_of(data)
    lift = B.floor_lift(s)
    conc = {"color": (0.80, 0.79, 0.76)}
    if s.get("house_set") and s.get("set_lock") is not False:     # the sets' wood-look steps
        from core import wanic_minimal as MN
        conc = {"color": MN.kit_of(s)["wood"][1], "mat": "ไม้เทียมลายไม้ บนขั้น คสล."}
    steel = {"color": (0.13, 0.13, 0.14)}
    out = []
    for p in porch_of(data):
        z0 = p["z"]
        st = p["steps"]
        if st:
            (mx, my), u, nrm = _step_frame(st)
            bx = B._Boxes((mx, my), u, 0.0)
            n, R, g, w = st["n"], st["R"], st["g"], st["w"]
            # wall-local: x along the edge, y = −(outward): steps go to negative y when the outward
            # normal is +y in the box frame — the box's second axis is u rotated +90°
            sgn = 1.0 if (-u[1] * nrm[0] + u[0] * nrm[1]) > 0 else -1.0
            for j in range(1, n):
                a0, a1 = sorted((sgn * (j - 1) * g, sgn * j * g))
                bx.box(-w / 2, w / 2, a0, a1, -lift, -j * R, conc)
            g_ = bx.group(f"บันไดขึ้นหน้าบ้าน คสล. {n} ลูกตั้ง (สูงลูกละ {R * 100:.1f} ซม. ลูกนอน {g * 100:.0f} ซม.)",
                          "structure", "porch_step", "บันไดหน้าบ้าน", "IfcStair")
            if g_ is not None:
                out.append(g_)
            # handrails both sides of the steps: post at the bottom and at the top, a sloped rail — none on a
            # locked ready-made set (low, wide steps, as its references)
            if s.get("house_set") and s.get("set_lock") is not False and lift <= 0.75:
                continue
            hb = B._Boxes((mx, my), u, 0.0)
            run = st["run"]
            for side in (-1, 1):
                x_ = side * (w / 2 - INSET)
                for d_, zb in ((0.0, 0.0), (sgn * (run + 0.15), -lift)):
                    hb.box(x_ - POST / 2, x_ + POST / 2, d_ - POST / 2, d_ + POST / 2, zb, zb + RAIL_H, steel)
                for j in range(1, n):
                    d_ = sgn * (j - 0.5) * g
                    zb = -j * R
                    hb.box(x_ - TUBE / 2, x_ + TUBE / 2, d_ - TUBE / 2, d_ + TUBE / 2, zb, zb + RAIL_H, steel)
                # the top rail: one straight 2"×2" tube down the slope, post to post
                nv = (-u[1], u[0])

                def W(xx, dd, zz):
                    return (mx + u[0] * xx + nv[0] * dd, my + u[1] * xx + nv[1] * dd, zz)
                top = B._member("structure", "porch_rail", "ราวจับ", "rect", dict(b=50.0, h=50.0),
                                [W(x_, 0.0, RAIL_H), W(x_, sgn * (run + 0.15), -lift + RAIL_H)], anchor="tc",
                                ifc="IfcRailing", name='ราวจับบันไดหน้าบ้าน เหล็กกล่องดำ 2"x2"')
                if top is not None:
                    out.append(top)
            g_ = hb.group(f"ราวจับบันไดหน้าบ้าน เหล็กกล่องดำ 2 ข้าง สูง {RAIL_H:.2f} ม.", "structure", "porch_rail",
                          "ราวบันไดหน้าบ้าน", "IfcRailing")
            if g_ is not None:
                out.append(g_)
        # the guard rail round the open edges
        for a, b in p["rails"]:
            L = math.dist(a, b)
            if L < 0.1:
                continue
            u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
            rb = B._Boxes(a, u, z0)
            rb.box(0.0, L, -0.025, 0.025, RAIL_H - 0.05, RAIL_H, steel)            # the top rail 2"×2"
            rb.box(0.0, L, -0.0125, 0.0125, 0.10, 0.125, steel)                    # the bottom rail
            m = max(1, int(math.ceil(L / 1.5)))
            for i in range(m + 1):
                t = L * i / m
                rb.box(t - POST / 2, t + POST / 2, -POST / 2, POST / 2, 0.0, RAIL_H, steel)
            t = BALUSTER_SP / 2
            while t < L - 0.03:
                rb.box(t - TUBE / 2, t + TUBE / 2, -TUBE / 2, TUBE / 2, 0.125, RAIL_H - 0.05, steel)
                t += BALUSTER_SP
            g_ = rb.group(f"ราวกันตกหน้าบ้าน เหล็กกล่องดำ ยาว {L:.2f} ม. สูง {RAIL_H:.2f} ม.", "structure",
                          "porch_rail", "ราวกันตกหน้าบ้าน", "IfcRailing")
            if g_ is not None:
                out.append(g_)
    return out


#: the steps' bars (owner, 2 Dec «บันไดให้มีเหล็กเสริมตามหลักวิศวกรรม»): a mat in every tread, 5 cm under it
STEP_BARS = "RB9@0.20"
#: เหล็กพับตามขั้น (owner, 2 Dec «บันไดชุดนี้ยังไม่พบเหล็กเสริม ทำให้มีเหล็กเสริมตามมาตรฐาน»): the main bars bent
#: along every riser and tread, anchored into the porch slab; the distribution bars along the steps
STEP_MAIN = "DB10@0.20"
STEP_ANCHOR = 0.40                       # m into the porch slab (≥ 40 d of DB10)


def bar_pieces(data) -> list:
    """The porch steps' bars, the standard detail of a stepped concrete flight: main bars ``STEP_MAIN``
    bent to the profile 5 cm inside every riser and tread, from ``STEP_ANCHOR`` into the porch slab down
    to the ground; distribution bars ``STEP_BARS`` along the width at every nosing and mid-tread, inside
    the main bars — [{"label", "bar", "shape", "length", "count", "paths"}], the ground floor at z 0 as
    :func:`members`. The 3-D, the BOQ and the cutting list read these."""
    from core import wanic_rc as R
    main = R.parse_bar(STEP_MAIN)
    dist = R.parse_bar(STEP_BARS)
    out = []
    for p in porch_of(data):
        st = p["steps"]
        if not st:
            continue
        (mx, my), u, nrm = _step_frame(st)
        sgn = 1.0 if (-u[1] * nrm[0] + u[0] * nrm[1]) > 0 else -1.0
        nv = (-u[1], u[0])
        n, R_, g, w = st["n"], st["R"], st["g"], st["w"]

        def W(xx, dd, zz):
            dd *= sgn
            return (mx + u[0] * xx + nv[0] * dd, my + u[1] * xx + nv[1] * dd, zz)
        c = 0.05
        # the profile inside the concrete: riser j at dd = (j-1) g (top z_{j-1}), tread j at z_j = -j R
        prof = [(-STEP_ANCHOR, -c)]
        for j in range(1, n):
            prof += [((j - 1) * g - c, -(j - 1) * R_ - c), ((j - 1) * g - c, -j * R_ - c)]
        prof += [((n - 1) * g - c, -(n - 1) * R_ - c), ((n - 1) * g - c, -n * R_ + c)]
        k = R.mesh_count(w, main.s, c)
        mains = []
        for i in range(k):
            xx = -w / 2 + c + (w - 2 * c) * i / max(k - 1, 1)
            mains.append([W(xx, dd, zz) for dd, zz in prof])
        L_main = sum(math.dist(a, b) for a, b in zip(prof, prof[1:]))
        along = []
        dz = (main.d + dist.d) / 2000.0
        for j in range(1, n + 1):                              # at every nosing, inside the bend
            along.append([W(-w / 2 + c, (j - 1) * g - c - dz, -(j - 1) * R_ - c - dz),
                          W(w / 2 - c, (j - 1) * g - c - dz, -(j - 1) * R_ - c - dz)])
            if j < n:                                          # and mid-tread
                along.append([W(-w / 2 + c, (j - 0.5) * g, -j * R_ - c - dz),
                              W(w / 2 - c, (j - 0.5) * g, -j * R_ - c - dz)])
        out.append({"label": f"เหล็กพับตามขั้น {STEP_MAIN}", "bar": main, "shape": "พับตามลูกตั้ง-ลูกนอน",
                    "length": L_main, "count": len(mains), "paths": mains})
        out.append({"label": f"เหล็กตามแนวขั้น {STEP_BARS.split('@')[0]} (จมูกบันไดและกลางลูกนอน)", "bar": dist,
                    "shape": "ตรง", "length": w - 2 * c, "count": len(along), "paths": along})
    return out
