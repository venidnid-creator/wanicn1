"""ฐานรากแผ่เดี่ยวรับแรงตามแนวแกน + โมเมนต์ + แรงเฉือน (owner 10 Dec «Isolate_Foundation_Design»).

The method of the owner's sheet (Isolate Foundation Design Rev A), ACI 318 / วสท. 011008 with the
กฎกระทรวง 2566 load sets:

* service loads (P, Hx, Hy, Mx, My) for the soil and the stability, factored ones for the slab;
* the moments carried down to the footing's underside: M_base = M + H·(C1 + C2 + Lz);
* T1 the column, T2 + the footing and the pedestal, T3 + the soil over the footing;
* soil pressure q = T3/A ± 6Mx/(Ly·Lx²) ± 6My/(Lx·Ly²), both moments at once (the sheet's way),
  ≤ qa and ≥ 0 (no uplift — else the contact is partial: the pressure is shown and the check fails);
* sliding FS = μ·T2/√(Hx² + Hy²) ≥ 1.5 (no soil over it) and μ·T3/H ≥ 2.0 (with it);
* overturning FS = T2·L/2 / M_base ≥ 1.75 each way;
* the slab: the largest factored edge pressure qu = Pu/A + 6Mu/(B·L²) taken over the whole
  cantilever (on the safe side): Mu at the pedestal face, one-way shear at d (φVc = 0.85·0.53√fc′·b·d),
  punching on b0 = 4(c + d) with Vu = Pu/A·(A − Cx·Cy) (φVc = 0.85·1.06√fc′·b0·d);
* the mesh: Ru = Mu/(φbd²), ρ = 0.85fc′/fy·(1 − √(1 − 2Ru/0.85fc′)), As ≥ 0.0018·b·t (ACI 8.6.1.1).

Units: tonnes, metres, ksc (kg/cm²) as the sheet.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

FS_SLIDE = 1.5          # without the soil over the footing
FS_SLIDE_SOIL = 2.0     # with it
FS_OVERTURN = 1.75
PHI_M = 0.90
PHI_V = 0.85


@dataclass
class FootingPM:
    """Inputs — the sheet's LOADING, MATERIAL, GEOMETRY and SOIL blocks."""
    P: float = 10.0
    Hx: float = 0.0
    Hy: float = 0.0
    Mx: float = 0.0
    My: float = 0.0
    Pu: float = 0.0
    Hux: float = 0.0
    Huy: float = 0.0
    Mux: float = 0.0
    Muy: float = 0.0
    fc: float = 240.0
    fy: float = 4000.0
    gc: float = 2.4
    gs: float = 1.92
    Lx: float = 1.5
    Ly: float = 1.5
    Lz: float = 0.30
    cover: float = 0.075
    Cx: float = 0.25
    Cy: float = 0.25
    C1: float = 0.0
    C2: float = 0.75
    ex: float = 0.0
    ey: float = 0.0
    qa: float = 15.0
    mu: float = 0.4
    db: float = 0.012
    #: the height above the footing's top at which H and M are given — None: at the pedestal's top
    #: (C1 + C2); 0 when the frame gives the stump's own foot (owner 16 Dec, the stump in the frame)
    H_at: float | None = None
    out: dict = field(default_factory=dict)


def _rho(Ru, fc, fy):
    k = 1 - 2 * Ru / (0.85 * fc)
    return 0.85 * fc / fy * (1 - math.sqrt(k)) if k > 0 else float("inf")


def design(f: FootingPM) -> dict:
    A = f.Lx * f.Ly
    h_ped = f.C1 + f.C2
    arm = (h_ped if f.H_at is None else f.H_at) + f.Lz
    W_ftg = A * f.Lz * f.gc + f.Cx * f.Cy * h_ped * f.gc
    W_soil = (A - f.Cx * f.Cy) * f.C2 * f.gs
    T1 = f.P
    T2 = T1 + W_ftg
    T3 = T2 + W_soil
    # moments at the underside, the pedestal's own eccentricity added
    MX = abs(f.Mx) + abs(f.Hy) * arm + abs(f.P * f.ey)
    MY = abs(f.My) + abs(f.Hx) * arm + abs(f.P * f.ex)
    Sx = f.Ly * f.Lx ** 2 / 6            # against MX: the pressure varies along x
    Sy = f.Lx * f.Ly ** 2 / 6
    q0 = T3 / A
    qx, qy = MX / Sx, MY / Sy
    qmax = q0 + qx + qy
    qmin = q0 - qx - qy
    H = math.hypot(f.Hx, f.Hy)
    fs1 = f.mu * T2 / H if H > 1e-9 else 99.0
    fs2 = f.mu * T3 / H if H > 1e-9 else 99.0
    otx = T2 * f.Lx / 2 / MX if MX > 1e-9 else 99.0
    oty = T2 * f.Ly / 2 / MY if MY > 1e-9 else 99.0
    # the slab (factored)
    Pu = f.Pu or 1.5 * f.P
    d = f.Lz - f.cover - f.db / 2                     # the long bars at the bottom: d to their centre
    d2 = d - f.db
    sq = math.sqrt(f.fc)
    res = {}
    # the factored moments at the underside too (the column's, its shear times the pedestal and the slab)
    for ax, L_, B_, c_, Mu_col, dd in (("X", f.Lx, f.Ly, f.Cx, abs(f.Muy) + abs(f.Hux) * arm, d),
                                       ("Y", f.Ly, f.Lx, f.Cy, abs(f.Mux) + abs(f.Huy) * arm, d2)):
        qu = Pu / A + 6 * abs(Mu_col) / (B_ * L_ ** 2)
        a_ = (L_ - c_) / 2
        Mu = qu * B_ * a_ ** 2 / 2
        Vu1 = qu * B_ * max(a_ - dd, 0.0)
        phiVc1 = PHI_V * 0.53 * sq * B_ * 100 * dd * 100 / 1000
        Ru = Mu * 1e5 / (PHI_M * B_ * 100 * (dd * 100) ** 2)
        rho = _rho(Ru, f.fc, f.fy)
        As_req = rho * B_ * 100 * dd * 100
        As_min = 0.0018 * B_ * 100 * f.Lz * 100
        As = max(As_req, As_min)
        ab = math.pi * (f.db * 100) ** 2 / 4
        n = max(int(math.ceil(As / ab - 1e-9)), 2)
        s_ = (B_ - 2 * f.cover - f.db) / (n - 1)
        res[ax] = {"qu": qu, "a": a_, "d": dd, "Mu": Mu, "Vu1": Vu1, "phiVc1": phiVc1, "Ru": Ru, "rho": rho,
                   "As_req": As_req, "As_min": As_min, "As": As, "n": n, "s": s_, "As_prov": n * ab}
    b0 = 2 * (f.Cx + d) + 2 * (f.Cy + d)
    Vu2 = Pu / A * (A - f.Cx * f.Cy)
    phiVc2 = PHI_V * 1.06 * sq * b0 * 100 * d * 100 / 1000
    ratios = {
        "q_max": qmax / f.qa if f.qa else 9.9,
        "q_min": 0.0 if qmin >= -1e-9 else 9.9,
        "slide": FS_SLIDE / fs1,
        "slide_soil": FS_SLIDE_SOIL / fs2,
        "overturn_x": FS_OVERTURN / otx,
        "overturn_y": FS_OVERTURN / oty,
        "shear_x": res["X"]["Vu1"] / res["X"]["phiVc1"] if res["X"]["phiVc1"] else 9.9,
        "shear_y": res["Y"]["Vu1"] / res["Y"]["phiVc1"] if res["Y"]["phiVc1"] else 9.9,
        "punch": Vu2 / phiVc2 if phiVc2 else 9.9,
        "bend_x": (9.9 if math.isinf(res["X"]["rho"]) else res["X"]["As"] / res["X"]["As_prov"]),
        "bend_y": (9.9 if math.isinf(res["Y"]["rho"]) else res["Y"]["As"] / res["Y"]["As_prov"]),
        "thick": 0.20 / f.Lz if f.Lz else 9.9,
    }
    return {"A": A, "T1": T1, "T2": T2, "T3": T3, "W_ftg": W_ftg, "W_soil": W_soil, "MX": MX, "MY": MY,
            "q0": q0, "qmax": qmax, "qmin": qmin, "H": H, "fs_slide": fs1, "fs_slide_soil": fs2,
            "fs_ot_x": otx, "fs_ot_y": oty, "d": d, "d2": d2, "b0": b0, "Vu2": Vu2, "phiVc2": phiVc2,
            "X": res["X"], "Y": res["Y"], "ratios": ratios, "ratio": max(ratios.values())}


def lines(f: FootingPM, r: dict) -> list:
    """The sheet's checks in words — for the calc book and the dialog."""
    ok = (lambda v: "ผ่าน" if v <= 1 + 1e-9 else "ไม่ผ่าน")
    rt = r["ratios"]
    out = [
        f"น้ำหนักลงดิน: T1 = {r['T1']:,.2f} · T2 (+ฐาน+ตอม่อ {r['W_ftg']:,.2f}) = {r['T2']:,.2f} · "
        f"T3 (+ดินถม {r['W_soil']:,.2f}) = {r['T3']:,.2f} ตัน",
        f"โมเมนต์ที่ใต้ฐาน: MX = Mx + Hy·(C1+C2+Lz) = {r['MX']:,.2f} · MY = {r['MY']:,.2f} ตัน-ม.",
        f"แรงดันดิน q = T3/A ± 6MX/(Ly·Lx²) ± 6MY/(Lx·Ly²) = {r['q0']:,.2f} → สูงสุด {r['qmax']:,.2f} / "
        f"ต่ำสุด {r['qmin']:,.2f} ตัน/ตร.ม. (ดินรับได้ {f.qa:g}) — {ok(max(rt['q_max'], rt['q_min']))}",
        f"การเลื่อนไถล: μ·T2/H = {r['fs_slide']:,.2f} ≥ {FS_SLIDE} · μ·T3/H = {r['fs_slide_soil']:,.2f} ≥ "
        f"{FS_SLIDE_SOIL} (μ = {f.mu:g}) — {ok(max(rt['slide'], rt['slide_soil']))}",
        f"การพลิกคว่ำ: T2·Lx/2 ÷ MX = {r['fs_ot_x']:,.2f} · T2·Ly/2 ÷ MY = {r['fs_ot_y']:,.2f} ≥ {FS_OVERTURN} — "
        f"{ok(max(rt['overturn_x'], rt['overturn_y']))}",
    ]
    for ax in ("X", "Y"):
        a = r[ax]
        out.append(f"แผ่นฐานทิศ {ax}: qu = {a['qu']:,.2f} ตัน/ตร.ม. · d = {a['d'] * 100:.1f} ซม. · "
                   f"Mu = {a['Mu']:,.2f} ตัน-ม. · Ru = {a['Ru']:.2f} ksc · As = max({a['As_req']:.2f}, "
                   f"0.0018bt {a['As_min']:.2f}) = {a['As']:.2f} ซม.² → DB{f.db * 1000:.0f} × {a['n']} "
                   f"@ {a['s'] * 1000:.0f} มม.")
        out.append(f"เฉือนทางเดียวทิศ {ax}: Vu = {a['Vu1']:,.2f} ≤ φVc = 0.85·0.53√fc′·b·d = {a['phiVc1']:,.2f} ตัน — "
                   f"{ok(rt['shear_' + ax.lower()])}")
    out.append(f"เฉือนทะลุ: b0 = {r['b0']:.3f} ม. · Vu = {r['Vu2']:,.2f} ≤ φVc = 0.85·1.06√fc′·b0·d = "
               f"{r['phiVc2']:,.2f} ตัน — {ok(rt['punch'])}")
    return out
