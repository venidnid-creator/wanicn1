# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The building model as a 2D drawing set (แบบก่อสร้าง), sheet by sheet.

Laid out like the standard house drawings of the Department of Public
Works and Town & Country Planning that the user studied: A3 landscape
sheets at 1:100 with a title column on the right (project, sign-off boxes
for architect and engineers, sheet title, scale, date, drawing number and
sheet code), and the same sheet families:

* **A** — สถาปัตยกรรม: index and notes, site plan, floor plans, roof plan,
  elevations, sections, door/window and finish schedules, enlarged
  bathroom plans;
* **S** — โครงสร้าง: notes, foundation plan, beam/slab plans per level,
  roof framing plan, footing/column/beam/slab schedules;
* **SN** — สุขาภิบาล: notes and symbols, sanitary plans;
* **EE** — ไฟฟ้า: notes, symbols and load schedule, lighting/power plans;
* **M** — เครื่องกล: notes, ventilation/air-conditioning plan.

Everything is drawn from the building data (:func:`core.wanic_building
.elements`), not from the 3D mesh, so plans, elevations and sections agree
with the BOQ.  The output is a list of :class:`Sheet` — vector items in
paper millimetres (y up) — that :func:`dxf_bytes` writes as DXF and the
panel prints to PDF.

Pure Python: no Qt.
"""
from __future__ import annotations

import datetime
import os
import math
import re

from core import wanic_building as B
from core import wanic_catalog as CAT
from core.wanic_sign import FULL, NAME, ROLE

#: A3 landscape, millimetres.
PAPER = (420.0, 297.0)
MARGIN = 10.0
TB_W = 62.0                       # title column width
SCALES = (50, 75, 100, 125, 150, 200, 250, 300)
PLAN_SCALES = (100, 125, 150, 200, 250, 300)    # plans: 1:100 as standard

LAYERS = {
    "frame": 7, "title": 7, "wall": 7, "cut": 7, "column": 7, "grid": 1,
    "dim": 3, "text": 7, "door": 4, "window": 4, "fixture": 6, "roof": 5,
    "struct": 2, "rebar": 1, "hidden": 8, "pipe": 4, "elec": 6, "hatch": 8,
    "mech": 5, "mask": 7, "maskt": 7,
    # the site map (road set): road yellow, PI cyan, start/end red, labels white
    "sat": 2, "satpi": 4, "satred": 1, "sattext": 7, "satgrid": 8, "halo": 8, "photo": 8,
}


# ---------------------------------------------------------------------------
# Sheet and primitives
# ---------------------------------------------------------------------------

class Sheet:
    """One drawing sheet: vector items in paper mm (origin lower left)."""

    def __init__(self, code: str, title: str, scale: str = "-",
                 group: str = "A"):
        self.code, self.title, self.scale, self.group = code, title, scale, \
            group
        self.items: list = []
        self.number = 0
        self.colors: dict = {}           # layer → (r, g, b) for the PDF pen

    # primitives — every one carries its layer and line weight (mm)
    def line(self, a, b, layer="wall", w=0.25, dash=False):
        self.items.append(("line", (a[0], a[1], b[0], b[1]), layer, w, dash))

    def poly(self, pts, layer="wall", w=0.25, closed=True, dash=False):
        if len(pts) >= 2:
            self.items.append(("poly", [tuple(p) for p in pts], layer, w,
                               closed, dash))

    def rect(self, x0, y0, x1, y1, layer="frame", w=0.25, dash=False):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, w, True,
                  dash)

    def fill(self, pts, layer="hatch", gray=0.6, rgb=None):
        """A filled polygon: grey level, or ``rgb`` (0–255) in the PDF."""
        it = ("fill", [tuple(p) for p in pts], layer, gray)
        self.items.append(it + (tuple(rgb),) if rgb else it)

    def image(self, box, data: bytes, layer="image"):
        """A picture (PNG/JPEG bytes) stretched over ``box`` (x0, y0, x1, y1)
        -- printed in the PDF under everything else; a DXF keeps only the
        lines drawn over it."""
        self.items.append(("image", tuple(box), layer, data))

    def circle(self, c, r, layer="grid", w=0.25):
        self.items.append(("circle", (c[0], c[1], r), layer, w))

    def arc(self, c, r, a0, a1, layer="door", w=0.18):
        """Arc from angle a0 to a1 (degrees, counter-clockwise)."""
        self.items.append(("arc", (c[0], c[1], r, a0, a1), layer, w))

    def text(self, p, s, h=2.5, align="left", layer="text", bold=False,
             angle=0.0):
        """``align``: left / center / right, at the baseline (y)."""
        if s is None or str(s) == "":
            return
        self.items.append(("text", (p[0], p[1]), str(s), h, align, layer,
                           bold, angle))

    def count(self, kind=None, layer=None) -> int:
        return sum(1 for it in self.items
                   if (kind is None or it[0] == kind) and
                   (layer is None or it[2 if it[0] != "text" else 5] ==
                    layer))

    def texts(self) -> list[str]:
        return [it[2] for it in self.items if it[0] == "text"]


class View:
    """Model metres → paper mm: ``p = origin + (m - m0) / scale * 1000``."""

    def __init__(self, sheet, scale, m0, origin):
        self.sh, self.k = sheet, 1000.0 / scale
        self.m0, self.o = m0, origin

    def __call__(self, x, y):
        return (self.o[0] + (x - self.m0[0]) * self.k,
                self.o[1] + (y - self.m0[1]) * self.k)

    def len(self, v):
        return v * self.k


#: «PDF แบบ 2D + ภาพ 3D»: the 2-D drawings at 1:100 (the owner, 27 Nov: «แก้ไขมาตราส่วนให้เป็น 1:100
#: ทั้งหมด … ภาพที่ออกมาเล็กมาก») — never a larger scale than this while it is set
_SCALE_FIX = None



def roof_label(tile: str, n: int = 38) -> str:
    """«หลังคา<วัสดุ>» without «หลังคาหลังคา…» when the material's own name starts with หลังคา (16 Dec)."""
    t = str(tile or "")
    return t[:n + 6] if t.startswith("หลังคา") else f"หลังคา{t[:n]}"


def _top_label(E) -> str:
    """The top level of the roof: «ระดับหลังอกไก่» where there is a ridge, «ระดับหลังคาสูงสุด» on a lean-to
    or a flat roof (owner's บ้านญี่ปุ่น 16 Dec: a เพิงหมาแหงน has no อกไก่)."""
    r = str((E.get("settings") or {}).get("roof") or "")
    return "ระดับหลังคาสูงสุด" if r in ("shed", "flat", "slab", "lean") else "ระดับหลังอกไก่"


def ceiling_under(E, k) -> float:
    """The clear height's top over floor ``k`` (absolute): the ceiling board's underside. Under a lean-to the
    board lies on the roof beams (B.ceiling_z = H + 9 mm, its top), so the room is H clear, not «3009» /
    «+3.01» (owner's บ้านญี่ปุ่น 16 Dec); elsewhere the board hangs at the beams' underside, the nominal."""
    from core import wanic_building as B
    z = B.ceiling_z(E, k)
    if k == E["n"] - 1 and E["settings"].get("roof") == "shed" and not E["settings"].get("roof_slab"):
        z -= 0.009
    return z


def fit_scale(extent_m, box_mm, choices=SCALES) -> int:
    """The largest standard scale whose drawing of ``extent_m`` (w, h in
    metres) fits ``box_mm`` (1:100 first while ``_SCALE_FIX`` is set)."""
    global _LAST_SCALE
    if _SCALE_FIX:
        choices = tuple(c for c in choices if c >= _SCALE_FIX) or choices
    w, h = max(extent_m[0], 1e-6), max(extent_m[1], 1e-6)
    for s in choices:
        if w * 1000 / s <= box_mm[0] and h * 1000 / s <= box_mm[1]:
            _LAST_SCALE = max(_LAST_SCALE or 0, s)
            return s
    _LAST_SCALE = max(_LAST_SCALE or 0, choices[-1])
    return choices[-1]


#: the largest scale denominator a sheet's drawing used (to tell 1:100 from smaller)
_LAST_SCALE = None


# ---------------------------------------------------------------------------
# Title block (the right-hand column)
# ---------------------------------------------------------------------------

#: Sign-off boxes down the column, as on the standard drawings.
SIGN_ROLES = [("สถาปัตยกรรม", "", "สถาปนิก"),
              ("วิศวกรรม", "โครงสร้าง", "วิศวกร"),
              ("วิศวกรรม", "สุขาภิบาล", "วิศวกร"),
              ("วิศวกรรม", "ไฟฟ้า", "วิศวกร"),
              ("วิศวกรรม", "เครื่องกล", "วิศวกร")]


def frame(sh: Sheet, info: dict, total: int, roles=None):
    """The title column; ``roles`` replaces the sign-off boxes
    (``[(line1, line2, title)]``)."""
    W, H = PAPER
    m = MARGIN
    sh.rect(m, m, W - m, H - m, "frame", 0.5)
    x0, x1 = W - m - TB_W, W - m
    sh.line((x0, m), (x0, H - m), "frame", 0.5)
    cx = (x0 + x1) / 2
    y = H - m

    def band(hgt, w=0.25):
        nonlocal y
        y -= hgt
        sh.line((x0, y), (x1, y), "title", w)
        return y

    # Project block (no government emblem: the owner's own drawing).
    band(30)
    # จ39: the lines centred in their box (the owner has a box of their own below, 8 Dec)
    sh.text((cx, y + 18.5), info.get("office") or "WANICNSURVEY", 3.2,
            "center", "title", True)
    sh.text((cx, y + 11.5), "แบบก่อสร้าง", 3.0, "center", "title")
    for i, ln in enumerate(_wrap(str(info.get("office_addr") or ""), 40)[:2]):   # ที่อยู่ / โทร (A01)
        sh.text((cx, y + 6.0 - i * 2.6), ln, 1.6, "center", "title")
    band(18)
    sh.text((x0 + 2, y + 14), "โครงการ", 2.0, "left", "title")
    proj = info.get("project") or "อาคาร"
    plines = _wrap(proj, 26)[:2]
    for i, line in enumerate(plines):
        sh.text((cx, y + (9 if len(plines) > 1 else 6.5) - i * 4.5), line, 3.0, "center", "title", True)
    band(9)
    sh.text((x0 + 2, y + 5.5), "สถานที่", 2.0, "left", "title")
    fit(sh, (x0 + 14, y + 5.5), info.get("location") or "", 2.2, 30, "left", "title")
    for l1, l2, who in (roles or SIGN_ROLES):
        # a cell to sign in, the signer's name and «เลขทะเบียน» under the line (A01 set; the permit drawings
        # carry the name and licence number of each architect/engineer)
        band(13)
        sh.line((x0 + 22, y), (x0 + 22, y + 13), "title", 0.18)
        sh.text((x0 + 2, y + 8.5), l1, 2.0, "left", "title")
        # a long second line (โครงสร้าง/ระบายน้ำ) is set smaller to stay in its cell
        sh.text((x0 + 2, y + 4.3), l2, 2.0 if len(l2) <= 12 else 1.6, "left", "title")
        # จ39: a line to sign on, its title at the end of it
        sh.line((x0 + 25, y + 5.0), (x1 - 3 - len(who) * 1.8 * 0.62 - 1.5, y + 5.0), "title", 0.13, True)
        sh.text((x1 - 2, y + 4.4), who, 1.8, "right", "title")
        name = (info.get("signers") or {}).get(l1 + l2, "")
        if name:
            fit(sh, (x0 + 24, y + 8.0), name, 2.0, 26, "left", "title")
        lic = (info.get("licences") or {}).get(l1 + l2, "")
        sh.text((x0 + 24, y + 1.3), "เลขทะเบียน " + (lic or "……………………"), 1.6, "left", "title")
    band(7)                                            # เขียนแบบ (A01)
    sh.text((x0 + 2, y + 2.2), "เขียนแบบ", 2.0, "left", "title")
    fit(sh, (x0 + 18, y + 2.2), str(info.get("drawn_by") or NAME), 2.0, 30, "left", "title")
    # แก้ไขครั้งที่ (A01, and the calc book's revision table): the latest two
    band(15)
    revs = list(info.get("revisions") or [])
    if not revs and str(info.get("rev_note") or "").strip():
        revs = [(str(info.get("revision") or "1"), info.get("date") or "", info["rev_note"])]
    sh.text((x0 + 2, y + 11.5), "แก้ไขครั้งที่", 1.8, "left", "title")
    sh.text((x0 + 17, y + 11.5), "วันที่", 1.8, "left", "title")
    sh.text((x0 + 31, y + 11.5), "รายการแก้ไข", 1.8, "left", "title")
    sh.line((x0, y + 10.2), (x1, y + 10.2), "title", 0.13)
    for i in range(2):
        yy = y + 6.6 - i * 4.6
        if i < len(revs[-2:]):
            r_ = list(revs[-2:][i]) + ["", "", ""]
            sh.text((x0 + 6, yy), str(r_[0])[:4], 1.8, "center", "title")
            fit(sh, (x0 + 17, yy), str(r_[1]), 1.6, 12, "left", "title")
            sh.text((x0 + 31, yy), _wrap(str(r_[2]), 21)[0] if str(r_[2]) else "", 1.6, "left", "title")
        sh.line((x0, yy - 1.4), (x1, yy - 1.4), "title", 0.1, True)
    sh.line((x0 + 15.5, y), (x0 + 15.5, y + 15), "title", 0.13)
    sh.line((x0 + 29.5, y), (x0 + 29.5, y + 15), "title", 0.13)
    # The program's signature (every development carries it).
    band(16, 0.35)
    # room to sign above the name (the label is left out on purpose)
    sh.line((cx - 20, y + 10), (cx + 20, y + 10), "title", 0.13, True)
    sh.text((cx, y + 6.5), f"({NAME})", 2.4, "center", "title", True)
    sh.text((cx, y + 2.5), ROLE, 2.0, "center", "title")
    band(14)
    sh.text((x0 + 2, y + 10.5), "แสดงแบบ", 2.0, "left", "title")
    tlines = _wrap(sh.title, 24)[:2]
    for i, line in enumerate(tlines):
        sh.text((cx, y + (6 if len(tlines) > 1 else 4.0) - i * 4), line, 2.8, "center", "title", True)
    band(7)
    sh.text((x0 + 2, y + 2.2), "มาตราส่วน", 2.0, "left", "title")
    # a sheet of lists has no scale: say so, not «-» (review 23 Dec)
    sh.text((x0 + 26, y + 2.2), sh.scale if str(sh.scale or "").strip() not in ("", "-") else "ไม่ตามมาตราส่วน",
            2.2, "left", "title")
    band(7)
    sh.text((x0 + 2, y + 2.2), "วัน/เดือน/ปี", 2.0, "left", "title")
    sh.text((x0 + 26, y + 2.2), info.get("date") or thai_date(), 2.2, "left",
            "title")
    band(7)
    sh.text((x0 + 2, y + 2.2), "เลขที่แบบ", 2.0, "left", "title")
    # the job's number when given, else the sheet's own code (review 23 Dec: «-» on every sheet)
    dn = str(info.get("drawing_no") or "").strip()
    fit(sh, (x0 + 26, y + 2.2), dn or sh.code, 2.2, 22, "left", "title")
    # เจ้าของอาคาร (owner, 8 Dec «เพิ่มเจ้าของอาคารด้วย»): the building owner's name and a line to sign on,
    # in the space above the sheet number
    band(20)
    sh.text((x0 + 2, y + 16), "เจ้าของอาคาร", 2.0, "left", "title")
    sh.line((cx - 20, y + 8.5), (cx + 20, y + 8.5), "title", 0.13, True)
    own = str(info.get("owner") or "").strip()
    addr = str(info.get("owner_addr") or "").strip()
    if addr:
        sh.text((x0 + 2, y + 12.6), _wrap(addr, 44)[0], 1.6, "left", "title")
    if own:
        sh.text((cx, y + 4.6), f"({_wrap(own, 30)[0]})", 2.4, "center", "title", True)
    sh.text((cx, y + 1.3), "เจ้าของอาคาร", 1.8, "center", "title")
    # Sheet code | number / total
    sh.line((x0 + TB_W * 0.58, m), (x0 + TB_W * 0.58, y), "title", 0.35)
    mid = (y + m) / 2
    sh.text((x0 + TB_W * 0.29, mid - 2.5), sh.code, 6.0, "center", "title",
            True)
    sh.text((x0 + TB_W * 0.79, mid + 0.5), str(sh.number), 5.0, "center",
            "title", True)
    sh.text((x0 + TB_W * 0.79, mid - 5.5), f"/ {total}", 2.4, "center",
            "title")
    # footer
    sh.text((m + 1, m - 4.5), f"จัดทำด้วย WANICNSURVEY · {FULL} · ลิขสิทธิ์แบบแปลนเป็นของผู้ออกแบบ "
            "ห้ามนำไปใช้หรือดัดแปลงโดยไม่ได้รับอนุญาต", 1.8, "left", "title")
    sh.text((x0 - 2, m - 4.5), "A3  " + sh.scale, 1.8, "right", "title")


def thai_date(d=None) -> str:
    d = d or datetime.date.today()
    months = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.",
              "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]
    return f"{d.day} {months[d.month - 1]} {d.year + 543}"


_MARKS = set(chr(c) for c in list(range(0x0E31, 0x0E32)) +
             list(range(0x0E33, 0x0E3B)) + list(range(0x0E47, 0x0E4F)))
_LEAD = set("เแโใไ")


def _cut_at(word: str, i: int) -> int:
    """A syllable-safe split index ≤ i (never before a vowel/tone mark nor
    after a leading vowel)."""
    i = min(i, len(word))
    while 1 < i < len(word) and (word[i] in _MARKS or word[i - 1] in _LEAD
                                 or word[i] in "ะา"):
        i -= 1
    return max(i, 1)


def clip(text, n: int) -> str:
    """Text cut to about ``n`` characters at a syllable-safe point with «…» — never through a vowel or tone mark
    (owner 20 Dec «ตัวอักษรขาด …ทาส»)."""
    t = str(text or "")
    if len(t) <= n:
        return t
    i = _cut_at(t, max(n - 1, 1))
    sp = t.rfind(" ", 0, i + 1)
    if sp >= n * 0.6:
        i = sp
    return t[:i].rstrip() + "…"


def fit(sh, p, text, h, n: int, align="left", layer="text", bold=False, least=0.6):
    """sh.text that keeps the whole text in ``n`` characters' room: the letters smaller (to ``least`` of ``h``)
    before anything is cut, then :func:`clip`."""
    t = str(text or "")
    if len(t) > n:
        k = max(n / len(t), least)
        h = h * k
        t = clip(t, int(n / k))
    sh.text(p, t, h, align, layer, bold)


def _wrap(text: str, n: int) -> list[str]:
    """Wrap Thai/latin text near ``n`` characters: at spaces, and inside
    long Thai runs (no spaces between words) at syllable-safe points."""
    out, cur = [], ""
    for w in str(text).split(" "):
        while w:
            room = n - len(cur) - (1 if cur else 0)
            if len(w) <= room:
                cur = f"{cur} {w}" if cur else w
                w = ""
            elif len(w) <= n and cur:
                out.append(cur)
                cur = ""
            else:
                take = room if room >= 6 else n
                if take == n and cur:
                    out.append(cur)
                    cur = ""
                i = _cut_at(w, take)
                if 0 < len(w) - i < 4:                  # no 1–3 letter tail
                    i = _cut_at(w, max(len(w) - 4, 1))
                piece, w = w[:i], w[i:]
                cur = f"{cur} {piece}" if cur else piece
                out.append(cur)
                cur = ""
    if cur:
        out.append(cur)
    return out or [""]


#: while a sheet is drawn for the «2D + 3D» set its 2-D drawing keeps to
#: the left half (the 3-D view takes the right): the area to use then
_AREA_OVERRIDE = None


def drawing_area():
    """The free drawing area (x0, y0, x1, y1) in mm."""
    if _AREA_OVERRIDE is not None:
        return _AREA_OVERRIDE
    return (MARGIN + 5, MARGIN + 5, PAPER[0] - MARGIN - TB_W - 5,
            PAPER[1] - MARGIN - 5)


def caption(sh, p, title, scale_txt):
    """``แปลนพื้นชั้น 1`` underlined with ``มาตราส่วน 1:100`` below."""
    sh.text(p, title, 4.0, "center", "text", True)
    w = len(title) * 2.0 + 10
    sh.line((p[0] - w / 2, p[1] - 1.2), (p[0] + w / 2, p[1] - 1.2), "text",
            0.5)
    sh.text((p[0], p[1] - 6), f"มาตราส่วน {scale_txt}", 2.6, "center")


def stirrup_hooks(sh, x1, y1, k, layer="rebar", w=0.25):
    """The two 135° hooks of a closed stirrup at its top right corner (x1, y1) (owner 14 Dec: «ต้องมี 2 งอ
    ไม่ใช่ 1 งอ»): each end of the bar bends into the core, the ends side by side 2 bar widths apart,
    6d ≥ 75 mm long (มยผ. 1103, ACI 7.1.3). ``k`` mm of paper per metre."""
    off = max(0.6, 0.020 * k)
    L = max(1.8, 0.075 * k)
    for ax, ay in ((x1 - off, y1), (x1, y1 - off)):
        sh.line((ax, ay), (ax - L * 0.7071, ay - L * 0.7071), layer, w)


def notes_block(sh, x, y, title, lines, h=2.4, width=60):
    """A numbered/plain notes column; returns the y below it."""
    sh.text((x, y), title, 3.4, "left", "text", True)
    sh.line((x, y - 1.2), (x + len(title) * 1.9 + 4, y - 1.2), "text", 0.35)
    y -= 6
    for ln in lines:
        for part in _wrap(ln, width):
            sh.text((x, y), part, h)
            y -= h * 1.65
        y -= h * 0.3
    return y


def table(sh, x, y, cols, rows, h=2.3, row_h=6.0, head_h=7.0):
    """A ruled table; ``cols`` = [(header, width_mm, align)]. Returns the y
    below it."""
    W = sum(c[1] for c in cols)
    y0 = y
    if head_h > 0:                       # 0: rows only (a total under a table)
        sh.rect(x, y - head_h, x + W, y, "text", 0.35)
        cx = x
        for head, w, _al in cols:
            sh.text((cx + w / 2, y - head_h + 2.3), head, h, "center", "text",
                    True)
            cx += w
        y -= head_h
    else:
        sh.line((x, y), (x + W, y), "text", 0.35)
    for row in rows:
        sh.line((x, y - row_h), (x + W, y - row_h), "text", 0.18)
        cx = x
        for (head, w, al), val in zip(cols, row):
            tx = cx + 1.5 if al == "left" else cx + w - 1.5 if al == "right" \
                else cx + w / 2
            sh.text((tx, y - row_h + 1.9), val, h, al)
            cx += w
        y -= row_h
    cx = x
    for _head, w, _al in cols:
        sh.line((cx, y0), (cx, y), "text", 0.18)
        cx += w
    sh.line((cx, y0), (cx, y), "text", 0.18)
    sh.line((x, y), (x + W, y), "text", 0.35)
    return y


# ---------------------------------------------------------------------------
# Model helpers
# ---------------------------------------------------------------------------

def axis_name(i: int) -> str:
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    return letters[i] if i < len(letters) else f"A{i - len(letters) + 1}"


def s_cutting(sh, E):
    """สรุปตารางตัดเหล็ก (ข12): the bars to buy (10 m stock) and the list by member."""
    from core import wanic_cutting as CT, wanic_rc as R
    x0, y0, x1, y1 = drawing_area()
    rows = CT.items(E)
    pl = CT.plans(rows)
    sh.text((x0 + 10, y1 - 10), "สรุปการสั่งซื้อเหล็กเส้น (ยาว 10 ม.)", 3.2, "left", "text", True)
    buy = [(p.size, str(p.bars), f"{p.used:,.1f}", f"{p.waste_pct:.1f}", f"{p.bought * CT.kg_m(p.size):,.1f}")
           for p in pl]
    buy.append(("รวม", str(sum(p.bars for p in pl)), "", "", f"{sum(p.bought * CT.kg_m(p.size) for p in pl):,.1f}"))
    y = table(sh, x0 + 10, y1 - 14, [("ขนาด", 18, "center"), ("ซื้อ (เส้น)", 20, "center"),
                                      ("ใช้จริง (ม.)", 24, "center"), ("เศษ (%)", 18, "center"),
                                      ("น้ำหนักซื้อ (กก.)", 28, "center")], buy, 2.2, 5.5, 6.5)
    sh.text((x0 + 10, y - 6), "แผนตัด (เส้นละ 10 ม.)", 3.0, "left", "text", True)
    pat = []
    for p in pl:
        for n, cuts in p.patterns[:6]:
            txt = CT.cuts_text(cuts).replace("×", "x")
            pat.append((p.size, str(n), clip(txt, 45), f"{CT.STOCK - sum(cuts):.2f}"))
    table(sh, x0 + 10, y - 9, [("ขนาด", 16, "center"), ("จำนวนเส้น", 18, "center"), ("ตัดเป็น (ม.)", 80, "left"),
                               ("เศษ (ม.)", 16, "center")], pat[:28], 2.0, 5.0, 6.0)
    xr = x0 + (x1 - x0) * 0.52
    sh.text((xr, y1 - 10), "ตารางตัดเหล็ก", 3.2, "left", "text", True)
    lst = [(it.group, it.mark, it.bar, it.size, f"{it.length:.2f}", str(it.count), CT.unit_of(it)) for it in rows]
    table(sh, xr, y1 - 14, [("ชิ้นส่วน", 16, "center"), ("เบอร์", 12, "center"), ("เหล็ก", 34, "left"),
                            ("ขนาด", 13, "center"), ("ยาว (ม.)", 14, "center"), ("จำนวน", 13, "center"),
                            ("หน่วย", 11, "center")],
          lst[:44], 2.0, 4.6, 6.0)
    if len(lst) > 44:
        sh.text((xr, y0 + 20), f"… และอีก {len(lst) - 44} รายการ — ดูไฟล์ตารางตัดเหล็ก (.xlsx)", 2.2)
    sh.text((x0 + 10, y0 + 12), "ทาบ: " + R.lap_short() + " · ขอ 90 องศา 12d · ปลอกขอ 135 องศา 6d ไม่น้อยกว่า 75 มม. · "
            "ตัดแบบ first-fit decreasing", 2.2)


def col_cover_text(E) -> str:
    """The columns' cover for the notes: 3.5 ซม., or the fire rating's (ตาราง 18) where a mark has it."""
    from core import wanic_rc as R
    marks = {c["mark"] for c in E.get("columns", [])}
    cv = max([R.cover_of(E["lib"].get(m, {}), "column") for m in marks] + [R.COVER["column"]])
    return f"{cv * 100:.1f} ซม." + (" (ทนไฟ ตาราง 18)" if cv > R.COVER["column"] + 1e-9 else "")


def stump_cover_text(E) -> str:
    """The stumps' cover: 4.0 ซม., 5.0 ซม. where a stump's bars are over 16 mm (มยผ. 1101-64 ตาราง 13)."""
    from core import wanic_rc as R
    marks = {c["mark"] for c in E.get("stumps", [])}
    cv = max([R.cover_of(E["lib"].get(m, {}), "stump") for m in marks] + [R.COVER["stump"]])
    return f"{cv * 100:.1f} ซม."


def grids(E):
    from core import wanic_building as B
    pts = B.foot_nodes(E)
    xs = sorted({p[0] for p in pts})
    ys = sorted({p[1] for p in pts})
    return xs, ys


def bbox(E, pad=0.0):
    xs, ys = grids(E)
    if not xs:
        return (0, 0, 1, 1)
    x0, y0, x1, y1 = xs[0], ys[0], xs[-1], ys[-1]
    fr = E.get("free") or {}
    pts = [p for b in fr.get("beams") or [] for p in b["pts"]] + \
        [p for w in fr.get("walls") or [] for p in w["pts"]] + \
        [(c["x"], c["y"]) for c in fr.get("columns") or []]
    for p in pts:
        x0, y0, x1, y1 = min(x0, p[0]), min(y0, p[1]), max(x1, p[0]), max(y1, p[1])
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def _offset_line(pts, d):
    """A polyline offset sideways by ``d`` (mitred joints)."""
    out = []
    n = len(pts)
    for i in range(n):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        out.append((pts[i][0] - dy / L * d, pts[i][1] + dx / L * d))
    return out


def draw_free(sh, v, E, z_lo, z_hi, what=("walls", "columns", "beams")):
    """เขียนแบบอิสระ: the free walls (two lines, hatch-less), columns
    (filled) and beams (dashed, with their mark) between levels z_lo–z_hi."""
    fr = E.get("free") or {}
    lib = E["lib"]
    if "walls" in what:
        for w in fr.get("walls") or []:
            if not (z_lo - 0.05 <= float(w.get("z") or 0.0) < z_hi - 0.05):
                continue
            pts = [(p[0], p[1]) for p in w["pts"]]
            t = float(w.get("t") or 0.10)
            for side in (-1, 1):
                q = _offset_line(pts, side * t / 2)
                for a, b in zip(q, q[1:]):
                    sh.line(v(*a), v(*b), "wall", 0.5)
    if "columns" in what:
        for c in fr.get("columns") or []:
            if not (float(c["z0"]) <= z_lo + 0.05 and float(c["z1"]) > z_lo + 0.05):
                continue
            b = float(lib.get(c.get("mark"), {}).get("b", 0.2))
            x, y = float(c["x"]), float(c["y"])
            sh.fill([v(x - b / 2, y - b / 2), v(x + b / 2, y - b / 2), v(x + b / 2, y + b / 2), v(x - b / 2, y + b / 2)],
                    "column", 0.15)
            p = v(x + b / 2, y + b / 2)
            sh.text((p[0] + 0.6, p[1] + 0.6), f"{c.get('mark') or 'C1'} (อิสระ)", 1.8, "left", "struct")
    if "beams" in what:
        for i, bm in enumerate(fr.get("beams") or []):
            zs = [p[2] for p in bm["pts"]]
            if not (z_lo - 0.05 <= min(zs) < z_hi - 0.05):
                continue
            b = float(lib.get(bm.get("mark"), {}).get("b", 0.2))
            pts = [(p[0], p[1]) for p in bm["pts"]]
            for side in (-1, 1):
                q = _offset_line(pts, side * b / 2)
                for a, c in zip(q, q[1:]):
                    sh.line(v(*a), v(*c), "struct", 0.35, True)
            mid = pts[len(pts) // 2] if len(pts) > 2 else ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
            m = v(*mid)
            rise = max(zs) - min(zs)
            lab = f"{bm.get('mark')} {'โค้ง' if bm.get('curved') else 'เอียง' if rise > 0.02 else ''}"
            lab += f" {min(zs):+.2f}" + (f"→{max(zs):+.2f}" if rise > 0.02 else "")
            sh.text((m[0], m[1] + 1.4), lab.replace("  ", " "), 2.0, "center", "struct", True)


def outward(wall, rooms):
    """Unit normal of a wall pointing away from its room (exterior walls)."""
    (x0, y0), (x1, y1) = wall["p0"], wall["p1"]
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    nx, ny = (y1 - y0) / L, -(x1 - x0) / L
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    for rm in rooms:
        px, py = mx + nx * 0.05, my + ny * 0.05
        if rm["x"] - 1e-6 <= px <= rm["x"] + rm["w"] + 1e-6 and \
                rm["y"] - 1e-6 <= py <= rm["y"] + rm["d"] + 1e-6:
            return (-nx, -ny)
    return (nx, ny)


def opening_codes(E) -> dict:
    """``{(style, w, h, sill): "ป1" / "น1" …}`` numbered like the standard
    drawings (doors ป, windows น)."""
    seen: dict = {}
    nd = nw = 0
    for o in sorted(E["openings"], key=lambda o: (o["type"] != "door",
                                                  o["op"].get("style") or "",
                                                  -o["w"], -o["h"])):
        key = (o["op"].get("style") or "", round(o["w"], 2), round(o["h"], 2),
               round(o["sill"], 2))
        if key in seen:
            continue
        if o["type"] == "door":
            nd += 1
            seen[key] = f"ป{nd}"
        else:
            nw += 1
            seen[key] = f"น{nw}"
    return seen


def op_code(o, codes) -> str:
    return codes.get((o["op"].get("style") or "", round(o["w"], 2),
                      round(o["h"], 2), round(o["sill"], 2)), "")


def finish_codes(E):
    """Floor finishes as พ1, พ2 … with their description."""
    from core import wanic_recipes2569 as RC
    codes: dict = {}
    for sl in B.room_slabs(E):
        f = CAT.finish_of(sl["room"])
        c = f["floor"]
        if c and c not in codes:
            rc = RC.find(c)
            codes[c] = (f"พ{len(codes) + 1}",
                        rc["name"] if rc else c)        # whole: A-01 wraps it (review 23 Dec: cut with «…»)
    return codes


def opening_on_wall(E, k):
    """[(wall, s, opening-element)] for floor ``k`` — where each opening
    sits along its wall."""
    out = []
    ops = [o for o in E["openings"] if o["floor"] == k]
    for w in (w for w in E["walls"] if w["floor"] == k):
        for op in w["openings"]:
            el = next((o for o in ops if o["op"] is op), None)
            if el is None:
                continue
            (x0, y0) = w["p0"]
            s = math.hypot(float(op["x"]) - x0, float(op["y"]) - y0)
            out.append((w, s, el))
    return out


# ---------------------------------------------------------------------------
# Plan drawing (shared by A, S, SN, EE, M plans)
# ---------------------------------------------------------------------------

def draw_grid(sh, v, E, dims=True, bubbles=True, ext=2.2, at=(0.8, 1.4), both=False):
    """Grid lines and bubbles; ``at``: the offsets of the axis chain and the
    overall dimension (top / left); ``both``: the axis chain also on the
    bottom / right (the standard plans)."""
    xs, ys = grids(E)
    if not xs:
        return
    x0, y0, x1, y1 = xs[0], ys[0], xs[-1], ys[-1]
    # grid lines closer on paper than a bubble (owner 1 Jan, DPT-449 footing plan: 4/5, G/H, M/N ran over each
    # other): the next bubble steps one bubble further out, on a short leader from the line's end
    R_, GAP_ = 3.5, 0.4
    last = None
    for i, x in enumerate(xs):
        sh.line(v(x, y0 - ext), v(x, y1 + ext), "grid", 0.13, True)
        if bubbles:
            c = v(x, y1 + ext)
            lv = 1 if last is not None and last[1] == 0 and abs(c[0] - last[0]) < 2 * R_ + GAP_ else 0
            up = lv * (2 * R_ + GAP_)
            if up:
                sh.line(c, (c[0], c[1] + up), "grid", 0.13)
            sh.circle((c[0], c[1] + R_ + up), R_, "grid", 0.25)
            sh.text((c[0], c[1] + 2.4 + up), str(i + 1), 3.0, "center", "grid")
            last = (c[0], lv)
    last = None
    for j, y in enumerate(ys):
        sh.line(v(x0 - ext, y), v(x1 + ext, y), "grid", 0.13, True)
        if bubbles:
            c = v(x0 - ext, y)
            lv = 1 if last is not None and last[1] == 0 and abs(c[1] - last[0]) < 2 * R_ + GAP_ else 0
            out_ = lv * (2 * R_ + GAP_)
            if out_:
                sh.line(c, (c[0] - out_, c[1]), "grid", 0.13)
            sh.circle((c[0] - R_ - out_, c[1]), R_, "grid", 0.25)
            sh.text((c[0] - R_ - out_, c[1] - 1.1), axis_name(j), 3.0, "center",
                    "grid")
            last = (c[1], lv)
    if dims:
        dim_chain(sh, v, xs, y1 + at[0], "x")
        dim_chain(sh, v, [xs[0], xs[-1]], y1 + at[1], "x")
        dim_chain(sh, v, ys, x0 - at[0], "y")
        dim_chain(sh, v, [ys[0], ys[-1]], x0 - at[1], "y")
        if both:
            dim_chain(sh, v, xs, y0 - at[0], "x")
            dim_chain(sh, v, ys, x1 + at[0], "y")


def mm(v) -> str:
    """A distance (m) as the dimension text in millimetres (owner, 10 Dec: «ระยะ» in mm)."""
    return f"{round(float(v) * 1000):d}"


def record_dim(sh, n0, p, q, mid, text, angle=0.0):
    """The items drawn since ``n0`` are one dimension from ``p`` to ``q`` (paper mm): kept on ``sh.dims``
    so the DXF writes them as one DIMENSION (owner, 10 Dec: every size, the details too)."""
    if not hasattr(sh, "dims"):
        sh.dims = []
    sh.dims.append({"items": sh.items[n0:], "p": tuple(p), "q": tuple(q), "mid": tuple(mid),
                    "text": str(text), "angle": float(angle)})


def dim_chain(sh, v, vals, at, axis):
    """A chain of dimensions along x (at model y) or y (at model x).  Each one is
    also kept on ``sh.dims`` (the item tuples it is drawn with), so a DXF writes
    it as one DIMENSION a CAD can pick and edit (10 Dec review, item 18)."""
    if len(vals) < 2:
        return
    for a, b in zip(vals, vals[1:]):
        n0 = len(sh.items)
        txt = mm(b - a)
        if axis == "x":
            p, q = v(a, at), v(b, at)
            sh.line(p, q, "dim", 0.13)
            for t in (p, q):
                sh.line((t[0] - 0.8, t[1] - 0.8), (t[0] + 0.8, t[1] + 0.8),
                        "dim", 0.25)
                sh.line((t[0], t[1] - 1.2), (t[0], t[1] + 1.2), "dim", 0.13)
            mid = ((p[0] + q[0]) / 2, p[1] + 0.9)
            sh.text(mid, txt, 2.2, "center", "dim")
        else:
            p, q = v(at, a), v(at, b)
            sh.line(p, q, "dim", 0.13)
            for t in (p, q):
                sh.line((t[0] - 0.8, t[1] - 0.8), (t[0] + 0.8, t[1] + 0.8),
                        "dim", 0.25)
                sh.line((t[0] - 1.2, t[1]), (t[0] + 1.2, t[1]), "dim", 0.13)
            mid = (p[0] - 0.9, (p[1] + q[1]) / 2)
            sh.text(mid, txt, 2.2, "center", "dim", angle=90)
        record_dim(sh, n0, p, q, mid, txt, 0.0 if axis == "x" else 90.0)


#: wall types tagged on the plans (a triangle with the number)
WALL_TYPES = {
    1: "ผนังภายนอก ก่ออิฐมอญครึ่งแผ่น ฉาบปูนเรียบสองด้าน ทาสีภายนอก",
    2: "ผนังภายใน ก่ออิฐมอญครึ่งแผ่น ฉาบปูนเรียบสองด้าน ทาสีภายใน",
    3: "ผนังห้องน้ำ ก่ออิฐมอญครึ่งแผ่น ฉาบปูน บุกระเบื้องด้านใน สูงถึงฝ้า",
}


def wall_type(E, w) -> int:
    """1 exterior, 2 interior, 3 along a bathroom."""
    (x0, y0), (x1, y1) = w["p0"], w["p1"]
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = (y1 - y0) / L, -(x1 - x0) / L
    for k, rm in bathrooms(E):
        if k != w["floor"]:
            continue
        for sg in (-1, 1):
            px, py = mx + nx * 0.06 * sg, my + ny * 0.06 * sg
            if rm["x"] <= px <= rm["x"] + rm["w"] and rm["y"] <= py <= rm["y"] + rm["d"]:
                return 3
    return 1 if w["exterior"] else 2


def wall_tag(sh, p, n, r=2.6):
    """The wall-type triangle with its number."""
    h = r * 1.6
    sh.poly([(p[0] - r, p[1] - h / 3), (p[0] + r, p[1] - h / 3), (p[0], p[1] + h * 2 / 3)],
            "text", 0.25)
    sh.text((p[0], p[1] - h / 3 + 0.6), str(n), 2.0, "center", "text", bold=True)


def draw_wall_tags(sh, v, E, k, t):
    """One tag per wall long enough, off its face (outside for exterior
    walls), clear of the openings."""
    rooms = E["floors"][k]["rooms"]
    placed = opening_on_wall(E, k)
    used = []
    for w in (w for w in E["walls"] if w["floor"] == k):
        (x0, y0), (x1, y1) = w["p0"], w["p1"]
        L = w["L"]
        if L < 1.2:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        cuts = sorted((s_ - el["w"] / 2, s_ + el["w"] / 2) for ww, s_, el in placed if ww is w)
        # the widest clear stretch of the wall
        best, a = (0.0, 0.0), 0.3
        for c0, c1 in cuts + [(L - 0.3, L)]:
            if c0 - a > best[1] - best[0]:
                best = (a, c0)
            a = max(a, c1)
        if best[1] - best[0] < 0.5:
            continue
        sm = (best[0] + best[1]) / 2
        no = outward(w, rooms) if w["exterior"] else (-uy, ux)
        d = t / 2 + (0.55 if w["exterior"] else 0.35)
        q = (x0 + ux * sm + no[0] * d, y0 + uy * sm + no[1] * d)
        if not w["exterior"] and any(
                kk == k and rm["x"] <= q[0] <= rm["x"] + rm["w"] and rm["y"] <= q[1] <= rm["y"] + rm["d"]
                for kk, rm in bathrooms(E)):
            # keep the bathroom clear: tag the wall from the other side
            q = (x0 + ux * sm - no[0] * d, y0 + uy * sm - no[1] * d)
        if any(math.hypot(q[0] - u[0], q[1] - u[1]) < 0.8 for u in used):
            continue
        used.append(q)
        wall_tag(sh, v(*q), wall_type(E, w))


def wall_legend(sh, x, y, E):
    """Key to the wall tags (only the types used)."""
    used = sorted({wall_type(E, w) for w in E["walls"]})
    sh.text((x, y), "สัญลักษณ์ผนัง", 2.4, "left", "text", bold=True)
    for i, n in enumerate(used):
        yy = y - 5.5 - i * 5.0
        wall_tag(sh, (x + 3, yy + 1.0), n, 2.0)
        sh.text((x + 7, yy), WALL_TYPES[n], 2.0, "left", "text")


def draw_walls(sh, v, E, k, t, codes=None, swings=True, tags=True):
    """Walls of floor ``k`` as two lines ``t`` thick, broken at openings,
    with door swings and window sashes."""
    walls = [w for w in E["walls"] if w["floor"] == k]
    rooms = E["floors"][k]["rooms"]
    lib, s = E["lib"], E["settings"]
    placed = opening_on_wall(E, k)
    for w in walls:
        (x0, y0), (x1, y1) = w["p0"], w["p1"]
        L = w["L"]
        if L < 1e-6:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        # by position only: two openings at the same place must not make
        # the sort compare their dicts
        cuts = sorted(((s_ - el["w"] / 2, s_ + el["w"] / 2, el)
                       for ww, s_, el in placed if ww is w), key=lambda c: (c[0], c[1]))
        spans, a = [], 0.0
        for c0, c1, _el in cuts:
            spans.append((a, max(a, c0)))
            a = max(a, c1)
        spans.append((a, L))
        for a, b in spans:
            if b - a < 1e-6:
                continue
            for sgn in (-1, 1):
                p = (x0 + ux * a + nx * t / 2 * sgn, y0 + uy * a + ny * t / 2 * sgn)
                q = (x0 + ux * b + nx * t / 2 * sgn, y0 + uy * b + ny * t / 2 * sgn)
                sh.line(v(*p), v(*q), "wall", 0.5 if w["exterior"] else 0.35)
        for c0, c1, el in cuts:
            # jambs
            for c in (c0, c1):
                p = (x0 + ux * c + nx * t / 2, y0 + uy * c + ny * t / 2)
                q = (x0 + ux * c - nx * t / 2, y0 + uy * c - ny * t / 2)
                sh.line(v(*p), v(*q), "wall", 0.35)
            if el["type"] == "door":
                if swings:
                    _symbol(sh, v, el, w, rooms, t, c1 - c0, "door")
            else:
                for off in (-t / 2, t / 2):            # the frame lines in the wall's faces
                    p = (x0 + ux * c0 + nx * off, y0 + uy * c0 + ny * off)
                    q = (x0 + ux * c1 + nx * off, y0 + uy * c1 + ny * off)
                    sh.line(v(*p), v(*q), "window", 0.18)
                if swings:
                    _symbol(sh, v, el, w, rooms, t, c1 - c0, "window")
                else:
                    sh.line(v(x0 + ux * c0, y0 + uy * c0), v(x0 + ux * c1, y0 + uy * c1), "window", 0.18)
            if tags and codes is not None:
                cm = (c0 + c1) / 2
                no = outward(w, rooms) if w["exterior"] else (-nx, -ny)
                d = t / 2 + 0.45
                if not w["exterior"]:
                    cm = c1 + 0.25
                tp = v(x0 + ux * cm + no[0] * d, y0 + uy * cm + no[1] * d)
                code = op_code(el, codes)
                if el["type"] == "door":
                    sh.text((tp[0], tp[1] - 1.1), code, 2.4, "center", "door")
                else:
                    from core import wanic_std_sheets as STD
                    STD.hex_tag(sh, tp, code, 2.6)
    # columns
    cs = float(lib.get("C1", {}).get("b", 0.2))
    for c in (c for c in E["columns"] if c["floor"] == k):
        b = float(lib.get(c["mark"], {}).get("b", cs))
        h = float(lib.get(c["mark"], {}).get("h", b))
        pts = [v(c["x"] - b / 2, c["y"] - h / 2), v(c["x"] + b / 2, c["y"] - h / 2),
               v(c["x"] + b / 2, c["y"] + h / 2), v(c["x"] - b / 2, c["y"] + h / 2)]
        sh.fill(pts, "column", 0.15)
        sh.poly(pts, "column", 0.35)
    _ = s


def _symbol(sh, v, el, wall, rooms, t, width, layer):
    """สัญลักษณ์ประตู-หน้าต่าง from core.wanic_opening_sym — the same
    symbol as on the plan on screen: arcs on the side the leaves open to,
    sliding arrows, an awning's dashed V, louvres, a fixed light."""
    from core import wanic_opening_sym as OS
    sym = OS.symbol(el["op"], wall["p0"], wall["p1"], rooms, t, width)
    for a, b in sym["lines"]:
        sh.line(v(*a), v(*b), layer, 0.35 if layer == "door" else 0.18)
    for a, b in sym["dashed"]:
        sh.line(v(*a), v(*b), layer, 0.13, dash=True)
    for c, r, a0, a1 in sym["arcs"]:
        sh.arc(v(*c), v.len(r), a0, a1, layer, 0.13)
    for a, b in sym["arrows"]:
        ta, tb = v(*a), v(*b)
        sh.line(ta, tb, layer, 0.13)
        dx, dy = tb[0] - ta[0], tb[1] - ta[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        for s_ in (1, -1):
            sh.line(tb, (tb[0] - ux * 1.2 - s_ * uy * 0.6, tb[1] - uy * 1.2 + s_ * ux * 0.6), layer, 0.13)


def _door(sh, v, p0, u, n, c0, c1, t, el, wall, rooms):
    """Leaf line and 90° swing into the room on the hinge side."""
    spec = CAT.OPENING_TYPES.get(el["op"].get("style") or "D1",
                                 CAT.OPENING_TYPES["D1"])
    if wall["exterior"]:
        side = outward(wall, rooms)
    else:                                          # into the room the door serves (as the schedule says)
        from core import wanic_opening_sym as OS
        try:
            into = OS.into_side(wall["p0"], wall["p1"], rooms, (float(el["op"]["x"]), float(el["op"]["y"])))
            side = (-into[0], -into[1])
        except (KeyError, TypeError, ValueError):
            side = n
    inn = (-side[0], -side[1])
    if el["op"].get("swing") == "out":            # เปิดออกนอก
        inn = side
    leaves = max(1, int(spec.get("leaves") or 1))
    if spec.get("slide"):
        for off, (a, b) in ((t * 0.15, (c0, (c0 + c1) / 2 + 0.05)),
                            (-t * 0.15, ((c0 + c1) / 2 - 0.05, c1))):
            p = (p0[0] + u[0] * a + n[0] * off, p0[1] + u[1] * a + n[1] * off)
            q = (p0[0] + u[0] * b + n[0] * off, p0[1] + u[1] * b + n[1] * off)
            sh.line(v(*p), v(*q), "door", 0.35)
        return
    if leaves == 1:
        hinges = [(c1, -1)] if el["op"].get("hinge") == "right" else [(c0, 1)]
    else:
        hinges = [(c0, 1), (c1, -1)]
    leaf = (c1 - c0) / len(hinges)
    for hs, sgn in hinges:
        hp = (p0[0] + u[0] * hs + inn[0] * t / 2, p0[1] + u[1] * hs + inn[1] * t / 2)
        tip = (hp[0] + inn[0] * leaf, hp[1] + inn[1] * leaf)
        sh.line(v(*hp), v(*tip), "door", 0.35)
        a_open = math.degrees(math.atan2(inn[1], inn[0]))
        a_shut = math.degrees(math.atan2(u[1] * sgn, u[0] * sgn))
        a0, a1 = sorted((a_open, a_shut))
        if a1 - a0 > 180:
            a0, a1 = a1, a0 + 360
        sh.arc(v(*hp), v.len(leaf), a0, a1, "door", 0.13)


def room_codes(E, rm, fcodes) -> str:
    """The room's finish codes as on A-14: พ (floor) ผ (wall: ผ2 plastered
    and painted inside, ผ3 tiled) ฝ (the ceiling type, «-» none)."""
    f = CAT.finish_of(rm)
    fc = (fcodes or {}).get(f["floor"], ("พ-", ""))[0]
    wc = "ผ3" if f.get("wall_tile") else "ผ2"
    ct = E["settings"].get("ceiling_type", "cline")
    keys = list(B.CEILING_TYPES)
    cc = f"ฝ{keys.index(ct) + 1}" if f["ceiling"] and ct in keys else "ฝ-"
    return f"{fc} {wc} {cc}"


def elev_marker(sh, p, ref="", r=3.0):
    """เครื่องหมายรูปด้านภายใน: a circle with four pointers A (south) B (east)
    C (north) D (west) — the walls drawn as interior elevations on ``ref``."""
    x, y = p
    sh.circle((x, y), r, "text", 0.25)
    for (dx, dy), lab in (((0, -1), "A"), ((1, 0), "B"), ((0, 1), "C"), ((-1, 0), "D")):
        tip = (x + dx * (r + 2.2), y + dy * (r + 2.2))
        nx, ny = -dy, dx
        sh.fill([tip, (x + dx * r + nx * 1.6, y + dy * r + ny * 1.6),
                 (x + dx * r - nx * 1.6, y + dy * r - ny * 1.6)], "hatch", 0.0)
        sh.text((x + dx * (r + 4.2), y + dy * (r + 4.2) - 0.8), lab, 1.8, "center", "text", True)
    if ref:
        sh.text((x, y - 0.7), ref, 1.5, "center")


def stair_boxes(E, k):
    """The stairs' footprints seen on floor k (its own flights and the well
    of the stair from the floor below), as (x0, y0, x1, y1)."""
    out = []
    for e in E["stairs"]:
        if e["floor"] in (k, k - 1):
            r = B.stair_layout(e["st"], E["settings"])["rect"]
            out.append((min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r)))
    return out


def label_spot(rm, boxes, margin=0.15):
    """Where a room's name goes: the middle, or — when a stair takes it —
    the middle of the largest free strip of the room beside the stair."""
    x0, y0, x1, y1 = rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hit = [b for b in boxes if b[0] - margin < cx < b[2] + margin and b[1] - margin < cy < b[3] + margin]
    if not hit:
        return cx, cy
    bx0, by0, bx1, by1 = hit[0]
    strips = [((bx0 - x0) * (y1 - y0), ((x0 + bx0) / 2, cy)), ((x1 - bx1) * (y1 - y0), ((bx1 + x1) / 2, cy)),
              ((by0 - y0) * (x1 - x0), (cx, (y0 + by0) / 2)), ((y1 - by1) * (x1 - x0), (cx, (by1 + y1) / 2))]
    area, spot = max(strips)
    return spot if area > 0.6 else (cx, cy)


def masked_text(sh, p, text, h, align="center", bold=False):
    """Text on a white patch (the mask layer), so lines under it never cross it."""
    w = len(str(text)) * h * 0.56 + 1.2
    x0 = p[0] - w / 2 if align == "center" else (p[0] - 0.6 if align == "left" else p[0] - w + 0.6)
    sh.fill([(x0, p[1] - 0.9), (x0 + w, p[1] - 0.9), (x0 + w, p[1] + h * 1.05), (x0, p[1] + h * 1.05)], "mask", 0.0)
    sh.text(p, text, h, align, "text", bold)


def masked_text_v(sh, p, text, h, bold=False):
    """masked_text turned 90° (reading upward), centred on ``p``."""
    w = len(str(text)) * h * 0.56 + 1.2
    sh.fill([(p[0] - h * 1.05, p[1] - w / 2), (p[0] + 0.9, p[1] - w / 2), (p[0] + 0.9, p[1] + w / 2),
             (p[0] - h * 1.05, p[1] + w / 2)], "mask", 0.0)
    sh.text(p, text, h, "center", "text", bold, angle=90.0)


def _small_wet(rm) -> bool:
    """A bathroom too small for its name beside the interior-elevation marker (1.5 × 2.0 m at 1:100)."""
    return float(rm["w"]) < 2.2 and float(rm["d"]) < 3.2 or float(rm["d"]) < 2.2 and float(rm["w"]) < 3.2


def _narrow_room(v, rm, name, h=2.8) -> bool:
    """A room too narrow for its name across (a 1.20 m hall at 1:100) but long the other way: its name, area and
    codes read along it (owner 30 Dec: «โถงทางเดิน» ran over the bedroom and the dining room beside it)."""
    x0_, y0_ = v(rm["x"], rm["y"])
    x1_, y1_ = v(rm["x"] + rm["w"], rm["y"] + rm["d"])
    across, along = abs(x1_ - x0_), abs(y1_ - y0_)
    need = len(str(name)) * h * 0.56 + 1.2
    return need > across - 1.0 and along > across * 1.5 and along > need + 2.0


def draw_rooms(sh, v, E, k, fcodes=None, area=True):
    boxes = stair_boxes(E, k)
    for sl in (s for s in E["slabs"] if s["floor"] == k):
        rm = sl["room"]
        cx, cy = label_spot(rm, boxes)
        p = v(cx, cy)
        name_ = rm.get("name") or "ห้อง"
        if _narrow_room(v, rm, name_):
            masked_text_v(sh, (p[0] + 1.0, p[1]), name_, 2.8, True)
            if area:
                masked_text_v(sh, (p[0] + 3.4, p[1]), f"{rm['w'] * rm['d']:.2f} ตร.ม.", 2.0)
            if fcodes:
                lv = f"±{sl['z']:.2f}" if sl["z"] == 0 else f"+{sl['z']:.2f}"
                sh.text((p[0] - 2.6, p[1]), f"{room_codes(E, rm, fcodes)}  {lv}", 2.0, "center", angle=90.0)
            continue
        masked_text(sh, (p[0], p[1] + 1.5), name_, 2.8, "center", True)
        if area:
            masked_text(sh, (p[0], p[1] - 2.5), f"{rm['w'] * rm['d']:.2f} ตร.ม.", 2.0)
        if fcodes:
            f = CAT.finish_of(rm)
            lv = f"±{sl['z']:.2f}" if sl["z"] == 0 else f"+{sl['z']:.2f}"
            tag = f"{room_codes(E, rm, fcodes)}  {lv}"
            sh.text((p[0], p[1] - 6.0), tag, 2.0, "center")


def draw_stairs(sh, v, E, k, numbers=True):
    s = E["settings"]
    for st in (x for x in E["stairs"] if x["floor"] == k):
        pl = B.stair_plan(st["st"], s)
        if numbers:                                  # every step numbered from the foot (the standard)
            lay = B.stair_layout(st["st"], s)
            no, g = 0, float(lay["g"])
            for f in lay["flights"]:
                (px, py), (dx, dy) = f["p0"], f["d"]
                side = float(f.get("w", 1.0)) * 0.27
                for i in range(1, int(f["n"]) + 1):
                    no += 1
                    a = g * (i - 0.5)
                    q = v(px + dx * a - dy * side, py + dy * a + dx * side)
                    sh.text((q[0], q[1] - 0.75), str(no), 1.7, "center", "dim")
        for poly in pl["polys"]:
            sh.poly([v(*p) for p in poly], "wall", 0.25)
        for p, q in pl["treads"]:
            sh.line(v(*p), v(*q), "wall", 0.13)
        w = pl["walk"]
        for p, q in zip(w, w[1:]):
            sh.line(v(*p), v(*q), "dim", 0.18)
        for p, q in B.stair_railing(st["st"], s, B.floor_bounds(E, k))["plan"]:          # ราวบันได
            sh.line(v(*p), v(*q), "door", 0.25)
        f0 = B.stair_layout(st["st"], s)["flights"][0]     # «ขึ้น» at the foot, across the walk line from the numbers
        (px, py), (dx, dy) = f0["p0"], f0["d"]
        g0 = float(B.stair_layout(st["st"], s)["g"])
        sd = float(f0.get("w", 1.0)) * 0.27
        q = v(px + dx * g0 * 1.0 + dy * sd, py + dy * g0 * 1.0 - dx * sd)
        masked_text(sh, (q[0], q[1] - 0.9), "ขึ้น", 2.1)
    # ห้องหน้าบ้าน: its entry steps (treads, «ขึ้น», the count) and the railings (owner, 30 Nov)
    from core import wanic_porch as PO
    for po in (PO.porch_of(E["_data"]) if E.get("_data") else []):
        if po["floor"] != k:
            continue
        for a_, b_ in po["rails"]:
            for off in (-0.025, 0.025):
                dx_, dy_ = (0.0, off) if abs(a_[1] - b_[1]) < 1e-9 else (off, 0.0)
                sh.line(v(a_[0] + dx_, a_[1] + dy_), v(b_[0] + dx_, b_[1] + dy_), "wall", 0.18)
        st_ = po["steps"]
        if st_:
            (mx_, my_), (ea, eb, nrm) = st_["mid"], st_["edge"]
            L_ = math.dist(ea, eb) or 1.0
            u_ = ((eb[0] - ea[0]) / L_, (eb[1] - ea[1]) / L_)
            hw = st_["w"] / 2
            for j in range(0, st_["n"]):
                d_ = j * st_["g"]
                p_ = (mx_ + nrm[0] * d_, my_ + nrm[1] * d_)
                sh.line(v(p_[0] - u_[0] * hw, p_[1] - u_[1] * hw), v(p_[0] + u_[0] * hw, p_[1] + u_[1] * hw), "wall", 0.25)
            for sd in (-1, 1):
                q0 = (mx_ + u_[0] * hw * sd, my_ + u_[1] * hw * sd)
                q1 = (q0[0] + nrm[0] * st_["run"], q0[1] + nrm[1] * st_["run"])
                sh.line(v(*q0), v(*q1), "wall", 0.25)
            tq = v(mx_ + nrm[0] * st_["run"] * 0.5, my_ + nrm[1] * st_["run"] * 0.5)
            masked_text(sh, (tq[0], tq[1] - 0.9), f"ขึ้น {st_['n']} ขั้น", 2.0)
    # upstairs: the stair below seen through its opening (ช่องบันได) and the
    # guard rail round the opening, as the standard upper floor plans
    outline = B.building_outline(E)
    for st in (x for x in E["stairs"] if x["floor"] == k - 1):
        hx0, hy0, hx1, hy1 = B.stair_hole(st["st"], s)
        pl = B.stair_plan(st["st"], s)
        for poly in pl["polys"]:
            sh.poly([v(*p) for p in poly], "wall", 0.18, dash=True)
        for p, q in pl["treads"]:
            sh.line(v(*p), v(*q), "wall", 0.10, dash=True)
        sh.line(v(hx0, hy0), v(hx1, hy1), "hidden", 0.13, dash=True)
        sh.line(v(hx0, hy1), v(hx1, hy0), "hidden", 0.13, dash=True)
        for p, q in B.well_railing(st["st"], s, outline, B.next_stairs_of(E, k)):
            for off in (-0.03, 0.03):
                dx, dy = (0.0, off) if abs(p[1] - q[1]) < 1e-9 else (off, 0.0)
                sh.line(v(p[0] + dx, p[1] + dy), v(q[0] + dx, q[1] + dy), "door", 0.25)
        c = v((hx0 + hx1) / 2, (hy0 + hy1) / 2)
        masked_text(sh, (c[0], c[1] + 1.5), "ช่องบันได", 2.2, "center", True)
        masked_text(sh, (c[0], c[1] - 1.8), "ลง", 2.2)


def fixture_spec(t):
    """(name, item, rate, w, d, z0, height) of a fitting or decoration."""
    spec = CAT.SANITARY.get(t)
    if spec is None and t in CAT.DECOR:
        nm, w_, d_, z_, h_ = CAT.DECOR[t]
        spec = (nm, "", 0, w_, d_, z_, h_)
    return spec


def fixture_rect(fx):
    spec = fixture_spec(fx.get("type")) or ("", "", 0, 0.5, 0.5, 0, 0)
    w, d = float(spec[3]), float(spec[4])
    if int(fx.get("dir", 0)) % 2:
        w, d = d, w
    x, y = float(fx["x"]), float(fx["y"])
    return [(x - w / 2, y - d / 2), (x + w / 2, y - d / 2),
            (x + w / 2, y + d / 2), (x - w / 2, y + d / 2)]


def draw_fixtures(sh, v, E, k, labels=True):
    for f in (x for x in E["fixtures"] if x["floor"] == k):
        fx = f["fx"]
        pts = fixture_rect(fx)
        sh.poly([v(*p) for p in pts], "fixture", 0.25)
        t = fx.get("type", "")
        c = v(float(fx["x"]), float(fx["y"]))
        if t.startswith("WC"):
            sh.circle(c, v.len(0.16), "fixture", 0.18)
        elif t in ("LV", "SK1", "SK2"):
            sh.circle(c, v.len(0.12), "fixture", 0.18)
        elif t == "LV2":
            al = int(fx.get("dir", 0)) % 2 == 0
            for o_ in (-0.35, 0.35):
                q = v(float(fx["x"]) + (o_ if al else 0), float(fx["y"]) + (0 if al else o_))
                sh.circle(q, v.len(0.17), "fixture", 0.18)
        elif t == "BT2":
            al = int(fx.get("dir", 0)) % 2 == 0
            rx, ry = (0.68, 0.30) if al else (0.30, 0.68)
            sh.poly([v(float(fx["x"]) + rx * math.cos(a_ * math.pi / 12),
                       float(fx["y"]) + ry * math.sin(a_ * math.pi / 12)) for a_ in range(24)],
                    "fixture", 0.18)
        if labels:
            sh.text((c[0], c[1] - 0.9), t, 1.6, "center", "fixture")


def north(sh, p, r=6):
    sh.circle(p, r, "text", 0.25)
    sh.fill([(p[0], p[1] + r), (p[0] - r * 0.45, p[1] - r * 0.6),
             (p[0], p[1] - r * 0.25)], "text", 0.0)
    sh.poly([(p[0], p[1] + r), (p[0] + r * 0.45, p[1] - r * 0.6),
             (p[0], p[1] - r * 0.25)], "text", 0.25)
    sh.text((p[0], p[1] + r + 1.5), "N", 3.0, "center", "text", True)


def plan_view(sh, E, box=None, pad=3.4, scale=None):
    """A View fitting the building (with grid bubbles) into ``box``."""
    x0, y0, x1, y1 = box or drawing_area()
    bx = bbox(E, pad)
    room = (x1 - x0, y1 - y0 - 14)
    sc = scale or fit_scale((bx[2] - bx[0], bx[3] - bx[1]), room,
                            PLAN_SCALES)
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    w, h = (bx[2] - bx[0]) * k, (bx[3] - bx[1]) * k
    ox = x0 + (x1 - x0 - w) / 2
    oy = y0 + 14 + (y1 - y0 - 14 - h) / 2
    return View(sh, sc, (bx[0], bx[1]), (ox, oy)), sc


# ---------------------------------------------------------------------------
# A — architecture
# ---------------------------------------------------------------------------

A_NOTES = [
    "1. ระยะในเส้นบอกระยะเป็นมิลลิเมตร ระดับและขนาดอื่นเป็นเมตร ยกเว้นระบุเป็นอย่างอื่น ระยะทั้งหมดให้ตรวจสอบที่หน้างานก่อนก่อสร้าง",
    "2. ระดับ ±0.00 คือระดับพื้นชั้นล่างสำเร็จ ระดับดินเดิมให้ตรวจสอบที่หน้างาน",
    "3. ผนังก่ออิฐมอญครึ่งแผ่น ฉาบปูนเรียบทั้งสองด้าน มีเสาเอ็นและคานทับหลัง ค.ส.ล. 0.10 ม. รอบช่องเปิดและทุกระยะไม่เกิน 3.00 ม.",
    "4. วัสดุพื้น ผนัง ฝ้า ตามตารางวัสดุตกแต่ง (พ/ฝ) และสัญลักษณ์ในแปลน",
    "5. ประตู-หน้าต่าง ตามตารางประตู-หน้าต่าง (ป/น) ขนาดเป็นขนาดช่องเปิด",
    "6. งานโครงสร้าง สุขาภิบาล ไฟฟ้า ให้ดูแบบหมวด S, SN, EE ประกอบ",
    "7. วัสดุและการก่อสร้าง ให้เป็นไปตามมาตรฐาน มยผ. และ มอก. ที่เกี่ยวข้อง",
    "8. ห้ามวัดขนาดจากแบบ หากแบบขัดแย้งกันให้แจ้งผู้ออกแบบก่อนดำเนินการ",
]


def a_notes(E=None) -> list:
    """A_NOTES with note 3 as the model has it (review 28 Dec: «ทุกระยะไม่เกิน 3.00 ม.» on A-02 while the
    out-of-plane check asked for panels ≤ 1.40 m): the full-length bands at their heights when it has them."""
    s = (E or {}).get("settings") or {}
    wb = s.get("wall_bands") or {}
    if not wb:
        return list(A_NOTES)
    parts = []
    for key, lab in (("ext", "ผนังภายนอก"), ("int", "ผนังภายใน")):
        if wb.get(key):
            parts.append(f"{lab}ที่ระดับ " + ", ".join(f"+{z:.2f}" for z in wb[key]) + " ม. จากพื้น")
    n3 = ("3. ผนังก่ออิฐมอญครึ่งแผ่น ฉาบปูนเรียบทั้งสองด้าน มีเสาเอ็นและคานทับหลัง ค.ส.ล. 0.10 ม. รอบช่องเปิดและทุกระยะไม่เกิน 3.00 ม. "
          "และเอ็นทับหลังกลางผนังเต็มความยาว (แรงแผ่นดินไหวตั้งฉากผนัง) " + " · ".join(parts))
    return [n3 if n.startswith("3. ") else n for n in A_NOTES]


SYMBOLS = [("ป1", "รหัสประตู"), ("น1", "รหัสหน้าต่าง"), ("พ1", "วัสดุพื้น"),
           ("ฝ1", "ฝ้าเพดาน"), ("±0.00", "ระดับพื้น"), ("grid", "แนวเสา (กริด)")]


def sheet_index(sheets, group, sh, x, y, w=190):
    rows = [(s.code, s.title, str(s.number)) for s in sheets
            if s.group == group]
    return table(sh, x, y, [("แผ่นที่", 24, "center"), ("รายการแบบ", w - 44,
                                                        "left"),
                            ("หน้า", 20, "center")], rows)


def room_schedule(sh, E, x, y, y_min):
    """ตารางวัสดุผิวห้อง: each room's floor (พ), wall (ผ) and ceiling (ฝ)
    codes and its level — the codes of A-14; rows that do not fit are left
    to A-14."""
    if not E:
        return y
    fcodes = finish_codes(E)
    names = {c: n for _k, (c, n) in fcodes.items()}
    sh.text((x, y), "ตารางวัสดุผิวห้อง (พ = พื้น · ผ = ผนัง · ฝ = ฝ้าเพดาน — รายละเอียดดูรายการวัสดุ)", 2.6,
            "left", "text", True)
    rows = []
    for sl in B.room_slabs(E):
        rm = sl["room"]
        pc, wc, cc = room_codes(E, rm, fcodes).split()
        lv = f"±{sl['z']:.2f}" if sl["z"] == 0 else f"+{sl['z']:.2f}"
        rows.append((f"ชั้น {sl['floor'] + 1}", rm.get("name") or "ห้อง", pc, clip(names.get(pc) or "", 44), wc, cc, lv))
    fit = max(0, int((y - 2 - 6 - y_min) / 4.6))
    more = len(rows) - fit
    if more > 0:
        rows = rows[:max(fit - 1, 0)] + [("", f"… อีก {more + 1} ห้อง ดูแผ่นรายการวัสดุ", "", "", "", "", "")]
    return table(sh, x, y - 2, [("ชั้น", 14.0, "center"), ("ห้อง", 40.0, "left"), ("พ", 10.0, "center"),
                                ("วัสดุพื้น", 82.0, "left"), ("ผ", 10.0, "center"), ("ฝ", 10.0, "center"),
                                ("ระดับ", 24.0, "center")], rows, h=2.0, row_h=4.6, head_h=6.0)


def a_index(sh, sheets, info, E=None):
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0 + 95, y1 - 6), "สารบัญแบบสถาปัตยกรรม", 4.0, "center", "text",
            True)
    y_ = sheet_index(sheets, "A", sh, x0, y1 - 12, 190)
    room_schedule(sh, E, x0, y_ - 8, y0 + 4)
    y = notes_block(sh, x0 + 197, y1 - 6, "รายการประกอบแบบ",
                    a_notes(E), 2.2, 40)
    y = notes_block(sh, x0 + 197, y - 4, "ข้อมูลอาคาร",
                    list(info.get("summary") or []) + (storey_rules(E) if E else []), 2.2, 40)
    symbols_legend(sh, x0 + 264, y1 - 6, min(60.0, x1 - x0 - 266))


def symbols_legend(sh, x, y, w=60.0):
    """สัญลักษณ์แบบ: each symbol drawn as it appears on the sheets, with
    what it means — dimensions, wall hatches, tags, section and detail
    marks, levels and grid lines."""
    sh.text((x, y), "สัญลักษณ์แบบ", 3.4, "left", "text", True)
    rh = 7.5
    sx, tx = x + 12, x + 25
    yy = y - 7
    sh.rect(x, yy - 17 * rh - 1, x + w, yy + 3.5, "text", 0.25)
    sh.line((x + 23.5, yy + 3.5), (x + 23.5, yy - 17 * rh - 1), "text", 0.18)

    def row(text):
        nonlocal yy
        sh.text((tx, yy - 0.8), text, 1.9)
        sh.line((x, yy - rh / 2 - 0.5), (x + w, yy - rh / 2 - 0.5), "text", 0.1)
        yy -= rh

    def dim(kind):
        a, b = sx - 9, sx + 9
        sh.line((a, yy), (b, yy), "dim", 0.13)
        for t in (a, b):
            if kind == "arrow":
                sh.poly([(t, yy), (t + (1.6 if t == a else -1.6), yy + 0.6),
                         (t + (1.6 if t == a else -1.6), yy - 0.6)], "dim", 0.13)
            elif kind == "tick":
                sh.line((t - 0.8, yy - 0.8), (t + 0.8, yy + 0.8), "dim", 0.25)
            else:
                sh.circle((t, yy), 0.5, "dim", 0.13)
            sh.line((t, yy - 1.4), (t, yy + 1.4), "dim", 0.13)
        sh.text((sx, yy + 0.8), "2.00", 1.6, "center", "dim")
    dim("arrow")
    row("ระยะ ริม – ริม")
    dim("tick")
    row("ระยะ ริม – ศูนย์กลาง")
    dim("dot")
    row("ระยะ ศูนย์กลาง – ศูนย์กลาง")
    sh.line((sx - 9, yy - 1), (sx - 5, yy + 1.2), "text", 0.13)
    sh.line((sx - 5, yy + 1.2), (sx + 9, yy + 1.2), "text", 0.13)
    sh.text((sx + 2, yy + 1.6), "ระบุ", 1.6, "center")
    row("เส้นชี้แสดงรายละเอียด")
    for kind, text in (("brick", "ผนังก่ออิฐฉาบปูน"), ("conc", "ผนัง/โครงสร้าง ค.ส.ล."),
                       ("light", "ผนังโครงเบา (ยิปซัม/ไฟเบอร์ซีเมนต์)"), ("soil", "รูปตัดดิน")):
        a, b = sx - 9, sx + 9
        if kind == "soil":
            sh.line((a, yy - 1), (b, yy - 1), "cut", 0.35)
            for i in range(9):
                sh.line((a + i * 2, yy - 1), (a + i * 2 + 1.5, yy + 1), "hatch", 0.13)
        else:
            sh.rect(a, yy - 1.2, b, yy + 1.2, "wall", 0.3)
            if kind == "brick":
                for i in range(1, 6):
                    sh.line((a + i * 3, yy - 1.2), (a + i * 3, yy + 1.2), "hatch", 0.13)
            elif kind == "conc":
                sh.fill([(a, yy - 1.2), (b, yy - 1.2), (b, yy + 1.2), (a, yy + 1.2)], "hatch", 0.55)
            else:
                sh.line((a, yy), (b, yy), "hatch", 0.13, True)
        row(text)
    # room tag
    sh.rect(sx - 8, yy - 2.2, sx + 8, yy + 2.2, "text", 0.18)
    sh.text((sx, yy + 0.3), "ชื่อห้อง", 1.6, "center", "text", True)
    sh.text((sx, yy - 1.9), "พ1 ผ2 ฝ1 ±0.00", 1.3, "center")
    row("ชื่อห้อง รหัสพื้น(พ) ผนัง(ผ) ฝ้า(ฝ) ระดับ")
    sh.text((sx, yy - 0.8), "ป1", 2.4, "center", "door")
    row("หมายเลขประตู (ตารางประตู)")
    sh.circle((sx, yy), 2.4, "window", 0.18)
    sh.text((sx, yy - 0.9), "น1", 2.0, "center", "window")
    row("หมายเลขหน้าต่าง (ตารางหน้าต่าง)")
    wall_tag(sh, (sx, yy), 1, 2.2)
    row("หมายเลขชนิดผนัง (ตามสัญลักษณ์ผนัง)")
    # section mark
    sh.circle((sx - 5, yy), 2.6, "text", 0.25)
    sh.line((sx - 7.6, yy), (sx - 2.4, yy), "text", 0.18)
    sh.text((sx - 5, yy + 0.4), "ก", 1.6, "center")
    sh.text((sx - 5, yy - 2.0), "A-08", 1.2, "center")
    sh.line((sx - 2.4, yy), (sx + 8, yy), "text", 0.35, True)
    row("แนวตัด (รูปตัด / เลขแผ่น)")
    sh.circle((sx, yy), 2.8, "text", 0.25)
    sh.line((sx - 2.8, yy), (sx + 2.8, yy), "text", 0.18)
    sh.text((sx, yy + 0.5), "1", 1.6, "center")
    sh.text((sx, yy - 2.0), "S-09", 1.2, "center")
    row("แบบขยาย (เลข / แผ่นที่)")
    elev_marker(sh, (sx, yy), "A-13", 1.6)
    row("รูปด้านภายใน A B C D / แผ่นที่")
    sh.poly([(sx - 1.5, yy + 1.5), (sx + 1.5, yy + 1.5), (sx, yy)], "dim", 0.18)
    sh.line((sx - 5, yy), (sx + 8, yy), "dim", 0.13)
    sh.text((sx + 3, yy + 0.6), "+0.00", 1.5)
    row("ระดับ (อ้างอิง ±0.00 = พื้นชั้น 1)")
    sh.circle((sx, yy), 2.6, "grid", 0.25)
    sh.text((sx, yy - 0.9), "A", 2.2, "center", "grid")
    row("แนวเสา (กริดไลน์)")
    yy -= 2
    sh.text((x, yy - 1), "หมายเหตุ: ใช้ตัวเลขที่เขียนกำกับ ห้ามวัดจากแบบ", 1.8)
    # อักษรย่อ — as the standard sets list them (A-02 สัญลักษณ์และอักษรย่อ)
    yy -= 8
    sh.text((x, yy), "อักษรย่อ", 3.0, "left", "text", True)
    yy -= 4.5
    for ab, full in ABBREVIATIONS:
        sh.text((x + 1, yy), ab, 1.8, "left", "text", True)
        sh.text((x + 17, yy), full, 1.8)
        yy -= 3.4


#: อักษรย่อในแบบ (the standard sets' A-02)
ABBREVIATIONS = (("คสล.", "คอนกรีตเสริมเหล็ก"), ("F", "ฐานราก"), ("PC", "ตอม่อ"), ("C", "เสา"),
                 ("GB", "คานคอดิน"), ("B", "คานชั้นบน"), ("RB", "คานหลังคา"), ("S", "พื้น คสล."),
                 ("ST", "บันได"), ("ป", "ประตู"), ("น", "หน้าต่าง"), ("พ / ผ / ฝ", "พื้น / ผนัง / ฝ้า"),
                 ("DB", "เหล็กข้ออ้อย SD40"), ("RB", "เหล็กเส้นกลม SR24"), ("@", "ระยะห่าง"),
                 ("±0.00", "ระดับพื้นชั้น 1"), ("ม. / ซม.", "เมตร / เซนติเมตร"))


def storey_rules(E) -> list:
    """The building-control rules the drawings must show for the building's
    height (จำนวนชั้น): what changes at 2, 3, 4 storeys and 23 m."""
    n, H = E["n"], E["H"]
    height = n * H
    out = [f"อาคาร {n} ชั้น สูงประมาณ {height:.2f} ม. (ถึงพื้นชั้นดาดฟ้า/หลังคา)"]
    if n >= 2:
        out.append("บันได: ลูกตั้งไม่เกิน 20 ซม. ลูกนอนไม่น้อยกว่า 22 ซม. กว้างไม่น้อยกว่า 80 ซม. ช่วงละไม่เกิน 3.00 ม. "
                   "มีชานพัก ราวบันได/ราวกันตก "
                   "(กฎกระทรวง ฉบับที่ 55 พ.ศ. 2543 ข้อ 22) — ดูแบบขยายบันได")
    if n >= 4:
        out.append("อาคารสูงตั้งแต่ 4 ชั้น: ต้องมีบันไดหนีไฟที่ไม่ใช่บันไดแนวดิ่งเพิ่มอีกอย่างน้อย 1 แห่ง "
                   "(กฎกระทรวง ฉบับที่ 55 ข้อ 27) และระบบป้องกันเพลิงไหม้/สัญญาณเตือนเพลิงไหม้ "
                   "(กฎกระทรวง ฉบับที่ 39 พ.ศ. 2537)")
    if height >= 23.0:
        out.append("อาคารสูงตั้งแต่ 23 ม.: เป็นอาคารสูงตามกฎกระทรวง ฉบับที่ 33 (พ.ศ. 2535) — ต้องออกแบบระบบ"
                   "ความปลอดภัยเพิ่มเติม (ลิฟต์ดับเพลิง บันไดหนีไฟปิดล้อม ระบบท่อยืน) โดยวิศวกรผู้มีใบอนุญาต")
    return out


def a_fence(sh, E, fc):
    """แบบขยายรั้วและประตูรั้ว (studied from the DPT house set A-24…A-26, drawn our own way): the
    fence bay in elevation and in section, the sliding gate in elevation, its latch — 1:25 / 1:10."""
    from core import wanic_fence as FE
    x0, y0, x1, y1 = drawing_area()
    h = fc["h"]
    sp = fc["sp"]
    k = 1000.0 / 25                                     # mm per m at 1:25
    steel = fc["kind"] == "steel"

    def lab(p, q, text):
        sh.line(p, q, "text", 0.13)
        sh.line(q, (q[0] + len(text) * 1.0 + 2, q[1]), "text", 0.13)
        sh.text((q[0] + 1, q[1] + 0.8), text, 2.0)
    # 1) the fence bay, elevation 1:25
    ox, oy = x0 + 20, y1 - 30 - h * k
    gy = oy                                             # ground on the sheet
    sh.line((ox - 10, gy), (ox + sp * k + 30, gy), "cut", 0.5)
    for i in range(int((sp * k + 40) / 4)):
        sh.line((ox - 10 + i * 4, gy), (ox - 6 + i * 4, gy - 3), "hatch", 0.13)
    for s_ in (0.0, sp):                                 # two posts
        px = ox + s_ * k
        sh.rect(px - FE.POST / 2 * k, gy, px + FE.POST / 2 * k, gy + (h + 0.10) * k, "cut", 0.35)
        sh.rect(px - (FE.POST / 2 + 0.02) * k, gy + (h + 0.10) * k, px + (FE.POST / 2 + 0.02) * k,
                gy + (h + 0.15) * k, "cut", 0.25)
    a, b = ox + FE.POST / 2 * k, ox + (sp - FE.POST / 2) * k
    if steel:
        sh.rect(a, gy, b, gy + FE.LOW_WALL * k, "wall", 0.25)
        for z_ in (FE.LOW_WALL + 0.20, h - 0.25):
            sh.rect(a, gy + z_ * k, b, gy + (z_ + FE.RAIL) * k, "wall", 0.25)
        u = a + FE.PICKET_SP / 2 * k
        while u < b - 2:
            sh.line((u, gy + (FE.LOW_WALL + 0.04) * k), (u, gy + h * k - 1.0), "wall", 0.25)
            sh.line((u - 0.5, gy + h * k - 1.0), (u + 0.5, gy + h * k), "wall", 0.25)   # 45° cut
            u += FE.PICKET_SP * k
        lab((a + 30, gy + h * k - 2), (a + 45, gy + h * k + 14), "เหล็ก □ 1\"x1\" LG. ปลายตัด 45° @ 0.15 ม.")
        lab((a + 60, gy + (h - 0.23) * k), (a + 75, gy + h * k + 8), "เหล็ก □ 2\"x2\" LG. หนา 3.2 มม.")
        lab((a + 20, gy + 0.3 * k), (b + 12, gy + 0.9 * k), "ผนังก่ออิฐครึ่งแผ่น ฉาบเรียบ 2 ด้าน สูง 0.50 ม.")
    else:
        sh.rect(a, gy, b, gy + h * k, "wall", 0.25)
        lab((a + 20, gy + h * k / 2), (b + 12, gy + h * k / 2 + 6), "ผนังก่อคอนกรีตบล็อก ฉาบเรียบ 2 ด้าน")
    lab((ox, gy + 1.0 * k), (ox - 15, gy + h * k + 20), "เสา คสล. 0.20x0.20 ม. 4-DB12 ปลอก RB6@0.15")
    sh.line((ox, gy - 6), (ox + sp * k, gy - 6), "dim", 0.18)
    sh.text((ox + sp * k / 2, gy - 9), f"{sp:.2f} (ระยะเสาไม่เกิน)", 2.2, "center", "dim")
    sh.line((ox - 6, gy), (ox - 6, gy + h * k), "dim", 0.18)
    sh.text((ox - 8, gy + h * k / 2), mm(h), 2.2, "center", "dim", angle=90)
    caption(sh, (ox + sp * k / 2, y0 + 8 + (oy - y0) * 0 + (y1 - y0) * 0.5 - 6), "รูปด้านรั้ว", "1:25")
    # 2) the fence section 1:25, with the post footing
    sx = ox + sp * k + 95
    sh.rect(sx - FE.FOOT[0] / 2 * k, gy - FE.FOOT[2] * k, sx + FE.FOOT[0] / 2 * k,
            gy - (FE.FOOT[2] - FE.FOOT[1]) * k, "cut", 0.35)
    sh.rect(sx - FE.BEAM[0] / 2 * k, gy - FE.BEAM[1] * k, sx + FE.BEAM[0] / 2 * k, gy, "cut", 0.35)
    if steel:
        sh.rect(sx - 0.06 * k, gy, sx + 0.06 * k, gy + FE.LOW_WALL * k, "cut", 0.35)
        sh.line((sx, gy + FE.LOW_WALL * k), (sx, gy + h * k), "wall", 0.35)
    else:
        sh.rect(sx - 0.07 * k, gy, sx + 0.07 * k, gy + h * k, "cut", 0.35)
    sh.line((sx - 25, gy), (sx + 25, gy), "cut", 0.5)
    lab((sx, gy - (FE.FOOT[2] - 0.1) * k), (sx + 15, gy - 0.4 * k), "ฐานราก คสล. 0.60x0.60x0.20 ม. "
        "ตะแกรง DB12@0.15 ลึก 0.80 ม.")
    lab((sx, gy - 0.15 * k), (sx + 15, gy + 0.2 * k), "คานคอดินรั้ว 0.15x0.30 ม. 4-DB12 ปลอก RB6@0.15")
    caption(sh, (sx, gy - FE.FOOT[2] * k - 22), "รูปตัดรั้ว", "1:25")
    # 3) the sliding gate 1:25 (bottom half of the sheet)
    gw = fc["gate"][1] - fc["gate"][0]
    gx, gy2 = x0 + 20, y0 + 30
    sh.line((gx - 8, gy2), (gx + gw * k + 30, gy2), "cut", 0.5)
    sh.rect(gx, gy2 + 0.08 * k, gx + gw * k, gy2 + (h - 0.20) * k, "wall", 0.35)
    sh.rect(gx, gy2 + 0.13 * k, gx + gw * k, gy2 + 0.58 * k, "hatch", 0.18)
    sh.line((gx, gy2 + 0.58 * k), (gx + gw * k, gy2 + 0.58 * k), "wall", 0.25)
    u = gx + FE.PICKET_SP / 2 * k
    while u < gx + gw * k - 2:
        sh.line((u, gy2 + 0.63 * k), (u, gy2 + h * k), "wall", 0.25)
        u += FE.PICKET_SP * k
    for w_ in (0.35, gw / 2, gw - 0.35):
        sh.circle((gx + w_ * k, gy2 + 0.04 * k), 0.038 * k, "wall", 0.25)
    lab((gx + gw * k * 0.5, gy2 + 0.35 * k), (gx + gw * k + 8, gy2 + 0.3 * k), "แผ่นเหล็กทึบ หนา 4 มม.")
    lab((gx + 0.35 * k, gy2 + 0.04 * k), (gx + gw * k + 8, gy2 - 0.2 * k), "ล้อเหล็ก Ø 3\" บนรางเหล็กฝังพื้น")
    lab((gx + 3, gy2 + 1.0 * k), (gx + gw * k + 8, gy2 + 1.1 * k), "กลอนประตู + แผ่นเหล็ก 9 มม. เจาะรูคล้องกุญแจ")
    sh.line((gx, gy2 - 6), (gx + gw * k, gy2 - 6), "dim", 0.18)
    sh.text((gx + gw * k / 2, gy2 - 9), mm(gw), 2.2, "center", "dim")
    caption(sh, (gx + gw * k / 2, y0 + 8), "รูปด้านประตูรั้วบานเลื่อน", "1:25")
    notes_block(sh, x1 - 95, y0 + 70, "หมายเหตุ", [
        "1. เหล็กกล่องทุกชิ้นทาสีกันสนิม 1 เที่ยว สีน้ำมันทับหน้า 2 เที่ยว",
        "2. เสาและคานรั้ว คอนกรีต fc′ 240 กก./ตร.ซม. หุ้มเหล็ก 3 ซม.",
        "3. แนวรั้วตามแนวเขตที่ดินจริง — ระยะในแบบเป็นระยะสมมติของผังบริเวณ",
        "4. รางประตูฝังในพื้นคอนกรีตทางเข้า ให้ระดับเสมอผิวพื้น",
    ], 2.2, 50)


def _site_outfall(sh, v, E):
    """The drain out of the lot on the site plan: the pipe (dashed), the last manhole, its note."""
    from core import wanic_mep as M
    of = M.outfall(E, E["settings"])
    if not of:
        return
    sh.line(v(*of["start"]), v(*of["mh"]), "dim", 0.35, True)
    sh.line(v(*of["mh"]), v(*of["end"]), "dim", 0.35, True)
    q0, q1 = v(of["mh"][0] - 0.3, of["mh"][1] - 0.3), v(of["mh"][0] + 0.3, of["mh"][1] + 0.3)
    sh.rect(q0[0], q0[1], q1[0], q1[1], "wall", 0.3)
    sh.line(q0, q1, "wall", 0.15)
    p_ = v(*of["mh"])
    # its note on a white patch, written after the site's dimensions so none of them runs through it
    sh._late_notes = getattr(sh, "_late_notes", []) + [((p_[0] + 2.5, p_[1] + 1.6), "บ่อพักสุดท้าย → ท่อสาธารณะ")]


def _carport_box(E):
    """(x0, y0, x1, y1) of the car port's floor, or None (wanic_carport)."""
    from core import wanic_carport as CP
    L = CP.layout(E.get("_data")) if E.get("_data") is not None else None
    return None if L is None else (L["x0"], L["y0"], L["x0"] + L["W"], L["y0"] + L["D"])


def _site_carport(sh, v, E):
    """โรงจอดรถแยกจากตัวอาคาร on the site plan: its floor, the columns, the roof's outline (dashed), its name."""
    from core import wanic_carport as CP
    L = CP.layout(E["_data"]) if E.get("_data") is not None else None
    if L is None:
        return
    x0_, y0_, W, D = L["x0"], L["y0"], L["W"], L["D"]
    pts = [(x0_, y0_), (x0_ + W, y0_), (x0_ + W, y0_ + D), (x0_, y0_ + D)]
    sh.fill([v(*p) for p in pts], "hatch", 0.93)
    sh.poly([v(*p) for p in pts], "wall", 0.35, True)
    o = CP.OVER
    sh.poly([v(x0_ - o, y0_ - o), v(x0_ + W + o, y0_ - o), v(x0_ + W + o, y0_ + D + o), v(x0_ - o, y0_ + D + o)],
            "roof", 0.18, True, True)
    for x in L["xs"]:
        for y in L["ys"]:
            q0, q1 = v(x - 0.05, y - 0.05), v(x + 0.05, y + 0.05)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.30)
    c = v(x0_ + W / 2, y0_ + D / 2)
    sh.text((c[0], c[1] + 1.0), f"โรงจอดรถ {L['cars']} คัน", 2.4, "center", "text", True)
    sh.text((c[0], c[1] - 2.4), f"{W:.2f} × {D:.2f} ม. (ดูแบบขยาย)", 1.8, "center", "text")


def a_carport(sh, E):
    """แบบขยายโรงจอดรถ (owner, 8 Dec — the free-standing car port of :mod:`core.wanic_carport`): the plan, the side
    elevation (the slope, heights), the front elevation, the footing section and the notes — 1:75 / 1:25."""
    import math as _m
    from core import wanic_carport as CP
    L = CP.layout(E["_data"])
    x0, y0, x1, y1 = drawing_area()
    W, D, tan = L["W"], L["D"], L["tan"]
    o = CP.OVER
    k = 1000.0 / 75
    xs = [x - L["x0"] for x in L["xs"]]
    ys = [y - L["y0"] for y in L["ys"]]

    def lab(p, q, text):
        sh.line(p, q, "text", 0.13)
        sh.line(q, (q[0] + len(text) * 1.0 + 2, q[1]), "text", 0.13)
        sh.text((q[0] + 1, q[1] + 0.8), text, 2.0)
    # 1) plan 1:75 (1:100 for three cars, its notes clear of the side elevation) — the front at the top
    sp = 100 if W > 7.0 else 75
    kp = 1000.0 / sp
    px, py = x0 + 15, y1 - 34 - (D + 2 * o) * kp

    def P(a, b):
        return (px + (a + o) * kp, py + (D + o - b) * kp)
    sh.poly([P(0, 0), P(W, 0), P(W, D), P(0, D)], "wall", 0.35, True)
    sh.poly([P(-o, -o), P(W + o, -o), P(W + o, D + o), P(-o, D + o)], "roof", 0.18, True, True)
    for x in xs:
        for y in ys:
            q0, q1 = P(x - 0.05, y - 0.05), P(x + 0.05, y + 0.05)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.2)
    yb = ys[1] - 0.05 - 0.03
    sh.rect(P(0.05, yb)[0], P(0.05, yb)[1], P(W - 0.05, yb - 0.02)[0], P(W - 0.05, yb - 0.02)[1], "wall", 0.35)
    for c in range(L["cars"]):                                          # the car outline, the wheel stops
        cx = W / L["cars"] * (c + 0.5)
        sh.poly([P(cx - 0.9, 0.6), P(cx + 0.9, 0.6), P(cx + 0.9, 5.1), P(cx - 0.9, 5.1)], "dim", 0.13, True, True)
        for sd in (-1, 1):
            a_ = cx + sd * 0.55
            q0, q1 = P(a_ - 0.30, D - 1.00), P(a_ + 0.30, D - 0.85)
            sh.rect(min(q0[0], q1[0]), min(q0[1], q1[1]), max(q0[0], q1[0]), max(q0[1], q1[1]), "wall", 0.25)
    for i, x in enumerate(xs):
        sh.text((P(x, -o)[0], P(x, -o)[1] - 6), "ABCDEFGH"[i], 2.6, "center", "grid", True)
    vv = lambda a, b: P(a, b)                                           # noqa: E731 — the plan's own frame
    dim_chain(sh, vv, [0.0] + [x for x in xs[1:-1]] + [W], -o - 0.6, "x")
    dim_chain(sh, vv, [-o, 0.0, W, W + o], -o - 1.3, "x")
    lab(P(W * 0.3, yb), (P(W + o, 0)[0] + 6, P(0, D * 0.75)[1]), "ระแนงไม้เทียม 0.10 ม. เว้นร่อง 3 ซม.")
    lab(P(W * 0.7, D * 0.55), (P(W + o, 0)[0] + 6, P(0, D * 0.55)[1]), "พื้น คสล. หนา 0.10 ม. Wire Mesh Ø4 @0.20")
    lab(P(W * 0.25, D - 0.9), (P(W + o, 0)[0] + 6, P(0, D * 0.35)[1]), "กันล้อคอนกรีตสำเร็จรูป")
    lab(P(xs[-1], ys[0]), (P(W + o, 0)[0] + 6, P(0, D * 0.15)[1]), "เสาเหล็กกล่อง 100×100×3.2 มม.")
    caption(sh, ((P(0, 0)[0] + P(W, 0)[0]) / 2, py - 12), f"แปลนโรงจอดรถ {L['cars']} คัน", f"1:{sp}")
    # 2) side elevation 1:75 (the slope: high at the front)
    ex, ey = x0 + 182, y1 - 34 - (CP.SLAB_T + CP.CLEAR_H + 1.2) * k
    top = L["beam_top"]

    def S(b, z):                                                         # b along the depth from the front
        return (ex + (b + o) * k, ey + z * k)
    sh.line(S(-o - 1.0, 0.0), S(D + o + 1.0, 0.0), "cut", 0.5)
    sh.rect(S(0, 0)[0], S(0, 0)[1], S(D, CP.SLAB_T)[0], S(D, CP.SLAB_T)[1], "cut", 0.35)
    for y in ys:
        sh.rect(S(y - 0.05, 0)[0], S(0, CP.SLAB_T)[1], S(y + 0.05, 0)[0], S(0, top(L["y0"] + y) - CP.BEAM[0])[1],
                "wall", 0.35)
    prof = [(b, z + CP.PURLIN_H) for b, z in CP.profile(L)]          # the roof as the house's: lean-to / gable
    zt = [prof[0][1], prof[-1][1]]
    zmax = max(z for _b, z in prof)
    fh = L["fascia_h"]
    sh.poly([S(b, z - CP.PURLIN_H - CP.BEAM[0]) for b, z in prof] + [S(b, z + 0.06) for b, z in prof[::-1]],
            "wall", 0.35, True)
    sh.poly([S(b, z + 0.06 - fh) for b, z in prof] + [S(b, z + 0.06) for b, z in prof[::-1]], "roof", 0.25, True)
    sh.line(S(-o - 0.5, 0.0), S(-o - 0.5, CP.SLAB_T + CP.CLEAR_H), "dim", 0.13)
    sh.text((S(-o - 0.5, 0)[0] - 1.5, S(0, (CP.SLAB_T + CP.CLEAR_H) / 2)[1]), f"{CP.CLEAR_H:.2f} (ช่องลอดใต้คาน)",
            2.0, "center", "dim", angle=90)
    lab(S(D * 0.4, top(L["y0"] + D * 0.4) + 0.05), (S(D * 0.4, 0)[0] + 10, S(0, zmax + 0.9)[1]),
        f"เมทัลชีท 0.47 มม. บุฉนวน PU ลาด {L['pitch']:g}° สีเดียวกับหลังคาบ้าน")
    lab(S(-o, zt[0] - 0.1), (S(-o, 0)[0] - 4, S(0, max(z for _b, z in prof) + 0.6)[1]),
        f"เชิงชายไฟเบอร์ซีเมนต์ สูง {fh:.2f} ม.")
    lab(S(D * 0.7, top(L["y0"] + D * 0.7) - 0.08), (S(D * 0.45, 0)[0], S(0, zt[1] - 1.3)[1]),
        f"คาน {L['beam_lbl'].replace(' ', '')} · แป C75×45 @0.80")
    lab(S(D + o, zt[1] - 0.1), (S(D * 0.45, 0)[0], S(0, zt[1] - 1.9)[1]), "รางน้ำ + ท่อลง PVC Ø3\"")
    caption(sh, (S(D / 2, 0)[0], ey - 10), "รูปด้านข้างโรงจอดรถ", "1:75")
    # 3) front elevation 1:75 (from the drive), under the side elevation
    fx, fy = ex, ey - 30 - (zmax + 0.1) * k

    def F(a, z):
        return (fx + (a + o) * k, fy + z * k)
    sh.line(F(-o - 1.0, 0.0), F(W + o + 1.0, 0.0), "cut", 0.5)
    for x in xs:
        sh.rect(F(x - 0.05, 0)[0], F(0, CP.SLAB_T)[1], F(x + 0.05, 0)[0], F(0, top(L["y0"] + ys[0]) - CP.BEAM[0])[1],
                "wall", 0.35)
    sh.rect(F(-o, 0)[0], F(0, zt[0] + 0.06 - fh)[1], F(W + o, 0)[0], F(0, zt[0] + 0.06)[1], "roof", 0.35)
    ridge = max(z for _b, z in prof)
    if ridge > zt[0] + 0.05:                                            # a gable: its slope rising behind
        sh.rect(F(-o, 0)[0], F(0, zt[0] + 0.06)[1], F(W + o, 0)[0], F(0, ridge + 0.06)[1], "roof", 0.25)
        sh.line(F(-o, ridge + 0.06), F(W + o, ridge + 0.06), "roof", 0.35)
    z = 0.30
    while z + CP.SLAT[0] <= 2.40 + 1e-6:
        sh.line(F(0.05, z), F(W - 0.05, z), "hatch", 0.13)
        z += CP.SLAT[0] + CP.SLAT[1]
    sh.line(F(-o - 0.4, 0.0), F(-o - 0.4, ridge + 0.06), "dim", 0.13)
    sh.text((F(-o - 0.4, 0)[0] - 2.0, F(0, (ridge + 0.06) / 2)[1]), mm(ridge + 0.06), 2.0, "center", "dim",
            angle=90)
    caption(sh, (F(W / 2, 0)[0], fy - 10), "รูปด้านหน้าโรงจอดรถ", "1:75")
    # 4) footing section 1:25, bottom left
    k2 = 1000.0 / 25
    gx, gy = x0 + 40, y0 + 52
    sh.line((gx - 30, gy), (gx + 30, gy), "cut", 0.5)
    f_ = CP.foot(E["_data"])
    sh.rect(gx - f_[0] / 2 * k2, gy - f_[2] * k2, gx + f_[0] / 2 * k2, gy - (f_[2] - f_[1]) * k2, "cut", 0.35)
    sh.rect(gx - 0.125 * k2, gy - (f_[2] - f_[1]) * k2, gx + 0.125 * k2, gy + CP.SLAB_T * k2, "cut", 0.35)
    sh.rect(gx - 0.05 * k2, gy + CP.SLAB_T * k2, gx + 0.05 * k2, gy + (CP.SLAB_T + 0.6) * k2, "wall", 0.35)
    lab((gx, gy - (f_[2] - 0.08) * k2), (gx + 22, gy - 0.5 * k2), f"ฐานราก {f_[0]:.2f}×{f_[0]:.2f}×{f_[1]:.2f} ม. DB12@0.15 สองทาง")
    lab((gx, gy - 0.3 * k2), (gx + 22, gy - 0.15 * k2), "ตอม่อ 0.25×0.25 ม. 4-DB12 ปลอก RB6@0.15")
    lab((gx, gy + (CP.SLAB_T + 0.02) * k2), (gx + 22, gy + 0.25 * k2), "เพลทฐานเสา 200×200×9 มม. + J-bolt 4-Ø12")
    caption(sh, (gx + 30, gy - f_[2] * k2 - 6), "รูปตัดฐานรากเสา", "1:25")
    notes_block(sh, x1 - 72, y0 + 62, "หมายเหตุ", [
        f"1. โรงจอดรถตั้งแยกจากตัวอาคาร {CP.SIDES[L['side']]} ห่างผนังบ้าน {L['gap']:.2f} ม. ไม่ฝากโครงสร้างกับตัวบ้าน",
        "2. เหล็กโครงสร้างทาสีกันสนิม 2 เที่ยว สีจริงโทนเข้ม 2 เที่ยว รอยเชื่อมเจียเรียบ",
        "3. คอนกรีต fc′ 240 กก./ตร.ซม. หุ้มเหล็ก 5 ซม. (ฐานราก) · พื้นตัดรอยต่อทุก 3.00 ม.",
        (f"4. หลังคาจั่วลาด {L['pitch']:g}° ตามทรงหลังคาบ้าน ลงรางน้ำหน้า-หลัง ต่อท่อลงบ่อพัก/ทางระบายน้ำ"
         if L["style"] == "gable" else
         f"4. หลังคาเพิงลาด {L['pitch']:g}° ตามทรงหลังคาบ้าน ลงรางน้ำด้านหลัง ต่อท่อลงบ่อพัก/ทางระบายน้ำ"),
        "5. ราคาวัสดุที่พาณิชย์ไม่มีรายการ ใช้ราคาอ้างอิงท้องตลาด ปรับตามสืบราคาจริงได้",
    ], 1.9, 40)


def location_map(sh, x, ytop, w, h, info, road=""):
    """แผนที่สังเขป (A01 A-01: «SITE LOCATION») — a key map not to scale in a ruled box: the public road
    the lot fronts, the side road, the site hatched with «สถานที่ก่อสร้าง», the north and the place
    (info «location»). The surveyor redraws it from the real map when one is at hand."""
    yb = ytop - h
    sh.rect(x, yb, x + w, ytop, "text", 0.35)
    st = (info or {}).get("site_streetmap") or {}
    if st.get("png"):                                       # the real street map round the lot (owner 31 Dec)
        try:
            import base64
            from PySide6.QtCore import QBuffer
            from PySide6.QtGui import QImage
            img = QImage.fromData(base64.b64decode(st["png"]))
            bx0, by0, bx1, by1 = x + 1, yb + 6.5, x + w - 1, ytop - 6.5
            asp = (by1 - by0) / (bx1 - bx0)
            cw, ch = img.width(), img.height()
            if ch / cw > asp:
                cut = img.copy(0, int((ch - cw * asp) / 2), cw, int(cw * asp))
            else:
                cut = img.copy(int((cw - ch / asp) / 2), 0, int(ch / asp), ch)
            b = QBuffer()
            b.open(QBuffer.WriteOnly)
            cut.save(b, "PNG")
            sh.items.insert(0, ("image", (bx0, by0, bx1, by1), "image", bytes(b.data())))
            cx_, cy_ = (bx0 + bx1) / 2, (by0 + by1) / 2
            sh.circle((cx_, cy_), 2.2, "wall", 0.5)
            sh.text((cx_ + 3, cy_ + 2.5), "สถานที่ก่อสร้าง", 2.2, "left", "text", True)
            sh.text((x + 2, ytop - 4.5), "แผนที่สังเขป (แผนที่ถนนจริง รอบแปลง 250 ม.)", 2.8, "left", "text", True)
            north(sh, (x + w - 8, yb + 14), 4.0)
            loc = str(info.get("location") or "").strip()
            ll = str(info.get("map_latlon") or "").strip()
            fit(sh, (x + 2, yb + 3), (("ที่ตั้ง " + loc) if loc else "ที่ตั้ง (ระบุตำบล อำเภอ จังหวัด)")
                + (f" · พิกัด {ll}" if ll else "") + " · แผนที่: Esri World Street Map", 2.0, 70)
            sh_ = map_sheet_label(ll)
            if sh_:
                fit(sh, (x + 1, yb - 3.2), sh_, 2.0, 70)
            return yb
        except Exception:                                   # noqa: BLE001 — back to the sketch
            pass
    sh.text((x + 2, ytop - 4.5), "แผนที่สังเขป (ไม่ตามมาตราส่วน)", 2.8, "left", "text", True)
    ry = yb + h * 0.30                                   # the main road across the box
    for dy in (0.0, 7.0):
        sh.line((x + 3, ry + dy), (x + w - 3, ry + dy), "grid", 0.35)
    road = str(info.get("map_road") or "").strip() or road
    fit(sh, (x + w / 2, ry + 2.3), road or "ถนนสาธารณะ", 2.0, 40, "center")
    sx = x + w * 0.22                                    # a side road up from it
    for dx in (0.0, 5.0):
        sh.line((sx + dx, ry + 7.0), (sx + dx, ytop - 8), "grid", 0.25)
    side = str(info.get("map_side") or "").strip()
    if side:
        fit(sh, (sx - 1.2, ry + 9.0), side, 1.9, 22, "right")
    # the places a visitor finds the site by (the surveyor's own: a temple, a school, km post …) — the
    # first three on the far side of the road and up the side road
    marks = [m.strip() for m in str(info.get("map_marks") or "").replace("،", ",").split(",") if m.strip()][:3]
    for k_, (mx, my) in enumerate(((x + w * 0.80, ry - 5.0), (sx + 9.0, ytop - 14.0), (x + w * 0.12, ry - 5.0))):
        if k_ < len(marks):
            sh.rect(mx - 1.6, my - 1.6, mx + 1.6, my + 1.6, "wall", 0.30)
            fit(sh, (mx, my - 4.2), marks[k_], 1.9, 26, "center")
    bx0, by0 = x + w * 0.52, ry + 11
    bx1, by1 = bx0 + w * 0.22, by0 + h * 0.26
    pts = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
    sh.fill(pts, "hatch", 0.55)
    sh.poly(pts, "wall", 0.5, True)
    sh.line((bx0 + 3, by1), (bx0 - 1, by1 + 4), "text", 0.18)
    sh.text((bx0 - 14, by1 + 4.6), "สถานที่ก่อสร้าง", 2.2, "left", "text", True)
    north(sh, (x + w - 8, yb + 12), 4.0)
    loc = str(info.get("location") or "").strip()
    ll = str(info.get("map_latlon") or "").strip()
    fit(sh, (x + 2, yb + 3), (("ที่ตั้ง " + loc) if loc else "ที่ตั้ง (ระบุตำบล อำเภอ จังหวัด)")
        + (f" · พิกัด {ll}" if ll else ""), 2.0, 70)
    sh_ = map_sheet_label(ll)
    if sh_:                                               # the L7018 sheet of the site (owner 30 Dec)
        fit(sh, (x + 1, yb - 3.2), sh_, 2.0, 70)           # under the box, clear of its roads and marks
    return yb


def map_sheet_label(ll: str) -> str:
    """«ระวาง L7018 5137 III · ND47-08» from the info's «ละติจูด, ลองจิจูด», '' when it does not read as one."""
    import re
    m = re.findall(r"[-+]?\d+(?:\.\d+)?", str(ll or ""))
    if len(m) < 2:
        return ""
    lat, lon = float(m[0]), float(m[1])
    if not (5.0 <= lat <= 21.0 and 97.0 <= lon <= 106.0):     # inside the L7018 index (Thailand) only
        return ""
    from core import wanic_parcel as PA
    s = PA.map_sheet(lat, lon)
    return (f"ระวางแผนที่ L7018 {PA.sheet_title(s['name50'])} · ระวาง 1:250,000 {PA.sheet250_title(s['name250'])}"
            " (ดัชนีระวาง กรมแผนที่ทหาร)")


def a_site(sh, E, info):
    from core import wanic_site as SI
    if E.get("_data") is not None and SI.lot_of(E["_data"]):
        return a_site_lot(sh, E, info)
    x0, y0, x1, y1 = drawing_area()
    bx = bbox(E)
    set_back = float(info.get("setback") or 3.0)
    cb = _carport_box(E)
    ub = bx if cb is None else (min(bx[0], cb[0] - 0.3), min(bx[1], cb[1] - 0.3), max(bx[2], cb[2] + 0.3),
                                max(bx[3], cb[3] + 0.3))
    lot = (ub[0] - set_back, ub[1] - set_back - 2.0, ub[2] + set_back,
           ub[3] + set_back)
    sc = fit_scale((lot[2] - lot[0] + 4, lot[3] - lot[1] + 4),
                   (x1 - x0 - 100, y1 - y0 - 20), (100, 150, 200, 250, 300,
                                                   400, 500))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    w, h = (lot[2] - lot[0]) * k, (lot[3] - lot[1]) * k
    v = View(sh, sc, (lot[0], lot[1]), (x0 + 10 + (x1 - x0 - 110 - w) / 2,
                                        y0 + 20 + (y1 - y0 - 30 - h) / 2))
    sh.poly([v(lot[0], lot[1]), v(lot[2], lot[1]), v(lot[2], lot[3]),
             v(lot[0], lot[3])], "grid", 0.35, True, True)
    fc = info.get("fence")
    if fc:                                       # the fence on the lot line, its posts, the gate
        for a_, b_ in fc["runs"]:
            sh.line(v(*a_), v(*b_), "wall", 0.5)
        for px, py in fc["posts"]:
            q0, q1 = v(px - 0.10, py - 0.10), v(px + 0.10, py + 0.10)
            sh.fill([q0, (q1[0], q0[1]), q1, (q0[0], q1[1])], "hatch", 0.30)
        ga, gb, gy = fc["gate"]
        sh.line(v(ga, gy - 0.25), v(gb, gy - 0.25), "dim", 0.25)
        sh.text(v((ga + gb) / 2, gy - 0.9), f"ประตูรั้วบานเลื่อน {gb - ga:.2f} ม.", 2.2, "center")
        sh.text(v(lot[2] - 1.0, lot[3] - 0.8), "รั้วรอบที่ดิน สูง "
                f"{fc['h']:.2f} ม. (ดูแบบขยายรั้ว)", 2.0, "right")
    for rm in (r for f in E["floors"][:1] for r in f["rooms"]):
        pts = B.room_corners(rm)
        sh.fill([v(*p) for p in pts], "hatch", 0.85)
        sh.poly([v(*p) for p in pts], "wall", 0.5)
    rl = info.get("roof_rects") or []
    ov = float(E["settings"].get("overhang") or 0)
    # the roof's outline once (the union of the parts — no lines through
    # the building where two parts meet)
    from core import wanic_mep as M
    for a, b in M._outline([(r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov) for r in rl]) or ():
        sh.line(v(*a), v(*b), "roof", 0.18, True)
    _site_outfall(sh, v, E)
    _site_carport(sh, v, E)
    cx_ = [lot[0], cb[0] if cb and cb[0] < bx[0] else bx[0]]
    dim_chain(sh, v, cx_ + ([cb[2], bx[0]] if cb and cb[0] < bx[0] else []), bx[1] + (bx[3] - bx[1]) * 0.3, "x")
    # below the building: the overall depth dimension on the right is not crossed by it
    dim_chain(sh, v, [bx[2]] + ([cb[0], cb[2]] if cb and cb[0] > bx[2] else []) + [lot[2]],
              bx[1] - min(0.8, (bx[1] - lot[1]) / 2), "x")
    # the front and back setbacks just left of the building: the overall width chains over and under
    # it are not crossed by them (10 Dec: «3000» ran over «11500»)
    xs_ = bx[0] - min(0.8, (bx[0] - lot[0]) / 2)
    dim_chain(sh, v, [lot[1], bx[1]], xs_, "y")
    dim_chain(sh, v, [bx[3], lot[3]], xs_, "y")
    for pos_, txt_ in getattr(sh, "_late_notes", []):
        masked_text(sh, pos_, txt_, 1.9, "left")
    # the building's and the lot's overall sizes, the levels, the open space (10 Dec review: none shown)
    dim_chain(sh, v, [bx[0], bx[2]], bx[3] + min(1.2, set_back / 2), "x")
    dim_chain(sh, v, [bx[1], bx[3]], bx[2] + min(1.2, set_back / 2), "y")
    dim_chain(sh, v, [lot[0], lot[2]], lot[3] + 0.9, "x")
    dim_chain(sh, v, [lot[1], lot[3]], lot[0] - 0.9, "y")
    c = v((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)
    sh.text(c, "อาคาร", 3.0, "center", "text", True)
    gl_ = float(E.get("GL", 0.0) or 0.0)
    masked_text(sh, (c[0], c[1] - 4.5), "ระดับพื้นชั้น 1 ±0.00", 2.2)
    sh.text(v(lot[0], lot[1] - 1.8), f"ระดับดินเดิม {'+' if gl_ >= 0 else '−'}{abs(gl_):.2f} ม. "
            "(อ้างอิงระดับพื้นชั้น 1 ±0.00)", 2.0, "left")
    a_lot = (lot[2] - lot[0]) * (lot[3] - lot[1])
    a_bld = sum(float(r["w"]) * float(r["d"]) for f in E["floors"][:1] for r in f["rooms"])
    if cb is not None:
        a_bld += (cb[2] - cb[0]) * (cb[3] - cb[1])
    if a_lot > 0:
        sh.text(v(lot[0], lot[1] - 2.6), f"ที่ดิน (สมมติ) {a_lot:,.2f} ตร.ม. · อาคารคลุมดิน {a_bld:,.2f} ตร.ม. · "
                f"ที่ว่าง {(1 - a_bld / a_lot) * 100:.0f} % (ต้อง ≥ 30 %)", 2.0, "left")
    sh.text(v(lot[0] + (lot[2] - lot[0]) * 0.55, lot[1] + 0.6), "ทางเข้า / ถนนสาธารณะ", 2.6,
            "center")
    north(sh, (x1 - 110, y1 - 15))
    caption(sh, ((x0 + x1 - 100) / 2, y0 + 8), "ผังบริเวณ", f"1:{sc}")
    yb_ = notes_block(sh, x1 - 95, y1 - 6, "หลักเกณฑ์ผังบริเวณประกอบการขออนุญาต", [
        "1. แนวเขตที่ดินในแบบเป็นแนวสมมติ ให้ปรับตามโฉนด/หนังสือรับรองจริง",
        "2. ผนังที่มีช่องเปิด ประตู หน้าต่าง ช่องระบายอากาศ ระเบียง ต้องห่างแนวเขตที่ดิน"
        "ไม่น้อยกว่า 2.00 ม. (อาคารสูงไม่เกิน 9.00 ม.) และ 3.00 ม. (สูงเกิน 9.00 ม. "
        "แต่ไม่ถึง 23.00 ม.)",
        "3. ผนังทึบที่ห่างแนวเขตน้อยกว่าที่กำหนด ต้องได้รับความยินยอมเป็นหนังสือจากเจ้าของที่ดินข้างเคียง",
        "4. ต้องมีที่ว่างไม่น้อยกว่า 30% ของพื้นที่ดิน (อาคารอยู่อาศัย)",
        "5. ระยะร่นจากถนนสาธารณะ ระดับดิน และการระบายน้ำ ให้เป็นไปตามกฎหมายควบคุม"
        "อาคารและข้อบัญญัติท้องถิ่น",
        f"6. ระยะในแบบแสดงระยะร่นสมมติ {set_back:.2f} ม. รอบอาคาร วัดจากแนวผนัง — ชายคายื่น {ov:.2f} ม. "
        f"จึงห่างแนวเขต {max(set_back - ov, 0):.2f} ม. (ตรวจข้อบัญญัติท้องถิ่นเรื่องระยะชายคา)",
    ], 2.2, 50)
    hm = min(70.0, yb_ - 6 - (y0 + 16))
    if hm >= 45:
        location_map(sh, x1 - 95, yb_ - 6, 90.0, hm, info)


def peg_symbol(sh, c, r=1.1, layer="grid"):
    """หมุดหลักเขต as on the owner's site plans (23 Dec, «ตัวอย่างหมุด ให้เล็กกว่านี้ พอประมาณ»): a ringed
    circle in four quarters, the upper-right and lower-left filled black, the other two white; ``r`` in
    sheet mm (1.1 mm: a little smaller than the sample)."""
    n = 10
    for q0 in (0.0, 180.0):                                   # the two black quarters
        pts = [c] + [(c[0] + r * math.cos(math.radians(q0 + 90.0 * k / n)),
                      c[1] + r * math.sin(math.radians(q0 + 90.0 * k / n))) for k in range(n + 1)]
        sh.fill(pts, layer, 0.0)
    sh.circle(c, r, layer, 0.25)
    sh.line((c[0] - r, c[1]), (c[0] + r, c[1]), layer, 0.18)
    sh.line((c[0], c[1] - r), (c[0], c[1] + r), layer, 0.18)


def _rbox(p, w, h, ang):
    """The paper box (axis aligned) round a text of w × h centred on p, turned ang°."""
    c, s_ = abs(math.cos(math.radians(ang))), abs(math.sin(math.radians(ang)))
    W, H = w * c + h * s_, w * s_ + h * c
    return (p[0] - W / 2, p[1] - H / 2, p[0] + W / 2, p[1] + H / 2)


def _seg_hits_box(a, b, bx, pad=0.3):
    """Does segment ab pass through the box (sampled)?"""
    for i in range(21):
        t = i / 20
        x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if bx[0] - pad < x < bx[2] + pad and bx[1] - pad < y < bx[3] + pad:
            return True
    return False


class _Placer:
    """Labels on a crowded plan (owner 30 Dec, site plan: «ตัวอักษรไม่ซ้อนกับเส้น ให้เห็นได้ชัด»): each label
    tries steps away from its anchor along its own direction until its box is clear of the labels already placed
    and of the plan's lines; it is drawn on a white patch."""

    def __init__(self, sh, segs, soft=False):
        # soft (owner 31 Dec, on the real picture): smaller labels on a see-through patch hugging the text
        self.sh, self.segs, self.boxes, self.soft = sh, list(segs), [], soft

    def clear(self, bx):
        if any(bx[0] < q[2] and q[0] < bx[2] and bx[1] < q[3] and q[1] < bx[3] for q in self.boxes):
            return False
        return not any(_seg_hits_box(a, b, bx, 0.0) for a, b in self.segs)

    def put(self, p, d, text, h, ang=0.0, layer="dim", bold=False, steps=(0.0, 1.5, 3.0, 4.5, 6.0, 8.0, 10.0, 13.0,
                                                                            16.0, 20.0), leader=True):
        if self.soft:
            h *= 0.82
        w = 0.6 * h * len(str(text)) + 1.0
        dl = math.hypot(*d) or 1.0
        ux, uy = d[0] / dl, d[1] / dl
        best = None
        for st in steps:
            q = (p[0] + ux * st, p[1] + uy * st)
            bx = _rbox(q, w, h * 1.5, ang)
            if self.clear(bx):
                best = (q, bx, st)
                break
        if best is None:
            q = (p[0] + ux * steps[-1], p[1] + uy * steps[-1])
            best = (q, _rbox(q, w, h * 1.5, ang), steps[-1])
        q, bx, st = best
        self.boxes.append(bx)
        if leader and st > 4.0:                                   # under the patch: it ends at the label's edge
            self.sh.line(p, q, "dim", 0.1)
        if self.soft:                                             # a turned patch the text's own size
            c_, s_ = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            hw, hh = w * 0.47, h * 0.62
            self.sh.fill([(q[0] + c_ * a - s_ * b, q[1] + s_ * a + c_ * b)
                          for a, b in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))], "maskt", 0.0)
        else:
            self.sh.fill([(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])], "mask", 0.0)
        # the text's own baseline: its centre lowered by a third of the height, turned with it
        oy = -h * 0.35
        tq = (q[0] - math.sin(math.radians(ang)) * oy, q[1] + math.cos(math.radians(ang)) * oy)
        self.sh.text(tq, text, h, "center", layer, bold, angle=ang)
        return q


def a_site_lot(sh, E, info):
    """ผังบริเวณบนแปลงที่ดินจริง (owner, 1 Dec): the deed's pegs and edges (length, bearing), the road
    on its edge, the fence and its gate, the building and its roof, the setback from every lot edge
    (red «ไม่ผ่าน» under the rule), the north turned to the building, the peg and area tables."""
    from core import wanic_site as SI
    data = E["_data"]
    S = SI.site_of(data)
    lot = SI.lot_of(data)
    C = SI.checks(data, E)
    x0, y0, x1, y1 = drawing_area()
    side = 112                                                    # the tables' column on the right
    road = next(e for e in C["edges"] if e["road"])
    ra, rb = road["a"], road["b"]
    L_ = road["len"] or 1.0
    ux, uy = (rb[0] - ra[0]) / L_, (rb[1] - ra[1]) / L_
    nx, ny = road["out"]                                          # outward, into the road
    rw = S["road_w"]
    road_pts = [ra, rb, (rb[0] + nx * rw, rb[1] + ny * rw), (ra[0] + nx * rw, ra[1] + ny * rw)]
    # the roads drawn on the real picture (owner 31 Dec «สร้างถนนตามแนว … จากภาพที่นำเข้ามา»), in the building frame
    dinfo = data.get("drawing_info") or {}
    real_roads = []
    for rd in dinfo.get("site_roads") or []:
        try:
            cl = [SI.to_building(S, (float(q[0]), float(q[1]))) for q in rd["pts"]]
            real_roads.append((cl, float(rd.get("w") or 6.0), str(rd.get("name") or "ถนน")))
        except (KeyError, TypeError, ValueError):
            continue
    allp = lot + (road_pts if not real_roads else [])
    for cl, w_r, _n in real_roads:                       # the road near the lot, not all its length
        allp += [q for q in cl if min(math.dist(q, p_) for p_ in lot) < 40.0] or cl[:2]
    mx0, my0 = min(p[0] for p in allp) - 2, min(p[1] for p in allp) - 2
    mx1, my1 = max(p[0] for p in allp) + 2, max(p[1] for p in allp) + 2
    if (dinfo.get("site_imagery") or {}).get("png"):      # the ground round the lot shows: a margin of 15 m
        mx0, my0, mx1, my1 = mx0 - 13, my0 - 13, mx1 + 13, my1 + 13
    sc = fit_scale((mx1 - mx0, my1 - my0), (x1 - x0 - side - 16, y1 - y0 - 30),
                   (100, 150, 200, 250, 300, 400, 500, 750, 1000))
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    w, h = (mx1 - mx0) * k, (my1 - my0) * k
    v = View(sh, sc, (mx0, my0), (x0 + 8 + (x1 - x0 - side - 16 - w) / 2, y0 + 22 + (y1 - y0 - 30 - h) / 2))
    # the real picture under everything (owner 31 Dec «ภาพในผังบริเวณจะได้ตรงกับพื้นที่จริง»)
    img_ = dinfo.get("site_imagery") or {}
    if img_.get("png") and img_.get("corners"):
        try:
            import base64
            from core import wanic_site_imagery as SIM
            cs = [SI.to_building(S, (float(q[0]), float(q[1]))) for q in img_["corners"]]
            # cut to the plan's own part of the sheet (left of the tables), in metres of the building frame
            px0, py0 = x0 + 4, y0 + 14
            px1, py1 = x1 - side - 6, y1 - 4
            clip = (mx0 + (px0 - v.o[0]) / k, my0 + (py0 - v.o[1]) / k, mx0 + (px1 - v.o[0]) / k,
                    my0 + (py1 - v.o[1]) / k)
            got = SIM.warp(base64.b64decode(img_["png"]), cs, clip, 8.0)
            if got:
                data_, (bx0, by0, bx1, by1) = got
                p0, p1 = v(bx0, by0), v(bx1, by1)
                sh.items.insert(0, ("image", (p0[0], p0[1], p1[0], p1[1]), "image", data_))
                sh.text((x0 + 8, y0 + 18), "พื้นหลัง: ภาพถ่ายดาวเทียม (Esri World Imagery) วางตามพิกัดหมุด — ประกอบแบบ "
                        "ไม่ใช้วัดระยะ", 1.8, "left", "text")
        except Exception:                                 # noqa: BLE001 — a picture that will not draw
            pass
    # the road: its far edge, the centre line, the name
    ext = 3.0
    if not real_roads:
        for off, dash, wt in ((0.0, False, 0.35), (rw, False, 0.35), (rw / 2, True, 0.18)):
            sh.line(v(ra[0] - ux * ext + nx * off, ra[1] - uy * ext + ny * off),
                    v(rb[0] + ux * ext + nx * off, rb[1] + uy * ext + ny * off), "dim" if dash else "wall", wt, dash)
    for cl, w_r, _n in real_roads:                         # each real road: its two sides and the centre line
        from core import wanic_site_imagery as SIM
        ring_ = SIM.road_strip(cl, w_r)
        half = len(ring_) // 2
        sh.poly([v(*q) for q in ring_[:half]], "wall", 0.35, False)
        sh.poly([v(*q) for q in ring_[half:]], "wall", 0.35, False)
        for a_, b_ in zip(cl, cl[1:]):
            sh.line(v(*a_), v(*b_), "dim", 0.18, True)
    ang = math.degrees(math.atan2(uy, ux))
    if ang > 90 or ang < -90:
        ang += 180
    mid = ((ra[0] + rb[0]) / 2 + nx * rw * 0.78, (ra[1] + rb[1]) / 2 + ny * rw * 0.78)
    mid = ((ra[0] + rb[0]) / 2 + nx * rw * 0.5, (ra[1] + rb[1]) / 2 + ny * rw * 0.5)   # between its lines
    # the lot and its pegs
    if (dinfo.get("site_imagery") or {}).get("png"):      # yellow on the real picture (owner 31 Dec)
        sh.colors["sat"] = (255, 210, 40)
        sh.poly([v(*p) for p in lot], "sat", 0.6, True)
    else:
        sh.poly([v(*p) for p in lot], "grid", 0.5, True)
    n = len(lot)
    names = S["names"]
    cx_, cy_ = sum(p[0] for p in lot) / n, sum(p[1] for p in lot) / n
    # the plan's lines on paper — the lot, the setbacks, the road — that no label may cross
    segs = [(v(*lot[i]), v(*lot[(i + 1) % n])) for i in range(n)]
    segs += [(v(*e["from"]), v(*e["foot"])) for e in C["edges"] if e["dist"] >= 0.05]
    bxb = bbox(E)
    segs += [(v(bxb[0], bxb[1]), v(bxb[2], bxb[1])), (v(bxb[2], bxb[1]), v(bxb[2], bxb[3])),
             (v(bxb[2], bxb[3]), v(bxb[0], bxb[3])), (v(bxb[0], bxb[3]), v(bxb[0], bxb[1]))]
    on_pic = bool((dinfo.get("site_imagery") or {}).get("png"))
    PL = _Placer(sh, segs, soft=on_pic)
    # the way each side faces (owner 30 Dec «ให้มีทิศกำกับ»): its outward normal turned into the survey frame
    from core import wanic_land_report as LR
    # from the winding of the deed's pegs (survey frame), not a test point — at a sharp corner that flips
    sp_ = S["pts"]
    ccw_ = SI.area(sp_) > 0
    side_dir = {}
    for e in C["edges"]:
        a_s, b_s = sp_[e["i"]], sp_[(e["i"] + 1) % len(sp_)]
        dx_, dy_ = b_s[0] - a_s[0], b_s[1] - a_s[1]
        ox_, oy_ = (dy_, -dx_) if ccw_ else (-dy_, dx_)
        side_dir[e["i"]] = LR.compass(math.degrees(math.atan2(ox_, oy_)))
    rt_ = f"{S['road_name']} กว้าง {rw:.2f} ม."
    if not real_roads:
        PL.put(v(*mid), (0.0, 1.0), rt_, 2.4, ang, "text", True, steps=(0.0,), leader=False)   # on a white patch
    for cl, w_r, n_r in real_roads:                        # the name on the road's longest piece near the lot
        k_ = max(range(len(cl) - 1), key=lambda i: math.dist(cl[i], cl[i + 1]))
        a_, b_ = cl[k_], cl[k_ + 1]
        an_ = math.degrees(math.atan2(b_[1] - a_[1], b_[0] - a_[0]))
        if an_ > 90 or an_ < -90:
            an_ += 180
        PL.put(v((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2), (0.0, 1.0), f"{n_r} กว้าง {w_r:.2f} ม.", 2.4, an_, "text",
               True, steps=(0.0,), leader=False)
    PL.boxes.append(_rbox(v((bxb[0] + bxb[2]) / 2, (bxb[1] + bxb[3]) / 2), (bxb[2] - bxb[0]) * k,
                          (bxb[3] - bxb[1]) * k, 0.0))                       # the building itself
    for i, p in enumerate(lot):
        peg_symbol(sh, v(*p))
        PL.boxes.append(_rbox(v(*p), 2.2, 2.2, 0.0))
    for i, p in enumerate(lot):                                   # the pegs' names, outward of the lot
        dx, dy = p[0] - cx_, p[1] - cy_
        a_ = lot[i - 1]
        b_ = lot[(i + 1) % n]
        bis = ((p[0] - a_[0]) / (math.dist(p, a_) or 1) + (p[0] - b_[0]) / (math.dist(p, b_) or 1),
               (p[1] - a_[1]) / (math.dist(p, a_) or 1) + (p[1] - b_[1]) / (math.dist(p, b_) or 1))
        if math.hypot(*bis) < 1e-6:
            bis = (dx, dy)
        if bis[0] * dx + bis[1] * dy < 0:                         # outward
            bis = (-bis[0], -bis[1])
        nm = names[i] if i < len(names) else f"หมุด {i + 1}"
        PL.put(v(*p), bis, nm, 2.2, 0.0, "text", False, steps=(3.5, 5.0, 6.5, 8.0, 10.0, 12.0, 15.0))
    for e in C["edges"]:                                          # length and bearing on every edge, outside
        a, b = e["a"], e["b"]
        pa_, pb_ = v(*a), v(*b)
        an = math.degrees(math.atan2(pb_[1] - pa_[1], pb_[0] - pa_[0]))
        if an > 90 or an < -90:
            an += 180
        mid_ = ((pa_[0] + pb_[0]) / 2, (pa_[1] + pb_[1]) / 2)
        out_ = e["out"]
        if e["road"]:
            mid_ = v((a[0] + b[0]) / 2 + out_[0] * rw, (a[1] + b[1]) / 2 + out_[1] * rw)
        full = f"ทิศ{side_dir[e['i']]}  {e['len']:.2f} ม.  {SI.dms(e['bearing'])}"
        mid2 = f"{e['len']:.2f} ม.  {SI.dms(e['bearing'])}"
        Lp_ = math.dist(pa_, pb_)
        txt_ = (full if 0.6 * 2.0 * len(full) + 2 < Lp_ else mid2 if 0.6 * 2.0 * len(mid2) + 2 < Lp_
                else f"ด.{e['i'] + 1}")
        PL.put(mid_, out_, txt_, 2.0, an, "dim", False, steps=(2.4, 3.6, 5.0, 6.5, 8.0, 10.0, 13.0))
    fc = info.get("fence")
    if fc:
        for a_, b_ in fc["runs"]:
            sh.line(v(*a_), v(*b_), "wall", 0.5)
        if fc.get("gate_seg"):
            ga_, gb_ = fc["gate_seg"]
            sh.line(v(*ga_), v(*gb_), "dim", 0.25, True)
            for t_ in (ga_, gb_):                                 # the gate's ends, its width in the notes
                sh.circle(v(*t_), 0.6, "wall", 0.3)
    for rm in (r for f in E["floors"][:1] for r in f["rooms"]):
        pts = B.room_corners(rm)
        sh.fill([v(*p) for p in pts], "hatch", 0.85)
        sh.poly([v(*p) for p in pts], "wall", 0.5)
    rl = info.get("roof_rects") or []
    ov = float(E["settings"].get("overhang") or 0)
    from core import wanic_mep as M
    for a, b in M._outline([(r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov) for r in rl]) or ():
        sh.line(v(*a), v(*b), "roof", 0.18, True)
    bx = bbox(E)
    _site_outfall(sh, v, E)
    _site_carport(sh, v, E)
    bw_mm = (bx[2] - bx[0]) * k
    masked_text(sh, v((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2), f"อาคาร {E['n']} ชั้น", 2.8 if bw_mm > 30 else 1.8,
                "center", True)
    for e in C["edges"]:                                          # the setbacks
        if e["dist"] < 0.05:
            continue
        pa, pb = v(*e["from"]), v(*e["foot"])
        sh.line(pa, pb, "dim", 0.18)
        for t_ in (pa, pb):
            sh.circle(t_, 0.35, "dim", 0.18)
        lab = f"ร่น {e['dist']:.2f}" + ("" if e["ok"] or e["road"] else " (น้อยกว่า " + f"{e['need']:.2f})")
        # on its own line, along it, off the other lines and labels (the line itself is skipped in the check)
        a_ = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0]))
        if a_ > 90 or a_ < -90:
            a_ += 180
        own = (pa, pb)
        PL.segs = [s_ for s_ in PL.segs if s_ != own]
        L_p = math.dist(pa, pb) or 1.0
        ux_, uy_ = (pb[0] - pa[0]) / L_p, (pb[1] - pa[1]) / L_p
        spot = None
        for fr in (0.5, 0.35, 0.65, 0.2, 0.8):
            q = (pa[0] + (pb[0] - pa[0]) * fr, pa[1] + (pb[1] - pa[1]) * fr)
            for side_ in (1.6, -1.6):
                qq = (q[0] - uy_ * side_, q[1] + ux_ * side_)
                if PL.clear(_rbox(qq, 0.6 * 2.0 * len(lab) + 1.0, 3.0, a_)):
                    spot = qq
                    break
            if spot:
                break
        if spot is None:                                          # crowded: a tag beyond the foot, outside
            PL.put(pb, e["out"], lab, 2.0, 0.0, "dim", False, steps=(3.0, 5.0, 7.0, 9.0, 12.0))
        else:
            PL.put(spot, (-uy_, ux_), lab, 2.0, a_, "dim", False, steps=(0.0,), leader=False)
        PL.segs.append(own)
    # north, turned into the building's frame
    nb = SI.to_building(S, (S["origin"][0], S["origin"][1] + 1.0))
    o_ = SI.to_building(S, S["origin"])
    na = math.atan2(nb[1] - o_[1], nb[0] - o_[0]) - math.pi / 2
    pn = (x1 - side - 10, y1 - 16)
    r_ = 6.0

    def rot(dx, dy):
        return (pn[0] + dx * math.cos(na) - dy * math.sin(na), pn[1] + dx * math.sin(na) + dy * math.cos(na))
    sh.circle(pn, r_, "text", 0.25)
    sh.fill([rot(0, r_), rot(-r_ * 0.45, -r_ * 0.6), rot(0, -r_ * 0.25)], "text", 0.0)
    sh.poly([rot(0, r_), rot(r_ * 0.45, -r_ * 0.6), rot(0, -r_ * 0.25)], "text", 0.25)
    tn = rot(0, r_ + 3.0)
    sh.text((tn[0], tn[1] - 1.2), "N", 3.0, "center", "text", True)
    for pos_, txt_ in getattr(sh, "_late_notes", []):
        masked_text(sh, pos_, txt_, 1.9, "left")
    caption(sh, ((x0 + x1 - side) / 2, y0 + 8), "ผังบริเวณ (SITE PLAN)", f"1:{sc}")
    # the tables: pegs, edges, the area and the checks
    tx = x1 - side + 4
    raw = S["pts"]
    yy = table(sh, tx, y1 - 6, [("หมุด", 26, "left"), ("E (ม.)", 38, "right"), ("N (ม.)", 38, "right")],
               [(names[i] if i < len(names) else f"หมุด {i + 1}", f"{p[0]:,.3f}", f"{p[1]:,.3f}")
                for i, p in enumerate(raw)], 2.0, 4.6, 5.6)
    yy = table(sh, tx, yy - 3, [("ด้าน", 25, "left"), ("ยาว (ม.)", 15, "right"), ("ภาคทิศ", 22, "right"),
                                ("ทิศ", 28, "left"), ("ร่น (ม.)", 14, "right")],
               [(f"{names[e['i']] if e['i'] < len(names) else e['i'] + 1}-"
                 f"{names[(e['i'] + 1) % n] if (e['i'] + 1) % n < len(names) else (e['i'] + 1) % n + 1}"
                 + (" ถนน" if e["road"] else ""),
                 f"{e['len']:.2f}", SI.dms(e["bearing"]), "ทิศ" + side_dir[e["i"]], f"{e['dist']:.2f}")
                for e in C["edges"]], 1.9, 4.6, 5.6)
    r_, g_, w_ = C["rng"]
    built = C["built"]
    lines = [f"เนื้อที่ดิน {r_} ไร่ {g_} งาน {w_:.1f} ตารางวา ({C['lot_area']:,.2f} ตร.ม.)",
             f"พื้นที่อาคาร (คลุมดิน) {built:,.2f} ตร.ม. · ที่ว่าง {C['open']:,.2f} ตร.ม. ({C['open_pct']:.1f} % ของที่ดิน) "
             + ("ผ่าน" if C["open_ok"] else "ไม่ผ่าน") + f" (ข้อ 33: ≥ 30 % ของพื้นที่ชั้นที่มากที่สุด "
             f"{C['open_need']:,.2f} ตร.ม.)",
             ("อาคารอยู่ในแนวเขตที่ดิน" if C["inside"] else "อาคารล้ำแนวเขตที่ดิน — ย้ายอาคาร"),
             f"ผนังที่มีช่องเปิดห่างแนวเขต ≥ {(3.0 if C['tall'] else 2.0):.2f} ม. (ข้อ 50) "
             + ("ผ่านทุกด้าน" if all(e["ok"] or e["road"] for e in C["edges"])
                else "— ด้านที่น้อยกว่าต้องเป็นผนังทึบและได้รับความยินยอมจากเจ้าของที่ดินข้างเคียง"),
             f"ระยะร่นจากเขตทาง {road['dist']:.2f} ม. ต้อง ≥ {C['road_need']:.2f} ม. "
             + ("ผ่าน" if road["dist"] >= C["road_need"] - 1e-6 else "ไม่ผ่าน") + " (ข้อ 41, 50"
             + (", 36 บ้านแถว" if C.get("row") else "") + ") — ตรวจข้อบัญญัติท้องถิ่น/ผังเมืองรวมด้วย",
             f"ความสูงอาคาร {C['height']:.2f} ม. ≤ 2 เท่าของระยะถึงเขตถนนฝั่งตรงข้าม {C['height_max']:.2f} ม. "
             + ("ผ่าน" if C["height_ok"] else "ไม่ผ่าน") + " (ข้อ 44)",
             "พิกัดหมุดตามโฉนด/รังวัด ระบบพิกัดตามที่กรอก"]
    if fc and fc.get("gate_seg"):
        lines.insert(5, f"รั้วตามแนวเขตที่ดิน สูง {fc['h']:.2f} ม. · ประตูรั้วบานเลื่อน "
                        f"{math.dist(*fc['gate_seg']):.2f} ม. ด้านถนน (ดูแบบขยายรั้ว)")
    raw_s = ((data.get("drawing_info") or {}).get("site_lot") or {})
    lm_ = raw_s.get("landsmaps") or {}
    where_ = " ".join(f"{th}{v}" for th, v in (("ต.", lm_.get("tambon")),
                                                ("อ.", lm_.get("amphoe") or raw_s.get("amphoe")),
                                                ("จ.", lm_.get("province") or raw_s.get("province"))) if v)
    if lm_.get("latlon"):
        lines.insert(0, "พิกัดแปลง (LandsMaps) {:.6f}, {:.6f}".format(*lm_["latlon"])
                     + (f" · ระวาง {lm_['rawang']}" if lm_.get("rawang") else ""))
        sl_ = map_sheet_label("{:.6f}, {:.6f}".format(*lm_["latlon"]))
        if sl_:
            lines.insert(1, sl_)
    if raw_s.get("deed_no") or where_:
        lines.insert(0, (f"โฉนดที่ดินเลขที่ {raw_s['deed_no']} " if raw_s.get("deed_no") else "") + where_)
    yb = notes_block(sh, tx, yy - 4, "ข้อมูลที่ดินและการตรวจสอบ", lines, 2.1, 52)
    img = str(raw_s.get("deed_img") or "")
    hm = min(70.0, yb - 6 - (y0 + 8))
    if not (img and os.path.isfile(img)) and hm >= 45:
        location_map(sh, tx, yb - 6, side - 8, hm, {**dinfo, **(info or {})}, str(S.get("road_name") or ""))
    if img and os.path.isfile(img) and yb - (y0 + 8) > 30:
        # the deed's photo / scan beside the plan (owner, 2 Dec — as the site plan of his video)
        try:
            from PySide6.QtGui import QImage
            qi = QImage(img)
            if not qi.isNull():
                bw, bh = side - 8, yb - (y0 + 14)
                k = min(bw / qi.width(), bh / qi.height())
                w_, h_ = qi.width() * k, qi.height() * k
                with open(img, "rb") as fh:
                    sh.image((tx, yb - 4 - h_, tx + w_, yb - 4), fh.read())
                sh.rect(tx, yb - 4 - h_, tx + w_, yb - 4, "frame", 0.25)
                sh.text((tx, yb - 4 - h_ - 3.5), "สำเนาโฉนดที่ดิน (ประกอบผังบริเวณ)", 2.0)
        except Exception:                                  # noqa: BLE001 - a picture that will not load
            pass


def a_floor(sh, E, k, codes, fcodes, sheets=None):
    """แปลนพื้น as the standard plans: three dimension chains (openings,
    axes, overall), room tags □ floor · level · ○ ceiling, section marks
    with their sheets, the stair and bathroom detail tags, the
    elevation key and the north arrow."""
    from core import wanic_std_sheets as STD
    v, sc = plan_view(sh, E, pad=4.2)
    t = float(E["settings"].get("wall_t") or 0.1)
    ext = 3.2
    draw_grid(sh, v, E, ext=ext, at=(1.8, 2.45), both=True)
    STD.opening_dims(sh, v, E, k, off=1.15)
    draw_walls(sh, v, E, k, t, codes)
    wet = [id(rm_) for kk_, rm_ in bathrooms(E) if kk_ == k]
    for sl in (s_ for s_ in E["slabs"] if s_["floor"] == k):
        rm = sl["room"]
        tx_, ty_ = STD.tag_spot(E, k, rm)
        if id(rm) in wet:                    # the interior-elevation marker sits by the right wall (review 27 Dec:
            tx_ = max(float(rm["x"]) + min(0.8, float(rm["w"]) * 0.3),        # «ห้องน้ำ» under its «D»)
                      tx_ - min(0.45, float(rm["w"]) * 0.15))
            if _small_wet(rm):               # a 1.5 × 2 m bathroom (owner's set 30 Dec, A-04): the name in the low
                tx_, ty_ = float(rm["x"]) + float(rm["w"]) / 2, float(rm["y"]) + float(rm["d"]) * 0.17  # part,
                #                              the marker above it, the WC tag's leader over both
        STD.room_tag(sh, v(tx_, ty_), E, rm, sl, fcodes, v=v)
    draw_free(sh, v, E, k * E["H"], (k + 1) * E["H"], ("walls", "columns"))
    draw_stairs(sh, v, E, k)
    draw_fixtures(sh, v, E, k, labels=False)          # their codes are on the bathroom sheets
    section_marks(sh, v, E, k, sheets or [], ext=ext)
    draw_wall_tags(sh, v, E, k, t)
    # the interior elevations of the bathrooms: A B C D, the sheet they are on
    refs = [s_.code for s_ in (sheets or []) if s_.title.startswith("รูปด้านภายใน")]
    wc_ref = STD.sheet_ref(sheets, "แบบขยายห้องน้ำ")
    wc_ys = []
    for i, (kk, rm) in enumerate(bathrooms(E)):
        if kk != k:
            continue
        ref = refs[min(i // 2, len(refs) - 1)] if refs else ""
        # closer to the wall and a little smaller, off the room's name at its centre (review 27 Dec: «ห้องน้ำ»
        # under the A B C D marker)
        off = min(0.60, rm["w"] * 0.2)
        small = _small_wet(rm)
        elev_marker(sh, v(rm["x"] + rm["w"] / 2 if small else rm["x"] + rm["w"] - off,
                          rm["y"] + rm["d"] * (0.72 if small else 0.5)), ref, 2.6)
        gx_ = grids(E)[0]                                  # the tag outside, on a leader (as the stair's)
        cy_ = rm["y"] + rm["d"] * (0.9 if small else 0.8)
        # two bathrooms side by side: their tags one under the other (owner's set 30 Dec, A-04: WC.1 on WC.2)
        while any(abs(cy_ - y_) < 0.9 for y_ in wc_ys):
            cy_ -= 0.9
        wc_ys.append(cy_)
        a_ = v(rm["x"] + rm["w"] * 0.6, max(cy_, rm["y"] + rm["d"] * 0.75))
        b_ = v((gx_[-1] if gx_ else rm["x"] + rm["w"]) + ext + 0.9, cy_)
        sh.line(a_, (b_[0] - 7.0, b_[1]), "dim", 0.13)
        sh.circle(a_, 0.5, "dim", 0.25)
        STD.detail_ref(sh, b_, f"WC.{i + 1}", wc_ref, "ห้องน้ำ")
    # the stairs: ST.n — see the stair detail
    from core import wanic_stair_sheets as STS
    st_refs = [s_.code for s_ in (sheets or []) if s_.title.startswith("แบบขยายบันได")]
    for i, e in enumerate(STS.stairs_to_detail(E)):
        if e["floor"] != k:
            continue
        pl = B.stair_plan(e["st"], E["settings"])
        pts = [q for poly in pl["polys"] for q in poly]
        bx1 = max(q[0] for q in pts)
        cy = (min(q[1] for q in pts) + max(q[1] for q in pts)) / 2 - 0.4 * i
        gx = grids(E)[0]
        a, b = v(bx1, cy), v((gx[-1] if gx else bx1) + ext + 0.9, cy)
        sh.line(a, (b[0] - 7.0, b[1]), "dim", 0.13)
        sh.circle(a, 0.5, "dim", 0.25)
        STD.detail_ref(sh, b, f"ST.{i + 1}",
                       st_refs[min(i, len(st_refs) - 1)] if st_refs else "", "บันได")
    x0, y0, x1, y1 = drawing_area()
    north(sh, (x1 - 10, y1 - 12))
    wall_legend(sh, x0 + 4, y0 + 30, E)
    name = "แปลนพื้นชั้น 1" if k == 0 else f"แปลนพื้นชั้น {k + 1}"
    caption(sh, ((x0 + x1) / 2, y0 + 6), name, f"1:{sc}")
    STD.elev_key(sh, ((x0 + x1) / 2 + 52, y0 + 14), STD.elev_refs(sheets))
    return sc


def _skin_planes(skin):
    """(polygon xy, z(x, y)) of every roof face, for the hidden lines of the roof plan."""
    out = []
    for poly in skin:
        if len(poly) < 3 or any(len(p) < 3 for p in poly):
            continue
        p0 = poly[0]
        n = None
        for i in range(1, len(poly) - 1):
            ux, uy, uz = (poly[i][k] - p0[k] for k in range(3))
            vx, vy, vz = (poly[i + 1][k] - p0[k] for k in range(3))
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            if abs(nz) > 1e-9:
                n = (nx, ny, nz)
                break
        if n is None:                                  # a vertical face (a gable): hides nothing from above
            continue
        out.append(([(p[0], p[1]) for p in poly], n, p0))
    return out


def _in_poly(x, y, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        (xi, yi), (xj, yj) = pts[i], pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _top(planes, x, y):
    """(a, b, c) of the roof face on top at (x, y) — z = a·x + b·y + c — or None off the roof."""
    best, bz = None, -1e9
    for pts, (nx, ny, nz), p0 in planes:
        if _in_poly(x, y, pts):
            a_, b_ = -nx / nz, -ny / nz
            c_ = p0[2] - a_ * p0[0] - b_ * p0[1]
            z = a_ * x + b_ * y + c_
            if z > bz:
                best, bz = (a_, b_, c_), z
    return best


def visible_runs(planes, a, b, steps=None, crease=False):
    """The parts of the 3-D segment a→b not under another roof face, seen from above (10 Dec review: the
    roof plan of an L house drew each hip roof whole, one roof's eave running across the other)."""
    if len(a) < 3 or len(b) < 3:
        return [(a, b)]
    L_ = math.hypot(b[0] - a[0], b[1] - a[1])
    n = steps or max(int(L_ / 0.05), 2)

    ux, uy = (b[0] - a[0]) / (L_ or 1.0), (b[1] - a[1]) / (L_ or 1.0)

    def seen(t):
        x, y, z = (a[k] + (b[k] - a[k]) * t for k in range(3))
        for pts, (nx, ny, nz), p0 in planes:
            zf = p0[2] - (nx * (x - p0[0]) + ny * (y - p0[1])) / nz
            if zf > z + 0.02 and _in_poly(x, y, pts):
                return False
        if crease:                 # a seam between two pieces of one roof plane is no line on the plan
            f1, f2 = _top(planes, x - uy * 0.03, y + ux * 0.03), _top(planes, x + uy * 0.03, y - ux * 0.03)
            if f1 and f2 and all(abs(p_ - q_) < 1e-3 for p_, q_ in zip(f1[:2], f2[:2])) and \
                    abs(f1[2] - f2[2]) < 0.01:
                return False
        return True
    out, t0 = [], None
    for i in range(n + 1):
        t = i / n
        if seen(t):
            t0 = t if t0 is None else t0
        elif t0 is not None:
            out.append((t0, (i - 1) / n))
            t0 = None
    if t0 is not None:
        out.append((t0, 1.0))

    def at(t):
        return tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
    return [(at(t0), at(t1)) for t0, t1 in out if t1 - t0 > 1e-9]


def a_roof(sh, E, L):
    v, sc = plan_view(sh, E, pad=3.2)
    draw_grid(sh, v, E, dims=True)
    s = E["settings"]
    if L:
        planes = _skin_planes(L["skin"])

        def seg(a, b, w, dash=False, crease=False):
            for p, q in visible_runs(planes, a, b, crease=crease):
                sh.line(v(p[0], p[1]), v(q[0], q[1]), "roof", w, dash)
        for poly in L["skin"]:
            for i in range(len(poly)):
                seg(poly[i], poly[(i + 1) % len(poly)], 0.25, crease=True)
        for k in ("ridge", "hip"):
            for a, b in L[k]:
                seg(a, b, 0.5, crease=True)
        for a, b in L.get("valleys") or []:           # ตะเข้ราง
            sh.line(v(a[0], a[1]), v(b[0], b[1]), "roof", 0.5, True)
        for a, b in L.get("eave") or []:
            seg(a, b, 0.5)
        # the ridge level on each ridge and the eaves' overhang from the grid (10 Dec review: neither shown)
        done_z = set()
        for a, b in L["ridge"]:
            if len(a) < 3 or math.hypot(b[0] - a[0], b[1] - a[1]) < 0.3:
                continue
            zr = round(float(a[2]), 2)
            if zr in done_z:
                continue
            done_z.add(zr)
            m_ = v((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if abs(b[0] - a[0]) >= abs(b[1] - a[1]) and abs(b[0] - a[0]) > 2.0:   # a long ridge along x: above it
                sh.text((m_[0], m_[1] + 1.2), f"สันหลังคา +{zr:.2f}", 2.0, "center", "dim")
            else:                                      # short or along y: a leader off it, clear of the hips
                q_ = (m_[0] - 7.0, m_[1] + 7.0)
                sh.line(m_, q_, "dim", 0.13)
                masked_text(sh, (q_[0] - 0.5, q_[1] + 0.3), f"สันหลังคา +{zr:.2f}", 2.0, "right")
        xs_g, ys_g = grids(E)
        pts_e = [p_ for e_ in (L.get("eave") or []) for p_ in e_]
        if xs_g and ys_g and pts_e:
            ex0, ex1 = min(p_[0] for p_ in pts_e), max(p_[0] for p_ in pts_e)
            ey0 = min(p_[1] for p_ in pts_e)
            for xa, xb in ((ex0, xs_g[0]), (xs_g[-1], ex1)):       # under the roof, left and right
                if xb - xa < 0.05:
                    continue
                pa, pb = v(xa, ey0), v(xb, ey0)
                y_ = pa[1] - 6.0
                sh.line((pa[0], y_), (pb[0], y_), "dim", 0.13)
                for q_ in (pa, pb):
                    sh.line((q_[0], y_ - 1.2), (q_[0], y_ + 1.2), "dim", 0.13)
                    sh.line((q_[0] - 0.7, y_ - 0.7), (q_[0] + 0.7, y_ + 0.7), "dim", 0.25)
                sh.text(((pa[0] + pb[0]) / 2, y_ - 3.0), mm(xb - xa), 1.9, "center", "dim")
        # the fall of every roof plane (owner 20 Dec «หลังคาเพิงแหงน น้ำไหลทางเดียว — ลูกศรชี้ 2 ทาง»): one arrow a
        # plane, downhill, at its middle — a shed roof one, a gable two, a hip four
        for dxy, cen, ang in roof_falls(L):
            p = v(*cen)
            q = (p[0] + dxy[0] * 8, p[1] + dxy[1] * 8)
            nx_, ny_ = -dxy[1], dxy[0]
            sh.line(p, q, "dim", 0.25)
            for sg in (-1, 1):
                sh.line(q, (q[0] - dxy[0] * 2 + sg * nx_ * 1, q[1] - dxy[1] * 2 + sg * ny_ * 1), "dim", 0.25)
            sh.text((p[0] + 2, p[1] + 2), f"ลาด {ang:.0f}°", 2.0, "left", "dim")
    _code, tile = CAT.roof_tile(s)
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0, y0 + 20), f"วัสดุมุง: {tile.get('name', '')}", 2.4)
    sh.text((x0, y0 + 15), f"ชายคายื่น {float(s['overhang']):.2f} ม. · "
            f"เชิงชาย/ปั้นลม · ครอบสัน ครอบตะเข้", 2.4)
    north(sh, (x1 - 10, y1 - 12))
    caption(sh, ((x0 + x1) / 2, y0 + 6), "แปลนหลังคา", f"1:{sc}")


def roof_falls(L, least_area: float = 1.0) -> list:
    """[((dx, dy) downhill unit in plan, (cx, cy) the plane's middle, pitch °)] — one a sloped roof plane of
    ``L["skin"]`` (the pieces of one plane put together first)."""
    planes = {}
    for poly in L.get("skin") or []:
        pts = [p_ for p_ in poly if len(p_) >= 3]
        if len(pts) < 3:
            continue
        nx = ny = nz = 0.0
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        if nz < 0:
            nx, ny, nz = -nx, -ny, -nz
        area = abs(nz) / 2.0                           # its area in plan
        n3 = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        un = (nx / n3, ny / n3, nz / n3)
        h = math.hypot(un[0], un[1])
        ang = math.degrees(math.atan2(h, un[2]))
        if ang < 1.0 or area < 1e-6:
            continue
        cen = (sum(p_[0] for p_ in pts) / len(pts), sum(p_[1] for p_ in pts) / len(pts))
        k_ = (round(un[0], 2), round(un[1], 2), round(un[2], 2),
              round(sum(un[i] * pts[0][i] for i in range(3)), 1))
        pl = planes.setdefault(k_, {"area": 0.0, "cx": 0.0, "cy": 0.0, "d": (un[0] / h, un[1] / h), "ang": ang})
        pl["area"] += area
        pl["cx"] += cen[0] * area
        pl["cy"] += cen[1] * area
    return [(pl["d"], (pl["cx"] / pl["area"], pl["cy"] / pl["area"]), pl["ang"])
            for pl in planes.values() if pl["area"] >= least_area]


def _ext_walls(E, k, n):
    rooms = E["floors"][k]["rooms"]
    return [w for w in E["walls"] if w["floor"] == k and w["exterior"] and
            abs(outward(w, rooms)[0] - n[0]) < 1e-6 and
            abs(outward(w, rooms)[1] - n[1]) < 1e-6]


def _room_at(rooms, x, y):
    return next((r for r in rooms if r["x"] < x < r["x"] + r["w"] and r["y"] < y < r["y"] + r["d"]), None)


def _seen(rooms, x, y, n) -> bool:
    """Nothing but open rooms (porch, car port …) between the point and the viewer outside on the side ``n``."""
    far = max([abs(v) for r in rooms for v in (r["x"], r["y"], r["x"] + r["w"], r["y"] + r["d"])] or [0.0]) * 2 + 1
    t = 0.1
    while t < far:
        r = _room_at(rooms, x + n[0] * t, y + n[1] * t)
        if r is not None and not B._open_out(r):
            return False
        t += 0.25
    return True


def _face_walls(E, k, n):
    """The walls an elevation shows: the outside walls facing ``n`` and those behind a porch or a car port (their
    outer edges have no wall: the front of a house with a porch lost its living room and door, the side with the
    car port was empty — review 29 Dec)."""
    rooms = E["floors"][k]["rooms"]
    out = _ext_walls(E, k, n)
    for w in E["walls"]:
        if w["floor"] != k or w["exterior"]:
            continue
        (x0, y0), (x1, y1) = w["p0"], w["p1"]
        if abs((x1 - x0) * n[0] + (y1 - y0) * n[1]) > 1e-6:
            continue                                 # not parallel to the face
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        near, back = (_room_at(rooms, mx + s_ * n[0] * 0.1, my + s_ * n[1] * 0.1) for s_ in (1, -1))
        if back is None or B._open_out(back) or near is None or not B._open_out(near):
            continue
        if _seen(rooms, mx, my, n):
            out.append(w)
    return out


def _open_frame(E, side, u_of) -> list:
    """(u0, u1, z0, z1) of the columns and ring beams on the edges of the open rooms, as seen from ``side``."""
    H, lib, out = E["H"], E["lib"], []
    nx, ny = side
    for k in range(E["n"]):
        rooms = E["floors"][k]["rooms"]
        opens = [r for r in rooms if B._open_out(r)]
        if not opens:
            continue
        zs = {(sl["room"]["x"], sl["room"]["y"]): sl["z"] - float(sl.get("drop") or 0) for sl in E["slabs"] if sl.get("floor") == k}

        def on(x, y):
            return [r for r in opens if B._on_edge(r, x, y)]
        for c in E["columns"]:
            if c.get("floor") != k or not on(c["x"], c["y"]):
                continue
            half = float((lib.get(c["mark"]) or {}).get("b", 0.2) or 0.2) / 2
            if not any(_seen(rooms, c["x"] + t * -ny, c["y"] + t * nx, side) for t in (-half, half)):
                continue
            u = u_of(c["x"], c["y"])
            all_on = [r for r in rooms if B._on_edge(r, c["x"], c["y"])]
            out.append((u - half, u + half, max([zs.get((r["x"], r["y"]), k * H) for r in all_on] or [k * H]), (k + 1) * H))
        for b in E["beams"]:
            (x0, y0), (x1, y1) = b["p0"], b["p1"]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if b.get("level") != k + 1 or abs((x1 - x0) * nx + (y1 - y0) * ny) > 1e-6 or not on(mx, my):
                continue
            if _seen(rooms, mx, my, side):
                h = float((lib.get(b.get("mark")) or {}).get("h", 0.4) or 0.4)
                ua, ub = sorted((u_of(x0, y0), u_of(x1, y1)))
                out.append((ua, ub, (k + 1) * H - h, (k + 1) * H))
    one = {}                                         # one behind another: the front one's longer foot is drawn
    for t in out:
        key = tuple(round(v, 2) for v in ((t[0], t[1], t[3]) if t[1] - t[0] < 0.8 else t))
        if key not in one or t[2] < one[key][2]:
            one[key] = t
    return list(one.values())


def elevation(sh, E, L, side, box):
    """Elevation looking at the face whose outward normal is ``side``:
    (0,-1) front/south, (1,0) right, (0,1) back, (-1,0) left."""
    H, n = E["H"], E["n"]
    nx, ny = side
    # horizontal axis along the face, left→right as seen from outside
    ax = (-ny, nx) if (nx, ny) != (0, 0) else (1, 0)
    ax = (-ax[0], -ax[1]) if (nx, ny) in ((0, -1), (1, 0)) else ax
    ax = (1, 0) if side == (0, -1) else (0, 1) if side == (1, 0) else \
        (-1, 0) if side == (0, 1) else (0, -1)

    def u_of(x, y):
        return x * ax[0] + y * ax[1]
    xs, ys = grids(E)
    pts = [(x, y) for x in xs for y in ys] or [(0, 0)]
    us = [u_of(x, y) for x, y in pts]
    ov = float(E["settings"].get("overhang") or 0)
    umin, umax = min(us) - ov - 0.5, max(us) + ov + 0.5
    ztop = n * H + 3.0
    gl = float(E.get("GL", 0.0))
    zmin = gl - 0.6
    lm = 62.0                       # room on the left for the levels (the standard)
    bw, bh = box[2] - box[0] - 10 - lm, box[3] - box[1] - 52
    sc = fit_scale((umax - umin, ztop - zmin), (bw, bh), PLAN_SCALES)
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = box[0] + 4 + lm + (bw - (umax - umin) * k) / 2
    oy = box[1] + 44 + max(0.0, (bh - (ztop - zmin) * k) / 2) * 0.8   # centred as the DPT sets (16 Dec)

    def P(u, z):
        return (ox + (u - umin) * k, oy + (z - zmin) * k)
    sh.line(P(umin, gl), P(umax, gl), "cut", 0.7)
    if gl < -0.05:
        # the raised floor: the ground beam along the face and the stumps
        # under it down to the ground (ใต้ถุน)
        gb_h = float(E["settings"].get("gb_h", 0.4) or 0.4)
        half = float(E["lib"]["C1"]["b"]) / 2
        fu = sorted({u_of(*w[p_]) for f_ in (0,) for w in _face_walls(E, f_, side)
                     for p_ in ("p0", "p1")})
        if fu:
            sh.rect(*P(fu[0] - half, -gb_h), *P(fu[-1] + half, 0.0), "wall", 0.35)
            cols = sorted({u_of(c["x"], c["y"]) for c in E["stumps"]
                           if fu[0] - 1e-6 <= u_of(c["x"], c["y"]) <= fu[-1] + 1e-6})
            for uc in cols:
                sh.rect(*P(uc - half, gl), *P(uc + half, -gb_h), "wall", 0.3)
    # walls of every floor facing this side (outline + openings)
    for f in range(n):
        # the face as one outline (no joints where wall pieces meet)
        spans = sorted(tuple(sorted((u_of(*w["p0"]), u_of(*w["p1"])))) for w in _face_walls(E, f, side))
        merged = []
        for a, b in spans:
            if merged and a <= merged[-1][1] + 0.02:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        for a, b in merged:
            sh.rect(*P(a, f * H), *P(b, (f + 1) * H), "wall", 0.35)
        for w in _face_walls(E, f, side):
            z0, z1 = f * H, (f + 1) * H
            for op in w["openings"]:
                el = next((o for o in E["openings"] if o["op"] is op), None)
                if el is None:
                    continue
                uc = u_of(float(op["x"]), float(op["y"]))
                from core import wanic_std_sheets as STD
                STD.elev_opening(sh, P, uc, z0 + el["sill"], el, op_code(el, opening_codes(E)))
    # the columns and the ring beams of the porch and the car port, standing in front of those walls
    for u0, u1, z0, z1 in _open_frame(E, side, u_of):
        sh.rect(*P(u0, z0), *P(u1, z1), "wall", 0.35)
    # floor bands (the beams) and the axes as dash-dot lines, as the standard
    bh = float((E["lib"].get("B1") or {}).get("h", 0.4) or 0.4)
    for f in range(n):
        for w in _face_walls(E, f, side):
            a, b = sorted((u_of(*w["p0"]), u_of(*w["p1"])))
            sh.line(P(a, (f + 1) * H - bh), P(b, (f + 1) * H - bh), "wall", 0.13)
    # roof: the skin seen from this side
    from core import wanic_std_sheets as STD
    if L:
        STD.roof_skin(sh, P, L, u_of, nx, ny, k)
    # ground, columns at the corners of the faces, glazing bars
    for i in range(int((umax - umin) / 0.6)):
        uu = umin + 0.3 + i * 0.6
        sh.line(P(uu, gl), P(uu - 0.25, gl - 0.25), "hatch", 0.13)
    # levels: floors, ceilings, the ring beam and the ridge
    marks = [(0.0, "ระดับพื้นชั้น 1")]
    if gl < -0.05:
        marks.append((gl, "ระดับดินเดิม"))
    for f in range(n):
        if f:
            marks.append((f * H, f"ระดับพื้นชั้น {f + 1}"))
    marks.append((n * H, "ระดับหลังคานหลังคา"))
    if L and L.get("skin"):
        marks.append((max(p[2] for poly in L["skin"] for p in poly), _top_label(E)))
    face_u = [u for f in range(n) for w in _face_walls(E, f, side) for u in (u_of(*w["p0"]), u_of(*w["p1"]))]
    STD.level_ruler(sh, P, min(face_u) if face_u else umin + 0.5, ox - lm + 16, marks)
    _elev_mini4(sh, E, L, side, u_of, P)
    # notes
    if L and L.get("skin"):
        tile = CAT.roof_tile(E["settings"])[1]["name"]
        STD.roof_notes(sh, P, L, u_of, roof_label(tile, 38), float(E["settings"].get("pitch") or 0),
                       [u for f in range(n) for w in _face_walls(E, f, side)
                        for u in (u_of(*w["p0"]), u_of(*w["p1"]))], n * H)
    # the wall note outside the building, its leader to the wall face
    wall_u = [u for f in range(n) for w in _face_walls(E, f, side)
              for u in (u_of(*w["p0"]), u_of(*w["p1"]))]
    if wall_u:
        wl = min(wall_u)
        tip = P(wl + 0.25, H * 0.35)
        lab = (min(P(umin, 0)[0], P(wl, 0)[0] - 4), P(0, H * 0.80)[1])
        sh.line(tip, (lab[0], lab[1] - 1.2), "text", 0.13)
        sh.circle(tip, 0.5, "text", 0.18)
        sh.line((lab[0] - 28, lab[1] - 1.2), (lab[0], lab[1] - 1.2), "text", 0.13)
        sh.text((lab[0] - 28, lab[1]), "ผนังก่ออิฐฉาบปูนเรียบ ทาสี", 1.9, "left", "text")
    # heights of the doors and windows: sill and head off the floor, a
    # chain on the left of each opening
    done_dims = set()
    for f in range(n):
        for w in _face_walls(E, f, side):
            for op in w["openings"]:
                el = next((o for o in E["openings"] if o["op"] is op), None)
                if el is None:
                    continue
                uc = u_of(float(op["x"]), float(op["y"]))
                key = (round(uc, 2), f)
                if key in done_dims:
                    continue
                done_dims.add(key)
                du = uc - el["w"] / 2 - 0.25
                z0 = f * H
                chain = [z0] + ([z0 + el["sill"]] if el["sill"] > 0.01 else []) + \
                    [z0 + el["sill"] + el["h"]]
                for za, zb in zip(chain, chain[1:]):
                    a_, b_ = P(du, za), P(du, zb)
                    sh.line(a_, b_, "dim", 0.13)
                    for q in (a_, b_):
                        sh.line((q[0] - 0.7, q[1] - 0.7), (q[0] + 0.7, q[1] + 0.7), "dim", 0.25)
                        sh.line((q[0] - 0.4, q[1]), (q[0] + 1.6, q[1]), "dim", 0.13)
                    sh.text((a_[0] - 0.7, (a_[1] + b_[1]) / 2), f"{zb - za:.2f}", 1.6,
                            "center", "dim", angle=90)
    # grid bubbles under the face
    xs_, ys_ = grids(E)
    names = [(x, str(i + 1)) for i, x in enumerate(xs_)] if ax[1] == 0 else \
        [(y, axis_name(i)) for i, y in enumerate(ys_)]
    gu = [g * (ax[0] or ax[1]) for g, _nm in names]
    roof_u = [u_of(p[0], p[1]) for poly in (L or {}).get("skin") or [] for p in poly]
    yb = STD.bottom_chain(sh, P, gu, gl, min(roof_u) if roof_u else min(gu or [0]),
                          max(roof_u) if roof_u else max(gu or [0]))
    for g, nm in names:
        q = P(g * (ax[0] or ax[1]), gl)
        sh.line(P(g * (ax[0] or ax[1]), n * H), (q[0], yb - 3.5), "grid", 0.1, True)
        sh.circle((q[0], yb - 7.0), 3.0, "grid", 0.25)
        sh.text((q[0], yb - 8.2), nm, 2.6, "center", "grid")
    # the door and window codes, and a wall tag on each storey's face
    codes = opening_codes(E)
    for f in range(n):
        gaps = []
        for w in _face_walls(E, f, side):
            a, b = sorted((u_of(*w["p0"]), u_of(*w["p1"])))
            cuts = []
            for op in w["openings"]:
                el = next((o for o in E["openings"] if o["op"] is op), None)
                if el is None:
                    continue
                uc = u_of(float(op["x"]), float(op["y"]))
                cuts.append((uc - el["w"] / 2, uc + el["w"] / 2))
            s0 = a
            for c0, c1 in sorted(cuts) + [(b, b)]:
                gaps.append((c0 - s0, (s0 + c0) / 2))
                s0 = max(s0, c1)
        if gaps:
            wdt, um = max(gaps)
            if wdt > 0.6:
                wall_tag(sh, P(um, f * H + H * 0.55), 1, 2.2)
    return sc


def _clip_h(poly, z):
    """The stretches of the horizontal line at ``z`` inside the polygon [(u, z)…]."""
    us = []
    for (a, za), (b, zb) in zip(poly, poly[1:] + poly[:1]):
        if (za <= z < zb) or (zb <= z < za):
            us.append(a + (z - za) / (zb - za) * (b - a))
    us.sort()
    return list(zip(us[::2], us[1::2]))


def _elev_facade(sh, data, side, u_of, P):
    """มินิมอล ชุดที่ 4 ชุดสมบูรณ์ (wanic_minimal): the entry frame, the slats, the fins and the vent on the face
    they stand on, the porch canopy roof on every face — the pieces the 3-D builds, as outlines."""
    from core import wanic_minimal as MN
    nx, ny = side
    kit = MN.kit_of(data)
    notes = {"frame": f"ซุ้มกรอบหน้า ค.ส.ล. ทาสี{kit['frame'][0]}", "slats": "ระแนงไม้สำเร็จรูปลายไม้",
             "fins": "ครีบตั้งตกแต่ง", "vent": "ช่องระบายอากาศบานเกล็ด",
             "porch_roof": (f"ชายหลังคาคลุมระเบียง กระเบื้องสี{kit['tile']}" if kit.get("skirt")
                            else "หลังคาระเบียงเมทัลชีท"),
             "board": "", "ring": (f"ขอบหน้าต่างกลมสี{kit['ring'][0]}" if kit.get("ring") else "ขอบไม้หน้าต่างกลม"),
             "breeze": "เสาบล็อกช่องลม ทาสีขาว", "stone": "เสาระเบียงกรุหินธรรมชาติ",
             "arch": "ผนังซุ้มโค้ง ทาสีขาว", "lattice": "บล็อกช่องลม", "counter": "เคาน์เตอร์ไม้"}
    for pc in MN.pieces(data):
        (px, py), (ux, uy) = pc["p0"], pc["u"]
        vx, vy = -uy, ux
        if pc["kind"] == "porch_roof":
            boxes = []
            for _what, pts in pc["prisms"]:
                zs_ = [z for _s, z in pts]
                ss_ = [s for s, _z in pts]
                boxes.append((min(ss_), max(ss_), -0.05, pc["w"] - 0.05, min(zs_), max(zs_)))
        else:
            if abs(vy * nx - vx * ny) > 1e-6 or (-vx * nx - vy * ny) < 0.5:
                continue                                  # not on this face
            if pc["kind"] == "ring":                      # the wood ring: two circles
                ss_ = [s for q in pc["ring"] for s, _z in q]
                zz_ = [z for q in pc["ring"] for _s, z in q]
                sc, zc, ro = (min(ss_) + max(ss_)) / 2, (min(zz_) + max(zz_)) / 2, (max(ss_) - min(ss_)) / 2
                uc = u_of(px + ux * sc + vx * pc["d"][0], py + uy * sc + vy * pc["d"][0])
                k_ = abs(P(uc + 1.0, zc)[0] - P(uc, zc)[0])     # sheet units per metre
                sh.circle(P(uc, zc), ro * k_, "wall", 0.25)
                sh.circle(P(uc, zc), (ro - MN.RING_W) * k_, "wall", 0.18)
                sh.text(P(uc + ro + 0.1, zc + ro), notes["ring"], 1.6, "left", "text")
                continue
            boxes = list(pc["boxes"]) + list(pc.get("holes") or [])
        for s0, s1, d0, d1, z0, z1 in boxes:
            us = [u_of(px + ux * s + vx * d, py + uy * s + vy * d) for s in (s0, s1) for d in (d0, d1)]
            a, b = min(us), max(us)
            if b - a < 1e-3:
                continue
            sh.rect(*P(a, z0), *P(b, z1), "wall", 0.25)
        s0, s1, d0, d1, z0, z1 = boxes[0]
        u_n = u_of(px + ux * s1 + vx * d0, py + uy * s1 + vy * d0)
        if notes.get(pc["kind"]):
            sh.text(P(u_n, z1 + 0.15), notes[pc["kind"]], 1.6, "left", "text")


def _elev_mini4(sh, E, L, side, u_of, P):
    """มินิมอล ชุดที่ 4 on the elevations (owner, 8 Dec): the walls under the roof clad in wood-look boards
    (ไม้ฝาลายไม้ — the lap lines @ 0.15 m) and the metal-sheet canopy over every outside door of the ground
    floor, as the 3-D builds them."""
    s_ = E["settings"]
    data = E.get("_data")
    nx, ny = side
    u_max = max([u_of(*w[k]) for f in range(E["n"]) for w in _ext_walls(E, f, side) for k in ("p0", "p1")]
                or [0.0]) + 0.3
    if s_.get("siding") and data is not None and L and L.get("skin"):
        n_top = E["n"] - 1
        face = [w["p0"][0] * nx + w["p0"][1] * ny for w in _ext_walls(E, n_top, side)]
        noted = False
        for inf in B.gable_infill(data, L):
            (x0, y0), (x1, y1) = inf["p0"], inf["p1"]
            ln = math.hypot(x1 - x0, y1 - y0) or 1.0
            ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
            if abs(ux * nx + uy * ny) > 0.1 or not face or x0 * nx + y0 * ny < max(face) - 0.05:
                continue                                  # not a wall of this face
            z0 = float(inf["z0"])
            poly = [(u_of(x0 + ux * a, y0 + uy * a), float(z)) for a, z in inf["prof"]]
            poly += [(u_of(x0 + ux * inf["prof"][-1][0], y0 + uy * inf["prof"][-1][0]), z0),
                     (u_of(x0 + ux * inf["prof"][0][0], y0 + uy * inf["prof"][0][0]), z0)]
            ztop = max(z for _u, z in poly)
            z = z0 + 0.15
            while z < ztop - 0.02:
                for a, b in _clip_h(poly, z):
                    sh.line(P(a, z), P(b, z), "hatch", 0.13)
                z += 0.15
            if not noted:
                zm = z0 + 0.15 * max(1, int((ztop - z0) / 0.30))
                a, b = max(_clip_h(poly, zm) or [(0.0, 0.0)], key=lambda ab: ab[1])
                tip = P(b - 0.3, zm)
                end = (max(P(u_max, 0)[0], tip[0]) + 12, tip[1])
                sh.circle(tip, 0.5, "text", 0.18)
                sh.line(tip, end, "text", 0.13)
                sh.text((end[0] + 1, end[1] - 0.7), "กรุไม้ฝาสำเร็จรูปลายไม้", 1.9, "left", "text")
                noted = True
    if data is not None:
        _elev_facade(sh, data, side, u_of, P)
    if not s_.get("canopy"):
        return
    tan = math.tan(math.radians(B.CANOPY_PITCH))
    canopies = B.canopy_doors(E)
    for w in _ext_walls(E, 0, side):
        for op in w["openings"]:
            el = next((o for o in E["openings"] if o["op"] is op), None)
            if el is None or el["op"].get("type") == "window" or id(op) not in canopies:
                continue
            uc = u_of(float(op["x"]), float(op["y"]))
            half = el["w"] / 2 + B.CANOPY_OVER
            z_hi = el["sill"] + el["h"] + 0.30
            z_lo = z_hi - B.CANOPY_DEPTH * tan
            sh.rect(*P(uc - half, z_lo - 0.15), *P(uc + half, z_hi + 0.03), "wall", 0.35)
            sh.line(P(uc - half, z_lo + 0.05), P(uc + half, z_lo + 0.05), "wall", 0.18)
            for a in (uc - half + 0.10, uc + half - 0.10):
                sh.line(P(a, z_lo - 0.15), P(a, z_lo - 0.55), "wall", 0.25)
            tip = P(uc + half, z_lo - 0.05)
            end = (max(P(u_max, 0)[0], tip[0]) + 12, tip[1])
            sh.line(tip, end, "text", 0.13)
            sh.circle(tip, 0.5, "text", 0.18)
            sh.text((end[0] + 1, end[1] - 0.7), "กันสาดเมทัลชีท โครงเหล็กกล่อง", 1.9, "left", "text")


ELEV_NAMES = {(0, -1): "รูปด้านหน้า", (1, 0): "รูปด้านขวา", (0, 1): "รูปด้านหลัง",
              (-1, 0): "รูปด้านซ้าย"}


def _elev_boxes(n):
    """Elevations one above the other, each the full sheet width — so they
    can be drawn at 1:100 (the scale the building-control rules ask for)."""
    x0, y0, x1, y1 = drawing_area()
    if n == 1:
        return [(x0, y0 + 4, x1, y1)]
    mid = (y0 + y1) / 2
    return [(x0, mid + 2, x1, y1), (x0, y0 + 4, x1, mid - 2)]


def elevations_fit(E, L) -> bool:
    """Do two elevations to a sheet still go at 1:100?"""
    for side in ELEV_NAMES:
        probe = Sheet("probe", "probe")
        if elevation(probe, E, L, side, _elev_boxes(2)[0]) > 100:
            return False
    return True


def a_elevations(sh, E, L, sides):
    boxes = _elev_boxes(len(sides))
    for side, box in zip(sides, boxes):
        sc = elevation(sh, E, L, side, box)
        caption(sh, ((box[0] + box[2]) / 2, box[1] + 2), ELEV_NAMES[side], f"1:{sc}")


def section(sh, E, L, axis, box):
    """Section cut across the building: ``axis`` "x" cuts at mid-x looking
    along +x (shows y–z), "y" cuts at mid-y (shows x–z)."""
    H, n, lib = E["H"], E["n"], E["lib"]
    xs, ys = grids(E)
    if not xs:
        return 100
    if axis == "x":
        cut = (xs[0] + xs[-1]) / 2
        cut = min(xs, key=lambda x: abs(x - cut)) + 0.01
        umin, umax = ys[0], ys[-1]
    else:
        cut = (ys[0] + ys[-1]) / 2
        cut = min(ys, key=lambda y: abs(y - cut)) + 0.01
        umin, umax = xs[0], xs[-1]
    ov = float(E["settings"].get("overhang") or 0)
    umin, umax = umin - ov - 0.5, umax + ov + 0.5
    ztop, zmin = n * H + 3.0, -2.0
    bw, bh = box[2] - box[0] - 22, box[3] - box[1] - 12
    sc = fit_scale((umax - umin, ztop - zmin), (bw, bh), PLAN_SCALES)
    sh.scale = f"1:{sc}"
    k = 1000.0 / sc
    ox = box[0] + (bw - (umax - umin) * k) / 2
    oy = box[1] + 12

    def P(u, z):
        return (ox + (u - umin) * k, oy + (z - zmin) * k)
    sh.line(P(umin, 0), P(umax, 0), "cut", 0.5)
    # slabs cut
    for sl in E["slabs"]:
        rm = sl["room"]
        lo, hi = (rm["x"], rm["x"] + rm["w"]) if axis == "x" else \
            (rm["y"], rm["y"] + rm["d"])
        if not (lo <= cut <= hi):
            continue
        a, b = (rm["y"], rm["y"] + rm["d"]) if axis == "x" else \
            (rm["x"], rm["x"] + rm["w"])
        t = float(lib.get(sl["mark"], {}).get("t", 0.1))
        pts = [P(a, sl["z"] - t), P(b, sl["z"] - t), P(b, sl["z"]),
               P(a, sl["z"])]
        sh.fill(pts, "cut", 0.2)
        sh.poly(pts, "cut", 0.5)
    # beams and walls crossing the cut line
    for bm in E["beams"]:
        (x0_, y0_), (x1_, y1_) = bm["p0"], bm["p1"]
        if axis == "x":
            crosses = abs(y0_ - y1_) < 1e-6 and min(x0_, x1_) <= cut <= \
                max(x0_, x1_)
            u = y0_
        else:
            crosses = abs(x0_ - x1_) < 1e-6 and min(y0_, y1_) <= cut <= \
                max(y0_, y1_)
            u = x0_
        if not crosses:
            continue
        spec = lib.get(bm["mark"], {})
        b_, h_ = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        pts = [P(u - b_ / 2, bm["z"] - h_), P(u + b_ / 2, bm["z"] - h_),
               P(u + b_ / 2, bm["z"]), P(u - b_ / 2, bm["z"])]
        sh.fill(pts, "cut", 0.2)
        sh.poly(pts, "cut", 0.5)
        for f in range(n):
            if bm["level"] == f + 1:
                w0 = P(u - 0.05, f * H)
                w1 = P(u + 0.05, bm["z"] - h_)
                sh.rect(w0[0], w0[1], w1[0], w1[1], "wall", 0.35)
    # footings under the cut line
    for ft in E["footings"]:
        on = abs(ft["x"] - cut) < 0.5 if axis == "x" else \
            abs(ft["y"] - cut) < 0.5
        if not on:
            continue
        spec = lib.get(ft["mark"], {})
        u = ft["y"] if axis == "x" else ft["x"]
        w_ = float(spec.get("w", 1.0))
        sh.rect(*P(u - w_ / 2, ft["z0"]), *P(u + w_ / 2, ft["z1"]), "cut", 0.35)
        sh.rect(*P(u - 0.1, ft["z1"]), *P(u + 0.1, 0), "cut", 0.25)
    # roof cut
    if L:
        for poly in L["skin"]:
            seg = _cut_poly(poly, axis, cut)
            if seg:
                (ua, za), (ub, zb) = seg
                sh.line(P(ua, za), P(ub, zb), "roof", 0.6)
    for f in range(n + 1):
        z = f * H
        p = P(umax, z)
        sh.line(p, (p[0] + 8, p[1]), "dim", 0.13)
        sh.text((p[0] + 9, p[1] - 1), f"{'±' if z == 0 else '+'}{z:.2f}", 2.2,
                "left", "dim")
    return sc


def _cut_poly(poly, axis, cut):
    """Where a planar roof facet meets the cutting plane: ((u,z),(u,z))."""
    i = 0 if axis == "x" else 1
    j = 1 - i
    hits = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[i] - cut) * (b[i] - cut) <= 0 and abs(a[i] - b[i]) > 1e-9:
            t = (cut - a[i]) / (b[i] - a[i])
            hits.append((a[j] + (b[j] - a[j]) * t, a[2] + (b[2] - a[2]) * t))
    if len(hits) >= 2:
        hits.sort()
        return hits[0], hits[-1]
    return None


def a_sections(sh, E, L):
    x0, y0, x1, y1 = drawing_area()
    mid = (x0 + x1) / 2
    for i, (axis, name) in enumerate((("x", "รูปตัด ก-ก"), ("y", "รูปตัด ข-ข"))):
        box = (x0, y0, mid - 5, y1) if i == 0 else (mid + 5, y0, x1, y1)
        sc = section(sh, E, L, axis, box)
        caption(sh, ((box[0] + box[2]) / 2, y0 + 6), name, f"1:{sc}")


# ---------------------------------------------------------------------------
# Building sections in detail (รูปตัดอาคาร) — X and Y, one through a bathroom
# ---------------------------------------------------------------------------

THAI_CUTS = ["ก", "ข", "ค", "ง", "จ", "ฉ", "ช", "ซ", "ฌ", "ญ"]


def section_cuts(E, k):
    """The two cuts for floor ``k``: ``[(axis, at, name, through)]`` — one
    across the building through a bathroom (or the largest room when there
    is none), the other the other way through the middle of the plan.
    ``axis`` "x": the plane x = at (seen along +x); "y": y = at."""
    rooms = E["floors"][k]["rooms"]
    if not rooms:
        return []
    wet = [r for r in rooms if B.is_wet(r)]
    first = (wet or sorted(rooms, key=lambda r: -float(r["w"]) * float(r["d"])))[0]
    xs = [float(r["x"]) for r in rooms] + [float(r["x"]) + float(r["w"]) for r in rooms]
    ys = [float(r["y"]) for r in rooms] + [float(r["y"]) + float(r["d"]) for r in rooms]
    w, d = max(xs) - min(xs), max(ys) - min(ys)
    # the long section runs along the long side: cut across it
    ax1 = "x" if w >= d else "y"

    def off_centre(lo, hi):
        """A cut a quarter in from the room's side — clear of the room's
        name in the middle and of the wall lines and their tags."""
        L = hi - lo
        return lo + max(min(0.28 * L, L / 2 - 0.6), min(0.35, L / 2))
    at1 = off_centre(float(first["x"]), float(first["x"]) + float(first["w"])) if ax1 == "x" else \
        off_centre(float(first["y"]), float(first["y"]) + float(first["d"]))
    ax2 = "y" if ax1 == "x" else "x"
    mid = (min(ys) + max(ys)) / 2 if ax2 == "y" else (min(xs) + max(xs)) / 2
    # through a room, not along a wall line
    cand = []
    for r in rooms:
        lo, hi = (float(r["y"]), float(r["y"]) + float(r["d"])) if ax2 == "y" else \
            (float(r["x"]), float(r["x"]) + float(r["w"]))
        cand.append(((lo + hi) / 2, r))
    _c, r2 = min(cand, key=lambda c: abs(c[0] - mid))
    at2 = off_centre(float(r2["y"]), float(r2["y"]) + float(r2["d"])) if ax2 == "y" else \
        off_centre(float(r2["x"]), float(r2["x"]) + float(r2["w"]))
    a, b = THAI_CUTS[(2 * k) % 10], THAI_CUTS[(2 * k + 1) % 10]
    cuts = [[ax1, at1, f"{a}-{a}", first.get("name") or "ห้อง"],
            [ax2, at2, f"{b}-{b}", r2.get("name") or "ห้อง"]]
    # through the stair along its run, so the flights show in profile
    sts = [e for e in E["stairs"] if e["floor"] in (k, k - 1)]
    if sts:
        lay = B.stair_layout(sts[0]["st"], E["settings"])
        f0 = lay["flights"][0]
        ax_s = "x" if abs(f0["d"][1]) > abs(f0["d"][0]) else "y"
        at_s = f0["p0"][0] if ax_s == "x" else f0["p0"][1]
        i = 0 if cuts[0][0] == ax_s else 1
        cuts[i][1], cuts[i][3] = at_s, "บันได"
    return [tuple(c) for c in cuts]


def _level(sh, p, z, label, left=True, ty=None):
    """A level mark ▽ +0.00 ระดับ… (``ty``: the text's own height when
    marks close together are stacked apart)."""
    x, y = p
    sh.poly([(x, y), (x - 1.6, y + 2.4), (x + 1.6, y + 2.4)], "dim", 0.18)
    sh.line((x - 12 if left else x - 3, y), (x + 3 if left else x + 12, y), "dim", 0.13)
    t = f"{'±' if abs(z) < 1e-6 else ('+' if z > 0 else '')}{z:.2f}"
    yt = y + 0.8 if ty is None else ty
    if left:
        # the words to the left of the mark, clear of the building
        if ty is not None and abs(ty - (y + 0.8)) > 0.3:
            sh.line((x - 12, y), (x - 13.5, yt - 0.6), "dim", 0.1)
        sh.text((x - 14 if ty is not None and abs(ty - (y + 0.8)) > 0.3 else x - 12.5, yt),
                f"{t} {label}", 2.0, "right", "dim")
        return
    if ty is not None and abs(ty - (y + 0.8)) > 0.3:
        sh.line((x + 1.6, y + 2.4), (x + 2.4, yt), "dim", 0.1)
    sh.text((x + 2.5, yt), f"{t} {label}", 2.0, "left", "dim")


def _levels(sh, P, u, marks, left=False):
    """Level marks at ``u``, their labels kept 3.4 mm apart."""
    last = None
    for z, label in sorted(set(marks)):
        p = P(u, z)
        ty = p[1] + 0.8
        if last is not None and ty < last + 3.4:
            ty = last + 3.4
        _level(sh, p, z, label, left=left, ty=ty)
        last = ty


def section_detail(sh, E, L, cut, box, sheets=None, simple=False):
    """One building section drawn in detail: footings, ground beams,
    slabs, cut walls (masonry hatched, plaster), cut beams, the doors and
    windows and columns beyond, ceilings, the roof frame (ties, posts,
    rafters, purlins cut), the skin, fascia, level marks, dimension
    strings and grid bubbles, room names.

    ``simple`` (owner, 27 Nov, as family10 pages 18–19): the architects' section — the roof skin and
    the wall plates only, the frame left to the structural set, two labels «หลังคา…» and «โครงหลังคา
    ดูแบบวิศวกรรมโครงสร้าง»."""
    axis, at, name, _through = cut
    H, n, lib, s = E["H"], E["n"], E["lib"], E["settings"]
    xs, ys = grids(E)
    if not xs:
        return 100

    def U(x, y):                         # plan → section abscissa
        return y if axis == "x" else x

    def C(x, y):                         # plan → distance across the plane
        return x if axis == "x" else y
    grid_u = ys if axis == "x" else xs
    ov = float(s.get("overhang") or 0)
    umin, umax = grid_u[0] - ov - 1.2, grid_u[-1] + ov + 1.2
    lab_mm = 62.0                        # the level ruler on the left (the standard)
    ridge = max((p[2] for poly in (L or {}).get("skin", []) for p in poly), default=n * H + 1)
    gl0 = float(E.get("GL", 0.0))
    zmin, ztop = min(-1.8, gl0 - 1.6), ridge + 0.8
    bw, bh = box[2] - box[0] - 70 - lab_mm, box[3] - box[1] - 40
    sc = fit_scale((umax - umin, ztop - zmin), (bw, bh), (100, 125, 150, 200))   # 1:100 as the standard
    k = 1000.0 / sc
    ox = box[0] + 10 + lab_mm + (bw - (umax - umin) * k) / 2
    # centred up the sheet as the DPT sets (owner 16 Dec: our section sat at the foot of an empty sheet)
    oy = box[1] + 34 + max(0.0, (bh - (ztop - zmin) * k) / 2) * 0.8

    def P(u, z):
        return (ox + (u - umin) * k, oy + (z - zmin) * k)

    def rect(u0, z0, u1, z1, layer="cut", w=0.35, fill=None):
        pts = [P(u0, z0), P(u1, z0), P(u1, z1), P(u0, z1)]
        if fill is not None:
            sh.fill(pts, "hatch", fill)
        sh.poly(pts, layer, w)
    # ground and earth hatch
    gl = gl0 if gl0 < -0.05 else -0.30
    sh.line(P(umin, gl), P(umax, gl), "cut", 0.5)
    for i in range(int((umax - umin) / 0.3)):           # the earth: cross-hatched band
        u = umin + 0.15 + i * 0.3
        sh.line(P(u, gl), P(u + 0.3, gl - 0.3), "hatch", 0.1)
        sh.line(P(u + 0.3, gl), P(u, gl - 0.3), "hatch", 0.1)
    # footings, stumps on the cut line (within half a footing)
    for ft in E["footings"]:
        spec = lib.get(ft["mark"], {})
        w_ = float(spec.get("w", 1.0))
        if abs(C(ft["x"], ft["y"]) - at) > w_ / 2 + 1e-6:
            continue
        u = U(ft["x"], ft["y"])
        rect(u - w_ / 2, ft["z0"], u + w_ / 2, ft["z1"], fill=0.75)
        rect(u - w_ / 2 - 0.05, ft["z0"] - 0.10, u + w_ / 2 + 0.05, ft["z0"], "hatch", 0.13)
    for st in E["stumps"]:
        if abs(C(st["x"], st["y"]) - at) > 0.6:
            continue
        b_ = float(lib.get(st["mark"], {}).get("b", 0.2))
        u = U(st["x"], st["y"])
        rect(u - b_ / 2, st["z0"], u + b_ / 2, st["z1"] - 0.4, "cut", 0.3)
    # slabs crossed by the plane
    for sl in E["slabs"]:
        rm = sl["room"]
        lo, hi = (rm["x"], rm["x"] + rm["w"]) if axis == "x" else (rm["y"], rm["y"] + rm["d"])
        if not (lo - 1e-6 <= at <= hi + 1e-6):
            continue
        a, b = (rm["y"], rm["y"] + rm["d"]) if axis == "x" else (rm["x"], rm["x"] + rm["w"])
        t = float(lib.get(sl["mark"], {}).get("t", 0.1))
        top = sl["z"] - sl.get("drop", 0.0)
        spans = [(float(a), float(b))]
        for hx0, hy0, hx1, hy1 in B.holes_by_floor(E).get(sl["floor"], []):
            c0, c1 = (hx0, hx1) if axis == "x" else (hy0, hy1)
            u0, u1 = (hy0, hy1) if axis == "x" else (hx0, hx1)
            if c0 - 1e-6 <= at <= c1 + 1e-6:          # the stair opening: no slab there
                spans = [q for sp in spans for q in ((sp[0], min(sp[1], u0)), (max(sp[0], u1), sp[1]))
                         if q[1] - q[0] > 0.01]
        # เก็บมุมให้เรียบร้อย (owner, 27 Nov): the slab runs between the faces of the beams it sits
        # on — it never overlaps a beam cut at the same level
        lvl_ = sl["floor"]
        faces = []
        for bm in E["beams"]:
            if bm["level"] != lvl_ or bm.get("cant"):
                continue
            (bx0, by0), (bx1, by1) = bm["p0"], bm["p1"]
            crosses = (abs(by0 - by1) < 1e-6 and min(bx0, bx1) - 1e-6 <= at <= max(bx0, bx1) + 1e-6) \
                if axis == "x" else (abs(bx0 - bx1) < 1e-6 and min(by0, by1) - 1e-6 <= at <= max(by0, by1) + 1e-6)
            if crosses:
                faces.append((U(bx0, by0), float(lib.get(bm["mark"], {}).get("b", 0.2)) / 2))
        for a_s, b_s in spans:
            for uf, hb in faces:
                if abs(uf - a_s) < 0.02:
                    a_s = uf + hb
                if abs(uf - b_s) < 0.02:
                    b_s = uf - hb
            if b_s - a_s > 0.01:
                rect(a_s, top - t, b_s, top, fill=0.70)
    # beams cut (running across the plane) and beams beyond (along it) — drawn after the walls,
    # solid, so no wall or plaster line runs through a beam (the junctions kept clean)
    late = []
    for bm in E["beams"]:
        (x0_, y0_), (x1_, y1_) = bm["p0"], bm["p1"]
        spec = lib.get(bm["mark"], {})
        b_, h_ = float(spec.get("b", 0.2)), float(spec.get("h", 0.4))
        if axis == "x":
            cross = abs(y0_ - y1_) < 1e-6 and min(x0_, x1_) - 1e-6 <= at <= max(x0_, x1_) + 1e-6
        else:
            cross = abs(x0_ - x1_) < 1e-6 and min(y0_, y1_) - 1e-6 <= at <= max(y0_, y1_) + 1e-6
        if cross:
            u = U(x0_, y0_)
            late.append((u - b_ / 2, bm["z"] - h_, u + b_ / 2, bm["z"]))
    # columns beyond: the grid line just past the cut
    beyond = [g for g in (xs if axis == "x" else ys) if g > at + 1e-6]
    nxt = beyond[0] if beyond else None
    if nxt is not None:
        for c in E["columns"]:
            if abs(C(c["x"], c["y"]) - nxt) > 1e-6:
                continue
            b_ = float(lib.get(c["mark"], {}).get("b", 0.2))
            u = U(c["x"], c["y"])
            rect(u - b_ / 2, c["z0"], u + b_ / 2, c["z1"] - 0.4, "hidden", 0.18)
        for ft in E["footings"]:                 # footings beyond, dashed
            if abs(C(ft["x"], ft["y"]) - nxt) > 1e-6:
                continue
            spec = lib.get(ft["mark"], {})
            w_ = float(spec.get("w", 1.0))
            u = U(ft["x"], ft["y"])
            pts = [P(u - w_ / 2, ft["z0"]), P(u + w_ / 2, ft["z0"]),
                   P(u + w_ / 2, ft["z1"]), P(u - w_ / 2, ft["z1"])]
            sh.poly(pts, "hidden", 0.18, True, True)
            sh.poly([P(u - 0.1, ft["z1"]), P(u + 0.1, ft["z1"]), P(u + 0.1, 0.0),
                     P(u - 0.1, 0.0)], "hidden", 0.18, True, True)
    # walls cut: masonry hatched between the plaster faces; an opening on
    # the plane leaves the wall below the sill and above the head
    for wl in E["walls"]:
        (x0_, y0_), (x1_, y1_) = wl["p0"], wl["p1"]
        if axis == "x":
            cross = abs(y0_ - y1_) < 1e-6 and min(x0_, x1_) < at < max(x0_, x1_)
        else:
            cross = abs(x0_ - x1_) < 1e-6 and min(y0_, y1_) < at < max(y0_, y1_)
        if not cross:
            continue
        sp = B.wall_spec(s, bool(wl["exterior"]))
        off = B.wall_offset(E, wl)
        ox_, oy_ = wl.get("out") or (0.0, 0.0)
        u = U(x0_ + ox_ * off, y0_ + oy_ * off)
        z0 = wl["floor"] * H
        wh = H - float(lib[wl["beam"]]["h"])
        segs = [(z0, z0 + wh)]
        for op in wl["openings"]:
            ow, oh, sill = B.opening_size(op, s)
            oc = C(float(op["x"]), float(op["y"]))
            if abs(oc - at) <= ow / 2:
                lo_ = z0 + (0.0 if op.get("type") != "window" else sill)
                segs = [(z0, lo_), (lo_ + oh, z0 + wh)]
                # the frame in section
                rect(u - 0.05, lo_, u + 0.05, lo_ + oh, "window", 0.25)
                if op.get("type") == "window":
                    sh.line(P(u, lo_), P(u, lo_ + oh), "window", 0.18)
        T = sp["t"] / 2
        for a_, b_ in segs:
            if b_ - a_ < 0.01:
                continue
            rect(u - T, a_, u + T, b_, "cut", 0.5, 0.88)
            for d_ in (-T - sp["pi"], T + sp["po"]):
                sh.line(P(u + d_, a_), P(u + d_, b_), "cut", 0.18)
    for r_ in late:                                   # the beams cut, over the walls' ends
        rect(*r_, fill=0.70)
    # rooms crossed: name, the doors / windows on the far wall, the ceiling
    _out_tags = {}                                   # floor → tags already put outside on a leader
    _tag_boxes = []                                  # paper boxes of the room tags put in this section
    for sl in B.room_slabs(E):
        rm, kf = sl["room"], sl["floor"]
        lo, hi = (rm["x"], rm["x"] + rm["w"]) if axis == "x" else (rm["y"], rm["y"] + rm["d"])
        if not (lo < at < hi):
            continue
        a, b = (float(rm["y"]), float(rm["y"]) + float(rm["d"])) if axis == "x" else \
            (float(rm["x"]), float(rm["x"]) + float(rm["w"]))
        z = kf * H
        far = float(hi)
        for el in E["openings"]:
            if el["floor"] != kf:
                continue
            ox_, oy_ = float(el["op"]["x"]), float(el["op"]["y"])
            if abs(C(ox_, oy_) - far) > 0.06 or not (a < U(ox_, oy_) < b):
                continue
            uc = U(ox_, oy_)
            lo_ = z + (el["sill"] if el["type"] == "window" else 0.0)
            from core import wanic_std_sheets as STD
            STD.elev_opening(sh, P, uc, lo_, el, op_code(el, opening_codes(E)))
        zc = B.ceiling_z(E, kf)
        if B.ceiling_on(E, rm, kf) != "none":
            x0r, y0r, x1r, y1r = B.room_inner(E, rm, kf)
            ua, ub = (y0r, y1r) if axis == "x" else (x0r, x1r)
            rect(ua, zc - 0.009, ub, zc, "cut", 0.25)
            # the clear height, floor to ceiling (as the standard)
            ud = ub - 0.35
            zu_ = ceiling_under(E, kf)                      # the board's underside (16 Dec: 3009 → 3000)
            za_, zb_ = P(ud, z), P(ud, zu_)
            sh.line(za_, zb_, "dim", 0.13)
            for q in (za_, zb_):
                sh.line((q[0] - 0.7, q[1] - 0.7), (q[0] + 0.7, q[1] + 0.7), "dim", 0.25)
            # in a narrow room the room's tag (at mid-height) reaches the line: the figure low on it (owner's set
            # 30 Dec, A-10: «2600» across «ห้องน้ำ» and «โถงทางเดิน»)
            fr_ = 0.22 if (ub - ua) < 2.2 else 0.5
            sh.text((za_[0] - 0.8, za_[1] + (zb_[1] - za_[1]) * fr_), mm(zu_ - z), 1.9, "center", "dim", angle=90)
        from core import wanic_std_sheets as STD
        sl_ = next((x for x in E["slabs"] if x["room"] is rm), sl)
        # the tag clear of the doors and windows on the far wall
        busy = []
        for el in E["openings"]:
            if el["floor"] == kf and abs(C(float(el["op"]["x"]), float(el["op"]["y"])) - far) <= 0.06:
                ue = U(float(el["op"]["x"]), float(el["op"]["y"]))
                if a < ue < b:
                    busy.append((ue - el["w"] / 2 - 0.15, ue + el["w"] / 2 + 0.15))
        ut = (a + b) / 2
        stair_here = False
        for e_ in E["stairs"]:
            if e_["floor"] not in (kf, kf - 1):
                continue
            rx = B.stair_layout(e_["st"], s)["rect"]
            cc = [C(q[0], q[1]) for q in rx]
            uu = [U(q[0], q[1]) for q in rx]
            if min(cc) - 0.05 <= at <= max(cc) + 0.05 and min(max(uu), b) - max(min(uu), a) > 0.3:
                stair_here = True
        if stair_here:
            # the stair fills the room: the tag outside, on a leader (as the standard)
            # two rooms the stair fills on one floor (the stair and the hall beside it) — their tags one
            # under the other, never on top of each other (16 Dec: «โถง» «บันได» «ใต้ถุน» in one blot)
            k_out = _out_tags.get(kf, 0)
            _out_tags[kf] = k_out + 1
            tip = P(b - 0.3, z + 1.5 - 0.55 * k_out)
            q = (P(grid_u[-1], 0)[0] + 16, P(0, z + 1.5)[1] - 11.0 * k_out)
            sh.circle(tip, 0.45, "text", 0.18)
            sh.line(tip, (q[0] - 14, q[1]), "text", 0.13)
            STD_ = __import__("core.wanic_std_sheets", fromlist=["x"])
            STD_.room_tag(sh, (q[0], q[1]), E, rm, next((x for x in E["slabs"] if x["room"] is rm), sl),
                          finish_codes(E))
            continue
        if busy:                                   # the middle of the widest free stretch
            free, s0 = [], a + 0.25
            for lo_b, hi_b in sorted(busy) + [(b - 0.25, b)]:
                free.append((lo_b - s0, (s0 + lo_b) / 2))
                s0 = max(s0, hi_b)
            best = max(free)
            ut = best[1] if best[0] >= 2.1 else (a + b) / 2
        # a narrow room (a corridor 1.20 m) has its tag higher, clear of the tags beside it (owner's
        # บ้านญี่ปุ่น 16 Dec: «โถงทางเดิน» showed as «โถงทาง» under the bathroom's tag)
        zt = z + (1.12 if (b - a) < 0.25 * len(str(rm.get("name") or "")) else 0.62)
        # rooms side by side too narrow for their tags (two bathrooms and a hall, 30 Dec DXF review: names cut
        # by the next mask, a ceiling circle on the next room's level) — a tag that would touch one already put
        # steps up, a tag's height at a time, while it stays under the ceiling
        nm_ = str(rm.get("name") or "ห้อง")
        hw_ = max(len(nm_) * 2.8 * 0.56 / 2, 10.0) + 0.3          # the name, or the code row (20 mm)
        zc_ = B.ceiling_z(E, kf)
        def _free(z_try):
            q_ = P(ut, z_try)
            bx = (q_[0] - hw_, q_[1] - 5.2, q_[0] + hw_, q_[1] + 4.2)
            return not any(bx[0] < o[2] and o[0] < bx[2] and bx[1] < o[3] and o[1] < bx[3] for o in _tag_boxes)
        for z_try in (z + 0.66, z + 1.62) if zt > z + 1.0 else (zt, z + 0.66, z + 1.62):
            if abs(P(0, z_try)[1] - P(0, zc_)[1]) >= 5.1 and _free(z_try):     # under the ceiling, either axis way
                zt = z_try
                break
        q_ = P(ut, zt)
        _tag_boxes.append((q_[0] - hw_, q_[1] - 5.2, q_[0] + hw_, q_[1] + 4.2))
        STD.room_tag(sh, q_, E, rm, sl_, finish_codes(E), knockout=True)
    from core import wanic_std_sheets as STD
    STD.section_stairs(sh, E, P, U, C, at, rect)
    # roof: the skin cut, the frame beyond (rafters, ties, posts), the
    # purlins and the wall plates cut
    if L:
        for poly in L["skin"]:                    # the roof beyond the cut, seen
            if sum(C(p[0], p[1]) for p in poly) / len(poly) > at + 0.05:
                sh.poly([P(U(p[0], p[1]), p[2]) for p in poly], "roof", 0.18)
        for poly in L["skin"]:
            seg = _cut_poly(poly, axis, at)
            if seg:
                (ua, za), (ub, zb) = seg
                sh.line(P(ua, za + 0.10), P(ub, zb + 0.10), "roof", 0.7)
                sh.line(P(ua, za), P(ub, zb), "roof", 0.25)
        # the nearest roof truss beyond the cut, seen whole (rafters, tie,
        # king post, struts) — so every member the labels name is drawn
        cs = sorted({round(C(q[0], q[1]), 3) for a_, b_ in (L.get("post") or []) for q in (a_, b_)})
        beyond_c = [c_ for c_ in cs if c_ > at + 0.02] or [c_ for c_ in reversed(cs) if c_ < at - 0.02]
        frame = {}
        if beyond_c and not simple:
            fc = beyond_c[0]
            for key, lay, w_ in (("rafter", "struct", 0.25), ("tie", "struct", 0.25), ("post", "struct", 0.3),
                                 ("strut", "struct", 0.18), ("brace", "struct", 0.18)):
                for a_, b_ in L.get(key) or []:
                    if abs(C(a_[0], a_[1]) - fc) < 0.05 and abs(C(b_[0], b_[1]) - fc) < 0.05:
                        pa, pb = (U(a_[0], a_[1]), a_[2]), (U(b_[0], b_[1]), b_[2])
                        frame.setdefault(key, []).append((pa, pb))
                        sh.line(P(*pa), P(*pb), lay, w_)
        for key in (("rbeam", "plate") if simple else ("tie", "rbeam", "ridge", "plate")):
            for a_, b_ in L.get(key) or []:
                ca, cb = C(a_[0], a_[1]), C(b_[0], b_[1])
                if min(ca, cb) - 1e-6 <= at <= max(ca, cb) + 1e-6 and abs(ca - cb) > 1e-6:
                    u = U(a_[0], a_[1])
                    rect(u - 0.03, a_[2] - 0.15, u + 0.03, a_[2], "struct", 0.25, 0.5)
        for pl in ([] if simple else L.get("purlin") or []):
            a_, b_ = pl["path"][0], pl["path"][-1]
            ca, cb = C(a_[0], a_[1]), C(b_[0], b_[1])
            if min(ca, cb) - 1e-6 <= at <= max(ca, cb) + 1e-6 and abs(ca - cb) > 1e-6:
                u = U(a_[0], a_[1])
                rect(u - 0.022, a_[2], u + 0.022, a_[2] + 0.075, "struct", 0.13)
        for e_ in L.get("eave") or []:
            a_, b_ = e_
            ca, cb = C(a_[0], a_[1]), C(b_[0], b_[1])
            if min(ca, cb) - 1e-6 <= at <= max(ca, cb) + 1e-6:
                u = U(a_[0], a_[1])
                rect(u - 0.0125, a_[2] - 0.20, u + 0.0125, a_[2], "cut", 0.35, 0.6)
    # levels on the left: the standard's ruler
    from core import wanic_std_sheets as STD
    marks = [(gl, "ระดับดินเดิม"), (0.0, "ระดับพื้นชั้น 1")]
    for f in range(1, n):
        marks.append((f * H, f"ระดับพื้นชั้น {f + 1}"))
    marks.append((n * H, "ระดับหลังคานหลังคา"))
    # owner 25 Dec (the permit set): the ceiling of every floor and the room height — กฎกระทรวงฉบับที่ 55
    # ข้อ 22 asks ≥ 2.60 ม. for a room to live in, so the official reads it off the section
    for f in range(n):
        try:
            zc = B.ceiling_z(E, f)
        except Exception:
            continue
        lab = f"ระดับฝ้าเพดาน (ห้องสูง {zc - f * H:.2f} ม.)"
        near = next((i for i, (z_, _t) in enumerate(marks) if abs(z_ - zc) < 0.15), None)
        if near is None:
            marks.append((zc, lab))
        else:
            marks[near] = (marks[near][0], f"{marks[near][1]} = {lab}")
    marks.sort(key=lambda m: m[0])
    if L:
        marks.append((ridge, _top_label(E)))
    STD.level_ruler(sh, P, grid_u[0], ox - lab_mm + 16, marks)
    xr = P(umax - 0.3, 0)[0]
    if L:
        STD.section_roof_labels(sh, E, L, P, [sg for sg in (_cut_poly(q, axis, at) for q in L["skin"]) if sg],
                                frame if "frame" in dir() else {}, xr, simple=simple)
    # under it: the eaves and the axes, the overall, then the bubbles
    _segs = [sg for sg in (_cut_poly(poly, axis, at) for poly in (L or {}).get("skin", [])) if sg]
    ru = [q[0] for sg in _segs for q in sg]
    yb = STD.bottom_chain(sh, P, list(grid_u), zmin + 0.1, min(ru) if ru else grid_u[0],
                          max(ru) if ru else grid_u[-1], y_off=5.0)
    names = [str(i + 1) for i in range(len(xs))] if axis == "y" else \
        [axis_name(i) for i in range(len(ys))]
    for g, nm in zip(grid_u, names):
        q = P(g, 0)[0]
        sh.line((q, yb - 3.5), (q, P(0, gl)[1]), "grid", 0.13, True)
        sh.circle((q, yb - 7.0), 3.0, "grid", 0.25)
        sh.text((q, yb - 8.2), nm, 2.6, "center", "grid")
    # the wall tags beside the cut walls, and the slope at the left eave
    for wl in E["walls"]:
        (x0_, y0_), (x1_, y1_) = wl["p0"], wl["p1"]
        if axis == "x":
            cross = abs(y0_ - y1_) < 1e-6 and min(x0_, x1_) < at < max(x0_, x1_)
        else:
            cross = abs(x0_ - x1_) < 1e-6 and min(y0_, y1_) < at < max(y0_, y1_)
        if cross:
            u = U(x0_, y0_)
            side_ = -1 if u > (grid_u[0] + grid_u[-1]) / 2 else 1
            wall_tag(sh, P(u + side_ * 0.45, wl["floor"] * H + 2.3), wall_type(E, wl), 1.9)   # over the room tags (30 Dec)
    if L and ru:
        segs = [sg for sg in (_cut_poly(poly, axis, at) for poly in L["skin"]) if sg]
        lo_z = min(min(sg[0][1], sg[1][1]) for sg in segs)
        hi_z = max(max(sg[0][1], sg[1][1]) for sg in segs)
        if hi_z - lo_z > 0.3:
            STD.slope_angle(sh, P, min(ru), lo_z, float(s.get("pitch") or 0), 1, k)
            # the eaves' overhangs above the roof (as the standard) and the eave detail tag
            # from the grid line (the column axis), as the roof plan, the elevations and the eave detail
            # give it (10 Dec review: the sections measured from the wall face — 0.55 against 0.60)
            for ue, uw in ((min(ru), grid_u[0]), (max(ru), grid_u[-1])):
                y = P(0, lo_z + 1.0)[1]
                a_, b_ = sorted((P(ue, 0)[0], P(uw, 0)[0]))
                sh.line((a_, y), (b_, y), "dim", 0.13)
                for xq in (a_, b_):
                    sh.line((xq, y - 1.2), (xq, y + 1.2), "dim", 0.13)
                    sh.line((xq - 0.7, y - 0.7), (xq + 0.7, y + 0.7), "dim", 0.25)
                    sh.line((xq, y - 1.2), (xq, P(0, lo_z)[1]), "dim", 0.1, True)
                sh.text(((a_ + b_) / 2, y + 0.9), mm(abs(uw - ue)), 1.9, "center", "dim")
            ref = STD.sheet_ref(sheets, "แบบขยายเชิงชาย")
            if ref:
                q = P(min(ru), lo_z + 1.9)
                STD.detail_ref(sh, (q[0] - 4, q[1] + 3), "R1", ref, "เชิงชาย")
    return sc


def roof_leaders(sh, E, L, P, U, C, axis, at, lx):
    """Name the roof's parts on a section, each with a leader to a label
    column at paper x ``lx`` (as the standard sets do), and mark the
    pitch with its slope symbol."""
    s = E["settings"]
    segs = [sg for sg in (_cut_poly(poly, axis, at) for poly in L["skin"]) if sg]
    segs = [((ua, za), (ub, zb)) for (ua, za), (ub, zb) in segs if abs(ub - ua) > 0.3]
    if not segs:
        return
    # the slope on the right (falling to the right); else the longest
    right = [sg for sg in segs if (sg[1][1] - sg[0][1]) * (sg[1][0] - sg[0][0]) < 0] or segs
    (ua, za), (ub, zb) = max(right, key=lambda sg: max(sg[0][0], sg[1][0]))
    if ua > ub:
        (ua, za), (ub, zb) = (ub, zb), (ua, za)

    def on(t, dz=0.0):
        return P(ua + (ub - ua) * t, za + (zb - za) * t + dz)
    hi = (ua, za) if za > zb else (ub, zb)
    lo = (ub, zb) if za > zb else (ua, za)
    tile = CAT.roof_tile(s)[1]["name"]
    st = lambda k_, d_="": str(s.get(k_) or d_)        # noqa: E731
    items = [(P(hi[0], hi[1] + 0.16), "ครอบสันหลังคา"),
             (on(0.35, 0.10), roof_label(tile, 26)),
             (on(0.50, 0.04), f"แปเหล็ก {st('purlin')}"),
             (on(0.65, -0.05), f"จันทันเหล็ก {st('rafter')}"),
             (P(hi[0], hi[1] - 0.10), f"อกไก่เหล็ก {st('ridge')}")]
    if L.get("post"):
        items.append((P(hi[0], (hi[1] + E["n"] * E["H"]) / 2), f"ดั้งเหล็ก {st('post')}"))
    if s.get("wall_plate", True):
        items.append((P(lo[0] - math.copysign(float(s.get('overhang') or 0.6), lo[0] - hi[0]),
                        E["n"] * E["H"] + 0.05), f"อะเสเหล็ก {st('wallplate')}"))
    items.append((P(lo[0], lo[1] - 0.10), "เชิงชายไม้สังเคราะห์ 1×8\" · ฝ้าชายคา"))
    items.sort(key=lambda it: -it[0][1])
    # keep the labels on the sheet, clear of the title block: a column
    # that ends inside the drawing area, starting above the ridge
    _x0, _y0, x1a, y1a = drawing_area()
    width = max(len(t) for _p, t in items) * 1.9 * 0.55 + 4
    lx = min(lx, x1a - width - 2)
    ytop = min(max(items[0][0][1] + 4, P(hi[0], hi[1])[1] + 4 + 4.2 * (len(items) - 3)),
               y1a - 4)
    for i, (pt, text) in enumerate(items):
        ty = ytop - i * 4.2
        sh.circle(pt, 0.35, "text", 0.18)
        sh.line(pt, (lx - 1, ty + 0.7), "text", 0.13)
        sh.line((lx - 1, ty + 0.7), (lx + 1, ty + 0.7), "text", 0.13)
        sh.text((lx + 1.5, ty), text, 1.9, "left", "text")


def a_section_one(sh, E, L, cut, sheets=None, simple=False):
    """One section on its sheet at 1:100 (the standard sets)."""
    x0, y0, x1, y1 = drawing_area()
    sc = section_detail(sh, E, L, cut, (x0, y0 + 14, x1, y1), sheets, simple)
    from core import wanic_std_sheets as STD
    STD.caption_marks(sh, ((x0 + x1) / 2 - 50, y0 + 10), f"รูปตัด {cut[2]}", f"1:{sc}", "section",
                      (cut[2].split("-")[0], sh.code))
    sh.scale = f"1:{sc}"
    return sc


def a_section_sheet(sh, E, L, k, simple=False):
    """Floor ``k``'s pair of sections, stacked as in the standard sets."""
    x0, y0, x1, y1 = drawing_area()
    cuts = section_cuts(E, k)
    midy = (y0 + y1) / 2
    scales = []
    for i, cut in enumerate(cuts):
        box = (x0, midy + 2, x1, y1) if i == 0 else (x0, y0, x1, midy - 2)
        sc = section_detail(sh, E, L, cut, box, simple=simple)
        scales.append(sc)
        note = f" (ตัดผ่าน{cut[3]})" if i == 0 else ""
        caption(sh, (x0 + 60, box[1] + 8), f"รูปตัด {cut[2]}{note}", f"1:{sc}")
    if len(cuts) == 2:
        sh.line((x0, midy), (x1, midy), "frame", 0.25)
    sh.scale = f"1:{max(scales)}" if scales else "-"
    return max(scales) if scales else 100


def section_marks(sh, v, E, k, sheets=None, ext=2.2):
    """The cut lines of floor ``k``'s sections on its plan, with arrows;
    with ``sheets``: the standard mark (name over the sheet it is on, a
    black triangle pointing the way it looks)."""
    xs, ys = grids(E)
    if not xs:
        return
    for axis, at, name, _t in section_cuts(E, k):
        tag = name.split("-")[0]
        # the marks beyond the grid bubbles (top / left) and the grid ends
        # (bottom / right); the dashed line only across the building — it
        # does not run over the dimension chains and the bubbles
        if axis == "x":
            a, b = v(at, ys[0] - ext), v(at, ys[-1] + ext + 1.2)
            a_in, b_in = v(at, ys[0] - 0.4), v(at, ys[-1] + 0.4)
            arrow = (1.0, 0.0)
        else:
            a, b = v(xs[0] - ext - 1.2, at), v(xs[-1] + ext, at)
            a_in, b_in = v(xs[0] - 0.4, at), v(xs[-1] + 0.4, at)
            arrow = (0.0, 1.0)
        # the cutting-plane line runs right up to both marks (the owner: a
        # professional set — the line reaches the symbol), heavy short ends
        # at the marks, the thin chain across everything between
        dx_, dy_ = b[0] - a[0], b[1] - a[1]
        Ld = math.hypot(dx_, dy_) or 1.0
        ux_, uy_ = dx_ / Ld, dy_ / Ld
        r_ = 3.6                                          # the mark's circle
        a_e = (a[0] + ux_ * r_, a[1] + uy_ * r_)
        b_e = (b[0] - ux_ * r_, b[1] - uy_ * r_)
        sh.line(a_e, b_e, "grid", 0.30, True)
        for q_, sgn in ((a_e, 1.0), (b_e, -1.0)):
            sh.line(q_, (q_[0] + ux_ * sgn * 4.0, q_[1] + uy_ * sgn * 4.0), "text", 0.6)
        _ = (a_in, b_in)
        if sheets is not None:
            from core import wanic_std_sheets as STD
            ref = STD.sheet_ref([s_ for s_ in sheets if f"รูปตัด {name}" in s_.title], "")
            for q in (a, b):
                STD.section_mark(sh, q, tag, ref, arrow)
            continue
        for q, q_in in ((a, a_in), (b, b_in)):
            # a short heavy stub from the mark toward the plan
            dx, dy = q_in[0] - q[0], q_in[1] - q[1]
            L = math.hypot(dx, dy) or 1.0
            sh.line((q[0] + dx / L * 3.2, q[1] + dy / L * 3.2),
                    (q[0] + dx / L * 5.0, q[1] + dy / L * 5.0), "text", 0.5)
        for q in (a, b):
            sh.line(q, (q[0] + arrow[0] * 6, q[1] + arrow[1] * 6), "text", 0.5)
            sh.poly([(q[0] + arrow[0] * 6, q[1] + arrow[1] * 6),
                     (q[0] + arrow[0] * 3.5 + arrow[1] * 1.5, q[1] + arrow[1] * 3.5 + arrow[0] * 1.5),
                     (q[0] + arrow[0] * 3.5 - arrow[1] * 1.5, q[1] + arrow[1] * 3.5 - arrow[0] * 1.5)],
                    "text", 0.35)
            sh.circle(q, 3.2, "text", 0.35)
            sh.text((q[0], q[1] - 1.2), tag, 2.8, "center", "text", True)


def a_schedules(sh, E, codes, fcodes):
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0, y1 - 5), "ตารางประตู-หน้าต่าง", 4.0, "left", "text", True)
    count: dict = {}
    for o in E["openings"]:
        c = op_code(o, codes)
        count[c] = count.get(c, 0) + 1
    x = x0
    y = y1 - 12
    for key, code in sorted(codes.items(), key=lambda t: (t[1][0] != "ป",
                                                          int(t[1][1:]))):
        style, w, h, sill = key
        spec = CAT.OPENING_TYPES.get(style) or CAT.OPENING_TYPES[
            "D1" if code.startswith("ป") else "W1"]
        k = 1000.0 / 50
        bw, bh = w * k, h * k
        if x + max(bw, 40) > x1:
            x, y = x0, y - 86
        base = y - 52
        sh.rect(x, base, x + bw, base + bh, "door" if code.startswith("ป")
                else "window", 0.35)
        leaves = max(1, int(spec.get("leaves") or 1))
        for i in range(1, leaves):
            sh.line((x + bw * i / leaves, base), (x + bw * i / leaves,
                                                  base + bh), "window", 0.18)
        if spec.get("glass"):
            sh.rect(x + 2, base + bh * 0.2, x + bw - 2, base + bh - 2,
                    "window", 0.13)
        sh.text((x + bw / 2, base + bh + 3), code, 3.2, "center", "text", True)
        fit(sh, (x, base - 4), spec["name"], 2.0, 28)
        sh.text((x, base - 7.5), f"ขนาด {w:.2f}×{h:.2f} ม."
                + (f" ขอบล่าง {sill:.2f}" if sill else ""), 2.0)
        sh.text((x, base - 11), f"จำนวน {count.get(code, 0)} ชุด", 2.0)
        # the plan symbol of this type, above its elevation, as the standard sets show it
        sample = next((o for o in E["openings"] if op_code(o, codes) == code), None)
        if sample is not None:                       # under its text, at 1:100
            opening_sample(sh, (x + max(bw, 20) / 2, base - 24), sample["op"], w, 100)
        x += max(bw, 40) + 10
    # finish schedule
    rows = [(c, d) for _k, (c, d) in sorted(fcodes.items(),
                                            key=lambda t: t[1][0])]
    rows.append(("ฝ1", "ฝ้าเพดานยิปซัมบอร์ด 9 มม. โครงคร่าวเหล็กชุบสังกะสี ฉาบรอยต่อเรียบ ทาสี"))
    yy = min(y - 75, y0 + 70)
    sh.text((x0, yy + 6), "ตารางวัสดุตกแต่ง (พื้น/ฝ้า)", 3.6, "left", "text",
            True)
    table(sh, x0, yy, [("รหัส", 18, "center"), ("รายละเอียด", 162, "left")],
          rows)
    # beside the finish table, never below the paper's drawing area
    opening_legend(sh, x0 + 186, max(yy + 6, y0 + 3 * 17.0 + 16))
    caption(sh, ((x0 + x1) / 2, y0 + 4), "ตารางประตู-หน้าต่าง / วัสดุตกแต่ง",
            "1:50")


def opening_sample(sh, centre, op, width, scale=50, t=0.15, word=True):
    """One opening's plan symbol on a short piece of wall (a room below it,
    so «เข้า» opens down the sheet and «ออก» up)."""
    from core import wanic_opening_sym as OS
    room = [{"x": -2.0, "y": -2.0, "w": 4.0, "d": 2.0}]
    op = dict(op, x=0.0, y=0.0)
    v = View(sh, scale, (0.0, 0.0), centre)
    half = width / 2 + 0.25
    for off in (-t / 2, t / 2):
        for a, b in ((-half - 0.3, -width / 2), (width / 2, half + 0.3)):
            sh.line(v(a, off), v(b, off), "wall", 0.35)
    for c in (-width / 2, width / 2):
        sh.line(v(c, -t / 2), v(c, t / 2), "wall", 0.35)
    el = {"op": op}
    wall = {"p0": (-half - 0.3, 0.0), "p1": (half + 0.3, 0.0)}
    _symbol(sh, v, el, wall, room, t, width, "door" if op.get("type") != "window" else "window")
    sym = OS.symbol(op, wall["p0"], wall["p1"], room, t, width)
    if word and sym["kind"] == "swing" and op.get("type") != "window":
        word = "เปิดเข้า" if sym["inward"] else "เปิดออก"
        sh.text((centre[0] + v.len(width / 2) + 1.5, centre[1] + 2.2), word, 1.8)


def opening_legend(sh, x, y):
    """สัญลักษณ์ประตู-หน้าต่างในแปลน: every kind of leaf drawn as the plans
    draw it, with what it means (เปิดเข้า / เปิดออก, บานเลื่อน, กระทุ้ง …)."""
    from core import wanic_opening_sym as OS
    sh.text((x, y + 4), "สัญลักษณ์ประตู-หน้าต่างในแปลน", 3.0, "left", "text", True)
    cw, chh = 46.0, 17.0                              # a 3 × 3 grid of samples
    for i, (code, swing, text) in enumerate(OS.LEGEND):
        spec = CAT.OPENING_TYPES[code]
        op = {"type": spec["kind"], "style": code, "swing": swing, "hinge": "left"}
        cx, cy = x + (i % 3) * cw, y - 6 - (i // 3) * chh
        opening_sample(sh, (cx + 10, cy - 9), op, 0.9 if spec["kind"] == "door" else 1.2, 150, word=False)
        sh.text((cx + 22, cy - 9.8), text, 1.7)
        sh.rect(cx, cy - chh, cx + cw - 1, cy, "text", 0.1)
    sh.text((x, y - 6 - 3 * chh - 4), "ฝั่งล่างของผนัง = ภายในห้อง/อาคาร, เส้นโค้ง = แนวบานเปิด, "
            "ลูกศร = ทิศบานเลื่อน, เส้นประ = บานกระทุ้งออก", 1.6)


def a_bathrooms(sh, E):
    x0, y0, x1, y1 = drawing_area()
    baths = [(sl["floor"], sl["room"]) for sl in E["slabs"]
             if (sl["room"].get("name") or "").startswith("ห้องน้ำ")]
    if not baths:
        return False
    x = x0 + 10
    y_top = y1 - 10
    t = float(E["settings"].get("wall_t") or 0.1)
    for i, (k, rm) in enumerate(baths[:4]):
        sc = 50 if rm["w"] <= 3.5 and rm["d"] <= 3.5 else 75
        kk = 1000.0 / sc
        if x + rm["w"] * kk > x1:
            x, y_top = x0 + 10, y_top - 120
        v = View(sh, sc, (rm["x"], rm["y"]), (x, y_top - rm["d"] * kk - 10))
        pts = B.room_corners(rm)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            sh.line(v(*a), v(*b), "wall", 0.5)
        inner = [(pts[0][0] + t / 2, pts[0][1] + t / 2),
                 (pts[1][0] - t / 2, pts[1][1] + t / 2),
                 (pts[2][0] - t / 2, pts[2][1] - t / 2),
                 (pts[3][0] + t / 2, pts[3][1] - t / 2)]
        sh.poly([v(*p) for p in inner], "wall", 0.25)
        draw_fixtures(sh, v, {"fixtures": [f for f in E["fixtures"]
                                           if f["floor"] == k and
                                           _inside(f["fx"], rm)]}, k)
        if not any(f["floor"] == k and _inside(f["fx"], rm) and f["fx"].get("type") == "FD"
                   for f in E["fixtures"]):
            fd = v(rm["x"] + rm["w"] * 0.7, rm["y"] + rm["d"] * 0.3)
            sh.rect(fd[0] - 1.5, fd[1] - 1.5, fd[0] + 1.5, fd[1] + 1.5, "pipe",
                    0.25)
            sh.text((fd[0] + 2.5, fd[1] - 0.8), "FD", 2.0, "left", "pipe")
        dim_chain(sh, v, [rm["x"], rm["x"] + rm["w"]], rm["y"] - 0.35, "x")
        dim_chain(sh, v, [rm["y"], rm["y"] + rm["d"]], rm["x"] - 0.35, "y")
        f = CAT.finish_of(rm)
        sh.text((x, y_top - rm["d"] * kk - 10 - 0.35 * kk - 9),
                f"{rm.get('name')} (ชั้น {k + 1}) 1:{sc} · ผนังกรุกระเบื้องสูง "
                f"{f['tile_h']:.2f} ม. · พื้นต่ำกว่าห้องข้างเคียง 0.05 ม.", 2.2)
        x += rm["w"] * kk + 30
    caption(sh, ((x0 + x1) / 2, y0 + 4), "แบบขยายห้องน้ำ", "1:50")
    return True


def _inside(fx, rm):
    return rm["x"] - 1e-6 <= float(fx["x"]) <= rm["x"] + rm["w"] + 1e-6 and \
        rm["y"] - 1e-6 <= float(fx["y"]) <= rm["y"] + rm["d"] + 1e-6


# ---------------------------------------------------------------------------
# S — structure
# ---------------------------------------------------------------------------

def s_notes(E):
    from core import wanic_rc as R
    lib = E["lib"]
    piles = [m for m, sp in lib.items() if sp.get("kind") == "footing" and
             int(sp.get("piles") or 0)]
    lines = [
        "ให้ใช้มาตรฐานกรมโยธาธิการและผังเมือง มยผ. 1101–1106 และมาตรฐาน วสท. "
        + ("(วสท. 011008 อาคารคอนกรีตเสริมเหล็กโดยวิธีกำลัง)" if method_of(E) == "SDM" else
           "(ออกแบบโดยวิธีหน่วยแรงใช้งาน WSD ตามประกาศกระทรวงมหาดไทย พ.ศ. 2567)") + " เป็นรายการประกอบแบบทั่วไป",
        "1. คอนกรีต: หากไม่ระบุเป็นอย่างอื่น ใช้กำลังอัดประลัยทรงกระบอกอายุ 28 วัน "
        f"ไม่น้อยกว่า {fc_of(E):,.0f} กก./ตร.ซม. (ลูกบาศก์ {cube_of(fc_of(E)):,.0f} กก./ตร.ซม.) "
        "ตามค่า fc′ ที่ใช้ในรายการคำนวณ",
        "2. เหล็กเสริม: Ø6, Ø9 มม. ใช้เหล็กกลม SR24 (fy ไม่น้อยกว่า 2,400 กก./ตร.ซม.) ตั้งแต่ "
        "Ø12 มม. ขึ้นไปใช้เหล็กข้ออ้อย SD40 (fy ไม่น้อยกว่า 4,000 กก./ตร.ซม.)",
        f"3. ระยะหุ้มคอนกรีต: ฐานราก 7.5 ซม. ตอม่อ {stump_cover_text(E)} เสา {col_cover_text(E)} คาน 3.0 ซม. "
        "คานภายนอกและคานคอดิน 4.0 ซม. (เหล็ก > 16 มม. 5.0 ซม.) พื้นภายใน 2.0 ซม. พื้นภายนอกและพื้นวางบนดิน 4.0 ซม. "
        "(มยผ. 1101-64 ตาราง 13)",
        f"4. ระยะทาบเหล็ก: {R.lap_text()} เหล็กกลมงอขอ",
        "   4.1 " + R.bend_text(),
        "5. ฐานราก มีคุณสมบัติดังนี้",
        "   5.1 " + ("ฐานรากเสาเข็ม (" + ", ".join(piles) + ") ความยาวเสาเข็มให้ตรวจสอบตามสภาพชั้นดิน "
                     "และทดสอบการรับน้ำหนักตามที่วิศวกรกำหนด" if piles else
                     "ฐานรากแผ่ ใช้ในกรณีที่ดินรับน้ำหนักบรรทุกปลอดภัยได้ไม่น้อยกว่า "
                     f"{soil_of(E):g} ตัน/ตร.ม. (ค่าที่ใช้ในรายการคำนวณ)"),
        "   5.2 หากดินรับน้ำหนักได้น้อยกว่าที่กำหนด ให้เปลี่ยนเป็นฐานรากเสาเข็มตามการคำนวณของวิศวกร",
        "   5.3 ชนิดฐานรากในอาคารเดียวกันให้ใช้ชนิดเดียว",
        "6. เหล็กรูปพรรณโครงหลังคา: fy ไม่น้อยกว่า 2,400 กก./ตร.ซม. เชื่อมไฟฟ้าตลอดแนวสัมผัส "
        "ทาสีกันสนิม 2 ชั้นก่อนทาสีจริง",
        "7. ส่วนที่สัมผัสดินหรือน้ำ (พื้นห้องน้ำ ดาดฟ้า ถังเก็บน้ำ) ให้ผสมน้ำยากันซึม",
        "8. ถอดแบบหล่อ: ข้างคาน/เสา ไม่น้อยกว่า 2 วัน ท้องคาน/ท้องพื้น ไม่น้อยกว่า 14 วัน (หรือเมื่อ"
        "คอนกรีตได้กำลัง 70%) บ่มคอนกรีตต่อเนื่องอย่างน้อย 7 วัน",
        "9. ขนาดชิ้นส่วนและเหล็กเสริมในแบบนี้มาจากคลังชิ้นส่วนของโปรแกรม วิศวกรผู้ออกแบบ"
        "ต้องคำนวณ ตรวจสอบ และลงนามรับรองก่อนนำไปใช้ขออนุญาตหรือก่อสร้าง",
    ]
    lines += qc_notes(E)
    return lines


def method_of(E) -> str:
    """"WSD" or "SDM": the method the calculation designed with."""
    from core import wanic_calc as C
    try:
        return str(C.basis(E.get("_data") or {}).get("method") or "WSD")
    except Exception:                                            # noqa: BLE001
        return "WSD"


def fc_of(E) -> float:
    """fc′ (cylinder, ksc) the calculation designed with — the note says the same value (review 15 Dec:
    the note said cylinder 210 while the calculation used 240)."""
    from core import wanic_calc as C
    try:
        return float(C.basis(E.get("_data") or {}).get("fc") or 240.0)
    except Exception:                                            # noqa: BLE001
        return 240.0


#: the cube strength sold for a cylinder strength (the ready-mix grades, กรมการค้าภายใน price codes)
CUBE_OF = ((140, 180), (180, 210), (210, 240), (240, 280), (250, 300), (280, 320), (300, 350), (350, 400))


def cube_of(fc: float) -> float:
    """The smallest ready-mix cube grade whose cylinder strength is at least ``fc``."""
    for cyl, cube in CUBE_OF:
        if cyl >= fc - 1e-6:
            return float(cube)
    return round(fc / 0.85 / 10) * 10.0


def soil_of(E) -> float:
    """The allowable soil pressure (t/m²) the calculation designed the footings for — the note on the
    drawings says the same value (9 Dec: it said 10 while the calculation used the 5 entered)."""
    from core import wanic_calc as C
    try:
        return float(C.basis(E.get("_data") or {}).get("soil") or 10.0)
    except Exception:                                            # noqa: BLE001
        return 5.0


def qc_notes(E) -> list:
    """The note the law asks for when the calculation takes the higher values (owner, 9 Dec «แก้ทั้ง 2 ข้อ»):
    φ of กฎกระทรวง 2566 ข้อ 8 (SDM) and, by WSD, an allowable concrete stress over 65 ksc
    (ประกาศ มท. 2567 ข้อ (4)(ข)) — the drawings must state a quality-controlled construction and a mix
    design certified by its engineer; with «qc» off the calculation keeps the lower values and no note."""
    from core import wanic_calc as C
    data = E.get("_data") or {}
    try:
        b_ = C.basis(data)
    except Exception:                                            # noqa: BLE001
        return []
    if not b_.get("qc", True):
        return []
    # plain Thai/ASCII only: the DXF is written in the Thai code page (no φ, no ′)
    why = ("ค่าตัวคูณลดกำลังชุดสูง 0.90/0.85/0.70 (กฎกระทรวง 2566 ข้อ 8)" if b_.get("method") == "SDM" else
           f"หน่วยแรงอัดคอนกรีต {C.WSD_FC_RATIO:g} fc' = {C.wsd_fc(float(b_['fc'])):,.0f} กก./ตร.ซม."
           + (" เกิน 65 กก./ตร.ซม. (ประกาศ มท. 2567)" if C.wsd_fc(float(b_["fc"])) > C.WSD_FC_CAP else
              " (ประกาศ มท. 2567)"))
    return ["10. การก่อสร้างนี้มีมาตรฐานงานก่อสร้างและการควบคุมคุณภาพวัสดุเป็นอย่างดี ผู้ควบคุมงานต้องจัดให้มี"
            "เอกสารแสดงรายการคำนวณส่วนผสมคอนกรีตที่รับรองโดยวิศวกรผู้ออกแบบส่วนผสม และทดสอบกำลังอัด"
            f"คอนกรีตตาม มยผ. 1101 — การคำนวณใช้{why} ตามเงื่อนไขนี้"]


def s_index(sh, sheets, E):
    """S-01 as the original: the ruled S sheet list on the left (to the
    bottom), «รายการประกอบแบบ» on the right with numbered sub-items."""
    from core import wanic_std_sheets as STD
    x0, y0, x1, y1 = drawing_area()
    w1 = 118.0
    tops, xs = STD._panel(sh, x0 + 6, y0 + 4, y1 - 4, w1, "รายการแบบโครงสร้าง (S)",
                          [("เลขที่", 20.0), ("แบบแสดง", w1 - 20.0)])
    for top, s_ in zip(tops, [s_ for s_ in sheets if s_.group == "S"]):
        sh.text((xs[0] + 10, top - STD.ROW + 2.0), s_.code, 2.2, "center")
        sh.text((xs[1] + 2, top - STD.ROW + 2.0), _wrap(s_.title, 56)[0], 2.2)
    xr = x0 + 6 + w1 + 10
    sh.text((xr, y1 - 10), "รายการประกอบแบบ", 3.4, "left", "text", True)
    sh.line((xr, y1 - 11.3), (xr + 32, y1 - 11.3), "text", 0.35)
    y = y1 - 18
    n = int((x1 - xr - 4) / 1.6)
    for ln in s_notes(E):
        first = True
        sub = 6 if ln.startswith("   ") else 0
        ln = ln.strip()
        for part in _wrap(ln, n - sub // 2):
            ind = sub + (0 if first else 5)
            sh.text((xr + ind, y), part, 2.3)
            y -= 4.0
            first = False
        y -= 1.2
    if y - 8 - 52 >= y0 + 2:                      # room under the notes (A3 always; A4 may not)
        bar_table(sh, xr, y - 8)


def bar_rows():
    """The standard bend and lap of each bar size (มยผ. 1103-52 ข้อ 5.3.4, the lap of ``R.lap_length``) —
    the table the engineer's sets carry on S-01 (ไม้ขาว/A01 S-01): [(bar, lap, 90°, 180°, stirrup 135°)]."""
    from core import wanic_rc as R
    out = []
    for txt in ("RB6", "RB9", "DB12", "DB16", "DB20", "DB25"):
        b = R.parse_bar(txt)
        st = (f"{max(6 * b.d, 75):.0f} มม." if b.d <= 16 else "-")
        h180 = f"{R.hook_180(b) * 1000:.0f} มม." if b.kind == "RB" else "-"
        out.append((txt, f"{R.lap_length(b):.2f} ม.", f"{R.hook_90(b) * 1000:.0f} มม.", h180, st))
    return out


def bar_table(sh, x, ytop):
    """S-01: «ระยะทาบและการงอขอเหล็กมาตรฐาน» under the notes (A01 S-01)."""
    from core import wanic_rc as R
    sh.text((x, ytop + 2.5), "ระยะทาบและการงอขอเหล็กมาตรฐาน (มยผ. 1103-52)", 2.8, "left", "text", True)
    yb = table(sh, x, ytop, [("ขนาด", 18.0, "center"), ("ระยะทาบ", 24.0, "center"), ("งอฉาก 90° (12d)", 32.0, "center"),
                             ("งอขอ 180° (4d ≥ 60)", 34.0, "center"), ("ปลอกงอ 135° (6d ≥ 75)", 38.0, "center")],
               bar_rows(), h=2.2, row_h=6.0, head_h=7.0)
    sh.text((x, yb - 4), f"ทาบ {R.lap_short()} · ปลอกงอขอ 135° ทั้งสองปลาย โอบเหล็กมุม", 2.1)


def s_foundation(sh, E):
    """แปลนฐานราก as the original: dash-dot axes with two chains, every
    footing with «(F w×l),C» over it, the column crossed in its middle."""
    from core import wanic_std_sheets as STD
    v, sc = plan_view(sh, E, pad=5.0)
    draw_grid(sh, v, E, ext=3.7, at=(2.2, 2.9))
    lib = E["lib"]
    # the footings' boxes on the sheet first: every label is placed clear of them and of the labels
    # already written (10 Dec review: «(F1 …),C1» of close footings ran over each other)
    boxes = []
    for ft in E["footings"]:
        spec = lib.get(ft["mark"], {})
        w, l_ = float(spec.get("w", 1)), float(spec.get("l", spec.get("w", 1)))
        a_, c_ = v(ft["x"] - w / 2, ft["y"] - l_ / 2), v(ft["x"] + w / 2, ft["y"] + l_ / 2)
        boxes.append((min(a_[0], c_[0]), min(a_[1], c_[1]), max(a_[0], c_[0]), max(a_[1], c_[1])))
    taken = list(boxes)

    def free(bx_):
        return not any(bx_[0] < t[2] and t[0] < bx_[2] and bx_[1] < t[3] and t[1] < bx_[3] for t in taken)

    def place(fb, texts, hgt=2.0):
        """The first spot round the footing box ``fb`` where one of ``texts`` (longest first) fits."""
        cx, cy = (fb[0] + fb[2]) / 2, (fb[1] + fb[3]) / 2

        def spots(k):
            g = 1.0 + (k - 1) * (hgt + 1.2)                  # the ring of spots, farther out each time
            return ((cx, fb[3] + g, "center"), (cx, fb[1] - g - hgt, "center"),
                    (fb[2] + g, cy - hgt / 2, "left"), (fb[0] - g, cy - hgt / 2, "right"),
                    (fb[2] + g, fb[3] + g, "left"), (fb[0] - g, fb[3] + g, "right"),       # review 29 Dec: the
                    (fb[2] + g, fb[1] - g - hgt, "left"), (fb[0] - g, fb[1] - g - hgt, "right"))  # corners too

        def box_of(x, y, al, tw):
            xa = x - tw / 2 if al == "center" else (x if al == "left" else x - tw)
            return (xa, y - 0.3, xa + tw, y + hgt * 1.1)
        for k in (1, 2, 3):
            for txt in texts:
                tw = len(txt) * hgt * 0.66 + 1.0              # the font runs a little wider than 0.56 h
                for (x, y, al) in spots(k):
                    bx_ = box_of(x, y, al, tw)
                    if free(bx_):
                        taken.append(bx_)
                        return (x, y), txt, al
        # nowhere clear (review 29 Dec «ป้ายฐานรากซ้อนกัน»): the shortest text where it overlaps the least
        txt = texts[-1]
        tw = len(txt) * hgt * 0.66 + 1.0

        def overlap(bx_):
            return sum(max(0.0, min(bx_[2], t[2]) - max(bx_[0], t[0])) * max(0.0, min(bx_[3], t[3]) - max(bx_[1], t[1]))
                       for t in taken)
        best = min((sp for k in (1, 2, 3) for sp in spots(k)), key=lambda sp: overlap(box_of(sp[0], sp[1], sp[2], tw)))
        taken.append(box_of(best[0], best[1], best[2], tw))
        return (best[0], best[1]), txt, best[2]
    for ft, fb in zip(E["footings"], boxes):
        spec = lib.get(ft["mark"], {})
        w, l_ = float(spec.get("w", 1)), float(spec.get("l", spec.get("w", 1)))
        sh.rect(*v(ft["x"] - w / 2, ft["y"] - l_ / 2),
                *v(ft["x"] + w / 2, ft["y"] + l_ / 2), "struct", 0.4)
        col = "C1"
        for (nx, ny) in ft.get("nodes") or [(ft["x"], ft["y"])]:    # a combined footing: both columns
            st_mark = next((s["mark"] for s in E["stumps"] if abs(s["x"] - nx) < 1e-6 and abs(s["y"] - ny) < 1e-6),
                           "PC1")
            col = next((c["mark"] for c in E["columns"] if c["floor"] == 0 and abs(c["x"] - nx) < 1e-6
                        and abs(c["y"] - ny) < 1e-6), "C1")
            b = float(lib.get(st_mark, {}).get("b", 0.2))
            a_, c_ = v(nx - b / 2, ny - b / 2), v(nx + b / 2, ny + b / 2)
            sh.rect(*a_, *c_, "column", 0.35)                       # the column crossed (the original)
            sh.line(a_, c_, "column", 0.2)
            sh.line((a_[0], c_[1]), (c_[0], a_[1]), "column", 0.2)
        for px, py in B.pile_points(spec, ft["x"], ft["y"]):
            sh.circle(v(px, py), v.len(float(spec.get("pile_b", 0.18)) / 2),
                      "struct", 0.18)
        pos, txt, al = place(fb, [f"({ft['mark']} {w:.2f}x{l_:.2f}),{col}", f"{ft['mark']},{col}", ft["mark"]])
        tw = len(txt) * 2.0 * 0.56 + 0.8                           # a white patch: no grid line through it
        tx0 = pos[0] - tw / 2 if al == "center" else (pos[0] - 0.4 if al == "left" else pos[0] - tw + 0.4)
        sh.fill([(tx0, pos[1] - 0.7), (tx0 + tw, pos[1] - 0.7), (tx0 + tw, pos[1] + 2.1), (tx0, pos[1] + 2.1)],
                "mask", 0.0)
        sh.text(pos, txt, 2.0, al, "struct")
    x0, y0, x1, y1 = drawing_area()
    STD.caption_marks(sh, ((x0 + x1) / 2 - 50, y0 + 14), "แปลนฐานราก", f"1:{sc}", None, None, 100.0)


def span_arrow(sh, v, rm, c):
    """A one-way slab (short/long < 0.5, as the calculation takes it) gets the span arrow across its short
    side beside the tag, both heads on the supporting beams' side (A01 S-05…S-07: «SP1 ←→»); a two-way
    slab keeps the diagonal only."""
    w, d = float(rm["w"]), float(rm["d"])
    if min(w, d) <= 0 or min(w, d) / max(w, d) >= 0.5:
        return False
    a = v(rm["x"], rm["y"])
    b = v(rm["x"] + rm["w"], rm["y"] + rm["d"])
    along_x = w < d                                    # the span runs across the short side
    half = (abs(b[0] - a[0]) if along_x else abs(b[1] - a[1])) * 0.35
    off = 6.5
    if along_x:
        p0, p1 = (c[0] - half, c[1] - off), (c[0] + half, c[1] - off)
        heads = [(p0, (1, 0)), (p1, (-1, 0))]
    else:
        p0, p1 = (c[0] + off, c[1] - half), (c[0] + off, c[1] + half)
        heads = [(p0, (0, 1)), (p1, (0, -1))]
    sh.line(p0, p1, "struct", 0.25)
    for (px, py), (ux, uy) in heads:
        for sgn in (1, -1):
            sh.line((px, py), (px + 1.8 * ux - 0.8 * sgn * uy, py + 1.8 * uy + 0.8 * sgn * ux), "struct", 0.25)
    return True


def s_beams(sh, E, lvl):
    """แปลนคาน as the standard set: the beams as solid double lines, each with
    its mark (the level only where it differs from the sheet's), hollow
    columns, the slabs with a diagonal and their tag, openings crossed
    («ช่องบันได», «โล่ง» under the roof)."""
    from collections import Counter
    v, sc = plan_view(sh, E, pad=5.0)
    draw_grid(sh, v, E, ext=3.7, at=(2.2, 2.9))
    lib = E["lib"]
    beams = [b for b in E["beams"] if b["level"] == lvl]
    zs = Counter(round(float(b.get("z", 0.0)), 2) for b in beams)
    z0 = zs.most_common(1)[0][0] if zs else lvl * E["H"]
    labels = []                                                  # the beams' names (sheet boxes)
    inner_ = []                                                  # the beams' strips (sheet boxes)
    for bm in beams:
        b = float(lib.get(bm["mark"], {}).get("b", 0.2))
        (x0, y0), (x1, y1) = bm["p0"], bm["p1"]
        L = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        for sg in (-1, 1):
            sh.line(v(x0 + nx * b / 2 * sg, y0 + ny * b / 2 * sg),
                    v(x1 + nx * b / 2 * sg, y1 + ny * b / 2 * sg), "struct", 0.3)
        z = round(float(bm.get("z", 0.0)), 2)
        lab = bm["mark"] if abs(z - z0) < 0.005 else f"{bm['mark']}{z:+.2f}"
        vert = abs(x1 - x0) < 1e-6
        off = b / 2 + 0.06 + (0.0 if vert else 0.0)
        m = v((x0 + x1) / 2 + nx * off, (y0 + y1) / 2 + ny * off)
        m = (m[0] - 1.0, m[1]) if vert else (m[0], m[1] + 0.8)
        sh.text(m, lab, 2.5, "center", "struct", False, 90 if vert else 0)
        pa_, pb_ = v(x0, y0), v(x1, y1)                          # the beam itself, when it runs inside a panel
        hb_ = v.len(b) / 2 if hasattr(v, "len") else 1.0
        if vert or abs(y1 - y0) < 1e-6:
            inner_.append((min(pa_[0], pb_[0]) - hb_, min(pa_[1], pb_[1]) - hb_,
                           max(pa_[0], pb_[0]) + hb_, max(pa_[1], pb_[1]) + hb_))
        hw_ = 0.33 * 2.5 * len(lab) + 0.6                       # the name's box, for the slab tags below
        labels.append((m[0] - 2.9, m[1] - hw_, m[0] + 0.6, m[1] + hw_) if vert else
                      (m[0] - hw_, m[1] - 0.6, m[0] + hw_, m[1] + 2.9))
    H_ = E["H"]
    # คานรับบันได SB1 (under the first step) / SB2 (the landing's edge, its level
    # written) and the posts under SB2 — the stairs that start on this floor
    for st in (x for x in E["stairs"] if x["floor"] == lvl and lvl < E["n"]):
        zf = lvl * H_
        for sb in B.stair_beams(st["st"], E["settings"], zf, B.stair_cols(E, lvl)):
            (x0, y0, zb), (x1, y1, _z) = sb["p0"], sb["p1"]
            L = math.hypot(x1 - x0, y1 - y0) or 1
            nx, ny = -(y1 - y0) / L, (x1 - x0) / L
            for sg in (-1, 1):
                sh.line(v(x0 + nx * sb["b"] / 2 * sg, y0 + ny * sb["b"] / 2 * sg),
                        v(x1 + nx * sb["b"] / 2 * sg, y1 + ny * sb["b"] / 2 * sg), "struct", 0.25, dash=True)
            vert = abs(x1 - x0) < 1e-6
            m = v((x0 + x1) / 2 + nx * (sb["b"] / 2 + 0.06), (y0 + y1) / 2 + ny * (sb["b"] / 2 + 0.06))
            m = (m[0] - 1.0, m[1]) if vert else (m[0], m[1] + 0.8)
            # on a floor beam's line (the landing's beam over GB1): its name on the other side of the line,
            # never on the beam's (review 23 Dec, S-03 «SB2+1.50» over «GB1»)
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            for bm in beams:
                (bx0, by0), (bx1, by1) = bm["p0"], bm["p1"]
                if vert != (abs(bx1 - bx0) < 1e-6):
                    continue
                on = (abs(bx0 - mx) < 0.05 and min(by0, by1) - 0.05 <= my <= max(by0, by1) + 0.05) if vert else \
                    (abs(by0 - my) < 0.05 and min(bx0, bx1) - 0.05 <= mx <= max(bx0, bx1) + 0.05)
                if not on:
                    continue
                bb = float(lib.get(bm["mark"], {}).get("b", 0.2))
                Lb = math.hypot(bx1 - bx0, by1 - by0) or 1
                bnx, bny = -(by1 - by0) / Lb, (bx1 - bx0) / Lb
                lp = v(mx, my)
                gm = v(mx + bnx * (bb / 2 + 0.06), my + bny * (bb / 2 + 0.06))
                if vert:
                    m = (lp[0] - (gm[0] - 1.0 - lp[0]), m[1])
                else:
                    gy = gm[1] + 0.8
                    m = (m[0], lp[1] - (gy - lp[1]) - 2.2 if gy > lp[1] else lp[1] + (lp[1] - gy) + 0.6)
                break
            lab = sb["mark"] + (f"{zb - zf:+.2f}" if abs(zb - zf) > 0.005 else "")
            if vert:
                sh.text(m, lab, 2.2, "center", "struct", False, 90)
            else:
                masked_text(sh, m, lab, 2.2)
            hw_ = 0.33 * 2.2 * len(lab) + 0.6
            labels.append((m[0] - 2.6, m[1] - hw_, m[0] + 0.6, m[1] + hw_) if vert else
                          (m[0] - hw_, m[1] - 0.6, m[0] + hw_, m[1] + 2.6))
        for c in B.stair_posts(st["st"], E["settings"], zf, B.stair_cols(E, lvl)):
            q0, q1 = v(c["p0"][0] - c["b"] / 2, c["p0"][1] - c["b"] / 2), v(c["p0"][0] + c["b"] / 2, c["p0"][1] + c["b"] / 2)
            sh.rect(*q0, *q1, "column", 0.35)
    draw_free(sh, v, E, lvl * H_ - H_ / 2 if lvl else -9.0, lvl * H_ + H_ / 2, ("beams", "columns"))
    cols = [c for c in E["columns"] if c["floor"] == min(lvl, E["n"] - 1)] \
        if lvl < E["n"] else [c for c in E["columns"] if c["floor"] == E["n"] - 1]
    below = {(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"] if c["floor"] == lvl - 1}
    for c in cols:
        b = float(lib.get(c["mark"], {}).get("b", 0.2))
        sh.rect(*v(c["x"] - b / 2, c["y"] - b / 2), *v(c["x"] + b / 2, c["y"] + b / 2), "column", 0.45)
        if 0 < lvl < E["n"] and (round(c["x"], 3), round(c["y"], 3)) not in below:
            p = v(c["x"] + b / 2, c["y"] - b / 2)                # a post starting on a beam (CX)
            sh.text((p[0] + 0.8, p[1] - 3), c["mark"], 2.4, "left", "struct")
    holes = B.holes_by_floor(E).get(lvl, []) if lvl < E["n"] else []

    def crossed(x0, y0, x1, y1, word):
        sh.line(v(x0, y0), v(x1, y1), "struct", 0.15)
        sh.line(v(x0, y1), v(x1, y0), "struct", 0.15)
        c = v((x0 + x1) / 2, (y0 + y1) / 2)
        pa_, pb_ = v(x0, y0), v(x1, y1)
        wide_, tall_ = abs(pb_[0] - pa_[0]), abs(pb_[1] - pa_[1])
        need_ = 0.62 * 2.4 * len(word) + 1.0
        if need_ > wide_ - 6.0 and tall_ > wide_:      # a narrow opening between two beams' names (owner's set
            sh.text((c[0] + 0.9, c[1]), word, 2.4, "center", "struct", angle=90.0)    # 30 Dec, S-04): along it
        else:
            sh.text((c[0], c[1] + 1.2), word, 2.4, "center", "struct")
    deck = lvl == E["n"] and any(s_.get("roof_slab") for s_ in E["slabs"])
    if lvl < E["n"] or deck:                                    # (the RC roof slab: its panels as a floor's)
        for sl in (s for s in E["slabs"] if s["floor"] == lvl):
            rm = sl["room"]
            a = v(rm["x"], rm["y"])
            b_ = v(rm["x"] + rm["w"], rm["y"] + rm["d"])
            sh.line(a, b_, "struct", 0.13)
            cx, cy = rm["x"] + rm["w"] / 2, rm["y"] + rm["d"] / 2
            for hx0, hy0, hx1, hy1 in holes:                     # the tag off the stair opening
                if hx0 - 0.5 < cx < hx1 + 0.5 and hy0 - 0.5 < cy < hy1 + 0.5:
                    gaps = [(hx0 - rm["x"], ((rm["x"] + hx0) / 2, cy)), (rm["x"] + rm["w"] - hx1, ((hx1 + rm["x"] + rm["w"]) / 2, cy)),
                            (hy0 - rm["y"], (cx, (rm["y"] + hy0) / 2)), (rm["y"] + rm["d"] - hy1, (cx, (hy1 + rm["y"] + rm["d"]) / 2))]
                    cx, cy = max(gaps)[1]
            w_, d_ = float(rm["w"]), float(rm["d"])

            def _hits(bx, pad=0.0):
                return any(bx[0] - pad < q[2] and q[0] < bx[2] + pad and bx[1] - pad < q[3] and q[1] < bx[3] + pad
                           for q in labels)
            def _in_hole(x_, y_):
                return any(hx0 - 0.5 < x_ < hx1 + 0.5 and hy0 - 0.5 < y_ < hy1 + 0.5 for hx0, hy0, hx1, hy1 in holes)
            if True:
                # the tag where its circle is clear of every beam's name — the middle first, then along the
                # long side (review 23 Dec: «S2» on «GB1» in the 1.50 m porch, and a fixed shift put it on the
                # end beam's name in a 2 m bathroom)
                lim = max(max(w_, d_) / 2 - 0.55, 0.0)
                lim2 = max(min(w_, d_) / 2 - 0.55, 0.0)
                tries = [(o_, 0.0) for o_ in (0.0, 0.4, -0.4, 0.7, -0.7, 1.0, -1.0, 1.3, -1.3) if abs(o_) <= lim + 1e-9]
                tries += [(o_, q_) for q_ in (0.45, -0.45, 0.8, -0.8) if abs(q_) <= lim2 + 1e-9
                          for o_ in (0.0, 0.5, -0.5)]               # then across (a beam through the panel)
                def _over(bx):
                    return sum(max(0.0, min(bx[2], q[2]) - max(bx[0], q[0])) *
                               max(0.0, min(bx[3], q[3]) - max(bx[1], q[1])) for q in labels + inner_)
                best = None
                for off_, ac_ in tries:
                    tx_, ty_ = (cx + off_, cy + ac_) if w_ >= d_ else (cx + ac_, cy + off_)
                    if _in_hole(tx_, ty_) and (off_ or ac_):
                        continue
                    if not (rm["x"] + 0.45 < tx_ < rm["x"] + w_ - 0.45 and rm["y"] + 0.45 < ty_ < rm["y"] + d_ - 0.45):
                        continue
                    q_ = v(tx_, ty_)
                    sc_ = _over((q_[0] - 4.4, q_[1] - 4.4, q_[0] + 4.4, q_[1] + 4.4))
                    if best is None or sc_ < best[0] - 1e-9:
                        best = (sc_, tx_, ty_)
                    if sc_ <= 0.0:
                        break
                if best is not None:
                    cx, cy = best[1], best[2]
            c = v(cx, cy)
            sh.circle(c, 4, "struct", 0.25)
            sh.text((c[0], c[1] - 1.1), sl["mark"], 2.6, "center", "struct", True)
            arrow = span_arrow(sh, v, rm, c)
            dr = float(sl.get("drop") or 0.0)
            if dr > 1e-6:                                         # a wet room set down (10 Dec review: S-03)
                zt = float(sl["z"]) - dr
                # beside the tag, two short lines — under it, it ran over the beam's name in a 2 m room
                # (review 23 Dec, S-03); on the side the span arrow leaves free
                # the side with room for it clear of the beams' names (≥ 14 mm), else under the tag (review
                # 23 Dec, S-04: in a 2.50 m bathroom it ran over «B1» on the next beam)
                t1, t2 = f"ลด {dr * 100:.0f} ซม.", f"({'+' if zt >= 0 else '−'}{abs(zt):.2f})"
                xa, xb = min(a[0], b_[0]), max(a[0], b_[0])
                ya, yb = min(a[1], b_[1]), max(a[1], b_[1])
                room_r, room_l = xb - c[0] - 5.0, c[0] - xa - 5.0
                if arrow and float(rm["w"]) > float(rm["d"]):
                    room_r = -1.0                                   # the span arrow runs to the right
                tw = 0.62 * 1.8 * len(t1) + 0.5
                spots = []                                  # (box, draw) — the first clear of the names
                if room_r >= tw + 1.0:
                    spots.append(((c[0] + 5.0, c[1] - 3.0, c[0] + 5.0 + tw, c[1] + 2.4), "r"))
                if room_l >= tw + 1.0:
                    spots.append(((c[0] - 5.0 - tw, c[1] - 3.0, c[0] - 5.0, c[1] + 2.4), "l"))
                if c[1] - ya >= 12.5:
                    spots.append(((c[0] - tw / 2, c[1] - 10.2, c[0] + tw / 2, c[1] - 4.8), "d"))
                if yb - c[1] >= 12.5:
                    spots.append(((c[0] - tw / 2, c[1] + 4.8, c[0] + tw / 2, c[1] + 10.4), "u"))
                pick = next((k_ for bx_, k_ in spots if not _hits(bx_, 0.3)), None)
                th_ = 1.8
                if pick is None:
                    # nowhere clear (owner's set 30 Dec, S-03: a 1.5 m bathroom between two vertical «GB1»): the
                    # level alone, short, under the tag — «ลด n ซม.» is in the slab schedule
                    pick = "d1" if c[1] - ya >= yb - c[1] else "u1"
                if pick in ("r", "l"):
                    tx, al = (c[0] + 5.0, "left") if pick == "r" else (c[0] - 5.0, "right")
                    sh.text((tx, c[1] + 0.3), t1, th_, al, "struct")
                    sh.text((tx, c[1] - 2.4), t2, th_, al, "struct")
                elif pick in ("d1", "u1"):
                    sh.text((c[0], c[1] - 6.6 if pick == "d1" else c[1] + 5.4), t2.strip("()"), 1.7, "center",
                            "struct")
                else:
                    yy = c[1] - 6.9 if pick == "d" else c[1] + 8.1
                    sh.text((c[0], yy), t1, th_, "center", "struct")
                    sh.text((c[0], yy - 2.6), t2, th_, "center", "struct")
        for hx0, hy0, hx1, hy1 in holes:
            sh.rect(*v(hx0, hy0), *v(hx1, hy1), "struct", 0.3)
            crossed(hx0, hy0, hx1, hy1, "ช่องบันได")
    else:                                                       # under the roof: open panels (the standard)
        for sl in (s for s in E["slabs"] if s["floor"] == E["n"] - 1):
            rm = sl["room"]
            crossed(rm["x"], rm["y"], rm["x"] + rm["w"], rm["y"] + rm["d"], "โล่ง")
    x0_, y0_, x1_, y1_ = drawing_area()
    name = "แปลนคานคอดิน และพื้นชั้น 1" if lvl == 0 else \
        ("แปลนคานหลังคา และพื้นหลังคา ค.ส.ล." if deck else "แปลนคานหลังคา") if lvl == E["n"] else \
        f"แปลนคาน และพื้นชั้น {lvl + 1}"
    from core import wanic_std_sheets as STD
    STD.caption_marks(sh, ((x0_ + x1_) / 2 - 50, y0_ + 14), name, f"1:{sc}", None, None, 100.0)
    sh.text(((x0_ + x1_) / 2 - 50, y0_ + 3.5), f"ระดับหลังคานทั่วไป {z0:+.2f} ม. (เว้นแต่ระบุ)", 2.4, "left")


def s_roof_frame(sh, E, L):
    v, sc = plan_view(sh, E, pad=3.2)
    draw_grid(sh, v, E, dims=True)
    s = E["settings"]
    if L:
        for a, b in L["rafter"]:
            sh.line(v(a[0], a[1]), v(b[0], b[1]), "struct", 0.35)
        for pl in L["purlin"]:
            pts = [v(p[0], p[1]) for p in pl["path"]]
            sh.poly(pts, "struct", 0.13, pl.get("closed", False))
        for k in ("ridge", "hip", "valleys"):
            for a, b in L.get(k) or []:
                sh.line(v(a[0], a[1]), v(b[0], b[1]), "struct", 0.6)
        for a, b in L.get("eave") or []:
            sh.line(v(a[0], a[1]), v(b[0], b[1]), "roof", 0.25)
    x0, y0, x1, y1 = drawing_area()
    # as the DPT house set's S-07 (owner, 27 Nov — family10): a leader to every kind of member with
    # its section and its weight per metre, the rafter-to-ridge joint drawn large (ขยาย 1, 1:20)
    from core import wanic_profiles as PF

    def kgm(label):
        try:
            fam, prm = B.steel_lookup(label)
            return PF.weight_per_m(fam, prm)
        except Exception:                                  # noqa: BLE001 - timber / unknown
            return 0.0

    def wtxt(label):
        w_ = kgm(label)
        return f" (นน. {w_:.2f} กก./ม.)" if w_ > 0 else ""
    marks = []
    if L:
        def at(seg, t):
            a, b = seg[0], seg[-1]
            return v(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        if L.get("ridge"):
            marks.append((at(max(L["ridge"], key=lambda g_: abs(g_[1][0] - g_[0][0]) + abs(g_[1][1] - g_[0][1])),
                             0.5), f"อกไก่ เหล็ก {s['ridge']}{wtxt(s['ridge'])}"))
        if L.get("hip"):
            marks.append((at(L["hip"][0], 0.55), f"ตะเข้สัน เหล็ก {s['hip']}{wtxt(s['hip'])}"))
        if L.get("valleys"):
            marks.append((at(L["valleys"][0], 0.5), f"ตะเข้ราง เหล็ก {s['hip']}{wtxt(s['hip'])}"))
        if L.get("rafter"):
            r_ = sorted(L["rafter"], key=lambda g_: -max(g_[0][0], g_[1][0]))[len(L["rafter"]) // 4]
            marks.append((at(r_, 0.3), f"จันทัน เหล็ก {s['rafter']} @ ไม่เกิน {float(s['rafter_sp']):.2f} ม."
                                        f"{wtxt(s['rafter'])}"))
        if L.get("purlin"):
            p_ = sorted(L["purlin"], key=lambda q: min(pt[1] for pt in q["path"]))[0]
            marks.append((at(p_["path"], 0.7), f"แป เหล็ก {s['purlin']} @ {float(s['purlin_sp']):.2f} ม."
                                               f"{wtxt(s['purlin'])}"))
    if marks:
        right = max(v(p_[0], p_[1])[0] for seg in (L.get("eave") or []) for p_ in seg) if L.get("eave") \
            else max(q[0] for q, _t in marks)
        lx = min(right + 14, x1 - 100)                 # the labels outside the roof's edge
        marks.sort(key=lambda m_: -m_[0][1])
        last = None
        for (px, py), text in marks:
            y_ = py if last is None else min(py, last - 6.0)
            last = y_
            sh.circle((px, py), 0.45, "text", 0.18)
            sh.line((px, py), (lx - 2, y_), "text", 0.13)
            sh.line((lx - 2, y_), (lx + len(text) * 1.0 + 1, y_), "text", 0.13)
            sh.text((lx, y_ + 0.7), text, 2.2)
        # the bubble «ดูขยาย 1» at the ridge
        if L.get("ridge"):
            q = next((m_[0] for m_ in marks if m_[1].startswith("อกไก่")), None)
            if q is not None:
                sh.circle((q[0] - 10, q[1] + 8), 3.0, "text", 0.25)
                sh.text((q[0] - 10, q[1] + 7), "1", 2.6, "center")
                sh.line((q[0] - 7.5, q[1] + 6.5), (q[0] - 0.8, q[1] + 0.6), "text", 0.13)
    if marks:
        sh.text((lx, last - 8.0), f"ความลาดหลังคา {float(s['pitch']):.0f}°  ชายคายื่น {float(s['overhang']):.2f} ม.",
                2.2)
    if not L.get("ridge"):
        caption(sh, ((x0 + x1) / 2, y0 + 6), "แปลนโครงหลังคา", f"1:{sc}")
        return                                       # no ridge to join at (a one-slope roof, 29 Dec)
    # ขยาย 1 (1:20): the rafters meeting the ridge, joined by a fish plate welded all round
    k20 = 1000.0 / 20
    dx0, dy0 = x0 + 70, y0 + 16
    import math as _m
    ang = _m.radians(float(s.get("pitch") or 30))
    rd = 0.15 * k20
    c_, s_ = _m.cos(ang), _m.sin(ang)
    for sg in (-1, 1):
        ax_, ay_ = dx0, dy0 + 0.60 * k20                        # the apex, top of the rafters
        bx_, by_ = ax_ + sg * c_ * 0.9 * k20, ay_ - s_ * 0.9 * k20
        nx_, ny_ = -sg * s_ * rd, -c_ * rd                      # the rafter's depth, square to it
        sh.poly([(ax_, ay_), (bx_, by_), (bx_ + nx_, by_ + ny_), (ax_ + nx_, ay_ + ny_)], "struct", 0.35, True)
    sh.rect(dx0 - 0.0325 * k20, dy0 + 0.60 * k20 - 0.15 * k20, dx0 + 0.0325 * k20, dy0 + 0.60 * k20,
            "struct", 0.5)                                     # the ridge (C 150) seen end-on
    sh.poly([(dx0 - 0.15 * k20, dy0 + 0.50 * k20), (dx0 + 0.15 * k20, dy0 + 0.50 * k20),
             (dx0 + 0.05 * k20, dy0 + 0.62 * k20), (dx0 - 0.05 * k20, dy0 + 0.62 * k20)], "cut", 0.35, True)
    sh.line((dx0 + 0.10 * k20, dy0 + 0.56 * k20), (dx0 + 25, dy0 + 0.75 * k20), "text", 0.13)
    sh.text((dx0 + 26, dy0 + 0.75 * k20 + 0.6), "เหล็กหางปลาขนาด 50×300×6.00 มม. ผังในเสาคอนกรีต / เชื่อมรอบ", 2.0)
    q_ = (dx0 + 0.6 * c_ * 0.9 * k20 - s_ * rd * 0.5, dy0 + 0.60 * k20 - 0.6 * s_ * 0.9 * k20 - c_ * rd * 0.5)
    sh.circle(q_, 0.45, "text", 0.18)
    sh.line(q_, (dx0 + 46, dy0 - 2.0), "text", 0.13)                    # from the right rafter, below it
    sh.text((dx0 + 47, dy0 - 2.0 + 0.6), "จันทันเหล็ก เชื่อมติดกับเหล็กหางปลาตลอดแนวสัมผัส", 2.0)
    sh.text((dx0 - 45, dy0 - 6), "ขยาย 1", 3.2, "left", "text", True)
    sh.text((dx0 - 26, dy0 - 6), "1:20", 2.4)
    caption(sh, ((x0 + x1) / 2, y0 + 6), "แปลนโครงหลังคา", f"1:{sc}")


def s_schedules(sh, E):
    x0, y0, x1, y1 = drawing_area()
    lib = E["lib"]
    used = {e["mark"] for key in ("footings", "stumps", "columns", "beams",
                                  "slabs") for e in E[key]}
    y = y1 - 6
    sh.text((x0, y), "ตารางฐานราก", 3.6, "left", "text", True)
    rows = []
    for m in sorted(k for k in used if lib.get(k, {}).get("kind") == "footing"):
        sp = lib[m]
        n = sum(1 for f in E["footings"] if f["mark"] == m)
        piles = int(sp.get("piles") or 0)
        rows.append((m, f"{float(sp['w']):.2f}×{float(sp['l']):.2f}",
                     f"{float(sp['t']):.2f}", f"{float(sp['depth']):.2f}",
                     sp.get("bars", ""), (f"{piles} ต้น {sp.get('pile') + ' ' if sp.get('pile') else ''}"
                                          f"{float(sp['pile_b']):.2f}×{float(sp['pile_len']):.0f} ม.")
                     if piles else "ฐานแผ่", str(n)))
    y = table(sh, x0, y - 3, [("เบอร์", 18, "center"), ("กว้าง×ยาว (ม.)", 32,
                                                       "center"),
                              ("หนา", 16, "center"), ("ลึก", 16, "center"),
                              ("เหล็กตะแกรง", 34, "center"),
                              ("เสาเข็ม", 46, "center"), ("จำนวน", 16, "center")],
              rows)
    y -= 8
    sh.text((x0, y), "ตารางเสาตอม่อ / เสา", 3.6, "left", "text", True)
    rows = []
    for m in sorted(k for k in used if lib.get(k, {}).get("kind") in
                    ("stump", "column")):
        sp = lib[m]
        rows.append((m, "ตอม่อ" if sp["kind"] == "stump" else "เสา",
                     f"{float(sp['b']):.2f}×{float(sp['h']):.2f}", sp.get("main", ""),
                     sp.get("tie", "")))
    y = table(sh, x0, y - 3, [("เบอร์", 18, "center"), ("ชนิด", 20, "center"),
                              ("ขนาด (ม.)", 28, "center"),
                              ("เหล็กยืน", 30, "center"),
                              ("เหล็กปลอก", 30, "center")], rows)
    # section sketches
    sx = x0 + 135
    for m in sorted(k for k in used if lib.get(k, {}).get("kind") in
                    ("stump", "column")):
        sp = lib[m]
        _section_sketch(sh, (sx, y + 4), float(sp["b"]), float(sp["h"]),
                        sp.get("main", ""), m)
        sx += 30
    y -= 8
    sh.text((x0, y), "ตารางคาน", 3.6, "left", "text", True)
    rows = []
    beams = sorted(k for k in used if lib.get(k, {}).get("kind") == "beam")
    webs = any(lib[m].get("web") for m in beams)          # เหล็กข้างรับแรงบิด (a beam under a cantilever slab)
    for m in beams:
        sp = lib[m]
        rows.append((m, f"{float(sp['b']):.2f}×{float(sp['h']):.2f}",
                     sp.get("top", ""), sp.get("bot", ""), sp.get("stir", ""))
                    + ((sp.get("web") or "-",) if webs else ()))
    y2 = table(sh, x0, y - 3, [("เบอร์", 18, "center"), ("ขนาด (ม.)", 28,
                                                         "center"),
                               ("เหล็กบน", 30, "center"), ("เหล็กล่าง", 30,
                                                           "center"),
                               ("เหล็กปลอก", 30, "center")]
               + ([("เหล็กข้าง (บิด)", 26, "center")] if webs else []), rows)
    sx = x0 + 145
    for m in beams:
        sp = lib[m]
        _section_sketch(sh, (sx, y2 + 4), float(sp["b"]), float(sp["h"]),
                        f"{sp.get('top', '')}/{sp.get('bot', '')}", m)
        sx += 28
    y = y2 - 8
    sh.text((x0, y), "ตารางพื้น", 3.6, "left", "text", True)
    rows = []
    for m in sorted(k for k in used if lib.get(k, {}).get("kind") == "slab"):
        sp = lib[m]
        rows.append((m, f"{float(sp['t']):.2f}", sp.get("bars", ""),
                     "พื้นวางบนดิน" if int(sp.get("ground") or 0) else "พื้นวางบนคาน"))
    table(sh, x0, y - 3, [("เบอร์", 18, "center"), ("หนา (ม.)", 22, "center"),
                          ("เหล็กเสริม 2 ทาง", 40, "center"),
                          ("ชนิด", 40, "center")], rows)
    caption(sh, ((x0 + x1) / 2, y0 + 4), "ตารางโครงสร้าง", "-")


def _section_sketch(sh, p, b, h, bars, mark, k=60.0):
    """A small cross-section (k mm per metre) with corner bars."""
    w, hh = b * k, h * k
    x, y = p[0], p[1]
    sh.rect(x, y, x + w, y + hh, "struct", 0.35)
    c = 3.0
    sh.rect(x + c * 0.6, y + c * 0.6, x + w - c * 0.6, y + hh - c * 0.6,
            "rebar", 0.13)
    stirrup_hooks(sh, x + w - c * 0.6, y + hh - c * 0.6, k)
    for bx, by in ((x + c, y + c), (x + w - c, y + c), (x + c, y + hh - c),
                   (x + w - c, y + hh - c)):
        sh.circle((bx, by), 0.6, "rebar", 0.25)
    sh.text((x + w / 2, y + hh + 2), mark, 2.2, "center", "struct", True)
    sh.text((x + w / 2, y - 3), bars[:14], 1.6, "center", "struct")


# ---------------------------------------------------------------------------
# SN — sanitary
# ---------------------------------------------------------------------------

SN_NOTES = [
    "1. ท่อโสโครก (S) ท่อน้ำทิ้ง (W) และท่ออากาศ (V) ใช้ท่อ PVC ชั้น 8.5 ท่อประปา (CW) "
    "ใช้ท่อ PVC ชั้น 13.5 ต่อด้วยน้ำยาประสานท่อ",
    "2. ความลาดท่อแนวนอน: ท่อโสโครกและท่อน้ำทิ้งไม่น้อยกว่า 1:100 (ตามแบบ)",
    "3. ท่อโสโครกจากโถส้วม Ø4\" ลงบ่อบำบัดน้ำเสียสำเร็จรูป ท่อน้ำทิ้ง Ø2\" ผ่านบ่อดักไขมัน"
    "ก่อนระบายสู่ท่อสาธารณะ",
    "4. ทุกจุดเปลี่ยนทิศท่อโสโครกให้มีช่องทำความสะอาด (FCO/CO) ปลายท่ออากาศสูงพ้นหลังคาไม่น้อยกว่า 0.15 ม. "
    "หรือออกด้านข้างอาคาร ติดตั้งหัวกันแมลง",
    "5. ทดสอบท่อประปาด้วยแรงดันไม่น้อยกว่า 1.5 เท่าของแรงดันใช้งาน นาน 1 ชั่วโมง",
    "6. ท่อในแบบเป็นแนวโดยประมาณ ให้ปรับตามสภาพหน้างาน",
    "7. ถังบำบัดน้ำเสียเป็นถังสำเร็จรูปไร้อากาศชนิดมีตัวกลาง มอก. 2550-2554 ขนาดตามจำนวนผู้ใช้ "
    "(ดูข้อมูลการออกแบบ) วางบนทรายอัดแน่น 0.10 ม. และคอนกรีตหยาบ 0.05 ม. เติมน้ำเต็มถังก่อนกลบ",
    "8. บ่อดักไขมัน รับน้ำจากซิงก์ครัว ก่อนเข้าท่อน้ำทิ้ง ตักไขมันทุก 1–2 สัปดาห์ "
    "บ่อพักตะแกรง ล้างตะแกรงทุกเดือน",
    "9. น้ำทิ้งที่ผ่านการบำบัดต้องมีคุณภาพตามมาตรฐานควบคุมการระบายน้ำทิ้งจากอาคาร "
    "ก่อนระบายสู่ท่อสาธารณะ",
    "10. ท่อประปาเดินลอยยึดด้วยแคล้มป์ทุกระยะ 1.50 ม. ท่อฝังดินลึกไม่น้อยกว่า 0.30 ม. "
    "ติดตั้งประตูน้ำที่มาตรวัดน้ำและก่อนเข้าห้องน้ำทุกห้อง",
    "11. ท่ออากาศ (V) ต่อจากท่อโสโครกทุกโถส้วม ขนาดไม่น้อยกว่าครึ่งหนึ่งของท่อโสโครก (Ø2\")",
    "12. ฟลอร์เดรนเป็นชนิดกันกลิ่น พื้นห้องน้ำลาดเข้าฟลอร์เดรน 1:100",
]
SN_SYMBOLS = [("S", "ท่อโสโครก"), ("W", "ท่อน้ำทิ้ง"), ("V", "ท่ออากาศ"),
              ("CW", "ท่อน้ำประปา"), ("FD", "ท่อระบายน้ำที่พื้น"),
              ("FCO", "ช่องทำความสะอาดที่พื้น"), ("ST", "บ่อบำบัดน้ำเสีย"),
              ("GT", "บ่อดักไขมัน"), ("SP", "บ่อพักตะแกรง (ก่อนออกท่อสาธารณะ)"),
              ("MH", "บ่อตรวจ / บ่อพัก"), ("M", "มาตรวัดน้ำ")]


def sn_index(sh, sheets, E=None):
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0 + 95, y1 - 6), "สารบัญแบบระบบสุขาภิบาล", 4.0, "center", "text",
            True)
    y = sheet_index(sheets, "SN", sh, x0, y1 - 12, 190)
    y = notes_block(sh, x0, y - 10, "สัญลักษณ์", [f"{a:<5}  {b}" for a, b in
                                              SN_SYMBOLS], 2.4, 60)
    from core import wanic_sanitary as SAN
    if E is not None:
        notes_block(sh, x0, y - 6, "ข้อมูลการออกแบบระบบสุขาภิบาล", SAN.design_lines(E), 2.3, 90)
    notes_block(sh, x0 + 200, y1 - 6, "รายการประกอบแบบงานระบบสุขาภิบาล",
                SN_NOTES, 2.3, 48)


def sn_plan(sh, E, k):
    v, sc = plan_view(sh, E)
    t = float(E["settings"].get("wall_t") or 0.1)
    draw_grid(sh, v, E, dims=False)
    draw_walls(sh, v, E, k, t, None, swings=False, tags=False)
    draw_rooms(sh, v, E, k, area=False)
    draw_fixtures(sh, v, E, k)
    xs, ys = grids(E)
    yc = ys[0] - 1.0                       # sewer collector outside
    yw = ys[0] - 0.45                      # water main
    tank = (xs[0] - 1.6, yc)
    gt = (xs[0] - 1.6, ys[0] + 0.6)
    meter = (xs[-1] + 1.4, yw)
    if k == 0:
        from core import wanic_sanitary as SAN
        dz = SAN.design(E)
        st_, gt_ = dz["septic"], dz["grease"]
        _box(sh, v, tank, 1.2, 0.8, f"ST {st_['litres']:,} ล." + (f" ×{st_['count']}" if st_["count"] > 1 else "")
             + f" ({dz['users']} คน)")
        if dz.get("kitchens"):                        # no kitchen: no grease trap (review 27 Dec)
            _box(sh, v, gt, 0.5, 0.5, f"GT {gt_['litres']} ล.")
        _box(sh, v, meter, 0.3, 0.3, "M")
        sp = (tank[0] - 2.4, yc - 1.6)                    # the screen pit before the public drain
        _box(sh, v, sp, 0.5, 0.5, "SP")
        # the grease trap's effluent and the tank's treated water through the screen pit
        sh.line(v(gt[0] - 0.25, gt[1]), v(sp[0], gt[1]), "pipe", 0.35, True)
        sh.line(v(sp[0], gt[1]), v(sp[0], sp[1] + 0.25), "pipe", 0.35, True)
        sh.line(v(tank[0] - 0.6, tank[1]), v(sp[0] + 0.25, sp[1]), "pipe", 0.35, True)
        a = v(sp[0] - 0.25, sp[1])
        sh.line(a, (a[0] - 14, a[1]), "pipe", 0.35, True)
        sh.text((a[0] - 15, a[1] - 0.7), "ท่อระบายสาธารณะ", 1.8, "right", "pipe")
    drops = []
    for f in (x for x in E["fixtures"] if x["floor"] == k):
        fx = f["fx"]
        p = (float(fx["x"]), float(fx["y"]))
        typ = fx.get("type", "")
        soil = typ.startswith("WC") or typ == "UR"
        lay, size = ("S", "Ø4\"") if soil else ("W", "Ø2\"")
        if typ.startswith("SK") and k == 0:
            sh.line(v(*p), v(p[0], gt[1]), "pipe", 0.35, True)
            sh.line(v(p[0], gt[1]), v(gt[0] + 0.25, gt[1]), "pipe", 0.35,
                    True)
        else:
            sh.line(v(*p), v(p[0], yc), "pipe", 0.5 if soil else 0.35,
                    not soil)
            drops.append(p[0])
        q = v(*p)
        sh.text((q[0] + 1.5, q[1] + 1.5), f"{lay} {size}", 1.8, "left", "pipe")
        # cold water: from the main up to the fixture, offset 0.15 m
        wx = p[0] + 0.15
        sh.line(v(wx, yw), v(wx, p[1]), "pipe", 0.18, True)
        drops.append(None)
    xs_d = [x for x in drops if x is not None]
    if xs_d:
        sh.line(v(min(xs_d + [tank[0] + 0.6]), yc), v(max(xs_d), yc), "pipe",
                0.5)
        c = v((min(xs_d) + max(xs_d)) / 2, yc)
        sh.text((c[0], c[1] - 3), "ท่อรวม Ø4\" ลาด 1:100 ไปบ่อบำบัด", 1.8,
                "center", "pipe")
        sh.line(v(meter[0] - 0.15, yw), v(min(x + 0.15 for x in xs_d), yw),
                "pipe", 0.18, True)
        c = v(meter[0], yw)
        sh.text((c[0] - 2, c[1] + 1.5), "CW Ø¾\" จากมาตรวัดน้ำ", 1.8, "right",
                "pipe")
    for sl in (s for s in E["slabs"] if s["floor"] == k):
        if (sl["room"].get("name") or "").startswith("ห้องน้ำ"):
            rm = sl["room"]
            c = v(rm["x"] + rm["w"] * 0.7, rm["y"] + rm["d"] * 0.3)
            sh.rect(c[0] - 1.2, c[1] - 1.2, c[0] + 1.2, c[1] + 1.2, "pipe",
                    0.25)
            sh.text((c[0] + 2, c[1] - 0.8), "FD Ø2\"", 1.8, "left", "pipe")
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0, y0 + 20), "เส้นทึบ = ท่อโสโครก S · เส้นประหนา = ท่อน้ำทิ้ง W · "
            "เส้นประบาง = ท่อประปา CW (PVC ชั้น 13.5 Ø½\"–¾\")", 2.2)
    caption(sh, ((x0 + x1) / 2, y0 + 6), f"แปลนระบบสุขาภิบาลชั้น {k + 1}",
            f"1:{sc}")


def _box(sh, v, c, w, d, label):
    sh.rect(*v(c[0] - w / 2, c[1] - d / 2), *v(c[0] + w / 2, c[1] + d / 2),
            "pipe", 0.35)
    p = v(c[0], c[1] - d / 2)
    sh.text((p[0], p[1] - 3), label, 2.0, "center", "pipe")


# ---------------------------------------------------------------------------
# EE — electrical
# ---------------------------------------------------------------------------

EE_NOTES = [
    "1. การติดตั้งให้เป็นไปตามมาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย (วสท.) "
    "และข้อกำหนดของการไฟฟ้าส่วนภูมิภาค/นครหลวง",
    "2. สายไฟฟ้าใช้ สาย THW/VAF ตาม มอก. 11 เดินในท่อ PVC หรือ EMT ขนาดตามแบบ "
    "วงจรแสงสว่าง 2.5 ตร.มม. วงจรเต้ารับ 4 ตร.มม. พร้อมสายดิน",
    "3. แผงย่อย (LP) มีเมนเบรกเกอร์ชนิดป้องกันไฟรั่ว (RCBO/RCD 30 mA) ต่อลงดิน "
    "ด้วยหลักดินทองแดง Ø5/8\" ยาว 2.40 ม.",
    "4. เต้ารับเป็นชนิดมีขั้วสายดิน สูง 0.30 ม. จากพื้น (ห้องน้ำ/ครัว 1.20 ม.) สวิตช์สูง 1.20 ม.",
    "5. จำนวนและตำแหน่งดวงโคมเป็นค่าเริ่มต้นตามพื้นที่ห้อง ให้วิศวกรไฟฟ้าตรวจสอบ"
    "และคำนวณโหลดก่อนใช้งาน",
    "6. ขนาดสาย: วงจรแสงสว่าง 2.5 ตร.มม. ป้องกันด้วยเบรกเกอร์ 16 A · เต้ารับ 4 ตร.มม. เบรกเกอร์ 20 A · "
    "เครื่องปรับอากาศ/เครื่องทำน้ำอุ่น วงจรเฉพาะ 4–6 ตร.มม. เบรกเกอร์ 20–32 A ตามพิกัดเครื่อง",
    "7. สายดินขนาดตามตารางของ วสท. ไม่เล็กกว่า 2.5 ตร.มม. ความต้านทานหลักดินไม่เกิน 5 โอห์ม "
    "ต่อจุดต่อลงดินที่แผงเมนเพียงจุดเดียว",
    "8. วงจรห้องน้ำ เครื่องทำน้ำอุ่น เต้ารับนอกอาคาร และเต้ารับใกล้อ่างน้ำ "
    "ต้องมีเครื่องตัดไฟรั่ว 30 mA",
    "9. ท่อร้อยสายฝังในผนัง/พื้นใช้ท่อ PVC สีเหลือง (มอก. 216) เดินลอยใช้ท่อ EMT/IMC "
    "ยึดด้วยแคล้มป์ทุกระยะ 1.50 ม. ท่อใต้ดินใช้ HDPE/IMC ลึกไม่น้อยกว่า 0.30 ม.",
    "10. ขนาดมิเตอร์และสายเมนให้ยื่นขอกับการไฟฟ้าตามโหลดรวม (ดูตารางโหลด) "
    "ก่อนเปิดใช้ให้ทดสอบความเป็นฉนวนและการทำงานของเครื่องตัดไฟรั่ว",
]
EE_SYMBOLS = [("light", "ดวงโคมดาวน์ไลท์ / โคมเพดาน 20 W"),
              ("switch", "สวิตช์ทางเดียว สูง 1.20 ม."),
              ("socket", "เต้ารับคู่มีสายดิน สูง 0.30 ม."),
              ("ac", "เต้ารับ/จุดเครื่องปรับอากาศ"),
              ("panel", "แผงไฟฟ้าย่อย LP"), ("run", "แนวเดินสาย (ท่อร้อยสาย)")]


def ee_points(E, k):
    """Default points per room: lights by area, a switch by the first door,
    sockets on the walls."""
    pts = []
    for sl in (s for s in E["slabs"] if s["floor"] == k):
        rm = sl["room"]
        a = rm["w"] * rm["d"]
        name = rm.get("name") or ""
        n_l = max(1, math.ceil(a / 9.0))
        cols = max(1, round(math.sqrt(n_l * rm["w"] / max(rm["d"], 0.1))))
        rows = max(1, math.ceil(n_l / cols))
        for i in range(cols):
            for j in range(rows):
                pts.append(("light", rm["x"] + rm["w"] * (i + 0.5) / cols,
                            rm["y"] + rm["d"] * (j + 0.5) / rows, rm))
        bath = name.startswith("ห้องน้ำ")
        n_s = 0 if bath else 3 if name.startswith("ห้องครัว") else 2
        spots = [(rm["x"] + 0.3, rm["y"] + rm["d"] / 2),
                 (rm["x"] + rm["w"] - 0.3, rm["y"] + rm["d"] / 2),
                 (rm["x"] + rm["w"] / 2, rm["y"] + rm["d"] - 0.3)]
        for x, y in spots[:n_s]:
            pts.append(("socket", x, y, rm))
        if name.startswith("ห้องนอน"):
            pts.append(("ac", rm["x"] + rm["w"] / 2, rm["y"] + 0.3, rm))
        door = next((o for o in E["openings"] if o["floor"] == k and
                     o["type"] == "door" and _on_room(o["op"], rm)), None)
        if door:
            sx, sy = float(door["op"]["x"]), float(door["op"]["y"])
            sx = min(max(sx + 0.6, rm["x"] + 0.2), rm["x"] + rm["w"] - 0.2)
            sy = min(max(sy, rm["y"] + 0.2), rm["y"] + rm["d"] - 0.2)
        else:
            sx, sy = rm["x"] + 0.3, rm["y"] + 0.3
        pts.append(("switch", sx, sy, rm))
    return pts


def _on_room(op, rm, tol=0.06):
    x, y = float(op["x"]), float(op["y"])
    return rm["x"] - tol <= x <= rm["x"] + rm["w"] + tol and \
        rm["y"] - tol <= y <= rm["y"] + rm["d"] + tol


def ee_loads(E):
    """Circuits of the panel: lighting per floor, sockets ≤ 8 per circuit,
    one per air-conditioner."""
    out = []
    for k in range(E["n"]):
        P = ee_points(E, k)
        nl = sum(1 for p in P if p[0] == "light")
        ns = sum(1 for p in P if p[0] == "socket")
        na = sum(1 for p in P if p[0] == "ac")
        out.append((f"แสงสว่างชั้น {k + 1}", nl, nl * 20, "16 A"))
        for i in range(0, ns, 8):
            c = min(8, ns - i)
            out.append((f"เต้ารับชั้น {k + 1}", c, c * 180, "20 A"))
        for _ in range(na):
            out.append(("เครื่องปรับอากาศ", 1, 1500, "20 A"))
    return out


def ee_index(sh, sheets, E):
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0 + 95, y1 - 6), "สารบัญแบบระบบไฟฟ้า", 4.0, "center", "text",
            True)
    y = sheet_index(sheets, "EE", sh, x0, y1 - 12, 190)
    sh.text((x0, y - 10), "สัญลักษณ์", 3.4, "left", "text", True)
    yy = y - 18
    for kind, desc in EE_SYMBOLS:
        ee_symbol(sh, kind, (x0 + 6, yy + 1))
        sh.text((x0 + 14, yy), desc, 2.4)
        yy -= 7
    loads = ee_loads(E)
    rows = [(str(i + 1), d, str(n), f"{w:,}", cb) for i, (d, n, w, cb) in
            enumerate(loads)]
    total = sum(w for _d, _n, w, _cb in loads)
    rows.append(("", "รวม", "", f"{total:,}", ""))
    sh.text((x0 + 200, y1 - 6), "ตารางโหลดแผงย่อย LP (1 เฟส 230 V)", 3.4,
            "left", "text", True)
    yy = table(sh, x0 + 200, y1 - 10, [("วงจร", 14, "center"),
                                       ("รายการ", 52, "left"),
                                       ("จุด", 14, "center"),
                                       ("วัตต์", 22, "right"),
                                       ("เบรกเกอร์", 22, "center")], rows,
               2.1, 5.2, 6.0)
    amp = total / 230.0 / 0.8
    main = next((m for m in (32, 40, 50, 63, 80, 100) if m >= amp * 1.25), 100)
    sh.text((x0 + 200, yy - 5), f"กระแสโหลดประมาณ {amp:.1f} A → เมนเบรกเกอร์ "
            f"{main} A (RCBO 30 mA) · มิเตอร์ {('15(45)' if main <= 45 else '30(100)')} A",
            2.2)
    notes_block(sh, x0 + 200, yy - 14, "รายการประกอบแบบงานระบบไฟฟ้า",
                EE_NOTES, 2.2, 60)


def ee_symbol(sh, kind, p):
    """One electrical symbol drawn (not a font glyph) at paper point p."""
    if kind == "light":
        sh.circle(p, 1.8, "elec", 0.25)
        sh.line((p[0] - 1.3, p[1] - 1.3), (p[0] + 1.3, p[1] + 1.3), "elec",
                0.18)
        sh.line((p[0] - 1.3, p[1] + 1.3), (p[0] + 1.3, p[1] - 1.3), "elec",
                0.18)
    elif kind == "socket":
        sh.circle(p, 1.4, "elec", 0.25)
        sh.line((p[0] - 1.4, p[1]), (p[0] + 1.4, p[1]), "elec", 0.25)
        sh.line((p[0], p[1] - 1.4), (p[0], p[1] - 2.4), "elec", 0.25)
    elif kind == "ac":
        sh.rect(p[0] - 2.5, p[1] - 1.2, p[0] + 2.5, p[1] + 1.2, "elec", 0.25)
        sh.text((p[0], p[1] - 0.8), "AC", 1.8, "center", "elec")
    elif kind == "panel":
        sh.fill([(p[0] - 3, p[1] - 1.2), (p[0] + 3, p[1] - 1.2),
                 (p[0] + 3, p[1] + 1.2), (p[0] - 3, p[1] + 1.2)], "elec", 0.0)
        sh.text((p[0], p[1] + 2), "LP", 2.4, "center", "elec", True)
    elif kind == "run":
        sh.line((p[0] - 4, p[1]), (p[0] + 4, p[1]), "elec", 0.13, True)
    else:
        sh.text((p[0], p[1] - 1.0), "S", 2.6, "center", "elec", True)


def ee_plan(sh, E, k):
    v, sc = plan_view(sh, E)
    t = float(E["settings"].get("wall_t") or 0.1)
    draw_grid(sh, v, E, dims=False)
    draw_walls(sh, v, E, k, t, None, swings=True, tags=False)
    draw_rooms(sh, v, E, k, area=False)
    pts = ee_points(E, k)
    for kind, x, y, _rm in pts:
        ee_symbol(sh, kind, v(x, y))
    # home runs: each room's lights to its switch
    for _sl in (s for s in E["slabs"] if s["floor"] == k):
        rm = _sl["room"]
        lights = [(x, y) for kd, x, y, r in pts if kd == "light" and r is rm]
        sw = next(((x, y) for kd, x, y, r in pts if kd == "switch" and r is rm),
                  None)
        if sw and lights:
            for a, b in zip([sw] + lights, lights):
                sh.line(v(*a), v(*b), "elec", 0.13, True)
    if k == 0:
        xs, ys = grids(E)
        lp = (xs[0] + 0.35, ys[0] + 0.12) if xs else (0, 0)
        ee_symbol(sh, "panel", v(*lp))
    x0, y0, x1, y1 = drawing_area()
    caption(sh, ((x0 + x1) / 2, y0 + 6), f"แปลนระบบไฟฟ้าชั้น {k + 1}",
            f"1:{sc}")


# ---------------------------------------------------------------------------
# M — mechanical (ventilation / air-conditioning)
# ---------------------------------------------------------------------------

M_NOTES = [
    "1. ห้องน้ำที่ไม่มีหน้าต่างเปิดออกสู่ภายนอก ให้ติดพัดลมระบายอากาศ ขนาดไม่น้อยกว่า "
    "10 เท่าของปริมาตรห้องต่อชั่วโมง",
    "2. ห้องครัวติดเครื่องดูดควัน/พัดลมระบายอากาศ ระบายออกสู่ภายนอกอาคาร",
    "3. เครื่องปรับอากาศแบบแยกส่วน ขนาดโดยประมาณ 750–800 BTU/ชม. ต่อพื้นที่ 1 ตร.ม. "
    "ท่อน้ำทิ้งระบายลงท่อน้ำทิ้งหรือรางระบาย",
    "4. คอยล์ร้อนติดตั้งบนแท่นหรือขายึด ห่างผนังตามคำแนะนำผู้ผลิต",
]


def m_plan(sh, E, k, sheets):
    v, sc = plan_view(sh, E)
    t = float(E["settings"].get("wall_t") or 0.1)
    draw_grid(sh, v, E, dims=False)
    draw_walls(sh, v, E, k, t, None, swings=False, tags=False)
    draw_rooms(sh, v, E, k, area=False)
    for sl in (s for s in E["slabs"] if s["floor"] == k):
        rm = sl["room"]
        name = rm.get("name") or ""
        a = rm["w"] * rm["d"]
        if name.startswith("ห้องน้ำ") or name.startswith("ห้องครัว"):
            p = v(rm["x"] + rm["w"] * 0.3, rm["y"] + rm["d"] * 0.75)
            sh.rect(p[0] - 1.8, p[1] - 1.8, p[0] + 1.8, p[1] + 1.8, "mech",
                    0.25)
            sh.line((p[0] - 1.8, p[1] - 1.8), (p[0] + 1.8, p[1] + 1.8), "mech",
                    0.18)
            sh.text((p[0] + 2.5, p[1] - 0.8), "EF", 2.0, "left", "mech")
        if name.startswith("ห้องนอน"):
            btu = int(math.ceil(a * 800 / 1000.0) * 1000)
            p = v(rm["x"] + rm["w"] / 2, rm["y"] + rm["d"] - 0.25)
            sh.rect(p[0] - 4, p[1] - 1.2, p[0] + 4, p[1] + 1.2, "mech", 0.35)
            sh.text((p[0], p[1] - 4.5), f"FCU {btu:,} BTU", 1.8, "center",
                    "mech")
    x0, y0, x1, y1 = drawing_area()
    notes_block(sh, x1 - 110, y1 - 6, "รายการประกอบแบบงานระบบเครื่องกล",
                M_NOTES, 2.1, 52)
    caption(sh, ((x0 + x1) / 2, y0 + 6),
            f"แปลนระบบปรับอากาศและระบายอากาศชั้น {k + 1}", f"1:{sc}")


# ---------------------------------------------------------------------------
# The set
# ---------------------------------------------------------------------------

GROUP_TH = {"G": "ปกและสารบัญ", "A": "แบบสถาปัตยกรรม", "S": "แบบวิศวกรรมโครงสร้าง",
            "SN": "แบบวิศวกรรมสุขาภิบาล", "EE": "แบบวิศวกรรมไฟฟ้า",
            "M": "แบบวิศวกรรมเครื่องกล", "BOQ": "บัญชีปริมาณงาน (ปร.1)"}


def build_set(data, info=None,
              groups=("G", "A", "S", "SN", "EE", "M", "BOQ")) -> list:
    """Every sheet of the drawing set, numbered, with its title block."""
    info = dict(info or {})
    E = B.elements(data)
    if not E["floors"] or not E["footings"]:
        from core import wanic_dome_sheets as DS        # a job with the dome alone (owner 28 Dec)
        return DS.build(data, info) if "S" in groups or "A" in groups else []
    from core import wanic_fence as FE
    info.setdefault("fence", FE.fence_of(data))
    L = B.roof_lines(data)
    info.setdefault("roof_rects", (L or {}).get("rects") or [])
    area = sum(sl["room"]["w"] * sl["room"]["d"] for sl in B.room_slabs(E))
    info.setdefault("summary", [
        f"จำนวน {E['n']} ชั้น ความสูงชั้น {E['H']:.2f} ม.",
        f"พื้นที่ใช้สอยรวมประมาณ {area:,.2f} ตร.ม.",
        f"ห้องน้ำ {sum(1 for s in E['slabs'] if (s['room'].get('name') or '').startswith('ห้องน้ำ'))} ห้อง "
        f"ห้องนอน {sum(1 for s in E['slabs'] if (s['room'].get('name') or '').startswith('ห้องนอน'))} ห้อง",
        f"หลังคา {B.ROOF_TYPES.get(E['settings'].get('roof'), 'ไม่มี')} "
        f"ลาด {float(E['settings'].get('pitch') or 0):.0f}°"])
    codes = opening_codes(E)
    fcodes = finish_codes(E)
    # a bathroom with no fittings placed is drawn with the standard set for
    # its size (the drawings only — the model and the BOQ keep what is placed)
    from core import wanic_std_sheets as STD
    for k_, rm_ in bathrooms(E):
        if not any(f["floor"] == k_ and _inside(f["fx"], rm_) for f in E["fixtures"]):
            E["fixtures"] = list(E["fixtures"]) + STD.bath_fixtures(E, k_, rm_)
    plan: list = []                                  # (Sheet, painter)

    def add(group, title, fn, scale="1:100"):
        code = f"{group}-{sum(1 for s, _f in plan if s.group == group) + 1:02d}"
        sh = Sheet(code, title, scale, group)
        plan.append((sh, fn))

    floors = range(E["n"])
    if "A" in groups:
        from core import wanic_std_sheets as STD      # the standard sets' A-01 / A-02
        add("A", "สารบัญแบบ รายการวัสดุ",
            lambda sh, all_: STD.a_index(sh, all_, E, fcodes), "-")
        add("A", "รายการประกอบแบบ", lambda sh, _a: STD.a_spec(sh, E, info), "-")
        add("A", "ผังบริเวณ", lambda sh, _a: a_site(sh, E, info), "1:200")
        for k in floors:
            add("A", f"แปลนพื้นชั้น {k + 1}",
                lambda sh, all_, k=k: _set_scale(sh, a_floor(sh, E, k, codes,
                                                             fcodes, all_)))
        if L:
            add("A", "แปลนหลังคา", lambda sh, _a: a_roof(sh, E, L))
        for side in ((0, -1), (1, 0), (0, 1), (-1, 0)):     # one to a sheet, as the standard sets
            add("A", ELEV_NAMES[side],
                lambda sh, _a, side=side: a_elevations(sh, E, L, [side]))
        for k in floors:                              # one section to a sheet, as the standard sets
            for cut in section_cuts(E, k):
                add("A", f"รูปตัด {cut[2]}", lambda sh, _a, cut=cut: _set_scale(
                    sh, a_section_one(sh, E, L, cut, _a, info.get("simple_sections", True))))
        if info.get("axo_sections"):
            for title, paint in axo_sheets(data):
                add("A", title, paint, "-")
        from core import wanic_stair_sheets as STS
        for i, e in enumerate(STS.stairs_to_detail(E)):     # แบบขยายบันได ST.n: plans, then section + details
            add("A", f"แบบขยายบันได ST.{i + 1} (แปลน)",
                lambda sh, _a, e=e, n_=i + 1: STD.a_stair_plans(sh, E, e, n_, _a), "1:50")
            add("A", f"แบบขยายบันได ST.{i + 1} (รูปตัด)",
                lambda sh, _a, e=e, n_=i + 1: STD.a_stair_section(sh, E, e, n_), "ตามระบุ")
        if E["openings"]:                              # the standard's cards, eight to a sheet
            cards = STD.opening_cards(E, codes)
            for i in range(0, len(cards), 8):
                add("A", "แบบขยายประตู แบบขยายหน้าต่าง" + (f" ({i // 8 + 1})" if len(cards) > 8 else ""),
                    lambda sh, _a, cc=cards[i:i + 8]: STD.a_openings(sh, E, codes, cc), "1:50")
            add("A", "ตารางประตู-หน้าต่าง วัสดุตกแต่ง",
                lambda sh, _a: a_schedules(sh, E, codes, fcodes), "1:50")
        if any((s["room"].get("name") or "").startswith("ห้องน้ำ")
               for s in E["slabs"]):
            n_wc = 1
            for grp in STD.bath_groups(E):              # one sheet per kind of bathroom, 1:25
                names = ", ".join(f"WC.{n_wc + i}" for i in range(len(grp)))
                add("A", f"แบบขยายห้องน้ำ {names}",
                    lambda sh, _a, g=grp, n0=n_wc: _set_scale(sh, STD.a_bath_plan(sh, E, g, codes, n0, _a)), "1:25")
                lay_ = STD.bath_section_layout(E, grp)
                no_ = 1
                for sides_ in lay_:                      # ① ② together, or a sheet each for a big room
                    nums_ = list(range(no_, no_ + len(sides_)))
                    add("A", f"รูปตัดห้องน้ำ {names}" + (f" ({no_})" if len(lay_) > 1 else ""),
                        lambda sh, _a, g=grp, n0=n_wc, sd=sides_, nm=nums_: _set_scale(
                            sh, STD.a_bath_sections(sh, E, g, n0, sd, nm)), "1:25")
                    no_ += len(sides_)
                n_wc += len(grp)
            baths = bathrooms(E)
            for i in range(0, len(baths), 2):
                add("A", "รูปด้านภายในห้องน้ำ" + (f" ({i // 2 + 1})" if len(baths) > 2 else ""),
                    lambda sh, _a, rr=baths[i:i + 2]: a_bath_elevations(sh, E, rr), "1:50")
        from core import wanic_porch as PO_
        if any(p_.get("steps") for p_ in PO_.porch_of(data)):     # the standard's ST.1/ST.2 entry steps
            add("A", "แบบขยายบันไดหน้าบ้าน", lambda sh, _a: STD.a_porch_steps(sh, data, E), "ตามระบุ")
        if E["n"] >= 2 and E["stairs"]:                  # the guard rail round the stair opening
            add("A", "แบบขยายราวกันตก", lambda sh, _a: STD.a_guardrail(sh, E), "1:25")
        if info.get("fence"):
            add("A", "แบบขยายรั้วและประตูรั้ว", lambda sh, _a: a_fence(sh, E, info["fence"]), "1:25")
        if _carport_box(E) is not None:
            add("A", "แบบขยายโรงจอดรถ", lambda sh, _a: a_carport(sh, E), "1:75")
        from core import wanic_dome_sheets as DS_      # โดมคลุมสนามกีฬา (owner 28 Dec)
        DS_.sheets(data, lambda g_, t_, f_, s_="1:100": add(g_, t_, f_, s_) if g_ == "A" else None)
        from core import wanic_boxing_sheets as BXS_   # ค่ายมวย (owner 29 Dec)
        BXS_.sheets(data, lambda g_, t_, f_, s_="1:100": add(g_, t_, f_, s_) if g_ == "A" else None)
        from core import wanic_fire_stair as FSS_      # บันไดหนีไฟเหล็กด้านหลังตึกแถว (owner 29 Dec)
        FSS_.sheets(data, lambda g_, t_, f_, s_="1:50": add(g_, t_, f_, s_) if g_ == "A" else None)
        if L:
            add("A", "แบบขยายเชิงชาย ฝ้าชายคา โครงถักหลังคา",
                lambda sh, _a: detail_eave_truss(sh, E, L), "1:20")
        add("A", "ข้อกำหนดความปลอดภัยในการก่อสร้าง อุปกรณ์ดับเพลิง",
            lambda sh, _a: a_safety(sh, E), "ตามระบุ")
    if "S" in groups:
        add("S", "สารบัญแบบ รายการประกอบแบบโครงสร้าง",
            lambda sh, all_: s_index(sh, all_, E), "-")
        add("S", "แปลนฐานราก", lambda sh, _a: s_foundation(sh, E))
        for lvl in range(E["n"] + 1):
            title = "แปลนคานคอดิน พื้นชั้น 1" if lvl == 0 else \
                "แปลนคานหลังคา" if lvl == E["n"] else \
                f"แปลนคาน พื้นชั้น {lvl + 1}"
            add("S", title, lambda sh, _a, lvl=lvl: s_beams(sh, E, lvl))
        if L:
            add("S", "แปลนโครงหลังคา", lambda sh, _a: s_roof_frame(sh, E, L))
        from core import wanic_dome_sheets as DS_      # โดมคลุมสนามกีฬา (owner 28 Dec)
        DS_.sheets(data, lambda g_, t_, f_, s_="1:100": add(g_, t_, f_, s_) if g_ == "S" else None)
        from core import wanic_boxing_sheets as BXS_
        BXS_.sheets(data, lambda g_, t_, f_, s_="1:100": add(g_, t_, f_, s_) if g_ == "S" else None)
        add("S", "ตารางฐานราก เสา คาน พื้น",
            lambda sh, _a: _set_scale(sh, STD.s_schedules_std(sh, E)), "1:20")
        add("S", "แบบขยายเหล็กเสริมฐานรากและคาน",
            lambda sh, _a: s_rebar_details(sh, E), "ตามระบุ")
        from core import wanic_struct_sheets as SS
        fmarks = sorted({f["mark"] for f in E["footings"]})
        for i_ in range(0, len(fmarks), 2):             # two footings a sheet (the original)
            add("S", "รายละเอียดฐานราก " + " ".join(fmarks[i_:i_ + 2]),
                lambda sh, _a, ms=fmarks[i_:i_ + 2]: _set_scale(sh, STD.s_footings_std(sh, E, ms)), "1:25")
        # รายละเอียดเสา: in ตารางเสา (S-07), as the standard set — no sheet of its own
        add("S", "รายละเอียดพื้น รอยต่อเสา ครีบ คสล.", lambda sh, _a: _set_scale(sh, STD.s_slab_std(sh, E)), "1:20")
        if any(B.is_precast(E["lib"].get(sl["mark"], {})) for sl in E["slabs"]):   # the standard's S-13/S-14
            add("S", "ขยายการวางพื้นสำเร็จรูป", lambda sh, _a: _set_scale(sh, STD.s_precast_std(sh, E)), "1:15")
        from core import wanic_stair_sheets as STS
        for i, e in enumerate(STS.stairs_to_detail(E)):     # one flight a sheet (the standard's S-14, S-15)
            nfl = len(B.stair_layout(e["st"], E["settings"])["flights"])
            for fi in range(nfl):
                add("S", f"รายละเอียดบันได คสล. ST.{i + 1}" + (f" ช่วงที่ {fi + 1}" if nfl > 1 else ""),
                    lambda sh, _a, e=e, fi=fi, no=i + 1: _set_scale(sh, STS.s_stair_flight(sh, E, e, fi, no)), "1:20")
        for lines in SS.beam_sheets(E):
            add("S", "รายละเอียดคาน", lambda sh, _a, lines=lines: SS.s_beam_details(sh, E, lines), "1:30")
        add("S", "รายละเอียดการเสริมเหล็กคานทั่วไป", lambda sh, _a: SS.s_typical_beam(sh, E), "1:50")
        add("S", "สรุปตารางตัดเหล็ก", lambda sh, _a: s_cutting(sh, E), "-")
        from core import wanic_steel_sheets as ST
        if ST.has_steel(data):
            add("S", "มาตรฐานงานเชื่อม", lambda sh, _a: ST.s_weld_standard(sh, E), "-")
            add("S", "รอยต่อเหล็กรูปพรรณ แผ่นรองเสา ส้นโครง Truss",
                lambda sh, _a: ST.s_steel_connections(sh, E, data), "ตามระบุ")
    if "SN" in groups:
        from core import wanic_std_sn as SNS                 # the standard's SN-01..SN-03
        add("SN", "สารบัญแบบและสัญลักษณ์ระบบสุขาภิบาล", lambda sh, all_: SNS.sn_index_std(sh, all_, E), "-")
        add("SN", "รายการประกอบแบบ (แผ่นที่ 1)", lambda sh, _a: SNS.sn_spec(sh, E, 1), "-")
        add("SN", "รายการประกอบแบบ (แผ่นที่ 2)", lambda sh, _a: SNS.sn_spec(sh, E, 2), "-")
        add("SN", "ไดอะแกรมระบบสุขาภิบาลแนวดิ่ง", lambda sh, _a: SNS.sn_riser(sh, E), "ไม่ตามมาตราส่วน")
        for k in floors:
            add("SN", f"แปลนระบบสุขาภิบาลชั้น {k + 1}",
                lambda sh, _a, k=k: SNS.sn_plan_std(sh, E, k))
        bl = D_bathrooms = bathrooms(E)
        for i_ in range(0, len(bl), 2):                     # SN-07: the bathrooms at 1:50, two a sheet
            add("SN", "แบบขยายระบบสุขาภิบาลห้องน้ำ" + (f" ({i_ // 2 + 1})" if len(bl) > 2 else ""),
                lambda sh, _a, its=bl[i_:i_ + 2], n0=i_ + 1: _set_scale(sh, SNS.sn_bath_std(sh, E, its, n0) or 50), "1:50")
        add("SN", "แบบขยายการติดตั้งท่อ (แผ่นที่ 1)", lambda sh, _a: SNS.sn_fixture_details(sh, E), "ไม่ตามมาตราส่วน")
        add("SN", "แบบขยายการติดตั้งท่อ (แผ่นที่ 2)", lambda sh, _a: SNS.sn_drain_details(sh, E), "ไม่ตามมาตราส่วน")
        add("SN", "แบบขยายและตารางระยะการแขวนท่อ", lambda sh, _a: SNS.sn_hangers(sh, E), "ไม่ตามมาตราส่วน")
        add("SN", "แบบขยายถังบำบัด บ่อพัก ฟลอร์เดรน", lambda sh, _a: sn_details(sh, E), "1:20")
        add("SN", "แบบขยายบ่อดักไขมัน บ่อพักตะแกรง", lambda sh, _a: sn_traps(sh, E), "1:10")
        add("SN", "ภาพ 3 มิติ การต่อท่อน้ำดี ท่อน้ำเสีย ถังบำบัด",
            lambda sh, _a: sn_iso(sh, data, E), "-")
    if "EE" in groups:
        from core import wanic_std_ee as EES                 # the standard's EE-01, EE-02
        add("EE", "สารบัญแบบงานระบบไฟฟ้า สัญลักษณ์ และรายละเอียดข้อกำหนด",
            lambda sh, all_: EES.ee_index_std(sh, all_, E), "-")
        add("EE", "รายละเอียดแผงเมนสวิตช์", lambda sh, _a: EES.ee_panel_std(sh, E), "ไม่ตามมาตราส่วน")
        add("EE", "ไดอะแกรมไฟฟ้าแนวดิ่งและตารางโหลด", lambda sh, _a: EES.ee_riser_std(sh, E), "ไม่ตามมาตราส่วน")
        for k in floors:                                     # the standard: the lighting plans, then the sockets
            add("EE", f"แปลนไฟฟ้าแสงสว่าง ชั้น {k + 1}", lambda sh, _a, k=k: EES.ee_light_plan(sh, E, k))
        for k in floors:
            add("EE", f"แปลนเต้ารับไฟฟ้า ชั้น {k + 1}", lambda sh, _a, k=k: EES.ee_power_plan(sh, E, k))
    if "M" in groups:
        from core import wanic_std_m as MS                  # the standard's M-01, M-02
        for k in floors:
            add("M", f"ตำแหน่งเครื่องปรับอากาศและพัดลมระบายอากาศ ชั้น {k + 1}",
                lambda sh, _a, k=k: MS.m_plan_std(sh, E, k))
    if info.get("takeoff_pages"):
        # แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ (owner, 2 Dec): behind every plan, what was taken off for it
        from core import wanic_takeoff_pages as TP
        cache = TP.Cache(data, E)
        plan2 = []
        for sh_, fn_ in plan:
            plan2.append((sh_, fn_))
            if TP.groups_of(sh_.title):
                tsh = Sheet(sh_.code + "ก", f"รายการวัสดุที่ถอดได้ — {sh_.title}", "-", sh_.group)
                plan2.append((tsh, lambda s__, _a, t=sh_.title: TP.page(s__, cache, t)))
                if TP.plan_kind(sh_.title):
                    wsh = Sheet(sh_.code + "ข", f"ตำแหน่งในอาคาร — {sh_.title}", "-", sh_.group)
                    plan2.append((wsh, lambda s__, _a, t=sh_.title: TP.where_page(s__, cache, t)))
                # owner, 2 Dec: a picture of every item — its bars in 3-D and its section
                from core import wanic_takeoff_pics as TPX
                for part in range(TPX.pages_for(sh_.title, cache)):
                    psh = Sheet(sh_.code + "ค" + (str(part + 1) if part else ""), f"รูปประกอบรายการ — {sh_.title}"
                                + (f" ({part + 1})" if part else ""), "-", sh_.group)
                    plan2.append((psh, lambda s__, _a, t=sh_.title, pt=part: TPX.page(s__, cache, t, pt)))
        plan[:] = plan2
    sheets = [s for s, _f in plan]
    for i, s in enumerate(sheets, 1):
        s.number = i
    pic = info.get("plan_picture")
    side = Side3D(data, E) if info.get("side3d") else None
    global _AREA_OVERRIDE, _SCALE_FIX, _LAST_SCALE
    # «2D + 3D» (owner, 27 Nov): the 2-D drawing at 1:100 takes the room it needs on the left, the
    # 3-D view the rest (smaller is fine)
    xs_, ys_ = grids(E)
    ext_w = (max(xs_) - min(xs_)) if xs_ else 10.0
    ext_h = (max(ys_) - min(ys_)) if ys_ else 8.0
    _SCALE_FIX = 100 if side is not None else None
    prog = info.get("progress")                      # owner 27 Dec: the export window showed nothing for minutes
    for i_, (s, fn) in enumerate(plan):
        if callable(prog):
            prog(i_, len(plan), s.title)
        view = side.view_for(s) if side is not None else None
        if view is not None:
            x0, y0, x1, y1 = drawing_area()
            W = x1 - x0
            side_el = s.title.startswith(("รูปด้านซ้าย", "รูปด้านขวา"))
            need = (ext_h if side_el else ext_w) * 10.0 + 55.0      # mm at 1:100 + the dimensions
            mid = x0 + min(max(need, W * 0.45), W - 95.0)
            n0 = len(s.items)
            keep = dict(s.__dict__)
            _AREA_OVERRIDE = (x0, y0, mid - 3, y1)
            _LAST_SCALE = None
            try:
                fn(s, sheets)
            finally:
                _AREA_OVERRIDE = None
            if (_LAST_SCALE or 100) > 100 or \
                    any(px > mid - 1.0 for px, _py in _item_points(_Items(s.items[n0:]))):
                # the 2-D work does not fit the left half (fixed-place
                # details, tables): draw it full width as before, with the
                # small 3-D picture in its corner — nothing rides over it
                s.__dict__.clear()
                s.__dict__.update(keep)
                s.items = s.items[:n0]
                fn(s, sheets)
                box = free_box(s, ((130.0, 90.0), (110.0, 75.0), (90.0, 62.0)))
                if box is not None:
                    s.rect(*box, "frame", 0.25)
                    side.draw(s, view, box)
                elif pic:
                    inset_picture(s, pic)
                frame(s, info, len(sheets))
                continue
        if view is not None:
            sh_line = s.line
            sh_line((mid, y0 + 2), (mid, y1 - 2), "text", 0.18)
            side.draw(s, view, (mid + 3, y0, x1, y1))
        else:
            fn(s, sheets)
            if pic:
                inset_picture(s, pic)
        frame(s, info, len(sheets))
    _SCALE_FIX = None
    for s in sheets:
        keep_inside(s)
    boq = build_boq(data, info) if "BOQ" in groups else []
    front = []
    if "G" in groups and (sheets or boq):
        cover = Sheet("ปก", "ปกแบบ", "-", "G")
        cover.number = 0
        g_cover(cover, E, info, sheets, boq)
        toc = Sheet("สารบัญ", "สารบัญแบบ", "-", "G")
        toc.number = 0
        g_contents(toc, E, info, sheets, boq)
        front = [cover, toc]
    return front + sheets + boq


class _Items:
    """A bare holder of drawn items (for _item_points on part of a sheet)."""

    def __init__(self, items):
        self.items = items


def _item_points(sh):
    """Points every drawn item touches (text: its approximate extent)."""
    pts = []
    for it in sh.items:
        k = it[0]
        if k == "line":
            x0, y0, x1, y1 = it[1]
            pts += [(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) for t in (0, 0.25, 0.5, 0.75, 1)]
        elif k in ("poly", "fill"):
            ps = list(it[1])
            for a, b in zip(ps, ps[1:] + ps[:1]):
                pts += [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                        for t in (0, 0.25, 0.5, 0.75)]
        elif k in ("circle", "arc"):
            x, y, r = it[1][:3]
            pts += [(x - r, y), (x + r, y), (x, y - r), (x, y + r)]
        elif k == "text":
            (x, y), txt, h, al = it[1], it[2], it[3], it[4]
            w = 0.55 * h * len(txt)
            x0 = x - w if al == "right" else x - w / 2 if al == "center" else x
            pts += [(x0 + w * t, y + h * 0.5) for t in (0, 0.25, 0.5, 0.75, 1)]
        elif k == "image":
            x0, y0, x1, y1 = it[1]
            pts += [(x0, y0), (x1, y1), (x0, y1), (x1, y0), ((x0 + x1) / 2, (y0 + y1) / 2)]
    return pts


def free_box(sh, sizes):
    """The first free corner box (largest first) of the drawing area that
    nothing on the sheet is drawn in: (x0, y0, x1, y1) or None."""
    X0, Y0, X1, Y1 = drawing_area()
    pts = _item_points(sh)
    for w, h in sizes:
        for cx, cy in ((X1 - w - 2, Y1 - h - 14), (X0 + 2, Y1 - h - 2),
                       (X1 - w - 2, Y0 + 16), (X0 + 2, Y0 + 2)):
            box = (cx - 1.5, cy - 1.5, cx + w + 1.5, cy + h + 1.5)
            if any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in pts):
                continue
            return (cx, cy, cx + w, cy + h)
    return None


def inset_picture(sh, data: bytes, sizes=((100.0, 56.0), (80.0, 45.0), (64.0, 36.0))):
    """The 3D picture of the building in a free corner of a drawing sheet
    (the first corner, largest size first, that nothing else is drawn in).
    Returns the box or None when the sheet has no room."""
    if not data or sh.group in ("G", "BOQ"):
        return None
    X0, Y0, X1, Y1 = drawing_area()
    pts = _item_points(sh)
    for w, h in sizes:
        h_all = h + 5.0                          # the caption under it
        for cx, cy in ((X1 - w - 2, Y1 - h_all - 14), (X0 + 2, Y1 - h_all - 2),
                       (X1 - w - 2, Y0 + 16), (X0 + 2, Y0 + 2)):
            box = (cx - 1.5, cy - 1.5, cx + w + 1.5, cy + h_all + 1.5)
            if any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in pts):
                continue
            pic = (cx, cy + 5.0, cx + w, cy + 5.0 + h)
            sh.items.insert(0, ("image", pic, "image", data))
            sh.rect(*pic, "frame", 0.25)
            sh.text((cx + w / 2, cy + 1.2), "ภาพทัศนียภาพ 3 มิติ (ประกอบแบบ)", 2.0,
                    "center", "text")
            return pic
    return None


# ---------------------------------------------------------------------------
# Detail sheets like the standard sets: materials, eave & truss, single
# line diagram, sanitary details
# ---------------------------------------------------------------------------

def a_materials(sh, E, fcodes):
    """รายการวัสดุ: floors (พ), walls (ผ), ceilings (ฝ), trims, the roof —
    each with its code and description, as on the standard sets."""
    s = E["settings"]
    x0, y0, x1, y1 = drawing_area()
    sh.text((x0 + 85, y1 - 6), "รายการวัสดุประกอบแบบ", 4.0, "center", "text", True)
    rows = [("พื้น", "")]
    for code, (tag, name) in fcodes.items():
        rows.append((tag, clip(name, 70)))
    rows.append(("ผนัง", ""))
    for i, ext in enumerate((True, False), 1):
        sp = B.wall_spec(s, ext)
        rows.append((f"ผ{i}", f"{'ผนังภายนอก' if ext else 'ผนังภายใน'} {sp['name']} "
                              f"ฉาบปูนเรียบ {sp['po' if ext else 'pi'] * 100:g} ซม. ทาสีน้ำอะครีลิค"))
    if any(CAT.finish_of(sl["room"])["wall_tile"] for sl in E["slabs"]):
        rows.append(("ผ3", "ผนังบุกระเบื้องเซรามิค (ห้องน้ำ/ครัว) ตามความสูงที่ระบุในแบบขยาย"))
    rows.append(("ฝ้าเพดาน", ""))
    for i, (key, (name, lab, frame, sub, main)) in enumerate(B.CEILING_TYPES.items(), 1):
        rows.append((f"ฝ{i}", f"{name} ลวด/สตัดแขวน @{main:.2f} ม."))
    rows.append((f"ฝ{len(B.CEILING_TYPES) + 1}",
                 "ฝ้าชายคาระแนงไม้เทียมเว้นร่อง + มุ้งกันแมลง โครงซีลาย สตัดแขวนใต้จันทัน"))
    rows.append(("บัว", ""))
    if s.get("skirting"):
        rows.append(("บ1", B.SKIRTING_TYPES.get(s.get("skirting_type", "ceramic"),
                                               B.SKIRTING_TYPES["ceramic"])[0]))
    if s.get("cornice"):
        rows.append(("บ2", B.CORNICE[0]))
    rows.append(("หลังคา", ""))
    tile = CAT.roof_tile(s)[1]["name"]
    rows.append(("ล1", f"{tile} ลาด {float(s.get('pitch') or 0):.0f}° บนแป {s['purlin']}"))
    rows.append(("ล2", f"โครงหลังคาเหล็ก: อกไก่/ตะเฆ่ {s['ridge']} จันทัน {s['rafter']} "
                       f"อะเส/ขื่อ {s['tiebeam']} ตุ๊กตา {s.get('strut', '-')}"))
    rows.append(("ล3", "เชิงชาย + ทับเชิงชาย ไม้สำเร็จรูป 1\"×8\" + 1\"×6\" ปิดนก PVC"))
    y = y1 - 12
    cols = [("สัญลักษณ์", 26, "center"), ("รายการวัสดุ", 190, "left")]
    out = []
    for tag, desc in rows:
        out.append((tag if desc else f"[{tag}]", desc))
    table(sh, x0, y, cols, out, 2.3, 6.0)
    # symbols on the right
    xs = x0 + 232
    sh.text((xs, y1 - 6), "สัญลักษณ์ประกอบแบบ", 3.6, "left", "text", True)
    yy = y1 - 18
    items = [("grid", "แนวเสา (กริด) ระยะศูนย์กลางถึงศูนย์กลาง"),
             ("level", "ระดับ (เมตร) ±0.00 = ระดับพื้นชั้น 1"),
             ("cut", "รูปตัดอาคาร ก-ก ข-ข (หัวลูกศรชี้ทางมอง)"),
             ("door", "ป1 รหัสประตู · น1 รหัสหน้าต่าง"),
             ("hatch", "ผนังก่ออิฐฉาบปูน (แรเงา) / คอนกรีตตัด (ทึบ)")]
    for kind, desc in items:
        if kind == "grid":
            sh.circle((xs + 4, yy + 1), 2.6, "grid", 0.25)
            sh.text((xs + 4, yy), "1", 2.4, "center", "grid")
        elif kind == "level":
            _level(sh, (xs + 4, yy), 0.0, "", left=False)
        elif kind == "cut":
            sh.circle((xs + 4, yy + 1), 2.8, "text", 0.35)
            sh.text((xs + 4, yy), "ก", 2.6, "center", "text", True)
        elif kind == "door":
            sh.text((xs + 1, yy), "ป1", 2.6, "left", "text", True)
        else:
            sh.fill([(xs, yy - 1), (xs + 8, yy - 1), (xs + 8, yy + 3), (xs, yy + 3)], "hatch", 0.85)
        sh.text((xs + 14, yy), desc, 2.3)
        yy -= 9


def detail_eave_truss(sh, E, L):
    """แบบขยายเชิงชาย-ฝ้าชายคา (1:20) and the roof truss (1:50): the ring
    beam, column-head plate and J-bolts, wall plate, rafter, purlins, tile,
    fascia, soffit with its frame and hangers; the truss with tie, ridge
    beam, king post, struts and braces."""
    s = E["settings"]
    x0, y0, x1, y1 = drawing_area()
    tan = math.tan(math.radians(float(s.get("pitch") or 30)))
    ov = float(s.get("overhang") or 0.6)
    # --- eave detail, 1:20 -------------------------------------------------
    k = 1000.0 / 20
    ox, oy = x0 + 95, y0 + 100

    def P(u, z):
        return (ox + u * k, oy + z * k)

    def R(u0, z0, u1, z1, layer="cut", w=0.35, fill=None):
        pts = [P(u0, z0), P(u1, z0), P(u1, z1), P(u0, z1)]
        if fill is not None:
            sh.fill(pts, "hatch", fill)
        sh.poly(pts, layer, w)
    lib = E["lib"]
    bh = float(lib["RB1"]["h"])
    half = float(lib["C1"]["b"]) / 2
    R(-half, -bh, half, 0.0, fill=0.75)                    # ring beam
    R(-half, -bh - 0.8, half, -bh, "cut", 0.25)             # column below
    sp = B.wall_spec(s, True)
    R(-half + sp["po"], -bh - 0.8, -half + sp["po"] + sp["t"], -bh, "cut", 0.25, 0.9)
    R(-0.10, -0.009, 0.10, 0.0, "struct", 0.35, 0.3)        # head plate
    for u in (-0.05, 0.05):
        sh.line(P(u, 0.05), P(u, -0.60), "struct", 0.25)
        sh.line(P(u, -0.60), P(u + (0.08 if u < 0 else -0.08), -0.60), "struct", 0.25)
    ph = 0.15
    R(-0.0325, 0.0, 0.0325, ph, "struct", 0.35, 0.5)          # wall plate (C150)
    # rafter line: underside through (0, ph), rising inward (to the left: −u = inside)
    ru = [(-1.6, ph + 1.6 * tan), (ov + 0.05, ph - (ov + 0.05) * tan)]
    sh.line(P(*ru[0]), P(*ru[1]), "struct", 0.5)
    rd = 0.15 / math.cos(math.atan(tan))
    sh.line(P(ru[0][0], ru[0][1] + rd), P(ru[1][0], ru[1][1] + rd), "struct", 0.5)
    # purlins at the batten gauge, tiles over them
    gauge = float(s.get("purlin_sp") or 0.32) * math.cos(math.atan(tan))
    u = ov - 0.05
    while u > -1.55:
        zt = ph - u * tan + rd
        R(u - 0.0225, zt, u + 0.0225, zt + 0.075, "struct", 0.25)
        u -= gauge
    sh.line(P(-1.6, ph + 1.6 * tan + rd + 0.10), P(ov + 0.05, ph - (ov + 0.05) * tan + rd + 0.10),
            "roof", 0.7)
    # fascia at the eave and the soffit under it
    ze = ph - ov * tan + rd
    R(ov, ze - 0.20, ov + 0.025, ze, "cut", 0.35, 0.6)
    zs = ze - 0.20
    R(half, zs, ov, zs + 0.008, "cut", 0.35, 0.4)
    R(half, zs + 0.008, ov, zs + 0.032, "struct", 0.18)
    for uh in (half + 0.25, (half + ov) / 2 + 0.1):
        zr = ph - uh * tan
        if zr > zs + 0.05:
            sh.line(P(uh, zs + 0.032), P(uh, zr), "struct", 0.25)
    notes = [((ov - 0.3, ph - (ov - 0.3) * tan + rd + 0.10),
              "กระเบื้อง " + CAT.roof_tile(s)[1]["name"].split(" (")[0]),
             ((-0.6, ph + 0.6 * tan + rd + 0.04), f"แป {s['purlin']} หันปากขึ้นอกไก่"),
             ((-0.9, ph + 0.9 * tan + 0.07), f"จันทัน {s['rafter']}"),
             ((ov + 0.012, ze - 0.10), "เชิงชาย + ทับเชิงชาย ไม้สำเร็จรูป 1\"×8\" + 1\"×6\""),
             (((half + ov) / 2, zs + 0.004), "ฝ้าชายคาระแนงไม้เทียม เว้นร่อง + มุ้งกันแมลง"),
             (((half + ov) / 2 + 0.1, zs + 0.10), "โครงซีลาย @0.60 ม. สตัดแขวน Ø6 มม. ใต้จันทัน"),
             ((0.0, ph / 2), f"อะเส {s['wallplate']}"),
             ((0.08, -0.005), "เพลทหัวเสา 200×200×9 มม."),
             ((0.05, -0.40), "J-bolt 4-DB12 ฝังในเสา 0.60 ม. งอขอ 8 ซม."),
             ((-half / 2, -bh / 2), "คานรัดรอบ ค.ส.ล. (RB1)")]
    # the labels in one column, each at its point's height (pushed down to keep
    # the gap) — the leaders never cross, as the original
    tx_ = P(ov, 0)[0] + 30
    last = None
    for (u, z), t in sorted(notes, key=lambda n: -P(*n[0])[1]):
        p_ = P(u, z)
        ty_ = p_[1] if last is None else min(p_[1], last - 6.0)
        last = ty_
        sh.circle(p_, 0.5, "text", 0.18)
        sh.line(p_, (tx_ - 3, ty_), "text", 0.13)
        sh.line((tx_ - 3, ty_), (tx_ + len(t) * 1.15, ty_), "text", 0.13)
        sh.text((tx_, ty_ + 0.8), t, 2.1, "left", "text")
    # the overhang from the column's axis to the fascia, the axis and its bubble
    yd = P(0, -bh - 0.8)[1] - 6
    sh.line(P(0, ph + 0.4), (P(0, 0)[0], yd - 4), "grid", 0.13, True)
    sh.line((P(0, 0)[0], yd), (P(ov + 0.025, 0)[0], yd), "dim", 0.13)
    for xq in (P(0, 0)[0], P(ov + 0.025, 0)[0]):
        sh.line((xq - 0.7, yd - 0.7), (xq + 0.7, yd + 0.7), "dim", 0.25)
        sh.line((xq, yd - 1.2), (xq, yd + 1.2), "dim", 0.13)
    sh.line((P(ov + 0.025, 0)[0], yd + 1.2), P(ov + 0.025, ze - 0.2), "dim", 0.1, True)
    sh.text(((P(0, 0)[0] + P(ov, 0)[0]) / 2, yd + 0.9), mm(ov), 2.2, "center", "dim")
    sh.circle((P(0, 0)[0], yd - 8), 3.2, "grid", 0.25)
    from core import wanic_std_sheets as STD
    STD.caption_marks(sh, (ox - 60, y0 + 14), "แบบขยาย เชิงชาย ฝ้าชายคา และหัวเสา", "1:20", None, None, 120.0)
    cxr = ox - 60 + 126
    sh.circle((cxr, y0 + 15), 3.8, "text", 0.3)
    sh.line((cxr - 3.8, y0 + 15), (cxr + 3.8, y0 + 15), "text", 0.2)
    sh.text((cxr, y0 + 15.7), "R1", 2.2, "center", "text", True)
    # --- truss, 1:50 --------------------------------------------------------
    if s.get("roof") in ("shed", "mini1", "mini3", "flat") or not (L and L.get("ridge")):
        return                                       # one slope, no ridge: rafters on the beams, no truss (29 Dec)
    W = 0.0
    if L and L.get("tie"):
        a, b = L["tie"][0]
        W = math.dist(a[:2], b[:2])
    W = W or 6.0
    k2 = 1000.0 / 75
    tx, ty = x0 + 270, y0 + 150

    def Q(u, z):
        return (tx + u * k2, ty + z * k2)
    half_in = W / 2
    hr = (half_in + ov) * tan
    sh.line(Q(-half_in, 0.0), Q(half_in, 0.0), "struct", 0.5)              # tie
    sh.line(Q(-half_in, 0.15), Q(half_in, 0.15), "struct", 0.25)
    sh.line(Q(-half_in - ov, -ov * tan + 0.15), Q(0, hr - ov * tan + 0.15), "struct", 0.5)
    sh.line(Q(half_in + ov, -ov * tan + 0.15), Q(0, hr - ov * tan + 0.15), "struct", 0.5)
    sh.line(Q(0, 0.30), Q(0, hr - ov * tan), "struct", 0.4)               # king post
    sh.rect(*Q(-0.04, 0.15), *Q(0.04, 0.30), "struct", 0.25)               # ridge beam
    for side in (-1, 1):
        q = side * half_in / 2
        zt = (half_in - abs(q)) * tan + 0.15 - 0.15
        sh.line(Q(q, 0.15), Q(q, zt), "struct", 0.35)                       # strut
        sh.line(Q(0, 0.35), Q(q, zt - 0.05), "struct", 0.35)                # brace
        sh.text(Q(q + 0.1 * side, zt / 2), "ตุ๊กตา", 2.0, "left" if side > 0 else "right")
    for side in (-1, 1):
        sh.rect(*Q(side * half_in - 0.1, -0.4), *Q(side * half_in + 0.1, 0.0), "cut", 0.35)
    sh.text(Q(0.15, hr / 2), "ดั้ง", 2.0)
    sh.text(Q(half_in / 4, 0.55), "ค้ำยัน", 2.0)
    sh.text(Q(-half_in + 0.3, -0.35), f"ขื่อ {s['tiebeam']}", 2.0)
    sh.text(Q(-0.6, hr - ov * tan + 0.45), f"อกไก่ {s['ridge']}", 2.0)
    STD.caption_marks(sh, (tx - 55, ty - 22), "รูปโครงถักหลังคา (ดั้ง ตุ๊กตา ค้ำยัน)", "1:75", None, None, 110.0)


def ee_single_line(sh, E):
    """ผังวงจรไฟฟ้า (single line diagram): the meter, the main breaker with
    its earth-leakage device, and every circuit with its breaker, wire and
    load — from the room services the 3D and the BOQ use."""
    from core import wanic_mep as MEP
    x0, y0, x1, y1 = drawing_area()
    rooms = MEP.plan({}, E)
    circ = []
    lights = sum(r["lights"] for r in rooms)
    outs = sum(r["outlets"] for r in rooms)
    for i in range(max(1, math.ceil(lights / 10))):
        n = min(10, lights - i * 10)
        circ.append((f"แสงสว่าง {i + 1}", "1P 16 A", "THW 2×1.5 ตร.มม.", f"{n} จุด", n * 18))
    for i in range(max(1, math.ceil(outs / 8))):
        n = min(8, outs - i * 8)
        circ.append((f"เต้ารับ {i + 1}", "1P 20 A", "THW 2×2.5 + G 2.5", f"{n} จุด", n * 180))
    for r in rooms:
        if r["ac"]:                                   # วงจรเฉพาะ: the size the room's own settings or the rule give
            w_ = r.get("ac_wire") or MEP.ac_wire(r["ac"])
            circ.append((f"แอร์ {r['room'].get('name') or ''}", MEP.WIRES.get(w_, "1P 20 A"),
                         f"THW 2×{w_:g} + G {w_:g}", f"{r['ac']:,} BTU", int(r['ac'] / 9)))
        if r["heater"]:
            w_ = r.get("heater_wire") or 6
            watts = int(r.get("heater_w") or MEP.HEATER_W)
            circ.append((f"น้ำอุ่น {r['room'].get('name') or ''}", MEP.WIRES.get(w_, "1P 32 A"),
                         f"THW 2×{w_:g} + G {w_:g}", f"{watts:,} W", watts))
    total = sum(c[4] for c in circ)
    amp = total / 220 * 0.8
    meter = "15(45) A" if amp <= 30 else "30(100) A" if amp <= 75 else "50(150) A"
    main = next((f"2P {c} A" for c in (32, 50, 63, 80, 100, 125) if c >= amp * 1.1), "2P 150 A")
    sh.text((x0 + 10, y1 - 8), "ผังวงจรไฟฟ้า (SINGLE LINE DIAGRAM)", 4.0, "left", "text", True)
    bx = x0 + 30
    top = y1 - 25
    sh.circle((bx, top), 5, "elec", 0.35)
    sh.text((bx, top - 1), "kWh", 2.4, "center", "elec", True)
    sh.text((bx + 8, top - 1), f"มิเตอร์ กฟภ./กฟน. {meter} 1 เฟส 2 สาย", 2.3)
    sh.line((bx, top - 5), (bx, top - 18), "elec", 0.5)
    sh.rect(bx - 4, top - 26, bx + 4, top - 18, "elec", 0.35)
    sh.text((bx + 8, top - 23), f"เมนเบรกเกอร์ {main} + RCBO 30 mA (ตู้คอนซูมเมอร์ยูนิต)", 2.3)
    mw_, ew_, pipe_ = {"15(45) A": (16, 10, '1"'), "30(100) A": (35, 16, '1¼"')}.get(meter, (50, 16, '1½"'))
    sh.text((bx + 8, top - 28), f"สายเมน THW 2×{mw_} ตร.มม. + G {ew_} ในท่อ IMC Ø {pipe_}  · หลักดิน 5/8\"×2.40 ม.", 2.1)
    bus = top - 34
    sh.line((bx, top - 26), (bx, bus), "elec", 0.5)
    xe = bx + 30 + 46 * max(len(circ) - 1, 1)
    xe = min(xe, x1 - 20)
    step = (xe - bx - 30) / max(len(circ) - 1, 1)
    sh.line((bx, bus), (xe, bus), "elec", 0.7)
    for i, (name, cb, wire, load, va) in enumerate(circ):
        cx = bx + 30 + step * i
        sh.line((cx, bus), (cx, bus - 8), "elec", 0.35)
        sh.rect(cx - 2.5, bus - 14, cx + 2.5, bus - 8, "elec", 0.25)
        sh.line((cx, bus - 14), (cx, bus - 40), "elec", 0.35)
        fit(sh, (cx, bus - 46), name, 2.1, 16, "center", "text", True)
        sh.text((cx, bus - 51), cb, 2.0, "center")
        sh.text((cx, bus - 56), wire, 1.8, "center")
        sh.text((cx, bus - 61), load, 2.0, "center")
        sh.text((cx, bus - 66), f"{va:,} VA", 1.9, "center")
    sh.text((x0 + 10, y0 + 30), f"โหลดรวม {total:,} VA ประมาณ {total / 220:.1f} A × 0.8 (ค่าดีมานด์) = "
                                f"{amp:.1f} A → มิเตอร์ {meter} เมน {main}", 2.6, "left", "text", True)
    sh.text((x0 + 10, y0 + 22), "การเดินสายและติดตั้งตามมาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย (วสท. 2001) "
                                "· วงจรเต้ารับและห้องน้ำมีเครื่องตัดไฟรั่ว 30 mA", 2.2)


def sn_details(sh, E):
    """แบบขยายงานสุขาภิบาล: the septic tank, a manhole and the floor drain."""
    s = E["settings"]
    x0, y0, x1, y1 = drawing_area()
    k = 1000.0 / 20

    def box(ox, oy, w, h, layer="cut", lw=0.35, fill=None):
        pts = [(ox, oy), (ox + w * k, oy), (ox + w * k, oy + h * k), (ox, oy + h * k)]
        if fill is not None:
            sh.fill(pts, "hatch", fill)
        sh.poly(pts, layer, lw)
    # septic tank: section to standard practice
    ox, oy = x0 + 100, y1 - 150
    septic_section(sh, ox, oy, k)
    caption(sh, (ox + 0.55 * k, oy - 24), "แบบขยายถังบำบัดน้ำเสียสำเร็จรูป (รูปตัด)", "1:20")
    from core import wanic_sanitary as SAN
    septic_table(sh, x0 + 4, y1 - 8, SAN.design(E)["septic"])
    oy = y0 + 32
    # manhole
    ox2 = x0 + 140
    box(ox2, oy, 0.8, 0.85, "cut", 0.5, 0.75)
    box(ox2 + 0.1 * k, oy + 0.1 * k, 0.6, 0.75, "cut", 0.35, 1.0)
    sh.line((ox2 - 15, oy + 0.4 * k), (ox2, oy + 0.4 * k), "pipe", 0.6)
    sh.line((ox2 + 0.8 * k, oy + 0.4 * k), (ox2 + 0.8 * k + 15, oy + 0.4 * k), "pipe", 0.6)
    sh.rect(ox2 + 0.1 * k, oy + 0.81 * k, ox2 + 0.7 * k, oy + 0.85 * k, "struct", 0.35)
    sh.text((ox2 + 0.4 * k, oy + 0.95 * k), "ฝาตะแกรงเหล็ก", 2.0, "center")
    sh.text((ox2 - 14, oy + 0.4 * k + 2), "ท่อ คสล. Ø 0.30 ม.", 2.0)
    caption(sh, (ox2 + 0.4 * k, y0 + 10), f"แบบขยายบ่อพัก ค.ส.ล. 0.60×0.60 ม. "
                                           f"(ห่างอาคาร {float(s.get('drain_off', 1.5)):.2f} ม.)", "1:20")
    # floor drain
    ox3 = x0 + 245
    sh.line((ox3, oy + 0.6 * k), (ox3 + 0.8 * k, oy + 0.6 * k), "cut", 0.5)
    box(ox3, oy + 0.45 * k, 0.8, 0.15, "cut", 0.35, 0.7)
    box(ox3 + 0.34 * k, oy + 0.2 * k, 0.12, 0.40, "pipe", 0.35)
    sh.line((ox3 + 0.4 * k, oy + 0.2 * k), (ox3 + 0.4 * k, oy + 0.05 * k), "pipe", 0.35)
    sh.line((ox3 + 0.4 * k, oy + 0.05 * k), (ox3 + 0.8 * k + 10, oy + 0.05 * k), "pipe", 0.35)
    sh.text((ox3 + 0.4 * k, oy + 0.66 * k), "ตะแกรงฟลอร์เดรนกันกลิ่น Ø 2\" · พื้นลาด 1:100", 2.0, "center")
    sh.text((ox3 + 0.82 * k, oy + 0.08 * k), "ท่อน้ำทิ้ง PVC Ø 2\"", 2.0)
    caption(sh, (ox3 + 0.4 * k, y0 + 10), "แบบขยายฟลอร์เดรน", "1:20")


#: prefabricated septic tanks (anaerobic filter): litres → persons, size
from core.wanic_sanitary import SEPTIC_SIZES  # noqa: E402


def sn_traps(sh, E):
    """แบบขยายบ่อดักไขมัน บ่อพักตะแกรง: the sections of the grease trap and
    the screen pit, the grease-trap table with this building's size and the
    design data (users → sizes)."""
    from core import wanic_sanitary as SAN
    x0, y0, x1, y1 = drawing_area()
    dz = SAN.design(E)
    k = 1000.0 / 10                                 # 1:10
    # grease trap: a two-chamber box, the inlet tee down, a baffle, the outlet tee
    gl, gw, gh = 0.55, 0.40, 0.40
    ox, oy = x0 + 30, y1 - 120
    sh.rect(ox, oy, ox + gl * k, oy + gh * k, "cut", 0.5)
    sh.fill([(ox, oy - 0.05 * k), (ox + gl * k, oy - 0.05 * k), (ox + gl * k, oy), (ox, oy)], "hatch", 0.75)
    sh.line((ox + gl * k * 0.55, oy + gh * k), (ox + gl * k * 0.55, oy + 0.08 * k), "cut", 0.35)  # baffle
    sh.line((ox, oy + gh * k * 0.75), (ox - 15, oy + gh * k * 0.75), "pipe", 0.6)
    sh.line((ox + 0.06 * k, oy + gh * k * 0.75), (ox + 0.06 * k, oy + gh * k * 0.30), "pipe", 0.5)
    sh.line((ox + gl * k, oy + gh * k * 0.68), (ox + gl * k + 15, oy + gh * k * 0.68), "pipe", 0.6)
    sh.line((ox + gl * k - 0.06 * k, oy + gh * k * 0.68), (ox + gl * k - 0.06 * k, oy + gh * k * 0.15),
            "pipe", 0.5)
    sh.line((ox, oy + gh * k * 0.62), (ox + gl * k, oy + gh * k * 0.62), "dim", 0.13, True)   # water
    sh.rect(ox - 1, oy + gh * k, ox + gl * k + 1, oy + gh * k + 2, "struct", 0.35)          # lid
    leaders(sh, [((ox + gl * k / 2, oy + gh * k + 2), "ฝาปิดถอดได้ (ตักไขมันทุก 1–2 สัปดาห์)"),
                 ((ox + gl * k * 0.55, oy + gh * k * 0.5), "แผ่นกั้นแยกไขมัน"),
                 ((ox + gl * k * 0.3, oy + gh * k * 0.62), "ระดับน้ำ / ชั้นไขมันลอยผิวน้ำ"),
                 ((ox + gl * k - 0.06 * k, oy + gh * k * 0.3), "ท่อออกสามทาง Ø2\" (กันไขมันไหลออก)"),
                 ((ox + gl * k * 0.5, oy - 0.03 * k), "ฐานทราย/คอนกรีตหยาบ 0.05 ม.")], ox + gl * k + 22)
    sh.text((ox - 14, oy + gh * k * 0.75 + 1.2), "จากซิงก์ครัว Ø2\"", 1.8)
    caption(sh, (ox + gl * k / 2 + 30, oy - 16),
            f"แบบขยายบ่อดักไขมัน GT {dz['grease']['litres']} ลิตร (รูปตัด)", "1:10")
    if not dz.get("kitchens"):                      # review 27 Dec: no kitchen — the standard detail for reference
        sh.text((ox + gl * k / 2 + 30, oy - 30), "อาคารนี้ไม่มีครัว ไม่ต้องติดตั้ง (แบบมาตรฐานไว้อ้างอิง)", 2.0,
                "center")
    # the grease-trap table
    sh.text((x0 + 4, y1 - 8), "ตารางเลือกขนาดบ่อดักไขมันสำหรับบ้านพักอาศัย (ค่าแนะนำ)", 2.4, "left", "text", True)
    rows = [(f"{l_}", f"≤ {n}", sz, "ใช้" if dz["grease"]["litres"] == l_ else "") for l_, n, sz in SAN.GT_SIZES]
    i = next(i for i, r in enumerate(SAN.GT_SIZES) if r[0] == dz["grease"]["litres"])
    yy = y1 - 10 - 5.2 - i * 4.4
    sh.fill([(x0 + 4, yy), (x0 + 100, yy), (x0 + 100, yy - 4.4), (x0 + 4, yy - 4.4)], "hatch", 0.88)
    table(sh, x0 + 4, y1 - 10, [("ขนาด (ลิตร)", 22.0, "center"), ("ผู้ใช้ (คน)", 20.0, "center"),
                                ("ขนาดภายนอก ก×ย×ส (ม.)", 38.0, "center"), ("อาคารนี้", 16.0, "center")],
          rows, h=2.0, row_h=4.4, head_h=5.2)
    # screen pit: RC box, a removable screen across the flow
    sp = dz["screen"]
    w_, d_, t_ = sp["l"], sp["depth"], sp["wall"]
    ox2, oy2 = x0 + 175, y1 - 120
    for a, b in ((ox2, ox2 + t_ * k), (ox2 + (t_ + w_) * k, ox2 + (2 * t_ + w_) * k)):
        sh.fill([(a, oy2), (b, oy2), (b, oy2 + (d_ + t_) * k), (a, oy2 + (d_ + t_) * k)], "hatch", 0.75)
        sh.rect(a, oy2, b, oy2 + (d_ + t_) * k, "cut", 0.35)
    sh.fill([(ox2, oy2), (ox2 + (2 * t_ + w_) * k, oy2), (ox2 + (2 * t_ + w_) * k, oy2 + t_ * k),
             (ox2, oy2 + t_ * k)], "hatch", 0.75)
    sh.rect(ox2, oy2, ox2 + (2 * t_ + w_) * k, oy2 + t_ * k, "cut", 0.35)
    mid = ox2 + (t_ + w_ / 2) * k
    sh.line((mid, oy2 + (t_ + 0.05) * k), (mid + 0.08 * k, oy2 + (t_ + d_ - 0.05) * k), "pipe", 0.5, True)
    sh.line((ox2 - 15, oy2 + (t_ + d_ * 0.55) * k), (ox2 + t_ * k, oy2 + (t_ + d_ * 0.55) * k), "pipe", 0.6)
    sh.line((ox2 + (t_ + w_) * k, oy2 + (t_ + d_ * 0.45) * k),
            (ox2 + (2 * t_ + w_) * k + 15, oy2 + (t_ + d_ * 0.45) * k), "pipe", 0.6)
    sh.rect(ox2 - 1, oy2 + (t_ + d_) * k, ox2 + (2 * t_ + w_) * k + 1, oy2 + (t_ + d_) * k + 2.5, "struct", 0.35)
    leaders(sh, [((ox2 + (t_ + w_ / 2) * k, oy2 + (t_ + d_) * k + 2.5), "ฝาตะแกรงเหล็ก/ฝา คสล. ถอดได้"),
                 ((mid + 0.04 * k, oy2 + (t_ + d_ / 2) * k), sp["screen"]),
                 ((ox2 + t_ * k / 2, oy2 + (t_ + d_ * 0.8) * k), f"ผนัง คสล. หนา {t_:.2f} ม."),
                 ((ox2 + (2 * t_ + w_) * k + 10, oy2 + (t_ + d_ * 0.45) * k), "ออกสู่ท่อระบายสาธารณะ"),
                 ((ox2 + (t_ + w_ / 2) * k, oy2 + t_ * k / 2), "พื้น คสล. หนา 0.10 ม. บนทรายอัดแน่น")],
            ox2 + (2 * t_ + w_) * k + 22)
    sh.text((ox2 - 15, oy2 + (t_ + d_ * 0.55) * k + 1.2), f"จาก GT / ST {sp['pipe']}", 1.8)
    caption(sh, (ox2 + (t_ + w_ / 2) * k + 25, oy2 - 16),
            f"แบบขยายบ่อพักตะแกรง SP ภายใน {sp['w']:.2f}×{sp['l']:.2f} ลึก {sp['depth']:.2f} ม. (รูปตัด)", "1:10")
    # design data
    notes_block(sh, x0 + 4, y0 + 58, "ข้อมูลการออกแบบ (คิดจากจำนวนผู้ใช้)", SAN.design_lines(E), 2.3, 120)


def septic_table(sh, x, y, pick=None):
    """The septic sizes; ``pick`` (from wanic_sanitary.septic_pick) marks
    the one this building uses."""
    sh.text((x, y), "ตารางเลือกขนาดถังบำบัดน้ำเสียสำเร็จรูป (ไร้อากาศ ชนิดมีตัวกลาง)", 2.4,
            "left", "text", True)
    rows = [(f"{l_:,}", str(p_), d_, ("ใช้" + (f" ×{pick['count']}" if pick["count"] > 1 else ""))
             if pick and pick["litres"] == l_ else "") for l_, p_, d_ in SEPTIC_SIZES]
    if pick:
        i = next(i for i, r in enumerate(SEPTIC_SIZES) if r[0] == pick["litres"])
        yy = y - 2 - 5.2 - i * 4.4
        sh.fill([(x, yy), (x + 96, yy), (x + 96, yy - 4.4), (x, yy - 4.4)], "hatch", 0.88)
    return table(sh, x, y - 2, [("ขนาด (ลิตร)", 22.0, "center"), ("ผู้ใช้ (คน)", 20.0, "center"),
                                ("ขนาดถังโดยประมาณ (ม.)", 38.0, "center"), ("อาคารนี้", 16.0, "center")],
                 rows, h=2.0, row_h=4.4, head_h=5.2)


def _fit_lines(text, h, room):
    """``text`` in at most two lines that fit ``room`` mm at height ``h`` (≈ 0.56 h a character),
    the height lowered to 1.7 mm before it wraps — never past the paper's edge (owner, 30 Nov)."""
    per = 0.56
    while h > 1.7 and len(text) * h * per > room:
        h = round(h - 0.1, 2)
    if len(text) * h * per <= room:
        return [text], h
    cut = int(room / (h * per))
    k = max(text.rfind(" ", 0, cut), text.rfind("(", 0, cut))
    k = k if k > 8 else cut
    return [text[:k].rstrip(), text[k:].strip()[:cut]], h


def _text_span(t, h) -> float:
    marks = globals().get("_MARKS", "")
    return 0.6 * float(h) * sum(1 for ch in str(t) if ch not in marks)


def keep_inside(sh, pad=1.0) -> int:
    """ตัวหนังสือไม่ล้นกรอบ (owner 27 Dec «ตัวหนังสือล้นกระดาษ ขยับเข้ามาให้อยู่ในกระดาษ ทุกแผ่น»): every note of the
    drawing area that would run past the frame on the left, or into the title block on the right, is moved in —
    a column of notes (same anchor, same alignment) as one, the end of each one's leader with it. Returns how many
    texts moved."""
    xa0, ya0, xa1, ya1 = MARGIN + 5, MARGIN + 5, PAPER[0] - MARGIN - TB_W - 5, PAPER[1] - MARGIN - 5
    lo, hi = MARGIN + pad, PAPER[0] - MARGIN - TB_W - pad
    cols = {}
    for i, it in enumerate(sh.items):
        if it[0] != "text":
            continue
        (x, y), t, h, al = it[1], it[2], it[3], it[4]
        if not (ya0 - 2 <= y <= ya1 + 2) or x > xa1 + 4:
            continue                                  # the title block, the footer, the border text
        w = _text_span(t, h)
        left = x - w if al == "right" else (x - w / 2 if al == "center" else x)
        need = 0.0
        if left < lo:
            need = lo - left
        elif left + w > hi and x <= hi:
            need = hi - (left + w)
        cols.setdefault((round(x, 1), al), []).append((i, need))
    moved = 0
    for (cx, al), lst in cols.items():
        pos = max((n for _i, n in lst), default=0.0)
        neg = min((n for _i, n in lst), default=0.0)
        dx = pos if pos > 1e-6 else (neg if neg < -1e-6 else 0.0)
        if not dx:
            continue
        ys = []
        for i, _n in lst:
            it = sh.items[i]
            (x, y) = it[1]
            sh.items[i] = (it[0], (x + dx, y)) + tuple(it[2:])
            ys.append((y, float(it[3])))
            moved += 1
        # the leaders: a line whose end stands at the column (a few mm off, level with one of its texts)
        for j, it in enumerate(sh.items):
            if it[0] != "line":
                continue
            x0_, y0_, x1_, y1_ = it[1]
            ch = False
            if abs(x0_ - cx) < 3.5 and any(-1.0 <= y0_ - y <= h_ + 1.0 for y, h_ in ys):
                x0_ += dx
                ch = True
            if abs(x1_ - cx) < 3.5 and any(-1.0 <= y1_ - y <= h_ + 1.0 for y, h_ in ys):
                x1_ += dx
                ch = True
            if ch:
                sh.items[j] = (it[0], (x0_, y0_, x1_, y1_)) + tuple(it[2:])
    return moved


def leaders(sh, items, x_col, side="right", gap=4.2, h=1.8):
    """Leader notes in one tidy column at paper x ``x_col``: each label as
    level with its point as the ones above allow (never closer than
    ``gap``), the leaders sorted so none crosses another — a short slope
    from the point, then a level shoulder into the label. Each label stays
    inside the drawing area (shrunk, then wrapped to two lines)."""
    if not items:
        return
    items = sorted(items, key=lambda it: -it[0][1])
    last = None
    sign = 1 if side == "right" else -1
    xa0, _ya0, xa1, _ya1 = drawing_area()
    room = (xa1 - 2 - x_col) if sign > 0 else (x_col - xa0 - 2)
    for (px, py), text in items:
        lines, hh = _fit_lines(text, h, max(room, 20.0))
        ty = py if last is None else min(py, last - gap)
        last = ty - (len(lines) - 1) * (hh + 1.0)
        knee = (x_col - sign * 3.0, ty + 0.6)
        sh.circle((px, py), 0.35, "text", 0.18)
        sh.line((px, py), knee, "text", 0.13)
        sh.line(knee, (x_col, ty + 0.6), "text", 0.13)
        for j, ln in enumerate(lines):
            sh.text((x_col + sign * 0.8, ty - j * (hh + 1.0)), ln, hh, "left" if sign > 0 else "right")


def drop_leaders(sh, items, x_text, y_top, row=4.2, h=1.8, x_max=None, arrow=1.2):
    """Leaders the DRR way (แบบมาตรฐาน ทช.): from an arrow on each point a
    plumb line down to its own row under the drawing, then level into the
    note — the right-most point on the top row, the next one row lower and
    further left, so no line ever crosses another; the notes in one column
    at ``x_text`` (right of every point), wrapped before ``x_max``.
    Returns the y under the last note."""
    if not items:
        return y_top
    x_max = x_max if x_max is not None else drawing_area()[2] - 2
    n = max(12, int((x_max - x_text - 1.5) / (h * 0.62)))
    y = y_top
    for (px, py), text in sorted(items, key=lambda it: -it[0][0]):
        lines = _wrap(text, n) or [""]
        sh.fill([(px, py), (px - arrow * 0.35, py - arrow), (px + arrow * 0.35, py - arrow)],
                "hatch", 0.0)
        sh.line((px, py), (px, y + 0.6), "text", 0.15)
        sh.line((px, y + 0.6), (x_text, y + 0.6), "text", 0.15)
        for j, ln in enumerate(lines):
            sh.text((x_text + 1.0, y - j * h * 1.45), ln, h)
        y -= row + (len(lines) - 1) * h * 1.45
    return y


def septic_section(sh, ox, oy, k):
    """รูปตัดถังบำบัดน้ำเสียสำเร็จรูป ``ox, oy`` = the tank's bottom left
    (paper mm), ``k`` mm per metre."""
    W, Hh = 1.10, 1.60                   # tank Ø × height
    soil = 0.25                          # cover of soil over the shoulder
    gl = oy + (Hh + soil) * k            # the ground line

    def X(m):
        return ox + m * k

    def Y(m):
        return oy + m * k
    # excavation, sand and lean concrete
    sh.poly([(X(-0.30), gl), (X(-0.30), Y(-0.15)), (X(W + 0.30), Y(-0.15)), (X(W + 0.30), gl)],
            "hidden", 0.18, closed=False, dash=True)
    sh.fill([(X(-0.25), Y(-0.15)), (X(W + 0.25), Y(-0.15)), (X(W + 0.25), Y(-0.10)),
             (X(-0.25), Y(-0.10))], "hatch", 0.55)
    sh.rect(X(-0.25), Y(-0.15), X(W + 0.25), Y(-0.10), "cut", 0.25)
    sh.rect(X(-0.25), Y(-0.10), X(W + 0.25), Y(0.0), "cut", 0.18)
    for i in range(int((W + 0.5) / 0.05)):
        sh.circle((X(-0.22 + i * 0.05), Y(-0.05)), 0.25, "hatch", 0.1)
    # ground
    sh.line((X(-0.9), gl), (X(W + 0.9), gl), "cut", 0.6)
    for i in range(int((W + 1.8) / 0.10)):
        xx = X(-0.9 + i * 0.10)
        sh.line((xx, gl), (xx - 1.2, gl - 1.2), "hatch", 0.13)
    # the tank: shell, a baffle and the filter media
    sh.poly([(X(0.05), Y(0)), (X(W - 0.05), Y(0)), (X(W), Y(0.08)), (X(W), Y(Hh - 0.12)),
             (X(W - 0.15), Y(Hh)), (X(0.15), Y(Hh)), (X(0), Y(Hh - 0.12)), (X(0), Y(0.08))],
            "pipe", 0.5)
    sh.line((X(W * 0.45), Y(0.25)), (X(W * 0.45), Y(Hh - 0.10)), "pipe", 0.35)
    for i in range(6):
        for j in range(5):
            sh.circle((X(W * 0.52 + i * 0.075), Y(0.35 + j * 0.13)), 0.9, "hatch", 0.13)
    wl_ = Hh - 0.40                       # the water line
    sh.line((X(0.03), Y(wl_)), (X(W - 0.03), Y(wl_)), "pipe", 0.13, True)
    sh.text((X(W * 0.22), Y(0.55)), "ห้องตกตะกอน", 1.8, "center")
    sh.text((X(W * 0.72), Y(1.05)), "ห้องกรองไร้อากาศ", 1.8, "center")
    sh.text((X(W * 0.72), Y(0.95)), "(ตัวกลางพลาสติก)", 1.6, "center")
    # inlet and outlet tees (outlet 5 cm lower)
    zi, zo = Hh - 0.30, Hh - 0.35
    sh.line((X(-0.7), Y(zi) + 1.2), (X(0.12), Y(zi) + 1.2), "pipe", 0.6)
    sh.line((X(0.12), Y(zi - 0.35)), (X(0.12), Y(zi + 0.15)), "pipe", 0.6)
    sh.line((X(W - 0.12), Y(zo - 0.40)), (X(W - 0.12), Y(zo + 0.15)), "pipe", 0.6)
    sh.line((X(W - 0.12), Y(zo) + 1.2), (X(W + 0.6), Y(zo) + 1.2), "pipe", 0.6)
    # access cover and vent
    sh.rect(X(W / 2 - 0.25), Y(Hh), X(W / 2 + 0.25), gl + 0.05 * k, "pipe", 0.35)
    sh.rect(X(W / 2 - 0.30), gl + 0.05 * k, X(W / 2 + 0.30), gl + 0.09 * k, "struct", 0.35)
    sh.line((X(W - 0.25), Y(Hh - 0.04)), (X(W - 0.25), gl + 0.85 * k), "pipe", 0.35)
    sh.line((X(W - 0.31), gl + 0.85 * k), (X(W - 0.19), gl + 0.85 * k), "pipe", 0.35)

    R = X(W + 0.75)
    leaders(sh, [((X(W - 0.25), gl + 0.6 * k),
                  "ท่อระบายอากาศ PVC Ø 2\" สูงจากดินไม่น้อยกว่า 2.00 ม. ปลายติดหมวกกันฝน"),
                 ((X(W / 2 + 0.30), gl + 0.07 * k),
                  "ฝาเปิดถัง Ø 0.50 ม. สูงกว่าดิน 0.05–0.10 ม. (ฝาปิดสนิท)"),
                 ((X(W + 0.27), Y(1.25)), "ถมกลับด้วยทราย อัดแน่นเป็นชั้น (ห้ามใช้หิน/เศษปูน)"),
                 ((X(W + 0.5), Y(zo) + 1.2), "ท่อออก PVC Ø 4\" → บ่อพัก/ท่อระบายสาธารณะ"),
                 ((X(W - 0.12), Y(zo - 0.35)), "ท่อ T ออก (ต่ำกว่าท่อเข้า 0.05 ม.)"),
                 ((X(W * 0.8), Y(0.5)), "ถังไฟเบอร์กลาส/PE สำเร็จรูป มอก. 2550-2554"),
                 ((X(W + 0.25), Y(-0.05)), "ทรายหยาบอัดแน่น 0.10 ม."),
                 ((X(W + 0.2), Y(-0.13)), "คอนกรีตหยาบ (Lean) 0.05 ม.")], R, "right")
    leaders(sh, [((X(0.12), Y(zi) + 1.2), "ท่อเข้า PVC Ø 4\" ลาด 1:100 จากส้วม"),
                 ((X(0.12), Y(zi - 0.35)), "ท่อ T เข้า"),
                 ((X(0.2), Y(wl_)), "ระดับน้ำในถัง")], X(-0.85), "left")
    # dimensions
    _dim_v(sh, X(-0.55), Y(0), Y(Hh), mm(Hh))
    _dim_v(sh, X(-0.55), Y(Hh), gl, mm(soil))
    _dim_v(sh, X(-0.55), Y(-0.15), Y(0), "150")
    _dim_h(sh, X(0), X(W), Y(-0.15) - 6, f"Ø {mm(W)}")
    sh.text((X(-0.9), gl + 1.2), "±0.00 ระดับดิน", 1.8)


SAFETY_NOTES = [
    "1. จัดทำรั้ว/โครงป้องกันวัสดุตกหล่นรอบอาคารที่ก่อสร้างตั้งแต่ 2 ชั้นขึ้นไป ตามกฎกระทรวง "
    "ฉบับที่ 4 (พ.ศ. 2526) ออกตามความในพระราชบัญญัติควบคุมอาคาร พ.ศ. 2522",
    "2. โครงเหล็กท่อกลม Ø 1½\" หนา 3.2 มม. ระยะห่าง 2.00 ม. ทั้งทางตั้งและทางนอน "
    "ปิดช่องว่างด้วยผ้าใบหรือตาข่ายกันวัสดุตก",
    "3. ยึดโครงเหล็กเข้ากับโครงสร้างอาคารทุกชั้น ด้วยเหล็กท่อ Ø 1\" ทุกระยะ 2.00 ม.",
    "4. ฐานรองรับเสาโครงเหล็กใช้แผ่นเหล็ก 0.30×0.30 ม. หนา 6 มม. ทุกจุด",
    "5. ความสูงของโครงป้องกันสูงกว่าระดับที่ทำการก่อสร้างไม่น้อยกว่า 2.00 ม. "
    "และเพิ่มความสูงตามการก่อสร้างจนแล้วเสร็จ",
    "6. ผู้ปฏิบัติงานบนที่สูงเกิน 2.00 ม. ต้องสวมเข็มขัดนิรภัย/สายช่วยชีวิต หมวกนิรภัย "
    "และรองเท้านิรภัยตลอดเวลา ตามกฎกระทรวงกำหนดมาตรฐานในการบริหาร จัดการ และดำเนินการด้านความปลอดภัย "
    "อาชีวอนามัย และสภาพแวดล้อมในการทำงานเกี่ยวกับงานก่อสร้าง พ.ศ. 2564",
    "7. ติดตั้งเครื่องดับเพลิงแบบมือถือ ขนาดบรรจุไม่น้อยกว่า 4 กก. ทุกชั้น 1 เครื่องต่อพื้นที่ไม่เกิน "
    "1,000 ตร.ม. ห่างกันไม่เกิน 45.00 ม. ส่วนบนสุดของเครื่องสูงจากพื้นไม่เกิน 1.50 ม. "
    "ในที่มองเห็นและหยิบใช้ได้สะดวก (กฎกระทรวง พ.ศ. 2563 ข้อ 5 (3))",
    "8. ติดตั้งป้ายเตือนอันตรายและป้ายโครงการให้มองเห็นชัดเจนตลอดระยะเวลาก่อสร้าง",
]


def a_safety(sh, E):
    """ข้อกำหนดความปลอดภัย: the protective steel frame round the building
    (elevation, section, plan strip), the fire-hose cabinet and the hand
    extinguisher — after the standard sets."""
    x0, y0, x1, y1 = drawing_area()
    k = 1000.0 / 100                       # 1:100 for the frame
    ox, oy = x0 + 20, y1 - 118
    bays, tiers = 4, (5 if int(E.get("n") or 1) >= 2 else 4)      # one storey: room for the note above it
    sh.text((ox, y1 - 6), "ตามกฎกระทรวง ฉบับที่ 4 (พ.ศ. 2526) ออกตามความในพระราชบัญญัติ"
                          "ควบคุมอาคาร พ.ศ. 2522", 2.2, "left", "text", True)
    if int(E.get("n") or 1) < 2:                        # review 23 Dec: a one-storey house needs neither
        for i_, ln in enumerate(_wrap(f"อาคารนี้สูง {int(E.get('n') or 1)} ชั้น: ไม่เข้าเกณฑ์ต้องทำโครงป้องกันวัสดุ"
                                      "ตกหล่น (ข้อ 1) และตู้สายฉีดน้ำดับเพลิง — แสดงไว้เป็นแบบมาตรฐานสำหรับอาคาร"
                                      "ที่กฎหมายกำหนด ใช้เฉพาะเครื่องดับเพลิงแบบมือถือ (ข้อ 7)", 64)):
            sh.text((ox, y1 - 10.5 - i_ * 3.4), ln, 2.0, "left", "text")
    W, Hh = bays * 2.0 * k, tiers * 2.0 * k
    for i in range(bays + 1):
        x = ox + i * 2.0 * k
        sh.line((x, oy), (x, oy + Hh + 1.0 * k), "struct", 0.4)
        sh.rect(x - 1.5, oy - 0.6, x + 1.5, oy, "struct", 0.25)
    for j in range(tiers + 1):
        y = oy + j * 2.0 * k
        sh.line((ox - 1.0 * k, y), (ox + W + 1.0 * k, y), "struct", 0.35)
        sh.line((ox - 1.0 * k, y + 0.8), (ox + W + 1.0 * k, y + 0.8), "struct", 0.18)
    for i in range(bays):
        for j in range(1, tiers):
            a = (ox + i * 2.0 * k, oy + j * 2.0 * k)
            b = (a[0] + 2.0 * k, a[1] + 2.0 * k)
            sh.line(a, b, "elec", 0.18)
            sh.line((a[0], b[1]), (b[0], a[1]), "elec", 0.18)
    for i in range(bays):
        _dim_h(sh, ox + i * 2.0 * k, ox + (i + 1) * 2.0 * k, oy - 5, "2000")
    for j in range(tiers):
        _dim_v(sh, ox - 1.0 * k - 4, oy + j * 2.0 * k, oy + (j + 1) * 2.0 * k, "2000")
    sh.line((ox + 2.6 * k, oy + 7.2 * k), (ox + W + 2.0 * k, oy + Hh + 0.6 * k), "text", 0.13)
    sh.text((ox + W + 2.3 * k, oy + Hh + 0.5 * k),
            "โครงเหล็ก Ø 1½\" หนา 3.2 มม. ระยะห่าง 2.00 ม.", 2.0)
    sh.line((ox + 3.0 * k, oy + 5.0 * k), (ox + W + 2.0 * k, oy + 7.0 * k), "text", 0.13)
    sh.text((ox + W + 2.3 * k, oy + 6.9 * k), "ช่องว่างปิดด้วยผ้าใบ/ตาข่ายกันวัสดุตก", 2.0)
    caption(sh, (ox + W / 2, oy - 14), "รูปด้านหน้า โครงป้องกันวัสดุตกหล่น", "1:100")
    # section
    sx = ox + W + 4.0 * k + 40
    sh.line((sx, oy), (sx, oy + Hh + 1.0 * k), "struct", 0.4)
    sh.line((sx - 1.0 * k, oy), (sx + 4.0 * k, oy), "cut", 0.5)
    sh.line((sx, oy + 4.0 * k), (sx + 2.0 * k, oy + 2.4 * k), "struct", 0.3)
    sh.line((sx, oy + 1.2 * k), (sx + 1.8 * k, oy), "struct", 0.3)
    sh.circle((sx, oy), 3.0, "elec", 0.25)
    for zz, text in ((Hh + 0.8 * k, "ระดับโครงเหล็กป้องกันของตกหล่น (เพิ่มตามความสูงอาคาร)"),
                     (Hh - 1.2 * k, "ระดับความสูงสุดในแต่ละช่วงที่ทำการก่อสร้าง"),
                     (4.0 * k, "ยึดโครงสร้างอาคารด้วยเหล็ก Ø 1\" หนา 3.2 มม. ทุก 2.00 ม."),
                     (0.0, "ฐานรองรับเหล็กแผ่น 0.30×0.30 ม. หนา 6 มม. ทุกจุด")):
        sh.line((sx, oy + zz), (sx + 6, oy + zz + 2), "text", 0.13)
        sh.text((sx + 7, oy + zz + 1.4), text, 1.9)
    _dim_v(sh, sx - 6, oy + Hh - 1.2 * k, oy + Hh + 0.8 * k, "2000 (min)")
    caption(sh, (sx + 20, oy - 14), "รูปตัด ก", "1:100")
    # fire-hose cabinet and extinguisher at 1:20
    k2 = 1000.0 / 20
    cx, cy = x0 + 20, y0 + 30
    sh.rect(cx, cy, cx + 1.00 * k2, cy + 1.20 * k2, "cut", 0.5)
    sh.rect(cx + 3, cy + 3, cx + 1.00 * k2 - 3, cy + 1.20 * k2 - 3, "elec", 0.25)
    for i in range(7):
        sh.circle((cx + 0.35 * k2, cy + 0.40 * k2 + i * 0), 6 + i * 0.0, "fixture", 0.13)
    for i in range(6):
        sh.rect(cx + 0.18 * k2 + i * 1.8, cy + 0.12 * k2, cx + 0.18 * k2 + i * 1.8 + 1.2,
                cy + 0.75 * k2, "fixture", 0.13)
    sh.rect(cx + 0.72 * k2, cy + 0.12 * k2, cx + 0.84 * k2, cy + 0.60 * k2, "elec", 0.25)
    sh.line((cx + 0.20 * k2, cy + 0.95 * k2), (cx + 0.70 * k2, cy + 0.95 * k2), "fixture", 0.3)
    _dim_h(sh, cx, cx + 1.00 * k2, cy + 1.20 * k2 + 5, "1000")
    _dim_v(sh, cx + 1.00 * k2 + 6, cy, cy + 1.20 * k2, "1200")
    sh.rect(cx + 1.00 * k2 + 18, cy, cx + 1.35 * k2 + 18, cy + 1.20 * k2, "cut", 0.4)
    _dim_h(sh, cx + 1.00 * k2 + 18, cx + 1.35 * k2 + 18, cy + 1.20 * k2 + 5, "350")
    caption(sh, (cx + 0.65 * k2 + 10, cy - 14), "ตู้ใส่อุปกรณ์ดับเพลิง (สายฉีด ขวาน ถังดับเพลิง)", "1:20")
    ex = cx + 1.35 * k2 + 75
    sh.line((ex - 20, cy), (ex + 30, cy), "cut", 0.5)
    sh.text((ex - 20, cy + 1.2), "±0.00", 1.9)
    sh.rect(ex - 4, cy + 1.00 * k2, ex + 4, cy + 1.45 * k2, "elec", 0.35)
    sh.circle((ex, cy + 1.50 * k2), 2.5, "elec", 0.25)
    _dim_v(sh, ex + 14, cy, cy + 1.50 * k2, "1500")
    caption(sh, (ex + 5, cy - 14), "ถังดับเพลิงพร้อมอุปกรณ์ติดตั้ง", "1:20")
    notes_block(sh, x0 + 205, y0 + 92, "หมายเหตุความปลอดภัย", SAFETY_NOTES, 2.0, 62)
    exit_details(sh, E, x0 + 266, y1 - 8)


def exit_details(sh, E, x, ytop):
    """ป้ายบอกทางหนีไฟ and the emergency light at 1:10, stacked in the sheet's top-right column (A01 A-04)
    — only when wanic_fire.exit_lighting finds the building needs them. Returns True when drawn."""
    from core import wanic_fire as FI
    data = E.get("_data")
    if data is None:
        return False
    req = FI.exit_lighting(data)
    if not req["applies"]:
        return False
    # กฎกระทรวง พ.ศ. 2563 ข้อ 5 (2): letters not smaller than 10 cm → a 0.80 × 0.35 m sign, drawn at 1:20
    k = 50.0                                             # 1:20
    w, h = 0.80 * k, 0.35 * k
    let = FI.SIGN_LETTER * k                             # 100 mm letters at 1:20
    sy = ytop - 8 - h
    sh.rect(x, sy, x + w, sy + h, "cut", 0.5)
    sh.rect(x + 0.8, sy + 0.8, x + w - 0.8, sy + h - 0.8, "elec", 0.25)
    sh.text((x + (w - 7) / 2, sy + h - 1.6 - let), "ทางหนีไฟ", let, "center", "elec", True)
    sh.text((x + (w - 7) / 2, sy + 1.6), "FIRE EXIT", let * 0.8, "center", "elec", True)
    ax = x + w - 6
    sh.fill([(ax + 4.0, sy + h / 2), (ax, sy + h / 2 + 3.2), (ax, sy + h / 2 - 3.2)], "elec", 0.0)
    _dim_h(sh, x, x + w, sy + h + 3, "800")
    _dim_v(sh, x + w + 4, sy, sy + h, "350")
    yy = sy - 4
    for ln in ("พื้นสีเขียว อักษรสีขาว สูง 100 มม. มีไฟในตัว", "แบตเตอรี่สำรอง ติดด้านในและด้านนอก",
               "ประตูหนีไฟทุกชั้น พร้อมป้ายบอกชั้น", "(กฎกระทรวง พ.ศ. 2563 ข้อ 5 (2))"):
        sh.text((x, yy), ln, 1.8)
        yy -= 3.0
    caption(sh, (x + w / 2, yy - 6), "ป้ายบอกทางหนีไฟ", "1:20")
    lw, lh = 0.30 * k, 0.10 * k
    ly = yy - 36
    sh.rect(x, ly, x + lw, ly + lh, "cut", 0.5)
    for cx_ in (x + 7, x + lw - 7):
        sh.circle((cx_, ly + lh + 4.5), 4.0, "elec", 0.3)
    sh.text((x + lw / 2, ly + 2.5), "EMERGENCY", 2.0, "center", "elec", True)
    yy = ly - 4
    for ln in ("LED 2 หัว แบตเตอรี่สำรอง ≥ 2 ชม.", "ติดผนังสูง 2.40 ม. ทางเดิน บันได"):
        sh.text((x, yy), ln, 1.8)
        yy -= 3.0
    caption(sh, (x + lw / 2, yy - 6), "โคมไฟฟ้าแสงสว่างฉุกเฉิน", "1:10")
    yy -= 16
    for ln in _wrap("ต้องติดตั้งเพราะ: " + " · ".join(req["why"]) + " — " + req["law"], 44):
        sh.text((x, yy), ln, 1.8)
        yy -= 3.0
    return True


# ---------------------------------------------------------------------------
# Bathroom interior elevations, rebar details of footings and beams
# ---------------------------------------------------------------------------

def bathrooms(E):
    """[(floor, room)] of every bathroom, in plan order."""
    return [(sl["floor"], sl["room"]) for sl in E["slabs"]
            if (sl["room"].get("name") or "").startswith("ห้องน้ำ")]


def _dim_h(sh, a, b, y, text, layer="dim"):
    n0 = len(sh.items)
    sh.line((a, y), (b, y), layer, 0.13)
    for t in (a, b):
        sh.line((t - 0.8, y - 0.8), (t + 0.8, y + 0.8), layer, 0.25)
        sh.line((t, y - 1.2), (t, y + 1.2), layer, 0.13)
    sh.text(((a + b) / 2, y + 0.9), text, 2.0, "center", layer)
    record_dim(sh, n0, (a, y), (b, y), ((a + b) / 2, y + 0.9), text, 0.0)


def _dim_v(sh, x, a, b, text, layer="dim"):
    n0 = len(sh.items)
    sh.line((x, a), (x, b), layer, 0.13)
    for t in (a, b):
        sh.line((x - 0.8, t - 0.8), (x + 0.8, t + 0.8), layer, 0.25)
        sh.line((x - 1.2, t), (x + 1.2, t), layer, 0.13)
    sh.text((x - 0.9, (a + b) / 2), text, 2.0, "center", layer, angle=90)
    record_dim(sh, n0, (x, a), (x, b), (x - 0.9, (a + b) / 2), text, 90.0)


#: how a fixture shows in an elevation: (bottom, height) when the catalogue
#: gives no height of its own
_FX_FACE = {"WC": "โถส้วม", "UR": "โถปัสสาวะ", "LV": "อ่างล้างหน้า", "SH": "ฝักบัว",
            "BT": "อ่างอาบน้ำ", "SK": "ซิงค์", "FD": "ฟลอร์เดรน"}


def bath_elevation(sh, E, k, rm, side, ox, oy, sc=50):
    """One interior elevation of a bathroom wall (``side`` 0 S, 1 E, 2 N,
    3 W — seen from inside the room): the wall to the ceiling, the tiles
    to their height in 0.30×0.60 courses, the door / window in it, the
    fixtures against it, the levels and the sizes. Returns its width (mm)."""
    kk = 1000.0 / sc
    x0, y0, x1, y1 = B.room_inner(E, rm, k)
    H = E["H"]
    zc = ceiling_under(E, k) - k * H                 # the ceiling board's underside over the floor
    fin = CAT.finish_of(rm)
    th = min(float(fin.get("tile_h") or 2.0), zc)
    # the wall's ends seen from inside, left → right, and its line in plan
    walls = {0: ((x1, y0), (x0, y0)), 1: ((x1, y1), (x1, y0)),
             2: ((x0, y1), (x1, y1)), 3: ((x0, y0), (x0, y1))}
    a, b = walls[side]
    W = math.dist(a, b)
    u = ((b[0] - a[0]) / W, (b[1] - a[1]) / W)

    def P(s_, z):
        return (ox + s_ * kk, oy + z * kk)
    # tiles: courses 0.30 high, joints every 0.60 (staggered half a tile)
    zt = 0.30
    row = 0
    while zt < th - 1e-6:
        sh.line(P(0, zt), P(W, zt), "hatch", 0.09)
        zt += 0.30
    z_ = 0.0
    while z_ < th - 1e-6:
        x_ = 0.30 if row % 2 else 0.60
        while x_ < W - 1e-6:
            sh.line(P(x_, z_), P(x_, min(z_ + 0.30, th)), "hatch", 0.09)
            x_ += 0.60
        z_ += 0.30
        row += 1
    sh.line(P(0, th), P(W, th), "wall", 0.25)
    # openings in this wall
    line_c = {0: rm["y"], 1: rm["x"] + rm["w"], 2: rm["y"] + rm["d"], 3: rm["x"]}[side]
    for o in (o for o in E["openings"] if o["floor"] == k):
        op = o["op"]
        ox_, oy_ = float(op["x"]), float(op["y"])
        on = abs((oy_ if side in (0, 2) else ox_) - line_c) < 0.06
        if not on:
            continue
        s_ = (ox_ - a[0]) * u[0] + (oy_ - a[1]) * u[1]
        w_, h_, sill = float(o["w"]), float(o["h"]), float(o["sill"])
        if s_ + w_ / 2 < 0 or s_ - w_ / 2 > W:
            continue
        lo, hi = max(s_ - w_ / 2, 0.0), min(s_ + w_ / 2, W)
        pts = [P(lo, sill), P(hi, sill), P(hi, sill + h_), P(lo, sill + h_)]
        sh.fill(pts, "hatch", 1.0)                   # no tiles through it
        sh.poly(pts, "window" if o["type"] == "window" else "door", 0.35)
        inset = 0.05
        sh.poly([P(lo + inset, sill + (inset if o["type"] == "window" else 0)),
                 P(hi - inset, sill + (inset if o["type"] == "window" else 0)),
                 P(hi - inset, sill + h_ - inset), P(lo + inset, sill + h_ - inset)],
                "window" if o["type"] == "window" else "door", 0.18)
        if o["type"] == "window":
            sh.line(P((lo + hi) / 2, sill + inset), P((lo + hi) / 2, sill + h_ - inset),
                    "window", 0.13)
        else:
            sh.line(P(hi - 0.12, sill + 0.95), P(hi - 0.20, sill + 0.95), "door", 0.25)
        sh.text(P((lo + hi) / 2, sill + h_ + 0.05), (o.get("name") or "").split(" ")[0],
                1.8, "center", "door")
    # fixtures with their back to this wall
    for f in (f for f in E["fixtures"] if f["floor"] == k and _inside(f["fx"], rm)):
        fx = f["fx"]
        t = str(fx.get("type", ""))
        spec = fixture_spec(t)
        if not spec:
            continue
        pts = fixture_rect(fx)
        # a fixture stands against the wall nearest its centre — drawn on
        # that wall's elevation only (not again side-on from the corner)
        fxx, fyy = float(fx["x"]), float(fx["y"])
        gaps = (fyy - y0, x1 - fxx, y1 - fyy, fxx - x0)
        if min(range(4), key=lambda i: gaps[i]) != side:
            continue
        ss = [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in pts]
        lo, hi = max(min(ss), 0.0), min(max(ss), W)
        if hi - lo < 0.05:
            continue
        zb, hh = float(spec[5]), float(spec[6])
        if t.startswith("SH"):
            sh.circle(P((lo + hi) / 2, 1.95), 0.08 * kk, "fixture", 0.25)
            sh.line(P((lo + hi) / 2, 1.95), P((lo + hi) / 2, 1.10), "fixture", 0.18)
            sh.rect(*P((lo + hi) / 2 - 0.04, 1.05), *P((lo + hi) / 2 + 0.04, 1.15),
                    "fixture", 0.25)
        elif t.startswith("WC"):
            sh.rect(*P(lo + 0.03, 0.0), *P(hi - 0.03, 0.40), "fixture", 0.3)
            if hh > 0.4:
                sh.rect(*P(lo, 0.40), *P(hi, hh), "fixture", 0.3)
        elif t.startswith("LV") or t.startswith("SK"):
            top = (zb + hh) if zb else 0.85
            sh.rect(*P(lo, top - 0.18), *P(hi, top), "fixture", 0.3)
            sh.line(P((lo + hi) / 2, top - 0.18), P((lo + hi) / 2, 0.45), "pipe", 0.18)
            sh.rect(*P((lo + hi) / 2 - 0.02, top), *P((lo + hi) / 2 + 0.02, top + 0.15),
                    "fixture", 0.2)
            if t.startswith("LV") and top + 0.25 < zc:
                sh.rect(*P(lo, top + 0.20), *P(hi, min(top + 0.95, zc - 0.10)),
                        "fixture", 0.18)
                sh.text(P((lo + hi) / 2, min(top + 0.95, zc - 0.10) - 0.15), "กระจกเงา",
                        1.6, "center", "fixture")
        else:
            sh.rect(*P(lo, zb), *P(hi, zb + max(hh, 0.1)), "fixture", 0.3)
        from core import wanic_std_sheets as STD
        lab = STD.FIX_LABEL.get(t, t)                 # the standard's mark beside the fitting
        z_lab = 0.45 if t.startswith("WC") else (zb + max(hh, 0.1) + 0.06 if not t.startswith("SH") else 2.05)
        STD.free_label(sh, P(hi + 0.03, z_lab), lab, 1.7)
    # outline, floor and ceiling
    sh.rect(*P(0, 0), *P(W, zc), "cut", 0.5)
    sh.line(P(-0.15, 0), P(W + 0.15, 0), "cut", 0.7)
    sh.line(P(-0.15, zc), P(W + 0.15, zc), "cut", 0.35)
    # the finish note off the fittings' marks (owner's set 30 Dec: «RSH» on it)
    nt_ = "ฉาบปูนเรียบ ทาสีกันชื้น"
    q_ = P(W / 2, th + (zc - th) / 2 - 0.05)
    w_ = 0.62 * 1.8 * len(nt_)
    boxes_ = sh.__dict__.get("_fix_boxes", [])
    for _ in range(4):
        if not any(q_[0] - w_ / 2 < b[2] and b[0] < q_[0] + w_ / 2 and q_[1] < b[3] and b[1] < q_[1] + 1.8
                   for b in boxes_):
            break
        q_ = (q_[0], q_[1] - 2.6)
    sh.text(q_, nt_, 1.8, "center")
    _dim_h(sh, P(0, 0)[0], P(W, 0)[0], P(0, -0.50)[1], mm(W))
    _dim_v(sh, P(W + 0.30, 0)[0], P(0, 0)[1], P(0, th)[1], mm(th))
    _dim_v(sh, P(W + 0.55, 0)[0], P(0, 0)[1], P(0, zc)[1], mm(zc))
    _level(sh, P(0, 0), -0.05, "พื้นห้องน้ำ", left=True)
    _level(sh, P(0, zc), zc, "ใต้ฝ้า", left=True)
    return W * kk


def a_bath_elevations(sh, E, rooms):
    """รูปด้านภายในห้องน้ำ: the four walls of each bathroom (two rooms a
    sheet) at 1:50, side by side, named ก ข ค ง round the room."""
    x0, y0, x1, y1 = drawing_area()
    names = ("A", "B", "C", "D")                   # as the marker on the floor plan
    side_name = ("ทิศใต้", "ทิศตะวันออก", "ทิศเหนือ", "ทิศตะวันตก")
    y = y1 - 20
    for k, rm in rooms:
        sc = 50
        kk = 1000.0 / sc
        zc = ceiling_under(E, k) - k * E["H"]
        widths = []
        ix0, iy0, ix1, iy1 = B.room_inner(E, rm, k)
        for side in range(4):
            widths.append(((ix1 - ix0) if side in (0, 2) else (iy1 - iy0)) * kk)
        avail = x1 - x0 - 26 - 14                    # the level marks left, the dims right
        for sc_ in (50, 75, 100):
            ws = [w_ * 50 / sc_ for w_ in widths]
            gap = min(44.0, (avail - sum(ws)) / 3)
            if gap >= 34:
                break
        sc, widths = sc_, ws
        kk = 1000.0 / sc
        oy = y - zc * kk - 6
        x = x0 + 26
        for side in range(4):
            w_ = bath_elevation(sh, E, k, rm, side, x, oy, sc)
            sh.text((x + w_ / 2, oy - 13), f"รูปด้านภายใน {names[side]}", 2.8, "center",
                    "text", True)
            th_ = min(float(CAT.finish_of(rm).get("tile_h") or 2.0), zc)
            sh.text((x + w_ / 2, oy - 17), f"({side_name[side]}) 1:{sc} · กรุกระเบื้อง "
                                           f"0.30×0.60 สูง {th_:.2f} ม.", 2.0, "center")
            x += w_ + gap
        sh.text((x0 + 2, y + 6), f"{rm.get('name')} · ชั้น {k + 1} · "
                                 f"{rm['w']:.2f}×{rm['d']:.2f} ม. — พื้นต่ำกว่าห้องข้างเคียง "
                                 f"0.05 ม. ลาดเข้าฟลอร์เดรน 1:100", 3.0, "left", "text", True)
        y = oy - 30
    if y - (y0 + 36) >= 66:
        bot = bath_heights_table(sh, x0 + 2, y)
        bath_pipe_section(sh, x0 + 150, y - 4, min(x1 - x0 - 155, 210), y - y0 - 40)
        _ = bot
    notes_block(sh, x0 + 2, y0 + 30, "หมายเหตุ", [
        "1. กระเบื้องผนัง 0.30×0.60 ม. ปูด้วยกาวซีเมนต์ ยาแนวกันเชื้อรา แนวตั้งสลับครึ่งแผ่น",
        "2. ผนังเหนือกระเบื้องฉาบปูนเรียบ ทาสีชนิดกันชื้น ฝ้าเพดานเป็นชนิดกันชื้น",
        "3. ระดับและตำแหน่งสุขภัณฑ์เป็นค่าโดยประมาณ ให้ตรวจสอบกับสุขภัณฑ์ที่ใช้จริง"],
        width=120)
    caption(sh, ((x0 + x1) / 2, y0 + 6), "รูปด้านภายในห้องน้ำ", "1:50")
    return True


#: mounting heights in a bathroom, from its finished floor (มาตรฐานทั่วไป
#: ของแบบบ้าน/อาคารราชการ — ตรวจกับสุขภัณฑ์ที่ใช้จริง)
BATH_HEIGHTS = [
    ("สายฉีดชำระ", "0.30"),
    ("โถส้วมชักโครก (ขอบบนโถ)", "0.40"),
    ("ราวจับ (โถส้วม / อ่างล้างหน้า)", "0.70–0.80"),
    ("ที่ใส่กระดาษชำระ", "0.80"),
    ("อ่างล้างหน้า (ขอบบนอ่าง)", "0.80"),
    ("ก๊อกฝักบัว / วาล์วผสม", "1.00"),
    ("กระจกเงา (ขอบล่าง เหนืออ่าง 0.20)", "1.00"),
    ("ที่ใส่สบู่", "1.20"),
    ("ราวแขวนผ้า", "1.50"),
    ("เต้ารับเครื่องทำน้ำอุ่น (กันน้ำ)", "1.60"),
    ("ฝักบัวก้านแข็ง (เหนือก๊อก 0.80)", "1.80"),
]


def bath_heights_table(sh, x, y):
    """ตารางระดับติดตั้งสุขภัณฑ์และอุปกรณ์ — returns the y below it."""
    sh.text((x, y + 1.5), "ตารางระดับติดตั้งสุขภัณฑ์และอุปกรณ์ (จากระดับพื้นห้องน้ำ)", 2.6,
            "left", "text", True)
    return table(sh, x, y - 1, [("รายการ", 100.0, "left"), ("สูงจากพื้น (ม.)", 36.0, "center")],
                 BATH_HEIGHTS, h=2.1, row_h=4.6, head_h=5.5)


def bath_pipe_section(sh, x, y, w, h):
    """รูปตัดแสดงแนวท่อห้องน้ำ (ไม่ตามมาตราส่วน): the WC dropping into
    the soil pipe to the septic tank, the basin, shower and floor drain
    into the grey-water pipe to the manhole — each falling 1:100, the two
    at different depths so they never cross; the vent from the tank."""
    if w < 120 or h < 62:
        return
    sh.text((x, y + 1.5), "รูปตัดแสดงแนวท่อน้ำทิ้ง/ท่อโสโครกห้องน้ำ (ไม่ตามมาตราส่วน)", 2.6,
            "left", "text", True)
    gy = y - 36.0                         # ground / floor line
    wall_x = x + w * 0.55
    # floor slab and the outside wall
    sh.rect(x, gy - 3, wall_x + 3, gy, "cut", 0.35)
    sh.line((x, gy + 0.6), (wall_x, gy + 0.6), "hatch", 0.13)
    sh.rect(wall_x, gy, wall_x + 3, y - 8, "cut", 0.35)
    sh.line((wall_x + 3, gy), (x + w, gy), "cut", 0.5)
    for i in range(int((x + w - wall_x - 3) / 3)):
        xx = wall_x + 4 + i * 3
        sh.line((xx, gy), (xx - 1.5, gy - 1.5), "hatch", 0.13)
    sh.text((x + 1, gy + 1.5), "พื้นห้องน้ำ -0.05", 1.8)
    # WC
    wx = x + 12
    sh.rect(wx - 4, gy + 9, wx + 1, gy + 19, "fixture", 0.25)
    sh.poly([(wx - 1, gy), (wx + 7, gy), (wx + 9, gy + 8), (wx - 3, gy + 8)], "fixture", 0.25)
    sh.text((wx + 2, gy + 21), "โถส้วม", 1.8, "center")
    # basin
    bx_ = x + 34
    sh.poly([(bx_ - 5, gy + 16), (bx_ + 5, gy + 16), (bx_ + 3, gy + 13), (bx_ - 3, gy + 13)],
            "fixture", 0.25)
    sh.line((bx_, gy + 13), (bx_, gy + 9), "pipe", 0.35)
    sh.arc((bx_ + 1.5, gy + 9), 1.5, 180, 360, "pipe", 0.35)
    sh.line((bx_ + 3, gy + 9), (bx_ + 3, gy), "pipe", 0.35)
    sh.text((bx_, gy + 18), "อ่างล้างหน้า (P-trap)", 1.8, "center")
    # shower + floor drain
    sx_ = x + 52
    sh.line((sx_, gy + 10), (sx_, gy + 27), "pipe", 0.25)
    sh.line((sx_, gy + 27), (sx_ - 4, gy + 27), "pipe", 0.25)
    sh.circle((sx_ - 4, gy + 25.8), 1.2, "fixture", 0.25)
    sh.rect(sx_ - 1, gy - 0.5, sx_ + 2, gy + 0.5, "fixture", 0.25)
    sh.text((sx_, gy + 29), "ฝักบัว · ฟลอร์เดรน", 1.8, "center")
    # soil pipe: deep, to the tank
    zs0, zs1 = gy - 9, gy - 12
    tank_x0 = x + w - 34
    sh.line((wx + 3, gy), (wx + 3, zs0), "pipe", 0.6)
    sh.line((wx + 3, zs0), (tank_x0, zs1), "pipe", 0.6)
    sh.rect(tank_x0, gy - 30, x + w - 8, gy + 1.5, "struct", 0.35)
    sh.line((x + w - 12, gy + 1.5), (x + w - 12, gy + 14), "pipe", 0.35)
    sh.text((x + w - 11, gy + 14.5), "ท่ออากาศ PVC Ø 2\"", 1.7)
    sh.text(((tank_x0 + x + w - 8) / 2, gy - 18), "ถังบำบัดสำเร็จรูป", 1.8, "center")
    sh.text(((tank_x0 + x + w - 8) / 2, gy - 21.5), "(มอก.) ท่อออก Ø 4\"", 1.6, "center")
    sh.text(((wx + tank_x0) / 2, zs0 - 4.5),
            "ท่อโสโครก PVC Ø 4\" ลาดเอียง 1:100 (ลึก 0.75 ม.)", 1.8, "center")
    # grey water: shallow, to the manhole
    zg0, zg1 = gy - 4, gy - 5.5
    mh_x = wall_x + 18
    sh.line((bx_ + 3, gy), (bx_ + 3, zg0), "pipe", 0.35)
    sh.line((sx_ + 0.5, gy - 0.5), (sx_ + 0.5, zg0 + 0.2), "pipe", 0.35)
    sh.line((bx_ + 3, zg0), (mh_x - 4, zg1), "pipe", 0.35, True)
    sh.rect(mh_x - 4, gy - 10, mh_x + 4, gy + 0.8, "struct", 0.35)
    sh.text((mh_x, gy + 2.2), "บ่อพัก", 1.7, "center")
    sh.text(((bx_ + mh_x) / 2 + 6, zg1 + 1.6), "ท่อน้ำทิ้ง PVC Ø 2\" ลาด 1:100 (ลึก 0.35 ม.)",
            1.7, "center")
    sh.text((x, gy - 26),
            "ท่อน้ำทิ้งอยู่สูงกว่าท่อโสโครก ไม่ตัด/ไม่ขี่กัน · ทุกจุดเปลี่ยนทิศใช้ข้อโค้ง 45° 2 ตัว "
            "หรือ Y-branch และมีช่องทำความสะอาด (Cleanout)", 1.7)


def _bars(text):
    """("2-DB12") → (2, "DB12", 12) · ("DB12@0.15") → (0, "DB12", 12, 0.15)."""
    import re
    t = str(text or "")
    m = re.match(r"\s*(\d+)\s*-\s*([A-Z]+)\s*(\d+)", t)
    if m:
        return int(m.group(1)), f"{m.group(2)}{m.group(3)}", int(m.group(3)), 0.0
    m = re.match(r"\s*([A-Z]+)\s*(\d+)\s*@\s*([\d.]+)", t)
    if m:
        return 0, f"{m.group(1)}{m.group(2)}", int(m.group(2)), float(m.group(3))
    return 0, t, 12, 0.0


def s_rebar_details(sh, E):
    """แบบขยายเหล็กเสริมฐานรากและคาน: each footing type in section and
    plan (the mat, the stump's starter bars, cover, lean concrete, sand,
    piles), then each beam type along a span (top and bottom bars, the
    stirrups closer at the supports, laps) with its sections A-A, B-B."""
    from core import wanic_rc as R
    x0, y0, x1, y1 = drawing_area()
    lib = E["lib"]
    used = {e["mark"] for key in ("footings", "stumps", "beams") for e in E[key]}
    foots = sorted(m for m in used if lib.get(m, {}).get("kind") == "footing")[:2]
    stump = next((lib[m] for m in sorted(used) if lib.get(m, {}).get("kind") == "stump"),
                 {"b": 0.2, "h": 0.2, "main": "4-DB12", "tie": "RB6@0.15"})
    k = 1000.0 / 25                                   # footings 1:25
    x = x0 + 18
    ytop = y1 - 12
    for m in foots:
        f = lib[m]
        w, l, t = float(f["w"]), float(f["l"]), float(f["t"])
        depth = float(f.get("depth") or 1.5)
        sand, lean = float(f.get("sand") or 0.05), float(f.get("lean") or 0.05)
        n_, bar, dmm, sp = _bars(f.get("bars"))
        base = ytop - (depth + sand + lean + 0.1) * k
        gy = base + (sand + lean + depth) * k           # ground line
        # sand, lean concrete, the footing
        sh.rect(x - 0.05 * k, base, x + (w + 0.05) * k, base + sand * k, "hatch", 0.18)
        sh.fill([(x - 0.05 * k, base + sand * k), (x + (w + 0.05) * k, base + sand * k),
                 (x + (w + 0.05) * k, base + (sand + lean) * k),
                 (x - 0.05 * k, base + (sand + lean) * k)], "hatch", 0.85)
        fb = base + (sand + lean) * k
        sh.rect(x, fb, x + w * k, fb + t * k, "cut", 0.5)
        # the stump up to the ground line
        sb = float(stump["b"])
        cx = x + w * k / 2
        sh.rect(cx - sb * k / 2, fb + t * k, cx + sb * k / 2, gy + 0.3 * k, "cut", 0.5)
        # bottom mat: bars across (dots) and one along with 90° hooks
        cov = 0.075
        zb = fb + cov * k
        nb = max(int(round(w / (sp or 0.15))), 2)
        for i in range(nb + 1):
            bx = x + (cov + (w - 2 * cov) * i / nb) * k
            sh.circle((bx, zb + 0.4), 0.45, "rebar", 0.25)
        hook = min(0.20, t - 2 * cov + 0.05)
        sh.poly([(x + cov * k, zb + hook * k), (x + cov * k, zb - 0.1),
                 (x + (w - cov) * k, zb - 0.1), (x + (w - cov) * k, zb + hook * k)],
                "rebar", 0.45, closed=False)
        # starter bars of the stump, bent 0.30 into the mat
        for sx in (-1, 1):
            bx = cx + sx * (sb / 2 - 0.04) * k
            sh.poly([(bx, gy + 0.3 * k), (bx, zb + 0.9), (bx + sx * 0.30 * k, zb + 0.9)],
                    "rebar", 0.45, closed=False)
        for j in range(1, 6):                            # stump ties
            zz = fb + t * k + j * 0.15 * k
            if zz > gy + 0.25 * k:
                break
            sh.line((cx - (sb / 2 - 0.03) * k, zz), (cx + (sb / 2 - 0.03) * k, zz),
                    "rebar", 0.25)
        piles = int(f.get("piles") or 0)
        if piles:
            pb = float(f.get("pile_b") or 0.18)
            for i in range(min(piles, 2)):
                px_ = x + w * k * ((i + 1) / (min(piles, 2) + 1))
                sh.rect(px_ - pb * k / 2, base - 0.6 * k, px_ + pb * k / 2, fb + 0.05 * k,
                        "cut", 0.35, dash=True)
            sh.text((x + w * k / 2, base - 0.6 * k - 4),
                    (f"{f['pile_name']} {piles} ต้น ยาว {float(f.get('pile_len') or 6):.0f} ม."
                     if f.get("pile_name") else
                     f"เสาเข็ม {piles} ต้น {pb:.2f}×{pb:.2f}×{float(f.get('pile_len') or 6):.0f} ม."),
                    2.0, "center")
        sh.line((x - 0.4 * k, gy), (x + (w + 0.4) * k, gy), "cut", 0.35)
        sh.text((x + (w + 0.4) * k, gy + 1), "ระดับดินเดิม", 1.8, "right")
        # notes on the right of it
        tx = x + (w + 0.15) * k + 2
        sh.text((tx, fb + t * k * 0.5), f"{bar}@{R.spacing(sp or 0.15)} ทั้ง 2 ทาง", 2.0)
        sh.text((tx, fb + t * k * 0.5 - 3), "งอฉาก 90° ปลายเหล็ก", 1.8)
        sh.text((tx, fb - 1.5), f"คอนกรีตหยาบ {lean:.2f} ม. · ทรายอัดแน่น {sand:.2f} ม.", 1.8)
        sh.text((tx, gy - 6), f"ตอม่อ {stump['b']:.2f}×{stump['h']:.2f} ม.", 1.8)
        sh.text((tx, gy - 9), f"{stump.get('main', '')} ปลอก {stump.get('tie', '')}", 1.8)
        _dim_h(sh, x, x + w * k, base - 3, mm(w))
        _dim_v(sh, x - 6, fb, fb + t * k, mm(t))
        _dim_v(sh, x - 11, fb + t * k, gy, mm((gy - fb - t * k) / k))
        sh.text((x + w * k / 2, base - 12), f"รูปตัดฐานราก {m}", 2.8, "center", "text", True)
        sh.text((x + w * k / 2, base - 16), f"{w:.2f}×{l:.2f}×{t:.2f} ม. · ลึก {depth:.2f} ม. · 1:25",
                2.0, "center")
        # plan of the mat — under the section's two caption lines, above the beam detail (owner 2 Jan «รูปและ
        # ตัวหนังสือต้องไม่ซ้อนกัน»: a 3.20 m combined footing at a fixed 1:40 ran over its caption and the beam):
        # the long side laid across when it does not fit, the scale the largest of 1:40 1:50 1:75 1:100 that fits
        top_p = base - 21.0
        lim = y0 + 72 + 1.0 * 1000.0 / 30 + 12.0
        avail = max(top_p - lim - 7.0, 20.0)
        rot = l > w and l * k * 0.6 > avail
        PW, PL = (l, w) if rot else (w, l)
        for scl in (40, 50, 75, 100, 150):
            fs = 25.0 / scl
            if PL * k * fs <= avail and PW * k * fs <= 70.0 + w * k:
                break
        pw, pl = PW * k * fs, PL * k * fs
        py = top_p - pl
        sh.rect(x, py, x + pw, py + pl, "cut", 0.4)
        nbx = max(int(round(PW / (sp or 0.15))), 2)
        nby = max(int(round(PL / (sp or 0.15))), 2)
        c_ = cov * k * fs
        for i in range(nbx + 1):
            bx = x + c_ + (pw - 2 * c_) * i / nbx
            sh.line((bx, py + c_), (bx, py + pl - c_), "rebar", 0.18)
        for i in range(nby + 1):
            by = py + c_ + (pl - 2 * c_) * i / nby
            sh.line((x + c_, by), (x + pw - c_, by), "rebar", 0.18)
        sh.rect(x + pw / 2 - sb * k * fs / 2, py + pl / 2 - sb * k * fs / 2,
                x + pw / 2 + sb * k * fs / 2, py + pl / 2 + sb * k * fs / 2, "cut", 0.35)
        sh.text((x + pw / 2, py - 5), f"แปลนเหล็กเสริมฐานราก {m} · 1:{scl}", 2.2, "center",
                "text", True)
        x += max(w * k, pw) + 80
    # beams: a typical span 1:30 and two sections 1:15
    beams = sorted(m for m in used if lib.get(m, {}).get("kind") == "beam")
    seen, kinds = set(), []
    for m in beams:
        sp_ = lib[m]
        key = (sp_.get("b"), sp_.get("h"), sp_.get("top"), sp_.get("bot"), sp_.get("stir"), sp_.get("web"))
        if key in seen:
            continue
        seen.add(key)
        kinds.append((m, sp_, [mm for mm in beams if (lib[mm].get("b"), lib[mm].get("h"),
                                                     lib[mm].get("top"), lib[mm].get("bot"),
                                                     lib[mm].get("stir"), lib[mm].get("web")) == key]))
    yb = y0 + 72
    if len(kinds) > 1:
        sh.text((x0 + 2, y0 + 20), "คานเบอร์อื่น: รายละเอียดการเสริมเหล็กเหมือนรูปขยายนี้ "
                "ขนาดและจำนวนเหล็กตามตารางคาน", 2.0)
    for m, b_, marks in kinds[:1]:
        kb = 1000.0 / 30
        b, h = float(b_["b"]), float(b_["h"])
        span = 3.0
        cw = 0.20
        bx0 = x0 + 22
        top_n, top_bar, top_d, _ = _bars(b_.get("top"))
        bot_n, bot_bar, bot_d, _ = _bars(b_.get("bot"))
        _n, st_bar, _d, st_sp = _bars(b_.get("stir"))
        st_sp = st_sp or 0.15
        Y = yb
        # columns at both ends, beam between
        for cxm in (0.0, span + cw):
            sh.rect(bx0 + cxm * kb, Y - 0.5 * kb, bx0 + (cxm + cw) * kb, Y + (h + 0.4) * kb,
                    "cut", 0.35)
        sh.rect(bx0 + cw * kb, Y, bx0 + (cw + span) * kb, Y + h * kb, "cut", 0.5)
        cv = 0.03
        # top and bottom bars, run into the columns with 90° hooks
        ytb, ybb = Y + (h - cv - 0.01) * kb, Y + (cv + 0.01) * kb
        xa, xb = bx0 + 0.04 * kb, bx0 + (span + 2 * cw - 0.04) * kb
        sh.poly([(xa, ytb - 0.25 * kb), (xa, ytb), (xb, ytb), (xb, ytb - 0.25 * kb)],
                "rebar", 0.5, closed=False)
        sh.poly([(xa, ybb + 0.25 * kb), (xa, ybb), (xb, ybb), (xb, ybb + 0.25 * kb)],
                "rebar", 0.5, closed=False)
        # stirrups: the calc book's rule (R.end_stirrups) — closer over 2h at each support
        q, e_sp = R.end_stirrups(b_)
        q = min(q, span / 3)
        z_ = 0.05
        while z_ <= span - 0.05 + 1e-6:
            xs_ = bx0 + (cw + z_) * kb
            sh.line((xs_, Y + cv * kb), (xs_, Y + (h - cv) * kb), "rebar", 0.18)
            near = z_ < q or z_ > span - q
            z_ += e_sp if near else st_sp
        _dim_h(sh, bx0 + cw * kb, bx0 + (cw + q) * kb, Y - 5, f"2h @{R.spacing(e_sp)}")
        _dim_h(sh, bx0 + (cw + q) * kb, bx0 + (cw + span - q) * kb, Y - 5, f"กลางช่วง @{R.spacing(st_sp)}")
        _dim_h(sh, bx0 + (cw + span - q) * kb, bx0 + (cw + span) * kb, Y - 5,
               f"2h @{R.spacing(e_sp)}")
        sh.text((bx0 + (cw + span / 2) * kb, Y + (h + 0.4) * kb + 3),      # above the columns (S-07 review)
                f"เหล็กบน {b_.get('top', '')} · เหล็กล่าง {b_.get('bot', '')} · "
                f"ปลอก {st_bar} (ปลายคานช่วง 2h = {2 * h:.2f} ม. @{R.spacing(e_sp)} กลางช่วง @{R.spacing(st_sp)})",
                2.0, "center")
        sh.text((bx0 + (cw + span / 2) * kb, Y - 13),
                f"รูปขยายคาน {', '.join(marks)} · {b:.2f}×{h:.2f} ม. · 1:30", 2.8, "center",
                "text", True)
        sh.text((bx0 + (cw + span / 2) * kb, Y - 0.5 * kb - 5),           # below the columns
                "ต่อทาบเหล็กบนช่วงกลางคาน เหล็กล่างที่หัวเสา ระยะทาบ " + R.lap_short(),
                1.8, "center")
        for cxm, lab in ((cw + 0.6, "A"), (cw + span / 2, "B")):
            xx = bx0 + cxm * kb
            sh.line((xx, Y - 2), (xx, Y + h * kb + 2), "dim", 0.25, dash=True)
            sh.text((xx + 1, Y + h * kb + 2.5), lab, 2.2, "left", "dim", True)
        # sections A-A (support) and B-B (mid span) 1:15
        ks = 1000.0 / 15
        for i, (lab, n_top, n_bot) in enumerate((("A-A (ที่หัวเสา)", top_n, bot_n),
                                                 ("B-B (กลางช่วง)", top_n, bot_n))):
            sx = bx0 + (span + 2 * cw) * kb + 25 + i * (b * ks + 32)
            sh.rect(sx, Y, sx + b * ks, Y + h * ks, "cut", 0.5)
            sh.rect(sx + cv * ks, Y + cv * ks, sx + (b - cv) * ks, Y + (h - cv) * ks,
                    "rebar", 0.25)
            stirrup_hooks(sh, sx + (b - cv) * ks, Y + (h - cv) * ks, ks)
            for nn, yy in ((max(n_top, 2), Y + (h - cv - 0.012) * ks),
                           (max(n_bot, 2), Y + (cv + 0.012) * ks)):
                for j in range(nn):
                    bxx = sx + (cv + 0.012 + (b - 2 * cv - 0.024) * j / max(nn - 1, 1)) * ks
                    sh.circle((bxx, yy), 0.9, "rebar", 0.35)
            wn, _wb, _wd, _ = _bars(b_.get("web"))            # torsion side bars, half each face
            for j in range(1, wn // 2 + 1):
                yy = Y + (cv + 0.012 + (h - 2 * cv - 0.024) * j / (wn // 2 + 1)) * ks
                for bxx in (sx + (cv + 0.012) * ks, sx + (b - cv - 0.012) * ks):
                    sh.circle((bxx, yy), 0.9, "rebar", 0.35)
            if wn:
                sh.text((sx - 1.5, Y + h * ks / 2), b_.get("web", ""), 1.6, "right")
            sh.text((sx + b * ks / 2, Y + h * ks + 2.5), b_.get("top", ""), 1.8, "center")
            sh.text((sx + b * ks / 2, Y - 3.5), b_.get("bot", ""), 1.8, "center")
            sh.text((sx + b * ks + 1.5, Y + h * ks / 2), st_bar, 1.6, "left")
            sh.text((sx + b * ks / 2, Y - 9), f"รูปตัด {lab}", 2.2, "center", "text", True)
            _dim_h(sh, sx, sx + b * ks, Y + h * ks + 6, mm(b))
    # the notes in the free corner right of the beam's sections — a combined footing's long section fills the
    # top of the sheet (review 10 Dec: the notes lay over CF2)
    nx, ny = x1 - 120, y1 - 10
    if kinds:
        b_ = kinds[0][1]
        b, h = float(b_["b"]), float(b_["h"])
        sx_end = x0 + 22 + (3.0 + 0.4) * (1000.0 / 30) + 25 + (b * 1000.0 / 15 + 32) + b * 1000.0 / 15 + 6
        if sx_end + 4 <= x1 - 90:
            nx, ny = max(sx_end + 4, x1 - 100), yb + max(h * 1000.0 / 15 + 6, (h + 0.4) * 1000.0 / 30 + 2)
    notes_block(sh, nx, ny, "หมายเหตุเหล็กเสริม", [
        f"1. ระยะหุ้มคอนกรีต: ฐานราก 7.5 ซม. ตอม่อ {stump_cover_text(E)} เสา {col_cover_text(E)} คาน 3.0 ซม. คานภายนอก/คานคอดิน 4.0 ซม. พื้นภายใน 2.0 ซม. "
        "พื้นภายนอก/วางบนดิน 4.0 ซม.",
        "2. เหล็กปลอกงอขอ 135° ปลายยาว 6d ≥ 75 มม. ระยะแรกห่างผิวเสา 5 ซม.",
        f"3. ระยะทาบ: เหล็กข้ออ้อย {R.db_lap_label()} เหล็กเส้นกลม {R.LAP_D['RB']}d (มีขอ) "
        "ไม่น้อยกว่า 30 ซม. ห้ามต่อทาบในตำแหน่งเดียวกันเกิน 50%",
        "4. เหล็กเสริมตามมาตรฐาน มอก. 24 (SD40) และ มอก. 20 (SR24)"], width=58 if nx > x1 - 101 else 74)     # inside the frame (S-07)
    caption(sh, ((x0 + x1) / 2, y0 + 4), "แบบขยายเหล็กเสริมฐานรากและคาน", "ตามระบุ")
    return True


# ---------------------------------------------------------------------------
# รูปตัดทัศนียภาพ: the building cut open along a section line and drawn as a
# parallel 3D view, hidden lines removed, the cut walls / beams / slabs
# filled black — vectors, so the PDF and the DXF carry the same drawing
# ---------------------------------------------------------------------------

#: parts left out of the cut-away view: the covering (the frame shows, as
#: the standard 3D sections do), small fixings, services and the yard
AXO_SKIP = {"tiles", "skin", "cap", "headplate", "ceiling_frame", "soffit_fix",
            "light", "outlet", "panel", "ground_rod", "fan", "pipe_supply",
            "pipe_drain", "septic", "grease", "meter", "walkway", "drain_ring",
            "drain_pipe", "manhole", "ac_out", "ac_bracket", "sign", "gutter",
            "downspout", "tap", "eave_gutter", "light_out"}


#: hidden inside the closed building in a whole-building view: left out of
#: it (the roof skin is shown instead) so the view is worked out quickly
WHOLE_SKIP = (AXO_SKIP - {"skin"}) | {
    "rafter", "purlin", "ridge", "hip", "post", "wallplate", "tiebeam", "rbeam", "strut",
    "brace", "valley", "soffit_frame", "ceiling", "fixture", "plaster", "skirting",
    "cornice", "ac", "infill_col", "stair"}


def _axo_geometry(groups, skip=None):
    import numpy as np
    skip = AXO_SKIP if skip is None else skip
    tris, hard = [], []
    for g in groups:
        rec = (getattr(g, "ext", None) or {}).get(B.EXT_KEY) or {}
        if rec.get("kind") in skip or getattr(g, "hidden", False):
            continue
        for f in g.mesh.faces:
            for a, b, c in f.triangulate():
                tris.append(((a.x(), a.y(), a.z()), (b.x(), b.y(), b.z()),
                             (c.x(), c.y(), c.z())))
        for e in g.mesh.edges:
            if getattr(e, "soft", False) or getattr(e, "hidden", False):
                continue
            p0, p1 = e.v0.position, e.v1.position
            hard.append(((p0.x(), p0.y(), p0.z()), (p1.x(), p1.y(), p1.z())))
    return (np.array(tris, dtype=float).reshape(-1, 3, 3),
            np.array(hard, dtype=float).reshape(-1, 2, 3),
            np.empty((0, 2, 3)), np.empty((0, 2, 3)))


def section_axo(groups, cut, yaw_off=35.0, pitch=26.0):
    """The cut-away drawing of ``groups`` along ``cut`` (a
    :func:`section_cuts` entry): the part on the near side of the cut is
    taken away and the rest seen from there, obliquely from above —
    a :class:`core.hlr.HlrDrawing` (camera-plane metres)."""
    from PySide6.QtGui import QVector3D

    from core import hlr
    from core.camera import OrbitCamera
    from core.section import SectionPlane
    axis, at = cut[0], float(cut[1])
    geo = _axo_geometry(groups)
    if not len(geo[0]):
        return None
    if axis == "x":
        plane = SectionPlane(QVector3D(at, 0, 0), QVector3D(-1, 0, 0), active=True)
        yaw = 180.0 + yaw_off
    else:
        plane = SectionPlane(QVector3D(0, at, 0), QVector3D(0, -1, 0), active=True)
        yaw = -90.0 - yaw_off

    class _Cut:
        show_section_cuts = True

        def active_section(self):
            return plane
    pts = geo[0].reshape(-1, 3)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    cam = OrbitCamera()
    cam.perspective = False
    cam.yaw, cam.pitch = math.radians(yaw), math.radians(pitch)
    cam.fit_box(QVector3D(*lo), QVector3D(*hi))
    return hlr.hlr_drawing(_Cut(), cam, geometry=geo)


def a_axo_sheet(sh, dr, cut, k):
    """One cut-away on a sheet: fitted to the drawing area, the cut faces
    filled, the cut chords heavy, outlines medium, the rest fine."""
    x0, y0, x1, y1 = drawing_area()
    if dr is None or not len(dr.segs):
        sh.text(((x0 + x1) / 2, (y0 + y1) / 2), "ไม่มีชิ้นส่วนสำหรับรูปตัด", 4, "center")
        return
    import numpy as np
    xs = np.concatenate([dr.segs[:, 0], dr.segs[:, 2]])
    ys = np.concatenate([dr.segs[:, 1], dr.segs[:, 3]])
    w, h = float(xs.max() - xs.min()) or 1.0, float(ys.max() - ys.min()) or 1.0
    bw, bh = (x1 - x0) - 20, (y1 - y0) - 34
    sc = min(bw / w, bh / h)
    ox = x0 + 10 + (bw - w * sc) / 2 - float(xs.min()) * sc
    oy = y0 + 24 + (bh - h * sc) / 2 - float(ys.min()) * sc

    def P(x, y):
        return (ox + x * sc, oy + y * sc)
    from core import hlr
    for loop in dr.loops:
        if len(loop) >= 3:
            sh.fill([P(*q) for q in loop], "hatch", 0.18)
    widths = {getattr(hlr, "KIND_CUT", 2): 0.35, getattr(hlr, "KIND_PROFILE", 1): 0.25}
    for (a, b, c, d), kind in zip(dr.segs, dr.kinds):
        sh.line(P(a, b), P(c, d), "cut" if kind == getattr(hlr, "KIND_CUT", 2) else "wall",
                widths.get(int(kind), 0.13))
    caption(sh, ((x0 + x1) / 2, y0 + 10),
            f"รูปตัดทัศนียภาพ {cut[2]} (ตัดผ่าน{cut[3]})", "ภาพ 3 มิติ ไม่ระบุมาตราส่วน")


#: the services drawn on the plumbing 3-D sheet, each in its colour
ISO_KINDS = {"pipe_supply": ("iso_supply", (40, 90, 200)), "tap": ("iso_supply", (40, 90, 200)),
             "meter": ("iso_supply", (40, 90, 200)),
             "pipe_drain": ("iso_drain", (150, 90, 40)), "septic": ("iso_tank", (40, 110, 70)),
             "manhole": ("iso_tank", (40, 110, 70)), "grease": ("iso_tank", (40, 110, 70)),
             "fixture": ("iso_fix", (60, 60, 60)), "drain_pipe": ("iso_ring", (110, 110, 110)),
             "beam": ("iso_frame", (170, 170, 170)), "stump": ("iso_frame", (170, 170, 170)),
             "footing": ("iso_frame", (170, 170, 170)), "downspout": ("iso_drain", (150, 90, 40))}


_ISO_ROUND = ("pipe_supply", "pipe_drain", "drain_pipe", "downspout")


def sn_iso(sh, data, E):
    """ภาพ 3 มิติ การต่อท่อ: the cold-water system from the meter (and the
    stub left for the public main) to every fitting, the soil pipe to the
    inspection chamber and the septic tank, the grey water to the drain
    ring — seen obliquely from above with the ground frame faint, each
    system in its own colour, the parts named with leaders (as the
    plumbing isometrics of a standard set)."""
    import numpy as np

    from core import hlr
    from core.camera import OrbitCamera
    from PySide6.QtGui import QVector3D
    x0, y0, x1, y1 = drawing_area()
    groups, _c = B.build(data, ("structure",))
    keep = []
    for g in groups:
        rec = (getattr(g, "ext", None) or {}).get(B.EXT_KEY) or {}
        k = rec.get("kind")
        if k not in ISO_KINDS:
            continue
        if k == "beam" and not any("คานคอดิน" in str(r[1]) for r in rec.get("info") or []
                                   if len(r) > 1):
            continue                                    # the ground beams only
        keep.append((g, k))
    if not keep:
        sh.text(((x0 + x1) / 2, (y0 + y1) / 2), "ยังไม่มีระบบท่อ — วางสุขภัณฑ์ก่อน", 4, "center")
        return
    tris, hard = [], []
    boxes = []
    for g, k in keep:
        pts = []
        for f in g.mesh.faces:
            for a, b, c in f.triangulate():
                tris.append(((a.x(), a.y(), a.z()), (b.x(), b.y(), b.z()), (c.x(), c.y(), c.z())))
                pts += [(a.x(), a.y(), a.z())]
        for i_, e in enumerate(g.mesh.edges):
            if getattr(e, "hidden", False):
                continue
            if getattr(e, "soft", False) and (k != "drain_pipe" or i_ % 6):
                continue                               # a few lines along a round pipe
            p0, p1 = e.v0.position, e.v1.position
            if k in _ISO_ROUND and ((p1 - p0).length() < 0.05 or i_ % 4):
                # a round pipe: its little rings are below the line width at the sheet's scale and a quarter of
                # its lines along it draw it whole — 1/8 of the lines, the export ~5× faster (owner 27 Dec
                # «ปุ่มส่งออกแบบ รันนานมาก»: this drawing alone took ~30 s)
                continue
            hard.append(((p0.x(), p0.y(), p0.z()), (p1.x(), p1.y(), p1.z())))
        if pts:
            arr = np.array(pts)
            boxes.append((arr.min(axis=0) - 0.02, arr.max(axis=0) + 0.02, k, g))
    geo = (np.array(tris, dtype=float).reshape(-1, 3, 3), np.array(hard, dtype=float).reshape(-1, 2, 3),
           np.empty((0, 2, 3)), np.empty((0, 2, 3)))
    cam = OrbitCamera()
    cam.perspective = False
    cam.yaw, cam.pitch = math.radians(-125.0), math.radians(35.0)
    allp = geo[0].reshape(-1, 3)
    cam.fit_box(QVector3D(*allp.min(axis=0)), QVector3D(*allp.max(axis=0)))
    dr = hlr.hlr_drawing(_NoCut(), cam, geometry=geo)
    eye, right, up, _f = hlr.camera_basis(cam)
    if dr is None or not len(dr.segs):
        return
    xs = np.concatenate([dr.segs[:, 0], dr.segs[:, 2]])
    ys = np.concatenate([dr.segs[:, 1], dr.segs[:, 3]])
    w, h = float(xs.max() - xs.min()) or 1.0, float(ys.max() - ys.min()) or 1.0
    bw, bh = (x1 - x0) - 120, (y1 - y0) - 34
    sc = min(bw / w, bh / h)
    ox = x0 + 60 + (bw - w * sc) / 2 - float(xs.min()) * sc
    oy = y0 + 24 + (bh - h * sc) / 2 - float(ys.min()) * sc

    def P(x, y):
        return (ox + x * sc, oy + y * sc)

    def proj(p):
        d_ = np.array(p, dtype=float) - eye
        return P(float(d_ @ right), float(d_ @ up))
    for layer, rgb in ISO_KINDS.values():
        sh.colors[layer] = rgb
    # which part each drawn line belongs to: the part with a vertex in the
    # same 10 cm cell as the line's middle (pipes before the frame)
    cell = {}
    order = {"iso_supply": 0, "iso_drain": 0, "iso_tank": 1, "iso_fix": 1, "iso_ring": 2,
             "iso_frame": 3}
    for g, k in keep:
        layer = ISO_KINDS[k][0]
        if layer == "iso_frame":
            continue                                   # the default anyway
        for e in g.mesh.edges:
            p0, p1 = e.v0.position, e.v1.position
            L = math.dist((p0.x(), p0.y(), p0.z()), (p1.x(), p1.y(), p1.z()))
            n_ = max(1, int(L / 0.08))
            for t_ in range(n_ + 1):
                f_ = t_ / n_
                key = (int(math.floor((p0.x() + (p1.x() - p0.x()) * f_) / 0.1)),
                       int(math.floor((p0.y() + (p1.y() - p0.y()) * f_) / 0.1)),
                       int(math.floor((p0.z() + (p1.z() - p0.z()) * f_) / 0.1)))
                if order[layer] < order.get(cell.get(key, "iso_frame"), 9):
                    cell[key] = layer
    world = getattr(dr, "world", None)
    for i, ((a, b, c, d), kind) in enumerate(zip(dr.segs, dr.kinds)):
        layer = "iso_frame"
        if world is not None and len(world) > i:
            m = (np.array(world[i][0]) + np.array(world[i][1])) / 2
            ci = (int(math.floor(m[0] / 0.1)), int(math.floor(m[1] / 0.1)),
                  int(math.floor(m[2] / 0.1)))
            best = 9
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        lay = cell.get((ci[0] + dx, ci[1] + dy, ci[2] + dz))
                        if lay is not None and order[lay] < best:
                            best, layer = order[lay], lay
        wdt = 0.35 if layer in ("iso_supply", "iso_drain") else 0.25 if layer != "iso_frame" \
            else 0.13
        sh.line(P(a, b), P(c, d), layer, wdt)
    # the parts named, the leaders in two tidy columns
    names = {"septic": "ST-01 ถังบำบัดน้ำเสียสำเร็จรูป (ท่อเข้า-ออก Ø 4\" ท่ออากาศ Ø 2\")",
             "manhole": "MH บ่อพัก/บ่อตรวจ ค.ส.ล. (ฝาปิด)",
             "grease": "GT-01 บ่อดักไขมัน (ครัว)",
             "meter": "มาตรวัดน้ำ ½\" + ท่อวางรอเชื่อมประปา (อุดปลาย)",
             "tap": "ก๊อกสนาม Ø ½\" สูง 0.60 ม.",
             "pipe_supply": "ท่อน้ำดี PVC Ø ½\"–¾\" ใต้คานคอดิน (ข้อต่อทุกจุดเลี้ยว)",
             "fixture": "สุขภัณฑ์ (จุดต่อน้ำดี/น้ำทิ้ง)",
             "drain_pipe": "ท่อระบายน้ำ ค.ส.ล. Ø 0.30 ม. รอบอาคาร"}
    left, right_ = [], []
    seen = set()
    for lo, hi, k, g in boxes:
        nm = None
        if k == "pipe_drain":
            nm = "ท่อโสโครก PVC Ø 4\" ลาด 1:100 → MH → ถังบำบัด" if "โสโครก" in g.name else \
                "ท่อน้ำทิ้ง PVC Ø 2\" ลาด 1:100 → บ่อพัก" if "น้ำทิ้ง" in g.name else \
                "ท่อน้ำผ่านการบำบัด → ท่อระบายน้ำ"
        else:
            nm = names.get(k)
        if not nm or nm in seen:
            continue
        seen.add(nm)
        c3 = (lo + hi) / 2
        pt = proj(c3)
        (left if pt[0] < (x0 + x1) / 2 else right_).append((pt, nm))
    leaders(sh, right_, x1 - 58, "right")
    leaders(sh, left, x0 + 58, "left")
    # the legend of colours
    ly = y0 + 22
    for i, (txt, layer) in enumerate((("ท่อน้ำดี (ประปา)", "iso_supply"),
                                      ("ท่อน้ำเสีย/น้ำทิ้ง/ท่อลงน้ำฝน", "iso_drain"),
                                      ("ถังบำบัด บ่อพัก บ่อตรวจ", "iso_tank"),
                                      ("โครงสร้างใต้ถุน (คานคอดิน ตอม่อ)", "iso_frame"))):
        sh.line((x0 + 4 + i * 70, ly), (x0 + 14 + i * 70, ly), layer, 0.6)
        sh.text((x0 + 16 + i * 70, ly - 0.8), txt, 2.0)
    caption(sh, ((x0 + x1) / 2, y0 + 8), "ภาพ 3 มิติ การต่อท่อน้ำดี ท่อน้ำเสีย ถังบำบัด",
            "ไม่ระบุมาตราส่วน")


class Side3D:
    """The 3-D half of a «2D + 3D» sheet: for a floor plan the building cut
    1.20 m above that floor and seen from above; for the roof plan and the
    elevations the whole building; for a section the cut-away along it —
    vector drawings (hidden lines removed) with the overall dimensions
    drawn in the 3-D view too. Each view is worked out once."""

    def __init__(self, data, E):
        self.data, self.E = data, E
        self.groups = None
        self.cache = {}
        s = E["settings"]
        self.lift = B.floor_lift(s)
        xs, ys = grids(E)
        self.box = (min(xs), min(ys), max(xs), max(ys)) if xs and ys else (0, 0, 1, 1)

    def view_for(self, sh):
        t = sh.title or ""
        if sh.group not in ("A", "S", "SN", "EE", "M"):
            return None
        import re
        m = re.search(r"ชั้น\s*(\d+)", t)
        k = int(m.group(1)) - 1 if m else 0
        if t.startswith("รูปด้านภายใน") or "ห้องน้ำ" in t:
            return None                       # the bathroom's inside elevations: 2-D only
        if t.startswith("รูปด้าน"):
            side = (1, 0) if "ขวา" in t.split()[0] or t.startswith("รูปด้านขวา") else \
                (0, 1) if t.startswith("รูปด้านหลัง") else (-1, 0) if t.startswith("รูปด้านซ้าย") \
                else (0, -1)
            return ("whole", side)
        if t.startswith("รูปตัด"):
            cuts = section_cuts(self.E, min(k, self.E["n"] - 1))
            return ("cut", cuts[0]) if cuts else ("whole", (0, -1))
        if t.startswith("แปลนหลังคา"):
            return ("whole", (0, -1))
        if t.startswith("แปลนฐานราก") or "ฐานราก" in t.split(" ")[0]:
            return ("plan", -1)
        if t.startswith("แปลน") or t.startswith("ผัง"):
            if t.startswith("ผังบริเวณ"):
                return None
            return ("plan", min(max(k, 0), self.E["n"] - 1))
        return None

    def _groups(self):
        if self.groups is None:
            self.groups, _c = B.build(self.data, ("structure", "roof"))
        return self.groups

    def _hlr(self, key):
        if key in self.cache:
            return self.cache[key]
        from PySide6.QtGui import QVector3D

        from core import hlr
        from core.camera import OrbitCamera
        from core.section import SectionPlane
        kind, arg = key
        geo = _axo_geometry(self._groups(), WHOLE_SKIP if kind == "whole" else None)
        if not len(geo[0]):
            self.cache[key] = None
            return None
        plane = None
        yaw_deg, pitch = -125.0, 30.0
        if kind == "plan":
            z = (0.05 if arg < 0 else arg * self.E["H"] + 1.20) + self.lift
            plane = SectionPlane(QVector3D(0, 0, z), QVector3D(0, 0, 1), active=True)
            pitch = 48.0
        elif kind == "cut":
            axis, at = arg[0], float(arg[1])
            if axis == "x":
                plane = SectionPlane(QVector3D(at, 0, 0), QVector3D(-1, 0, 0), active=True)
                yaw_deg = 180.0 + 35.0
            else:
                plane = SectionPlane(QVector3D(0, at, 0), QVector3D(0, -1, 0), active=True)
                yaw_deg = -90.0 - 35.0
            pitch = 26.0
        else:
            side = arg
            # look at the named face from its front-right corner
            yaw_deg = {(0, -1): -125.0, (1, 0): -35.0, (0, 1): 55.0, (-1, 0): 145.0}.get(side, -125.0)

        class _Cut:
            show_section_cuts = True

            def active_section(self):
                return plane
        pts = geo[0].reshape(-1, 3)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        if plane is not None and kind == "plan":
            hi = hi.copy()
            hi[2] = min(hi[2], plane.point.z())
        cam = OrbitCamera()
        cam.perspective = False
        cam.yaw, cam.pitch = math.radians(yaw_deg), math.radians(pitch)
        cam.fit_box(QVector3D(*lo), QVector3D(*hi))
        dr = hlr.hlr_drawing(_Cut() if plane is not None else None, cam, geometry=geo) \
            if plane is not None else hlr.hlr_drawing(_NoCut(), cam, geometry=geo)
        basis = hlr.camera_basis(cam)
        self.cache[key] = (dr, basis, float(hi[2]))
        return self.cache[key]

    def draw(self, sh, view, box):
        got = self._hlr(view)
        x0, y0, x1, y1 = box
        if got is None or got[0] is None or not len(got[0].segs):
            return
        dr, (eye, right, up, _fwd), ztop = got
        import numpy as np
        X0, Y0, X1, Y1 = self.box
        half = float(self.E["lib"]["C1"]["b"]) / 2
        a0, b0, a1, b1 = X0 - half, Y0 - half, X1 + half, Y1 + half
        if view[0] == "cut":
            # only what is left behind the cut is drawn: measure that part
            axis, at = view[1][0], float(view[1][1])
            if axis == "x":
                a0 = max(a0, at)
            else:
                b0 = max(b0, at)
        gz = self.lift
        off = 1.2
        dims = [((a0, b0 - off, gz), (a1, b0 - off, gz), f"{a1 - a0:.2f}"),
                ((a1 + off, b0, gz), (a1 + off, b1, gz), f"{b1 - b0:.2f}")]
        if view[0] != "plan":
            dims.append(((a0 - off, b0 - off, 0.0), (a0 - off, b0 - off, ztop),
                         f"{ztop:.2f}"))

        def proj(p):
            d_ = np.array(p, dtype=float) - eye
            return float(d_ @ right), float(d_ @ up)
        xs = list(np.concatenate([dr.segs[:, 0], dr.segs[:, 2]]))
        ys = list(np.concatenate([dr.segs[:, 1], dr.segs[:, 3]]))
        for a, b, _t in dims:
            for p in (a, b):
                q = proj(p)
                xs.append(q[0])
                ys.append(q[1])
        w = (max(xs) - min(xs)) or 1.0
        h = (max(ys) - min(ys)) or 1.0
        bw, bh = (x1 - x0) - 12, (y1 - y0) - 30
        sc = min(bw / w, bh / h)
        ox = x0 + 6 + (bw - w * sc) / 2 - min(xs) * sc
        oy = y0 + 22 + (bh - h * sc) / 2 - min(ys) * sc

        def P(x, y):
            return (ox + x * sc, oy + y * sc)
        from core import hlr
        for loop in dr.loops:
            if len(loop) >= 3:
                sh.fill([P(*q) for q in loop], "hatch", 0.18)
        widths = {getattr(hlr, "KIND_CUT", 2): 0.35, getattr(hlr, "KIND_PROFILE", 1): 0.25}
        for (a, b, c, d), kind in zip(dr.segs, dr.kinds):
            sh.line(P(a, b), P(c, d), "cut" if kind == getattr(hlr, "KIND_CUT", 2) else "wall",
                    widths.get(int(kind), 0.13))
        # the dimensions, drawn in the 3-D view
        for a, b, label in dims:
            pa, pb = P(*proj(a)), P(*proj(b))
            sh.line(pa, pb, "dim", 0.18)
            ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0]))
            if ang > 90:
                ang -= 180
            elif ang < -90:
                ang += 180
            for q in (pa, pb):
                sh.line((q[0] - 0.9, q[1] - 0.9), (q[0] + 0.9, q[1] + 0.9), "dim", 0.3)
            m = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
            nrm = math.radians(ang + 90)
            sh.text((m[0] + math.cos(nrm) * 1.2, m[1] + math.sin(nrm) * 1.2), label, 2.2,
                    "center", "dim", angle=ang)
        names = {"plan": "ภาพ 3 มิติ ตัดที่ระดับ +1.20 ม. เหนือพื้น", "cut": "รูปตัดทัศนียภาพ",
                 "whole": "ภาพทัศนียภาพ 3 มิติ"}
        title_ = names.get(view[0], "ภาพ 3 มิติ") if not (view[0] == "plan" and view[1] < 0) \
            else "ภาพ 3 มิติ ฐานราก คานคอดิน"
        if x1 - x0 < 125:                     # a narrow 3-D box: a short title, never past its edges
            title_ = {"plan": "ภาพ 3 มิติ (ตัด +1.20 ม.)", "cut": "รูปตัดทัศนียภาพ",
                      "whole": "ภาพ 3 มิติ"}.get(view[0], "ภาพ 3 มิติ")
        caption(sh, ((x0 + x1) / 2, y0 + 6), title_, "พร้อมเส้นระยะ (ม.)")


class Whole3D(Side3D):
    """The 3-D view of a job with no house (a sports dome, a boxing camp — review 30 Dec: their «_3D» DXF had no
    model): the whole built model, hidden lines removed, its overall size from the model itself."""

    def __init__(self, data):
        s_ = B.settings_of(data)
        self.data, self.groups, self.cache = data, None, {}
        self.E = {"settings": s_, "H": 3.0, "lib": {"C1": {"b": 0.0}}, "n": 1}
        self.lift = B.floor_lift(s_)
        self.box = (0.0, 0.0, 1.0, 1.0)
        geo = _axo_geometry(self._groups(), WHOLE_SKIP)
        if len(geo[0]):
            pts = geo[0].reshape(-1, 3)
            self.box = (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))


def whole_3d_sheet(sh, data):
    """Two 3-D views of the whole model (front-right and back-left) side by side."""
    v3 = Whole3D(data)
    x0, y0, x1, y1 = drawing_area()
    mid = (x0 + x1) / 2
    v3.draw(sh, ("whole", (0, -1)), (x0, y0, mid - 2, y1))
    v3.draw(sh, ("whole", (0, 1)), (mid + 2, y0, x1, y1))


class _NoCut:
    show_section_cuts = False

    def active_section(self):
        return None


def axo_sheets(data, group="A"):
    """(Sheet, painter) for every floor's two cuts as cut-away 3D views."""
    E = B.elements(data)
    if not E["floors"] or not E["footings"]:
        return []
    d = dict(data, settings=dict(data.get("settings") or {}, tiles_3d=False))
    groups, _c = B.build(d)
    out = []
    seen = set()
    for k in range(E["n"]):
        for cut in section_cuts(E, k):
            key = (cut[0], round(float(cut[1]), 3))
            if key in seen:                 # the same plane cuts every floor
                continue
            seen.add(key)

            def paint(sh, _a, cut=cut, k=k):
                a_axo_sheet(sh, section_axo(groups, cut), cut, k)
            out.append((f"รูปตัดทัศนียภาพ {cut[2]}", paint))
    return out


def build_sections(data, info=None) -> list:
    """The building sections alone: one sheet per floor (X and Y, the
    first through a bathroom), framed and numbered."""
    info = dict(info or {})
    E = B.elements(data)
    if not E["floors"] or not E["footings"]:
        return []
    from core import wanic_fence as FE
    info.setdefault("fence", FE.fence_of(data))
    L = B.roof_lines(data)
    out = []
    for k in range(E["n"]):
        cuts = section_cuts(E, k)
        sh = Sheet(f"A-S{k + 1}", " ".join(f"รูปตัด {c[2]}" for c in cuts) or "รูปตัด",
                   "-", "A")
        out.append(sh)
    painters = [lambda sh, i=i: _set_scale(sh, a_section_sheet(sh, E, L, i, info.get("simple_sections", True)))
                for i in range(len(out))]
    if info.get("axo_sections"):
        for title, paint in axo_sheets(data):
            out.append(Sheet(f"A-S{len(out) + 1}", title, "-", "A"))
            painters.append(lambda sh, p=paint: p(sh, None))
    for i, (sh, paint) in enumerate(zip(out, painters), 1):
        sh.number = i
        paint(sh)
        frame(sh, info, len(out))
    return out


# ---------------------------------------------------------------------------
# Front matter: the cover and the contents (สารบัญ), as the standard sets
# open (แบบบ้านเพื่อประชาชน / บ้านสานฝัน …) — no emblem, the owner's own set
# ---------------------------------------------------------------------------

def g_cover(sh, E, info, sheets, boq):
    W, H_ = PAPER
    m = MARGIN
    sh.rect(m, m, W - m, H_ - m, "frame", 0.7)
    sh.rect(m + 3, m + 3, W - m - 3, H_ - m - 3, "frame", 0.25)
    cx = W / 2
    if info.get("cover_image"):
        return _cover_with_picture(sh, E, info, sheets, boq)
    sh.text((cx, H_ - 48), "แบบก่อสร้าง", 9.0, "center", "title", True)
    proj = info.get("project") or "อาคาร"
    for i, line in enumerate(_wrap(proj, 40)[:2]):
        sh.text((cx, H_ - 72 - i * 12), line, 10.0, "center", "title", True)
    y = H_ - 104
    for line in info.get("summary") or []:
        sh.text((cx, y), line, 4.0, "center", "text")
        y -= 7
    if info.get("location"):
        sh.text((cx, y - 3), f"สถานที่ก่อสร้าง {info['location']}", 4.2, "center", "text")
        y -= 10
    if info.get("owner"):
        sh.text((cx, y - 3), f"เจ้าของ {info['owner']}", 4.2, "center", "text")
        y -= 10
    groups = []
    for g, th in GROUP_TH.items():
        n = sum(1 for s in sheets if s.group == g) if g != "BOQ" else len(boq)
        if n and g != "G":
            groups.append(f"{th} {n} แผ่น")
    y -= 6
    for i, line in enumerate(groups):
        sh.text((cx, y - i * 6.5), "• " + line, 3.4, "center", "text")
    yb = m + 42
    sh.line((cx - 45, yb + 8), (cx + 45, yb + 8), "title", 0.13, True)
    sh.text((cx, yb + 3), f"({NAME})", 4.2, "center", "title", True)
    sh.text((cx, yb - 3), ROLE, 3.4, "center", "title")
    sh.text((cx, m + 18), f"{info.get('office') or 'WANICNSURVEY'} · "
                          f"{info.get('date') or thai_date()}", 3.0, "center", "title")
    sh.text((cx, m + 10), f"จัดทำด้วย WANICNSURVEY · {FULL}", 2.2, "center", "title")


def _cover_with_picture(sh, E, info, sheets, boq):
    """The cover with the building as the 3D model shows it (the picture
    the export took of the model) under the title, the summary and the
    sheet families beside each other beneath it."""
    W, H_ = PAPER
    m = MARGIN
    cx = W / 2
    sh.text((cx, H_ - 28), "แบบก่อสร้าง", 7.0, "center", "title", True)
    proj = info.get("project") or "อาคาร"
    sh.text((cx, H_ - 42), _wrap(proj, 60)[0], 7.0, "center", "title", True)
    box = (cx - 115, H_ - 178, cx + 115, H_ - 52)
    sh.image(box, info["cover_image"])
    sh.rect(*box, "frame", 0.25)
    sh.text((box[2], box[1] - 3.5), "ภาพจำลองอาคารจากโมเดล 3 มิติ", 2.2, "right", "text")
    y = box[1] - 12
    lines = list(info.get("summary") or [])
    if info.get("location"):
        lines.append(f"สถานที่ก่อสร้าง {info['location']}")
    if info.get("owner"):
        lines.append(f"เจ้าของ {info['owner']}")
    for i, line in enumerate(lines[:7]):
        sh.text((cx - 112, y - i * 6.0), line, 3.4, "left", "text")
    groups = []
    for g, th in GROUP_TH.items():
        n = sum(1 for s in sheets if s.group == g) if g != "BOQ" else len(boq)
        if n and g != "G":
            groups.append(f"{th} {n} แผ่น")
    for i, line in enumerate(groups[:7]):
        sh.text((cx + 18, y - i * 6.0), "• " + line, 3.2, "left", "text")
    yb = m + 30
    sh.line((cx - 45, yb + 8), (cx + 45, yb + 8), "title", 0.13, True)
    sh.text((cx, yb + 3), f"({NAME})", 4.0, "center", "title", True)
    sh.text((cx, yb - 3), ROLE, 3.2, "center", "title")
    sh.text((cx, m + 12), f"{info.get('office') or 'WANICNSURVEY'} · "
                          f"{info.get('date') or thai_date()} · จัดทำด้วย WANICNSURVEY · {FULL}",
            2.4, "center", "title")


def g_contents(sh, E, info, sheets, boq):
    """สารบัญ: every family with its sheet range and first page, the bill
    of quantities after them — like the contents page of the standard
    house sets."""
    W, H_ = PAPER
    m = MARGIN
    sh.rect(m, m, W - m, H_ - m, "frame", 0.5)
    cx = W / 2
    sh.text((cx, H_ - 30), "สารบัญ", 6.0, "center", "title", True)
    proj = info.get("project") or "อาคาร"
    sh.text((cx, H_ - 42), proj, 4.6, "center", "title", True)
    sub = f"อาคาร {E['n']} ชั้น"
    sh.fill([(cx - 50, H_ - 57), (cx + 50, H_ - 57), (cx + 50, H_ - 49), (cx - 50, H_ - 49)],
            "hatch", 0.85)
    sh.text((cx, H_ - 55), sub, 3.6, "center", "title", True)
    # the «/ N» of every title block counts the drawings only (10 Dec review: «/59» on a 61-page file)
    sh.text((cx, H_ - 64), f"แบบ {len(sheets)} แผ่น (ไม่นับปกและสารบัญ)"
            + (f" · ประมาณราคา {len(boq)} แผ่น" if boq else ""), 2.8, "center", "text")
    cols = [(m + 30, m + 175), (cx + 15, W - m - 30)]
    left = [g for g in ("A", "S", "SN", "EE", "M") if any(s.group == g for s in sheets)]
    y = H_ - 78
    x0, x1 = cols[0]
    sh.text((x1, y + 8), "หน้า", 3.4, "right", "title", True)
    for g in left:
        mine = [s for s in sheets if s.group == g]
        sh.text((x0, y), f"{GROUP_TH[g]}", 4.0, "left", "title", True)
        y -= 8
        rng = f"แผ่นที่ {mine[0].code} ถึงแผ่นที่ {mine[-1].code}" if len(mine) > 1 \
            else f"แผ่นที่ {mine[0].code}"
        sh.circle((x0 + 6, y + 1), 0.9, "text", 0.9)
        sh.text((x0 + 10, y), rng, 3.2, "left", "text")
        sh.line((x0 + 10 + len(rng) * 1.7, y + 0.2), (x1 - 12, y + 0.2), "dim", 0.1, True)
        sh.text((x1, y), str(mine[0].number), 3.2, "right", "text")
        y -= 13
    x0, x1 = cols[1]
    y = H_ - 78
    sh.text((x1, y + 8), "หน้า", 3.4, "right", "title", True)
    if boq:
        first = len(sheets) + 1
        sh.text((x0, y), "บัญชีแสดงปริมาณวัสดุและแรงงาน (BOQ)", 4.0, "left", "title", True)
        y -= 8
        rng = f"แบบ ปร.1 จำนวน {len(boq)} แผ่น"
        sh.circle((x0 + 6, y + 1), 0.9, "text", 0.9)
        sh.text((x0 + 10, y), rng, 3.2, "left", "text")
        sh.line((x0 + 10 + len(rng) * 1.7, y + 0.2), (x1 - 12, y + 0.2), "dim", 0.1, True)
        sh.text((x1, y), str(first), 3.2, "right", "text")
        y -= 13
    sh.text((x0, y), "รายการประกอบแบบและสัญลักษณ์", 4.0, "left", "title", True)
    y -= 8
    for g in left:
        idx = next((s for s in sheets if s.group == g), None)
        if idx is None:
            continue
        sh.circle((x0 + 6, y + 1), 0.9, "text", 0.9)
        sh.text((x0 + 10, y), f"{GROUP_TH[g]} — แผ่นที่ {idx.code}", 3.0, "left", "text")
        sh.text((x1, y), str(idx.number), 3.0, "right", "text")
        y -= 7
    sh.text((cx, m + 14), f"({NAME}) {ROLE}", 2.8, "center", "title")
    sh.text((cx, m + 7), f"จัดทำด้วย WANICNSURVEY · {FULL}", 2.0, "center", "title")


# ---------------------------------------------------------------------------
# ปร.1 — the bill of quantities at the end of the book (2569 form names)
# ---------------------------------------------------------------------------

#: (header, sub-header, width mm, align)
BOQ_COLS = [("ลำดับที่", "", 16, "center"), ("รายการ", "", 134, "left"),
            ("จำนวน", "", 24, "right"), ("หน่วย", "", 18, "center"),
            ("ราคาวัสดุ", "ราคาหน่วยละ", 26, "right"),
            ("", "จำนวนเงิน", 32, "right"),
            ("ค่าแรงงาน", "ราคาหน่วยละ", 26, "right"),
            ("", "จำนวนเงิน", 32, "right"),
            ("รวมค่าวัสดุ", "และค่าแรงงาน", 34, "right"),
            ("หมายเหตุ", "", 44, "left")]
BOQ_ROW = 6.0
BOQ_DESC = 72                       # characters per line of รายการ


#: a BOQ cell whose price is still to be found: drawn as a dashed line across the cell (owner 30 Dec)
DASH = "\u2012\u2012\u2012"


def _money(v, show=True) -> str:
    return f"{v:,.2f}" if show and v else ""


def boq_rows(result, show_prices=True):
    """The ปร.1 lines: (kind, cells) — kind "group" / "item" / "total";
    the summary first, as the department's book does."""
    groups = result.get("groups") or []
    summary = [("head", ["", "สรุปงาน"] + [""] * 8)]
    gm = gl = 0.0
    for gi, (_k, th, rows) in enumerate(groups, 1):
        m = sum(r["mat_total"] for r in rows)
        lab = sum(r["lab_total"] for r in rows)
        gm, gl = gm + m, gl + lab
        summary.append(("item", [str(gi), th, "", "รวม", "",
                                 _money(m, show_prices), "",
                                 _money(lab, show_prices),
                                 _money(m + lab, show_prices), ""]))
    from core import wanic_quantities as Q
    t = result.get("totals") or Q._totals(result.get("lines") or [])
    summary.append(("total", ["", "รวมค่าวัสดุและค่าแรงงาน", "",
                              "", "", _money(gm, show_prices), "",
                              _money(gl, show_prices),
                              _money(gm + gl, show_prices), ""]))
    F = t.get("F", 1.0)
    summary.append(("item", ["", "ค่างานต้นทุน (หมวด 1–15 และ 17 ครุภัณฑ์จัดจ้าง)", "", "",
                             "", "", "", "", _money(t.get("work", gm + gl), show_prices),
                             ""]))
    summary.append(("item", ["", "Factor F (ว 481 งานก่อสร้างอาคาร)", "", "", "", "",
                             "", "", f"× {F:.4f}" if show_prices else "",
                             "ค่าจ้างล่วงหน้า 0% ประกันผลงาน 0% VAT 7%"]))
    summary.append(("item", ["", "ค่างานต้นทุน × Factor F", "", "", "", "", "", "",
                             _money(t.get("after_f", (gm + gl) * F), show_prices), ""]))
    if t.get("no_f"):
        summary.append(("item", ["", f"ครุภัณฑ์จัดซื้อ + ภาษีมูลค่าเพิ่ม {Q.VAT_PCT:g}%",
                                 "", "", "", "", "", "",
                                 _money(t["equip"] + t["equip_vat"], show_prices),
                                 "ไม่คูณ Factor F (ปร.2)"]))
        summary.append(("item", ["", "วัสดุ และวัสดุคงทน", "", "", "", "", "", "",
                                 _money(t["supply"], show_prices), "ไม่คูณ Factor F"]))
    summary.append(("total", ["", "รวมเป็นเงินทั้งสิ้น (รวม Factor F แล้ว)", "", "",
                              "", "", "", "", _money(t.get("with_f", (gm + gl) * F),
                                                     show_prices),
                              "ราคานี้รวม Factor F แล้ว"]))
    left = sum(1 for ln in result.get("lines") or [] if ln.get("missing"))
    if left:                                         # owner 25 Dec: exported for the user to check
        summary.append(("item", ["", f"⚠ ยังไม่มีราคา {left} รายการ — ยอดรวมนี้ยังไม่ครบ ตรวจสอบและกรอกราคาก่อนใช้งาน",
                                 "", "", "", "", "", "", "", "ดูหมายเหตุ «ยังไม่มีราคา»"]))
        # review 29 Dec (งานประตูหน้าต่างมีแต่ค่าแรง): each trade that still lacks prices, how many — and the way to fill
        # them (ปุ่มสืบราคาร้านค้า: the shops' own prices, the source written on the line; never guessed)
        for gi, (_k, th, rows) in enumerate(groups, 1):
            n_ = sum(1 for ln in rows if ln.get("missing"))
            if n_:
                summary.append(("item", ["", f"   • หมวด {gi} {th}: ยังไม่มีราคา {n_} จาก {len(rows)} รายการ", "", "",
                                         "", "", "", "", "", "กรอกราคา หรือปุ่ม «🏪 สืบราคาร้านค้า»"]))
    body = []
    for gi, (_k, th, rows) in enumerate(groups, 1):
        body.append(("head", [str(gi), th] + [""] * 8))
        for li, ln in enumerate(rows, 1):
            note = (ln.get("note") or "")
            if ln.get("missing") and "ยังไม่มีราคา" not in note:      # owner 25 Dec: exported anyway, marked
                miss = ln["missing"] if isinstance(ln["missing"], (list, tuple)) else []
                note = ("ยังไม่มีราคา" + (" (" + ", ".join(miss[:3]) + ")" if miss else "")
                        + (" · " + note if note else ""))
            miss_ = ln.get("missing") or []
            miss_ = miss_ if isinstance(miss_, (list, tuple)) else ["ค่าวัสดุ", "ค่าแรง"]
            no_mat = show_prices and any("วัสดุ" in str(x) or "ราคา" == str(x) for x in miss_)
            no_lab = show_prices and any("แรง" in str(x) for x in miss_)
            # a price still to be found shows as a dashed line (owner 30 Dec «มีเส้นปะไว้ ผู้ใช้จะได้เข้าใจง่าย
            # ว่าต้องไปสืบราคาเพิ่มเติมจากราคาพาณิชย์จังหวัด และบัญชีค่าแรง») — never a blank that reads as nought
            # owner 2 Jan «รายการไหนที่ยังไม่มีราคา ใส่เส้นปะทั้งหมด»: every price cell with no amount — a price
            # still to find, or one counted in another line (the formwork's timber, the tie wire's labour)

            def cell(v, no):
                return DASH if show_prices and (no or not v) else _money(v, show_prices)
            body.append(("item", [
                f"{gi}.{li}", ln["desc"], f"{ln['qty']:,.2f}", ln["unit"],
                cell(ln["mat"], no_mat), cell(ln["mat_total"], no_mat),
                cell(ln["lab"], no_lab), cell(ln["lab_total"], no_lab),
                cell(ln["total"], False), note]))
        m = sum(r["mat_total"] for r in rows)
        lab = sum(r["lab_total"] for r in rows)
        body.append(("total", ["", f"รวมข้อ {gi} {th}", "", "", "",
                               _money(m, show_prices), "",
                               _money(lab, show_prices),
                               _money(m + lab, show_prices), ""]))
    return summary, body


def _boq_page(sh, info, result, page, pages):
    W, H = PAPER
    m = MARGIN
    sh.rect(m, m, W - m, H - m, "frame", 0.5)
    x0 = m + 5
    y = H - m - 7
    sh.text((W - m - 5, y), info.get("_form") or "แบบ ปร.1", 3.0, "right", "title", True)
    proj = info.get("project") or "อาคาร"
    sh.text((W / 2, y), (info.get("_title") or "แบบแสดงรายการ ปริมาณงาน และราคา ค่างานต้นทุน") +
            f"  {proj}", 3.6, "center", "title", True)
    y -= 6.5
    sh.text((x0, y), f"สถานที่ก่อสร้าง  {info.get('location') or '-'}", 2.6)
    sh.text((x0 + 150, y), f"แบบเลขที่  {info.get('drawing_no') or '-'}", 2.6)
    sh.text((x0 + 260, y), "รายการเลขที่  -", 2.6)
    y -= 5.5
    sh.text((x0, y), f"หน่วยงาน  {info.get('owner') or info.get('office') or '-'}",
            2.6)
    sh.text((x0 + 150, y), f"ประมาณราคาเมื่อวันที่  {info.get('date') or thai_date()}",
            2.6)
    y -= 5.5
    sh.text((x0, y), f"ประมาณการโดย  {info.get('preparer') or NAME}", 2.6)
    ref = result.get("price_ref") or ""
    if ref:
        sh.text((x0 + 150, y), ref, 2.4)
    sh.text((W - m - 5, y), "หน่วย : บาท", 2.6, "right")
    # two-row header
    y -= 3
    top = y
    x = x0
    h1, h2 = 6.0, 6.0
    sh.line((x0, top), (x0 + sum(c[2] for c in BOQ_COLS), top), "text", 0.35)
    for i, (a, b, w, _al) in enumerate(BOQ_COLS):
        if a and b:                                  # spans two columns
            span = w + BOQ_COLS[i + 1][2] if i + 1 < len(BOQ_COLS) and \
                not BOQ_COLS[i + 1][0] else w
            if a in ("ราคาวัสดุ", "ค่าแรงงาน"):
                sh.text((x + span / 2, top - h1 + 1.8), a, 2.4, "center",
                        "text", True)
                sh.line((x, top - h1), (x + span, top - h1), "text", 0.18)
                sh.text((x + w / 2, top - h1 - h2 + 1.8), b, 2.2, "center",
                        "text", True)
            else:
                sh.text((x + w / 2, top - h1 + 1.8), a, 2.4, "center", "text",
                        True)
                sh.text((x + w / 2, top - h1 - h2 + 1.8), b, 2.4, "center",
                        "text", True)
        elif b:
            sh.text((x + w / 2, top - h1 - h2 + 1.8), b, 2.2, "center",
                    "text", True)
        else:
            sh.text((x + w / 2, top - h1 - 1.2), a, 2.4, "center", "text",
                    True)
        x += w
    y = top - h1 - h2
    sh.line((x0, y), (x0 + sum(c[2] for c in BOQ_COLS), y), "text", 0.35)
    return top, y


def build_missing_prices(data, info=None) -> list:
    """แบบ ปร.4 เฉพาะรายการที่ยังไม่มีราคาวัสดุ (owner, 30 Nov): the BOQ lines still orange, in the
    form's table with the quantities and units — the materials still to be priced named in the
    note column — for the market survey; [] when every line has its price."""
    from core import wanic_quantities as Q
    info = dict(info or {})
    result = Q.priced(data)
    groups = [(k, th, [ln for ln in rows if ln.get("missing")]) for k, th, rows in result.get("groups") or []]
    groups = [g for g in groups if g[2]]
    if not groups:
        return []
    st = Q.price_status(data, result)
    res2 = dict(result, groups=[(k, th, [dict(ln, note="ยังไม่มี" + "และ".join(ln["missing"])
                                              if isinstance(ln["missing"], (list, tuple)) else "ยังไม่มีราคา")
                                         for ln in rows]) for k, th, rows in groups])
    info.update(_form="แบบ ปร.4", _title="รายการที่ยังไม่มีราคาวัสดุ (สำหรับสืบราคา)", _only_body=True,
                _missing_kinds=st.get("missing") or [])
    return build_boq(data, info, res2)


def build_boq(data, info=None, result=None) -> list:
    """The ปร.1 pages (A3, same paper as the drawings) from the BOQ of
    :func:`core.wanic_quantities.compute`, summary first."""
    from core import wanic_quantities as Q
    info = dict(info or {})
    result = result if result is not None else Q.priced(data)
    if not result.get("groups"):
        return []
    show = bool(info.get("boq_prices", True))
    summary, body = boq_rows(result, show)
    W, H = PAPER
    bottom = MARGIN + 30
    pages: list = []
    cur = None

    def new_page():
        sh = Sheet(f"ปร.1-{len(pages) + 1}", "แบบแสดงรายการ ปริมาณงาน และราคา ค่างานต้นทุน (ปร.1)",
                   "-", "BOQ")
        pages.append(sh)
        return sh

    def emit(rows):
        nonlocal cur
        cur = new_page()
        state = {"y": None, "top": None}
        state["top"], state["y"] = _boq_page(cur, info, result, 0, 0)
        tops = [state]
        for kind, cells in rows:
            desc = _wrap(cells[1], BOQ_DESC)
            note = _wrap(cells[9], 23) if cells[9] else [""]
            n = max(len(desc), len(note))
            hgt = BOQ_ROW + (n - 1) * 3.8
            if state["y"] - hgt < bottom:
                _close_table(cur, state)
                cur = new_page()
                state = {}
                state["top"], state["y"] = _boq_page(cur, info, result, 0, 0)
                tops.append(state)
            y = state["y"]
            x = MARGIN + 5
            bold = kind in ("head", "total")
            for ci, (_a, _b, w, al) in enumerate(BOQ_COLS):
                if cells[ci] == DASH:                      # still to be priced: a dashed line across the cell
                    cur.line((x + 2.0, y - 3.4), (x + w - 2.0, y - 3.4), "text", 0.35, True)
                    x += w
                    continue
                lines = desc if ci == 1 else note if ci == 9 else [cells[ci]]
                for li, t in enumerate(lines):
                    tx = x + 1.5 if al == "left" else x + w - 1.5 \
                        if al == "right" else x + w / 2
                    sh_al = "left" if al == "left" else al
                    cur.text((tx, y - 4.2 - li * 3.8), t,
                             2.0 if ci == 9 else 2.3, sh_al, "text",
                             bold and ci != 9)
                x += w
            state["y"] = y - hgt
            if kind == "total":
                cur.line((MARGIN + 5, state["y"]), (MARGIN + 5 + sum(
                    c[2] for c in BOQ_COLS), state["y"]), "text", 0.25)
        _close_table(cur, state)
        return state["y"]

    if not info.get("_only_body"):
        emit(summary)
    y = emit(body)
    last = pages[-1]
    if info.get("_missing_kinds"):                   # the materials to price, under the table
        kinds = list(info["_missing_kinds"])
        txt = f"วัสดุที่ยังไม่มีราคา {len(kinds)} ชนิด: " + " · ".join(kinds)
        for i, ln in enumerate(_wrap(txt, 150)[:6]):
            last.text((MARGIN + 5, max(y - 6 - i * 4.0, MARGIN + 30)), ln, 2.3)
        y -= 6 + 4.0 * min(len(_wrap(txt, 150)), 6)
    # signatures under the last table
    sy = max(y - 10, MARGIN + 18)
    prep = info.get("preparer") or NAME
    role = info.get("preparer_role") or ROLE
    last.text((W - 120, sy), "ลงชื่อ ……………………………………… ผู้ประมาณราคา", 2.6)
    last.text((W - 98, sy - 5), f"({prep})", 2.6, "center")
    last.text((W - 98, sy - 10), role, 2.4, "center")
    for i, sh in enumerate(pages, 1):
        sh.number = i
        sh.text((W - MARGIN - 5, MARGIN - 4.5), f"แผ่นที่ {i} / {len(pages)}",
                2.2, "right", "title")
        sh.text((MARGIN + 1, MARGIN - 4.5), f"จัดทำด้วย WANICNSURVEY · {FULL}",
                1.8, "left", "title")
        sh.text((MARGIN + 5, MARGIN + 4), "หมายเหตุ: ปริมาณตามหลักเกณฑ์การคำนวณ"
                "ราคากลางงานก่อสร้าง พ.ศ. 2569 (เผื่อตามมาตรฐาน) ค่าแรงตามบัญชี ว480 · "
                "ราคาแต่ละรายการคือค่างานต้นทุน · ราคารวมทั้งสิ้นในสรุปงานรวม Factor F แล้ว "
                "(ว 481 งานอาคาร)", 2.0)
    return pages


def _close_table(sh, state):
    """Vertical rules of the table from its header to the last row."""
    x = MARGIN + 5
    top, y = state["top"], state["y"]
    for _a, _b, w, _al in BOQ_COLS:
        sh.line((x, top), (x, y), "text", 0.18)
        x += w
    sh.line((x, top), (x, y), "text", 0.18)
    sh.line((MARGIN + 5, y), (x, y), "text", 0.35)


def _set_scale(sh, sc):
    sh.scale = f"1:{sc}"


# ---------------------------------------------------------------------------
# DXF (R12 ASCII, Thai text in ANSI_874) — every sheet side by side
# ---------------------------------------------------------------------------

#: Fill layers that exist for the PDF's photograph only.
DXF_SKIP_FILLS = {"halo", "photo", "mask", "maskt"}            # mask: the PDF's white patches under text


def _dxf_layer(name):
    return name.upper()


_DXF_SUB = {"Ø": "%%c", "ø": "%%c", "±": "%%p", "°": "%%d", "×": "x",
            "½": "1/2", "¾": "3/4", "¼": "1/4", "—": "-", "–": "-", "·": "-",
            "…": "...", "²": "2", "“": '"', "”": '"', "’": "'", "′": "'",
            "≤": "<=", "→": "->", "\n": " ",
            # outside cp874: AutoCAD's own Unicode escapes
            "√": "\\U+221A", "Δ": "\\U+0394", "≥": "\\U+2265", "−": "-", "«": "\"", "»": "\""}


def dxf_text(s: str) -> str:
    """Text a Thai (ANSI_874) DXF can hold: CAD codes for Ø ± °, and AutoCAD's \\U+XXXX for any other
    character outside cp874 (review 15 Dec: «fc′» came out «fc?»)."""
    out = []
    for c in str(s).replace("ไม่น้อยกว่า ", ">="):
        c = _DXF_SUB.get(c, c)
        if len(c) == 1:
            try:
                c.encode("cp874")
            except UnicodeEncodeError:
                c = f"\\U+{ord(c):04X}"
        out.append(c)
    return "".join(out)


def prune_layers(text: str) -> str:
    """The LAYER table with only the layers an entity is on, and «0" (review 28 Dec: 8 empty layers — MASK,
    SAT, SATPI, SATRED, SATTEXT, SATGRID, HALO, PHOTO — in every file)."""
    ln = text.split("\n")
    pairs = [(ln[i].strip(), ln[i + 1]) for i in range(0, len(ln) - 1, 2)]
    used, in_tables = {"0"}, False
    for c, v in pairs:
        if c == "2" and v == "TABLES":
            in_tables = True
        elif c == "0" and v == "ENDSEC":
            in_tables = False
        elif c == "8" and not in_tables:
            used.add(v)
    out, i, n = [], 0, len(pairs)
    while i < n:
        c, v = pairs[i]
        if c == "0" and v == "TABLE" and i + 1 < n and pairs[i + 1] == ("2", "LAYER"):
            j = i + 2
            while j < n and pairs[j] != ("0", "ENDTAB"):
                j += 1
            head, rows, cur = [], [], None
            for c2, v2 in pairs[i + 2:j]:
                if c2 == "0" and v2 == "LAYER":
                    cur = [(c2, v2)]
                    rows.append(cur)
                elif cur is None:
                    head.append((c2, v2))
                else:
                    cur.append((c2, v2))
            keep = [r for r in rows if dict(r).get("2") in used]
            out += [pairs[i], pairs[i + 1]] + [(c2, str(len(keep)) if c2 == "70" else v2) for c2, v2 in head]
            for r in keep:
                out += r
            i = j
            continue
        out.append((c, v))
        i += 1
    return "".join(f"{c}\n{v}\n" for c, v in out)


def dxf_r2010(data: bytes) -> bytes:
    """The same drawing as DXF R2010 (AC1024, UTF-8) for the CADs that open R12 badly — through ezdxf."""
    import io
    import ezdxf
    from ezdxf.addons import Importer
    src = ezdxf.read(io.StringIO(data.decode("cp874", errors="replace")))
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    im = Importer(src, doc)
    im.import_modelspace()
    im.import_tables()
    im.finalize()
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def dxf_bytes(sheets, gap=30.0) -> bytes:
    """All sheets in model space, left to right, in paper millimetres (one
    A3 frame each).  Thai text is written in the Thai Windows code page
    (``$DWGCODEPAGE ANSI_874``) which AutoCAD and most CADs read."""
    out = []
    w = out.append

    def code(c, v):
        w(f"{c}\n{v}\n")
    code(0, "SECTION")
    code(2, "HEADER")
    code(9, "$ACADVER")
    code(1, "AC1009")
    code(9, "$DWGCODEPAGE")
    code(3, "ANSI_874")
    code(9, "$INSUNITS")
    code(70, 4)
    code(9, "$EXTMIN")
    code(10, 0.0)
    code(20, 0.0)
    code(9, "$EXTMAX")
    code(10, len(sheets) * (PAPER[0] + gap))
    code(20, PAPER[1])
    code(0, "ENDSEC")
    code(0, "SECTION")
    code(2, "TABLES")
    code(0, "TABLE")
    code(2, "LTYPE")
    code(70, 2)
    code(0, "LTYPE")
    code(2, "CONTINUOUS")
    code(70, 0)
    code(3, "Solid line")
    code(72, 65)
    code(73, 0)
    code(40, 0.0)
    code(0, "LTYPE")
    code(2, "DASHED")
    code(70, 0)
    code(3, "__ __ __")
    code(72, 65)
    code(73, 2)
    code(40, 3.0)
    code(49, 2.0)
    code(49, -1.0)
    code(0, "ENDTAB")
    code(0, "TABLE")
    code(2, "LAYER")
    code(70, len(LAYERS))
    for name, color in LAYERS.items():
        code(0, "LAYER")
        code(2, _dxf_layer(name))
        code(70, 0)
        code(62, color)
        code(6, "CONTINUOUS")
    code(0, "ENDTAB")
    code(0, "TABLE")
    code(2, "STYLE")
    code(70, 1)
    code(0, "STYLE")
    code(2, "THAI")
    code(70, 0)
    code(40, 0.0)
    code(41, 0.8)
    code(50, 0.0)
    code(71, 0)
    code(42, 2.5)
    code(3, "tahoma.ttf")
    code(4, "")
    code(0, "ENDTAB")
    code(0, "ENDSEC")
    # the dimensions (dim_chain): each one's lines and text in an anonymous block *Dn and one
    # DIMENSION entity on it — a CAD picks the dimension as one object (10 Dec review, item 18).
    # Only a dimension whose items are all still on the sheet unchanged; any other stays plain lines.
    dims, taken = [], []
    for i, sh in enumerate(sheets):
        ids = {id(it) for it in sh.items}
        skip = set()
        for dm in (getattr(sh, "dims", []) or []) + _auto_dims(sh):
            if dm["items"] and all(id(it) in ids for it in dm["items"]):
                dims.append((i, dm))
                skip.update(id(it) for it in dm["items"])
        taken.append(skip)
    code(0, "SECTION")
    code(2, "BLOCKS")
    for n, (i, dm) in enumerate(dims, 1):
        ox = i * (PAPER[0] + gap)
        code(0, "BLOCK")
        code(8, "0")
        code(2, f"*D{n}")
        code(70, 1)
        code(10, 0.0)
        code(20, 0.0)
        code(30, 0.0)
        code(3, f"*D{n}")
        for it in dm["items"]:
            _dxf_item(code, it, ox)
        code(0, "ENDBLK")
        code(8, "0")
    code(0, "ENDSEC")
    code(0, "SECTION")
    code(2, "ENTITIES")
    for n, (i, dm) in enumerate(dims, 1):
        ox = i * (PAPER[0] + gap)
        (px, py), (qx, qy), (mx, my) = dm["p"], dm["q"], dm["mid"]
        code(0, "DIMENSION")
        code(8, "DIM")
        code(2, f"*D{n}")
        code(10, round(qx + ox, 4))
        code(20, round(qy, 4))
        code(11, round(mx + ox, 4))
        code(21, round(my, 4))
        code(70, 32)                          # rotated (horizontal / vertical), its block its own
        code(1, dxf_text(dm["text"]))
        code(13, round(px + ox, 4))
        code(23, round(py, 4))
        code(14, round(qx + ox, 4))
        code(24, round(qy, 4))
        code(50, dm["angle"])
    for i, sh in enumerate(sheets):
        ox = i * (PAPER[0] + gap)
        for it in sh.items:
            if id(it) in taken[i]:
                continue
            _dxf_item(code, it, ox)
    code(0, "ENDSEC")
    code(0, "EOF")
    return prune_layers("".join(out)).encode("cp874", errors="replace")


_DIM_NUM = re.compile(r"^\s*\d{2,6}\s*$")


def _auto_dims(sh) -> list:
    """The sizes drawn by hand (a number on the dim layer over its own line with ticks at both ends) that
    were not recorded as one: found here so the DXF still writes every size as a DIMENSION — the number,
    the line under it along the same direction, and the short ticks / extension stubs at its two ends."""
    known = set()
    for dm in getattr(sh, "dims", []) or []:
        known.update(id(it) for it in dm["items"])
    lines = [it for it in sh.items if it[0] == "line" and it[2] == "dim" and id(it) not in known]
    out, used = [], set()
    for it in sh.items:
        if it[0] != "text" or it[5] != "dim" or id(it) in known or not _DIM_NUM.match(str(it[2])):
            continue
        (tx, ty), ang = it[1], float(it[7] or 0.0)
        vert = abs(abs(ang) - 90.0) < 1.0
        if not vert and abs(ang) > 1.0:
            continue
        best = None
        for ln, vert in [(ln_, vert) for ln_ in lines] + \
                ([(ln_, True) for ln_ in lines] if not vert else []):   # a level's text beside its upright line
            if id(ln) in used:
                continue
            x0, y0, x1, y1 = ln[1]
            if vert and not abs(abs(ang) - 90.0) < 1.0:
                if abs(x1 - x0) > 0.05 or abs(y1 - y0) < 1.5:
                    continue
                d_ = 3.0 + abs(x0 - tx) / 10                       # after any line under the text
                inside = min(y0, y1) - 0.5 <= ty <= max(y0, y1) + 0.5 and abs(x0 - tx) <= 12.0
            elif vert:
                if abs(x1 - x0) > 0.05 or abs(y1 - y0) < 1.5:
                    continue
                d_ = abs(x0 - tx)
                inside = min(y0, y1) - 0.5 <= ty <= max(y0, y1) + 0.5
            else:
                if abs(y1 - y0) > 0.05 or abs(x1 - x0) < 1.5:
                    continue
                d_ = abs(y0 - ty)
                inside = min(x0, x1) - 0.5 <= tx <= max(x0, x1) + 0.5
            if inside and d_ <= 4.3 and (best is None or d_ < best[0]):
                best = (d_, ln, vert)
        if best is None:
            continue
        ln, vert = best[1], best[2]
        x0, y0, x1, y1 = ln[1]
        p, q = ((x0, min(y0, y1)), (x0, max(y0, y1))) if vert else ((min(x0, x1), y0), (max(x0, x1), y0))
        ticks = [o for o in lines if o is not ln and id(o) not in used and
                 max(abs(o[1][2] - o[1][0]), abs(o[1][3] - o[1][1])) <= 3.0 and
                 any(math.dist(((o[1][0] + o[1][2]) / 2, (o[1][1] + o[1][3]) / 2), e) <= 0.3 for e in (p, q))]
        used.add(id(ln))
        used.update(id(o) for o in ticks)
        out.append({"items": [ln] + ticks + [it], "p": p, "q": q, "mid": (tx, ty), "text": str(it[2]),
                    "angle": 90.0 if vert else 0.0})
    return out


def _small_convex(pts, size=8.0) -> bool:
    """A filled polygon a few mm across and convex (a dot): safe to write as a fan of triangles."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if max(xs) - min(xs) > size or max(ys) - min(ys) > size:
        return False
    sgn = 0
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        cr = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
        if abs(cr) < 1e-12:
            continue
        s = 1 if cr > 0 else -1
        if sgn and s != sgn:
            return False
        sgn = s
    return True


def _dxf_item(code, it, ox):
    """One sheet item as DXF entities, moved ``ox`` mm along x."""
    kind = it[0]
    if kind == "line":
        (x0, y0, x1, y1), layer, _w, dash = it[1], it[2], it[3], it[4]
        code(0, "LINE")
        code(8, _dxf_layer(layer))
        if dash:
            code(6, "DASHED")
        code(10, round(x0 + ox, 4))
        code(20, round(y0, 4))
        code(11, round(x1 + ox, 4))
        code(21, round(y1, 4))
    elif kind == "poly":
        pts, layer, _w, closed, dash = it[1], it[2], it[3], it[4], it[5]
        code(0, "POLYLINE")
        code(8, _dxf_layer(layer))
        if dash:
            code(6, "DASHED")
        code(66, 1)
        code(70, 1 if closed else 0)
        for x, y in pts:
            code(0, "VERTEX")
            code(8, _dxf_layer(layer))
            code(10, round(x + ox, 4))
            code(20, round(y, 4))
        code(0, "SEQEND")
    elif kind == "fill":
        pts, layer = it[1], it[2]
        # a CAD has no photograph under the lines: the dark plates
        # that keep labels readable on it, white fills and the grey
        # stand-in for the picture would only hide the drawing
        white = (len(it) > 4 and tuple(it[4]) == (255, 255, 255)) or it[3] >= 0.99
        if layer in DXF_SKIP_FILLS or white:
            return
        if len(pts) in (3, 4):
            q = pts if len(pts) == 4 else pts + [pts[-1]]
            code(0, "SOLID")
            code(8, _dxf_layer(layer))
            for j, (x, y) in zip((0, 1, 3, 2), q):
                code(10 + j, round(x + ox, 4))
                code(20 + j, round(y, 4))
        elif len(pts) > 4 and _small_convex(pts):
            # a bar in a section, a symbol's dot (owner 14 Dec: «ใส่เหล็กยืนมาด้วย» — the round fills were
            # left out of the DXF, the sections showed no bars): a fan of SOLIDs and its outline
            for a, b in zip(pts[1:], pts[2:]):
                code(0, "SOLID")
                code(8, _dxf_layer(layer))
                for j, (x, y) in zip((0, 1, 3, 2), (pts[0], a, b, b)):
                    code(10 + j, round(x + ox, 4))
                    code(20 + j, round(y, 4))
            _dxf_item(code, ("poly", pts, layer, 0.1, True, False), ox)
    elif kind == "circle":
        (cx, cy, r), layer = it[1], it[2]
        code(0, "CIRCLE")
        code(8, _dxf_layer(layer))
        code(10, round(cx + ox, 4))
        code(20, round(cy, 4))
        code(40, round(r, 4))
    elif kind == "arc":
        (cx, cy, r, a0, a1), layer = it[1], it[2]
        code(0, "ARC")
        code(8, _dxf_layer(layer))
        code(10, round(cx + ox, 4))
        code(20, round(cy, 4))
        code(40, round(r, 4))
        code(50, round(a0, 3))
        code(51, round(a1, 3))
    elif kind == "text":
        (x, y), s, h, align, layer, _b, ang = it[1], it[2], it[3], \
            it[4], it[5], it[6], it[7]
        code(0, "TEXT")
        code(8, _dxf_layer(layer))
        code(7, "THAI")
        code(10, round(x + ox, 4))
        code(20, round(y, 4))
        code(40, round(h, 3))
        code(1, dxf_text(s))
        if ang:
            code(50, ang)
        if align in ("center", "right"):
            code(72, 1 if align == "center" else 2)
            code(11, round(x + ox, 4))
            code(21, round(y, 4))
