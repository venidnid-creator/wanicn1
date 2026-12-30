# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""รูปเล่มรายการคำนวณโครงสร้าง: the calculation booklet on A4 landscape
sheets, the way Thai engineers hand it in with a permit:

1. a cover (project, owner, place),
2. the design basis (materials, allowable stresses, live loads by use,
   wind by height and terrain, the strength-reduction factors),
3. a page per beam line: its load, shear and moment diagrams and a table
   per span (moments at the ends and mid-span, the capacity, the steel
   needed and used, where the moment changes sign, the shear at d from
   the support, Vc, the stirrups and Vs),
4. the columns as cards floor by floor (load, bars, ties, Pg, capacity),
5. the footings, the roof members and the summary,

each page framed, titled, numbered and signed by the person who made it."""
from __future__ import annotations

import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QPolygonF

from core import wanic_calc as C
from core import wanic_rc as R


def _sp(s):
    """A spacing as the calc book writes it (wanic_rc.spacing)."""
    from core import wanic_rc
    return wanic_rc.spacing(s)

BLUE = QColor("#1D4ED8")
RED = QColor("#DC2626")
GREEN = QColor("#16A34A")
ORANGE = QColor("#B45309")
INK = QColor("#111827")

#: Steel's allowable tensile stress in WSD (ksc), by bar.
FS = {"RB": 1200.0, "DB": 2000.0}      # ประกาศ มท. 2567 (DB fy ≥ 4,000; below it 0.5fy ≤ 1,500)


def latin_digits(f):
    """0-9 stay 0-9 beside Thai words: some Thai fonts (the bold of TH Sarabun on
    Windows) swap them for ๐-๙ through their Thai-language glyph features
    (owner, 27 Nov: «๔๕๗.๑ ตัน» in the Checkload heading)."""
    for tag, on in (("locl", 0), ("calt", 0), ("liga", 0), ("lnum", 1)):
        try:
            f.setFeature(QFont.Tag(tag), on)
        except Exception:                             # noqa: BLE001 — an older Qt
            pass
    return f


THAI_FAMILIES = ("TH Sarabun New", "TH SarabunPSK", "Laksaman", "Tahoma", "Leelawadee UI")
_THAI = []


def thai_family():
    """The first of THAI_FAMILIES this machine has, picked by name. A list given to setFamilies fell through to
    Cambria on the Windows runner (24 Dec, run 51504873663: Tahoma and Leelawadee UI installed) — Thai then went
    into the PDF as outlines with no text, wider than measured. None → Qt's own choice."""
    if not _THAI:
        from PySide6.QtGui import QFontDatabase
        have = set(QFontDatabase.families())
        _THAI.append(next((f for f in THAI_FAMILIES if f in have), None))
    return _THAI[0]


def set_thai(f):
    """Put the Thai family picked by thai_family() on f (every drawing view uses this, not its own list)."""
    fam = thai_family()
    if fam:
        f.setFamily(fam)
    else:
        f.setFamilies(list(THAI_FAMILIES))
    return f


def _font(px, bold=False):
    f = set_thai(QFont())
    f.setPixelSize(int(px))
    f.setBold(bold)
    return latin_digits(f)


class Book:
    """Pages on an A4 landscape PDF. The layout is drawn in the units of a
    404 mm wide sheet and scales to the paper (``mm`` = page width / 404)."""

    def __init__(self, path, info: dict):
        self.w = QPdfWriter(str(path))
        self.w.setResolution(200)
        self.w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape,
                                         QMarginsF(6, 6, 6, 6), QPageLayout.Millimeter))
        self.p = QPainter(self.w)
        self.W, self.H = self.w.width(), self.w.height()
        self.mm = self.W / 404.0
        self.info = info
        self.first = True
        self.n = 0
        self.signed = False

    def page(self, title: str, tag: str, sign: bool = True):
        if not self.first:
            self.w.newPage()
        self.first = False
        self.n += 1
        p, mm = self.p, self.mm
        p.setPen(QPen(INK, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0, 0, self.W, self.H))
        if tag == "cover":                           # the cover's banner takes the head (no hidden header under it)
            self.signed = False
            return
        # the project's name stops short of «Owner» (review 23 Dec: a long name ran over it on every page)
        prj = f"Project : {self.info.get('project', '')}"
        self.text(14, 6, 133, 12, prj, self.fit(prj, 133, 9.0, 0.55), INK)
        p.drawText(QRectF(8 * mm, 17 * mm, 250 * mm, 12 * mm), Qt.AlignLeft | Qt.AlignVCenter,
                   f"รายการคำนวณ : {title}")
        # the job and the designer on every page, the way a permit book carries them
        # (ตรวจรายการคำนวณตัวอย่าง 9 Dec: Owner · Location · Engineer · Tel. on each sheet)
        i = self.info
        own = f"Owner : {i.get('owner', '') or '-'}   Location : {i.get('place', '') or '-'}"
        eng = (f"Engineer : {i.get('engineer', '')}" + (f" ({i['license_no']})" if i.get("license_no") else "")
               + f"   Tel. : {i.get('phone', '') or '-'}")
        self.text(150, 6, 122, 12, own, self.fit(own, 122, 7.0), INK)
        self.text(self.W / mm - 140, 17, 132, 12, eng, self.fit(eng, 132, 7.0), INK, Qt.AlignRight | Qt.AlignVCenter)
        p.setFont(_font(9 * mm))
        p.setPen(INK)
        p.drawText(QRectF(self.W - 130 * mm, 6 * mm, 122 * mm, 12 * mm), Qt.AlignRight | Qt.AlignVCenter,
                   f"Page : {tag}  ({self.n})")
        self.signed = bool(sign)
        if sign:
            self.sign()

    def sign(self):
        p, mm = self.p, self.mm
        p.setFont(_font(8 * mm))
        p.setPen(INK)
        who = self.info.get("engineer", "")
        qual = self.info.get("qualification", "")
        p.drawText(QRectF(self.W - 120 * mm, self.H - 34 * mm, 110 * mm, 12 * mm), Qt.AlignLeft, who)
        p.drawText(QRectF(self.W - 120 * mm, self.H - 22 * mm, 110 * mm, 12 * mm), Qt.AlignLeft, qual)

    def sign_box(self):
        """(x0, y0) in sheet mm where the signature block starts — nothing else is written right of x0
        below y0 (owner, 16 Dec «ขยับตัวหนังสือ ตัวอักษร ไม่ให้ทับกัน»: footnotes ran over the name)."""
        return self.W / self.mm - 122.0, self.H / self.mm - 36.0

    def text(self, x, y, w, h, t, px=6.0, color=INK, align=Qt.AlignLeft | Qt.AlignVCenter, bold=False):
        mm = self.mm
        sx0, sy0 = self.sign_box()
        if self.signed and y + h > sy0 and x < sx0 and x + w > sx0 and t:
            w = sx0 - 2.0 - x                            # stop short of the signature, smaller if need be
            px = self.fit(t, w, px, bold=bold)
        elif t and "\n" not in t:
            # one line never runs past its box (review 23 Dec: 35 pages lost the end of a line at the frame)
            px = self.fit(t, w, px, 0.6, bold=bold)
        self.p.setFont(_font(px * mm, bold))
        self.p.setPen(color)
        self.p.drawText(QRectF(x * mm, y * mm, w * mm, h * mm), int(align), t)

    def table(self, x, y, widths, rows, h=7.0, left=False):
        """Rows of cells (mm); a cell may be (text, QColor)."""
        mm, p = self.mm, self.p
        for r, row in enumerate(rows):
            cx = x
            for c, (wd, cell) in enumerate(zip(widths, row)):
                col = INK
                if isinstance(cell, tuple):
                    cell, col = cell
                p.setPen(QPen(INK, 1))
                p.drawRect(QRectF(cx * mm, (y + r * h) * mm, wd * mm, h * mm))
                al = Qt.AlignRight | Qt.AlignVCenter if (c and not left) else Qt.AlignLeft | Qt.AlignVCenter
                t = str(cell)
                two = self._split2(t, wd - 2, 5.2)
                if two:
                    # too long for one line even when small (a wider font, e.g. on Windows): two lines at « · »
                    for k_, part in enumerate(two):
                        self.text(cx + 1, y + r * h + k_ * h / 2, wd - 2, h / 2, part,
                                  self.fit(part, wd - 2, min(5.2, h / 2 / 1.35), 0.3), col, al)
                else:
                    self.text(cx + 1, y + r * h, wd - 2, h, t, self.fit(t, wd - 2, 5.2), col, al)
                cx += wd
        return y + len(rows) * h

    def _split2(self, t: str, w: float, px: float, least: float = 0.6):
        """(first, second) halves at the « · » nearest the middle when ``t`` would need to shrink below
        ``least`` of ``px`` to fit ``w`` on one line — at a space when there is no « · » (a long formula: the
        rafter seat's uplift ran over the next cell in Tahoma, 24 Dec); None when one line is fine."""
        from PySide6.QtGui import QFontMetricsF
        sep = " · " if " · " in t else " "
        if sep not in t.strip():
            return None
        # measured at the smallest size one line may take (whole, hinted pixels — not in proportion)
        if QFontMetricsF(_font(px * least * self.mm)).horizontalAdvance(t) <= w * self.mm * 0.95:
            return None
        parts = t.split(sep)
        best = min(range(1, len(parts)), key=lambda i: abs(len(sep.join(parts[:i])) - len(t) / 2))
        return sep.join(parts[:best]), sep.join(parts[best:])

    def wrap(self, t: str, w: float, px: float, bold: bool = False) -> list:
        """``t`` broken into lines no wider than ``w`` (sheet mm) at « · » or spaces — measured in the
        weight it is drawn in (bold is wider: the trace's column lines ran past the frame, 23 Dec)."""
        from PySide6.QtGui import QFontMetricsF
        fm = QFontMetricsF(_font(px * self.mm, bold))
        room = w * self.mm * 0.96
        out, cur = [], ""
        for tok in t.replace(" · ", " ·\x00").split("\x00"):
            for word in tok.split(" "):
                cand = (cur + " " + word) if cur else word
                if cur and fm.horizontalAdvance(cand) > room:
                    out.append(cur)
                    cur = word
                else:
                    cur = cand
        if cur:
            out.append(cur)
        return out

    def fit(self, t: str, w: float, px: float, least: float = 0.45, bold: bool = False) -> float:
        """The text size that keeps ``t`` inside a cell ``w`` wide — never over the next cell
        (down to ``least`` of ``px``)."""
        from PySide6.QtGui import QFontMetricsF
        need = QFontMetricsF(_font(px * self.mm, bold)).horizontalAdvance(t)
        room = w * self.mm
        if need <= room or need <= 0:
            return px
        out = max(px * least, px * room / need * 0.98)
        # the font is set in whole pixels and hinted (wider than in proportion at small sizes on Windows, 17 Dec
        # run 50008747989): measured again at the size it is drawn, smaller until it fits
        for _k in range(12):
            if out <= px * least or QFontMetricsF(_font(out * self.mm, bold)).horizontalAdvance(t) <= room * 0.95:
                break
            out = max(px * least, out * 0.94)
        return out

    def plain(self, x, y, w, lines, ok=True, px=5.3) -> float:
        """«อธิบายง่าย»: a tinted box with the load that acts and the load
        it can take, in plain words — green when it passes, red when not.
        ``lines`` is a string or a list of them; returns the y below it."""
        if isinstance(lines, str):
            lines = [lines]
        lines = [t for t in lines if t]
        if not lines:
            return y
        given = list(lines)
        mm, p = self.mm, self.p
        # wrap at « · » where a line is wider than the box
        from PySide6.QtGui import QFontMetricsF
        fm = QFontMetricsF(_font(px * mm))
        room = (w - 3) * mm
        wrapped = []
        for t in lines:
            lead = t[:len(t) - len(t.lstrip())]
            parts = t.strip().split(" · ")
            cur = ""
            for part in parts:
                cand = part if not cur else cur + " · " + part
                if cur and fm.horizontalAdvance(lead + cand) > room:
                    wrapped.append(lead + cur)
                    cur, lead = part, lead or "   "
                else:
                    cur = cand
            wrapped.append(lead + cur)
        # a piece still wider than the box (no « · » in it) breaks at its spaces — never past the box edge
        lines = []
        for t in wrapped:
            if fm.horizontalAdvance(t) <= room:
                lines.append(t)
                continue
            lead = t[:len(t) - len(t.lstrip())]
            for j_, ln in enumerate(self.wrap(t.strip(), w - 3 - len(lead) * 0.8, px)):
                lines.append(lead + ("   " if j_ else "") + ln)
        lh = px * 1.25
        h = lh * len(lines) + 2.4
        if getattr(self, "signed", False) and px > 3.4:
            sx, sy = self.sign_box()
            if x + w > sx and y + h > sy - 1.0:       # never into the signature: smaller type (16 Dec)
                return self.plain(x, y, w, given, ok, px * 0.92)
        p.setPen(QPen(GREEN if ok else RED, 1))
        p.setBrush(QColor("#ECFDF5") if ok else QColor("#FEF2F2"))
        p.drawRoundedRect(QRectF(x * mm, y * mm, w * mm, h * mm), 1.6 * mm, 1.6 * mm)
        p.setBrush(Qt.NoBrush)
        for k, t in enumerate(lines):
            self.text(x + 1.5, y + 1.2 + k * lh, w - 3, lh, t, px, QColor("#065F46") if ok else RED)
        return y + h

    def close(self):
        self.p.end()


# ---- the pages ---------------------------------------------------------------------------

#: the chapters of the book, roof to piles (the order of the pages)
def chapters(n: int = 2, piles: bool = True, carport: bool = True, dome: bool = False, boxing: bool = False) -> tuple:
    """The chapters of the book in the order the load goes down (owner, 16 Dec «จัดเรียงหน้ารายงานใหม่ ให้เรียง
    เริ่มต้นตั้งแต่หลังคา ถึงฐานราก … ผู้ใช้ได้ไล่น้ำหนักได้ง่าย»): the roof, the roof beams and the top columns,
    then each floor — its slabs and stairs, its beams, the columns under it — the ground beams and the stumps,
    the footings, the piles."""
    n = max(int(n or 1), 1)
    out = [("plans", "0", "แปลนประกอบรายการคำนวณ (พื้น คาน เสา ฐานราก) · งานวิศวกรรมควบคุม", "Plans"),
           ("trace", "1", "เส้นทางถ่ายน้ำหนักทีละจุด (หลังคา → เสาเข็ม)", "Trace"),
           ("roof", "2", "โครงหลังคา", "Roof"),
           (f"lv{n}", "3", f"คานหลังคา → เสาชั้น {n}", "Roof beam")]
    k = 4
    for lv in range(n - 1, 0, -1):
        out.append((f"lv{lv}", str(k), f"ชั้น {lv + 1}: พื้น บันได คาน → เสาชั้น {lv}", f"Floor {lv + 1}"))
        k += 1
    out.append(("lv0", str(k), "ชั้น 1: พื้นชั้นล่าง คานคอดิน → ตอม่อ", "Ground"))
    k += 1
    for key, th, en in (("footing", "ฐานราก", "Footing"), ("pile", "เสาเข็ม", "Pile"),
                        ("lateral", "แรงด้านข้าง (แผ่นดินไหว / ลม)", "Lateral"),
                        ("carport", "โรงจอดรถ (แยกจากตัวอาคาร)", "Car port"),
                        ("dome", "อาคารโครงถักโค้ง (โดมคลุมสนาม / ค่ายมวย)", "Arch truss"),
                        ("boxing", "ค่ายมวย (โครงข้อแข็งเหล็ก)", "Boxing gym"),
                        ("summary", "สรุปผลการตรวจสอบ", "Summary")):
        if (key == "pile" and not piles) or (key == "carport" and not carport) or (key == "dome" and not dome) or \
                (key == "boxing" and not boxing):
            continue                                  # a chapter the job has not (review 23 Dec)
        out.append((key, str(k), th, en))
        k += 1
    return tuple(out)


#: the chapters of a two-storey house (the old name; the book uses ``chapters(n)``)
CHAPTERS = chapters(2)


def _steel_sketch(bk: Book, x, y, w, h, arch=False):
    """The cover's picture for a steel building on its own (ค่ายมวย / โดม, review 30 Dec: the camp's book showed a
    concrete house): the frame on its columns, the pad footings, the chapters' numbers (the frame, the footings)."""
    mm, p = bk.mm, bk.p
    X = lambda u: (x + u * w) * mm                           # noqa: E731 - local scale
    Y = lambda v: (y + v * h) * mm                           # noqa: E731
    p.setPen(QPen(INK, 1.6))
    p.setBrush(Qt.NoBrush)
    if arch:
        pts = [QPointF(X(0.04 + 0.92 * k / 20), Y(0.30 - 0.22 * (1 - ((k / 10) - 1) ** 2))) for k in range(21)]
        p.drawPolyline(QPolygonF(pts))
    else:
        p.drawPolyline(QPolygonF([QPointF(X(0.06), Y(0.30)), QPointF(X(0.5), Y(0.14)), QPointF(X(0.94), Y(0.30))]))
    p.setBrush(QColor("#E5E7EB"))
    for u in (0.06, 0.92):
        p.drawRect(QRectF(X(u), Y(0.30), (0.02 * w) * mm, Y(0.78) - Y(0.30)))      # the steel columns
        p.drawRect(QRectF(X(u - 0.05), Y(0.83), (0.12 * w) * mm, (0.05 * h) * mm))  # the pad footings
    p.drawRect(QRectF(X(0.04), Y(0.78), X(0.96) - X(0.04), (0.02 * h) * mm))       # the floor slab
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#92400E"), 1, Qt.DashLine))
    p.drawLine(QPointF(X(0.0), Y(0.80)), QPointF(X(1.0), Y(0.80)))


def _house_sketch(bk: Book, x, y, w, h, floors=2, piles=True):
    """A section through the house, roof to footings (to the piles when it has them), as many storeys as it
    has, its parts numbered as the chapters of the book."""
    mm, p = bk.mm, bk.p
    X = lambda u: (x + u * w) * mm                           # noqa: E731 - local scale
    Y = lambda v: (y + v * h) * mm                           # noqa: E731
    ink = QPen(INK, 1.6)
    p.setPen(ink)
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(X(0.02), Y(0.26)), QPointF(X(0.5), Y(0.02)), QPointF(X(0.98), Y(0.26))]))
    p.setBrush(QColor("#E5E7EB"))
    nf = max(1, min(int(floors or 1), 4))
    levels = [0.28 + i * (0.48 / nf) for i in range(nf)]    # the roof beam, then each upper floor
    for v in levels:                                         # roof beam / floor slab with beams
        p.drawRect(QRectF(X(0.10), Y(v), X(0.90) - X(0.10), (0.035 * h) * mm))
    p.drawRect(QRectF(X(0.06), Y(0.76), X(0.94) - X(0.06), (0.03 * h) * mm))      # ground beams
    for u in (0.12, 0.5, 0.86):
        p.drawRect(QRectF(X(u), Y(0.315), (0.02 * w) * mm, Y(0.76) - Y(0.315)))  # columns and stumps
        p.drawRect(QRectF(X(u - 0.05), Y(0.83), (0.12 * w) * mm, (0.05 * h) * mm))  # footings
        if piles:
            p.setBrush(QColor("#F3F4F6"))
            p.drawRect(QRectF(X(u + 0.003), Y(0.88), (0.014 * w) * mm, Y(0.99) - Y(0.88)))  # piles
            p.setBrush(QColor("#E5E7EB"))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#92400E"), 1, Qt.DashLine))
    p.drawLine(QPointF(X(0.0), Y(0.80)), QPointF(X(1.0), Y(0.80)))
    # the chapter numbers as chapters() gives them: 1 the load trace, 2 the roof, 3 the roof beams → top
    # columns, a number per upper floor, then the ground floor, the footings and the piles
    tags = [("2", 0.5, 0.10), ("3", 0.70, 0.27)]
    k_ = 4
    for i in range(1, nf):
        tags.append((str(k_), 0.30, levels[i] - 0.02))
        k_ += 1
    tags.append((str(k_), 0.30, 0.74))
    tags.append((str(k_ + 1), 0.62, 0.86))
    if piles:
        tags.append((str(k_ + 2), 0.89, 0.95))
    for t, u, v in tags:
        cx, cy = X(u), Y(v)
        p.setPen(QPen(BLUE, 1.2))
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(cx, cy), 3.2 * mm, 3.2 * mm)
        p.setBrush(Qt.NoBrush)
        bk.text(u * w + x - 4, v * h + y - 4, 8, 8, t, 5.5, BLUE, Qt.AlignCenter, bold=True)


def cover(bk: Book, res_all=None):
    """ปก: the title, the project, what the book holds (roof → piles, with
    a numbered section of the house), the standards, the result and the
    signature boxes."""
    import datetime as _dt
    bk.page("", "cover", sign=False)
    mm, p = bk.mm, bk.p
    i = bk.info
    p.setPen(QPen(BLUE, 3))
    p.drawRect(QRectF(6 * mm, 6 * mm, bk.W - 12 * mm, bk.H - 12 * mm))
    p.fillRect(QRectF(6 * mm, 6 * mm, bk.W - 12 * mm, 40 * mm), QColor("#1E3A8A"))
    bk.text(14, 10, 380, 20, "รายการคำนวณโครงสร้าง", 20, QColor("white"), Qt.AlignLeft | Qt.AlignVCenter, True)
    steel_only = getattr(bk, "steel_only", False)
    bk.text(14, 30, 380, 12, "STRUCTURAL CALCULATION  ·  " + ("โครงสร้างเหล็กรูปพรรณ" if steel_only
                                                              else "คอนกรีตเสริมเหล็ก"), 9, QColor("#BFDBFE"))
    rows = (("โครงการ", i.get("project", "")), ("เจ้าของ", i.get("owner", "")), ("สถานที่", i.get("place", "")),
            ("ผู้คำนวณ", i.get("engineer", "")), ("วันที่", i.get("date") or _thai_date(_dt.date.today())))
    for k, (lab, val) in enumerate(rows):
        bk.text(16, 56 + k * 14, 40, 12, lab, 8.5, QColor("#374151"), bold=True)
        bk.text(56, 56 + k * 14, 170, 12, f":  {val}", 8.5)
        p.setPen(QPen(QColor("#D1D5DB"), 1))
        p.drawLine(QPointF(56 * mm, (68 + k * 14) * mm), QPointF(226 * mm, (68 + k * 14) * mm))
    piles = getattr(bk, "has_piles", True)
    if steel_only:
        _steel_sketch(bk, 250, 54, 140, 120, arch=getattr(bk, "arch_only", False))
    else:
        _house_sketch(bk, 250, 54, 140, 120, getattr(bk, "n_floors", 2), piles)
    bk.text(250, 176, 140, 8, "ลำดับรายการคำนวณ: จากหลังคา ลงถึง" + ("เสาเข็ม" if piles else "ฐานราก"),
            5.8, BLUE, Qt.AlignCenter)
    y = 132
    bk.text(16, y, 220, 9, "เนื้อหาในเล่ม", 7.5, BLUE, bold=True)
    chs = chapters(getattr(bk, "n_floors", 2), piles, getattr(bk, "has_carport", True),
                   getattr(bk, "has_dome", False), getattr(bk, "has_boxing", False))
    # two columns: one chapter a floor makes the list long (the 16 Dec book: the result box ran into the
    # note at the foot of the cover)
    rows_ = (len(chs) + 1) // 2
    step = min(8.2, 64.0 / max(rows_, 1))
    for k, (key_, num, th, _en) in enumerate(chs):
        if key_ == "plans":                           # the long first chapter's name, short (review 23 Dec: 5.8 pt)
            th = "แปลนประกอบรายการคำนวณ · งานวิศวกรรมควบคุม"
        t_ = f"{num}.  {th}"
        bk.text(20 + (k // rows_) * 110, y + 10 + (k % rows_) * step, 106, 8, t_, bk.fit(t_, 106, min(6.0, step * 0.74)))
    y2 = y + 10 + rows_ * step + 4
    bk.text(16, y2, 220, 8, "มาตรฐานที่ใช้", 7.0, BLUE, bold=True)
    if getattr(bk, "method", "SDM") == "WSD":         # the method the book uses (review 23 Dec: «SDM» for a WSD job)
        std_ = "ประกาศ มท. 2567 · วสท. 1007-34 วิธีหน่วยแรงใช้งาน (WSD) · ACI 318-63 · มยผ. 1301/1302-61 (แผ่นดินไหว)"
    else:
        std_ = "วสท. 011008 วิธีกำลัง (SDM) · ACI 318 · มยผ. 1301/1302-61 (แผ่นดินไหว)"
    bk.text(20, y2 + 7, 216, 7, std_, 5.6)
    bk.text(20, y2 + 13, 216, 7, "มยผ. 1311-50 (ลม) · กฎกระทรวงกำหนดการรับน้ำหนัก ความต้านทาน ความคงทนของอาคาร", 5.6)
    if res_all is not None:
        ms = res_all.get("members") or []
        bad = sum(1 for m in ms if not m.ok)
        ex = list(res_all.get("extra") or [])
        ok = not bad and not ex
        p.setPen(QPen(GREEN if ok else RED, 1.4))
        p.setBrush(QColor("#ECFDF5") if ok else QColor("#FEF2F2"))
        p.drawRoundedRect(QRectF(16 * mm, (y2 + 23) * mm, 220 * mm, 13 * mm), 2 * mm, 2 * mm)
        p.setBrush(Qt.NoBrush)
        vt_ = (f"✓ ผลการตรวจสอบ: ผ่านทุกรายการ ({len(ms)} ชิ้นส่วน และการตรวจทั้งอาคาร)" if ok
                                       else f"✗ ผลการตรวจสอบ: ไม่ผ่าน {bad} จาก {len(ms)} ชิ้นส่วน"
                                       + (f" · การตรวจทั้งอาคารไม่ผ่าน {len(ex)} รายการ ({ex[0][0]})" if ex else ""))
        bk.text(20, y2 + 23, 212, 13, vt_, bk.fit(vt_, 210, 7.5), GREEN if ok else RED, bold=True)
    for k, lab in enumerate(("ผู้คำนวณ", "วิศวกรผู้ตรวจสอบ")):
        bx = 250 + k * 72
        p.setPen(QPen(INK, 1))
        p.drawRect(QRectF(bx * mm, 186 * mm, 66 * mm, 30 * mm))
        bk.text(bx + 2, 187, 62, 7, lab, 5.6, QColor("#374151"))
        bk.text(bx + 2, 201, 62, 7, "(..........................................)", 5.6, align=Qt.AlignCenter)
        bk.text(bx + 2, 208, 62, 7, i.get("engineer", "") if k == 0 else "เลขทะเบียน ...................", 5.0,
                QColor("#374151"), Qt.AlignCenter)
    # ตารางแก้ไขเอกสาร (REVISION, like the owner's «Calculation_Rev_0» cover): REV · date · reason
    n_m = sum(1 for m in (res_all or {}).get("members") or [] if not m.ok) if res_all is not None else 0
    n_x = len((res_all or {}).get("extra") or []) if res_all is not None else 0
    n_bad = n_m + n_x
    # review 24 Dec (item 22): a book with a member that fails is a draft, never «for approval»
    default_note = ("DRAFT · ไม่ผ่าน " + " + ".join(([f"{n_m} ชิ้น"] if n_m else []) +
                                                   ([f"ตรวจทั้งอาคาร {n_x} รายการ"] if n_x else []))
                    + " · ห้ามยื่นขออนุญาต" if n_bad
                    else "ISSUED FOR APPROVAL · ออกเพื่อขออนุญาตก่อสร้าง")
    revs = i.get("revisions") or [(str(i.get("revision") or "0"), i.get("date") or _thai_date(_dt.date.today()),
                                   default_note if n_bad else (i.get("rev_note") or default_note))]
    tx, ty, cw = 250, 220, (12, 42, 84)
    p.setPen(QPen(INK, 0.8))
    for r_, row in enumerate([("REV.", "วันที่", "REASON FOR REVISION / รายละเอียด")] + list(revs)[-4:]):
        x_ = tx
        for c_, w_ in enumerate(cw):
            p.drawRect(QRectF(x_ * mm, (ty + r_ * 7) * mm, w_ * mm, 7 * mm))
            bk.text(x_ + 1, ty + r_ * 7, w_ - 2, 7, str(row[c_]), 4.4 if r_ else 4.6,
                    INK if r_ else QColor("#374151"), Qt.AlignLeft | Qt.AlignVCenter, r_ == 0)
            x_ += w_
    bk.text(16, 262, 300, 8, "เอกสารนี้ต้องให้วิศวกรโยธาผู้มีใบอนุญาตตรวจสอบและลงนามรับรองก่อนก่อสร้าง", 5.8, ORANGE)
    bk.text(200, 262, 196, 8, "คำนวณโครงสร้างโดย WANICNSURVEY", 6, align=Qt.AlignRight | Qt.AlignVCenter)


def _thai_date(d) -> str:
    months = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
              "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
    return f"{d.day} {months[d.month - 1]} {d.year + 543}"


def behaviour_pages(bk: Book, members, title: str, tag: str, limit: int = 8):
    """พฤติกรรมแรง: the load-behaviour pictures (slabs, footings) of the most
    stressed member of each mark, four to a page — drawn as on screen, then
    placed on the sheet."""
    from PySide6.QtGui import QImage
    from core import wanic_calc_view as V
    best = {}
    for m in members:
        pic = getattr(m, "picture", None)
        if not pic:
            continue
        mk = pic.get("mark") or m.name.split(" ", 1)[0]
        if mk not in best or m.ratio > best[mk].ratio:
            best[mk] = m
    picks = sorted(best.values(), key=lambda m: m.name)[:limit]
    for start in range(0, len(picks), 4):
        bk.page(title, f"{tag}-{start // 4 + 1}")
        for i, m in enumerate(picks[start:start + 4]):
            img = QImage(1520, 792, QImage.Format_ARGB32)     # 760 × 396 at 2× — the text reads on A4
            img.setDevicePixelRatio(2.0)
            img.fill(QColor("white"))
            pp = QPainter(img)
            V.draw_any(pp, QRectF(6, 4, 748, 388), m.picture, m.name)
            pp.end()
            x, y = 12 + (i % 2) * 192, 34 + (i // 2) * 104
            bk.p.drawImage(QRectF(x * bk.mm, y * bk.mm, 188 * bk.mm, 98 * bk.mm), img)
            bk.p.setPen(QPen(QColor("#D1D5DB"), 1))
            bk.p.drawRect(QRectF(x * bk.mm, y * bk.mm, 188 * bk.mm, 98 * bk.mm))


#: มาตรฐานที่ใช้ และใช้ตรงไหน — roof to piles (the owner: «แจ้งมาด้วยว่าใส่ตรงจุดไหน»)
STANDARDS_MAP = (
    ("ทั้งอาคาร", "กฎกระทรวงกำหนดการออกแบบโครงสร้างอาคาร … พ.ศ. 2566 ข้อ 7",
     "ชุดน้ำหนักบรรทุก 1.4D + 1.7L · ลม 0.75(1.4D + 1.7L) + 1.6W, 0.9D + 1.6W · แผ่นดินไหว 0.75(1.4D + 1.7L) + 1.0E, 0.9D + 1.0E"),
    ("ทั้งอาคาร", "กฎกระทรวง 2566 ข้อ 8", "ตัวคูณลดกำลัง φ ดัด 0.90 · เฉือน 0.85 · เสาปลอกเดี่ยว 0.70 "
     "(ไม่ระบุการควบคุมคุณภาพ: 0.75 · 0.70 · 0.60)"),
    ("1 หลังคา", "กฎกระทรวง 2566 ข้อ 11 · ประกาศ มท. 2567 ตาราง 7", "น้ำหนักจรหลังคา 50 กก./ตร.ม. · แรงลม 60–160 กก./ตร.ม. "
     "ตามความสูงและภูมิประเทศ · แรงยก Cp 0.7"),
    ("1 หลังคา", "ประกาศ มท. 2567 ตาราง 1", "ระยะแอ่นตัวโครงหลังคา ≤ L/180 (ไม่มีฝ้า) – L/360 (ฝ้าฉาบ)"),
    ("2 พื้น", "กฎกระทรวง 2566 ข้อ 11 · วสท. 011008", "น้ำหนักจรบ้านพักอาศัย 200 กก./ตร.ม. (เดิม 150) · "
     "หนาขั้นต่ำกันแอ่น · ระยะแอ่น ≤ L/240"),
    ("2 บันได", "กฎกระทรวง 2566 ข้อ 11", "บันไดบ้านพักอาศัย 200 กก./ตร.ม. · บันไดหนีไฟ 400"),
    ("3 คาน", "วสท. 011008 · ประกาศ มท. 2567 ตาราง 1", "φMn φVn · แผนภาพต้องอยู่ในเส้นกำลัง · แอ่นตัวระยะยาว ≤ L/240 · "
     "ปลายติดเสา Mu− ≥ wL²/16"),
    ("4 เสา / ตอม่อ", "วสท. 011008 · ACI 318", "แผนภาพ P-M · emin 15 มม. + 0.03h · ขยายโมเมนต์เสาชะลูด · "
     "เหล็กยืน 1–4 % (ความปลอดภัยสูงกว่าเกณฑ์ 8 %)"),
    ("4 เสา (แรงด้านข้าง)", "มยผ. 1301/1302-61 · กฎกระทรวงแผ่นดินไหว 2564 · ประกาศ มท. 2567 ผนวก ข",
     "43 จังหวัด (บริเวณ 1–3) คิดแผ่นดินไหวอัตโนมัติ · V = Cs·W · ตรวจเสาทั้ง 0.75(1.4D+1.7L)+E และ 0.9D+E"),
    ("5 ฐานราก", "วสท. 011008 · ผลเจาะสำรวจดิน", "แรงดันดิน q ≤ qa (ผู้ใช้กรอก ค่าเริ่มต้น 10 ตัน/ตร.ม.) · "
     "เฉือนทางเดียว/ทะลุ φ 0.85 · ฐานแต่ละจุดออกแบบตามแรงของตัวเอง"),
    ("6 เสาเข็ม", "ผลทดสอบเข็ม / สูตร Hiley", "แรงต่อต้น ≤ กำลังเข็มที่ปลอดภัย"),
    ("ความปลอดภัยเพิ่ม", "สูงกว่าเกณฑ์ (ผู้ออกแบบเลือก)", "ไม่ลดน้ำหนักจรตามจำนวนชั้น (ข้อ 13 ยอมให้ลด) · "
     "เผื่อ 2 % ในการเลือกเหล็กเสา · คานคอดิน ตอม่อ เสาชั้น 1 หน้าตัดเดียวกัน"),
)


#: the rows that read otherwise when the job is designed by the working stresses (WSD, ประกาศ มท. 2567)
WSD_ROWS = {
    ("ทั้งอาคาร", "กฎกระทรวงกำหนดการออกแบบโครงสร้างอาคาร … พ.ศ. 2566 ข้อ 7"):
        ("ทั้งอาคาร", "กฎกระทรวง 2566 ข้อ 6 · ประกาศ มท. 2567 (หน่วยแรงใช้งาน WSD)",
         "ชุดน้ำหนักใช้งาน D + L · ลม D + 0.75L + 0.75W · แรงยก 0.6D + W · "
         "ใช้กำลังไป % = หน่วยแรงที่เกิด ÷ หน่วยแรงที่ยอมให้ (fs, fc)"),
    ("ทั้งอาคาร", "กฎกระทรวง 2566 ข้อ 8"):
        ("ทั้งอาคาร", "ประกาศ มท. 2567", "หน่วยแรงที่ยอมให้: เหล็กเสริม fs = 0.5fy (SR24 ≤ 1,200 · SD30 ≤ 1,500 · "
         "SD40 1,700 กก./ตร.ซม.) · คอนกรีตรับแรงอัดจากการดัด fc = 0.375fc′ · เฉือน vc = 0.29√fc′"),
    ("3 คาน", "วสท. 011008 · ประกาศ มท. 2567 ตาราง 1"):
        ("3 คาน", "ประกาศ มท. 2567 · ตาราง 1", "โมเมนต์ที่ยอมให้ M = As·fs·j·d และ ½fc·k·j·b·d² (ค่าน้อย) · "
         "เฉือน V ≤ vc·b·d + Av·fs·d/s · แอ่นตัวระยะยาว ≤ L/240 · ปลายติดเสา M− ≥ wL²/16"),
    ("2 พื้น", "กฎกระทรวง 2566 ข้อ 11 · วสท. 011008"):
        ("2 พื้น", "กฎกระทรวง 2566 ข้อ 11 · วสท. 1007-34 (WSD)", "น้ำหนักจรบ้านพักอาศัย 200 กก./ตร.ม. (เดิม 150) · "
         "วิธีสัมประสิทธิ์ (Method 2) · หนาขั้นต่ำกันแอ่น · ระยะแอ่น ≤ L/240"),
    ("5 ฐานราก", "วสท. 011008 · ผลเจาะสำรวจดิน"):
        ("5 ฐานราก", "วสท. 1007-34 (WSD) · ผลเจาะสำรวจดิน", "แรงดันดิน q ≤ qa (ผู้ใช้กรอก ค่าเริ่มต้น 10 ตัน/ตร.ม.) · "
         "เฉือนทางเดียว v ≤ 0.29√fc′ · เฉือนทะลุ v ≤ 0.53√fc′ · ฐานแต่ละจุดออกแบบตามแรงของตัวเอง"),
    ("4 เสา / ตอม่อ", "วสท. 011008 · ACI 318"):
        ("4 เสา / ตอม่อ", "ประกาศ มท. 2567 · ACI 318-63 (WSD)", "P = 0.85Ag(0.25fc′ + fs·ρg) × R (เสาชะลูด) · "
         "แรงอัดร่วมโมเมนต์ P/Pa + M/Ma ≤ 1 · สองแกน Mx/Max + My/May ≤ 1 · เหล็กยืน 1–4 %"),
}


def standards_page(bk: Book, data=None):
    bk.page("มาตรฐานที่ใช้ และใช้ตรงไหน (หลังคา → เสาเข็ม)", "Standards")
    mm, p = bk.mm, bk.p
    widths = [42, 104, 240]
    rows = [("ส่วนของอาคาร", "มาตรฐาน / ข้อ", "ใช้อย่างไร")] + [tuple(r) for r in STANDARDS_MAP]
    if data is not None:                                 # the values of THIS job, not the program's defaults
        from core import wanic_calc as C
        b_ = C.basis(data)
        if b_.get("method") != "SDM":                   # owner 20 Dec: designed by the allowable stresses fs
            rows = [WSD_ROWS.get((r[0], r[1]), r) for r in rows]
        rows = [(r[0], r[1], f"แรงดันดิน q = (P + น้ำหนักฐาน + ดินถมบนฐาน 1.8 ตัน/ลบ.ม.) / A ≤ qa = {b_['soil']:g} ตัน/ตร.ม. "
                 "(qa แบบรวม — ต้องยืนยันด้วยผลเจาะสำรวจดิน) · เฉือนทางเดียว/ทะลุ φ 0.85 · "
                 "ฐานแต่ละจุดออกแบบตามแรงของตัวเอง") if r[0] == "5 ฐานราก" else r for r in rows]
    y = 32.0
    flags = int(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
    for k, row in enumerate(rows):                       # the cells wrap: every word of the clause shows
        f = _font(5.4 * mm, bold=(k == 0))
        p.setFont(f)
        hs = [p.boundingRect(QRectF(0, 0, (w - 3) * mm, 1000 * mm), flags, t).height() / mm for w, t in zip(widths, row)]
        h = max(hs) + 3.0
        x = 10.0
        for w, t in zip(widths, row):
            if k == 0:
                p.fillRect(QRectF(x * mm, y * mm, w * mm, h * mm), QColor("#E0E7FF"))
            p.setPen(QPen(INK, 1))
            p.drawRect(QRectF(x * mm, y * mm, w * mm, h * mm))
            p.drawText(QRectF((x + 1.5) * mm, y * mm, (w - 3) * mm, h * mm), flags, t)
            x += w
        y += h


def contents_page(bk: Book, starts: dict):
    """สารบัญ: every chapter with the page it starts on (from a first pass)."""
    bk.page("สารบัญ", "Contents")
    rows = [("ลำดับ", "รายการ", "หน้า")]
    for key, num, th, _en in chapters(getattr(bk, "n_floors", 2), getattr(bk, "has_piles", True),
                                      getattr(bk, "has_carport", True), getattr(bk, "has_dome", False),
                                      getattr(bk, "has_boxing", False)):
        if key == "carport" and getattr(bk, "carport_apart", False) and key not in starts:
            rows.append((num, th + " — แยกเป็นเล่มที่ 2 (รายการคำนวณโรงจอดรถ)", "เล่ม 2"))
            continue
        rows.append((num, th, str(starts[key])) if key in starts
                    else ((num, QColor("#9CA3AF")), (th + " — ไม่มีในโครงการนี้", QColor("#9CA3AF")), ""))
    bk.table(60, 40, [24, 220, 30], rows, 10, left=True)


def combos_page(bk: Book):
    """ชุดน้ำหนักบรรทุก (owner 10 Dec, «DEFINE_LOAD» / «Calculation_Rev_A1» 4.0 LOAD COMBINATIONS): the load
    cases and every combination — กฎกระทรวง 2566 ข้อ 6 (หน่วยแรงที่ยอมให้ 101–125) and ข้อ 7 (กำลัง
    201–222), the seismic ones 100 % one way + 30 % the other — the same numbers the STAAD.Pro export
    writes (:mod:`wanic_staad`)."""
    from core.wanic_staad import COMBOS
    bk.page("ชุดน้ำหนักบรรทุก (Load Combinations) — กฎกระทรวง 2566 ข้อ 6–7", "Combos")
    cases = ("1 DL น้ำหนักบรรทุกคงที่ (รวมน้ำหนักตัวเอง)", "2 LL น้ำหนักบรรทุกจร", "3 S(+X) แผ่นดินไหว",
             "4 S(−X)", "5 S(+Z)", "6 S(−Z)", "7 WL(+X) แรงลม", "8 WL(−X)", "9 WL(+Z)", "10 WL(−Z)")
    bk.text(10, 32, 380, 6, "กรณีน้ำหนักบรรทุก (LOAD CASE): " + " · ".join(cases), 5.0, BLUE)
    serv = [c for c in COMBOS if c[0] < 200]
    ult = [c for c in COMBOS if c[0] >= 200]
    head = ("เลขที่", "ชุดน้ำหนักใช้งาน นง. (ASD) — ข้อ 6")
    bk.table(10, 40, [16, 170], [head] + [(str(n), t) for n, t, _p in serv], 8.0, left=True)
    head2 = ("เลขที่", "ชุดน้ำหนักประลัย นป. (SDM) — ข้อ 7")
    bk.table(204, 40, [16, 176], [head2] + [(str(n), t) for n, t, _p in ult], 8.0, left=True)
    bk.text(204, 40 + 8.0 * (len(ult) + 1) + 3, 190, 6,
            "0.75(1.4D + 1.7L) + 1.6W = 1.05D + 1.275L + 1.6W · แผ่นดินไหวรวมสองทิศ 100% + 30% · "
            "1.2D + 1.0L + 1.6W ตาม ACI 318 ตรวจเพิ่ม", 4.8)


def load_path_page(bk: Book, res: dict):
    """เส้นทางการถ่ายน้ำหนัก (owner 14 Dec «รับแรงมาจากไหน ถ่ายลงอะไร รับน้ำหนักได้ไหม»): every link of the
    chain from the roof covering to the soil, what it carries, what it hands on, how many pieces, the worst
    use — one link failing would bring the rest down, so the whole chain is read in one table."""
    rows = C.path_summary(res.get("members") or [])
    if not rows:
        return
    bk.page("เส้นทางการถ่ายน้ำหนัก (Load Path)", "LoadPath")
    head = ("ลำดับ", "ชิ้นส่วน", "รับน้ำหนักจาก", "ถ่ายน้ำหนักลง", "จำนวน", "ใช้กำลังสูงสุด", "ผล")
    body = []
    for i, (th, fr, to, n, r, nm) in enumerate(rows, 1):
        body.append((str(i), th, fr, to, str(n), f"{r * 100:.0f} % ({nm[:34]})", "ผ่าน" if r <= 1.0 + 1e-9 else "ไม่ผ่าน"))
    bk.table(10, 34, [12, 34, 92, 74, 16, 120, 18], [head] + body, 9.0, left=True)
    roof = [m for m in (res.get("members") or []) if m.group == "roof"]
    if roof:
        y = 34 + 9.0 * (len(body) + 1) + 8
        bk.text(10, y, 380, 6, "โครงหลังคา รายชิ้น", 5.6, BLUE)
        rr = [("ชิ้นส่วน", "รับน้ำหนักจาก", "ถ่ายน้ำหนักลง", "ใช้กำลัง")]
        for m in roof:
            if m.name.startswith("พื้นที่หลังคา") or "แรงยก)" in m.name:     # the area; uplift has its anchor rows
                continue
            fr, to = C.load_path(m.name, "roof")
            rr.append((m.name[:40], fr, to, f"{m.ratio * 100:.0f} %"))
        bk.table(10, y + 7, [96, 120, 130, 22], rr[:18], 7.0, left=True)       # clear of the signature


def basis_page(bk: Book, b_: dict):
    bk.page("ข้อกำหนดในการออกแบบ", "Design")
    sdm = b_["method"] == "SDM"
    fc = b_["fc"]
    n = 2.04e6 / (15100 * math.sqrt(fc))
    rows = [("ข้อกำหนดในการออกแบบ", ""),
            ("วิธีออกแบบ", "กำลัง (SDM) วสท. 011008" if sdm else "หน่วยแรงใช้งาน (WSD) ประกาศ มท. 2567"),
            ("เกณฑ์ผ่าน", "ใช้กำลังได้ไม่เกิน 100 % ตามมาตรฐาน วสท." if float(b_.get("max_use", 1.0)) >= 1.0
             else f"ใช้กำลังได้ไม่เกิน {float(b_['max_use']) * 100:.0f} % (เหลือกำลังสำรอง — เข้มกว่า วสท.)"),
            ("fc′ คอนกรีต", f"{fc:,.2f} ksc"),
            ("fc = 0.375 fc′ (WSD ไม่เกินค่าประกาศ มท. 2567 0.45fc′)" + ("" if b_.get("qc", True) else " ≤ 65"),
             f"{C.wsd_fc(fc, b_.get('qc', True)):,.2f} ksc"),
            ("ตัวคูณน้ำหนักคงที่ / น้ำหนักจร", "1.40 / 1.70" if sdm else "1.00 / 1.00")]
    # เหล็กกลม RB (SR24) and ข้ออ้อย DB with the fy the design uses (owner, 1 Dec «เพิ่มเหล็ก Rb แสดงกำลังที่ใช้»)
    for name, fy in (("SR24 (RB เหล็กกลม)", float(b_.get("fy_rb", 2400.0))), ("SD30 (DB)", 3000.0),
                     ("SD40 (DB)", 4000.0)):
        fs = C.wsd_fs(fy, "RB" if name.startswith("SR24") else "DB")
        n_k, k, j, Rr = C.wsd_kjr(fc, fs, b_.get("qc", True))       # n as k, j, R use it (review 23 Dec)
        used = name.startswith("SR24") or abs(fy - float(b_.get("fy_db", 4000.0))) < 1
        rows.append((f"เหล็กเสริม {name}" + (" ✓ ใช้" if used else ""),
                     f"fy {fy:,.0f} · fs {fs:,.0f} ksc · n {n_k:.2f} · k {k:.2f} · j {j:.2f} · R {Rr:.2f} ksc"))
    rows += [("หน่วยแรงเฉือนคอนกรีต (ไม่มีเหล็กลูกตั้ง)", f"{0.29 * math.sqrt(fc):.2f} ksc"),
             ("หน่วยแรงเฉือนคอนกรีต (มีเหล็กลูกตั้ง)", f"{1.32 * math.sqrt(fc):.2f} ksc"),
             ("แผ่นพื้น ฐานราก (เฉือนทะลุ)", f"{0.53 * math.sqrt(fc):.2f} ksc"),
             ("น้ำหนักบรรทุกจรที่ใช้", f"{b_['ll_floor']:g} กก./ตร.ม."),
             ("ลดน้ำหนักจรลงเสา/ฐานราก (ข้อ 13)", "ลดตามชั้น: ชั้นที่ 3 จากหลังคา 10 % … 7 ลงไป 50 %"
              if C.reduces_live(b_) else (f"ไม่ลด — {C.no_reduction_use(b_)} ห้ามลด (ข้อ 14)"
                                          if C.no_reduction_use(b_) else "ไม่ลด (คิดเต็ม)")),
             ("วัสดุปูพื้น + ฝ้า", f"{b_['finish']:g} กก./ตร.ม."),
             ("น้ำหนักบรรทุกจรหลังคา", f"{b_['ll_roof']:g} กก./ตร.ม."),
             ("ดินรับน้ำหนักปลอดภัย / เสาเข็ม", f"{b_['soil']:g} ตัน/ตร.ม. · {b_['pile_cap']:g} ตัน/ต้น")]
    y = bk.table(14, 34, [110, 150], rows, 8.2)
    right = [("น้ำหนักบรรทุกจรขั้นต่ำ (กฎกระทรวง 2566 ข้อ 11)", ""),
             ("บ้านพักอาศัย ห้องต่าง ๆ ระเบียง บันได", "200 กก./ตร.ม."), ("อาคารชุด หอพัก โรงแรม (ห้องนอน)", "200 กก./ตร.ม."),
             ("สำนักงาน ธนาคาร ห้องเรียน", "250 กก./ตร.ม."), ("อาคารพาณิชย์ (ขายปลีก)", "400 กก./ตร.ม."),
             ("คลังสินค้า โรงงาน", "500 กก./ตร.ม."), ("หลังคา · กันสาด คสล. · ดาดฟ้า", "50 · 100 · 200 กก./ตร.ม."),
             ("น้ำหนักคอนกรีต", f"{b_['concrete']:,.0f} กก./ลบ.ม."),
             ("ผนังก่ออิฐมอญ อิฐบล็อก", "180 กก./ตร.ม."), ("ผนังอิฐมวลเบา", "90 กก./ตร.ม."),
             ("ผนังยิปซัม โครงไม้", "25 กก./ตร.ม."),
             ("แรงลม เมือง/ชานเมือง สูงไม่เกิน 10 / 10–20 / 20–40 ม.", "60 / 80 / 120 กก./ตร.ม."),
             ("แรงลม โล่งหรือชายฝั่งทะเล สูงไม่เกิน 10 / 10–20 / 20–40 ม.", "100 / 120 / 160 กก./ตร.ม."),
             ("ตัวคูณลดกำลัง φ (กฎกระทรวง 2566 ข้อ 8)",
              "ควบคุมคุณภาพ" if b_.get("qc", True) else "ไม่ระบุการควบคุม"),
             ("φ ดัด / เฉือน", f"{C.phi(b_, 'flex'):.2f} / {C.phi(b_, 'shear'):.2f}"),
             ("φ เสาปลอกเกลียว / ปลอกเดี่ยว", f"{C.phi(b_, 'spiral'):.3g} / {C.phi(b_, 'tied'):.2f}")]
    bk.table(285, 34, [70, 45], right, 8.2)
    bk.text(14, y + 6, 380, 10, "เอกสารนี้ต้องให้วิศวกรโยธาผู้มีใบอนุญาตตรวจสอบและลงนามรับรองก่อนก่อสร้าง", 7, RED)


def designer_page(bk: Book, data, b_: dict):
    """ข้อมูลโครงการและผู้ออกแบบ: what the building is and who designed it — the page a permit
    book opens with (ตรวจรายการคำนวณตัวอย่าง 9 Dec)."""
    from core import wanic_building as B
    bk.page("ข้อมูลโครงการและผู้ออกแบบ", "Info")
    i = bk.info
    try:
        fl = C.stacked_floors(data)
        area = sum(float(r["w"]) * float(r["d"]) for f in fl for r in f["rooms"])
        n_fl = len(fl)
        n_rooms = sum(len(f["rooms"]) for f in fl)
    except Exception:                                  # noqa: BLE001 — the page still prints
        area, n_fl, n_rooms = 0.0, 0, 0
    use = next((th for k, th, _ll, _n in C.OCCUPANCY if k == b_.get("use")), "บ้านพักอาศัย")
    sdm = b_["method"] == "SDM"
    s = B.settings_of(data) if data else {}
    kind_ = f"{use} คสล. {n_fl} ชั้น"
    area_ = f"{area:,.0f} ตร.ม. · {n_rooms} ห้อง"
    frame_ = "คอนกรีตเสริมเหล็ก" + (" · โครงหลังคาเหล็กรูปพรรณ" if s.get("roof") else "")
    from core import wanic_boxing as BXf
    facts = BXf.job_facts(data) if not n_rooms else []
    if facts:                                         # a dome / boxing camp on its own (review 30 Dec: «0 ชั้น 0 ตร.ม.»)
        kind_ = " · ".join(f"{f_['name']} — {f_['use']} 1 ชั้น" for f_ in facts)
        area_ = " · ".join(f"{f_['W']:.2f} × {f_['L']:.2f} ม. = {f_['area']:,.2f} ตร.ม." for f_ in facts)
        frame_ = " · ".join(f_["structure"] for f_ in facts)
    rows = [("ข้อมูลโครงการ", ""),
            ("ชื่อโครงการ", i.get("project", "") or "-"), ("เจ้าของ", i.get("owner", "") or "-"),
            ("สถานที่ก่อสร้าง", i.get("place", "") or "-"),
            ("ประเภทอาคาร", kind_),
            ("พื้นที่ใช้สอย", area_),
            ("โครงสร้างหลัก", frame_),
            ("วิธีออกแบบ คอนกรีต", "วิธีกำลัง (SDM) วสท. 011008" if sdm else "วิธีหน่วยแรงใช้งาน (WSD)"),
            ("วิธีออกแบบ เหล็กรูปพรรณ", "ASD (AISC) · Fb = 0.60Fy"),
            ("มาตรฐาน", "พ.ร.บ.ควบคุมอาคาร 2522 · กฎกระทรวง 2566 · วสท. · มยผ."),
            ("วัสดุ", f"คอนกรีต fc′ {b_['fc']:,.0f} ksc (ทรงกระบอก 15×30 ซม. อายุ 28 วัน)"),
            ("", f"เหล็กเสริม SD{b_.get('fy_db', 4000) / 100:.0f} · SR24 · เหล็กรูปพรรณ มอก. / SS400"),
            ("ดิน / เสาเข็ม", f"ดินรับได้ {b_['soil']:g} ตัน/ตร.ม. · เข็ม {b_['pile_cap']:g} ตัน/ต้น "
                             "(ต้องยืนยันด้วยผลเจาะสำรวจดิน/ทดสอบเข็ม)")]
    y = bk.table(14, 36, [70, 300], rows, 8.6, left=True)
    who = [("ผู้ออกแบบ / ผู้คำนวณ", ""),
           ("ชื่อ", i.get("engineer", "") or "-"),
           ("คุณวุฒิ / ตำแหน่ง", i.get("qualification", "") or "-"),
           ("ระดับใบอนุญาต", i.get("license", "") or "(กรอกใน «ค่าที่ใช้ออกแบบ…»)"),
           ("เลขทะเบียน กว.", i.get("license_no", "") or "-"),
           ("การศึกษา", i.get("education", "") or "-"),
           ("โทรศัพท์", i.get("phone", "") or "-"), ("ติดต่อ", i.get("contact", "") or "-")]
    bk.table(14, y + 8, [70, 300], who, 8.6, left=True)
    bk.text(14, 262, 380, 8, "เอกสารนี้ต้องให้วิศวกรโยธาผู้มีใบอนุญาตตรวจสอบและลงนามรับรองก่อนก่อสร้าง", 6.5, RED)


#: น้ำหนักวัสดุ (กก./ลบ.ม. · กก./ตร.ม.) — the usual Thai table a calc book prints before it starts
LOAD_TABLE = (
    ("วัสดุ", (("คอนกรีตล้วน", "2,320 กก./ลบ.ม."), ("คอนกรีตเสริมเหล็ก", "2,400 กก./ลบ.ม."),
               ("ไม้", "500–1,200 กก./ลบ.ม."), ("เหล็ก", "7,850 กก./ลบ.ม."))),
    ("วัสดุมุงหลังคา", (("เมทัลชีท / สังกะสีลอน", "5–6 กก./ตร.ม."), ("กระเบื้องลอนคู่", "14 กก./ตร.ม."),
                         ("กระเบื้องคอนกรีต", "50 กก./ตร.ม."), ("กระเบื้องดินเผา / เซรามิก", "55 กก./ตร.ม."))),
    ("วัสดุปูผิว", (("ซีเมนต์ขัดมันหนา 2.5 ซม.", "50 กก./ตร.ม."), ("กระเบื้องปูพื้น + ปูนทราย", "100 กก./ตร.ม."),
                     ("หินอ่อน หินแกรนิต", "150 กก./ตร.ม."), ("ฝ้าเพดาน", "15 กก./ตร.ม."))),
    ("ผนัง", (("อิฐมอญครึ่งแผ่น ฉาบสองด้าน", "180 กก./ตร.ม."), ("อิฐมอญเต็มแผ่น ฉาบสองด้าน", "360 กก./ตร.ม."),
              ("อิฐบล็อกหนา 7 ซม.", "120 กก./ตร.ม."), ("อิฐบล็อกหนา 9 ซม.", "160 กก./ตร.ม."),
              ("อิฐมวลเบา", "90 กก./ตร.ม."), ("ยิปซัมโครงเหล็ก", "25 กก./ตร.ม."))),
)


def loads_page(bk: Book, b_: dict, data=None):
    """น้ำหนักบรรทุก: the dead loads of the materials, the live loads by use and the wind by
    height — and, marked ✓, the values this job uses."""
    bk.page("น้ำหนักบรรทุก", "Loads")
    rows = [("น้ำหนักบรรทุกคงที่ (Dead Load)", "")]
    for head, items in LOAD_TABLE:
        rows.append((f"  {head}", ""))
        rows += [(f"      {a}", b) for a, b in items]
    y = bk.table(14, 36, [100, 60], rows, 6.6, left=True)
    tile = solar = 0.0
    try:
        from core import wanic_building as B
        s_ = B.settings_of(data) if data else {}
        solar = float(s_.get("solar_kg") or 0.0)
        tile = C.tile_weight(s_) - solar if data else 0.0
    except Exception:                                  # noqa: BLE001
        tile = 0.0
    used = [("ค่าที่ใช้ในงานนี้ ✓", ""),
            ("คอนกรีตเสริมเหล็ก", (f"{b_['concrete']:,.0f} กก./ลบ.ม.", BLUE)),
            ("วัสดุมุงหลังคา", (f"{tile:g} กก./ตร.ม." if tile else "-", BLUE)),
            ("น้ำหนักหลังคาที่ใช้ลงคาน (ต่อพื้นที่ผัง)",
             (f"{b_['roof_q_used']:,.0f} กก./ตร.ม. = (มุง + น้ำหนักจร × cosθ) ÷ cosθ · โครงหลังคาคิดแยกตามชิ้น" if b_.get("roof_q_used")
              else "-", BLUE)),
            ("แผงโซลาร์เซลล์บนหลังคา", (f"{solar:g} กก./ตร.ม." if solar else "ไม่มี", BLUE)),
            ("วัสดุปูพื้น + ฝ้า", (f"{b_['finish']:g} กก./ตร.ม.", BLUE)),
            ("ผนัง", (f"{b_['wall_kg_m2']:g} กก./ตร.ม. × ความสูงผนัง", BLUE)),
            ("น้ำหนักจร พื้น", (f"{b_['ll_floor']:g} กก./ตร.ม.", BLUE)),
            ("น้ำหนักจร หลังคา", (f"{b_['ll_roof']:g} กก./ตร.ม.", BLUE)),
            ("แรงลม", (f"{b_['wind']:g} กก./ตร.ม.", BLUE)),
            ("แรงลมตั้งฉากหลังคา", ("P(n) = p·2sinθ / (1 + sin²θ)", BLUE))]
    bk.table(14, y + 6, [100, 60], used, 6.6, left=True)
    live = [("น้ำหนักบรรทุกจร (กฎกระทรวง 2566 ข้อ 11)", "")] + \
        [(th if len(th) < 70 else th[:68] + "…", f"{ll:,.0f} กก./ตร.ม.") for th, ll in C.LIVE_LOADS] + \
        [("หลังคา · กันสาด/หลังคา คสล. · ดาดฟ้า", "50 · 100 · 200 กก./ตร.ม.")]
    y2 = bk.table(185, 36, [170, 40], live, 6.6, left=True)
    wind = [("แรงลม (กฎกระทรวง 2566 / ข้อบัญญัติ กทม.)", ""),
            ("ส่วนของอาคารสูงไม่เกิน 10 ม.", "50–60 กก./ตร.ม."),
            ("สูงเกิน 10 ม. ไม่เกิน 20 ม.", "80 กก./ตร.ม."),
            ("สูงเกิน 20 ม. ไม่เกิน 40 ม.", "120 กก./ตร.ม."),
            ("สูงเกิน 40 ม.", "160 กก./ตร.ม."),
            ("พื้นที่โล่ง / ชายฝั่งทะเล", "เพิ่มตาม มยผ. 1311-50")]
    bk.table(185, y2 + 6, [170, 40], wind, 6.6, left=True)


def precast_rows(res_all, data) -> list:
    """พื้นสำเร็จรูป: per plank slab — the span, the loads laid on it, what the maker's table must
    give, the topping and its mesh, the bearing on the beams."""
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    b_ = res_all["basis"]
    out = []
    for sl in E["slabs"]:
        sp = lib.get(sl["mark"], {})
        if not B.is_precast(sp):
            continue
        rm = sl["room"]
        d_ = B.precast_dir(sp, rm)
        span = float(rm["w"] if d_ == "x" else rm["d"])
        width = float(rm["d"] if d_ == "x" else rm["w"])
        top = float(sp.get("topping") or 0.05)
        sup = b_["finish"] + b_["ll_floor"]
        pc_ = C.precast_choice(sp, span, sup)
        own, allow, mx = pc_["own"], pc_["allow"], pc_["mx"]
        w_all = own + sup
        M = w_all * span * span / 8                                # kg·m per metre width (service)
        V = w_all * span / 2
        bar = R.parse_bar(sp.get("bars") or "RB6@0.20")
        as_min = (0.0025 if bar and bar.kind == "RB" else 0.0018) * 100 * top * 100
        as_have = bar.area / bar.s if bar and bar.s else 0.0
        r = max(sup / allow, span / mx) if allow and mx else 9.9
        out.append({"mark": sl["mark"], "name": rm.get("name", ""), "floor": int(sl.get("floor", 0)),
                    "dir": d_, "span": span, "width": width, "own": own, "top": top, "sup": sup, "allow": allow,
                    "mx": mx, "M": M, "V": V, "bar": bar, "as_min": as_min, "as_have": as_have,
                    "ok": r <= 1.0 and as_have >= as_min - 1e-9, "r": r, "label": pc_["label"],
                    "key": pc_["key"], "wire": pc_["wire"]})
    return out


def precast_page(bk: Book, res_all, data):
    rows = precast_rows(res_all, data)
    if not rows:
        return
    per = 4
    for start in range(0, len(rows), per):
        bk.page("พื้นสำเร็จรูป (แผ่นพื้นวางบนคาน)", f"Plank-{start // per + 1}")
        for i, r in enumerate(rows[start:start + per]):
            x = 12 + i * 97
            bar = r["bar"]
            body = [(f"{r['mark']} ชั้น {r['floor'] + 1}", "", (r["name"], BLUE)),
                    ("ทิศวางแผ่น (พาด)", "", f"แนว {r['dir'].upper()}"),
                    ("แผ่น / ลวดอัดแรง", "", ((f"{r['key'].split('/')[0]} {r['wire']}" if r["key"] else "กรอกเอง"), BLUE)),
                    ("ช่วงพาด L", "m.", f"{r['span']:.2f}"), ("กว้าง", "m.", f"{r['width']:.2f}"),
                    ("แผ่น + topping", "kg/m²", f"{r['own']:,.0f}"),
                    ("topping หนา", "cm.", f"{r['top'] * 100:.0f}"),
                    ("ปูพื้น + ฝ้า + น้ำหนักจร", "kg/m²", f"{r['sup']:,.0f}"),
                    ("ผู้ผลิตรับรอง", "kg/m²", (f"{r['allow']:,.0f}" if r["allow"] else "ยังไม่กรอก", BLUE)),
                    ("ช่วงพาดสูงสุด", "m.", (f"{r['mx']:.2f}" if r["mx"] else "ยังไม่กรอก", BLUE)),
                    ("M = wL²/8 (ต่อ 1 ม.)", "kg-m", f"{r['M']:,.1f}"),
                    ("V = wL/2 (ต่อ 1 ม.)", "kg.", f"{r['V']:,.1f}"),
                    ("เหล็กผิวบน topping", "", (f"{bar.kind}{bar.d}@{_sp(bar.s)}" if bar and bar.s else "-", BLUE)),
                    ("As มี / ขั้นต่ำ", "cm²/m", f"{r['as_have']:.2f} / {r['as_min']:.2f}"),
                    ("ผล", "", ("OK" if r["ok"] else "NG", GREEN if r["ok"] else RED))]
            yy = bk.table(x, 40, [40, 16, 32], body, 7.0, left=True)
            bk.plain(x, yy + 3, 88, [
                f"แผ่นพื้นรับน้ำหนักวางเพิ่ม {r['sup']:,.0f} กก./ตร.ม.",
                (f"ผู้ผลิตรับรอง {r['allow']:,.0f} กก./ตร.ม. ที่ช่วง ≤ {r['mx']:.2f} ม." if r["allow"]
                 else "กรอกค่าจากตารางผู้ผลิตที่ใช้จริงก่อนยื่น"),
                "→ ผ่าน" if r["ok"] else "→ ตรวจสอบ — เลือกแผ่นที่รับได้มากขึ้น/ลดช่วงพาด"], r["ok"], 5.0)
        bk.text(12, 238, 380, 6, "แผ่นพื้นวางพาดทางเดียวบนคาน 2 ด้าน ระยะวางบนคาน ≥ 5 ซม. · ค่ารับน้ำหนักปลอดภัยและช่วงพาดตาม"
                "ตาราง Safe superimposed load ของผู้ผลิต (CPAC Hollow core, แผ่น 6 ซม. ค่าไม่ค้ำยัน) อ่านที่ช่วงยาวถัดไป"
                " · topping หนาเกินตารางหักออกจากค่ารับได้", 5.0)
        bk.text(12, 244, 380, 6, "เหล็กเสริมผิวบน topping ≥ 0.0025bt (SR24) / 0.0018bt (SD40) สองทาง · "
                "เหล็กหนวดกุ้งยึดแผ่นกับคาน (ประกาศ มท. 2567 ข้อ 29)", 5.0)


# ---- แบบขยาย (details) after each member's calculation -------------------------------------

def section_sketch(bk: Book, x, y, w_mm, b, h, top, bot, tie, title: str, cover=0.03):
    """A rectangular RC section ``b`` × ``h`` (m) drawn inside ``w_mm``: the stirrup, the top and the
    bottom bars as dots, the sizes and the bars written beside it. Returns the y below it."""
    mm, p = bk.mm, bk.p
    sc = min(w_mm * 0.35 / max(b, 1e-3), 34.0 / max(h, 1e-3))      # mm per metre
    bw, hh = b * sc, h * sc
    x0, y0 = x + 4, y + 7
    bk.text(x, y, w_mm, 6, title, 5.4, BLUE, bold=True)
    p.setPen(QPen(INK, 1.6))
    p.setBrush(QColor("#F3F4F6"))
    p.drawRect(QRectF(x0 * mm, y0 * mm, bw * mm, hh * mm))
    c = cover * sc
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(BLUE, 1.2))
    p.drawRoundedRect(QRectF((x0 + c) * mm, (y0 + c) * mm, (bw - 2 * c) * mm, (hh - 2 * c) * mm), 0.8 * mm, 0.8 * mm)
    p.setBrush(INK)
    p.setPen(QPen(INK, 1))
    for bar_, yy in ((top, y0 + c + 1.4), (bot, y0 + hh - c - 1.4)):
        n = bar_.n if bar_ and bar_.n else 0
        for k in range(n):
            xx = x0 + c + 1.4 + (bw - 2 * c - 2.8) * (k / (n - 1) if n > 1 else 0.5)
            p.drawEllipse(QPointF(xx * mm, yy * mm), 0.9 * mm, 0.9 * mm)
    p.setBrush(Qt.NoBrush)
    tx = x0 + bw + 3
    lab = lambda br: f"{br.n}-{br.kind}{br.d}" if br and br.n else "-"     # noqa: E731
    bk.text(tx, y0 - 1, w_mm - bw - 7, 6, f"{b * 100:.0f}×{h * 100:.0f} ซม.", 5.0)
    bk.text(tx, y0 + 5, w_mm - bw - 7, 6, f"บน {lab(top)}", 5.0)
    bk.text(tx, y0 + 11, w_mm - bw - 7, 6, f"ล่าง {lab(bot)}", 5.0)
    if tie:
        bk.text(tx, y0 + 17, w_mm - bw - 7, 6, f"ปลอก {tie.kind}{tie.d}@{_sp(tie.s)}", 5.0)
    return y0 + hh + 3


def column_sketch(bk: Book, x, y, w_mm, b, h, main, tie, title: str, cover=0.03):
    """A column section: the ties and the bars round the perimeter."""
    mm, p = bk.mm, bk.p
    sc = min(30.0 / max(b, 1e-3), 30.0 / max(h, 1e-3))
    bw, hh = b * sc, h * sc
    x0, y0 = x + 4, y + 7
    bk.text(x, y, w_mm, 6, title, 5.4, BLUE, bold=True)
    p.setPen(QPen(INK, 1.6))
    p.setBrush(QColor("#F3F4F6"))
    p.drawRect(QRectF(x0 * mm, y0 * mm, bw * mm, hh * mm))
    c = cover * sc
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(BLUE, 1.2))
    p.drawRect(QRectF((x0 + c) * mm, (y0 + c) * mm, (bw - 2 * c) * mm, (hh - 2 * c) * mm))
    n = main.n if main and main.n else 4
    # the bars round the tie, symmetric on the four faces — the same places the 3-D and the drawings use
    # (owner 30 Dec «การกระจายเหล็กให้สมดุล สมมาตร»: 12-DB12 was drawn 6 on top + 6 below, none at the sides)
    cxm, cym = x0 + bw / 2, y0 + hh / 2
    inset = cover + 0.012
    pts = [(cxm + px * sc, cym + py * sc) for px, py in R.column_bar_points(b, h, inset, n)]
    p.setBrush(INK)
    p.setPen(QPen(INK, 1))
    for px_, py_ in pts[:max(n, 4)]:
        p.drawEllipse(QPointF(px_ * mm, py_ * mm), 0.9 * mm, 0.9 * mm)
    p.setBrush(Qt.NoBrush)
    tx = x0 + bw + 3
    bk.text(tx, y0 - 1, w_mm - bw - 7, 6, f"{b * 100:.0f}×{h * 100:.0f} ซม.", 5.0)
    bk.text(tx, y0 + 5, w_mm - bw - 7, 6, f"{main.n}-{main.kind}{main.d}" if main else "-", 5.0)
    if tie:
        bk.text(tx, y0 + 11, w_mm - bw - 7, 6, f"ปลอก {tie.kind}{tie.d}@{_sp(tie.s)}", 5.0)
    return y0 + hh + 3


def footing_sketch(bk: Book, x, y, w_mm, f: dict, c: float, title: str):
    """A footing: the plan with its mat and the stub, and the section with the depth."""
    mm, p = bk.mm, bk.p
    W, L, t = float(f.get("w", 1)), float(f.get("l", 1)), float(f.get("t", 0.3))
    bar = R.parse_bar(f.get("bars"))
    sc = min(36.0 / max(W, 1e-3), 36.0 / max(L, 1e-3))
    x0, y0 = x + 4, y + 7
    bk.text(x, y, w_mm, 6, title, 5.4, BLUE, bold=True)
    p.setPen(QPen(INK, 1.4))
    p.drawRect(QRectF(x0 * mm, y0 * mm, W * sc * mm, L * sc * mm))
    p.setPen(QPen(BLUE, 0.8))
    n = R.mesh_count(min(W, L), bar.s) if bar and bar.s else 5
    for k in range(n):
        f_ = (k + 0.5) / n
        p.drawLine(QPointF((x0 + 1.5) * mm, (y0 + L * sc * f_) * mm), QPointF((x0 + W * sc - 1.5) * mm, (y0 + L * sc * f_) * mm))
        p.drawLine(QPointF((x0 + W * sc * f_) * mm, (y0 + 1.5) * mm), QPointF((x0 + W * sc * f_) * mm, (y0 + L * sc - 1.5) * mm))
    p.setPen(QPen(INK, 1.2, Qt.DashLine))
    cc = c * sc
    p.drawRect(QRectF((x0 + (W * sc - cc) / 2) * mm, (y0 + (L * sc - cc) / 2) * mm, cc * mm, cc * mm))
    bk.text(x0, y0 + L * sc + 1, W * sc, 5, f"{W:.2f}", 4.8, align=Qt.AlignCenter)
    # the section beside the plan
    sx = x0 + W * sc + 6
    sw = max(w_mm - W * sc - 12, 20)
    ss = sw / max(W, 1e-3)
    ty = y0 + 18
    p.setPen(QPen(INK, 1.4))
    p.setBrush(QColor("#F3F4F6"))
    p.drawRect(QRectF(sx * mm, ty * mm, sw * mm, t * ss * mm))
    p.drawRect(QRectF((sx + sw / 2 - c * ss / 2) * mm, (ty - 16) * mm, c * ss * mm, 16 * mm))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(BLUE, 1.2))
    cv = 0.075 * ss
    yb = ty + t * ss - cv
    p.drawPolyline(QPolygonF([QPointF((sx + cv) * mm, (yb - t * ss * 0.4) * mm), QPointF((sx + cv) * mm, yb * mm),
                              QPointF((sx + sw - cv) * mm, yb * mm),
                              QPointF((sx + sw - cv) * mm, (yb - t * ss * 0.4) * mm)]))
    bk.text(sx, ty + t * ss + 1, sw, 5, f"หนา {t * 100:.0f} ซม. · {bar.kind}{bar.d}@{_sp(bar.s)} สองทาง"
            if bar and bar.s else f"หนา {t * 100:.0f} ซม.", 4.6, align=Qt.AlignCenter)
    return y0 + max(L * sc, 30) + 8


def detail_page(bk: Book, kind: str, data, res_all):
    """แบบขยาย after a chapter: one sketch per mark — the columns (section), the footings (plan and
    section) or the slabs (the strip with its bars), the way a permit book closes each member."""
    from core import wanic_building as B
    E = B.elements(data)
    lib = E["lib"]
    items = []
    if kind == "column":
        seen = {}
        for c in res_all.get("cards") or []:
            seen.setdefault(c["mark"], c["spec"])
        items = sorted(seen.items())
        title = "แบบขยายเสา"
    elif kind == "footing":
        seen = {}
        stumps = {(round(s["x"], 3), round(s["y"], 3)): s["mark"] for s in E["stumps"]}
        for f in E["footings"]:
            st = lib.get(stumps.get((round(f["x"], 3), round(f["y"], 3))), {})
            seen.setdefault(f["mark"], (lib.get(f["mark"], {}), float(st.get("b", 0.2) or 0.2)))
        items = sorted(seen.items())
        title = "แบบขยายฐานราก"
    else:
        seen = {}
        for sl in E["slabs"]:
            sp = lib.get(sl["mark"], {})
            if B.is_precast(sp):
                continue
            seen.setdefault(sl["mark"], sp)
        items = sorted(seen.items())
        title = "แบบขยายพื้น"
    if not items:
        return
    per = 8 if kind != "footing" else 6
    for start in range(0, len(items), per):
        bk.page(title, f"Detail-{kind}-{start // per + 1}")
        for i, (mark, spec) in enumerate(items[start:start + per]):
            cols = 4 if kind != "footing" else 3
            x = 14 + (i % cols) * (380 / cols)
            y = 40 + (i // cols) * (110 if kind == "footing" else 100)
            if kind == "column":
                column_sketch(bk, x, y, 380 / cols - 6, float(spec.get("b", 0.2)), float(spec.get("h", 0.2)),
                              R.parse_bar(spec.get("main")), R.parse_bar(spec.get("tie")), f"{mark}")
            elif kind == "footing":
                sp, c = spec
                footing_sketch(bk, x, y, 380 / cols - 6, sp, c, f"{mark}")
            else:
                t = float(spec.get("t", 0.10))
                bar = R.parse_bar(spec.get("bars"))
                mm, p = bk.mm, bk.p
                bk.text(x, y, 90, 6, f"{mark}", 5.4, BLUE, bold=True)
                L_ = 70.0
                hh = max(t * 120, 8)
                p.setPen(QPen(INK, 1.4))
                p.setBrush(QColor("#F3F4F6"))
                p.drawRect(QRectF((x + 4) * mm, (y + 10) * mm, L_ * mm, hh * mm))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(BLUE, 1.2))
                yb = y + 10 + hh - 2.5
                p.drawLine(QPointF((x + 6) * mm, yb * mm), QPointF((x + 2 + L_) * mm, yb * mm))
                for xx in (x + 4, x + 4 + L_ * 0.75):               # top bars over the supports, ¼ span
                    p.drawLine(QPointF(xx * mm, (y + 12.5) * mm), QPointF((xx + L_ * 0.25) * mm, (y + 12.5) * mm))
                lab = f"{bar.kind}{bar.d}@{_sp(bar.s)}" if bar and bar.s else "-"
                bk.text(x + 4, y + 11 + hh, L_, 6, f"หนา {t * 100:.0f} ซม. · ล่าง {lab} สองทาง · บน {lab} ยาว L/4", 4.8)
        bk.text(12, 262, 380, 6, f"ระยะหุ้ม: {R.cover_text()} · "
                 f"ต่อทาบเหล็ก ≥ {R.db_lap_label()} (DB) / {R.LAP_D['RB']}d (RB)", 5.0)


def _span_rows(res, i, b_, fc):
    """The table of one span: moments, steel, shear, stirrups."""
    spec = res.spec
    sp = res.spans[i]
    n = 24
    xs = res.xs[i * (n + 1):(i + 1) * (n + 1)]
    V = res.V[i * (n + 1):(i + 1) * (n + 1)]
    M = res.M[i * (n + 1):(i + 1) * (n + 1)]
    bw, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
    d = R.beam_depth(spec)
    x0 = xs[0]
    ML, MR = max(0.0, -M[0]), max(0.0, -M[-1])
    ext = getattr(res, "Mext", (0.0, 0.0))                 # exterior ends built into columns: wL²/16
    if i == 0:
        ML = max(ML, ext[0])
    if i == len(res.spans) - 1:
        MR = max(MR, ext[1])
    Mm = max(M)
    sdm = b_["method"] == "SDM"
    top, bot, st = R.parse_bar(spec.get("top")), R.parse_bar(spec.get("bot")), R.parse_bar(spec.get("stir"))

    def need(Mx, bar):
        if Mx <= 0:
            return 0.0
        fy = C.fy_of(bar, b_)
        if sdm:
            Rn = Mx * 100 / (0.9 * bw * 100 * (d * 100) ** 2)
            disc = 1 - 2 * Rn / (0.85 * fc)
            rho = 0.85 * fc / fy * (1 - math.sqrt(max(disc, 0.0)))
            return rho * bw * 100 * d * 100
        fs = C.fs_of(bar, b_)
        return Mx * 100 / (fs * C.wsd_j(fc, fs, b_.get("qc", True)) * d * 100)
    if sdm:
        rho_b = 0.85 * 0.85 * fc / 4000 * 6120 / (6120 + 4000)
        Mc = 0.9 * 0.75 * rho_b * 4000 * (1 - 0.59 * 0.75 * rho_b * 4000 / fc) * bw * 100 * (d * 100) ** 2 / 100
    else:
        fs_b = C.fs_of(bot, b_) if bot else C.wsd_fs(C.fy_of(None, b_))
        Mc = C.wsd_mc(fc, fs_b, bw * 100, d * 100, b_.get("qc", True)) / 100
    # where the moment changes sign, measured from each end
    zl = next((xs[j] - x0 for j in range(1, len(M)) if M[j - 1] < -1.0 <= M[j] + 1.0 and M[j] >= 0), 0.0)
    zr = next((xs[-1] - xs[j] for j in range(len(M) - 1, 0, -1) if M[j] < -1.0 and M[j - 1] >= 0), 0.0)
    RL, RR = V[0], -V[-1]
    Rd_l = max(abs(RL) - sp.w * d, 0.0)                  # a lifting end (negative) designs on its size too
    Rd_r = max(abs(RR) - sp.w * d, 0.0)
    Rd_m = abs(V[len(V) // 2])
    vc = (0.53 * 0.85 if sdm else 0.29) * math.sqrt(fc) * bw * 100 * d * 100
    vs = 0.0
    if st and st.s:
        vs = 2 * st.area * (C.fy_of(st, b_) * 0.85 if sdm else C.fs_of(st, b_)) * d * 100 / (st.s * 100)
    nt = top.n if top else 0
    nb = bot.n if bot else 0
    ast_used = nt * (top.area if top else 0)
    asb_used = nb * (bot.area if bot else 0)
    f2 = lambda v: f"{v:,.2f}"                       # noqa: E731
    head = [("NO.", "กว้าง(ซม.)", "ลึก(ซม.)", "ยาว(ม.)", "span(ม.)", "ระดับ"),
            ((res.mark, BLUE), (f"{bw * 100:.0f}", BLUE), (f"{h * 100:.0f}", BLUE), f2(sp.L),
             f2(max(sp.L - 0.2, 0.0)), f"{res.z:+.2f}")]
    me = float(getattr(res, "me", 0.0) or 0.0)
    body = [("Moment", "", "L", "M", "R"),
            ("Moment", "kg-m", f"{ML:,.1f}", f"{Mm:,.1f}", f"{MR:,.1f}"),
            ("Me (EQ/ลม)", "kg-m", f"{me:,.1f}", "0", f"{me:,.1f}"),
            ("Mc", "kg-m", f2(Mc), f2(Mc), f2(Mc)),
            ("Ast", "cm²", f2(need(ML, top)), "0.00", f2(need(MR, top))),
            ("Asb", "cm²", "0.00", f2(need(Mm, bot)), "0.00"),
            ("เหล็กบน", (f"{top.kind}{top.d}" if top else "-", BLUE), (str(nt), BLUE), (str(nt), BLUE),
             (str(nt), BLUE)),
            ("เหล็กล่าง", (f"{bot.kind}{bot.d}" if bot else "-", BLUE), (str(nb), BLUE), (str(nb), BLUE),
             (str(nb), BLUE)),
            ("Ast (used)", "cm²", f2(ast_used), f2(ast_used), f2(ast_used)),
            ("Asb (used)", "cm²", f2(asb_used), f2(asb_used), f2(asb_used)),
            ("ระยะ M0", "m.", f2(zl), "", f2(zr)),
            ("Shear", "", "L", "M", "R"),
            ("R", "kg", (f2(abs(RL)) + (" ยก" if RL < 0 else "")), "", (f2(abs(RR)) + (" ยก" if RR < 0 else ""))),
            ("Rd", "kg", f2(Rd_l), f2(Rd_m), f2(Rd_r)),
            ("Vc", "kg", f2(vc), f2(vc), f2(vc)),
            ("Rd−Vc", "kg", f2(max(Rd_l - vc, 0)), f2(max(Rd_m - vc, 0)), f2(max(Rd_r - vc, 0))),
            ("เหล็กปลอก@", (f"{st.kind}{st.d}" if st else "-", BLUE), (f"{st.s:.2f}" if st else "-", BLUE),
             (f"{st.s:.2f}" if st else "-", BLUE), (f"{st.s:.2f}" if st else "-", BLUE)),
            ("Vs", "kg", f2(vs), f2(vs), f2(vs))]
    if sdm:
        ok = max(ML, MR) <= Mc and Mm <= Mc and need(max(ML, MR), top) <= ast_used + 1e-6 and \
            need(Mm, bot) <= asb_used + 1e-6 and max(Rd_l, Rd_r) <= vc + vs
    else:
        # WSD past Mc = Rbd²: a doubly reinforced beam (course, Lesson 11) — As3 = (M − Mc)/(fs(d − d′)),
        # As′ = As3/2·(1 − k)/(k − d′/d); the section holds what C.wsd_moment gives
        dp = max(h - d, 0.03)
        fs_b = C.fs_of(bot, b_) if bot else C.wsd_fs(C.fy_of(None, b_))
        _n, kk, _j, _r = C.wsd_kjr(fc, fs_b, b_.get("qc", True))

        def asc(Mx):
            if Mx <= Mc or kk <= dp / d:
                return 0.0
            As3 = (Mx - Mc) * 100 / (fs_b * (d - dp) * 100)
            return As3 / 2 * (1 - kk) / (kk - dp / d)
        body.append(("As′ (รับแรงอัด)", "cm²", f2(asc(ML)), f2(asc(Mm)), f2(asc(MR))))

        def cap_(As_t, As_c):
            return C.wsd_moment(As_t, As_c, fs_b, bw * 100, d * 100, dp * 100, fc, b_.get("qc", True)) / 100
        ok = max(ML, MR) <= cap_(ast_used, asb_used) + 1e-6 and Mm <= cap_(asb_used, ast_used) + 1e-6 \
            and max(Rd_l, Rd_r) <= vc + vs
    return head, body, ok


def _diagram_strip(bk: Book, y, res, kind):
    """One strip (load / shear / moment) across the page, values labelled."""
    mm, p = bk.mm, bk.p
    # ends 34 mm short of the section sketches (x 336): room for the φVn / φMn labels (16 Dec: they ran
    # into «Section B-B»)
    left, right = 120 * mm, 300 * mm
    L = res.xs[-1] or 1.0

    def X(x):
        return left + (right - left) * x / L
    base = y * mm
    p.setPen(QPen(INK, 1))
    if kind == "load":
        x = 0.0
        for sp in res.spans:
            p.fillRect(QRectF(X(x), base - 1.5 * mm, X(x + sp.L) - X(x), 3 * mm), GREEN)
            sw_ = (X(x + sp.L) - X(x)) / mm
            t_w = f"{'ยื่น ' if sp.cant else ''}W={sp.w:,.0f}" if sp.cant else f"W={sp.w:,.1f} kg/m"
            bk.text((X(x) / mm), y - 9, sw_, 6, t_w, bk.fit(t_w, sw_ - 1, 5), align=Qt.AlignCenter)
            t_l = f"L= {sp.L:.2f} m."
            bk.text((X(x) / mm), y + 2, sw_, 6, t_l, bk.fit(t_l, sw_ - 1, 5), align=Qt.AlignCenter)
            x += sp.L
        ends = [0.0]
        for sp in res.spans:
            ends.append(ends[-1] + sp.L)
            for a_, P in sp.P:
                px = X(ends[-2] + a_)
                p.setPen(QPen(RED, 1.2))
                p.drawLine(QPointF(px, base - 7 * mm), QPointF(px, base - 1.5 * mm))
                bk.text(px / mm + 0.5, y - 13, 30, 5, f"P={P:,.0f} kg", 4.6, RED)
            for a_, b2, wu in sp.U:
                p.fillRect(QRectF(X(ends[-2] + a_), base - 4.5 * mm, X(ends[-2] + b2) - X(ends[-2] + a_), 2.4 * mm),
                           QColor(124, 58, 237, 90))
                bk.text(X(ends[-2] + a_) / mm, y - 13, 40, 5, f"+{wu:,.0f} kg/m", 4.6, QColor("#7C3AED"))
            p.setPen(QPen(INK, 1))
        for x in (getattr(res, "supports", None) or ends):
            cx = X(x)
            p.setBrush(Qt.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(cx, base + 1.5 * mm), QPointF(cx - 1.5 * mm, base + 4 * mm),
                                     QPointF(cx + 1.5 * mm, base + 4 * mm)]))
        return
    vals = res.V if kind == "shear" else res.M
    caps = getattr(res, "caps", None) or {}
    lines = []
    if kind == "shear" and "V" in caps:
        lines = [(caps["V"], GREEN, Qt.DashLine, caps.get("lab_V", "φVn")), (-caps["V"], GREEN, Qt.DashLine, ""),
                 (caps.get("Vc", 0), ORANGE, Qt.DotLine, caps.get("lab_Vc", "φVc")),
                 (-caps.get("Vc", 0), ORANGE, Qt.DotLine, "")]
    elif kind == "moment" and "M+" in caps:
        lines = [(caps["M+"], GREEN, Qt.DashLine, f"{caps.get('lab_M', 'φMn')} ล่าง"),
                 (-caps["M-"], GREEN, Qt.DashLine, f"{caps.get('lab_M', 'φMn')} บน")]
    big = max([abs(v) for v in vals] + [abs(c) for c, *_r in lines if c] + [1.0])
    sc = 9 * mm / big
    sgn = -1 if kind == "shear" else 1
    p.drawLine(QPointF(left, base), QPointF(right, base))
    pts = [QPointF(X(x), base + sgn * v * sc) for x, v in zip(res.xs, vals)]
    fillc = QColor(BLUE if kind == "shear" else RED)
    fillc.setAlpha(40)
    p.setPen(Qt.NoPen)
    p.setBrush(fillc)
    p.drawPolygon(QPolygonF([QPointF(X(res.xs[0]), base)] + pts + [QPointF(X(res.xs[-1]), base)]))
    p.setBrush(Qt.NoBrush)
    for c, col, style, lab in lines:
        if not c:
            continue
        yy = base + sgn * c * sc
        p.setPen(QPen(col, 1.0, style))
        p.drawLine(QPointF(left, yy), QPointF(right, yy))
        if lab:
            below = col is ORANGE or "ล่าง" in lab
            t_c = f"{lab} = {abs(c):,.0f}"
            bk.text(right / mm + 1, yy / mm + (0.3 if below else -5.6), 33, 5.4, t_c, bk.fit(t_c, 33, 4.4), col)
    p.setPen(QPen(INK, 1.4))
    p.drawPolyline(QPolygonF(pts))
    n = 24
    said = set()                                   # an inner support: one M− label, not one a span
    placed_m, placed_p = [], []                    # labels placed: (x, row) — a near one goes a row away
    for i in range(len(res.spans)):
        seg = list(range(i * (n + 1), (i + 1) * (n + 1)))
        if kind == "shear":
            # the span's left reaction to the right of its support, its right one to the left — at an
            # inner support the two never sit on each other (16 Dec)
            sw_ = max((pts[seg[-1]].x() - pts[seg[0]].x()) / mm / 2.0 - 0.5, 6.0)
            for j, al in ((seg[0], Qt.AlignLeft), (seg[-1], Qt.AlignRight)):
                t_r = f"R={abs(vals[j]):,.2f}"
                x_r = pts[j].x() / mm + 0.5 if al == Qt.AlignLeft else pts[j].x() / mm - 0.5 - sw_
                bk.text(x_r, pts[j].y() / mm - 7 * (1 if vals[j] > 0 else -0.2), sw_, 6, t_r,
                        bk.fit(t_r, sw_, 4.6), align=al | Qt.AlignVCenter)
        else:
            jm = max(seg, key=lambda j: vals[j])
            if vals[jm] > 1e-6:
                xp = pts[jm].x() / mm
                low = any(abs(xp - a2) < 30.0 and lv2 == 0 for a2, lv2 in placed_p)
                placed_p.append((xp, 1 if low else 0))
                bk.text(xp - 15, pts[jm].y() / mm + (6.0 if low else 1), 30, 6, f"M+={vals[jm]:,.1f}", 4.6,
                        align=Qt.AlignCenter)
            for j in (seg[0], seg[-1]):
                at = round(pts[j].x() / mm, 1)
                if vals[j] < -1e-6 and at not in said:
                    # two supports closer than a label: the second one higher (16 Dec «ไม่ให้ทับกัน»)
                    up = any(abs(at - a2) < 30.0 and lv2 == 0 for a2, lv2 in placed_m)
                    placed_m.append((at, 1 if up else 0))
                    said.add(at)
                    bk.text(pts[j].x() / mm - 15, pts[j].y() / mm - (12.5 if up else 7), 30, 6,
                            f"M−={abs(vals[j]):,.1f}", 4.6, align=Qt.AlignCenter)


def beam_plain(res) -> tuple:
    """Per span, in plain words: the moment and the shear that act against
    what the beam can take (ตัน-ม. / ตัน), with the share used."""
    caps = getattr(res, "caps", None) or {}
    n = 24
    out, ok_all = [], True
    for i, sp in enumerate(res.spans):
        M = res.M[i * (n + 1):(i + 1) * (n + 1)]
        V = res.V[i * (n + 1):(i + 1) * (n + 1)]
        mp, mn, v = max(max(M), 0.0), max(-min(M), 0.0), max(abs(x) for x in V)
        out.append(f"ช่วงที่ {i + 1} ยาว {sp.L:.2f} ม. · น้ำหนักบนคาน {sp.w:,.0f} กก./ม.")
        for lab, act, cap in (("โมเมนต์กลางช่วง", mp, caps.get("M+")), ("โมเมนต์ที่หัวเสา", mn, caps.get("M-")),
                              ("แรงเฉือน", v, caps.get("V"))):
            if act <= 1.0 or not cap:
                continue
            unit = "ตัน" if lab == "แรงเฉือน" else "ตัน-ม."
            ok = act <= cap * (1 + 1e-9)
            t = (f"   {lab} {act / 1000:,.2f} · รับได้ {cap / 1000:,.2f} {unit} · ใช้ไป {act / cap * 100:,.0f} % "
                 + ("ผ่าน" if ok else "ไม่ผ่าน"))
            ok_all = ok_all and ok
            out.append(t)
        if i >= 1:                                   # the two spans whose tables are on the page
            if len(res.spans) > 2:
                worst = max(range(len(res.spans)), key=lambda j: max(abs(v) for v in
                                                                      res.M[j * (n + 1):(j + 1) * (n + 1)]))
                out.append(f"(อีก {len(res.spans) - 2} ช่วง · ช่วงที่รับแรงมากที่สุดคือช่วงที่ {worst + 1} "
                           "· ดูตารางสรุปท้ายเล่ม)")
            break
    return out, ok_all


def beam_pages(bk: Book, res_all, b_, fc, n_floors: int = 0, levels=None):
    k = getattr(bk, "beam_k", 0)
    beams = [m for m in res_all["members"]
             if m.group == "beam" and m.diagram is not None and hasattr(m.diagram, "spec")
             and (levels is None or (0 if m.diagram.ground else int(m.diagram.level)) in levels)]
    # จากบนลงล่าง: the roof ring beams, the upper floors, the ground beams last
    beams.sort(key=lambda m: (bool(m.diagram.ground), -int(m.diagram.level)))
    for m in beams:
        res = m.diagram
        k += 1
        bk.beam_k = k
        lvl = ("ดิน (คานคอดิน)" if res.ground else
               "หลังคา (คานหลังคา)" if n_floors and int(res.level) >= n_floors else f"{int(res.level) + 1}")
        bk.page(f"คาน   ชั้น {lvl}", f"Beam{k}")
        bk.text(40, 40, 70, 7, "Load Diagram", 6.5)
        bk.text(40, 47, 70, 7, f"GridLine {'y' if res.axis == 'x' else 'x'} = {res.line:.2f}", 6.5)
        _diagram_strip(bk, 46, res, "load")
        bk.text(40, 75, 70, 7, "Shear Diagram", 6.5)
        _diagram_strip(bk, 80, res, "shear")
        bk.text(40, 108, 70, 7, "Moment Diagram", 6.5)
        bk.text(40, 120, 80, 6, "(โมเมนต์บวกเขียนด้านล่าง = ด้านรับแรงดึง)", 4.4)
        bk.text(40, 128.5, 228, 6, f"เส้นประเขียว = กำลังที่หน้าตัดรับได้ ({res.caps.get('lab_M', 'φMn')} / {res.caps.get('lab_V', 'φVn')}) · "
                f"เส้นจุดส้ม = {res.caps.get('lab_Vc', 'φVc')} คอนกรีต · "
                "แผนภาพต้องอยู่ภายในเส้นกำลัง", bk.fit("x" * 118, 228, 4.6), GREEN)
        _diagram_strip(bk, 112, res, "moment")
        x = 12
        bottom = 0.0
        for i in range(len(res.spans)):
            head, body, ok = _span_rows(res, i, b_, fc)
            if x + 125 > 290:
                break
            y = bk.table(x, 135, [20, 20, 20, 18, 20, 22], head, 7.5)
            bk.table(x, y + 3, [29, 19, 25, 25, 25], body, 6.6)
            y_ok = y + 3 + len(body) * 6.6 + 1
            bk.text(x, y_ok, 120, 6, "OK" if ok else "ตรวจสอบ — เพิ่มเหล็ก/ขนาดคาน", 5.5,
                    GREEN if ok else RED)
            bottom = max(bottom, y_ok + 6)
            x += 128
        # แบบขยายคาน: the section at the support (A-A) and at mid-span (B-B), beside the diagrams
        sp_ = res.spec or {}
        top_, bot_, st_ = R.parse_bar(sp_.get("top")), R.parse_bar(sp_.get("bot")), R.parse_bar(sp_.get("stir"))
        bb_, hb_ = float(sp_.get("b", 0.2)), float(sp_.get("h", 0.4))
        bk.text(336, 34, 60, 6, f"แบบขยายคาน {res.mark}", 5.6, bold=True)
        section_sketch(bk, 336, 40, 60, bb_, hb_, top_, bot_, st_, "Section A-A (หัวเสา)")
        section_sketch(bk, 336, 84, 60, bb_, hb_, top_, bot_, st_, "Section B-B (กลางช่วง)")
        jm = getattr(res, "joint_M", None)
        if jm:
            t_ = "M ส่งเข้าเสา (คาน-เสา): " + " / ".join(f"{abs(v):,.0f}" for v in jm) + " กก.-ม."
            bk.text(272, 127, 124, 6, t_, bk.fit(t_, 124, 4.6), BLUE)
        lines, ok_all = beam_plain(res)
        bk.text(272, 133, 124, 6, "อธิบายง่าย: แรงที่กระทำ เทียบกับ แรงที่รับได้", 5.6, bold=True)
        # the plain box ends above the signature (16 Dec: a long one ran into it, its last line cut)
        dl_ll = ([f"DL {m.dl}", f"LL {m.ll}"] if getattr(m, "dl", "") else [])
        bk.plain(272, 140, 124, dl_ll + lines + [m.plain_text()], ok_all and m.ok, 4.9)
        if len(res.spans) > 2:
            # under the grid line name, clear of the tables, the box and the signature
            bk.text(40, 54, 78, 6, f"(แสดง 2 ช่วงแรกจาก {len(res.spans)} ช่วง —", 4.8, RED)
            bk.text(40, 59, 78, 6, "ช่วงที่เหลือดูในตารางสรุปท้ายเล่ม)", 4.8, RED)


def column_pages(bk: Book, res_all, b_, fc, floors=None):
    # จากบนลงล่าง: the top floor's columns first, the stumps (floor −1) last
    cards = sorted([c for c in res_all.get("cards") or [] if floors is None or int(c["floor"]) in floors],
                   key=lambda c: (-c["floor"], c["x"], c["y"]))
    per_page = 6
    for start in range(0, len(cards), per_page):
        fl0 = int(cards[start]["floor"])
        bk.page("ตอม่อ" if fl0 < 0 else f"เสาชั้น {fl0 + 1}", f"Column-{bk.n + 1}")
        for i, c in enumerate(cards[start:start + per_page]):
            col, row = i % 3, i // 3
            x, y = 12 + col * 92, 40 + row * 112
            spec = c["spec"]
            b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
            main, tie = R.parse_bar(spec.get("main")), R.parse_bar(spec.get("tie"))
            Ag = b * h * 1e4
            As = (main.n * main.area) if main and main.n else 0.0
            Pg = As / Ag if Ag else 0.0
            fs = C.wsd_fs_col(C.fy_of(main, b_))
            if b_["method"] == "SDM":
                cap = 0.80 * C.phi(b_, "tied") * (0.85 * fc * (Ag - As) + C.fy_of(main, b_) * As)
                cap_lab = "φPn (กก.)"
            else:
                cap = 0.85 * Ag * (0.25 * fc + fs * Pg)
                cap_lab = "0.85Ag(0.25fc′+fsPg)"
            r_c = float(c.get("r", c["P"] / cap if cap else 9.9))   # P with M and the long column (the members' check)
            ok = r_c <= 1.0 + 1e-9
            yy = bk.table(x, y, [18, 22, 22, 20], [("NO.", "กว้าง(ซม.)", "ยาว(ซม.)", "สูง(ม.)"),
                                                   ((c["mark"], BLUE), (f"{b * 100:.0f}", BLUE),
                                                    (f"{h * 100:.0f}", BLUE), f"{c['H']:.2f}")], 7.5)
            bk.table(x, yy + 2, [34, 24, 24], [
                ("Column", "", ("OK" if ok else "NG", GREEN if ok else RED)),
                ("P", "kg.", f"{c['P']:,.0f}"),
                ("เหล็กยืน", (f"{main.kind}{main.d}" if main else "-", BLUE), (str(main.n if main else 0), BLUE)),
                ("เหล็กปลอก", (f"1-{tie.kind}{tie.d}" if tie else "-", BLUE), (f"@{_sp(tie.s)}" if tie else "-", BLUE)),
                ("As", "cm²", f"{As:.2f}"), ("Ag", "cm²", f"{Ag:.2f}"), ("Pg", "", f"{Pg:.3f}"),
                ("Fc′", "ksc", f"{fc:.2f}"), (cap_lab, "", (f"{cap:,.0f}", RED))], 7.0)
            fl = "ตอม่อ" if c["floor"] < 0 else f"ชั้น {c['floor'] + 1}"
            bk.text(x, yy + 2 + 9 * 7.0, 82, 6, f"{fl}      Grid ({c['x']:.2f}, {c['y']:.2f})", 5.2)
            f_ = (sum(C.factors(b_)) / 2.0) or 1.0            # back to the load in use (no safety factor)
            # DL / LL unfactored (owner 17 Dec), in the first line — the card has room for three
            first = (f"DL {c['DL'] / 1000:,.2f} + LL {c['LL'] / 1000:,.2f} ตัน · M {c.get('M', 0.0) / f_:,.0f}"
                     if "DL" in c else
                     f"ลงเสา ≈ {c['P'] / f_ / 1000:,.1f} ตัน · M {c.get('M', 0.0) / f_:,.0f} กก.-ม.")
            bk.plain(x, yy + 9 + 9 * 7.0, 82, [first,
                                              f"รับแรงอัดล้วนได้ ≈ {cap / f_ / 1000:,.1f} ตัน",
                                              f"P + M + เสายาว ใช้ {r_c * 100:,.0f}% → "
                                              + ("ผ่าน" if ok else "ไม่ผ่าน")], ok, 4.4)


def fire_page(bk, data):
    """การทนไฟของโครงสร้างหลัก (กฎกระทรวง 2566 ข้อ 21–24, ประกาศ มท. 2567 ตาราง 17–18)."""
    from core import wanic_calc as C_
    from core import wanic_fire as FI
    req = FI.requirements(data)
    bk.page("การทนไฟของโครงสร้างหลัก (กฎกระทรวง 2566 ข้อ 21–24)", "Fire")
    use = next((th for k, th, _l, _n in C_.OCCUPANCY if k == req["use"]), "ยังไม่ได้เลือกประเภทการใช้อาคาร")
    from core import wanic_boxing as BXf
    if not any(f.get("rooms") for f in (data or {}).get("floors") or []) and BXf.job_facts(data):
        use = " · ".join(f_["use"] for f_ in BXf.job_facts(data))
    lines = [f"ประเภทการใช้อาคาร: {use} · {req['storeys']} ชั้น · สูง {req['height']:.2f} ม. · "
             f"พื้นที่รวม {req['area']:,.0f} ตร.ม."]
    lines += (["ต้องมีอัตราการทนไฟ: " + " · ".join(req["reasons"])] if req["applies"] else [])
    for f_, h in sorted(req["hours"].items(), reverse=True):
        t_, c_ = FI.MIN_THICKNESS[h]
        lines.append(f"ชั้น {f_ + 1}: ทนไฟ {h} ชม. — พื้นหนา ≥ {t_ / 10:.1f} ซม. · เสาด้านแคบ ≥ {c_ / 10:.0f} ซม. · "
                     f"ระยะหุ้มเสา ≥ {FI.COVER_COLUMN[h]} มม.")
    lines += req["notes"]
    lines += [(f"✗ {x[1]} ชั้น {x[2] + 1}: " if x[1] else "หมายเหตุ ") + x[6] for x in FI.checks(data)]
    y = 36
    for ln in lines:
        bk.text(12, y, 380, 6.5, ln, 5.6)
        y += 7.5


def seismic_detail_page(bk, data):
    """รายละเอียดเสริมเหล็กต้านแผ่นดินไหว (คู่มืออาคารขนาดเล็ก กรมโยธาฯ · กฎกระทรวง 2564) — only in the
    seismic law's area."""
    from core import wanic_seismic_detail as SD
    if not SD.applies(data):
        return
    rows = SD.checks(data)
    bk.page("เสริมเหล็กต้านแผ่นดินไหว (กฎกระทรวง 2564)", "Seismic")
    kinds = {"column": "เสา", "stump": "ตอม่อ", "beam": "คาน", "footing": "ฐานราก"}
    body = [("ชิ้นส่วน", "ชนิด", "รายละเอียดที่ต้องทำ / ผลตรวจ", "ผล")]
    for mark, kind, ok, text in rows:
        body.append((mark, kinds.get(kind, kind), text, ("ผ่าน", GREEN) if ok else ("ไม่ผ่าน", RED)))
    y = bk.table(10, 36, [24, 22, 320, 24], body, 7.0, left=True)
    for k_, ln in enumerate([
            "เสา: ด้านแคบ ≥ 20 ซม. · เหล็กยืน 1–6 % ≥ 4 เส้น Ø ≥ 12 มม. · ปลอก @≤ 10 ซม. ช่วง 50 ซม. บน-ล่างของ"
            "ทุกชั้น (กลาง ≤ 20 ซม.)",
            "เสา (ต่อ): ในข้อต่อคาน-เสา ≥ 3 ปลอก · ทาบเหล็ก ≥ 50 ซม.",
            "คาน (ช่วง ≤ 5 ม.): กว้าง ≥ 15 ซม. · เหล็ก ≥ 4 เส้น Ø ≥ 12 มม. · ปลอก @≤ 10 ซม. ช่วง 80 ซม. จาก"
            "หน้าเสาทั้งสองปลาย (กลาง ≤ 20 ซม.)",
            "ขอปลอกงอ 135° ปลายยื่น 6 เท่าของเหล็กปลอก ไม่น้อยกว่า 5 ซม. · ปลอก Ø ≥ 6 มม.",
            "ฐานรากแผ่หนา ≥ 20 ซม. ก้นฐานลึก ≥ 1.00 ม. · เหล็กเดือย (เหล็กยืนตอม่อ) ฝังในฐาน ≥ 45 ซม. "
            "นับส่วนตรงถึงตะแกรงล่าง + ขางอฉาก",
            "ฐานเข็ม: ยึดหัวเข็มเข้าฐานรับแรงด้านข้าง · ฝังหัวเข็ม ≥ 7.5 ซม. (เข็มกลุ่ม) / 15 ซม. (เข็มเดี่ยว) "
            "— กฎกระทรวงฐานราก 2566 ข้อ 22"]):
        bk.text(12, y + 4 + k_ * 6.5, 380, 6, ln, 5.2)


def _short(t: str) -> str:
    """A DL / LL text for a table cell: the figures without the working in brackets, the clause kept
    («ข้อ 11»); the member's page and the calc keep the whole text."""
    import re
    if not t:
        return "-"
    law = re.findall(r"ข้อ \d+", t)
    out = re.sub(r"\s*\([^()]*\)", "", t).strip()
    return out + (f" (ข้อ {', '.join(dict.fromkeys(x[4:] for x in law))})" if law and "ข้อ" not in out else "")


def list_page(bk: Book, title: str, tag: str, members):
    bk.page(title, tag)
    # DL / LL (owner 17 Dec «Dl. และ ll … ตามมาตรฐาน และ กฎหมาย กฎกระทรวง»): every member's unfactored loads
    rows = [("ชิ้นส่วน", "DL น้ำหนักคงที่", "LL น้ำหนักจร", "แรงที่กระทำ", "แรงที่รับได้", "อัตราส่วน", "อธิบายง่าย")]
    for m in members:
        if m.name.startswith("พื้นที่หลังคา"):                 # a quantity, not a strength check
            rows.append((m.name, "", "", m.demand, m.capacity, "-", ("ข้อมูลประกอบ", BLUE)))
            continue
        rows.append((m.name, _short(getattr(m, "dl", "")), _short(getattr(m, "ll", "")), m.demand, m.capacity,
                     f"{m.ratio:.2f}",
                     (f"ใช้กำลังไป {m.ratio * 100:,.0f} % · ผ่าน", GREEN) if m.ok
                     else (f"ใช้กำลังไป {m.ratio * 100:,.0f} % · ไม่ผ่าน", RED)))
    y = 34
    for chunk in range(0, len(rows), 30):
        y = bk.table(10, y, [84, 56, 48, 76, 64, 16, 40], rows[chunk:chunk + 30], 7.0, left=True)
        if chunk + 30 < len(rows):
            bk.page(title, tag)
            y = 34


#: the whole-building checks EX.fails runs (owner 28 Dec: the summary lists them as well as the cover)
EXTRA_TOPICS = ("เสริมเหล็กต้านแผ่นดินไหว (กฎกระทรวง 2564)", "ฐานรากรับโมเมนต์/แรงเฉือนที่โคนเสา",
                "คานคอดินรับโมเมนต์โคนเสา", "เสารับแรงด้านข้าง", "การเคลื่อนตัวระหว่างชั้น",
                "ชั้นอ่อน (ตาราง 12.3-2)", "การบิด (ตาราง 12.3-1)", "พื้นถ่ายแรง (Diaphragm)",
                "ผนังก่อ แรงตั้งฉากผนัง", "โครงข้อแข็ง (IMF/SMF)")


def extra_page(bk: Book, extra):
    """สรุปผลการตรวจทั้งอาคาร (review 28 Dec, owner «ทำเพิ่มได้เลย»): every whole-building check by topic —
    ผ่าน, or ไม่ผ่าน with each failing item under it — after the member summary."""
    if extra is None:
        return
    bk.page("สรุปผลการตรวจทั้งอาคาร (นอกเหนือจากรายชิ้นส่วน)", "SummaryBuilding")
    bad = {}
    for topic, text in extra:
        key = "โครงข้อแข็ง (IMF/SMF)" if topic.startswith("โครงข้อแข็ง") else topic
        bad.setdefault(key, []).append(text)
    n = sum(len(v) for v in bad.values())
    bk.text(12, 32, 380, 7, ("✓ การตรวจทั้งอาคารผ่านทุกหัวข้อ" if not n else
                             f"✗ การตรวจทั้งอาคารไม่ผ่าน {n} รายการ ใน {len(bad)} หัวข้อ — แก้ด้วยปุ่มออกแบบอัตโนมัติ/แก้ให้ผ่าน"),
            6.2, GREEN if not n else RED, bold=True)
    rows = [("หัวข้อการตรวจ", "ผล", "รายการที่ไม่ผ่าน")]
    for t in list(EXTRA_TOPICS) + [k for k in bad if k not in EXTRA_TOPICS]:
        items = bad.get(t) or []
        rows.append((t, ("ไม่ผ่าน", RED) if items else ("ผ่าน", GREEN),
                     ((" · ".join(items[:6]) + (f" และอีก {len(items) - 6}" if len(items) > 6 else "")), RED)
                     if items else "-"))
    y = 44
    for chunk in range(0, len(rows), 30):
        y = bk.table(10, y, [90, 24, 270], rows[chunk:chunk + 30], 7.0, left=True)
        if chunk + 30 < len(rows):
            bk.page("สรุปผลการตรวจทั้งอาคาร (นอกเหนือจากรายชิ้นส่วน)", "SummaryBuilding")
            y = 34


def dome_page(bk: Book, data):
    """โดมคลุมสนามกีฬา: the load from the sheet down to the soil, step by step, each step's numbers — the
    reader follows the load (owner 16 Dec «ไล่น้ำหนักได้ง่าย»)."""
    from core import wanic_dome as DM
    d = DM.design(data)
    if d["problems"]:
        return
    L, pk, col, pl, ft, br = d["L"], d["truss"]["pick"], d["column"], d["plate"], d["footing"], d["brace"]
    c = DM.COURTS[d["p"]["court"]]
    bk.page(f"{DM.title(d)} — ถ่ายน้ำหนัก หลังคา → ดิน"[:60], "DomePath")
    bk.text(12, 30, 380, 7, f"{c[0]} · อาคารกว้าง {L['span']:.2f} ม. ยาว {L['length']:.2f} ม. · {L['bays']} ช่วง @ "
            f"{L['bay']:.2f} ม. · เสาสูง {L['col_h']:.2f} ม. · โครงถักลึก {L['depth']:.2f} ม. สูงโค้ง {L['rise']:.2f} ม.",
            6.0, bold=True)
    sec = col["sec"]
    rows = [("ขั้น", "ชิ้นส่วน", "น้ำหนัก/แรงที่รับ", "ขนาดที่ใช้ · ผล")]
    pmax = max(r[5] for r in d["truss"]["rows"])
    steps = [
        ("1", "แผ่นหลังคา + แป", f"DL {d['dead']:.1f} + LL {d['live']:g} กก./ตร.ม. · ลมยก {d['uplift']:,.0f} กก./ตร.ม.",
         f"แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม. ช่วง {L['bay']:.2f} ม."),
        ("2", "แป → โครงถักโค้ง", f"แรงจุดที่ข้อต่อคอร์ดบน · ปฏิกิริยาที่ปลาย {d['truss']['Rd']:,.0f} กก. "
                              f"(ยก {d['truss']['Rup']:,.0f} กก.)",
         f"คอร์ดบน {pk['top'].label} · ล่าง {pk['bottom'].label} · โครงข่าย {pk['web'].label} · สูงสุด {pmax:.0%}"),
        ("3", "โครงถัก → เสา", f"P {col['P']:,.0f} กก. · H {col['H']:,.0f} กก. (ลม/แผ่นดินไหว) · M {col['M']:,.0f} กก.-ม.",
         f"เสา {sec.label} (เสายื่นจากฐาน K = {DM.K_COL:g})"),
        ("4", "เสา → แผ่นฐาน", f"แรงกดใต้แผ่น {pl['fp']:.1f} ≤ {pl['fp_all']:.1f} กก./ตร.ซม.",
         f"แผ่น {pl['N']:g}×{pl['B']:g} ซม. หนา {pl['t']} มม. · สลัก {pl['bolts']}"),
        ("5", "แผ่นฐาน → ฐานราก", f"N {ft['N']:,.0f} กก. · e {ft['e']:.2f} ม. ≤ a/6 = {ft['a'] / 6:.2f} ม.",
         f"F1 {ft['a']:.2f}×{ft['a']:.2f}×{ft['t']:.2f} ม. ลึก {ft['Df']:.2f} ม. · {ft['bars']} @ {ft['spacing']:.2f} ม."),
        ("6", "ฐานราก → ดิน", f"q {ft['q'] / 1000:.2f} ≤ {ft['q_all'] / 1000:.2f} ตัน/ตร.ม. · แรงยก {ft['up']:,.0f} ≤ "
                          f"{ft['hold']:,.0f} กก.", "ต้องทดสอบดินจริงก่อนก่อสร้าง"),
        ("7", "ค้ำยันทแยง (ช่วงหัว-ท้าย)", f"แรงดึง {br['T']:,.0f} กก. (ลมด้านสกัด)",
         f"Ø{br['rod']} มม. {br['bays']} ช่วงต่อปลาย"),
    ]
    rows += steps
    y = bk.table(10, 42, [16, 70, 150, 148], rows, 8.0, left=True)
    bk.plain(10, y + 4, 384, [
        f"ลมตามกฎกระทรวง 2566 {d['wind']:g} กก./ตร.ม. ที่ความสูงยอดโดม · แรงยกหลังคาโค้งตาม ASCE 7-16 รูป 27.3-3",
        f"แผ่นดินไหว SDS = {d['SDS']:.3f} · เสายื่น R = {DM.R_OCCS:g} · แรงด้านข้างต่อเสา = มากกว่าระหว่างลมกับแผ่นดินไหว",
        "โครงถักยึดหมุนปลายหนึ่ง อีกปลายรูยาวให้เลื่อนได้ → ไม่มีแรงถีบออกที่หัวเสา (เสารับแรงตั้ง + ลม/แผ่นดินไหวเท่านั้น)",
    ])


def PV_site(data) -> str:  # noqa: N802 — the province named on the page
    from core import wanic_province as PV
    p_ = PV.site_of(data)
    return f"จังหวัด{p_}" if p_ else "ยังไม่ได้เลือกจังหวัด — ใช้ลมเขตเมือง"


def boxing_page(bk: Book, data):
    """ค่ายมวย โครงข้อแข็ง: the load from the sheet to the soil, step by step, with the frame's three cases."""
    from core import wanic_boxing as BX
    d = BX.design(data)
    b, sec, ft, pl = d["best"], d["sec"], d["footing"], d["plate"]
    bk.page("ค่ายมวย — ถ่ายน้ำหนัก หลังคา → ดิน", "BoxingPath")
    bk.text(12, 30, 380, 7, f"ค่ายมวย{d['sz']['name']} · กว้าง {d['W']:.2f} ม. ยาว {d['L']:.2f} ม. · {d['bays']} ช่วง @ "
            f"{d['bay']:.2f} ม. · เสาสูง {d['H']:.2f} ม. · หลังคาลาด 1:10 สูงสันจั่ว {d['H'] + d['rise']:.2f} ม.", 6.0,
            bold=True)
    rows = [("ขั้น", "ชิ้นส่วน", "น้ำหนัก/แรงที่รับ", "ขนาดที่ใช้ · ผล"),
            ("1", "แผ่นหลังคา + แป", f"DL {d['dead']:.1f} + LL {d['live']:g} กก./ตร.ม. · ลมยก {d['uplift']:,.0f} กก./ตร.ม.",
             f"แป {d['purlin']['label']} @ {d['purlin']['spacing']:.2f} ม."),
            ("2", "แป → จันทัน (โครงข้อแข็ง)", "D + L · 0.75(D + L + W) · 0.6D + W (วิเคราะห์โครงด้วยวิธีสติฟเนส)",
             f"จันทัน {sec.label} ใช้ {b['rr']:.0%} · แอ่น {b['sag'] * 10:.1f} มม."),
            ("3", "จันทัน → เสา", f"เสาฐานหมุน Kx = 2.0 · Cb 1.75 · เซ {b['drift'] * 10:.1f} มม.",
             f"เสา {sec.label} ใช้ {b['rc']:.0%}"),
            ("4", "เสา → แผ่นฐาน", f"V {d['V']:,.0f} กก. · H {d['Hthrust']:,.0f} กก. · ยก {d['Vup']:,.0f} กก.",
             f"แผ่น {pl['N']:g}×{pl['B']:g} ซม. หนา {pl['t']} มม. · {pl['bolts']}"),
            ("5", "แผ่นฐาน → ตอม่อ", f"P {d['V']:,.0f} กก. + M = H × {ft['Df'] - ft['t']:.2f} ม. · ยก {d['Vup']:,.0f} กก.",
             f"ตอม่อ {d['con']['stub']['a']:.2f}×{d['con']['stub']['a']:.2f} ม. {d['con']['stub']['bars']} "
             f"ใช้ {d['con']['stub']['ratio']:.0%}"),
            ("6", "ตอม่อ → ฐานราก → ดิน", f"q {ft['q'] / 1000:.2f} ≤ {ft['q_all'] / 1000:.2f} ตัน/ตร.ม. · เลื่อนไถล "
             f"{ft['slide']:.0%}", f"F1 {ft['a']:.2f}×{ft['a']:.2f}×{ft['t']:.2f} ม. · {ft['bars']} @ {ft['spacing']:.2f} ม.")]
    y = bk.table(10, 42, [16, 70, 150, 148], rows, 8.0, left=True)
    bk.plain(10, y + 4, 384, [
        f"ลมตามกฎกระทรวง 2566 {d['wind']:g} กก./ตร.ม. ({PV_site(data)}) · ผนังด้านลม 0.8 · ด้านท้ายลม 0.5 · "
        "หลังคาแรงยก 0.9",
        "ฐานเสาเป็นจุดหมุน: ฐานรากรับแรงตั้ง แรงยก และแรงถีบออก (แรงเสียดทานใต้ฐาน FS 1.5)",
        "ราวแขวนกระสอบทรายตั้งบนพื้นเอง ไม่แขวนจากโครงหลังคา (แรงเหวี่ยงของกระสอบไม่เข้าโครงหลังคา)",
    ])


def reserve_page(bk: Book, members):
    """สรุปสำหรับเจ้าของอาคาร — how much more each member can take, in
    kg/m², kg per metre or tonnes per column / footing."""
    from core import wanic_calc as C2
    rows = [m for m in members if m.qty and m.qty_unit and not m.name.startswith("พื้นที่หลังคา")]  # a quantity (review 28 Dec)
    if not rows:
        return
    bk.page("สรุปกำลังสำรอง (อธิบายแบบเข้าใจง่าย)", "Reserve")
    bk.text(12, 32, 380, 7, "แรงที่ลงมา เทียบกับแรงที่ชิ้นส่วนรับได้ เมื่อหักลบกันแล้ว ยังรับน้ำหนักเพิ่มได้อีกเท่าไร "
            "(ค่าเป็นน้ำหนักใช้งาน — ไม่รวมตัวคูณความปลอดภัย)", 5.8, bold=True)
    y = 42
    for g, t, ok in C2.reserve_summary(members):
        bk.text(14, y, 380, 7, ("✓ " if ok else "✗ ") + t, 6.0, GREEN if ok else RED, bold=True)
        y += 8
    y += 4
    tab = [("ชิ้นส่วน", "อัตราส่วน", "รับเพิ่มได้อีก / เกินกำลัง")]
    for m in rows:
        tab.append((m.name, f"{m.ratio:.2f}", (m.reserve_text(), GREEN if m.ok else RED)))
    per = 22
    for k in range(0, len(tab) - 1, per):
        if k:
            bk.page("สรุปกำลังสำรอง (อธิบายแบบเข้าใจง่าย)", "Reserve")
            y = 34
        bk.table(10, y, [130, 30, 230], [tab[0]] + tab[1 + k:1 + k + per], 7.0, left=True)
    bk.text(12, 244, 290, 6, "คิดแบบเส้นตรง: ถ้าน้ำหนักเพิ่มเป็นสัดส่วน แรงในชิ้นส่วนเพิ่มตาม · พื้น = คน/ของวางเพิ่ม "
            "(น้ำหนักจร) · เสา/ฐานราก = น้ำหนักลงต่อต้น/ฐาน", 5.0)


def pile_page(bk: Book, data, b_):
    """เสาเข็ม: each type used by a footing mark — section, length, how the
    safe load was found, the numbers, and the marks on it."""
    from core import wanic_building as B2
    from core import wanic_pile as PL
    lib = B2.library_of(data)
    used = {}
    for m, sp in lib.items():
        if sp.get("kind") == "footing" and int(sp.get("piles") or 0) > 0:
            used.setdefault(PL.type_of_spec(sp), []).append(f"{m} ({int(sp['piles'])} ต้น)")
    if not used:
        return
    bk.page("เสาเข็ม (กำลังรับน้ำหนักต่อต้น)", "Pile")
    types = PL.types_of(data, b_)
    y = 34
    for k in ("P1", "P2"):
        if k not in used:
            continue
        t = types[k]
        c = PL.capacity(t)
        bk.text(12, y, 380, 8, f"เสาเข็ม {k} — {c['name']} ยาว {c['len']:.2f} ม. · {PL.METHODS[t.get('method', 'given')]}",
                7.0, BLUE, bold=True)
        y += 9
        for ln in c["lines"]:
            bk.text(16, y, 380, 6.5, ln, 5.8)
            y += 6.8
        if t.get("method") == "spt":                   # the course's table: Qa against the length (FS 3)
            cur = PL.spt_curve(t.get("log") or PL.EXAMPLE_LOG, t.get("section", "I18"), c["FS"])
            for i0 in range(0, len(cur), 12):
                bk.text(16, y, 380, 6.5, "Qa (ตัน) ตามความยาว: " + " · ".join(
                    f"{L_:g} ม. = {q_:,.1f}" for L_, q_ in cur[i0:i0 + 12]), 5.4)
                y += 6.8
            from core import wanic_pile_advice as PA
            for ok_, ln_ in PA.advise(t.get("log") or PL.EXAMPLE_LOG, t.get("section", "I18"), float(c["len"]),
                                      PL.SECTIONS.get(t.get("section", "I18"), PL.SECTIONS["I18"])[2]):
                bk.text(16, y, 380, 6.5, ("✔ " if ok_ else "⚠ ") + ln_, 5.2, INK if ok_ else RED)
                y += 6.4
        bk.text(16, y, 380, 7, f"ใช้กับฐานราก: {', '.join(used[k])}", 5.8, GREEN, bold=True)
        y += 13
    bk.text(12, 244, 380, 6, "Qa = Qult / FS (สถิต 2.0 · พลวัต 2.5 · สูตรการตอก 3.0 · ข้อมูลดิน 2.5 · SPT 3.0) และไม่เกินกำลังตัวเข็ม "
            "0.25 fc′ Ac · ผลทดสอบต้องมาจากเข็มทดสอบในพื้นที่จริง รับรองโดยวิศวกร", 5.0)


def stair_page(bk: Book, dz: dict, b_: dict):
    """บันได คสล.: the developed section along the walking line (steps,
    waist, landing, bars, supports), the step checks and every span."""
    mm, p = bk.mm, bk.p
    lay = dz["layout"]
    bk.page(dz["title"], "Stair")
    R_, g, w, t = lay["R"], lay["g"], lay["w"], dz["t"]
    # the developed section: flight 1, the landing, flight 2 (unfolded)
    segs = []                                          # (x0, run, z0, n, kind)
    x = 0.0
    for i, f in enumerate(lay["flights"]):
        if i == 1:
            segs.append((x, w, f["z0"], 0, "land"))
            x += w
        segs.append((x, f["L"], f["z0"], f["n"], "flight"))
        x += f["L"]
    Ltot, H = x, lay["H"]
    X0, Y0, Wd, Hd = 24.0, 124.0, 214.0, 82.0
    sc = min(Wd / max(Ltot, 0.1), Hd / max(H, 0.1))

    def P(xx, zz):
        return QPointF((X0 + xx * sc) * mm, (Y0 - zz * sc) * mm)
    p.setPen(QPen(INK, 1.4))
    p.setBrush(QColor(220, 220, 220, 120))
    cos = dz["cos"]
    for x0, run, z0, n, kind in segs:
        if kind == "land":
            p.drawRect(QRectF(P(x0, z0).x(), P(x0, z0).y(), run * sc * mm, t * sc * mm))
            bk.text(X0 + (x0 + run / 2) * sc - 15, Y0 - z0 * sc - 7, 30, 5, f"ชานพัก +{z0:.2f}", 4.6,
                    align=Qt.AlignCenter)
            continue
        r = R_
        poly = [P(x0, z0)]
        for k in range(n):
            poly += [P(x0 + k * g, z0 + (k + 1) * r), P(x0 + (k + 1) * g, z0 + (k + 1) * r)]
        tv = t / cos
        poly += [P(x0 + run, z0 + n * r - tv), P(x0, z0 - tv)]
        p.drawPolygon(QPolygonF(poly))
        # the main bars: along the soffit at the cover
        p.setPen(QPen(RED, 1.6))
        c = (C2_COVER + 0.006) / cos
        p.drawLine(P(x0, z0 - tv + c), P(x0 + run, z0 + n * r - tv + c))
        p.setPen(QPen(INK, 1.4))
    for x0, run, z0, n, kind in segs:
        if kind == "land":
            p.setPen(QPen(RED, 1.6))
            p.drawLine(P(x0, z0 - t + C2_COVER + 0.006), P(x0 + run, z0 - t + C2_COVER + 0.006))
            p.setPen(QPen(INK, 1.4))
            # the landing beam under the far edge
            bw, bh = 0.15, 0.35
            p.setBrush(QColor(180, 180, 180))
            p.drawRect(QRectF(P(x0 + run - bw, z0).x(), P(x0, z0).y(), bw * sc * mm, bh * sc * mm))
            bk.text(X0 + (x0 + run) * sc - 14, Y0 - (z0 - bh) * sc + 1, 30, 5, "คาน BS1", 4.6)
            p.setBrush(QColor(220, 220, 220, 120))
    # supports: the floor beams at the foot and the top
    p.setBrush(Qt.NoBrush)
    for xx, zz in ((0.0, -t / cos), (Ltot, H - t / cos)):
        c = P(xx, zz)
        p.drawPolygon(QPolygonF([c, c + QPointF(-2 * mm, 3.5 * mm), c + QPointF(2 * mm, 3.5 * mm)]))
    bk.text(10, Y0 + 6, 380, 6, f"รูปตัดตามแนวเดิน (คลี่) · ระยะราบรวม {Ltot:.2f} ม. · สูง {H:.2f} ม. · "
            f"{lay['n']} ลูกตั้ง × {R_ * 100:.1f} ซม. · ลูกนอน {g * 100:.0f} ซม. · หนา {t * 100:.0f} ซม.", 5.2)
    bk.text(10, Y0 + 12, 380, 6, f"เหล็กหลัก {dz['bars']} (เส้นแดง ด้านล่าง ตามลาด) · เหล็กกันร้าว {dz['temp']} ตามขวาง · "
            f"ระยะหุ้ม {C2_COVER * 100:.0f} ซม.", 5.2, RED)
    # the step checks
    rows = [("รายการ (กฎกระทรวง 55)", "ค่า", "เกณฑ์")]
    for a, v, lim, ok in dz["geo"]:
        rows.append((a, (v, GREEN if ok else RED), lim))
    bk.table(248, 34, [64, 34, 50], rows, 6.4, left=True)
    loads = [("น้ำหนัก (กก./ตร.ม.)", "ลาดเอียง", "ชานพัก"),
             ("คงที่", f"{dz['dead_inc']:,.0f}", f"{dz['dead_land']:,.0f}"),
             ("จร", f"{dz['ll']:,.0f}", f"{dz['ll']:,.0f}"),
             ("wu (1.4D + 1.7L)" if dz.get("sdm", True) else "w (D + L)", f"{dz['wu_inc']:,.0f}", f"{dz['wu_land']:,.0f}")]
    bk.table(248, 34 + 6.4 * len(rows) + 4, [64, 42, 42], loads, 6.4, left=True)
    # every span
    y = 150
    tab = [("ช่วง", "พาด ม.", "Mu กก.-ม./ม.", "φMn", "Vu กก./ม.", "φVc", "หนาขั้นต่ำ L/20", "As ใช้/ต่ำสุด ซม²/ม.",
            "อัตรา", "รับเพิ่มได้อีก / หมายเหตุ")]
    for f, m in zip(dz["flights"], dz["members"][1:1 + len(dz["flights"])]):
        tab.append((f"ช่วงที่ {f['i']} ({f['n']} ลูกตั้ง)", f"{f['span']:.2f}", f"{f['Mu']:,.0f}", f"{f['cap']:,.0f}",
                    f"{f['Vu']:,.0f}", f"{f['vc']:,.0f}", f"{f['t_min'] * 100:.1f} ซม.",
                    f"{dz['As']:.2f} / {dz['As_min']:.2f}", (f"{m.ratio:.2f}", GREEN if m.ok else RED),
                    ("; ".join(f["notes"]) or m.reserve_text(), GREEN if m.ok else RED)))
    if dz["beam"]:
        bm = dz["beam"]
        m = dz["members"][-1]
        tab.append(("คานรับชานพัก BS1", f"{bm['L']:.2f}", f"{bm['res'].Mmax:,.0f}", "", f"{bm['res'].Vmax:,.0f}", "",
                    "", "", (f"{bm['ratio']:.2f}", GREEN if m.ok else RED),
                    (f"{bm['text']} · w = {bm['w']:,.0f} กก./ม. · " + m.reserve_text(), GREEN if m.ok else RED)))
    bk.table(10, y, [42, 15, 23, 17, 21, 17, 27, 33, 13, 176], tab, 7.0, left=True)
    bk.text(12, 244, 380, 6, "ท้องบันไดออกแบบเป็นพื้นทางเดียวพาดตามแนวบันได (ชานพักพาดรวมกับช่วงบันได รับด้วยคาน BS1) · "
            "M = wL²/8 · เหล็กกันร้าว ≥ 0.0025bt (SR24) / 0.0018bt (SD40)", 4.6)


C2_COVER = 0.020


def column_capacity(spec, b_) -> float:
    """The axial load a column can take (factored, kg) — as the column cards."""
    fc = b_["fc"]
    b, h = float(spec.get("b", 0.2)), float(spec.get("h", 0.2))
    main = R.parse_bar(spec.get("main"))
    Ag = b * h * 1e4
    As = (main.n * main.area) if main and main.n else 0.0
    if b_["method"] == "SDM":
        return 0.80 * C.phi(b_, "tied") * (0.85 * fc * (Ag - As) + C.fy_of(main, b_) * As)
    return 0.85 * Ag * (0.25 * fc + C.wsd_fs_col(C.fy_of(main, b_)) * (As / Ag if Ag else 0.0))


def checkload_page(bk: Book, res_all, data):
    """Checkload — Wcol, Wcol-Area and Wfloor of every ground-floor column."""
    from core import wanic_calc as C2
    try:
        ck = C2.checkload(data, res_all)
    except Exception:                                # noqa: BLE001 - the page is optional
        return
    if not ck["rows"]:
        return
    lo, hi = ck["range"]
    head = ("เสา", "ตำแหน่ง", "พื้นที่รับ ตร.ม.", "Wcol ตัน", "Wcol-Area ตัน", "ต่าง %", "Wfloor กก./ตร.ม.",
            "เสารับได้ ตัน", "ใช้ไป %", "ผล")
    b_ = res_all["basis"]
    caps = {}                                         # (x, y) of a ground-floor column → its capacity in use, tonnes
    f_ = (sum(C2.factors(b_)) / 2.0) or 1.0
    for c in res_all.get("cards") or []:
        if c["floor"] == 0:
            caps[(round(c["x"], 2), round(c["y"], 2))] = column_capacity(c["spec"], b_) / f_ / 1000.0
    per = 24
    rows = ck["rows"]
    for k in range(0, len(rows), per):
        bk.page("ตรวจน้ำหนักลงเสา (Checkload)", "Checkload")
        bk.text(12, 32, 380, 7, f"น้ำหนักลงเสาชั้นล่างรวม {ck['total'] / 1000:,.1f} ตัน · พื้นที่รับรวม {ck['area']:,.1f} ตร.ม. "
                f"(ทุกชั้น + หลังคา) · เฉลี่ย {ck['mean']:,.0f} กก./ตร.ม. (บ้าน คสล. ทั่วไป {lo:,.0f}–{hi:,.0f})",
                6.0, bold=True)
        tab = [head]
        for r in rows[k:k + per]:
            col = GREEN if r["ok"] and r["note"] == "ปกติ" else ORANGE if r["ok"] else RED
            cap = caps.get((round(r["x"], 2), round(r["y"], 2)))
            use = r["W"] / 1000.0 / cap * 100 if cap else None
            tab.append((r["mark"], f"({r['x']:.2f}, {r['y']:.2f})", f"{r['A']:,.2f}", f"{r['W'] / 1000:,.2f}",
                        f"{r['WA'] / 1000:,.2f}", f"{r['diff']:+.0f}", f"{r['Wf']:,.0f}",
                        f"{cap:,.1f}" if cap else "—",
                        (f"{use:,.0f}", GREEN if use <= 100 else RED) if use is not None else "—", (r["note"], col)))
        y = bk.table(10, 42, [16, 30, 30, 22, 30, 18, 34, 28, 20, 156], tab, 6.6, left=True)
        if k == 0:
            heavy = max(rows, key=lambda r: r["W"])
            cap = caps.get((round(heavy["x"], 2), round(heavy["y"], 2)))
            bk.plain(12, y + 3, 380, [
                "อธิบายง่าย: Wcol คือน้ำหนักจริงที่ลงเสาแต่ละต้น (ตัน) · «เสารับได้» คือน้ำหนักที่เสาต้นนั้นรับได้ "
                "(ไม่รวมค่าความปลอดภัย) · «ใช้ไป %» ไม่เกิน 100 = เสารับได้",
                f"เสาที่รับน้ำหนักมากที่สุด {heavy['mark']} ที่ ({heavy['x']:.2f}, {heavy['y']:.2f}): น้ำหนักที่กระทำ "
                f"{heavy['W'] / 1000:,.1f} ตัน" + (f" · รับได้ {cap:,.1f} ตัน · ใช้กำลังไป {heavy['W'] / 1000 / cap * 100:,.0f} %"
                                                   if cap else "")],
                bool(cap) and heavy["W"] / 1000 <= cap, 5.4)
        y_n = y + (22 if k == 0 else 3)
        bk.text(12, y_n, 380, 6, "Wcol = น้ำหนักใช้งานที่ลงเสาจากการคำนวณคาน · Wcol-Area = พื้นที่รับ × ค่าเฉลี่ยทั้งอาคาร · "
                "Wfloor = Wcol ÷ พื้นที่", 5.0)
        bk.text(12, y_n + 6, 380, 6, "ค่าที่ต่างมากแสดงว่ามีน้ำหนักพิเศษหรือข้อมูลผิด ควรตรวจทาน", 5.0)


def advice_page(bk: Book, res_all, data):
    """รายการที่ไม่ผ่าน และคำแนะนำ — what to add, where, for each failing
    member; then the change of each library mark that makes all pass."""
    from core import wanic_advice as AD
    tips = AD.advise(res_all, data)
    if not tips:
        return
    bk.page("รายการที่ไม่ผ่าน และคำแนะนำการแก้ไข", "Advice")
    y = 34
    for name, lines in tips:
        if y > 228:
            bk.page("รายการที่ไม่ผ่าน และคำแนะนำการแก้ไข", "Advice")
            y = 34
        bk.text(12, y, 380, 6.5, f"✗ {name}", 5.8, RED, bold=True)
        y += 6.5
        for ln in lines:
            if y > 234:
                bk.page("รายการที่ไม่ผ่าน และคำแนะนำการแก้ไข", "Advice")
                y = 34
            bk.text(20, y, 372, 6, f"→ {ln}", 5.4)
            y += 6
        y += 1.5
    try:
        import copy
        trial = copy.deepcopy(data)
        done = AD.apply_fixes(trial)
    except Exception:                                    # noqa: BLE001
        done = []
    if done:
        if y > 200:
            bk.page("รายการที่ไม่ผ่าน และคำแนะนำการแก้ไข", "Advice")
            y = 34
        y += 4
        # what the fix would give, checked the way this book checks (owner 30 Dec: «✗ CF3» above and «ผ่านทุก
        # รายการ» below read as one contradicting the other — the book's footings carry the lateral moments)
        try:
            from core import wanic_calc_cards as CC_
            res_t = C.analyse(trial)
            CC_.attach_lateral_moments(res_t, trial)
            left = len(AD.advise(res_t, trial))
        except Exception:                                # noqa: BLE001
            left = -1
        head = ("สรุปการแก้ตามเบอร์ เมื่อกด «แก้ให้ผ่าน» ก่อนพิมพ์ (คำนวณซ้ำแล้วผ่านทุกรายการ):" if left == 0 else
                f"สรุปการแก้ตามเบอร์ เมื่อกด «แก้ให้ผ่าน» (คำนวณซ้ำแล้วยังไม่ผ่าน {left} รายการ — ให้วิศวกรออกแบบเฉพาะ):"
                if left > 0 else "สรุปการแก้ตามเบอร์ เมื่อกด «แก้ให้ผ่าน» (ต้องคำนวณซ้ำเพื่อยืนยัน):")
        bk.text(12, y, 380, 7, head, 6.2, GREEN if left == 0 else RED, bold=True)
        y += 8
        for t in done:
            if y > 234:                                  # clear of the footer note at 244
                bk.page("รายการที่ไม่ผ่าน และคำแนะนำการแก้ไข", "Advice")
                y = 34
            bk.text(20, y, 372, 6, f"• {t}", 5.4)
            y += 6
    bk.text(12, 244, 290, 6, "คำแนะนำคิดตามเกณฑ์เดียวกับรายการคำนวณ (วสท. 011008 / ACI 318 · AISC ASD) — "
            "ผู้ออกแบบต้องตรวจและยืนยันก่อนใช้", 5.0)


def make_book(res_all, data, path, info: dict, critical: bool = False, part: str = "all") -> int:
    """Write the booklet; returns the number of pages. ``critical``: only the
    most stressed beam / column / slab / footing of each mark (a shorter book
    for the permit). The pages go from the roof down to the piles, with a
    contents page — the book is laid out twice: once to learn where each
    chapter starts, once to write it."""
    import os
    import tempfile
    from core import wanic_calc_cards as CC
    CC.attach_lateral_moments(res_all, data)
    if critical:
        res_all = CC.critical_members(res_all)
    fd, tmp = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        starts = _write(res_all, data, tmp, info, critical, None, part)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    starts = {k: v + 1 for k, v in starts.items() if k != "_n"}     # the contents page comes in front
    # written beside the target, then renamed when whole (owner 30 Dec: a book of 130 pages cut off mid-page —
    # no trailer, it would not open): a failure leaves the old file as it was, never half a book
    part_path = f"{path}.part"
    try:
        n = _write(res_all, data, part_path, info, critical, starts, part)["_n"]
        os.replace(part_path, path)
    finally:
        if os.path.exists(part_path):
            try:
                os.remove(part_path)
            except OSError:
                pass
    return n


def has_carport(res_all) -> bool:
    return any(m.group == "carport" for m in (res_all or {}).get("members") or [])


def _write(res_all, data, path, info, critical, starts, part="all") -> dict:
    """``part``: "all" the whole job · "building" the building without its car port · "carport" the car port's
    own book (owner 20 Dec «รายการคำนวณโรงจอดรถ แยกเป็นเล่มที่ 2»)."""
    if part == "carport":
        return _write_carport(res_all, data, path, info, starts)
    apart = part == "building" and has_carport(res_all)
    if part == "building":
        res_all = dict(res_all, members=[m for m in res_all["members"] if m.group != "carport"])
        if res_all.get("_all_members"):
            res_all["_all_members"] = [m for m in res_all["_all_members"] if m.group != "carport"]
    b_ = res_all["basis"]
    fc = b_["fc"]
    from core import wanic_calc_cards as CC
    bk = Book(path, info)
    bk.carport_apart = apart
    from core import wanic_building as B2
    try:
        bk.n_floors = max(int(B2.elements(data)["n"]), 1)
    except Exception:                                # noqa: BLE001
        bk.n_floors = 1
    # what the cover shows: the storeys, piles or none, a car port or none, the design method (review 23 Dec:
    # a one-storey house on pad footings had a two-storey house on piles on its cover and «SDM» for WSD)
    try:
        bk.has_piles = any(sp.get("kind") == "footing" and int(sp.get("piles") or 0) > 0
                           for sp in B2.library_of(data).values())
    except Exception:                                # noqa: BLE001
        bk.has_piles = True
    bk.has_carport = has_carport(res_all) or apart
    bk.has_dome = any(m.group == "dome" for m in (res_all or {}).get("members") or [])
    bk.has_boxing = any(m.group == "boxing" for m in (res_all or {}).get("members") or [])
    bk.method = str(b_.get("method") or "SDM")
    # a sports dome / boxing camp on its own: a steel building's cover (review 30 Dec)
    bk.steel_only = bool(B2.stand_alone_job(data)) and not any(f.get("rooms") for f in (data or {}).get("floors") or [])
    try:
        from core import wanic_boxing as BXc
        bk.arch_only = bk.steel_only and not (BXc.enabled(data) and BXc.params_of(data)["frame"] == "portal")
    except Exception:                                # noqa: BLE001
        bk.arch_only = False
    at = {}
    last = []

    def chapter(key=None):
        """A chapter starts on the next page; the one before is dropped when
        it wrote no page (a flat roof, no piles)."""
        if last and bk.n < at[last[-1]]:
            del at[last.pop()]
        if key:
            at[key] = bk.n + 1
            last.append(key)
    try:                                               # the checks that are not a member card (review 28 Dec)
        from core import wanic_extra_checks as EX
        res_all = dict(res_all, extra=EX.fails(data))
    except Exception:                                  # noqa: BLE001
        pass
    cover(bk, res_all)
    if starts is not None:
        contents_page(bk, starts)
    designer_page(bk, data, b_)
    basis_page(bk, b_)
    combos_page(bk)
    load_path_page(bk, res_all)
    # โครงข้อแข็งตามแนวกริด (owner 15 Dec, the ไม้ขาว set pp. 8–46): every grid line as a plane frame
    try:
        from core import wanic_frame_line as FL
        FL.pages(bk, data, res_all)
    except Exception:                                # noqa: BLE001 - the rest of the book still prints
        pass
    loads_page(bk, b_, data)
    standards_page(bk, data)
    # 0 the key plans of every floor, the footing plan and the controlled-work check (course review 9 Dec)
    from core import wanic_calc_plans as KP
    chapter("plans")
    KP.control_page(bk, data, res_all, b_)
    KP.key_plan_pages(bk, res_all, data)
    KP.footing_plan_page(bk, res_all, data)
    # 1 roof: the roof members, the truss, the purlins, the steel frame
    # the load trace, step by step from the roof to the piles (owner 16 Dec «แต่ละจุดที่ส่งถ่ายน้ำหนักให้เขียน
    # ขั้น … รับน้ำหนักมาจากชุดหลังคา ลงบนเสาบน มีกี่กิโลกรัม … เสารับน้ำหนักได้กี่กิโลกรัม และถ่ายน้ำหนักไปไหนต่อ»)
    chapter("trace")
    try:
        from core import wanic_calc_trace as TR
        TR.pages(bk, res_all, data)
    except Exception:                                # noqa: BLE001 - the rest of the book still prints
        pass
    KP.column_load_pages(bk, res_all, data)
    # 1 roof: the roof members, the truss, the purlins, the steel frame
    chapter("roof")
    CC.roof_page(bk, res_all)
    if (data or {}).get("truss"):
        from core import wanic_truss as T
        from core.wanic_truss_view import truss_pages
        try:
            tp, td = T.design_of(data)
            truss_pages(bk, tp, td)
        except ValueError:
            pass
    if (data or {}).get("purlin"):
        from core import wanic_purlin as PU
        from core.wanic_purlin_view import purlin_pages
        pp, pr = PU.design_of(data)
        purlin_pages(bk, pp, pr)
    if (data or {}).get("steel"):
        from core import wanic_steel as S
        from core.wanic_steel_view import steel_pages
        steel_pages(bk, S.design_building(data))
    # แรงกระทำ – แรงปฏิกิริยา (owner 10 Dec «แผ่นกราฟ … พฤติกรรมแรงแอกชั่น และ รีแอกชั่น»): free body, V, M, deflection
    from core import wanic_calc_fbd as FBD
    FBD.pages(bk, res_all["members"], {"roof"}, "แรงกระทำ–แรงปฏิกิริยา — โครงหลังคา", "RoofFBD", 10)
    # 2… then level by level, the way the load goes down (owner 16 Dec «จัดเรียงหน้ารายงานใหม่ ให้เรียง
    # เริ่มต้นตั้งแต่หลังคา ถึงฐานราก»): the slabs and the stairs of a floor, the beams they rest on, the
    # columns under those beams — the roof beams first, the ground beams and the stumps last
    nf = bk.n_floors
    lvl_of = (lambda m: 0 if m.diagram.ground else min(int(m.diagram.level), nf))   # noqa: E731
    beams_all = [m for m in res_all["members"]
                 if m.group == "beam" and m.diagram is not None and hasattr(m.diagram, "spec")]
    slab_common = 1 if nf > 1 else 0                  # the slab notes once, after the first floor slab cards
    for lv in range(nf, -1, -1):
        chapter(f"lv{lv}")
        if lv < nf:
            CC.slab_pages(bk, res_all, data, critical, floors={lv})
            for dz in res_all.get("stairs") or []:
                if int(dz.get("floor", 0)) + 1 == lv and (not critical or not all(m.ok for m in dz["members"])):
                    stair_page(bk, dz, b_)
            if lv == slab_common:
                precast_page(bk, res_all, data)
                detail_page(bk, "slab", data, res_all)
                behaviour_pages(bk, [m for m in res_all["members"] if m.group == "slab"], "พฤติกรรมแรง — พื้น",
                                "SlabLoad")
                if (data or {}).get("flatslab"):
                    from core import wanic_flatslab as FS
                    from core.wanic_flatslab_view import flatslab_pages
                    fp, fr = FS.design_of(data)
                    flatslab_pages(bk, fp, fr)
        lv_beams = [m for m in beams_all if lvl_of(m) == lv]
        beam_pages(bk, res_all, b_, fc, nf, levels={lv} if lv < nf else set(range(nf, nf + 9)))
        if lv_beams:
            bk.fbd_k = getattr(bk, "fbd_k", 0) + FBD.pages(
                bk, lv_beams, {"beam"},
                f"แรงกระทำ–แรงปฏิกิริยา — คาน{'คอดิน' if lv == 0 else 'หลังคา' if lv == nf else f'ชั้น {lv + 1}'}",
                "BeamFBD", 4, getattr(bk, "fbd_k", 0) + 1)
        if lv == 0:
            # คานอิสระ / คานยื่น / พื้นที่คานอิสระแบ่ง (owner, 2 Dec): every one of them on its own page
            free_ms = [m for m in res_all["members"] if "อิสระ" in m.name]
            if free_ms:
                list_page(bk, "คานอิสระ คานยื่น และพื้นที่แบ่งด้วยคานอิสระ", "Free", free_ms)
        column_pages(bk, res_all, b_, fc, floors={lv - 1})
        if lv == 0:
            detail_page(bk, "column", data, res_all)
    chapter("footing")
    CC.footing_pages(bk, res_all, data, critical)
    CC.footing_afes_pages(bk, res_all, data)          # the AFES sheet of the real set, one per mark
    detail_page(bk, "footing", data, res_all)
    behaviour_pages(bk, [m for m in res_all["members"] if m.group == "footing"], "พฤติกรรมแรง — ฐานราก",
                    "FootLoad")
    chapter("pile")
    pile_page(bk, data, b_)
    # 7 lateral, 8 summary
    from core import wanic_lateral as LT
    if LT.wanted(data):
        from core.wanic_lateral_view import lateral_pages
        chapter("lateral")
        lat_ = LT.analyse(data)
        lateral_pages(bk, lat_)
        from core.wanic_lateral_view import footing_pages
        footing_pages(bk, lat_)
        # the ductile frame's detailing (IMF / SMF) and the whole building's checks (owner 26 Dec «ทำทั้งหมด»)
        from core import wanic_eq_global as EQG, wanic_eq_pages as EQP, wanic_eq_rc as EQR
        EQP.frame_pages(bk, EQR.report(data))
        EQP.building_pages(bk, EQG.report(data, lat_))
    chapter()                                         # the pile chapter only when it wrote a page (10 Dec review)
    fire_page(bk, data)
    seismic_detail_page(bk, data)
    ms = res_all["members"]
    cp = [m for m in ms if m.group == "carport"]
    if cp:                                            # โรงจอดรถแยกจากตัวอาคาร (owner, 8 Dec)
        chapter("carport")
        list_page(bk, "โรงจอดรถ — แป คาน เสา ฐานราก แรงยกจากลม", "CarPort", cp)
        FBD.pages(bk, cp, {"carport"}, "แรงกระทำ–แรงปฏิกิริยา — โรงจอดรถ", "CarPortFBD", 4)
    dm_ = [m for m in ms if m.group == "dome"]
    if dm_:                                           # โดมคลุมสนามกีฬา (owner 28 Dec)
        chapter("dome")
        from core import wanic_dome as DM_b
        for j_ in DM_b.jobs(data) or [data]:           # the dome and the boxing camp's arched truss, a page each
            dome_page(bk, j_)
        list_page(bk, "โดมคลุมสนาม — แป โครงถัก เสา แผ่นฐาน ฐานราก ค้ำยัน", "Dome", dm_)
    bx_ = [m for m in ms if m.group == "boxing"]
    if bx_:                                           # ค่ายมวย โครงข้อแข็ง (owner 29 Dec)
        chapter("boxing")
        boxing_page(bk, data)
        list_page(bk, "ค่ายมวย — แป จันทัน เสา แผ่นฐาน ฐานราก ค้ำยัน ราวกระสอบทราย", "Boxing", bx_)
    chapter("summary")
    # «เฉพาะแนววิกฤต» prints one card per beam mark and level; the summary still lists every beam line,
    # so each can be traced to its numbers (10 Dec review: the other lines could not be checked)
    list_page(bk, "สรุปผลการตรวจสอบทุกชิ้นส่วน" + (" (คานครบทุกแนว)" if critical else ""), "Summary",
              res_all.get("_all_members") or ms)
    extra_page(bk, res_all.get("extra"))
    reserve_page(bk, ms)
    checkload_page(bk, res_all, data)
    advice_page(bk, res_all, data)
    chapter()
    at["_n"] = bk.n
    bk.close()
    return at


def _write_carport(res_all, data, path, info, starts) -> dict:
    """เล่มที่ 2 — โรงจอดรถแยกจากตัวอาคาร: the same cover, designer, basis and standards as the building's book,
    then the car port from its purlins down to its footings (the members, the forces, the summary)."""
    from core import wanic_calc_fbd as FBD
    b_ = res_all["basis"]
    cp = [m for m in res_all["members"] if m.group == "carport"]
    info = dict(info, project=(str(info.get("project") or "") + " — โรงจอดรถ (เล่มที่ 2)").strip(" —"))
    bk = Book(path, info)
    bk.n_floors = 1
    at = {}
    cover(bk, dict(res_all, members=cp))
    if starts is not None:
        contents_page(bk, starts)
    designer_page(bk, data, b_)
    basis_page(bk, b_)
    combos_page(bk)
    loads_page(bk, b_, data)
    standards_page(bk, data)
    at["carport"] = bk.n + 1
    list_page(bk, "โรงจอดรถ — แป คาน เสา ฐานราก แรงยกจากลม", "CarPort", cp)
    FBD.pages(bk, cp, {"carport"}, "แรงกระทำ–แรงปฏิกิริยา — โรงจอดรถ", "CarPortFBD", 4)
    at["summary"] = bk.n + 1
    list_page(bk, "สรุปผลการตรวจสอบทุกชิ้นส่วน — โรงจอดรถ", "Summary", cp)
    reserve_page(bk, cp)
    at["_n"] = bk.n
    bk.close()
    return at
