# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""งานสำรวจ 1 (ปวช. รหัส 2106-2106, owner 30 Dec — เอกสารประกอบการเรียนรู้ วิทยาลัยเทคนิคเชียงใหม่): the field
sums of chain-and-tape, compass and theodolite work, each as the book works it, so the program's answer can be read
against the book's —

* map scale: RF = ระยะบนแผนที่ / ระยะบนภูมิประเทศ (หน่วยเดียวกัน), one scale to another;
* a tape off its standard length: ระยะถูก = ระยะผิด × เทปผิด / เทปถูก; and for temperature
  Ct = α (T − T₀) L with the tape's own α from its maker's sheet (the book gives no figure, so the program gives none);
* taping precision from two runs: 1 : (ระยะประมาณ / ผลต่าง), against 1:3,000–1:5,000 (ordinary) or
  1:10,000–1:30,000 (precise);
* azimuth ↔ bearing (N θ E …), back azimuth (± 180°), the angle at a peg = ภาคของทิศหน้า (+360°) − ภาคของทิศหลัง,
  the next azimuth = ภาคของทิศมา + มุม ± 180°;
* a line carried past an obstacle by two deflections (Sine's law), and a detail point from chainage and offset
  (วิธีระยะฉาก)."""
from __future__ import annotations

import math

SOURCE = "เอกสารประกอบการเรียนรู้ วิชางานสำรวจ 1 รหัส 2106-2106 (หลักสูตร ปวช. 2546 สอศ.) วิทยาลัยเทคนิคเชียงใหม่"
PAGES = {"scale": "หน้า 22–25", "tape": "หน้า 55 ข้อ 2.7.5", "precision": "หน้า 56 ข้อ 2.7.6", "bearing": "หน้า 96–99 ข้อ 4.3.4–4.3.7",
         "angle": "หน้า 100–101 ข้อ 4.3.8", "next": "หน้า 101–103 ข้อ 4.3.9", "obstacle": "หน้า 167–168 รูปที่ 6.5",
         "offset": "หน้า 69–72 ข้อ 3.3 (วิธีระยะฉาก)"}
TAPING = {"ธรรมดา": (3000, 5000), "ละเอียด (Precise)": (10000, 30000)}


def rf(map_cm: float, ground_m: float) -> float:
    """The scale's denominator: 1 : ground/map in the same unit (7 cm for 140 m → 2,000)."""
    return ground_m * 100.0 / map_cm


def ground_m(map_cm: float, scale: float) -> float:
    return map_cm * scale / 100.0


def map_cm(ground: float, scale: float) -> float:
    return ground * 100.0 / scale


def rescale_cm(cm: float, scale_from: float, scale_to: float) -> float:
    """A length read off one map, drawn on another (28.5 cm at 1:4,000 → 5.7 cm at 1:20,000)."""
    return cm * scale_from / scale_to


def tape_true(measured: float, tape_actual: float, tape_nominal: float) -> float:
    """ระยะถูก = ระยะผิด × เทปผิด / เทปถูก (a 50 m tape that is 49.950 m: 278.520 → 278.241)."""
    return measured * tape_actual / tape_nominal


def tape_temperature(length: float, t: float, t0: float, alpha: float) -> float:
    """The correction for temperature, Ct = α (T − T₀) L (add it to the measured length)."""
    return alpha * (t - t0) * length


def precision(d1: float, d2: float) -> dict:
    """Two runs of one line: the difference, the mean and 1 : N with N = ระยะประมาณ ÷ ผลต่าง (the book takes the
    length to the whole metre: 273.805 and 273.682 → 1 : 2,219)."""
    diff = abs(d1 - d2)
    approx = math.floor(min(d1, d2))
    n = math.floor(approx / diff) if diff else float("inf")
    grade = next((k for k, (lo, _hi) in sorted(TAPING.items(), key=lambda kv: -kv[1][0]) if n >= lo), None)
    return {"diff": diff, "mean": (d1 + d2) / 2.0, "approx": approx, "ratio": n, "grade": grade}


def bearing(az: float) -> str:
    """N θ E / S θ E / S θ W / N θ W, θ ≤ 90°, from an azimuth (60° → N60°E, 135° → S45°E, 210° → S30°W)."""
    az %= 360.0
    if az <= 90:
        return f"N{_dms(az)}E"
    if az <= 180:
        return f"S{_dms(180 - az)}E"
    if az <= 270:
        return f"S{_dms(az - 180)}W"
    return f"N{_dms(360 - az)}W"


def azimuth(ns: str, theta: float, ew: str) -> float:
    """The azimuth of a bearing (S30°W → 210°)."""
    ns, ew = ns.upper(), ew.upper()
    if ns == "N":
        return theta % 360 if ew == "E" else (360 - theta) % 360
    return 180 - theta if ew == "E" else 180 + theta


def back_azimuth(az: float) -> float:
    return (az + 180.0) % 360.0


def angle_at(fore: float, back: float) -> float:
    """มุม = ภาคของทิศหน้า (+360°) − ภาคของทิศหลัง (140 − 55 = 85°; (60 + 360) − 320 = 100°)."""
    return (fore - back) % 360.0


def next_azimuth(prev: float, angle: float) -> float:
    """ภาคของทิศต่อไป = ภาคของทิศมา + มุม ± 180° (150 + 115 − 180 = 85; 85 + 140 − 180 = 45; 45 + 110 + 180 = 335)."""
    s = prev + angle
    return (s - 180.0) % 360.0 if s >= 180.0 else (s + 180.0) % 360.0


def obstacle(alpha: float, bc: float, cd: float | None = None) -> dict:
    """A line carried past an obstacle by deflecting α at B and 2α at C (book fig. 6.5): angle BCD = 180° − 2α,
    the angles at B and D = α; BD by Sine's law (α 50°, BC = CD = 35.50 → BD = 45.638 m)."""
    cd = bc if cd is None else cd
    c = 180.0 - 2.0 * alpha
    bd = cd / math.sin(math.radians(alpha)) * math.sin(math.radians(c))
    return {"angle_C": c, "angle_B": alpha, "angle_D": alpha, "BD": bd}


def offset_point(a, b, chainage: float, offset: float):
    """The E N of a detail fixed by chainage along base line A→B and a right-angle offset (+ to the right)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    return (a[0] + ux * chainage + uy * offset, a[1] + uy * chainage - ux * offset)


def _dms(v: float) -> str:
    d = int(v)
    m = int(round((v - d) * 60, 6))
    s = round(((v - d) * 60 - m) * 60)
    if s >= 60:
        s, m = 0, m + 1
    if m >= 60:
        m, d = 0, d + 1
    return f"{d}°" + (f"{m:02d}′" if m or s else "") + (f"{s:02d}″" if s else "")


def points_dxf(points, interval: float = 0.25, major_every: int = 4) -> tuple:
    """The total-station points on the datum as a DXF (owner 30 Dec, Contour.pdf step 3 «แปลงค่าไฟล์ CSV เป็น DWG»
    — done here without another program): each point a POINT at its level, its name and level beside it, and the
    contours of the ground surface through the points (a TIN; triangles with a side longer than three times the
    median side are left out, so no contour runs across ground nobody surveyed). ``points`` [(name, N, E, Z)].
    → (DXF text, {"points", "triangles", "contours", "levels"})."""
    import io
    import statistics
    import ezdxf
    from core import wanic_road as R
    from core import wanic_road_sheets as RS
    shots = [R.Shot(str(n), float(E), float(N), float(Z)) for n, N, E, Z in points]
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    for nm, col in (("POINTS", 7), ("PT_NAME", 3), ("PT_LEVEL", 2), ("CONTOUR", 8), ("CONTOUR_MAJOR", 1),
                    ("CONTOUR_LABEL", 1)):
        doc.layers.add(nm, color=col)
    msp = doc.modelspace()
    for s in shots:
        msp.add_point((s.e, s.n, s.z), dxfattribs={"layer": "POINTS"})
        msp.add_text(s.name, height=0.25, dxfattribs={"layer": "PT_NAME"}).set_placement((s.e + 0.15, s.n + 0.1))
        msp.add_text(f"{s.z:.3f}", height=0.25, dxfattribs={"layer": "PT_LEVEL"}).set_placement((s.e + 0.15, s.n - 0.35))
    info = {"points": len(shots), "triangles": 0, "contours": 0, "levels": []}
    if len(shots) >= 3:
        tin = R.build_tin(shots)
        pts = tin.points
        sides = [math.dist(pts[t[i]][:2], pts[t[(i + 1) % 3]][:2]) for t in tin.triangles for i in range(3)]
        lim = 3.0 * statistics.median(sides) if sides else 0.0
        good = {tuple(t) for t in tin.triangles
                if max(math.dist(pts[t[i]][:2], pts[t[(i + 1) % 3]][:2]) for i in range(3)) <= lim}
        tin.triangles = [t for t in tin.triangles if tuple(t) in good]
        segs = RS.contours(tin, lambda _c: True, interval)
        levels = sorted({round(l_, 6) for l_, _s in segs})
        for lvl, (a, b) in segs:
            major = abs(round(lvl / (interval * major_every)) * interval * major_every - lvl) < 1e-6
            msp.add_line((a[0], a[1], lvl), (b[0], b[1], lvl),
                         dxfattribs={"layer": "CONTOUR_MAJOR" if major else "CONTOUR"})
        def _major(l_):
            return abs(round(l_ / (interval * major_every)) * interval * major_every - l_) < 1e-6
        # owner 1 Jan «มีเส้นเดียว ถูกหรือไม่» (3 points, 101.073–101.593): both lines were there, the short 101.50 by the
        # high point unseen and neither labelled (no major level in the range) — then every level takes its label
        label_all = not any(_major(l_) for l_ in levels)
        for lvl in levels:                                  # one label per major level, on its first segment
            if label_all or _major(lvl):
                a, b = next(sg for l_, sg in segs if abs(l_ - lvl) < 1e-6)
                msp.add_text(f"{lvl:.2f}", height=0.3, dxfattribs={"layer": "CONTOUR_LABEL"}).set_placement(
                    ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        info.update(triangles=len(tin.triangles), contours=len(segs), levels=levels)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue(), info
