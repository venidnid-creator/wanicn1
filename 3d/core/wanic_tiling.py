# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""งานปูนทรายปรับระดับ ปูกระเบื้องพื้น บุกระเบื้องผนัง ห้องละชุด — the owner, 16 Dec «ในการสร้างอาคาร ทุกชนิด
ในโปรแกรม ทั้งการสร้างเอง หรือ สร้างด่วน ผมต้องการให้มีการเพิ่มวัสดุ ปูน + ปูกระเบื้อง และวัสดุที่เกี่ยวข้องกับการ
ปูกระเบื้อง ในห้องแต่ละห้อง ตามการใช้งาน โดยให้ผู้ใช้เลือกสีได้ และให้มี Boq ด้วย».

Every room of every floor (drawn by the user or built from a sample) gets, by its use
(:func:`wanic_catalog.finish_of`) or the user's own choice in the room dialog:

- ปูนทรายปรับระดับ 3 ซม. (9.1), 4 ซม. in the wet rooms (9.2, the fall to the floor drain), under a tile laid by
  the dry process; none under a recipe that carries its own levelling (… รวมปรับระดับ) or a ขัดมัน floor;
- the floor tile (กระเบื้อง + ปูนกาวซีเมนต์ + ยาแนว, the recipe's own items) in the user's colour, its joints
  drawn on it at the tile's size;
- กันซึม in the bathrooms (the floor and 0.30 m up the walls);
- the wall tiles of the wet rooms and the kitchen to their height, round the doors and under the windows.

The 3-D (kinds «screed», «floor_tile», «wall_tile») and the BOQ (:func:`quantities`) read the same rooms.
"""
from __future__ import annotations

SCREED_T = {"9.1": 0.03, "9.2": 0.04}
TILE_T = 0.010               # tile + adhesive
WALL_TILE_T = 0.008
LIFT = 0.003                 # the tile's face just above the slab's top (no flicker in the 3-D)
GROUT_W = 0.004
MAX_JOINTS = 60              # the joints drawn each way in one room, at most


def _grout(rgb):
    """The grout a little darker (light tiles) or lighter (dark tiles) than the tile."""
    lum = sum(rgb) / 3
    return tuple(min(max(c * 0.80 if lum > 0.45 else c + 0.22, 0.0), 1.0) for c in rgb)


def color_of(name):
    from core import wanic_catalog as CAT
    return CAT.FLOOR_COLORS.get(name) or CAT.FLOOR_COLORS["ครีม"]


def _cuts(E, rm, k):
    """{edge: [(a, b, sill, top)]} the openings on each inner edge of the room, along the edge."""
    from core import wanic_building as B
    x0, y0, x1, y1 = float(rm["x"]), float(rm["y"]), float(rm["x"]) + float(rm["w"]), float(rm["y"]) + float(rm["d"])
    out = {"front": [], "back": [], "left": [], "right": []}
    for op in E["openings"]:
        if op["floor"] != k:
            continue
        ox, oy = float(op["op"]["x"]), float(op["op"]["y"])
        if not B._on_edge(rm, ox, oy, tol=0.06):
            continue
        w = float(op["w"])
        sill = 0.0 if op["type"] != "window" else float(op.get("sill") or 0.0)
        top = sill + float(op.get("h") or 2.0) if op["type"] == "window" else float(op.get("h") or 2.0)
        if abs(oy - y0) < 0.06:
            out["front"].append((ox - w / 2, ox + w / 2, sill, top))
        elif abs(oy - y1) < 0.06:
            out["back"].append((ox - w / 2, ox + w / 2, sill, top))
        elif abs(ox - x0) < 0.06:
            out["left"].append((oy - w / 2, oy + w / 2, sill, top))
        elif abs(ox - x1) < 0.06:
            out["right"].append((oy - w / 2, oy + w / 2, sill, top))
    return out


def _pieces(lo, hi, cuts, h):
    """[(a, b, z0, z1)] the tiled pieces of a wall stretch lo..hi up to h, round its openings."""
    out = []
    xs = sorted({lo, hi} | {min(max(v, lo), hi) for a, b, _s, _t in cuts for v in (a, b)})
    for a, b in zip(xs, xs[1:]):
        if b - a < 1e-3:
            continue
        m = (a + b) / 2
        hit = [c for c in cuts if c[0] < m < c[1]]
        if not hit:
            out.append((a, b, 0.0, h))
            continue
        sill, top = hit[0][2], hit[0][3]
        if sill > 0.02:
            out.append((a, b, 0.0, min(sill, h)))
        if top < h - 0.02:
            out.append((a, b, top, h))
    return out


def _wall_joints(wb, axis, face, inward, lo, a, b, z0, z1, top, size, gr):
    """ร่องยาแนวผนัง (owner, 16 Dec «เพิ่มร่องยาแนวผนัง»): the joints of one tiled piece a..b × z0..z1 on the
    wall plane ``face``, on the tile grid laid from the room's corner ``lo`` and the floor ``top``, standing
    a hair proud of the tile face so they show."""
    if size < 0.1:                                  # a mosaic: its sheet reads as one face
        return
    f0, f1 = sorted((face, face + inward * 0.0008))
    n = 0
    v = lo + size * max(int((a - lo) / size), 0)
    while v < b - 0.02 and n < MAX_JOINTS:          # vertical joints
        if v > a + 0.02:
            if axis == "y":
                wb.box(v - GROUT_W / 2, v + GROUT_W / 2, f0, f1, z0, z1, gr)
            else:
                wb.box(f0, f1, v - GROUT_W / 2, v + GROUT_W / 2, z0, z1, gr)
            n += 1
        v += size
    n = 0
    z = top + size * max(int((z0 - top) / size), 0)
    while z < z1 - 0.02 and n < MAX_JOINTS:         # horizontal joints
        if z > z0 + 0.02:
            if axis == "y":
                wb.box(a, b, f0, f1, z - GROUT_W / 2, z + GROUT_W / 2, gr)
            else:
                wb.box(f0, f1, a, b, z - GROUT_W / 2, z + GROUT_W / 2, gr)
            n += 1
        z += size


def wall_sides(E, rm, k):
    """[(edge, along-from, along-to, axis, inner face, inward)] the room's four tiled wall planes."""
    from core import wanic_building as B
    x0, y0, x1, y1 = B.room_inner(E, rm, k)
    t = WALL_TILE_T
    return (("front", x0, x1, "y", y0 + t, +1), ("back", x0, x1, "y", y1 - t, -1),
            ("left", y0 + t, y1 - t, "x", x0 + t, +1), ("right", y0 + t, y1 - t, "x", x1 - t, -1))


def tile_height(E, fin) -> float:
    """The wall tiles' height in a room (under the ceiling's 0.30 m)."""
    return min(float(fin["tile_h"] or 0.0), E["H"] - 0.3)


def wall_tile_area(E, rm, k, fin=None) -> float:
    """m² of wall tile the model lays in a room (owner 25 Dec: the BOQ = the model): every wall round the
    clear room to the tiles' height, round the doors and under the windows."""
    from core import wanic_catalog as CAT
    fin = fin or CAT.finish_of(rm, None, E["settings"])
    th = tile_height(E, fin)
    if not fin["wall_tile"] or th <= 0:
        return 0.0
    cuts = _cuts(E, rm, k)
    return sum((b - a) * (z1 - z0) for edge, lo, hi, *_r in wall_sides(E, rm, k)
               for a, b, z0, z1 in _pieces(lo, hi, cuts[edge], th))


def members(E) -> list:
    """[(group, kind)] the screed, the floor tiles with their joints and the wall tiles of every room."""
    from core import wanic_building as B
    from core import wanic_catalog as CAT
    s = E["settings"]
    if not s.get("floor_tiles", True):
        return []
    out = []
    H = E["H"]
    holes = B.holes_by_floor(E)                    # ช่องบันได: no screed, no tiles over the stair well (owner 22 Dec)
    for e in B.room_slabs(E):
        rm, k = e["room"], e["floor"]
        fin = CAT.finish_of(rm, None, s)
        x0, y0, x1, y1 = B.room_inner(E, rm, k)
        if x1 - x0 < 0.2 or y1 - y0 < 0.2:
            continue
        top = k * H - float(e.get("drop") or 0.0)
        rname = rm.get("name") or "ห้อง"
        where = f"{rname} · {B._floor_name(k)}"
        sc = fin["screed"]
        t_s = SCREED_T.get(sc, 0.0)
        cut = [h for h in holes.get(k) or [] if h[0] < x1 and h[2] > x0 and h[1] < y1 and h[3] > y0]
        pieces = [p_ for p_ in (B.rect_minus((x0, y0, x1, y1), cut) if cut else [(x0, y0, x1, y1)])
                  if p_[2] - p_[0] > 0.02 and p_[3] - p_[1] > 0.02]
        if not pieces:
            continue
        if t_s:
            bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
            for px0, py0, px1, py1 in pieces:
                bx.box(px0, px1, py0, py1, top - TILE_T - t_s + LIFT, top - TILE_T + LIFT, {"color": (0.70, 0.69, 0.66)})
            g = bx.group(f"ปูนทรายปรับระดับ {t_s * 100:.0f} ซม. · {where}", "structure", "screed",
                         "ปูนทรายปรับระดับ", "IfcCovering")
            if g is not None:
                g.ext[B.EXT_KEY]["info"] = [["ชนิด", f"ปูนทรายรองพื้น หนา {t_s * 100:.0f} ซม. (สูตร {sc})"],
                                            ["ห้อง", rname], ["พื้นที่", f"{sum((q[2] - q[0]) * (q[3] - q[1]) for q in pieces):.2f} ตร.ม."]]
                out.append((g, "screed"))
        code = fin["floor"]
        rgb = color_of(fin["floor_color"])
        bx = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        for px0, py0, px1, py1 in pieces:
            bx.box(px0, px1, py0, py1, top - TILE_T + LIFT, top + LIFT, {"color": rgb})
        size = CAT.tile_size(code)
        if size >= 0.1:                                # the joints, from the room's corner, on each piece
            gr = {"color": _grout(rgb)}
            for px0, py0, px1, py1 in pieces:
                for ax, lo, hi, a, b in (("x", px0, px1, py0, py1), ("y", py0, py1, px0, px1)):
                    org = x0 if ax == "x" else y0
                    i = max(int((lo - org) / size), 0)
                    m_ = 0
                    while m_ < MAX_JOINTS:
                        i += 1
                        v = org + i * size
                        if v >= hi - 0.02:
                            break
                        if v <= lo + 0.02:
                            continue
                        m_ += 1
                        if ax == "x":
                            bx.box(v - GROUT_W / 2, v + GROUT_W / 2, a, b, top + LIFT, top + LIFT + 0.0008, gr)
                        else:
                            bx.box(a, b, v - GROUT_W / 2, v + GROUT_W / 2, top + LIFT, top + LIFT + 0.0008, gr)
        from core import wanic_recipes2569 as RC
        rc = RC.find(code) or {}
        g = bx.group(f"{rc.get('name', code)[:60]} สี{fin['floor_color']} · {where}", "structure", "floor_tile",
                     "กระเบื้องพื้น", "IfcCovering")
        if g is not None:
            g.ext[B.EXT_KEY]["info"] = [["ชนิด", rc.get("name", code)], ["สี", fin["floor_color"]],
                                        ["ห้อง", rname], ["พื้นที่", f"{sum((q[2] - q[0]) * (q[3] - q[1]) for q in pieces):.2f} ตร.ม."],
                                        ["รายการ BOQ", "หมวด 10 งานพื้น"]]
            out.append((g, "floor_tile"))
        # the wall tiles round the room, to their height, round the doors and under the windows
        th = float(fin["tile_h"] or 0.0)
        if fin["wall_tile"] and th > 0:
            th = tile_height(E, fin)
            wc = {"color": color_of(fin["wall_color"])}
            cuts = _cuts(E, rm, k)
            wb = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
            t = WALL_TILE_T
            wsize = CAT.tile_size(fin["wall_tile"])
            wg = {"color": _grout(wc["color"])}
            # (edge, along-from, along-to, the tile's wall plane: fixed axis, inner face, the face's step inward)
            sides = wall_sides(E, rm, k)
            tiled = 0.0
            for edge, lo, hi, axis, face, inward in sides:
                back = face - inward * t
                for a, b, z0, z1 in _pieces(lo, hi, cuts[edge], th):
                    tiled += (b - a) * (z1 - z0)
                    f0, f1 = sorted((back, face))
                    if axis == "y":
                        wb.box(a, b, f0, f1, top + z0, top + z1, wc)
                    else:
                        wb.box(f0, f1, a, b, top + z0, top + z1, wc)
                    _wall_joints(wb, axis, face, inward, lo, a, b, top + z0, top + z1, top, wsize, wg)
            rw = RC.find(fin["wall_tile"]) or {}
            g = wb.group(f"{rw.get('name', fin['wall_tile'])[:60]} สี{fin['wall_color']} · {where}", "structure",
                         "wall_tile", "กระเบื้องผนัง", "IfcCovering")
            if g is not None:
                g.ext[B.EXT_KEY]["info"] = [["ชนิด", rw.get("name", fin["wall_tile"])], ["สี", fin["wall_color"]],
                                            ["ห้อง", rname], ["สูง", f"{th:.2f} ม."],
                                            ["พื้นที่", f"{tiled:.2f} ตร.ม."], ["รายการ BOQ", "หมวด 9 งานผนัง"]]
                out.append((g, "wall_tile"))
    return out


def quantities(E, default_floor=None, holes=None) -> dict:
    """{"floor": {(recipe, colour): m²}, "screed": {recipe: m²}, "waterproof": m², "rooms": n} of the
    building — the area between the plastered walls less the holes (stair wells)."""
    from core import wanic_building as B
    from core import wanic_catalog as CAT
    s = E["settings"]
    floor, screed, wp = {}, {}, 0.0
    for e in B.room_slabs(E):
        rm = e["room"]
        fin = CAT.finish_of(rm, default_floor, s)
        # the clear room between the plastered faces, as the model's tiles (owner 25 Dec): an outside wall
        # flush with the columns' outer face leaves the room its full width on that side
        x0, y0, x1, y1 = B.room_inner(E, rm, e["floor"])
        a = max(x1 - x0, 0.0) * max(y1 - y0, 0.0)
        if holes:
            a = max(a - B.hole_area((rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]),
                                    holes.get(e["floor"]) or []), 0.0)
        key = (fin["floor"], fin["floor_color"])
        floor[key] = floor.get(key, 0.0) + a
        if fin["screed"]:
            screed[fin["screed"]] = screed.get(fin["screed"], 0.0) + a
        if fin["waterproof"]:
            per = 2 * (max(x1 - x0, 0.0) + max(y1 - y0, 0.0))
            wp += a + per * CAT.WATERPROOF_UP
    return {"floor": floor, "screed": screed, "waterproof": wp}


def materials_text(code, area) -> str:
    """The recipe's own materials for ``area`` m² — what the BOQ line holds (กระเบื้อง, ปูนกาว, ยาแนว …)."""
    from core import wanic_recipes2569 as RC
    rc = RC.find(code) or {}
    parts = []
    for it in rc.get("items", []):
        if it["name"].startswith("น้ำ"):
            continue
        q = float(it["qty"]) * area
        txt = f"{it['name']} {q:,.2f} {it['unit']}"
        if it["unit"] == "กก." and ("ปูนกาว" in it["name"] or "ซีเมนต์" in it["name"]) and q >= 20:
            txt += f" (~{q / (20.0 if 'ปูนกาว' in it['name'] else 50.0):.0f} ถุง)"
        parts.append(txt)
    return " · ".join(parts)
