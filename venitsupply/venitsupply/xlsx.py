# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal .xlsx writer (no outside library): sheets of text/number rows, laid out ready to print
(A4/A3, fit to page width, header rows repeated on every page, borders, wrapped text, page numbers)."""
from __future__ import annotations

import re
import zipfile
from xml.sax.saxutils import escape

FONT = "TH Sarabun New"
PAPER = {"A4": 9, "A3": 8}
_COMBINING = re.compile("[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]")

# cellXfs: 0 ข้อความ (เส้นขอบ ตัดบรรทัด) · 1 หัวตาราง · 2 ตัวเลข #,##0.00 · 3 ชื่อรายงาน · 4 บรรทัดรอง
#          5 แถวหัวกลุ่ม (เช่น 【กองช่าง · ปีงบประมาณ 2540】) · 6 จำนวนเต็ม · 7 ข้อความไม่มีเส้น (ใต้ตาราง)
_STYLES = (
    '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00"/></numFmts>'
    f'<fonts count="4"><font><sz val="14"/><name val="{FONT}"/></font>'
    f'<font><b/><sz val="14"/><name val="{FONT}"/></font>'
    f'<font><b/><sz val="18"/><name val="{FONT}"/></font>'
    f'<font><sz val="15"/><name val="{FONT}"/></font></fonts>'
    '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFE8EEF5"/><bgColor indexed="64"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFF3F3F3"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="2"><border/><border><left style="thin"/><right style="thin"/><top style="thin"/>'
    '<bottom style="thin"/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="8">'
    '<xf fontId="0" borderId="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
    '<xf fontId="1" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
    '<alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
    '<xf fontId="0" numFmtId="164" borderId="1" applyNumberFormat="1" applyBorder="1" applyAlignment="1">'
    '<alignment vertical="top"/></xf>'
    '<xf fontId="2" applyFont="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>'
    '<xf fontId="3" applyFont="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
    '<xf fontId="1" fillId="3" borderId="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
    '<alignment vertical="center"/></xf>'
    '<xf fontId="0" borderId="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="top"/></xf>'
    '<xf fontId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
    '</cellXfs></styleSheet>')


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref, v, style):
    if v is None or v == "":
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(v, str) and v.startswith("="):
        return f'<c r="{ref}" s="{2 if style == 0 else style}"><f>{escape(v[1:])}</f></c>'
    if isinstance(v, str) and style == 0 and re.fullmatch(r"[1-9]\d{0,5}|0", v.strip()):
        v = int(v.strip())                   # ตัวเลขที่เป็นข้อความ (เช่น อายุ «12») = ตัวเลข ไม่มีเครื่องหมายเตือนใน Excel
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        st = style
        if style == 0:                       # เงิน (ทศนิยม) = #,##0.00 · จำนวนเต็ม (ลำดับ ปี อายุ) = กึ่งกลาง
            st = 2 if isinstance(v, float) else 6
        return f'<c r="{ref}" s="{st}"><v>{v}</v></c>'
    return (f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">'
            f'{escape(str(v))}</t></is></c>')


def _disp(v) -> int:
    """ความกว้างที่เห็นของค่า (ตัวอักษร) — สระบน/ล่างและวรรณยุกต์ไทยไม่กินที่."""
    if v is None:
        return 0
    if isinstance(v, float):
        v = f"{v:,.2f}"
    lines = str(v).split("\n")
    return max(len(_COMBINING.sub("", x)) for x in lines)


def _auto_widths(rows, start, ncol):
    w = [6.0] * ncol
    if 0 < start <= len(rows):                       # หัวตาราง: คำที่ยาวที่สุดต้องไม่ถูกตัด (ตัวหนากว้างกว่า)
        for c, v in enumerate(rows[start - 1][:ncol]):
            words = re.split(r"[\s/]+", str(v or "")) or [""]
            w[c] = max(w[c], max(_disp(x) for x in words) * 1.15 + 2.5)
    for row in rows[start:]:
        filled = [c for c in row if c not in (None, "")]
        if len(filled) <= 1 and len(row) > 1:        # แถวหัวกลุ่ม: ไม่ใช้กำหนดความกว้าง
            continue
        for c, v in enumerate(row[:ncol]):
            w[c] = max(w[c], _disp(v) * (1.0 if isinstance(v, str) else 1.25) + 2.5)
    return [round(min(x, 48), 1) for x in w]


def write(path, sheets: list[tuple[str, list[list]]], header_rows: int = 1, widths=None, paper: str = "A4",
          landscape=None) -> None:
    """*sheets*: [(name, rows)]. With *header_rows* = n > 1 the first n-1 rows are the title lines (merged,
    centred, no border) and row n is the column header; with 1 the first row is the header. Header rows are
    repeated on every printed page. A text starting with «=» is written as a formula. *widths*: column widths
    (characters) for every sheet, else sized from the content. *paper*: «A4» or «A3»; *landscape*: None = by width."""
    names = [re.sub(r"[\[\]:*?/\\]", "", n)[:31] or f"Sheet{i + 1}" for i, (n, _) in enumerate(sheets)]
    defined = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(sheets))) + '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                             for i in range(len(sheets)))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", _STYLES)
        for i, (_, rows) in enumerate(sheets):
            ncol = max((len(r) for r in rows), default=1) or 1
            hdr = max(0, header_rows - 1)              # index of the column-header row
            titles = hdr if header_rows > 1 else 0
            ws = widths or _auto_widths(rows, titles + 1 if rows else 0, ncol)
            body, merges = [], []
            for r, row in enumerate(rows):
                filled = [c for c in row if c not in (None, "")]
                if r < titles:                         # ชื่อรายงาน/บรรทัดรอง: รวมเซลล์ทั้งแถว
                    st = 3 if r == 0 else 4
                    cells = _cell(f"A{r + 1}", row[0] if row else "", st)
                    if ncol > 1:
                        merges.append(f"A{r + 1}:{_col(ncol - 1)}{r + 1}")
                    ht = ' ht="30" customHeight="1"' if r == 0 else ""
                    body.append(f'<row r="{r + 1}"{ht}>{cells}</row>')
                    continue
                if r == titles:
                    st = 1
                elif len(filled) == 1 and isinstance(filled[0], str) and ncol > 2 and r > titles:
                    # แถวหัวกลุ่ม/หมายเหตุ: ข้อความเดียว → รวมเซลล์ทั้งแถว
                    txt = filled[0]
                    st = 5 if txt.strip().startswith(("【", "[", "(")) or len(txt) < 60 else 7
                    merges.append(f"A{r + 1}:{_col(ncol - 1)}{r + 1}")
                    cells = _cell(f"A{r + 1}", txt, st) + "".join(
                        f'<c r="{_col(c)}{r + 1}" s="{st}"/>' for c in range(1, ncol))
                    body.append(f'<row r="{r + 1}">{cells}</row>')
                    continue
                else:
                    st = 0
                cells = "".join(_cell(f"{_col(c)}{r + 1}", v, st) for c, v in enumerate(list(row) + [""] * (ncol - len(row))))
                body.append(f'<row r="{r + 1}">{cells}</row>')
            total_w = sum(ws)
            land = landscape if landscape is not None else total_w > 95
            if rows:
                defined.append(f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">'
                               f"'{escape(names[i])}'!${titles + 1}:${titles + 1}</definedName>")
            freeze = (f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{titles + 1}" '
                      f'topLeftCell="A{titles + 2}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                      if len(rows) > titles + 1 else "")
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml",
                       '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' + freeze
                       + "<cols>" + "".join(f'<col min="{c + 1}" max="{c + 1}" width="{w}" customWidth="1"/>'
                                            for c, w in enumerate(ws)) + "</cols>"
                       + f'<sheetData>{"".join(body)}</sheetData>'
                       + (f'<mergeCells count="{len(merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in merges)
                          + "</mergeCells>" if merges else "")
                       + '<printOptions horizontalCentered="1"/>'
                       '<pageMargins left="0.4" right="0.3" top="0.5" bottom="0.6" header="0.25" footer="0.3"/>'
                       f'<pageSetup paperSize="{PAPER.get(paper, 9)}" orientation="{"landscape" if land else "portrait"}" '
                       'fitToWidth="1" fitToHeight="0"/>'
                       '<headerFooter><oddFooter>&amp;C&amp;"TH Sarabun New"&amp;12หน้า &amp;P / &amp;N</oddFooter></headerFooter>'
                       '</worksheet>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(names))
                   + "</sheets>" + (f"<definedNames>{''.join(defined)}</definedNames>" if defined else "")
                   + "</workbook>")
