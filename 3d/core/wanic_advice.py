# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""คำแนะนำเมื่อคำนวณไม่ผ่าน — for every member that fails, what to add and
where so that it passes, found by re-checking with the same rules:

- beams (วสท. 011008 / ACI 318): the bottom bars at mid-span and the top
  bars over the supports needed for the moments (same bar size, else one
  size up); when the section is too small for steel alone (ρ > 0.75 ρb or
  the moment over Mc), the depth that carries it; the stirrup spacing for
  the shear near the supports (≤ d/2), or a wider/deeper beam when
  Vs > 2.1 √fc′ b d;
- columns: more bars of the same size (ρ ≤ 2.5 %, economical), else a larger column, each
  re-checked on the P-M curve;
- slabs: the bar spacing needed for both spans (≤ 3t, 45 cm), else the next
  bar size, else a thicker slab (≥ perimeter / 180 for two-way slabs);
- footings: the footing size the soil needs (with its own weight), or the
  number of piles; a thicker footing when the punching shear fails;
- roof members: the lightest section of the same family that carries the
  moment and keeps the deflection within L/180.

Each piece of advice names the member, where on it, the step of the RC
designer where its mark is edited, and the numbers."""
from __future__ import annotations

import math
import re

from core import wanic_calc as C
from core import wanic_rc as R

DB_SIZES = (10, 12, 16, 20, 25, 28)
RB_SIZES = (6, 9, 12)


def _step(res) -> str:
    return "ขั้น 4 คานคอดิน" if getattr(res, "ground", False) else "ขั้น 6 เสา + คาน"


def _need_as(M, b, d, fy, fc, method):
    """cm² for M (kg·m) on b, d (m); inf when the section cannot take it — with As,min (14/fy·bd or 4/3)."""
    a = C.need_as(M, b, d, fy, fc, method)
    return max(a, C.beam_as_min(a, b, d, fy, fc)) if math.isfinite(a) else a


def _depth_for(M, b, fy, fc, method):
    """The effective depth (m) that carries M with steel at half the maximum."""
    if method == "SDM":
        rho_b = 0.85 * 0.85 * fc / fy * 6120 / (6120 + fy)
        rho = 0.375 * rho_b
        Rn = 0.9 * rho * fy * (1 - 0.59 * rho * fy / fc)
    else:
        fs = C.wsd_fs(fy)
        n = 2.04e6 / (15100 * math.sqrt(fc))
        k = 1 / (1 + fs / (n * C.wsd_fc(fc)))
        Rn = 0.5 * C.wsd_fc(fc) * k * (1 - k / 3)
    return math.sqrt(M * 100 / (Rn * b * 100)) / 100


def fit_in_row(b, dia_mm, stir_mm=6) -> int:
    """How many bars fit in one row of a beam b (m) wide: clear spacing
    ≥ max(25 mm, the bar) (วสท./ACI), cover 30 mm, the stirrup."""
    clear = max(25.0, dia_mm)
    room = b * 1000 - 2 * R.COVER["beam"] * 1000 - 2 * stir_mm
    return max(2, int((room + clear) // (dia_mm + clear)))


#: the beam bars the fix may use before it makes the beam bigger (house work: ≤ DB20, one row)
BEAM_BAR_MAX = R.BEAM_BAR_MAX


def beam_limits(L: float, h: float, b: float) -> tuple:
    """(h_max, b_max) the fix may grow a beam to — «ไม่ให้โตจนเกินไป» (owner, 9 Dec): deep enough for
    the span (L/8, never less than 0.40 m or the beam's own depth, never more than 0.80 m) and as wide as
    half that depth (0.20–0.40 m)."""
    h_max = min(max(0.40, math.ceil(L / 8 / 0.05 - 1e-9) * 0.05 if L > 0 else 0.40, h), max(0.80, h))
    b_max = min(max(0.20, round(h_max / 2 / 0.05) * 0.05, b), max(0.40, b))
    return round(h_max, 2), round(b_max, 2)


def _fits(As, bar, bw) -> bool:
    """The area can be laid in one row of bars no bigger than BEAM_BAR_MAX."""
    if As <= (bar.n * bar.area if bar and bar.n else 0) + 1e-9:
        return True
    start = bar.d if bar else 12
    for dia in [s_ for s_ in DB_SIZES if start <= s_ <= BEAM_BAR_MAX]:
        if max(2, math.ceil(As / (math.pi * (dia / 10) ** 2 / 4))) <= fit_in_row(bw, dia):
            return True
    return False


def _bars_for(As, bar, kind="DB", b=None):
    """(n, dia) — the same size first, as many as fit in one row of the
    beam (else up to 6), then larger sizes."""
    sizes = DB_SIZES if kind == "DB" else RB_SIZES
    if not math.isfinite(As):                  # the section cannot take the moment at all: the largest bars,
        d = sizes[-1]                          # the caller then deepens the beam (16 Dec, a 22 m archive room)
        return (fit_in_row(b, d) if b else 6), d
    start = bar.d if bar else 12
    for d in [s for s in sizes if s >= start]:
        a1 = math.pi * (d / 10) ** 2 / 4
        n = max(2, math.ceil(As / a1))
        if n <= (fit_in_row(b, d) if b else 6):
            return n, d
    d = sizes[-1]
    return max(2, math.ceil(As / (math.pi * (d / 10) ** 2 / 4))), d


def beam_advice(m, b_) -> list:
    res = m.diagram
    spec = res.spec
    bw, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
    d = R.beam_depth(spec)
    fc, method = b_["fc"], b_["method"]
    top, bot, st = R.parse_bar(spec.get("top")), R.parse_bar(spec.get("bot")), R.parse_bar(spec.get("stir"))
    fy_t, fy_b = C.fy_of(top, b_), C.fy_of(bot, b_)
    cap = C.beam_capacity(spec, b_, fc)
    out = []
    where = f"{res.mark} ({_step(res)})"
    deeper = 0.0
    if res.Mmax > cap["bot"] + 1e-6:
        As = _need_as(res.Mmax, bw, d, fy_b, fc, method)
        if math.isfinite(As):
            n, dia = _bars_for(As, bot, bot.kind if bot else "DB", bw)
            out.append(f"{where}: เพิ่มเหล็กล่างกลางช่วงเป็น {n}-{(bot.kind if bot else 'DB')}{dia} "
                       f"(As ต้องการ {As:.2f} ซม.²)")
        else:
            deeper = max(deeper, _depth_for(res.Mmax, bw, fy_b, fc, method))
    if res.Mmin < 0 and -res.Mmin > cap["top"] + 1e-6:
        As = _need_as(-res.Mmin, bw, d, fy_t, fc, method)
        if math.isfinite(As):
            n, dia = _bars_for(As, top, top.kind if top else "DB", bw)
            out.append(f"{where}: เพิ่มเหล็กบนเหนือหัวเสาเป็น {n}-{(top.kind if top else 'DB')}{dia} "
                       f"ยาวเข้าช่วง L/4 (As ต้องการ {As:.2f} ซม.²)")
        else:
            deeper = max(deeper, _depth_for(-res.Mmin, bw, fy_t, fc, method))
    # As,min (14/fy·bd or 4/3 As) — the calc's own check, so the advice names a fix for it too
    for key_, M_, bar_, fy_ in (("bot", res.Mmax, bot, fy_b), ("top", -min(res.Mmin, 0.0), top, fy_t)):
        if not bar_ or not bar_.n or M_ <= 0 or M_ > cap[key_] + 1e-6:
            continue
        Ar = _need_as(M_, bw, d, fy_, fc, method)
        if not math.isfinite(Ar):
            continue
        amin = C.beam_as_min(Ar, bw, d, fy_, fc)
        if amin > bar_.n * bar_.area + 1e-9:
            n, dia = _bars_for(amin, bar_, bar_.kind, bw)
            out.append(f"{where}: เหล็ก{'ล่าง' if key_ == 'bot' else 'บน'}ไม่ถึง As,min — เพิ่มเป็น {n}-{bar_.kind}{dia} "
                       f"(As,min {amin:.2f} ซม.²)")
    if deeper:
        h_new = math.ceil((deeper + R.cover_of(spec, "beam") + 0.012) * 20) / 20
        out.append(f"{where}: หน้าตัดเล็กเกินไปสำหรับโมเมนต์ — เพิ่มความลึกคานเป็นอย่างน้อย {h_new * 100:.0f} ซม. "
                   f"(หรือกว้างขึ้น) แล้วคำนวณเหล็กใหม่")
    if res.Vmax > cap["V"] + 1e-6:
        phi = 0.85 if method == "SDM" else 1.0
        vc = (0.53 if method == "SDM" else 0.29) * math.sqrt(fc) * bw * 100 * d * 100
        vs_need = res.Vmax / phi - vc
        vs_max = (2.1 if method == "SDM" else 1.32) * math.sqrt(fc) * bw * 100 * d * 100
        if vs_need > vs_max:
            out.append(f"{where}: แรงเฉือนเกินกำลังหน้าตัด — ขยายความกว้าง/ความลึกคาน")
        elif st:
            fyv = C.fy_of(st, b_) if method == "SDM" else C.fs_of(st, b_)
            s = 2 * st.area * fyv * d * 100 / vs_need / 100
            s = min(s, d / 2)
            s = math.floor(s * 40) / 40
            if s >= 0.05:
                out.append(f"{where}: ลดระยะเหล็กปลอกช่วง L/4 จากหัวเสาเป็น {st.kind}{st.d}@{s:.3f}".rstrip("0")
                           + " ม.")
            else:
                big = 9 if st.d < 9 else 12
                out.append(f"{where}: เปลี่ยนเหล็กปลอกเป็น RB{big} (หรือ DB10) แล้วตรวจระยะใหม่")
    return out


def column_advice(m, data, b_) -> list:
    from core import wanic_building as B
    lib = B.library_of(data)
    mark = m.name.split(" ")[0]
    spec = dict(lib.get(mark, {}))
    step = "ขั้น 3 ตอม่อ" if spec.get("kind") == "stump" else "ขั้น 6 เสา"
    dia = m.diagram
    if dia is None or not spec:
        return [f"{mark} ({step}): เพิ่มขนาดเสาหรือเหล็กยืน"]
    Pu, Mu = dia.Pu, dia.Mu

    def ratio_of(sp):
        """P-M ratio of a candidate, its slender magnifier worked out again for its own size."""
        mu, dl = Mu, 1.0
        if hasattr(dia, "M0"):
            _sl, dl = C.column_magnifier(sp, b_, Pu, dia.Lu)
            if dl >= 9.9:
                return 9.9
            mu = dia.M0 * dl
        r_ = C.pm_ratio(C.pm_curve(sp, b_), mu, Pu)
        mxy = getattr(dia, "Mxy", None)
        if mxy and min(mxy) > 1.0:          # the beams of both directions: the load contour too
            r_ = max(r_, C.biaxial_ratio(sp, b_, Pu, mxy[0] * dl, mxy[1] * dl))
        return r_
    main = R.parse_bar(spec.get("main"))
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    kind = main.kind if main else "DB"
    d0 = main.d if main else 12
    for d in [s for s in DB_SIZES if s >= d0]:
        for n in range(max(4, main.n if main else 4), 17, 2):
            if n * math.pi * (d / 10) ** 2 / 4 > 0.025 * b * h * 1e4:     # ρ ≤ 2.5 %: economical
                break
            sp = dict(spec, main=f"{n}-{kind}{d}")
            if ratio_of(sp) <= 1.0:
                return [f"{mark} ({step}): เพิ่มเหล็กยืนเป็น {n}-{kind}{d} (ขนาดเสาเดิม {b * 100:.0f}×{h * 100:.0f} ซม.)"]
    for add in range(1, 9):
        nb, nh = b + 0.05 * add, h + 0.05 * add
        for n in (4, 6, 8):
            sp = dict(spec, b=nb, h=nh, main=f"{n}-{kind}{max(d0, 12)}")
            if ratio_of(sp) <= 1.0:
                return [f"{mark} ({step}): ขยายเสาเป็น {nb * 100:.0f}×{nh * 100:.0f} ซม. "
                        f"เหล็กยืน {n}-{kind}{max(d0, 12)}"]
    return [f"{mark} ({step}): ขยายเสาให้ใหญ่กว่า {b * 100 + 40:.0f} ซม. หรือใช้เสาเหล็ก"]


def slab_advice(row, b_) -> list:
    from core import wanic_calc_cards as CC
    bar = row["bar"]
    t = row["t"]
    mark = row["mark"]
    need = min((s for s in row["s"].values() if s), default=0.0)
    if bar and need >= 0.10:
        return [f"{mark} (ขั้น 5 พื้น): ลดระยะเรียงเหล็กเป็น {bar.kind}{bar.d}@{need:.3f}".rstrip("0")
                + " ม. (ใช้ค่าน้อยสุดของเหล็กบน/ล่างทั้งสองทาง)"]
    for d in (12, 16):
        a1 = math.pi * (d / 10) ** 2 / 4
        s = min(a1 / max(v, 1e-9) for v in row["As"].values())
        s = math.floor(min(s, 3 * t, 0.45) * 40) / 40
        if s >= 0.10:
            return [f"{mark} (ขั้น 5 พื้น): เปลี่ยนเหล็กเป็น DB{d}@{s:.3f}".rstrip("0") + " ม."]
    tmin = 2 * (row["S"] + row["L"]) / 180
    t_new = max(math.ceil(tmin * 100) / 100, t + 0.02)
    return [f"{mark} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {t_new * 100:.0f} ซม. (ไม่น้อยกว่าเส้นรอบรูป/180 = "
            f"{tmin * 100:.1f} ซม.) แล้วตรวจเหล็กใหม่"]


def uplift_side(m, spec: dict, col_b: float = 0.2) -> tuple:
    """(side, tip) for a footing that fails «แรงถอน» (a column pulling up, 15 Dec): the square footing
    whose own weight and the soil over it hold 1.5 × the pull, at the same depth and thickness."""
    T = float(m.qty or 0.0) * 1000.0
    t = float(spec.get("t", 0.3) or 0.3)
    dep = float(spec.get("depth", 1.5) or 1.5)
    side = max(float(spec.get("w", 1.0) or 1.0), float(spec.get("l", 1.0) or 1.0))
    while side < 6.0 and side * side * t * 2400.0 + max(side * side - col_b ** 2, 0.0) * max(dep - t, 0.0) * 1800.0 \
            < 1.5 * T:
        side = round(side + 0.10, 2)
    mark = m.name.split(" ")[0]
    if int(spec.get("piles") or 0):
        return side, (f"{mark} (ขั้น 2 ฐานราก): เสาถูกดึงขึ้น {T / 1000:,.2f} ตัน — เพิ่มเสาเข็มเป็น "
                      f"{int(spec['piles']) + 1} ต้น (ฐานใหญ่ขึ้น หนักขึ้น) ฝังเหล็กเสาเข็มยึดเข้าฐาน "
                      "หรือจัดระยะเสาให้ช่วงคานใกล้เคียงกัน")
    return side, (f"{mark} (ขั้น 2 ฐานราก): เสาถูกดึงขึ้น {T / 1000:,.2f} ตัน — ขยายฐานเป็น {side:.2f} × {side:.2f} ม. "
                  "ให้น้ำหนักฐานและดินถมต้านแรงถอนได้ 1.5 เท่า (หรือจัดระยะเสาให้ช่วงคานใกล้เคียงกัน)")


def footing_advice(row, b_) -> list:
    mark = row["mark"]
    out = []
    load = row["P"] * 1.10                                     # + the footing and soil (about 10 %)
    if row["piles"]:
        pc = row.get("pcap", b_["pile_cap"])
        n = math.ceil(load / (pc * 1000))
        if n > row["piles"]:
            out.append(f"{mark} (ขั้น 2 ฐานราก): เพิ่มเสาเข็มเป็น {n} ต้น ({pc:,.2f} ตัน/ต้น) "
                       "และขยายฐานให้วางเข็มได้")
    else:
        if row["q"] > row["soil"] + 1e-6:
            # the same sizing as «ออกแบบอัตโนมัติ»: the footing's own weight and the soil on it counted
            from core import wanic_autodesign as AU
            side, t_ = AU.footing_side(row["P"], b_["soil"], float(row.get("depth") or 1.5), b_["concrete"])
            fits = (row["P"] + side * side * t_ * b_["concrete"]) / (side * side) <= b_["soil"] * 1000 + 1e-6
            pc = row.get("pcap", b_["pile_cap"])
            n = math.ceil(load / (pc * 1000))
            if fits and side <= 4.0:
                out.append(f"{mark} (ขั้น 2 ฐานราก): ขยายฐานเป็น {side:.2f}×{side:.2f} ม. หนา {t_ * 100:.0f} ซม. "
                           f"หรือใช้เสาเข็ม {n} ต้น ({pc:,.2f} ตัน/ต้น)")
            else:                                  # wider than a house bay can take: piles
                out.append(f"{mark} (ขั้น 2 ฐานราก): ดินรับ {b_['soil']:g} ตัน/ตร.ม. ต้องใช้ฐานแผ่"
                           + (f" {side:.2f}×{side:.2f} ม. หนา {t_ * 100:.0f} ซม." if fits else "ใหญ่เกินกว่าจะรับได้")
                           + f" — ใช้ฐานรากบนเสาเข็ม {n} ต้น ({pc:,.2f} ตัน/ต้น) "
                           "(ขั้น 2 ▸ ชนิดฐานราก: อัตโนมัติ หรือ เสาเข็ม)")
    if row["V2"] > row["Vc2"] or row["V1"] > row["Vc1"]:
        t_new = row["t"] + 0.05
        out.append(f"{mark} (ขั้น 2 ฐานราก): เพิ่มความหนาฐานเป็น {t_new * 100:.0f} ซม. (แรงเฉือนทะลุ/ทางเดียวเกิน)")
    return out


def _eave_ok(eave, sec, nd, cap_use, E, use) -> bool:
    """A new rafter size against the calc's eave cantilever (an L's open corner too, owner 27 Dec): its hogging
    moment w·a²/2 and its tip deflection within 2a/n."""
    if not eave or not sec.get("I"):
        return True
    a_, wg_, wn_, L_, dv_ = eave
    if wg_ * a_ * a_ / 2 > cap_use:
        return False
    d_tip = wn_ * a_ * (4 * a_ * a_ * L_ - L_ ** 3 + 3 * a_ ** 3) / (24 * E * 1e4 * sec["I"] * nd)
    return max(d_tip, 0.0) <= 2 * a_ / dv_ * use


def roof_candidates(m, b_, doubles=None, margin: float = 1.0) -> list | None:
    """[(kg/m, name)] of every section of the member's family that carries its moment and keeps its
    deflection (the calc's own M and deflection, adjusted for the change of weight), within the use limit;
    None for a member that is not a catalogued steel section."""
    from core import wanic_building as B
    label = m.name.split(" ", 1)[1].split(" — ")[0] if " " in m.name else ""
    dbl_ok = "(วางคู่)" in label or "(วางเดี่ยว)" in label
    label = label.replace(" (วางคู่)", "").replace(" (วางเดี่ยว)", "").replace(" (เพิงหมาแหงน)", "")
    res = m.diagram
    if res is None or not res.spans:
        return None
    try:
        cur = C.section(label)
    except Exception:                                      # noqa: BLE001 - not a catalogued section
        return None
    if cur["timber"]:
        return None
    L, w = res.spans[0].L, res.spans[0].w
    E = b_["e_steel"]
    fam = label.split(" ")[0]
    caps = getattr(res, "caps", None) or {}
    use = float(getattr(m, "limit", 1.0) or 1.0) * margin
    nd0 = 2 if "(วางคู่)" in m.name else 1
    kg0, I0 = cur["kg_m"] * nd0, cur["I"] * nd0
    M0 = float(caps.get("M", max(res.Mmax, 1e-9)))
    d0, lim0 = caps.get("defl") or (None, None)
    out = []
    for name, _f, _p in B.steel_presets():
        if not name.startswith(fam):
            continue
        s_ = C.section(name)
        if s_["timber"] or s_["S"] <= 0:
            continue
        for nd in (doubles if doubles is not None else ((1, 2) if dbl_ok else (1,))):
            dk = s_["kg_m"] * nd - kg0
            Mn = M0 + dk * L * L / 8.0
            cap = 0.60 * b_["fy_steel"] * 1e4 * s_["S"] * nd
            if d0 is not None and lim0 and I0 and s_["I"]:
                defl, lim = (d0 + 5 * dk * L ** 4 / (384 * E * 1e4 * I0)) * I0 / (s_["I"] * nd), lim0
            else:
                ww = w - kg0 + s_["kg_m"] * nd
                defl = 5 * ww * L ** 4 / (384 * E * 1e4 * s_["I"] * nd) if s_["I"] else 1e9
                lim = L / b_["defl"]
            if not _eave_ok(caps.get("eave"), s_, nd, cap * use, E, use):
                continue
            if Mn <= cap * use and defl <= lim * use:
                out.append((s_["kg_m"] * nd, name + (" วางคู่" if nd == 2 else ""), s_.get("h", 0)))
    return out


def roof_advice(m, b_) -> list:
    from core import wanic_building as B
    label = m.name.split(" ", 1)[1].split(" — ")[0] if " " in m.name else ""
    dbl_ok = "(วางคู่)" in label or "(วางเดี่ยว)" in label         # a member that can be laid double
    label = label.replace(" (วางคู่)", "").replace(" (วางเดี่ยว)", "").replace(" (เพิงหมาแหงน)", "")
    res = m.diagram
    if res is None or not res.spans:
        return []
    L = res.spans[0].L
    w = res.spans[0].w
    M = max(res.Mmax, 1e-9)
    try:
        cur = C.section(label)
    except Exception:                                      # noqa: BLE001 - not a catalogued section
        return [f"{m.name}: ใช้หน้าตัดที่ใหญ่ขึ้น หรือลดระยะห่าง/ช่วง"]
    if cur["timber"]:
        return [f"{m.name}: ใช้ไม้หน้าตัดใหญ่ขึ้น หรือลดระยะห่าง (ไม้)"]
    E = b_["e_steel"]
    fam = label.split(" ")[0]
    cands = []
    # the calc's own moment and deflection (the wall plate carries point loads, the hip a triangle —
    # not wL²/8): the candidate gets the same M plus its change of weight, the deflection by its I
    caps = getattr(res, "caps", None) or {}
    use = float(getattr(m, "limit", 1.0) or 1.0)
    nd0 = 2 if "(วางคู่)" in m.name else 1
    kg0, I0 = cur["kg_m"] * nd0, cur["I"] * nd0
    M0 = float(caps.get("M", M))
    d0, lim0 = caps.get("defl") or (None, None)
    for name, _f, _p in B.steel_presets():
        if not name.startswith(fam):
            continue
        s = C.section(name)
        if s["timber"] or s["S"] <= 0:
            continue
        for nd in ((1, 2) if dbl_ok else (1,)):                   # single, or two back to back
            dk = s["kg_m"] * nd - kg0
            Mn = M0 + dk * L * L / 8.0
            cap = 0.60 * b_["fy_steel"] * 1e4 * s["S"] * nd
            if d0 is not None and lim0 and I0 and s["I"]:
                defl = (d0 + 5 * dk * L ** 4 / (384 * E * 1e4 * I0)) * I0 / (s["I"] * nd)
                lim = lim0
            else:
                ww = w - kg0 + s["kg_m"] * nd
                defl = 5 * ww * L ** 4 / (384 * E * 1e4 * s["I"] * nd) if s["I"] else 1e9
                lim = L / b_["defl"]
            if not _eave_ok(caps.get("eave"), s, nd, cap * use, E, use):
                continue
            if Mn <= cap * use and defl <= lim * use:
                cands.append((s["kg_m"] * nd, name + (" วางคู่" if nd == 2 else "")))
    same = label + " วางคู่"
    if dbl_ok and "(วางเดี่ยว)" in m.name and any(n_ == same for _k, n_ in cands):
        # the size already bought, laid two back to back: the simplest change (owner, 1 Dec)
        return [f"{m.name}: เปลี่ยนเป็น {same} (ขั้น 7 / แผงออกแบบอาคาร ▸ หลังคา) — ขนาดเดิมประกบ 2 ตัว "
                f"หรือ {min(cands)[1]} (เบาที่สุด)"]
    if cands:
        return [f"{m.name}: เปลี่ยนเป็น {min(cands)[1]} (ขั้น 7 / แผงออกแบบอาคาร ▸ หลังคา) "
                f"หรือลดระยะห่าง/ช่วงลง"]
    return [f"{m.name}: ลดช่วงด้วยค้ำยัน/ตุ๊กตา หรือเปลี่ยนเป็นเหล็กรูปพรรณหน้าตัดใหญ่"]


def advise(res_all, data) -> list:
    """[(member name, [advice…])] for every failing member."""
    from core import wanic_calc_cards as CC
    b_ = res_all["basis"]
    out = []
    for m in res_all["members"]:
        if m.ok:
            continue
        try:
            if m.group == "beam" and m.diagram is not None and hasattr(m.diagram, "spec"):
                tips = beam_advice(m, b_)
            elif m.group == "column":
                tips = column_advice(m, data, b_)
            elif m.group == "roof":
                tips = roof_advice(m, b_)
            elif m.group == "stair":
                from core import wanic_stair as ST
                tips = ST.advice_for(m, res_all, data)
            else:
                tips = []
        except Exception as e:                             # noqa: BLE001 - advice never breaks the calc
            tips = [f"(คำนวณคำแนะนำไม่ได้: {e})"]
        if tips:
            out.append((m.name, tips))
    for row in CC.slab_rows(res_all, data):
        if not row["ok"]:
            out.append((f"พื้น {row['mark']} {row['name']} {row['S']:.2f}×{row['L']:.2f} ม.", slab_advice(row, b_)))
    for row in CC.footing_rows(res_all, data):
        if not row["ok"]:
            tips = footing_advice(row, b_)
            if tips:
                out.append((f"ฐานราก {row['mark']} ที่ ({row['x']:.2f}, {row['y']:.2f})", tips))
    return out


def advice_by_member(res_all, data) -> dict:
    """member name → joined advice text, for every failing row of the
    calculation table (beams, columns, slabs, footings, roof members)."""
    from core import wanic_calc_cards as CC
    import re
    from core import wanic_building as B
    b_ = res_all["basis"]
    out = {}
    slabs = CC.slab_rows(res_all, data)
    feet = CC.footing_rows(res_all, data)
    for m in res_all["members"]:
        if m.ok:
            continue
        try:
            if m.group == "beam" and m.diagram is not None and hasattr(m.diagram, "spec"):
                tips = beam_advice(m, b_)
            elif m.group == "column":
                tips = column_advice(m, data, b_)
            elif m.group == "roof":
                tips = roof_advice(m, b_)
            elif " ทนไฟ ระยะหุ้ม " in m.name:
                tips = [f"{m.name.split(' ')[0]}: {m.note} — กด «แก้ไขให้ผ่าน» (ตั้งระยะหุ้มให้อัตโนมัติ)"]
            elif " ทนไฟ ชั้น " in m.name:
                tips = [f"{m.name.split(' ')[0]}: {m.note} — กด «แก้ไขให้ผ่าน»"]
            elif m.group == "slab" and "พื้นวางบนดิน" in m.name:
                tips = ground_slab_fix(data, m.name.split(" ")[0])[1]
            elif m.group == "slab" and "พื้นสำเร็จรูป" in m.name:
                mark = m.name.split(" ")[0]
                tips = [f"{mark} (ขั้น 5 พื้น — พื้นสำเร็จรูป): ตั้งรุ่นแผ่นเป็น auto ให้โปรแกรมเลือกแผ่นและลวดอัดแรงจาก"
                 "ตาราง CPAC เอง — ถ้าไม่มีรุ่นที่รับได้ ลดช่วงพาดด้วยคานซอย"]
            elif m.group == "slab":
                mark = m.name.split(" ")[0]
                dims = re.search(r"([\d.]+)×([\d.]+) ม\.", m.name)
                rows = [r for r in slabs if r["mark"] == mark and not r["ok"] and (
                    not dims or (abs(r["S"] - float(dims.group(1))) < 0.01 and abs(r["L"] - float(dims.group(2))) < 0.01))]
                tips = slab_advice(rows[0], b_) if rows else []
                mm_t = re.search(r"ต้องหนา ≥ (\d+) ซม", m.note or "")
                if mm_t:
                    tips = tips + [f"{mark} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {mm_t.group(1)} ซม. กันการแอ่นตัว (ACI 9.5)"]
                tips = tips or ["เพิ่มเหล็ก/ความหนาพื้น (ขั้น 5)"]
            elif m.group == "footing" and m.name.startswith("ฐานรากซ้อนกัน"):
                tips = ["ฐานราก (ขั้น 2): ฐานเดี่ยวสองฐานซ้อนกัน — กด «แก้ไขให้ผ่าน» เพื่อออกแบบเป็นฐานรากร่วม (CF) "
                        "รับเสา 2 ต้น จุดศูนย์กลางที่แรงลัพธ์"]
            elif m.group == "footing" and "แรงถอน" in m.name:
                tips = [uplift_side(m, B.library_of(data).get(m.name.split(" ")[0], {}))[1]]
            elif m.group == "footing":
                xy = re.search(r"\(([-\d.]+), ([-\d.]+)\)", m.name)
                rows = [r for r in feet if xy and abs(r["x"] - float(xy.group(1))) < 0.01
                        and abs(r["y"] - float(xy.group(2))) < 0.01]
                tips = footing_advice(rows[0], b_) if rows else ["ขยายฐาน/เพิ่มเสาเข็ม (ขั้น 2)"]
            elif m.group == "stair":
                from core import wanic_stair as ST
                tips = ST.advice_for(m, res_all, data)
            else:
                tips = []
        except Exception as e:                             # noqa: BLE001
            tips = [f"(คำนวณคำแนะนำไม่ได้: {e})"]
        if tips:
            out[m.name] = " · ".join(tips)
    return out


# ---- per mark: the fix of the library mark from its worst member --------------------

class _Worst:
    """A stand-in BeamResult with the worst moments and shear of a mark."""

    def __init__(self, res):
        self.spec, self.mark, self.ground = res.spec, res.mark, res.ground
        self.Mmax, self.Mmin, self.Vmax = res.Mmax, res.Mmin, res.Vmax


def mark_fixes(res_all, data) -> list:
    """[(mark, {field: value}, text)] — one change per library mark that makes
    its worst member pass (beams, columns, slabs, footings)."""
    from core import wanic_building as B
    from core import wanic_calc_cards as CC
    b_ = res_all["basis"]
    fc, method = b_["fc"], b_["method"]
    lib = B.library_of(data)
    out = []
    # beams
    worst = {}
    for m in res_all["members"]:
        r = m.diagram
        if m.group != "beam" or r is None or not hasattr(r, "spec"):
            continue
        if getattr(r, "free", False):                # a free beam is sized on its own (FR.free_fixes)
            continue
        w = worst.setdefault(r.mark, _Worst(r))
        w.Mmax, w.Mmin, w.Vmax = max(w.Mmax, r.Mmax), min(w.Mmin, r.Mmin), max(w.Vmax, r.Vmax)
        w.L = max(getattr(w, "L", 0.0), max((float(getattr(sp_, "L", 0) or 0) for sp_ in (r.spans or [])),
                                            default=0.0))
        dfl = (getattr(r, "caps", None) or {}).get("defl")
        if dfl and dfl[1] and dfl[0] > dfl[1] * C.use_limit(b_) + 1e-9:
            w.defl = True                            # too shallow: deflects beyond L/240
    for mark, w in worst.items():
        spec = dict(lib.get(mark, w.spec))
        cap = C.beam_capacity(spec, b_, fc)
        h_max, b_max = beam_limits(getattr(w, "L", 0.0), float(spec.get("h", 0.4)), float(spec.get("b", 0.2)))
        if getattr(w, "defl", False):
            # the owner (30 Nov): «แก้ให้ผ่าน» — a beam that deflects too much is made deeper
            # (ACI 9.5(a)); the bars follow on the next round for the new depth — never past h_max
            h0 = float(spec.get("h", 0.4))
            if h0 + 0.05 <= h_max + 1e-9:
                h = round(h0 + 0.05, 2)
                spec["h"] = h
                out.append((mark, {"h": h}, f"{mark}: ลึก {h * 100:.0f} ซม. (กันการแอ่นตัวเกิน L/240)"))
                continue
            bot_ = R.parse_bar(spec.get("bot"))           # as deep as it may be: one more bottom bar (stiffer)
            if bot_ and bot_.n and bot_.n < fit_in_row(float(spec.get("b", 0.2)), bot_.d):
                ch_ = {"bot": f"{bot_.n + 1}-{bot_.kind}{bot_.d}"}
                out.append((mark, ch_, f"{mark}: เหล็กล่าง {ch_['bot']} (ลึกเต็มที่ {h0 * 100:.0f} ซม. แล้ว)"))
                continue
        av_short = bool(cap.get("Av")) and w.Vmax > 0.5 * cap["Vc"] and cap["Av_min"] > cap["Av"] + 1e-9
        st0 = R.parse_bar(spec.get("stir"))
        sm0 = C.stir_smax(w.Vmax, cap, fc, float(spec.get("b", 0.2)), b_)
        av_short = av_short or bool(st0 and st0.s and sm0 and st0.s > sm0 + 1e-9)
        d0 = cap["d"]
        for k0, M0 in (("bot", w.Mmax), ("top", -min(w.Mmin, 0))):
            b0 = R.parse_bar(spec.get(k0))
            if b0 and b0.n and M0 > 0 and _need_as(M0, float(spec.get("b", 0.2)), d0, C.fy_of(b0, b_), fc,
                                                   method) > b0.n * b0.area + 1e-9:
                av_short = True
        if w.Mmax <= cap["bot"] and -min(w.Mmin, 0) <= cap["top"] and w.Vmax <= cap["V"] and not av_short:
            continue
        ch = {}
        bw, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        for _round in range(16):
            d = R.beam_depth({**spec, **ch, "h": h})
            top, bot, st = R.parse_bar(spec.get("top")), R.parse_bar(spec.get("bot")), R.parse_bar(spec.get("stir"))
            Ab = _need_as(w.Mmax, bw, d, C.fy_of(bot, b_), fc, method)
            At = _need_as(-min(w.Mmin, 0), bw, d, C.fy_of(top, b_), fc, method)
            # the owner (9 Dec «เสริมเหล็กบน เหล็กล่างก่อน ตามหลักวิศวกรรม หากยังไม่ผ่านให้เพิ่มขนาดคาน แต่ไม่โต
            # จนเกินไป»): bars first — as long as they stay a practical, ductile amount (ρ ≤ 0.5ρb, in one row,
            # ≤ DB20); past that the beam deepens 5 cm at a time to h_max, then widens to b_max
            amax = (0.75 if method == "SDM" else 1.0) * C.rho_bal(fc, C.fy_of(bot, b_)) * bw * 100 * d * 100
            soft = 0.5 * C.rho_bal(fc, C.fy_of(bot, b_)) * bw * 100 * d * 100
            ok_ = math.isfinite(Ab) and math.isfinite(At)
            too_much = (not ok_) or max(Ab, At) > soft or not (_fits(Ab, bot, bw) and _fits(At, top, bw))
            if too_much and (h + 0.05 <= h_max + 1e-9 or bw + 0.05 <= b_max + 1e-9):
                if h + 0.05 <= h_max + 1e-9:
                    h = round(h + 0.05, 2)
                    ch["h"] = spec["h"] = h
                else:
                    bw = round(bw + 0.05, 2)
                    ch["b"] = spec["b"] = bw
                continue
            if not ok_ or (method == "SDM" and max(Ab, At) > amax):     # at the limits and still over ρmax
                h = round(h + 0.05, 2)
                ch["h"] = spec["h"] = h
                if _round < 15:
                    continue
            if Ab > (bot.n * bot.area if bot else 0):
                n, dia = _bars_for(Ab, bot, bot.kind if bot else "DB", bw)
                ch["bot"] = spec["bot"] = f"{n}-{bot.kind if bot else 'DB'}{dia}"
            if At > (top.n * top.area if top else 0):
                n, dia = _bars_for(At, top, top.kind if top else "DB", bw)
                ch["top"] = spec["top"] = f"{n}-{top.kind if top else 'DB'}{dia}"
            cap = C.beam_capacity(spec, b_, fc)
            if w.Vmax > cap["V"] and st:
                phi = 0.85 if method == "SDM" else 1.0
                vc = (0.53 if method == "SDM" else 0.29) * math.sqrt(fc) * bw * 100 * d * 100
                vs = w.Vmax / phi - vc
                vmax = (2.1 if method == "SDM" else 1.32) * math.sqrt(fc) * bw * 100 * d * 100
                if vs > vmax:
                    h = round(h + 0.05, 2)
                    ch["h"] = spec["h"] = h
                    continue
                fyv = C.fy_of(st, b_) if method == "SDM" else C.fs_of(st, b_)
                s_ = math.floor(min(2 * st.area * fyv * d * 100 / vs / 100, d / 2) * 40) / 40
                if s_ < 0.075:
                    st = R.parse_bar(f"RB9@{0.15}")
                    s_ = math.floor(min(2 * st.area * fyv * d * 100 / vs / 100, d / 2) * 40) / 40
                    ch["stir"] = spec["stir"] = f"RB9@{max(s_, 0.05):.3f}".rstrip("0")
                else:
                    ch["stir"] = spec["stir"] = f"{st.kind}{st.d}@{s_:.3f}".rstrip("0")
            # Av ≥ 3.5·bw·s/fy where Vu > Vc/2 (ACI 11.5.5): the spacing closes to s ≤ Av·fy/(3.5·bw)
            cap = C.beam_capacity(spec, b_, fc)
            st = R.parse_bar(spec.get("stir"))
            if st and st.s and cap.get("Av") and w.Vmax > 0.5 * cap["Vc"] and cap["Av_min"] > cap["Av"] + 1e-9:
                s_av = math.floor(2 * st.area * C.fy_of(st, b_) / (3.5 * bw * 100) / 100 * 40) / 40
                if s_av < 0.075:
                    st = R.parse_bar("RB9@0.15")
                    s_av = math.floor(2 * st.area * C.fy_of(st, b_) / (3.5 * bw * 100) / 100 * 40) / 40
                ch["stir"] = spec["stir"] = f"{st.kind}{st.d}@{max(min(s_av, st.s), 0.05):.3f}".rstrip("0")
            # s ≤ d/2 (d/4 at high shear), ACI 11.4.5
            cap = C.beam_capacity(spec, b_, fc)
            st = R.parse_bar(spec.get("stir"))
            sm = C.stir_smax(w.Vmax, cap, fc, bw, b_)
            if st and st.s and sm and st.s > sm + 1e-9:
                ch["stir"] = spec["stir"] = f"{st.kind}{st.d}@{max(math.floor(sm * 40) / 40, 0.05):.3f}".rstrip("0")
            break
        if ch:
            text = ", ".join(f"{_TH.get(k, k)} {v * 100:.0f} ซม." if k == "h" else f"{_TH.get(k, k)} {v}"
                             for k, v in ch.items())
            out.append((mark, ch, f"{mark}: {text}"))
    # columns: the worst P-M of the mark
    worst_c = {}
    for m in res_all["members"]:
        if m.group == "column" and m.diagram is not None:
            mark = m.name.split(" ")[0]
            if mark not in worst_c or m.ratio > worst_c[mark].ratio:
                worst_c[mark] = m
    for mark, m in worst_c.items():
        if m.ok:
            continue
        tip = column_advice(m, data, b_)[0]
        spec = dict(lib.get(mark, {}))
        ch = {}
        import re
        mm = re.search(r"(\d+)×(\d+) ซม\. เหล็กยืน (\d+-[A-Z]+\d+)", tip)
        if mm:
            ch = {"b": int(mm.group(1)) / 100, "h": int(mm.group(2)) / 100, "main": mm.group(3)}
        else:
            mm = re.search(r"เหล็กยืนเป็น (\d+-[A-Z]+\d+)", tip)
            if mm:
                ch = {"main": mm.group(1)}
        if ch:
            out.append((mark, ch, tip))
    # slabs: the smallest spacing any panel of the mark needs
    rows = [r for r in CC.slab_rows(res_all, data) if not r["ok"]]
    by = {}
    for r in rows:
        need = min((x for x in r["s"].values() if x), default=1.0)
        if r["mark"] not in by or need < by[r["mark"]][1]:
            by[r["mark"]] = (r, need)
    for mark, (r, _need) in by.items():
        tip = slab_advice(r, b_)[0]
        import re
        mm = re.search(r"(RB|DB)(\d+)@([\d.]+)", tip)
        if mm:
            out.append((mark, {"bars": f"{mm.group(1)}{mm.group(2)}@{float(mm.group(3)):.3f}".rstrip("0")}, tip))
        else:
            mm = re.search(r"ความหนาพื้นเป็น (\d+) ซม", tip)
            if mm:
                out.append((mark, {"t": int(mm.group(1)) / 100}, tip))
    # slabs thinner than the minimum against deflection (ACI 9.5 / perimeter ÷ 180)
    import re as _re
    thick = {}
    conc_mc = set()
    for m in res_all["members"]:
        if m.group == "slab" and not m.ok:
            mm = _re.search(r"ต้องหนา ≥ (\d+) ซม", m.note or "")
            mk = m.name.split(" ")[0]
            if mm:
                thick[mk] = max(thick.get(mk, 0), int(mm.group(1)))
            elif "Mc = Rbd²" in (m.capacity or "") and not any(r["mark"] == mk for r in rows):
                # the bars are enough but not the concrete (WSD, the moment capped by Mc = R·b·d² — a floor with
                # tiles and other loads on it, 31 Dec): 2 cm thicker, as the bars' own remedy goes
                t0 = float(B.library_of(data).get(mk, {}).get("t", 0.10) or 0.10)
                thick[mk] = max(thick.get(mk, 0), int(round((t0 + 0.02) * 100)))
                conc_mc.add(mk)
    for mk, tn in thick.items():
        tip = (f"{mk} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {tn} ซม. — เหล็กพอ แต่คอนกรีตรับแรงอัดไม่พอ (เกิน Mc = Rbd²)"
               if mk in conc_mc else f"{mk} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {tn} ซม. กันการแอ่นตัว (ACI 9.5)")
        hit = next((i for i, (m_, _c, _t) in enumerate(out) if m_ == mk), None)
        if hit is None:
            out.append((mk, {"t": tn / 100}, tip))
        else:
            m_, ch_, t_ = out[hit]
            out[hit] = (m_, dict(ch_, t=max(float(ch_.get("t", 0)), tn / 100)), t_ + " · " + tip)
    # footings: the most loaded of each mark
    best = {}
    for r in CC.footing_rows(res_all, data):
        if r["mark"] not in best or r["P"] > best[r["mark"]]["P"]:
            best[r["mark"]] = r
    for mark, r in best.items():
        if r["ok"]:
            continue
        load = r["P"] * 1.10
        ch = {}
        if r["piles"]:
            ch["piles"] = max(r["piles"], math.ceil(load / (r.get("pcap", b_["pile_cap"]) * 1000)))
        elif r["q"] > r["soil"] and not r.get("nodes"):       # a CF is sized by wanic_combined
            from core import wanic_autodesign as AU
            side, t_ = AU.footing_side(r["P"], b_["soil"], float(r.get("depth") or 1.5), b_["concrete"],
                                       col_b=float(r.get("c") or 0.2))
            ch["w"] = ch["l"] = side
        _footing_slab(r, ch)
        if ch:
            text = ", ".join(f"{_TH.get(k, k)} {v}" for k, v in ch.items())
            out.append((mark, ch, f"{mark}: {text}"))
    lib_u = B.library_of(data)
    for m in res_all["members"]:                          # a column pulling up its footing (15 Dec)
        if m.group == "footing" and "แรงถอน" in m.name and not m.ok:
            mark = m.name.split(" ")[0]
            side, _tip = uplift_side(m, lib_u.get(mark, {}))
            hit = next((i for i, o in enumerate(out) if o[0] == mark), None)
            np_ = int(lib_u.get(mark, {}).get("piles") or 0)
            if np_:
                if hit is None:
                    out.append((mark, {"piles": np_ + 1}, f"{mark}: เสาเข็ม {np_ + 1} ต้น (แรงถอน)"))
                continue
            if hit is None:
                out.append((mark, {"w": side, "l": side}, f"{mark}: กว้าง {side} ยาว {side} (แรงถอน)"))
            else:
                m_, ch_, t_ = out[hit]
                sd = max(side, float(ch_.get("w", 0) or 0), float(ch_.get("l", 0) or 0))
                out[hit] = (m_, dict(ch_, w=sd, l=sd), t_ + " · แรงถอน")
    lib0 = B.library_of(data)
    bal = []
    for mark, ch, text in out:
        ch2 = balanced_changes(lib0.get(mark, {}), ch)
        if ch2 != ch:
            extra = ", ".join(_fmt(k, v) for k, v in ch2.items() if ch.get(k) != v)
            text = f"{text} · จัดให้สมมาตร/สมดุล: {extra}" if extra else text
        bal.append((mark, ch2 or ch, text))
    return bal


_TH = {"top": "เหล็กบน", "bot": "เหล็กล่าง", "stir": "ปลอก", "h": "ลึก", "main": "เหล็กยืน", "bars": "เหล็กพื้น",
       "t": "หนา (ม.)", "w": "กว้าง (ม.)", "l": "ยาว (ม.)", "piles": "เสาเข็ม (ต้น)", "b": "กว้าง (ม.)"}


def _fmt(k, v) -> str:
    if k in ("h", "b") and isinstance(v, (int, float)):
        return f"{_TH.get(k, k).split(' ')[0]} {v * 100:.0f} ซม."
    if k in ("w", "l", "t") and isinstance(v, (int, float)):
        return f"{_TH.get(k, k).split(' ')[0]} {v:.2f} ม."
    return f"{_TH.get(k, k)} {v}"


def apply_fixes(data, rounds: int = 8) -> list:
    """Change ``data`` until every member passes (footings sized per load and
    grouped, one section for the ground-floor columns and stumps, then the
    per-mark fixes), checked by a fresh analysis each round; one line per
    changed mark. See wanic_autodesign."""
    from core import wanic_autodesign as AU
    return AU.design(data, rounds)["lines"]


def apply_mark_fixes(data, rounds: int = 4) -> list:
    """Apply the per-mark fixes to data["library"] and re-analyse until
    everything passes (the loads change with the sizes), then the detailing
    minimums; returns one line per changed mark with its final values."""
    from core import wanic_building as B
    C.repair_inputs(data)
    before = B.library_of(data)
    for _ in range(rounds):
        res = C.analyse(data)
        fixes = mark_fixes(res, data)
        if not fixes:
            break
        lib = dict((data.get("library") or {}))
        for mark, ch, _text in fixes:
            spec = dict(lib.get(mark) or {})
            spec.update(ch)
            lib[mark] = spec
        data["library"] = lib
    # the detailing minimums (14/fy, ρ ≥ 1 %, 0.0018 bt …) on every mark
    full = B.library_of(data)
    lib = dict(data.get("library") or {})
    for mark, r in R.check_library(full).items():
        if r.ok:
            continue
        new = R.suggest(full[mark])
        ch = {k: v for k, v in new.items() if full[mark].get(k) != v}
        if ch:
            spec = dict(lib.get(mark) or {})
            spec.update(ch)
            lib[mark] = spec
    data["library"] = lib
    # symmetric and balanced, then the detailing checks again on the result
    full = B.library_of(data)
    lib = dict(data.get("library") or {})
    for mark in list(lib):
        spec = full.get(mark)
        if not spec:
            continue
        new = balance_spec(spec)
        if R.check(mark, new).ok is False:
            new = balance_spec(R.suggest(new))
        ch = {k: v for k, v in new.items() if spec.get(k) != v}
        if ch:
            lib[mark] = {**lib[mark], **ch}
    data["library"] = lib
    from core import wanic_stair as ST
    stairs_done = ST.apply_all(data)
    # a stump is never smaller than the column standing on it (nor with fewer bars)
    full = B.library_of(data)
    lib = dict(data.get("library") or {})
    E_ = B.elements(data)
    on = {}
    for c_ in E_["columns"]:
        if c_.get("floor", 0) == 0:
            on[(round(c_["x"], 3), round(c_["y"], 3))] = c_["mark"]
    for st_ in E_["stumps"]:
        cm = on.get((round(st_["x"], 3), round(st_["y"], 3)))
        if not cm:
            continue
        sp_, cp_ = full[st_["mark"]], full[cm]
        ch = {}
        for k in ("b", "h"):
            if float(sp_.get(k, 0)) < float(cp_.get(k, 0)) - 1e-9:
                ch[k] = float(cp_[k])
        sb, cb_ = R.parse_bar(sp_.get("main")), R.parse_bar(cp_.get("main"))
        if sb and cb_ and sb.n * sb.area < cb_.n * cb_.area - 1e-9:
            ch["main"] = cp_["main"]
        if ch:
            lib[st_["mark"]] = {**(lib.get(st_["mark"]) or {}), **ch}
            full = {**full, st_["mark"]: {**sp_, **ch}}
    data["library"] = lib
    after = B.library_of(data)
    step = {"footing": "ขั้น 2 ฐานราก", "stump": "ขั้น 3 ตอม่อ", "slab": "ขั้น 5 พื้น", "column": "ขั้น 6 เสา",
            "beam": "ขั้น 4/6 คาน"}
    out = []
    for mark in sorted(after):
        old, new = before.get(mark, {}), after[mark]
        ch = {k: v for k, v in new.items() if old.get(k) != v}
        if ch:
            was = ", ".join(_fmt(k, old.get(k)) for k in ch if old.get(k) is not None)
            out.append(f"{mark} ({step.get(new.get('kind'), '')}): " + ", ".join(_fmt(k, v) for k, v in ch.items())
                       + (f"  (เดิม {was})" if was else ""))
    return out + stairs_done


# ---- one member: the fields to change so it passes ---------------------------------------

#: roof members checked in compression only (no bending diagram)
AXIAL_ROOF = ("ดั้ง", "ตุ๊กตา", "ค้ำยัน")


def axial_candidate(m, b_) -> str | None:
    """The lightest C or box section that carries the post's load (``m.qty`` kg) over its height (the
    «สูง … ม.» of the demand) within the use limit, KL/r ≤ 200; None when none does."""
    from core import wanic_building as B
    mm = re.search(r"(?:สูง|ยาว) ([\d.]+) ม", m.demand or "")
    if not mm or not m.qty:
        return None
    L, P = float(mm.group(1)), float(m.qty)
    use = float(getattr(m, "limit", 1.0) or 1.0)
    cands = []
    for name, _f, _p in B.steel_presets():
        if not name.startswith(("C ", "□ ")):
            continue
        sec = C.section(name)
        if sec["timber"] or not sec["A"]:
            continue
        cap, klr = C._axial_cap(sec, L, b_)
        if klr <= 200 and P <= cap * use:
            cands.append((sec["kg_m"], name))
    return min(cands)[1] if cands else None


ROOF_KEYS = {"แป": "purlin", "จันทัน": "rafter", "อกไก่": "ridge", "ตะเฆ่สัน": "hip", "ตะเฆ่ราง": "hip", "อะเส": "wallplate", "อเส": "wallplate",
             "ดั้ง": "post", "ขื่อ": "tiebeam", "ตุ๊กตา": "strut", "ค้ำยัน": "strut"}


def _footing_slab(r, ch: dict) -> None:
    """The footing slab (a 9 Dec review): a footing that fails in shear is made at least 5 cm thicker,
    one short of mesh bars gets the spacing that gives the bars it needs."""
    if r["V2"] > r["Vc2"] or r["V1"] > r["Vc1"] or ch.get("w"):
        side = ch.get("w", r["w"])
        t = max(r["t"], math.ceil(max(0.25, side / 5) * 20) / 20)
        if r["V2"] > r["Vc2"] or r["V1"] > r["Vc1"]:
            t = max(t, round(r["t"] + 0.05, 2))
        if t != r["t"]:
            ch["t"] = max(t, ch.get("t", 0))
    bar, need = r.get("bar"), r.get("need", 0)
    if bar and bar.s and ch.get("w") and r.get("w"):
        # a larger footing: its mesh for the new size — at least 0.0018·b·t, and the old need scaled up by
        # the width (16 Dec: a 5.40 m footing kept DB16@0.10 = 53 bars, 54 needed)
        side, t = float(ch["w"]), float(ch.get("t", r["t"]))
        as_ = max(0.0018 * side * 100 * t * 100, float(r.get("As") or 0.0) * side / float(r["w"]))
        width = side - 2 * R.COVER["footing"]
        for d_ in sorted({bar.d, 16, 20, 25}):
            if d_ < bar.d:
                continue
            n_ = math.ceil(as_ / (math.pi * (d_ / 10) ** 2 / 4))
            s_ = math.floor(width / max(n_ - 1, 1) * 40) / 40
            if s_ >= 0.10:
                ch["bars"] = f"{bar.kind}{d_}@{min(s_, 0.30):.3f}".rstrip("0")
                break
    elif bar and bar.s and 0 < need < 999 and r.get("nbar", 0) < need and not ch.get("w"):
        width = min(r["w"], r["l"]) - 2 * R.COVER["footing"]
        s_ = math.floor(width / max(need - 1, 1) * 40) / 40
        if s_ >= 0.10:
            ch["bars"] = f"{bar.kind}{bar.d}@{s_:.3f}".rstrip("0")
        else:
            ch["bars"] = f"{bar.kind}{min(bar.d + 4, 20)}@{max(bar.s, 0.10):.3f}".rstrip("0")


def _footing_change(r, b_) -> dict:
    load = r["P"] * 1.10
    ch = {}
    if r["piles"]:
        n = math.ceil(load / (r.get("pcap", b_["pile_cap"]) * 1000))
        if n > r["piles"]:
            ch["piles"] = n
    elif r["q"] > r["soil"] and not r.get("nodes"):  # a CF: wanic_combined · its own weight and the soil on it counted (wanic_autodesign)
        from core import wanic_autodesign as AU
        side, t_ = AU.footing_side(r["P"], b_["soil"], float(r.get("depth") or 1.5), b_["concrete"],
                                   t_min=float(r["t"] or 0.0), col_b=float(r.get("c") or 0.2))
        ch["w"] = ch["l"] = side
        ch["t"] = max(r["t"], t_)
    _footing_slab(r, ch)
    return ch


def member_fix(res_all, data, m) -> dict | None:
    """What to change for one failing row of the calculation table:
    {"target": "lib" | "setting", "key": mark / settings key, "kind",
     "changes": {field: suggested}, "advice": [text…]} — or None."""
    import re
    from core import wanic_building as B
    from core import wanic_calc_cards as CC
    b_ = res_all["basis"]
    if m.ok:
        return None
    lib = B.library_of(data)
    if " ทนไฟ ระยะหุ้ม " in m.name:                 # ตาราง 18: the cover for the rating
        mark = m.name.split(" ")[0]
        mm = re.search(r"ต้อง ≥ ([\d.]+) ซม", m.capacity or "")
        need = float(mm.group(1)) / 100 if mm else 0.05
        return {"target": "lib", "key": mark, "kind": "column", "changes": {"cover": need},
                "advice": [f"{mark}: {m.note} — ระยะหุ้มเพิ่ม กำลังรับ P-M ของเสาจะลดลงเล็กน้อย"]}
    if " ทนไฟ ชั้น " in m.name:                    # ตาราง 17: the least size for the rating
        mark = m.name.split(" ")[0]
        mm = re.search(r"ต้อง ≥ (\d+) ซม", m.capacity or "")
        need = int(mm.group(1)) / 100 if mm else 0.0
        sp = lib.get(mark, {})
        ch = {"t": need} if m.group == "slab" else \
            {k: max(float(sp.get(k, 0.2) or 0.2), need) for k in ("b", "h")}
        return {"target": "lib", "key": mark, "kind": m.group, "changes": balanced_changes(sp, ch),
                "advice": [f"{mark}: {m.note}"]}
    if m.group in ("beam", "column"):
        # the values that make every member of the mark pass (its worst one)
        mark = m.diagram.mark if m.group == "beam" else m.name.split(" ")[0]
        fixes = [f for f in mark_fixes(res_all, data) if f[0] == mark
                 and lib.get(mark, {}).get("kind") in ((m.group, "stump") if m.group == "column" else (m.group,))]
        tips = beam_advice(m, b_) if m.group == "beam" else column_advice(m, data, b_)
        ch = fixes[0][1] if fixes else {}
        return {"target": "lib", "key": mark, "kind": m.group, "changes": ch, "advice": tips}  # balanced in mark_fixes
    if m.group == "slab" and "พื้นวางบนดิน" in m.name:
        mark = m.name.split(" ")[0]
        ch, tips = ground_slab_fix(data, mark)
        return {"target": "lib", "key": mark, "kind": "slab", "changes": ch, "advice": tips}
    if m.group == "slab" and "พื้นสำเร็จรูป" in m.name:
        mark = m.name.split(" ")[0]
        return {"target": "lib", "key": mark, "kind": "slab", "changes": {"pc_type": "auto"},
                "advice": [f"{mark} (ขั้น 5 พื้น — พื้นสำเร็จรูป): ตั้งรุ่นแผ่นเป็น auto ให้โปรแกรมเลือกแผ่นและลวดอัดแรงจาก"
                 "ตาราง CPAC เอง — ถ้าไม่มีรุ่นที่รับได้ ลดช่วงพาดด้วยคานซอย"]}
    if m.group == "slab":
        mark = m.name.split(" ")[0]
        dims = re.search(r"([\d.]+)×([\d.]+) ม\.", m.name)
        rows = [r for r in CC.slab_rows(res_all, data) if r["mark"] == mark and not r["ok"]]
        # the panel of the mark that needs the closest bars
        rows.sort(key=lambda r: min((x for x in r["s"].values() if x), default=1.0))
        mm_t = re.search(r"ต้องหนา ≥ (\d+) ซม", m.note or "")
        if not rows and not mm_t and "Mc = Rbd²" in (m.capacity or "") and m.ratio > 1:
            # the bars are enough but the concrete is not (WSD: the moment capped by Mc = R·b·d², 31 Dec — a floor
            # with tiles and other loads on it): a thicker slab, 2 cm at a time, as the bars' own remedy does
            from core import wanic_building as B
            t0 = float(B.library_of(data).get(mark, {}).get("t", 0.10) or 0.10)
            t_new = round(t0 + 0.02, 2)
            return {"target": "lib", "key": mark, "kind": "slab", "changes": {"t": t_new},
                    "advice": [f"{mark} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {t_new * 100:.0f} ซม. — เหล็กพอ แต่คอนกรีตรับ"
                               f"แรงอัดไม่พอ (โมเมนต์เกิน Mc = Rbd², วสท. วิธีหน่วยแรงใช้งาน)"]}
        if not rows and not mm_t:
            return {"target": "lib", "key": mark, "kind": "slab", "changes": {}, "advice": []}
        tips = slab_advice(rows[0], b_) if rows else []
        if mm_t:
            tips = tips + [f"{mark} (ขั้น 5 พื้น): เพิ่มความหนาพื้นเป็น {mm_t.group(1)} ซม. กันการแอ่นตัว (ACI 9.5)"]
        ch = {}
        mm = re.search(r"(RB|DB)(\d+)@([\d.]+)", tips[0])
        if mm:
            ch["bars"] = f"{mm.group(1)}{mm.group(2)}@{float(mm.group(3)):.3f}".rstrip("0")
        for tp in tips:
            mm = re.search(r"ความหนาพื้นเป็น (\d+) ซม", tp)
            if mm:
                ch["t"] = max(ch.get("t", 0), int(mm.group(1)) / 100)
        return {"target": "lib", "key": mark, "kind": "slab", "changes": ch, "advice": tips}
    if m.group == "footing" and m.name.startswith("ฐานรากซ้อนกัน"):
        return {"target": "combine", "key": "", "kind": "footing", "changes": {"combine": True},
                "advice": ["ฐานราก (ขั้น 2): ฐานเดี่ยวสองฐานซ้อนกัน — ออกแบบเป็นฐานรากร่วม (CF) รับเสา 2 ต้น "
                           "จุดศูนย์กลางที่แรงลัพธ์"]}
    if m.group == "footing" and "แรงถอน" in m.name:
        mark = m.name.split(" ")[0]
        sp_ = lib.get(mark, {})
        side, tip = uplift_side(m, sp_)
        ch_u = {"piles": int(sp_.get("piles") or 0) + 1} if int(sp_.get("piles") or 0) else {"w": side, "l": side}
        return {"target": "lib", "key": mark, "kind": "footing", "changes": ch_u, "advice": [tip]}
    if m.group == "footing":
        mark = m.name.split(" ")[0]
        xy = re.search(r"\(([-\d.]+), ([-\d.]+)\)", m.name)
        rows = CC.footing_rows(res_all, data)
        here = rows
        if xy:
            x, y = float(xy.group(1)), float(xy.group(2))
            here = [r for r in rows if abs(r["x"] - x) < 0.01 and abs(r["y"] - y) < 0.01] or rows
        worst = max((r for r in rows if r["mark"] == mark), key=lambda r: r["P"], default=here[0])
        return {"target": "lib", "key": mark, "kind": "footing",
                "changes": balanced_changes(lib.get(mark, {}), _footing_change(worst, b_)),
                "advice": footing_advice(here[0], b_)}
    if m.group == "roof" and m.diagram is None and m.name.split(" ")[0] in AXIAL_ROOF:
        # ดั้ง / ตุ๊กตา: a post in compression, no bending diagram — the lightest C or box tube whose Pa
        # carries P at its length with KL/r ≤ 200 (a 45° roof's tall king post, owner 15 Dec)
        word = m.name.split(" ")[0]
        key = ROOF_KEYS.get(word)
        best = axial_candidate(m, b_)
        tips = ([f"{m.name}: เปลี่ยนเป็น {best} (ขั้น 7 / แผงออกแบบอาคาร ▸ หลังคา) — ดั้งสูง KL/r ≤ 200"]
                if best else [f"{m.name}: เพิ่มค้ำยันกลางความสูงดั้ง หรือใช้เหล็กรูปพรรณหน้าตัดใหญ่"])
        return {"target": "setting", "key": key or word, "kind": "roof",
                "changes": {key: best} if key and best else {}, "advice": tips}
    if m.group == "roof":
        tips = roof_advice(m, b_)
        word = m.name.split(" ")[0]
        key = ROOF_KEYS.get(word)
        mm = re.search(r"เปลี่ยนเป็น (.+?) \(", tips[0]) if tips else None
        ch = {key: mm.group(1)} if key and mm else {}
        if key and mm and key in B.DOUBLE_KINDS:                 # วางคู่ / วางเดี่ยว goes with it
            nm = mm.group(1)
            ch = {key: nm.replace(" วางคู่", ""),
                  ("dbl_valley" if word == "ตะเฆ่ราง" else f"dbl_{key}"): nm.endswith(" วางคู่")}
        return {"target": "setting", "key": key or word, "kind": "roof", "changes": ch, "advice": tips}
    if m.group == "stair":
        from core import wanic_stair as ST
        for dz in res_all.get("stairs") or []:
            if m.name.startswith(dz["title"]):
                tips = ST.advice_for(m, res_all, data)
                if "ขนาดขั้น" in m.name:
                    return {"target": "none", "key": "", "kind": "stair", "changes": {}, "advice": tips}
                ch, beam, tips = ST.suggest(dz["st"], B.settings_of(data), b_)
                return {"target": "stair", "key": dz["st"].get("id"), "kind": "stair", "changes": ch,
                        "beam": beam, "current": {"t": dz["t"], "bars": dz["bars"], "temp": dz["temp"]},
                        "beam_now": (dz["beam"] or {}).get("text", ""), "advice": tips}
    return None


# ---- สมมาตรและสมดุล: every change made symmetric and balanced -----------------------------

def balance_spec(spec: dict, keep_shape: bool = False) -> dict:
    """A mark's spec made symmetric and balanced — never weaker (all rounding
    is upward):
    - columns / stumps: a square section (b = h = the larger), the main bars
      a multiple of four (one bar per corner, the same on every face) of one
      size;
    - beams: the top and the bottom bars of the same size (the larger), at
      least two each (the corner bars of the stirrup), two-way symmetric
      about the beam's vertical axis by construction;
    - footings: square (w = l = the larger), the same bars both ways;
    - slabs: the same bars both ways (one ``bars`` entry) — kept."""
    s = dict(spec)
    kind = s.get("kind")
    if kind in ("column", "stump"):
        b, h = float(s.get("b", 0.2)), float(s.get("h", 0.2))
        side = max(b, h)
        square = not keep_shape or abs(b - h) < 1e-9
        if not keep_shape:
            s["b"] = s["h"] = side
        bar = R.parse_bar(s.get("main"))
        if bar:
            step = 4 if square else 2                     # a rectangle: the same on the two long faces
            n = max(4, int(math.ceil(bar.n / float(step))) * step)
            dia = bar.d
            # keep the bars within one row per face (clear ≥ 25 mm / the bar)
            while square and n > 4 and (n // 4 + 1) > fit_in_row(side, dia):
                nxt = [x for x in DB_SIZES if x > dia]
                if not nxt:
                    break
                area = n * bar.area
                dia = nxt[0]
                n = max(4, int(math.ceil(area / (math.pi * (dia / 10) ** 2 / 4) / 4.0)) * 4)
            s["main"] = f"{n}-{bar.kind}{dia}"
    elif kind == "beam":
        top, bot = R.parse_bar(s.get("top")), R.parse_bar(s.get("bot"))
        if top and bot and top.kind == bot.kind:
            dia = max(top.d, bot.d)
            bw = float(s.get("b", 0.2))
            nt, nb = max(2, top.n), max(2, bot.n)
            # the same size top and bottom: fewer bars of the larger size carry no less
            a = math.pi * (dia / 10) ** 2 / 4
            nt = max(2, math.ceil(top.n * top.area / a - 1e-9))
            nb = max(2, math.ceil(bot.n * bot.area / a - 1e-9))
            if max(nt, nb) <= fit_in_row(bw, dia):
                s["top"] = f"{nt}-{top.kind}{dia}"
                s["bot"] = f"{nb}-{bot.kind}{dia}"
    elif kind == "footing":
        w, l = float(s.get("w", 1.0)), float(s.get("l", 1.0))
        # a combined footing (CF) stays long and narrow (10 Dec: squared, two of them overlapped)
        if not keep_shape and not s.get("combined") and \
                (not int(s.get("piles") or 0) or int(s.get("piles") or 0) in (1, 4, 9)):
            s["w"] = s["l"] = max(w, l)
    return s


def balanced_changes(full_before: dict, changes: dict) -> dict:
    """The changes to a mark after making the result symmetric and balanced."""
    after = balance_spec({**full_before, **changes})
    if after.get("kind") and not R.check("?", after).ok:       # the detailing minimums too
        after = balance_spec(R.suggest(after))
    return {k: v for k, v in after.items() if full_before.get(k) != v}


def ground_slab_fix(data, mark: str):
    """พื้นวางบนดิน (Lesson 10): ≥ 10 cm, bars ≥ 0.0025bt spaced ≤ 3t — the lib change and the tip."""
    from core import wanic_building as B
    from core import wanic_rc as R
    sp = B.library_of(data).get(mark, {})
    t = max(float(sp.get("t", 0.10) or 0.10), 0.10)
    bar = R.parse_bar(sp.get("bars") or "RB9@0.20")
    kind, dia = (bar.kind, bar.d) if bar else ("RB", 9)
    area = math.pi * (dia / 10.0) ** 2 / 4
    s_ = min(3 * t, area / (0.0025 * 100 * t * 100))
    s_ = math.floor(s_ * 40 + 1e-9) / 40                          # down to 2.5 cm steps
    bars = f"{kind}{dia}@{s_:.3f}".rstrip("0").rstrip(".")
    return ({"t": t, "bars": bars},
            [f"{mark} (ขั้น 5 พื้น — พื้นวางบนดิน): หนา {t * 100:.0f} ซม. เหล็ก {bars} "
             "(As ≥ 0.0025bt ระยะ ≤ 3t ตาม Lesson 10)"])
