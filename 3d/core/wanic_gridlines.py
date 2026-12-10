# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — เส้นกริดในโมเดล (owner, 9 Dec «ต้องการให้มีเส้นกริดในโมเดลด้วย ผู้ใช้จะได้เข้าใจได้ง่าย»)
"""The plan's grid lines laid on the ground of the 3-D model, as on the drawings («แนวทางการนับ แบบที่ 1»):
counted from the front-left corner — 1, 2, 3 … left to right along x, A, B, C … front to back along y —
each a dashed line running past the building, a ringed bubble with its name at both ends, and the spacing
between two lines (and the overall) written beside the bubbles. Part «structure», kind «grid» (its own
layer «เส้นกริด», hidden from the BOQ)."""
from __future__ import annotations

import math

EXT = 2.50          # the lines run this far past the outermost grid line
R = 0.15            # bubble radius (owner, 9 Dec «ปรับกริดให้เล็กลง» · 10 Dec «เล็กลงกึ่งหนึ่ง ตัวอักษรให้ชัด»)
RING = 0.022        # the ink ring of the bubble
DASH, GAP = 0.45, 0.20
LINE_W = 0.03
DIM_W = 0.02
DOT = 0.05           # the dimension line's dot at each grid line
Z = 0.03            # over the ground
#: the bubble is ONE flat layer — the ink ring, the white disc with the letters cut out of it, the letters,
#: and white again in a letter's counter — side by side, never stacked: stacked faces fought on some
#: graphics cards and the letters vanished under the white (owner, 9–10 Dec: the bubbles showed blank)
LIFT_PAPER, LIFT_TEXT = 0.0, 0.0
TEXT_H = 0.18
DIM_H = 0.22
INK = (0.12, 0.30, 0.62)
PAPER = (0.98, 0.98, 0.96)


def lines(data):
    """(xs, ys) of the ground floor's grid (the same as the plans and the member names)."""
    from core import wanic_building as B
    E = B.elements(data)
    g = B.Grid(E)
    return list(g.xs), list(g.ys)


def _area2(pts) -> float:
    """Twice the signed area of a loop in plan (x, y) — > 0 counter-clockwise, seen from above."""
    return sum(pts[i].x() * pts[i - 1].y() - pts[i - 1].x() * pts[i].y() for i in range(len(pts))) * -1.0


def _up(loop):
    """The loop counter-clockwise seen from above (the face looks up). The first three corners decided
    this before, and a concave letter («A») came out facing down."""
    return loop if _area2(loop) > 0 else loop[::-1]


def _mm(d):
    """A grid distance in millimetres, as on Thai structural drawings (owner 10 Dec «เปลี่ยนเป็นมิลลิเมตร»):
    3.00 m → "3000"."""
    return f"{round(d * 1000):d}"


def _glyphs(text, cx, cy, z, h):
    """The text's outlines lying flat, centred on (cx, cy): [(outer, [holes])] per glyph face."""
    from PySide6.QtGui import QVector3D as V

    from core.text3d import build_text_mesh
    tm = build_text_mesh(text, "", True, False, h, 0.0)
    if not tm.faces:
        return []
    vs = [v.position for f in tm.faces for v in f.loop]
    x0, x1 = min(p.x() for p in vs), max(p.x() for p in vs)
    z0_, z1_ = min(p.z() for p in vs), max(p.z() for p in vs)
    ox, oy = cx - (x0 + x1) / 2, cy - (z0_ + z1_) / 2
    out = []
    for f in tm.faces:
        outer = _up([V(p.x() + ox, p.z() + oy, z) for p in f.vertices])
        holes = [_up([V(p.x() + ox, p.z() + oy, z) for p in h_]) for h_ in (f.holes if f.hole_loops else [])]
        out.append((outer, holes))
    return out


def _text(mesh, text, cx, cy, z, h, attrs, fill=None):
    """Flat text lying on the ground, centred on (cx, cy), read from the front; with ``fill`` (attrs)
    the counters of the letters (the hole of «A», «4», «0» …) are filled with it, side by side."""
    for outer, holes in _glyphs(text, cx, cy, z, h):
        nf = mesh.add_face(outer, holes or None)
        if nf is not None:
            nf.attrs.update(attrs)
        for h_ in (holes if fill else []):
            pf = mesh.add_face(h_)
            if pf is not None:
                pf.attrs.update(fill)


def _disc(mesh, cx, cy, z, r, attrs, n=28):
    from PySide6.QtGui import QVector3D as V
    pts = [V(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), z) for k in range(n)]
    f = mesh.add_face(pts)
    if f is not None:
        f.attrs.update(attrs)


def _circle(cx, cy, z, r, n=32):
    from PySide6.QtGui import QVector3D as V
    return [V(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), z) for k in range(n)]


def _bubble(mesh, cx, cy, z, name, ink, paper):
    """The grid bubble in one flat layer: the ink ring, the white disc with the name cut out of it, the
    name in ink and white in its counters — no face lies on another."""
    outer, inner = _circle(cx, cy, z, R), _circle(cx, cy, z, R - RING)
    f = mesh.add_face(outer, [inner[::-1]])
    if f is not None:
        f.attrs.update(ink)
    h = TEXT_H if len(name) == 1 else TEXT_H * 0.72
    gl = _glyphs(name, cx, cy, z, h)
    room = (R - RING) * 0.90                     # the name stays inside the white, clear of the ring
    far = max((math.hypot(v.x() - cx, v.y() - cy) for o, _h in gl for v in o), default=0.0)
    if far > room:
        gl = _glyphs(name, cx, cy, z, h * room / far)
    f = mesh.add_face(inner, [o[::-1] for o, _h in gl] or None)
    if f is not None:
        f.attrs.update(paper)
    for o, holes in gl:
        nf = mesh.add_face(o, [h_[::-1] for h_ in holes] or None)
        if nf is not None:
            nf.attrs.update(ink)
        for h_ in holes:
            pf = mesh.add_face(h_)
            if pf is not None:
                pf.attrs.update(paper)


def _strip(mesh, a, b, z, w, attrs):
    from PySide6.QtGui import QVector3D as V
    L = math.dist(a, b)
    if L < 1e-6:
        return
    nx, ny = -(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2
    f = mesh.add_face([V(a[0] - nx, a[1] - ny, z), V(b[0] - nx, b[1] - ny, z),
                       V(b[0] + nx, b[1] + ny, z), V(a[0] + nx, a[1] + ny, z)])
    if f is not None:
        f.attrs.update(attrs)


def _dashed(mesh, a, b, z, attrs):
    L = math.dist(a, b)
    t = 0.0
    while t < L - 1e-6:
        t1 = min(t + DASH, L)
        _strip(mesh, tuple(a[k] + (b[k] - a[k]) * t / L for k in range(2)),
               tuple(a[k] + (b[k] - a[k]) * t1 / L for k in range(2)), z, LINE_W, attrs)
        t = t1 + GAP


def members(data) -> list:
    """The grid as 3-D groups, the ground at −floor_lift (``B.build`` lifts them with the rest)."""
    from core import wanic_building as B
    from core.group import Group
    from core.mesh import Mesh
    s = B.settings_of(data)
    if not s.get("grid_3d", True):
        return []
    xs, ys = lines(data)
    if not xs or not ys:
        return []
    gz = -B.floor_lift(s) + Z
    ink = {"color": INK, "mat": "เส้นกริด"}
    paper = {"color": PAPER, "mat": "เส้นกริด"}
    out = []
    a_lo, a_hi = ys[0] - EXT, ys[-1] + EXT          # where the number lines end
    b_lo, b_hi = xs[0] - EXT, xs[-1] + EXT          # where the letter lines end

    def bubble(m, cx, cy, name):
        _bubble(m, cx, cy, gz, name, ink, paper)

    for i, x in enumerate(xs):
        m = Mesh()
        name = str(i + 1)
        _dashed(m, (x, a_lo), (x, a_hi), gz, ink)
        bubble(m, x, a_lo - R, name)
        bubble(m, x, a_hi + R, name)
        g = Group(m, name=f"เส้นกริด {name}")
        g.ifc = {"class": "IfcGrid", "name": f"เส้นกริด {name}"}
        out.append(B._tag(g, "structure", "grid", "เส้นกริด",
                          [("แนว", name), ("ตำแหน่ง x", f"{x:.2f} ม.")], key=f"grid-{name}"))
    for j, y in enumerate(ys):
        m = Mesh()
        name = B.axis_name(j)
        _dashed(m, (b_lo, y), (b_hi, y), gz, ink)
        bubble(m, b_lo - R, y, name)
        bubble(m, b_hi + R, y, name)
        g = Group(m, name=f"เส้นกริด {name}")
        g.ifc = {"class": "IfcGrid", "name": f"เส้นกริด {name}"}
        out.append(B._tag(g, "structure", "grid", "เส้นกริด",
                          [("แนว", name), ("ตำแหน่ง y", f"{y:.2f} ม.")], key=f"grid-{name}"))
    # the dimension lines (เส้นบอกระยะ) beside the bubbles, in front and on the left: a chain of the spacings
    # with a dot at every grid line and a short extension line, and the overall below it, as on the plans
    m = Mesh()

    def tick(cx, cy):                                # a filled dot on every grid line (owner, 9 Dec «จุดเป็นวงกลม»)
        _disc(m, cx, cy, gz + LIFT_PAPER, DOT, ink, n=16)

    def chain_x(vals, yl, ty):
        _strip(m, (vals[0] - 0.25, yl), (vals[-1] + 0.25, yl), gz, DIM_W, ink)
        for v in vals:
            _strip(m, (v, yl - 0.15), (v, yl + 0.25), gz, DIM_W, ink)
            tick(v, yl)
        for v0, v1 in zip(vals, vals[1:]):
            _text(m, _mm(v1 - v0), (v0 + v1) / 2, ty, gz + LIFT_TEXT, DIM_H, ink)

    def chain_y(vals, xl, tx):
        _strip(m, (xl, vals[0] - 0.25), (xl, vals[-1] + 0.25), gz, DIM_W, ink)
        for v in vals:
            _strip(m, (xl - 0.15, v), (xl + 0.25, v), gz, DIM_W, ink)
            tick(xl, v)
        for v0, v1 in zip(vals, vals[1:]):
            _text(m, _mm(v1 - v0), tx, (v0 + v1) / 2, gz + LIFT_TEXT, DIM_H, ink)
    yl = a_lo - 2 * R - 0.35                         # in front of the number bubbles
    chain_x(xs, yl, yl + 0.22)
    if len(xs) > 2:
        chain_x([xs[0], xs[-1]], yl - 0.80, yl - 0.58)
    xl = b_lo - 2 * R - 0.35                         # left of the letter bubbles
    chain_y(ys, xl, xl - 0.60)
    if len(ys) > 2:
        chain_y([ys[0], ys[-1]], xl - 1.40, xl - 2.00)
    if m.faces:
        g = Group(m, name="ระยะเส้นกริด")
        g.ifc = {"class": "IfcAnnotation", "name": "ระยะเส้นกริด"}
        out.append(B._tag(g, "structure", "grid", "เส้นกริด", [("ชนิด", "ระยะระหว่างเส้นกริด (มม.)")],
                          key="grid-dims"))
    return [g for g in out if g is not None]
