# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — "WANIC ออกแบบถนน": survey points to sections and volumes.
"""Road design from a survey, headless (no Qt): the engine behind the
«WANIC ออกแบบถนน» panel.

1. :func:`parse_points` reads the total-station / GPS file
   (``P,N,E,Z,D`` and its variants; N against E told apart by size, the
   way a Thai UTM file is written: N 1 600 000, E 700 000).
2. :func:`centerline_from_codes` orders the shots coded ``CL`` into the
   axis (the code RoadOne's section survey uses, ``93.445:CL>21``).
3. :func:`analyse` builds the TIN, samples the profile, the cross sections
   and the earthworks with the CAD's road engine (:mod:`core.road`), over a
   grade line of PVIs with vertical curves and a crowned template.
4. :func:`terrain_mesh` / :func:`corridor_mesh` give the ground and the
   finished road as triangles for the 3D model, :func:`earthworks_csv`
   and :func:`dxf_document` the table and the drawings.

Coordinates stay in metres; the 3D model is placed relative to
:attr:`Analysis.origin` (UTM millions do not survive float32 vertices).
"""
from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field
from typing import Optional

from core.road import alignment as A
from core.road import profile as P
from core.road import tin as T

Point = tuple[float, float]
ORDERS = ("auto", "PNEZD", "PENZD", "NEZD", "ENZD")
CL_CODES = ("CL", "C/L", "C.L.", "CEN", "CENTER", "CENTRE", "ศก")


@dataclass
class Shot:
    name: str
    e: float
    n: float
    z: float
    code: str = ""
    swapped: bool = False           # read N,E and turned round by the importer


# -- 1. the survey file ------------------------------------------------------------------

def _num(cell: str) -> Optional[float]:
    try:
        return float(cell.strip().replace(",", "."))
    except ValueError:
        return None


def _cells(line: str) -> list[str]:
    if ";" in line:
        return [c.strip() for c in next(csv.reader(io.StringIO(line), delimiter=";"))]
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    if "," in line:
        return [c.strip() for c in next(csv.reader(io.StringIO(line)))]
    return line.split()


def _digits(v: float) -> int:
    return len(str(int(abs(v)))) if abs(v) >= 1 else 1


_HEAD = {"P": ("P", "PT", "POINT", "NAME", "NO", "ID", "จุด", "ชื่อ"),
         "N": ("N", "NORTH", "NORTHING", "Y", "เหนือ"),
         "E": ("E", "EAST", "EASTING", "X", "ตะวันออก"),
         "Z": ("Z", "H", "ELEV", "ELEVATION", "RL", "ระดับ"),
         "D": ("D", "CODE", "DESC", "DESCRIPTION", "รหัส")}
#: UTM eastings stay inside 160,000–840,000 m; a bigger number is a northing
E_MAX = 840000.0


def header_order(cells: list[str]):
    """The order a header row names (``P,N,E,Z,D``, ``Point,Easting,…``),
    None when it is not a header of one of :data:`ORDERS`."""
    out = ""
    for c in cells:
        t = c.strip().strip('"').upper()
        key = next((k for k, names in _HEAD.items() if t in names), None)
        if key is None or key in out:
            return None
        out += key
    if out in ORDERS:
        return out
    return out + "D" if out + "D" in ORDERS else None


def _which_first(a: float, b: float) -> str:
    """"EN" when ``a`` is the easting and ``b`` the northing, else "NE":
    the longer number is the northing; at equal length (southern Thailand,
    N under 1,000,000) a number over 840,000 can only be the northing, and
    otherwise the larger one is."""
    if _digits(b) != _digits(a):
        return "EN" if _digits(b) > _digits(a) else "NE"
    if (b > E_MAX) != (a > E_MAX):
        return "EN" if b > E_MAX else "NE"
    return "EN" if b > a else "NE"


def sniff_order(rows: list[list[str]]) -> str:
    """The column order: a header row's when it names the columns, else
    from the first data row — a name first or not, and which coordinate
    is the northing (:func:`_which_first`)."""
    for cells in rows[:3]:
        if all(_num(c) is None for c in cells[:3]):
            h = header_order(cells)
            if h:
                return h
    for cells in rows:
        nums = [_num(c) for c in cells]
        if len(cells) >= 4 and all(v is not None for v in nums[1:4]):
            # a point number is short and whole; a coordinate first is not
            name_first = nums[0] is None or ("." not in cells[0] and abs(nums[0]) < 100000) \
                or (len(cells) >= 5 and nums[3] is not None)
            if name_first:
                return "PENZD" if _which_first(nums[1], nums[2]) == "EN" else "PNEZD"
        if len(cells) >= 3 and all(v is not None for v in nums[:3]):
            return "ENZD" if _which_first(nums[0], nums[1]) == "EN" else "NEZD"
    return "PNEZD"


def parse_points(text: str, order: str = "auto") -> list[Shot]:
    """The shots of a points file. Header and comment rows are skipped;
    ``order`` is one of :data:`ORDERS`. Raises ValueError when nothing
    reads, so a wrong file says so instead of importing nothing."""
    rows = []
    for raw in text.splitlines():
        line = raw.strip().lstrip("﻿")
        if line and not line.startswith(("#", "//")):
            rows.append(_cells(line))
    if order == "auto":
        order = sniff_order(rows)
    if order not in ORDERS:
        raise ValueError(f"unknown column order {order}")
    idx = {c: i for i, c in enumerate(order)}
    out: list[Shot] = []
    auto = 1
    for cells in rows:
        need = max(idx["N"], idx["E"], idx["Z"]) + 1
        if len(cells) < need:
            continue
        n, e, z = (_num(cells[idx[k]]) for k in "NEZ")
        if n is None or e is None or z is None:
            continue
        name = cells[idx["P"]] if "P" in idx else str(auto)
        code = cells[idx["D"]] if "D" in idx and len(cells) > idx["D"] else ""
        out.append(Shot(name, e, n, z, code.strip()))
        auto += 1
    if not out:
        raise ValueError("ไม่พบจุดในไฟล์ (ตรวจลำดับคอลัมน์ P,N,E,Z,D)")
    return fix_swapped(out)


def fix_swapped(shots: list[Shot], factor: float = 20.0) -> list[Shot]:
    """Turn round the rows written N,E in a file that is otherwise E,N (or
    the other way): GNSS/RTK exports often join two jobs with different
    column orders, and those shots land hundreds of kilometres away — on
    Google Earth the work then seems to be somewhere else.

    A shot is swapped when (n, e) lies near the bulk of the survey (the
    median) and (e, n) does not — by ``factor`` times the survey's spread.
    Flagged with ``Shot.swapped`` so the panel can say how many."""
    if len(shots) < 3:
        return shots
    me = sorted(s.e for s in shots)[len(shots) // 2]
    mn = sorted(s.n for s in shots)[len(shots) // 2]
    # A UTM easting is always 100 000–900 000 m (every zone): when the bulk
    # of the file has its "E" outside that and its "N" inside, the bulk is
    # the swapped part and the reference turns round.
    if not 100000 <= me <= 900000 and 100000 <= mn <= 900000:
        me, mn = mn, me

    def d(e, n):
        return math.hypot(e - me, n - mn)
    near = sorted(min(d(s.e, s.n), d(s.n, s.e)) for s in shots)
    spread = max(near[int(len(near) * 0.5)], 50.0)
    for s in shots:
        here, turned = d(s.e, s.n), d(s.n, s.e)
        if here > spread * factor and turned < spread * 3:
            s.e, s.n, s.swapped = s.n, s.e, True
    return shots


def duplicate_names(shots: list[Shot]) -> list[str]:
    """Point names used by more than one shot (two jobs joined)."""
    seen, dup = set(), []
    for s in shots:
        if s.name in seen and s.name not in dup:
            dup.append(s.name)
        seen.add(s.name)
    return dup


# -- 2. the axis -----------------------------------------------------------------------------

def is_cl(code: str, codes=CL_CODES) -> bool:
    """A centreline shot: the description is a CL code (``CL``, ``CL12``,
    ``CL-3``) or **starts** with one followed by more words — field books
    write ``CL STA 0+020`` or ``CL PC STA 0+220``."""
    c = code.strip().upper()
    first = c.split()[0] if c.split() else ""

    def hit(t):
        return any(t == k.upper() or re.match(rf"^{re.escape(k.upper())}[\s\-_]*\d*$", t)
                   for k in codes)
    return hit(c) or hit(first)


def _name_key(name: str):
    m = re.search(r"\d+", name)
    return int(m.group()) if m else None


def centerline_from_codes(shots: list[Shot], codes=CL_CODES) -> list[Point]:
    """The axis through the shots coded centreline, in survey order: by
    point number when every one is numbered and that order runs along
    the road, otherwise a nearest-neighbour chain from the shot farthest
    from the others' centre (one end of the road)."""
    cl = [s for s in shots if is_cl(s.code, codes)]
    if len(cl) < 2:
        return []
    keys = [_name_key(s.name) for s in cl]
    pts: list[Point]
    if all(k is not None for k in keys):
        by_number = [(s.e, s.n) for _k, s in sorted(zip(keys, cl), key=lambda t: t[0])]
    else:
        by_number = None
    # the chain: start at an end, always the nearest unused shot next
    rest = [(s.e, s.n) for s in cl]
    cx = sum(p[0] for p in rest) / len(rest)
    cy = sum(p[1] for p in rest) / len(rest)
    start = max(rest, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)
    chain = [start]
    rest.remove(start)
    while rest:
        last = chain[-1]
        nxt = min(rest, key=lambda p: (p[0] - last[0]) ** 2 + (p[1] - last[1]) ** 2)
        chain.append(nxt)
        rest.remove(nxt)
    pts = chain
    if by_number is not None and A.polyline_length(by_number) <= A.polyline_length(chain) * 1.05:
        pts = by_number
    # one shot per position
    clean: list[Point] = []
    for p in pts:
        if not clean or math.dist(p, clean[-1]) > 1e-6:
            clean.append(p)
    return clean



# -- 2a'. one start, several ends: the road network along the original pins --------------
# owner, 7 Dec: «จะต้องเริ่มจากจุดวงกลม มีเริ่มต้น และสิ้นสุด … วงกลมอยู่ 3 จุด หมายถึง มีจุดเริ่มต้น 1 จุด และ
# สิ้นสุด 2 จุด ไล่ไปตามเส้นทางเดิม โดยยึดค่าพิกัดที่ได้มา … สามารถเพิ่มค่าพิกัดได้ ให้อ้างอิงจากหมุดเดิม»

_START_RE = re.compile(r"(START|BEGIN|BOP|POB|SOP|BOR|เริ่ม)", re.I)


@dataclass
class RoadNetwork:
    main: list                     # the main axis, start -> the farthest end
    branches: list                 # [axis] each from its junction pin on the main line to its end
    start: Optional[Point] = None
    ends: list = field(default_factory=list)
    junctions: list = field(default_factory=list)   # (point, station on the main line)
    added: list = field(default_factory=list)       # (name, point, from_pin) pins added on the line

    @property
    def axes(self) -> list:
        return [self.main] + list(self.branches)


def _mst(pts: list) -> list:
    """Prim's minimum spanning tree over the pins: the adjacency lists. The
    road runs pin to nearest pin, so the tree is the surveyed line."""
    n = len(pts)
    adj = [[] for _ in range(n)]
    best = [math.inf] * n
    frm = [-1] * n
    used = [False] * n
    best[0] = 0.0
    for _ in range(n):
        u = min((i for i in range(n) if not used[i]), key=lambda i: best[i])
        used[u] = True
        if frm[u] >= 0:
            adj[u].append(frm[u])
            adj[frm[u]].append(u)
        for v in range(n):
            if not used[v]:
                d = math.dist(pts[u], pts[v])
                if d < best[v]:
                    best[v], frm[v] = d, u
    return adj


def _untangle(adj: list, pts: list) -> list:
    """No zigzag through a pin beside the line: a pin whose two tree neighbours lie at an acute angle from
    it and near each other (the first pin of a branch, shot between two pins of the main line) is not
    on the line -- the neighbours are joined directly and the pin hangs off the nearer one."""
    for _ in range(len(pts)):
        changed = False
        for v in range(len(pts)):
            nb = adj[v]
            for i in range(len(nb)):
                for j in range(i + 1, len(nb)):
                    a, b = nb[i], nb[j]
                    va = (pts[a][0] - pts[v][0], pts[a][1] - pts[v][1])
                    vb = (pts[b][0] - pts[v][0], pts[b][1] - pts[v][1])
                    da, db = math.hypot(*va), math.hypot(*vb)
                    if da < 1e-9 or db < 1e-9:
                        continue
                    cos = (va[0] * vb[0] + va[1] * vb[1]) / (da * db)
                    if cos > 0.0 and math.dist(pts[a], pts[b]) <= 1.5 * max(da, db):
                        far, near = (b, a) if db >= da else (a, b)
                        adj[v].remove(far)
                        adj[far].remove(v)
                        adj[near].append(far)
                        adj[far].append(near)
                        changed = True
                        break
                if changed:
                    break
            if changed:
                break
        if not changed:
            break
    return adj


def _tree_path(adj: list, pts: list, a: int):
    """Distances along the tree from pin ``a`` and the parent of each pin."""
    dist = {a: 0.0}
    par = {a: -1}
    stack = [a]
    while stack:
        u = stack.pop()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + math.dist(pts[u], pts[v])
                par[v] = u
                stack.append(v)
    return dist, par


def _walk(par: dict, b: int) -> list:
    out = [b]
    while par[out[-1]] >= 0:
        out.append(par[out[-1]])
    return out[::-1]


def road_network(shots: list[Shot], codes=CL_CODES, min_branch: float = 15.0) -> RoadNetwork:
    """The centreline pins as a road with one start and one or more ends.

    The pins are joined pin to nearest pin (a minimum spanning tree), so the
    line follows the survey and never jumps across. Its leaves are the ends
    of the road (the circles on the owner's sketch): the start is the pin
    coded START/BOP/POB/SOP when there is one, else the lowest-numbered
    leaf, else the leaf farthest from the centre. The main line runs from
    the start along the pins, at every fork the way that turns least (the
    through road), to its end; every other end longer
    than ``min_branch`` is a branch, starting at the pin where it leaves the
    main line. Where that pin is not on the main line's own pins (a branch
    leaving between two main pins), a pin is added on the main line,
    square to the branch's first pin, and named after the two pins it lies
    between -- referenced to the original pins, as the owner asked. Shorter
    spurs (a stray shot beside the road) stay out. With two ends it is the
    one road of ``centerline_from_codes``."""
    cl = [s for s in shots if is_cl(s.code, codes)]
    single = centerline_from_codes(shots, codes)
    if len(cl) < 4:
        return RoadNetwork(single, [], single[0] if single else None, single[-1:] if single else [])
    pts, names, seen = [], [], set()
    for s in cl:
        k = (round(s.e, 6), round(s.n, 6))
        if k not in seen:
            seen.add(k)
            pts.append((s.e, s.n))
            names.append(s)
    adj = _untangle(_mst(pts), pts)
    leaves = [i for i in range(len(pts)) if len(adj[i]) == 1]
    if len(leaves) <= 2:
        return RoadNetwork(single, [], single[0] if single else None, single[-1:] if single else [])
    flagged = [i for i in leaves if _START_RE.search(names[i].code or "") or _START_RE.search(names[i].name or "")]
    keys = {i: _name_key(names[i].name) for i in leaves}
    if flagged:
        start = flagged[0]
    elif all(keys[i] is not None for i in leaves):
        start = min(leaves, key=lambda i: keys[i])
    else:
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        start = max(leaves, key=lambda i: math.dist(pts[i], (cx, cy)))
    dist, par = _tree_path(adj, pts, start)
    # the main line: from the start, at every fork the way that turns least (the through road; a branch
    # leaves it at an angle) -- the one with the farther end when two turn alike within 10°
    main_idx = [start]
    while True:
        u = main_idx[-1]
        nxt = [v for v in adj[u] if v not in main_idx]
        if not nxt:
            break
        if len(nxt) > 1 and len(main_idx) >= 2:
            p0 = pts[main_idx[-2]]

            def turn(v):
                a1 = math.atan2(pts[u][1] - p0[1], pts[u][0] - p0[0])
                a2 = math.atan2(pts[v][1] - pts[u][1], pts[v][0] - pts[u][0])
                return abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)

            def reach(v):
                sub, _p = _tree_path([[w for w in adj[i] if w != u] for i in range(len(adj))], pts, v)
                return max(sub.values())
            nxt.sort(key=lambda v: (round(math.degrees(turn(v)) / 10.0), -reach(v)))
        main_idx.append(nxt[0])
    far = main_idx[-1]
    on_main = set(main_idx)
    branches, ends, junctions, added = [], [pts[far]], [], []
    main = [pts[i] for i in main_idx]
    for leaf in sorted((i for i in leaves if i not in (start, far)), key=lambda i: -dist[i]):
        path = _walk(par, leaf)                   # start ... junction ... leaf
        j = max(k for k, i in enumerate(path) if i in on_main)
        idx = path[j:]
        length = sum(math.dist(pts[a], pts[b]) for a, b in zip(idx, idx[1:]))
        if length < min_branch:
            continue
        jpin = pts[idx[0]]
        branch = [pts[i] for i in idx]
        # the branch leaves the main line where its first pin squares onto it
        # (between two main pins) -- a pin added there, unless that is the pin itself
        p1 = branch[1]
        mi = main.index(jpin)
        best = None
        for a, b in zip(main[max(0, mi - 1):mi + 1], main[max(0, mi - 1) + 1:mi + 2]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            if L2 < 1e-12:
                continue
            t = ((p1[0] - a[0]) * dx + (p1[1] - a[1]) * dy) / L2
            if 0.05 < t < 0.95:
                q = (a[0] + t * dx, a[1] + t * dy)
                d = math.dist(q, p1)
                if best is None or d < best[0]:
                    best = (d, q, a, b)
        if best is not None and best[0] < math.dist(jpin, p1) - 0.5:
            _d, q, a, b = best
            ins = main.index(b)
            main.insert(ins, q)
            na = names[pts.index(a)].name
            nb = names[pts.index(b)].name
            added.append((f"J{len(added) + 1} ({na}–{nb})", q, (na, nb)))
            branch[0] = q
            jpin = q
        branches.append(branch)
        ends.append(branch[-1])
        junctions.append(jpin)
    # stations of the junctions on the main line (as it now stands, with added pins)
    js = []
    for q in junctions:
        s = 0.0
        for a, b in zip(main, main[1:]):
            if a == q:
                break
            s += math.dist(a, b)
        js.append((q, round(s, 3)))
    return RoadNetwork(main, branches, pts[start], ends, js, added)

# -- 2b. the axis from the PI stakes ------------------------------------------------------

_PI_RE = re.compile(r"^PI[-_.]?(\d*)(?:[-_.]?([ERT])[=:]?(\d+(?:\.\d+)?))?$")
_END_RE = re.compile(r"^(POT|POB|POE|BOP|EOP|BOC|EOC|SOP)[-_.]?\d*$")


def pi_code(code: str):
    """``("PI", key, value)`` for a PI stake -- ``PI``, ``PI12``,
    ``PIE=1.09`` (the external distance E staked in the field),
    ``PIR=500`` (the radius), ``PIT=40`` (the tangent) -- or
    ``("POT", None, None)`` for a point on tangent that starts or ends
    the line (``POT``, ``BOP``, ``EOP``); None for any other shot."""
    c = re.sub(r"\s+", "", code.strip().upper())
    first = code.strip().upper().split()[0] if code.strip() else ""
    for t in (c, first):
        m = _PI_RE.match(t)
        if m:
            return ("PI", m.group(2), float(m.group(3)) if m.group(3) else None)
        if _END_RE.match(t):
            return ("POT", None, None)
    return None


@dataclass
class PiStake:
    name: str
    e: float
    n: float
    kind: str = "PI"                # PI or POT
    radius: Optional[float] = None  # given in the field (PIR=) or chosen
    external: Optional[float] = None
    tangent: Optional[float] = None
    source: str = ""                # where the radius came from


@dataclass
class PiAlignment:
    axis: list
    curves: list                    # A.HorizontalCurve, one per PI
    stakes: list                    # PiStake, the radii resolved
    notes: list = field(default_factory=list)


def pi_stakes(shots: list[Shot]) -> list[PiStake]:
    """The PI and POT stakes in the order of their point numbers (the
    order they were staked along the road), or as surveyed."""
    out = []
    for s in shots:
        k = pi_code(s.code)
        if not k:
            continue
        kind, key, val = k
        out.append(PiStake(s.name, s.e, s.n, kind,
                           radius=val if key == "R" else None,
                           external=val if key == "E" else None,
                           tangent=val if key == "T" else None))
    keys = [_name_key(p.name) for p in out]
    if out and all(k is not None for k in keys):
        out = [p for _k, p in sorted(zip(keys, out), key=lambda t: t[0])]
    clean = []
    for p in out:
        if not clean or math.hypot(p.e - clean[-1].e, p.n - clean[-1].n) > 0.01:
            clean.append(p)
    return clean


def _unit(dx, dy):
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 0 else (0.0, 0.0)


def _turn(a, b, c) -> float:
    """The deflection at ``b``, degrees, + to the right."""
    h0 = math.atan2(b[1] - a[1], b[0] - a[0])
    h1 = math.atan2(c[1] - b[1], c[0] - b[0])
    return -math.degrees((h1 - h0 + math.pi) % (2 * math.pi) - math.pi)


def _local_offset(q, a, b, c, radius: float) -> float:
    """Distance of ``q`` from tangent a-b, the curve of ``radius`` at b,
    tangent b-c."""
    u0 = _unit(b[0] - a[0], b[1] - a[1])
    u1 = _unit(c[0] - b[0], c[1] - b[1])

    def to_line(p, u):
        return abs((q[0] - p[0]) * u[1] - (q[1] - p[1]) * u[0])
    half = math.radians(abs(_turn(a, b, c))) / 2.0
    if radius <= 0 or half < 1e-9:
        # the nearer tangent, on its own side of the bisector
        before = (q[0] - b[0]) * (u0[0] + u1[0]) + (q[1] - b[1]) * (u0[1] + u1[1]) < 0
        return to_line(b, u0) if before else to_line(b, u1)
    t = radius * math.tan(half)
    pc = (b[0] - u0[0] * t, b[1] - u0[1] * t)
    pt = (b[0] + u1[0] * t, b[1] + u1[1] * t)
    if (q[0] - pc[0]) * u0[0] + (q[1] - pc[1]) * u0[1] < 0:
        return to_line(pc, u0)
    if (q[0] - pt[0]) * u1[0] + (q[1] - pt[1]) * u1[1] > 0:
        return to_line(pt, u1)
    w = _unit(u1[0] - u0[0], u1[1] - u0[1])
    cen = (b[0] + w[0] * radius / math.cos(half), b[1] + w[1] * radius / math.cos(half))
    return abs(math.hypot(q[0] - cen[0], q[1] - cen[1]) - radius)


def nice_radius(r: float) -> float:
    """A radius the way a designer writes it: to 1 m under 100, 5 m under
    1 000, 10 m above."""
    if r <= 0:
        return 0.0
    step = 1.0 if r < 100 else 5.0 if r < 1000 else 10.0
    return max(step, round(r / step) * step)


def fit_radius(a, b, c, cl: list, t_max: float) -> tuple:
    """The radius at PI ``b`` that the centreline shots ``cl`` follow
    best (least squares over tangent-curve-tangent), with its RMS; 0 is
    an angle point. Only shots near this PI (half way to the next PIs)
    count; fewer than three, and the PI stays an angle point."""
    reach = min(math.dist(a, b), math.dist(b, c)) * 0.5
    near = [q for q in cl if math.dist(q, b) <= max(reach, 1.0)
            and min(_local_offset(q, a, b, c, 0.0), 99.0) < 15.0]
    if len(near) < 3:
        return 0.0, None
    half = math.radians(abs(_turn(a, b, c))) / 2.0
    cands = [0.0] + [10.0 * 1.04 ** k for k in range(0, 200)]
    if half > 1e-9:
        cands = [r for r in cands if r * math.tan(half) <= t_max]
    best = (math.inf, 0.0)
    for r in cands:
        rms = math.sqrt(sum(_local_offset(q, a, b, c, r) ** 2 for q in near) / len(near))
        if rms < best[0] - 1e-6:
            best = (rms, r)

    def rms_of(r):
        return math.sqrt(sum(_local_offset(q, a, b, c, r) ** 2 for q in near) / len(near))
    if best[1] > 0:
        # จ35: the 4 % steps are coarse on a large radius — refine between
        # the neighbouring steps, then the designer's round figure nearest
        lo, hi = best[1] / 1.04, best[1] * 1.04
        if half > 1e-9:
            hi = min(hi, t_max / math.tan(half))
        for _ in range(40):
            m1, m2 = lo + (hi - lo) * 0.382, lo + (hi - lo) * 0.618
            if rms_of(m1) <= rms_of(m2):
                hi = m2
            else:
                lo = m1
        r = (lo + hi) / 2
        cands = {nice_radius(r)}
        step = 1.0 if r < 100 else 5.0 if r < 1000 else 10.0
        cands |= {nice_radius(r) - step, nice_radius(r) + step}
        if half > 1e-9:
            cands = {x for x in cands if x > 0 and x * math.tan(half) <= t_max} or {nice_radius(r)}
        rr = min(cands, key=rms_of)
        return rr, rms_of(rr)
    return nice_radius(best[1]), best[0]


def alignment_from_pis(stakes: list[PiStake], cl: Optional[list] = None,
                       step: float = 1.0) -> PiAlignment:
    """The designed axis through the field PI stakes: tangents between
    them and a circular curve at each PI, its radius from the field (R,
    or the external distance E or tangent T staked at the PI), else the
    radius the centreline shots follow best, else an angle point. Curves
    that would overlap on a short tangent are eased to fit. ``axis`` is
    the polyline (curves as chords of about ``step`` m), ``curves`` the
    curve table."""
    if len(stakes) < 2:
        raise ValueError("ต้องมีหมุด PI/POT อย่างน้อย 2 หมุด")
    cl = cl or []
    P = [(s.e, s.n) for s in stakes]
    notes: list = []
    out = [PiStake(**s.__dict__) for s in stakes]
    radii = [0.0] * len(P)
    for k in range(1, len(P) - 1):
        s = out[k]
        half = math.radians(abs(_turn(P[k - 1], P[k], P[k + 1]))) / 2.0
        if half < 1e-9:
            s.source = "แนวตรง"
            continue
        if s.radius is not None:
            radii[k] = max(0.0, s.radius)
            s.source = s.source or ("R จากสนาม" if s.radius > 0 else "จุดหักมุม")
        elif s.external:
            radii[k] = s.external / (1.0 / math.cos(half) - 1.0)
            s.source = f"จาก E = {s.external:g} ม. ที่สนาม"
        elif s.tangent:
            radii[k], s.source = s.tangent / math.tan(half), f"จาก T = {s.tangent:g} ม. ที่สนาม"
        else:
            t_max = min(math.dist(P[k - 1], P[k]) * (1.0 if k == 1 else 0.5),
                        math.dist(P[k], P[k + 1]) * (1.0 if k == len(P) - 2 else 0.5))
            r, rms = fit_radius(P[k - 1], P[k], P[k + 1], cl, t_max)
            radii[k] = r
            s.source = (f"ประมาณจากจุด CL (RMS {rms:.3f} ม.)" if r > 0 and rms is not None else
                        "จุดหักมุม (จุด CL แนวตรง)" if rms is not None else
                        "จุดหักมุม (ไม่มีจุด CL ใกล้ PI)")
    tans = [radii[k] * math.tan(math.radians(abs(_turn(P[k - 1], P[k], P[k + 1]))) / 2.0)
            if 0 < k < len(P) - 1 else 0.0 for k in range(len(P))]
    for k in range(len(P) - 1):
        gap = math.dist(P[k], P[k + 1])
        if tans[k] + tans[k + 1] > gap + 1e-6:
            f = gap / (tans[k] + tans[k + 1])
            for j in (k, k + 1):
                if tans[j] > 0:
                    radii[j] *= f
                    tans[j] *= f
            notes.append(f"โค้งที่ {out[k].name} และ {out[k + 1].name} ซ้อนกันบนแนวตรงสั้น "
                         f"{gap:.2f} ม. — ลดรัศมีให้ต่อกันพอดี")
    axis: list = [P[0]]
    parts = []                       # (k, pc, pt) to find the stations after
    for k in range(1, len(P) - 1):
        out[k].radius = radii[k]
        if radii[k] <= 0:
            axis.append(P[k])
            parts.append((k, P[k], P[k]))
            continue
        u0 = _unit(P[k][0] - P[k - 1][0], P[k][1] - P[k - 1][1])
        u1 = _unit(P[k + 1][0] - P[k][0], P[k + 1][1] - P[k][1])
        half = math.radians(abs(_turn(P[k - 1], P[k], P[k + 1]))) / 2.0
        t = tans[k]
        pc = (P[k][0] - u0[0] * t, P[k][1] - u0[1] * t)
        pt = (P[k][0] + u1[0] * t, P[k][1] + u1[1] * t)
        w = _unit(u1[0] - u0[0], u1[1] - u0[1])
        cen = (P[k][0] + w[0] * radii[k] / math.cos(half), P[k][1] + w[1] * radii[k] / math.cos(half))
        a0 = math.atan2(pc[1] - cen[1], pc[0] - cen[0])
        a1 = math.atan2(pt[1] - cen[1], pt[0] - cen[0])
        sweep = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        n = max(2, math.ceil(radii[k] * abs(sweep) / step))
        if math.dist(axis[-1], pc) > 1e-6:
            axis.append(pc)
        for j in range(1, n):
            a = a0 + sweep * j / n
            axis.append((cen[0] + radii[k] * math.cos(a), cen[1] + radii[k] * math.sin(a)))
        axis.append(pt)
        parts.append((k, pc, pt))
    if math.dist(axis[-1], P[-1]) > 1e-6:
        axis.append(P[-1])
    # stations along the axis as built: every vertex's chainage
    chain = [0.0]
    for p, q in zip(axis, axis[1:]):
        chain.append(chain[-1] + math.dist(p, q))
    where = {}
    for i, p in enumerate(axis):
        where.setdefault((round(p[0], 6), round(p[1], 6)), chain[i])
    curves = []
    for k, pc, pt in parts:
        s_pc = where[(round(pc[0], 6), round(pc[1], 6))]
        s_pt = where[(round(pt[0], 6), round(pt[1], 6))]
        curves.append(A.HorizontalCurve(len(curves) + 1, P[k], _turn(P[k - 1], P[k], P[k + 1]),
                                        radii[k], s_pc, s_pt, pc, pt))
    off = []
    total = chain[-1]
    for q in cl:
        sq = A.station_of(axis, q)
        if 0.5 < sq < total - 0.5:
            p = A.point_at(axis, sq)
            d = math.hypot(p.x - q[0], p.y - q[1])
            if d > 1.0:
                off.append((sq, d))
    if off:
        where_ = ", ".join(f"{A.format_station(sq, 0)} ({d:.2f} ม.)" for sq, d in off[:6])
        notes.append(f"จุด CL {len(off)} จุดห่างจากแนว PI เกิน 1 ม. ที่ {where_}"
                     f"{' …' if len(off) > 6 else ''} — ทางเดิมไม่ตรงแนวออกแบบ หรือรหัสจุดผิด")
    return PiAlignment(axis, curves, out, notes)


def pi_rows(stakes: list[PiStake]) -> list:
    """The stakes as saved in the job: [name, e, n, kind, radius]."""
    return [[s.name, s.e, s.n, s.kind, s.radius or 0.0, s.source] for s in stakes]


# -- 2c. จ35: the surveyed centreline put on the line to be built ------------------------

@dataclass
class CentreFit:
    axis: list                      # the fitted axis: tangents and circular curves
    curves: list                    # A.HorizontalCurve
    stakes: list                    # PiStake: the computed PIs (with their radii)
    moves: list                     # (index in shots, name, (e, n, z) before, (e, n, z) after, shift m, station)
    notes: list = field(default_factory=list)

    @property
    def rms(self) -> float:
        return math.sqrt(sum(m[4] ** 2 for m in self.moves) / len(self.moves)) if self.moves else 0.0

    @property
    def worst(self) -> float:
        return max((m[4] for m in self.moves), default=0.0)


def _simplify(pts: list, tol: float) -> list:
    """Douglas-Peucker: the indices of the vertices kept."""
    keep = {0, len(pts) - 1}
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        ax, ay = pts[a]
        dx, dy = pts[b][0] - ax, pts[b][1] - ay
        L = math.hypot(dx, dy) or 1e-12
        k, d = max(((i, abs((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx) / L)
                    for i in range(a + 1, b)), key=lambda t: t[1])
        if d > tol:
            keep.add(k)
            stack += [(a, k), (k, b)]
    return sorted(keep)


def _fit_line(pts: list):
    """The least-squares line through ``pts``: (a point, the unit direction)."""
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - cx) ** 2 for p in pts)
    syy = sum((p[1] - cy) ** 2 for p in pts)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts)
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    u = (math.cos(th), math.sin(th))
    first, last = pts[0], pts[-1]
    if (last[0] - first[0]) * u[0] + (last[1] - first[1]) * u[1] < 0:
        u = (-u[0], -u[1])
    return (cx, cy), u


def _off(axis, p) -> float:
    st = A.point_at(axis, A.station_of(axis, p))
    return math.hypot(st.x - p[0], st.y - p[1])


def _fit_tangents(cl: list, tol: float):
    """The stakes (BOP, PIs, EOP) of the straights through ``cl`` and notes."""
    keep = _simplify(cl, tol)
    gaps = sorted(math.dist(p, q) for p, q in zip(cl, cl[1:]))
    spacing = gaps[len(gaps) // 2]
    runs = [(a, b) for a, b in zip(keep, keep[1:])
            if math.dist(cl[a], cl[b]) >= 3 * spacing - 1e-6]
    notes = []
    if not runs:
        runs = [(0, len(cl) - 1)]
        notes.append("ไม่พบช่วงทางตรงที่ยาวพอ — ใช้เส้นตรงเส้นเดียวตลอดสาย")

    def line(a, b):
        # the shots of the run, not its two ends (they may be on a curve)
        return _fit_line(cl[a + 1:b] if b - a >= 4 else cl[a:b + 1])
    lines = [line(a, b) for a, b in runs]
    k = 0
    while k < len(lines) - 1:                      # one straight split by the noise
        u0, u1 = lines[k][1], lines[k + 1][1]
        if abs(u0[0] * u1[1] - u0[1] * u1[0]) < math.sin(math.radians(1.0)):
            runs[k:k + 2] = [(runs[k][0], runs[k + 1][1])]
            lines[k:k + 2] = [line(*runs[k])]
        else:
            k += 1

    def foot(p, ln):
        (cx, cy), u = ln
        t = (p[0] - cx) * u[0] + (p[1] - cy) * u[1]
        return (cx + u[0] * t, cy + u[1] * t)
    stakes = [PiStake("BOP", *foot(cl[0], lines[0]), kind="POT")]
    for k in range(len(lines) - 1):
        (p0, u0), (p1, u1) = lines[k], lines[k + 1]
        den = u0[0] * u1[1] - u0[1] * u1[0]
        t = ((p1[0] - p0[0]) * u1[1] - (p1[1] - p0[1]) * u1[0]) / den
        stakes.append(PiStake(f"PI-{len(stakes)}", p0[0] + u0[0] * t, p0[1] + u0[1] * t))
    stakes.append(PiStake("EOP", *foot(cl[-1], lines[-1]), kind="POT"))
    if any(math.dist((p.e, p.n), (q.e, q.n)) < 1e-3 for p, q in zip(stakes, stakes[1:])):
        raise ValueError("PI ซ้อนกัน")
    return stakes, notes


def fit_centreline(shots: list, codes=CL_CODES, tol: float = 0.30,
                   tin: Optional[T.Tin] = None) -> CentreFit:
    """จ35 «ปรับค่ากึ่งกลาง»: the centreline shots carry the survey's
    error; the road is built on straight tangents and circular curves.
    The straights are found (Douglas-Peucker at ``tol`` m, a run at least
    three shot spacings long), each fitted by least squares through its
    shots, the PIs where they meet, and the radius at each PI the one the
    shots follow best (:func:`alignment_from_pis`). Every CL shot is then
    moved to the nearest point of that line: E and N onto the line, Z by
    the ground's slope between the two places (the surface of all the
    shots), so the level read in the field is kept."""
    idx = [i for i, s in enumerate(shots) if is_cl(s.code, codes)]
    cl = centerline_from_codes(shots, codes)
    if len(cl) < 3:
        raise ValueError("ต้องมีจุดรหัส CL อย่างน้อย 3 จุด")
    # the survey's error is not known: of the tolerances tried, the line
    # with the fewest PIs that fits the shots nearly as well as the best
    def best_line(pts):
        tried = []
        for t in sorted({tol, tol * 1.6, tol * 2.5, tol * 4, tol * 6}):
            try:
                stakes, notes = _fit_tangents(pts, t)
            except ValueError:
                continue
            al = alignment_from_pis(stakes, pts)
            rms = math.sqrt(sum(_off(al.axis, p) ** 2 for p in pts) / len(pts))
            tried.append((rms, len(stakes), al, notes))
        if not tried:
            raise ValueError("หาแนวตรงจากจุด CL ไม่ได้")
        low = min(t[0] for t in tried)
        return min((t for t in tried if t[0] <= low * 1.25 + 0.01), key=lambda t: (t[1], t[0]))
    rms, _n, al, notes = best_line(cl)
    # a shot far off the line (a wrong code, the old road off the new
    # line) does not steer the fit: once more without it
    far = [p for p in cl if _off(al.axis, p) > max(1.0, 3 * rms)]
    if far and len(cl) - len(far) >= 3:
        try:
            rms, _n, al, notes = best_line([p for p in cl if p not in far])
        except ValueError:
            pass
    notes = notes + al.notes
    tin = tin or build_tin(shots)
    moves = []
    for i in idx:
        s = shots[i]
        st = A.point_at(al.axis, A.station_of(al.axis, (s.e, s.n)))
        z = s.z
        z0, z1 = tin.z_at(s.e, s.n), tin.z_at(st.x, st.y)
        if z0 is not None and z1 is not None:
            z = s.z + (z1 - z0)
        moves.append((i, s.name, (s.e, s.n, s.z), (st.x, st.y, z), math.hypot(st.x - s.e, st.y - s.n), st.s))
    moves.sort(key=lambda m: m[5])                 # along the road
    return CentreFit(al.axis, al.curves, al.stakes, moves, notes)


def apply_fit(shots: list, fit: CentreFit) -> list:
    """The shots with the CL shots moved (a new list, the others as they were)."""
    out = list(shots)
    for i, _name, _old, (e, n, z), _d, _s in fit.moves:
        s = shots[i]
        out[i] = Shot(s.name, e, n, z, s.code, s.swapped)
    return out


def stakes_of(rows: list) -> list[PiStake]:
    return [PiStake(str(r[0]), float(r[1]), float(r[2]), str(r[3]),
                    radius=float(r[4]) if str(r[3]) == "PI" else None,
                    source=str(r[5]) if len(r) > 5 else "")
            for r in rows]


# -- 3. the pavement ------------------------------------------------------------------------

#: Pavement structures to start from, top layer first: (name, thickness m,
#: colour). Thicknesses are the usual ones of the DRR (ทช.) and DOH (ทล.)
#: standard drawings for a light-to-medium traffic road; the standard sheet
#: chosen for the project's traffic and subgrade CBR governs -- every value
#: is editable in the panel.
PAVEMENTS = {
    "drr-ac": ("ทช. ถนนลาดยาง ผิวแอสฟัลต์คอนกรีต (AC)", "asphalt", [
        ("ผิวทางแอสฟัลต์คอนกรีต (AC)", 0.05, (0.15, 0.15, 0.17)),
        ("ชั้นพื้นทางหินคลุก", 0.20, (0.62, 0.60, 0.56)),
        ("ชั้นรองพื้นทางวัสดุมวลรวม", 0.20, (0.80, 0.66, 0.42))]),
    "drr-st": ("ทช. ถนนลาดยาง ผิวเคลือบแอสฟัลต์ 2 ชั้น (DBST)", "asphalt", [
        ("ผิวทางลาดยางเคลือบผิว 2 ชั้น (DBST)", 0.025, (0.18, 0.18, 0.20)),
        ("ชั้นพื้นทางหินคลุก", 0.20, (0.62, 0.60, 0.56)),
        ("ชั้นรองพื้นทางลูกรัง", 0.15, (0.78, 0.45, 0.30))]),
    "drr-rc": ("ทช. ถนนคอนกรีตเสริมเหล็ก", "concrete", [
        ("ผิวทางคอนกรีตเสริมเหล็ก", 0.20, (0.80, 0.80, 0.77)),
        ("ชั้นทรายรองพื้น", 0.05, (0.93, 0.84, 0.55)),
        ("ชั้นพื้นทางหินคลุก", 0.15, (0.62, 0.60, 0.56)),
        ("ชั้นรองพื้นทางวัสดุมวลรวม", 0.20, (0.80, 0.66, 0.42))]),
    "doh-ac": ("ทล. ถนนลาดยาง ผิวแอสฟัลต์คอนกรีต (AC)", "asphalt", [
        ("ผิวทาง AC (Wearing Course)", 0.05, (0.12, 0.12, 0.14)),
        ("ชั้นรองผิว AC (Binder Course)", 0.05, (0.25, 0.25, 0.27)),
        ("ชั้นพื้นทางหินคลุก", 0.20, (0.62, 0.60, 0.56)),
        ("ชั้นรองพื้นทางวัสดุมวลรวม", 0.20, (0.80, 0.66, 0.42)),
        ("ชั้นวัสดุคัดเลือก ก", 0.30, (0.70, 0.56, 0.36))]),
    "doh-rc": ("ทล. ถนนคอนกรีต (JRCP)", "concrete", [
        ("ผิวทางคอนกรีตเสริมเหล็ก (JRCP)", 0.25, (0.82, 0.82, 0.79)),
        ("ชั้นทรายรองพื้น", 0.05, (0.93, 0.84, 0.55)),
        ("ชั้นพื้นทางหินคลุก", 0.15, (0.62, 0.60, 0.56)),
        ("ชั้นรองพื้นทางวัสดุมวลรวม", 0.20, (0.80, 0.66, 0.42)),
        ("ชั้นวัสดุคัดเลือก ก", 0.30, (0.70, 0.56, 0.36))]),
    "custom": ("กำหนดเอง", "asphalt", []),
}


#: Names offered in the layer table (any other may be typed).
LAYER_NAMES = ("ผิวทางคอนกรีตเสริมเหล็ก", "ผิวทางคอนกรีตไม่เสริมเหล็ก", "ผิวทางแอสฟัลต์คอนกรีต (AC)",
               "ชั้นรองผิว AC (Binder Course)", "ผิวทางลาดยางเคลือบผิว 2 ชั้น (DBST)",
               "ผิวทางลาดยางเคลือบผิว 1 ชั้น (SST)", "ชั้นทรายรองพื้น", "ชั้นพื้นทางหินคลุก",
               "ชั้นพื้นทางดินซีเมนต์", "ชั้นรองพื้นทางวัสดุมวลรวม", "ชั้นรองพื้นทางลูกรัง",
               "ชั้นวัสดุคัดเลือก ก", "ชั้นวัสดุคัดเลือก ข", "ชั้นทรายถม")
#: Colours of the usual materials, by a word of the layer's name.
_COLOURS = (("คอนกรีต", (0.80, 0.80, 0.77)), ("ทราย", (0.93, 0.84, 0.55)),
            ("Binder", (0.25, 0.25, 0.27)), ("แอสฟัลต์", (0.15, 0.15, 0.17)),
            ("ลาดยาง", (0.18, 0.18, 0.20)), ("หินคลุก", (0.62, 0.60, 0.56)),
            ("ซีเมนต์", (0.70, 0.70, 0.66)), ("มวลรวม", (0.80, 0.66, 0.42)),
            ("ลูกรัง", (0.78, 0.45, 0.30)), ("คัดเลือก", (0.70, 0.56, 0.36)))


def layer_colour(name: str, index: int = 0) -> tuple:
    for word, colour in _COLOURS:
        if word in name:
            return colour
    palette = [(0.55, 0.50, 0.45), (0.65, 0.55, 0.40), (0.50, 0.45, 0.35)]
    return palette[index % len(palette)]


def pavement_layers(key: str) -> list:
    return [list(layer) for layer in PAVEMENTS.get(key, PAVEMENTS["drr-ac"])[2]]


def pavement_kind(key: str) -> str:
    return PAVEMENTS.get(key, PAVEMENTS["drr-ac"])[1]


# -- 4. the analysis ------------------------------------------------------------------------

@dataclass
class Settings:
    step: float = 25.0
    half_width: float = 15.0
    sample: float = 0.5
    width: float = 6.0
    crown: float = 2.5
    shoulder: float = 1.0
    shoulder_slope: float = 4.0
    cut_hv: float = 1.5
    fill_hv: float = 2.0
    method: str = "prismoidal"
    max_edge: float = 0.0           # 0: keep every triangle of the TIN
    pavement: str = "drr-ac"
    layers: Optional[list] = None   # [(name, thickness, colour)], None: the preset's
    speed: float = 60.0             # design speed, km/h (superelevation, widening)
    emax: float = 8.0               # maximum superelevation, %; 0: no superelevation

    def pavement_layers(self) -> list:
        layers = self.layers if self.layers is not None else pavement_layers(self.pavement)
        return [(str(n), float(t), tuple(c)) for n, t, c in layers if float(t) > 0]

    @property
    def structure(self) -> float:
        """Total thickness of the pavement: the earthworks stop under it."""
        return sum(t for _n, t, _c in self.pavement_layers())

    @property
    def finished_width(self) -> float:
        return self.width + 2.0 * self.shoulder

    def template(self) -> P.Template:
        return P.Template(self.width, self.cut_hv, self.fill_hv, self.crown,
                          self.shoulder, self.shoulder_slope)


# -- 3b. superelevation and widening on the curves (ทถ-2-104) ----------------------------

#: ทถ-2-104: the edge's rise over the axis no steeper than 1 : S
REL_GRADIENT = ((30, 120), (35, 128), (40, 135), (45, 143), (50, 150), (60, 165), (70, 180), (80, 200))
#: AASHTO side friction f max by design speed (km/h)
SIDE_FRICTION = ((30, 0.17), (40, 0.17), (50, 0.16), (60, 0.15), (70, 0.14), (80, 0.14), (90, 0.13),
                 (100, 0.12), (120, 0.09))
WHEELBASE = 6.1                       # the design truck's wheelbase for the widening, m
ROLLOVER = 7.0                        # ทถ-2-104 ข้อ 4: lane to shoulder no more than 0.07
RUNOFF_ON_TANGENT = 2.0 / 3.0         # ทถ-2-104: (0.50–0.80) Ts before the PC


def _interp(table, v):
    if v <= table[0][0]:
        return table[0][1]
    for (a, fa), (b, fb) in zip(table, table[1:]):
        if v <= b:
            return fa + (fb - fa) * (v - a) / (b - a)
    return table[-1][1]


def relative_gradient(speed: float) -> float:
    """S of 1 : S (ทถ-2-104 table; 80 km/h and over 1 : 200)."""
    return 200.0 if speed >= 80 else _interp(REL_GRADIENT, speed)


@dataclass
class CurveSE:
    number: int
    radius: float
    right: bool                     # turning right: the inside is the right
    e: float                        # full superelevation, % (0: normal crown kept)
    widening: float                 # on the inside, m
    runout: float                   # tangent runout Lt, m
    runoff: float                   # superelevation runoff Lr, m
    s_nc: float                     # normal crown ends
    s_lc: float                     # the outer lane level (0 %)
    s_fse: float                    # full superelevation begins
    s_fse_end: float
    s_lc_end: float
    s_nc_end: float
    s_pc: float
    s_pt: float
    rmin: float
    notes: list = field(default_factory=list)

    @property
    def transition(self) -> float:
        return self.runout + self.runoff


def superelevation_plan(curves, settings: Settings) -> list:
    """e, the widening and the transition stations of every circular
    curve: e by AASHTO's distribution (method 5) to ``emax``, the runoff
    at 1 : S of ทถ-2-104 with 2/3 of it on the tangent, the widening
    W = n (R − √(R² − L²)) + V / (10 √R) (dropped under 0.60 m)."""
    out = []
    V = float(settings.speed)
    emax = float(settings.emax) / 100.0
    crown = float(settings.crown)
    if V <= 0:
        return out
    f = _interp(SIDE_FRICTION, V)
    S = relative_gradient(V)
    lanes = 2 if settings.width > 4.5 else 1
    half = settings.width / 2.0
    for c in curves:
        R = float(getattr(c, "radius", 0.0) or 0.0)
        if R <= 0:
            continue
        notes = []
        rmin = V * V / (127.0 * (emax + f)) if emax > 0 else V * V / (127.0 * f)
        if emax > 0:
            x = min(rmin / R, 1.0)
            e = emax * (2 * x - x * x) * 100.0
            if R < rmin:
                notes.append(f"R {R:,.0f} ม. น้อยกว่ารัศมีต่ำสุด {rmin:,.0f} ม. ที่ {V:g} กม./ชม. "
                             "— ลดความเร็วออกแบบหรือเพิ่มรัศมี")
            e = 0.0 if e < 0.75 * crown else max(math.ceil(e * 2.0 - 1e-9) / 2.0, crown)
        else:
            e = 0.0
        w = lanes * (R - math.sqrt(max(R * R - WHEELBASE ** 2, 0.0))) + V / (10.0 * math.sqrt(R))
        w = math.ceil(w * 10.0 - 1e-9) / 10.0
        if w < 0.6:
            w = 0.0
        Lt = half * crown / 100.0 * S if e > 0 else 0.0
        Lr = half * e / 100.0 * S
        p = RUNOFF_ON_TANGENT
        pc, pt = float(c.s_pc), float(c.s_pt)
        L = pt - pc
        a, b = pc - p * Lr, pc + (1 - p) * Lr
        a2, b2 = pt + p * Lr, pt - (1 - p) * Lr
        if e > 0 and b2 - b < L / 3.0 - 1e-6:
            notes.append(f"ช่วง FULL SUPERELEVATION {max(b2 - b, 0):.1f} ม. สั้นกว่า L/3 = {L / 3:.1f} ม.")
        if b > b2:                                    # a short curve: full SE at its middle
            b = b2 = (pc + pt) / 2.0
        out.append(CurveSE(int(c.number), R, float(c.delta) > 0, e, w, Lt, Lr,
                           a - Lt, a, b, b2, a2, a2 + Lt, pc, pt, rmin, notes))
    return out


def smooth_axis(points: list, curves: list,
                step: float = 1.0) -> tuple:
    """จ34: the axis with every circular curve drawn as its true arc — the
    shots between PC and PT replaced by points every ``step`` m on the
    circle tangent to both straights, so the plan, the edges and the
    sections follow a smooth curve, not the chords of the survey. Returns
    the new polyline and the curves with their PC / PT stations on it.
    A curve that runs into the one before, or has no radius, stays as
    surveyed."""
    if len(points) < 3 or not curves:
        return list(points), list(curves)
    pts = [p for k, p in enumerate(points)
           if k == 0 or math.hypot(p[0] - points[k - 1][0], p[1] - points[k - 1][1]) > 1e-9]
    chain = [0.0]
    for p, q in zip(pts, pts[1:]):
        chain.append(chain[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    out: list = []
    done = 0.0                           # chainage of the surveyed axis consumed
    arcs = []                            # (curve, index of its PC in out, index of PT)

    def upto(s):
        for k in range(1, len(pts)):
            if done + 1e-6 < chain[k] < s - 1e-6:
                out.append(pts[k])

    out.append(pts[0])
    for c in sorted(curves, key=lambda c: c.s_pc):
        if c.radius <= 0 or c.s_pc < done + 1e-3 or c.s_pt <= c.s_pc + 1e-3:
            continue
        half = math.radians(abs(c.delta)) / 2.0
        din = (c.pi[0] - c.pc[0], c.pi[1] - c.pc[1])
        nd = math.hypot(*din)
        if nd < 1e-9 or half < 1e-9:
            continue
        upto(c.s_pc)
        if math.hypot(out[-1][0] - c.pc[0], out[-1][1] - c.pc[1]) > 1e-6:
            out.append(c.pc)
        i0 = len(out) - 1
        # the centre: R to the inside of the turn (+ delta: to the right)
        nx, ny = (din[1] / nd, -din[0] / nd) if c.delta > 0 else (-din[1] / nd, din[0] / nd)
        cen = (c.pc[0] + nx * c.radius, c.pc[1] + ny * c.radius)
        a0 = math.atan2(c.pc[1] - cen[1], c.pc[0] - cen[0])
        sweep = -2 * half if c.delta > 0 else 2 * half
        n = max(2, math.ceil(c.radius * abs(sweep) / step))
        for j in range(1, n):
            a = a0 + sweep * j / n
            out.append((cen[0] + c.radius * math.cos(a), cen[1] + c.radius * math.sin(a)))
        out.append(c.pt)
        arcs.append((c, i0, len(out) - 1))
        done = c.s_pt
    for k in range(1, len(pts)):
        if chain[k] > done + 1e-6:
            out.append(pts[k])
    run = [0.0]
    for p, q in zip(out, out[1:]):
        run.append(run[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    new = []
    moved = {id(c): (run[i0], run[i1]) for c, i0, i1 in arcs}
    for c in curves:
        if id(c) in moved:
            a, b = moved[id(c)]
        else:
            a, b = A.station_of(out, c.pc), A.station_of(out, c.pt)
        new.append(A.HorizontalCurve(c.number, c.pi, c.delta, c.radius, a, b, c.pc, c.pt))
    return out, new


def entry_speed(radius: float, e_pct: float) -> float:
    """จ34: the speed a curve of radius R (m) takes with superelevation e
    (%): V = √(127 R (e + f)), f the side friction of ทถ-2-104 at that
    speed (solved by iteration), rounded down to 5 km/h, at most 120."""
    R = float(radius or 0.0)
    if R <= 0:
        return 0.0
    e = max(float(e_pct or 0.0), 0.0) / 100.0
    v = 60.0
    for _ in range(40):
        v2 = math.sqrt(127.0 * R * (e + _interp(SIDE_FRICTION, v)))
        if abs(v2 - v) < 1e-4:
            break
        v = v2
    return float(min(120, math.floor(v / 5.0 + 1e-9) * 5))


def _ramp(s, a, b):
    if b - a <= 1e-9:
        return 1.0 if s >= b else 0.0
    return min(max((s - a) / (b - a), 0.0), 1.0)


def se_at(plan: list, s: float, settings: Settings):
    """The template's ``se`` tuple at station ``s`` (None on the tangent)."""
    crown, sh = float(settings.crown), float(settings.shoulder_slope)
    for c in plan:
        if not (c.s_nc - 1e-6 <= s <= c.s_nc_end + 1e-6):
            continue
        if c.e <= 0 and c.widening <= 0:
            return None
        # the outer lane: crown -> 0 (runout) -> -e (runoff); + is down outward
        if c.e > 0:
            if s <= c.s_fse_end:
                k1, k2 = _ramp(s, c.s_nc, c.s_lc), _ramp(s, c.s_lc, c.s_fse)
            else:
                k1, k2 = 1.0 - _ramp(s, c.s_lc_end, c.s_nc_end), 1.0 - _ramp(s, c.s_fse_end, c.s_lc_end)
            outer = crown * (1.0 - k1) - c.e * k2
            inner = max(crown, -outer)
            wk = k2
        else:
            outer = inner = crown
            L = c.s_pt - c.s_pc
            wk = min(_ramp(s, c.s_pc, c.s_pc + L / 3.0), 1.0 - _ramp(s, c.s_pt - L / 3.0, c.s_pt))
        sh_in = max(sh, inner)
        sh_out = min(sh, ROLLOVER + outer)            # rollover: sh_out - outer <= 7 %
        w = c.widening * wk
        if c.right:                                   # inside on the right
            return (outer, inner, sh_out, sh_in, 0.0, w)
        return (inner, outer, sh_in, sh_out, w, 0.0)
    return None


def template_at(settings: Settings, plan: list, s: float) -> P.Template:
    t = settings.template()
    se = se_at(plan, s, settings) if plan else None
    if se is not None:
        t.se = se
    return t


def key_stations(plan: list) -> list:
    """[(station, label)] of the superelevation's key points."""
    out = []
    for c in plan:
        tag = f"โค้ง {c.number}"
        if c.e > 0:
            out += [(c.s_nc, f"{tag} NC เริ่มยกโค้ง"), (c.s_lc, f"{tag} ผิวด้านนอกระดับ 0%"),
                    (c.s_pc, f"{tag} PC"), (c.s_fse, f"{tag} FULL SE {c.e:g}%"),
                    (c.s_fse_end, f"{tag} สิ้นสุด FULL SE"), (c.s_pt, f"{tag} PT"),
                    (c.s_lc_end, f"{tag} ผิวด้านนอกระดับ 0%"), (c.s_nc_end, f"{tag} NC")]
        else:
            out += [(c.s_pc, f"{tag} PC"), (c.s_pt, f"{tag} PT")]
    return out


@dataclass
class Section:
    s: float
    ground: list
    design: Optional[list]
    z_ground: Optional[float]       # on the axis (NGL)
    z_design: Optional[float]
    cut: float = 0.0
    fill: float = 0.0
    formation: Optional[list] = None   # the subgrade under the pavement, out to daylight
    label: str = ""                 # a curve's key point (PC, FULL SE …)
    se: Optional[tuple] = None      # the superelevation there


@dataclass
class Analysis:
    axis: list
    tin: T.Tin
    pvis: list                      # [(s, z, vc)]
    grade: list                     # (s, z), curves sampled
    curves: list
    profile: list                   # ProfilePoint
    sections: list                  # Section
    rows: list                      # EarthworksRow
    settings: Settings
    origin: tuple = (0.0, 0.0, 0.0)
    warnings: list = field(default_factory=list)
    hcurves: list = field(default_factory=list)
    se_plan: list = field(default_factory=list)     # CurveSE, superelevation/widening

    @property
    def designed_length(self) -> float:
        """The length of axis the grade line covers."""
        if not self.grade:
            return 0.0
        return max(0.0, min(self.length, self.grade[-1][0]) - max(0.0, self.grade[0][0]))

    def curve_speed(self, c) -> float:
        """จ34: the entry speed of horizontal curve ``c`` (km/h): with the
        superelevation the plan gives it, else the road's e max."""
        se = next((p for p in (self.se_plan or []) if p.number == c.number), None)
        return entry_speed(c.radius, se.e if se is not None else self.settings.emax)

    def layer_quantities(self) -> list:
        """(name, thickness, width, volume m³) of each pavement layer, and
        the top layer's area m² as the fifth item."""
        w = self.settings.finished_width
        L = self.designed_length
        hv = float(getattr(self.settings.template(), "fill_hv", 1.5) or 1.5)
        out, depth = [], 0.0
        for n, t, _c in self.settings.pavement_layers():
            # the sloped edge (layer_polygons): the layer's mean width, a concrete slab cast square
            wm = w if rigid_layer(n) else w + 2.0 * hv * (depth + t / 2.0)
            out.append((n, t, wm, t * wm * L, w * L))
            depth += t
        return out

    @property
    def length(self) -> float:
        return A.polyline_length(self.axis)

    @property
    def cut_total(self) -> float:
        return self.rows[-1].cut_total if self.rows else 0.0

    @property
    def fill_total(self) -> float:
        return self.rows[-1].fill_total if self.rows else 0.0


def formation(design: list, template: P.Template, total: float) -> list:
    """The design section with the pavement taken off: the side slopes as
    they are, and under the finished surface (platform and shoulders) the
    subgrade ``total`` lower -- the line the cut and fill are measured to,
    so the pavement's own materials are not counted as earth."""
    if total <= 0 or not design:
        return design
    top = template.top(0.0)
    lo, hi = top[0][0], top[-1][0]
    left = [p for p in design if p[0] < lo - 1e-9]
    right = [p for p in design if p[0] > hi + 1e-9]
    mid: list = []
    for o, z in design:
        if lo - 1e-9 <= o <= hi + 1e-9 and (not mid or abs(o - mid[-1][0]) > 1e-9):
            mid.append((o, z))
    if len(mid) < 2:
        return design
    eps = min(1e-3, (hi - lo) / 100.0)
    inner = [(o, z - total) for o, z in mid]
    inner[0] = (lo + eps, inner[0][1])
    inner[-1] = (hi - eps, inner[-1][1])
    return left + [mid[0]] + inner + [mid[-1]] + right


def rigid_layer(name: str) -> bool:
    """A concrete slab (cast against side forms: its edge is square, not sloped)."""
    return "คอนกรีตเสริมเหล็ก" in str(name) or "JRCP" in str(name)


def layer_polygons(design: list, template: P.Template, layers: list, edge_hv=None) -> list:
    """Each pavement layer across the finished width as a closed outline
    of (offset, z), top layer first, with its colour: ``[(name, pts, colour)]``."""
    top = template.top(0.0)
    lo, hi = top[0][0], top[-1][0]
    surface = []
    for o, z in design:
        if lo - 1e-9 <= o <= hi + 1e-9 and (not surface or abs(o - surface[-1][0]) > 1e-9):
            surface.append((o, z))
    # owner, 7 Dec «ไหล่ทางให้มีสโลบ ตามมาตรฐาน»: the layers' outer faces are not vertical -- each layer
    # widens downwards at the embankment's side slope (ทล./ทช. typical section: ลาดข้างชั้นทาง = ลาดคันทาง,
    # 1:1.5 H:V unless set), so the shoulder edge runs on into the side slope as one face
    hv = float(edge_hv if edge_hv is not None else (getattr(template, "fill_hv", 1.5) or 1.5))
    out = []
    depth = 0.0

    def line(d, square):
        pts = [(o, z - d) for o, z in surface]
        if len(pts) >= 2 and not square:
            pts[0] = (pts[0][0] - d * hv, pts[0][1])
            pts[-1] = (pts[-1][0] + d * hv, pts[-1][1])
        return pts
    for name, t, colour in layers:
        sq = rigid_layer(name)                   # a concrete slab is cast against forms: square edges
        upper = line(depth, sq)
        depth += t
        lower = line(depth, sq)
        out.append((name, upper + list(reversed(lower)), colour))
    return out


def _earthworks(tin, axis, grade, settings: Settings, plan=None) -> list:
    """Cut and fill per station measured to the subgrade (under the
    pavement), volumes between stations prismoidal (the middle section
    measured) or by end areas -- :func:`core.road.profile.earthworks` with
    the formation in place of the finished surface."""
    total = settings.structure

    def section_areas(st):
        zd = P.grade_at(grade, st.s)
        ground = P.cross_section(tin, st, settings.half_width, settings.sample)
        if zd is None or len(ground) < 2:
            return None
        template = template_at(settings, plan or [], st.s)
        return P.areas(ground, formation(P.design_section(ground, zd, template), template, total))

    rows = []
    cut_total = fill_total = 0.0
    previous = None
    for st in A.stations(axis, settings.step):
        zg = tin.z_at(st.x, st.y)
        zd = P.grade_at(grade, st.s)
        result = section_areas(st)
        if result is None:
            rows.append(P.EarthworksRow(st.s, zg, zd, 0.0, 0.0, 0.0, 0.0, cut_total, fill_total))
            previous = None
            continue
        cut_a, fill_a = result
        cut_v = fill_v = 0.0
        if previous is not None:
            s0, c0, f0 = previous
            length = st.s - s0
            if settings.method == "prismoidal":
                mid = section_areas(A.point_at(axis, (s0 + st.s) / 2.0)) or \
                    ((c0 + cut_a) / 2.0, (f0 + fill_a) / 2.0)
                cut_v = P.prismoidal(c0, mid[0], cut_a, length)
                fill_v = P.prismoidal(f0, mid[1], fill_a, length)
            else:
                cut_v = P.end_area(c0, cut_a, length)
                fill_v = P.end_area(f0, fill_a, length)
        cut_total += cut_v
        fill_total += fill_v
        rows.append(P.EarthworksRow(st.s, zg, zd, cut_a, fill_a, cut_v, fill_v, cut_total, fill_total))
        previous = (st.s, cut_a, fill_a)
    return rows


def build_tin(shots: list[Shot], max_edge: float = 0.0) -> T.Tin:
    return T.build_tin([(s.e, s.n, s.z) for s in shots],
                       max_edge=max_edge if max_edge > 0 else None, name="TERRAIN")


def auto_pvis(tin: T.Tin, axis: list, every: float = 100.0, raise_by: float = 0.5,
              vc: float = 60.0) -> list:
    """A first grade line to start from: a PVI every ``every`` metres on
    the ground smoothed over that span, ``raise_by`` above it (a road
    sits on a low embankment), with a vertical curve at each inner PVI."""
    length = A.polyline_length(axis)
    ground = [(p.s, p.z) for p in P.ground_profile(tin, axis, max(2.0, every / 20.0))
              if p.z is not None]
    if len(ground) < 2:
        return []
    n = max(1, int(round(length / every)))
    out = []
    for k in range(n + 1):
        s = length * k / n
        near = [z for s_, z in ground if abs(s_ - s) <= every / 2.0] or \
            [min(ground, key=lambda g: abs(g[0] - s))[1]]
        out.append((length if k == n else round(s, 3), round(sum(near) / len(near) + raise_by, 3),
                    0.0 if k in (0, n) else vc))
    return out


def analyse(shots: list[Shot], axis: list, pvis: list, settings: Settings,
            tin: Optional[T.Tin] = None, hcurves: Optional[list] = None) -> Analysis:
    """Everything the panel shows, from the shots, the axis, the PVIs
    ``[(station, elevation, vertical-curve length)]`` and the settings.
    ``hcurves`` are the horizontal curves of an axis designed through PI
    stakes (:func:`alignment_from_pis`); otherwise read off the axis."""
    if len(axis) < 2:
        raise ValueError("ยังไม่มีแนวศูนย์กลางทาง (ต้องมีจุดรหัส CL อย่างน้อย 2 จุด "
                         "หรือเลือกเส้นในโมเดล)")
    tin = tin or build_tin(shots, settings.max_edge)
    if not tin.triangles:
        raise ValueError("สร้างพื้นผิว TIN ไม่ได้ (จุดน้อยหรืออยู่ในแนวเดียวกัน)")
    warnings = []
    pvis = sorted([(float(s), float(z), float(v or 0.0)) for s, z, v in pvis], key=lambda p: p[0])
    # a table shows stations to the millimetre: the first and last PVI
    # that close to the axis's ends are its ends, or the end section
    # falls past the grade and loses its design
    length = A.polyline_length(axis)
    if hcurves is None:
        # จ34: a surveyed axis — its curves drawn as true arcs, not the
        # chords between the shots; a PVI at the old end stays at the end
        axis, hcurves = smooth_axis(axis, A.horizontal_curves(axis))
        new = A.polyline_length(axis)
        if pvis and abs(pvis[-1][0] - length) < 0.01:
            pvis[-1] = (new,) + pvis[-1][1:]
        length = new
    if pvis and abs(pvis[0][0]) < 0.01:
        pvis[0] = (0.0,) + pvis[0][1:]
    if pvis and abs(pvis[-1][0] - length) < 0.01:
        pvis[-1] = (length,) + pvis[-1][1:]
    grade: list = []
    curves: list = []
    if len(pvis) >= 2:
        base = [(s, z) for s, z, _v in pvis]
        lengths = [v for _s, _z, v in pvis]
        curves = P.vertical_curves(base, lengths)
        grade = P.grade_with_curves(base, lengths)
        for (s, _z, v) in pvis:
            c = next((c for c in curves if abs(c.s - s) < 1e-9), None)
            if v > 0 and c is not None and c.length < v - 1e-6:
                warnings.append(f"โค้งดิ่งที่ {A.format_station(s, 3)} ยาวเกินช่วงทาง "
                                f"ลดเหลือ {c.length:.3f} ม.")
        if float(getattr(settings, "speed", 0) or 0) > 0:      # ข้อ 64: the least length by the stopping sight distance
            from core import wanic_road_vc as VC
            for s_, kind, L_, need, A_ in VC.check(curves, settings.speed):
                warnings.append(f"โค้งดิ่งที่ {A.format_station(s_, 3)} ({kind} A = {A_:.2f}%) ยาว {L_:.0f} ม. "
                                f"สั้นกว่าค่าต่ำสุด {need:.0f} ม. ที่ {float(settings.speed):g} กม./ชม. ({VC.SOURCE})")
    else:
        warnings.append("ยังไม่มีเส้นระดับออกแบบ (ต้องมี PVI อย่างน้อย 2 จุด) "
                        "— แสดงเฉพาะระดับดินเดิม")
    hcurves = list(hcurves)
    plan = superelevation_plan(hcurves, settings) if float(getattr(settings, "speed", 0) or 0) > 0 else []
    for c in plan:
        warnings += [f"โค้ง {c.number}: {n}" for n in c.notes]
    prof = P.ground_profile(tin, axis, settings.step)
    length = A.polyline_length(axis)
    keys = {round(s_, 3): (s_, lab) for s_, lab in key_stations(plan) if 0.0 < s_ < length}
    marks = []
    for st in A.stations(axis, settings.step):
        regular = abs(st.s / settings.step - round(st.s / settings.step)) < 1e-6
        if not regular and st.s > 1e-6 and abs(st.s - length) > 1e-6:
            continue
        marks.append((st.s, st, ""))
    for s_, lab in keys.values():
        hit = next((i for i, m in enumerate(marks) if abs(m[0] - s_) < 0.05), None)
        if hit is not None:
            marks[hit] = (marks[hit][0], marks[hit][1], lab)
        else:
            marks.append((s_, A.point_at(axis, s_), lab))
    marks.sort(key=lambda m: m[0])
    sections = []
    for s_, st, lab in marks:
        ground = P.cross_section(tin, st, settings.half_width, settings.sample)
        if len(ground) < 2:
            warnings.append(f"สถานี {A.format_station(s_, 3)} อยู่นอกพื้นผิว — ข้าม")
            continue
        template = template_at(settings, plan, s_)
        zd = P.grade_at(grade, s_) if grade else None
        design = P.design_section(ground, zd, template) if zd is not None else None
        form = formation(design, template, settings.structure) if design else None
        cut, fill = P.areas(ground, form) if design else (0.0, 0.0)
        sections.append(Section(s_, ground, design, P._z_on(ground, 0.0), zd, cut, fill, form,
                                lab, template.se))
    rows = _earthworks(tin, axis, grade, settings, plan) if grade else []
    xs = [p[0] for p in tin.points]
    ys = [p[1] for p in tin.points]
    zs = [p[2] for p in tin.points]
    origin = (math.floor(min(xs) / 100.0) * 100.0, math.floor(min(ys) / 100.0) * 100.0,
              math.floor(min(zs)))
    return Analysis(axis, tin, pvis, grade, curves, prof, sections, rows, settings, origin,
                    warnings, hcurves, plan)


# -- 5. the outputs -------------------------------------------------------------------------

def terrain_mesh(an: Analysis) -> list:
    """The TIN as triangles of local (x, y, z) about the origin."""
    ox, oy, oz = an.origin
    pts = [(x - ox, y - oy, z - oz) for x, y, z in an.tin.points]
    return [(pts[a], pts[b], pts[c]) for a, b, c in an.tin.triangles]


def _fixed(design: list, template: P.Template) -> list:
    """The design section with exactly one daylight point each side (the
    edge itself repeated when a side has none), so consecutive sections
    have as many points and can be lofted."""
    top = template.top(0.0)
    want = len(top) + 2
    if len(design) == want:
        return design
    left = design[0] if len(design) > len(top) and design[0][0] < top[0][0] - 1e-9 else None
    core = design[1:] if left is not None else design
    right = core[-1] if len(core) > len(top) else None
    core = core[:-1] if right is not None else core
    return [left or core[0]] + core + [right or core[-1]]


def corridor_mesh(an: Analysis, step: float = 5.0) -> list:
    """The finished road and its side slopes as triangles (local
    coordinates), lofted between design sections every ``step`` metres."""
    if not an.grade:
        return []
    template = an.settings.template()
    ox, oy, oz = an.origin
    rings = []
    s = 0.0
    length = an.length
    marks = []
    while s < length - 1e-6:
        marks.append(s)
        s += step
    marks.append(length)
    for s in marks:
        st = A.point_at(an.axis, s)
        zd = P.grade_at(an.grade, s)
        if zd is None:
            rings.append(None)
            continue
        ground = P.cross_section(an.tin, st, an.settings.half_width, an.settings.sample)
        if len(ground) < 2:
            rings.append(None)
            continue
        template = template_at(an.settings, an.se_plan, s)
        design = _fixed(P.design_section(ground, zd, template), template)
        ring = []
        for o, z in design:
            x, y = st.offset_point(o)
            ring.append((x - ox, y - oy, z - oz))
        rings.append(ring)
    tris = []
    for r0, r1 in zip(rings, rings[1:]):
        if r0 is None or r1 is None or len(r0) != len(r1):
            continue
        for k in range(len(r0) - 1):
            a, b, c, d = r0[k], r0[k + 1], r1[k + 1], r1[k]
            for tri in ((a, b, c), (a, c, d)):
                if _area3(*tri) > 1e-8:
                    tris.append(tri)
    return tris


def _area3(a, b, c) -> float:
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    return math.sqrt((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2) / 2


def earthworks_csv(an: Analysis) -> str:
    out = ["สถานี,ระดับดินเดิม,ระดับออกแบบ,พื้นที่ดินตัด (ม²),พื้นที่ดินถม (ม²),"
           "ปริมาตรดินตัด (ม³),ปริมาตรดินถม (ม³),ดินตัดสะสม (ม³),ดินถมสะสม (ม³),สุทธิสะสม (ม³)"]
    for r in an.rows:
        out.append(",".join([
            A.format_station(r.s, 3), "" if r.z_ground is None else f"{r.z_ground:.3f}",
            "" if r.z_design is None else f"{r.z_design:.3f}", f"{r.cut_area:.3f}",
            f"{r.fill_area:.3f}", f"{r.cut_volume:.3f}", f"{r.fill_volume:.3f}",
            f"{r.cut_total:.3f}", f"{r.fill_total:.3f}", f"{r.mass:.3f}"]))
    out.append(f"รวม,,,,,{sum(r.cut_volume for r in an.rows):.3f},{sum(r.fill_volume for r in an.rows):.3f},"
               f"{an.cut_total:.3f},{an.fill_total:.3f},{an.cut_total - an.fill_total:.3f}")
    out.append("")
    out.append("สรุป,ปริมาณ,หน่วย")
    for item, q, unit in earthworks_summary(an)[:3]:
        out.append(f"{item},{q:.3f},{unit}")
    return "\n".join(out) + "\n"


def _aci(colour) -> int:
    """The nearest of a few AutoCAD colours for an (r, g, b) in 0..1."""
    table = {1: (1, 0, 0), 2: (1, 1, 0), 3: (0, 1, 0), 4: (0, 1, 1), 5: (0, 0, 1), 6: (1, 0, 1),
             7: (1, 1, 1), 8: (0.5, 0.5, 0.5), 9: (0.75, 0.75, 0.75), 30: (1, 0.5, 0),
             32: (0.65, 0.33, 0), 40: (1, 0.75, 0), 42: (0.65, 0.5, 0), 250: (0.2, 0.2, 0.2)}
    return min(table, key=lambda k: sum((a - b) ** 2 for a, b in zip(table[k], colour)))


def dxf_document(an: Analysis, hscale: float = 1.0, vscale: float = 10.0,
                 text_height: float = 2.0, columns: int = 3, section_text: float = 0.35):
    """An ezdxf document with the plan (axis, stations, section lines and
    the horizontal curves' PI / PC / PT and data), the profile (grid,
    ground, grade with its vertical curves and PVI labels, bands), every
    cross section at true scale with its pavement layers, labels and
    areas, and the pavement quantities -- one drawing unit a metre (the
    profile's vertical exaggerated). Text is in the WANIC-TH style
    (Tahoma), which has Thai glyphs, so Thai reads in any CAD."""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment

    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 6
    if "WANIC-TH" not in doc.styles:
        doc.styles.add("WANIC-TH", font="tahoma.ttf")
    msp = doc.modelspace()
    layers = {"WANIC-แนวทาง": 7, "WANIC-สถานี": 1, "WANIC-โค้งราบ": 4, "WANIC-ดินเดิม": 3,
              "WANIC-ออกแบบ": 1, "WANIC-คันทาง": 6, "WANIC-กริด": 8, "WANIC-ข้อความ": 7}
    pave = an.settings.pavement_layers()
    for k, (name, _t, colour) in enumerate(pave):
        layers[f"WANIC-ชั้นทาง-{k + 1}"] = _aci(colour)
    for name, color in layers.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    h = text_height

    def text(s, pos, height=h, rot=0.0, align="MIDDLE_CENTER", layer="WANIC-ข้อความ"):
        t = msp.add_text(s, height=height, dxfattribs={"layer": layer, "rotation": rot,
                                                       "style": "WANIC-TH"})
        t.set_placement(pos, align=getattr(TextEntityAlignment, align))

    def line(a, b, layer="WANIC-กริด"):
        msp.add_line(a, b, dxfattribs={"layer": layer})

    def poly(pts, layer, closed=False):
        if len(pts) >= 2:
            msp.add_lwpolyline(pts, close=closed, dxfattribs={"layer": layer})

    ox, oy = an.origin[0], an.origin[1]
    # -- the plan, in its true place
    poly(an.axis, "WANIC-แนวทาง")
    hw = an.settings.half_width
    for st in A.stations(an.axis, an.settings.step):
        if abs(st.s / an.settings.step - round(st.s / an.settings.step)) > 1e-6:
            continue
        line(st.offset_point(-hw), st.offset_point(hw), "WANIC-สถานี")
        label = A.format_station(st.s, 0)
        rot = (st.angle + 90.0) % 360.0
        if 90.0 < rot <= 270.0:
            rot -= 180.0
        text(label, st.offset_point(-(hw + h + 0.45 * h * len(label))), h, rot)
    for c in an.hcurves:
        if c.radius > 0:
            line(c.pc, c.pi, "WANIC-โค้งราบ")
            line(c.pi, c.pt, "WANIC-โค้งราบ")
            for point, name, s_ in ((c.pc, "PC", c.s_pc), (c.pt, "PT", c.s_pt)):
                msp.add_circle(point, 0.4 * h, dxfattribs={"layer": "WANIC-โค้งราบ"})
                text(f"{name} STA. {A.format_station(s_, 3)}", (point[0], point[1] - 1.5 * h),
                     0.8 * h, layer="WANIC-โค้งราบ")
        msp.add_circle(c.pi, 0.5 * h, dxfattribs={"layer": "WANIC-โค้งราบ"})
        mid = ((c.pc[0] + c.pt[0]) / 2.0, (c.pc[1] + c.pt[1]) / 2.0)
        ux, uy = c.pi[0] - mid[0], c.pi[1] - mid[1]
        n = math.hypot(ux, uy) or 1.0
        x0, y0 = c.pi[0] + ux / n * 8 * h + 2 * h, c.pi[1] + uy / n * 8 * h + 6 * h
        for k, s_ in enumerate(curve_table_lines(c)):
            text(s_, (x0, y0 - k * 1.5 * h), h, align="MIDDLE_LEFT", layer="WANIC-โค้งราบ")
    # -- the profile, below the plan's extents
    zs = [p.z for p in an.profile if p.z is not None] + [z for _s, z in an.grade]
    if not zs:
        return doc
    datum = math.floor(min(zs)) - 1.0
    top = math.ceil(max(zs)) + 1.0
    x0 = ox
    y0 = oy - (top - datum) * vscale - 40.0 * h
    band = 9.0 * h
    length = an.length

    def pd(s, z):
        return (x0 + s * hscale, y0 + (z - datum) * vscale)
    level = datum
    while level <= top + 1e-9:
        y = pd(0, level)[1]
        line((x0, y), (x0 + length * hscale, y))
        text(f"{level:.3f}", (x0 - h, y), 0.8 * h, align="MIDDLE_RIGHT")
        text(f"{level:.3f}", (x0 + length * hscale + h, y), 0.8 * h, align="MIDDLE_LEFT")
        level += 1.0
    yb = y0 - 3 * band
    last = -1e9
    for p in an.profile:
        x = pd(p.s, datum)[0]
        line((x, yb), (x, pd(0, top)[1]))
        if x - last < 1.6 * h:
            continue
        last = x
        text(A.format_station(p.s, 3), (x, yb + 0.5 * band), 0.8 * h, 90.0)
        if p.z is not None:
            text(f"{p.z:.3f}", (x, yb + 1.5 * band), 0.8 * h, 90.0)
        zd = P.grade_at(an.grade, p.s) if an.grade else None
        if zd is not None:
            text(f"{zd:.3f}", (x, yb + 2.5 * band), 0.8 * h, 90.0)
    for k, title in enumerate(("สถานี", "ระดับดินเดิม", "ระดับออกแบบ", "")):
        line((x0 - 14 * h, yb + k * band), (x0 + length * hscale, yb + k * band))
        if title:
            text(title, (x0 - 13 * h, yb + (k + 0.5) * band), 0.8 * h, align="MIDDLE_LEFT")
    # the horizontal curves along the profile: PC to PT marked over the bands
    for c in an.hcurves:
        if c.radius > 0:
            a, b = pd(c.s_pc, top), pd(c.s_pt, top)
            line((a[0], a[1] + 2 * h), (b[0], b[1] + 2 * h), "WANIC-โค้งราบ")
            text(f"PI-{c.number}  R = {c.radius:.3f}  Δ = {A.format_dms(c.delta)} {c.side}",
                 ((a[0] + b[0]) / 2, a[1] + 3.2 * h), 0.8 * h, layer="WANIC-โค้งราบ")
    poly([pd(p.s, p.z) for p in an.profile if p.z is not None], "WANIC-ดินเดิม")
    if an.grade:
        poly([pd(s, z) for s, z in an.grade], "WANIC-ออกแบบ")
        base = [(s, z) for s, z, _v in an.pvis]
        for (s0, z0), (s1, z1), g in zip(base, base[1:], P.grade_slopes(base)):
            a, b = pd(s0, z0), pd(s1, z1)
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            text(f"G = {g:+.3f} %", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 1.5 * h), h, ang)
        for c in an.curves:
            x, y = pd(c.s, c.z)
            line((x, y), (x, y + 14 * h), "WANIC-ข้อความ")
            for k, s_ in enumerate((f"PVI STA. {A.format_station(c.s, 3)}", f"ELEV. = {c.z:.3f}",
                                    f"VC. = {c.length:.3f}", f"MO. = {c.middle_ordinate:+.3f}")):
                text(s_, (x + 0.6 * h, y + 14 * h - (k + 0.5) * 1.3 * h), h, align="MIDDLE_LEFT")
    text(f"รูปตัดตามยาว   ราบ 1:{1000 / hscale:g}   ดิ่ง 1:{1000 / vscale:g}",
         (x0, pd(0, top)[1] + 6 * h), 1.5 * h, align="MIDDLE_LEFT")
    # -- the cross sections at true scale, under the profile's bands
    t = section_text
    cell_w = 2 * hw + 18 * t + 14 * t
    cell_h = 0.0
    for sec in an.sections:
        zz = [z for _o, z in sec.ground] + ([z for _o, z in sec.design] if sec.design else [])
        cell_h = max(cell_h, (math.ceil(max(zz)) - math.floor(min(zz)) + 2) + 14 * t)
    ytop = yb - 10 * h
    for k, sec in enumerate(an.sections):
        col, row = k % columns, k // columns
        zz = [z for _o, z in sec.ground] + ([z for _o, z in sec.design] if sec.design else [])
        if sec.formation:
            zz += [z for _o, z in sec.formation]
        sd = math.floor(min(zz)) - 1.0
        cx = x0 + col * cell_w + hw + 6 * t
        cy = ytop - (row + 1) * cell_h + 8 * t

        def sp(o, z, cx=cx, cy=cy, sd=sd):
            return (cx + o, cy + (z - sd))
        st_top = math.ceil(max(zz)) + 1.0
        line(sp(-hw, sd), sp(hw, sd))
        line(sp(-hw, sd), sp(-hw, st_top))
        level = sd
        while level <= st_top + 1e-9:
            line(sp(-hw - 0.4, level), sp(-hw, level))
            text(f"{level:.0f}", sp(-hw - 0.6, level), t, align="MIDDLE_RIGHT")
            level += 1.0
        line(sp(0, sd), sp(0, st_top), "WANIC-ออกแบบ")
        poly([sp(o, z) for o, z in sec.ground], "WANIC-ดินเดิม")
        text(f"STA. {A.format_station(sec.s, 3)}", (cx, cy - 2.2 * t), 1.3 * t)
        if sec.z_ground is not None:
            text(f"NGL = {sec.z_ground:.3f}", (cx, cy - 4.2 * t), t)
        if sec.design:
            poly([sp(o, z) for o, z in sec.design], "WANIC-ออกแบบ")
            if sec.formation and pave:
                poly([sp(o, z) for o, z in sec.formation], "WANIC-คันทาง")
                tpl = template_at(an.settings, an.se_plan, sec.s)
                for j, (_name, outline, _c) in enumerate(layer_polygons(sec.design, tpl, pave)):
                    poly([sp(o, z) for o, z in outline], f"WANIC-ชั้นทาง-{j + 1}", closed=True)
            # left edge ends at its point, right edge starts at its, the
            # axis above both: three numbers 6 m apart never run together
            half = an.settings.width / 2.0
            for o, dx, dy, align in ((-half, -0.2, 1.0, "BOTTOM_RIGHT"), (0.0, 0.0, 2.6, "BOTTOM_CENTER"),
                                     (half, 0.2, 1.0, "BOTTOM_LEFT")):
                z = P._z_on(sec.design, o)
                if z is not None:
                    q = sp(o, z)
                    text(f"{z:.3f}", (q[0] + dx, q[1] + dy * t), t, align=align)
            xr = cx + hw + 1.0
            text(f"ดินตัด  {sec.cut:.3f} ม²", (xr, cy + 3.0 * t), t, align="MIDDLE_LEFT")
            text(f"ดินถม  {sec.fill:.3f} ม²", (xr, cy + 1.4 * t), t, align="MIDDLE_LEFT")
    # -- the pavement: legend and quantities beside the first section row
    if pave:
        qx, qy = x0 + columns * cell_w + 4 * h, ytop - 2 * h
        title = PAVEMENTS.get(an.settings.pavement, ("กำหนดเอง",))[0]
        text(f"โครงสร้างชั้นทาง: {title}", (qx, qy), h, align="MIDDLE_LEFT")
        text(f"ผิวทางกว้าง {an.settings.width:.2f} ม. ไหล่ทางข้างละ {an.settings.shoulder:.2f} ม. "
             f"ยาว {an.designed_length:,.3f} ม.", (qx, qy - 1.8 * h), 0.8 * h, align="MIDDLE_LEFT")
        for j, (name, th, w, vol, area) in enumerate(an.layer_quantities()):
            y = qy - (j + 2) * 1.8 * h - h
            msp.add_lwpolyline([(qx, y - 0.5 * h), (qx + 2 * h, y - 0.5 * h), (qx + 2 * h, y + 0.5 * h),
                                (qx, y + 0.5 * h)], close=True,
                               dxfattribs={"layer": f"WANIC-ชั้นทาง-{j + 1}"})
            extra = f"  (พื้นที่ผิว {area:,.2f} ม²)" if j == 0 else ""
            text(f"{name}  หนา {th:.3f} ม.  ปริมาตร {vol:,.2f} ม³{extra}", (qx + 3 * h, y), 0.8 * h,
                 align="MIDDLE_LEFT")
    return doc


def curve_table_lines(c) -> list:
    """The data block of a horizontal curve, the way a road plan writes it."""
    fs = A.format_station
    head = f"PI-{c.number}  STA. {fs(c.s_pi, 3)}"
    if c.radius <= 0:
        return [head, f"Δ = {A.format_dms(c.delta)} {c.side}", "(จุดหักมุม ไม่มีโค้ง)"]
    return [head, f"Δ = {A.format_dms(c.delta)} {c.side}", f"R = {c.radius:.3f} ม.",
            f"T = {c.tangent:.3f} ม.", f"L = {c.length:.3f} ม.", f"E = {c.external:.3f} ม.",
            f"M = {c.middle_ordinate:.3f} ม.", f"PC STA. {fs(c.s_pc, 3)}", f"PT STA. {fs(c.s_pt, 3)}"]


# -- 6. on the globe: UTM to WGS84, Google Earth, the place's name -------------------------

#: Ellipsoids of the grids a Thai survey comes in (a, 1/f).
ELLIPSOIDS = {"WGS84": (6378137.0, 298.257223563),
              "Indian1975": (6377276.345, 300.8017)}          # Everest 1830
#: Indian 1975 to WGS84, the three-parameter shift Thai agencies use (m).
INDIAN1975_TO_WGS84 = (204.4798, 837.8940, 294.7765)
#: (label, zone, datum) offered by the panel; a Thai survey is zone 47
#: west of 102°E (most of the country) and 48 east of it.
GRIDS = (("UTM WGS84 โซน 47N", 47, "WGS84"), ("UTM WGS84 โซน 48N", 48, "WGS84"),
         ("UTM Indian 1975 โซน 47N", 47, "Indian1975"), ("UTM Indian 1975 โซน 48N", 48, "Indian1975"))
THAILAND = (5.5, 20.6, 97.3, 105.7)                            # lat, lat, lon, lon


def _tm_inverse(e: float, n: float, zone: int, a: float, inv_f: float) -> tuple:
    """UTM (northern hemisphere) to (lat, lon) degrees on the ellipsoid
    (a, 1/f) -- Snyder's Transverse Mercator inverse."""
    f = 1.0 / inv_f
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    k0 = 0.9996
    x = e - 500000.0
    m = n / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    c1 = ep2 * math.cos(phi1) ** 2
    t1 = math.tan(phi1) ** 2
    n1 = a / math.sqrt(1 - e2 * math.sin(phi1) ** 2)
    r1 = a * (1 - e2) / (1 - e2 * math.sin(phi1) ** 2) ** 1.5
    d = x / (n1 * k0)
    lat = phi1 - (n1 * math.tan(phi1) / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    lon = lon0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120) \
        / math.cos(phi1)
    return math.degrees(lat), math.degrees(lon)


def _shift(lat: float, lon: float, src, dst, d) -> tuple:
    """A three-parameter datum shift through geocentric XYZ."""
    def to_xyz(lat, lon, a, inv_f):
        f = 1 / inv_f
        e2 = f * (2 - f)
        la, lo = math.radians(lat), math.radians(lon)
        nn = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
        return (nn * math.cos(la) * math.cos(lo), nn * math.cos(la) * math.sin(lo),
                nn * (1 - e2) * math.sin(la))
    x, y, z = to_xyz(lat, lon, *src)
    x, y, z = x + d[0], y + d[1], z + d[2]
    a, inv_f = dst
    f = 1 / inv_f
    e2 = f * (2 - f)
    lo = math.atan2(y, x)
    p = math.hypot(x, y)
    la = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        nn = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
        la = math.atan2(z + e2 * nn * math.sin(la), p)
    return math.degrees(la), math.degrees(lo)


def utm_to_wgs84(e: float, n: float, zone: int = 47, datum: str = "WGS84") -> tuple:
    """(lat, lon) WGS84 -- what Google Earth reads -- of a UTM point on
    the given zone (northern hemisphere) and datum."""
    lat, lon = _tm_inverse(e, n, zone, *ELLIPSOIDS[datum])
    if datum == "Indian1975":
        lat, lon = _shift(lat, lon, ELLIPSOIDS["Indian1975"], ELLIPSOIDS["WGS84"],
                          INDIAN1975_TO_WGS84)
    return lat, lon


def in_thailand(lat: float, lon: float) -> bool:
    return THAILAND[0] <= lat <= THAILAND[1] and THAILAND[2] <= lon <= THAILAND[3]


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def kml_document(axis: list, settings: Settings, zone: int = 47, datum: str = "WGS84",
                 an: Optional[Analysis] = None, shots: Optional[list] = None,
                 place: str = "", name: str = "ออกแบบถนน WANIC") -> str:
    """A KML for Google Earth: the axis, the edges and surface of the road,
    the stations with their section lines (with NGL, design elevation and
    cut/fill when analysed), the horizontal curves' PI / PC / PT with their
    data, and the survey points (hidden at first) -- all converted from
    the survey's UTM grid to WGS84 and clamped to the ground."""
    def ll(p):
        lat, lon = utm_to_wgs84(p[0], p[1], zone, datum)
        return f"{lon:.8f},{lat:.8f},0"

    def line(pts, style, title, visible=1):
        return (f"<Placemark><name>{_esc(title)}</name><visibility>{visible}</visibility>"
                f"<styleUrl>#{style}</styleUrl><LineString><tessellate>1</tessellate>"
                f"<altitudeMode>clampToGround</altitudeMode><coordinates>"
                + " ".join(ll(p) for p in pts) + "</coordinates></LineString></Placemark>")

    def point(p, title, style, desc="", visible=1):
        return (f"<Placemark><name>{_esc(title)}</name><visibility>{visible}</visibility>"
                f"<description>{_esc(desc)}</description><styleUrl>#{style}</styleUrl>"
                f"<Point><coordinates>{ll(p)}</coordinates></Point></Placemark>")

    length = A.polyline_length(axis)
    half = settings.width / 2.0
    edge = half + settings.shoulder
    dense = []
    s = 0.0
    while s < length:
        dense.append(A.point_at(axis, s))
        s += 5.0
    dense.append(A.point_at(axis, length))
    left = [st.offset_point(-edge) for st in dense]
    right = [st.offset_point(edge) for st in dense]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
           f"<name>{_esc(name)}</name>",
           f"<description>{_esc(place)}  ระบบพิกัดสำรวจ: UTM {datum} โซน {zone}N · "
           f"แนวทางยาว {length:,.3f} ม. · {_esc(PAVEMENTS.get(settings.pavement, ('',))[0])}"
           "</description>",
           '<Style id="axis"><LineStyle><color>ff0000ff</color><width>3</width></LineStyle></Style>',
           '<Style id="edge"><LineStyle><color>ff00ffff</color><width>2</width></LineStyle></Style>',
           '<Style id="road"><LineStyle><color>ff00ffff</color><width>1</width></LineStyle>'
           '<PolyStyle><color>6600a5ff</color></PolyStyle></Style>',
           '<Style id="section"><LineStyle><color>ffffffff</color><width>1</width></LineStyle></Style>',
           '<Style id="sta"><IconStyle><scale>0.5</scale><Icon><href>'
           'http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png</href></Icon></IconStyle>'
           '<LabelStyle><scale>0.8</scale></LabelStyle></Style>',
           '<Style id="pi"><IconStyle><color>ffffff00</color><scale>1.0</scale><Icon><href>'
           'http://maps.google.com/mapfiles/kml/shapes/triangle.png</href></Icon></IconStyle></Style>',
           '<Style id="shot"><IconStyle><scale>0.35</scale><Icon><href>'
           'http://maps.google.com/mapfiles/kml/shapes/shaded_dot.png</href></Icon></IconStyle>'
           '<LabelStyle><scale>0</scale></LabelStyle></Style>']
    out.append("<Folder><name>ถนน</name>")
    out.append(line(axis, "axis", "แนวศูนย์กลางทาง"))
    out.append(line(left, "edge", "ขอบไหล่ทางซ้าย"))
    out.append(line(right, "edge", "ขอบไหล่ทางขวา"))
    ring = left + list(reversed(right)) + [left[0]]
    out.append('<Placemark><name>ผิวทาง</name><styleUrl>#road</styleUrl><Polygon><tessellate>1</tessellate>'
               '<altitudeMode>clampToGround</altitudeMode><outerBoundaryIs><LinearRing><coordinates>'
               + " ".join(ll(p) for p in ring) + "</coordinates></LinearRing></outerBoundaryIs></Polygon>"
               "</Placemark>")
    out.append("</Folder><Folder><name>สถานีและแนวรูปตัด</name>")
    by_s = {round(sec.s, 3): sec for sec in an.sections} if an else {}
    for st in A.stations(axis, settings.step):
        if abs(st.s / settings.step - round(st.s / settings.step)) > 1e-6 and \
                abs(st.s - length) > 1e-6 and st.s > 1e-6:
            continue
        label = A.format_station(st.s, 3)
        desc = f"สถานี {label}"
        sec = by_s.get(round(st.s, 3))
        if sec is not None:
            if sec.z_ground is not None:
                desc += f" · ระดับดินเดิม {sec.z_ground:.3f}"
            if sec.z_design is not None:
                desc += f" · ระดับออกแบบ {sec.z_design:.3f} · ดินตัด {sec.cut:.3f} ม² · ดินถม {sec.fill:.3f} ม²"
        out.append(point((st.x, st.y), A.format_station(st.s, 0), "sta", desc))
        out.append(line([st.offset_point(-settings.half_width), st.offset_point(settings.half_width)],
                        "section", f"รูปตัด {label}"))
    out.append("</Folder><Folder><name>โค้งราบ</name>")
    for c in (an.hcurves if an else A.horizontal_curves(axis)):
        desc = " · ".join(curve_table_lines(c))
        out.append(point(c.pi, f"PI-{c.number}", "pi", desc))
        if c.radius > 0:
            out.append(point(c.pc, f"PC {A.format_station(c.s_pc, 3)}", "sta", desc))
            out.append(point(c.pt, f"PT {A.format_station(c.s_pt, 3)}", "sta", desc))
            out.append(line([c.pc, c.pi, c.pt], "section", f"เส้นสัมผัส PI-{c.number}"))
    out.append("</Folder>")
    if shots:
        out.append("<Folder><name>จุดสำรวจ</name><visibility>0</visibility>")
        for sh in shots:
            out.append(point((sh.e, sh.n), sh.name, "shot",
                             f"{sh.name} E {sh.e:.3f} N {sh.n:.3f} Z {sh.z:.3f} {sh.code}", visible=0))
        out.append("</Folder>")
    out.append("</Document></kml>")
    return "\n".join(out)


def axis_centre_wgs84(axis: list, zone: int = 47, datum: str = "WGS84") -> tuple:
    """(lat, lon) of the middle of the axis."""
    st = A.point_at(axis, A.polyline_length(axis) / 2.0)
    return utm_to_wgs84(st.x, st.y, zone, datum)


def earth_web_url(lat: float, lon: float, distance: float = 1500.0) -> str:
    """Google Earth on the web, over the site, tilted so the ground reads."""
    return f"https://earth.google.com/web/@{lat:.7f},{lon:.7f},100a,{distance:.0f}d,35y,0h,45t,0r"


def reverse_geocode_url(lat: float, lon: float) -> str:
    return ("https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=14&addressdetails=1"
            f"&accept-language=th&lat={lat:.7f}&lon={lon:.7f}")


def parse_place(data: dict) -> dict:
    """จังหวัด / อำเภอ / ตำบล from a Nominatim reverse answer (OpenStreetMap's
    Thai boundaries: province = state, amphoe = county or city district,
    tambon = suburb, town, village or quarter)."""
    a = data.get("address") or {}

    def first(*keys):
        for k in keys:
            if a.get(k):
                return str(a[k])
        return ""
    province = first("state", "province", "city")
    district = first("county", "city_district", "district", "municipality")
    sub = first("suburb", "town", "village", "quarter", "hamlet", "neighbourhood")
    clean = lambda s, *pre: next((s[len(p):].strip() for p in pre if s.startswith(p)), s)
    return {"province": clean(province, "จังหวัด", "จ."),
            "district": clean(district, "อำเภอ", "เขต", "อ."),
            "subdistrict": clean(sub, "ตำบล", "แขวง", "ต."),
            "display": str(data.get("display_name", ""))}


def place_text(place: dict) -> str:
    parts = []
    if place.get("subdistrict"):
        parts.append(f"ต.{place['subdistrict']}")
    if place.get("district"):
        parts.append(f"อ.{place['district']}")
    if place.get("province"):
        parts.append(f"จ.{place['province']}")
    return " ".join(parts) or place.get("display", "")


def reverse_geocode(lat: float, lon: float, timeout: float = 15.0) -> dict:
    """Ask OpenStreetMap's Nominatim which ตำบล / อำเภอ / จังหวัด the point
    is in (internet needed; their policy: a real User-Agent, a request at
    a time)."""
    import json as _json
    import urllib.request

    from core import branding

    req = urllib.request.Request(reverse_geocode_url(lat, lon), headers={
        "User-Agent": f"WANICNSURVEY/{getattr(branding, 'PRODUCT', 'WANIC')} road design",
        "Accept-Language": "th"})
    with urllib.request.urlopen(req, timeout=timeout) as reply:
        return parse_place(_json.loads(reply.read().decode("utf-8")))


# -- 6. the 3D model's coordinates and its satellite ground ---------------------------------

def model_marks(an: Analysis, shots=None, every: float = 100.0, full: bool = False) -> list:
    """[((x, y, z) local, text)]: the benchmarks and PI/POT stakes, the curves' PC/PT and the axis
    every ``every`` metres (on the design level where there is one) — the labels of the 3D model.
    Short, like a map (owner, 1 Dec: «เอาเส้น N E ออก ดูแล้วตาลาย»): «0+100», «PC-7», «BM-1»;
    ``full`` adds N E Z (the coordinate tables of the sheets carry them)."""
    ox, oy, oz = an.origin
    out = []

    def mark(e, n, z, head):
        out.append(((e - ox, n - oy, z - oz),
                    f"{head}  N {n:,.3f}  E {e:,.3f}  Z {z:,.3f}" if full else head))
    from core import wanic_road_sheets as RS
    seen = set()
    for s in RS.bench_marks(shots) + [s for s in (shots or []) if pi_code(s.code or "")]:
        if id(s) in seen:
            continue
        seen.add(id(s))
        mark(s.e, s.n, s.z, s.name)

    def on_axis(s, head):
        st = A.point_at(an.axis, s)
        z = P.grade_at(an.grade, s) if an.grade else None
        if z is None:
            z = an.tin.z_at(st.x, st.y)
        if z is not None:
            mark(st.x, st.y, z, head)
    L = an.length
    s = 0.0
    while s <= L + 1e-6:
        on_axis(s, A.format_station(s, 0) if not full else f"STA {A.format_station(s, 3)}")
        s += every
    if abs(L - (s - every)) > 1.0:
        on_axis(L, f"สิ้นสุด {A.format_station(L, 2)}" if not full else f"STA {A.format_station(L, 3)} (ปลายทาง)")
    for c in an.hcurves:
        if c.radius > 0:
            on_axis(c.s_pc, f"PC-{c.number}" if not full else f"PC-{c.number} {A.format_station(c.s_pc, 3)}")
            on_axis(c.s_pt, f"PT-{c.number}" if not full else f"PT-{c.number} {A.format_station(c.s_pt, 3)}")
    return out


def map_margin(an: Analysis) -> float:
    """The satellite ground around the road: 50–100 m a side."""
    return max(50.0, min(100.0, 0.06 * an.length))


def map_window(an: Analysis, margin: float = None) -> tuple:
    """(xmin, ymin, xmax, ymax) local: the survey and the axis, ``margin``
    metres more each way."""
    ox, oy, _oz = an.origin
    m = map_margin(an) if margin is None else margin
    xs = [p[0] for p in an.tin.points] + [p[0] for p in an.axis]
    ys = [p[1] for p in an.tin.points] + [p[1] for p in an.axis]
    return (min(xs) - ox - m, min(ys) - oy - m, max(xs) - ox + m, max(ys) - oy + m)


def fit_uv(samples: list) -> tuple:
    """Least squares (a, b, c, d, e, f) of u = a x + b y + c, v = d x + e y + f
    from [((x, y), (u, v))]."""
    import numpy as np
    A_ = np.array([[x, y, 1.0] for (x, y), _uv in samples])
    U = np.array([uv[0] for _xy, uv in samples])
    V = np.array([uv[1] for _xy, uv in samples])
    a, b, c = np.linalg.lstsq(A_, U, rcond=None)[0]
    d, e, f = np.linalg.lstsq(A_, V, rcond=None)[0]
    return float(a), float(b), float(c), float(d), float(e), float(f)


def uv_to_local(fit: tuple, u: float, v: float) -> tuple:
    a, b, c, d, e, f = fit
    det = a * e - b * d
    return ((e * (u - c) - b * (v - f)) / det, (-d * (u - c) + a * (v - f)) / det)


def map_fit(an: Analysis, view, zone: int = 47, datum: str = "WGS84") -> tuple:
    """The local (x, y) → image (u, v) of a satellite window (v up, 0 at the
    image's bottom, as the renderer uploads pictures), fitted on a 5 × 5
    grid over the map window."""
    from core import wanic_sitemap as M
    ox, oy, _oz = an.origin
    x0, y0, x1, y1 = map_window(an)
    samples = []
    for i in range(5):
        for j in range(5):
            x, y = x0 + (x1 - x0) * i / 4, y0 + (y1 - y0) * j / 4
            lat, lon = utm_to_wgs84(x + ox, y + oy, zone, datum)
            px, py = M.world_px(lat, lon, view.z)
            samples.append(((x, y), ((px - view.x0) / view.w_px, 1.0 - (py - view.y0) / view.h_px)))
    return fit_uv(samples)


# -- 7. the earthworks to Excel -------------------------------------------------------------

def earthworks_summary(an: Analysis) -> list:
    """[(item, quantity, unit)] — the totals the panel, the PDF and Excel show."""
    cut, fill = an.cut_total, an.fill_total
    rows = [("ปริมาตรดินขุด (ดินตัด) รวม", cut, "ลบ.ม."),
            ("ปริมาตรดินถม รวม", fill, "ลบ.ม.")]
    if cut >= fill:
        rows.append(("ดินขุดเหลือ ต้องขนทิ้ง (ขุด - ถม)", cut - fill, "ลบ.ม."))
    else:
        rows.append(("ดินถมที่ต้องนำมาจากแหล่งอื่น (ถม - ขุด)", fill - cut, "ลบ.ม."))
    rows.append(("ความยาวที่ออกแบบระดับ", an.designed_length, "ม."))
    for name, t, w, vol, area in an.layer_quantities():
        rows.append((f"{name} หนา {t:.3f} ม. กว้าง {w:.2f} ม.", vol, "ลบ.ม."))
    return rows


def earthworks_xlsx(an: Analysis, info=None) -> bytes:
    """A workbook: «สรุปปริมาณดิน» (the totals) and «ตารางปริมาณดิน» (every
    station) — the same numbers as the panel and the VT/QS sheets."""
    from core import wanic_takeoff as T
    info = dict(info or {})
    s1 = T._Sheet("สรุปปริมาณดิน", landscape=False)
    s1.widths = [8, 58, 18, 10]
    s1.add(["", "สรุปปริมาณงานดินขุด-ถม"], 2)
    if info.get("project"):
        s1.add(["", f"โครงการ: {info['project']}"], 0)
    s1.add(["", f"วิธีคำนวณ: {'Prismoidal' if an.settings.method == 'prismoidal' else 'Average end area'} "
                f"· รูปตัดทุก {an.settings.step:g} ม."], 0)
    s1.add(["ลำดับ", "รายการ", "ปริมาณ", "หน่วย"], 3)
    for i, (item, q, unit) in enumerate(earthworks_summary(an), 1):
        bold = i <= 3
        s1.add([i, item, round(q, 3), unit], styles=[8, 6 if bold else 4, 7 if bold else 5, 8])
    s1.add([])
    s1.add(["", "ลงชื่อ ................................ ผู้คำนวณ"], 10)
    s1.add(["", "(นายเวนิช ธัมมะวงษ์) วิศวกรสำรวจ"], 10)
    s2 = T._Sheet("ตารางปริมาณดิน")
    s2.widths = [14, 13, 13, 13, 13, 14, 14, 15, 15, 15]
    s2.add(["สถานี", "ระดับดินเดิม", "ระดับออกแบบ", "พท.ดินตัด ม²", "พท.ดินถม ม²", "ดินตัด ม³",
            "ดินถม ม³", "ดินตัดสะสม", "ดินถมสะสม", "สุทธิสะสม"], 3)
    for r in an.rows:
        s2.add([A.format_station(r.s, 3), None if r.z_ground is None else round(r.z_ground, 3),
                None if r.z_design is None else round(r.z_design, 3), round(r.cut_area, 3),
                round(r.fill_area, 3), round(r.cut_volume, 3), round(r.fill_volume, 3),
                round(r.cut_total, 3), round(r.fill_total, 3), round(r.mass, 3)],
               styles=[8] + [5] * 9)
    s2.add(["รวม", None, None, None, None, round(sum(r.cut_volume for r in an.rows), 3),
            round(sum(r.fill_volume for r in an.rows), 3), round(an.cut_total, 3),
            round(an.fill_total, 3), round(an.cut_total - an.fill_total, 3)], styles=[6] + [7] * 9)
    return T._xlsx([s1, s2])
