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
    sh.rect(*P(-DM.STUB / 2, t_ - Df), *P(DM.STUB / 2, 0.05), "cut", 0.5)
    sh.line(P(-a / 2 - 0.4, 0.0), P(a / 2 + 0.4, 0.0), "cut", 0.35)
    for i in range(ft["n"]):
        s = -a / 2 + 0.075 + (a - 0.15) * i / max(ft["n"] - 1, 1)
        sh.circle(P(s, -Df + 0.083), 0.25, "rebar", 0.25)
    DS._lab(sh, P(0.0, -Df + 0.08), (P(a / 2, 0)[0] + 6, P(0, -Df + 0.1)[1]), f"{ft['bars']} @ {ft['spacing']:.2f} ม. สองทาง")
    DS._lab(sh, P(DM.STUB / 2 - 0.05, -Df / 2), (P(a / 2, 0)[0] + 6, P(0, -Df / 2)[1]),
            f"ตอม่อ {DM.STUB:.2f}×{DM.STUB:.2f} ม. {DM.STUB_BARS} ปลอก {DM.STUB_TIES}")
    D.caption(sh, (P(0, 0)[0], fy - 16), f"รูปตัดฐานราก F1 ขนาด {a:.2f}×{a:.2f}×{t_:.2f} ม.", "1:25")
    tx, ty = x0 + 190, y1 - 10
    b = d["best"]
    rows = [("ชิ้นส่วน", "หน้าตัด", "จำนวน", "ใช้กำลังสูงสุด"),
            ("เสา", sec.label, f"{2 * (d['bays'] + 1)} ต้น", f"{b['rc'] * 100:,.0f} %"),
            ("จันทัน", sec.label, f"{d['bays'] + 1} โครง", f"{b['rr'] * 100:,.0f} %"),
            ("แป", d["purlin"]["label"], f"{d['purlin']['n']} แนว", ""),
            ("ค้ำยันทแยง", f"Ø{d['rod']} มม.", "ช่วงหัว-ท้าย", ""),
            ("แผ่นฐานเสา", f"{pl['N']:g}×{pl['B']:g}×{pl['t']:g} มม.", f"สลัก {pl['bolts'][:8]}", "")]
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
             "6. ค้ำปีกล่างจันทัน (Fly brace) ทุก 2 แป · เหล็กรูปพรรณ SS400 · เชื่อม E70 · สลักเกลียว A325",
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


def sheets(data, add):
    """Hand the camp's sheets to ``add(group, title, fn, scale)``."""
    if not BX.enabled(data):
        return
    p = BX.params_of(data)
    add("A", "แปลนพื้นค่ายมวย", lambda sh, _a: b_plan(sh, data), "ตามระบุ")
    if p["frame"] == "portal":
        add("S", "รูปตัดโครงข้อแข็งค่ายมวย", lambda sh, _a: b_section(sh, data), "ตามระบุ")
        add("S", "แบบขยายฐานราก ตารางชิ้นส่วนค่ายมวย", lambda sh, _a: b_details(sh, data), "ตามระบุ")
    else:
        d = DM.design(DM.camp_view(data))
        if d["problems"]:
            return
        add("S", "รูปตัดโครงถักโค้งค่ายมวย", lambda sh, _a: DS.d_section(sh, d), "ตามระบุ")
        add("S", "แบบขยายฐานราก แผ่นฐานเสา ตารางชิ้นส่วนค่ายมวย", lambda sh, _a: DS.d_details(sh, d), "ตามระบุ")
