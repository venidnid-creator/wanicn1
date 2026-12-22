"""ทางลาดสำหรับผู้ใช้รถเข็น (อารยสถาปัตย์) ของอาคารสาธารณะ — the ramp from the ground up to the floor of a
building whose settings say ``building_kind: public`` and whose floor stands above the ground.

The figures are the DPT's own, from its barrier-free house set (แบบบ้านอารยสถาปัตย์ 1, กรมโยธาธิการและผังเมือง,
drawn to กฎกระทรวงกำหนดสิ่งอำนวยความสะดวกในอาคารสำหรับผู้พิการหรือทุพพลภาพ และคนชรา พ.ศ. 2548):

* sheet 3 «ข้อแนะนำการออกแบบ»: ทางลาดความชัน 1:12 วัสดุไม่ลื่น · ราวจับ ø 3–4 ซม. สูงจากพื้นทางลาด 80 ซม.
  ห่างผนัง ≥ 5 ซม.
* sheet 12 รูปตัด B/C 1:25: ทางลาดกว้างสุทธิ 0.90 ม. ยกขอบ ค.ส.ล. สูง 10 ซม. กว้าง 15 ซม. สองข้าง
  (รวม 1.30 ม. ชิดผนัง 0.10) · ราวจับสเตนเลส ø 1 1/2" สูง 0.90 และ 0.75 ม. · ราวกันตกสเตนเลส ø 1" สูง 0.60
  0.45 0.25 ม. · ขาตั้งสเตนเลส ø 1 1/2" ระยะเท่ากัน (EQ ≈ 0.90 ม.) · ราวจับยื่นเลยปลายทางลาด 0.30 ม.

The ramp runs along the front face (y = 0) beside the main door, from a level landing in front of the door down
to the ground; when the front is too short it turns back on a landing and runs the other way (as many runs as
it needs). Part «structure», kind «access» in the 3-D; the BOQ takes its concrete, sand fill and stainless rails.
"""
from __future__ import annotations

import math

SLOPE = 12.0                 # 1 : 12
CLEAR = 0.90                 # กว้างสุทธิ
CURB_W, CURB_H = 0.15, 0.10  # ยกขอบ
GAP = 0.10                   # ชิดผนัง
BAND = GAP + CURB_W + CLEAR + CURB_W        # 1.30 ม.
SLAB_T = 0.10
#: the bars of the ramp's slab on the fill (owner 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ»): one mesh both ways,
#: As = 0.636/0.20 = 3.18 ≥ 0.0025bt = 2.50 cm²/m (พื้นวางบนดิน, the course's Lesson 10 — the same rule as the
#: building's ground slabs, wanic_calc._ground_slab)
BARS, BAR_SP = "RB9", 0.20
FILL_KG_M3 = 1800.0          # the compacted fill under it: the calc's back-fill weight (wanic_calc footings)
RAILS = ((0.90, 0.038), (0.75, 0.038), (0.60, 0.025), (0.45, 0.025), (0.25, 0.025))   # (สูง, ø) ม.
POST_D, POST_EQ = 0.038, 0.90
RAIL_OVER = 0.30
MIN_STEP = 0.02              # a level step the wheelchair takes without a ramp
MIN_RUN = 2.0                # shorter than this along the front: the ramp goes straight out instead
TEXT = "ทางลาดผู้ใช้รถเข็น ค.ส.ล. ผิวไม่ลื่น ลาด 1:12 กว้างสุทธิ 0.90 ม. ยกขอบ 0.15 × 0.10 ม. สองข้าง"
RAIL_TEXT = ("ราวจับสเตนเลส ø 1 1/2\" สูง 0.90 และ 0.75 ม. + ราวกันตกสเตนเลส ø 1\" สูง 0.60 0.45 0.25 ม. "
             "ขาตั้งสเตนเลส ø 1 1/2\" @ ≤ 0.90 ม.")
SOURCE = "แบบบ้านอารยสถาปัตย์ 1 กรมโยธาธิการและผังเมือง (แผ่น 3, 12) · กฎกระทรวงสิ่งอำนวยความสะดวกฯ พ.ศ. 2548"


def _public(data) -> bool:
    """A public building that takes the ramp — not one set ``ramp: False`` (owner 17 Dec «เว้นฌาปนสถาน หอระฆัง»)."""
    s = (data or {}).get("settings") or {}
    return s.get("building_kind") == "public" and s.get("ramp", True) is not False


def _front(data):
    """(x0, x1, door_x, door_w) of the ground floor's front face (the rooms touching its lowest y), or None."""
    floors = (data or {}).get("floors") or []
    if not floors:
        return None
    rooms = floors[0].get("rooms") or []
    if not rooms:
        return None
    y0 = min(float(r["y"]) for r in rooms)
    if abs(y0) > 1e-6:
        return None
    face = [r for r in rooms if abs(float(r["y"]) - y0) < 1e-6]
    x0 = min(float(r["x"]) for r in face)
    x1 = max(float(r["x"]) + float(r["w"]) for r in face)
    from core import wanic_house_gallery as HG
    doors = []
    for o in floors[0].get("openings") or []:
        if o.get("type") == "door" and abs(float(o.get("y", -1)) - y0) < 1e-6 and x0 <= float(o.get("x", -1)) <= x1:
            doors.append((-HG._opening_size(o)[0], abs(float(o["x"]) - (x0 + x1) / 2), float(o["x"]),
                          HG._opening_size(o)[0]))
    if doors:
        _w, _c, dx, dw = min(doors)
    else:
        dx, dw = (x0 + x1) / 2, 1.6
    return x0, x1, dx, dw


def plan(data) -> dict | None:
    """The ramp: {"rise", "length" (the sloped length in all), "landing" (x0, x1, y0, y1), "runs" [{"x_lo",
    "x_hi", "y0", "y1", "z_lo", "z_hi", "up" (+1 rising to +x, −1 to −x)}], "turns" [(x0, x1, y0, y1, z)]}
    with z from the ground, or None (not a public building, or its floor at the ground)."""
    if not _public(data):
        return None
    from core import wanic_building as B
    rise = B.floor_lift(B.settings_of(data))
    if rise <= MIN_STEP + 1e-9:
        return None
    fr = _front(data)
    if fr is None:
        return None
    x0, x1, dx, dw = fr
    lw = max(BAND, dw + 0.40)                       # the landing in front of the door
    lx0, lx1 = dx - lw / 2, dx + lw / 2
    L = rise * SLOPE
    # the ramp leaves the landing toward the longer side of the front
    right, left = x1 - lx1, lx0 - x0
    up = -1 if right >= left else +1                # rising toward the landing: −x when it lies to the right
    avail = max(right, left)
    runs, turns = [], []
    if avail < MIN_RUN or (L > avail and avail - BAND < MIN_RUN):
        # a short front (or one with no room for a run and its turning landing): one straight run out
        runs.append({"x_lo": lx0, "x_hi": lx1, "y0": -BAND - L, "y1": -BAND, "z_lo": 0.0, "z_hi": rise,
                     "up": 0, "out": True})
        return {"rise": rise, "length": L, "landing": (lx0, lx1, -BAND, 0.0), "runs": runs, "turns": turns}
    left_L, z_hi, k = L, rise, 0
    x_start = lx1 if up < 0 else lx0                # the high end of the first run, beside the landing
    while left_L > 1e-6:
        seg = min(left_L, avail - (BAND if left_L > avail else 0.0))
        seg = max(seg, 0.5)
        z_lo = max(z_hi - seg / SLOPE, 0.0)
        y0, y1 = -(k + 1) * BAND, -k * BAND
        if (k % 2 == 0) == (up < 0):                # running to +x from x_start
            xa, xb = x_start, x_start + seg
            runs.append({"x_lo": xb, "x_hi": xa, "y0": y0, "y1": y1, "z_lo": z_lo, "z_hi": z_hi, "up": -1})
            x_end = xb
        else:
            xa, xb = x_start - seg, x_start
            runs.append({"x_lo": xa, "x_hi": xb, "y0": y0, "y1": y1, "z_lo": z_lo, "z_hi": z_hi, "up": +1})
            x_end = xa
        left_L -= seg
        z_hi = z_lo
        if left_L > 1e-6:                           # a turning landing, then back the other way
            tx0, tx1 = (x_end, x_end + BAND) if x_end >= x_start else (x_end - BAND, x_end)
            turns.append((tx0, tx1, -(k + 2) * BAND, -k * BAND, z_hi))
            x_start = tx0 if x_end >= x_start else tx1
            k += 1
    return {"rise": rise, "length": L, "landing": (lx0, lx1, -BAND, 0.0), "runs": runs, "turns": turns}


def _run_len(r) -> float:
    return abs(r["x_hi"] - r["x_lo"]) if not r.get("out") else abs(r["y1"] - r["y0"])


def quantities(data) -> dict:
    """{"conc" ม.³ (slab + curbs + landings), "fill" ม.³ (sand under the slab), "rail" ม. (every rail of both
    sides), "posts" ต้น, "area" ตร.ม. (the floor)} — the same pieces the 3-D draws."""
    p = plan(data)
    out = {"conc": 0.0, "fill": 0.0, "rail": 0.0, "posts": 0, "area": 0.0, "bar_m": 0.0}
    if not p:
        return out
    lx0, lx1, ly0, ly1 = p["landing"]
    flats = [(lx1 - lx0, ly1 - ly0, p["rise"])] + [(t[1] - t[0], t[3] - t[2], t[4]) for t in p["turns"]]
    for a, b, z in flats:
        out["conc"] += a * b * SLAB_T
        out["fill"] += a * b * max(z - SLAB_T, 0.0)
        out["area"] += a * b
    for r in p["runs"]:
        Ls = _run_len(r)
        mean = (r["z_lo"] + r["z_hi"]) / 2
        out["conc"] += Ls * BAND * SLAB_T + 2 * Ls * CURB_W * CURB_H
        out["fill"] += Ls * BAND * max(mean - SLAB_T, 0.0)
        out["area"] += Ls * (BAND - GAP)
        slope_L = math.hypot(Ls, r["z_hi"] - r["z_lo"])
        out["rail"] += 2 * len(RAILS) * slope_L + 2 * 2 * RAIL_OVER     # both sides · the two grab rails run on
        out["posts"] += 2 * (math.ceil(Ls / POST_EQ) + 1)
    out["bar_m"] = out["area"] * 2 / BAR_SP          # both ways, a bar every BAR_SP
    for k, v in out.items():
        out[k] = round(v, 3) if isinstance(v, float) else v
    return out


def checks(data, b_) -> list:
    """The ramp's members against their strength (owner 17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»):
    its slab on the fill as a ground slab (≥ 10 cm, the bars ≥ 0.0025bt spaced ≤ 3t, fc′ ≥ 150 — Lesson 10), the live
    load of a walkway by the building's use (ทางเดิน, กฎกระทรวง 2566 ข้อ 11), and the pressure on the soil under the
    highest part (the top landing) shown beside the site's value — a warning over it, as the building's ground slabs
    (17 Dec: DPT-390's 2.40 m of fill gives 5.06 against the default 5.00). The load goes straight down to the
    ground: none of it reaches the building's beams."""
    p = plan(data)
    if not p:
        return []
    from core import wanic_calc as C
    from core import wanic_rc as R
    conc, fc = float(b_["concrete"]), float(b_["fc"])
    ll, why = C.room_live(b_, {"name": "ทางเดิน"})
    llt = C.ll_text(b_, ll, why)
    bar = R.parse_bar(f"{BARS}@{BAR_SP:.2f}")
    As = bar.area / bar.s
    As_min = 0.0025 * 100 * SLAB_T * 100
    s_max = 3 * SLAB_T
    r = max(0.10 / SLAB_T, As_min / As, bar.s / s_max, 150.0 / fc if fc else 9.9)
    L = p["length"]
    # the soil under the top landing (the most fill): shown, as the building's own ground slabs on their fill — they
    # are not checked against the soil either (the soil value is the footings' at their depth); over it: a warning
    h_fill = max(p["rise"] - SLAB_T, 0.0)
    q_d = SLAB_T * conc + h_fill * FILL_KG_M3
    q = (q_d + ll) / 1000.0                                     # t/m²
    qa = float(b_["soil"])
    soil = (f"แรงกดดินใต้ชานพักบน (ถมสูง {h_fill:.2f} ม.) q = {q:,.2f} ตัน/ตร.ม. เทียบค่าดิน {qa:,.2f}"
            + (" — เกินค่าดิน: ตรวจดินเดิมใต้ถม/ความแน่นของดินถมจริง หรือทำทางลาด ค.ส.ล. บนคานและเสา" if q > qa else ""))
    out = []
    m = C.Member("slab", f"ทางลาดผู้ใช้รถเข็น พื้น ค.ส.ล. วางบนดินถม ลาด 1:{SLOPE:g} ยาว {L:.2f} ม.",
                 f"หนา {SLAB_T * 100:.0f} ซม. · As {As:.2f} ซม.²/ม. ({BARS}@{BAR_SP:.2f} สองทาง)",
                 f"≥ 10 ซม. · As,min 0.0025bt = {As_min:.2f} · ระยะ ≤ 3t = {s_max * 100:.0f} ซม. · fc′ ≥ 150", r,
                 "พื้นวางบนทรายถมบดอัดแน่น (Lesson 10 มยผ. 1103-64) — น้ำหนักลงดินโดยตรง ไม่ถ่ายเข้าคานอาคาร · "
                 f"{soil} · ยกขอบ {CURB_W:.2f} × {CURB_H:.2f} ม. สองข้าง",
                 qty=SLAB_T * 100, qty_unit="ซม. (หนา)")
    m.strength = r
    m.soil = (q, qa)
    m.dl = (f"{SLAB_T * conc:,.0f} กก./ตร.ม. (พื้น ค.ส.ล. {SLAB_T:.2f} × {conc:,.0f}) + ยกขอบ "
            f"{CURB_W * CURB_H * conc:,.0f} กก./ม. ข้างละ · ทรายถมใต้ชานพักบน {h_fill:.2f} × {FILL_KG_M3:,.0f} กก./ลบ.ม. "
            "— ลงดินโดยตรง")
    m.ll = f"ทางเดิน {llt}" if not why else llt
    out.append(m)
    return out


def members(data) -> list:
    """The ramp as 3-D groups (part «structure», kind «access»), the ground at −floor_lift like the building's."""
    p = plan(data)
    if not p:
        return []
    from core import wanic_building as B
    gz = -p["rise"]
    conc = {"color": (0.78, 0.77, 0.74), "mat": "คอนกรีต"}
    steel = {"color": (0.82, 0.83, 0.85), "mat": "สเตนเลส"}
    bx = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)       # s = x, d = y
    lx0, lx1, ly0, ly1 = p["landing"]
    bx.box(lx0, lx1, ly0, ly1, 0.0, p["rise"], conc)
    for t in p["turns"]:
        bx.box(t[0], t[1], t[2], t[3], 0.0, t[4], conc)
    rb = B._Boxes((0.0, 0.0), (1.0, 0.0), gz)
    extra = []
    for r in p["runs"]:
        if r.get("out"):                             # straight out: along −y (d), drawn in its own frame
            ob = B._Boxes((r["x_lo"], r["y1"]), (0.0, -1.0), gz)
            Ls, za, zb = r["y1"] - r["y0"], r["z_hi"], r["z_lo"]
            w = r["x_hi"] - r["x_lo"]
            ob.prism([(0.0, 0.0), (Ls, 0.0), (Ls, zb), (0.0, za)], -w, 0.0, conc)
            for d0, d1 in ((-w, -w + CURB_W), (-CURB_W, 0.0)):
                ob.prism([(0.0, za), (Ls, zb), (Ls, zb + CURB_H), (0.0, za + CURB_H)], d0, d1, conc)
            n = max(math.ceil(Ls / POST_EQ), 1)
            for dc in (-w + CURB_W / 2, -CURB_W / 2):
                for h, dia in RAILS:
                    r_ = dia / 2
                    ob.prism([(0.0, za + CURB_H + h - r_), (Ls, zb + CURB_H + h - r_), (Ls, zb + CURB_H + h + r_),
                              (0.0, za + CURB_H + h + r_)], dc - r_, dc + r_, steel)
                for i in range(n + 1):
                    s_, z_ = Ls * i / n, za + (zb - za) * i / n + CURB_H
                    ob.box(s_ - POST_D / 2, s_ + POST_D / 2, dc - POST_D / 2, dc + POST_D / 2, z_, z_ + RAILS[0][0],
                           steel)
            g = ob.group("ทางลาดผู้ใช้รถเข็น", "structure", "access", "ทางลาดผู้ใช้รถเข็น", "IfcRamp")
            if g is not None:
                extra.append(B._tag(g, "structure", "access", "ทางลาดผู้ใช้รถเข็น",
                                    [("ชนิด", TEXT), ("ที่มา", SOURCE)], key="access_out"))
            continue
        s_lo, s_hi = r["x_lo"], r["x_hi"]
        za, zb = r["z_lo"], r["z_hi"]
        d0, d1 = r["y0"], r["y1"]
        # the slab and the fill under it as one solid, then the curbs on its two edges
        bx.prism([(s_lo, 0.0), (s_hi, 0.0), (s_hi, zb), (s_lo, za)], d0, d1 - (GAP if d1 > -1e-6 else 0.0), conc)
        inner = d1 - (GAP if d1 > -1e-6 else 0.0)
        for c0, c1 in ((d0, d0 + CURB_W), (inner - CURB_W, inner)):
            bx.prism([(s_lo, za), (s_hi, zb), (s_hi, zb + CURB_H), (s_lo, za + CURB_H)], c0, c1, conc)
        # rails on the two curbs, posts at equal spacing
        n = max(math.ceil(abs(s_hi - s_lo) / POST_EQ), 1)
        for dc in (d0 + CURB_W / 2, inner - CURB_W / 2):
            for h, dia in RAILS:
                r_ = dia / 2
                z0_, z1_ = za + CURB_H + h, zb + CURB_H + h
                rb.prism([(s_lo, z0_ - r_), (s_hi, z1_ - r_), (s_hi, z1_ + r_), (s_lo, z0_ + r_)], dc - r_, dc + r_,
                         steel)
            for i in range(n + 1):
                s_ = s_lo + (s_hi - s_lo) * i / n
                z_ = za + (zb - za) * i / n + CURB_H
                rb.box(s_ - POST_D / 2, s_ + POST_D / 2, dc - POST_D / 2, dc + POST_D / 2, z_, z_ + RAILS[0][0], steel)
    out = []
    g = bx.group(f"ทางลาดผู้ใช้รถเข็น ยาว {p['length']:.2f} ม. สูง {p['rise']:.2f} ม.", "structure", "access",
                 "ทางลาดผู้ใช้รถเข็น", "IfcRamp")
    if g is not None:
        B._tag(g, "structure", "access", "ทางลาดผู้ใช้รถเข็น",
               [("ชนิด", TEXT), ("ความสูง", f"{p['rise']:.2f} ม. ยาว {p['length']:.2f} ม. (ลาด 1:{SLOPE:g})"),
                ("ที่มา", SOURCE)], key="access_ramp")
        out.append(g)
    g = rb.group("ราวจับทางลาดผู้ใช้รถเข็น สเตนเลส", "structure", "access", "ราวจับทางลาด", "IfcRailing")
    if g is not None:
        B._tag(g, "structure", "access", "ราวจับทางลาด", [("ชนิด", RAIL_TEXT), ("ที่มา", SOURCE)],
               key="access_rail")
        out.append(g)
    return out + [g_ for g_ in extra if g_ is not None]
