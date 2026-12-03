"""หาสัญลักษณ์เดียวกันทั้งแบบ (owner, 3 Dec — item 2 of the PDF import: «อ่านสัญลักษณ์อัตโนมัติ»).

A CAD drawing repeats a symbol — a lamp, a socket, a WC, a basin — as one block copied about, so every copy
is the same set of line pieces, moved and turned. One copy pointed at (the item placed on it in the import
dialog) is the template: the line pieces round that point. Every other place on a page where the same pieces
lie, at any rotation, is found:

* each piece is a straight line (a curve is taken as its chord and the two halves' chords);
* the template's rarest piece (by length) is the anchor; every page piece of that length is a candidate, both
  ways round — the turn and shift that lay the anchor on it are tried on the whole template;
* a place is taken when nearly every template piece has a page piece on it (ends within a tolerance).

Works on what the page draws, whatever the CAD program — outlined text and pieces broken into short strokes
included (the template is broken the same way as its copies).
"""
from __future__ import annotations

import math
from collections import defaultdict

TOL = 0.6               # points (≈ 0.2 mm on paper): ends this close are the same
MIN_SEG = 0.8           # pieces shorter than this (points) are ignored: hatching dots, arrow tips


def page_segments(path: str, index: int) -> list:
    """Every straight piece of the page in shown-page points (y down, a rotated page turned upright):
    [(x0, y0, x1, y1)]."""
    import pymupdf
    out = []
    with pymupdf.open(path) as doc:
        pg = doc[index]
        M = pg.rotation_matrix
        for d in pg.get_drawings():
            for it in d.get("items") or []:
                op = it[0]
                if op == "l":
                    a, b = it[1] * M, it[2] * M
                    out.append((a.x, a.y, b.x, b.y))
                elif op == "c":
                    p0, p1, p2, p3 = (q * M for q in it[1:5])
                    mx = (p0.x + 3 * p1.x + 3 * p2.x + p3.x) / 8.0      # the curve's middle (t = ½)
                    my = (p0.y + 3 * p1.y + 3 * p2.y + p3.y) / 8.0
                    out += [(p0.x, p0.y, mx, my), (mx, my, p3.x, p3.y)]
                elif op == "re":
                    r = it[1] * M
                    out += [(r.x0, r.y0, r.x1, r.y0), (r.x1, r.y0, r.x1, r.y1), (r.x1, r.y1, r.x0, r.y1),
                            (r.x0, r.y1, r.x0, r.y0)]
                elif op == "qu":
                    q = it[1] * M
                    out += [(q.ul.x, q.ul.y, q.ur.x, q.ur.y), (q.ur.x, q.ur.y, q.lr.x, q.lr.y),
                            (q.lr.x, q.lr.y, q.ll.x, q.ll.y), (q.ll.x, q.ll.y, q.ul.x, q.ul.y)]
    return [s for s in out if math.hypot(s[2] - s[0], s[3] - s[1]) >= MIN_SEG]


class Index:
    """The page's pieces hashed by their midpoints, for "is there a piece here" in constant time."""

    def __init__(self, segs, cell=6.0):
        self.segs = segs
        self.cell = cell
        self.grid = defaultdict(list)
        self.by_len = defaultdict(list)
        for i, (x0, y0, x1, y1) in enumerate(segs):
            self.grid[(int((x0 + x1) / 2 // cell), int((y0 + y1) / 2 // cell))].append(i)
            self.by_len[round(math.hypot(x1 - x0, y1 - y0) * 2) / 2].append(i)

    def near(self, x, y):
        cx, cy = int(x // self.cell), int(y // self.cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                yield from self.grid.get((cx + dx, cy + dy), ())

    def has(self, x0, y0, x1, y1, tol=TOL) -> bool:
        for i in self.near((x0 + x1) / 2, (y0 + y1) / 2):
            a0, b0, a1, b1 = self.segs[i]
            if (abs(a0 - x0) <= tol and abs(b0 - y0) <= tol and abs(a1 - x1) <= tol and abs(b1 - y1) <= tol) or \
                    (abs(a0 - x1) <= tol and abs(b0 - y1) <= tol and abs(a1 - x0) <= tol and abs(b1 - y0) <= tol):
                return True
        return False

    def of_length(self, L, tol=TOL):
        out = []
        k = round(L * 2) / 2
        step = 0.5
        v = k - math.ceil(tol / step) * step
        while v <= k + tol + 1e-9:
            out += self.by_len.get(round(v * 2) / 2, [])
            v += step
        return out


def template(idx: Index, x, y, radius) -> list:
    """The pieces lying wholly within ``radius`` of (x, y), relative to it."""
    out = []
    for i, (x0, y0, x1, y1) in enumerate(idx.segs):
        if math.hypot(x0 - x, y0 - y) <= radius and math.hypot(x1 - x, y1 - y) <= radius:
            out.append((x0 - x, y0 - y, x1 - x, y1 - y))
    return out


def find_like(idx: Index, tpl: list, min_match=0.9, tol=TOL, limit=500) -> list:
    """Every place the template's pieces lie on the page: [(x, y, turn radians)] — (x, y) the template's
    point at each copy (the point given included)."""
    if len(tpl) < 3:
        return []
    lens = [math.hypot(s[2] - s[0], s[3] - s[1]) for s in tpl]
    # the anchor: the longest of the rarest lengths (fewest page pieces of that length)
    order = sorted(range(len(tpl)), key=lambda i: (len(idx.of_length(lens[i], tol)), -lens[i]))
    ai = order[0]
    ax0, ay0, ax1, ay1 = tpl[ai]
    aang = math.atan2(ay1 - ay0, ax1 - ax0)
    need = math.ceil(min_match * len(tpl))
    found = []
    for j in idx.of_length(lens[ai], tol):
        bx0, by0, bx1, by1 = idx.segs[j]
        for (cx0, cy0, cx1, cy1) in ((bx0, by0, bx1, by1), (bx1, by1, bx0, by0)):
            th = math.atan2(cy1 - cy0, cx1 - cx0) - aang
            c, s_ = math.cos(th), math.sin(th)
            # translation so the anchor's start goes to the candidate's start
            tx = cx0 - (ax0 * c - ay0 * s_)
            ty = cy0 - (ax0 * s_ + ay0 * c)
            hit = 0
            miss = 0
            for (x0, y0, x1, y1) in tpl:
                X0, Y0 = x0 * c - y0 * s_ + tx, x0 * s_ + y0 * c + ty
                X1, Y1 = x1 * c - y1 * s_ + tx, x1 * s_ + y1 * c + ty
                if idx.has(X0, Y0, X1, Y1, tol):
                    hit += 1
                else:
                    miss += 1
                    if miss > len(tpl) - need:
                        break
            if hit >= need:
                if all(math.hypot(tx - f[0], ty - f[1]) > 2 * tol + 1.0 for f in found):
                    found.append((tx, ty, (th + math.pi) % (2 * math.pi) - math.pi))
            if len(found) >= limit:
                return found
    return found
