# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""AASHTO Guide for Design of Pavement Structures 1993 (ค5, owner 3 Dec «ไม่ยกเลิกงาน 5 งานถนน ให้คุณทำไปก่อน»)
— a check beside the AI 1970 / Road Note 29 design, written from the guide's equations (not copied).

* Flexible:  log10 W18 = ZR·S0 + 9.36·log10(SN+1) − 0.20 + log10(ΔPSI/2.7)/(0.40 + 1094/(SN+1)^5.19)
                         + 2.32·log10(MR) − 8.07     (MR psi; MR = 1500·CBR)
  layers:    SN = a1·D1 + a2·D2·m2 + a3·D3·m3 (inches), each layer over the one below (the guide's layered
             method: SN1 over the base modulus, SN2 over the subbase, SN3 over the subgrade).
* Rigid:     log10 W18 = ZR·S0 + 7.35·log10(D+1) − 0.06 + log10(ΔPSI/3.0)/(1 + 1.624e7/(D+1)^8.46)
                         + (4.22 − 0.32·pt)·log10[S′c·Cd·(D^0.75 − 1.132) / (215.63·J·(D^0.75 − 18.42/(Ec/k)^0.25))]

Checked against the guide's own examples (flexible: W18 5×10⁶, R 95 %, S0 0.35, MR 5000, ΔPSI 1.9 → SN 5.0;
rigid: k 72, Ec 5×10⁶, S′c 650, J 3.2, Cd 1.0, S0 0.29, R 95 %, ΔPSI 1.7, W18 5.1×10⁶ → D 9.7 in., the chart read as 10).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

IN = 2.54                                   # cm per inch
ZR = {50: 0.0, 60: -0.253, 70: -0.524, 75: -0.674, 80: -0.841, 85: -1.037, 90: -1.282, 95: -1.645,
      98: -2.054, 99: -2.327, 99.9: -3.090}


def z_of(reliability: float) -> float:
    keys = sorted(ZR)
    r = min(max(float(reliability), keys[0]), keys[-1])
    for a, b in zip(keys, keys[1:]):
        if a <= r <= b:
            return ZR[a] + (ZR[b] - ZR[a]) * (r - a) / (b - a)
    return ZR[keys[-1]]


def mr_of_cbr(cbr: float) -> float:
    """Resilient modulus (psi) of a fine soil from its CBR (the guide's 1500·CBR)."""
    return 1500.0 * max(0.5, float(cbr))


# ---- flexible -------------------------------------------------------------------------------
def log_w18_flexible(sn, mr, zr, s0, dpsi):
    return (zr * s0 + 9.36 * math.log10(sn + 1) - 0.20
            + math.log10(dpsi / (4.2 - 1.5)) / (0.40 + 1094.0 / (sn + 1) ** 5.19)
            + 2.32 * math.log10(mr) - 8.07)


def sn_required(w18, mr, reliability=90, s0=0.45, dpsi=1.7) -> float:
    zr = z_of(reliability)
    target = math.log10(max(1.0, w18))
    lo, hi = 0.1, 20.0
    for _ in range(80):
        m = (lo + hi) / 2
        if log_w18_flexible(m, mr, zr, s0, dpsi) < target:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


@dataclass
class FlexInput:
    w18: float                     # design ESAL (18-kip) in the design lane
    cbr: float                     # subgrade CBR %
    reliability: float = 90.0
    s0: float = 0.45
    p0: float = 4.2
    pt: float = 2.5
    a1: float = 0.44               # asphalt concrete
    a2: float = 0.14               # crushed rock base
    a3: float = 0.11               # granular subbase
    m2: float = 1.0
    m3: float = 1.0
    e_base: float = 30000.0        # psi, the base's modulus (a2 0.14)
    e_subbase: float = 15000.0     # psi, the subbase's modulus (a3 0.11)
    min_ac_cm: float = 5.0
    min_base_cm: float = 15.0


@dataclass
class FlexResult:
    inp: FlexInput
    sn1: float
    sn2: float
    sn3: float
    layers: list = field(default_factory=list)        # (name, cm, a, m, SN)

    @property
    def sn_provided(self) -> float:
        return sum(s for *_r, s in self.layers)

    def ok(self) -> bool:
        return self.sn_provided >= self.sn3 - 1e-6


def _up(cm, step=2.5):
    return math.ceil(cm / step - 1e-9) * step


def design_flexible(i: FlexInput) -> FlexResult:
    dpsi = i.p0 - i.pt
    args = (i.reliability, i.s0, dpsi)
    sn1 = sn_required(i.w18, i.e_base, *args)
    sn2 = sn_required(i.w18, i.e_subbase, *args)
    sn3 = sn_required(i.w18, mr_of_cbr(i.cbr), *args)
    d1 = max(i.min_ac_cm, _up(sn1 / i.a1 * IN))
    s1 = i.a1 * d1 / IN
    d2 = max(i.min_base_cm, _up(max(0.0, sn2 - s1) / (i.a2 * i.m2) * IN, 5.0))
    s2 = i.a2 * i.m2 * d2 / IN
    d3 = _up(max(0.0, sn3 - s1 - s2) / (i.a3 * i.m3) * IN, 5.0)
    s3 = i.a3 * i.m3 * d3 / IN
    layers = [("ผิวทางแอสฟัลต์คอนกรีต (AC)", d1, i.a1, 1.0, s1), ("พื้นทางหินคลุก", d2, i.a2, i.m2, s2)]
    if d3 > 0:
        layers.append(("รองพื้นทางวัสดุมวลรวม", d3, i.a3, i.m3, s3))
    return FlexResult(i, sn1, sn2, sn3, layers)


# ---- rigid ----------------------------------------------------------------------------------
def log_w18_rigid(d, k, ec, sc, j, cd, zr, s0, dpsi, pt):
    a = d ** 0.75
    inner = sc * cd * (a - 1.132) / (215.63 * j * (a - 18.42 / (ec / k) ** 0.25))
    return (zr * s0 + 7.35 * math.log10(d + 1) - 0.06
            + math.log10(dpsi / 3.0) / (1 + 1.624e7 / (d + 1) ** 8.46)
            + (4.22 - 0.32 * pt) * math.log10(max(inner, 1e-9)))


def d_required(w18, k, ec, sc, j=3.2, cd=1.0, reliability=90, s0=0.35, p0=4.5, pt=2.5) -> float:
    """Slab thickness (inches)."""
    zr = z_of(reliability)
    target = math.log10(max(1.0, w18))
    lo, hi = 4.0, 25.0
    for _ in range(80):
        m = (lo + hi) / 2
        if log_w18_rigid(m, k, ec, sc, j, cd, zr, s0, p0 - pt, pt) < target:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


@dataclass
class RigidInput:
    w18: float
    cbr: float
    reliability: float = 90.0
    s0: float = 0.35
    p0: float = 4.5
    pt: float = 2.5
    fc_ksc: float = 320.0          # concrete cylinder strength, ksc (Ec from it)
    sc_ksc: float = 45.0           # modulus of rupture S′c, ksc
    j: float = 3.2                 # load transfer: 3.2 dowelled, no tied shoulder; 2.8 tied shoulder
    cd: float = 1.0
    k_pci: float = 0.0             # 0: from the CBR (MR/19.4)


@dataclass
class RigidResult:
    inp: RigidInput
    k: float
    ec: float
    d_in: float

    @property
    def d_cm(self) -> float:
        return self.d_in * IN

    @property
    def slab_cm(self) -> float:
        return _up(self.d_cm, 1.0)


KSC_PSI = 14.2233


def design_rigid(i: RigidInput) -> RigidResult:
    k = i.k_pci or mr_of_cbr(i.cbr) / 19.4
    ec = 57000.0 * math.sqrt(i.fc_ksc * KSC_PSI)
    d = d_required(i.w18, k, ec, i.sc_ksc * KSC_PSI, i.j, i.cd, i.reliability, i.s0, i.p0, i.pt)
    return RigidResult(i, k, ec, d)


# ---- the sheet ------------------------------------------------------------------------------
def report(flex: FlexResult | None = None, rigid: RigidResult | None = None, project: str = "",
           compare: list | None = None) -> str:
    from core import wanic_pavement as V
    h = V._CSS + V._head("รายการคำนวณตรวจเทียบ AASHTO 1993", project)
    if flex is not None:
        i = flex.inp
        h += ("<h3>ถนนลาดยาง (Flexible Pavement)</h3><table class='t'>"
              f"<tr><td>ปริมาณเพลามาตรฐาน W18</td><td>{i.w18:,.0f} ESAL</td></tr>"
              f"<tr><td>ความเชื่อมั่น R / ZR / S0</td><td>{i.reliability:g} % / {z_of(i.reliability):.3f} / {i.s0:g}</td></tr>"
              f"<tr><td>ΔPSI = p0 − pt</td><td>{i.p0:g} − {i.pt:g} = {i.p0 - i.pt:.1f}</td></tr>"
              f"<tr><td>CBR ดินคันทาง → MR</td><td>{i.cbr:g} % → {mr_of_cbr(i.cbr):,.0f} psi</td></tr>"
              f"<tr><td>SN ที่ต้องการ (เหนือพื้นทาง / รองพื้นทาง / ดินคันทาง)</td>"
              f"<td>{flex.sn1:.2f} / {flex.sn2:.2f} / {flex.sn3:.2f}</td></tr></table>"
              + V._ex("SN (Structural Number) คือความแข็งแรงรวมของชั้นทาง = ผลรวมของ ค่าสัมประสิทธิ์ชั้น × ความหนา (นิ้ว)")
              + "<table class='t'><tr><th>ชั้น</th><th>หนา (ซม.)</th><th>a</th><th>m</th><th>SN</th></tr>")
        for n, cm, a, m, s in flex.layers:
            h += f"<tr><td>{n}</td><td>{cm:g}</td><td>{a:g}</td><td>{m:g}</td><td>{s:.2f}</td></tr>"
        ok = flex.ok()
        h += (f"<tr><td colspan=4><b>รวม</b></td><td><b>{flex.sn_provided:.2f}</b></td></tr></table>"
              f"<p>SN ที่ใช้ {flex.sn_provided:.2f} {'≥' if ok else '<'} SN ที่ต้องการ {flex.sn3:.2f} — "
              f"<b>{'ผ่าน' if ok else 'ไม่ผ่าน'}</b></p>")
    if rigid is not None:
        i = rigid.inp
        h += ("<h3>ถนนคอนกรีต (Rigid Pavement)</h3><table class='t'>"
              f"<tr><td>ปริมาณเพลามาตรฐาน W18</td><td>{i.w18:,.0f} ESAL</td></tr>"
              f"<tr><td>ความเชื่อมั่น R / ZR / S0</td><td>{i.reliability:g} % / {z_of(i.reliability):.3f} / {i.s0:g}</td></tr>"
              f"<tr><td>ΔPSI = p0 − pt</td><td>{i.p0:g} − {i.pt:g} = {i.p0 - i.pt:.1f}</td></tr>"
              f"<tr><td>k ดินคันทาง</td><td>{rigid.k:,.0f} pci (จาก CBR {i.cbr:g} %)</td></tr>"
              f"<tr><td>Ec คอนกรีต (f′c {i.fc_ksc:g} กก./ตร.ซม.)</td><td>{rigid.ec:,.0f} psi</td></tr>"
              f"<tr><td>S′c กำลังรับแรงดัด</td><td>{i.sc_ksc:g} กก./ตร.ซม. = {i.sc_ksc * KSC_PSI:,.0f} psi</td></tr>"
              f"<tr><td>J / Cd</td><td>{i.j:g} / {i.cd:g}</td></tr>"
              f"<tr><td><b>ความหนาแผ่นพื้นที่ต้องการ D</b></td><td><b>{rigid.d_in:.2f} นิ้ว = {rigid.d_cm:.1f} ซม. "
              f"→ ใช้ {rigid.slab_cm:g} ซม.</b></td></tr></table>"
              + V._ex("D คือความหนาแผ่นคอนกรีตที่รับปริมาณรถตลอดอายุการใช้งานได้ ตามค่าความเชื่อมั่นที่เลือก"))
    if compare:
        h += "<h3>เทียบกับการออกแบบหลัก</h3><table class='t'><tr><th>รายการ</th><th>ออกแบบหลัก</th><th>AASHTO 1993</th></tr>"
        for a, b, c in compare:
            h += f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>"
        h += "</table>"
    return h + V._sign()


def check_of(res, method: str, project: str = "") -> str:
    """The appendix to an AI 1970 / Road Note 29 sheet: the same traffic and subgrade by AASHTO 1993,
    side by side. AI 1970: W18 = DTN × 365 × 20 (DTN is the 18-kip axles a day averaged over the 20-year
    base the adjustment factor refers to); Road Note 29: W18 = the design's standard axles (8.2 t = 18 kip)."""
    if method == "ai":
        w18 = float(res.dtn) * 365.0 * 20.0
        f = design_flexible(FlexInput(w18=w18, cbr=float(res.inp.cbr)))
        main_ac = next((float(l[1]) for l in res.layers if "AC" in str(l[0]) or "ผิว" in str(l[0])), 0.0)
        main_tot = sum(float(l[1]) for l in res.layers)
        cmp_ = [("ปริมาณจราจรออกแบบ", f"DTN {res.dtn:,.0f}", f"W18 {w18:,.0f} ESAL"),
                ("ผิวทาง (ซม.)", f"{main_ac:g}", f"{f.layers[0][1]:g}"),
                ("ชั้นทางรวม (ซม.)", f"{main_tot:g}", f"{sum(l[1] for l in f.layers):g}")]
        return report(f, None, project, cmp_)
    w18 = float(res.esa)
    r = design_rigid(RigidInput(w18=w18, cbr=float(res.inp.cbr)))
    cmp_ = [("ปริมาณจราจรออกแบบ", f"{w18:,.0f} ESA", f"W18 {w18:,.0f} ESAL"),
            ("แผ่นพื้นคอนกรีต (ซม.)", f"{res.slab_cm:g}", f"{r.slab_cm:g}")]
    return report(None, r, project, cmp_)
