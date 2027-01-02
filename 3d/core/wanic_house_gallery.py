"""แบบบ้านตัวอย่าง (owner, 15 Dec «สร้างปุ่มขึ้นมาใหม่ 1.เลือกทรงหลังคา 2.เลือกสไตล์ 3.ตัวอย่างบ้านที่จะสร้าง …
เป็นบ้านไม่เกิน 2 ชั้น ตัวอย่างให้ผังบริเวณและรูปภาพที่จะสร้างให้อยู่ด้วยกัน เมื่อผู้ใช้เลือก กดให้สร้างขึ้นทันที
โดยใส่ประตูหน้าต่าง ห้องน้ำ ห้องนอน ทางเดิน และอื่น ๆ ให้ครบ»).

A house is three choices: a sample plan (``SAMPLES``: rooms per floor, at most 2 floors, the stair room of a
2-storey house), a style (``STYLES``: the doors and windows from the catalogue, the tile colour, the pitch and
the eave) and a roof (``B.ROOF_TYPES``). ``house_data`` makes the whole building document: the rooms, a door
into every room from the hall / living room (a bathroom from the hall or its bedroom), the front door from the
porch, a back door from the kitchen, windows on every outside wall (a small high one for a bathroom), the
stair of a 2-storey house and the settings of the style. ``plan_image`` draws the site plan (lawn, gravel,
the walk to the steps, trees) and ``view_image`` the front of the house with the roof chosen — the two go
side by side on the sample's card.
"""
from __future__ import annotations

import copy
import math

from core import wanic_building as B

#: the rooms a door leads from, in order of preference, per kind of room
HALL, LIVING, PORCH = "โถงทางเดิน", "ห้องนั่งเล่น", "ระเบียง"
STAIR = "บันได"

# ---------------------------------------------------------------------------
# styles: the look the user picks (doors and windows of the catalogue)
# ---------------------------------------------------------------------------

#: front · inner · bathroom · back door, big · normal · small window, a feature window on the front, the tile
#: colour, the roof the style usually has, its pitch and eave
STYLES = {
    "modern": dict(name="โมเดิร์น มินิมอล (กรอบดำ กระจกบานใหญ่)", front="D108", inner="D101", bath="D3",
                   back="D6", big="W14", win="W13", small="W31", feature="W12", tile="เทาดำ",
                   roof="mini1", pitch=30.0, overhang=0.6, canopy=True, wall=(0.95, 0.95, 0.94),
                   trim=(0.18, 0.18, 0.20)),
    "muji": dict(name="Muji ญี่ปุ่น (ไม้โอ๊ค หน้าต่างกลม)", front="D10", inner="D1", bath="D3", back="D6",
                 big="W35", win="W38", small="W31", feature="W43", tile="เขียวเซจ", roof="gable",
                 pitch=30.0, overhang=0.6, canopy=False, wall=(0.97, 0.97, 0.96), trim=(0.79, 0.58, 0.37)),
    "nordic": dict(name="นอร์ดิก (ประตูหน้าต่างลูกฟักสีขาว)", front="D129", inner="D123", bath="D3",
                   back="D124", big="W21", win="W17", small="W19", feature="W21", tile="เทาอ่อน",
                   roof="nordic", pitch=45.0, overhang=0.3, canopy=False, wall=(0.93, 0.94, 0.95),
                   trim=(0.98, 0.98, 0.98)),
    "tropical": dict(name="ไทยร่วมสมัย ทรอปิคอล (ไม้สัก ชายคายื่น)", front="D16", inner="D15", bath="D3",
                     back="D1", big="W39", win="W40", small="W5", feature="W41", tile="น้ำตาลไม้",
                     roof="hip", pitch=35.0, overhang=1.0, canopy=False, wall=(0.96, 0.92, 0.84),
                     trim=(0.45, 0.27, 0.13)),
    "classic": dict(name="คลาสสิก (ลูกฟักกรอบขาว กระเบื้องส้ม)", front="D148", inner="D145", bath="D3",
                    back="D6", big="W20", win="W17", small="W19", feature="W42", tile="ส้มอิฐ",
                    roof="hip", pitch=30.0, overhang=0.6, canopy=False, wall=(0.98, 0.95, 0.88),
                    trim=(0.98, 0.98, 0.98)),
    "general": dict(name="บ้านทั่วไป (อลูมิเนียม บานเลื่อน)", front="D7", inner="D1", bath="D3", back="D6",
                    big="W33", win="W30", small="W31", feature="W30", tile="แดงอิฐ", roof="hip",
                    pitch=30.0, overhang=0.6, canopy=True, wall=(0.97, 0.96, 0.93),
                    trim=(0.80, 0.80, 0.78)),
    # from the owner's pictures (15 Dec): the white house with black arched windows, the cottage with a dark
    # metal gable and French windows, the mint-tile gable with a round window in wood slats, the wood-band
    # split shed and the small chapel-like gable with brown tiles
    "colonial": dict(name="โมเดิร์นโคโลเนียล (ผนังขาว หน้าต่างโค้งกรอบดำ)", front="D12", inner="D101", bath="D3",
                     back="D6", big="W42", win="W42", small="W31", feature="W42", tile="เทาดำ", roof="hip",
                     pitch=30.0, overhang=0.6, canopy=True, wall=(0.98, 0.98, 0.97), trim=(0.12, 0.12, 0.13)),
    "cottage": dict(name="คอทเทจ (หลังคาเมทัลชีทดำ ผนังขาว หน้าต่างฝรั่งเศส)", front="D124", inner="D123",
                    bath="D3", back="D124", big="W21", win="W21", small="W19", feature="W17", tile="เทาดำ",
                    roof="gable", pitch=40.0, overhang=0.4, canopy=False, wall=(0.97, 0.97, 0.96),
                    trim=(0.14, 0.14, 0.15)),
    "mint": dict(name="มินท์เซจ (กระเบื้องเขียวเซจ หน้าต่างกลม ระแนงไม้)", front="D10", inner="D1", bath="D3",
                 back="D6", big="W14", win="W13", small="W31", feature="W43", tile="เขียวเซจ", roof="gable",
                 pitch=35.0, overhang=0.5, canopy=True, wall=(0.97, 0.96, 0.93), trim=(0.62, 0.43, 0.26)),
    "woodshed": dict(name="เพิงไม้โมเดิร์น (แถบไม้ กรอบดำ)", front="D118", inner="D101", bath="D3", back="D6",
                     big="W27", win="W14", small="W31", feature="W12", tile="เทาดำ", roof="mini4", pitch=20.0,
                     overhang=0.6, canopy=False, wall=(0.93, 0.93, 0.91), trim=(0.55, 0.36, 0.20)),
    "chapel": dict(name="บ้านโบสถ์น้อย (กระเบื้องน้ำตาล ประตูกระจก หน้าต่างกลม)", front="D12", inner="D145",
                   bath="D3", back="D6", big="W42", win="W21", small="W19", feature="W43", tile="น้ำตาลไม้",
                   roof="nordic", pitch=45.0, overhang=0.3, canopy=False, wall=(0.99, 0.98, 0.95),
                   trim=(0.40, 0.26, 0.15)),
    "mediterranean": dict(name="เมดิเตอร์เรเนียน (ผนังขาว หน้าต่างโค้งกรอบไม้ กระเบื้องส้ม)", front="D145",
                          inner="D1", bath="D3", back="D6", big="W42", win="W42", small="W19", feature="W42",
                          tile="ส้มอิฐ", roof="gable", pitch=30.0, overhang=0.5, canopy=False,
                          wall=(0.99, 0.98, 0.96), trim=(0.55, 0.35, 0.18)),
    "nordic_dark": dict(name="นอร์ดิกลอฟท์ (ผนังเทาเข้ม ไม้ กรอบดำ)", front="D108", inner="D101", bath="D3",
                        back="D6", big="W27", win="W22", small="W31", feature="W22", tile="เทาดำ", roof="nordic",
                        pitch=45.0, overhang=0.3, canopy=False, wall=(0.36, 0.36, 0.38), trim=(0.62, 0.42, 0.24)),
    # มินิมอลขาว-ไม้ (owner, 17 Dec, the pictures): white walls, wood-look walls, the doors and windows in
    # wood-tone frames with glazing bars, the round window, charcoal tiles on a gable
    "whitewood": dict(name="มินิมอลขาว-ไม้ (ผนังขาว ผนังไม้ หน้าต่างกลม กรอบสีไม้ กระเบื้องเทาดำ)", front="D10",
                      inner="D1", bath="D3", back="D6", big="W35", win="W40", small="W31", feature="W43",
                      tile="เทาดำ", roof="gable", pitch=30.0, overhang=0.6, canopy=True, wall=(0.98, 0.98, 0.97),
                      trim=(0.70, 0.38, 0.16), fascia=(0.74, 0.42, 0.18)),
    # the sets of 20–21 Dec (the owner's pictures):
    # มินิมอลเทา-ขาว — grey walls in white bands, dark grey panels, black-framed glass, a low shed or hip roof
    "greywhite": dict(name="มินิมอลเทา-ขาว (ผนังเทา ขอบขาว กรอบดำ หลังคาเพิง/ปั้นหยา)", front="D108", inner="D101",
                      bath="D3", back="D6", big="W14", win="W13", small="W31", feature="W12", tile="เทาดำ",
                      roof="mini1", pitch=15.0, overhang=0.8, canopy=True, wall=(0.60, 0.61, 0.63),
                      trim=(0.97, 0.97, 0.96)),
    # เพิงหมาแหงนเทาเข้ม — a dark stone-grey cabin under one slope, black posts with white bands, a wood door
    "darkcabin": dict(name="เพิงหมาแหงนเทาเข้ม (ผนังเทาเข้มลายหิน เสาดำ ประตูไม้)", front="D1", inner="D101",
                      bath="D3", back="D6", big="W13", win="W13", small="W31", feature="W13", tile="เทาดำ",
                      roof="shed", pitch=10.0, overhang=0.8, canopy=True, wall=(0.43, 0.44, 0.46),
                      trim=(0.14, 0.14, 0.15), fascia=(0.14, 0.14, 0.15)),
    # บ้านจั่วขาว T16A — white walls, the arched window and the round window in oak, taupe tiles on a gable
    "t16": dict(name="บ้านจั่วขาว (หน้าต่างโค้ง หน้าต่างกลมแผงไม้ เสาบล็อกช่องลม กระเบื้องน้ำตาลเทา)", front="D10",
                inner="D1", bath="D3", back="D6", big="W42", win="W40", small="W31", feature="W43",
                tile="น้ำตาลเทา", roof="double", pitch=40.0, overhang=0.4, canopy=False, wall=(0.98, 0.98, 0.97),
                trim=(0.98, 0.98, 0.97), fascia=(0.98, 0.98, 0.97)),
    # the sets of 27 Dec (the owner's pictures): จั่วซ้อนขาว-ไม้ระแนง — black sliding glass in tan surrounds
    "gwood": dict(name="จั่วซ้อนขาว-ไม้ระแนง (ผนังขาว ระแนงไม้ หน้าต่างกลม เสาบล็อกช่องลม หลังคาเหล็กรีดลอนเทาถ่าน)",
                  front="D108", inner="D1", bath="D3", back="D6", big="W103", win="W14", small="W15", feature="W43",
                  tile="เทาถ่าน", roof="double", pitch=30.0, overhang=0.6, canopy=False, wall=(0.97, 0.97, 0.96),
                  trim=(0.72, 0.55, 0.43), fascia=(0.97, 0.97, 0.96), tile_code="R7"),
    # มินิมอลต่างระดับขาว-ไม้ฝา — white-framed glass (a gridded sliding door, an arched window) in tan surrounds
    "mwood": dict(name="มินิมอลต่างระดับขาวนวล-ไม้ฝา (ไม้ฝาใต้หลังคา หน้าต่างกลมขอบไม้ เสาบล็อกช่องลม หลังคาน้ำตาล)",
                  front="D128", inner="D1", bath="D3", back="D6", big="W42", win="W115", small="W31", feature="W43",
                  tile="น้ำตาลช็อกโกแลต", roof="mini4", pitch=10.0, overhang=1.0, canopy=True,
                  wall=(0.97, 0.96, 0.93), trim=(0.80, 0.58, 0.42), fascia=(0.80, 0.58, 0.42), tile_code="R7"),
    # พูลวิลล่าตัวยู (owner, 27 Dec, the picture): white walls, dark grey hip roof tiles, black-framed sliding glass
    "upool": dict(name="พูลวิลล่าตัวยู (ผนังขาว หลังคาปั้นหยากระเบื้องเทาเข้ม กระจกบานเลื่อนกรอบดำ พื้นไม้รอบสระ)",
                  front="D108", inner="D1", bath="D3", back="D108", big="W14", win="W13", small="W31", feature="W12",
                  tile="เทาถ่าน", roof="hip", pitch=30.0, overhang=0.8, canopy=False, wall=(0.97, 0.96, 0.94),
                  trim=(0.97, 0.96, 0.94), fascia=(0.97, 0.96, 0.94)),
    # หมาแหงนตลอดแนวขาว-ไม้ฝา (owner, 27 Dec): one lean-to over the whole house, the MW colours
    "swood": dict(name="หมาแหงนตลอดแนวขาวนวล-ไม้ฝา (หลังคาเพิงชั้นเดียวคลุมทั้งหลัง ไม้ฝาใต้หลังคา หลังคาน้ำตาล)",
                  front="D128", inner="D1", bath="D3", back="D6", big="W42", win="W115", small="W31", feature="W43",
                  tile="น้ำตาลช็อกโกแลต", roof="shed", pitch=10.0, overhang=0.8, canopy=False,
                  wall=(0.97, 0.96, 0.93), trim=(0.80, 0.58, 0.42), fascia=(0.80, 0.58, 0.42), tile_code="R7",
                  extra={"siding": True}),
}
DEFAULT_STYLE = "modern"

#: the roofs on the panel (the same keys as the building's roof combo)
ROOFS = {k: v for k, v in B.ROOF_TYPES.items() if k != "none"}
ROOFS[B.FLAT_ROOF] = B.FLAT_ROOF_NAME

# ---------------------------------------------------------------------------
# sample plans (front = y 0, x to the right): rooms per floor (name, x, y, w, d)
# ---------------------------------------------------------------------------

SAMPLES = {
    "H1": dict(
        name="ชั้นเดียว 2 ห้องนอน 2 ห้องน้ำ ชานหน้าบ้าน · 9.00 × 10.00 ม.",
        floors=[[(PORCH, 0, 0, 4.0, 1.5), (LIVING, 0, 1.5, 4.0, 4.5), ("ห้องครัว", 0, 6.0, 4.0, 4.0),
                 (HALL, 4.0, 1.5, 1.2, 8.5), ("ห้องนอนใหญ่", 5.2, 0, 3.8, 4.0), ("ห้องน้ำ", 5.2, 4.0, 1.9, 2.0),
                 ("ห้องน้ำ", 7.1, 4.0, 1.9, 2.0), ("ห้องนอน", 5.2, 6.0, 3.8, 4.0)]],
        # the second bathroom belongs to the back bedroom (owner's picture: 2 bedrooms, 2 bathrooms)
        prefer={6: "ห้องนอน"}),
    "H2": dict(
        name="ชั้นเดียว 3 ห้องนอน 2 ห้องน้ำ ห้องทำงาน · 9.50 × 12.00 ม.",
        floors=[[(PORCH, 0, 0, 4.5, 1.5), (LIVING, 0, 1.5, 4.5, 4.5), ("ห้องครัว", 0, 6.0, 4.5, 3.0),
                 ("ห้องทำงาน", 0, 9.0, 4.5, 3.0), (HALL, 4.5, 1.5, 1.2, 7.5), ("ห้องนอนใหญ่", 5.7, 0, 3.8, 3.5),
                 ("ห้องน้ำ", 5.7, 3.5, 2.0, 2.0), ("ห้องน้ำ", 7.7, 3.5, 1.8, 2.0), ("ห้องนอน", 5.7, 5.5, 3.8, 3.5),
                 ("ห้องนอน", 4.5, 9.0, 3.0, 3.0), ("ห้องเก็บของ", 7.5, 9.0, 2.0, 3.0)]],
        prefer={7: "ห้องนอนใหญ่"}),
    "H3": dict(
        name="2 ชั้น 4 ห้องนอน 3 ห้องน้ำ ระเบียงชั้นบน · 8.00 × 9.50 ม.",
        floors=[[(PORCH, 0, 0, 4.5, 1.5), (LIVING, 0, 1.5, 4.5, 4.5), ("ห้องครัว", 0, 6.0, 4.5, 3.5),
                 ("ห้องนอน", 4.5, 0, 3.5, 3.5), (HALL, 4.5, 3.5, 3.5, 1.5), (STAIR, 4.5, 5.0, 2.0, 3.0),
                 ("ห้องน้ำ", 6.5, 5.0, 1.5, 3.0), ("ห้องเก็บของ", 4.5, 8.0, 3.5, 1.5)],
                [(PORCH, 0, 0, 4.5, 1.5), ("ห้องนอน", 0, 1.5, 3.0, 3.5), ("ห้องน้ำ", 3.0, 1.5, 1.5, 2.0),
                 ("ห้องนอน", 4.5, 0, 3.5, 3.5), (HALL, 3.0, 3.5, 5.0, 1.5), (STAIR, 4.5, 5.0, 2.0, 3.0),
                 ("ห้องน้ำ", 6.5, 5.0, 1.5, 3.0), ("ห้องนอนใหญ่", 0, 5.0, 4.5, 4.5),
                 ("ห้องเก็บของ", 4.5, 8.0, 3.5, 1.5)]],
        prefer={(0, 7): "ห้องครัว", (1, 8): "ห้องนอนใหญ่"}),
    "H4": dict(
        name="2 ชั้น 4 ห้องนอน 3 ห้องน้ำ ทางเดินกลาง · 8.20 × 9.00 ม.",
        floors=[[(PORCH, 0, 0, 4.0, 1.5), (LIVING, 0, 1.5, 4.0, 4.5), ("ห้องรับประทานอาหาร", 0, 6.0, 4.0, 3.0),
                 (HALL, 4.0, 0, 1.2, 9.0), (STAIR, 5.2, 0, 3.0, 2.0), ("ห้องน้ำ", 5.2, 2.0, 3.0, 2.0),
                 ("ห้องนอน", 5.2, 4.0, 3.0, 3.0), ("ห้องครัว", 5.2, 7.0, 3.0, 2.0)],
                [(PORCH, 0, 0, 4.0, 1.5), ("ห้องนอนใหญ่", 0, 1.5, 4.0, 4.5), ("ห้องน้ำ", 0, 6.0, 2.0, 3.0),
                 ("ห้องเก็บของ", 2.0, 6.0, 2.0, 3.0), (HALL, 4.0, 0, 1.2, 9.0), (STAIR, 5.2, 0, 3.0, 2.0),
                 ("ห้องน้ำ", 5.2, 2.0, 3.0, 1.5), ("ห้องนอน", 5.2, 3.5, 3.0, 2.75), ("ห้องนอน", 5.2, 6.25, 3.0, 2.75)]],
        prefer={(1, 2): "ห้องนอนใหญ่"}),
}
DEFAULT_SAMPLE = "H1"

#: rooms that get no door of their own on the way in (the porch is outside, the stair is open to the hall)
_NO_DOOR = (PORCH, STAIR)
#: open spaces of the DPT designs (wanic_public_plans): under the house, the car park — no walls, no door
OPEN_SPACES = ("ลานอเนกประสงค์", "ใต้ถุน", "ที่จอดรถ", "ลานซักล้าง", "ชาน", "ลานขนถ่ายสินค้า")
#: rooms a door into another room is taken from, best first
_HUBS = (HALL, LIVING, "ห้องรับประทานอาหาร", "ห้องครัว", "ลานอเนกประสงค์", "ใต้ถุน", "ชาน")


def _wet(name) -> bool:
    return name.startswith(("ห้องน้ำ", "ห้องอาบน้ำ"))


def _width(code, fallback=0.9) -> float:
    from core import wanic_catalog as CAT
    spec = CAT.OPENING_TYPES.get(code) or {}
    return float(spec.get("w") or fallback)


def _edges(r):
    """The 4 edges of a room: (axis, line, a, b, side) — axis "x": the wall on x = line from y a to b."""
    x0, y0, x1, y1 = r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"]
    return [("y", y0, x0, x1, "front"), ("y", y1, x0, x1, "back"), ("x", x0, y0, y1, "left"),
            ("x", x1, y0, y1, "right")]


def shared(r1, r2):
    """The wall two rooms share: (axis, line, a, b) or None (touching at a corner only)."""
    for ax, ln, a, b, _ in _edges(r1):
        for ax2, ln2, a2, b2, _ in _edges(r2):
            if ax == ax2 and abs(ln - ln2) < 1e-6:
                lo, hi = max(a, a2), min(b, b2)
                if hi - lo > 1e-6:
                    return ax, ln, lo, hi
    return None


def _free(r, rooms):
    """The outside stretches of a room's walls: [(axis, line, a, b, side)] — no room of the floor beyond (an
    open space such as a ชาน or ใต้ถุน is outside: a DPT room has its windows onto it)."""
    out = []
    for ax, ln, a, b, side in _edges(r):
        cover = []
        for o in rooms:
            if o is r or (o.get("name") in OPEN_SPACES and r.get("name") not in OPEN_SPACES):
                continue
            s = shared(r, o)
            if s and s[0] == ax and abs(s[1] - ln) < 1e-6:
                cover.append((s[2], s[3]))
        cover.sort()
        t = a
        for lo, hi in cover:
            if lo > t + 1e-6:
                out.append((ax, ln, t, lo, side))
            t = max(t, hi)
        if b > t + 1e-6:
            out.append((ax, ln, t, b, side))
    return out


def _at(ax, ln, m):
    return (m, ln) if ax == "y" else (ln, m)


def _door(ax, ln, lo, hi, code, fallback="D1"):
    """A door in the middle of a wall stretch — the style's door when it fits (25 cm each side), else the
    plain one, else none."""
    L = hi - lo
    for c in (code, fallback, "D3"):
        if _width(c) + 0.30 <= L + 1e-6:
            x, y = _at(ax, ln, (lo + hi) / 2)
            return {"type": "door", "x": round(x, 3), "y": round(y, 3), "style": c}
    return None


#: the open bays of 1.3 อาคารพาณิชย์ โรงงาน โกดัง (owner 25 Dec, wanic_biz_plans): each bay is the hub its
#: office / store / bathroom opens from, and its front door is on the bay's front wall (one per bay name)
BIZ_BAYS = ("พื้นที่ซ่อมรถ", "ลานรับซื้อ", "พื้นที่คัดแยก", "คลังสินค้า", "พื้นที่นั่งร้านกาแฟ", "พื้นที่ขายสินค้า",
            "เคาน์เตอร์บาร์กาแฟ", "ห้องพ่นสี")


def _bay(name) -> bool:
    return str(name or "").startswith(BIZ_BAYS)


def _door_on(o, r) -> bool:
    """Door ``o`` on one of room ``r``'s walls."""
    if not o or o.get("type") != "door":
        return False
    return any(e[0] == "y" and abs(o["y"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["x"] <= e[3] + 1e-6 or
               e[0] == "x" and abs(o["x"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["y"] <= e[3] + 1e-6
               for e in _edges(r))


def _door_out(o, r, rooms) -> bool:
    """Door ``o`` on an outside stretch of room ``r``'s walls (to the outside or an open space)."""
    if not o or o.get("type") != "door":
        return False
    return any(e[0] == "y" and abs(o["y"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["x"] <= e[3] + 1e-6 or
               e[0] == "x" and abs(o["x"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["y"] <= e[3] + 1e-6
               for e in _free(r, rooms))


def openings(rooms, st, floor=0, prefer=None, top=False, pool=False, public=False) -> list:
    """Doors and windows of one floor: a door into every room from its hub (``prefer`` names the room a
    bathroom / store opens from), the front door from the porch (or the living room's front wall), a back
    door from the kitchen, a door from every bedroom onto an upper balcony, windows on the outside walls."""
    prefer = prefer or {}
    out = []

    def add(o):
        if o:
            out.append(o)

    names = [r["name"] for r in rooms]
    porch = [r for r in rooms if r["name"] == PORCH]
    # 1. into every room
    for i, r in enumerate(rooms):
        n = r["name"]
        if n in _NO_DOOR or n == HALL or n in OPEN_SPACES:
            continue
        if _bay(n):                                   # a bay: its front door below; upstairs off the stair
            if floor > 0 and not any(_door_on(o, r) for o in out) and not any(
                    q is not r and q["name"] == n and any(_door_on(o, q) for o in out) for q in rooms):
                for o in rooms:
                    if o["name"] in (STAIR, HALL, PORCH):
                        s_ = shared(r, o)
                        if s_ and s_[3] - s_[2] >= 1.0 - 1e-6:
                            add(_door(*s_, st["inner"]))
                            break
            continue
        want = prefer.get((floor, i), prefer.get(i))
        cands = []
        if want:
            cands += [o for o in rooms if o is not r and o["name"] == want]
        if n == LIVING:
            cands += [o for o in rooms if o["name"] == HALL]
            cands += [o for o in rooms if o["name"] in OPEN_SPACES]   # a DPT house: the living room off its ชาน
        else:
            for h in _HUBS:
                cands += [o for o in rooms if o is not r and o["name"] == h and o not in cands]
            cands += [o for o in rooms if o is not r and _bay(o["name"]) and o not in cands]
            if _wet(n) or n == "ห้องเก็บของ":
                cands += [o for o in rooms if o is not r and o["name"].startswith("ห้องนอน")]
        for o in cands:
            s = shared(r, o)
            if s and s[3] - s[2] >= 1.0 - 1e-6:
                code = st["bath"] if _wet(n) else st["inner"]
                if _wet(n) and any(w in n for w in ACCESS_WORDS):      # ห้องน้ำผู้พิการ: ประตูกว้าง ≥ 0.90 ม.
                    code = "D1"
                if n == LIVING and o["name"] == HALL:
                    code = st["inner"]
                add(_door(*s, code))
                break
    # the stair room open to the hall on its foot side: a plain doorway
    for r in rooms:
        if r["name"] == STAIR:
            for o in rooms:
                if o["name"] == HALL:
                    s = shared(r, o)
                    if s and s[3] - s[2] >= 1.0:
                        add(_door(*s, st["inner"]))
                        break
    # 2. the front door (ground) / the balcony doors (upper floor)
    if floor == 0:
        done = False
        for p in porch:
            for o in rooms:
                if o["name"] in (LIVING, HALL):
                    s = shared(p, o)
                    if s and s[3] - s[2] >= 1.2:
                        add(_door(*s, st["front"]))
                        done = True
                        break
            if done:
                break
        if not done:
            for r in rooms:
                if r["name"] in (LIVING, HALL):
                    fr = [e for e in _free(r, rooms) if e[4] == "front"]
                    if fr:
                        add(_door(*fr[0][:4], st["front"]))
                        done = True
                        break
        if not done and not any(_bay(r["name"]) for r in rooms):
            # review 29 Dec (บ้านผู้ประสบภัย แบบที่ 2 «จุดนี้ต้องเป็นประตูทางเข้า»): a house with no living room or hall
            # still has its front door — on the front wall of its biggest dry room (the entry steps stand there)
            dry = sorted((r for r in rooms if not _wet(r["name"]) and r["name"] not in _NO_DOOR
                          and r["name"] not in OPEN_SPACES), key=lambda r: -float(r["w"]) * float(r["d"]))
            for p in porch:                               # off the porch first (a bedroom-only house's ระเบียง)
                for r in dry:
                    s_ = shared(p, r)
                    if s_ and s_[3] - s_[2] >= 0.9 - 1e-6:
                        add(_door(*s_, st["front"]))
                        done = True
                        break
                if done:
                    break
            for r in ([] if done else dry):
                fr = [e for e in _free(r, rooms) if e[4] == "front" and e[3] - e[2] >= 1.0]
                if fr:
                    add(_door(*max(fr, key=lambda e: e[3] - e[2])[:4], st["front"]))
                    break
        for nm in dict.fromkeys(r["name"] for r in rooms if _bay(r["name"])):     # a bay's own front door
            pieces = [r for r in rooms if r["name"] == nm]
            if any(_door_out(o, q, rooms) for o in out for q in pieces):
                continue
            put = False
            for p in porch:                           # off the shop's porch / the café's terrace
                for q in pieces:
                    s_ = shared(p, q)
                    if s_ and s_[3] - s_[2] >= 1.2:
                        add(_door(*s_, st["front"]))
                        put = True
                        break
                if put:
                    break
            if not put:
                for q in sorted(pieces, key=lambda q: (float(q["y"]), float(q["x"]))):
                    fr = sorted(_free(q, rooms), key=lambda e: (e[4] != "front", -(e[3] - e[2])))
                    if fr:
                        add(_door(*fr[0][:4], st["front"]))
                        break
        for r in rooms:
            if r["name"] == "ห้องครัว":
                back = sorted(_free(r, rooms), key=lambda e: (e[4] != "back", -(e[3] - e[2])))
                if back:
                    add(_door(*back[0][:4], st["back"], "D6"))
                break
        # พูลวิลล่าตัวยู (27 Dec): a living room facing the courtyard with no door yet — its sliding door onto the deck
        lv_ = [r for r in rooms if r["name"] == LIVING]
        bare_ = not any(o.get("type") == "door" and _on_edge(o, r) for o in out for r in lv_)
        for r in (lv_ if bare_ else []):        # only when no piece of the living room has a door at all
            if True:
                fr = [e for e in _free(r, rooms) if e[4] == "front"]
                if fr:
                    add(_door(*max(fr, key=lambda e: e[3] - e[2])[:4], "D10", st["back"]))
        if pool:                                   # พูลวิลล่า: the sliding door of the dining room onto the pool deck
            for r in sorted(rooms, key=lambda r: r["name"] != "ห้องรับประทานอาหาร"):
                if r["name"] in ("ห้องรับประทานอาหาร", LIVING):
                    back = [e for e in _free(r, rooms) if e[4] == "back"]
                    if back:
                        add(_door(*max(back, key=lambda e: e[3] - e[2])[:4], "D10", st["back"]))
                        break
        if public:
            # an apartment block (17 Dec, set A01): every unit off its corridor piece — the entry door into
            # its lobby, the sliding door of its bedroom onto its own back balcony, from the ground floor up
            for p in porch:
                if any(o.get("type") == "door" and _on_edge(o, p) for o in out):
                    continue
                for o in sorted(rooms, key=lambda o: o["name"] != HALL):
                    if o["name"].startswith("ห้องนอน") or o["name"] == HALL:
                        s = shared(p, o)
                        if s and s[3] - s[2] >= 1.0 - 1e-6:
                            add(_door(*s, st["inner"] if o["name"] == HALL else
                                      ("D10" if _width(st["front"]) > 1.0 else st["front"])))
                            break
    else:
        for p in porch:
            for o in rooms:
                if o["name"].startswith("ห้องนอน") or o["name"] == HALL:
                    s = shared(p, o)
                    if s and s[3] - s[2] >= (1.0 - 1e-6 if public and o["name"] == HALL else 1.5):
                        add(_door(*s, st["inner"] if public and o["name"] == HALL else
                                  ("D10" if _width(st["front"]) > 1.0 else st["front"])))
                        break
    # 3. windows on the outside walls
    feature_done = False
    for r in rooms:
        n = r["name"]
        if n in (PORCH, STAIR, HALL) and not (n == HALL and (floor > 0 or public)):
            continue                                   # a temple/sala hall (public, 16 Dec) has its windows
        for ax, ln, lo, hi, side in _free(r, rooms):
            L = hi - lo
            if L < 0.9:
                continue
            if any(abs(o.get("x", 0) - _at(ax, ln, (lo + hi) / 2)[0]) < 0.5
                   and abs(o.get("y", 0) - _at(ax, ln, (lo + hi) / 2)[1]) < 0.5 for o in out):
                continue                                   # the back door is there
            if _wet(n) or n in ("ห้องเก็บของ", HALL):
                code = st["small"]
            elif n.startswith("ห้องนอน") and side == "front" and not feature_done:
                code, feature_done = st["feature"], True
            elif n in (LIVING, "ห้องนอนใหญ่") and L >= 3.0:
                code = st["big"]
            else:
                code = st["win"]
            for c in (code, st["win"], "W3"):
                if _width(c) + 0.40 <= L + 1e-6:
                    x, y = _at(ax, ln, (lo + hi) / 2)
                    out.append({"type": "window", "x": round(x, 3), "y": round(y, 3), "style": c})
                    break
    _vent_fix(rooms, out, st)
    return out


def _vent(r, rooms, ops) -> float:
    """ช่องเปิดสู่ภายนอกของห้อง (ตร.ม.): its windows and its doors that open outside (or onto the porch)."""
    v = 0.0
    for o in ops:
        if not _on_edge(o, r):
            continue
        if o.get("type") == "door" and any(q is not r and q.get("name") != PORCH and q.get("name") not in OPEN_SPACES
                                           and _on_edge(o, q) for q in rooms):
            continue
        w, h = _opening_size(o)
        v += w * h
    return v


def _vent_fix(rooms, out, st, banned=()):
    """ช่องเปิด ≥ 10 % ของพื้นที่ห้อง (เกณฑ์การระบายอากาศ): a lived room short of it gets its windows made
    larger (the style's big window, then the 1.80 / 2.40 m sliding ones) and then 2 windows on a long wall
    stretch, or a window on an outside stretch that has none; ``banned`` the x of the party walls of a row."""
    from core import wanic_house_catalog as HC
    law = HC.ROOM_LAW["vent"]

    def area(c):
        o = {"style": c, "type": "window"}
        w, h = _opening_size(o)
        return w * h

    for r in rooms:
        if not (r.get("name") or "").startswith(_LIVED):
            continue
        need = law * float(r["w"]) * float(r["d"])
        if B.split_room(r.get("name")):                # a large room in grid pieces: this piece makes up what
            parts = [q for q in rooms if q.get("name") == r.get("name")]   # the others lack (16 Dec)
            need = law * sum(float(q["w"]) * float(q["d"]) for q in parts) - sum(
                _vent(q, rooms, out) for q in parts if q is not r)
        if _vent(r, rooms, out) >= need - 1e-6:
            continue
        free = [e for e in _free(r, rooms) if not (e[0] == "x" and any(abs(e[1] - b) < 1e-6 for b in banned))]

        def stretch(o):
            for e in free:
                ax, ln, lo, hi, _sd = e
                m, c = (o["x"], o["y"]) if ax == "y" else (o["y"], o["x"])
                if abs(c - ln) < 1e-6 and lo - 1e-6 <= m <= hi + 1e-6:
                    return e
            return None

        wins = [o for o in out if o.get("type") == "window" and stretch(o)]
        for o in wins:                                          # 1. larger windows
            L = stretch(o)[3] - stretch(o)[2]
            short = need - _vent(r, rooms, out)
            fits = [c for c in (st.get("big"), "W7", "W6")
                    if c and _width(c) + 0.40 <= L + 1e-6 and area(c) > area(o["style"]) + 1e-6]
            enough = [c for c in fits if area(c) - area(o["style"]) >= short - 1e-6]
            if enough or fits:                       # the style's own window when it is enough, else the largest
                o["style"] = enough[0] if enough else max(fits, key=area)
            if _vent(r, rooms, out) >= need - 1e-6:
                break
        if _vent(r, rooms, out) >= need - 1e-6:
            continue
        for o in wins:                                          # 2. two windows on one long stretch
            ax, ln, lo, hi, _sd = stretch(o)
            L = hi - lo
            if 2 * _width(o["style"]) + 0.80 <= L + 1e-6:
                for f in (0.25, 0.75):
                    x, y = _at(ax, ln, lo + f * L)
                    if f == 0.25:
                        o["x"], o["y"] = round(x, 3), round(y, 3)
                    else:
                        out.append({"type": "window", "x": round(x, 3), "y": round(y, 3), "style": o["style"]})
            if _vent(r, rooms, out) >= need - 1e-6:
                break
        if _vent(r, rooms, out) >= need - 1e-6:
            continue
        for e in free:                                          # 3. a window in the free part of a wall
            ax, ln, lo, hi, _sd = e
            used = []
            for o in out:
                m, c = (o["x"], o["y"]) if ax == "y" else (o["y"], o["x"])
                if abs(c - ln) < 1e-6 and lo - 1e-6 <= m <= hi + 1e-6:
                    half = _opening_size(o)[0] / 2 + 0.20
                    used.append((m - half, m + half))
            used.sort()
            gaps, t = [], lo
            for g0, g1 in used:
                if g0 > t:
                    gaps.append((t, g0))
                t = max(t, g1)
            if hi > t:
                gaps.append((t, hi))
            for g0, g1 in sorted(gaps, key=lambda g: g[0] - g[1]):
                short = need - _vent(r, rooms, out)
                fits = [c for c in ("W6", "W7", st.get("win"), "W2", "W3") if c and _width(c) + 0.20 <= g1 - g0 + 1e-6]
                if not fits:
                    continue
                enough = [c for c in reversed(fits) if area(c) >= short - 1e-6]
                c = enough[0] if enough else fits[0]
                x, y = _at(ax, ln, (g0 + g1) / 2)
                out.append({"type": "window", "x": round(x, 3), "y": round(y, 3), "style": c})
                break
            if _vent(r, rooms, out) >= need - 1e-6:
                break


def _row_openings(rooms, unit_of, st, floor, prefer, top) -> list:
    """The doors and windows of a บ้านแถว floor: each unit on its own (its front door, its back door, a door
    into every room), then nothing on a party wall — no window or door between two units."""
    units = sorted(set(unit_of))
    groups = {u: [r for r, uu in zip(rooms, unit_of) if uu == u] for u in units}
    span = {u: (min(r["x"] for r in g), max(r["x"] + r["w"] for r in g)) for u, g in groups.items()}
    party = [span[u][0] for u in units[1:] if any(abs(span[v][1] - span[u][0]) < 1e-6 for v in units)]
    out = []
    for u in units:
        mine = []
        for o in openings(groups[u], st, floor, prefer, top=top):
            if any(abs(o["x"] - x) < 1e-6 for x in party):
                continue
            mine.append(o)
        _vent_fix(groups[u], mine, st, banned=party)
        out += mine
    return out


def _stair(rooms, sample):
    """The U stair in the middle of the stair room, its foot on the hall."""
    for r in rooms:
        if r["name"] != STAIR:
            continue
        cx, cy = r["x"] + r["w"] / 2, r["y"] + r["d"] / 2
        hall = [o for o in rooms if o["name"] == HALL]
        side = None
        for h in hall:
            s = shared(r, h)
            if s:
                ax, ln = s[0], s[1]
                side = ("front" if ln <= r["y"] + 1e-6 else "back") if ax == "y" else \
                    ("left" if ln <= r["x"] + 1e-6 else "right")
                break
        along_y = r["d"] >= r["w"]
        if along_y:
            d_ = 3 if side == "back" else 1
        else:
            d_ = 2 if side == "right" else 0
        return {"id": "sa1", "x": round(cx, 3), "y": round(cy, 3), "dir": d_, "w": 1.0, "type": "U",
                "turn": "left", "auto": True}
    return None


def fit_stair(st, rooms, d):
    """The stair inside its stair room (owner 20 Dec «บันไดขึ้นชั้น 2 ไม่ตัดผนัง»): a U stair whose two 1.00 m
    flights are wider than the room (DPT-423/424/425: a 1.30 m room) went out through the outside wall. Tried in
    turn — the U as drawn, a U with narrower flights (≥ 0.80 m), a straight flight along the room — the first
    whose footprint lies inside the room's walls is used (none fits: the U as it was)."""
    from core import wanic_stair_auto as SA
    r = next((o for o in rooms if o["name"] == STAIR), None)
    if r is None:
        return st
    x0, y0 = float(r["x"]), float(r["y"])
    x1, y1 = x0 + float(r["w"]), y0 + float(r["d"])
    narrow = min(x1 - x0, y1 - y0) - 0.10
    base = dict(d.get("settings") or {})
    # the width the law asks of this building (owner 29 Dec «นำข้อกำหนดเหล่านี้ใส่ในโปรแกรม»): ข้อ 23 a house
    # 0.80 m, ข้อ 24 every other building 1.20 m (1.50 / 3.00 m by the floor area above and the gatherings)
    wreq = SA.law_of(d)["width"]
    w0 = max(1.0, wreq)
    st = dict(st, w=round(max(float(st.get("w") or 1.0), wreq), 2))
    cands = [st]
    if narrow / 2 >= wreq:
        cands.append(dict(st, w=round(max(min(w0, narrow / 2), wreq), 2)))
    cands.append(dict(st, type="straight", w=round(max(min(w0, narrow), wreq), 2)))
    # บันไดช่วงเดียวตามแบบต้นฉบับ (owner 29 Dec «ให้วางเป็นบันไดช่วงเดียวตามแบบต้นฉบับ»): a stair room too narrow
    # for a U of the law's width (the DPT's 1.20 m rooms) holds the drawing's single flight, wall to wall — when the
    # storey is within one flight's height of the law (ข้อ 23 3.00 / ข้อ 24 4.00 m) and the room is long enough
    law = SA.law_of(d)
    short = min(x1 - x0, y1 - y0)
    flush = None
    if short < 2 * wreq + B.STAIR_GAP + 0.10 - 1e-9 and short >= wreq - 1e-9 and \
            float(B.settings_of(d)["floor_h"]) <= law["flight_rise"] + 1e-9:
        flush = dict(st, type="straight", w=round(max(wreq, min(w0, short)), 2))
        cands.insert(0, flush)
    for c in cands:
        s_ = B.settings_of(dict(d, settings=dict(base, **{k: v for k, v in SA.settings_for(
            dict(d, settings=base), c.get("type", "U")).items() if k in ("riser_max", "going")})))
        if c is flush:                                  # the drawing's flight: risers at the law's limit, not 1 cm under
            s_ = dict(s_, riser_max=law["riser"] + 1e-6, going=law["going"])
        try:
            pts = B.stair_layout(c, s_)["rect"]
        except Exception:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        # centre it in the room, then see whether it fits
        dx, dy = (x0 + x1) / 2 - (min(xs) + max(xs)) / 2, (y0 + y1) / 2 - (min(ys) + max(ys)) / 2
        is_flush = c is flush
        m_ = 0.0 if is_flush else 0.05                 # the drawing's flight runs from wall to wall
        c = dict(c, x=round(float(c["x"]) + dx, 3), y=round(float(c["y"]) + dy, 3))
        if min(xs) + dx >= x0 + m_ - 1e-6 and max(xs) + dx <= x1 - m_ + 1e-6 and \
                min(ys) + dy >= y0 + m_ - 1e-6 and max(ys) + dy <= y1 - m_ + 1e-6:
            if is_flush:                                 # the risers the stair was fitted with
                c["riser_max"] = law["riser"]
            return c
    # no stair fits the room: the U as drawn, slid as little as it takes to stand inside the building
    # (never out through an outside wall) — on into the hall beside the room as the plan has it; measured with
    # the risers the stair will really have (SA.settings_for, as above: with the plain settings a 1.50 m stair of
    # ข้อ 24 was slid by a shorter outline and stood 8 cm out through the outside wall)
    s_fit = B.settings_of(dict(d, settings=dict(base, **{k: v for k, v in SA.settings_for(
        dict(d, settings=base), st.get("type", "U")).items() if k in ("riser_max", "going")})))
    try:
        pts = B.stair_layout(st, s_fit)["rect"]
    except Exception:
        return st
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    bx0 = min(float(o["x"]) for o in rooms) + 0.05
    by0 = min(float(o["y"]) for o in rooms) + 0.05
    bx1 = max(float(o["x"]) + float(o["w"]) for o in rooms) - 0.05
    by1 = max(float(o["y"]) + float(o["d"]) for o in rooms) - 0.05

    def inside(px, py):
        return bx0 - 1e-6 <= px <= bx1 + 1e-6 and by0 - 1e-6 <= py <= by1 + 1e-6 and any(
            float(o["x"]) - 1e-6 <= px <= float(o["x"]) + float(o["w"]) + 1e-6 and
            float(o["y"]) - 1e-6 <= py <= float(o["y"]) + float(o["d"]) + 1e-6 for o in rooms)
    # and clear of the columns (owner 27 Dec «เสาวางกลางบันไดไม่ถูกต้อง ขยับบันได หรือ ย้ายเสา»): of the slides that
    # keep it inside, the one whose flights the fewest column squares stand in (an outside column, which cannot
    # go, counts most), then the shortest; a column left inside a flight is taken out (wanic_building.stair_nodes)
    s_ = s_fit
    try:
        boxes = B.stair_flight_boxes(st, s_)
    except Exception:                                # noqa: BLE001
        boxes = []
    cols = {p for r in rooms for p in B.room_corners(r)}
    for f in d.get("floors") or []:
        cols |= {p for r in f.get("rooms") or [] for p in B.room_corners(r)}
    every = [r for f in d.get("floors") or [] for r in f.get("rooms") or []] or rooms
    edge = {p: B._on_outline(p, every) for p in cols}
    def hits(dx, dy):                                # a column at the flight's edge (between two flights, at the
        n_ = 0.0                                     # stair room's corners) is fine: inside it by 5 cm is not
        for p in cols:
            for b in boxes:
                if b[0] + dx + 0.05 < p[0] < b[2] + dx - 0.05 and b[1] + dy + 0.05 < p[1] < b[3] + dy - 0.05:
                    n_ += 10.0 if edge[p] else 1.0
                    break
        return n_
    steps = sorted(((a * 0.05, b * 0.05) for a in range(-30, 31) for b in range(-30, 31)),
                   key=lambda t: (abs(t[0]) + abs(t[1]), t))
    ok = [(dx, dy) for dx, dy in steps if all(inside(p[0] + dx, p[1] + dy) for p in pts)]
    if not ok:
        return st
    near_ = [t for t in ok if abs(t[0]) + abs(t[1]) <= abs(ok[0][0]) + abs(ok[0][1]) + 0.40 + 1e-9]
    own = [o for o in rooms if o.get("name") == STAIR]

    def astray(dx, dy):                              # out of its own stair room (when it has one)
        return 0 if not own or any(all(float(o["x"]) - 1e-6 <= p[0] + dx <= float(o["x"]) + float(o["w"]) + 1e-6 and
                                       float(o["y"]) - 1e-6 <= p[1] + dy <= float(o["y"]) + float(o["d"]) + 1e-6
                                       for p in pts) for o in own) else 1
    dx, dy = min(near_, key=lambda t: (hits(*t) >= 10.0, astray(*t), hits(*t), abs(t[0]) + abs(t[1]), t))
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return st
    return dict(st, x=round(float(st["x"]) + dx, 3), y=round(float(st["y"]) + dy, 3))


def auto_openings(data, floor=0, style=None) -> int:
    """ใส่ประตู หน้าต่าง อัตโนมัติ (owner 18 Dec image 461 «ให้ผู้ใช้เลือกว่า ใส่ประตู หน้าต่าง ออโต้ แล้วให้โปรแกรม
    ใส่ประตูหน้าต่าง ได้เลย … ตามทรงบ้านแต่ละชนิด»): the doors and windows of ``floor`` laid by the same rules as
    the ready-made houses (``openings``: a door into every room from its hub, the front door from the porch, a back
    door from the kitchen, balcony doors upstairs, windows on the outside walls) in the doors / windows of the
    house's style (settings house_style, else ``style``, else the default). The user's own openings stay; the ones
    put in automatically before (``auto``) are laid again; a new one closer than 0.6 m to a kept one on the same
    wall is left out. Returns how many were put in."""
    s = B.settings_of(data)
    floors = data.get("floors") or []
    if not 0 <= floor < len(floors):
        return 0
    f = floors[floor]
    rooms = [r for r in f.get("rooms") or [] if float(r.get("w") or 0) > 0 and float(r.get("d") or 0) > 0]
    if not rooms:
        return 0
    key = s.get("house_style") or style or DEFAULT_STYLE
    st = STYLES.get(key) or STYLES[DEFAULT_STYLE]
    kept = [o for o in f.get("openings") or [] if not o.get("auto")]
    try:
        new = openings(rooms, st, floor, None, top=floor == len(floors) - 1 and floor > 0,
                       public=s.get("building_kind") == "public")
    except Exception:                                 # noqa: BLE001 - an odd plan: nothing put in
        new = []
    out = []
    for o in new:
        x, y = float(o["x"]), float(o["y"])
        if any(math.hypot(x - float(k["x"]), y - float(k["y"])) < 0.6 for k in kept + out):
            continue
        o = dict(o, auto=True)
        out.append(o)
    ids = {str(o.get("id")) for o in kept}
    n = 1
    for o in out:
        while f"oa{n}" in ids:
            n += 1
        o["id"] = f"oa{n}"
        ids.add(o["id"])
    f["openings"] = kept + out
    return len(out)


def style_settings(style, roof) -> dict:
    st = STYLES.get(style) or STYLES[DEFAULT_STYLE]
    s = {"roof": roof or st["roof"], "tile_color": st["tile"], "pitch": st["pitch"],
         "overhang": st["overhang"], "canopy": bool(st["canopy"]), "house_style": style,
         "door_w": 0.9, "win_w": 1.2}
    if st.get("tile_code"):                          # the sets of 27 Dec: a metal sheet roof as the pictures
        s["tile"] = st["tile_code"]
    s.update(st.get("extra") or {})
    if str(s["roof"]).startswith("mini"):
        s["overhang"] = max(s["overhang"], 0.6)
    if roof in ("nordic", "thai") and s["pitch"] < 40:
        s["pitch"] = 45.0
    return s


def sample_of(code) -> dict:
    """The sample plan of ``code``: H1–H4 or a house of the catalogue (wanic_house_catalog, WANICNSURVEY-HIP-1-001 …)."""
    if isinstance(code, dict):                       # an entry itself (the catalogue checks its plans)
        return code
    if code in SAMPLES:
        return SAMPLES[code]
    from core import wanic_public_plans as PP        # 1.1 / 1.2: the DPT's and the agencies' own designs
    if PP.is_public(code) and PP.has_layout(code):
        return PP.sample(code)
    from core import wanic_house_catalog as HC
    return HC.catalog().get(code) or SAMPLES[DEFAULT_SAMPLE]


def house_data(sample=DEFAULT_SAMPLE, style=None, roof=None, carport=None, mirror=False) -> dict:
    """The whole building document of a sample in a style under a roof (at most 2 floors); a catalogue house
    keeps its own style and roof unless others are given. The user's own choices on top (owner, 15 Dec
    «ให้ผู้ใช้เลือกให้พอใจ»): ``carport`` "" / "1" / "2" (None = as the sample has it) and ``mirror`` (the plan
    left for right)."""
    sm = sample_of(sample)
    if carport is not None or mirror:
        sm = dict(sm)
        if carport is not None:
            sm["carport"] = str(carport)
        if mirror:
            from core import wanic_house_catalog as HC
            sm["floors"] = HC._mirror(sm["floors"])
    style = style or sm.get("style") or DEFAULT_STYLE
    roof = roof or sm.get("roof")
    st = STYLES.get(style) or STYLES[DEFAULT_STYLE]
    d = B.default_data()
    d["settings"].update(style_settings(style, roof or st["roof"]))
    d["settings"].pop("house_set", None)
    if sm.get("carport"):                            # the catalogue's car port, 1.50 m off the house's side
        d["settings"].update(carport=str(sm["carport"]), carport_side="right", carport_gap=1.5)
    if sm.get("lift") is not None:                   # a DPT house on posts (ใต้ถุน): its floor level
        d["settings"]["floor_lift"] = float(sm["lift"])
    if sm.get("settings"):                           # … and its storey height
        d["settings"].update(sm["settings"])
    if sm.get("boq_options"):                        # บ้านผู้ประสบภัย: the lean spec of its BOQ (no furniture …)
        d["boq_options"] = dict(d.get("boq_options") or {}, **sm["boq_options"])
    if sm.get("budget"):                             # … and its budget (materials + labour), checked in the BOQ
        d["budget"] = int(sm["budget"])
    from core import wanic_paint as PA               # สีทาบ้าน that suits the style (owner, 17 Dec)
    pub = (sm.get("settings") or {}).get("building_kind") == "public" or bool(sm.get("use"))
    ident = sample if isinstance(sample, str) else ((sm.get("source") or {}).get("code") or sm.get("name"))
    if sm.get("facade"):                             # มินิมอลขาว-ไม้: the kit of the facade and its colours
        d["settings"].update(facade_kit=sm["facade"], mini_facade=True, canopy=True)
        d["settings"]["paint"] = PA.KIT_SCHEME.get(sm["facade"], "W1")
    d["settings"].setdefault("paint", PA.scheme_for(style, ident, public=pub))
    if sm.get("use"):                                # แบบสาธารณะ: ประเภทการใช้อาคาร (กฎกระทรวง 2566 ข้อ 11)
        d["calc"] = {**(d.get("calc") or {}), "use": str(sm["use"])}
    if sm.get("pool"):                               # พูลวิลล่า: the pool behind the house (wanic_pool)
        d["settings"]["pool"] = dict(sm["pool"])
    floors = []
    unit_of = sm.get("unit_of")
    for k, plan in enumerate(sm["floors"]):          # a DPT ตึกแถว has 3–4 storeys (16 Dec)
        f = B.new_floor()
        f["rooms"] = [{"id": f"r{i + 1}", "name": n, "x": float(x), "y": float(y), "w": float(w), "d": float(dd)}
                      for i, (n, x, y, w, dd) in enumerate(plan)]
        top_ = k == len(sm["floors"]) - 1
        if unit_of:
            ops = _row_openings(f["rooms"], unit_of[k], st, k, sm.get("prefer"), top_)
        else:
            ops = openings(f["rooms"], st, k, sm.get("prefer"), top=top_, pool=bool(sm.get("pool")) and k == 0,
                           public=(sm.get("settings") or {}).get("building_kind") == "public")
        f["openings"] = [dict(o, id=f"o{i + 1}") for i, o in enumerate(ops)]
        floors.append(f)
    d["floors"] = floors
    if unit_of:
        d["settings"]["row_units"] = int(sm.get("units") or len(set(unit_of[0])))
    if len(floors) > 1:
        from core import wanic_stair_auto as SA
        groups = [[r for r, u in zip(floors[0]["rooms"], unit_of[0]) if u == u_] for u_ in sorted(set(unit_of[0]))] \
            if unit_of else [floors[0]["rooms"]]
        stairs = [s_ for s_ in (_stair(g, sm) for g in groups) if s_]
        stairs = [fit_stair(s_, g, d) for s_, g in zip(stairs, groups)]
        if stairs:
            SA.apply(d, stairs[0])
            for j, s_ in enumerate(stairs[1:], 2):          # a บ้านแถว: one stair in every unit
                for k, f in enumerate(d["floors"][:-1]):
                    f["stairs"].append(dict(s_, id=f"{SA.AUTO_ID}{k + 1}u{j}"))
    if sm.get("facade"):
        _feature_in_frame(d)
    if not sm.get("source"):                         # a ready-made house: the ridge not too high (owner 18 Dec)
        B.low_roof(d)
    B.entry_doors(d, st.get("inner") or "D1")       # a door where the porch meets the hall (owner 18 Dec)
    d["title"] = f"{sample} · {sm['name']} · {st['name']}"
    if sm.get("facade") == "GW":                 # the low front gable over the slat-walled bedroom (27 Dec)
        from core import wanic_minimal as MN
        fr_ = MN.front_room(d)
        if fr_ is not None:
            d["settings"]["front_gable_span"] = (float(fr_["x"]), float(fr_["x"]) + float(fr_["w"]))
            d["settings"]["front_out"] = 0.30
    return d


def _feature_in_frame(d):
    """มินิมอลขาว-ไม้: the frame on the front always holds the round window of its kit (as the pictures) — a
    plan whose front rooms are no bedroom gets it in the front window of the frame room."""
    from core import wanic_minimal as MN
    kit = MN.kit_of(d)
    rm = MN.front_room(d)
    if rm is None:
        return
    ops = d["floors"][0]["openings"]
    y0 = float(rm["y"])

    def wins(r):
        xa, xb = float(r["x"]), float(r["x"]) + float(r["w"])
        return [o for o in ops if o.get("type") == "window" and abs(float(o.get("y", -9)) - y0) < 0.05
                and xa < float(o.get("x", -9)) < xb]
    front = [r for r in d["floors"][0]["rooms"] if abs(float(r["y"]) - y0) < 1e-6]
    if any(o.get("style") == kit["feature"] for r in front for o in wins(r)):
        return
    # the frame room first, then a front bedroom, then any dry front room (the frame follows the window)
    order = [rm] + sorted((r for r in front if r is not rm and not _wet(r["name"])),
                          key=lambda r: (not r["name"].startswith("ห้องนอน"), float(r["x"])))
    fw = _width(kit["feature"])
    for r in order:
        here = wins(r)
        if not here:
            continue
        w0 = _width(here[0]["style"])
        xa, xb = float(r["x"]), float(r["x"]) + float(r["w"])
        if w0 + fw + 3 * 0.40 <= xb - xa + 1e-6:
            # the round window beside the room's own (its light and air kept, กฎกระทรวง ฉบับที่ 55 ข้อ 32)
            gap = (xb - xa - w0 - fw) / 3.0
            here[0]["x"] = round(xa + gap + w0 / 2.0, 3)
            ops.append({"type": "window", "x": round(xa + 2 * gap + w0 + fw / 2.0, 3), "y": round(y0, 3),
                        "style": kit["feature"]})
            return
        keep = here[0]["style"]
        here[0]["style"] = kit["feature"]
        if not check(d):
            return
        here[0]["style"] = keep


def summary(sample) -> dict:
    """{"floors", "bed", "bath", "size"} of a sample (the card's line)."""
    return summary_of(sample_of(sample))


def summary_of(sm) -> dict:
    allr = [r for fl in sm["floors"] for r in fl]
    bed = sum(1 for r in allr if r[0].startswith("ห้องนอน"))
    bath = sum(1 for r in allr if _wet(r[0]))
    g = sm["floors"][0]
    W = max(x + w for _, x, _, w, _ in g) - min(x for _, x, _, _, _ in g)
    D = max(y + dd for _, _, y, _, dd in g) - min(y for _, _, y, _, _ in g)
    area = sum(w * dd for fl in sm["floors"] for n, _, _, w, dd in fl if n != PORCH)
    return {"floors": len(sm["floors"]), "bed": bed, "bath": bath, "W": W, "D": D, "area": area}


# ---------------------------------------------------------------------------
# pictures: the site plan and the front of the house, side by side on a card
# ---------------------------------------------------------------------------

ROOM_FILL = {"ห้องนอน": (0.93, 0.90, 0.84), "ห้องน้ำ": (0.80, 0.90, 0.96), "ห้องครัว": (0.96, 0.92, 0.80),
             LIVING: (0.95, 0.93, 0.88), HALL: (0.92, 0.92, 0.92), STAIR: (0.85, 0.85, 0.85),
             PORCH: (0.78, 0.62, 0.45), "ห้องเก็บของ": (0.88, 0.88, 0.86), "ห้องทำงาน": (0.90, 0.92, 0.86),
             "ห้องรับประทานอาหาร": (0.95, 0.90, 0.82)}


def _fill(name):
    for k, v in ROOM_FILL.items():
        if name.startswith(k):
            return v
    return (0.93, 0.93, 0.93)


def _qc(c, a=255):
    from PySide6.QtGui import QColor
    return QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255), a)


def plan_image(sample, style=DEFAULT_STYLE, size=(320, 280), floor=0, carport=None, mirror=False):
    """The site plan of a sample: the lot in lawn, a gravel band round the house, the walk to the porch
    steps, trees, the rooms in colour with their names, the doors and the windows."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QFont, QFontMetrics, QImage, QPainter, QPen
    d = house_data(sample, style, carport=carport, mirror=mirror)
    fl = d["floors"][min(floor, len(d["floors"]) - 1)]
    rooms = fl["rooms"]
    x0 = min(r["x"] for r in rooms)
    y0 = min(r["y"] for r in rooms)
    x1 = max(r["x"] + r["w"] for r in rooms)
    y1 = max(r["y"] + r["d"] for r in rooms)
    from core import wanic_pool as PL                    # พูลวิลล่า: the pool and its deck behind the house
    pool = PL.layout(d)
    W, H = size
    margin = 2.5                                         # the yard round the house (m)
    xa, xb, yb = x0, x1, y1
    if pool:
        xa, xb, yb = min(x0, pool["deck"][0]), max(x1, pool["deck"][2]), max(y1, pool["deck"][3])
    sc = min((W - 8) / (xb - xa + 2 * margin), (H - 8) / (yb - y0 + 2 * margin + 1.5))
    ox = (W - (xb - xa) * sc) / 2 - xa * sc
    oy = 4 + (margin + 1.5) * sc - y0 * sc               # extra room in front for the walk

    def P(x, y):                                         # plan y 0 = the front, drawn at the bottom
        return QPointF(ox + x * sc, H - (oy + y * sc))

    img = QImage(W, H, QImage.Format_ARGB32)
    img.fill(_qc((0.55, 0.74, 0.42)))                    # the lawn
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    # flip so the front is at the bottom: y measured up from the bottom edge
    def R(xa, ya, xb, yb):
        a, b = P(xa, ya), P(xb, yb)
        return QRectF(min(a.x(), b.x()), min(a.y(), b.y()), abs(b.x() - a.x()), abs(b.y() - a.y()))

    # gravel band and the walk
    p.setPen(Qt.NoPen)
    p.setBrush(_qc((0.82, 0.80, 0.76)))
    p.drawRect(R(x0 - 1.0, y0 - 1.0, x1 + 1.0, y1 + 1.0))
    porch = [r for r in rooms if r["name"] == PORCH]
    px = (porch[0]["x"] + porch[0]["w"] / 2) if porch else (x0 + x1) / 2
    p.setBrush(_qc((0.70, 0.68, 0.64)))
    if floor == 0:
        p.drawRect(R(px - 0.6, y0 - margin - 1.5, px + 0.6, y0))
    # trees
    p.setBrush(_qc((0.30, 0.52, 0.28)))
    for tx, ty in ((xa - 1.8, y0 - 1.6), (xb + 1.8, y0 - 1.6), (xb + 1.8, yb + 1.6), (xa - 1.8, yb + 1.6)):
        c = P(tx, ty)
        p.drawEllipse(c, 0.8 * sc, 0.8 * sc)
    if pool:                                             # the deck, the coping, the water, the steps
        dx0, dy0, dx1, dy1 = pool["deck"]
        p.setBrush(_qc((0.66, 0.50, 0.36)))
        p.drawRect(R(dx0, dy0, dx1, dy1))
        px0, py0, pw_, pd_ = pool["x0"], pool["y0"], pool["W"], pool["D"]
        p.setBrush(_qc((0.90, 0.87, 0.80)))
        p.drawRect(R(px0 - 0.3, py0 - 0.3, px0 + pw_ + 0.3, py0 + pd_ + 0.3))
        p.setBrush(_qc((0.30, 0.68, 0.88)))
        p.drawRect(R(px0, py0, px0 + pw_, py0 + pd_))
        p.setPen(QPen(_qc((0.85, 0.95, 1.0)), 1))
        for i in range(1, 4):
            xx = px0 + i * 0.30
            p.drawLine(P(xx, py0 + pd_ / 2 - 0.6), P(xx, py0 + pd_ / 2 + 0.6))
        p.setPen(Qt.NoPen)
        ex, ey = pool["pit"]
        p.setBrush(_qc((0.45, 0.46, 0.47)))
        p.drawRect(R(ex, ey, ex + PL.PIT[0], ey + PL.PIT[1]))
        f_p = QFont()
        f_p.setPixelSize(max(7, min(14, int(sc * 0.32))))
        f_p.setBold(True)
        p.setFont(f_p)
        p.setPen(_qc((1.0, 1.0, 1.0)))
        p.drawText(R(px0, py0, px0 + pw_, py0 + pd_), Qt.AlignCenter,
                   f"สระว่ายน้ำ {pw_:.1f}×{pd_:.1f} ม.\nลึก {pool['depth']:.2f} ม.")
        p.setPen(Qt.NoPen)
    # the flower bed along the front (the ground floor)
    from core import wanic_house_furnish as FU
    if floor == 0:
        FU.flowers(p, P, sc, x0, x1, y0 - 0.55, (px, 0.95))
    # the floors, the furniture, the walls with their doors and windows (owner, 15 Dec «ใส่เฟอร์นิเจอร์
    # และอุปกรณ์ตามตัวอย่างให้น่าสนใจ»)
    openings = fl.get("openings") or []
    for r in rooms:
        FU.floor(p, P, sc, r, FU.kind_of(r["name"]))
    anchors = {}
    for k, r in enumerate(rooms):
        if r["name"] == STAIR:
            p.setPen(QPen(_qc((0.45, 0.45, 0.45)), 1))
            n = int(r["d"] / 0.25) if r["d"] >= r["w"] else int(r["w"] / 0.25)
            for j in range(1, n):
                if r["d"] >= r["w"]:
                    yy = r["y"] + j * r["d"] / n
                    p.drawLine(P(r["x"], yy), P(r["x"] + r["w"], yy))
                else:
                    xx = r["x"] + j * r["w"] / n
                    p.drawLine(P(xx, r["y"]), P(xx, r["y"] + r["d"]))
            # the arrow up
            a_, b_ = ((P(r["x"] + r["w"] / 2, r["y"] + 0.3), P(r["x"] + r["w"] / 2, r["y"] + r["d"] - 0.3))
                      if r["d"] >= r["w"] else (P(r["x"] + 0.3, r["y"] + r["d"] / 2), P(r["x"] + r["w"] - 0.3, r["y"] + r["d"] / 2)))
            p.setPen(QPen(_qc((0.20, 0.20, 0.20)), 1.2))
            p.drawLine(a_, b_)
            p.setBrush(_qc((0.20, 0.20, 0.20)))
            p.drawEllipse(b_, 2.5, 2.5)
        else:
            anchors[k] = FU.furnish(p, P, sc, r, openings, k)
    FU.walls(p, P, sc, rooms, openings, FU.TILE)
    # the names and sizes on a soft label
    font = QFont()
    font.setPixelSize(max(7, min(15, int(sc * 0.30))))
    font.setBold(True)
    for k, r in enumerate(rooms):
        if r["name"] == STAIR:
            continue
        rect = R(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"])
        f_ = QFont(font)
        f_.setPixelSize(max(7, min(font.pixelSize(), int(rect.width() / max(len(r["name"]), 1) * 1.9))))
        fm = QFontMetrics(f_)
        dim = f"{r['w'] * 1000:.0f}×{r['d'] * 1000:.0f}"
        f2 = QFont(f_)
        f2.setBold(False)
        f2.setPixelSize(max(7, int(f_.pixelSize() * 0.82)))
        fm2 = QFontMetrics(f2)
        show_dim = fm2.horizontalAdvance(dim) < rect.width() - 4 and rect.height() > 3.0 * f_.pixelSize()
        tw = max(fm.horizontalAdvance(r["name"]), fm2.horizontalAdvance(dim) if show_dim else 0) + 8
        th = f_.pixelSize() * 1.35 + (f2.pixelSize() * 1.25 if show_dim else 0)
        at = P(*anchors[k]) if anchors.get(k) else rect.center()
        cy = min(max(at.y(), rect.top() + th / 2 + 2), rect.bottom() - th / 2 - 2)
        lab = QRectF(rect.center().x() - tw / 2, cy - th / 2, tw, th)
        if lab.width() > rect.width():
            lab = QRectF(rect.left() + 1, lab.top(), rect.width() - 2, th)
        p.setPen(Qt.NoPen)
        p.setBrush(_qc((1.0, 1.0, 1.0), 185))
        p.drawRoundedRect(lab, 4, 4)
        p.setPen(_qc((0.12, 0.12, 0.12)))
        p.setFont(f_)
        p.drawText(QRectF(lab.left(), lab.top() + 1, lab.width(), f_.pixelSize() * 1.3), Qt.AlignCenter, r["name"])
        if show_dim:
            p.setFont(f2)
            p.setPen(_qc((0.40, 0.22, 0.10)))
            p.drawText(QRectF(lab.left(), lab.top() + f_.pixelSize() * 1.25, lab.width(), f2.pixelSize() * 1.3),
                       Qt.AlignCenter, f"({dim})")
    # the steps in front of the porch
    if porch and floor == 0:
        pr = porch[0]
        p.setPen(QPen(_qc((0.4, 0.4, 0.4)), 1))
        p.setBrush(_qc((0.80, 0.78, 0.74)))
        p.drawRect(R(px - 0.9, pr["y"] - 0.6, px + 0.9, pr["y"]))
    _plan_grid(p, rooms, P, sc, x0, y0, x1, y1)
    p.setPen(_qc((0.1, 0.1, 0.1)))
    small = QFont()
    small.setPixelSize(11 if W >= 300 else 9)
    p.setFont(small)
    p.drawText(QRectF(4, H - 16, W - 8, 14), Qt.AlignLeft,
               ("ผังบริเวณ · " if W >= 300 else "") + (f"ชั้น {floor + 1} · " if len(d["floors"]) > 1 else "")
               + f"{(x1 - x0) * 1000:.0f} × {(y1 - y0) * 1000:.0f} มม." + (" · ด้านหน้าอยู่ล่าง" if W >= 300 else ""))
    p.end()
    return img


def plans_image(sample, style=DEFAULT_STYLE, size=(320, 280), carport=None, mirror=False):
    """The furnished plan of every floor in one picture: one floor alone, two floors side by side (or one
    above the other when the picture is tall) — owner, 15 Dec «ในผังบริเวณ ชั้น 1 ชั้น 2 ใส่เฟอร์นิเจอร์»."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter
    d = house_data(sample, style, carport=carport, mirror=mirror)
    n = len(d["floors"])
    W, H = size
    if n < 2:
        return plan_image(sample, style, size, 0, carport, mirror)
    tall = H > W * 1.25
    part = (W, H // 2) if tall else (W // 2, H)
    img = QImage(W, H, QImage.Format_ARGB32)
    img.fill(_qc((0.55, 0.74, 0.42)))
    p = QPainter(img)
    for k in range(2):
        im = plan_image(sample, style, part, k, carport, mirror)
        p.drawImage(QPointF(0, k * part[1]) if tall else QPointF(k * part[0], 0), im)
    p.setPen(_qc((1, 1, 1)))
    if tall:
        p.drawLine(0, part[1], W, part[1])
    else:
        p.drawLine(part[0], 0, part[0], H)
    p.end()
    return img


def grid_lines(rooms, merge=0.30):
    """The grid of a plan: the wall lines across (x) and along (y) the house, lines closer than
    ``merge`` metres taken as one, as two sorted lists in metres."""
    def lines(vals):
        out = []
        for v in sorted(vals):
            if not out or v - out[-1] > merge:
                out.append(round(v, 3))
        return out
    return (lines([r["x"] for r in rooms] + [r["x"] + r["w"] for r in rooms]),
            lines([r["y"] for r in rooms] + [r["y"] + r["d"] for r in rooms]))


def _plan_grid(p, rooms, P, sc, x0, y0, x1, y1):
    """Grid lines with bubbles (1, 2, 3 … across, A, B, C … along) and the dimension chain between
    them in millimetres, at the back and on the left of the plan, so the sizes can be read off."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
    xs, ys = grid_lines(rooms)
    red, ink = QColor(180, 40, 40), QColor(40, 40, 40)
    fpx = max(7, min(12, int(sc * 0.36)))
    f = QFont()
    f.setPixelSize(fpx)
    fm = QFontMetrics(f)
    rb = max(fpx * 0.75, 0.30 * sc)                      # the bubble radius (px)
    ext_d, ext_b = 0.85, 0.85 + 2 * rb / sc + 0.25      # the dim line and the bubbles, metres out
    pen = QPen(red, 1, Qt.DashDotLine)
    p.setFont(f)
    # the grid lines across the plan, from the bubble to the far side
    p.setPen(pen)
    for x in xs:
        p.drawLine(P(x, y1 + ext_b - rb / sc), P(x, y0 - 0.4))
    for y in ys:
        p.drawLine(P(x0 - ext_b + rb / sc, y), P(x1 + 0.4, y))
    # the bubbles
    for k, x in enumerate(xs):
        c = P(x, y1 + ext_b)
        p.setPen(QPen(red, 1.2))
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(c, rb, rb)
        p.setPen(red)
        p.drawText(QRectF(c.x() - rb, c.y() - rb, 2 * rb, 2 * rb), Qt.AlignCenter, str(k + 1))
    for k, y in enumerate(ys):
        c = P(x0 - ext_b, y)
        p.setPen(QPen(red, 1.2))
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(c, rb, rb)
        p.setPen(red)
        p.drawText(QRectF(c.x() - rb, c.y() - rb, 2 * rb, 2 * rb), Qt.AlignCenter, chr(65 + k % 26))
    # the dimension chains (mm) with ticks
    p.setPen(QPen(ink, 1))
    a, b = P(xs[0], y1 + ext_d), P(xs[-1], y1 + ext_d)
    p.drawLine(a, b)
    for x in xs:
        q = P(x, y1 + ext_d)
        p.drawLine(q.x() - 3, q.y() + 3, q.x() + 3, q.y() - 3)
    for xa, xb in zip(xs, xs[1:]):
        t = f"{(xb - xa) * 1000:.0f}"
        qa, qb = P(xa, y1 + ext_d), P(xb, y1 + ext_d)
        if fm.horizontalAdvance(t) < qb.x() - qa.x() + 6:
            p.drawText(QRectF(qa.x(), qa.y() - fpx * 1.35, qb.x() - qa.x(), fpx * 1.3),
                       Qt.AlignHCenter | Qt.AlignBottom, t)
    a, b = P(x0 - ext_d, ys[0]), P(x0 - ext_d, ys[-1])
    p.drawLine(a, b)
    for y in ys:
        q = P(x0 - ext_d, y)
        p.drawLine(q.x() - 3, q.y() + 3, q.x() + 3, q.y() - 3)
    for ya, yb in zip(ys, ys[1:]):
        t = f"{(yb - ya) * 1000:.0f}"
        qa, qb = P(x0 - ext_d, ya), P(x0 - ext_d, yb)
        h = qa.y() - qb.y()
        if fm.horizontalAdvance(t) < h + 6:
            p.save()
            p.translate(qa.x() - 2, (qa.y() + qb.y()) / 2)
            p.rotate(-90)
            p.drawText(QRectF(-h / 2, -fpx * 1.3, h, fpx * 1.3), Qt.AlignHCenter | Qt.AlignBottom, t)
            p.restore()


def view_image(sample, style=DEFAULT_STYLE, roof=None, size=(320, 280), carport=None, mirror=False):
    """The front of the house as it will be built: the walls of each floor in the style's colour, the
    front doors and windows, the porch and its steps, and the chosen roof's shape in the tile colour."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF
    from core import wanic_catalog as CAT
    d = house_data(sample, style, roof, carport=carport, mirror=mirror)
    s = d["settings"]
    st = STYLES.get(style) or STYLES[DEFAULT_STYLE]
    roof = s["roof"]
    nf = len(d["floors"])
    g = d["floors"][0]["rooms"]
    x0 = min(r["x"] for r in g)
    x1 = max(r["x"] + r["w"] for r in g)
    fh = float(s.get("floor_h") or 3.0)
    lift = float(s.get("floor_lift") or 0.6)
    ov = float(s.get("overhang") or 0.6)
    import math
    span = x1 - x0
    rise = {"shed": 0.12, "mini1": 0.10, "mini2": 0.16, "mini3": 0.10, "mini4": 0.16}.get(roof)
    rise_h = (span * rise) if rise else (span / 2 + ov) * math.tan(math.radians(float(s.get("pitch") or 30)))
    if roof in ("hip", "manila", "double"):
        rise_h = min(rise_h, span * 0.35)
    Htot = lift + nf * fh + rise_h + 0.6
    W, H = size
    sc = min((W - 30) / (span + 2 * ov + 2.0), (H - 40) / Htot)
    gx = W / 2 - (x0 + x1) / 2 * sc
    gy = H - 26

    def P(x, z):
        return QPointF(gx + x * sc, gy - z * sc)

    img = QImage(W, H, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, H)
    sky.setColorAt(0, _qc((0.62, 0.80, 0.95)))
    sky.setColorAt(1, _qc((0.92, 0.96, 0.99)))
    p.fillRect(0, 0, W, H, sky)
    p.fillRect(QRectF(0, gy, W, H - gy), _qc((0.52, 0.72, 0.40)))
    # walls, floor by floor (the upper floor's own width)
    from core import wanic_paint as PA
    paint_ = PA.scheme(d.get("settings"))
    wall, trim, tile = (_qc(paint_["wall"] if paint_ else st["wall"]), _qc(st["trim"]),
                        _qc(CAT.TILE_COLORS.get(st["tile"]) or (0.5, 0.5, 0.5)))
    edge = QPen(_qc((0.30, 0.30, 0.30)), 1.2)
    top_x0, top_x1 = x0, x1
    for k, fl in enumerate(d["floors"]):
        rs = fl["rooms"]
        fx0 = min(r["x"] for r in rs)
        fx1 = max(r["x"] + r["w"] for r in rs)
        z0 = lift + k * fh
        porch = [r for r in rs if r["name"] == PORCH]
        p.setPen(edge)
        p.setBrush(wall)
        p.drawRect(QRectF(P(fx0, z0 + fh), P(fx1, z0)))
        p.setBrush(_qc((0.75, 0.75, 0.73)))
        p.drawRect(QRectF(P(fx0 - 0.1, z0), P(fx1 + 0.1, z0 - 0.15)))
        for pr in porch:                                 # the porch: an open front, a rail upstairs
            p.setBrush(_qc((0.55, 0.40, 0.28)) if k == 0 else _qc((0.90, 0.90, 0.90)))
            if k == 0:
                p.drawRect(QRectF(P(pr["x"], z0), P(pr["x"] + pr["w"], z0 - lift)))
                for j in range(3):                       # steps
                    zz = z0 - lift * (j + 1) / 4
                    p.drawLine(P(pr["x"] + pr["w"] / 2 - 0.9, zz), P(pr["x"] + pr["w"] / 2 + 0.9, zz))
            else:
                p.setPen(QPen(trim, 2))
                p.drawLine(P(pr["x"], z0 + 1.0), P(pr["x"] + pr["w"], z0 + 1.0))
                p.setPen(edge)
        # front openings: on the front-most wall line of each room
        fy = min(r["y"] for r in rs)
        for o in fl.get("openings") or []:
            spec = CAT.OPENING_TYPES.get(o.get("style")) or {}
            w_ = float(spec.get("w") or 0.9)
            on_front = any(abs(o["y"] - r["y"]) < 1e-6 and r["x"] - 1e-6 <= o["x"] <= r["x"] + r["w"] + 1e-6
                           and (abs(r["y"] - fy) < 1e-6 or any(q["name"] == PORCH and abs(q["y"] + q["d"] - o["y"])
                                                               < 1e-6 for q in rs)) for r in rs)
            if not on_front:
                continue
            if o["type"] == "door":
                h_, sill = float(spec.get("h") or 2.0), 0.0
            else:
                h_, sill = float(spec.get("h") or 1.1), float(spec.get("sill") or 0.9)
            p.setPen(QPen(trim, 2))
            p.setBrush(_qc((0.55, 0.70, 0.82)) if (spec.get("glass") or 0) > 0.3 else _qc((0.55, 0.38, 0.22)))
            if spec.get("shape") == "round":
                c = P(o["x"], z0 + sill + h_ / 2)
                p.drawEllipse(c, w_ / 2 * sc, h_ / 2 * sc)
            else:
                p.drawRect(QRectF(P(o["x"] - w_ / 2, z0 + sill + h_), P(o["x"] + w_ / 2, z0 + sill)))
        if k == nf - 1:
            top_x0, top_x1 = fx0, fx1
    # the roof
    zt = lift + nf * fh
    a, b = top_x0 - ov, top_x1 + ov
    mid = (a + b) / 2
    p.setPen(QPen(_qc((0.25, 0.25, 0.25)), 1.4))
    p.setBrush(tile)
    poly = []
    if roof == "gable" or roof == "nordic":
        poly = [P(a, zt - 0.1), P(mid, zt + rise_h), P(b, zt - 0.1)]
    elif roof == "hip":
        q = (b - a) * 0.22
        poly = [P(a, zt - 0.1), P(a + q, zt + rise_h), P(b - q, zt + rise_h), P(b, zt - 0.1)]
    elif roof == "manila":
        q = (b - a) * 0.22
        poly = [P(a, zt - 0.1), P(a + q, zt + rise_h * 0.6), P(mid - 0.3, zt + rise_h * 0.6),
                P(mid, zt + rise_h), P(mid + 0.3, zt + rise_h * 0.6), P(b - q, zt + rise_h * 0.6), P(b, zt - 0.1)]
    elif roof == "thai":
        e = (b - a) * 0.12
        poly = [P(a - e, zt - 0.4), P(a + e, zt + rise_h * 0.25), P(mid, zt + rise_h * 1.1),
                P(b - e, zt + rise_h * 0.25), P(b + e, zt - 0.4)]
    elif roof == "double":
        poly = [P(a, zt - 0.1), P(mid, zt + rise_h), P(b, zt - 0.1)]
        p.drawPolygon(QPolygonF(poly))
        c0, c1 = a + (b - a) * 0.15, a + (b - a) * 0.55
        poly = [P(c0, zt - 0.3), P((c0 + c1) / 2, zt + rise_h * 0.55), P(c1, zt - 0.3)]
    elif roof in ("shed", "mini1", "mini3"):
        poly = [P(a, zt), P(a, zt + rise_h + 0.5), P(b, zt + 0.5), P(b, zt)]
    elif roof in ("mini2", "mini4"):
        poly = [P(a, zt), P(a, zt + rise_h * 0.6 + 0.4), P(mid, zt + 0.4), P(mid, zt)]
        p.drawPolygon(QPolygonF(poly))
        poly = [P(mid - 0.2, zt), P(mid - 0.2, zt + rise_h + 0.9), P(b, zt + 0.9), P(b, zt)]
        if roof == "mini4":
            p.setBrush(_qc((0.79, 0.58, 0.37)))
            p.drawRect(QRectF(P(mid - 0.2, zt + 0.9), P(b, zt + 0.4)))
            p.setBrush(tile)
    else:
        poly = [P(a, zt - 0.1), P(a + 0.2, zt + rise_h), P(b - 0.2, zt + rise_h), P(b, zt - 0.1)]
    if poly:
        p.drawPolygon(QPolygonF(poly))
    # the fascia / eave line
    p.setPen(QPen(trim, max(2.0, sc * 0.12)))
    p.drawLine(P(a, zt - 0.1), P(b, zt - 0.1))
    p.setPen(_qc((0.1, 0.1, 0.1)))
    f = QFont()
    f.setPixelSize(11)
    p.setFont(f)
    p.drawText(QRectF(4, H - 16, W - 8, 14), Qt.AlignLeft,
               f"ภาพด้านหน้า · {ROOFS.get(roof, roof).split(' —')[0]} · {nf} ชั้น")
    p.end()
    return img


def card_image(sample, style=DEFAULT_STYLE, roof=None, size=(640, 280)):
    """The site plan and the picture of the house together on one card (owner: «ให้อยู่ด้วยกัน»)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage, QPainter
    W, H = size
    img = QImage(W, H, QImage.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    p.drawImage(QPointF(0, 0), plan_image(sample, style, (W // 2 - 2, H)))
    p.drawImage(QPointF(W // 2 + 2, 0), view_image(sample, style, roof, (W // 2 - 2, H)))
    p.end()
    return img


def check(data) -> list:
    """What a built house misses (empty = complete): every room reached by a door, a bedroom and a bathroom,
    a front door, windows, a stair for 2 floors — the test and the panel's report use it."""
    probs = []
    floors = data.get("floors") or []
    if not floors or len(floors) > 4:                  # ตึกแถวของกรมโยธาฯ สูงถึง 4 ชั้น (16 Dec)
        probs.append("จำนวนชั้นต้อง 1–4 ชั้น")
    names = [r["name"] for f in floors for r in f.get("rooms") or []]
    # อาคารสาธารณะ/ศาสนสถานของกรมโยธาฯ (โบสถ์ ศาลา มัสยิด …, 16 Dec): no bedroom or bathroom asked of it
    public = (data.get("settings") or {}).get("building_kind") == "public"
    if not public and not any(n.startswith("ห้องนอน") for n in names):
        probs.append("ไม่มีห้องนอน")
    if not public and not any(_wet(n) for n in names):
        probs.append("ไม่มีห้องน้ำ")
    for k, f in enumerate(floors):
        rooms = f.get("rooms") or []
        ops = f.get("openings") or []
        for r in rooms:
            if r["name"] in (PORCH, STAIR, HALL) + OPEN_SPACES:
                continue
            on = [o for o in ops if o["type"] == "door" and any(
                e[0] == "y" and abs(o["y"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["x"] <= e[3] + 1e-6 or
                e[0] == "x" and abs(o["x"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["y"] <= e[3] + 1e-6
                for e in _edges(r))]
            if not on and B.split_room(r["name"]) and any(
                    o is not r and o["name"] == r["name"] and shared(r, o) for o in rooms) and any(
                    o["type"] == "door" and o.get("x") is not None and any(
                        abs(o["y"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["x"] <= e[3] + 1e-6 if e[0] == "y" else
                        abs(o["x"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["y"] <= e[3] + 1e-6
                        for p in rooms if p["name"] == r["name"] for e in _edges(p)) for o in ops):
                continue                                   # a grid piece of a large room: its door is on a piece
            if not on:
                probs.append(f"ชั้น {k + 1}: {r['name']} ไม่มีประตู")
        if not any(o["type"] == "window" for o in ops):
            probs.append(f"ชั้น {k + 1}: ไม่มีหน้าต่าง")
    for k, f in enumerate(floors[:-1]):                # every storey below the top needs its stair
        if not f.get("stairs"):
            probs.append(f"ชั้น {k + 1} ไม่มีบันไดขึ้นชั้น {k + 2}" if len(floors) > 2 else "บ้าน 2 ชั้นไม่มีบันได")
    return probs + room_law(data)


def _opening_size(o) -> tuple:
    from core import wanic_catalog as CAT
    spec = CAT.OPENING_TYPES.get(o.get("style")) or {}
    w = float(o.get("w") or spec.get("w") or (0.9 if o.get("type") == "door" else 1.2))
    h = float(o.get("h") or spec.get("h") or (2.0 if o.get("type") == "door" else 1.1))
    return w, h


def _on_edge(o, r) -> bool:
    return any(e[0] == "y" and abs(o["y"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["x"] <= e[3] + 1e-6 or
               e[0] == "x" and abs(o["x"] - e[1]) < 1e-6 and e[2] - 1e-6 <= o["y"] <= e[3] + 1e-6
               for e in _edges(r))


#: the rooms people live in (ช่องเปิดสู่ภายนอก ≥ 10 % ของพื้นที่ห้อง)
_LIVED = ("ห้องนอน", LIVING, "ห้องรับประทานอาหาร", "ห้องครัว", "ห้องทำงาน")


def room_law(data) -> list:
    """ขนาดห้องตามกฎหมายควบคุมอาคาร (owner 16 Dec «ตรวจดูว่า แต่ละห้อง… ไม่น้อยกว่า พรบ.ควบคุมอาคาร และ
    กฎกระทรวง… กำหนด»): the problems of a house (empty = every room complies), by กฎกระทรวงฉบับที่ 55
    (พ.ศ. 2543) แก้ไขถึงฉบับที่ 68 — ข้อ 20 ห้องนอน, ข้อ 21 ทางเดิน, ข้อ 22 ระยะดิ่ง, ข้อ 23 บันได, ข้อ 3/4 บ้านแถว
    (owner 16 Dec «ทุกห้องที่สร้างออกมาให้เป็นไปตาม พรบ.ควบคุมอาคาร และ กฎกระทรวง ที่บังคับใช้») — and the
    design minimums of the bathroom and the openings (see :data:`wanic_house_catalog.ROOM_LAW`)."""
    from core import wanic_house_catalog as HC
    law = HC.ROOM_LAW
    probs = []
    floors = data.get("floors") or []
    H = float((data.get("settings") or {}).get("floor_h") or 3.0)
    if H < law["living_clear"] - 1e-6:
        probs.append(f"ความสูงชั้น {H:.2f} ม. ต่ำกว่าระยะดิ่ง {law['living_clear']:.2f} ม. (กฎกระทรวงฉบับที่ 55 ข้อ 22)")
    for k, f in enumerate(floors):
        rooms = f.get("rooms") or []
        ops = f.get("openings") or []
        for r in rooms:
            n, w, d = r.get("name") or "", float(r["w"]), float(r["d"])
            a, side = w * d, min(w, d)
            at = f"ชั้น {k + 1}: {n} {w:.2f} × {d:.2f} ม. ({a:.2f} ตร.ม.)"
            if n.startswith("ห้องนอน"):
                if a < law["bed_area"] - 1e-6:
                    probs.append(f"{at} เล็กกว่า {law['bed_area']:.0f} ตร.ม. (กฎกระทรวงฉบับที่ 55 ข้อ 20)")
                if side < law["bed_side"] - 1e-6:
                    probs.append(f"{at} ด้านแคบน้อยกว่า {law['bed_side']:.2f} ม. (กฎกระทรวงฉบับที่ 55 ข้อ 20)")
            elif _wet(n):
                if a < law["bath_area"] - 1e-6 or side < law["bath_side"] - 1e-6:
                    probs.append(f"{at} เล็กกว่า {law['bath_area']:.2f} ตร.ม. หรือกว้างน้อยกว่า "
                                 f"{law['bath_side']:.2f} ม. (เกณฑ์ออกแบบห้องน้ำรวมส้วม)")
            elif n == HALL and side < law["hall"] - 1e-6:
                probs.append(f"{at} ทางเดินกว้างน้อยกว่า {law['hall']:.2f} ม. (กฎกระทรวงฉบับที่ 55 ข้อ 21)")
            if n.startswith(_LIVED) and B.split_room(n):
                parts = [q for q in rooms if q.get("name") == n]
                if r is not parts[0]:
                    continue                               # a large room in grid pieces: counted once, as a whole
                a = sum(float(q["w"]) * float(q["d"]) for q in parts)
                vent = sum(_vent(q, rooms, ops) for q in parts)
                if len(parts) > 1:
                    at = f"ชั้น {k + 1}: {n} ({len(parts)} ช่วงเสา {a:.2f} ตร.ม.)"
                if vent < law["vent"] * a - 1e-6:
                    probs.append(f"{at} ช่องเปิดสู่ภายนอก {vent:.2f} ตร.ม. น้อยกว่า 10 % ของพื้นที่ห้อง "
                                 f"(เกณฑ์การระบายอากาศ)")
            elif n.startswith(_LIVED):
                vent = _vent(r, rooms, ops)
                if vent < law["vent"] * a - 1e-6:
                    probs.append(f"{at} ช่องเปิดสู่ภายนอก {vent:.2f} ตร.ม. น้อยกว่า 10 % ของพื้นที่ห้อง "
                                 f"(เกณฑ์การระบายอากาศ)")
    # บันได กฎกระทรวงฉบับที่ 55: ข้อ 23 อาคารอยู่อาศัย (กว้าง ≥ 0.80 ลูกตั้ง ≤ 0.20 ลูกนอน ≥ 0.22 ช่วงละ ≤ 3.00 ม.) ·
    # ข้อ 24 อาคารอื่น (กว้าง ≥ 1.20/1.50 ลูกตั้ง ≤ 0.18 ลูกนอน ≥ 0.25 ช่วงละ ≤ 4.00 ม.)
    from core import wanic_stair_auto as SA
    LAW_ = SA.law_of(data)
    cl_ = f"(กฎกระทรวงฉบับที่ 55 {LAW_['clause']})"
    sset = B.settings_of(data)
    for k, f in enumerate(floors[:-1]):
        for st_ in f.get("stairs") or []:
            try:
                lay = B.stair_layout(st_, sset)
            except Exception:                            # noqa: BLE001 -- a stair the layout cannot read
                continue
            R_, g_, w_ = float(lay["R"]), float(lay["g"]), float(st_.get("w") or 1.0)
            fl_ = [int(x["n"]) for x in lay["flights"]]
            at = f"ชั้น {k + 1}: บันได"
            if w_ < LAW_["width"] - 1e-6:
                probs.append(f"{at} กว้าง {w_:.2f} ม. น้อยกว่า {LAW_['width']:.2f} ม. {cl_}")
            if R_ > LAW_["riser"] + 1e-6:
                probs.append(f"{at} ลูกตั้ง {R_ * 100:.1f} ซม. เกิน {LAW_['riser'] * 100:.0f} ซม. {cl_}")
            if g_ < LAW_["going"] - 1e-6:
                probs.append(f"{at} ลูกนอน {g_ * 100:.1f} ซม. น้อยกว่า {LAW_['going'] * 100:.0f} ซม. {cl_}")
            if any(n_ * R_ > LAW_["flight_rise"] + 1e-6 for n_ in fl_):
                probs.append(f"{at} ช่วงบันไดสูงเกิน {LAW_['flight_rise']:.2f} ม. โดยไม่มีชานพัก {cl_}")
    # บันไดหนีไฟ ข้อ 25, 27–31 (owner 29 Dec): what fails, with the clause
    try:
        from core import wanic_fire_law as FL_
        probs.extend(f"{t_} (กฎกระทรวงฉบับที่ 55 {c_})" + (f" — {f_}" if f_ else "")
                     for c_, ok_, t_, f_ in FL_.checks(data) if not ok_)
    except Exception:                                    # noqa: BLE001 -- the other checks stand
        pass
    units = data.get("units") or (data.get("settings") or {}).get("row_units")
    if units and floors:
        g = floors[0].get("rooms") or [{"x": 0, "y": 0, "w": 0, "d": 0}]
        u = int(units)
        W = max(float(r["x"]) + float(r["w"]) for r in g)
        D = max(float(r["y"]) + float(r["d"]) for r in g) - min(float(r["y"]) for r in g)
        ground = sum(float(r["w"]) * float(r["d"]) for r in g) / u
        lo, hi = law["row_depth"]
        if W / u < law["row_front"] - 1e-6:
            probs.append(f"บ้านแถวกว้างคูหาละ {W / u:.2f} ม. น้อยกว่า {law['row_front']:.2f} ม. (กฎกระทรวงฉบับที่ 55 ข้อ 3)")
        if not lo - 1e-6 <= D <= hi + 1e-6:
            probs.append(f"บ้านแถวลึก {D:.2f} ม. ต้อง {lo:.0f}–{hi:.0f} ม. (กฎกระทรวงฉบับที่ 55 ข้อ 3)")
        if ground < law["row_ground"] - 1e-6:
            probs.append(f"บ้านแถวพื้นที่ชั้นล่างคูหาละ {ground:.2f} ตร.ม. น้อยกว่า {law['row_ground']:.0f} ตร.ม. "
                         f"(กฎกระทรวงฉบับที่ 55 ข้อ 3)")
        if u > law["row_units"] or W > law["row_len"] + 1e-6:
            probs.append(f"บ้านแถว {u} คูหา ยาว {W:.2f} ม. เกิน {law['row_units']} คูหา หรือ {law['row_len']:.0f} ม. "
                         f"(กฎกระทรวงฉบับที่ 55 ข้อ 4)")
    return probs


#: อารยสถาปัตย์ — สิ่งอำนวยความสะดวกสำหรับผู้พิการ ผู้สูงอายุ และคนทุกวัย (กฎกระทรวงกำหนดสิ่งอำนวยความสะดวกในอาคาร
#: สำหรับผู้พิการหรือทุพพลภาพ และคนชรา พ.ศ. 2548 แก้ไขฉบับที่ 2 พ.ศ. 2564) — the figures as the DPT draws them in its
#: own แบบบ้านอารยสถาปัตย์ 1 (รายการประกอบแบบ «ข้อแนะนำการออกแบบ» แผ่น 3 และแบบขยายห้องน้ำ WC1 แผ่น 19)
ACCESS = dict(ramp=12.0,        # ทางลาดความชัน 1:12
              step=0.02,        # a level difference the wheelchair takes without a ramp (ลาดเอียงที่ขอบประตู)
              door=0.90,        # ประตูกว้างอย่างน้อย 90 ซม. (บานเลื่อน หรือบานเปิดออก)
              turn=1.50,        # วงหมุนรถเข็น ø 1.50 ม. ในห้องน้ำ
              rail_h=0.80, rail_d=(0.03, 0.04), rail_gap=0.05,   # ราวจับสูง 80 ซม. ø 3–4 ซม. ห่างผนัง ≥ 5 ซม.
              switch=0.90, socket=0.45)                          # สวิตช์สูงไม่เกิน 90 ซม. ปลั๊กสูง ≥ 45 ซม.
ACCESS_WORDS = ("ผู้พิการ", "คนพิการ", "ผู้สูงอายุ", "อารย")


def access_lines(data) -> list:
    """What a public building (settings building_kind "public") needs for wheelchair users, checked on the model:
    a ramp at 1:12 up to the floor, an accessible toilet that holds the ø 1.50 m turning circle with a door ≥ 0.90 m,
    the doors of the ground floor ≥ 0.90 m — lines for the panel and the calc book (advice: it does not stop the
    build; the agency's own drawing keeps its ramp and fittings)."""
    if (data.get("settings") or {}).get("building_kind") != "public":
        return []
    A = ACCESS
    src = "(กฎกระทรวงสิ่งอำนวยความสะดวกฯ พ.ศ. 2548 · แบบอารยสถาปัตย์ กรมโยธาธิการและผังเมือง)"
    out = []
    lift = float((data.get("settings") or {}).get("floor_lift") or 0.0)
    if lift > A["step"] + 1e-9 and (data.get("settings") or {}).get("ramp", True) is not False:
        L = lift * A["ramp"]
        from core import wanic_access as AC
        p_ = AC.plan(data)
        made = (f" — สร้างในโมเดลแล้วหน้าอาคาร {len(p_['runs'])} ช่วงลาด" +
                (f" {len(p_['turns'])} ชานพักกลับตัว" if p_["turns"] else "") +
                " กว้างสุทธิ 0.90 ม. ยกขอบ 2 ข้าง ราวสเตนเลส (คิดใน BOQ)") if p_ else ""
        out.append(f"ทางลาดผู้ใช้รถเข็นขึ้นพื้นอาคาร +{lift:.2f} ม.: ความชัน 1:{A['ramp']:g} ยาวอย่างน้อย {L:.2f} ม.{made} "
                   f"ราวจับสองข้างสูง {A['rail_h']:.2f} ม. ø {A['rail_d'][0] * 100:g}–{A['rail_d'][1] * 100:g} ซม. "
                   f"ห่างผนัง ≥ {A['rail_gap'] * 100:g} ซม. {src}")
    floors = data.get("floors") or []
    g = floors[0] if floors else {}
    rooms = g.get("rooms") or []
    acc = [r for r in rooms if _wet(r.get("name") or "") and any(w in (r.get("name") or "") for w in ACCESS_WORDS)]
    if not acc:
        out.append(f"ไม่มีห้องน้ำสำหรับผู้พิการที่ชั้น 1 — จัดอย่างน้อย 1 ห้อง กว้างพอวงหมุนรถเข็น ø {A['turn']:.2f} ม. "
                   f"ประตูกว้าง ≥ {A['door']:.2f} ม. บานเลื่อนหรือเปิดออก {src}")
    for r in acc:
        side = min(float(r["w"]), float(r["d"]))
        if side < A["turn"] - 1e-6:
            out.append(f"ชั้น 1: {r['name']} ด้านแคบ {side:.2f} ม. น้อยกว่าวงหมุนรถเข็น ø {A['turn']:.2f} ม. {src}")
        doors = [o for o in g.get("openings") or [] if o.get("type") == "door" and _on_edge(o, r)]
        if doors and max(_opening_size(o)[0] for o in doors) < A["door"] - 1e-6:
            out.append(f"ชั้น 1: ประตู{r['name']} กว้าง {max(_opening_size(o)[0] for o in doors):.2f} ม. "
                       f"น้อยกว่า {A['door']:.2f} ม. {src}")
    wet = [r for r in rooms if _wet(r.get("name") or "") and r not in acc]
    narrow = sorted({round(_opening_size(o)[0], 2) for o in g.get("openings") or []
                     if o.get("type") == "door" and _opening_size(o)[0] < A["door"] - 1e-6
                     and not any(_on_edge(o, r) for r in wet)})
    if narrow:
        out.append("ชั้น 1: ประตูกว้าง " + ", ".join(f"{w:.2f}" for w in narrow) +
                   f" ม. — ทางที่ผู้ใช้รถเข็นผ่านต้องกว้าง ≥ {A['door']:.2f} ม. {src}")
    return out


def room_law_lines(data) -> list:
    """The panel's/calc book's lines: what was checked and the problems, or that every room complies."""
    probs = room_law(data)
    head = ("ตรวจขนาดห้องตามกฎกระทรวงฉบับที่ 55 (พ.ศ. 2543) แก้ไขถึงฉบับที่ 68 (พ.ศ. 2563) ออกตาม พ.ร.บ.ควบคุมอาคาร "
            "พ.ศ. 2522: ข้อ 20 ห้องนอน ≥ 8 ตร.ม. ด้านแคบ ≥ 2.50 ม. · ข้อ 21 ทางเดิน ≥ 1.00 ม. · ข้อ 22 ระยะดิ่ง ≥ 2.60 ม. · "
            "ข้อ 23 บันได กว้าง ≥ 0.80 ม. ลูกตั้ง ≤ 0.20 ม. ลูกนอน ≥ 0.22 ม. · ข้อ 3, 4 บ้านแถว · เกณฑ์ออกแบบ: ห้องน้ำ ≥ 1.50 ตร.ม. กว้าง ≥ 0.90 ม., ช่องเปิด ≥ 10 % ของพื้นที่ห้อง")
    return [head] + (probs or ["ทุกห้องผ่านขนาดขั้นต่ำตามกฎหมาย"])


def copy_of(data) -> dict:
    return copy.deepcopy(data)


def province_design_text(province: str, district: str = "") -> str:
    """What the province brings to the structure of the house (owner 16 Dec «เลือกจังหวัดที่สร้าง … นำรายการ
    คำนวณโครงสร้างของแต่ละจังหวัดเข้ามาใช้»): its wind zone and its seismic area."""
    from core import wanic_lateral as LT
    if not province:
        return "ยังไม่ได้เลือกจังหวัด — เลือกก่อนสร้าง เพื่อออกแบบรับแรงลมและแผ่นดินไหวของจังหวัดนั้น"
    wz = LT.wind_zone_of(province)
    v50, tf = LT.WIND_ZONES[wz]
    wind = f"ลม: กลุ่ม {wz} V50 {v50:g} ม./วินาที" + (f" × TF {tf:g} (พายุไต้ฝุ่น)" if tf > 1 else "") + \
        " (มยผ. 1311-50)"
    area = LT.seismic_area(province)
    # the values the calculation itself takes for the place (the district's, the province's largest, the basin)
    p = LT.params_of({"province": province, "lateral": {"district": district} if district else {}})
    where = {"district": f"อ.{district}", "province max": "ค่าสูงสุดของจังหวัด — เลือกอำเภอเพื่อใช้ค่าของอำเภอ"}.get(
        p.get("ss_from") or "", "")
    vals = (f"แอ่งกรุงเทพ โซน {p['basin_zone']}" if p.get("basin_zone") else
            f"Ss {p['Ss']:g}g S1 {p['S1']:g}g" + (f" ({where})" if where else ""))
    if area:
        eq = (f"แผ่นดินไหว: บริเวณ {area} (กฎกระทรวง 2564) {vals} ดินประเภท {p['site']} "
              "— ตรวจเสา ฐานราก และการเคลื่อนตัวระหว่างชั้น")
    else:
        eq = "แผ่นดินไหว: ไม่อยู่ในบริเวณตามกฎกระทรวง 2564"
        if where:
            eq += f" ({vals} ใช้เมื่อเปิดตรวจแผ่นดินไหวเอง)"
        elif district:
            eq += f" (อ.{district} ไม่มีค่า Ss, S1 ในตารางที่ 1.4-1)"
    return (f"{wind} · {eq} · ออกแบบเสา คาน ฐานรากให้ผ่านตามค่านี้ · ราคาวัสดุพาณิชย์จังหวัด{province}")


def designed_house(sample=DEFAULT_SAMPLE, style=DEFAULT_STYLE, roof=None, province=None) -> tuple:
    """(data, report) — the house of ``house_data`` with every member sized to pass (wanic_autodesign), as
    «สร้างบ้านทันที» puts it on the plan; ``report`` has "failing" (what still fails) and "lines". With
    ``province`` the house is designed for that province's wind and earthquake (owner 16 Dec)."""
    from core import wanic_autodesign as AU
    d = house_data(sample, style, roof)
    if province:
        d["province"] = province
    try:
        out = AU.design(d)
    except Exception as e:                               # the plan still goes in; the calc tab tells why
        out = {"lines": [], "failing": [], "error": str(e)}
    return d, {"lines": list(out.get("lines") or []), "failing": list(out.get("failing") or []),
               "error": out.get("error"), "res": out.get("res"), "extra": list(out.get("extra") or [])}


# ---------------------------------------------------------------------------
# the model in the look of its picture (owner, 16 Dec «ภาพที่ออกมา ผมต้องการให้เหมือนกับรูปภาพต้นฉบับ ตอนเลือก
# … ทั้งประตู หน้าต่าง และส่วนอื่น ๆ … ให้สวย ๆ เหมือนเรนเดอร์»)
# ---------------------------------------------------------------------------

#: the glass of the render, a little see-through in the model
GLASS = (0.32, 0.42, 0.50)
GLASS_OPACITY = 0.55


def _face_area(f) -> float:
    import numpy as np
    p = np.array([(v.x(), v.y(), v.z()) for v in f.vertices], float)
    if len(p) < 3:
        return 0.0
    q = p[1:] - p[0]
    return 0.5 * float(np.linalg.norm(np.cross(q, np.roll(q, -1, 0)).sum(0)))


def paint_model(groups, s) -> int:
    """Paint the built model of a sample house (``s["house_style"]``) in the colours of its picture (owner,
    17 Dec «ทาสีให้เหมือนกับรูปต้นฉบับ»): every face the picture shows takes the colour the picture gives it
    (wanic_house_render.face_color — the walls and their foot band in the house's paint scheme, the boards,
    the doors, the steps, the rails, the roof tiles); the glass stays glass, the window frames the style's;
    the beams and the outside plaster, hidden behind the walls in the picture, take the wall colour.
    Returns the faces painted (0: not a sample house)."""
    style = (s or {}).get("house_style")
    if style not in STYLES:
        return 0
    from core import wanic_catalog as CAT
    from core import wanic_house_render as R
    pal = R._palette(s, style)
    alu = tuple(CAT.COLORS["alu"])
    n = 0

    def same(c, ref):
        return c is not None and len(c) >= 3 and all(abs(float(a) - float(b)) < 0.006 for a, b in zip(c, ref))

    def walk(g, kind=None, mark=""):
        nonlocal n
        e = (g.ext or {}).get(B.EXT_KEY) if isinstance(getattr(g, "ext", None), dict) else None
        k = (e or {}).get("kind") or kind
        mk = str((e or {}).get("mark") or mark)
        own = (g.material or {}).get("color") if isinstance(getattr(g, "material", None), dict) else None
        if g.mesh is not None and k:
            for f in g.mesh.faces:
                a = f.attrs if f.attrs is not None else {}
                col, glass = a.get("color"), a.get("opacity") is not None
                new = None
                if k in ("window", "door") and glass:
                    new = GLASS
                    a["opacity"] = GLASS_OPACITY
                elif k == "window" or (k == "door" and same(col, alu)):
                    new = pal["frame"]
                elif k == "beam" or (k == "plaster" and "ภายนอก" in mk):
                    new = pal["wall"]
                elif k == "stair_rail":
                    new = pal["dark"]
                elif k in R.KNOWN:
                    new = R.face_color(k, f, own, pal, _face_area(f))
                if new is not None:
                    a["color"] = tuple(new[:3])
                    f.attrs = a
                    n += 1
        for ch in getattr(g, "children", None) or []:
            walk(ch, k, mk)

    for g in groups:
        walk(g)
    return n


def _rkey(r):
    return tuple(round(float(r.get(k) or 0), 3) for k in ("x", "y", "w", "d"))


def porch_doors(data) -> int:
    """เจาะประตูออโต้ (owner 27 Dec «เจาะประตู ออโต้ด้วยคับ»: a porch with its entry steps led up to a blank wall):
    every ground-floor porch / ชาน that no door opens onto gets one — into the living room or the hall if one
    adjoins it, else into the largest other room it shares a wall of ≥ 1.0 m with (not a bathroom), in the
    middle of that wall, in the house style's doors. A door the user put anywhere on the porch's walls is kept
    as it is. Returns how many were put in."""
    from core import wanic_porch as PO
    floors = (data or {}).get("floors") or []
    if not floors:
        return 0
    code = str((data or {}).get("title") or "").split("·")[0].strip()
    try:
        from core import wanic_public_plans as _PP
        if code in _PP.LAYOUTS:
            return 0                                  # a DPT / government design is built as its drawing
    except Exception:                                 # noqa: BLE001
        pass
    f = floors[0]
    rooms = [r for r in f.get("rooms") or [] if float(r.get("w") or 0) > 0 and float(r.get("d") or 0) > 0]
    if not rooms:
        return 0
    s = B.settings_of(data)
    st = STYLES.get(s.get("house_style") or DEFAULT_STYLE) or STYLES[DEFAULT_STYLE]
    try:                                              # only a porch the steps go up to (not a walkway piece)
        stepped = {_rkey(q["room"]) for q in PO.porch_of(data) if q.get("floor", 0) == 0 and q.get("steps")}
    except Exception:                                 # noqa: BLE001
        stepped = set()
    ops = f.setdefault("openings", [])
    ids = {str(o.get("id")) for o in ops}
    n_new = 0
    for p in rooms:
        if not PO.is_porch(p) or _rkey(p) not in stepped:
            continue
        if any(o.get("type") == "door" and _on_edge(o, p) for o in ops):
            continue
        cands = []
        for o in rooms:
            if o is p or PO.is_porch(o) or o.get("name") in _NO_DOOR or o.get("name") in OPEN_SPACES \
                    or _wet(o.get("name")):
                continue
            sh = shared(p, o)
            if sh and sh[3] - sh[2] >= 1.0 - 1e-6:
                rank = 0 if o.get("name") in (LIVING, HALL) else 1
                cands.append((rank, -float(o["w"]) * float(o["d"]), sh, o))
        if not cands:
            continue
        cands.sort(key=lambda t: (t[0], t[1]))
        rank, _a, sh, o = cands[0]
        door = _door(*sh, st["front"] if rank == 0 else st["inner"])
        if door is None:
            continue
        k = 1
        while f"op{k}" in ids:
            k += 1
        door.update(id=f"op{k}", auto=True)
        ids.add(door["id"])
        ops.append(door)
        n_new += 1
    return n_new
