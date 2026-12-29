# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""หน้าต่าง «ผังเมืองและข้อกำหนดที่ดิน» (owner 29 Dec): the province's documents with their state, the parcel's colour
and the building's use, the parcel's E N Z, the findings with their articles; the LandsMaps page opened in the user's
own browser and its «ค่าพิกัดแปลง» pasted back; a new notice added (cancelling or amending the old ones)."""
from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTextEdit, QVBoxLayout,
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
        if province:
            self.prov.setCurrentIndex(max(0, self.prov.findData(province)))
        f.addRow("จังหวัด", self.prov)
        self.colour = QComboBox()
        f.addRow("ที่ดินสี (ตามแผนที่ผังเมือง)", self.colour)
        self.use = QComboBox()
        for u in Z.USES:
            self.use.addItem(u, u)
        f.addRow("ประเภทอาคารที่จะสร้าง", self.use)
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
        self._province()

    def province(self) -> str:
        return self.prov.currentData() or ""

    def _province(self, _i=None):
        p = self.province()
        self.colour.blockSignals(True)
        self.colour.clear()
        for z in Z.plan_zones(p):
            self.colour.addItem(f"{z['colour']} — {z['name']}", z["colour"])
        self.colour.blockSignals(False)
        lines = []
        for d in Z.documents(p):
            lines.append(f"[{d['state']}] {d['title']} · {d.get('gazette', '')}"
                         + (f" · {d['why']}" if d.get("why") else "") + (" · (เพิ่มโดยผู้ใช้)" if d["origin"] == "ผู้ใช้" else ""))
        self.docs.setPlainText("\n".join(lines) or f"ยังไม่มีประกาศของจังหวัด{p}ในโปรแกรม — กด «เพิ่ม/อัปเดตประกาศ»")
        self.update_view()

    def update_view(self):
        p = self.province()
        h = self.height.value() or None
        res = Z.check(p, self.colour.currentData() or "", self.use.currentData() or "", height=h,
                      shore_m=self.shore.value() or None, z_msl=self.z.value() or None,
                      city=self.city.currentData() or "")
        mark = {"ห้าม": "✗", "ได้": "✓", "ตรวจ": "⚠", "ข้อมูล": "•"}
        lines = [f"{mark.get(s, '•')} {t}" for s, t in res]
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
