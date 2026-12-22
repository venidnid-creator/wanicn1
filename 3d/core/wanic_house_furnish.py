"""Furniture and fittings drawn on the plans of the sample houses (owner, 15 Dec «ในผังบริเวณ ชั้น 1 ชั้น 2
ใส่เฟอร์นิเจอร์ และอุปกรณ์ตามตัวอย่างให้น่าสนใจ … สวยๆ เด่นๆ»).

Seen from above like the owner's reference plans: wood floors in the bedrooms, tiles in the living rooms,
grey tiles in the bathrooms, a bed with pillows, a throw and two bedside lamps, a sofa with cushions, a
coffee table, a TV on its cabinet, a dining table with chairs and flowers, the kitchen counter with the
sink, the hob and the fridge, the toilet, basin and glass shower, the porch chairs, potted plants, thick
dark walls, door leaves with their swing and windows in the walls.

Every piece is laid out against a wall of the room without a door (the head wall) in the room's own
frame (u along the wall, v into the room), so a piece never stands in a doorway."""
from __future__ import annotations

import math

WALL = (0.17, 0.17, 0.19)
WOOD = (0.80, 0.62, 0.42)
TILE = (0.94, 0.91, 0.86)
GREY = (0.80, 0.82, 0.84)
THROWS = ((0.22, 0.40, 0.62), (0.52, 0.58, 0.26), (0.86, 0.72, 0.36), (0.30, 0.34, 0.46), (0.78, 0.46, 0.52))


def _qc(c, a=255):
    from PySide6.QtGui import QColor
    return QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255), a)


def kind_of(name: str) -> str:
    for key, k in (("ห้องนอน", "bed"), ("ห้องน้ำ", "bath"), ("ห้องครัว", "kitchen"), ("ห้องนั่งเล่น", "living"),
                   ("ห้องรับประทานอาหาร", "dining"), ("ห้องทำงาน", "study"), ("ห้องเก็บของ", "store"),
                   ("โถงทางเดิน", "hall"), ("ระเบียง", "porch"), ("บันได", "stair")):
        if name.startswith(key):
            return k
    return "other"


def doors_of(room, openings, eps=1e-6):
    """{side: [position along that side (m)]} of the doors in the walls of ``room``."""
    x0, y0, w, d = room["x"], room["y"], room["w"], room["d"]
    out = {"back": [], "front": [], "left": [], "right": []}
    for o in openings or []:
        if o.get("type") != "door":
            continue
        x, y = o["x"], o["y"]
        if x0 - eps <= x <= x0 + w + eps:
            if abs(y - y0) < eps:
                out["front"].append(x - x0)
            elif abs(y - (y0 + d)) < eps:
                out["back"].append(x - x0)
        if y0 - eps <= y <= y0 + d + eps:
            if abs(x - x0) < eps:
                out["left"].append(y - y0)
            elif abs(x - (x0 + w)) < eps:
                out["right"].append(y - y0)
    return out


class Frame:
    """A room seen from its head wall: u along the wall (0 … L), v into the room (0 … D)."""

    def __init__(self, room, side):
        self.r, self.side = room, side
        w, d = room["w"], room["d"]
        self.L, self.D = (w, d) if side in ("back", "front") else (d, w)

    def xy(self, u, v):
        x0, y0, w, d = self.r["x"], self.r["y"], self.r["w"], self.r["d"]
        return {"back": (x0 + u, y0 + d - v), "front": (x0 + w - u, y0 + v),
                "left": (x0 + v, y0 + u), "right": (x0 + w - v, y0 + d - u)}[self.side]


def head_side(room, doors, prefer=("back", "left", "right", "front"), need=0.0):
    """The wall to set the main piece against: no door in it, long enough, the back wall first."""
    best = None
    for s in prefer:
        L = room["w"] if s in ("back", "front") else room["d"]
        if doors[s] or L < need:
            continue
        if best is None:
            best = s
    if best is None:                                     # every wall has a door: the longest wall
        best = max(prefer, key=lambda s: (room["w"] if s in ("back", "front") else room["d"]))
    return best


class Painter:
    """Drawing helpers in metres on top of the plan painter ``p`` (``P`` maps plan metres to pixels)."""

    def __init__(self, p, P, sc):
        self.p, self.P, self.sc = p, P, sc

    def rect(self, F, u0, v0, u1, v1):
        from PySide6.QtCore import QRectF
        a, b = self.P(*F.xy(u0, v0)), self.P(*F.xy(u1, v1))
        return QRectF(min(a.x(), b.x()), min(a.y(), b.y()), abs(b.x() - a.x()), abs(b.y() - a.y()))

    def box(self, F, u0, v0, u1, v1, fill, edge=(0.35, 0.30, 0.26), rad=0.06, lw=0.8):
        from PySide6.QtGui import QPen
        self.p.setBrush(_qc(fill) if fill is not None else _qc((0, 0, 0), 0))
        self.p.setPen(QPen(_qc(edge), lw) if edge is not None else _qc((0, 0, 0), 0))
        self.p.drawRoundedRect(self.rect(F, u0, v0, u1, v1), rad * self.sc, rad * self.sc)

    def disc(self, F, u, v, r, fill, edge=None, lw=0.8):
        from PySide6.QtGui import QPen
        from PySide6.QtCore import Qt
        self.p.setBrush(_qc(fill))
        self.p.setPen(QPen(_qc(edge), lw) if edge is not None else Qt.NoPen)
        self.p.drawEllipse(self.P(*F.xy(u, v)), r * self.sc, r * self.sc)

    def glow(self, F, u, v, r):
        from PySide6.QtGui import QRadialGradient
        from PySide6.QtCore import Qt
        c = self.P(*F.xy(u, v))
        g = QRadialGradient(c, r * self.sc)
        g.setColorAt(0, _qc((1.0, 0.86, 0.45), 230))
        g.setColorAt(0.45, _qc((1.0, 0.78, 0.35), 120))
        g.setColorAt(1, _qc((1.0, 0.78, 0.35), 0))
        self.p.setBrush(g)
        self.p.setPen(Qt.NoPen)
        self.p.drawEllipse(c, r * self.sc, r * self.sc)

    def plant(self, F, u, v, r=0.22):
        self.disc(F, u, v, r * 0.62, (0.62, 0.48, 0.34))
        for k in range(7):
            a = k * 2 * math.pi / 7
            self.disc(F, u + math.cos(a) * r * 0.45, v + math.sin(a) * r * 0.45, r * 0.42,
                      (0.22 + 0.06 * (k % 2), 0.55 + 0.08 * (k % 3), 0.26))
        self.disc(F, u, v, r * 0.30, (0.42, 0.72, 0.36))


def floor(p, P, sc, room, kind):
    """The floor finish of a room: wood planks, tiles or grey bathroom tiles."""
    from PySide6.QtGui import QPen
    from PySide6.QtCore import Qt
    x0, y0, w, d = room["x"], room["y"], room["w"], room["d"]
    a, b = P(x0, y0), P(x0 + w, y0 + d)
    from PySide6.QtCore import QRectF
    rect = QRectF(min(a.x(), b.x()), min(a.y(), b.y()), abs(b.x() - a.x()), abs(b.y() - a.y()))
    base, step, line, planks = {
        "bed": (WOOD, 0.16, (0.70, 0.52, 0.34), True), "study": (WOOD, 0.16, (0.70, 0.52, 0.34), True),
        "bath": (GREY, 0.30, (0.70, 0.72, 0.75), False), "porch": ((0.74, 0.66, 0.56), 0.14, (0.62, 0.54, 0.44), True),
        "store": ((0.86, 0.86, 0.84), 0.40, (0.78, 0.78, 0.76), False),
        "stair": ((0.86, 0.86, 0.86), 0, None, False)}.get(kind, (TILE, 0.60, (0.86, 0.82, 0.76), False))
    p.setPen(Qt.NoPen)
    p.setBrush(_qc(base))
    p.drawRect(rect)
    if not step or step * sc < 2.5:
        return
    p.save()
    p.setClipRect(rect)
    p.setPen(QPen(_qc(line, 170), 0.7))
    s = step * sc
    along_x = w >= d
    if planks or True:
        n = int((rect.height() if along_x else rect.width()) / s) + 1
        for k in range(1, n + 1):
            if along_x:
                yy = rect.top() + k * s
                p.drawLine(int(rect.left()), int(yy), int(rect.right()), int(yy))
            else:
                xx = rect.left() + k * s
                p.drawLine(int(xx), int(rect.top()), int(xx), int(rect.bottom()))
    if planks:                                            # the board ends, staggered
        L = 1.2 * sc
        n = int((rect.height() if along_x else rect.width()) / s) + 1
        for k in range(n):
            off = (k * 0.37 % 1.0) * L
            m = int((rect.width() if along_x else rect.height()) / L) + 2
            for j in range(m):
                if along_x:
                    xx = rect.left() + off + j * L
                    p.drawLine(int(xx), int(rect.top() + k * s), int(xx), int(rect.top() + (k + 1) * s))
                else:
                    yy = rect.top() + off + j * L
                    p.drawLine(int(rect.left() + k * s), int(yy), int(rect.left() + (k + 1) * s), int(yy))
    else:
        m = int((rect.width() if along_x else rect.height()) / s) + 1
        for j in range(1, m + 1):
            if along_x:
                xx = rect.left() + j * s
                p.drawLine(int(xx), int(rect.top()), int(xx), int(rect.bottom()))
            else:
                yy = rect.top() + j * s
                p.drawLine(int(rect.left()), int(yy), int(rect.right()), int(yy))
    p.restore()


def furnish(p, P, sc, room, openings, idx=0):
    """Draw the furniture of one room (see the module notes); returns where its name reads best (plan
    metres) or None for the middle of the room."""
    kind = kind_of(room["name"])
    doors = doors_of(room, openings)
    G = Painter(p, P, sc)
    fn = {"bed": _bed, "living": _living, "dining": _dining, "kitchen": _kitchen, "bath": _bath,
          "porch": _porch, "study": _study, "store": _store, "hall": _hall}.get(kind)
    if fn is not None:
        return fn(G, room, doors, idx)
    return None


def _bed(G, room, doors, idx):
    master = "ใหญ่" in room["name"]
    side = head_side(room, doors, need=1.6)
    F = Frame(room, side)
    bw = 1.8 if master and F.L >= 3.2 else (1.5 if F.L >= 2.7 else 1.1)
    bl = min(2.0, F.D - 0.7)
    if bl < 1.5:
        return
    u0 = (F.L - bw) / 2
    # rug, wardrobe, bed, nightstands with lamps
    G.box(F, u0 - 0.35, 0.6, u0 + bw + 0.35, min(F.D - 0.2, bl + 0.45), (0.80, 0.74, 0.64), None, 0.04)
    if F.D >= bl + 1.25:                                # the wardrobe across the foot wall
        free = _free_span(doors, F, F.L)
        if free:
            a, b = free
            G.box(F, a + 0.05, F.D - 0.62, min(b - 0.05, a + 2.2), F.D - 0.04, (0.66, 0.46, 0.28), (0.45, 0.30, 0.18))
    elif F.L >= bw + 1.6:                               # or along the side
        G.box(F, F.L - 0.62, bl * 0.35, F.L - 0.04, bl * 0.35 + 1.6, (0.66, 0.46, 0.28), (0.45, 0.30, 0.18))
    G.box(F, u0, 0.02, u0 + bw, bl, (0.98, 0.97, 0.95), (0.55, 0.50, 0.45))
    G.box(F, u0 - 0.03, 0.0, u0 + bw + 0.03, 0.12, (0.52, 0.40, 0.30), None, 0.03)      # headboard
    throw = THROWS[idx % len(THROWS)]
    G.box(F, u0 + 0.03, bl * 0.58, u0 + bw - 0.03, bl * 0.90, throw, None, 0.04)
    G.box(F, u0 + 0.03, bl * 0.42, u0 + bw - 0.03, bl * 0.58, (0.96, 0.95, 0.92), (0.82, 0.80, 0.76), 0.04)
    n = 2 if bw >= 1.4 else 1
    pw = (bw - 0.3) / n
    for k in range(n):
        G.box(F, u0 + 0.12 + k * (pw + 0.06), 0.18, u0 + 0.12 + k * (pw + 0.06) + pw - 0.06, 0.48,
              (1.0, 1.0, 1.0), (0.78, 0.76, 0.72), 0.08)
    G.box(F, u0 + bw / 2 - 0.16, 0.42, u0 + bw / 2 + 0.16, 0.62, throw, None, 0.06)    # a cushion
    for uc in (u0 - 0.28, u0 + bw + 0.28):
        if 0.25 < uc < F.L - 0.25:
            G.box(F, uc - 0.23, 0.04, uc + 0.23, 0.44, (0.62, 0.44, 0.27), (0.45, 0.30, 0.18), 0.04)
            G.glow(F, uc, 0.24, 0.32)
            G.disc(F, uc, 0.24, 0.10, (1.0, 0.93, 0.70), (0.80, 0.62, 0.30))
    if F.L - (u0 + bw) > 0.9 and F.D > 2.6:
        G.plant(F, F.L - 0.3, F.D - 0.3 if F.D < bl + 1.25 else bl + 0.2, 0.2)
    top = F.D - 0.62 if F.D >= bl + 1.25 else F.D
    if top - bl >= 0.45:                                 # the name goes at the foot of the bed
        return F.xy(F.L / 2, (bl + top) / 2)
    return F.xy(F.L / 2, bl * 0.72)                      # else on the throw, clear of the pillows


def _free_span(doors, F, L, clear=0.55):
    """The longest stretch of the wall opposite the head wall (v = D) clear of doors."""
    opp = {"back": "front", "front": "back", "left": "right", "right": "left"}[F.side]
    pos = sorted(L - x if F.side in ("back", "right") else x for x in doors.get(opp, []))
    # positions along the opposite wall in the head frame: u runs the other way for back/right
    pos = sorted(pos)
    cuts = [0.0] + [q for x in pos for q in (max(0.0, x - clear), min(L, x + clear))] + [L]
    best = None
    for a, b in zip(cuts[::2], cuts[1::2]):
        if b - a >= 1.0 and (best is None or b - a > best[1] - best[0]):
            best = (a, b)
    return best


def _living(G, room, doors, idx):
    side = head_side(room, doors, prefer=("left", "right", "back", "front"), need=2.0)
    F = Frame(room, side)
    if F.D < 2.4 or F.L < 2.0:
        return
    sw = min(2.4, F.L - 0.7)
    u0 = (F.L - sw) / 2
    G.box(F, u0 - 0.1, 0.55, u0 + sw + 0.1, min(F.D - 0.7, 2.6), (0.74, 0.70, 0.64), None, 0.05)        # rug
    cushion = THROWS[(idx + 2) % len(THROWS)]
    G.box(F, u0, 0.04, u0 + sw, 0.88, (0.93, 0.90, 0.84), (0.62, 0.58, 0.52))                          # sofa
    G.box(F, u0, 0.04, u0 + sw, 0.26, (0.88, 0.84, 0.78), None, 0.05)
    for k in range(3):
        a = u0 + 0.1 + k * (sw - 0.2) / 3
        G.box(F, a + 0.03, 0.28, a + (sw - 0.2) / 3 - 0.03, 0.82, (0.96, 0.94, 0.90), (0.80, 0.76, 0.70), 0.06)
    G.box(F, u0 + 0.15, 0.24, u0 + 0.50, 0.44, cushion, None, 0.06)
    G.box(F, u0 + sw - 0.50, 0.24, u0 + sw - 0.15, 0.44, cushion, None, 0.06)
    if F.L >= sw + 1.2 and F.D >= 2.8:                   # an L return on the open end
        G.box(F, u0 + sw, 0.04, u0 + sw + 0.85, 1.7, (0.93, 0.90, 0.84), (0.62, 0.58, 0.52))
    cv = min(1.55, F.D * 0.48)
    G.box(F, F.L / 2 - 0.5, cv - 0.27, F.L / 2 + 0.5, cv + 0.27, (0.62, 0.44, 0.28), (0.42, 0.28, 0.16))  # table
    G.disc(F, F.L / 2, cv, 0.10, (0.95, 0.95, 0.95))
    G.disc(F, F.L / 2, cv, 0.06, (0.95, 0.55, 0.70))
    # the TV cabinet against the far wall
    tw = min(1.8, F.L - 0.8)
    G.box(F, (F.L - tw) / 2, F.D - 0.42, (F.L + tw) / 2, F.D - 0.04, (0.62, 0.44, 0.28), (0.42, 0.28, 0.16))
    G.box(F, F.L / 2 - tw * 0.36, F.D - 0.16, F.L / 2 + tw * 0.36, F.D - 0.08, (0.08, 0.08, 0.10), None, 0.01)
    G.glow(F, (F.L - tw) / 2 + 0.15, F.D - 0.24, 0.25)
    G.glow(F, (F.L + tw) / 2 - 0.15, F.D - 0.24, 0.25)
    G.plant(F, 0.28, F.D - 0.30, 0.22)
    if F.L > sw + 0.9:
        G.plant(F, F.L - 0.28, 0.30, 0.2)


def _dining(G, room, doors, idx):
    F = Frame(room, head_side(room, doors))
    if F.L < 1.8 or F.D < 1.8:
        return
    tl, tw = min(1.6, F.L - 1.0), 0.85
    cu, cv = F.L / 2, F.D / 2
    G.box(F, cu - tl / 2 - 0.5, cv - tw / 2 - 0.5, cu + tl / 2 + 0.5, cv + tw / 2 + 0.5, (0.80, 0.74, 0.64), None, 0.04)
    n = 3 if tl >= 1.4 else 2
    for k in range(n):
        u = cu - tl / 2 + (k + 0.5) * tl / n
        for s in (-1, 1):
            v = cv + s * (tw / 2 + 0.18)
            G.box(F, u - 0.2, v - 0.17, u + 0.2, v + 0.17, (0.86, 0.78, 0.66), (0.55, 0.45, 0.35), 0.08)
    G.box(F, cu - tl / 2, cv - tw / 2, cu + tl / 2, cv + tw / 2, (0.95, 0.94, 0.92), (0.60, 0.56, 0.50))
    G.disc(F, cu, cv, 0.13, (0.40, 0.66, 0.34))
    G.disc(F, cu, cv, 0.07, (1.0, 1.0, 0.95))
    G.plant(F, 0.3, 0.3, 0.2)


def _kitchen(G, room, doors, idx):
    side = head_side(room, doors, need=1.6)
    F = Frame(room, side)
    if F.L < 1.4 or F.D < 1.4:
        return
    G.box(F, 0.02, 0.02, F.L - 0.02, 0.62, (0.22, 0.22, 0.24), (0.12, 0.12, 0.12), 0.02)   # dark stone top
    fr = 0.7 if F.L >= 2.6 else 0.0
    if fr:
        G.box(F, F.L - 0.72, 0.02, F.L - 0.02, 0.70, (0.82, 0.84, 0.86), (0.50, 0.52, 0.55), 0.03)
        G.box(F, F.L - 0.68, 0.06, F.L - 0.06, 0.36, (0.88, 0.90, 0.92), None, 0.02)
    room_u = F.L - fr
    su = room_u * 0.30
    G.box(F, su - 0.3, 0.12, su + 0.3, 0.50, (0.85, 0.87, 0.90), (0.40, 0.42, 0.45), 0.04)  # sink
    G.box(F, su - 0.24, 0.16, su + 0.24, 0.46, (0.72, 0.75, 0.80), None, 0.03)
    G.disc(F, su, 0.10, 0.03, (0.80, 0.80, 0.82))
    hu = room_u * 0.70
    G.box(F, hu - 0.3, 0.10, hu + 0.3, 0.52, (0.10, 0.10, 0.11), (0.35, 0.35, 0.35), 0.02)  # hob
    for du in (-0.14, 0.14):
        for dv in (0.21, 0.41):
            G.disc(F, hu + du, dv, 0.065, (0.10, 0.10, 0.11), (0.55, 0.55, 0.58), 1.0)
    G.plant(F, 0.16, 0.32, 0.12)
    if F.D >= 2.8 and F.L >= 2.2:                        # a small table for two
        cu, cv = F.L / 2, (0.62 + F.D) / 2 + 0.1
        for s in (-1, 1):
            G.box(F, cu + s * 0.52 - 0.17, cv - 0.17, cu + s * 0.52 + 0.17, cv + 0.17, (0.86, 0.78, 0.66),
                  (0.55, 0.45, 0.35), 0.08)
        G.disc(F, cu, cv, 0.36, (0.96, 0.95, 0.92), (0.60, 0.56, 0.50))
        G.disc(F, cu, cv, 0.07, (0.95, 0.70, 0.30))


def _bath(G, room, doors, idx):
    side = head_side(room, doors, need=1.2)
    F = Frame(room, side)
    if F.L < 1.0 or F.D < 1.0:
        return
    sh = min(0.95, F.L * 0.45, F.D - 0.2)
    if sh >= 0.7:                                        # the glass shower in a corner
        G.box(F, F.L - sh, 0.02, F.L - 0.02, sh, (0.70, 0.80, 0.86), (0.40, 0.56, 0.66), 0.01, 1.2)
        G.disc(F, F.L - sh / 2, sh / 2, 0.07, (0.25, 0.25, 0.28))
        G.disc(F, F.L - sh / 2, sh / 2, 0.03, (0.70, 0.70, 0.72))
    tu = max(0.35, min(F.L - sh - 0.35, F.L * 0.35))
    G.box(F, tu - 0.20, 0.02, tu + 0.20, 0.18, (0.97, 0.97, 0.97), (0.55, 0.55, 0.58), 0.04)   # cistern
    G.p.setBrush(_qc((1.0, 1.0, 1.0)))
    from PySide6.QtGui import QPen
    G.p.setPen(QPen(_qc((0.55, 0.55, 0.58)), 0.8))
    G.p.drawEllipse(G.rect(F, tu - 0.18, 0.16, tu + 0.18, 0.66))
    if F.D >= 1.7:                                       # the basin on the far side
        G.box(F, 0.08, F.D - 0.48, 0.62, F.D - 0.04, (0.98, 0.98, 0.98), (0.55, 0.55, 0.58), 0.06)
        G.p.setBrush(_qc((0.86, 0.90, 0.94)))
        G.p.drawEllipse(G.rect(F, 0.16, F.D - 0.40, 0.54, F.D - 0.12))
    G.plant(F, 0.16, 0.16, 0.11)


def _porch(G, room, doors, idx):
    F = Frame(room, "back")                              # the porch looks out to the front
    if F.L < 1.6 or F.D < 1.2:
        return
    cu, cv = F.L * 0.35, F.D * 0.55
    G.disc(F, cu, cv, 0.26, (0.70, 0.52, 0.32), (0.45, 0.32, 0.20))
    for s in (-1, 1):
        G.box(F, cu + s * 0.58 - 0.24, cv - 0.24, cu + s * 0.58 + 0.24, cv + 0.24, (0.80, 0.66, 0.46),
              (0.48, 0.36, 0.22), 0.10)
        G.box(F, cu + s * 0.58 - 0.16, cv - 0.16, cu + s * 0.58 + 0.16, cv + 0.16, (0.95, 0.93, 0.88), None, 0.08)
    G.plant(F, 0.25, F.D - 0.25, 0.22)
    G.plant(F, F.L - 0.25, F.D - 0.25, 0.22)


def _study(G, room, doors, idx):
    F = Frame(room, head_side(room, doors))
    if F.L < 1.4 or F.D < 1.4:
        return
    dw = min(1.4, F.L - 0.4)
    G.box(F, 0.1, 0.02, 0.1 + dw, 0.62, (0.66, 0.48, 0.30), (0.45, 0.30, 0.18))
    G.box(F, 0.1 + dw / 2 - 0.25, 0.08, 0.1 + dw / 2 + 0.25, 0.14, (0.10, 0.10, 0.12), None, 0.01)
    G.disc(F, 0.1 + dw / 2, 0.85, 0.24, (0.20, 0.20, 0.22))
    G.glow(F, 0.25, 0.25, 0.3)
    if F.L >= 2.4:
        G.box(F, F.L - 0.38, 0.02, F.L - 0.02, min(F.D - 0.2, 1.8), (0.70, 0.52, 0.32), (0.45, 0.30, 0.18), 0.02)
    G.plant(F, F.L - 0.3, F.D - 0.3, 0.2)


def _store(G, room, doors, idx):
    F = Frame(room, head_side(room, doors))
    if F.L < 1.0:
        return
    G.box(F, 0.04, 0.02, F.L - 0.04, 0.45, (0.72, 0.56, 0.38), (0.45, 0.32, 0.20), 0.02)
    n = max(1, int((F.L - 0.2) / 0.45))
    for k in range(n):
        u = 0.12 + k * (F.L - 0.24) / n
        G.box(F, u, 0.08, u + (F.L - 0.24) / n - 0.06, 0.38, (0.90, 0.84, 0.70), (0.60, 0.52, 0.40), 0.02)


def _hall(G, room, doors, idx):
    F = Frame(room, "back" if room["w"] >= room["d"] else "left")
    if F.L >= 2.0 and F.D >= 1.0:
        G.box(F, 0.5, F.D * 0.30, F.L - 0.5, F.D * 0.70, (0.78, 0.70, 0.60), None, 0.05)       # a runner
    G.plant(F, 0.22, 0.22, 0.16)


def flowers(p, P, sc, x0, x1, y, walk):
    """A flower bed along the front of the house, broken by the walk at ``walk`` (x, half width)."""
    from PySide6.QtCore import Qt
    import random
    rnd = random.Random(int(x0 * 100 + x1 * 10))
    p.setPen(Qt.NoPen)
    for xa, xb in ((x0 - 0.6, walk[0] - walk[1] - 0.2), (walk[0] + walk[1] + 0.2, x1 + 0.6)):
        if xb - xa < 0.4:
            continue
        n = int((xb - xa) / 0.32)
        for k in range(n + 1):
            x = xa + k * (xb - xa) / max(n, 1)
            c = P(x, y)
            p.setBrush(_qc((0.20 + rnd.random() * 0.08, 0.50 + rnd.random() * 0.12, 0.24)))
            p.drawEllipse(c, 0.22 * sc, 0.20 * sc)
            for j in range(3):
                col = rnd.choice([(0.95, 0.45, 0.62), (1.0, 1.0, 1.0), (0.98, 0.30, 0.40), (1.0, 0.85, 0.40)])
                p.setBrush(_qc(col))
                p.drawEllipse(P(x + rnd.uniform(-0.13, 0.13), y + rnd.uniform(-0.12, 0.12)), 0.05 * sc, 0.05 * sc)


def walls(p, P, sc, rooms, openings, floor_col):
    """Thick dark walls round every room (light rails round the porch), the doors as a gap with the
    leaf and its swing, the windows as a pale pane in the wall."""
    from PySide6.QtCore import QRectF, QPointF, Qt
    from PySide6.QtGui import QPen
    t = max(2.5, 0.16 * sc)
    for r in rooms:
        a, b = P(r["x"], r["y"]), P(r["x"] + r["w"], r["y"] + r["d"])
        rect = QRectF(min(a.x(), b.x()), min(a.y(), b.y()), abs(b.x() - a.x()), abs(b.y() - a.y()))
        p.setBrush(Qt.NoBrush)
        if kind_of(r["name"]) == "porch":
            p.setPen(QPen(_qc((0.55, 0.50, 0.45)), max(1.2, 0.05 * sc)))
        else:
            p.setPen(QPen(_qc(WALL), t, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.drawRect(rect)
    from core import wanic_catalog as CAT
    for o in openings or []:
        w = float((CAT.OPENING_TYPES.get(o.get("style")) or {}).get("w") or 0.9)
        horiz = any(abs(o["y"] - yy) < 1e-6 and r["x"] - 1e-6 <= o["x"] <= r["x"] + r["w"] + 1e-6
                    for r in rooms for yy in (r["y"], r["y"] + r["d"]))
        x, y = o["x"], o["y"]
        a = P(x - w / 2, y) if horiz else P(x, y - w / 2)
        b = P(x + w / 2, y) if horiz else P(x, y + w / 2)
        if o["type"] == "door":
            p.setPen(QPen(_qc(floor_col), t + 1, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(a, b)
            # the leaf, open 90°, hinged at a, and its swing
            L = w * sc
            if horiz:
                tip = QPointF(a.x(), a.y() - L)
            else:
                tip = QPointF(a.x() + L, a.y())
            p.setPen(QPen(_qc((0.62, 0.40, 0.20)), max(2.0, 0.06 * sc), Qt.SolidLine, Qt.FlatCap))
            p.drawLine(a, tip)
            p.setPen(QPen(_qc((0.45, 0.45, 0.45), 160), 0.7, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            box = QRectF(a.x() - L, a.y() - L, 2 * L, 2 * L)
            if horiz:
                p.drawArc(box, 0 * 16, 90 * 16)
            else:
                p.drawArc(box, 0 * 16, -90 * 16)
        else:
            p.setPen(QPen(_qc((0.92, 0.96, 1.0)), t - 0.5, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(a, b)
            p.setPen(QPen(_qc((0.35, 0.60, 0.85)), 1.0))
            p.drawLine(a, b)
