"""Words and table rows from any kind of ราคากลาง PDF, for ว651.

* a PDF with text (e-GP, a program's own print, a spreadsheet saved as PDF), its page upright or turned;
* text drawn with the old Thai fonts (legacy code points) or with tone marks lost as «?»;
* a table with ruling lines or without them;
* a scan or a photo of the paper (no text at all): read by OCR (tesseract, Thai + English).

The rows come out as the rows of a spreadsheet: one list of cells per printed line, the cells in the
columns of the table, so `procure.parse_rows` reads them like an .xls.
"""
from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import tempfile
from pathlib import Path

OCR_DPI = 300
_MODE = {"ocr": False}
LAST = {"ocr_pages": 0, "scan_pages": 0, "skew": 0.0}            # pages of the last PDF that were read by OCR (procure tells the user)
THAI = "\u0e00-\u0e7f"


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def bare(s: str) -> str:
    """Text without spaces and Thai tone marks (OCR often loses or adds them), and the letters OCR mixes up
    (ซ/ช) made one: for matching headings and labels."""
    s = _norm(s).replace("\u0e4d\u0e32", "\u0e33").replace("ซ", "ช")
    return re.sub("[\u0e47-\u0e4e]", "", s)


HEADINGS = ("ลำดับที่", "ลำดับ", "รายการ", "รายการงานก่อสร้าง", "รายการ/รายละเอียด", "หน่วย", "จำนวน", "ปริมาณ",
            "ปริมาณงาน", "ราคาต่อหน่วย", "ราคาทุน", "ค่างานต้นทุน", "ราคากลาง", "ราคาต่อหน่วยXFN", "FN", "Factor F",
            "ค่าวัสดุ", "ค่าแรงงาน", "ค่าแรง", "จำนวนเงิน", "รวม", "รวมค่าวัสดุและค่าแรงงาน", "หมายเหตุ", "ตามสัญญา",
            "XFN", "ราคาหน่วยละ", "เป็นเงิน")
_BARE_HEADINGS = {bare(h).lower(): h for h in HEADINGS}


def heading(cell: str) -> str:
    """A heading cell read by OCR as the heading it is («หนวย» → «หน่วย», «ลำดoaับที» → «ลำดับที่»); anything
    else unchanged."""
    import difflib
    b = bare(cell).lower()
    if b in _BARE_HEADINGS:
        return _BARE_HEADINGS[b]
    if re.search(f"[{THAI}]", b):
        b = re.sub(r"[a-z'!|‘’\".,:;_-]", "", b)       # stray marks OCR puts into Thai words
        if b in _BARE_HEADINGS:
            return _BARE_HEADINGS[b]
    best = difflib.get_close_matches(b, list(_BARE_HEADINGS), n=1, cutoff=0.8) if len(b) >= 4 else []
    return _BARE_HEADINGS[best[0]] if best else cell


# -- words of a page --------------------------------------------------------------------------------

def fix_spaces(s: str) -> str:
    """«ต ำบล», «น ้ำ»: a space a PDF put before a Thai vowel or tone mark that sits on the letter before it."""
    return re.sub("(?<=[\u0e01-\u0e2e\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]) +(?=[\u0e31\u0e33-\u0e3a\u0e47-\u0e4e])", "", s)


def text_words(page) -> list:
    """The page's own text as words (x0, y0, x1, y1, text) in the page as shown (turned pages too),
    Thai from the old fonts decoded and lost tone marks put back."""
    import pymupdf
    from . import boqread as BR
    words = page.get_text("words")
    if page.rotation:                       # landscape printed as a turned page (e-GP): words come unturned
        m = page.rotation_matrix
        words = [tuple(pymupdf.Rect(w[:4]) * m) + tuple(w[4:]) for w in words]
    legacy = BR.looks_legacy(" ".join(w[4] for w in words))
    out = []
    for w in words:
        t = w[4]
        if legacy:
            t = BR.decode_legacy(t)
        t = BR.fix_marks(t)
        out.append((w[0], w[1], w[2], w[3], t))
    return out


def needs_ocr(page, words) -> bool:
    """A scanned page: almost no text but a picture over most of it."""
    if sum(len(w[4]) for w in words) > 40:
        return False
    area = page.rect.width * page.rect.height
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        if (x1 - x0) * (y1 - y0) > 0.4 * area:
            return True
    return False


def even_light(img):
    """A photo lit unevenly (shadow of the hand, the fold of the page): each pixel against the paper around it,
    so the paper is white everywhere and the ink stays dark."""
    from PIL import Image, ImageChops, ImageFilter, ImageOps
    w, h = img.size
    small = img.resize((max(1, w // 16), max(1, h // 16)), Image.BILINEAR).filter(ImageFilter.MaxFilter(5))
    bg = small.filter(ImageFilter.GaussianBlur(2)).resize((w, h), Image.BILINEAR)
    ink = ImageChops.subtract(bg, img)                       # how much darker than the paper here
    return ImageOps.invert(ink.point(lambda v: min(255, v * 2)))


def skew_angle(img) -> float:
    """The tilt of the text lines (degrees, + counter-clockwise): the angle that makes the rows of ink sharpest."""
    from PIL import Image
    w, h = img.size
    k = max(1, w // 700)
    sm = img.resize((w // k, h // k)).point(lambda v: 255 if v < 128 else 0)   # ink white on black

    def score(a):
        r = sm.rotate(a, resample=Image.NEAREST, expand=False, fillcolor=0)
        ww, hh = r.size
        rows = list(r.resize((1, hh), Image.BOX).tobytes())          # the ink of each row
        m = sum(rows) / len(rows)
        return sum((v - m) ** 2 for v in rows)

    best = max((a / 2 for a in range(-16, 17)), key=score)
    return max((best + a / 10 for a in range(-4, 5)), key=score)


def page_image(page, dpi: int = OCR_DPI):
    """The page as a grey picture (PIL) ready for OCR: light made even, turned straight, grey shading lifted."""
    import pymupdf
    from PIL import Image
    photo = False
    for info in page.get_image_info():                       # a photo: twice its own pixels, never fewer than dpi
        bw = info["bbox"][2] - info["bbox"][0]
        if bw > 0.4 * page.rect.width and info.get("width"):
            native = info["width"] / (bw / 72.0)
            photo = native < 180                             # a phone picture of the page, not a scanner's
            dpi = int(min(600, max(dpi, 2 * native)))
    zoom = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    LAST["rectified"] = False
    if photo:
        img = even_light(img)
        img = rectify(img)                                   # taken at an angle: the table pulled square
    a = 0.0 if LAST.get("rectified") else skew_angle(img)     # pulled square already: no further turn
    if abs(a) >= 0.3:                                        # a photo or a page fed in crooked
        img = img.rotate(a, resample=Image.BICUBIC, expand=False, fillcolor=255)
    LAST["skew"] = a
    LAST["photo"] = photo
    if photo:
        return img, zoom                                     # grey kept: OCR reads a photo's figures better so
    return img.point(lambda v: 255 if v > 165 else (0 if v < 110 else v)), zoom


def drop_rules(img, n: int = 60):
    """The picture with the table's ruling lines taken out (OCR reads a line through letters as junk): rows or
    columns of pixels that stay dark when averaged over `n` pixels along them are lines, not letters."""
    from PIL import Image, ImageChops, ImageFilter
    w, h = img.size
    dark = lambda v: 255 if v < 80 else 0          # noqa: E731
    hs = img.resize((max(1, w // n), h), Image.BOX).point(dark).resize((w, h), Image.NEAREST)
    vs = img.resize((w, max(1, h // n)), Image.BOX).point(dark).resize((w, h), Image.NEAREST)
    mask = ImageChops.lighter(hs, vs).filter(ImageFilter.MaxFilter(3))
    return Image.composite(Image.new("L", (w, h), 255), img, mask)


def ocr_words(page) -> tuple:
    """(words, image, zoom) by OCR; words are (x0, y0, x1, y1, text) in page points. No OCR program → []."""
    from . import boqread as BR
    exe = BR.tesseract_path()
    if not exe:
        return [], None, 1.0
    img, zoom = page_image(page)
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "p.png")
        drop_rules(img).save(src)
        env = dict(os.environ)
        td = Path(exe).parent / "tessdata"
        if td.exists():
            env["TESSDATA_PREFIX"] = str(td)
        kw = dict(capture_output=True, timeout=300, env=env)
        if os.name == "nt":
            kw["creationflags"] = 0x08000000                 # no console window
        r = subprocess.run([exe, src, os.path.join(d, "o"), "-l", "tha+eng", "--psm", "6",
                            "-c", "preserve_interword_spaces=1", "tsv"], check=False, **kw)
        tsv = os.path.join(d, "o.tsv")
        if r.returncode != 0 or not os.path.exists(tsv):
            return [], img, zoom
        with open(tsv, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))
    words = []
    for r in rows:
        t = (r.get("text") or "").strip()
        if not t or r.get("conf") in ("-1", None):
            continue
        x, y, w, h = (float(r[k]) / zoom for k in ("left", "top", "width", "height"))
        if t in ("|", "i", "I", "l", "!", "'", "‘", "’", "_", "—", "[", "]", "{", "}") or re.fullmatch(r"[|_\-=~.]+", t):
            continue                                       # the stub of a ruling line, not a letter
        words.append((x, y, x + w, y + h, t, (r["block_num"], r["par_num"], r["line_num"])))
    if LAST.get("photo") and words:
        words = reread_figures(words, drop_rules(img), zoom, exe, env, kw)
    return words, img, zoom


def reread_figures(words, img, zoom, exe, env, kw) -> list:
    """A photo: every figure read a second time by itself, digits only — each one cut out and set on its own line
    of one tall picture, so a single OCR run reads them all far more surely than inside the whole page."""
    from PIL import Image
    groups = {}
    for w in words:
        groups.setdefault(w[5], []).append(w)
    toks = []                                       # (words of the figure, box in pixels)
    for ln in groups.values():
        ln = sorted(ln, key=lambda w: w[0])
        cur = []
        for w in ln + [None]:
            if w is not None and cur and w[0] - cur[-1][2] <= 0.45 * max(4.0, w[3] - w[1]):
                cur.append(w)
                continue
            if cur:
                txt = "".join(v[4] for v in cur)
                if sum(c.isdigit() for c in txt) >= max(2, 0.5 * len(txt)):
                    toks.append(cur)
            cur = [w] if w is not None else []
    if not toks:
        return words
    pad, gap = 6, 30
    crops = []
    for t in toks:
        x0 = int(min(v[0] for v in t) * zoom) - pad
        y0 = int(min(v[1] for v in t) * zoom) - pad
        x1 = int(max(v[2] for v in t) * zoom) + pad
        y1 = int(max(v[3] for v in t) * zoom) + pad
        crops.append(img.crop((max(0, x0), max(0, y0), x1, y1)))
    W = max(c.size[0] for c in crops) + 2 * gap
    H = sum(c.size[1] + gap for c in crops) + gap
    sheet = Image.new("L", (W, H), 255)
    tops, y = [], gap
    for c in crops:
        sheet.paste(c, (gap, y))
        tops.append((y, y + c.size[1]))
        y += c.size[1] + gap
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "n.png")
        sheet.save(src)
        r = subprocess.run([exe, src, os.path.join(d, "n"), "-l", "eng", "--psm", "6",
                            "-c", "tessedit_char_whitelist=0123456789.,-", "tsv"], check=False, **kw)
        tsv = os.path.join(d, "n.tsv")
        if r.returncode != 0 or not os.path.exists(tsv):
            return words
        with open(tsv, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))
    found = [""] * len(toks)
    for rr in rows:
        t = (rr.get("text") or "").strip()
        if not t or rr.get("conf") in ("-1", None):
            continue
        cy = float(rr["top"]) + float(rr["height"]) / 2
        k = next((i for i, (a, b) in enumerate(tops) if a - gap / 2 <= cy <= b + gap / 2), None)
        if k is not None:
            found[k] = (found[k] + t) if found[k] else t
    drop, add = set(), []
    for t, new in zip(toks, found):
        if new and re.search(r"\d", new):
            drop.update(id(v) for v in t)
            add.append((min(v[0] for v in t), min(v[1] for v in t), max(v[2] for v in t), max(v[3] for v in t),
                        new, t[0][5]))
    return [w for w in words if id(w) not in drop] + add


# -- columns -------------------------------------------------------------------------------------------

def raster_rules(img, zoom: float) -> tuple:
    """(x of the vertical ruling lines, (top, bottom) of the ruled table) of a scanned page, in page points:
    pixel columns that are dark over a long run."""
    if img is None:
        return [], None
    k = max(1, round(zoom * 72 / 100))                 # look at it at about 100 dpi: fast enough in plain Python
    img = img.resize((img.size[0] // k, img.size[1] // k))
    zoom = zoom / k
    w, h = img.size
    px = img.load()
    dark = []
    for x in range(0, w):
        run = best = 0
        start = best_span = None
        for y in range(0, h):
            if px[x, y] < 128:
                if run == 0:
                    start = y
                run += 1
                if run > best:
                    best, best_span = run, (start, y)
            elif run and run < 6:
                run = 0
            elif run:
                run -= 1                               # a small break (a letter crossing) is not the end
        dark.append((best, best_span))
    need = 0.18 * h
    xs, cur, spans = [], [], []
    for x, (v, sp) in enumerate(dark):
        if v >= need:
            cur.append(x)
            spans.append(sp)
        elif cur:
            xs.append(sum(cur) / len(cur))
            cur = []
    if cur:
        xs.append(sum(cur) / len(cur))
    out = []
    for x in xs:
        if not out or x - out[-1] > 8:
            out.append(x)
    band = None
    if spans:
        tops = sorted(sp[0] for sp in spans)
        bots = sorted(sp[1] for sp in spans)
        band = (tops[len(tops) // 2] / zoom, bots[len(bots) // 2] / zoom)
    return [x / zoom for x in out], band


def vector_rules(page, dx: float = 0.0) -> list:
    """x of the vertical ruling lines drawn in a text PDF (page as shown): short cell borders on one x added up,
    kept where they cover a good part of the page."""
    import pymupdf
    m = page.rotation_matrix if page.rotation else None
    tot = {}
    try:
        drawings = page.get_drawings()
    except Exception:
        return []
    for d in drawings:
        for it in d.get("items", []):
            if it[0] == "l":
                a, b = it[1], it[2]
            elif it[0] == "re":
                r = it[1]
                if r.width > 2.5:
                    continue
                a, b = pymupdf.Point(r.x0, r.y0), pymupdf.Point(r.x0, r.y1)
            else:
                continue
            if m is not None:
                a, b = a * m, b * m
            if abs(a.x - b.x) <= 1.0 and abs(a.y - b.y) > 4:
                x = round((a.x + b.x) / 2 + dx, 0)
                tot[x] = tot.get(x, 0.0) + abs(a.y - b.y)
    h = page.rect.height
    xs = sorted(x for x, L in tot.items() if L > 0.2 * h)
    out = []
    for x in xs:
        if not out or x - out[-1] > 4:
            out.append(x)
    return out


def group_lines(words) -> list:
    """Words in printed lines, top to bottom, each line left to right."""
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines, cur, cy = [], [], None
    for w in words:
        y = (w[1] + w[3]) / 2
        if cy is not None and abs(y - cy) > max(2.5, (w[3] - w[1]) * 0.45):
            lines.append(sorted(cur, key=lambda v: v[0]))
            cur = []
        cur.append(w)
        cy = y if cy is None or len(cur) == 1 else (cy * (len(cur) - 1) + y) / len(cur)
    if cur:
        lines.append(sorted(cur, key=lambda v: v[0]))
    return lines


def join_words(ws) -> str:
    """Words of one cell as text; OCR spaces between Thai letters taken out."""
    s = " ".join(w[4] for w in sorted(ws, key=lambda v: v[0])).replace("\u0e4d\u0e32", "\u0e33")
    s = fix_spaces(s)
    if _MODE["ocr"]:                                   # OCR spaces every Thai letter; a text PDF's spaces are real
        s = re.sub(f"(?<=[{THAI}]) (?=[{THAI}])", "", s)
    s = re.sub(f"(?<=[{THAI}]) ?\\. ?(?=[{THAI}])", ".", s)            # «ตร . ม .» → «ตร.ม.»
    s = re.sub(f"(?<=[{THAI}]) \\.$", ".", s)
    s = re.sub(r"(?<=\d) (?=[\d,.]*\d)", "", s) if re.fullmatch(r"[\d,. ]+", s) else s   # «1 ,234.50»
    return " ".join(s.split())


def fix_number(s: str) -> str:
    """A number as OCR reads it: «20.760.26» → «20,760.26» (a comma seen as a point), «561.19.» → «561.19»."""
    t = s.strip().strip(".").replace(" ", "")
    m = re.fullmatch(f"[{THAI}a-zA-Z'‘]{{1,2}}([\\d.,]+)", t)          # «ว 20.760.26»: a speck read as a letter
    if m:
        t = m.group(1)
    if not re.fullmatch(r"[\d.,]+", t) or not re.search(r"\d", t):
        return s
    if t.count(".") >= 2:
        head, _, tail = t.rpartition(".")
        t = head.replace(".", ",") + "." + tail
    return t


def _junk(s: str) -> bool:
    """A cell OCR made from a speck or the end of a ruling line: «-», «.», «|», one stray letter."""
    t = re.sub(r"[\s\-=.|'‘’\"!,:;_~]", "", s)
    return len(t) <= 1 and not t.isdigit()


UNITS = ("ตร.ม.", "ลบ.ม.", "ม.", "เมตร", "กก.", "ตัน", "ชุด", "แห่ง", "งาน", "จุด", "ท่อน", "ต้น", "บ่อ", "ป้าย",
         "หลัก", "กล่อง", "แผ่น", "ตัว", "อัน", "เส้น", "คู่", "บาน", "ลิตร", "เครื่อง", "หลัง", "ห้อง", "ช่อง", "ม", "L/S",
         "ตร.ว.", "ไร่", "ถุง", "กระสอบ", "ลูก", "คัน", "ท่อ", "ซม.", "มม.")


def _is_unit(t: str) -> bool:
    return t.strip() in UNITS or bool(re.fullmatch(f"[{THAI}]{{1,4}}\\.(?:[{THAI}]{{1,2}}\\.)?", t.strip()))


def _cut(ln, cols) -> list:
    cells = [[] for _ in cols]
    for w in ln:
        xm = min((w[0] + w[2]) / 2, w[0] + 2)
        k = next((i for i, (a, b) in enumerate(cols) if a <= xm < b), None)
        if k is None:
            k = 0 if xm < cols[0][0] else len(cols) - 1
        cells[k].append(w)
    return [join_words(c) for c in cells]


def _is_header(text: str) -> bool:
    t = bare(text)
    return "รายการ" in t and "หนวย" in t and any(k in t for k in ("จำนวน", "ปรมาณ", "ปริมาณ", "ราคา"))


def _cells(ln, gap: float = 12.0) -> list:
    """Words of a line in groups split at wide gaps: [(x0, x1, text)]."""
    out, cur = [], []
    for w in ln:
        if cur and w[0] - cur[-1][2] > gap:
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [(c[0][0], max(v[2] for v in c), join_words(c)) for c in out]


def header_edges(lines, h: int) -> list:
    """Column edges from the heading line (a table without ruling lines): between two headings, the edge sits
    just left of the right one's start, so long names that run under the right heading's centre stay left; the
    name column ends where the next heading begins."""
    cells = _cells(lines[h], gap=10.0)
    if h + 1 < len(lines):                   # a second heading line (ราคาต่อหน่วย / X FN) can add a column
        below = [c for c in _cells(lines[h + 1], gap=10.0) if not re.search(r"\d", c[2])]
        for c in below:
            if not any(a - 2 <= (c[0] + c[1]) / 2 <= b + 2 for a, b, _t in cells):
                cells.append(c)
        cells.sort()
    edges = [cells[0][0] - 40]
    for (a0, a1, _ta), (b0, b1, _tb) in zip(cells, cells[1:]):
        # numbers are written to the right under their heading: the column of b starts at the middle of the gap
        edges.append((a1 + b0) / 2)
    edges.append(cells[-1][1] + 60)
    return edges


def rows_from_words(words, edges=None, band=None, ocr=None, carry=None) -> list:
    """Rows of cells from positioned words: the lines above the heading as title rows (one cell, or
    «label   value»), then each table line cut at the column edges (ruling lines of a scan, else the headings)."""
    _MODE["ocr"] = bool(ocr) if ocr is not None else (edges is not None or band is not None)
    lines = group_lines(words)
    h = next((i for i, ln in enumerate(lines) if _is_header(" ".join(w[4] for w in ln))), -1)
    if h < 0 and carry and carry.get("edges"):         # a later page of the same table, without its heading
        edges, h = carry["edges"], -1
        lines = [ln for ln in lines if not re.fullmatch(r"\s*-?\s*\d+\s*-?\s*", " ".join(w[4] for w in ln))]
        out = []
        for ln in lines:
            r = _cut(ln, list(zip(edges, edges[1:])))
            u, nm = carry.get("unit_col"), carry.get("name_col")
            if u is not None and nm is not None:
                parts = r[u].split()
                if len(parts) > 1 and _is_unit(parts[-1]):
                    r[nm], r[u] = (r[nm] + " " + " ".join(parts[:-1])).strip(), parts[-1]
            if any(r):
                out.append(r)
        return out
    if h < 0:
        return [[c[2] for c in _cells(ln, gap=18.0)] for ln in lines]
    rows = [[c[2] for c in _cells(ln, gap=18.0)] for ln in lines[:h]]
    if ocr is None:
        ocr = edges is not None or band is not None
    _MODE["ocr"] = bool(ocr)
    if edges:
        edges = sorted(edges)
    if not edges or len(edges) < 4:
        edges = header_edges(lines, h)
    cols = list(zip(edges, edges[1:]))
    if carry is not None:
        carry["edges"] = edges
    # a heading written on two or three lines («ราคาต่อ» / «หน่วย X FN»): one heading row
    frag = lambda ln: not re.search(r"\d", " ".join(w[4] for w in ln)) and len(_cells(ln, gap=18.0)) <= 4  # noqa
    top = h
    if h > 0 and frag(lines[h - 1]) and min(w[1] for w in lines[h]) - max(w[3] for w in lines[h - 1]) < 14:
        top = h - 1
    end = h + 1
    while end < len(lines) and end <= h + 2 and frag(lines[end]) and \
            min(w[1] for w in lines[end]) - max(w[3] for w in lines[end - 1]) < 14:
        end += 1
    if end - top > 1:
        merged = [w for ln in lines[top:end] for w in ln]
        parts = [_cut(ln, cols) for ln in lines[top:end]]           # line by line, then column by column
        head = ["".join(p[k] for p in parts) for k in range(len(cols))]
        head = [heading(re.sub(r"\s+", "", c)) if c else "" for c in head]
        rows[top:] = []
        rows = [[c[2] for c in _cells(ln, gap=18.0)] for ln in lines[:top]]
        lines = lines[:top] + [sorted(merged, key=lambda w: w[0])] + lines[end:]
        h = top
        head_row = head
    else:
        head_row = None
    no_col = name_col = unit_col = None
    bottom = band[1] + 3 if band else None
    for ln in lines[h:]:
        if bottom is not None and min(w[1] for w in ln) > bottom:     # below the ruled table: names, dates
            break
        text = " ".join(w[4] for w in ln)
        if re.match(r"^\s*(หน้า|page)\s*\d", text, re.I):
            continue
        cells = [[] for _ in cols]
        for w in ln:
            xm = min((w[0] + w[2]) / 2, w[0] + 2)         # a letter just right of a rule belongs right of it
            k = next((i for i, (a, b) in enumerate(cols) if a <= xm < b), None)
            if k is None:
                k = 0 if xm < cols[0][0] else len(cols) - 1
            cells[k].append(w)
        row = [join_words(c) for c in cells]
        if ln is lines[h] and head_row is not None:
            row = head_row
        if ln is lines[h]:
            heads = [bare(heading(c)) for c in row]
            no_col = next((i for i, c in enumerate(heads) if c.startswith("ลำดับ")), None)
            name_col = next((i for i, c in enumerate(heads) if c.startswith("รายการ")), None)
            unit_col = next((i for i, c in enumerate(heads) if c == "หนวย"), None)
            if carry is not None:
                carry.update(no_col=no_col, name_col=name_col, unit_col=unit_col)
        elif no_col is not None and name_col == no_col + 1:   # «1 ก» | «่อสร้างถนน»: letters of the name that
            m = re.fullmatch(r"(\d*)\s*(\D.*)", row[no_col])     # fell left of the rule go back to the name
            if m and m.group(2).strip():
                row[no_col] = m.group(1)
                row[name_col] = (m.group(2).strip() + row[name_col]).strip()
        if unit_col is not None and name_col is not None and ln is not lines[h]:
            parts = row[unit_col].split()
            if len(parts) > 1 and _is_unit(parts[-1]):         # a long name runs on past its column
                row[name_col] = (row[name_col] + " " + " ".join(parts[:-1])).strip()
                row[unit_col] = parts[-1]
        if ocr:
            row = ["" if _junk(c) else fix_number(re.sub(r"^[=|'‘’\"~_:;!]+\s*", "", c)) for c in row]
            if not any(row):
                continue
        if ln is lines[h] or (ln is lines[min(h + 1, len(lines) - 1)] and not any(re.search(r"\d", c) for c in row)):
            row = [heading(c) for c in row]
        rows.append(row)
    return rows


# -- a table printed in two halves (columns past the paper's width go on later pages) -------------------

def _thai_share(words) -> float:
    letters = sum(len(re.findall(f"[{THAI}]", w[4])) for w in words)
    return letters / max(1, sum(len(w[4]) for w in words))


def stitch_pages(pages, rules_of=None) -> list | None:
    """A spreadsheet printed «down, then over»: the left columns (with รายการ) on the first pages and the
    columns that did not fit (ราคากลาง …) on the pages after them, line for line at the same heights. Returns the
    words of each joined page — the right half moved to the right of the left one — or None when the pages are
    not like that."""
    n = len(pages)
    if n < 2 or n % 2:
        return None
    has_item = lambda ws: "รายการ" in _norm(" ".join(w[4] for w in ws))     # noqa: E731
    half = n // 2
    left, right = pages[:half], pages[half:]
    by_heading = has_item(left[0][1]) and not any(has_item(ws) for _p, ws in right) \
        and sum(1 for _p, ws in left if _thai_share(ws) > 0.2) >= half - 1
    by_letters = all(_thai_share(ws) > 0.35 for _p, ws in left if len(ws) > 20) \
        and all(_thai_share(ws) < 0.2 for _p, ws in right if len(ws) > 20)    # names left, figures right (a scan)
    if not (by_heading or by_letters):
        return None
    lefts, rights = list(range(half)), list(range(half, n))
    out = []
    for li, ri in zip(lefts, rights):
        (lp, lw), (_rp, rw) = pages[li], pages[ri]
        ly = [(w[1] + w[3]) / 2 for w in lw]
        ry = [(w[1] + w[3]) / 2 for w in rw if re.search(r"\d", w[4])]
        if len(ry) >= 8 and sum(1 for y in ry if any(abs(y - v) < 2.5 for v in ly)) < 0.5 * len(ry):
            return None                                  # the lines do not meet: not two halves of one table
        dx = lp.rect.width
        rules_of = rules_of or (lambda _i, pg: vector_rules(pg))
        rules = list(rules_of(li, lp)) + [x + dx for x in rules_of(ri, pages[ri][0])]
        out.append((list(lw) + [(w[0] + dx, w[1], w[2] + dx, w[3], w[4]) for w in rw], sorted(set(rules))))
    return out


# -- a photo: columns by the order of the figures, checked by their sums ------------------------------

EGP_HEAD = ["ลำดับที่", "รายการ", "หน่วย", "จำนวน", "ราคาต่อหน่วย", "ราคาทุน", "FN", "ราคาต่อหน่วยXFN", "ราคากลาง"]
PR4_HEAD = ["ลำดับที่", "รายการ", "หน่วย", "จำนวน", "ค่าวัสดุราคาต่อหน่วย", "ค่าวัสดุจำนวนเงิน", "ค่าแรงงานราคาต่อหน่วย",
            "ค่าแรงงานจำนวนเงิน", "รวมค่าวัสดุและค่าแรงงาน"]
CODE_ONLY = re.compile(r"^\(?\d+(?:\.\d+)*\.?\)?$")


OCR_DIGITS = str.maketrans({"O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "£": "8", "B": "8",
                            "$": "5", "S": "5", "§": "5", "Z": "2", "z": "2"})


def _val(t: str):
    t = re.sub(r"[|!)\]\[(:;,‘’'\"]+$|^[|!(\[\]:;‘’'\"]+", "", t.strip())
    raw = t.replace(" ", "")
    if raw and sum(c.isdigit() or c in ",." for c in raw) >= 0.6 * len(raw):
        t = raw.translate(OCR_DIGITS)                     # «607 £78.64» → «607878.64»
    if t.count(".") >= 2 and not re.fullmatch(r"\d{1,3}(?:\.\d{3})+\.\d{2,3}", t):
        return None                                       # «1.2.2.2.1» is a code, not a figure
    t = fix_number(t)
    if re.fullmatch(r"[-–—]+", t):
        return 0.0
    if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", t):
        try:
            return float(t.replace(",", ""))
        except ValueError:
            return None
    return None


def _tokens(ln) -> list:
    """The words of an OCR line as tokens: letters closer than half a letter's height belong together."""
    ln = sorted(ln, key=lambda w: w[0])
    out, cur = [], []
    for w in ln:
        hgt = max(4.0, w[3] - w[1])
        if cur and w[0] - cur[-1][2] > 0.45 * hgt:
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return [join_words(c) for c in out]


def _near(a, b, tol=0.004):
    return abs(a - b) <= max(0.02, min(tol, 2e-5) * max(abs(a), abs(b)), 0.006 if tol >= 0.006 else 0.0)


def _fix_egp(v, fmode=0.0):
    """[จำนวน, ราคาต่อหน่วย, ราคาทุน, FN, ราคาต่อหน่วย×FN, ราคากลาง] made to agree: each figure is checked against
    the others (ราคาทุน = จำนวน × ราคา = ราคากลาง ÷ F, ราคา × F = ราคาต่อหน่วย×F) and the one that fits no other
    is worked out from those that agree."""
    q, p, c, f, pf, m = v
    f = fmode or f
    if not f or not (q or c or m):
        return [q, p, c, f, pf, m]
    if pf and not p:
        p = round(pf / f, 2)
    if p and pf and not _near(p * f, pf, 0.006):
        if q and _near(q * pf, m, 0.004):
            p = round(pf / f, 2)                         # ราคาต่อหน่วย misread
        elif _near(q * p * f, m, 0.004) or _near(p * f * (c / p if p else 0), m):
            pf = round(p * f, 2)
    cands = [x for x in (c, m / f if m else 0, q * p if q and p else 0) if x]
    best = None
    for x in cands:
        if sum(1 for y in cands if _near(x, y, 0.003)) >= 2:
            best = x
            break
    if best is None and p and pf and _near(p * f, pf, 0.006) and m:
        best = m / f                                     # ราคาต่อหน่วยชุดนี้ถูก และราคากลางเป็นตัวตั้ง
    if best is not None:
        c = round(best, 2) if not _near(c, best, 0.003) else c
        if not _near(c * f, m, 0.003):
            m = round(c * f, 2)
        if p and not _near(q * p, c, 0.003):
            q2 = round(c / p, 3)
            if q2 > 0:
                q = q2
    return [q, p, c, f, pf, m]


def rows_by_order(words) -> list:
    """Rows of a photographed table (lines slanted, columns not straight): each OCR line's figures are its last
    tokens, in the order of the columns; the sums say which layout it is (e-GP/ราคากลาง: จำนวน × ราคา = ราคาทุน,
    ราคาทุน × F = ราคากลาง · ปร.4: วัสดุ + แรงงาน = รวม) and put right a figure that does not fit."""
    _MODE["ocr"] = True
    groups = {}
    for w in words:
        groups.setdefault(w[5] if len(w) > 5 else round((w[1] + w[3]) / 6), []).append(w)
    lines = sorted(groups.values(), key=lambda ln: min(w[1] for w in ln))
    parsed = []
    for ln in lines:
        toks = [t for t in _tokens(ln) if t and not _junk(t)]
        nums = []
        while toks:
            x = _val(toks[-1])
            if x is not None:
                nums.insert(0, x)
                toks.pop()
            elif nums and len(toks[-1]) <= 3 and not re.search(r"\d", toks[-1]) and len(toks) > 1 \
                    and _val(toks[-2]) is not None:
                toks.pop()                                   # a speck between two figures
            else:
                break
        if len(nums) == 1 and toks and CODE_ONLY.match(fix_number(toks[-1]) or "") is None and len(toks) <= 1:
            toks.append(str(nums.pop()))
        parsed.append((toks, nums))
    for k, (t, v) in enumerate(parsed):                  # a code read as a figure in front: keep the last six
        if len(v) > 6:
            parsed[k] = (t + [str(x) for x in v[:-6]], v[-6:])
    if sum(1 for _t, v in parsed if len(v) >= 5) < 1:
        return []
    egp = pr4 = 0
    for _t, v in parsed:
        if len(v) == 6:
            q, a, b, c, d, e = v
            egp += _near(q * a, b) + _near(b * c, e)
            pr4 += _near(q * a, b) + _near(q * c, d) + _near(b + d, e)
    head = EGP_HEAD if egp >= pr4 else PR4_HEAD
    fmode = 0.0
    if head is EGP_HEAD:                                  # Factor F is one figure for the whole table
        fs = [v[3] for _t, v in parsed if len(v) == 6 and 1.0 < v[3] < 3.0]
        fs = [round(x, 4) for x in fs]
        fmode = max(set(fs), key=fs.count) if fs else 0.0
        for _t, v in parsed:
            if len(v) == 6 and fmode and not 1.0 < v[3] < 3.0 or (len(v) == 6 and fmode and abs(v[3] - fmode) > 0.05):
                v[3] = fmode
    rows, started = [], False
    for toks, v in parsed:
        text = " ".join(toks)
        if not started:
            if _is_header(text) or len(v) >= 5:
                started = True
                rows.append(list(head))
                if _is_header(text):
                    continue
            else:
                rows.append([text])
                continue
        if _is_header(text) or re.match(r"^\s*(หน้า|page)\s*\d", text, re.I):
            continue
        no = ""
        if len(toks) >= 2 and re.fullmatch(r"\d{1,3}", toks[0]) and (CODE_ONLY.match(toks[1]) or
                                                                      re.search(f"[{THAI}]", toks[1])):
            no = toks.pop(0)
        unit = ""
        if v and toks and _is_unit(re.sub(r"\s", "", toks[-1])):
            unit = toks.pop()
        name = " ".join(toks)
        if v:
            v = ([0.0] * (6 - len(v)) + v)[-6:]
            if head is EGP_HEAD:
                v = _fix_egp(v, fmode)
            cells = ["" if x == 0 else (f"{x:,.3f}" if k == 0 else (f"{x:.4f}" if (head is EGP_HEAD and k == 3)
                                                                       else f"{x:,.2f}")) for k, x in enumerate(v)]
            rows.append([no, name, unit] + cells)
        elif name:
            rows.append([no, name, ""] + [""] * 6)
    return rows


# -- a photo taken at an angle: the table pulled square ---------------------------------------------------

def _segments(mask, vertical: bool, min_len: float):
    import cv2
    import numpy as np
    segs = cv2.HoughLinesP(mask, 1, np.pi / 720, threshold=80, minLineLength=int(min_len), maxLineGap=25)
    out = []
    for x1, y1, x2, y2 in (segs.reshape(-1, 4) if segs is not None else []):
        dx, dy = x2 - x1, y2 - y1
        if vertical and abs(dx) < 0.35 * abs(dy) or not vertical and abs(dy) < 0.35 * abs(dx):
            out.append((float(x1), float(y1), float(x2), float(y2)))
    return out


def _meet(a, b):
    """Where two lines (each through two points) cross."""
    import numpy as np
    x1, y1, x2, y2 = a
    x3, y3, x4, y4 = b
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-6:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return np.array([x1 + t * (x2 - x1), y1 + t * (y2 - y1)], dtype="float32")


def rectify(img):
    """The page of a photo taken at an angle, pulled square: the outermost long ruling lines of the table (left,
    right, top, bottom — found even when they slant) give its four corners, which are mapped onto a rectangle so
    the columns stand straight. No OpenCV, or not enough lines → unchanged."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return img
    from PIL import Image
    a = np.array(img)
    h, w = a.shape
    ink = cv2.adaptiveThreshold(a, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 51, 10)
    ver = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(15, h // 60))))
    hor = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(15, w // 60), 1)))
    vs = _segments(ver, True, 0.18 * h)
    hs = _segments(hor, False, 0.25 * w)
    if len(vs) < 2 or len(hs) < 1:
        return img
    xmid = lambda s_: (s_[0] + s_[2]) / 2                                  # noqa: E731
    ymid = lambda s_: (s_[1] + s_[3]) / 2                                  # noqa: E731
    left, right = min(vs, key=xmid), max(vs, key=xmid)
    top = min(hs, key=ymid)
    bottom = max(hs, key=ymid) if len(hs) > 1 and ymid(max(hs, key=ymid)) - ymid(top) > 0.25 * h else None
    if xmid(right) - xmid(left) < 0.3 * w:
        return img
    if bottom is None:                                  # no bottom border: the lower ends of the side lines
        yb = max(left[1], left[3], right[1], right[3])
        bottom = (0.0, yb, float(w), yb)
    pts = [_meet(top, left), _meet(top, right), _meet(bottom, right), _meet(bottom, left)]
    if any(p_ is None for p_ in pts):
        return img
    tl, tr, br, bl = pts
    wd = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    ht = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    if wd < 0.3 * w or ht < 0.15 * h or wd > 3 * w or ht > 3 * h:
        return img
    m = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], dtype="float32"),
                                    np.array([[0, 0], [wd - 1, 0], [wd - 1, ht - 1], [0, ht - 1]], dtype="float32"))
    corners = np.array([[[0, 0]], [[w, 0]], [[w, h]], [[0, h]]], dtype="float32")
    out = cv2.perspectiveTransform(corners, m).reshape(-1, 2)
    x0, y0 = max(out[:, 0].min(), -0.3 * wd), max(out[:, 1].min(), -0.6 * ht)     # keep the title above the table
    x1, y1 = min(out[:, 0].max(), 1.3 * wd), min(out[:, 1].max(), 1.4 * ht)
    shift = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], dtype="float64")
    warped = cv2.warpPerspective(a, shift @ m, (int(x1 - x0), int(y1 - y0)), flags=cv2.INTER_CUBIC, borderValue=255)
    LAST["rectified"] = True
    return Image.fromarray(warped)


def consistent_lines(rows) -> int:
    """How many rows carry figures that check out (a × b = c among them): to choose between two readings."""
    n = 0
    for r in rows:
        xs = [v for v in (_val(c) for c in r[1:] if c) if v]
        hit = False
        for i in range(len(xs)):
            for j in range(i + 1, len(xs)):
                for k in range(j + 1, len(xs)):
                    if _near(xs[i] * xs[j], xs[k], 0.003):
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        n += hit
    return n
