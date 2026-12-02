# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ภาพร่าง 3 มิติของรายการ BOQ (owner, 2 Dec «ทำต่อ» — a picture for every item from the roof to the piles, the
architecture and the systems too): a BOQ line's description → a small isometric sketch of the thing (a brick wall
with its plaster, a door, a window, floor tiles, a ceiling grid, roof tiles on their battens, a gutter, a pipe, a
lamp, a socket, a septic tank, a fence …). Pure segments [(a, b, layer, width)], drawn by
``wanic_takeoff_pics._fit``.
"""
from __future__ import annotations

import math


def _box(x0, y0, z0, x1, y1, z1, layer="struct", w=0.3):
    c = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
         (x0, y1, z1)]
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    return [(c[i], c[j], layer, w) for i, j in e]


def _cyl(cx, cy, z0, z1, r, n=16, layer="struct", w=0.3, axis="z"):
    out = []
    pts0, pts1 = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        u, v = r * math.cos(a), r * math.sin(a)
        if axis == "z":
            pts0.append((cx + u, cy + v, z0))
            pts1.append((cx + u, cy + v, z1))
        else:                                                   # along x
            pts0.append((z0, cx + u, cy + v))
            pts1.append((z1, cx + u, cy + v))
    for i in range(n):
        j = (i + 1) % n
        out += [(pts0[i], pts0[j], layer, w), (pts1[i], pts1[j], layer, w)]
    for i in (0, n // 4, n // 2, 3 * n // 4):
        out.append((pts0[i], pts1[i], layer, w * 0.7))
    return out


def _grid_xy(x0, y0, x1, y1, z, sx, sy, layer="grid", w=0.15):
    out = []
    x = x0
    while x <= x1 + 1e-9:
        out.append(((x, y0, z), (x, y1, z), layer, w))
        x += sx
    y = y0
    while y <= y1 + 1e-9:
        out.append(((x0, y, z), (x1, y, z), layer, w))
        y += sy
    return out


def _grid_xz(x0, z0, x1, z1, y, sx, sz, layer="grid", w=0.15, stagger=False):
    out = []
    z, row = z0, 0
    while z <= z1 + 1e-9:
        out.append(((x0, y, z), (x1, y, z), layer, w))
        z += sz
        row += 1
    z, row = z0, 0
    while z < z1 - 1e-9:
        off = (sx / 2 if (stagger and row % 2) else 0.0)
        x = x0 + off
        while x <= x1 + 1e-9:
            out.append(((x, y, z), (x, y, min(z + sz, z1)), layer, w))
            x += sx
        z += sz
        row += 1
    return out


# ---- the sketches ---------------------------------------------------------------------------

def brick_wall(plaster=0, paint=False, tile=False):
    out = _box(0, 0, 0, 1.6, 0.1, 1.2, "wall", 0.35)
    out += _grid_xz(0, 0, 1.6, 1.2, 0.0, 0.18, 0.075, "grid", 0.12, stagger=True)
    if plaster:
        out += _box(0, -0.015, 0, 1.0, 0.0, 1.2, "struct", 0.25)     # the plaster coat on the front, part way
    if paint:
        for i in range(6):
            out.append(((0.1 + i * 0.12, -0.016, 0.2), (0.3 + i * 0.12, -0.016, 1.0), "dim", 0.4))
    if tile:
        out += _grid_xz(0.0, 0.0, 1.0, 1.2, -0.02, 0.2, 0.2, "struct", 0.2)
    return out


def column_lintel():
    out = _box(0, 0, 0, 1.6, 0.1, 1.4, "grid", 0.15)
    out += _box(0.2, 0, 0, 0.3, 0.1, 1.4, "struct", 0.35)          # เสาเอ็น
    out += _box(0.2, 0, 1.0, 1.4, 0.1, 1.1, "struct", 0.35)         # ทับหลัง
    out += _box(1.3, 0, 0, 1.4, 0.1, 1.4, "struct", 0.35)
    return out


def door(double=False, part="all"):
    out = _box(0, 0, 0, 1.0 if not double else 1.6, 0.1, 2.05, "struct", 0.4)     # the frame (วงกบ)
    W = 1.0 if not double else 1.6
    leaves = 1 if not double else 2
    lw = (W - 0.1) / leaves
    for k in range(leaves):
        x0 = 0.05 + k * lw
        out += _box(x0, 0.02, 0.0, x0 + lw, 0.06, 2.0, "wall", 0.3)
        out += _box(x0 + 0.1, 0.0, 0.2, x0 + lw - 0.1, 0.02, 1.0, "grid", 0.15)
        out += _box(x0 + 0.1, 0.0, 1.1, x0 + lw - 0.1, 0.02, 1.85, "grid", 0.15)
        hx = x0 + (lw - 0.08 if k == 0 else 0.08)
        out.append(((hx, -0.03, 1.0), (hx, -0.03, 1.08), "dim", 0.6))   # the handle
    return out


def window(glass=True):
    out = _box(0, 0, 0, 1.2, 0.1, 1.1, "struct", 0.4)
    for x0 in (0.05, 0.6):
        out += _box(x0, 0.02, 0.05, x0 + 0.55, 0.06, 1.05, "wall", 0.3)
        if glass:
            out.append(((x0 + 0.1, 0.0, 0.2), (x0 + 0.3, 0.0, 0.5), "grid", 0.2))
            out.append(((x0 + 0.15, 0.0, 0.2), (x0 + 0.4, 0.0, 0.6), "grid", 0.2))
    return out


def floor_tiles(size=0.3):
    out = _box(0, 0, -0.1, 1.5, 1.5, 0.0, "grid", 0.15)
    out += _box(0, 0, 0.0, 1.5, 1.5, 0.03, "struct", 0.2)            # the mortar bed
    out += _grid_xy(0, 0, 1.5, 1.5, 0.03, size, size, "wall", 0.3)
    return out


def ceiling(tbar=True):
    out = _grid_xy(0, 0, 2.4, 1.8, 0.0, 0.6, 0.6 if tbar else 1.2, "struct", 0.35)
    if not tbar:
        out += _grid_xy(0, 0, 2.4, 1.8, 0.01, 0.4, 1.8, "grid", 0.15)
    for x in (0.6, 1.8):
        for y in (0.6, 1.2):
            out.append(((x, y, 0.0), (x, y, 0.6), "grid", 0.2))   # hangers
    return out


def roof_tiles():
    out = []
    for i in range(6):                                              # battens on the rafters, tiles in rows
        z = i * 0.12
        y = i * 0.32
        out.append(((0, y, z), (2.0, y, z), "struct", 0.35))
        for k in range(6):
            x = k * 0.33
            out += [((x, y, z + 0.02), (x + 0.3, y, z + 0.02), "wall", 0.25),
                    ((x, y, z + 0.02), (x, y + 0.4, z + 0.17), "wall", 0.25)]
    for x in (0.0, 1.0, 2.0):
        out.append(((x, -0.1, -0.05), (x, 1.9, 0.67), "struct", 0.45))     # rafters
    return out


def ridge_cap():
    out = []
    for i in range(5):
        x0 = i * 0.4
        for a0 in range(0, 180, 30):
            a1 = a0 + 30
            p = lambda a, x: (x, 0.15 * math.cos(math.radians(a)), 0.15 * math.sin(math.radians(a)))
            out += [(p(a0, x0), p(a1, x0), "wall", 0.3), (p(a0, x0 + 0.42), p(a1, x0 + 0.42), "wall", 0.3)]
        out.append(((x0, 0.15, 0), (x0 + 0.42, 0.15, 0), "wall", 0.25))
        out.append(((x0, -0.15, 0), (x0 + 0.42, -0.15, 0), "wall", 0.25))
    return out


def steel_c():
    prof = [(0.065, 0.02), (0.065, 0), (0, 0), (0, 0.15), (0.065, 0.15), (0.065, 0.13)]
    out = []
    for (y0, z0), (y1, z1) in zip(prof, prof[1:]):
        out += [((0, y0, z0), (0, y1, z1), "struct", 0.4), ((1.2, y0, z0), (1.2, y1, z1), "struct", 0.4)]
        out.append(((0, y0, z0), (1.2, y0, z0), "struct", 0.25))
    return out


def plate_bolts():
    out = _box(0, 0, 0, 0.2, 0.2, 0.01, "struct", 0.4)
    for x in (0.04, 0.16):
        for y in (0.04, 0.16):
            out.append(((x, y, -0.4), (x, y, 0.04), "rebar", 0.5))
    return out


def fascia():
    out = _box(0, 0, 0, 2.0, 0.025, 0.2, "wall", 0.35)
    out += _box(0, -0.02, 0.2, 2.0, 0.05, 0.22, "struct", 0.3)
    return out


def soffit():
    out = _grid_xy(0, 0, 2.0, 0.6, 0.0, 0.1, 0.6, "wall", 0.25)
    out += _box(0, 0, 0.0, 2.0, 0.6, 0.04, "grid", 0.15)
    return out


def gutter(downspout=False):
    out = []
    prof = [(0, 0.12), (0, 0), (0.15, 0), (0.15, 0.12)]
    for (y0, z0), (y1, z1) in zip(prof, prof[1:]):
        out += [((0, y0, z0), (0, y1, z1), "struct", 0.4), ((2.0, y0, z0), (2.0, y1, z1), "struct", 0.4),
                ((0, y0, z0), (2.0, y0, z0), "struct", 0.25)]
    if downspout:
        out += _cyl(1.8, 0.075, -1.5, 0.0, 0.04, layer="struct")
    return out


def pipe(r=0.05, horizontal=True, valve=False):
    out = _cyl(0.0, 0.0, 0.0, 1.5, r, layer="struct", axis="x" if horizontal else "z")
    out += _cyl(0.0, 0.0, 1.5, 1.62, r * 1.3, layer="struct", axis="x" if horizontal else "z")   # a coupling
    if valve:
        out += _box(0.7, -0.05, -0.05, 0.8, 0.05, 0.05, "wall", 0.4)
        out.append(((0.75, 0, 0.05), (0.75, 0, 0.18), "wall", 0.5))
        out.append(((0.68, 0, 0.18), (0.82, 0, 0.18), "wall", 0.6))
    return out


def tank():
    out = _cyl(0, 0, 0, 1.6, 0.55, n=20)
    out += _cyl(0, 0, 1.6, 1.8, 0.25, n=12)                         # the manhole
    out.append(((-0.6, 0, 1.2), (-1.0, 0, 1.2), "struct", 0.5))      # in
    out.append(((0.6, 0, 1.0), (1.0, 0, 1.0), "struct", 0.5))        # out
    return out


def pit(cover=True):
    out = _box(0, 0, -0.6, 0.6, 0.6, 0.0, "struct", 0.35)
    out += _box(0.1, 0.1, -0.5, 0.5, 0.5, 0.0, "grid", 0.15)
    if cover:
        out += _grid_xy(0.1, 0.1, 0.5, 0.5, 0.01, 0.05, 0.4, "wall", 0.2)
    return out


def floor_drain():
    out = _cyl(0, 0, -0.1, 0.0, 0.06, n=12)
    out += _grid_xy(-0.05, -0.05, 0.05, 0.05, 0.002, 0.02, 0.1, "wall", 0.2)
    return out


def toilet():
    out = _box(0, 0, 0.4, 0.45, 0.18, 0.8, "struct", 0.35)          # the tank
    out += _cyl(0.225, 0.45, 0.0, 0.4, 0.2, n=14)
    return out


def basin():
    out = _box(0, 0, 0.75, 0.55, 0.42, 0.85, "struct", 0.35)
    out += _cyl(0.275, 0.25, 0.8, 0.85, 0.15, n=14)
    out.append(((0.275, 0.05, 0.85), (0.275, 0.05, 1.0), "wall", 0.5))     # the tap
    out.append(((0.275, 0.05, 1.0), (0.275, 0.15, 1.0), "wall", 0.5))
    return out


def shower():
    out = [((0, 0, 0), (0, 0, 2.0), "struct", 0.5), ((0, 0, 2.0), (0, 0.25, 2.0), "struct", 0.5)]
    out += _cyl(0, 0.3, 1.97, 2.0, 0.1, n=12)
    for i in range(5):
        out.append(((-0.05 + i * 0.025, 0.3, 1.95), (-0.08 + i * 0.04, 0.3, 1.5), "grid", 0.15))
    return out


def faucet():
    return [((0, 0, 0), (0, 0, 0.15), "struct", 0.6), ((0, 0, 0.15), (0, 0.15, 0.15), "struct", 0.6),
            ((0, 0.15, 0.15), (0, 0.15, 0.1), "struct", 0.6), ((-0.05, 0, 0.18), (0.05, 0, 0.18), "wall", 0.6)]


def meter():
    out = _cyl(0, 0, 0, 0.08, 0.08, n=14)
    out += _cyl(-0.3, 0, 0.04, 0.3, 0.02, axis="x")
    return out


def lamp(wall=False):
    if wall:
        out = _box(0, 0, 0, 0.15, 0.08, 0.25, "struct", 0.35)
        out += _cyl(0.075, 0.12, 0.05, 0.2, 0.05, n=10)
        return out
    out = _cyl(0, 0, 0, 0.04, 0.1, n=16)
    for a in range(0, 360, 45):
        out.append(((0, 0, -0.02), (0.25 * math.cos(math.radians(a)), 0.25 * math.sin(math.radians(a)), -0.25),
                    "dim", 0.15))
    return out


def switch(socket=False, tv=False):
    out = _box(0, 0, 0, 0.12, 0.01, 0.12, "struct", 0.4)
    if socket or tv:
        for x in ((0.04, 0.08) if not tv else (0.06,)):
            out += _cyl(x, -0.001, 0.06 - 0.01, 0.06 + 0.01, 0.012, n=8, axis="z")
    else:
        out += _box(0.04, -0.01, 0.03, 0.08, 0.0, 0.09, "wall", 0.35)
    return out


def wire(conduit=False):
    out = []
    for k, off in enumerate((0.0, 0.01, 0.02)):
        out.append(((0, off, 0), (1.5, off, 0.3), "rebar" if k == 0 else "wall", 0.4))
    if conduit:
        out += _cyl(0.0, 0.0, 0.0, 1.5, 0.02, axis="x")
    return out


def panel():
    out = _box(0, 0, 0, 0.35, 0.1, 0.25, "struct", 0.4)
    for i in range(6):
        out += _box(0.03 + i * 0.05, -0.005, 0.07, 0.06 + i * 0.05, 0.0, 0.17, "wall", 0.25)
    return out


def ground_rod():
    return [((0, 0, 0.1), (0, 0, -2.4), "rebar", 0.7), ((0, 0, 0.1), (0.4, 0, 0.3), "wall", 0.4)] + \
        _box(-0.1, -0.1, -0.05, 0.1, 0.1, 0.1, "grid", 0.2)


def aircon(outdoor=False):
    if outdoor:
        out = _box(0, 0, 0, 0.8, 0.3, 0.55, "struct", 0.4)
        out += _cyl(0.3, -0.001, 0.27, 0.27, 0.18, n=16)
        return out
    out = _box(0, 0, 0, 1.0, 0.25, 0.3, "struct", 0.4)
    out += _grid_xy(0.05, 0.02, 0.95, 0.2, -0.001, 0.05, 0.18, "grid", 0.15)
    return out


def fan():
    out = _box(0, 0, 0, 0.3, 0.05, 0.3, "struct", 0.4)
    for a in range(0, 360, 60):
        out.append(((0.15, -0.01, 0.15), (0.15 + 0.12 * math.cos(math.radians(a)), -0.01,
                                          0.15 + 0.12 * math.sin(math.radians(a))), "wall", 0.4))
    return out


def fence(steel=True):
    out = []
    for x in (0.0, 2.5):
        out += _box(x, 0, 0, x + 0.2, 0.2, 2.0, "struct", 0.35)
    out += _box(0.2, 0.05, 0, 2.5, 0.15, 0.6, "wall", 0.3)
    if steel:
        x = 0.3
        while x < 2.45:
            out.append(((x, 0.1, 0.6), (x, 0.1, 1.95), "struct", 0.3))
            x += 0.15
        out.append(((0.2, 0.1, 1.85), (2.5, 0.1, 1.85), "struct", 0.4))
    return out


def gate():
    out = _box(0, 0, 0.05, 2.4, 0.05, 1.9, "struct", 0.4)
    x = 0.15
    while x < 2.35:
        out.append(((x, 0.025, 0.6), (x, 0.025, 1.9), "struct", 0.25))
        x += 0.15
    out += _box(0, 0, 0.05, 2.4, 0.05, 0.55, "wall", 0.3)
    for x in (0.3, 2.1):
        out += _cyl(x, 0.025, 0.0, 0.08, 0.04, n=10, axis="z")
    return out


def railing():
    out = [((0, 0, 0.9), (2.0, 0, 0.9), "struct", 0.6), ((0, 0, 0.1), (2.0, 0, 0.1), "struct", 0.35)]
    for x in (0.0, 1.0, 2.0):
        out.append(((x, 0, 0), (x, 0, 0.9), "struct", 0.6))
    x = 0.12
    while x < 2.0:
        out.append(((x, 0, 0.1), (x, 0, 0.88), "struct", 0.25))
        x += 0.12
    return out


def steps():
    out = []
    for j in range(4):
        out += _box(0, j * 0.3, 0, 1.5, (j + 1) * 0.3, 0.6 - j * 0.15, "struct", 0.3)
    return out


def walkway(sand=False):
    out = _box(0, 0, 0, 2.0, 1.0, 0.1, "struct", 0.35)
    if sand:
        out += _box(0, 0, -0.05, 2.0, 1.0, 0.0, "grid", 0.15)
    return out


def drain_pipe():
    return _cyl(0.0, 0.0, 0.0, 2.0, 0.15, n=18, axis="x") + _cyl(0.0, 0.0, 2.0, 2.1, 0.18, n=18, axis="x")


def concrete():
    out = _box(0, 0, 0, 1.0, 1.0, 1.0, "struct", 0.35)
    for i in range(6):
        out.append(((0.1 + i * 0.15, 0, 0.1), (0.1 + i * 0.15, 0, 0.9), "grid", 0.12))
    return out


def formwork():
    out = _box(0, 0, 0, 1.2, 0.25, 0.5, "wall", 0.35)
    for i in range(5):
        out.append(((i * 0.3, -0.01, 0), (i * 0.3, -0.01, 0.5), "grid", 0.2))
    return out


def props():
    out = []
    for x in (0.0, 0.8, 1.6):
        out.append(((x, 0, 0), (x, 0, 2.6), "wall", 0.6))
    out += _box(-0.1, -0.1, 2.6, 1.7, 0.1, 2.7, "struct", 0.3)
    return out


def excavation():
    out = _box(0, 0, -1.5, 1.2, 1.2, 0, "grid", 0.15)
    out += [((-0.3, -0.3, 0), (0, 0, -1.5), "dim", 0.2), ((1.5, -0.3, 0), (1.2, 0, -1.5), "dim", 0.2),
            ((1.5, 1.5, 0), (1.2, 1.2, -1.5), "dim", 0.2), ((-0.3, 1.5, 0), (0, 1.2, -1.5), "dim", 0.2)]
    out += _box(-0.3, -0.3, 0, 1.5, 1.5, 0, "struct", 0.3)
    return out


def layer(thick=0.05):
    out = _box(0, 0, 0, 1.2, 1.2, thick, "struct", 0.3)
    for i in range(30):
        x, y = (i * 0.37) % 1.2, (i * 0.53) % 1.2
        out.append(((x, y, thick), (x + 0.01, y, thick), "grid", 0.4))
    return out


def rebar():
    out = []
    for i in range(6):
        out.append(((0, i * 0.03, 0), (2.0, i * 0.03, 0), "rebar", 0.5))
    return out


def board():
    out = _box(0, 0, 0, 1.0, 0.6, 0.02, "struct", 0.35)
    out += [((0.1, 0.1, 0.02), (0.9, 0.5, 0.02), "grid", 0.2), ((0.1, 0.5, 0.02), (0.9, 0.1, 0.02), "grid", 0.2)]
    return out


#: description words → sketch (the more particular first)
TABLE = (("ครอบ", ridge_cap), ("ท่อระบายน้ำ ค.ส.ล.", drain_pipe), ("ราวบันได", railing),
         ("ทางเท้า", walkway), ("ประตูรั้ว", gate), ("รั้ว", lambda: fence(True)), ("ราวกันตก", railing), ("ราวจับ", railing),
         ("บันไดขึ้นหน้าบ้าน", steps), ("ทางเท้า", walkway), ("ทรายรองใต้ทางเท้า", lambda: walkway(True)),
         ("ถังบำบัด", tank), ("บ่อดักไขมัน", lambda: pit(True)), ("บ่อพัก", pit), ("บ่อตรวจ", pit),
         ("ท่อระบายน้ำ ค.ส.ล.", drain_pipe), ("เชื่อมต่อท่อระบายน้ำสาธารณะ", drain_pipe),
         ("ฟลอร์เดรน", floor_drain), ("ตะแกรงกันกลิ่น", floor_drain),
         ("ชักโครก", toilet), ("สุขภัณฑ์", toilet), ("โถส้วม", toilet), ("อ่างล้างหน้า", basin), ("ฝักบัว", shower),
         ("ก๊อก", faucet), ("มาตรวัดน้ำ", meter), ("ประตูน้ำ", lambda: pipe(0.03, True, True)),
         ("สต๊อปวาล์ว", lambda: pipe(0.03, True, True)), ("ท่อประปา", lambda: pipe(0.03)),
         ("ท่อน้ำทิ้ง", lambda: pipe(0.04)), ("ท่อทองแดง", lambda: pipe(0.02)), ("ฉนวนหุ้มท่อ", lambda: pipe(0.05)),
         ("ท่อโสโครก", lambda: pipe(0.06)), ("ท่อ PVC", lambda: pipe(0.05)),
         ("ดาวน์ไลท์", lambda: lamp(False)), ("โคมไฟติดผนัง", lambda: lamp(True)), ("โคม", lambda: lamp(False)),
         ("สวิตช์", lambda: switch(False)), ("เต้ารับโทรทัศน์", lambda: switch(tv=True)),
         ("เต้ารับ", lambda: switch(True)), ("ท่อร้อยสาย", lambda: wire(True)), ("สาย ", lambda: wire(False)),
         ("ตู้ควบคุมไฟฟ้า", panel), ("เบรกเกอร์", panel), ("หลักดิน", ground_rod),
         ("แท่นวางคอยล์ร้อน", lambda: aircon(True)), ("เครื่องปรับอากาศ", lambda: aircon(False)),
         ("พัดลมระบายอากาศ", fan),
         ("กระเบื้องคอนกรีต", roof_tiles), ("มุงกระเบื้อง", roof_tiles), ("เมทัลชีท", roof_tiles),
         ("ครอบ", ridge_cap), ("รางน้ำตะเข้", lambda: gutter(False)), ("ตัดกระเบื้องตะเข้", ridge_cap),
         ("รางน้ำ", lambda: gutter(False)), ("ท่อลงน้ำ", lambda: gutter(True)),
         ("เชิงชาย", fascia), ("ปิดนก", fascia), ("ฝ้าชายคา", soffit),
         ("เพลทหัวเสา", plate_bolts), ("J-bolt", plate_bolts), ("ประกับ", plate_bolts),
         ("โครงหลังคาเหล็ก", steel_c), ("ทาสีกันสนิม", steel_c), ("เหล็กรูปพรรณ", steel_c), ("แป", steel_c),
         ("ฝ้าไฟเบอร์ซีเมนต์", lambda: ceiling(True)), ("ฝ้า", lambda: ceiling(False)),
         ("พื้นปูกระเบื้อง", lambda: floor_tiles(0.3)), ("ปูกระเบื้อง", lambda: floor_tiles(0.3)),
         ("ผนังบุกระเบื้อง", lambda: brick_wall(1, tile=True)), ("ฉาบปูนทรายรองพื้น", lambda: brick_wall(1)),
         ("ทาสี", lambda: brick_wall(1, paint=True)), ("ฉาบปูน", lambda: brick_wall(1)),
         ("เสาเอ็น", column_lintel), ("ผนังก่อ", lambda: brick_wall(0)), ("ก่ออิฐ", lambda: brick_wall(0)),
         ("ประตู", lambda: door(True)), ("หน้าต่าง", window), ("กระจก", window), ("วงกบ", lambda: door(False)),
         ("ไม้แบบ", formwork), ("ไม้ค้ำยัน", props), ("งานขุดดิน", excavation), ("งานถมดิน", excavation),
         ("ทราย", layer), ("คอนกรีตหยาบ", layer), ("คอนกรีต", concrete), ("เหล็กเสริม", rebar), ("ลวดผูก", rebar),
         ("เสาเข็ม", lambda: concrete()), ("ถางป่า", lambda: layer(0.0)), ("วางผัง", lambda: layer(0.0)))


def sketch_for(desc: str) -> list:
    d = str(desc or "")
    # a door or window line names its own type first («D2 ประตู… — วงกบ / บาน / อุปกรณ์ / กระจก»)
    if "หน้าต่าง" in d:
        return window("กระจก" in d or "บาน" in d)
    if "ประตู" in d and "รั้ว" not in d and "ประตูน้ำ" not in d:
        return door("คู่" in d)
    for word, fn in TABLE:
        if word in d:
            return fn()
    return board()
