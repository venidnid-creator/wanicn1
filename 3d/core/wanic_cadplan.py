"""แบบแปลน DXF / DWG → โมเดล 3 มิติ (owner, 3 Dec: «เพิ่มเติมการนำเข้า pdf ให้นำเข้าไฟล์ DXF , DWG ได้ด้วย»
— «ให้ขึ้น 3D ได้»).

A CAD file goes the same road as a PDF plan, so everything the PDF import does — the plan read by itself,
the tracing tools, the symbol finder, the runs, several floors, roof → piles, and the model built from it —
works on it unchanged:

1. a DWG is turned into a DXF by the LibreDWG converter shipped with the program (``formats.dwg_bridge``);
2. the model space is split into its drawings — the plans laid side by side in one file — by the gaps
   between them (a sheet frame or a site line much larger than a house does not join them);
3. each drawing is written as one PDF page at a known scale (1:100 unless the drawing is too big for a
   page), lines as lines, arcs as curves (a door's swing stays a swing), solid fills as fills (columns),
   centre and hidden lines dashed, and every text as real text (room names, door/window tags, «แปลนพื้นชั้น
   2» — the page's title, which sets its floor);
4. the pen: the entity's lineweight, else its layer's; a file with none set gets the usual office pens by
   layer name — walls heavy, doors / windows / furniture / hatching fine — so the walls are found.

The scale is exact (the file's own units, ``$INSUNITS``; a unitless file is judged by its size), so the
pages come in calibrated.
"""
from __future__ import annotations

import math
import os
import re
import tempfile

MM_PT = 72.0 / 25.4
MARGIN_PT = 36.0
MAX_PAGE_PT = 14000.0                    # PDF's own page limit is 14 400 pt
GAP_M = 2.5                              # drawings this far apart are separate pages
BIG_M = 45.0                             # an entity longer than this (a sheet frame, a site line) joins nothing
SMALL = 12                               # a cluster with fewer primitives is a label of the one nearest
NEAR_M = 6.0

#: $INSUNITS → metres per unit
UNITS = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 14: 0.1}

_WALL = re.compile(r"WALL|ผนัง|A-WAL|กำแพง|COL|เสา", re.I)
_FINE = re.compile(r"WIN|DOOR|ประตู|หน้าต่าง|FUR|เฟอร์|GLASS|HATCH|DIM|TEXT|SANI|สุขภัณฑ์|ELEC|ไฟฟ้า|SYM", re.I)
_HIDDEN = {"", "CONTINUOUS", "BYLAYER", "BYBLOCK"}
_FRAME = re.compile(r"FRAME|BORDER|TITLE|SHEET|กรอบ|DEFPOINTS|VPORT|VIEWPORT", re.I)
FRAME_M = 12.0                           # a closed outline larger than this is a frame unless it lies inside a plan


class CadPlanError(Exception):
    pass


def thai_font() -> str | None:
    """A font file with Thai glyphs, so the texts read back as Thai (Tahoma on Windows)."""
    win = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    cands = [os.path.join(win, "Fonts", n) for n in ("tahoma.ttf", "LeelawUI.ttf", "leelawad.ttf", "cordia.ttc")]
    cands += ["/usr/share/fonts/opentype/tlwg/Loma.otf", "/usr/share/fonts/truetype/tlwg/Garuda.ttf",
              "/usr/share/fonts/truetype/tlwg/Loma.ttf", "/System/Library/Fonts/Supplemental/Thonburi.ttc",
              "/Library/Fonts/Thonburi.ttf"]
    return next((c for c in cands if os.path.isfile(c)), None)


def load(path: str):
    """The DXF document of a .dxf or .dwg file."""
    import ezdxf
    from ezdxf import recover
    p = str(path)
    if p.lower().endswith(".dwg"):
        from pathlib import Path
        try:
            from formats import dwg_bridge
        except Exception as e:                           # noqa: BLE001
            raise CadPlanError(f"ไม่มีตัวแปลงไฟล์ DWG ในชุดโปรแกรม: {e}") from e
        if not dwg_bridge.have_dwg_support():
            raise CadPlanError("ไม่พบตัวแปลง DWG (LibreDWG dwg2dxf) — บันทึกเป็น DXF จากโปรแกรม CAD แล้วนำเข้าแทน")
        try:
            p = str(dwg_bridge.dwg_to_dxf(Path(p)))
        except Exception as e:                           # noqa: BLE001
            raise CadPlanError(f"แปลงไฟล์ DWG ไม่ได้: {e}") from e
    try:
        return ezdxf.readfile(p)
    except Exception:                                    # noqa: BLE001 - a damaged file: the recover reader
        doc, _auditor = recover.readfile(p)
        return doc


def unit_m(doc, extent_units: float = 0.0) -> float:
    """Metres per drawing unit: the file's own, else judged by how big the drawings are."""
    u = int(doc.header.get("$INSUNITS", 0) or 0)
    if u in UNITS:
        return UNITS[u]
    if extent_units > 2000:                              # a house in millimetres
        return 0.001
    if extent_units > 200:
        return 0.01
    return 1.0


# ---------------------------------------------------------------- the primitives, blocks exploded

def _layer_attr(doc, e, attr, default):
    try:
        lay = doc.layers.get(e.dxf.layer)
        return lay.dxf.get(attr, default)
    except Exception:                                    # noqa: BLE001
        return default


def _pen_mm(doc, e) -> float:
    lw = e.dxf.get("lineweight", -1)
    if lw is None or lw < 0:
        lw = _layer_attr(doc, e, "lineweight", -3)
    if lw is not None and lw >= 0:
        return max(lw / 100.0, 0.05)
    name = e.dxf.get("layer", "")
    if _WALL.search(name):
        return 0.5
    if _FINE.search(name):
        return 0.13
    return 0.25


def _dashed(doc, e) -> bool:
    lt = (e.dxf.get("linetype", "BYLAYER") or "BYLAYER").upper()
    if lt == "BYLAYER":
        lt = (_layer_attr(doc, e, "linetype", "CONTINUOUS") or "CONTINUOUS").upper()
    return lt not in _HIDDEN


def _texts_of(e):
    """(x, y, text, height, rotation°) of a TEXT / MTEXT / ATTRIB."""
    t = e.dxftype()
    try:
        if t == "MTEXT":
            s = e.plain_text()
            ins = e.dxf.insert
            h = e.dxf.get("char_height", 2.5)
            rot = e.get_rotation() if hasattr(e, "get_rotation") else e.dxf.get("rotation", 0.0)
        else:
            s = e.plain_text() if hasattr(e, "plain_text") else e.dxf.text
            ins = e.dxf.insert
            al = e.dxf.get("halign", 0) or e.dxf.get("valign", 0)
            if al and e.dxf.hasattr("align_point"):
                ins = e.dxf.align_point
            h = e.dxf.get("height", 2.5)
            rot = e.dxf.get("rotation", 0.0)
    except Exception:                                    # noqa: BLE001
        return None
    s = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), str(s or ""))
    s = re.sub(r"%%[cC]", "Ø", s).replace("%%d", "°").replace("%%D", "°").replace("%%p", "±").strip()
    if not s:
        return None
    return (float(ins[0]), float(ins[1]), s, float(h or 2.5), float(rot or 0.0))


def primitives(doc, entities=None, depth=0):
    """Every drawable piece of the model space with blocks exploded: dicts with kind "path"/"fill"/"text"."""
    from ezdxf import path as EP
    out = []
    if entities is None:
        entities = doc.modelspace()
    for e in entities:
        t = e.dxftype()
        if t in ("DIMENSION", "ARC_DIMENSION", "LEADER", "MLEADER", "VIEWPORT", "POINT", "IMAGE", "WIPEOUT"):
            continue                                     # dimensions and leaders: not the building
        if t == "INSERT":
            if depth < 8:
                try:
                    out += primitives(doc, list(e.virtual_entities()), depth + 1)
                except Exception:                        # noqa: BLE001 - a block that will not explode
                    pass
                for a in getattr(e, "attribs", []) or []:
                    q = _texts_of(a)
                    if q:
                        out.append({"kind": "text", "t": q, "layer": a.dxf.get("layer", "")})
            continue
        if t in ("TEXT", "MTEXT", "ATTRIB"):
            q = _texts_of(e)
            if q:
                out.append({"kind": "text", "t": q, "layer": e.dxf.get("layer", "")})
            continue
        if t == "HATCH":
            if not e.dxf.get("solid_fill", 0):
                continue
            try:
                for p in EP.from_hatch(e):
                    out.append({"kind": "fill", "path": p, "pen": 0.05, "layer": e.dxf.get("layer", "")})
            except Exception:                            # noqa: BLE001
                pass
            continue
        if t in ("SOLID", "TRACE"):
            try:
                v = [e.dxf.vtx0, e.dxf.vtx1, e.dxf.vtx3, e.dxf.vtx2]
                out.append({"kind": "fill", "path": EP.from_vertices(v, close=True), "pen": 0.05,
                            "layer": e.dxf.get("layer", "")})
            except Exception:                            # noqa: BLE001
                pass
            continue
        if t in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"):
            try:
                p = EP.make_path(e)
            except Exception:                            # noqa: BLE001
                continue
            if len(p) == 0:
                continue
            out.append({"kind": "path", "path": p, "pen": _pen_mm(doc, e), "dash": _dashed(doc, e),
                        "layer": e.dxf.get("layer", ""), "closed": bool(p.is_closed)})
    return out


def _bbox(pr):
    if pr["kind"] == "text":
        x, y, _s, h, _r = pr["t"]
        return (x, y, x + h, y + h)
    xs, ys = [], []
    for v in pr["path"].control_vertices():
        xs.append(v.x)
        ys.append(v.y)
    if not xs:
        s = pr["path"].start
        return (s.x, s.y, s.x, s.y)
    return (min(xs), min(ys), max(xs), max(ys))


# ---------------------------------------------------------------- the drawings in the file

def clusters(prims, um: float) -> list:
    """The drawings: lists of primitives, each a group the gaps between them separate."""
    if not prims:
        return []
    boxes = [_bbox(p) for p in prims]
    gap = GAP_M / um
    big = BIG_M / um
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent.setdefault(parent[a], parent[a])
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    owner: dict = {}                                     # grid cell → the first primitive in it
    joined = []
    later = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        size = max(x1 - x0, y1 - y0)
        if size > big or _FRAME.search(prims[i].get("layer", "") or "") or \
                (prims[i].get("closed") and size > FRAME_M / um):
            later.append(i)                              # a frame or a site line joins nothing
            continue
        joined.append(i)
        find(i)
        for cx in range(int(math.floor(x0 / gap)), int(math.floor(x1 / gap)) + 1):
            for cy in range(int(math.floor(y0 / gap)), int(math.floor(y1 / gap)) + 1):
                o = owner.setdefault((cx, cy), i)
                if o != i:
                    union(i, o)
    # cells are coarse: neighbours also join (anything within one gap)
    for (cx, cy), o in list(owner.items()):
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            n = owner.get((cx + dx, cy + dy))
            if n is not None:
                union(o, n)
    groups: dict = {}
    for i in joined:
        groups.setdefault(find(i), []).append(i)
    gs = list(groups.values())
    bigs = [g for g in gs if sum(prims[i]["kind"] != "text" for i in g) >= SMALL]
    if not bigs:                                         # a tiny drawing: all of it is the one plan
        bigs = [[i for g in gs for i in g]] if gs else []
    smalls = [g for g in gs if g not in bigs and bigs and not set(g) <= set(bigs[0])]

    def ext(g):
        return (min(boxes[i][0] for i in g), min(boxes[i][1] for i in g),
                max(boxes[i][2] for i in g), max(boxes[i][3] for i in g))
    exts = [ext(g) for g in bigs]
    near = NEAR_M / um
    for g in smalls:                                     # a title or a note below a plan goes with that plan
        x0, y0, x1, y1 = ext(g)
        best, bd = None, near
        for k, (a0, b0, a1, b1) in enumerate(exts):
            d = math.hypot(max(a0 - x1, x0 - a1, 0.0), max(b0 - y1, y0 - b1, 0.0))
            if d <= bd:
                best, bd = k, d
        if best is not None:
            bigs[best] += g
    exts = [ext(g) for g in bigs]
    tol = 0.5 / um
    for i in later:                                      # a long wall or outline that lies inside a plan stays
        x0, y0, x1, y1 = boxes[i]
        for k, (a0, b0, a1, b1) in enumerate(exts):
            if x0 >= a0 - tol and y0 >= b0 - tol and x1 <= a1 + tol and y1 <= b1 + tol:
                bigs[k].append(i)
                break
    out = [[prims[i] for i in g] for g in bigs]
    # reading order: rows top to bottom, left to right within a row
    def key(c):
        x0, _y0, _x1, y1 = _ext(c)
        return (-round(y1 * um / 20.0), x0)
    out.sort(key=key)
    return out


def _ext(c):
    bs = [_bbox(p) for p in c]
    return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))


# ---------------------------------------------------------------- the PDF

def _scale_for(exts, um) -> float:
    """1:100, or the next usual scale that puts the biggest drawing on a page."""
    for s in (100.0, 200.0, 250.0, 500.0, 1000.0, 2000.0, 5000.0):
        k = um * 1000.0 / s * MM_PT
        if all(max(x1 - x0, y1 - y0) * k + 2 * MARGIN_PT <= MAX_PAGE_PT for x0, y0, x1, y1 in exts):
            return s
    return 10000.0


def to_pdf(path: str, out_pdf: str | None = None) -> tuple:
    """The CAD file's drawings as a PDF, one page each: (pdf path, scale 1:S, metres per unit, pages)."""
    import pymupdf
    doc = load(path)
    prims = primitives(doc)
    if not prims:
        raise CadPlanError("ไม่พบเส้นใน Model space ของไฟล์นี้")
    ex = _ext(prims)
    um0 = unit_m(doc, 0.0) if int(doc.header.get("$INSUNITS", 0) or 0) in UNITS else None
    if um0 is None:
        cs = clusters(prims, 1.0)                        # first look, in "metres": the drawings' own size
        sizes = sorted(max(_ext(c)[2] - _ext(c)[0], _ext(c)[3] - _ext(c)[1]) for c in cs) or \
            [max(ex[2] - ex[0], ex[3] - ex[1])]
        um0 = unit_m(doc, sizes[len(sizes) // 2])
    um = um0
    cs = clusters(prims, um)
    if not cs:
        raise CadPlanError("ไม่พบแบบแปลนในไฟล์นี้ (เส้นน้อยเกินไป)")
    exts = [_ext(c) for c in cs]
    S = _scale_for(exts, um)
    k = um * 1000.0 / S * MM_PT                          # page points per drawing unit
    font = thai_font()
    pdf = pymupdf.open()
    for c, (x0, y0, x1, y1) in zip(cs, exts):
        W = (x1 - x0) * k + 2 * MARGIN_PT
        H = (y1 - y0) * k + 2 * MARGIN_PT
        pg = pdf.new_page(width=max(W, 72.0), height=max(H, 72.0))

        def P(x, y):
            return pymupdf.Point((x - x0) * k + MARGIN_PT, (y1 - y) * k + MARGIN_PT)
        sh = pg.new_shape()
        texts = []
        for pr in c:
            if pr["kind"] == "text":
                texts.append(pr["t"])
                continue
            p = pr["path"]
            drew = False
            for sub in (p.sub_paths() if p.has_sub_paths else [p]):
                cur = sub.start
                for cmd in sub.commands():
                    t = cmd.type.name
                    if t == "MOVE_TO":
                        cur = cmd.end
                        continue
                    if t == "LINE_TO":
                        if (cmd.end - cur).magnitude > 1e-9:
                            sh.draw_line(P(cur.x, cur.y), P(cmd.end.x, cmd.end.y))
                            drew = True
                    elif t == "CURVE3_TO":
                        c1 = cur + (cmd.ctrl - cur) * (2.0 / 3.0)
                        c2 = cmd.end + (cmd.ctrl - cmd.end) * (2.0 / 3.0)
                        sh.draw_bezier(P(cur.x, cur.y), P(c1.x, c1.y), P(c2.x, c2.y), P(cmd.end.x, cmd.end.y))
                        drew = True
                    elif t == "CURVE4_TO":
                        sh.draw_bezier(P(cur.x, cur.y), P(cmd.ctrl1.x, cmd.ctrl1.y), P(cmd.ctrl2.x, cmd.ctrl2.y),
                                       P(cmd.end.x, cmd.end.y))
                        drew = True
                    cur = cmd.end
            if not drew:
                continue
            if pr["kind"] == "fill":
                sh.finish(width=0.1, color=(0, 0, 0), fill=(0, 0, 0), closePath=True)
            else:
                sh.finish(width=pr["pen"] * MM_PT, color=(0, 0, 0), closePath=False,
                          dashes="[4 2] 0" if pr.get("dash") else None)
        sh.commit()
        for x, y, s, h, rot in texts:
            size = max(h * k, 2.0)
            q = P(x, y)
            for n, line in enumerate(s.splitlines() or [s]):
                kw = {"fontsize": size, "color": (0, 0, 0)}
                if font:
                    kw.update(fontname="thai", fontfile=font)
                at = pymupdf.Point(q.x, q.y + n * size * 1.25)
                if abs(rot) > 0.5:
                    kw["morph"] = (q, pymupdf.Matrix(-rot))
                try:
                    pg.insert_text(at, line, **kw)
                except Exception:                        # noqa: BLE001 - a text the font cannot set
                    pass
    if out_pdf is None:
        d = tempfile.mkdtemp(prefix="wanic-cad-")
        out_pdf = os.path.join(d, re.sub(r"[^\w\-]+", "_", os.path.splitext(os.path.basename(str(path)))[0])
                               + ".pdf")
    pdf.save(out_pdf, garbage=3, deflate=True)
    n = pdf.page_count
    pdf.close()
    return out_pdf, S, um, n


def read(path: str) -> tuple:
    """The CAD file read like a PDF plan: (pdf path, pages) — every page calibrated to its exact scale."""
    from core import wanic_pdfplan as PP
    pdf, S, _um, _n = to_pdf(path)
    pages = PP.read(pdf, scale=S)
    for p in pages:
        p.calibrated = True
        p.notes.insert(0, f"จากไฟล์ CAD ({os.path.basename(str(path))}) มาตราส่วน 1:{S:g} ตามหน่วยของไฟล์")
    return pdf, pages
