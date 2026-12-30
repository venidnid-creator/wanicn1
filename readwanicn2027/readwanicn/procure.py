# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""Price reduction after the bid (ว651), the work plan (ว124) and the
domestic-material plans (ว78) from a bill of quantities (ปร.4).

Everything here is plain Python: reading the bill from a spreadsheet,
a document or a PDF, the calculation and the saved project file.
The reports are in procure_report.py and the window in procure_view.py.

Sources (กรมบัญชีกลาง):
- ว651  ที่ กค (กวจ) 0405.3/ว651 ลว. 26 ก.ย. 2568 — แนวทางการปรับลดราคาในแบบแสดงรายการ ปริมาณงาน และราคา
- ว124  แนวทางเร่งรัดการปฏิบัติงานตามสัญญา — แผนการทำงาน (Money, %PLAN, %ACC PLAN), เกณฑ์ ½ / ¾ / ครบกำหนด
- ว78   แนวทางตามกฎกระทรวงพัสดุที่รัฐส่งเสริม (ฉบับที่ 2) 2563 — พัสดุในประเทศ ≥ 60 % (มูลค่า),
        เหล็กในประเทศ ≥ 90 % (ปริมาณ), ภาคผนวก 1–3
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")

DOMESTIC_MIN = 60.0          # ว78: พัสดุที่ผลิตในประเทศ ≥ ร้อยละ 60 ของมูลค่าพัสดุ
STEEL_MIN = 90.0             # ว78: เหล็กที่ผลิตในประเทศ ≥ ร้อยละ 90 ของปริมาณเหล็ก
EXEMPT_DAYS = 60             # ว78: สัญญาไม่เกิน 60 วัน ไม่ต้องทำแผน
EXEMPT_AMOUNT = 500_000.0    # ว78: วงเงินไม่เกิน 500,000 บาท ไม่ต้องทำแผน
VAT_FACTOR = 1.07           # ครุภัณฑ์จัดซื้อ: คิดเฉพาะภาษีมูลค่าเพิ่ม
SOUTH_UPLIFT = 1.05         # ว651 ตัวอย่างที่ 2: งานใน 3 จังหวัดชายแดนภาคใต้ ราคากลางบวกเพิ่มร้อยละ 5
# ว651 มีตัวอย่าง 4 งาน: key → (ชื่องานในแบบ, คำในหัวคอลัมน์ปริมาณ, บวกเพิ่ม)
WORK_TYPES = {
    "building": ("งานก่อสร้างอาคาร", "จำนวน", 1.0),
    "building_south": ("งานก่อสร้างอาคาร", "จำนวน", SOUTH_UPLIFT),
    "road": ("งานก่อสร้างทาง สะพาน และท่อเหลี่ยม", "ปริมาณ", 1.0),
    "irrigation": ("งานก่อสร้างชลประทาน", "ปริมาณ", 1.0),
}
WORK_TYPE_NAMES = {
    "building": "1. งานก่อสร้างอาคาร",
    "building_south": "2. งานก่อสร้างอาคาร ใน 3 จังหวัดชายแดนภาคใต้ (บวกเพิ่มร้อยละ 5)",
    "road": "3. งานก่อสร้างทาง สะพาน และท่อเหลี่ยม",
    "irrigation": "4. งานก่อสร้างชลประทาน",
}
SOUTH_NOTE = "(กรณีงานก่อสร้างใน 3 จังหวัดชายแดนภาคใต้ ได้แก่ จังหวัดยะลา จังหวัดปัตตานี และจังหวัดนราธิวาส)"
STEEL_DENSITY = 7850.0       # กก./ลบ.ม.
DEFAULT_BAR_LENGTH = 6.0     # ม. ต่อท่อน เมื่อไม่ได้ระบุความยาว
# ว124 ข้อ 2.2: ผลงานสะสมขั้นต่ำเมื่อพ้นเวลา ½, ¾ และครบกำหนด
CHECKPOINTS = ((0.5, 25.0, "เกิน 1 ใน 2 ของระยะเวลา"), (0.75, 65.0, "เกิน 3 ใน 4 ของระยะเวลา"),
               (1.0, 85.0, "ครบกำหนดส่งมอบ"))


# -- numbers and words ---------------------------------------------------------------------

def num(v):
    """A number from a cell: 1,234.50 / ๑๒๓ / '-' / '' → float or None."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v).translate(THAI_DIGITS).strip().replace(",", "").replace("฿", "").replace(" ", "")
    if s in ("", "-", "–", "—"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def text(v) -> str:
    """Cell text, with Thai digits written as Arabic digits (๓ → 3)."""
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:g}"
    s = str(v).translate(THAI_DIGITS).replace("\r", " ").replace("\n", " ")
    return CONTROL_RE.sub(" ", s).strip()        # Excel's line feeds (\x0b) and other control characters


CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def arabic(s) -> str:
    return str(s or "").translate(THAI_DIGITS)


THAI_MONTHS = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
               "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
THAI_MONTHS_SHORT = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")


def iso_date(s):
    """datetime.date from 'YYYY-MM-DD', or None (old files kept free text)."""
    import datetime as dt
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def thai_date(s) -> str:
    """'2026-11-14' → '14 พฤศจิกายน 2569' (Arabic digits, Buddhist year); other text unchanged."""
    d = iso_date(s)
    if d is None:
        return arabic(s)
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


def contract_date_text(p) -> str:
    """ลงวันที่ of the contract as printed: '8 มกราคม 2570', or with «ปิดวันที่» '........ มกราคม 2570'
    (the signing day may move — the day is written by hand); '................' when no date."""
    d = iso_date(p.contract_date)
    if d is None:
        return arabic(p.contract_date) or "................"
    if p.hide_day:
        return f"........ {THAI_MONTHS[d.month - 1]} {d.year + 543}"
    return thai_date(p.contract_date)


def month_labels(start, n: int) -> list:
    """Calendar month of each plan month from the start date: ['พ.ย. 69', 'ธ.ค. 69', …] or [] without a date."""
    d = iso_date(start)
    if d is None:
        return []
    out = []
    for k in range(n):
        m = d.month - 1 + k
        y, m = d.year + m // 12, m % 12
        out.append(f"{THAI_MONTHS_SHORT[m]} {(y + 543) % 100:02d}")
    return out


def r2(x: float) -> float:
    """Round to satang, half away from zero (as money is written)."""
    return math.floor(abs(x) * 100 + 0.5 + 1e-9) / 100 * (1 if x >= 0 else -1)


def money(x, blank_zero=False) -> str:
    if x is None or (blank_zero and abs(x) < 0.005):
        return ""
    return f"{x:,.2f}"


def baht_text(amount: float) -> str:
    """จำนวนเงินเป็นตัวอักษร: 4,790,000.00 → สี่ล้านเจ็ดแสนเก้าหมื่นบาทถ้วน"""
    digits = ["", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
    places = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]

    def say(n: int) -> str:
        if n == 0:
            return ""
        if n >= 1_000_000:
            return say(n // 1_000_000) + "ล้าน" + say(n % 1_000_000)
        out, s = "", str(n)
        for i, ch in enumerate(s):
            d, p = int(ch), len(s) - i - 1
            if d == 0:
                continue
            if p == 1 and d == 1:
                out += "สิบ"
            elif p == 1 and d == 2:
                out += "ยี่สิบ"
            elif p == 0 and d == 1 and len(s) > 1:
                out += "เอ็ด"
            else:
                out += digits[d] + places[p]
        return out

    amount = r2(amount)
    whole, satang = int(amount), int(round((amount - int(amount)) * 100))
    words = (say(whole) or "ศูนย์") + "บาท"
    return words + (say(satang) + "สตางค์" if satang else "ถ้วน")


# -- the bill --------------------------------------------------------------------------------

CODE_RE = re.compile(r"^\s*[-–]?\s*((?:\d+\.)*\d+)\.?\s+(?=\S)")


@dataclass
class Item:
    name: str
    unit: str = ""
    qty: float = 0.0
    mat_unit: float = 0.0
    mat_amt: float = 0.0
    lab_unit: float = 0.0
    lab_amt: float = 0.0
    cost: float = 0.0               # ค่างานต้นทุน (ค่าวัสดุและแรงงาน)
    price: float = 0.0              # ราคาต่อหน่วย (ค่างานต้นทุน) เมื่อไฟล์มีคอลัมน์เดียว — ใช้ตรวจตัวเลขที่อ่านจากภาพ
    no: str = ""                    # ลำดับที่ในไฟล์ต้นทาง
    code: str = ""                  # 1.1.2.1 จากชื่อรายการ
    level: int = 1
    header: bool = False            # หัวข้อ/กลุ่มงาน (ไม่มีปริมาณและราคา)
    special: bool = False           # ค่าใช้จ่ายพิเศษตามข้อกำหนด: ไม่ปรับลด
    equip: bool = False             # งานครุภัณฑ์จัดซื้อ: Factor = VAT 1.07
    factor: float = 0.0             # Factor F ของรายการตามไฟล์ BOQ (คอลัมน์ F / FN) — ใช้ตามนั้น ไม่เปลี่ยน
    mid: float = 0.0                # ราคากลางของรายการตามไฟล์ (คอลัมน์ «ราคากลาง») — 0 = คำนวณ ค่างานต้นทุน × F
    # ว78
    domestic: float = 100.0         # ร้อยละพัสดุในประเทศ
    steel: bool | None = None       # None = ให้โปรแกรมตัดสินจากชื่อ
    kg_per_unit: float | None = None
    # ว124: ร้อยละของรายการในแต่ละเดือน
    plan: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.name.strip()

    @property
    def is_steel(self) -> bool:
        return steel_guess(self) if self.steel is None else bool(self.steel)


def split_code(name: str):
    m = CODE_RE.match(name or "")
    if not m:
        return "", 1
    code = m.group(1)
    return code, code.count(".") + 1


@dataclass
class Project:
    title: str = ""                 # ชื่อโครงการ/งานก่อสร้าง
    agency: str = ""                # หน่วยงานเจ้าของโครงการ
    place: str = ""                 # สถานที่ก่อสร้าง
    contractor: str = ""            # ชื่อผู้รับจ้าง
    contract_no: str = ""
    contract_date: str = ""
    hide_day: bool = False          # «ปิดวันที่» — print «ลงวันที่ ........ มกราคม 2570» (day left blank to write at signing)
    budget: float = 0.0             # วงเงินงบประมาณ
    project_no: str = ""            # เลขที่โครงการ (e-GP)
    work_type: str = "building"     # key of WORK_TYPES (ว651 ตัวอย่าง 4 งาน)
    south: bool = False             # งานใน 3 จังหวัดชายแดนภาคใต้ — ราคากลางบวกเพิ่มร้อยละ 5 (ทุกประเภทงาน)
    factor: float = 0.0             # Factor F / Vat ในไฟล์ (0 = ไม่ทราบ)
    mid_price: float = 0.0          # ราคากลาง (รวมค่าใช้จ่ายพิเศษ)
    offer: float = 0.0              # ราคาตามคำเสนอของผู้ชนะ
    special: float = 0.0            # ค่าใช้จ่ายพิเศษตามข้อกำหนด
    rounding: str = ""              # ราคากลางรายการ = ค่างานต้นทุน × F ของรายการ: "down" ปัดเศษลง 2 ตำแหน่ง (ROUNDDOWN
                                    # ตามไฟล์) · "half" ปัดปกติ · "" ไม่ปัดรายรายการ (รวมแล้วปัด)
    months: int = 0                 # ว124
    days: int = 0
    start: str = ""                 # วันเริ่มงาน YYYY-MM-DD (ค.ศ.) ไม่ใส่ก็ได้
    actual: list = field(default_factory=list)   # ว124: ผลงานจริงรายเดือน (% ของทั้งโครงการ)
    source: str = ""                # ไฟล์ที่นำเข้า
    signer: str = ""                # ผู้จัดทำ/ผู้รับจ้าง (ลงชื่อท้ายแผน)
    items: list = field(default_factory=list)

    # -- persistence
    def to_dict(self) -> dict:
        d = asdict(self)
        d["format"] = "readwanicn-procure-1"
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        d = dict(d)
        d.pop("format", None)
        items = [Item(**{k: v for k, v in it.items() if k in Item.__dataclass_fields__})
                 for it in d.pop("items", [])]
        for it in items:                              # older files kept Thai digits
            it.name, it.unit = arabic(it.name), arabic(it.unit)
        for k in ("title", "agency", "place", "contractor", "contract_no", "project_no"):
            if isinstance(d.get(k), str):
                d[k] = arabic(d[k])
        p = cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        p.items = items
        clean_info(p)
        if "rounding" not in d:                       # saved before 2027.4.17: round as the bill's column did
            p.rounding = guess_rounding(items)
        return p

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Project":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    # -- the bill
    @property
    def work(self) -> tuple:
        return WORK_TYPES.get(self.work_type, WORK_TYPES["building"])

    @property
    def is_south(self) -> bool:
        """3 จังหวัดชายแดนภาคใต้: ตัวอย่างที่ 2 of ว651 (อาคาร) or any kind of work with «south» set."""
        return bool(self.south) or self.work_type == "building_south"

    @property
    def uplift(self) -> float:
        return SOUTH_UPLIFT if self.is_south else 1.0

    @property
    def leaves(self) -> list:
        return [it for it in self.items if not it.header]

    @property
    def cost_total(self) -> float:
        """ค่างานต้นทุนงานก่อสร้าง (ไม่รวมครุภัณฑ์และค่าใช้จ่ายพิเศษ)"""
        return sum(it.cost for it in self.leaves if not it.special and not it.equip)

    @property
    def equip_total(self) -> float:
        return sum(it.cost for it in self.leaves if it.equip and not it.special)

    @property
    def special_items_total(self) -> float:
        return sum(it.cost for it in self.leaves if it.special)


# -- reading tables ---------------------------------------------------------------------------

def _rows_xls(path) -> list:
    import xlrd
    book = xlrd.open_workbook(str(path))
    sheets = []
    for sh in book.sheets():
        rows = [[sh.cell_value(r, c) for c in range(sh.ncols)] for r in range(sh.nrows)]
        sheets.append((sh.name, rows))
    return sheets


def _rows_xlsx(path) -> list:
    from openpyxl import load_workbook
    wb = load_workbook(str(path), data_only=True, read_only=True)
    sheets = []
    for ws in wb.worksheets:
        sheets.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True)]))
    wb.close()
    return sheets


def _rows_csv(path) -> list:
    import csv
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp874", "tis-620"):
        try:
            s = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        s = raw.decode("utf-8", "replace")
    return [(Path(path).stem, [r for r in csv.reader(s.splitlines())])]


def _rows_docx(path) -> list:
    import docx
    d = docx.Document(str(path))
    rows, info = [], []
    for p in d.paragraphs:
        if p.text.strip():
            info.append([p.text.strip()])
    for t in d.tables:
        for row in t.rows:
            cells, last = [], None
            for c in row.cells:            # merged cells repeat: keep the first copy only
                cells.append("" if c._tc is last else c.text)
                last = c._tc
            rows.append(cells)
    return [(Path(path).stem, info + rows)]


IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp")


def images_to_pdf(paths) -> str:
    """Photos or scans of the pages (in the order given) as one PDF to read; turned by their camera tag."""
    import tempfile
    import pymupdf
    from PIL import Image, ImageOps
    paths = sorted(paths, key=lambda q: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", Path(q).name)])
    doc = pymupdf.open()
    for q in paths:
        if Path(q).suffix.lower() == ".pdf":
            doc.insert_pdf(pymupdf.open(str(q)))
            continue
        im = Image.open(q)
        frames = []
        try:
            while True:
                frames.append(ImageOps.exif_transpose(im.convert("RGB")))
                im.seek(im.tell() + 1)
        except EOFError:
            pass
        for fr in frames:
            dpi = (im.info.get("dpi") or (0, 0))[0] or (130 if max(fr.size) < 2500 else 300)
            w, h = fr.size[0] * 72 / dpi, fr.size[1] * 72 / dpi
            import io
            buf = io.BytesIO()
            fr.save(buf, format="JPEG", quality=95)
            pg = doc.new_page(width=w, height=h)
            pg.insert_image(pg.rect, stream=buf.getvalue())
    out = Path(tempfile.gettempdir()) / f"readwanicn-photos-{abs(hash(tuple(paths))) % 10**8}.pdf"
    doc.save(str(out))
    return str(out)


def _rows_pdf(path) -> list:
    """Rows of every kind of ราคากลาง PDF (see pdfread): text or scan, upright or turned, with or without lines."""
    import pymupdf
    from . import pdfread as PR
    doc = pymupdf.open(str(path))
    rows = []
    seen = set()
    PR.LAST["ocr_pages"] = PR.LAST["scan_pages"] = 0

    def add_title(lines):                          # every page repeats the title block: keep it once, or it
        if any(_find_header([r]) >= 0 for r in rows):          # falls between the lines of the table (OCR reads
            return                                 # each page's copy a little differently: only before the table)
        for r in lines:
            if tuple(r) not in seen:
                seen.add(tuple(r))
                rows.append(r)

    pages, scans, photos = [], {}, {}
    for i, page in enumerate(doc):                 # Thai marks stay in order in words, unlike extract()
        words = PR.text_words(page)
        if PR.needs_ocr(page, words):              # a scan: read the picture
            words, img, zoom = PR.ocr_words(page)
            PR.LAST["ocr_pages"] += 1 if words else 0
            PR.LAST["scan_pages"] += 1
            scans[i] = PR.raster_rules(img, zoom)
            photos[i] = PR.LAST.get("photo") or abs(PR.LAST.get("skew", 0.0)) >= 0.8
        pages.append((page, words))
    halves = PR.stitch_pages(pages, lambda i, pg: scans[i][0] if i in scans else PR.vector_rules(pg))
    if halves:                                     # columns past the paper on later pages: join them back
        carry = {}
        for words, rules in halves:
            got = PR.rows_from_words(words, rules or None, ocr=bool(scans), carry=carry)
            h = _find_header(got)
            add_title(got[:max(h, 0)])
            rows += _join_wrapped(got[max(h, 0):])
        doc.close()
        return [(Path(path).stem, rows)]
    for i, (page, words) in enumerate(pages):
        if i in scans and photos.get(i):                # a photo: by its ruling lines (pulled square) or by the
            by_cols = PR.rows_from_words(words, *scans[i])          # order of the figures — the one that adds up
            got = PR.rows_by_order(words)
            if PR.consistent_lines(by_cols) > PR.consistent_lines(got) and _find_header(by_cols) >= 0:
                got = by_cols
            if _find_header(got) >= 0:
                h = _find_header(got)
                add_title(got[:h])
                rows += _join_wrapped(got[h:])
                continue
        if i in scans:
            got = PR.rows_from_words(words, *scans[i])
            h = _find_header(got)
            add_title(got[:max(h, 0)])
            rows += _join_wrapped(got[h:]) if h >= 0 else []
            continue
        try:
            tabs = page.find_tables()
        except Exception:                                     # an odd page: no tables from it
            tabs = None
        trows = [r for t in (tabs.tables if tabs else []) for r in _table_lines(t, words)]
        if _find_header(trows) < 0:                # no ruled table with a heading: lay the words out by the heading
            got = PR.rows_from_words(words)
            h = _find_header(got)
            if h >= 0:
                add_title(got[:h])
                rows += _join_wrapped(got[h:])
                continue
        if page.rotation:                          # the title block as printed: «label   value» per line
            top = min((t.bbox[1] for t in tabs.tables), default=page.rect.height) if tabs else page.rect.height
            add_title(_head_lines([w for w in words if (w[1] + w[3]) / 2 < top - 1]))
        else:
            for line in page.get_text().splitlines()[:12]:    # title lines carry the project name
                if line.strip():
                    rows.append([PR.fix_spaces(line.strip())])
        rows += trows
    doc.close()
    return [(Path(path).stem, rows)]


def _head_lines(words) -> list:
    """The lines above a table, each cut into cells at wide gaps; a line that only carries on the value of the
    line above (a long project name wrapped under itself) is joined to it."""
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines, cur, cy = [], [], None
    for w in words:
        y = (w[1] + w[3]) / 2
        if cy is not None and abs(y - cy) > max(2.5, (w[3] - w[1]) * 0.45):
            lines.append(cur)
            cur = []
        cur.append(w)
        cy = y
    if cur:
        lines.append(cur)
    out, starts = [], []
    for ln in lines:
        ln.sort(key=lambda w: w[0])
        cells, xs, last = [], [], None
        for w in ln:
            if last is None or w[0] - last > 18:
                cells.append(w[4])
                xs.append(w[0])
            else:
                cells[-1] += " " + w[4]
            last = w[2]
        if out and len(cells) == 1 and len(out[-1]) >= 2 and abs(xs[0] - starts[-1][-1]) < 6:
            out[-1][-1] += " " + cells[0]
        else:
            out.append(cells)
            starts.append(xs)
    return out


def _words_in(words, box) -> str:
    """The words whose middle is inside a table cell, in reading order."""
    if not box:
        return ""
    x0, y0, x1, y1 = box
    inside = [w for w in words if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]
    inside.sort(key=lambda w: (round(w[3] / 3), w[0]))
    return " ".join(w[4] for w in inside)


def _table_lines(t, words) -> list:
    """Rows of a PDF table rebuilt from its text lines: the columns come from the table's cells,
    each printed line is a row, and a line holding only words in the name column continues
    the name above (wrapped text, or a table drawn without row lines)."""
    boxes = max((r.cells for r in t.rows[:4]), key=lambda cs: sum(1 for c in cs if c), default=[])
    edges = sorted({round(c[0], 1) for c in boxes if c} | {round(c[2], 1) for c in boxes if c})
    if len(edges) < 3:
        return [[_words_in(words, c) for c in r.cells] for r in t.rows]
    cols = list(zip(edges, edges[1:]))
    x0, y0, x1, y1 = t.bbox
    inside = [w for w in words if x0 - 1 <= (w[0] + w[2]) / 2 <= x1 + 1 and y0 - 1 <= (w[1] + w[3]) / 2 <= y1 + 1]
    inside.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines, cur, cy = [], [], None
    for w in inside:
        y = (w[1] + w[3]) / 2
        if cy is not None and abs(y - cy) > max(2.5, (w[3] - w[1]) * 0.45):
            lines.append(cur)
            cur = []
        cur.append(w)
        cy = y if cy is None or not cur[:-1] else (cy + y) / 2
    if cur:
        lines.append(cur)
    out = []
    for ln in lines:
        cells = [""] * len(cols)
        for w in sorted(ln, key=lambda w: w[0]):
            xm = (w[0] + w[2]) / 2
            k = next((i for i, (a, b) in enumerate(cols) if a - 0.5 <= xm <= b + 0.5), None)
            if k is not None:
                cells[k] = (cells[k] + " " + w[4]).strip()
        out.append([_fix_sp(c) for c in cells])
    return _join_wrapped(out)


def _fix_sp(c: str) -> str:
    from . import pdfread as PR
    return PR.fix_spaces(c)


def _join_wrapped(rows) -> list:
    """Glue continuation lines: only the widest-text column filled, no number anywhere."""
    if not rows:
        return rows
    n = max(len(r) for r in rows)
    rows = [list(r) + [""] * (n - len(r)) for r in rows]
    name_col = max(range(n), key=lambda c: sum(len(r[c]) for r in rows))
    out = []
    for r in rows:
        filled = [c for c in range(n) if r[c]]
        cont = (filled == [name_col] and out and not CODE_RE.match(r[name_col])
                and not re.fullmatch(r"\s*(?:\d+\.)+\d+\.?\s*", r[name_col])   # e-GP: a code alone on its line
                and not any(num(x) is not None for x in r) and out[-1][name_col]
                and _find_header([out[-1]]) < 0)
        if cont:
            out[-1][name_col] += " " + r[name_col]
        else:
            out.append(list(r))
    return out


def read_rows(path) -> list:
    """[(sheet name, rows)] from .xls .xlsx .csv .docx .pdf."""
    ext = Path(path).suffix.lower()
    if ext == ".xls":
        return _rows_xls(path)
    if ext in (".xlsx", ".xlsm"):
        return _rows_xlsx(path)
    if ext in (".csv", ".txt"):
        return _rows_csv(path)
    if ext == ".docx":
        return _rows_docx(path)
    if ext == ".pdf":
        return _rows_pdf(path)
    if ext in IMAGE_EXTS:
        return _rows_pdf(images_to_pdf([path]))
    if ext == ".doc":
        raise ValueError("ไฟล์เอกสารรุ่นเก่า (.doc) — กรุณาบันทึกเป็น .docx ก่อน แล้วนำเข้าอีกครั้ง")
    raise ValueError(f"ยังไม่รองรับไฟล์ชนิด {ext}")


def _norm(s) -> str:
    return re.sub(r"\s+", "", text(s)).lower()


def _find_header(rows) -> int:
    for i, row in enumerate(rows):
        cells = [_norm(c) for c in row]
        has_item = any(c in ("รายการ", "รายการ/รายละเอียด", "รายการงานก่อสร้าง")    # e-GP: «รายการงานก่อสร้าง»
                       or c.startswith("รายการ") and len(c) <= 12 for c in cells)
        has_unit = any(c == "หน่วย" for c in cells)
        has_qty = any(c.startswith("จำนวน") and "เงิน" not in c or c.startswith("ปริมาณ") for c in cells)
        if has_item and has_unit and has_qty:
            return i
    return -1


def _labels(rows, h) -> list:
    """Column labels from the header row and the one below it (ปร.4 has two)."""
    n = max(len(r) for r in rows[h:h + 3])
    top = [text(c) for c in rows[h]] + [""] * n
    sub = [text(c) for c in rows[h + 1]] + [""] * n if h + 1 < len(rows) else [""] * (2 * n)
    # the second row is a header row only if it has words and no item
    head_words = ("ต่อหน่วย", "จำนวนเงิน", "เป็นเงิน", "ค่าวัสดุ", "ค่าแรง", "ราคา", "factor", "ต้นทุน")
    sub_is_head = any(any(w in _norm(sub[c]) for w in head_words) for c in range(n)) and \
        not any(num(sub[c]) is not None for c in range(n))
    labels, group = [], ""
    for c in range(n):
        if top[c]:
            group = top[c]
        elif not (sub_is_head and sub[c]):
            group = ""
        lab = (top[c] or group)
        if sub_is_head and sub[c]:
            lab = (lab + " " + sub[c]).strip()
        labels.append(_norm(lab))
    return labels, (2 if sub_is_head else 1)


def _map_columns(labels) -> dict:
    col = {}

    def first(pred):
        for i, lab in enumerate(labels):
            if lab and pred(lab):
                return i
        return None

    col["no"] = first(lambda s: s.startswith("ลำดับ") or s == "ที่")
    col["name"] = first(lambda s: s.startswith("รายการ"))
    col["unit"] = first(lambda s: s == "หน่วย" or s.startswith("หน่วย") and "ราคา" not in s and "ต่อ" not in s)
    col["qty"] = first(lambda s: (s.startswith("จำนวน") and "เงิน" not in s) or s.startswith("ปริมาณ"))
    col["mat_unit"] = first(lambda s: "วัสดุ" in s and "ต่อหน่วย" in s and "แรง" not in s)
    col["mat_amt"] = first(lambda s: "วัสดุ" in s and ("จำนวนเงิน" in s or "เป็นเงิน" in s) and "แรง" not in s)
    col["lab_unit"] = first(lambda s: "แรง" in s and "ต่อหน่วย" in s and "วัสดุ" not in s)
    col["lab_amt"] = first(lambda s: "แรง" in s and ("จำนวนเงิน" in s or "เป็นเงิน" in s) and "วัสดุ" not in s)
    col["total"] = first(lambda s: "ราคากลาง" not in s and "ต่อหน่วย" not in s     # «ค่างานต้นทุนต่อหน่วย» is a price
                         and (s.startswith("รวม") or "ค่าวัสดุและแรงงาน" in s or "ค่างานต้นทุน" in s)
                         or (s.startswith(("ราคาทุน", "ค่างานทุน")) and "ต่อหน่วย" not in s))
    # «ราคากลาง ต่อหน่วย» next to «รวม ราคากลาง»: the money is the รวม one
    col["mid"] = first(lambda s: "ราคากลาง" in s and s.startswith("รวม")) if any(
        lab and "ราคากลาง" in lab and lab.startswith("รวม") for lab in labels) else \
        first(lambda s: (s.startswith("ราคากลาง") or s.endswith("ราคากลาง")) and "ต่อหน่วย" not in s)
    col["amount"] = first(lambda s: s in ("เป็นเงิน", "จำนวนเงิน") or s.startswith("ราคาที่ปรับลด")
                          and "ต่อหน่วย" not in s)
    col["unit_price"] = first(lambda s: s.startswith("ราคาต่อหน่วย"))
    col["factor"] = first(lambda s: s in ("f", "fn", "f_n", "factor", "factorf", "factorfn", "ค่าfactorf")
                          or s.startswith("factorf"))
    return col


DOTTED_RE = re.compile(r"^\d+(\.\d+)+$")
TOTAL_RE = re.compile(r"^(รวม|ยอดรวม|รวมเป็นเงิน|รวมทั้งสิ้น|รวมค่า|วงเงิน|รวม\s*งาน|บวกเพิ่ม|คิดเป็นเงิน|ภาษีมูลค่าเพิ่ม"
                      r"|ค่า\s*factor|factor\s*f|ราคากลางทั้งโครงการ)", re.I)


def _cell(row, i):
    return row[i] if i is not None and i < len(row) else None


def parse_rows(rows) -> list:
    """Items from the rows of one table (the header is found by its words)."""
    h = _find_header(rows)
    if h < 0:
        return []
    labels, nhead = _labels(rows, h)
    col = _map_columns(labels)
    if col["name"] is None:
        return []
    # «ลำดับที่ตามสัญญา» 1 2 3 … and «ลำดับที่» 1.1.1 … in two columns: the dotted one gives the codes
    nos = [i for i, lab in enumerate(labels) if lab.startswith("ลำดับ") or lab == "ที่"]
    dotted = {i: sum(1 for r in rows[h + nhead:] if DOTTED_RE.match(text(_cell(r, i)))) for i in nos}
    code_col = max(dotted, key=dotted.get) if dotted and max(dotted.values()) else None
    if code_col is not None and col["no"] == code_col and len(nos) > 1:
        col["no"] = next(i for i in nos if i != code_col)
    items = []
    for row in rows[h + nhead:]:
        name = text(_cell(row, col["name"]))
        if not name:
            continue
        flat = _norm(name)
        if flat in ("รายการ",) or (any(_norm(c) == "หน่วย" for c in row) and flat.startswith("รายการ")):
            continue                                   # header repeated on a new page
        if TOTAL_RE.match(name.strip()) and not CODE_RE.match(name):
            continue                                   # subtotal lines would count twice
        if re.match(r"^\s*ช่องที่\s*\d", name) or re.fullmatch(r"\s*\(?\d+\)?\s*", name):
            continue                                   # «ช่องที่ 1 | ช่องที่ 2 …» column numbers repeated on every page
        g = lambda k: num(_cell(row, col[k])) or 0.0   # noqa: E731
        qty, mu, ma, lu, la = g("qty"), g("mat_unit"), g("mat_amt"), g("lab_unit"), g("lab_amt")
        if not ma and mu and qty:
            ma = qty * mu
        if not la and lu and qty:
            la = qty * lu
        cost = g("total") or (ma + la) or g("amount") or (qty * g("unit_price"))
        if not cost and g("mid"):
            cost = g("mid")
        if not qty and not cost and text(_cell(row, col["unit"])) and any(
                num(c) for k, c in enumerate(row) if k not in (col["name"], col["no"], col.get("unit"))):
            if items and items[-1].header:             # its heading may be left with nothing (drop_empty_heads)
                items[-1].emptied = True
            continue                                   # a priced line with no quantity (« - »): not in this job
        if cost and not qty and not text(_cell(row, col["unit"])) and not split_code(name)[0] \
                and not ("ค่าใช้จ่ายพิเศษ" in name or "ครุภัณฑ์" in name):
            continue                                   # money with no quantity and no unit: a total, not a line
        code, level = split_code(name)
        if not code and code_col is not None:
            c = text(_cell(row, code_col))
            if DOTTED_RE.match(c) or re.fullmatch(r"\d+", c):
                code, level = c, c.count(".") + 1
        it = Item(name=name, unit=text(_cell(row, col["unit"])), qty=qty, mat_unit=mu, mat_amt=ma,
                  lab_unit=lu, lab_amt=la, cost=cost, no=text(_cell(row, col["no"])), code=code, level=level)
        fx = g("factor") if col.get("factor") is not None else 0.0
        it.factor = fx if 1.0 <= fx < 3.0 else 0.0
        it.mid = g("mid") if col.get("mid") is not None and col["mid"] != col.get("total") else 0.0
        it.price = g("unit_price") if col.get("unit_price") is not None else 0.0
        it.header = not qty and not cost
        it.special = "ค่าใช้จ่ายพิเศษ" in name
        it.equip = "ครุภัณฑ์" in name and it.header is False
        items.append(it)
    # levels when the names carry no numbers: a header starts a group
    if items and not any(it.code for it in items):
        for it in items:
            it.level = 1 if it.header else 2
    return items


def _find_factor(rows) -> float:
    for row in rows:
        for i, c in enumerate(row):
            s = _norm(c)
            if s in ("f", "factorf", "factor", "ค่าfactorf") or s.startswith("factorf"):
                for v in row[i + 1:i + 4]:
                    x = num(v)
                    if x and 1.0 < x < 2.0:
                        return x
    return 0.0


INFO_KEYS = (("title", ("ชื่อโครงการ/งานก่อสร้าง", "โครงการงานก่อสร้าง", "ชื่อโครงการ", "โครงการ/งานก่อสร้าง", "โครงการ", "กลุ่มงาน/งาน",
                        "ประมาณราคาก่อสร้าง", "ประมาณราคาก่อสร้", "ชื่องาน")),
             ("agency", ("หน่วยงานเจ้าของโครงการ/งานก่อสร้าง", "หน่วยงานเจ้าของโครงการงานก่อสร้าง",
                         "หน่วยงานเจ้าของโครงการ", "หน่วงานเจ้าของโครงการ",
                         "เจ้าของโครงการ", "หน่วยงาน")),
             ("place", ("สถานที่ก่อสร้าง",)))


def _find_info(rows) -> dict:
    from . import pdfread as PR
    out = {}
    for row in rows[:40]:
        cells = [text(c) for c in row if text(c)]
        for i, s in enumerate(cells):
            for key, words in INFO_KEYS:
                if key in out:
                    continue
                for w in words:
                    if not s.startswith(w) and PR.bare(s).startswith(PR.bare(w)):    # OCR: tone marks, ซ/ช
                        k = next((j for j in range(len(s) + 1) if PR.bare(s[:j]) == PR.bare(w)), None)
                        if k is not None:
                            s = w + s[k:]
                    if s.startswith(w):
                        rest = s[len(w):].strip(" :")
                        if not rest and i + 1 < len(cells):
                            rest = cells[i + 1]
                        for _k, others in INFO_KEYS:       # «โครงการ … หน่วยงานเจ้าของโครงการ …» in one cell
                            for o in others:
                                j = rest.find(o)
                                if j > 0 and _k != key and _k not in out:
                                    out[_k] = _one_of(rest[j + len(o):].strip(" :"))
                                    rest = rest[:j]
                        if rest and len(rest.strip()) > 3:
                            out[key] = _one_of(rest)
                        break
    return out


OCR_UNITS = {"ตรม": "ตร.ม.", "ลบม": "ลบ.ม.", "ม": "ม.", "กก": "กก.", "ตรว": "ตร.ว.", "ซม": "ซม.", "มม": "มม."}


def drop_empty_heads(items) -> list:
    """Headings with no line under them (every line of the group had no quantity) are left out."""
    out = list(items)
    changed = True
    while changed:
        changed = False
        for i, it in enumerate(out):
            if not it.header:
                continue
            j = i + 1
            while j < len(out) and out[j].header and out[j].level > it.level:
                j += 1
            nxt = out[j] if j < len(out) else None
            # only a heading whose lines were all left out (no quantity) — a bill without codes has every heading
            # at one level, and «งานหินเรียง…» followed by «งานดินขุด» is a parent, not an empty group
            if (nxt is None or (nxt.header and nxt.level <= it.level)) and j == i + 1 and getattr(it, "emptied", False):
                parent = next((h for h in reversed(out[:i]) if h.header and h.level < it.level), None)
                if parent is not None:               # the parent goes too if this was all it held
                    parent.emptied = True
                del out[i]
                changed = True
                break
    return out


def repair_numbers(items) -> list:
    """Figures a scan reads wrong (7 seen as 1, a point lost: 1.00 → 100) put right where the line's other
    figures agree on the value — จำนวน × ราคาต่อหน่วย, ค่าวัสดุ + ค่าแรง, ราคากลาง ÷ Factor F. Returns what was
    changed and the lines whose figures still disagree, to tell the user."""
    fixes = []
    near = lambda a, b: abs(a - b) <= max(1.0, 0.002 * max(abs(a), abs(b)))      # noqa: E731
    fs = [round(it.factor, 4) for it in items if not it.header and 1.0 < it.factor < 3.0 and not it.equip]
    if fs:                                             # one Factor F for the table: a misread F takes the common one
        fmode = max(set(fs), key=fs.count)
        if fs.count(fmode) >= 2:
            for it in items:
                if not it.header and not it.equip and not it.special and it.factor and abs(it.factor - fmode) > 0.0005:
                    fixes.append(f"{it.code or it.name[:20]}: Factor F {it.factor:g} → {fmode:g}")
                    it.factor = fmode
    for it in items:
        if not it.header and it.mid and it.factor and it.price and not near(it.qty * it.price, it.cost) \
                and near(it.cost * it.factor, it.mid):
            q = round(it.cost / it.price, 3)           # the money agrees with F: จำนวน = ราคาทุน ÷ ราคาต่อหน่วย
            if q and abs(q - round(q, 2)) < 0.0015:
                fixes.append(f"{it.code or it.name[:20]}: จำนวน {it.qty:g} → {q:g}")
                it.qty = q
        if not it.header and it.factor and it.cost and it.mid and not near(it.cost * it.factor, it.mid) \
                and it.qty and it.price and near(it.qty * it.price, it.cost):
            fixes.append(f"{it.code or it.name[:20]}: ราคากลาง {it.mid:,.2f} → {it.cost * it.factor:,.2f}")
            it.mid = round(it.cost * it.factor, 2)
    for it in items:
        u = re.sub(r"[\s.]", "", it.unit or "")
        if u in OCR_UNITS and it.unit != OCR_UNITS[u]:
            it.unit = OCR_UNITS[u]
        if it.header or not it.cost:
            continue
        name = it.code or it.name[:20]
        if it.qty and (it.mat_unit or it.lab_unit) and not it.mat_amt and not it.lab_amt:
            pass
        cands = [it.cost]
        if it.qty and (it.mat_unit or it.lab_unit):
            cands.append(it.qty * (it.mat_unit + it.lab_unit))
        if it.mat_amt or it.lab_amt:
            cands.append(it.mat_amt + it.lab_amt)
        if it.qty and it.price:
            cands.append(it.qty * it.price)
        if it.mid and it.factor:
            cands.append(it.mid / it.factor)
        if len(cands) < 2:
            continue
        votes = [sum(1 for c in cands if near(c, x)) for x in cands]
        best = max(range(len(cands)), key=lambda i: (votes[i], -i))
        if votes[best] >= 2 and not near(it.cost, cands[best]):
            fixes.append(f"{name}: ค่างานต้นทุน {it.cost:,.2f} → {cands[best]:,.2f}")
            it.cost = round(cands[best], 2)
            continue
        if votes[best] >= 2:
            each = it.mat_unit + it.lab_unit or it.price
            if it.qty and each and not near(it.qty * each, it.cost):      # the money agrees: จำนวน is wrong
                for k in (10.0, 100.0, 1000.0, 0.1, 0.01):
                    if near(it.qty / k * each, it.cost):
                        fixes.append(f"{name}: จำนวน {it.qty:g} → {it.qty / k:g}")
                        it.qty = it.qty / k
                        break
            continue
        for k in (10.0, 100.0, 1000.0, 0.1, 0.01):          # a point lost or added in จำนวน
            q = it.qty / k
            if it.qty and any(near(q * (it.mat_unit + it.lab_unit or it.price), c) for c in cands if c) \
                    and (it.mat_unit + it.lab_unit or it.price):
                fixes.append(f"{name}: จำนวน {it.qty:g} → {q:g}")
                it.qty = q
                break
        else:
            if len(cands) >= 3:
                fixes.append(f"{name}: ตัวเลขในบรรทัดไม่ตรงกัน — โปรดตรวจกับต้นฉบับ")
    if len(fixes) > 15:
        fixes = fixes[:15] + [f"… และอีก {len(fixes) - 15} รายการ"]
    return fixes


def egp_title(t: str) -> str:
    """e-GP «ประกวดราคาจ้างก่อสร้างโครงการก่อสร้างถนน … ด้วยวิธีประกวดราคาอิเล็กทรอนิกส์ (e-bidding)»
    → «โครงการก่อสร้างถนน …»: the project's own name without the way it is bought."""
    t = (t or "").strip()
    mk = "[\u0e48-\u0e4b]?"                         # a tone mark, or none (OCR)
    m = re.match(f"^(?:ประกวดราคา|สอบราคา|ซื้อ)?จ{mk}าง(?:ก{mk}อสร{mk}าง)?(?=โครงการ)", t)
    if m:
        t = t[m.end():]
    t = re.sub(f"\\s*(?:ด{mk}วย|โดย)วิธี(?:ประกวดราคา|คัดเลือก|เฉพาะเจาะจง|e-?bidding).*$", "", t)
    return re.sub(r"\s*\(e-?bidding\)\s*$", "", t).strip()


def _one_of(s: str) -> str:
    """«ชื่อในระบบ e-GP / ชื่อโครงการ» or «อบต.ไม้ขาว / อบต.ไม้ขาว»: the one name (the shorter when one
    holds the other)."""
    s = re.sub(r"\s{2,}", " ", s).strip(" :")
    parts = [x.strip() for x in s.split(" / ")]
    if len(parts) == 1 and s.count("/") == 1 and s.split("/")[0].strip() == s.split("/")[1].strip():
        return s.split("/")[0].strip()                 # e-GP «หน่วยงาน/หน่วยงาน» written twice
    if len(parts) == 2 and parts[0] and parts[1]:
        a, b = parts
        if a == b or b in a:
            return b
        if a in b:
            return a
        if b.startswith("โครงการ") and re.search(r"ประกวดราคา|คัดเลือก|เฉพาะเจาะจง|e-bidding", a):
            return b                           # «ประกวดราคาจ้าง … (e-bidding) / โครงการ …»: the project's own name
    return s


def clean_info(p: "Project") -> None:
    """Jobs read by 2027.4.16 and before kept «/งานก่อสร้าง … / … หน่วยงานเจ้าของโครงการ/งานก่อสร้าง …»
    (the e-GP heading in one cell) as the project name: read the names out of it again."""
    t = (p.title or "").strip()
    if t.startswith("/") or "หน่วยงานเจ้าของโครงการ" in t:
        rest = t.lstrip("/ ")
        rest = rest[len("งานก่อสร้าง"):] if rest.startswith("งานก่อสร้าง") else rest
        info = _find_info([["โครงการ/งานก่อสร้าง " + rest.strip()]])
        p.title = info.get("title", p.title)
        if info.get("agency") and (not p.agency or " / " in p.agency or p.agency in info["agency"]):
            p.agency = info["agency"]
    if p.agency and " / " in p.agency:
        p.agency = _one_of(p.agency)


def guess_work_type(rows) -> str:
    """ว651 ตัวอย่าง 1–4 from the bill's own title («แบบสรุปราคากลางงานก่อสร้างทาง สะพาน และท่อเหลี่ยม»); "" unknown."""
    head = _norm(" ".join(text(c) for r in rows[:12] for c in r))
    if "ทางสะพาน" in head or "ท่อเหลี่ยม" in head or "งานก่อสร้างทาง" in head:
        return "road"
    if "ชลประทาน" in head:
        return "irrigation"
    if "อาคาร" in head:
        return "building_south" if is_south_bill(rows) else "building"
    return ""


SOUTH_WORDS = ("ยะลา", "ปัตตานี", "นราธิวาส", "3จังหวัดชายแดนภาคใต้", "สามจังหวัดชายแดนภาคใต้")


def is_south_bill(rows) -> bool:
    """The bill is for the three southern border provinces: it names ยะลา/ปัตตานี/นราธิวาส or carries the line
    «บวกเพิ่ม 5% ของราคากลาง (เฉพาะ 3 จังหวัดชายแดนภาคใต้)»."""
    allt = _norm(" ".join(text(c) for r in rows for c in r))
    return any(w in allt for w in SOUTH_WORDS)


def read_bill(path) -> Project:
    """The bill (ปร.4 or a ราคากลาง table) from a file. The sheet with the most items wins."""
    def score(items):
        # a ปร.4 (material and labour columns) beats a sheet that is already a price list
        leaves = [i for i in items if not i.header]
        return len(leaves) + (10_000 if any(i.mat_amt or i.lab_amt for i in leaves) else 0) \
            + (5_000 if any(i.factor or i.mid for i in leaves) else 0)      # a ราคากลาง table beats a material list

    best, best_rows = [], []
    for _name, rows in read_rows(path):
        items = parse_rows(rows)
        if score(items) > score(best):
            best, best_rows = items, rows
    if not best:
        from . import pdfread as PR
        if str(path).lower().endswith(".pdf") and PR.LAST["scan_pages"] and not PR.LAST["ocr_pages"]:
            raise ValueError("ไฟล์นี้เป็นภาพสแกน แต่ไม่พบโปรแกรมอ่านตัวอักษรจากภาพ (OCR) ในเครื่อง — "
                             "ติดตั้งโปรแกรมนี้ใหม่จากตัวติดตั้งรุ่นล่าสุด")
        raise ValueError("ไม่พบตารางรายการ — ต้องมีหัวตาราง «รายการ», «หน่วย» และ «จำนวน/ปริมาณ»")
    while best and best[-1].header:                    # headings after the last line: signatures, notes (e-GP page 5)
        best.pop()
    best = drop_empty_heads(best)
    if not any(it.no for it in best if not it.header):  # no «ลำดับที่» on the lines: number them 1, 2, 3 …
        for k, it in enumerate([it for it in best if not it.header], 1):
            it.no = str(k)
    head = None
    for it in best:                                    # «(1) Tack Coat» under «2.1 ผิวทางแอสฟัลต์…»: one level down
        if it.header and it.code:
            head = it
        elif not it.header and not it.code and head is not None and it.level <= head.level:
            it.level = head.level + 1
    p = Project(items=best, source=str(path))
    from . import pdfread as PR
    p.read_ocr = PR.LAST["ocr_pages"] if str(path).lower().endswith(".pdf") else 0
    p.read_photo = bool(p.read_ocr and PR.LAST.get("photo"))
    p.read_fixes = repair_numbers(p.items) if p.read_ocr else []    # a scan only: printed figures are exact
    all_rows = [r for _n, rows in read_rows(path) for r in rows] if not best_rows else best_rows
    # Factor F as the BOQ gives it: the F column of its lines (the one most lines carry), else a
    # «Factor F …» cell — kept exactly, never worked back from the ราคากลาง
    line_f = Counter(round(it.factor, 6) for it in p.items if it.factor and not it.header and not it.equip
                     and not it.special)
    p.factor = line_f.most_common(1)[0][0] if line_f else _find_factor(all_rows)
    for k, v in _find_info(all_rows).items():
        setattr(p, k, v)
    p.title = egp_title(p.title)
    _mark_groups(p.items)
    kind = guess_work_type(all_rows)
    if kind:
        p.work_type = kind
    p.work_type_found = bool(kind)
    p.south = is_south_bill(all_rows)                # ทุกประเภทงาน: ราคากลางบวกเพิ่มร้อยละ 5
    if p.work_type in ROAD_TYPES and any(it.no for it in p.items if it.header):
        # งานทาง/ชลประทาน: one run of numbers over headings and lines alike (1 หัวข้อ, 2 หัวข้อ, 3 รายการ …) —
        # ว651 numbers only the lines, 1, 2, 3 …
        for k, it in enumerate([it for it in p.items if not it.header], 1):
            it.no = str(k)
    # ราคากลาง: each line's ค่างานต้นทุน × its own Factor F, rounded the way the bill's ราคากลาง column is
    p.rounding = guess_rounding(p.items)
    if p.factor:
        p.mid_price = bill_mid(p)
    return p


def _mark_groups(items) -> None:
    """Lines under a heading named ครุภัณฑ์ / ค่าใช้จ่ายพิเศษ belong to that group."""
    stack = []
    for it in items:
        while stack and stack[-1][0].level >= it.level and it.code:
            stack.pop()
        if it.header:
            stack.append((it, "ครุภัณฑ์" in it.name, "ค่าใช้จ่ายพิเศษ" in it.name))
            continue
        if any(e for _h, e, _s in stack):
            it.equip = True
        if any(s_ for _h, _e, s_ in stack):
            it.special = True


# -- ว651 ---------------------------------------------------------------------------------------

@dataclass
class Reduction:
    mid_net: float = 0.0          # (1) ราคากลางหักค่าใช้จ่ายพิเศษ
    offer_net: float = 0.0        # (2) ราคาเสนอหักค่าใช้จ่ายพิเศษ
    diff: float = 0.0             # (3) = (1) − (2)  «ลดลง»
    pct_down: float = 0.0         # (3) ÷ (1) × 100   «ค่างานลดลง»
    pct_left: float = 100.0       # 100 − ค่างานลดลง   «ค่างานคงเหลือ»
    ratio: float = 1.0            # 1 − ร้อยละที่ลด (ปัด 2 ตำแหน่ง) ÷ 100 — ตัวคูณทุกรายการตามตัวอย่าง ว651 (26 ก.ย. 2568)
    ratio_exact: float = 1.0      # (2) ÷ (1) ไม่ปัด
    pct_shown: float = 0.0        # «คิดเป็นร้อยละ» ตัดเศษ 2 ตำแหน่ง (ตามตัวอย่าง ว651)


def reduction(mid_price: float, offer: float, special: float = 0.0, uplift: float = 1.0) -> Reduction:
    """The five lines of «การคำนวณร้อยละวัสดุในการจ้าง» (ว651 สิ่งที่ส่งมาด้วย 1).
    `uplift` 1.05 for the three southern border provinces (ราคากลางและค่าใช้จ่ายพิเศษบวกเพิ่มร้อยละ 5)."""
    r = Reduction()
    mid_price, special = r2(mid_price * uplift), r2(special * uplift)
    r.mid_net = r2(mid_price - special)
    r.offer_net = r2(offer - special)
    r.diff = r2(r.mid_net - r.offer_net)
    if r.mid_net > 0:
        r.ratio_exact = r.offer_net / r.mid_net
        r.pct_down = r.diff * 100.0 / r.mid_net
        r.pct_left = 100.0 - r.pct_down
        # the examples of ว651 (26 ก.ย. 2568) multiply every line by 1 − «คิดเป็นร้อยละ» as printed, cut to 2 places
        # (1.5789 → 1.57 → 0.9843 · 9.39 → 0.9061 · 4.20 → 0.958 · 6.46 → 0.9354); the line that takes the rest
        # makes the sum equal the offer
        r.pct_shown = round_down(r.pct_down)
        r.ratio = 1.0 - r.pct_shown / 100.0
    return r


@dataclass
class Row651:
    item: Item
    cost: float = 0.0
    factor: float = 0.0
    mid: float = 0.0               # ราคากลาง (ก่อนบวกเพิ่ม)
    mid_up: float = 0.0            # ราคากลางบวกเพิ่มร้อยละ 5 (= mid เมื่อไม่ใช่ 3 จังหวัดภาคใต้)
    reduced: float = 0.0
    unit_price: float = 0.0
    adjusted: float = 0.0          # เศษสตางค์ที่ปรับในรายการนี้ (*)


@dataclass
class Result651:
    rows: list
    red: Reduction
    factor: float
    uplift: float
    groups: list                   # ตารางสรุป: [(ชื่อ, ค่างานต้นทุน, factor, ราคากลาง, บวกเพิ่ม, ปรับลด)]
    mid_total: float
    mid_up_total: float
    reduced_total: float
    adjust_row: int = -1           # ดัชนีใน rows ที่รับเศษ
    warnings: list = field(default_factory=list)


def effective_factor(p: Project) -> float:
    """Factor F: the one in the BOQ file, exactly as it is (never changed); only a bill without
    one gets the F that turns its ค่างานต้นทุน into the ราคากลาง entered."""
    if p.factor:
        return p.factor
    cost = p.cost_total
    target = p.mid_price - special_total(p) - r2(p.equip_total * VAT_FACTOR)
    if cost <= 0:
        return p.factor or 1.0
    if p.factor and abs(cost * p.factor - target) <= max(1.0, 0.00005 * target):
        return p.factor
    return target / cost if target > 0 else (p.factor or 1.0)


def round_down(x: float) -> float:
    """ROUNDDOWN(x, 2) as the spreadsheet does it (by the decimal digits, not the binary float)."""
    from decimal import ROUND_DOWN, Decimal
    return float(Decimal(repr(round(x, 8))).quantize(Decimal("0.01"), ROUND_DOWN))   # 2106401.9999999998 → .00


def line_mid(p: "Project", cost: float, f: float) -> float:
    """ราคากลางของรายการ = ค่างานต้นทุน × Factor F ของรายการนั้น, rounded as the bill rounds."""
    x = cost * f
    if p.rounding == "down":
        return round_down(x)
    if p.rounding == "half":
        return r2(x)
    return x


def guess_rounding(items) -> str:
    """How the bill rounds its ราคากลาง column: every line ROUNDDOWN → "down", every line ROUND → "half"."""
    lines = [it for it in items if not it.header and it.mid and it.factor and not it.equip and not it.special]
    if not lines:
        return ""
    if any(abs(it.mid - r2(it.mid)) > 1e-6 for it in lines) and \
            all(abs(it.cost * it.factor - it.mid) < 0.005 for it in lines):
        return ""                                    # the sheet keeps every satang (unrounded): sum them as they are
    if all(abs(round_down(it.cost * it.factor) - it.mid) < 0.005 for it in lines):
        return "down"
    if all(abs(r2(it.cost * it.factor) - it.mid) < 0.005 for it in lines):
        return "half"
    return "half"


def factor_list(p: "Project") -> list:
    """The Factor F values of the construction lines, the one most of the money uses first."""
    cost = Counter()
    for it in p.items:
        if not it.header and not it.equip and not it.special:
            cost[round(it.factor or p.factor, 6)] += it.cost
    return [f for f, _c in cost.most_common() if f]


def factor_text(p: "Project") -> str:
    """«1.3432» or «1.3432 / 1.2520» (F by part of the work)."""
    return " / ".join(f"{f:.4f}" for f in factor_list(p)) or (f"{p.factor:.4f}" if p.factor else "")


def bill_mid(p: "Project") -> float:
    """The ราคากลาง the bill itself gives: its own line values, else ค่างานต้นทุน × F of each line."""
    total = 0.0
    for it in p.items:
        if it.header:
            continue
        if it.special:
            total += it.cost
        elif it.equip:
            total += it.cost * VAT_FACTOR
        else:
            total += line_mid(p, it.cost, it.factor or p.factor or 1.0)
    return r2(total)


def special_total(p: Project) -> float:
    """ค่าใช้จ่ายพิเศษ: the entered amount, or the special lines of the bill."""
    return p.special if p.special else p.special_items_total


def compute_651(p: Project) -> Result651:
    sp = special_total(p)
    up = p.uplift
    red = reduction(p.mid_price, p.offer, sp, up)
    f = effective_factor(p)
    rows, warn, off = [], [], []
    for it in p.items:
        row = Row651(item=it)
        if not it.header:
            row.cost = it.cost
            if it.special:
                row.factor = 1.0
                row.mid = r2(it.cost)
                row.mid_up = r2(row.mid * up)
                row.reduced = row.mid_up                    # ค่าใช้จ่ายพิเศษไม่ปรับลด
            else:
                row.factor = VAT_FACTOR if it.equip else (it.factor or f)
                row.mid = line_mid(p, it.cost, row.factor)   # ค่างานต้นทุน × F ของรายการนั้น (ปัดเศษตามไฟล์)
                if it.mid and not it.equip and abs(r2(row.mid) - it.mid) >= 0.005:
                    off.append((it.no or it.code, r2(row.mid), it.mid))
                row.mid_up = row.mid * up
                row.reduced = round_down(row.mid_up * red.ratio)    # ตัดเศษ 2 ตำแหน่งตามตัวอย่าง ว651
        rows.append(row)
    if p.special and not p.special_items_total:
        it = Item(name="ค่าใช้จ่ายพิเศษตามข้อกำหนด", unit="งาน", qty=1, cost=p.special, special=True,
                  code="", level=1)
        rows.append(Row651(item=it, cost=p.special, factor=1.0, mid=r2(p.special),
                           mid_up=r2(p.special * up), reduced=r2(p.special * up)))
    if off:
        warn.append(f"ราคากลางที่คำนวณ (ค่างานต้นทุน × F ของรายการ) ไม่ตรงคอลัมน์ราคากลางในไฟล์ {len(off)} รายการ: "
                    + ", ".join(f"ลำดับ {no} {a:,.2f} ≠ {b:,.2f}" for no, a, b in off[:5])
                    + (" …" if len(off) > 5 else ""))
    # (*) ส่วนต่างให้ปรับในรายการใดรายการหนึ่ง ยกเว้นค่าใช้จ่ายพิเศษ: the largest line takes the satang
    target = r2(p.offer)
    got = r2(sum(r.reduced for r in rows))
    adj = -1
    if p.offer > 0 and abs(target - got) >= 0.005:
        cands = [i for i, r in enumerate(rows) if not r.item.header and not r.item.special]
        if cands:
            adj = max(cands, key=lambda i: rows[i].reduced)
            rows[adj].adjusted = r2(target - got)
            rows[adj].reduced = r2(rows[adj].reduced + rows[adj].adjusted)
            if abs(rows[adj].adjusted) > max(1.0, 0.0001 * abs(target)):   # ร้อยละ 2 ตำแหน่ง: เศษ ≤ 0.005 % ของวงเงิน
                warn.append(f"ส่วนต่าง {rows[adj].adjusted:,.2f} บาท มากเกินกว่าเศษของร้อยละ 2 ตำแหน่ง — "
                            "ตรวจราคากลาง/Factor F ให้ตรงกับรายการ")
    for r in rows:
        if not r.item.header and r.item.qty:
            r.unit_price = round_down(r.reduced / r.item.qty)       # ราคาต่อหน่วย ตัดเศษ 2 ตำแหน่ง
    mid_total = sum(r.mid for r in rows)
    groups = []
    build = [r for r in rows if not r.item.header and not r.item.equip and not r.item.special]
    facs = sorted({round(r.factor, 6) for r in build}, key=lambda x: -sum(r.cost for r in build
                                                                       if round(r.factor, 6) == x))
    if len(facs) > 1:          # Factor F by part of the work (ทาง 1.3432 · ท่อเหลี่ยม 1.252): one row each
        kinds = [(f"งานก่อสร้าง (Factor F {fx:.4f})",
                  lambda it, fx=fx: not it.equip and not it.special and round(it.factor or f, 6) == fx, fx)
                 for fx in facs]
    else:
        kinds = [("งานก่อสร้าง", lambda it: not it.equip and not it.special, f)]
    for name, pick, fac in kinds + [("งานครุภัณฑ์จัดซื้อ", lambda it: it.equip and not it.special, VAT_FACTOR),
                                    ("ค่าใช้จ่ายพิเศษตามข้อกำหนด", lambda it: it.special, 1.0)]:
        sel = [r for r in rows if not r.item.header and pick(r.item)]
        groups.append((name, sum(r.cost for r in sel), fac, r2(sum(r.mid for r in sel)),
                       r2(r2(sum(r.mid for r in sel)) * up),       # ราคากลางของกลุ่ม × 1.05 (ว651 ตัวอย่างที่ 2)
                       r2(sum(r.reduced for r in sel))))
    mid_total = sum(r.mid for r in rows)
    mid_total = r2(mid_total)
    if p.mid_price and abs(mid_total - r2(p.mid_price)) > 1.0:
        warn.append(f"ราคากลางรวมรายการ {mid_total:,.2f} ไม่เท่ากับราคากลางที่กรอก {p.mid_price:,.2f}")
    if p.offer > p.mid_price > 0:
        warn.append("ราคาเสนอสูงกว่าราคากลาง — ดู ว651 ข้อ 1.2.4 (ต่อรองราคา หรือยกเลิกถ้าสูงกว่าวงเงิน)")
    if p.budget and p.offer > p.budget:
        warn.append("ราคาเสนอสูงกว่าวงเงินงบประมาณ — ว651 ข้อ (2.3) ให้ยกเลิกการจัดซื้อจัดจ้าง")
    return Result651(rows=rows, red=red, factor=f, uplift=up, groups=groups, mid_total=mid_total,
                     mid_up_total=r2(r2(mid_total) * up),
                     reduced_total=r2(sum(r.reduced for r in rows)), adjust_row=adj, warnings=warn)


def subtotals(rows, key) -> dict:
    """Header row index → sum of `key` over the lines under it (by the 1.2.3 numbering)."""
    out = {}
    for i, r in enumerate(rows):
        if not r.item.header:
            continue
        lvl, code, s = r.item.level, r.item.code, 0.0
        for r2_ in rows[i + 1:]:
            if code and r2_.item.code:                  # 2.3 is not under 2.2: the numbers say where a group ends
                if not r2_.item.code.startswith(code + "."):
                    break
            elif r2_.item.header and r2_.item.level <= lvl:
                break
            if not r2_.item.header:
                s += getattr(r2_, key)
        out[i] = s
    return out


# -- ว124 -----------------------------------------------------------------------------------------

def month_days(months: int, days: int) -> list:
    """Days in each month of the plan: 30 each, the last takes what is left."""
    months = max(1, int(months or 1))
    days = int(days or 30 * months)
    base = [30] * months
    base[-1] = max(1, days - 30 * (months - 1))
    return base


# ว124: ลำดับงานก่อสร้าง — ช่วงเวลาของแต่ละหมวดเป็นสัดส่วนของระยะเวลาทั้งสัญญา (เริ่ม, สิ้นสุด)
PHASES = (
    ("prep", "งานเตรียมการ", (0.0, 0.10),
     ("วางผัง", "สำรวจ", "ปรับพื้นที่", "รื้อ", "ถางป่า", "ขุดตอ", "เตรียมพื้นที่", "ป้ายโครงการ", "บ้านพักคนงาน",
      "สำนักงานสนาม", "ที่พักคนงาน")),
    ("found", "งานดินและฐานราก", (0.0, 0.30),
     ("ขุดดิน", "ฐานราก", "เสาเข็ม", "ตอม่อ", "ทรายรอง", "ทรายหยาบ", "คอนกรีตหยาบ", "ถมดิน", "ดินถม", "บดอัด",
      "ถมทราย", "คานคอดิน", "งานดิน")),
    ("struct", "งานโครงสร้าง", (0.10, 0.55),
     ("เสา", "คาน", "พื้น", "บันได", "โครงสร้าง", "คสล", "ค.ส.ล", "กันสาด", "แผ่นพื้น")),
    ("roof", "งานหลังคา", (0.35, 0.65),
     ("หลังคา", "จันทัน", "แป", "อะเส", "ครอบ", "เมทัลชีท", "รางน้ำ", "เชิงชาย", "ปั้นลม", "truss", "ทรัส")),
    ("wall", "งานผนัง", (0.35, 0.65), ("ก่อ", "อิฐ", "บล็อก", "ผนัง", "เอ็น", "ทับหลัง")),
    ("mep", "งานระบบ", (0.40, 0.90),
     ("ไฟฟ้า", "สายไฟ", "ปลั๊ก", "สวิตช์", "โคม", "หลอด", "ประปา", "สุขาภิบาล", "ท่อ", "pvc", "ระบบ", "มิเตอร์",
      "ปั๊ม", "ถังบำบัด", "บ่อเกรอะ", "บ่อซึม", "พัดลม", "ปรับอากาศ", "ดับเพลิง")),
    ("finish", "งานตกแต่ง", (0.55, 0.92),
     ("ฉาบ", "ฝ้า", "กระเบื้อง", "ปู", "ทาสี", "สี", "บัว", "ขัดมัน", "หินขัด", "แกรนิต", "ลามิเนต", "ยาแนว", "กันซึม")),
    ("door", "งานประตูหน้าต่างและสุขภัณฑ์", (0.70, 0.96),
     ("ประตู", "หน้าต่าง", "บานกระทุ้ง", "บานเลื่อน", "วงกบ", "ช่องแสง", "มุ้งลวด", "เหล็กดัด", "สุขภัณฑ์",
      "โถส้วม", "อ่างล้าง", "ก๊อก", "กระจก")),
)
EXTERNAL = ("ext", "งานภายนอก", (0.50, 0.96),
            ("รั้ว", "ถนน", "ลาน", "ทางเดิน", "รางระบาย", "ระบายน้ำ", "บ่อพัก", "คูระบาย", "ท่อระบาย", "ปลูก",
             "สนาม", "ไม้ประดับ", "ที่จอด", "เขื่อนกันดิน"))
HANDOVER = ("handover", "ป้าย ครุภัณฑ์ และส่งมอบงาน (เดือนสุดท้าย)", (1.0, 1.0),
            ("ป้าย", "ครุภัณฑ์", "ทำความสะอาด", "ส่งมอบ", "เก็บกวาด", "เฟอร์นิเจอร์", "โต๊ะ", "เก้าอี้",
             "ตู้เก็บเอกสาร", "อุปกรณ์สำนักงาน"))

# งานทาง สะพาน ท่อเหลี่ยม และชลประทาน: ลำดับก่อน–หลัง (คำที่เจาะจงกว่าอยู่ก่อน — ตัวแรกที่ตรงชนะ)
ROAD_PHASES = (
    # weep holes are cast in the wall they drain: with the wall's concrete, not before it
    ("r_weep", "รูระบายน้ำในผนัง (พร้อมงานคอนกรีตผนัง)", (0.15, 0.60), ("รูระบายน้ำ", "weephole", "weep")),
    # prime/tack coat goes on the finished base: «ไพรม์โค้ต (พื้นทางหินคลุก)» is not base course
    ("r_prime", "งานไพรม์โค้ตและแทคโค้ต", (0.60, 0.85), ("ไพรม์", "แทค", "prime", "tack")),
    # geotextile lies under the gabions and rock: with the earthwork
    # เขื่อนป้องกันตลิ่ง/กัดเซาะ: ขุด → ใยสังเคราะห์ + หินทิ้งรองฐาน → กล่องลวดตาข่ายทีละชั้น → ถมหลังกล่อง → พื้นทับหลัง
    ("r_geo", "แผ่นใยสังเคราะห์ (รองใต้กล่องลวดตาข่าย/หิน)", (0.05, 0.30),
     ("ใยสังเคราะห์", "geotextile", "geo-textile")),
    ("r_bed", "หินทิ้ง/วัสดุรองฐาน", (0.08, 0.35), ("รองฐาน", "หินทิ้งรอง", "bedding")),
    ("r_gabion", "งานกล่องลวดตาข่าย (Gabion/Mattress)", (0.20, 0.65), ("gabion", "mattress", "กล่องลวด")),
    ("r_backfill", "งานถมหลังกล่อง/หลังกำแพง", (0.50, 0.78), ("ถมข้างหลัง", "ถมหลัง", "backfill")),
    ("r_masonry", "งานหินก่อและฐานรับ (บนแนวกล่อง)", (0.45, 0.80), ("หินก่อ", "masonry")),
    # kerbs are cast on the base, before the asphalt («คันหิน … สำหรับถนนลาดยาง»)
    ("r_kerb", "งานคันหิน", (0.45, 0.75), ("คันหิน", "kerb", "curb")),
    ("r_prep", "งานเตรียมการ", (0.0, 0.08),
     ("ถางป่า", "ขุดตอ", "รื้อถอน", "รื้อย้าย", "เตรียมพื้นที่", "วางผัง", "สำรวจ", "clearing", "grubbing")),
    ("r_pile", "งานเสาเข็ม", (0.05, 0.25),
     ("เสาเข็ม", "สกัดหัวเข็ม", "pile")),
    ("r_sub", "งานโครงสร้างส่วนล่าง", (0.15, 0.45),
     ("ตอม่อ", "คานรัดหัว", "กำแพงกันดิน", "หูช้าง", "abutment", "pier", "ฐานราก")),
    ("r_super", "งานโครงสร้างส่วนบน", (0.35, 0.70),
     ("plankgirder", "girder", "คานสะพาน", "คานอัดแรง", "วางคาน", "ยางรอง", "พื้นสะพาน", "topping", "ทับหน้า",
      "แผ่นพื้นสำเร็จ")),
    ("r_rail", "งานราวสะพาน รอยต่อ และแผ่นพื้นต่อเชิงลาด", (0.60, 0.90),
     ("รอยต่อ", "expansion", "ราวสะพาน", "ราวกันตก", "approach", "เชิงลาด", "ท่อระบายน้ำสำเร็จ", "สะพาน")),
    ("r_earth", "งานดินและคันทาง", (0.05, 0.40),
     ("ตัดคันทาง", "ตัดดิน", "ขุดดิน", "ขุดลอก", "ถมคันทาง", "คันทาง", "วัสดุคัดเลือก", "หินผุ", "ดินถม", "ถมดิน",
      "บดอัด", "excavation", "embankment", "earthwork", "งานดิน", "ตักดิน", "ดินขุด")),
    ("r_drain", "งานระบายน้ำ ท่อ และดาดคอนกรีต", (0.15, 0.60),
     ("ท่อเหลี่ยม", "ท่อลอด", "ท่อ", "คูระบาย", "รางระบาย", "รางวี", "บ่อพัก", "ระบายน้ำ", "ดาด", "หินเรียง",
      "หินทิ้ง", "ฝาย", "ประตูระบายน้ำ", "อาคารบังคับน้ำ", "culvert", "drain")),
    ("r_subbase", "งานรองพื้นทาง", (0.30, 0.60),
     ("รองพื้นทาง", "subbase", "ลูกรัง", "รื้อชั้น", "ปรับปรุงชั้นทาง")),
    ("r_base", "งานพื้นทาง", (0.45, 0.75), ("พื้นทาง", "หินคลุก", "base")),
    ("r_surface", "งานผิวทาง", (0.65, 0.92),
     ("ไพรม์", "แทค", "prime", "tack", "แอสฟัลต์", "แอสฟัลท์", "asphalt", "ลาดยาง", "ผิวทาง", "ผิวจราจร",
      "ถนนคอนกรีต", "surface", "ไหล่ทาง", "ทางเท้า")),
    ("r_mark", "งานเครื่องหมายจราจรและอุปกรณ์ความปลอดภัย", (0.85, 1.0),
     ("ตีเส้น", "เครื่องหมายจราจร", "หลักนำทาง", "หลักกิโล", "การ์ดเรล", "guardrail", "แผ่นสะท้อน", "หมุดสะท้อน",
      "ราวเหล็ก", "สีจราจร")),
)
ROAD_TYPES = ("road", "irrigation")


def _words(s: str) -> str:
    # «ก่อสร้าง» is not masonry; «ป้ายโครงการ» / «ป้ายประชาสัมพันธ์โครงการ» is a site sign put up first
    return (_norm(s).replace("ก่อสร้าง", "").replace("ป้ายประชาสัมพันธ์โครงการ", "เตรียมพื้นที่")
            .replace("ป้ายโครงการ", "เตรียมพื้นที่"))


def _match(s: str, phase) -> bool:
    return any(w in s for w in phase[3])


def phase_of(path: list, road: bool = False):
    """(override phase or None, phase) for a line; `path` = its name then its headings, nearest
    first. In a building bill a heading wins over the line's own words (คอนกรีต under «ฐานราก» is
    foundation); in a road / bridge / irrigation bill the line's own words are the surer guide.
    The other kind's phases are tried after the ones of the bill's kind."""
    words = [_words(x) for x in path]
    order = words if road else words[1:] + words[:1]
    tables = (ROAD_PHASES, PHASES) if road else (PHASES, ROAD_PHASES)
    override = None
    if words and _match(words[0], HANDOVER):          # a sign/furniture LINE goes to the last month — not every
        override = HANDOVER                            # line under «งานป้ายเหล็กประชาสัมพันธ์» (its footings, posts…)
    for w in order:
        if override:
            break
        if not road and _match(w, EXTERNAL):
            override = EXTERNAL
            break
    base = None
    for table in tables:
        for w in order:
            base = next((ph for ph in table if _match(w, ph)), None)
            if base:
                break
        if base:
            break
    return override, base


def plan_phases(p: Project) -> list:
    """[(item, override, phase)] for the lines of the bill (a line nobody can place follows the one before)."""
    road = p.work_type in ROAD_TYPES
    out, stack, last = [], [], (None, (ROAD_PHASES[5] if road else PHASES[2]))
    for it in p.items:
        while stack and it.code and stack[-1].code and stack[-1].level >= it.level:
            stack.pop()
        if it.header:
            stack.append(it)
            continue
        path = [it.name] + [h.name for h in reversed(stack)]
        ov, base = phase_of(path, road)
        if base is None and ov is None:
            ov, base = last
        base = base or last[1]
        last = (ov, base)
        out.append((it, ov, base))
    return out


def _spread(lo: float, hi: float, months: int) -> list:
    """Per cent of a line in each month for the window [lo, hi] (in months)."""
    plan = [0.0] * months
    lo, hi = max(0.0, min(lo, months)), max(0.0, min(hi, months))
    if hi - lo < 1e-9:
        plan[min(months - 1, int(lo))] = 100.0
    else:
        for m in range(int(lo), min(months, int(math.ceil(hi - 1e-9)))):
            ov = min(hi, m + 1) - max(lo, m)
            if ov > 0:
                plan[m] = ov / (hi - lo) * 100.0
    plan = [round(x, 2) for x in plan]
    k = max(range(months), key=lambda m: plan[m])
    plan[k] = round(plan[k] + 100.0 - sum(plan), 2)            # each line sums to exactly 100
    return plan


def _s_time(c: float) -> float:
    """Time (0–1) when a share `c` of the work is done on a gentle S-curve: slower at the start
    and at the end, faster in the middle (S(x) = ½x + ½(3x² − 2x³))."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        x = (lo + hi) / 2
        if 0.5 * x + 0.5 * (3 * x * x - 2 * x ** 3) < c:
            lo = x
        else:
            hi = x
    return (lo + hi) / 2


def _is_slab(it) -> bool:
    w = _words(it.name)
    return ("ผิวทาง" in w or "pavement" in w) and ("คอนกรีต" in w or "concrete" in w) and not _is_under(it)


def _is_joint(it) -> bool:
    w = _words(it.name)
    return ("รอยต่อ" in w or "joint" in w) and "สะพาน" not in w and "bridge" not in w


def _is_under(it) -> bool:
    w = _words(it.name)
    return any(k in w for k in ("ทรายรองใต้ผิว", "รองใต้ผิวทาง", "sandcushion", "sand cushion", "controlpumping",
                                "control pumping"))


def _road_step(it, road: bool) -> float:
    """Order inside the paving stage of a road: the sand cushion under the slab first, the slab, its joints,
    then the shoulders beside it."""
    if not road:
        return 0.0
    w = _words(it.name)
    if _is_under(it):
        return -0.03
    if "ไหล่ทาง" in w or "shoulder" in w:
        return 0.03
    if _is_joint(it):
        return 0.04                       # after the slab in the list; given the slab's months below
    return 0.0


def auto_plan(p: Project, months: int) -> None:
    """แผนการทำงาน: every line in the order of construction, and work — so money — in every month.

    The lines are sorted by their phase (building: preparation, earthwork and foundations,
    structure, roof and walls, services, finishes, doors/windows and sanitary ware, external works;
    road/bridge/irrigation: preparation, earthwork, piles, substructure, drainage, subbase,
    superstructure, base, surface, railings, markings), then laid one after another along the
    whole contract time by their value, on an S-curve. Each line lasts at least a sixth of the
    contract (a month or more) so neighbouring work overlaps as on site. Signs, equipment
    (ครุภัณฑ์) and handing over fall in the last month; ค่าใช้จ่ายพิเศษ runs evenly through every
    month. The owner edits the per-cent afterwards."""
    months = max(1, int(months))
    res = compute_651(p)
    value = {id(r.item): r.reduced for r in res.rows}
    phases = plan_phases(p)
    road = p.work_type in ROAD_TYPES
    work, order = [], {id(it): k for k, it in enumerate(p.items)}
    for it, ov, base in phases:
        if it.special:                    # ค่าใช้จ่ายพิเศษ: through the whole contract
            it.plan = _spread(0.0, float(months), months)
        elif ov is HANDOVER and months > 1:
            it.plan = [0.0] * (months - 1) + [100.0]
        else:
            a, b = (EXTERNAL[2] if ov is EXTERNAL else base[2])
            work.append(((a + b) / 2 + _road_step(it, road), order[id(it)], it))
    work.sort(key=lambda w: (w[0], w[1]))
    vals = [max(0.0, value.get(id(it), 0.0)) for _r, _o, it in work]
    total = sum(vals)
    if total <= 0:
        vals, total = [1.0] * len(vals), float(len(vals) or 1)
    dmin = min(float(months), max(1.0, months / 6.0))
    acc = 0.0
    for (_r, _o, it), v in zip(work, vals):
        c0, c1 = acc / total, (acc + v) / total
        acc += v
        lo, hi = _s_time(c0) * months, _s_time(c1) * months
        if hi - lo < dmin:
            mid = (lo + hi) / 2
            lo = min(max(0.0, mid - dmin / 2), months - dmin)
            hi = lo + dmin
        it.plan = _spread(lo, hi, months)
    if road:                              # รอยต่อของผิวคอนกรีต: ตัด/ยาแนวพร้อมเทผิวทาง — the same months as the slab
        slab = None
        for _r, _o, it in work:
            if _is_slab(it):
                slab = it
            elif slab is not None and _is_joint(it):
                it.plan = list(slab.plan)
    p.months = months
    if not p.days:
        p.days = 30 * months


@dataclass
class Plan124:
    months: int
    days: list
    lines: list                    # [(item, amount, pct of project, [pct per month])]
    money: list
    acc_money: list
    pct_plan: list
    acc_plan: list
    total: float
    bad_lines: list                # lines whose months do not add to 100
    checks: list                   # [(text, month index, planned acc %, required %)]
    actual: list = field(default_factory=list)       # % ACTUAL per month (None = not yet)
    acc_actual: list = field(default_factory=list)
    diff: list = field(default_factory=list)         # % ACC ACTUAL − % ACC PLAN
    labels: list = field(default_factory=list)       # calendar month of each plan month
    forecast: list = field(default_factory=list)     # % ACC ACTUAL as entered, then on to 100 % by the plan
    last_actual: int = -1                            # index of the last month with an actual


def compute_124(p: Project) -> Plan124:
    months = max(1, int(p.months or 1))
    res = compute_651(p)
    lines, bad = [], []
    total = sum(r.reduced for r in res.rows if not r.item.header) or 0.0
    for r in res.rows:
        if r.item.header:
            continue
        plan = list(r.item.plan or [])[:months] + [0.0] * max(0, months - len(r.item.plan or []))
        if abs(sum(plan) - 100.0) > 0.05:
            bad.append(r.item)
        lines.append((r.item, r.reduced, r.reduced * 100.0 / total if total else 0.0, plan))
    money = [sum(a * pl[m] / 100.0 for _i, a, _p, pl in lines) for m in range(months)]
    acc, s = [], 0.0
    for m in money:
        s += m
        acc.append(s)
    pct = [m * 100.0 / total if total else 0.0 for m in money]
    accp = [a * 100.0 / total if total else 0.0 for a in acc]
    days = month_days(months, p.days)
    checks = []
    cum = [sum(days[:i + 1]) for i in range(months)]
    tot_days = cum[-1]
    for frac, need, words in CHECKPOINTS:
        day = frac * tot_days
        k = next((i for i, c in enumerate(cum) if c >= day - 1e-9), months - 1)
        checks.append((words, k, accp[k], need))
    act = [(p.actual[m] if m < len(p.actual) else None) for m in range(months)]
    acc_act, diff, s_ = [], [], 0.0
    for m, v in enumerate(act):
        if v is None:
            acc_act.append(None)
            diff.append(None)
        else:
            s_ += v
            acc_act.append(s_)
            diff.append(s_ - accp[m])
    # the second line of the chart: the work done so far, then the rest finished as planned
    last = max((m for m, v in enumerate(act) if v is not None), default=-1)
    fc = list(accp)
    if last >= 0:
        done, planned = acc_act[last], accp[last]
        left, plan_left = 100.0 - done, 100.0 - planned
        run = done
        fc = [acc_act[m] if acc_act[m] is not None else None for m in range(last + 1)]
        rest = months - last - 1
        for m in range(last + 1, months):
            share = pct[m] / plan_left if plan_left > 1e-9 else 1.0 / rest
            run += left * share
            fc.append(run)
        for m in range(last + 1):                   # a month left blank inside the entered ones
            if fc[m] is None:
                fc[m] = fc[m - 1] if m else 0.0
    return Plan124(months=months, days=days, lines=lines, money=money, acc_money=acc, pct_plan=pct,
                   acc_plan=accp, total=total, bad_lines=bad, checks=checks, actual=act, acc_actual=acc_act,
                   diff=diff, labels=month_labels(p.start, months), forecast=fc, last_actual=last)


# -- ว78 ------------------------------------------------------------------------------------------

STEEL_WORDS = ("เหล็ก", "ลวดผูก", "wiremesh", "wiremash", "สแตนเลส", "stainless", "plate", "โบลท์", "โบล์ท",
               "bolt", "สลักเกลียว", "rb", "db", "sr24", "sd40", "sd30", "wf", "ท่อเหล็ก", "kg/m")
NOT_STEEL_WORDS = ("ทาสี", "ค่าแรง", "สีกันสนิม", "สีน้ำมัน", "เคลือบสังกะสีด้านหน้า", "ติดสติ๊กเกอร์", "ตาข่าย",
                   "ป้ายชื่อ", "ประตู", "หน้าต่าง", "ข้อต่อ",
                   # reinforced concrete is a material (ภาคผนวก 1), not steel
                   "คอนกรีตเสริมเหล็ก", "คสล", "ค.ส.ล", "rcpipe", "r.c.pipe", "ท่อคอนกรีต", "ท่อกลม",
                   "ท่อเหลี่ยม", "ท่อลอด", "เสาเข็ม", "ตะแกรงเหล็กกันสวะ")
MESH_RE = re.compile(r"(?:Ø|ø|ศก\.?|dia\.?)\s*(\d+(?:\.\d+)?)\s*(?:มม|mm)\.?\s*@\s*(\d+(?:\.\d+)?)\s*(ม|m|ซม|cm)",
                     re.I)
REBAR_RE = re.compile(r"\b(?:RB|DB)\s*\.?\s*(\d{1,2})\b", re.I)
KG_M_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:kg|กก\.?)\s*/\s*(?:m|ม)\b\.?", re.I)
KG_PIECE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:kg|กก\.?)\s*/\s*(?:ผ|แผ่น|ตัว|ชิ้น|ท่อน|อัน)", re.I)
LENGTH_RE = re.compile(r"ยาว\s*(\d+(?:\.\d+)?)\s*(?:ม\.|เมตร|m\b)", re.I)
PLATE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)\s*(?:มม|mm)", re.I)
BOLT_RE = re.compile(r"(?:ศก\.?|Ø|ø|dia\.?)\s*(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)\s*(?:มม|mm)", re.I)


# รอยต่อผิวทางคอนกรีต: เหล็กเดือย/เหล็กยึด ต่อความยาวรอยต่อ 1 เมตร — (ชนิด, Ø มม., ยาว ม., ระยะห่าง ม.)
# ค่าเริ่มต้นตามแบบมาตรฐานถนน คสล. หนา 0.15 ม. (แก้ได้ในโปรแกรม: ช่อง กก./หน่วย ของรายการ ใน ว78)
JOINT_BARS = {
    "expansion": ("RB", 19, 0.50, 0.30, "รอยต่อเผื่อขยาย: เหล็กเดือย"),
    "contraction": ("RB", 19, 0.50, 0.30, "รอยต่อเผื่อหด: เหล็กเดือย"),
    "longitudinal": ("DB", 12, 0.50, 0.75, "รอยต่อตามยาว: เหล็กยึด"),
}


def joint_kind(it: Item) -> str:
    """«expansion» / «contraction» / «longitudinal» for a joint of a concrete road slab, else ""."""
    s = _norm(it.name).lower()
    if "รอยต่อ" not in s and "joint" not in s or any(w in s for w in ("สะพาน", "bridge", "ยาง", "sealant", "แผ่นยาง")):
        return ""
    if "ตามยาว" in s or "longitudinal" in s:
        return "longitudinal"
    if "เผื่อขยาย" in s or "expansion" in s:
        return "expansion"
    if "เผื่อหด" in s or "contraction" in s or "dummy" in s:
        return "contraction"
    return ""


def joint_kg_per_m(kind: str):
    """(kg of steel in one metre of the joint, the bars it counts) from JOINT_BARS."""
    if kind not in JOINT_BARS:
        return None, ""
    t, d, length, step, what = JOINT_BARS[kind]
    kg = math.pi * (d / 1000.0) ** 2 / 4.0 * STEEL_DENSITY * length / step
    return kg, f"{what} {t} {d} มม. ยาว {length:.2f} ม. @ {step:.2f} ม. = {kg:.3f} กก./ม."


def steel_guess(it: Item) -> bool:
    if it.header or it.special:
        return False
    if joint_kind(it) and _norm(it.unit) in ("เมตร", "ม.", "ม", "m"):
        return True                                 # เหล็กเดือย/เหล็กยึดในรอยต่อผิวคอนกรีต: ภาคผนวก 2
    s = _norm(it.name)
    if any(w in s for w in NOT_STEEL_WORDS):
        return False
    return any(w in s for w in STEEL_WORDS) or bool(REBAR_RE.search(it.name))


def wrong_steel_unit(it: Item) -> bool:
    """A rebar line (RB/DB) whose unit is a volume or area: the bill's unit is most likely a typo for กก."""
    return bool(REBAR_RE.search(it.name)) and _norm(it.unit) in ("ลบ.ม.", "ลบ.ม", "ตร.ม.", "ตร.ม", "m3", "m2")


# เหล็กฉาก (มอก. 1227): กก./ม. ตามตาราง; ขนาดอื่นคิดจากหน้าตัด (ขา a + ขา b − t) × t × 7850
ANGLE_KG_M = {(25, 3): 1.12, (30, 3): 1.36, (40, 3): 1.83, (40, 5): 2.95, (45, 4): 2.74, (50, 4): 3.06, (50, 5): 3.77,
              (50, 6): 4.43, (60, 5): 4.55, (65, 6): 5.91, (75, 6): 6.85, (75, 9): 9.96, (90, 7): 9.59, (90, 10): 13.3,
              (100, 7): 10.7, (100, 10): 14.9}
# ท่อเหล็กอาบสังกะสี (มอก. 276 ชั้นคุณภาพ 2): กก./ม. ตามขนาดระบุ (นิ้ว)
GSP_KG_M = {0.5: 1.21, 0.75: 1.56, 1.0: 2.41, 1.25: 3.10, 1.5: 3.57, 2.0: 5.03, 2.5: 6.43, 3.0: 8.37, 4.0: 12.2}
ANGLE_RE = re.compile(r"เหล็กฉาก.*?(\d{2,3})\s*[xX×]\s*(\d{2,3})\s*(?:มม\.?|mm)?.*?หนา\s*(\d+(?:\.\d+)?)\s*มม", re.I)
PIPE_RE = re.compile(r"ท่อเหล็ก.*?(?:อาบสังกะสี|GSP|ประปา).*?(?:ศก\.?|Ø|ขนาด)\s*(\d+(?:\s+\d/\d|\.\d+)?|\d/\d)\s*(?:นิ้ว|\")", re.I)


def _inch(t: str) -> float:
    t = t.strip()
    if " " in t:
        a, b = t.split()
        n, d = b.split("/")
        return float(a) + float(n) / float(d)
    if "/" in t:
        n, d = t.split("/")
        return float(n) / float(d)
    return float(t)


def section_kg_m(name: str):
    """(กก./ม., ที่มา) of an angle or a galvanised pipe named by its size, else (None, "")."""
    m = ANGLE_RE.search(name)
    if m:
        a, b, t = float(m.group(1)), float(m.group(2)), float(m.group(3))
        kg = ANGLE_KG_M.get((int(a), int(round(t)))) if a == b else None
        if kg is None:
            kg = (a + b - t) * t * STEEL_DENSITY / 1e6
            return kg, f"เหล็กฉาก {a:g}x{b:g}x{t:g} มม. (ขา a + ขา b − t) × t × 7850 = {kg:.2f} กก./ม."
        return kg, f"เหล็กฉาก {a:g}x{b:g}x{t:g} มม. ตามตาราง มอก. 1227 = {kg:.2f} กก./ม."
    m = PIPE_RE.search(name)
    if m:
        try:
            d = _inch(m.group(1))
        except (ValueError, ZeroDivisionError):
            return None, ""
        kg = GSP_KG_M.get(d)
        if kg:
            return kg, f"ท่อเหล็กอาบสังกะสี {m.group(1).strip()} นิ้ว มอก. 276 ชั้นคุณภาพ 2 = {kg:.2f} กก./ม."
    return None, ""


def kg_per_unit(it: Item):
    """Kilograms in one unit of the line, or None when the name does not say."""
    if it.kg_per_unit:
        return it.kg_per_unit
    u = _norm(it.unit)
    if u in ("กก.", "กก", "kg", "กิโลกรัม"):
        return 1.0
    if u in ("ตัน", "ton", "t"):
        return 1000.0
    name = it.name
    m = KG_PIECE_RE.search(name)
    if m:
        return float(m.group(1))
    m = KG_M_RE.search(name)
    if m:
        per_m = float(m.group(1))
        if u in ("ม.", "ม", "เมตร", "m"):
            return per_m
        if u in ("ท่อน", "เส้น"):
            lm = LENGTH_RE.search(name)
            return per_m * (float(lm.group(1)) if lm else DEFAULT_BAR_LENGTH)
    per_m, _how = section_kg_m(name)                 # เหล็กฉาก / ท่อเหล็กอาบสังกะสี ตามขนาดในชื่อ
    if per_m:
        if u in ("ม.", "ม", "เมตร", "m"):
            return per_m
        if u in ("ท่อน", "เส้น"):
            lm = LENGTH_RE.search(name)
            return per_m * (float(lm.group(1)) if lm else DEFAULT_BAR_LENGTH)
    kind = joint_kind(it)
    if kind and u in ("ม.", "ม", "เมตร", "m") and not REBAR_RE.search(name):
        return joint_kg_per_m(kind)[0]
    m = REBAR_RE.search(name)
    if m and u in ("ม.", "ม", "เมตร", "m"):    # เหล็กเส้นคิดเป็นเมตร (เหล็กเดือย/รอยต่อ): π/4·d²·7850 = 0.00617 d² กก./ม.
        d = float(m.group(1)) / 1000.0
        return math.pi * d * d / 4.0 * STEEL_DENSITY
    if u in ("ตร.ม.", "ตร.ม", "ตารางเมตร", "m2") and ("mesh" in name.lower() or "mash" in name.lower()
                                                     or "ตะแกรง" in name):
        m = MESH_RE.search(name)
        if m:                                  # two layers of wire each way: 2 × (1/s) m of wire per m²
            d = float(m.group(1)) / 1000.0
            sp = float(m.group(2)) / (100.0 if m.group(3).lower() in ("ซม", "cm") else 1.0)
            return 2.0 / sp * math.pi * d * d / 4.0 * STEEL_DENSITY
    if u in ("แผ่น", "เเผ่น", "ชิ้น"):
        m = PLATE_RE.search(name)
        if m:
            a, b, t = (float(x) / 1000.0 for x in m.groups())
            return a * b * t * STEEL_DENSITY
    if u in ("ตัว", "ชุด", "อัน"):
        m = BOLT_RE.search(name)
        if m:
            d, L = float(m.group(1)) / 1000.0, float(m.group(2)) / 1000.0
            return math.pi * d * d / 4.0 * L * STEEL_DENSITY
    return None


@dataclass
class Plan78:
    materials: list                # [(item, amount, domestic %)]  ภาคผนวก 1
    mat_total: float
    mat_domestic: float
    mat_pct: float
    steel: list                    # [(item, tonnes or None, domestic %)]  ภาคผนวก 2
    steel_t: float
    steel_dom_t: float
    steel_pct: float
    steel_value: float
    missing_weight: list           # steel-named lines with no weight: listed as materials (ภาคผนวก 1)
    exempt: str                    # why no plan is needed, or ""

    @property
    def mat_ok(self) -> bool:
        return self.mat_pct >= DOMESTIC_MIN - 1e-9

    @property
    def steel_ok(self) -> bool:
        return not self.steel or self.steel_pct >= STEEL_MIN - 1e-9


def compute_78(p: Project) -> Plan78:
    res = compute_651(p)
    mats, steel, missing = [], [], []
    for r in res.rows:
        it = r.item
        if it.header or it.special:
            continue
        k = kg_per_unit(it) if it.is_steel else None
        if it.is_steel and k is not None:
            steel.append((it, it.qty * k / 1000.0, it.domestic, r.reduced))
        else:                                   # ภาคผนวก 2 is steel whose weight is known; the rest are materials
            if it.is_steel:
                missing.append(it)
            mats.append((it, r.reduced, it.domestic))
    mt = sum(a for _i, a, _d in mats)
    md = sum(a * d / 100.0 for _i, a, d in mats)
    st = sum(t for _i, t, _d, _v in steel if t)
    sd = sum(t * d / 100.0 for _i, t, d, _v in steel if t)
    exempt = ""
    if p.days and p.days <= EXEMPT_DAYS:
        exempt = f"สัญญามีระยะเวลา {p.days} วัน (ไม่เกิน {EXEMPT_DAYS} วัน) — ไม่ต้องจัดทำแผนตาม ว78"
    elif p.offer and p.offer <= EXEMPT_AMOUNT:
        exempt = f"วงเงินจ้าง {p.offer:,.2f} บาท (ไม่เกิน 500,000 บาท) — ไม่ต้องจัดทำแผนตาม ว78"
    return Plan78(materials=[(i, a, d) for i, a, d in mats], mat_total=mt, mat_domestic=md,
                  mat_pct=md * 100.0 / mt if mt else 0.0,
                  steel=[(i, t, d) for i, t, d, _v in steel], steel_t=st, steel_dom_t=sd,
                  steel_pct=sd * 100.0 / st if st else 0.0,
                  steel_value=sum(v for _i, _t, _d, v in steel), missing_weight=missing, exempt=exempt)
