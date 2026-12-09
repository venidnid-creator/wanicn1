# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เสาเข็ม 2 ขนาด · กำลังเข็มจากผลทดสอบ — two pile types (P1, P2) the
footing marks choose from, each with its section, length and how its safe
load is known:

- ``given``   — the safe load stated (t / pile);
- ``static``  — a static load test: Qa = Qult / FS (FS 2.0);
- ``dynamic`` — a dynamic load test (PDA / seismic): Qa = Qult / FS (2.5);
- ``hiley``   — the driving record, Hiley: Qu = e·W·H / (S + C/2), FS 3.0;
- ``soil``    — boring data: Qult = Σ fs·perimeter·thickness + qb·area, FS 2.5;

then never more than the pile itself carries: 0.25 fc′ Ac (structural).
Section properties are typical values — check them with the maker."""
from __future__ import annotations

import math

#: sections: key → (name, shape, width or Ø (m), area (m²), perimeter (m), fc′ ksc)
SECTIONS = {
    "I18": ("เข็มตัวไอ I-0.18", "I", 0.18, 0.0230, 0.80, 350),
    "I22": ("เข็มตัวไอ I-0.22", "I", 0.22, 0.0340, 0.96, 350),
    "I26": ("เข็มตัวไอ I-0.26", "I", 0.26, 0.0470, 1.12, 350),
    "I30": ("เข็มตัวไอ I-0.30", "I", 0.30, 0.0620, 1.30, 350),
    "S22": ("เข็มสี่เหลี่ยมตัน 0.22×0.22", "square", 0.22, 0.0484, 0.88, 350),
    "S25": ("เข็มสี่เหลี่ยมตัน 0.25×0.25", "square", 0.25, 0.0625, 1.00, 350),
    "S26": ("เข็มสี่เหลี่ยมตัน 0.26×0.26", "square", 0.26, 0.0676, 1.04, 350),
    "S30": ("เข็มสี่เหลี่ยมตัน 0.30×0.30", "square", 0.30, 0.0900, 1.20, 350),
    "S35": ("เข็มสี่เหลี่ยมตัน 0.35×0.35", "square", 0.35, 0.1225, 1.40, 350),
    "S40": ("เข็มสี่เหลี่ยมตัน 0.40×0.40", "square", 0.40, 0.1600, 1.60, 350),
    "D30": ("เข็มกลมกลวง (สปัน) Ø0.30", "round", 0.30, 0.0452, 0.94, 600),
    "D35": ("เข็มกลมกลวง (สปัน) Ø0.35", "round", 0.35, 0.0584, 1.10, 600),
    "D40": ("เข็มกลมกลวง (สปัน) Ø0.40", "round", 0.40, 0.0754, 1.26, 600),
    "D50": ("เข็มกลมกลวง (สปัน) Ø0.50", "round", 0.50, 0.1131, 1.57, 600),
    "B35": ("เข็มเจาะ Ø0.35", "round", 0.35, 0.0962, 1.10, 240),
    "B50": ("เข็มเจาะ Ø0.50", "round", 0.50, 0.1963, 1.57, 240),
    "B60": ("เข็มเจาะ Ø0.60", "round", 0.60, 0.2827, 1.88, 240),
}
METHODS = {"given": "กำหนดค่ารับน้ำหนักปลอดภัยเอง", "static": "ทดสอบแบบสถิต (Static Load Test)",
           "dynamic": "ทดสอบแบบพลวัต (Dynamic Load Test)", "hiley": "บันทึกการตอก (สูตร Hiley)",
           "soil": "ข้อมูลเจาะสำรวจดิน (แรงเสียดทาน + แรงแบกทาน)",
           "spt": "ผลเจาะสำรวจดิน SPT (Boring log) — ค่า N ทุกชั้น"}
FS_DEFAULT = {"given": 1.0, "static": 2.0, "dynamic": 2.5, "hiley": 3.0, "soil": 2.5, "spt": 3.0}

#: the soil groups (USCS) of a boring log read as clay (cohesive) — the rest sand / silt / gravel
CLAYS = ("CL", "CH", "OL", "OH", "MH", "CL-ML", "PT")
#: an example boring log (depth to m, USCS, SPT N, Su t/m² or 0 = from N) — the course's DH1 kind
EXAMPLE_LOG = [[1.5, "CL", 3, 0], [4.5, "CL", 5, 0], [7.5, "SM", 12, 0], [10.5, "SM", 18, 0],
               [13.5, "SP", 26, 0], [16.5, "SP", 32, 0]]


def spt_unit(soil: str, N: float, Su: float = 0.0) -> tuple:
    """(fs skin t/m², qb end t/m² per unit L/B ignored here, kind) of one layer from its SPT N.

    Clay (α-method): Su = 0.6·N t/m² when not tested (Terzaghi–Peck qu ≈ N/8 tsf), α = 1.0 to Su 2.5,
    0.5 from 7.5 t/m², fs = α·Su, qb = 9·Su.  Sand / silt (Meyerhof 1976, driven piles): fs = 0.2·N ≤ 10 t/m²,
    qb = 40·N·(Lb/B) ≤ 40·N t/m² — the end term is finished by :func:`spt_capacity`."""
    soil = str(soil or "").upper().strip()
    N = max(float(N or 0), 0.0)
    if soil in CLAYS:
        su = float(Su or 0) or 0.6 * N
        a = 1.0 if su <= 2.5 else 0.5 if su >= 7.5 else 1.0 - 0.5 * (su - 2.5) / 5.0
        return a * su, 9.0 * su, "clay"
    return min(0.2 * N, 10.0), 40.0 * N, "sand"


def spt_capacity(log, section: str, L: float, FS: float = 3.0) -> dict:
    """Qult and Qa (t) of a driven pile ``L`` m long from a boring log [[depth to, USCS, N, Su], …]."""
    _n, _sh, b, A, per, _fc = SECTIONS.get(section, SECTIONS["I18"])
    skin, top, tip = 0.0, 0.0, None
    rows = sorted(([float(r[0]), str(r[1]), float(r[2]), float(r[3]) if len(r) > 3 else 0.0]
                   for r in (log or []) if r), key=lambda r: r[0])
    for dep, soil, N, Su in rows:
        th = min(dep, L) - top
        if th > 0:
            fs, _qb, _k = spt_unit(soil, N, Su)
            skin += fs * per * th
        if tip is None and L <= dep + 1e-9:
            tip = (soil, N, Su)
        top = dep
        if top >= L:
            break
    if tip is None and rows:
        tip = (rows[-1][1], rows[-1][2], rows[-1][3])
    end = 0.0
    if tip:
        _fs, qb, kind = spt_unit(*tip)
        if kind == "sand":                         # Meyerhof: 40N·Lb/B ≤ 40N (Lb the embedment, ≥ B)
            qb = min(qb * max(L, b) / max(10.0 * b, 1e-6), qb)
        end = qb * A
    Qult = skin + end
    return {"skin": skin, "end": end, "Qult": Qult, "Qa": Qult / FS if FS else 0.0, "tip": tip}


def spt_curve(log, section: str, FS: float = 3.0, step: float = 1.0) -> list:
    """[(depth m, Qa t)] down the boring log — the allowable load against the pile's length."""
    deepest = max((float(r[0]) for r in (log or []) if r), default=0.0)
    out, L = [], step
    while L <= deepest + 1e-9:
        out.append((L, spt_capacity(log, section, L, FS)["Qa"]))
        L += step
    return out


def spt_length(log, section: str, need_t: float, FS: float = 3.0, step: float = 0.5):
    """The shortest pile (m, by ``step``) whose Qa reaches ``need_t``, else None."""
    for L, Qa in spt_curve(log, section, FS, step):
        if Qa >= need_t - 1e-9:
            return L
    return None

DEFAULT_TYPES = {
    "P1": {"section": "I18", "len": 6.0, "method": "given", "Qa": 8.0},
    "P2": {"section": "I22", "len": 12.0, "method": "static", "Qult": 40.0},
}


def types_of(data, b_=None) -> dict:
    """The building's pile types (P1, P2); P1 defaults to the basis' safe
    load per pile so an old document keeps its numbers."""
    own = (data or {}).get("piles") or {}
    out = {}
    for k, d in DEFAULT_TYPES.items():
        t = dict(d)
        if k == "P1" and b_ is not None:
            t["Qa"] = float(b_.get("pile_cap", t["Qa"]))
        t.update(own.get(k) or {})
        out[k] = t
    return out


def capacity(t: dict) -> dict:
    """{"Qult", "FS", "Qa_geo", "Q_struct", "Qa" (t), "lines", "governs"}."""
    sec = SECTIONS.get(t.get("section"), SECTIONS["I18"])
    name, shape, b, A, per, fc = sec
    fc = float(t.get("fc") or fc)
    L = float(t.get("len") or 6.0)
    m = t.get("method", "given")
    FS = float(t.get("FS") or FS_DEFAULT.get(m, 2.5))
    lines = [f"{name} ยาว {L:.2f} ม. · พื้นที่หน้าตัด ≈ {A:.4f} ตร.ม. · เส้นรอบรูป ≈ {per:.2f} ม."]
    Qult = None
    if m == "given":
        Qa_geo = float(t.get("Qa") or 0.0)
        lines.append(f"กำหนด รับน้ำหนักปลอดภัย {Qa_geo:,.2f} ตัน/ต้น")
    elif m in ("static", "dynamic"):
        Qult = float(t.get("Qult") or 0.0)
        Qa_geo = Qult / FS
        lines.append(f"{METHODS[m]}: Qult = {Qult:,.2f} ตัน · FS = {FS:g} → Qa = {Qa_geo:,.2f} ตัน/ต้น")
    elif m == "hiley":
        W, H = float(t.get("W") or 1.5), float(t.get("H") or 0.5)          # t, m
        S, Cc = float(t.get("S") or 10.0), float(t.get("C") or 25.0)       # mm per blow, mm
        e = float(t.get("eff") or 0.8)
        Qult = e * W * H * 1000.0 / (S + Cc / 2.0)
        Qa_geo = Qult / FS
        lines.append(f"Hiley: Qu = e·W·H / (S + C/2) = {e:g}×{W:g}×{H * 1000:g} / ({S:g} + {Cc:g}/2) = "
                     f"{Qult:,.2f} ตัน · FS = {FS:g} → Qa = {Qa_geo:,.2f} ตัน/ต้น")
        lines.append(f"(ตุ้ม {W:g} ตัน ยกสูง {H:.2f} ม. · ทรุดเฉลี่ย 10 ครั้งสุดท้าย {S:g} มม./ครั้ง)")
    elif m == "spt":
        log = t.get("log") or EXAMPLE_LOG
        r = spt_capacity(log, t.get("section", "I18"), L, FS)
        Qult, Qa_geo = r["Qult"], r["Qa"]
        lines.append("Boring log: " + " · ".join(f"≤{float(a[0]):g} ม. {a[1]} N{float(a[2]):g}" for a in log[:8])
                     + (" …" if len(log) > 8 else ""))
        lines.append(f"แรงเสียดทาน (ดินเหนียว α·Su, Su = 0.6N · ทราย 0.2N ≤ 10 ตัน/ตร.ม.) = {r['skin']:,.2f} ตัน · "
                     f"ปลายเข็ม (ดินเหนียว 9Su · ทราย 40N) = {r['end']:,.2f} ตัน")
        lines.append(f"Qult = {Qult:,.2f} ตัน · FS = {FS:g} → Qa = {Qa_geo:,.2f} ตัน/ต้น")
    else:                                                                  # soil
        layers = t.get("layers") or [[L, 2.0]]
        qb = float(t.get("qb") or 0.0)
        skin = 0.0
        depth = 0.0
        for th, fs in layers:
            th = min(float(th), max(L - depth, 0.0))
            skin += float(fs) * per * th
            depth += th
        end = qb * A
        Qult = skin + end
        Qa_geo = Qult / FS
        lines.append(f"แรงเสียดทาน Σfs·P·L = {skin:,.2f} ตัน · แรงแบกทานปลาย qb·A = {qb:g}×{A:.4f} = {end:,.2f} ตัน")
        lines.append(f"Qult = {Qult:,.2f} ตัน · FS = {FS:g} → Qa = {Qa_geo:,.2f} ตัน/ต้น")
    Q_struct = 0.25 * fc * A * 10.0                                        # ksc × m² → t (×10⁴/10³)
    lines.append(f"กำลังตัวเข็ม 0.25 fc′ Ac = 0.25×{fc:g}×{A * 1e4:,.0f} ตร.ซม. = {Q_struct:,.2f} ตัน")
    Qa = min(Qa_geo, Q_struct)
    gov = "ดิน/ผลทดสอบ" if Qa_geo <= Q_struct else "กำลังตัวเข็ม"
    lines.append(f"ใช้ Qa = {Qa:,.2f} ตัน/ต้น (ควบคุมโดย{gov})")
    return {"Qult": Qult, "FS": FS, "Qa_geo": Qa_geo, "Q_struct": Q_struct, "Qa": Qa, "lines": lines,
            "governs": gov, "name": name, "shape": shape, "b": b, "len": L}


def type_of_spec(spec: dict) -> str:
    """The pile type of a footing mark (P1 unless it says P2)."""
    t = (spec or {}).get("pile") or "P1"
    return t if t in DEFAULT_TYPES else "P1"


def cap_of(spec: dict, data, b_) -> float:
    """Safe load per pile (t) of a footing mark."""
    return capacity(types_of(data, b_)[type_of_spec(spec)])["Qa"]


def spec_geometry(spec: dict, data, b_) -> dict:
    """pile_b / pile_len of a footing mark from its pile type."""
    c = capacity(types_of(data, b_)[type_of_spec(spec)])
    return {"pile_b": c["b"], "pile_len": c["len"]}


def pile_text(data, b_) -> str:
    """«เข็ม 8 ตัน/ต้น», or with two types «เข็ม P1 9.76 · P2 35.00 ตัน/ต้น»."""
    if not (data or {}).get("piles"):
        return f"เข็ม {float(b_['pile_cap']):g} ตัน/ต้น"
    t = types_of(data, b_)
    return "เข็ม " + " · ".join(f"{k} {capacity(t[k])['Qa']:,.2f}" for k in ("P1", "P2")) + " ตัน/ต้น"
