# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ตรวจทั้งอาคารภายใต้แรงแผ่นดินไหว (มยผ. 1301/1302-61 ตามหลักเดียวกับ ASCE 7):

* ความไม่สม่ำเสมอแนวดิ่ง — ชั้นอ่อน (ASCE 7-16 ตาราง 12.3-2 ข้อ 1a/1b): Ki < 0.7 Ki+1 หรือ
  < 0.8 ค่าเฉลี่ย 3 ชั้นบน (รุนแรง 0.6 / 0.7), Ki = Vi / Δi จากการโยกตัวยืดหยุ่นของโครงข้อแข็ง;
* ความไม่สม่ำเสมอเชิงบิด (ตาราง 12.3-1 ข้อ 1a/1b): δmax > 1.2 δavg (รุนแรง > 1.4) ภายใต้แรงที่เยื้อง
  ศูนย์กลางมวล–ศูนย์กลางความแข็ง + 5 % ของความกว้าง (12.8.4.2), ตัวขยาย Ax = (δmax / 1.2δavg)² ≤ 3
  (12.8.4.3); ความแข็งเสา 12EI/h³ ต่อต้น, พื้นแข็งเกร็ง;
* ระยะห่างอาคาร (12.12.3): δM = Cd·δmax / Ie ที่ยอดอาคาร — ห่างแนวเขตที่ดินอย่างน้อย δM,
  ห่างอาคารข้างเคียง √(δM1² + δM2²);
* แผ่นพื้นถ่ายแรง (12.10.1.1): Fpx = ΣFi / Σwi · wpx, 0.2 SDS·Ie·wpx ≤ Fpx ≤ 0.4 SDS·Ie·wpx; พื้นเป็น
  คานลึกระหว่างแนวโครง: แรงคอร์ด T = M / ความลึก (รับด้วยเหล็กคานขอบ φ 0.9), แรงเฉือนต่อเมตรเทียบ
  φVn = 0.75·t·(0.17√fc′ + ρt·fy) (ACI 318-19 12.5.3.3);
* ผนังก่อตั้งฉากระนาบ (ASCE 7-16 สมการ 13.3-1 ถึง 13.3-3): Fp = 0.4·ap·SDS·Wp·(1 + 2z/h) / (Rp/Ip),
  0.3 SDS·Ip·Wp ≤ Fp ≤ 1.6 SDS·Ip·Wp, ap 1.0, Rp 2.5 (ผนังภายนอก) / 1.5 (ผนังก่อภายในไม่เสริมเหล็ก)
  (ตาราง 13.5-1); รับด้วยการโก่งโค้ง (arching) ของผนังที่ชิดโครง: q = 0.7·f′m·λ2 / (h/t)
  (FEMA 356 สมการ 7-20, λ2 ตาราง 7-11 ที่ h/t 5–20 — เกิน 20 ไม่นับ) — f′m ค่าล่างตาราง 7-1
  (สภาพพอใช้ 600 psi) เว้นแต่ผู้ใช้ใส่ค่าจากผลทดสอบ (``lateral["fm"]`` MPa).
"""
from __future__ import annotations

import math

KSC = 0.0980665
G = 9.80665
FM_FAIR = 600 * 0.006894757          # FEMA 356 ตาราง 7-1 สภาพพอใช้ 600 psi → MPa
LAMBDA2 = ((5, 0.129), (10, 0.060), (15, 0.034), (20, 0.013))     # FEMA 356 ตาราง 7-11
AP, RP_EXT, RP_INT = 1.0, 2.5, 1.5


def sds_sd1(p) -> tuple:
    from core import wanic_lateral as LT
    dz = LT.design_sds_sd1(p)
    return dz["SDS"], dz["SD1"]


def sdc(p) -> str:
    """Seismic design category (ASCE 7-16 ตาราง 11.6-1/11.6-2, risk category I–II): the higher of SDS's and SD1's."""
    try:
        SDS, SD1 = sds_sd1(p)
    except Exception:                                   # noqa: BLE001 — no earthquake data
        return "A"
    a = "A" if SDS < 0.167 else "B" if SDS < 0.33 else "C" if SDS < 0.50 else "D"
    b = "A" if SD1 < 0.067 else "B" if SD1 < 0.133 else "C" if SD1 < 0.20 else "D"
    return max(a, b)


def soft_storey(lat) -> list:
    """[{"dir", "storey", "K", "ratio_up", "ratio_avg", "kind", "ok"}] (storeys from the bottom)."""
    out = []
    for d_, rows in (lat.get("drift") or {}).items():
        F = lat["eq"][d_]["F"]
        V = [sum(F[k:]) for k in range(len(F))]
        K = [V[k] / max(float(r["de"]), 1e-9) for k, r in enumerate(rows)]
        Dr = [float(r["D"]) for r in rows]                   # the design drifts
        for k in range(len(K)):
            up = K[k + 1:k + 2]
            avg = K[k + 1:k + 4]
            r1 = K[k] / up[0] if up else None
            r2 = K[k] / (sum(avg) / len(avg)) if len(avg) == 3 else None
            kind = ""
            if (r1 is not None and r1 < 0.6) or (r2 is not None and r2 < 0.7):
                kind = "ชั้นอ่อนรุนแรง (1b)"
            elif (r1 is not None and r1 < 0.7) or (r2 is not None and r2 < 0.8):
                kind = "ชั้นอ่อน (1a)"
            why = ""
            if kind and len(K) <= 2:
                why = "อาคารไม่เกิน 2 ชั้น ไม่ต้องพิจารณา (ASCE 7-16 12.3.2.2 ข้อยกเว้น 2)"
            elif kind and k + 1 < len(Dr) and Dr[k] <= 1.3 * Dr[k + 1] + 1e-12:
                why = "การโยกตัวไม่เกิน 130 % ของชั้นบน (12.3.2.2 ข้อยกเว้น 1)"
            out.append({"dir": d_, "storey": k + 1, "K": K[k], "ratio_up": r1, "ratio_avg": r2,
                        "kind": kind, "exempt": why, "ok": not kind or bool(why)})
    return out


def _col_k(spec, Ec, h, along):
    """12EI/h³ of one column bending so that its side ``along`` is the depth (N/mm; mm, MPa)."""
    b, d = float(spec.get("b", 0.2)) * 1000, float(spec.get("h", 0.2)) * 1000
    depth, width = (b, d) if along == "b" else (d, b)
    return 12 * Ec * width * depth ** 3 / 12 / h ** 3


def torsion(data, lat) -> list:
    """[{"dir", "storey", "e", "ratio", "Ax", "kind", "ok"}] — per storey and direction."""
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    fc = float((lat.get("_fc") or 240.0)) * KSC
    Ec = 4700 * math.sqrt(fc)
    H = float(E["settings"]["floor_h"]) * 1000
    out = []
    for f_, fl in enumerate((data or {}).get("floors") or []):
        cols = [c for c in E["columns"] if int(c.get("floor", 0)) == f_]
        rooms = fl.get("rooms") or []
        if len(cols) < 2 or not rooms:
            continue
        A = sum(r["w"] * r["d"] for r in rooms)
        xm = sum((r["x"] + r["w"] / 2) * r["w"] * r["d"] for r in rooms) / A
        ym = sum((r["y"] + r["d"] / 2) * r["w"] * r["d"] for r in rooms) / A
        kx = [_col_k(lib.get(c["mark"]) or {}, Ec, H, "b") for c in cols]     # resisting X
        ky = [_col_k(lib.get(c["mark"]) or {}, Ec, H, "h") for c in cols]     # resisting Y
        xr = sum(k * c["x"] for k, c in zip(ky, cols)) / sum(ky)
        yr = sum(k * c["y"] for k, c in zip(kx, cols)) / sum(kx)
        Kt = sum(k * (c["y"] - yr) ** 2 for k, c in zip(kx, cols)) + sum(k * (c["x"] - xr) ** 2 for k, c in zip(ky, cols))
        xs, ys = [c["x"] for c in cols], [c["y"] for c in cols]
        for d_, kk, cm, cr, lo, hi, width in (("X", kx, ym, yr, min(ys), max(ys), max(ys) - min(ys)),
                                              ("Y", ky, xm, xr, min(xs), max(xs), max(xs) - min(xs))):
            if Kt <= 0 or width <= 0:
                continue
            e = abs(cm - cr) + 0.05 * width                  # 12.8.4.2 accidental 5 %
            u = 1.0 / sum(kk)                               # per unit force
            th = e / Kt
            best = 1.0
            for sgn in (1, -1):
                d1 = u + sgn * th * (hi - cr)
                d2 = u - sgn * th * (cr - lo)
                dm, da = max(d1, d2), (d1 + d2) / 2
                if da > 0:
                    best = max(best, dm / da)
            Ax = min(max((best / 1.2) ** 2, 1.0), 3.0)
            kind = "บิดรุนแรง (1b)" if best > 1.4 else "บิด (1a)" if best > 1.2 else ""
            # ASCE 7-16 12.3.3 / มยผ. 1301/1302-61: an irregularity is a fault only where the design category
            # bars it — 1a in category A–C is allowed with Ax (12.8.4.3), 1b in A–B; D and up: fixed (review 28 Dec)
            cat = sdc(lat.get("params") or {})
            allowed = (kind == "บิด (1a)" and cat in "ABC") or (kind == "บิดรุนแรง (1b)" and cat in "AB")
            out.append({"dir": d_, "storey": f_ + 1, "e": e, "ratio": best, "Ax": Ax, "kind": kind
                        + (f" — อนุญาตในประเภทการออกแบบ {cat} โดยขยาย Ax" if allowed else
                           f" · ประเภทการออกแบบ {cat}" if kind else ""),
                        "ok": not kind or allowed, "cm": cm, "cr": cr, "cat": cat,
                        "cols": [(c["x"], c["y"], c["mark"]) for c in cols], "xr": xr, "yr": yr,
                        "xm": xm, "ym": ym})
    return out


def separation(data, lat, tors=None) -> dict:
    """{"X": δM m, "Y": δM m} at the top."""
    from core import wanic_frame as FR
    p = lat["params"]
    Cd = FR.CD.get(p["system"], 2.5)
    I = float(p.get("I", 1.0) or 1.0)
    out = {}
    for d_, rows in (lat.get("drift") or {}).items():
        de = sum(float(r["de"]) for r in rows)              # the elastic top displacement
        amp = max([t["ratio"] for t in (tors or []) if t["dir"] == d_] or [1.0])
        out[d_] = Cd * de * amp / I
    return out


def diaphragm(data, lat) -> list:
    """[{"level", "dir", "Fpx", "lo", "hi", "chord", "chord_cap", "v", "v_cap", "ok"}] (kg, kg/m)."""
    from core import wanic_building as B
    from core import wanic_rc as R
    p = lat["params"]
    SDS, _ = sds_sd1(p)
    Ie = float(p.get("I", 1.0) or 1.0)
    lv = lat["levels"]
    E = B.elements(data)
    lib = E["lib"]
    fc = float((lat.get("_fc") or 240.0)) * KSC
    fy = float((lat.get("_fy") or 4000.0)) * KSC
    Lx, Ly = lat["size"]
    grid = (data or {}).get("grid") or {}
    out = []
    for d_ in ("X", "Y"):
        F = lat["eq"][d_]["F"]
        for k, (lvl, _h, w) in enumerate(lv):
            Fp = sum(F[k:]) / max(sum(x[2] for x in lv[k:]), 1e-9) * w
            lo, hi = 0.2 * SDS * Ie * w, 0.4 * SDS * Ie * w
            Fp = min(max(Fp, lo), hi)
            # the diaphragm spans between the frame lines along the force; depth = the side along it
            depth = Lx if d_ == "X" else Ly
            width = Ly if d_ == "X" else Lx
            sp = [float(s) for s in (grid.get("y" if d_ == "X" else "x") or [])] or [width]
            s = max(sp)
            wl = Fp / width                                  # kg/m across
            M = wl * s ** 2 / 8
            T = M / depth                                    # kg
            v = wl * s / 2 / depth                           # kg/m
            slabs = [lib.get(sl["mark"]) or {} for sl in E["slabs"] if int(sl.get("floor", 0)) == lvl]
            slab = min(slabs, key=lambda q: float(q.get("t", 0.1) or 0.1)) if slabs else {}
            t = float(slab.get("t", 0.10) or 0.10) * 1000
            bar = R.parse_bar(slab.get("bars"))
            rho = (math.pi * bar.d ** 2 / 4) / (bar.s * 1000) / t if bar and bar.s else 0.0
            fyt = (float(lat.get("_fyrb") or 2400.0) if bar and bar.kind == "RB" else float(lat.get("_fy") or 4000.0)) * KSC
            v_cap = 0.75 * t * 1000 * (0.17 * math.sqrt(fc) + rho * fyt) / G      # N/m → kg/m
            edge = [e for e in E["beams"] if int(e.get("level", -1)) == lvl and not e.get("ground")]
            Ach = 0.0
            for e in edge:
                bs = lib.get(e["mark"]) or {}
                tb, bb_ = R.parse_bar(bs.get("top")), R.parse_bar(bs.get("bot"))
                a_ = (tb.n * tb.area if tb else 0) + (bb_.n * bb_.area if bb_ else 0)
                Ach = a_ if not Ach else min(Ach, a_)
            chord_cap = 0.9 * Ach * float(lat.get("_fy") or 4000.0)               # cm² × ksc = kg
            out.append({"level": lvl, "dir": d_, "Fpx": Fp, "lo": lo, "hi": hi, "span": s, "depth": depth,
                        "chord": T, "chord_cap": chord_cap, "v": v, "v_cap": v_cap, "t": t / 1000,
                        "ok": T <= chord_cap + 1e-6 and v <= v_cap + 1e-6})
    return out


def lambda2(ht: float):
    if ht > LAMBDA2[-1][0] + 1e-9:
        return None
    if ht <= LAMBDA2[0][0]:
        return LAMBDA2[0][1]
    for (a, la), (b, lb) in zip(LAMBDA2, LAMBDA2[1:]):
        if ht <= b + 1e-9:
            return la + (lb - la) * (ht - a) / (b - a)
    return None


def infill(data, lat) -> list:
    """[{"floor", "exterior", "name", "h", "t", "Fp", "q", "ht", "ok"}] (kg/m²) — one row per floor and wall
    kind (exterior / interior), the panel the tallest of its floor."""
    from core import wanic_building as B
    p = lat["params"]
    SDS, _ = sds_sd1(p)
    E = B.elements(data)
    s = E["settings"]
    lib = E["lib"]
    H = float(s["floor_h"])
    nfl = len((data or {}).get("floors") or [1])
    hroof = H * nfl
    fm = float(p.get("fm") or FM_FAIR)                      # MPa
    w_area = float((lat.get("_wall") or 180.0))              # kg/m² of the wall (the calc's)
    out = []
    for f_ in range(nfl):
        for ext in (True, False):
            ws = [w for w in E["walls"] if int(w.get("floor", 0)) == f_ and bool(w.get("exterior")) == ext]
            if not ws:
                continue
            spec = B.wall_spec(s, ext)
            hb = max((float((lib.get(w.get("beam") or "") or {}).get("h", 0.4)) for w in ws), default=0.4)
            h_p = max(H - hb, 0.5)
            L_p = max(float(w.get("L", 3.0)) for w in ws)
            # the full-length bands (เอ็นทับหลังกลางผนัง) split the panel's height (review 28 Dec)
            lv_ = sorted(z for z in B.mid_band_levels(s, ext) if 0 < z < h_p)
            bw_ = float(s.get("band", 0.10))
            edges = [0.0] + [z for z in lv_] + [h_p]
            h_clear = max((edges[i + 1] - edges[i] - (bw_ if i > 0 else 0.0)) for i in range(len(edges) - 1))
            span = min(h_clear, L_p)                         # the shorter way of the panel arches first
            t = float(spec["t"])
            ht = span / t
            z = (f_ + 1) * H
            Rp = RP_EXT if ext else RP_INT
            Fp = 0.4 * AP * SDS * w_area * (1 + 2 * z / hroof) / (Rp / 1.0)
            Fp = min(max(Fp, 0.3 * SDS * w_area), 1.6 * SDS * w_area)
            la = lambda2(ht)
            q = 0.7 * fm * la / ht * 1e6 / G if la else 0.0          # MPa → kg/m²
            # the longest panel side that still arches enough (h/t ≤ 20): where the tie columns / lintels must go
            s_ok = 0.0
            for k10 in range(int(20 * t * 100), 0, -1):
                s_ = k10 / 100.0
                l2 = lambda2(s_ / t)
                if l2 and 0.7 * fm * l2 / (s_ / t) * 1e6 / G >= Fp:
                    s_ok = s_
                    break
            out.append({"bands": lv_, "s_max": s_ok, "floor": f_ + 1, "exterior": ext, "name": spec["name"], "h": h_p, "L": L_p, "span": span,
                        "t": t, "ht": ht, "Fp": Fp, "q": q, "Rp": Rp, "z": z, "ok": bool(la) and q >= Fp - 1e-6})
    return out


def report(data, lat=None) -> dict:
    """Everything above for a building whose earthquake check is on (``{}`` otherwise)."""
    from core import wanic_lateral as LT
    p = LT.params_of(data)
    if not p.get("eq_on") or p.get("standard") != "new":
        return {}
    if lat is None:
        lat = LT.analyse(data)
    from core import wanic_calc as C
    b_ = C.analyse(data)["basis"]
    lat = dict(lat, _fc=b_.get("fc", 240), _fy=b_.get("fy_db", 4000), _fyrb=b_.get("fy_rb", 2400),
               _wall=b_.get("wall_kg_m2", 180))
    tors = torsion(data, lat)
    soft = soft_storey(lat)
    return {"soft": soft, "torsion": tors, "gap": separation(data, lat, tors), "diaphragm": diaphragm(data, lat),
            "infill": infill(data, lat), "SDS": sds_sd1(p)[0], "params": p}
