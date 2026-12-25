"""หน้าต่าง «ผู้ลงนามแยกกอง» และ «เอกสารแนบ» (เก็บไฟล์ไว้อ้างอิงทุกฉบับ)."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout)

from . import PRODUCT_TH
from . import attachments as A
from . import thaidate as TD
from .i18n import T
from .widgets import FormDialog, error, fill, fit_to_screen, need_selection, table


# ------------------------------------------------------------------ signers per กอง
class SignersDialog(QDialog):
    """ผู้ลงนามของกองหนึ่ง: ว่าง = ใช้ค่าเริ่มต้นของหน่วยงาน."""

    def __init__(self, parent, store, did=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(T("ผู้ลงนามแยกตามกอง"))
        fit_to_screen(self, 900, 420)
        v = QVBoxLayout(self)
        f = QFormLayout()
        v.addLayout(f)
        self.div = QComboBox()
        self._fill_divs(did)
        add = QPushButton(T("เพิ่มกอง…"))
        add.clicked.connect(self._add_div)
        r = QHBoxLayout()
        r.addWidget(self.div, 1)
        r.addWidget(add)
        f.addRow(T("กอง/สำนัก"), r)
        self.e = {}
        for role, label in store.SIGN_ROLES:
            name, pos = QLineEdit(), QLineEdit()
            name.setPlaceholderText(T("ชื่อ-สกุล"))
            pos.setPlaceholderText(T("ตำแหน่ง"))
            self.e[role] = (name, pos)
            row = QHBoxLayout()
            row.addWidget(name, 3)
            row.addWidget(pos, 2)
            f.addRow(T(label), row)
        hint = QLabel(T("ช่องที่เว้นว่างใช้ค่าเริ่มต้นของหน่วยงาน (ตั้งค่า › ผู้ลงนาม) · หน่วยงานย่อยใช้ของกองที่สังกัด"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.div.currentIndexChanged.connect(self._load)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T("บันทึก"))
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText(T("ปิด"))
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._load()

    def _fill_divs(self, did=None):
        self.div.blockSignals(True)
        self.div.clear()
        for d in self.store.divisions():
            self.div.addItem(d["name"], d["id"])
        self.div.setCurrentIndex(max(0, self.div.findData(did)))
        self.div.blockSignals(False)

    def _add_div(self):
        name, ok = QInputDialog.getText(self, PRODUCT_TH, T("ชื่อกอง/สำนักที่จะเพิ่ม"))
        if ok and name.strip():
            did = self.store.save_division(dict(name=name.strip(), kind="กอง"))
            self._fill_divs(did)
            self._load()

    def _load(self, *_):
        cur = self.store.division_signers().get(self.div.currentData(), {})
        for role, (name, pos) in self.e.items():
            n, p = cur.get(role, ("", ""))
            name.setText(n)
            pos.setText(p)

    def save(self):
        did = self.div.currentData()
        if not did:
            return QMessageBox.information(self, PRODUCT_TH, T("เพิ่มกองก่อน"))
        self.store.set_division_signers(did, {r: (n.text(), p.text()) for r, (n, p) in self.e.items()})
        self.accept()


# ------------------------------------------------------------------ attachments
class AttachmentsDialog(QDialog):
    """รายการเอกสารแนบทุกฉบับ (กรองตามเรื่อง/รายการได้) — เพิ่ม เปิด เปิดโฟลเดอร์ ลบ."""

    HEAD = ["เรื่อง", "ชื่อเอกสาร", "ลงวันที่", "ชื่อไฟล์", "ขนาด", "แนบเมื่อ", "หมายเหตุ"]

    def __init__(self, parent, store, kind=None, ref_id=None, ref_label=""):
        super().__init__(parent)
        self.store, self.kind, self.ref_id = store, kind, ref_id
        self.setWindowTitle(T("เอกสารแนบ") + (f" — {ref_label}" if ref_label else ""))
        fit_to_screen(self, 1200, 620)
        v = QVBoxLayout(self)
        folder = store.attach_folder()
        info = QLabel(T("เก็บไว้อ้างอิงทุกฉบับ — ในไฟล์ข้อมูล และเป็นไฟล์ในโฟลเดอร์") +
                      f" <b>{folder}</b>" if folder else T("เก็บไว้ในไฟล์ข้อมูล"))
        info.setTextFormat(Qt.RichText)
        info.setWordWrap(True)
        v.addWidget(info)
        self.t = table(self.HEAD, stretch=1)
        self.t.doubleClicked.connect(self.open)
        v.addWidget(self.t, 1)
        row = QHBoxLayout()
        for text, fn, prim in (("แนบเอกสาร…", self.add, True), ("เปิด", self.open, False),
                               ("บันทึกสำเนาเป็น…", self.save_as, False), ("เปิดโฟลเดอร์", self.folder, False),
                               ("ลบ", self.delete, False)):
            b = QPushButton(T(text))
            if prim:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton(T("ปิด"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)
        self.refresh()

    def refresh(self):
        self.rows = self.store.attachments(self.kind, self.ref_id)
        fill(self.t, [[r["kind"], r["title"], TD.thai(r["doc_date"]) if r["doc_date"] else "", r["filename"],
                       f"{(r['size'] or 0) / 1024:,.0f} KB", TD.thai(r["added"]), r["note"]] for r in self.rows],
             ids=list(range(len(self.rows))))

    def _cur(self):
        i = self.t.currentRow()
        if i < 0 or i >= len(self.rows):
            need_selection(self)
            return None
        return self.rows[i]

    def add(self):
        path, _ = QFileDialog.getOpenFileName(self, T("แนบเอกสาร"), "",
                                              "เอกสาร (*.pdf *.png *.jpg *.jpeg *.doc *.docx *.xls *.xlsx *.txt);;"
                                              "ทุกไฟล์ (*)")
        if not path:
            return
        from pathlib import Path
        kinds = [k for k in A.KINDS if k != A.NOTICE_KIND]
        dlg = FormDialog(self, T("แนบเอกสาร"), [("kind", "เรื่อง", "combo", kinds), ("title", "ชื่อเอกสาร", "text"),
                                                 ("doc_date", "ลงวันที่", "date"), ("note", "หมายเหตุ", "text")],
                         dict(kind=self.kind or kinds[0], title=Path(path).stem))
        if not dlg.exec():
            return
        d = dlg.values()
        try:
            self.store.attach_file(d["kind"], path, title=d["title"], doc_date=d["doc_date"], ref_id=self.ref_id,
                                   note=d["note"])
        except Exception as exc:  # noqa: BLE001
            return error(self, exc)
        self.refresh()

    def open(self, *_):
        r = self._cur()
        if r is None:
            return
        f = self.store.attachment_file(r["source"], r["id"])
        if f is None:
            return QMessageBox.information(self, PRODUCT_TH, T("เปิดไฟล์ไม่ได้ — ใช้ «บันทึกสำเนาเป็น…»"))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))

    def save_as(self):
        r = self._cur()
        if r is None:
            return
        out, _ = QFileDialog.getSaveFileName(self, T("บันทึกสำเนาเป็น"), r["filename"] or r["title"])
        if out:
            with open(out, "wb") as fh:
                fh.write(self.store.attachment_data(r["source"], r["id"]))

    def folder(self):
        root = self.store.attach_folder()
        if root is None:
            return
        self.store.export_attachments()
        root.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))

    def delete(self):
        r = self._cur()
        if r is None:
            return
        if r["source"] == "n":                       # ประกาศฉบับเดิมเก็บไว้ตรวจสอบ (เจ้าของ 25 ธ.ค. 2569)
            ok, why = self.store.notice_deletable(r["id"])
            if not ok:
                return QMessageBox.information(self, PRODUCT_TH, T(why))
        if QMessageBox.question(self, PRODUCT_TH, T(f"ลบเอกสาร «{r['title']}» ออกจากโปรแกรมและโฟลเดอร์?")) \
                != QMessageBox.Yes:
            return
        self.store.delete_attachment(r["source"], r["id"])
        self.refresh()
