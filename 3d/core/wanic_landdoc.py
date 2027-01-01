# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""เอกสารที่ดิน → หมุดหลักเขต (owner, 23 Dec «เพิ่มช่องให้แนบเอกสารที่ดิน และเมื่อนำเข้ามาแล้ว ให้สร้างหมุด
โดยอ้างอิงจากเอกสาร และแสดง ไร่ - งาน - ตารางวา»; «ตัวอย่างหมุด ให้เล็กกว่านี้ พอประมาณ»).

The document is read for what it says, never guessed:

- a PDF with its text (a deed's survey sheet, a LandsMaps print), a scanned PDF or a photo (JPG/PNG) read by
  the bundled OCR (:mod:`core.wanic_ocr` — digits always, Thai words when the Thai model is there);
- a KML/KMZ/GeoJSON/DXF/CSV of the parcel (:mod:`core.wanic_landcheck`).

From its text: the pegs (mark name and E, N — the coordinate numbers have at least five digits before the
point or a decimal part; the name is what stands before them on the line, a deed's mark number included),
the area the document states (``x ไร่ y งาน z ตารางวา`` or ``x-y-z``), the deed's numbers (โฉนดเลขที่,
เลขที่ดิน, หน้าสำรวจ, ระวาง), the datum and the zone when written. Everything is shown in a table the user
corrects before the pegs are made — OCR misreads digits.

The pegs in the model: the owner's symbol (a ringed circle in four quarters, two opposite ones black) flat
on the ground, the boundary between them, each side's length, and the area by the shoelace formula in
ไร่ – งาน – ตารางวา beside the document's own figure; the land itself is a surface through the pegs
(owner, 23 Dec «หมุด จำนวนเนื้อที่ ให้สร้างเป็นพื้นผิวตามหมุด»). A deed whose back has only the sketch (peg
numbers, no coordinates): the pegs are clicked on its picture and the shape is scaled to the deed's area
(:func:`from_trace`).
"""
from __future__ import annotations

import math
import os
import re

from core import wanic_site as SI

LAYER = "หมุดหลักเขต"
PEG_R = 0.30                 # the symbol's radius in the model (m) — «เล็กกว่านี้ พอประมาณ»
PEG_RING = 0.03
LINE_W = 0.05
INK = (0.08, 0.08, 0.08)
PAPER = (0.98, 0.98, 0.96)
EDGE = (0.70, 0.10, 0.10)
LAND = (0.62, 0.74, 0.45)          # the land surface: a light grass green
DOC_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".kml", ".kmz", ".geojson", ".json",
           ".dxf", ".csv", ".txt")
_TH_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_NUM = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


# ---- reading ------------------------------------------------------------------------------------------

def _pdf_text(path: str) -> str:
    import pymupdf
    with pymupdf.open(path) as doc:
        return "\n".join(pg.get_text() for pg in doc)


def _lines_of(tokens) -> list:
    """OCR tokens (x0, y0, x1, y1, text, conf) into lines, left to right, by their height on the page."""
    toks = sorted(tokens, key=lambda t: ((t[1] + t[3]) / 2, t[0]))
    lines, cur, cy = [], [], None
    for t in toks:
        y = (t[1] + t[3]) / 2
        h = max(t[3] - t[1], 1.0)
        if cy is not None and abs(y - cy) > 0.6 * h:
            lines.append(cur)
            cur = []
        cur.append(t)
        cy = y if cy is None or not cur[:-1] else (cy + y) / 2
    if cur:
        lines.append(cur)
    return [" ".join(t[4] for t in sorted(ln, key=lambda t: t[0])) for ln in lines]


def _ocr_text(path: str) -> tuple:
    """(text, how) from the picture of every page: Thai and Latin when Tesseract's Thai model is there,
    else the digits and Latin letters (RapidOCR)."""
    from core import wanic_ocr as OCR
    import pymupdf
    with pymupdf.open(path) as doc:
        n = len(doc)
    out = []
    how = ""
    for i in range(min(n, 6)):
        if OCR.thai_available():
            out += _lines_of(OCR.thai_lines(path, i))
            how = "OCR ภาษาไทย+ตัวเลข"
        elif OCR.available():
            out += _lines_of(OCR.page_tokens(path, i))
            how = "OCR ตัวเลข (ไม่มีชุดอ่านภาษาไทย)"
    return "\n".join(out), how


def read(path: str, zone: int = 47, datum: str = "WGS84") -> dict:
    """{"path", "text", "how", "pegs": [(name, E, N)], "rnw": (ไร่, งาน, ตร.ว.) | None, "area_doc": ตร.ม. | None,
    "fields": {...}, "datum", "zone"} — what the document says (empty lists when nothing is found)."""
    ext = os.path.splitext(path)[1].lower()
    text, how = "", ""
    pegs: list = []
    if ext in (".kml", ".kmz", ".geojson", ".json", ".dxf") or (ext == ".csv" and _is_parcel_csv(path)):
        from core import wanic_landcheck as LC
        parcels = LC.read_file(path, zone, datum)
        if parcels:
            p0 = parcels[0]
            ring = getattr(p0, "ring", None) or (p0.get("ring") if isinstance(p0, dict) else None) or []
            pegs = [(f"หมุด {i + 1}", float(e), float(n)) for i, (e, n) in enumerate(ring)]
            how = f"ไฟล์แปลงที่ดิน ({ext[1:].upper()}) · {len(parcels)} แปลง ใช้แปลงแรก"
            text = str(getattr(p0, "number", "") or "")
    elif ext in (".csv", ".txt"):
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            text = fh.read()
        how = "ไฟล์ข้อความ"
    elif ext == ".pdf":
        text = _pdf_text(path)
        how = "ข้อความในไฟล์ PDF"
        if len(_NUM.findall(text)) < 4:                 # a scan: no text layer
            text, how = _ocr_text(path)
    else:                                                # a photo of the deed
        text, how = _ocr_text(path)
    out = parse_text(text)
    if ext not in (".kml", ".kmz", ".geojson", ".json", ".dxf", ".csv", ".txt") and not out.get("pegs"):
        try:                                             # a deed's sketch: its peg numbers and where they stand
            lab = sketch_labels(path)
        except Exception:                                # noqa: BLE001 — a help to the reading above
            lab = []
        if lab:
            f_ = out.setdefault("fields", {})
            f_["sketch_labels"] = [list(x) for x in lab]
            if len(lab) >= 3:
                f_["peg_names"] = [t for t, _x, _y in lab]
    if not pegs and not out["pegs"] and ext in (".csv", ".txt"):
        out["pegs"] = loose_pegs(text)              # a local grid: small numbers, «name, E, N» per line
    if pegs:
        out["pegs"] = pegs
    out.update(path=path, text=text, how=how or "อ่านไม่ได้ (ไม่มีชุด OCR)")
    out.setdefault("zone", zone)
    out.setdefault("datum", datum)
    return out


def _is_parcel_csv(path: str) -> bool:
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            head = fh.readline().lower()
    except OSError:
        return False
    return "parcel" in head or "แปลง" in head


def _coord(tok: str):
    """A coordinate number: ≥ 5 digits before the point, or a decimal part (12.345) — else None."""
    t = tok.replace(",", "")
    try:
        v = float(t)
    except ValueError:
        return None
    ip = t.lstrip("+-").split(".")[0]
    return v if (len(ip) >= 5 or "." in t) else None


def parse_pegs(text: str) -> list:
    """[(name, E, N)] from the lines of a document: two coordinate numbers on a line; the name is what
    stands before the first (a deed's mark number «7455» or «หมุด ส.ข. 12»). A 7-digit number is the N of
    Thailand's UTM (≥ 1,000,000); with two smaller ones the order is E, N unless the table's head says N, E."""
    t = str(text or "").translate(_TH_DIGITS)
    n_first = bool(re.search(r"\bN\b[^\n]{0,30}\bE\b", t)) and not re.search(r"\bE\b[^\n]{0,30}\bN\b", t)
    out = []
    for line in t.splitlines():
        toks = [m for m in _NUM.finditer(line)]
        coords = [(m, _coord(m.group())) for m in toks]
        coords = [(m, v) for m, v in coords if v is not None]
        if len(coords) < 2:
            continue
        (ma, a), (_mb, b) = coords[0], coords[1]
        if abs(a) >= 1e6 > abs(b):
            n_, e_ = a, b
        elif abs(b) >= 1e6 > abs(a):
            e_, n_ = a, b
        else:
            (n_, e_) = (a, b) if n_first else (b, a)
        name = line[:ma.start()].strip(" :|-\t.")
        name = re.sub(r"\s+", " ", name)
        out.append((name or f"หมุด {len(out) + 1}", float(e_), float(n_)))
    return out


def loose_pegs(text: str) -> list:
    """«name E N» lines of a typed table (any numbers — a local grid): the line ends in two numbers and
    the name is the rest."""
    out = []
    for line in str(text or "").translate(_TH_DIGITS).splitlines():
        parts = [p for p in re.split(r"[,\t; ]+", line.strip()) if p]
        if len(parts) >= 2 and all(_isnum(p) for p in parts[-2:]):
            name = " ".join(parts[:-2]) or f"หมุด {len(out) + 1}"
            out.append((name, float(parts[-2]), float(parts[-1])))
    return out


def _isnum(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


def parse_area(text: str):
    """(ไร่, งาน, ตร.ว.) the document states, or None: «1 ไร่ 2 งาน 35 ตารางวา», «1-2-35 ไร่»,
    «เนื้อที่ 1-2-35.5»."""
    t = str(text or "").translate(_TH_DIGITS)
    m = re.search(r"(\d+)\s*ไร่\s*(\d+)\s*งาน\s*(\d+(?:\.\d+)?)\s*(?:ตาราง\s*วา|ตร\.?\s*ว\.?|วา)", t)
    if not m:
        m = re.search(r"(?:เนื้อที่|เนื้อที่ดิน|จำนวนเนื้อที่)?\s*(\d+)\s*-\s*(\d)\s*-\s*(\d{1,2}(?:\.\d+)?)\s*"
                      r"(?=ไร่|$|\s)", t)
    if not m:
        return None
    r_, g_, w_ = int(m.group(1)), int(m.group(2)), float(m.group(3))
    if g_ > 3 or w_ >= 100:
        return None
    return r_, g_, w_


_TH_NUM = {"ศูนย์": 0, "หนึ่ง": 1, "เอ็ด": 1, "สอง": 2, "ยี่": 2, "สาม": 3, "สี่": 4, "ห้า": 5, "ท้า": 5, "หก": 6,
           "เจ็ด": 7, "แปด": 8, "เก้า": 9}


def thai_words_number(w: str):
    """«ห้าสิบ» 50, «สองร้อยเอ็ด» 201, «เก้าสิบเก้าจุดห้า» 99.5 — the deed writes its area in words too; None when
    the words are not a number."""
    w = re.sub(r"\s+", "", str(w or ""))
    if not w:
        return None
    frac = None
    if "จุด" in w:
        w, f = w.split("จุด", 1)
        digs = []
        for k in re.findall("|".join(sorted(_TH_NUM, key=len, reverse=True)), f):
            digs.append(str(_TH_NUM[k]))
        frac = float("0." + "".join(digs)) if digs else None
    total, cur, used = 0, 0, False
    i = 0
    keys = sorted(list(_TH_NUM) + ["สิบ", "ร้อย", "พัน"], key=len, reverse=True)
    while i < len(w):
        k = next((k for k in keys if w.startswith(k, i)), None)
        if k is None:
            return None
        used = True
        if k == "สิบ":
            total += (cur or 1) * 10
            cur = 0
        elif k == "ร้อย":
            total += (cur or 1) * 100
            cur = 0
        elif k == "พัน":
            total += (cur or 1) * 1000
            cur = 0
        else:
            cur = _TH_NUM[k]
        i += len(k)
    if not used:
        return None
    v = total + cur
    return v + frac if frac else v


def area_words(text: str):
    """(ไร่, งาน, ตร.ว.) from the deed's area in words «(หนึ่งไร่สามงานห้าสิบตารางวา)» — OCR keeps the words better
    than the small digits."""
    t = re.sub(r"[ \t]+", "", str(text or ""))            # a line break ends the words
    m = re.search(r"([ก-๙]{2,20}?)ไร่([ก-๙]{2,20}?)งาน([ก-๙]{2,30}?)(?:ตาราง|ตร|[^ก-๙]|$)", t)
    if not m:
        return None
    vals = [thai_words_number(x) for x in m.groups()]
    if any(v is None for v in vals) or vals[1] > 3 or vals[2] >= 100:
        return None
    return int(vals[0]), int(vals[1]), float(vals[2])


def deed_more(text: str) -> dict:
    """What else the deed says, read loosely from OCR (owner 1 Jan «ต้องอ่านให้หมดทุกข้อมูลและนำมาใช้»): the sheet
    with its sub-sheet «4625 II 2498-2» (OCR writes II as 11), the sheet's scale, the province, district and sub-district
    of the land, the roads on the sketch, the peg numbers, the volume and page. Each value is for the user to check."""
    t = str(text or "").translate(_TH_DIGITS)
    out = {}
    m = re.search(r"(\d{4})\s*(IV|I{1,3}|1V|l{1,3}|1{1,3})\s*(\d{4})(?:\s*-\s*(\d{1,2}))?", t)
    if m:
        rom = {"1": "I", "11": "II", "111": "III", "1V": "IV", "l": "I", "ll": "II", "lll": "III"}.get(m.group(2),
                                                                                                    m.group(2))
        out["rawang"] = f"{m.group(1)} {rom} {m.group(3)}" + (f"-{m.group(4)}" if m.group(4) else "")
    m = (re.search(r"ระวาง\D{0,4}?1?\s*[:：]?\s*(500|1,?000|2,?000|4,?000)\b", t)
         or re.search(r"มาตราส่วน\D{0,12}?1\s*[:：]\s*(500|1,?000|2,?000|4,?000)\b", t))
    if m:
        out["rawang_scale"] = m.group(1).replace(",", "")
    try:
        from core import wanic_province as PV
        from core import wanic_seismic_map as SM
        import difflib
        words = re.findall(r"[ก-๙]{2,}", t)
        hits = [(t.find(p), p) for p in PV.PROVINCES if p in t]
        if hits:
            out["province"] = min(hits)[1]
            for d_ in SM.districts(out["province"]):
                if d_ in t or difflib.get_close_matches(d_, words, n=1, cutoff=0.74):
                    out.setdefault("amphoe", d_)
                    break
    except Exception:                                      # noqa: BLE001 — the lists are a help
        pass
    roads = []
    for m in re.finditer(r"(ถนน(?:สาย)?[ก-๙A-Za-z0-9.]{2,}(?:\s*[-–=]\s*[ก-๙A-Za-z0-9.]{2,})?|ทางสาธารณ[ก-๙]*|ทางหลวง[ก-๙\s]*\d+|ซอย[ก-๙0-9]{2,})", t):
        r_ = re.sub(r"\s*[=]\s*", " – ", m.group(1)).strip()
        if r_ not in roads and len(r_) > 4:
            roads.append(r_)
    if roads:
        out["roads"] = roads
    raw_ = re.sub(r"\D", "", str(out.get("rawang", "")).translate(_TH_DIGITS))
    skip = set(re.findall(r"\d{4}", out.get("rawang", ""))) | {out.get("rawang_scale", "")} | \
        {raw_[i:i + 4] for i in range(max(0, len(raw_) - 3))}
    # the pegs' numbers are printed on the sketch (owner 1 Jan: the deed's number, its survey page and the sheet in
    # the header were taken for pegs): read them between the sketch's heading («รูปแผนที่» / «มาตราส่วน») and the
    # issue line («ออก ณ วันที่»); a number of Thai and Arabic digits mixed is the OCR's misreading, not a peg
    lines_ = str(text or "").splitlines()          # the digits as printed (a mix of ๕ and 5 is a misreading)
    a_ = max((i for i, ln in enumerate(lines_) if re.search(r"รูปแผน|มาตรา\s*ส่วน|มาคราส|มาตราสวน", ln)), default=-1)
    b_ = next((i for i, ln in enumerate(lines_) if i > a_ and re.search(r"ออก\s*ณ|ออกให้|เจ้าพนักงาน", ln)), len(lines_))
    region = "\n".join(lines_[a_ + 1:b_]) if a_ >= 0 else t
    pegs = []
    for m in re.finditer(r"(?<![\d๐-๙.])(\d[ก-ฮ]\s*)?([\d๐-๙]{4})(?![\d๐-๙.])", region):
        raw = m.group(2)
        if re.search(r"[๐-๙]", raw) and re.search(r"[0-9]", raw):
            continue
        v = raw.translate(_TH_DIGITS)
        if v in skip or v.startswith("25") or v in pegs:
            continue
        pegs.append(((m.group(1) or "").replace(" ", "") + v))
    if pegs:
        out["peg_names"] = pegs[:24]
    m = re.search(r"เล่ม\s*(\d{1,4})\s*หน้า\s*(\d{1,4})", t)
    if m:
        out["book"], out["page"] = m.group(1), m.group(2)
    rnw = area_words(text)
    if rnw:
        out["rnw_words"] = rnw
    return out


def parse_text(text: str) -> dict:
    t = str(text or "").translate(_TH_DIGITS)
    rnw = parse_area(t)
    fields = {}
    for key, pat in (("deed", r"(?:โฉนด(?:ที่ดิน)?\s*เลขที่|เลขโฉนด(?:ที่ดิน)?)\s*[:：]?\s*(\d[\d,]*)"),
                     ("parcel", r"เลขที่ดิน\s*[:：]?\s*(\d+)"), ("survey", r"หน้าสำรวจ\s*[:：]?\s*(\d+)"),
                     ("rawang", r"ระวาง\s*[:：]?\s*(\d{4}\s*(?:IV|I{1,3}|[1-4])\s*\d{4}(?:\s*-\s*\d{1,2})?"
                                r"|[0-9A-Za-zIV ]{4,20}?(?=\s{2}|\n|เลข|$))"),
                     # «มาตราส่วนในระวาง ๑:๑๐๐๐» (owner 1 Jan, a Phuket deed): the sheet's scale, for its sub-sheet number
                     ("rawang_scale", r"มาตราส่วนในระวาง\s*[:：]?\s*1\s*[:：]\s*([\d,]+)"),
                     ("tambon", r"ตำบล\s*([^\s\d]+)"), ("amphoe", r"อำเภอ\s*([^\s\d]+)"),
                     ("province", r"จังหวัด\s*([^\s\d]+)")):
        m = re.search(pat, t)
        if m:
            fields[key] = m.group(1).strip()
    more = deed_more(text)
    for k_ in ("rawang", "rawang_scale", "province", "amphoe"):
        if more.get(k_) and (k_ not in fields or (k_ == "rawang" and "-" in more[k_] and "-" not in fields[k_])):
            fields[k_] = more[k_]
    for k_ in ("roads", "peg_names", "book", "page"):
        if more.get(k_):
            fields[k_] = more[k_]
    if not rnw and more.get("rnw_words"):
        rnw = more["rnw_words"]
    out = {"pegs": parse_pegs(t), "rnw": rnw, "area_doc": SI.area_of_rnw(*rnw) if rnw else None,
           "fields": fields}
    if re.search(r"WGS\s*-?\s*84", t, re.I):
        out["datum"] = "WGS84"
    elif re.search(r"Indian\s*1975|อินเดียน\s*(?:2518|1975)|INDIAN", t, re.I):
        out["datum"] = "Indian 1975"
    m = re.search(r"(?:โซน|zone)\s*(47|48)", t, re.I) or re.search(r"\b(47|48)\s*[PQN]\b", t)
    if m:
        out["zone"] = int(m.group(1))
    return out


# ---- the parcel ---------------------------------------------------------------------------------------

def summary(pegs, rnw=None) -> dict:
    """The parcel by its pegs: area (ตร.ม., ไร่-งาน-ตร.ว.), the sides [(from, to, length)], the perimeter,
    and the difference from the document's area (ตร.ว.) when it states one."""
    pts = [(e, n) for _m, e, n in pegs]
    if len(pts) < 3:
        return {"area": 0.0, "rnw": (0, 0, 0.0), "sides": [], "perimeter": 0.0}
    a = abs(SI.area(pts))
    sides = [(pegs[i][0], pegs[(i + 1) % len(pegs)][0], math.dist(pts[i], pts[(i + 1) % len(pts)]))
             for i in range(len(pts))]
    out = {"area": a, "rnw": SI.rai_ngan_wa(a), "sides": sides, "perimeter": sum(s[2] for s in sides)}
    if rnw:
        doc = SI.area_of_rnw(*rnw)
        out["doc_area"] = doc
        out["diff_wa"] = (a - doc) / SI.WA
        out["diff_pct"] = (a - doc) / doc * 100.0 if doc else 0.0
    return out


def rnw_text(rnw) -> str:
    r, g, w = rnw
    return f"{r} ไร่ {g} งาน {w:.1f} ตารางวา"


def report(doc: dict, pegs) -> str:
    s = summary(pegs, doc.get("rnw"))
    f = doc.get("fields") or {}
    lines = [f"อ่านจาก: {doc.get('how', '')}"]
    names = {"deed": "โฉนดเลขที่", "parcel": "เลขที่ดิน", "survey": "หน้าสำรวจ", "rawang": "ระวาง",
             "tambon": "ตำบล", "amphoe": "อำเภอ", "province": "จังหวัด"}
    if f:
        lines.append(" · ".join(f"{names[k]} {v}" for k, v in f.items() if k in names))
    lines.append(f"พื้นหลักฐาน {doc.get('datum', '-')} · โซน {doc.get('zone', '-')}")
    lines.append(f"หมุดหลักเขต {len(pegs)} หมุด")
    if s["sides"]:
        lines.append(f"เนื้อที่จากพิกัดหมุด {s['area']:,.2f} ตร.ม. = {rnw_text(s['rnw'])}")
        lines.append(f"ความยาวรอบแปลง {s['perimeter']:,.2f} ม.")
        for a_, b_, L in s["sides"]:
            lines.append(f"  ด้าน {a_} → {b_}: ยาว {L:,.2f} ม.")
    if doc.get("rnw"):
        lines.append(f"เนื้อที่ตามเอกสาร {rnw_text(doc['rnw'])} ({SI.area_of_rnw(*doc['rnw']):,.2f} ตร.ม.)")
        if "diff_wa" in s:
            lines.append(f"ต่างจากเอกสาร {s['diff_wa']:+,.1f} ตารางวา ({s['diff_pct']:+.2f} %)")
    else:
        lines.append("เอกสารไม่ได้ระบุเนื้อที่ (หรืออ่านไม่ออก) — กรอกเองได้")
    lines.append("1 ไร่ = 4 งาน = 400 ตารางวา = 1,600 ตร.ม. · ตรวจตัวเลขที่อ่านด้วย OCR กับเอกสารจริงทุกครั้ง")
    return "\n".join(lines)


def from_trace(px_pts, names=None, rnw=None, side12: float = 0.0, north_deg: float = 0.0,
               scale: float = 0.0, dpi: float = 0.0) -> list:
    """Pegs clicked on the deed's sketch (the back of a โฉนด has the pegs' numbers and the parcel's shape but no
    coordinates) → [(name, E, N)] in metres from the first peg. The size, in order of preference: the deed's
    area ``rnw`` (the shape scaled until its area is the deed's — exact whatever the photo's size), the
    length of side 1–2 ``side12``, or the sketch's scale (``scale`` = 4000 for 1:4000) with the picture's
    ``dpi``. ``north_deg``: the deed's north arrow, degrees clockwise from the picture's up."""
    pts = SI.from_image(list(px_pts), side12, north_deg)
    if len(pts) >= 3 and rnw and SI.area_of_rnw(*rnw) > 0:
        pts = SI.fit_area(pts, SI.area_of_rnw(*rnw))
    elif not side12 and scale > 0 and dpi > 0:
        k = 0.0254 / dpi * scale                            # metres on the ground per pixel
        pts = [(e * k, n * k) for e, n in pts]
    names = list(names or [])
    return [(names[i] if i < len(names) and names[i] else f"หมุด {i + 1}", round(e, 3), round(n, 3))
            for i, (e, n) in enumerate(pts)]


def sketch_labels(path: str, page: int = 0) -> list:
    """The peg numbers printed on the deed's sketch with where they stand (owner 1 Jan: reading the whole page
    took the deed's number and the sheet for pegs, and missed the small ones): the sketch found between the heading
    «รูปแผนที่ / มาตราส่วน» and the issue line «ออก ณ วันที่», read again enlarged four times for digits only —
    [(number, x, y)] in the pixels of :func:`image_of` (the picture the pegs are clicked on); [] without Tesseract."""
    import io
    import re as _re
    from PIL import Image, ImageOps
    try:
        from core import wanic_ocr as OCR
        pt = OCR._tesseract()
    except Exception:                                      # noqa: BLE001
        pt = None
    if pt is None:
        return []
    data, _w, _h = image_of(path, page)
    im = Image.open(io.BytesIO(data)).convert("L")
    W, H = im.size
    try:                                                   # the page's Thai lines (points) → this picture's pixels
        import pymupdf
        with pymupdf.open(path) as doc_:
            rect = doc_[min(page, len(doc_) - 1)].rect
        fx = W / float(rect.width or W)
        toks = OCR.thai_lines(path, page)
    except Exception:                                      # noqa: BLE001
        return []
    top = bot = None
    for x0, y0, x1, y1, t, _c in toks:
        if _re.search(r"รูปแผน|มาตรา|มาคราส|มาตราสวน", t) and y1 * fx < H * 0.6:
            top = max(top or 0.0, y1 * fx)
    for x0, y0, x1, y1, t, _c in toks:
        if top is not None and y0 * fx > top and _re.search(r"ออก\s*ณ|ออก$|ออกให้|เจ้าพนักงาน|วันที่", t):
            bot = y0 * fx if bot is None else min(bot, y0 * fx)
    if top is None:
        return []
    bot = bot if bot and bot > top + 40 else min(H, top + H * 0.45)
    box = (int(W * 0.13), int(top), int(W * 0.87), int(bot))      # inside the deed's printed side borders
    c = ImageOps.autocontrast(im.crop(box))
    f = 4 if c.width < 1500 else 2
    c = c.resize((c.width * f, c.height * f), Image.LANCZOS)
    try:
        dd = pt.image_to_data(c, lang="eng", config="--psm 11 -c tessedit_char_whitelist=0123456789",
                              output_type=pt.Output.DICT)
    except Exception:                                      # noqa: BLE001
        return []
    out = []
    for t, x, y, w, h in zip(dd["text"], dd["left"], dd["top"], dd["width"], dd["height"]):
        t = t.strip()
        if _re.fullmatch(r"\d{4}", t) and not t.startswith("25"):
            out.append((t, (x + w / 2) / f + box[0], (y + h / 2) / f + box[1]))
    return out


def names_by_labels(px_pts, labels, reach: float = 80.0) -> list:
    """Each clicked peg named after the nearest label on the sketch (each label used once, nearest pairs
    first); '' where none is within ``reach`` pixels."""
    pairs = sorted(((math.dist(p, (x, y)), i, j) for i, p in enumerate(px_pts)
                    for j, (_t, x, y) in enumerate(labels)), key=lambda q: q[0])
    name, used = [""] * len(px_pts), set()
    for dd, i, j in pairs:
        if dd > reach or name[i] or j in used:
            continue
        name[i] = labels[j][0]
        used.add(j)
    return name


def image_of(path: str, page: int = 0, zoom: float = 2.0):
    """(PNG bytes, width, height) of a photo, or of a PDF's page, for clicking the pegs on."""
    if os.path.splitext(path)[1].lower() == ".pdf":
        import pymupdf
        with pymupdf.open(path) as doc:
            pix = doc[min(page, len(doc) - 1)].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
            return pix.tobytes("png"), pix.width, pix.height
    with open(path, "rb") as fh:
        data = fh.read()
    return data, 0, 0


# ---- the pegs in the model ----------------------------------------------------------------------------

def local(pegs, origin=None, rot: float = 0.0) -> list:
    """The pegs in the model's frame: from ``origin`` (E, N; the first peg when None), the model's x axis
    ``rot`` degrees counter-clockwise from East (as the site plan's ``to_building``)."""
    if not pegs:
        return []
    o = origin or (pegs[0][1], pegs[0][2])
    s = {"origin": o, "rot": rot}
    return [(m, *SI.to_building(s, (e, n))) for m, e, n in pegs]


def _sector(cx, cy, r, a0, a1, n=8):
    return [(cx, cy)] + [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                          cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def symbol_faces(cx, cy, r=PEG_R):
    """The peg symbol as flat faces [(points, black?)]: four quarters (upper-right and lower-left black)
    and the ink ring — side by side, none on another."""
    ring_w = PEG_RING * r / PEG_R
    out = [(_sector(cx, cy, r - ring_w, 90.0 * q, 90.0 * (q + 1)), q in (0, 2)) for q in range(4)]
    n = 32
    ring = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    inner = [(cx + (r - ring_w) * math.cos(2 * math.pi * k / n),
              cy + (r - ring_w) * math.sin(2 * math.pi * k / n)) for k in range(n)]
    out.append(((ring, inner), True))
    return out


SCALES = (100, 200, 250, 500, 1000, 2000, 4000, 5000, 10000)


def scale_for(pegs_local, paper_mm: float = 380.0) -> int:
    """The working scale that fits the pegs' extent on an A3 sheet (about 380 mm of it)."""
    if not pegs_local:
        return 500
    xs, ys = [p[1] for p in pegs_local], [p[2] for p in pegs_local]
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    return next((k for k in SCALES if span * 1000.0 / k <= paper_mm), SCALES[-1])


def size_at(scale) -> float:
    """The symbol's radius (m) at a working scale: 3 mm across on paper (owner 30 Dec «และมาตราส่วนด้วย เพื่อให้
    ง่ายต่อการทำงานต่อในจอคอมพิวเตอร์»); the old 0.30 m at 1:200."""
    return max(0.05, 1.5e-3 * float(scale or 200))


NEW_INK = (0.90, 0.35, 0.05)                 # the pegs a subdivision adds: orange, apart from the deed's black


def groups(pegs_local, z: float = 0.0, scale=None, new_pegs=()):
    """[Group] — the pegs (one group, layer «หมุดหลักเขต») and the boundary line; ``pegs_local`` from
    :func:`local`; ``scale`` (1:``scale``) sizes the symbol and the line for the screen (None: 1:200)."""
    r0 = size_at(scale) if scale else PEG_R
    lw = LINE_W * r0 / PEG_R
    from PySide6.QtGui import QVector3D as V
    from core.group import Group
    from core.mesh import Mesh
    ink = {"color": INK, "mat": "หมุดหลักเขต"}
    ink_new = {"color": NEW_INK, "mat": "หมุดใหม่ (แบ่งแยก)"}
    new_pegs = set(new_pegs or ())
    paper = {"color": PAPER, "mat": "หมุดหลักเขต"}
    edge = {"color": EDGE, "mat": "แนวเขตที่ดิน"}
    zz = z + 0.02
    m = Mesh()
    for _n, x, y in pegs_local:
        for pts, black in symbol_faces(x, y, r0):
            if isinstance(pts, tuple):
                outer, inner = pts
                f = m.add_face([V(a, b, zz) for a, b in outer], [[V(a, b, zz) for a, b in inner][::-1]])
            else:
                f = m.add_face([V(a, b, zz) for a, b in pts])
            if f is not None:
                f.attrs.update((ink_new if _n in new_pegs else ink) if black else paper)
    out = []
    if len(pegs_local) >= 3:                            # the land itself: a surface through the pegs
        sm = Mesh()
        ring = [(x, y) for _n, x, y in pegs_local]
        if SI.area(ring) < 0:
            ring = ring[::-1]
        f = sm.add_face([V(x, y, z + 0.01) for x, y in ring])
        if f is not None:
            f.attrs.update({"color": LAND, "mat": "ผิวที่ดินตามหมุด"})
            a_ = abs(SI.area(ring))
            r_, g_, w_ = SI.rai_ngan_wa(a_)
            g = Group(sm, name=f"ผิวที่ดินตามหมุด {r_}-{g_}-{w_:.1f} ไร่ ({a_:,.2f} ตร.ม.)")
            g.ifc = {"class": "IfcSite", "name": "ที่ดินตามเอกสารสิทธิ์"}
            out.append(g)
    if m.faces:
        g = Group(m, name=f"หมุดหลักเขต {len(pegs_local)} หมุด")
        g.ifc = {"class": "IfcAnnotation", "name": "หมุดหลักเขต"}
        out.append(g)
    e = Mesh()
    n = len(pegs_local)
    for i in range(n if n >= 3 else n - 1):
        (_a, x0, y0), (_b, x1, y1) = pegs_local[i], pegs_local[(i + 1) % n]
        L = math.hypot(x1 - x0, y1 - y0)
        if L <= 2 * r0:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        ax, ay = x0 + ux * r0, y0 + uy * r0                           # from ring to ring
        bx, by = x1 - ux * r0, y1 - uy * r0
        nx, ny = -uy * lw / 2, ux * lw / 2
        f = e.add_face([V(ax - nx, ay - ny, zz), V(bx - nx, by - ny, zz), V(bx + nx, by + ny, zz),
                        V(ax + nx, ay + ny, zz)])
        if f is not None:
            f.attrs.update(edge)
    if e.faces:
        g = Group(e, name="แนวเขตที่ดินตามเอกสาร")
        g.ifc = {"class": "IfcAnnotation", "name": "แนวเขตที่ดิน"}
        out.append(g)
    return out


def _seg_d(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _inside_pt(pegs_local, x, y) -> bool:
    c = False
    n = len(pegs_local)
    for i in range(n):
        _a, x0, y0 = pegs_local[i]
        _b, x1, y1 = pegs_local[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / ((y1 - y0) or 1e-12) + x0:
            c = not c
    return c


def labels(pegs_local, pegs, rnw_doc=None, z: float = 0.0, names: bool = True, sides: bool = True) -> list:
    """[(x, y, z, text)] — each peg's name, each side's length («ยาว 38.22 ม.») and, in the middle, the
    area (ไร่-งาน-ตร.ว.) with the document's own figure."""
    n = len(pegs_local)
    if not n:
        return []
    cx = sum(p[1] for p in pegs_local) / n
    cy = sum(p[2] for p in pegs_local) / n
    out = []
    # outside the boundary and apart from each other (owner 30 Dec: the names of pegs 1/2 and 4/5/7/8 and the
    # short sides' lengths ran together): the peg's name out along its corner's bisector, a side's length out
    # square to it; a label too near one already placed steps further out
    xs_, ys_ = [p[1] for p in pegs_local], [p[2] for p in pegs_local]
    span = max(max(xs_) - min(xs_), max(ys_) - min(ys_), 1.0)
    gap = max(1.2, span * 0.03)
    area2 = sum(pegs_local[i][1] * pegs_local[(i + 1) % n][2] - pegs_local[(i + 1) % n][1] * pegs_local[i][2]
                for i in range(n))
    placed = []

    # the labels are screen text: at the fitted view a character is about span/125 wide, a line span/65 high —
    # a label stands off by half its own extent along the way out, so a long one does not lie across a steep side
    cw_, ch_ = span / 125.0, span / 65.0

    def _put(x, y, ux, uy, text, base):
        L_ = math.hypot(ux, uy) or 1.0
        ux, uy = ux / L_, uy / L_
        w_ = cw_ * len(text)
        need = max(gap, 0.55 * w_)
        d_ = base + 0.5 * (w_ * abs(ux) + ch_ * abs(uy))
        for _ in range(12):
            qx, qy = x + ux * d_, y + uy * d_
            if all(math.hypot(qx - a, qy - b) >= max(need, r_) for a, b, r_ in placed):
                break
            d_ += gap * 0.8
        placed.append((qx, qy, need))
        out.append((qx, qy, z + 0.3, text))

    for i, (nm, x, y) in enumerate(pegs_local):
        _p, xa, ya = pegs_local[i - 1]
        _q, xb, yb = pegs_local[(i + 1) % n]
        la, lb = math.hypot(x - xa, y - ya) or 1.0, math.hypot(x - xb, y - yb) or 1.0
        bx, by = (x - xa) / la + (x - xb) / lb, (y - ya) / la + (y - yb) / lb
        if math.hypot(bx, by) < 1e-9:
            bx, by = x - cx, y - cy
        # the bisector points into a reflex corner's inside: outward is where the boundary does not run
        if n >= 3 and _inside_pt(pegs_local, x + bx * 1e-3, y + by * 1e-3):
            bx, by = -bx, -by
        if names:
            _put(x, y, bx, by, str(nm), gap)
    if n >= 2 and sides:
        for i in range(n if n >= 3 else 1):
            (_a, x0, y0), (_b, x1, y1) = pegs_local[i], pegs_local[(i + 1) % n]
            L = math.hypot(x1 - x0, y1 - y0)
            nx_, ny_ = (y1 - y0, -(x1 - x0)) if area2 > 0 else (-(y1 - y0), x1 - x0)   # outward
            _put((x0 + x1) / 2, (y0 + y1) / 2, nx_, ny_, f"ยาว {L:,.2f} ม.", gap * 0.8)
    if n >= 3:
        s = summary(pegs, rnw_doc)
        t = f"เนื้อที่ {rnw_text(s['rnw'])} ({s['area']:,.2f} ตร.ม.)"
        if rnw_doc:
            t += f" · ตามเอกสาร {rnw_text(rnw_doc)}"
        # inside, as far from every side as it can be (a concave lot's centroid can sit by its boundary)
        best, bxy = -1.0, (cx, cy)
        x0_, x1_, y0_, y1_ = min(xs_), max(xs_), min(ys_), max(ys_)
        for i_ in range(1, 30):
            for j_ in range(1, 30):
                px_, py_ = x0_ + (x1_ - x0_) * i_ / 30, y0_ + (y1_ - y0_) * j_ / 30
                if not _inside_pt(pegs_local, px_, py_):
                    continue
                dmin = min(_seg_d(px_, py_, pegs_local[k_][1], pegs_local[k_][2], pegs_local[(k_ + 1) % n][1],
                                  pegs_local[(k_ + 1) % n][2]) for k_ in range(n))
                if dmin > best:
                    best, bxy = dmin, (px_, py_)
        out.append((bxy[0], bxy[1], z + 0.5, t))
    return out
