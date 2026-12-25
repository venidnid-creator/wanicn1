# SPDX-License-Identifier: GPL-3.0-or-later
"""หน้าต่างแฟ้มเอกสารการจัดหา (เจ้าของ 22 ธ.ค. 2569):

* «ข้อมูลเอกสาร» — กรอกข้อมูลเพิ่มเติมตามหนังสือสั่งการ แยกแท็บตามขั้นตอน 1 → 6 ทุกช่องมีค่าเริ่มต้นและที่มา
* «แฟ้มเอกสาร (สารบัญ)» — รายการเอกสารเรียงตามขั้นตอน สถานะ เปิดแก้ไขได้เหมือน Word รวมเล่มพร้อมปกและสารบัญ
* ตัวแก้ไขเอกสาร — ตัวหนา เอียง ขีดเส้นใต้ จัดซ้าย/กลาง/ขวา/เต็มแนว ขนาดตัวอักษร ย่อหน้า ตาราง ขึ้นหน้าใหม่;
  บันทึกฉบับแก้ไขไว้กับงานนั้น พิมพ์ PDF / ส่งออก Word ได้ «สร้างใหม่จากข้อมูล» กลับไปใช้ข้อมูลล่าสุด
"""
from __future__ import annotations

import json
import re

from PySide6.QtCore import QDate, QMarginsF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QAction, QDesktopServices, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextTableFormat)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QScrollArea, QTabWidget, QTableWidget,
                               QTableWidgetItem, QTextEdit, QToolBar, QVBoxLayout, QWidget, QFrame)

from . import casefile as CF
from . import thaidate as TD
from .i18n import T
from .reports import Report
from .widgets import MUTED, FlowRow, FormDialog, ThaiDateEdit, error, fit_to_screen, number_rows, pt, px

PRODUCT_TH = "พัสดุเวนิช"


class HtmlReport(Report):
    """เอกสารที่ผู้ใช้แก้ไขเอง (HTML ทั้งฉบับ) — ใช้ to_pdf / to_docx ได้เหมือนรายงานอื่น."""

    def __init__(self, store, title, html, landscape=False):
        super().__init__(store, title, "", landscape)
        self._html = html
        if "font-size:29pt" in html.replace(" ", "") and "บันทึกข้อความ" in html:   # บันทึกข้อความ → ขอบงานสารบรรณ
            self.base_pt, self.margins_mm = 16, (30, 15, 20, 20)

    def html(self) -> str:
        return self._html


def _safe_name(s):
    return re.sub(r'[\\/:*?"<>|]', "", s).replace(" ", "_")[:80]


# =============================================================== ช่องวันที่ที่เว้นว่างได้
class OptDate(QWidget):
    def __init__(self, iso):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.on = QCheckBox(T("ระบุ"))
        self.d = ThaiDateEdit(iso or None)
        self.on.setChecked(bool(iso))
        self.d.setEnabled(bool(iso))
        self.on.toggled.connect(self.d.setEnabled)
        h.addWidget(self.on)
        h.addWidget(self.d, 1)

    def iso(self):
        return self.d.iso() if self.on.isChecked() else ""


# =============================================================== ข้อมูลเอกสาร (แยกแท็บตามขั้นตอน)
SRC = [("ใน", "บุคคลในหน่วยงาน"), ("นอก", "บุคคลภายนอก (ต้องมีเหตุผลความจำเป็น ข้อ 26)")]


def _extra_tabs(case):
    """แท็บจากชุดตัวอย่าง 25 ธ.ค. 2569: คณะกรรมการ · ตรวจรับ · ต่อรองราคา · งานซ่อม."""
    from . import casefile_extra as CX
    mem = "รายชื่อ (บรรทัดละคน: ชื่อ|ตำแหน่ง|หน้าที่ — หน้าที่ว่าง = ประธานกรรมการ/กรรมการ ตามลำดับ)"
    tabs = [
        ("คณะกรรมการ Spec/TOR · ราคากลาง", "ระเบียบฯ ข้อ 21 — เลือก «คณะกรรมการ» แล้วแฟ้มจะมีคำสั่งแต่งตั้ง "
         "บันทึกขอเชิญประชุม (ลงนามรับทราบ) รายงานการประชุม และบันทึกรายงานผลลงชื่อครบทุกคน", [
            ("tor_mode", "ผู้จัดทำ Spec/TOR และราคากลาง", "combo", CX.TOR_MODES),
            ("tor_members", mem, "multi"),
            ("tor_order_no", "คำสั่งที่", "text"), ("tor_order_date", "คำสั่งลงวันที่", "odate"),
            ("tor_meet_no", "ที่ (บันทึกขอเชิญประชุม)", "text"), ("tor_meet_date", "ลงวันที่", "odate"),
            ("tor_meet_on", "วันประชุม", "odate"), ("tor_meet_time", "เวลา", "text"),
            ("tor_meet_place", "สถานที่ประชุม", "text")]),
        ("ตรวจรับ (ข้อ 175)", "ผู้ตรวจรับ 1 คน = กรอกในแท็บที่ 1 · คณะกรรมการ = กรอกรายชื่อตั้งแต่ 2 คนขึ้นไป "
         "(แฟ้มจะมีคำสั่ง หนังสือเชิญประชุม และรายงานการประชุมตามข้อ 175) · วันตรวจรับมาจากหน้าจัดซื้อจัดจ้าง", [
            ("insp_members", "คณะกรรมการตรวจรับ — " + mem, "multi"),
            ("insp_order_no", "คำสั่งที่", "text"), ("insp_order_date", "คำสั่งลงวันที่", "odate"),
            ("insp_deliver_date", "วันที่ส่งมอบพัสดุ", "odate"),
            ("insp_meet_no", "ที่ (หนังสือเชิญประชุม)", "text"), ("insp_meet_date", "ลงวันที่", "odate"),
            ("insp_meet_on", "วันประชุมตรวจรับ", "odate"), ("insp_meet_time", "เวลา", "text"),
            ("insp_meet_place", "สถานที่", "text"),
            ("insp_report_no", "ที่ (บันทึกรายงานผลการตรวจรับ)", "text"),
            ("insp_report_date", "ลงวันที่", "odate"), ("insp_result", "ผลการตรวจรับ", "multi")]),
        ("ต่อรองราคา", "บันทึกหลักฐานการต่อรองราคา — ผู้เสนอราคาลงชื่อ แล้วเสนอหัวหน้าเจ้าหน้าที่ ปลัด นายก", [
            ("nego_date", "วันที่ต่อรอง", "odate"),
            ("nego_result", "ผลการต่อรอง", "combo", [("ยืนราคาเดิม", "ขอยืนราคาเดิม"), ("ลดราคา", "ยินยอมลดราคา")]),
            ("nego_price", "ราคาหลังต่อรอง (บาท)", "text"),
            ("vendor_addr", "ที่อยู่ผู้เสนอราคา", "text"), ("vendor_taxid", "เลขประจำตัวผู้เสียภาษี/บัตรประชาชน", "text")]),
        ("เช่า/จ้างต่อเนื่อง", "ชุดตัวอย่างที่ 6 — คำว่า «ต่อเนื่อง» ในชื่อเรื่องหรือเหตุผล ทำให้อ้าง ว 347 (เช่า/จ้างต่อเนื่อง) "
         "และ ว 630 (สัญญามีผลย้อนหลัง) ให้เอง · การเช่าอ้างหลักเกณฑ์อัตราค่าใช้จ่ายของสำนักงบประมาณ", [
            ("prev_contract", "สัญญาเดิม (เลขที่ ลงวันที่ ยี่ห้อ รุ่น หมายเลขเครื่อง สิ้นสุดวันที่)", "multi")]),
    ]
    if CX.is_repair(case):
        tabs.append(("งานซ่อม · ตรวจเช็ค", "ขั้นก่อนขออนุมัติของงานซ่อม (ชุดตัวอย่างที่ 1): ขออนุญาตนำเข้าตรวจเช็ค → "
                     "หนังสือถึงศูนย์/อู่ → ใบประเมินราคา (รายการในหน้าจัดซื้อจัดจ้าง) → ขออนุมัติในหลักการ · "
                     "หมายเลขครุภัณฑ์ดึงชื่อ ผู้ดูแล อายุการใช้งานจากทะเบียนครุภัณฑ์", [
                         ("veh_asset", "หมายเลขครุภัณฑ์ที่ซ่อม", "text"), ("veh_desc", "พัสดุที่ซ่อม", "text"),
                         ("veh_keeper", "ผู้ดูแลรับผิดชอบ", "text"), ("veh_keeper_pos", "ตำแหน่ง", "text"),
                         ("veh_years", "ใช้งานมาแล้ว (ปี)", "text"), ("veh_km", "ระยะทางสะสม (กม.)", "text"),
                         ("veh_issue", "สาเหตุ/อาการ", "multi"),
                         ("garage", "ศูนย์บริการ/อู่", "text"), ("garage_addr", "ที่อยู่", "text"),
                         ("check_date", "วันนำเข้าตรวจเช็ค", "odate"),
                         ("pre1_no", "ที่ (บันทึกขออนุญาต)", "text"), ("pre1_date", "ลงวันที่", "odate"),
                         ("pre2_no", "ที่ (หนังสือถึงศูนย์/อู่)", "text"), ("pre2_date", "ลงวันที่", "odate"),
                         ("est_by", "ผู้ประเมินราคา", "text"), ("est_date", "วันที่ประเมิน", "odate"),
                         ("pr_no", "ที่ (ขออนุมัติในหลักการ)", "text"), ("pr_date", "ลงวันที่", "odate"),
                         ("pr_choice", "ส่งซ่อมที่", "edit-combo", ["อู่/บริษัท", "ศูนย์บริการมาตรฐาน"]),
                         ("compare", "ตารางเปรียบเทียบ (บรรทัดละหัวข้อ: ปัจจัย|ศูนย์บริการ|อู่ · ใช้ « · » ขึ้นบรรทัดใหม่)",
                          "multi")]))
    return tabs


def _proc_tabs(case):
    tabs = _proc_tabs_base(case) + _extra_tabs(case)
    if not getattr(case, "spec", False):
        return tabs
    # ซื้อ / แลกเปลี่ยน: รายละเอียดคุณลักษณะเฉพาะ (Spec) แทนขอบเขตของงาน (TOR) — ระเบียบฯ ข้อ 21
    sub = [("ผู้จัดทำร่างขอบเขตของงาน (TOR)", "ผู้จัดทำรายละเอียดคุณลักษณะเฉพาะ (Spec)"),
           ("ผู้จัดทำร่างขอบเขตงาน", "ผู้จัดทำรายละเอียดคุณลักษณะเฉพาะ"),
           ("4. รายละเอียดคุณลักษณะเฉพาะ/ขอบเขตของงาน", "4. รายละเอียดคุณลักษณะเฉพาะของพัสดุ"),
           ("2–3. TOR 10 หัวข้อ (ว 159)", "2–3. Spec 10 หัวข้อ"), ("ผู้จัดทำ TOR", "ผู้จัดทำ Spec"),
           ("รายงานผล TOR", "รายงานผล Spec"), ("ร่าง TOR", "รายละเอียดคุณลักษณะเฉพาะ")]

    def fx(t):
        for a, b in sub:
            t = t.replace(a, b)
        return t
    return [(fx(t), fx(n), [(f[0], fx(f[1]), *f[2:]) for f in fs]) for t, n, fs in tabs]


def _proc_tabs_base(case):
    yes = [("ไม่ใช้", "ไม่ใช้"), ("ใช้", "ใช้ (ว 78 — แต้มต่อ SMEs / Made in Thailand)")]
    return [
        ("1. ขออนุมัติ · มอบหมาย", "ที่มา: ระเบียบกระทรวงการคลังฯ ข้อ 21 (มอบหมายผู้จัดทำร่างขอบเขตงาน/ราคากลาง) · "
         "ข้อ 26 (แต่งตั้งจากบุคคลในหน่วยงานก่อน บุคคลภายนอกต้องมีเหตุผลความจำเป็น) · "
         "กฎกระทรวงวงเงินฯ ข้อ 5 (ผู้ตรวจรับ) · ว 322 (การดำเนินการในระบบ e-GP และกรณีที่ไม่ต้องดำเนินการ)", [
            ("doc1_no", "ที่ (เลขที่หนังสือ)", "text"), ("doc1_date", "ลงวันที่", "odate"),
            ("plan_ref", "เรื่องเดิม — ตามแผน", "text"),
            ("facts", "ข้อเท็จจริง (เหตุผลความจำเป็น)", "multi"),
            ("tor_by", "ผู้จัดทำร่างขอบเขตของงาน (TOR)", "text"), ("tor_by_pos", "ตำแหน่ง", "text"),
            ("tor_by_src", "ผู้จัดทำ TOR เป็น", "combo", SRC),
            ("price_by", "ผู้กำหนดราคากลาง (ว่าง = คนเดียวกับผู้จัดทำ TOR)", "text"), ("price_by_pos", "ตำแหน่ง", "text"),
            ("price_by_src", "ผู้กำหนดราคากลางเป็น", "combo", SRC),
            ("inspector", "ผู้ตรวจรับพัสดุ", "text"), ("inspector_pos", "ตำแหน่ง", "text"),
            ("inspector_src", "ผู้ตรวจรับพัสดุเป็น", "combo", SRC),
            ("outsider_reason", "เหตุผลความจำเป็นที่ต้องแต่งตั้งบุคคลภายนอก (ข้อ 26 — ต้องกรอกเมื่อเลือกบุคคลภายนอก)", "multi"),
            ("report_days", "รายงานผลภายใน (วัน)", "text"),
            ("egp_exempt", "การดำเนินการในระบบ e-GP (ว 322)", "combo", CF.EGP_EXEMPT),
            ("egp_no", "เลขที่โครงการ e-GP", "text")]),
        ("2–3. TOR 10 หัวข้อ (ว 159)", "ที่มา: หนังสือ ว 159 ลว. 20 มี.ค. 2566 แนวทางที่ 2 — ร่าง TOR อย่างน้อย 10 หัวข้อ · "
         "คุณสมบัติด้านการเงิน ว 124 ลว. 1 มี.ค. 2566 (เติมให้เองเมื่อวงเงินเกิน 500,000 / 1,000,000 บาท) · "
         "ช่องที่ว่างไว้โปรแกรมเติมจากข้อบัญญัติและบันทึกขั้นที่ 1", [
            ("doc2_no", "ที่ (บันทึกรายงานผล TOR)", "text"), ("doc2_date", "ลงวันที่", "odate"),
            ("tor_background", "1. ความเป็นมา (ว่าง = ข้อบัญญัติ + บันทึกขั้นที่ 1)", "multi"),
            ("tor_objective", "2. วัตถุประสงค์", "multi"), ("tor_quals", "3. คุณสมบัติของผู้ยื่นข้อเสนอ", "multi"),
            ("tor_scope", "4. รายละเอียดคุณลักษณะเฉพาะ/ขอบเขตของงาน", "multi"),
            ("tor_delivery", "5. กำหนดเวลาส่งมอบพัสดุ", "multi"),
            ("tor_criteria", "6. หลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ", "multi"),
            ("tor_sme", "6. แต้มต่อ SMEs / Made in Thailand", "combo", yes),
            ("tor_budget", "7. วงเงินงบประมาณ (ว่าง = จากข้อบัญญัติ)", "multi"),
            ("tor_payment", "8. งวดงานและการจ่ายเงิน", "multi"), ("tor_fine", "9. อัตราค่าปรับ", "multi"),
            ("tor_warranty", "10. ระยะเวลารับประกันความชำรุดบกพร่อง", "multi")]),
        ("4–5. ราคากลาง (ว 206)", "ที่มา: หนังสือ ว 206 ลว. 1 พ.ค. 2562 คู่มือราคากลาง — แบบ บก.06 การจัดซื้อจัดจ้างที่มิใช่"
         "งานก่อสร้าง · ราคากลาง = ราคาที่กรอกในหน้าต่างจัดซื้อจัดจ้าง (ว่าง = ราคาต่ำสุดจากการสืบราคาในแท็บ 6)", [
            ("doc3_no", "ที่ (บันทึกรายงานผลราคากลาง)", "text"), ("doc3_date", "ลงวันที่", "odate"),
            ("price_date", "วันที่กำหนดราคากลาง", "odate"), ("price_unit", "ราคา/หน่วย (ถ้ามี)", "text"),
            ("price_note", "หมายเหตุใต้ราคา (เช่น ตามเอกสารแนบท้ายใบแจ้งรายการซ่อมและประเมินเบื้องต้น)", "text"),
            ("price_sources", "5. แหล่งที่มาของราคากลาง (ว่าง = ร้านที่สืบราคา)", "multi")]),
        ("6. สืบราคา", "ที่มา: พ.ร.บ.การจัดซื้อจัดจ้างฯ พ.ศ. 2560 มาตรา 4 (4) ราคาที่ได้มาจากการสืบราคาจากท้องตลาด — "
         "กรณีไม่มีเอกสารใบเสนอราคาจากร้าน · ร้านได้สูงสุด 3 ร้าน (บรรทัดละร้าน)", [
            ("survey_date", "วันที่สืบราคา", "odate"),
            ("survey_method", "วิธีสืบราคา", "edit-combo", CF.SURVEY_METHODS),
            ("survey_phone", "หมายเลขโทรศัพท์ที่สอบถาม", "text"),
            ("survey_vendors", "บริษัท/ห้าง/ร้าน (บรรทัดละร้าน ไม่เกิน 3)", "multi"),
            ("survey_by", "ผู้สืบราคา", "text"), ("survey_by_pos", "ตำแหน่ง", "text")]),
    ]


def _hire_tabs(case):
    tabs = _proc_tabs(case)
    t1 = ("1. e-GP · ข้อ 26", "ข้อ 26: แต่งตั้งจากบุคคลในหน่วยงานก่อน บุคคลภายนอกต้องมีเหตุผลความจำเป็น · เลขที่/วันที่ของบันทึกขั้นที่ 1–4 ผู้จัดทำ TOR และผู้ตรวจรับ กรอกในหน้าต่าง «สัญญาจ้าง» · "
          "TOR 10 หัวข้อ กรอกในหน้าต่าง «งานที่จะจ้าง» · ว 322 ข้อ 2.2.4: จ้างเหมาบุคคลธรรมดาไม่ต้องดำเนินการในระบบ e-GP",
          [("egp_exempt", "การดำเนินการในระบบ e-GP (ว 322)", "combo", CF.EGP_EXEMPT),
           ("egp_no", "เลขที่โครงการ e-GP", "text"),
           ("tor_by_src", "ผู้จัดทำ TOR เป็น", "combo", SRC), ("inspector_src", "ผู้ตรวจรับพัสดุเป็น", "combo", SRC),
           ("outsider_reason", "เหตุผลความจำเป็นที่ต้องแต่งตั้งบุคคลภายนอก (ข้อ 26 — ต้องกรอกเมื่อเลือกบุคคลภายนอก)",
            "multi")])
    t4 = ("4–5. ราคากลาง (ว 206)", tabs[2][1], [("price_sources", "5. แหล่งที่มาของราคากลาง (ว่าง = อัตราค่างาน "
                                                                  "ตาม ว 9636 และบัญชีปริมาณงาน)", "multi")])
    return [t1, t4, tabs[3]]


class SurveyTable(QWidget):
    """ตารางรายการสืบราคา: รายการ จำนวน หน่วย ราคา/หน่วยของร้านที่ 1–3 หมายเหตุ."""

    HEAD = ["รายการ", "จำนวน", "หน่วย", "ร้านที่ 1 (หน่วยละ)", "ร้านที่ 2 (หน่วยละ)", "ร้านที่ 3 (หน่วยละ)", "หมายเหตุ"]

    def __init__(self, rows):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.t = QTableWidget(0, len(self.HEAD))
        self.t.setHorizontalHeaderLabels([T(h) for h in self.HEAD])
        hh = self.t.horizontalHeader()
        hh.setSectionResizeMode(hh.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, hh.ResizeMode.Stretch)
        number_rows(self.t)
        self.t.setMinimumHeight(px(150))
        for r in rows:
            self.add(r)
        v.addWidget(self.t)
        h = QHBoxLayout()
        a = QPushButton(T("เพิ่มรายการ"))
        a.clicked.connect(lambda: self.add(["", 1, "", 0, 0, 0, ""]))
        d = QPushButton(T("ลบรายการ"))
        d.clicked.connect(lambda: self.t.removeRow(self.t.currentRow()) if self.t.currentRow() >= 0 else None)
        h.addWidget(a)
        h.addWidget(d)
        h.addStretch(1)
        v.addLayout(h)

    def add(self, r):
        r = list(r) + [""] * 7
        n = self.t.rowCount()
        self.t.insertRow(n)
        for c in range(7):
            v = r[c]
            if c in (1, 3, 4, 5):
                try:
                    v = f"{float(v or 0):,.2f}" if c != 1 else f"{float(v or 0):g}"
                except ValueError:
                    v = str(v)
            it = QTableWidgetItem("" if v is None else str(v))
            if c in (1, 3, 4, 5):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.t.setItem(n, c, it)

    def rows(self):
        out = []
        for r in range(self.t.rowCount()):
            cells = [(self.t.item(r, c).text() if self.t.item(r, c) else "").strip() for c in range(7)]
            if not cells[0]:
                continue
            num = []
            for c in (1, 3, 4, 5):
                try:
                    num.append(float(cells[c].replace(",", "") or 0))
                except ValueError:
                    num.append(0.0)
            out.append([cells[0], num[0] or 1, cells[2], num[1], num[2], num[3], cells[6]])
        return out


class ItemSpecTable(QWidget):
    """คุณลักษณะเฉพาะของแต่ละรายการพัสดุ (เอกสารแนบท้าย / บก.06.1) — รายการ จำนวน หน่วย มาจากหน้าจัดซื้อจัดจ้าง."""

    HEAD = ["รายการ", "จำนวน", "หน่วย", "คุณลักษณะเฉพาะ (หลายข้อคั่นด้วย ;)"]

    def __init__(self, lines, specs):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.t = QTableWidget(0, len(self.HEAD))
        self.t.setHorizontalHeaderLabels([T(h) for h in self.HEAD])
        hh = self.t.horizontalHeader()
        hh.setSectionResizeMode(hh.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, hh.ResizeMode.Stretch)
        number_rows(self.t)
        self.t.setMinimumHeight(px(380))
        self.t.setWordWrap(True)
        for ln in lines:
            n = self.t.rowCount()
            self.t.insertRow(n)
            for c, val in enumerate([ln["name"], f"{float(ln['qty'] or 0):g}", ln["unit"] or "",
                                     specs.get(ln["name"], "").replace("\n", " ; ")]):
                it = QTableWidgetItem(str(val))
                if c < 3:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.t.setItem(n, c, it)
        v.addWidget(self.t)
        hint = QLabel(T("ใช้ในเอกสารแนบท้าย «รายการพัสดุและคุณลักษณะ» และแบบ บก.06.1 — ราคาต่อหน่วยมาจากร้านที่สืบราคา"
                        "ได้ต่ำสุด (แท็บ 6) หรือราคาในหน้าจัดซื้อจัดจ้าง"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)

    def specs(self) -> dict:
        out = {}
        for r in range(self.t.rowCount()):
            name = self.t.item(r, 0).text()
            txt = (self.t.item(r, 3).text() if self.t.item(r, 3) else "").strip()
            if txt:
                out[name] = "\n".join(x.strip() for x in txt.split(";") if x.strip())
        return out


class TabbedForm(QDialog):
    """ฟอร์มหลายแท็บ: tabs = [(ชื่อแท็บ, คำอธิบาย/ที่มา, [(key, label, kind, extra)])]."""

    def __init__(self, parent, title, caption, tabs, values, extra=None, hints=None):
        super().__init__(parent)
        hints = hints or {}
        self.setWindowTitle(title)
        self.setStyleSheet(f"* {{ font-size: {pt(13):.1f}pt; }}")
        outer = QVBoxLayout(self)
        if caption:
            cap = QLabel(f"<b>{caption}</b>")
            cap.setWordWrap(True)
            outer.addWidget(cap)
        self.tabs = QTabWidget()
        self.w = {}
        for title_, note, fields in tabs:
            body = QWidget()
            g = QGridLayout(body)
            g.setHorizontalSpacing(10)
            row = 0
            if note:
                lab = QLabel(T(note))
                lab.setWordWrap(True)
                lab.setStyleSheet(f"color:{MUTED}")
                g.addWidget(lab, 0, 0, 1, 2)
                row = 1
            ex_items = []
            if extra and title_ in extra:
                ex_items = extra[title_] if isinstance(extra[title_], list) else [extra[title_]]
            for lab_, wdg_, *pos_ in ex_items:
                if pos_ and pos_[0] == "top":
                    g.addWidget(wdg_, row, 0, 1, 2)
                    row += 1
            for key, label, kind_, *ex in fields:
                val = values.get(key)
                if kind_ == "odate":
                    w = OptDate(val)
                else:
                    w = FormDialog._make(self, key, kind_, ex[0] if ex else None, val, None)
                    if isinstance(w, QComboBox):          # รายการยาว (ว 322) ไม่ดันหน้าต่างให้กว้างเกินจอ
                        w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                        w.setMinimumContentsLength(20)
                    if key in hints and hasattr(w, "setPlaceholderText"):
                        w.setPlaceholderText(T(hints[key]))
                    if kind_ == "multi":
                        w.setFixedHeight(px(96) if key.startswith("tor_") or key in ("facts", "background", "objective",
                                                                                     "qualifications", "scope")
                                         else px(70))
                self.w[key] = (kind_, w)
                g.addWidget(QLabel(T(label)), row, 0, Qt.AlignRight | Qt.AlignTop)
                g.addWidget(w, row, 1)
                row += 1
            for lab, wdg, *pos_ in ex_items:
                if pos_ and pos_[0] == "top":
                    continue
                if lab:
                    g.addWidget(QLabel(T(lab)), row, 0, Qt.AlignRight | Qt.AlignTop)
                    g.addWidget(wdg, row, 1)
                else:                                   # ตารางเต็มความกว้างของแท็บ
                    g.addWidget(wdg, row, 0, 1, 2)
                row += 1
            g.setColumnStretch(1, 1)
            g.setRowStretch(row, 1)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sc.setFrameShape(QFrame.NoFrame)
            sc.setWidget(body)
            self.tabs.addTab(sc, T(title_))
        outer.addWidget(self.tabs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T("บันทึก"))
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText(T("ยกเลิก"))
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        fit_to_screen(self, px(1100), px(820))

    def save(self):
        self.accept()

    def form_values(self) -> dict:
        out = {}
        for k, (kind, w) in self.w.items():
            if kind == "odate":
                out[k] = w.iso()
            elif kind in ("num", "money", "int"):
                out[k] = w.value()
            elif kind == "combo":
                out[k] = w.currentData()
            elif kind == "edit-combo":
                txt = w.currentText().strip()
                i = w.findText(txt)
                out[k] = w.itemData(i) if i >= 0 and w.itemData(i) is not None else txt
            elif kind == "multi":
                out[k] = w.toPlainText().strip()
            elif kind == "date":
                out[k] = w.iso()
            else:
                out[k] = w.text().strip()
        return out


class CaseInfoDialog(TabbedForm):
    """ข้อมูลเอกสารตามหนังสือสั่งการ แยกแท็บตามขั้นตอน — ค่าเริ่มต้นแสดงไว้ให้แก้ไข; เก็บเฉพาะที่แก้จากค่าเริ่มต้น."""

    def __init__(self, parent, store, kind, ref_id):
        self.s, self.kind, self.ref = store, kind, ref_id
        self.case = CF.ProcCase(store, ref_id) if kind == "proc" else CF.HireCase(store, ref_id)
        self.defaults = self.case.defaults()
        head, sub = CF.case_title(store, kind, ref_id)
        tabs = _proc_tabs(self.case) if kind == "proc" else _hire_tabs(self.case)
        keys = [f[0] for _, _, fs in tabs for f in fs]
        _, rows = self.case.survey()
        self.survey = SurveyTable(rows)
        extra = {"6. สืบราคา": ("รายการที่สืบราคา", self.survey)}
        self.specs = None
        if kind == "proc" and len(self.case.lines) >= 2:     # เอกสารแนบท้ายรายการพัสดุ (ชุดตัวอย่าง 32 / 70 รายการ)
            from . import casefile_extra as CX
            self.specs = ItemSpecTable(self.case.lines, CX.item_specs(self.case))
            name = f"รายการแนบท้าย ({len(self.case.lines)} รายการ)"
            tabs.insert(2, (name, "คุณลักษณะเฉพาะของแต่ละรายการ สำหรับเอกสารแนบท้ายรายการพัสดุ และแบบ บก.06.1 "
                                  "(ชุดตัวอย่าง 32 / 70 รายการ) · รายการ จำนวน หน่วย มาจากหน้าจัดซื้อจัดจ้าง", []))
            extra[name] = ("", self.specs)
        super().__init__(parent, T("ข้อมูลเอกสาร") + " — " + sub, sub, tabs,
                         {k: self.case.value(k) for k in keys}, extra=extra)

    def values(self) -> dict:
        out = self.form_values()
        out["survey_rows"] = json.dumps(self.survey.rows(), ensure_ascii=False)
        if self.specs is not None:
            sp = self.specs.specs()
            out["item_specs"] = json.dumps(sp, ensure_ascii=False) if sp else ""
        return out

    def save(self):
        vals = self.values()
        out = [k for k in ("tor_by_src", "price_by_src", "inspector_src") if vals.get(k) == "นอก"]
        if out and "outsider_reason" in vals and not (vals.get("outsider_reason") or "").strip():
            return QMessageBox.warning(self, PRODUCT_TH, T(
                "เลือกบุคคลภายนอกแล้ว — ต้องกรอก «เหตุผลความจำเป็นที่ต้องแต่งตั้งบุคคลภายนอก» ตามระเบียบฯ ข้อ 26 "
                "(แต่งตั้งจากบุคคลในหน่วยงานก่อน)"))
        store = {}
        for k, v in vals.items():                  # เก็บเฉพาะค่าที่ต่างจากค่าเริ่มต้น ค่าเริ่มต้นจึงตามข้อมูลล่าสุดเสมอ
            d = self.defaults.get(k, "")
            if k == "survey_rows":
                try:
                    same = json.loads(v) == json.loads(d or "[]")
                except ValueError:
                    same = False
            else:
                same = (v or "") == (str(d) if d is not None else "")
            store[k] = "" if same else (v or "")
            if k in ("egp_exempt",) and not same and not v:
                store[k] = "-"                      # เลือก «ดำเนินการในระบบ e-GP» ทับค่าเริ่มต้น (ยกเว้น)
        try:
            self.s.set_case_info(self.kind, self.ref, store)
        except Exception as exc:  # noqa: BLE001
            return error(self, exc)
        self.accept()


# =============================================================== ตัวแก้ไขเอกสารแบบ Word
class DocEditor(QDialog):
    def __init__(self, parent, store, kind, ref_id, step):
        super().__init__(parent)
        self.s, self.kind, self.ref, self.st = store, kind, ref_id, step
        self.setWindowTitle(f"{step['n']}. {T(step['label'])}")
        self.setStyleSheet(f"QToolBar, QToolButton, QPushButton, QLabel, QComboBox {{ font-size: {pt(12.5):.1f}pt; }}")
        lay = QVBoxLayout(self)
        tb = QToolBar()
        self.ed = QTextEdit()
        self.ed.setAcceptRichText(True)
        f = QFont("TH SarabunPSK")
        f.setPointSizeF(16)
        self.ed.document().setDefaultFont(f)
        self.ed.setStyleSheet("QTextEdit { background:white; color:black; }")
        self.ed.setLineWrapMode(QTextEdit.FixedPixelWidth)
        self.ed.setLineWrapColumnOrWidth(px(760))           # ความกว้างใกล้หน้า A4 (เห็นการตัดบรรทัดเหมือนตอนพิมพ์)

        def act(text, tip, fn, check=False):
            a = QAction(T(text), self)
            a.setToolTip(T(tip))
            a.setCheckable(check)
            a.triggered.connect(fn)
            tb.addAction(a)
            return a

        self.a_b = act("ตัวหนา", "ตัวหนา (Ctrl+B)", lambda: self._fmt(weight=True), True)
        self.a_b.setShortcut("Ctrl+B")
        self.a_i = act("เอียง", "ตัวเอียง (Ctrl+I)", lambda: self._fmt(italic=True), True)
        self.a_i.setShortcut("Ctrl+I")
        self.a_u = act("ขีดเส้นใต้", "ขีดเส้นใต้ (Ctrl+U)", lambda: self._fmt(under=True), True)
        self.a_u.setShortcut("Ctrl+U")
        tb.addSeparator()
        for txt, al in (("ชิดซ้าย", Qt.AlignLeft), ("กึ่งกลาง", Qt.AlignHCenter), ("ชิดขวา", Qt.AlignRight),
                        ("เต็มแนว", Qt.AlignJustify)):
            act(txt, "จัดย่อหน้า", lambda _=False, a=al: self.ed.setAlignment(a))
        tb.addSeparator()
        self.size = QComboBox()
        for n in (12, 14, 15, 16, 18, 20, 24, 28, 32):
            self.size.addItem(f"{n}", n)
        self.size.setCurrentText("16")
        self.size.setToolTip(T("ขนาดตัวอักษร"))
        self.size.activated.connect(lambda: self._fmt(size=self.size.currentData()))
        tb.addWidget(self.size)
        act("ย่อหน้า +", "เพิ่มระยะย่อหน้า", lambda: self._indent(1))
        act("ย่อหน้า −", "ลดระยะย่อหน้า", lambda: self._indent(-1))
        act("แทรกตาราง", "แทรกตาราง 3 คอลัมน์", self._table)
        act("ขึ้นหน้าใหม่", "ขึ้นหน้าใหม่ก่อนย่อหน้านี้", self._page_break)
        tb.addSeparator()
        act("เลิกทำ", "เลิกทำ (Ctrl+Z)", self.ed.undo)
        act("ทำซ้ำ", "ทำซ้ำ (Ctrl+Y)", self.ed.redo)
        lay.addWidget(tb)
        self.note = QLabel()
        self.note.setStyleSheet(f"color:{MUTED}")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        lay.addWidget(self.ed, 1)
        row = QHBoxLayout()
        for txt, fn, prim in (("บันทึก", self.save, True), ("สร้างใหม่จากข้อมูล", self.reset, False),
                              ("พิมพ์ PDF", lambda: self.export("pdf"), False),
                              ("ส่งออก Word", lambda: self.export("docx"), False)):
            b = QPushButton(T(txt))
            if prim:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        c = QPushButton(T("ปิด"))
        c.clicked.connect(self.close_check)
        row.addWidget(c)
        lay.addLayout(row)
        self.ed.cursorPositionChanged.connect(self._sync)
        self.load()
        fit_to_screen(self, px(980), px(900))

    # ---- โหลด / บันทึก
    def load(self):
        html, self.landscape, edited = CF.step_html(self.s, self.kind, self.ref, self.st)
        self.ed.setHtml(html)
        self.ed.document().setModified(False)
        self.note.setText(T("ฉบับที่แก้ไขไว้ (บันทึกเมื่อ ") + self.s.case_edits(self.kind, self.ref).get(self.st["key"], "")
                          + ")" if edited else T("สร้างจากข้อมูลในโปรแกรม — แก้ไขได้เหมือน Word แล้วกด «บันทึก» "
                                                 "เพื่อเก็บฉบับนี้ไว้กับงาน"))

    def save(self):
        self.s.save_case_edit(self.kind, self.ref, self.st["key"], self.ed.toHtml())
        self.ed.document().setModified(False)
        self.load()

    def reset(self):
        if QMessageBox.question(self, PRODUCT_TH, T("ทิ้งการแก้ไข และสร้างเอกสารใหม่จากข้อมูลล่าสุด?")) != QMessageBox.Yes:
            return
        self.s.clear_case_edit(self.kind, self.ref, self.st["key"])
        self.load()

    def close_check(self):
        if self.ed.document().isModified():
            a = QMessageBox.question(self, PRODUCT_TH, T("บันทึกการแก้ไขก่อนปิด?"),
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if a == QMessageBox.Cancel:
                return
            if a == QMessageBox.Yes:
                self.save()
        self.accept()

    def export(self, kind):
        from .app import save_report
        save_report(self, HtmlReport(self.s, f"{self.st['n']}_{self.st['label']}", self.ed.toHtml(), self.landscape),
                    kind)

    # ---- รูปแบบ
    def _fmt(self, weight=False, italic=False, under=False, size=None):
        f = QTextCharFormat()
        if weight:
            f.setFontWeight(QFont.Bold if self.a_b.isChecked() else QFont.Normal)
        if italic:
            f.setFontItalic(self.a_i.isChecked())
        if under:
            f.setFontUnderline(self.a_u.isChecked())
        if size:
            f.setFontPointSize(float(size))
        cur = self.ed.textCursor()
        if not cur.hasSelection():
            cur.select(QTextCursor.WordUnderCursor)
        cur.mergeCharFormat(f)
        self.ed.mergeCurrentCharFormat(f)

    def _sync(self):
        cf = self.ed.currentCharFormat()
        self.a_b.setChecked(cf.fontWeight() >= QFont.Bold)
        self.a_i.setChecked(cf.fontItalic())
        self.a_u.setChecked(cf.fontUnderline())
        if cf.fontPointSize() > 0:
            self.size.setCurrentText(f"{cf.fontPointSize():g}")

    def _indent(self, d):
        cur = self.ed.textCursor()
        bf = cur.blockFormat()
        bf.setTextIndent(max(0.0, bf.textIndent() + d * px(40)))
        cur.setBlockFormat(bf)

    def _table(self):
        tf = QTextTableFormat()
        tf.setBorder(1)
        tf.setCellPadding(3)
        tf.setCellSpacing(0)
        tf.setBorderStyle(QTextTableFormat.BorderStyle_Solid)
        self.ed.textCursor().insertTable(2, 3, tf)

    def _page_break(self):
        cur = self.ed.textCursor()
        bf = cur.blockFormat()
        bf.setPageBreakPolicy(QTextBlockFormat.PageBreak_AlwaysBefore)
        cur.setBlockFormat(bf)


# =============================================================== แก้ไขข้อความบันทึก ทีละส่วน
class MemoEditDialog(QDialog):
    """แก้ไข/เพิ่มเติมบันทึกข้อความทีละส่วน (เจ้าของ 25 ธ.ค. 2569: «ชื่อ ตำแหน่ง บันทึกข้อความ เรื่องเดิม ข้อเท็จจริง
    ข้อกฎหมาย ระเบียบ หนังสือสั่งการ ข้อพิจารณา ให้สามารถแก้ไขได้» + «เพิ่มเติมข้อมูลได้»).
    แต่ละบรรทัดในช่องหัวข้อ = หนึ่งย่อหน้า; เพิ่มหัวข้อและผู้ลงนามได้; เก็บเฉพาะส่วนที่ต่างจากที่โปรแกรมสร้าง."""

    def __init__(self, parent, store, kind, ref_id, step, defaults):
        super().__init__(parent)
        self.s, self.kind, self.ref, self.st, self.defaults = store, kind, ref_id, step, defaults
        cur = dict(defaults)
        cur.update(CF.memo_override(store, kind, ref_id, step["key"]))
        self.setWindowTitle(T("แก้ไขข้อความบันทึก") + f" — {step['n']}. {step['label']}")
        self.setStyleSheet(f"* {{ font-size: {pt(13):.1f}pt; }}")
        outer = QVBoxLayout(self)
        hint = QLabel(T("แก้ไขหรือเพิ่มข้อความได้ทุกส่วน — ในแต่ละหัวข้อ หนึ่งบรรทัดคือหนึ่งย่อหน้า (กด Enter เพื่อเพิ่มย่อหน้า "
                        "เช่น เพิ่มข้อ 3.16 หรือ 4.5) · ส่วนที่ไม่ได้แก้ยังตามข้อมูลล่าสุดของโปรแกรม"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}")
        outer.addWidget(hint)
        body = QWidget()
        self.v = QVBoxLayout(body)
        g = QGridLayout()
        self.head = {}
        for r, (k, lab) in enumerate((("dept", "ส่วนราชการ"), ("no", "ที่"), ("date", "วันที่"), ("subject", "เรื่อง"),
                                      ("to", "เรียน"))):
            w = FormDialog._make(self, k, "text", None, cur.get(k, ""), None)
            self.head[k] = w
            g.addWidget(QLabel(T(lab)), r, 0, Qt.AlignRight)
            g.addWidget(w, r, 1)
        g.setColumnStretch(1, 1)
        self.v.addLayout(g)
        self.secs = []
        self.sec_box = QVBoxLayout()
        self.v.addLayout(self.sec_box)
        for head, paras in cur.get("sections") or []:
            self._add_section(head, "\n".join(str(x) for x in paras))
        add = QPushButton(T("+ เพิ่มหัวข้อ"))
        add.clicked.connect(lambda: self._add_section("", ""))
        hb = QHBoxLayout()
        hb.addWidget(add)
        hb.addStretch(1)
        self.v.addLayout(hb)
        g2 = QGridLayout()
        self.closing = FormDialog._make(self, "closing", "text", None, cur.get("closing", ""), None)
        g2.addWidget(QLabel(T("คำลงท้าย")), 0, 0, Qt.AlignRight)
        g2.addWidget(self.closing, 0, 1)
        g2.setColumnStretch(1, 1)
        self.v.addLayout(g2)
        cap = QLabel(T("<b>ผู้ลงนาม</b> — แถวแรกคือผู้เสนอ ถัดไปคือความเห็นตามลำดับ แถวที่บทบาทขึ้นต้นด้วย «คำสั่ง» คือผู้สั่งการ"))
        cap.setWordWrap(True)
        self.v.addWidget(cap)
        self.sig = QTableWidget(0, 3)
        self.sig.setHorizontalHeaderLabels([T("บทบาท / หัวข้อความเห็น"), T("ชื่อ"), T("ตำแหน่ง")])
        hh = self.sig.horizontalHeader()
        hh.setSectionResizeMode(hh.ResizeMode.Stretch)
        number_rows(self.sig)
        for row in [cur.get("sender") or ["", "", ""]] + list(cur.get("route") or []):
            self._add_sig(row)
        self.sig.setMinimumHeight(px(220))
        self.v.addWidget(self.sig)
        sb = QHBoxLayout()
        for txt, fn in (("+ เพิ่มผู้ลงนาม", lambda: self._add_sig(["ความเห็น", "", ""])),
                        ("ลบผู้ลงนามที่เลือก", self._del_sig)):
            b = QPushButton(T(txt))
            b.clicked.connect(fn)
            sb.addWidget(b)
        sb.addStretch(1)
        self.v.addLayout(sb)
        self.v.addStretch(1)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setWidget(body)
        outer.addWidget(sc, 1)
        row = QHBoxLayout()
        for txt, fn, prim in (("บันทึก", self.save, True), ("คืนค่าจากข้อมูลทั้งหมด", self.reset, False)):
            b = QPushButton(T(txt))
            if prim:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        c = QPushButton(T("ยกเลิก"))
        c.clicked.connect(self.reject)
        row.addWidget(c)
        outer.addLayout(row)
        fit_to_screen(self, px(1100), px(860))

    def _add_section(self, head, text):
        box = QFrame()
        box.setFrameShape(QFrame.StyledPanel)
        g = QGridLayout(box)
        h = FormDialog._make(self, "h", "text", None, head, None)
        h.setPlaceholderText(T("หัวข้อ เช่น 5. ข้อเสนอเพิ่มเติม (ว่างได้)"))
        t = FormDialog._make(self, "t", "multi", None, text, None)
        n = max(3, min(16, sum(1 + len(x) // 85 for x in text.splitlines()) + 1))   # เห็นข้อความเกือบทั้งหัวข้อ
        t.setFixedHeight(t.fontMetrics().lineSpacing() * n + px(16))
        rm = QPushButton(T("ลบหัวข้อ"))
        g.addWidget(h, 0, 0)
        g.addWidget(rm, 0, 1)
        g.addWidget(t, 1, 0, 1, 2)
        g.setColumnStretch(0, 1)
        item = (box, h, t)
        rm.clicked.connect(lambda: self._del_section(item))
        self.secs.append(item)
        self.sec_box.addWidget(box)

    def _del_section(self, item):
        if item in self.secs:
            self.secs.remove(item)
            item[0].deleteLater()

    def _add_sig(self, row):
        row = (list(row) + ["", "", ""])[:3]
        n = self.sig.rowCount()
        self.sig.insertRow(n)
        for c in range(3):
            self.sig.setItem(n, c, QTableWidgetItem(str(row[c] or "")))

    def _del_sig(self):
        r = self.sig.currentRow()
        if r > 0:                                   # แถวผู้เสนอต้องมีเสมอ
            self.sig.removeRow(r)

    def parts(self) -> dict:
        p = {k: w.text().strip() for k, w in self.head.items()}
        p["sections"] = [[h.text().strip(), [x.rstrip() for x in t.toPlainText().splitlines() if x.strip()]]
                         for _, h, t in self.secs if h.text().strip() or t.toPlainText().strip()]
        p["closing"] = self.closing.text().strip()
        rows = [[(self.sig.item(r, c).text().strip() if self.sig.item(r, c) else "") for c in range(3)]
                for r in range(self.sig.rowCount())]
        p["sender"] = rows[0] if rows else ["", "", ""]
        p["route"] = [x for x in rows[1:] if any(x)]
        return p

    def save(self):
        if self.s.case_edit(self.kind, self.ref, self.st["key"]) is not None:
            if QMessageBox.question(self, PRODUCT_TH, T("เอกสารนี้มีฉบับที่แก้ไขแบบ Word ไว้ ซึ่งจะแสดงแทนข้อความนี้ — "
                                                        "ทิ้งฉบับแก้ไขแบบ Word เพื่อใช้ข้อความที่แก้ในหน้าต่างนี้?")) == QMessageBox.Yes:
                self.s.clear_case_edit(self.kind, self.ref, self.st["key"])
        d = {k: (([list(x) for x in v] if k == "route" else [[h, list(ps)] for h, ps in v] if k == "sections"
                  else list(v) if k == "sender" else v)) for k, v in self.defaults.items()}
        CF.save_memo_override(self.s, self.kind, self.ref, self.st["key"], self.parts(), d)
        self.accept()

    def reset(self):
        if QMessageBox.question(self, PRODUCT_TH, T("คืนค่าบันทึกนี้ตามข้อมูลของโปรแกรมทั้งหมด?")) != QMessageBox.Yes:
            return
        self.s.set_case_info(self.kind, self.ref, {f"{self.st['key']}.memo": ""})
        self.accept()


# =============================================================== รวมเล่ม: ปก + สารบัญ + ทุกฉบับ
def _layout(html, w, h, device=None):
    doc = QTextDocument()
    if device is not None:                 # วัดตัวอักษรด้วยความละเอียดของ PDF ให้ขนาดเท่ากับพิมพ์ทีละฉบับ
        doc.documentLayout().setPaintDevice(device)
    doc.setHtml(html)
    if device is not None:
        from .reports import tighten_lines
        tighten_lines(doc)
    doc.setPageSize(QSizeF(w, h))
    return doc


def booklet_pdf(store, kind, ref_id, steps, path):
    """PDF เล่มเดียว: ปก → สารบัญ (ลำดับ เอกสาร ที่/ลงวันที่ หน้า) → เอกสารตามขั้นตอน ฉบับละหน้าใหม่ มีเลขหน้า."""
    wr = QPdfWriter(str(path))
    wr.setResolution(150)
    # ขอบกระดาษตามงานสารบรรณ: ซ้าย 3 ซม. ขวา 2 ซม. (บนเว้นที่เลขหน้า)
    wr.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(30, 8, 20, 15),
                                 QPageLayout.Unit.Millimeter))
    head, sub = CF.case_title(store, kind, ref_id)
    wr.setTitle(f"{head} {sub}")
    wr.setCreator(f"{PRODUCT_TH} (VENIT SUPPLY)")
    rect = wr.pageLayout().paintRectPixels(wr.resolution())
    top = 40                                    # ที่ว่างด้านบนสำหรับเลขหน้า «- n -»
    W, H = rect.width(), rect.height() - top
    docs = [(st, _layout(CF.step_html(store, kind, ref_id, st)[0], W, H, wr)) for st in steps]
    toc_pages = 1
    entries, page = [], 1 + toc_pages + 1      # ปก = 1, สารบัญ = 2, เอกสารเริ่มหน้า 3
    for st, d in docs:
        entries.append((st["n"], st["label"], st["ref"], page))
        page += max(1, d.pageCount())
    toc = _layout(CF.toc_html(store, kind, ref_id, entries), W, H, wr)
    if toc.pageCount() > toc_pages:            # สารบัญยาวเกิน 1 หน้า: เลื่อนเลขหน้าให้ถูก
        shift = toc.pageCount() - toc_pages
        entries = [(n, lab, ref, pg + shift) for n, lab, ref, pg in entries]
        toc = _layout(CF.toc_html(store, kind, ref_id, entries), W, H, wr)
    pages = [(_layout(CF.cover_html(store, kind, ref_id), W, H, wr), False)] + [(toc, False)] + [(d, True) for _, d in docs]
    qp = QPainter(wr)
    first, n = True, 0
    f = QFont("TH SarabunPSK")
    f.setPointSizeF(14)
    for d, numbered in pages:
        for i in range(max(1, d.pageCount())):
            n += 1
            if not first:
                wr.newPage()
            first = False
            if numbered:
                qp.setFont(f)
                qp.drawText(QRectF(0, 0, W, top), Qt.AlignHCenter | Qt.AlignVCenter, f"- {n} -")
            qp.save()
            qp.translate(0, top - i * H)
            d.drawContents(qp, QRectF(0, i * H, W, H))
            qp.restore()
    qp.end()
    return entries


def booklet_docx(store, kind, ref_id, steps, path):
    from . import docx as DX
    entries = [(st["n"], st["label"], st["ref"], "") for st in steps]
    parts = [CF.cover_html(store, kind, ref_id), CF.toc_html(store, kind, ref_id, entries)]
    parts += [CF.step_html(store, kind, ref_id, st)[0] for st in steps]
    body = []
    for i, h in enumerate(parts):
        m = re.search(r"<body([^>]*)>(.*)</body>", h, re.S)
        inner = m.group(2) if m else h
        bp = re.search(r"font-size\s*:\s*([\d.]+)\s*pt", m.group(1) if m else "")
        base = f"<x-base pt='{bp.group(1) if bp else 14}'></x-base>"   # ขนาดฐานของแต่ละฉบับ (บันทึกข้อความ 16 pt)
        body.append(("<p style='page-break-before:always; margin:0'></p>" if i else "") + base + inner)
    # ขอบกระดาษตามงานสารบรรณ ซ้าย 3 ขวา 2 บน 1.5 ล่าง 2 ซม. · เลขหน้า «- n -» ตั้งแต่หน้า 2
    DX.write(path, "<html><body style='font-size:14pt'>" + "".join(body) + "</body></html>",
             margins_mm=(30, 15, 20, 20), page_numbers=True)


# =============================================================== แฟ้มเอกสาร (สารบัญ)
class CaseFileDialog(QDialog):
    def __init__(self, parent, store, kind, ref_id):
        super().__init__(parent)
        self.s, self.kind, self.ref = store, kind, ref_id
        head, sub = CF.case_title(store, kind, ref_id)
        self.setWindowTitle(T(head))
        self.setStyleSheet(f"* {{ font-size: {pt(13):.1f}pt; }}")
        lay = QVBoxLayout(self)
        cap = QLabel(f"<span style='font-size:{pt(15):.0f}pt'><b>{head}</b></span><br>{sub}")
        cap.setWordWrap(True)
        lay.addWidget(cap)
        hint = QLabel(T("สารบัญเอกสารเรียงตามขั้นตอน — ดับเบิลคลิกเพื่อเปิดแก้ไขแบบ Word · เลือกเครื่องหมายถูกเพื่อรวมเล่ม "
                        "(ปก + สารบัญ + เอกสาร ฉบับละหน้าใหม่ มีเลขหน้า)"))
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{MUTED}")
        lay.addWidget(hint)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels([T("รวมเล่ม"), T("เอกสาร"), T("ที่ / ลงวันที่"), T("สถานะ")])
        hh = self.t.horizontalHeader()
        hh.setSectionResizeMode(hh.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, hh.ResizeMode.Stretch)
        number_rows(self.t)
        self.t.setSelectionBehavior(QTableWidget.SelectRows)
        self.t.setEditTriggers(QTableWidget.NoEditTriggers)
        self.t.doubleClicked.connect(lambda *_: self.edit())
        lay.addWidget(self.t, 1)
        row = FlowRow()                       # ปุ่มขึ้นบรรทัดใหม่เมื่อจอแคบ ไม่ล้นจอ
        for txt, fn, prim in (("ข้อมูลเอกสาร (ตามหนังสือสั่งการ)…", self.info, True),
                              ("แก้ไขข้อความบันทึก…", self.memo, False),
                              ("เปิด / แก้ไขเอกสาร…", self.edit, False),
                              ("ดูก่อนพิมพ์", self.preview, False)):
            b = QPushButton(T(txt))
            if prim:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        for txt, fn in (("รวมเล่ม PDF (ปก + สารบัญ)", lambda: self.booklet("pdf")),
                        ("รวมเล่ม Word", lambda: self.booklet("docx"))):
            b = QPushButton(T(txt))
            b.clicked.connect(fn)
            row.addWidget(b)
        c = QPushButton(T("ปิด"))
        c.clicked.connect(self.accept)
        row.addWidget(c)
        lay.addLayout(row)
        self.refresh()
        fit_to_screen(self, px(1000), px(640))

    def refresh(self):
        self.steps = CF.steps(self.s, self.kind, self.ref)
        edits = self.s.case_edits(self.kind, self.ref)
        keep = {self.t.item(r, 0).data(Qt.UserRole): self.t.item(r, 0).checkState()
                for r in range(self.t.rowCount()) if self.t.item(r, 0)}
        self.t.setRowCount(0)
        for st in self.steps:
            r = self.t.rowCount()
            self.t.insertRow(r)
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(keep.get(st["key"], Qt.Checked))
            chk.setData(Qt.UserRole, st["key"])
            self.t.setItem(r, 0, chk)
            self.t.setItem(r, 1, QTableWidgetItem(st["label"]))
            self.t.setItem(r, 2, QTableWidgetItem(st["ref"] or "—"))
            ed = edits.get(st["key"])
            mo = bool(CF.memo_override(self.s, self.kind, self.ref, st["key"]))
            it = QTableWidgetItem(T("แก้ไขแล้ว ") + ed if ed else T("แก้ไขข้อความบันทึกแล้ว") if mo else T("จากข้อมูล"))
            if ed or mo:
                it.setForeground(Qt.darkGreen)
            self.t.setItem(r, 3, it)
            self.t.setRowHeight(r, self.t.fontMetrics().height() + px(10))

    def cur(self):
        r = self.t.currentRow()
        return self.steps[r] if 0 <= r < len(self.steps) else None

    def info(self):
        if CaseInfoDialog(self, self.s, self.kind, self.ref).exec():
            self.refresh()

    def memo(self):
        st = self.cur()
        if not st:
            return QMessageBox.information(self, PRODUCT_TH, T("เลือกเอกสารก่อน"))
        rep = st["build"]()
        if not getattr(rep, "memo_parts", None):
            return QMessageBox.information(self, PRODUCT_TH, T("เอกสารนี้ไม่ใช่บันทึกข้อความ — ใช้ «เปิด / แก้ไขเอกสาร…» "
                                                                "หรือ «ข้อมูลเอกสาร» เพื่อแก้ชื่อและตำแหน่ง"))
        if MemoEditDialog(self, self.s, self.kind, self.ref, st, rep.memo_parts).exec():
            self.refresh()

    def edit(self):
        st = self.cur()
        if not st:
            return QMessageBox.information(self, PRODUCT_TH, T("เลือกเอกสารก่อน"))
        DocEditor(self, self.s, self.kind, self.ref, st).exec()
        self.refresh()

    def preview(self):
        st = self.cur()
        if not st:
            return QMessageBox.information(self, PRODUCT_TH, T("เลือกเอกสารก่อน"))
        html, land, _ = CF.step_html(self.s, self.kind, self.ref, st)
        win = self.parent().window() if self.parent() else None
        rep = HtmlReport(self.s, f"{st['n']}. {st['label']}", html, land)
        if hasattr(win, "preview"):
            self.accept()
            win.preview(rep)

    def chosen(self):
        keys = {self.t.item(r, 0).data(Qt.UserRole) for r in range(self.t.rowCount())
                if self.t.item(r, 0).checkState() == Qt.Checked}
        return [st for st in self.steps if st["key"] in keys]

    def booklet(self, kind):
        steps = self.chosen()
        if not steps:
            return QMessageBox.information(self, PRODUCT_TH, T("เลือกเอกสารที่จะรวมเล่มก่อน"))
        head, sub = CF.case_title(self.s, self.kind, self.ref)
        from .app import default_db
        ext = "pdf" if kind == "pdf" else "docx"
        path, _ = QFileDialog.getSaveFileName(self, T("บันทึก"), str(default_db().parent / f"{_safe_name(sub)}.{ext}"),
                                              "PDF (*.pdf)" if kind == "pdf" else "Word (*.docx)")
        if not path:
            return
        try:
            (booklet_pdf if kind == "pdf" else booklet_docx)(self.s, self.kind, self.ref, steps, path)
        except Exception as exc:  # noqa: BLE001
            return error(self, exc)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# =============================================================== งานที่จะจ้าง (จ้างเหมาบุคคล) — TOR 10 หัวข้อ
HIRE_TOR_KEYS = ("tor_delivery", "tor_criteria", "tor_budget", "tor_payment", "tor_fine", "tor_warranty")
HIRE_TOR_HINTS = {
    "background": "ว่าง = ข้อบัญญัติงบประมาณ + บันทึกขออนุมัติจ้าง (ขั้นที่ 1)",
    "objective": "ว่าง = เพื่อให้งาน… ของกอง สำเร็จลุล่วงตามขอบเขตของงาน โดยมุ่งผลสำเร็จของงานเป็นสำคัญ",
    "qualifications": "ว่าง = คุณสมบัติ 3.1–3.9 ตามมาตรา 64 พ.ร.บ.การจัดซื้อจัดจ้างฯ 2560 และคุณวุฒิของงาน",
    "scope": "ว่าง = ลักษณะงานจากบัญชีปริมาณงาน (มาตรฐานกำหนดตำแหน่ง)",
    "tor_delivery": "ว่าง = ระยะเวลาจ้างตามสัญญา ส่งมอบงานเป็นรายเดือน ณ สถานที่ปฏิบัติงาน · วันเวลาทำงาน",
    "tor_criteria": "ว่าง = พิจารณาตัดสินโดยใช้เกณฑ์ราคา",
    "tor_budget": "ว่าง = วงเงินตามสัญญา อัตราเดือนละ … รวมภาษีอากรและค่าใช้จ่ายทั้งปวงแล้ว",
    "tor_payment": "ว่าง = จ่ายรายเดือนเมื่อส่งมอบงานและตรวจรับแล้ว ไม่เต็มเดือนคิดรายวัน (เดือนละ 30 วัน)",
    "tor_fine": "ว่าง = ไม่กำหนดค่าปรับ (ว 727 ลว. 22 ก.ย. 2569) จ่ายเฉพาะวันที่ส่งมอบงานครบถ้วน",
    "tor_warranty": "ว่าง = ไม่มี และไม่ต้องวางหลักประกันสัญญา ตามหนังสือ กค (กวจ) 0405.2/ว 727 ลว. 22 ก.ย. 2569",
}


class ExtraSections(QWidget):
    """หัวข้อ TOR เพิ่มเติม ข้อ 11, 12 … (เจ้าของ 25 ธ.ค. 2569: «เพิ่มปุ่มครั้งละ 1 ปุ่ม ตั้งหัวข้อได้ กรณีมีมากกว่า 10 ข้อ»)."""

    def __init__(self, items, first=11):
        super().__init__()
        self.first = first
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.rows = []
        self.box = QVBoxLayout()
        self.lay.addLayout(self.box)
        b = QPushButton(T("+ เพิ่มหัวข้อ (ข้อ 11, 12 …)"))
        b.clicked.connect(lambda: self.add())
        bl = QHBoxLayout()
        bl.addWidget(b)
        bl.addStretch(1)
        self.lay.addLayout(bl)
        for h, t in items or []:
            self.add(h, t)

    def add(self, head="", text=""):
        from PySide6.QtWidgets import QLineEdit, QPlainTextEdit
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        no = QLabel()
        hd = QLineEdit(head)
        hd.setPlaceholderText(T("ชื่อหัวข้อ เช่น การจ่ายค่าตอบแทนกรณีลา"))
        tx = QPlainTextEdit(text)
        tx.setFixedHeight(px(96))
        tx.setPlaceholderText(T("รายละเอียดของหัวข้อนี้"))
        rm = QPushButton(T("ลบหัวข้อนี้"))
        g.addWidget(no, 0, 0, Qt.AlignRight)
        g.addWidget(hd, 0, 1)
        g.addWidget(rm, 0, 2)
        g.addWidget(tx, 1, 1, 1, 2)
        g.setColumnStretch(1, 1)
        rec = (w, no, hd, tx)
        rm.clicked.connect(lambda: self.remove(rec))
        self.rows.append(rec)
        self.box.addWidget(w)
        self._renumber()
        hd.setFocus()
        return rec

    def remove(self, rec):
        self.rows.remove(rec)
        rec[0].setParent(None)
        rec[0].deleteLater()
        self._renumber()

    def _renumber(self):
        for i, (_, no, _, _) in enumerate(self.rows, self.first):
            no.setText(f"{i}.")

    def items(self):
        return [[hd.text().strip(), tx.toPlainText().strip()] for _, _, hd, tx in self.rows
                if hd.text().strip() or tx.toPlainText().strip()]


def job_dialog(parent, store, main_fields, values, jid=None, fy=None):
    """หน้าต่าง «งานที่จะจ้าง» 2 แท็บ: ข้อมูลงาน / TOR 10 หัวข้อ (ว 159) + หัวข้อเพิ่ม ข้อ 11 ….
    แท็บ TOR ดึงข้อมูลงานและรายการงบประมาณของกองในปีงบประมาณนั้น (หมวดค่าใช้สอย › ค่าจ้างเหมาบริการ) มาแสดง/ใส่ให้.
    คืน (ค่าของงาน, ค่า TOR ข้อ 5–10 + budget_item_id + tor_extra) หรือ None."""
    from . import hire_reports as HR
    from .reports import money as _m
    fy = fy or TD.fiscal_year(TD.today())
    tor_fields = [("background", "1. ความเป็นมา", "multi"), ("objective", "2. วัตถุประสงค์", "multi"),
                  ("qualifications", "3. คุณสมบัติผู้ยื่นข้อเสนอ", "multi"),
                  ("scope", "4. ขอบเขตของงาน", "multi"),
                  ("tor_delivery", "5. กำหนดเวลาส่งมอบงาน", "multi"),
                  ("tor_criteria", "6. หลักเกณฑ์การพิจารณาคัดเลือกข้อเสนอ", "multi"),
                  ("tor_budget", "7. วงเงินงบประมาณ", "multi"), ("tor_payment", "8. งวดงานและการจ่ายเงิน", "multi"),
                  ("tor_fine", "9. อัตราค่าปรับ", "multi"),
                  ("tor_warranty", "10. ระยะเวลารับประกันความชำรุดบกพร่อง", "multi")]
    vals = dict(values)
    info = store.case_info("job", jid) if jid else {}
    vals.update(info)
    try:
        extra_items = json.loads(info.get("tor_extra") or "[]")
    except ValueError:
        extra_items = []
    tor_tab = f"TOR 10 หัวข้อ (ว 159) · งบประมาณ ปี {fy}"
    tabs = [("ข้อมูลงาน", "", main_fields),
            (tor_tab, "ที่มา: หนังสือ ว 159 ลว. 20 มี.ค. 2566 (ร่าง TOR อย่างน้อย 10 หัวข้อ) · ว 877 ลว. 8 ธ.ค. 2568 "
             "(งานจ้างเหมาบริการบุคคลธรรมดา) · ว 727 ลว. 22 ก.ย. 2569 (ยกเว้นค่าปรับ/หลักประกัน) — ช่องที่ว่างใช้ข้อความ"
             "ที่แสดงจาง ๆ (ดึงจากข้อมูลงานและงบประมาณจริง) · กด «ดึงข้อมูลมาใส่» เพื่อแก้ไขต่อ", tor_fields)]
    bar = QWidget()
    hl = QHBoxLayout(bar)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.addWidget(QLabel(T(f"รายการงบประมาณ ปี {fy} ของกอง")))
    bcombo = QComboBox()
    bcombo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    bcombo.setMinimumContentsLength(30)
    hl.addWidget(bcombo, 1)
    pull = QPushButton(T("ดึงข้อมูลงานและงบประมาณมาใส่"))
    pull.setObjectName("primary")
    hl.addWidget(pull)
    more = ExtraSections(extra_items)
    dlg = TabbedForm(parent, T("งานที่จะจ้าง"), "", tabs, vals, hints=HIRE_TOR_HINTS,
                     extra={tor_tab: [("", bar, "top"), ("", more)]})
    tor_keys = [k for k, *_ in tor_fields]
    saved_bid = int(info["budget_item_id"]) if str(info.get("budget_item_id") or "").isdigit() else None

    def job_now():
        j = dict(values)
        j.update({k: v for k, v in dlg.form_values().items() if k not in tor_keys})
        if jid:
            j["id"] = jid
        return j

    def fill_items(*_):
        did = dlg.w["division_id"][1].currentData() if "division_id" in dlg.w else values.get("division_id")
        top = store.top_division(did) if did else None
        cur = bcombo.currentData() or saved_bid
        bcombo.blockSignals(True)
        bcombo.clear()
        items = store.hire_budget_items(fy, top["id"]) if top else []
        for b in items:
            bal = store.balance(b["id"])
            bcombo.addItem(f"{b['category']} › {b['name']} · {T('คงเหลือ')} {_m(bal['available'])}", b["id"])
            if bal["available"] <= 0 and b["id"] != cur:
                bcombo.model().item(bcombo.count() - 1).setEnabled(False)
        if not items:
            bcombo.addItem(T(f"— {top['name'] if top else 'กอง'} ยังไม่มีรายการค่าจ้างเหมาบริการ ปี {fy} "
                             "(กำหนดกองให้รายการงบประมาณก่อน)"), None)
        i = bcombo.findData(cur)
        bcombo.setCurrentIndex(i if i >= 0 else 0)
        bcombo.blockSignals(False)
        show_hints()

    def show_hints(*_):
        t = HR.tor_texts(store, job_now(), fy, bcombo.currentData())
        for k in tor_keys:
            w = dlg.w[k][1]
            if hasattr(w, "setPlaceholderText"):
                w.setPlaceholderText(T("ว่าง = ") + t[k])

    def do_pull():
        t = HR.tor_texts(store, job_now(), fy, bcombo.currentData())
        filled = [k for k in tor_keys if dlg.w[k][1].toPlainText().strip()]
        over = bool(filled) and QMessageBox.question(
            dlg, T("งานที่จะจ้าง"), T(f"มีข้อความที่แก้ไว้แล้ว {len(filled)} ข้อ — แทนที่ด้วยข้อมูลที่ดึงมาด้วยหรือไม่?\n"
                                      "(ไม่ = เติมเฉพาะข้อที่ยังว่าง)")) == QMessageBox.Yes
        for k in tor_keys:
            w = dlg.w[k][1]
            if over or not w.toPlainText().strip():
                w.setPlainText(t[k])

    def add_qual_line():
        """ข้อ 3: เพิ่มบรรทัดคุณสมบัติ 3.N ต่อท้าย (ช่องว่างเติมรายการตามมาตรา 64 ให้ก่อน)."""
        w = dlg.w["qualifications"][1]
        txt = w.toPlainText().rstrip()
        if not txt:
            txt = HR.tor_texts(store, job_now(), fy, bcombo.currentData())["qualifications"]
        n = max([int(x) for x in re.findall(r"^3\.(\d+)", txt, re.M)] or [0]) + 1
        w.setPlainText(f"{txt}\n3.{n} ")
        w.setFocus()
        cur = w.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        w.setTextCursor(cur)

    qw = dlg.w["qualifications"][1]
    grid = qw.parentWidget().layout()
    r_, _, _, _ = grid.getItemPosition(grid.indexOf(qw))
    qbtn = QPushButton(T("+ เพิ่มบรรทัด (3.x)"))
    qbtn.clicked.connect(add_qual_line)
    grid.addWidget(qbtn, r_, 0, Qt.AlignRight | Qt.AlignBottom)
    qw.setFixedHeight(px(160))

    if "division_id" in dlg.w:
        dlg.w["division_id"][1].currentIndexChanged.connect(fill_items)
    bcombo.currentIndexChanged.connect(show_hints)
    dlg.tabs.currentChanged.connect(show_hints)
    pull.clicked.connect(do_pull)
    fill_items()
    if not dlg.exec():
        return None
    v = dlg.form_values()
    tor = {k: v.pop(k) for k in HIRE_TOR_KEYS}
    tor["budget_item_id"] = bcombo.currentData() or ""
    tor["tor_extra"] = more.items()
    return v, tor
