"""นำเข้าแบบแปลน PDF → โมเดล 3 มิติ (owner, 3 Dec: «สร้างการนำเข้าแบบแปลน pdf เมื่อนำเข้าแล้วให้สร้างเป็นโมเดล 3D … จากนั้น
ใช้เครื่องมือที่มีอยู่ทั้งหมดในโปรแกรมดำเนินการต่อได้ เช่น คำนวณโครงสร้าง BOQ ทุกอย่าง» · «และแยกเป็นชั้น ๆ»).

A vector floor-plan PDF (printed from a CAD program or this one) is read page by page into the building's own
data — rooms, doors, windows, one floor a page — and from there the model, the structure, the calculation, the
BOQ and the drawings are the program's own. What a page holds, by the usual drafting of a Thai house plan:

* walls — two parallel solid lines 7–30 cm apart (the wall's two faces); their centre line is the room edge;
* openings — a gap in a wall's line: a door when a swing arc is drawn in it, else a window;
* columns — small filled squares (12–60 cm), used to tie the floors together;
* room names — the text inside each room; the floor — «ชั้น N» in the page's title; the scale — «1:N».

Rooms come out as rectangles (the program's room): an L-shaped space is cut into rectangles along its walls'
lines. A scanned page (a picture, no lines) cannot be read — :func:`read_page` says so.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

PT_M = 25.4 / 72.0 / 1000.0          # metres of paper per PDF point
WALL_T = (0.07, 0.30)                # a wall's thickness range (m, in the building)
OPEN_W = (0.45, 3.20)                # an opening's width range
COL_W = (0.12, 0.60)                 # a column's side range
SNAP = 0.03                          # coordinates this close are one line

#: Thai private-use glyphs some PDF fonts give for the shifted marks → the real characters
_PUA = {0xF700: "ฐ", 0xF701: "ิ", 0xF702: "ี", 0xF703: "ึ", 0xF704: "ื",
        0xF705: "่", 0xF706: "้", 0xF707: "๊", 0xF708: "๋", 0xF709: "์",
        0xF70A: "่", 0xF70B: "้", 0xF70C: "๊", 0xF70D: "๋", 0xF70E: "์",
        0xF70F: "ญ", 0xF710: "ั", 0xF711: "ํ", 0xF712: "็", 0xF713: "่",
        0xF714: "้", 0xF715: "๊", 0xF716: "๋", 0xF717: "์", 0xF718: "ุ",
        0xF719: "ู", 0xF71A: "ฺ"}
_TH_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


_TONE_OF = {"\x19": "\u0e49", "'": "\u0e49", "#": "\u0e48", "!": "\u0e48", "4": "\u0e48", ",": "\u0e48",
            "\x90": "\u0e4a"}
#: a stray code right after a Thai consonant or an upper vowel and before another Thai letter
_TONE_STRAY = re.compile("([\u0e01-\u0e2e\u0e31\u0e34-\u0e37\u0e4d])([\x19'#!4,\x90])(?=[\u0e01-\u0e4e])")


_NAM = re.compile("(ห้อง|อาบ|ท่อ|ถัง|บ่อ|ราง|ระบาย|ประปา|เครื่องทำ|รางระบาย)นำ(?![\u0e48-\u0e4b])")


def clean(t: str) -> str:
    t = "".join(_PUA.get(ord(c), c) for c in str(t or ""))
    # a font whose glyphs are mapped to Latin-1 codes (Thai drawn with a remapped font): unreadable, not text
    if t and sum(1 for c in t if "\u0080" <= c <= "\u00ff") > 0.25 * len(t):
        return ""
    # Windows fonts (Tahoma): a no-break space for the space, and «น้ำ» read back as ํ + a control code + า
    # — the code stands where the raised tone mark was (Windows run 47066470610): ไม้โท is the usual one
    t = t.replace("ํ\x0bา", "้ำ")
    # Qt's own PDFs (WANICNSURVEY's drawings read back, owner 10 Dec): the raised tone marks of a subset font
    # come back as a stray code between two Thai letters — ไม้โท as \x19 or ', ไม้เอก as # ! 4 or , ,
    # ไม้ตรี as \x90 (พื้น ชั้น น้ำ · เครื่อง เลขที่ นั่ง · ปลั๊ก)
    t = _TONE_STRAY.sub(lambda m: m.group(1) + _TONE_OF[m.group(2)], t)
    t = "".join(" " if (c.isspace() or c == "\u00a0") else c for c in t if c in "\t\n " or c.isprintable()
                or c == "\u00a0")
    t = t.replace("ํา", "ำ").replace("ํ้า", "้ำ")
    # the tone mark dropped with no code left in its place («ห้องอาบนํา»): น้ำ after the words that take it
    t = _NAM.sub(r"\1น้ำ", t)
    return "".join(c for c in t if not 0xE000 <= ord(c) <= 0xF8FF).strip()


@dataclass
class Wall:
    axis: str                        # "x" (runs along x) / "y"
    c: float                         # the centre line's other coordinate
    a: float
    b: float
    t: float


@dataclass
class Page:
    index: int
    title: str = ""
    floor: int | None = None         # 0-based, from the title («ชั้น 2» → 1)
    scale: float = 100.0
    walls: list = field(default_factory=list)
    columns: list = field(default_factory=list)          # (x, y, side)
    rooms: list = field(default_factory=list)            # {"name", "x", "y", "w", "d"}
    openings: list = field(default_factory=list)        # {"type", "x", "y", "w", "h", "style"}
    fixtures: list = field(default_factory=list)        # sanitary / furniture: {"type" (catalog code), "x", "y", "dir"}
    elec: list = field(default_factory=list)            # {"type": light/switch/outlet/ac/panel, "x", "y"}
    runs: list = field(default_factory=list)            # {"type": supply/drain/soil/vent/conduit, "pts": [[x, y], …]}
    stairs: list = field(default_factory=list)          # {"x", "y" (the middle), "dir" (up: 0 +x 1 +y 2 −x 3 −y), "w", "type"}
    texts: list = field(default_factory=list)            # (x, y, text)
    grid: dict = field(default_factory=dict)            # {"1": x, "A": y …}
    raster: bool = False
    notes: list = field(default_factory=list)

    @property
    def is_plan(self) -> bool:
        return bool(self.rooms)


#: the longest gap in a wall line still taken as an opening of the room (a door / window the reader missed)
BRIDGE = 2.6
#: … and on the raster, where a window often fills the bay from column to column
RASTER_SPAN = 4.2


def rescale(p: Page, new: float) -> Page:
    """Everything read on ``p`` moved from its scale to ``new`` (the paper stays where it is)."""
    f = float(new) / float(p.scale or 100.0)
    for r in p.rooms:
        for k in ("x", "y", "w", "d"):
            r[k] = round(r[k] * f, 3)
    for o in p.openings:
        o["x"], o["y"] = round(o["x"] * f, 3), round(o["y"] * f, 3)
        if o.get("auto"):
            o["w"] = round(o["w"] * f, 2)
    for it in p.elec + p.fixtures + p.stairs:
        it["x"], it["y"] = round(it["x"] * f, 3), round(it["y"] * f, 3)
    for rn in p.runs:
        rn["pts"] = [[round(x * f, 3), round(y * f, 3)] for x, y in rn["pts"]]
    p.columns = [(x * f, y * f, s * f) for x, y, s in p.columns]
    p.texts = [(x * f, y * f, t) for x, y, t in p.texts]
    p.grid = {k: v * f for k, v in p.grid.items()}
    if getattr(p, "ref", None):
        p.ref = (p.ref[0] * f, p.ref[1] * f)
    p.scale = float(new)
    return p


def reread(path: str, p: Page, new: float) -> Page:
    """ข6 (owner 3 Dec): a plan read at the default 1:100 whose title block says another scale (read by
    OCR) — read again at that scale, so the rooms' sizes and the gap/size rules in metres are right;
    the floor, title and sheet number kept. A page the reader finds nothing on (traced by hand) is
    scaled instead."""
    try:
        q = read_page(path, p.index, float(new))
    except Exception:                                    # noqa: BLE001 - keep what there is
        q = None
    if q is None or not q.rooms:
        return rescale(p, new)
    q.floor = p.floor
    q.title = p.title or q.title
    for k in ("code", "has_text", "kind", "use", "is_auto", "ref"):
        if hasattr(p, k):
            setattr(q, k, getattr(p, k))
    q.notes.append(f"อ่านแปลนใหม่ตามมาตราส่วนในหัวกระดาษ 1:{float(new):g}")
    return q


def page_count(path: str) -> int:
    import pymupdf
    with pymupdf.open(path) as doc:
        return doc.page_count


def _scale_of(texts, default=100.0) -> float:
    """«1:100» / «1 : 50» / «มาตราส่วน 1:100» — the plan's (the most common one on the page)."""
    found = []
    for _x, _y, t in texts:
        for m in re.finditer(r"1\s*:\s*(\d{2,4})", t.translate(_TH_DIGITS)):
            v = float(m.group(1))
            if 20 <= v <= 500:
                found.append(v)
    if not found:
        return default
    return max(set(found), key=found.count)


def _floor_of(title: str):
    t = title.translate(_TH_DIGITS)
    # «ชัน» too: a PDF's text layer often drops the tone mark (review 24 Dec, item 21: «แปลนพืนชัน 1»)
    m = re.search(r"ช[ั]้?น(?:ที่)?\s*(\d+)", t) or re.search(r"(\d+)(?:st|nd|rd|th)?\s*FLOOR", t, re.I)
    if m:
        return max(int(m.group(1)) - 1, 0)
    if re.search(r"ชั้?นล่าง|GROUND", t, re.I):
        return 0
    return None


def _cluster(vals, tol=SNAP):
    vals = sorted(vals)
    out = []
    for v in vals:
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _snap(v, keys, tol=SNAP):
    best = min(keys, key=lambda k: abs(k - v)) if keys else v
    return best if abs(best - v) <= tol else v


def read_page(path: str, index: int, scale: float | None = None) -> Page:
    """Page ``index`` (0-based) read into walls, columns, openings and rooms, in metres of the building
    (x to the right, y up), at the page's own scale unless ``scale`` is given."""
    import pymupdf
    pg_ = Page(index)
    with pymupdf.open(path) as doc:
        pg = doc[index]
        H = pg.rect.height                               # the page as shown (rotated pages turned upright)
        Mrot = pg.rotation_matrix
        raw = pg.get_text("dict")
        texts_pt = []
        for b in raw.get("blocks") or []:
            for ln in b.get("lines") or []:
                t = clean("".join(s.get("text", "") for s in ln.get("spans") or []))
                if not t:
                    continue
                x0, y0, x1, y1 = pymupdf.Rect(ln["bbox"]) * Mrot
                size = max((s.get("size", 0) for s in ln.get("spans") or []), default=0)
                texts_pt.append(((x0 + x1) / 2, (y0 + y1) / 2, t, size))
        drawings = pg.get_drawings()
    pg_.scale = float(scale or _scale_of([(x, y, t) for x, y, t, _s in texts_pt]))
    k = PT_M * pg_.scale

    def Q(x, y):                                         # shown-page points → building metres
        return (x * k, (H - y) * k)

    def P(x, y):                                         # stored (unrotated) points → building metres
        q = pymupdf.Point(x, y) * Mrot
        return Q(q.x, q.y)
    pg_.texts = [(*Q(x, y), t) for x, y, t, _s in texts_pt]
    big = sorted(texts_pt, key=lambda q: -q[3])
    pg_.title = next((t for _x, _y, t, _s in big if "แปลน" in t or "PLAN" in t.upper()), big[0][2] if big else "")
    pg_.floor = _floor_of(pg_.title)
    # the primitives: solid axis-aligned segments, filled squares, arcs
    segs = {"x": [], "y": []}
    arcs = []
    if not drawings:
        pg_.raster = True
        pg_.notes.append("หน้านี้เป็นภาพสแกน (ไม่มีเส้น) — อ่านเป็นแปลนไม่ได้ ใช้ไฟล์ PDF ที่พิมพ์จากโปรแกรม CAD")
        return pg_
    for d in drawings:
        dashed = bool(d.get("dashes")) and str(d.get("dashes")).strip() not in ("[] 0", "")
        fill = d.get("fill")
        pts_l = []
        for it in d.get("items") or []:
            if it[0] == "l":
                pts_l.append((P(it[1].x, it[1].y), P(it[2].x, it[2].y)))
            elif it[0] == "re":
                r = it[1]
                pts_l += _rect_edges(P(r.x0, r.y0), P(r.x1, r.y1)) if Mrot.is_rectilinear else []
            elif it[0] == "qu":
                q = it[1]
                pts_l += _rect_edges(P(q.ul.x, q.ul.y), P(q.lr.x, q.lr.y))
            elif it[0] == "c":
                arcs.append((P(it[1].x, it[1].y), P(it[4].x, it[4].y), P(it[2].x, it[2].y), P(it[3].x, it[3].y)))
        if fill and pts_l:
            xs = [p[0] for s in pts_l for p in s]
            ys = [p[1] for s in pts_l for p in s]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if COL_W[0] <= w <= COL_W[1] and COL_W[0] <= h <= COL_W[1] and abs(w - h) < 0.6 * max(w, h):
                pg_.columns.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(w, h)))
            continue
        if dashed:
            continue
        sw = float(d.get("width") or 0.0)
        # a column drawn as an empty square on a heavy pen (no fill): one rectangle, or four lines closing one
        if not fill and sw >= 0.8 and 1 <= len(pts_l) <= 4:
            xs = [p[0] for s_ in pts_l for p in s_]
            ys = [p[1] for s_ in pts_l for p in s_]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if COL_W[0] <= w <= COL_W[1] and COL_W[0] <= h <= COL_W[1] and abs(w - h) < 0.25 * max(w, h) \
                    and (len(pts_l) == 4 or any(it[0] in ("re", "qu") for it in d.get("items") or [])):
                pg_.columns.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(w, h)))
                continue
        for a, b in pts_l:
            if abs(a[1] - b[1]) < 1e-3 and abs(a[0] - b[0]) > 0.05:
                segs["x"].append((a[1], min(a[0], b[0]), max(a[0], b[0]), sw))
            elif abs(a[0] - b[0]) < 1e-3 and abs(a[1] - b[1]) > 0.05:
                segs["y"].append((a[0], min(a[1], b[1]), max(a[1], b[1]), sw))
    pg_.walls, thin = _walls(segs)
    pg_.grid = _grid(pg_.texts, arcs)
    _openings_and_rooms(pg_, arcs, thin)
    if not pg_.rooms and len(pg_.walls) >= 12:
        _rooms_raster(pg_)                               # walls drawn broken / off the lines: the enclosed spaces
        snap_rooms(pg_)
    elif pg_.rooms and pg_.grid:
        # rooms traced from the wall faces: onto the grid lines too (bathrooms of the owner's 10 Dec file)
        snap_rooms(pg_)
    pg_.is_auto = bool(pg_.rooms)
    if not pg_.rooms and not pg_.raster:
        pg_.notes.append("ไม่พบห้องในหน้านี้ (ไม่ใช่แปลนพื้น หรือผนังไม่ได้เขียนเป็นเส้นคู่)")
    return pg_


def snap_rooms(pg_: Page, tol: float = 0.25) -> int:
    """ข5 (owner 3 Dec «ขนาดห้องตรงแบบ»): a room found from the painted spaces stops at the wall's face
    and on the 5 cm raster — each edge moved to the nearest wall centre line / column line / grid line
    within ``tol``, so rooms meet on the wall line and the sizes are the drawing's (column to column).
    Returns the number of edges moved."""
    xs = [x for x, _y, _s in pg_.columns] + [w.c for w in pg_.walls if w.axis == "y"]
    ys = [y for _x, y, _s in pg_.columns] + [w.c for w in pg_.walls if w.axis == "x"]
    gx, gy = [], []
    for k, v in (pg_.grid or {}).items():
        # a bubble is its circle's centre (x, y): a number gives a line along y (its x), a letter along x
        num = str(k)[:1].isdigit()
        val = (v[0] if num else v[1]) if isinstance(v, (tuple, list)) else v
        (gx if num else gy).append(float(val))
    xs += gx
    ys += gy

    def lines(vals):
        vals = sorted(vals)
        out, run = [], []
        for v in vals:
            if run and v - run[-1] > 0.06:
                out.append(sum(run) / len(run))
                run = []
            run.append(v)
        if run:
            out.append(sum(run) / len(run))
        return out
    LX, LY = lines(xs), lines(ys)
    GX, GY = lines(gx), lines(gy)

    def near(v, L, G=()):
        # a grid line within reach wins over a closer wall line: the fittings, counters and shower screens of
        # a bathroom draw short lines that are not its walls (owner's file 10 Dec — ห้องน้ำ 1.80 / 1.32 for 2.00
        # / 1.50 between grid lines); the face of a 0.10–0.20 wall is ≤ 0.10 + a 0.05 raster from its line
        g = min(G, key=lambda u: abs(u - v), default=None)
        if g is not None and abs(g - v) <= tol:
            return g
        best = min(L, key=lambda u: abs(u - v), default=None)
        return best if best is not None and abs(best - v) <= tol else None
    moved = 0
    for r in pg_.rooms:
        x0, x1, y0, y1 = r["x"], r["x"] + r["w"], r["y"], r["y"] + r["d"]
        e = [near(x0, LX, GX), near(x1, LX, GX), near(y0, LY, GY), near(y1, LY, GY)]
        nx0, nx1, ny0, ny1 = (v if v is not None else o for v, o in zip(e, (x0, x1, y0, y1)))
        if nx1 - nx0 < 0.6 or ny1 - ny0 < 0.6:
            continue
        moved += sum(1 for v in e if v is not None)
        r["x"], r["y"] = round(nx0, 3), round(ny0, 3)
        r["w"], r["d"] = round(nx1 - nx0, 3), round(ny1 - ny0, 3)
    return moved


def _rect_edges(p, q):
    x0, x1 = sorted((p[0], q[0]))
    y0, y1 = sorted((p[1], q[1]))
    return [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]


def _walls(segs) -> tuple:
    """Pairs of parallel segments WALL_T apart that overlap → walls (centre line, thickness, extent),
    collinear pieces merged. A wall is drawn heavier than a window's frame or glass lines: the pairs are
    taken among the segments at least 55 % of the heaviest common pair width; the rest is returned too
    (the thin lines, to find the windows in the gaps)."""
    def pairs(S):
        out = []
        S = sorted(S)
        for i, (c1, a1, b1, w1) in enumerate(S):
            for j in range(i + 1, len(S)):
                c2, a2, b2, w2 = S[j]
                if c2 - c1 > WALL_T[1] + 1e-6:
                    break
                if c2 - c1 < WALL_T[0] - 1e-6:
                    continue
                lo, hi = max(a1, a2), min(b1, b2)
                if hi - lo < 0.15:
                    continue
                out.append((c1, c2, lo, hi, min(w1, w2)))
        return out
    allp = {ax: pairs(segs[ax]) for ax in ("x", "y")}
    # the wall pen: the heaviest width that draws at least a fifth of all paired length
    by_w: dict = {}
    for ax in allp:
        for c1, c2, lo, hi, w in allp[ax]:
            by_w[round(w, 2)] = by_w.get(round(w, 2), 0.0) + (hi - lo)
    total = sum(by_w.values()) or 1.0
    heavy = max((w for w, L in by_w.items() if L >= 0.2 * total), default=0.0)
    lim = 0.55 * heavy                               # interior walls a pen lighter; frames and glass much lighter
    out = []
    for axis in ("x", "y"):
        for c1, c2, lo, hi, w in allp[axis]:
            if w + 1e-6 >= lim:
                out.append(Wall(axis, (c1 + c2) / 2, lo, hi, c2 - c1))
    thin = {ax: [q for q in segs[ax] if q[3] + 1e-6 < lim] for ax in ("x", "y")}
    merged = []
    for w in sorted(out, key=lambda w: (w.axis, round(w.c, 2), w.a)):
        m = merged[-1] if merged else None
        if m and m.axis == w.axis and abs(m.c - w.c) <= SNAP and abs(m.t - w.t) <= 0.03 and w.a <= m.b + 0.02:
            m.b = max(m.b, w.b)
        else:
            merged.append(Wall(w.axis, w.c, w.a, w.b, w.t))
    return [w for w in merged if w.b - w.a >= 0.2], thin


def _grid(texts, arcs) -> dict:
    """Grid bubbles: a number (1, 2 …) or one Latin letter (A, B …) inside a small circle."""
    # the bubbles' centres (a circle drawn as four quarter arcs: the centre of each)
    centres = [g[0] for g in (_arc_geom(a) for a in arcs) if g and 0.15 <= g[1] <= 0.8]
    out = {}
    for x, y, t in texts:
        if not re.fullmatch(r"\d{1,2}|[A-Z]", t) or not centres:
            continue
        c = min(centres, key=lambda q: math.dist(q, (x, y)))
        if math.dist(c, (x, y)) < 0.5:
            out.setdefault(t, c)                    # the circle's centre, not the text's (fonts sit off it)
    return out


def _arc_geom(arc):
    """A quarter arc (p0, p3, c1, c2) → (centre, radius, p0, p3): the tangents at the ends meet at the
    square's corner T, the centre is p0 + p3 − T."""
    p0, p3, c1, c2 = arc
    d1 = (c1[0] - p0[0], c1[1] - p0[1])
    d2 = (c2[0] - p3[0], c2[1] - p3[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-12:
        return None
    t = ((p3[0] - p0[0]) * d2[1] - (p3[1] - p0[1]) * d2[0]) / den
    T = (p0[0] + d1[0] * t, p0[1] + d1[1] * t)
    c = (p0[0] + p3[0] - T[0], p0[1] + p3[1] - T[1])
    r = (math.dist(c, p0) + math.dist(c, p3)) / 2
    return c, r, p0, p3


def _openings_and_rooms(pg: Page, arcs, thin=None):
    walls = pg.walls
    if not walls:
        return
    thin = thin or {"x": [], "y": []}
    xs = _cluster([w.c for w in walls if w.axis == "y"])
    ys = _cluster([w.c for w in walls if w.axis == "x"])
    # the grid lines are the room lines: a wall's centre within 15 cm of one goes onto it
    gx = sorted(v[0] for t, v in pg.grid.items() if t.isdigit())
    gy = sorted(v[1] for t, v in pg.grid.items() if t.isalpha())
    xs = sorted({_snap(v, gx, 0.15) for v in xs})
    ys = sorted({_snap(v, gy, 0.15) for v in ys})
    for w in walls:
        w.c = _snap(w.c, xs if w.axis == "y" else ys, 0.15 if (gx if w.axis == "y" else gy) else SNAP)
        lines_other = ys if w.axis == "y" else xs
        w.a, w.b = _snap(w.a, lines_other, 0.20), _snap(w.b, lines_other, 0.20)
    geo = [g for g in (_arc_geom(a_) for a_ in arcs) if g and 0.3 <= g[1] <= 1.6]
    tags = [(x, y, t) for x, y, t in pg.texts if re.fullmatch(r"[ปนPDW]\.?\d{1,2}[a-zA-Z]?", t)]
    # openings: gaps between collinear wall pieces on one line
    by_line: dict = {}
    for w in walls:
        by_line.setdefault((w.axis, round(w.c, 3)), []).append(w)
    opens = []
    for (axis, c), ws in by_line.items():
        ws.sort(key=lambda w: w.a)
        for p, q in zip(ws, ws[1:]):
            gap = q.a - p.b
            if not OPEN_W[0] <= gap <= OPEN_W[1]:
                continue
            lo, hi = p.b, q.a
            mid = (lo + hi) / 2

            def along(pt):
                return pt[0] if axis == "x" else pt[1]

            def across(pt):
                return pt[1] if axis == "x" else pt[0]
            # door leaves: arcs hinged on this wall line in or at the gap — the opening spans hinge to leaf
            spans = []
            for cen, r, e0, e3 in geo:
                if abs(across(cen) - c) > 0.25 or not (lo - 0.25 <= along(cen) <= hi + 0.25):
                    continue
                shut = e0 if abs(across(e0) - c) < abs(across(e3) - c) else e3
                if abs(across(shut) - c) > 0.25:
                    continue
                spans.append(sorted((along(cen), along(shut))))
            tag = min(tags, key=lambda q: math.dist(q[:2], ((mid, c) if axis == "x" else (c, mid))), default=None)
            if tag is not None and math.dist(tag[:2], ((mid, c) if axis == "x" else (c, mid))) > 1.5:
                tag = None
            glass = any(abs(q[0] - c) <= 0.15 and q[1] <= lo + 0.05 and q[2] >= hi - 0.05
                        for q in thin[axis])
            if tag is not None:
                kind = "door" if tag[2][0] in "ปPD" else "window"
            elif spans:
                kind = "door"
            elif glass:
                kind = "window"
            else:
                continue                                     # a break in the line, not an opening
            if spans and kind == "door":
                lo2, hi2 = min(s_[0] for s_ in spans), max(s_[1] for s_ in spans)
                if hi2 - lo2 >= 0.5:
                    lo, hi = lo2, hi2
            mid = (lo + hi) / 2
            cx, cy = (mid, c) if axis == "x" else (c, mid)
            opens.append({"axis": axis, "c": c, "a": lo, "b": hi, "type": kind, "x": cx, "y": cy, "w": hi - lo})
    # the edges that close a room: walls and the openings in them
    closers = [(w.axis, w.c, w.a, w.b) for w in walls] + [(o["axis"], o["c"], o["a"], o["b"]) for o in opens]
    # a gap between two pieces of one wall line closes a room too, even when the door or window in it is not
    # drawn the way the reader knows (owner, 3 Dec «ถ้าอ่านไม่ครบ 3D ที่แสดงผลจะออกมาไม่ตรงแบบแปลน»)
    for (axis, c), ws in by_line.items():
        for p_, q_ in zip(ws, ws[1:]):
            if 0 < q_.a - p_.b <= BRIDGE:
                closers.append((axis, c, p_.b, q_.a))

    def closed(axis, c, a, b):
        L = b - a
        cover = 0.0
        for ax, cc, aa, bb in closers:
            if ax == axis and abs(cc - c) <= SNAP:
                cover += max(0.0, min(b, bb) - max(a, aa))
        return cover >= 0.6 * L
    X = _cluster(xs)
    Y = _cluster(ys)
    if len(X) < 2 or len(Y) < 2:
        return
    nx, ny = len(X) - 1, len(Y) - 1
    # flood the cells; a region touching the outside is not a room
    region = [[-1] * ny for _ in range(nx)]
    regions = []
    for i in range(nx):
        for j in range(ny):
            if region[i][j] >= 0:
                continue
            rid = len(regions)
            stack, cells, outside = [(i, j)], [], False
            region[i][j] = rid
            while stack:
                a, b = stack.pop()
                cells.append((a, b))
                for da, db, axis, c, lo, hi in ((-1, 0, "y", X[a], Y[b], Y[b + 1]), (1, 0, "y", X[a + 1], Y[b], Y[b + 1]),
                                                (0, -1, "x", Y[b], X[a], X[a + 1]), (0, 1, "x", Y[b + 1], X[a], X[a + 1])):
                    if closed(axis, c, lo, hi):
                        continue
                    na, nb = a + da, b + db
                    if not (0 <= na < nx and 0 <= nb < ny):
                        outside = True
                        continue
                    if region[na][nb] < 0:
                        region[na][nb] = rid
                        stack.append((na, nb))
            regions.append((cells, outside))
    rooms = []
    for cells, outside in regions:
        if outside:
            continue
        for (i0, j0, i1, j1) in _rectangles(cells):
            x0, x1, y0, y1 = X[i0], X[i1 + 1], Y[j0], Y[j1 + 1]
            if x1 - x0 < 0.6 or y1 - y0 < 0.6:
                continue
            name = _name_in(pg.texts, x0, y0, x1, y1)
            rooms.append({"name": name, "x": round(x0, 3), "y": round(y0, 3),
                          "w": round(x1 - x0, 3), "d": round(y1 - y0, 3)})
    pg.rooms = rooms
    # openings on a room's edge only (a gap in a fence or the title block is not one)
    edge_ok = []
    for o in opens:
        on = any(_on_room_edge(r, o["x"], o["y"]) for r in rooms)
        if on:
            w = round(o["w"], 2)
            if o["type"] == "door":
                style = "D1" if w >= 0.85 else "D2" if w >= 0.75 else "D3"
                h = 2.0
            else:
                style, h = "W1", 1.1
            edge_ok.append({"type": o["type"], "style": style, "x": round(o["x"], 3), "y": round(o["y"], 3),
                            "w": w, "h": h})
    pg.openings = edge_ok


def _rooms_raster(pg: Page, res: float = 0.05) -> None:
    """The rooms when the wall lines do not close on the plan's lines (each wall drawn a little off, the
    doors and windows drawn without the swing or the glass the reader knows): the walls painted on a 5 cm
    raster, the gaps of up to :data:`BRIDGE` along one wall line closed, the spaces the outside does not
    reach taken as rooms (their bounding rectangles, overlaps and slivers left out)."""
    import numpy as np
    from collections import deque
    ws = [w for w in pg.walls if w.b - w.a >= 0.3]
    if len(ws) < 8:
        return
    # the building: where most of the wall length is (a title block, a key plan, notes lie away from it)
    cx = sorted(((w.a + w.b) / 2 if w.axis == "x" else w.c) for w in ws)[len(ws) // 2]
    cy = sorted(((w.a + w.b) / 2 if w.axis == "y" else w.c) for w in ws)[len(ws) // 2]
    ws = [w for w in ws if abs(((w.a + w.b) / 2 if w.axis == "x" else w.c) - cx) < 25
          and abs(((w.a + w.b) / 2 if w.axis == "y" else w.c) - cy) < 25]
    pts = [(w.a, w.c) if w.axis == "x" else (w.c, w.a) for w in ws] + \
          [(w.b, w.c) if w.axis == "x" else (w.c, w.b) for w in ws]
    x0, y0 = min(p[0] for p in pts) - 1.0, min(p[1] for p in pts) - 1.0
    x1, y1 = max(p[0] for p in pts) + 1.0, max(p[1] for p in pts) + 1.0
    nx, ny = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    if nx * ny > 4_000_000:
        return
    wall = np.zeros((nx, ny), dtype=bool)

    def paint(axis, c, a, b, t):
        h = max(t, 0.10) / 2
        if axis == "x":
            i0, i1, j0, j1 = a, b, c - h, c + h
        else:
            i0, i1, j0, j1 = c - h, c + h, a, b
        wall[max(0, int((i0 - x0) / res)):int((i1 - x0) / res) + 1,
             max(0, int((j0 - y0) / res)):int((j1 - y0) / res) + 1] = True
    for w in ws:
        paint(w.axis, w.c, w.a, w.b, w.t)
    # the columns hold the wall line too: a window or a door often runs from column to column
    posts = []
    for x, y, side in pg.columns:
        if abs(x - cx) < 25 and abs(y - cy) < 25:
            h = side / 2
            posts += [Wall("x", y, x - h, x + h, side), Wall("y", x, y - h, y + h, side)]
            paint("x", y, x - h, x + h, side)
    for axis in ("x", "y"):                              # bridges: collinear pieces (within 15 cm) up to the span apart
        line = sorted((w for w in ws + posts if w.axis == axis), key=lambda w: (w.c, w.a))
        for i, p in enumerate(line):
            best = None
            for q in line:
                if q is p or abs(q.c - p.c) > 0.15:
                    continue
                g = q.a - p.b
                if 0 < g <= RASTER_SPAN and (best is None or g < best[0]):
                    best = (g, q)
            if best:
                paint(axis, (p.c + best[1].c) / 2, p.b, best[1].a, min(p.t, best[1].t))
    lab = np.full((nx, ny), -1, dtype=np.int32)
    comps = []
    for si in range(nx):
        for sj in range(ny):
            if wall[si, sj] or lab[si, sj] >= 0:
                continue
            k = len(comps)
            lab[si, sj] = k
            dq = deque([(si, sj)])
            cells, out = 0, False
            ii0 = ii1 = si
            jj0 = jj1 = sj
            while dq:
                i, j = dq.popleft()
                cells += 1
                ii0, ii1, jj0, jj1 = min(ii0, i), max(ii1, i), min(jj0, j), max(jj1, j)
                for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
                    if not (0 <= a < nx and 0 <= b < ny):
                        out = True
                        continue
                    if not wall[a, b] and lab[a, b] < 0:
                        lab[a, b] = k
                        dq.append((a, b))
            comps.append((out, cells, ii0, ii1, jj0, jj1))
    rooms = []
    for out, cells, i0, i1, j0, j1 in comps:
        area = cells * res * res
        if out or area < 1.5:
            continue
        bw, bd = (i1 - i0 + 1) * res, (j1 - j0 + 1) * res
        if area < 0.6 * bw * bd or min(bw, bd) < 0.8:
            continue
        rx, ry = x0 + i0 * res - res / 2, y0 + j0 * res - res / 2
        rooms.append({"name": _name_in(pg.texts, rx, ry, rx + bw, ry + bd), "x": round(rx, 3), "y": round(ry, 3),
                      "w": round(bw + res, 3), "d": round(bd + res, 3)})
    if len(rooms) >= 2:
        pg.rooms = rooms
        pg.notes.append(f"อ่านห้องจากพื้นที่ที่ผนังล้อมรอบ {len(rooms)} ห้อง (ผนังในแบบไม่ต่อกันตามเส้น) — ตรวจขนาดในแท็บลากผัง")


def _arc_near(arc, cx, cy, gap) -> bool:
    """A door's swing: a quarter arc whose ends are about the opening's width apart, near the opening."""
    p0, p3 = arc[0], arc[1]
    chord = math.dist(p0, p3)
    r = chord / math.sqrt(2.0)
    if not (0.6 * gap <= r <= 1.3 * gap):
        return False
    mx, my = (p0[0] + p3[0]) / 2, (p0[1] + p3[1]) / 2
    return math.dist((mx, my), (cx, cy)) <= 1.2 * gap


def _rectangles(cells) -> list:
    """Cells of one region as few rectangles: grow along x, then y, greedily."""
    left = set(cells)
    out = []
    while left:
        i0, j0 = min(left)
        i1 = i0
        while (i1 + 1, j0) in left:
            i1 += 1
        j1 = j0
        while all((i, j1 + 1) in left for i in range(i0, i1 + 1)):
            j1 += 1
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                left.discard((i, j))
        out.append((i0, j0, i1, j1))
    return out


#: not a room's name: numbers and levels (±0.00, 4.00), sheet / section marks (A-11, WC.1), grid letters
_NOISE = re.compile(r"^[\d.,±+\-−\s/()]*$|^[A-Za-z]{1,3}[-.]?\d+$|^[A-Za-z]{1,2}$")


def _name_in(texts, x0, y0, x1, y1) -> str:
    inside = [t for x, y, t in texts if x0 < x < x1 and y0 < y < y1 and not _NOISE.match(t)]
    inside = [t for t in inside if not re.fullmatch(r"[ปนห]\d+|WC\.?\d*|[ก-ฮ]", t)]
    if not inside:
        return "ห้อง"
    return max(inside, key=len)[:40]


def _on_room_edge(r, x, y, tol=0.06) -> bool:
    x0, y0 = float(r["x"]), float(r["y"])
    x1, y1 = x0 + float(r["w"]), y0 + float(r["d"])
    on_x = (abs(y - y0) <= tol or abs(y - y1) <= tol) and x0 - tol <= x <= x1 + tol
    on_y = (abs(x - x0) <= tol or abs(x - x1) <= tol) and y0 - tol <= y <= y1 + tol
    return on_x or on_y


# ---- the whole file → the building's floors ------------------------------------------------------

def read(path: str, scale: float | None = None) -> list:
    """Every page read; the plan pages (with rooms) in floor order — a page's «ชั้น N» first, else its order."""
    pages = [read_page(path, i, scale) for i in range(page_count(path))]
    # a page takes a floor by itself only when its title says it is a plan (else it waits to be chosen:
    # a structural or detail sheet can close a few «rooms» of lines too)
    for p in pages:
        if p.is_plan and not re.search(r"แปลน|PLAN", p.title or "", re.I):
            p.floor = None
            p.notes.append("ไม่พบชื่อแปลนในหน้านี้ — เลือกชั้นเองถ้าเป็นแปลนพื้น")
    plans = [p for p in pages if p.is_plan and (re.search(r"แปลน|PLAN", p.title or "", re.I))]
    free = iter(range(len(plans) + 10))
    used = {p.floor for p in plans if p.floor is not None}
    for p in plans:
        if p.floor is None:
            f = next(free)
            while f in used:
                f = next(free)
            p.floor = f
            used.add(f)
    return pages


def _grid_point(p: Page):
    """Where grid line 1 crosses grid line A on the page (from the bubbles), or None."""
    nums = sorted((t for t in p.grid if t.isdigit()), key=int)
    lets = sorted(t for t in p.grid if t.isalpha())
    if not (nums and lets):
        return None
    vx, vy = p.grid[nums[0]], p.grid[lets[0]]
    gx = vx[0] if isinstance(vx, (tuple, list)) else vx
    gy = vy[1] if isinstance(vy, (tuple, list)) else vy
    return (float(gx), float(gy))


def _anchor(p: Page):
    """A point every floor shares: the first grid lines (1 / A) where there are bubbles, else the lower-left
    column, else the lower-left room corner — or the point clicked on the page as the floors' reference."""
    if getattr(p, "ref", None):
        return tuple(p.ref)
    nums = sorted((t for t in p.grid if t.isdigit()), key=int)
    lets = sorted(t for t in p.grid if t.isalpha())
    if nums and lets:
        gx = p.grid[nums[0]][0]
        gy = p.grid[lets[0]][1]
        xs = [r["x"] for r in p.rooms] + [r["x"] + r["w"] for r in p.rooms]
        ys = [r["y"] for r in p.rooms] + [r["y"] + r["d"] for r in p.rooms]
        return (min(xs, key=lambda v: abs(v - gx)), min(ys, key=lambda v: abs(v - gy)))
    if p.columns:
        c = min(p.columns, key=lambda c: (round(c[1], 1), c[0]))
        return (c[0], c[1])
    return (min(r["x"] for r in p.rooms), min(r["y"] for r in p.rooms))


_ROOM_WORD = re.compile(r"^(ห้อง|ระเบียง|ครัว|โถง|ซักล้าง|ลาน|ที่จอด|โรงรถ|ห้องเก็บ|นอน|นั่งเล่น|พระ|"
                        r"BED|LIVING|KITCHEN|TOILET|BATH|STORE|TERRACE|PORCH)", re.I)


def _thai(s) -> bool:
    return any("\u0e01" <= c <= "\u0e5b" for c in str(s or ""))


def _overlap(a, b) -> float:
    """Shared area of two (x, y, w, d) rectangles over the smaller one's area."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(min(a[2] * a[3], b[2] * b[3]), 1e-9)


def to_building(pages: list, data: dict | None = None, assign: dict | None = None) -> dict:
    """The plan pages as the building's floors (``assign`` {page index: floor index or None to skip}),
    every floor moved so the shared anchor sits at the same place and the lowest room corner at (0, 0)."""
    from core import wanic_building as B
    d = data if data is not None else B.default_data()
    def has_items(p):
        return bool(p.rooms or p.fixtures or p.elec or p.stairs or p.runs)
    plans = [p for p in pages if has_items(p) and p.floor is not None]
    if assign:
        plans = [p for p in pages if has_items(p)]
        for p in plans:
            if p.index in assign:
                p.floor = assign[p.index]
        plans = [p for p in plans if p.floor is not None]
    # one floor, several sheets (the plan, its EE and SN sheets): the sheet with the most rooms gives the rooms,
    # the others add only what was placed on them (points, fittings, runs) — lined up through each sheet's ⊕
    by_floor: dict = {}
    for p in plans:
        by_floor.setdefault(p.floor, []).append(p)
    # the floor plan sheet gives the rooms (an EE sheet's circuit labels «8/LP» are not rooms), else the most
    rooms_of = {fl: max(ps, key=lambda q: (getattr(q, "kind", "plan") in ("plan", None), len(q.rooms)))
                for fl, ps in by_floor.items()}
    plans = [p for p in plans if p.rooms and rooms_of[p.floor] is p] + \
        [p for p in plans if not (p.rooms and rooms_of[p.floor] is p)]
    if not any(p.rooms for p in plans):
        raise ValueError("ไม่พบแปลนพื้นในไฟล์ PDF")
    # every sheet has the grid bubbles 1 and A (a set drawn by one program): line the sheets up on that grid
    # point without a click — the EE/SN sheets of a set from WANICNSURVEY need none (owner's file, 10 Dec)
    on_grid = all(_grid_point(p) for p in plans) and not any(getattr(p, "ref", None) for p in plans)
    for p in plans:
        if on_grid:
            continue
        if not (p.rooms and rooms_of[p.floor] is p) and not getattr(p, "ref", None):
            raise ValueError(f"หน้า {p.index + 1} (งานระบบของชั้น {p.floor + 1}) ต้องคลิก ⊕ จุดกริด 1-A "
                             "ให้ตรงกับหน้าแปลนพื้นของชั้นนั้น เพื่อวางจุดให้ตรงตำแหน่ง")
    n = max(p.floor for p in plans) + 1
    floors = [B.new_floor() for _ in range(n)]
    anchors = {p.index: (_grid_point(p) if on_grid else _anchor(p) if p.rooms else tuple(p.ref)) for p in plans}
    base = next(p for p in sorted(plans, key=lambda p: p.floor) if p.rooms)
    bx, by = anchors[base.index]
    shifted = []
    for p in plans:
        ax, ay = anchors[p.index]
        dx, dy = bx - ax, by - ay
        shifted.append((p, dx, dy))
    minx = min(r["x"] + dx for p, dx, dy in shifted for r in p.rooms)
    miny = min(r["y"] + dy for p, dx, dy in shifted for r in p.rooms)
    k = 0
    for p, dx, dy in shifted:
        f = floors[p.floor]
        main = bool(p.rooms) and rooms_of[p.floor] is p
        for r in (p.rooms if main else []):
            k += 1
            f["rooms"].append({"id": f"pdf{k}", "name": r["name"], "x": round(r["x"] + dx - minx, 3),
                               "y": round(r["y"] + dy - miny, 3), "w": r["w"], "d": r["d"]})
        for o in (p.openings if main else []):
            k += 1
            f["openings"].append({"id": f"pdfo{k}", "type": o["type"], "style": o["style"],
                                  "x": round(o["x"] + dx - minx, 3), "y": round(o["y"] + dy - miny, 3),
                                  "w": o["w"], "h": o["h"]})
        for fx in p.fixtures:                                 # placed on the drawing: the floor's own
            k += 1
            f["fixtures"].append({"id": f"pdff{k}", "type": fx["type"], "dir": int(fx.get("dir", 0)),
                                  "x": round(fx["x"] + dx - minx, 3), "y": round(fx["y"] + dy - miny, 3)})
        for st in p.stairs:                                   # the stair goes up from this floor
            k += 1
            f.setdefault("stairs", []).append({"id": f"pdfs{k}", "x": round(st["x"] + dx - minx, 3),
                                               "y": round(st["y"] + dy - miny, 3), "dir": int(st["dir"]),
                                               "w": st["w"], "type": st.get("type", "straight")})
        for rn in p.runs:
            f.setdefault("runs", []).append({"type": rn["type"], "pts": [[round(x + dx - minx, 3), round(y + dy - miny, 3)]
                                                                         for x, y in rn["pts"]]})
        for el in p.elec:
            f.setdefault("elec", []).append({"type": el["type"], "x": round(el["x"] + dx - minx, 3),
                                             "y": round(el["y"] + dy - miny, 3)})
    # a room the plan sheet missed (its name over a hatch, a wall drawn broken) but another sheet of the floor
    # traced on the same grid — owner's file 10 Dec: ห้องพระ and ห้องนั่งเล่น only on the M / EE sheets
    if on_grid:
        for p, dx, dy in shifted:
            if rooms_of[p.floor] is p:
                continue
            f = floors[p.floor]
            for r in p.rooms:
                if not _ROOM_WORD.match(str(r.get("name") or "")) or min(r["w"], r["d"]) < 0.9:
                    continue
                x, y = r["x"] + dx - minx, r["y"] + dy - miny
                if any(_overlap((x, y, r["w"], r["d"]), (q["x"], q["y"], q["w"], q["d"])) > 0.15
                       for q in f["rooms"]):
                    continue
                k += 1
                f["rooms"].append({"id": f"pdf{k}", "name": r["name"], "x": round(x, 3), "y": round(y, 3),
                                   "w": r["w"], "d": r["d"]})
    d["floors"] = floors
    d.setdefault("drawing_info", {})["pdf_import"] = {"pages": [p.index + 1 for p in plans],
                                                      "scale": [p.scale for p in plans]}
    return d


#: sheet kinds the import tells apart: key → Thai name (owner, 3 Dec «เลือกแผ่นได้ จึงจะขึ้นโมเดลได้มากที่สุด»)
SHEET_KINDS = {"plan": "แปลนพื้น", "elec": "ไฟฟ้า (EE)", "sani": "สุขาภิบาล (SN)", "roof": "แปลนหลังคา",
               "struct": "โครงสร้าง (S)", "elev": "รูปด้าน / รูปตัด", "table": "ตาราง / รายละเอียด",
               "scan": "ภาพสแกน", "other": "อื่น ๆ"}
_CODE = re.compile(r"^\s*(EE|SN|SA|ME|AC|A|S|E|M|P|D)\s*[-.]?\s*(\d{1,3})\s*$", re.I)


def sheet_code(p) -> str:
    """The sheet's number in its title block («A-08», «EE-01», «SN-02», «S-03» …), "" when there is none."""
    m = _CODE.match(str(p.title or ""))
    if m:
        return f"{m.group(1).upper()}-{int(m.group(2)):02d}"
    # review 24 Dec (item 21): a plan carries callouts «A-10» «A-17» of its details — the sheet's own number
    # is the one in the title block, the right-most (then the lowest) on the sheet
    best, at = "", None
    for t in p.texts or []:
        m = _CODE.match(str(t[-1] or ""))
        if not m:
            continue
        code = f"{m.group(1).upper()}-{int(m.group(2)):02d}"
        key = (float(t[0]), -float(t[1])) if len(t) >= 3 else (0.0, 0.0)
        if at is None or key > at:
            best, at = code, key
    return best


def sheet_kind(p) -> str:
    """What a sheet is, from its title, its sheet number and the words on it."""
    if p.raster:
        return "scan"
    code = sheet_code(p)
    words = " ".join([p.title or ""] + [str(t) for *_xy, t in (p.texts or [])][:400]).upper()
    title = (p.title or "").upper()
    pre = code.split("-")[0] if code else ""
    if pre == "EE" or pre == "E" or re.search(r"ไฟฟ้า|ELECTRICAL|LIGHTING", title):
        return "elec"
    if pre in ("SN", "SA", "P") or re.search(r"สุขาภิบาล|ประปา|SANITARY|PLUMBING", title):
        return "sani"
    if re.search(r"หลังคา|ROOF", title):
        return "roof"
    if pre == "S" or re.search(r"โครงสร้าง|ฐานราก|STRUCTURE|FOUNDATION", title):
        return "struct"
    if re.search(r"รูปด้าน|รูปตัด|ELEVATION|SECTION", title):
        return "elev"
    if re.search(r"แปลนพื้น|FLOOR\s*PLAN", title) or (p.is_plan and re.search(r"แปลน|PLAN", title)):
        return "plan"
    if re.search(r"ตารางประตู|ตารางหน้าต่าง|ประตู.?หน้าต่าง|DOOR|WINDOW|SCHEDULE|ตาราง|รายละเอียด|DETAIL", words):
        return "table"
    if re.search(r"แปลนพื้น|FLOOR\s*PLAN", words) and p.is_plan:
        return "plan"
    return "plan" if p.is_plan and len(p.rooms) >= 2 and not code.startswith(("S", "E")) else "other"


def plan_like(p) -> bool:
    """A page that looks like a floor plan: at least 5 rooms, 30 m² of them, most of a room's size (the
    middle one 3 m² or more) — a door schedule, a detail or a key plan has a few boxes or many small ones."""
    if p.raster or len(p.rooms) < 5:
        return False
    a = sorted(float(r["w"]) * float(r["d"]) for r in p.rooms)
    return sum(a) >= 30.0 and a[len(a) // 2] >= 3.0


def auto_pick(pages: list) -> dict:
    """The sheets that make the most of the model: every floor plan on its floor (the one with most rooms is
    the floor's plan, a second one adds what it has), the electrical and sanitary sheets on the floor their
    title names — the rest left out. Sets ``p.floor`` (None = not used) and returns {page index: floor}."""
    used: dict = {}
    for p in pages:
        p.kind = sheet_kind(p)
    plans = [p for p in pages if p.kind == "plan" and p.rooms]
    named = {}
    for p in plans:
        # the floor from the sheet's title «แปลนพื้นชั้น 1» — not from any note that says «ชั้น 1» (a detail's
        # «ระดับพื้นชั้น 1»), which put every detail sheet on floor 1 once the tone marks read back (10 Dec)
        f = _floor_of(p.title or "") if "แปลน" in (p.title or "") or not _thai(p.title) else None
        if f is None:
            f = next((t for t in (_floor_of(str(x)) for *_xy, x in p.texts if "แปลน" in str(x))
                      if t is not None), None)
        if f is not None:
            named[p.index] = f
    if not named:
        # no sheet says which floor it is (titles drawn as lines, not text): the floor plans are the first run
        # of pages that look like one — rooms of a house's size between the columns of a grid — one floor a
        # page in page order; the details, schedules and the structural plans after them are left out
        # (owner, 3 Dec «ถ้าอ่านไม่ครบ 3D ที่แสดงผลจะออกมาไม่ตรงแบบแปลน»)
        good = [p for p in plans if plan_like(p)]
        run = good[:1]
        for p in good[1:]:
            if p.index - run[-1].index > 2:
                break
            run.append(p)
        plans = run
        named = {p.index: i for i, p in enumerate(run)}
    else:
        plans = [p for p in plans if p.index in named]
    nxt = 0
    for p in plans:
        f = named.get(p.index)
        if f is None:
            while nxt in used:
                nxt += 1
            f = nxt
        p.floor = f
        used.setdefault(f, []).append(p.index)
    for p in pages:
        if p.kind in ("elec", "sani"):
            f = _floor_of(p.title or "")
            if f is None:
                f = next((t for t in (_floor_of(str(x)) for *_xy, x in p.texts) if t is not None), None)
            p.floor = f if f is not None and f in used else None
        elif p not in plans:
            p.floor = None
    return {p.index: p.floor for p in pages if p.floor is not None}


def summary(pages: list) -> list:
    """One Thai line per page for the import dialog."""
    out = []
    for p in pages:
        if p.raster:
            out.append(f"หน้า {p.index + 1}: ภาพสแกน — อ่านไม่ได้")
        elif not p.is_plan:
            out.append(f"หน้า {p.index + 1}: {p.title[:30] or '—'} — ไม่ใช่แปลนพื้น (ข้าม)")
        else:
            doors = sum(1 for o in p.openings if o["type"] == "door")
            fl = "ยังไม่เลือกชั้น" if p.floor is None else f"ชั้น {p.floor + 1}"
            out.append(f"หน้า {p.index + 1}: {p.title[:30]} → {fl} · มาตราส่วน 1:{p.scale:g} · "
                       f"ห้อง {len(p.rooms)} · ประตู {doors} · หน้าต่าง {len(p.openings) - doors} · เสา {len(p.columns)}")
    return out


# ---- หลังคา → เสาเข็ม (owner, 3 Dec «เพิ่มเติม ตั้งแต่หลังคา ถึง เสาเข็ม») ----------------------------------------

#: what the import sets besides the plans, as the drawing's schedules give it: {key: (label, default)}
SPEC_FIELDS = {
    "roof": "ทรงหลังคา", "pitch": "ความชันหลังคา (°)", "overhang": "ชายคายื่น (ม.)", "tile": "วัสดุมุง",
    "floor_h": "ความสูงชั้น (ม.)", "floor_lift": "ระดับพื้นชั้น 1 จากดิน (ม.)", "slab_t": "พื้นหนา (ม.)",
    "col": "เสา (ม.)", "stump": "ตอม่อ (ม.)", "b": "คานชั้นบน B1 กว้าง×ลึก", "gb": "คานคอดิน GB1 กว้าง×ลึก",
    "rb": "คานหลังคา RB1 กว้าง×ลึก", "foundation": "ฐานราก", "footing": "ฐานราก F1 กว้าง×ยาว×หนา",
    "footing_depth": "ฐานรากลึก (ม.)", "piles": "เสาเข็มต่อฐาน (ต้น)", "pile_b": "เสาเข็มขนาด (ม.)",
    "pile_len": "เสาเข็มยาว (ม.)",
}


def roof_guess(path, pages) -> str | None:
    """The roof's shape from the roof plan: hips (lines at 45° in plan) → «hip», a roof plan without them →
    «gable»; None when no roof plan is found. The page titled «แปลนหลังคา» first, else the page with most
    45° lines among those that are not floor plans."""
    import pymupdf
    best = None
    with pymupdf.open(path) as doc:
        for p in pages:
            if p.raster or (p.is_plan and p.floor is not None):
                continue
            pg = doc[p.index]
            M = pg.rotation_matrix
            n = 0
            for d in pg.get_drawings():
                for it in d.get("items") or []:
                    if it[0] != "l":
                        continue
                    a, b = it[1] * M, it[2] * M
                    dx, dy = abs(b.x - a.x), abs(b.y - a.y)
                    if dx > 25 and dy > 25 and abs(dx - dy) < 0.08 * max(dx, dy):
                        n += 1
            titled = bool(re.search(r"แปลนหลังคา|ROOF\s*PLAN", p.title or "", re.I))
            score = (titled, n)
            if best is None or score > best[0]:
                best = (score, p.index)
    if best is None or (not best[0][0] and best[0][1] < 4):
        return None
    return "hip" if best[0][1] >= 4 else "gable"


#: room names a Thai plan writes — what the Thai OCR read is put right against these (ข2)
ROOM_WORDS = ("ห้องนอน", "ห้องนอนใหญ่", "ห้องน้ำ", "ห้องน้ำ/ส้วม", "ห้องครัว", "ครัว", "ครัวไทย", "ห้องนั่งเล่น",
              "นั่งเล่น", "พักผ่อน", "ห้องรับแขก", "รับแขก", "ทานอาหาร", "รับประทานอาหาร", "ห้องอาหาร", "ซักล้าง",
              "ลานซักล้าง", "ซักล้าง/ตากผ้า", "เก็บของ", "ห้องเก็บของ", "จอดรถ", "โรงจอดรถ", "เฉลียง", "ระเบียง",
              "ชาน", "บันได", "ห้องพระ", "ห้องทำงาน", "ห้องแต่งตัว", "ห้องอเนกประสงค์", "อเนกประสงค์", "โถง",
              "โถงบันได", "ทางเดิน", "ห้องแม่บ้าน", "ห้องเอนกประสงค์", "ห้องสมุด", "ห้องเรียน", "สำนักงาน",
              "ห้องประชุม", "ร้านค้า", "ห้องเครื่อง", "ส้วม", "ห้องอาบน้ำ", "ตากผ้า", "ลานจอดรถ", "ห้องโถง")


def thai_word(text: str) -> str:
    """The room name a Thai OCR line most likely says («ฑานอาหาร» → «ทานอาหาร», «ห้องน้า» → «ห้องน้ำ»),
    or "" when it is not a room name."""
    import difflib
    t = re.sub(r"[^\u0E00-\u0E7F/]", "", str(text or ""))
    if len(t) < 2:
        return ""
    best, score = "", 0.0
    for w in ROOM_WORDS:
        r = difflib.SequenceMatcher(None, t, w).ratio()
        if r > score:
            best, score = w, r
    return best if score >= 0.6 else ""


def name_rooms_thai(path: str, pg_: Page, lines=None) -> int:
    """ข2 (owner 3 Dec): the rooms still called «ห้อง» on a plan whose lettering is drawn as lines get the
    Thai name written inside them (Thai OCR). Returns the number named."""
    from core import wanic_ocr as O
    if not any(r.get("name") in ("", "ห้อง") for r in pg_.rooms):
        return 0
    import pymupdf
    with pymupdf.open(path) as doc:
        W, H = doc[pg_.index].rect.width, doc[pg_.index].rect.height
    if lines is None:
        lines = O.thai_lines(path, pg_.index, (0.0, 0.0, W * 0.84, H))     # not the title strip
    k = PT_M * pg_.scale
    named = 0
    words = []
    for x0, y0, x1, y1, t, _c in lines:
        w = thai_word(t)
        if w:
            words.append(((x0 + x1) / 2 * k, (H - (y0 + y1) / 2) * k, w))
    def gap(r, x, y):                                    # 0 inside the room, else the distance to it
        return math.hypot(max(r["x"] - x, 0.0, x - r["x"] - r["w"]), max(r["y"] - y, 0.0, y - r["y"] - r["d"]))
    used = set()
    for reach in (0.0, 0.6):                             # the names inside first, then one just over a wall
        for r in pg_.rooms:
            if r.get("name") not in ("", "ห้อง"):
                continue
            near = sorted((gap(r, x, y), -len(w), i, w) for i, (x, y, w) in enumerate(words)
                          if i not in used and gap(r, x, y) <= reach)
            if near:
                if reach == 0.0:
                    used.update(i for g, _l, i, _w in near)
                else:
                    used.add(near[0][2])
                r["name"] = near[0][3]
                named += 1
    return named


def footing_labels(path: str, index: int, labels: list, reach: float = 2.5) -> list:
    """ข4 (owner 3 Dec «ฐานรากแยกขนาดรายตำแหน่ง»): the footing plan's size labels («(F1.30x1.30),C1» at
    a place on the page) → each on its nearest column of that plan, as (dx, dy, w, l) from the plan's
    lowest-left column — the frame the building's own columns are matched in."""
    import pymupdf
    pg = read_page(path, index)
    if not pg.columns:
        return []
    with pymupdf.open(path) as doc:
        H = doc[index].rect.height
    k = PT_M * pg.scale
    x0 = min(x for x, _y, _s in pg.columns)
    y0 = min(y for _x, y, _s in pg.columns)
    out, used = [], set()
    for lx, ly, w, l_ in labels:
        mx, my = lx * k, (H - ly) * k
        c = min(pg.columns, key=lambda q: math.hypot(q[0] - mx, q[1] - my))
        if math.hypot(c[0] - mx, c[1] - my) > reach or (c[0], c[1]) in used:
            continue
        used.add((c[0], c[1]))
        out.append((round(c[0] - x0, 3), round(c[1] - y0, 3), float(w), float(l_)))
    return out


def apply_footing_marks(d: dict, at: list, tol: float = 0.6, thick: list | None = None) -> int:
    """The sizes from :func:`footing_labels` onto the building's footings (matched from the lowest-left
    column): F1 the commonest size, F2 … the others, assigned per column. Nothing is changed when fewer
    than 60 % of the labels find a footing (a plan drawn another way round). Returns the number set."""
    from collections import Counter
    from core import wanic_building as B
    if not at:
        return 0
    pts = sorted({(round(f["x"], 3), round(f["y"], 3)) for f in B.elements(d).get("footings") or []
                  if not f.get("nodes")})
    if not pts:
        return 0
    def match(sx, sy):
        out, used = [], set()
        for dx, dy, w, l_ in at:
            p = min(pts, key=lambda q: math.hypot(q[0] - sx - dx, q[1] - sy - dy))
            if p not in used and math.hypot(p[0] - sx - dx, p[1] - sy - dy) <= tol:
                used.add(p)
                out.append((p, (w, l_)))
        return out
    # the shift that puts the most labels on a footing: every label-to-footing pair tried (the lowest-left
    # corners first — the plan's own frame)
    bx0, by0 = min(x for x, _y in pts), min(y for _x, y in pts)
    hits = match(bx0, by0)
    for dx, dy, _w, _l in at:
        if len(hits) == len(at):
            break
        for px, py in pts:
            h = match(px - dx, py - dy)
            if len(h) > len(hits):
                hits = h
    if len(hits) < 0.6 * len(at):
        return 0
    lib = d.setdefault("library", {})
    base = dict(B.library_of(d).get("F1") or {})        # the full record (kind, bars …), not the partial one
    base.update(lib.get("F1") or {})
    sizes = [sz for sz, _n in Counter(s for _p, s in hits).most_common()]
    marks = {}
    for i, sz in enumerate(sizes):
        mark = f"F{i + 1}"
        rec = dict(base)
        rec.update(w=sz[0], l=sz[1])
        for tw, tl, tt in thick or []:                   # ข1: each size's own thickness from its section
            if abs(tw - sz[0]) < 1e-6 and abs(tl - sz[1]) < 1e-6:
                rec["t"] = float(tt)
        lib[mark] = rec
        marks[sz] = mark
    a = d.setdefault("assign", {})
    for (x, y), sz in hits:
        key = B.node_key(x, y)
        rec = dict(a.get(key) or {})
        rec["F"] = marks[sz]
        a[key] = rec
    return len(hits)


def apply_spec(d: dict, spec: dict) -> dict:
    """The drawing's roof-to-pile values into the building's settings and member library."""
    s = d.setdefault("settings", {})
    lib = d.setdefault("library", {})

    def pair(text):
        vals = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", str(text or ""))]
        return [v / 100.0 if v > 5 else v for v in vals]           # cm or m
    for k in ("roof", "tile"):
        if spec.get(k):
            s[k] = spec[k]
    for k in ("pitch", "overhang", "floor_h", "floor_lift", "slab_t", "col", "stump", "footing_depth"):
        if spec.get(k) not in (None, ""):
            s[k] = float(spec[k])
    if spec.get("col"):
        lib.setdefault("C1", {}).update(b=float(spec["col"]), h=float(spec["col"]))
    if spec.get("stump"):
        lib.setdefault("PC1", {}).update(b=float(spec["stump"]), h=float(spec["stump"]))
    for key, mark, pre in (("b", "B1", "b"), ("gb", "GB1", "gb"), ("rb", "RB1", "rb")):
        v = pair(spec.get(key))
        if len(v) >= 2:
            s[f"{pre}_b"], s[f"{pre}_h"] = v[0], v[1]
            lib.setdefault(mark, {}).update(b=v[0], h=v[1])
    f = pair(spec.get("footing"))
    if len(f) >= 3:
        s["footing_w"], s["footing_t"] = f[0], f[2]
        lib.setdefault("F1", {}).update(w=f[0], l=f[1], t=f[2])
    if spec.get("footing_depth"):
        lib.setdefault("F1", {}).update(depth=float(spec["footing_depth"]))
    # คอนกรีต / เหล็ก as the drawing's notes say (fc′, SD40): the calculation uses them, not the auto values
    if spec.get("fc") or spec.get("fy"):
        from core import wanic_calc as C
        calc = d.setdefault("calc", {})
        if C.is_auto(calc):                              # the other design values stay what the auto set gave
            for k, v in C.auto_values(calc).items():
                calc.setdefault(k, v)
        for k, key in (("fc", "fc"), ("fy", "fy_db")):
            if spec.get(k):
                calc[key] = float(spec[k])
        calc["auto"] = False
    if spec.get("foundation") in ("spread", "pile", "auto"):
        d["foundation"] = spec["foundation"]
    if spec.get("foundation") == "pile":
        lib.setdefault("F1", {}).update(piles=int(spec.get("piles") or 2), pile_b=float(spec.get("pile_b") or 0.18),
                                        pile_len=float(spec.get("pile_len") or 6.0))
    if spec.get("footing_at"):
        apply_footing_marks(d, spec["footing_at"], thick=spec.get("footing_t_by"))
    return d
