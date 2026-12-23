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


#: The grid's own 5 × 7 dot font (review 15 Dec: on the owner's Windows the bubbles and the spacings showed
#: blank — the names came from the system font through Qt, and nothing came back there). Every letter is
#: rows of cells: the white disc holds ONE square hole the size of the name, and that square is tiled with
#: ink and white cells side by side — one flat layer, no face on another, no font needed.
FONT5x7 = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "10001", "11001", "10101", "10011", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "10001", "01010", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    " ": ("00000",) * 7,
}


def _cells(text):
    """The name as 7 rows of 0/1 (top row first), one empty column between letters."""
    rows = [""] * 7
    for k, ch in enumerate(str(text).upper()):
        g = FONT5x7.get(ch, FONT5x7["-"])
        for r in range(7):
            rows[r] += ("0" if k else "") + g[r]
    return rows


def _runs(text, cx, cy, h, both=False):
    """Rectangles (x0, y0, x1, y1, ink) tiling the name's box, centred on (cx, cy), letters ``h`` tall:
    a row's cells of one colour merged into one strip; ``both`` keeps the white strips too."""
    rows = _cells(text)
    p = h / 7.0
    w = len(rows[0]) * p
    x_0, y_top = cx - w / 2, cy + h / 2
    out = []
    for r, row in enumerate(rows):
        y1 = y_top - r * p
        c = 0
        while c < len(row):
            c1 = c
            while c1 < len(row) and row[c1] == row[c]:
                c1 += 1
            if row[c] == "1" or both:
                out.append((x_0 + c * p, y1 - p, x_0 + c1 * p, y1, row[c] == "1"))
            c = c1
    return out


def _rect(mesh, x0, y0, x1, y1, z, attrs):
    from PySide6.QtGui import QVector3D as V
    f = mesh.add_face([V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z)])
    if f is not None:
        f.attrs.update(attrs)


def _text(mesh, text, cx, cy, z, h, attrs, fill=None):
    """Flat text lying on the ground, centred on (cx, cy), read from the front, in the grid's dot font
    (``fill``: the white cells too, side by side)."""
    for x0, y0, x1, y1, ink_ in _runs(text, cx, cy, h, both=bool(fill)):
        _rect(mesh, x0, y0, x1, y1, z, attrs if ink_ else fill)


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
    rows = _cells(name)
    nc = len(rows[0])
    room = (R - RING) * 0.92                     # the name's box stays inside the white, clear of the ring
    p = room / math.hypot(nc / 2, 3.5)
    h = 7 * p
    w = nc * p
    box = [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
    from PySide6.QtGui import QVector3D as V
    f = mesh.add_face(inner, [[V(x, y, z) for x, y in box][::-1]])
    if f is not None:
        f.attrs.update(paper)
    for x0, y0, x1, y1, ink_ in _runs(name, cx, cy, h, both=True):
        _rect(mesh, x0, y0, x1, y1, z, ink if ink_ else paper)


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
    # พูลวิลล่า (owner 23 Dec «ขยับกริดไลน์ออกมาอีก อย่าให้ซ้อนกับสระว่ายน้ำ»): the lines and their bubbles
    # stop short of the pool's deck and go on past it — the bubbles beyond the deck's far edge
    from core import wanic_pool as PL
    deck = PL.lawn_hole(data)
    if deck:
        dx0, dy0, dx1, dy1 = deck
        a_hi = max(a_hi, dy1 + 0.60)
        if any(dy0 - 0.3 < y_ < dy1 + 0.3 for y_ in ys):
            b_lo, b_hi = min(b_lo, dx0 - 0.60), max(b_hi, dx1 + 0.60)

    def bubble(m, cx, cy, name):
        _bubble(m, cx, cy, gz, name, ink, paper)

    for i, x in enumerate(xs):
        m = Mesh()
        name = str(i + 1)
        if deck and deck[0] - 0.05 <= x <= deck[2] + 0.05:
            _dashed(m, (x, a_lo), (x, deck[1]), gz, ink)         # up to the deck, then past it
            _dashed(m, (x, deck[3] + 0.05), (x, a_hi), gz, ink)
        else:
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
        if deck and deck[1] + 0.05 < y < deck[3] - 0.05:
            _dashed(m, (b_lo, y), (deck[0], y), gz, ink)
            _dashed(m, (deck[2], y), (b_hi, y), gz, ink)
        else:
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
