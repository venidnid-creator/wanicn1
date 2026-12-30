# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบบโดมคลุมสนามกีฬา (owner 28 Dec): the sheets of :mod:`core.wanic_dome` — the plan (columns, footings, the
court and its lines, the grid, the bracing bays, the dimensions), the cross-section (the arched truss as designed,
its nodes and members, the column and the footing, the levels) and the details (footing plan and section with its
bars, the base plate and bolts, the truss's member table, the purlin, the notes of the load path and the rules)."""
from __future__ import annotations

import math

from core import wanic_dome as DM
from core import wanic_drawings as D


def _lab(sh, p, q, text, h=2.2):
    sh.line(p, q, "text", 0.13)
    sh.line(q, (q[0] + len(text) * 1.05 + 2, q[1]), "text", 0.13)
    sh.text((q[0] + 1, q[1] + 0.8), text, h)


def _wrap(t, n):
    """``t`` in lines of at most about ``n`` characters, broken at a space."""
    out, cur = [], ""
    for w in str(t).split(" "):
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return out + ([cur] if cur else [])


def _grid_names(n):
    return [str(i + 1) for i in range(n)]


def d_plan(sh, d):
    """แปลนโครงสร้างและสนาม: the frames 1, 2, … along x, the column lines A and B across."""
    L, ft = d["L"], d["footing"]
    x0, y0, x1, y1 = D.drawing_area()
    span, length = L["span"], L["length"]
    sc = D.fit_scale((length + 8, span + 10), (x1 - x0 - 30, y1 - y0 - 80), (100, 150, 200, 250, 300, 400, 500, 600))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 20 + (x1 - x0 - 30 - length * k) / 2
    oy = y0 + 60 + (y1 - y0 - 80 - span * k) / 2
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    ys = (0.0, span)
    # the court(s) and their lines
    for cx, cy, cl, cw in L["courts"]:
        sh.poly([v(cx, cy), v(cx + cl, cy), v(cx + cl, cy + cw), v(cx, cy + cw)], "wall", 0.35, True)
        sh.line(v(cx + cl / 2, cy), v(cx + cl / 2, cy + cw), "wall", 0.25)
        r_ = min(cw, cl) * 0.15
        sh.circle(v(cx + cl / 2, cy + cw / 2), r_ * k, "wall", 0.25)
    sh.poly([v(0, DM.COL_ALLOW / 2), v(length, DM.COL_ALLOW / 2), v(length, span - DM.COL_ALLOW / 2),
             v(0, span - DM.COL_ALLOW / 2)], "hatch", 0.18, True, True)
    # the roof's edge (dashed), the trusses' lines, the columns and footings
    sh.poly([v(-0.3, 0), v(length + 0.3, 0), v(length + 0.3, span), v(-0.3, span)], "roof", 0.18, True, True)
    names = _grid_names(len(L["xs"]))
    a = ft["a"]
    for i, x in enumerate(L["xs"]):
        sh.line(v(x, -2.2), v(x, span + 2.2), "grid", 0.13, True)
        sh.circle(v(x, span + 3.0), 3.0, "grid", 0.25)
        sh.text((v(x, span + 3.0)[0], v(x, span + 3.0)[1] - 1.1), names[i], 3.0, "center", "grid", True)
        for y in ys:
            p0, p1 = v(x - a / 2, y - a / 2), v(x + a / 2, y + a / 2)
            sh.rect(p0[0], p0[1], p1[0], p1[1], "hidden", 0.18, True)
            q0, q1 = v(x - 0.125, y - 0.125), v(x + 0.125, y + 0.125)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.15)
    for j, (y, nm) in enumerate(zip(ys, ("A", "B"))):
        sh.line(v(-2.2, y), v(length + 2.2, y), "grid", 0.13, True)
        sh.circle(v(-3.2, y), 3.0, "grid", 0.25)
        sh.text((v(-3.2, y)[0], v(-3.2, y)[1] - 1.1), nm, 3.0, "center", "grid", True)
    # the braced bays (X)
    nb = d["brace"]["bays"]
    for kk in sorted(set(list(range(nb)) + list(range(L["bays"] - nb, L["bays"])))):
        xa, xb = L["xs"][kk], L["xs"][kk + 1]
        for y in ys:
            sh.line(v(xa, y - 0.15), v(xb, y + 0.15), "struct", 0.25)
            sh.line(v(xa, y + 0.15), v(xb, y - 0.15), "struct", 0.25)
        sh.line(v(xa, 0), v(xb, span), "struct", 0.18, True)
        sh.line(v(xa, span), v(xb, 0), "struct", 0.18, True)
    D.dim_chain(sh, v, list(L["xs"]), -1.6, "x")
    D.dim_chain(sh, v, [0.0, length], -2.6, "x")
    D.dim_chain(sh, v, [0.0, span], length + 1.8, "y")
    c0 = L["courts"][0]
    D.dim_chain(sh, v, [0.0] + [q for cx, _cy, cl, _cw in L["courts"] for q in (cx, cx + cl)] + [length],
                span + 1.2, "x")
    D.dim_chain(sh, v, [0.0, c0[1], c0[1] + c0[3], span], length + 0.8, "y")
    c = DM.COURTS[d["p"]["court"]]
    notes = [f"สนาม: {c[0]} {c0[2]:.2f} × {c0[3]:.2f} ม. จำนวน {len(L['courts'])} สนาม (ขนาดตามกติกา)",
             f"ระยะว่างรอบสนาม (Run-off) {float(d['p']['runoff']):.2f} ม. ตามที่ผู้ออกแบบกำหนด",
             f"เสา {d['column']['sec'].label} มม. {2 * len(L['xs'])} ต้น · ฐานราก F1 ขนาด {a:.2f}×{a:.2f} ม. ทุกต้น",
             f"ค้ำยันทแยง Ø{d['brace']['rod']} มม. ช่วงหัว-ท้ายข้างละ {nb} ช่วง (หลังคาเส้นประ ด้านข้างเส้นทึบ)",
             "เส้นประรอบนอก = ขอบหลังคา · เส้นประรอบสนาม = ขอบพื้นคอนกรีต"]
    ny = oy - 40
    for i, t_ in enumerate(notes):
        D.fit(sh, (x0 + 10, ny - i * 4.6), f"{i + 1}. {t_}", 2.4, 150)
    D.north(sh, (x1 - 14, y1 - 16), 6)
    D.caption(sh, (ox + length * k / 2, oy - 24), "แปลนโครงสร้างและสนาม", f"1:{sc}")


def d_section(sh, d):
    """รูปตัดโครงถักโค้ง: the truss on its columns, the footings, the levels, every member's group."""
    L, ft = d["L"], d["footing"]
    t = d["truss"]["t"]
    pk = d["truss"]["pick"]
    x0, y0, x1, y1 = D.drawing_area()
    span, hc = L["span"], L["col_h"]
    top_z = hc + max(z for _s, z in t.nodes)
    sc = D.fit_scale((span + 8, top_z + ft["Df"] + 6), (x1 - x0 - 60, y1 - y0 - 50), (50, 75, 100, 150, 200, 250, 300,
                                                                                     400, 500))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 30 + (x1 - x0 - 60 - span * k) / 2
    oy = y0 + 30 + ft["Df"] * k
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    sh.line(v(-3.0, 0.0), v(span + 3.0, 0.0), "cut", 0.5)                 # the ground / the court floor
    for a_, b_, g_ in t.members:
        (s1, z1), (s2, z2) = t.nodes[a_], t.nodes[b_]
        sh.line(v(s1, z1 + hc), v(s2, z2 + hc), "struct", 0.50 if g_ != "web" else 0.25)
    sec = d["column"]["sec"]
    a, tf_, Df = ft["a"], ft["t"], ft["Df"]
    for s in (0.0, span):
        hd = sec.d / 200
        sh.rect(v(s - hd, 0.05)[0], v(s - hd, 0.05)[1], v(s + hd, hc)[0], v(s + hd, hc)[1], "column", 0.35)
        sh.rect(v(s - a / 2, -Df)[0], v(s - a / 2, -Df)[1], v(s + a / 2, -Df + tf_)[0], v(s + a / 2, -Df + tf_)[1],
                "cut", 0.35)
        sh.rect(v(s - 0.20, -Df + tf_)[0], v(s - 0.20, -Df + tf_)[1], v(s + 0.20, 0.05)[0], v(s + 0.20, 0.05)[1],
                "cut", 0.35)
    # the levels
    for z, txt in ((0.0, "±0.00 ระดับพื้นสนาม"), (hc, f"+{hc:.2f} ระดับฐานโครงถัก"),
                   (top_z, f"+{top_z:.2f} ระดับหลังคาสูงสุด"), (-Df, f"−{Df:.2f} ระดับก้นฐานราก")):
        p = v(span + 1.2, z)
        sh.line((p[0] - 2, p[1]), (p[0] + 3, p[1]), "dim", 0.18)
        sh.text((p[0] + 4, p[1] - 0.8), txt, 2.2)
    D.dim_chain(sh, v, [0.0, span], -Df - 1.2, "x")
    D.dim_chain(sh, v, [0.0, hc, hc + L["depth"], top_z], -2.2, "y")
    mid = len(t.top) // 2
    s_m, z_m = t.nodes[sorted(t.top, key=lambda i: t.nodes[i][0])[mid]]
    _lab(sh, v(s_m, z_m + hc), (v(s_m, 0)[0] + 25, v(0, top_z)[1] + 10), f"คอร์ดบน {pk['top'].label} มม.")
    bots = [i for i in range(len(t.nodes)) if i not in t.top]
    sb, zb = t.nodes[bots[len(bots) // 3]]
    _lab(sh, v(sb, zb + hc), (v(sb, 0)[0] - 30, v(0, hc)[1] - 14), f"คอร์ดล่าง {pk['bottom'].label} มม.")
    _lab(sh, v(span * 0.62, hc + L["depth"] * 0.6 + L["rise"] * 0.8), (v(span * 0.62, 0)[0] + 18, v(0, hc)[1] - 10),
         f"โครงข่าย {pk['web'].label} มม.")
    _lab(sh, v(span, hc * 0.35), (v(span + 1.2, 0)[0] + 5, v(0, hc * 0.35)[1]), f"เสา {sec.label} มม.")
    _lab(sh, v(span, hc), (v(span + 1.2, 0)[0] + 5, v(0, hc * 0.65)[1]), "ปลายนี้รูยาว (Slotted) ให้เลื่อนได้")
    p_ = v(0.0, hc)
    sh.line(p_, (p_[0] - 8, p_[1] - 8), "text", 0.13)
    sh.text((p_[0] - 9, p_[1] - 9.5), "ปลายนี้ยึดหมุน (Pin)", 2.2, "right")
    D.caption(sh, (ox + span * k / 2, y0 + 12), "รูปตัดโครงถักโค้ง (ทุกแนวเสา)", f"1:{sc}")


def d_details(sh, d):
    """แบบขยายฐานราก แผ่นฐานเสา ตารางชิ้นส่วนโครงถัก และหมายเหตุ."""
    ft, pl, L = d["footing"], d["plate"], d["L"]
    x0, y0, x1, y1 = D.drawing_area()
    # footing section 1:25
    k = 1000.0 / 25
    a, t_, Df = ft["a"], ft["t"], ft["Df"]
    fx, fy = x0 + 20, y1 - 30 - Df * k
    P = lambda s, z: (fx + (s + a / 2) * k, fy + (z + Df) * k)       # noqa: E731
    sh.rect(*P(-a / 2, 0.0 - Df), *P(a / 2, t_ - Df), "cut", 0.5)
    sh.rect(*P(-DM.STUB / 2, t_ - Df), *P(DM.STUB / 2, 0.05), "cut", 0.5)
    sh.rect(*P(-a / 2 - 0.05, -Df - 0.05), *P(a / 2 + 0.05, -Df), "hatch", 0.25)
    sh.line(P(-a / 2 - 0.4, 0.0), P(a / 2 + 0.4, 0.0), "cut", 0.35)
    n = ft["n"]
    for i in range(n):
        s = -a / 2 + 0.075 + (a - 0.15) * i / max(n - 1, 1)
        sh.circle(P(s, -Df + 0.075 + 0.008), 0.25, "rebar", 0.25)
    sh.line(P(-a / 2 + 0.075, -Df + 0.075), P(a / 2 - 0.075, -Df + 0.075), "rebar", 0.35)
    for s in (-DM.STUB / 2 + 0.05, DM.STUB / 2 - 0.05):
        sh.line(P(s, -Df + 0.10), P(s, 0.0), "rebar", 0.35)
    _lab(sh, P(0.0, -Df + 0.08), (P(a / 2, 0)[0] + 8, P(0, -Df + 0.1)[1]),
         f"{ft['bars']} @ {ft['spacing']:.2f} ม. สองทาง")
    _lab(sh, P(DM.STUB / 2 - 0.05, -Df / 2), (P(a / 2, 0)[0] + 8, P(0, -Df / 2)[1]),
         f"ตอม่อ {DM.STUB:.2f}×{DM.STUB:.2f} ม. {DM.STUB_BARS} ปลอก {DM.STUB_TIES}")
    _lab(sh, P(-a / 2, -Df - 0.03), (P(a / 2, 0)[0] + 8, P(0, -Df - 0.2)[1]), "ทรายหยาบรองก้นหลุม หนา 5 ซม.")
    D.caption(sh, (P(0, 0)[0], fy - 16), f"รูปตัดฐานราก F1 ขนาด {a:.2f}×{a:.2f}×{t_:.2f} ม.", "1:25")
    # base plate plan 1:10
    kb = 1000.0 / 10
    bx, by = x0 + 70, y0 + 40 + pl["B"] / 200 * kb
    N, Bw = pl["N"] / 100, pl["B"] / 100
    Q = lambda s, z: (bx + s * kb, by + z * kb)                       # noqa: E731
    sh.rect(*Q(-N / 2, -Bw / 2), *Q(N / 2, Bw / 2), "struct", 0.5)
    sec = d["column"]["sec"]
    hd, hb, tf, tw = sec.d / 200, sec.bf / 200, sec.tf / 100, sec.tw / 200
    for z0, z1 in ((-hb, hb),):
        sh.rect(*Q(-hd, z0), *Q(-hd + tf, z1), "column", 0.35)
        sh.rect(*Q(hd - tf, z0), *Q(hd, z1), "column", 0.35)
    sh.rect(*Q(-hd + tf, -tw), *Q(hd - tf, tw), "column", 0.35)
    e = 0.05
    for s in (-N / 2 + e, N / 2 - e):
        for z in (-Bw / 2 + e, Bw / 2 - e):
            sh.circle(Q(s, z), 1.2, "struct", 0.25)
    _lab(sh, Q(N / 2 - e, Bw / 2 - e), (Q(N / 2, 0)[0] + 10, Q(0, Bw / 2)[1] + 4), f"สลักยึด {pl['bolts']}")
    D.caption(sh, (bx, by - Bw / 2 * kb - 12),
              f"แผ่นเหล็กฐานเสา {pl['N']:g}×{pl['B']:g} ซม. หนา {pl['t']:g} มม.", "1:10")
    # the member table and the notes, on the right
    tx = x0 + 190
    ty = y1 - 10
    pk = d["truss"]["pick"]
    rows = [("ชิ้นส่วน", "หน้าตัด", "จำนวน/ชุด", "ใช้กำลังสูงสุด")]
    for g, th in (("top", "คอร์ดบน"), ("bottom", "คอร์ดล่าง"), ("web", "โครงข่าย")):
        rs = [r for r in d["truss"]["rows"] if r[1] == g]
        rows.append((th, pk[g].label, f"{len(rs)}", f"{max(r[5] for r in rs) * 100:,.0f} %"))
    rows.append(("แป", d["purlin"]["label"], f"{d['purlin']['n']} แนว", ""))
    rows.append(("เสา", sec.label, f"{2 * len(L['xs'])} ต้น", ""))
    rows.append(("ค้ำยันทแยง", f"Ø{d['brace']['rod']} มม.", f"{d['brace']['bays']} ช่วงต่อปลาย", ""))
    cw = (32, 46, 26, 26)
    for r_i, row in enumerate(rows):
        x = tx
        for wcol, cell in zip(cw, row):
            sh.rect(x, ty - (r_i + 1) * 6, x + wcol, ty - r_i * 6, "frame", 0.18)
            sh.text((x + 1.2, ty - (r_i + 1) * 6 + 1.8), cell, 2.2, "left", "text", r_i == 0)
            x += wcol
    ny = ty - len(rows) * 6 - 8
    c = DM.COURTS[d["p"]["court"]]
    notes = ["หมายเหตุ",
             f"1. ขนาดสนามตาม{c[5]}",
             f"2. น้ำหนักบรรทุก: หลังคา {d['live']:g} กก./ตร.ม. (กฎกระทรวง 2566 ข้อ 11) · น้ำหนักคงที่ "
             f"{d['dead']:.1f} กก./ตร.ม. (เหล็กรีดลอน แป และอุปกรณ์แขวน)",
             f"3. แรงลม {d['wind']:g} กก./ตร.ม. (กฎกระทรวง 2566) แรงยกหลังคาโค้ง {d['uplift']:,.0f} กก./ตร.ม. "
             "(ASCE 7-16 รูป 27.3-3)",
             f"4. แผ่นดินไหว SDS = {d['SDS']:.3f} ระบบเสายื่น R = {DM.R_OCCS:g} (ASCE 7-16 ตาราง 12.2-1)",
             "5. โครงถักยึดเสาแบบหมุนได้ปลายหนึ่ง อีกปลายเจาะรูยาวให้เลื่อนได้ (ไม่มีแรงถีบออกที่หัวเสา)",
             "6. ค้ำยันคอร์ดล่าง (Fly brace) จากแปทุก 2 ช่อง กันคอร์ดล่างโก่งเมื่อลมยก",
             "7. เหล็กรูปพรรณ SS400 (Fy 2,450 กก./ตร.ซม.) เหล็กท่อ STK400 เชื่อม E70 ขนาด 6 มม. รอบรอยต่อ",
             f"8. คอนกรีตฐานราก fc′ = {d.get('fc', 240):g} กก./ตร.ซม. ทรงกระบอก · ดินรับน้ำหนักได้ "
             f"{ft['q_all'] / 1000:g} ตัน/ตร.ม. (ต้องทดสอบดินจริงก่อนก่อสร้าง)",
             f"9. {DM.PAINT_TEXT}"]
    yy = ny
    for i, t in enumerate(notes):
        for j, part in enumerate(_wrap(t, 78)):
            D.fit(sh, (tx + (3 if j else 0), yy), part, 2.3 if i else 2.8, 82, "left", "text", i == 0)
            yy -= 4.4
        yy -= 0.8


def _top_z(d):
    t = d["truss"]["t"]
    return d["L"]["col_h"] + max(z for _s, z in t.nodes)


def d_roof_plan(sh, d, what="โดม"):
    """ผังหลังคา แป และค้ำยัน of an arched building (review 30 Dec: the arch camp / dome had no roof plan): the
    trusses on every column line, the purlins, the X-bracing of the end bays."""
    L = d["L"]
    span, length, xs = L["span"], L["length"], L["xs"]
    ov = float(L.get("overhang") or 0.0)
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((length + 8, span + 2 * ov + 10), (x1 - x0 - 30, y1 - y0 - 80), (100, 150, 200, 250, 300, 400, 500,
                                                                                       600, 800, 1000))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = x0 + 20 + (x1 - x0 - 30 - length * k) / 2
    oy = y0 + 60 + (y1 - y0 - 80 - span * k) / 2
    v = D.View(sh, sc, (0.0, 0.0), (ox, oy))
    sh.poly([v(-0.3, -ov), v(length + 0.3, -ov), v(length + 0.3, span + ov), v(-0.3, span + ov)], "wall", 0.25, True)
    for i, x in enumerate(xs):
        sh.line(v(x, -ov), v(x, span + ov), "struct", 0.5)
        sh.circle(v(x, span + ov + 3.0), 3.0, "grid", 0.25)
        sh.text((v(x, span + ov + 3.0)[0], v(x, span + ov + 3.0)[1] - 1.1), str(i + 1), 3.0, "center", "grid", True)
    pur = d.get("purlin") or {}
    n_p = int(pur.get("n") or 0)
    for j in range(n_p):
        y = -ov + (span + 2 * ov) * j / max(n_p - 1, 1)
        sh.line(v(0.0, y), v(length, y), "hidden", 0.18, True)
    br = d.get("brace") or {}
    for xa, xb in ((xs[0], xs[1]), (xs[-2], xs[-1])) if len(xs) > 1 else ():
        for ya, yb in ((0.0, span / 2), (span / 2, span)):
            sh.line(v(xa, ya), v(xb, yb), "rebar", 0.30)
            sh.line(v(xa, yb), v(xb, ya), "rebar", 0.30)
    D.dim_chain(sh, v, list(xs), -ov - 1.6, "x")
    D.dim_chain(sh, v, [0.0, span], length + 1.8, "y")
    notes = [f"โครงถักโค้งทุกแนวเสา @ {L['bay']:.2f} ม. · ช่วงพาด {span:.2f} ม."
             + (f" · ยื่นพ้นแนวเสา {ov:.2f} ม. ทั้งสองข้าง" if ov else ""),
             f"แป {pur.get('label', '-')} @ {float(pur.get('spacing') or 0):.2f} ม. ({n_p} แนว)",
             f"ค้ำยันทแยงหลังคา เหล็กเส้นกลม Ø{br.get('rod', '-')} มม. พร้อมเกลียวเร่ง ช่วงหัว-ท้าย (เส้นสีแดง)"]
    for i, t_ in enumerate(notes):
        D.fit(sh, (x0 + 10, oy - 40 - i * 4.6), f"{i + 1}. {t_}", 2.4, 150)
    D.caption(sh, (ox + length * k / 2, oy - 24), f"ผังหลังคา แป และค้ำยัน{what}", f"1:{sc}")


def d_elevations(sh, d, what="โดม"):
    """รูปด้าน of an arched building: the long side (columns, the arch's top line, the end bays' bracing) and the
    end (the arch on its columns)."""
    L = d["L"]
    span, length, xs, hc = L["span"], L["length"], L["xs"], L["col_h"]
    t = d["truss"]["t"]
    top = _top_z(d)
    x0, y0, x1, y1 = D.drawing_area()
    sc = D.fit_scale((length + span + 14, top + 6), (x1 - x0 - 30, (y1 - y0) - 40), (100, 150, 200, 250, 300, 400, 500,
                                                                                    600, 800, 1000))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    oxa, oya = x0 + 15, y0 + 40
    v = D.View(sh, sc, (0.0, 0.0), (oxa, oya))
    sh.line(v(-1.0, 0.0), v(length + 1.0, 0.0), "cut", 0.5)
    for x in xs:
        sh.line(v(x, 0.0), v(x, hc), "column", 0.4)
    sh.line(v(-0.3, hc), v(length + 0.3, hc), "struct", 0.4)
    sh.line(v(-0.3, top), v(length + 0.3, top), "struct", 0.25)
    for xa, xb in ((xs[0], xs[1]), (xs[-2], xs[-1])) if len(xs) > 1 else ():
        sh.line(v(xa, 0.2), v(xb, hc), "rebar", 0.3)
        sh.line(v(xa, hc), v(xb, 0.2), "rebar", 0.3)
    D.dim_chain(sh, v, list(xs), -1.2, "x")
    D.dim_chain(sh, v, [0.0, hc, top], -1.6, "y")
    D.caption(sh, (oxa + length * k / 2, y0 + 14), "รูปด้านข้าง (ด้านยาว)", f"1:{sc}")
    oxb = oxa + (length + 8) * k
    vb = D.View(sh, sc, (0.0, 0.0), (oxb, oya))
    sh.line(vb(-1.0, 0.0), vb(span + 1.0, 0.0), "cut", 0.5)
    for s_ in (0.0, span):
        sh.line(vb(s_, 0.0), vb(s_, hc), "column", 0.4)
    tops = sorted(t.top, key=lambda i: t.nodes[i][0])
    for a_, b_ in zip(tops, tops[1:]):
        (s1, z1), (s2, z2) = t.nodes[a_], t.nodes[b_]
        sh.line(vb(s1, z1 + hc), vb(s2, z2 + hc), "struct", 0.4)
    D.dim_chain(sh, vb, [0.0, span], -1.2, "x")
    D.caption(sh, (oxb + span * k / 2, y0 + 14), "รูปด้านหน้า (ด้านโค้ง)", f"1:{sc}")
    D.fit(sh, (x0 + 10, y1 - 12), f"{what} · ระดับฐานโครงถัก +{hc:.2f} ม. · หลังคาสูงสุด +{top:.2f} ม. · ค้ำยันผนังทแยง "
          f"ช่วงหัว-ท้ายทั้งสองด้าน (เส้นสีแดง)", 2.4, 200)


def sheets(data, add):
    """Hand the dome's sheets to ``add(group, title, fn, scale)`` (wanic_drawings.build_set)."""
    if not DM.enabled(data):
        return
    d = DM.design(data)
    if d["problems"] or d["p"]["court"] == "boxing":      # the boxing camp draws its own (wanic_boxing_sheets)
        return
    try:
        from core import wanic_calc as C
        d["fc"] = float(C.basis(data)["fc"])
    except Exception:                                   # noqa: BLE001
        pass
    add("A", "แปลนโครงสร้างโดมและสนาม", lambda sh, _a: d_plan(sh, d), "ตามระบุ")
    add("S", "รูปตัดโครงถักโค้งโดม", lambda sh, _a: d_section(sh, d), "ตามระบุ")
    add("S", "แบบขยายฐานราก แผ่นฐานเสา ตารางชิ้นส่วนโดม", lambda sh, _a: d_details(sh, d), "ตามระบุ")
    add("A", "รูปด้านโดม", lambda sh, _a: d_elevations(sh, d, "โดม"), "ตามระบุ")
    add("S", "ผังหลังคา แป และค้ำยันโดม", lambda sh, _a: d_roof_plan(sh, d, "โดม"), "ตามระบุ")


def build(data, info=None) -> list:
    """The dome's sheets alone, framed and numbered (a job with the dome and no house)."""
    info = dict(info or {})
    plan = []

    def add(group, title, fn, scale="1:100"):
        code = f"{group}-{sum(1 for s, _f in plan if s.group == group) + 1:02d}"
        plan.append((D.Sheet(code, title, scale, group), fn))
    sheets(data, add)
    from core import wanic_boxing_sheets as BXS
    BXS.sheets(data, add)
    if info.get("side3d") and plan:                        # «แบบ 3D»: the model itself (review 30 Dec)
        add("A", "ทัศนียภาพ 3 มิติ", lambda sh, _a: D.whole_3d_sheet(sh, data), "ไม่ตามมาตราส่วน")
    out = []
    for s, fn in plan:
        out.append(s)
    for i, (s, fn) in enumerate(plan):
        s.number = i + 1
        fn(s, out)
        D.frame(s, info, len(out))
        D.keep_inside(s)
    return out
