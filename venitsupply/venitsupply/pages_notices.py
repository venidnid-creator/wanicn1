"""ประกาศกำหนดอายุการใช้งานหลายฉบับ: ฉบับใหม่ยกเลิกฉบับเดิมหรือแก้ไขเพิ่มเติม — ดูและอ้างอิงได้ทั้งเก่าและใหม่.

เจ้าของ 25 ธ.ค. 2569: «เมื่อมีการแนบประกาศใหม่ ให้ดูว่าได้ยกเลิกประกาศเดิมหรือไม่ หากไม่ยกเลิกประกาศเดิม ให้ปรับตาม
ประกาศเดิมและประกาศใหม่ โดยให้มีข้อมูลที่ดูได้ และอ้างอิงได้ ทั้งเก่าและใหม่».
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidgetItem,
                               QVBoxLayout)

from . import PRODUCT_TH
from . import lifecycle as LC
from . import thaidate as TD
from .i18n import T
from .reports import Report
from .widgets import MUTED, FormDialog, fill, fit_to_screen, px, selected_id, table

MODE_TXT = dict(LC.MODES)


def _ref(n) -> str:
    return f"{n['title']} ลว. {TD.thai(n['notice_date'], False)}"


def compare_report(store) -> Report:
    """ตารางเทียบอายุการใช้งานตามประกาศทุกฉบับ + อายุที่ใช้บังคับ และฉบับที่อ้างอิง."""
    ns = store.notices_status()
    eff = store.effective_lives()
    r = Report(store, "ตารางเทียบอายุการใช้งานตามประกาศกำหนดอายุการใช้งานทุกฉบับ",
               "อายุที่ใช้บังคับ = ฉบับล่าสุดที่ยกเลิกฉบับเดิม แล้วแก้ไขเพิ่มเติมตามฉบับถัดมา")
    r.landscape = True
    r.header = ["รหัส", "ประเภท"] + [f"ฉบับที่ {i} (ปี)" for i in range(1, len(ns) + 1)] + ["ใช้บังคับ (ปี)", "อ้างอิง"]
    r.align = ["center", "left"] + ["center"] * len(ns) + ["center", "left"]
    lives = {n["id"]: {x["code"]: x for x in store.notice_lives(n["id"])} for n in ns}
    names = {c["code"]: c["name"] for c in store.categories("asset")}
    codes = sorted(set(names) | {c for v in lives.values() for c in v})
    for code in codes:
        e = eff.get(code)
        nm = names.get(code) or next((v[code]["name"] for v in lives.values() if code in v), "")
        r.rows.append([code, nm] + [f"{lives[n['id']][code]['life_years']:g}" if code in lives[n["id"]] else "–"
                                    for n in ns]
                      + [f"{e['life']:g}" if e else "–", f"ฉบับที่ {[x['id'] for x in ns].index(e['notice']['id']) + 1}"
                         if e else "ไม่มีในประกาศที่ใช้บังคับ"])
    r.after = "".join(f"<p>ฉบับที่ {i} {_ref(n)} · {MODE_TXT.get(n['mode'] or 'replace', '')} · <b>{n['status']}</b>"
                      + (f"<br><i>ข้อความในประกาศ: «{n['evidence']}»</i>" if n["evidence"] else "") + "</p>"
                      for i, n in enumerate(ns, 1))
    return r


class NoticeRatesDialog(QDialog):
    """อัตราอายุการใช้งานที่ประกาศฉบับนี้กำหนด — ฉบับแก้ไขเพิ่มเติมกรอกเฉพาะรายการที่แก้ (ว่าง = ใช้ฉบับเดิม)."""

    def __init__(self, parent, store, nid):
        super().__init__(parent)
        self.s, self.nid = store, nid
        n = next(x for x in store.notices_status() if x["id"] == nid)
        self.setWindowTitle(T("อัตราตามประกาศ") + f" — {n['title']}")
        lay = QVBoxLayout(self)
        amend = (n["mode"] or "replace") == "amend"
        h = QLabel(f"<b>{_ref(n)}</b> · {MODE_TXT.get(n['mode'] or 'replace', '')}<br>"
                   + T("กรอกอายุการใช้งาน (ปี) ตามที่ประกาศฉบับนี้กำหนด — "
                       + ("ช่องว่าง = ไม่ได้แก้ไข ใช้อายุตามประกาศเดิม" if amend else
                          "ฉบับนี้ยกเลิกฉบับเดิม: ทุกประเภทควรมีอายุ (ช่องว่าง = ไม่มีในประกาศ)")))
        h.setWordWrap(True)
        h.setTextFormat(Qt.RichText)
        lay.addWidget(h)
        mine = {x["code"]: x for x in store.notice_lives(nid)}
        cats = {c["code"]: c["name"] for c in store.categories("asset")}
        codes = sorted(set(cats) | set(mine))
        self.t = table(["รหัส", "ประเภท", "ใช้อยู่ก่อนฉบับนี้ (อ้างอิง)", "อายุตามฉบับนี้ (ปี)"], stretch=1)
        rows = []
        order = {x["id"]: i for i, x in enumerate(store.notices_status(), 1)}
        before = self._before(n)
        for code in codes:
            b = before.get(code)
            rows.append([code, cats.get(code) or (mine[code]["name"] if code in mine else ""),
                         f"{b[0]:g} ปี — ฉบับที่ {order[b[1]['id']]} ลว. {TD.thai(b[1]['notice_date'], False)}"
                         if b else "–",
                         f"{mine[code]['life_years']:g}" if code in mine else ""])
        fill(self.t, rows)
        from PySide6.QtWidgets import QAbstractItemView
        self.t.setEditTriggers(QAbstractItemView.AllEditTriggers)
        for i in range(self.t.rowCount()):
            for j in range(3):
                it = self.t.item(i, j)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.item(i, 3).setBackground(QColor("#FFF8E6"))
        lay.addWidget(self.t, 1)
        row = QHBoxLayout()
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setObjectName("hint")
        lay.addWidget(self.note)
        b = QPushButton(T("อ่านอัตราจากไฟล์ประกาศ"))
        b.clicked.connect(self._read_file)
        row.addWidget(b)
        b = QPushButton(T("วางจากตาราง (Excel/คลิปบอร์ด)"))
        b.clicked.connect(self._paste)
        row.addWidget(b)
        if not amend:
            b = QPushButton(T("คัดลอกอายุที่ใช้อยู่มาทั้งหมด"))
            b.clicked.connect(self._copy)
            row.addWidget(b)
        row.addStretch(1)
        for txt, fn, prim in (("บันทึก", self.save, True), ("ยกเลิก", self.reject, False)):
            b = QPushButton(T(txt))
            if prim:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        fit_to_screen(self, px(1500), px(1100))
        if not mine:                                   # ฉบับใหม่ยังไม่มีอัตรา → ลองอ่านจากไฟล์ให้ก่อน
            self._read_file(quiet=True)

    def _cats(self):
        return {self.t.item(i, 0).text(): self.t.item(i, 1).text() for i in range(self.t.rowCount())}

    def _fill_rates(self, rates, source):
        n = 0
        for i in range(self.t.rowCount()):
            code = self.t.item(i, 0).text()
            if code in rates:
                self.t.item(i, 3).setText(f"{rates[code]:g}")
                self.t.item(i, 3).setBackground(QColor("#DFF3E4"))
                n += 1
        self.note.setText(T(f"{source}: เติมอายุให้ {n} ประเภท (สีเขียว) — ตรวจกับประกาศก่อนบันทึก")
                          if n else T(f"{source}: ไม่พบอายุของประเภทใด — กรอกเอง หรือวางตารางจาก Excel "
                                      "(คอลัมน์ รหัส/ชื่อประเภท และอายุ (ปี))"))
        return n

    def _read_file(self, quiet=False):
        import tempfile
        r = self.s.one("SELECT filename, data FROM life_notices WHERE id=?", (self.nid,))
        if not r or not r["data"]:
            return 0
        suffix = Path(r["filename"] or "x.pdf").suffix or ".pdf"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(bytes(r["data"]))
            tmp = f.name
        try:
            text = LC.notice_text(tmp, maxpages=40)
        finally:
            Path(tmp).unlink(missing_ok=True)
        if not text.strip():
            self.note.setText(T("ไฟล์ประกาศเป็นภาพสแกน อ่านตัวอักษรไม่ได้ — กรอกอายุในช่องสีเหลือง หรือกด "
                                "«วางจากตาราง» (คัดลอกตารางประเภท/อายุจาก Excel)"))
            return 0
        return self._fill_rates(LC.parse_notice_rates(text, self._cats()), "อ่านจากไฟล์ประกาศ")

    def _paste(self):
        from PySide6.QtWidgets import QApplication
        text = QApplication.clipboard().text()
        if not text.strip():
            return QMessageBox.information(self, PRODUCT_TH, T("คัดลอกตาราง (รหัสหรือชื่อประเภท และอายุ (ปี)) จาก Excel ก่อน"))
        self._fill_rates(LC.parse_notice_rates(text, self._cats()), "วางจากตาราง")

    def _before(self, n) -> dict:
        """อายุที่ใช้บังคับก่อนฉบับนี้ (จากฉบับก่อนหน้า) → {code: (life, notice)}."""
        ns = [x for x in self.s.notices_status() if (x["notice_date"] or "", x["id"]) < (n["notice_date"] or "", n["id"])]
        start = max((i for i, x in enumerate(ns) if (x["mode"] or "replace") == "replace"), default=0)
        out = {}
        for x in ns[start:]:
            for r in self.s.notice_lives(x["id"]):
                out[r["code"]] = (r["life_years"], x)
        return out

    def _copy(self):
        for i in range(self.t.rowCount()):
            if not self.t.item(i, 3).text().strip():
                txt = self.t.item(i, 2).text()
                if txt != "–":
                    self.t.item(i, 3).setText(txt.split(" ")[0])

    def rows(self):
        out = []
        for i in range(self.t.rowCount()):
            v = self.t.item(i, 3).text().strip()
            if not v:
                continue
            try:
                life = float(v)
            except ValueError:
                raise ValueError(T(f"อายุของรหัส {self.t.item(i, 0).text()} ไม่ใช่ตัวเลข: {v}")) from None
            out.append((self.t.item(i, 0).text(), self.t.item(i, 1).text(), life))
        return out

    def save(self):
        try:
            rows = self.rows()
        except ValueError as e:
            return QMessageBox.warning(self, PRODUCT_TH, str(e))
        if not rows and QMessageBox.question(self, PRODUCT_TH, T(
                "ยังไม่มีอายุการใช้งานในฉบับนี้ — ประกาศฉบับนี้จะยังไม่มีผลกับรายการใด (ใช้ฉบับเดิมทั้งหมด)\n"
                "บันทึกทั้งที่ว่างหรือไม่?")) != QMessageBox.Yes:
            return
        self.s.set_notice_lives(self.nid, rows)
        self.accept()


class NoticesDialog(QDialog):
    """ประกาศทุกฉบับ: ความสัมพันธ์ สถานะ อัตรา — เปิดไฟล์ แก้อัตรา พิมพ์ตารางเทียบ."""

    HEAD = ["ชื่อประกาศ", "ลงวันที่", "ความสัมพันธ์กับฉบับเดิม", "สถานะ", "จำนวนอัตรา"]

    def __init__(self, parent, store):
        super().__init__(parent)
        self.s = store
        self.setWindowTitle(T("ประกาศกำหนดอายุการใช้งาน — ทุกฉบับ"))
        lay = QVBoxLayout(self)
        h = QLabel(T("อายุที่ใช้บังคับ = ฉบับล่าสุดที่ «ยกเลิกประกาศเดิม» แล้วซ้อนด้วยฉบับ «แก้ไขเพิ่มเติม» ที่ออกภายหลัง "
                     "ทุกฉบับเก็บไฟล์และอัตราไว้ดู/อ้างอิงได้ · หมายเหตุในตารางประเภทบอกฉบับที่ใช้อ้างอิงทุกรายการ"))
        h.setWordWrap(True)
        h.setStyleSheet(f"color:{MUTED}")
        lay.addWidget(h)
        self.t = table(self.HEAD, stretch=3)
        self.t.setWordWrap(True)
        self.t.doubleClicked.connect(lambda *_: self.rates())
        lay.addWidget(self.t, 1)
        row = QHBoxLayout()
        for txt, fn in (("เปิดไฟล์ประกาศ", self.open_file), ("ดู/แก้อัตราในฉบับนี้…", self.rates),
                        ("เปลี่ยนความสัมพันธ์…", self.edit), ("ลบ (เฉพาะฉบับที่แนบผิดล่าสุด)", self.delete),
                        ("พิมพ์ตารางเทียบทุกฉบับ", self.print_cmp)):
            b = QPushButton(T(txt))
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        c = QPushButton(T("ปิด"))
        c.clicked.connect(self.accept)
        row.addWidget(c)
        lay.addLayout(row)
        self.refresh()
        fit_to_screen(self, px(1700), px(800))

    def refresh(self):
        ns = self.s.notices_status()
        fill(self.t, [[f"ฉบับที่ {i} · {n['title']}", TD.thai(n["notice_date"], False),
                       MODE_TXT.get(n["mode"] or "replace", "") + (f"\n«{n['evidence']}»" if n["evidence"] else ""),
                       n["status"], n["rows"]] for i, n in enumerate(ns, 1)], ids=[n["id"] for n in ns])
        for i, n in enumerate(ns):
            self.t.item(i, 3).setForeground(QColor("#B26A00" if n["active"] and not n["rows"] else
                                                   "#1E7B3A" if n["active"] else "#B03A2E"))
        w = max(self.t.viewport().width(), self.width() - px(60))
        hh = self.t.horizontalHeader()
        for c, f in ((0, 0.34), (1, 0.11), (2, 0.24), (4, 0.07)):  # ข้อความยาวตัดบรรทัด ไม่ต้องเลื่อนซ้ายขวา
            hh.setSectionResizeMode(c, hh.ResizeMode.Interactive)
            self.t.setColumnWidth(c, int(w * f))
        hh.setSectionResizeMode(3, hh.ResizeMode.Stretch)
        self.t.resizeRowsToContents()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def _cur(self):
        nid = selected_id(self.t)
        if nid is None:
            QMessageBox.information(self, PRODUCT_TH, T("เลือกประกาศก่อน"))
        return nid

    def open_file(self):
        nid = self._cur()
        if nid is None:
            return
        n = next(x for x in self.s.notices() if x["id"] == nid)
        out = self.s.attachment_file("n", nid) if hasattr(self.s, "attachment_file") else None
        if out is None:
            out = Path(tempfile.gettempdir()) / (n["filename"] or f"notice_{nid}.pdf")
            out.write_bytes(self.s.notice_data(nid))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out)))

    def rates(self):
        nid = self._cur()
        if nid is not None and NoticeRatesDialog(self, self.s, nid).exec():
            self.s.apply_notices()
            self.refresh()

    def edit(self):
        nid = self._cur()
        if nid is None:
            return
        n = self.s.one("SELECT * FROM life_notices WHERE id=?", (nid,))
        dlg = FormDialog(self, T("ประกาศ"), [("title", "ชื่อประกาศ", "text"), ("notice_date", "ลงวันที่", "date"),
                                             ("mode", "ความสัมพันธ์กับฉบับเดิม", "combo", LC.MODES),
                                             ("evidence", "ข้อความในประกาศที่อ้างอิง", "text"), ("note", "หมายเหตุ", "text")],
                         dict(n))
        if dlg.exec():
            v = dlg.values()
            self.s.run("UPDATE life_notices SET title=?, notice_date=?, mode=?, evidence=?, note=? WHERE id=?",
                       (v["title"], v["notice_date"], v["mode"], v["evidence"], v["note"], nid))
            self.s.apply_notices()
            self.refresh()

    def delete(self):
        nid = self._cur()
        if nid is None:
            return
        ok, why = self.s.notice_deletable(nid)
        if not ok:
            return QMessageBox.information(self, PRODUCT_TH, T(why))
        if QMessageBox.question(self, PRODUCT_TH, T("ลบประกาศที่แนบล่าสุด (แนบผิด) และอัตราของฉบับนี้?\n"
                                                    "ประกาศฉบับเดิมทั้งหมดยังเก็บไว้ตรวจสอบ")) == QMessageBox.Yes:
            self.s.delete_notice(nid)
            self.s.apply_notices()
            self.refresh()

    def print_cmp(self):
        from .app import save_report
        save_report(self, compare_report(self.s))


def attach_new_notice(parent, store) -> bool:
    """แนบประกาศใหม่: อ่านว่ายกเลิกฉบับเดิมหรือไม่ → ยืนยัน → กรอกอัตราของฉบับนี้ → ปรับตามประกาศทุกฉบับที่ใช้บังคับ."""
    path, _ = QFileDialog.getOpenFileName(parent, T("แนบประกาศกำหนดอายุการใช้งาน"), "",
                                          "PDF / รูปภาพ / Word (*.pdf *.png *.jpg *.jpeg *.doc *.docx)")
    if not path:
        return False
    mode, ev = LC.detect_mode(LC.notice_text(path))
    found = (T("โปรแกรมอ่านพบข้อความ: «") + ev + "» → " + T(MODE_TXT[mode])) if mode else \
        T("อ่านข้อความในไฟล์ไม่ได้หรือไม่พบคำว่า «ยกเลิก» — ตั้งเป็น «ไม่ยกเลิกประกาศเดิม»: รายการที่ตรงกับฉบับใหม่"
          "ใช้ฉบับใหม่ รายการที่ไม่มีในฉบับใหม่ใช้ประกาศเดิมต่อไปจนกว่าจะยกเลิก (เปลี่ยนได้ในหน้าถัดไป)")
    QMessageBox.information(parent, PRODUCT_TH, T("ตรวจประกาศใหม่ว่ายกเลิกประกาศเดิมหรือไม่") + "\n\n" + found)
    dlg = FormDialog(parent, T("ประกาศกำหนดอายุการใช้งานและค่าเสื่อมราคา"),
                     [("title", "ชื่อประกาศ", "text"), ("date", "ลงวันที่", "date"),
                      ("mode", "ความสัมพันธ์กับประกาศเดิม", "combo", LC.MODES),
                      ("evidence", "ข้อความในประกาศที่อ้างอิง (เช่น «ให้ยกเลิกประกาศ…»)", "text"),
                      ("note", "หมายเหตุ", "text")],
                     dict(title=Path(path).stem, mode=mode or "amend", evidence=ev, note=""))
    if not dlg.exec():
        return False
    v = dlg.values()
    nid = store.attach_notice(v["title"], v["date"], path, note=v["note"], mode=v["mode"], evidence=v["evidence"])
    if NoticeRatesDialog(parent, store, nid).exec():
        store.apply_notices()
        if QMessageBox.question(parent, PRODUCT_TH, T("ปรับอายุครุภัณฑ์ทุกรายการตามประกาศที่ใช้บังคับ (เดิม + ใหม่) เลยไหม?")) \
                == QMessageBox.Yes:
            n = store.reapply_lives()
            QMessageBox.information(parent, PRODUCT_TH, T(f"ปรับแล้ว — ครุภัณฑ์เปลี่ยนอายุ {n:,} รายการ"))
    return True
