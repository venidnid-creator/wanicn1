# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ทิศ มุม อะซิมุท แบริ่ง การปิดวงรอบ การปรับแก้ และรายงาน ของแปลงที่ดินชุดเดียว (owner 30 Dec: «เมื่อนำจุดและค่าเข้ามาแล้ว
สร้างผิวแล้ว ผมต้องการให้เมนูแต่ละเมนูมีความสัมพันธ์ ทั้งมีทิศ มุม รายงาน อะซิมุท แบริ่ง การปรับแก้ไข ตามสูตรการคำนวณใน
หลักวิศวกรรมสำรวจ … ให้มีรายงานด้วย»).

One set of pegs — the deed's, as the survey tab holds them — gives everything here, so every tab, the model and
the report read the same numbers:

* each side: length, azimuth (from grid north, clockwise), bearing (N/S θ E/W), ΔE ΔN, the way it faces;
* each peg: the interior angle and the deflection;
* the loop closed again from the values as they are written (lengths to 0.01 m, angles to 1″): the angular
  misclosure against (n − 2)·180°, the linear misclosure and its ratio, against a chosen order of accuracy;
* the misclosure spread by the compass (Bowditch) rule — in proportion to each side's length — or the transit
  rule — in proportion to |ΔE| and |ΔN| — with every peg's correction;
* the pegs tied to real coordinates: one known peg moves them, two known pegs also turn and scale them;
* the area by coordinates (rai – ngan – wa) and its allowance (ระเบียบกรมที่ดิน 2566, wanic_landsurvey).

Pure Python: the survey tab, the report and the tests call ``analyse``.
"""
from __future__ import annotations

import math

# Orders of accuracy (FGCC 1984, horizontal traverse): the angular closure (″ × √n) and the least ratio
ORDERS = {
    "ชั้นที่ 1": (1.7, 100_000),
    "ชั้นที่ 2 ประเภท 1": (3.0, 50_000),
    "ชั้นที่ 2 ประเภท 2": (4.5, 20_000),
    "ชั้นที่ 3 ประเภท 1": (10.0, 10_000),
    "ชั้นที่ 3 ประเภท 2": (12.0, 5_000),
}
DEFAULT_ORDER = "ชั้นที่ 3 ประเภท 2"
# where the criteria come from (owner 30 Dec «เทียบกับแหล่งหลักเกณฑ์ ที่มาด้วย»)
SOURCE_ORDERS = ("Federal Geodetic Control Committee (FGCC), Standards and Specifications for Geodetic Control "
                 "Networks, 1984 — หมวดงานวงรอบ (Traverse): ความคลาดเคลื่อนเชิงมุม c√N และความคลาดเคลื่อนตำแหน่ง "
                 "(อัตราส่วน) ของงานชั้นที่ 1, 2 (ประเภท 1–2) และ 3 (ประเภท 1–2)")
SOURCE_DOL = "ระเบียบกรมที่ดินว่าด้วยการรังวัดสอบเขต แบ่งแยก และรวมโฉนดที่ดิน พ.ศ. ๒๕๖๖ ตารางท้ายระเบียบ"


def main_class(order: str | None) -> str | None:
    """«ชั้นที่ 2 ประเภท 2» → «ชั้นที่ 2» (owner 30 Dec: «หมายถึงเกณฑ์งาน ชั้น 1 ชั้น 2 หรือ ชั้น 3»)."""
    return order.split(" ประเภท")[0] if order else None
DIRECTIONS = ("เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้", "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก",
              "ตะวันตกเฉียงเหนือ")


def azimuth(a, b) -> float:
    """Grid azimuth a → b (°, from north, clockwise, 0–360)."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def dms(deg: float, sec_dp: int = 0, wrap: bool = True) -> str:
    """33.5 → 33°30′00″ (rounded to the second, carried over); ``wrap`` False for a sum of angles (1,620°)."""
    deg = float(deg) % 360.0 if wrap else abs(float(deg))
    s = round(deg * 3600.0, sec_dp)
    d, rem = divmod(s, 3600.0)
    m, s = divmod(rem, 60.0)
    if round(s, sec_dp) >= 60:
        s, m = 0.0, m + 1
    if m >= 60:
        m, d = 0, d + 1
    sf = f"{s:0{3 + sec_dp if sec_dp else 2}.{sec_dp}f}"
    return f"{int(d) % 360 if wrap else int(d):,}°{int(m):02d}′{sf}″"


def bearing(az: float) -> str:
    """Quadrant bearing of an azimuth: N 35°32′21″ E."""
    az = az % 360.0
    if az <= 90:
        return f"N {dms(az)} E"
    if az <= 180:
        return f"S {dms(180 - az)} E"
    if az <= 270:
        return f"S {dms(az - 180)} W"
    return f"N {dms(360 - az)} W"


def compass(az: float) -> str:
    return DIRECTIONS[int(((az % 360) + 22.5) // 45) % 8]


def signed_area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                     for i in range(len(pts)))


def rai(m2: float) -> str:
    a = abs(m2)
    r = int(a // 1600)
    g = int((a - r * 1600) // 400)
    w = (a - r * 1600 - g * 400) / 4
    if w >= 99.95:
        w, g = 0.0, g + 1
    if g >= 4:
        g, r = g - 4, r + 1
    return f"{r} ไร่ {g} งาน {w:.1f} ตารางวา"


def _sides(names, pts):
    n = len(pts)
    ccw = signed_area(pts) > 0
    out = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dE, dN = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dE, dN)
        az = azimuth(a, b)
        face = (az + 90.0) % 360 if ccw else (az - 90.0) % 360         # the outward normal: right of a CCW loop
        out.append({"i": i, "from": names[i], "to": names[(i + 1) % n], "len": L, "az": az, "az_dms": dms(az),
                    "bearing": bearing(az), "dE": dE, "dN": dN, "face": compass(face), "face_az": face})
    return out


def stations(sides) -> list:
    """At every peg the two lines it is set up on (owner 1 Jan «ให้มีรายงานมุมอะซิมุท และมุมแบริ่งแต่ละหมุด»): the
    back sight to the peg before (the reverse azimuth of the side coming in) and the fore sight to the peg after,
    each as azimuth and bearing — [{"name", "back_to", "back_az", "back_bearing", "fore_to", "fore_az",
    "fore_bearing"}]."""
    n = len(sides)
    out = []
    for i in range(n):
        s_in, s_out = sides[i - 1], sides[i]
        back = (s_in["az"] + 180.0) % 360.0
        out.append({"name": s_out["from"], "back_to": s_in["from"], "back_az": back, "back_dms": dms(back),
                    "back_bearing": bearing(back), "fore_to": s_out["to"], "fore_az": s_out["az"],
                    "fore_dms": s_out["az_dms"], "fore_bearing": s_out["bearing"]})
    return out


def _angles(names, pts):
    """The interior angle at each peg (°) and the deflection (+ right, − left) going round in the pegs' order."""
    n = len(pts)
    ccw = signed_area(pts) > 0
    out = []
    for i in range(n):
        back = azimuth(pts[i], pts[i - 1])
        fwd = azimuth(pts[i], pts[(i + 1) % n])
        cw = (back - fwd) % 360.0                     # clockwise from the forward line to the back line
        interior = 360.0 - cw if ccw else cw          # a CCW loop has the inside on its left
        defl = interior - 180.0 if ccw else 180.0 - interior
        out.append({"i": i, "name": names[i], "interior": interior, "interior_dms": dms(interior),
                    "deflection": defl, "deflection_dms": ("+" if defl >= 0 else "−") + dms(abs(defl)),
                    "turn": "ขวา" if defl > 0 else ("ซ้าย" if defl < 0 else "ตรง")})
    return out


def _adjust(pts, dists, azs, method):
    """Coordinates from peg 1 by the given lengths and azimuths, the misclosure spread by ``method``."""
    n = len(dists)
    dE = [d * math.sin(math.radians(a)) for d, a in zip(dists, azs)]
    dN = [d * math.cos(math.radians(a)) for d, a in zip(dists, azs)]
    fE, fN = sum(dE), sum(dN)                          # a loop: they should be 0
    L = sum(dists) or 1.0
    sE, sN = sum(abs(x) for x in dE) or 1.0, sum(abs(x) for x in dN) or 1.0
    cE, cN = [], []
    for d, e, nn in zip(dists, dE, dN):
        if method == "transit":
            cE.append(-fE * abs(e) / sE)
            cN.append(-fN * abs(nn) / sN)
        else:
            cE.append(-fE * d / L)
            cN.append(-fN * d / L)
    raw, adj = [tuple(pts[0])], [tuple(pts[0])]
    e0, n0 = pts[0]
    e1, n1 = pts[0]
    for i in range(n - 1):
        e0, n0 = e0 + dE[i], n0 + dN[i]
        e1, n1 = e1 + dE[i] + cE[i], n1 + dN[i] + cN[i]
        raw.append((e0, n0))
        adj.append((e1, n1))
    lin = math.hypot(fE, fN)
    return {"dE": dE, "dN": dN, "fE": fE, "fN": fN, "linear": lin, "length": L,
            "ratio": (L / lin) if lin > 1e-9 else float("inf"), "cE": cE, "cN": cN, "raw": raw, "adjusted": adj}


def tie(pts, known: dict, names) -> dict | None:
    """The pegs onto real coordinates: ``known`` {peg name: (E, N)}. One peg: moved; two: moved, turned and scaled
    (a similarity — the turn and the scale reported); None without a known peg in ``names``."""
    have = [(names.index(k), (float(v[0]), float(v[1]))) for k, v in (known or {}).items() if k in names]
    if not have:
        return None
    i0, (E0, N0) = have[0]
    rot, scale = 0.0, 1.0
    if len(have) >= 2:
        i1, (E1, N1) = have[1]
        a_l = math.atan2(pts[i1][0] - pts[i0][0], pts[i1][1] - pts[i0][1])
        a_g = math.atan2(E1 - E0, N1 - N0)
        d_l = math.dist(pts[i1], pts[i0])
        d_g = math.hypot(E1 - E0, N1 - N0)
        rot = math.degrees(a_g - a_l)
        scale = d_g / d_l if d_l > 1e-9 else 1.0
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    out = []
    for p in pts:
        dx, dy = p[0] - pts[i0][0], p[1] - pts[i0][1]
        # an azimuth turn of +rot (clockwise) about peg i0
        out.append((E0 + scale * (dx * c + dy * s), N0 + scale * (-dx * s + dy * c)))
    return {"pts": out, "rot": rot, "scale": scale, "known": [names[i] for i, _p in have]}


def analyse(pegs, method: str = "bowditch", order: str = DEFAULT_ORDER, known: dict | None = None,
            deed_m2: float | None = None) -> dict:
    """Everything of one parcel from its pegs [(name, E, N), …] in boundary order."""
    if len(pegs) < 3:
        raise ValueError("ต้องมีหมุดอย่างน้อย 3 หมุด")
    names = [str(p[0]) for p in pegs]
    pts = [(float(p[1]), float(p[2])) for p in pegs]
    sides = _sides(names, pts)
    angles = _angles(names, pts)
    n = len(pts)
    # the loop again from the values as written: lengths to 0.01 m, interior angles to 1″, the first azimuth
    dists = [round(s["len"], 2) for s in sides]
    ints = [round(a["interior"] * 3600.0) / 3600.0 for a in angles]
    ang_sum = sum(ints)
    ang_mis = ang_sum - (n - 2) * 180.0
    ccw = signed_area(pts) > 0
    per = -ang_mis / n                                   # the angular misclosure spread evenly
    az0 = round(sides[0]["az"] * 3600.0) / 3600.0
    azs = [az0]
    for i in range(1, n):
        a_int = ints[i] + per
        # the next azimuth: back azimuth of the last side turned by the interior angle at peg i
        back = (azs[-1] + 180.0) % 360.0
        azs.append((back + a_int) % 360.0 if ccw else (back - a_int) % 360.0)
    adj = _adjust(pts, dists, azs, method)
    tol_sec, ratio_min = ORDERS.get(order, ORDERS[DEFAULT_ORDER])
    ang_allow = tol_sec * math.sqrt(n)
    A = abs(signed_area(pts))
    A_adj = abs(signed_area(adj["adjusted"]))
    res = {
        "names": names, "pts": pts, "sides": sides, "angles": angles, "n": n,
        "angle_sum": ang_sum, "angle_should": (n - 2) * 180.0, "angle_mis_sec": ang_mis * 3600.0,
        "angle_allow_sec": ang_allow, "angle_ok": abs(ang_mis * 3600.0) <= ang_allow + 1e-9,
        "angle_corr_sec": per * 3600.0, "azimuths_adj": azs,
        "method": method, "method_th": "กฎเข็มทิศ (Bowditch)" if method != "transit" else "กฎทรานซิต (Transit)",
        "order": order, "ratio_min": ratio_min, "closure": adj,
        "ratio_ok": adj["ratio"] >= ratio_min, "perimeter": sum(s["len"] for s in sides),
        "area": A, "area_rai": rai(A), "area_adj": A_adj,
    }
    # the highest order of accuracy this loop meets (owner 30 Dec «อยู่ในเกณฑ์งานชั้นไหน พร้อมกับสูตร»)
    grades = []
    for name, (c_, r_min) in ORDERS.items():
        allow = c_ * math.sqrt(n)
        ok_a = abs(ang_mis * 3600.0) <= allow + 1e-9
        ok_r = adj["ratio"] >= r_min
        grades.append({"order": name, "c": c_, "allow": allow, "ratio_min": r_min, "ok_angle": ok_a,
                       "ok_ratio": ok_r, "ok": ok_a and ok_r})
    res["grades"] = grades
    res["achieved"] = next((g["order"] for g in grades if g["ok"]), None)
    try:
        from core import wanic_landsurvey as LS
        res["area_allow"] = LS.area_allowance(A)
        res["side_allow"] = [LS.side_allowance(s["len"]) for s in sides]
    except Exception:                                       # noqa: BLE001 — the allowances are a help
        res["area_allow"], res["side_allow"] = None, [None] * n
    if deed_m2:
        res["deed_m2"] = float(deed_m2)
        res["deed_diff"] = A - float(deed_m2)
        res["deed_ok"] = res["area_allow"] is None or abs(res["deed_diff"]) <= res["area_allow"]
    res["tie"] = tie(pts, known or {}, names)
    # the adjusted pegs on the same real coordinates (owner 30 Dec: «ค่าที่ปรับแก้แล้ว … แปลงค่าให้อยู่ในตำแหน่งเดียวกัน»)
    if res["tie"]:
        t_ = res["tie"]
        i0 = names.index(t_["known"][0])
        c, s_ = math.cos(math.radians(t_["rot"])), math.sin(math.radians(t_["rot"]))
        E0, N0 = t_["pts"][i0]
        a0 = adj["adjusted"][i0]
        res["adjusted_real"] = [(E0 + t_["scale"] * ((q[0] - a0[0]) * c + (q[1] - a0[1]) * s_),
                                 N0 + t_["scale"] * (-(q[0] - a0[0]) * s_ + (q[1] - a0[1]) * c))
                                for q in adj["adjusted"]]
    elif _real(pts):
        res["adjusted_real"] = list(adj["adjusted"])
    return res


def _real(pts) -> bool:
    cx = sum(q[0] for q in pts) / len(pts)
    cy = sum(q[1] for q in pts) / len(pts)
    return 100_000 < cx < 900_000 and 100_000 < cy < 2_500_000


def geo(res: dict, zone: int = 47, datum: str = "WGS84") -> list:
    """Every peg's adjusted UTM (E, N) and its latitude / longitude on WGS 84 (what Google Earth and Google Maps
    read): [(name, E, N, lat, lon)]; [] while the pegs are not on real coordinates."""
    pts = res.get("adjusted_real")
    if not pts:
        return []
    from core import wanic_survey as S
    out = []
    for nm, (e, n) in zip(res["names"], pts):
        lat, lon = S.from_utm(e, n, int(zone), datum)[:2]
        if datum != "WGS84":
            lat, lon = S.shift(lat, lon, 0.0, datum, "WGS84")[:2]
        out.append((nm, e, n, lat, lon))
    return out


def latlon_dms(v: float, pos: str, neg: str) -> str:
    h = pos if v >= 0 else neg
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    s = (v - d - m / 60) * 3600
    if s >= 59.995:
        s, m = 0.0, m + 1
    if m >= 60:
        m, d = 0, d + 1
    return f"{d}°{m:02d}′{s:05.2f}″ {h}"


def centre_ll(rows) -> tuple:
    return (sum(r[3] for r in rows) / len(rows), sum(r[4] for r in rows) / len(rows))


def maps_url(rows) -> str:
    lat, lon = centre_ll(rows)
    return f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}"


def earth_url(rows) -> str:
    lat, lon = centre_ll(rows)
    span = max(max(r[1] for r in rows) - min(r[1] for r in rows), max(r[2] for r in rows) - min(r[2] for r in rows))
    rng = max(300.0, span * 4.0)
    return f"https://earth.google.com/web/@{lat:.6f},{lon:.6f},30a,{rng:.0f}d,35y,0h,0t,0r"


def kml(rows, title: str = "แปลงที่ดิน") -> str:
    """The pegs (placemarks with their E N and lat/lon) and the boundary for Google Earth."""
    from xml.sax.saxutils import escape as _e
    marks = "".join(
        f"<Placemark><name>{_e(nm)}</name><description>E {e:,.3f} N {n:,.3f} · {lat:.7f}, {lon:.7f}</description>"
        f"<styleUrl>#peg</styleUrl><Point><coordinates>{lon:.8f},{lat:.8f},0</coordinates></Point></Placemark>"
        for nm, e, n, lat, lon in rows)
    ring = " ".join(f"{lon:.8f},{lat:.8f},0" for _nm, _e2, _n, lat, lon in rows + rows[:1])
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<kml xmlns=\"http://www.opengis.net/kml/2.2\"><Document>"
            f"<name>{_e(title)}</name>"
            "<Style id=\"peg\"><IconStyle><scale>0.9</scale><Icon><href>"
            "http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png</href></Icon></IconStyle>"
            "<LabelStyle><scale>0.9</scale></LabelStyle></Style>"
            "<Style id=\"lot\"><LineStyle><color>ff2d41c2</color><width>3</width></LineStyle>"
            "<PolyStyle><color>8c3cb44b</color><fill>1</fill><outline>1</outline></PolyStyle></Style>"
            f"<Placemark><name>{_e(title)} ({len(rows)} หมุด)</name><styleUrl>#lot</styleUrl><Polygon><tessellate>1"
            f"</tessellate><altitudeMode>clampToGround</altitudeMode><outerBoundaryIs><LinearRing><coordinates>{ring}</coordinates></LinearRing>"
            "</outerBoundaryIs></Polygon></Placemark>" + marks + "</Document></kml>\n")


def lines(res: dict) -> list:
    """The analysis as text lines (the survey tab's output, the report's body)."""
    o = [f"แปลง {res['n']} หมุด · เส้นรอบรูป {res['perimeter']:,.3f} ม. · เนื้อที่ {res['area']:,.3f} ตร.ม. "
         f"({res['area_rai']})", "", "ด้าน · ระยะ · อะซิมุท · แบริ่ง · ΔE · ΔN · ทิศของด้าน"]
    for s in res["sides"]:
        o.append(f"  {s['from']} → {s['to']}: {s['len']:,.3f} ม. · {s['az_dms']} · {s['bearing']} · "
                 f"ΔE {s['dE']:+,.3f} · ΔN {s['dN']:+,.3f} · ด้านทิศ{s['face']}")
    o += ["", "อะซิมุทและแบริ่งที่หมุด (ส่องหลัง → หมุดก่อนหน้า · ส่องหน้า → หมุดถัดไป)"]
    for st in stations(res["sides"]):
        o.append(f"  {st['name']}: หลัง→{st['back_to']} {st['back_dms']} ({st['back_bearing']}) · "
                 f"หน้า→{st['fore_to']} {st['fore_dms']} ({st['fore_bearing']})")
    o += ["", "มุมที่หมุด · มุมภายใน · มุมเบี่ยงเบน"]
    for a in res["angles"]:
        o.append(f"  {a['name']}: {a['interior_dms']} · {a['deflection_dms']} ({a['turn']})")
    o += ["", f"ผลรวมมุมภายใน {dms(res['angle_sum'], wrap=False)} ต้องเท่ากับ (n − 2) × 180° = "
          f"{dms(res['angle_should'], wrap=False)}",
          f"ความคลาดเคลื่อนเชิงมุม {res['angle_mis_sec']:+.1f}″ · ยอมให้ {res['angle_allow_sec']:.1f}″ "
          f"({res['order']}) → {'ผ่าน' if res['angle_ok'] else 'ไม่ผ่าน'} · แก้มุมละ {res['angle_corr_sec']:+.2f}″"]
    c = res["closure"]
    ratio = "∞" if c["ratio"] == float("inf") else f"1:{c['ratio']:,.0f}"
    o += [f"ความคลาดเคลื่อนเชิงเส้น ΣΔE {c['fE']:+.4f} · ΣΔN {c['fN']:+.4f} · รวม {c['linear']:.4f} ม. · "
          f"อัตราส่วน {ratio} (ต้อง ≥ 1:{res['ratio_min']:,}) → {'ผ่าน' if res['ratio_ok'] else 'ไม่ผ่าน'}",
          f"ปรับแก้ด้วย{res['method_th']}:"]
    for i, (s, ce, cn) in enumerate(zip(res["sides"], c["cE"], c["cN"])):
        o.append(f"  ด้าน {s['from']} → {s['to']}: แก้ ΔE {ce:+.4f} · ΔN {cn:+.4f}")
    o.append("พิกัดหลังปรับแก้:")
    for nm, p in zip(res["names"], c["adjusted"]):
        o.append(f"  {nm}: E {p[0]:,.3f} · N {p[1]:,.3f}")
    o.append("เกณฑ์ชั้นงาน (FGCC): ยอมให้ความคลาดเคลื่อนเชิงมุม = c√n ฟิลิปดา · อัตราส่วนความถูกต้อง = ΣL / √(ΣΔE² + ΣΔN²)")
    for g_ in res.get("grades") or []:
        o.append(f"  {g_['order']}: c = {g_['c']:g}″ → ยอมให้ {g_['allow']:.1f}″ ({'ผ่าน' if g_['ok_angle'] else 'ไม่ผ่าน'}) · "
                 f"≥ 1:{g_['ratio_min']:,} ({'ผ่าน' if g_['ok_ratio'] else 'ไม่ผ่าน'})")
    a_ = res.get("achieved")
    o.append(f"สรุป: อยู่ในเกณฑ์งาน{main_class(a_)}" + (f" ({a_.split(' ', 2)[-1]})" if a_ and "ประเภท" in a_ else "")
             if a_ else "สรุป: ไม่ถึงเกณฑ์งานชั้นใด — ตรวจ/รังวัดใหม่")
    o.append(f"ที่มาของเกณฑ์: {SOURCE_ORDERS}")
    if res.get("area_allow") is not None:
        o.append(f"เนื้อที่ยอมให้คลาดเคลื่อน ±{res['area_allow']:,.2f} ตร.ม. (ระเบียบกรมที่ดิน 2566)")
    if res.get("deed_m2"):
        o.append(f"เทียบเอกสาร {res['deed_m2']:,.2f} ตร.ม.: ต่าง {res['deed_diff']:+,.2f} ตร.ม. → "
                 f"{'อยู่ในเกณฑ์' if res['deed_ok'] else 'เกินเกณฑ์ — ตรวจหมุด/รังวัดใหม่'}")
    t = res.get("tie")
    if t:
        o += ["", f"ผูกพิกัดจริงจากหมุด {', '.join(t['known'])}"
              + (f" · หมุน {t['rot']:+.5f}° · มาตราส่วน {t['scale']:.7f}" if len(t["known"]) > 1 else "")]
        for nm, p in zip(res["names"], t["pts"]):
            o.append(f"  {nm}: E {p[0]:,.3f} · N {p[1]:,.3f}")
    return o


_HEAD = {"name": ("name", "ชื่อ", "หมุด", "point", "pt", "p", "id", "no", "station", "จุด", "ชื่อจุด"),
         "e": ("e", "east", "easting", "x", "อี", "ตะวันออก"),
         "n": ("n", "north", "northing", "y", "เอ็น", "เหนือ"),
         "z": ("z", "h", "elev", "elevation", "rl", "ระดับ", "ความสูง")}


SWAPPED: list = []          # what parse_csv corrected in the last file (shown to the user)


def crossings(pts) -> int:
    """How many pairs of non-adjacent sides of the closed ring [(E, N)] cross — 0 for a proper parcel."""
    n = len(pts)

    def ccw(a, b, c):
        return (c[1] - a[1]) * (b[0] - a[0]) - (b[1] - a[1]) * (c[0] - a[0])
    k = 0
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = pts[j], pts[(j + 1) % n]
            if (ccw(a, b, c) > 0) != (ccw(a, b, d) > 0) and (ccw(c, d, a) > 0) != (ccw(c, d, b) > 0):
                k += 1
    return k


def order_ring(pts) -> list:
    """The pegs [(name, E, N, …)] in order round the parcel (owner 30 Dec «เรียงหมุดที่ติ๊กรอบแปลงอัตโนมัติ»).
    Kept as given when they already close without crossing. Otherwise: the outer pegs (convex hull) in order, then
    each inner peg — a re-entrant corner — put into the side where it cuts the largest notch while the ring stays
    uncrossed (an L, U or T lot comes out as drawn on the deed). Starts at the first peg given, clockwise as a deed
    is read. A set of points does not fix a concave lot's shape for certain: the caller shows the sketch to check."""
    return order_ring_how(pts)[0]


def order_ring_how(pts) -> tuple:
    """:func:`order_ring` and how the order was found: «ตามลำดับในตาราง» (it already closes without crossing),
    «ตามเลขหมุด» (the pegs' numbers — a deed and a survey file number the pegs round the lot), or «ตามรูปแปลง»
    (worked from the positions: check against the deed's sketch)."""
    import re
    p = list(pts)
    n = len(p)
    xy = lambda q: (q[1], q[2])                                     # noqa: E731
    if n < 4 or crossings([xy(q) for q in p]) == 0:
        return p, "ตามลำดับในตาราง"                            # the user's own order, its own direction

    def num(q):
        m = re.findall(r"\d+(?:\.\d+)?", str(q[0]))
        return float(m[-1]) if m else None
    if all(num(q) is not None for q in p) and len({num(q) for q in p}) == n:
        by = sorted(p, key=num)
        if crossings([xy(q) for q in by]) == 0:
            return _clockwise(by), "ตามเลขหมุด"
    return _ring_from_shape(p), "ตามรูปแปลง"


def _ring_from_shape(p) -> list:
    xy = lambda q: (q[1], q[2])                                     # noqa: E731
    hull_xy = _hull_xy([xy(q) for q in p])
    ring = [next(q for q in p if xy(q) == h) for h in hull_xy]
    rest = [q for q in p if q not in ring]
    # the deepest corner first: the one farthest inside the hull
    def depth(q):
        return min(_seg_dist(xy(q), xy(ring[k]), xy(ring[(k + 1) % len(ring)])) for k in range(len(ring)))
    for q in sorted(rest, key=depth, reverse=True):
        best = None
        for k in range(len(ring)):
            a, b = ring[k], ring[(k + 1) % len(ring)]
            cut = abs((b[1] - a[1]) * (q[2] - a[2]) - (b[2] - a[2]) * (q[1] - a[1])) / 2.0
            trial = ring[:k + 1] + [q] + ring[k + 1:]
            if crossings([xy(t) for t in trial]) == 0 and (best is None or cut > best[0]):
                best = (cut, trial)
        ring = best[1] if best else ring + [q]
    n = len(ring)
    for _ in range(n * n):                                   # any crossing left: swap the two sides (2-opt)
        hit = False
        for i in range(n - 1):
            for j in range(i + 2, n if i else n - 1):
                if crossings([xy(ring[i]), xy(ring[i + 1]), xy(ring[j]), xy(ring[(j + 1) % n])]) and \
                        _cross4(xy(ring[i]), xy(ring[i + 1]), xy(ring[j]), xy(ring[(j + 1) % n])):
                    ring[i + 1:j + 1] = ring[i + 1:j + 1][::-1]
                    hit = True
        if not hit:
            break
    k = ring.index(p[0])
    return _clockwise(ring[k:] + ring[:k])


def _cross4(a, b, c, d) -> bool:
    def ccw(o, u, v):
        return (v[1] - o[1]) * (u[0] - o[0]) - (u[1] - o[1]) * (v[0] - o[0])
    return (ccw(a, b, c) > 0) != (ccw(a, b, d) > 0) and (ccw(c, d, a) > 0) != (ccw(c, d, b) > 0)


def _hull_xy(pts) -> list:
    u = sorted(set(pts))
    if len(u) < 3:
        return u

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in u:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(u):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def _seg_dist(p, a, b) -> float:
    import math
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _clockwise(p) -> list:
    if len(p) < 3:
        return list(p)
    a = sum(p[i][1] * p[(i + 1) % len(p)][2] - p[(i + 1) % len(p)][1] * p[i][2] for i in range(len(p)))
    return list(p) if a <= 0 else [p[0]] + list(p[1:])[::-1]


def looks_topo(pts) -> dict | None:
    """A file of survey shots, not a parcel's pegs (owner 30 Dec, Csv1/CSV2/CSV3: 143–256 shots of a road with
    levels): many points with Z whose ring crosses itself. → {"n", "z", "cross"} or None."""
    if len(pts) < 12:
        return None
    k = crossings([(p[1], p[2]) for p in pts])
    zs = [p[3] for p in pts if len(p) > 3 and p[3] is not None]
    if k >= 3 or (len(pts) > 60 and len(zs) == len(pts) and k >= 1):
        return {"n": len(pts), "z": len(zs), "cross": k}
    return None


def rows_to_text(rows) -> str:
    """Spreadsheet rows (lists) → CSV text for :func:`parse_csv`."""
    return "\n".join(",".join(str(c or "").replace(",", "") for c in r) for r in rows if any(str(c or "").strip() for c in r))


def _on_thai_sheet(E: float, N: float) -> bool:
    """True when the UTM point (zone 47 or 48, WGS 84) lies on a 1:50,000 sheet of the L7018 index of Thailand."""
    try:
        from core import wanic_survey as SV
        table = _sheet_table()
        for zone in (47, 48):
            lat, lon = SV.from_utm(E, N, zone)[:2]
            if 5.0 <= lat <= 21.0 and 97.0 <= lon <= 106.0 and grid_sheet(lat, lon)["name50"] in table:
                return True
    except Exception:                                    # noqa: BLE001 - the plain rule then
        return False
    return False


def _guess_cols(nums) -> dict | None:
    """The columns of a headerless file read from their values (owner 30 Dec: a file of «E, Z, N» with no names was
    read as name = E, E = Z): every row numeric in a column → its range says what it is — northings 600 000–2 400 000
    above the eastings 100 000–900 000 (the larger mean is N when both fit), a level −500…9 000 is Z, a first column
    of whole numbers or text is the name. None when the file does not tell (the old order then applies)."""
    if not nums:
        return None
    width = max(len(v) for _f, v in nums)
    rows = [list(v) + [None] * (width - len(v)) for _f, v in nums]
    if len(rows) < 3:
        return None
    stats = []
    for c in range(width):
        col = [v[c] for v in rows]
        if all(isinstance(x, float) for x in col):
            stats.append((c, min(col), max(col), sum(col) / len(col), all(float(x).is_integer() for x in col)))
        else:
            stats.append((c, None, None, None, False))
    coord = [s_ for s_ in stats if s_[1] is not None and 100_000 <= s_[1] and s_[2] <= 2_400_000]
    if len(coord) != 2:
        return None
    a, b = coord
    if a[2] > 900_000 >= b[2]:
        n_, e_ = a, b
    elif b[2] > 900_000 >= a[2]:
        n_, e_ = b, a
    else:
        n_, e_ = (a, b) if a[3] > b[3] else (b, a)
        # both could be either (the deep south: N 600 000–900 000 like the eastings, owner 31 Dec): the way round
        # whose middle point falls on a sheet of Thailand's L7018 index (l7018_sheets.json) — the other lands in
        # the sea or a neighbouring country
        on = [_on_thai_sheet(e_c[3], n_c[3]) for e_c, n_c in ((e_, n_), (n_, e_))]
        if on[1] and not on[0]:
            n_, e_ = e_, n_
    out = {"e": e_[0], "n": n_[0]}
    rest = [s_ for s_ in stats if s_[0] not in (e_[0], n_[0])]
    first = min(e_[0], n_[0])
    name = next((s_ for s_ in rest if s_[1] is None and s_[0] < first), None)
    code = next((s_ for s_ in rest if s_[1] is None and s_[0] > first), None)
    if code is not None:
        out["code"] = code[0]
    if name is None and rest and rest[0][0] == 0 and rest[0][4] and rest[0][0] < min(e_[0], n_[0]):
        name = rest[0]                                  # 1, 2, 3 … before the coordinates: the peg numbers
    if name is not None:
        out["name"] = name[0]
    z = next((s_ for s_ in rest if s_ is not name and s_[1] is not None and -500 <= s_[1] and s_[2] <= 9_000), None)
    if z is not None:
        out["z"] = z[0]
    return out


def parse_csv(text: str) -> list:
    """[(name, E, N, Z or None)] from a CSV / TXT of pegs (owner 30 Dec «เพิ่มปุ่มรองรับ .csv»). A header row names
    the columns (name/ชื่อ/หมุด, E/X/Easting, N/Y/Northing, Z/H/RL); without one the order is name, E, N[, Z] —
    unless every row's second figure lies outside the Thai eastings (160 000–850 000) with the third inside them:
    then name, N, E as a total station writes it. Commas, semicolons, tabs or spaces; rows that are not numbers are skipped."""
    SWAPPED.clear()
    rows = []
    for line in (text or "").replace("\ufeff", "").splitlines():
        if not line.strip():
            continue
        f = [x.strip().strip('"') for x in line.replace("\t", ",").replace(";", ",").split(",")]
        if len(f) == 1:
            f = line.split()
        rows.append(f)
    if not rows:
        return []
    cols = None
    head = [c.strip().lower() for c in rows[0]]
    if any(c in v for c in head for v in _HEAD.values()):
        cols = {}
        for k, names in _HEAD.items():
            for i, c in enumerate(head):
                if c in names and k not in cols:
                    cols[k] = i
        rows = rows[1:]
        if "e" not in cols or "n" not in cols:
            raise ValueError("แถวหัวตารางไม่มีคอลัมน์ E และ N")
        # the header against the values (owner 30 Dec, CSV2_CL.xlsx: «P, N, E, Z» over eastings in N and northings
        # in E): every «E» beyond the eastings and every «N» within them → the two were swapped in the header
        def _col(k):
            out_ = []
            for f in rows:
                try:
                    out_.append(float(f[cols[k]].replace(" ", "").replace(",", "")))
                except (ValueError, IndexError):
                    pass
            return out_
        ce, cn = _col("e"), _col("n")
        if ce and cn and min(ce) > 900_000 and max(cn) < 900_000:
            cols["e"], cols["n"] = cols["n"], cols["e"]
            SWAPPED.append("หัวตาราง E กับ N สลับกับค่า — อ่านตามค่า (E 100,000–900,000 · N มากกว่า 900,000)")
    def _v(x):
        try:
            return float(x.replace(" ", "")) if x else None
        except ValueError:
            return x
    nums = []
    for f in rows:
        vals = [_v(x) for x in f]
        # a name first and figures after, then perhaps a code («cl» on the centre line — owner 30 Dec, CSV2_CL)
        if sum(isinstance(x, float) for x in vals) < 2 or any(isinstance(x, str) for x in vals[1:3]):
            continue
        nums.append((f, vals))
    out = []
    if cols is None:
        cols = _guess_cols(nums)                         # owner 30 Dec: «E, Z, N» with no name — read by the values
    if cols is None:
        pairs = [(v[1], v[2]) for _f, v in nums if len(v) >= 3 and isinstance(v[1], float) and isinstance(v[2], float)]
        # Thai UTM eastings lie 160 000–850 000, northings 600 000–2 300 000: a first figure out of the eastings'
        # range with the second in it is a northing first (a total station's order)
        ne = bool(pairs) and all((a > 850_000 or a < 100_000 and a > b) and 100_000 <= b <= 850_000 or
                                 a > 850_000 > b for a, b in pairs)
        for k_, (f, v) in enumerate(nums):
            if len(v) < 3:
                continue
            nm = str(f[0]) if not isinstance(v[0], float) or f[0].strip() else f"หมุด {k_ + 1}"
            a, b = v[1], v[2]
            if a is None or b is None:
                continue
            e, n = (b, a) if ne else (a, b)
            z = v[3] if len(v) > 3 and isinstance(v[3], float) else None
            out.append((nm if nm else f"หมุด {k_ + 1}", e, n, z))
        return out
    for k_, (f, v) in enumerate(nums):
        try:
            e, n = float(v[cols["e"]]), float(v[cols["n"]])
        except (TypeError, ValueError, IndexError):
            continue
        nm = str(f[cols["name"]]) if "name" in cols and cols["name"] < len(f) else f"หมุด {k_ + 1}"
        z = None
        if "z" in cols and cols["z"] < len(v) and isinstance(v[cols["z"]], float):
            z = v[cols["z"]]
        out.append((nm, e, n, z))
    return out


def utm_steps(E: float, N: float, zone: int = 47, datum: str = "WGS84") -> list:
    """The UTM → latitude/longitude conversion step by step for one point, as the program computes it (owner
    30 Dec: «ให้แสดงค่า วิธีการคำนวณ utm ไป google ทั้ง 2»): Transverse Mercator inverse by Krüger's series
    (Karney 2011), then — for Indian 1975 — the datum shift to WGS 84. [(step, formula, value)]."""
    from core import wanic_survey as S
    ell = S.DATUMS[datum][0]
    n, A, _alpha, beta = S._tm_coeffs(ell)
    k0, fe, fn = S.K0_UTM, S.FE_UTM, 0.0
    lon0 = S.central_meridian(int(zone))
    e = math.sqrt(ell.e2)
    out = [("1. ทรงรี (ellipsoid)", f"{ell.name}: a = {ell.a:,.3f} ม., 1/f = {1 / ell.f:.9f}",
            f"n = f/(2 − f) = {n:.12f}"),
           ("2. รัศมีเมริเดียนเฉลี่ย", "A = a/(1+n) · (1 + n²/4 + n⁴/64 + n⁶/256)", f"A = {A:,.4f} ม."),
           ("3. ค่าคงที่ UTM", f"k₀ = {k0}, FE = {fe:,.0f} ม., FN = 0 (ซีกโลกเหนือ), "
                               f"λ₀ = {lon0:.0f}° (เมริเดียนกลางโซน {zone})", "")]
    xi = (N - fn) / (k0 * A)
    eta = (E - fe) / (k0 * A)
    out.append(("4. พิกัดฉากเป็นมุม", f"ξ = (N − FN)/(k₀·A) = ({N:,.3f} − 0)/({k0}×{A:,.4f})", f"ξ = {xi:.12f}"))
    out.append(("", f"η = (E − FE)/(k₀·A) = ({E:,.3f} − {fe:,.0f})/({k0}×{A:,.4f})", f"η = {eta:.12f}"))
    xi_, eta_ = xi, eta
    for j, b_ in enumerate(beta, 1):
        xi_ -= b_ * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta_ -= b_ * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    out.append(("5. อนุกรมครูเกอร์ (β₁…β₆)", "ξ′ = ξ − Σ βⱼ sin(2jξ) cosh(2jη) · η′ = η − Σ βⱼ cos(2jξ) sinh(2jη)",
                f"β₁ = {beta[0]:.12e} · ξ′ = {xi_:.12f} · η′ = {eta_:.12f}"))
    tp = math.sin(xi_) / math.hypot(math.sinh(eta_), math.cos(xi_))
    lam = math.atan2(math.sinh(eta_), math.cos(xi_))
    out.append(("6. ละติจูดคอนฟอร์มัล", "τ′ = sin ξ′ / √(sinh²η′ + cos²ξ′)", f"τ′ = {tp:.12f}"))
    t = tp
    it = 0
    for it in range(1, 16):
        sig = math.sinh(e * math.atanh(e * t / math.sqrt(1 + t * t)))
        tq = t * math.sqrt(1 + sig * sig) - sig * math.sqrt(1 + t * t)
        dt = (tp - tq) / math.sqrt(1 + tq * tq) * (1 + (1 - ell.e2) * t * t) / ((1 - ell.e2) * math.sqrt(1 + t * t))
        t += dt
        if abs(dt) < 1e-14:
            break
    lat = math.degrees(math.atan(t))
    lon = lon0 + math.degrees(lam)
    out.append(("7. ละติจูด (นิวตัน–ราฟสัน)", "τ = tan φ จาก τ′ = τ√(1+σ²) − σ√(1+τ²), σ = sinh(e·atanh(e·τ/√(1+τ²)))",
                f"ลู่เข้าใน {it} รอบ · φ = atan τ = {lat:.9f}°"))
    out.append(("8. ลองจิจูด", f"λ = λ₀ + atan2(sinh η′, cos ξ′) = {lon0:.0f}° + {math.degrees(lam):.9f}°",
                f"λ = {lon:.9f}°"))
    if datum != "WGS84":
        lat2, lon2 = S.shift(lat, lon, 0.0, datum, "WGS84")[:2]
        out.append((f"9. ย้ายพื้นหลักฐาน {datum} → WGS 84", "แปลงเป็นพิกัดฉาก 3 มิติ (X Y Z) → เลื่อน/หมุนตามค่าประกาศ "
                    "(Helmert) → กลับเป็นละติจูด/ลองจิจูดบนทรงรี WGS 84",
                    f"φ = {lat2:.9f}° · λ = {lon2:.9f}° (ต่าง {(lat2 - lat) * 111320:+.1f} ม. เหนือ, "
                    f"{(lon2 - lon) * 111320 * math.cos(math.radians(lat)):+.1f} ม. ตะวันออก)"))
        lat, lon = lat2, lon2
    out.append(("ผล (WGS 84)", f"ละติจูด {latlon_dms(lat, 'N', 'S')} · ลองจิจูด {latlon_dms(lon, 'E', 'W')}",
                f"{lat:.7f}, {lon:.7f}"))
    out.append(("Google Earth", "earth.google.com/web/@ละติจูด,ลองจิจูด,ความสูง a,ระยะมอง d,มุมกล้อง y,…",
                f"https://earth.google.com/web/@{lat:.6f},{lon:.6f},30a,500d,35y,0h,0t,0r"))
    out.append(("Google Maps", "google.com/maps/search/?api=1&query=ละติจูด,ลองจิจูด",
                f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}"))
    return out


SOURCE_SHEETS = ("ดัชนีระวางแผนที่ภูมิประเทศ มาตราส่วน 1:50,000 ลำดับชุด L7018 (กรมแผนที่ทหาร): กรอบและชื่อระวาง 830 ระวาง "
                 "(Shapefile ปรับปรุง 16 มิ.ย. 2566) และดัชนี ณ 8 ส.ค. 2560 · ระวาง 1:250,000 ลำดับชุด 1501 ตามระบบแผนที่โลก"
                 "ระหว่างประเทศ (IMW)")
_QUAD = {(1, 1): "I", (1, 0): "II", (0, 0): "III", (0, 1): "IV"}       # (east half, north half) → quarter


def sheet_info(name50: str) -> dict:
    """The sheet's name(s) and the districts on it, read from the owner's L7018 indexes (30 Dec):
    {"names": [..], "amphoe": [..]} — empty lists where the index gives none."""
    rec = _sheet_table().get(name50) or {}
    return {"names": list(rec.get("n") or []), "amphoe": list(rec.get("a") or [])}


def _sheet_table() -> dict:
    global _SHEETS
    if _SHEETS is None:
        import json
        from pathlib import Path
        f = Path(__file__).resolve().parents[1] / "resources" / "standards" / "l7018_sheets.json"
        global _SHEETS_FILE
        try:
            _SHEETS_FILE = json.loads(f.read_text(encoding="utf-8"))
            _SHEETS = _SHEETS_FILE.get("sheets") or {}
        except (OSError, ValueError):
            _SHEETS, _SHEETS_FILE = {}, {}
    return _SHEETS


_SHEETS = None
_SHEETS_FILE = None


def sheet250_title(name250: str) -> str:
    """«NB47-02 จ.ภูเก็ต» from the 1:250,000 index (index1501_utm47)."""
    full = globals().get("_SHEETS_FILE") or {}
    rec = (full.get("sheets250") or {}).get(name250) or {}
    return name250 + (f" {rec['n']}" if rec.get("n") else "")


def sheet_title(name50: str) -> str:
    """«4624 I จ.ภูเก็ต» — the number and the sheet's name (the other names of the index after «หรือ»)."""
    n = sheet_info(name50)["names"]
    return name50 + (f" {n[0]}" if n else "") + (f" (หรือ {', '.join(n[1:])})" if len(n) > 1 else "")


def _inside(lat, lon, ring) -> bool:
    c = False
    n = len(ring)
    for i in range(n):
        (y0, x0), (y1, x1) = ring[i], ring[(i + 1) % n]
        if (y0 > lat) != (y1 > lat) and lon < (x1 - x0) * (lat - y0) / ((y1 - y0) or 1e-12) + x0:
            c = not c
    return c


def _ring_edge_m(lat, lon, ring) -> float:
    import math
    kx, ky = 111_320 * math.cos(math.radians(lat)), 110_574
    best = float("inf")
    n = len(ring)
    for i in range(n):
        (y0, x0), (y1, x1) = ring[i], ring[(i + 1) % n]
        ax, ay, bx, by = (x0 - lon) * kx, (y0 - lat) * ky, (x1 - lon) * kx, (y1 - lat) * ky
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, -(ax * dx + ay * dy) / L2))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def _special_frames() -> dict:
    """The frames that leave the 15′ grid: moved a quarter (13 coastal sheets) or extended past their quarter by more
    than 0.01° (37 sheets). The other frames of the file sit a median 106 m south of the grid with no shift east —
    a digitising offset, not the printed neatline — so those sheets are read off the grid, as the printed indexes."""
    global _SPECIAL
    if _SPECIAL is None:
        _SPECIAL = {}
        for k, rec in _sheet_table().items():
            f = rec.get("f")
            if not f:
                continue
            la = sum(q[0] for q in f) / len(f)
            lo = sum(q[1] for q in f) / len(f)
            g = grid_sheet(la, lo)
            w, s_, e, n = g["bounds"]
            ext = max(max(min(abs(q[1] - w), abs(q[1] - e)) for q in f), 0.0)
            if g["name50"] != k or ext > 0.01:
                _SPECIAL[k] = f
    return _SPECIAL


_SPECIAL = None


def map_sheet(lat: float, lon: float) -> dict:
    """The L7018 sheet of a point: the official frame where the index prints a sheet off the 15′ grid (owner 30 Dec,
    L7018IndexEPSG3395 — 13 coastal sheets moved a quarter east, e.g. 4830 I สถานีมาบอำมฤต, and 37 extended to take
    in the coast), else the grid of :func:`grid_sheet`. ``framed`` says a special frame answered."""
    g = grid_sheet(lat, lon)
    for k, f in _special_frames().items():
        if _inside(lat, lon, f):
            col, row, q = int(k[:2]), int(k[2:4]), k.split(" ")[1]
            e_, n_ = {v: k_ for k_, v in _QUAD.items()}[q]
            std = grid_sheet((row - 9) / 2 + 0.25 * n_ + 0.125, 75 + col / 2 + 0.25 * e_ + 0.125)
            lo = [p[1] for p in f]
            la = [p[0] for p in f]
            out = dict(std, framed=True, edge_m=_ring_edge_m(lat, lon, f), bounds=(min(lo), min(la), max(lo), max(la)))
            if k != g["name50"]:
                out["moved_from_grid"] = g["name50"]
            return out
    return dict(g, framed=False)


def grid_sheet(lat: float, lon: float) -> dict:
    """The L7018 1:50,000 sheet a point lies on, read from the series index (owner 30 Dec, l7018indexgeo):
    the 30′ × 30′ sheet «CCRR» — CC = ⌊(λ − 75°)·2⌋, RR = ⌊φ·2⌋ + 9 — split in quarters of 15′ (I north-east,
    II south-east, III south-west, IV north-west), and the 1:250,000 sheet it falls in (IMW: the 4° band letter,
    the 6° zone, sheet 1–16 of 1.5° × 1° counted from the north-west). Also how near the point is to the sheet
    edge (m), so a lot on the line is read off both sheets."""
    import math
    col, row = math.floor((lon - 75.0) * 2), math.floor(lat * 2) + 9
    w0, s0 = 75.0 + col / 2, (row - 9) / 2
    east, north = int(lon - w0 >= 0.25), int(lat - s0 >= 0.25)
    band = "ABCDEFGHIJKLMNOPQRSTUV"[int(math.floor(lat / 4))]
    zone = int(math.floor((lon + 180) / 6)) + 1
    zw = (zone - 1) * 6 - 180
    c4 = min(int((lon - zw) // 1.5), 3)
    r4 = min(int(((math.floor(lat / 4) + 1) * 4 - lat) // 1.0), 3)
    qw, qs = w0 + 0.25 * east, s0 + 0.25 * north
    edge_deg = min(lon - qw, qw + 0.25 - lon), min(lat - qs, qs + 0.25 - lat)
    edge = min(edge_deg[0] * 111_320 * math.cos(math.radians(lat)), edge_deg[1] * 110_574)
    return {"sheet": f"{col:02d}{row:02d}", "quarter": _QUAD[(east, north)],
            "name50": f"{col:02d}{row:02d} {_QUAD[(east, north)]}",
            "bounds": (qw, qs, qw + 0.25, qs + 0.25), "sheet_bounds": (w0, s0, w0 + 0.5, s0 + 0.5),
            "name250": f"N{band}{zone}-{r4 * 4 + c4 + 1:02d}", "edge_m": edge, "col": col, "row": row}


def map_sheets(rows) -> list:
    """Every L7018 sheet (quarter) the pegs fall on, in order of first appearance: [(name50, name250, [pegs])]."""
    out = {}
    for nm, _e, _n, lat, lon in rows:
        m = map_sheet(lat, lon)
        out.setdefault((m["name50"], m["name250"]), []).append(nm)
    _sheet_table()
    return [(sheet_title(a), sheet250_title(b), v) for (a, b), v in out.items()]


def pegs_of(v, rows) -> str:
    """«ทุกหมุด» or the pegs' names (they may already read «หมุด 1»)."""
    if len(v) == len(rows):
        return "ทุกหมุด"
    return ("" if str(v[0]).startswith("หมุด") else "หมุด ") + ", ".join(map(str, v))


def sheet_steps(lat: float, lon: float) -> list:
    """How the sheet number is worked from the latitude/longitude — [(step, formula, value)]."""
    import math
    m = map_sheet(lat, lon)
    g = grid_sheet(lat, lon)                 # the arithmetic; a moved coastal frame is corrected after it
    return [("ระวาง 1:50,000 (30′ × 30′)", f"เลขคอลัมน์ = ⌊(λ − 75°) × 2⌋ = ⌊({lon:.6f} − 75) × 2⌋",
             f"{g['col']:02d}"),
            ("", f"เลขแถว = ⌊φ × 2⌋ + 9 = ⌊{lat:.6f} × 2⌋ + 9", f"{g['row']:02d}"),
            ("", "ระวาง = คอลัมน์ ต่อด้วย แถว", g["sheet"]),
            ("ส่วนของระวาง (15′ × 15′)", f"ขอบระวาง λ {g['sheet_bounds'][0]:.2f}°–{g['sheet_bounds'][2]:.2f}° · "
             f"φ {g['sheet_bounds'][1]:.2f}°–{g['sheet_bounds'][3]:.2f}° · I ตะวันออกเฉียงเหนือ · II ตะวันออกเฉียงใต้ · "
             "III ตะวันตกเฉียงใต้ · IV ตะวันตกเฉียงเหนือ", g["name50"]),
            ("ระวาง 1:250,000 (1.5° × 1°)", f"แถบละติจูด 4° = อักษรลำดับ ⌊φ / 4⌋ + 1 · โซน = ⌊(λ + 180) / 6⌋ + 1 · "
             f"ลำดับที่ 1–16 นับจากมุมตะวันตกเฉียงเหนือ ({int(math.floor(lat / 4)) * 4}°–"
             f"{int(math.floor(lat / 4)) * 4 + 4}°N)", m["name250"]),
            ("ชื่อระวางและอำเภอในระวาง", "จากดัชนีแผนที่ L7018 (กรอบและชื่อระวางปรับปรุง 16 มิ.ย. 2566 · ชื่อเดิมตามดัชนี 8 ส.ค. "
             "2560 ต่อท้าย «หรือ» · อำเภอจากป้ายในผังดัชนี)",
             (sheet_title(m["name50"]) if sheet_info(m["name50"])["names"] else f"{m['name50']} (ไม่มีชื่อในดัชนี)")
             + (f" · อำเภอ: {', '.join(sheet_info(m['name50'])['amphoe'])}" if sheet_info(m["name50"])["amphoe"] else "")),
            *([("กรอบระวางเลื่อน", f"จุดอยู่ในกรอบระวางที่พิมพ์เลื่อนจากตาราง 15′ (ระวางชายฝั่ง) — ตามตาราง 15′ จะเป็น "
                f"{m['moved_from_grid']} แต่กรอบจริงในดัชนีคือ", m["name50"])] if m.get("moved_from_grid") else []),
            ("ระยะถึงขอบระวาง", "ระยะสั้นสุดจากจุดถึงขอบส่วนของระวาง",
             f"{m['edge_m']:,.0f} ม." + (" — ใกล้ขอบ ให้ดูระวางข้างเคียงด้วย" if m["edge_m"] < 300 else ""))]


def sheets_text(rows) -> list:
    """Lines for the output box: the sheet(s) of the parcel and the working for the parcel's centre."""
    if not rows:
        return []
    lat, lon = centre_ll(rows)
    out = ["ระวางแผนที่ L7018 (1:50,000) ที่แปลงตั้งอยู่:"]
    for a, b, v in map_sheets(rows):
        out.append(f"  ระวาง {a} · ระวาง 1:250,000 {b} · {pegs_of(v, rows)}")
    out.append("  วิธีหาระวางจากกลางแปลง:")
    for a, b, c in sheet_steps(lat, lon):
        out.append(f"    {a + ': ' if a else ''}{b} → {c}")
    out.append(f"  ที่มา: {SOURCE_SHEETS}")
    return out


def utm_steps_text(rows, zone: int = 47, datum: str = "WGS84") -> list:
    """The worked conversion of the first peg, then the check back (lat/lon → UTM) — lines for the output box."""
    from core import wanic_survey as S
    if not rows:
        return []
    nm, e, n, lat, lon = rows[0]
    out = [f"วิธีแปลง UTM → ละติจูด/ลองจิจูด (สำหรับ Google Earth และ Google Maps) — ตัวอย่างหมุด {nm}:"]
    for a, b, c in utm_steps(e, n, zone, datum):
        out.append(f"  {a}: {b}" + (f" → {c}" if c else ""))
    back = S.to_utm(lat, lon, "WGS84", int(zone)) if datum == "WGS84" else None
    if back:
        out.append(f"  ตรวจกลับ (ละติจูด/ลองจิจูด → UTM): E {back['E']:,.4f} N {back['N']:,.4f} "
                   f"(ต่าง {back['E'] - e:+.4f}, {back['N'] - n:+.4f} ม.)")
    out.append(f"  หมุดอื่นอีก {len(rows) - 1} หมุดคำนวณด้วยขั้นตอนเดียวกัน — ดูตารางในรายงาน")
    return out


SOURCE_LOCATE = ("ตำแหน่งแปลงจากค่าละติจูด/ลองจิจูด WGS 84 (ค่าพิกัดแปลงที่ LandsMaps แสดง หรือจุดบน Google Maps/Earth) แปลงเป็น UTM "
                 "ตามสูตร Krüger (Karney 2011) · จากเลขระวาง UTM 1:4,000 ของกรมที่ดิน (คู่มือการใช้งาน GIS สำหรับการบริหาร"
                 "จัดการที่ดิน กรมที่ดิน พ.ศ. 2564 ข้อ 2.1.2 · แผ่นย่อยตามระเบียบสร้างระวาง พ.ศ. 2547 ภาคผนวก ข) — "
                 "ได้เพียงกรอบระวาง จึงเป็นตำแหน่งโดยประมาณ")


def parse_latlon(text: str):
    """(lat, lon) WGS 84 from «8.1234, 98.3012», a Google Maps link (…/@8.1234,98.3012,17z · ?q=8.1,98.3 ·
    !3d8.1!4d98.3) or a LandsMaps copy; None when it is not one inside Thailand."""
    import re
    t = (text or "").strip()
    pats = (r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", r"@(-?\d+\.\d+),\s*(-?\d+\.\d+)",
            r"[?&](?:q|query|ll)=(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)",
            r"^\s*\(?\s*(-?\d{1,3}\.\d{3,})\s*[, ]\s*(-?\d{1,3}\.\d{3,})\s*\)?\s*$")
    for p in pats:
        m = re.search(p, t)
        if m:
            a, b = float(m[1]), float(m[2])
            if 97 <= a < 106 and 5 <= b < 21:              # written lon, lat
                a, b = b, a
            if 5 <= a < 21 and 97 <= b < 106:
                return a, b
    return None


def locate(text: str, pegs) -> dict | None:
    """Where the parcel lies, from what the user has at hand (owner 31 Dec «เมื่อผู้ใช้กดปุ่ม ให้โปรแกรมไปหาตำแหน่ง
    ที่ดินและสร้างพื้นที่»): a latitude/longitude or a Google Maps link → the middle of the parcel there (WGS 84);
    a Department of Lands sheet number «4626 IV 6034» or «4626 IV 6034-07 (1:1000)» → the middle of that sheet
    (Indian 1975, approximate: ± half the sheet). ``pegs`` [(name, E, N)] local; returns {known: {first peg: (E, N)},
    zone, datum, how, approx_m} or None when the text is neither (then it is «name, E, N»)."""
    from core import wanic_survey as S
    if len(pegs) < 3:
        raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน (อ่านจากเอกสาร หรือคลิกหมุดบนรูปเอกสาร)")
    cx = sum(e for _n, e, _n2 in pegs) / len(pegs)
    cy = sum(n for _n, _e, n in pegs) / len(pegs)
    nm0, e0, n0 = pegs[0]
    ll = parse_latlon(text)
    if ll:
        u = S.to_utm(ll[0], ll[1], "WGS84")
        return {"known": {nm0: (u["E"] + e0 - cx, u["N"] + n0 - cy)}, "zone": u["zone"], "datum": "WGS84",
                "approx_m": 0.0, "latlon": ll,
                "how": f"กลางแปลงที่ {ll[0]:.6f}, {ll[1]:.6f} (WGS 84) → UTM โซน {u['zone']} E {u['E']:,.3f} N {u['N']:,.3f}"}
    from core import wanic_mapping as M
    t = (text or "").strip()
    import re
    if not re.match(r"^\s*\d{4}\s*(IV|I{1,3}|[1-4])\s*\d{4}", t.upper()):    # «4624 I 2874» · «4624 1 2874»
        return None
    try:
        r = M.from_land_sheet(t)
    except ValueError:
        return None
    half = r["size"] / 2
    E, N = r["E"] + half, r["N"] + half
    return {"known": {nm0: (E + e0 - cx, N + n0 - cy)}, "zone": r["zone"], "datum": "Indian 1975",
            "approx_m": half * 2 ** .5, "sheet": r["no"],
            "how": (f"ระวาง {r['no']} กรอบ {r['size']:,} × {r['size']:,} ม. มุมล่างซ้าย E {r['E']:,.0f} N {r['N']:,.0f} "
                    f"(Indian 1975 โซน {r['zone']}) — วางกลางแปลงที่กลางระวาง เป็นตำแหน่งโดยประมาณ คลาดได้ถึง "
                    f"{half * 2 ** .5:,.0f} ม. — ใส่ค่าพิกัดแปลงจาก LandsMaps เพื่อให้ตรงตำแหน่ง")}


def sheet_label(no: str) -> str:
    """«4624I2874» → «4624 I 2874»."""
    import re
    m = re.fullmatch(r"(\d{4})(IV|I{1,3})(\d{4})(.*)", no or "")
    return f"{m[1]} {m[2]} {m[3]}{m[4]}" if m else (no or "")


def land_sheets(lat: float, lon: float) -> dict:
    """The map sheets of a WGS 84 point (owner 31 Dec «แผ่นระวาง เลขอะไร»): the Department of Lands' UTM sheet
    1:4,000 and its 1:2,000 / 1:1,000 / 1:500 parts (on Indian 1975, as the sheets are drawn) and the L7018 1:50,000."""
    from core import wanic_mapping as M, wanic_survey as S
    la, lo, _h = S.wgs84_to_indian75(lat, lon)
    u = S.to_utm(la, lo, "Indian 1975", S.zone_of(lon))
    k = M.land_sheet(u["E"], u["N"], u["zone"])
    parts = {q: M.land_part(u["E"], u["N"], q) for q in (2000, 1000, 500)}
    return {"no": k["no"], "label": sheet_label(k["no"]), "zone": u["zone"], "E0": k["E"], "N0": k["N"],
            "ind_E": u["E"], "ind_N": u["N"], "parts": parts, "l7018": M.sheet(lat, lon)["no"],
            "text": [f"ระวาง UTM 1:4,000 (กรมที่ดิน): {sheet_label(k['no'])} — กรอบ Indian 1975 โซน {u['zone']} "
                     f"E {k['E']:,.0f}–{k['E'] + 2000:,.0f} N {k['N']:,.0f}–{k['N'] + 2000:,.0f}",
                     "แผ่นย่อย: " + " · ".join(f"1:{q:,} แผ่น {sheet_label(k['no'])}-{parts[q]:02d}" for q in (2000, 1000, 500)),
                     f"ระวางแผนที่ภูมิประเทศ L7018 (1:50,000): {M.sheet(lat, lon)['no']}"]}


def same_sheet(deed_rawang: str, sh: dict) -> bool | None:
    """Does the deed's sheet number agree with the one worked from the coordinates (None: not readable)."""
    import re
    d = re.sub(r"[\s\-]", "", (deed_rawang or "").upper())
    d = re.sub(r"^(\d{4})([1-4])(\d{4})", lambda m: m[1] + {"1": "I", "2": "II", "3": "III", "4": "IV"}[m[2]] + m[3], d)
    m = re.match(r"(\d{4}(?:IV|I{1,3})\d{4})", d)
    return None if not m else m[1] == sh["no"]


def parse_parcels(rows, table) -> list:
    """Several parcels from one survey whose neighbours share pegs (owner 31 Dec «วัดที่ดินมากกว่า 1 แปลง ใช้บางหมุด
    ที่ติดต่อกันเป็นหมุดเดียวกัน»): ``rows`` [(name, «หมุด 1, หมุด 2, …» round the parcel, «ไร่-งาน-ตร.ว.» or "")],
    ``table`` [(peg, E, N)] every peg once → [{name, pegs [(peg, E, N)], rnw, shared {peg: [other parcels]}}]."""
    import re
    where = {nm: (nm, e, n) for nm, e, n in table}
    out = []
    for name, ring, area in rows:
        name, ring = (name or "").strip(), (ring or "").strip()
        if not ring:
            continue
        names = [x.strip() for x in re.split(r"[,;\n]+", ring) if x.strip()]
        if len(names) >= 2 and names[0] == names[-1]:
            names = names[:-1]                                   # written closed
        miss = [x for x in names if x not in where]
        if miss:
            raise ValueError(f"แปลง «{name or len(out) + 1}»: ไม่มีหมุด {', '.join(miss)} ในตารางหมุด")
        if len(set(names)) != len(names):
            raise ValueError(f"แปลง «{name or len(out) + 1}»: หมุดซ้ำในแปลงเดียวกัน")
        if len(names) < 3:
            raise ValueError(f"แปลง «{name or len(out) + 1}»: ต้องมีอย่างน้อย 3 หมุด")
        rnw = None
        if (area or "").strip():
            m = re.fullmatch(r"\s*(\d+)\s*[-–/ ]\s*(\d)\s*[-–/ ]\s*(\d+(?:\.\d+)?)\s*", area)
            if not m or int(m[2]) > 3 or float(m[3]) >= 100:
                raise ValueError(f"แปลง «{name or len(out) + 1}»: เนื้อที่ให้เขียน ไร่-งาน-ตร.ว. เช่น 1-0-66")
            rnw = (int(m[1]), int(m[2]), float(m[3]))
        pegs = [where[x] for x in names]
        if crossings([(e, n) for _m, e, n in pegs]):
            raise ValueError(f"แปลง «{name or len(out) + 1}»: แนวเขตตัดกันเอง — เรียงหมุดตามลำดับรอบแปลง")
        out.append({"name": name or f"แปลงที่ {len(out) + 1}", "pegs": pegs, "rnw": rnw})
    if len({p["name"] for p in out}) != len(out):
        raise ValueError("ชื่อแปลงซ้ำกัน")
    for p in out:
        mine = {m for m, _e, _n in p["pegs"]}
        p["shared"] = {m: [q["name"] for q in out if q is not p and m in {x for x, _e, _n in q["pegs"]}]
                       for m in mine}
        p["shared"] = {k: v for k, v in p["shared"].items() if v}
    return out


def overlaps(parcels) -> list:
    """Pairs of parcels that overlap (a peg of one strictly inside the other, or crossing sides): neighbours that
    share a boundary only touch."""
    def inside_(pt, ring):
        x, y = pt
        c = False
        for i in range(len(ring)):
            (x1, y1), (x2, y2) = ring[i], ring[(i + 1) % len(ring)]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                c = not c
        return c

    def on_edge(pt, ring):
        return any(_seg_dist(pt, ring[i], ring[(i + 1) % len(ring)]) < 1e-3 for i in range(len(ring)))
    out = []
    for i, a in enumerate(parcels):
        ra = [(e, n) for _m, e, n in a["pegs"]]
        for b in parcels[i + 1:]:
            rb = [(e, n) for _m, e, n in b["pegs"]]
            hit = any(inside_(p, rb) and not on_edge(p, rb) for p in ra) or \
                any(inside_(p, ra) and not on_edge(p, ra) for p in rb)
            if not hit:
                for k in range(len(ra)):
                    for m in range(len(rb)):
                        p1, p2, q1, q2 = ra[k], ra[(k + 1) % len(ra)], rb[m], rb[(m + 1) % len(rb)]
                        if len({p1, p2, q1, q2}) == 4 and _cross4(p1, p2, q1, q2):
                            hit = True
            if hit:
                out.append((a["name"], b["name"]))
    return out


def z_line(lat: float, lon: float, fetch=None) -> str:
    """«Z (ระดับ)» of a place: the elevation tiles' height when they come (owner 1 Jan «ค่า N E Z ก็หาได้จากระวาง»)."""
    z = dem_height(lat, lon, fetch)
    if z is None:
        return ("  Z (ระดับ): โฉนดไม่ระบุ — ต่ออินเทอร์เน็ตเพื่ออ่านระดับประมาณจากแบบจำลองความสูง หรือเดินระดับจากหมุด รทก. "
                "/ GNSS (แท็บ «ความสูง GNSS → รทก.»)")
    return f"  Z (ระดับ) ประมาณ {z:,.1f} ม. — ที่มา: {SOURCE_DEM}"


def deed_links(fields: dict) -> dict:
    """What the deed itself places (owner 1 Jan «เมื่อนำเข้ามาแล้ว ก็สามารถอ้างอิงได้ตามประกาศจังหวัด ผังเมือง L7018 ได้
    ข้อมูลให้สัมพันธ์กัน»), before any peg is tied: the land sheet «4625 II 2498-2» at its scale → the middle of the
    sheet (Indian 1975, approximate) → WGS 84 lat/long → the L7018 1:50,000 sheet, and the zoning base data of the
    province at that point. {"latlon", "utm", "approx_m", "sheet50", "sheet250", "zoning": {...}, "lines": [...]}."""
    from core import wanic_mapping as M
    from core import wanic_survey as S
    out = {"lines": []}
    raw = str(fields.get("rawang") or "").strip()
    sc = str(fields.get("rawang_scale") or "").replace(",", "")
    if not raw:
        return out
    txt = raw + (f" (1:{sc})" if sc and "-" in raw and "1:" not in raw else "")
    try:
        r = M.from_land_sheet(txt)
    except ValueError:
        out["lines"].append(f"ระวาง «{raw}»: อ่านตำแหน่งไม่ได้" + (" — ใส่มาตราส่วนในระวาง (เช่น 1:1000)" if not sc else ""))
        return out
    half = r["size"] / 2
    la0, lo0 = S.from_utm(r["E"] + half, r["N"] + half, r["zone"], "Indian 1975")[:2]
    # the datum shift of the land maps' standard (owner 1 Jan: กมร. 102-2551 มาตรฐานพื้นหลักฐาน — ΔX 204.5 ΔY 837.9
    # ΔZ 294.8 ม. RMS 0.09 ม., ประกาศกรมแผนที่ทหาร 10 ม.ค. 2551): ≈ 300 m on the ground in Thailand
    lat, lon, _h = S.shift(la0, lo0, 0.0, "Indian 1975", "WGS84", "KMR102")
    u = S.to_utm(lat, lon, "WGS84")
    out.update(latlon=(lat, lon), utm=(u["E"], u["N"], u["zone"]), approx_m=half * 2 ** .5,
               utm_indian=(r["E"] + half, r["N"] + half, r["zone"]),
               frame=(r["E"], r["N"], r["E"] + r["size"], r["N"] + r["size"], r["zone"], r["no"]))
    out["lines"] += [f"ตำแหน่งที่ดินในประเทศไทย (จากระวาง {r['no']} · โดยประมาณ ± {half * 2 ** .5:,.0f} ม. ถึงผูกพิกัดหมุดจริง):",
                     f"  ละติจูด {lat:.6f}° ลองจิจูด {lon:.6f}° (WGS 84)",
                     f"  UTM WGS 84 โซน {u['zone']}: N {u['N']:,.3f} E {u['E']:,.3f}",
                     f"  UTM Indian 1975 โซน {r['zone']} (ระบบของระวางกรมที่ดิน): N {r['N'] + half:,.3f} "
                     f"E {r['E'] + half:,.3f}",
                     f"  กรอบระวาง {r['no']} (Indian 1975): N {r['N']:,.0f}–{r['N'] + r['size']:,.0f} "
                     f"E {r['E']:,.0f}–{r['E'] + r['size']:,.0f} — แปลงต้องอยู่ในกรอบนี้ (ยึดระวางเป็นหลัก)",
                     f"  Google Maps: https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}",
                     f"  Google Earth: https://earth.google.com/web/@{lat:.6f},{lon:.6f},60a,1500d,35y,0h,0t,0r",
                     "  แปลงพื้นหลักฐาน Indian 1975 → WGS 84 ตามมาตรฐาน กมร. 102-2551 (ΔX 204.5 ΔY 837.9 ΔZ 294.8 ม. "
                     "RMS 0.09 ม. — ประกาศกรมแผนที่ทหาร 10 ม.ค. 2551)",
                     z_line(lat, lon)]
    try:
        m = map_sheet(lat, lon)
        _sheet_table()
        out["sheet50"], out["sheet250"] = sheet_title(m["name50"]), sheet250_title(m["name250"])
        out["lines"].append(f"ระวางแผนที่ L7018 (1:50,000): {out['sheet50']} · 1:250,000 {out['sheet250']}")
    except Exception:                                      # noqa: BLE001 — the index is a help
        pass
    prov = str(fields.get("province") or "")
    if prov:
        try:
            from core import wanic_zoning as Z
            z = Z.locate(prov, u["E"], u["N"])
            out["zoning"] = z
            bits = []
            if z.get("colour"):
                bits.append(f"ที่ดิน{z['colour']} ({z.get('plan_doc', '')})")
            if z.get("env_label"):
                bits.append(f"เขตคุ้มครองสิ่งแวดล้อม บริเวณที่ {z['env_label']} ({z.get('env_doc', '')})")
            if z.get("shore_m") is not None:
                bits.append(f"ห่างชายฝั่งประมาณ {z['shore_m']:,.0f} ม.")
            out["lines"].append(f"ผังเมือง/ประกาศจังหวัด{prov} ณ กลางระวาง: " + (" · ".join(bits) if bits else
                                "ไม่มีข้อมูลแผนที่ท้ายประกาศที่จุดนี้") + " — ตำแหน่งโดยประมาณ ผูกพิกัดหมุดจริงเพื่อยืนยัน")
        except Exception:                                  # noqa: BLE001
            pass
    return out


def l7018_of(text: str):
    """«4625» or «4625 II» — a sheet of the L7018 1:50,000 series (owner 1 Jan: «4625 เป็นระวางที่อยู่ใน L7018 ไม่ใช่
    หมุด»): {"sheet", "quarter", "bounds" (lon0, lat0, lon1, lat1), "title"}; None when the text is not one. The number
    is the column ⌊(λ − 75°) × 2⌋ then the row ⌊φ × 2⌋ + 9 (30′ sheets); I–IV the quarters NE, SE, SW, NW (15′)."""
    import re
    m = re.match(r"^\s*(\d{2})(\d{2})\s*(IV|I{1,3})?\s*$", str(text or "").upper())
    if not m:
        return None
    col, row, q = int(m.group(1)), int(m.group(2)), m.group(3) or ""
    lon0, lat0 = 75.0 + col / 2.0, (row - 9) / 2.0
    if not (97.0 <= lon0 <= 106.0 and 5.0 <= lat0 <= 21.0):
        return None
    b = [lon0, lat0, lon0 + 0.5, lat0 + 0.5]
    if q:
        east, north = q in ("I", "II"), q in ("I", "IV")
        b = [lon0 + (0.25 if east else 0), lat0 + (0.25 if north else 0)]
        b += [b[0] + 0.25, b[1] + 0.25]
    name = f"{m.group(1)}{m.group(2)}" + (f" {q}" if q else "")
    try:
        _sheet_table()
        title = sheet_title(name) if q else name
    except Exception:                                      # noqa: BLE001
        title = name
    return {"sheet": name, "quarter": q, "bounds": tuple(b), "title": title}


SOURCE_DEM = ("AWS Terrain Tiles (terrarium · SRTM/Copernicus GLO-30 รวมกัน) — ระดับประมาณจากดาวเทียม คลาดได้ ±5–10 ม. "
              "อ้างอิงระดับน้ำทะเลปานกลางโดยประมาณ ไม่ใช่ รทก. — เดินระดับจากหมุด รทก. หรือ GNSS เพื่อค่าจริง")


_DEM_CACHE: dict = {}


def dem_height(lat: float, lon: float, fetch=None, zoom: int = 13):
    """The ground's height (m) at a point from the open elevation tiles the program's terrain uses (georef.dem,
    AWS Terrain Tiles): None offline or when the tile does not come. ``fetch(url) -> PNG bytes`` for tests."""
    import os
    import urllib.request
    if fetch is None and os.environ.get("WANIC_OFFLINE"):
        return None
    from PySide6.QtGui import QImage
    from georef.dem import AWS_TERRAIN, bilinear, decode_elevation, pixel_in_tile
    tx, ty, px, py = pixel_in_tile(lat, lon, zoom)
    url = AWS_TERRAIN.url(tx, ty, zoom)
    try:
        field = _DEM_CACHE.get(url) if fetch is None else None
        if field is None:
            if fetch is not None:
                raw = fetch(url)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "WANICNSURVEY"})
                with urllib.request.urlopen(req, timeout=10) as r:     # noqa: S310 - a fixed https host
                    raw = r.read()
            img = QImage()
            if not img.loadFromData(raw):
                return None
            field = decode_elevation(img, "terrarium")
            if fetch is None:
                _DEM_CACHE[url] = field
        return float(bilinear(field, px, py))
    except Exception:                                      # noqa: BLE001 - offline, no tile
        return None


def sheet_frame_text(sh: dict) -> list:
    """The L7018 sheet's frame as UTM WGS 84 N E (the series' own datum): the four corners and the middle."""
    from core import wanic_survey as S
    lon0, lat0, lon1, lat1 = sh["bounds"]
    out = [f"กรอบระวาง {sh['sheet']} (พิกัด UTM WGS 84 — พื้นหลักฐานของชุด L7018):"]
    for lab, la, lo in (("มุมตะวันตกเฉียงใต้", lat0, lon0), ("มุมตะวันออกเฉียงเหนือ", lat1, lon1),
                        ("กลางระวาง", (lat0 + lat1) / 2, (lon0 + lon1) / 2)):
        u = S.to_utm(la, lo, "WGS84")
        out.append(f"  {lab} {la:.4f}°, {lo:.4f}° → โซน {u['zone']} N {u['N']:,.0f} E {u['E']:,.0f}")
    return out


def in_sheet(frame, lat: float, lon: float) -> dict:
    """Whether a WGS 84 point lies in the land sheet's frame (Indian 1975 UTM) — owner 1 Jan «โดยยึดระวางเป็นหลัก»:
    {"inside", "E", "N", "margin_m"} (margin < 0 outside, by that much)."""
    from core import wanic_survey as S
    e0, n0, e1, n1, zone = frame[:5]
    la, lo, _h = S.shift(lat, lon, 0.0, "WGS84", "Indian 1975", "KMR102")
    u = S.to_utm(la, lo, "Indian 1975", zone)
    m = min(u["E"] - e0, e1 - u["E"], u["N"] - n0, n1 - u["N"])
    return {"inside": m >= 0, "E": u["E"], "N": u["N"], "margin_m": m}



def water_flow(centre_ll, radius_m: float = 100.0, height=None) -> dict | None:
    """Which way the water runs over the parcel and round it (owner 1 Jan «ใช้ในการดูทิศทางไหลของน้ำ»): a plane fitted
    to the ground heights at the middle and 16 points on two circles (½ r and r) — {"azimuth" (° from north, downhill),
    "slope_pct", "drop_m" over r, "heights": [...], "dir_th"}; None without heights. ``height(lat, lon)`` for tests."""
    import math
    lat0, lon0 = centre_ll
    h = height or (lambda la, lo: dem_height(la, lo, zoom=14))
    m_lat = 111_320.0
    m_lon = 111_320.0 * math.cos(math.radians(lat0))
    pts = [(0.0, 0.0)]
    for rr in (radius_m / 2, radius_m):
        for k in range(8):
            a = math.radians(k * 45)
            pts.append((rr * math.sin(a), rr * math.cos(a)))
    rows = []
    for x, y in pts:
        z = h(lat0 + y / m_lat, lon0 + x / m_lon)
        if z is None:
            return None
        rows.append((x, y, z))
    n = len(rows)
    sx = sum(r[0] for r in rows); sy = sum(r[1] for r in rows); sz = sum(r[2] for r in rows)
    sxx = sum(r[0] ** 2 for r in rows); syy = sum(r[1] ** 2 for r in rows); sxy = sum(r[0] * r[1] for r in rows)
    sxz = sum(r[0] * r[2] for r in rows); syz = sum(r[1] * r[2] for r in rows)
    # z = a x + b y + c, least squares (the points are symmetric: sx = sy = sxy = 0)
    a = (sxz - sx * sz / n) / max(sxx - sx * sx / n, 1e-9)
    b = (syz - sy * sz / n) / max(syy - sy * sy / n, 1e-9)
    g = math.hypot(a, b)
    az = math.degrees(math.atan2(-a, -b)) % 360.0                  # downhill
    names = ["เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้", "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก",
             "ตะวันตกเฉียงเหนือ"]
    return {"azimuth": az, "slope_pct": g * 100.0, "drop_m": g * radius_m, "heights": rows,
            "dir_th": names[int((az + 22.5) // 45) % 8], "flat": g < 0.005}


GRID_MAX = 60_000


def grid_points(pegs, radius: float, spacing: float, zone: int, datum: str, height=None, peg_z=None) -> dict:
    """Spot heights on a square grid round the parcel (owner 1 Jan «ปุ่มหมุดให้เลือก 1 ถึง 5 ตารางเมตร … สีต่างจากหมุด
    ที่ดิน … ค่าพิกัดอ้างอิง N E Z มาจากหมุดที่ดินเป็นหลัก … รัศมีเท่ากับภาพแรก»): ``pegs`` [(name, E, N)] on real
    coordinates; the grid every ``spacing`` m over the parcel grown by ``radius`` (its hull); E N on the pegs' own grid
    (whole multiples of the spacing from the first peg); Z from the elevation tiles, moved by one offset so the pegs'
    surveyed Z (``peg_z`` {name: Z}) hold where given. {"points": [(name, E, N, Z)], "offset", "n", "source"}."""
    import math
    import numpy as np
    from core import wanic_survey as S
    if spacing <= 0:
        raise ValueError("ระยะตารางต้องมากกว่า 0")
    pts = [(e, n) for _m, e, n in pegs]
    cloud = [(x + radius * math.cos(math.radians(a)), y + radius * math.sin(math.radians(a)))
             for x, y in pts for a in range(0, 360, 10)]

    def hull(p):
        p = sorted(set(p))
        lo, up = [], []
        for q in p:
            while len(lo) >= 2 and (lo[-1][0] - lo[-2][0]) * (q[1] - lo[-2][1]) - (lo[-1][1] - lo[-2][1]) * (q[0] - lo[-2][0]) <= 0:
                lo.pop()
            lo.append(q)
        for q in reversed(p):
            while len(up) >= 2 and (up[-1][0] - up[-2][0]) * (q[1] - up[-2][1]) - (up[-1][1] - up[-2][1]) * (q[0] - up[-2][0]) <= 0:
                up.pop()
            up.append(q)
        return lo[:-1] + up[:-1]
    ring = hull(cloud)
    e0, n0 = pts[0]
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    i0, i1 = math.floor((min(xs) - e0) / spacing), math.ceil((max(xs) - e0) / spacing)
    j0, j1 = math.floor((min(ys) - n0) / spacing), math.ceil((max(ys) - n0) / spacing)
    E, N = np.meshgrid(e0 + np.arange(i0, i1 + 1) * spacing, n0 + np.arange(j0, j1 + 1) * spacing)
    E, N = E.ravel(), N.ravel()
    inside = np.ones(E.shape, bool)
    for k in range(len(ring)):                            # a convex ring: every point left of every side
        (ax, ay), (bx, by) = ring[k], ring[(k + 1) % len(ring)]
        inside &= (bx - ax) * (N - ay) - (by - ay) * (E - ax) >= -1e-9
    E, N = E[inside], N[inside]
    if len(E) > GRID_MAX:
        raise ValueError(f"จุดมากเกินไป ({len(E):,} จุด) — เลือกระยะตารางห่างขึ้นหรือรัศมีน้อยลง "
                         f"(ไม่เกิน {GRID_MAX:,} จุด)")
    h = height or (lambda la, lo: dem_height(la, lo, zoom=15))

    def z_at(e, n):
        la, lo = S.from_utm(e, n, zone, datum)[:2]
        if datum != "WGS84":
            la, lo, _h = S.shift(la, lo, 0.0, datum, "WGS84", "KMR102")
        return h(la, lo)
    offset = 0.0
    if peg_z:
        d = [peg_z[m] - z for m, e, n in pegs if peg_z.get(m) is not None
             for z in [z_at(e, n)] if z is not None]
        offset = sum(d) / len(d) if d else 0.0
    out = []
    for k, (e, n) in enumerate(zip(E.tolist(), N.tolist())):
        z = z_at(e, n)
        out.append((f"P{k + 1}", round(e, 3), round(n, 3), None if z is None else round(z + offset, 3)))
    return {"points": out, "offset": offset, "n": len(out), "ring": ring,
            "source": SOURCE_DEM + (f" · ปรับระดับ {offset:+.2f} ม. ให้ตรงค่า Z ของหมุดที่ดิน" if peg_z and offset else "")}


def flow_field(points, cell: float) -> list:
    """Arrows of the water's way over the spot heights (owner 1 Jan «ให้มีลูกศรชี้ทิศทางน้ำไหลด้วย»): the points
    [(name, E, N, Z)] in square cells of ``cell`` m, a plane fitted in each → [(E, N, azimuth°, slope %)] at the
    cells' middles, downhill; flat cells (< 0.3 %) left out."""
    import math
    cells: dict = {}
    for _n, e, n, z in points:
        if z is None:
            continue
        cells.setdefault((math.floor(e / cell), math.floor(n / cell)), []).append((e, n, z))
    out = []
    for pts in cells.values():
        if len(pts) < 6 or len({round(p[0], 3) for p in pts}) < 2 or len({round(p[1], 3) for p in pts}) < 2:
            continue                                       # a cell cut to a line at the edge: no plane
        k = len(pts)
        me = sum(p[0] for p in pts) / k
        mn = sum(p[1] for p in pts) / k
        mz = sum(p[2] for p in pts) / k
        sxx = sum((p[0] - me) ** 2 for p in pts); syy = sum((p[1] - mn) ** 2 for p in pts)
        sxy = sum((p[0] - me) * (p[1] - mn) for p in pts)
        sxz = sum((p[0] - me) * (p[2] - mz) for p in pts); syz = sum((p[1] - mn) * (p[2] - mz) for p in pts)
        det = sxx * syy - sxy * sxy
        if abs(det) < 1e-9:
            continue
        a = (sxz * syy - syz * sxy) / det
        b = (syz * sxx - sxz * sxy) / det
        g = math.hypot(a, b)
        if g < 0.003:
            continue
        out.append((me, mn, math.degrees(math.atan2(-a, -b)) % 360.0, g * 100.0))
    return out
