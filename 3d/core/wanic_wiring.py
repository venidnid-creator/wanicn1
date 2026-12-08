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


def layout(data, E=None) -> dict:
    """The whole wiring: {"segs": [(p, q, room name, use)], "jboxes": [(x, y, z, nx, ny, room)],
    "length": m of conduit, "light_m", "power_m" (conduit carrying each circuit kind), "clips",
    "rooms": {name: m}} — p, q 3-D points of straight conduit pieces."""
    from core import wanic_building as B
    from core import wanic_mep as M
    E = E or B.elements(data)
    s = E["settings"]
    if not s.get("mep", True) or not E["n"]:
        return {"segs": [], "jboxes": [], "length": 0.0, "light_m": 0.0, "power_m": 0.0, "clips": 0,
                "rooms": {}}
    H = E["H"]
    rooms = M.plan(data, E)
    spot = M.panel_spot(E, rooms)
    segs, jbs = [], []
    light_m = power_m = 0.0
    per_room: dict = {}
    if not spot:
        return {"segs": [], "jboxes": [], "length": 0.0, "light_m": 0.0, "power_m": 0.0, "clips": 0,
                "rooms": {}}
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
        here = []

        def add(p, q, use):
            here.append((p, q, name, use))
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
        for s_, kind, extra in need:
            (qx, qy), n = _at(loop, s_)
            if kind == "lamp":
                lx, ly = extra
                add((qx, qy, zt), (qx, qy, zc - R), "lamp")
                if abs(n[0]) > 0.5:
                    add((qx, qy, zc - R), (lx, qy, zc - R), "lamp")
                    if abs(ly - qy) > 1e-3:
                        add((lx, qy, zc - R), (lx, ly, zc - R), "lamp")
                    light_m += abs(lx - qx) + abs(ly - qy) + (zc - R - zt)
                else:
                    add((qx, qy, zc - R), (qx, ly, zc - R), "lamp")
                    if abs(lx - qx) > 1e-3:
                        add((qx, ly, zc - R), (lx, ly, zc - R), "lamp")
                    light_m += abs(ly - qy) + abs(lx - qx) + (zc - R - zt)
                continue
            top = float(extra)
            if zt - top > 0.02:
                add((qx, qy, zt), (qx, qy, top), kind)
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
        per_room[name] = sum(math.dist(p, q) for p, q, _n, _u in here)
    # the unit's own drop is the panel room's main: drawn once (two rooms never share it)
    total = sum(math.dist(p, q) for p, q, _n, _u in segs)
    bends = sum(1 for (p, q, _n, _u), (p2, _q2, _n2, _u2) in zip(segs, segs[1:])
                if math.dist(q, p2) < 1e-6)
    clips = int(math.ceil(total / CLIP_EVERY)) + 2 * bends
    return {"segs": segs, "jboxes": jbs, "length": total, "light_m": light_m, "power_m": power_m,
            "clips": clips, "rooms": per_room, "panel": spot}


def members(data, E=None) -> list:
    """3-D: one group of conduit per room (and the main runs), the junction boxes on the trunk."""
    from core import wanic_building as B
    E = E or B.elements(data)
    lay = layout(data, E)
    if not lay["segs"]:
        return []
    out = []
    by_room: dict = {}
    for p, q, name, _use in lay["segs"]:
        by_room.setdefault(name, []).append((p, q))
    col = {"color": COLOR}
    for name, legs in by_room.items():
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        for p, q in legs:
            bx.box(min(p[0], q[0]) - R, max(p[0], q[0]) + R, min(p[1], q[1]) - R, max(p[1], q[1]) + R,
                   min(p[2], q[2]) - R, max(p[2], q[2]) + R, col)
        for x, y, z, nx, ny, nm in lay["jboxes"]:
            if nm != name:
                continue
            hx = JBOX / 2 if abs(ny) > 0.5 else 0.025
            hy = JBOX / 2 if abs(nx) > 0.5 else 0.025
            bx.box(x - hx, x + hx, y - hy, y + hy, z - JBOX / 2, z + JBOX / 2, {"color": (0.80, 0.81, 0.83)})
        L = lay["rooms"].get(name, 0.0)
        g = bx.group(f"ท่อร้อยสายไฟ EMT ½\" เดินลอย · {name} · {L:.1f} ม.", "structure", "conduit",
                     "ท่อร้อยสายไฟ", "IfcCableCarrierSegment")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [
                ["ชนิด", "ท่อ EMT ½\" เดินลอยบนผิวผนัง/ฝ้า ยึดกิ๊บทุก 1.00 ม. — ไม่สกัดผนัง"],
                ["แนว", "รอบห้องใต้ฝ้า 5 ซม. · ลงตรงถึงบ็อกลอยสวิตช์/เต้ารับ · ไปดวงโคมบนฝ้า"],
                ["ท่อเมน", "จากตู้คอนซูมเมอร์ขึ้นเหนือฝ้า แล้วลงผ่านฝ้าเข้าห้อง"],
                ["สาย", "IEC 01 (THW) 1.5 ตร.มม. วงจรแสงสว่าง · 2.5 ตร.มม. วงจรเต้ารับ พร้อมสายดิน"],
                ["ยาว", f"{L:.2f} ม."], ["รายการ BOQ", "หมวด 12 งานไฟฟ้า"]]
            out.append((g, "conduit"))
    return out
