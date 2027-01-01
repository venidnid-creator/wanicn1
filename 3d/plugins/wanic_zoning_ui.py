# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""หน้าต่าง «ผังเมืองและข้อกำหนดที่ดิน» (owner 29 Dec): the province's documents with their state, the parcel's colour
and the building's use, the parcel's E N Z, the findings with their articles; the LandsMaps page opened in the user's
own browser and its «ค่าพิกัดแปลง» pasted back; a new notice added (cancelling or amending the old ones)."""
from __future__ import annotations

import os

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMenu, QMessageBox, QPushButton, QTextEdit, QVBoxLayout,
)

from core import wanic_zoning as Z

TITLE = "ผังเมืองและข้อกำหนดที่ดิน"


def _spin(lo, hi, val, dec=2, suffix=" ม."):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setValue(val)
    w.setSuffix(suffix)
    w.setSpecialValueText("—")
    return w


class ZoningDialog(QDialog):
    def __init__(self, parent=None, province: str = "", e=None, n=None, z=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(760, 640)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.prov = QComboBox()
        try:
            from core import wanic_seismic_map as SM
            names = SM.provinces()
        except Exception:                                   # noqa: BLE001
            names = Z.provinces()
        for p in names:
            self.prov.addItem(p + (" ✓ มีประกาศในโปรแกรม" if p in Z.provinces() else ""), p)
        province = province or Z.chosen_province()          # the province the user set (owner 29 Dec «ให้ตั้งค่า»)
        if province:
            self.prov.setCurrentIndex(max(0, self.prov.findData(province)))
        prow = QHBoxLayout()
        prow.addWidget(self.prov, 1)
        self.keep = QCheckBox("ตั้งเป็นจังหวัดที่ใช้งาน")
        self.keep.setToolTip("จำจังหวัดนี้ไว้ — เปิดครั้งต่อไปโปรแกรมโหลดเฉพาะข้อมูลของจังหวัดนี้ และตรวจประกาศใหม่ทุก 7 วัน")
        self.keep.setChecked(bool(province) and province == Z.chosen_province())
        self.keep.toggled.connect(lambda on: Z.set_province(self.province() if on else ""))
        prow.addWidget(self.keep)
        f.addRow("จังหวัด", prow)
        self.area = QComboBox()                              # a province with several plans (owner 31 Dec: ยะลา)
        self.area.setToolTip("จังหวัดนี้มีผังเมืองรวมหลายฉบับ แต่ละฉบับใช้คนละพื้นที่ — เลือกผังที่แปลงที่ดินตั้งอยู่")
        self.area_label = QLabel("ผังเมืองรวม (พื้นที่)")
        f.addRow(self.area_label, self.area)
        self.area.currentIndexChanged.connect(lambda _i: self._fill_colours())
        self.colour = QComboBox()
        f.addRow("ที่ดินสี (ตามแผนที่ผังเมือง)", self.colour)
        self.use = QComboBox()
        for u in Z.USES:
            self.use.addItem(u, u)
        f.addRow("ประเภทอาคารที่จะสร้าง", self.use)
        # the notice's factory table (บัญชีท้ายประกาศ): type words or ลำดับที่, the class, the land's area number
        frow = QHBoxLayout()
        self.factory = QLineEdit()
        self.factory.setPlaceholderText("ประเภทโรงงาน เช่น น้ำแข็ง · ลำดับ 12 (3)")
        self.fclass = QComboBox()
        for t_, d_ in (("ทุกจำพวก", 0), ("จำพวกที่ 1", 1), ("จำพวกที่ 2", 2), ("จำพวกที่ 3", 3)):
            self.fclass.addItem(t_, d_)
        self.plot_no = QLineEdit()
        self.plot_no.setPlaceholderText("บริเวณหมายเลข เช่น 1.12")
        self.plot_no.setMaximumWidth(150)
        for w_ in (self.factory, self.fclass, self.plot_no):
            frow.addWidget(w_)
        self.factory_label = QLabel("ประเภทโรงงาน")
        f.addRow(self.factory_label, frow)
        self.height = _spin(0.0, 300.0, 0.0)
        f.addRow("ความสูงอาคาร", self.height)
        row = QHBoxLayout()
        self.e = _spin(0.0, 9_999_999.0, float(e or 0.0), 2, "")
        self.n = _spin(0.0, 9_999_999.0, float(n or 0.0), 2, "")
        self.z = _spin(-50.0, 3000.0, float(z or 0.0), 2, " ม.")
        for lab, w in (("E", self.e), ("N", self.n), ("Z (รทก.)", self.z)):
            row.addWidget(QLabel(lab))
            row.addWidget(w, 1)
        f.addRow("พิกัดแปลง UTM", row)
        self.shore = _spin(0.0, 50_000.0, 0.0)
        f.addRow("ระยะจากแนวชายฝั่งทะเล", self.shore)
        self.city = QComboBox()
        for k_, t_ in (("", "— ไม่อยู่ในเขตเทศบาลนครที่ประกาศกำหนด —"), ("ก", "เขตอนุรักษ์/ย่านอาคารเก่า"),
                       ("ข", "เขตหนาแน่นมาก"), ("ค", "เขตหนาแน่นสูงมาก")):
            self.city.addItem(t_, k_)
        f.addRow("เขตในเมือง (ตามแนวเขตในประกาศ)", self.city)
        self.env_box = QComboBox()                           # an environmental notice of areas on its map (พังงา 2568)
        self.env_label = QLabel("บริเวณ (เขตคุ้มครองสิ่งแวดล้อม)")
        f.addRow(self.env_label, self.env_box)
        self.env_box.currentIndexChanged.connect(lambda _i: self.update_view())
        lm = QHBoxLayout()
        self.paste = QLineEdit()
        self.paste.setPlaceholderText("วาง «ค่าพิกัดแปลง» จาก LandsMaps เช่น 8.03380725,98.33003732")
        openb = QPushButton("🌐 เปิด LandsMaps")
        openb.setToolTip("เปิดเว็บกรมที่ดินในเบราว์เซอร์ — เลือกจังหวัด อำเภอ ใส่เลขโฉนด กดค้นหา แล้วคัดลอก «ค่าพิกัดแปลง»"
                         " · เปิดชั้นข้อมูล «ผังเมือง» เพื่อดูสีของที่ดิน")
        openb.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(Z.LANDSMAPS)))
        useb = QPushButton("ใช้พิกัดนี้")
        useb.clicked.connect(self.use_paste)
        lm.addWidget(openb)
        lm.addWidget(self.paste, 1)
        lm.addWidget(useb)
        f.addRow("โฉนด → ตำแหน่ง", lm)
        v.addLayout(f)
        self.docs = QTextEdit()
        self.docs.setReadOnly(True)
        self.docs.setMaximumHeight(130)
        v.addWidget(QLabel("ประกาศ/กฎกระทรวงของจังหวัด (ใหม่ก่อน)"))
        v.addWidget(self.docs)
        self.out = QTextEdit()
        self.out.setReadOnly(True)
        v.addWidget(QLabel("ผลการตรวจ"))
        v.addWidget(self.out, 1)
        b = QHBoxLayout()
        find = QPushButton("🔎 ค้นหาประกาศจากอินเทอร์เน็ต")
        find.setToolTip("ค้นเอกสารผังเมืองของจังหวัดนี้จากระบบค้นเอกสารกรมโยธาธิการและผังเมือง และเปิดหน้าค้นหา"
                        "ราชกิจจานุเบกษาในเบราว์เซอร์ (เว็บราชกิจจาฯ ให้คนยืนยันตัว โปรแกรมจึงไม่ดาวน์โหลดเอง) "
                        "— ได้ไฟล์ PDF แล้วกด «นำเข้าประกาศ (PDF)»")
        find.clicked.connect(self.find_online)
        b.addWidget(find)
        imp = QPushButton("📄 นำเข้าประกาศ (PDF)…")
        imp.setToolTip("อ่านกฎกระทรวงผังเมืองรวม/ประกาศเขตคุ้มครองสิ่งแวดล้อมที่ดาวน์โหลดมา: ชื่อ เล่ม/ตอน วันที่ "
                       "อายุ และทุกสีของที่ดิน (การใช้ประโยชน์หลัก สัดส่วนอื่น ข้อห้าม พร้อมเลขข้อ) "
                       "— ถ้าประกาศใหม่ยกเลิกฉบับเดิม ฉบับเดิมเป็น «ยกเลิก» ถ้าไม่ ใช้ร่วมกัน")
        imp.clicked.connect(self.import_pdf)
        b.addWidget(imp)
        add = QPushButton("➕ เพิ่ม/อัปเดตประกาศ…")
        add.clicked.connect(self.add_doc)
        b.addWidget(add)
        b.addStretch(1)
        v.addLayout(b)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        v.addWidget(bb)
        self.lat_lon = None
        self.prov.currentIndexChanged.connect(self._province)
        for w in (self.colour, self.use, self.city):
            w.currentIndexChanged.connect(lambda _i: self.update_view())
        for w in (self.height, self.z, self.shore):
            w.valueChanged.connect(lambda _v: self.update_view())
        self.fclass.currentIndexChanged.connect(lambda _i: self.update_view())
        for w in (self.factory, self.plot_no):
            w.textChanged.connect(lambda _t: self.update_view())
        self.env_no = ""
        self.where = {}
        for w in (self.e, self.n):
            w.valueChanged.connect(lambda _v: self.locate())
        self._province()
        self.locate()
        if self.keep.isChecked() and Z.search_due(self.province()) and not os.environ.get("WANIC_OFFLINE"):
            self._check_later()                              # the weekly check for a new notice, not in the way

    def _check_later(self):
        """The weekly search in the background (review 1 Jan: a slow site held the window shut): a new notice is
        told when the answer comes."""
        import threading
        from PySide6.QtCore import QTimer
        p = self.province()
        box = {}
        threading.Thread(target=lambda: box.setdefault("res", Z.search_online(p, timeout=6.0)), daemon=True).start()
        self._poll = QTimer(self)

        def tick():
            if "res" not in box:
                return
            self._poll.stop()
            new = box["res"].get("new") or []
            if new and self.isVisible():
                QMessageBox.information(self, TITLE, f"มีเอกสารผังเมืองใหม่ของจังหวัด{p} {len(new)} รายการ:\n"
                                        + "\n".join(i["title"] for i in new[:8]))
        self._poll.timeout.connect(tick)
        self._poll.start(500)

    def find_online(self, quiet=False):
        p = self.province()
        if not p:
            return
        res = Z.search_online(p, timeout=6.0 if quiet else 20.0)
        lines = []
        if res["error"]:
            lines.append(f"⚠ {res['error']} (ไม่มีอินเทอร์เน็ต หรือเว็บไม่ตอบ)")
        for it in res["items"]:
            lines.append(("🆕 " if it in res["new"] else "• ") + f"{it['title']} · {it['date']} · {it['url']}")
        if not res["items"] and not res["error"]:
            lines.append(f"ระบบค้นเอกสารกรมโยธาฯ ไม่มีเอกสารที่ระบุจังหวัด{p} — ใช้ลิงก์ค้นหาราชกิจจานุเบกษาด้านล่าง")
        if quiet:
            if res["new"]:
                QMessageBox.information(self, TITLE, f"มีเอกสารผังเมืองใหม่ของจังหวัด{p} {len(res['new'])} รายการ:\n"
                                        + "\n".join(i["title"] for i in res["new"][:8]))
            return
        menu = QMenu(self)
        for lab, url in Z.search_links(p):
            menu.addAction(f"🌐 {lab}", lambda u=url: QDesktopServices.openUrl(QUrl(u)))
        for it in res["items"][:10]:
            if it["url"]:
                menu.addAction(f"📄 {it['title'][:60]}", lambda u=it["url"]: QDesktopServices.openUrl(QUrl(u)))
        QMessageBox.information(self, TITLE, "\n".join(lines) + "\n\nเลือกหน้าที่จะเปิดจากเมนูถัดไป "
                                "แล้วบันทึกไฟล์ PDF ของประกาศ จากนั้นกด «นำเข้าประกาศ (PDF)»")
        menu.exec(self.cursor().pos())

    def import_pdf(self):
        p = self.province()
        path, _f = QFileDialog.getOpenFileName(self, "เลือกไฟล์ประกาศ (PDF)", "", "PDF (*.pdf)")
        if not path:
            return
        try:
            r = Z.import_notice(p, path)
        except Exception as e:                              # noqa: BLE001 - a broken file
            QMessageBox.warning(self, TITLE, f"อ่านไฟล์ไม่ได้: {e}")
            return
        d, info = r["doc"], r["info"]
        msg = [f"นำเข้า: {d['title'] or d['id']}", f"ราชกิจจานุเบกษา {d.get('gazette') or '—'} · "
               f"ประกาศ {info['published'] or '—'} · ใช้บังคับ {d.get('effective') or '—'} · สิ้นสุด {d.get('expires') or '—'}",
               f"สีของที่ดินที่อ่านได้: {len(r['zones'])} สี"]
        if d.get("cancels"):
            msg.append("ยกเลิกฉบับเดิม: " + ", ".join(d["cancels"]))
        elif d.get("amends"):
            msg.append("ใช้ร่วม/ปรับปรุงฉบับเดิม: " + ", ".join(d["amends"]))
        msg += [f"⚠ {w}" for w in r["warn"]]
        QMessageBox.information(self, TITLE, "\n".join(msg))
        self._province()

    def province(self) -> str:
        return self.prov.currentData() or ""

    def _province(self, _i=None):
        p = self.province()
        self.area.blockSignals(True)
        self.area.clear()
        areas = Z.plan_areas(p)
        for a in areas:
            self.area.addItem(f"ผังเมืองรวม{a}" if a else "ผังเมืองรวมของจังหวัด", a)
        self.area.blockSignals(False)
        many = len(areas) > 1
        self.area.setVisible(many)
        self.area_label.setVisible(many)
        self._fill_colours(update=False)
        self.env_box.blockSignals(True)
        self.env_box.clear()
        ezs = [z for z in Z.env_zones(p) if z.get("map")]
        self.env_box.addItem("— ยังไม่ทราบบริเวณ (แสดงทุกบริเวณ) —", "")
        for z in ezs:
            self.env_box.addItem(f"บริเวณที่ {z['no']} — {str(z.get('rule', ''))[:60]}", str(z["no"]))
        self.env_box.blockSignals(False)
        self.env_box.setVisible(bool(ezs))
        self.env_label.setVisible(bool(ezs))
        lines = []
        for d in Z.documents(p):
            lines.append(f"[{d['state']}] {d['title']} · {d.get('gazette', '')}"
                         + (f" · {d['why']}" if d.get("why") else "") + (" · (เพิ่มโดยผู้ใช้)" if d["origin"] == "ผู้ใช้" else ""))
        self.docs.setPlainText("\n".join(lines) or f"ยังไม่มีประกาศของจังหวัด{p}ในโปรแกรม — กด «เพิ่ม/อัปเดตประกาศ»")
        self.update_view()

    def _fill_colours(self, update=True):
        p = self.province()
        self.colour.blockSignals(True)
        self.colour.clear()
        zs = Z.plan_zones(p, self.area.currentData() if self.area.count() else None)
        for z in zs:
            dup = sum(1 for y in zs if y["colour"] == z["colour"]) > 1       # ช. 1 / ช. 2 … on one colour
            self.colour.addItem(f"{z['colour']} — {z['name']}" + (f" · บริเวณ {z['areas']}" if dup and z.get("areas") else ""),
                                f"{z['colour']}|{z['areas']}" if dup else z["colour"])
        self.colour.blockSignals(False)
        if update:
            self.update_view()

    def locate(self):
        """E N → the colour, the environmental area, the distance to the shore read from the maps of the notices
        (Z.locate); the user can still change each one."""
        p = self.province()
        self.where = Z.locate(p, self.e.value() or None, self.n.value() or None)
        w = self.where
        self.env_no = w.get("env_no") or ""
        for box, val in ((self.colour, w.get("colour")), (self.city, w.get("city"))):
            if val is not None:
                i = box.findData(val)
                if i >= 0:
                    box.blockSignals(True)
                    box.setCurrentIndex(i)
                    box.blockSignals(False)
        if w.get("shore_m") is not None:
            self.shore.blockSignals(True)
            self.shore.setValue(round(float(w["shore_m"]), 0))
            self.shore.blockSignals(False)
        self.update_view()

    def update_view(self):
        p = self.province()
        h = self.height.value() or None
        res = Z.check(p, self.colour.currentData() or "", self.use.currentData() or "", height=h,
                      shore_m=self.shore.value() or None, z_msl=self.z.value() or None,
                      city=self.city.currentData() or "",
                      env_no=(self.env_box.currentData() if self.env_box.isVisibleTo(self) else "") or getattr(self, "env_no", ""),
                      area=self.area.currentData() if self.area.count() else None)
        area_ = self.area.currentData() if self.area.count() else None
        fl_ = Z.factory_list(p, area_)
        on_ = bool(fl_) and (self.use.currentData() or "") == "โรงงาน"
        for w_ in (self.factory, self.fclass, self.plot_no, self.factory_label):
            w_.setVisible(on_)
        if on_ and (self.factory.text().strip() or self.plot_no.text().strip()):
            res = list(res) + Z.factory_check(p, self.colour.currentData() or "", self.factory.text(),
                                              self.fclass.currentData() or None, self.plot_no.text().strip(), area_)
        mark = {"ห้าม": "✗", "ได้": "✓", "ตรวจ": "⚠", "ข้อมูล": "•"}
        lines = [f"{mark.get(s, '•')} {t}" for s, t in res]
        w = getattr(self, "where", {}) or {}
        if w.get("colour") or w.get("env_label"):
            got = []
            if w.get("colour"):
                got.append(f"ที่ดิน{w['colour']} ({w['plan_doc']})")
            if w.get("env_label"):
                got.append(f"บริเวณที่ {w['env_label']} ({w['env_doc']})")
            if w.get("shore_m") is not None:
                got.append(f"ห่างแนวชายฝั่งทะเลประมาณ {w['shore_m']:,.0f} ม.")
            lines.insert(0, "• จากแผนที่ท้ายประกาศ: " + " · ".join(got))
        for t in w.get("notes") or []:
            lines.insert(1 if lines else 0, f"⚠ {t}")
        if self.lat_lon:
            lines.insert(0, f"• ตำแหน่งจาก LandsMaps: {self.lat_lon[0]:.6f}, {self.lat_lon[1]:.6f}")
        self.out.setPlainText("\n".join(lines))

    def use_paste(self):
        ll = Z.parse_landsmaps(self.paste.text())
        if ll is None:
            QMessageBox.information(self, TITLE, "อ่านค่าพิกัดไม่ได้ — คัดลอก «ค่าพิกัดแปลง» จาก LandsMaps "
                                                 "(ละติจูด,ลองจิจูด) มาวาง")
            return
        self.lat_lon = ll
        try:
            from georef.datum import utm_forward, zone_for_lon
            zone = zone_for_lon(ll[1])
            e, n = utm_forward(ll[0], ll[1], zone)[:2]
            self.e.setValue(e)
            self.n.setValue(n)
        except Exception:                                   # noqa: BLE001 — the lat/lon is shown all the same
            pass
        self.update_view()

    def add_doc(self):
        dl = QDialog(self)
        dl.setWindowTitle("เพิ่ม/อัปเดตประกาศ")
        f = QFormLayout(dl)
        kind = QComboBox()
        for k in ("ผังเมืองรวม", "เขตคุ้มครองสิ่งแวดล้อม", "ข้อบัญญัติท้องถิ่น/ควบคุมอาคาร"):
            kind.addItem(k, k)
        title = QLineEdit()
        gaz = QLineEdit()
        eff = QLineEdit()
        eff.setPlaceholderText("ปปปป-ดด-วว (ค.ศ.) เช่น 2024-12-15")
        exp = QLineEdit()
        exp.setPlaceholderText("ปปปป-ดด-วว (ค.ศ.) — ว่างได้")
        cancels = QCheckBox("ฉบับใหม่ยกเลิกฉบับเดิม (ไม่ติ๊ก = ใช้ร่วม/ปรับปรุงฉบับเดิม)")
        cancels.setChecked(True)
        for lab, w in (("ชนิด", kind), ("ชื่อประกาศ", title), ("ราชกิจจานุเบกษา", gaz), ("ใช้บังคับตั้งแต่", eff),
                       ("สิ้นสุด", exp)):
            f.addRow(lab, w)
        f.addRow(cancels)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dl.accept)
        bb.rejected.connect(dl.reject)
        f.addRow(bb)
        if dl.exec() != QDialog.Accepted or not title.text().strip():
            return
        d = Z.add_document(self.province(), {"kind": kind.currentData(), "title": title.text().strip(),
                                             "id": title.text().strip(), "gazette": gaz.text().strip(),
                                             "effective": eff.text().strip(), "expires": exp.text().strip() or None,
                                             "status": "ใช้บังคับ"}, cancels.isChecked())
        QMessageBox.information(self, TITLE, ("ยกเลิกฉบับเดิม: " + ", ".join(d.get("cancels") or []) if cancels.isChecked()
                                              else "ใช้ร่วมกับ: " + ", ".join(d.get("amends") or [])) or "บันทึกแล้ว")
        self._province()
