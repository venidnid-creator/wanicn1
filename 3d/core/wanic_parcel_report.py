# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รายงานการคำนวณแปลงที่ดิน (owner 30 Dec «ให้มีรายงานด้วย»): the parcel's pegs, sides (length, azimuth, bearing,
ΔE ΔN, the way they face), the angles, the loop's closure and its adjustment, the tie to real coordinates, the area,
the zoning base data and the drawing of the parcel — A4, from wanic_parcel.analyse()."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF

from core import wanic_land_report_pdf as LP
from core import wanic_parcel as P

MID_ = Qt.AlignCenter


class _Rep(LP.Report):
    """The land report's page, without the empty first page (its first page is the cover there)."""

    def __init__(self, path, info):
        super().__init__(path, info)
        self._first = True
        self.toc = []

    def page(self, title, sub=""):
        self._page(title, sub)
        self.toc.append((sub or title, self.n))

    def _page(self, title, sub=""):
        if self._first:
            self._first = False
            self.n = 0
            nw = self.w.newPage
            self.w.newPage = lambda: None
            try:
                super().page(title, sub)
            finally:
                self.w.newPage = nw
            return
        super().page(title, sub)


def _plot(r, res, x, y, w, h):
    """The parcel drawn to fit (w × h mm): the boundary, the pegs, the sides' numbers outside, north."""
    pts = res["pts"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    sx = (w - 24) / max(max(xs) - min(xs), 1e-6)
    sy = (h - 24) / max(max(ys) - min(ys), 1e-6)
    k = min(sx, sy)
    ox = x + 12 + ((w - 24) - (max(xs) - min(xs)) * k) / 2
    oy = y + 12 + ((h - 24) - (max(ys) - min(ys)) * k) / 2

    def m(p):
        return (ox + (p[0] - min(xs)) * k, oy + (max(ys) - p[1]) * k)
    r.box(x, y, w, h, None, LP.LINE)
    poly = QPolygonF([r.at(*m(p)) for p in pts])
    r.p.setPen(r.pen(LP.NAVY, .5))
    r.p.setBrush(QColor(206, 226, 196))
    r.p.drawPolygon(poly)
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    for s in res["sides"]:
        a, b = pts[s["i"]], pts[(s["i"] + 1) % len(pts)]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        fa = math.radians(s["face_az"])
        q = m((mx, my))
        r.tag(q[0] + 5 * math.sin(fa), q[1] - 5 * math.cos(fa), f"ด.{s['i'] + 1}", 2.6, LP.NAVY)
    from core.wanic_parcel_map import _inside
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    done = []
    for i, (nm, p) in enumerate(zip(res["names"], pts)):
        q = m(p)
        r.p.setPen(r.pen(LP.INK, .3))
        r.p.setBrush(QColor("white"))
        r.p.drawEllipse(r.at(*q), 1.0 * r.mm, 1.0 * r.mm)
        a_, b_ = pts[i - 1], pts[(i + 1) % len(pts)]
        la, lb = math.dist(p, a_) or 1, math.dist(p, b_) or 1
        dx, dy = (p[0] - a_[0]) / la + (p[0] - b_[0]) / lb, (p[1] - a_[1]) / la + (p[1] - b_[1]) / lb
        if math.hypot(dx, dy) < 1e-9:
            dx, dy = p[0] - cx, p[1] - cy
        d = math.hypot(dx, dy) or 1
        if _inside(pts, p[0] + dx / d * span * 1e-3, p[1] + dy / d * span * 1e-3):
            dx, dy = -dx, -dy                              # outward is where the lot is not
        off = 6.0
        while any(math.hypot(q[0] + off * dx / d - u, q[1] - off * dy / d - w) < 7.0 for u, w in done) and off < 20:
            off += 3.0                                     # off the name already there (หมุด 1 / หมุด 2)
        tq = (q[0] + off * dx / d, q[1] - off * dy / d)
        done.append(tq)
        r.tag(tq[0], tq[1], nm, 2.6, LP.INK)
    nx_, ny_ = x + w - 10, y + 12
    r.p.setPen(r.pen(LP.INK, .3))
    r.p.setBrush(QColor(LP.INK))
    r.p.drawPolygon(QPolygonF([r.at(nx_, ny_ - 6), r.at(nx_ - 2.2, ny_ + 2), r.at(nx_, ny_)]))
    r.p.setBrush(QColor("white"))
    r.p.drawPolygon(QPolygonF([r.at(nx_, ny_ - 6), r.at(nx_ + 2.2, ny_ + 2), r.at(nx_, ny_)]))
    r.tag(nx_, ny_ - 9, "N", 3.4, LP.INK, bold=True, back=False)
    return k


FORM_NOTE = ("จัดทำโดยโปรแกรม WANICNSURVEY (โปรแกรมของเอกชน) เพื่อประกอบการตรวจสอบของผู้ว่าจ้าง — ไม่ใช่เอกสารหรือแบบพิมพ์"
             "ของกรมที่ดิน · วิธีคำนวณตามระเบียบกรมที่ดิน RTK GNSS Network พ.ศ. ๒๕๖๒ (แก้ไขโดยฉบับที่ ๒ พ.ศ. ๒๕๖๖) และระเบียบการรังวัดเก็บรายละเอียด"
             "แปลงที่ดิน พ.ศ. ๒๕๔๒ ข้อ ๒๙ (เนื้อที่จริง = เนื้อที่กริด ÷ C²K²)")


def _form_head(r, y, doc, form, name):
    """The top of a DOL form: its code at the right, its name in the middle, the parcel's particulars in two lines."""
    # owner 2 Jan: no Department of Lands form code on the page — a private program's sheet, not a state form
    r.text(12, y + 4, 186, 7, name, 5.0, LP.NAVY, MID_, bold=True)
    f = (doc or {}).get("fields") or {}
    g = lambda k: str(f.get(k) or "……………")                                   # noqa: E731
    y += 13
    r.text(12, y, 186, 5, f"ราย {g('owner_label') if f.get('owner_label') else '……………………'}   เลขที่ดิน {g('parcel')}   "
           f"ระวาง {g('rawang')}   หน้าสำรวจ {g('survey')}", 3.0, LP.INK, Qt.AlignLeft | Qt.AlignTop)
    r.text(12, y + 5.5, 186, 5, f"ตำบล {g('tambon')}   อำเภอ {g('amphoe')}   จังหวัด {g('province')}   "
           f"โฉนดเลขที่ {g('deed')}", 3.0, LP.INK, Qt.AlignLeft | Qt.AlignTop)
    return y + 13


def _form_sign(r, y):
    for i, who in enumerate(("ผู้คำนวณ", "ผู้ตรวจ", "หัวหน้าฝ่าย")):
        x = 14 + i * 62
        r.text(x, y, 58, 5, "…………………………… " + who, 3.0, LP.INK, MID_)
        r.text(x, y + 6, 58, 5, "(……………………………)", 2.8, LP.GREY, MID_)
        r.text(x, y + 11, 58, 5, "วันที่ ……/……/……", 2.8, LP.GREY, MID_)
    r.text(12, y + 19, 186, 12, FORM_NOTE, 2.4, LP.GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True)


def dol_forms(r, title, res, info):
    """Owner 2 Jan «ในรายงานสรุป ผมต้องการให้มีรายงานคล้ายกับ ร.ว. ๒๕ และอื่นๆ ด้วย จะได้ดูมีความเชื่อมั่นของลูกค้า»: the
    parcel's coordinates worked as on ร.ว. ๒๕ ง (from peg to peg: angle, azimuth, ground and grid distance, ΔN ΔE, N E)
    and its area as on ร.ว. ๒๕ จ (ผลต่างพิกัดเหนือ, พิกัด, ผลบวกพิกัดออก, ผลบวก × น., C, K, the area on the ground)."""
    from core import wanic_landsurvey as LS
    from core import wanic_survey as S
    doc = info.get("doc") or {}
    real = res.get("adjusted_real")
    pts = [tuple(q) for q in (real or res["pts"])]
    names = list(res["names"])
    geo = info.get("geo") or []
    if real and geo:
        la = sum(g_[3] for g_ in geo) / len(geo)
        lo = sum(g_[4] for g_ in geo) / len(geo)
        f_ = S.combined_factor(la, lo, 0.0, info.get("datum") or "WGS84")
        K, C = f_["k"], f_["ef"]
        ck_note = f"K (มาตราส่วนกริด UTM) = {K:.6f} · C (ระดับ ใช้ความสูง 0 ม. เมื่อไม่ทราบ) = {C:.7f} · CK = {K * C:.7f}"
    else:
        K = C = 1.0
        ck_note = "พิกัดยังเป็นพิกัดท้องถิ่น (ยังไม่ผูกพิกัดจริง) — ใช้ C = K = 1 · ผูกพิกัดจริงแล้วพิมพ์ใหม่จะได้ค่าจริง"
    ck = K * C
    # ---- ร.ว. ๒๕ ง
    r.page(title, "แบบคำนวณพิกัดฉาก")
    y = _form_head(r, 28, doc, "", "แบบคำนวณพิกัดฉาก")
    rows = []
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dE, dN = b[0] - a[0], b[1] - a[1]
        grid = math.hypot(dE, dN)
        az = math.degrees(math.atan2(dE, dN)) % 360
        ang = res["angles"][(i + 1) % n]["interior_dms"] if res.get("angles") else ""
        rows.append((names[i] + " → " + names[(i + 1) % n], P.dms(az, wrap=False), ang, f"{grid / ck:,.3f}", f"{grid:,.3f}",
                     f"{dN:+,.3f}", f"{dE:+,.3f}", f"{b[1]:,.3f}", f"{b[0]:,.3f}"))
    rows.insert(0, (f"ตั้งต้น {names[0]}", "", "", "", "", "", "", f"{pts[0][1]:,.3f}", f"{pts[0][0]:,.3f}"))
    y = _rows(r, 8, y, (28, 21, 21, 18, 18, 18, 18, 25, 25),
              ("จาก → ถึง", "อะซิมุท (กริด)", "มุมภายในที่หมุดถัดไป", "ระยะราบพื้นดิน (ม.)", "ระยะกริด (ม.)", "ผลต่างเหนือ ΔN",
               "ผลต่างออก ΔE", "พิกัดฉาก เหนือ (N)", "พิกัดฉาก ออก (E)"), rows, title, "แบบคำนวณพิกัดฉาก (ต่อ)", 2.7, 6.0) + 4
    r.text(12, y, 186, 10, ck_note + " · ระยะกริด = ระยะราบพื้นดิน × CK", 2.8, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True)
    _form_sign(r, max(y + 14, 230))
    # ---- ร.ว. ๒๕ จ
    a_ = LS.area([(names[i], pts[i][1], pts[i][0]) for i in range(n)], ck)
    r.page(title, "แบบคำนวณเนื้อที่")
    y = _form_head(r, 28, doc, "", "แบบคำนวณเนื้อที่")
    rows = [(names[0], "", f"{pts[0][1]:,.3f}", f"{pts[0][0]:,.3f}", "", "")]
    for nm, dN, N_, E_, sE, prod, _d in a_["rows"]:
        rows.append((nm, f"{dN:+,.3f}", f"{N_:,.3f}", f"{E_:,.3f}", f"{sE:,.3f}", f"{prod:,.3f}"))
    y = _rows(r, 8, y, (24, 26, 32, 32, 34, 44),
              ("หลักเขตที่ดิน", "ผลต่างพิกัดเหนือ น.(+) ต.(−) (ม.)", "พิกัดฉาก เหนือ (ม.)", "พิกัดฉาก ออก (ม.)",
               "ผลบวกพิกัดฉากออกเป็นคู่ๆ (ม.)", "ผลบวก × น. (+) / × ต. (−) (ตร.ม.)"), rows, title, "แบบคำนวณเนื้อที่ (ต่อ)",
              2.8, 6.0) + 3
    # owner 2 Jan «ให้มีพื้นที่จริงด้วย ให้ดีกว่า ร.ว. ๒๕»: the area on the ground in ตร.ม. and ไร่–งาน–ตารางวา, the deed's
    # area against it with the regulation's allowance, the perimeter on the ground — and the parcel drawn beside, as the form
    ground = a_["ground"]
    allow = LS.area_allowance(ground)
    per_g = sum(math.dist(pts[i], pts[(i + 1) % n]) for i in range(n)) / ck
    box = [("ผลรวม (สองเท่าของเนื้อที่)", f"{a_['double']:,.3f} ตร.ม."),
           ("เนื้อที่ในระบบพิกัดฉาก ยู ที เอ็ม", f"{a_['grid']:,.3f} ตร.ม."),
           ("ค่าสัมประสิทธิ์ (C) · ค่าตัวคูณมาตราส่วน (K)", f"{C:.5f} · {K:.5f}"),
           ("เนื้อที่บนพื้นที่จริง = เนื้อที่ ยู ที เอ็ม ÷ (C² × K²)", f"{ground:,.3f} ตร.ม."),
           ("เนื้อที่จริง (ข้อ ๑๓.๑: ทศนิยม ๑ ตำแหน่งของตารางวา)", a_["text"]),
           ("เนื้อที่จริงเป็นตารางวา", f"{ground / 4:,.1f} ตร.ว."),
           ("ความยาวรอบแปลงบนพื้นดิน", f"{per_g:,.3f} ม."),
           ("เกณฑ์เฉลี่ยความคลาดเคลื่อนของเนื้อที่ (ระเบียบ ๒๕๖๖)", f"± {allow:,.2f} ตร.ม. (± {allow / 4:,.2f} ตร.ว.)")]
    if res.get("deed_m2"):
        dd = ground - float(res["deed_m2"])
        ok = abs(dd) <= allow + 1e-9
        box += [("เนื้อที่ตามเอกสารสิทธิ", f"{float(res['deed_m2']):,.3f} ตร.ม. = {LS.official_area(float(res['deed_m2']))}"),
                ("เนื้อที่จริงต่างจากเอกสาร", f"{dd:+,.3f} ตร.ม. ({dd / 4:+,.2f} ตร.ว.)"),
                ("ผล (ข้อ ๑๓.๒)", "อยู่ในเกณฑ์ — ให้ถือว่าเนื้อที่เดิมถูกต้อง" if ok else
                 "เกินเกณฑ์ — ต้องรังวัดตรวจสอบแนวเขตและเนื้อที่")]
    y0 = y
    y = r.table(10, y, (76, 50), ("รายการ", "ค่า"), box, 6.6, 2.8) + 4
    _plot(r, res, 140, y0, 60, min(70.0, y - y0 - 4))
    r.text(140, y0 + min(70.0, y - y0 - 4) + 1, 60, 5, "รูปแปลง (ไม่ตามมาตราส่วน)", 2.5, LP.GREY, MID_)
    r.text(12, y, 186, 8, ck_note, 2.8, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True)
    _form_sign(r, max(y + 12, 230))


def road_curves_page(r, title, info):
    """ตารางโค้งถนน (owner 1 Jan «ทุกโค้ง ให้มีในรายงานด้วย ตามมาตรฐานงานทาง ทช.»): every curve of the roads in the model —
    Δ, R, T, L, E, M, the chord, PC and PT with their stations and coordinates, and the speed it takes."""
    curves = info.get("road_curves") or []
    if not curves:
        return
    from core import wanic_road_curves as RC
    o = info.get("road_origin") or (0.0, 0.0)
    r.page(title, f"ตารางโค้งถนน ({len(curves)} โค้ง)")
    rows = []
    for k, (road, c) in enumerate(curves, 1):
        pc, pt = c["pc"], c["pt"]
        rows.append((str(k), str(road)[:22], c["dir"], RC._dms(c["delta"]), f"{c['R']:,.0f}", f"{c['T']:,.2f}",
                     f"{c['L']:,.2f}", f"{c['E']:,.2f}", f"{c['M']:,.2f}", f"{c['LC']:,.2f}",
                     f"{RC.sta(c.get('sta_pc'))}\n{pc[0] + o[0]:,.2f}\n{pc[1] + o[1]:,.2f}",
                     f"{RC.sta(c.get('sta_pt'))}\n{pt[0] + o[0]:,.2f}\n{pt[1] + o[1]:,.2f}", f"{c['V0']:.0f}"))
    y0 = _rows(r, 8, 30, (8, 27, 9, 19, 11, 11, 12, 10, 10, 11, 23, 23, 12),
              ("โค้ง", "ถนน", "เลี้ยว", "มุมโค้ง Δ", "R (ม.)", "T (ม.)", "L (ม.)", "E (ม.)", "M (ม.)", "คอร์ด (ม.)",
               "PC สถานี / E / N", "PT สถานี / E / N", "V กม./ชม."), rows, title, "ตารางโค้งถนน", 2.5, 12.0) + 4
    y = y0
    for ln in ("PC = จุดเริ่มโค้ง · PT = จุดสิ้นสุดโค้ง · PI = จุดตัดแนวเส้นสัมผัส · สถานี = ระยะตามแนวกึ่งกลางถนนจากต้นสาย (กม.+ม.)",
               "T = R tan(Δ/2) · L = R Δ (เรเดียน) · E = R (sec(Δ/2) − 1) · M = R (1 − cos(Δ/2)) · คอร์ด = 2R sin(Δ/2)",
               RC.SOURCE + " · V คิดแบบไม่ยกโค้ง (e = 0)",
               "แนวและรัศมีมาจากแผนที่ถนน (ประมาณ) — ใช้ออกแบบจริงต้องรังวัดแนวถนนและตรวจตามมาตรฐานงานทางของกรมทางหลวงชนบทก่อน"):
        y += r.text(12, y, 186, 20, ln, 2.9, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 1.5
    arc = float(info.get("stake_arc") or 25.0)
    explain_page(r, title, curves[0][1], arc)
    for k, (road, c) in enumerate(curves, 1):
        curve_page(r, title, k, road, c, arc, o)
    speed_summary_page(r, title, curves)


def explain_page(r, title, c, arc):
    """วิธีหาโค้งและความหมายของสูตร (owner 2 Jan «ให้อธิบายสูตร วิธีหาโค้งในรายงานด้วย ให้ผู้ใช้เข้าใจได้ง่าย»): the figure,
    what every letter means, then the steps from Δ to the stake-out and the speed, worked with the first curve."""
    from core import wanic_road_curves as RC
    r.page(title, "วิธีหาโค้งและความหมายของสูตร (อ่านก่อนหน้าคำนวณแต่ละโค้ง)")
    top = Qt.AlignLeft | Qt.AlignTop
    _curve_figure(r, 12, 30, 70, 62, float(c["delta"]))
    y = 30
    r.text(86, y, 112, 6, "ความหมายของตัวอักษรในรูปและในสูตร", 3.4, LP.NAVY, top, bold=True)
    y += 6
    for k_, t_ in RC.TERMS:
        r.text(86, y, 30, 5, k_, 2.7, LP.NAVY, top, bold=True)
        y += r.text(116, y, 82, 12, t_, 2.7, LP.INK, top, wrap=True) + 0.6
    y = max(y, 96) + 3
    r.head(12, y, "ขั้นตอนหาโค้ง (ตัวอย่างใช้ตัวเลขของโค้งที่ 1)")
    y += 9
    for n_, what, worked in RC.explain_steps(c, arc):
        if y > 262:
            r.page(title, "วิธีหาโค้งและความหมายของสูตร (ต่อ)")
            y = 30
        r.box(12, y, 7, 6, LP.NAVY)
        r.text(12, y, 7, 6, n_, 3.2, LP.WHITE, Qt.AlignCenter, bold=True)
        h1 = r.text(22, y, 176, 14, what, 3.0, LP.INK, top, wrap=True)
        h2 = r.text(26, y + h1 + 0.5, 172, 8, "→ " + worked, 2.9, LP.NAVY, top, wrap=True)
        y += max(h1 + h2 + 0.5, 6) + 1.6
    if y > 268:
        r.page(title, "วิธีหาโค้งและความหมายของสูตร (ต่อ)")
        y = 30
    r.text(12, y, 186, 14, "หน้าถัดไปคำนวณทุกโค้งด้วยสูตรเดียวกันนี้ทีละบรรทัด พร้อมตารางวางโค้ง · " + RC.FORMULA_SOURCE,
           2.5, LP.GREY, top, wrap=True)


def _curve_figure(r, x, y, w, h, delta):
    """The parts of a circular curve (drawn here, not to scale): PI, the tangents T, PC, PT, the arc L, the long chord
    LC, E, M, the radii R to the centre O and the angles Δ, Δ/2."""
    from core import wanic_road_curves as RC
    r.box(x, y, w, h, None, LP.LINE)
    dd = max(50.0, min(120.0, float(delta)))               # a shape that reads, whatever Δ is
    hh = math.radians(dd) / 2.0
    R = min(w * 0.42 / math.sin(hh), (h - 16) / (1.0 / math.cos(hh)))
    ox, oy = x + w / 2.0, y + 8 + R / math.cos(hh)          # the centre O (y grows down the page)
    pi_ = (ox, oy - R / math.cos(hh))
    pc = (ox - R * math.sin(hh), oy - R * math.cos(hh))
    pt = (ox + R * math.sin(hh), oy - R * math.cos(hh))
    mid = (ox, oy - R)
    ch = (ox, pc[1])
    p = r.p

    def ln(a, b, col=LP.INK, wd=.25, style=Qt.SolidLine):
        p.setPen(r.pen(col, wd, style))
        p.drawLine(r.at(*a), r.at(*b))
    ext = 0.35
    ln((pc[0] - (pi_[0] - pc[0]) * ext, pc[1] - (pi_[1] - pc[1]) * ext), pi_, LP.INK, .3)
    ln(pi_, (pt[0] + (pt[0] - pi_[0]) * ext, pt[1] - (pi_[1] - pt[1]) * ext), LP.INK, .3)
    ln((pi_[0] + (pi_[0] - pc[0]) * 0.25, pi_[1] + (pi_[1] - pc[1]) * 0.25), pi_, LP.INK, .2, Qt.DashLine)
    p.setPen(r.pen(QColor(200, 30, 30), .6))
    p.setBrush(Qt.NoBrush)
    poly = QPolygonF([r.at(ox + R * math.sin(t), oy - R * math.cos(t))
                      for t in [-hh + 2 * hh * i / 40 for i in range(41)]])
    p.drawPolyline(poly)
    ln(pc, pt, LP.NAVY, .25)
    ln((ox, oy), pc, LP.GREY, .2)
    ln((ox, oy), pt, LP.GREY, .2)
    ln(pi_, mid, QColor(30, 140, 60), .3)
    ln(mid, ch, QColor(30, 90, 200), .3)
    ln(ch, (ox, oy), LP.GREY, .15, Qt.DotLine)
    for q, col in ((pc, QColor(20, 170, 50)), (pt, QColor(30, 90, 220)), (pi_, QColor(230, 180, 0)), ((ox, oy), LP.INK)):
        p.setPen(r.pen(LP.INK, .2))
        p.setBrush(col)
        p.drawEllipse(r.at(*q), 1.0 * r.mm, 1.0 * r.mm)
    r.tag(pi_[0], pi_[1] - 3.5, "PI", 3.0, LP.INK, bold=True)
    r.tag(pi_[0] + 7, pi_[1] - 1, "Δ", 3.0, LP.INK)
    r.tag(pc[0] - 6, pc[1], "PC", 3.0, QColor(20, 140, 40), bold=True)
    r.tag(pt[0] + 6, pt[1], "PT", 3.0, QColor(30, 90, 220), bold=True)
    r.tag(ox, oy + 3.5, "O", 3.0, LP.INK, bold=True)
    r.tag(ox, oy - 6, "Δ", 2.8, LP.INK)
    r.tag((pc[0] + pi_[0]) / 2 - 3, (pc[1] + pi_[1]) / 2 - 2, "T", 2.8, LP.INK)
    r.tag((pt[0] + pi_[0]) / 2 + 3, (pt[1] + pi_[1]) / 2 - 2, "T", 2.8, LP.INK)
    r.tag((pc[0] + ox) / 2 - 3, (pc[1] + oy) / 2, "R", 2.8, LP.GREY)
    r.tag((pt[0] + ox) / 2 + 3, (pt[1] + oy) / 2, "R", 2.8, LP.GREY)
    r.tag(ox + 3, (pi_[1] + mid[1]) / 2, "E", 2.8, QColor(30, 140, 60))
    r.tag(ox + 3, (mid[1] + ch[1]) / 2, "M", 2.8, QColor(30, 90, 200))
    r.tag(ox - R * math.sin(hh) * 0.55, mid[1] + (ch[1] - mid[1]) * 0.15 - 2, "L", 2.8, QColor(200, 30, 30))
    r.tag((pc[0] + ox) / 2 + 8, pc[1] + 2.5, "LC", 2.8, LP.NAVY)
    r.tag(pc[0] + 8, pc[1] - 2.2, "Δ/2", 2.4, LP.INK)
    r.tag(x + w - 18, y + h - 3, "รูปไม่ตามมาตราส่วน", 2.3, LP.GREY)


def curve_page(r, title, k, road, c, arc, o=(0.0, 0.0)):
    """One curve worked in full (owner 1 Jan «สูตรและรูปภาพโค้งถนน ให้ใส่ในรายงานทุกโค้ง»): the figure of its parts, its
    elements with the numbers put in, the stations PC and PT, the set-out table every ``arc`` m (deflection angles from
    the PC) and its speed."""
    from core import wanic_road_curves as RC
    el = RC.elements(c)
    sw = RC.speed_work(el["R"])
    D, R = el["delta"], el["R"]
    r.page(title, f"โค้งที่ {k} — {road}")
    r.text(12, 28, 186, 6, f"โค้งที่ {k} · {road} · เลี้ยว{c['dir']} · Δ = {RC.dms_s(D)} · R = {R:,.3f} ม. · "
           f"วางโค้งทุก {arc:g} ม.", 3.6, LP.NAVY, Qt.AlignLeft | Qt.AlignTop, bold=True)
    _curve_figure(r, 12, 36, 84, 74, D)
    h2 = f"{RC.dms_s(D / 2.0)}"
    lines = [
        ("ข้อมูล", f"Sta PI = {RC.sta(el['sta_pi'], 3)} · Δ = {RC.dms_s(D)} {('Lt.' if c['dir'] == 'ซ้าย' else 'Rt.')} · "
                   f"R = {R:,.3f} ม. · arc = {arc:g} ม."),
        ("Dc", f"Dc = 5729.577951 ÷ R = 5729.577951 ÷ {R:,.3f} = {RC.dms_s(el['Dc'])}"),
        ("T", f"T = R tan(Δ/2) = {R:,.3f} × tan({h2}) = {el['T']:,.3f} ม."),
        ("E", f"E = R (1 ÷ cos(Δ/2) − 1) = {R:,.3f} × (1 ÷ cos({h2}) − 1) = {el['E']:,.3f} ม."),
        ("M", f"M = R (1 − cos(Δ/2)) = {R:,.3f} × (1 − cos({h2})) = {el['M']:,.3f} ม."),
        ("Lc", f"Lc = 100 Δ ÷ Dc = 100 × {RC.dms_s(D)} ÷ {RC.dms_s(el['Dc'])} = {el['Lc']:,.3f} ม."),
        ("LC", f"LC = 2 R sin(Δ/2) = 2 × {R:,.3f} × sin({h2}) = {el['LC']:,.3f} ม."),
        ("PC", f"Sta PC = Sta PI − T = {el['sta_pi']:,.3f} − {el['T']:,.3f} = {RC.sta(el['sta_pc'], 3)}"),
        ("PT", f"Sta PT = Sta PC + Lc = {el['sta_pc']:,.3f} + {el['Lc']:,.3f} = {RC.sta(el['sta_pt'], 3)}"),
        ("พิกัด", f"PC  E {c['pc'][0] + o[0]:,.3f}  N {c['pc'][1] + o[1]:,.3f}"),
        ("", f"PI  E {c['pi'][0] + o[0]:,.3f}  N {c['pi'][1] + o[1]:,.3f}"),
        ("", f"PT  E {c['pt'][0] + o[0]:,.3f}  N {c['pt'][1] + o[1]:,.3f}"),
        ("V", f"V = √(127 R (e + f)) = √(127 × {R:,.3f} × (0 + {sw['f']:.3f})) = {sw['v']:.1f} → "
              f"ไม่เกิน {sw['V']:.0f} กม./ชม."),
    ]
    yy = 36
    for key, t in lines:
        r.text(99, yy, 12, 5, key, 2.8, LP.NAVY, Qt.AlignLeft | Qt.AlignTop, bold=True)
        yy += r.text(111, yy, 88, 12, t, 2.8, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 0.9
    y = max(yy, 112) + 3
    r.text(12, y, 186, 5, "รายการวางโค้ง (มุมเบนจากจุด PC): a = Sta − Sta PC · Deflection = a × Dc ÷ 200 · "
           "Chord = 2 R sin(Deflection)", 3.0, LP.NAVY, Qt.AlignLeft | Qt.AlignTop, bold=True)
    y += 6
    rows = [(m, RC.sta(s, 3), f"{a:,.3f}", RC.dms_s(d), f"{ch:,.3f}") for m, s, a, d, ch in RC.stakeout(c, arc)]
    y = _rows(r, 30, y, (14, 36, 30, 40, 30), ("จุด", "Sta", "a (ม.)", "Deflection", "Chord (ม.)"), rows, title,
              f"โค้งที่ {k} — รายการวางโค้ง (ต่อ)", 2.9, 5.2) + 3
    r.text(12, y, 186, 14, RC.FORMULA_SOURCE, 2.5, LP.GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True)


def speed_summary_page(r, title, curves):
    """สรุปความเร็ว: every curve's speed and, per road, the speed its sharpest curve allows."""
    from core import wanic_road_curves as RC
    r.page(title, "สรุปความเร็วผ่านโค้ง")
    rows, per = [], {}
    for k, (road, c) in enumerate(curves, 1):
        sw = RC.speed_work(c["R"])
        rows.append((str(k), str(road)[:30], RC._dms(c["delta"]), f"{c['R']:,.0f}", f"{sw['f']:.3f}",
                     f"{sw['v']:.1f}", f"{sw['V']:.0f}"))
        if road not in per or sw["V"] < per[road][0]:
            per[road] = (sw["V"], k)
    y = _rows(r, 14, 30, (12, 52, 24, 20, 18, 26, 30),
              ("โค้ง", "ถนน", "มุมโค้ง Δ", "R (ม.)", "f", "V คำนวณ", "ไม่เกิน กม./ชม."), rows, title,
              "สรุปความเร็วผ่านโค้ง (ต่อ)", 3.0, 5.6) + 5
    r.text(14, y, 182, 6, "ความเร็วที่ใช้ได้ของแต่ละสาย (ตามโค้งที่แคบที่สุด)", 3.4, LP.NAVY, Qt.AlignLeft | Qt.AlignTop,
           bold=True)
    y += 7
    for road, (v, k) in per.items():
        y += r.text(18, y, 178, 8, f"• {road}: ไม่เกิน {v:.0f} กม./ชม. (โค้งที่ {k} แคบที่สุด)", 3.1, LP.INK,
                    Qt.AlignLeft | Qt.AlignTop, wrap=True) + 1
    y += 3
    for ln in (RC.FORMULA_SOURCE, RC.SOURCE + " · คิดแบบไม่ยกโค้ง (e = 0) ปัดลงทีละ 5 กม./ชม.",
               "แนวและรัศมีมาจากแผนที่ถนน (ประมาณ) — ความเร็วเป็นค่าสูงสุดโดยประมาณ ใช้ออกแบบจริงต้องรังวัดแนวถนนก่อน"):
        y += r.text(14, y, 182, 14, ln, 2.9, LP.GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 1.5


def _rows(r, x, y, widths, heads, rows, title, sub, size=3.1, h=5.6, bottom=272):
    """A table that runs on to new pages."""
    i = 0
    while i < len(rows):
        room = int((bottom - y - h - 1) // h)
        chunk = rows[i:i + max(room, 1)]
        y = r.table(x, y, widths, heads, chunk, h, size)
        i += len(chunk)
        if i < len(rows):
            r.page(title, sub)
            y = 30
    return y


THAI_MONTHS = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน",
               "ตุลาคม", "พฤศจิกายน", "ธันวาคม")


def thai_date(d=None) -> str:
    import datetime
    d = d or datetime.date.today()
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


def contents(toc) -> list:
    """[(heading, page)] of the report's sections: the first page of each, continuations left out."""
    out, seen = [], set()
    for head, n in toc:
        h = str(head).replace("(ต่อ)", "").strip()
        if h and h not in seen:
            seen.add(h)
            out.append((h, n))
    return out


def _cover(r, res, info, toc):
    """The book's cover (owner 31 Dec «เพิ่มหน้าปกและสารบัญให้เป็นรูปเล่ม») — not numbered."""
    r._first = False                                     # the PDF's first page: no newPage before it
    doc = info.get("doc") or {}
    f = doc.get("fields") or {}
    r.box(0, 0, 210, 70, LP.NAVY)
    r.box(0, 70, 210, 2.2, LP.GOLD)
    r.text(18, 16, 174, 16, "รายงานการสำรวจแปลงที่ดิน", 10.5, LP.WHITE, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    r.text(18, 34, 174, 10, "หมุดหลักเขต ด้าน มุม การปิดวงรอบ เนื้อที่ ตำแหน่งแปลง แผนที่ ผังเมือง และแหล่งที่มาของการคำนวณ",
           3.8, QColor("#BFD0DA"), Qt.AlignLeft | Qt.AlignVCenter, wrap=True)
    if doc.get("parcel_name"):
        r.text(18, 50, 174, 12, str(doc["parcel_name"]), 7.0, LP.GOLD, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    names = (("deed", "โฉนดเลขที่"), ("parcel", "เลขที่ดิน"), ("survey", "หน้าสำรวจ"), ("rawang", "ระวาง"))
    rows = [(a, str(f[k])) for k, a in names if f.get(k)]
    place = " ".join(f"{a}{f[k]}" for k, a in (("tambon", "ตำบล"), ("amphoe", "อำเภอ"), ("province", "จังหวัด"))
                     if f.get(k))
    if place:
        rows.append(("ที่ตั้ง", place))
    rows.append(("เนื้อที่ (คำนวณจากพิกัด)", f"{res['area']:,.2f} ตร.ม. = {res['area_rai']}"))
    if doc.get("rnw"):
        rows.append(("เนื้อที่ตามเอกสาร", "{} ไร่ {} งาน {:.1f} ตารางวา".format(*doc["rnw"])))
    rows.append(("หมุดหลักเขต", f"{res['n']} หมุด · เส้นรอบรูป {res['perimeter']:,.2f} ม."))
    geo = info.get("geo") or []
    if geo:
        la, lo = P.centre_ll(geo)
        rows.append(("พิกัดกลางแปลง", f"{P.latlon_dms(la, 'N', 'S')} {P.latlon_dms(lo, 'E', 'W')}"))
    y = r.table(18, 82, (58, 116), ("รายการ", "ข้อมูล"), rows, 7.0, 3.6) + 6
    _plot(r, res, 18, y, 174, max(60.0, 238 - y))
    r.p.setPen(r.pen(LP.LINE))
    r.p.drawLine(r.at(18, 246), r.at(192, 246))
    who = " · ".join(x for x in (info.get("engineer"), info.get("qualification")) if x)
    r.text(18, 250, 174, 7, "ผู้สำรวจและคำนวณ: " + (who or "………………………………………………"), 3.8, LP.INK)
    r.text(18, 258, 174, 7, f"วันที่จัดทำรายงาน: {thai_date()}", 3.8, LP.INK)
    r.text(18, 266, 174, 7, f"จำนวน {max(n for _h, n in toc) if toc else 0} หน้า (ไม่รวมปกและสารบัญ)", 3.4, LP.GREY)
    r.text(18, 280, 174, 6, "จัดทำด้วยโปรแกรม WANICNSURVEY", 3.0, LP.GREY)


def _contents_page(r, toc):
    r.w.newPage()
    r.box(0, 0, 210, 20, LP.NAVY)
    r.box(0, 20, 210, 1.2, LP.GOLD)
    r.text(15, 4, 180, 12, "สารบัญ", 6.4, LP.WHITE, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    r.text(170, 26, 25, 5, "หน้า", 3.2, LP.GREY, Qt.AlignRight | Qt.AlignTop, bold=True)
    y = 33
    for i, (head, n) in enumerate(contents(toc), 1):
        h_ = r.text(15, y, 155, 14, f"{i}. {head}", 3.6, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True)
        r.text(175, y, 20, 6, str(n), 3.6, LP.INK, Qt.AlignRight | Qt.AlignTop)
        r.p.setPen(r.pen(LP.LINE, .15, Qt.DotLine))
        r.p.drawLine(r.at(15, y + h_ + .8), r.at(195, y + h_ + .8))
        y += h_ + 3.2
    r.n = 0                                              # the body starts at หน้า 1


def write(path, res: dict, info: dict, zoning: list | None = None) -> int:
    """The report; returns its page count (with ``info["book"]``: a cover and contents before it, not counted)."""
    info = dict({"project": "", "engineer": "", "qualification": ""}, **(info or {}))
    toc = None
    if info.get("book") and info.get("geo"):
        # review 31 Dec: the two passes share the map tiles — fetched once, not twice
        import os as _os
        from core import wanic_sitemap as M_
        base = info.get("opener")
        if base is not None or not _os.environ.get("WANIC_OFFLINE"):
            base = base or M_.default_opener
            cache = {}

            def opener(url, timeout, _b=base, _c=cache):
                if url not in _c:
                    _c[url] = _b(url, timeout)
                return _c[url]
            info["opener"] = opener
    if info.get("book"):
        import os
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        try:                                             # a first pass for the page numbers of the contents
            first = dict(info, book=False)
            toc = _body(_Rep(tmp, first), res, first, zoning)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    r = _Rep(path, info)
    if toc is not None:
        _cover(r, res, info, toc)
        _contents_page(r, toc)
    _body(r, res, info, zoning)
    return r.n


#: owner 2 Jan «รายงาน ให้แยกปุ่ม 3 ปุ่ม»: the parcel alone, the roads alone, or both in one book
SCOPES = {"parcel": "รายงานแปลงที่ดินอย่างเดียว", "road": "รายงานถนนอย่างเดียว", "both": "รายงานแปลงที่ดินและถนนรวมกัน"}
ROAD_TITLE = "รายงานถนน"


def write_roads(path, info: dict) -> int:
    """The roads' report alone: a cover, the contents, the curve table, a page for every curve (figure, formulas,
    stake-out), the speed summary and the sources — no parcel needed. Returns its page count."""
    info = dict({"project": "", "engineer": "", "qualification": ""}, **(info or {}))
    if not info.get("road_curves"):
        raise ValueError("ยังไม่มีถนนที่มีโค้งในโมเดล — สร้างถนนก่อน (ถนนตามแผนที่ หรือ สร้างถนนจากเส้นที่เลือก)")
    toc = None
    if info.get("book"):
        import os
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        try:
            first = dict(info, book=False)
            toc = _road_body(_Rep(tmp, first), first)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    r = _Rep(path, info)
    if toc is not None:
        _road_cover(r, info, toc)
        _contents_page(r, toc)
    _road_body(r, info)
    return r.n


def _road_body(r, info):
    from core import wanic_road_curves as RC
    road_curves_page(r, ROAD_TITLE, info)
    r.page(ROAD_TITLE, "แหล่งที่มาของการคำนวณ")
    y = 30
    top = Qt.AlignLeft | Qt.AlignTop
    for head, body in (("ส่วนประกอบโค้งและการวางโค้ง", RC.FORMULA_SOURCE), ("ความเร็วผ่านโค้ง", RC.SOURCE),
                       ("แนวถนน", "แนวและรัศมีมาจากแผนที่ถนน (ประมาณ) — ใช้ออกแบบจริงต้องรังวัดแนวถนนและตรวจตามมาตรฐานงานทาง"
                                 "ของกรมทางหลวงชนบทก่อน · สถานี (STA) นับตามแนวกึ่งกลางถนนจากต้นสาย")):
        y += r.text(15, y, 180, 10, head, 3.4, LP.NAVY, top, bold=True, wrap=True) + 0.8
        y += r.text(19, y, 176, 60, body, 3.0, LP.INK, top, wrap=True) + 3
    r.p.end()
    return r.toc


def _road_cover(r, info, toc):
    """The roads' report cover: the roads, their curves and the slowest curve of each."""
    r._first = False
    curves = info.get("road_curves") or []
    r.box(0, 0, 210, 70, LP.NAVY)
    r.box(0, 70, 210, 2.2, LP.GOLD)
    r.text(18, 16, 174, 16, ROAD_TITLE, 10.5, LP.WHITE, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    r.text(18, 34, 174, 10, "โค้งถนนทุกโค้ง: มุมโค้ง รัศมี PC PT สถานี การวางโค้ง ความเร็วผ่านโค้ง และแหล่งที่มาของสูตร",
           3.8, QColor("#BFD0DA"), Qt.AlignLeft | Qt.AlignVCenter, wrap=True)
    names = []
    for road, _c in curves:
        if road not in names:
            names.append(road)
    rows = []
    for nm in names:
        cs = [c for rd, c in curves if rd == nm]
        rows.append((str(nm)[:40] or "ถนน", f"{len(cs)} โค้ง · ผ่านโค้งได้ไม่เกิน {min(c['V0'] for c in cs):.0f} กม./ชม."))
    rows.append(("รวม", f"{len(names)} สาย {len(curves)} โค้ง"))
    rows.append(("ระยะวางโค้ง (ส่วนโค้ง)", f"ทุก {float(info.get('stake_arc') or 25):g} ม."))
    y = r.table(18, 82, (70, 104), ("ถนน", "ข้อมูล"), rows, 7.0, 3.6) + 6
    r.p.setPen(r.pen(LP.LINE))
    r.p.drawLine(r.at(18, 246), r.at(192, 246))
    who = " · ".join(x for x in (info.get("engineer"), info.get("qualification")) if x)
    r.text(18, 250, 174, 7, "ผู้สำรวจและคำนวณ: " + (who or "………………………………………………"), 3.8, LP.INK)
    r.text(18, 258, 174, 7, f"วันที่จัดทำรายงาน: {thai_date()}", 3.8, LP.INK)
    r.text(18, 266, 174, 7, f"จำนวน {max(n for _h, n in toc) if toc else 0} หน้า (ไม่รวมปกและสารบัญ)", 3.4, LP.GREY)
    r.text(18, 280, 174, 6, "จัดทำด้วยโปรแกรม WANICNSURVEY", 3.0, LP.GREY)


def _body(r, res, info, zoning):
    """The report's pages after the cover; returns the contents [(heading, page)]."""
    title = "รายงานการสำรวจแปลงที่ดิน" + (f" — {(info.get('doc') or {})['parcel_name']}"
                                         if (info.get("doc") or {}).get("parcel_name") else "")
    sub = "ข้อมูลแปลง เอกสารที่ดิน และเลขระวาง"
    r.page(title, sub)
    y = 28
    r.head(15, y, "ข้อมูลแปลงที่ดิน")
    y += 9
    c = res["closure"]
    ratio = "∞ (ปิดพอดี)" if c["ratio"] == float("inf") else f"1:{c['ratio']:,.0f}"
    summ = [("จำนวนหมุดหลักเขต", f"{res['n']} หมุด"), ("เส้นรอบรูป", f"{res['perimeter']:,.3f} ม."),
            ("เนื้อที่ (คำนวณจากพิกัด)", f"{res['area']:,.3f} ตร.ม. = {res['area_rai']}"),
            ("ผลรวมมุมภายใน", f"{P.dms(res['angle_sum'], wrap=False)} (ต้อง {P.dms(res['angle_should'], wrap=False)})"),
            ("ความคลาดเคลื่อนเชิงมุม", f"{res['angle_mis_sec']:+.1f}″ ยอมให้ {res['angle_allow_sec']:.1f}″ → "
                                       + ("ผ่าน" if res["angle_ok"] else "ไม่ผ่าน")),
            ("ความคลาดเคลื่อนเชิงเส้น", f"{c['linear']:.4f} ม. อัตราส่วน {ratio} (≥ 1:{res['ratio_min']:,}) → "
                                        + ("ผ่าน" if res["ratio_ok"] else "ไม่ผ่าน")),
            ("วิธีปรับแก้", f"{res['method_th']} · เกณฑ์ที่ใช้ตรวจ: {res['order']}"
                            + (f" · ผลที่ได้: ถึง{res['achieved']}" if res.get("achieved") else ""))]
    how_ = str(((info.get("doc") or {}).get("how")) or "")
    if any(w in how_ for w in ("คลิกหมุด", "รูปเอกสาร", "OCR", "อ่านจาก")):
        # owner 1 Jan (review of the report): the closure of pegs read off the deed's sketch is not a field survey
        summ.append(("หมายเหตุการปิดวงรอบ", "พิกัดหมุดได้จากรูปแผนที่ในโฉนด (ไม่ใช่ค่ารังวัดในสนาม) — ความคลาดเคลื่อน"
                                           "ข้างต้นเกิดจากการปัดเศษเท่านั้น ใช้ยืนยันความถูกต้องของแปลงไม่ได้ จนกว่าจะรังวัดจริง"))
    if res.get("area_allow") is not None:
        summ.append(("เนื้อที่ยอมให้คลาดเคลื่อน", f"±{res['area_allow']:,.2f} ตร.ม. (ระเบียบกรมที่ดิน 2566)"))
    if res.get("deed_m2"):
        summ.append(("เทียบเนื้อที่ตามเอกสาร", f"{res['deed_m2']:,.2f} ตร.ม. ต่าง {res['deed_diff']:+,.2f} ตร.ม. → "
                                               + ("อยู่ในเกณฑ์" if res["deed_ok"] else "เกินเกณฑ์")))
    t = res.get("tie")
    if t:
        summ.append(("ผูกพิกัดจริง", f"จากหมุด {', '.join(t['known'])}"
                     + (f" หมุน {t['rot']:+.5f}° มาตราส่วน {t['scale']:.7f}" if len(t["known"]) > 1 else "")))
    y = r.table(15, y, (62, 118), ("รายการ", "ค่า"), summ, 6.0, 3.3) + 4
    doc = info.get("doc") or {}
    if doc:                                              # the land document and where the pegs came from (31 Dec)
        names = {"deed": "โฉนดเลขที่", "parcel": "เลขที่ดิน", "survey": "หน้าสำรวจ", "rawang": "ระวาง",
                 "tambon": "ตำบล", "amphoe": "อำเภอ", "province": "จังหวัด"}
        f = doc.get("fields") or {}
        rows = [(names[k], str(f[k])) for k in names if f.get(k)]
        if doc.get("parcel_name"):                       # one parcel of several (owner 31 Dec)
            rows.insert(0, ("ชื่อแปลง", str(doc["parcel_name"])))
            sh = doc.get("shared") or {}
            rows.append(("หมุดร่วมกับแปลงข้างเคียง", " · ".join(f"{k} (ร่วมกับ {', '.join(v)})" for k, v in sh.items())
                         if sh else "ไม่มี"))
        if doc.get("rnw"):
            rows.append(("เนื้อที่ตามเอกสาร", "{} ไร่ {} งาน {:.1f} ตารางวา".format(*doc["rnw"])))
        if doc.get("how"):
            rows.append(("ที่มาของหมุด", str(doc["how"])))
        if info.get("project"):
            rows.append(("ไฟล์เอกสาร", str(info["project"])))
        loc = doc.get("located")
        if loc:
            rows.append(("ตำแหน่งแปลง", str(loc.get("how", ""))))
        rows.append(("พื้นหลักฐาน · โซน", f"{info.get('datum') or '-'} · โซน {info.get('zone') or '-'}"))
        if info.get("geo"):                                # the sheets the parcel lies on (owner 31 Dec)
            sh = P.land_sheets(*P.centre_ll(info["geo"]))
            same = P.same_sheet(f.get("rawang", ""), sh)
            rows.append(("ระวาง UTM 1:4,000 (คำนวณ)", sh["label"] + ("" if same is None else
                         " — ตรงกับระวางในเอกสาร" if same else " — ไม่ตรงกับระวางในเอกสาร: ตรวจพิกัดหรือเลขระวาง")))
            rows.append(("แผ่นย่อย", " · ".join(f"1:{q:,} แผ่น {sh['parts'][q]:02d}" for q in (2000, 1000, 500))))
            rows.append(("ระวาง L7018 (1:50,000)", sh["l7018"]))
        r.head(15, y, "เอกสารที่ดินและที่มาของข้อมูล")
        y = r.table(15, y + 9, (62, 118), ("รายการ", "ค่า"), rows, 6.0, 3.0) + 4
    if 272 - y < 70:
        r.page(title, "รูปแปลง")
        y = 30
    _plot(r, res, 15, y, 180, 272 - y)
    if info.get("geo"):
        for rad in (2000.0, 500.0, 100.0, 50.0):       # owner 31 Dec: 2 km, 500 / 100 / 50 m (10 m dropped: not sharp)
            vicinity(r, info, title, rad)

    r.page(title, "ด้านของแปลง: ระยะ อะซิมุท แบริ่ง ΔE ΔN และทิศ")
    rows = [(f"ด.{s['i'] + 1}", f"{s['from']} → {s['to']}", f"{s['len']:,.3f}", s["az_dms"], s["bearing"],
             f"{s['dE']:+,.3f}", f"{s['dN']:+,.3f}", s["face"],
             f"±{a:.3f}" if a is not None else "-") for s, a in zip(res["sides"], res["side_allow"])]
    y = _rows(r, 15, 30, (11, 31, 18, 21, 30, 18, 18, 22, 11),
              ("ด้าน", "จาก → ถึง", "ระยะ (ม.)", "อะซิมุท", "แบริ่ง", "ΔE", "ΔN", "ด้านทิศ", "ยอมให้"), rows,
              title, "ด้านของแปลง", 2.8) + 6
    # owner 1 Jan: the azimuth and the bearing at every peg — back sight to the peg before, fore sight to the next
    rows = [(st["name"], st["back_to"], st["back_dms"], st["back_bearing"], st["fore_to"], st["fore_dms"],
             st["fore_bearing"]) for st in P.stations(res["sides"])]
    r.head(15, y, "อะซิมุทและแบริ่งที่หมุด")
    y = _rows(r, 15, y + 9, (20, 20, 27, 30, 20, 27, 30),
              ("หมุด", "ส่องหลังไป", "อะซิมุทหลัง", "แบริ่งหลัง", "ส่องหน้าไป", "อะซิมุทหน้า", "แบริ่งหน้า"), rows,
              title, "อะซิมุทและแบริ่งที่หมุด", 2.8) + 3
    y += r.text(15, y, 180, 12, "อะซิมุทวัดตามเข็มนาฬิกาจากทิศเหนือกริด 0–360° · แบริ่ง = มุมจากทิศเหนือหรือใต้ไปทาง"
                "ตะวันออกหรือตะวันตก ไม่เกิน 90° · อะซิมุทหลัง = อะซิมุทของด้านที่เข้ามา ± 180°", 2.8, LP.INK,
                Qt.AlignLeft | Qt.AlignTop, wrap=True) + 4
    rows = [(a["name"], a["interior_dms"], a["deflection_dms"], a["turn"]) for a in res["angles"]]
    r.head(15, y, "มุมที่หมุด")
    y = _rows(r, 15, y + 9, (40, 50, 50, 40), ("หมุด", "มุมภายใน", "มุมเบี่ยงเบน", "เลี้ยว"), rows, title, "มุม")
    # the order of accuracy met, with the formulas (owner 30 Dec «อยู่ในเกณฑ์งานชั้นไหน พร้อมกับสูตร»)
    if info.get("scope") != "parcel":                    # owner 2 Jan: the parcel alone leaves the roads out
        road_curves_page(r, title, info)
    dol_forms(r, title, res, info)
    if info.get("geo"):
        satellite_page(r, res, info, title)
    r.page(title, "เกณฑ์ชั้นงานและค่ายอมให้ พร้อมสูตร")
    y = 28
    c_ = res["closure"]
    ratio_s = "∞" if c_["ratio"] == float("inf") else f"1:{c_['ratio']:,.0f}"
    ach = res.get("achieved")
    r.box(15, y, 180, 13, LP.NAVY if ach else LP.RED)
    sub_ = f" ({ach.split(' ', 2)[-1]})" if ach and "ประเภท" in ach else ""
    r.text(19, y + 1.5, 172, 10, (f"สรุป: งานวงรอบนี้อยู่ในเกณฑ์งาน{P.main_class(ach)}{sub_}" if ach else
                                  "สรุป: ไม่ถึงเกณฑ์งานชั้นใด — ตรวจหมุด/รังวัดใหม่") +
           f"  (คลาดเคลื่อนเชิงมุม {res['angle_mis_sec']:+.1f}″ · อัตราส่วน {ratio_s})", 3.8, LP.WHITE, bold=True)
    y += 19
    r.head(15, y, "สูตรที่ใช้ตรวจ")
    y += 9
    top = Qt.AlignLeft | Qt.AlignTop
    L_ = c_["length"]
    for ln in (f"1) ความคลาดเคลื่อนเชิงมุม = Σมุมภายใน − (n − 2) × 180° = {P.dms(res['angle_sum'], wrap=False)} − "
               f"{P.dms(res['angle_should'], wrap=False)} = {res['angle_mis_sec']:+.1f}″  (n = {res['n']})",
               f"2) ค่ายอมให้เชิงมุม = c √n ฟิลิปดา  (√{res['n']} = {math.sqrt(res['n']):.3f})",
               f"3) ความคลาดเคลื่อนเชิงเส้น = √(ΣΔE² + ΣΔN²) = √({c_['fE']:+.4f}² + {c_['fN']:+.4f}²) = "
               f"{c_['linear']:.4f} ม.",
               f"4) อัตราส่วนความถูกต้อง = ΣL / ความคลาดเคลื่อนเชิงเส้น = {L_:,.3f} / {c_['linear']:.4f} = {ratio_s}",
               "5) ผ่านชั้นงานเมื่อ |ความคลาดเคลื่อนเชิงมุม| ≤ c√n และ อัตราส่วน ≥ เกณฑ์ของชั้น — ชั้นที่ได้คือชั้นสูงสุดที่ผ่านทั้งสองข้อ"):
        y += r.text(15, y, 180, 30, ln, 3.1, LP.INK, top, wrap=True) + 1.8
    y += 2
    r.head(15, y, "เทียบเกณฑ์ทุกชั้นงาน (FGCC 1984 งานวงรอบ)")
    rows = [(("" if i and P.main_class(g["order"]) == P.main_class(res["grades"][i - 1]["order"]) else
              P.main_class(g["order"])) + (" " + g["order"].split(" ", 2)[-1] if "ประเภท" in g["order"] else ""),
             f"{g['c']:g}″√n", f"{g['allow']:.1f}″", f"{abs(res['angle_mis_sec']):.1f}″",
             "ผ่าน" if g["ok_angle"] else "ไม่ผ่าน", f"1:{g['ratio_min']:,}", ratio_s,
             "ผ่าน" if g["ok_ratio"] else "ไม่ผ่าน", "✔ ผ่าน" if g["ok"] else "—")
            for i, g in enumerate(res.get("grades") or [])]
    y = _rows(r, 15, y + 9, (34, 17, 17, 17, 15, 21, 21, 15, 23),
              ("ชั้นงาน", "เกณฑ์มุม", "ยอมให้", "ที่ได้", "มุม", "อัตราส่วน", "ที่ได้", "อัตราส่วน", "ผล"), rows,
              title, "เกณฑ์ชั้นงาน", 2.8) + 3
    y += r.text(15, y, 180, 30, "ที่มาของเกณฑ์ชั้นงาน: " + P.SOURCE_ORDERS, 2.8, LP.GREY, top, wrap=True) + 5
    r.head(15, y, "ค่ายอมให้ของระยะด้านและเนื้อที่ (ระเบียบกรมที่ดิน 2566 ตารางท้ายระเบียบ)")
    y += 9
    for ln in ("6) ระยะด้านยอมให้ (คอลัมน์ «ยอมให้» ในตารางด้าน): ε = 40 × (0.00095 √(D/40) + 0.00035 (D/40) + 0.0005) ม. "
               "เมื่อ D = ความยาวด้าน (ม.)",
               (f"   ตัวอย่าง ด.1 D = {res['sides'][0]['len']:,.3f} ม. → ε = ±{res['side_allow'][0]:.3f} ม."
                if res.get("side_allow") and res["side_allow"][0] is not None else ""),
               "7) เนื้อที่ยอมให้: A (ตร.ว.) = เนื้อที่/4 · D = 3.03934 √A · ε_A = [0.10825 (D + ε(D))² − A] × 4 ตร.ม.",
               (f"   แปลงนี้ {res['area']:,.2f} ตร.ม. → ±{res['area_allow']:,.2f} ตร.ม."
                if res.get("area_allow") is not None else "")):
        if ln:
            y += r.text(15, y, 180, 30, ln, 3.1, LP.INK, top, wrap=True) + 1.8
    y += 2
    y += r.text(15, y, 180, 30, "ที่มาของค่ายอมให้: " + P.SOURCE_DOL, 2.8, LP.GREY, top, wrap=True) + 3

    r.page(title, f"การปิดวงรอบและการปรับแก้ด้วย{res['method_th']}")
    y = 28
    r.head(15, y, "สูตร")
    y += 9
    for ln in ("ผลรวมมุมภายในของรูป n เหลี่ยม = (n − 2) × 180° · แก้มุมเท่ากันทุกมุม = −(ความคลาดเคลื่อน) / n",
               "ΔE = L sin(อะซิมุท) · ΔN = L cos(อะซิมุท) · ความคลาดเคลื่อนเชิงเส้น = √(ΣΔE² + ΣΔN²) · อัตราส่วน = ΣL / ค่านั้น",
               "กฎเข็มทิศ: แก้ ΔE = −ΣΔE × L / ΣL · แก้ ΔN = −ΣΔN × L / ΣL",
               "กฎทรานซิต: แก้ ΔE = −ΣΔE × |ΔE| / Σ|ΔE| · แก้ ΔN = −ΣΔN × |ΔN| / Σ|ΔN|",
               "ตรวจจากค่าที่เขียนในเอกสาร: ระยะปัดถึง 0.01 ม. มุมปัดถึง 1″ เริ่มจากหมุดแรกและอะซิมุทด้านแรก"):
        y += r.text(15, y, 180, 12, ln, 3.2, wrap=True) + 1.6
    y += 3
    rows = [(f"ด.{s['i'] + 1}", f"{c['dE'][i]:+,.4f}", f"{c['dN'][i]:+,.4f}", f"{c['cE'][i]:+.4f}",
             f"{c['cN'][i]:+.4f}") for i, s in enumerate(res["sides"])]
    rows.append(("รวม", f"{c['fE']:+.4f}", f"{c['fN']:+.4f}", f"{sum(c['cE']):+.4f}", f"{sum(c['cN']):+.4f}"))
    y = _rows(r, 15, y, (20, 40, 40, 40, 40), ("ด้าน", "ΔE จากค่าในเอกสาร", "ΔN", "แก้ ΔE", "แก้ ΔN"), rows,
              title, "การปรับแก้") + 6
    r.head(15, y, "พิกัดหมุด")
    rows = []
    tie_ = (t or {}).get("pts") or [None] * res["n"]
    for nm, p, a, g in zip(res["names"], res["pts"], c["adjusted"], tie_):
        rows.append((nm, f"{p[0]:,.3f}", f"{p[1]:,.3f}", f"{a[0]:,.3f}", f"{a[1]:,.3f}",
                     f"{g[0]:,.3f}" if g else "-", f"{g[1]:,.3f}" if g else "-"))
    y = _rows(r, 15, y + 9, (22, 26, 26, 26, 26, 27, 27),
              ("หมุด", "E เดิม", "N เดิม", "E ปรับแก้", "N ปรับแก้", "E จริง (UTM)", "N จริง (UTM)"), rows,
              title, "พิกัดหมุด", 2.9)
    geo = info.get("geo") or []
    if geo:
        r.page(title, "การแปลงค่าพิกัด UTM → ละติจูด/ลองจิจูด (WGS 84) และตำแหน่งบน Google Earth / Google Maps")
        y = 28
        r.head(15, y, f"พิกัดหมุดที่ปรับแก้แล้ว {len(geo)} หมุด")
        y += 9
        y += r.text(15, y, 180, 12, f"จาก UTM โซน {info.get('zone') or 47} พื้นหลักฐาน {info.get('datum') or 'WGS84'} "
                    "แปลงเป็นละติจูด/ลองจิจูดบนพื้นหลักฐาน WGS 84 (ระบบที่ Google Earth และ Google Maps ใช้) ด้วยสูตร"
                    " Transverse Mercator ผกผัน" + (" และย้ายพื้นหลักฐาน Indian 1975 → WGS 84" if
                                                   (info.get("datum") or "WGS84") != "WGS84" else ""),
                    3.1, wrap=True) + 3
        rows = [(nm, f"{e:,.3f}", f"{n:,.3f}", P.latlon_dms(lat, "N", "S"), P.latlon_dms(lon, "E", "W"),
                 f"{lat:.7f}", f"{lon:.7f}") for nm, e, n, lat, lon in geo]
        y = _rows(r, 15, y, (18, 26, 27, 30, 30, 24, 25),
                  ("หมุด", "E (UTM)", "N (UTM)", "ละติจูด", "ลองจิจูด", "ละติจูด (°)", "ลองจิจูด (°)"), rows,
                  title, "การแปลงค่าพิกัด", 2.8) + 6
        lat0, lon0 = P.centre_ll(geo)
        r.head(15, y, "ตำแหน่งแปลง")
        y += 9
        for ln in (f"กลางแปลง: {P.latlon_dms(lat0, 'N', 'S')} {P.latlon_dms(lon0, 'E', 'W')} ({lat0:.7f}, {lon0:.7f})",
                   f"Google Maps: {P.maps_url(geo)}", f"Google Earth: {P.earth_url(geo)}",
                   "ไฟล์ KML ของหมุดทุกหมุดและแนวเขต: ปุ่ม «Google Earth» ในแท็บ «ทิศ มุม ปรับแก้ รายงาน»",
                   *[f"ระวางแผนที่ L7018 (1:50,000) {a} · ระวาง 1:250,000 {b} · {P.pegs_of(v, geo)}"
                     for a, b, v in P.map_sheets(geo)]):
            y += r.text(15, y, 180, 12, ln, 3.1, wrap=True) + 1.6 + (4.0 if ln.startswith("ไฟล์ KML") else 0.0)
        # the method, worked for the first peg (owner 30 Dec «ให้แสดงค่า วิธีการคำนวณ utm ไป google ทั้ง 2»)
        nm0, e0, n0, _la, _lo = geo[0]
        r.page(title, f"วิธีคำนวณแปลง UTM → ละติจูด/ลองจิจูด สำหรับ Google Earth และ Google Maps (ตัวอย่าง {nm0})")
        y = 28
        r.head(15, y, f"ตัวอย่างการคำนวณ: {nm0} (E {e0:,.3f} · N {n0:,.3f})")
        y += 9
        y += r.text(15, y, 180, 14, "สูตร Transverse Mercator ผกผันแบบอนุกรมครูเกอร์ (Karney 2011) ความแม่นระดับมิลลิเมตร "
                    "— ขั้นตอนเดียวกันใช้กับทุกหมุดในตารางหน้าก่อน", 3.0, wrap=True) + 3
        rows_ = [(a, b, c) for a, b, c in P.utm_steps(e0, n0, info.get("zone") or 47, info.get("datum") or "WGS84")]
        for a, b, c in rows_:
            if y > 262:
                r.page(title, "วิธีคำนวณแปลงพิกัด (ต่อ)")
                y = 30
            top = Qt.AlignLeft | Qt.AlignTop                     # set from the top of its box, line under line
            if a:
                y += r.text(15, y, 180, 30, a, 3.3, LP.NAVY, top, bold=True, wrap=True) + 0.8
            y += r.text(19, y, 176, 30, b, 3.0, LP.INK, top, wrap=True) + 0.6
            if c:
                y += r.text(19, y, 176, 30, "→ " + c, 3.0, LP.TEAL, top, wrap=True) + 0.6
            y += 1.6
        # the map sheet, worked from the parcel's centre (owner 30 Dec, the L7018 index)
        if y > 200:
            r.page(title, "วิธีหาระวางแผนที่ L7018")
            y = 30
        y += 4
        r.head(15, y, f"ระวางแผนที่ L7018 จากกลางแปลง ({lat0:.6f}, {lon0:.6f})")
        y += 9
        for a, b, c in P.sheet_steps(lat0, lon0):
            top = Qt.AlignLeft | Qt.AlignTop
            if a:
                y += r.text(15, y, 180, 30, a, 3.3, LP.NAVY, top, bold=True, wrap=True) + 0.8
            y += r.text(19, y, 176, 30, b, 3.0, LP.INK, top, wrap=True) + 0.6
            y += r.text(19, y, 176, 30, "→ " + c, 3.0, LP.TEAL, top, wrap=True) + 2.2
        y += r.text(15, y, 180, 20, "ที่มา: " + P.SOURCE_SHEETS, 2.8, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True)
    if zoning:
        r.page(title, "ข้อมูลผังเมืองและเขตคุ้มครองสิ่งแวดล้อม (เบื้องต้น)")
        y = 30
        for ln in zoning:
            y += r.text(15, y, 180, 12, ln, 3.2, wrap=True) + 1.8
            if y > 270:
                r.page(title, "ข้อมูลผังเมือง (ต่อ)")
                y = 30
    # every source the calculation used, in one place (owner 31 Dec «รวมทั้งแหล่งที่มาของการคำนวณ»)
    r.page(title, "แหล่งที่มาของการคำนวณ")
    y = 30
    top = Qt.AlignLeft | Qt.AlignTop
    for head, body in sources(res, info, bool(zoning)):
        if y > 255:
            r.page(title, "แหล่งที่มาของการคำนวณ (ต่อ)")
            y = 30
        y += r.text(15, y, 180, 10, head, 3.4, LP.NAVY, top, bold=True, wrap=True) + 0.8
        y += r.text(19, y, 176, 40, body, 3.0, LP.INK, top, wrap=True) + 3
    r.p.end()
    return r.toc


def scale_ratio(ground_per_mm: float) -> int:
    """The printed scale 1 : N of a picture drawn at ``ground_per_mm`` metres a millimetre, N to two significant
    figures (1 : 487 → 1 : 490, 1 : 12,345 → 1 : 12,000)."""
    n = ground_per_mm * 1000.0
    if n <= 0:
        return 0
    k = 10 ** max(0, int(math.floor(math.log10(n))) - 1)
    return int(round(n / k) * k)


def scale_words(n: int) -> str:
    """What 1 : N means, in words, with an example (owner 2 Jan «เพิ่มคำอธิบาย มาตราส่วน 1:630 หมายถึงอะไร»)."""
    m = n / 100.0
    real = f"{m:,.2f} ม." if m < 1000 else f"{m / 1000:,.2f} กม."
    ex = 5 * m
    ex_t = f"{ex:,.1f} ม." if ex < 1000 else f"{ex / 1000:,.2f} กม."
    return (f"มาตราส่วน 1 : {n:,} หมายถึง ระยะบนกระดาษ 1 ส่วน เท่ากับระยะจริงบนพื้นดิน {n:,} ส่วน — ระยะบนกระดาษ 1 ซม. "
            f"เท่ากับระยะจริง {n:,} ซม. ({real}) เช่น วัดบนกระดาษได้ 5 ซม. คือระยะจริงประมาณ {ex_t} "
            "(ใช้ได้เมื่อพิมพ์ A4 เต็ม 100 % — ย่อหรือขยายเวลาพิมพ์ให้ใช้แถบมาตราส่วนแทน)")


def satellite_page(r, res, info, title) -> None:
    """ภาพถ่ายดาวเทียมของแปลง (owner 2 Jan «เพิ่มเติมอีกแผ่น ให้มีภาพจริง เหมือน Google Earth»): the real picture fitted to the
    parcel (15 m round it, the sharpest zoom there is), the boundary, every peg with its name, the sides' lengths, north,
    a scale bar, and the pegs' E N and latitude / longitude — what the customer sees on Google Earth."""
    from PySide6.QtGui import QImage, QPen
    from core import wanic_sitemap as M
    geo = info["geo"]
    la_ = [g_[3] for g_ in geo]
    lo_ = [g_[4] for g_ in geo]
    lat0 = sum(la_) / len(la_)
    mlat = 15.0 / 111_320.0
    mlon = mlat / math.cos(math.radians(lat0))
    box_ = [(min(la_) - mlat, min(lo_) - mlon), (max(la_) + mlat, max(lo_) + mlon)]
    r.page(title, "ภาพถ่ายดาวเทียมของแปลง (ภาพจริง แบบ Google Earth)")
    bx, by, bw, bh = 12.0, 28.0, 186.0, 150.0
    view, got, have = None, {}, False
    for zmax in (20, 19, 18, 17):
        view = M.fit_view(box_, bw, bh, max_px=2400, margin=0, max_zoom=zmax)
        got = M.fetch_tiles(view, "esri", opener=info.get("opener"))
        blobs = list(got.values())
        blank = len(blobs) > 1 and len(set(blobs)) == 1 and len(blobs[0]) < 4000
        have = len(got) >= .6 * len(view.tiles()) and not blank
        if have or not got:
            break
    p = r.p
    p.save()
    p.setClipRect(r.r(bx, by, bw, bh))
    r.box(bx, by, bw, bh, QColor("#DDE3DD"))
    if have:
        img = QImage(math.ceil(view.w_px), math.ceil(view.h_px), QImage.Format_RGB32)
        img.fill(QColor("#DDE3DD"))
        q = QPainter(img)
        for (x, y_), data in got.items():
            t = QImage.fromData(data)
            if not t.isNull():
                q.drawImage(QPointF(*view.tile_offset(x, y_)), t)
        q.end()
        p.drawImage(r.r(bx, by, bw, bh), img)

    def at(la, lo):
        a, b = view.to_box(la, lo)
        return QPointF((bx + a) * r.mm, (by + bh - b) * r.mm)
    pts = [at(g_[3], g_[4]) for g_ in geo]
    p.setPen(QPen(QColor("#FFD23F"), .7 * r.mm))
    p.setBrush(QColor(255, 210, 63, 45))
    p.drawPolygon(QPolygonF(pts))
    # the sides' lengths at their middles, on a dark tag
    p.setFont(r.font(2.6, True))
    cx_ = sum(q.x() for q in pts) / len(pts)
    cy_ = sum(q.y() for q in pts) / len(pts)
    for i, sd in enumerate(res.get("sides") or []):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        m_ = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
        if math.hypot(b.x() - a.x(), b.y() - a.y()) < 22 * r.mm:          # a short side: its tag outside, off the pegs
            dx, dy = m_.x() - cx_, m_.y() - cy_
            d_ = math.hypot(dx, dy) or 1.0
            m_ = QPointF(m_.x() + dx / d_ * 5.5 * r.mm, m_.y() + dy / d_ * 5.5 * r.mm)
        t_ = f"{sd['len']:,.2f} ม."
        w_ = p.fontMetrics().horizontalAdvance(t_) + 0.8 * r.mm
        box = __import__("PySide6.QtCore", fromlist=["QRectF"]).QRectF(m_.x() - w_ / 2, m_.y() - 1.6 * r.mm, w_, 3.2 * r.mm)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRect(box)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(box, int(Qt.AlignCenter), t_)
    # the pegs and their names
    p.setFont(r.font(3.0, True))
    for (nm, *_r), q_ in zip(geo, pts):
        p.setPen(QPen(QColor("#C2412D"), .35 * r.mm))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(q_, 1.1 * r.mm, 1.1 * r.mm)
        p.setPen(QPen(QColor(0, 0, 0, 200), .9 * r.mm))
        p.drawText(QPointF(q_.x() + 1.6 * r.mm, q_.y() - 1.3 * r.mm), str(nm))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QPointF(q_.x() + 1.6 * r.mm, q_.y() - 1.3 * r.mm), str(nm))
    p.restore()
    r.box(bx, by, bw, bh, None, LP.INK, lw=.3)
    if not have:
        r.text(bx + 10, by + bh / 2 - 12, bw - 20, 24, "ไม่ได้ภาพถ่ายดาวเทียม (ไม่มีอินเทอร์เน็ตขณะสร้างรายงาน) — "
               "สร้างรายงานใหม่เมื่อต่ออินเทอร์เน็ต", 3.4, LP.GREY, MID_, wrap=True)
    nx, ny = bx + bw - 12, by + 6
    r.box(nx - 5, ny - 6, 10, 17, QColor(255, 255, 255, 210))
    r.p.setPen(Qt.NoPen)
    r.p.setBrush(LP.INK)
    r.p.drawPolygon(QPolygonF([r.at(nx, ny), r.at(nx - 3, ny + 9), r.at(nx, ny + 7), r.at(nx + 3, ny + 9)]))
    r.text(nx - 4, ny - 5.5, 8, 5, "N", 3.6, LP.INK, MID_, bold=True)
    gpm = view.ground_per_mm()
    bar = M.nice_bar(gpm, 50)
    L_ = bar / gpm
    # owner 2 Jan «เพิ่มเติมมาตราส่วนด้วย»: the printed scale as a ratio beside the bar (A4 at 100 %)
    sc_txt = f"มาตราส่วน 1 : {scale_ratio(gpm):,}"
    r.box(bx + 6, by + bh - 9, L_ + 40, 6.5, QColor(255, 255, 255, 220))
    r.box(bx + 8, by + bh - 5, L_, 1.4, LP.INK)
    r.text(bx + 8, by + bh - 9.2, L_, 4, f"{bar:,.0f} ม.", 2.8, LP.INK, MID_)
    r.text(bx + 10 + L_, by + bh - 8.6, 36, 5.5, sc_txt, 3.0, LP.INK, Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    y = by + bh + 2
    if have:
        y += r.text(bx, y, bw, 8, f"{M.SOURCES['esri'][2]} · ระดับซูม {view.z} ≈ {M.metres_per_px(lat0, view.z):.2f} ม. ต่อจุดภาพ · "
                    "ภาพถ่ายคนละวันกับการรังวัด ใช้ดูสภาพพื้นที่ ไม่ใช้วัดระยะ · เส้นเหลือง = แนวเขตตามพิกัดหมุด", 2.6,
                    LP.GREY, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 1.5
    y += r.text(bx, y, bw, 10, scale_words(scale_ratio(gpm)), 2.9, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 2
    rows = [(str(nm), f"{e:,.3f}", f"{n_:,.3f}", f"{la:.6f}", f"{lo:.6f}") for nm, e, n_, la, lo in geo]
    _rows(r, 20, y, (26, 36, 36, 36, 36), ("หมุด", "E (ม.)", "N (ม.)", "ละติจูด (°)", "ลองจิจูด (°)"), rows, title,
          "ภาพถ่ายดาวเทียมของแปลง (ต่อ)", 2.8, 5.4)


def vicinity(r, info: dict, title: str, radius: float = 2000.0) -> None:
    """แผนที่ที่ตั้งแปลงในรัศมี 2 กม. (owner 31 Dec «เพื่อให้รู้ว่าตำแหน่งที่ดินอยู่จุดไหน และจะเข้าไปได้อย่างไร หากมีเส้นทาง
    ลำธาร แม่น้ำ ให้ใส่ไปด้วย»): the street map (roads, streams, rivers with their names) of the parcel's
    surroundings, the 2 km circle, the parcel, the Department of Lands' 1:4,000 sheet frames, north and a scale bar;
    the way in is shown on the map and by the navigation link (no routing is guessed)."""
    from PySide6.QtGui import QImage, QPen
    from core import wanic_sitemap as M, wanic_survey as S
    geo = info["geo"]
    lat0, lon0 = P.centre_ll(geo)
    dlat = (radius * 1.1) / 111_320.0
    dlon = dlat / math.cos(math.radians(lat0))
    rtxt = f"{radius / 1000:g} กม." if radius >= 1000 else f"{radius:,.0f} ม."
    r.page(title, f"แผนที่ที่ตั้งแปลงและเส้นทางเข้าถึง — รัศมี {rtxt} จากกลางแปลง")
    bx, by, bw, bh = 15.0, 28.0, 180.0, 180.0
    # 50 m and 10 m: the satellite picture (the street map has nothing to show so close — «จะได้สมจริง»)
    src = "esri" if radius <= 50 else "esri_street"
    box_ = [(lat0 - dlat, lon0 - dlon), (lat0 + dlat, lon0 + dlon)]
    view, got, have = None, {}, False
    for zmax in ((20, 19, 18, 17) if src == "esri" else (M.MAX_ZOOM,)):
        view = M.fit_view(box_, bw, bh, max_px=2048, margin=0, max_zoom=zmax)
        got = M.fetch_tiles(view, src, opener=info.get("opener"))
        blobs = list(got.values())
        # «Map data not yet available»: the same small picture for every tile — try a zoom further out
        blank = len(blobs) > 1 and len(set(blobs)) == 1 and len(blobs[0]) < 4000
        have = len(got) >= .6 * len(view.tiles()) and not blank
        if have or not got:
            break
    p = r.p
    p.save()
    p.setClipRect(r.r(bx, by, bw, bh))
    r.box(bx, by, bw, bh, QColor("#EEF2EF"))
    if have:
        img = QImage(math.ceil(view.w_px), math.ceil(view.h_px), QImage.Format_RGB32)
        img.fill(QColor("#EEF2EF"))
        q = QPainter(img)
        for (x, y_), data in got.items():
            t = QImage.fromData(data)
            if not t.isNull():
                q.drawImage(QPointF(*view.tile_offset(x, y_)), t)
        q.end()
        if img.width() < 1200:                            # a close-up from coarse pixels: smooth, not blocks
            k = math.ceil(1200 / max(img.width(), 1))
            img = img.scaled(img.width() * k, img.height() * k, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        p.drawImage(r.r(bx, by, bw, bh), img)

    def at(la, lo):
        a, b = view.to_box(la, lo)
        return QPointF((bx + a) * r.mm, (by + bh - b) * r.mm)
    # the Department of Lands' 1:4,000 sheets under the circle, on Indian 1975 (dashed), with their numbers
    from core import wanic_mapping as MP
    sh = P.land_sheets(lat0, lon0)
    z = sh["zone"]
    seen = set()
    for i in range(-2, 3):
        for j in range(-2, 3):
            e0, n0 = sh["E0"] + 2000 * i, sh["N0"] + 2000 * j
            if abs(e0 + 1000 - sh["ind_E"]) > radius + 1000 or abs(n0 + 1000 - sh["ind_N"]) > radius + 1000:
                continue
            ring = []
            for e, n in ((e0, n0), (e0 + 2000, n0), (e0 + 2000, n0 + 2000), (e0, n0 + 2000)):
                la, lo = S.from_utm(e, n, z, "Indian 1975")
                wl, wo, _h = S.indian75_to_wgs84(la, lo)
                ring.append(at(wl, wo))
            p.setPen(QPen(QColor("#7A4FA0"), .35 * r.mm, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF(ring))
            no = MP.land_sheet(e0 + 1, n0 + 1, z)["no"]
            if no not in seen:
                seen.add(no)
                c = ring[3]
                p.setPen(QColor("#7A4FA0"))
                p.setFont(r.font(2.6, True))
                p.drawText(QPointF(c.x() + 1.2 * r.mm, c.y() + 3.4 * r.mm), P.sheet_label(no))
    # the circle
    ctr = at(lat0, lon0)
    edge = at(lat0 + radius / 111_320.0, lon0)
    rad = abs(ctr.y() - edge.y())
    p.setPen(QPen(QColor("#C2412D"), .45 * r.mm, Qt.DashLine))
    p.drawEllipse(ctr, rad, rad)
    # the radius written on the picture (owner 31 Dec «รัศมีรูปภาพให้ใส่เข้าไปในรายงานด้วย»): a line from the middle to
    # the circle, north-east, with «รัศมี …» on a white tag
    import math as _m
    tip = QPointF(ctr.x() + rad * _m.cos(_m.radians(-35)), ctr.y() + rad * _m.sin(_m.radians(-35)))
    p.setPen(QPen(QColor("#C2412D"), .35 * r.mm))
    p.drawLine(ctr, tip)
    mid = QPointF((ctr.x() + tip.x()) / 2, (ctr.y() + tip.y()) / 2)
    p.setFont(r.font(3.0, True))
    tag = f"รัศมี {rtxt}"
    fm = __import__("PySide6.QtGui", fromlist=["QFontMetricsF"]).QFontMetricsF(p.font())
    tw, th = fm.horizontalAdvance(tag) + 1.6 * r.mm, fm.height() + .6 * r.mm
    p.setPen(QPen(QColor("#C2412D"), .25 * r.mm))
    p.setBrush(QColor(255, 255, 255, 235))
    from PySide6.QtCore import QRectF as _R
    box = _R(mid.x() - tw / 2, mid.y() - th - .8 * r.mm, tw, th)
    p.drawRoundedRect(box, .8 * r.mm, .8 * r.mm)
    p.setPen(QColor("#C2412D"))
    p.drawText(box, int(Qt.AlignCenter), tag)
    p.setBrush(Qt.NoBrush)
    # the parcel (drawn to scale, and a marker since it is small at this scale)
    p.setPen(QPen(QColor("#FFD23F") if src == "esri" else QColor("#C2412D"), .5 * r.mm))
    p.setBrush(Qt.NoBrush if src == "esri" else QColor(194, 65, 45, 110))   # the ground shows on the picture
    p.drawPolygon(QPolygonF([at(la, lo) for _n, _e, _n2, la, lo in geo]))
    p.setBrush(Qt.NoBrush)
    if radius > 500:                                     # small at this scale: a marker as well
        p.setPen(QPen(QColor("#C2412D"), .6 * r.mm))
        p.drawEllipse(ctr, 2.6 * r.mm, 2.6 * r.mm)
        p.setFont(r.font(3.2, True))
        p.drawText(QPointF(ctr.x() + 3.6 * r.mm, ctr.y() - 2.6 * r.mm), "ที่ดินแปลงนี้")
    else:                                                # the pegs and their names
        p.setFont(r.font(2.6, True))
        for nm, _e, _n, la, lo in geo:
            q_ = at(la, lo)
            p.setPen(QPen(QColor("#C2412D"), .3 * r.mm))
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(q_, .9 * r.mm, .9 * r.mm)
            p.setPen(QColor("#FFFFFF") if src == "esri" else QColor("#7A1F12"))
            p.drawText(QPointF(q_.x() + 1.3 * r.mm, q_.y() - 1.0 * r.mm), str(nm))
        p.setBrush(Qt.NoBrush)
    p.restore()
    r.box(bx, by, bw, bh, None, LP.INK, lw=.3)
    if not have:
        r.text(bx + 10, by + bh / 2 - 12, bw - 20, 24, "ไม่ได้ภาพแผนที่ถนน (ไม่มีอินเทอร์เน็ตขณะสร้างรายงาน) — แสดงเฉพาะ"
               "แปลง วงรัศมี และกรอบระวาง · สร้างรายงานใหม่เมื่อต่ออินเทอร์เน็ต", 3.4, LP.GREY, MID_, wrap=True)
    # north and the scale bar
    nx, ny = bx + bw - 12, by + 6
    r.p.setPen(Qt.NoPen)
    r.p.setBrush(LP.INK)
    r.p.drawPolygon(QPolygonF([r.at(nx, ny), r.at(nx - 3, ny + 9), r.at(nx, ny + 7), r.at(nx + 3, ny + 9)]))
    r.text(nx - 4, ny - 5.5, 8, 5, "N", 3.6, LP.INK, MID_, bold=True)
    gpm = view.ground_per_mm()
    bar = M.nice_bar(gpm, 50)
    L_ = bar / gpm
    r.box(bx + 6, by + bh - 9, L_ + 40, 6.5, QColor(255, 255, 255, 220))
    r.box(bx + 8, by + bh - 5, L_, 1.4, LP.INK)
    r.text(bx + 8, by + bh - 9.2, L_, 4, f"{bar:,.0f} ม." if bar < 1000 else f"{bar / 1000:g} กม.", 2.8, LP.INK, MID_)
    r.text(bx + 10 + L_, by + bh - 8.6, 36, 5.5, f"มาตราส่วน 1 : {scale_ratio(gpm):,}", 3.0, LP.INK,
           Qt.AlignLeft | Qt.AlignVCenter, bold=True)
    y = by + bh + 2
    if have and src == "esri":
        y += r.text(bx, y, bw, 5, f"ภาพถ่ายดาวเทียมระดับซูม {view.z} — ประมาณ {M.metres_per_px(lat0, view.z):.2f} ม. ต่อจุดภาพ "
                    "(ภาพที่ละเอียดที่สุดที่มีในพื้นที่นี้ · ถ่ายคนละวันกับการรังวัด)"
                    + (" — ที่รัศมีนี้ 1 จุดภาพกว้างเท่ากับ "
                       f"{M.metres_per_px(lat0, view.z) / view.ground_per_mm() * 1:.1f} มม. บนกระดาษ ภาพจึงไม่คม: "
                       "ใช้ดูสภาพพื้นที่ ไม่ใช้วัดระยะ" if radius <= 10 else ""), 2.6, LP.GREY,
                    Qt.AlignLeft | Qt.AlignTop, wrap=True) + 0.5
    r.text(bx, y, bw, 5, ("" if not have else M.SOURCES[src][2] + " · ") +
           f"เส้นประแดง: รัศมี {rtxt} · เส้นประม่วง: กรอบระวาง UTM 1:4,000 ของกรมที่ดิน (Indian 1975)", 2.6, LP.GREY,
           Qt.AlignLeft | Qt.AlignTop, wrap=True)
    y += 9
    y += r.text(bx, y, bw, 10, scale_words(scale_ratio(gpm)), 2.8, LP.INK, Qt.AlignLeft | Qt.AlignTop, wrap=True) + 2
    if radius < 2000:
        return
    r.head(15, y, "การเดินทางเข้าถึงแปลง")
    y += 9
    nav = f"https://www.google.com/maps/dir/?api=1&destination={lat0:.6f},{lon0:.6f}"
    for ln in (f"กลางแปลง: {P.latlon_dms(lat0, 'N', 'S')} {P.latlon_dms(lon0, 'E', 'W')} ({lat0:.6f}, {lon0:.6f})",
               "เส้นทางเข้า: ดูถนน ลำธาร และแม่น้ำบนแผนที่ด้านบน แล้วใช้ลิงก์นำทาง (Google Maps คำนวณเส้นทางจากตำแหน่งปัจจุบัน"
               "ของผู้ใช้) — ทางเข้าที่ดินที่ไม่ได้อยู่บนแผนที่ (ทางส่วนบุคคล ภาระจำยอม) ต้องตรวจในพื้นที่และในโฉนด",
               f"ลิงก์นำทาง: {nav}",
               *sh["text"]):
        y += r.text(15, y, 180, 14, ln, 3.0, wrap=True) + 1.4


def sources(res: dict, info: dict, zoning: bool = False) -> list:
    """(what, where it comes from) for every figure in the report."""
    out = [("เนื้อที่จากพิกัด", "สูตรพื้นที่รูปหลายเหลี่ยมจากพิกัด (Shoelace / Gauss): A = ½ |Σ (Eᵢ Nᵢ₊₁ − Eᵢ₊₁ Nᵢ)| · "
            "1 ไร่ = 4 งาน = 400 ตารางวา = 1,600 ตร.ม. (1 ตารางวา = 4 ตร.ม.)"),
           ("ระยะ อะซิมุท แบริ่ง", "ระยะ = √(ΔE² + ΔN²) · อะซิมุท = atan2(ΔE, ΔN) วัดตามเข็มนาฬิกาจากทิศเหนือกริด · แบริ่ง = "
            "มุมจากทิศเหนือหรือใต้ไม่เกิน 90°"),
           ("การปิดวงรอบและการปรับแก้", f"{res.get('method_th', '')}: ผลรวมมุมภายใน (n − 2) × 180° · กฎเข็มทิศ (Bowditch) "
            "และกฎทรานซิต (Ghilani, C. D. & Wolf, P. R., Elementary Surveying: An Introduction to Geomatics)"),
           ("เกณฑ์ชั้นงาน", P.SOURCE_ORDERS),
           ("ค่ายอมให้ของระยะด้านและเนื้อที่", P.SOURCE_DOL)]
    if res.get("tie"):
        out.append(("การผูกพิกัดจริง", "หมุดที่รู้พิกัด 1 หมุด: เลื่อนทั้งรูป · 2 หมุด: เลื่อน หมุน และย่อ/ขยาย "
                    "(การแปลงคล้าย Helmert 4 พารามิเตอร์)"))
    loc = (info.get("doc") or {}).get("located")
    if loc:
        out.append(("ตำแหน่งแปลง", P.SOURCE_LOCATE))
    if info.get("geo"):
        out.append(("UTM ↔ ละติจูด/ลองจิจูด", "Transverse Mercator อนุกรมครูเกอร์ (Karney, C. F. F., 2011, Transverse "
                    "Mercator with an accuracy of a few nanometers, J. Geodesy 85: 475–485) · ทรงรี WGS 84 และ Everest 1830 "
                    "(Indian 1975) · ย้ายพื้นหลักฐาน Indian 1975 → WGS 84 ด้วยค่าย้าย 3 พารามิเตอร์ของกรมแผนที่ทหาร (เทียบ กมร. 102-2551)"))
        out.append(("ระวางแผนที่", P.SOURCE_SHEETS + " · ระวาง UTM 1:4,000 ของกรมที่ดิน: คู่มือการใช้งาน GIS สำหรับการบริหาร"
                    "จัดการที่ดิน กรมที่ดิน พ.ศ. 2564 ข้อ 2.1.2 · แผ่นย่อย 1:2,000 1:1,000 1:500 ตามระเบียบสร้างระวาง พ.ศ. 2547 "
                    "ภาคผนวก ข รูปที่ 3 · ย้ายพื้นหลักฐาน WGS 84 → Indian 1975 ด้วยค่าย้ายของกรมแผนที่ทหาร"))
        out.append(("แผนที่ที่ตั้งแปลง", "แผนที่ถนนและทางน้ำ Esri World Street Map (ภาพแผนที่ Web Mercator) · วงรัศมี 2 กม. จากกลางแปลง"
                    " · เส้นทางนำทางคำนวณโดย Google Maps ขณะเปิดลิงก์"))
    if zoning:
        out.append(("ผังเมืองและเขตคุ้มครองสิ่งแวดล้อม", "ประกาศกระทรวงมหาดไทย / กฎกระทรวงผังเมืองรวม และประกาศกระทรวง"
                    "ทรัพยากรธรรมชาติและสิ่งแวดล้อม ตามที่ระบุในหน้าผังเมือง (อ้างอิงเล่ม ตอน หน้า ราชกิจจานุเบกษา และข้อ) · "
                    "ยืนยันกับสำนักงานโยธาธิการและผังเมืองจังหวัดก่อนยื่นขออนุญาต"))
    out.append(("หมายเหตุ", "รายงานนี้คำนวณจากค่าที่อ่านหรือป้อนในโปรแกรม — ตัวเลขที่อ่านด้วย OCR ต้องตรวจกับเอกสารจริงทุกครั้ง "
                "และการรังวัดเพื่อออกหรือแก้ไขเอกสารสิทธิ์ต้องทำโดยเจ้าพนักงานที่ดินหรือช่างรังวัดเอกชนที่ได้รับอนุญาต"))
    return out
