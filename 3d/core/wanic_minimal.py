# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""มินิมอล ชุดที่ 4 — the finished set (owner, 8 Dec «มินิมอลต้องเป็นแบบนี้ จัดชุดมาได้เลย» · แบบอ้างอิง MB Design
House D23 D24 D28 D35): on top of the split lean-to with the wood-look band under its soffit (wanic_building)

- ซุ้มกรอบหน้า: a white frame standing out from the front face of the front room — two jambs, a head at the
  ring beam and a ledge at the floor — with a panel of vertical wood-look slats (ระแนง) beside the round window;
- ครีบตั้ง 3 ชิ้น and a louvred vent (ช่องระบายอากาศบานเกล็ด) on the wood-look band over the frame;
- the porch (and the car port) under a flat metal-sheet canopy roof of its own, white soffit, grey fascia: the
  house roof stops at it (``roofed_rooms`` — wanic_building.roof_zones);
- ready-made plans of the four reference houses (``SETS`` / ``set_data``).

Pure geometry from the plan: the 3-D (``members``) and the BOQ (``quantities``) read the same pieces.
"""
from __future__ import annotations

import math

PORCH_WORDS = ("หน้าบ้าน", "ระเบียง", "ชานบ้าน")
CARPORT_WORDS = ("ที่จอดรถ", "โรงจอดรถ")

FRAME_OUT, FRAME_T = 0.35, 0.20          # the entry frame: out from the wall face, its members' width
SLAT_W, SLAT_SP, SLAT_PANEL = 0.04, 0.075, 0.70
FIN_W, FIN_OUT, FIN_SP, FIN_N = 0.05, 0.08, 0.13, 3
VENT_W, VENT_H = 0.80, 0.35
SKIRT_L = 0.90                             # J11: the tile skirt past the gable's eave
TILE_T = 0.05
TILE_LAP = 0.32
RING_W = 0.10                             # the wood ring round the round window
BREEZE_W, BREEZE_D, BREEZE_HOLE = 0.40, 0.25, 0.10   # the breeze-block pier at the porch
CANOPY_OVER, CANOPY_PITCH, CANOPY_RISE = 0.60, 3.0, 0.30   # porch roof: out past the posts, fall, top over the beam
SHEET_T, SOFFIT_DROP = 0.04, 0.15

ROOF_TEXT = "หลังคาระเบียง/ที่จอดรถ มุงเหล็กรีดลอน (Metal Sheet) 0.35 มม. สีตามชุด"
ROOF_STEEL_TEXT = ("โครงหลังคาระเบียง/ที่จอดรถ เหล็กกล่อง (คานริม 100×50×2.3 · จันทัน 50×50×2.3 @ 0.60 ม. · "
                   "แป 50×50×2.3 @ 0.80 ม.) ทาสีกันสนิม + สีจริง")
#: แปหลังคาระเบียง (owner 18 Dec «จุดนี้จะต้องมี จันทัน และ แป เก็บรายละเอียดเล็ก ๆ น้อย ๆ ด้วยครับ ทุกหลัง»): the
#: sheet on purlins across the rafters, no further apart than the low-pitched roofs' rafters (MINI_RAFTER_SP)
CANOPY_PURLIN_SP = 0.80
ROOF_SOFFIT_TEXT = "ฝ้าใต้หลังคาระเบียง/ที่จอดรถ ไฟเบอร์ซีเมนต์บอร์ด 6 มม. ทาสีขาว พร้อมโครงคร่าว"
ROOF_FASCIA_TEXT = "เชิงชายหลังคาระเบียง/ที่จอดรถ ไฟเบอร์ซีเมนต์เรียบ ทาสีตามชุด"
ROOF_FLASH_TEXT = "แผ่นปิดรอยต่อหลังคาชนผนัง (Flashing) เหล็กพับเคลือบสี"
FRAME_TEXT = "ซุ้มกรอบหน้าอาคาร ค.ส.ล. หล่อในที่ (กว้าง 0.20 ยื่น 0.35 ม.)"
FRAME_PAINT_TEXT = "ทาสีซุ้มกรอบหน้าอาคาร สีภายนอก (รองพื้นปูนใหม่ + สีจริง 2 เที่ยว) สีตามชุด"
SLAT_TEXT = "ระแนงไม้สำเร็จรูปลายไม้ (ไฟเบอร์ซีเมนต์) 1\"×1.5\" ติดตั้งแนวตั้ง พร้อมโครงคร่าว"
FIN_TEXT = "ครีบตั้งตกแต่ง ไฟเบอร์ซีเมนต์ 2\" ทาสีตามชุด"
VENT_TEXT = "ช่องระบายอากาศบานเกล็ดอลูมิเนียม 0.80×0.35 ม. สีขาว"
RING_TEXT = "ขอบหน้าต่างกลม ไม้สำเร็จรูปลายไม้ (ไฟเบอร์ซีเมนต์) กว้าง 0.10 ม. ดัดโค้ง"
RING_WHITE_TEXT = "ขอบหน้าต่างกลม ไฟเบอร์ซีเมนต์ดัดโค้ง กว้าง 0.10 ม. ทาสีขาว"
BOARD_TEXT = "แผ่นผนังไม้สำเร็จรูปลายไม้ (ไฟเบอร์ซีเมนต์) หลังระแนง พร้อมโครงคร่าว"
BREEZE_TEXT = "เสาบล็อกช่องลมคอนกรีตสำเร็จรูป 0.40×0.25 ม. ฉาบเรียบทาสีขาว"
STONE_TEXT = "เสาระเบียงก่ออิฐ 0.40×0.25 ม. กรุหินธรรมชาติ (หินกาบ) ยาแนวกันซึม"
STONE_COLOR = (0.55, 0.53, 0.50)
#: owner 27 Dec pictures: MW's white wall at the porch's open end with an arched opening and a breeze-block
#: screen in it; GW's wood counter on the stone porch post
ARCH_TEXT = "ผนังซุ้มโค้งข้างระเบียง ก่ออิฐมอญ ฉาบเรียบทาสีขาว (ช่องโค้งครึ่งวงกลม ทาสีทั้ง 2 ด้าน)"
LATTICE_TEXT = "ผนังบล็อกช่องลมคอนกรีตสำเร็จรูป ในซุ้มโค้งข้างระเบียง ฉาบเรียบทาสีขาว"
COUNTER_TEXT = "เคาน์เตอร์ไม้เนื้อแข็งข้างระเบียง หน้ากว้าง 0.40 ม. หนา 5 ซม. ยึดเสาและผนัง ทาสีย้อมไม้"
COUNTER_W, COUNTER_Z, COUNTER_T = 0.40, 0.90, 0.05
SKIRT_TEXT = "ชายหลังคาคลุมระเบียง ต่อจากหลังคาจั่ว มุงกระเบื้องคอนกรีตสีตามชุด บนโครงเหล็กกล่อง ฝ้าใต้ชายคาไฟเบอร์ซีเมนต์ทาสีขาว"
SKIRT_STEEL_TEXT = "โครงชายหลังคาคลุมระเบียง เหล็กกล่อง (จันทันต่อ 50×50×2.3 @ 0.60 ม. + ระแนง/แปรับกระเบื้อง) ทาสีกันสนิม"
STEP_TEXT = "ปูไม้เทียม (ไฟเบอร์ซีเมนต์ลายไม้) บนขั้นบันไดหน้าบ้าน ลูกนอน + ลูกตั้ง"

#: each ready-made set its own look, locked under its name (owner, 8 Dec «ล็อครูปแบบไว้เลยว่าชุดอะไร · ทั้ง
#: ประตูหน้าต่าง ห้อง อื่น ๆ จะแตกต่างจากชุดอื่น ๆ»): the feature window the entry frame stands round, the
#: frame's paint, the wood tone, which side the slats are, the fins, the vent and the roof colour
KITS = {
    "D24": dict(name="ขาว-ไม้โอ๊ค หน้าต่างกลมขอบไม้ ระเบียงขวา", feature="W43", tile="เทาอ่อน",
                frame=("ขาว", (0.96, 0.96, 0.95)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ไม้โอ๊ค", (0.79, 0.58, 0.37)),
                slats="left", fins=3, vent=True),
    "D23": dict(name="ขาว-ไม้โอ๊ค 2 ห้องน้ำ ห้องทานข้าว", feature="W43", tile="เทาอ่อน",
                frame=("ขาว", (0.96, 0.96, 0.95)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ไม้โอ๊ค", (0.79, 0.58, 0.37)),
                slats="left", fins=3, vent=True),
    "D23B": dict(name="โทนฟ้า (D23 ฟ้า) ซุ้มและแถบใต้ชายคาสีฟ้าเทา", feature="W43", tile="เทาอ่อน",
                 frame=("ฟ้าเทา", (0.62, 0.72, 0.80)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ฟ้าเทา", (0.56, 0.66, 0.75)),
                 slats="left", fins=3, vent=True),
    "D35": dict(name="ขาว-ไม้โอ๊ค 3 ห้องนอน บ้านลึก 10.50 ม.", feature="W43", tile="เทาอ่อน",
                frame=("ขาว", (0.96, 0.96, 0.95)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ไม้โอ๊ค", (0.79, 0.58, 0.37)),
                slats="left", fins=3, vent=True),
    "D28": dict(name="ขาว-ไม้โอ๊ค มีที่จอดรถหน้าบ้าน", feature="W43", tile="เทาอ่อน",
                frame=("ขาว", (0.96, 0.96, 0.95)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ไม้โอ๊ค", (0.79, 0.58, 0.37)),
                slats="left", fins=3, vent=True),
    # Muji เจแปน (owner, 8 Dec, MB J11): a gable of sage concrete tiles, white walls, a white arched frame
    # filled with oak slats round a round window in a white ring, breeze-block piers at the porch's front
    # corners and a low skirt of the same tiles over the porch
    "J11": dict(name="Muji เจแปน จั่วกระเบื้องเขียวเซจ ผนังขาว ระแนงโอ๊ค", feature="W43", tile="เขียวเซจ",
                frame=("ขาว", (0.96, 0.96, 0.95)), wood=("โอ๊ค", (0.79, 0.58, 0.37)), band=("ไม้โอ๊ค", (0.79, 0.58, 0.37)),
                slats="full", fins=0, vent=False, roof="gable", ring=("ขาว", (0.96, 0.96, 0.95)),
                breeze="front", skirt=True),
    # มินิมอลขาว-ไม้ (owner, 17 Dec, the pictures of the white house with wood-look walls «สีให้โดดเด่น»): bright
    # white walls and frame, a wood-look wall behind the round window in its white ring, breeze-block piers at
    # the porch's front corners, charcoal tiles; the wood in a vivid teak or a warm oak
    "WS": dict(name="มินิมอลขาว-ไม้สัก หน้าต่างกลมขอบขาว เสาบล็อกช่องลม", feature="W43", tile="เทาดำ",
               frame=("ขาว", (0.98, 0.98, 0.97)), wood=("สัก", (0.74, 0.42, 0.18)), band=("ไม้สัก", (0.74, 0.42, 0.18)),
               slats="full", fins=0, vent=False, ring=("ขาว", (0.98, 0.98, 0.97)), breeze="front"),
    "WO": dict(name="มินิมอลขาว-ไม้โอ๊ค หน้าต่างกลมขอบขาว เสาบล็อกช่องลม", feature="W43", tile="เทาดำ",
               frame=("ขาว", (0.98, 0.98, 0.97)), wood=("โอ๊ค", (0.82, 0.56, 0.30)), band=("ไม้โอ๊ค", (0.82, 0.56, 0.30)),
               slats="full", fins=0, vent=False, ring=("ขาว", (0.98, 0.98, 0.97)), breeze="front"),
    # บ้านจั่วขาว T16A (owner, 21 Dec, the pictures «เอาบ้านทรงนี้เพิ่ม»): a white gable of taupe tiles, an arched
    # window in an oak frame, a round window in an oak panel, a white breeze-block pier at the front corner
    "T16": dict(name="จั่วขาว หน้าต่างโค้งกรอบไม้ หน้าต่างกลมแผงไม้โอ๊ค เสาบล็อกช่องลมขาว", feature="W43", tile="น้ำตาลเทา",
                frame=("ขาว", (0.98, 0.98, 0.97)), wood=("โอ๊ค", (0.82, 0.56, 0.30)), band=("ไม้โอ๊ค", (0.82, 0.56, 0.30)),
                slats="full", fins=0, vent=False, ring=("ไม้โอ๊ค", (0.82, 0.56, 0.30)), breeze="front"),
    # บ้านจั่วซ้อนขาว-ไม้ระแนง (owner, 27 Dec, the pictures «เพิ่มบ้านทรงนี้ 1 ถึง 4 ห้องนอน»): a high gable and a
    # lower gable in front over a bedroom, white walls, the front bedroom's wall in tan wood slats round a round
    # window in a white ring, a white breeze-block pier beside it, charcoal metal sheet, tan window surrounds
    "GW": dict(name="จั่วซ้อนขาว ผนังระแนงไม้ หน้าต่างกลมขอบขาว เสาบล็อกช่องลม หลังคาเหล็กรีดลอนเทาถ่าน", feature="W43",
               tile="เทาถ่าน", frame=("ขาว", (0.97, 0.97, 0.96)), wood=("ไม้สีน้ำตาลอ่อน", (0.72, 0.55, 0.43)),
               band=("ไม้สีน้ำตาลอ่อน", (0.72, 0.55, 0.43)), slats="full", fins=0, vent=False,
               ring=("ขาว", (0.98, 0.98, 0.97)), breeze="front", pier="stone", counter=True),
    # มินิมอลต่างระดับขาว-ไม้ฝา (owner, 27 Dec «ทรงนี้ด้วย · สีให้เหมือนต้นฉบับ»): two lean-tos at two levels, cream
    # white walls, the wall under the high roof in tan wood-look siding with white fins and a vent, a tan plinth
    # band, the round window in a tan ring, tan slats beside it, a white breeze-block pier, a brown metal sheet roof
    "MW": dict(name="มินิมอลต่างระดับ ผนังขาวนวล ไม้ฝาสีน้ำตาลส้ม หน้าต่างกลมขอบไม้ หลังคาเหล็กรีดลอนน้ำตาล", feature="W43",
               tile="น้ำตาลช็อกโกแลต", frame=("ขาวนวล", (0.97, 0.96, 0.93)), wood=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)),
               band=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)), slats="left", fins=3, vent=True,
               ring=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)), breeze="front", arch=True),
    # หมาแหงนตลอดแนวขาว-ไม้ฝา (owner, 27 Dec «เพิ่มหลังคาทรงหมาแหงน ตลอดแนวด้วย»): the MW look under one lean-to
    # over the whole house, high at the front, the wall under it in tan siding
    "SW": dict(name="หมาแหงนตลอดแนว ผนังขาวนวล ไม้ฝาสีน้ำตาลส้ม หน้าต่างกลมขอบไม้ หลังคาเหล็กรีดลอนน้ำตาล", feature="W43",
               tile="น้ำตาลช็อกโกแลต", frame=("ขาวนวล", (0.97, 0.96, 0.93)), wood=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)),
               band=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)), slats="left", fins=0, vent=False,
               ring=("ไม้สีน้ำตาลส้ม", (0.80, 0.58, 0.42)), breeze="front"),
}
DEFAULT_KIT = KITS["D24"]
#: the kits a catalogue house wears without being a locked set (settings["facade_kit"])
FACADE_KITS = ("WS", "WO")
#: the kits whose facade pieces stand on a house under its own roof (no separate porch canopy)
WALL_KITS = ("GW", "SW")


def kit_of(data_or_settings) -> dict:
    """The look of the house's set (the D24 look for a minimal house that is not one of the sets)."""
    s = data_or_settings or {}
    s = s.get("settings", s) if "floors" in s or "settings" in s else s
    s = s or {}
    if str(s.get("house_set") or "") in KITS:
        return KITS[str(s["house_set"])]
    return KITS.get(str(s.get("facade_kit") or ""), DEFAULT_KIT)


def locked(settings) -> dict:
    """The settings a locked set keeps whatever is changed on the panel (``set_lock`` off to free them)."""
    code = str((settings or {}).get("house_set") or "")
    if code not in KITS or (settings or {}).get("set_lock") is False:
        return {}
    k = KITS[code]
    if k.get("roof") == "gable":                     # J11: one gable over the whole plan, porch included
        return {"roof": "gable", "overhang": 0.6, "pitch": 30.0, "roof_mode": "bbox", "mini_facade": True,
                "siding": False, "canopy": True, "tile_color": k["tile"]}
    return {"roof": "mini4", "overhang": 1.0, "mini_facade": True, "siding": True, "canopy": True,
            "tile_color": k["tile"]}


def set_settings(code) -> dict:
    """What a set puts in the file's settings when it is placed on the plan."""
    k = KITS[code]
    out = dict(locked({"house_set": code}), house_set=code, set_lock=True)
    if k.get("roof") != "gable":
        out["roof"] = "mini4"
    return out


def own_canopy(s) -> bool:
    """The porch (and car port) under the set's own canopy, the house roof stopping at it: มินิมอล ชุดที่ 4
    and a locked gable set (J11, its tile skirt over the porch)."""
    s = s or {}
    if int(s.get("minimal") or 0) == 4 or str(s.get("facade_kit") or "") in FACADE_KITS:
        return True
    return KITS.get(str(s.get("house_set") or ""), {}).get("roof") == "gable" and s.get("set_lock") is not False


def _B():
    from core import wanic_building as B
    return B


def is_canopied(room) -> bool:
    n = str((room or {}).get("name") or "")
    return any(w in n for w in PORCH_WORDS) or n.startswith(CARPORT_WORDS)


def active(data) -> bool:
    s = _B().settings_of(data)
    # GW (27 Dec): the slat wall, ring and breeze pier on the front bedroom, the porch under the house's own gable
    return (own_canopy(s) or str(s.get("facade_kit") or "") in WALL_KITS) and s.get("roof") in _B().ROOF_TYPES \
        and s.get("mini_facade", True)


def roofed_rooms(rooms) -> list:
    """The ground-floor rooms under the house roof: all but the porch and the car port (they take a canopy)."""
    return [r for r in rooms if not is_canopied(r)]


def _f(r, k):
    return float(r[k])


# ---------------------------------------------------------------------------
# pieces (pure): {"kind", "p0", "u", "boxes": [(s0, s1, d0, d1, z0, z1)] | "prism": [...], "len"/"area"}
# ---------------------------------------------------------------------------

def _house_rooms(data):
    floors = (data or {}).get("floors") or []
    if not floors:
        return [], []
    rooms = floors[0].get("rooms") or []
    return [r for r in rooms if not is_canopied(r)], rooms


def front_room(data):
    """The room the entry frame stands on: a house room on the front face (smallest y) — the one with a round
    window in its front wall, else the leftmost — or None."""
    house, _all = _house_rooms(data)
    if not house:
        return None
    y0 = min(_f(r, "y") for r in house)
    front = [r for r in house if abs(_f(r, "y") - y0) < 1e-6]
    from core import wanic_catalog as CAT
    ops = ((data.get("floors") or [{}])[0].get("openings") or [])

    feat = kit_of(data)["feature"]

    def round_in(r):
        for op in ops:
            sp = CAT.OPENING_TYPES.get(str(op.get("style") or ""), {})
            if (sp.get("shape") == "round" or op.get("style") == feat) and abs(float(op.get("y", -9)) - y0) < 0.05 and \
                    _f(r, "x") < float(op.get("x", -9)) < _f(r, "x") + _f(r, "w"):
                return True
        return False
    front.sort(key=lambda r: (not round_in(r), _f(r, "x")))
    return front[0]


def _canopy_dir(rm, rooms):
    """Outward normal of the porch's open front (the y0 edge when open, else its longest open edge)."""
    from core import wanic_porch as PO
    parts = PO._open_parts(rm, rooms)
    if not parts:
        return (0.0, -1.0)
    best = {}
    for a, b, n in parts:
        best[n] = best.get(n, 0.0) + math.hypot(b[0] - a[0], b[1] - a[1])
    if best.get((0.0, -1.0), 0.0) > 0.3:
        return (0.0, -1.0)
    return max(best.items(), key=lambda kv: kv[1])[0]


def pieces(data) -> list:
    if not active(data):
        return []
    B = _B()
    s = B.settings_of(data)
    H = float(s["floor_h"])
    half = float(B.library_of(data).get("C1", {}).get("b", 0.2)) / 2.0
    out = []
    house, rooms = _house_rooms(data)
    lines = B.roof_lines(data)
    fr = front_room(data)
    if fr is not None:
        xa, xb = _f(fr, "x") - half, _f(fr, "x") + _f(fr, "w") + half
        yo = _f(fr, "y") - half                          # the front face (outside of the columns)
        p0, u = (xa, yo), (1.0, 0.0)                     # s along x from xa, d = y
        W = xb - xa
        t, o = FRAME_T, FRAME_OUT
        frame = [(0.0, t, -o, 0.0, 0.05, H - t),         # jambs
                 (W - t, W, -o, 0.0, 0.05, H - t),
                 (0.0, W, -o, 0.0, H - t, H),            # head at the ring beam
                 (0.0, W, -o, 0.0, -0.15, 0.05)]         # ledge at the floor
        out.append({"kind": "frame", "p0": p0, "u": u, "boxes": frame,
                    "len": 2 * (H - t - 0.05) + 2 * W})
        kit = kit_of(data)
        # the feature window in the frame (a round one with a wood ring, as the references)
        from core import wanic_catalog as CAT
        feat = None
        for op in ((data.get("floors") or [{}])[0].get("openings") or []):
            sp_ = CAT.OPENING_TYPES.get(str(op.get("style") or ""), {})
            if (op.get("style") == kit["feature"] or sp_.get("shape") == "round") and \
                    abs(float(op.get("y", -9)) - _f(fr, "y")) < 0.05 and xa < float(op.get("x", -9)) < xb:
                feat = op
                break
        win = None
        if feat is not None:
            w_, h_, sill_ = B.opening_size(feat, s)
            win = (float(feat["x"]) - xa, w_, sill_ + h_ / 2, h_)
        sides = {"left": ("l",), "right": ("r",), "both": ("l", "r")}.get(kit["slats"], ("l",))
        if kit["slats"] == "full":
            # J11: the whole frame filled with oak slats on an oak board, the round window cut out of it
            a0, a1 = t + 0.02, W - t - 0.02
            zb, zt_ = 0.08, H - t - 0.02
            slats, k = [], 0
            while a0 + k * SLAT_SP + SLAT_W <= a1 + 1e-6:
                s0 = a0 + k * SLAT_SP
                k += 1
                if win is not None and abs(s0 + SLAT_W / 2 - win[0]) < win[1] / 2 + RING_W + 0.02:
                    zl_, zh_ = win[2] - win[3] / 2 - RING_W - 0.02, win[2] + win[3] / 2 + RING_W + 0.02
                    slats.append((s0, s0 + SLAT_W, -0.06, -0.01, zb, zl_))
                    slats.append((s0, s0 + SLAT_W, -0.06, -0.01, zh_, zt_))
                else:
                    slats.append((s0, s0 + SLAT_W, -0.06, -0.01, zb, zt_))
            area = (a1 - a0) * (zt_ - zb)
            if win is not None:
                area -= math.pi * (win[1] / 2 + RING_W) ** 2
            out.append({"kind": "slats", "p0": p0, "u": u, "boxes": slats, "area": area})
            if win is not None:
                sc, r_ = win[0], win[1] / 2 + RING_W + 0.02
                zl_, zh_ = win[2] - r_, win[2] + r_
                bd = [(a0, sc - r_, -0.012, 0.0, zb, zt_), (sc + r_, a1, -0.012, 0.0, zb, zt_),
                      (sc - r_, sc + r_, -0.012, 0.0, zb, zl_), (sc - r_, sc + r_, -0.012, 0.0, zh_, zt_)]
            else:
                bd = [(a0, a1, -0.012, 0.0, zb, zt_)]
            out.append({"kind": "board", "p0": p0, "u": u, "boxes": bd, "area": area})
            sides = ()
        if sides and W > 2 * t + len(sides) * SLAT_PANEL + 0.9:
            for side in sides:
                a0 = (t + 0.15) if side == "l" else (W - t - 0.15 - SLAT_PANEL)
                if win is not None and side == "l":        # clear of the window, 0.12 m off its edge
                    a0 = min(a0, win[0] - win[1] / 2 - 0.12 - SLAT_PANEL - RING_W)
                elif win is not None:
                    a0 = max(a0, win[0] + win[1] / 2 + 0.12 + RING_W)
                if a0 < t + 0.02 or a0 + SLAT_PANEL > W - t - 0.02:
                    continue
                slats, k = [], 0
                while k * SLAT_SP + SLAT_W <= SLAT_PANEL + 1e-6:
                    s0 = a0 + k * SLAT_SP
                    slats.append((s0, s0 + SLAT_W, -0.06, -0.01, 0.35, H - t - 0.35))
                    k += 1
                out.append({"kind": "slats", "p0": p0, "u": u, "boxes": slats,
                            "area": SLAT_PANEL * (H - t - 0.70)})
                # the solid wood-look board behind the slats (the references: one tall wood panel)
                out.append({"kind": "board", "p0": p0, "u": u,
                            "boxes": [(a0 - 0.03, a0 + SLAT_PANEL + 0.03, -0.012, 0.03, 0.30, H - t - 0.30)],
                            "area": (SLAT_PANEL + 0.06) * (H - t - 0.60)})
        if win is not None and CAT.OPENING_TYPES.get(str(feat.get("style")), {}).get("shape") == "round":
            sc, r_in, zc = win[0], win[1] / 2, win[2]
            r_out, n = r_in + RING_W, 24
            prisms = []
            for i in range(n):
                a1, a2 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
                prisms.append([(sc + r_in * math.cos(a1), zc + r_in * math.sin(a1)),
                               (sc + r_out * math.cos(a1), zc + r_out * math.sin(a1)),
                               (sc + r_out * math.cos(a2), zc + r_out * math.sin(a2)),
                               (sc + r_in * math.cos(a2), zc + r_in * math.sin(a2))])
            out.append({"kind": "ring", "p0": p0, "u": u, "ring": prisms, "d": (-0.05, 0.03),
                        "len": 2 * math.pi * (r_in + RING_W / 2), "n": 1})
        # the wood-look band over the frame: up to the soffit there
        zs = B.skin_z(xa + W / 2, yo + 0.05, lines["skin"]) if lines else None
        top = (zs - 0.30) if zs is not None else H + 0.8
        if top - H > 0.45:
            nf = int(kit["fins"])
            if nf:
                f0 = t + 0.20                    # clear of the corner column (owner, 8 Dec «เส้นที่เกินมา»)
                fins = [(f0 + i * FIN_SP, f0 + i * FIN_SP + FIN_W, -FIN_OUT - 0.035, -0.035, H, top)
                        for i in range(nf)]
                out.append({"kind": "fins", "p0": p0, "u": u, "boxes": fins, "len": nf * (top - H)})
            if kit["vent"]:
                zc, sc = (H + top) / 2, W * 0.55
                out.append({"kind": "vent", "p0": p0, "u": u,
                            "boxes": [(sc - VENT_W / 2, sc + VENT_W / 2, -0.04, 0.0, zc - VENT_H / 2,
                                       zc + VENT_H / 2)], "n": 1})
    # the porch / car port canopy roof
    if kit_of(data).get("skirt"):
        # J11: the gable's front slope runs on down past its eave over the porch — a low skirt of the same
        # tiles, as wide as the porch (owner's references «ชายหลังคาต่ำคลุมระเบียง»)
        ev = [(a, b) for a, b in (lines or {}).get("eave", []) if abs(a[1] - b[1]) < 1e-6]
        for rm in (r for r in rooms if is_canopied(r)):
            if not ev:
                break
            a, b = min(ev, key=lambda e: e[0][1])
            ye, ze = a[1], a[2]
            tan = math.tan(math.radians(float(s["pitch"])))
            back = 0.30                          # tucked up under the main tiles: one roof, not an awning
            L = SKIRT_L + back
            wid = _f(rm, "w") + 2 * half + 0.20
            p0 = (_f(rm, "x") - half - 0.10, ye + back)
            zt = ze + back * tan - 0.01
            zo = zt - L * tan
            sheet = [(0.0, zt - 0.02), (L, zo - 0.02), (L, zo - TILE_T), (0.0, zt - TILE_T)]
            courses = []                         # the tile courses: each lap a wedge, thick at its foot
            n_c = max(int(math.ceil(L / TILE_LAP)), 1)
            for i in range(n_c):
                a_, b_ = L * i / n_c, L * (i + 1) / n_c
                za, zb = zt - a_ * tan, zt - b_ * tan
                courses.append(("tile", [(a_, za - 0.02), (b_, zb - 0.02), (b_, zb + 0.035), (a_, za + 0.005)]))
            sof = [(0.0, zt - 0.20), (L, zo - 0.20), (L, zo - 0.212), (0.0, zt - 0.212)]
            fascia = [(L - 0.025, zo), (L, zo), (L, zo - 0.22), (L - 0.025, zo - 0.22)]
            out.append({"kind": "porch_roof", "p0": p0, "u": (0.0, -1.0), "w": wid,
                        "prisms": [("sheet", sheet)] + courses + [("soffit", sof), ("fascia", fascia)],
                        "area": L / math.cos(math.radians(float(s["pitch"]))) * wid, "L": L, "wid": wid,
                        "room": str(rm.get("name") or ""), "skirt": True})
    for rm in (r for r in rooms if is_canopied(r) and not kit_of(data).get("skirt")):
        nx, ny = _canopy_dir(rm, rooms)
        nb = (-ny, nx)
        cx, cy = _f(rm, "x") + _f(rm, "w") / 2, _f(rm, "y") + _f(rm, "d") / 2
        depth = (_f(rm, "d") if abs(ny) > 0.5 else _f(rm, "w")) + 2 * half
        wid = (_f(rm, "w") if abs(ny) > 0.5 else _f(rm, "d")) + 2 * half
        p0 = (cx - nx * depth / 2 - nb[0] * wid / 2, cy - ny * depth / 2 - nb[1] * wid / 2)
        L = depth + CANOPY_OVER
        tan = math.tan(math.radians(CANOPY_PITCH))
        zt = H + CANOPY_RISE
        zo = zt - L * tan
        sheet = [(0.0, zt), (L, zo), (L, zo - SHEET_T), (0.0, zt - SHEET_T)]
        sof = [(0.0, zt - SOFFIT_DROP), (L, zo - SOFFIT_DROP), (L, zo - SOFFIT_DROP - 0.012),
               (0.0, zt - SOFFIT_DROP - 0.012)]
        fascia = [(L - 0.025, zo + 0.02), (L, zo + 0.02), (L, zo - SOFFIT_DROP - 0.03),
                  (L - 0.025, zo - SOFFIT_DROP - 0.03)]
        # the frame the BOQ bills, drawn (owner 18 Dec images 445–447): edge beams round it, rafters down the
        # slope every RAFTER_SP, purlins across them under the sheet; the sides closed by the fascia board
        W_ = wid + 0.10
        d0, d1 = -0.05, W_ - 0.05

        def band(a_, b_, lo, hi):                    # a piece of the slope from s = a_ to b_, lo…hi under the sheet
            return [(a_, zt - a_ * tan - lo), (b_, zt - b_ * tan - lo), (b_, zt - b_ * tan - hi), (a_, zt - a_ * tan - hi)]
        top_ = SHEET_T
        frame = [(band(0.0, 0.05, top_, top_ + 0.10), d0, d1),                       # back edge beam
                 (band(L - 0.075, L - 0.025, top_, top_ + 0.10), d0, d1),            # front edge beam
                 (band(0.0, L - 0.025, top_, top_ + 0.10), d0 + 0.025, d0 + 0.075),  # side edge beams
                 (band(0.0, L - 0.025, top_, top_ + 0.10), d1 - 0.075, d1 - 0.025)]
        n_r = int(math.ceil((W_ - 0.15) / RAFTER_SP - 1e-9))
        for i in range(1, n_r):                      # rafters between the side beams
            dc = d0 + 0.05 + (W_ - 0.10) * i / n_r
            frame.append((band(0.05, L - 0.075, top_ + 0.05, top_ + 0.10), dc - 0.025, dc + 0.025))
        n_p = max(int(math.ceil((L - 0.10) / CANOPY_PURLIN_SP - 1e-9)), 1)
        for i in range(1, n_p):                      # purlins on the rafters, under the sheet
            sc = 0.05 + (L - 0.125) * i / n_p
            frame.append((band(sc - 0.025, sc + 0.025, top_, top_ + 0.05), d0 + 0.075, d1 - 0.075))
        side = [(0.0, zt + 0.02), (L, zo + 0.02), (L, zo - SOFFIT_DROP - 0.03), (0.0, zt - SOFFIT_DROP - 0.03)]
        sides = [(side, d0 - 0.025, d0), (side, d1, d1 + 0.025)]
        out.append({"kind": "porch_roof", "p0": p0, "u": (nx, ny), "w": wid + 0.10,
                    "prisms": [("sheet", sheet), ("soffit", sof), ("fascia", fascia)],
                    "frame": frame, "sides": sides, "n_purlin": n_p - 1,
                    "area": L / math.cos(math.radians(CANOPY_PITCH)) * (wid + 0.10), "L": L, "wid": wid + 0.10,
                    "room": str(rm.get("name") or "")})
    # the breeze-block pier (เสาบล็อกช่องลม) at the porch's outer back corner, white, square holes
    kit_ = kit_of(data)
    for rm in (r for r in rooms if is_canopied(r) and any(w_ in str(r.get("name", "")) for w_ in PORCH_WORDS)):
        if kit_.get("breeze") == "front":      # J11: a pier at each front corner of the porch
            rows = int((H - 0.30) // (BREEZE_HOLE * 1.6))
            side = _open_side(rm, house)
            extra = _arch_or_counter(kit_, rm, side, half, H, rows)
            out += extra
            for xc in (_f(rm, "x") + half, _f(rm, "x") + _f(rm, "w") - half - BREEZE_W):
                if kit_.get("arch") and extra and (xc < _f(rm, "x") + half + 1e-6) == (side == "l"):
                    continue                     # MW: the arched wall stands where that pier was
                stone = kit_.get("pier") == "stone"      # GW: the porch piers clad in stone, as its pictures
                out.append({"kind": "stone" if stone else "breeze", "p0": (xc, _f(rm, "y") - half), "u": (1.0, 0.0),
                            "boxes": [(0.0, BREEZE_W, 0.0, BREEZE_D, 0.0, H)] if stone else
                            breeze_boxes(H, rows, 0.0, BREEZE_D), "holes": [],
                            "area": BREEZE_W * H, "room": str(rm.get("name") or "")})
            continue
        hx = [(_f(h, "x"), _f(h, "x") + _f(h, "w")) for h in house]
        xr = _f(rm, "x") + _f(rm, "w")
        outer_right = not any(abs(a - xr) < 1e-6 for a, _b in hx)
        yb = _f(rm, "y") + _f(rm, "d")                       # the porch's back wall line
        xc = (xr - half - BREEZE_W) if outer_right else (_f(rm, "x") + half)
        p0b = (xc, yb - half)
        rows = int((H - 0.30) // (BREEZE_HOLE * 1.6))
        out.append({"kind": "breeze", "p0": p0b, "u": (1.0, 0.0),
                    "boxes": breeze_boxes(H, rows, -BREEZE_D, 0.0), "holes": [],
                    "area": BREEZE_W * H, "room": str(rm.get("name") or "")})
    if str(s.get("facade_kit") or "") in WALL_KITS:     # GW: the porch under the house's own gable, no canopy
        out = [p_ for p_ in out if p_["kind"] != "porch_roof"]
    lap_porch_roofs(out, house)
    return out


#: the inner porch roof over the outer one where they overlap: its sheet this far clear above the other's sheet (m)
LAP_CLEAR = 0.05


def _shift_z(pc, dz):
    """Every (s, z) of a porch roof's prisms, frame and side boards ``dz`` higher."""
    up = lambda pts: [(a, z + dz) for a, z in pts]          # noqa: E731
    pc["prisms"] = [(w_, up(pts)) for w_, pts in pc["prisms"]]
    pc["frame"] = [(up(pts), a_, b_) for pts, a_, b_ in pc.get("frame") or []]
    pc["sides"] = [(up(pts), a_, b_) for pts, a_, b_ in pc.get("sides") or []]
    pc["lift"] = pc.get("lift", 0.0) + dz


def _plan_box(pc):
    """(x0, y0, x1, y1) of a porch roof in plan: ``L`` out along ``u`` from ``p0``, across −0.05 … w − 0.05."""
    (px, py), (ux, uy) = pc["p0"], pc["u"]
    nx, ny = -uy, ux
    pts = [(px + ux * s_ + nx * d_, py + uy * s_ + ny * d_) for s_ in (0.0, pc["L"]) for d_ in (-0.05, pc["w"] - 0.05)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _sheet_z(pc, x, y):
    """The top of a porch roof's sheet over the plan point (x, y)."""
    (px, py), (ux, uy) = pc["p0"], pc["u"]
    pts = dict(pc["prisms"])["sheet"]
    (s0, z0), (s1, z1) = pts[0], pts[1]
    s_ = min(max((x - px) * ux + (y - py) * uy, s0), s1)
    return z0 + (z1 - z0) * (s_ - s0) / ((s1 - s0) or 1.0)


def lap_porch_roofs(out, house) -> int:
    """กันสาดซ้อน (owner 28 Dec image 545 «กันสาด ชุดในจะอยู่ด้านบน น้ำฝนจะได้ไหลได้»): where two porch roofs
    overlap in plan (an L of porches, or two side by side sloping different ways), the inner one — the nearer the
    middle of the house — is raised until its sheet clears the outer one's sheet over the whole overlap by
    :data:`LAP_CLEAR`, so it laps OVER the outer and its rain runs onto it, never under it. → how many were raised."""
    roofs = [p_ for p_ in out if p_.get("kind") == "porch_roof" and not p_.get("skirt") and "L" in p_]
    if len(roofs) < 2:
        return 0
    xs = [v for h in house for v in (_f(h, "x"), _f(h, "x") + _f(h, "w"))] or [0.0]
    ys = [v for h in house for v in (_f(h, "y"), _f(h, "y") + _f(h, "d"))] or [0.0]
    mid = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)

    def centre(pc):
        b = _plan_box(pc)
        return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    n = 0
    for _ in range(3):                                       # a chain of three settles in a few rounds
        moved = False
        for i, a in enumerate(roofs):
            for b in roofs[i + 1:]:
                ba, bb = _plan_box(a), _plan_box(b)
                ox0, oy0, ox1, oy1 = max(ba[0], bb[0]), max(ba[1], bb[1]), min(ba[2], bb[2]), min(ba[3], bb[3])
                if ox1 - ox0 < 0.02 or oy1 - oy0 < 0.02:
                    continue
                inner, outer = sorted((a, b), key=lambda pc: math.dist(centre(pc), mid))
                corners = [(x, y) for x in (ox0, ox1) for y in (oy0, oy1)]
                need = max(_sheet_z(outer, x, y) - (_sheet_z(inner, x, y) - SHEET_T) for x, y in corners) + LAP_CLEAR
                if need > 1e-4:
                    _shift_z(inner, need)
                    n += 1
                    moved = True
        if not moved:
            break
    return n


def _open_side(rm, house):
    """"l" / "r": the porch's end that no room of the house closes (its open end), else None."""
    y0, y1 = _f(rm, "y"), _f(rm, "y") + _f(rm, "d")
    x0, x1 = _f(rm, "x"), _f(rm, "x") + _f(rm, "w")
    near = [h for h in house if _f(h, "y") < y1 - 1e-6 and _f(h, "y") + _f(h, "d") > y0 + 1e-6]
    if not any(abs(_f(h, "x") + _f(h, "w") - x0) < 1e-6 for h in near):
        return "l"
    if not any(abs(_f(h, "x") - x1) < 1e-6 for h in near):
        return "r"
    return None


def _arch_or_counter(kit_, rm, side, half, H, rows) -> list:
    """MW: the white wall with the arched opening and its breeze-block screen at the porch's open end;
    GW: the wood counter along that end from the stone post back to the house wall (owner 27 Dec pictures)."""
    if side is None or not (kit_.get("arch") or kit_.get("counter")):
        return []
    x0, x1 = _f(rm, "x"), _f(rm, "x") + _f(rm, "w")
    ya, yb = _f(rm, "y") - half, _f(rm, "y") + _f(rm, "d") - half      # front face → the house wall's face
    L = yb - ya
    name = str(rm.get("name") or "")
    out = []
    if kit_.get("arch") and L > 1.0:
        p0, t = ((x0 if side == "l" else x1) - half, ya), 2 * half
        e0, e1 = 0.25, L - 0.20                          # the opening's jambs
        r_ = (e1 - e0) / 2
        spring = max(min(H - 0.30 - r_, H - 0.80), 0.6)
        c = (e0 + e1) / 2
        boxes = [(0.0, e0, -t, 0.0, 0.0, H), (e1, L, -t, 0.0, 0.0, H)]
        n = 16
        for k in range(n):                               # the arch, in thin slices to the head of the wall
            a, b = e0 + (e1 - e0) * k / n, e0 + (e1 - e0) * (k + 1) / n
            m = (a + b) / 2
            z = spring + math.sqrt(max(r_ * r_ - (m - c) ** 2, 0.0))
            boxes.append((a, b, -t, 0.0, min(z, H - 0.02), H))
        area = L * H - ((e1 - e0) * spring + math.pi * r_ * r_ / 2)
        out.append({"kind": "arch", "p0": p0, "u": (0.0, 1.0), "boxes": boxes, "holes": [], "area": area,
                    "room": name})
        # the breeze-block screen at the back of the opening, as the pictures
        sw = min(0.80, (e1 - e0) / 2)
        lat = []
        ncol = max(int(round(sw / BREEZE_W)), 1)
        for j in range(ncol):
            s0 = e1 - (j + 1) * BREEZE_W
            for bx_ in breeze_boxes(spring, int((spring - 0.30) // (BREEZE_HOLE * 1.6)), -half - 0.05, -half + 0.05):
                lat.append((bx_[0] + s0,) + (bx_[1] + s0,) + tuple(bx_[2:]))
        out.append({"kind": "lattice", "p0": p0, "u": (0.0, 1.0), "boxes": lat, "holes": [],
                    "area": ncol * BREEZE_W * spring, "room": name})
    if kit_.get("counter") and L > 0.9:
        xs = (x0 + half) if side == "l" else (x1 - half - COUNTER_W)
        a = BREEZE_D                                     # from the back of the stone post
        out.append({"kind": "counter", "p0": (xs + COUNTER_W, ya), "u": (0.0, 1.0),
                    "boxes": [(a, L, 0.0, COUNTER_W, COUNTER_Z, COUNTER_Z + COUNTER_T)],
                    "holes": [], "len": L - a, "room": name})
    return out


#: the holes of a breeze-block pier: two square holes a row, BREEZE_HOLE high every 1.6 × BREEZE_HOLE
BREEZE_COLS = ((0.10, 0.19), (0.22, 0.31))


def breeze_boxes(H, rows, y0, y1) -> list:
    """เสาบล็อกช่องลม with holes right through (owner 20 Dec «ช่องเจาะทะลุแบบนี้ครับ»): the solid bands between
    the rows of holes and, in each row, the mullions beside the holes — the holes themselves left open, from
    the front face to the back."""
    out = []
    z = 0.0
    for j in range(rows):
        za = 0.25 + j * BREEZE_HOLE * 1.6
        zb = za + BREEZE_HOLE
        if za > z + 1e-6:
            out.append((0.0, BREEZE_W, y0, y1, z, za))
        x = 0.0
        for c0, c1 in BREEZE_COLS:
            if c0 > x + 1e-6:
                out.append((x, c0, y0, y1, za, zb))
            x = c1
        if BREEZE_W > x + 1e-6:
            out.append((x, BREEZE_W, y0, y1, za, zb))
        z = zb
    if H > z + 1e-6:
        out.append((0.0, BREEZE_W, y0, y1, z, H))
    return out


def members(data) -> list:
    """The pieces as painted groups (building frame: ground floor at z = 0)."""
    B = _B()
    out = []
    kit = kit_of(data)
    white = {"color": B.MINI_WHITE, "mat": "สีทาภายนอก ขาว"}
    paint_ = {"color": kit["frame"][1], "mat": f"สีทาภายนอก {kit['frame'][0]}"}
    oak = {"color": kit["wood"][1], "mat": f"ไม้สำเร็จรูปลายไม้ {kit['wood'][0]}"}
    dark = kit["tile"] == "เทาดำ"
    grey = {"color": (0.24, 0.25, 0.27) if dark else B.MINI_GREY, "mat": "เมทัลชีท/เชิงชาย สีตามชุด"}
    names = {"frame": ("ซุ้มกรอบหน้า", FRAME_TEXT, paint_), "slats": ("ระแนงไม้ตกแต่ง", SLAT_TEXT, oak),
             "fins": ("ครีบตั้งตกแต่ง", FIN_TEXT, paint_), "vent": ("ช่องระบายอากาศ", VENT_TEXT, white),
             "board": ("แผ่นผนังไม้หลังระแนง", BOARD_TEXT, oak),
             "ring": ("ขอบไม้หน้าต่างกลม" if not kit.get("ring") else "ขอบหน้าต่างกลม",
                      RING_WHITE_TEXT if kit.get("ring") else RING_TEXT,
                      {"color": kit["ring"][1], "mat": f"ขอบหน้าต่างกลม สี{kit['ring'][0]}"} if kit.get("ring") else oak),
             "breeze": ("เสาบล็อกช่องลม", BREEZE_TEXT, white),
             "stone": ("เสาระเบียงกรุหิน", STONE_TEXT, {"color": STONE_COLOR, "mat": "หินธรรมชาติกรุผนัง"}),
             "arch": ("ผนังซุ้มโค้งระเบียง", ARCH_TEXT, paint_),
             "lattice": ("ผนังบล็อกช่องลม", LATTICE_TEXT, white),
             "counter": ("เคาน์เตอร์ไม้ระเบียง", COUNTER_TEXT, oak)}
    hole = {"color": (0.30, 0.30, 0.31), "mat": "ช่องลม"}
    for pc in pieces(data):
        k = pc["kind"]
        bx = B._Boxes(pc["p0"], pc["u"], 0.0)
        if k == "porch_roof" and pc.get("skirt"):
            from core.wanic_catalog import TILE_COLORS
            tile_ = {"color": TILE_COLORS.get(kit["tile"]) or B.MINI_GREY, "mat": f"กระเบื้องคอนกรีต สี{kit['tile']}"}
            for what, pts in pc["prisms"]:
                bx.prism(pts, -0.05, pc["w"] - 0.05,
                         {"sheet": tile_, "tile": tile_, "soffit": white, "fascia": white}[what])
            name, text = "ชายหลังคาคลุมระเบียง", SKIRT_TEXT
            info = [("ชนิด", text), ("คลุม", pc["room"]), ("พื้นที่", f"{pc['area']:.2f} ตร.ม."),
                    ("รายการ BOQ", "หมวด 7 งานหลังคา")]
            kind = "canopy"
        elif k == "porch_roof":
            paint = {"sheet": grey, "soffit": white, "fascia": grey}
            for what, pts in pc["prisms"]:
                bx.prism(pts, -0.05, pc["w"] - 0.05, paint[what])
            steel_ = {"color": (0.30, 0.31, 0.33), "mat": "เหล็กกล่อง ทาสีกันสนิม + สีจริง"}
            for pts, a_, b_ in pc.get("frame") or []:
                bx.prism(pts, a_, b_, steel_)
            for pts, a_, b_ in pc.get("sides") or []:
                bx.prism(pts, a_, b_, grey)
            name, text = "หลังคาระเบียง", ROOF_TEXT
            info = [("ชนิด", text), ("คลุม", pc["room"]), ("พื้นที่", f"{pc['area']:.2f} ตร.ม."),
                    ("รายการ BOQ", "หมวด 7 งานหลังคา · ว480 2.1.8")]
            kind = "canopy"
        else:
            name, text, paint = names[k]
            for b in pc.get("boxes") or []:
                bx.box(*b, paint)
            for b in pc.get("holes") or []:
                bx.box(*b, hole)
            for pts in pc.get("ring") or []:
                bx.prism(pts, pc["d"][0], pc["d"][1], paint)
            info = [("ชนิด", text), ("รายการ BOQ", "หมวด 6 งานผนัง/ตกแต่งภายนอก")]
            kind = "facade"
        g = bx.group(name, "structure", kind, name, "IfcRoof" if k == "porch_roof" else "IfcCovering")
        if g is not None:
            B._tag(g, "structure", kind, name, info)
            out.append(g)
    return out


def box_kg(b, h, th) -> float:
    """Steel box b × h × th (m): kg per metre."""
    return 7850.0 * (2 * (b + h) - 4 * th) * th


RAFTER_SP = 0.60


def quantities(data) -> list:
    """[(desc, qty, unit, lab_code, basis, mat_key)] — the BOQ of the same pieces, every item on its own
    line (owner, 8 Dec «ถอด BOQ ได้ทุกรายการ»): the frame and its paint, the slats, the fins, the vent and, for
    every porch / car port roof, its steel frame, sheet, soffit, fascia and flashing."""
    kit = kit_of(data)
    rows = []
    fr_len = sl_area = fin_len = bd_area = ring_len = br_h = 0.0
    n_vent = n_ring = n_br = n_st = 0
    st_h = arch_a = lat_a = ctr_l = 0.0
    for pc in pieces(data):
        k = pc["kind"]
        if k == "frame":
            fr_len += pc["len"]
        elif k == "slats":
            sl_area += pc["area"]
        elif k == "fins":
            fin_len += pc["len"]
        elif k == "vent":
            n_vent += int(pc["n"])
        elif k == "board":
            bd_area += pc["area"]
        elif k == "ring":
            ring_len += pc["len"]
            n_ring += 1
        elif k == "breeze":
            br_h += pc["area"] / BREEZE_W
            n_br += 1
        elif k == "stone":
            st_h += pc["area"] / BREEZE_W
            n_st += 1
        elif k == "arch":
            arch_a += pc["area"]
        elif k == "lattice":
            lat_a += pc["area"]
        elif k == "counter":
            ctr_l += pc["len"]
    if fr_len > 0:
        rows.append((FRAME_TEXT, round(fr_len, 3), "ม.", "", "ความยาวเสาซุ้ม 2 ข้าง + ทับหลัง + ธรณี", ""))
        rows.append((FRAME_PAINT_TEXT, round(fr_len * (2 * FRAME_OUT + FRAME_T), 3), "ตร.ม.", "",
                     f"ความยาวซุ้ม × (ยื่น 2 ข้าง + หน้า) · สี{kit['frame'][0]}", ""))
    if sl_area > 0:
        rows.append((SLAT_TEXT, round(sl_area, 3), "ตร.ม.", "2.2.1",
                     f"แผงระแนงข้างหน้าต่างเด่นของซุ้ม · ลาย{kit['wood'][0]}", ""))
    if fin_len > 0:
        rows.append((FIN_TEXT, round(fin_len, 3), "ม.", "",
                     f"{kit['fins']} ครีบ บนแถบไม้ฝาใต้ฝ้าชายคา · สี{kit['frame'][0]}", ""))
    if n_vent:
        rows.append((VENT_TEXT, float(n_vent), "ชุด", "", "เหนือซุ้มกรอบหน้า", ""))
    if bd_area > 0:
        rows.append((BOARD_TEXT, round(bd_area, 3), "ตร.ม.", "2.2.1", f"แผ่นหลังระแนง · ลาย{kit['wood'][0]}", ""))
    if ring_len > 0:
        rows.append((RING_WHITE_TEXT if kit.get("ring") else RING_TEXT, round(ring_len, 3), "ม.", "", f"{n_ring} วง รอบหน้าต่างกลม (ความยาวเส้นกลาง)", ""))
    if br_h > 0:
        rows.append((BREEZE_TEXT, round(br_h, 3), "ม.", "", f"{n_br} ต้น สูงจากพื้นถึงคานบน ข้างระเบียง", ""))
    if st_h > 0:
        rows.append((STONE_TEXT, round(st_h * 2 * (BREEZE_W + BREEZE_D), 3), "ตร.ม.", "",
                     f"{n_st} ต้น × สูง × เส้นรอบรูป 4 ด้าน ข้างระเบียง", ""))
    if arch_a > 0:
        rows.append((ARCH_TEXT, round(arch_a, 3), "ตร.ม.", "",
                     "ยาวผนัง × สูง − ช่องโค้ง (สี่เหลี่ยมใต้จุดเริ่มโค้ง + ครึ่งวงกลม) ข้างระเบียง", ""))
    if lat_a > 0:
        rows.append((LATTICE_TEXT, round(lat_a, 3), "ตร.ม.", "", "กว้างแผง × สูงถึงจุดเริ่มโค้ง ในซุ้มโค้ง", ""))
    if ctr_l > 0:
        rows.append((COUNTER_TEXT, round(ctr_l, 3), "ม.", "", "ยาวจากหลังเสาระเบียงถึงผนังบ้าน", ""))
    st_area = 0.0
    if active(data):
        from core import wanic_porch as PO
        for p_ in PO.porch_of(data):
            st = p_.get("steps")
            if st and p_["floor"] == 0:
                st_area += st["w"] * (st["n"] - 1) * st["g"] + st["w"] * st["n"] * st["R"]
    if st_area > 0:
        rows.append((STEP_TEXT, round(st_area, 3), "ตร.ม.", "", "กว้างบันได × (ลูกนอน + ลูกตั้งทุกขั้น)", ""))
    kg = sheet = soffit = fascia = flash = 0.0
    rooms_ = []
    for pc in pieces(data):
        if pc["kind"] != "porch_roof":
            continue
        L, w = pc["L"], pc["wid"]
        if pc.get("skirt"):
            n_r = int(math.ceil(w / RAFTER_SP - 1e-9)) + 1
            kg_ = (n_r * L + w * math.ceil(L / 0.32)) * box_kg(0.05, 0.05, 0.0023) * 1.05
            rows.append((SKIRT_STEEL_TEXT, round(kg_, 2), "กก.", "1.11.1",
                         f"จันทันต่อทุก {RAFTER_SP:.2f} ม. ยาว {L:.2f} ม. + แปทุก 0.32 ม. (เผื่อ 5%) · {pc['room']}",
                         "เหล็กรูปพรรณ (ทั่วไป)"))
            rows.append((SKIRT_TEXT, round(pc["area"], 3), "ตร.ม.", "", f"พื้นที่ตามลาด {L:.2f} ม. × กว้าง {w:.2f} ม. · {pc['room']}", ""))
            rows.append((ROOF_FASCIA_TEXT, round(w + 2 * L, 3), "ม.", "2.1.10a", "หน้า + 2 ข้าง ชายหลังคาคลุมระเบียง", ""))
            continue
        n_r = int(math.ceil(w / RAFTER_SP - 1e-9)) + 1
        kg += (2 * L + 2 * w) * box_kg(0.10, 0.05, 0.0023) + n_r * L * box_kg(0.05, 0.05, 0.0023)
        kg += int(pc.get("n_purlin") or 0) * w * box_kg(0.05, 0.05, 0.0023)          # แป (owner 18 Dec)
        sheet += pc["area"]
        soffit += L * w
        fascia += w + 2 * L
        flash += w
        rooms_.append(pc["room"])
    if sheet > 0:
        on = " + ".join(rooms_)
        rows.append((ROOF_STEEL_TEXT, round(kg * 1.05, 2), "กก.", "1.11.1",
                     f"คานริม 4 ด้าน + จันทันทุก {RAFTER_SP:.2f} ม. + แปทุก {CANOPY_PURLIN_SP:.2f} ม. "
                     f"× น้ำหนักต่อเมตร (เผื่อ 5%) · {on}",
                     "เหล็กรูปพรรณ (ทั่วไป)"))
        rows.append((ROOF_TEXT, round(sheet, 3), "ตร.ม.", "2.1.8",
                     f"พื้นที่ตามลาด ยื่นพ้นเสา {CANOPY_OVER:.2f} ม. ลาด {CANOPY_PITCH:g}° · {on}", ""))
        rows.append((ROOF_SOFFIT_TEXT, round(soffit, 3), "ตร.ม.", "", f"พื้นที่ใต้หลังคาระเบียง · {on}", ""))
        rows.append((ROOF_FASCIA_TEXT, round(fascia, 3), "ม.", "2.1.10a", "หน้า + 2 ข้าง", ""))
        rows.append((ROOF_FLASH_TEXT, round(flash, 3), "ม.", "", "แนวหลังคาชนผนังบ้าน", ""))
    return rows


# ---------------------------------------------------------------------------
# ready-made plans (front = y 0, x to the right): rooms, openings, settings
# ---------------------------------------------------------------------------

def _o(t, x, y, style=None):
    d = {"type": t, "x": x, "y": y}
    if style:
        d["style"] = style
    return d


ROUND, TALL, PAIR, SLIDE, BACK = "W43", "W12", "W13", "D10", "D6"

_D23_ROOMS = [("ห้องนอน", 0, 0, 3, 3.5), ("ห้องน้ำ", 0, 3.5, 3, 1.5), ("ห้องนอน", 0, 5, 3, 3.5),
              ("ระเบียง", 3, 0, 3, 1.5), ("ห้องนั่งเล่น", 3, 1.5, 3, 3.5), ("ห้องน้ำ", 4.5, 5, 1.5, 1.5),
              ("ห้องรับประทานอาหาร", 3, 5, 1.5, 1.5), ("ห้องครัว", 3, 6.5, 3, 2)]
_D23_OPS = [_o("window", 1.9, 0, ROUND), _o("door", 4.5, 1.5, SLIDE), _o("window", 0, 1.75, TALL),
            _o("window", 0, 6.75, TALL), _o("window", 0, 4.25, "W31"), _o("window", 6, 3.25, PAIR),
            _o("window", 6, 5.75, "W31"), _o("door", 3.75, 8.5, BACK), _o("window", 5.0, 8.5, PAIR),
            _o("door", 1.5, 3.5, "D3"), _o("door", 3, 2.5), _o("door", 3, 6.25), _o("door", 5.25, 6.5, "D3"),
            _o("door", 3.75, 5), _o("door", 3.75, 6.5)]

#: the plans as the reference houses (owner, 8 Dec «ออกแบบให้เหมือนที่สุด ทั้งสี ยื่น วัสดุ»)
SETS = {
    "D24": ("D24 · 2 ห้องนอน 1 ห้องน้ำ · 6.00 × 8.50 ม.",
            [("ห้องนอน", 0, 0, 3, 3.5), ("ห้องน้ำ", 0, 3.5, 3, 1.5), ("ห้องนอน", 0, 5, 3, 3.5),
             ("ระเบียง", 3, 0, 3, 1.5), ("ห้องนั่งเล่น", 3, 1.5, 3, 3.5), ("ห้องครัว", 3, 5, 3, 3.5)],
            [_o("window", 1.9, 0, ROUND), _o("door", 4.5, 1.5, SLIDE), _o("window", 0, 1.2, TALL),
             _o("window", 0, 2.4, TALL), _o("window", 0, 4.25, "W31"), _o("window", 0, 6.75, TALL),
             _o("window", 1.5, 8.5, PAIR), _o("window", 6, 3.25, PAIR), _o("door", 3.75, 8.5, BACK),
             _o("window", 5.0, 8.5, PAIR), _o("door", 1.5, 3.5, "D3"), _o("door", 3, 2.5),
             _o("door", 3, 6.25), _o("door", 4.5, 5)]),
    "D23": ("D23 · 2 ห้องนอน 2 ห้องน้ำ · 6.00 × 8.50 ม.", _D23_ROOMS, _D23_OPS),
    "D23B": ("D23 ฟ้า · 2 ห้องนอน 2 ห้องน้ำ · 6.00 × 8.50 ม. · โทนฟ้า", _D23_ROOMS, _D23_OPS),
    "D35": ("D35 · 3 ห้องนอน 2 ห้องน้ำ · 6.00 × 10.50 ม.",
            [("ห้องนอน", 0, 0, 3, 3.5), ("ห้องน้ำ", 0, 3.5, 3, 1.5), ("ห้องนอน", 0, 5, 3, 3),
             ("ห้องครัว", 0, 8, 3, 2.5), ("ระเบียง", 3, 0, 3, 1.5), ("ห้องนั่งเล่น", 3, 1.5, 3, 3.5),
             ("ห้องน้ำ", 3, 5, 3, 1.5), ("ห้องนอน", 3, 6.5, 3, 4)],
            [_o("window", 1.9, 0, ROUND), _o("door", 4.5, 1.5, SLIDE), _o("window", 0, 1.75, TALL),
             _o("window", 0, 6.5, TALL), _o("window", 0, 4.25, "W31"), _o("window", 6, 3.25, PAIR),
             _o("window", 6, 8.5, PAIR), _o("window", 6, 5.75, "W31"), _o("door", 1.5, 10.5, BACK),
             _o("window", 4.5, 10.5, PAIR), _o("door", 1.5, 3.5, "D3"), _o("door", 3, 2.5),
             _o("door", 1.5, 8), _o("door", 3, 7.5), _o("door", 4.5, 5, "D3"), _o("door", 1.5, 5)]),
    "J11": ("J11 · Muji เจแปน · 2 ห้องนอน 1 ห้องน้ำ · 7.00 × 6.00 ม.",
            [("ห้องนอน", 0, 0, 3.4, 3), ("ห้องนอน", 0, 3, 3.4, 3), ("ระเบียง", 3.4, 0, 3.6, 1.3),
             ("ห้องนั่งเล่น", 3.4, 1.3, 3.6, 2.5), ("ห้องน้ำ", 3.4, 3.8, 1.6, 2.2), ("ห้องครัว", 5.0, 3.8, 2.0, 2.2)],
            [_o("window", 1.7, 0, ROUND), _o("door", 5.2, 1.3, SLIDE), _o("window", 0, 1.5, PAIR),
             _o("window", 0, 4.5, PAIR), _o("window", 7, 2.0, TALL), _o("window", 7, 2.9, TALL),
             _o("window", 7, 5.0, PAIR), _o("door", 6.0, 6, BACK), _o("window", 4.2, 6, "W31"),
             _o("door", 3.4, 2.3), _o("door", 3.4, 4.5), _o("door", 4.2, 3.8, "D3"), _o("door", 6.0, 3.8)]),
    "D28": ("D28 · 2 ห้องนอน 1 ห้องน้ำ 1 ที่จอดรถ · 5.50 × 9.60 ม.",
            [("ที่จอดรถ", 0, 0, 3, 4), ("ห้องนั่งเล่น", 3, 0, 2.5, 4), ("ห้องนอน", 0, 4, 3, 3),
             ("ห้องนอน", 3, 4, 2.5, 3), ("ห้องครัว", 0, 7, 3, 2.6), ("ห้องน้ำ", 3, 7, 2.5, 2.6)],
            [_o("window", 4.6, 0, ROUND), _o("door", 3, 2.0, SLIDE), _o("window", 5.5, 2.0, PAIR),
             _o("window", 0, 5.5, TALL), _o("window", 5.5, 5.5, PAIR), _o("door", 1.5, 9.6, BACK),
             _o("window", 5.5, 8.3, "W31"), _o("door", 1.5, 4), _o("door", 4.25, 4), _o("door", 1.5, 7, None),
             _o("door", 3, 8.3, "D3")]),
}


def set_data(code) -> dict:
    """A whole building document for one of ``SETS``: the plan, its doors and windows, the minimal set 4
    roof (high over the bedrooms' side), the wood-look band, the canopies and this facade kit."""
    B = _B()
    title, rooms, ops = SETS[code]
    d = B.default_data()
    d["settings"].update(set_settings(code))
    f = B.new_floor() if hasattr(B, "new_floor") else {}
    f["rooms"] = [{"id": f"r{i + 1}", "name": n, "x": float(x), "y": float(y), "w": float(w), "d": float(dd)}
                  for i, (n, x, y, w, dd) in enumerate(rooms)]
    f["openings"] = [dict(o, id=f"o{i + 1}") for i, o in enumerate(ops)]
    d["floors"] = [f]
    d["title"] = title
    return d
