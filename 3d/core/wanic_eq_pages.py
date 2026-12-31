# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The calc book's earthquake pages: the ductile frame's detailing (:mod:`core.wanic_eq_rc`) and the
whole-building checks (:mod:`core.wanic_eq_global`)."""
from __future__ import annotations

ROWS = 24                       # table rows on one page
W = [44, 64, 258, 24]           # ชิ้นส่วน · ตำแหน่ง · รายการตรวจ · ผล


def _res(ok):
    from core.wanic_calc_book import GREEN, RED
    return ("ผ่าน", GREEN) if ok else ("ไม่ผ่าน", RED)


def _paged(bk, title, tag, head, body, widths, notes=()):
    """``body`` over as many pages as it needs, the head on each, the notes under the last."""
    if not body:
        return
    for k in range(0, len(body), ROWS):
        bk.page(title + (f" ({k // ROWS + 1})" if len(body) > ROWS else ""), tag)
        y = bk.table(10, 36, widths, [head] + body[k:k + ROWS], 8.0, left=True)
    for i, ln in enumerate(notes):
        bk.text(12, y + 4 + i * 6.5, 260, 6, ln, 5.2)


def frame_pages(bk, rep):
    """IMF / SMF — beams, columns, joints."""
    if not rep or not (rep.get("beams") or rep.get("columns") or rep.get("joints")):
        return
    nm = {"rc_imf": "IMF", "rc_smf": "SMF"}.get(rep["system"], rep["system"])
    head = ("ชิ้นส่วน", "ตำแหน่ง", "รายการตรวจ (ACI 318-19 บทที่ 18)", "ผล")
    for key, what, tag in (("beams", "คาน", "EqBeam"), ("columns", "เสา", "EqCol"), ("joints", "จุดต่อคาน-เสา", "EqJoint")):
        body = []
        for r in rep.get(key) or []:
            for i, (ok, t) in enumerate(r["checks"]):
                body.append((r["mark"] if i == 0 else "", r["where"] if i == 0 else "", t, _res(ok)))
        notes = ()
        if key == "joints":
            notes = ("Vcol ≈ ΣM ของคานที่จุดต่อ (T·0.9d) ÷ ความสูงชั้น · Aj = ความลึกเสาตามแนวคาน × ความกว้างประสิทธิผล "
                     "min(bc, bw + hc) (18.8.4.3)",
                     "γ (MPa): เสาต่อเนื่อง 1.7 (คานครบ 4 ด้าน) · 1.25 (3 ด้านหรือ 2 ด้านตรงข้าม) · 1.0 (อื่น ๆ); "
                     "เสาไม่ต่อเนื่อง 1.25 · 1.0 · 0.7")
        elif key == "beams":
            notes = ("wu = 1.2D + 1.0L ของช่วงคาน · ระยะปลอกช่วงปลายและความยาว = ตามแบบขยายและตารางเหล็ก (wanic_rc.end_stirrups)",)
        _paged(bk, f"โครงข้อแข็ง {nm} — {what}", tag, head, body, W, notes)


def building_pages(bk, rep):
    """Soft storey, torsion, the separation, the diaphragm and the infill walls."""
    if not rep:
        return
    head = ("หัวข้อ", "ชั้น / ทิศ", "ค่าที่ได้ และเกณฑ์", "ผล")
    body = []
    for s in rep.get("soft") or []:
        r1 = f"Ki/Ki+1 {s['ratio_up']:.2f}" if s["ratio_up"] is not None else "ชั้นบนสุด"
        r2 = f" · Ki/เฉลี่ย 3 ชั้นบน {s['ratio_avg']:.2f}" if s["ratio_avg"] is not None else ""
        t = f"{r1}{r2} (เกณฑ์ ≥ 0.70 / 0.80; รุนแรง < 0.60 / 0.70)" + (f" — {s['kind']}" if s["kind"] else "")
        if s.get("exempt"):
            t += f" · {s['exempt']}"
        body.append(("ชั้นอ่อน (ตาราง 12.3-2)", f"ชั้น {s['storey']} · {s['dir']}", t, _res(s["ok"])))
    for t_ in rep.get("torsion") or []:
        body.append(("การบิด (ตาราง 12.3-1)", f"ชั้น {t_['storey']} · {t_['dir']}",
                     f"เยื้องศูนย์ e = |CM − CR| + 5 % = {t_['e']:.2f} ม. · δmax/δavg = {t_['ratio']:.2f} (≤ 1.2; รุนแรง > 1.4)"
                     f" · Ax = {t_['Ax']:.2f}" + (f" — {t_['kind']}" if t_["kind"] else ""), _res(t_["ok"])))
    gap = rep.get("gap") or {}
    for d_, dm in gap.items():
        body.append(("ระยะห่างอาคาร (12.12.3)", f"ยอดอาคาร · {d_}",
                     f"δM = Cd·δmax/Ie = {dm * 100:.1f} ซม. — ห่างแนวเขตที่ดิน ≥ {dm * 100:.1f} ซม. · ห่างอาคารข้างเคียง "
                     f"≥ √(δM1² + δM2²)", ("กำหนด", _res(True)[1])))
    _paged(bk, "ชั้นอ่อน การบิด ระยะห่างอาคาร", "EqIrreg", head, body, [52, 40, 274, 24],
           ("ความแข็งชั้น Ki = Vi/Δi จากการโยกตัวยืดหยุ่นของโครงข้อแข็ง · ความแข็งเสา 12EI/h³ · พื้นแข็งเกร็ง",
            "มยผ. 1301/1302-61: การบิด (1ก)/(1ข) ใช้ได้โดยขยายแรงบิดโดยบังเอิญ Ax (ข้อ 3.5.3) · ประเภท ง: จุดต่อไดอะแฟรม × 1.25 "
            "(ข้อ 2.4.3 (4)) · ประเภท ง สูงเกิน 2 ชั้น: วิธีแรงสถิตเทียบเท่าไม่อนุญาต (ตาราง 2.7-1)"))
    body = []
    for dp in rep.get("diaphragm") or []:
        body.append((f"ระดับ {dp['level']}", dp["dir"],
                     f"Fpx {dp['Fpx']:,.0f} กก. ({dp['lo']:,.0f}–{dp['hi']:,.0f}) · ช่วง {dp['span']:.2f} ม. ลึก {dp['depth']:.2f} ม. · "
                     f"คอร์ด T {dp['chord']:,.0f} ≤ {dp['chord_cap']:,.0f} กก. · เฉือน {dp['v']:,.0f} ≤ φVn {dp['v_cap']:,.0f} กก./ม. "
                     f"(พื้นหนา {dp['t'] * 100:.0f} ซม.)", _res(dp["ok"])))
    _paged(bk, "พื้นถ่ายแรง (Diaphragm)", "EqDiaph",
           ("ระดับ", "ทิศ", "Fpx · คอร์ด · เฉือน", "ผล"), body, [30, 20, 316, 24],
           ("Fpx = ΣFi/Σwi·wpx ไม่น้อยกว่า 0.2SDS·Ie·wpx ไม่เกิน 0.4SDS·Ie·wpx · พื้นเป็นคานลึกระหว่างแนวโครง M = w·s²/8",
            "คอร์ด T = M/ลึก รับด้วยเหล็กบน+ล่างของคานขอบ (φ 0.9) · φVn = 0.75·t·(0.17√fc′ + ρt·fy) ต่อเมตร"))
    body = []
    for w in rep.get("infill") or []:
        q = (f"q arching {w['q']:,.1f} กก./ตร.ม." if w["q"] else "h/t เกิน 20 ไม่นับ arching")
        body.append((f"ชั้น {w['floor']}", ("ภายนอก" if w["exterior"] else "ภายใน") + f" · {w['name']}",
                     f"ช่วง {w['span']:.2f} ม. หนา {w['t'] * 100:.1f} ซม. h/t {w['ht']:.1f} · Fp {w['Fp']:,.1f} กก./ตร.ม. "
                     f"(Rp {w['Rp']:g}) · {q}"
                     + (" · เอ็นทับหลังกลางผนังที่ระดับ " + ", ".join(f"{z:.2f}" for z in w["bands"]) + " ม. (ตามแบบและ BOQ)"
                        if w.get("bands") else "")
                     + ("" if w["ok"] else f" · ต้องมีเสาเอ็น/ทับหลังให้ช่องผนังไม่เกิน {w['s_max']:.2f} ม.")
                     , _res(w["ok"])))
    _paged(bk, "ผนังก่อ แรงตั้งฉากผนัง", "EqInfill",
           ("ชั้น", "ผนัง", "แรงและกำลังรับ", "ผล"), body, [24, 70, 272, 24],
           ("ASCE 7-16 13.3 · FEMA 356 7.5.3.2 — Fp = 0.4·ap·SDS·Wp·(1 + 2z/h)/(Rp/Ip) · 0.3SDS·Ip·Wp ≤ Fp ≤ 1.6SDS·Ip·Wp · ap 1.0 · Rp 2.5 ภายนอก / 1.5 ภายใน "
            f"(ตาราง 13.5-1) · SDS {rep.get('SDS', 0):.3f}",
            "q = 0.7·f′m·λ2/(h/t) ผนังชิดโครงทั้ง 4 ด้าน · λ2 ตาราง 7-11 (h/t 5–20) · f′m ค่าล่างตาราง 7-1 "
            "(สภาพพอใช้ 600 psi = 4.1 MPa) เว้นแต่มีผลทดสอบ"))
