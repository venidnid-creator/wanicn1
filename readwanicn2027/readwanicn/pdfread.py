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
LAST = {"ocr_pages": 0, "scan_pages": 0}            # pages of the last PDF that were read by OCR (procure tells the user)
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


def page_image(page, dpi: int = OCR_DPI):
    """The page as a grey picture (PIL), grey shading lifted to white so OCR sees the letters."""
    import pymupdf
    from PIL import Image
    zoom = dpi / 72.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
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
        words.append((x, y, x + w, y + h, t))
    return words, img, zoom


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
