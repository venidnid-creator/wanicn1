# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เครื่องมือคำนวณงานต้านแผ่นดินไหวแยกชิ้น (ผู้ใช้กรอกขนาดและแรง หรือนำเข้าแรงจาก ETABS/CSV):

* ``wall``      กำแพงรับแรงเฉือน — ACI 318-19 18.10 (เหล็กขั้นต่ำ 2 ชั้นตะแกรง, Vn = Acv(αc√fc′ + ρt fy)
                ≤ 0.66 Acv√fc′, P-M ของหน้าตัดกำแพง, ขอบเขตเสริมพิเศษ 18.10.6.2 / 18.10.6.3);
* ``coupling``  คานเชื่อมกำแพง — 18.10.7 (ln/h, เหล็กทแยง Vn = 2Avd·fy·sinα ≤ 0.83√fc′·Acw, ≥ 4 เส้นต่อกลุ่ม,
                ปลอกทั้งหน้าตัด 18.10.7.4(d));
* ``frp_col``   เสริมกำลังเสาด้วยแผ่น FRP โอบรัด — ACI 440.2R-17 บทที่ 12;
* ``frp_beam``  เสริมกำลังเฉือนคานด้วย FRP — ACI 440.2R-17 บทที่ 11;
* ``jacket``    ปลอกเหล็กหุ้มเสากลม เพิ่มกำลังเฉือน — Priestley, Seible & Calvi (1996) Vsj = (π/2)·tj·fyj·D·cotθ;
* ``lrb``       แผ่นยางรองฐานแกนตะกั่ว — ASCE 7-22 บทที่ 17 (วิธีแรงสถิตเทียบเท่า, ทำซ้ำหา DM);
* ``endplate``  รอยต่อเพลทปลายคานยื่น 4 สลัก (4E) — AISC Design Guide 4 / 16, AISC 360-16 J3;
* ``brace``     ค้ำยันเหล็ก SCBF — AISC 341-16 F2 + AISC 360-16 E3.

Each ``run_*`` returns ``{"title", "lines": [str], "checks": [(ok, str)], "ok"}``; :data:`TOOLS` names the
inputs (key, label, unit, default) for the dialog. Defaults are only a starting example to edit.
"""
from __future__ import annotations

import csv
import io
import math

KSC = 0.0980665          # ksc → MPa
TON = 9806.65            # ton → N
G = 9806.65              # mm/s²


def _r(title, lines, checks):
    return {"title": title, "lines": lines, "checks": checks, "ok": all(o for o, _ in checks)}


def section_Mn_c(b, h, layers, fc, fy, P=0.0):
    """(Mn N·mm, c mm, εt) of b × h bent about the axis across b (compression at y = h), P + compression."""
    beta = 0.85 if fc <= 28 else max(0.65, 0.85 - 0.05 * (fc - 28) / 7)
    Es = 200000.0

    def forces(c):
        a = min(beta * c, h)
        Cc = 0.85 * fc * a * b
        F, M = Cc, Cc * (h / 2 - a / 2)
        for y, As in layers:
            dd = h - y
            fs = max(-fy, min(fy, 0.003 * (c - dd) / c * Es))
            if dd < a:
                fs -= 0.85 * fc
            F += fs * As
            M += fs * As * (h / 2 - dd)
        return F, M

    lo, hi = 1e-3, 5.0 * h
    for _ in range(90):
        c = (lo + hi) / 2
        if forces(c)[0] > P:
            hi = c
        else:
            lo = c
    c = (lo + hi) / 2
    dt = h - min(y for y, _A in layers)
    return max(forces(c)[1], 0.0), c, 0.003 * (dt - c) / c


def phi_of(et, ey=0.002):
    """ACI 318-19 Table 21.2.2 (tied)."""
    if et >= ey + 0.003:
        return 0.90
    if et <= ey:
        return 0.65
    return 0.65 + 0.25 * (et - ey) / 0.003


# ---------------------------------------------------------------- shear wall

def run_wall(v):
    lw, tw = v["lw"] * 10, v["tw"] * 10                       # mm
    hw = v["hw"] * 1000
    fc, fy = v["fc"] * KSC, v["fy"] * KSC
    Pu, Mu, Vu = v["Pu"] * TON, v["Mu"] * TON * 1000, v["Vu"] * TON
    nl = 2 if v["curtains"] >= 2 else 1
    Al = nl * math.pi * v["dl"] ** 2 / 4                      # vertical bars per spacing
    At = nl * math.pi * v["dt"] ** 2 / 4
    rl = Al / (tw * v["sl"] * 10)
    rt = At / (tw * v["st"] * 10)
    Acv = lw * tw
    sq = math.sqrt(fc)
    r = hw / lw
    ac = 0.25 if r <= 1.5 else 0.17 if r >= 2.0 else 0.25 - (0.25 - 0.17) * (r - 1.5) / 0.5
    Vn = min(Acv * (ac * sq + rt * fy), 0.66 * Acv * sq)
    phiV = 0.75 * Vn
    ch = []
    if Vu > 0.083 * sq * Acv:
        ch.append((rl >= 0.0025 - 1e-9 and rt >= 0.0025 - 1e-9,
                   f"ρl {rl * 100:.3f} %, ρt {rt * 100:.3f} % ≥ 0.25 % (18.10.2.1)"))
    else:
        ch.append((rl >= 0.0012 - 1e-9 and rt >= 0.0020 - 1e-9,
                   f"Vu ≤ 0.083√fc′Acv: ρl {rl * 100:.3f} % ≥ 0.12 %, ρt {rt * 100:.3f} % ≥ 0.20 % (11.6)"))
    if Vu > 0.17 * sq * Acv or r >= 2.0:
        ch.append((nl >= 2, f"ต้องใช้เหล็ก 2 ชั้นตะแกรง (Vu > 0.17√fc′Acv หรือ hw/lw ≥ 2) (18.10.2.2)"))
    ch.append((v["sl"] <= 45 and v["st"] <= 45, f"ระยะเหล็ก {v['sl']:g} / {v['st']:g} ซม. ≤ 45 ซม. (18.10.2.1)"))
    if r <= 2.0:
        ch.append((rl >= rt - 1e-9, f"hw/lw {r:.2f} ≤ 2: ρl ≥ ρt (18.10.4.3)"))
    ch.append((phiV >= Vu - 1e-6, f"φVn = 0.75·Acv·(αc√fc′ + ρt·fy) = 0.75·{Acv / 100:.0f} ซม.²·({ac:.3f}·{sq:.2f} + "
                                  f"{rt:.4f}·{fy:.0f}) = {phiV / TON:.2f} ตัน ≥ Vu {Vu / TON:.2f} ตัน (18.10.4.1)"))
    # flexure + axial: the vertical bars as layers every sl along lw
    ns = max(int(lw // (v["sl"] * 10)), 1)
    layers = [(50 + k * (lw - 100) / ns, Al) for k in range(ns + 1)]
    Mn, c, et = section_Mn_c(tw, lw, layers, fc, fy, Pu)
    phi = phi_of(et, fy / 200000.0)
    ch.append((phi * Mn >= Mu - 1e-6, f"φMn = {phi:.2f}·{Mn / TON / 1000:.2f} = {phi * Mn / TON / 1000:.2f} ตัน-ม. ≥ Mu "
                                      f"{Mu / TON / 1000:.2f} ตัน-ม. ที่ Pu {Pu / TON:.1f} ตัน (c = {c / 10:.1f} ซม.)"))
    # boundary elements
    du = v.get("du", 0.0) * 10
    if du > 0 and r >= 2.0:
        ratio = max(1.5 * du / hw, 0.005)
        climit = lw / (600 * ratio)
        need = c >= climit
        ch.append((True, f"c {c / 10:.1f} ซม. {'≥' if need else '<'} lw/(600·1.5δu/hw) = {climit / 10:.1f} ซม. → "
                         + ("ต้องมีขอบเขตเสริมพิเศษ (18.10.6.2)" if need else "ไม่ต้องมีขอบเขตเสริมพิเศษ (18.10.6.2)")))
    else:
        Ag, Ig = lw * tw, tw * lw ** 3 / 12
        sig = Pu / Ag + Mu * (lw / 2) / Ig
        need = sig > 0.2 * fc
        ch.append((True, f"σ = Pu/Ag + Mu·y/Ig = {sig / KSC:.1f} ksc {'>' if need else '≤'} 0.2fc′ = {0.2 * v['fc']:.1f} ksc → "
                         + ("ต้องมีขอบเขตเสริมพิเศษ (18.10.6.3)" if need else "ไม่ต้องมีขอบเขตเสริมพิเศษ (18.10.6.3)")))
    lines = [f"กำแพง lw {v['lw']:g} × tw {v['tw']:g} ซม. สูง hw {v['hw']:g} ม. (hw/lw {r:.2f}) · fc′ {v['fc']:g} ksc · fy {v['fy']:g} ksc",
             f"เหล็กแนวตั้ง {nl} × Ø{v['dl']:g}@{v['sl']:g} ซม. · แนวนอน {nl} × Ø{v['dt']:g}@{v['st']:g} ซม."]
    return _r("กำแพงรับแรงเฉือน (ACI 318-19 18.10)", lines, ch)


# ---------------------------------------------------------------- coupling beam

def run_coupling(v):
    bw, h = v["bw"] * 10, v["h"] * 10
    ln = v["ln"] * 1000
    fc, fy, fyt = v["fc"] * KSC, v["fy"] * KSC, v["fyt"] * KSC
    Vu = v["Vu"] * TON
    Acw = bw * h
    sq = math.sqrt(fc)
    r = ln / h
    ch = []
    lines = [f"คานเชื่อม {v['bw']:g} × {v['h']:g} ซม. ช่วง ln {v['ln']:g} ม. (ln/h {r:.2f}) · Vu {v['Vu']:g} ตัน"]
    if r >= 4.0:
        ch.append((True, "ln/h ≥ 4: ออกแบบเป็นคานโครงข้อแข็งพิเศษ (18.6) — ใช้โมดูลคาน (18.10.7.1)"))
        return _r("คานเชื่อมกำแพง (ACI 318-19 18.10.7)", lines, ch)
    diag_need = r < 2.0 and Vu > 0.33 * sq * Acw
    ch.append((True, f"{'ต้องใช้' if diag_need else 'เลือกใช้'}เหล็กทแยง: ln/h {r:.2f} "
                     f"{'< 2 และ' if r < 2 else '≥ 2 หรือ'} Vu {'>' if Vu > 0.33 * sq * Acw else '≤'} 0.33√fc′·Acw = "
                     f"{0.33 * sq * Acw / TON:.2f} ตัน (18.10.7.2–18.10.7.3)"))
    n, db = int(v["n"]), v["db"]
    Avd = n * math.pi * db ** 2 / 4
    dg = v["dg"] * 10                                       # face to the group's centre
    alpha = math.atan((h - 2 * dg) / ln)
    Vn = min(2 * Avd * fy * math.sin(alpha), 0.83 * sq * Acw)
    phiV = 0.85 * Vn
    ch.append((n >= 4, f"เหล็กทแยงกลุ่มละ {n} ≥ 4 เส้น (18.10.7.4a)"))
    ch.append((phiV >= Vu - 1e-6, f"φVn = 0.85·2·Avd·fy·sinα = 0.85·2·{Avd:.0f}·{fy:.0f}·sin{math.degrees(alpha):.1f}° "
                                  f"(≤ 0.83√fc′Acw) = {phiV / TON:.2f} ตัน ≥ Vu {Vu / TON:.2f} ตัน (18.10.7.4)"))
    # full-section confinement 18.10.7.4(d): Ash and its spacing
    cover = 40.0
    bc = bw - 2 * cover
    Ach = (bw - 2 * cover) * (h - 2 * cover)
    s_max = min(6 * db, 150.0)
    s = v["s"] * 10
    need = max(0.09 * s * bc * fc / fyt, 0.3 * s * bc * (Acw / Ach - 1) * fc / fyt)
    Ash = 2 * math.pi * v["dh"] ** 2 / 4
    ch.append((s <= s_max + 0.5, f"ปลอกทั้งหน้าตัด @{v['s']:g} ≤ min(6db, 15 ซม.) = {s_max / 10:.1f} ซม. (18.10.7.4d)"))
    ch.append((Ash >= need - 1e-6, f"Ash {Ash:.0f} ≥ {need:.0f} มม.² (2 ขา Ø{v['dh']:g}, 18.7.5.4 ผ่าน 18.10.7.4d)"))
    ch.append((alpha >= math.radians(15) - 1e-9, f"มุมเหล็กทแยง {math.degrees(alpha):.1f}° — เส้นทแยงต้องฝังเข้ากำแพง ≥ 1.25ld"))
    return _r("คานเชื่อมกำแพง (ACI 318-19 18.10.7)", lines, ch)


# ---------------------------------------------------------------- FRP column (ACI 440.2R-17 ch. 12)

def run_frp_col(v):
    b, h, rc = v["b"] * 10, v["h"] * 10, v["rc"] * 10
    fc = v["fc"] * KSC
    fy = v["fy"] * KSC
    Ast = v["nb"] * math.pi * v["db"] ** 2 / 4
    Ag = b * h if not v["round"] else math.pi * b ** 2 / 4
    rho = Ast / Ag
    CE = v["CE"]
    efu = CE * v["efu"] / 100.0
    Ef = v["Ef"] * 1000.0
    n, tf = int(v["n"]), v["tf"]
    efe = 0.55 * efu                                    # κε 0.55
    if v["round"]:
        D, ka, kb = b, 1.0, 1.0
        shape = f"เสากลม D {v['b']:g} ซม."
    else:
        D = math.sqrt(b ** 2 + h ** 2)
        AeAc = (1 - ((b / h) * (h - 2 * rc) ** 2 + (h / b) * (b - 2 * rc) ** 2) / (3 * Ag) - rho) / (1 - rho)
        ka = AeAc * (b / h) ** 2 if b <= h else AeAc * (h / b) ** 2
        kb = AeAc * (h / b) ** 0.5 if b <= h else AeAc * (b / h) ** 0.5
        shape = f"เสา {v['b']:g} × {v['h']:g} ซม. มุมโค้ง r {v['rc']:g} ซม."
    fl = 2 * Ef * n * tf * efe / D
    fcc = fc + 0.95 * 3.3 * ka * fl
    ecu = min(0.002 * (1.50 + 12 * kb * (fl / fc) * (efe / 0.002) ** 0.45), 0.01)
    Pu = v["Pu"] * TON
    phiPn0 = 0.8 * 0.65 * (0.85 * fc * (Ag - Ast) + fy * Ast)
    phiPn = 0.8 * 0.65 * (0.85 * fcc * (Ag - Ast) + fy * Ast)
    ch = [(fl / fc >= 0.08 - 1e-9, f"fl/f′c = {fl:.2f}/{fc:.2f} = {fl / fc:.3f} ≥ 0.08 (12.1)"),
          (phiPn >= Pu - 1e-6, f"φPn = 0.8·0.65·[0.85f′cc(Ag − Ast) + fy·Ast] = {phiPn / TON:.1f} ตัน ≥ Pu {Pu / TON:.1f} ตัน "
                               f"(เดิม {phiPn0 / TON:.1f} ตัน)")]
    if not v["round"]:
        ch.append((max(b, h) / min(b, h) <= 2.0 and max(b, h) <= 900, f"หน้าตัด b/h ≤ 2 และด้านยาว ≤ 90 ซม. (12.1)"))
        ch.append((rc >= 13.0, f"รัศมีมุม {v['rc']:g} ซม. ≥ 1.3 ซม. (14.2)"))
    lines = [shape + f" · fc′ {v['fc']:g} ksc · เหล็กยืน {int(v['nb'])}-Ø{v['db']:g} มม.",
             f"FRP {n} ชั้น × {tf:g} มม. · Ef {v['Ef']:g} GPa · εfu* {v['efu']:g} % · CE {CE:g} → εfe = 0.55·εfu = {efe:.4f}",
             f"fl = 2Ef·n·tf·εfe/D = {fl:.2f} MPa · κa {ka:.3f} · f′cc = f′c + ψf·3.3·κa·fl = {fcc:.2f} MPa "
             f"({fcc / KSC:.0f} ksc) · εccu = {ecu:.4f} (≤ 0.01)"]
    return _r("เสริมกำลังเสาด้วย FRP โอบรัด (ACI 440.2R-17 บทที่ 12)", lines, ch)


# ---------------------------------------------------------------- FRP beam shear (ACI 440.2R-17 ch. 11)

def run_frp_beam(v):
    bw, d = v["bw"] * 10, v["d"] * 10
    fc, fyt = v["fc"] * KSC, v["fyt"] * KSC
    Vu = v["Vu"] * TON
    sq = math.sqrt(fc)
    Vc = 0.17 * sq * bw * d
    Vs = 2 * math.pi * v["ds"] ** 2 / 4 * fyt * d / (v["s"] * 10) if v["s"] > 0 else 0.0
    n, tf = int(v["n"]), v["tf"]
    Ef = v["Ef"] * 1000.0
    efu = v["CE"] * v["efu"] / 100.0
    dfv = v["dfv"] * 10
    wf, sf = v["wf"] * 10, v["sf"] * 10
    full = int(v["scheme"]) == 1
    if full:
        efe = min(0.004, 0.75 * efu)
        psi = 0.95
        how = "หุ้มรอบ (εfe = 0.004 ≤ 0.75εfu, ψf 0.95)"
    else:
        Le = 23300 / (n * tf * Ef) ** 0.58
        k1 = (fc / 27) ** (2 / 3)
        k2 = max((dfv - Le) / dfv, 0.0)
        kv = min(k1 * k2 * Le / (11900 * efu), 0.75)
        efe = min(kv * efu, 0.004)
        psi = 0.85
        how = f"หุ้มรูปตัวยู (Le {Le:.0f} มม. · k1 {k1:.2f} · k2 {k2:.2f} · κv {kv:.3f} · ψf 0.85)"
    Afv = 2 * n * tf * wf
    Vf = Afv * efe * Ef * dfv / sf
    cap = 0.66 * sq * bw * d
    add = min(Vs + psi * Vf, cap)
    phiV = 0.75 * (Vc + add)
    ch = [(phiV >= Vu - 1e-6, f"φVn = 0.75·(Vc + Vs + ψf·Vf) = 0.75·({Vc / TON:.2f} + {Vs / TON:.2f} + {psi:.2f}·{Vf / TON:.2f}) "
                              f"= {phiV / TON:.2f} ตัน ≥ Vu {Vu / TON:.2f} ตัน (11.4)"),
          (Vs + psi * Vf <= cap + 1e-6, f"Vs + Vf {(Vs + psi * Vf) / TON:.2f} ≤ 0.66√fc′·bw·d = {cap / TON:.2f} ตัน (11.4.4)"),
          (sf <= (dfv / 4 + wf) + 1e-6 or full, f"ระยะแถบ sf {v['sf']:g} ≤ wf + d/4 = {(wf + dfv / 4) / 10:.1f} ซม.")]
    lines = [f"คาน bw {v['bw']:g} ซม. d {v['d']:g} ซม. · fc′ {v['fc']:g} ksc · ปลอกเดิม Ø{v['ds']:g}@{v['s']:g} ซม.",
             f"FRP {n} ชั้น × {tf:g} มม. แถบกว้าง {v['wf']:g} ซม. @{v['sf']:g} ซม. ลึก dfv {v['dfv']:g} ซม. — {how}",
             f"Vf = Afv·εfe·Ef·dfv/sf = {Afv:.0f}·{efe:.4f}·{Ef:.0f}·{dfv:.0f}/{sf:.0f} = {Vf / TON:.2f} ตัน"]
    return _r("เสริมกำลังเฉือนคานด้วย FRP (ACI 440.2R-17 บทที่ 11)", lines, ch)


# ---------------------------------------------------------------- steel jacket

def run_jacket(v):
    D = v["D"] * 10
    tj, fyj = v["tj"], v["fyj"] * KSC
    th = math.radians(35.0)
    Vsj = math.pi / 2 * tj * fyj * D / math.tan(th)
    Vold = v["Vold"] * TON
    Vu = v["Vu"] * TON
    phiV = 0.85 * (Vold + Vsj)
    gap = v["gap"]
    ch = [(phiV >= Vu - 1e-6, f"φ(V เดิม + Vsj) = 0.85·({Vold / TON:.2f} + {Vsj / TON:.2f}) = {phiV / TON:.2f} ตัน ≥ Vu {Vu / TON:.2f} ตัน"),
          (5 <= gap <= 50, f"เว้นช่องปลายปลอก {gap:g} มม. (25–50 มม. ไม่ให้ปลอกรับแรงอัดตามแกน)")]
    lines = [f"เสากลม D {v['D']:g} ซม. · ปลอกเหล็กหนา {tj:g} มม. fy {v['fyj']:g} ksc · θ 35°",
             f"Vsj = (π/2)·tj·fyj·D·cotθ = {Vsj / TON:.2f} ตัน (Priestley, Seible & Calvi 1996 สมการ 7.40) · "
             "อัดน้ำปูนไม่หดตัวในช่องว่างระหว่างปลอกกับเสา"]
    return _r("ปลอกเหล็กหุ้มเสา (Steel Jacket) — กำลังเฉือน", lines, ch)


# ---------------------------------------------------------------- lead rubber bearing (ASCE 7-22 ch. 17)

BM = ((2, 0.8), (5, 1.0), (10, 1.2), (20, 1.5), (30, 1.7), (40, 1.9), (50, 2.0))      # ASCE 7-22 ตาราง 17.5-1


def damping_BM(beta_pct: float) -> float:
    if beta_pct <= BM[0][0]:
        return BM[0][1]
    for (a, fa), (b, fb) in zip(BM, BM[1:]):
        if beta_pct <= b:
            return fa + (fb - fa) * (beta_pct - a) / (b - a)
    return BM[-1][1]


def run_lrb(v):
    W = v["W"] * TON
    N = int(v["N"])
    Db, dL = v["Db"] * 10, v["dL"] * 10
    Tr, tr = v["Tr"] * 10, v["tr"] * 10
    Gr = v["G"] * KSC
    sy = v["sy"] * KSC
    Ar = math.pi * (Db ** 2 - dL ** 2) / 4
    Kd = Gr * Ar / Tr
    Qd = sy * math.pi * dL ** 2 / 4
    Ku = 10 * Kd
    Dy = Qd / (Ku - Kd)
    SM1 = v["SM1"]
    D = 100.0
    for _ in range(60):
        Keff = Kd + Qd / D
        TM = 2 * math.pi * math.sqrt(W / (N * Keff * G))
        beta = 2 * Qd * (D - Dy) / (math.pi * Keff * D ** 2) if D > Dy else 0.0
        Bm = damping_BM(beta * 100)
        Dn = G * SM1 * TM / (4 * math.pi ** 2 * Bm)
        if abs(Dn - D) < 0.01:
            D = Dn
            break
        D = 0.5 * D + 0.5 * Dn
    Keff = Kd + Qd / D
    Vb = N * Keff * D
    RI = min(3 / 8 * v["R"], 2.0)
    Vs = Vb / RI
    b_, d_ = v["Bx"] * 1000, v["By"] * 1000
    e = 0.05 * max(b_, d_)
    DTM = max(D * (1 + (max(b_, d_) / 2) * 12 * e / (b_ ** 2 + d_ ** 2)), 1.15 * D)
    gam = D / Tr
    S1 = (Db - dL) / (4 * tr)
    ch = [(gam <= v["gam"] + 1e-9, f"ความเครียดเฉือน γ = DM/Tr = {D:.0f}/{Tr:.0f} = {gam:.2f} ≤ {v['gam']:g}"),
          (S1 >= 10, f"Shape factor S1 = (D − dL)/(4tr) = {S1:.1f} ≥ 10 (แผ่นยางรับแรงอัดได้ดี)"),
          (True, f"ช่องว่างรอบอาคาร (moat) ≥ DTM = {DTM / 10:.1f} ซม. (ASCE 7-22 17.5.3.3, PT = 1, ≥ 1.15DM)")]
    lines = [f"น้ำหนัก W {v['W']:g} ตัน · {N} ตัว · ยาง D {v['Db']:g} ซม. แกนตะกั่ว {v['dL']:g} ซม. · ยางรวม Tr {v['Tr']:g} ซม. "
             f"(ชั้นละ {v['tr']:g} ซม.) · G {v['G']:g} ksc · σy ตะกั่ว {v['sy']:g} ksc · SM1 {SM1:g}g",
             f"Kd = G·A/Tr = {Kd:.0f} N/mm · Qd = σy·AL = {Qd / TON:.2f} ตัน · Dy = {Dy:.1f} มม. (Ku = 10Kd)",
             f"ทำซ้ำ: Keff {Keff:.0f} N/mm/ตัว · TM {TM:.2f} วินาที · βM {beta * 100:.1f} % · BM {Bm:.2f} · "
             f"DM = g·SM1·TM/(4π²BM) = {D / 10:.1f} ซม.",
             f"Vb = ΣKeff·DM = {Vb / TON:.1f} ตัน ({Vb / W * 100:.1f} %W) · โครงเหนือฐาน Vs = Vb/RI = {Vs / TON:.1f} ตัน (RI {RI:.2f})"]
    return _r("แผ่นยางรองฐานแยกแผ่นดินไหว LRB (ASCE 7-22 บทที่ 17)", lines, ch)


# ---------------------------------------------------------------- extended end plate 4E

BOLTS = {1: ("A325 / F1852", 620.0, 372.0), 2: ("A490 / F2280", 780.0, 469.0)}     # Fnt, Fnv (เกลียวอยู่ในระนาบเฉือน) MPa


def run_endplate(v):
    d, tf, bf = v["d"], v["tf"], v["bf"]
    bp, tp, g = v["bp"], v["tp"], v["g"]
    pf = v["pf"]
    db = v["db"]
    name, Fnt, Fnv = BOLTS.get(int(v["grade"]), BOLTS[1])
    Fyp = v["Fyp"] * KSC
    Mu, Vu = v["Mu"] * TON * 1000, v["Vu"] * TON
    h0 = d - tf / 2 + pf
    h1 = d - 1.5 * tf - pf
    Ab = math.pi * db ** 2 / 4
    Pt = Fnt * Ab
    phiMnp = 0.75 * 2 * Pt * (h0 + h1)
    s = 0.5 * math.sqrt(bp * g)
    pfi = min(pf, s)
    Yp = bp / 2 * (h1 * (1 / pfi + 1 / s) + h0 * (1 / pf) - 0.5) + 2 / g * (h1 * (pfi + s))
    phiMpl = 0.9 * Fyp * tp ** 2 * Yp
    nb = int(v["nv"])
    phiV = 0.75 * nb * Fnv * Ab
    ch = [(phiMnp >= Mu - 1e-6, f"สลักรับแรงดึง φMnp = 0.75·2Pt(h0 + h1) = {phiMnp / TON / 1000:.2f} ตัน-ม. ≥ Mu {Mu / TON / 1000:.2f} ตัน-ม."),
          (phiMpl >= Mu - 1e-6, f"เพลทครากแนวเส้น φMpl = 0.9·Fyp·tp²·Yp = {phiMpl / TON / 1000:.2f} ตัน-ม. ≥ Mu (Yp {Yp:.0f} มม.)"),
          (phiV >= Vu - 1e-6, f"สลักรับแรงเฉือน φRn = 0.75·{nb}·Fnv·Ab = {phiV / TON:.2f} ตัน ≥ Vu {Vu / TON:.2f} ตัน (J3.6)"),
          (bp <= bf + 25 + 1e-9, f"ความกว้างเพลท bp {bp:g} ≤ bf + 25 = {bf + 25:g} มม."),
          (pf >= db + 12.7 - 1e-9, f"ระยะ pf {pf:g} ≥ db + 12.7 มม. (ช่องขันประแจ)")]
    lines = [f"คาน d {d:g} · tf {tf:g} · bf {bf:g} มม. · เพลท {bp:g} × {tp:g} มม. Fy {v['Fyp']:g} ksc · gauge g {g:g} · pf {pf:g} มม.",
             f"สลัก {name} Ø{db:g} มม. · Pt = Fnt·Ab = {Pt / TON:.2f} ตัน/ตัว · h0 {h0:.0f} · h1 {h1:.0f} มม. · s = ½√(bp·g) = {s:.0f} มม."]
    return _r("รอยต่อเพลทปลายคานยื่น 4 สลัก (4E) — AISC DG 4/16", lines, ch)


# ---------------------------------------------------------------- SCBF brace

def run_brace(v):
    B_, t = v["B"], v["t"]
    L = v["L"] * 1000
    K = v["K"]
    Fy = v["Fy"] * KSC
    Ry = v["Ry"]
    E = 200000.0
    Ag = B_ ** 2 - (B_ - 2 * t) ** 2
    I = (B_ ** 4 - (B_ - 2 * t) ** 4) / 12
    r = math.sqrt(I / Ag)
    kl = K * L / r
    def fcr(fy):
        Fe = math.pi ** 2 * E / kl ** 2
        return (0.658 ** (fy / Fe)) * fy if kl <= 4.71 * math.sqrt(E / fy) else 0.877 * Fe
    phiPc = 0.9 * fcr(Fy) * Ag
    phiPt = 0.9 * Fy * Ag
    Pu = v["Pu"] * TON
    bt = (B_ - 3 * t) / t
    lim = 0.55 * math.sqrt(E / (Ry * Fy))
    Tex = Ry * Fy * Ag
    Cex = min(Ry * Fy * Ag, 1.14 * fcr(Ry * Fy) * Ag)
    ch = [(kl <= 200, f"KL/r = {kl:.0f} ≤ 200 (F2.5b)"),
          (bt <= lim, f"b/t = {bt:.1f} ≤ 0.55√(E/RyFy) = {lim:.1f} (เกณฑ์เหนียวสูงของผนังท่อเหลี่ยม AISC 341 ตาราง D1.1 — ใช้ค่าที่เข้มกว่า)"),
          (phiPc >= Pu - 1e-6, f"φPn อัด = 0.9·Fcr·Ag = {phiPc / TON:.2f} ตัน ≥ Pu {Pu / TON:.2f} ตัน (AISC 360 E3)"),
          (phiPt >= Pu - 1e-6, f"φPn ดึง = 0.9·Fy·Ag = {phiPt / TON:.2f} ตัน ≥ Pu")]
    lines = [f"ท่อเหลี่ยม □{B_:g}×{B_:g}×{t:g} มม. ยาว {v['L']:g} ม. K {K:g} · Fy {v['Fy']:g} ksc · Ry {Ry:g} · Ag {Ag:.0f} มม.² r {r:.1f} มม.",
             f"แรงคาดหวังสำหรับออกแบบรอยต่อและคาน (F2.3, F2.6c): ดึง Ry·Fy·Ag = {Tex / TON:.1f} ตัน · อัด min(RyFyAg, "
             f"1.14Fcre·Ag) = {Cex / TON:.1f} ตัน · หลังโก่งเดาะ 0.3 × {Cex / TON:.1f} = {0.3 * Cex / TON:.1f} ตัน"]
    return _r("ค้ำยันเหล็ก SCBF (AISC 341-16 F2)", lines, ch)


# ---------------------------------------------------------------- ETABS / CSV envelope

ALIASES = {"story": ("story", "storey", "ชั้น"), "label": ("label", "frame", "unique name", "uniquename", "element", "pier", "spandrel", "member"),
           "P": ("p",), "V2": ("v2", "vu"), "V3": ("v3",), "T": ("t", "torsion"), "M2": ("m2",), "M3": ("m3", "mu")}


def envelope(text: str) -> list:
    """Rows of an ETABS «Element Forces» table saved as CSV (or any CSV with Story / Label and P V2 V3 T M2
    M3 columns): one row per (story, label) with the largest |value| of each force over every load case
    and station, sign kept. A unit row under the head (``tonf``, ``tonf-m`` …) is skipped."""
    rows = list(csv.reader(io.StringIO(text)))
    head_i = None
    for i, r in enumerate(rows[:20]):
        low = [c.strip().lower() for c in r]
        if any(x in low for x in ("p", "m3", "v2")):
            head_i = i
            break
    if head_i is None:
        return []
    head = [c.strip().lower() for c in rows[head_i]]
    col = {}
    for key, names in ALIASES.items():
        for j, h in enumerate(head):
            if h in names and key not in col:
                col[key] = j
    out = {}
    for r in rows[head_i + 1:]:
        if not r or len(r) < len(head) // 2:
            continue
        def num(k):
            try:
                return float(r[col[k]])
            except (KeyError, ValueError, IndexError):
                return None
        vals = {k: num(k) for k in ("P", "V2", "V3", "T", "M2", "M3")}
        if all(x is None for x in vals.values()):
            continue                                  # the unit row
        key = (r[col["story"]].strip() if "story" in col else "", r[col["label"]].strip() if "label" in col else "")
        cur = out.setdefault(key, {"story": key[0], "label": key[1]})
        for k, x in vals.items():
            if x is not None and abs(x) > abs(cur.get(k, 0.0) or 0.0):
                cur[k] = x
    return list(out.values())


TOOLS = {
    "wall": ("กำแพงรับแรงเฉือน (Shear Wall)", run_wall, [
        ("lw", "ความยาวกำแพง lw", "ซม.", 300), ("tw", "ความหนา tw", "ซม.", 20), ("hw", "ความสูงกำแพงทั้งหมด hw", "ม.", 12),
        ("fc", "fc′", "ksc", 280), ("fy", "fy", "ksc", 4000), ("curtains", "จำนวนชั้นตะแกรง", "ชั้น", 2),
        ("dl", "เหล็กแนวตั้ง Ø", "มม.", 12), ("sl", "ระยะเหล็กแนวตั้ง", "ซม.", 20),
        ("dt", "เหล็กแนวนอน Ø", "มม.", 12), ("st", "ระยะเหล็กแนวนอน", "ซม.", 20),
        ("Pu", "Pu", "ตัน", 120), ("Mu", "Mu", "ตัน-ม.", 150), ("Vu", "Vu", "ตัน", 60),
        ("du", "การเคลื่อนที่ยอด δu (0 = ใช้วิธีหน่วยแรง)", "ซม.", 0)]),
    "coupling": ("คานเชื่อมกำแพง (Coupling Beam)", run_coupling, [
        ("bw", "ความกว้าง bw", "ซม.", 40), ("h", "ความลึก h", "ซม.", 80), ("ln", "ช่วงสุทธิ ln", "ม.", 1.6),
        ("fc", "fc′", "ksc", 280), ("fy", "fy เหล็กทแยง", "ksc", 4000), ("fyt", "fy ปลอก", "ksc", 4000),
        ("Vu", "Vu", "ตัน", 110), ("n", "เหล็กทแยงต่อกลุ่ม", "เส้น", 8), ("db", "Ø เหล็กทแยง", "มม.", 25),
        ("dg", "ระยะผิวคานถึงศูนย์กลางกลุ่ม", "ซม.", 12), ("dh", "Ø ปลอก", "มม.", 12), ("s", "ระยะปลอก", "ซม.", 10)]),
    "frp_col": ("เสริมกำลังเสา FRP โอบรัด", run_frp_col, [
        ("round", "เสากลม (1) / เหลี่ยม (0)", "", 0), ("b", "กว้าง b (หรือ D)", "ซม.", 40), ("h", "ลึก h", "ซม.", 40),
        ("rc", "รัศมีลบมุม", "ซม.", 2.5), ("fc", "fc′ เดิม", "ksc", 210), ("fy", "fy", "ksc", 4000),
        ("nb", "จำนวนเหล็กยืน", "เส้น", 8), ("db", "Ø เหล็กยืน", "มม.", 20), ("n", "จำนวนชั้น FRP", "ชั้น", 3),
        ("tf", "ความหนา FRP ต่อชั้น", "มม.", 0.167), ("Ef", "Ef", "GPa", 230), ("efu", "εfu* (ผู้ผลิต)", "%", 1.6),
        ("CE", "CE สภาพแวดล้อม", "", 0.95), ("Pu", "Pu ที่ต้องการ", "ตัน", 300)]),
    "frp_beam": ("เสริมกำลังเฉือนคาน FRP", run_frp_beam, [
        ("bw", "กว้าง bw", "ซม.", 30), ("d", "ความลึกประสิทธิผล d", "ซม.", 55), ("fc", "fc′", "ksc", 210),
        ("fyt", "fy ปลอกเดิม", "ksc", 2400), ("ds", "Ø ปลอกเดิม", "มม.", 9), ("s", "ระยะปลอกเดิม", "ซม.", 20),
        ("scheme", "หุ้มรอบ (1) / ตัวยู (0)", "", 0), ("n", "ชั้น FRP", "ชั้น", 1), ("tf", "หนาต่อชั้น", "มม.", 0.167),
        ("Ef", "Ef", "GPa", 230), ("efu", "εfu*", "%", 1.6), ("CE", "CE", "", 0.95),
        ("dfv", "ความลึก FRP dfv", "ซม.", 45), ("wf", "กว้างแถบ wf", "ซม.", 10), ("sf", "ระยะแถบ sf", "ซม.", 20),
        ("Vu", "Vu", "ตัน", 25)]),
    "jacket": ("ปลอกเหล็กหุ้มเสากลม", run_jacket, [
        ("D", "เส้นผ่านศูนย์กลางเสา", "ซม.", 60), ("tj", "ความหนาปลอก", "มม.", 6), ("fyj", "fy ปลอก", "ksc", 2400),
        ("Vold", "กำลังเฉือนเดิม Vn", "ตัน", 20), ("Vu", "Vu", "ตัน", 60), ("gap", "ช่องว่างปลายปลอก", "มม.", 40)]),
    "lrb": ("แผ่นยางรองฐาน LRB (Base Isolator)", run_lrb, [
        ("W", "น้ำหนักอาคาร W", "ตัน", 2400), ("N", "จำนวนตัว", "ตัว", 16), ("Db", "เส้นผ่านศูนย์กลางยาง", "ซม.", 75),
        ("dL", "แกนตะกั่ว", "ซม.", 16), ("Tr", "ความหนายางรวม", "ซม.", 18), ("tr", "ความหนายางต่อชั้น", "ซม.", 1.2),
        ("G", "G ยาง", "ksc", 4.0), ("sy", "σy ตะกั่ว", "ksc", 102), ("SM1", "SM1", "g", 0.48),
        ("R", "R โครงเหนือฐาน", "", 3), ("gam", "γ ยอมให้", "", 2.5), ("Bx", "กว้างอาคาร", "ม.", 24), ("By", "ยาวอาคาร", "ม.", 36)]),
    "endplate": ("รอยต่อเพลทปลาย 4E (End Plate)", run_endplate, [
        ("d", "ความลึกคาน d", "มม.", 400), ("tf", "ปีก tf", "มม.", 13), ("bf", "ปีก bf", "มม.", 200),
        ("bp", "กว้างเพลท bp", "มม.", 220), ("tp", "หนาเพลท tp", "มม.", 25), ("g", "gauge g", "มม.", 120),
        ("pf", "ระยะ pf", "มม.", 50), ("db", "Ø สลัก", "มม.", 22), ("grade", "สลัก A325 (1) / A490 (2)", "", 1),
        ("nv", "สลักรับแรงเฉือน", "ตัว", 4), ("Fyp", "Fy เพลท", "ksc", 2500), ("Mu", "Mu", "ตัน-ม.", 20), ("Vu", "Vu", "ตัน", 15)]),
    "brace": ("ค้ำยันเหล็ก SCBF", run_brace, [
        ("B", "ท่อเหลี่ยม B", "มม.", 150), ("t", "ความหนา t", "มม.", 9), ("L", "ความยาว", "ม.", 4.5), ("K", "K", "", 1.0),
        ("Fy", "Fy", "ksc", 3200), ("Ry", "Ry", "", 1.4), ("Pu", "Pu", "ตัน", 60)]),
}


def run(key: str, values: dict) -> dict:
    name, fn, spec = TOOLS[key]
    v = {k: float(values.get(k, dflt)) for k, _l, _u, dflt in spec}
    return fn(v)


def defaults(key: str) -> dict:
    return {k: dflt for k, _l, _u, dflt in TOOLS[key][2]}
