# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 (2026) นายเวนิช ธัมมะวงษ์ วิศวกรสำรวจ — ReadWanicn2027
"""ออกหนังสือรับรองผลงานก่อสร้าง: the form to fill (from the ว651 project or by hand), the page as it
will print beside it, and PDF / Word / the printer / the document editor."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QScrollArea, QSplitter, QTableWidget, QVBoxLayout,
    QWidget,
)

from . import certify as C
from . import procure as P
from .procure_view import PROJECT_FILTER, MoneyEdit, ThaiDateEdit, safe_name, store_dir

#: the agency's own lines, kept from one certificate to the next
KEEP = ("issuer", "address", "signer", "position")
TEXT_FIELDS = (
    ("หน่วยงานผู้ออกหนังสือรับรอง", (
        ("no", "ที่ (เลขที่หนังสือ)", "เช่น 001/2569"),
        ("issuer", "ชื่อหน่วยงานผู้ออกหนังสือรับรอง", "เช่น องค์การบริหารส่วนตำบล…"),
        ("address", "ที่อยู่", "ที่ตั้งหน่วยงาน"))),
    ("ผู้รับจ้าง (นิติบุคคลที่ขอหนังสือรับรอง)", (
        ("company", "ชื่อนิติบุคคล", "เช่น บริษัท … จำกัด / ห้างหุ้นส่วนจำกัด …"),
        ("tax_id", "เลขที่เสียภาษี (13 หลัก)", "0000000000000"))),
    ("โครงการและสัญญา", (
        ("project", "ชื่อโครงการ", "ชื่อโครงการตามสัญญา"),
        ("project_no", "เลขที่โครงการ (e-GP)", "เลขจากระบบ e-GP"),
        ("control_no", "เลขที่คุมสัญญา (e-GP)", "เลขจากระบบ e-GP"),
        ("contract_no", "สัญญาเลขที่", ""))),
)
DATE_FIELDS = (("contract_date", "ลงวันที่ (สัญญา)"), ("end_date", "สิ้นสุดสัญญาวันที่ (รวมวันที่ขยาย)"),
               ("delivered", "ส่งมอบงานงวดสุดท้าย เมื่อวันที่"))


class CertDialog(QDialog):
    def __init__(self, project: "P.Project | None" = None, garuda: str = "", record=None, parent=None,
                 open_in_editor=None, settings: QSettings | None = None, family: str = ""):
        super().__init__(parent)
        from . import saraban
        self.family = family or saraban.FONT_FALLBACK
        self.record = record or (lambda *_a: None)
        self.open_in_editor = open_in_editor          # fn(html) -> the main window's document tab
        self.settings = settings or QSettings("WANICNSURVEY", "ReadWanicn2027")
        self.garuda = garuda
        self.path = None
        self.sent = False                             # sent to the document tab
        self._attach = []
        self.setWindowTitle("ออกหนังสือรับรองผลงานก่อสร้าง")
        self.resize(1280, 860)
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        head = QLabel("<b style='font-size:14pt'>📜 ออกหนังสือรับรองผลงานก่อสร้าง</b>"
                      "<br><span style='font-size:9pt'>ตามแบบที่กรมบัญชีกลางกำหนด (กค (กรท) ๐๔๓๓.๓/ว ๑๗๓"
                      " ลงวันที่ ๒๗ เมษายน ๒๕๖๓) — กรอกหรือดึงข้อมูลจากงานปรับลดราคา ว651 แล้วแก้ไขได้ทุกช่อง</span>")
        top.addWidget(head, 1)
        for text, tip, fn in (("📥 ดึงข้อมูลจากงาน ว651…", "เปิดงานปรับลดราคาที่บันทึกไว้ (.rwprice.json)",
                               self.pick_project),
                              ("📂 เปิดหนังสือที่บันทึกไว้…", "", self.open_cert),
                              ("💾 บันทึกข้อมูล", "บันทึกข้อมูลที่กรอกไว้ใช้ครั้งต่อไป (.rwcert.json)", self.save_cert),
                              ("🧹 ล้างข้อมูล", "เริ่มกรอกใหม่ (ชื่อหน่วยงาน ที่อยู่ ผู้ลงนาม คงไว้)", self.clear)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            top.addWidget(b)
        outer.addLayout(top)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._form())
        self.preview = QScrollArea()                 # the A4 pages exactly as the PDF and the printer get them
        self.preview.setWidgetResizable(True)
        self.preview.setStyleSheet("QScrollArea { background:#8a8f96; border:none; }")
        self.pages = QLabel()
        self.pages.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.pages.setStyleSheet("background:#8a8f96;")
        self.preview.setWidget(self.pages)
        split.addWidget(self.preview)
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 6)
        split.setSizes([600, 660])
        outer.addWidget(split, 1)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet("color:#B45309;")
        outer.addWidget(self.warn)
        row = QHBoxLayout()
        self.thai = QCheckBox("ใช้เลขไทย")
        self.thai.setChecked(True)
        self.thai.toggled.connect(self.refresh)
        row.addWidget(self.thai)
        row.addStretch(1)
        for text, fn, primary in (("📝 ส่งไปหน้าสร้างเอกสาร (แก้ไขต่อ)", self.to_editor, False),
                                  ("🖨 พิมพ์…", self.print_cert, False),
                                  ("📄 บันทึก Word…", self.save_docx, False),
                                  ("📕 บันทึก PDF…", self.save_pdf, True),
                                  ("ปิด", self.accept, False)):
            if text.startswith("📝") and open_in_editor is None:
                continue
            b = QPushButton(text)
            if primary:
                b.setObjectName("Primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        outer.addLayout(row)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)
        base = self._remembered()
        self.set_cert(C.from_project(project, base) if project is not None else base)

    # -- the form
    def _form(self) -> QWidget:
        box = QScrollArea()
        box.setWidgetResizable(True)
        w = QWidget()
        col = QVBoxLayout(w)
        self.inputs = {}
        for title, fields in TEXT_FIELDS:
            g = QGroupBox(title)
            f = QFormLayout(g)
            for key, label, hint in fields:
                ed = QLineEdit()
                ed.setPlaceholderText(hint)
                ed.textChanged.connect(self._later)
                self.inputs[key] = ed
                f.addRow(label + ":", ed)
            if title.startswith("ผู้รับจ้าง"):
                self.joint = QCheckBox("กิจการร่วมค้า (ระบุผลงานของแต่ละรายในตารางด้านล่าง)")
                self.joint.toggled.connect(self._joint_changed)
                f.addRow("", self.joint)
            if title.startswith("โครงการ"):
                self.dates = {}
                for key, label in DATE_FIELDS:
                    d = ThaiDateEdit()
                    d.changed.connect(lambda _s: self._later())
                    self.dates[key] = d
                    f.addRow(label + ":", d)
                self.value = MoneyEdit()
                self.value.textChanged.connect(self._later)
                f.addRow("มูลค่าตามสัญญา (บาท):", self.value)
                self.baht = QLabel("")
                self.baht.setStyleSheet("color:#555;")
                f.addRow("", self.baht)
            col.addWidget(g)
        g = QGroupBox("ประเภทผลงานก่อสร้างและวงเงินที่รับรองผลงาน")
        v = QVBoxLayout(g)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["ประเภทผลงานก่อสร้าง (สาขา)", "เป็นผลงานของ", "วงเงินที่รับรอง (บาท)"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.setColumnWidth(2, 150)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setMinimumHeight(150)
        v.addWidget(self.table)
        r = QHBoxLayout()
        add = QPushButton("＋ เพิ่มประเภทผลงาน")
        add.clicked.connect(lambda: (self._add_work(C.Work()), self._later()))
        r.addWidget(add)
        rm = QPushButton("－ ลบแถวที่เลือก")
        rm.clicked.connect(self._remove_work)
        r.addWidget(rm)
        r.addStretch(1)
        self.sum_label = QLabel("")
        r.addWidget(self.sum_label)
        v.addLayout(r)
        note = QLabel("สาขางานตามบัญชีเอกสารแนบท้าย ๑: ทาง · สะพาน (ประเภท ๑–๔) · ชลประทาน · "
                      "เขื่อนป้องกันตลิ่งและชายฝั่ง · สิ่งปลูกสร้างในทะเล · ขุดลอกร่องน้ำ (ชายฝั่งทะเล / ภายในประเทศ) "
                      "— พิมพ์ประเภทอื่นเองได้")
        note.setWordWrap(True)
        note.setStyleSheet("font-size:9pt;")
        v.addWidget(note)
        self.attach = QCheckBox("📎 แนบใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา (จากงาน ว651) เป็นหน้าแนบ")
        self.attach.setToolTip("หน้าแนบ «รายละเอียดประเภทผลงานก่อสร้างตามเอกสารแนบ»: ทุกรายการในใบแจ้งปริมาณงาน "
                               "ราคาตามสัญญา (ราคาที่ปรับลดตาม ว651) รวมเท่ามูลค่าตามสัญญา")
        self.attach.toggled.connect(self._later)
        v.addWidget(self.attach)
        col.addWidget(g)
        g = QGroupBox("ผู้ลงนาม (หัวหน้าหน่วยงานของรัฐหรือผู้ได้รับมอบหมาย)")
        f = QFormLayout(g)
        self.issue = ThaiDateEdit()
        self.issue.changed.connect(lambda _s: self._later())
        f.addRow("ให้ไว้ ณ วันที่:", self.issue)
        for key, label, hint in (("signer", "ชื่อผู้ลงนาม", "ชื่อ–สกุล (ไม่ต้องใส่วงเล็บ)"),
                                 ("position", "ตำแหน่ง", "เช่น นายกองค์การบริหารส่วนตำบล…"),
                                 ("note", "หมายเหตุ", "")):
            ed = QLineEdit()
            ed.setPlaceholderText(hint)
            ed.textChanged.connect(self._later)
            self.inputs[key] = ed
            f.addRow(label + ":", ed)
        col.addWidget(g)
        col.addStretch(1)
        box.setWidget(w)
        box.setMinimumWidth(480)
        return box

    def _add_work(self, work: "C.Work"):
        r = self.table.rowCount()
        self.table.insertRow(r)
        kind = QComboBox()
        kind.setEditable(True)
        kind.addItems(C.BRANCHES)
        kind.setCurrentText(work.kind)
        kind.currentTextChanged.connect(self._later)
        self.table.setCellWidget(r, 0, kind)
        member = QLineEdit(work.member)
        member.setPlaceholderText("บริษัท …")
        member.textChanged.connect(self._later)
        self.table.setCellWidget(r, 1, member)
        amount = MoneyEdit(work.amount)
        amount.textChanged.connect(self._later)
        self.table.setCellWidget(r, 2, amount)

    def _remove_work(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self._later()

    def _joint_changed(self, on):
        self.table.setColumnHidden(1, not on)
        self._later()

    def _later(self, *_a):
        self._timer.start()

    # -- data
    def cert(self) -> "C.Cert":
        c = C.Cert(**{k: w.text().strip() for k, w in self.inputs.items()})
        for k, d in self.dates.items():
            setattr(c, k, d.iso())
        c.issue_date = self.issue.iso()
        c.value = self.value.value()
        c.joint = self.joint.isChecked()
        c.works = []
        for r in range(self.table.rowCount()):
            kind = self.table.cellWidget(r, 0).currentText().strip()
            member = self.table.cellWidget(r, 1).text().strip()
            amount = self.table.cellWidget(r, 2).value()
            if kind or amount or member:
                c.works.append(C.Work(kind, amount, member))
        c.attach = self._attach
        c.attach_on = self.attach.isChecked()
        return c

    def set_cert(self, c: "C.Cert"):
        for k, w in self.inputs.items():
            w.setText(str(getattr(c, k) or ""))
        for k, d in self.dates.items():
            d.set_iso(P.iso_date(getattr(c, k)) and getattr(c, k)[:10] or "")
        self.issue.set_iso(P.iso_date(c.issue_date) and c.issue_date[:10] or "")
        self.value.set_value(c.value)
        self.joint.setChecked(c.joint)
        self._attach = list(c.attach or [])
        lines = sum(1 for r in self._attach if not r[6])
        self.attach.setEnabled(bool(self._attach))
        self.attach.setChecked(bool(self._attach) and c.attach_on)
        self.attach.setText("📎 แนบใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา"
                            + (f" ({lines} รายการ) เป็นหน้าแนบ" if self._attach else " — ดึงข้อมูลจากงาน ว651 ก่อน"))
        self.table.setRowCount(0)
        for w in c.works or [C.Work()]:
            self._add_work(w)
        self._joint_changed(c.joint)
        self.refresh()

    def _remembered(self) -> "C.Cert":
        c = C.Cert()
        for k in KEEP:
            setattr(c, k, str(self.settings.value(f"cert/{k}", "") or ""))
        return c

    def _remember(self, c):
        for k in KEEP:
            self.settings.setValue(f"cert/{k}", getattr(c, k))

    def html(self, family: str = "") -> str:
        return C.render(self.cert(), "garuda", self.thai.isChecked(), family or self.family)

    def document(self, family: str = "") -> QTextDocument:
        from PySide6.QtGui import QFont

        from . import saraban
        doc = QTextDocument()
        f = QFont(family or self.family)
        f.setPointSizeF(saraban.SIZE_PT)
        doc.setDefaultFont(f)
        self._add_garuda(doc)
        doc.setHtml(self.html(family))
        return doc

    def _add_garuda(self, doc):
        img = QImage(self.garuda) if self.garuda else QImage()
        if not img.isNull():
            doc.addResource(QTextDocument.ImageResource, QUrl("garuda"), img)

    def refresh(self, *_a):
        c = self.cert()
        self.baht.setText(f"({P.baht_text(c.value)})" if c.value else "")
        self.sum_label.setText(f"รวมวงเงินที่รับรอง {P.money(c.certified)} บาท" if c.certified else "")
        self._show_pages()
        issues = C.check(c)
        letter = getattr(self, "_letter_pages", self.page_count())
        if letter > 1:
            issues.append(f"หนังสือยาว {letter} หน้า — ลองย่อชื่อโครงการหรือรายการผลงาน")
        self.warn.setText(("⚠ " + " · ".join(issues)) if issues else "✓ ข้อมูลครบ พร้อมออกหนังสือ")
        self.warn.setStyleSheet("color:#B45309;" if issues else "color:#15803D;")

    def page_count(self) -> int:
        return getattr(self, "_pages", 0)

    def _show_pages(self):
        import tempfile

        import pymupdf
        from PySide6.QtGui import QPainter, QPixmap

        from .docedit import to_pdf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cert.pdf"
            to_pdf(self.document(), path)
            pdf = pymupdf.open(path)
            width = max(360, self.preview.viewport().width() - 44)
            shots = []
            for page in pdf:
                zoom = width / page.rect.width
                pm = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                shots.append(QPixmap.fromImage(QImage.fromData(pm.tobytes("png"))))
            self._pages = len(shots)
            self._letter_pages = self._pages
            for i, page in enumerate(pdf):
                if "เอกสารแนบหนังสือรับรอง" in page.get_text():
                    self._letter_pages = i
                    break
            pdf.close()
        gap = 12
        out = QPixmap(width + 2 * gap, sum(p.height() + gap for p in shots) + gap)
        out.fill(Qt.transparent)
        paint = QPainter(out)
        y = gap
        for pm in shots:
            paint.drawPixmap(gap, y, pm)
            y += pm.height() + gap
        paint.end()
        self.pages.setPixmap(out)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._later()

    # -- actions
    def pick_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "เลือกงานปรับลดราคา ว651", str(store_dir()), PROJECT_FILTER)
        if not path:
            return
        try:
            p = P.Project.load(path)
        except Exception as e:                    # noqa: BLE001
            QMessageBox.warning(self, "หนังสือรับรองผลงาน", f"เปิดงานไม่ได้: {e}")
            return
        self.set_cert(C.from_project(p, self.cert()))
        self.record("หนังสือรับรองผลงาน: ดึงข้อมูลจากงาน ว651")

    def _dir(self) -> Path:
        d = store_dir().parent / "หนังสือรับรองผลงาน"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _name(self, ext: str) -> str:
        c = self.cert()
        return str(self._dir() / f"หนังสือรับรองผลงาน {safe_name(c.company or c.project)}{ext}")

    def save_cert(self):
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกข้อมูลหนังสือรับรอง", self.path or self._name(".rwcert.json"),
                                              C.FILTER)
        if path:
            c = self.cert()
            c.save(path)
            self._remember(c)
            self.path = path

    def open_cert(self):
        path, _ = QFileDialog.getOpenFileName(self, "เปิดหนังสือรับรองที่บันทึกไว้", str(self._dir()), C.FILTER)
        if path:
            try:
                self.set_cert(C.Cert.load(path))
                self.path = path
            except Exception as e:                # noqa: BLE001
                QMessageBox.warning(self, "หนังสือรับรองผลงาน", f"เปิดไฟล์ไม่ได้: {e}")

    def clear(self):
        keep = self.cert()
        c = C.Cert(**{k: getattr(keep, k) for k in KEEP})
        self.set_cert(c)

    def _made(self, what: str):
        c = self.cert()
        self._remember(c)
        self.record(f"หนังสือรับรองผลงาน: {what}")

    def save_pdf(self, path: str = ""):
        from .docedit import to_pdf
        path = path or QFileDialog.getSaveFileName(self, "บันทึกหนังสือรับรองเป็น PDF", self._name(".pdf"),
                                                   "PDF (*.pdf)")[0]
        if not path:
            return ""
        to_pdf(self.document(), path)
        self._made("บันทึก PDF")
        return path

    def save_docx(self, path: str = ""):
        from .docedit import to_docx
        from . import saraban
        path = path or QFileDialog.getSaveFileName(self, "บันทึกหนังสือรับรองเป็น Word", self._name(".docx"),
                                                   "เอกสาร (*.docx)")[0]
        if not path:
            return ""
        to_docx(self.document(saraban.FONT), path, saraban.FONT)     # Word: TH SarabunPSK 16 pt
        self._made("บันทึก Word")
        return path

    def print_cert(self):
        from . import printing
        from .docedit import MARGINS_CM
        if printing.print_text_document(self, self.document, "หนังสือรับรองผลงานก่อสร้าง",
                                        tuple(x * 10 for x in MARGINS_CM)):
            self._made("พิมพ์")

    def to_editor(self):
        if self.open_in_editor is not None:
            self.open_in_editor(self.html())
            self.sent = True
            self._made("ส่งไปหน้าสร้างเอกสาร")
            self.accept()
