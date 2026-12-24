# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แผนที่และเส้นโครงแผนที่ — from the owner's lessons «เส้นโครงแผนที่» (tutorials 3–6 and 8), «ระบบพิกัดที่ใช้บนแผนที่» and
«ทิศทาง» (mrnb030), whose tables are the tests; the projections are checked against PROJ as well.

* MGRS grid references of the WGS84 maps (ชุด L7018) and the number of the 1:50,000 sheet: 15′ × 15′, four to a block of
  30′ — 5138 II is the lesson's own sheet, SE quarter of 14°30′–15° N, 100°30′–101° E;
* azimuth, back azimuth, bearing, mils and grads; true, grid and magnetic north;
* Transverse Mercator, Mercator and Lambert conformal conic with any ellipsoid and any parameters.
"""
from __future__ import annotations

import math
import re

from core import wanic_survey as S

BANDS = "CDEFGHJKLMNPQRSTUVWX"
ROWS = "ABCDEFGHJKLMNPQRSTUV"
COLS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")


def _band(lat):
    if not 0 <= lat < 84:
        raise ValueError("ใช้ได้เฉพาะละติจูดเหนือ 0°–84°")
    return BANDS[min(int((lat + 80) // 8), 19)]


def mgrs(E: float, N: float, zone: int, digits: int = 5) -> str:
    """The grid reference of a UTM point; the figures are cut, not rounded, as a map is read."""
    lat, _lon = S.from_utm(E, N, zone)
    c = int(E // 100000)
    if not 1 <= c <= 8:
        raise ValueError("ค่า E อยู่นอกโซน UTM")
    col = COLS[(zone - 1) % 3][c - 1]
    row = ROWS[(int(N // 100000) + (5 if zone % 2 == 0 else 0)) % 20]
    p = 10 ** (5 - digits)
    e, n = int(round(E % 100000, 3) // p), int(round(N % 100000, 3) // p)
    return f"{zone}{_band(lat)} {col}{row} {e:0{digits}d} {n:0{digits}d}"


def from_mgrs(text: str) -> dict:
    """«47P PR 6200 2100» → the south-west corner of its square: zone, E, N and the size of the square, m."""
    t = "".join(text.upper().split())
    i = 0
    while i < len(t) and t[i].isdigit():
        i += 1
    head, fig = t[i:i + 3], t[i + 3:]
    if not 1 <= i <= 2 or len(head) != 3 or not head.isalpha() or (fig and not fig.isdigit()) or len(fig) % 2 or len(fig) > 10:
        raise ValueError("รูปแบบพิกัด MGRS ไม่ถูกต้อง เช่น 47P PR 62000 21000")
    zone, band, col, row = int(t[:i]), *head
    if not 1 <= zone <= 60 or band not in BANDS[10:]:
        raise ValueError("เลขอักษรประจำเขตกริดไม่ถูกต้อง (ใช้ได้เฉพาะซีกโลกเหนือ)")
    if col not in COLS[(zone - 1) % 3] or row not in ROWS:
        raise ValueError(f"อักษรจัตุรัสแสนเมตร {col}{row} ไม่มีในโซน {zone}")
    h = len(fig) // 2
    p = 10 ** (5 - h)
    E = (COLS[(zone - 1) % 3].index(col) + 1) * 100000 + (int(fig[:h]) * p if h else 0)
    N = ((ROWS.index(row) - (5 if zone % 2 == 0 else 0)) % 20) * 100000 + (int(fig[h:]) * p if h else 0)
    lat0 = BANDS.index(band) * 8 - 80
    top = 84 if band == "X" else lat0 + 8
    while N < 9400000:                                 # the letters come round every 2,000 km: the one in the band
        # a square that straddles the band's edge has its corner just below it
        a, b = S.from_utm(E, N, zone)[0], S.from_utm(E + p, N + p, zone)[0]
        if b >= lat0 and a < top:
            return {"zone": zone, "E": float(E), "N": float(N), "size": p}
        N += 2000000
    raise ValueError(f"จัตุรัส {col}{row} ไม่อยู่ในเขต {zone}{band}")


def sheet(lat: float, lon: float) -> dict:
    """The 1:50,000 sheet of a point in Thailand: its number and its corners (name, lat, lon)."""
    if not (5 <= lat < 21 and 97 <= lon < 106):
        raise ValueError("จุดอยู่นอกประเทศไทย")
    i, j = math.floor(lon * 4 + 1e-9), math.floor(lat * 4 + 1e-9)
    col, row = 51 + (i // 2 - 201), 38 + (j // 2 - 29)
    quarter = {(1, 1): "I", (1, 0): "II", (0, 0): "III", (0, 1): "IV"}[(i % 2, j % 2)]
    w, s = i / 4, j / 4
    return {"no": f"{col:02d}{row:02d} {quarter}",
            "corners": [("ซ้ายล่าง", s, w), ("ขวาล่าง", s, w + .25), ("ซ้ายบน", s + .25, w), ("ขวาบน", s + .25, w + .25)]}


#: sheets of a 1:4,000 sheet along one side, by scale (ระเบียบสร้างระวาง พ.ศ. 2547 ภาคผนวก ข รูปที่ 3)
LAND_SCALES = {4000: 1, 2000: 2, 1000: 4, 500: 8}


def land_part(E: float, N: float, scale: int) -> int:
    """The number of the larger-scale sheet in its 1:4,000 sheet, from the upper left, along the rows."""
    n = LAND_SCALES[scale]
    size = 2000 / n
    col, row = int(((E + .005) % 2000) // size), int(((N + .005) % 2000) // size)
    return (n - 1 - row) * n + col + 1


def land_sheet(E: float, N: float, zone: int) -> dict:
    """The Department of Lands' UTM sheet 1:4,000 (2 × 2 km, 2,500 ไร่) of an Indian 1975 point: the number of the L7017
    sheet its lower left corner lies on, then the last two figures of the corner's km, E and N — «4936II9400» (คู่มือ
    การใช้งาน GIS สำหรับการบริหารจัดการที่ดิน, กรมที่ดิน พ.ศ. 2564, ข้อ 2.1.2)."""
    # a point on the edge comes back from a change of datum 1 mm short
    e, n = int((E + .005) // 2000) * 2000, int((N + .005) // 2000) * 2000
    no = sheet(*S.from_utm(e, n, zone, "Indian 1975"))["no"].replace(" ", "")
    return {"no": f"{no}{e // 1000 % 100:02d}{n // 1000 % 100:02d}", "zone": zone, "E": float(e), "N": float(n), "size": 2000}


def from_land_sheet(text: str) -> dict:
    """«4936II9400», «4936 II 9400» → zone and lower left corner on Indian 1975."""
    part = re.fullmatch(r"(.*\d{4})\s*-\s*(\d{1,2})\s*\(\s*1\s*[:/]\s*([\d,]+)\s*\)\s*", text)
    if part:                                                            # «5136 IV 6636-11 (1:1000)»
        r, scale, k = from_land_sheet(part[1]), int(part[3].replace(",", "")), int(part[2])
        n = LAND_SCALES.get(scale, 1)
        if n == 1 or not 1 <= k <= n * n:
            raise ValueError("หมายเลขแผ่นไม่ถูกต้อง: 1:2,000 มี 1–4 · 1:1,000 มี 1–16 · 1:500 มี 1–64")
        row, col = divmod(k - 1, n)
        size = 2000 // n
        return {**r, "no": f"{r['no']}-{k} (1:{scale})", "E": r["E"] + col * size, "N": r["N"] + (n - 1 - row) * size, "size": size}
    m = re.fullmatch(r"(\d\d)(\d\d)(IV|I{1,3}|[1-4])(\d\d)(\d\d)", re.sub(r"[\s\-/]", "", text.upper()))
    if not m or int(m[4]) % 2 or int(m[5]) % 2:
        raise ValueError("เลขระวาง 1:4,000 ไม่ถูกต้อง เช่น 4936II9400 (เลขสองชุดท้ายต้องเป็นเลขคู่)")
    q = {"1": "I", "2": "II", "3": "III", "4": "IV"}.get(m[3], m[3])
    lon = (int(m[1]) - 51 + 201) / 2 + (.25 if q in ("I", "II") else 0)
    lat = (int(m[2]) - 38 + 29) / 2 + (.25 if q in ("I", "IV") else 0)
    want = f"{m[1]}{m[2]}{q}{m[4]}{m[5]}"
    for zone in S.THAI_ZONES:
        if not S.central_meridian(zone) - 3.01 <= lon + .125 <= S.central_meridian(zone) + 3.01:
            continue
        u = S.to_utm(lat + .125, lon + .125, "Indian 1975", zone)
        # the only corner with these figures within 50 km of the middle of the 1:50,000 sheet
        e, n = (round((c / 1000 - int(k)) / 100) * 100 + int(k) for c, k in ((u["E"], m[4]), (u["N"], m[5])))
        try:
            r = land_sheet(e * 1000, n * 1000, zone)
        except ValueError:
            continue
        if r["no"] == want:
            return r
    raise ValueError(f"ไม่มีระวาง {want}: เลขสี่ตัวท้ายไม่อยู่ในแผ่น {m[1]}{m[2]} {q}")


# -- directions --------------------------------------------------------------------------------

def bearing(az: float) -> str:
    az %= 360
    q = int(az // 90)
    a = (az, 180 - az, az - 180, 360 - az)[q]
    return f"{'NSSN'[q]} {S.dms(a)} {'EEWW'[q]}"


def parse_direction(text: str) -> float:
    """An azimuth, or a bearing «S 25 30 00 E» → azimuth."""
    t = text.strip().upper()
    if t[:1] in ("N", "S") and t:
        if t[-1] not in "EW":
            raise ValueError("แบริ่งต้องลงท้ายด้วย E หรือ W เช่น S 25 30 00 E")
        a = S.parse_angle(t[1:-1])
        if not 0 <= a <= 90:
            raise ValueError("แบริ่งต้องอยู่ระหว่าง 0° ถึง 90°")
        return {"NE": a, "SE": 180 - a, "SW": 180 + a, "NW": (360 - a) % 360}[t[0] + t[-1]]
    a = S.parse_angle(t)
    if not 0 <= a <= 360:
        raise ValueError("อะซิมุทต้องอยู่ระหว่าง 0° ถึง 360°")
    return a % 360


def directions(az: float, north: str, convergence: float, declination: float) -> dict:
    """{true, grid, magnetic} azimuths from one of them. ``convergence`` γ and ``declination`` are + to the east."""
    true = az + {"true": 0.0, "grid": convergence, "magnetic": declination}[north]
    return {"true": true % 360, "grid": (true - convergence) % 360, "magnetic": (true - declination) % 360}


# -- projections -----------------------------------------------------------------------------------

def _t(p, e):
    """Snyder 15-9: the isometric quantity of the Lambert and the Mercator."""
    return math.tan(math.pi / 4 - p / 2) / ((1 - e * math.sin(p)) / (1 + e * math.sin(p))) ** (e / 2)


def _m(p, e2):
    return math.cos(p) / math.sqrt(1 - e2 * math.sin(p) ** 2)


def _lat_of(t, e):
    p = math.pi / 2 - 2 * math.atan(t)
    for _ in range(12):
        p = math.pi / 2 - 2 * math.atan(t * ((1 - e * math.sin(p)) / (1 + e * math.sin(p))) ** (e / 2))
    return p


class Projection:
    """kind «TM», «MERC» or «LCC». ``lat0`` is the latitude of origin (for MERC the latitude of true scale), ``k0`` the
    scale on the central meridian / standard parallel; ``lat1``, ``lat2`` the parallels of LCC (equal: one parallel)."""

    def __init__(self, kind, ell, lon0, lat0=0.0, k0=1.0, x0=0.0, y0=0.0, lat1=0.0, lat2=0.0):
        if k0 <= 0:
            raise ValueError("ตัวคูณมาตราส่วนต้องมากกว่า 0")
        self.kind, self.ell, self.lon0, self.k0, self.x0, self.y0 = kind, ell, lon0, k0, x0, y0
        self.e = e = math.sqrt(ell.e2)
        r = math.radians
        if kind == "TM":
            self.n0 = S.tm_forward(lat0, lon0, lon0, ell, k0, 0.0, 0.0)[1]
        elif kind == "MERC":
            self.k0 = k0 * _m(r(lat0), ell.e2)
        elif kind == "LCC":
            if abs(lat1 + lat2) < 1e-9 or max(abs(lat1), abs(lat2)) >= 90:
                raise ValueError("เส้นขนานมาตรฐานไม่ถูกต้อง (ต้องไม่เป็น 0° และไม่สมมาตรกับเส้นศูนย์สูตร)")
            m1, t1 = _m(r(lat1), ell.e2), _t(r(lat1), e)
            self.n = math.sin(r(lat1)) if abs(lat1 - lat2) < 1e-9 else \
                math.log(m1 / _m(r(lat2), ell.e2)) / math.log(t1 / _t(r(lat2), e))
            self.F = ell.a * k0 * m1 / (self.n * t1 ** self.n)
            self.r0 = self.F * _t(r(lat0), e) ** self.n
        else:
            raise ValueError(kind)

    def forward(self, lat, lon):
        """(x, y, point scale, convergence °)."""
        if abs(lat) > 89.9:
            raise ValueError("ละติจูดใกล้ขั้วโลกเกินไป")
        dl = (lon - self.lon0 + 180) % 360 - 180
        p = math.radians(lat)
        if self.kind == "TM":
            if abs(dl) > 30:
                raise ValueError("จุดอยู่ห่างเมริเดียนกลางเกิน 30° ใช้เส้นโครงนี้ไม่ได้")
            x, y, k, g = S.tm_forward(lat, self.lon0 + dl, self.lon0, self.ell, self.k0, 0.0, 0.0)
            return self.x0 + x, self.y0 + y - self.n0, k, g
        if self.kind == "MERC":
            return (self.x0 + self.ell.a * self.k0 * math.radians(dl),
                    self.y0 - self.ell.a * self.k0 * math.log(_t(p, self.e)), self.k0 / _m(p, self.ell.e2), 0.0)
        r = self.F * _t(p, self.e) ** self.n
        th = self.n * math.radians(dl)
        return (self.x0 + r * math.sin(th), self.y0 + self.r0 - r * math.cos(th),
                r * self.n / (self.ell.a * _m(p, self.ell.e2)), math.degrees(th))

    def inverse(self, x, y):
        x, y = x - self.x0, y - self.y0
        if self.kind == "TM":
            return S.tm_inverse(x, y + self.n0, self.lon0, self.ell, self.k0, 0.0, 0.0)
        if self.kind == "MERC":
            s = self.ell.a * self.k0
            return math.degrees(_lat_of(math.exp(-y / s), self.e)), self.lon0 + math.degrees(x / s)
        q = math.copysign(1.0, self.n)
        r = q * math.hypot(x, self.r0 - y)
        th = math.atan2(q * x, q * (self.r0 - y))
        return (math.degrees(_lat_of((r / self.F) ** (1 / self.n), self.e)), self.lon0 + math.degrees(th / self.n))
