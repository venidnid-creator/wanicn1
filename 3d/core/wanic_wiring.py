"""งานเดินสายไฟร้อยท่อเดินลอย (owner, 2 Dec: «การเดินสายไฟ ให้เดินร้อยท่อ ปลั๊ก สวิตช์ ให้เรียบร้อย
พร้อมกับตู้คอนซูมเมอร์ คุณออกแบบมาได้เลย» … «ไม่เจาะผนัง»).

Every wire runs in surface conduit — nothing is chased into a wall:

* ท่อเมน: from the top of the consumer unit up into the ceiling void, straight (two legs, along the
  grid) to the point of each room's wall nearest the unit, and down through the ceiling board to
  the room's trunk; to an upper floor it rises on the wall face by the unit and through a sleeve
  in the slab.
* ท่อร้อยสายรอบห้อง (trunk): along the wall faces 5 cm under the ceiling, only as far round the room
  as its devices need, clipped every metre.
* ท่อลง: straight down the wall face from the trunk to the top of each surface box (บ็อกลอย) of a
  switch, an outlet, the water heater.
* ท่อไปดวงโคม: from the trunk up the wall to the ceiling and straight across it to the lamp.

One function measures it all (:func:`layout`): the 3-D draws its segments and the BOQ bills its
lengths and counts — the conduit in the model is the conduit in the bill.
"""
from __future__ import annotations

import math

R = 0.009              # EMT ½" outside Ø 17.9 mm
OFF = R + 0.004        # its centre off the wall face (the saddle)
UNDER = 0.05           # the trunk's centre this far under the ceiling
VOID = 0.06            # the main conduit this far above the ceiling board
CLIP_EVERY = 1.0       # m — a saddle each metre and each side of a bend (วสท.)
JBOX = 0.10            # กล่องพักสาย 4"×4" (10×10×5 ซม.)
CONDUIT = "ท่อร้อยสายไฟ EMT ½\" (เดินลอย ยึดกิ๊บ)"
COLOR = (0.70, 0.72, 0.75)
# จุดต่อ (owner 10 Dec «เพิ่มเติมงานระบบไฟฟ้า และจุดต่อ»): every lamp hangs from an octagon box on the
# ceiling fed by a short flexible conduit, every branch off the trunk sits in a 4"×4" junction box, the
# consumer unit's home runs rise in a wireway, and every run is named by its circuit (LP-01-nn) as in the
# panel schedule (core.wanic_std_ee.circuits — one source for the EE sheets, the 3-D and the BOQ)
OCT = 0.05             # กล่องแปดเหลี่ยม 4" (รัศมี 5 ซม. ลึก 5 ซม.)
FLEX = 0.30            # ท่ออ่อน (Flexible Conduit) จากกล่องถึงดวงโคม
FLEX_R = 0.011
WIREWAY = (0.10, 0.05)  # รางเดินสาย (Wireway) 50×100 มม. — กว้างตามผนัง × ลึก
BOX_COLOR = (0.80, 0.81, 0.83)
FLEX_COLOR = (0.62, 0.63, 0.64)
PANEL = "LP-01"


def circuit_label(c) -> str:
    """«LP-01-03 เต้ารับ (8 จุด)» / «LP-01-05 เครื่องทำน้ำอุ่น ห้องน้ำ 1»."""
    room = f" {c['room']}" if c.get("room") else ""
    load = f" ({c['load']})" if c.get("load") and not room else ""
    return f"{PANEL}-{int(c['no']):02d} {c['name']}{room}{load}"


class _Circuits:
    """Hands out the panel's circuit numbers to the points in the order the rooms come (the same order
    and capacities as the EE sheets: 10 lamps / 8 outlets a circuit; a dedicated one each heater/AC)."""
    CAP = {"light": 10, "socket": 8}

    def __init__(self, E):
        from core import wanic_std_ee as EE
        try:
            self.cs = EE.circuits(E)["circuits"]
        except Exception:                                # noqa: BLE001 — wiring still drawn, unnamed
            self.cs = []
        self.pool = {k: [c["no"] for c in self.cs if c["kind"] == k] for k in self.CAP}
        self.at = {k: [0, 0] for k in self.CAP}
        self.used_ded: set = set()

    def take(self, kind) -> int:
        lst = self.pool.get(kind) or []
        if not lst:
            return 0
        i, u = self.at[kind]
        if u >= self.CAP[kind] and i < len(lst) - 1:
            i, u = i + 1, 0
        self.at[kind] = [i, u + 1]
        return lst[i]

    def dedicated(self, kind, room_name) -> int:
        for c in self.cs:
            if c["kind"] == kind and c["no"] not in self.used_ded and (c.get("room") or "") == room_name:
                self.used_ded.add(c["no"])
                return c["no"]
        return 0


def _loop(x0, y0, x1, y1):
    """The room's inner faces as one loop, counter-clockwise: [(start, end, normal into the room)]."""
    return [((x0, y0), (x1, y0), (0.0, 1.0)), ((x1, y0), (x1, y1), (-1.0, 0.0)),
            ((x1, y1), (x0, y1), (0.0, -1.0)), ((x0, y1), (x0, y0), (1.0, 0.0))]


def _to_s(loop, p):
    """Plan point → its distance round the loop (the nearest face)."""
    best, s0 = None, 0.0
    for a, b, _n in loop:
        L = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        t = min(max((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, 0.0), L)
        q = (a[0] + ux * t, a[1] + uy * t)
        d = math.dist(p, q)
        if best is None or d < best[0] - 1e-9:
            best = (d, s0 + t)
        s0 += L
    return best[1]


def _at(loop, s):
    """Distance round the loop → (the conduit's centre point, the face normal)."""
    P = sum(math.dist(a, b) for a, b, _n in loop)
    s %= P
    for a, b, n in loop:
        L = math.dist(a, b)
        if s <= L + 1e-9:
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            return (a[0] + ux * s + n[0] * OFF, a[1] + uy * s + n[1] * OFF), n
        s -= L
    a, _b, n = loop[0]
    return (a[0] + n[0] * OFF, a[1] + n[1] * OFF), n


def _arc_pieces(loop, s0, s1):
    """The straight pieces of the trunk from s0 to s1 (s1 ≥ s0, may pass the corners)."""
    P = sum(math.dist(a, b) for a, b, _n in loop)
    out = []
    edges = []
    acc = 0.0
    for a, b, n in loop:
        L = math.dist(a, b)
        edges.append((acc, acc + L))
        acc += L
    lap = 0.0
    while s0 < s1 - 1e-9:
        for e0, e1 in edges:
            lo, hi = max(s0, e0 + lap), min(s1, e1 + lap)
            if hi > lo + 1e-9:
                out.append((lo, hi))
        lap += P
        if lap > s1:
            break
    return out


def _merge(iv):
    iv = sorted(iv)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _indoor_path(E, k, a, b) -> list:
    """[(x, y)] from ``a`` to ``b`` in plan, every leg along x or y and inside the rooms of floor ``k``:
    straight (x then y, or y then x) when that stays indoors, else room to room through the middles
    of the walls they share."""
    rects = [(float(r["x"]), float(r["y"]), float(r["x"]) + float(r["w"]), float(r["y"]) + float(r["d"]))
             for r in (E["floors"][k]["rooms"] if k < len(E["floors"]) else [])]
    tol = 0.05

    def inside(x, y):
        return any(r[0] - tol <= x <= r[2] + tol and r[1] - tol <= y <= r[3] + tol for r in rects)

    def leg_in(p, q):
        n = max(2, int(math.dist(p, q) / 0.25) + 1)
        return all(inside(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n + 1))

    def manhattan(p, q):
        for c in ((q[0], p[1]), (p[0], q[1])):
            if leg_in(p, c) and leg_in(c, q):
                return [p, c, q]
        return None
    if not rects:
        return [a, (b[0], a[1]), b]
    m = manhattan(a, b)
    if m:
        return m

    def room_of(p):
        return next((i for i, r in enumerate(rects)
                     if r[0] - tol <= p[0] <= r[2] + tol and r[1] - tol <= p[1] <= r[3] + tol), None)

    def shared(i, j):
        r, s = rects[i], rects[j]
        if abs(r[2] - s[0]) < tol or abs(s[2] - r[0]) < tol:
            x = r[2] if abs(r[2] - s[0]) < tol else r[0]
            lo, hi = max(r[1], s[1]), min(r[3], s[3])
            return (x, (lo + hi) / 2) if hi - lo > 0.3 else None
        if abs(r[3] - s[1]) < tol or abs(s[3] - r[1]) < tol:
            y = r[3] if abs(r[3] - s[1]) < tol else r[1]
            lo, hi = max(r[0], s[0]), min(r[2], s[2])
            return ((lo + hi) / 2, y) if hi - lo > 0.3 else None
        return None
    i0, i1 = room_of(a), room_of(b)
    if i0 is None or i1 is None:
        return [a, (b[0], a[1]), b]
    prev, todo = {i0: None}, [i0]
    while todo:
        i = todo.pop(0)
        if i == i1:
            break
        for j in range(len(rects)):
            if j not in prev and shared(i, j):
                prev[j] = i
                todo.append(j)
    if i1 not in prev:
        return [a, (b[0], a[1]), b]
    chain = [i1]
    while prev[chain[-1]] is not None:
        chain.append(prev[chain[-1]])
    chain.reverse()
    pts = [a] + [shared(i, j) for i, j in zip(chain, chain[1:])] + [b]
    out = [a]
    for p, q in zip(pts, pts[1:]):
        c = (q[0], p[1]) if abs(p[1] - q[1]) > 1e-9 and abs(p[0] - q[0]) > 1e-9 else None
        # within one room any x-then-y path stays in it; the joints sit on its walls
        if c is not None and not (leg_in(p, c) and leg_in(c, q)):
            c = (p[0], q[1])
        if c is not None:
            out.append(c)
        out.append(q)
    return out


def _empty() -> dict:
    return {"segs": [], "jboxes": [], "length": 0.0, "light_m": 0.0, "power_m": 0.0, "clips": 0,
            "rooms": {}, "tags": [], "lampboxes": [], "flex": [], "flex_m": 0.0, "wireway": None,
            "wireway_m": 0.0, "circuits": []}


def layout(data, E=None) -> dict:
    """The whole wiring: {"segs": [(p, q, room name, use)], "jboxes": [(x, y, z, nx, ny, room)],
    "length": m of conduit, "light_m", "power_m" (conduit carrying each circuit kind), "clips",
    "rooms": {name: m}} — p, q 3-D points of straight conduit pieces."""
    from core import wanic_building as B
    from core import wanic_mep as M
    E = E or B.elements(data)
    s = E["settings"]
    if not s.get("mep", True) or not E["n"]:
        return _empty()
    H = E["H"]
    rooms = M.plan(data, E)
    spot = M.panel_spot(E, rooms)
    segs, jbs = [], []
    tags = []                    # circuit number of each seg (0 = trunk/main shared by several)
    lampbox, flex, tees = [], [], []
    CC = _Circuits(E)
    light_m = power_m = 0.0
    per_room: dict = {}
    if not spot:
        return _empty()
    prec = spot["rec"]
    px, py = spot["x"], spot["y"] + OFF
    ptop = spot["z"] + 0.40
    zvoid0 = B.soffit_z(E, prec["room"], prec["floor"]) + VOID
    for rec in rooms:
        rm, k = rec["room"], rec["floor"]
        name = f"{rm.get('name') or 'ห้อง'} ชั้น {k + 1}"
        x0, y0, x1, y1 = B.room_inner(E, rm, k)
        if x1 - x0 < 0.3 or y1 - y0 < 0.3:
            continue
        loop = _loop(x0, y0, x1, y1)
        zc = B.soffit_z(E, rm, k) - 0.009
        zt = zc - UNDER
        # a side with no wall (a porch): the conduit there is fixed to the ceiling / the beam's soffit
        # and drops down the column faces — never along open air (owner, 2 Dec)
        mids = [((x0 + x1) / 2, float(rm["y"])), ((x0 + x1) / 2, float(rm["y"]) + float(rm["d"])),
                (float(rm["x"]), (y0 + y1) / 2), (float(rm["x"]) + float(rm["w"]), (y0 + y1) / 2)]
        if not all(M.has_wall(E, k, mx_, my_) for mx_, my_ in mids):
            zt = zc - R
        here, here_t = [], []

        def add(p, q, use, circ=0):
            here.append((p, q, name, use))
            here_t.append(circ)
        # the points the trunk must reach: (s, what, data)
        need = []
        for dv in M.room_devices(E, rec):
            need.append((_to_s(loop, dv["p"]), dv["kind"], dv["box"][5] if dv["box"][5] > dv["box"][2]
                         else dv["box"][2]))
        if rec["kind"] == "wet" and rec.get("heater"):
            need.append((_to_s(loop, (x1 - 0.175, y1)), "heater", k * H + M.H_HEATER + 0.35))
        lamps = M.lamp_points(E, rec)
        for lp in lamps:
            need.append((_to_s(loop, lp), "lamp", lp))
        if not need:
            continue
        # the circuit of each point (lamps first: the room's switch is on its lamps' circuit)
        rname = rm.get("name") or ""
        circ_of = {}
        for i_, (s_, kind, _x) in enumerate(need):
            if kind == "lamp":
                circ_of[i_] = CC.take("light")
        room_light = next(iter(circ_of.values()), 0)
        for i_, (s_, kind, _x) in enumerate(need):
            if kind == "switch":
                circ_of[i_] = room_light or CC.take("light")
            elif kind == "heater":
                circ_of[i_] = CC.dedicated("heater", rname)
            elif kind != "lamp":
                circ_of[i_] = CC.take("socket")
        # where the main conduit comes in
        if rec is prec:
            s_in = _to_s(loop, (spot["x"], spot["y"]))
        else:
            s_in = _to_s(loop, (spot["x"], spot["y"]) if k == prec["floor"] else (px, py))
        P = 2 * ((x1 - x0) + (y1 - y0))
        trunk_light, trunk_power = [], []
        for s_, kind, extra in need:
            fwd = (s_ - s_in) % P
            iv = (s_in, s_in + fwd) if fwd <= P - fwd else (s_, s_ + (P - fwd))
            (trunk_light if kind in ("lamp", "switch") else trunk_power).append(iv)
        trunk = _merge(trunk_light + trunk_power)
        for a_, b_ in trunk:
            for lo, hi in _arc_pieces(loop, a_, b_):
                (p0, _n0), (p1, _n1) = _at(loop, lo + 1e-7), _at(loop, hi - 1e-7)
                add((p0[0], p0[1], zt), (p1[0], p1[1], zt), "trunk")
        for iv_list, which in ((trunk_light, "light"), (trunk_power, "power")):
            m = sum(b - a for a, b in _merge(iv_list))
            if which == "light":
                light_m += m
            else:
                power_m += m
        # drops and lamp feeds
        for i_, (s_, kind, extra) in enumerate(need):
            (qx, qy), n = _at(loop, s_)
            cn = circ_of.get(i_, 0)
            if kind == "lamp":
                lx, ly = extra
                zl = zc - R
                if abs(n[0]) > 0.5:
                    pts = [(qx, qy, zt), (qx, qy, zl), (lx, qy, zl), (lx, ly, zl)]
                else:
                    pts = [(qx, qy, zt), (qx, qy, zl), (qx, ly, zl), (lx, ly, zl)]
                pts = [p for i2, p in enumerate(pts) if i2 == 0 or math.dist(p, pts[i2 - 1]) > 1e-3]
                # the conduit stops at an octagon box FLEX short of the lamp; a flexible conduit goes on
                legs = list(zip(pts, pts[1:]))
                a_, b_ = legs[-1]
                L_ = math.dist(a_, b_)
                if L_ > FLEX + OCT + 0.02 and abs(a_[2] - b_[2]) < 1e-6:
                    t_ = (L_ - FLEX) / L_
                    bx_ = (a_[0] + (b_[0] - a_[0]) * t_, a_[1] + (b_[1] - a_[1]) * t_, zl)
                    legs[-1] = (a_, bx_)
                    flex.append((bx_, b_, cn, name))
                else:
                    bx_ = b_
                for p_, q_ in legs:
                    add(p_, q_, "lamp", cn)
                lampbox.append((bx_[0], bx_[1], zc, cn, name))
                tees.append((qx, qy, zt, n[0], n[1], name))     # the branch off the trunk: a junction box
                light_m += sum(math.dist(p_, q_) for p_, q_ in zip(pts, pts[1:]))
                continue
            top = float(extra)
            if zt - top > 0.02:
                add((qx, qy, zt), (qx, qy, top), kind, cn)
                if kind == "switch":
                    light_m += zt - top
                else:
                    power_m += zt - top
            jbs.append((qx, qy, zt, n[0], n[1], name))
        # the main conduit from the unit
        (ex, ey), _n = _at(loop, s_in)
        if rec is prec:
            add((px, py, ptop), (px, py, zt), "main")
            main = zt - ptop
        else:
            zv = zvoid0 if k == prec["floor"] else B.soffit_z(E, rm, k) + VOID
            z_from = zvoid0
            main = 0.0
            pts = [(px, py, ptop), (px, py, z_from)]
            if k != prec["floor"]:
                pts.append((px, py, zv))
            # in the ceiling void through the rooms — never across open air (an L or U building's
            # courtyard, owner 8 Dec «สายอะไรก็ไม่รู้»)
            pts += [(x_, y_, zv) for x_, y_ in _indoor_path(E, k, (px, py), (ex, ey))[1:]]
            pts += [(ex, ey, zt)]
            for p, q in zip(pts, pts[1:]):
                if math.dist(p, q) > 1e-6:
                    add(p, q, "main")
                    main += math.dist(p, q)
        light_m += main
        power_m += main
        segs += here
        tags += here_t
        per_room[name] = sum(math.dist(p, q) for p, q, _n, _u in here)
    # the unit's own drop is the panel room's main: drawn once (two rooms never share it)
    total = sum(math.dist(p, q) for p, q, _n, _u in segs)
    bends = sum(1 for (p, q, _n, _u), (p2, _q2, _n2, _u2) in zip(segs, segs[1:])
                if math.dist(q, p2) < 1e-6)
    clips = int(math.ceil(total / CLIP_EVERY)) + 2 * bends
    # tees on the same spot as a drop's box share it
    for t_ in tees:
        if not any(abs(t_[0] - j[0]) < 0.12 and abs(t_[1] - j[1]) < 0.12 and abs(t_[2] - j[2]) < 0.05
                   for j in jbs):
            jbs.append(t_)
    # the wireway: from the top of the consumer unit up to the ceiling of its room
    ww = None
    if prec is not None:
        z_top = B.soffit_z(E, prec["room"], prec["floor"])
        if z_top - ptop > 0.1:
            ww = (spot["x"], spot["y"], ptop, z_top)
    return {"segs": segs, "jboxes": jbs, "length": total, "light_m": light_m, "power_m": power_m,
            "clips": clips, "rooms": per_room, "panel": spot, "tags": tags, "lampboxes": lampbox,
            "flex": flex, "flex_m": sum(math.dist(p, q) for p, q, _c, _n in flex),
            "wireway": ww, "wireway_m": (ww[3] - ww[2]) if ww else 0.0, "circuits": CC.cs}


def _jbox(bx, x, y, z, nx, ny, attrs):
    """A 4"×4" surface junction box on the trunk, its lid facing the room, with the round knockouts
    (the conduit entries) on its top and bottom as in a real box."""
    hx = JBOX / 2 if abs(ny) > 0.5 else 0.025
    hy = JBOX / 2 if abs(nx) > 0.5 else 0.025
    bx.box(x - hx, x + hx, y - hy, y + hy, z - JBOX / 2, z + JBOX / 2, attrs)
    ko = {"color": (0.70, 0.71, 0.73)}
    for off in (-0.025, 0.025):
        kx, ky = (x + off, y) if abs(ny) > 0.5 else (x, y + off)
        bx.frustum(kx, ky, 0.011, 0.011, 0.011, 0.011, z + JBOX / 2, z + JBOX / 2 + 0.003, ko, n=10)
        bx.frustum(kx, ky, 0.011, 0.011, 0.011, 0.011, z - JBOX / 2 - 0.003, z - JBOX / 2, ko, n=10)


def _octbox(bx, x, y, zc, attrs):
    """An octagon ceiling box (4") on the ceiling face ``zc``: its knockouts around the rim."""
    bx.frustum(x, y, OCT, OCT, OCT, OCT, zc - 0.05, zc, attrs, n=8)
    ko = {"color": (0.70, 0.71, 0.73)}
    bx.frustum(x, y, 0.014, 0.014, 0.014, 0.014, zc - 0.053, zc - 0.05, ko, n=10)


def _flex(bx, p, q, attrs):
    """A flexible conduit from ``p`` to ``q`` (a straight horizontal or vertical run): ribbed — a ring
    every 2 cm."""
    L = math.dist(p, q)
    if L < 1e-3:
        return
    n = max(2, int(L / 0.02))
    for i in range(n):
        a = [p[j] + (q[j] - p[j]) * i / n for j in range(3)]
        b = [p[j] + (q[j] - p[j]) * (i + 1) / n for j in range(3)]
        r = FLEX_R if i % 2 == 0 else FLEX_R * 0.8
        bx.box(min(a[0], b[0]) - r, max(a[0], b[0]) + r, min(a[1], b[1]) - r, max(a[1], b[1]) + r,
               min(a[2], b[2]) - r, max(a[2], b[2]) + r, attrs)


def members(data, E=None) -> list:
    """3-D, grouped as the panel schedule (Outliner: LP-01-01 แสงสว่าง …): one group per circuit (its
    drops, its feeds to the lamps, their octagon boxes and flexible conduits), the shared trunk round
    each room with its junction boxes, and the wireway over the consumer unit."""
    from core import wanic_building as B
    E = E or B.elements(data)
    lay = layout(data, E)
    if not lay["segs"]:
        return []
    out = []
    col = {"color": COLOR}
    boxc = {"color": BOX_COLOR}
    cs = {c["no"]: c for c in lay.get("circuits") or []}
    tags = lay.get("tags") or [0] * len(lay["segs"])
    by_room: dict = {}
    by_circ: dict = {}
    for (p, q, name, _use), cn in zip(lay["segs"], tags):
        if cn and cn in cs:
            by_circ.setdefault(cn, []).append((p, q))
        else:
            by_room.setdefault(name, []).append((p, q))

    def legs_into(bx, legs):
        for p, q in legs:
            bx.box(min(p[0], q[0]) - R, max(p[0], q[0]) + R, min(p[1], q[1]) - R, max(p[1], q[1]) + R,
                   min(p[2], q[2]) - R, max(p[2], q[2]) + R, col)

    for name, legs in by_room.items():
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        legs_into(bx, legs)
        nbox = 0
        for x, y, z, nx, ny, nm in lay["jboxes"]:
            if nm == name:
                _jbox(bx, x, y, z, nx, ny, boxc)
                nbox += 1
        L = sum(math.dist(p, q) for p, q in legs)
        g = bx.group(f"{PANEL} ท่อร้อยสายรอบห้อง EMT ½\" · {name} · {L:.1f} ม.", "structure", "conduit",
                     "ท่อร้อยสายไฟ", "IfcCableCarrierSegment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [
                ["ชนิด", "ท่อ EMT ½\" เดินลอยบนผิวผนัง/ฝ้า ยึดกิ๊บทุก 1.00 ม. — ไม่สกัดผนัง"],
                ["แนว", "รอบห้องใต้ฝ้า 5 ซม. (ท่อร่วมหลายวงจร) · ท่อเมนจากตู้ขึ้นเหนือฝ้าแล้วลงเข้าห้อง"],
                ["จุดต่อ", f"กล่องพักสาย 4\"×4\" {nbox} ใบ ที่ทุกจุดแยกลงสวิตช์/เต้ารับ/ไปดวงโคม"],
                ["สาย", "IEC 01 (THW) 1.5 ตร.มม. วงจรแสงสว่าง · 2.5 ตร.มม. วงจรเต้ารับ พร้อมสายดิน"],
                ["ยาว", f"{L:.2f} ม."], ["รายการ BOQ", "หมวด 12 งานไฟฟ้า"]]
            out.append((g, "conduit"))
    for cn in sorted(set(by_circ) | {b[3] for b in lay.get("lampboxes") or [] if b[3] in cs}):
        c = cs[cn]
        legs = by_circ.get(cn, [])
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        legs_into(bx, legs)
        nl = 0
        for x, y, zc, n_, _nm in lay.get("lampboxes") or []:
            if n_ == cn:
                _octbox(bx, x, y, zc, boxc)
                nl += 1
        fl = 0.0
        for p, q, n_, _nm in lay.get("flex") or []:
            if n_ == cn:
                _flex(bx, p, q, {"color": FLEX_COLOR})
                fl += math.dist(p, q)
        L = sum(math.dist(p, q) for p, q in legs)
        g = bx.group(f"{circuit_label(c)} · {L:.1f} ม.", "structure", "conduit", "ท่อร้อยสายไฟ",
                     "IfcCableCarrierSegment")
        if g is not None:
            rows = [["วงจร", f"{PANEL}-{cn:02d} {c['name']}" + (f" {c['room']}" if c.get("room") else "")],
                    ["เบรกเกอร์", c.get("breaker", "") + (" + RCBO 30 mA" if c.get("rcbo") else "")],
                    ["สาย", f"IEC 01 (THW) 2×{c.get('wire', 2.5):g} + G ตร.มม. ในท่อ Ø {c.get('conduit', 20)} มม."],
                    ["โหลด", f"{c.get('load', '')} · {c.get('va', 0):,} VA"],
                    ["ท่อลง/ไปดวงโคม", f"{L:.2f} ม."]]
            if nl:
                rows.append(["จุดต่อดวงโคม", f"กล่องแปดเหลี่ยม 4\" {nl} ใบ + ท่ออ่อน {fl:.2f} ม."])
            rows.append(["รายการ BOQ", "หมวด 12 งานไฟฟ้า"])
            g.ext[B.EXT_KEY]["info"] = rows
            out.append((g, "conduit"))
    ww = lay.get("wireway")
    if ww:
        x, y, z0, z1 = ww
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        w_, d_ = WIREWAY
        bx.box(x - w_ / 2, x + w_ / 2, y, y + d_, z0, z1, {"color": (0.86, 0.86, 0.85)})
        g = bx.group(f"{PANEL} รางเดินสาย (Wireway) 50×100 มม. · {z1 - z0:.2f} ม.", "structure", "conduit",
                     "ท่อร้อยสายไฟ", "IfcCableCarrierSegment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [
                ["ชนิด", "รางเดินสายเหล็กพ่นสี 50×100 มม. พร้อมฝาปิด ติดผนังเหนือตู้คอนซูมเมอร์"],
                ["หน้าที่", f"รวมสายวงจรย่อยทุกวงจร ({len(cs)} วงจร) จากตู้ขึ้นเหนือฝ้า"],
                ["ยาว", f"{z1 - z0:.2f} ม."], ["รายการ BOQ", "หมวด 12 งานไฟฟ้า"]]
            out.append((g, "conduit"))
    return out
