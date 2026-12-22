# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ถนนที่สร้างเสร็จแล้ว — the finished road as one more 3D set (owner, 7 Dec: «เพิ่มอีก 1 ชุดเป็นแนวถนนที่สร้างเสร็จแล้ว
มีชั้นทางครบทุกชั้นตามที่ออกแบบ มีป้าย มีเส้นจราจร คุณออกแบบตามหลักวิศวกรรมมาได้เลย»).

From the analysed road (:func:`core.wanic_road.analyse`) and the places :class:`core.wanic_road_furniture.Furniture`
gives the signs, posts and lines (กรมทางหลวงชนบท ทถ-3):

* every pavement layer of «6. สรุปการออกแบบ» (JRCP / sand cushion / subbase …) as its own solid, its true
  thickness under the finished surface, the colour of the layer table;
* the lines on the pavement (ทถ-3-110): white edge lines 0.10 m, the yellow centre line broken 3 m / 9 m on
  the straights and solid through the curves (no centre line at 5.00 m wide or less);
* the signs on their posts at their stations: the project sign น-1 at both ends, the curve warning signs
  (yellow diamonds) ahead of each curve, the kilometre posts;
* guard rail (W-beam on posts) on the outside of the sharp / high curves, and — from the first imported pins —
  wherever the fill is 3.00 m or more (ทล. / AASHTO Roadside Design Guide: a drop the vehicle cannot recover
  from), both sides; guide posts on the other curves;
* the start and the end marked, with the length.

Pure Python (no Qt): meshes as triangle lists in local coordinates (minus ``an.origin``).
"""
from __future__ import annotations

import math

from core import wanic_road as R
from core import wanic_road_furniture as RF
from core.road import alignment as A
from core.road import profile as P

LINE_W = 0.10                 # m, the width of a pavement line (ทถ-3-110)
LIFT = 0.015                 # m, a line above the surface (clear of the surface in the view)
BROKEN = (3.0, 9.0)           # m on / off, rural
FILL_RAIL = 3.00              # m of fill from which a guard rail stands (both sides)
RAIL_H = 0.70                 # m, the W-beam's centre over the shoulder
WHITE = (0.96, 0.96, 0.96)
YELLOW = (0.98, 0.80, 0.10)
STEEL = (0.72, 0.74, 0.76)
SIGN_BLUE = (0.08, 0.30, 0.65)
SIGN_YELLOW = (1.00, 0.82, 0.00)
KM_WHITE = (0.95, 0.95, 0.92)
START_GREEN = (0.10, 0.65, 0.25)
END_RED = (0.85, 0.15, 0.15)


def _marks(length: float, step: float) -> list:
    out, s = [], 0.0
    while s < length - 1e-6:
        out.append(s)
        s += step
    out.append(length)
    return out


def _z_at(design: list, o: float):
    """The design section's level at offset ``o`` (None off it)."""
    for (o0, z0), (o1, z1) in zip(design, design[1:]):
        if min(o0, o1) - 1e-9 <= o <= max(o0, o1) + 1e-9:
            if abs(o1 - o0) < 1e-9:
                return max(z0, z1)
            return z0 + (z1 - z0) * (o - o0) / (o1 - o0)
    return None


class _Sections:
    """The design section at any station (cached), as :func:`core.wanic_road.corridor_mesh` makes them."""

    def __init__(self, an):
        self.an = an
        self.cache = {}

    def at(self, s: float):
        k = round(s, 3)
        if k in self.cache:
            return self.cache[k]
        an = self.an
        st = A.point_at(an.axis, s)
        zd = P.grade_at(an.grade, s)
        out = None
        if zd is not None:
            ground = P.cross_section(an.tin, st, an.settings.half_width, an.settings.sample)
            if len(ground) >= 2:
                tpl = R.template_at(an.settings, an.se_plan, s)
                design = R._fixed(P.design_section(ground, zd, tpl), tpl)
                zg = _z_at(ground, 0.0)
                out = (st, design, tpl, zd, zg)
        self.cache[k] = out
        return out


def _box(cx, cy, z0, sx, sy, h, ang=0.0) -> list:
    """A box ``sx`` × ``sy`` (along / across ``ang`` radians) from ``z0`` up ``h``: 12 triangles."""
    c, s_ = math.cos(ang), math.sin(ang)
    pts = []
    for dx, dy in ((-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)):
        pts.append((cx + dx * c - dy * s_, cy + dx * s_ + dy * c))
    lo = [(x, y, z0) for x, y in pts]
    hi = [(x, y, z0 + h) for x, y in pts]
    tris = [(lo[0], lo[2], lo[1]), (lo[0], lo[3], lo[2]), (hi[0], hi[1], hi[2]), (hi[0], hi[2], hi[3])]
    for i in range(4):
        j = (i + 1) % 4
        tris += [(lo[i], lo[j], hi[j]), (lo[i], hi[j], hi[i])]
    return tris


def _loft(rings: list, closed: bool = True) -> list:
    """Triangles joining consecutive rings of equal length (closed outlines: their ends capped)."""
    tris = []
    for r0, r1 in zip(rings, rings[1:]):
        if r0 is None or r1 is None or len(r0) != len(r1):
            continue
        n = len(r0)
        for k in range(n if closed else n - 1):
            a, b, c, d = r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]
            tris += [(a, b, c), (a, c, d)]
    good = [r for r in rings if r]
    if closed and good:
        for ring, flip in ((good[0], True), (good[-1], False)):
            for k in range(1, len(ring) - 1):
                t = (ring[0], ring[k], ring[k + 1])
                tris.append((t[0], t[2], t[1]) if flip else t)
    return [t for t in tris if R._area3(*t) > 1e-10]


class FinishedRoad:
    """The finished road's parts: ``parts`` [(layer name, Thai name, triangles, colour)], ``labels``
    [((x, y, z), text)], and what they count (``signs``, ``rails``, ``lines``) for the bill and the report."""

    def __init__(self, an, info=None, step: float = 5.0, title: str = "", trim0: float = 0.0,
                 start_text: str = ""):
        """``title`` names a branch («สายแยก 1»); ``trim0`` starts it that far along its axis (a branch
        leaves the main line at its centre pin: its own pavement starts past the main line's edge);
        ``start_text`` replaces «จุดเริ่มต้น» (a branch starts at a junction, not at a start)."""
        self.an = an
        self.title = title
        self.start_text = start_text
        self.step = step
        self.fu = RF.Furniture(an, info)
        self.sec = _Sections(an)
        ox, oy, oz = an.origin
        self.o = (ox, oy, oz)
        self.s0 = float(an.grade[0][0]) if an.grade else 0.0
        self.s1 = self.s0 + float(an.designed_length or 0.0)
        self.s0 = min(self.s0 + max(0.0, trim0), self.s1)
        self.parts = []
        self.shoulder_slope = None    # (thickness, H:V) of the shoulder wedge beside a concrete slab
        self.labels = []
        self.signs = []           # (s, side, kind, label)
        self.rails = []           # (s0, s1, side, why)
        self.guides = []          # (s, side)
        self.lines = {"edge": 0.0, "centre_broken": 0.0, "centre_solid": 0.0}
        if self.s1 - self.s0 > 1.0:
            self._layers()
            self._lines()
            self._signs()
            self._rails()
            self._guides()
            self._ends()
        merged = {}
        for grp, nm, tris, col in self.parts:                 # one group per kind (the dashes are one line)
            merged.setdefault((grp, nm, col), []).extend(tris)
        self.parts = [(g, n, t, c) for (g, n, c), t in merged.items()]

    # -- helpers ---------------------------------------------------------------------------------
    def _p(self, st, off, z):
        x, y = st.offset_point(off)
        return (x - self.o[0], y - self.o[1], z - self.o[2])

    def _stations(self, a=None, b=None, step=None):
        a = self.s0 if a is None else max(self.s0, a)
        b = self.s1 if b is None else min(self.s1, b)
        return [a + m for m in _marks(b - a, step or self.step)] if b > a else []

    def _top(self, s, off):
        got = self.sec.at(s)
        if got is None:
            return None
        st, design, _tpl, _zd, _zg = got
        z = _z_at(design, off)
        return None if z is None else (st, z)

    # -- the pavement layers -------------------------------------------------------------------------
    def _layers(self):
        layers = self.an.settings.pavement_layers()
        rings = {n: [] for n, _t, _c in layers}
        colours = {n: tuple(c) for n, _t, c in layers}
        # a concrete slab is cast square against its forms: beside it the shoulder (หินคลุก) is filled to
        # the slab's top and sloped down at the side slope (owner, 7 Dec «ไหล่ทางให้มีสโลบ ตามมาตรฐาน»)
        slab = layers[0] if layers and R.rigid_layer(layers[0][0]) else None
        hv = float(getattr(self.an.settings.template(), "fill_hv", 1.5) or 1.5)
        wedge = {-1: [], 1: []}
        for s in self._stations():
            got = self.sec.at(s)
            if got is None:
                for n in rings:
                    rings[n].append(None)
                for k in wedge:
                    wedge[k].append(None)
                continue
            st, design, tpl, _zd, _zg = got
            for name, outline, _c in R.layer_polygons(design, tpl, layers, hv):
                rings[name].append([self._p(st, o, z) for o, z in outline])
                if slab is not None and name == slab[0]:
                    n2 = len(outline) // 2
                    t = slab[1]
                    for side, (o, z) in ((-1, outline[0]), (1, outline[n2 - 1])):
                        tri = [(o, z), (o, z - t), (o + side * t * hv, z - t)]
                        wedge[side].append([self._p(st, a, b) for a, b in (tri if side > 0 else tri[::-1])])
        for name, _t, _c in layers:
            tris = _loft(rings[name])
            if tris:
                self.parts.append(("ชั้นทาง", f"ชั้นทาง: {name}", tris, colours[name]))
        if slab is not None:
            tris = _loft(wedge[-1]) + _loft(wedge[1])
            if tris:
                self.shoulder_slope = (slab[1], hv)
                self.parts.append(("ชั้นทาง", f"ไหล่ทางหินคลุก ลาดข้าง 1:{hv:g} (ข้างแผ่นคอนกรีต)", tris,
                                   (0.62, 0.60, 0.55)))

    # -- the lines on the pavement (ทถ-3-110) --------------------------------------------------------
    def _strip(self, a, b, off, colour, label, key):
        tris = []
        prev = None
        for s in self._stations(a, b, 2.0):
            l_ = self._top(s, off - LINE_W / 2)
            r_ = self._top(s, off + LINE_W / 2)
            if l_ is None or r_ is None:
                prev = None
                continue
            cur = (self._p(l_[0], off - LINE_W / 2, l_[1] + LIFT), self._p(r_[0], off + LINE_W / 2, r_[1] + LIFT))
            if prev is not None:
                tris += [(prev[0], prev[1], cur[1]), (prev[0], cur[1], cur[0])]
            prev = cur
        if tris:
            self.lines[key] += max(0.0, min(b, self.s1) - max(a, self.s0))
            self.parts.append(("เส้นจราจร", label, tris, colour))

    def _lines(self):
        w = float(self.an.settings.width)
        edge = w / 2 - 0.15
        for side in (-1, 1):
            self._strip(self.s0, self.s1, side * edge, WHITE, "เส้นขอบทาง (สีขาว ทึบ 10 ซม.)", "edge")
        if w <= 5.0:                                    # ทถ-3-110: no centre line at 5.00 m or less
            return
        solid = sorted(self.fu.solid)
        on, off = BROKEN
        s = self.s0
        while s < self.s1 - 1e-6:
            hit = next(((a, b) for a, b in solid if a - 1e-6 <= s < b), None)
            if hit:
                self._strip(s, hit[1], 0.0, YELLOW, "เส้นแบ่งทิศทางจราจร (สีเหลือง ทึบ — ห้ามแซงในโค้ง)",
                            "centre_solid")
                s = hit[1]
                continue
            nxt = min([a for a, _b in solid if a > s] + [self.s1])
            e = min(s + on, nxt)
            self._strip(s, e, 0.0, YELLOW, "เส้นแบ่งทิศทางจราจร (สีเหลือง ประ 3 ม. เว้น 9 ม.)", "centre_broken")
            s = min(s + on + off, nxt) if e < nxt else nxt

    # -- the signs, kilometre posts ------------------------------------------------------------------
    def _signs(self):
        half = float(self.an.settings.finished_width) / 2
        taken = []
        for s, side, kind, label in self.fu.items:
            s = min(max(s, self.s0), self.s1)
            while any(abs(s - t) < 6.0 and sd == side for t, sd in taken):      # two signs never on one spot
                s = s + 10.0 if s + 10.0 <= self.s1 else s - 10.0
            taken.append((s, side))
            got = self._top(s, side * half)
            if got is None:
                continue
            st, z = got
            off = side * (half + 0.60)
            x, y, z0 = self._p(st, off, z)
            ang = math.radians(st.angle)
            if kind == "km":
                self.parts.append(("ป้ายจราจร", "หลักกิโลเมตร (คสล. ทาสีขาว)", _box(x, y, z0, 0.20, 0.30, 1.00, ang),
                                   KM_WHITE))
            else:
                post_h = 2.10 if kind == "warn" else 2.50
                self.parts.append(("ป้ายจราจร", "เสาป้ายเหล็กอาบสังกะสี Ø 2½\"", _box(x, y, z0, 0.075, 0.075,
                                                                                     post_h + 0.6, ang), STEEL))
                if kind == "warn":                          # the yellow diamond, its face to the traffic
                    tris = self._diamond(x, y, z0 + post_h + 0.30, 0.60, ang)
                    self.parts.append(("ป้ายจราจร", "ป้ายเตือน (สีเหลือง ขอบดำ 60×60 ซม.)", tris, SIGN_YELLOW))
                else:
                    self.parts.append(("ป้ายจราจร", "ป้ายโครงการ น-1 (1.20×2.40 ม.)",
                                       _box(x, y, z0 + post_h, 0.05, 2.40, 1.20, ang), SIGN_BLUE))
            self.signs.append((s, side, kind, label))
            self.labels.append(((x, y, z0 + 3.4), label))

    def _diamond(self, x, y, zc, size, ang):
        """The warning sign: a square on its corner, 5 cm thick, across the road."""
        d = size / math.sqrt(2) * 1.0
        nx, ny = -math.sin(ang), math.cos(ang)
        tx, ty = math.cos(ang), math.sin(ang)
        tris = []
        for t0 in (-0.025, 0.025):
            ring = [(x + nx * u + tx * t0, y + ny * u + ty * t0, zc + v) for u, v in ((0, d), (d, 0), (0, -d), (-d, 0))]
            tris += [(ring[0], ring[1], ring[2]), (ring[0], ring[2], ring[3])]
        return tris

    # -- guard rail ----------------------------------------------------------------------------------
    def _rails(self):
        runs = [(a, b, side, "โค้งรัศมีแคบ/คันทางสูง (ทถ-3-201 หมายเหตุ 5)") for a, b, side, _S, _n in self.fu.rail]
        # from the first imported pins (owner): the fill 3.00 m or more — both sides
        high, start = [], None
        secs = sorted(self.fu.secs, key=lambda x: x.s)
        for x in secs:
            h = (x.z_design or 0.0) - (x.z_ground or 0.0)
            if h >= FILL_RAIL and start is None:
                start = x.s
            elif h < FILL_RAIL and start is not None:
                high.append((start, x.s))
                start = None
        if start is not None:
            high.append((start, secs[-1].s))
        for a, b in high:
            a, b = max(self.s0, a - 8.0), min(self.s1, b + 8.0)   # 8 m beyond each end (the flare)
            for side in (-1, 1):
                runs.append((a, b, side, f"ดินถมสูง ≥ {FILL_RAIL:.2f} ม. (ต่างระดับ ลาดชัน)"))
        half = float(self.an.settings.finished_width) / 2 - 0.30
        for a, b, side, why in runs:
            beam, posts = [], []
            for s in self._stations(a, b, 2.0):
                got = self._top(s, side * half)
                if got is None:
                    continue
                st, z = got
                beam.append([self._p(st, side * half, z + RAIL_H - 0.16), self._p(st, side * half, z + RAIL_H + 0.16),
                             self._p(st, side * (half + 0.08), z + RAIL_H + 0.16),
                             self._p(st, side * (half + 0.08), z + RAIL_H - 0.16)])
                if abs(((s - a) / 4.0) - round((s - a) / 4.0)) < 1e-6:          # posts @ 4.00 m (ทถ-3-201)
                    x, y, z0 = self._p(st, side * (half + 0.20), z)
                    posts += _box(x, y, z0 - 0.10, 0.15, 0.15, RAIL_H + 0.25, math.radians(st.angle))
            tris = _loft(beam)
            if tris:
                self.parts.append(("ราวกันอันตราย", "ราวกันอันตราย W-Beam (การ์ดเรล)", tris, STEEL))
                self.parts.append(("ราวกันอันตราย", "เสาการ์ดเรล 15×15 ซม. @ 4.00 ม.", posts, STEEL))
                self.rails.append((a, b, side, why))

    def _guides(self):
        half = float(self.an.settings.finished_width) / 2 + 0.50
        for num, _n, sp, _ss, _r in self.fu.guide:
            c = next((c for c in self.fu.curves if c.number == num), None)
            if c is None:
                continue
            side = -1 if c.delta > 0 else 1                   # the outside of the curve
            s = c.s_pc
            while s <= c.s_pt + 1e-6:
                got = self._top(s, side * half)
                if got is not None:
                    st, z = got
                    x, y, z0 = self._p(st, side * half, z)
                    self.parts.append(("ป้ายจราจร", "หลักนำทาง (คสล. 15×15 ซม. แถบสะท้อนแสง)",
                                       _box(x, y, z0, 0.15, 0.15, 1.00, math.radians(st.angle)), KM_WHITE))
                    self.guides.append((s, side))
                s += sp

    # -- the start and the end -----------------------------------------------------------------------
    def _ends(self):
        L = self.s1 - self.s0
        t = f"{self.title} " if self.title else ""
        for s, text, colour in ((self.s0, self.start_text or f"{t}จุดเริ่มต้น {A.format_station(self.s0, 3)}",
                                 START_GREEN),
                                (self.s1, f"{t}จุดสิ้นสุด {A.format_station(self.s1, 3)} · ระยะทาง {L:,.2f} ม.",
                                 END_RED)):
            got = self._top(s, 0.0)
            if got is None:
                continue
            st, z = got
            x, y, z0 = self._p(st, 0.0, z)
            self.parts.append(("จุดเริ่มต้น-สิ้นสุด", text, _box(x, y, z0, 0.6, 0.6, 2.5), colour))
            self.labels.append(((x, y, z0 + 3.0), text))

    # -- what it holds ------------------------------------------------------------------------------
    def quantities(self) -> list:
        """[(หมวด, รายการ, ปริมาณ, หน่วย, หมายเหตุ)] — the take-off of the finished road (กรมบัญชีกลาง:
        งานทาง — ชั้นทางคิดปริมาตรบดอัดแน่น ตามความหนาออกแบบ × กว้าง × ยาว; เส้นจราจรคิดพื้นที่ทาสี; ป้ายคิดเป็นชุด;
        ราวกันอันตรายคิดเป็นเมตร)."""
        an = self.an
        L = self.s1 - self.s0
        out = []
        w = float(an.settings.finished_width)
        hv = float(getattr(an.settings.template(), "fill_hv", 1.5) or 1.5)
        depth = 0.0
        for i, (name, t, _c) in enumerate(an.settings.pavement_layers()):
            # the sloped edge (R.layer_polygons, «ไหล่ทางให้มีสโลบ»): the mean width at the layer's mid-depth
            ww = w if R.rigid_layer(name) else w + 2.0 * hv * (depth + t / 2.0)
            depth += t
            if i == 0 and R.pavement_kind(an.settings.pavement) == "concrete":
                out.append(("งานผิวทาง", f"{name} หนา {t:.2f} ม.", round(w * L, 2), "ตร.ม.",
                            f"กว้าง {w:.2f} ม. × ยาว {L:,.2f} ม. (คิดเป็นพื้นที่ตามความหนาที่ออกแบบ)"))
                out.append(("งานผิวทาง", f"{name} — ปริมาตรคอนกรีต", round(w * L * t, 3), "ลบ.ม.",
                            f"{w:.2f} × {t:.2f} × {L:,.2f}"))
            else:
                out.append(("งานชั้นทาง", f"{name} หนา {t:.2f} ม.", round(ww * L * t, 3), "ลบ.ม.",
                            f"กว้างเฉลี่ย {ww:.2f} ม. × หนา {t:.2f} ม. × ยาว {L:,.2f} ม. (บดอัดแน่น)"))
        if self.shoulder_slope:
            t, hv = self.shoulder_slope
            out.append(("งานชั้นทาง", f"ไหล่ทางหินคลุก ลาดข้าง 1:{hv:g} ข้างแผ่นคอนกรีต (2 ข้าง)",
                        round(2 * 0.5 * t * t * hv * L, 3), "ลบ.ม.",
                        f"2 × ½ × {t:.2f} × {t * hv:.2f} × {L:,.2f} (บดอัดแน่น)"))
        a = (self.lines["edge"] + self.lines["centre_solid"] + self.lines["centre_broken"]) * LINE_W
        out.append(("งานเครื่องหมายจราจร", "เส้นจราจร สีเทอร์โมพลาสติกสะท้อนแสง กว้าง 10 ซม.", round(a, 2), "ตร.ม.",
                    f"เส้นขอบทาง {self.lines['edge']:,.1f} ม. · เส้นแบ่งทิศทางทึบ {self.lines['centre_solid']:,.1f} ม. · "
                    f"ประ {self.lines['centre_broken']:,.1f} ม."))
        by = {}
        for _s, _sd, kind, label in self.signs:
            key = {"km": "หลักกิโลเมตร คสล.", "warn": "ป้ายเตือนทางโค้ง 60×60 ซม. พร้อมเสา",
                   "น-1": "ป้ายโครงการ น-1 1.20×2.40 ม. พร้อมเสา"}.get(kind, label)
            by[key] = by.get(key, 0) + 1
        for k, n in by.items():
            out.append(("งานป้ายจราจร", k, n, "ชุด" if "หลัก" not in k else "ต้น", "ตามตำแหน่งในแผนผังป้าย"))
        if self.guides:
            out.append(("งานอุปกรณ์อำนวยความปลอดภัย", "หลักนำทาง คสล. 15×15 ซม.", len(self.guides), "ต้น",
                        "ด้านนอกโค้ง ตามระยะ ทถ-3-112"))
        rl = sum(b - a for a, b, _sd, _w in self.rails)
        if rl:
            out.append(("งานอุปกรณ์อำนวยความปลอดภัย", "ราวกันอันตราย W-Beam พร้อมเสา @ 4.00 ม.", round(rl, 2), "ม.",
                        "; ".join(f"{A.format_station(a, 0)}–{A.format_station(b, 0)} {'ขวา' if sd > 0 else 'ซ้าย'} ({w_})"
                                  for a, b, sd, w_ in self.rails)))
        return out

    def report_html(self, project: str = "") -> str:
        """รายงานถนนที่สร้างเสร็จ — a second report, apart from the design report: what is built, where, how much."""
        an = self.an
        L = self.s1 - self.s0
        rows = "".join(f"<tr><td>{i}</td><td>{R._esc(c)}</td><td>{R._esc(d)}</td><td style='text-align:right'>"
                       f"{q:,.2f}</td><td>{u}</td><td>{R._esc(n)}</td></tr>"
                       for i, (c, d, q, u, n) in enumerate(self.quantities(), 1))
        lay = "".join(f"<tr><td>{R._esc(n)}</td><td style='text-align:right'>{t:.3f}</td></tr>"
                      for n, t, _c in an.settings.pavement_layers())
        sg = "".join(f"<tr><td>{A.format_station(s, 3)}</td><td>{'ขวา' if sd > 0 else 'ซ้าย'}</td>"
                     f"<td>{R._esc(lb)}</td></tr>" for s, sd, _k, lb in sorted(self.signs))
        rl = "".join(f"<tr><td>{A.format_station(a, 3)}</td><td>{A.format_station(b, 3)}</td><td>{b - a:,.2f}</td>"
                     f"<td>{'ขวา' if sd > 0 else 'ซ้าย'}</td><td>{R._esc(w)}</td></tr>" for a, b, sd, w in self.rails)
        css = ("body{font-family:'TH Sarabun New','Sarabun',sans-serif;font-size:15pt;margin:18mm}"
               "table{border-collapse:collapse;width:100%;margin:6px 0 14px}td,th{border:1px solid #888;padding:3px 6px}"
               "th{background:#e8eef7}h1{font-size:20pt}h2{font-size:17pt;margin-top:16px}")
        return (f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>"
                f"<h1>รายงานถนนที่สร้างเสร็จ (ชุดที่ 2){' — ' + R._esc(self.title) if self.title else ''} — {R._esc(project)}</h1>"
                f"<p>จุดเริ่มต้น {A.format_station(self.s0, 3)} · จุดสิ้นสุด {A.format_station(self.s1, 3)} · "
                f"ระยะทาง <b>{L:,.2f} ม.</b> · ผิวจราจรกว้าง {an.settings.width:.2f} ม. ไหล่ทางข้างละ "
                f"{an.settings.shoulder:.2f} ม. · ขอบไหล่ทางและข้างชั้นทางลาด 1:"
                f"{float(getattr(an.settings.template(), 'fill_hv', 1.5) or 1.5):g} (ตั้ง:ราบ) ต่อเนื่องกับลาดคันทาง"
                + (" (แผ่นคอนกรีตขอบตั้งตามแบบหล่อ ข้างแผ่นถมไหล่ทางหินคลุกลาด)" if self.shoulder_slope else "")
                + "</p>"
                "<h2>1. โครงสร้างชั้นทางที่ก่อสร้าง (ตามผลการออกแบบ)</h2>"
                f"<table><tr><th>ชั้นทาง (บนลงล่าง)</th><th>หนา (ม.)</th></tr>{lay}</table>"
                "<h2>2. ปริมาณงาน (ถอดแบบตามหลักเกณฑ์กรมบัญชีกลาง)</h2>"
                "<table><tr><th>ลำดับ</th><th>หมวด</th><th>รายการ</th><th>ปริมาณ</th><th>หน่วย</th><th>หมายเหตุ</th>"
                f"</tr>{rows}</table>"
                "<h2>3. ป้ายจราจรและหลักกิโลเมตร (ทถ-3)</h2>"
                f"<table><tr><th>สถานี</th><th>ด้าน</th><th>ป้าย</th></tr>{sg}</table>"
                "<h2>4. ราวกันอันตราย</h2>"
                + (f"<table><tr><th>จาก</th><th>ถึง</th><th>ยาว (ม.)</th><th>ด้าน</th><th>เหตุผล</th></tr>{rl}</table>"
                   if rl else "<p>ไม่มีช่วงที่ต้องติดตั้ง (คันทางสูงไม่ถึง 3.00 ม. และไม่มีโค้งรัศมีแคบ)</p>")
                + "<h2>5. เส้นจราจร (ทถ-3-110)</h2>"
                f"<p>เส้นขอบทางสีขาวทึบ 2 ข้าง · เส้นแบ่งทิศทางสีเหลืองประ 3 ม. เว้น 9 ม. ทึบตลอดโค้ง (ห้ามแซง) · "
                f"กว้าง 10 ซม.</p></body></html>")

    def kml(self, zone: int = 47, datum: str = "WGS84", name: str = "ถนนที่สร้างเสร็จ") -> str:
        """Google Earth (desktop and web): the finished road as 3D polygons at their true height (the pavement,
        the lines, the guard rail), the signs, and the start / end with the length — easy to read."""
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
                f"<name>{R._esc(name)}</name>" + self.kml_folder(zone, datum) + "</Document></kml>")

    def kml_folder(self, zone: int = 47, datum: str = "WGS84") -> str:
        """The finished road as one KML Folder (its styles inside), to add to the design's KML."""
        ox, oy, oz = self.o

        def ll(p):
            lat, lon = R.utm_to_wgs84(p[0] + ox, p[1] + oy, zone, datum)
            return f"{lon:.8f},{lat:.8f},{p[2] + oz:.3f}"
        L = self.s1 - self.s0
        out = [f"<Folder><name>ถนนที่สร้างเสร็จ 3 มิติ{' — ' + self.title if self.title else ''} — ระยะทาง {L:,.2f} ม.</name><open>1</open>",
               f"<description>ระยะทาง {L:,.2f} ม. · จาก {A.format_station(self.s0, 3)} ถึง "
               f"{A.format_station(self.s1, 3)}</description>",
               '<Style id="pave"><LineStyle><width>0</width></LineStyle><PolyStyle><color>ffc8c8c8</color></PolyStyle></Style>',
               '<Style id="line"><LineStyle><width>0</width></LineStyle><PolyStyle><color>ffffffff</color></PolyStyle></Style>',
               '<Style id="ctr"><LineStyle><width>0</width></LineStyle><PolyStyle><color>ff1ac8fa</color></PolyStyle></Style>',
               '<Style id="rail"><LineStyle><width>0</width></LineStyle><PolyStyle><color>ffbdb8b8</color></PolyStyle></Style>',
               '<Style id="start"><IconStyle><color>ff40a61a</color><scale>1.4</scale><Icon><href>'
               'http://maps.google.com/mapfiles/kml/paddle/go.png</href></Icon></IconStyle>'
               '<LabelStyle><scale>1.2</scale></LabelStyle></Style>',
               '<Style id="end"><IconStyle><color>ff2626d9</color><scale>1.4</scale><Icon><href>'
               'http://maps.google.com/mapfiles/kml/paddle/stop.png</href></Icon></IconStyle>'
               '<LabelStyle><scale>1.2</scale></LabelStyle></Style>',
               '<Style id="sign"><IconStyle><scale>0.8</scale><Icon><href>'
               'http://maps.google.com/mapfiles/kml/shapes/caution.png</href></Icon></IconStyle></Style>']

        def polys(tris, style, title, top_only=False):
            body = []
            for t in tris:
                if top_only:
                    n = ((t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]))
                    if abs(n) < 1e-6:
                        continue
                body.append("<Polygon><altitudeMode>absolute</altitudeMode><outerBoundaryIs><LinearRing>"
                            "<coordinates>" + " ".join(ll(p) for p in (t[0], t[1], t[2], t[0]))
                            + "</coordinates></LinearRing></outerBoundaryIs></Polygon>")
            return (f"<Placemark><name>{R._esc(title)}</name><styleUrl>#{style}</styleUrl><MultiGeometry>"
                    + "".join(body) + "</MultiGeometry></Placemark>") if body else ""
        out.append("<Folder><name>ถนน 3 มิติ</name>")
        top = next((p for p in self.parts if p[0] == "ชั้นทาง"), None)
        if top:
            out.append(polys(top[2], "pave", top[1], top_only=True))
        for grp, nm, tris, _c in self.parts:
            if grp == "เส้นจราจร":
                out.append(polys(tris, "ctr" if "เหลือง" in nm else "line", nm))
            elif grp == "ราวกันอันตราย" and nm.startswith("ราว"):
                out.append(polys(tris, "rail", nm))
        out.append("</Folder><Folder><name>จุดเริ่มต้น-สิ้นสุด และป้าย</name>")
        for (x, y, z), text in self.labels:
            st = "start" if text.startswith("จุดเริ่ม") else "end" if text.startswith("จุดสิ้นสุด") else "sign"
            out.append(f"<Placemark><name>{R._esc(text)}</name><styleUrl>#{st}</styleUrl><Point>"
                       f"<altitudeMode>absolute</altitudeMode><coordinates>{ll((x, y, z))}</coordinates></Point>"
                       "</Placemark>")
        out.append("</Folder></Folder>")
        return "\n".join(out)
