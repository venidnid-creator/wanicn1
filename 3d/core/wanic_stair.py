# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""บันได คสล. — straight, L (a 90° landing) and two-flight (a 180° landing)
stairs: the step sizes against กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) for
dwellings (width ≥ 0.80 m, riser ≤ 0.20 m, going ≥ 0.22 m, one flight ≤
3.00 m high, landing ≥ the stair's width) and the comfort rule 2R + T =
0.60–0.65 m; the waist slab designed as a one-way slab spanning along the
flight (the landing in the same span, carried by a landing beam), SDM or
WSD as the building's basis; the landing beam."""
from __future__ import annotations

import math

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_rc as R

LL_STAIR = 300.0                       # kg/m² — บันได ช่องทางเดิน (กฎกระทรวง ฉบับที่ 6)
DEFAULTS = {"stair_bars": "DB12@0.15", "stair_temp": "RB9@0.15", "stair_ll": LL_STAIR,
            "stair_beam": "0.15x0.35 2-DB12/2-DB12 RB6@0.15"}
COVER = 0.020


def params(s, b_=None) -> dict:
    """The stair settings; with the design basis ``b_`` the live load is never under the law's for the
    building's use (กฎกระทรวง 2566 ข้อ 11 ห้องโถง บันได ช่องทางเดิน: อาคารอยู่อาศัยรวม/หอพัก 400 · สำนักงาน 300 ·
    หอประชุม 500 — owner 14 Dec, the engineer's set «ไม้ขาว»)."""
    out = dict(DEFAULTS)
    for k in DEFAULTS:
        if s.get(k) not in (None, ""):
            out[k] = s[k]
    out["stair_ll"] = float(out["stair_ll"])
    if b_:
        from core import wanic_calc as C
        out["stair_ll"] = max(out["stair_ll"], C.room_live(b_, {"name": "บันได"})[0])
    return out


def beam_spec(text: str) -> dict:
    """«0.15x0.35 2-DB12/2-DB12 RB6@0.15» → a beam spec for beam_capacity."""
    try:
        size, bars, stir = text.split()
        b, h = (float(v) for v in size.lower().split("x"))
        bot, top = bars.split("/")
        return {"b": b, "h": h, "bot": bot, "top": top, "stir": stir}
    except ValueError:
        return {"b": 0.15, "h": 0.35, "bot": "2-DB12", "top": "2-DB12", "stir": "RB6@0.15"}


#: กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) — the stairs, as the DPT's «คู่มือการปฏิบัติตามกฎหมายว่าด้วยการควบคุมอาคาร
#: สำหรับเจ้าพนักงานท้องถิ่น» quotes them (pp. 121–125): ข้อ 23 อาคารอยู่อาศัย · ข้อ 24 อาคารอยู่อาศัยรวม หอพัก
#: สำนักงาน อาคารสาธารณะ อาคารพาณิชย์ โรงงาน และอาคารพิเศษ (owner 29 Dec «นำข้อกำหนดเหล่านี้ใส่ในโปรแกรม»)
LAW_HOUSE = {"clause": "ข้อ 23", "riser": 0.20, "going": 0.22, "width": 0.80, "flight": 3.00, "head": 1.90,
             "why": "อาคารอยู่อาศัย"}
LAW_OTHER = {"clause": "ข้อ 24", "riser": 0.18, "going": 0.25, "width": 1.20, "flight": 4.00, "head": 2.10,
             "why": "อาคารอยู่อาศัยรวม หอพัก สำนักงาน อาคารสาธารณะ อาคารพาณิชย์ โรงงาน อาคารพิเศษ"}
GATHER_ROOMS = ("ห้องประชุม", "หอประชุม", "ห้องบรรยาย")   # ข้อ 24 วรรคสาม: รวมกัน ≥ 500 ตร.ม.
DINING_ROOMS = ("ห้องรับประทานอาหาร", "ห้องอาหาร", "โรงอาหาร", "สถานบริการ")   # ≥ 1,000 ตร.ม.


def law_rule(data, b_=None) -> dict:
    """The stair rule of กฎกระทรวง ฉบับที่ 55 for this building: ข้อ 23 for a house, ข้อ 24 for every other use —
    the width by the floor area above (≤ 300 ตร.ม. 1.20 ม.; more: 1.50 ม. or two stairs of 1.20 ม.) and, for a
    building where many people gather (meeting/lecture rooms ≥ 500 ตร.ม., dining/service ≥ 1,000 ตร.ม. or a floor
    ≥ 2,000 ตร.ม.), at least two stairs of 1.50 ม. or one of 3.00 ม."""
    b_ = b_ or C.basis(data or {})
    use = str((b_ or {}).get("use") or "house")
    units = (data or {}).get("units") or ((data or {}).get("settings") or {}).get("row_units")
    if use == "house" or (units and use == "condo"):
        # a บ้านแถว: every unit its own stair — an อาคารอยู่อาศัย (ข้อ 23), not an อาคารอยู่อาศัยรวม with a shared
        # stair, whatever the rooms' names made the loads' use
        return dict(LAW_HOUSE, note="")
    rule = dict(LAW_OTHER)
    floors = (data or {}).get("floors") or []

    def area(rooms, keys=None):
        return sum(float(r.get("w") or 0) * float(r.get("d") or 0) for r in rooms
                   if keys is None or any(k in str(r.get("name") or "") for k in keys))
    per_floor = [area(f.get("rooms") or []) for f in floors]
    above = sum(per_floor[1:])
    every = [r for f in floors for r in f.get("rooms") or []]
    n_st = max([len(f.get("stairs") or []) for f in floors] + [1])     # the stairs side by side on one floor
    notes = [f"พื้นที่ชั้นเหนือขึ้นไปรวม {above:,.0f} ตร.ม. · บันได {n_st} แห่ง"]
    if area(every, GATHER_ROOMS) >= 500 or area(every, DINING_ROOMS) >= 1000 or max(per_floor or [0]) >= 2000:
        rule["width"] = 1.50 if n_st >= 2 else 3.00
        notes.append("ที่ชุมนุมคนจำนวนมาก: บันไดกว้าง ≥ 1.50 ม. อย่างน้อยสองบันได หรือบันไดเดียวกว้าง ≥ 3.00 ม.")
    elif above > 300:
        rule["width"] = 1.20 if n_st >= 2 else 1.50
        notes.append("พื้นที่ชั้นบนรวมเกิน 300 ตร.ม.: กว้าง ≥ 1.50 ม. หรือสองบันไดกว้างแห่งละ ≥ 1.20 ม.")
    rule["note"] = " · ".join(notes)
    return rule


def geometry_checks(lay, rule=None) -> list:
    """[(item, value, limit, ok)] for the step sizes, in plain Thai, by ``rule`` (law_rule; a house by default)."""
    r_ = rule or LAW_HOUSE
    R_, g, w = lay["R"], lay["g"], lay["w"]
    fl_h = max(f["n"] for f in lay["flights"]) * R_
    blondel = 2 * R_ + g
    rows = [("ลูกตั้ง (ความสูงขั้น)", f"{R_ * 100:.1f} ซม.", f"ไม่เกิน {r_['riser'] * 100:.0f} ซม.",
             R_ <= r_["riser"] + 1e-9),
            ("ลูกนอน (ความกว้างขั้น)", f"{g * 100:.1f} ซม.", f"ไม่น้อยกว่า {r_['going'] * 100:.0f} ซม.",
             g >= r_["going"] - 1e-9),
            ("ความกว้างบันได", f"{w:.2f} ม.", f"ไม่น้อยกว่า {r_['width']:.2f} ม.", w >= r_["width"] - 1e-9),
            ("ความสูงต่อช่วง (ไม่มีชานพัก)", f"{fl_h:.2f} ม.", f"ไม่เกิน {r_['flight']:.2f} ม.",
             fl_h <= r_["flight"] + 1e-9),
            ("เดินสบาย 2R + T", f"{blondel * 100:.1f} ซม.", "60–65 ซม. (แนะนำ)", 0.595 <= blondel <= 0.655)]
    if lay["landings"]:
        rows.insert(4, ("ชานพัก", f"กว้าง/ยาว {w:.2f} ม.", "ไม่น้อยกว่าความกว้างบันได", True))
    return rows


def law_text(rule) -> str:
    """«ลูกตั้ง ≤ 18 ซม. · ลูกนอน ≥ 25 ซม. · กว้าง ≥ 1.20 ม. · ช่วงละ ≤ 4.00 ม.» of the rule."""
    return (f"ลูกตั้ง ≤ {rule['riser'] * 100:.0f} ซม. · ลูกนอน ≥ {rule['going'] * 100:.0f} ซม. · "
            f"กว้าง ≥ {rule['width']:.2f} ม. · ช่วงละ ≤ {rule['flight']:.2f} ม.")


def _capacity(bar, t, b_):
    """φMn per metre width (kg·m/m) and the effective depth."""
    d = t - COVER - (bar.d / 2000.0 if bar else 0.006)
    if not (bar and bar.s):
        return 0.0, d, 0.0
    As = bar.area / bar.s                                  # cm²/m
    fc = b_["fc"]
    if b_["method"] == "SDM":
        a = As * C.fy_of(bar, b_) / (0.85 * fc * 100)
        cap = C.phi(b_, "flex") * As * C.fy_of(bar, b_) * (d * 100 - a / 2) / 100
    else:
        cap = As * C.fs_of(bar, b_) * 0.875 * d * 100 / 100
    return cap, d, As


# ---- บันไดไม้ (QuickDesign STAIR, 9 Dec): ลูกนอนไม้พาดแม่บันไดสองข้าง ----------------------------------
TIMBER = {"fb": 120.0, "fv": 12.0, "E": 120000.0, "rho": 1000.0}   # ไม้เนื้อแข็ง กก./ตร.ซม., กก./ลบ.ม.
TIMBER_DEFAULTS = {"tread": "0.0375x0.25", "stringer": "0.05x0.20"}   # ลูกนอน 1½"×10" · แม่บันได 2"×8"
MATERIALS = {"rc": "คอนกรีตเสริมเหล็ก", "timber": "ไม้"}


def is_timber(st) -> bool:
    return str((st or {}).get("material") or "rc") == "timber"


def _wood(text, dflt):
    try:
        a, b = (float(v) for v in str(text or dflt).lower().replace("×", "x").split("x"))
        return a, b
    except ValueError:
        return _wood(dflt, dflt)


def timber_members(st, lay, s, title, b_=None) -> list:
    """The timber parts of a timber stair (ASD, allowable stresses of TIMBER):
    - ลูกนอน: a plank (thickness × depth along the going) simply supported on the two stringers across the
      stair's width, the walking load on its going and its own weight; bending, shear, deflection L/360;
    - แม่บันได: each of two stringers carries half the width — dead (treads, its own weight, finish) + live
      on the plan, simply supported over the run of the flight (inclined, moments on the plan projection);
      bending, shear 1.5V/A, deflection L/360 along the slope."""
    p = params(s, b_)
    ll = p["stair_ll"]
    w, R_, g = lay["w"], lay["R"], lay["g"]
    tt, tw = _wood(st.get("tread"), TIMBER_DEFAULTS["tread"])          # thickness, width (going)
    sb, sh = _wood(st.get("stringer"), TIMBER_DEFAULTS["stringer"])
    fb, fv, E, rho = TIMBER["fb"], TIMBER["fv"], TIMBER["E"], TIMBER["rho"]
    out = []
    # ลูกนอน: span = width between the stringers' centres
    L = max(0.3, w - sb)
    q = ll * max(tw, g) + rho * tt * tw                                # kg/m along the tread
    M, V = q * L * L / 8, q * L / 2
    S, A, I = tw * 100 * (tt * 100) ** 2 / 6, tw * tt * 1e4, tw * 100 * (tt * 100) ** 3 / 12
    defl = 5 * (q / 100) * (L * 100) ** 4 / (384 * E * I)
    r = max(M * 100 / S / fb, 1.5 * V / A / fv, defl / (L * 100 / 360))
    out.append(C.Member("stair", f"{title} · ลูกนอนไม้ {tt * 100:.1f}×{tw * 100:.0f} ซม.",
                        f"M = {M:,.1f} กก.-ม. · V = {V:,.0f} กก. (ช่วง {L:.2f} ม.)",
                        f"fb = {M * 100 / S:,.0f} ≤ {fb:g} · fv = {1.5 * V / A:,.1f} ≤ {fv:g} กก./ตร.ซม. · "
                        f"Δ {defl * 10:.1f} ≤ {L * 1000 / 360:.1f} มม.", r,
                        f"w = {ll:g}×{max(tw, g):.2f} + น้ำหนักไม้ = {q:,.0f} กก./ม. · ไม้เนื้อแข็ง E {E:,.0f}"))
    # แม่บันได: each flight's run, half the width
    tread_w = rho * tt * tw / g                                         # kg/m² of plan
    for i, f in enumerate(lay["flights"]):
        run = f["L"]
        cos = g / math.hypot(g, R_)
        wl = (ll + tread_w + 30.0) * w / 2 + rho * sb * sh / cos         # kg/m of plan
        M, V = wl * run * run / 8, wl * run / 2
        Ls = run / cos
        S, A, I = sb * 100 * (sh * 100) ** 2 / 6, sb * sh * 1e4, sb * 100 * (sh * 100) ** 3 / 12
        defl = 5 * (wl * cos * cos / 100) * (Ls * 100) ** 4 / (384 * E * I)
        r = max(M * 100 / S / fb, 1.5 * V / A / fv, defl / (Ls * 100 / 360))
        nm = f"{title} · แม่บันไดไม้ {sb * 100:.0f}×{sh * 100:.0f} ซม." + (f" ช่วงที่ {i + 1}" if len(lay["flights"]) > 1 else "")
        out.append(C.Member("stair", nm,
                            f"M = {M:,.0f} กก.-ม. · V = {V:,.0f} กก. (ช่วงราบ {run:.2f} ม. · ตามลาด {Ls:.2f} ม.)",
                            f"fb = {M * 100 / S:,.0f} ≤ {fb:g} · fv = {1.5 * V / A:,.1f} ≤ {fv:g} กก./ตร.ซม. · "
                            f"Δ {defl * 10:.1f} ≤ {Ls * 1000 / 360:.1f} มม.", r,
                            f"แม่บันได 2 ข้าง รับข้างละครึ่งความกว้าง: w = {wl:,.0f} กก./ม. "
                            f"(จร {ll:g} + ลูกนอน {tread_w:.0f} + ราวและยึด 30 กก./ตร.ม.)"))
    return out


def design(st, s, b_, title="บันได", rule=None) -> dict:
    """One stair: its layout, the step checks, every flight's span, loads,
    moments, steel and shear, the landing beam; and Members for the
    calculation table."""
    lay = B.stair_layout(st, s)
    p = params(s, b_)
    D_, L_ = C.factors(b_)
    conc = float(b_.get("concrete", 2400.0))
    t = float(st.get("t") or s["stair_t"])
    R_, g, w = lay["R"], lay["g"], lay["w"]
    cos = g / math.hypot(g, R_)
    fin = float(b_.get("finish", 100.0))
    dead_inc = conc * (t / cos + R_ / 2) + fin * (1 + R_ / g)        # per m² of plan
    dead_land = conc * t + fin
    ll = p["stair_ll"]
    wu_inc = D_ * dead_inc + L_ * ll
    wu_land = D_ * dead_land + L_ * ll
    bar = R.parse_bar(st.get("bars") or p["stair_bars"])
    temp = R.parse_bar(st.get("temp") or p["stair_temp"])
    cap, d, As = _capacity(bar, t, b_)
    fc = b_["fc"]
    sdm = b_["method"] == "SDM"
    vc = (0.85 * 0.53 if sdm else 0.29) * math.sqrt(fc) * 100 * d * 100   # kg per m width
    as_min = (0.0018 if bar and C.fy_of(bar, b_) >= 4000 else 0.0025) * 100 * t * 100
    as_temp = (temp.area / temp.s) if temp and temp.s else 0.0
    as_tmin = (0.0018 if temp and C.fy_of(temp, b_) >= 4000 else 0.0025) * 100 * t * 100
    flights = []
    members = []
    land_R = 0.0                       # kg per m of the landing beam
    n_f = len(lay["flights"])
    for i, f in enumerate(lay["flights"]):
        run = f["L"]
        if n_f == 1:
            span, parts = run, [(0.0, run, wu_inc)]
        elif i == 0:
            span, parts = run + w, [(0.0, run, wu_inc), (run, run + w, wu_land)]
        else:
            span, parts = run + w, [(0.0, w, wu_land), (w, w + run, wu_inc)]
        sp = C.Span(span, 0.0, U=[(a, b, q) for a, b, q in parts])
        res = C.solve_beam([sp])
        Mu, Vu = res.Mmax, res.Vmax
        res.caps = {"M+": cap, "M-": cap, "V": vc, "lab_M": "φMn" if sdm else "Ma",
                    "lab_V": "φVc" if sdm else "Vc"}
        t_min = span / 20.0
        r = max(Mu / cap if cap else 9.9, Vu / vc if vc else 9.9)
        if n_f > 1:
            land_R += res.reactions[1] if i == 0 else res.reactions[0]
        notes = []
        if cap and Mu > cap:
            notes.append(f"โมเมนต์เกินกำลัง {Mu / cap:.2f} เท่า")
        if vc and Vu > vc:
            notes.append(f"แรงเฉือนเกินกำลังคอนกรีต {Vu / vc:.2f} เท่า")
        if t < t_min - 1e-9:
            notes.append(f"ท้องบันไดบางกว่าขั้นต่ำ L/20 = {t_min * 100:.1f} ซม. (กันแอ่นตัว)")
        if As < as_min:
            notes.append(f"เหล็กหลักน้อยกว่าขั้นต่ำ {as_min:.2f} ตร.ซม./ม.")
        if as_temp < as_tmin:
            notes.append(f"เหล็กกันร้าวน้อยกว่าขั้นต่ำ {as_tmin:.2f} ตร.ซม./ม.")
        name = f"{title} · ช่วงที่ {i + 1}" if n_f > 1 else title
        short = As < as_min or as_temp < as_tmin or t < t_min - 1e-9
        flights.append({"i": i + 1, "n": f["n"], "run": run, "span": span, "parts": parts, "res": res,
                        "Mu": Mu, "Vu": Vu, "cap": cap, "vc": vc, "ratio": r, "notes": notes, "t_min": t_min})
        m = C.Member("stair", name, (f"Mu = {Mu:,.0f} กก.-ม./ม. · Vu = {Vu:,.0f} กก./ม." if sdm else f"M = {Mu:,.0f} กก.-ม./ม. · V = {Vu:,.0f} กก./ม.") + f" (ช่วง {span:.2f} ม.)",
                     (f"φMn = {cap:,.0f} ({st.get('bars') or p['stair_bars']}) · φVc = {vc:,.0f}" if sdm else
                      f"M ยอมให้ = {cap:,.0f} ({st.get('bars') or p['stair_bars']}, fs) · Vc ยอมให้ = {vc:,.0f}"),
                     max(r, 1.01) if short else r,
                     "; ".join(notes) or f"wu ลาดเอียง {wu_inc:,.0f} · ชานพัก {wu_land:,.0f} กก./ตร.ม.", res,
                     qty=0.0 if short and r <= 1 else wu_inc, qty_unit="กก./ตร.ม. (คนเดินขึ้นลง/ของ)",
                     qty_factor=L_)
        res.mark, res.spec, res.level, res.axis, res.line, res.z, res.ground = \
            "ST", {"b": 1.0, "h": t}, 0, "x", 0.0, 0.0, False
        members.append(m)
    beam = None
    if n_f > 1:
        bs = beam_spec(p["stair_beam"])
        Lb = (2 * w + B.STAIR_GAP) if lay["type"] == "U" else w
        wb = land_R + D_ * bs["b"] * bs["h"] * conc
        bres = C.solve_beam([C.Span(Lb, wb)])
        bcap = C.beam_capacity(bs, b_, fc)
        bres.caps = {"M+": bcap["bot"], "M-": bcap["top"], "V": bcap["V"], "Vc": bcap["Vc"],
                     "lab_M": "φMn" if sdm else "Ma", "lab_V": "φVn" if sdm else "Va"}
        br = max(bres.Mmax / bcap["bot"] if bcap["bot"] else 9.9, bres.Vmax / bcap["V"] if bcap["V"] else 9.9)
        beam = {"spec": bs, "text": p["stair_beam"], "L": Lb, "w": wb, "res": bres, "ratio": br}
        members.append(C.Member("stair", f"{title} · คานรับชานพัก (BS1)",
                                f"Mu = {bres.Mmax:,.0f} กก.-ม. · Vu = {bres.Vmax:,.0f} กก. (ยาว {Lb:.2f} ม.)",
                                f"φMn {bcap['bot']:,.0f} · φVn {bcap['V']:,.0f} ({p['stair_beam']})", br,
                                f"w = {wb:,.0f} กก./ม. จากบันไดทั้ง {n_f} ช่วง", bres,
                                qty=wb / ((D_ + L_) / 2), qty_unit="กก. ต่อเมตรของคาน"))
    rule = rule or LAW_HOUSE
    geo = geometry_checks(lay, rule)
    bad = [g_ for g_ in geo if not g_[3] and "แนะนำ" not in g_[2]]
    members.insert(0, C.Member("stair", f"{title} · ขนาดขั้น (กฎกระทรวง 55 {rule['clause']})",
                               " · ".join(f"{a} {v}" for a, v, _l, _o in geo[:3]),
                               law_text(rule),
                               max(R_ / rule["riser"], rule["going"] / g, rule["width"] / w,
                                   max(f["n"] for f in lay["flights"]) * R_ / rule["flight"]),
                               ("; ".join(f"{a} {v} ({lim})" for a, v, lim, _o in bad) or "ผ่านทุกข้อ")
                               + f" · {rule['clause']} กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) {rule['why']}"
                               + (f" · {rule['note']}" if rule.get("note") else "")
                               + f" · ระยะดิ่งถึงส่วนต่ำสุดของอาคารเหนือบันได ≥ {rule['head']:.2f} ม."))
    if is_timber(st):                  # บันไดไม้: the timber parts take the place of the slab and its beam
        members = members[:1] + timber_members(st, lay, s, title, b_)
        for f in flights:
            f["ratio"], f["notes"], f["t_min"] = 0.0, [], 0.0
        beam = None
    return {"timber": is_timber(st), "title": title, "layout": lay, "t": t, "dead_inc": dead_inc, "dead_land": dead_land, "ll": ll,
            "wu_inc": wu_inc, "wu_land": wu_land, "sdm": sdm, "bars": st.get("bars") or p["stair_bars"],
            "temp": st.get("temp") or p["stair_temp"], "As": As, "As_min": as_min, "As_temp": as_temp,
            "As_tmin": as_tmin, "d": d, "flights": flights, "beam": beam, "geo": geo, "members": members,
            "cos": cos}


def designs(data, b_=None) -> list:
    """Every stair of the building, designed."""
    E = B.elements(data)
    s = E["settings"]
    b_ = b_ or C.basis(data)
    out = []
    rule = law_rule(data, b_)
    for e in E["stairs"]:
        k = e["floor"]
        title = f"บันได ชั้น {k + 1}→{k + 2} · {B.STAIR_TYPES[B.stair_type(e['st'])].split(' (')[0]}"
        dz = design(e["st"], s, b_, title, rule)
        dz["rule"] = rule
        dz["floor"] = k
        dz["st"] = e["st"]
        out.append(dz)
    return out


BAR_STEPS = ["DB12@0.20", "DB12@0.15", "DB12@0.125", "DB12@0.10", "DB16@0.15", "DB16@0.125", "DB16@0.10",
             "DB20@0.125", "DB20@0.10"]
TEMP_STEPS = ["RB9@0.20", "RB9@0.15", "RB9@0.125", "DB10@0.15", "DB10@0.125", "DB12@0.15"]
BEAM_STEPS = ["0.15x0.35 2-DB12/2-DB12 RB6@0.15", "0.20x0.40 2-DB12/3-DB12 RB6@0.15",
              "0.20x0.40 2-DB16/3-DB16 RB6@0.15", "0.20x0.50 2-DB16/3-DB16 RB9@0.15",
              "0.25x0.50 3-DB16/4-DB16 RB9@0.15", "0.25x0.60 3-DB20/4-DB20 RB9@0.15",
              # the wide stairs of ข้อ 24 (1.50 m flights, 500 kg/m² — DPT-383): the landing beam spans two of them
              "0.30x0.60 4-DB20/5-DB20 RB9@0.10", "0.30x0.70 4-DB25/5-DB25 RB9@0.10",
              "0.40x0.80 5-DB25/6-DB25 RB12@0.10"]


def _passes(dz) -> bool:
    return all(f["ratio"] <= 1.0 for f in dz["flights"]) and dz["As"] >= dz["As_min"] - 1e-9 \
        and dz["As_temp"] >= dz["As_tmin"] - 1e-9 and all(f["t_min"] <= dz["t"] + 1e-9 for f in dz["flights"])


def suggest(st, s, b_) -> tuple:
    """(changes to the stair {"t", "bars", "temp"}, beam spec text or None,
    advice lines) — the thinnest waist ≥ L/20 and the least steel that
    pass; the landing beam's first size that passes."""
    dz = design(st, s, b_)
    span = max(f["span"] for f in dz["flights"])
    t0 = max(dz["t"], math.ceil(span / 20.0 * 100 - 1e-6) / 100)
    best = None
    for k in range(0, 16):
        t = round(t0 + k * 0.01, 2)
        for bars in BAR_STEPS:
            for temp in TEMP_STEPS:
                trial = dict(st, t=t, bars=bars, temp=temp)
                if _passes(design(trial, s, b_)):
                    best = {"t": t, "bars": bars, "temp": temp}
                    break
            if best:
                break
        if best:
            break
    tips = []
    ch = {}
    if best:
        if abs(best["t"] - dz["t"]) > 1e-9:
            ch["t"] = best["t"]
            tips.append(f"เพิ่มความหนาท้องบันไดเป็น {best['t'] * 100:.0f} ซม. (≥ ช่วง {span:.2f} ม. ÷ 20)")
        if best["bars"] != dz["bars"]:
            ch["bars"] = best["bars"]
            tips.append(f"เหล็กหลักตามแนวบันไดเป็น {best['bars']} (เหล็กล่าง วางตามลาดและต่อเข้าชานพัก)")
        if best["temp"] != dz["temp"]:
            ch["temp"] = best["temp"]
            tips.append(f"เหล็กกันร้าว (ตามขวาง) เป็น {best['temp']}")
        if dz["layout"]["type"] == "straight" and span > 3.6:
            tips.append("หรือเปลี่ยนเป็นบันไดตัว L / สองช่วง เพื่อให้ช่วงพาดสั้นลง (มีคานรับชานพัก)")
    else:
        tips.append("ช่วงพาดยาวเกินไป — เปลี่ยนเป็นบันไดตัว L / สองช่วง หรือเพิ่มคานรับกลางช่วง")
    beam = None
    if dz["beam"] and dz["beam"]["ratio"] > 1.0:
        trial = dict(st, **ch)
        for text in BEAM_STEPS:
            s2 = dict(s, stair_beam=text)
            if (design(trial, s2, b_)["beam"] or {}).get("ratio", 9) <= 1.0:
                beam = text
                tips.append(f"คานรับชานพัก BS1 เป็น {text}")
                break
    return ch, beam, tips


def find_stair(data, sid):
    for f in data.get("floors") or []:
        for stp in f.get("stairs") or []:
            if stp.get("id") == sid:
                return stp
    return None


def apply_all(data) -> list:
    """Fix every failing stair in data (the stair dicts and the landing
    beam setting); returns one line per stair changed."""
    b_ = C.basis(data)
    s = B.settings_of(data)
    out = []
    for dz in designs(data, b_):
        if all(m.ok for m in dz["members"][1:]) or dz.get("timber"):
            continue                   # a timber stair: its sizes are the user's (the table says which fail)
        ch, beam, _tips = suggest(dz["st"], s, b_)
        stp = find_stair(data, dz["st"].get("id"))
        if stp is not None and ch:
            stp.update(ch)
        if beam:
            st_ = dict(data.get("settings") or {})
            st_["stair_beam"] = beam
            data["settings"] = st_
            s = B.settings_of(data)
        if ch or beam:
            out.append(f"{dz['title']}: " + " · ".join(
                [f"หนา {ch['t'] * 100:.0f} ซม." if "t" in ch else "", ch.get("bars", ""), ch.get("temp", ""),
                 f"คานชานพัก {beam}" if beam else ""]).strip(" ·").replace(" ·  · ", " · "))
    return out


def advice_for(m, res_all, data) -> list:
    """The advice of a failing stair row of the calculation table."""
    b_ = res_all["basis"]
    s = B.settings_of(data)
    for dz in res_all.get("stairs") or []:
        if m.name.startswith(dz["title"]):
            if dz.get("timber") and "ไม้" in m.name:
                return ["ลูกนอนไม้ไม่ผ่าน — เพิ่มความหนาลูกนอน (เช่น 0.05x0.25) หรือเพิ่มแม่บันไดตัวกลางลดช่วง"
                        if "ลูกนอน" in m.name else
                        "แม่บันไดไม้ไม่ผ่าน — เพิ่มขนาด (เช่น 0.05x0.25 หรือ 0.075x0.25) หรือใส่เสา/คานรับกลางช่วง"]
            if "ขนาดขั้น" in m.name:
                tips = []
                lay = dz["layout"]
                r_ = dz.get("rule") or LAW_HOUSE
                if lay["R"] > r_["riser"] + 1e-9:
                    tips.append(f"ลูกตั้งสูงเกิน {r_['riser'] * 100:.0f} ซม. — ลดค่า «ลูกตั้งสูงสุด» ในค่าอาคาร "
                                f"(ตอนนี้ {lay['R'] * 100:.1f} ซม.)")
                if lay["g"] < r_["going"] - 1e-9:
                    tips.append(f"ลูกนอนแคบกว่า {r_['going'] * 100:.0f} ซม. — เพิ่มค่า «ลูกนอน» ในค่าอาคาร")
                if lay["w"] < r_["width"] - 1e-9:
                    tips.append(f"บันไดแคบกว่า {r_['width']:.2f} ม. ({r_['clause']} กฎกระทรวง 55) — เพิ่มความกว้างบันได"
                                + (" หรือเพิ่มบันไดอีกแห่ง" if r_["width"] > LAW_OTHER["width"] else ""))
                if max(f["n"] for f in lay["flights"]) * lay["R"] > r_["flight"] + 1e-9:
                    tips.append(f"ช่วงเดียวสูงเกิน {r_['flight']:.2f} ม. — เปลี่ยนเป็นบันไดตัว L หรือสองช่วง (มีชานพัก)")
                return tips
            return suggest(dz["st"], s, b_)[2]
    return []


# ---- เหล็กเสริมบันได (owner, 2 Dec: «แก้ไขบันไดให้มีเหล็กเสริมตามหลักวิศวกรรม») -----------------------

def bar_pieces(data) -> list:
    """Every stair's bars as built (the standard stair detail, the bars of its design ``st["bars"]`` /
    ``st["temp"]``): [{"stair", "label", "bar" (R.Bar), "shape", "length", "count", "paths"
    [[(x, y, z)…]]}] —
    - main bars along each flight at the soffit, anchored 0.30 m into the floor / beam at the foot and
      into the landing / floor at the head, turned to run level there;
    - top bars over each support (Ln/4 along the slope + 0.30 m anchorage) under the steps;
    - temperature bars across the width over the main bars, at their spacing along the slope;
    - the landing: a mat both ways at the bottom.
    The 3-D, the BOQ and the cutting list read these."""
    from core import wanic_building as B
    from core import wanic_rc as R
    s = B.settings_of(data)
    E = B.elements(data)
    p = params(s)
    t = float(s["stair_t"])
    c = 0.025
    out = []
    for si, e in enumerate(E["stairs"]):
        st = e["st"]
        if is_timber(st):
            continue                   # บันไดไม้: no reinforcement
        lay = B.stair_layout(st, s)
        tl = B.landing_t(lay, t)
        z = e["floor"] * E["H"]
        bar = R.parse_bar(st.get("bars") or p["stair_bars"])
        temp = R.parse_bar(st.get("temp") or p["stair_temp"])
        if not bar or not bar.s:
            continue
        for fi, f in enumerate(lay["flights"]):
            (x, y), (dx, dy) = f["p0"], f["d"]
            nx, ny = dy, -dx
            w, L, n = f["w"], f["L"], f["n"]
            H = n * lay["R"]
            m = H / L if L else 0.0
            tv = max(t * math.sqrt(1 + m * m), tl if fi < len(lay["flights"]) - 1 else 0.0)
            zz = z + f["z0"]
            d_ = tl if f["z0"] > 1e-6 else 0.0
            cv = c * math.sqrt(1 + m * m)

            def P(u, zr, v, x=x, y=y, dx=dx, dy=dy, nx=nx, ny=ny, zz=zz):
                return (x + dx * u + nx * v, y + dy * u + ny * v, zz + zr)
            zlow = -d_ + c
            u1 = (zlow - cv + tv) / m if m else 0.0
            zh = m * L - tv + cv                            # the main bars' level at the head
            main = [(-0.30, zlow), (max(u1, 0.0), zlow), (L, zh), (L + 0.30, zh)]
            cnt = R.mesh_count(w, bar.s, c)
            vs = [-w / 2 + c + (w - 2 * c) * k / max(cnt - 1, 1) for k in range(cnt)]
            paths = [[P(u, zr, v) for u, zr in main] for v in vs]
            ln = sum(math.dist(a, b) for a, b in zip(main, main[1:]))
            out.append({"stair": si, "label": f"เหล็กหลักบันได ช่วงที่ {fi + 1}", "bar": bar,
                        "shape": "ตามแนวลาด ปลายราบ 0.30 ม. 2 ปลาย", "length": ln, "count": cnt, "paths": paths})
            # top bars at both supports, under the steps (the line through the steps' inner corners)
            Ls = math.hypot(L, H)
            run = (Ls / 4) / math.sqrt(1 + m * m)             # Ln/4 along the slope, in plan
            for which, seg in (("ล่าง", [(-0.30, -c), (0.0, -c), (run, m * run - cv)]),
                               ("บน", [(L - run, m * (L - run) - cv), (L, H - cv), (L + 0.30, H - cv)])):
                lp = sum(math.dist(a, b) for a, b in zip(seg, seg[1:]))
                out.append({"stair": si, "label": f"เหล็กบนเหนือที่รองรับ ({which}) ช่วงที่ {fi + 1}", "bar": bar,
                            "shape": "Ln/4 + ฝัง 0.30 ม.", "length": lp, "count": cnt,
                            "paths": [[P(u, zr, v) for u, zr in seg] for v in vs]})
            if temp and temp.s:
                k_ = max(int((ln - 0.30) / temp.s), 1)
                tp = []
                for j in range(k_ + 1):
                    sdist = 0.15 + j * temp.s                  # along the main bars' path
                    acc = 0.0
                    for a, b in zip(main, main[1:]):
                        sl = math.dist(a, b)
                        if acc + sl >= sdist:
                            f_ = (sdist - acc) / sl
                            q = (a[0] + (b[0] - a[0]) * f_, a[1] + (b[1] - a[1]) * f_ + bar.d / 1000.0 + 0.005)
                            tp.append([P(q[0], q[1], -w / 2 + c), P(q[0], q[1], w / 2 - c)])
                            break
                        acc += sl
                out.append({"stair": si, "label": f"เหล็กกันร้าว ช่วงที่ {fi + 1}", "bar": temp, "shape": "ตรง",
                            "length": w - 2 * c, "count": len(tp), "paths": tp})
        for li, ld in enumerate(lay["landings"]):
            xs = [q[0] for q in ld["pts"]]
            ys = [q[1] for q in ld["pts"]]
            x0_, x1_, y0_, y1_ = min(xs), max(xs), min(ys), max(ys)
            zb = z + ld["z"] - tl + c
            for axis, (A0, A1, B0, B1) in (("x", (x0_, x1_, y0_, y1_)), ("y", (y0_, y1_, x0_, x1_))):
                k_ = R.mesh_count(B1 - B0, bar.s, c)
                ps = []
                for j in range(k_):
                    v = B0 + c + (B1 - B0 - 2 * c) * j / max(k_ - 1, 1)
                    zz_ = zb + (bar.d / 1000.0 if axis == "y" else 0.0)
                    ps.append([(A0 + c, v, zz_), (A1 - c, v, zz_)] if axis == "x" else [(v, A0 + c, zz_), (v, A1 - c, zz_)])
                out.append({"stair": si, "label": f"ตะแกรงชานพัก แนว {axis.upper()}", "bar": bar, "shape": "ตรง",
                            "length": A1 - A0 - 2 * c, "count": k_, "paths": ps})
    return out
