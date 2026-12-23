# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""งานสำรวจ (owner, 19 Dec «เพิ่มเมนูงานสำรวจ … เมอเกเตอร์ ยีออเดซี ยีออพิสิก … การสำรวจในประเทศไทย มีมาตรฐาน
อะไรบ้าง»): the computations of the survey panel, pure Python, every constant from a source that can be read.

* ทรงรี (ellipsoids): WGS84 (NIMA TR8350.2), GRS80 (Moritz 1980), Everest 1830 (1937 adjustment) — the
  ellipsoid of Indian 1975 (EPSG:7015, as the EPSG dataset gives it: a 6,377,276.345 m, 1/f 300.8017).
* พิกัดภูมิศาสตร์ ⇄ UTM (Transverse Mercator, k0 0.9996, Krüger series to the 6th order — under a millimetre in a
  zone) with the point scale factor and the grid convergence; Thailand is in zones 47 (99° E) and 48 (105° E).
* Mercator (normal, on the ellipsoid) and the Web Mercator of the web maps (EPSG:3857, on the sphere of a).
* Datum Indian 1975 ⇄ WGS84: the three-parameter shift of the Royal Thai Survey Department (default), and
  EPSG:1304 for work that was done with the U.S. set.
* ความสูง GNSS → รทก.: H = h − N, absolute and relative to a bench mark; N from the geoid model TGM2017.
* ระยะและอะซิมุทบนทรงรี (geodesic inverse / direct, Vincenty 1975).
* ระยะพื้นดิน ⇄ ระยะกริด: the elevation factor R / (R + h) times the point scale factor (combined factor).
* วงรอบ (traverse): angular and linear misclosure, the ratio 1 : n, the compass-rule (Bowditch) adjustment.
* ระดับ (levelling): misclosure against an allowance C √K (C in mm, K the length in km).
* เนื้อที่: the shoelace area of the parcel and its ไร่ – งาน – ตารางวา (1 ไร่ = 4 งาน = 400 ตร.ว., 1 ตร.ว. = 4 ตร.ม.).
* ธรณีฟิสิกส์ (geophysics): normal gravity (Somigliana, GRS80 / WGS84), the free-air and Bouguer corrections, the
  apparent resistivity of the Wenner / Schlumberger / dipole–dipole arrays, the two-layer seismic refraction depth.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# ellipsoids
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Ellipsoid:
    name: str
    a: float                                    # semi-major axis, m
    inv_f: float                                # 1 / flattening

    @property
    def f(self) -> float:
        return 1.0 / self.inv_f

    @property
    def b(self) -> float:
        return self.a * (1.0 - self.f)

    @property
    def e2(self) -> float:
        return self.f * (2.0 - self.f)


WGS84 = Ellipsoid("WGS84", 6378137.0, 298.257223563)
GRS80 = Ellipsoid("GRS80", 6378137.0, 298.257222101)
EVEREST_1830 = Ellipsoid("Everest 1830 (1937 Adjustment)", 6377276.345, 300.8017)
ELLIPSOIDS = {"WGS84": WGS84, "GRS80": GRS80, "Indian 1975": EVEREST_1830}

#: the datums of the panel: name → (ellipsoid, the EPSG geographic CRS, the UTM CRS of zones 47 / 48)
DATUMS = {"WGS84": (WGS84, 4326, (32647, 32648)), "Indian 1975": (EVEREST_1830, 4240, (24047, 24048)),
          "Indian 1954": (EVEREST_1830, 4239, (23947, 23948))}

#: Indian 1954 to WGS84 (EPSG:1154, ±21 m): the datum of the maps before Indian 1975.
INDIAN54_TO_WGS84 = (217.0, 823.0, 299.0)

#: Indian 1975 to WGS84: code -> (name, accuracy m or None, tx, ty, tz, rx, ry, rz, ds). The Royal Thai Survey
#: Department's shift is the default, the one the road and land-check programs use too. "RTSD0" is the same
#: rounded to the metre, as the lecture «RTSD Indian1975» (ผศ.พ.ท.ดร.สรวิศ สุภเวชย์, ม.เกษตรศาสตร์) gives it for the
#: land maps of state land (+towgs84=204,838,295): 0.5 m away. "KMR102" is the standard for state-land maps
#: (กมร. 102-2551, from the Survey Department's announcement of 10 Jan 2551; it prints WGS84 to Indian 1975, so with
#: minus signs): 0.1 m rounding of the default, 3 cm away. EPSG:1304 is the U.S. set (TR8350.2), 1-3 m away.
#: EPSG:1812 (7 parameters) is NOT offered: as the EPSG dataset defines it (position vector) it lands about 180 m
#: from every one of these in Thailand, whatever its stated ±3 m.
INDIAN75_TO_WGS84 = {
    "RTSD": ("กรมแผนที่ทหาร (204.4798, 837.8940, 294.7765)", None, 204.4798, 837.8940, 294.7765,
             0.0, 0.0, 0.0, 0.0),
    "KMR102": ("มาตรฐาน กมร. 102-2551 (204.5, 837.9, 294.8) RMS 0.09 ม. — ที่ดินของรัฐ", None, 204.5, 837.9, 294.8,
               0.0, 0.0, 0.0, 0.0),
    "RTSD0": ("กรมแผนที่ทหาร ปัดเต็มเมตร (204, 838, 295) — ตามเอกสารบรรยาย", None, 204.0, 838.0, 295.0,
              0.0, 0.0, 0.0, 0.0),
    1304: ("EPSG:1304 (210, 814, 289) — ชุดของสหรัฐฯ ±5 ม.", 5.0, 210.0, 814.0, 289.0, 0.0, 0.0, 0.0, 0.0),
}
DEFAULT_SHIFT = "RTSD"

K0_UTM = 0.9996
FE_UTM = 500000.0
THAI_ZONES = (47, 48)


# ---------------------------------------------------------------------------
# geographic ⇄ geocentric, the datum shift
# ---------------------------------------------------------------------------

def to_xyz(lat, lon, h=0.0, ell=WGS84):
    """Geodetic (degrees, metres) → geocentric X, Y, Z (m)."""
    p, l = math.radians(lat), math.radians(lon)
    n = ell.a / math.sqrt(1.0 - ell.e2 * math.sin(p) ** 2)
    return ((n + h) * math.cos(p) * math.cos(l), (n + h) * math.cos(p) * math.sin(l),
            (n * (1.0 - ell.e2) + h) * math.sin(p))


def from_xyz(x, y, z, ell=WGS84):
    """Geocentric → geodetic (degrees, degrees, metres), iterated to 1e-12 rad."""
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1.0 - ell.e2))
    h = 0.0
    for _ in range(12):
        n = ell.a / math.sqrt(1.0 - ell.e2 * math.sin(lat) ** 2)
        h = p / math.cos(lat) - n
        new = math.atan2(z, p * (1.0 - ell.e2 * n / (n + h)))
        if abs(new - lat) < 1e-12:
            lat = new
            break
        lat = new
    return math.degrees(lat), math.degrees(lon), h


def helmert(x, y, z, tx, ty, tz, rx=0.0, ry=0.0, rz=0.0, ds=0.0, inverse=False):
    """The 7-parameter similarity (position-vector convention, rotations in arc-seconds, scale in ppm, the
    small-angle form of EPSG method 9606); ``inverse`` applies the reverse."""
    s = 1.0 + ds * 1e-6
    r = math.pi / (180.0 * 3600.0)
    rx, ry, rz = rx * r, ry * r, rz * r
    if not inverse:
        return (tx + s * (x - rz * y + ry * z), ty + s * (rz * x + y - rx * z), tz + s * (-ry * x + rx * y + z))
    gx, gy, gz = x, y, z                          # the reverse: solved by iteration on the forward
    px, py, pz = (x - tx) / s, (y - ty) / s, (z - tz) / s
    px, py, pz = (px + rz * py - ry * pz, -rz * px + py + rx * pz, ry * px - rx * py + pz)
    for _ in range(4):
        fx, fy, fz = helmert(px, py, pz, tx, ty, tz, rx / r, ry / r, rz / r, ds)
        px, py, pz = px - (fx - gx), py - (fy - gy), pz - (fz - gz)
    return px, py, pz


def indian75_to_wgs84(lat, lon, h=0.0, code=DEFAULT_SHIFT):
    _n, _acc, tx, ty, tz, rx, ry, rz, ds = INDIAN75_TO_WGS84[code]
    return from_xyz(*helmert(*to_xyz(lat, lon, h, EVEREST_1830), tx, ty, tz, rx, ry, rz, ds), WGS84)


def wgs84_to_indian75(lat, lon, h=0.0, code=DEFAULT_SHIFT):
    _n, _acc, tx, ty, tz, rx, ry, rz, ds = INDIAN75_TO_WGS84[code]
    return from_xyz(*helmert(*to_xyz(lat, lon, h, WGS84), tx, ty, tz, rx, ry, rz, ds, inverse=True), EVEREST_1830)


def shift(lat, lon, h, src, dst, code=DEFAULT_SHIFT):
    if src == dst:
        return lat, lon, h
    if src == "Indian 1975":
        lat, lon, h = indian75_to_wgs84(lat, lon, h, code)
    elif src == "Indian 1954":
        lat, lon, h = from_xyz(*helmert(*to_xyz(lat, lon, h, EVEREST_1830), *INDIAN54_TO_WGS84), WGS84)
    if dst == "Indian 1975":
        return wgs84_to_indian75(lat, lon, h, code)
    if dst == "Indian 1954":
        return from_xyz(*helmert(*to_xyz(lat, lon, h, WGS84), *INDIAN54_TO_WGS84, inverse=True), EVEREST_1830)
    return lat, lon, h


def shift_note(src, dst, code=DEFAULT_SHIFT) -> str:
    """What a change of datum used, for the result."""
    t = []
    if "Indian 1975" in (src, dst):
        t.append(INDIAN75_TO_WGS84[code][0])
    if "Indian 1954" in (src, dst):
        t.append("Indian 1954 (217, 823, 299) ±21 ม.")
    return " · ".join(t)


# ---------------------------------------------------------------------------
# Transverse Mercator / UTM (Krüger n-series, Karney 2011 eq. 35–36 to n^6)
# ---------------------------------------------------------------------------

def _tm_coeffs(ell):
    n = ell.f / (2.0 - ell.f)
    n2, n3, n4, n5, n6 = n * n, n ** 3, n ** 4, n ** 5, n ** 6
    A = ell.a / (1.0 + n) * (1.0 + n2 / 4.0 + n4 / 64.0 + n6 / 256.0)
    alpha = (n / 2 - 2 * n2 / 3 + 5 * n3 / 16 + 41 * n4 / 180 - 127 * n5 / 288 + 7891 * n6 / 37800,
             13 * n2 / 48 - 3 * n3 / 5 + 557 * n4 / 1440 + 281 * n5 / 630 - 1983433 * n6 / 1935360,
             61 * n3 / 240 - 103 * n4 / 140 + 15061 * n5 / 26880 + 167603 * n6 / 181440,
             49561 * n4 / 161280 - 179 * n5 / 168 + 6601661 * n6 / 7257600,
             34729 * n5 / 80640 - 3418889 * n6 / 1995840,
             212378941 * n6 / 319334400)
    beta = (n / 2 - 2 * n2 / 3 + 37 * n3 / 96 - n4 / 360 - 81 * n5 / 512 + 96199 * n6 / 604800,
            n2 / 48 + n3 / 15 - 437 * n4 / 1440 + 46 * n5 / 105 - 1118711 * n6 / 3870720,
            17 * n3 / 480 - 37 * n4 / 840 - 209 * n5 / 4480 + 5569 * n6 / 90720,
            4397 * n4 / 161280 - 11 * n5 / 504 - 830251 * n6 / 7257600,
            4583 * n5 / 161280 - 108847 * n6 / 3991680,
            20648693 * n6 / 638668800)
    return n, A, alpha, beta


def zone_of(lon) -> int:
    return int(math.floor((lon + 180.0) / 6.0)) % 60 + 1


def central_meridian(zone) -> float:
    return zone * 6.0 - 183.0


def tm_forward(lat, lon, lon0, ell=WGS84, k0=K0_UTM, fe=FE_UTM, fn=0.0):
    """(E, N, point scale factor k, grid convergence γ degrees) of a point."""
    n, A, alpha, _b = _tm_coeffs(ell)
    e = math.sqrt(ell.e2)
    p = math.radians(lat)
    lam = math.radians(lon - lon0)
    t = math.sinh(math.atanh(math.sin(p)) - 2 * math.sqrt(n) / (1 + n) * math.atanh(2 * math.sqrt(n) / (1 + n)
                                                                                     * math.sin(p)))
    xi_ = math.atan2(t, math.cos(lam))
    eta_ = math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    xi, eta = xi_, eta_
    sp = 1.0
    sq = 0.0
    for j, a_ in enumerate(alpha, 1):
        xi += a_ * math.sin(2 * j * xi_) * math.cosh(2 * j * eta_)
        eta += a_ * math.cos(2 * j * xi_) * math.sinh(2 * j * eta_)
        sp += 2 * j * a_ * math.cos(2 * j * xi_) * math.cosh(2 * j * eta_)
        sq += 2 * j * a_ * math.sin(2 * j * xi_) * math.sinh(2 * j * eta_)
    E = fe + k0 * A * eta
    N = fn + k0 * A * xi
    # scale and convergence (Karney 2011 eq. 25–28)
    gam_ = math.atan(t / math.sqrt(1 + t * t) * math.tan(lam))
    gam = gam_ + math.atan2(sq, sp)
    k_ = math.sqrt(1 - ell.e2 * math.sin(p) ** 2) * math.sqrt(1 + math.tan(p) ** 2) / math.hypot(t, math.cos(lam))
    k = k0 * A / ell.a * math.hypot(sp, sq) * k_
    del e
    return E, N, k, math.degrees(gam)


def tm_inverse(E, N, lon0, ell=WGS84, k0=K0_UTM, fe=FE_UTM, fn=0.0):
    """(latitude, longitude) degrees of a grid point."""
    n, A, _a, beta = _tm_coeffs(ell)
    e = math.sqrt(ell.e2)
    xi = (N - fn) / (k0 * A)
    eta = (E - fe) / (k0 * A)
    xi_, eta_ = xi, eta
    for j, b_ in enumerate(beta, 1):
        xi_ -= b_ * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta_ -= b_ * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    t_ = math.sin(xi_) / math.hypot(math.sinh(eta_), math.cos(xi_))
    lam = math.atan2(math.sinh(eta_), math.cos(xi_))
    t = t_
    for _ in range(15):                          # τ from τ' (Karney 2011 eq. 19–21, Newton)
        sig = math.sinh(e * math.atanh(e * t / math.sqrt(1 + t * t)))
        tp = t * math.sqrt(1 + sig * sig) - sig * math.sqrt(1 + t * t)
        dt = (t_ - tp) / math.sqrt(1 + tp * tp) * (1 + (1 - ell.e2) * t * t) / ((1 - ell.e2) * math.sqrt(1 + t * t))
        t += dt
        if abs(dt) < 1e-14:
            break
    return math.degrees(math.atan(t)), lon0 + math.degrees(lam)


def to_utm(lat, lon, datum="WGS84", zone=None):
    """{zone, E, N, k, convergence} of a point (northern hemisphere, as Thailand)."""
    ell = DATUMS[datum][0]
    z = zone or zone_of(lon)
    E, N, k, g = tm_forward(lat, lon, central_meridian(z), ell)
    return {"zone": z, "E": E, "N": N, "k": k, "convergence": g, "epsg": DATUMS[datum][2][THAI_ZONES.index(z)]
            if z in THAI_ZONES else None}


def from_utm(E, N, zone, datum="WGS84"):
    return tm_inverse(E, N, central_meridian(zone), DATUMS[datum][0])


# ---------------------------------------------------------------------------
# Mercator
# ---------------------------------------------------------------------------

def mercator(lat, lon, lon0=0.0, ell=WGS84, k0=1.0):
    """The normal Mercator on the ellipsoid (EPSG method 9804): (x, y) m and its scale factor at the point."""
    e = math.sqrt(ell.e2)
    p = math.radians(lat)
    x = ell.a * k0 * math.radians(lon - lon0)
    y = ell.a * k0 * math.log(math.tan(math.pi / 4 + p / 2) * ((1 - e * math.sin(p)) / (1 + e * math.sin(p))) ** (e / 2))
    k = k0 * math.sqrt(1 - ell.e2 * math.sin(p) ** 2) / math.cos(p)
    return x, y, k


def web_mercator(lat, lon):
    """EPSG:3857 (the web maps): the sphere of radius a."""
    a = WGS84.a
    return a * math.radians(lon), a * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


# ---------------------------------------------------------------------------
# geodesics (Vincenty 1975)
# ---------------------------------------------------------------------------

def inverse(lat1, lon1, lat2, lon2, ell=WGS84):
    """(distance m, forward azimuth °, back azimuth °) on the ellipsoid."""
    a, b, f = ell.a, ell.b, ell.f
    L = math.radians(lon2 - lon1)
    U1 = math.atan((1 - f) * math.tan(math.radians(lat1)))
    U2 = math.atan((1 - f) * math.tan(math.radians(lat2)))
    sU1, cU1, sU2, cU2 = math.sin(U1), math.cos(U1), math.sin(U2), math.cos(U2)
    lam = L
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(cU2 * sl, cU1 * sU2 - sU1 * cU2 * cl)
        if ss == 0:
            return 0.0, 0.0, 0.0
        cs = sU1 * sU2 + cU1 * cU2 * cl
        sig = math.atan2(ss, cs)
        sa = cU1 * cU2 * sl / ss
        c2a = 1 - sa * sa
        c2sm = cs - 2 * sU1 * sU2 / c2a if c2a else 0.0
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        prev = lam
        lam = L + (1 - C) * f * sa * (sig + C * ss * (c2sm + C * cs * (-1 + 2 * c2sm * c2sm)))
        if abs(lam - prev) < 1e-12:
            break
    u2 = c2a * (a * a - b * b) / (b * b)
    A_ = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B_ = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    ds = B_ * ss * (c2sm + B_ / 4 * (cs * (-1 + 2 * c2sm ** 2) - B_ / 6 * c2sm * (-3 + 4 * ss * ss)
                                     * (-3 + 4 * c2sm ** 2)))
    s = b * A_ * (sig - ds)
    a1 = math.degrees(math.atan2(cU2 * math.sin(lam), cU1 * sU2 - sU1 * cU2 * math.cos(lam))) % 360.0
    a2 = (math.degrees(math.atan2(cU1 * math.sin(lam), -sU1 * cU2 + cU1 * sU2 * math.cos(lam))) + 180.0) % 360.0
    return s, a1, a2


def direct(lat1, lon1, az, s, ell=WGS84):
    """The point (lat, lon °) at distance ``s`` m on the forward azimuth ``az`` °."""
    a, b, f = ell.a, ell.b, ell.f
    a1 = math.radians(az)
    U1 = math.atan((1 - f) * math.tan(math.radians(lat1)))
    s1 = math.atan2(math.tan(U1), math.cos(a1))
    sa = math.cos(U1) * math.sin(a1)
    c2a = 1 - sa * sa
    u2 = c2a * (a * a - b * b) / (b * b)
    A_ = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B_ = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    sig = s / (b * A_)
    for _ in range(200):
        c2sm = math.cos(2 * s1 + sig)
        ss, cs = math.sin(sig), math.cos(sig)
        ds = B_ * ss * (c2sm + B_ / 4 * (cs * (-1 + 2 * c2sm ** 2) - B_ / 6 * c2sm * (-3 + 4 * ss * ss)
                                         * (-3 + 4 * c2sm ** 2)))
        prev = sig
        sig = s / (b * A_) + ds
        if abs(sig - prev) < 1e-12:
            break
    ss, cs = math.sin(sig), math.cos(sig)
    c2sm = math.cos(2 * s1 + sig)
    sU1, cU1 = math.sin(U1), math.cos(U1)
    lat2 = math.atan2(sU1 * cs + cU1 * ss * math.cos(a1),
                      (1 - f) * math.hypot(sa, sU1 * ss - cU1 * cs * math.cos(a1)))
    lam = math.atan2(ss * math.sin(a1), cU1 * cs - sU1 * ss * math.cos(a1))
    C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
    L = lam - (1 - C) * f * sa * (sig + C * ss * (c2sm + C * cs * (-1 + 2 * c2sm * c2sm)))
    return math.degrees(lat2), lon1 + math.degrees(L)


# ---------------------------------------------------------------------------
# ground ⇄ grid
# ---------------------------------------------------------------------------

def mean_radius(lat, ell=WGS84) -> float:
    """√(M N), the Gaussian mean radius of curvature at the latitude."""
    p = math.radians(lat)
    w = 1 - ell.e2 * math.sin(p) ** 2
    return ell.a * math.sqrt(1 - ell.e2) / w


def combined_factor(lat, lon, h, datum="WGS84") -> dict:
    """{k (point scale), ef (elevation factor R / (R + h)), cf (= k·ef)}: grid = ground × cf."""
    u = to_utm(lat, lon, datum)
    R = mean_radius(lat, DATUMS[datum][0])
    ef = R / (R + h)
    return {"k": u["k"], "ef": ef, "cf": u["k"] * ef, "zone": u["zone"]}


# ---------------------------------------------------------------------------
# traverse and levelling
# ---------------------------------------------------------------------------

def dms(v: float) -> str:
    s = "-" if v < 0 else ""
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    sec = (v - d - m / 60) * 3600
    if sec >= 59.995:
        sec, m = 0.0, m + 1
    if m >= 60:
        m, d = m - 60, d + 1
    return f"{s}{d}°{m:02d}′{sec:05.2f}″"


def parse_angle(text) -> float:
    """«123.4567», «123 27 24», «123°27′24″», «123-27-24.5» → degrees."""
    t = str(text).strip()
    for ch in "°′″'\":-dms":
        t = t.replace(ch, " ")
    parts = [float(p) for p in t.split()]
    if not parts:
        raise ValueError(text)
    sign = -1.0 if str(text).strip().startswith("-") else 1.0
    d = abs(parts[0]) + (parts[1] / 60 if len(parts) > 1 else 0) + (parts[2] / 3600 if len(parts) > 2 else 0)
    return sign * d


def traverse(start, az0, angles, dists, close=None, close_az=None) -> dict:
    """A traverse from ``start`` (E, N) on the back-sight azimuth ``az0`` (°, the line into the first station
    reversed), the measured angles to the right (°) and distances (m). A loop closes on ``start`` (close None)
    or on a known point ``close`` with its closing azimuth ``close_az``. The angular misclosure is spread
    evenly, the linear one by the compass (Bowditch) rule. Returns the adjusted points and the misclosures."""
    n = len(dists)
    az = []
    a = az0
    for ang in angles[:n]:
        a = (a + ang + 180.0) % 360.0
        az.append(a)
    ang_mis = 0.0
    if close is None and len(angles) >= n:            # a loop: the interior angles sum to (n − 2)·180
        ang_mis = sum(angles[:n]) - (n - 2) * 180.0
        if abs(ang_mis) > 180:                        # exterior angles
            ang_mis = sum(angles[:n]) - (n + 2) * 180.0
    elif close_az is not None and len(angles) > n:
        last = (az[-1] + angles[n] + 180.0) % 360.0
        ang_mis = ((last - close_az + 180.0) % 360.0) - 180.0
    corr = -ang_mis / max(len(angles), 1)
    az = [((a0 + corr * (i + 1)) % 360.0) for i, a0 in enumerate(az)]
    dE = [d * math.sin(math.radians(a0)) for d, a0 in zip(dists, az)]
    dN = [d * math.cos(math.radians(a0)) for d, a0 in zip(dists, az)]
    end = close or start
    fE = start[0] + sum(dE) - end[0]
    fN = start[1] + sum(dN) - end[1]
    L = sum(dists)
    lin = math.hypot(fE, fN)
    pts = [tuple(start)]
    e, nn = start
    for d, de, dn in zip(dists, dE, dN):
        e += de - fE * d / L
        nn += dn - fN * d / L
        pts.append((e, nn))
    return {"azimuths": az, "angular_misclosure_sec": ang_mis * 3600.0, "fE": fE, "fN": fN,
            "linear_misclosure": lin, "length": L, "ratio": (L / lin) if lin > 1e-12 else float("inf"),
            "points": pts}


def levelling(start_rl, backsights, foresights, close_rl=None, length_km=None, c_mm=None) -> dict:
    """Rise-and-fall of a level line: {rls, misclosure mm, allowance mm (C √K), passes}."""
    rls = [float(start_rl)]
    for bs, fs in zip(backsights, foresights):
        rls.append(rls[-1] + float(bs) - float(fs))
    target = float(start_rl) if close_rl is None else float(close_rl)
    mis = (rls[-1] - target) * 1000.0
    allow = (c_mm * math.sqrt(length_km)) if (c_mm and length_km) else None
    return {"rls": rls, "misclosure_mm": mis, "allowance_mm": allow,
            "passes": None if allow is None else abs(mis) <= allow + 1e-9}


# ---------------------------------------------------------------------------
# area
# ---------------------------------------------------------------------------

def area(points) -> float:
    """The shoelace area (m²) of a closed polygon of (E, N)."""
    s = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def rai_ngan_wa(m2: float) -> tuple:
    """(ไร่, งาน, ตารางวา) of an area: 1 ไร่ = 1,600 ตร.ม. = 4 งาน, 1 งาน = 100 ตร.ว., 1 ตร.ว. = 4 ตร.ม."""
    wa = m2 / 4.0
    rai = int(wa // 400)
    ngan = int((wa - rai * 400) // 100)
    return rai, ngan, wa - rai * 400 - ngan * 100


def rai_text(m2: float) -> str:
    r, n, w = rai_ngan_wa(m2)
    return f"{r} ไร่ {n} งาน {w:.1f} ตารางวา"


# ---------------------------------------------------------------------------
# geophysics
# ---------------------------------------------------------------------------

#: Somigliana's closed form of the normal gravity: (γ at the equator m/s², k, e²) — GRS80 (Moritz 1980),
#: WGS84 (NIMA TR8350.2 eq. 4-1)
NORMAL_GRAVITY = {"GRS80": (9.7803267715, 0.001931851353, 0.00669438002290),
                  "WGS84": (9.7803253359, 0.00193185265241, 0.00669437999013)}
FREE_AIR_MGAL_PER_M = 0.3086                      # the vertical gradient of normal gravity
G_NEWTON = 6.674e-11                              # CODATA 2018, m³ kg⁻¹ s⁻²


def normal_gravity(lat, model="GRS80") -> float:
    """γ at the ellipsoid (mGal)."""
    ge, k, e2 = NORMAL_GRAVITY[model]
    s2 = math.sin(math.radians(lat)) ** 2
    return ge * (1 + k * s2) / math.sqrt(1 - e2 * s2) * 1e5


def bouguer_slab(h, rho=2670.0) -> float:
    """2πGρh (mGal) of an infinite slab of ``h`` m and density ``rho`` kg/m³."""
    return 2 * math.pi * G_NEWTON * rho * h * 1e5


def gravity_anomaly(g_obs_mgal, lat, h, rho=2670.0, model="GRS80") -> dict:
    """The free-air and the simple Bouguer anomalies of a station (mGal)."""
    fa = g_obs_mgal - normal_gravity(lat, model) + FREE_AIR_MGAL_PER_M * h
    return {"normal": normal_gravity(lat, model), "free_air": fa, "bouguer": fa - bouguer_slab(h, rho)}


def apparent_resistivity(array, R, a=None, ab2=None, mn2=None, n=None) -> float:
    """ρa (Ω·m) of a four-electrode reading R = ΔV / I (Ω): Wenner 2πa; Schlumberger π(L² − l²)/(2l) with
    L = AB/2, l = MN/2; dipole–dipole π n (n + 1)(n + 2) a."""
    if array == "wenner":
        return 2 * math.pi * a * R
    if array == "schlumberger":
        return math.pi * (ab2 ** 2 - mn2 ** 2) / (2 * mn2) * R
    if array == "dipole":
        return math.pi * n * (n + 1) * (n + 2) * a * R
    raise ValueError(array)


def refraction_depth(v1, v2, ti=None, xc=None) -> float:
    """The depth (m) to the top of the second layer of a two-layer seismic refraction: from the intercept
    time ``ti`` (s), z = ti v1 v2 / (2 √(v2² − v1²)), or from the crossover distance ``xc`` (m),
    z = xc/2 · √((v2 − v1)/(v2 + v1))."""
    if v2 <= v1:
        raise ValueError("v2 must be faster than v1")
    if ti is not None:
        return ti * v1 * v2 / (2 * math.sqrt(v2 * v2 - v1 * v1))
    return xc / 2 * math.sqrt((v2 - v1) / (v2 + v1))


# ---- total-station points tied to the national datum (ข้อ 64, the owner's «การทำงานสำรวจที่ดินเพื่อวางผัง
#      โครงการ และการเขียน CONTOUR»: the CSV off the instrument is A name, B N, C E, D Z; Z is moved onto
#      รทก. by the difference at the benchmark — e.g. 101.261 − 19.608 = 81.653 — added to every point) ----
def parse_points(text: str) -> list:
    """[(name, N, E, Z)] of a total-station CSV (name, N, E, Z per line; commas, tabs or spaces)."""
    out = []
    for line in (text or "").splitlines():
        f = [x.strip() for x in line.replace("\t", ",").replace(";", ",").split(",")]
        if len(f) == 1:
            f = line.split()
        if len(f) < 4:
            continue
        try:
            out.append((f[0], float(f[1]), float(f[2]), float(f[3])))
        except ValueError:
            continue                                  # a header line
    return out


def link_to_bm(points, bm_name: str, bm_rl: float) -> dict:
    """Every point's Z moved onto the datum through the benchmark ``bm_name`` of known ``bm_rl`` (m รทก.)."""
    bm = next((p for p in points if str(p[0]).strip() == str(bm_name).strip()), None)
    if bm is None:
        raise ValueError(f"ไม่พบจุด {bm_name} ในรายการจุดสำรวจ")
    d = float(bm_rl) - float(bm[3])
    return {"diff": d, "points": [(n, N, E, Z + d) for n, N, E, Z in points]}


GNSS_BASELINE_MAX = 10000.0                     # m: the relative method, table 03-1 of the lecture
GEOID_RANGE = (-50.0, 10.0)                     # m: the scale of the TGM2017 map of Thailand, figure 03-7


def gnss_levels(rows):
    """Heights above mean sea level from GNSS (lecture «ความสูงจีออยด์», วิชา 01218411). ``rows`` = [(name, lat, lon,
    h, N, known H or None)], h above the WGS84 ellipsoid, N the geoid undulation. The absolute height is H = h − N.
    The first row with a known H is the bench mark of the relative method: H2 = H1 + (h2 − h1) − (N2 − N1), which
    drops what the receiver and the geoid model have in common; every other known H is a check on it."""
    if not rows:
        raise ValueError("ยังไม่มีหมุดที่กรอก h และ N ครบ")
    for r in rows:
        if not GEOID_RANGE[0] <= r[4] <= GEOID_RANGE[1]:
            raise ValueError(f"หมุด {r[0]}: N = {r[4]:.3f} ม. อยู่นอกช่วงของประเทศไทย "
                             f"({GEOID_RANGE[0]:.0f} ถึง {GEOID_RANGE[1]:+.0f} ม.) — ส่วนใหญ่ N เป็นค่าลบ ตรวจเครื่องหมาย")
    ref = next((r for r in rows if r[5] is not None), None)
    out = []
    for name, lat, lon, h, n, known in rows:
        d = dict(name=name, lat=lat, lon=lon, h=h, N=n, H_abs=h - n, H_rel=None, dist=None, far=False, check=None)
        if ref is not None:
            d["H_rel"] = ref[5] + (h - ref[3]) - (n - ref[4])
            d["dist"] = inverse(ref[1], ref[2], lat, lon)[0]
            d["far"] = d["dist"] > GNSS_BASELINE_MAX
            if known is not None and name != ref[0]:
                d["check"] = d["H_rel"] - known
        out.append(d)
    return {"ref": ref[0] if ref else None, "offset": ref[5] - (ref[3] - ref[4]) if ref else None, "points": out}


def tgm_input(points) -> str:
    """INPUT.DAT of the Survey Department's TGM2017 program: name, latitude, longitude (degrees), tab between."""
    for p in points:
        if any(ch.isspace() for ch in p[0]):
            raise ValueError(f"ชื่อหมุด «{p[0]}» มีช่องว่าง — โปรแกรม TGM2017 แยกคอลัมน์ด้วยช่องว่าง")
    return "".join(f"{n}\t{lat:.8f}\t{lon:.8f}\n" for n, lat, lon in points)


def tgm_output(text) -> dict:
    """{name: N} of OUTPUT.DAT: name, latitude, longitude, N."""
    out = {}
    for line in text.splitlines():
        c = line.split()
        try:
            out[c[0]] = [float(v) for v in c[1:4]][2]
        except (IndexError, ValueError):
            continue                            # a heading or an empty line
    if not out:
        raise ValueError("อ่านค่า N ไม่ได้ — ต้องเป็นไฟล์ OUTPUT.DAT (ชื่อหมุด ละติจูด ลองจิจูด N)")
    return out


def points_csv(points) -> str:
    return "\n".join(f"{n},{N:.4f},{E:.4f},{Z:.4f}" for n, N, E, Z in points) + "\n"
