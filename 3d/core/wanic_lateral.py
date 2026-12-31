# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แรงด้านข้าง: earthquake and wind on the building, level by level, and the
columns' check under them.

Earthquake (แรงสถิตเทียบเท่า):
- มยผ. 1301/1302-61 (current): SDS = ⅔·Fa·Ss, SD1 = ⅔·Fv·S1 (Ss, S1 of the
  district from the standard's table; Fa, Fv by the site class), T = 0.02·H
  (RC frame) / min(0.03H, 0.0466·H^0.9) (steel), Sa = SDS (T ≤ SD1/SDS) else SD1/T,
  Cs = Sa·I/R, V = Cs·W, Fx = V·wx·hx^k / Σ wi·hi^k (k 1 → 2 for T 0.5 → 2.5 s);
- กฎกระทรวง 2550 (old, the option): V = Z·I·K·C·S·W, C = 1/(15√T) ≤ 0.12,
  T = 0.09·hn/√D, C·S ≤ 0.14, Ft = 0.07·T·V ≤ 0.25V when T > 0.7 s.

Wind:
- มยผ. 1311-50 (current, static procedure): p = Iw·q·Ce·Cg·Cp, q = ½ρV50²
  (ρ 1.25 kg/m³) by the wind zone, Ce of the terrain, Cg = 2.0, Cp 0.8
  windward + 0.5 leeward;
- กฎกระทรวง ฉบับที่ 6 (2527) (old): 50 / 80 / 120 / 160 kg/m² by height
  (≤ 10 / 10–20 / 20–40 / > 40 m).

The weights W are the dead loads from the gravity analysis (the same
load path, level by level). Each storey's shear is shared equally by its
columns (a frame of equal columns), the column moment V·h/2, checked with
the gravity load on its P-M curve by กฎกระทรวงกำหนดการออกแบบโครงสร้าง
อาคาร พ.ศ. 2566 ข้อ 7: U = 0.75(1.4D + 1.7L) + 1.0E and 0.9D + 1.0E
(earthquake), U = 0.75(1.4D + 1.7L) + 1.6W and 0.9D + 1.6W (wind) — the
light axial load with the full lateral moment is the second case.

The provinces under กฎกระทรวงแผ่นดินไหว 2564 (ประกาศ มท. 2567 ผนวก ข,
43 จังหวัด, บริเวณ 1–3) switch the earthquake on by themselves; the Ss / S1
of the district (มยผ. 1301/1302-61) are then entered — conservative values
by area stand in until they are."""
from __future__ import annotations

import math

#: Site coefficients (มยผ. 1301/1302-61 = ASCE 7) — Ss 0.25 … 1.25, S1 0.1 … 0.5
FA = {"A": (0.8,) * 5, "B": (1.0,) * 5, "C": (1.2, 1.2, 1.1, 1.0, 1.0), "D": (1.6, 1.4, 1.2, 1.1, 1.0),
      "E": (2.5, 1.7, 1.2, 0.9, 0.9)}
FV = {"A": (0.8,) * 5, "B": (1.0,) * 5, "C": (1.7, 1.6, 1.5, 1.4, 1.3), "D": (2.4, 2.0, 1.8, 1.6, 1.5),
      "E": (3.5, 3.2, 2.8, 2.4, 2.4)}
SITE_TH = {"A": "A หินแข็ง", "B": "B หิน", "C": "C ดินแข็งมาก/หินอ่อน", "D": "D ดินแข็ง", "E": "E ดินอ่อน"}
#: R (response modification) — the frame systems of มยผ. 1301/1302-61
SYSTEMS = {"rc_omf": ("โครงต้านแรงดัด คสล. ความเหนียวธรรมดา", 3.0),
           "rc_imf": ("โครงต้านแรงดัด คสล. ความเหนียวปานกลาง", 5.0),
           "rc_smf": ("โครงต้านแรงดัด คสล. ความเหนียวพิเศษ", 8.0),
           "steel_omf": ("โครงต้านแรงดัดเหล็ก ความเหนียวธรรมดา", 3.5)}
#: the old Z by zone, and K by system (กฎกระทรวง 2550)
ZONE_Z = {"0": 0.0, "1": 0.1875, "2": 0.375, "3": 0.75, "4": 1.0}
K_OLD = {"rc_omf": 1.0, "rc_imf": 0.8, "rc_smf": 0.67, "steel_omf": 1.0}
#: basic wind speed V50 (m/s) and the typhoon factor by wind zone (มยผ. 1311-50)
WIND_ZONES = {"1": (25.0, 1.0), "2": (27.0, 1.0), "3": (29.0, 1.0), "4A": (25.0, 1.2), "4B": (25.0, 1.08)}

#: ประกาศกระทรวงมหาดไทย 2567 ผนวก ข — the provinces of กฎกระทรวงแผ่นดินไหว 2564
SEISMIC_AREAS = {
    1: ("กระบี่", "ชุมพร", "ตรัง", "นครพนม", "นครศรีธรรมราช", "บึงกาฬ", "ประจวบคีรีขันธ์", "พิษณุโลก", "เพชรบุรี",
        "เลย", "สงขลา", "สตูล", "สุราษฎร์ธานี", "หนองคาย"),
    2: ("กรุงเทพมหานคร", "กำแพงเพชร", "ชัยนาท", "นครปฐม", "นครสวรรค์", "นนทบุรี", "ปทุมธานี", "พระนครศรีอยุธยา",
        "พังงา", "ภูเก็ต", "ระนอง", "ราชบุรี", "สมุทรปราการ", "สมุทรสงคราม", "สมุทรสาคร", "สุพรรณบุรี", "อุทัยธานี"),
    3: ("กาญจนบุรี", "เชียงราย", "เชียงใหม่", "ตาก", "น่าน", "พะเยา", "แพร่", "แม่ฮ่องสอน", "ลำปาง", "ลำพูน",
        "สุโขทัย", "อุตรดิตถ์"),
}
#: conservative stand-ins by area until the district's Ss / S1 (มยผ. 1301/1302-61) are entered
AREA_DEFAULTS = {1: {"Ss": 0.50, "S1": 0.15, "site": "D"}, 2: {"Ss": 0.40, "S1": 0.15, "site": "E"},
                 3: {"Ss": 1.00, "S1": 0.30, "site": "D"}}


#: the provinces of the southern peninsula and the gulf coast where มยผ. 1311-50 ตารางที่ ก-1 puts whole
#: provinces or some of their districts in the typhoon groups 4A / 4B. Until the user picks the group of
#: the district (the lateral dialog) these take the severest, 4A (V50 25 m/s × TF 1.2 — over group 3's
#: 29 m/s), and the book says so (10 Dec review: the program used group 1 everywhere)
TYPHOON_PROVINCES = ("เพชรบุรี", "ประจวบคีรีขันธ์", "ชุมพร", "ระนอง", "สุราษฎร์ธานี", "พังงา", "ภูเก็ต", "กระบี่",
                     "นครศรีธรรมราช", "ตรัง", "พัทลุง", "สตูล", "สงขลา", "ปัตตานี", "ยะลา", "นราธิวาส")


def wind_zone_of(province: str) -> str:
    p = str(province or "").replace("จังหวัด", "").replace("จ.", "").strip()
    return "4A" if p in TYPHOON_PROVINCES else "1"


def seismic_area(province: str) -> int:
    """บริเวณ 1/2/3 of กฎกระทรวงแผ่นดินไหว 2564, 0 outside it."""
    p = str(province or "").replace("จังหวัด", "").replace("จ.", "").strip()
    if p in ("กรุงเทพฯ", "กทม.", "กทม", "กรุงเทพ"):
        p = "กรุงเทพมหานคร"
    for area, names in SEISMIC_AREAS.items():
        if p in names:
            return area
    return 0


DEFAULTS = {"eq_on": False, "standard": "new", "Ss": 0.25, "S1": 0.08, "site": "D", "system": "rc_omf", "I": 1.0,
            "zone": "1", "S_old": 1.2, "wind_std": "new", "wind_zone": "1", "terrain": "A", "Iw": 1.0}


def _interp(table, v, steps):
    if v <= steps[0]:
        return table[0]
    for (a, b), (fa, fb) in zip(zip(steps, steps[1:]), zip(table, table[1:])):
        if v <= b:
            return fa + (fb - fa) * (v - a) / (b - a)
    return table[-1]


def site_factors(site: str, Ss: float, S1: float) -> tuple:
    return (_interp(FA[site], Ss, (0.25, 0.5, 0.75, 1.0, 1.25)),
            _interp(FV[site], S1, (0.1, 0.2, 0.3, 0.4, 0.5)))


def params_of(data) -> dict:
    """The lateral parameters; in a province of the seismic law the
    earthquake is on unless the user turned it off, with the area's
    stand-in Ss / S1 until the district's are entered."""
    own = dict((data or {}).get("lateral") or {})
    from core import wanic_province as PV
    area = seismic_area(PV.site_of(data))
    base = dict(DEFAULTS)
    if area:
        base.update(eq_on=True, **AREA_DEFAULTS[area])
    site = PV.site_of(data)
    base["wind_zone"] = wind_zone_of(site)
    # มยผ. 1301/1302-61 ตารางที่ 1.4-1 / หัวข้อ 1.4.5.2 (owner 26 Dec, the standard's PDF): the district's own
    # Ss, S1 — or the Bangkok basin's zone — in place of the area's stand-in
    from core import wanic_seismic_map as SM
    dist = str(own.get("district") or "") or SM.district_in(site, _place_text(data))
    zone = SM.basin_zone(site, dist) if site else 0
    tab = None if zone else (SM.ss_s1(site, dist) if site else None)
    if tab:
        base.update(Ss=tab["Ss"], S1=tab["S1"])
    out = {**base, **own}
    if own.get("district") and tab:
        out.update(Ss=tab["Ss"], S1=tab["S1"])
    out["area"] = area
    out["district"] = dist
    out["basin_zone"] = 0 if ("Ss" in own and "S1" in own and not own.get("district")) else zone
    out["ss_from"] = ("user" if ("Ss" in own and "S1" in own and not own.get("district")) else
                      f"basin {zone}" if zone else (tab["how"] if tab else ""))
    out["wind_assumed"] = "wind_zone" not in own and out["wind_zone"] == "4A"
    out["ss_assumed"] = bool(area) and not ("Ss" in own and "S1" in own) and not tab and not zone
    return out


def _place_text(data) -> str:
    d = data or {}
    return " ".join(str(t or "") for t in ((d.get("drawing_info") or {}).get("location"),
                                           (d.get("calc") or {}).get("place"),
                                           ((d.get("takeoff") or {}).get("settings") or {}).get("location")))


def design_sds_sd1(p) -> dict:
    """{"SDS", "SD1", "Fa", "Fv", "zone", "damp"}: ⅔·Fa·Ss, ⅔·Fv·S1 — or in the Bangkok basin the zone's design
    values straight from ตารางที่ 1.4-5 (5 %, RC up to 60 m) / 1.4-4 (2.5 %, steel or taller), soft clay included."""
    zone = int(p.get("basin_zone") or 0)
    if zone:
        from core import wanic_seismic_map as SM
        steel = str(p.get("system") or "").startswith("steel")
        damp = 2.5 if (steel or float(p.get("height") or 0.0) > 60.0) else 5.0
        v = SM.basin_values(zone, damp)
        return {"SDS": v["SDS"], "SD1": v["SD1"], "Fa": 1.0, "Fv": 1.0, "zone": zone, "damp": damp}
    Fa, Fv = site_factors(p["site"], float(p["Ss"]), float(p["S1"]))
    return {"SDS": 2 / 3 * Fa * float(p["Ss"]), "SD1": 2 / 3 * Fv * float(p["S1"]), "Fa": Fa, "Fv": Fv,
            "zone": 0, "damp": 5.0}


def wanted(data) -> bool:
    """The lateral check runs: the user set it up («แรงด้านข้าง…»), or the job stands in a province of
    กฎกระทรวงแผ่นดินไหว 2564 — automatic there, as the book says (10 Dec review: it ran only after the
    dialog was opened, so a house in พังงา had no earthquake check)."""
    from core import wanic_province as PV
    return bool((data or {}).get("lateral")) or seismic_area(PV.site_of(data)) > 0


def level_weights(data) -> list:
    """[(level, height m, W kg)] — the dead weight hung at each floor and
    the roof, from the gravity load path (no live load)."""
    from core import wanic_calc as C
    calc = dict((data or {}).get("calc") or {})
    calc.update(method="WSD", ll_floor=0.0, ll_roof=0.0)
    res = C.analyse({**(data or {}), "calc": calc})
    by = {}
    for c in res["cards"]:
        by[c["floor"]] = by.get(c["floor"], 0.0) + c["P"]
    n = max((f for f in by if f >= 0), default=-1) + 1
    from core import wanic_building as B
    H = float(B.settings_of(data or {})["floor_h"])
    out = []
    for j in range(1, n + 1):
        W = by.get(j - 1, 0.0) - by.get(j, 0.0)
        out.append((j, j * H, max(W, 0.0)))
    return out


def plan_size(data) -> tuple:
    from core import wanic_building as B
    from core import wanic_rc as R
    xs, ys = R.grid_axes(B.elements(data or {}))
    return (max(xs) - min(xs) if xs else 8.0), (max(ys) - min(ys) if ys else 8.0)


def seismic(p: dict, levels: list, D: float) -> dict:
    """{"V", "T", "C" (the coefficient), "F": [per level], "text"}; D the plan
    depth along the shaking (m), used by the old T."""
    W = sum(w for _j, _h, w in levels)
    if not p.get("eq_on"):
        return {"V": 0.0, "W": W, "T": 0.0, "C": 0.0, "F": [0.0] * len(levels),
                "text": "ไม่คิดแรงแผ่นดินไหว (นอกพื้นที่บังคับใช้ หรือยังไม่ได้กรอกค่า Ss / S1 ตามอำเภอ)"}
    hn = max((h for _j, h, _w in levels), default=3.0)
    steel = p["system"].startswith("steel")
    if p["standard"] == "new":
        dz = design_sds_sd1({**p, "height": hn})
        Fa, Fv, SDS, SD1 = dz["Fa"], dz["Fv"], dz["SDS"], dz["SD1"]
        # มยผ. 1301/1302-61: T ≈ 0.02H (RC frame), 0.03H (steel frame); the steel one also
        # bounded by ASCE 7's 0.0466H^0.9 — the shorter T, the larger Sa (safe side)
        T = min(0.03 * hn, 0.0466 * hn ** 0.9) if steel else 0.02 * hn
        Ts = SD1 / SDS if SDS else 0.0
        if dz["zone"]:
            from core import wanic_seismic_map as SM
            Sa = SM.basin_sa(dz["zone"], T, dz["damp"])
        else:
            Sa = SDS if T <= Ts else (SD1 / T if T else SDS)
        R = SYSTEMS[p["system"]][1]
        Cs = Sa * p["I"] / R
        # the lower bounds of the standard (from ASCE 7-05 12.8-5/-6): Cs ≥ 0.044·SDS·I ≥ 0.01,
        # and Cs ≥ 0.5·S1·I/R where S1 ≥ 0.6 g
        Cs = max(Cs, 0.044 * SDS * p["I"], 0.01)
        if p["S1"] >= 0.6:
            Cs = max(Cs, 0.5 * p["S1"] * p["I"] / R)
        V = Cs * W
        k = 1.0 if T <= 0.5 else (2.0 if T >= 2.5 else 1 + (T - 0.5) / 2)
        Ft = 0.0
        if dz["zone"]:
            head = (f"มยผ. 1301/1302-61 · แอ่งกรุงเทพฯ โซน {dz['zone']} (ตารางที่ "
                    f"{'1.4-5 ความหน่วง 5%' if dz['damp'] >= 4 else '1.4-4 ความหน่วง 2.5%'}, รวมผลดินอ่อนแล้ว) · ")
        else:
            src = {"district": f"อ.{p.get('district')} ตารางที่ 1.4-1",
                   "province max": "ค่าสูงสุดของจังหวัด ตารางที่ 1.4-1 (ยังไม่ระบุอำเภอ)"}.get(p.get("ss_from"), "")
            head = (f"มยผ. 1301/1302-61 · ชั้นดิน {p['site']} · Ss {p['Ss']:g} S1 {p['S1']:g}"
                    f"{f' ({src})' if src else ''} → Fa {Fa:.2f} Fv {Fv:.2f} · ")
        text = head + (f"SDS {SDS:.3f} SD1 {SD1:.3f} · T = {T:.3f} วินาที · Sa {Sa:.3f} · R {R:g} · I {p['I']:g} · "
                       f"Cs = {Cs:.4f}")
        if p.get("ss_assumed"):
            text += (f" · ⚠ Ss/S1 เป็นค่าแทนของบริเวณ {p.get('area')} (ค่อนข้างปลอดภัย) — ให้กรอกค่าตามอำเภอจาก"
                     " มยผ. 1301/1302-61 ในหน้า «แรงด้านข้าง» แล้วคำนวณใหม่")
    else:
        T = 0.09 * hn / math.sqrt(max(D, 1.0))
        Cc = min(1 / (15 * math.sqrt(T)), 0.12)
        S = p["S_old"]
        CS = min(Cc * S, 0.14)
        Z, K = ZONE_Z[p["zone"]], K_OLD[p["system"]]
        Cs = Z * p["I"] * K * CS
        V = Cs * W
        k = 1.0
        Ft = min(0.07 * T * V, 0.25 * V) if T > 0.7 else 0.0
        text = (f"กฎกระทรวง 2550 (สูตรเดิม) · เขต {p['zone']} Z {Z:g} · I {p['I']:g} · K {K:g} · T = 0.09hn/√D = "
                f"{T:.3f} วินาที · C {Cc:.4f} · S {S:g} (CS ≤ 0.14) · V = ZIKCSW → {Cs:.4f}·W")
    den = sum(w * h ** k for _j, h, w in levels) or 1.0
    F = [(V - Ft) * w * h ** k / den for _j, h, w in levels]
    if F:
        F[-1] += Ft
    return {"V": V, "W": W, "T": T, "C": Cs, "F": F, "text": text}


def wind(p: dict, levels: list, B_: float, top_extra: float = 0.0) -> dict:
    """The wind across a face B_ (m) wide: {"V", "F": [per level], "p": [kg/m²], "text"};
    ``top_extra`` the height above the top level that catches wind (the
    roof's average projected height), hung on the top level."""
    H = levels[0][1] if levels else 3.0
    F, ps = [], []
    for idx, (_j, h, _w) in enumerate(levels):
        hb = levels[idx - 1][1] if idx else 0.0
        trib = (h - hb) / 2 + ((levels[idx + 1][1] - h) / 2 if idx + 1 < len(levels) else top_extra)
        if p["wind_std"] == "new":
            V50, Tf = WIND_ZONES[p["wind_zone"]]
            q = 0.5 * 1.25 * V50 ** 2 / 9.81                       # kg/m²
            Ce = max((h / 10) ** 0.2, 0.9) if p["terrain"] == "A" else max(0.7 * (h / 12) ** 0.3, 0.7)
            pr = p["Iw"] * q * Tf * Ce * 2.0 * (0.8 + 0.5)
        else:
            pr = 50.0 if h <= 10 else 80.0 if h <= 20 else 120.0 if h <= 40 else 160.0
        ps.append(pr)
        F.append(pr * trib * B_)
    if p["wind_std"] == "new":
        V50, Tf = WIND_ZONES[p["wind_zone"]]
        q = 0.5 * 1.25 * V50 ** 2 / 9.81
        text = (f"มยผ. 1311-50 · เขตลม {p['wind_zone']} V50 {V50:g} ม./วินาที · q = {q:.1f} กก./ตร.ม. · TF {Tf:g} · "
                f"ภูมิประเทศ {'A โล่ง' if p['terrain'] == 'A' else 'B ชานเมือง'} · Iw {p['Iw']:g} · Cg 2.0 · "
                f"Cp 0.8 + 0.5" + (" · จังหวัดชายฝั่งภาคใต้: ใช้กลุ่ม 4A (รุนแรงสุด) จนกว่าจะเลือกกลุ่มของอำเภอ"
                                   "ตาม มยผ. 1311-50 ตารางที่ ก-1" if p.get("wind_assumed") else ""))
    else:
        text = "กฎกระทรวง ฉบับที่ 6 (2527) (สูตรเดิม) · ≤10 ม. 50 · 10–20 ม. 80 · 20–40 ม. 120 · >40 ม. 160 กก./ตร.ม."
    return {"V": sum(F), "F": F, "p": ps, "text": text, "H": H}


def analyse(data) -> dict:
    """Both actions in both directions and the column checks."""
    from core import wanic_calc as C
    p = params_of(data)
    lv = level_weights(data)
    Lx, Ly = plan_size(data)
    eq = {"X": seismic(p, lv, Lx), "Y": seismic(p, lv, Ly)}
    from core import wanic_building as B
    s_ = B.settings_of(data or {})
    rise = 0.0
    if s_.get("roof") in B.ROOF_TYPES:
        rise = min(Lx, Ly) / 2 * math.tan(math.radians(float(s_.get("pitch", 20) or 20)))
    # wind along X loads the face Ly wide (and the roof's gable / slope above it, half its rise on average)
    wd = {"X": wind(p, lv, Ly, rise / 2), "Y": wind(p, lv, Lx, rise / 2)}
    grav = C.analyse(data)
    b_ = grav["basis"]
    H = float(B.settings_of(data or {})["floor_h"])
    checks = []
    nfl = len(lv)
    # ข12: the frames of each direction share the force by their stiffness
    # (rigid floor), not every column an equal share; the sway moments magnified by δs = 1/(1 − Q)
    from core import wanic_frame as FR
    acts_all = (("แผ่นดินไหว", eq, 1.0), ("ลม", wd, 1.6)) if p.get("eq_on") else (("ลม", wd, 1.6),)
    fr = {}
    for act, res_, _fac in acts_all:
        for d_ in ("X", "Y"):
            try:
                fr[(act, d_)] = FR.frames(data, d_, res_[d_]["F"], float(b_.get("fc", 240) or 240))
            except Exception:                     # noqa: BLE001 -- singular / no numpy: equal shares
                fr[(act, d_)] = None
    drift = {}
    if p.get("eq_on") and p.get("standard") == "new":
        Cd = FR.CD.get(p["system"], 2.5)
        for d_ in ("X", "Y"):
            f_ = fr.get(("แผ่นดินไหว", d_))
            if f_:
                F = eq[d_]["F"]
                V = [sum(F[k:]) for k in range(len(F))]
                P_above = [sum(w for _j, _h, w in lv[k:]) for k in range(len(lv))]
                drift[d_] = FR.drifts(f_["delta"], H, Cd, float(p["I"]), V, P_above)
    tf = {}
    if p.get("eq_on"):                                  # the storey's twist on each column (มยผ. 1301/1302-61 ข้อ 3.5)
        try:
            from core import wanic_eq_global as EQG
            tf = EQG.torsion_factors(data, p)
        except Exception:                               # noqa: BLE001
            tf = {}
    for f in range(nfl):
        cols = [c for c in grav["cards"] if c["floor"] == f]
        if not cols:
            continue
        # กฎกระทรวง 2566 ข้อ 7 (2)(3): 1.0E / 1.6W on 0.75(1.4D + 1.7L) and on 0.9D
        acts = (("แผ่นดินไหว", eq, 1.0), ("ลม", wd, 1.6)) if p.get("eq_on") else (("ลม", wd, 1.6),)
        for act, res, fac in acts:
            for d_ in ("X", "Y"):
                Vs = sum(res[d_]["F"][f:])                       # the storey shear under level f+1 and up
                f_ = fr.get((act, d_))
                # โครงเซ (9 Dec «เสาโครงเซ»): the storey's stability index Q = ΣP·Δo/(Vus·lc) from the
                # frame's own elastic drift under these forces, the sway moments magnified by
                # δs = 1/(1 − Q) ≥ 1 (ACI 318 6.6.4.6.2); Q > 1/3 → the storey is unstable
                Q = 0.0
                dl_ = (f_ or {}).get("delta") or []
                if f < len(dl_) and Vs > 0:
                    de_ = abs(dl_[f] - (dl_[f - 1] if f > 0 else 0.0))
                    sumP = sum((0.75 if b_["method"] == "SDM" else 0.75 * 1.55) * c_["P"] for c_ in cols)
                    Q = sumP * de_ / (Vs * H) if H > 0 else 0.0
                ds = 1.0 / (1.0 - Q) if Q < 1.0 / 3.0 else 9.9
                worst = None
                for c in cols:
                    got = (f_ or {}).get("cols", {}).get((round(c["x"], 3), round(c["y"], 3), f))
                    if got:
                        Mc, Vc = got                                  # this column's share in its frame
                    else:
                        Vc = Vs / len(cols)
                        Mc = Vc * H / 2
                    if act == "แผ่นดินไหว":
                        tk = tf.get((d_, f), {}).get((round(c["x"], 3), round(c["y"], 3)), 1.0)
                        Mc, Vc = Mc * tk, Vc * tk
                    # a frame along X bends its columns across b (the side along x), along Y across h
                    curve = C.pm_curve(c["spec"], b_, depth="b" if d_ == "X" else "h")
                    if b_["method"] == "SDM":
                        P_hi = 0.75 * c["P"]                          # 0.75(1.4D + 1.7L)
                        P_lo = 0.9 * c["P"] / 1.4                     # 0.9D (the gravity load all dead: ÷ 1.4)
                    else:
                        P_hi, P_lo = 0.75 * 1.55 * c["P"], 0.9 * c["P"]
                    Mu = fac * Mc * min(ds, 9.9)
                    for Pu in (P_hi, P_lo):
                        r = C.pm_ratio(curve, Mu, Pu) if ds < 9.9 else 9.9
                        if worst is None or r > worst[0]:
                            worst = (r, c, Pu, Mu, Vc)
                r, c, Pu, Mu, Vc = worst
                checks.append({"floor": f, "action": act, "dir": d_, "V": Vs, "Vc": Vc, "Mu": Mu, "Pu": Pu,
                               "torsion": tf.get((d_, f), {}).get((round(c["x"], 3), round(c["y"], 3)), 1.0)
                               if act == "แผ่นดินไหว" else 1.0,
                               "ratio": r, "col": f"{c['mark']} ({c['x']:.2f}, {c['y']:.2f})", "n": len(cols),
                               "Q": Q, "ds": ds})
    method = "frame" if any(fr.values()) else "equal"
    foots = footing_checks(data, grav, fr, b_, acts_all)
    gbs = ground_beam_checks(data, grav, fr, b_, acts_all)
    return {"params": p, "levels": lv, "eq": eq, "wind": wd, "checks": checks, "size": (Lx, Ly), "H": H,
            "footings": foots, "ground_beams": gbs,
            "drift": drift, "method": method,
            "frame_lines": {d_: (fr.get(("ลม", d_)) or {}).get("lines", 0) for d_ in ("X", "Y")}}


def ground_beam_checks(data, grav, fr, b_, acts) -> list:
    """คานคอดินรับโมเมนต์โคนเสาจากแรงด้านข้าง (owner 16 Dec, the DPT earthquake house): with the stumps
    standing on their footings the ground beams hold the column feet — each mark's largest end moment
    under the sway (1.0E / 1.6W) on 0.75 of its own factored gravity moment, against φMn of the top and
    the bottom bars (the sway turns both ways): [{"mark", "action", "dir", "ME", "Mg", "ratio", "top",
    "bot"}]."""
    from core import wanic_calc as C
    lib = B_lib(data)
    out = []
    marks = set()
    for v in fr.values():
        marks |= set((v or {}).get("gb") or {})
    for mk in sorted(marks):
        sp = lib.get(mk) or {}
        if not sp:
            continue
        cap = C.beam_capacity(sp, b_, float(b_.get("fc", 240) or 240))
        mg_neg = mg_pos = 0.0
        for m in grav["members"]:
            if m.group == "beam" and m.name.split(" ", 1)[0] == mk and getattr(m, "diagram", None) is not None:
                mg_neg = max(mg_neg, abs(float(m.diagram.Mmin or 0.0)))
                mg_pos = max(mg_pos, abs(float(m.diagram.Mmax or 0.0)))
        worst = None
        for act, _res, fac in acts:
            for d_ in ("X", "Y"):
                ME = fac * float(((fr.get((act, d_)) or {}).get("gb") or {}).get(mk, 0.0))
                if ME <= 0:
                    continue
                k = 0.75 if b_["method"] == "SDM" else 0.75 * 1.55
                r_top = (k * mg_neg + ME) / cap["top"] if cap.get("top") else 9.9
                r_bot = max(ME - 0.9 / 1.4 * mg_neg, 0.0) / cap["bot"] if cap.get("bot") else 9.9
                r = max(r_top, r_bot)
                if worst is None or r > worst["ratio"]:
                    worst = {"mark": mk, "action": act, "dir": d_, "ME": ME, "Mg": mg_neg, "ratio": r,
                             "top": cap.get("top", 0.0), "bot": cap.get("bot", 0.0)}
        if worst:
            out.append(worst)
    return out


def B_lib(data) -> dict:
    from core import wanic_building as B
    return B.library_of(data or {})


def footing_checks(data, grav, fr, b_, acts) -> list:
    """ฐานรากแผ่ใต้เสาชั้นล่างรับแรงด้านข้าง (owner 10 Dec, «Isolate_Foundation_Design»): each spread footing
    under the column's own share of the storey shear in its frame (Vc) and the moment it brings down
    (Mc), with the gravity load — soil pressure both edges, sliding, overturning, the slab
    (:mod:`wanic_footing_pm`). กฎกระทรวง 2566 ข้อ 6/7: service D + 0.75(L + W) and 0.6D + W (wind),
    D + 0.7E and 0.6D + 0.7E (seismic) on the soil; factored 0.75(1.4D + 1.7L) + 1.6W / + 1.0E on the slab.
    A pile cap and a combined footing are left to their own checks."""
    from core import wanic_footing_pm as FP
    from core import wanic_rc as R
    out = []
    lib = (data or {}).get("library") or {}
    conc = 2.4
    fc = float(b_.get("fc", 240) or 240)
    fy = float(b_.get("fy_db", 4000) or 4000)
    for m in grav["members"]:
        pic = getattr(m, "picture", None) or {}
        if m.group != "footing" or pic.get("kind") != "footing" or pic.get("combined") or "x" not in pic:
            continue
        spec = pic.get("spec") or {}
        w_, l_, t_ = float(pic["w"]), float(pic["l"]), float(pic["t"])
        P_s = (float(pic["P"]) - float(pic.get("self", 0.0))) / 1000.0        # the column's, tonnes
        Pu_g = float(pic.get("Pu", 0.0)) / 1000.0
        depth = float(spec.get("depth", 1.5) or 1.5)
        cb = float(pic.get("col", 0.2) or 0.2)
        bar = R.parse_bar(spec.get("bars"))
        worst = None
        for act, _res, fac in acts:
            ks = 0.75 if act == "ลม" else 0.7                 # the service share of W / E
            for d_ in ("X", "Y"):
                f_ = fr.get((act, d_)) or {}
                k_ = (round(pic["x"], 3), round(pic["y"], 3))
                got = (f_.get("base") or {}).get(k_)
                at_foot = bool(got)
                if got:                                  # the stump's foot (pinned on the soil: M = 0)
                    got = got[:2]
                else:
                    got = (f_.get("cols") or {}).get((k_[0], k_[1], 0))
                if not got:
                    continue
                Mc, Vc = (v / 1000.0 for v in got)                         # tonnes, t·m
                for k_low in (1.0, 0.6):                                    # D + 0.75(L + W) · 0.6D + W
                    kk = ks if k_low == 1.0 else (1.0 if act == "ลม" else 0.7)
                    f = FP.FootingPM(P=k_low * P_s, fc=fc, fy=fy, gc=conc, Lx=w_, Ly=l_, Lz=t_,
                                     Cx=cb, Cy=cb, C1=0.0, C2=max(depth - t_, 0.0), qa=float(b_["soil"]),
                                     db=(bar.d / 1000.0) if bar else 0.012,
                                     Pu=0.75 * Pu_g if Pu_g else 1.2 * P_s,
                                     H_at=0.0 if at_foot else None)
                    if d_ == "X":
                        f.Hx, f.My, f.Hux, f.Muy = kk * Vc, kk * Mc, fac * Vc, fac * Mc
                    else:
                        f.Hy, f.Mx, f.Huy, f.Mux = kk * Vc, kk * Mc, fac * Vc, fac * Mc
                    r = FP.design(f)
                    if worst is None or r["ratio"] > worst["ratio"]:
                        worst = {"ratio": r["ratio"], "res": r, "inp": f, "action": act, "dir": d_,
                                 "case": "D + 0.75(L + W)" if (k_low == 1.0 and act == "ลม") else
                                 "0.6D + W" if act == "ลม" else ("D + 0.7E" if k_low == 1.0 else "0.6D + 0.7E")}
        if worst:
            worst.update({"mark": spec.get("mark") or pic.get("mark", "F"), "x": pic["x"], "y": pic["y"],
                          "lines": FP.lines(worst["inp"], worst["res"])})
            out.append(worst)
    return out
