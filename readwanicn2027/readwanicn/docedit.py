# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""The document editor (เอกสาร): an A4 page to type on in a Thai font, the
official-letter forms of งานสารบรรณ to start from, and .docx / PDF out
(.docx in too). The page is a QTextDocument; :func:`to_docx` and
:func:`from_docx` carry paragraphs, runs, alignment, indents, tables and
pictures across."""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QAction, QColor, QFont, QFontDatabase, QImage, QKeySequence, QPageLayout, QPageSize,
                           QPdfWriter,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat,
                           QTextFrameFormat,
                           QTextImageFormat, QTextListFormat, QTextTableFormat)
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QFileDialog, QFontComboBox, QFormLayout,
                               QInputDialog, QMenu, QMenuBar,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QSplitter, QTextEdit, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import saraban

PX_PER_CM = 96 / 2.54
#: The page: A4 with the margins official letters use (left 3 cm, right 2 cm, top 2.5 cm, bottom 2 cm).
PAGE_W_CM, PAGE_H_CM = 21.0, 29.7
MARGINS_CM = (3.0, 2.5, 2.0, 2.0)          # left, top, right, bottom


def register_thai_fonts(asset) -> str:
    """Load the bundled Laksaman (TLWG's TH Sarabun) and return the family
    to type in: TH SarabunPSK / TH Sarabun New when installed, else Laksaman."""
    for name in ("Laksaman.ttf", "Laksaman-Bold.ttf"):
        QFontDatabase.addApplicationFont(asset(name))
    families = set(QFontDatabase.families())
    for fam in ("TH SarabunPSK", "TH Sarabun New", "TH SarabunIT๙", "Laksaman"):
        if fam in families:
            return fam
    return saraban.FONT_FALLBACK


# -- .docx out and in ------------------------------------------------------------------

def _qimage(doc: QTextDocument, name: str):
    res = doc.resource(QTextDocument.ImageResource, QUrl(name))
    if isinstance(res, QImage):
        return res
    try:
        from PySide6.QtGui import QPixmap
        if isinstance(res, QPixmap):
            return res.toImage()
    except Exception:
        pass
    img = QImage(name)
    return img if not img.isNull() else None


def _png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def _apply_block(par, block, Pt, Cm, WD_ALIGN):
    bf = block.blockFormat()
    al = bf.alignment()
    if al & Qt.AlignHCenter:
        par.alignment = WD_ALIGN.CENTER
    elif al & Qt.AlignRight:
        par.alignment = WD_ALIGN.RIGHT
    elif al & Qt.AlignJustify:
        par.alignment = WD_ALIGN.JUSTIFY
    pf = par.paragraph_format
    pf.space_before = Pt(bf.topMargin() * 0.75)
    pf.space_after = Pt(bf.bottomMargin() * 0.75)
    if bf.textIndent():
        pf.first_line_indent = Cm(bf.textIndent() / PX_PER_CM)
    if bf.leftMargin():
        pf.left_indent = Cm(bf.leftMargin() / PX_PER_CM)
    if int(bf.lineHeightType()) == 1 and bf.lineHeight() and bf.lineHeight() != 100:   # proportional
        pf.line_spacing = bf.lineHeight() / 100.0
    if bf.pageBreakPolicy() & QTextFormat.PageBreak_AlwaysBefore:
        pf.page_break_before = True


def _fill_paragraph(qdoc, par, block, family, Pt, Cm, WD_ALIGN):
    _apply_block(par, block, Pt, Cm, WD_ALIGN)
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        if frag.isValid():
            fmt = frag.charFormat()
            if fmt.isImageFormat():
                im = fmt.toImageFormat()
                img = _qimage(qdoc, im.name())
                if img is not None:
                    width_cm = (im.width() or img.width()) / PX_PER_CM
                    par.add_run().add_picture(io.BytesIO(_png_bytes(img)), width=Cm(width_cm))
            else:
                text = frag.text().replace(" ", "\n").replace("￼", "")
                if text:
                    run = par.add_run(text)
                    f = fmt.font()
                    run.font.name = f.family() if f.family() and f.family() != "Sans Serif" else family
                    size = f.pointSizeF() if f.pointSizeF() > 0 else saraban.SIZE_PT
                    run.font.size = Pt(size)
                    run.bold = f.bold() or None
                    run.italic = f.italic() or None
                    run.underline = f.underline() or None
                    run.font.strike = f.strikeOut() or None
                    va = fmt.verticalAlignment()
                    if va == QTextCharFormat.AlignSuperScript:
                        run.font.superscript = True
                    elif va == QTextCharFormat.AlignSubScript:
                        run.font.subscript = True
                    bg = fmt.background()
                    if bg.style() != Qt.NoBrush and bg.color().isValid() and bg.color() != QColor("white"):
                        _shade(run, bg.color())
                    c = fmt.foreground().color()
                    if fmt.foreground().style() != Qt.NoBrush and c.isValid() and c != QColor("black"):
                        from docx.shared import RGBColor
                        run.font.color.rgb = RGBColor(c.red(), c.green(), c.blue())
                    _cs_font(run, run.font.name)
        it += 1


def _shade(run, color):
    """A highlight of any colour (Word's own highlight has only 16)."""
    from docx.oxml.ns import qn
    rpr = run._element.get_or_add_rPr()
    shd = rpr.makeelement(qn("w:shd"), {qn("w:val"): "clear", qn("w:color"): "auto",
                                        qn("w:fill"): color.name()[1:].upper()})
    rpr.append(shd)


def _cs_font(run, family):
    """Thai is a complex script: Word takes its font from the cs slot."""
    from docx.oxml.ns import qn
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(fonts)
    for slot in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(slot), family)
    if run.font.size is not None:
        sz = rpr.find(qn("w:szCs"))
        if sz is None:
            sz = rpr.makeelement(qn("w:szCs"), {})
            rpr.append(sz)
        sz.set(qn("w:val"), str(int(run.font.size.pt * 2)))


def to_docx(qdoc: QTextDocument, path, family: str = saraban.FONT) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH as WD_ALIGN
    from docx.shared import Cm, Pt

    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(PAGE_W_CM), Cm(PAGE_H_CM)
    sec.left_margin, sec.top_margin, sec.right_margin, sec.bottom_margin = (Cm(x) for x in MARGINS_CM)
    normal = d.styles["Normal"]
    normal.font.name = family
    normal.font.size = Pt(saraban.SIZE_PT)
    first = True
    root = qdoc.rootFrame()
    it = root.begin()
    while not it.atEnd():
        frame = it.currentFrame()
        block = it.currentBlock()
        if frame is not None and hasattr(frame, "rows"):              # a table
            table = frame
            t = d.add_table(rows=table.rows(), cols=table.columns())
            for r in range(table.rows()):
                for c in range(table.columns()):
                    cell = table.cellAt(r, c)
                    target = t.cell(r, c)
                    target.paragraphs[0].text = ""
                    cit = cell.begin()
                    firstpar = True
                    while not cit.atEnd():
                        b = cit.currentBlock()
                        if b.isValid():
                            par = target.paragraphs[0] if firstpar else target.add_paragraph()
                            firstpar = False
                            _fill_paragraph(qdoc, par, b, family, Pt, Cm, WD_ALIGN)
                        cit += 1
        elif block.isValid():
            par = d.paragraphs[0] if (first and d.paragraphs) else d.add_paragraph()
            first = False
            _fill_paragraph(qdoc, par, block, family, Pt, Cm, WD_ALIGN)
        it += 1
    d.save(path)


def from_docx(path) -> str:
    """A .docx as HTML for the editor: paragraphs with alignment, indents
    and runs, tables, and inline pictures (as data URIs)."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH as WD_ALIGN
    from docx.oxml.ns import qn

    d = Document(path)
    out = []

    def para_html(p):
        align = {WD_ALIGN.CENTER: "center", WD_ALIGN.RIGHT: "right",
                 WD_ALIGN.JUSTIFY: "justify"}.get(p.alignment, "left")
        pf = p.paragraph_format
        style = f"text-align:{align};"
        if pf.first_line_indent:
            style += f"text-indent:{pf.first_line_indent.cm:.2f}cm;"
        if pf.left_indent:
            style += f"margin-left:{pf.left_indent.cm:.2f}cm;"
        runs = []
        for r in p.runs:
            blips = r._element.findall(".//" + qn("a:blip"))
            for blip in blips:
                rid = blip.get(qn("r:embed"))
                part = d.part.related_parts.get(rid)
                if part is not None:
                    b64 = base64.b64encode(part.blob).decode()
                    ext = r._element.find(".//" + qn("wp:extent"))
                    w = int(int(ext.get("cx")) / 9525) if ext is not None else 120
                    runs.append(f'<img src="data:image/png;base64,{b64}" width="{w}">')
            t = (r.text or "").replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
            if not t:
                continue
            css = ""
            if r.font.size:
                css += f"font-size:{r.font.size.pt:g}pt;"
            if r.font.name:
                css += f"font-family:'{r.font.name}';"
            if r.font.color is not None and r.font.color.rgb is not None:
                css += f"color:#{r.font.color.rgb};"
            if r.bold:
                t = f"<b>{t}</b>"
            if r.italic:
                t = f"<i>{t}</i>"
            if r.underline:
                t = f"<u>{t}</u>"
            runs.append(f'<span style="{css}">{t}</span>' if css else t)
        return f'<p style="{style}">{"".join(runs) or "&nbsp;"}</p>'

    body = d.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            from docx.text.paragraph import Paragraph
            out.append(para_html(Paragraph(child, d)))
        elif child.tag == qn("w:tbl"):
            from docx.table import Table
            t = Table(child, d)
            rows = []
            for row in t.rows:
                cells = "".join(f"<td>{''.join(para_html(p) for p in cell.paragraphs)}</td>" for cell in row.cells)
                rows.append(f"<tr>{cells}</tr>")
            out.append(f'<table width="100%" border="1" cellspacing="0" cellpadding="3">{"".join(rows)}</table>')
    return f"<html><body>{''.join(out)}</body></html>"


def to_pdf(qdoc: QTextDocument, path) -> None:
    writer = QPdfWriter(str(path))
    writer.setResolution(300)
    layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                         QMarginsF(MARGINS_CM[0] * 10, MARGINS_CM[1] * 10, MARGINS_CM[2] * 10,
                                   MARGINS_CM[3] * 10), QPageLayout.Millimeter)
    writer.setPageLayout(layout)
    copy = clone_with_images(qdoc)
    fmt = copy.rootFrame().frameFormat()
    fmt.setMargin(0)
    copy.rootFrame().setFrameFormat(fmt)
    # lay out at the writer's resolution on the printable area: no added margin, no page numbers
    copy.documentLayout().setPaintDevice(writer)
    copy.setPageSize(QSizeF(writer.pageLayout().paintRectPixels(writer.resolution()).size()))
    keep_words(copy)
    copy.print_(writer)


ZWSP = "\u200b"


def keep_words(qdoc: QTextDocument, rounds: int = 200) -> int:
    """Lines end only between whole words of the fixed wording. Qt's Thai dictionary splits compounds
    («ส่ง|มอบ», «เสีย|ภาษี») and ignores every no-break mark, so a word written between two U+200B
    (no space inside) that a line would split starts the next line instead (a line separator before
    it). Call after the page size is set; returns how many lines were moved."""
    moved = 0
    for _ in range(rounds):
        qdoc.documentLayout().documentSize()                 # lay out
        hit = None
        block = qdoc.begin()
        while block.isValid() and hit is None:
            text, lay = block.text(), block.layout()
            if ZWSP in text and lay is not None:
                cuts = [i for i, ch in enumerate(text) if ch == ZWSP]
                words = [(a + 1, b) for a, b in zip(cuts, cuts[1:])
                         if b - a > 2 and not any(ch.isspace() for ch in text[a + 1:b])]
                for i in range(lay.lineCount() - 1):
                    end = lay.lineAt(i).textStart() + lay.lineAt(i).textLength()
                    for a, b in words:
                        if a < end < b and lay.lineAt(i).textStart() < a:
                            hit = block.position() + a
                            break
                    if hit is not None:
                        break
            block = block.next()
        if hit is None:
            break
        cur = QTextCursor(qdoc)
        cur.setPosition(hit)
        cur.insertText("\u2028")
        moved += 1
    return moved


def clone_with_images(qdoc: QTextDocument) -> QTextDocument:
    copy = qdoc.clone()
    for name in _image_names(qdoc):                  # clone() does not carry added resources
        img = _qimage(qdoc, name)
        if img is not None:
            copy.addResource(QTextDocument.ImageResource, QUrl(name), img)
    return copy


def _image_names(qdoc):
    names = set()
    block = qdoc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.isValid() and frag.charFormat().isImageFormat():
                names.add(frag.charFormat().toImageFormat().name())
            it += 1
        block = block.next()
    return names


# -- the widget --------------------------------------------------------------------------

class Page(QTextEdit):
    """A sheet of A4 on screen: white, the official margins inside."""

    def __init__(self, family: str, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(True)
        self.setFixedWidth(int(PAGE_W_CM * PX_PER_CM))
        self.setMinimumHeight(int(PAGE_H_CM * PX_PER_CM))
        self.setStyleSheet("QTextEdit { background: white; color: black; border: 1px solid #B8C2CC; }")
        self.family = family
        self.reset()

    def contextMenuEvent(self, e):
        """The right-click menu in Thai, as in Word."""
        m = QMenu(self)
        has = self.textCursor().hasSelection()
        for text, key, fn, on in (("✂ ตัด", QKeySequence.Cut, self.cut, has),
                                  ("📋 คัดลอก", QKeySequence.Copy, self.copy, has),
                                  ("📥 วาง", QKeySequence.Paste, self.paste, self.canPaste()),
                                  ("📄 วางเฉพาะข้อความ", "Ctrl+Shift+V", self.paste_plain, self.canPaste())):
            a = m.addAction(text, fn)
            a.setShortcut(QKeySequence(key))
            a.setEnabled(on)
        m.addSeparator()
        m.addAction("↶ เลิกทำ", self.undo).setEnabled(self.document().isUndoAvailable())
        m.addAction("↷ ทำซ้ำ", self.redo).setEnabled(self.document().isRedoAvailable())
        m.addSeparator()
        m.addAction("เลือกทั้งหมด", self.selectAll)
        m.exec(e.globalPos())

    def paste_plain(self):
        """Paste the words only, in the page's own font (no colours or sizes from elsewhere)."""
        from PySide6.QtWidgets import QApplication
        self.textCursor().insertText(QApplication.clipboard().text())

    def keyPressEvent(self, e):
        if e.modifiers() == (Qt.ControlModifier | Qt.ShiftModifier) and e.key() == Qt.Key_V:
            self.paste_plain()
            return
        super().keyPressEvent(e)

    def reset(self):
        doc = self.document()
        f = QFont(self.family)
        f.setPointSizeF(saraban.SIZE_PT)
        doc.setDefaultFont(f)
        fmt = doc.rootFrame().frameFormat()
        left, top, right, bottom = (x * PX_PER_CM for x in MARGINS_CM)
        fmt.setLeftMargin(left)
        fmt.setTopMargin(top)
        fmt.setRightMargin(right)
        fmt.setBottomMargin(bottom)
        doc.rootFrame().setFrameFormat(fmt)


class DocEditor(QWidget):
    """Forms on the left, the page in the middle, a ribbon of Thai-named tools on top."""

    def __init__(self, asset, record=lambda name: None, parent=None):
        super().__init__(parent)
        self.asset = asset
        self.record = record
        self.family = register_thai_fonts(asset)
        self.path = None
        self.garuda_path = asset("garuda.png")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.menu_bar = QMenuBar()
        self.menu_bar.setNativeMenuBar(False)
        lay.addWidget(self.menu_bar)
        lay.addWidget(self._ribbon())
        split = QSplitter()
        split.addWidget(self._forms())
        scroll = QScrollArea()
        scroll.setAlignment(Qt.AlignHCenter)
        scroll.setWidgetResizable(False)
        self.page = Page(self.family)
        self.page.currentCharFormatChanged.connect(self._sync_format)
        scroll.setWidget(self.page)
        split.addWidget(scroll)
        split.setSizes([330, 900])
        lay.addWidget(split, 1)
        self._menus()
        self._load_garuda()

    # -- ribbon (owner, 22 Dec «ผมต้องให้ปรับชุดเดิมเป็นแบบนี้»: row 1 small icons, row 2 the boxes
    #    รูปแบบ · ย่อหน้า · แบบอักษร · ขนาด · สีตัวอักษร · สีพื้นหลัง)
    STYLES = ("ปกติ", "ชื่อเรื่อง", "หัวข้อ", "ข้อความเน้น", "ข้อความอ้างอิง", "ข้อความเล็ก")
    HEADINGS = ("ย่อหน้าปกติ", "หัวข้อ 1", "หัวข้อ 2", "หัวข้อ 3")
    PALETTE = ("#000000", "#404040", "#7F7F7F", "#C00000", "#FF0000", "#FFC000", "#FFFF00", "#92D050",
               "#00B050", "#00B0F0", "#0070C0", "#002060", "#7030A0", "#FFFFFF", "#FFF2CC", "#DDEBF7")

    def _tool(self, text, tip, fn, checkable=False):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setMinimumHeight(30)
        b.clicked.connect(fn)
        return b

    def _icon_tool(self, name, tip, fn, checkable=False):
        from PySide6.QtCore import QSize
        b = QToolButton()
        b.setObjectName("IconTool")
        b.setProperty("icon_name", name)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setAutoRaise(True)
        b.setIconSize(QSize(20, 20))
        b.setFixedSize(30, 30)
        b.clicked.connect(fn)
        self._icon_buttons.append(b)
        return b

    @staticmethod
    def _sep():
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFixedSize(9, 26)
        line.setStyleSheet("color: rgba(128,128,128,0.55);")
        return line

    def _color_button(self, kind):
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QGridLayout, QMenu, QWidgetAction
        b = QToolButton()
        b.setObjectName("IconTool")
        b.setPopupMode(QToolButton.MenuButtonPopup)
        b.setAutoRaise(True)
        b.setIconSize(QSize(20, 20))
        b.setMinimumSize(42, 30)
        b.setToolTip("สีตัวอักษร" if kind == "fg" else "สีพื้นหลัง (เน้นข้อความ)")
        b.color = QColor("#C00000" if kind == "fg" else "#FFFF00")
        menu = QMenu(b)
        grid_w = QWidget()
        grid = QGridLayout(grid_w)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(3)
        for i, hexc in enumerate(self.PALETTE):
            sw = QToolButton()
            sw.setFixedSize(22, 22)
            sw.setToolTip(hexc)
            sw.setStyleSheet(f"QToolButton {{ background:{hexc}; border:1px solid #888; border-radius:3px; }}"
                             "QToolButton:hover { border:2px solid #1F6FEB; }")
            sw.clicked.connect(lambda _=False, c=hexc: (self._use_color(b, kind, QColor(c)), menu.close()))
            grid.addWidget(sw, i // 8, i % 8)
        act = QWidgetAction(menu)
        act.setDefaultWidget(grid_w)
        menu.addAction(act)
        menu.addSeparator()
        if kind == "bg":
            menu.addAction("ไม่มีสีพื้นหลัง", lambda: self._use_color(b, kind, QColor(Qt.transparent)))
        menu.addAction("สีอื่น ๆ…", lambda: self._more_color(b, kind))
        b.setMenu(menu)
        b.clicked.connect(lambda: self._use_color(b, kind, b.color))
        b.kind = kind
        self._color_buttons.append(b)
        return b

    def _use_color(self, b, kind, c):
        if c.alpha() > 0:
            b.color = c
            self._paint_color_button(b)
        if kind == "fg":
            self._merge(color=c)
        else:
            self.highlight(c)

    def _more_color(self, b, kind):
        c = QColorDialog.getColor(b.color, self, "สีตัวอักษร" if kind == "fg" else "สีพื้นหลัง")
        if c.isValid():
            self._use_color(b, kind, c)

    def _paint_color_button(self, b):
        from . import icons
        b.setIcon(icons.color_icon(b.kind, b.color, self._icon_color))

    def set_icon_color(self, color: str):
        """The toolbar icons in the colour of the toolbar's text (called when the theme changes)."""
        from . import icons
        self._icon_color = color
        for b in self._icon_buttons:
            b.setIcon(icons.icon(b.property("icon_name"), color))
        for b in self._color_buttons:
            self._paint_color_button(b)

    def _ribbon(self):
        from .fit import FlowLayout
        self._icon_buttons, self._color_buttons = [], []
        bar = QFrame()
        bar.setObjectName("ToolRow")
        bar.setStyleSheet("#ToolRow QToolButton#IconTool { min-width: 0; padding: 2px; border-radius: 4px; }")
        col = QVBoxLayout(bar)
        col.setContentsMargins(6, 4, 6, 4)
        col.setSpacing(2)
        row1 = FlowLayout(None, 0, 1, 2)
        page = lambda: self.page                                                     # noqa: E731
        groups = (
            (("new", "เอกสารใหม่ (Ctrl+N)", self.new),
             ("open", "เปิดไฟล์เอกสาร (.docx) หรือหน้าเว็บ (.html) (Ctrl+O)", self.open),
             ("save", "บันทึกเป็นไฟล์เอกสาร .docx (Ctrl+S)", self.save),
             ("pdf", "บันทึกเป็น PDF ขนาด A4 ตามระยะขอบหนังสือราชการ", self.save_pdf)),
            (("preview", "ดูตัวอย่างก่อนพิมพ์", self.print_doc),
             ("print", "พิมพ์ (Ctrl+P)", self.print_doc)),
            (("cut", "ตัด (Ctrl+X)", lambda: page().cut()),
             ("copy", "คัดลอก (Ctrl+C)", lambda: page().copy()),
             ("paste", "วาง (Ctrl+V) — วางจาก Word ได้ทั้งรูปแบบ ตาราง และรูปภาพ", lambda: page().paste()),
             ("paste_text", "วางเฉพาะข้อความ ใช้แบบอักษรของเอกสาร (Ctrl+Shift+V)", lambda: page().paste_plain())),
            (("undo", "เลิกทำ (Ctrl+Z)", lambda: page().undo()),
             ("redo", "ทำซ้ำ (Ctrl+Y)", lambda: page().redo())),
            (("find", "ค้นหา (Ctrl+F)", self.find_replace),
             ("replace", "ค้นหาและแทนที่ (Ctrl+H)", self.find_replace)),
            (("align_l", "ชิดซ้าย", lambda: page().setAlignment(Qt.AlignLeft)),
             ("align_c", "กึ่งกลาง", lambda: page().setAlignment(Qt.AlignHCenter)),
             ("align_r", "ชิดขวา", lambda: page().setAlignment(Qt.AlignRight)),
             ("align_j", "เต็มบรรทัด (กระจาย)", lambda: page().setAlignment(Qt.AlignJustify))),
        )
        for g in groups:
            for name, tip, fn in g:
                row1.addWidget(self._icon_tool(name, tip, fn))
            row1.addWidget(self._sep())
        self.bold = self._icon_tool("bold", "ตัวหนา (Ctrl+B)", lambda on: self._merge(bold=on), True)
        self.italic = self._icon_tool("italic", "ตัวเอียง (Ctrl+I)", lambda on: self._merge(italic=on), True)
        self.underline = self._icon_tool("underline", "ขีดเส้นใต้ (Ctrl+U)", lambda on: self._merge(underline=on), True)
        self.strike = self._icon_tool("strike", "ขีดฆ่า", lambda on: self._merge(strike=on), True)
        for b in (self.bold, self.italic, self.underline, self.strike):
            row1.addWidget(b)
        row1.addWidget(self._icon_tool("sup", "ตัวยก", lambda: self._vertical(QTextCharFormat.AlignSuperScript)))
        row1.addWidget(self._icon_tool("sub", "ตัวห้อย", lambda: self._vertical(QTextCharFormat.AlignSubScript)))
        row1.addWidget(self._icon_tool("clear", "ล้างรูปแบบ (กลับเป็นตัวอักษรปกติ)", self.clear_format))
        row1.addWidget(self._sep())
        for name, tip, fn in (("ol", "รายการแบบตัวเลข", self.numbers), ("ul", "รายการแบบสัญลักษณ์", self.bullets),
                              ("outdent", "ลดการเยื้อง", lambda: self.shift_indent(-1)),
                              ("indent", "เพิ่มการเยื้อง", lambda: self.shift_indent(1)),
                              ("quote", "ข้อความอ้างอิง (ย่อหน้าเยื้องทั้งสองข้าง)", self.quote)):
            row1.addWidget(self._icon_tool(name, tip, fn))
        row1.addWidget(self._sep())
        for name, tip, fn in (("table", "แทรกตาราง", self.insert_table), ("image", "แทรกรูปภาพ", self.insert_image),
                              ("pagebreak", "ขึ้นหน้าใหม่ (Ctrl+Enter)", self.page_break),
                              ("date", "แทรกวันที่วันนี้ (ภาษาไทย)", self.insert_date),
                              ("symbol", "แทรกสัญลักษณ์", self.insert_symbol),
                              ("thai", "เปลี่ยนตัวเลขในส่วนที่เลือก (หรือทั้งเอกสาร) เป็นเลขไทย", self.to_thai_digits)):
            row1.addWidget(self._icon_tool(name, tip, fn))
        col.addLayout(row1)
        row2 = FlowLayout(None, 0, 4, 2)
        self.style_box = QComboBox()
        self.style_box.addItems(self.STYLES)
        self.style_box.setToolTip("รูปแบบข้อความ")
        self.style_box.setMinimumWidth(130)
        self.style_box.activated.connect(lambda i: self.apply_style(self.STYLES[i]))
        self.format_box = QComboBox()
        self.format_box.addItems(self.HEADINGS)
        self.format_box.setToolTip("ย่อหน้า / หัวข้อ")
        self.format_box.setMinimumWidth(120)
        self.format_box.activated.connect(lambda i: self.apply_heading(i))
        self.font_box = QFontComboBox()
        self.font_box.setCurrentFont(QFont(self.family))
        self.font_box.currentFontChanged.connect(lambda f: self._merge(family=f.family()))
        self.font_box.setToolTip("แบบอักษร (ค่าเริ่มต้น TH SarabunPSK)")
        self.font_box.setMaximumWidth(210)
        self.size_box = QSpinBox()
        self.size_box.setRange(6, 96)
        self.size_box.setValue(saraban.SIZE_PT)
        self.size_box.setPrefix("ขนาด ")
        self.size_box.setToolTip("ขนาดตัวอักษร (พอยต์)")
        self.size_box.valueChanged.connect(lambda v: self._merge(size=v))
        for w in (self.style_box, self.format_box, self.font_box, self.size_box):
            row2.addWidget(w)
        self.fg_button = self._color_button("fg")
        self.bg_button = self._color_button("bg")
        row2.addWidget(self.fg_button)
        row2.addWidget(self.bg_button)
        self.spacing = QComboBox()
        for label, v in (("ระยะบรรทัด 1.0", 100), ("1.15", 115), ("1.5", 150), ("2.0", 200)):
            self.spacing.addItem(label, v)
        self.spacing.setToolTip("ระยะห่างระหว่างบรรทัด")
        self.spacing.activated.connect(lambda i: self.line_spacing(self.spacing.itemData(i)))
        row2.addWidget(self.spacing)
        row2.addWidget(self._tool("⇥ ย่อหน้า 2.5 ซม.", "เยื้องบรรทัดแรก 2.5 ซม. ตามระเบียบงานสารบรรณ", self.indent))
        col.addLayout(row2)
        self.set_icon_color(self.palette().color(self.foregroundRole()).name())
        return bar

    def apply_style(self, name: str):
        """รูปแบบข้อความ: one click for the looks a letter uses most."""
        size = {"ชื่อเรื่อง": saraban.SIZE_PT + 4, "หัวข้อ": saraban.SIZE_PT + 2,
                "ข้อความเล็ก": saraban.SIZE_PT - 2}.get(name, saraban.SIZE_PT)
        if name == "ปกติ":
            self.clear_format()
            return
        if name == "ข้อความอ้างอิง":
            self.quote()
            self._merge(italic=True)
            return
        self._merge(size=size, bold=name in ("ชื่อเรื่อง", "หัวข้อ", "ข้อความเน้น"),
                    color=QColor("#C00000") if name == "ข้อความเน้น" else None)
        if name == "ชื่อเรื่อง":
            self.page.setAlignment(Qt.AlignHCenter)

    def apply_heading(self, level: int):
        """ย่อหน้า / หัวข้อ 1–3: the block's heading level (kept in Word as Heading 1–3)."""
        cur = self.page.textCursor()
        bf = cur.blockFormat()
        bf.setHeadingLevel(level)
        cur.setBlockFormat(bf)
        sel = QTextCursor(cur)
        sel.select(QTextCursor.BlockUnderCursor)
        fmt = QTextCharFormat()
        fmt.setFontPointSize({0: saraban.SIZE_PT, 1: saraban.SIZE_PT + 6, 2: saraban.SIZE_PT + 4,
                              3: saraban.SIZE_PT + 2}[level])
        fmt.setFontWeight(QFont.Bold if level else QFont.Normal)
        sel.mergeCharFormat(fmt)
        self.page.setFocus()

    def shift_indent(self, step: int):
        """เพิ่ม / ลดการเยื้องทั้งย่อหน้า ครั้งละ 1.25 ซม."""
        cur = self.page.textCursor()
        bf = cur.blockFormat()
        bf.setLeftMargin(max(0.0, bf.leftMargin() + step * 1.25 * PX_PER_CM))
        cur.setBlockFormat(bf)
        self.page.setFocus()

    def quote(self):
        """ข้อความอ้างอิง: the paragraph set in 1.5 cm from both sides (again: back to normal)."""
        cur = self.page.textCursor()
        bf = cur.blockFormat()
        on = bf.leftMargin() > 0 and abs(bf.leftMargin() - bf.rightMargin()) < 1
        m = 0 if on else 1.5 * PX_PER_CM
        bf.setLeftMargin(m)
        bf.setRightMargin(m)
        cur.setBlockFormat(bf)
        self.page.setFocus()

    # -- forms
    def _forms(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        head = QLabel("<b>แบบหนังสือราชการ (ระเบียบงานสารบรรณ)</b>")
        lay.addWidget(head)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        groups = {}
        for f in saraban.FORMS:
            g = groups.get(f.group)
            if g is None:
                g = QTreeWidgetItem([f.group])
                self.tree.addTopLevelItem(g)
                groups[f.group] = g
            it = QTreeWidgetItem([f.name])
            it.setData(0, Qt.UserRole, f.key)
            g.addChild(it)
        self.tree.expandAll()
        self.tree.setMaximumHeight(230)
        self.tree.currentItemChanged.connect(lambda cur, _p: self.choose_form(cur.data(0, Qt.UserRole))
                                             if cur and cur.data(0, Qt.UserRole) else None)
        lay.addWidget(self.tree)
        self.fields_box = QScrollArea()
        self.fields_box.setWidgetResizable(True)
        self.fields_w = QWidget()
        self.fields = QFormLayout(self.fields_w)
        self.fields.setRowWrapPolicy(QFormLayout.WrapAllRows)     # label above its box: the panel is narrow
        self.fields.setVerticalSpacing(4)
        from PySide6.QtWidgets import QLayout
        self.fields.setSizeConstraint(QLayout.SetMinimumSize)      # scroll rather than squeeze
        self.fields_box.setWidget(self.fields_w)
        lay.addWidget(self.fields_box, 1)
        self.thai_num = QCheckBox("ใช้เลขไทย")
        self.thai_num.setChecked(True)
        lay.addWidget(self.thai_num)
        row = QHBoxLayout()
        go = QPushButton("📝 สร้างหนังสือลงหน้ากระดาษ")
        go.setObjectName("Primary")
        go.clicked.connect(self.fill_form)
        row.addWidget(go)
        lay.addLayout(row)
        row = QHBoxLayout()
        gb = QPushButton("ตราครุฑ/ตราหน่วยงาน…")
        gb.setToolTip("เลือกไฟล์รูปตราที่ใช้หัวหนังสือ (ควรเป็นภาพความละเอียดสูง พื้นโปร่งใสหรือพื้นขาว)")
        gb.clicked.connect(self.choose_garuda)
        row.addWidget(gb)
        nb = QPushButton("ตั้งชื่อไฟล์…")
        nb.setToolTip("ชื่อไฟล์ตามภาคผนวก ๗: ปีพุทธศักราช_รหัสส่วนราชการ_เลขที่หนังสือ.pdf")
        nb.clicked.connect(self.name_file)
        row.addWidget(nb)
        lay.addLayout(row)
        self.inputs = {}
        self.form_key = None
        return w

    def choose_form(self, key):
        self.form_key = key
        while self.fields.rowCount():
            self.fields.removeRow(0)
        self.inputs = {}
        for k, label, default in saraban.BY_KEY[key].fields:
            if k in ("body", "present", "office") and ("\n" in default or k == "body"):
                ed = QPlainTextEdit(default)
                ed.setMinimumHeight(110 if k == "body" else 60)
            else:
                ed = QLineEdit(default)
            ed.setMinimumHeight(max(ed.minimumHeight(), 28))
            self.inputs[k] = ed
            self.fields.addRow(label, ed)
        self.fields_w.adjustSize()

    def values(self) -> dict:
        return {k: (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text())
                for k, w in self.inputs.items()}

    def fill_form(self):
        if not self.form_key:
            QMessageBox.information(self, "เอกสาร", "เลือกแบบหนังสือทางซ้ายก่อน")
            return
        self.page.reset()
        self.page.setHtml(saraban.render(self.form_key, self.values(), "garuda", self.thai_num.isChecked()))
        self.page.reset()
        self.record(f"สร้างหนังสือ: {saraban.BY_KEY[self.form_key].name}")

    # -- garuda
    def _load_garuda(self):
        img = QImage(self.garuda_path)
        if not img.isNull():
            self.page.document().addResource(QTextDocument.ImageResource, QUrl("garuda"), img)

    def choose_garuda(self):
        path, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์ตรา", "", "รูปภาพ (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.garuda_path = path
            self._load_garuda()
            if self.form_key:
                self.fill_form()

    def name_file(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        dlg = QDialog(self)
        dlg.setWindowTitle("ตั้งชื่อไฟล์ตามภาคผนวก ๗")
        form = QFormLayout(dlg)
        import datetime as dt
        year = QSpinBox()
        year.setRange(2500, 2700)
        year.setValue(dt.date.today().year + 543)
        code = QComboBox()
        code.setEditable(True)
        for name, c in list(saraban.MINISTRIES.items()) + list(saraban.PROVINCES.items()):
            code.addItem(f"{c} — {name}", c)
        office = QLineEdit("0913")
        no = QLineEdit("56")
        att = QSpinBox()
        att.setRange(0, 99)
        out = QLineEdit()
        out.setReadOnly(True)

        def show():
            c = code.currentData() or code.currentText().split(" ")[0]
            out.setText(saraban.file_name(year.value(), c, office.text(), no.text(), att.value()))
        for w in (year, att):
            w.valueChanged.connect(show)
        for w in (office, no):
            w.textChanged.connect(show)
        code.currentIndexChanged.connect(show)
        form.addRow("ปีพุทธศักราช", year)
        form.addRow("รหัสตัวอักษรโรมัน", code)
        form.addRow("เลขประจำของส่วนราชการเจ้าของเรื่อง", office)
        form.addRow("เลขที่หนังสือ (ทะเบียนส่ง)", no)
        form.addRow("สิ่งที่ส่งมาด้วยลำดับที่ (0 = ตัวหนังสือ)", att)
        form.addRow("ชื่อไฟล์", out)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.button(QDialogButtonBox.Ok).setText("บันทึก PDF ด้วยชื่อนี้…")
        box.button(QDialogButtonBox.Cancel).setText("ปิด")
        box.accepted.connect(dlg.accept)
        box.rejected.connect(dlg.reject)
        form.addRow(box)
        show()
        if dlg.exec():
            self.save_pdf(out.text())

    # -- formatting
    # -- the Word-like menus
    def _menus(self):
        mb = self.menu_bar

        def add(menu, text, fn, key=None, tip=""):
            a = QAction(text, self)
            if key:
                a.setShortcut(QKeySequence(key))
                a.setShortcutContext(Qt.WidgetWithChildrenShortcut)
            a.triggered.connect(lambda _=False: fn())
            if tip:
                a.setStatusTip(tip)
            menu.addAction(a)
            self.addAction(a)
            return a
        f = mb.addMenu("แฟ้ม")
        add(f, "📄 สร้างใหม่", self.new, "Ctrl+N")
        add(f, "📂 เปิด…", self.open, "Ctrl+O")
        add(f, "💾 บันทึก", self.save, "Ctrl+S")
        add(f, "💾 บันทึกเป็น…", lambda: self.save(as_new=True), "Ctrl+Shift+S")
        add(f, "📑 บันทึกเป็น PDF…", self.save_pdf)
        f.addSeparator()
        add(f, "🖨 พิมพ์…", self.print_doc, "Ctrl+P")
        e = mb.addMenu("แก้ไข")
        add(e, "↶ เลิกทำ", lambda: self.page.undo(), "Ctrl+Z")
        add(e, "↷ ทำซ้ำ", lambda: self.page.redo(), "Ctrl+Y")
        e.addSeparator()
        add(e, "✂ ตัด", lambda: self.page.cut(), "Ctrl+X")
        add(e, "📋 คัดลอก", lambda: self.page.copy(), "Ctrl+C")
        add(e, "📥 วาง", lambda: self.page.paste(), "Ctrl+V")
        add(e, "📄 วางเฉพาะข้อความ", lambda: self.page.paste_plain())
        e.addSeparator()
        add(e, "เลือกทั้งหมด", lambda: self.page.selectAll(), "Ctrl+A")
        add(e, "🔎 ค้นหา/แทนที่…", self.find_replace, "Ctrl+F")
        add(e, "แทนที่…", self.find_replace, "Ctrl+H")
        v = mb.addMenu("มุมมอง")
        add(v, "ขยาย", lambda: self.page.zoomIn(1), "Ctrl+Alt+=")
        add(v, "ย่อ", lambda: self.page.zoomOut(1), "Ctrl+Alt+-")
        i = mb.addMenu("แทรก")
        add(i, "🖼 รูปภาพ…", self.insert_image)
        add(i, "▦ ตาราง…", self.insert_table)
        add(i, "📅 วันที่วันนี้", self.insert_date)
        add(i, "Ω สัญลักษณ์…", self.insert_symbol)
        add(i, "⤓ ขึ้นหน้าใหม่", self.page_break, "Ctrl+Return")
        add(i, "ตราครุฑ/ตราหน่วยงาน…", self.choose_garuda)
        r = mb.addMenu("รูปแบบ")
        add(r, "ตัวหนา", lambda: self._merge(bold=not self.bold.isChecked()), "Ctrl+B")
        add(r, "ตัวเอียง", lambda: self._merge(italic=not self.italic.isChecked()), "Ctrl+I")
        add(r, "ขีดเส้นใต้", lambda: self._merge(underline=not self.underline.isChecked()), "Ctrl+U")
        add(r, "ขีดฆ่า", lambda: self._merge(strike=not self.page.currentCharFormat().fontStrikeOut()))
        add(r, "ตัวยก", lambda: self._vertical(QTextCharFormat.AlignSuperScript), "Ctrl+Shift+=")
        add(r, "ตัวห้อย", lambda: self._vertical(QTextCharFormat.AlignSubScript), "Ctrl+=")
        r.addSeparator()
        add(r, "🎨 สีตัวอักษร…", self.color)
        add(r, "🖍 สีเน้นข้อความ…", self.highlight)
        add(r, "ล้างรูปแบบ", self.clear_format, "Ctrl+Space")
        r.addSeparator()
        add(r, "ชิดซ้าย", lambda: self.page.setAlignment(Qt.AlignLeft), "Ctrl+L")
        add(r, "กึ่งกลาง", lambda: self.page.setAlignment(Qt.AlignHCenter), "Ctrl+E")
        add(r, "ชิดขวา", lambda: self.page.setAlignment(Qt.AlignRight), "Ctrl+R")
        add(r, "กระจายเต็มบรรทัด", lambda: self.page.setAlignment(Qt.AlignJustify), "Ctrl+J")
        sp = r.addMenu("ระยะบรรทัด")
        for label, val in (("1.0", 100), ("1.15", 115), ("1.5", 150), ("2.0", 200)):
            add(sp, label, lambda v=val: self.line_spacing(v))
        add(r, "⇥ ย่อหน้า 2.5 ซม.", self.indent)
        add(r, "• รายการสัญลักษณ์", self.bullets)
        add(r, "1. รายการตัวเลข", self.numbers)
        t = mb.addMenu("ตาราง")
        add(t, "▦ แทรกตาราง…", self.insert_table)
        add(t, "แทรกแถวด้านล่าง", lambda: self._table("row"))
        add(t, "แทรกคอลัมน์ด้านขวา", lambda: self._table("col"))
        add(t, "ลบแถว", lambda: self._table("delrow"))
        add(t, "ลบคอลัมน์", lambda: self._table("delcol"))
        add(t, "ผสานเซลล์ที่เลือก", lambda: self._table("merge"))
        k = mb.addMenu("เครื่องมือ")
        add(k, "๑๒๓ เปลี่ยนเป็นเลขไทย", self.to_thai_digits)
        add(k, "123 เปลี่ยนเป็นเลขอารบิก", self.to_arabic_digits)
        add(k, "นับคำและตัวอักษร", self.count_words)

    def find_replace(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("ค้นหาและแทนที่")
        form = QFormLayout(dlg)
        what, by = QLineEdit(), QLineEdit()
        cur = self.page.textCursor()
        if cur.hasSelection():
            what.setText(cur.selectedText())
        form.addRow("ค้นหา", what)
        form.addRow("แทนที่ด้วย", by)
        note = QLabel("")
        form.addRow(note)
        row = QHBoxLayout()

        def find_next():
            if not self.page.find(what.text()):
                c = self.page.textCursor()
                c.movePosition(QTextCursor.Start)
                self.page.setTextCursor(c)
                note.setText("ค้นถึงท้ายเอกสารแล้ว — เริ่มจากต้นใหม่" if self.page.find(what.text()) else "ไม่พบข้อความ")
            else:
                note.setText("")

        def replace_one():
            c = self.page.textCursor()
            if c.hasSelection() and c.selectedText() == what.text():
                c.insertText(by.text())
            find_next()

        def replace_all():
            n = self.replace_all(what.text(), by.text())
            note.setText(f"แทนที่แล้ว {n} แห่ง")
        for text, fn in (("ค้นหาถัดไป", find_next), ("แทนที่", replace_one), ("แทนที่ทั้งหมด", replace_all),
                         ("ปิด", dlg.accept)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        form.addRow(row)
        dlg.show()
        self._find_dialog = dlg
        return dlg

    def replace_all(self, what: str, by: str) -> int:
        if not what:
            return 0
        doc = self.page.document()
        c = QTextCursor(doc)
        c.beginEditBlock()
        n = 0
        found = doc.find(what, 0)
        while not found.isNull():
            found.insertText(by)
            n += 1
            found = doc.find(what, found.position())
        c.endEditBlock()
        return n

    def highlight(self, color=None):
        c = color or QColorDialog.getColor(QColor("#FFF200"), self, "สีเน้นข้อความ")
        if c and c.isValid():
            fmt = QTextCharFormat()
            fmt.setBackground(c)
            self._apply(fmt)

    def _vertical(self, al):
        fmt = QTextCharFormat()
        cur = self.page.currentCharFormat().verticalAlignment()
        fmt.setVerticalAlignment(QTextCharFormat.AlignNormal if cur == al else al)
        self._apply(fmt)

    def clear_format(self):
        cur = self.page.textCursor()
        fmt = QTextCharFormat()
        f = QFont(self.family)
        f.setPointSizeF(saraban.SIZE_PT)
        fmt.setFont(f)
        cur.setCharFormat(fmt)
        self.page.setCurrentCharFormat(fmt)

    def _apply(self, fmt):
        cur = self.page.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.WordUnderCursor)
        cur.mergeCharFormat(fmt)
        self.page.mergeCurrentCharFormat(fmt)
        self.page.setFocus()

    def line_spacing(self, percent):
        cur = self.page.textCursor()
        bf = QTextBlockFormat()
        bf.setLineHeight(float(percent), 1)       # 1 = QTextBlockFormat.ProportionalHeight
        cur.mergeBlockFormat(bf)

    def numbers(self):
        self.page.textCursor().createList(QTextListFormat.ListDecimal)

    def page_break(self):
        cur = self.page.textCursor()
        cur.clearSelection()                       # never replace the selected words with the break
        cur.insertBlock()
        bf = cur.blockFormat()
        bf.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
        cur.setBlockFormat(bf)
        self.page.setTextCursor(cur)

    def insert_date(self):
        import datetime as dt
        d = dt.date.today()
        months = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม",
                  "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
        text = f"{d.day} {months[d.month - 1]} {d.year + 543}"
        self.page.textCursor().insertText(saraban.thai_digits(text) if self.thai_num.isChecked() else text)

    def insert_symbol(self):
        syms = ["๏", "๚", "๛", "ฯ", "ๆ", "•", "–", "—", "…", "©", "®", "™", "°", "±", "×", "÷", "≤", "≥", "√",
                "∑", "Ø", "²", "³", "½", "¼", "¾", "→", "←", "↑", "↓", "✓", "✗", "☐", "☑", "★", "※", "§", "¶", "฿"]
        s, ok = QInputDialog.getItem(self, "แทรกสัญลักษณ์", "สัญลักษณ์", syms, 0, False)
        if ok and s:
            self.page.textCursor().insertText(s)

    def _table(self, what):
        cur = self.page.textCursor()
        t = cur.currentTable()
        if t is None:
            QMessageBox.information(self, "ตาราง", "วางเคอร์เซอร์ในตารางก่อน")
            return
        cell = t.cellAt(cur)
        r, c = cell.row(), cell.column()
        if what == "row":
            t.insertRows(r + 1, 1)
        elif what == "col":
            t.insertColumns(c + 1, 1)
        elif what == "delrow":
            t.removeRows(r, 1)
        elif what == "delcol":
            t.removeColumns(c, 1)
        elif what == "merge":
            t.mergeCells(cur)

    def to_arabic_digits(self):
        cur = self.page.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.Document)
        table = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
        doc = self.page.document()
        start, end = cur.selectionStart(), cur.selectionEnd()
        c = QTextCursor(doc)
        c.beginEditBlock()
        for pos in range(start, end):
            c.setPosition(pos)
            c.setPosition(pos + 1, QTextCursor.KeepAnchor)
            ch = c.selectedText()
            if ch in "๐๑๒๓๔๕๖๗๘๙":
                c.insertText(ch.translate(table), c.charFormat())
        c.endEditBlock()

    def count_words(self):
        text = self.page.toPlainText()
        chars = len(text.replace("\n", ""))
        words = len(text.split())
        QMessageBox.information(self, "นับคำ", f"ตัวอักษร {chars:,} ตัว · คำ (นับตามช่องว่าง) {words:,} คำ · "
                                f"ย่อหน้า {self.page.document().blockCount():,} ย่อหน้า")

    def _merge(self, family=None, size=None, bold=None, italic=None, underline=None, color=None, strike=None):
        fmt = QTextCharFormat()
        if strike is not None:
            fmt.setFontStrikeOut(strike)
        if family:
            fmt.setFontFamilies([family])
        if size:
            fmt.setFontPointSize(size)
        if bold is not None:
            fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
        if italic is not None:
            fmt.setFontItalic(italic)
        if underline is not None:
            fmt.setFontUnderline(underline)
        if color is not None:
            fmt.setForeground(color)
        cur = self.page.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.WordUnderCursor)
        cur.mergeCharFormat(fmt)
        self.page.mergeCurrentCharFormat(fmt)
        self.page.setFocus()

    def _sync_format(self, fmt: QTextCharFormat):
        for w in (self.size_box, self.bold, self.italic, self.underline):
            w.blockSignals(True)
        if fmt.fontPointSize() > 0:
            self.size_box.setValue(int(round(fmt.fontPointSize())))
        self.bold.setChecked(fmt.fontWeight() >= QFont.Bold)
        self.italic.setChecked(fmt.fontItalic())
        self.underline.setChecked(fmt.fontUnderline())
        for w in (self.size_box, self.bold, self.italic, self.underline):
            w.blockSignals(False)

    def color(self):
        c = QColorDialog.getColor(Qt.black, self, "สีตัวอักษร")
        if c.isValid():
            self._merge(color=c)

    def indent(self):
        cur = self.page.textCursor()
        bf = cur.blockFormat()
        bf.setTextIndent(0 if bf.textIndent() else 2.5 * PX_PER_CM)
        cur.setBlockFormat(bf)

    def bullets(self):
        self.page.textCursor().createList(QTextListFormat.ListDisc)

    def insert_image(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "แทรกรูปภาพ", "", "รูปภาพ (*.png *.jpg *.jpeg *.bmp *.gif)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, "เอกสาร", "เปิดรูปภาพนี้ไม่ได้")
            return
        name = f"img-{Path(path).name}"
        self.page.document().addResource(QTextDocument.ImageResource, QUrl(name), img)
        fmt = QTextImageFormat()
        fmt.setName(name)
        width = min(img.width(), int((PAGE_W_CM - 5) * PX_PER_CM))
        fmt.setWidth(width)
        fmt.setHeight(img.height() * width / max(1, img.width()))
        self.page.textCursor().insertImage(fmt)

    def insert_table(self):
        fmt = QTextTableFormat()
        fmt.setCellPadding(4)
        fmt.setCellSpacing(0)
        fmt.setBorder(1)
        cur = self.page.textCursor()
        cur.clearSelection()
        t = cur.insertTable(3, 3, fmt)
        self.page.setTextCursor(t.cellAt(0, 0).firstCursorPosition())   # typing goes into the table

    def to_thai_digits(self):
        cur = self.page.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.Document)
        doc = self.page.document()
        start, end = cur.selectionStart(), cur.selectionEnd()
        c = QTextCursor(doc)
        c.beginEditBlock()
        pos = start
        while pos < end:
            c.setPosition(pos)
            c.setPosition(pos + 1, QTextCursor.KeepAnchor)
            ch = c.selectedText()
            if ch.isdigit() and ch in "0123456789":
                fmt = c.charFormat()
                c.insertText(saraban.thai_digits(ch), fmt)
            pos += 1
        c.endEditBlock()

    # -- files
    def new(self):
        self.page.clear()
        self.page.reset()
        self.path = None

    def open(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "เปิดเอกสาร", "", "เอกสาร (*.docx *.html *.htm *.txt)")
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() == ".docx":
            self.page.setHtml(from_docx(path))
        elif p.suffix.lower() in (".html", ".htm"):
            self.page.setHtml(p.read_text(encoding="utf-8", errors="ignore"))
        else:
            self.page.setPlainText(p.read_text(encoding="utf-8", errors="ignore"))
        self.page.reset()
        self._load_garuda()
        self.path = path if p.suffix.lower() == ".docx" else None
        self.record("เปิดเอกสาร")

    def save(self, as_new=False):
        path = self.path
        if as_new or not path:
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกเอกสาร", "หนังสือ.docx", "เอกสาร (*.docx)")
        if not path:
            return
        to_docx(self.page.document(), path, self.family if self.family != "Laksaman" else saraban.FONT)
        self.path = path
        self.record("บันทึกเอกสาร (.docx)")
        return path

    def print_doc(self):
        from . import printing
        doc = self.page.document()
        if printing.print_text_document(self, lambda: clone_with_images(doc), "เอกสาร",
                                        tuple(x * 10 for x in MARGINS_CM)):
            self.record("พิมพ์เอกสาร")

    def save_pdf(self, name: str = ""):
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกเป็น PDF", name or "หนังสือ.pdf", "PDF (*.pdf)")
        if not path:
            return
        to_pdf(self.page.document(), path)
        self.record("บันทึกเอกสารเป็น PDF")
        return path
