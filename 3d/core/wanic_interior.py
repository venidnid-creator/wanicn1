# WANICNSURVEY 3D — งานตกแต่งภายใน (owner, 5–7 Dec: «ตกแต่งภายในทุกรูปทรงอาคาร … กระเบื้อง ปูพื้น
# ผิวบันได ฝ้าหลุมไฟ LED ห้องน้ำแบ่งโซนเปียก และ BOQ ทุกรายการ»).
#
# What the building already has stays where it is (floor finishes by room, wall tiles of the wet rooms,
# skirting, the shower's wet zone with its glass screen — core.wanic_catalog). This adds what it did not:
#
#   * ฝ้าหลุม (a tray ceiling): in every dry room with a board ceiling, a dropped band of gypsum board
#     round the walls, its inner edge a cove with a warm-white LED strip lighting the raised field — the
#     reference pictures (a lit cove round a flat ceiling);
#   * ผิวบันได: every tread of the stairs faced with hardwood-laminate (a 25 mm board, a rounded nosing)
#     and every riser with a grey porcelain tile — the reference picture (wood treads, tiled risers);
#
# each as its own layer (VIEW_KINDS: coffer, led_cove, stair_finish) and its own BOQ lines, from the
# same geometry, so the bill is what the model shows.
"""Interior finishes the model did not have: the tray ceiling with its LED cove, the stair finishes."""
from __future__ import annotations

from core import wanic_building as B

#: ฝ้าหลุม: the band round the room (m), how far it drops below the ceiling (m), the smallest room side
#: that gets one (a narrow room keeps its flat ceiling)
COFFER_BAND, COFFER_DROP, COFFER_MIN = 0.45, 0.15, 2.40
#: the LED strip: 3000 K, 9.6 W/m, in an aluminium channel with its diffuser
LED_TEXT = "ไฟ LED เส้น 3000K 9.6 W/ม. พร้อมรางอลูมิเนียม ฝาครอบ และ Driver (หลืบฝ้าหลุม)"
COFFER_TEXT = "ฝ้าหลุม (ฝ้าลดระดับ) ยิปซัมบอร์ด 9 มม. โครงคร่าวซีลาย พร้อมหลืบซ่อนไฟ"
TREAD_TEXT = "ผิวบันได: ลูกนอนไม้ลามิเนตหนา 25 มม. พร้อมจมูกบันไดมน"
RISER_TEXT = "ผิวบันได: ลูกตั้งปูกระเบื้องพอร์ซเลนสีเทา 30×60 ซม."
TREAD_T, NOSING = 0.025, 0.02

_GYPSUM = {"color": (0.95, 0.95, 0.93)}
_LED = {"color": (1.00, 0.86, 0.45)}
_WOOD = {"color": (0.78, 0.58, 0.36)}
_GREY = {"color": (0.55, 0.56, 0.57)}


def enabled(s) -> bool:
    return bool(s.get("interior", True))


def coffers(E) -> list:
    """[(room, floor, (x0, y0, x1, y1) inner, z ceiling underside, band)] — the rooms with a tray ceiling."""
    s = E["settings"]
    if not enabled(s) or not s.get("coffer", True):
        return []
    out = []
    for e in B.room_slabs(E):
        rm, k = e["room"], e["floor"]
        if B.ceiling_on(E, rm, k) == "none" or B.is_wet(rm):
            continue
        x0, y0, x1, y1 = B.room_inner(E, rm, k)
        if min(x1 - x0, y1 - y0) < COFFER_MIN:
            continue
        band = min(COFFER_BAND, min(x1 - x0, y1 - y0) / 4.0)
        out.append((rm, k, (x0, y0, x1, y1), B.ceiling_z(E, k) - 0.009, band))
    return out


def coffer_quantities(E) -> tuple:
    """(board area m² — the band's soffit and its inner face, LED length m)"""
    area = led = 0.0
    for _rm, _k, (x0, y0, x1, y1), _z, b in coffers(E):
        outer = (x1 - x0) * (y1 - y0)
        inner = (x1 - x0 - 2 * b) * (y1 - y0 - 2 * b)
        per_in = 2 * ((x1 - x0 - 2 * b) + (y1 - y0 - 2 * b))
        area += outer - inner + per_in * COFFER_DROP
        led += per_in
    return area, led


def stair_steps(E) -> list:
    """[(flight's p0, d, width, z of the first tread's top, R, g, n)] of every stair flight."""
    s = E["settings"]
    if not enabled(s) or not s.get("stair_finish", True):
        return []
    out = []
    for e in E["stairs"]:
        lay = B.stair_layout(e["st"], s)
        z = e["floor"] * E["H"]
        for f in lay["flights"]:
            out.append((f["p0"], f["d"], f["w"], z + f["z0"], lay["R"], lay["g"], f["n"]))
    return out


def stair_quantities(E) -> tuple:
    """(tread area m², riser area m²)"""
    tr = ri = 0.0
    for _p0, _d, w, _z, R, g, n in stair_steps(E):
        tr += n * (g + NOSING) * w
        ri += n * R * w
    return tr, ri


def members(data) -> list:
    """The groups: ฝ้าหลุม, the LED in its cove, the stair finishes."""
    E = B.elements(data)
    s = E["settings"]
    if not enabled(s):
        return []
    out = []
    band = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    led = B._Boxes((0.0, 0.0), (1.0, 0.0), 0.0)
    nled = 0.0
    for rm, k, (x0, y0, x1, y1), z, b in coffers(E):
        zb = z - COFFER_DROP
        # the band: four strips round the room, flush with the walls
        band.box(x0, x1, y0, y0 + b, zb, z, _GYPSUM)
        band.box(x0, x1, y1 - b, y1, zb, z, _GYPSUM)
        band.box(x0, x0 + b, y0 + b, y1 - b, zb, z, _GYPSUM)
        band.box(x1 - b, x1, y0 + b, y1 - b, zb, z, _GYPSUM)
        # the cove: a lip at the inner edge, the strip just behind it facing up at the raised field
        ix0, iy0, ix1, iy1 = x0 + b, y0 + b, x1 - b, y1 - b
        for a0, a1, c0, c1 in ((ix0, ix1, iy0 - 0.035, iy0 - 0.01), (ix0, ix1, iy1 + 0.01, iy1 + 0.035)):
            led.box(a0, a1, c0, c1, zb - 0.03, zb + 0.004, _LED)
        for a0, a1, c0, c1 in ((ix0 - 0.035, ix0 - 0.01, iy0, iy1), (ix1 + 0.01, ix1 + 0.035, iy0, iy1)):
            led.box(a0, a1, c0, c1, zb - 0.03, zb + 0.004, _LED)
        nled += 2 * ((ix1 - ix0) + (iy1 - iy0))
    area, _l = coffer_quantities(E)
    g = band.group(f"ฝ้าหลุม (ฝ้าลดระดับ) · {area:.2f} ตร.ม.", "structure", "coffer", "ฝ้าหลุม", "IfcCovering")
    if g is not None:
        out.append(B._tag(g, "structure", "coffer", "ฝ้าหลุม",
                          [("ชนิด", COFFER_TEXT), ("ระยะ", f"แนวลดระดับกว้าง {COFFER_BAND:.2f} ม. ต่ำกว่าฝ้า "
                                                          f"{COFFER_DROP:.2f} ม."), ("พื้นที่", f"{area:.2f} ตร.ม.")]))
    g = led.group(f"ไฟ LED เส้นในหลืบฝ้าหลุม · {nled:.1f} ม.", "structure", "led_cove", "ไฟ LED หลืบฝ้า",
                  "IfcLightFixture")
    if g is not None:
        out.append(B._tag(g, "structure", "led_cove", "ไฟ LED หลืบฝ้า",
                          [("ชนิด", LED_TEXT), ("ยาว", f"{nled:.1f} ม.")]))
    # the stair finishes: one group per flight
    tr, ri = stair_quantities(E)
    for p0, d, w, z0, R, gg, n in stair_steps(E):
        bx = B._Boxes(p0, d, 0.0)
        for i in range(n):
            zt = z0 + (i + 1) * R
            # the tread board over the concrete, its nosing past the riser below
            bx.box(i * gg - NOSING, (i + 1) * gg, -w / 2, w / 2, zt, zt + TREAD_T, _WOOD)
            # the riser tile, on the face of the step
            bx.box(i * gg - NOSING - 0.012, i * gg - NOSING, -w / 2, w / 2, zt - R + TREAD_T, zt, _GREY)
        gr = bx.group("ผิวบันได (ลูกนอนไม้ · ลูกตั้งกระเบื้อง)", "structure", "stair_finish", "ผิวบันได",
                      "IfcCovering")
        if gr is not None:
            out.append(B._tag(gr, "structure", "stair_finish", "ผิวบันได",
                              [("ลูกนอน", TREAD_TEXT), ("ลูกตั้ง", RISER_TEXT),
                               ("พื้นที่ลูกนอน (ทั้งหมด)", f"{tr:.2f} ตร.ม."),
                               ("พื้นที่ลูกตั้ง (ทั้งหมด)", f"{ri:.2f} ตร.ม.")]))
    return out


def bill(E, bill_, g="finish"):
    """The BOQ lines of what this adds (the same geometry as ``members``)."""
    area, led = coffer_quantities(E)
    bill_.add(g, COFFER_TEXT, area, "ตร.ม.", waste=5.0, mat_key=f"{COFFER_TEXT} (วัสดุครบชุด)",
              lab_code="2.2.3", basis=f"แนวลดระดับรอบห้องกว้าง {COFFER_BAND:.2f} ม. + ผนังหลืบสูง "
                                      f"{COFFER_DROP:.2f} ม. (ห้องแห้งที่มีฝ้า ด้านแคบ ≥ {COFFER_MIN:.2f} ม.)",
              ref="หลักเกณฑ์ 4.2 ข้อ 2.1 · สูตรวัสดุ 5.42 · ว480 2.2.3")
    bill_.add(g, LED_TEXT, led, "ม.", waste=3.0, mat_key=f"{LED_TEXT} (วัสดุ)",
              basis="ยาวรอบขอบในของฝ้าหลุม", ref="ราคาตลาด (ไม่มีในบัญชีกรมบัญชีกลาง)")
    tr, ri = stair_quantities(E)
    # นับเป็นชิ้นด้วย (ตารางถอดแบบของ อ.โสภณ «ลูกตั้ง/ลูกนอนไม้สำเร็จรูป … ชิ้น»): one tread and one riser a step
    steps = stair_steps(E)
    n_pc = sum(n for *_r, n in steps)
    each = "; ".join(f"ช่วงที่ {i + 1}: {n} ขั้น กว้าง {w:.2f} ม. ลูกนอน {g_ + NOSING:.3f} ลูกตั้ง {R:.3f} ม."
                     for i, (_p0, _d, w, _z, R, g_, n) in enumerate(steps))
    bill_.add("stair", TREAD_TEXT, tr, "ตร.ม.", waste=10.0, mat_key=f"{TREAD_TEXT} (วัสดุ)",
              basis=f"ลูกนอนทุกขั้น × กว้างบันได (รวมจมูก 2 ซม.) = {n_pc} ชิ้น · {each}",
              ref="ราคาตลาด · ค่าแรงตามรายการ")
    bill_.add("stair", RISER_TEXT, ri, "ตร.ม.", waste=10.0, mat_key=f"{RISER_TEXT} (วัสดุ)",
              lab_code="2.4.4", basis=f"ลูกตั้งทุกขั้น × กว้างบันได = {n_pc} ชิ้น",
              ref="ว480 2.4.4 (ปูกระเบื้องผนัง)")
