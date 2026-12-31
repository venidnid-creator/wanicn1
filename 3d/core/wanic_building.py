# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — "WANIC ออกแบบอาคาร": room plan → structure → roof.
"""From a plan of rectangular rooms (per floor) to a 3D reinforced-concrete
frame and a steel roof frame, ready for the takeoff.

Layout rules (simple, predictable, all editable afterwards):

- a column stands at every room corner of a floor (shared corners count
  once); a footing (F) and a stump (PC) carry each ground-floor column;
- beams run along every room edge, split at the columns on that edge:
  ground beams (GB) at ±0.00, floor beams (B) at upper levels, roof beams
  (RB) at the top;
- one slab per room (S1 on the ground, S2 above), walls optional, split
  around doors and windows; straight concrete stairs between floors;
- floors without rooms are skipped: the floors that have rooms stack up
  from the ground in order (a plan drawn on «ชั้น 3» alone is a one-storey
  building, never a roof floating over nothing);
- the roof follows the top floor's plan: the plan is covered by the fewest
  rectangles (overlapping where an L / T wing runs into the main block, so
  the slopes meet in valleys), each with a gable (จั่ว) or hip (ปั้นหยา)
  frame — ridge, hips, rafters, purlins, king posts — and a roof skin
  whose area the takeoff bills.

Member sizes are starting values only — nothing here designs or checks
structural strength; a civil engineer sets the real sizes.

Every generated group carries ``ext["wanic_building"] = {"part", "kind",
"mark"}`` so a rebuild replaces exactly what an earlier build made, and the
section record of :mod:`core.wanic_profiles` (resizable, true length).
"""
from __future__ import annotations

import math

from core import wanic_profiles as P

EXT_KEY = "wanic_building"
TAKEOFF_KEY = "wanic_takeoff"

ROOM_PRESETS = [
    ("ห้องนอน", 3.0, 3.0), ("ห้องนอนใหญ่", 4.0, 4.0),
    ("ห้องนั่งเล่น", 4.0, 4.0), ("ห้องครัว", 3.0, 3.0),
    ("ห้องน้ำ", 1.5, 2.0), ("ห้องเก็บของ", 2.0, 2.0),
    ("ระเบียง", 3.0, 1.5), ("ที่จอดรถ", 3.0, 5.5),
]

DEFAULT_SETTINGS = {
    "floor_h": 3.0, "grid": 0.5,
    "footing_w": 1.0, "footing_t": 0.3, "footing_depth": 1.5,
    # ระดับพื้นชั้น 1 สูงจากดินเดิม (ม.): ใต้คานคอดินเหลือช่องเดินท่อประปา
    # และท่อน้ำทิ้ง (ใต้ถุน) — ท่อไม่ฝังในคาน
    "floor_lift": 0.60, "grid_3d": True,
    "stump": 0.2, "col": 0.2,
    "gb_b": 0.2, "gb_h": 0.4, "b_b": 0.2, "b_h": 0.4,
    "rb_b": 0.2, "rb_h": 0.4, "slab_t": 0.10,
    "walls": True, "wall_t": 0.10,
    # ผนังภายใน: False = only the outer walls (an open hall / warehouse)
    "inner_walls": True,
    "roof": "hip", "pitch": 30.0, "overhang": 0.6, "carport_gap": 4.5,
    "rafter_sp": 1.0, "purlin_sp": 0.32,
    # แผงโซลาร์เซลล์บนหลังคา (คู่มือ 21 ขั้น ขั้นที่ 5: รวมเป็น Dead Load ของแป) กก./ตร.ม. ของหลังคา
    "solar_kg": 0.0,
    "ridge": "C 150×65×20×3.2", "hip": "C 150×65×20×3.2",
    "rafter": "C 150×65×20×3.2", "purlin": "C 75×45×15×2.3",
    "post": "C 100×50×20×2.3", "skin": True, "roof_mode": "plan",
    "door_w": 0.9, "door_h": 2.0, "win_w": 1.2, "win_h": 1.1,
    "users": 0,
    "win_sill": 0.9, "stair_w": 0.0, "riser_max": 0.18, "going": 0.25,
    "stair_t": 0.12, "fascia": True, "fascia_h": 0.20, "fascia_t": 0.025,
    "gutters": True,
    "band": 0.10, "tile": "R1", "tiles_m2": 0.0, "caps": True,
    "tile_color": "ตามวัสดุ", "tiles_3d": True,
    # wet rooms sit lower than the floor they open onto (water stays in)
    "wet_drop": 0.05,
    "slab_system": "cast",            # ระบบพื้น: cast in place / precast planks (owner, 1 Dec)
    "slab_bentup": "0",               # เหล็กคอม้า: "1" cranked bottom bars over the beams (owner's list)
    # eave soffit (ฝ้าชายคา): planks on a galvanised steel frame
    "soffit": True, "soffit_sp": 0.60,
    # walls (มยผ. 1301/1302, วสท.): masonry by สูตรวัสดุ หมวด 6, plaster
    # 1.5 ซม. each side (สูตร 7.2), exterior walls flush with the outer face
    # of the columns, interior walls on the grid line
    "ext_wall": "6.1", "int_wall": "6.1", "plaster_t": 0.015,
    "ext_plaster_t": 0.015, "plaster_3d": True, "wall_flush": True,
    "edge_bead": "steel", "edge_mortar": "site",          # จับเซี้ยม (owner, 16 Dec)
    # layers: every generated part on a layer of its own name ("name"),
    # one per type and size ("type"), per type and floor ("floor") or per
    # work category ("category"); "" leaves them on the default layer
    "layer_mode": "name",
    # doors and windows: three places per span (middle, 25 cm off either
    # column), window heads level with the door heads
    "head_h": 2.0, "slot_snap": True,
    # interior ceilings (ฝ้าภายใน): "cline" ยิปซัมฉาบเรียบ โครงซีลาย, "tbar",
    # "none"; wet rooms take fibre-cement on T-bar. Skirting / cornice on
    # request (ปุ่มบัวผนัง)
    "ceiling_type": "cline", "skirting": False, "skirting_type": "ceramic",
    "cornice": False,
    # services by the rooms (ไฟฟ้า ปรับอากาศ สุขาภิบาล ภายนอก)
    "mep": True,
    # roof frame by the tile maker and the usual steel-roof practice:
    # purlins at the tile's batten gauge (ระยะแป = ระยะซ้อนทับที่ผู้ผลิตกำหนด,
    # CPAC 32 ซม.), rafters at most the spacing the tile weight allows, a
    # steel wall plate (อะเส) on the ring beams and a tie beam (ขื่อ/คานรับดั้ง)
    # under every king post (ดั้ง)
    # the spacings set on the panel are the most allowed: a span that does
    # not divide is shared out evenly a little closer (1.00 → 0.98 …)
    "purlin_auto": False, "rafter_auto": False, "purlin_face": "ridge", "shed_drain": "back",
    # รั้วและประตูรั้วรอบที่ดิน (owner, 27 Nov — DPT house set A-24…A-26): none / steel / block
    "fence": "none", "fence_h": 2.0, "gate_w": 4.0, "fence_sp": 3.0,
    "wall_plate": True, "wallplate": "C 150×65×20×3.2",
    "tie_beams": True, "tiebeam": "C 150×65×20×3.2",
    # column-head plate (เพลทหัวเสา) for the wall plate / tie beams:
    # PL 200×200×9 มม. on 4 J-bolts DB12 cast 0.60 ม. into the column
    "head_plate": True,
    # struts (ตุ๊กตา) and braces (ค้ำยัน) of the king-post trusses
    "struts": True, "strut": "C 100×50×20×2.3", "hip_cap_out": 0.10,
    "truss": "kingpost", "manila_f": 0.5,
    # วางเดี่ยว / วางคู่ (two C back to back) for อกไก่ ตะเฆ่สัน ตะเฆ่ราง ดั้ง อะเส
    "dbl_ridge": False, "dbl_hip": False, "dbl_valley": False, "dbl_post": False,
    "dbl_wallplate": False,
    # ปิดหน้าจั่วด้วยแผ่น (owner, 2 Dec): a waterproof board on a steel frame closes each gable at the barge
    # line, front and back — then no brick infill up to the rafters
    "gable_clad": True,
    # outside: the walkway (ทางเท้า) from the outer face, the drain ring
    # (ท่อระบายน้ำ) this far out from the building
    "walk_w": 1.0, "drain_off": 1.5,
}

#: เพลทหัวเสา: กว้าง ยาว หนา (ม.), เหล็ก J-bolt (ขนาด, จำนวน, ฝังลึก ม., ขอ ม., โผล่ ม.)
HEAD_PLATE = {"b": 0.20, "t": 0.009, "bolt": "DB12", "n": 4, "embed": 0.60,
              "hook": 0.08, "stick": 0.05, "edge": 0.05}


def head_plate_kg() -> tuple:
    """(plate kg, J-bolt kg) of one column head."""
    hp = HEAD_PLATE
    plate = hp["b"] * hp["b"] * hp["t"] * 7850.0
    bolt = hp["n"] * (hp["embed"] + hp["hook"] + hp["stick"]) * 0.888
    return plate, bolt


#: เหล็กประกับหางปลา (the owner): flat steel plates welded both sides of a
#: rafter where it meets the wall plate, the hip or the ridge — it touches,
#: the plates hold it. Length along the rafter, height, thickness (m).
FISH_PLATE = (0.15, 0.12, 0.006)


def fish_joints(lines, s) -> list:
    """Where the fish plates go: [(x, y, z_mid, (ux, uy), side_half)] —
    every rafter over the wall plate, and every rafter end on a hip or the
    ridge (the plates just short of the hip / ridge face)."""
    out = []
    bw = _profile_width(s["rafter"])
    depth = lift_of(s)
    creases = [(a, b) for a, b in lines.get("hip") or []] + [(a, b) for a, b in lines.get("ridge") or []]
    for path in lines.get("rafter") or []:
        a, b = path[0], path[-1]
        L = math.dist(a[:2], b[:2])
        if L < 0.2:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        # over the wall plate
        for c, d in lines.get("plate") or []:
            t = _crossing(a, b, c, d)
            if t is None:
                continue
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            out.append((x, y, c[2] + 0.02, (ux, uy), bw / 2))
        # the end on a hip or the ridge
        ridges = [(c, d) for c, d in lines.get("ridge") or []]
        for end, sg in ((a, 1.0), (b, -1.0)):
            if any(_point_seg(end[:2], c[:2], d[:2]) < 0.03 for c, d in ridges):
                # the two rafters meet on the ridge's centre line (owner, 2 Dec «จันทันยังไม่ชนกัน จัดรูปให้
                # เข้ารูป»): one pair of plates across the joint, centred on it, on the webs
                key_ = (round(end[0], 3), round(end[1], 3))
                if not any((round(j[0], 3), round(j[1], 3)) == key_ and j[5] == "apex" for j in out if len(j) > 5):
                    out.append((end[0], end[1], end[2] - depth / 2, (ux, uy), bw / 2, "apex",
                                _verge_inside(path, end, lines)))
                continue
            on = any(_point_seg(end[:2], c[:2], d[:2]) < 0.03 for c, d in creases)
            if on:
                back = 0.06 + FISH_PLATE[0] / 2
                x, y = end[0] + ux * sg * back, end[1] + uy * sg * back
                z = end[2] + (b[2] - a[2]) / L * sg * back - depth / 2       # down the slope, mid-depth
                out.append((x, y, z, (ux, uy), bw / 2))
    return out


def _verge_inside(path, end, lines):
    """For the last rafter of a gable (it lies on a verge): the side (+1 / -1 of its left normal) the roof
    is on, so its ridge plates go on the inner web only and never show on the gable face (owner, 3 Dec
    «ให้วัสดุถูกที่สวยงาม»); None for any other rafter (plates both sides)."""
    a, b = path[0], path[-1]
    if not any(_point_seg(a[:2], c[:2], d[:2]) < 0.03 and _point_seg(b[:2], c[:2], d[:2]) < 0.03
               for c, d in lines.get("barge") or []):
        return None
    L = math.dist(a[:2], b[:2]) or 1.0
    nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
    for c, d in lines.get("ridge") or []:
        for p, q in ((c, d), (d, c)):
            if math.dist(p[:2], end[:2]) < 0.05:
                dot = nx * (q[0] - p[0]) + ny * (q[1] - p[1])
                if abs(dot) > 1e-6:
                    return 1.0 if dot > 0 else -1.0
    return None


def _point_seg(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


def fish_plate_pieces(joints) -> list:
    """[(length, height)] every plate the model lays (owner 25 Dec: the BOQ weighs these same plates): two a
    joint, one where only one side is open; a ridge plate spans both rafters (2 × long, 4 cm higher)."""
    lp, hp, _tp = FISH_PLATE
    out = []
    for j in joints:
        apex = len(j) > 5 and j[5] == "apex"
        inside = j[6] if len(j) > 6 else None
        size = (2 * lp, hp + 0.04) if apex else (lp, hp)
        out += [size] * (1 if inside is not None else 2)
    return out


def fish_plates_kg(joints) -> float:
    return sum(L_ * H_ * FISH_PLATE[2] * 7850.0 for L_, H_ in fish_plate_pieces(joints))


def fish_plates(lines, s):
    """The fish plates as one group (two plates a joint) and the joint count."""
    joints = fish_joints(lines, s)
    if not joints:
        return None, 0
    lp, hp, tp = FISH_PLATE
    steel = _paint("metal")
    bx = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    for j in joints:
        x, y, z, (ux, uy), half = j[:5]
        apex = len(j) > 5 and j[5] == "apex"
        bx.p0, bx.u, bx.n = (x, y), (ux, uy), (-uy, ux)          # this joint's frame
        L_, H_ = (2 * lp, hp + 0.04) if apex else (lp, hp)        # the ridge plate spans both rafters
        inside = j[6] if len(j) > 6 else None
        for side in ((1.0, -1.0) if inside is None else (inside,)):
            d0, d1 = sorted((side * half, side * (half + tp)))
            bx.box(-L_ / 2, L_ / 2, d0, d1, z - H_ / 2, z + H_ / 2, steel)
    g = bx.group(f"เหล็กประกับหางปลา PL {lp * 1000:.0f}×{hp * 1000:.0f}×{tp * 1000:.0f} มม. · {len(joints)} จุด",
                 "roof", "fishplate", "เหล็กประกับหางปลา", "IfcPlate")
    if g is not None:
        g.ext[EXT_KEY]["info"] = [["ชนิด", "เหล็กแผ่นประกับ 2 ข้าง เชื่อมยึดจันทันกับอะเส / ตะเฆ่ / อกไก่"],
                                  ["จำนวน", f"{len(joints)} จุด · {len(fish_plate_pieces(joints))} แผ่น"],
                                  ["น้ำหนัก", f"{fish_plates_kg(joints):.2f} กก."]]
    return g, len(joints)


#: เพลทหัวดั้ง (owner 20 Dec «ให้มีแผ่นเพลทหัวเสาด้านบน เพื่อรองรับการเชื่อมจันทัน และให้มีเหล็กหางปลายึด»):
#: a plate on each steel post's head for the ridge and the rafters to be welded on, and a fish plate
#: either side of the head over the joint — width, thickness of the cap; the fish plates as FISH_PLATE
POST_CAP = (0.15, 0.006)


def post_cap_kg() -> float:
    """One post head: the cap plate and its two fish plates (kg)."""
    b, t = POST_CAP
    return b * b * t * 7850.0 + fish_plate_kg()


def post_heads(lines) -> list:
    """(x, y, z_top, width of the post across) of every roof post (ดั้ง) at least 0.10 m tall."""
    out = []
    for path in lines.get("post") or []:
        if not path or len(path) < 2:
            continue
        a, b = path[0], path[-1]
        top = a if a[2] > b[2] else b
        if abs(a[2] - b[2]) >= 0.10:
            out.append((top[0], top[1], top[2]))
    return out


def post_caps(lines, s):
    """The cap plates and fish plates on the posts' heads as one group, and how many heads."""
    heads = post_heads(lines)
    if not heads:
        return None, 0
    b, t = POST_CAP
    lp, hp, tp = FISH_PLATE
    half = _dim(s.get("post", s.get("ridge", "C 100×50×20×2.3")), "B") / 2 + 0.002
    steel = _paint("metal")
    bx = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    for x, y, z in heads:
        bx.p0 = (x, y)
        bx.box(-b / 2, b / 2, -b / 2, b / 2, z - t, z, steel)                   # the cap under the ridge
        for side in (-1.0, 1.0):                                                 # เหล็กหางปลา both sides
            d0, d1 = sorted((side * half, side * (half + tp)))
            bx.box(-lp / 2, lp / 2, d0, d1, z - hp * 0.6, z + hp * 0.4, steel)
    g = bx.group(f"เพลทหัวดั้ง PL {b * 1000:.0f}×{b * 1000:.0f}×{t * 1000:.0f} มม. + เหล็กหางปลา · {len(heads)} จุด",
                 "roof", "postcap", "เพลทหัวดั้ง", "IfcPlate")
    if g is not None:
        g.ext[EXT_KEY]["info"] = [["ชนิด", "เพลทหัวดั้ง รองรับการเชื่อมอกไก่และจันทัน + เหล็กประกับหางปลา 2 ข้าง"],
                                  ["แผ่นเหล็ก", f"{b * 1000:.0f}×{b * 1000:.0f}×{t * 1000:.0f} มม."],
                                  ["เหล็กหางปลา", f"PL {lp * 1000:.0f}×{hp * 1000:.0f}×{tp * 1000:.0f} มม. × 2 แผ่น"],
                                  ["จำนวน", f"{len(heads)} จุด ({post_cap_kg():.2f} กก./จุด)"],
                                  ["รายการ BOQ", "หมวด 5 งานโครงสร้างเหล็ก"]]
    return g, len(heads)


def fish_plate_kg() -> float:
    lp, hp, tp = FISH_PLATE
    return 2 * lp * hp * tp * 7850.0


def plate_bolts(data, lines) -> list:
    """The J-bolts holding the wall plate (อะเส) down to the ring beam between the column heads, where the
    calc (:func:`wanic_calc.plate_anchor`) found the column spacing too wide for the wind's lift: points
    (x, y, z) along the plate at the anchor spacing, none on a column head. The 3-D model and the BOQ both
    take them from here."""
    if not lines.get("plate"):
        return []
    from core import wanic_calc as C
    pa = C.plate_anchor(data)
    if not pa or not pa["extra"]:
        return []
    sp = pa["sp"]
    heads = [(h[0], h[1]) for h in lines.get("heads") or []]
    out, seen = [], set()
    for seg in lines["plate"]:
        (x0, y0, z0), (x1, y1, _z1) = seg[0], seg[-1]
        L = math.hypot(x1 - x0, y1 - y0)
        n = int(L / sp + 1e-6)
        for i in range(1, n + 1):
            t = min(i * sp / L, 1.0) if L else 0.0
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            if any(math.hypot(x - hx, y - hy) < 0.3 for hx, hy in heads):
                continue
            key = (round(x, 2), round(y, 2))
            if key not in seen:
                seen.add(key)
                out.append((x, y, z0))
    return out


def plate_bolt(x, y, z):
    """One J-bolt through the wall plate's flange into the ring beam (the plate's underside at ``z``)."""
    from core import wanic_calc as C
    pb = C.PLATE_BOLT
    bx = _Boxes((x, y), (1.0, 0.0), z)
    r = 0.006
    steel = _paint("metal")
    bx.box(-r, r, -r, r, -pb["embed"], pb["stick"], steel)
    bx.box(-pb["hook"], r, -r, r, -pb["embed"], -pb["embed"] + 2 * r, steel)
    g = bx.group(f"J-bolt ยึดอะเส {pb['bolt']}", "roof", "headplate", "J-bolt ยึดอะเส", "IfcMechanicalFastener")
    if g is not None:
        g.ext[EXT_KEY]["info"] = [["ชนิด", "J-bolt ยึดอะเสกับคานรับหลังคา ค.ส.ล. ระหว่างหัวเสา (กันแรงยกจากลม)"],
                                  ["เหล็ก", f"{pb['bolt']} ฝังคาน {pb['embed']:.2f} ม. งอขอ {pb['hook'] * 100:.0f} ซม."],
                                  ["ตำแหน่ง", f"x {x:.2f} y {y:.2f} ระดับ {z:.2f} ม."]]
    return g


def head_plate(x, y, z):
    """A column-head plate and its four J-bolts at the column (x, y), the
    plate's top at ``z`` (the top of the ring beam)."""
    hp = HEAD_PLATE
    bx = _Boxes((x, y), (1.0, 0.0), z)
    b, t, r = hp["b"] / 2, hp["t"], 0.006
    steel = _paint("metal")
    bx.box(-b, b, -b, b, -t, 0.0, steel)
    e = b - hp["edge"]
    for sx in (-e, e):
        for sy in (-e, e):
            bx.box(sx - r, sx + r, sy - r, sy + r, -hp["embed"], hp["stick"], steel)
            # the J: a hook turned in towards the column centre
            hx = -hp["hook"] if sx > 0 else hp["hook"]
            lo, hi = sorted((sx, sx + hx))
            bx.box(lo, hi, sy - r, sy + r, -hp["embed"], -hp["embed"] + 2 * r, steel)
    pk, bk = head_plate_kg()
    g = bx.group(f"เพลทหัวเสา PL {hp['b'] * 1000:.0f}×{hp['b'] * 1000:.0f}×"
                 f"{t * 1000:.0f} มม. + J-bolt {hp['n']}-{hp['bolt']}",
                 "roof", "headplate", "เพลทหัวเสา", "IfcPlate")
    if g is not None:
        rec = g.ext[EXT_KEY]
        rec["info"] = [["ชนิด", "เพลทหัวเสา ยึดอะเส/ขื่อกับเสา ค.ส.ล."],
                       ["แผ่นเหล็ก", f"{hp['b'] * 1000:.0f}×{hp['b'] * 1000:.0f}×"
                                    f"{t * 1000:.0f} มม. ({pk:.2f} กก.)"],
                       ["J-bolt", f"{hp['n']}-{hp['bolt']} ฝังในเสา {hp['embed']:.2f} ม. "
                                  f"งอขอ {hp['hook'] * 100:.0f} ซม. ({bk:.2f} กก.)"],
                       ["ตำแหน่ง", f"x {x:.2f} y {y:.2f} ระดับ {z:.2f} ม."],
                       ["รายการ BOQ", "หมวด 5 งานโครงสร้างเหล็ก"]]
    return g

#: ระยะจันทันสูงสุด (ม.) ตามน้ำหนักวัสดุมุง: กระเบื้องคอนกรีต/ดินเผา 1.00,
#: ไฟเบอร์ซีเมนต์ 1.20, เหล็กรีดลอน 1.50 — ใช้กับแป C 75×45×15×2.3
RAFTER_MAX = {"concrete": 1.00, "ceramic": 1.00, "fibre": 1.20, "metal": 1.50}


def tile_family(code: str) -> str:
    from core.wanic_catalog import ROOF_TILES
    name = (ROOF_TILES.get(code) or {}).get("name", "")
    if "เหล็ก" in name or "Metal" in name:
        return "metal"
    if "ไฟเบอร์" in name or "ลอน" in name and "คอนกรีต" not in name:
        return "fibre"
    if "ดินเผา" in name or "เซรามิค" in name:
        return "ceramic"
    return "concrete"


def roof_spacing(s) -> tuple:
    """(rafter spacing, purlin spacing along the slope) in metres: the
    set values, or — with ``rafter_auto`` / ``purlin_auto`` — the tile's
    batten gauge (its effective length, ``eff`` of the catalog) and the
    largest rafter spacing its weight allows (:data:`RAFTER_MAX`)."""
    from core.wanic_catalog import ROOF_TILES
    tile = ROOF_TILES.get(s.get("tile")) or {}
    rsp = max(float(s["rafter_sp"]), 0.2)
    psp = max(float(s["purlin_sp"]), 0.1)
    if s.get("purlin_auto") and tile.get("eff"):
        psp = float(tile["eff"][1])
    if s.get("rafter_auto"):
        rsp = RAFTER_MAX[tile_family(s.get("tile"))]
    return rsp, psp

#: สูตรวัสดุงานก่อผนัง (หลักเกณฑ์ 2569 หมวด 6) → (ชื่อ, ความหนาเนื้อผนัง ม.)
WALL_TYPES = {
    "6.1": ("ผนังก่ออิฐมอญครึ่งแผ่น", 0.07),
    "6.2": ("ผนังก่ออิฐมอญเต็มแผ่น", 0.16),
    "6.3": ("ผนังก่ออิฐกลวงครึ่งแผ่น", 0.11),
    "6.4": ("ผนังก่ออิฐกลวงเต็มแผ่น", 0.25),
    "6.5": ("ผนังก่ออิฐทนไฟครึ่งแผ่น", 0.11),
    "6.6": ("ผนังก่อคอนกรีตบล็อก 7 ซม.", 0.07),
    "6.7": ("ผนังก่อคอนกรีตบล็อก 9 ซม.", 0.09),
    "6.8": ("ผนังก่อคอนกรีตบล็อกช่องลม 9 ซม.", 0.09),
    "6.10": ("ผนังก่ออิฐมวลเบา 7.5 ซม.", 0.075),
    "6.11": ("ผนังก่ออิฐมวลเบา 10 ซม.", 0.10),
    "6.12": ("ผนังก่ออิฐมวลเบา 12.5 ซม.", 0.125),
    "6.13": ("ผนังก่ออิฐมวลเบา 15 ซม.", 0.15),
    "6.14": ("ผนังก่ออิฐมวลเบา 20 ซม.", 0.20),
    "6.15": ("ผนังก่อบล็อกแก้ว 8 ซม.", 0.08),
}
#: ความหนาปูนฉาบที่เลือกได้ (ม.)
PLASTER_T = (0.010, 0.0125, 0.015, 0.020, 0.025)


def wall_spec(s, exterior: bool) -> dict:
    """Masonry recipe, name, masonry thickness ``t``, plaster thickness
    inside ``pi`` and outside ``po`` and the finished thickness ``T`` of an
    exterior or interior wall."""
    code = str(s.get("ext_wall" if exterior else "int_wall") or "6.1")
    if code not in WALL_TYPES:
        code = "6.1"
    name, t = WALL_TYPES[code]
    pi = max(float(s.get("plaster_t") or 0.0), 0.0)
    po = max(float(s.get("ext_plaster_t") or pi), 0.0) if exterior else pi
    return {"recipe": code, "name": name, "t": t, "pi": pi, "po": po,
            "T": t + pi + po, "exterior": exterior}

#: Rooms whose floor is set down ``wet_drop`` (ห้องน้ำ ห้องส้วม ห้องอาบน้ำ…).
WET_WORDS = ("ห้องน้ำ", "ห้องส้วม", "ส้วม", "สุขา", "ห้องอาบน้ำ", "อาบน้ำ",
             "wc", "toilet", "bath")


#: ทางเดินโล่ง (the owner: no wall across an open way) — spaces open to the
#: outside on their own edges, and spaces that flow into each other inside
OPEN_OUT_WORDS = ("ระเบียง", "ที่จอดรถ", "โรงรถ", "ชานบ้าน", "หน้าบ้าน", "ทางเดินภายนอก", "ลานซักล้าง", "ซักล้าง",
                  "ลานอเนกประสงค์", "ใต้ถุน", "ลานขนถ่ายสินค้า")              # the open ground floor of the DPT designs (16 Dec)
OPEN_IN_WORDS = ("ทางเดิน", "โถง", "บันได", "ชานพัก")
FLOW_WORDS = ("นั่งเล่น", "รับแขก", "รับประทานอาหาร", "ทานข้าว")
#: a large room of a public building read in grid pieces of one name (the columns on its grid, 16 Dec: the
#: 22 × 11 m ห้องเก็บสารบบ of a land office) — no wall between two pieces of the same name
SPLIT_WORDS = ("สารบบ", "เอนกประสงค์", "ห้องประชุม", "ห้องทำงาน", "สำนักงาน", "ห้องเก็บระวาง", "ห้องสมุด", "กลุ่มงาน",
               "ฝ่าย", "ห้องคอมพิวเตอร์", "เจ้าพนักงานที่ดิน", "ห้องเก็บหลักฐาน", "ห้องเก็บเอกสาร", "อเนกประสงค์", "นมัสการ", "ละหมาด",
               # 1.3 อาคารพาณิชย์ โรงงาน โกดัง (owner 25 Dec, wanic_biz_plans): the open bays of a workshop,
               # a scrap yard, a warehouse, a café and a shop
               "พื้นที่ซ่อมรถ", "ลานรับซื้อ", "พื้นที่คัดแยก", "คลังสินค้า", "พื้นที่นั่งร้านกาแฟ", "พื้นที่ขายสินค้า")


def split_room(name) -> bool:
    return any(w in str(name or "") for w in SPLIT_WORDS)


def _named(room, words) -> bool:
    name = str((room or {}).get("name") or "")
    return any(w in name for w in words)


def _open_out(room) -> bool:
    """An open space of its own: the words above, or a DPT design's «ชาน» (its terrace, 16 Dec: it had walls
    all round)."""
    return _named(room, OPEN_OUT_WORDS) or str((room or {}).get("name") or "").strip() == "ชาน"


#: the outside spaces of a house that close off the inside with a wall and a door (owner 18 Dec image 453
#: «ใส่ประตูให้ครบด้วยครับ» — a hall / corridor / stair open to the porch had neither); ใต้ถุน, the wash yard and
#: an outdoor walkway stay open
ENTRY_OUT_WORDS = ("ระเบียง", "ชานบ้าน", "หน้าบ้าน", "ที่จอดรถ", "โรงรถ")


def _entry_out(room) -> bool:
    return _named(room, ENTRY_OUT_WORDS) or str((room or {}).get("name") or "").strip() == "ชาน"


def entry_edge(a, b) -> bool:
    """The edge between a house's outside space (``ENTRY_OUT_WORDS``) and its hall or corridor: a wall with a
    door, not an open way (a stair beside a porch stays open: it is the way up to it)."""
    for o, i in ((a, b), (b, a)):
        if _entry_out(o) and not _open_out(i) and _named(i, ("ทางเดิน", "โถง")):
            return True
    return False


def open_edge(rooms_on, sides, public=True) -> bool:
    """Whether the edge between ``rooms_on`` gets no wall: the outside edge of
    a porch / carport / outdoor walkway, or the edge between a corridor or
    hall and another open space (another corridor, the living / dining
    room) — a bedroom, bathroom or store next to a corridor keeps its wall
    (with its door)."""
    if sides <= 1:
        return bool(rooms_on) and _open_out(rooms_on[0])
    if len(rooms_on) < 2:
        return False
    a, b = rooms_on[0], rooms_on[1]
    if _open_out(a) and _open_out(b):
        return True                                   # two open spaces side by side (ชาน ชาน, ใต้ถุน ใต้ถุน …)
    if a.get("name") == b.get("name") and split_room(a.get("name")):
        return True                                   # two grid pieces of one large room
    if not public and entry_edge(a, b):
        return False                                  # a house: wall and door between its porch and its hall
    # a corridor / hall on one side (a living room next to a porch keeps its wall)
    flow = OPEN_IN_WORDS + OPEN_OUT_WORDS + FLOW_WORDS
    return (_named(a, OPEN_IN_WORDS) or _named(b, OPEN_IN_WORDS)) and _named(a, flow) and _named(b, flow)


CARPORT_ABOVE = 0.10          # a car port floor: this much over the ground


def is_parking(room) -> bool:
    return str((room or {}).get("name") or "").startswith(("ที่จอดรถ", "โรงจอดรถ"))


def is_wet(room) -> bool:
    name = str((room or {}).get("name") or "").lower()
    return any(w in name for w in WET_WORDS)


def room_at(rooms, x, y):
    """The room whose rectangle holds the point (the smallest one)."""
    best = None
    for rm in rooms:
        if float(rm["x"]) - 1e-6 <= x <= float(rm["x"]) + float(rm["w"]) + 1e-6 \
                and float(rm["y"]) - 1e-6 <= y <= float(rm["y"]) + float(rm["d"]) + 1e-6:
            if best is None or float(rm["w"]) * float(rm["d"]) < \
                    float(best["w"]) * float(best["d"]):
                best = rm
    return best


#: Room types and standard sizes, chosen separately (as in the plan tools
#: designers know): a type names the room, a size sets w × d.
ROOM_TYPES = ["ห้องนอน", "ห้องนอนใหญ่", "ห้องนั่งเล่น", "ห้องรับแขก",
              "ห้องครัว", "ห้องรับประทานอาหาร", "ห้องน้ำ", "ห้องทำงาน",
              "ห้องอาบน้ำ", "ห้องประชุม", "ห้องสันทนาการ", "ห้องต้อนรับ",
              "ห้องเก็บของ", "ห้องซักล้าง", "ห้องพระ", "โถงทางเดิน",
              "บันได", "ระเบียง", "ชานพัก", "ที่จอดรถ", "ห้องอาหาร", "โรงจอดรถ"]
#: the room palette (owner, 7 Dec): a type, its icon and its usual size (from plans like A-101S)
ROOM_PALETTE = [("ห้องนอน", "🛏", (3.5, 3.5)), ("ห้องนอนใหญ่", "🛏", (4.0, 4.0)), ("ห้องน้ำ", "🚿", (1.5, 2.0)),
                ("ห้องนั่งเล่น", "🛋", (4.0, 4.0)), ("ห้องรับประทานอาหาร", "🍽", (3.5, 3.5)),
                ("ห้องครัว", "🍳", (3.5, 3.0)), ("ห้องทำงาน", "💻", (3.0, 3.0)), ("ห้องพระ", "🪷", (2.0, 2.0)),
                ("ห้องเก็บของ", "📦", (1.5, 2.0)), ("ห้องซักล้าง", "🧺", (2.0, 1.5)), ("โถงทางเดิน", "🚶", (1.5, 3.0)),
                ("บันได", "🪜", (2.5, 4.0)), ("ระเบียง", "🌿", (3.0, 1.5)), ("ที่จอดรถ", "🚗", (3.0, 6.0)),
                ("ห้องอาบน้ำ", "🛁", (2.0, 3.0))]
ROOM_SIZES = [(3.0, 3.0), (3.0, 2.0), (2.0, 3.0), (4.0, 4.0), (4.0, 3.0),
              (3.0, 4.0), (4.0, 2.0), (3.5, 3.5), (3.5, 3.0), (3.5, 2.0),
              (4.5, 4.0), (5.0, 4.0), (1.5, 2.0), (1.5, 1.5), (1.5, 3.0),
              (2.0, 2.0), (2.5, 2.0), (3.0, 1.5), (3.0, 5.5), (6.0, 3.0)]

# ---------------------------------------------------------------------------
# Member library (เบอร์ชิ้นส่วน): sizes in metres, bars as "4-DB12" /
# "RB6@0.15". Every footing / stump / column / beam / slab carries a mark;
# a mark can be set per column point or per beam span.
# ---------------------------------------------------------------------------

LIB_KINDS = {"footing": "ฐานราก", "stump": "เสาตอม่อ", "column": "เสา",
             "beam": "คาน", "slab": "พื้น"}
LIB_FIELDS = {
    "footing": [("w", "กว้าง (ม.)"), ("l", "ยาว (ม.)"), ("t", "หนา (ม.)"),
                ("depth", "ลึกถึงใต้ฐาน (ม.)"), ("bars", "เหล็กตะแกรง"),
                ("sand", "ทรายรอง (ม.)"), ("lean", "คอนกรีตหยาบ (ม.)"),
                ("piles", "เสาเข็ม/ฐาน (ต้น)"), ("pile_b", "เข็มกว้าง (ม.)"),
                ("pile_len", "เข็มยาว (ม.)"),
                ("ring", "เหล็กรัดรอบ (เช่น 2-DB12 · ว่าง = ไม่มี)"),
                ("extra", "เหล็กเสริมพิเศษ แต่ละทาง (เช่น 4-DB16 · ว่าง = ไม่มี)")],
    "stump": [("b", "กว้าง (ม.)"), ("h", "ลึก (ม.)"), ("main", "เหล็กยืน"),
              ("tie", "เหล็กปลอก")],
    "column": [("b", "กว้าง (ม.)"), ("h", "ลึก (ม.)"), ("main", "เหล็กยืน"),
               ("tie", "เหล็กปลอก"), ("cover", "ระยะหุ้มเหล็ก (ม.) — ทนไฟ 1 ชม. 0.04 · 2–3 ชม. 0.05")],
    "beam": [("b", "กว้าง (ม.)"), ("h", "ลึก (ม.)"), ("top", "เหล็กบน"),
             ("bot", "เหล็กล่าง"), ("stir", "เหล็กปลอก"),
             ("top_x", "เหล็กเสริมพิเศษบน เหนือหัวเสา L/4 (เช่น 2-DB16 · ว่าง = ไม่มี)"),
             ("bot_x", "เหล็กเสริมพิเศษล่าง กลางช่วง (เช่น 1-DB16 · ว่าง = ไม่มี)")],
    "slab": [("t", "หนา (ม.)"), ("bars", "เหล็กเสริม 2 ทาง"),
             ("ground", "พื้นวางบนดิน (1/0) — ระยะหุ้ม 3 ซม."),
             ("exterior", "พื้นภายนอก ระเบียง/ดาดฟ้า/ที่จอดรถ (1/0) — ระยะหุ้ม 4 ซม. (ภายใน 2 ซม.)"),
             ("precast", "พื้นสำเร็จรูป (1/0)"), ("pc_weight", "น้ำหนักแผ่น + topping (กก./ตร.ม.)"),
             ("pc_allow", "รับน้ำหนักเพิ่มได้ตามตารางผู้ผลิต (กก./ตร.ม.)"),
             ("pc_span", "ช่วงพาดสูงสุดของแผ่นตามตารางผู้ผลิต (ม.)"),
             ("pc_dir", "ทิศวางแผ่น auto / x / y"),
             ("pc_type", "รุ่นแผ่น auto (เลือกจากตารางผู้ผลิต) / manual / HC60x600/204 / PB-SP50x350/240 …"),
             ("pc_maker", "ผู้ผลิตแผ่น (auto เลือกในตารางนี้) CPAC / Piboon"), ("topping", "คอนกรีตทับหน้า topping (ม.)")],
}
DEFAULT_LIB = {
    "F1": {"kind": "footing", "w": 1.0, "l": 1.0, "t": 0.3, "depth": 1.5,
           "bars": "DB12@0.15", "sand": 0.05, "lean": 0.05, "piles": 0,
           "pile_b": 0.18, "pile_len": 6.0},
    "PC1": {"kind": "stump", "b": 0.2, "h": 0.2, "main": "4-DB12",
            "tie": "RB6@0.15"},
    "C1": {"kind": "column", "b": 0.2, "h": 0.2, "main": "4-DB12",
           "tie": "RB6@0.15"},
    # the ground beam's bottom 3-DB12 by default (owner's roadmap «ค่าเริ่มต้น GB1 3-DB12»): it carries the
    # walls on the soil-free span, the top 2-DB12 as before
    "GB1": {"kind": "beam", "b": 0.2, "h": 0.4, "top": "2-DB12",
            "bot": "3-DB12", "stir": "RB6@0.15"},
    "B1": {"kind": "beam", "b": 0.2, "h": 0.4, "top": "2-DB12",
           "bot": "2-DB12", "stir": "RB6@0.15"},
    "RB1": {"kind": "beam", "b": 0.2, "h": 0.4, "top": "2-DB12",
            "bot": "2-DB12", "stir": "RB6@0.15"},
    "S1": {"kind": "slab", "t": 0.10, "bars": "RB9@0.20", "ground": 1},
    "S2": {"kind": "slab", "t": 0.10, "bars": "RB9@0.20", "ground": 0},
    # พื้นหลังคา ค.ส.ล. (17 Dec, DPT-383 / set A01): the slab on the top ring beams — sun and rain on its
    # face (cover of an outside face, มยผ. 1101-64 ตาราง 13), ดาดฟ้า 200 kg/m² (กฎกระทรวง 2566 ข้อ 11 (7))
    "SR1": {"kind": "slab", "t": 0.12, "bars": "RB9@0.15", "ground": 0, "exterior": 1, "roof_slab": 1},
    # พื้นยื่น ค.ส.ล. / กันสาด ค.ส.ล. (owner 17 Dec «ทำสามชิ้นนี้ต่อ»): a slab fixed along one beam, free on its
    # other three edges — the bars at its top (เหล็กบน), an outside face (มยผ. 1101-64 ตาราง 13)
    "SC1": {"kind": "slab", "t": 0.10, "bars": "RB9@0.10", "ground": 0, "exterior": 1, "cant_slab": 1},
    # พื้นสำเร็จรูป (owner, 1 Dec): planks on the beams, a 5 cm topping with a wire mesh 4/6 mm
    # @0.15/0.20 on mortar spacers, «เหล็กหนวดกุ้ง» DB12 @0.20 m along the beams, 1.50 m long
    "PS1": {"kind": "slab", "t": 0.10, "precast": 1, "topping": 0.05, "bars": "RB6@0.20", "ground": 0,
            "pc_weight": 240.0, "pc_allow": 300.0, "pc_span": 4.0, "pc_dir": "auto", "pc_type": "auto",
            "dowel": "DB12@0.20", "dowel_L": 1.50},
}
#: ระบบพื้น (owner, 1 Dec): cast in place or precast planks — the wet rooms always cast in place
SLAB_SYSTEMS = {"cast": "พื้นหล่อในที่", "precast": "พื้นสำเร็จรูป (ห้องน้ำ/ห้องอาบน้ำหล่อในที่เสมอ)"}
#: the name the roof slab's panels carry (wanic_calc reads it for the ดาดฟ้า live load)
ROOF_SLAB_NAME = "พื้นหลังคา ค.ส.ล. (ดาดฟ้า)"
#: Default mark per role (F, PC, C at a column point; beams per level).
ROLE_DEFAULT = {"F": "F1", "PC": "PC1", "C": "C1", "GB": "GB1", "B": "B1",
                "RB": "RB1", "S1": "S1", "S2": "S2"}
ROLE_KIND = {"F": "footing", "PC": "stump", "C": "column"}


def new_floor() -> dict:
    return {"rooms": [], "openings": [], "stairs": [], "fixtures": [], "elec": [], "runs": []}


def default_data() -> dict:
    return {"floors": [new_floor()], "settings": dict(DEFAULT_SETTINGS)}


def stacked(data):
    """``(floors, skipped)``: the floors that have rooms, bottom up, each
    ``{"rooms", "openings", "stairs", "src"}`` (``src`` = its index in the
    plan), and how many empty floors were left out."""
    out, skipped = [], 0
    for i, f in enumerate((data or {}).get("floors") or []):
        if f.get("rooms"):
            out.append({"rooms": f.get("rooms") or [],
                        "openings": f.get("openings") or [],
                        "stairs": f.get("stairs") or [],
                        "fixtures": f.get("fixtures") or [], "elec": f.get("elec") or [],
                        "runs": f.get("runs") or [], "src": i})
        else:
            skipped += 1
    # Empty floors above the last used one are not "skipped" — just unused.
    last = max((f["src"] for f in out), default=-1)
    total = len((data or {}).get("floors") or [])
    skipped -= max(0, total - 1 - last)
    return out, max(skipped, 0)


def file_stem(data, project: str = "") -> str:
    """ชื่อไฟล์เริ่มต้น = ชื่ออาคาร (owner 20 Dec, not «บ้านพักอาศัย_แบบ2D»): the name of the house picked from
    the catalogue (its title «code · name · style»), else the project of the title block, else «อาคาร»."""
    import re as _re
    t = str((data or {}).get("title") or "")
    parts = [p_.strip() for p_ in t.split("·")]
    name = parts[1] if len(parts) >= 2 and parts[1] else (parts[0] if parts and parts[0] else "")
    name = name or str(project or "").strip() or "อาคาร"
    name = _re.sub(r'[\\/:*?"<>|]+', " ", name)
    return _re.sub(r"\s+", " ", name).strip()[:120] or "อาคาร"


def roof_change_settings(old_roof, s) -> dict:
    """What follows a change of roof type (owner 27 Dec «ทุกทรงหลังคา … ให้สามารถเปลียนได้»): from a low minimal /
    lean-to roof to a pitched one the pitch rises to that roof's floor (else the new roof stays almost flat), a
    jump in the other direction leaves it to the minimal roof's own rules; the front gable of one set is dropped
    off any other roof. {} when the roof did not change."""
    new = (s or {}).get("roof")
    if not old_roof or new == old_roof:
        return {}
    out = {}
    low = str(old_roof).startswith("mini") or old_roof in ("shed", "flat")
    floor_ = ROOF_PITCH_FLOOR.get(str(new))
    if low and floor_ and float(s.get("pitch") or 0.0) < floor_:
        out["pitch"] = max(floor_, 30.0) if new != "nordic" else floor_
    if new == "thai" and float(s.get("pitch") or 0.0) < THAI_PITCH:
        out["pitch"] = THAI_PITCH
    if new == "nordic" and float(s.get("pitch") or 0.0) < NORDIC_PITCH:
        out["pitch"] = NORDIC_PITCH
    return out


#: the purlins under a sheet roof (metal sheet / zinc / corrugated fibre-cement), m apart along the slope
SHEET_PURLIN_SP = 1.00


def _is_sheet(tile) -> bool:
    from core import wanic_catalog as CAT
    name = str((CAT.ROOF_TILES.get(str(tile or ""), {}) or {}).get("name", ""))
    return any(w in name for w in ("เหล็กรีดลอน", "Metal Sheet", "สังกะสี", "ลอนคู่", "ลอนเล็ก"))


def settings_of(data) -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update((data or {}).get("settings") or {})
    if s.get("house_set"):                    # a ready-made minimal set keeps its look (owner, 8 Dec «ล็อครูปแบบ»)
        from core import wanic_minimal as MN
        s.update(MN.locked(s))
    # a file saved while the minimal choice was written back as its shed frame (owner, 8 Dec «เปลี่ยนไป
    # หลังคาทรงมินิมอล แต่โปรแกรมกลับมาทรงหมาแหงน»): the stored set number tells which minimal house it was
    if s.get("roof") == "shed" and s.get("minimal") in MINIMAL.values():
        s["roof"] = next(k for k, v in MINIMAL.items() if v == s["minimal"])
    if s.get("roof") not in MINIMAL:
        s.pop("minimal", None)
    if s.get("roof") in MINIMAL:
        s["minimal"] = MINIMAL[s["roof"]]
        s["roof"] = "shed"
        s["pitch"] = min(float(s.get("pitch") or 0.0), MINI_PITCH) or MINI_PITCH
        s["tile"] = "R7"
        s["fascia"] = True
        s["fascia_h"] = max(float(s.get("fascia_h") or 0.0), MINI_FASCIA)
        s["shed_step"] = min(max(float(s.get("shed_step") or 0.80), 0.30), MINI_STEP_MAX)
        # จันทันถี่ขึ้น (owner 10 Dec «เพิ่มจันทัน»): a low-pitched minimal roof spans far — rafters ≤ 0.80 m apart
        s["rafter_sp"] = min(float(s.get("rafter_sp") or 1.0), MINI_RAFTER_SP)
        s.setdefault("coffer", True)
        # the look of the references (owner, 8 Dec «จัดมาให้สวย ๆ ตามภาพ»): a light grey sheet roof
        if (s.get("tile_color") or "ตามวัสดุ") == "ตามวัสดุ":
            s["tile_color"] = "เทาอ่อน"
        if s["minimal"] == 4:
            s.setdefault("siding", True)
            s.setdefault("canopy", True)
    if s.get("roof") == FLAT_ROOF:
        s["roof_slab"] = True                         # หลังคาพื้น ค.ส.ล.: the roof slab is the roof (no frame)
    if s.get("roof") == "shed":
        # เพิงหมาแหงน (owner, 2 Dec «ความลาดเอียงไม่เกิน 10 องศา ล็อคได้เลย»): never steeper than 10°
        s["pitch"] = min(float(s.get("pitch") or 0.0), SHED_MAX_PITCH) or SHED_MAX_PITCH
    if s.get("roof") == "thai":
        # ทรงไทย: the main gable at least THAI_PITCH everywhere (frame, tiles, boards), the skirts their own
        s["pitch"] = max(float(s.get("pitch") or 0.0), THAI_PITCH)
    if s.get("roof") == "nordic":
        # a gable in every way, only steeper with short eaves (the frame, skin and quantities follow)
        s["pitch"] = max(float(s.get("pitch") or 0.0), NORDIC_PITCH)
        # the short eave is only where it starts (owner, 2 Dec «ชายคา … ช่วยแก้ไขให้ไม่ล็อค»): any overhang
    # review 29 Dec (a metal-sheet roof with 35 purlins @ 0.32 m — the concrete tile's batten spacing, 0.9 t of C 75):
    # a sheet covering on its own purlin spacing (SHEET_PURLIN_SP, within the maker's 1.00–1.50 m) unless the user
    # set a sheet's own (a spacing at the tiles' batten pitch, ≤ 0.35 m, is the default left from a tile roof)
    if _is_sheet(s.get("tile")) and float(s.get("purlin_sp") or 0.0) <= 0.35 + 1e-9:
        s["purlin_sp"] = SHEET_PURLIN_SP
    return s


def drop_left_behind(floor: dict, rooms: list) -> int:
    """A room moved or resized to ``rooms``: the fixtures, furniture, lights and openings that stood in its old
    place and now stand in no room are removed (owner, 8 Dec «เมื่อย้ายห้องให้ลบออกได้เลยครับ» — no bed
    or WC left on the old spot, in the plan or in the 3-D model). Returns how many were removed."""
    new = {r.get("id"): r for r in rooms}

    def box(r):
        return (float(r["x"]), float(r["y"]), float(r["x"]) + float(r["w"]), float(r["y"]) + float(r["d"]))

    old = [box(r) for r in floor.get("rooms") or []
           if r.get("id") in new and box(r) != box(new[r["id"]])]
    old += [box(r) for r in floor.get("rooms") or [] if r.get("id") not in new]
    if not old:
        return 0
    now = [box(r) for r in rooms]

    def inside(b, x, y):
        return b[0] - 1e-6 <= x <= b[2] + 1e-6 and b[1] - 1e-6 <= y <= b[3] + 1e-6

    def left(it):
        x, y = float(it.get("x", 0.0)), float(it.get("y", 0.0))
        return any(inside(b, x, y) for b in old) and not any(inside(b, x, y) for b in now)
    n = 0
    for key in ("fixtures", "openings", "elec"):
        keep = [it for it in floor.get(key) or [] if not left(it)]
        n += len(floor.get(key) or []) - len(keep)
        if key in floor:
            floor[key] = keep
    return n


def _fixture_box(fx):
    """(x0, y0, x1, y1, tall) of a fixture/furniture piece in plan, from the catalogue's size."""
    from core import wanic_catalog as CAT
    code = fx.get("type")
    if code in CAT.DECOR:
        _n, pw, pd, z0, ph = CAT.DECOR[code]
    elif code in CAT.SANITARY:
        _n, _i, _r, pw, pd, z0, ph = CAT.SANITARY[code]
    else:
        return None
    if int(fx.get("dir", 0) or 0) % 2:
        pw, pd = pd, pw
    x, y = float(fx.get("x", 0.0)), float(fx.get("y", 0.0))
    return (x - pw / 2, y - pd / 2, x + pw / 2, y + pd / 2, z0 + ph > 1.0 and z0 < 1.0)


def fixtures_in_use(floor: dict, stairs: list, s: dict) -> list:
    """The fixtures and furniture of a floor that the model shows (owner, 8 Dec «อุปกรณ์เกินมาเยอะ»):
    · only in the room types of ``CAT.FIXTURE_ROOMS`` — the rest are left empty;
    · none in a stair room — the room a stair stands in (or named «บันได…») holds the stair alone;
    · no furniture over a door's way in (its width + 0.30 m, 1.00 m each side of the wall) nor a tall
      piece in front of a window (0.60 m) — the sanitary ware keeps its own bathroom layout."""
    from core import wanic_catalog as CAT
    rooms = floor.get("rooms") or []
    open_rooms = [(float(r["x"]), float(r["y"]), float(r["x"]) + float(r["w"]), float(r["y"]) + float(r["d"]))
                  for r in rooms if CAT.holds_fixtures(r.get("name"))]
    stair_rooms = []
    for rm in rooms:
        x0, y0 = float(rm["x"]), float(rm["y"])
        x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
        held = str(rm.get("name") or "").startswith(("บันได", "โถงบันได", "ห้องบันได", "ช่องบันได"))
        for st in stairs or []:
            if x0 - 1e-6 <= float(st.get("x", 1e9)) <= x1 + 1e-6 and y0 - 1e-6 <= float(st.get("y", 1e9)) <= y1 + 1e-6:
                held = True
        if held:
            stair_rooms.append((x0, y0, x1, y1))
    ways = []
    for op in floor.get("openings") or []:
        try:
            w, _h, _sill = opening_size(op, s)
        except Exception:                                   # noqa: BLE001 - an odd opening: no way kept
            continue
        ox, oy = float(op.get("x", 0.0)), float(op.get("y", 0.0))
        door = op.get("type", "door") == "door"
        half, deep = w / 2 + (0.15 if door else 0.05), (1.00 if door else 0.60)
        # along which wall: the room edge it stands on
        horiz = any(abs(oy - float(r["y"])) < 0.06 or abs(oy - float(r["y"]) - float(r["d"])) < 0.06
                    for r in rooms if float(r["x"]) - 0.06 <= ox <= float(r["x"]) + float(r["w"]) + 0.06)
        box = (ox - half, oy - deep, ox + half, oy + deep) if horiz else (ox - deep, oy - half, ox + deep, oy + half)
        ways.append((box, door))
    out = []
    for fx in floor.get("fixtures") or []:
        x, y = float(fx.get("x", 0.0)), float(fx.get("y", 0.0))
        if any(a - 1e-6 <= x <= c + 1e-6 and b - 1e-6 <= y <= d_ + 1e-6 for a, b, c, d_ in stair_rooms):
            continue
        # only in the rooms that take fixtures — a piece in a hall, a corridor, on a balcony or in no
        # room at all is not shown (on a shared wall line it belongs to the room that takes it)
        if rooms and not any(a - 1e-6 <= x <= c + 1e-6 and b - 1e-6 <= y <= d_ + 1e-6 for a, b, c, d_ in open_rooms):
            continue
        if fx.get("type") in CAT.FURNITURE:
            fb = _fixture_box(fx)
            if fb is not None and any(
                    (door or fb[4]) and fb[0] < bx[2] - 0.02 and bx[0] < fb[2] - 0.02
                    and fb[1] < bx[3] - 0.02 and bx[1] < fb[3] - 0.02 for bx, door in ways):
                continue
        out.append(fx)
    return out


def stored_settings(data) -> dict:
    """The settings to keep in the document: every default filled in and the rules of the roof applied,
    but the user's own roof choice kept as chosen — a minimal house stays «มินิมอล ชุดที่ n» in the file and
    in the roof list (its shed frame and forced pitch, sheet and colour are worked out on every read)."""
    s = settings_of(data)
    if s.get("minimal"):
        raw = dict(DEFAULT_SETTINGS)
        raw.update((data or {}).get("settings") or {})
        raw["roof"] = next(k for k, v in MINIMAL.items() if v == s["minimal"])
        raw.pop("minimal", None)
        return raw
    return s


def needs_first_design(data) -> bool:
    """The structure is about to be built for the first time on the program's starting sizes (no library
    of the user's own, not designed before): «สร้างโครงสร้าง» designs it to pass first (owner, 9 Dec)."""
    d = data or {}
    return not d.get("auto_designed") and not d.get("library") and any(f.get("rooms") for f in d.get("floors") or [])


def stand_alone_job(data) -> bool:
    """A job that is a building with no rooms of a house: a sports dome or a boxing camp (owner 29 Dec) — built,
    calculated, drawn and billed all the same."""
    from core import wanic_boxing as BX
    from core import wanic_dome as DM
    return bool(DM.enabled(data) or BX.enabled(data))


def auto_pass_due(data) -> bool:
    """A model built before (or with the user's own sizes) whose structure changed since it last passed (``calc_stamp``): «สร้าง/อัปเดต» checks it
    again and designs what fails (owner 29 Dec «คำนวณให้ผ่านตั้งแต่ครั้งแรก»). Off with settings «auto_pass» False."""
    d = data or {}
    # the user's own sizes (a library) are checked too (owner 29 Dec «ต้องออกแบบอาคารตามรายการคำนวณโครงสร้าง จึงจะ
    # ถูกต้องตามหลักวิศวกรรม … วสท มยผ»): what fails is designed to pass, what passes stays as the user set it
    if not (d.get("auto_designed") or d.get("library")) or not any(f.get("rooms") for f in d.get("floors") or []):
        return False
    if (d.get("settings") or {}).get("auto_pass") is False:
        return False
    try:
        return d.get("calc_stamp") != struct_stamp(d)
    except Exception:                                   # noqa: BLE001 - no stamp to compare: check
        return True


def library_of(data) -> dict:
    """mark → member spec: the defaults, sized from the older settings,
    then the user's own library entries on top."""
    import copy
    s = settings_of(data)
    lib = copy.deepcopy(DEFAULT_LIB)
    lib["F1"].update(w=float(s["footing_w"]), l=float(s["footing_w"]),
                     t=float(s["footing_t"]), depth=float(s["footing_depth"]))
    lib["PC1"].update(b=float(s["stump"]), h=float(s["stump"]))
    lib["C1"].update(b=float(s["col"]), h=float(s["col"]))
    for mark, pre in (("GB1", "gb"), ("B1", "b"), ("RB1", "rb")):
        lib[mark].update(b=float(s[f"{pre}_b"]), h=float(s[f"{pre}_h"]))
    lib["S1"]["t"] = lib["S2"]["t"] = float(s["slab_t"])
    for mark, spec in ((data or {}).get("library") or {}).items():
        if not isinstance(spec, dict):
            continue
        base = dict(lib.get(mark) or {})
        base.update(spec)
        if base.get("kind") in LIB_KINDS:
            lib[str(mark)] = base
    for mark, spec in lib.items():
        # a คานคอดิน touches the soil — its cover by มยผ. 1101-64 ตาราง 13 (2) (wanic_rc.cover_of)
        if spec.get("kind") == "beam" and str(mark).upper().startswith("GB"):
            spec.setdefault("ground", 1)
    for mark in outer_beam_marks(data, lib):
        # a beam on the building's outer edge has a face in the sun and rain — ตาราง 13 (2) 40 mm; the
        # mark is one design, so every beam of that mark takes it (the safe side, owner 15 Dec)
        if lib[mark].get("kind") == "beam" and not lib[mark].get("ground"):
            lib[mark].setdefault("exterior", 1)
    if (data or {}).get("piles"):
        # เสาเข็ม 2 ขนาด: a footing on piles takes its pile's size and length from its type
        from core import wanic_pile as PL
        types = PL.types_of(data)
        for mark, spec in lib.items():
            if spec.get("kind") == "footing" and int(spec.get("piles") or 0) > 0:
                t = types[PL.type_of_spec(spec)]
                sec = PL.SECTIONS.get(t.get("section"), PL.SECTIONS["I18"])
                spec.update(pile_b=sec[2], pile_len=float(t.get("len") or 6.0), pile_name=sec[0],
                            pile_shape=sec[1], pile=PL.type_of_spec(spec))
    return lib


def marks_of(lib, kind) -> list[str]:
    def key(m):
        digits = "".join(ch for ch in m if ch.isdigit())
        return (m.rstrip("0123456789"), int(digits) if digits else 0, m)
    return sorted((m for m, v in lib.items() if v.get("kind") == kind),
                  key=key)


def node_key(x, y) -> str:
    return f"N:{_r(x):.3f},{_r(y):.3f}"


def span_key(level, p0, p1) -> str:
    a, b = sorted(((_r(p0[0]), _r(p0[1])), (_r(p1[0]), _r(p1[1]))))
    return f"S:{int(level)}:{a[0]:.3f},{a[1]:.3f},{b[0]:.3f},{b[1]:.3f}"


def node_mark(data, lib, x, y, role, floor=None) -> str:
    """The F / PC / C mark at a column point; a column of ``floor`` takes its own storey's mark
    («C:k», the upper storeys' smaller section — owner 14 Dec, as the engineer's set A01) when set."""
    rec = ((data or {}).get("assign") or {}).get(node_key(x, y)) or {}
    if role == "C" and floor is not None:
        m_ = rec.get(f"C:{int(floor)}")
        if m_ in lib and lib[m_].get("kind") == "column":
            return m_
    mark = rec.get(role)
    if mark in lib and lib[mark].get("kind") == ROLE_KIND[role]:
        return mark
    return ROLE_DEFAULT[role]


def outer_beam_marks(data, lib) -> set:
    """The marks of the beams on the outer edge of a storey (a span on the edge of one room only) above
    the ground — their outer face is in the weather (มยผ. 1101-64 ตาราง 13 (2))."""
    try:
        floors, _sk = stacked(data)
    except Exception:
        return set()
    n = len(floors)
    rooms_of = [f["rooms"] for f in floors]
    out = set()
    for lvl in range(1, n + 1):
        below = rooms_of[lvl - 1]
        here = rooms_of[lvl] if lvl < n else []
        for p0, p1 in segments(below + here):
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            n_below = sum(1 for r in below if _on_edge(r, mx, my))
            n_here = sum(1 for r in here if _on_edge(r, mx, my))
            if (n_below <= 1 and n_here <= 1) and (n_below or n_here):
                roof = lvl == n or not n_here
                out.add(beam_mark(data, lib, lvl, n, p0, p1, roof))
    return {m for m in out if m in lib}


def beam_mark(data, lib, level, n, p0, p1, roof=None) -> str:
    """``roof``: the span carries a roof, not a floor (the top of a lower,
    separate part); by default only the top level does."""
    rec = ((data or {}).get("assign") or {}).get(span_key(level, p0, p1))
    if rec in lib and lib[rec].get("kind") == "beam":
        return rec
    roof = (level == n) if roof is None else roof
    return ROLE_DEFAULT["GB" if level == 0 else "RB" if roof else "B"]


def slab_mark(lib, room, floor, raised=False, system="cast") -> str:
    """The room's slab; by default the ground floor lies on the ground
    (S1) unless the building is raised off it (then on the beams, S2) — precast planks (PS1) where
    the room or the building chooses them, never in a wet room (owner, 1 Dec)."""
    m = room.get("slab")
    if m in lib and lib[m].get("kind") == "slab":
        return m
    on_ground = floor == 0 and not raised
    sysm = str(room.get("slab_system") or system or "cast")
    if not on_ground and sysm == "precast" and not is_wet(room) and "PS1" in lib:
        return "PS1"
    return ROLE_DEFAULT["S1" if on_ground else "S2"]


def _on_edge(room, px, py, tol=1e-6) -> bool:
    x0, y0 = float(room["x"]), float(room["y"])
    x1, y1 = x0 + float(room["w"]), y0 + float(room["d"])
    inside_x = x0 - tol <= px <= x1 + tol
    inside_y = y0 - tol <= py <= y1 + tol
    return ((abs(px - x0) < tol or abs(px - x1) < tol) and inside_y) or \
           ((abs(py - y0) < tol or abs(py - y1) < tol) and inside_x)


#: the four directions a cantilever beam can stick out of a column
CANT_DIRS = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}
CANT_DIR_TH = {"+x": "ขวา (+x)", "-x": "ซ้าย (−x)", "+y": "บน (+y)", "-y": "ล่าง (−y)"}


def cant_slabs(data) -> list:
    """พื้นยื่น ค.ส.ล. / กันสาด ค.ส.ล.: [{"level" (the beam level it hangs from), "x", "y" (its start on the beam's
    line), "w" (along the beam, toward +x or +y), "dir" (out from the beam: "+x" "-x" "+y" "-y"), "L" (out, m),
    "name" (optional, «กันสาด ค.ส.ล.»), "mark" (optional)}]."""
    out = []
    for c in (data or {}).get("cant_slabs") or []:
        if not isinstance(c, dict) or "x" not in c or "y" not in c:
            continue
        try:
            if float(c.get("L") or 0) <= 0 or float(c.get("w") or 0) <= 0 or c.get("dir") not in CANT_DIRS:
                continue
        except (TypeError, ValueError):
            continue
        out.append(c)
    return out


def cant_slab_room(c) -> dict:
    """The rectangle of a cantilever slab (:func:`cant_slabs`) as a room: x, y, w, d, its name, ``cant_slab`` the
    direction out from the beam, ``hold`` the line of the beam ("x"/"y", the coordinate) and its span along it."""
    x, y, w, L = float(c["x"]), float(c["y"]), float(c["w"]), float(c["L"])
    dx, dy = CANT_DIRS[c["dir"]]
    if dx:
        rr = {"x": x if dx > 0 else x - L, "y": y, "w": L, "d": w}
        hold = ("y", x, (y, y + w))
    else:
        rr = {"x": x, "y": y if dy > 0 else y - L, "w": w, "d": L}
        hold = ("x", y, (x, x + w))
    rr.update(name=str(c.get("name") or CANT_SLAB_NAME), cant_slab=c["dir"], hold=hold, cant_L=L)
    if c.get("loads"):
        rr["loads"] = dict(c["loads"])                 # tiles and other loads on the cantilever slab (owner 31 Dec)
    return rr


CANT_SLAB_NAME = "กันสาด ค.ส.ล."


def tip_cut(E, lib, e, p):
    """At the free tip of cantilever beams (a hanging point, ``E["hang"]``) no column stands: the cantilever is the
    main member and runs out to the outer face of the edge beam across it, the edge beam stops at the cantilever's
    side — no concrete counted twice (owner 31 Dec «ให้คานที่ยื่นออกมาเป็นหลัก และคานที่ฝากไม่ให้วัสดุอมกัน»).
    The signed length off the beam's end at ``p`` (negative: longer), or None where ``p`` is no such tip."""
    key = (round(p[0], 6), round(p[1], 6))
    hang = {(round(q[0], 6), round(q[1], 6)): k for q, k in (E.get("hang") or {}).items()}
    if hang.get(key) != e["level"]:
        return None
    L = math.hypot(e["p1"][0] - e["p0"][0], e["p1"][1] - e["p0"][1]) or 1.0
    ux, uy = (e["p1"][0] - e["p0"][0]) / L, (e["p1"][1] - e["p0"][1]) / L
    best = 0.0
    for o in E["beams"]:
        if o is e or o["level"] != e["level"]:
            continue
        if key not in ((round(o["p0"][0], 6), round(o["p0"][1], 6)), (round(o["p1"][0], 6), round(o["p1"][1], 6))):
            continue
        Lo = math.hypot(o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]) or 1.0
        vx, vy = (o["p1"][0] - o["p0"][0]) / Lo, (o["p1"][1] - o["p0"][1]) / Lo
        if abs(ux * vx + uy * vy) > 0.5:
            continue                                     # the same line, not across
        hw = float(lib.get(o["mark"], {}).get("b", 0.2)) / 2
        if e.get("cant"):
            best = min(best, -hw)                        # the cantilever: out to the edge beam's outer face
        elif o.get("cant"):
            best = max(best, hw)                         # the edge beam: from the cantilever's side
    return best


def cant_decks(data) -> list:
    """พื้นวางบนคานยื่น (owner 31 Dec «มีคานยื่นออกมา มีพื้นวางบนคาน มีการปูกระเบื้อง และมีน้ำหนักอื่นอยู่บนพื้น»): a floor
    out past a beam line, on cantilever beams from the points along that line and an edge beam over their tips —
    [{"level", "x", "y" (its start on the line), "w" (along the line, toward +x or +y), "dir" (out), "L" (out, m),
    "name", "loads" ({"tile", "dl", "ll"} kg/m²), "mark" (the slab's, optional), "beam" (the cantilevers' mark,
    optional), "edge" (the edge beam's mark, optional)}]. The slab spans one way or two ways between the
    cantilevers, the main beam and the edge beam (วสท. coefficient method, as every slab); the edge beam hands its
    reactions to the cantilever tips as point loads; the cantilevers hand all of it to the columns."""
    out = []
    for c in (data or {}).get("cant_decks") or []:
        try:
            if not isinstance(c, dict) or float(c.get("L") or 0) <= 0 or float(c.get("w") or 0) <= 0 \
                    or c.get("dir") not in CANT_DIRS:
                continue
            float(c["x"]), float(c["y"])
        except (TypeError, ValueError, KeyError):
            continue
        out.append(c)
    return out


def _deck_stations(c, beams, lvl) -> list:
    """The points along a deck's line its cantilevers stand at: its two ends and every beam end on the line between."""
    x, y, w = float(c["x"]), float(c["y"]), float(c["w"])
    dx, _dy = CANT_DIRS[c["dir"]]
    s0, s1 = (y, y + w) if dx else (x, x + w)
    st = {round(s0, 6), round(s1, 6)}
    for e in beams:
        if e["level"] != lvl:
            continue
        for p in (e["p0"], e["p1"]):
            on = abs(p[0] - x) < 1e-6 if dx else abs(p[1] - y) < 1e-6
            v = p[1] if dx else p[0]
            if on and s0 + 1e-6 < v < s1 - 1e-6:
                st.add(round(v, 6))
    return sorted(st)


def cantilevers(data) -> list:
    """คานยื่น: [{"level", "x", "y" (the column it sticks out of), "dir",
    "L" (m), "mark" (optional)}]."""
    return [c for c in ((data or {}).get("cantilevers") or []) if isinstance(c, dict) and "x" in c and "y" in c]


#: แรงกระแทก — กฎกระทรวง 2566 ข้อ 16: the load is raised by (key → (rate, Thai name))
IMPACT = {"": (0.0, "ไม่มี"),
          "lift": (1.00, "ลิฟต์ ระบบลิฟต์ กว้าน +100%"),
          "motor": (0.20, "เครื่องจักรเบา เพลา/มอเตอร์ +20%"),
          "recip": (0.50, "เครื่องจักรลูกสูบ เครื่องกำเนิดกำลัง +50%"),
          "hung": (0.33, "พื้น/ระเบียงแขวน +33%")}


def impact_factor(q) -> float:
    """1 + the impact rate of a beam load (ข้อ 16), 1 when none."""
    return 1.0 + IMPACT.get(str((q or {}).get("impact") or ""), (0.0, ""))[0]


def beam_loads(data) -> list:
    """น้ำหนักเพิ่มบนคานที่ผู้ใช้ใส่: [{"level", "axis" ("x"/"y"), "line" (the
    beam line's y or x), "a", "b" (along the axis, m — a = b is a point
    load), "P" (kg) or "w" (kg/m), "type" ("D" คงที่ / "L" จร), "note"}]."""
    return [q for q in ((data or {}).get("beam_loads") or []) if isinstance(q, dict) and "axis" in q]


def is_precast(spec) -> bool:
    """A slab mark of precast planks (พื้นสำเร็จรูป) — never one on the ground."""
    try:
        return bool(int(float((spec or {}).get("precast") or 0))) and not int(float((spec or {}).get("ground") or 0))
    except (TypeError, ValueError):
        return False


def precast_dir(spec, rm) -> str:
    """The way the planks span in the room: "x" (resting on the beams along y) or "y";
    "auto" = the short side."""
    d = str((spec or {}).get("pc_dir") or "auto").lower()
    if d in ("x", "y"):
        return d
    return "x" if float(rm["w"]) <= float(rm["d"]) else "y"


def foot_nodes(E) -> list:
    """The column points the footings stand under (a combined footing: both)."""
    out = []
    for f in E["footings"]:
        out += f.get("nodes") or [(round(f["x"], 3), round(f["y"], 3))]
    return out


#: ระเบียงยื่น (owner, 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»): a room of an upper floor that
#: sticks out past the floor under it, by no more than ``cant_max`` (m), stands on cantilever beams from the
#: building's columns — no column under its outer corners; the rooms by name that do so unless a room says
#: ``"cant": False`` (any room can ask with ``"cant": True``)
CANT_WORDS = ("ระเบียง", "ชาน", "กันสาด")
CANT_MAX = 2.0


def _inside_rect(r, px, py, tol=1e-6) -> bool:
    return r["x"] - tol <= px <= r["x"] + r["w"] + tol and r["y"] - tol <= py <= r["y"] + r["d"] + tol


def cant_rooms(rooms_of, s) -> list:
    """[(floor k, room, side)] — the rooms of floor k ≥ 1 that hang out from the floor under them: none of
    their area over a room of floor k − 1, one side along it all its length (``side`` "x0" / "x1" / "y0" /
    "y1" the room side that holds), the depth out ≤ cant_max."""
    if not s.get("cant_balcony", True):
        return []
    lim = float(s.get("cant_max") or CANT_MAX)
    out = []
    for k in range(1, len(rooms_of)):
        below = rooms_of[k - 1]
        for r in rooms_of[k]:
            want = r.get("cant")
            if want is False or (want is None and not str(r.get("name", "")).startswith(CANT_WORDS)):
                continue
            x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"]
            if any(min(x1, b["x"] + b["w"]) - max(x0, b["x"]) > 1e-3 and min(y1, b["y"] + b["d"]) - max(y0, b["y"]) > 1e-3
                   for b in below):
                continue
            sides = []
            for side, pts, depth in (("x0", [(x0 - 0.05, y0 + (y1 - y0) * t) for t in (0.02, 0.25, 0.5, 0.75, 0.98)], r["w"]),
                                     ("x1", [(x1 + 0.05, y0 + (y1 - y0) * t) for t in (0.02, 0.25, 0.5, 0.75, 0.98)], r["w"]),
                                     ("y0", [(x0 + (x1 - x0) * t, y0 - 0.05) for t in (0.02, 0.25, 0.5, 0.75, 0.98)], r["d"]),
                                     ("y1", [(x0 + (x1 - x0) * t, y1 + 0.05) for t in (0.02, 0.25, 0.5, 0.75, 0.98)], r["d"])):
                if all(any(_inside_rect(b, *p_) for b in below) for p_ in pts):
                    sides.append((side, depth))
            if len(sides) == 1 and sides[0][1] <= lim + 1e-6:
                out.append((k, r, sides[0][0]))
    return out


def hang_nodes(rooms_of, s, level_segs) -> dict:
    """{node: floor k} — the points of the cantilever rooms (:func:`cant_rooms`) with nothing under them: not on
    or in a room of floor k − 1 or lower, and every room of floor k at the point a cantilever room."""
    cr = cant_rooms(rooms_of, s)
    if not cr:
        return {}
    ids = {id(r) for _k, r, _sd in cr}
    out = {}
    for k, r, _side in cr:
        pts = set(nodes([r])) | {p for a, b in level_segs.get(k, []) for p in (a, b) if _on_edge(r, *p)}
        for p in pts:
            if any(_inside_rect(b, *p) for j in range(k) for b in rooms_of[j]):
                continue
            if any(id(o) not in ids and _inside_rect(o, *p) for o in rooms_of[k]):
                continue
            out[p] = min(out.get(p, k), k)
    return out


def elements(data) -> dict:
    """Every structural and architectural element of the plan, with its
    mark and position — the one inventory both the 3D build and the
    standard quantities (:mod:`core.wanic_quantities`) read."""
    s = settings_of(data)
    lib = library_of(data)
    floors, _skipped = stacked(data)
    n = len(floors)
    H = float(s["floor_h"])
    E = {"_data": data, "footings": [], "stumps": [], "columns": [], "beams": [],
         "slabs": [], "walls": [], "openings": [], "stairs": [],
         "fixtures": [], "n": n,
         "H": H, "lib": lib, "settings": s, "floors": floors, "free": {"beams": [], "columns": [], "walls": []}}
    if not floors:
        return E
    rooms_of = [f["rooms"] for f in floors]
    grid = grid_of(s)

    def lvl_rooms(lvl):
        return (rooms_of[lvl] if lvl < n else []) + (rooms_of[lvl - 1] if lvl > 0 else [])
    # a column brought down by a room above (its own footing below) splits the beams of every lower level it
    # passes (20 Dec, DPT-382: one ground beam spanned 18 m over two columns with footings, as point loads)
    # โรงจอดรถ (owner 31 Dec «เพิ่มเสา 1 ต้น ก็จะไม่เข้าข่ายวิศวกรรมควบคุม»): a long open side gets a column
    cp_nodes = carport_nodes(rooms_of[0], s) if rooms_of else []
    extra = {lvl: list(grid_nodes(lvl_rooms(lvl), grid))
             + [p for j in range(lvl + 1, n) for p in nodes(rooms_of[j])]
             + (cp_nodes if lvl <= 1 else []) for lvl in range(n + 1)}
    level_segs = {lvl: segments(lvl_rooms(lvl), extra[lvl]) for lvl in range(n + 1)}
    grid_beams = {lvl: grid_beam_segments(rooms_of[min(lvl, n - 1)], grid, level_segs[lvl])
                  for lvl in range(n + 1)}
    for lvl in range(n + 1):
        level_segs[lvl] = level_segs[lvl] + grid_beams[lvl]
    free_nodes, carry = grid_columns(level_segs, grid, stair_nodes(floors, s, level_segs))
    E["carry"] = carry                                # a node with no column: the beam line that carries it

    def fnodes(rooms):
        own = set(nodes(rooms))
        cps = {p for p in cp_nodes if any(_on_edge(rm, p[0], p[1]) for rm in rooms)}
        return [p for p in own | set(grid_nodes(rooms, grid)) | cps if p not in free_nodes]
    # ระเบียงยื่น: the points of a hanging room stand on the tips of cantilever beams, not on columns from below
    hang = hang_nodes(rooms_of, s, level_segs)
    E["hang"] = hang                                  # {node: the level of the cantilever beams under it}
    ground = set()
    for rooms in rooms_of:
        ground |= set(fnodes(rooms))
    ground -= set(hang)
    gl = -floor_lift(s)
    E["GL"] = gl
    for (x, y) in sorted(ground):
        fm = node_mark(data, lib, x, y, "F")
        f = lib[fm]
        base = gl - float(f["depth"])
        top = base + float(f["t"])
        E["footings"].append({"mark": fm, "x": x, "y": y, "z0": base,
                              "z1": top})
        E["stumps"].append({"mark": node_mark(data, lib, x, y, "PC"),
                            "x": x, "y": y, "z0": top, "z1": 0.0})
    # ฐานรากร่วม (ข12): two columns on one footing, centred on their resultant
    for cf in (data or {}).get("combined_footings") or []:
        spec = lib.get(cf.get("mark", ""))
        pts = [tuple(round(float(v), 3) for v in p_) for p_ in cf.get("nodes") or []]
        if not spec or len(pts) < 2:                 # two columns, or a group of more (24 Dec)
            continue
        here = [f for f in E["footings"] if (round(f["x"], 3), round(f["y"], 3)) in pts]
        if len(here) != len(pts):
            continue
        for f in here:
            E["footings"].remove(f)
        base = gl - float(spec["depth"])
        E["footings"].append({"mark": cf["mark"], "x": float(cf["cx"]), "y": float(cf["cy"]),
                              "z0": base, "z1": base + float(spec["t"]), "nodes": pts})
        for st in E["stumps"]:
            if (round(st["x"], 3), round(st["y"], 3)) in pts:
                st["z0"] = base + float(spec["t"])
    for k in range(n):
        pts = set()
        for j in range(k, n):
            pts |= set(fnodes(rooms_of[j]))
        pts = {p for p in pts if hang.get(p, 0) <= k}
        for (x, y) in sorted(pts):
            E["columns"].append({"mark": node_mark(data, lib, x, y, "C", k),
                                 "x": x, "y": y, "z0": k * H,
                                 "z1": (k + 1) * H, "floor": k})
    beam_at = {}
    for lvl in range(n + 1):
        rooms = []
        if lvl < n:
            rooms += rooms_of[lvl]
        if lvl > 0:
            rooms += rooms_of[lvl - 1]
        for p0, p1 in level_segs[lvl]:
            # a span no room of this level stands on tops a lower part (a separate
            # one-storey building beside a taller one): a roof beam
            mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
            roof = lvl == n or (lvl > 0 and not any(_on_edge(r, *mid) for r in rooms_of[lvl])
                                and (p0, p1) not in grid_beams[lvl])
            mark = beam_mark(data, lib, lvl, n, p0, p1, roof)
            cant_ = (hang.get(p0) == lvl) != (hang.get(p1) == lvl) and hang.get(p0, lvl) >= lvl and \
                hang.get(p1, lvl) >= lvl
            if cant_ and hang.get(p0) == lvl:
                p0, p1 = p1, p0                           # the free end last (the calc reads p1 as the tip)
            E["beams"].append({"mark": mark, "level": lvl, "p0": p0,
                               "p1": p1, "z": lvl * H, "ground": lvl == 0,
                               "roof": roof})
            if cant_:
                E["beams"][-1]["cant"] = True             # คานยื่น of a hanging room (ระเบียงยื่น)
            if (p0, p1) in grid_beams[lvl]:
                E["beams"][-1]["grid_beam"] = True        # on a grid line, across a room (no wall on it)
            beam_at[(lvl, p0, p1)] = mark
    deck_cb, deck_edges, deck_panels = [], [], []
    for c in cant_decks(data):
        lvl = min(max(int(c.get("level", 1)), 0), n)
        dx, dy = CANT_DIRS[c["dir"]]
        L = float(c["L"])
        st = _deck_stations(c, E["beams"], lvl)
        x, y = float(c["x"]), float(c["y"])
        pts = [(x, v) if dx else (v, y) for v in st]
        tips = [(round(p[0] + dx * L, 6), round(p[1] + dy * L, 6)) for p in pts]
        for p, t in zip(pts, tips):
            deck_cb.append({"level": lvl, "x": p[0], "y": p[1], "dir": c["dir"], "L": L, "mark": c.get("beam")})
            E["hang"][t] = min(E["hang"].get(t, lvl), lvl)
        for a, b in zip(tips, tips[1:]):
            deck_edges.append((lvl, a, b, c.get("edge")))
        for p, q in zip(pts, pts[1:]):
            rr = ({"x": min(p[0], p[0] + dx * L), "y": p[1], "w": L, "d": q[1] - p[1]} if dx else
                  {"x": p[0], "y": min(p[1], p[1] + dy * L), "w": q[0] - p[0], "d": L})
            rr.update(name=str(c.get("name") or "พื้นบนคานยื่น"), deck=c["dir"])
            if c.get("loads"):
                rr["loads"] = dict(c["loads"])
            deck_panels.append((lvl, c.get("mark"), rr))
    for cb in cantilevers(data) + deck_cb:
        lvl = min(max(int(cb.get("level", 1)), 0), n)
        x, y, L = float(cb["x"]), float(cb["y"]), float(cb.get("L") or 0.0)
        if L <= 0:
            continue
        dx, dy = CANT_DIRS.get(cb.get("dir"), (1, 0))
        p0 = (x, y)
        p1 = (round(x + dx * L, 6), round(y + dy * L, 6))
        mark = cb.get("mark")
        if mark not in lib or lib[mark].get("kind") != "beam":
            horiz = dy == 0
            mark = next((m for (lv, a, b), m in beam_at.items() if lv == lvl and p0 in (a, b)
                         and (abs(a[1] - b[1]) < 1e-9) == horiz), None) or ROLE_DEFAULT[
                "GB" if lvl == 0 else "RB" if lvl == n else "B"]
        # the same span already a beam (a room's edge — a hanging balcony's cantilever): that beam is the
        # cantilever, free at this end — not a second beam on top of it
        same = next((e for e in E["beams"] if e["level"] == lvl and {tuple(e["p0"]), tuple(e["p1"])} == {p0, p1}), None)
        if same is not None:
            same.update(p0=p0, p1=p1, cant=True)
            if cb.get("mark") in lib and lib[cb["mark"]].get("kind") == "beam":
                same["mark"] = cb["mark"]
            continue
        E["beams"].append({"mark": mark, "level": lvl, "p0": p0, "p1": p1, "z": lvl * H,
                           "ground": lvl == 0, "roof": lvl == n, "cant": True})
    for lvl, a, b, mk in deck_edges:                      # the edge beam over the cantilever tips
        if mk not in lib or lib[mk].get("kind") != "beam":
            mk = ROLE_DEFAULT["GB" if lvl == 0 else "RB" if lvl == n else "B"]
        E["beams"].append({"mark": mk, "level": lvl, "p0": a, "p1": b, "z": lvl * H, "ground": lvl == 0,
                           "roof": lvl == n, "deck_edge": True})
    drop = max(float(s.get("wet_drop") or 0.0), 0.0)
    # ที่จอดรถบนดิน (owner, 8 Dec — D28 as its reference): a car port room of the ground floor is a slab on
    # the ground, CARPORT_ABOVE over it, and the ground beam along its open edges goes down with it, so a
    # car drives in
    lift_ = floor_lift(s)
    park_drop = max(lift_ - CARPORT_ABOVE, 0.0)
    parks = [rm for rm in (rooms_of[0] if rooms_of else []) if is_parking(rm)] if park_drop > 0.05 else []
    for k, rooms in enumerate(rooms_of):
        for rm in rooms:
            park = k == 0 and any(rm is r_ for r_ in parks)
            E["slabs"].append({"mark": slab_mark(lib, rm, k, lift_ >= 0.30 and not park,
                                                 s.get("slab_system", "cast")),
                               "room": rm,
                               "floor": k, "z": k * H,
                               "drop": park_drop if park else drop if is_wet(rm) else 0.0,
                               "parking": park})
    if s.get("roof_slab") and n:
        # พื้นหลังคา ค.ส.ล.: one panel over every room of the top storey, on the roof beams (level n); a copy
        # of the room so the calc, the BOQ and the drawings keep it apart from the room's own floor
        for rm in rooms_of[n - 1]:
            rr = {k_: v_ for k_, v_ in rm.items() if k_ in ("x", "y", "w", "d")}
            rr.update(name=ROOF_SLAB_NAME, under=str(rm.get("name", "")))
            E["slabs"].append({"mark": "SR1" if "SR1" in lib else ROLE_DEFAULT["S2"], "room": rr,
                               "floor": n, "z": n * H, "drop": 0.0, "parking": False, "roof_slab": True})
    # พื้นยื่น ค.ส.ล. (owner 17 Dec): on the beams of its level, in the slab list so the 3-D, the BOQ, the
    # drawings and the calc read the same piece
    for lvl, mk, rr in deck_panels:                       # the deck's panels: slabs on four beams
        if lib.get(mk, {}).get("kind") != "slab":
            mk = ROLE_DEFAULT["S2"]                         # a suspended slab, on beams
        E["slabs"].append({"mark": mk, "room": rr, "floor": lvl, "z": lvl * H, "drop": 0.0, "parking": False,
                           "deck": True})
    for c in cant_slabs(data):
        lvl = min(max(int(c.get("level", 1)), 0), n)      # 0: a terrace on the cantilevered ground beams (owner 31 Dec)
        mk = c.get("mark") if lib.get(c.get("mark"), {}).get("kind") == "slab" else ("SC1" if "SC1" in lib else
                                                                                       ROLE_DEFAULT["S2"])
        E["slabs"].append({"mark": mk, "room": cant_slab_room(c), "floor": lvl, "z": lvl * H, "drop": 0.0,
                           "parking": False, "cant_slab": True})
    if parks:
        others = [r_ for r_ in rooms_of[0] if not any(r_ is q_ for q_ in parks)]
        for e in E["beams"]:
            if e["level"] != 0:
                continue
            mid = ((e["p0"][0] + e["p1"][0]) / 2, (e["p0"][1] + e["p1"][1]) / 2)
            if any(_on_edge(r_, *mid) for r_ in parks) and not any(_on_edge(r_, *mid) for r_ in others):
                e["z"] = -park_drop
    for k, f in enumerate(floors):
        for p0, p1 in segments(f["rooms"]):
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            sides = sum(1 for rm in f["rooms"] if _on_edge(rm, mx, my))
            if sides > 1 and not s.get("inner_walls", True):
                continue
            if open_edge([rm for rm in f["rooms"] if _on_edge(rm, mx, my)], sides,
                         public=s.get("building_kind") == "public"):
                continue                              # ทางเดินโล่ง: no wall across the way
            above = beam_at.get((k + 1, p0, p1)) or ROLE_DEFAULT[
                "RB" if k == n - 1 else "B"]
            L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            out = (0.0, 0.0)
            if sides <= 1 and L > 1e-9:
                nx, ny = -(p1[1] - p0[1]) / L, (p1[0] - p0[0]) / L
                eps = 0.05
                inside = room_at(f["rooms"], mx + nx * eps, my + ny * eps)
                out = (-nx, -ny) if inside is not None else (nx, ny)
            E["walls"].append({
                "floor": k, "p0": p0, "p1": p1, "L": L, "out": out,
                "exterior": sides <= 1, "beam": above,
                "openings": [op for _s, op in
                             _openings_on(p0, p1, f["openings"])]})
        on_wall = {id(op) for wl in E["walls"] if wl["floor"] == k for op in wl["openings"]}
        for op in f["openings"]:
            if id(op) not in on_wall:
                # a door left on an open way (ทางเดินโล่ง, no wall built there): the model has no door, so
                # neither does the bill (owner 25 Dec «ถอดแบบถูกต้องทุกชิ้น»)
                continue
            w, h, sill = opening_size(op, s)
            E["openings"].append({"floor": k, "op": op, "w": w, "h": h,
                                  "sill": sill, "type": op.get("type", "door"),
                                  "name": opening_name(op, s)})
        mine = [stp for stp in f["stairs"] if stair_used(stp, s, n, k)]
        if not mine and k < n - 1 and E["stairs"]:
            # every storey reaches the next (owner, 30 Nov: «4 ชั้น … บันไดต้องมีทุกชั้น»): a storey
            # with no stair of its own takes the one below it, in the same place
            below = [e["st"] for e in E["stairs"] if e["floor"] == max(e_["floor"] for e_ in E["stairs"])]
            mine = [dict(st_, id=f"{st_.get('id', 's')}~{k}", inherited=True) for st_ in below]
        for stp in mine:
            E["stairs"].append({"floor": k, "st": stp})
        for fx in fixtures_in_use(f, [stp for stp in mine], s):
            E["fixtures"].append({"floor": k, "fx": fx})
        # จุดไฟฟ้าที่วางเอง (owner, 3 Dec — from the PDF's plans): lights, switches, sockets, ACs, the consumer unit
        for el in f.get("elec") or []:
            E.setdefault("elec", []).append({"floor": k, "el": el})
    E["walls"] = walls_clear_of_stairs(E)
    E["fixtures"] = fit_fixtures_in_rooms(E)
    from core import wanic_free as FR
    E["free"] = FR.free_of(data)
    return E


STAIR_WALL_EDGE = 0.06     # a wall this close to the stair's edge stands along it (it is kept)


def stair_flight_boxes(stp, s) -> list:
    """The plan boxes (x0, y0, x1, y1) of a stair's flights."""
    out = []
    for f in stair_layout(stp, s)["flights"]:
        (x, y), (dx, dy), L, w = f["p0"], f["d"], f["L"], f["w"]
        xe, ye, nx, ny = x + dx * L, y + dy * L, -dy, dx
        xs = [x + nx * w / 2, x - nx * w / 2, xe + nx * w / 2, xe - nx * w / 2]
        ys = [y + ny * w / 2, y - ny * w / 2, ye + ny * w / 2, ye - ny * w / 2]
        out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def walls_clear_of_stairs(E) -> list:
    """The walls less what stands in a stair's way (owner 20 Dec «บันไดขึ้นชั้น 2 ไม่ตัดผนัง»): an inside wall of
    the floor above over the stair opening, and an inside wall of the stair's own floor across a flight, are
    cut back to the opening's / flight's edge (a wall along the edge stays). Its doors and windows go with the
    piece they are on."""
    s = E["settings"]
    cut = {}
    for e in E.get("stairs") or []:
        try:
            if e["floor"] + 1 < E["n"]:
                cut.setdefault(e["floor"] + 1, []).append(stair_hole(e["st"], s))
            cut.setdefault(e["floor"], []).extend(stair_flight_boxes(e["st"], s))
        except Exception:
            continue
    if not cut:
        return E["walls"]
    m = STAIR_WALL_EDGE
    out = []
    for wl in E["walls"]:
        boxes = [(b[0] + m, b[1] + m, b[2] - m, b[3] - m) for b in cut.get(wl["floor"], [])
                 if b[2] - b[0] > 2 * m and b[3] - b[1] > 2 * m]
        if wl.get("exterior") or not boxes:
            out.append(wl)
            continue
        pieces = clear_of_boxes(wl["p0"], wl["p1"], boxes)
        if len(pieces) == 1 and math.dist(pieces[0][0], wl["p0"]) < 1e-6 and math.dist(pieces[0][1], wl["p1"]) < 1e-6:
            out.append(wl)
            continue
        for a, b in pieces:
            L = math.dist(a, b)
            if L < 0.10:
                continue
            ops = [op for op in wl.get("openings") or []
                   if min(a[0], b[0]) - 1e-6 <= float(op.get("x", 0)) <= max(a[0], b[0]) + 1e-6 and
                   min(a[1], b[1]) - 1e-6 <= float(op.get("y", 0)) <= max(a[1], b[1]) + 1e-6]
            out.append(dict(wl, p0=(a[0], a[1]), p1=(b[0], b[1]), L=L, openings=ops, stair_cut=True))
    return out


def fit_fixtures_in_rooms(E) -> list:
    """Every piece of furniture inside its room's plastered wall faces (owner, 15 Dec: «ตอนขึ้นโมเดล
    ยังมีส่วนที่ล้ำออกมาอยู่ ช่วยปรับให้อยู่ในห้องไม่ล้ำผนัง»): a piece whose footprint crosses a wall —
    left there when the room was moved or made smaller — is slid back in; one that no longer fits the
    room is not shown. Sanitary ware keeps its own bathroom layout. The document is not changed."""
    from core import wanic_catalog as CAT
    out = []
    for e in E.get("fixtures") or []:
        fx = e["fx"]
        if fx.get("type") not in CAT.FURNITURE:
            out.append(e)
            continue
        k = e["floor"]
        rooms = E["floors"][k]["rooms"] if k < len(E["floors"]) else []
        x, y = float(fx.get("x", 0.0)), float(fx.get("y", 0.0))
        rm = next((r for r in rooms if CAT.holds_fixtures(r.get("name")) and
                   float(r["x"]) - 1e-6 <= x <= float(r["x"]) + float(r["w"]) + 1e-6 and
                   float(r["y"]) - 1e-6 <= y <= float(r["y"]) + float(r["d"]) + 1e-6), None)
        fb = _fixture_box(fx)
        if rm is None or fb is None:
            out.append(e)
            continue
        ix0, iy0, ix1, iy1 = room_inner(E, rm, k)
        bw, bd = fb[2] - fb[0], fb[3] - fb[1]
        if bw > ix1 - ix0 + 1e-6 or bd > iy1 - iy0 + 1e-6:
            continue                                  # too big for the room: not shown
        nx = min(max(x, ix0 + bw / 2), ix1 - bw / 2)
        ny = min(max(y, iy0 + bd / 2), iy1 - bd / 2)
        if abs(nx - x) > 1e-6 or abs(ny - y) > 1e-6:
            e = dict(e, fx=dict(fx, x=round(nx, 4), y=round(ny, 4)))
        out.append(e)
    return out


#: ฐานราก (owner, 27 Nov): «ให้ผู้ใช้เลือก ใช้ฐานรากที่ขยายโตขึ้น หรือใช้เสาเข็ม» — auto (owner, 30 Nov):
#: «ไม่ต้องคำนึงว่าอาคารจะมีกี่ชั้น ให้คำนึงถึงแรงต้านของดิน» — spread footings while the soil carries
#: them apart from each other; where the spread footings would crowd (clear gap < ``CROWD_GAP``) the
#: design goes on I piles (``data["foundation_auto"]``, set by the auto-design)
CROWD_GAP = 0.30
FOUNDATION_MODES = {"auto": "อัตโนมัติ (ตามกำลังดิน · ฐานแผ่ชิดกันจึงใช้เสาเข็มตัวไอ)",
                    "spread": "ฐานแผ่ — ขยายฐานให้ดินรับได้", "pile": "ฐานรากบนเสาเข็ม — เพิ่มจำนวนเข็มให้รับได้"}


def foundation_mode(data) -> str:
    """'spread' or 'pile' as the job is set (``data["foundation"]``)."""
    m = str((data or {}).get("foundation") or "auto")
    if m in ("spread", "pile"):
        return m
    return "pile" if (data or {}).get("foundation_auto") == "pile" else "spread"


def crowd_pairs(sides: dict, gap: float = None) -> list:
    """The pairs of square footings closer than ``gap`` clear (``sides`` {(x, y): side m})."""
    gap = CROWD_GAP if gap is None else gap
    pts = list(sides.items())
    out = []
    for i, ((xa, ya), sa) in enumerate(pts):
        for (xb, yb), sb in pts[i + 1:]:
            dx, dy = abs(xa - xb), abs(ya - yb)
            half = (sa + sb) / 2
            if dx < half + gap and dy < half + gap:
                out.append(((xa, ya), (xb, yb)))
    return out


def crowd_needs_piles(sides: dict, gap: float = None) -> bool:
    """Spread footings that crowd go on piles only when a pair cannot make one combined footing: a
    footing crowding two others (a row of them) — a lone close pair is combined (10 Dec review: two
    columns 1.00 m apart sent the whole house onto piles)."""
    seen = {}
    for a, b in crowd_pairs(sides, gap):
        for k in (a, b):
            seen[k] = seen.get(k, 0) + 1
    return any(n > 1 for n in seen.values())


def footings_crowd(sides: dict, gap: float = None) -> bool:
    """``sides`` {(x, y): side m}: two square footings closer than ``gap`` (clear, m) on a grid
    line — the spread footings «ติดกัน» the owner sends to piles."""
    gap = CROWD_GAP if gap is None else gap
    pts = list(sides.items())
    for i, ((xa, ya), sa) in enumerate(pts):
        for (xb, yb), sb in pts[i + 1:]:
            dx, dy = abs(xa - xb), abs(ya - yb)
            if dx > 8 or dy > 8:
                continue
            half = (sa + sb) / 2
            if dx < half + gap and dy < half + gap:          # the squares (plus the gap) overlap
                return True
    return False


def pile_edge(b: float) -> float:
    """The pile centre from the cap edge (m): b/2 + 0.15 (the course), the concrete beside the pile
    at least half the pile (กฎกระทรวงฐานราก 2566 ข้อ 22 (2)) and never under 0.25."""
    return max(b / 2 + 0.15, b, 0.25)


#: ACI 318 13.4.2.1: a pile cap at least 30 cm deep over its bottom bars
PILE_CAP_D_MIN = 0.30


def pile_cap_size(n: int, b: float) -> dict:
    """Pile cap for ``n`` piles of width ``b``: spacing ≥ 3b (≥ 0.60 m, กฎกระทรวงฐานราก 2566 ข้อ 21), the
    pile centre ≥ b/2 + 0.15 m from the cap edge and the concrete beside the pile ≥ b/2 (ข้อ 22 (2));
    {"w", "l", "t", "s", "e"} (m)."""
    s = max(3.0 * b, 0.60)
    e = pile_edge(b)
    if n <= 1:
        w = l_ = max(2 * e, 2 * b)                     # F1: at least twice the pile (course, Lesson 16)
    elif n == 2:
        w, l_ = s + 2 * e, 2 * e
    elif n == 3:                                       # the triangle's centroid on the column (course F3):
        w, l_ = s + 2 * e, s * 0.866 / 0.75 + 2 * e      # the pair H/3 below it, the apex 2H/3 above
    elif n == 4:
        w = l_ = s + 2 * e
    elif n == 5:
        w = l_ = s * 1.415 + 2 * e
    elif n == 6:
        w, l_ = 2 * s + 2 * e, s + 2 * e
    else:
        w = l_ = 2 * s + 2 * e
    t = 0.40 if n <= 1 else 0.50 if n <= 4 else 0.60 if n <= 6 else 0.75
    if n <= 1:                                         # F1 on one pile: as thick as twice the pile (course, Lesson 16)
        t = max(t, math.ceil(2 * b * 20 - 1e-9) / 20)
    # the depth over the bottom bars ≥ 30 cm on piles (ACI 318 13.4.2.1 · วสท. ฐานราก; 16 Dec review of the
    # owner's 2-storey pool villa: F1 0.40 m thick had d = 23.4 cm): over the pile heads and a DB16 mesh
    t = max(t, math.ceil((PILE_CAP_D_MIN + (0.15 if n <= 1 else 0.075) + 0.016) * 20 - 1e-9) / 20)

    def up(v):
        return math.ceil(v * 20 - 1e-9) / 20
    return {"w": up(w), "l": up(l_), "t": t, "s": s, "e": e}


def pile_points(f, x, y):
    """Pile centres under a footing (1–9 piles, else none)."""
    n = int(f.get("piles") or 0)
    if n <= 0:
        return []
    if f.get("pile_xy"):                           # ฐานรากร่วมบนเสาเข็ม: laid out by its own design
        return [(x + float(dx), y + float(dy)) for dx, dy in f["pile_xy"]][:n]
    e = f.get("pile_e")
    if not e and n >= 2:                           # the cap's own layout: the pile centre b/2 + 0.15 from the edge
        e = pile_edge(float(f.get("pile_b") or 0.18))                # (course F2–F5: 1.50 cap, D30 → 0.90 apart)
        e = min(e, (float(f["w"]) if n == 2 else min(float(f["w"]), float(f["l"]))) / 4)   # never closer than w/2
    if e:                                          # laid out by pile_cap_size
        e = float(e)
        hx, hy = float(f["w"]) / 2 - e, float(f["l"]) / 2 - e
        if n == 1:
            return [(x, y)]
        if n == 2:
            return [(x - hx, y), (x + hx, y)]
        if n == 3:                                 # the group's centroid on the column: H = 1.5·hy
            return [(x - hx, y - hy / 2), (x + hx, y - hy / 2), (x, y + hy)]
        if n == 4:
            return [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy)]
        if n == 5:
            return [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy), (x, y)]
        return _group(n, x, y, hx, hy)
    dx, dy = float(f["w"]) / 4, float(f["l"]) / 4
    return _group(n, x, y, dx, dy)


def _group(n, x, y, hx, hy):
    """n piles symmetric about the column (owner 30 Dec «การวางเสาเข็มอย่างสมดุล»): the group's centroid on the
    column for every n — 7 is the 3 × 3 less two opposite corners, 8 the 3 × 3 less its centre (the first 7 or 8 of
    the 3 × 3 put the centroid off the column)."""
    if n == 1:
        return [(x, y)]
    if n == 2:
        return [(x - hx, y), (x + hx, y)]
    if n == 3:                                     # the group's centroid on the column: H = 1.5·hy
        return [(x - hx, y - hy / 2), (x + hx, y - hy / 2), (x, y + hy)]
    if n == 4:
        return [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy)]
    if n == 5:
        return [(x - hx, y - hy), (x + hx, y - hy), (x + hx, y + hy), (x - hx, y + hy), (x, y)]
    if n == 6:
        return [(x + i * hx, y + j * hy) for j in (-1, 1) for i in (-1, 0, 1)]
    grid = [(x + i * hx, y + j * hy) for j in (-1, 0, 1) for i in (-1, 0, 1)]
    if n == 7:
        return [p for p in grid if p not in ((x - hx, y - hy), (x + hx, y + hy))]
    if n == 8:
        return [p for p in grid if p != (x, y)]
    return grid


_B4_OK = {}


def _b4_ok(label: str, key: str) -> bool:
    """A size the มอก. tables added (owner 22 Dec) is offered to the automatic design only when no element of it
    is slender in compression (AISC 360 B4.1, Q = 1) and λ/λr ≤ 0.50: C 100×50×20×1.6 was picked as the lightest purlin and then
    failed its section check under the design reserve. The sizes offered before the tables stay as they were."""
    if label in (P.FAMILIES[key].get("base") or ()):
        return True
    if label not in _B4_OK:
        from core import wanic_calc as C
        try:
            a = C.aisc_b4(label, 2450.0, 2.04e6)
        except Exception:                       # noqa: BLE001 - a size the check cannot read is not offered
            a = {"comp": "slender"}
        # λ/λr ≤ 0.50 too: the B4.1 check is held to the design reserve like any member (max_use 0.5 → C 75×45×15×2
        # at 0.53 failed); the sizes offered before the tables are not filtered (as before)
        _B4_OK[label] = not a or (a.get("comp") != "slender" and float(a.get("lam") or 0.0) <= 0.50)
    return _B4_OK[label]


def steel_presets() -> list[tuple[str, str, dict]]:
    """Every steel preset as (label, family, params) — the sizes whose elements pass AISC 360 B4.1."""
    out = []
    for key in ("lc", "c", "box", "h", "i", "l", "pipe"):
        for label, p in P.FAMILIES[key]["presets"]:
            if _b4_ok(label, key):
                out.append((label, key, dict(p)))
    # the timber sections (โครงหลังคาไม้)
    for label, p in P.FAMILIES["rect"]["presets"]:
        if label.startswith("ไม้"):
            out.append((label, "rect", dict(p)))
    return out


#: โครงหลังคาไม้: the members of a timber roof (ไม้เนื้อแข็ง), as the
#: standard drawings size them
TIMBER_FRAME = {"ridge": 'ไม้ 2"×8" (50×200)', "hip": 'ไม้ 2"×8" (50×200)',
                "rafter": 'ไม้ 2"×6" (50×150)', "purlin": 'ไม้ 1½"×3" (38×75)',
                "post": 'ไม้ 2"×6" (50×150)', "wallplate": 'ไม้ 2"×6" (50×150)',
                "tiebeam": 'ไม้ 2"×6" (50×150)', "strut": 'ไม้ 2"×4" (50×100)'}
STEEL_FRAME = {"ridge": "C 150×65×20×3.2", "hip": "C 150×65×20×3.2",
               "rafter": "C 150×65×20×3.2", "purlin": "C 75×45×15×2.3",
               "post": "C 100×50×20×2.3", "wallplate": "C 150×65×20×3.2",
               "tiebeam": "C 150×65×20×3.2", "strut": "C 100×50×20×2.3"}


def is_timber(label: str) -> bool:
    return str(label).startswith("ไม้")


def frame_word(label: str) -> str:
    return "โครงหลังคาไม้" if is_timber(label) else "โครงหลังคาเหล็ก"


def frame_boq(label: str, steel: str = "โครงหลังคาเหล็ก + ทาสีกันสนิม") -> str:
    return "โครงหลังคาไม้ + ทาน้ำยากันปลวก" if is_timber(label) else steel


def steel_lookup(label: str):
    for key in ("lc", "c", "box", "h", "i", "l", "pipe"):     # every size, offered to the design or not
        for lab, p in P.FAMILIES[key]["presets"]:
            if lab == label:
                return key, dict(p)
    for lab, fam, p in steel_presets():                      # the timber sections
        if lab == label:
            return fam, p
    return "lc", dict(P.FAMILIES["lc"]["presets"][0][1])


# ---------------------------------------------------------------------------
# Plan geometry
# ---------------------------------------------------------------------------

def _r(v: float) -> float:
    return round(float(v), 3)


def room_corners(room):
    x, y, w, d = (float(room[k]) for k in ("x", "y", "w", "d"))
    return [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]


def floor_area_m2(data) -> float:
    """The floor area of every room slab (the drawings' «พื้นที่ใช้สอยรวม»), m²."""
    try:
        return float(sum(sl["room"]["w"] * sl["room"]["d"] for sl in room_slabs(elements(data))))
    except Exception:                                    # noqa: BLE001 — a plan the elements cannot read
        return 0.0


CARPORT_SPAN_MAX = 5.0       # กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 ข้อ (๑): ช่วงคานตั้งแต่ 5 เมตรขึ้นไป


def carport_nodes(rooms, s=None) -> list:
    """The extra columns of a car port (owner 31 Dec «กรณีโรงจอดรถ … เพิ่มเสา 1 ต้น ก็จะไม่เข้าข่ายวิศวกรรมควบคุม»):
    on each side of a ที่จอดรถ / โรงจอดรถ room of 5 m or more, the fewest columns that leave every span under
    5 m (กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 ข้อ (๑) — a beam span of 5 m or more is controlled work); a
    column goes on the line of a house wall or corner that falls in the side (as the house's grid), else at
    even spacing. ``settings.carport_split`` False keeps the four corners only."""
    if (s or {}).get("carport_split") is False:
        return []
    out = set()
    others = [rm for rm in rooms if not str(rm.get("name", "")).startswith(("ที่จอดรถ", "โรงจอดรถ"))]
    for rm in rooms:
        if not str(rm.get("name", "")).startswith(("ที่จอดรถ", "โรงจอดรถ")):
            continue
        x0, y0 = _r(rm["x"]), _r(rm["y"])
        x1, y1 = _r(float(rm["x"]) + float(rm["w"])), _r(float(rm["y"]) + float(rm["d"]))
        for axis, lo, hi, fixed in (("y", y0, y1, (x0, x1)), ("x", x0, x1, (y0, y1))):
            L = hi - lo
            if L < CARPORT_SPAN_MAX - 1e-9:
                continue
            k = math.ceil(L / (CARPORT_SPAN_MAX - 0.01))        # pieces, each under 5 m
            lines = sorted({_r(v) for o in others for v in ((o["y"], float(o["y"]) + float(o["d"])) if axis == "y"
                                                             else (o["x"], float(o["x"]) + float(o["w"])))
                            if lo + 0.5 < v < hi - 0.5})
            cuts = []
            prev = lo
            for i in range(1, k):
                want = lo + L * i / k
                ok = [v for v in lines if v > prev + 0.5 and v - prev < CARPORT_SPAN_MAX - 1e-6
                      and hi - v < CARPORT_SPAN_MAX * (k - i) - 1e-6]
                c = min(ok, key=lambda v: abs(v - want)) if ok else _r(want)
                cuts.append(c)
                prev = c
            if (hi - prev) >= CARPORT_SPAN_MAX - 1e-9:            # the wall lines would not do it: even spacing
                cuts = [_r(lo + L * i / k) for i in range(1, k)]
            for c in cuts:
                for f in fixed:
                    out.add((f, c) if axis == "y" else (c, f))
    # a side against the house already has its columns (the house's corners): only the open sides need them
    house = set(nodes(others))
    return sorted(p for p in out if p not in house and not any(_on_edge(o, p[0], p[1]) for o in others))


def nodes(rooms) -> list[tuple[float, float]]:
    """Column points: every room corner, once."""
    seen = {}
    for rm in rooms:
        for p in room_corners(rm):
            seen[(_r(p[0]), _r(p[1]))] = True
    return sorted(seen)


def entry_doors(data, style="D1", min_len=1.0) -> int:
    """A door on every new wall between a house's porch / ชาน / car park and its hall or corridor that
    has no opening yet (``entry_edge``): in the middle of the longest such stretch per pair of rooms. Returns
    how many doors were added. Public buildings keep their open ways."""
    s = settings_of(data)
    if s.get("building_kind") == "public":
        return 0
    added = 0
    for f in data.get("floors") or []:
        rooms = f.get("rooms") or []
        best = {}
        for p0, p1 in segments(rooms):
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            on = [rm for rm in rooms if _on_edge(rm, mx, my)]
            if len(on) != 2 or not entry_edge(on[0], on[1]):
                continue
            L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            key = tuple(sorted((id(on[0]), id(on[1]))))
            if best.get(key) is None or L > best[key][0]:
                best[key] = (L, p0, p1, on)
        ops = f.setdefault("openings", [])
        for L, p0, p1, on in best.values():
            if L < min_len:
                continue
            # one door is enough between the two rooms, wherever on their shared edges
            if any(_on_edge(on[0], float(o["x"]), float(o["y"])) and _on_edge(on[1], float(o["x"]), float(o["y"]))
                   for o in ops):
                continue
            w = 0.90 if style not in ("D10",) else 1.60
            code = style if w + 0.30 <= L else "D1"
            if 0.90 + 0.30 > L:
                continue
            ops.append({"type": "door", "x": round((p0[0] + p1[0]) / 2, 3), "y": round((p0[1] + p1[1]) / 2, 3),
                        "style": code, "id": f"oe{len(ops) + 1}"})
            added += 1
    return added


def segments(rooms, extra_nodes=()) -> list[tuple[tuple, tuple]]:
    """Beam spans: room edges split at every column standing on them, each
    span once."""
    pts = set(nodes(rooms)) | {(_r(a), _r(b)) for a, b in extra_nodes}
    out = set()
    for rm in rooms:
        c = [(_r(a), _r(b)) for a, b in room_corners(rm)]
        for i in range(4):
            a, b = c[i], c[(i + 1) % 4]
            if a == b:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            on = []
            for p in pts:
                # Collinear with the edge and within it.
                cross = (p[0] - a[0]) * dy - (p[1] - a[1]) * dx
                if abs(cross) > 1e-6 * length:
                    continue
                t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (length ** 2)
                if -1e-9 <= t <= 1 + 1e-9:
                    on.append((t, p))
            on.sort()
            for (_t0, p0), (_t1, p1) in zip(on, on[1:]):
                if p0 != p1:
                    out.add(tuple(sorted((p0, p1))))
    return sorted(out)


def grid_of(s):
    """The drawing's column grid (``settings.column_grid`` = {"x": [...], "y": [...]}, metres) or None — with a
    grid the columns stand on its intersections only (the engineer's set), not at every room corner."""
    g = (s or {}).get("column_grid") or {}
    if not isinstance(g, dict):
        return None
    try:
        gx = sorted({_r(v) for v in g.get("x") or []})
        gy = sorted({_r(v) for v in g.get("y") or []})
    except (TypeError, ValueError):
        return None
    return (gx, gy) if gx and gy else None


def _near(v, lines, tol=1e-3) -> bool:
    return any(abs(v - g) < tol for g in lines)


def grid_nodes(rooms, grid) -> list:
    """The grid's intersections that lie on a room edge but are no room corner (a column in a wall)."""
    if not grid:
        return []
    gx, gy = grid
    have = set(nodes(rooms))
    out = set()
    for rm in rooms:
        x0, y0 = _r(rm["x"]), _r(rm["y"])
        x1, y1 = _r(float(rm["x"]) + float(rm["w"])), _r(float(rm["y"]) + float(rm["d"]))
        for x in gx:
            for y in gy:
                on_h = (abs(y - y0) < 1e-6 or abs(y - y1) < 1e-6) and x0 - 1e-6 <= x <= x1 + 1e-6
                on_v = (abs(x - x0) < 1e-6 or abs(x - x1) < 1e-6) and y0 - 1e-6 <= y <= y1 + 1e-6
                if (on_h or on_v) and (x, y) not in have:
                    out.add((x, y))
    return sorted(out)


def grid_beam_segments(rooms, grid, segs) -> list:
    """The beams along the column grid where no wall is (a grid line across a room — the engineer's set has a
    beam on every grid line): pieces between the grid's crossings, over each room the line cuts through
    (not over a stair opening), the ones a room edge already gives left out."""
    if not grid:
        return []
    gx, gy = grid
    have = {tuple(sorted(sg)) for sg in segs}
    out = []
    for ax, lines, cross in (("x", gy, gx), ("y", gx, gy)):
        for g in lines:
            spans = []
            for rm in rooms:
                if "บันได" in str(rm.get("name") or ""):
                    continue
                x0, y0 = float(rm["x"]), float(rm["y"])
                x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
                a, b, lo, hi = (y0, y1, x0, x1) if ax == "x" else (x0, x1, y0, y1)
                if a + 0.05 < g < b - 0.05:
                    spans.append((_r(lo), _r(hi)))
            for lo, hi in spans:
                cuts = sorted({lo, hi} | {v for v in cross if lo + 1e-6 < v < hi - 1e-6})
                for u, v in zip(cuts, cuts[1:]):
                    p0, p1 = ((u, g), (v, g)) if ax == "x" else ((g, u), (g, v))
                    key = tuple(sorted((p0, p1)))
                    if key not in have:
                        have.add(key)
                        out.append(key)
    return sorted(out)


def _lines_through(segs) -> dict:
    """{node: {(axis, c): (lo, hi)}} — the beam lines that run straight on through a node (a span each side),
    with the stretch of the line they belong to."""
    by_line: dict = {}
    for p0, p1 in segs:
        horiz = abs(p0[1] - p1[1]) < 1e-6
        key = ("x", p0[1]) if horiz else ("y", p0[0])
        i = 0 if horiz else 1
        by_line.setdefault(key, []).append((min(p0[i], p1[i]), max(p0[i], p1[i])))
    out: dict = {}
    for (ax, c), spans in by_line.items():
        spans.sort()
        stretches, cur = [], [spans[0]]
        for a, b in spans[1:]:
            if a > cur[-1][1] + 1e-6:
                stretches.append(cur)
                cur = []
            cur.append((a, b))
        stretches.append(cur)
        for st in stretches:
            lo, hi = st[0][0], max(b for _a, b in st)
            for a, _b in st[1:]:                       # every inner joint of the stretch
                p = (a, c) if ax == "x" else (c, a)
                out.setdefault(p, {})[(ax, c)] = (lo, hi)
    return out


#: two column points nearer than this on one line keep one column (owner 20 Dec)
CLOSE_COLS = 0.60


def stair_nodes(floors, s, level_segs) -> set:
    """The inside column points that stand in a stair's flight (owner 27 Dec «เสาวางกลางบันไดไม่ถูกต้อง ขยับบันได หรือ
    ย้ายเสา หากไม่ได้ ให้เอาเสาออก»): the stair was moved clear first where it could be (wanic_house_gallery.fit_stair);
    the points left inside a flight keep no column — a beam line running on through carries them
    (:func:`grid_columns`). Points on the building's outline keep theirs."""
    pts = {p for segs in level_segs.values() for a, b in segs for p in (a, b)}
    out = set()
    rooms = [r for f in floors for r in f["rooms"]]
    for f in floors:
        for st in f.get("stairs") or []:
            try:
                boxes = stair_flight_boxes(st, s)
            except Exception:                        # noqa: BLE001 - a stair that cannot be laid out
                continue
            for p in pts:
                if any(b[0] + 0.05 < p[0] < b[2] - 0.05 and b[1] + 0.05 < p[1] < b[3] - 0.05 for b in boxes) \
                        and not _on_outline(p, rooms):
                    out.add(p)
    return out


def _on_outline(p, rooms) -> bool:
    """A point on the building's outside: a step off it in some direction lands in no room."""
    for dx, dy in ((0.06, 0.06), (0.06, -0.06), (-0.06, 0.06), (-0.06, -0.06)):
        if room_at(rooms, p[0] + dx, p[1] + dy) is None:
            return True
    return False


def grid_columns(level_segs, grid, banned=()) -> tuple:
    """(the nodes that keep no column, {(level, node): (axis, c) of the beam line that carries it}) — a node off
    the grid has no column when at every level a beam line runs on through it; that line carries the beams
    that end or cross there (the one on a grid line first, else the longest); a node that would close a loop
    of beams resting on each other keeps its column."""
    gx, gy = grid if grid else ((), ())
    pts = {p for segs in level_segs.values() for a, b in segs for p in (a, b)}
    off = {p for p in pts if not (_near(p[0], gx) and _near(p[1], gy))} if grid else set()
    through = {lv: _lines_through(segs) for lv, segs in level_segs.items()}

    def runs_on(p):
        return all(p in through[lv] for lv, segs in level_segs.items() if any(p in (a, b) for a, b in segs))
    # ต่อม่อ 2 ต้นชิดกัน (owner 20 Dec «ให้มีต่อม่อต้นเดียว»): of two column points closer than CLOSE_COLS on one
    # line, the one a beam line runs on through keeps no column (the off-grid one first) — one column, one stump
    close = set()
    ends = {}
    for segs in level_segs.values():
        for a, b in segs:
            for e in (a, b):
                ends[e] = ends.get(e, 0) + 1
    for p in sorted(pts):
        for q in sorted(pts):
            if q <= p or p in close or q in close:
                continue
            same_x, same_y = abs(p[0] - q[0]) < 1e-6, abs(p[1] - q[1]) < 1e-6
            if not ((same_x and 1e-6 < abs(p[1] - q[1]) < CLOSE_COLS) or
                    (same_y and 1e-6 < abs(p[0] - q[0]) < CLOSE_COLS)):
                continue
            # the off-grid one first, then the one fewer beams frame into (the ground beam's own node stays)
            for r in sorted((p, q), key=lambda r: (r not in off, ends.get(r, 0), r)):
                if runs_on(r):
                    close.add(r)
                    break
    banned = set(banned) & pts
    if not off and not close and not banned:
        return set(), {}
    free = set()
    for p in off | close | banned:
        ok = True
        for lv, segs in level_segs.items():
            if any(p in (a, b) for a, b in segs) and p not in through[lv]:
                ok = False
                break
        if ok:
            free.add(p)
    while True:
        carry = {}
        for lv, segs in level_segs.items():
            for p in free:
                lines = through[lv].get(p)
                if not lines:
                    continue
                def rank(item):
                    (ax, c), (lo, hi) = item
                    on = _near(c, gy) if ax == "x" else _near(c, gx)
                    return (1 if on else 0, hi - lo)
                carry[(lv, p)] = max(lines.items(), key=rank)[0]
        # a loop of lines resting on each other: give one of its nodes its column back
        bad = None
        for lv, segs in level_segs.items():
            dep: dict = {}
            for (lv_, p), car in carry.items():
                if lv_ != lv:
                    continue
                for a, b in segs:
                    if p in (a, b):
                        horiz = abs(a[1] - b[1]) < 1e-6
                        ln = ("x", a[1]) if horiz else ("y", a[0])
                        if ln != car:
                            dep.setdefault(ln, set()).add((car, p))
            state: dict = {}

            def visit(ln):
                state[ln] = 1
                for car, p in dep.get(ln, ()):
                    if state.get(car) == 1:
                        return p
                    if not state.get(car):
                        q = visit(car)
                        if q is not None:
                            return q
                state[ln] = 2
                return None
            for ln in list(dep):
                if not state.get(ln):
                    bad = visit(ln)
                    if bad is not None:
                        break
            if bad is not None:
                break
        if bad is None:
            return free, carry
        free.discard(bad)


def outline_segments(rooms) -> list:
    """The plan's outer edges (the exterior walls / ring beams): segments
    on the edge of only one room."""
    out = []
    for p0, p1 in segments(rooms):
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        if sum(1 for rm in rooms if _on_edge(rm, mx, my)) <= 1:
            out.append((p0, p1))
    return out


def footprint(rooms):
    xs = [p[0] for rm in rooms for p in room_corners(rm)]
    ys = [p[1] for rm in rooms for p in room_corners(rm)]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def snap_room(room, others, grid=0.5, reach=0.3):
    """Snap a dragged room: its edges to the other rooms' edges within
    ``reach`` (metres), else its corner to the grid."""
    x, y, w, d = (float(room[k]) for k in ("x", "y", "w", "d"))

    def best(v, size, lines):
        cand = []
        for ln in lines:
            for off in (0.0, size):
                if abs(v + off - ln) <= reach:
                    cand.append((abs(v + off - ln), ln - off))
        if cand:
            return min(cand)[1]
        return round(v / grid) * grid if grid > 0 else v
    xs = [p[0] for o in others for p in room_corners(o)]
    ys = [p[1] for o in others for p in room_corners(o)]
    out = dict(room)
    out["x"], out["y"] = _r(best(x, w, xs)), _r(best(y, d, ys))
    return out


# ---------------------------------------------------------------------------
# Doors, windows, stairs (plan helpers)
# ---------------------------------------------------------------------------

def snap_to_segment(x, y, segs, reach=0.4):
    """The nearest point on a beam span within ``reach`` metres:
    ``(px, py, (p0, p1))`` or ``None``."""
    best = None
    for p0, p1 in segs:
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L2 = dx * dx + dy * dy
        if L2 < 1e-12:
            continue
        t = max(0.0, min(1.0, ((x - p0[0]) * dx + (y - p0[1]) * dy) / L2))
        px, py = p0[0] + t * dx, p0[1] + t * dy
        dist = math.hypot(x - px, y - py)
        if dist <= reach and (best is None or dist < best[0]):
            best = (dist, (_r(px), _r(py), (p0, p1)))
    return None if best is None else best[1]


def opening_overlaps(op, openings, rooms, s, gap=0.02) -> list:
    """The doors/windows of ``openings`` that ``op`` rides over on the same
    wall (their frames overlapping, or closer than ``gap``): [op…]."""
    segs = segments(rooms or [])
    hit = snap_to_segment(float(op["x"]), float(op["y"]), segs, 0.1)
    if hit is None:
        return []
    (p0, p1) = hit[2]
    L = math.dist(p0, p1) or 1.0
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    t0 = (hit[0] - p0[0]) * ux + (hit[1] - p0[1]) * uy
    w0 = opening_size(op, s)[0]
    out = []
    for o in openings or []:
        if o is op or (op.get("id") and o.get("id") == op.get("id")):
            continue
        ox, oy = float(o["x"]), float(o["y"])
        # on the same wall line (perpendicular distance), within the span
        if abs((ox - p0[0]) * uy - (oy - p0[1]) * ux) > 0.1:
            continue
        t = (ox - p0[0]) * ux + (oy - p0[1]) * uy
        if t < -0.05 or t > L + 0.05:
            continue
        w = opening_size(o, s)[0]
        if abs(t - t0) < (w + w0) / 2 + gap - 1e-6:
            out.append(o)
    return out


#: ระยะจากผิวเสาถึงขอบวงกบ เมื่อวางประตู/หน้าต่างชิดเสา (ม.)
SLOT_GAP = 0.25


def opening_slots(p0, p1, w, col_b, gap=SLOT_GAP) -> list:
    """The three places a door or window may stand on a span (distance of
    its centre from p0): the middle, and next to either column with
    ``gap`` between the column face and the frame — the tidy elevation
    every opening of the plan shares. A span too short for a side slot
    has the middle only."""
    L = math.dist(p0, p1)
    mid = L / 2
    # a short span (a 1.50 ม. bathroom wall): the frame tight to the column, 5 ซม. off its face — every door
    # can stand at the left edge, the right edge or the middle (owner, 7 Dec «ให้สามารถวางติดริมได้»)
    for g in (gap, 0.05):
        left = col_b / 2 + g + w / 2
        right = L - col_b / 2 - g - w / 2
        if left < mid - 0.05:
            return [left, mid, right]
    return [mid]


def snap_opening(x, y, w, segs, col_b, gap=SLOT_GAP, reach=0.4):
    """``(px, py, (p0, p1))``: the slot of :func:`opening_slots` nearest
    the click on the nearest span, or ``None``."""
    hit = snap_to_segment(x, y, segs, reach)
    if hit is None:
        return None
    px, py, (p0, p1) = hit
    L = math.dist(p0, p1)
    if L < 1e-9:
        return None
    s_ = math.dist(p0, (px, py))
    best = min(opening_slots(p0, p1, w, col_b, gap), key=lambda c: abs(c - s_))
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    return (_r(p0[0] + ux * best), _r(p0[1] + uy * best), (p0, p1))


def window_sill(s, h) -> float:
    """A window's sill so its head lines up with the door heads
    (``head_h``, 2.00 ม.) — the usual rule of the standard drawings."""
    return round(max(float(s.get("head_h", 2.0)) - float(h), 0.30), 3)


def _openings_on(p0, p1, openings, tol=0.06):
    """Openings standing on span p0→p1: [(s, opening)] with ``s`` the
    distance of its centre from p0."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    out = []
    if L < 1e-9:
        return out
    ux, uy = dx / L, dy / L
    for op in openings:
        ox, oy = float(op["x"]) - p0[0], float(op["y"]) - p0[1]
        s = ox * ux + oy * uy
        if abs(ox * uy - oy * ux) <= tol and -1e-6 <= s <= L + 1e-6:
            out.append((s, op))
    out.sort(key=lambda t: t[0])
    return out


def opening_size(op, s):
    """(width, height, sill) of an opening: its own, else its type's
    (:mod:`core.wanic_catalog`) when it has one, else the settings'."""
    from core.wanic_catalog import opening_type
    _code, spec = opening_type(op)
    styled = bool(op.get("style"))
    if op.get("type") == "window":
        dw, dh = (spec["w"], spec["h"]) if styled else (s["win_w"], s["win_h"])
        dsill = window_sill(s, float(op.get("h") or dh)) if styled else s["win_sill"]
        return (float(op.get("w") or dw), float(op.get("h") or dh),
                float(op.get("sill") if op.get("sill") is not None
                      else dsill))
    dw, dh = (spec["w"], spec["h"]) if styled else (s["door_w"], s["door_h"])
    return (float(op.get("w") or dw), float(op.get("h") or dh), 0.0)


def opening_name(op, s):
    from core.wanic_catalog import opening_type
    w, h, _sill = opening_size(op, s)
    code, spec = opening_type(op)
    return f"{code} {spec['name']} {w:.2f}×{h:.2f} ม."


_DIRS = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]


def stair_geometry(st, s):
    """(risers, run length, rise) of a flight for the floor height."""
    H = float(s["floor_h"])
    # a stair's own riser limit first (the drawing's single flight fitted at the law's 0.18 / 0.20 m —
    # wanic_house_gallery.fit_stair), else the building's
    rm = float((st or {}).get("riser_max") or s["riser_max"])
    n = max(2, math.ceil(H / max(rm, 0.05) - 1e-9))
    return n, n * float(s["going"]), H


STAIR_W_AUTO = 1.00                    # the auto width with two storeys or more


def stair_width(st, s) -> float:
    """A flight's width: its own, else the default (``stair_w``); a default
    of 0 is «auto» — 1.00 m (a building of one storey builds no stairs)."""
    return float(st.get("w") or s.get("stair_w") or STAIR_W_AUTO)


def stair_used(st, s, storeys, floor=None) -> bool:
    """Whether a flight is built: always with two storeys or more; on one
    storey only when a width is set (the default 0 means none). Never from
    the top storey of a building of two storeys or more — there is no floor
    above it (owner, 27 Nov: «บันไดจะไม่สร้างชั้นบนสุด»)."""
    if floor is not None and storeys >= 2 and floor >= storeys - 1:
        return False
    return storeys >= 2 or bool(st.get("w") or s.get("stair_w"))


#: stair forms: ช่วงตรง · ตัว L (เลี้ยว 90° ที่ชานพัก) · สองช่วง (กลับทาง 180°)
STAIR_TYPES = {"straight": "บันไดช่วงตรง", "L": "บันไดตัว L (ชานพักเลี้ยว 90°)",
               "U": "บันไดสองช่วง (ชานพักกลับทาง)"}
STAIR_GAP = 0.0                        # the two flights of a U stair joined, one concrete mass (owner, 1 Dec «ต้องเชื่อมต่อแบบนี้»)


def stair_type(st) -> str:
    t = (st or {}).get("type", "straight")
    return t if t in STAIR_TYPES else "straight"


LANDING_D = 1.00                        # the landing's depth along the way up (owner, 1 Dec)


def stair_layout(st, s) -> dict:
    """The flights and landings of a stair in plan: {"flights": [{"p0" (the
    foot, on the centre line), "d" (the way up), "n" (risers), "L" (run),
    "z0" (its start above the floor), "w"}], "landings": [{"pts", "z"}],
    "rect" (the footprint's 4 corners), "R" (riser), "g" (going)}. The
    stair's ``x, y`` is the middle of its footprint; ``dir`` the way up
    of the first flight; ``turn`` "left"/"right" for the L and U forms."""
    n, _L, H = stair_geometry(st, s)
    R_, g = H / n, float(s["going"])
    w = stair_width(st, s)
    typ = stair_type(st)
    sv = -1.0 if (st or {}).get("turn", "left") == "left" else 1.0   # the left of the way up is −t
    fl, ld = [], []                    # in local (r, t): along the way up, across
    if typ == "straight":
        fl.append(((0.0, 0.0), (1.0, 0.0), n, 0.0))
    else:
        n1 = (n + 1) // 2
        n2 = n - n1
        L1 = n1 * g
        fl.append(((0.0, 0.0), (1.0, 0.0), n1, 0.0))
        # ชานพัก ≈ 1.00 m deep (owner, 1 Dec), never less than the stair's width (กฎกระทรวง)
        ldp = max(float(s.get("landing_d") or LANDING_D), w)
        if typ == "L":
            ld.append(((L1, -w / 2), (L1 + ldp, w / 2)))
            fl.append(((L1 + ldp / 2, sv * w / 2), (0.0, sv), n2, n1 * R_))
        else:
            # both flights' soffits meet the landing's soffit on one line at its inner edge (owner, 8 Dec,
            # picture 2 — the upper flight starts right at the landing's edge)
            far = sv * (w + STAIR_GAP + w / 2)
            ld.append(((L1, min(-sv * w / 2, far)), (L1 + ldp, max(-sv * w / 2, far))))
            fl.append(((L1, sv * (w + STAIR_GAP)), (-1.0, 0.0), n2, n1 * R_))
    # the footprint in local coordinates
    rs, ts = [], []
    for (r0, t0), (dr, dt), k, _z in fl:
        L_ = k * g
        for u in (0.0, L_):
            for v in (-w / 2, w / 2):
                rs.append(r0 + dr * u + abs(dt) * v)
                ts.append(t0 + dt * u + abs(dr) * v)
    for (ra, ta), (rb, tb) in ld:
        rs += [ra, rb]
        ts += [ta, tb]
    rc, tc = (min(rs) + max(rs)) / 2, (min(ts) + max(ts)) / 2
    rx, ry = _DIRS[int((st or {}).get("dir", 1)) % 4]
    tx, ty = ry, -rx
    cx, cy = float(st["x"]), float(st["y"])

    def G(r, t):
        r, t = r - rc, t - tc
        return (cx + rx * r + tx * t, cy + ry * r + ty * t)
    out = {"flights": [], "landings": [], "R": R_, "g": g, "w": w, "type": typ, "H": H, "n": n}
    for (r0, t0), (dr, dt), k, z in fl:
        out["flights"].append({"p0": G(r0, t0), "d": (rx * dr + tx * dt, ry * dr + ty * dt), "n": k,
                               "L": k * g, "z0": z, "w": w})
    for (ra, ta), (rb, tb) in ld:
        out["landings"].append({"pts": [G(ra, ta), G(rb, ta), G(rb, tb), G(ra, tb)], "z": fl[0][2] * R_})
    r0_, r1_, t0_, t1_ = min(rs), max(rs), min(ts), max(ts)
    out["rect"] = [G(r0_, t0_), G(r1_, t0_), G(r1_, t1_), G(r0_, t1_)]
    return out


def flight_rect(f) -> list:
    """A flight's 4 corners: foot left, top left, top right, foot right."""
    (x, y), (dx, dy), L, w = f["p0"], f["d"], f["L"], f["w"]
    nx, ny = dy, -dx
    return [(x + nx * w / 2, y + ny * w / 2), (x + dx * L + nx * w / 2, y + dy * L + ny * w / 2),
            (x + dx * L - nx * w / 2, y + dy * L - ny * w / 2), (x - nx * w / 2, y - ny * w / 2)]


def stair_plan(st, s) -> dict:
    """What a plan shows of a stair: outlines (flights and landings), the
    tread lines, and the walking line (the way up) as a polyline."""
    lay = stair_layout(st, s)
    polys, treads, walk = [], [], []
    for f in lay["flights"]:
        a, b, c, d = flight_rect(f)
        polys.append([a, b, c, d])
        for i in range(1, f["n"]):
            t = i / f["n"]
            treads.append(((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t),
                           (d[0] + (c[0] - d[0]) * t, d[1] + (c[1] - d[1]) * t)))
    for ld in lay["landings"]:
        polys.append(ld["pts"])
    fs = lay["flights"]
    w = lay["w"]

    def at(f, u):
        return (f["p0"][0] + f["d"][0] * u, f["p0"][1] + f["d"][1] * u)
    if len(fs) == 1:
        walk = [at(fs[0], 0.0), at(fs[0], fs[0]["L"])]
    elif lay["type"] == "L":
        walk = [at(fs[0], 0.0), at(fs[0], fs[0]["L"] + w / 2), at(fs[1], fs[1]["L"])]
    else:
        walk = [at(fs[0], 0.0), at(fs[0], fs[0]["L"] + w / 2), at(fs[1], -w / 2), at(fs[1], fs[1]["L"])]
    return {"polys": polys, "treads": treads, "walk": walk, "layout": lay}


def stair_rect(st, s):
    """The stair's footprint as 4 corners (for picking and bounds)."""
    return stair_layout(st, s)["rect"]


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

def _tag(g, part, kind, mark, info=None, key=None):
    """Mark a generated group: what made it (part, kind, mark), the short
    ``key`` the takeoff's price lines match (the mark, or e.g. «อกไก่
    C 150×65×20×3.2» — the name members used to carry), and the
    ``info`` rows the Properties panel shows."""
    ext = dict(g.ext or {})
    from core.wanic_copies import new_uid
    ext[EXT_KEY] = {"part": part, "kind": kind, "mark": mark,
                    "key": key or mark, "uid": new_uid()}   # a copy shares it (wanic_copies)
    if info:
        ext[EXT_KEY]["info"] = [[str(k), str(v)] for k, v in info]
    g.ext = ext
    return g


def axis_name(i: int) -> str:
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    return letters[i] if i < len(letters) else f"A{i - len(letters) + 1}"


class Grid:
    """Grid names of the plan (1, 2, 3 … along x; A, B, C … along y), as on
    the plan and the drawings, to say where a member is."""

    def __init__(self, E):
        pts = foot_nodes(E)
        self.xs = sorted({p[0] for p in pts})
        self.ys = sorted({p[1] for p in pts})

    def _near(self, vals, v, name):
        for i, g in enumerate(vals):
            if abs(g - v) < 1e-3:
                return name(i)
        for i in range(len(vals) - 1):                # between two lines
            if vals[i] < v < vals[i + 1]:
                return f"{name(i)}/{name(i + 1)}"
        return f"{v:.2f}"

    def col(self, x):
        return self._near(self.xs, x, lambda i: str(i + 1))

    def row(self, y):
        return self._near(self.ys, y, axis_name)

    def point(self, x, y) -> str:
        return f"{self.row(y)}-{self.col(x)}"

    def span(self, p0, p1) -> str:
        if abs(p0[1] - p1[1]) < 1e-6:                 # along x: on a row line
            a, b = sorted((p0[0], p1[0]))
            return f"แนว {self.row(p0[1])} ({self.col(a)}–{self.col(b)})"
        a, b = sorted((p0[1], p1[1]))
        return f"แนว {self.col(p0[0])} ({self.row(a)}–{self.row(b)})"

    def area(self, rm) -> str:
        x0, y0 = float(rm["x"]), float(rm["y"])
        x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
        return f"{self.row(y0)}–{self.row(y1)} / {self.col(x0)}–{self.col(x1)}"


def _cm(v) -> str:
    return f"{float(v) * 100:g}"


def _floor_name(k) -> str:
    return f"ชั้น {int(k) + 1}"


#: the roof forms (แบบหลังคา) most built in Thailand
#: หลังคาพื้น ค.ส.ล. (ดาดฟ้า): no frame at all — the RC roof slab over the top floor is the roof (kept out of
#: ROOF_TYPES, which are the steel/timber frames)
FLAT_ROOF = "flat"
FLAT_ROOF_NAME = "หลังคาพื้น ค.ส.ล. (ดาดฟ้า ไม่มีโครงหลังคา)"
ROOF_TYPES = {"hip": "ปั้นหยา", "gable": "จั่ว",
              "manila": "มะนิลา (ปั้นหยาผสมจั่ว)", "shed": "เพิงหมาแหงน (ลาดเดียว)",
              "thai": "ทรงไทย (จั่วชัน + ปีกนก)", "double": "จั่วซ้อน (จั่วหน้าลดระดับ)",
              "nordic": "นอร์ดิก (จั่วชัน ชายสั้น)",
              "mini1": "มินิมอล ชุดที่ 1 — หลังคาเรียบ (เพิงลาดต่ำ เชิงชายสูง)",
              "mini2": "มินิมอล ชุดที่ 2 — เพิงต่างระดับ (ห่างกันไม่เกิน 1.00 ม.)",
              "mini3": "มินิมอล ชุดที่ 3 — หลังคาเรียบ + โรงจอดรถ",
              "mini4": "มินิมอล ชุดที่ 4 — โมเดิร์นต่างระดับ ผนังใต้หลังคากรุไม้ฝาลายไม้ + กันสาดหน้าประตู"}
#: ทรงมินิมอล 3 ชุด (owner, 6 Dec «ชุดที่ 1 เป็นหลังคาเรียบ คล้ายทรงหมาแหงน ชุดที่ 2 คล้ายทรงหมาแหงนแต่มีหลังคา
#: ต่างระดับ ห่างกันไม่เกิน 1 เมตร ชุดที่ 3 เพิ่มโรงจอดรถ» · แบบอ้างอิง MD014 MJ301 MD027 MD013): a lean-to
#: in every way (frame, soffit, infill, BOQ), only nearly flat behind a tall plain fascia, a metal-sheet skin
#: (a concrete tile needs ≥ 17°); set 2 split along a room wall, the far half up by ``shed_step``
MINI_RAFTER_SP = 0.80
MINIMAL = {"mini1": 1, "mini2": 2, "mini3": 3, "mini4": 4}
#: ชุดที่ 4 (owner, 8 Dec «เพิ่มทรงมินิมอล ปรับให้เลือกได้ในโปรแกรม» · แบบอ้างอิง D23 D24 D28 D35): the split
#: lean-to of set 2, the wall between the ring beam and the roof clad in wood-look boards (ไม้ฝาสำเร็จรูป
#: ลายไม้), and a small metal-sheet canopy (กันสาด) over every outside door of the ground floor
SPLIT_SETS = (2, 4)


def roof_rects(rooms, s) -> list:
    """The rectangles the roof is laid over: the plan's own (an L / T with its valleys), or one rectangle round
    the whole house («คลุมกรอบสี่เหลี่ยมทั้งหลัง»). A lean-to over an L / T is always the one rectangle (owner
    27 Dec «ต้องให้จันทันยาว แบบนี้ จึงจะถูกต้อง ส่วนที่วงกลมให้ตัดออก»): every rafter runs from eave to eave in
    one plane, the house's rafters reach on over the notch — no short fascia and barge boxed round it. A split
    minimal set keeps its two levels."""
    if s.get("roof_mode") == "bbox":
        return [footprint(rooms)]
    return plan_rectangles(rooms) + (slot_rectangles(rooms) if s.get("roof_slots") else [])


#: a recess in the plan this narrow, between two wings (an entry under the roof), is roofed over
SLOT_MAX = 1.50


def slot_rectangles(rooms) -> list:
    """The narrow recesses between two wings (owner 30 Dec «ยังปิดไม่หมด»: the 1.20 m entry between the front
    bedroom's gable and the porch's left the roof open over the hall): a rectangle over each, run back over the
    full cells behind it as a wing runs into the main block, so its roof meets the wings and the main roof in
    valleys. Returns [(x0, y0, x1, y1)]."""
    xs = sorted({_r(p[0]) for rm in rooms for p in room_corners(rm)})
    ys = sorted({_r(p[1]) for rm in rooms for p in room_corners(rm)})
    nx, ny = len(xs) - 1, len(ys) - 1
    if nx < 3 and ny < 3:
        return []

    def inside(cx, cy):
        return any(rm["x"] - 1e-9 <= cx <= rm["x"] + rm["w"] + 1e-9 and rm["y"] - 1e-9 <= cy <= rm["y"] + rm["d"] + 1e-9
                   for rm in rooms)
    full = [[inside((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2) for j in range(ny)] for i in range(nx)]
    out = []
    for i in range(1, nx - 1):                         # a slot along y: open at the front or the back
        if xs[i + 1] - xs[i] > SLOT_MAX + 1e-9:
            continue
        for j in (0, ny - 1):
            if full[i][j] or not (full[i - 1][j] and full[i + 1][j]):
                continue
            step = 1 if j == 0 else -1
            k = j
            while 0 <= k < ny and not full[i][k] and full[i - 1][k] and full[i + 1][k]:
                k += step
            if not (0 <= k < ny and full[i][k]):
                continue                               # a cut right through the plan: two houses, not a slot
            while 0 <= k + step < ny and full[i][k + step]:
                k += step
            a, b = sorted((j, k))
            out.append((xs[i], ys[a], xs[i + 1], ys[b + 1]))
    for j in range(1, ny - 1):                         # a slot along x: open at the left or the right
        if ys[j + 1] - ys[j] > SLOT_MAX + 1e-9:
            continue
        for i in (0, nx - 1):
            if full[i][j] or not (full[i][j - 1] and full[i][j + 1]):
                continue
            step = 1 if i == 0 else -1
            k = i
            while 0 <= k < nx and not full[k][j] and full[k][j - 1] and full[k][j + 1]:
                k += step
            if not (0 <= k < nx and full[k][j]):
                continue
            while 0 <= k + step < nx and full[k + step][j]:
                k += step
            a, b = sorted((i, k))
            out.append((xs[a], ys[j], xs[b + 1], ys[j + 1]))
    return out
CANOPY_DEPTH, CANOPY_OVER, CANOPY_PITCH = 1.20, 0.40, 8.0
SIDING_TEXT = "ไม้ฝาสำเร็จรูปลายไม้ (ไฟเบอร์ซีเมนต์) ตีซ้อนเกล็ด กรุผนังใต้หลังคา พร้อมโครงคร่าว"
CANOPY_TEXT = "กันสาดหน้าประตู โครงเหล็กกล่อง มุงเหล็กรีดลอน (Metal Sheet) 0.35 มม. พร้อมเชิงชาย"
#: the canopy frame (owner 17 Dec «ทำสามชิ้นนี้ต่อ»): two arms out from the wall and a front tube between them, the
#: 50 × 50 mm box the model draws — checked in :func:`wanic_calc.canopy_checks`
CANOPY_TUBE = "□ 50×50×2.3"
#: the arms: 50 × 50 bent 8.7 mm at the tip of 1.21 m against L/180 = 6.7 (17 Dec) — the next box of the table
CANOPY_ARM, CANOPY_ARM_D = "□ 75×75×3.2", 0.075
MINI_PITCH, MINI_FASCIA, MINI_STEP_MAX = 5.0, 0.40, 1.00
#: the minimal houses' colours (MB Design House references): white walls on a dark grey plinth, oak boards
MINI_WHITE, MINI_GREY, MINI_OAK, MINI_PLINTH = (0.96, 0.96, 0.95), (0.42, 0.42, 0.43), (0.79, 0.58, 0.37), 0.45
#: ชุดที่ 3: the car port beside the house (one car, the standard 3.00 × 6.00 m … with room to open the doors)
CARPORT = ("ที่จอดรถ", 3.50, 6.00)
#: ทรงนอร์ดิก (owner, 2 Dec: «หลังคาอาคาร ให้เพิ่มทรงนอร์ดิกมาด้วย»): a gable at least this steep, its
#: eaves and barges cut nearly flush with the walls, a metal-sheet skin, the gable ends boarded
NORDIC_PITCH, NORDIC_OVERHANG = 35.0, 0.15
#: หลังคาไม่สูงเกินไป (owner 18 Dec «หลังคาทรงนี้ ผมต้องการให้ปรับไม่สูงมากนัก เพราะโครงสร้างจะไม่แข็งแรง และมีปัญหา
#: ในเรื่องแรงลม»): a ready-made house's ridge stands no more than this over the wall plate — the pitch is
#: lowered to it, never below the tile's least (a concrete tile ≥ 17°; the catalogue keeps ≥ 20°)
ROOF_RISE_MAX = {"gable": 2.40, "hip": 2.40, "manila": 2.40, "double": 2.40, "nordic": 3.20}
ROOF_PITCH_FLOOR = {"gable": 20.0, "hip": 20.0, "manila": 20.0, "double": 20.0, "nordic": NORDIC_PITCH}


def low_roof(data) -> float:
    """Lower ``data``'s pitch so the ridge rises no more than :data:`ROOF_RISE_MAX` over the walls (half the
    narrow side of the top storey, plus the eave, at the pitch). Returns the pitch kept."""
    s = data.setdefault("settings", {})
    roof = s.get("roof")
    pitch = float(s.get("pitch") or 30.0)
    if roof not in ROOF_RISE_MAX or not data.get("floors"):
        return pitch
    rooms = [r for r in data["floors"][-1].get("rooms") or []] or data["floors"][0].get("rooms") or []
    if not rooms:
        return pitch
    w = max(float(r["x"]) + float(r["w"]) for r in rooms) - min(float(r["x"]) for r in rooms)
    dd = max(float(r["y"]) + float(r["d"]) for r in rooms) - min(float(r["y"]) for r in rooms)
    run = min(w, dd) / 2.0
    if run <= 0:
        return pitch
    if run * math.tan(math.radians(pitch)) > ROOF_RISE_MAX[roof]:
        pitch = max(math.degrees(math.atan(ROOF_RISE_MAX[roof] / run)), ROOF_PITCH_FLOOR[roof])
        s["pitch"] = round(min(pitch, float(s.get("pitch") or pitch)), 1)
    return float(s.get("pitch") or pitch)
#: เพิงหมาแหงน: the pitch locked at no more than this
SHED_MAX_PITCH = 10.0
#: ทรงไทย: the main gable at least this steep, the skirts (ปีกนก) this gentle
THAI_PITCH, SKIRT_PITCH = 45.0, 20.0
#: ปีกนก: out from the wall no more than this (owner, 2 Dec)
SKIRT_MAX = 1.0

#: the truss forms (แบบโครงถัก) the roof frame can be made as
TRUSS_TYPES = {"kingpost": "ดั้งกลาง + ตุ๊กตา + ค้ำยัน (King Post)",
               "howe": "Howe — ตุ๊กตาทุกช่วง ค้ำยันเอียงเข้าหาดั้ง",
               "pratt": "Pratt — ตุ๊กตาทุกช่วง ค้ำยันเอียงออกหาผนัง",
               "fink": "Fink (W) — ค้ำยันรูปตัว W ไม่มีตุ๊กตา"}

#: members that can be laid single or double (two C back to back)
DOUBLE_KINDS = ("ridge", "hip", "post", "wallplate")


def _member(part, kind, mark, family, params, path, anchor="c", ifc="",
            name=None, closed=False, offset=(0.0, 0.0), info=None, key=None,
            rotation=0.0, mirror=False):
    g = P.build_member({"family": family, "params": params, "path": path,
                        "anchor": anchor, "ifc": ifc, "name": name or mark,
                        "closed": closed, "offset": offset,
                        "rotation": rotation, "mirror": mirror})
    if isinstance(g, str):
        return None
    return _tag(g, part, kind, mark, info, key)


def _mm(v):
    return float(v) * 1000.0


def structure_members(data) -> tuple[list, dict]:
    """The concrete frame, piles, walls, doors, windows and stairs as
    groups, and a count per kind — sized from the member library."""
    from core import wanic_rc as R                   # the pile head into the cap (wanic_rc imports this lazily)
    E = elements(data)
    s, lib = E["settings"], E["lib"]
    out, count = [], {}

    def add(g, kind):
        if g is not None:
            out.append(g)
            count[kind] = count.get(kind, 0) + 1

    if not E["n"]:
        return out, count
    G = Grid(E)
    for e in E["footings"]:
        f = lib[e["mark"]]
        w, l, t = float(f["w"]), float(f["l"]), float(f["t"])
        add(_member("structure", "footing", e["mark"], "rect",
                    dict(b=_mm(w), h=_mm(l)),
                    [(e["x"], e["y"], e["z0"]), (e["x"], e["y"], e["z1"])],
                    ifc="IfcFooting",
                    name=f"ฐานราก {e['mark']} {_cm(w)}×{_cm(l)}×{_cm(t)} ซม. · "
                         f"{G.point(e['x'], e['y'])}",
                    info=[("ชนิด", "ฐานราก ค.ส.ล."), ("เบอร์", e["mark"]),
                          ("ขนาด", f"{w:.2f} × {l:.2f} × {t:.2f} ม."),
                          ("ตำแหน่ง", G.point(e["x"], e["y"])),
                          ("ระดับใต้ฐาน", f"{e['z0']:+.2f} ม."),
                          ("เหล็กเสริม", f.get("bars", "")),
                          ("คอนกรีต", f"{w * l * t:.3f} ลบ.ม."),
                          ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (ฐานราก)")]),
            "footing")
        for px, py in pile_points(f, e["x"], e["y"]):
            pb = _mm(f.get("pile_b") or 0.18)
            pl = float(f.get("pile_len") or 6.0)
            rnd = f.get("pile_shape") == "round"
            # the BOQ line's price key (core.wanic_quantities): the part's price follows it
            pkey = f"{f.get('pile_name') or 'เสาเข็ม {0:g}×{0:g}'.format(float(f.get('pile_b') or 0.18))} ยาว {pl:g} ม."
            add(_member("structure", "pile", "เสาเข็ม", "pile" if rnd else "rect",
                        dict(D=pb) if rnd else dict(b=pb, h=pb),
                        # the head into the cap (กฎกระทรวงฐานราก 2566 ข้อ 22), the length kept
                        [(px, py, e["z0"] + R.pile_embed(f) - pl), (px, py, e["z0"] + R.pile_embed(f))],
                        ifc="IfcPile",
                        name=f"{f.get('pile_name') or f'เสาเข็ม {pb / 10:g}×{pb / 10:g} ซม.'} ยาว {pl:g} ม. · "
                             f"ฐาน {e['mark']} {G.point(e['x'], e['y'])}",
                        info=[("ชนิด", "เสาเข็ม"), ("ขนาด", f"{pb / 10:g}×{pb / 10:g} ซม."),
                              ("ความยาว", f"{pl:g} ม."),
                              ("ใต้ฐานราก", f"{e['mark']} {G.point(e['x'], e['y'])}"),
                              ("รายการราคา", pkey)]),
                "pile")
    for e in E["stumps"]:
        c = lib[e["mark"]]
        b, h = float(c["b"]), float(c["h"])
        L = e["z1"] - e["z0"]
        add(_member("structure", "stump", e["mark"], "rect",
                    dict(b=_mm(b), h=_mm(h)),
                    [(e["x"], e["y"], e["z0"]), (e["x"], e["y"], e["z1"])],
                    ifc="IfcColumn",
                    name=f"เสาตอม่อ {e['mark']} {_cm(b)}×{_cm(h)} ซม. · "
                         f"{G.point(e['x'], e['y'])}",
                    info=[("ชนิด", "เสาตอม่อ ค.ส.ล."), ("เบอร์", e["mark"]),
                          ("ขนาด", f"{b:.2f} × {h:.2f} ม. สูง {L:.2f} ม."),
                          ("ตำแหน่ง", G.point(e["x"], e["y"])),
                          ("เหล็กยืน / ปลอก", f"{c.get('main', '')} / {c.get('tie', '')}"),
                          ("คอนกรีต", f"{b * h * L:.3f} ลบ.ม."),
                          ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (เสาตอม่อ)")]),
            "stump")
    for e in E["columns"]:
        c = lib[e["mark"]]
        b, h = float(c["b"]), float(c["h"])
        L = e["z1"] - e["z0"]
        add(_member("structure", "column", e["mark"], "rect",
                    dict(b=_mm(b), h=_mm(h)),
                    [(e["x"], e["y"], e["z0"]), (e["x"], e["y"], e["z1"])],
                    ifc="IfcColumn",
                    name=f"เสา {e['mark']} {_cm(b)}×{_cm(h)} ซม. · "
                         f"{_floor_name(e['floor'])} · {G.point(e['x'], e['y'])}",
                    info=[("ชนิด", "เสา ค.ส.ล."), ("เบอร์", e["mark"]),
                          ("ขนาด", f"{b:.2f} × {h:.2f} ม. สูง {L:.2f} ม."),
                          ("ชั้น", _floor_name(e["floor"])),
                          ("ตำแหน่ง", G.point(e["x"], e["y"])),
                          ("เหล็กยืน / ปลอก", f"{c.get('main', '')} / {c.get('tie', '')}"),
                          ("คอนกรีต", f"{b * h * L:.3f} ลบ.ม."),
                          ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (เสา)")]),
            "column")
    # Beams run between the faces of the columns (stumps at the ground
    # beams) they frame into, not through them: no two solids overlap.
    half_at = {}
    for e in E["stumps"]:
        c = lib[e["mark"]]
        half_at[(0, round(e["x"], 6), round(e["y"], 6))] = (float(c["b"]) / 2,
                                                            float(c["h"]) / 2)
    for e in E["columns"]:
        c = lib[e["mark"]]
        hb = (float(c["b"]) / 2, float(c["h"]) / 2)
        for lvl in (e["floor"] + 1, e["floor"]):       # the column below wins
            half_at.setdefault((lvl, round(e["x"], 6), round(e["y"], 6)), hb)
        half_at[(e["floor"] + 1, round(e["x"], 6), round(e["y"], 6))] = hb
    for e in E["beams"]:
        b = lib[e["mark"]]
        p0, p1, z = e["p0"], e["p1"], e["z"]
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if L < 1e-6:
            continue
        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L

        def cut(p):
            tc = tip_cut(E, lib, e, p)
            if tc is not None:
                return tc
            hb = half_at.get((e["level"], round(p[0], 6), round(p[1], 6)))
            return 0.0 if hb is None else abs(ux) * hb[0] + abs(uy) * hb[1]
        a, c_ = cut(p0), cut(p1)
        if L - a - c_ < 0.02:
            continue
        q0 = (p0[0] + ux * a, p0[1] + uy * a)
        q1 = (p1[0] - ux * c_, p1[1] - uy * c_)
        bw, bh = float(b["b"]), float(b["h"])
        kind_th = ("คานคอดิน" if e["ground"] else "คานหลังคา" if e["roof"]
                   else "คาน")
        where = G.span(p0, p1)
        add(_member("structure", "beam", e["mark"], "rect",
                    dict(b=_mm(bw), h=_mm(bh)),
                    [(q0[0], q0[1], z), (q1[0], q1[1], z)], anchor="tc",
                    ifc="IfcBeam",
                    name=f"{kind_th} {e['mark']} {_cm(bw)}×{_cm(bh)} ซม. · "
                         f"ระดับ {z:+.2f} · {where}",
                    info=[("ชนิด", f"{kind_th} ค.ส.ล."), ("เบอร์", e["mark"]),
                          ("ขนาด", f"{bw:.2f} × {bh:.2f} ม."),
                          ("ระดับหลังคาน", f"{z:+.2f} ม."),
                          ("ตำแหน่ง", where),
                          ("ช่วงศูนย์กลางเสา", f"{L:.2f} ม."),
                          ("ความยาวสุทธิ (ระหว่างหน้าเสา)", f"{L - a - c_:.2f} ม."),
                          ("เหล็กบน / ล่าง / ปลอก",
                           f"{b.get('top', '')} / {b.get('bot', '')} / {b.get('stir', '')}"),
                          ("คอนกรีต", f"{bw * bh * (L - a - c_):.3f} ลบ.ม."),
                          ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (คาน)")]), "beam")
    # Slabs sit inside the beams round them (between the beam faces), a wet
    # room's ``wet_drop`` lower than the floor next to it.
    bw_at = {}
    for e in E["beams"]:
        bw_at[e["level"]] = max(bw_at.get(e["level"], 0.0),
                                float(lib[e["mark"]]["b"]))
    holes = holes_by_floor(E)
    for e in E["slabs"]:
        rm, t = e["room"], float(lib[e["mark"]]["t"])
        inset = bw_at.get(e["floor"], 0.0)
        w = max(float(rm["w"]) - inset, 0.05)
        d = max(float(rm["d"]) - inset, 0.05)
        cx = float(rm["x"]) + float(rm["w"]) / 2
        cy = float(rm["y"]) + float(rm["d"]) / 2
        if e.get("cant_slab"):                          # พื้นยื่น: from the beam's face out to its free edge, full width
            dx_, dy_ = CANT_DIRS[rm["cant_slab"]]
            w, d = (max(float(rm["w"]) - inset / 2, 0.05), float(rm["d"])) if dx_ else \
                (float(rm["w"]), max(float(rm["d"]) - inset / 2, 0.05))
            cx += dx_ * inset / 4
            cy += dy_ * inset / 4
        top = e["z"] - float(e.get("drop") or 0.0)
        rname = rm.get("name") or "ห้อง"
        info = [("ชนิด", "พื้น ค.ส.ล."), ("เบอร์", e["mark"]),
                ("ห้อง", rname), ("ชั้น", _floor_name(e["floor"])),
                ("ตำแหน่ง", G.area(rm)),
                ("ขนาดห้อง", f"{float(rm['w']):.2f} × {float(rm['d']):.2f} ม. หนา {t:.2f} ม."),
                ("ระดับผิวพื้นโครงสร้าง", f"{top:+.3f} ม."),
                ("เหล็กเสริม", lib[e["mark"]].get("bars", "")),
                ("คอนกรีต", f"{float(rm['w']) * float(rm['d']) * t:.3f} ลบ.ม."),
                ("รายการ BOQ", "งานคอนกรีตโครงสร้าง (พื้น)")]
        if e.get("drop"):
            info.insert(7, ("พื้นห้องเปียก", f"ต่ำกว่าพื้นข้างเคียง {e['drop'] * 100:g} ซม."))
        rect = (cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2)
        cut = holes.get(e["floor"]) or []
        pieces = rect_minus(rect, cut) if cut else [rect]
        if pieces != [rect]:                          # ช่องบันได: the slab around the opening
            info.insert(7, ("ช่องบันได", f"เจาะช่อง {hole_area(rect, cut):.2f} ตร.ม."))
        for px0, py0, px1, py1 in pieces:
            add(_member("structure", "slab", e["mark"], "rect",
                        dict(b=_mm(px1 - px0), h=_mm(py1 - py0)),
                        [((px0 + px1) / 2, (py0 + py1) / 2, top - t), ((px0 + px1) / 2, (py0 + py1) / 2, top)],
                        ifc="IfcSlab",
                        name=f"พื้น {e['mark']} หนา {_cm(t)} ซม. · {rname} · "
                             f"{_floor_name(e['floor'])} · {G.area(rm)}",
                        info=info), "slab")
    if s.get("walls"):
        _walls(E, add)
    for e in E["stairs"]:
        for g_ in stair_members(e["st"], s, e["floor"] * E["H"], stair_cols(E, e["floor"])):
            add(g_, "stair")
        for g_ in railing_members(e["st"], s, e["floor"] * E["H"], floor_bounds(E, e["floor"]),
                                  col_boxes(E, e["floor"], 0.03)):
            add(g_, "stair_rail")
        if e["floor"] + 1 < E["n"]:                   # the guard rail round the opening upstairs
            for g_ in well_railing_members(e["st"], s, (e["floor"] + 1) * E["H"], building_outline(E),
                                           next_stairs_of(E, e["floor"] + 1), col_boxes(E, e["floor"] + 1, 0.03)):
                add(g_, "stair_rail")
    rooms_of = [f["rooms"] for f in E["floors"]]
    drop = max(float(s.get("wet_drop") or 0.0), 0.0)
    for e in E["fixtures"]:
        fx = e["fx"]
        rm = room_at(rooms_of[e["floor"]], float(fx["x"]), float(fx["y"]))
        z = e["floor"] * E["H"] - (drop if is_wet(rm) else 0.0)
        add(fixture_member(fx, z, rm), "fixture")
    if s.get("ceiling_type", "cline") != "none":
        for g, kind in ceiling_members(E, data):
            add(g, kind)
    if s.get("skirting") or s.get("cornice"):
        for g, kind in trim_members(E):
            add(g, kind)
    # ปูนทรายปรับระดับ + กระเบื้องพื้น + กระเบื้องผนัง ห้องละชุดตามการใช้งาน (owner, 16 Dec)
    from core import wanic_tiling
    for g, kind in wanic_tiling.members(E):
        add(g, kind)
    if data is not None and s.get("interior", True):
        # งานตกแต่งภายใน (owner, 7 Dec): the tray ceilings with their LED cove, the stair finishes
        from core import wanic_interior
        for g in wanic_interior.members(data):
            add(g, ((g.ext or {}).get(EXT_KEY) or {}).get("kind", "coffer"))
    try:
        from core import wanic_mep
        for g, kind in wanic_mep.members(data, E):
            add(g, kind)
    except ImportError:                                 # pragma: no cover
        pass
    from core import wanic_free as FR                    # เขียนแบบอิสระ
    for g, kind in FR.members(data):
        add(g, kind)
    return out, count


# ---------------------------------------------------------------------------
# Ceilings (ฝ้าเพดาน), skirting (บัวเชิงผนัง) and cornice (บัวฝ้า)
# ---------------------------------------------------------------------------

#: ชนิดฝ้าภายใน: (ชื่อ, ว480, โครง, ระยะโครงซอย, ระยะโครงหลัก/ลวดแขวน)
CEILING_TYPES = {
    "cline": ("ฝ้ายิปซัมบอร์ด 9 มม. ฉาบรอยต่อเรียบ โครงคร่าวเหล็กชุบสังกะสี (ซีลาย)",
              "2.2.3", "C-line", 0.40, 1.20),
    "tbar": ("ฝ้ายิปซัมบอร์ด 9 มม. โครงคร่าว T-bar 0.60×1.20 ม.", "2.2.4", "T-bar",
             0.60, 1.20),
    "fc": ("ฝ้าไฟเบอร์ซีเมนต์ 6 มม. โครงคร่าว T-bar (ห้องเปียก)", "2.2.4", "T-bar",
           0.60, 1.20),
}
SKIRTING_TYPES = {
    "ceramic": ("บัวเชิงผนังกระเบื้องเซรามิค สูง 4\"", "2.4.17", 0.10, 0.012, 51),
    "pvc": ("บัวเชิงผนังสำเร็จรูป (พี วี ซี.) สูง 4\"", "2.4.17", 0.10, 0.010, 41),
    "wood": ("บัวเชิงผนังไม้สำเร็จรูป (ไม้เทียม) สูง 4\"", "2.4.17", 0.10, 0.015, 46),
    "granite": ("บัวเชิงผนังหินแกรนิต สูง 4\" (ลบมุม 45°)", "2.4.17", 0.10, 0.015, 179),
    "cement": ("บัวเชิงผนังผิวซีเมนต์ขัดมันเรียบ สูง 4\"", "2.4.17", 0.10, 0.010, 41),
}
CORNICE = ("บัวฝ้า/ไม้มอบฝ้า สำเร็จรูป (ไม้เทียม) 2\"", "2.2.5b", 0.05, 0.02)
#: บัวแต่ละแบบ: the colour in the plan and the 3D model
SKIRTING_COLORS = {"ceramic": (0.82, 0.80, 0.76), "pvc": (0.95, 0.95, 0.93), "wood": (0.62, 0.45, 0.30),
                   "granite": (0.35, 0.35, 0.38), "cement": (0.70, 0.70, 0.68)}


def room_skirting(s, rm):
    """บัวเชิงผนังของห้อง: the type dragged onto the room, else the house's
    (when it is turned on); None = none. «none» on a room = none there."""
    own = (rm or {}).get("skirting")
    if own == "none":
        return None
    if own in SKIRTING_TYPES:
        return own
    if s.get("skirting"):
        t = s.get("skirting_type", "ceramic")
        return t if t in SKIRTING_TYPES else "ceramic"
    return None


def ceiling_type(s, room) -> str:
    t = s.get("ceiling_type", "cline")
    if t == "none":
        return "none"
    return "fc" if is_wet(room) else t


def ceiling_on(E, rm, k) -> str:
    """ฝ้าเพดานเฉพาะชั้นบนสุด (the owner): the ceiling board of room ``rm`` on
    floor ``k`` — only the top floor has one (under the roof); a floor with
    another floor above shows the slab's soffit, plastered and painted.
    Bathrooms below keep theirs (it hides the drain pipes of the floor
    above). "none" where there is none."""
    t = ceiling_type(E["settings"], rm)
    if t == "none" or not (rm.get("finish") or {}).get("ceiling", True):
        return "none"
    if k < E["n"] - 1 and not is_wet(rm):
        return "none"
    if k == 0 and int(E["settings"].get("minimal") or 0) == 4:
        from core import wanic_minimal as MN           # the porch / car port: the canopy's own white soffit
        if MN.is_canopied(rm):
            return "none"
    return t


def soffit_z(E, rm, k) -> float:
    """What a lamp is fixed to: the ceiling board, or (no ceiling) the slab's
    soffit above the room."""
    if ceiling_on(E, rm, k) != "none":
        return ceiling_z(E, k)
    t = 0.10
    for e in E.get("slabs") or []:
        if e.get("floor") == k + 1:
            t = float((E["lib"].get(e.get("mark"), {}) or {}).get("t", t))
            break
    return (k + 1) * E["H"] - t


def ceiling_z(E, k) -> float:
    """Top of a floor's ceiling board: the underside of the beams above —
    under a lean-to (เพิงหมาแหงน) the top floor's board lies flat on the
    top of the roof beams instead (the room is taller; the space above is
    closed by the brick infill and the soffit along the rafters)."""
    lib, H, n = E["lib"], E["H"], E["n"]
    if k == n - 1 and E["settings"].get("roof") == "shed" and not E["settings"].get("roof_slab"):
        return (k + 1) * H + 0.009
    key = "RB1" if k == n - 1 else "B1"
    return (k + 1) * H - float(lib[key]["h"])


def room_slabs(E) -> list:
    """The slabs that are rooms' floors — every slab but the RC roof slab (พื้นหลังคา ค.ส.ล.), which is
    structure only: no tiles, ceiling, skirting, lamps or room tag of its own."""
    return [e for e in E["slabs"] if not e.get("roof_slab") and not e.get("cant_slab")]


def room_inner(E, rm, k):
    """The room's clear rectangle between the plastered wall faces."""
    s, lib = E["settings"], E["lib"]
    rooms = E["floors"][min(k, len(E["floors"]) - 1)]["rooms"]     # a roof slab lies over the top floor
    x0, y0 = float(rm["x"]), float(rm["y"])
    x1, y1 = x0 + float(rm["w"]), y0 + float(rm["d"])
    half = float(lib["C1"]["b"]) / 2
    se, si = wall_spec(s, True), wall_spec(s, False)
    off = max(half - se["po"] - se["t"] / 2, 0.0) if s.get("wall_flush", True) else 0.0
    ext_in = max(se["t"] / 2 + se["pi"] - off, 0.0)
    int_in = si["t"] / 2 + si["pi"]
    if not s.get("walls", True):
        ext_in = int_in = 0.0

    def inset(mx, my):
        n_ = sum(1 for r in rooms if _on_edge(r, mx, my))
        return ext_in if n_ <= 1 else int_in
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return (x0 + inset(x0, cy), y0 + inset(cx, y0),
            x1 - inset(x1, cy), y1 - inset(cx, y1))


def ceiling_members(E, data=None):
    """Every room's ceiling: the board under the beams and its frame — the
    furring channels (โครงซอย), main runners (โครงหลัก), the wall angle
    (ฉากริมผนัง) and the hangers (ลวดแขวน/สตัด) up to the structure.
    Under a lean-to roof the top floor's board lies on the roof beams and
    its hangers go up to the rafters."""
    s, H = E["settings"], E["H"]
    G = Grid(E)
    out = []
    lines = None
    if data is not None and s.get("roof") == "shed" and not s.get("roof_slab"):
        try:
            lines = roof_lines(data)
        except Exception:                               # noqa: BLE001 -- flat as before
            lines = None
    for e in E["slabs"]:
        if e.get("roof_slab") or e.get("cant_slab"):    # the top floor's ceiling hangs from its own slab entry
            continue
        rm, k = e["room"], e["floor"]
        ct = ceiling_on(E, rm, k)
        if ct == "none":
            continue
        name, lab, frame, sub, main = CEILING_TYPES[ct]
        x0, y0, x1, y1 = room_inner(E, rm, k)
        if x1 - x0 < 0.3 or y1 - y0 < 0.3:
            continue
        zc = ceiling_z(E, k)
        area = (x1 - x0) * (y1 - y0)
        rname = rm.get("name") or "ห้อง"
        where = f"{rname} · {_floor_name(k)} · {G.area(rm)}"
        bx = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        board = {"color": (0.96, 0.96, 0.94)} if ct != "fc" else {"color": (0.88, 0.88, 0.86)}
        cut = holes_by_floor(E).get(k + 1) or []          # no ceiling over the stair well
        for px0, py0, px1, py1 in (rect_minus((x0, y0, x1, y1), cut) if cut else [(x0, y0, x1, y1)]):
            bx.box(px0, px1, py0, py1, zc - 0.009, zc, board)
        area -= hole_area((x0, y0, x1, y1), cut)
        g = bx.group(f"ฝ้าเพดาน · {where}", "structure", "ceiling", "ฝ้าเพดาน",
                     "IfcCovering")
        if g is not None:
            g.ext[EXT_KEY]["key"] = name
            g.ext[EXT_KEY]["info"] = [["ชนิด", name], ["ห้อง", rname],
                                      ["ชั้น", _floor_name(k)],
                                      ["ระดับฝ้า", f"+{zc - k * H:.2f} ม. จากพื้น"],
                                      ["พื้นที่", f"{area:.2f} ตร.ม."],
                                      ["ค่าแรง", f"ว480 {lab}"],
                                      ["รายการ BOQ", "หมวด 10 งานพื้น/ฝ้า"]]
            out.append((g, "ceiling"))
        # the frame above the board
        fb = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
        steel = {"color": (0.78, 0.80, 0.82)}
        clip = {"color": (0.55, 0.57, 0.60)}
        z1 = zc
        top = (k + 1) * H - (0.0 if k == E["n"] - 1 else float(E["lib"]["S2"]["t"])
                             if "S2" in E["lib"] else 0.10)
        under_rafters = lines is not None and lines.get("skin") and k == E["n"] - 1
        rdepth = lift_of(s)

        def top_at(x, y):
            """The hanger's top: the structure above (the rafters under a lean-to)."""
            if under_rafters:
                zr = skin_z(x, y, lines["skin"])
                if zr is not None:
                    return zr - rdepth
            return top
        def spans(a, b, at, along_y):
            """[a, b] less the stair openings crossing the line at ``at``."""
            out_, lo = [], a
            for hx0, hy0, hx1, hy1 in sorted(cut, key=lambda h: h[1] if along_y else h[0]):
                c0, c1, o0, o1 = (hy0, hy1, hx0, hx1) if along_y else (hx0, hx1, hy0, hy1)
                if o0 - 1e-9 <= at <= o1 + 1e-9 and c1 > lo and c0 < b:
                    if c0 - lo > 0.05:
                        out_.append((lo, c0))
                    lo = max(lo, c1)
            if b - lo > 0.05:
                out_.append((lo, b))
            return out_

        def in_hole(x, y):
            return any(hx0 <= x <= hx1 and hy0 <= y <= hy1 for hx0, hy0, hx1, hy1 in cut)
        xs_n = max(int(math.ceil((x1 - x0) / sub - 1e-9)), 1)
        for i in range(xs_n + 1):                    # furring channels along y
            x = min(x0 + i * sub, x1 - 0.019)
            x = max(x, x0 + 0.019)
            for ya, yb in spans(y0 + 0.02, y1 - 0.02, x, True):
                fb.box(x - 0.019, x + 0.019, ya, yb, z1, z1 + 0.012, steel)
        ys_n = max(int(math.ceil((y1 - y0) / main - 1e-9)), 1)
        mains = [y0 + (y1 - y0) * (j + 0.5) / ys_n for j in range(ys_n)]
        for y in mains:                              # main runners along x
            for xa, xb in spans(x0 + 0.02, x1 - 0.02, y, False):
                fb.box(xa, xb, y - 0.019, y + 0.019, z1 + 0.012,
                       z1 + 0.012 + 0.025, steel)
            nh = max(int(math.ceil((x1 - x0) / main - 1e-9)), 1)
            for i in range(nh):                      # hangers
                x = x0 + (x1 - x0) * (i + 0.5) / nh
                if in_hole(x, y):
                    continue
                top_h = top_at(x, y)
                if top_h - (z1 + 0.037) > 0.02:
                    fb.box(x - 0.003, x + 0.003, y - 0.003, y + 0.003,
                           z1 + 0.037, top_h, steel)
                    # the fixings: hanger clip on the main runner, a spring
                    # level adjuster (สปริงปรับระดับ), an anchor plate up top
                    fb.box(x - 0.012, x + 0.012, y - 0.022, y + 0.022,
                           z1 + 0.037, z1 + 0.052, clip)
                    za = z1 + 0.15
                    if top_h - za > 0.08:
                        fb.box(x - 0.008, x + 0.008, y - 0.015, y + 0.015,
                               za, za + 0.05, clip)
                    fb.box(x - 0.025, x + 0.025, y - 0.025, y + 0.025,
                           top_h - 0.006, top_h, clip)
        for (a0, b0, a1, b1) in ((x0, y0, x1, y0 + 0.025), (x0, y1 - 0.025, x1, y1),
                                 (x0, y0 + 0.025, x0 + 0.025, y1 - 0.025),
                                 (x1 - 0.025, y0 + 0.025, x1, y1 - 0.025)):
            fb.box(a0, a1, b0, b1, z1, z1 + 0.025, steel)   # wall angle
        g = fb.group(f"โครงคร่าวฝ้า {frame} · {where}", "structure", "ceiling_frame",
                     "โครงคร่าวฝ้า", "IfcMember")
        if g is not None:
            g.ext[EXT_KEY]["info"] = [["ชนิด", f"โครงคร่าวฝ้า {frame} พร้อมฉากริมผนัง "
                                               "และลวด/สตัดแขวน"],
                                      ["อุปกรณ์ยึด", "ตัวยึดโครงหลัก สปริงปรับระดับ "
                                                     "เพลทยึดใต้โครงสร้าง (พุกเหล็ก)"],
                                      ["โครงซอย", f"@{sub:.2f} ม."],
                                      ["โครงหลัก/ตัวแขวน", f"@{main:.2f} ม."],
                                      ["ห้อง", rname], ["รายการ BOQ", "หมวด 10 งานพื้น/ฝ้า"]]
            out.append((g, "ceiling_frame"))
    return out


def trim_length(E, rm, k) -> float:
    """Metres of skirting round a room: its inner perimeter less the doors."""
    x0, y0, x1, y1 = room_inner(E, rm, k)
    per = 2 * ((x1 - x0) + (y1 - y0))
    for op in E["openings"]:
        if op["floor"] == k and op["type"] != "window" and \
                _on_edge(rm, float(op["op"]["x"]), float(op["op"]["y"]), tol=0.06):
            per -= op["w"]
    return max(per, 0.0)


def _has_trim(E, rm, what, k=None):
    from core.wanic_catalog import finish_of
    if what == "skirting":
        fin = finish_of(rm)
        return not (fin["wall_tile"] and fin["tile_h"] >= 1.2)
    if k is not None:
        return ceiling_on(E, rm, k) != "none"
    return (rm.get("finish") or {}).get("ceiling", True) and \
        ceiling_type(E["settings"], rm) != "none"


def trim_members(E):
    """Skirting at the floor and cornice at the ceiling of every room the
    user turned them on for (rooms tiled to 1.20 ม. or more have none)."""
    s, H = E["settings"], E["H"]
    out = []
    drop = max(float(s.get("wet_drop") or 0.0), 0.0)
    for e in room_slabs(E):
        rm, k = e["room"], e["floor"]
        x0, y0, x1, y1 = room_inner(E, rm, k)
        rname = rm.get("name") or "ห้อง"
        for what in ("skirting", "cornice"):
            sk = room_skirting(s, rm) if what == "skirting" else None
            on = sk is not None if what == "skirting" else s.get(what)
            if not on or not _has_trim(E, rm, what, k):
                continue
            if what == "skirting":
                name, _lab, h, t, _r = SKIRTING_TYPES[sk]
                z0 = k * H - (drop if is_wet(rm) else 0.0)
                color = {"color": SKIRTING_COLORS.get(sk, (0.82, 0.80, 0.76))}
            else:
                name, _lab, h, t = CORNICE
                z0 = ceiling_z(E, k) - 0.009 - h
                color = {"color": (0.98, 0.98, 0.97)}
            bx = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
            bx.box(x0, x1, y0, y0 + t, z0, z0 + h, color)
            bx.box(x0, x1, y1 - t, y1, z0, z0 + h, color)
            bx.box(x0, x0 + t, y0 + t, y1 - t, z0, z0 + h, color)
            bx.box(x1 - t, x1, y0 + t, y1 - t, z0, z0 + h, color)
            L = trim_length(E, rm, k) if what == "skirting" else \
                2 * ((x1 - x0) + (y1 - y0))
            g = bx.group(f"{name} · {rname} · {_floor_name(k)}", "structure", what,
                         name, "IfcCovering")
            if g is not None:
                g.ext[EXT_KEY]["info"] = [["ชนิด", name], ["ห้อง", rname],
                                          ["ความยาว", f"{L:.2f} ม."],
                                          ["รายการ BOQ", "หมวด 10 งานพื้น/ฝ้า"]]
                out.append((g, what))
    return out


def _fixture_frame(fx, room, w, d):
    """(u, front sign) for a fitting: ``u`` runs along its width with the
    front (away from the wall it stands on) on its left."""
    x, y = float(fx["x"]), float(fx["y"])
    along_x = int(fx.get("dir", 0)) % 2 == 0
    if room is not None:
        x0, y0 = float(room["x"]), float(room["y"])
        x1, y1 = x0 + float(room["w"]), y0 + float(room["d"])
    else:
        x0 = y0 = -1e9
        x1 = y1 = 1e9
    if along_x:
        front_pos = (y - y0) <= (y1 - y)          # the wall below → face +y
        return ((1.0, 0.0) if front_pos else (-1.0, 0.0))
    front_pos = (x - x0) <= (x1 - x)              # wall on the left → face +x
    return ((0.0, -1.0) if front_pos else (0.0, 1.0))


def fixture_member(fx, z, room=None):
    """A sanitary fitting modelled as it looks: a close-coupled WC with its
    cistern, a vanity with a counter-top basin and mixer, a shower set
    (valve, riser, rain head), a bath, grab rails, mirror … (sizes from the
    catalog, its back against the nearest wall of the room)."""
    from core.wanic_catalog import COLORS, DECOR, SANITARY
    spec = SANITARY.get(fx.get("type"))
    if spec is None and fx.get("type") in DECOR:
        nm, w_, d_, z_, h_ = DECOR[fx.get("type")]
        spec = (nm, "", 0, w_, d_, z_, h_)
    if spec is None:
        return None
    name, _item, _rate, w, d, z0, height = spec
    t = fx.get("type")
    u = _fixture_frame(fx, room, w, d)
    x, y = float(fx["x"]), float(fx["y"])
    bx = _Boxes((x, y), u, z)
    white = {"color": COLORS["sanitary"]}
    chrome = {"color": (0.80, 0.82, 0.85)}
    dark = {"color": (0.25, 0.25, 0.27)}
    wood = {"color": COLORS["teak"]}
    stone = {"color": (0.86, 0.84, 0.80)}
    mirror = {"color": (0.78, 0.86, 0.92)}
    b = -d / 2                                      # the back, against the wall
    if t == "WC1":
        # a one-piece WC: rounded cistern, skirted pan, soft-close seat and
        # lid, a dual-flush button
        bx.box(-0.18, 0.18, b, b + 0.17, 0.38, 0.74, white)          # cistern
        bx.frustum(0.0, b + 0.085, 0.18, 0.085, 0.175, 0.08, 0.74, 0.77, white)
        bx.frustum(0.0, b + 0.40, 0.15, 0.20, 0.17, 0.24, 0.0, 0.36, white)   # skirted pan
        bx.shell(0.0, b + 0.42, 0.17, 0.23, 0.18, 0.25, 0.03, 0.25, 0.38, white,
                 {"color": (0.90, 0.93, 0.95)})                     # the bowl
        bx.frustum(0.0, b + 0.42, 0.185, 0.255, 0.185, 0.255, 0.38, 0.40, white)  # seat
        bx.frustum(0.0, b + 0.42, 0.18, 0.25, 0.18, 0.25, 0.40, 0.43, white)      # lid
        bx.box(-0.15, 0.15, b + 0.16, b + 0.20, 0.38, 0.42, white)   # hinge block
        bx.frustum(-0.03, b + 0.085, 0.022, 0.022, 0.022, 0.022, 0.77, 0.78, chrome)
        bx.frustum(0.03, b + 0.085, 0.022, 0.022, 0.022, 0.022, 0.77, 0.78, chrome)
    elif t == "WC2":
        bx.box(-w / 2, w / 2, b, -b, 0.0, 0.05, white)
        bx.frustum(0.0, 0.03, 0.13, 0.20, 0.13, 0.20, 0.05, 0.06, dark)
        bx.box(-0.10, -0.04, b + 0.05, b + 0.15, 0.05, 0.07, white)
        bx.box(0.04, 0.10, b + 0.05, b + 0.15, 0.05, 0.07, white)
    elif t == "LV":
        # a wall-hung teak vanity with two drawers, a stone top, a vessel
        # basin and a tall mixer
        ww = w / 2 + 0.10
        bx.box(-ww, ww, b, b + 0.50, 0.30, 0.78, wood)
        dk = {"color": COLORS["teak_dark"]}
        for z_a, z_b in ((0.33, 0.54), (0.56, 0.75)):
            bx.box(-ww + 0.015, ww - 0.015, b + 0.50, b + 0.515, z_a, z_b, dk)    # drawer
            bx.box(-0.10, 0.10, b + 0.515, b + 0.53, z_b - 0.04, z_b - 0.025, chrome)
        bx.box(-ww - 0.02, ww + 0.02, b, b + 0.53, 0.78, 0.81, stone)  # counter
        bx.shell(0.0, b + 0.30, 0.09, 0.09, 0.20, 0.17, 0.012, 0.81, 0.95, white,
                 {"color": (0.92, 0.94, 0.96)})                        # vessel basin
        bx.frustum(0.0, b + 0.07, 0.022, 0.022, 0.02, 0.02, 0.81, 1.16, chrome)  # mixer
        bx.box(-0.012, 0.012, b + 0.06, b + 0.22, 1.13, 1.16, chrome)
        bx.box(-0.045, -0.01, b + 0.04, b + 0.09, 1.16, 1.18, chrome)
    elif t == "LV2":
        # a long stone counter on a wood vanity, two vessel basins on top
        bx.box(-w / 2, w / 2, b, b + 0.52, 0.12, 0.76, wood)
        for k_ in range(4):
            x_ = -w / 2 + (k_ + 0.5) * w / 4
            bx.box(x_ - w / 8 + 0.01, x_ + w / 8 - 0.01, b + 0.52, b + 0.53, 0.18, 0.72,
                   {"color": COLORS["teak_dark"]})
        bx.box(-w / 2 - 0.02, w / 2 + 0.02, b, b + 0.55, 0.76, 0.80, stone)
        for x_ in (-w / 4, w / 4):
            bx.shell(x_, b + 0.30, 0.10, 0.08, 0.20, 0.17, 0.012, 0.80, 0.95, white,
                     {"color": (0.92, 0.94, 0.96)})
            bx.frustum(x_, b + 0.05, 0.016, 0.016, 0.016, 0.016, 0.80, 1.12, chrome)
            bx.box(x_ - 0.01, x_ + 0.01, b + 0.04, b + 0.20, 1.10, 1.12, chrome)
    elif t == "BT2":
        # a freestanding oval bath: a hollow tapered shell with a rolled rim,
        # a floor-standing mixer with its hand shower, a bath mat in front
        bx.shell(0.0, 0.0, w / 2 - 0.12, d / 2 - 0.10, w / 2, d / 2, 0.035, 0.0, 0.58, white,
                 {"color": (0.93, 0.95, 0.97)})
        bx.frustum(0.0, 0.0, w / 2 - 0.30, d / 2 - 0.26, w / 2 - 0.30, d / 2 - 0.26, 0.20, 0.205,
                   {"color": (0.80, 0.90, 0.94), "opacity": 0.55})          # water
        bx.frustum(w / 2 + 0.14, 0.0, 0.06, 0.06, 0.06, 0.06, 0.0, 0.01, chrome)
        bx.frustum(w / 2 + 0.14, 0.0, 0.022, 0.022, 0.018, 0.018, 0.01, 0.95, chrome)
        bx.box(w / 2 - 0.02, w / 2 + 0.15, -0.012, 0.012, 0.92, 0.95, chrome)
        bx.frustum(w / 2 + 0.14, 0.06, 0.022, 0.022, 0.022, 0.022, 0.62, 0.82, chrome)  # hand shower
        bx.box(-0.40, 0.40, d / 2 + 0.08, d / 2 + 0.58, 0.0, 0.012,
               {"color": (0.86, 0.80, 0.70)})                                # bath mat
        bx.box(-0.13, 0.13, -d / 2 + 0.03, d / 2 - 0.03, 0.58, 0.60, wood)    # bath caddy
    elif t == "GP":
        # the glass screen: clear panel, a slim chrome frame at its edges
        glass = {"color": (0.86, 0.93, 0.94), "opacity": 0.24}
        bx.box(-w / 2, w / 2, -0.005, 0.005, 0.02, 2.00, glass)
        bx.box(-w / 2, -w / 2 + 0.02, -0.012, 0.012, 0.0, 2.00, chrome)
        bx.box(-w / 2, w / 2, -0.012, 0.012, 0.0, 0.03, chrome)
    elif t == "PL":
        bx.frustum(0.0, 0.0, 0.14, 0.14, 0.19, 0.19, 0.0, 0.40, {"color": (0.70, 0.66, 0.60)})
        leaf = {"color": (0.30, 0.55, 0.28)}
        for k_ in range(5):
            a_ = 2 * math.pi * k_ / 5
            bx.frustum(0.08 * math.cos(a_), 0.08 * math.sin(a_), 0.10, 0.10, 0.02, 0.02,
                       0.40 + 0.05 * k_, 0.80 + 0.04 * k_, leaf)
        bx.frustum(0.0, 0.0, 0.16, 0.16, 0.05, 0.05, 0.40, 0.90, leaf)
    elif t == "SH":
        bx.box(-0.07, 0.07, b, b + 0.015, 0.93, 1.07, chrome)          # valve plate
        bx.box(-0.01, 0.07, b + 0.015, b + 0.05, 0.98, 1.02, chrome)
        bx.frustum(0.0, b + 0.03, 0.012, 0.012, 0.012, 0.012, 1.07, 2.00, chrome)  # riser
        bx.box(-0.012, 0.012, b + 0.02, b + 0.30, 1.98, 2.01, chrome)  # arm
        bx.frustum(0.0, b + 0.30, 0.11, 0.11, 0.11, 0.11, 1.95, 1.97, chrome)  # rain head
        bx.box(-0.40, 0.40, b, b + 0.80, -0.002, 0.0, {"color": (0.70, 0.72, 0.74)})  # wet zone
        bx.box(0.18, 0.40, b, b + 0.10, 1.20, 1.22, stone)               # soap shelf
        bx.frustum(0.12, b + 0.04, 0.015, 0.015, 0.015, 0.015, 1.10, 1.30, chrome)   # hand shower
    elif t == "BT":
        bx.box(-w / 2, w / 2, b, b + 0.06, 0.0, 0.55, white)
        bx.box(-w / 2, w / 2, -b - 0.06, -b, 0.0, 0.55, white)
        bx.box(-w / 2, -w / 2 + 0.06, b, -b, 0.0, 0.55, white)
        bx.box(w / 2 - 0.06, w / 2, b, -b, 0.0, 0.55, white)
        bx.box(-w / 2, w / 2, b, -b, 0.0, 0.10, white)
        bx.frustum(w / 2 - 0.20, b + 0.05, 0.02, 0.02, 0.02, 0.02, 0.55, 0.70, chrome)
    elif t == "UR":
        bx.frustum(0.0, b + 0.16, 0.16, 0.14, 0.19, 0.17, 0.45, 1.05, white)
        bx.frustum(0.0, b + 0.03, 0.015, 0.015, 0.015, 0.015, 1.05, 1.25, chrome)
    elif t == "SP":
        bx.box(-0.03, 0.03, b, b + 0.04, 0.47, 0.53, chrome)
        bx.box(-0.02, 0.02, b + 0.04, b + 0.07, 0.40, 0.55, chrome)
    elif t == "MR":
        bx.box(-w / 2, w / 2, b, b + 0.01, z0, z0 + height, {"color": (0.55, 0.57, 0.60)})
        bx.box(-w / 2 + 0.01, w / 2 - 0.01, b + 0.01, b + 0.015, z0 + 0.01,
               z0 + height - 0.01, mirror)
    elif t in ("TR", "GB"):
        bx.box(-w / 2, -w / 2 + 0.03, b, b + 0.08, z0 - 0.02, z0 + 0.03, chrome)
        bx.box(w / 2 - 0.03, w / 2, b, b + 0.08, z0 - 0.02, z0 + 0.03, chrome)
        bx.box(-w / 2, w / 2, b + 0.06, b + 0.085, z0, z0 + 0.025, chrome)
        if t == "TR":
            # a folded towel over the rail
            towel = {"color": (0.93, 0.90, 0.84)}
            bx.box(-w / 2 + 0.08, w / 2 - 0.08, b + 0.045, b + 0.058, z0 - 0.45, z0 + 0.03, towel)
            bx.box(-w / 2 + 0.08, w / 2 - 0.08, b + 0.087, b + 0.100, z0 - 0.38, z0 + 0.03, towel)
            bx.box(-w / 2 + 0.08, w / 2 - 0.08, b + 0.045, b + 0.100, z0 + 0.025, z0 + 0.04, towel)
    elif t in ("BED", "BED1"):
        fab = {"color": (0.93, 0.92, 0.88)}
        cover = {"color": (0.55, 0.62, 0.72)}
        bx.box(-w / 2, w / 2, b + 0.06, -b, 0.10, 0.30, wood)                 # the base
        bx.box(-w / 2 + 0.02, w / 2 - 0.02, b + 0.08, -b - 0.02, 0.30, 0.52, fab)   # mattress
        bx.box(-w / 2 + 0.02, w / 2 - 0.02, b + 0.75, -b - 0.02, 0.52, 0.56, cover)  # the cover
        bx.box(-w / 2 - 0.03, w / 2 + 0.03, b, b + 0.06, 0.0, height, wood)  # headboard
        n_ = 2 if t == "BED" else 1
        for k_ in range(n_):
            px = -w / 2 + w * (k_ + 0.5) / n_
            bx.box(px - 0.30, px + 0.30, b + 0.12, b + 0.45, 0.52, 0.64, {"color": (0.98, 0.98, 0.97)})
    elif t == "NS":
        bx.box(-w / 2, w / 2, b, -b, 0.0, 0.50, wood)
        bx.box(-w / 2 + 0.02, w / 2 - 0.02, -b, -b + 0.01, 0.30, 0.46, {"color": COLORS["teak_dark"]})
        bx.frustum(0.0, 0.0, 0.07, 0.07, 0.07, 0.07, 0.50, 0.53, chrome)     # the lamp
        bx.frustum(0.0, 0.0, 0.012, 0.012, 0.012, 0.012, 0.53, 0.75, chrome)
        bx.frustum(0.0, 0.0, 0.14, 0.14, 0.09, 0.09, 0.72, 0.92, {"color": (1.0, 0.95, 0.80)})
    elif t == "WR":
        bx.box(-w / 2, w / 2, b, -b, 0.0, height, wood)
        for k_ in range(3):                                                    # three doors
            x0_ = -w / 2 + w * k_ / 3 + 0.01
            bx.box(x0_, x0_ + w / 3 - 0.02, -b, -b + 0.012, 0.08, height - 0.04,
                   {"color": COLORS["teak_dark"]})
            bx.box(x0_ + w / 3 - 0.07, x0_ + w / 3 - 0.05, -b + 0.012, -b + 0.04, 0.9, 1.2, chrome)
    elif t == "ARM":
        fab = {"color": (0.45, 0.50, 0.58)}
        bx.box(-w / 2, w / 2, b, -b, 0.10, 0.42, fab)                        # seat
        bx.box(-w / 2, w / 2, b, b + 0.15, 0.42, height, fab)                # back
        for sx in (-1, 1):
            bx.box(sx * w / 2 - (0.12 if sx > 0 else 0), sx * w / 2 + (0.0 if sx > 0 else 0.12),
                   b, -b, 0.42, 0.62, fab)                                   # arms
        bx.box(-w / 2 + 0.04, w / 2 - 0.04, b + 0.04, -b - 0.04, 0.0, 0.10, dark)
    elif t == "TB":
        bx.frustum(0.0, 0.0, w / 2, d / 2, w / 2, d / 2, height - 0.03, height, wood)
        bx.frustum(0.0, 0.0, 0.03, 0.03, 0.03, 0.03, 0.0, height - 0.03, dark)
    elif t == "TV":
        bx.box(-w / 2, w / 2, b, b + 0.40, 0.0, 0.45, wood)                  # the cabinet
        bx.box(-0.48, 0.48, b + 0.01, b + 0.05, 0.85, 1.42, dark)            # the screen
        bx.box(-0.46, 0.46, b + 0.05, b + 0.052, 0.87, 1.40, {"color": (0.12, 0.16, 0.22)})
    elif t == "DK":
        bx.box(-w / 2, w / 2, b, -b, 0.72, 0.75, wood)
        for sx in (-1, 1):
            bx.box(sx * (w / 2 - 0.03) - 0.02, sx * (w / 2 - 0.03) + 0.02, b, -b, 0.0, 0.72, wood)
        bx.box(-0.22, 0.22, -b + 0.10, -b + 0.50, 0.42, 0.47, dark)          # the chair
        bx.box(-0.22, 0.22, -b + 0.46, -b + 0.50, 0.47, 0.90, dark)
    elif t == "FR":
        bx.box(-w / 2, w / 2, b, -b, 0.0, height, {"color": (0.88, 0.89, 0.90)})
        bx.box(-w / 2 + 0.01, w / 2 - 0.01, -b, -b + 0.01, 1.10, height - 0.02, {"color": (0.82, 0.83, 0.85)})
        bx.box(w / 2 - 0.08, w / 2 - 0.06, -b + 0.01, -b + 0.04, 0.80, 1.40, chrome)
    elif t == "WM":
        bx.box(-w / 2, w / 2, b, -b, 0.0, height, {"color": (0.95, 0.95, 0.96)})
        bx.frustum(0.0, -b + 0.005, 0.18, 0.005, 0.18, 0.005, 0.25, 0.27, dark)  # the door (approx.)
        bx.box(-0.18, 0.18, -b, -b + 0.01, 0.20, 0.56, {"color": (0.55, 0.65, 0.75)})
    elif t == "PC":
        # an office desk: top, two side panels, a modesty panel with the cable tray (รางเดินสายไฟ)
        # under it, a monitor on a stand, keyboard, the PC tower, a mesh office chair
        bx.box(-w / 2, w / 2, b, -b, 0.72, 0.75, wood)
        for sx in (-1, 1):
            bx.box(sx * w / 2 - (0.03 if sx > 0 else 0), sx * w / 2 + (0.0 if sx > 0 else 0.03), b, -b,
                   0.0, 0.72, wood)
        bx.box(-w / 2 + 0.03, w / 2 - 0.03, b + 0.02, b + 0.04, 0.30, 0.72, wood)
        bx.box(-w / 2 + 0.05, w / 2 - 0.05, b + 0.05, b + 0.15, 0.62, 0.68, {"color": (0.55, 0.57, 0.60)})
        bx.box(-0.04, 0.04, b + 0.12, b + 0.18, 0.75, 0.90, dark)                     # stand
        bx.box(-0.30, 0.30, b + 0.10, b + 0.13, 0.88, 1.24, dark)                     # 27" screen
        bx.box(-0.29, 0.29, b + 0.13, b + 0.132, 0.89, 1.23, {"color": (0.20, 0.35, 0.55)})
        bx.box(-0.22, 0.22, b + 0.30, b + 0.45, 0.75, 0.77, dark)                     # keyboard
        bx.box(w / 2 - 0.30, w / 2 - 0.10, b + 0.05, b + 0.50, 0.0, 0.45, dark)       # PC tower
        chair = {"color": (0.18, 0.19, 0.22)}
        bx.frustum(0.0, -b + 0.25, 0.28, 0.28, 0.28, 0.28, 0.0, 0.04, chair)          # star base
        bx.frustum(0.0, -b + 0.25, 0.03, 0.03, 0.03, 0.03, 0.04, 0.44, chrome)
        bx.box(-0.25, 0.25, -b + 0.02, -b + 0.48, 0.44, 0.52, chair)
        bx.box(-0.24, 0.24, -b + 0.44, -b + 0.50, 0.52, 1.10, chair)
    elif t == "COF":
        bx.box(-w / 2, w / 2, b, -b, 0.0, 0.86, wood)                                 # cabinet
        bx.box(-w / 2 - 0.01, w / 2 + 0.01, b, -b + 0.02, 0.86, 0.90, stone)          # top
        bx.box(-w / 2 + 0.05, -w / 2 + 0.55, b + 0.01, -b - 0.01, 0.05, 0.80, {"color": (0.88, 0.89, 0.90)})
        bx.box(0.05, 0.37, b + 0.05, b + 0.40, 0.90, 1.28, dark)                      # espresso machine
        bx.box(0.08, 0.34, b + 0.40, b + 0.42, 1.10, 1.24, chrome)
        for k_ in range(4):                                                           # cups
            bx.frustum(0.45 + k_ * 0.06, b + 0.25, 0.025, 0.025, 0.03, 0.03, 0.90, 0.98, white)
        bx.box(-w / 2, w / 2, b, b + 0.30, 1.50, 1.52, wood)                          # a shelf above
    elif t in ("SOF", "WCH"):
        fab = {"color": (0.36, 0.43, 0.52)} if t == "SOF" else {"color": (0.22, 0.24, 0.28)}
        seats = 3
        if t == "SOF":
            bx.box(-w / 2, w / 2, b, -b, 0.08, 0.42, fab)                             # base
            bx.box(-w / 2, w / 2, b, b + 0.20, 0.42, height, fab)                     # back
            for sx in (-1, 1):
                bx.box(sx * w / 2 - (0.16 if sx > 0 else 0), sx * w / 2 + (0.0 if sx > 0 else 0.16), b, -b,
                       0.42, 0.65, fab)                                               # arms
            for k_ in range(seats):                                                   # cushions
                x0_ = -w / 2 + 0.17 + (w - 0.34) * k_ / seats
                bx.box(x0_ + 0.01, x0_ + (w - 0.34) / seats - 0.01, b + 0.20, -b - 0.02, 0.42, 0.52,
                       {"color": (0.42, 0.50, 0.60)})
            bx.box(-w / 2 + 0.03, w / 2 - 0.03, b + 0.03, -b - 0.03, 0.0, 0.08, dark)
        else:
            bx.box(-w / 2, w / 2, b + 0.05, -b - 0.05, 0.40, 0.43, chrome)            # the beam
            for sx in (-1, 1):
                bx.box(sx * (w / 2 - 0.05) - 0.03, sx * (w / 2 - 0.05) + 0.03, b + 0.05, -b - 0.05, 0.0, 0.40, chrome)
            for k_ in range(seats):
                x0_ = -w / 2 + 0.05 + (w - 0.10) * k_ / seats
                x1_ = x0_ + (w - 0.10) / seats - 0.04
                bx.box(x0_, x1_, b + 0.10, -b - 0.02, 0.43, 0.48, fab)
                bx.box(x0_, x1_, b + 0.06, b + 0.12, 0.48, height, fab)
    elif t == "CT":
        glass = {"color": (0.75, 0.85, 0.88)}
        bx.box(-w / 2, w / 2, b, -b, 0.36, 0.40, glass)
        bx.box(-w / 2 + 0.05, w / 2 - 0.05, b + 0.05, -b - 0.05, 0.10, 0.12, wood)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx.box(sx * (w / 2 - 0.05) - 0.02, sx * (w / 2 - 0.05) + 0.02,
                       sy * (d / 2 - 0.05) - 0.02, sy * (d / 2 - 0.05) + 0.02, 0.0, 0.36, dark)
    elif t == "BS":
        bx.box(-w / 2, w / 2, b, -b, 0.0, 0.02, wood)
        bx.box(-w / 2, -w / 2 + 0.02, b, -b, 0.0, height, wood)
        bx.box(w / 2 - 0.02, w / 2, b, -b, 0.0, height, wood)
        bx.box(-w / 2, w / 2, b, b + 0.01, 0.0, height, wood)
        cols_ = [(0.60, 0.20, 0.18), (0.20, 0.35, 0.55), (0.80, 0.70, 0.30), (0.25, 0.50, 0.35)]
        for k_ in range(5):
            z_ = 0.02 + k_ * (height - 0.02) / 5
            bx.box(-w / 2, w / 2, b, -b, z_, z_ + 0.02, wood)
            if k_ < 4:
                x_ = -w / 2 + 0.04
                i_ = 0
                while x_ < w / 2 - 0.10:
                    bw_ = 0.035 + 0.01 * ((i_ * 7) % 3)
                    bx.box(x_, x_ + bw_, b + 0.03, -b - 0.03, z_ + 0.02, z_ + 0.24 + 0.03 * (i_ % 3),
                           {"color": cols_[(i_ + k_) % 4]})
                    x_ += bw_ + 0.005
                    i_ += 1
    elif t in ("MT8", "MT12"):
        # the table (an oval-ended top), a power/HDMI box in the middle, the chairs round it
        nside = 4 if t == "MT8" else 6
        tw, td = w - 0.80, d - 1.10
        bx.frustum(0.0, 0.0, tw / 2, td / 2, tw / 2, td / 2, 0.72, 0.75, wood, n=32)
        bx.box(-tw / 2 + 0.3, tw / 2 - 0.3, -0.10, 0.10, 0.0, 0.72, dark)              # pedestal
        bx.box(-0.15, 0.15, -0.06, 0.06, 0.75, 0.77, {"color": (0.45, 0.47, 0.50)})   # the box
        chair = {"color": (0.20, 0.22, 0.26)}
        for sy in (-1, 1):
            for k_ in range(nside):
                cx_ = -tw / 2 + 0.35 + (tw - 0.70) * (k_ / (nside - 1) if nside > 1 else 0.5)
                cy_ = sy * (td / 2 + 0.30)
                bx.box(cx_ - 0.24, cx_ + 0.24, cy_ - 0.24, cy_ + 0.24, 0.44, 0.50, chair)
                by0 = cy_ + sy * 0.20
                bx.box(cx_ - 0.23, cx_ + 0.23, min(by0, by0 + sy * 0.06), max(by0, by0 + sy * 0.06), 0.50, 1.00, chair)
                bx.frustum(cx_, cy_, 0.03, 0.03, 0.03, 0.03, 0.0, 0.44, chrome)
        for sx in (-1, 1):                                                            # the two ends
            cx_ = sx * (tw / 2 + 0.30)
            bx.box(cx_ - 0.24, cx_ + 0.24, -0.24, 0.24, 0.44, 0.50, chair)
            bx.frustum(cx_, 0.0, 0.03, 0.03, 0.03, 0.03, 0.0, 0.44, chrome)
    elif t == "SCR":
        bx.box(-1.00, 1.00, b, b + 0.06, 0.95, 2.10, dark)                            # 86" display
        bx.box(-0.98, 0.98, b + 0.06, b + 0.062, 0.97, 2.08, {"color": (0.10, 0.22, 0.40)})
        bx.box(-0.55, 0.55, b + 0.02, b + 0.10, 0.82, 0.90, dark)                     # soundbar
        bx.box(-0.08, 0.08, b + 0.02, b + 0.08, 2.12, 2.18, dark)                     # camera
        bx.box(-1.20, 1.20, b, b + 0.45, 0.0, 0.60, wood)                             # AV cabinet
    elif t == "PJ":
        bx.box(-w / 2, w / 2, b, -b, z0, z0 + 0.12, {"color": (0.92, 0.92, 0.93)})
        bx.frustum(0.0, -b + 0.005, 0.05, 0.005, 0.05, 0.005, z0 + 0.03, z0 + 0.09, dark)
        bx.box(-0.03, 0.03, -0.03, 0.03, z0 + 0.12, z0 + height + 0.30, chrome)       # ceiling mount
    elif t == "GT":
        felt = {"color": (0.10, 0.45, 0.25)}
        bx.box(-w / 2, w / 2, b, -b, 0.70, 0.80, wood)
        bx.box(-w / 2 + 0.10, w / 2 - 0.10, b + 0.10, -b - 0.10, 0.80, 0.81, felt)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx.box(sx * (w / 2 - 0.20) - 0.06, sx * (w / 2 - 0.20) + 0.06,
                       sy * (d / 2 - 0.20) - 0.06, sy * (d / 2 - 0.20) + 0.06, 0.0, 0.70, wood)
    elif t in ("KB", "HOB", "MW"):
        # a kitchen module: plinth, base cabinet with doors and handles, a stone top, the wall
        # cabinets 0.60 m over the top (a hood instead over the hob), a tall unit for the oven
        cab = {"color": (0.93, 0.92, 0.89)}
        door = {"color": (0.38, 0.30, 0.24)}
        bx.box(-w / 2, w / 2, b + 0.05, -b - 0.05, 0.0, 0.10, dark)                    # plinth
        top = 0.86 if t != "MW" else 2.10
        bx.box(-w / 2, w / 2, b, -b - 0.03, 0.10, top - (0.04 if t != "MW" else 0.0), cab)
        bx.box(-w / 2 + 0.01, w / 2 - 0.01, -b - 0.03, -b - 0.01, 0.13, top - 0.06, door)
        bx.box(-0.15, 0.15, -b - 0.01, -b + 0.01, top - 0.16, top - 0.14, chrome)      # handle
        if t == "MW":
            bx.box(-w / 2 + 0.05, w / 2 - 0.05, -b - 0.035, -b - 0.01, 0.95, 1.40, dark)  # the oven
            bx.box(-w / 2 + 0.05, w / 2 - 0.05, -b - 0.035, -b - 0.01, 1.50, 1.80, dark)  # microwave
        else:
            bx.box(-w / 2, w / 2, b, -b, 0.82, 0.86, stone)                            # stone top
            bx.box(-w / 2, w / 2, b, b + 0.02, 0.86, 1.45, {"color": (0.95, 0.95, 0.93)})  # backsplash
            if t == "HOB":
                for sx in (-0.18, 0.18):
                    bx.frustum(sx, 0.0, 0.11, 0.11, 0.11, 0.11, 0.86, 0.875, dark)
                    bx.frustum(sx, 0.0, 0.05, 0.05, 0.05, 0.05, 0.875, 0.89, {"color": (0.55, 0.20, 0.10)})
                bx.box(-w / 2 + 0.05, w / 2 - 0.05, b, b + 0.45, 1.55, 1.68, chrome)     # the hood
                bx.box(-0.15, 0.15, b, b + 0.25, 1.68, 2.20, chrome)                     # its chimney
            else:
                bx.box(-w / 2, w / 2, b, b + 0.35, 1.45, 2.15, cab)                      # wall cabinet
                bx.box(-w / 2 + 0.01, w / 2 - 0.01, b + 0.35, b + 0.37, 1.48, 2.12, door)
                bx.box(-0.12, 0.12, b + 0.37, b + 0.39, 1.50, 1.52, chrome)
    elif t == "WZ":
        # the wet zone: a dark anti-slip tile floor 5 cm down, a stone curb on its open sides,
        # a linear drain along the back
        tile = {"color": (0.36, 0.38, 0.40)}
        bx.box(-w / 2, w / 2, b, -b, -0.05, -0.04, tile)
        bx.box(-w / 2, w / 2, -b - 0.06, -b, -0.05, 0.03, stone)                      # front curb
        bx.box(w / 2 - 0.06, w / 2, b, -b, -0.05, 0.03, stone)                        # side curb
        bx.box(-w / 2 + 0.05, w / 2 - 0.10, b + 0.05, b + 0.12, -0.045, -0.04, chrome)  # linear drain
    elif t == "BN":
        teak = {"color": (0.62, 0.42, 0.25)}
        for k_ in range(5):
            y_ = b + 0.02 + k_ * (d - 0.04) / 5
            bx.box(-w / 2, w / 2, y_, y_ + (d - 0.04) / 5 - 0.01, 0.42, 0.45, teak)
        for sx in (-1, 1):
            bx.box(sx * (w / 2 - 0.06) - 0.03, sx * (w / 2 - 0.06) + 0.03, b, -b, 0.0, 0.42, teak)
        bx.box(-w / 2 + 0.08, w / 2 - 0.08, b + 0.04, -b - 0.04, 0.12, 0.14, teak)       # lower shelf
        towel = {"color": (0.95, 0.94, 0.90)}
        for k_ in range(3):
            bx.box(-0.40 + k_ * 0.28, -0.18 + k_ * 0.28, b + 0.08, -b - 0.08, 0.14, 0.22, towel)
    elif t == "RSH":
        black = {"color": (0.10, 0.10, 0.11)}
        bx.box(-0.012, 0.012, b + 0.02, b + 0.36, 2.22, 2.245, black)                    # the arm from the wall
        bx.frustum(0.0, b + 0.36, 0.13, 0.13, 0.13, 0.13, 2.18, 2.20, black)            # the 10" rain head
        bx.box(-0.08, 0.08, b, b + 0.03, 1.05, 1.20, black)                              # the mixer
        bx.frustum(0.0, b + 0.04, 0.012, 0.012, 0.012, 0.012, 1.20, 1.85, black)        # the riser rail
        bx.box(-0.025, 0.025, b + 0.03, b + 0.07, 1.55, 1.75, black)                     # the hand shower
    elif t == "LMR":
        glass = {"color": (0.80, 0.88, 0.94)}
        glow = {"color": (1.0, 0.95, 0.78)}
        bx.box(-w / 2 - 0.012, w / 2 + 0.012, b, b + 0.006, z0 - 0.012, z0 + height + 0.012, glow)   # back light
        bx.box(-w / 2, w / 2, b + 0.006, b + 0.03, z0, z0 + height, glass)
        for sx in (-1, 1):                                                               # the sconces
            bx.frustum(sx * (w / 2 + 0.14), b + 0.07, 0.045, 0.045, 0.035, 0.035, z0 + height * 0.55,
                       z0 + height * 0.55 + 0.22, glow)
    elif t == "TWR":
        for sx in (-1, 1):
            bx.box(sx * (w / 2) - 0.012, sx * (w / 2) + 0.012, b, b + 0.05, z0, z0 + height, chrome)
        k_ = 7
        for i_ in range(k_):
            zz = z0 + 0.06 + i_ * (height - 0.12) / (k_ - 1)
            bx.box(-w / 2, w / 2, b + 0.02, b + 0.04, zz, zz + 0.02, chrome)
        bx.box(-w / 2 + 0.05, w / 2 - 0.05, b + 0.045, b + 0.075, z0 + height * 0.45, z0 + height * 0.95,
               {"color": (0.93, 0.92, 0.88)})                                            # a towel on it
    elif t == "NCH":
        bx.box(-w / 2, w / 2, b, b + 0.08, z0, z0 + 0.012, stone)
        bx.box(-w / 2, w / 2, b, b + 0.08, z0 + height - 0.012, z0 + height, stone)
        bx.box(-w / 2 + 0.02, w / 2 - 0.02, b + 0.07, b + 0.08, z0 + height - 0.03, z0 + height - 0.015,
               {"color": (1.0, 0.95, 0.78)})                                             # the LED strip
        for i_, c_ in enumerate(((0.95, 0.95, 0.95), (0.55, 0.42, 0.30), (0.30, 0.45, 0.40))):
            xx = -w / 2 + 0.10 + i_ * 0.16
            bx.box(xx, xx + 0.06, b + 0.01, b + 0.07, z0 + 0.012, z0 + 0.20, {"color": c_})   # bottles
    elif t == "RUG":
        bx.box(-w / 2, w / 2, -d / 2, d / 2, 0.0, 0.012, {"color": (0.78, 0.72, 0.62)})
    elif t == "STL":
        teak = {"color": (0.62, 0.42, 0.25)}
        bx.box(-w / 2, w / 2, -d / 2, d / 2, 0.40, 0.45, teak)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx.box(sx * (w / 2 - 0.04) - 0.02, sx * (w / 2 - 0.04) + 0.02,
                       sy * (d / 2 - 0.04) - 0.02, sy * (d / 2 - 0.04) + 0.02, 0.0, 0.40, teak)
        bx.frustum(-0.08, 0.0, 0.035, 0.035, 0.035, 0.035, 0.45, 0.55, {"color": (0.97, 0.95, 0.88)})
        bx.frustum(0.08, 0.05, 0.03, 0.03, 0.03, 0.03, 0.45, 0.52, {"color": (0.97, 0.95, 0.88)})
    elif t == "DT":
        bx.box(-0.60, 0.60, -0.40, 0.40, 0.72, 0.75, wood)                             # the top
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx.box(sx * 0.53 - 0.03, sx * 0.53 + 0.03, sy * 0.33 - 0.03, sy * 0.33 + 0.03, 0.0, 0.72, wood)
        seat = {"color": (0.55, 0.42, 0.30)}
        for sx in (-0.30, 0.30):
            for sy in (-1, 1):
                cy_ = sy * 0.62
                bx.box(sx - 0.21, sx + 0.21, cy_ - 0.20, cy_ + 0.20, 0.43, 0.47, seat)
                by0 = cy_ + sy * 0.17
                bx.box(sx - 0.20, sx + 0.20, min(by0, by0 + sy * 0.04), max(by0, by0 + sy * 0.04), 0.47, 0.92, seat)
                for lx in (-0.17, 0.17):
                    for ly in (-0.16, 0.16):
                        bx.box(sx + lx - 0.015, sx + lx + 0.015, cy_ + ly - 0.015, cy_ + ly + 0.015, 0.0, 0.43, seat)
    elif t == "RCP":
        # a hotel front desk: a curved-front counter with a stone top and a lower writing shelf,
        # a lit logo wall behind, two computers, a bell
        lam = {"color": (0.30, 0.22, 0.16)}
        gold = {"color": (0.80, 0.66, 0.35)}
        bx.box(-w / 2, w / 2, b, b + 0.08, 0.0, height, {"color": (0.42, 0.33, 0.26)})  # logo wall
        bx.box(-0.60, 0.60, b + 0.08, b + 0.09, 1.50, 1.90, gold)                       # the logo
        cy_ = b + 0.80
        bx.box(-w / 2 + 0.20, w / 2 - 0.20, cy_, cy_ + 0.45, 0.0, 1.05, lam)          # front
        bx.box(-w / 2 + 0.15, w / 2 - 0.15, cy_ - 0.05, cy_ + 0.55, 1.05, 1.10, stone)  # top
        bx.box(-w / 2 + 0.20, w / 2 - 0.20, cy_ + 0.45, cy_ + 0.47, 0.30, 0.95, gold)   # trim
        bx.box(-w / 2 + 0.25, w / 2 - 0.25, cy_ - 0.35, cy_, 0.72, 0.75, stone)        # work top
        for sx in (-0.6, 0.6):
            bx.box(sx - 0.22, sx + 0.22, cy_ - 0.30, cy_ - 0.27, 0.80, 1.10, dark)
        bx.frustum(0.9, cy_ + 0.25, 0.05, 0.05, 0.02, 0.02, 1.10, 1.16, gold)
    elif t in ("TP", "SD"):
        bx.box(-w / 2, w / 2, b, b + d, z0, z0 + height, chrome)
    elif t == "FD":
        bx.box(-w / 2, w / 2, b, -b, -0.004, 0.002, chrome)
    elif t.startswith("SK"):
        # the sink in its own base cabinet under a stone top (one run with the kitchen modules)
        cab = {"color": (0.93, 0.92, 0.89)}
        door = {"color": (0.38, 0.30, 0.24)}
        b6 = -0.30
        bx.box(-w / 2, w / 2, b6 + 0.05, -b6 - 0.05, 0.0, 0.10, dark)
        bx.box(-w / 2, w / 2, b6, -b6 - 0.03, 0.10, 0.82, cab)
        bx.box(-w / 2 + 0.01, w / 2 - 0.01, -b6 - 0.03, -b6 - 0.01, 0.13, 0.80, door)
        bx.box(-w / 2, w / 2, b6, -b6, 0.82, 0.86, stone)
        bx.box(-w / 2, w / 2, b6, b6 + 0.02, 0.86, 1.45, {"color": (0.95, 0.95, 0.93)})
        nb = 2 if t == "SK2" else 1
        for k_ in range(nb):
            cx_ = -w / 2 + w * (k_ + 0.5) / nb
            bx.box(cx_ - 0.20, cx_ + 0.20, -0.20, 0.18, 0.70, 0.865, chrome)          # the bowl
        bx.frustum(0.0, b6 + 0.08, 0.02, 0.02, 0.02, 0.02, 0.86, 1.15, chrome)        # the tap
        bx.box(-0.015, 0.015, b6 + 0.08, b6 + 0.28, 1.12, 1.15, chrome)
    else:
        bx.box(-w / 2, w / 2, b, -b, z0, z0 + max(height, 0.01), white)
    from core.wanic_catalog import FURNITURE
    g = bx.group(name, "structure", "furniture" if t in FURNITURE else "fixture", t,
                 "IfcFurnishingElement" if t in FURNITURE else "IfcSanitaryTerminal")
    if g is not None:
        g.ext[EXT_KEY]["info"] = [["ชนิด", name], ["รหัส", t],
                                  ["ระดับติดตั้ง", f"{z0:.2f} ม. จากพื้น" if z0 else "วางบนพื้น"]]
    return g


def wall_offset(E, wl) -> float:
    """How far the wall's centre sits off its grid line, towards the
    outside: an exterior wall stands so that its outside plaster is flush
    with the outer faces of the columns and the beam above (one plumb,
    even face from the ground beam to the ring beam); an interior wall
    stays on the grid line."""
    s, lib = E["settings"], E["lib"]
    if not wl.get("exterior") or not s.get("wall_flush", True):
        return 0.0
    sp = wall_spec(s, True)
    half = float(lib["C1"]["b"]) / 2
    return max(half - sp["po"] - sp["t"] / 2, 0.0)


def _walls(E, add):
    s, lib, H = E["settings"], E["lib"], E["H"]
    canopies = canopy_doors(E) if s.get("canopy") else set()
    G = Grid(E)
    half = float(lib["C1"]["b"]) / 2
    for wl in E["walls"]:
        z0 = wl["floor"] * H
        wh = H - float(lib[wl["beam"]]["h"])
        if wh <= 0.05:
            continue
        p0, p1, L = wl["p0"], wl["p1"], wl["L"]
        if L <= 2 * half + 0.05:
            continue
        ext = bool(wl.get("exterior"))
        sp = wall_spec(s, ext)
        t, T = sp["t"], sp["T"]
        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
        off = wall_offset(E, wl)
        ox, oy = wl.get("out") or (0.0, 0.0)
        # wall-local across axis: +d = left of p0→p1; the outside side
        out_left = (-uy * ox + ux * oy) > 0 if ext else True
        sgn = 1.0 if out_left else -1.0
        c0 = (p0[0] + ox * off, p0[1] + oy * off)     # wall centre line

        def at(dist, z, d=0.0):
            return (c0[0] + ux * dist - uy * d, c0[1] + uy * dist + ux * d, z)

        where = G.span(p0, p1)
        floor_ = _floor_name(wl["floor"])
        side = "ผนังภายนอก" if ext else "ผนังภายใน"
        kind_name = f"{side} {sp['name']}"
        layers = [("ฉาบปูนผนังภายนอก" if ext else "ฉาบปูนผนังภายใน",
                   sgn * (t / 2 + sp["po"] / 2), sp["po"]),
                  ("ฉาบปูนผนังภายใน", -sgn * (t / 2 + sp["pi"] / 2), sp["pi"])]
        aac = sp["recipe"] in ("6.10", "6.11", "6.12", "6.13", "6.14")

        def piece(a, b, z, height):
            if b - a <= 0.02 or height <= 0.02:
                return
            area = (b - a) * height
            add(_member("structure", "wall", kind_name, "rect",
                        dict(b=_mm(t), h=_mm(height)),
                        [at(a, z), at(b, z)], anchor="bc", ifc="IfcWall",
                        name=f"{kind_name} · {floor_} · {where}",
                        key=kind_name,
                        info=[("ชนิด", kind_name),
                              ("สูตรวัสดุ", f"หลักเกณฑ์ 2569 หมวด 6 ข้อ {sp['recipe']}"),
                              ("ความหนาเนื้อผนัง", f"{t * 100:g} ซม."),
                              ("ความหนาฉาบ", f"ใน {sp['pi'] * 100:g} ซม. · "
                                             f"นอก {sp['po'] * 100:g} ซม."),
                              ("ความหนารวม", f"{T * 100:g} ซม."),
                              ("แนวผนัง", "ผิวฉาบนอกเสมอผิวเสาและคาน" if off > 1e-6
                               else "กึ่งกลางเสา"),
                              ("ชั้น", floor_), ("ตำแหน่ง", where),
                              ("ชิ้นนี้", f"ยาว {b - a:.2f} ม. สูง {height:.2f} ม."),
                              ("พื้นที่", f"{area:.2f} ตร.ม."),
                              ("รายการ BOQ", "หมวด 6 งานผนัง/ฉาบ")]),
                "wall")

        def skin(a, b, z, height):
            """Plaster on both faces of a stretch of wall (masonry and the
            concrete bands alike)."""
            if b - a <= 0.02 or height <= 0.02:
                return
            area = (b - a) * height
            for lname, d, pt in layers:
                if pt <= 1e-4 or not s.get("plaster_3d", True):   # the foot band below is drawn all the same
                    continue
                gp = _member("structure", "plaster", lname, "rect",
                            dict(b=_mm(pt), h=_mm(height)),
                            [at(a, z, d), at(b, z, d)], anchor="bc",
                            ifc="IfcCovering",
                            name=f"{lname} หนา {pt * 100:g} ซม. · {floor_} · {where}",
                            key=lname,
                            info=[("ชนิด", lname),
                                  ("สูตรวัสดุ", "หลักเกณฑ์ 2569 หมวด 7 ข้อ "
                                   + ("7.3" if aac else "7.2")),
                                  ("ความหนา", f"{pt * 100:g} ซม."),
                                  ("บนผนัง", kind_name),
                                  ("ชั้น", floor_), ("ตำแหน่ง", where),
                                  ("พื้นที่", f"{area:.2f} ตร.ม."),
                                  ("ค่าแรง", "ว480 2.3.1.2 "
                                   + ("ภายนอก" if "ภายนอก" in lname else "ภายใน"))])
                add(gp, "plaster")
                if s.get("minimal") and ext and gp is not None and "ภายนอก" in lname:
                    gp.material = {"color": MINI_WHITE, "mat": "สีทาภายนอก ขาว"}
                from core import wanic_paint as PA
                if PA.scheme(s) and ext and gp is not None and "ภายนอก" in lname:
                    sc_ = PA.scheme(s)
                    gp.material = {"color": sc_["wall"], "mat": f"สีทาภายนอก {sc_['wall_name']}"}
            # มินิมอล: a grey band along the foot of the outside walls (the references' plinth)
            from core import wanic_paint as PA        # … and every house with a paint scheme (17 Dec)
            sc_ = PA.scheme(s)
            if (s.get("minimal") or sc_) and ext and wl["floor"] == 0 and z < MINI_PLINTH:
                d0 = sgn * (t / 2 + sp["po"])
                bx = _Boxes(c0, (ux, uy), 0.0)
                pc_, pn_ = (sc_["accent"], sc_["accent_name"]) if sc_ else (MINI_GREY, "เทาเข้ม")
                bx.box(a, b, min(d0, d0 + sgn * 0.004), max(d0, d0 + sgn * 0.004), z,
                       min(z + height, MINI_PLINTH), {"color": pc_, "mat": f"สีทาภายนอก {pn_}"})
                g_ = bx.group(f"แถบสีฐานผนัง · {floor_} · {where}", "structure", "plinth", "แถบสีฐาน", "IfcCovering")
                if g_ is not None:
                    _tag(g_, "structure", "plinth", "แถบสีฐาน",
                         [("ชนิด", f"แถบสีทาฐานผนังภายนอก สี{pn_}" + ("" if sc_ else " (มินิมอล)")),
                          ("สูง", f"{MINI_PLINTH:.2f} ม. จากพื้นชั้น 1"),
                          ("รายการ BOQ", "รวมในงานทาสีภายนอก")])
                    add(g_, "plinth")
        band = float(s.get("band", 0.10))
        cur = half
        scur = half
        for sdist, op in _openings_on(p0, p1, wl["openings"]):
            ow, oh, sill = opening_size(op, s)
            door = op.get("type") != "window"
            a = max(half + band, sdist - ow / 2)
            b = min(L - half - band, sdist + ow / 2)
            if b - a < 0.1:
                continue
            top = min(sill + oh, wh)
            lo = 0.0 if door else max(sill - band, 0.0)
            piece(cur, a - band, z0, wh)
            piece(a - band, b + band, z0, lo)           # under a window
            hi = min(top + band, wh)
            piece(a - band, b + band, z0 + hi, wh - hi)  # over the opening
            # plaster: the wall less the opening itself (it covers the bands)
            bottom = 0.0 if door else sill
            skin(scur, a, z0, wh)
            skin(a, b, z0, bottom)
            skin(a, b, z0 + top, wh - top)
            scur = b
            if band > 0:
                add(opening_band(c0, (ux, uy), z0, a, b, sill if not door
                                 else 0.0, top, t, band, wh, door), "band")
            kind = "door" if door else "window"
            add(opening_set(op, s, c0, (ux, uy), z0, a, b, sill, top, T),
                kind)
            if door and ext and wl["floor"] == 0 and s.get("canopy") and id(op) in canopies:
                face = t / 2 + sp["po"]
                add(canopy_member(at((a + b) / 2, z0, sgn * face), (-uy * sgn, ux * sgn), (ux, uy),
                                  b - a, top), "canopy")
            cur = max(cur, b + band)
        piece(cur, L - half, z0, wh)
        skin(scur, L - half, z0, wh)
        # เอ็นทับหลังกลางผนัง (review 28 Dec: ผนังก่อแรงตั้งฉากผนัง h/t เกิน 20): full-length bands at the
        # heights the infill check asks for, broken where an opening crosses them
        lv_ = mid_band_levels(s, ext)
        if lv_ and band > 0:
            ops_ = [(sd_, *opening_size(op_, s)) for sd_, op_ in _openings_on(p0, p1, wl["openings"])]
            bx = _Boxes(c0, (ux, uy), z0)
            conc = _paint("concrete")
            for a_, b_, zb_ in mid_band_spans(L, half, wh, ops_, lv_, band):
                bx.box(a_, b_, -t / 2, t / 2, zb_, zb_ + band, conc)
            add(bx.group("เอ็นทับหลังกลางผนัง ค.ส.ล.", "structure", "band", "เอ็นทับหลังกลางผนัง", "IfcBeam"), "band")


# ---------------------------------------------------------------------------
# Doors and windows as real sets, and the concrete band round them
# ---------------------------------------------------------------------------

class _Boxes:
    """Oriented boxes in one mesh, in wall coordinates: ``s`` along the
    wall from ``p0``, ``d`` across it (0 = wall centre), ``z`` up."""

    def __init__(self, p0, u, z0=0.0):
        from core.mesh import Mesh
        self.mesh = Mesh()
        self.p0, self.u, self.z0 = p0, u, z0
        self.n = (-u[1], u[0])

    def P(self, s, d, z):
        from PySide6.QtGui import QVector3D
        return QVector3D(self.p0[0] + self.u[0] * s + self.n[0] * d,
                         self.p0[1] + self.u[1] * s + self.n[1] * d,
                         self.z0 + z)

    def box(self, s0, s1, d0, d1, z0, z1, attrs=None):
        if s1 - s0 < 1e-4 or d1 - d0 < 1e-4 or z1 - z0 < 1e-4:
            return
        from PySide6.QtGui import QVector3D
        c = self.P((s0 + s1) / 2, (d0 + d1) / 2, (z0 + z1) / 2)
        quads = [
            [(s0, d0, z0), (s1, d0, z0), (s1, d1, z0), (s0, d1, z0)],
            [(s0, d0, z1), (s1, d0, z1), (s1, d1, z1), (s0, d1, z1)],
            [(s0, d0, z0), (s1, d0, z0), (s1, d0, z1), (s0, d0, z1)],
            [(s0, d1, z0), (s1, d1, z0), (s1, d1, z1), (s0, d1, z1)],
            [(s0, d0, z0), (s0, d1, z0), (s0, d1, z1), (s0, d0, z1)],
            [(s1, d0, z0), (s1, d1, z0), (s1, d1, z1), (s1, d0, z1)],
        ]
        for q in quads:
            pts = [self.P(*v) for v in q]
            nrm = QVector3D.crossProduct(pts[1] - pts[0], pts[2] - pts[0])
            mid = (pts[0] + pts[2]) * 0.5
            if QVector3D.dotProduct(nrm, mid - c) < 0:
                pts = pts[::-1]
            f = self.mesh.add_face(pts)
            if attrs and f is not None:
                f.attrs.update(attrs)

    def frustum(self, s, d, rs0, rd0, rs1, rd1, z0, z1, attrs=None, n=20):
        """An elliptic frustum standing at (s, d): radii (rs0, rd0) at z0
        and (rs1, rd1) at z1, capped both ends (bowls, pedestals, pipes)."""
        if z1 - z0 < 1e-4:
            return
        ring0 = [self.P(s + rs0 * math.cos(2 * math.pi * i / n),
                        d + rd0 * math.sin(2 * math.pi * i / n), z0) for i in range(n)]
        ring1 = [self.P(s + rs1 * math.cos(2 * math.pi * i / n),
                        d + rd1 * math.sin(2 * math.pi * i / n), z1) for i in range(n)]
        faces = [ring1, ring0[::-1]]
        for i in range(n):
            j = (i + 1) % n
            faces.append([ring0[i], ring0[j], ring1[j], ring1[i]])
        # ccw seen from outside: the left normal frame flips when u×n < 0
        flip = self.u[0] * self.n[1] - self.u[1] * self.n[0] < 0
        for q in faces:
            f = self.mesh.add_face(q[::-1] if flip else q)
            if attrs and f is not None:
                f.attrs.update(attrs)

    def shell(self, s, d, rs0, rd0, rs1, rd1, t, z0, z1, attrs=None, inner=None, n=28):
        """A hollow elliptic tub/bowl: an outer wall from (rs0, rd0) at z0 to
        (rs1, rd1) at z1, ``t`` thick, a rolled rim on top and the inside
        floor ``t`` above z0 (painted ``inner`` if given)."""
        if z1 - z0 < 1e-4:
            return

        def ring(rs, rd, z):
            return [self.P(s + rs * math.cos(2 * math.pi * i / n),
                           d + rd * math.sin(2 * math.pi * i / n), z) for i in range(n)]
        o0, o1 = ring(rs0, rd0, z0), ring(rs1, rd1, z1)
        i0 = ring(max(rs0 - t, 0.01), max(rd0 - t, 0.01), z0 + t)
        i1 = ring(rs1 - t, rd1 - t, z1)
        flip = self.u[0] * self.n[1] - self.u[1] * self.n[0] < 0
        faces = [(o0[::-1], attrs)]
        for k in range(n):
            j = (k + 1) % n
            faces.append(([o0[k], o0[j], o1[j], o1[k]], attrs))          # outside
            faces.append(([i1[k], i1[j], i0[j], i0[k]], inner or attrs))  # inside
            faces.append(([o1[k], o1[j], i1[j], i1[k]], attrs))          # rim
        faces.append((i0, inner or attrs))                               # inside floor
        for q, a in faces:
            f = self.mesh.add_face(q[::-1] if flip else q)
            if a and f is not None:
                f.attrs.update(a)

    def prism(self, pts, d0, d1, attrs=None):
        """A flat piece of any outline ``pts`` [(s, z)] in the wall plane,
        from ``d0`` to ``d1`` across it — the curved frames and the
        masonry round them, one clean face each side (no slices)."""
        clean = []
        for q in pts:
            if not clean or abs(q[0] - clean[-1][0]) + abs(q[1] - clean[-1][1]) > 1e-6:
                clean.append(q)
        if len(clean) > 1 and abs(clean[0][0] - clean[-1][0]) + abs(clean[0][1] - clean[-1][1]) <= 1e-6:
            clean.pop()
        pts = clean
        if len(pts) < 3 or d1 - d0 < 1e-4:
            return
        cs = sum(q[0] for q in pts) / len(pts)
        cz = sum(q[1] for q in pts) / len(pts)
        cd = (d0 + d1) / 2

        def put(loop_sdz, out):
            q = [self.P(*v) for v in loop_sdz]
            nx = ny = nz = 0.0
            for i in range(len(q)):
                a_, b_ = q[i], q[(i + 1) % len(q)]
                nx += (a_.y() - b_.y()) * (a_.z() + b_.z())
                ny += (a_.z() - b_.z()) * (a_.x() + b_.x())
                nz += (a_.x() - b_.x()) * (a_.y() + b_.y())
            o = self.P(*out)
            c = self.P(cs, cd, cz)
            if nx * (o.x() - c.x()) + ny * (o.y() - c.y()) + nz * (o.z() - c.z()) < 0:
                q = q[::-1]
            f = self.mesh.add_face(q)
            if attrs and f is not None:
                f.attrs.update(attrs)
        put([(s_, d1, z_) for s_, z_ in pts], (cs, d1 + 1.0, cz))
        put([(s_, d0, z_) for s_, z_ in pts], (cs, d0 - 1.0, cz))
        # each side faces out by the outline's own turning (a stepped outline has inside corners, where
        # "away from the centre" points in — owner 25 Dec: the model's own volume = the bill's)
        turn = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                   for i in range(len(pts)))
        sg = 1.0 if turn > 0 else -1.0
        for i in range(len(pts)):
            (sa, za), (sb, zb) = pts[i], pts[(i + 1) % len(pts)]
            if abs(sa - sb) + abs(za - zb) < 1e-6:
                continue
            put([(sa, d0, za), (sb, d0, zb), (sb, d1, zb), (sa, d1, za)],
                (cs + sg * (zb - za), cd, cz - sg * (sb - sa)))      # put() weighs it from the centre

    def group(self, name, part, kind, mark, ifc):
        from core.group import Group
        if not self.mesh.faces:
            return None
        g = Group(self.mesh, name=name)
        g.ifc = {"class": ifc, "name": name}
        return _tag(g, part, kind, mark)


def canopy_doors(E) -> set:
    """``id()`` of the doors that take a canopy (มินิมอล ชุดที่ 4): the main entrance only — the ground-floor
    outside door on the front face (the widest, then the leftmost); none on the sides and back — as in the owner's
    MB references D23/D24/D28/D35, where the side and back doors have none (owner, 8 Dec «วัสดุที่เกินมา»)."""
    cands = []
    for wl in E["walls"]:
        if wl["floor"] != 0 or not wl.get("exterior"):
            continue
        ox, oy = wl.get("out") or (0.0, 0.0)
        for op in wl["openings"]:
            if op.get("type", "door") == "window":
                continue
            if oy > -0.5:
                continue                                 # side and back doors: none
            front = 0
            cands.append((front, -float(op.get("w") or 0.0), float(op.get("x") or 0.0),
                          float(op.get("y") or 0.0), id(op)))
    return {min(cands)[-1]} if cands else set()


def canopy_spots(E) -> list:
    """The door canopies (:func:`canopy_doors`) as the calc reads them: [{"axis", "line" (the wall's beam line at
    the ground), "at" (the door's centre along it), "W", "D", "door" (its width), "where" (x, y)}]."""
    s = E["settings"]
    if not s.get("canopy"):
        return []
    ids = canopy_doors(E)
    out = []
    for wl in E["walls"]:
        if wl["floor"] != 0 or not wl.get("exterior"):
            continue
        p0, p1 = wl["p0"], wl["p1"]
        horiz = abs(p1[1] - p0[1]) < 1e-6
        L = math.dist(p0, p1)
        if L < 1e-6:
            continue
        for sd, op in _openings_on(p0, p1, wl["openings"]):
            if id(op) not in ids:
                continue
            ow, _oh, _sill = opening_size(op, s)
            x = p0[0] + (p1[0] - p0[0]) * sd / L
            y = p0[1] + (p1[1] - p0[1]) * sd / L
            out.append({"axis": "x" if horiz else "y", "line": p0[1] if horiz else p0[0], "at": x if horiz else y,
                        "W": ow + 2 * CANOPY_OVER, "D": CANOPY_DEPTH, "door": ow, "where": (x, y)})
    return out


def canopy_member(foot, out, along, width, top):
    """กันสาดหน้าประตู (มินิมอล ชุดที่ 4): a metal-sheet lean-to ``CANOPY_DEPTH`` out from the wall face over a
    door, ``CANOPY_OVER`` wider each side, its high edge 0.30 m over the door head, a fascia board on its
    front and two steel-tube arms under it."""
    W = width + 2 * CANOPY_OVER
    D = CANOPY_DEPTH
    tan = math.tan(math.radians(CANOPY_PITCH))
    z_hi = top + 0.30
    z_lo = z_hi - D * tan
    bx = _Boxes((foot[0], foot[1]), out, foot[2])
    # across the canopy (along the wall): d; out from the wall: s
    sheet = {"color": (0.50, 0.52, 0.55)}
    steel = {"color": (0.18, 0.18, 0.20)}
    board = _paint("fascia")
    bx.prism([(0.0, z_hi), (D, z_lo), (D, z_lo + 0.03), (0.0, z_hi + 0.03)], -W / 2, W / 2, sheet)
    bx.prism([(D - 0.025, z_lo - 0.15), (D, z_lo - 0.15), (D, z_lo + 0.05), (D - 0.025, z_lo + 0.05)],
             -W / 2, W / 2, board)
    ad = CANOPY_ARM_D
    for d_ in (-W / 2 + 0.10, W / 2 - 0.10):
        bx.prism([(0.0, z_hi - ad), (D - 0.03, z_lo - ad), (D - 0.03, z_lo), (0.0, z_hi)],
                 d_ - ad / 2, d_ + ad / 2, steel)
    # the front tube between the arms' tips (โครงเหล็กกล่อง: the sheet's front edge rests on it)
    zf = z_hi - (D - 0.08) * tan
    bx.prism([(D - 0.08, zf - 0.05), (D - 0.03, zf - 0.05 - 0.05 * tan), (D - 0.03, zf - 0.05 * tan), (D - 0.08, zf)],
             -W / 2 + 0.05, W / 2 - 0.05, steel)
    area = W * D / math.cos(math.radians(CANOPY_PITCH))
    g = bx.group(f"กันสาดหน้าประตู · {W:.2f} × {D:.2f} ม.", "structure", "canopy", "กันสาด", "IfcRoof")
    if g is not None:
        _tag(g, "structure", "canopy", "กันสาด",
             [("ชนิด", CANOPY_TEXT), ("ขนาด", f"{W:.2f} × {D:.2f} ม. ลาด {CANOPY_PITCH:g}°"),
              ("พื้นที่", f"{area:.2f} ตร.ม."), ("รายการ BOQ", "หมวด 7 งานหลังคา · ว480 2.1.8")])
        g.ext[EXT_KEY]["area"] = round(area, 3)
    return g


def _paint(key, opacity=None):
    from core.wanic_catalog import COLORS
    a = {"color": COLORS[key]}
    if opacity is not None:
        a["opacity"] = opacity
    return a


def opening_set(op, s, p0, u, z, a, b, sill, top, wt):
    """One door or window as a set: frame (วงกบ), leaves (บาน), glass and a
    handle, painted — a single group (one IfcDoor / IfcWindow)."""
    from core.wanic_catalog import opening_type
    code, spec = opening_type(op)
    bx = _Boxes(p0, u, z)
    alu = spec["frame"] == "alu"
    fw = 0.04 if alu else 0.05                  # frame face
    fd = min(0.10, wt) / 2                      # frame depth (half)
    gap = 0.002
    frame = _paint(spec.get("colour") or ("alu" if alu else "wood_dark"))
    if alu and s.get("minimal") and not spec.get("colour"):
        frame = _paint("black")                 # มินิมอล: black frames, as the references
    door = spec["kind"] == "door"
    bottom = 0.0 if door else sill
    if spec.get("shape") in ("arch", "round") and not door:
        _curved_window(bx, spec, a, b, sill, top, fw, fd, frame)
        name = opening_name(op, s)
        return bx.group(name, "structure", "window", name, "IfcWindow")
    # Frame: two jambs and a head; a sill on a window.
    bx.box(a, a + fw, -fd, fd, bottom, top, frame)
    bx.box(b - fw, b, -fd, fd, bottom, top, frame)
    bx.box(a + fw + gap, b - fw - gap, -fd, fd, top - fw, top, frame)
    if not door:
        bx.box(a + fw + gap, b - fw - gap, -fd, fd, sill, sill + fw, frame)
    i0, i1 = a + fw + gap, b - fw - gap
    j0, j1 = (bottom + 0.01 if door else sill + fw + gap), top - fw - gap
    n = max(int(spec["leaves"]), 0)
    glass = _paint("glass", 0.62 if spec.get("frost") else 0.24)
    grid = spec.get("grid")
    bar = 0.022                                  # a muntin's face

    def muntins(x0, x1, z0, z1, d=0.0):
        """The grid bars (ลูกฟักกระจก) over one pane, both faces."""
        if not grid:
            return
        nc, nr = int(grid[0]), int(grid[1])
        for i in range(1, nc):
            x = x0 + (x1 - x0) * i / nc
            bx.box(x - bar / 2, x + bar / 2, d - 0.012, d + 0.012, z0, z1, frame)
        for j in range(1, nr):
            zz = z0 + (z1 - z0) * j / nr
            bx.box(x0, x1, d - 0.012, d + 0.012, zz - bar / 2, zz + bar / 2, frame)
    # A fixed glass transom over the leaves and / or a side light, behind
    # a mullion of the frame section.
    tr = float(spec.get("transom") or 0.0)
    if tr > 0 and j1 - j0 > tr + 0.3:
        mz = j1 - tr
        bx.box(i0, i1, -fd, fd, mz, mz + fw, frame)
        bx.box(i0, i1, -0.003, 0.003, mz + fw + gap, j1, glass)
        j1 = mz - gap
    if tr > 0 and spec.get("transom_grid") and j1 < top - fw - gap - 0.05:
        _grid_bars(bx, spec["transom_grid"], i0, i1, j1 + fw + 2 * gap, top - fw - gap, frame, bar)
    leaf_col = _paint(spec.get("colour") or
                      ("pvc" if spec["leaf"] == "prefab" else
                       "alu" if spec["leaf"] == "alu" else
                       "teak" if spec["leaf"] == "teak" else "wood"))
    sd = float(spec.get("side") or 0.0)
    sides = int(spec.get("sides") or 0)
    if sd > 0 and i1 - i0 > sd * (2 if sides == 2 else 1) + 0.3:
        # side lights: on the right (the old sets), the left (1) or both sides (2) — ประตูทางเข้าหลัก (ข้อ 57)
        for left in ((True, False) if sides == 2 else (True,) if sides == 1 else (False,)):
            if left:
                mx = i0 + sd
                bx.box(mx - fw, mx, -fd, fd, j0, j1, frame)
                _side_light(bx, spec, i0, mx - fw - gap, j0, j1, glass, frame, leaf_col, bar, inner=+1)
                i0 = mx + gap
            else:
                mx = i1 - sd
                bx.box(mx, mx + fw, -fd, fd, j0, j1, frame)
                _side_light(bx, spec, mx + fw + gap, i1, j0, j1, glass, frame, leaf_col, bar, inner=-1)
                i1 = mx - gap
    if n == 0:                                   # fixed glass
        bx.box(i0, i1, -0.003, 0.003, j0, j1, glass)
        muntins(i0, i1, j0, j1)
    else:
        lw = (i1 - i0) / n
        for k in range(n):
            s0 = i0 + k * lw + gap
            s1 = i0 + (k + 1) * lw - gap
            d_off = (0.02 if k % 2 else -0.02) if spec["slide"] else 0.0
            if code == "W5":                     # louvres
                zz = j0
                while zz + 0.09 <= j1:
                    bx.box(s0, s1, -0.03, 0.03, zz, zz + 0.006, glass)
                    zz += 0.10
                bx.box(s0, s0 + 0.03, -0.03, 0.03, j0, j1, leaf_col)
                bx.box(s1 - 0.03, s1, -0.03, 0.03, j0, j1, leaf_col)
                continue
            if spec["glass"] > 0:
                st = 0.012 if spec["glass"] >= 0.95 else \
                    0.04 if spec["leaf"] == "alu" else 0.06
                d0, d1 = -0.0175 + d_off, 0.0175 + d_off
                bx.box(s0, s0 + st, d0, d1, j0, j1, leaf_col)
                bx.box(s1 - st, s1, d0, d1, j0, j1, leaf_col)
                bx.box(s0 + st, s1 - st, d0, d1, j1 - st, j1, leaf_col)
                bx.box(s0 + st, s1 - st, d0, d1, j0, j0 + st, leaf_col)
                if door and spec["glass"] < 0.9 and j1 - j0 > 1.2:
                    # A kick rail low on a glazed door.
                    bx.box(s0 + st, s1 - st, d0, d1, j0 + st + 0.001,
                           j0 + 0.30, leaf_col)
                    g0 = j0 + 0.301
                else:
                    g0 = j0 + st + 0.001
                bx.box(s0 + st, s1 - st, -0.003 + d_off, 0.003 + d_off,
                       g0, j1 - st, glass)
                muntins(s0 + st, s1 - st, g0, j1 - st, d_off)
            elif spec.get("face") and spec["face"] != "panel" and door and j1 - j0 > 1.2:
                _leaf_face(bx, spec, k, n, s0, s1, j0, j1, d_off, leaf_col, glass)
            else:
                bx.box(s0, s1, -0.0175 + d_off, 0.0175 + d_off, j0, j1,
                       leaf_col)
                if door and spec.get("panels") and j1 - j0 > 1.2:
                    # a carved teak leaf: six raised panels (ลูกฟัก) in two
                    # columns, a deeper bead round each
                    pc = _paint("teak_dark")
                    cw = (s1 - s0 - 0.24) / 2
                    rows = ((j0 + 0.12, j0 + 0.70), (j0 + 0.82, j0 + 1.30),
                            (j0 + 1.42, j1 - 0.12))
                    for cx_ in (s0 + 0.08, s0 + 0.16 + cw):
                        for z0p, z1p in rows:
                            for dz0, dz1, sg in ((0.0175, 0.0225, 1), (-0.0225, -0.0175, -1)):
                                bx.box(cx_, cx_ + cw, dz0 + d_off, dz1 + d_off, z0p, z1p, pc)
                                bx.box(cx_ + 0.03, cx_ + cw - 0.03,
                                       dz0 + d_off + (0.004 if sg > 0 else -0.004),
                                       dz1 + d_off + (0.004 if sg > 0 else -0.004),
                                       z0p + 0.03, z1p - 0.03, leaf_col)
                # Two raised panels so a solid leaf reads as a door.
                elif door and j1 - j0 > 1.2:
                    pc = _paint("wood_dark") if spec["leaf"] == "wood" \
                        else _paint("alu")
                    for z0p, z1p in ((j0 + 0.15, j0 + 0.85),
                                     (j0 + 1.05, j1 - 0.15)):
                        bx.box(s0 + 0.08, s1 - 0.08, 0.0175 + d_off,
                               0.0215 + d_off, z0p, z1p, pc)
                        bx.box(s0 + 0.08, s1 - 0.08, -0.0215 + d_off,
                               -0.0175 + d_off, z0p, z1p, pc)
            if door and spec.get("handle") == "bar":
                # a long pull bar (มือจับก้านยาว) on the meeting edge, both faces, on two stand-offs
                hx = (s0 + 0.08 if k % 2 else s1 - 0.08) if n > 1 else s1 - 0.12
                metal = _paint("metal")
                hz0, hz1 = bottom + 0.45, min(bottom + 1.85, j1 - 0.10)
                for sg in (1, -1):
                    d_a, d_b = sorted((sg * 0.0175 + d_off, sg * 0.065 + d_off))
                    bx.box(hx - 0.013, hx + 0.013, d_a, d_b, hz0 + 0.08, hz0 + 0.11, metal)
                    bx.box(hx - 0.013, hx + 0.013, d_a, d_b, hz1 - 0.11, hz1 - 0.08, metal)
                    e_a, e_b = sorted((sg * 0.055 + d_off, sg * 0.08 + d_off))
                    bx.box(hx - 0.0125, hx + 0.0125, e_a, e_b, hz0, hz1, metal)
            elif door and not spec["slide"]:
                hx = s1 - 0.07 if k == n - 1 else s0 + 0.07
                hz = bottom + 1.0
                metal = _paint("metal")
                bx.box(hx - 0.015, hx + 0.015, 0.0175 + d_off,
                       0.07 + d_off, hz - 0.015, hz + 0.015, metal)
                bx.box(hx - 0.015, hx + 0.015, -0.07 + d_off,
                       -0.0175 + d_off, hz - 0.015, hz + 0.015, metal)
    kind = "door" if door else "window"
    name = opening_name(op, s)
    return bx.group(name, "structure", kind, name,
                    "IfcDoor" if door else "IfcWindow")


def _shade(attrs, f=0.70):
    c = attrs["color"]
    return {"color": tuple(max(0.0, min(1.0, v * f)) for v in c)}


def _grid_bars(bx, g, x0, x1, z0, z1, frame, bar=0.022, d=0.0):
    """Muntins of ``g`` = (columns, rows) over one pane, both faces."""
    nc, nr = int(g[0]), int(g[1])
    for i in range(1, nc):
        x = x0 + (x1 - x0) * i / nc
        bx.box(x - bar / 2, x + bar / 2, d - 0.012, d + 0.012, z0, z1, frame)
    for j in range(1, nr):
        zz = z0 + (z1 - z0) * j / nr
        bx.box(x0, x1, d - 0.012, d + 0.012, zz - bar / 2, zz + bar / 2, frame)


def _side_light(bx, spec, x0, x1, z0, z1, glass, frame, leaf_col, bar, inner=+1):
    """One side panel of a front-door set (ข้อ 57): clear glass, a glass grid, a solid panel with a narrow
    glass strip on the side next to the leaves (``slit``), or vertical slats on a dark backing (``slat``)."""
    kind = spec.get("side_kind", "glass")
    if x1 - x0 < 0.05:
        return
    if kind == "slit":
        sw = min(0.14, (x1 - x0) * 0.5)
        g0, g1 = (x1 - sw, x1) if inner > 0 else (x0, x0 + sw)
        p0, p1 = (x0, g0 - 0.03) if inner > 0 else (g1 + 0.03, x1)
        bx.box(p0, p1, -0.0175, 0.0175, z0, z1, leaf_col)
        bx.box(g0 - 0.03 if inner > 0 else g1, g0 if inner > 0 else g1 + 0.03, -0.0175, 0.0175, z0, z1, frame)
        bx.box(g0, g1, -0.003, 0.003, z0, z1, glass)
        if spec.get("face") == "hgroove":
            _grooves(bx, p0, p1, z0, z1, 0.0, leaf_col, across=True)
    elif kind == "slat":
        bx.box(x0, x1, -0.010, 0.010, z0, z1, _shade(leaf_col, 0.45))
        x = x0 + 0.01
        while x + 0.03 <= x1:
            bx.box(x, x + 0.03, -0.0225, 0.0225, z0, z1, leaf_col)
            x += 0.055
    else:
        bx.box(x0, x1, -0.003, 0.003, z0, z1, glass)
        if kind == "grid" and spec.get("side_grid"):
            _grid_bars(bx, spec["side_grid"], x0, x1, z0, z1, leaf_col, bar)


def _grooves(bx, s0, s1, z0, z1, d_off, leaf_col, across=True, step=None):
    """Grooves on both faces of a solid piece: dark lines across (``across``) or up it."""
    dark = _shade(leaf_col)
    if across:
        step = step or 0.16
        z = z0 + 0.10
        while z < z1 - 0.08:
            for d_a, d_b in ((0.0175, 0.0195), (-0.0195, -0.0175)):
                bx.box(s0 + 0.03, s1 - 0.03, d_a + d_off, d_b + d_off, z, z + 0.010, dark)
            z += step
    else:
        step = step or 0.07
        x = s0 + step / 2
        while x < s1 - step / 3:
            for d_a, d_b in ((0.0175, 0.0195), (-0.0195, -0.0175)):
                bx.box(x - 0.004, x + 0.004, d_a + d_off, d_b + d_off, z0 + 0.03, z1 - 0.03, dark)
            x += step


def _leaf_face(bx, spec, k, n, s0, s1, j0, j1, d_off, leaf_col, glass):
    """A solid front-door leaf with its face (ข้อ 57): horizontal or vertical grooves, a glass slit up the
    leaf, a herringbone (chevron) of diagonal grooves mirrored on the two leaves, or pinstripes."""
    face = spec["face"]
    d0, d1 = -0.0175 + d_off, 0.0175 + d_off
    if face == "vglass":
        cx = (s0 + s1) / 2 if n == 1 else ((s0 + s1) / 2 + (0.08 if k % 2 == 0 else -0.08) * (s1 - s0))
        g0, g1 = cx - 0.05, cx + 0.05
        z_lo, z_hi = j0 + 0.30, j1 - 0.25
        bx.box(s0, g0, d0, d1, j0, j1, leaf_col)
        bx.box(g1, s1, d0, d1, j0, j1, leaf_col)
        bx.box(g0, g1, d0, d1, j0, z_lo, leaf_col)
        bx.box(g0, g1, d0, d1, z_hi, j1, leaf_col)
        bx.box(g0, g1, -0.003 + d_off, 0.003 + d_off, z_lo, z_hi, glass)
        _grooves(bx, s0, g0, j0, j1, d_off, leaf_col, across=False, step=0.06)
        _grooves(bx, g1, s1, j0, j1, d_off, leaf_col, across=False, step=0.06)
        return
    bx.box(s0, s1, d0, d1, j0, j1, leaf_col)
    if face == "hgroove":
        _grooves(bx, s0, s1, j0, j1, d_off, leaf_col, across=True)
    elif face == "vgroove":
        _grooves(bx, s0, s1, j0, j1, d_off, leaf_col, across=False)
    elif face == "pinstripe":
        dark = _shade(leaf_col)
        edge = s0 if k % 2 else s1
        sg = 1 if k % 2 else -1
        for off in (0.10, 0.15, 0.20):
            x = edge + sg * off
            for d_a, d_b in ((0.0175, 0.0195), (-0.0195, -0.0175)):
                bx.box(x - 0.004, x + 0.004, d_a + d_off, d_b + d_off, j0 + 0.10, j1 - 0.10, dark)
        for zz in (j0 + 0.95, j0 + 1.00, j0 + 1.05):
            for d_a, d_b in ((0.0175, 0.0195), (-0.0195, -0.0175)):
                bx.box(s0 + 0.03, s1 - 0.03, d_a + d_off, d_b + d_off, zz - 0.004, zz + 0.004, dark)
    elif face == "chevron":
        dark = _shade(leaf_col)
        m = 1.0 if k % 2 == 0 else -1.0             # mirrored on the two leaves: a V across the pair
        x0, x1, z0, z1 = s0 + 0.03, s1 - 0.03, j0 + 0.03, j1 - 0.03
        w2 = 0.006 * math.sqrt(2.0)
        c = z0 - (x1 - x0)
        while c < z1:
            # the line z = c + m·(x − xa), xa the leaf's outer edge, clipped to the leaf
            xa = x0 if m > 0 else x1
            pts = []
            for x in (x0, x1):
                pts.append((x, c + m * (x - xa)))
            (xa_, za), (xb_, zb) = pts
            # clip to z0..z1
            def clip(xp, zp, xq, zq):
                if zp < z0:
                    t = (z0 - zp) / (zq - zp)
                    xp, zp = xp + t * (xq - xp), z0
                if zp > z1:
                    t = (z1 - zp) / (zq - zp)
                    xp, zp = xp + t * (xq - xp), z1
                return xp, zp
            if max(za, zb) > z0 and min(za, zb) < z1:
                xa_, za = clip(xa_, za, xb_, zb)
                xb_, zb = clip(xb_, zb, xa_, za)
                if abs(xb_ - xa_) > 0.02:
                    strip = [(xa_, za - w2), (xb_, zb - w2), (xb_, zb + w2), (xa_, za + w2)]
                    bx.prism(strip, 0.0175 + d_off, 0.0195 + d_off, dark)
                    bx.prism(strip, -0.0195 + d_off, -0.0175 + d_off, dark)
            c += 0.10


def _curved_window(bx, spec, a, b, sill, top, fw, fd, frame, n=28):
    """An arched (a semicircular head over two casements) or a round window
    (an oculus), its curved frame and glass as true curved pieces
    (:meth:`_Boxes.prism`), the corners between the curve and the square opening filled with
    rendered masonry (ปูนปั้นรอบวงกบ) so the wall reads closed."""
    import math as _m
    glass = _paint("glass", 0.24)
    infill = _paint("fascia")
    cx, r = (a + b) / 2, (b - a) / 2
    if spec.get("shape") == "round":
        r = min(r, (top - sill) / 2)
        cz, z_lo, z_hi = (sill + top) / 2, (sill + top) / 2 - r, (sill + top) / 2 + r
    else:
        r = min(r, (top - sill) * 0.45)
        cz, z_lo, z_hi = top - r, top - r, top
        # the square part: a sill, two jambs, a springing bar, two casements
        bx.box(a, a + fw, -fd, fd, sill, cz, frame)
        bx.box(b - fw, b, -fd, fd, sill, cz, frame)
        bx.box(a + fw, b - fw, -fd, fd, sill, sill + fw, frame)
        bx.box(a + fw, b - fw, -fd, fd, cz - fw, cz, frame)
        mid = (a + b) / 2
        for s0, s1 in ((a + fw + 0.002, mid - 0.002), (mid + 0.002, b - fw - 0.002)):
            st = 0.04
            j0, j1 = sill + fw + 0.002, cz - fw - 0.002
            bx.box(s0, s0 + st, -0.0175, 0.0175, j0, j1, frame)
            bx.box(s1 - st, s1, -0.0175, 0.0175, j0, j1, frame)
            bx.box(s0 + st, s1 - st, -0.0175, 0.0175, j0, j0 + st, frame)
            bx.box(s0 + st, s1 - st, -0.0175, 0.0175, j1 - st, j1, frame)
            bx.box(s0 + st, s1 - st, -0.003, 0.003, j0 + st, j1 - st, glass)
        # a radial bar up the middle of the fanlight
        bx.box(mid - 0.011, mid + 0.011, -0.012, 0.012, cz, cz + r - fw, frame)
    ri = max(r - fw, 0.01)
    rnd = spec.get("shape") == "round"

    def arc(rad, t0, t1, k=n):
        return [(cx + rad * _m.cos(_m.radians(t0 + (t1 - t0) * i / k)),
                 cz + rad * _m.sin(_m.radians(t0 + (t1 - t0) * i / k))) for i in range(k + 1)]
    if rnd:
        # two halves of the ring, the glass disc, the masonry round it
        for t0, t1 in ((90, 270), (270, 450)):
            bx.prism(arc(r, t0, t1) + arc(ri, t1, t0), -fd, fd, frame)
        bx.prism(arc(ri, 0, 360, 2 * n)[:-1], -0.003, 0.003, glass)
        bx.prism([(cx, sill), (cx, cz - r)] + arc(r, 270, 90)[1:-1] +
                 [(cx, cz + r), (cx, top), (a, top), (a, sill)], -fd, fd, infill)
        bx.prism([(cx, sill), (b, sill), (b, top), (cx, top), (cx, cz + r)] +
                 arc(r, 90, -90)[1:-1] + [(cx, cz - r)], -fd, fd, infill)
        # a cross of glazing bars, as the reference oculus
        bx.box(cx - 0.011, cx + 0.011, -0.012, 0.012, cz - ri, cz + ri, frame)
        bx.box(cx - ri, cx + ri, -0.012, 0.012, cz - 0.011, cz + 0.011, frame)
        return
    # the arched head: the curved frame, the fanlight, the spandrels
    bx.prism(arc(r, 0, 180) + arc(ri, 180, 0), -fd, fd, frame)
    bx.prism(arc(ri, 0, 180), -0.003, 0.003, glass)
    bx.prism([(a, cz), (cx - r, cz)] + arc(r, 180, 90)[1:] + [(a, top)], -fd, fd, infill)
    bx.prism([(cx + r, cz), (b, cz), (b, top)] + arc(r, 90, 0)[:-1], -fd, fd, infill)
    if cx - r > a + 1e-4:                        # a narrower arch: jambs up to the springing
        bx.box(a, cx - r, -fd, fd, sill, cz, infill)
        bx.box(cx + r, b, -fd, fd, sill, cz, infill)


def opening_band(p0, u, z, a, b, sill, top, wt, band, wh, door):
    """The reinforced-concrete band (เสาเอ็น–ทับหลัง) round an opening:
    two posts and a lintel, and a sill beam under a window."""
    bx = _Boxes(p0, u, z)
    conc = _paint("concrete")
    d0, d1 = -wt / 2, wt / 2
    lo = 0.0 if door else max(sill - band, 0.0)
    hi = min(top + band, wh)
    bx.box(a - band, a, d0, d1, lo, hi, conc)
    bx.box(b, b + band, d0, d1, lo, hi, conc)
    if top + band <= wh + 1e-6:
        bx.box(a + 0.001, b - 0.001, d0, d1, top, top + band, conc)
    if not door and sill - band >= -1e-6:
        bx.box(a + 0.001, b - 0.001, d0, d1, sill - band, sill, conc)
    return bx.group("เสาเอ็น-ทับหลัง ค.ส.ล.", "structure", "band",
                    "เสาเอ็น-ทับหลัง", "IfcBeam")


def mid_band_levels(s, ext) -> list:
    """Heights (m above the floor) of the full-length bands in the walls of this kind — set by the design
    when the walls fail out of plane (``settings["wall_bands"]`` = {"ext": [..], "int": [..]})."""
    wb = (s or {}).get("wall_bands") or {}
    return [float(z) for z in (wb.get("ext" if ext else "int") or []) if float(z) > 0]


def mid_band_spans(L, half, wh, ops, levels, band) -> list:
    """[(a, b, z)] along one wall: each band from column face to column face, stopped by every opening
    (``ops`` = [(centre, w, h, sill)]) that crosses its height, with the opening's own post beside it."""
    out = []
    for z in levels:
        if z + band > wh - 1e-6:
            continue
        cuts = []
        for sd, ow, oh, sill in ops:
            if sill - band - 1e-6 <= z <= sill + oh + band + 1e-6:
                cuts.append((sd - ow / 2 - band, sd + ow / 2 + band))
        cur = half
        for a, b in sorted(cuts):
            if a - cur > 0.05:
                out.append((cur, a, z))
            cur = max(cur, b)
        if L - half - cur > 0.05:
            out.append((cur, L - half, z))
    return out


def band_length(w, h, sill, door, band, wh) -> float:
    """Metres of เสาเอ็น/ทับหลัง round one opening (as the 3D band)."""
    lo = 0.0 if door else max(sill - band, 0.0)
    hi = min(sill + h + band, wh) if not door else min(h + band, wh)
    L = 2 * (hi - lo)
    if (0.0 if door else sill) + h + band <= wh + 1e-6:
        L += w
    if not door and sill - band >= -1e-6:
        L += w
    return L


def landing_t(lay, t) -> float:
    """ความหนาชานพัก: as thick as the flights' waist measured upright
    (t·√(1 + (R/g)²)) — both flights' soffits meet the landing's soffit at
    its inner edge, one line of concrete (the standard section)."""
    m = lay["R"] / lay["g"] if lay.get("g") else 0.0
    return round(t * math.sqrt(1 + m * m), 3)


def stair_members(stp, s, z, cols=None) -> list:
    """The flights (side profile extruded across the width) and the
    landing slabs of a stair, from :func:`stair_layout`."""
    lay = stair_layout(stp, s)
    t = float(s["stair_t"])
    tl = landing_t(lay, t)
    out = []
    name = STAIR_TYPES[lay["type"]]
    for i, f in enumerate(lay["flights"]):
        (x, y), (dx, dy) = f["p0"], f["d"]
        nx, ny = dy, -dx
        last = i == len(lay["flights"]) - 1
        fill = dict(d=_mm(tl) if f["z0"] > 1e-6 else 0.0,     # on a landing: full down to its soffit
                    tl=0.0 if last else _mm(tl))               # into a landing: level with its soffit
        # the profile is anchored at its bottom-left: a flight that runs on down to the landing's soffit
        # starts that much lower (owner, 8 Dec — the upper flight sat 1 landing thickness too high, its
        # concrete over the wood treads and its soffit short of the landing's)
        w, zz = f["w"], z + f["z0"] - fill["d"] / 1000.0
        path = [(x - nx * w / 2, y - ny * w / 2, zz), (x + nx * w / 2, y + ny * w / 2, zz)]
        out.append(_member("structure", "stair", "บันได คสล.", "stair",
                           dict(L=_mm(f["L"]), H=_mm(f["n"] * lay["R"]), n=f["n"], t=_mm(t), **fill), path,
                           anchor="bl", ifc="IfcStair",
                           name=f"{name} · ช่วงที่ {i + 1} ({f['n']} ลูกตั้ง)" if len(lay["flights"]) > 1
                           else "บันได คสล."))
    for ld in lay["landings"]:
        xs = [q[0] for q in ld["pts"]]
        ys = [q[1] for q in ld["pts"]]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        top = z + ld["z"]
        out.append(_member("structure", "stair", "ชานพัก", "rect",
                           dict(b=_mm(max(xs) - min(xs)), h=_mm(max(ys) - min(ys))),
                           [(cx, cy, top - tl), (cx, cy, top)], ifc="IfcSlab",
                           name=f"ชานพักบันได หนา {_cm(tl)} ซม. · ระดับ {top:+.2f}"))
    for b in stair_beams(stp, s, z, cols):             # คานรับบันได: under the first step, under the landing
        out.append(_member("structure", "stair_beam", b["mark"], "rect", dict(b=_mm(b["b"]), h=_mm(b["h"])),
                           [b["p0"], b["p1"]], anchor="tc", ifc="IfcBeam", name=b["name"]))
    for c in stair_posts(stp, s, z, cols):             # เสารับคานชานพัก (only where no column line carries it)
        out.append(_member("structure", "stair_post", "SC", "rect", dict(b=_mm(c["b"]), h=_mm(c["b"])),
                           [c["p0"], c["p1"]], ifc="IfcColumn", name=c["name"]))
    return [g for g in out if g is not None]


#: คานรับบันได / ชานพัก and its posts (the stair sheets' standard: 0.15 × 0.30 m
#: beams, 0.15 × 0.15 m posts from the floor)
STAIR_BEAM = (0.15, 0.30)
STAIR_POST = 0.15


def floor_bounds(E, floor):
    """(x0, y0, x1, y1) of a floor's rooms (its outside walls), None without rooms."""
    fl = (E.get("floors") or [])
    rooms = (fl[floor].get("rooms") if floor < len(fl) and isinstance(fl[floor], dict) else None) or []
    if not rooms:
        return None
    return (min(r["x"] for r in rooms), min(r["y"] for r in rooms),
            max(r["x"] + r["w"] for r in rooms), max(r["y"] + r["d"] for r in rooms))


class _Cols(list):
    """The columns of a floor, carrying that floor's beams (``.beams``: [((x, y), (x, y), b)])."""
    beams: list = []


def stair_cols(E, floor) -> list:
    """The (x, y) of the columns that stand on ``floor`` (what a landing beam can rest on); the
    floor's own beams ride along as ``.beams`` (where SB1 would double a beam, it goes)."""
    out = _Cols((c["x"], c["y"]) for c in E.get("columns") or [] if c.get("floor", 0) == floor)
    lib = E.get("lib") or {}
    out.beams = [(tuple(bm["p0"][:2]), tuple(bm["p1"][:2]), float((lib.get(bm["mark"]) or {}).get("b", 0.2)))
                 for bm in E.get("beams") or [] if int(bm.get("level", -1)) == int(floor)]
    return out


def _on_beam(p0, p1, bw, beams) -> bool:
    """Segment p0→p1 (width ``bw``) lies within a floor beam's width along most of its length —
    the floor beam already carries what it would (owner, 30 Nov: «ไม่ให้คานล้ำกัน»)."""
    L = math.dist(p0, p1)
    if L < 1e-9:
        return False
    for a, b, w in beams:
        Lb = math.dist(a, b)
        if Lb < 1e-9:
            continue
        ux, uy = (b[0] - a[0]) / Lb, (b[1] - a[1]) / Lb
        if abs(((p1[0] - p0[0]) * uy - (p1[1] - p0[1]) * ux) / L) > 0.1:
            continue                                               # not parallel
        off = abs((p0[0] - a[0]) * uy - (p0[1] - a[1]) * ux)
        if off > (w + bw) / 2 - 1e-6:
            continue                                               # beside it, clear
        t0 = (p0[0] - a[0]) * ux + (p0[1] - a[1]) * uy
        t1 = (p1[0] - a[0]) * ux + (p1[1] - a[1]) * uy
        lo, hi = sorted((t0, t1))
        if min(hi, Lb) - max(lo, 0.0) >= 0.5 * L:
            return True
    return False


def stair_beams(stp, s, z, cols=None) -> list:
    """คานรับบันได: one under the first step of the stair (the foot never
    hangs in the air) and one along the outer edge of every landing —
    [{"p0", "p1" (x, y, z of the top), "b", "h", "mark", "name"}]."""
    lay = stair_layout(stp, s)
    bw, bh = STAIR_BEAM
    out = []
    f0 = lay["flights"][0]
    (x, y), (dx, dy), w = f0["p0"], f0["d"], f0["w"]
    nx, ny = dy, -dx
    cx, cy = x + dx * bw / 2, y + dy * bw / 2               # under the first tread, its face at the foot
    p0_, p1_ = (cx - nx * w / 2, cy - ny * w / 2), (cx + nx * w / 2, cy + ny * w / 2)
    if not _on_beam(p0_, p1_, bw, getattr(cols, "beams", []) or []):
        out.append({"p0": (*p0_, z), "p1": (*p1_, z),
                    "b": bw, "h": bh, "mark": "SB1", "name": f"คานรับบันไดขั้นแรก SB1 {_cm(bw)}×{_cm(bh)} ซม."})
    for ld in lay["landings"]:
        pts = ld["pts"]
        # the landing's edge farthest from the first flight's foot: the outer edge
        edges = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
        a, b = max(edges, key=lambda e: ((e[0][0] + e[1][0]) / 2 - x) * dx + ((e[0][1] + e[1][1]) / 2 - y) * dy)
        L_ = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L_, (b[1] - a[1]) / L_
        ix, iy = -uy, ux                                   # inward: toward the foot
        if (x - a[0]) * ix + (y - a[1]) * iy < 0:
            ix, iy = -ix, -iy
        top = z + ld["z"]
        sb = {"p0": (a[0] + ix * bw / 2, a[1] + iy * bw / 2, top),
              "p1": (b[0] + ix * bw / 2, b[1] + iy * bw / 2, top), "b": bw, "h": bh, "mark": "SB2",
              "name": f"คานรับชานพัก SB2 {_cm(bw)}×{_cm(bh)} ซม. · ระดับ {top:+.2f}", "on_cols": False}
        # an end at a column rests on it (no post there); SB2 never runs past
        # the landing — a beam at +1.50 along the wall would cross the way
        # people walk (the owner)
        ends = []
        for (px, py) in (sb["p0"][:2], sb["p1"][:2]):
            ends.append(any(math.hypot(cx - px, cy - py) <= 0.35 for cx, cy in cols or []))
        if ends[0] != ends[1] and cols:
            # one end on a column: the beam runs on along the wall to the
            # next column on the other side and rests there (the owner) —
            # one bay, never past it, no post
            free = sb["p1"] if ends[0] else sb["p0"]
            fixed = sb["p0"] if ends[0] else sb["p1"]
            dx_, dy_ = free[0] - fixed[0], free[1] - fixed[1]
            Lf = math.hypot(dx_, dy_) or 1.0
            ux_, uy_ = dx_ / Lf, dy_ / Lf
            ahead = []
            for cx, cy in cols:
                u = (cx - fixed[0]) * ux_ + (cy - fixed[1]) * uy_
                off = abs((cx - fixed[0]) * uy_ - (cy - fixed[1]) * ux_)
                if u > Lf - 0.05 and off <= 0.35 and u <= 6.0:
                    ahead.append((u, cx, cy))
            if ahead:
                u, cx, cy = min(ahead)
                end = (fixed[0] + ux_ * u, fixed[1] + uy_ * u, free[2])
                if ends[0]:
                    sb["p1"] = end
                else:
                    sb["p0"] = end
                ends = [True, True]
                sb["name"] = sb["name"] + " (ฝากเสาสองด้าน)"
        sb["end_cols"] = tuple(ends)
        sb["on_cols"] = all(ends)
        if sb["on_cols"]:
            # on the frame's axis (through the columns' centres): its faces in
            # line with the frame, nothing sticking out (the owner)
            def snap(pt):
                c_ = min(cols, key=lambda c: math.hypot(c[0] - pt[0], c[1] - pt[1]))
                return c_
            c0_, c1_ = snap(sb["p0"]), snap(sb["p1"])
            if abs(c0_[0] - c1_[0]) < 1e-6 or abs(c0_[1] - c1_[1]) < 1e-6:
                vert_ = abs(c0_[0] - c1_[0]) < 1e-6
                if vert_:
                    sb["p0"] = (c0_[0], sb["p0"][1], top)
                    sb["p1"] = (c0_[0], sb["p1"][1], top)
                else:
                    sb["p0"] = (sb["p0"][0], c0_[1], top)
                    sb["p1"] = (sb["p1"][0], c0_[1], top)
        out.append(sb)
    return out


def stair_posts(stp, s, z, cols=None) -> list:
    """เสารับคานชานพัก: at both ends of every landing beam that no column line
    carries, from the floor up to the beam's soffit."""
    out = []
    for b in [b_ for b_ in stair_beams(stp, s, z, cols) if b_["mark"] != "SB1"]:
        if b.get("on_cols"):
            continue
        for k_end, (px, py, top) in enumerate((b["p0"], b["p1"])):
            if (b.get("end_cols") or (False, False))[k_end]:
                continue                               # this end rests on a column
            ux, uy = b["p1"][0] - b["p0"][0], b["p1"][1] - b["p0"][1]
            L_ = math.hypot(ux, uy) or 1.0
            ux, uy = ux / L_, uy / L_
            k = 1.0 if (px, py) == b["p0"][:2] else -1.0
            qx, qy = px + k * ux * STAIR_POST / 2, py + k * uy * STAIR_POST / 2     # inside the beam's ends
            out.append({"p0": (qx, qy, z), "p1": (qx, qy, top - b["h"]), "b": STAIR_POST,
                        "name": f"เสารับคานชานพัก {_cm(STAIR_POST)}×{_cm(STAIR_POST)} ซม."})
    return out


#: ราวบันได as the standard house plans (กรมโยธาธิการฯ, บ้านครอบครัวไทยเป็นสุข):
#: a hardwood rail 2"×4" painted on black-steel balusters Ø 1" painted —
#: the rail 0.90 m above the nosings (the plans show 0.80; 0.90 as the
#: guard rails of กฎกระทรวง ฉบับที่ 55), one baluster on every tread.
RAIL_H = 0.90
RAIL_INSET = 0.10                     # the balusters 10 cm in from the concrete edge (owner, 30 Nov)
NEWEL = 0.08                          # เสาหัวราว 8 × 8 cm at the rail's ends and bends
NEWEL_CAP = 0.06                      # its top above the rail
RAIL_TEXT = 'ราวบันไดไม้เนื้อแข็ง 2"x4" ทาสี ลูกกรงเหล็กแป๊บดำ ขนาด 1" ทาสี'


def stair_railing(stp, s, bounds=None) -> dict:
    """The railing on the open side of a stair (the well of a U or L stair,
    else the right of the way up): {"rails": [((x, y, z), (x, y, z))] the top
    rail's straight pieces, "posts": [((x, y, z0), (x, y, z1))], "plan":
    [((x, y), (x, y))], "length" (m)}; z from the floor the stair starts on."""
    lay = stair_layout(stp, s)
    fl, R_, g = lay["flights"], lay["R"], lay["g"]
    out = {"rails": [], "posts": [], "plan": [], "length": 0.0}

    def seg(a, b, post_a=None, post_b=None):
        out["rails"].append((a, b))
        out["plan"].append(((a[0], a[1]), (b[0], b[1])))
    prev_end = None
    last = len(fl) - 1
    for i, f in enumerate(fl):
        (x, y), (dx, dy) = f["p0"], f["d"]
        nx, ny = dy, -dx
        if len(fl) > 1:                               # the edge on the well, toward the other flight
            other = fl[1] if i == 0 else fl[i - 1]
            ox, oy = other["p0"][0] - x, other["p0"][1] - y
            sgn = 1.0 if ox * nx + oy * ny >= 0 else -1.0
        else:
            sgn = 1.0
        off = (f["w"] / 2 - RAIL_INSET) * sgn         # 5 cm in from the flight's edge
        edge = f["w"] / 2 * sgn                       # the edge itself (where the opening's rail starts)

        def at(u, z, x=x, y=y, dx=dx, dy=dy, nx=nx, ny=ny, off=off):
            return (x + dx * u + nx * off, y + dy * u + ny * off, z)
        z0, n, L = f["z0"], f["n"], f["L"]
        a = at(0.0, z0 + R_ + RAIL_H)                 # above the first nosing
        if prev_end is not None:                      # round the well at the landing, level
            seg(prev_end, a)
            out["posts"].append(((a[0], a[1], z0), a))
        else:
            out["posts"].append(((a[0], a[1], z0 + R_), a))   # the newel at the foot
        if i < last:
            # on the nosing line up to the landing's edge: there both flights'
            # rails stand one riser above the landing — they meet level
            e = at(L, z0 + (n + 1) * R_ + RAIL_H)
            seg(a, e)
            out["posts"].append(((e[0], e[1], z0 + n * R_), e))
        else:
            # the last flight: down to the floor's 0.90 m over the last tread,
            # level to the opening's corner, where the guard rail goes on
            b = at((n - 1) * g, z0 + n * R_ + RAIL_H)
            e = at(L, z0 + n * R_ + RAIL_H)
            seg(a, b)
            seg(b, e)
            out["posts"].append(((e[0], e[1], z0 + n * R_), e))
            # the joint: across the 5 cm to the opening's corner, where the
            # guard rail round the opening upstairs goes on
            c = (x + dx * L + nx * edge, y + dy * L + ny * edge, e[2])
            seg(e, c)
        for k in range(n):                            # a baluster on every tread
            u = (k + 0.5) * g
            top = z0 + (k + 1.5) * R_ + RAIL_H
            if i == last:
                top = min(top, z0 + n * R_ + RAIL_H)  # under the level piece at the top
            out["posts"].append((at(u, z0 + (k + 1) * R_), at(u, top)))
        prev_end = e
    out["well"] = len(out["rails"])                   # the pieces of the continuous well rail
    _outer_railing(lay, out, bounds)
    out["length"] = sum(math.dist(a, b) for a, b in out["rails"])
    # เสาหัวราว: a newel at every end and every bend of the rail — the rail
    # pieces end into it, the joint is clean (the owner: «เข้ารูปแบบมืออาชีพ»)
    ends = []
    for a, b in out["rails"]:
        for q in (a, b):
            if not any(math.dist(q, e_) < 0.02 for e_ in ends):
                ends.append(q)
    out["newels"] = [((q[0], q[1], q[2] - RAIL_H), (q[0], q[1], q[2] + NEWEL_CAP)) for q in ends]
    return out


def _outer_railing(lay, out, bounds):
    """ราวด้านนอก (the owner, as the standard section): the open side of every
    flight and the open edges of the landing get a rail too — one chain from
    the foot of the first flight round the landing to the top of the last —
    except where the side runs along the outside wall (``bounds`` x0, y0,
    x1, y1 of the floor)."""
    fl, R_, g = lay["flights"], lay["R"], lay["g"]
    inset = RAIL_INSET

    def on_wall(p, q):
        if not bounds:
            return False
        x0, y0, x1, y1 = bounds
        near = lambda v, a: abs(v - a) <= 0.30          # noqa: E731
        return ((near(p[0], x0) and near(q[0], x0)) or (near(p[0], x1) and near(q[0], x1))
                or (near(p[1], y0) and near(q[1], y0)) or (near(p[1], y1) and near(q[1], y1)))

    def piece(a, b):
        out["rails"].append((a, b))
        out["plan"].append(((a[0], a[1]), (b[0], b[1])))
    for i, f in enumerate(fl):
        (x, y), (dx, dy) = f["p0"], f["d"]
        nx, ny = dy, -dx
        if len(fl) > 1:
            other = fl[1] if i == 0 else fl[i - 1]
            sgn = 1.0 if (other["p0"][0] - x) * nx + (other["p0"][1] - y) * ny >= 0 else -1.0
        else:
            sgn = 1.0
        so = -sgn                                     # the side away from the well
        e0 = (x + nx * f["w"] / 2 * so, y + ny * f["w"] / 2 * so)
        e1 = (e0[0] + dx * f["L"], e0[1] + dy * f["L"])
        # both sides of every flight (owner, 30 Nov: «ราวบันไดให้มีทั้งด้านซ้ายและด้านขวา») — along a
        # wall too, the balusters 10 cm in from the concrete edge
        off = (f["w"] / 2 - inset) * so

        def at(u, z, x=x, y=y, dx=dx, dy=dy, nx=nx, ny=ny, off=off):
            return (x + dx * u + nx * off, y + dy * u + ny * off, z)
        z0, n, L = f["z0"], f["n"], f["L"]
        # balanced heights (the owner): where a flight meets a landing its
        # rail is at the landing rail's height, so the two meet square at the
        # corner; at the floor it starts over the first nosing
        a = at(0.0, z0 + (RAIL_H if z0 > 1e-6 else R_ + RAIL_H))
        e = at(L, z0 + n * R_ + RAIL_H)
        piece(a, e)
        out["posts"].append(((a[0], a[1], z0 + R_), a))
        out["posts"].append(((e[0], e[1], z0 + n * R_), e))
        for k in range(n):
            u = (k + 0.5) * g
            top = a[2] + (e[2] - a[2]) * u / L               # up to the rail's line
            out["posts"].append((at(u, z0 + (k + 1) * R_), at(u, top)))
    # the landing's open edges (not the side the flights come onto, not on a wall)
    if fl:
        f0 = fl[0]
        top0 = (f0["p0"][0] + f0["d"][0] * f0["L"], f0["p0"][1] + f0["d"][1] * f0["L"])
    for ld in lay["landings"]:
        pts = ld["pts"]
        cx = sum(p[0] for p in pts) / 4
        cy = sum(p[1] for p in pts) / 4
        edges = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
        inner = min(edges, key=lambda e_: math.dist(((e_[0][0] + e_[1][0]) / 2, (e_[0][1] + e_[1][1]) / 2), top0))
        zt = ld["z"] + RAIL_H
        for p_, q_ in edges:
            if (p_, q_) == inner or on_wall(p_, q_):
                continue
            # 5 cm in from the edge, toward the landing's middle
            mx_, my_ = (p_[0] + q_[0]) / 2, (p_[1] + q_[1]) / 2
            Le = math.dist(p_, q_) or 1.0
            ux, uy = (q_[0] - p_[0]) / Le, (q_[1] - p_[1]) / Le
            ix, iy = -uy, ux
            if (cx - mx_) * ix + (cy - my_) * iy < 0:
                ix, iy = -ix, -iy
            a = (p_[0] + ix * inset, p_[1] + iy * inset, zt)          # on the flights' rail lines:
            b = (q_[0] + ix * inset, q_[1] + iy * inset, zt)          # the corners meet
            piece(a, b)
            m = max(1, int(math.dist(a, b) / g))
            for k in range(m + 1):
                t = k / m
                px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                out["posts"].append(((px, py, ld["z"]), (px, py, zt)))


def stair_hole(stp, s) -> tuple:
    """ช่องบันได: the opening the stair needs in the floor above it —
    its footprint (x0, y0, x1, y1)."""
    r = stair_rect(stp, s)
    xs, ys = [p[0] for p in r], [p[1] for p in r]
    return (min(xs), min(ys), max(xs), max(ys))


def holes_by_floor(E) -> dict:
    """{floor: [(x0, y0, x1, y1)]} — the stair openings in each floor's slab
    (a stair on floor k opens the slab of floor k + 1)."""
    s = E["settings"]
    out: dict = {}
    for e in E["stairs"]:
        k = e["floor"] + 1
        if k < E["n"]:
            out.setdefault(k, []).append(stair_hole(e["st"], s))
    return out


def rect_minus(rect, holes) -> list:
    """A rectangle less the rectangles cut out of it, as rectangles (strips
    across the holes) — the pieces of a slab around its stair opening."""
    pieces = [rect]
    for hx0, hy0, hx1, hy1 in holes:
        nxt = []
        for x0, y0, x1, y1 in pieces:
            if hx1 <= x0 + 1e-9 or hx0 >= x1 - 1e-9 or hy1 <= y0 + 1e-9 or hy0 >= y1 - 1e-9:
                nxt.append((x0, y0, x1, y1))
                continue
            cx0, cy0, cx1, cy1 = max(x0, hx0), max(y0, hy0), min(x1, hx1), min(y1, hy1)
            for p in ((x0, y0, x1, cy0), (x0, cy1, x1, y1), (x0, cy0, cx0, cy1), (cx1, cy0, x1, cy1)):
                if p[2] - p[0] > 1e-6 and p[3] - p[1] > 1e-6:
                    nxt.append(p)
        pieces = nxt
    return pieces


def hole_area(rect, holes) -> float:
    """The area of ``holes`` inside ``rect`` (m²)."""
    x0, y0, x1, y1 = rect
    a = 0.0
    for hx0, hy0, hx1, hy1 in holes:
        a += max(min(x1, hx1) - max(x0, hx0), 0.0) * max(min(y1, hy1) - max(y0, hy0), 0.0)
    return a


def well_railing(stp, s, outline, next_stairs=()) -> list:
    """ราวกันตกรอบช่องบันได on the floor above: the opening's edges, less
    the piece where the stair arrives, the way onto the stair that goes on up
    from that floor (``next_stairs`` — owner, 30 Nov: «ทางขึ้น … คนขึ้นไม่ได้ ติดเหล็ก
    เอาเหล็กกั้นออก») and the edges along the outside walls
    (``outline`` = the building's x0, y0, x1, y1) — [((x, y), (x, y))]."""
    out = _well_railing(stp, s, outline)
    if not next_stairs:
        return out
    boxes = []
    for st2 in next_stairs:
        for f in stair_layout(st2, s)["flights"][:1]:
            (x, y), (dx, dy), w = f["p0"], f["d"], f["w"]
            nx, ny = dy, -dx
            pts = [(x + nx * w / 2 * sg - dx * 0.9, y + ny * w / 2 * sg - dy * 0.9) for sg in (-1, 1)] + \
                  [(x + nx * w / 2 * sg + dx * f["L"], y + ny * w / 2 * sg + dy * f["L"]) for sg in (-1, 1)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            boxes.append((min(xs) - 0.06, min(ys) - 0.06, max(xs) + 0.06, max(ys) + 0.06))
    for bx0, by0, bx1, by1 in boxes:                 # the first flight and 0.90 m in front of its foot
        kept = []
        for a, b in out:
            horiz = abs(a[1] - b[1]) < 1e-9
            if horiz:
                lo, hi = sorted((a[0], b[0]))
                c, clo, chi = a[1], bx0, bx1
                inside = by0 <= c <= by1
            else:
                lo, hi = sorted((a[1], b[1]))
                c, clo, chi = a[0], by0, by1
                inside = bx0 <= c <= bx1
            if not inside or chi <= lo or clo >= hi:
                kept.append((a, b))
                continue
            for u0, u1 in ((lo, max(lo, clo)), (min(hi, chi), hi)):
                if u1 - u0 > 0.05:
                    kept.append(((u0, c), (u1, c)) if horiz else ((c, u0), (c, u1)))
        out = kept
    return out


def next_stairs_of(E, floor) -> list:
    """The stairs that start on ``floor`` (what the opening's guard rail leaves open)."""
    return [e["st"] for e in E.get("stairs") or [] if e["floor"] == floor]


def _well_railing(stp, s, outline) -> list:
    hx0, hy0, hx1, hy1 = stair_hole(stp, s)
    lay = stair_layout(stp, s)
    last = lay["flights"][-1]
    top = (last["p0"][0] + last["d"][0] * last["L"], last["p0"][1] + last["d"][1] * last["L"])
    w = last["w"]
    edges = [((hx0, hy0), (hx1, hy0)), ((hx1, hy0), (hx1, hy1)), ((hx1, hy1), (hx0, hy1)),
             ((hx0, hy1), (hx0, hy0))]
    ox0, oy0, ox1, oy1 = outline
    out = []

    def _gap(e_):
        a_, b_ = e_
        if abs(a_[1] - b_[1]) < 1e-9:
            return abs(top[1] - a_[1]) if min(a_[0], b_[0]) - 0.05 <= top[0] <= max(a_[0], b_[0]) + 0.05 else 9e9
        return abs(top[0] - a_[0]) if min(a_[1], b_[1]) - 0.05 <= top[1] <= max(a_[1], b_[1]) + 0.05 else 9e9
    # the edge the last flight arrives at: the nearest one to its top (the top can stand a tread or
    # a landing in from the opening's edge — the owner, 1 Dec: «ยังปิดทางขึ้นอีกด้าน»)
    arrive = min(edges, key=_gap)
    for a, b in edges:
        horiz = abs(a[1] - b[1]) < 1e-9
        if horiz and (abs(a[1] - oy0) < 0.2 or abs(a[1] - oy1) < 0.2):
            continue                                  # along an outside wall
        if not horiz and (abs(a[0] - ox0) < 0.2 or abs(a[0] - ox1) < 0.2):
            continue
        # the arrival: the stretch of this edge in front of the last flight's top
        on = (a, b) == arrive and _gap((a, b)) < 0.60
        if on:
            c = top[0] if horiz else top[1]
            lo, hi = sorted((a[0], b[0]) if horiz else (a[1], b[1]))
            cuts = [(lo, max(lo, c - w / 2)), (min(hi, c + w / 2), hi)]
            for u0, u1 in cuts:
                if u1 - u0 > 0.05:
                    out.append(((u0, a[1]), (u1, a[1])) if horiz else ((a[0], u0), (a[0], u1)))
            continue
        out.append((a, b))
    return out


def col_boxes(E, floor, grow=0.0) -> list:
    """The plan boxes (x0, y0, x1, y1) of the columns standing on ``floor``, ``grow`` m bigger all round."""
    lib = E.get("lib") or {}
    out = []
    for c in E.get("columns") or []:
        if int(c.get("floor", 0)) != int(floor):
            continue
        sp = lib.get(c.get("mark")) or {}
        b = float(sp.get("b", 0.2) or 0.2)
        h = float(sp.get("h", b) or b)
        out.append((c["x"] - b / 2 - grow, c["y"] - h / 2 - grow, c["x"] + b / 2 + grow, c["y"] + h / 2 + grow))
    return out


def clear_of_boxes(a, b, boxes) -> list:
    """The pieces of segment a → b (2D or 3D points) whose plan lies outside every box (x0, y0, x1, y1): a rail
    stops at the face of a column it would run into (owner 20 Dec «ราวบันไดชนเสา»)."""
    ts = [(0.0, 1.0)]
    for x0, y0, x1, y1 in boxes:
        lo, hi = 0.0, 1.0
        for k, (m0, m1) in enumerate(((x0, x1), (y0, y1))):
            d_ = b[k] - a[k]
            if abs(d_) < 1e-12:
                if not (m0 < a[k] < m1):
                    lo, hi = 1.0, 0.0
                    break
                continue
            t0, t1 = sorted(((m0 - a[k]) / d_, (m1 - a[k]) / d_))
            lo, hi = max(lo, t0), min(hi, t1)
        if hi <= lo:
            continue
        nxt = []
        for u0, u1 in ts:
            for v0, v1 in ((u0, min(u1, lo)), (max(u0, hi), u1)):
                if v1 - v0 > 1e-9:
                    nxt.append((v0, v1))
        ts = nxt
    L = math.dist(a[:2], b[:2])
    out = []
    for u0, u1 in ts:
        if (u1 - u0) * L > 0.05 or L < 1e-9:
            out.append((tuple(a[k] + (b[k] - a[k]) * u0 for k in range(len(a))),
                        tuple(a[k] + (b[k] - a[k]) * u1 for k in range(len(a)))))
    return out


def _in_boxes(p, boxes) -> bool:
    return any(x0 < p[0] < x1 and y0 < p[1] < y1 for x0, y0, x1, y1 in boxes)


def well_railing_members(stp, s, z, outline, next_stairs=(), cols=()) -> list:
    """The guard rail around the stair opening in 3D: the 2"x4" rail at
    0.90 m and a 1" baluster every 0.20 m — stopping at the face of a column (``cols``: plan boxes)."""
    out = []
    segs = [q for a, b in well_railing(stp, s, outline, next_stairs) for q in clear_of_boxes(a, b, cols)]
    for a, b in segs:
        out.append(_member("structure", "stair_rail", "ราวกันตกช่องบันได", "rect", dict(b=50.0, h=100.0),
                           [(a[0], a[1], z + RAIL_H), (b[0], b[1], z + RAIL_H)], ifc="IfcRailing",
                           name='ราวกันตกช่องบันได ไม้เนื้อแข็ง 2"x4"'))
        L = math.dist(a, b)
        n = max(1, int(L / 0.20))
        for i in range(n + 1):
            t = i / n
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if _in_boxes(p, cols):
                continue
            out.append(_member("structure", "stair_rail", "ลูกกรง", "pipe", dict(D=33.4, t=2.3),
                               [(p[0], p[1], z), (p[0], p[1], z + RAIL_H)], ifc="IfcRailing",
                               name='ลูกกรงแป๊บดำ Ø 1"'))
    return [g for g in out if g is not None]


def building_outline(E) -> tuple:
    rooms = [rm for f in E["floors"] for rm in f["rooms"]]
    if not rooms:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(r["x"] for r in rooms), min(r["y"] for r in rooms),
            max(r["x"] + r["w"] for r in rooms), max(r["y"] + r["d"] for r in rooms))


def railing_members(stp, s, z, bounds=None, cols=()) -> list:
    """The railing in 3D: the hardwood rail 50×100 mm and the Ø 1" balusters — none of it inside a column
    (``cols``: plan boxes; the rail stops at the column's face)."""
    r = stair_railing(stp, s, bounds)
    if cols:
        r = dict(r, rails=[q for a, b in r["rails"] for q in clear_of_boxes(a, b, cols)],
                 posts=[pp for pp in r["posts"] if not _in_boxes(pp[0], cols)],
                 newels=[pp for pp in (r.get("newels") or []) if not _in_boxes(pp[0], cols)])
    out = []
    for a, b in r["rails"]:
        out.append(_member("structure", "stair_rail", "ราวบันได", "rect", dict(b=50.0, h=100.0),
                           [(a[0], a[1], a[2] + z), (b[0], b[1], b[2] + z)], ifc="IfcRailing",
                           name='ราวบันไดไม้เนื้อแข็ง 2"x4"'))
    for a, b in r.get("newels") or []:
        out.append(_member("structure", "stair_rail", "เสาหัวราว", "rect", dict(b=_mm(NEWEL), h=_mm(NEWEL)),
                           [(a[0], a[1], a[2] + z), (b[0], b[1], b[2] + z)], ifc="IfcRailing",
                           name="เสาหัวราวไม้เนื้อแข็ง 3\"x3\""))
    for a, b in r["posts"]:
        out.append(_member("structure", "stair_rail", "ลูกกรง", "pipe", dict(D=33.4, t=2.3),
                           [(a[0], a[1], a[2] + z), (b[0], b[1], b[2] + z)], ifc="IfcRailing",
                           name='ลูกกรงแป๊บดำ Ø 1"'))
    return [g for g in out if g is not None]


def stair_member(stp, s, z):
    """The first flight (kept for callers of the old single-flight API)."""
    ms = stair_members(stp, s, z)
    return ms[0] if ms else None


# ---------------------------------------------------------------------------
# Roofs
# ---------------------------------------------------------------------------

def plan_rectangles(rooms):
    """Cover the plan with few rectangles, each as large as the plan allows
    (they overlap where a wing runs into the main block — that is what makes
    the roofs meet in valleys). Returns [(x0, y0, x1, y1)]."""
    xs = sorted({_r(p[0]) for rm in rooms for p in room_corners(rm)})
    ys = sorted({_r(p[1]) for rm in rooms for p in room_corners(rm)})
    nx, ny = len(xs) - 1, len(ys) - 1
    if nx < 1 or ny < 1:
        return []

    def inside(cx, cy):
        return any(rm["x"] - 1e-9 <= cx <= rm["x"] + rm["w"] + 1e-9
                   and rm["y"] - 1e-9 <= cy <= rm["y"] + rm["d"] + 1e-9
                   for rm in rooms)
    full = [[inside((xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2)
             for j in range(ny)] for i in range(nx)]
    area = [[(xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) for j in range(ny)]
            for i in range(nx)]
    covered = [[False] * ny for _ in range(nx)]
    rects = []
    while any(full[i][j] and not covered[i][j]
              for i in range(nx) for j in range(ny)):
        best = None
        for i0 in range(nx):
            for i1 in range(i0, nx):
                for j0 in range(ny):
                    for j1 in range(j0, ny):
                        ok, new, tot = True, 0.0, 0.0
                        for i in range(i0, i1 + 1):
                            for j in range(j0, j1 + 1):
                                if not full[i][j]:
                                    ok = False
                                    break
                                tot += area[i][j]
                                if not covered[i][j]:
                                    new += area[i][j]
                            if not ok:
                                break
                        if ok and new > 1e-9:
                            key = (new, tot)
                            if best is None or key > best[0]:
                                best = (key, (i0, i1, j0, j1))
        if best is None:
            break
        i0, i1, j0, j1 = best[1]
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                covered[i][j] = True
        rects.append((xs[i0], ys[j0], xs[i1 + 1], ys[j1 + 1]))
    return rects


def _dim(label, key="H", default=150.0):
    """A steel section's dimension in metres (H depth, B flange…)."""
    _f, prm = steel_lookup(label)
    for k in (key, "H", "D", "A"):
        if prm.get(k):
            return float(prm[k]) / 1000.0
    return default / 1000.0


#: the longest gable overhang (m) carried by the purlins alone past the wall-line rafter, the barge board closing
#: their ends (owner 29 Dec); a longer one keeps its end rafter
GABLE_BARE_OV = 0.60


def gable_barge_only(s) -> bool:
    """True when an open gable end has its barge board and no rafter at the overhang's edge."""
    return bool(s.get("fascia", True)) and float(s.get("overhang") or 0.0) <= GABLE_BARE_OV + 1e-9


def _rafter_stations(rect, s, cols):
    """(axis, positions): where one rectangle's common rafters stand, in
    world coordinates along ``axis`` ("x" or "y") — the column lines, the
    eave ends, the hip apexes, and between them at no more than the set
    spacing. Shared with the hipped ends of the neighbouring roofs, so
    the rafters of two roofs that make one plane line up."""
    ov = float(s["overhang"])
    x0, y0, x1, y1 = rect[0] - ov, rect[1] - ov, rect[2] + ov, rect[3] + ov
    swap = (y1 - y0) > (x1 - x0)
    if swap:
        x0, y0, x1, y1 = y0, x0, y1, x1
    half = (y1 - y0) / 2
    sp, _p = roof_spacing(s)
    stations = {round(x0, 4), round(x1, 4)}
    for c in cols:
        cx = c[1] if swap else c[0]
        if x0 + 1e-6 < cx < x1 - 1e-6:
            stations.add(round(cx, 4))
    extra = set()
    if x1 - x0 > 2 * half + 0.3:            # the hip apexes (ridge ends)
        extra |= {round(x0 + half, 4), round(x1 - half, 4)}
    if s.get("roof") == "manila":           # the small gables' planes
        fm = min(max(float(s.get("manila_f", 0.5)), 0.2), 0.9)
        extra |= {round(x0 + half * fm, 4), round(x1 - half * fm, 4)}
    # an apex a hand's breadth from a column line would put two rafters
    # side by side (one is enough): the column line's rafter stands for it
    near = min(0.45, sp * 0.45)
    stations |= {e for e in extra if all(abs(e - c) >= near for c in stations)}
    stations = sorted(stations)
    xs = []
    for a_, b_ in zip(stations, stations[1:]):
        n_ = max(int(math.ceil((b_ - a_) / sp - 1e-9)), 1)
        xs += [a_ + (b_ - a_) * k / n_ for k in range(n_)]
    xs.append(stations[-1])
    return ("y" if swap else "x"), xs, stations


def _roof_rect(rect, z0, s, others=(), cols=(), lift=0.0, purlin_step=0.0,
               grid=None, around=None):
    """The frame lines of one rectangular roof (see :func:`roof_lines`).

    A gable end that runs into another roof (``others``: their eave boxes)
    is hipped instead, so it dives under that roof rather than poking a
    gable out through it — the usual way an L or T wing is framed."""
    ov = float(s["overhang"])
    tan = math.tan(math.radians(float(s["pitch"])))
    x0, y0, x1, y1 = rect[0] - ov, rect[1] - ov, rect[2] + ov, rect[3] + ov
    swap = (y1 - y0) > (x1 - x0)            # ridge along the long side
    if swap:
        x0, y0, x1, y1 = y0, x0, y1, x1
    L, W = x1 - x0, y1 - y0
    half = W / 2

    def h(dist):                            # roof height at a distance
        # ``lift`` = the rafter depth: a rafter's underside sits on the
        # ring beam / column heads at the wall line (dist = overhang).
        return z0 + lift + (dist - ov) * tan

    def P3(x, y, z):
        return (y, x, z) if swap else (x, y, z)

    def covered(xx, boxes_=None):
        px, py, _z = P3(xx, y0 + half, 0.0)
        return any(o[0] - 1e-6 <= px <= o[2] + 1e-6 and
                   o[1] - 1e-6 <= py <= o[3] + 1e-6 for o in (others if boxes_ is None else boxes_))

    # มะนิลา on an L / T (owner, 3 Dec «ตัดส่วนที่เกินออก»): an end that lies inside ANY other wing's roof —
    # earlier or later — gets no small gable (it would stand up through that wing's slope); it is hipped
    # right up to the ridge like the rest of the corner
    around_ = list(others) + list(around or ())

    out = {"ridge": [], "hip": [], "rafter": [], "purlin": [], "post": [],
           "skin": [], "eave": [], "barge": [], "tie": [], "rbeam": [],
           "strut": [], "brace": []}
    zr = h(half)
    yc = y0 + half
    manila = s["roof"] == "manila"
    if s["roof"] in ("hip", "manila"):
        h0 = h1 = True
    else:
        h0, h1 = covered(x0), covered(x1)
    # how far each hipped end climbs: the whole half width on a hip; on a
    # มะนิลา (hip-and-gable) only part of it, a small gable above
    fm = min(max(float(s.get("manila_f", 0.5)), 0.2), 0.9)
    dd0 = (half * fm if manila and not covered(x0, around_) else half) if h0 else 0.0
    dd1 = (half * fm if manila and not covered(x1, around_) else half) if h1 else 0.0
    rx0 = x0 + dd0
    rx1 = x1 - dd1
    if rx1 < rx0:
        rx0 = rx1 = (x0 + x1) / 2
    if rx1 - rx0 > 1e-6:
        out["ridge"].append([P3(rx0, yc, zr), P3(rx1, yc, zr)])
    for hipped, cx, ex, dd, sg in ((h0, x0, rx0, dd0, 1), (h1, x1, rx1, dd1, -1)):
        if hipped:
            for cy, sy in ((y0, 1), (y1, -1)):
                if dd >= half - 1e-9:
                    out["hip"].append([P3(cx, cy, h(0)), P3(ex, yc, zr)])
                else:
                    out["hip"].append([P3(cx, cy, h(0)), P3(cx + sg * dd, cy + sy * dd, h(dd))])
            if dd < half - 1e-9:
                # the small gable: its rakes (ปั้นลม) and the beam at its foot
                gx = cx + sg * dd
                out["barge"].append([P3(gx, y0 + dd, h(dd)), P3(gx, yc, zr)])
                out["barge"].append([P3(gx, y1 - dd, h(dd)), P3(gx, yc, zr)])
                out["rafter"].append([P3(gx, y0 + dd, h(dd)), P3(gx, y1 - dd, h(dd))])
                out.setdefault("gable", []).append(
                    [P3(gx, y0 + dd, h(dd)), P3(gx, y1 - dd, h(dd)), P3(gx, yc, zr)])
    sp, psp_slope = roof_spacing(s)
    big = 1e9
    # Rafters (จันทัน) on every column line (จันทันเอก on the column heads),
    # at the hip apexes, and between them at no more than the set spacing
    # (จันทันพราง).
    _axis, xs, stations = _rafter_stations(rect, s, cols)
    foot_x = [x0 + dd0] if (h0 and dd0 < half - 1e-9) else []
    foot_x += [x1 - dd1] if (h1 and dd1 < half - 1e-9) else []
    bw_r = _profile_width(s["rafter"])
    # ปั้นลมแทนจันทันริมจั่ว (owner 29 Dec «จันทันที่วงไว้ไม่ถูกต้อง ต้องเป็นเชิงชาย และขยับให้เข้ากับแป»): on an
    # open gable end the last rafter out at the overhang's edge goes — the purlins run on past the wall-line
    # rafter (a cantilever ≤ GABLE_BARE_OV) and the barge board (ปั้นลม) closes their ends, meeting the eave
    # fascia at both corners
    bare = [e for e, hp in ((x0, h0), (x1, h1)) if not hp and gable_barge_only(s)]
    for x in xs:
        if any(abs(x - fx) < bw_r for fx in foot_x):
            continue                       # the small gable's foot beam is on this line
        if any(abs(x - e) < 1e-4 for e in bare):
            continue
        reach = min(half, (x - x0) if h0 and x - x0 < dd0 - 1e-6 else big,
                    (x1 - x) if h1 and x1 - x < dd1 - 1e-6 else big)
        if reach <= 0.05:
            continue
        out["rafter"].append([P3(x, y0, h(0)), P3(x, y0 + reach, h(reach))])
        out["rafter"].append([P3(x, y1, h(0)), P3(x, y1 - reach, h(reach))])
    cnt = max(int(math.ceil(W / sp - 1e-9)), 1)
    jacks = [y0 + W * i / cnt for i in range(cnt + 1)]
    # A hipped end in the same plane as a neighbour's long slope (an L or
    # U plan: the wing's end and the main roof's side make one face): its
    # jack rafters stand where the neighbour's rafters do, so each runs on
    # as one rafter from the eave to the hip — not two staggered sets.
    near = []
    for p in sorted((grid or {}).get("x" if swap else "y", ())):
        if y0 + 0.05 < p < y1 - 0.05 and (not near or p - near[-1] > 0.1):
            near.append(p)
    if near:
        cand = [y0] + near + [y1]
        if all(b_ - a_ <= sp * 1.05 + 1e-6 for a_, b_ in zip(cand, cand[1:])):
            jacks = cand
    for hipped, ex, sgn, dd in ((h0, x0, 1, dd0), (h1, x1, -1, dd1)):
        if not hipped:                       # jack rafters on a hipped end
            continue
        stop = _profile_width(s["rafter"]) / 2 if dd < half - 1e-9 else 0.0   # on the foot beam's face
        for y in jacks:
            reach = min(dd - stop, y - y0, y1 - y)
            if reach <= 0.05:
                continue
            out["rafter"].append([P3(ex, y, h(0)),
                                  P3(ex + sgn * reach, y, h(reach))])
    psp = psp_slope * math.cos(math.radians(float(s["pitch"])))
    # Purlins (แป) as straight pieces, one per slope: on a hipped end they
    # stop on the hip line, where the member is cut along the hip (see
    # :func:`roof_members`) — not swept round the corner as one ring.
    d = 0.05

    def purlin(p, q):
        if math.dist(p, q) > 0.05:
            out["purlin"].append({"closed": False, "path": [p, q]})
    # Purlins evenly spaced from the first (5 cm in from the fascia) to the
    # top one (4 cm under the ridge — CPAC: แปตัวบนห่างสันไม่เกิน 4 ซม.):
    # the set spacing is the most allowed, a span that does not divide is
    # shared out a little closer (0.32 → 0.31 …). ``step`` comes from the
    # widest roof part so the purlins of slopes that are one plane line up.
    # 4 cm under the ridge, never into the ridge member (its half width + the purlin's)
    top = half - max(0.04, (_profile_width(s["ridge"]) + _profile_width(s["purlin"])) / 2 + 0.005)
    step = purlin_step if purlin_step else psp
    if not purlin_step:
        n_ = max(int(math.ceil((top - d) / psp - 1e-9)), 1)
        step = (top - d) / n_
    ds = []
    while d < top - 0.02:
        ds.append(d)
        d += step
    if ds and top - ds[-1] > 0.02:
        ds.append(top)
    for d in ds:
        a0 = x0 + min(d, dd0) if h0 else x0
        a1 = x1 - min(d, dd1) if h1 else x1
        if a1 - a0 > 1e-6:
            for yy in (y0 + d, y1 - d):
                purlin(P3(a0, yy, h(d)), P3(a1, yy, h(d)))
            if h0 and d < dd0 - 0.02:
                purlin(P3(a0, y0 + d, h(d)), P3(a0, y1 - d, h(d)))
            if h1 and d < dd1 - 0.02:
                purlin(P3(a1, y0 + d, h(d)), P3(a1, y1 - d, h(d)))
    if zr - z0 > 0.1:
        # King posts (ดั้ง) at the ridge ends and on every column line under
        # the ridge. Each column line carries a tie (ขื่อ) from wall to wall;
        # along the ridge a beam (คานรับดั้ง) sits ON the ties from the first
        # post to the last, and the posts stand on it — tie and beam never
        # cut through each other, and the posts are held both ways.
        db = _dim(s.get("tiebeam", s["ridge"]))
        dr = _dim(s["ridge"])
        # The trusses stand on the walls: at a GABLE end the ridge runs out
        # over the overhang, but its last truss is the one on the gable
        # wall (as in the DPT standard sections) — a king post, tie and
        # struts out at the barge board stood in the air, outside the
        # building, and made the gable look lopsided. A hipped end keeps
        # its post at the hip apex.
        e0 = rx0 if h0 else x0 + ov
        e1 = rx1 if h1 else x1 - ov
        # มะนิลา: the small gable's foot beam lies on the apex line — the
        # truss there stands just inside it, clear of it (under the ridge still)
        sh_ = _profile_width(s["rafter"]) / 2 + _dim(s.get("post", s["ridge"]), "B") / 2 + 0.005
        if h0 and dd0 < half - 1e-9:
            e0 += sh_
        if h1 and dd1 < half - 1e-9:
            e1 -= sh_
        if e1 < e0:
            e0 = e1 = (rx0 + rx1) / 2
        px = {round(e0, 4), round(e1, 4)}
        for st in stations:
            if e0 + 0.3 < st < e1 - 0.3:
                px.add(st)
        beam = e1 - e0 > 0.3
        # A concrete beam under the ridge line (a column line along the
        # middle of the plan): the คานรับดั้ง lies ON it, level with the
        # ties, and runs wall to wall; the ties butt on its sides. With no
        # beam there it sits on the ties, from the first post to the last.
        on_beam = beam and sum(1 for c in cols
                               if abs((c[0] if swap else c[1]) - yc) < 1e-4 and
                               x0 + ov - 1e-4 <= (c[1] if swap else c[0]) <= x1 - ov + 1e-4) >= 2
        # ดั้งยืนบนขื่อ (owner, 27 Nov — the standard gable truss: the post stands in the middle of the
        # tie, the tie spans wall plate to wall plate): no flat beam between the tie and the post
        zb = z0
        wb = _dim(s.get("tiebeam", s["ridge"]), "B") / 2
        # struts (ตุ๊กตา) from the tie up to the rafters half way to the ridge
        # and braces (ค้ำยัน) from the foot of the post to each strut — the
        # king-post truss of the standard steel roof. All in the plane of
        # the truss and butted, never through each other: the strut stands
        # on the tie's top and its head is cut to the rafter's underside;
        # a brace runs from the post's face to the strut's face, clear of
        # the beam under the posts and of the rafter over the strut.
        dra = _dim(s["rafter"])
        cosp = math.cos(math.radians(float(s["pitch"])))
        hp = _dim(s.get("post", s["ridge"]))
        hs = _dim(s.get("strut", s["post"]))
        hb = hs
        # the wall plate's half width: a tie ends on its face, not in it
        pw = _dim(s["wallplate"], "B") / 2 if s.get("wall_plate") else 0.0
        inner = half - ov                       # wall line to the ridge line
        for xx in sorted(px):
            out["post"].append([P3(xx, yc, zb), P3(xx, yc, max(zr - dr, zb + 0.1))])
            gable_end = s.get("wall_plate") and ((not h0 and abs(xx - e0) < 1e-4) or
                                                 (not h1 and abs(xx - e1) < 1e-4))
            if gable_end:
                # on the gable wall the wall plate is the tie: the post and
                # struts stand on it (a second tie would lie in the plate)
                out["tie"].append([])
            # ขื่อเต็มช่วง (owner, 2 Dec «ขื่อยังมีช่องว่าง ยืดเหล็กให้เต็ม»): the tie runs over the wall plates to
            # their outer faces — seated across them, welded, the heel closed under the rafters
            elif on_beam:
                out["tie"].append([[P3(xx, y0 + ov - pw, z0), P3(xx, yc - wb, z0)],
                                   [P3(xx, yc + wb, z0), P3(xx, y1 - ov + pw, z0)]])
            else:
                out["tie"].append([[P3(xx, y0 + ov - pw, z0), P3(xx, y1 - ov + pw, z0)]])
            st, br = [], []
            ttype = s.get("truss", "kingpost")
            if s.get("struts", True) and inner > 1.2 and ttype == "kingpost":
                for side in (1, -1):
                    q = yc - side * inner / 2          # half way wall → ridge
                    dist = abs(q - (y0 if side == 1 else y1))
                    zt = h(dist - hs / 2) - dra / cosp     # rafter underside
                    if zt - z0 < 0.35:
                        continue
                    st.append([P3(xx, q, z0), P3(xx, q, zt)])
                    ya = yc - side * hp / 2              # the post's face
                    yb = q + side * hs / 2               # the strut's face
                    run = abs(yb - ya)
                    za, zz = zb + 0.03, zt - 0.10
                    for _k in range(2):                  # clear by the depth
                        ang = math.atan2(max(zz - za, 1e-3), run)
                        lift_ = hb / 2 / max(math.cos(ang), 0.2)
                        za, zz = zb + 0.03 + lift_, zt - 0.10 - lift_
                    if zz - za > 0.05 and run > 0.3:
                        br.append([P3(xx, ya, za), P3(xx, yb, zz)])
            elif s.get("struts", True) and inner > 1.2:
                # the standard truss webs (Howe · Pratt · Fink), panel points
                # as fractions of the half span wall → ridge: verticals
                # (ตุ๊กตา) and diagonals (ค้ำยัน) butting on their faces
                panels = 4 if inner > 2.4 else 2
                pts = [i / panels for i in range(1, panels)]
                if ttype == "howe":
                    verts = pts
                    diags = [(a, b) for a, b in zip(pts, pts[1:] + [1.0])]
                elif ttype == "pratt":
                    verts = pts
                    diags = [(b, a) for a, b in zip(pts, pts[1:] + [1.0])]
                else:                                   # fink (W)
                    verts = []
                    diags = [(2 / 3, 0.5), (2 / 3, 1.0)]
                for side in (1, -1):
                    wall = (y0 + ov) if side == 1 else (y1 - ov)

                    def Y(t):
                        return wall + side * t * inner

                    def under(y, half=0.0):
                        d_ = abs(y - (y0 if side == 1 else y1)) - half
                        return h(d_) - dra / cosp
                    for t in verts:
                        q = Y(t)
                        zt = under(q, hs / 2)
                        if zt - z0 > 0.35:
                            st.append([P3(xx, q, z0), P3(xx, q, zt)])
                    for tb, tt in diags:
                        # bottom end (on the tie / at a vertical / at the
                        # post's foot), top end (under the rafter / at a
                        # vertical / at the post's face)
                        toward = 1 if tt > tb else -1
                        if tb >= 1.0:
                            ya, base = yc - side * hp / 2, zb
                        elif tb in verts:
                            ya, base = Y(tb) + side * toward * hs / 2, z0
                        else:
                            ya, base = Y(tb) + side * toward * hb / 2, z0
                        if tt >= 1.0:
                            yb_ = yc - side * hp / 2
                        elif tt in verts:
                            yb_ = Y(tt) - side * toward * hs / 2
                        else:
                            yb_ = Y(tt)
                        top = under(yb_, hb / 2) if tt < 1.0 else zr - dr - 0.02
                        run = abs(yb_ - ya)
                        # under a vertical's / the post's head: clear of the
                        # rafter; free under the rafter: up against it
                        gap = 0.10 if (tt >= 1.0 or tt in verts) else 0.015
                        za, zz = base + 0.03, top - gap
                        for _k in range(2):
                            ang = math.atan2(max(zz - za, 1e-3), max(run, 1e-3))
                            lift_ = hb / 2 / max(math.cos(ang), 0.2)
                            za, zz = base + 0.03 + lift_, top - gap - lift_
                        if zz - za > 0.05 and run > 0.2:
                            br.append([P3(xx, ya, za), P3(xx, yb_, zz)])
            out["strut"].append(st)
            out["brace"].append(br)
        if on_beam:
            out["rbeam"].append([P3(x0 + ov + pw, yc, zb), P3(x1 - ov - pw, yc, zb)])
            out["rbeam_on_beam"] = True
    e = [P3(x0, y0, h(0)), P3(x1, y0, h(0)), P3(x1, y1, h(0)),
         P3(x0, y1, h(0))]
    # Eave lines (เชิงชาย) and, on a gable end, the rakes (ปั้นลม).
    out["eave"] = [[e[0], e[1]], [e[3], e[2]]]
    for hipped, xx, pair in ((h0, x0, (e[0], e[3])), (h1, x1, (e[1], e[2]))):
        if hipped:
            out["eave"].append(list(pair))
        else:
            out["barge"].append([P3(xx, y0, h(0)), P3(xx, yc, zr)])
            out["barge"].append([P3(xx, y1, h(0)), P3(xx, yc, zr)])
    r0, r1 = P3(rx0, yc, zr), P3(rx1, yc, zr)

    def poly(*pts):
        outp = []
        for p in pts:
            if not outp or math.dist(outp[-1], p) > 1e-9:
                outp.append(p)
        if len(outp) > 1 and math.dist(outp[0], outp[-1]) < 1e-9:
            outp.pop()
        return outp
    # where each hip meets the small gable of a มะนิลา (on a hip: the apex)
    a0 = P3(x0 + dd0, y0 + dd0, h(dd0)) if h0 and dd0 < half - 1e-9 else r0
    b0 = P3(x0 + dd0, y1 - dd0, h(dd0)) if h0 and dd0 < half - 1e-9 else r0
    a1 = P3(x1 - dd1, y0 + dd1, h(dd1)) if h1 and dd1 < half - 1e-9 else r1
    b1 = P3(x1 - dd1, y1 - dd1, h(dd1)) if h1 and dd1 < half - 1e-9 else r1
    out["skin"] = [poly(e[0], e[1], a1, r1, r0, a0), poly(e[2], e[3], b0, r0, r1, b1)]
    if h1:
        out["skin"].append(poly(e[1], e[2], b1, a1))
    if h0:
        out["skin"].append(poly(e[3], e[0], a0, b0))
    return out


#: เพิงหมาแหงน: where the rain runs off (owner, 27 Nov: «น้ำฝนจะต้องไหลออกไปด้านหลังอาคาร
#: ด้านข้างซ้าย ด้านข้างขวา») — the side of the low eave; front = the plan's −y side
SHED_DRAIN = {"back": "ด้านหลังอาคาร", "left": "ด้านข้างซ้าย", "right": "ด้านข้างขวา",
              "front": "ด้านหน้าอาคาร"}


def _shed_frame(drain):
    """(swap, flip) that bring a plan point into the shed's own frame: x along the eave, y up
    the slope from the low eave."""
    drain = drain if drain in SHED_DRAIN else "back"
    swap = drain in ("left", "right")              # the slope runs along x
    flip = drain in ("back", "right")              # the low eave on the max side
    return swap, flip


def _split_level(rects, s, rooms) -> tuple:
    """มินิมอล ชุดที่ 2: the plan cut along the room wall nearest its middle, square to the slope, the
    half away from the low eave raised ``shed_step`` (≤ 1.00 m): ``(rects, dz per rect, (axis, cut))``. The same
    plane, two levels: the step between them is closed by the wall (gable_infill — an inside wall where
    two roofs meet at a step). No wall far enough from both ends (1.50 m): one level."""
    swap, flip = _shed_frame(s.get("shed_drain", "back"))
    ax = 0 if swap else 1
    lo = min(r[ax] for r in rects)
    hi = max(r[ax + 2] for r in rects)
    key, size = ("x", "w") if ax == 0 else ("y", "d")
    edges = sorted({round(float(rm[key]), 4) for rm in rooms} |
                   {round(float(rm[key]) + float(rm[size]), 4) for rm in rooms})
    cands = [e for e in edges if lo + 1.5 <= e <= hi - 1.5]
    if not cands:
        return list(rects), [0.0] * len(rects), None
    mid = (lo + hi) / 2
    cut = min(cands, key=lambda e: abs(e - mid))
    dz = min(float(s.get("shed_step") or 0.80), MINI_STEP_MAX)
    out, dzs = [], []
    for r in rects:
        pieces = [tuple(r)]
        if r[ax] < cut - 1e-6 < r[ax + 2]:
            a = list(r)
            b = list(r)
            a[ax + 2] = cut
            b[ax] = cut
            pieces = [tuple(a), tuple(b)]
        for p_ in pieces:
            far = p_[ax] >= cut - 1e-6                  # beyond the cut, in world terms
            high = far != flip                          # the low eave is at the small side unless flipped
            out.append(p_)
            dzs.append(dz if high else 0.0)
    return out, dzs, (ax, cut)


def _split_plates(plates, cut):
    """มินิมอล ชุด 2 (owner, 8 Dec «หลังคาแยกกัน … ทุกอย่างต้องแยกกันเป็นอิสระ»): each level its own อะเส —
    the plates on the wall tops cut at the step, a piece under each roof (the posts carry each roof's
    rafters up from its own plates)."""
    ax, c = cut
    out = []
    for path in plates:
        a, b = path[0], path[-1]
        if (a[ax] - c) * (b[ax] - c) < -1e-9:
            m = tuple(c if k == ax else a[k] + (b[k] - a[k]) * (c - a[ax]) / (b[ax] - a[ax]) for k in range(3))
            out += [[a, m], [m, b]]
        else:
            out.append([a, b])
    return out


def band_paint(s) -> dict:
    """The wood-look band under the minimal roof: oak, or the colour of the ready-made set (D23 ฟ้า)."""
    from core import wanic_minimal as MN
    if (s or {}).get("house_set") in MN.KITS or (s or {}).get("facade_kit") in ("GW", "MW", "SW"):
        nm, col = MN.kit_of(s)["band"]
        return {"color": col, "mat": f"ไม้ฝาสำเร็จรูป{nm}"}
    return {"color": MINI_OAK, "mat": "ไม้ฝาสำเร็จรูปลายไม้"}


def ensure_carport(data) -> bool:
    """มินิมอล ชุดที่ 3: a car port beside the ground floor (on its right, flush with its front) when the
    plan has none; True when one was added. Under the same lean-to as the house, open on three sides."""
    s = settings_of(data)
    if int(s.get("minimal") or 0) != 3:
        return False
    floors = data.get("floors") or []
    if not floors:
        return False
    rooms = floors[0].setdefault("rooms", [])
    if any(str(r.get("name", "")).startswith(("ที่จอดรถ", "โรงจอดรถ")) for r in rooms) or not rooms:
        return False
    name, w, d = CARPORT
    x1 = max(float(r["x"]) + float(r["w"]) for r in rooms)
    y0 = min(float(r["y"]) for r in rooms)
    rooms.append({"name": name, "x": x1, "y": y0, "w": w, "d": d})
    return True


def _shed_low(rects, s) -> float:
    """The low eave line of the whole roof in the shed's frame (one plane for every part)."""
    swap, flip = _shed_frame(s.get("shed_drain", "back"))
    ov = float(s["overhang"])
    vals = []
    for r in rects:
        lo, hi = (r[0], r[2]) if swap else (r[1], r[3])
        vals.append(-hi if flip else lo)
    return min(vals) - ov


def shed_inner_lines(r, cols, swap, flip) -> list:
    """The inner beam lines of a lean-to part in its own frame (``r`` already swapped / flipped): the local y
    of every row of two or more columns across the slope strictly inside the walls."""
    rows = {}
    for c in cols:
        x_ = c[1] if swap else c[0]
        y_ = c[0] if swap else c[1]
        y_ = -y_ if flip else y_
        if r[0] - 1e-4 <= x_ <= r[2] + 1e-4 and r[1] + 0.3 < y_ < r[3] - 0.3:
            rows.setdefault(round(y_, 3), set()).add(round(x_, 3))
    return sorted(y for y, xs_ in rows.items() if len(xs_) >= 2)


LEANTO_RISE = 1.50                 # a lower part built as a lean-to off a taller wall only when it rises no more than this
SHED_BUTT = -0.10                  # a lean-to's side against a taller storey: its edge 10 cm short of the wall line
#                                    (outside the wall's face, under a flashing — never into the wall)


def _shed_butts(rect, taller, ov) -> tuple:
    """The overhang of each side of a low roof part (world x0, y0, x1, y1): ``ov``, but where a taller storey's
    wall stands within the overhang off that side (``taller``: the rooms standing above this roof's level), the
    eave stops ``SHED_BUTT`` short of that wall — owner 21 Dec «หลังคาต้องไม่ซ้อนกันกับ ผนัง»: the low roof
    never goes on into the wall over it (against the wall: 10 cm short of its line; a gap of g: g − 10 cm)."""
    x0, y0, x1, y1 = rect
    out = []
    for k in range(4):
        gap = None
        for rm in taller:
            rx0, ry0 = float(rm["x"]), float(rm["y"])
            rx1, ry1 = rx0 + float(rm["w"]), ry0 + float(rm["d"])
            if k in (0, 2):
                span = min(y1, ry1) - max(y0, ry0)
                g = (x0 - rx1) if k == 0 else (rx0 - x1)
            else:
                span = min(x1, rx1) - max(x0, rx0)
                g = (y0 - ry1) if k == 1 else (ry0 - y1)
            if span > 0.20 and -0.05 <= g < ov - SHED_BUTT:
                gap = max(g, 0.0) if gap is None else min(gap, max(g, 0.0))
        out.append(ov if gap is None else min(ov, gap + SHED_BUTT))
    return tuple(out)


def _shed_rafter_lines(rects, s, cols, taller=None, ov=None):
    """The rafter lines (along the shed's across-slope axis) shared by every part of a one-slope roof: on the
    column lines of all its parts and between them at no more than the set spacing, from the outermost eave
    to the outermost eave."""
    ov = float(s["overhang"]) if ov is None else ov
    swap, _flip = _shed_frame(s.get("shed_drain", "back"))
    sp, _p = roof_spacing(s)
    lo, hi = [], []
    for rect in rects:
        o_ = list(_shed_butts(rect, taller, ov)) if taller else [ov] * 4
        if swap:
            lo.append(rect[1] - o_[1]); hi.append(rect[3] + o_[3])
        else:
            lo.append(rect[0] - o_[0]); hi.append(rect[2] + o_[2])
    a0, a1 = min(lo) + 0.05, max(hi) - 0.05
    lines_ = set()
    for c in cols:
        v = c[1] if swap else c[0]
        if any((r_[1] if swap else r_[0]) - 1e-4 <= v <= (r_[3] if swap else r_[2]) + 1e-4 for r_ in rects):
            lines_.add(round(v, 4))
    # a part's own side eave over an L's open corner (owner 27 Dec «ยื่นออกมารับ เฉพาะจุดที่วงกลม เพื่อให้สมดุลกัน
    # ไม่ใช่ยื่นออกมาจนสุดมุม»): a rafter line there too — the house's rafter reaches out under that barge and
    # carries it, the corner itself stays open
    edges = {round(v + d_, 4) for v, d_ in [(x_, 0.05) for x_ in lo] + [(x_, -0.05) for x_ in hi]
             if a0 + 0.3 < v + d_ < a1 - 0.3}
    marks = []
    for m_ in sorted({round(a0, 4), round(a1, 4)} | lines_ | edges):
        if marks and m_ - marks[-1] <= 0.15:
            if m_ in lines_ or m_ == round(a1, 4):
                marks[-1] = m_                        # a column line / the outer eave wins
            elif marks[-1] not in lines_ and marks[-1] != round(a0, 4):
                marks[-1] = round((marks[-1] + m_) / 2, 4)   # two barges face to face: one rafter between
            continue
        marks.append(m_)
    xs = []
    for a, b in zip(marks, marks[1:]):
        k = max(int(math.ceil((b - a) / sp - 1e-9)), 1)
        xs += [a + (b - a) * t / k for t in range(k)]
    xs.append(marks[-1])
    return xs


def _roof_shed(rect, z0, s, cols=(), lift=0.0, purlin_step=0.0, low=None, sides=None, xs_g=None):
    """A เพิงหมาแหงน (shed / lean-to): one slope, the low eave on the side the rain is to run off
    (``s["shed_drain"]``: back · left · right · front), high on the opposite wall; every part of
    an L / T plan in ONE plane from the roof's one low eave line (``low``), so no water runs
    onto another part. Rafters eave to eave, purlins across the slope, a tie and a post on the
    high wall at every column line, a strut half way."""
    ov = float(s["overhang"])
    tan = math.tan(math.radians(float(s["pitch"])))
    swap, flip = _shed_frame(s.get("shed_drain", "back"))
    r = (rect[1], rect[0], rect[3], rect[2]) if swap else tuple(rect)
    if flip:
        r = (r[0], -r[3], r[2], -r[1])
    o_ = list(sides) if sides else [ov] * 4                   # world x0, y0, x1, y1 → this frame
    if swap:
        o_ = [o_[1], o_[0], o_[3], o_[2]]
    if flip:
        o_ = [o_[0], o_[3], o_[2], o_[1]]
    x0, y0, x1, y1 = r[0] - o_[0], r[1] - o_[1], r[2] + o_[2], r[3] + o_[3]
    YL = (r[1] - ov) if low is None else low

    def hy(y):                                      # height of the plane at local y
        return z0 + lift + (y - YL - ov) * tan

    def P3(x, y, z):
        y = -y if flip else y
        return (y, x, z) if swap else (x, y, z)
    out = {"ridge": [], "hip": [], "rafter": [], "purlin": [], "post": [],
           "skin": [], "eave": [], "barge": [], "tie": [], "rbeam": [],
           "strut": [], "brace": []}
    # rafters along the slope: at the column lines and between them at no more than the spacing
    sp, psp_slope = roof_spacing(s)
    lines_ = sorted({round((c[1] if swap else c[0]), 4) for c in cols
                     if (r[0] - 1e-4 <= (c[1] if swap else c[0]) <= r[2] + 1e-4)})
    stations = [v for v in lines_]
    marks = sorted({x0 + 0.05, x1 - 0.05} | set(lines_))
    xs = []
    for a, b in zip(marks, marks[1:]):
        k = max(int(math.ceil((b - a) / sp - 1e-9)), 1)
        xs += [a + (b - a) * t / k for t in range(k)]
    xs.append(marks[-1])
    if xs_g:
        # one set of rafter lines for every part of the roof (owner 27 Dec «จันทันที่ซ้อน ให้ใช้จันทันหลัก 1 ตัว
        # และนับระยะออกไป … ให้ยืดจันทันที่อยู่บ้านออกมา»): a part takes the whole roof's lines over its width, so
        # its rafters run on in line with the house's (merged into one rafter) — no second rafter a few cm off
        # and no short piece standing alone; its own end rafter only where no line is near its edge
        near = min(0.45, sp * 0.45)
        xs = [x for x in xs_g if x0 - 1e-6 <= x <= x1 + 1e-6]
        for e in (x0 + 0.05, x1 - 0.05):
            if all(abs(e - x) >= near for x in xs):
                xs.append(e)
        xs.sort()
    for x in xs:
        out["rafter"].append([P3(x, y0, hy(y0)), P3(x, y1, hy(y1))])
    psp = psp_slope * math.cos(math.radians(float(s["pitch"])))
    step = purlin_step or psp
    W = y1 - y0
    n_ = max(int(math.ceil((W - 0.10) / step - 1e-9)), 1)
    for i in range(n_ + 1):
        y = y0 + 0.05 + (W - 0.10) * i / n_
        out["purlin"].append({"closed": False, "path": [P3(x0, y, hy(y)), P3(x1, y, hy(y))]})
    e = [P3(x0, y0, hy(y0)), P3(x1, y0, hy(y0)), P3(x1, y1, hy(y1)), P3(x0, y1, hy(y1))]
    out["eave"] = [[e[0], e[1]], [e[3], e[2]]]
    out["barge"] = [[e[0], e[3]], [e[1], e[2]]]
    out["skin"] = [[e[0], e[1], e[2], e[3]] if not (swap ^ flip) else [e[0], e[3], e[2], e[1]]]
    dra = _dim(s["rafter"])
    cosp = math.cos(math.radians(float(s["pitch"])))
    pw = _dim(s["wallplate"], "B") / 2 if s.get("wall_plate") else 0.0
    hs = _dim(s.get("strut", s["post"]))
    z_w = z0 + lift                                  # the wall top (tie level) — every part alike
    # ตุ๊กตาบนคานภายใน (owner 10 Dec «เพิ่มจันทัน ตุ๊กตาและขื่อชุดมินิมอลให้ผ่าน»): a lean-to's rafters run far;
    # every inner beam line across the slope (a row of columns) holds each rafter on a strut standing on
    # the ring beam — the rafter spans beam line to beam line (wanic_calc.shed_info designs it so)
    inner = shed_inner_lines(r, cols, swap, flip)
    rx_in = [v for v in xs if r[0] - 1e-6 <= v <= r[2] + 1e-6]
    for yl in inner:
        segs = []
        for x in rx_in:
            zt_ = hy(yl - hs / 2) - dra / cosp
            if zt_ - z0 > 0.05:
                segs.append([P3(x, yl, z0), P3(x, yl, zt_)])
        out["strut"].append(segs)
    for st in stations:
        yh = r[3]                                      # the high wall
        zt = hy(yh - _dim(s["post"]) / 2) - dra / cosp
        if zt - z0 < 0.2:
            continue
        out["tie"].append([[P3(st, r[1] + pw, z0), P3(st, yh - pw, z0)]])
        out["post"].append([P3(st, yh - pw - _dim(s["post"]) / 2, z0),
                            P3(st, yh - pw - _dim(s["post"]) / 2, zt)])
        q = (r[1] + r[3]) / 2
        zq = hy(q - hs / 2) - dra / cosp
        # the half-way strut on the tie only where no inner beam line holds the rafters already
        out["strut"].append([[P3(st, q, z0), P3(st, q, zq)]] if (zq - z0 > 0.3 and not inner) else [])
        out["brace"].append([])
    del z_w
    return out


def _front_gable_rect(rect, s, others=()):
    """จั่วซ้อน: the front gable's plan — over the middle 60 % of a gable end that no other wing covers
    (an L / T: never at an end lying in another wing's roof, owner 3 Dec), reaching FRONT_OUT past the wall,
    and on inside far enough to tuck under the main roof (and to keep its ridge running the main ridge's
    way). ``None`` when there is no free end."""
    info = _front_gable(rect, s, others)
    return info["rect"] if info else None


FRONT_OUT = 0.60                   # จั่วหน้า: its wall line this far out past the building's gable wall


def _front_gable(rect, s, others=()):
    """The front gable's plan and where it stands: {"rect", "wall" (the gable wall line), "out" (its own
    front line), "y0", "y1" (its two sides), "swap", "sg" (outward, ±1)} — or None."""
    ov = float(s["overhang"])
    x0, y0, x1, y1 = rect
    swap = (y1 - y0) > (x1 - x0)
    if swap:
        x0, y0, x1, y1 = y0, x0, y1, x1
    W = y1 - y0
    if W < 3.0 or x1 - x0 < 3.0:
        return None
    w = W * 0.6
    yc = (y0 + y1) / 2
    span = s.get("front_gable_span")                 # GW (27 Dec): over the front bedroom, as the pictures
    if span and len(span) == 2 and y0 - 1e-6 <= float(span[0]) < float(span[1]) <= y1 + 1e-6:
        w = float(span[1]) - float(span[0])
        yc = (float(span[0]) + float(span[1])) / 2

    def world(x, y):
        return (y, x) if swap else (x, y)
    for end, sg in ((x0, -1.0), (x1, 1.0)):
        # this end runs into another wing, or is that wing's wall (an L's corner): no front gable there
        if any(o[0] - 1e-6 <= px <= o[2] + 1e-6 and o[1] - 1e-6 <= py <= o[3] + 1e-6
               for px, py in (world(end + sg * (ov + 0.30), yc), world(end - sg * 0.30, yc)) for o in others):
            continue
        fo = float(s.get("front_out", FRONT_OUT))
        out_ = end + sg * fo
        in_ = end - sg * max(1.0, w + 0.3 - fo)
        r = (min(out_, in_), yc - w / 2, max(out_, in_), yc + w / 2)
        return {"rect": (r[1], r[0], r[3], r[2]) if swap else r, "wall": end, "out": out_,
                "y0": yc - w / 2, "y1": yc + w / 2, "swap": swap, "sg": sg}
    return None


def front_gable_supports(info, z0, s) -> dict:
    """จั่วหน้า carried (owner, 3 Dec «มีเหล็กอะเส หรือขื่อรองรับ … มีเหล็กยึดครบชุด»): an อะเส under each of
    its two eaves from the front line back over the building's ring beam (end plates into the beam), and a
    ขื่อ across the front from one to the other, its king post standing on it — at the rafters' seat."""
    sw = info["swap"]

    def P(x, y):
        return (y, x, z0) if sw else (x, y, z0)
    back = info["wall"] - info["sg"] * 0.10            # over the ring beam's middle
    plates = [[P(info["out"], yy), P(back, yy)] for yy in (info["y0"], info["y1"])]
    ties = [[P(info["out"], info["y0"]), P(info["out"], info["y1"])]]
    return {"plate": plates, "tie": ties}


def _roof_skirt(rect, z0, s, side, cols=(), lift=0.0, others=()):
    """ทรงไทย: a ปีกนก (skirt) along one side, from just under the main roof's eave at the wall out to its
    own eave, at SKIRT_PITCH, reaching no more than SKIRT_MAX (owner, 2 Dec «ปีกนกไม่เกิน 1 เมตร»).
    Sides 0 / 1 are the long sides, 2 / 3 the gable ends (owner: «ให้มีหลังคายื่นออกมารับ ด้านหลังด้วย
    เพื่อไม่ให้ฝ้าเสียหาย») — an end skirt runs wall to wall, the side skirts lap past it."""
    ov = float(s["overhang"])
    tan = math.tan(math.radians(SKIRT_PITCH))
    x0, y0, x1, y1 = rect
    swap = (y1 - y0) > (x1 - x0)
    if side in (2, 3):                              # an end: the skirt's wall is the short side
        swap = not swap
        side -= 2
        ov_end = 0.0
    else:
        ov_end = None
    if swap:
        x0, y0, x1, y1 = y0, x0, y1, x1

    def P3(x, y, z):
        return (y, x, z) if swap else (x, y, z)
    wall = y0 if side == 0 else y1
    sg = -1 if side == 0 else 1                    # outward
    reach = min(ov + 0.35, SKIRT_MAX)              # past the main eave, never more than 1 m
    # tucked under the main eave: the skirt's plane passes 8 cm under the main roof's eave edge, so the
    # main gable is never cut by it (its foot stayed short of the eave on one side, owner 2 Dec)
    mo = min(ov, 0.40)
    tan_m = math.tan(math.radians(max(float(s["pitch"]), SKIRT_PITCH)))
    # under the main eave's fascia and barge boards too (they hang 20 cm), so no board pokes through it
    gap = (float(s.get("fascia_h", 0.20)) + 0.05) if s.get("fascia", True) else 0.08
    ztop = z0 + lift - gap - mo * max(tan_m - tan, 0.0)
    lap = reach if ov_end is None else ov_end      # the long sides run on over the end skirts
    xa, xb = x0 - lap, x1 + lap

    def at(d):                                     # d out from the wall
        return wall + sg * d, ztop - d * tan
    out = {"ridge": [], "hip": [], "rafter": [], "purlin": [], "post": [],
           "skin": [], "eave": [], "barge": [], "tie": [], "rbeam": [],
           "strut": [], "brace": []}
    if ov_end is None and (y1 - y0) > 0.5:
        _axis, xs, _st = _rafter_stations((x0, y0, x1, y1) if not swap else (y0, x0, y1, x1),
                                          dict(s, roof="gable"), cols)
    else:                                          # along the wall, evenly
        sp_, _p = roof_spacing(s)
        n_r = max(int(math.ceil((x1 - x0 - 0.10) / sp_ - 1e-9)), 1)
        xs = [x0 + 0.05 + (x1 - x0 - 0.10) * i / n_r for i in range(n_r + 1)]
    yi, zi = at(-0.05)
    yo, zo = at(reach)
    # มุมปีกนก (owner, 2 Dec «ปิดมุมด้วยวัสดุกันน้ำให้เรียบร้อย»): the skirts of two walls meet at the
    # corner on a 45° hip — each one a trapezoid, wall-long at the wall, reach longer each end at the eave
    _ = (xa, xb, lap)
    hx0, hx1 = x0 - 0.05, x1 + 0.05

    def exterior(xe):
        """Whether the wall is outside at this end (a corner of the outline), not running on into
        another part — only an outside corner gets the hip and the corner triangle."""
        qx, qy = P3(xe, wall + sg * 0.2, 0.0)[:2]
        return not any(r[0] + 1e-6 < qx < r[2] - 1e-6 and r[1] + 1e-6 < qy < r[3] - 1e-6 for r in others)
    e0 = exterior(x0 - 0.2)                        # just past each end, outside the wall
    e1 = exterior(x1 + 0.2)
    d0 = (lambda d: d) if e0 else (lambda d: 0.0)
    d1 = (lambda d: d) if e1 else (lambda d: 0.0)
    # the corner triangles past the walls are the hips' (a gable's barge rafters out at the overhang
    # would stand in the air over the next skirt)
    xs = [x for x in xs if x0 - 1e-6 <= x <= x1 + 1e-6]
    for x in xs:
        out["rafter"].append([P3(x, yi, zi), P3(x, yo, zo)])
    _sp, psp = roof_spacing(s)
    n_ = max(int(math.ceil(reach / max(psp, 0.2) - 1e-9)), 1)
    for i in range(n_ + 1):
        d_ = 0.05 + (reach - 0.10) * i / n_
        yy, zz = at(d_)
        out["purlin"].append({"closed": False, "path": [P3(x0 - d0(d_), yy, zz), P3(x1 + d1(d_), yy, zz)],
                              "pitch": SKIRT_PITCH})
    e = [P3(x0 + 0.05, yi, zi), P3(x1 - 0.05, yi, zi), P3(x1 + d1(reach), yo, zo), P3(x0 - d0(reach), yo, zo)]
    out["eave"] = [[e[3], e[2]]]
    hz0, hz1 = P3(x0, wall, ztop), P3(x1, wall, ztop)
    _ = (hx0, hx1)
    # the corner hips carry their caps (owner, 2 Dec «ให้มีครอบด้วย เพื่อความสวยงาม») — kept apart so the
    # trim of the L / T parts does not take them for creases of the main roofs
    out["skirt_hip"] = ([[hz0, e[3]]] if e0 else []) + ([[hz1, e[2]]] if e1 else [])
    out["skin"] = [e if side == 1 else [e[1], e[0], e[3], e[2]]]
    lo, hi_ = sorted((yi, yo))
    box = (x0, lo, x1, hi_)                         # the corners are no one's to clip
    out["box"] = (box[1], box[0], box[3], box[2]) if swap else box
    out["tie"] = [[] for _ in xs]
    out["strut"] = [[] for _ in xs]
    out["brace"] = [[] for _ in xs]
    return out


def _outline_skirts(rects) -> list:
    """The outside walls of a plan made of rectangles, merged where they run on: [(thin rect, side)] in
    the form :func:`_roof_skirt` takes (a 0.1 m strip whose long side is the wall, side 0 / 1 the
    outward one)."""
    def inside(x, y):
        return any(r[0] + 1e-6 < x < r[2] - 1e-6 and r[1] + 1e-6 < y < r[3] - 1e-6 for r in rects)
    xs = sorted({v for r in rects for v in (r[0], r[2])})
    ys = sorted({v for r in rects for v in (r[1], r[3])})
    segs = []                                       # (axis, line, a, b, outward sign)
    for y in ys:
        for a, b in zip(xs, xs[1:]):
            m = (a + b) / 2
            lo, hi = inside(m, y - 0.05), inside(m, y + 0.05)
            if lo != hi:
                segs.append(("x", y, a, b, 1 if lo else -1))
    for x in xs:
        for a, b in zip(ys, ys[1:]):
            m = (a + b) / 2
            lo, hi = inside(x - 0.05, m), inside(x + 0.05, m)
            if lo != hi:
                segs.append(("y", x, a, b, 1 if lo else -1))
    merged = []
    for sg_ in sorted(segs, key=lambda t: (t[0], t[1], t[4], t[2])):
        if merged and merged[-1][0] == sg_[0] and abs(merged[-1][1] - sg_[1]) < 1e-6 and \
                merged[-1][4] == sg_[4] and abs(merged[-1][3] - sg_[2]) < 1e-6:
            merged[-1] = (sg_[0], sg_[1], merged[-1][2], sg_[3], sg_[4])
        else:
            merged.append(sg_)
    out = []
    for ax, c, a, b, sgn in merged:
        if b - a < 0.3:
            continue
        if ax == "x":
            out.append(((a, c, b, c + 0.1), 0) if sgn < 0 else ((a, c - 0.1, b, c), 1))
        else:
            out.append(((c, a, c + 0.1, b), 0) if sgn < 0 else ((c - 0.1, a, c, b), 1))
    return out


def _skirt_probe(rect, side):
    """Plan points just outside the wall of a skirt side (as :func:`_roof_skirt` numbers them)."""
    x0, y0, x1, y1 = rect
    long_x = (x1 - x0) >= (y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if (side in (0, 1)) == long_x:                  # walls along x
        yy = y0 - 0.2 if side % 2 == 0 else y1 + 0.2
        return [(x0 + (x1 - x0) * f, yy) for f in (0.1, 0.3, 0.5, 0.7, 0.9)]
    xx = x0 - 0.2 if side % 2 == 0 else x1 + 0.2
    return [(xx, y0 + (y1 - y0) * f) for f in (0.1, 0.3, 0.5, 0.7, 0.9)]


def _overlap(a, b) -> float:
    w = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    d = min(a["y"] + a["d"], b["y"] + b["d"]) - max(a["y"], b["y"])
    return w * d if w > 0 and d > 0 else 0.0


def roof_zones(data) -> list:
    """[(rooms, storeys below the roof)] — the top floor, and every lower part
    with no floor over it (a separate one-storey building beside a taller one:
    owner, 27 Nov «สร้างอาคารแยกแล้วโครงหลังคาไม่สร้างตาม»). Rooms are roofed
    at the floor they stand on when no room of the floor above covers them."""
    floors, _skipped = stacked(data)
    if not floors:
        return []
    from core import wanic_minimal as MN_
    if MN_.own_canopy(settings_of(data)):
        # มินิมอล ชุดที่ 4 (owner, 8 Dec · MB D23/D24/D28/D35): the porch has its own flat canopy roof
        # (wanic_minimal.porch_roofs), the house roof stops at the porch
        from core import wanic_minimal as MN
        kept = MN.roofed_rooms(floors[0]["rooms"])
        if kept:
            floors = [dict(floors[0], rooms=kept)] + floors[1:]
    zones = [(floors[-1]["rooms"], len(floors))]
    # the yard behind a row with its outside steel fire stair (owner 29 Dec, กฎกระทรวง 55 ข้อ 27/29): open to the
    # sky — the stair rises through it from the ground to every floor, no roof across its flights and landings
    try:
        from core import wanic_fire_stair as _FS
        open_yard = _FS.wanted(data)
    except Exception:                                  # noqa: BLE001
        open_yard = False
    for k in range(len(floors) - 1):
        above = floors[k + 1]["rooms"]
        bare = []
        for r in floors[k]["rooms"]:
            if open_yard and "ซักล้าง" in str(r.get("name") or ""):
                continue
            cov = sum(_overlap(r, a) for a in above)
            if cov < 0.05 * r["w"] * r["d"]:
                bare.append(r)
            elif cov < 0.95 * r["w"] * r["d"]:
                # a room the floor above covers only in part: the rest gets its roof too (owner 21 Dec
                # «วัสดุที่เกินมาให้สร้างให้เสร็จ ใส่หลังคา แป จันทัน» — DPT-400's car port strip stood with
                # its ring beams and no roof)
                x0_, y0_ = float(r["x"]), float(r["y"])
                rect = (x0_, y0_, x0_ + float(r["w"]), y0_ + float(r["d"]))
                cut_ = [(float(a["x"]), float(a["y"]), float(a["x"]) + float(a["w"]), float(a["y"]) + float(a["d"]))
                        for a in above if _overlap(r, a) > 1e-6]
                for px0, py0, px1, py1 in rect_minus(rect, cut_):
                    if px1 - px0 >= 0.6 and py1 - py0 >= 0.6:
                        bare.append(dict(r, x=round(px0, 4), y=round(py0, 4), w=round(px1 - px0, 4),
                                         d=round(py1 - py0, 4), part_of=r.get("id")))
        if bare:
            zones.append((bare, k + 1))
    return zones


_LIST_KEYS = ("ridge", "hip", "rafter", "purlin", "post", "skin", "eave", "barge", "rects", "gable", "front_rects",
              "valleys", "tie", "plate", "rbeam", "strut", "brace", "leanto")


def roof_lines(data):
    """The roof frame as lines: {"ridge": [...], "hip": [...], "rafter":
    [...], "purlin": [{"path", "closed"}…], "post": [...], "skin":
    [polygons…], "rects": [...], "z0"} — 3D points in metres. ``None``
    when there is no roof to make. Every roof zone (``roof_zones``) adds its
    frame; ``heads`` carry their own height (x, y, z)."""
    s = settings_of(data)
    zones = roof_zones(data)
    if not zones or s.get("roof") not in ROOF_TYPES:
        return None
    out = None
    for rooms, nfl in zones:
        part = _roof_lines_of(data, s, rooms, nfl)
        if part is None:
            continue
        if out is None:
            out = part
            continue
        for k in _LIST_KEYS:
            out[k] = list(out.get(k) or []) + list(part.get(k) or [])
        out["heads"] = list(out.get("heads") or []) + list(part.get("heads") or [])
        out["valley"] = float(out.get("valley") or 0.0) + float(part.get("valley") or 0.0)
    if out is not None:
        out["barge"] = _join_lines([b for b in out.get("barge") or [] if not _barge_inside(b, out.get("skin") or [])])
    return out


def _join_lines(lines, tol=0.03) -> list:
    """Straight pieces end to end on one line (a verge cut where the overhang strip meets the main slope) as
    one piece: the rake board runs through without a step."""
    segs = [[tuple(b[0]), tuple(b[-1])] for b in lines]
    rest = [b for b in lines if len(b) != 2]
    segs = [sg for sg, b in zip(segs, lines) if len(b) == 2]

    def unit(a, b):
        d = [b[i] - a[i] for i in range(3)]
        n = math.sqrt(sum(c * c for c in d)) or 1.0
        return [c / n for c in d]
    done = True
    while done:
        done = False
        for i in range(len(segs)):
            for j in range(len(segs)):
                if i == j:
                    continue
                a, b = segs[i]
                c, d = segs[j]
                for p_, q_, r_ in ((b, c, d), (b, d, c)):
                    if math.dist(p_, q_) < tol:
                        u, v = unit(a, p_), unit(q_, r_)
                        if sum(x * y for x, y in zip(u, v)) > 0.9995:
                            segs[i] = [a, r_]
                            segs.pop(j)
                            done = True
                            break
                if done:
                    break
            if done:
                break
    return [list(sg) for sg in segs] + rest


def _barge_inside(b, skins, off=0.06) -> bool:
    """A rake board on an edge with roof on both sides (two pieces of one plane cut there, owner 18 Dec image
    462 «ปรับจุดนี้ให้ด้วยครับ» — a board stood across the front overhang of a shed roof): not an edge, no board."""
    (x0, y0, z0), (x1, y1, z1) = b[0], b[-1]
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 1e-6:
        return False
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    mx, my, mz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2

    def covered(px, py):
        # a piece of roof at the board's own height there (a lower roof under a gable does not count)
        for poly in skins:
            pts = [(q[0], q[1]) for q in poly]
            if _in_poly(px, py, pts):
                zp = _plane_z(poly, px, py)
                if zp is not None and abs(zp - mz) <= 0.10:
                    return True
        return False
    return covered(mx + nx * off, my + ny * off) and covered(mx - nx * off, my - ny * off)


def _plane_z(poly, x, y):
    """The height at (x, y) of the plane of the roof piece ``poly`` (3-D points), None for a vertical one."""
    import numpy as np
    a = np.array([[q[0], q[1], 1.0] for q in poly])
    z = np.array([q[2] for q in poly])
    try:
        c, *_ = np.linalg.lstsq(a, z, rcond=None)
    except Exception:                                  # noqa: BLE001
        return None
    return float(c[0] * x + c[1] * y + c[2])


def _in_poly(x, y, pts) -> bool:
    inside = False
    n = len(pts)
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / ((by - ay) or 1e-12):
            inside = not inside
    return inside


def _roof_lines_of(data, s, top, nfl):
    """The frame over ``top`` (rooms) standing ``nfl`` storeys up."""
    z0 = nfl * float(s["floor_h"])
    z_deck, rise_ = z0, roof_raise(s)
    z0 += rise_                                       # a steel roof on short posts over the RC roof slab
    rects = roof_rects(top, s)
    out = {"ridge": [], "hip": [], "rafter": [], "purlin": [], "post": [],
           "skin": [], "eave": [], "barge": [], "rects": rects, "z0": z0, "gable": [],
           "valley": 0.0, "valleys": [], "tie": [], "plate": [], "rbeam": [],
           "strut": [], "brace": []}
    # The steel wall plate (อะเส) on the ring beams lifts the frame by its
    # depth: rafters bear on it, the tie beams sit level with it.
    ph = 0.0
    if s.get("wall_plate") or s.get("tie_beams"):
        for key in (("wallplate",) if s.get("wall_plate") else ()) + \
                (("tiebeam",) if s.get("tie_beams") else ()):
            _f, prm_ = steel_lookup(s[key])
            ph = max(ph, float(prm_.get("H", prm_.get("D", prm_.get("A", 0.0)))) / 1000.0)
    out["plate_h"] = ph
    out["heads"] = [(x, y, z0) for x, y in nodes(top)]
    if s.get("wall_plate"):
        segs = [[(a[0], a[1], z0 + ph), (b[0], b[1], z0 + ph)]
                for a, b in outline_segments(top)]
        out["plate"] = _merge_collinear(segs)
    z0 = z0 + ph
    ov = float(s["overhang"])
    from core import wanic_roofclip as RC
    boxes = [(r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov) for r in rects]
    # A wing's gable end that runs into an earlier (larger) roof is hipped.
    fam, prm = steel_lookup(s["rafter"])
    lift = float(prm.get("H", prm.get("D", prm.get("A", 0.0)))) / 1000.0
    # จันทันแค่แตะอะเส (the owner): a sloping rafter on the plate bears on its
    # outer (lower) edge — the frame goes up by half the plate's width ×
    # the slope, so the rafter touches the plate and never cuts into it
    # (the rafter's section is square to its slope: its depth measured
    # plumb is H / cos(pitch))
    pr_ = math.radians(float(s["pitch"]))
    lift = lift / math.cos(pr_)
    if s.get("wall_plate"):
        lift += _profile_width(s["wallplate"]) / 2 * math.tan(pr_)
    out["seat"] = lift
    cols = nodes(top)
    # one purlin step for the whole roof, from its widest part
    _rsp, psp_ = roof_spacing(s)
    psp_h = psp_ * math.cos(math.radians(float(s["pitch"])))
    wide = max(min(b[2] - b[0], b[3] - b[1]) for b in boxes) / 2 - 0.04 - 0.05
    pstep = wide / max(int(math.ceil(wide / psp_h - 1e-9)), 1) if wide > 0 else psp_h
    # where every roof part's common rafters stand (world x / y): a hipped
    # end lines its jack rafters up with them
    grid = {"x": [], "y": []}
    for rect in rects:
        ax_, xs_, _st = _rafter_stations(rect, s, cols)
        grid[ax_] += xs_
    try:
        fl_t, _sk_t = stacked(data)
        taller = [rm for f_ in fl_t[nfl:] for rm in f_["rooms"]]
    except Exception:
        taller = []
    if s.get("roof") == "shed":
        dzs = [0.0] * len(rects)
        if int(s.get("minimal") or 0) in SPLIT_SETS:
            rects, dzs, cut_ = _split_level(rects, s, top)
            out["rects"] = rects
            if cut_ is not None:
                out["split"] = cut_
                out["plate"] = _split_plates(out["plate"], cut_)
        low_ = _shed_low(rects, s)
        xs_g = _shed_rafter_lines(rects, s, cols, taller, ov) if len(rects) > 1 else None
        parts = [_roof_shed(rect, z0 + dz, s, cols, lift, pstep, low_, _shed_butts(rect, taller, ov) if taller else None,
                            xs_g)
                 for rect, dz in zip(rects, dzs)]
    elif s.get("roof") == "thai":
        # ทรงไทย: a steep gable over the walls (a short overhang) and a
        # gentler ปีกนก on both long sides, tucked under its eave
        sm = dict(s, roof="gable", pitch=max(float(s["pitch"]), THAI_PITCH),
                  overhang=min(ov, 0.40))
        parts = [_roof_rect(rect, z0, sm, (), cols, lift, 0.0, grid) for rect in rects]
        mo = float(sm["overhang"])
        for rect, part in zip(rects, parts):          # the main gable reaches its own short eave only
            part.setdefault("box", (rect[0] - mo, rect[1] - mo, rect[2] + mo, rect[3] + mo))
        # ปีกนก along the building's outline, one per straight outside wall (an L / T included): the walls
        # of the union of the parts, each with its own skirt, a hip at every outside corner
        skirt_rects = []
        for wall_rect, side in _outline_skirts(rects):
            parts.append(_roof_skirt(wall_rect, z0, s, side, cols, lift, rects))
            skirt_rects.append(wall_rect)
        rects = rects + skirt_rects
    elif s.get("roof") == "double":
        # จั่วซ้อน: the main gable, and in front of its first gable end a
        # second, narrower and lower gable whose ridge runs the same way
        parts, extra = [], []
        for i, rect in enumerate(rects):
            parts.append(_roof_rect(rect, z0, dict(s, roof="gable"), boxes[:i], cols, lift,
                                    pstep, grid))
        for i, rect in enumerate(rects):
            if extra:
                break                               # one front gable on the building
            info = _front_gable(rect, s, boxes[:i] + boxes[i + 1:])
            if info is None:
                continue
            fr = info["rect"]
            # its eaves at the main eaves' level (owner, 3 Dec «หลังคาลงให้เต็ม»): narrower, so lower by itself
            part = _roof_rect(fr, z0, dict(s, roof="gable"), [], (), lift, 0.0)
            sup = front_gable_supports(info, z0, s)
            part["post"] = [pp for pp in part["post"]
                            if abs((pp[0][1] if info["swap"] else pp[0][0]) - info["out"]) < 0.05]
            part["tie"] = [[] for _ in part["post"]]
            part["strut"] = [[] for _ in part["post"]]
            part["brace"] = [[] for _ in part["post"]]
            part["front"] = sup
            parts.append(part)
            extra.append(fr)
        rects = rects + extra
        out["front_rects"] = list(extra)
    else:
        parts = [_roof_rect(rect, z0, s, boxes[:i], cols, lift, pstep, grid, boxes[i + 1:])
                 for i, rect in enumerate(rects)]
        # a lower part against a taller storey (owner 21 Dec «หลังคาต้องไม่ซ้อนกันกับ ผนัง»): a gable or hip
        # there would run its eave into that wall and pour onto it — a small part is a lean-to off the wall
        # instead (high at the wall, stopping short of it, draining away from it); a big one keeps its own
        # roof, cut back 10 cm short of the taller wall (``walls_`` below)
        if taller:
            tan_ = math.tan(math.radians(float(s["pitch"])))
            for i, rect in enumerate(rects):
                sides_ = _shed_butts(rect, taller, ov)
                abut = [k for k in range(4) if sides_[k] <= SHED_BUTT + 1e-6]
                if not abut:
                    continue
                k = max(abut, key=lambda k_: (rect[3] - rect[1]) if k_ in (0, 2) else (rect[2] - rect[0]))
                depth = (rect[2] - rect[0]) if k in (0, 2) else (rect[3] - rect[1])
                if (depth + ov) * tan_ > LEANTO_RISE:
                    continue
                drain = ("right", "back", "left", "front")[k]
                part = _roof_shed(rect, z0, dict(s, shed_drain=drain), cols, lift, pstep, None, sides_)
                part["box"] = (rect[0] - sides_[0], rect[1] - sides_[1], rect[2] + sides_[2], rect[3] + sides_[3])
                part["leanto"] = drain
                parts[i] = part
    roofs = [RC.Roof(part.get("box") or (r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov),
                     part["skin"]) for r, part in zip(rects, parts)]
    if out.get("split"):
        # มินิมอล ชุด 2 (owner, 8 Dec «หลังแยกฝ้าภายนอกตั้งแยกกัน»): the low roof runs on under the high
        # roof's overhang right up to the step wall (one roof each side, a flashing at the wall) — the
        # high roof hides the low one only over its own rooms, not over its overhang past the cut
        ax_c, cut_c = out["split"]
        for r_, rf in zip(rects, roofs):
            b_ = list(rf.box)
            if r_[ax_c] >= cut_c - 1e-6:
                b_[ax_c] = max(b_[ax_c], cut_c)
            elif r_[ax_c + 2] <= cut_c + 1e-6:
                b_[ax_c + 2] = min(b_[ax_c + 2], cut_c)
            rf.box = tuple(b_)
    # the taller storey's walls (a lower zone): nothing of this roof goes on into them — every member and
    # sheet inside their outer line + 10 cm is cut away like a part under a neighbouring roof
    walls_ = []
    if taller and s.get("roof") != "shed":
        e_ = -SHED_BUTT
        for rm in taller:
            bx = (float(rm["x"]) - e_, float(rm["y"]) - e_,
                  float(rm["x"]) + float(rm["w"]) + e_, float(rm["y"]) + float(rm["d"]) + e_)
            top_ = [(bx[0], bx[1], 1e4), (bx[2], bx[1], 1e4), (bx[2], bx[3], 1e4), (bx[0], bx[3], 1e4)]
            walls_.append(RC.Roof(bx, [top_]))
    croofs = roofs + walls_
    many = len(rects) > 1 or bool(walls_)
    kept = {}
    for part in parts:
        out["gable"] += part.get("gable") or []
    for i, (rect, part) in enumerate(zip(rects, parts)):
        if not many:
            for k in ("ridge", "hip", "rafter", "purlin", "post", "skin"):
                out[k] += part[k]
            out["tie"] += [seg for grp in part["tie"] for seg in grp]
            out["rbeam"] += part["rbeam"]
            for k in ("strut", "brace"):
                out[k] += [m for grp in part[k] for m in grp]
        else:
            # Trim what lies under a neighbouring roof (L / T plans); a
            # ridge or hip is kept only where it is still a crease of the
            # whole roof (a hip that ends up lying in the face of another
            # wing is no hip — capping it put a "valley" on the wrong side).
            for k in ("ridge", "hip"):
                for a, b in part[k]:
                    for c, d in RC.clip_segment(a, b, i, croofs):
                        out[k] += RC.keep_creases(c, d, roofs, "convex")
            for a, b in part["rafter"]:
                out["rafter"] += RC.clip_segment(a, b, i, croofs)
            for pl in part["purlin"]:
                for seg in RC.clip_path(pl["path"], i, croofs, pl["closed"]):
                    out["purlin"].append({"closed": False, "path": seg})
            kept_posts = []
            for (a, b), tie, st, br in zip(part["post"], part["tie"], part["strut"],
                                           part["brace"]):
                if not RC.hidden(b, i, croofs):
                    out["post"].append([a, b])
                    out["tie"] += tie
                    out["strut"] += st
                    out["brace"] += br
                    kept_posts.append(a)
            # the beam under the posts runs from the first kept post to the
            # last — each end on a tie, never out in the air past one
            for a, b in part["rbeam"]:
                L_ = math.dist(a, b)
                if part.get("rbeam_on_beam"):
                    # on its concrete beam, wall to wall (see below for
                    # where it meets another part's)
                    out["rbeam"].append([a, b])
                    continue
                if L_ < 1e-6 or len(kept_posts) < 2:
                    continue
                ts = sorted(sum((p[k] - a[k]) * (b[k] - a[k]) for k in range(2)) / L_ ** 2
                            for p in kept_posts)
                t0, t1 = max(ts[0], 0.0), min(ts[-1], 1.0)
                if (t1 - t0) * L_ > 0.3:
                    out["rbeam"].append([tuple(a[k] + (b[k] - a[k]) * t0 for k in range(3)),
                                         tuple(a[k] + (b[k] - a[k]) * t1 for k in range(3))])
            kept[i] = []
            for poly in part["skin"]:
                kept[i] += RC.clip_facet(poly, i, croofs)
            out["skin"] += kept[i]
        for k in ("eave", "barge"):
            for a, b in part[k]:
                out[k] += RC.clip_segment(a, b, i, croofs, edge=True) if many \
                    else [[a, b]]
        for a, b in part.get("skirt_hip") or []:     # two skirts meet on one hip: one member, one cap
            key_ = tuple(round(v, 3) for v in a + b)
            if all(tuple(round(v, 3) for v in h0 + h1) != key_ for h0, h1 in out["hip"]):
                out["hip"].append([a, b])
    for part in parts:                                 # จั่วหน้า: its อะเส and ขื่อ
        sup = part.get("front")
        if sup:
            out["plate"] = list(out.get("plate") or []) + sup["plate"]
            out["tie"] = list(out.get("tie") or []) + sup["tie"]
    out["eave"] = _merge_collinear(out["eave"])
    # one member from end to end: pieces of one line (a hip end and the
    # wing whose slope it shares, or bits a clip left) become one
    # (the clip leaves a few mm between the pieces of two roofs in one plane)
    out["purlin"] = [{"closed": False, "path": seg} for seg in
                     merge_segments([pl["path"] for pl in out["purlin"]], gap=0.03)]
    out["rafter"] = merge_segments(out["rafter"], gap=0.03)
    out["ridge"] = merge_segments(out["ridge"])
    # a ridge runs right to its small gable's apex (มะนิลา, owner 3 Dec «เติมส่วนนี้ให้เต็มชุด»): the crease
    # test stops short of the gable plane, which left the last stretch of ridge with no ridge cap
    for tri in out.get("gable") or []:
        if len(tri) < 3:
            continue
        ap = tri[2]
        for seg in out["ridge"]:
            a, b = seg[0], seg[-1]
            if abs(a[2] - ap[2]) > 0.02 or abs(b[2] - ap[2]) > 0.02:
                continue
            L = math.dist(a[:2], b[:2])
            if L < 1e-6 or min(math.dist(a, ap), math.dist(b, ap)) < 1e-3:
                continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            t = (ap[0] - a[0]) * ux + (ap[1] - a[1]) * uy
            off = abs(-(ap[0] - a[0]) * uy + (ap[1] - a[1]) * ux)
            if off > 0.02:
                continue
            if L < t <= L + 3.0:
                seg[-1] = tuple(ap)
            elif -3.0 <= t < 0:
                seg[0] = tuple(ap)
    # one คานรับดั้ง crossing another (an L / T plan): the later one butts
    # on the earlier one's sides instead of running through it
    if many and len(out["rbeam"]) > 1:
        wb_ = _dim(s.get("tiebeam", s["ridge"]), "B") / 2
        done = []
        for a, b in out["rbeam"]:
            pieces = [[a, b]]
            for c, d_ in done:
                nxt = []
                for p_, q_ in pieces:
                    cut = _crossing(p_, q_, c, d_)
                    if cut is None or abs(p_[2] - c[2]) > 0.02:
                        nxt.append([p_, q_])
                        continue
                    L_ = math.dist(p_[:2], q_[:2])
                    t0, t1 = cut - wb_ / L_, cut + wb_ / L_
                    if t0 * L_ > 0.1:
                        nxt.append([p_, tuple(p_[k] + (q_[k] - p_[k]) * t0 for k in range(3))])
                    if (1 - t1) * L_ > 0.1:
                        nxt.append([tuple(p_[k] + (q_[k] - p_[k]) * t1 for k in range(3)), q_])
                pieces = nxt
            done += pieces
        out["rbeam"] = done
    if not s.get("tie_beams"):
        out["tie"] = []
        out["rbeam"] = []
        out["strut"] = []
        out["brace"] = []
    if many:
        out["valleys"] = RC.valley_lines(roofs)
        # a valley ends on the ridge / hip junction or the eave corner:
        # snap its ends to the frame points within a few cm
        ends = [p for k in ("ridge", "hip") for seg in out[k] for p in seg]
        for seg in out["valleys"]:
            for i_ in (0, 1):
                near = min(ends, key=lambda q: math.dist(q, seg[i_]), default=None)
                if near is not None and math.dist(near, seg[i_]) < 0.05:
                    seg[i_] = tuple(near)
        out["valley"] = sum(math.dist(a, b) for a, b in out["valleys"]) or \
            RC.valley_length(kept, roofs)
    if rise_ > 0:
        # เสาตอม่อหลังคา: a post at every column of the top floor, from the roof slab up to the frame
        g_ = grid_of(s)
        at_ = sorted({(x, y) for x, y in cols if not g_ or (_near(x, g_[0]) and _near(y, g_[1]))}
                     | set(grid_nodes(top, g_))) or cols
        out["deck_post"] = [[(x, y, z_deck), (x, y, z_deck + rise_)] for x, y in at_]
        out["post"] = list(out["post"]) + [list(p_) for p_ in out["deck_post"]]
    out["leanto"] = [part["box"] for part in parts if part.get("leanto")]
    return out


def roof_raise(s) -> float:
    """How far the roof frame stands over the top of the RC roof slab (พื้นหลังคา ค.ส.ล.) on its
    posts — 0 without a roof slab."""
    if not s.get("roof_slab"):
        return 0.0
    try:
        return max(float(s.get("roof_raise") or 0.0), 0.0)
    except (TypeError, ValueError):
        return 0.0


def _crossing(a, b, c, d):
    """Where plan segment a→b crosses c→d, as a fraction of a→b (strictly
    inside both), or None."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
    if 1e-6 < t < 1 - 1e-6 and -1e-6 <= u <= 1 + 1e-6:
        return t
    return None


def merge_segments(segs, tol=1e-4, gap=1e-3):
    """Straight 3D segments that lie on one line and touch or overlap
    become one piece — a purlin runs as one member from end to end, not
    as the bits each roof part or clip left."""
    def unit(a, b):
        L = math.dist(a, b)
        return tuple((b[i] - a[i]) / L for i in range(3)), L
    items = []
    for a, b in segs:
        if math.dist(a, b) < 1e-6:
            continue
        u, _L = unit(a, b)
        # a canonical direction
        if (u[0], u[1], u[2]) < (0, 0, 0):
            a, b, u = b, a, tuple(-c for c in u)
        items.append([a, b, u])
    used = [False] * len(items)
    out = []
    for i, (a, b, u) in enumerate(items):
        if used[i]:
            continue
        used[i] = True
        o = a
        lo, hi = 0.0, sum((b[k] - a[k]) * u[k] for k in range(3))
        grow = True
        while grow:
            grow = False
            for j, (c, d_, v) in enumerate(items):
                if used[j] or abs(sum(u[k] * v[k] for k in range(3))) < 1 - 1e-6:
                    continue
                # c on the line through o along u?
                tc = sum((c[k] - o[k]) * u[k] for k in range(3))
                off = math.dist(c, tuple(o[k] + u[k] * tc for k in range(3)))
                if off > tol:
                    continue
                td = sum((d_[k] - o[k]) * u[k] for k in range(3))
                s0, s1 = sorted((tc, td))
                if s0 <= hi + gap and s1 >= lo - gap:
                    lo, hi = min(lo, s0), max(hi, s1)
                    used[j] = True
                    grow = True
        out.append([tuple(o[k] + u[k] * lo for k in range(3)),
                    tuple(o[k] + u[k] * hi for k in range(3))])
    return out


def _merge_collinear(edges):
    """Axis-aligned edges with overlapping runs on one line become one."""
    lines = {}
    for a, b in edges:
        along_x = abs(a[1] - b[1]) < 1e-9
        key = (along_x, round(a[1] if along_x else a[0], 4), round(a[2], 4))
        k = 0 if along_x else 1
        lines.setdefault(key, []).append(tuple(sorted((a[k], b[k]))))
    out = []
    for (along_x, c, z), runs in sorted(lines.items()):
        runs.sort()
        merged = [list(runs[0])]
        for lo, hi in runs[1:]:
            if lo <= merged[-1][1] + 1e-6:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        for lo, hi in merged:
            out.append([(lo, c, z), (hi, c, z)] if along_x
                       else [(c, lo, z), (c, hi, z)])
    return out


def _outside(a, b, boxes):
    """The parts of the axis-aligned edge a→b that lie outside every box
    (x0, y0, x1, y1) — where another roof does not cover it."""
    along_x = abs(a[1] - b[1]) < 1e-9
    k = 0 if along_x else 1
    c = a[1] if along_x else a[0]
    lo, hi = sorted((a[k], b[k]))
    pieces = [(lo, hi)]
    for bx in boxes:
        clo, chi = (bx[1], bx[3]) if along_x else (bx[0], bx[2])
        if not clo + 1e-6 < c < chi - 1e-6:
            continue
        cut_lo, cut_hi = (bx[0], bx[2]) if along_x else (bx[1], bx[3])
        nxt = []
        for p0, p1 in pieces:
            if cut_hi <= p0 or cut_lo >= p1:
                nxt.append((p0, p1))
                continue
            if cut_lo > p0:
                nxt.append((p0, cut_lo))
            if cut_hi < p1:
                nxt.append((cut_hi, p1))
        pieces = nxt
    z = a[2]
    out = []
    for p0, p1 in pieces:
        if p1 - p0 > 0.05:
            out.append([(p0, c, z), (p1, c, z)] if along_x
                       else [(c, p0, z), (c, p1, z)])
    return out


def _profile_width(label) -> float:
    """Width (m) of a steel section across the member (flange / B / b)."""
    _fam, prm = steel_lookup(label)
    for k in ("B", "b", "D", "A", "H"):
        if prm.get(k):
            return float(prm[k]) / 1000.0
    return 0.05


def _end_planes(path, creases, offsets=None, own=0.0):
    """For each end of the straight member ``path``, the vertical plane it
    is cut by: along the crease line (hip, valley, ridge) it stops on —
    pushed back half that member's width (``offsets``) — or a plumb cut
    square to the member in plan. Each plane is ((x, y), (nx, ny))."""
    a, b = path[0], path[-1]
    tx, ty = b[0] - a[0], b[1] - a[1]
    tl = math.hypot(tx, ty)
    planes = []
    for end, sgn in ((a, -1.0), (b, 1.0)):
        best = None
        # At an apex — where a ridge meets its hips — a member runs up to the
        # ridge end: a square, plumb cut there (set back half the ridge's
        # width for one that meets the ridge side on), not a skew cut along
        # whichever hip happened to be nearest (the wedge-shaped ends).
        meet = [k for k, (c, d) in enumerate(creases)
                if min(math.hypot(end[0] - c[0], end[1] - c[1]),
                       math.hypot(end[0] - d[0], end[1] - d[1])) < 0.05]
        if len(meet) >= 2 and tl > 1e-6:
            nx, ny = tx / tl, ty / tl
            back = 0.0
            for k in meet:
                c, d = creases[k]
                dx, dy = d[0] - c[0], d[1] - c[1]
                dl = math.hypot(dx, dy)
                if dl < 1e-6:
                    continue
                # crosses it square, or runs on into it (the centre jack
                # rafter of a hip end into the ridge): stop on its face
                if abs(nx * dx + ny * dy) / dl < 0.05 or \
                        abs(nx * dy - ny * dx) / dl < 0.05:
                    back = max(back, (offsets[k] if offsets else 0.0) / 2.0)
                elif offsets:
                    # a hip meeting it at an angle there (the apex of a hip
                    # roof): stop where its own edge meets the hip's face —
                    # it touches, it does not run into it (the owner)
                    sin_ = abs(nx * dy - ny * dx) / dl
                    cos_ = abs(nx * dx + ny * dy) / dl
                    if sin_ > 0.1:
                        back = max(back, offsets[k] / 2.0 / sin_ + own / 2.0 * cos_ / sin_)
            planes.append(((end[0] - sgn * nx * back, end[1] - sgn * ny * back),
                           (nx, ny)))
            continue
        if tl > 1e-6:
            for k, (c, d) in enumerate(creases):
                dx, dy = d[0] - c[0], d[1] - c[1]
                dl = math.hypot(dx, dy)
                if dl < 1e-6:
                    continue
                # not the member itself nor one parallel to it
                if abs(tx * dy - ty * dx) / (tl * dl) < 0.05:
                    continue
                u = ((end[0] - c[0]) * dx + (end[1] - c[1]) * dy) / (dl * dl)
                if u < -0.02 or u > 1.02:
                    continue
                px, py = c[0] + dx * u, c[1] + dy * u
                dist = math.hypot(end[0] - px, end[1] - py)
                if dist < 0.03 and (best is None or dist < best[0]):
                    best = (dist, (dx / dl, dy / dl), k)
        if best is None:
            if tl < 1e-6:
                planes.append(None)
                continue
            nx, ny = tx / tl, ty / tl              # plumb, square in plan
            planes.append(((end[0], end[1]), (nx, ny)))
            continue
        (dx, dy), k = best[1], best[2]
        nx, ny = -dy, dx
        if (nx * tx + ny * ty) * sgn < 0:          # normal points outward
            nx, ny = -nx, -ny
        back = (offsets[k] if offsets else 0.0) / 2.0
        planes.append(((end[0] - nx * back, end[1] - ny * back), (nx, ny)))
    return planes


def _ridge_short(path, hips, hw, rw):
    """The ridge with each end that hips meet pulled back to where the hips'
    faces are (they meet the ridge at 45° in plan)."""
    a, b = path[0], path[-1]
    L = math.dist(a[:2], b[:2])
    if L < 1e-6:
        return path
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    e = (hw / 2 + rw / 2) * math.sqrt(2)
    out = [a, b]
    for i, (end, sg) in enumerate(((a, 1.0), (b, -1.0))):
        if any(min(math.dist(end[:2], h[0][:2]), math.dist(end[:2], h[-1][:2])) < 0.05 for h in hips):
            if L - 2 * e > 0.05:
                out[i] = (end[0] + ux * e * sg, end[1] + uy * e * sg, end[2])
    return out


def _apex_planes(path, lines, planes):
    """A hip's top end at the apex: cut on the ridge's axis (the two hips of
    one end meet there face to face), not into the ridge or each other."""
    out = list(planes)
    for i, end in enumerate((path[0], path[-1])):
        for r in lines.get("ridge") or []:
            for re_ in (r[0], r[-1]):
                if math.dist(end[:2], re_[:2]) < 0.05:
                    other = r[-1] if re_ is r[0] else r[0]
                    dx, dy = other[0] - re_[0], other[1] - re_[1]
                    dl = math.hypot(dx, dy) or 1.0
                    nx, ny = -dy / dl, dx / dl            # across the ridge
                    far = path[-1] if i == 0 else path[0]
                    if (far[0] - end[0]) * nx + (far[1] - end[1]) * ny > 0:
                        nx, ny = -nx, -ny                 # pointing away from the hip
                    out[i] = ((end[0], end[1]), (nx, ny))
    return out


def head_to_rafter(g, path, skins, depth, cap=None):
    """The strut's head cut to the rafter's underside (the roof plane
    ``depth`` under the rafter-top surface): its top end follows the slope
    instead of standing square into the rafter."""
    if g is None or len(path) != 2:
        return g
    zmid = (path[0][2] + path[1][2]) / 2
    from PySide6.QtGui import QVector3D
    moves = []
    for v in list(g.mesh.vertices):
        p = v.position
        if p.z() <= zmid:
            continue
        zs = skin_z(p.x(), p.y(), skins)
        if zs is None:
            continue
        z = zs - depth if cap is None else min(zs - depth, cap)
        moves.append((v, QVector3D(p.x(), p.y(), z)))
    for v, q in moves:
        g.mesh.place_vertex(v, q)
    return g


def cut_member(g, path, planes):
    """Cut the two ends of a straight swept member by vertical planes
    (:func:`_end_planes`): the end rings slide along the member onto the
    plane — a plumb cut, or a mitre along a hip or valley."""
    if g is None or len(path) != 2:
        return g
    from PySide6.QtGui import QVector3D
    a = QVector3D(*path[0])
    b = QVector3D(*path[1])
    t = b - a
    L = t.length()
    if L < 1e-6:
        return g
    t = t / L
    mesh = g.mesh
    moves = []
    for v in list(mesh.vertices):
        s_ = QVector3D.dotProduct(v.position - a, t)
        pl = planes[0] if s_ < L / 2 else planes[1]
        if pl is None:
            continue
        (px, py), (nx, ny) = pl
        n = QVector3D(nx, ny, 0.0)
        den = QVector3D.dotProduct(t, n)
        if abs(den) < 0.15:                       # too oblique: leave square
            continue
        k = QVector3D.dotProduct(QVector3D(px, py, 0.0) - v.position, n) / den
        if abs(k) > 1e-7 and abs(k) < L * 0.45:
            moves.append((v, v.position + t * k))
    for v, q in moves:
        mesh.place_vertex(v, q)
    return g


def _barge_end_planes(path, planes, lines, half_t):
    """ปั้นลมชนเชิงชายเรียบ (owner, 8 Dec «เอาจุดนี้ออก มันโผล่ออกมา ปิดช่องนี้ให้เรียบร้อย»): a barge board
    that comes down onto an eave is cut plumb (not square to its slope, which left the fascia's end
    standing out below it) at the fascia's outer face, so it covers the fascia's end grain flush; on a
    split-level roof a low roof's barge stops plumb at the step line instead of running into the slot."""
    a, b = path[0], path[-1]
    out = list(planes)
    step = lines.get("step_cut")
    for i, (end, far) in enumerate(((a, b), (b, a))):
        if out[i] is not None:
            continue
        t = (end[0] - far[0], end[1] - far[1])
        tl = math.hypot(*t)
        if tl < 1e-9:
            continue
        t = (t[0] / tl, t[1] / tl)
        best = None
        for e in lines.get("eave") or []:
            p0, p1 = e[0], e[-1]
            ux, uy = p1[0] - p0[0], p1[1] - p0[1]
            ul = math.hypot(ux, uy)
            if ul < 1e-9:
                continue
            ux, uy = ux / ul, uy / ul
            if abs(ux * t[0] + uy * t[1]) > 0.2:          # only an eave across the barge's end
                continue
            k = (end[0] - p0[0]) * ux + (end[1] - p0[1]) * uy
            if k < -0.1 or k > ul + 0.1:
                continue
            qx, qy = p0[0] + ux * k, p0[1] + uy * k
            dist = (qx - end[0]) * t[0] + (qy - end[1]) * t[1]   # how far on the eave line lies
            if abs(dist) < 0.06 and (best is None or abs(dist) < abs(best[0])):
                best = (dist, qx, qy)
        if best is not None:
            _d, qx, qy = best
            out[i] = ((qx + t[0] * half_t, qy + t[1] * half_t), t)
        elif step is not None:
            ax, cut = step
            if abs(end[ax] - cut) < 0.06:
                pt_ = (cut, end[1]) if ax == 0 else (end[0], cut)
                out[i] = (pt_, t)
    return out


def mitre_planes(path, others):
    """The vertical cut planes at the two ends of a fascia / barge board
    where it meets another board corner to corner: the plane through the
    corner along the bisector of the two boards (in plan), so the pair
    closes in a neat mitre instead of crossing over each other."""
    planes = []
    a, b = path[0], path[-1]
    for end, far in ((a, b), (b, a)):
        t = (far[0] - end[0], far[1] - end[1])
        tl = math.hypot(*t)
        best = None
        if tl > 1e-9:
            t = (t[0] / tl, t[1] / tl)
            for o in others:
                if o is path:
                    continue
                for oe, of in ((o[0], o[-1]), (o[-1], o[0])):
                    if math.hypot(oe[0] - end[0], oe[1] - end[1]) > 1e-3:
                        continue
                    u = (of[0] - oe[0], of[1] - oe[1])
                    ul = math.hypot(*u)
                    if ul < 1e-9:
                        continue
                    u = (u[0] / ul, u[1] / ul)
                    if abs(t[0] * u[0] + t[1] * u[1]) > 0.98:   # in line
                        continue
                    best = u
        if best is None:
            planes.append(None)
            continue
        bis = (t[0] + best[0], t[1] + best[1])
        bl = math.hypot(*bis)
        planes.append(((end[0], end[1]), (-bis[1] / bl, bis[0] / bl)))
    return planes


def uphill(pt, skins, tol=1e-3):
    """The plan direction up the roof slope at a point of the frame (on
    the facet of ``skins`` that holds it), or ``None``."""
    x, y, z = pt
    for poly in skins:
        if len(poly) < 3:
            continue
        inside = False
        n = len(poly)
        for i in range(n):
            (x1, y1, _), (x2, y2, _) = poly[i][:3], poly[(i + 1) % n][:3]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
        if not inside:
            continue
        a, b, c = poly[0], poly[1], poly[2]
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if abs(nz) < 1e-9:
            continue
        if nz < 0:
            nx, ny, nz = -nx, -ny, -nz
        zz = a[2] - (nx * (x - a[0]) + ny * (y - a[1])) / nz
        if abs(zz - z) > tol + 0.02:
            continue
        L = math.hypot(nx, ny)
        if L < 1e-9:
            return None
        return (-nx / L, -ny / L)
    return None


def purlin_facing(path, skins, face="ridge"):
    """The purlin's path turned so its C opens up the slope, towards the
    ridge (the usual way: ปากแปหันขึ้นทางอกไก่) — the section opens to the
    left of the path, so the path runs with the ridge on its left."""
    a, b = path[0], path[-1]
    mid = tuple((a[i] + b[i]) / 2 for i in range(3))
    up = uphill(mid, skins)
    if up is None:
        return path
    if face == "eave":
        up = (-up[0], -up[1])
    dx, dy = b[0] - a[0], b[1] - a[1]
    if -dy * up[0] + dx * up[1] < 0:
        return [b, a]
    return path


#: how far the high roof's sheets run past its fascia over the step of a split-level roof (owner 29 Dec)
DRIP_PAST = 0.10


def split_roof_lines(lines, s) -> list:
    """มินิมอล ชุด 2 (owner, 8 Dec «หลังคาแยกกันวัสดุมุง ทุกอย่าง ก็ต้องแยกกันเป็นอิสระ»): the roof lines
    of each level on its own — ``[(label, lines)]``, the high roof first — so each gets its own covering,
    caps, purlins, rafters, posts and plates. Every piece goes to the level whose eave box holds it (the
    low one's stops at the step wall); under the high overhang, to the roof whose plane is nearer."""
    ax, cut = lines["split"]
    ov = float(s["overhang"])
    rects = [tuple(r) for r in lines["rects"]]

    def centre(pts):
        return tuple(sum(p_[k] for p_ in pts) / len(pts) for k in range(3))

    def pts_of(el):
        if isinstance(el, dict):
            return el.get("path") or []
        if el and isinstance(el[0], (int, float)):
            return [el]
        return list(el)
    skins = [[], []]
    near = []
    for poly in lines["skin"]:
        c = centre(poly)
        if abs(c[ax] - cut) <= ov + 1e-6:              # by the step: placed by its plane below
            near.append(poly)
            continue
        skins[0 if c[ax] < cut else 1].append(poly)

    def plane(polys):
        if not polys:
            return None
        a3 = polys[0]
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = a3[0], a3[1], a3[2]
        ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
        vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if abs(nz) < 1e-12:
            return None
        return lambda x, y: z1 - (nx * (x - x1) + ny * (y - y1)) / nz
    planes = [plane(sk) for sk in skins]
    for poly in near:
        c = centre(poly)
        d_ = [abs(planes[k](c[0], c[1]) - c[2]) if planes[k] else 1e9 for k in (0, 1)]
        skins[0 if d_[0] <= d_[1] else 1].append(poly)
    # the high roof is the one on top at the step (a lean-to's raised half can still be the lower one)
    om_ = (min(r[1 - ax] for r in rects) + max(r[3 - ax] for r in rects)) / 2
    at = (cut, om_) if ax == 0 else (om_, cut)
    hz = [pl(*at) if pl else 0.0 for pl in planes]
    high = 0 if hz[0] >= hz[1] else 1
    boxes = []
    for k in (0, 1):
        mine = [r for r in rects if ((r[ax + 2] <= cut + 1e-6) if k == 0 else (r[ax] >= cut - 1e-6))]
        lo_ = min((r[ax] for r in mine), default=cut) - ov
        hi_ = max((r[ax + 2] for r in mine), default=cut) + ov
        if k != high:                                   # the low roof stops at the step wall
            lo_, hi_ = (lo_, cut) if k == 0 else (cut, hi_)
        boxes.append((lo_, hi_, mine))

    def part_of(el):
        pts = pts_of(el)
        if not pts:
            return high
        c = centre(pts)
        inb = [k for k in (0, 1) if boxes[k][0] - 1e-6 <= c[ax] <= boxes[k][1] + 1e-6]
        if len(inb) == 1:
            return inb[0]
        if len(pts[0]) < 3:
            return high
        d_ = [abs(planes[k](c[0], c[1]) - c[2]) if planes[k] else 1e9 for k in (0, 1)]
        return 0 if d_[0] <= d_[1] else 1
    subs = [dict(lines), dict(lines)]
    for sub in subs:
        sub.pop("split", None)
    for key in _LIST_KEYS + ("heads",):
        if key in ("rects", "front_rects"):
            continue
        vals = lines.get(key) or []
        parts = [[], []]
        for el in vals:
            parts[0 if key == "skin" and el in skins[0] else
                  1 if key == "skin" else part_of(el)].append(el)
        subs[0][key], subs[1][key] = parts
    for k in (0, 1):
        subs[k]["rects"] = boxes[k][2]
        if k != high:
            subs[k]["step_cut"] = (ax, cut)            # its barges stop plumb at the step line
    # owner 29 Dec «ให้หลังคายื่นออกมาอีก 10 ซม. น้ำฝนจะได้ไม่ตกลงเชิงชาย»: over the step the high roof's sheets
    # run DRIP_PAST beyond its fascia, so the rain drips clear of the board onto the low roof
    hs = subs[high].get("skin") or []
    pts_ = [p_ for poly in hs for p_ in poly]
    if pts_:
        toward = 1.0 if high == 0 else -1.0                 # the step side of the high roof
        edge = max(p_[ax] * toward for p_ in pts_)
        z_ed = [p_[2] for p_ in pts_ if abs(p_[ax] * toward - edge) < 1e-6]
        z_in = [p_[2] for p_ in pts_ if abs(p_[ax] * toward - edge) > 0.05]
        if z_ed and z_in and max(z_ed) < max(z_in):         # the edge over the step is an eave (it runs down)
            far = max(pts_, key=lambda p_: -p_[ax] * toward)
            near_ = max(pts_, key=lambda p_: p_[ax] * toward)
            slope = (far[2] - near_[2]) / max(abs(far[ax] - near_[ax]), 1e-6)

            def past(p_):
                if abs(p_[ax] * toward - edge) > 1e-6:
                    return tuple(p_)
                q = list(p_)
                q[ax] += toward * DRIP_PAST
                q[2] -= slope * DRIP_PAST
                return tuple(q)
            subs[high]["skin"] = [[past(p_) for p_ in poly] for poly in hs]
    order = [high, 1 - high]
    return [(("หลังคาสูง" if k == high else "หลังคาต่ำ"), subs[k]) for k in order]


def step_closures(lines, s) -> list:
    """มินิมอล ชุด 2 (owner, 8 Dec «เก็บคานให้เข้าไป ไม่ให้โผล่ออกมา และปิดช่องหน้าหลังคาด้วยเชิงชายให้สวยงาม»):
    the slot between the high roof's overhang and the low roof closed with fascia boards — a board under
    the high roof's fascia down onto the low roof's sheets, one at each side (in the verge's plane) and
    one along the step wall's line that hides the low roof's upper end (rafters, purlins) where it runs out
    past the walls — one box, the frame tucked in."""
    if not lines.get("split") or not s.get("fascia", True):
        return []
    ax, cut = lines["split"]
    o = 1 - ax
    parts = split_roof_lines(lines, s)
    (_lh, hi), (_ll, lo) = parts

    def plane(sub):
        a3 = sub["skin"][0]
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = a3[0], a3[1], a3[2]
        ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
        vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        return lambda q_ax, q_o: z1 - (nx * ((q_ax if ax == 0 else q_o) - x1) +
                                        ny * ((q_ax if ax == 1 else q_o) - y1)) / nz
    if not hi.get("skin") or not lo.get("skin"):
        return []
    zh, zl = plane(hi), plane(lo)
    ov = float(s["overhang"])
    # only as long as the low roof runs (owner, 8 Dec «มีวัสดุที่เกินมา»): past its verge (the inner corner of
    # an L) the high roof's own eave and soffit go on, with nothing hanging under them
    rects = lo.get("rects") or lines["rects"]
    o0 = min(r[o] for r in rects) - ov
    o1 = max(r[o + 2] for r in rects) + ov
    # the high roof's overhang runs past the cut to its fascia line
    hi_rects = hi["rects"]
    # …and only as wide as the high roof too: where the low roof runs on wider (D28) nothing hangs over
    # the slot there, so no board stands loose on the low roof's sheets (owner, 8 Dec «เส้นที่เกินมา»)
    o0 = max(o0, min(r[o] for r in hi_rects) - ov)
    o1 = min(o1, max(r[o + 2] for r in hi_rects) + ov)
    beyond = (max(r[ax + 2] for r in hi_rects) + ov) if hi_rects[0][ax] < cut else \
        (min(r[ax] for r in hi_rects) - ov)
    om = (o0 + o1) / 2
    ft = float(s.get("fascia_t", 0.025))
    fh = float(s.get("fascia_h", 0.20))
    cos_ = math.cos(math.radians(float(s["pitch"]))) or 1.0
    rise = _dim(s["purlin"]) / cos_
    cover = _dim(s["purlin"]) + 0.012                      # the sheets ride on the purlins
    seat = float(lines.get("seat") or 0.15)
    paint = {"color": COLORS_FASCIA()}
    if s.get("siding"):                                     # มินิมอล ชุดที่ 4: the band under the high roof in wood
        paint = band_paint(s)
    out = []

    def board(p0, u, pts, name, what):
        bx = _Boxes(p0, u, 0.0)
        bx.prism(pts, -ft / 2, ft / 2, paint)
        L = max(q[0] for q in pts) - min(q[0] for q in pts)
        g = bx.group(f"{name} · ยาว {L:.2f} ม.", "roof", "fascia", name, "IfcCovering")
        if g is not None:
            _tag(g, "roof", "fascia", name, [("ชนิด", what), ("ความยาว", f"{L:.2f} ม."),
                                             ("ตำแหน่ง", "ช่องระหว่างหลังคาสูงกับหลังคาต่ำ"),
                                             ("รายการ BOQ", "หมวด 7 งานหลังคา · ว480 2.1.10")])
            g.ext[EXT_KEY]["len"] = round(L, 3)
            out.append(g)
        return L

    def pt(a_v, o_v):
        return (a_v, o_v) if ax == 0 else (o_v, a_v)
    u_o = (0.0, 1.0) if ax == 0 else (1.0, 0.0)            # along the boards across the slope
    u_a = (1.0, 0.0) if ax == 0 else (0.0, 1.0)
    # (1) under the high fascia, down onto the low roof's sheets
    z_e = zh(beyond, om)                                   # the eave line's height there
    z_b = z_e - fh + 0.02                                  # just inside the fascia's foot
    z_low = zl(beyond, om) + cover
    if z_b > z_low + 0.02:
        board(pt(beyond, o0), u_o, [(0.0, z_low), (o1 - o0, z_low), (o1 - o0, z_b), (0.0, z_b)],
              "เชิงชายปิดช่องหลังคา", "เชิงชายไม้สำเร็จรูป ปิดช่องระหว่างชายคาหลังสูงกับหลังคาต่ำ")
    # (2) both sides, in the verges' plane: from the low roof's sheets up to the high roof's verge board
    a0, a1 = sorted((cut, beyond))
    if beyond > cut:                                       # flush with the fascias' outer face
        a1 += ft / 2
    else:
        a0 -= ft / 2
    for ov_ in (o0, o1):
        oo = ov_ + (ft / 2 if ov_ > om else -ft / 2)
        n = 6
        lo_pts = [(a0 + (a1 - a0) * k / n, zl(a0 + (a1 - a0) * k / n, oo) + cover) for k in range(n + 1)]
        hi_pts = [(a0 + (a1 - a0) * k / n, zh(a0 + (a1 - a0) * k / n, oo) + rise - fh + 0.02)
                  for k in range(n, -1, -1)]
        pts = [(a_ - a0, z_) for a_, z_ in lo_pts + hi_pts]
        board(pt(a0, oo), u_a, pts, "ปั้นลมปิดข้างช่องหลังคา",
              "ปั้นลมไม้สำเร็จรูป ปิดข้างช่องระหว่างหลังคาสูงกับหลังคาต่ำ")
    # (3) along the step wall's line: the low roof's upper end (its rafters and purlins) out of sight,
    # from under the low soffit up to the high roof's frame
    zb3 = zl(cut, om) - seat - 0.10
    zt3 = zh(cut, om) - 0.01
    p0_, p1_ = o0, o1
    if s.get("siding"):              # the wood band closes the step over the walls: no fin out under the
        p0_, p1_ = o0 + ov, o1 - ov  # high roof's overhang (owner, 8 Dec «เส้นที่เกินมา»)
    board(pt(cut, p0_), u_o, [(0.0, zb3), (p1_ - p0_, zb3), (p1_ - p0_, zt3), (0.0, zt3)],
          "แผ่นปิดหัวหลังคาต่ำ", "เชิงชายไม้สำเร็จรูป ปิดหัวจันทัน-แปหลังคาต่ำ ตามแนวผนังต่างระดับ")
    if s.get("siding"):              # past the walls: a low fascia capping the low roof's upper end only
        paint = {"color": COLORS_FASCIA()}
        zc3 = zl(cut, om) + cover + 0.03
        for q0, q1 in ((o0, p0_), (p1_, o1)):
            if q1 - q0 > 0.05:
                board(pt(cut, q0), u_o, [(0.0, zb3), (q1 - q0, zb3), (q1 - q0, zc3), (0.0, zc3)],
                      "เชิงชายปิดหัวหลังคาต่ำ", "เชิงชายไม้สำเร็จรูป ปิดหัวหลังคาต่ำ ช่วงชายคาด้านข้าง")
    return out


def COLORS_FASCIA():
    from core.wanic_catalog import COLORS
    return COLORS["fascia"]


def roof_members(data, _lines=None, _part=None) -> tuple[list, dict]:
    """Every roof member as a painted group. A split-level roof (มินิมอล ชุด 2) is built as two roofs, each
    with its own frame and covering (``split_roof_lines``); its gutters, soffits and the step wall once."""
    s = settings_of(data)
    lines = _lines if _lines is not None else roof_lines(data)
    out, count = [], {}
    if lines is None:
        return out, count
    if _part is None and lines.get("split"):
        for label, sub in split_roof_lines(lines, s):
            gs, cs = roof_members(data, sub, "frame")
            for g in gs:
                g.name = f"{g.name} · {label}"
                tag = (g.ext or {}).get(EXT_KEY)
                if isinstance(tag, dict):
                    tag["info"] = list(tag.get("info") or []) + [["หลังคา", label]]
            out += gs
            for k_, v_ in cs.items():
                count[k_] = count.get(k_, 0) + v_
        for g in step_closures(lines, s):
            out.append(g)
            count["fascia"] = count.get("fascia", 0) + 1
        gs, cs = roof_members(data, lines, "rest")
        # the soffits are each level's own too: name them by the roof they hang under
        sof = [g for g in gs if (((g.ext or {}).get(EXT_KEY) or {}).get("kind") or "").startswith("soffit")]
        if sof:
            def zmid(g):
                vs = [v.position.z() for v in g.mesh.vertices] if getattr(g, "mesh", None) else []
                return sum(vs) / len(vs) if vs else 0.0
            zs = sorted(zmid(g) for g in sof)
            split_z = (zs[0] + zs[-1]) / 2
            for g in sof:
                g.name = f"{g.name} · {'หลังคาสูง' if zmid(g) > split_z else 'หลังคาต่ำ'}"
        out += gs
        for k_, v_ in cs.items():
            count[k_] = count.get(k_, 0) + v_
        return out, count
    full = lines
    if _part == "rest":
        lines = {k_: ([] if isinstance(v_, list) else v_) for k_, v_ in lines.items()}
        lines.pop("split", None)

    def add(g, kind):
        if g is not None:
            out.append(g)
            count[kind] = count.get(kind, 0) + 1

    names = {"ridge": "อกไก่", "hip": "ตะเฆ่สัน", "rafter": "จันทัน",
             "purlin": "แป", "post": "ดั้ง", "valley": "ตะเฆ่ราง"}
    sizes = dict(s, valley=s["hip"])
    # The lines members stop on, and how wide each is (a rafter stops at
    # the face of the hip or ridge, half its width short of the line).
    creases = ([(a, b) for a, b in lines["hip"]] +
               [(a, b) for a, b in lines["valleys"]] +
               [(a, b) for a, b in lines["ridge"]])
    widths = ([_profile_width(s["hip"])] * (len(lines["hip"]) +
                                            len(lines["valleys"])) +
              [_profile_width(s["ridge"])] * len(lines["ridge"]))
    no_width = [0.0] * len(widths)
    # a rafter runs to the ridge's centre line and meets its partner there in a plumb mitre
    rafter_widths = widths[:len(widths) - len(lines["ridge"])] + [0.0] * len(lines["ridge"])
    ties = lines.get("tie") or []

    def truss_turn(path):
        """A post or strut stands in its truss: the section's depth along
        the tie under it (in the truss plane), so the braces butt on its
        face and nothing crosses it."""
        x, y = path[0][0], path[0][1]
        for a, b in ties:
            dx, dy = b[0] - a[0], b[1] - a[1]
            L_ = math.hypot(dx, dy)
            if L_ < 1e-6:
                continue
            if abs((x - a[0]) * dy - (y - a[1]) * dx) / L_ < 0.02:
                return 90.0 if abs(dx) > abs(dy) else 0.0
        return 0.0
    # the eave end of a hip stays inside the corner of the fascia boards
    ft = float(s.get("fascia_t", 0.025)) if s.get("fascia", True) else 0.0
    hw = _profile_width(s["hip"])
    eave_z = min((p[2] for poly in lines["skin"] for p in poly), default=None)

    def hip_in(path):
        a_, b_ = path[0], path[-1]
        if eave_z is None:
            return path
        lo, hi = (a_, b_) if a_[2] <= b_[2] else (b_, a_)
        if abs(lo[2] - eave_z) > 0.02:
            return path
        Lp = math.hypot(hi[0] - lo[0], hi[1] - lo[1])
        if Lp < 0.3:
            return path
        back = ft / 2 * math.sqrt(2) + hw / 2 + 0.005
        t = back / Lp
        lo2 = tuple(lo[k] + (hi[k] - lo[k]) * t for k in range(3))
        return [lo2, hi] if a_[2] <= b_[2] else [hi, lo2]
    for kind in ("ridge", "hip", "valley", "rafter", "post"):
        fam, params = steel_lookup(sizes[kind])
        paths = lines["valleys"] if kind == "valley" else lines[kind]
        if kind == "hip":
            paths = [hip_in(p_) for p_ in paths]
        elif kind == "ridge":
            # the ridge stops short of the hips that meet at its ends: they
            # touch its end, nothing runs through (the owner)
            paths = [_ridge_short(p_, lines["hip"], _profile_width(s["hip"]),
                                  _profile_width(s["ridge"])) for p_ in paths]
        dbl = bool(s.get(f"dbl_{kind}"))
        bw = _profile_width(sizes[kind])
        for path in paths:
            L = math.dist(path[0], path[-1])
            kgm = P.weight_per_m(fam, params)
            # วางคู่: two C back to back, their webs on the member's line
            sides = [((bw / 2, 0.0), False), ((-bw / 2, 0.0), True)] if dbl else \
                [((0.0, 0.0), False)]
            for off, mir in sides:
                g = _member("roof", kind, names[kind], fam, params, path,
                            anchor="tc" if kind != "post" else "c",
                            rotation=truss_turn(path) if kind == "post" else 0.0,
                            offset=off, mirror=mir,
                            ifc="IfcMember", key=f"{names[kind]} {sizes[kind]}",
                            name=f"{names[kind]} {sizes[kind]}"
                                 f"{' (วางคู่)' if dbl else ''} · ยาว {L:.2f} ม.",
                            info=[("ชนิด", f"{names[kind]} ({frame_word(sizes[kind])})"),
                                  ("หน้าตัด", sizes[kind] + (" วางคู่ (2 ตัวประกบ)"
                                                            if dbl else " วางเดี่ยว")),
                                  ("ความยาว", f"{L:.2f} ม."),
                                  ("น้ำหนัก", f"{L * kgm:.2f} กก. ({kgm:.2f} กก./ม.)"),
                                  ("รายการ BOQ", frame_boq(sizes[kind]))])
                if kind == "hip":
                    g = cut_member(g, path, _apex_planes(path, lines, _end_planes(path, creases, no_width)))
                elif kind in ("rafter", "valley", "ridge"):
                    g = cut_member(g, path, _end_planes(
                        path, creases, rafter_widths if kind == "rafter" else no_width,
                        own=bw if kind == "rafter" else 0.0))
                elif kind == "post" and g is not None:
                    # under the ridge, and under the rafters that meet it there
                    head_to_rafter(g, path, lines["skin"], lift_of(s) / math.cos(
                        math.radians(float(s["pitch"]))), cap=max(path[0][2], path[-1][2]))
                add(g, kind)
    for kind, key, label, why in (
            ("wallplate", "wallplate", "อะเส",
             "อะเสเหล็กบนคานรัดรอบ รับจันทัน (ยึดเพลทฝังในคาน ค.ส.ล.)"),
            ("tiebeam", "tiebeam", "ขื่อ",
             "ขื่อเหล็กพาดจากอะเสถึงอะเส ดั้งตั้งกลางขื่อ (โครงถักมาตรฐาน)"),
            ("rbeam", "tiebeam", "คานรับดั้ง",
             "คานรับดั้งวางบนขื่อตามแนวอกไก่ ดั้งทุกตัวตั้งบนคานนี้"),
            ("strut", "strut", "ตุ๊กตา",
             "ตุ๊กตาเหล็กจากขื่อขึ้นรับจันทันกลางช่วง (โครงถักแบบดั้งกลาง)"),
            ("brace", "strut", "ค้ำยัน",
             "ค้ำยันจากโคนดั้งไปหัวตุ๊กตา ถ่ายแรงจันทันลงดั้ง")):
        fam, params = steel_lookup(s[key])
        kgm = P.weight_per_m(fam, params)
        for path in lines.get({"wallplate": "plate", "tiebeam": "tie"}.get(kind, kind)) or []:
            if kind in ("strut", "brace") and not s.get("struts", True):
                continue
            L = math.dist(path[0], path[-1])
            if kind == "wallplate" and s.get("dbl_wallplate"):
                bw_ = _profile_width(s[key])
                g2 = _member("roof", kind, label, fam, params, path, anchor="tc",
                             offset=(-bw_ / 2, 0.0), mirror=True, ifc="IfcMember",
                             key=f"{label} {s[key]}", name=f"{label} {s[key]} (วางคู่) · ยาว {L:.2f} ม.",
                             info=[("ชนิด", f"{label} ({frame_word(s[key])})"),
                                   ("หน้าตัด", f"{s[key]} วางคู่ (2 ตัวประกบ)"),
                                   ("ความยาว", f"{L:.2f} ม."),
                                   ("รายการ BOQ", frame_boq(s[key], "หมวด 5 งานโครงสร้างเหล็ก"))])
                if g2 is not None:
                    add(cut_member(g2, path, mitre_planes(path, lines.get("plate") or [])), kind)
            g = _member("roof", kind, label, fam, params, path,
                        anchor="c" if kind in ("strut", "brace") else "tc",
                        rotation=truss_turn(path) if kind == "strut" else 0.0,
                        offset=(_profile_width(s[key]) / 2, 0.0)
                        if kind == "wallplate" and s.get("dbl_wallplate") else (0.0, 0.0),
                        ifc="IfcMember", key=f"{label} {s[key]}",
                        name=f"{label} {s[key]} · ยาว {L:.2f} ม.",
                        info=[("ชนิด", f"{label} ({frame_word(s[key])})"),
                              ("หน้าที่", why), ("หน้าตัด", s[key]),
                              ("ความยาว", f"{L:.2f} ม."),
                              ("น้ำหนัก", f"{L * kgm:.2f} กก. ({kgm:.2f} กก./ม.)"),
                              ("รายการ BOQ", frame_boq(s[key], "หมวด 5 งานโครงสร้างเหล็ก"))])
            if g is not None and kind == "strut":
                head_to_rafter(g, path, lines["skin"], lift_of(s) / math.cos(
                    math.radians(float(s["pitch"]))))
            elif g is not None and kind == "wallplate":
                g = cut_member(g, path, mitre_planes(path, lines.get("plate") or []))
            elif g is not None and kind == "brace":
                # butt cuts: plumb on the faces of the post and the strut
                a_, b_ = path[0], path[-1]
                dx, dy = b_[0] - a_[0], b_[1] - a_[1]
                dl = math.hypot(dx, dy) or 1.0
                n_ = (dx / dl, dy / dl)
                g = cut_member(g, path, [((a_[0], a_[1]), n_), ((b_[0], b_[1]), n_)])
            add(g, kind)
    if s.get("head_plate", True) and (lines.get("plate") or lines.get("tie")):
        for h in lines.get("heads") or []:
            add(head_plate(h[0], h[1], h[2] if len(h) > 2 else lines["z0"]), "headplate")
        for pt in plate_bolts(data, lines):
            add(plate_bolt(*pt), "headplate")
    if s.get("fish_plate", True):
        gf, _nf = fish_plates(lines, s)
        add(gf, "fishplate")
    if s.get("fish_plate", True):
        gc, _nc = post_caps(lines, s)
        add(gc, "postcap")
    fam, params = steel_lookup(s["purlin"])
    kgm = P.weight_per_m(fam, params)
    for pl in lines["purlin"]:
        L = P.path_length(pl["path"], pl["closed"])
        if not pl["closed"] and L < 0.15:
            continue                                  # a stub at a hip apex: nothing to carry
        if not pl["closed"] and len(pl["path"]) == 2:
            pl = dict(pl, path=purlin_facing(pl["path"], lines["skin"],
                                             s.get("purlin_face", "ridge")))
        # แปวางแนบเต็มหน้าจันทัน (owner, 2 Dec «วางแนบเต็มหน้าเหล็ก ตามหลักวิศวกรรม»): on a slope the purlin
        # is turned by the pitch — its flange lies flat on the rafter's top, the web square to the roof
        rot_ = float(pl.get("pitch") or s["pitch"]) if (not pl["closed"] and len(pl["path"]) == 2) else 0.0
        g = _member("roof", "purlin", "แป", fam, params, pl["path"],
                    anchor="bc", ifc="IfcMember", closed=pl["closed"], rotation=rot_,
                    key=f"แป {s['purlin']}",
                    name=f"แป {s['purlin']} · ยาว {L:.2f} ม.",
                    info=[("ชนิด", f"แป ({frame_word(s['purlin'])})" + (
                        " · ทำหน้าที่ระแนงรับกระเบื้อง" if float(s.get("purlin_sp") or 1) <= 0.35 else "")),
                          ("หน้าตัด", s["purlin"]), ("ความยาว", f"{L:.2f} ม."),
                          ("น้ำหนัก", f"{L * kgm:.2f} กก."),
                          ("รายการ BOQ", frame_boq(s["purlin"]))])
        if not pl["closed"] and len(pl["path"]) == 2:
            # แปชนกันเข้ามุม 45° (owner, 27 Nov): a purlin lies ON the hip, so it runs to the hip's
            # centre line and is cut along it — the purlins of the two slopes meet in a mitre over
            # the hip and together cover its whole top (both flanges)
            g = cut_member(g, pl["path"], _end_planes(pl["path"], creases, no_width))
        add(g, "purlin")
    if s.get("fascia", True):
        fp = dict(b=_mm(s.get("fascia_t", 0.025)), h=_mm(s.get("fascia_h", 0.20)))
        # ปั้นลมปิดหัวแป (owner, 2 Dec «สร้างเชิงชายมาปิดที่แป»): on a gable the board stands in front of the
        # purlins' ends — up by the purlin's depth over the rafters and out by half its own thickness
        cos_ = math.cos(math.radians(float(s["pitch"]))) or 1.0
        rise = _dim(s["purlin"]) / cos_
        rects_ = lines.get("rects") or []
        cx_ = (min(r[0] for r in rects_) + max(r[2] for r in rects_)) / 2 if rects_ else 0.0
        cy_ = (min(r[1] for r in rects_) + max(r[3] for r in rects_)) / 2 if rects_ else 0.0
        half_t = float(s.get("fascia_t", 0.025)) / 2

        def barge_path(p_):
            a_, b_ = p_[0], p_[-1]
            if abs(a_[0] - b_[0]) < 1e-6:
                dx_, dy_ = (half_t if a_[0] > cx_ else -half_t), 0.0
            elif abs(a_[1] - b_[1]) < 1e-6:
                dx_, dy_ = 0.0, (half_t if a_[1] > cy_ else -half_t)
            else:
                dx_ = dy_ = 0.0
            return [(q[0] + dx_, q[1] + dy_, q[2] + rise) for q in p_]
        boards = [("fascia", "เชิงชาย", "เชิงชาย + ทับเชิงชาย ไม้สำเร็จรูป", p_)
                  for p_ in lines["eave"]] + \
                 [("barge", "ปั้นลม", "ปั้นลม + ทับปั้นลม ไม้สำเร็จรูป (ปิดหัวแป)", barge_path(p_))
                  for p_ in lines["barge"]]
        # มะนิลา (owner, 2 Dec «หลังคาทรงนี้วัสดุไม่ครบ … เชิงชายด้วย»): the small gable's foot, where its
        # triangle stands on the hipped end, closed by a board in front of the gable like its rakes
        foot_fp = dict(b=fp["b"], h=_mm(0.10))
        for tri in (lines.get("gable") or []) if s.get("roof") == "manila" else []:
            if len(tri) >= 3:
                boards.append(("fascia", "เชิงชายตีนจั่ว", "เชิงชายตีนจั่ว ไม้สำเร็จรูป (ปิดตีนจั่วมะนิลา)",
                               barge_path([tri[0], tri[1]])))
        # เชิงชายด้านล่างเท่ากัน (owner 18 Dec «ปรับเชิงชายให้ด้านล่างเท่ากัน»): the rake board stands up by the
        # purlin's depth, so it is that much deeper (square to the slope) — its foot meets the eave fascia's bottom
        barge_fp = dict(b=fp["b"], h=_mm(_dim(s["purlin"]) + float(s.get("fascia_h", 0.20)) * cos_))
        for kind, label, what, path in boards:
            L = math.dist(path[0], path[-1])
            g = _member("roof", kind, label, "rect",
                        foot_fp if label == "เชิงชายตีนจั่ว" else (barge_fp if kind == "barge" else fp), path,
                        anchor="tc", ifc="IfcMember", key=label,
                        name=f"{label} · ยาว {L:.2f} ม.",
                        info=[("ชนิด", what), ("ความยาว", f"{L:.2f} ม."),
                              ("มุม", "ตัดเฉียงชนมุม (บากมุม 45°)"),
                              ("รายการ BOQ", "หมวด 7 งานหลังคา · ว480 2.1.10")])
            planes_ = mitre_planes(path, [b[3] for b in boards])
            if kind == "barge":
                planes_ = _barge_end_planes(path, planes_, lines, half_t)
            add(cut_member(g, path, planes_), kind)
    from core.wanic_catalog import COLORS, roof_tile, tile_color
    _tc, tile = roof_tile(s)
    tcolor = tile_color(s)
    for g in out:
        k = ((g.ext or {}).get(EXT_KEY) or {}).get("kind")
        if k in ("fascia", "barge"):
            g.material = {"color": COLORS["fascia"]}
    lift = float(params.get("H", params.get("D", params.get("A", 80)))) / 1000.0
    if lines.get("gable"):
        # the small gables of a มะนิลา closed with boards (ปิดหน้าจั่ว)
        g = roof_skin(lines["gable"], 0.0)
        if g is not None:
            g.material = {"color": (0.93, 0.92, 0.88), "mat": "ปิดหน้าจั่ว"}
            add(_tag(g, "roof", "gable", "ปิดหน้าจั่ว",
                     [("ชนิด", "ปิดหน้าจั่วหลังคามะนิลา (ไม้ฝาสำเร็จรูป)")]), "gable")
    if s.get("skin") and lines["skin"]:
        g = roof_skin(lines["skin"], lift)
        if g is not None:
            g.material = {"color": tuple(c * 0.55 for c in tcolor),
                          "mat": "แผ่นรองหลังคา"}
            add(_tag(g, "roof", "skin", "หลังคา"), "skin")
        if s.get("tiles_3d", True):
            add(roof_tiles(lines, s, lift + 0.01), "tiles")
        for path in lines["valleys"]:
            add(valley_gutter(path, lines["skin"], lift + 0.004), "gutter")
    if s.get("caps", True) and s.get("skin"):
        # Ridge and hip caps (ครอบสัน / ครอบตะเข้สัน) and, on a gable, the
        # verge caps (ครอบข้าง) — laid piece by piece at the maker's
        # effective length, each lapping the one below — and the special
        # pieces where they end or meet (หางมน ปิดจั่ว สามทาง สี่ทาง).
        amp = tile["wave"][2]
        up = lift + amp + 0.02
        each = float(tile.get("cap") or 0.33)
        # The hip caps run on past the eave corner by ``hip_cap_out``
        # (10 cm in plan, set in the settings) so the end piece (หางมน)
        # sits clear beyond the fascia, the way a tiler finishes a hip.
        out_ = float(s.get("hip_cap_out", 0.10))
        hips = []
        for a_, b_ in lines["hip"]:
            lo, hi = (a_, b_) if a_[2] <= b_[2] else (b_, a_)
            L2 = math.hypot(hi[0] - lo[0], hi[1] - lo[1])
            t = -out_ / L2 if L2 > 1e-6 else 0.0
            lo2 = tuple(lo[i] + (hi[i] - lo[i]) * t for i in range(3))
            hips.append([lo2, hi] if a_[2] <= b_[2] else [hi, lo2])
        cap_lines = dict(lines, hip=hips)
        if s.get("roof") == "shed":
            # a lean-to has no ridge: its high edge and sloping sides take
            # the side cap (ครอบข้าง / ครอบชายบน) — an L folded over the edge
            for path in lines["ridge"] + high_eaves(lines) + lines["barge"]:
                add(cap_edge(path, lines["skin"], tcolor, up,
                             float(tile.get("verge") or each)), "cap")
        else:
            mitres = cap_mitres(cap_lines)
            for kind, paths, name, piece in (
                    ("ridge", lines["ridge"], "ครอบสัน", each),
                    ("hip", cap_lines["hip"], "ครอบตะเข้สัน", each),
                    ("barge", lines["barge"], "ครอบข้าง",
                     float(tile.get("verge") or each))):
                for path in paths:
                    mm = mitres + (verge_mitres(cap_lines) if kind == "barge" else [])
                    add(cap_pieces(path, 0.13, tcolor, name, up, piece,
                                   [m for m in mm if any(math.dist(m[0], q) < 0.05 for q in (path[0], path[-1]))]),
                        "cap")
            for kind, pt, name in cap_specials(cap_lines):
                # an end piece (ปิดชาย / หางมน / ปิดจั่ว) closes its own cap along that cap's line, the size
                # of its last piece (owner, 3 Dec «ให้วัสดุถูกที่สวยงาม ปลายๆ ทุกอัน»); only a meeting of
                # several caps (สองทาง สามทาง สี่ทาง) takes the round dome over the joint
                line = _end_line(cap_lines, kind, pt)
                g_ = (cap_end(pt, line, 0.13 * 1.07, tcolor, name, up) if line is not None
                      else cap_dome(pt, 0.15, tcolor, name, up, kind))
                add(g_, "cap")
    if _part == "frame":
        return out, count
    lines = full
    if s.get("gutters", True) and lines["eave"]:
        for g, kind in gutter_members(data, lines, s):
            add(g, kind)
    if s.get("soffit", True):
        for g in soffit_members(data, lines, s):
            add(g, ((g.ext or {}).get(EXT_KEY) or {}).get("kind", "soffit"))
    clads = gable_cladding(lines, s) if s.get("gable_clad", True) else []
    for cl in clads:
        cl["slats"] = slat_gable(cl, lines, s)
    for cl in clads:
        cl["prof"] = _board_minus_low(cl, clads)
        for g_ in cladding_members(cl):
            add(g_, ((g_.ext or {}).get(EXT_KEY) or {}).get("kind", "gable_board"))
    for g_ in glass_members(data, lines):
        add(g_, "gable_glass")
    for inf in ([] if clads else gable_infill(data, lines)):
        add(infill_member(inf, siding=bool(s.get("siding")), s=s), "infill")
    for st_ in ([] if clads else gable_studs(data, lines)):
        # เสาเอ็นเหล็กกล่อง (owner, 30 Nov): a square steel tube welded on the column-head plate,
        # up to the rafters — its size checked in the calculation (wind on the gable wall)
        a_ = st_["a"]
        add(_member("roof", "band", "เสาเอ็นเหล็กกล่อง", "box",
                    dict(H=a_ * 1000, B=a_ * 1000, t=st_["t"] * 1000),
                    [(st_["x"], st_["y"], st_["z0"]), (st_["x"], st_["y"], st_["zt"])], ifc="IfcColumn",
                    name=f"เสาเอ็น{stud_wall(data)} {st_['name']} สูง {st_['zt'] - st_['z0']:.2f} ม.",
                    info=[("ชนิด", f"เสาเอ็นเหล็กกล่อง {st_['name']} เชื่อมติดเพลทหัวเสา ทาสีกันสนิม"),
                          ("น้ำหนัก", f"{st_['kg_m']:.2f} กก./ม.")]), "band")
    return out, count


def _prism(mesh, quad, thick, attrs):
    """A thin plate: the quad ``quad`` (4 QVector3D, any order round) and
    its copy moved by ``thick`` (a QVector3D), closed round the sides."""
    top = list(quad)
    bot = [p + thick for p in quad]
    from PySide6.QtGui import QVector3D
    n = QVector3D.crossProduct(top[1] - top[0], top[2] - top[0])
    if QVector3D.dotProduct(n, thick) > 0:
        top = top[::-1]
        bot = bot[::-1]
    faces = [top, bot[::-1]]
    for i in range(4):
        j = (i + 1) % 4
        faces.append([top[i], bot[i], bot[j], top[j]][::-1])
    for f_ in faces:
        f = mesh.add_face(f_)
        if f is not None and attrs:
            f.attrs.update(attrs)


def cap_edge(path, skins, color, lift, piece=0.30):
    """ครอบข้าง (side cap) along a lean-to's high edge or a verge: a flap
    lying on the roof 0.15 m in from the edge, folded down 0.12 m over the
    fascia/barge, laid in pieces of ``piece`` m."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    a = QVector3D(*path[0])
    b = QVector3D(*path[-1])
    t = b - a
    L = t.length()
    if L < 0.05:
        return None
    tn = t.normalized()
    w = QVector3D(-tn.y(), tn.x(), 0.0)
    if w.length() < 1e-6:
        return None
    w = w.normalized()
    mid = (a + b) * 0.5
    zin = skin_z(mid.x() + w.x() * 0.3, mid.y() + w.y() * 0.3, skins)
    zout = skin_z(mid.x() - w.x() * 0.3, mid.y() - w.y() * 0.3, skins)
    if zin is None and zout is not None:
        w = -w
        zin = zout
    if zin is None:
        return None
    slope = (zin - skin_z(mid.x(), mid.y(), skins) if skin_z(mid.x(), mid.y(), skins) is not None
             else 0.0) / 0.3
    # sits clearly on top of the tiles' crests: a 0.20 m flap over the
    # roof, a rounded bead along the edge, a 0.18 m drop over the fascia
    up = QVector3D(0, 0, lift + 0.015)
    a2, b2 = a + up, b + up
    fw_ = 0.20
    fl = QVector3D(w.x() * fw_, w.y() * fw_, slope * fw_)
    out = QVector3D(-w.x() * 0.012, -w.y() * 0.012, 0.0)
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    n = max(1, int(math.ceil(L / max(piece, 0.05) - 1e-9)))
    th = QVector3D(0, 0, 0.012)
    for k in range(n):
        p0 = a2 + t * (k / n)
        p1 = a2 + t * ((k + 1) / n)
        lap = 0.006 if k % 2 else 0.0
        _prism(mesh, [p0, p1, p1 + fl, p0 + fl], th + QVector3D(0, 0, lap), attrs)
        _prism(mesh, [p0 + out, p1 + out, p1 + out + QVector3D(0, 0, -0.18),
                      p0 + out + QVector3D(0, 0, -0.18)],
               QVector3D(-w.x() * 0.012, -w.y() * 0.012, 0.0), attrs)
        # the rounded bead (จมูกครอบ) along the edge
        bead = QVector3D(0, 0, 0.035)
        _prism(mesh, [p0 + out, p1 + out, p1 + out + bead, p0 + out + bead],
               QVector3D(w.x() * 0.05, w.y() * 0.05, 0.0), attrs)
    _ = b2
    g = Group(mesh, name=f"ครอบข้าง · {n} แผ่น ยาว {L:.2f} ม.")
    g.ifc = {"class": "IfcCovering", "name": "ครอบข้าง"}
    return _tag(g, "roof", "cap", "ครอบข้าง",
                [("ชนิด", "ครอบข้าง (ครอบชายบน/ครอบปั้นลม) หลังคาเพิง"),
                 ("ความยาว", f"{L:.2f} ม."), ("จำนวน", f"{n} แผ่น"),
                 ("รายการ BOQ", "ครอบหลังคา (หลักเกณฑ์ 4.2 ข้อ 1.2 เผื่อ 3%)")])


def gutter_runs(lines, s):
    """[(a, b, outward (nx, ny))] — the eaves that take a gutter (2-D plan
    ends, the eave height) with the side the water falls off."""
    out = []
    for path in lines["eave"]:
        a, b = path[0], path[-1]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 0.3:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        n = (-uy, ux)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        zi = skin_z(mx + n[0] * 0.3, my + n[1] * 0.3, lines["skin"])
        zo = skin_z(mx - n[0] * 0.3, my - n[1] * 0.3, lines["skin"])
        if zi is not None and zo is not None:
            continue                                   # between two roofs
        if zi is not None:
            n = (-n[0], -n[1])                         # the roof is on the left
        z_in = zi if zi is not None else zo
        if z_in is None or z_in < a[2] + 0.02:
            continue                                   # a high edge: nothing runs off it
        out.append((a, b, n))
    return out


def high_eaves(lines):
    """The eave lines the roof falls away from (a lean-to's top edge)."""
    out = []
    for path in lines["eave"]:
        a, b = path[0], path[-1]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 0.3:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        zs = [skin_z(mx - uy * 0.3 * k, my + ux * 0.3 * k, lines["skin"]) for k in (1, -1)]
        zs = [z for z in zs if z is not None]
        if zs and max(zs) < a[2] - 0.02:
            out.append(path)
    return out


GUTTER_SPAN = 12.0                     # one downspout drains up to ~12 m of gutter


def _downspout_picks(runs, ends, joined) -> dict:
    """{run index: [t along the run]} — the downspouts of every chain of joined gutters: one per
    ``GUTTER_SPAN`` m of the chain, at its free ends first, then at its corners spread evenly
    (on a column, out of the way), never two at one corner."""
    n_ = len(runs)
    Ls = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b, _n in runs]
    seen, chains = set(), []
    for i0 in range(n_):
        if i0 in seen:
            continue
        stack, comp = [i0], []
        while stack:
            i = stack.pop()
            if i in seen:
                continue
            seen.add(i)
            comp.append(i)
            a, b, _n = runs[i]
            for p_ in (a, b):
                for j, _e in ends.get((round(p_[0], 2), round(p_[1], 2)), []):
                    if j not in seen:
                        stack.append(j)
        chains.append(comp)
    out: dict = {}
    for comp in chains:
        total = sum(Ls[i] for i in comp)
        k = max(1, int(math.ceil(total / GUTTER_SPAN - 1e-9)))
        free = [(i, e) for i in comp for e in (0, 1) if (i, e) not in joined]
        corners = [(i, 0) for i in comp if (i, 0) in joined]          # each corner once (a run's start)
        cand = free + corners
        chosen = []
        if free:
            chosen += free[:min(k, len(free))]
        rest = k - len(chosen)
        if rest > 0 and corners:
            step = max(len(corners) // rest, 1)
            for c in corners[::step]:
                if len(chosen) >= k:
                    break
                if c not in chosen:
                    chosen.append(c)
        if not chosen and cand:
            chosen = cand[:1]
        for i, e in chosen:
            out.setdefault(i, []).append(0.15 if e == 0 else Ls[i] - 0.15)
    return out


def downspout_count(runs) -> int:
    """How many downspouts the gutters drain through (the same picks the 3-D places)."""
    ends = {}
    for i_, (a, b, _n) in enumerate(runs):
        ends.setdefault((round(a[0], 2), round(a[1], 2)), []).append((i_, 0))
        ends.setdefault((round(b[0], 2), round(b[1], 2)), []).append((i_, 1))
    joined = {(i_, e_) for lst in ends.values() if len(lst) >= 2 for i_, e_ in lst}
    return sum(len(v) for v in _downspout_picks(runs, ends, joined).values())


def gutter_members(data, lines, s):
    """รางน้ำชายคา and ท่อลงน้ำ (งวงช้าง): a gutter hung on the fascia
    along every eave, and a downspout from each end of a run (and every
    ~10 m) — a swan-neck back to the wall, down the column face, and a
    shoe onto the walkway."""
    from core import wanic_mep as M
    runs = gutter_runs(lines, s)
    if not runs:
        return []
    gl = -floor_lift(s)
    ov = float(s.get("overhang", 0.6))
    E = elements(data)
    half = float(E["lib"]["C1"]["b"]) / 2
    rooms = E["floors"][0]["rooms"]
    white = {"color": (0.92, 0.92, 0.90)}
    gutters = []
    total = 0.0
    spouts = []
    # the owner (30 Nov): «รางรับน้ำฝนให้เชื่อมติดต่อกัน เพื่อลดตัวระบายน้ำ» — runs meeting at a
    # corner are one gutter (they overlap round the corner, no end caps there) and a whole chain
    # drains through one downspout per GUTTER_SPAN m, at its corners / ends
    def _key(p_):
        return (round(p_[0], 2), round(p_[1], 2))
    ends = {}
    for i_, (a, b, _n) in enumerate(runs):
        ends.setdefault(_key(a), []).append((i_, 0))
        ends.setdefault(_key(b), []).append((i_, 1))
    joined = {(i_, e_) for lst in ends.values() if len(lst) >= 2 for i_, e_ in lst}
    picks = _downspout_picks(runs, ends, joined)
    for ri, (a, b, n) in enumerate(runs):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        total += L
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        g = _Boxes((a[0], a[1]), u, 0.0)
        sg = 1.0 if (-u[1] * n[0] + u[0] * n[1]) > 0 else -1.0     # n on the left?
        ze = a[2] - 0.02
        j0, j1 = (ri, 0) in joined, (ri, 1) in joined
        s0, s1 = (-0.17 if j0 else 0.0), (L + 0.17 if j1 else L)     # round the corner, overlapping
        d0, d1 = sorted((sg * 0.02, sg * 0.17))
        g.box(s0, s1, d0, d1, ze - 0.15, ze - 0.14, white)              # bottom
        e0, e1 = sorted((sg * 0.02, sg * 0.028))
        g.box(0.0, L, e0, e1, ze - 0.15, ze - 0.02, white)              # back (on the fascia)
        f0, f1 = sorted((sg * 0.162, sg * 0.17))
        g.box(s0, s1, f0, f1, ze - 0.15, ze - 0.04, white)              # lip
        for s_, jn in ((s0, j0), (s1 - 0.006, j1)):
            if not jn:
                g.box(s_, s_ + 0.006, d0, d1, ze - 0.15, ze - 0.04, white)  # an end cap: only a free end
        gg = g.group(f"รางน้ำชายคา · ยาว {L:.2f} ม.", "roof", "eave_gutter", "รางน้ำชายคา",
                     "IfcPipeSegment")
        if gg is not None:
            gg.ext[EXT_KEY]["info"] = [
                ["ชนิด", "รางน้ำชายคาไวนิล/สังกะสี 6\" แขวนตะขอทุก 0.60 ม."],
                ["ความยาว", f"{L:.2f} ม."], ["ลาด", "ลาดลงท่อลงน้ำ 1:200"],
                ["รายการ BOQ", "หมวด 7 งานหลังคา"]]
            gutters.append(gg)
        for t_ in picks.get(ri, []):
            px, py = a[0] + u[0] * t_ + n[0] * 0.095, a[1] + u[1] * t_ + n[1] * 0.095
            inward = [(-n[0], -n[1])]
            if t_ < 0.2:
                inward.append(u)
            elif t_ > L - 0.2:
                inward.append((-u[0], -u[1]))
            spouts.append(((px, py, ze - 0.15), inward))
    legs = []
    seen = []
    hangers = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    try:
        sof = soffit_parts(data, lines, s)
    except Exception:                                 # noqa: BLE001
        sof = []

    def soffit_under(x, y):
        zs = [z for cells, z in sof for c in cells
              if c[0] - 0.05 <= x <= c[2] + 0.05 and c[1] - 0.05 <= y <= c[3] + 0.05]
        return min(zs) if zs else None
    for (px, py, pz), inward in spouts:
        if any(math.hypot(px - q[0], py - q[1]) < 0.8 for q in seen):
            continue
        seen.append((px, py))
        back = max(ov - half - 0.06 + 0.095, 0.0)
        wx, wy = px, py
        for ix, iy in inward:
            tx, ty = wx + ix * back, wy + iy * back
            if room_at(rooms, tx, ty) is None:
                wx, wy = tx, ty
        # owner 18 Dec «ปรับปรุงท่อรับน้ำฝนใหม่ ตามแนวเส้นสีแดง โดยมีอุปกรณ์ยึดกับโครงหลังคา»: down from the
        # outlet to just under the soffit, level back to the wall under it, then down the wall — no diagonal
        zs_ = soffit_under(px, py)
        zn = min(pz - 0.10, (zs_ - 0.06) if zs_ is not None else pz - 0.10)
        zw = zn
        legs += [((px, py, pz), (px, py, zn))]
        run = math.hypot(wx - px, wy - py)
        if run > 0.03:
            legs += [((px, py, zn), (wx, wy, zw))]
            # hangers: a strap up to the roof frame every 0.60 m along the level run (and one at each end)
            n_h = max(int(run / 0.60), 1)
            top_ = (zs_ if zs_ is not None else pz) + 0.002
            for i_h in range(n_h + 1):
                t_h = min(0.06 + i_h * (run - 0.12) / max(n_h, 1), run - 0.06) if run > 0.12 else run / 2
                hx, hy = px + (wx - px) * t_h / run, py + (wy - py) * t_h / run
                hangers.box(hx - 0.012, hx + 0.012, hy - 0.012, hy + 0.012, zn + 0.035, top_, white)
        legs += [((wx, wy, zw), (wx, wy, gl + 0.20))]
        ox, oy = wx - inward[0][0] * 0.15, wy - inward[0][1] * 0.15
        legs += [((wx, wy, gl + 0.20), (ox, oy, gl + 0.08))]
    out = [(g, "eave_gutter") for g in gutters]
    g = M._pipes_group(sys_modules_B(), legs, 75.0, (0.92, 0.92, 0.90),
                       f"ท่อลงน้ำ (งวงช้าง) PVC Ø 3\" · {len(seen)} จุด", "downspout",
                       [("ชนิด", "ท่อลงน้ำ PVC Ø 3\" สีขาว คอห่าน (งวงช้าง) ยึดเสาด้วยแคลมป์ทุก 1.50 ม."),
                        ("จำนวน", f"{len(seen)} จุด"),
                        ("ปลายท่อ", "ข้องอลงทางเท้า/รางระบายน้ำ"),
                        ("รายการ BOQ", "หมวด 7 งานหลังคา")], fittings=True)
    if g is not None:
        g.ext[EXT_KEY]["part"] = "roof"
        out.append((g, "downspout"))
    gh = hangers.group(f"เหล็กแขวนท่อลงน้ำ ยึดโครงหลังคา · {len(seen)} จุด", "roof", "downspout_hanger",
                       "เหล็กแขวนท่อลงน้ำ", "IfcFastener")
    if gh is not None:
        gh.ext[EXT_KEY]["info"] = [["ชนิด", "เหล็กรัดท่อชุบสังกะสี ยึดจันทัน/โครงคร่าวฝ้าชายคาด้วยสกรู ทุก 0.60 ม."],
                                   ["รายการ BOQ", "หมวด 7 งานหลังคา (รวมในค่าติดตั้งท่อลงน้ำ)"]]
        gh.ext[EXT_KEY]["part"] = "roof"
        out.append((gh, "downspout_hanger"))
    return out


def sys_modules_B():
    import sys as _sys
    return _sys.modules[__name__]


#: เสาเอ็นเหล็กกล่อง (owner, 30 Nov): 8" where the column is at least 20 cm wide, else 6" — never
#: wider than the column's concrete section
STUD_SPACING = 2.50                     # the most between two studs along a gable panel
STUD_TUBES = ((0.20, 0.0045, '□ 200×200×4.5 มม. (8")'), (0.15, 0.0032, '□ 150×150×3.2 มม. (6")'),
              (0.10, 0.0032, '□ 100×100×3.2 มม. (4")'), (0.075, 0.0023, '□ 75×75×2.3 มม. (3")'))
STUD_MIN = 0.075                        # the narrowest the wall's blocks still sit on (the half-brick wall 7 cm)
GABLE_ROOFS = ("gable", "manila", "thai", "double", "nordic")


def stud_wall(data) -> str:
    """What the wall over the beams is called by the roof (review 28 Dec: «ผนังหน้าจั่ว» on a lean-to)."""
    r = str(settings_of(data).get("roof") or "")
    return "ผนังหน้าจั่ว" if r in GABLE_ROOFS else "ผนังปลายเพิง" if r == "shed" else "ผนังใต้หลังคา"


def stud_check(st_, wind: float, fy: float = 2450.0) -> tuple:
    """(ratio, M, Ma, P, Pa) of one stud: wind on the wall it holds, a simple span; its weight and the
    panel's down its axis (ASD, Fb 0.6Fy; a slender post ⅗ of 0.6Fy·A) — the calc book's own rule."""
    h_ = st_["zt"] - st_["z0"]
    a_, t_ = st_["a"] * 100, st_["t"] * 100
    I_ = (a_ ** 4 - (a_ - 2 * t_) ** 4) / 12.0
    S_ = I_ / (a_ / 2)
    A_ = a_ * a_ - (a_ - 2 * t_) ** 2
    M_ = float(wind) * st_["trib"] * h_ * h_ / 8.0
    Ma = 0.6 * fy * S_ / 100.0
    P_ = st_["trib"] * h_ / 2 * 180.0 + st_["kg_m"] * h_
    Pa = 0.6 * fy * A_ * 0.6
    return max(M_ / Ma if Ma else 9.9, P_ / Pa if Pa else 9.9), M_, Ma, P_, Pa


def gable_studs(data, lines=None) -> list:
    """The tie columns of the gable / under-roof walls: [{"x", "y", "z0", "zt", "a", "t", "name",
    "kg_m", "trib" (m of wall each carries)}] — at the ends of every infill panel, on the column."""
    s = settings_of(data)
    E = elements(data)
    cb = float(E["lib"].get("C1", {}).get("b", 0.20))
    fits = [x for x in STUD_TUBES if x[0] <= cb + 1e-9] or [STUD_TUBES[-1]]
    out, seen = [], []
    def z_at(prof, u):
        for (u0, z0_), (u1, z1_) in zip(prof, prof[1:]):
            if u0 - 1e-9 <= u <= u1 + 1e-9:
                return z0_ + (z1_ - z0_) * ((u - u0) / (u1 - u0) if u1 - u0 > 1e-9 else 0.0)
        return prof[-1][1]
    for inf in gable_infill(data, lines):
        Lp = math.dist(inf["p0"], inf["p1"])
        ux, uy = ((inf["p1"][0] - inf["p0"][0]) / Lp, (inf["p1"][1] - inf["p0"][1]) / Lp) if Lp > 1e-9 else (1, 0)
        k_ = max(int(math.ceil(Lp / STUD_SPACING - 1e-9)), 1)
        pts = [((inf["prof"][0][1]), inf["p0"]), (inf["prof"][-1][1], inf["p1"])]
        for i_ in range(1, k_):                       # a panel wider than 2.50 m: studs between, too
            u_ = Lp * i_ / k_
            pts.append((z_at(inf["prof"], u_), (inf["p0"][0] + ux * u_, inf["p0"][1] + uy * u_)))
        for zt, (px, py) in pts:
            if zt - inf["z0"] < 0.3:
                continue
            hit = next((q for q in out if math.hypot(px - q["_px"], py - q["_py"]) < 0.05), None)
            if hit is not None:
                hit["trib"] += Lp / 2
                continue
            if any(c_["z1"] > inf["z0"] + 0.3 and math.hypot(c_["x"] - px, c_["y"] - py) < cb / 2 + fits[0][0] / 2 + 0.10
                   for c_ in E["columns"]):
                continue                              # a column goes on up beside it: the panel ties to that (owner 20 Dec «เสาเหล็กน่าจะเกินมา»)
            # 6" as a rule; 8" for a stud over 3 m where the column is wide enough
            a_, t_, nm = fits[0] if (zt - inf["z0"] > 3.0 and len(fits) > 1) else (fits[1] if len(fits) > 1 else fits[0])
            kg_m = (4 * a_ * t_ - 4 * t_ * t_) * 7850.0
            # plumb with the column below (owner 21 Dec «ขยับให้ชิดในแนวดิ่ง ยึดเสาเป็นหลัก»): the stud's outside
            # face flush with the column's, what it is wider than the wall stays inside the roof space
            wl_ = inf.get("wall") or {}
            ox_, oy_ = wl_.get("out") or (0.0, 0.0)
            sh_ = (cb / 2 - a_ / 2 - wall_offset(E, wl_)) if wl_ else 0.0
            sx_, sy_ = px + ox_ * sh_, py + oy_ * sh_
            twin = next((q for q in out if abs(sx_ - q["x"]) < (a_ + q["a"]) / 2 - 1e-6
                         and abs(sy_ - q["y"]) < (a_ + q["a"]) / 2 - 1e-6), None)
            if twin is not None:                      # two walls meet at a corner: one stud (owner 25 Dec «เหล็กซ้อนกัน ให้มี 1 อัน»)
                twin["trib"] += Lp / k_
                twin["zt"] = max(twin["zt"], zt - 0.02)
                continue
            out.append({"x": sx_, "y": sy_, "_px": px, "_py": py,
                        "z0": inf["z0"] + HEAD_PLATE["t"], "zt": zt - 0.02, "a": a_, "t": t_,
                        "name": nm, "kg_m": kg_m, "trib": Lp / k_, "_o": (ox_, oy_)})
    # by the force (review 28 Dec: a 6" tube for M 24 kg-m where it takes 1,323): the lightest tube that
    # passes, never wider than the column, never under STUD_MIN
    try:
        from core import wanic_calc as C_
        b_ = C_.basis(data)
        wind, fy = float(b_["wind"]), float(b_.get("fy_steel") or 2450.0)
    except Exception:                                  # noqa: BLE001 — no basis: the rule of thumb stays
        wind = None
    if wind is not None:
        light = sorted((x for x in fits if x[0] >= STUD_MIN - 1e-9), key=lambda x: x[0])
        for q in out:
            for a_, t_, nm in light:
                trial = dict(q, a=a_, t=t_, kg_m=(4 * a_ * t_ - 4 * t_ * t_) * 7850.0)
                if stud_check(trial, wind, fy)[0] <= 1.0 or (a_, t_, nm) == light[-1]:
                    sh_ = (q["a"] - a_) / 2           # the outside face stays flush with the column
                    ox_, oy_ = q.get("_o") or (0.0, 0.0)
                    q.update(a=a_, t=t_, name=nm, kg_m=trial["kg_m"], x=q["x"] + ox_ * sh_, y=q["y"] + oy_ * sh_)
                    break
    for q in out:
        q.pop("_px", None)
        q.pop("_py", None)
        q.pop("_o", None)
    return out


def _level_edge_along(skins, p0, p1, near=0.35, overlap=0.30) -> bool:
    """A level edge of a roof facet runs along the wall p0–p1 (within ``near`` of its line, over at least
    ``overlap`` of its length)."""
    L = math.dist(p0, p1)
    if L < 1e-9:
        return False
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    for poly in skins:
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            if abs(a[2] - b[2]) > 0.02:
                continue
            ex, ey = b[0] - a[0], b[1] - a[1]
            el = math.hypot(ex, ey)
            if el < overlap or abs(ex * uy - ey * ux) > 0.02 * el:
                continue                              # not parallel to the wall
            if abs((a[0] - p0[0]) * uy - (a[1] - p0[1]) * ux) > near:
                continue                              # too far from the wall's line
            ta = (a[0] - p0[0]) * ux + (a[1] - p0[1]) * uy
            tb = (b[0] - p0[0]) * ux + (b[1] - p0[1]) * uy
            if min(max(ta, tb), L) - max(min(ta, tb), 0.0) >= min(overlap, L * 0.5):
                return True
    return False


def gable_infill(data, lines=None) -> list:
    """The brick walls between the top ring beam and the roof where the
    roof rises over an outside wall — a gable end (หน้าจั่ว), the high
    side and the two sloping sides of a เพิงหมาแหงน: [{"p0", "p1" (the
    wall's centre line), "z0", "prof": [(dist, z top)…], "t", "area"}].
    The top follows the underside of the rafters, any pitch."""
    lines = lines if lines is not None else roof_lines(data)
    if not lines or not lines.get("skin"):
        return []
    E = elements(data)
    s = E["settings"]
    if not s.get("walls", True) or not E["n"] or roof_raise(s) > 0:
        return []                                     # over a roof slab the space under the roof is open
    k = E["n"] - 1
    z0 = E["n"] * E["H"]
    cosp = math.cos(math.radians(float(s["pitch"]))) or 1.0
    under = _dim(s["rafter"]) / cosp + 0.01
    sp = wall_spec(s, True)
    out = []
    z_top = z0

    def upper_over(f, mx, my):
        """A room of the floor above stands over this point (its wall goes on up: no roof here)."""
        if f + 1 >= E["n"]:
            return False
        return any(float(r["x"]) - 1e-6 <= mx <= float(r["x"]) + float(r["w"]) + 1e-6 and
                   float(r["y"]) - 1e-6 <= my <= float(r["y"]) + float(r["d"]) + 1e-6
                   for r in E["floors"][f + 1]["rooms"])
    canopied = []
    if int(s.get("minimal") or 0) == 4 and E["floors"]:
        from core import wanic_minimal as MN
        canopied = [r for r in E["floors"][0]["rooms"] if MN.is_canopied(r)] if k == 0 else []
    for wl in E["walls"]:
        if wl["L"] < 0.3:
            continue
        f_ = wl["floor"]
        if f_ != k:
            # a lower part with its own roof (two buildings joined, owner 5 Dec): its outside walls are
            # closed up to that roof's rafters the same, where no floor stands over them
            mx_, my_ = (wl["p0"][0] + wl["p1"][0]) / 2, (wl["p0"][1] + wl["p1"][1]) / 2
            if not wl.get("exterior") or upper_over(f_, mx_, my_):
                continue
        z0 = (f_ + 1) * E["H"]
        p0, p1, L = wl["p0"], wl["p1"], wl["L"]
        ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
        sp_ = lines.get("split")
        on_cut = bool(sp_) and abs(p0[sp_[0]] - sp_[1]) < 1e-4 and abs(p1[sp_[0]] - sp_[1]) < 1e-4
        if not wl.get("exterior") and not on_cut and canopied:
            # มินิมอล ชุดที่ 4: the porch / car port under its own canopy — the house wall behind it is an
            # outside wall up to the roof (owner, 8 Dec: no looking into the roof space over the porch)
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            if any(float(r["x"]) - 1e-6 <= mx + sg * uy * 0.1 <= float(r["x"]) + float(r["w"]) + 1e-6 and
                   float(r["y"]) - 1e-6 <= my - sg * ux * 0.1 <= float(r["y"]) + float(r["d"]) + 1e-6
                   for r in canopied for sg in (1.0, -1.0)):
                on_cut = True
        if not wl.get("exterior") and not on_cut:
            # an inside wall only where two roofs meet at a step (the
            # high side of one shed over the other): close the step
            mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
            zs = [skin_z(mx - uy * d, my + ux * d, lines["skin"]) for d in (0.6, 0.3, -0.3, -0.6)]
            if any(z_ is None for z_ in zs):
                continue
            # each side's surface carried to the wall line: a step, not a slope
            za, zb = 2 * zs[1] - zs[0], 2 * zs[2] - zs[3]
            if abs(za - zb) < 0.15:
                continue
            # … and a step has one side well below the roof right over the wall: a wall just off a ridge
            # (the far points on the other slope) is no step (owner, 17 Dec «ยังมีวัสดุ ที่เกินมา» — a brick
            # wall and its posts stood in the roof space along the ridge of a hip roof)
            zc = skin_z(mx, my, lines["skin"])
            if zc is not None and min(za, zb) > zc - 0.10:
                continue
            # … and a step has a level roof edge along the wall (the low roof's high side or the high roof's
            # eave): where one wing's ridge runs into the other's slope (a T) the roof is one surface, the roof
            # space one space, and no wall goes up there
            if not _level_edge_along(lines["skin"], p0, p1):
                continue
        off = wall_offset(E, wl)
        ox, oy = wl.get("out") or (0.0, 0.0)
        c0 = (p0[0] + ox * off, p0[1] + oy * off)
        n_ = max(int(L / 0.05), 2)
        prof = []
        for i in range(n_ + 1):
            a = L * i / n_
            # an outside wall under a split roof: the roof right over it (the low one where the high one only
            # overhangs it — owner, 8 Dec «เส้นที่เกินมา»), never up past the low roof to the high one
            low_ = f_ != k or (bool(sp_) and not on_cut and bool(wl.get("exterior")))
            zz = skin_z(c0[0] + ux * a, c0[1] + uy * a, lines["skin"], z0 if low_ else None)
            prof.append((a, (zz - under) if zz is not None else z0))
        if low_ and len(prof) > 2:
            # a lean-to stops short of the taller storey's wall (SHED_BUTT): at the wall's end there only the
            # high roof is overhead — the low wall still stops under its own roof, carried on from beside it
            zs_ = sorted(zt for _a, zt in prof)
            mid_ = zs_[len(zs_) // 2]
            ok_ = [i for i, (_a, zt) in enumerate(prof) if zt <= mid_ + 1.5]
            if ok_:
                prof = [(a, zt if zt <= mid_ + 1.5 else prof[min(ok_, key=lambda j: abs(j - i))][1])
                        for i, (a, zt) in enumerate(prof)]
        if max(zt - z0 for _a, zt in prof) < 0.25:
            continue
        # keep the corners of the profile only
        keep = [prof[0]]
        for i in range(1, len(prof) - 1):
            (a0, z_0), (a1, z_1), (a2, z_2) = keep[-1], prof[i], prof[i + 1]
            if abs((z_1 - z_0) * (a2 - a0) - (z_2 - z_0) * (a1 - a0)) > 1e-4:
                keep.append(prof[i])
        keep.append(prof[-1])
        keep = [(a, max(zt, z0)) for a, zt in keep]
        area = sum((b - a) * ((za - z0) + (zb - z0)) / 2
                   for (a, za), (b, zb) in zip(keep, keep[1:]))
        out.append({"p0": c0, "p1": (c0[0] + ux * L, c0[1] + uy * L), "z0": z0,
                    "prof": keep, "t": sp["T"], "area": area, "wall": wl})
    z0 = z_top
    if s.get("roof") == "shed":
        # ผนังให้เต็ม (owner, 2 Dec «เพิ่มเติมผนังให้เต็ม ด้านบน ด้านหน้า ด้านข้าง»): where the outline has no
        # wall below (a porch, a veranda) the lean-to's high side and sloping sides are closed all the
        # same, on the ring beam, up to the rafters
        rooms_k = E["floors"][k]["rooms"]
        if canopied:
            rooms_k = [r for r in rooms_k if r not in canopied] or rooms_k
        walled = [(w_["p0"], w_["p1"]) for w_ in E["walls"] if w_["floor"] == k and w_.get("exterior")]

        def covered(mx, my):
            for a_, b_ in walled:
                if abs((b_[0] - a_[0]) * (my - a_[1]) - (b_[1] - a_[1]) * (mx - a_[0])) < 1e-6 and \
                        min(a_[0], b_[0]) - 1e-6 <= mx <= max(a_[0], b_[0]) + 1e-6 and \
                        min(a_[1], b_[1]) - 1e-6 <= my <= max(a_[1], b_[1]) + 1e-6:
                    return True
            return False
        for p0, p1 in outline_segments(rooms_k):
            L = math.dist(p0, p1)
            if L < 0.3 or covered((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2):
                continue
            ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
            n_ = max(int(L / 0.05), 2)
            prof = []
            for i in range(n_ + 1):
                a = L * i / n_
                zz = skin_z(p0[0] + ux * a, p0[1] + uy * a, lines["skin"])
                prof.append((a, (zz - under) if zz is not None else z0))
            if max(zt - z0 for _a, zt in prof) < 0.25:
                continue
            keep = [prof[0]]
            for i in range(1, len(prof) - 1):
                (a0, z_0), (a1, z_1), (a2, z_2) = keep[-1], prof[i], prof[i + 1]
                if abs((z_1 - z_0) * (a2 - a0) - (z_2 - z_0) * (a1 - a0)) > 1e-4:
                    keep.append(prof[i])
            keep.append(prof[-1])
            keep = [(a, max(zt, z0)) for a, zt in keep]
            area = sum((b - a) * ((za - z0) + (zb - z0)) / 2 for (a, za), (b, zb) in zip(keep, keep[1:]))
            out.append({"p0": p0, "p1": p1, "z0": z0, "prof": keep, "t": sp["T"], "area": area,
                        "wall": None, "open_side": True})
    # the same wall found twice (behind a porch and on a step): once only — no doubled faces
    seen, uniq = set(), []
    for inf in out:
        key = (tuple(sorted((tuple(round(v, 4) for v in inf["p0"]), tuple(round(v, 4) for v in inf["p1"])))),
               round(inf["z0"], 4))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(inf)
    return uniq


#: the gable board and its frame (owner, 2 Dec «แผ่นวัสดุกันน้ำมาปิดพร้อมโครง»)
CLAD_BOARD = "แผ่นไฟเบอร์ซีเมนต์ (สมาร์ทบอร์ด) หนา 10 มม. ทาสีกันน้ำ"
CLAD_T = 0.010
CLAD_FRAME = (0.025, 0.050, 0.0012)          # เหล็กกล่อง 1"×2" × 1.2 มม.
CLAD_SP = 0.60


def gable_cladding(lines, s) -> list:
    """Each gable end of the roof closed with a board just inside its barge boards: [{"p0", "p1" (the base,
    the foot of each rake), "zb", "apex" (along, z), "in" (unit, into the building), "area", "studs":
    [((x, y, z0), (x, y, z1))], "runner": ((x, y, z), (x, y, z))}] — the board's top under the rafters."""
    if not lines or not lines.get("barge"):
        return []
    cos_ = math.cos(math.radians(float(s["pitch"]))) or 1.0
    under = _dim(s["rafter"]) / cos_ + 0.01
    rects_ = lines.get("rects") or []
    cx_ = (min(r[0] for r in rects_) + max(r[2] for r in rects_)) / 2 if rects_ else 0.0
    cy_ = (min(r[1] for r in rects_) + max(r[3] for r in rects_)) / 2 if rects_ else 0.0
    bars = [p_ for p_ in lines["barge"] if len(p_) >= 2]
    z_floor = min(q[2] for p_ in bars for q in p_) - under if bars else 0.0      # the eave's height, under the rafters
    used, out = set(), []
    for i, a_ in enumerate(bars):
        if i in used:
            continue
        top_a = max(a_, key=lambda q: q[2])
        for j in range(i + 1, len(bars)):
            if j in used:
                continue
            b_ = bars[j]
            top_b = max(b_, key=lambda q: q[2])
            if math.dist(top_a, top_b) > 0.02:
                continue
            fa, fb = min(a_, key=lambda q: q[2]), min(b_, key=lambda q: q[2])
            # a rake cut short where it runs into another roof (an L / T, จั่วซ้อน) still closes its gable
            # (owner, 2 Dec «ให้มีแผ่นกันน้ำปิดด้วยพร้อมโครงยึด ทั้งด้านหน้าและหลัง»): carried on down its
            # own line to the lower foot's height, the board fills the whole triangle
            if abs(fa[2] - fb[2]) > 0.05:
                lo_, hi_ = (fa, fb) if fa[2] < fb[2] else (fb, fa)
                top_ = top_a
                dz = top_[2] - hi_[2]
                if dz < 0.05:
                    continue
                t_ = (top_[2] - lo_[2]) / dz
                ext = (top_[0] + (hi_[0] - top_[0]) * t_, top_[1] + (hi_[1] - top_[1]) * t_, lo_[2])
                if hi_ is fa:
                    fa = ext
                else:
                    fb = ext
            used |= {i, j}
            L = math.dist(fa[:2], fb[:2])
            if L < 0.5:
                break
            ux, uy = (fb[0] - fa[0]) / L, (fb[1] - fa[1]) / L
            nx, ny = -uy, ux
            if (cx_ - fa[0]) * nx + (cy_ - fa[1]) * ny < 0:
                nx, ny = -nx, -ny
            inset = 0.03                                      # behind the barge board
            p0 = (fa[0] + nx * inset, fa[1] + ny * inset)
            p1 = (fb[0] + nx * inset, fb[1] + ny * inset)
            zb = fa[2] - under
            a_ap = ((top_a[0] - fa[0]) * ux + (top_a[1] - fa[1]) * uy)
            zt = top_a[2] - under
            if zt - zb < 0.3:
                break
            studs = []
            n_ = max(int(L / CLAD_SP), 1)
            fw = CLAD_FRAME[1] + 0.004                  # the tube's depth lies across the board: wholly behind it
            for k in range(1, n_):
                t = L * k / n_
                ztop = zb + (zt - zb) * (t / a_ap if t <= a_ap else (L - t) / (L - a_ap))
                if ztop - zb > 0.15:
                    x_, y_ = p0[0] + ux * t + nx * (CLAD_T / 2 + fw / 2), p0[1] + uy * t + ny * (CLAD_T / 2 + fw / 2)
                    studs.append(((x_, y_, zb + 0.05), (x_, y_, ztop - 0.02)))
            rx0 = (p0[0] + nx * (CLAD_T / 2 + fw / 2), p0[1] + ny * (CLAD_T / 2 + fw / 2))
            runner = ((rx0[0], rx0[1], zb), (rx0[0] + ux * L, rx0[1] + uy * L, zb))
            board = {"p0": p0, "p1": p1, "zb": zb, "apex": (a_ap, zt), "in": (nx, ny), "L": L,
                     "area": L * (zt - zb) / 2, "studs": studs, "runner": runner}
            low = _board_down_to_roofs(board, lines, under, z_floor)
            out.append(low or board)
            break
    return out


def _skin_z(poly, x, y):
    """The height of the planar roof skin ``poly`` [(x, y, z)…] over (x, y), or None outside it."""
    from shapely.geometry import Point, Polygon
    if len(poly) < 3 or not Polygon([(q[0], q[1]) for q in poly]).buffer(1e-6).contains(Point(x, y)):
        return None
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = poly[0], poly[1], poly[2]
    ax, ay, az = x1 - x0, y1 - y0, z1 - z0
    bx, by, bz = x2 - x0, y2 - y0, z2 - z0
    nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    if abs(nz) < 1e-9:
        return None
    return z0 - (nx * (x - x0) + ny * (y - y0)) / nz


def _board_down_to_roofs(cl, lines, under, z_floor):
    """A gable whose rakes stop on lower roofs in front of it (owner 30 Dec «ยังปิดไม่หมด»: the main gable over the
    entry between two low front gables was boarded only above the higher of their ridges, the rest left open):
    the board carried down its rakes to the eave and cut along the roofs below it, so it closes everything that
    shows. None when the gable needs no more."""
    ax, zt = cl["apex"]
    L, zb = cl["L"], cl["zb"]
    if zb - z_floor < 0.15 or ax <= 0 or ax >= L:
        return None
    (p0x, p0y), (p1x, p1y) = cl["p0"], cl["p1"]
    ux, uy = (p1x - p0x) / L, (p1y - p0y) / L
    kl, kr = (zt - zb) / ax, (zt - zb) / (L - ax)          # the rakes' fall per metre
    a0 = ax - (zt - z_floor) / kl                          # the rakes carried down to the eave's height
    a1 = ax + (zt - z_floor) / kr
    skins = lines.get("skin") or []

    def top(a):
        return zt - kl * (ax - a) if a <= ax else zt - kr * (a - ax)

    def bottom(a):
        # just in front of the board: the lower roofs' skins stop at their valley on the gable's face
        x, y = p0x + ux * a - cl["in"][0] * 0.15, p0y + uy * a - cl["in"][1] * 0.15
        lo = z_floor
        for sk in skins:
            z = _skin_z(sk, x, y)
            if z is not None and z < top(a) + under - 0.05:          # another roof in front, below the rake
                lo = max(lo, z - under)
        return min(lo, top(a))
    n = max(int((a1 - a0) / 0.10), 8)
    aa = [a0 + (a1 - a0) * k / n for k in range(n + 1)]
    bot = [bottom(a) for a in aa]
    keep = [(a, b) for a, b in zip(aa, bot) if top(a) - b > 0.02]
    if not keep or max(top(a) - b for a, b in keep) < 0.05:
        return None
    if min(b for _a, b in keep) > zb - 0.05:                # nothing below the old board's base shows
        return None
    a_lo, a_hi = keep[0][0], keep[-1][0]
    prof = [(a, top(a)) for a in [a_lo, ax, a_hi] if a_lo - 1e-9 <= a <= a_hi + 1e-9]
    prof = sorted(set(prof)) + [(a, b) for a, b in reversed(keep)]
    from shapely.geometry import Polygon
    poly = Polygon(prof).buffer(0)
    if poly.is_empty:
        return None
    zb2 = min(b for _a, b in keep)
    shift = a_lo
    q0 = (p0x + ux * shift, p0y + uy * shift)
    q1 = (p0x + ux * a_hi, p0y + uy * a_hi)
    L2 = a_hi - a_lo
    studs = []
    nin = cl["in"]
    fw = CLAD_FRAME[1] + 0.004
    for k in range(1, max(int(L2 / CLAD_SP), 1)):
        a = a_lo + L2 * k / max(int(L2 / CLAD_SP), 1)
        b = bottom(a)
        if top(a) - b > 0.15:
            x_, y_ = p0x + ux * a + nin[0] * (CLAD_T / 2 + fw / 2), p0y + uy * a + nin[1] * (CLAD_T / 2 + fw / 2)
            studs.append(((x_, y_, b + 0.05), (x_, y_, top(a) - 0.02)))
    r0 = (q0[0] + nin[0] * (CLAD_T / 2 + fw / 2), q0[1] + nin[1] * (CLAD_T / 2 + fw / 2))
    return {"p0": q0, "p1": q1, "zb": zb2, "apex": (ax - shift, zt), "in": nin, "L": L2, "area": poly.area,
            "studs": studs, "runner": ((r0[0], r0[1], zb2), (r0[0] + ux * L2, r0[1] + uy * L2, zb2)),
            "prof": [(a - shift, z) for a, z in prof]}


CLAD_SLAT = "ระแนงไม้สำเร็จรูปลายไม้ (ไฟเบอร์ซีเมนต์) ติดตั้งแนวตั้ง บนแผ่นไฟเบอร์ซีเมนต์ 10 มม."


def slat_gable(cl, lines, s):
    """GW (27 Dec): the front gable's board is the slat wall of the bedroom under it, run on up — (name, colour)
    of the kit's wood, else None."""
    if str((s or {}).get("facade_kit") or "") != "GW":
        return None
    mx, my = (cl["p0"][0] + cl["p1"][0]) / 2, (cl["p0"][1] + cl["p1"][1]) / 2
    for r in lines.get("front_rects") or []:
        if not (r[0] - 1e-6 <= mx <= r[2] + 1e-6 or r[1] - 1e-6 <= my <= r[3] + 1e-6):
            continue
        # its board lies on the front rect's outer line (its own gable end), not on the main gable
        if min(abs(my - r[1]), abs(my - r[3]), abs(mx - r[0]), abs(mx - r[2])) < float(s["overhang"]) + 0.2 and \
                cl["L"] < max(r[2] - r[0], r[3] - r[1]) + 2 * float(s["overhang"]) + 0.3 and \
                cl["L"] < min(r[2] - r[0], r[3] - r[1]) + 2 * float(s["overhang"]) + 0.3:
            from core import wanic_minimal as MN
            return MN.kit_of(s)["wood"]
    return None


def _board_minus_low(cl, clads):
    """GW: the main gable's board with the low front gable in front of it cut away (it is hidden there, and the
    picture's painter would show it over the low gable) — the profile [(a, z)…] along the board, or None."""
    lows = [c for c in clads if c.get("slats") and c is not cl]
    if cl.get("slats") or not lows:
        return None
    (x0, y0), (x1, y1) = cl["p0"], cl["p1"]
    if abs(y1 - y0) > 1e-6:
        return None
    from shapely.geometry import Polygon
    xa, L = min(x0, x1), cl["L"]
    main = Polygon([(0.0, cl["zb"]), cl["apex"], (L, cl["zb"])])
    cut = main
    for lo in lows:
        (lx0, ly0), (lx1, _ly1) = lo["p0"], lo["p1"]
        if abs(ly0 - y0) > 1.5:
            continue
        la = min(lx0, lx1) - xa
        ax_, az_ = lo["apex"]
        tri = Polygon([(la - 0.05, cl["zb"] - 0.5), (la - 0.05, lo["zb"]), (la + ax_, az_ + 0.25),
                       (la + lo["L"] + 0.05, lo["zb"]), (la + lo["L"] + 0.05, cl["zb"] - 0.5)])
        cut = cut.difference(tri)
    if cut.is_empty or cut.geom_type != "Polygon" or cut.area < 0.05:
        return None
    pts = list(cut.exterior.coords)[:-1]
    a0 = x0 - xa                            # the profile measured from p0, as the board's
    return [((a - a0) if x1 >= x0 else (a0 - a), z) for a, z in pts]


def gable_glass(data, lines=None) -> list:
    """GW (27 Dec): the triangular window in the main gable over the porch, its slope under the barge (the
    pictures) — [{"p0", "u", "pts" [(a, z)…] in the board's plane, "y" (the board's line), "area", "panes"}]."""
    s = settings_of(data)
    if str(s.get("facade_kit") or "") != "GW":
        return []
    lines = lines if lines is not None else roof_lines(data)
    fr = lines.get("front_rects") or []
    out = []
    for cl in gable_cladding(lines, s):
        if slat_gable(cl, lines, s) or not fr:
            continue
        (x0, y0), (x1, y1) = cl["p0"], cl["p1"]
        if abs(y1 - y0) > 1e-6 or y0 > min(r[1] for r in fr) + 1.0:      # the front board of the main gable
            continue
        ax, az = cl["apex"]
        xa = min(x0, x1)
        L = cl["L"]
        # the free part of the board left of the low gable: from the low gable's eave in to its far side
        lo_ = min(r[0] for r in fr) - float(s["overhang"]) - xa
        hi_ = max(r[2] for r in fr) + float(s["overhang"]) - xa
        left = lo_ > L - hi_
        a_end = min(ax, lo_) - 0.25 if left else max(ax, hi_) + 0.25
        a_out = 0.9 if left else L - 0.9
        zb = cl["zb"] + 0.35

        def roof_z(a):
            return cl["zb"] + (az - cl["zb"]) * (a / ax if a <= ax else (L - a) / (L - ax))
        z_end = roof_z(a_end) - 0.30
        z_out = roof_z(a_out) - 0.30
        if z_end - zb < 0.5 or abs(a_end - a_out) < 1.0:
            continue
        pts = [(a_out, zb), (a_end, zb), (a_end, z_end), (a_out, max(z_out, zb + 0.05))]
        area = abs(a_end - a_out) * ((z_end - zb) + (max(z_out, zb + 0.05) - zb)) / 2
        out.append({"p0": (xa, y0), "u": (1.0, 0.0), "pts": pts, "area": area, "panes": 3})
    return out


GLASS_TEXT = "ช่องแสงหน้าจั่วรูปสามเหลี่ยม กระจกใสติดตาย 6 มม. กรอบอลูมิเนียมสีดำ แบ่ง 3 ช่อง"


def glass_members(data, lines=None) -> list:
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    out = []
    for gw in gable_glass(data, lines):
        (xa, y), pts = gw["p0"], gw["pts"]
        mesh = Mesh()
        f_ = [QVector3D(xa + a, y - 0.03, z) for a, z in pts]
        b_ = [QVector3D(xa + a, y + 0.01, z) for a, z in pts]
        mesh.add_face(f_)
        mesh.add_face(b_[::-1])
        for i in range(len(pts)):
            j = (i + 1) % len(pts)
            mesh.add_face([f_[i], b_[i], b_[j], f_[j]])
        g = Group(mesh, name="ช่องแสงหน้าจั่ว กระจกสามเหลี่ยม")
        g.material = {"color": (0.22, 0.24, 0.27), "mat": "กระจกใส กรอบอลูมิเนียมดำ"}
        g.ifc = {"class": "IfcWindow", "name": "ช่องแสงหน้าจั่ว"}
        out.append(_tag(g, "roof", "gable_glass", "ช่องแสงหน้าจั่ว",
                        [("ชนิด", GLASS_TEXT), ("พื้นที่", f"{gw['area']:.2f} ตร.ม."), ("รายการ BOQ", "หมวด 7 งานหลังคา")]))
    return out


def cladding_members(cl) -> list:
    """The board (a thin prism of the triangle) and its frame of 1"×2" steel tubes."""
    p0, p1, apex = cl["p0"], cl["p1"], cl["apex"]
    ux, uy = (p1[0] - p0[0]) / cl["L"], (p1[1] - p0[1]) / cl["L"]
    prof = cl.get("prof") or [(0.0, cl["zb"]), apex, (cl["L"], cl["zb"])]
    if -uy * cl["in"][0] + ux * cl["in"][1] > 0:            # the board's front face looks out (as a wall's)
        p0, p1, apex = p1, p0, (cl["L"] - apex[0], apex[1])
        prof = [(cl["L"] - a, z) for a, z in prof][::-1]
    inf = {"p0": p0, "p1": p1, "z0": cl["zb"], "prof": [(0.0, cl["zb"]), apex, (cl["L"], cl["zb"])],
           "t": CLAD_T, "area": cl["area"]}
    if cl.get("prof"):
        from shapely.geometry import Polygon
        from shapely.geometry.polygon import orient
        inf["poly"] = list(orient(Polygon(prof), sign=-1.0).exterior.coords)[:-1]
    g = infill_member(inf)
    sl = cl.get("slats")
    g.name = "แผ่นปิดหน้าจั่วระแนงไม้" if sl else "แผ่นปิดหน้าจั่ว"
    g.ifc = {"class": "IfcPlate", "name": "แผ่นปิดหน้าจั่ว"}
    g.material = ({"color": sl[1], "mat": f"ระแนงไม้สำเร็จรูป{sl[0]}"} if sl else
                  {"color": (0.90, 0.88, 0.82), "mat": "แผ่นไฟเบอร์ซีเมนต์"})
    g = _tag(g, "roof", "gable_board", "แผ่นปิดหน้าจั่ว",
             [("ชนิด", CLAD_SLAT if sl else CLAD_BOARD), ("พื้นที่", f"{cl['area']:.2f} ตร.ม."),
              ("โครง", 'เหล็กกล่อง 1"×2" × 1.2 มม. @0.60 ม. ทาสีกันสนิม'),
              ("รายการ BOQ", "หมวด 7 งานหลังคา")])
    out = [g]
    fw, fh, ft = CLAD_FRAME
    for a_, b_ in cl["studs"] + [cl["runner"]]:
        m = _member("roof", "gable_frame", "โครงปิดหน้าจั่ว", "box", dict(H=fh * 1000, B=fw * 1000, t=ft * 1000),
                    [a_, b_], ifc="IfcMember", name="โครงเหล็กกล่องปิดหน้าจั่ว 1\"×2\"",
                    info=[("ชนิด", 'เหล็กกล่อง 1"×2" × 1.2 มม. ทาสีกันสนิม')])
        if m is not None:
            out.append(m)
    return out


def cladding_quantities(data) -> dict:
    """{"area" board m², "frame_m", "frame_kg"} — what the 3-D builds, for the BOQ."""
    s = settings_of(data)
    if not s.get("gable_clad", True):
        return {"area": 0.0, "frame_m": 0.0, "frame_kg": 0.0}
    cl = gable_cladding(roof_lines(data), s)
    fw, fh, ft = CLAD_FRAME
    m = sum(math.dist(a_, b_) for c in cl for a_, b_ in c["studs"] + [c["runner"]])
    kg_m = (2 * (fw + fh) * ft - 4 * ft * ft) * 7850
    return {"area": sum(c["area"] for c in cl), "frame_m": m, "frame_kg": m * kg_m}


def infill_member(inf, siding=False, s=None):
    """One gable/shed infill wall as a closed prism, tagged a wall (``siding``: clad in wood-look boards,
    มินิมอล ชุดที่ 4)."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    (x0, y0), (x1, y1) = inf["p0"], inf["p1"]
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    nx, ny = -uy, ux
    t = inf["t"] / 2
    if siding:                       # the boards on their battens cover the steel tie columns (owner, 8 Dec)
        t = max(t, 0.085)
    z0 = inf["z0"]
    prof = [(a, z0) for a in (inf["prof"][-1][0], inf["prof"][0][0])]
    outline = [(a, z) for a, z in inf["prof"] if True]
    # the face polygon: along the top, back along the bottom
    face = list(inf["poly"]) if inf.get("poly") else outline + prof
    face = [p for i, p in enumerate(face) if i == 0 or
            abs(p[0] - face[i - 1][0]) + abs(p[1] - face[i - 1][1]) > 1e-6]

    def P3(a, z, d):
        return QVector3D(x0 + ux * a + nx * d, y0 + uy * a + ny * d, z)
    mesh = Mesh()
    front = [P3(a, z, t) for a, z in face]
    back = [P3(a, z, -t) for a, z in face]
    mesh.add_face(front[::-1])
    mesh.add_face(back)
    m = len(face)
    for i in range(m):
        j = (i + 1) % m
        mesh.add_face([front[i], front[j], back[j], back[i]])
    g = Group(mesh, name="ผนังก่ออิฐปิดหน้าจั่ว/ใต้หลังคา" + (" กรุไม้ฝาลายไม้" if siding else ""))
    g.ifc = {"class": "IfcWall", "name": "ผนังก่ออิฐปิดหน้าจั่ว"}
    g.material = (band_paint(s or {}) if siding else
                  {"color": (0.93, 0.91, 0.86), "mat": "ผนังฉาบปูนทาสี"})
    return _tag(g, "roof", "infill", "ผนังปิดหน้าจั่ว",
                [("ชนิด", "ผนังก่ออิฐฉาบปูนปิดหน้าจั่ว / ใต้หลังคา (ก่อจากคานบนถึงใต้จันทัน)"),
                 ("พื้นที่", f"{inf['area']:.2f} ตร.ม."),
                 ("ความหนารวม", f"{inf['t'] * 100:g} ซม."),
                 ("หมายเหตุ", "ทำเสาเอ็น/ทับหลังตามแนวลาดทุก 2.5 ม. ตามมาตรฐานงานก่อ")])


# ---------------------------------------------------------------------------
# The covering as tiles you can see, and the cap pieces
# ---------------------------------------------------------------------------

def _wave(kind, period, amp, u):
    t = (u / period) % 1.0
    if kind == "trap":                              # metal-sheet ribs
        if t < 0.10:
            f = 1.0
        elif t < 0.20:
            f = 1.0 - (t - 0.10) / 0.10
        elif t < 0.90:
            f = 0.0
        else:
            f = (t - 0.90) / 0.10
        return amp * f
    f = 0.5 - 0.5 * math.cos(2 * math.pi * t)
    if kind == "s":                                 # Spanish S: pan + roll
        f += 0.18 * math.sin(4 * math.pi * t)
    return amp * f


def _convex_pieces(poly) -> list:
    """A CCW 2-D polygon as convex pieces: itself when convex, else its ear-clipped triangles merged
    back while they stay convex (an L / T roof's plane has a reflex corner at the valley — clipping the
    tiles by it as if it were convex lost whole triangles of tiles, owner 2 Dec)."""
    def cross(o, a_, b_):
        return (a_[0] - o[0]) * (b_[1] - o[1]) - (a_[1] - o[1]) * (b_[0] - o[0])

    def convex(pl):
        n_ = len(pl)
        return all(cross(pl[i], pl[(i + 1) % n_], pl[(i + 2) % n_]) >= -1e-9 for i in range(n_))
    pts = [p for i, p in enumerate(poly) if math.dist(p, poly[i - 1]) > 1e-9]
    if len(pts) < 3 or convex(pts):
        return [pts]
    idx = list(range(len(pts)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10 * len(pts):
        guard += 1
        m = len(idx)
        for j in range(m):
            i0, i1, i2 = idx[j - 1], idx[j], idx[(j + 1) % m]
            a_, b_, c_ = pts[i0], pts[i1], pts[i2]
            if cross(a_, b_, c_) <= 1e-12:
                continue
            if any(cross(a_, b_, pts[q]) >= -1e-12 and cross(b_, c_, pts[q]) >= -1e-12
                   and cross(c_, a_, pts[q]) >= -1e-12 for q in idx if q not in (i0, i1, i2)):
                continue
            tris.append([i0, i1, i2])
            idx.pop(j)
            break
        else:
            break
    if len(idx) == 3:
        tris.append(list(idx))
    # merge neighbours sharing an edge while the union stays convex (fewer seams in the tiles)
    pieces = [list(t) for t in tris]
    merged = True
    while merged:
        merged = False
        for i in range(len(pieces)):
            for j in range(i + 1, len(pieces)):
                A, Bq = pieces[i], pieces[j]
                for k in range(len(A)):
                    u_, v_ = A[k], A[(k + 1) % len(A)]
                    if any(Bq[t] == v_ and Bq[(t + 1) % len(Bq)] == u_ for t in range(len(Bq))):
                        t = next(t for t in range(len(Bq)) if Bq[t] == v_)
                        rest = [Bq[(t + 2 + r) % len(Bq)] for r in range(len(Bq) - 2)]
                        U = A[:k + 1] + rest + A[k + 1:]
                        if convex([pts[q] for q in U]):
                            pieces[i] = U
                            pieces.pop(j)
                            merged = True
                        break
                if merged:
                    break
            if merged:
                break
    return [[pts[q] for q in pc] for pc in pieces]


def _clip2(cell, poly):
    """Sutherland–Hodgman: a 2D polygon clipped by a convex one (CCW)."""
    out = cell
    n = len(poly)
    for k in range(n):
        if not out:
            break
        (ax, ay), (bx, by) = poly[k], poly[(k + 1) % n]

        def inside(p):
            return (bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax) >= -1e-12
        src, out = out, []
        for i in range(len(src)):
            p, q = src[i], src[(i + 1) % len(src)]
            ip, iq = inside(p), inside(q)
            if ip:
                out.append(p)
            if ip != iq:
                dx, dy = q[0] - p[0], q[1] - p[1]
                ex, ey = bx - ax, by - ay
                den = ex * dy - ey * dx
                if abs(den) > 1e-15:
                    t = (ex * (ay - p[1]) - ey * (ax - p[0])) / den
                    out.append((p[0] + dx * t, p[1] + dy * t))
    clean = []
    for p in out:
        if not clean or abs(p[0] - clean[-1][0]) + abs(p[1] - clean[-1][1]) \
                > 1e-9:
            clean.append(p)
    while len(clean) > 1 and abs(clean[0][0] - clean[-1][0]) + \
            abs(clean[0][1] - clean[-1][1]) <= 1e-9:
        clean.pop()
    return clean


def roof_tiles(lines, s, lift):
    """The covering as rows of tiles (or sheets) following the chosen
    profile, laid on every visible piece of the roof — one painted group.
    Pure display: the takeoff bills the flat covering's area."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    from core.wanic_catalog import roof_tile, tile_color
    _code, tile = roof_tile(s)
    kind, period, amp, course, step = tile["wave"]
    color = tile_color(s)
    pitch = math.radians(float(s["pitch"]))
    sin_p = math.sin(pitch) or 1.0
    eave_z = min((p[2] for poly in lines["skin"] for p in poly),
                 default=0.0)
    cw = max(period / 6.0, 0.03)
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    for poly in lines["skin"]:
        if len(poly) < 3:
            continue
        a3 = [QVector3D(*p) for p in poly]
        nrm = QVector3D.crossProduct(a3[1] - a3[0], a3[2] - a3[0])
        if nrm.length() < 1e-12:
            continue
        nrm = nrm.normalized()
        if nrm.z() < 0:
            nrm = -nrm
        u = QVector3D(-nrm.y(), nrm.x(), 0.0)
        if u.length() < 1e-9:
            continue
        u = u.normalized()
        v = QVector3D.crossProduct(nrm, u).normalized()
        if v.z() < 0:
            u, v = -u, -v
        ref = a3[0]
        uu0 = QVector3D.dotProduct(ref, u)
        # this plane's own slope (a ปีกนก is gentler than the main roof): its rise ÷ its length
        sin_p = math.sqrt(max(1.0 - nrm.z() ** 2, 0.0)) or 1.0
        vr0 = (ref.z() - eave_z) / sin_p

        def to2(p):
            return (QVector3D.dotProduct(p, u),
                    (p.z() - eave_z) / sin_p)

        def to3(uu, vr, off):
            return ref + u * (uu - uu0) + v * (vr - vr0) + nrm * off
        p2 = [to2(p) for p in a3]
        # CCW in (u, v)
        area2 = sum(p2[i][0] * p2[(i + 1) % len(p2)][1] -
                    p2[(i + 1) % len(p2)][0] * p2[i][1]
                    for i in range(len(p2)))
        if area2 < 0:
            p2 = p2[::-1]
        umin, umax = min(p[0] for p in p2), max(p[0] for p in p2)
        vmin, vmax = min(p[1] for p in p2), max(p[1] for p in p2)
        rows = []
        if course > 0:
            k0 = int(math.floor(vmin / course))
            k = k0
            while k * course < vmax:
                rows.append((max(k * course, vmin),
                             min((k + 1) * course, vmax), k))
                k += 1
        else:
            rows.append((vmin, vmax, 0))

        def off(uu, vr, k):
            o = lift + _wave(kind, period, amp, uu)
            if course > 0 and step > 0:
                o += step * (1.0 - (vr - k * course) / course)
            return o
        c0 = int(math.floor(umin / cw))
        c1 = int(math.ceil(umax / cw))
        pieces = _convex_pieces(p2)
        cells = []
        for va, vb, k in rows:
            for c in range(c0, c1):
                ua, ub = c * cw, (c + 1) * cw
                for pc in pieces:
                    cell = _clip2([(ua, va), (ub, va), (ub, vb), (ua, vb)], pc)
                    if len(cell) >= 3:
                        cells.append((va, vb, k, cell))
        for va, vb, k, cell in cells:
            if True:
                f = mesh.add_face([to3(x, y, off(x, y, k)) for x, y in cell])
                if f is not None:
                    f.attrs.update(attrs)
                # The lip where this course laps over the one below.
                if course > 0 and step > 0 and abs(va - k * course) < 1e-9 \
                        and k * course > vmin + 1e-6:
                    bot = [p for p in cell if abs(p[1] - va) < 1e-9]
                    if len(bot) >= 2:
                        (xa, _), (xb, _) = sorted(bot)[0], sorted(bot)[-1]
                        if xb - xa > 1e-4:
                            hi = step
                            lo_a = off(xa, va, k) - hi
                            lo_b = off(xb, va, k) - hi
                            g = mesh.add_face([
                                to3(xa, va, lo_a), to3(xb, va, lo_b),
                                to3(xb, va, off(xb, va, k)),
                                to3(xa, va, off(xa, va, k))])
                            if g is not None:
                                g.attrs.update(attrs)
    if not mesh.faces:
        return None
    g = Group(mesh, name=f"กระเบื้องหลังคา — {tile['name']}")
    g.ifc = {"class": "IfcCovering", "name": tile["name"]}
    return _tag(g, "roof", "tiles", tile["name"])


def cap_barrel(path, radius, color, name, lift):
    """A half-round cap (ครอบสันโค้ง) along a ridge, hip or verge."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    a = QVector3D(*path[0])
    b = QVector3D(*path[1])
    t = b - a
    if t.length() < 0.05:
        return None
    t = t.normalized()
    side = QVector3D.crossProduct(t, QVector3D(0, 0, 1))
    if side.length() < 1e-9:
        return None
    side = side.normalized()
    up = QVector3D.crossProduct(side, t).normalized()
    if up.z() < 0:
        up = -up
    a = a + up * lift
    b = b + up * lift
    n = 8
    ring = [side * (radius * math.cos(math.pi * k / n)) +
            up * (radius * 0.75 * math.sin(math.pi * k / n))
            for k in range(n + 1)]
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    for k in range(n):
        f = mesh.add_face([a + ring[k], b + ring[k], b + ring[k + 1],
                           a + ring[k + 1]])
        if f is not None:
            f.attrs.update(attrs)
    for end in (a, b):
        f = mesh.add_face([end + r for r in ring])
        if f is not None:
            f.attrs.update(attrs)
    g = Group(mesh, name=name)
    g.ifc = {"class": "IfcCovering", "name": name}
    return _tag(g, "roof", "cap", name)


def _barrel(mesh, a, b, side, up, r0, r1, attrs, n=8, close=(True, True), cut=(None, None)):
    """A half-round from ``a`` (radius r0) to ``b`` (r1) into ``mesh``; ``cut`` (point, normal) planes
    the ring at ``a`` / ``b`` is slid onto along the barrel's axis (a mitre)."""
    from PySide6.QtGui import QVector3D
    ax_ = b - a
    ax_ = ax_.normalized() if ax_.length() > 1e-9 else ax_

    def ring(c, r, pl):
        pts = [c + side * (r * math.cos(math.pi * k / n)) +
               up * (r * 0.75 * math.sin(math.pi * k / n)) for k in range(n + 1)]
        if pl is None:
            return pts
        p0, nn = pl
        den = QVector3D.dotProduct(ax_, nn)
        if abs(den) < 1e-6:
            return pts
        return [v + ax_ * (QVector3D.dotProduct(p0 - v, nn) / den) for v in pts]
    ra, rb = ring(a, r0, cut[0]), ring(b, r1, cut[1])
    for k in range(n):
        f = mesh.add_face([ra[k], rb[k], rb[k + 1], ra[k + 1]])
        if f is not None:
            f.attrs.update(attrs)
    for end, rr in ((ra, close[0]), (rb, close[1])):
        if rr:
            f = mesh.add_face(list(end))
            if f is not None:
                f.attrs.update(attrs)


def _frame_of(path):
    from PySide6.QtGui import QVector3D
    a = QVector3D(*path[0])
    b = QVector3D(*path[-1])
    t = b - a
    if t.length() < 0.05:
        return None
    t = t.normalized()
    side = QVector3D.crossProduct(t, QVector3D(0, 0, 1))
    if side.length() < 1e-9:
        return None
    side = side.normalized()
    up = QVector3D.crossProduct(side, t).normalized()
    if up.z() < 0:
        up = -up
    return a, b, t, side, up


def cap_pieces(path, radius, color, name, lift, piece=0.33, mitres=()):
    """Ridge / hip / verge caps laid piece by piece: each piece
    ``piece`` m long (the maker's effective length), its lower end a
    little wider where it laps over the piece below. ``mitres``: (point,
    normal) planes — the end of the cap at that point is cut on the plane,
    so two caps meeting there close on one clean joint."""
    from core.group import Group
    from core.mesh import Mesh
    fr = _frame_of(path)
    if fr is None:
        return None
    a, b, t, side, up = fr
    if b.z() > a.z() + 1e-6:                     # lay from the low end up
        a, b, t, side = b, a, -t, -side
        up = up if up.z() >= 0 else -up
    a0_, b0_ = a, b
    a, b = a + up * lift, b + up * lift
    L = (b - a).length()
    n = max(1, int(math.ceil(L / max(piece, 0.05) - 1e-9)))
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    from PySide6.QtGui import QVector3D
    cut_a = cut_b = None
    for pt, nrm in mitres or ():
        P = QVector3D(*pt)
        N = QVector3D(*nrm)
        if (P - a0_).length() < 0.05:
            cut_a = (P + up * lift, N)
        elif (P - b0_).length() < 0.05:
            cut_b = (P + up * lift, N)
    for k in range(n):
        p0 = a + (b - a) * (k / n)
        p1 = a + (b - a) * ((k + 1) / n)
        # the lap: the low (downhill) end of a piece is the wider one
        _barrel(mesh, p1, p0, side, up, radius, radius * 1.07, attrs,
                cut=(cut_b if k == n - 1 else None, cut_a if k == 0 else None))
    if not mesh.faces:
        return None
    g = Group(mesh, name=f"{name} · {n} แผ่น ยาว {L:.2f} ม.")
    g.ifc = {"class": "IfcCovering", "name": name}
    return _tag(g, "roof", "cap", name,
                [("ชนิด", name), ("ความยาว", f"{L:.2f} ม."),
                 ("จำนวน", f"{n} แผ่น (ยาวใช้งาน {piece:.3f} ม./แผ่น)"),
                 ("รายการ BOQ", "ครอบหลังคา (หลักเกณฑ์ 4.2 ข้อ 1.2 เผื่อ 3%)")])


cap_barrel = cap_pieces            # the older name, used by older callers


def cap_mitres(lines, tol=0.05) -> list:
    """(point, normal) of the mitre where a มะนิลา verge's foot lands on its hip's top (owner, 3 Dec
    «จัดรูปให้เข้าเหลี่ยมสวยงามทุกจุด»): the plane halving the angle between the two caps, each cut on it."""
    out = []
    for a, b in lines.get("barge", []):
        lo, hi = (a, b) if a[2] <= b[2] else (b, a)
        for c, d in lines.get("hip", []):
            hlo, hhi = (c, d) if c[2] <= d[2] else (d, c)
            if math.dist(lo, hhi) > tol:
                continue
            u1 = [hlo[k] - hhi[k] for k in range(3)]        # along the hip, away from the joint
            u2 = [hi[k] - lo[k] for k in range(3)]          # along the verge, away from the joint
            n1, n2 = math.sqrt(sum(v * v for v in u1)), math.sqrt(sum(v * v for v in u2))
            if n1 < 1e-9 or n2 < 1e-9:
                continue
            nn = [u1[k] / n1 - u2[k] / n2 for k in range(3)]
            m = math.sqrt(sum(v * v for v in nn))
            if m < 1e-9:
                continue
            out.append((tuple(lo), tuple(v / m for v in nn)))
    return out


def verge_mitres(lines, tol=0.05) -> list:
    """(point, normal) where two verge caps meet at a gable's apex: each cut on the plumb plane between
    them, so they close on one joint under the ridge's end piece and no barrel end sticks out past it."""
    out, tops = [], []
    for a, b in lines.get("barge", []):
        lo, hi = (a, b) if a[2] <= b[2] else (b, a)
        tops.append((hi, lo))
    for i, (h1, l1) in enumerate(tops):
        for h2, l2 in tops[i + 1:]:
            if math.dist(h1, h2) > tol:
                continue
            u1 = [l1[k] - h1[k] for k in range(3)]
            u2 = [l2[k] - h2[k] for k in range(3)]
            n1, n2 = math.sqrt(sum(v * v for v in u1)), math.sqrt(sum(v * v for v in u2))
            if n1 < 1e-9 or n2 < 1e-9:
                continue
            nn = [u1[k] / n1 - u2[k] / n2 for k in range(3)]
            m = math.sqrt(sum(v * v for v in nn))
            if m > 1e-9:
                out.append((tuple(h1), tuple(v / m for v in nn)))
    return out


def cap_specials(lines, tol=0.05):
    """(kind, point, Thai name) of every special cap piece: the foot of a
    hip (ครอบโค้งหางมน) and of a verge (ครอบข้างปิดชาย), a ridge end at a
    gable (ครอบโค้งปิดจั่ว), and where ridges and hips meet (ครอบโค้งสองทาง
    สามทาง สี่ทาง) — the same count :func:`core.wanic_roofclip.accessories`
    bills."""
    from core.wanic_catalog import ACCESSORIES
    pts, out = [], []
    for a, b in lines.get("ridge", []):
        pts += [(a, "r"), (b, "r")]
    for a, b in lines.get("hip", []):
        lo, hi = (a, b) if a[2] <= b[2] else (b, a)
        pts.append((hi, "h"))
        out.append(("hip_end", lo, ACCESSORIES["hip_end"]))
    hip_tops = [max((a, b), key=lambda q: q[2]) for a, b in lines.get("hip", [])]
    for a, b in lines.get("barge", []):
        lo, hi = (a, b) if a[2] <= b[2] else (b, a)
        pts += [(hi, "b"), (lo, "f")]
        if not any(math.dist(lo, q) <= tol for q in hip_tops):
            # a verge foot at the eave is closed (ครอบข้างปิดชาย); on a มะนิลา the verge foot turns onto the
            # hip — one bend piece there, no end piece lying on the hip (owner, 3 Dec «จัดรูปให้เข้าเหลี่ยม»)
            out.append(("verge_end", lo, ACCESSORIES["verge_end"]))
    clusters = []
    for p, k in pts:
        for c in clusters:
            if math.dist(p, c["p"]) <= tol:
                c[k] = c.get(k, 0) + 1
                break
        else:
            clusters.append({"p": p, k: 1})
    from core.wanic_roofclip import junction
    for c in clusters:
        kind = junction(c.get("r", 0), c.get("h", 0), c.get("b", 0), c.get("f", 0))
        if kind:
            out.append((kind, c["p"], ACCESSORIES[kind]))
    return out


_END_SRC = {"verge_end": "barge", "hip_end": "hip", "gable_end": "ridge"}


def _end_line(lines, kind, pt, tol=0.05):
    """The far end of the cap line an end piece of ``kind`` closes at ``pt`` (None for a junction)."""
    for a, b in lines.get(_END_SRC.get(kind, ""), []):
        if math.dist(a, pt) <= tol:
            return b
        if math.dist(b, pt) <= tol:
            return a
    return None


def cap_end(pt, far, radius, color, name, lift, n=8, m=4):
    """The end piece that closes a half-round cap at ``pt`` (the cap runs from ``pt`` to ``far``): the
    cap's own half-round section swung round to a rounded nose pointing out along the cap — a verge's
    foot (ครอบข้างปิดชาย), a hip's tail (ครอบโค้งหางมน), a ridge's gable end (ครอบโค้งปิดจั่ว) — sitting
    on the roof exactly where the cap ends, never across it."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    fr = _frame_of([far, pt])                    # t points out, past the end
    if fr is None:
        return cap_dome(pt, radius, color, name, lift)
    _a, _b, t, side, up = fr
    c = QVector3D(*pt) + up * lift
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    rings = []
    for i in range(m + 1):
        ph = (math.pi / 2) * i / m
        rings.append([c + side * (radius * math.cos(math.pi * k / n))
                      + up * (radius * 0.75 * math.sin(math.pi * k / n) * math.cos(ph))
                      + t * (radius * 0.75 * math.sin(math.pi * k / n) * math.sin(ph))
                      for k in range(n + 1)])
    for i in range(m):
        for k in range(n):
            f = mesh.add_face([rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]])
            if f is not None:
                f.attrs.update(attrs)
    f = mesh.add_face(list(rings[m]))           # the underside, on the roof
    if f is not None:
        f.attrs.update(attrs)
    g = Group(mesh, name=name)
    g.ifc = {"class": "IfcCovering", "name": name}
    return _tag(g, "roof", "cap", name,
                [("ชนิด", name), ("จำนวน", "1 แผ่น"),
                 ("รายการ BOQ", "อุปกรณ์ครอบพิเศษ (นับตามจุดต่อ)")])


def cap_dome(pt, radius, color, name, lift, kind=""):
    """A rounded special cap (ครอบปิดหัว / หางมน / สามทาง …) at a point."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    c = QVector3D(pt[0], pt[1], pt[2] + lift)
    mesh = Mesh()
    attrs = {"color": tuple(color)}
    m, n = 12, 4
    rings = []
    for i in range(n + 1):
        phi = (math.pi / 2) * i / n
        rr = radius * math.cos(phi)
        zz = radius * 0.75 * math.sin(phi)
        rings.append([c + QVector3D(rr * math.cos(2 * math.pi * j / m),
                                    rr * math.sin(2 * math.pi * j / m), zz)
                      for j in range(m)])
    for i in range(n):
        for j in range(m):
            q = [rings[i][j], rings[i][(j + 1) % m], rings[i + 1][(j + 1) % m],
                 rings[i + 1][j]]
            if i == n - 1:
                q = q[:3]
            f = mesh.add_face(q)
            if f is not None:
                f.attrs.update(attrs)
    f = mesh.add_face(list(reversed(rings[0])))
    if f is not None:
        f.attrs.update(attrs)
    g = Group(mesh, name=name)
    g.ifc = {"class": "IfcCovering", "name": name}
    return _tag(g, "roof", "cap", name,
                [("ชนิด", name), ("จำนวน", "1 แผ่น"),
                 ("รายการ BOQ", "อุปกรณ์ครอบพิเศษ (นับตามจุดต่อ)")])


def valley_gutter(path, skin, lift, width=0.20):
    """The valley gutter (รางน้ำตะเข้สำเร็จรูป สแตนเลส): a V of sheet
    lying on the two roof faces that meet in the valley, ``width`` m each
    side, under the tiles."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    from core.wanic_roofclip import plane_of
    a = QVector3D(*path[0])
    b = QVector3D(*path[1])
    t = b - a
    if t.length() < 0.05:
        return None
    mid = (a + b) * 0.5
    faces = []
    for poly in skin:
        if len(poly) < 3:
            continue
        pl = plane_of(poly)
        if pl is None:
            continue
        z = pl[0] * mid.x() + pl[1] * mid.y() + pl[2]
        if abs(z - mid.z()) > 0.02:
            continue
        # does the polygon border the valley here?
        ok = False
        for k in range(len(poly)):
            p, q = poly[k], poly[(k + 1) % len(poly)]
            pq = QVector3D(q[0] - p[0], q[1] - p[1], q[2] - p[2])
            if pq.length() < 1e-6:
                continue
            ap = mid - QVector3D(*p)
            dist = QVector3D.crossProduct(pq.normalized(), ap).length()
            if dist < 0.03:
                ok = True
                break
        if ok:
            cx = sum(p[0] for p in poly) / len(poly)
            cy = sum(p[1] for p in poly) / len(poly)
            faces.append((pl, (cx, cy)))
    mesh = Mesh()
    attrs = {"color": (0.78, 0.80, 0.82)}
    tn = t.normalized()
    for pl, (cx, cy) in faces[:2]:
        n = QVector3D(-pl[0], -pl[1], 1.0).normalized()
        w = QVector3D.crossProduct(n, tn).normalized()
        if QVector3D.dotProduct(w, QVector3D(cx - mid.x(), cy - mid.y(), 0)) < 0:
            w = -w
        off = n * lift
        f = mesh.add_face([a + off, b + off, b + off + w * width,
                           a + off + w * width])
        if f is not None:
            f.attrs.update(attrs)
    if not mesh.faces:
        return None
    L = t.length()
    g = Group(mesh, name=f"รางน้ำตะเข้สำเร็จรูป (สแตนเลส) · ยาว {L:.2f} ม.")
    g.ifc = {"class": "IfcCovering", "name": "รางน้ำตะเข้"}
    return _tag(g, "roof", "gutter", "รางน้ำตะเข้",
                [("ชนิด", "รางน้ำตะเข้สำเร็จรูป (สแตนเลส)"),
                 ("ความยาว", f"{L:.2f} ม."),
                 ("รายการ BOQ", "รางน้ำตะเข้ + ตัดกระเบื้องตะเข้ราง")])


# ---------------------------------------------------------------------------
# Eave soffit (ฝ้าชายคา) with its frame
# ---------------------------------------------------------------------------

def soffit_parts(data, lines=None, s=None) -> list:
    """The eave soffit of every roof part (the top floor's roof, and the roof of each lower
    part with no floor over it — a separate lower building): ``[(cells, z)]``, each its plan
    rectangles between the outer face of the roof beams of the rooms standing at that height
    and the fascia, at that part's own eave level (owner, 27 Nov: «ปรับฝ้าภายนอกใหม่»)."""
    s = s or settings_of(data)
    lines = lines if lines is not None else roof_lines(data)
    if not lines or not lines.get("eave"):
        return []
    floors, _sk = stacked(data)
    lib = library_of(data)
    rb = float(lib.get("RB1", {}).get("b", 0.2)) / 2.0
    ov = float(s["overhang"])
    if ov <= rb + 0.02:
        return []
    out = []
    split = lines.get("split")
    parts = []
    for rooms, nfl in roof_zones(data):
        rects = [r for r in lines["rects"]
                 if any(r[0] - 1e-6 <= float(rm["x"]) + float(rm["w"]) / 2 <= r[2] + 1e-6 and
                        r[1] - 1e-6 <= float(rm["y"]) + float(rm["d"]) / 2 <= r[3] + 1e-6 for rm in rooms)]
        if split and nfl == max(n_ for _r, n_ in roof_zones(data)):
            # มินิมอล ชุด 2 (owner, 8 Dec «หลังแยกฝ้าภายนอกตั้งแยกกัน»): each level its own soffit at its own
            # eave, the two meeting at the cut — no strip sloping from the high eave down to the low one
            ax, cut = split
            for side in (0, 1):
                mine = [r for r in rects if ((r[ax] >= cut - 1e-6) if side else (r[ax + 2] <= cut + 1e-6))]
                if mine:
                    parts.append((rooms, nfl, mine, (ax, cut, side)))
            continue
        parts.append((rooms, nfl, rects, None))
    for rooms, nfl, rects, clip in parts:
        if rects and nfl == max(n_ for _r, n_ in roof_zones(data)) and not clip:
            rects += [tuple(r) for r in lines.get("front_rects") or []]   # under the จั่วหน้า too
        if not rects:
            continue
        taller = [rm for f in floors[nfl:] for rm in f["rooms"]] if s.get("roof") in ("shed", "gable", "hip") else []
        sides_ = [(_shed_butts(r, taller, ov) if taller else (ov, ov, ov, ov)) for r in rects]
        # a lean-to against a taller storey stops short of its wall: the soffit too (as the roof)
        eaves = [(r[0] - o[0], r[1] - o[1], r[2] + o[2], r[3] + o[3]) for r, o in zip(rects, sides_)]
        standing = [rm for f in floors[max(nfl - 1, 0):] for rm in f["rooms"]]
        from core import wanic_minimal as MN
        if MN.own_canopy(s):                           # the porch under its own canopy: soffit over its edge too
            standing = MN.roofed_rooms(standing) or standing
        if clip:
            # each level its own rooms; the low level's soffit stops at the step wall, the high
            # level's runs on under its overhang past the step (over the low roof)
            ax, cut, side = clip
            standing = [rm for rm in standing
                        if any(r[0] - 1e-6 <= float(rm["x"]) + float(rm["w"]) / 2 <= r[2] + 1e-6 and
                               r[1] - 1e-6 <= float(rm["y"]) + float(rm["d"]) / 2 <= r[3] + 1e-6
                               for r in rects)]
            def top_z(rs):
                return max((skin_z((r_[0] + r_[2]) / 2, (r_[1] + r_[3]) / 2, lines["skin"]) or 0.0
                            for r_ in rs), default=0.0)
            others = [r_ for r_ in lines["rects"] if r_ not in rects]
            # both levels stop at the step (owner, 8 Dec: the slot under the high overhang is closed by
            # fascia boards — ``step_closures`` — so no soffit hides inside it)
            if others:
                full = list(eaves)
                eaves = [tuple(cut if (k == ax + (0 if side else 2)) else v for k, v in enumerate(e))
                         for e in eaves]
                # …but only where the other level is: past its end (the inner corner of an L) this
                # level's eave runs on out to its fascia (owner, 8 Dec «ฝ้าภายนอกไม่ครบ»)
                o_ev = [(r_[0] - ov, r_[1] - ov, r_[2] + ov, r_[3] + ov) for r_ in others]
                for e in full:
                    lo_, hi_ = (e[ax], cut) if side else (cut, e[ax + 2])
                    if hi_ - lo_ < 1e-6:
                        continue
                    ext_ = list(e)
                    ext_[ax], ext_[ax + 2] = lo_, hi_
                    ext_ = tuple(ext_)
                    # the stretch of this band clear of every other-level eave box
                    a_ = 1 - ax
                    cuts_ = sorted({ext_[a_], ext_[a_ + 2]} |
                                   {v for b_ in o_ev for v in (b_[a_], b_[a_ + 2])
                                    if ext_[a_] < v < ext_[a_ + 2]})
                    for u0, u1 in zip(cuts_, cuts_[1:]):
                        um = (u0 + u1) / 2
                        if any(b_[a_] - 1e-9 <= um <= b_[a_ + 2] + 1e-9 and
                               b_[ax] < hi_ - 1e-6 and b_[ax + 2] > lo_ + 1e-6 for b_ in o_ev):
                            continue
                        piece = list(ext_)
                        piece[a_], piece[a_ + 2] = u0, u1
                        eaves.append(tuple(piece))
                # the high level's soffit on out over the low roof at the two sides, past the walls, so its
                # frame is out of sight there (owner, 8 Dec «เส้นที่เกินมา»: no fin board at the step)
                if s.get("siding") and top_z(rects) > top_z(others) + 0.05:
                    a_ = 1 - ax
                    w0 = min(r_[a_] for r_ in others)
                    w1 = max(r_[a_ + 2] for r_ in others)
                    for e in full:
                        lo_, hi_ = (cut, e[ax + 2]) if not side else (e[ax], cut)
                        if hi_ - lo_ < 1e-6:
                            continue
                        for u0, u1 in ((e[a_], min(w0, e[a_ + 2])), (max(w1, e[a_]), e[a_ + 2])):
                            if u1 - u0 > 0.05:
                                piece = list(e)
                                piece[ax], piece[ax + 2] = lo_, hi_
                                piece[a_], piece[a_ + 2] = u0, u1
                                eaves.append(tuple(piece))
        walls = [(float(rm["x"]) - rb, float(rm["y"]) - rb,
                  float(rm["x"]) + float(rm["w"]) + rb,
                  float(rm["y"]) + float(rm["d"]) + rb) for rm in standing]
        xs = sorted({round(v, 6) for b in eaves + walls for v in (b[0], b[2])})
        ys = sorted({round(v, 6) for b in eaves + walls for v in (b[1], b[3])})

        def inside(boxes, x, y):
            return any(b[0] - 1e-9 <= x <= b[2] + 1e-9 and b[1] - 1e-9 <= y <= b[3] + 1e-9
                       for b in boxes)
        cells = []
        for i_ in range(len(xs) - 1):
            for j_ in range(len(ys) - 1):
                cx, cy = (xs[i_] + xs[i_ + 1]) / 2, (ys[j_] + ys[j_ + 1]) / 2
                if inside(eaves, cx, cy) and not inside(walls, cx, cy):
                    cells.append([xs[i_], ys[j_], xs[i_ + 1], ys[j_ + 1]])

        def merge(cs, axis):
            cs = sorted(cs, key=lambda c: (c[1 - axis], c[3 - axis], c[axis]))
            res = []
            for c in cs:
                if res:
                    p_ = res[-1]
                    same = abs(p_[1 - axis] - c[1 - axis]) < 1e-9 and abs(p_[3 - axis] - c[3 - axis]) < 1e-9
                    if same and abs(p_[2 + axis] - c[axis]) < 1e-9:
                        p_[2 + axis] = c[2 + axis]
                        continue
                res.append(list(c))
            return res
        # this part's eaves: the eave lines lying on its own eave boxes
        own = [min(a[2], b[2]) for a, b in lines["eave"]
               if any(inside([(e[0] - 0.02, e[1] - 0.02, e[2] + 0.02, e[3] + 0.02) for e in eaves],
                             a[0] + (b[0] - a[0]) * f_, a[1] + (b[1] - a[1]) * f_)
                      for f_ in ((0.5,) if not clip else (0.1, 0.3, 0.5, 0.7, 0.9)))]
        # …and only an eave of a roof that is the top one there: a lower roof's eave under a higher roof's
        # overhang (DPT-400, owner 21 Dec «ฝ้าเพดานขาดจากกัน») is the lower part's, or the high soffit
        # would drop to it and run on a slope from one eave down to the other
        own_hi = [min(a[2], b[2]) for a, b in lines["eave"]
                  if min(a[2], b[2]) in own and
                  (skin_z((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, lines["skin"]) or -1e9) <= max(a[2], b[2]) + 0.30]
        own = own_hi or own
        z_e = min(own) if own else min(a[2] for a, _b in lines["eave"])
        z = z_e - float(s.get("fascia_h", 0.20) if s.get("fascia", True) else 0.0)
        # only where this part's own roof is over it (owner, 3 Dec «อาคาร 2 ชั้นลักษณะนี้ไม่ต้องมีฝ้าภายนอกในชั้น 1»):
        # along a face where the upper floor's wall goes on up there is no lower roof — and no soffit
        reach = ov * math.tan(math.radians(max(float(s["pitch"]), 5.0))) + lift_of(s) + 0.6

        # a lean-to rises from its low eave to its high eave: under it, the soffit runs all round — the
        # high side and both verges too (owner, 5 Dec «อาคารติดกัน 2 หลัง ฝ้าภายนอกไม่เต็ม»)
        z_top = (max(own) if own else z_e) if (s.get("roof") == "shed" or in_leanto(lines, eaves)) else z_e

        def covered(c):
            pts = [((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)]
            zs = [skin_z(x_, y_, lines["skin"], z_e - 0.5) for x_, y_ in pts]
            return all(v is not None and v <= z_top + reach for v in zs)
        cells = [c for c in cells if covered(c)]
        cells = merge(merge(cells, 0), 1)
        if not cells:
            continue
        out.append(([tuple(c) for c in cells], z))
    return out


def soffit_cells(data, lines=None, s=None):
    """Every soffit cell of the roof and the lowest soffit level: ``(cells, z)`` (``([], None)``
    when there is none). Pure: the BOQ bills the same area the 3D shows."""
    parts = soffit_parts(data, lines, s)
    cells = [c for cs, _z in parts for c in cs]
    if not cells:
        return [], None
    return cells, min(z for _cs, z in parts)


SOFFIT_VENT = (0.60, 0.10, 1.20)    # ช่องระบายอากาศฝ้าชายคา: long × wide (m), one every this far along the eave


def soffit_vents(cells) -> list:
    """The soffit's vent grilles (owner 21 Dec «ฝ้าภายนอกอาคาร ให้ช่องระบายอากาศด้วย»): an aluminium grille
    with insect mesh, 0.60 × 0.10 m, across the middle of every soffit band at most 1.20 m apart along the
    eave — the roof space breathes out under the eave: [(x0, y0, x1, y1)]. A band too narrow or short for
    one has none."""
    ln, wd, sp = SOFFIT_VENT
    out = []
    for x0, y0, x1, y1 in cells:
        along_x = (x1 - x0) >= (y1 - y0)
        L, W = ((x1 - x0), (y1 - y0)) if along_x else ((y1 - y0), (x1 - x0))
        if W < wd + 0.20 or L < ln + 0.30:
            continue
        n = max(int(math.floor((L - 0.30) / sp + 1e-9)), 1)
        step = L / n
        for i in range(n):
            c = step * (i + 0.5)
            if along_x:
                xc, yc = x0 + c, (y0 + y1) / 2
                out.append((xc - ln / 2, yc - wd / 2, xc + ln / 2, yc + wd / 2))
            else:
                xc, yc = (x0 + x1) / 2, y0 + c
                out.append((xc - wd / 2, yc - ln / 2, xc + wd / 2, yc + ln / 2))
    return out


def soffit_vent_count(data) -> int:
    """How many vent grilles the soffit has — the BOQ bills what the 3D shows."""
    return sum(len(soffit_vents(cs)) for cs, _z in soffit_parts(data))


def soffit_area(data) -> float:
    cells, _z = soffit_cells(data)
    return sum((c[2] - c[0]) * (c[3] - c[1]) for c in cells)


class _UnderRafters(_Boxes):
    """Boxes in plan (x, y) hung under the rafters: a box's ``z0``/``z1``
    are measured up from ``T`` below the rafters' underside at each corner,
    so every board and runner follows the slope (the lean-to's soffit
    screwed to its rafters)."""

    def __init__(self, zr, T):
        super().__init__((0.0, 0.0), (1.0, 0.0), 0.0)
        self.zr, self.T = zr, T

    def box(self, s0, s1, d0, d1, z0, z1, attrs=None):
        if s1 - s0 < 1e-4 or d1 - d0 < 1e-4 or z1 - z0 < 1e-4:
            return
        from PySide6.QtGui import QVector3D
        cx, cy = (s0 + s1) / 2, (d0 + d1) / 2
        base = {}
        for x, y in ((s0, d0), (s1, d0), (s1, d1), (s0, d1)):
            base[(x, y)] = self.zr(x + (cx - x) * 1e-3, y + (cy - y) * 1e-3) - self.T
        lo = [QVector3D(x, y, base[(x, y)] + z0) for x, y in ((s0, d0), (s1, d0), (s1, d1), (s0, d1))]
        hi = [QVector3D(x, y, base[(x, y)] + z1) for x, y in ((s0, d0), (s1, d0), (s1, d1), (s0, d1))]
        faces = [lo[::-1], hi]
        for i in range(4):
            j = (i + 1) % 4
            faces.append([lo[i], lo[j], hi[j], hi[i]])
        for f_ in faces:
            f = self.mesh.add_face(f_)
            if attrs and f is not None:
                f.attrs.update(attrs)


def soffit_members(data, lines, s):
    """The soffit boards (ระแนงไม้เทียม 0.15 ม. เว้นร่อง) and the galvanised
    steel frame above them (โครงคร่าวเหล็กชุบสังกะสี: runners across the
    eave every ``soffit_sp`` m and along both edges) — สูตรวัสดุ 5.41 — for every roof part
    at its own eave level."""
    out = []
    for cells, z in soffit_parts(data, lines, s):
        out += _soffit_part(data, lines, s, cells, z)
    return out


def in_leanto(lines, boxes) -> bool:
    """Every box (x0, y0, x1, y1) lies under a lean-to built off a taller storey's wall (``lines["leanto"]``,
    a gable / hip house's lower part): its soffit follows the slope as a shed's does."""
    lt = lines.get("leanto") or []
    if not lt or not boxes:
        return False
    return all(any(b[0] - 0.05 <= (c[0] + c[2]) / 2 <= b[2] + 0.05 and b[1] - 0.05 <= (c[1] + c[3]) / 2 <= b[3] + 0.05
                   for b in lt) for c in boxes)


def _soffit_part(data, lines, s, cells, z):
    if not cells:
        return []
    from core.wanic_catalog import COLORS  # noqa: F401  (palette parity)
    bt, plank, gap = 0.008, 0.15, 0.005
    fw, fh = 0.035, 0.024                     # ซีลาย C-line 35 × 24 มม.
    rdepth = lift_of(s)
    sloped = (s.get("roof") == "shed" or in_leanto(lines, cells)) and bool(lines.get("skin"))
    if sloped:
        # a lean-to: the soffit goes up against the rafters, along the slope
        def zr(x, y):
            v = skin_z(x, y, lines["skin"], z)
            return (v if v is not None else z + bt + 2 * fh + rdepth) - rdepth
        boards = _UnderRafters(zr, bt + 2 * fh)
        frame = _UnderRafters(zr, bt + 2 * fh)
    else:
        boards = _Boxes((0.0, 0.0), (1.0, 0.0), z)
        frame = _Boxes((0.0, 0.0), (1.0, 0.0), z)
    sp = max(float(s.get("soffit_sp") or 0.60), 0.30)
    board_paint = {"color": (0.90, 0.88, 0.83)}
    steel_paint = {"color": (0.70, 0.72, 0.74)}
    area = 0.0
    for x0, y0, x1, y1 in cells:
        area += (x1 - x0) * (y1 - y0)
        along_x = (x1 - x0) >= (y1 - y0)       # planks run along the eave
        if along_x:
            y = y0
            while y < y1 - 1e-6:
                boards.box(x0, x1, y, min(y + plank, y1), 0.0, bt, board_paint)
                y += plank + gap
            for yy in (y0, y1 - fw):
                frame.box(x0, x1, yy, yy + fw, bt, bt + fh, steel_paint)
            x = x0
            while x < x1 - 1e-6:
                frame.box(x, min(x + fw, x1), y0, y1, bt + fh, bt + 2 * fh,
                          steel_paint)
                x += sp
        else:
            x = x0
            while x < x1 - 1e-6:
                boards.box(x, min(x + plank, x1), y0, y1, 0.0, bt, board_paint)
                x += plank + gap
            for xx in (x0, x1 - fw):
                frame.box(xx, xx + fw, y0, y1, bt, bt + fh, steel_paint)
            y = y0
            while y < y1 - 1e-6:
                frame.box(x0, x1, y, min(y + fw, y1), bt + fh, bt + 2 * fh,
                          steel_paint)
                y += sp
    # the fixings: a hanger (สตัดเกลียว Ø 6 มม.) from every cross runner up
    # to the rafter above at most 1.20 ม. apart, a clip (ตัวยึด) at the
    # runner and a plate (เพลทยึด) under the rafter, and the edge angles
    # (ฉากขอบ) screwed to the wall and behind the fascia
    fix = _Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    zinc = {"color": (0.55, 0.57, 0.60)}
    nh = 0
    for x0, y0, x1, y1 in cells:
        along_x = (x1 - x0) >= (y1 - y0)
        runners = []
        if along_x:
            x = x0
            while x < x1 - 1e-6:
                runners.append([(x + fw / 2, y0 + (y1 - y0) * f) for f in (0.5,)])
                x += 2 * sp if sp < 0.6 else sp
        else:
            y = y0
            while y < y1 - 1e-6:
                runners.append([(x0 + (x1 - x0) * f, y + fw / 2) for f in (0.5,)])
                y += 2 * sp if sp < 0.6 else sp
        for pts in runners:
            for (hx, hy) in pts:
                zr = skin_z(hx, hy, lines.get("skin") or [], z)
                if sloped:
                    # screwed straight up into the rafter: a clip (ตัวยึด) on the runner and a plate
                    # (เพลทยึด) on the rafter's underside, self-drilling screws (owner, 5 Dec «อุปกรณ์ยึดครบชุด»)
                    if zr is None:
                        continue
                    top = zr - rdepth
                    fix.box(hx - 0.02, hx + 0.02, hy - 0.012, hy + 0.012, top - 0.020, top - 0.005, zinc)
                    fix.box(hx - 0.03, hx + 0.03, hy - 0.03, hy + 0.03, top - 0.005, top, zinc)
                    nh += 1
                    continue
                zb = z + bt + 2 * fh
                if zr is None or zr - rdepth - zb < 0.03:
                    continue
                top = zr - rdepth
                fix.box(hx - 0.003, hx + 0.003, hy - 0.003, hy + 0.003, zb, top, zinc)
                fix.box(hx - 0.02, hx + 0.02, hy - 0.012, hy + 0.012, zb, zb + 0.015, zinc)
                fix.box(hx - 0.03, hx + 0.03, hy - 0.03, hy + 0.03, top - 0.006, top, zinc)
                nh += 1
    # the edge angles (ฉากขอบ 25×25 มม.) the boards end on: along the wall and behind the fascia
    angle = 0.0
    for x0, y0, x1, y1 in cells:
        along_x = (x1 - x0) >= (y1 - y0)
        for e in ((y0, y0 + 0.025) if along_x else (x0, x0 + 0.025), (y1 - 0.025, y1) if along_x else (x1 - 0.025, x1)):
            if sloped:
                continue                                 # a lean-to's boards end on the frame's own edge runner
            if along_x:
                fix.box(x0, x1, e[0], e[1], z - 0.002, z + 0.025, zinc)
                angle += x1 - x0
            else:
                fix.box(e[0], e[1], y0, y1, z - 0.002, z + 0.025, zinc)
                angle += y1 - y0
    g = fix.group(f"อุปกรณ์ยึดฝ้าชายคา ({'ตัวยึดใต้จันทัน' if sloped else 'สตัดแขวน'} {nh} จุด)", "roof", "soffit_fix",
                  "อุปกรณ์ยึดฝ้าชายคา", "IfcFastener")
    out = []
    if g is not None:
        out.append(_tag(g, "roof", "soffit_fix", "อุปกรณ์ยึดฝ้าชายคา",
                        [("ชนิด", "ตัวยึดโครงซีลาย + เพลทยึดใต้จันทัน + สกรูปลายสว่าน (ยึดตรงใต้จันทัน ลาดตามหลังคา)"
                          if sloped else "สตัดเกลียว Ø 6 มม. + ตัวยึดโครงซีลาย + เพลทยึดใต้จันทัน"),
                         ("จำนวน", f"{nh} จุด"), ("ระยะ", "ไม่เกิน 1.20 ม."),
                         ("ฉากขอบ", f"เหล็กฉากชุบสังกะสี 25×25 มม. ยาว {angle:.2f} ม." if angle else "—")]))
    info = [("ชนิด", "ฝ้าชายคาระแนงไม้เทียม เว้นร่อง 5 มม. + มุ้งกันแมลง"),
            ("พื้นที่", f"{area:.2f} ตร.ม."),
            ("ระดับ", "ลาดตามแนวจันทัน ยึดโครงคร่าวใต้จันทันโดยตรง" if sloped else f"{z:+.2f} ม."),
            ("สูตรวัสดุ", "5.41 ฝ้าระแนงไม้เทียม (หลักเกณฑ์ 2569)"),
            ("รายการ BOQ", "ฝ้าชายคา (หลักเกณฑ์ 4.2 ข้อ 2.1)")]
    vents = soffit_vents(cells)
    if vents:
        grille = _UnderRafters(boards.zr, bt + 2 * fh) if sloped else _Boxes((0.0, 0.0), (1.0, 0.0), z)
        vent_paint = {"color": (0.16, 0.17, 0.18)}
        for vx0, vy0, vx1, vy1 in vents:
            grille.box(vx0, vx1, vy0, vy1, -0.004, bt + 0.001, vent_paint)
        gv = grille.group(f"ช่องระบายอากาศฝ้าชายคา ตะแกรงอลูมิเนียม + มุ้งกันแมลง "
                          f"{SOFFIT_VENT[0] * 100:.0f}×{SOFFIT_VENT[1] * 100:.0f} ซม. · {len(vents)} ช่อง",
                          "roof", "soffit_vent", "ช่องระบายอากาศฝ้าชายคา", "IfcAirTerminal")
        if gv is not None:
            out.append(_tag(gv, "roof", "soffit_vent", "ช่องระบายอากาศฝ้าชายคา",
                            [("ชนิด", "ตะแกรงระบายอากาศอลูมิเนียม พร้อมมุ้งกันแมลง"),
                             ("ขนาด", f"{SOFFIT_VENT[0]:.2f} × {SOFFIT_VENT[1]:.2f} ม."),
                             ("ระยะ", f"ไม่เกิน {SOFFIT_VENT[2]:.2f} ม. ตามแนวชายคา"),
                             ("จำนวน", f"{len(vents)} ช่อง")]))
    g = boards.group(f"ฝ้าชายคาระแนงไม้เทียม · {area:.2f} ตร.ม.", "roof", "soffit",
                     "ฝ้าชายคา", "IfcCovering")
    if g is not None:
        out.append(_tag(g, "roof", "soffit", "ฝ้าชายคา", info))
    g = frame.group(f"โครงคร่าวฝ้าชายคา เหล็กชุบสังกะสี @{sp:.2f} ม.", "roof",
                    "soffit_frame", "โครงคร่าวฝ้าชายคา", "IfcMember")
    if g is not None:
        out.append(_tag(g, "roof", "soffit_frame", "โครงคร่าวฝ้าชายคา",
                        [("ชนิด", "โครงคร่าวเหล็กชุบสังกะสี (ซีลาย 35×24 มม.)"),
                         ("ระยะ", f"@{sp:.2f} ม. ตั้งฉากแนวชายคา + ขอบสองด้าน"),
                         ("พื้นที่ฝ้า", f"{area:.2f} ตร.ม.")]))
    return out


def lift_of(s) -> float:
    """Depth (m) of the rafter section — the frame's underside is this
    far under the rafter-top lines."""
    _f, prm = steel_lookup(s["rafter"])
    return float(prm.get("H", prm.get("D", prm.get("A", 150)))) / 1000.0


def skin_z(x, y, skins, above=None):
    """Height of the rafter-top surface at plan point (x, y) (the highest
    facet over it), or None. With ``above``: the lowest facet at or above
    that level instead -- a lower roof's own skin where a higher roof's
    overhang runs over it too (its soffit hangs under its own rafters)."""
    if above is not None:
        zs = []
        for poly in skins:
            v = skin_z(x, y, [poly])
            if v is not None and v >= above - 1e-6:
                zs.append(v)
        return min(zs) if zs else None
    best = None
    for poly in skins:
        if len(poly) < 3:
            continue
        inside = False
        n = len(poly)
        for i in range(n):
            (x1, y1), (x2, y2) = poly[i][:2], poly[(i + 1) % n][:2]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
        if not inside:
            continue
        a, b, c = poly[0], poly[1], poly[2]
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if abs(nz) < 1e-9:
            continue
        zz = a[2] - (nx * (x - a[0]) + ny * (y - a[1])) / nz
        best = zz if best is None else max(best, zz)
    return best


def roof_skin(polys, lift=0.0):
    """The roof covering as one group of planar faces, raised ``lift``
    metres to sit on the purlins; tagged IfcRoof so the takeoff bills its
    area (an open shell — area only, no volume)."""
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    mesh = Mesh()
    for poly in polys:
        pts = [QVector3D(*p) for p in poly]
        if len(pts) < 3:
            continue
        n = QVector3D.crossProduct(pts[1] - pts[0], pts[2] - pts[0])
        if n.length() < 1e-12:
            continue
        n = n.normalized()
        if n.z() < 0:
            pts, n = pts[::-1], -n
        mesh.add_face([p + n * lift for p in pts])
    if not mesh.faces:
        return None
    g = Group(mesh, name="หลังคา")
    g.ifc = {"class": "IfcRoof", "name": "หลังคา"}
    return g


def floor_lift(s) -> float:
    """How far the ground floor stands above the ground (ม.)."""
    try:
        return min(max(float(s.get("floor_lift", 0.60) or 0.0), 0.0), 3.0)
    except (TypeError, ValueError):
        return 0.60


def lift_groups(groups, dz: float):
    """Move generated groups up by ``dz`` (the plans keep ±0.00 = ground
    floor; in 3D the original ground is z = 0)."""
    if abs(dz) < 1e-9:
        return groups
    from PySide6.QtGui import QMatrix4x4

    from core.group import transformed_mesh
    m = QMatrix4x4()
    m.translate(0.0, 0.0, dz)
    for g in groups:
        g.mesh = transformed_mesh(g.mesh, m)
    return groups


def geo_sig(data) -> str:
    """A short fingerprint of what the model is built from (the floors and the settings): the BOQ uses the
    lengths the model measured only while the plan is the one they were measured on."""
    import hashlib
    import json
    src = {"floors": (data or {}).get("floors") or [], "settings": (data or {}).get("settings") or {}}
    return hashlib.sha1(json.dumps(src, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


#: pipe groups of the model → the BOQ's pipe line they measure (by the start of the group's name)
MEASURE_PIPES = (("ท่อประปา", "supply"), ("ท่อโสโครก", "soil"), ("ท่อน้ำทิ้ง", "grey"),
                 ("ท่อน้ำที่ผ่านการบำบัด", "treated"), ("ท่ออากาศ", "vent"))


def model_measure(groups) -> dict:
    """{line: metres} of the pipes as the model lays them (owner 25 Dec «การถอดแบบวัตถุในโมเดล … ปริมาณงาน
    ที่ถอดแบบถูกต้องทุกชิ้น»): the length each pipe group states, summed by kind."""
    out: dict = {}

    def walk(g):
        yield g
        for k in getattr(g, "children", None) or []:
            yield from walk(k)
    for top in groups or []:
        for g in walk(top):
            rec = ((getattr(g, "ext", None) or {}).get(EXT_KEY)) or {}
            if rec.get("kind") == "soffit_fix":       # the soffit's fixings, counted as the model lays them
                import re as _re
                m_ = _re.search(r"(\d+) จุด", getattr(g, "name", "") or "")
                if m_:
                    out["soffit_fix"] = out.get("soffit_fix", 0) + int(m_.group(1))
                continue
            if rec.get("kind") not in ("pipe_supply", "pipe_drain"):
                continue
            name = (getattr(g, "name", "") or "").strip()
            key = next((k for head, k in MEASURE_PIPES if name.startswith(head)), None)
            L = next((r[1] for r in rec.get("info") or [] if r and r[0] == "ความยาว"), None)
            try:
                L = float(str(L).split()[0].replace(",", ""))
            except (TypeError, ValueError, IndexError):
                continue
            if key:
                out[key] = round(out.get(key, 0.0) + L, 3)
    return out


def build(data, parts=("structure", "roof")):
    """All generated groups for ``parts`` and a Thai summary line. The
    building is generated with its ground floor at z = 0 and the ground at
    −floor_lift, then raised so the ground sits at z = 0 in the model."""
    groups, count = [], {}
    ensure_carport(data)                                    # มินิมอล ชุดที่ 3: the car port, once
    if "structure" in parts:
        g, c = structure_members(data)
        groups += g
        count.update(c)
        from core import wanic_fence as FE                 # รั้วและประตูรั้ว (when chosen)
        fg = FE.members(data)
        groups += fg
        if fg:
            count["fence"] = len(fg)
        from core import wanic_porch as PO                 # ห้องหน้าบ้าน: entry steps + railings
        pg = PO.members(data)
        groups += pg
        if pg:
            count["porch"] = len(pg)
        from core import wanic_minimal as MN               # มินิมอล ชุดที่ 4: ซุ้มหน้า ระแนง ครีบ ช่องลม หลังคาระเบียง
        mg = MN.members(data)
        groups += mg
        if mg:
            count["facade"] = len(mg)
        from core import wanic_carport as CP               # โรงจอดรถแยกจากตัวอาคาร (when chosen)
        cg = CP.members(data) + CP.ramp_members(data)    # + ทางลาดรถขึ้น (owner, 9 Dec)
        groups += cg
        if cg:
            count["carport"] = len(cg)
        from core import wanic_dome as DM                  # โดมคลุมสนามกีฬา (owner 28 Dec)
        dg = DM.members(data)
        groups += dg
        if dg:
            count["dome"] = len(dg)
        from core import wanic_boxing as BXM               # ค่ายมวย (owner 29 Dec)
        bg_ = BXM.members(data)
        groups += bg_
        if bg_:
            count["boxing"] = len(bg_)
        from core import wanic_fire_stair as FSM           # บันไดหนีไฟเหล็กด้านหลังตึกแถว (owner 29 Dec)
        fs_ = FSM.members(data)
        groups += fs_
        if fs_:
            count["fire_stair"] = len(fs_)
        from core import wanic_access as AC                # ทางลาดผู้ใช้รถเข็นของอาคารสาธารณะ (owner, 17 Dec)
        ag = AC.members(data)
        groups += ag
        if ag:
            count["access"] = len(ag)
        from core import wanic_pool as PL                  # สระว่ายน้ำของพูลวิลล่า (owner, 16 Dec)
        pl_ = PL.members(data)
        groups += pl_
        if pl_:
            count["pool"] = len(pl_)
        from core import wanic_gridlines as GL             # เส้นกริดบนพื้นดิน (owner, 9 Dec)
        groups += GL.members(data)
    if "roof" in parts:
        g, c = roof_members(data)
        groups += g
        count.update(c)
    from core import wanic_house_gallery as HG          # a sample house in the colours of its picture (16 Dec)
    HG.paint_model(groups, settings_of(data))
    try:
        from core import wanic_partprice
        wanic_partprice.annotate(groups, data)
        wanic_partprice.annotate_units(groups)
    except Exception:                                   # noqa: BLE001 -- prices are extra
        pass
    lift_groups(groups, floor_lift(settings_of(data)))
    if "structure" in parts:                                 # what the model lays, for the BOQ (owner 25 Dec)
        data["model_measure"] = dict(model_measure(groups), sig=geo_sig(data))
    return groups, count


KIND_TH = [("footing", "ฐานราก"), ("pile", "เสาเข็ม"), ("stump", "ตอม่อ"), ("column", "เสา"),
           ("beam", "คาน"), ("slab", "พื้น"), ("wall", "ผนัง"),
           ("door", "ประตู"), ("window", "หน้าต่าง"), ("stair", "บันได"), ("stair_rail", "ชิ้นราวบันได"),
           ("ridge", "อกไก่"), ("hip", "ตะเฆ่สัน"), ("rafter", "จันทัน"),
           ("purlin", "แป"), ("post", "ดั้ง"), ("wallplate", "อะเส"),
           ("tiebeam", "ขื่อ"), ("rbeam", "คานรับดั้ง"), ("strut", "ตุ๊กตา"),
           ("brace", "ค้ำยัน"), ("headplate", "เพลทหัวเสา"), ("postcap", "เพลทหัวดั้ง"),
           ("fascia", "เชิงชาย"),
           ("barge", "ปั้นลม"), ("cap", "ครอบสัน/ครอบข้าง"), ("canopy", "กันสาด"), ("carport", "โรงจอดรถ"), ("dome", "โดมคลุมสนาม"), ("boxing", "ค่ายมวย"),
           ("pool", "สระว่ายน้ำ"), ("pool_equip", "อุปกรณ์สระว่ายน้ำ"),
           ("screed", "ปูนทรายปรับระดับ"), ("floor_tile", "กระเบื้องพื้น"), ("wall_tile", "กระเบื้องผนัง"), ("plinth", "แถบสีฐานผนัง"),
           ("band", "เสาเอ็น-ทับหลัง"), ("plaster", "ผิวฉาบปูน"),
           ("fixture", "สุขภัณฑ์"), ("furniture", "เฟอร์นิเจอร์/เครื่องใช้ไฟฟ้า"), ("ceiling", "ฝ้าเพดาน"),
           ("ceiling_frame", "โครงคร่าวฝ้า"), ("skirting", "บัวเชิงผนัง"),
           ("cornice", "บัวฝ้า"), ("ac", "เครื่องปรับอากาศ"), ("light", "ดวงโคม"),
           ("outlet", "สวิตช์/เต้ารับ"), ("panel", "ตู้ไฟ"), ("pipe_supply", "ท่อประปา"),
           ("pipe_drain", "ท่อน้ำทิ้ง"), ("septic", "ถังบำบัด"), ("walkway", "ทางเท้า"),
           ("tiles", "กระเบื้อง"),
           ("eave_gutter", "รางน้ำชายคา"), ("downspout", "ท่อลงน้ำ"), ("downspout_hanger", "เหล็กแขวนท่อลงน้ำ"),
           ("skin", "แผ่นหลังคา")]


def layer_name(g, mode: str = "name") -> str:
    """The layer a generated part goes on: its own name («เสา C1 20×20 ซม.
    · ชั้น 1 · D-3»), its type and size («เสา C1 20×20 ซม.»), type and
    floor, or its หมวดงาน («04 งานโครงสร้างคอนกรีต»); "" = default layer."""
    from core import wanic_categories as CG
    rec = ((getattr(g, "ext", None) or {}).get(EXT_KEY)) or {}
    name = (getattr(g, "name", "") or rec.get("key") or rec.get("mark") or "").strip()
    if not mode or not name:
        return ""
    if rec.get("kind") == "grass":                    # always its own layer, to hide or show the ground
        return "ดินเดิม (หญ้า)"
    parts = [p_.strip() for p_ in name.split(" · ")]
    if mode == "category":
        return CG.layer_title(CG.kind_category(rec.get("kind", "")))
    if mode == "type":
        head = parts[0]
        # «แป C 75×45×15×2.3 · ยาว 4.20 ม.» → «แป C 75×45×15×2.3»
        return head
    if mode == "floor":
        fl = next((p_ for p_ in parts[1:] if p_.startswith("ชั้น")), "")
        return f"{parts[0]} · {fl}" if fl else parts[0]
    # "name": the part's own full name, less a running length
    return " · ".join(p_ for p_ in parts if not p_.startswith("ยาว "))


def assign_layers(groups, mode: str = "name") -> dict:
    """Set ``g.layer`` on every group; {layer name: [groups]}."""
    out: dict = {}
    for g in groups:
        ln = layer_name(g, mode)
        g.layer = ln or None
        if ln:
            out.setdefault(ln, []).append(g)
    return out


def summary(count) -> str:
    parts = [f"{th} {count[k]}" for k, th in KIND_TH if count.get(k)]
    return " · ".join(parts) if parts else "ไม่มีชิ้นส่วน"


def generated(scene, parts=("structure", "roof"), copies=True):
    """Top-level groups an earlier build made for ``parts`` — with the user's
    copies of them unless ``copies`` is False (a rebuild keeps the copies)."""
    if not copies:
        from core.wanic_copies import mark_copies
        mark_copies(scene)
    out = []
    for g in scene.groups:
        rec = ((getattr(g, "ext", None) or {}).get(EXT_KEY)) or {}
        if rec.get("part") in parts and (copies or not rec.get("copy")):
            out.append(g)
    return out


def takeoff_rates(data) -> list[dict]:
    """Price lines (prices 0 — the user's to fill) for everything a build
    makes, matched by member name, for WANIC ถอดปริมาณ."""
    from core.wanic_takeoff import new_rate
    s = settings_of(data)
    R = []

    def add(cat, code, desc, value, qty, unit, factor=1.0):
        R.append(new_rate(id=f"wb{len(R) + 1}", category=cat, code=code,
                          desc=desc, by="name", value=value, qty=qty,
                          unit=unit, factor=factor))
    add("งานฐานราก", "1.1", "คอนกรีตฐานราก F1", "F1", "volume", "ลบ.ม.")
    add("งานฐานราก", "1.2", "คอนกรีตตอม่อ PC1", "PC1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.1", "คอนกรีตเสา C1", "C1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.2", "คอนกรีตคานคอดิน GB1", "GB1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.3", "คอนกรีตคานชั้นบน B1", "B1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.4", "คอนกรีตคานหลังคา RB1", "RB1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.5", "คอนกรีตพื้นชั้นล่าง S1", "S1", "volume", "ลบ.ม.")
    add("งานโครงสร้าง", "2.6", "คอนกรีตพื้นชั้นบน S2", "S2", "volume", "ลบ.ม.")
    if s.get("walls"):
        kinds = []
        for ext in (True, False):
            sp = wall_spec(s, ext)
            k = f"{'ผนังภายนอก' if ext else 'ผนังภายใน'} {sp['name']}"
            if k not in kinds:
                kinds.append(k)
        for i, k in enumerate(kinds):
            add("งานผนัง/ฉาบ", f"3.{i + 1}", f"{k} (พื้นที่ 1 ด้าน)", k,
                "side_area", "ตร.ม.", 0.5)
        if s.get("plaster_3d", True):
            add("งานผนัง/ฉาบ", "3.3", "ฉาบปูนผนังภายนอก", "ฉาบปูนผนังภายนอก",
                "side_area", "ตร.ม.", 0.5)
            add("งานผนัง/ฉาบ", "3.4", "ฉาบปูนผนังภายใน", "ฉาบปูนผนังภายใน",
                "side_area", "ตร.ม.", 0.5)
        else:
            for k in kinds:
                add("งานผนัง/ฉาบ", "3.3", f"ฉาบปูน {k} (2 ด้าน)", k,
                    "side_area", "ตร.ม.")
    floors, _sk = stacked(data)
    ops = sorted({(op.get("type", "door"), opening_name(op, s))
                  for f in floors for op in f["openings"]})
    for i, (kind, label) in enumerate(ops):
        add("งานประตู-หน้าต่าง", f"3.{i + 3}", label, label, "count", "ชุด")
    if any(stair_used(stp, s, len(floors), k) for k, f in enumerate(floors) for stp in f["stairs"]):
        add("งานโครงสร้าง", "2.7", "คอนกรีตบันได", "บันได คสล.", "volume",
            "ลบ.ม.")
    names = {"ridge": "อกไก่", "hip": "ตะเฆ่สัน", "rafter": "จันทัน",
             "purlin": "แป", "post": "ดั้ง", "valley": "ตะเฆ่ราง",
             "wallplate": "อะเส", "tiebeam": "ขื่อ (คานรับดั้ง)"}
    sizes = dict(s, valley=s["hip"])
    seen = set()
    kinds = ["ridge", "hip", "rafter", "purlin", "post", "valley"]
    if s.get("wall_plate"):
        kinds.append("wallplate")
    if s.get("tie_beams"):
        kinds.append("tiebeam")
    for i, kind in enumerate(kinds):
        label = f"{names[kind]} {sizes[kind]}"
        if label in seen:
            continue
        seen.add(label)
        if is_timber(sizes[kind]):
            add("งานหลังคา", f"4.{i + 1}", f"โครงหลังคาไม้ {label}", label,
                "volume", "ลบ.ม.")
        else:
            add("งานหลังคา", f"4.{i + 1}", f"โครงหลังคาเหล็ก {label}", label,
                "steel_kg", "กก.")
    if s.get("skin"):
        add("งานหลังคา", "4.9", "มุงหลังคา (พื้นที่ตามแนวลาด)", "หลังคา",
            "top_area", "ตร.ม.")
    return R

# ---------------------------------------------------------------------------
# เปิด-ปิดโครงสร้าง (the owner): every kind of generated member, floor by
# floor, as a list of switches — to check one thing at a time (and which
# materials have a price and which have not)
# ---------------------------------------------------------------------------

#: the kinds in build order (roof → last), Thai names; a floor is added where it matters
VIEW_KINDS = [
    ("pile", "เสาเข็ม", False), ("footing", "ฐานราก", False), ("stump", "ตอม่อ", False),
    ("ground_beam", "คานคอดิน", False), ("column", "เสา", True), ("beam", "คาน", True),
    ("slab", "พื้น", True), ("stair", "บันได", True), ("stair_beam", "คานรับบันได", True),
    ("stair_rail", "ราวบันได", True), ("wall", "ผนัง", True), ("plaster", "ฉาบปูน/ผิวผนัง", True),
    ("opening", "ประตู-หน้าต่าง", True), ("ceiling", "ฝ้าเพดาน", True), ("ceiling_frame", "โครงฝ้า", True),
    ("trim", "บัวพื้น/บัวฝ้า", True), ("fixture", "สุขภัณฑ์/ของตกแต่ง", True),
    ("furniture", "เฟอร์นิเจอร์/เครื่องใช้ไฟฟ้า", True),
    ("light", "ดวงโคม", True), ("outlet", "เต้ารับ/สวิตช์", True), ("ac", "เครื่องปรับอากาศ", True),
    ("wallplate", "อะเส", False), ("tiebeam", "ขื่อ", False), ("rbeam", "คานรับดั้ง", False),
    ("post", "ดั้ง", False), ("strut", "ตุ๊กตา", False), ("brace", "ค้ำยัน", False),
    ("rafter", "จันทัน", False), ("hip", "ตะเฆ่สัน", False), ("valley", "ตะเฆ่ราง", False),
    ("ridge", "อกไก่", False), ("purlin", "แป", False), ("fishplate", "เหล็กประกับหางปลา", False), ("postcap", "เพลทหัวดั้ง", False),
    ("headplate", "เพลทหัวเสา", False), ("tiles", "วัสดุมุงหลังคา", False), ("cap", "ครอบสัน/ครอบตะเข้", False),
    ("skin", "แผ่นหลังคา (ผิว)", False), ("fascia", "เชิงชาย/ปั้นลม", False),
    ("soffit", "ฝ้าชายคา", False), ("soffit_frame", "โครงฝ้าชายคา", False),
    ("eave_gutter", "รางน้ำ", False), ("downspout", "ท่อลงน้ำ", False), ("downspout_hanger", "เหล็กแขวนท่อลงน้ำ", False),
    # every other thing a build makes has its own named layer (owner, 4 Dec «ทุกวัสดุที่มีในโมเดลจะต้องมีเลเยอร์»)
    ("soffit_fix", "อุปกรณ์ยึดฝ้าชายคา", False), ("soffit_vent", "ช่องระบายอากาศฝ้าชายคา", True), ("coffer", "ฝ้าหลุม", False), ("led_cove", "ไฟ LED หลืบฝ้า", False),
    ("stair_finish", "ผิวบันได", False), ("gable", "ปิดหน้าจั่ว", False),
    ("gable_board", "แผ่นปิดหน้าจั่ว", False), ("infill", "ผนังปิดหน้าจั่ว", False), ("gutter", "รางน้ำตะเข้", False),
    ("sheet", "หลังคาเพิ่มเติม", False), ("canopy", "กันสาดหน้าประตู", False), ("plinth", "แถบสีฐานผนัง", True), ("band", "คานทับหลัง/เอ็นรัด", True), ("stair_post", "เสาบันได", True),
    ("porch_step", "บันไดขึ้นหน้าบ้าน", False), ("porch_rail", "ราวบันไดหน้าบ้าน", False),
    ("ac_bracket", "ขาแขวนคอยล์ร้อน", False), ("conduit", "ท่อร้อยสายไฟ", False),
    ("panel", "ตู้ไฟ/ตู้ควบคุม", False), ("meter", "มาตรไฟ/มาตรน้ำ", False), ("ground_rod", "หลักดิน", False),
    ("light_out", "โคมไฟภายนอก", False), ("pipe_supply", "ท่อประปา", False), ("tap", "ก๊อกน้ำภายนอก", False),
    ("drain_pipe", "ท่อระบายน้ำ", False), ("manhole", "บ่อพัก", False), ("septic", "ถังบำบัด", False),
    ("walkway", "ทางเดินภายนอก", False), ("fence", "รั้ว", False), ("gate", "ประตูรั้ว", False), ("carport", "โรงจอดรถ", False),
    ("dome", "โดมคลุมสนาม", False), ("boxing", "ค่ายมวย", False), ("pool", "สระว่ายน้ำ", False), ("pool_equip", "อุปกรณ์สระว่ายน้ำ", False),
    ("screed", "ปูนทรายปรับระดับ", True), ("floor_tile", "กระเบื้องพื้น", True), ("wall_tile", "กระเบื้องผนัง", True), ("grid", "เส้นกริด", False),
    ("sign", "ป้าย", False), ("grass", "ดินเดิม (หญ้า)", False),
    ("formwork", "ไม้แบบ", False), ("rebar", "เหล็กเสริม", False),
]

#: the parts the switches list: the building, its roof, and the formwork and the bars shown on their own layers
VIEW_PARTS = ("structure", "roof", "formwork", "rebar")


HANGING = ("light", "ceiling", "ceiling_frame", "ac")


def view_key(g, H, lift=0.0) -> tuple:
    """(kind key, floor or None) of a generated group, for the switches."""
    wb = (g.ext or {}).get(EXT_KEY) or {}
    kind = str(wb.get("kind") or "")
    if wb.get("part") in ("formwork", "rebar"):        # their own layers, never the member they wrap
        return str(wb["part"]), None
    if kind == "beam" and str(wb.get("mark", "")).startswith("GB"):
        kind = "ground_beam"
    if kind in ("door", "window", "opening", "frame", "glass", "leaf"):
        kind = "opening"
    if kind in ("skirting", "cornice"):
        kind = "trim"
    if kind in ("ac_in", "ac_out", "ac_pipe"):
        kind = "ac"
    per = {k: f for k, _t, f in VIEW_KINDS}
    if not per.get(kind, False):
        return kind, None
    try:
        zs = [v.position.z() for v in g.mesh.vertices]
    except Exception:                                   # noqa: BLE001 - no mesh: no floor
        return kind, None
    if not zs or H <= 0:
        return kind, None
    z = (min(zs) if kind != "beam" else max(zs)) - lift
    if kind == "beam":
        fl = max(int(round(z / H)) - 1, 0)
    elif kind == "slab":                               # by its top: the floor it is
        fl = int(round((max(zs) - lift) / H))
    elif kind in HANGING:                              # under the ceiling / slab of its own storey
        fl = int(math.floor((max(zs) - lift - 0.15) / H))
    else:
        fl = int(math.floor((z + 0.05) / H))
    return kind, max(fl, 0)


def view_categories(groups, H, lift=0.0, n=0) -> list:
    """[(key, label, [groups])] — every kind (and floor) present, in the
    order of VIEW_KINDS; kinds it does not know go last by their mark."""
    names = {k: t for k, t, _f in VIEW_KINDS}
    order = {k: i for i, (k, _t, _f) in enumerate(VIEW_KINDS)}
    by = {}
    for g in groups:
        kind, fl = view_key(g, H, lift)
        by.setdefault((kind, fl), []).append(g)
    out = []
    for (kind, fl), gs in by.items():
        th = names.get(kind) or str(((gs[0].ext or {}).get(EXT_KEY) or {}).get("mark") or kind)
        if kind == "beam" and fl is not None:
            label = "คานหลังคา" if n and fl + 1 >= n else f"คานชั้น {fl + 2}"
        else:
            label = th + (f" ชั้น {fl + 1}" if fl is not None else "")
        out.append(((kind, fl), label, gs))
    out.sort(key=lambda t: (order.get(t[0][0], 999), t[0][1] if t[0][1] is not None else -1, t[1]))
    return out



# -- the owner (25 พ.ย. 69): a changed model is calculated again, every item --------------

#: what does not move the structure: prices, the schedule, the stamp itself
NOT_STRUCTURAL = {"prices", "book_site", "price_src", "price_item", "labour", "labour_src", "obec", "schedule",
                  "province", "calc_stamp", "calc_at", "boq", "boq_info", "copies",
                  "model_measure", "auto_designed"}


def struct_stamp(data) -> str:
    """A fingerprint of everything the calculation reads: any change of the
    model (rooms, members, settings, loads …) changes it."""
    import hashlib
    import json
    keep = {k: v for k, v in (data or {}).items() if k not in NOT_STRUCTURAL}
    blob = json.dumps(keep, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def calc_current(data) -> bool:
    """The structure was calculated (every item passed) for the model as it is now."""
    return bool(data) and data.get("calc_stamp") == struct_stamp(data)


def recalc_all(data) -> tuple:
    """Calculate every item of the structure again: ([failing members], result).
    When all pass, the model is stamped as calculated."""
    from core import wanic_calc as C
    from core import wanic_fail_view as FV
    res = C.analyse(data)
    bad = FV.failing(res)
    if not bad:
        import datetime
        data["calc_stamp"] = struct_stamp(data)
        data["calc_at"] = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    return bad, res


# -- อาคารแยก (owner, 27 พ.ย. 69): «กรณีแยกอาคาร ให้แยกรายการคำนวณ … ทั้ง BOQ ทุกอย่าง» --------

def buildings(data) -> list:
    """The separate buildings of the plan: [[(x0, y0, x1, y1), …], …] — rooms of any floor
    that touch or overlap (within 1 cm) are one building. Ordered as the rooms first appear
    on the lowest floor."""
    rects = []
    for f in (data or {}).get("floors") or []:
        for rm in f.get("rooms") or []:
            x0, y0 = float(rm["x"]), float(rm["y"])
            rects.append((x0, y0, x0 + float(rm["w"]), y0 + float(rm["d"])))
    parent = list(range(len(rects)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tol = 0.01
    for i, a in enumerate(rects):
        for j in range(i + 1, len(rects)):
            b = rects[j]
            if a[0] <= b[2] + tol and b[0] <= a[2] + tol and a[1] <= b[3] + tol and b[1] <= a[3] + tol:
                parent[find(i)] = find(j)
    groups: dict = {}
    for i, r in enumerate(rects):
        groups.setdefault(find(i), []).append(r)
    return list(groups.values())


def building_at(clusters, x, y, tol=0.10) -> int:
    """Which building a point stands in (index), -1 when none."""
    for k, rs in enumerate(clusters):
        if any(r[0] - tol <= x <= r[2] + tol and r[1] - tol <= y <= r[3] + tol for r in rs):
            return k
    return -1


def building_data(data, k: int) -> dict:
    """The job with building ``k`` alone — its rooms, openings, stairs, fixtures, its own
    added loads — calculated and billed as a job of its own (every other setting, the
    library, the prices are the same)."""
    import copy as _copy
    cl = buildings(data)
    d = _copy.deepcopy(data)
    if not (0 <= k < len(cl)):
        return d

    def here(x, y):
        return building_at(cl, float(x), float(y)) == k
    for f in d.get("floors") or []:
        f["rooms"] = [rm for rm in f.get("rooms") or []
                      if here(float(rm["x"]) + float(rm["w"]) / 2, float(rm["y"]) + float(rm["d"]) / 2)]
        for key in ("openings", "stairs", "fixtures"):
            f[key] = [it for it in f.get(key) or [] if "x" not in it or here(it["x"], it.get("y", 0.0))]
    for key in ("cantilevers", "beam_loads"):
        if isinstance(d.get(key), list):
            d[key] = [it for it in d[key] if not isinstance(it, dict) or "x" not in it
                      or here(it["x"], it.get("y", 0.0))]
    if isinstance(d.get("combined_footings"), list):
        d["combined_footings"] = [cf for cf in d["combined_footings"] if here(cf.get("cx", 0), cf.get("cy", 0))]
    if k > 0:                                   # project-wide items once, with the first building
        d["extra_items"] = []
        d["copies"] = []
    d["building_no"] = k + 1
    return d


#: แนวเสาที่ห่างกันน้อยกว่านี้รวมเป็นแนวเดียว (owner 27 Dec image: grid lines 2 and 3 0.10 m apart, the bubbles on top of
#: each other and two rows of footings side by side) — less than a column's width plus a hand
MERGE_LINES = 0.25


def merge_close_lines(data, tol: float = MERGE_LINES) -> list:
    """Room edges (every floor) closer than ``tol`` along x or y become ONE line — the one most edges already
    use (the first of a tie) — so the plan has one column line there, not two a few cm apart. The rooms grow or
    shrink to it, the doors / windows on a moved wall move with it. Returns [(axis, from, to)] (empty: nothing)."""
    floors = (data or {}).get("floors") or []
    moved = []
    code = str((data or {}).get("title") or "").split("·")[0].strip()
    try:
        from core import wanic_public_plans as _PP
        if code in _PP.LAYOUTS:
            return moved                              # a DPT / government design keeps its drawing's lines
    except Exception:                                 # noqa: BLE001
        pass
    for ax, k0, k1 in (("x", "x", "w"), ("y", "y", "d")):
        cnt = {}
        for f in floors:
            for r in f.get("rooms") or []:
                a = round(float(r[k0]), 4)
                b = round(float(r[k0]) + float(r[k1]), 4)
                cnt[a] = cnt.get(a, 0) + 1
                cnt[b] = cnt.get(b, 0) + 1
        vals = sorted(cnt)
        mp = {}
        i = 0
        while i < len(vals):
            j = i
            while j + 1 < len(vals) and vals[j + 1] - vals[j] < tol - 1e-9 and vals[j + 1] - vals[i] < tol - 1e-9:
                j += 1
            if j > i:
                grp = vals[i:j + 1]
                to = max(grp, key=lambda v: (cnt[v], -grp.index(v)))
                for v in grp:
                    if abs(v - to) > 1e-9:
                        mp[v] = to
                        moved.append((ax, v, to))
            i = j + 1
        if not mp:
            continue

        def m(v):
            return mp.get(round(float(v), 4), float(v))
        for f in floors:
            for r in f.get("rooms") or []:
                a, b = m(r[k0]), m(float(r[k0]) + float(r[k1]))
                if b - a > 0.3:
                    r[k0], r[k1] = _r(a), _r(b - a)
            for o in f.get("openings") or []:
                if ax in o and round(float(o[ax]), 4) in mp:
                    o[ax] = _r(m(o[ax]))
    return moved
