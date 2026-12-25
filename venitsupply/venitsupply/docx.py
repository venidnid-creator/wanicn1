# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal Word (.docx) writer (no outside library): converts the simple HTML the reports produce
(p, br, b, i, u, span, table/tr/td/th, ol/li) into an editable Word document in TH SarabunPSK."""
from __future__ import annotations

import re
import zipfile
from html.parser import HTMLParser
from xml.sax.saxutils import escape

FONT = "TH SarabunPSK"
BASE_PT = 16


def _pt(style: str, default):
    m = re.search(r"font-size\s*:\s*([\d.]+)\s*pt", style or "")
    return float(m.group(1)) if m else default


def _attr(attrs, key, default=""):
    for k, v in attrs:
        if k == key:
            return v if v is not None else ""
    return default


class _Img:
    """ภาพในบรรทัด (เช่น ตราครุฑ) — src data:image/png;base64 · ความสูงเป็น px ที่ 150 จุดต่อนิ้ว."""

    def __init__(self, data: bytes, height_px: float):
        import struct
        self.data = data
        w, h = struct.unpack(">II", data[16:24]) if data[:8] == b"\x89PNG\r\n\x1a\n" else (1, 1)
        self.cy = int(height_px / 150 * 914400)
        self.cx = int(self.cy * w / max(1, h))

    def strip(self):          # ทำตัวเหมือนข้อความที่ไม่ว่าง
        return "img"

    def lstrip(self):
        return self


_IMAGES: list = []


class _Para:
    def __init__(self, align="", indent=0.0, size=None, space_after=0):
        self.align, self.indent, self.size, self.after = align, indent, size, space_after
        self.brk = False                     # ขึ้นหน้าใหม่ก่อนย่อหน้านี้ (page-break-before)
        self.runs: list[tuple] = []          # (text|None for break, bold, italic, underline, size, color)

    def empty(self):
        return not any(r[0] and r[0].strip() for r in self.runs)


class _Conv(HTMLParser):
    def __init__(self, base_pt):
        super().__init__(convert_charrefs=True)
        self.base = base_pt
        self.body: list = []
        self.stack = [self.body]            # where paragraphs go (body or a table cell)
        self.tables: list = []
        self.p: _Para | None = None
        self.bold = self.ital = self.und = 0
        self.size = [None]
        self.color = [None]
        self.align = [""]
        self.lists: list[list[int]] = []
        self.span_fx: list[tuple[int, int, int]] = []    # ตัวหนา/เอียง/ขีดเส้นใต้ จาก <span style> (HTML ของตัวแก้ไข)
        self.next_brk = False
        self.b_size: list[bool] = []

    # ---- helpers
    def _open_p(self, align="", indent=0.0, size=None, after=0):
        self._close_p()
        self.p = _Para(align or self.align[-1], indent, size, after)
        if self.next_brk:
            self.p.brk, self.next_brk = True, False

    def _close_p(self):
        if self.p is not None:
            self.stack[-1].append(self.p)
            self.p = None

    def _ensure_p(self):
        if self.p is None:
            self._open_p()

    def _scale(self, html_pt):
        return None if html_pt is None else round(html_pt * BASE_PT / self.base * 2) / 2

    # ---- parser callbacks
    def handle_starttag(self, tag, attrs):
        style = _attr(attrs, "style")
        if "page-break-before" in (style or "") and tag in ("p", "div", "table", "h1", "h2", "h3"):
            self._close_p()
            self.next_brk = True
        if tag in ("html", "body"):
            self.base = _pt(style, self.base)
        elif tag == "p":
            al = _attr(attrs, "align") or (re.search(r"text-align\s*:\s*(\w+)", style or "") or [None, ""])[1]
            m = re.search(r"text-indent\s*:\s*([\d.]+)\s*(em|px)", style or "")
            ind = (float(m.group(1)) if m.group(2) == "em" else float(m.group(1)) / 150 * 1440 / 320) if m else 0.0
            self._open_p(al, ind, self._scale(_pt(style, None)),
                         after=0 if "margin:0" in (style or "").replace(" ", "") else 60)
            if "font-size" in (style or ""):
                self.size.append(self._scale(_pt(style, None)))
            else:
                self.size.append(self.size[-1])
        elif tag == "br":
            self._ensure_p()
            self.p.runs.append((None, 0, 0, 0, None, None))
        elif tag == "img":
            src = _attr(attrs, "src")
            if src.startswith("data:image/png;base64,"):
                import base64
                self._ensure_p()
                self.p.runs.append((_Img(base64.b64decode(src.split(",", 1)[1]),
                                         float(_attr(attrs, "height", "89") or 89)), 0, 0, 0, None, None))
        elif tag in ("b", "strong", "th"):
            if tag == "th":
                self._cell(attrs, header=True)
            self.bold += 1
            if tag != "th":                               # <b style='font-size:20pt'> (หัวข้อบันทึกข้อความ)
                sz = self._scale(_pt(style, None))
                self.b_size.append(sz is not None)
                if sz is not None:
                    self.size.append(sz)
        elif tag == "x-base":                             # เล่มรวม: ขนาดฐานของเอกสารแต่ละฉบับ
            self._close_p()
            self.base = float(_attr(attrs, "pt", "14") or 14)
        elif tag in ("i", "em"):
            self.ital += 1
        elif tag == "u":
            self.und += 1
        elif tag in ("span", "font"):
            self.size.append(self._scale(_pt(style, None)) or self.size[-1])
            m = re.search(r"color\s*:\s*#([0-9A-Fa-f]{6})", style or "")
            self.color.append(m.group(1) if m else self.color[-1])
            st = (style or "").replace(" ", "")
            fx = (int("font-weight:6" in st or "font-weight:7" in st or "font-weight:8" in st
                      or "font-weight:bold" in st), int("font-style:italic" in st), int("underline" in st))
            self.span_fx.append(fx)
            self.bold += fx[0]
            self.ital += fx[1]
            self.und += fx[2]
        elif tag == "table":
            self._close_p()
            t = dict(border=_attr(attrs, "border", "0") not in ("", "0"), rows=[], width=_attr(attrs, "width"))
            self.stack[-1].append(t)
            self.tables.append(t)
        elif tag == "tr" and self.tables:
            self.tables[-1]["rows"].append([])
        elif tag == "td":
            self._cell(attrs)
        elif tag in ("ol", "ul"):
            self._close_p()
            self.lists.append([0 if tag == "ol" else -1])
        elif tag == "li":
            self._open_p()
            if self.lists:
                lst = self.lists[-1]
                if lst[0] >= 0:
                    lst[0] += 1
                    self.p.runs.append((f"{lst[0]}. ", self.bold, 0, 0, self.size[-1], self.color[-1]))
                else:
                    self.p.runs.append(("• ", self.bold, 0, 0, self.size[-1], self.color[-1]))
        elif tag == "div":
            self._close_p()
            self.align.append(_attr(attrs, "align") or self.align[-1])

    def _cell(self, attrs, header=False):
        if not self.tables:
            return
        self._close_p()
        if not self.tables[-1]["rows"]:
            self.tables[-1]["rows"].append([])
        cell = dict(paras=[], align=_attr(attrs, "align"), valign=_attr(attrs, "valign"),
                    span=int(_attr(attrs, "colspan", "1") or 1), width=_attr(attrs, "width"), header=header,
                    shade=None)
        st = _attr(attrs, "style")
        m = re.search(r"background\s*:\s*#([0-9A-Fa-f]{6})", st or "")
        if m:
            cell["shade"] = m.group(1)
        self.tables[-1]["rows"][-1].append(cell)
        self.stack.append(cell["paras"])
        self.size.append(self._scale(_pt(st, None)) or self.size[-1])     # <td style='font-size:29pt'>
        self.align.append(cell["align"] or ("center" if header else ""))

    def handle_endtag(self, tag):
        if tag == "p":
            self._close_p()
            if len(self.size) > 1:
                self.size.pop()
        elif tag in ("b", "strong"):
            self.bold = max(0, self.bold - 1)
            if self.b_size and self.b_size.pop() and len(self.size) > 1:
                self.size.pop()
        elif tag in ("i", "em"):
            self.ital = max(0, self.ital - 1)
        elif tag == "u":
            self.und = max(0, self.und - 1)
        elif tag in ("span", "font"):
            if len(self.size) > 1:
                self.size.pop()
            if len(self.color) > 1:
                self.color.pop()
            if self.span_fx:
                b, i, u = self.span_fx.pop()
                self.bold, self.ital, self.und = self.bold - b, self.ital - i, self.und - u
        elif tag in ("td", "th"):
            if tag == "th":
                self.bold = max(0, self.bold - 1)
            self._close_p()
            if len(self.stack) > 1:
                self.stack.pop()
            if len(self.align) > 1:
                self.align.pop()
            if len(self.size) > 1:
                self.size.pop()
        elif tag == "table":
            self._close_p()
            if self.tables:
                self.tables.pop()
        elif tag == "li":
            self._close_p()
        elif tag in ("ol", "ul"):
            self._close_p()
            if self.lists:
                self.lists.pop()
        elif tag == "div":
            self._close_p()
            if len(self.align) > 1:
                self.align.pop()

    def handle_data(self, data):
        if not data:
            return
        text = re.sub(r"[ \t\r\n]+", " ", data)
        if not text.strip() and self.p is None:
            return
        self._ensure_p()
        self.p.runs.append((text, self.bold, self.ital, self.und, self.size[-1], self.color[-1]))

    def close(self):
        super().close()
        self._close_p()


# ------------------------------------------------------------------ XML
def _run_xml(text, bold, ital, und, size, color):
    sz = int(round((size or BASE_PT) * 2))
    pr = [f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/>']
    if bold:
        pr.append("<w:b/><w:bCs/>")
    if ital:
        pr.append("<w:i/><w:iCs/>")
    if und:
        pr.append('<w:u w:val="single"/>')
    if color:
        pr.append(f'<w:color w:val="{color}"/>')
    pr.append(f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/><w:lang w:val="th-TH" w:bidi="th-TH"/>')
    rpr = "<w:rPr>" + "".join(pr) + "</w:rPr>"
    if isinstance(text, _Img):
        _IMAGES.append(text)
        n = len(_IMAGES)
        return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{text.cx}" cy="{text.cy}"/><wp:docPr id="{n}" name="Picture {n}"/>'
                '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:nvPicPr><pic:cNvPr id="{n}" name="image{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="rIdImg{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{text.cx}" cy="{text.cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
                '</wp:inline></w:drawing></w:r>')
    if text is None:
        return f"<w:r>{rpr}<w:br/></w:r>"
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _para_xml(p: _Para, cell=False):
    jc = {"center": "center", "right": "right", "justify": "thaiDistribute"}.get((p.align or "").lower(), "")
    ppr = ['<w:spacing w:before="0" w:after="%d" w:line="240" w:lineRule="auto"/>' % (0 if cell else p.after)]
    if jc:
        ppr.append(f'<w:jc w:val="{jc}"/>')
    if p.indent:
        ppr.append(f'<w:ind w:firstLine="{int(p.indent * 320)}"/>')
    if getattr(p, "brk", False):
        ppr.insert(0, "<w:pageBreakBefore/>")
    runs = list(p.runs)
    while runs and runs[0][0] is not None and not runs[0][0].strip() and len(runs) > 1:
        runs.pop(0)
    if runs and runs[0][0]:
        runs[0] = (runs[0][0].lstrip(),) + runs[0][1:]
    body = "".join(_run_xml(*r) for r in runs) or _run_xml("", 0, 0, 0, p.size, None)
    return f'<w:p><w:pPr>{"".join(ppr)}</w:pPr>{body}</w:p>'


def _table_xml(t, page_w):
    rows = [r for r in t["rows"] if r]
    if not rows:
        return ""
    ncol = max(sum(c["span"] for c in r) for r in rows)
    widths = [page_w // ncol] * ncol
    first = rows[0]
    if sum(c["span"] for c in first) == ncol:
        ws = []
        for c in first:
            m = re.match(r"(\d+)%", c["width"] or "")
            ws += [int(page_w * int(m.group(1)) / 100 / c["span"]) if m else 0] * c["span"]
        if any(ws):
            rest = page_w - sum(ws)
            zero = [i for i, w in enumerate(ws) if not w]
            for i in zero:
                ws[i] = max(400, rest // len(zero)) if zero else ws[i]
            widths = ws
    b = "single" if t["border"] else "nil"
    borders = "".join(f'<w:{s} w:val="{b}" w:sz="4" w:space="0" w:color="000000"/>'
                      for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    out = [f'<w:tbl><w:tblPr><w:tblW w:w="{page_w}" w:type="dxa"/><w:tblBorders>{borders}</w:tblBorders>'
           '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="57" w:type="dxa"/>'
           '<w:right w:w="57" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>"]
    for r in rows:
        out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>")
        col = 0
        for c in r:
            w = sum(widths[col:col + c["span"]]) or widths[-1]
            col += c["span"]
            pr = f'<w:tcW w:w="{w}" w:type="dxa"/>'
            if c["span"] > 1:
                pr += f'<w:gridSpan w:val="{c["span"]}"/>'
            if c["shade"]:
                pr += f'<w:shd w:val="clear" w:color="auto" w:fill="{c["shade"]}"/>'
            va = {"middle": "center", "top": "top", "bottom": "bottom"}.get(c["valign"] or "", "center")
            pr += f'<w:vAlign w:val="{va}"/>'
            paras = [p for p in c["paras"] if isinstance(p, _Para)] or [_Para(c["align"])]
            inner = "".join(_para_xml(p, cell=True) if isinstance(p, _Para) else _table_xml(p, w)
                            for p in (c["paras"] or paras))
            if not inner.rstrip().endswith("</w:p>"):
                inner += "<w:p/>"
            out.append(f"<w:tc><w:tcPr>{pr}</w:tcPr>{inner}</w:tc>")
        for _ in range(ncol - col):
            out.append(f'<w:tc><w:tcPr><w:tcW w:w="{widths[-1]}" w:type="dxa"/></w:tcPr><w:p/></w:tc>')
        out.append("</w:tr>")
    out.append("</w:tbl>")
    return "".join(out)


def write(path, html: str, landscape=False, base_pt=14.0, margins_mm=None, page_numbers=False, thai_digits=False) -> None:
    """page_numbers: เลขหน้า «- n -» กึ่งกลางหัวกระดาษ ตั้งแต่หน้า 2 (ระเบียบงานสารบรรณ)."""
    _IMAGES.clear()
    conv = _Conv(base_pt)
    conv.feed(html)
    conv.close()
    pw, ph = (16838, 11906) if landscape else (11906, 16838)
    left, right, top, bottom = (1134, 1134, 1134, 1134) if landscape else (1701, 1134, 1418, 1134)
    if margins_mm:                                   # บันทึกข้อความ (งานสารบรรณ): มม. → twip
        left, top, right, bottom = (int(round(v * 56.7)) for v in margins_mm)
    page_w = pw - left - right
    parts = []
    for blk in conv.body:
        if isinstance(blk, _Para):
            parts.append(_para_xml(blk))
        else:
            parts.append(_table_xml(blk, page_w))
            if blk.get("border"):                    # ตารางหัวบันทึก/ลงชื่อ (ไม่มีเส้น) ไม่เว้นบรรทัดว่าง
                parts.append('<w:p><w:pPr><w:spacing w:after="0"/></w:pPr></w:p>')
    orient = ' w:orient="landscape"' if landscape else ""
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
           'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><w:body>'
           + "".join(parts)
           + f'<w:sectPr><w:pgSz w:w="{pw}" w:h="{ph}"{orient}/>'
           + ('<w:headerReference w:type="default" r:id="rIdHdr1"/><w:titlePg/>' if page_numbers else "")
           + f'<w:pgMar w:top="{top}" w:right="{right}" w:bottom="{bottom}" w:left="{left}" w:header="567" '
           'w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults>'
              f'<w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/>'
              f'<w:sz w:val="{BASE_PT * 2}"/><w:szCs w:val="{BASE_PT * 2}"/><w:lang w:val="th-TH" w:bidi="th-TH"/>'
              '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/>'
              '</w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal">'
              '<w:name w:val="Normal"/></w:style></w:styles>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="png" ContentType="image/png"/>'
                   + ('<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-'
                      'officedocument.wordprocessingml.header+xml"/>' if page_numbers else "")
                   + '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   + ('<Relationship Id="rIdHdr1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                      'relationships/header" Target="header1.xml"/>' if page_numbers else "")
                   + "".join(f'<Relationship Id="rIdImg{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                             f'relationships/image" Target="media/image{i}.png"/>' for i in range(1, len(_IMAGES) + 1))
                   + '</Relationships>')
        for i, im in enumerate(_IMAGES, 1):
            z.writestr(f"word/media/image{i}.png", im.data)
        if page_numbers:
            pagefld = "PAGE \\* ThaiArabic" if thai_digits else "PAGE"
            rp = (f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/><w:sz w:val="32"/>'
                  '<w:szCs w:val="32"/></w:rPr>')
            z.writestr("word/header1.xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                       f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r>{rp}<w:t xml:space="preserve">- </w:t></w:r>'
                       f'<w:r>{rp}<w:fldChar w:fldCharType="begin"/></w:r><w:r>{rp}<w:instrText xml:space="preserve">{pagefld}</w:instrText></w:r>'
                       f'<w:r>{rp}<w:fldChar w:fldCharType="separate"/></w:r><w:r>{rp}<w:t>2</w:t></w:r>'
                       f'<w:r>{rp}<w:fldChar w:fldCharType="end"/></w:r>'
                       f'<w:r>{rp}<w:t xml:space="preserve"> -</w:t></w:r></w:p></w:hdr>')
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
