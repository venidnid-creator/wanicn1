# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves on a traced road (owner 1 Jan «จุดที่มีโค้ง ให้โค้งสวยงาม ไม่เป็นเส้นตรง เพราะจะต้องคำนวณระยะเข้าโค้ง ตามหลักทำโค้ง
ถนน ว่าใช้ความเร็วรถได้ไม่เกินกี่กิโลเมตร/ชม. คุณคำนวณแต่ละโค้งมาได้เลย»): every bend of a centre line becomes a simple
circular curve — the largest radius (rounded as a designer writes it) whose tangents fit in the straights either side —
with its elements Δ T L E M and the speed it takes, V = √(127 R (e + f)) with f the side friction of ทถ-2-104 (the same
rule as the road-design tab, core.wanic_road.entry_speed)."""
from __future__ import annotations

import math

MIN_DEFLECTION = 8.0           # degrees: a smaller turn of a traced line is the picture's noise, not a curve
TANGENT_SHARE = 0.48           # a tangent takes at most this share of each straight (two curves never overlap)


def _az(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _dms(x: float) -> str:
    t = round(abs(x) * 3600.0)
    d, r = divmod(int(t), 3600)
    m, s = divmod(r, 60)
    return f"{d}°{m:02d}′{s:02d}″"


def fillet(points, e_pct: float = 0.0, step: float = 2.0, simplify: float = 0.0):
    """``points`` the road's centre line [(x, y)] (m) → (smooth line [(x, y)], curves [dict]). Each curve: {"no",
    "pi", "delta", "dir" (ซ้าย/ขวา), "R", "T", "L", "E", "M", "LC", "pc", "pt", "V" km/h at ``e_pct`` % superelevation,
    "V0" at no superelevation}."""
    from core import wanic_road as RD
    pts = [tuple(map(float, p[:2])) for p in points]
    if simplify and len(pts) > 2:
        # a traced line wobbles pixel by pixel: its real turning points (PI) are kept, the wobble is not a curve
        from core import wanic_site_imagery as SIM
        pts = [tuple(p) for p in SIM._simplify(pts, float(simplify))]
    if len(pts) < 3:
        return pts, []
    # the usable straight either side of a PI: half of each neighbouring segment (the next curve takes the rest)
    out = [pts[0]]
    curves = []
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        turn = (_az(b, c) - _az(a, b) + 540.0) % 360.0 - 180.0
        if abs(turn) < MIN_DEFLECTION:
            out.append(b)
            continue
        half = math.radians(abs(turn)) / 2.0
        t_max = TANGENT_SHARE * min(math.dist(a, b), math.dist(b, c))
        R = RD.nice_radius(t_max / math.tan(half))
        while R > 1.0 and R * math.tan(half) > t_max:
            R -= 1.0
        if R < 3.0:
            out.append(b)                                 # too tight for a curve: an angle point
            continue
        T = R * math.tan(half)
        L = R * math.radians(abs(turn))
        E = R * (1.0 / math.cos(half) - 1.0)
        M = R * (1.0 - math.cos(half))
        LC = 2.0 * R * math.sin(half)
        u1 = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
        u2 = ((c[0] - b[0]) / math.dist(b, c), (c[1] - b[1]) / math.dist(b, c))
        pc = (b[0] - u1[0] * T, b[1] - u1[1] * T)
        pt = (b[0] + u2[0] * T, b[1] + u2[1] * T)
        sgn = -1.0 if turn > 0 else 1.0                   # the centre on the inside of the turn (y up, azimuth from N)
        nx, ny = (-u1[1] * sgn, u1[0] * sgn)
        cen = (pc[0] + nx * R, pc[1] + ny * R)
        a0 = math.atan2(pc[1] - cen[1], pc[0] - cen[0])
        a1 = math.atan2(pt[1] - cen[1], pt[0] - cen[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        n = max(4, int(math.ceil(L / step)))
        out.append(pc)
        out += [(cen[0] + R * math.cos(a0 + da * k / n), cen[1] + R * math.sin(a0 + da * k / n)) for k in range(1, n)]
        out.append(pt)
        curves.append({"no": len(curves) + 1, "pi": b, "delta": abs(turn), "dir": "ขวา" if turn > 0 else "ซ้าย",
                       "R": R, "T": T, "L": L, "E": E, "M": M, "LC": LC, "pc": pc, "pt": pt,
                       "V": RD.entry_speed(R, e_pct), "V0": RD.entry_speed(R, 0.0)})
    out.append(pts[-1])
    # the chainage of every PC and PT along the road (from its first point)
    ch, acc = [0.0], 0.0
    for p, q in zip(out, out[1:]):
        acc += math.dist(p, q)
        ch.append(acc)
    for c in curves:
        for k in ("pc", "pt"):
            j = min(range(len(out)), key=lambda i: math.dist(out[i], c[k]))
            c["sta_" + k] = ch[j]
    return out, curves


def sta(m, nd: int = 2) -> str:
    """A chainage as a station «0+123.45» (``nd`` decimals)."""
    if m is None:
        return "-"
    km, r = divmod(round(float(m), nd), 1000.0)
    return f"{int(km)}+{r:0{4 + nd}.{nd}f}"


def curve_lines(name: str, curves, e_pct: float = 0.0, origin=(0.0, 0.0)) -> list:
    """The table of a road's curves for the panel's output."""
    if not curves:
        return [f"  {name}: ไม่มีโค้ง (แนวตรง หรือหักมุมน้อยกว่า {MIN_DEFLECTION:g}°)"]
    out = [f"  {name}: {len(curves)} โค้ง"]
    for c in curves:
        out.append(f"    โค้งที่ {c['no']} เลี้ยว{c['dir']} · มุมโค้ง Δ {_dms(c['delta'])} · รัศมี R {c['R']:,.0f} ม. · "
                   f"ความยาวโค้ง L {c['L']:,.2f} ม. · เริ่มโค้ง PC {sta(c.get('sta_pc'))} (E {c['pc'][0] + origin[0]:,.2f}, "
                   f"N {c['pc'][1] + origin[1]:,.2f}) → สิ้นสุดโค้ง PT {sta(c.get('sta_pt'))} (E {c['pt'][0] + origin[0]:,.2f}, "
                   f"N {c['pt'][1] + origin[1]:,.2f}) · T {c['T']:,.2f} · "
                   f"E {c['E']:,.2f} · M {c['M']:,.2f} · คอร์ด {c['LC']:,.2f} ม. · "
                   f"PI (E {c['pi'][0] + origin[0]:,.2f}, N {c['pi'][1] + origin[1]:,.2f}) → "
                   f"ความเร็วไม่เกิน {c['V0']:.0f} กม./ชม. (ไม่ยกโค้ง)"
                   + (f" · {c['V']:.0f} กม./ชม. เมื่อยกโค้ง e = {e_pct:g}%" if e_pct else ""))
    return out


SOURCE = ("ความเร็วผ่านโค้ง V = √(127 R (e + f)) — f แรงเสียดทานด้านข้างตามมาตรฐาน ทถ-2-104 (ค่า AASHTO ตามความเร็ว) "
          "ปัดลงทีละ 5 กม./ชม. · ส่วนโค้ง T = R tan(Δ/2) · L = R Δ · E = R (sec(Δ/2) − 1) · M = R (1 − cos(Δ/2))")


DC_K = 18000.0 / math.pi          # 5729.577951: Dc = DC_K / R — the degree of curve on a 100 m arc


def dms_s(x: float, nd: int = 2) -> str:
    """An angle as d°m′s.ss″ (to 0.01″, as the set-out table writes it)."""
    t = abs(x) * 3600.0
    d, r = divmod(t, 3600.0)
    m, s = divmod(r, 60.0)
    s = round(s, nd)
    if s >= 60.0:
        s, m = 0.0, m + 1
    if m >= 60:
        m, d = 0, d + 1
    return f"{int(d)}°{int(m):02d}′{s:0{3 + nd}.{nd}f}″"


def elements(c: dict) -> dict:
    """The curve's elements worked as in the textbook (arc definition): Dc, T, E, M, Lc, LC, Sta PI, PC, PT."""
    R, D = float(c["R"]), float(c["delta"])
    h = math.radians(D) / 2.0
    dc = DC_K / R
    sta_pc = float(c.get("sta_pc") or 0.0)
    T = R * math.tan(h)
    Lc = 100.0 * D / dc
    return {"R": R, "delta": D, "Dc": dc, "T": T, "E": R * (1.0 / math.cos(h) - 1.0), "M": R * (1.0 - math.cos(h)),
            "Lc": Lc, "LC": 2.0 * R * math.sin(h), "sta_pi": sta_pc + T, "sta_pc": sta_pc, "sta_pt": sta_pc + Lc}


def stakeout(c: dict, arc: float = 25.0) -> list:
    """รายการวางโค้ง (deflection-angle method from the PC): [(mark, sta, a, deflection °, chord)] at the PC, every full
    station (a multiple of ``arc``) and the PT — deflection = a·Dc/200, chord = 2R sin(deflection)."""
    el = elements(c)
    R, dc, pc, pt = el["R"], el["Dc"], el["sta_pc"], el["sta_pt"]
    stas = [pc]
    s = (math.floor(pc / arc + 1e-9) + 1) * arc
    while s < pt - 1e-6:
        stas.append(s)
        s += arc
    stas.append(pt)
    out = []
    for i, s in enumerate(stas):
        a = s - pc
        d = a * dc / 200.0
        out.append(("PC" if i == 0 else "PT" if i == len(stas) - 1 else "", s, a, d,
                    2.0 * R * math.sin(math.radians(d))))
    return out


def speed_work(R: float, e_pct: float = 0.0) -> dict:
    """V = √(127 R (e + f)) with f of ทถ-2-104 at that speed: {"f", "v" (before rounding), "V" (down to 5 km/h)}."""
    from core import wanic_road as RD
    e = max(float(e_pct or 0.0), 0.0) / 100.0
    v = 60.0
    for _ in range(40):
        v2 = math.sqrt(127.0 * R * (e + RD._interp(RD.SIDE_FRICTION, v)))
        if abs(v2 - v) < 1e-4:
            break
        v = v2
    return {"f": RD._interp(RD.SIDE_FRICTION, v), "e": e, "v": v, "V": RD.entry_speed(R, e_pct)}


FORMULA_SOURCE = ("ที่มาของสูตร: ส่วนประกอบโค้งวงกลม T E M L LC และ Dc = 5729.578 ÷ R (นิยามแบบส่วนโค้ง 100 ม.) "
                  "กับการวางโค้งด้วยมุมเบนจาก PC (Deflection = a·Dc/200) — ตำราสำรวจเส้นทาง Ghilani & Wolf, "
                  "Elementary Surveying: An Introduction to Geomatics บท Horizontal Curves · ความเร็วผ่านโค้ง "
                  "R = V² ÷ (127 (e + f)) — AASHTO, A Policy on Geometric Design of Highways and Streets "
                  "(Green Book) บทแนวทางราบ · ค่า f ตามมาตรฐาน ทถ-2-104")


#: owner 2 Jan «ในโค้ง ให้อธิบายสูตร วิธีหาโค้งในรายงานด้วย ให้ผู้ใช้เข้าใจได้ง่าย»: what every letter of the curve means
TERMS = (
    ("PI", "จุดตัดของแนวถนนตรง 2 แนว (จุดที่ถนนหักมุม) — หาได้จากแผนที่หรือรังวัดในสนาม"),
    ("Δ (มุมโค้ง)", "มุมที่ถนนเปลี่ยนทิศที่จุด PI = มุมเบี่ยงเบนระหว่างแนวตรงเดิมกับแนวตรงใหม่ "
                    "(เท่ากับมุมที่จุดศูนย์กลางโค้ง O)"),
    ("R (รัศมี)", "รัศมีของวงกลมที่ใช้ทำโค้ง (ม.) — R ยิ่งมาก โค้งยิ่งกว้าง รถผ่านได้เร็วขึ้น"),
    ("PC", "จุดเริ่มโค้ง (Point of Curvature) — ถนนเลิกตรงและเริ่มเลี้ยวที่จุดนี้"),
    ("PT", "จุดสิ้นสุดโค้ง (Point of Tangency) — ถนนกลับเป็นแนวตรงที่จุดนี้"),
    ("T (ระยะสัมผัส)", "ระยะจาก PI ถอยกลับไปถึง PC และจาก PI ไปถึง PT (ยาวเท่ากันทั้ง 2 ข้าง)"),
    ("L, Lc (ยาวโค้ง)", "ความยาวตามส่วนโค้งจาก PC ถึง PT — ใช้นับระยะสถานี (Sta) ตามแนวถนน"),
    ("LC (คอร์ดยาว)", "ระยะเส้นตรงจาก PC ถึง PT (สั้นกว่า L เล็กน้อย) — ใช้ตรวจการวางโค้ง"),
    ("E (ระยะภายนอก)", "ระยะจาก PI ถึงกึ่งกลางโค้ง — บอกว่าโค้งกินเข้ามุมมากแค่ไหน"),
    ("M (ระยะกลางโค้ง)", "ระยะจากกึ่งกลางคอร์ดยาวถึงกึ่งกลางโค้ง — ใช้ตรวจว่าโค้งโป่งถูกต้อง"),
    ("Dc (ดีกรีโค้ง)", "มุมที่ศูนย์กลางซึ่งรองรับส่วนโค้งยาว 100 ม. — ใช้คำนวณมุมวางโค้ง"),
    ("Sta (สถานี)", "ระยะสะสมตามแนวกึ่งกลางถนนจากต้นสาย เขียนเป็น กม.+ม. เช่น 0+125.000 = 125 ม."),
    ("V, e, f", "V ความเร็วผ่านโค้ง (กม./ชม.) · e อัตรายกโค้ง (ไม่ยก = 0) · f แรงเสียดทานด้านข้างระหว่างยางกับผิวถนน"),
)


def explain_steps(c: dict, arc: float = 25.0) -> list:
    """วิธีหาโค้ง step by step in plain words, worked with the numbers of curve ``c``: [(step, what, worked)]."""
    el = elements(c)
    R, D = el["R"], el["delta"]
    sw = speed_work(R)
    h = dms_s(D / 2.0)
    so = stakeout(c, arc)
    nxt = so[1] if len(so) > 2 else so[-1]
    return [
        ("1", "วัดมุมโค้ง Δ ที่จุด PI — มุมที่แนวถนนเปลี่ยนทิศ", f"Δ = {dms_s(D)} (เลี้ยว{c.get('dir', '')})"),
        ("2", "เลือกรัศมี R ให้เหมาะกับความเร็วที่ต้องการและพื้นที่ที่มี (R มาก = โค้งกว้าง ขับได้เร็ว)",
         f"R = {R:,.3f} ม."),
        ("3", "หาระยะสัมผัส T = R × tan(Δ ÷ 2) — วัดจาก PI ถอยไปตามแนวตรงทั้ง 2 ข้าง จะได้ตำแหน่ง PC และ PT",
         f"T = {R:,.3f} × tan({h}) = {el['T']:,.3f} ม."),
        ("4", "หาความยาวโค้ง L = 100 × Δ ÷ Dc (หรือ R × Δ เป็นเรเดียน) โดย Dc = 5729.578 ÷ R",
         f"Dc = {dms_s(el['Dc'])} · L = {el['Lc']:,.3f} ม."),
        ("5", "หาสถานีจุดเริ่มโค้ง: Sta PC = Sta PI − T", f"{sta(el['sta_pi'], 3)} − {el['T']:,.3f} = {sta(el['sta_pc'], 3)}"),
        ("6", "หาสถานีจุดสิ้นสุดโค้ง: Sta PT = Sta PC + L (บวกตามโค้ง ไม่ใช่ Sta PI + T)",
         f"{sta(el['sta_pc'], 3)} + {el['Lc']:,.3f} = {sta(el['sta_pt'], 3)}"),
        ("7", "หาค่าตรวจสอบ: คอร์ดยาว LC = 2R sin(Δ/2) · E = R (1 ÷ cos(Δ/2) − 1) · M = R (1 − cos(Δ/2)) — "
              "วัดในสนามเทียบค่าเหล่านี้เพื่อตรวจว่าวางโค้งถูก",
         f"LC = {el['LC']:,.3f} · E = {el['E']:,.3f} · M = {el['M']:,.3f} ม."),
        ("8", f"วางโค้งในสนาม: ตั้งกล้องที่ PC เล็งไป PI แล้วหมุนกล้องเป็นมุมเบน (Deflection) = a × Dc ÷ 200 "
              f"โดย a = ระยะจาก PC ตามโค้ง วัดระยะคอร์ด = 2R sin(Deflection) ตอกหมุดทุก {arc:g} ม. จนถึง PT "
              "(มุมเบนที่ PT ต้องได้ Δ ÷ 2 พอดี)",
         f"เช่น Sta {sta(nxt[1], 3)}: a = {nxt[2]:,.3f} ม. → มุมเบน {dms_s(nxt[3])} · คอร์ด {nxt[4]:,.3f} ม."),
        ("9", "หาความเร็วที่ผ่านโค้งได้: V = √(127 × R × (e + f)) — ไม่ยกโค้ง e = 0 · f ตามมาตรฐาน ทถ-2-104 "
              "แล้วปัดลงทีละ 5 กม./ชม. ติดป้ายจำกัดความเร็วก่อนถึงโค้ง",
         f"V = √(127 × {R:,.3f} × (0 + {sw['f']:.3f})) = {sw['v']:.1f} → ไม่เกิน {sw['V']:.0f} กม./ชม."),
    ]
