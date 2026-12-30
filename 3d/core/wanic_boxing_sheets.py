# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบบค่ายมวย (owner 29 Dec): the plan (grid, columns, rooms, rings, the bags on their rails, the dimensions, the
notes), the cross-section of the frame (the portal with its haunches, or the arched truss of wanic_dome_sheets) and
the details (footing, base plate, member table, notes)."""
from __future__ import annotations

import math

from core import wanic_boxing as BX
from core import wanic_dome as DM
from core import wanic_dome_sheets as DS
from core import wanic_drawings as D


def b_plan(sh, data):
    p = BX.params_of(data)
    lay = BX.layout(p)
    W, Lb = lay["W"], lay["L"]
    if p["frame"] == "portal":
        d = BX.design(data)
        xs, a = BX.frame_xs(d), d["footing"]["a"]
        sec = d["sec"].label
    else:
        dd = DM.design(DM.camp_view(data))
        xs, a = dd["L"]["xs"], dd["footing"]["a"]
        sec = dd["column"]["sec"].label
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((Lb + 8, W + 10), (x1 - x0 - 30, y1 - y0 - 80), (100, 150, 200, 250, 300, 400))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 20 + (x1 - x0 - 30 - Lb * k) / 2
    oy = y0 + 60 + (y1 - y0 - 80 - W * k) / 2
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    sh.poly([v(0, 0), v(Lb, 0), v(Lb, W), v(0, W)], "hatch", 0.18, True, True)
    for r in lay["rooms"]:
        sh.poly([v(r["x"], r["y"]), v(r["x"] + r["w"], r["y"]), v(r["x"] + r["w"], r["y"] + r["d"]),
                 v(r["x"], r["y"] + r["d"])], "wall", 0.35, True)
        c = v(r["x"] + r["w"] / 2, r["y"] + r["d"] / 2)
        D.fit(sh, (c[0], c[1]), r["name"], 2.2, int(r["w"] * k / 2.2), "center")
    for rx, ry, s in lay["rings"]:
        sh.poly([v(rx, ry), v(rx + s, ry), v(rx + s, ry + s), v(rx, ry + s)], "wall", 0.5, True)
        sh.poly([v(rx + 0.3, ry + 0.3), v(rx + s - 0.3, ry + 0.3), v(rx + s - 0.3, ry + s - 0.3),
                 v(rx + 0.3, ry + s - 0.3)], "wall", 0.18, True)
        c = v(rx + s / 2, ry + s / 2)
        sh.text((c[0], c[1]), f"เวทีมวย {s:.2f}×{s:.2f} ม.", 2.4, "center")
    for bx_, by_ in lay["bags"]:
        sh.circle(v(bx_, by_), 0.18 * k, "wall", 0.25)
    for xa, xb, y in lay["rails"]:
        sh.line(v(xa, y), v(xb, y), "struct", 0.35)
    for i, x in enumerate(xs):
        sh.line(v(x, -2.2), v(x, W + 2.2), "grid", 0.13, True)
        sh.circle(v(x, W + 3.0), 3.0, "grid", 0.25)
        sh.text((v(x, W + 3.0)[0], v(x, W + 3.0)[1] - 1.1), str(i + 1), 3.0, "center", "grid", True)
        for y in (0.0, W):
            p0, p1 = v(x - a / 2, y - a / 2), v(x + a / 2, y + a / 2)
            sh.rect(p0[0], p0[1], p1[0], p1[1], "hidden", 0.18, True)
            q0, q1 = v(x - 0.125, y - 0.125), v(x + 0.125, y + 0.125)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.15)
    for y, nm in ((0.0, "A"), (W, "B")):
        sh.line(v(-2.2, y), v(Lb + 2.2, y), "grid", 0.13, True)
        sh.circle(v(-3.2, y), 3.0, "grid", 0.25)
        sh.text((v(-3.2, y)[0], v(-3.2, y)[1] - 1.1), nm, 3.0, "center", "grid", True)
    D.dim_chain(sh, v, list(xs), -1.6, "x")
    D.dim_chain(sh, v, [0.0, Lb], -2.6, "x")
    D.dim_chain(sh, v, [0.0, W], Lb + 1.8, "y")
    side = (W - BX.ENTRY) / 2
    D.dim_chain(sh, v, [0.0, side, W - side, W], Lb + 0.8, "y")
    sh.text(v(-1.0, W / 2), "← ทางเข้าหลัก", 2.4, "right")
    sh.text(v(Lb + 3.0, W * 0.62), "ทางออกหลัง →", 2.4, "left")
    notes = [f"ค่ายมวย{lay['size']['name']} {W:.2f} × {Lb:.2f} ม. พื้นที่ {W * Lb:,.2f} ตร.ม. · {BX.FRAMES[p['frame']]}",
             f"เสา {sec} มม. · ฐานราก F1 ขนาด {a:.2f}×{a:.2f} ม. ทุกต้น",
             f"เวทีมวย {len(lay['rings'])} เวที {BX.RING:.2f}×{BX.RING:.2f} ม. สูง {BX.RING_H:.2f} ม. · กระสอบทราย "
             f"{len(lay['bags'])} ลูก บนราวเหล็กท่อแยกจากโครงหลังคา",
             f"ผนังห้องคอนกรีตบล็อก สูง {BX.ROOM_WALL_H:.2f} ม. (ไม่มีฝ้า อยู่ใต้หลังคาใหญ่) · ทางเข้า {BX.ENTRY:.2f} ม."]
    ny = oy - 40
    for i, t_ in enumerate(notes):
        D.fit(sh, (x0 + 10, ny - i * 4.6), f"{i + 1}. {t_}", 2.4, 150)
    D.north(sh, (x1 - 14, y1 - 16), 6)
    D.caption(sh, (ox + Lb * k / 2, oy - 24), "แปลนพื้นค่ายมวย", f"1:{sc}")


def b_section(sh, data):
    """รูปตัดโครงข้อแข็ง: the portal frame with its haunches, the levels and the members."""
    d = BX.design(data)
    W, H, rise, sec, ft = d["W"], d["H"], d["rise"], d["sec"], d["footing"]
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((W + 10, H + rise + ft["Df"] + 6), (x1 - x0 - 60, y1 - y0 - 50), (50, 75, 100, 150, 200))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 30 + (x1 - x0 - 60 - W * k) / 2
    oy = y0 + 30 + ft["Df"] * k
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    dz = sec.d / 100
    sh.line(v(-3.0, 0.0), v(W + 3.0, 0.0), "cut", 0.5)

    def zt(y):
        return H + rise * (1 - abs(y - W / 2) / (W / 2))
    for y0_, y1_ in ((0.0, W / 2), (W / 2, W)):
        sh.poly([v(y0_, zt(y0_)), v(y1_, zt(y1_)), v(y1_, zt(y1_) - dz), v(y0_, zt(y0_) - dz)], "struct", 0.35, True)
    hl = W / 10
    for ya, yb in ((0.0, hl), (W, W - hl)):
        sh.fill([v(ya, zt(ya) - dz), v(yb, zt(yb) - dz), v(ya, zt(ya) - 2 * dz)], "hatch", 0.35)
    sh.fill([v(W / 2 - hl / 2, zt(W / 2 - hl / 2) - dz), v(W / 2 + hl / 2, zt(W / 2 + hl / 2) - dz),
             v(W / 2, zt(W / 2) - 1.6 * dz)], "hatch", 0.35)
    a, tf_, Df = ft["a"], ft["t"], ft["Df"]
    for s in (0.0, W):
        hd = sec.d / 200
        sh.rect(v(s - hd, 0.05)[0], v(s - hd, 0.05)[1], v(s + hd, H)[0], v(s + hd, H)[1], "column", 0.35)
        sh.rect(v(s - a / 2, -Df)[0], v(s - a / 2, -Df)[1], v(s + a / 2, -Df + tf_)[0], v(s + a / 2, -Df + tf_)[1],
                "cut", 0.35)
        sh.rect(v(s - 0.20, -Df + tf_)[0], v(s - 0.20, -Df + tf_)[1], v(s + 0.20, 0.05)[0], v(s + 0.20, 0.05)[1],
                "cut", 0.35)
    n_half = d["purlin"]["n"] // 2
    for i in range(n_half):
        for side in (0, 1):
            f = i / max(n_half - 1, 1)
            y = (W / 2) * f if side == 0 else W - (W / 2) * f
            q = v(y, zt(y))
            sh.rect(q[0] - 0.6, q[1], q[0] + 0.6, q[1] + 1.2, "struct", 0.18)
    for z, txt in ((0.0, "±0.00 ระดับพื้น"), (H, f"+{H:.2f} ระดับหัวเสา (ยอดจั่วต่ำ)"),
                   (H + rise, f"+{H + rise:.2f} ระดับสันจั่ว"), (-Df, f"−{Df:.2f} ระดับก้นฐานราก")):
        p_ = v(W + 1.2, z)
        sh.line((p_[0] - 2, p_[1]), (p_[0] + 3, p_[1]), "dim", 0.18)
        sh.text((p_[0] + 4, p_[1] - 0.8), txt, 2.2)
    D.dim_chain(sh, v, [0.0, W], -Df - 1.2, "x")
    D.dim_chain(sh, v, [0.0, H, H + rise], -2.2, "y")
    DS._lab(sh, v(W * 0.30, zt(W * 0.30)), (v(W * 0.30, 0)[0] - 10, v(0, H + rise)[1] + 14),
            f"จันทัน {sec.label} มม. เสริม Haunch หัวเสาและสันจั่ว · แป {d['purlin']['label']} @ "
            f"{d['purlin']['spacing']:.2f} ม.")
    DS._lab(sh, v(W, H * 0.4), (v(W + 1.2, 0)[0] + 5, v(0, H * 0.4)[1]), f"เสา {sec.label} มม.")
    p_ = v(0.0, 0.05)
    sh.text((p_[0] - 3, p_[1] + 2), "ฐานหมุน (Pin)", 2.0, "right")
    sh.text(v(W / 2, -0.8), f"ช่วงพาด {W:.2f} ม. · ความลาดหลังคา 1:10 ({math.degrees(math.atan(BX.SLOPE)):.2f}°)",
            2.4, "center")
    D.caption(sh, (ox + W * k / 2, y0 + 12), "รูปตัดโครงข้อแข็งเหล็ก (ทุกแนวเฟรม)", f"1:{sc}")


def b_details(sh, data):
    """Footing, base plate, the member table and the notes of the portal camp."""
    d = BX.design(data)
    ft, pl, sec = d["footing"], d["plate"], d["sec"]
    dd = {"footing": ft, "plate": pl, "L": {"xs": BX.frame_xs(d)}, "column": {"sec": sec}}
    x0, y0, x1, y1 = D.drawing_area()
    k = 1000.0 / 25
    a, t_, Df = ft["a"], ft["t"], ft["Df"]
    fx, fy = x0 + 20, y1 - 30 - Df * k
    P = lambda s, z: (fx + (s + a / 2) * k, fy + (z + Df) * k)       # noqa: E731
    sh.rect(*P(-a / 2, -Df), *P(a / 2, t_ - Df), "cut", 0.5)
    st_ = d["con"]["stub"]
    sa = st_["a"]
    sh.rect(*P(-sa / 2, t_ - Df), *P(sa / 2, 0.05), "cut", 0.5)
    sh.line(P(-a / 2 - 0.4, 0.0), P(a / 2 + 0.4, 0.0), "cut", 0.35)
    for i in range(ft["n"]):
        s = -a / 2 + 0.075 + (a - 0.15) * i / max(ft["n"] - 1, 1)
        sh.circle(P(s, -Df + 0.083), 0.25, "rebar", 0.25)
    DS._lab(sh, P(0.0, -Df + 0.08), (P(a / 2, 0)[0] + 6, P(0, -Df + 0.1)[1]), f"{ft['bars']} @ {ft['spacing']:.2f} ม. สองทาง")
    DS._lab(sh, P(sa / 2 - 0.05, -Df / 2), (P(a / 2, 0)[0] + 6, P(0, -Df / 2)[1]),
            f"ตอม่อ {sa:.2f}×{sa:.2f} ม. {st_['bars']} ปลอก {st_['ties']} · สูง {Df - t_:.2f} ม.")
    D.caption(sh, (P(0, 0)[0], fy - 16), f"รูปตัดฐานราก F1 ขนาด {a:.2f}×{a:.2f}×{t_:.2f} ม.", "1:25")
    tx, ty = x0 + 190, y1 - 10
    b = d["best"]
    rows = [("ชิ้นส่วน", "หน้าตัด", "จำนวน", "ใช้กำลังสูงสุด"),
            ("เสา", sec.label, f"{2 * (d['bays'] + 1)} ต้น", f"{b['rc'] * 100:,.0f} %"),
            ("จันทัน", sec.label, f"{d['bays'] + 1} โครง", f"{b['rr'] * 100:,.0f} %"),
            ("แป", d["purlin"]["label"], f"{d['purlin']['n']} แนว", ""),
            ("ค้ำยันทแยง", f"Ø{d['rod']} มม.", "ช่วงหัว-ท้าย", ""),
            ("แผ่นฐานเสา", f"{pl['N']:g}×{pl['B']:g}×{pl['t']:g} มม.", f"สลัก {pl['bolts'][:8]}", ""),
            ("ตอม่อ", f"{d['con']['stub']['a']:.2f}×{d['con']['stub']['a']:.2f} ม. {d['con']['stub']['bars']}",
             f"{2 * (d['bays'] + 1)} ต้น", f"{d['con']['stub']['ratio'] * 100:,.0f} %")]
    cw = (32, 46, 26, 26)
    for r_i, row in enumerate(rows):
        x = tx
        for wcol, cell in zip(cw, row):
            sh.rect(x, ty - (r_i + 1) * 6, x + wcol, ty - r_i * 6, "frame", 0.18)
            sh.text((x + 1.2, ty - (r_i + 1) * 6 + 1.8), cell, 2.2, "left", "text", r_i == 0)
            x += wcol
    notes = ["หมายเหตุ",
             f"1. น้ำหนักบรรทุก: หลังคา {d['live']:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · น้ำหนักคงที่ {d['dead']:.1f} "
             "กก./ตร.ม. (เหล็กรีดลอน แป โคมไฟ พัดลม)",
             f"2. แรงลม {d['wind']:g} กก./ตร.ม. (กฎกระทรวง 2566) · ผนังด้านลม 0.8 ด้านท้ายลม 0.5 · หลังคาแรงยก 0.9 "
             "(ASCE 7-16 รูป 27.3-1)",
             "3. กรณีน้ำหนัก ASD: D + L · 0.75(D + L + W) · 0.6D + W · เสาฐานหมุน Kx = 2.0 · Cb 1.75",
             f"4. การเซหัวเสา ≤ H/{BX.DRIFT:g} · จันทันแอ่น ≤ L/{BX.DEFL:g}",
             f"5. ฐานรากรับแรงถีบออก H = {d['Hthrust']:,.0f} กก. ต่อฐาน ด้วยแรงเสียดทาน μ = {BX.MU:g} (FS 1.5)",
             "6. ค้ำปีกล่างจันทัน (Fly brace) ทุก 2 แป · เหล็กรูปพรรณ SS400 · เชื่อม E70 · สลักเกลียวรอยต่อ A325 · "
             "สลักยึดฐานเสา A307 (เหล็ก A36)",
             f"7. ราวแขวนกระสอบทรายแยกจากโครงหลังคา ออกแบบรับกระสอบ {BX.BAG_KG:g} กก. × {BX.BAG_IMPACT:g} (แรงเหวี่ยง)",
             "8. ดินรับน้ำหนักตามที่ระบุในรายการคำนวณ ต้องทดสอบดินจริงก่อนก่อสร้าง",
             f"9. {DM.PAINT_TEXT}"]
    yy = ty - len(rows) * 6 - 8
    for i, t in enumerate(notes):
        for j, part in enumerate(DS._wrap(t, 78)):
            D.fit(sh, (tx + (3 if j else 0), yy), part, 2.3 if i else 2.8, 82, "left", "text", i == 0)
            yy -= 4.4
        yy -= 0.8
    del dd


def _frame_view(data):
    d = BX.design(data)
    return d, BX.frame_xs(d)


def b_roof_plan(sh, data):
    """ผังหลังคา แป และค้ำยัน (review 30 Dec): the frames, the purlins, the ridge, the X-bracing of the end bays."""
    d, xs = _frame_view(data)
    W, Lb = d["W"], d["L"]
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((Lb + 8, W + 10), (x1 - x0 - 30, y1 - y0 - 80), (100, 150, 200, 250, 300, 400))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 20 + (x1 - x0 - 30 - Lb * k) / 2
    oy = y0 + 60 + (y1 - y0 - 80 - W * k) / 2
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    sh.poly([v(-0.3, -0.3), v(Lb + 0.3, -0.3), v(Lb + 0.3, W + 0.3), v(-0.3, W + 0.3)], "wall", 0.25, True)
    for i, x in enumerate(xs):
        sh.line(v(x, 0.0), v(x, W), "struct", 0.5)
        sh.circle(v(x, W + 3.0), 3.0, "grid", 0.25)
        sh.text((v(x, W + 3.0)[0], v(x, W + 3.0)[1] - 1.1), str(i + 1), 3.0, "center", "grid", True)
    n_half = d["purlin"]["n"] // 2
    for i in range(n_half):
        f = i / max(n_half - 1, 1)
        for y in ((W / 2) * f, W - (W / 2) * f):
            sh.line(v(0.0, y), v(Lb, y), "hidden", 0.18, True)
    sh.line(v(-0.3, W / 2), v(Lb + 0.3, W / 2), "struct", 0.35)
    for xa, xb in ((xs[0], xs[1]), (xs[-2], xs[-1])):
        for ya, yb in ((0.0, W / 2), (W / 2, W)):
            sh.line(v(xa, ya), v(xb, yb), "rebar", 0.30)
            sh.line(v(xa, yb), v(xb, ya), "rebar", 0.30)
    D.dim_chain(sh, v, list(xs), -1.6, "x")
    D.dim_chain(sh, v, [0.0, W / 2, W], Lb + 1.8, "y")
    notes = [f"จันทัน {d['sec'].label} ทุกแนวเฟรม @ {d['bay']:.2f} ม. · แป {d['purlin']['label']} @ "
             f"{d['purlin']['spacing']:.2f} ม. ({d['purlin']['n']} แนว) · ครอบสันตลอดแนวสันจั่ว",
             f"ค้ำยันทแยงหลังคา เหล็กเส้นกลม Ø{d['rod']} มม. พร้อมเกลียวเร่ง ช่วงหัว-ท้าย (เส้นสีแดง)",
             f"หลังคาเหล็กรีดลอน 0.47 มม. ลาด 1:10 · ยื่นพ้นแนวเสา 0.30 ม. ทุกด้าน"]
    for i, t_ in enumerate(notes):
        D.fit(sh, (x0 + 10, oy - 40 - i * 4.6), f"{i + 1}. {t_}", 2.4, 150)
    D.caption(sh, (ox + Lb * k / 2, oy - 24), "ผังหลังคา แป และค้ำยัน", f"1:{sc}")


def b_elevations(sh, data):
    """รูปด้าน (review 30 Dec): the long side (the columns, the eave, the wall bracing of the end bays) and the end
    (the gable, the way in)."""
    d, xs = _frame_view(data)
    W, Lb, H, rise = d["W"], d["L"], d["H"], d["rise"]
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((Lb + W + 14, H + rise + 6), (x1 - x0 - 30, (y1 - y0) - 40), (100, 150, 200, 250, 300, 400))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    oxa, oya = x0 + 15, y0 + 40
    v = D.View(sh, sc, (0.0, 0.0), (oxa, oya))
    sh.line(v(-1.0, 0.0), v(Lb + 1.0, 0.0), "cut", 0.5)
    for x in xs:
        sh.line(v(x, 0.0), v(x, H), "column", 0.4)
    sh.line(v(-0.3, H), v(Lb + 0.3, H), "struct", 0.4)
    sh.line(v(-0.3, H + rise), v(Lb + 0.3, H + rise), "struct", 0.25)
    for xa, xb in ((xs[0], xs[1]), (xs[-2], xs[-1])):
        sh.line(v(xa, 0.2), v(xb, H), "rebar", 0.3)
        sh.line(v(xa, H), v(xb, 0.2), "rebar", 0.3)
    D.dim_chain(sh, v, list(xs), -1.2, "x")
    D.dim_chain(sh, v, [0.0, H, H + rise], -1.6, "y")
    D.caption(sh, (oxa + Lb * k / 2, y0 + 14), "รูปด้านข้าง (ด้านยาว)", f"1:{sc}")
    oxb = oxa + (Lb + 8) * k
    vb = D.View(sh, sc, (0.0, 0.0), (oxb, oya))
    sh.line(vb(-1.0, 0.0), vb(W + 1.0, 0.0), "cut", 0.5)
    sh.poly([vb(0.0, 0.0), vb(0.0, H), vb(W / 2, H + rise), vb(W, H), vb(W, 0.0)], "column", 0.4, False)
    side = (W - BX.ENTRY) / 2
    sh.rect(*vb(side, 0.0), *vb(W - side, 3.0), "wall", 0.25)
    sh.text(vb(W / 2, 1.4), f"ทางเข้า {BX.ENTRY:.2f} ม.", 2.2, "center")
    D.dim_chain(sh, vb, [0.0, side, W - side, W], -1.2, "x")
    D.caption(sh, (oxb + W * k / 2, y0 + 14), "รูปด้านหน้า (ด้านจั่ว)", f"1:{sc}")
    D.fit(sh, (x0 + 10, y1 - 12), f"ค้ำยันผนังทแยง Ø{d['rod']} มม. ช่วงหัว-ท้ายทั้งสองด้าน (เส้นสีแดง) · ระดับหัวเสา "
          f"+{H:.2f} ม. · สันจั่ว +{H + rise:.2f} ม.", 2.4, 200)


def b_connections(sh, data):
    """แบบขยายรอยต่อ (review 30 Dec): the knee with its haunch, the ridge, the base plate on the pedestal — with the
    sizes the calc book checks (wanic_boxing.connections)."""
    d, _xs = _frame_view(data)
    sec, pl, con = d["sec"], d["plate"], d["con"]
    st = con["stub"]
    x0, y0, x1, y1 = D.drawing_area()
    k = 1000.0 / 30
    dz = sec.d / 100
    hl = d["W"] / 10
    # the knee
    kx, ky = x0 + 30, y1 - 40
    P = lambda u, z: (kx + u * k, ky - (1.2 - z) * k)                       # noqa: E731 - local scale
    sh.rect(*P(-dz / 2, -1.0), *P(dz / 2, 1.2), "column", 0.4)
    sh.poly([P(dz / 2, 1.2), P(dz / 2 + 1.6, 1.2 + 0.16), P(dz / 2 + 1.6, 1.2 + 0.16 - dz), P(dz / 2, 1.2 - dz)],
            "struct", 0.4, True)
    sh.fill([P(dz / 2, 1.2 - dz), P(dz / 2 + min(hl, 1.6), 1.2 - dz + 0.1), P(dz / 2, 1.2 - 2 * dz)], "hatch", 0.35)
    D.fit(sh, (kx - 10, ky - 2.2 * k - 6), f"Haunch ยาว {hl:.2f} ม. ลึก 2 × {sec.d * 10:.0f} มม. ตัดจาก {sec.label}", 2.2, 70)
    D.fit(sh, (kx - 10, ky - 2.2 * k - 10.5), f"เชื่อมพอก E70 ขนาด {con['weld']:.0f} มม. รอบปีกและเอว · แผ่นเสริมเอว (Stiffener) "
          "หนาเท่าปีก", 2.2, 70)
    D.caption(sh, (kx + 0.8 * k, ky + 14), "รอยต่อหัวเสา (Knee)", "1:30")
    # the ridge
    rx = x0 + 175
    Q = lambda u, z: (rx + u * k, ky - (1.2 - z) * k)                       # noqa: E731
    for sgn in (-1, 1):
        sh.poly([Q(0.0, 1.2), Q(sgn * 1.4, 1.2 - 0.14), Q(sgn * 1.4, 1.2 - 0.14 - dz), Q(0.0, 1.2 - dz)], "struct", 0.4,
                True)
    sh.fill([Q(-hl / 2, 1.2 - dz - 0.05), Q(hl / 2, 1.2 - dz - 0.05), Q(0.0, 1.2 - 1.6 * dz)], "hatch", 0.35)
    sh.line(Q(0.0, 1.25), Q(0.0, 1.2 - 1.6 * dz), "struct", 0.5)
    D.fit(sh, (rx - 45, ky - 1.2 * k - 6), f"รอยต่อสันจั่ว: แผ่นต่อปลาย (End plate) + สลักเกลียว A325 · เสริม Haunch ยาว "
          f"{hl:.2f} ม.", 2.2, 70)
    D.caption(sh, (rx, ky + 14), "รอยต่อสันจั่ว (Ridge)", "1:30")
    # the base plate on the pedestal
    bx_, by_ = x0 + 40, y0 + 70
    k2 = 1000.0 / 15
    R = lambda u, z: (bx_ + u * k2, by_ + z * k2)                           # noqa: E731
    a = st["a"]
    sh.rect(*R(-a / 2, -0.6), *R(a / 2, 0.0), "cut", 0.4)
    N, Bp, t = pl["N"] / 100, pl["B"] / 100, pl["t"] / 1000
    sh.rect(*R(-N / 2, 0.0), *R(N / 2, t * 4), "struct", 0.5)
    sh.rect(*R(-dz / 2, t * 4), *R(dz / 2, 0.5), "column", 0.4)
    for u in (-N / 2 + 0.05, N / 2 - 0.05):
        sh.line(R(u, 0.08), R(u, -0.40), "rebar", 0.35)
        sh.line(R(u, -0.40), R(u + (0.08 if u < 0 else -0.08), -0.40), "rebar", 0.35)
    D.fit(sh, (bx_ + 0.45 * k2, by_ + 0.2 * k2), f"แผ่นฐานเสา {pl['N']:g}×{pl['B']:g} ซม. หนา {pl['t']:g} มม. · "
          f"สลักยึด {pl['bolts']} ปลายงอ 90° (A307)", 2.2, 90)
    D.fit(sh, (bx_ + 0.45 * k2, by_ - 0.2 * k2), f"ตอม่อ {a:.2f}×{a:.2f} ม. {st['bars']} ปลอก {st['ties']} · "
          "ปรับระดับด้วยปูนนอนชริ้งค์ (Non-shrink grout) หนา 25 มม.", 2.2, 90)
    D.caption(sh, (bx_, y0 + 16), "แผ่นฐานเสาบนตอม่อ", "1:15")
    rows = [f"{r_[0]} — ใช้ {r_[3] * 100:,.0f} %" for r_ in con["rows"]]
    yy = y0 + 110
    D.fit(sh, (x0 + 150, yy + 6), "ผลตรวจรอยต่อตามรายการคำนวณ", 2.6, 120, "left", "text", True)
    for i, t_ in enumerate(rows):
        D.fit(sh, (x0 + 150, yy - i * 4.6), f"{i + 1}. {t_}", 2.2, 120)


def b_sanitary(sh, data):
    """แบบสุขาภิบาลห้องน้ำ/ล็อกเกอร์ (review 30 Dec): the fixtures, the floor drains, the soil / waste / water runs,
    the manhole and the septic tank — the same pieces the model shows and the BOQ counts."""
    from core import wanic_catalog as CAT
    p = BX.params_of(data)
    tl = BX.toilet_layout(p)
    if tl is None:
        return
    r = tl["room"]
    x0, y0, x1, y1 = D.drawing_area()
    ext = (r["w"] + BX.TANK_OUT + 3, r["d"] + 4)
    sc = D.fit_scale(ext, (x1 - x0 - 40, y1 - y0 - 70), (25, 50, 75, 100))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 20 + (BX.TANK_OUT + 1.5) * k
    oy = y0 + 50
    v = D.View(sh, sc, (r["x"], min(r["y"], tl["outer"] - 2.0 if tl["inw"] < 0 else r["y"])), (ox, oy))
    sh.poly([v(r["x"], r["y"]), v(r["x"] + r["w"], r["y"]), v(r["x"] + r["w"], r["y"] + r["d"]),
             v(r["x"], r["y"] + r["d"])], "wall", 0.5, True)
    for t, x, y in tl["fx"]:
        k_ = "WC1" if t == "WCA" else t
        fw, fd_ = CAT.SANITARY[k_][3], CAT.SANITARY[k_][4]
        ya, yb = sorted((y - tl["inw"] * fd_ / 2, y + tl["inw"] * fd_ / 2))
        sh.rect(*v(x - fw / 2, ya), *v(x + fw / 2, yb), "wall", 0.3)
        sh.text(v(x, max(ya, yb) + 0.25 if tl["inw"] > 0 else min(ya, yb) - 0.45), t, 1.8, "center")
    for x, y in tl["fd"]:
        sh.circle(v(x, y), 0.6, "struct", 0.25)
    for pts, lay_, w_ in ((tl["soil"], "rebar", 0.45), (tl["grey"], "struct", 0.35), (tl["supply"], "grid", 0.30),
                          (tl["supply_b"], "grid", 0.30)):
        for a, b in zip(pts, pts[1:]):
            sh.line(v(*a), v(*b), lay_, w_)
    sh.rect(*v(tl["mh"][0] - 0.3, tl["mh"][1] - 0.3), *v(tl["mh"][0] + 0.3, tl["mh"][1] + 0.3), "wall", 0.3)
    sh.circle(v(*tl["tank"]), 0.68 * k, "wall", 0.35)
    st = tl["septic"]
    sh.text(v(tl["tank"][0], tl["tank"][1] + 0.9 * tl["inw"]), f"ถังบำบัด {st['litres']:,} ลิตร × {st['count']}", 2.0, "center")
    names = {"WC1": "WC1 โถส้วมนั่งราบ", "WCA": "WCA โถส้วมผู้พิการ + ราวจับ", "UR": "UR โถปัสสาวะชาย",
             "LV": "LV อ่างล้างหน้า", "SH": "SH ฝักบัว"}
    cnt = {}
    for t, _x, _y in tl["fx"]:
        cnt[t] = cnt.get(t, 0) + 1
    notes = [" · ".join(f"{names[t]} {n} ชุด" for t, n in cnt.items()) + f" · ฟลอร์เดรน {len(tl['fd'])} จุด",
             f"ท่อโสโครก PVC Ø 4\" ชั้น 8.5 ยาว {tl['L_soil']:.2f} ม. ลาด 1:100 → บ่อตรวจ → ถังบำบัด (เส้นสีแดง)",
             f"ท่อน้ำทิ้ง PVC Ø 2\" ชั้น 8.5 ยาว {tl['L_grey']:.2f} ม. → บ่อตรวจ (เส้นสีเหลือง)",
             f"ท่อประปา PVC Ø ½\" ชั้น 13.5 ยาว {tl['L_supply']:.2f} ม. รวมท่อขึ้นจุดใช้น้ำ (เส้นสีน้ำเงิน)",
             f"ถังบำบัดสำเร็จรูป {st['litres']:,} ลิตร × {st['count']} ถัง ({st['size']} ม.) สำหรับผู้ใช้ {tl['users']} คน "
             "(สมมติฐาน: 1 คนต่อกระสอบ 4 คนต่อเวที เจ้าหน้าที่ 4 คน — ผู้ออกแบบงานระบบยืนยัน)"]
    for i, t_ in enumerate(notes):
        D.fit(sh, (x0 + 10, y1 - 12 - i * 4.6), f"{i + 1}. {t_}", 2.3, 220)
    D.caption(sh, (ox + r["w"] * k / 2, y0 + 14), f"แปลนสุขาภิบาล {r['name']}", f"1:{sc}")


def sheets(data, add):
    """Hand the camp's sheets to ``add(group, title, fn, scale)``."""
    if not BX.enabled(data):
        return
    p = BX.params_of(data)
    add("A", "แปลนพื้นค่ายมวย", lambda sh, _a: b_plan(sh, data), "ตามระบุ")
    if p["frame"] == "portal":
        add("A", "รูปด้านค่ายมวย", lambda sh, _a: b_elevations(sh, data), "ตามระบุ")
        add("S", "รูปตัดโครงข้อแข็งค่ายมวย", lambda sh, _a: b_section(sh, data), "ตามระบุ")
        add("S", "แบบขยายฐานราก ตารางชิ้นส่วนค่ายมวย", lambda sh, _a: b_details(sh, data), "ตามระบุ")
        add("S", "ผังหลังคา แป และค้ำยันค่ายมวย", lambda sh, _a: b_roof_plan(sh, data), "ตามระบุ")
        add("S", "แบบขยายรอยต่อค่ายมวย", lambda sh, _a: b_connections(sh, data), "ตามระบุ")
    else:
        d = DM.design(DM.camp_view(data))
        if d["problems"]:
            return
        add("S", "รูปตัดโครงถักโค้งค่ายมวย", lambda sh, _a: DS.d_section(sh, d), "ตามระบุ")
        add("S", "แบบขยายฐานราก แผ่นฐานเสา ตารางชิ้นส่วนค่ายมวย", lambda sh, _a: DS.d_details(sh, d), "ตามระบุ")
        add("A", "รูปด้านค่ายมวย", lambda sh, _a: DS.d_elevations(sh, d, "ค่ายมวย"), "ตามระบุ")
        add("S", "ผังหลังคา แป และค้ำยันค่ายมวย", lambda sh, _a: DS.d_roof_plan(sh, d, "ค่ายมวย"), "ตามระบุ")
    if BX.toilet_layout(p) is not None:
        add("SN", "แบบสุขาภิบาลห้องน้ำค่ายมวย", lambda sh, _a: b_sanitary(sh, data), "ตามระบุ")
