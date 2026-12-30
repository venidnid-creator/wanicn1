# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2569 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ)
"""หน้าต่างหลักของ «พัสดุเวนิช» (VENIT SUPPLY)."""
from __future__ import annotations

from html import escape

import re

import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QSpinBox, QSplitter, QStackedWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import DEVELOPER, PRODUCT_EN, PRODUCT_TH, QUALIFICATION, __version__
from . import db as DB
from . import i18n
from . import hire_reports as HR
from . import reports as R
from . import thaidate as TD
from .i18n import T
from .widgets import (MUTED, NAVY, ORANGE, ZOOMS, FormDialog, fit_to_screen, make_style, pt, px, scrolled, error, fill, need_selection,
                      search_box, searchable, selected_id, table)

FREE_USE = "โปรแกรมใช้ได้ฟรี ไม่มีค่าลิขสิทธิ์"
SUPPORT = "สนใจสนับสนุนผู้พัฒนา สามารถทำได้ที่"
BANK = "ธนาคารกรุงศรีอยุธยา สาขาโลตัส ถลาง ภูเก็ต"
ACCOUNT_NAME = "นายเวนิช ธัมมะวงษ์"
ACCOUNT_NO = "666-1-32472-1"
ACCOUNT_TYPE = "บัญชีออมทรัพย์"
CONTACT_PHONE = "093-5838348"
CONTACT_LINE = "https://line.me/ti/p/E-p-C9tCEx"


def asset_path(name) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "assets" / name


def default_db() -> Path:
    docs = Path.home() / "Documents"
    folder = (docs if docs.exists() else Path.home()) / "VenitSupply"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "พัสดุ.vsdb"


def page(title, hint=""):
    w = QWidget()
    w.setObjectName("page")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(22, 16, 22, 16)
    t = QLabel(T(title))
    t.setObjectName("title")
    lay.addWidget(t)
    if hint:
        h = QLabel(T(hint))
        h.setObjectName("hint")
        h.setWordWrap(True)
        lay.addWidget(h)
    return w, lay


def buttons(*specs):
    from .widgets import FlowRow
    row = FlowRow()                       # ปุ่มยาวเกินจอขึ้นบรรทัดใหม่เอง (เจ้าของ 22 ธ.ค. «จัดหน้าจอให้ดูได้ครบทุกข้อมูล»)
    out = []
    for text, fn, *primary in specs:
        if text is None:
            row.addStretch(1)
            continue
        b = QPushButton(T(text))
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(fn)
        row.addWidget(b)
        out.append(b)
    return row, out


def save_report(parent, rep: R.Report, kind="pdf"):
    ext = {"pdf": "pdf", "docx": "docx"}.get(kind, "xlsx")
    name = re.sub(r'[\\/:*?"<>|]', "", rep.title).replace(" ", "_")[:80] + "." + ext
    xa4, xa3 = "Excel จัดหน้าพิมพ์ A4 (*.xlsx)", "Excel จัดหน้าพิมพ์ A3 (*.xlsx)"
    filt = {"pdf": "PDF (*.pdf)", "docx": "Word (*.docx)"}.get(kind, f"{xa4};;{xa3}")
    path, chosen = QFileDialog.getSaveFileName(parent, T("บันทึก"), str(default_db().parent / name), filt)
    if not path:
        return None
    try:
        if kind in ("pdf", "docx"):
            {"pdf": R.to_pdf, "docx": R.to_docx}[kind](rep, path)
        else:                                  # ตาราง Excel พร้อมพิมพ์ — เลือกกระดาษ A4/A3 จากชนิดไฟล์
            if not path.lower().endswith((".xlsx", ".xlsm")):
                path += ".xlsx"
            R.to_xlsx(rep, path, paper="A3" if "A3" in (chosen or "") else "A4")
    except Exception as exc:  # noqa: BLE001
        error(parent, exc)
        return None
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    return path


# =================================================================== pages
class HomePage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("หน้าหลัก")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(w)
        self.sub = QLabel()
        self.sub.setObjectName("hint")
        self.sub.setWordWrap(True)
        lay.addWidget(self.sub)
        body = QHBoxLayout()
        lay.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 3)
        self.grid = QGridLayout()
        left.addLayout(self.grid)
        self.cards = {}
        keys = ["งบประมาณปีนี้", "จองเงิน + ก่อหนี้ผูกพัน", "เบิกจ่ายแล้ว", "งบประมาณคงเหลือ",
                "ครุภัณฑ์ที่ใช้อยู่", "มูลค่าครุภัณฑ์", "มูลค่าสุทธิ", "ค่าเสื่อมปีนี้",
                "รายการวัสดุ", "มูลค่าวัสดุคงเหลือ", "ยืมอยู่", "ตรวจแล้ว"]
        self.cardlabels = {}
        for i, k in enumerate(keys):
            f = QFrame()
            f.setObjectName("card")
            v = QVBoxLayout(f)
            val = QLabel("0")
            val.setObjectName("cardvalue")
            lab = QLabel(T(k))
            lab.setObjectName("cardlabel")
            v.addWidget(val)
            v.addWidget(lab)
            self.grid.addWidget(f, i // 4, i % 4)
            self.cards[k] = val
            self.cardlabels[k] = lab
        lists = QHBoxLayout()
        left.addLayout(lists, 1)
        g1 = QGroupBox(T("วัสดุต่ำกว่าจุดสั่งซื้อ"))
        self.low = QListWidget()
        self.low.setWordWrap(True)
        QVBoxLayout(g1).addWidget(self.low)
        g2 = QGroupBox(T("เกินกำหนดคืน"))
        self.over = QListWidget()
        self.over.setWordWrap(True)
        QVBoxLayout(g2).addWidget(self.over)
        g3 = QGroupBox(T("สถานะครุภัณฑ์"))
        self.status = QListWidget()
        QVBoxLayout(g3).addWidget(self.status)
        g4 = QGroupBox(T("อายุการใช้งานครุภัณฑ์ (แจ้งเตือน)"))
        self.life = QListWidget()
        self.life.setWordWrap(True)
        self.life.itemDoubleClicked.connect(self._open_life)
        QVBoxLayout(g4).addWidget(self.life)
        for g in (g4, g1, g2, g3):
            lists.addWidget(g)
        dev = QScrollArea()
        dev.setWidgetResizable(True)
        dev.setFrameShape(QFrame.NoFrame)
        dev.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dev.setWidget(self.developer_panel())
        dev.setFixedWidth(px(350))
        body.addWidget(dev, 0)

    def developer_panel(self):
        f = QFrame()
        f.setObjectName("card")
        f.setFixedWidth(px(330))
        v = QVBoxLayout(f)
        v.setAlignment(Qt.AlignTop)
        photo = QLabel()
        pm = QPixmap(str(asset_path("developer.jpg")))
        if not pm.isNull():
            photo.setPixmap(pm.scaledToWidth(px(110), Qt.SmoothTransformation))
        v.addWidget(photo, 0, Qt.AlignHCenter)
        name = QLabel(f"<b>{DEVELOPER}</b><br>{QUALIFICATION}")
        name.setAlignment(Qt.AlignCenter)
        v.addWidget(name)
        free = QLabel(f"<b style='color:{ORANGE}'>{T(FREE_USE)}</b>")
        free.setAlignment(Qt.AlignCenter)
        free.setWordWrap(True)
        v.addWidget(free)
        c = QLabel(f"{T('ติดต่อผู้พัฒนาระบบ')}<br>โทร {CONTACT_PHONE}")
        c.setAlignment(Qt.AlignCenter)
        v.addWidget(c)
        qr = QLabel()
        q = QPixmap(str(asset_path("contact-qr.png")))
        if not q.isNull():
            qr.setPixmap(q.scaledToWidth(px(96), Qt.SmoothTransformation))
        qr.setCursor(Qt.PointingHandCursor)
        qr.mousePressEvent = lambda e: QDesktopServices.openUrl(QUrl(CONTACT_LINE))
        v.addWidget(qr, 0, Qt.AlignHCenter)
        ql = QLabel(T("สแกนเพิ่มเพื่อน LINE"))
        ql.setObjectName("hint")
        ql.setAlignment(Qt.AlignCenter)
        v.addWidget(ql)
        bank = QLabel(f"<span style='font-size:{pt(12)}pt'>{T(SUPPORT)}<br>{BANK}<br>{ACCOUNT_TYPE} "
                      f"{ACCOUNT_NAME}</span><br>"
                      f"<b style='font-size:{pt(17)}pt; color:{NAVY}'>{ACCOUNT_NO}</b>")
        bank.setAlignment(Qt.AlignCenter)
        bank.setWordWrap(True)
        v.addWidget(bank)
        cp = QPushButton(T("คัดลอกเลขบัญชี"))

        def copy():
            QGuiApplication.clipboard().setText(ACCOUNT_NO.replace("-", ""))
            cp.setText(T("คัดลอกแล้ว"))
        cp.clicked.connect(copy)
        v.addWidget(cp)
        # อายุการใช้งาน (เหมือน WANICNSURVEY): ครบ 1 ปี ขอรหัสผ่านจากผู้พัฒนา
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color:#DCD6C8")
        v.addWidget(line)
        self.lic_label = QLabel()
        self.lic_label.setAlignment(Qt.AlignCenter)
        self.lic_label.setWordWrap(True)
        self.lic_label.setTextFormat(Qt.RichText)
        self.lic_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.lic_label)
        lb = QPushButton(T("ลงทะเบียนผู้ใช้ / ต่ออายุ…"))
        lb.clicked.connect(self.renew)
        v.addWidget(lb)
        self._show_license()
        return f

    def _license(self):
        from . import license as L
        return L, L.License()

    def _show_license(self):
        try:
            L, lic = self._license()
        except Exception:  # noqa: BLE001 — never stop the home page for this
            self.lic_label.setText("")
            return
        text, color = L.badge_text(lic)
        self.lic_label.setText(
            f"<span style='font-size:{pt(12)}pt'><b style='color:{color}'>{text.replace('🔑 ', '')}</b><br>"
            f"{L.user_text(lic)}<br>{T('หมายเลขเครื่อง')} <b style='color:#1D4ED8'>{lic.machine}</b></span>")
        self.lic_label.setToolTip(T("ใช้ได้ฟรีครั้งละ 1 ปี — ครบปีแจ้งอีเมลและหมายเลขเครื่องแก่ผู้พัฒนา เพื่อขอรหัสผ่าน "
                                    f"(ครั้งที่ต่ออายุ {lic.request_n})"))

    def renew(self):
        L, lic = self._license()
        L._dialog(lic, self, warning=not lic.expired).exec()
        self._show_license()

    def refresh(self):
        s = self.win.store.summary()
        self.sub.setText(f"{self.win.store.setting('org_name') or ''}   ·   "
                         f"{T('ปีงบประมาณ')} {s['fy']}   ·   {T('ไฟล์ฐานข้อมูล')}: {Path(self.win.store.path).name}")
        vals = {"งบประมาณปีนี้": f"{s['b_budget']:,.2f}", "จองเงิน + ก่อหนี้ผูกพัน": f"{s['b_bound']:,.2f}",
                "เบิกจ่ายแล้ว": f"{s['b_paid']:,.2f}", "งบประมาณคงเหลือ": f"{s['b_left']:,.2f}",
                "ครุภัณฑ์ที่ใช้อยู่": f"{s['assets']:,}", "มูลค่าครุภัณฑ์": f"{s['asset_value']:,.2f}",
                "มูลค่าสุทธิ": f"{s['book_value']:,.2f}", "ค่าเสื่อมปีนี้": f"{s['dep_year']:,.2f}",
                "รายการวัสดุ": f"{s['materials']:,}", "มูลค่าวัสดุคงเหลือ": f"{s['material_value']:,.2f}",
                "ยืมอยู่": f"{s['loans_open']:,}  ({T('เกินกำหนดคืน')} {s['overdue']})",
                "ตรวจแล้ว": f"{s['inspected']:,} / {s['to_inspect']:,}"}
        self.cardlabels["ตรวจแล้ว"].setText(f"{T('ตรวจแล้ว')} ({T('ปีงบประมาณ')} {s['inspect_fy']})")
        for k, v in vals.items():
            self.cards[k].setText(v)
        self.low.clear()
        for m in s["low_stock"]:
            self.low.addItem(f"{m['code']} {m['name']} — {T('คงเหลือ')} {R.qty(m['qty'])} {m['unit']}")
        if not s["low_stock"]:
            self.low.addItem(T("ไม่มี"))
        self.over.clear()
        for ln in self.win.store.overdue():
            self.over.addItem(f"{ln['number']} {ln['asset_name']} — {ln['borrower']} "
                              f"({T('กำหนดคืน')} {TD.thai(ln['due_date'])})")
        if not self.over.count():
            self.over.addItem(T("ไม่มี"))
        self.status.clear()
        for k, n in s["by_status"].items():
            self.status.addItem(f"{T(k)}: {n:,}")
        al = self.win.store.life_alerts()
        self.life.clear()
        for key, label, color in (("expired", "หมดอายุการใช้งานแล้ว", "#C72B1E"),
                                  ("month", "จะหมดอายุภายใน 1 เดือน", "#B45309"),
                                  ("year", "จะหมดอายุภายใน 1 ปี", "#B45309")):
            it = QListWidgetItem(f"{T(label)}: {al[key]:,} {T('รายการ')}")
            it.setForeground(QColor(color if al[key] else MUTED))
            it.setData(Qt.UserRole, key)
            self.life.addItem(it)
        ga = self.win.store.guarantee_alerts()
        for key, label, color in (("bond_due", "หลักประกันสัญญาถึงกำหนดคืน (ข้อ 169)", "#C72B1E"),
                                  ("warranty_soon", "ประกันความชำรุดบกพร่องจะสิ้นสุดภายใน 60 วัน", "#B45309"),
                                  ("unknown", "ตรวจรับแล้ว ยังไม่ระบุประกัน/หลักประกัน", "#B45309")):
            it = QListWidgetItem(f"{T(label)}: {len(ga[key]):,} {T('รายการ')}")
            it.setForeground(QColor(color if ga[key] else MUTED))
            it.setData(Qt.UserRole, "g:" + key)
            it.setToolTip("\n".join(g["number"] + " " + T(g["b_text"] if key == "bond_due" else g["w_text"])
                                     for g in ga[key][:20]))
            self.life.addItem(it)
        self.life.addItem(T("ดับเบิลคลิกเพื่อดูรายการ"))

    def _open_life(self, item):
        key = item.data(Qt.UserRole)
        if key and str(key).startswith("g:"):
            s = self.win.store
            self.win.preview(R.guarantee_register(s, TD.fiscal_year(TD.today())))
            return
        if key:
            self.win.go(self.win.pages.index(self.win.assets))
            self.win.assets.show_state({"expired": "หมดอายุแล้ว", "month": "เหลือไม่เกิน 1 ปี",
                                        "year": "เหลือไม่เกิน 1 ปี"}[key])


class GuaranteeLabel(QLabel):
    """แถบบอกที่มาจากการจัดซื้อ: วันตรวจรับ · ประกันความชำรุดบกพร่อง · หลักประกันสัญญา (เจ้าของ 25 ธ.ค. 2569).

    คลิกลิงก์ = ไปหน้าจัดซื้อจัดจ้างที่รายการนั้น."""

    COLORS = {"อยู่ในระยะประกัน": "#1E7B3A", "พ้นระยะประกัน": MUTED, "ไม่มี": MUTED, "ยังไม่ระบุ": "#B26A00",
              "รอตรวจรับ": "#B26A00", "ถือไว้": "#1E5AA8", "ถึงกำหนดคืน": "#C62828", "คืนแล้ว": MUTED}

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setObjectName("hint")
        self.linkActivated.connect(self._go)
        self.show_list([])

    def _go(self, link):
        try:
            pid = int(link.split(":")[1])
        except (IndexError, ValueError):
            return
        pp = getattr(self.win, "procs", None)
        if pp is None:
            return
        self.win.go(self.win.pages.index(pp))
        if hasattr(pp, "select_pid"):
            pp.select_pid(pid)

    def _one(self, g):
        c = self.COLORS
        return (f"<a href='proc:{g['pid']}'>{escape(g['number'])}</a> · "
                + (f"<b>{T('ตรวจรับ')} {TD.thai(g['inspect_date'])}</b>" if g["inspect_date"] else
                   f"<b style='color:#B26A00'>{T('ยังไม่ตรวจรับ')}</b>")
                + (f" · {T('ผู้ขาย')} {escape(g['vendor'])}" if g["vendor"] else "")
                + f"<br><span style='color:{c[g['w_state']]}'>• {escape(T(g['w_text']))}</span>"
                + f"<br><span style='color:{c[g['b_state']]}'>• {escape(T(g['b_text']))}</span>")

    def show_asset(self, aid):
        g = self.win.store.asset_guarantee(aid) if aid is not None else None
        if aid is None:
            self.show_list([])
        elif g is None:
            self.setText(T("ที่มา: ไม่ได้มาจากการจัดซื้อในโปรแกรม (บันทึกเอง/นำเข้า) — ไม่มีข้อมูลการตรวจรับและหลักประกัน"))
        else:
            self.show_list([g])

    def show_list(self, gs):
        if not gs:
            self.setText(T("เลือกรายการเพื่อดู: วันตรวจรับ · ประกันความชำรุดบกพร่อง · หลักประกันสัญญา (จากการจัดซื้อ)"))
            return
        self.setText("<br>".join(self._one(g) for g in gs[:4]) +
                     (f"<br>{T('และอีก')} {len(gs) - 4} {T('ครั้ง')}" if len(gs) > 4 else ""))


class AssetPage(QWidget):
    HEAD = ["ลำดับ", "เลขรหัสครุภัณฑ์", "รายการ ", "ประเภท", "หน่วยงาน", "วันที่ได้มา", "ราคาต่อหน่วย (บาท)",
            "อายุ (ปี)", "หมดอายุ", "อายุการใช้งาน", "สถานะ", "ข้อเสนอ (ระเบียบฯ ข้อ 213–215)"]

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("ครุภัณฑ์", "ทะเบียนครุภัณฑ์ — อายุการใช้งานตามประกาศของหน่วยงาน · สีอายุ: แดง = หมดอายุแล้ว · "
                      "ส้ม = เหลือไม่เกิน 1 ปี · เขียว = มากกว่า 1 ปี · แยกตามกองและปีที่ได้มา เพื่อพิจารณาซ่อมแซม "
                      "ปรับปรุง หรือจำหน่าย (ขายทอดตลาด)")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("ค้นหา…"))
        self.search.textChanged.connect(self.refresh)
        self.filter = QComboBox()
        self.filter.addItem(T("ทุกสถานะ"), None)
        for s in DB.STATUSES:
            self.filter.addItem(T(s), s)
        self.dept = QComboBox()
        self.fyf = QComboBox()
        self.cat = QComboBox()
        self.state = QComboBox()
        for k in ("", "หมดอายุแล้ว", "เหลือไม่เกิน 1 ปี", "มากกว่า 1 ปี", "ไม่ทราบ"):
            self.state.addItem(T(k or "ทุกอายุการใช้งาน"), k or None)
        for wdg in (self.filter, self.dept, self.fyf, self.cat, self.state):
            wdg.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        for wdg in (self.dept, self.fyf, self.cat, self.state, self.filter):
            top.addWidget(wdg)
        lay.addLayout(top)
        self.alert = QLabel()
        self.alert.setTextFormat(Qt.RichText)
        lay.addWidget(self.alert)
        self.t = table([h.replace("ราคาต่อหน่วย (บาท)", "ราคา/หน่วย\n(บาท)").replace(" (ระเบียบฯ ", "\n(")
                        .replace("อายุการใช้งาน", "อายุการ\nใช้งาน").replace("อายุ (ปี)", "อายุ\n(ปี)")
                        for h in self.HEAD], stretch=2)
        # พอดีจอ 1366 (เจ้าของ 22 ธ.ค. «จัดหน้าจอให้ดูได้ครบทุกข้อมูล»): รายการยืด คอลัมน์อื่นกว้างพอดีข้อมูล ตัดบรรทัดได้
        from .widgets import fit_columns
        fit_columns(self.t, {0: "ลำดับ", 1: "0701-03-0001/2565", 3: "ครุภัณฑ์สำนัก", 4: "งานธุรการ",
                             5: "30 ก.ย. 2570", 6: "789,000.00", 7: "อายุ", 8: "30 ก.ย. 2570",
                             9: "มากกว่า 1", 10: "ใช้งาน", 11: "ใช้งานตามปกติ"}, stretch=2)
        self.t.horizontalHeader().setMinimumSectionSize(px(40))
        self.t.setWordWrap(True)
        self.t.doubleClicked.connect(self.edit)
        lay.addWidget(self.t, 1)
        self.src = GuaranteeLabel(win)
        self.t.itemSelectionChanged.connect(lambda: self.src.show_asset(selected_id(self.t)))
        lay.addWidget(self.src)
        row, _ = buttons(("เพิ่ม", self.add, True), ("แก้ไข", self.edit), ("ลบ", self.delete),
                         (None, None), ("นำเข้าผลตรวจสอบ (Excel)", self.import_xlsx),
                         ("พิจารณาซ่อม/จำหน่าย", self.consider), ("ทะเบียนคุม", self.card),
                         ("ยืมครุภัณฑ์", self.lend), ("จำหน่าย", self.dispose), ("ส่งออกตาราง", self.export))
        lay.addLayout(row)
        self._combos_loaded = False

    def _load_combos(self):
        s = self.win.store
        for box, items, first in (
                (self.dept, [(d["id"], d["name"]) for d in s.departments()], "ทุกกอง/หน่วยงาน"),
                (self.cat, [(c["id"], f"{c['code']} {c['name']}") for c in s.categories("asset")], "ทุกประเภท"),
                (self.fyf, [(y, f"{T('ได้มาปีงบประมาณ')} {y}") for y in sorted(
                    {TD.fiscal_year(a["acquire_date"]) for a in s.q("SELECT acquire_date FROM assets "
                                                                    "WHERE acquire_date IS NOT NULL")},
                    reverse=True)], "ทุกปีที่ได้มา")):
            cur = box.currentData()
            box.blockSignals(True)
            box.clear()
            box.addItem(T(first), None)
            for k, v in items:
                box.addItem(v, k)
            box.setCurrentIndex(max(0, box.findData(cur)))
            box.blockSignals(False)

    def show_state(self, state=None, category_id=None):
        self._load_combos()
        for box, v in ((self.state, state), (self.cat, category_id)):
            box.blockSignals(True)
            box.setCurrentIndex(max(0, box.findData(v)))
            box.blockSignals(False)
        self.refresh()

    def refresh(self):
        s = self.win.store
        self._load_combos()
        rows = s.lifecycle_rows(self.fyf.currentData(), self.dept.currentData(), self.state.currentData(),
                                self.filter.currentData(), self.search.text().strip())
        if self.cat.currentData():
            rows = [r for r in rows if r["asset"]["category_id"] == self.cat.currentData()]
        if self.filter.currentData() == "จำหน่ายแล้ว":
            rows = [dict(asset=a, **s.asset_life(a), suggestion="จำหน่ายแล้ว")
                    for a in s.assets(self.search.text().strip(), "จำหน่ายแล้ว")]
        self.t.setUpdatesEnabled(False)
        fill(self.t, [[n, r["asset"]["number"], r["asset"]["name"], r["asset"]["category"], r["asset"]["department"],
                       TD.thai(r["asset"]["acquire_date"]) or T("ไม่ทราบวันที่"), float(r["asset"]["price"] or 0),
                       f"{r['life']:g}" if r["life"] else "", TD.thai(r["end"]), T(r["state"]),
                       T(r["asset"]["status"]), r["suggestion"]] for n, r in enumerate(rows, 1)],
             ids=[r["asset"]["id"] for r in rows])
        for i, r in enumerate(rows):
            self.t.item(i, 0).setTextAlignment(Qt.AlignCenter)
            if r["color"]:
                for c in (8, 9):
                    self.t.item(i, c).setBackground(QColor(r["color"]))
        self.t.setUpdatesEnabled(True)
        al = s.life_alerts()
        val = sum(float(r["asset"]["price"] or 0) for r in rows)
        self.alert.setText(
            f"{T('แสดง')} <b>{len(rows):,}</b> {T('รายการ')} ({T('มูลค่า')} {val:,.2f} {T('บาท')}) · "
            f"<span style='background:#F8C9C4'>&nbsp;{T('หมดอายุแล้ว')} {al['expired']:,}&nbsp;</span> "
            f"<span style='background:#FDE3C8'>&nbsp;{T('ภายใน 1 เดือน')} {al['month']:,} · "
            f"{T('ภายใน 1 ปี')} {al['year']:,}&nbsp;</span>"
            f" · <span style='color:{MUTED}'>{T('เลือกรายการเพื่อดูวันตรวจรับ · ประกันความชำรุดบกพร่อง · หลักประกันสัญญา')}</span>")

    def import_xlsx(self):
        path, _ = QFileDialog.getOpenFileName(self, T("นำเข้าบัญชีผลการตรวจสอบพัสดุประจำปี"), "",
                                              "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            st = self.win.store.import_inspection_xlsx(path)
            self.win.store.attach_file("ครุภัณฑ์", path, title="บัญชีผลการตรวจสอบพัสดุประจำปี (ไฟล์ที่นำเข้า)",
                                       note=f"นำเข้า {st['total']:,} รายการ")
        except Exception as exc:  # noqa: BLE001
            return error(self, exc)
        sheets = "\n".join(f"  • {k}: {v:,}" for k, v in st["sheets"].items())
        QMessageBox.information(self, PRODUCT_TH, T(
            f"นำเข้าแล้ว {st['total']:,} รายการ — เพิ่มใหม่ {st['added']:,} · ปรับปรุงสถานะ {st['updated']:,}\n{sheets}\n"
            f"ส่วนประกอบที่รวมไว้ในหมายเหตุ {st['components']} · จัดประเภทไม่ได้ (ใส่ «ครุภัณฑ์อื่น») "
            f"{st['unclassified']} — ตรวจและแก้ประเภทได้"))
        self.win.refresh()

    def consider(self):
        self.win.preview(R.lifecycle_report(self.win.store, self.fyf.currentData(), self.dept.currentData(),
                                            self.state.currentData(), self.filter.currentData()))

    def fields(self):
        s = self.win.store
        cats = [(c["id"], f"{c['code']} {c['name']}") for c in s.categories("asset")]
        return [
            ("number", "เลขรหัสครุภัณฑ์", "text"), ("category_id", "ประเภท", "combo", cats),
            ("name", "รายการ ", "text"), ("brand", "ยี่ห้อ", "text"), ("model", "รุ่น", "text"),
            ("serial", "หมายเลขเครื่อง", "text"),
            ("unit", "หน่วยนับ", "edit-combo", ["เครื่อง", "ตัว", "ชุด", "คัน", "หลัง", "อัน"]),
            ("acquire_date", "วันที่ได้มา", "date"), ("price", "ราคาต่อหน่วย (บาท)", "money"),
            ("method", "วิธีได้มา", "edit-combo", DB.METHODS),
            ("budget", "แหล่งเงิน", "edit-combo", DB.BUDGETS),
            ("document_no", "เลขที่เอกสาร", "text"), ("vendor", "ผู้ขาย/ผู้รับจ้าง", "text"),
            ("department", "หน่วยงาน", "edit-combo", s.unit_names()),
            ("location", "สถานที่ตั้ง", "text"),
            ("custodian", "ผู้รับผิดชอบ", "edit-combo", s.person_names()),
            ("life_years", "อายุการใช้งาน (ปี)", "num"), ("salvage", "ราคาซาก (บาท)", "money"),
            ("status", "สถานะ", "combo", [x for x in DB.STATUSES if x != "จำหน่ายแล้ว"]),
            ("note", "หมายเหตุ", "multi"),
        ]

    def add(self):
        s = self.win.store
        first = s.categories("asset")[0]
        dlg = FormDialog(self, T("ครุภัณฑ์ใหม่"), self.fields(),
                         dict(life_years=first["life_years"], salvage=s.fnum("salvage", 1), status="ใช้งาน",
                              unit="เครื่อง"), hints={"number": T("เว้นว่างให้โปรแกรมออกเลขให้")})
        cat = dlg.w["category_id"][1]
        life = dlg.w["life_years"][1]

        def on_cat():
            r = s.one("SELECT life_years FROM categories WHERE id=?", (cat.currentData(),))
            if r:
                life.setValue(r["life_years"])
        cat.currentIndexChanged.connect(on_cat)
        if dlg.exec():
            try:
                s.save_asset(dlg.values())
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()

    def edit(self, *_):
        aid = selected_id(self.t)
        if aid is None:
            return need_selection(self)
        a = dict(self.win.store.asset(aid))
        dlg = FormDialog(self, T("แก้ไขครุภัณฑ์"), self.fields(), a)
        if dlg.exec():
            try:
                self.win.store.save_asset(dlg.values(), aid)
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()

    def delete(self):
        aid = selected_id(self.t)
        if aid is None:
            return need_selection(self)
        if QMessageBox.question(self, PRODUCT_TH, T("ลบรายการนี้?")) == QMessageBox.Yes:
            self.win.store.delete_asset(aid)
            self.win.refresh()

    def card(self):
        aid = selected_id(self.t)
        if aid is None:
            return need_selection(self)
        self.win.preview(R.asset_card(self.win.store, aid))

    def lend(self):
        aid = selected_id(self.t)
        if aid is None:
            return need_selection(self)
        self.win.loans.lend(aid)

    def dispose(self):
        aid = selected_id(self.t)
        if aid is None:
            return need_selection(self)
        a = self.win.store.asset(aid)
        dlg = FormDialog(self, f"{T('จำหน่ายครุภัณฑ์')} {a['number']}", [
            ("date", "วันที่จำหน่าย", "date"), ("method", "วิธีจำหน่าย", "combo", DB.DISPOSALS),
            ("amount", "จำนวนเงินที่ได้ (บาท)", "money"), ("doc", "เลขที่เอกสาร", "text")])
        if dlg.exec():
            v = dlg.values()
            self.win.store.dispose(aid, v["date"], v["method"], v["amount"], v["doc"])
            self.win.refresh()

    def export(self):
        save_report(self, R.lifecycle_report(self.win.store, self.fyf.currentData(), self.dept.currentData(),
                                             self.state.currentData(), self.filter.currentData()), "xlsx")


class MaterialPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("วัสดุ", "บัญชีวัสดุ — รับเข้า เบิกจ่าย คงเหลือ คิดราคาแบบเข้าก่อนออกก่อน (FIFO)")
        QVBoxLayout(self).addWidget(w)
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("ค้นหา…"))
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        self.src = QLabel()                 # จากการจัดซื้อ: ตรวจรับแล้วลงบัญชีอัตโนมัติ (เจ้าของ 25 ธ.ค. 2569)
        self.src.setWordWrap(True)
        self.src.setTextFormat(Qt.RichText)
        lay.addWidget(self.src)
        sp = QSplitter(Qt.Vertical)
        self.t = table(["รหัส", "ชื่อวัสดุ", "ประเภท", "หน่วยนับ", "คงเหลือ", "มูลค่า", "จุดสั่งซื้อ",
                        "สถานที่ตั้ง"])
        self.t.itemSelectionChanged.connect(self.show_card)
        self.t.doubleClicked.connect(self.edit)
        self.c = table(["วันที่", "รับจาก", "เลขที่เอกสาร", "ราคาต่อหน่วย (บาท)", "รับ", "จ่าย",
                        "คงเหลือ", "มูลค่า", "หมายเหตุ"], stretch=1)
        sp.addWidget(self.t)
        sp.addWidget(self.c)
        lay.addWidget(sp, 1)
        self.gl = GuaranteeLabel(win)
        lay.addWidget(self.gl)
        row, _ = buttons(("เพิ่มวัสดุ", self.add, True), ("แก้ไข", self.edit), ("ลบ", self.delete),
                         (None, None), ("รับเข้า", self.receive), ("เบิกจ่าย", self.issue),
                         ("ใบเบิก", self.slip), ("บัญชีวัสดุ", self.card))
        lay.addLayout(row)
        row, _ = buttons(("ดึงจากการจัดซื้อที่ตรวจรับแล้ว", self.pull), ("การซื้อวัสดุ (ตรวจรับแล้ว / รอตรวจรับ)…",
                                                                           self.purchases))
        lay.addLayout(row)

    def _src_text(self):
        mp = self.win.store.material_purchases()
        done = [x for x in mp if x["done"]]
        wait = [x for x in mp if not x["done"]]
        self.src.setText(
            f"<span style='color:{MUTED}'>{T('ข้อมูลมาจากการจัดซื้อ: เมื่อตรวจรับแล้ว วัสดุลงบัญชีวัสดุให้อัตโนมัติ')}</span> · "
            f"{T('การซื้อวัสดุตรวจรับแล้ว')} <b>{len(done)}</b> {T('รายการ')} · "
            f"{T('รอตรวจรับ')} <b style='color:#B26A00'>{len(wait)}</b> {T('รายการ')}"
            + (f" <span style='color:{MUTED}'>({T('จะขึ้นในบัญชีวัสดุเมื่อตรวจรับที่หน้าจัดซื้อจัดจ้าง')})</span>" if wait else ""))

    def pull(self):
        n = self.win.store.register_missing()
        QMessageBox.information(self, PRODUCT_TH, T(f"ดึงจากการจัดซื้อที่ตรวจรับแล้ว — ลงบัญชีเพิ่ม {n:,} รายการ")
                                if n else T("การจัดซื้อที่ตรวจรับแล้วลงบัญชีวัสดุครบแล้ว"))
        self.win.refresh()

    def purchases(self):
        s = self.win.store
        mp = s.material_purchases()
        d = QDialog(self)
        d.setWindowTitle(T("การซื้อวัสดุจากการจัดซื้อจัดจ้าง"))
        v = QVBoxLayout(d)
        t = table(["เลขที่", "วันที่ขอ", "รายการ", "ผู้ขาย", "จำนวนเงิน", "สถานะ", "วันตรวจรับ",
                   "ประกันความชำรุดบกพร่อง", "หลักประกันสัญญา", "ในบัญชีวัสดุ"], stretch=2)
        gs = [s.guarantee(x["p"]["id"]) for x in mp]
        fill(t, [[x["p"]["number"], TD.thai(x["p"]["date_request"]), x["p"]["title"], x["p"]["vendor"] or "",
                  float(x["p"]["contract_amount"] or x["p"]["amount"] or 0), x["p"]["status"],
                  TD.thai(x["p"]["inspect_date"]) or T("ยังไม่ตรวจรับ"),
                  {"ยังไม่ระบุ": T("ยังไม่ระบุ")}.get(g["w_state"], g["w_text"].replace("รับประกันความชำรุดบกพร่อง ", "")),
                  {"ยังไม่ระบุ": T("ยังไม่ระบุ")}.get(g["b_state"], g["b_text"].replace("หลักประกันสัญญา: ", "")),
                  T(f"ลงแล้ว {x['registered']} รายการ") if x["registered"] else
                  (T("ยังไม่ลง — กดดึงจากการจัดซื้อ") if x["done"] else T("รอตรวจรับ"))]
                 for x, g in zip(mp, gs)], right=(4,))
        for r, x in enumerate(mp):
            t.item(r, 9).setForeground(QColor("#1E7B3A" if x["registered"] else "#B26A00"))
        v.addWidget(t, 1)
        b = QPushButton(T("ปิด"))
        b.clicked.connect(d.accept)
        v.addWidget(b, 0, Qt.AlignRight)
        fit_to_screen(d, px(2000), px(1000))
        d.exec()

    def refresh(self):
        self._src_text()
        rows = self.win.store.materials(self.search.text().strip())
        fill(self.t, [[m["code"], m["name"], m["category"], m["unit"], R.qty(m["qty"]), float(m["value"]),
                       R.qty(m["min_qty"]), m["location"]] for m in rows], ids=[m["id"] for m in rows],
             right=(4, 6))
        for r, m in enumerate(rows):
            if m["min_qty"] and m["qty"] <= m["min_qty"]:
                self.t.item(r, 4).setForeground(Qt.red)
        self.show_card()

    def show_card(self):
        mid = selected_id(self.t)
        if mid is None:
            self.c.setRowCount(0)
            self.gl.show_list([])
            return
        self.gl.show_list(self.win.store.material_guarantees(mid))
        card = self.win.store.card(mid)
        fill(self.c, [[TD.thai(x["date"]), (x["party"] or "") + (f" ({x['department']})" if x["department"] else ""),
                       x["doc_no"], float(round(x["unit_price"], 2)),
                       R.qty(x["qty"]) if x["kind"] == "in" else "", R.qty(x["qty"]) if x["kind"] == "out" else "",
                       R.qty(x["bal_qty"]), float(x["bal_val"]), x["note"]] for x in card],
             ids=[x["id"] for x in card], right=(4, 5, 6))

    def fields(self):
        cats = [(c["id"], f"{c['code']} {c['name']}") for c in self.win.store.categories("material")]
        return [("code", "รหัส", "text"), ("name", "ชื่อวัสดุ", "text"), ("category_id", "ประเภท", "combo", cats),
                ("unit", "หน่วยนับ", "edit-combo", ["ชิ้น", "รีม", "กล่อง", "ด้าม", "ขวด", "ลิตร", "ถุง", "ม้วน"]),
                ("min_qty", "จุดสั่งซื้อ", "num"), ("location", "สถานที่ตั้ง", "text")]

    def add(self):
        dlg = FormDialog(self, T("เพิ่มวัสดุ"), self.fields(), dict(unit="ชิ้น"),
                         hints={"code": T("เว้นว่างให้โปรแกรมออกเลขให้")})
        if dlg.exec():
            try:
                self.win.store.save_material(dlg.values())
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()

    def edit(self, *_):
        mid = selected_id(self.t)
        if mid is None:
            return need_selection(self)
        m = dict(self.win.store.one("SELECT * FROM materials WHERE id=?", (mid,)))
        dlg = FormDialog(self, T("แก้ไข"), self.fields(), m)
        if dlg.exec():
            self.win.store.save_material(dlg.values(), mid)
            self.win.refresh()

    def delete(self):
        mid = selected_id(self.t)
        if mid is None:
            return need_selection(self)
        if QMessageBox.question(self, PRODUCT_TH, T("ลบรายการนี้?")) == QMessageBox.Yes:
            self.win.store.delete_material(mid)
            self.win.refresh()

    def receive(self):
        mid = selected_id(self.t)
        if mid is None:
            return need_selection(self)
        dlg = FormDialog(self, T("รับวัสดุเข้าคลัง"), [
            ("date", "วันที่", "date"), ("qty", "จำนวน", "num"), ("price", "ราคาต่อหน่วย (บาท)", "money"),
            ("doc", "เลขที่เอกสาร", "text"), ("party", "รับจาก", "text"), ("note", "หมายเหตุ", "text")])
        if dlg.exec():
            v = dlg.values()
            try:
                self.win.store.receive(mid, v["date"], v["qty"], v["price"], v["doc"], v["party"], v["note"])
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()

    def issue(self):
        mid = selected_id(self.t)
        if mid is None:
            return need_selection(self)
        s = self.win.store
        dlg = FormDialog(self, T("เบิกจ่ายวัสดุ"), [
            ("date", "วันที่", "date"), ("qty", "จำนวน", "num"), ("doc", "เลขที่เอกสาร", "text"),
            ("party", "ผู้เบิก", "edit-combo", s.person_names()),
            ("department", "หน่วยงานผู้เบิก", "edit-combo", s.unit_names()),
            ("note", "หมายเหตุ", "text")])
        if dlg.exec():
            v = dlg.values()
            try:
                mv = s.issue(mid, v["date"], v["qty"], v["doc"], v["party"], v["department"], v["note"])
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()
            self.win.preview(R.issue_slip(s, [mv]))

    def slip(self):
        mv = selected_id(self.c)
        if mv is None:
            return need_selection(self)
        row = self.win.store.one("SELECT kind FROM moves WHERE id=?", (mv,))
        if row and row["kind"] == "out":
            self.win.preview(R.issue_slip(self.win.store, [mv]))
        else:
            need_selection(self)

    def card(self):
        mid = selected_id(self.t)
        if mid is None:
            return need_selection(self)
        self.win.preview(R.stock_card(self.win.store, mid))


class LoanPage(QWidget):
    """ยืม-คืน: ครุภัณฑ์แยกตามกอง (ดึงจากทะเบียนครุภัณฑ์) + สถานะการยืม (เจ้าของ 25 ธ.ค. 2569)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("ยืม-คืน", "การยืมพัสดุ — บันทึกผู้ยืม กำหนดส่งคืน และติดตามการคืน (หมวด 9 ส่วนที่ 3) · "
                      "ครุภัณฑ์แยกตามกอง ดึงจากทะเบียนครุภัณฑ์")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("ค้นหาครุภัณฑ์ (เลขรหัส / ชื่อ)…"))
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        self.free_only = QCheckBox(T("เฉพาะที่ว่าง (ยืมได้)"))
        self.free_only.toggled.connect(self.show_assets)
        top.addWidget(self.free_only)
        lay.addLayout(top)
        vs = QSplitter(Qt.Vertical)
        hs = QSplitter(Qt.Horizontal)
        from PySide6.QtWidgets import QTreeWidget
        self.kong = QTreeWidget()
        self.kong.setHeaderLabels([T("กอง"), T("ครุภัณฑ์"), T("ถูกยืม")])
        self.kong.setRootIsDecorated(False)
        self.kong.itemSelectionChanged.connect(self.show_assets)
        hs.addWidget(self.kong)
        self.a = table(["เลขรหัสครุภัณฑ์", "รายการ", "ประเภท", "หน่วยงาน", "สถานะ", "การยืม"], stretch=1)
        self.a.doubleClicked.connect(lambda *_: self.lend(selected_id(self.a)))
        aw = QWidget()
        al_ = QVBoxLayout(aw)
        al_.setContentsMargins(0, 0, 0, 0)
        al_.addWidget(self.a, 1)
        self.src = GuaranteeLabel(win)
        self.a.itemSelectionChanged.connect(lambda: self.src.show_asset(selected_id(self.a)))
        al_.addWidget(self.src)
        hs.addWidget(aw)
        hs.setSizes([px(330), px(1000)])
        vs.addWidget(hs)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        h = QHBoxLayout()
        cap = QLabel(T("<b>บันทึกการยืม-คืน</b>"))
        cap.setTextFormat(Qt.RichText)
        h.addWidget(cap)
        self.open_only = QCheckBox(T("แสดงเฉพาะที่ยังไม่คืน"))
        self.open_only.toggled.connect(self.refresh_loans)
        h.addWidget(self.open_only)
        self.this_kong = QCheckBox(T("เฉพาะกองที่เลือก"))
        self.this_kong.setChecked(True)
        self.this_kong.toggled.connect(self.refresh_loans)
        h.addWidget(self.this_kong)
        h.addStretch(1)
        bl.addLayout(h)
        self.t = table(["เลขรหัสครุภัณฑ์", "รายการ ", "ผู้ยืม", "หน่วยงาน", "วัตถุประสงค์", "วันที่ยืม",
                        "กำหนดคืน", "วันที่คืน", "สภาพเมื่อคืน"], stretch=1)
        self.lsearch = search_box("ค้นหาบันทึกการยืม (ผู้ยืม / ครุภัณฑ์ / หน่วยงาน)…", [self.t])
        h.addWidget(self.lsearch, 1)
        bl.addWidget(self.t, 1)
        vs.addWidget(box)
        vs.setSizes([px(560), px(330)])
        lay.addWidget(vs, 1)
        row, _ = buttons(("ยืมครุภัณฑ์ที่เลือก", lambda: self.lend(selected_id(self.a)), True),
                         ("คืนครุภัณฑ์", self.back), (None, None), ("พิมพ์ PDF", self.pdf))
        lay.addLayout(row)
        self.groups = {}

    def cur_kong(self):
        it = self.kong.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def refresh(self):
        cur = self.cur_kong()
        self.groups = self.win.store.assets_by_kong(self.search.text().strip())
        self.kong.clear()
        from PySide6.QtWidgets import QTreeWidgetItem
        allit = QTreeWidgetItem([T("ทุกกอง"), f"{sum(len(v) for v in self.groups.values()):,}",
                                 f"{sum(1 for v in self.groups.values() for a in v if a['loan']):,}"])
        allit.setData(0, Qt.UserRole, "*")
        for c in (1, 2):
            allit.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        f = allit.font(0)
        f.setBold(True)
        allit.setFont(0, f)
        self.kong.addTopLevelItem(allit)
        sel = allit
        for k, v in self.groups.items():
            it = QTreeWidgetItem([k, f"{len(v):,}", f"{sum(1 for a in v if a['loan']):,}"])
            it.setData(0, Qt.UserRole, k)
            it.setToolTip(0, k)
            for c in (1, 2):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            if not v:
                it.setForeground(0, QColor(MUTED))
            self.kong.addTopLevelItem(it)
            if k == cur:
                sel = it
        hh = self.kong.header()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(0, hh.ResizeMode.Stretch)
        for c in (1, 2):
            hh.setSectionResizeMode(c, hh.ResizeMode.ResizeToContents)
        self.kong.setCurrentItem(sel)
        self.show_assets()

    def show_assets(self):
        k = self.cur_kong()
        rows = [a for v in self.groups.values() for a in v] if k in (None, "*") else self.groups.get(k, [])
        if self.free_only.isChecked():
            rows = [a for a in rows if not a["loan"] and a["status"] == "ใช้งาน"]
        rows = rows[:5000]
        fill(self.a, [[a["number"], a["name"], a["category"] or "", a["department"] or "", a["status"],
                       (T("ยืมโดย ") + a["loan"]["borrower"] + (T(" กำหนดคืน ") + TD.thai(a["loan"]["due_date"])
                                                                 if a["loan"]["due_date"] else ""))
                       if a["loan"] else T("ว่าง")] for a in rows], ids=[a["id"] for a in rows])
        today = str(TD.today())
        for r, a in enumerate(rows):
            if a["loan"]:
                late = a["loan"]["due_date"] and a["loan"]["due_date"] < today
                self.a.item(r, 5).setForeground(QColor("#C62828" if late else "#B26A00"))
            else:
                self.a.item(r, 5).setForeground(QColor("#1E7B3A"))
        self.refresh_loans()

    def refresh_loans(self):
        s = self.win.store
        rows = s.loans(self.open_only.isChecked())
        k = self.cur_kong()
        if self.this_kong.isChecked() and k not in (None, "*"):
            ids = {a["id"] for a in self.groups.get(k, [])}
            km = s.kong_map()
            rows = [x for x in rows if x["asset_id"] in ids or s.kong_of(x["department"], km) == k]
        today = str(TD.today())
        fill(self.t, [[x["number"], x["asset_name"], x["borrower"], x["department"], x["purpose"],
                       TD.thai(x["date_out"]), TD.thai(x["due_date"]),
                       TD.thai(x["date_back"]) or T("ยังไม่คืน"), x["condition_back"]] for x in rows],
             ids=[x["id"] for x in rows])
        for r, x in enumerate(rows):
            if not x["date_back"] and x["due_date"] and x["due_date"] < today:
                self.t.item(r, 6).setForeground(Qt.red)

    def lend(self, aid):
        s = self.win.store
        k = self.cur_kong() if hasattr(self, "cur_kong") else None
        pool = (self.groups.get(k) if k not in (None, "*") and getattr(self, "groups", None) else None) or \
            [dict(a) for a in s.assets(include_disposed=False)]
        items = [(a["id"], f"{a['number']} {a['name']}") for a in pool if not a.get("loan")]
        if aid is not None and aid not in [i for i, _ in items]:
            a0 = s.asset(aid)
            if a0 is not None:
                items.insert(0, (aid, f"{a0['number']} {a0['name']}"))
        deps = s.unit_names()
        dlg = FormDialog(self, T("ยืมครุภัณฑ์"), [
            ("asset", "ครุภัณฑ์", "combo", items), ("borrower", "ผู้ยืม", "edit-combo", s.person_names()),
            ("department", "หน่วยงาน / กองของผู้ยืม", "edit-combo", deps),
            ("purpose", "วัตถุประสงค์", "text"), ("date_out", "วันที่ยืม", "date"),
            ("due", "กำหนดคืน", "date"), ("note", "หมายเหตุ", "text")],
            dict(asset=aid, department=k if k not in (None, "*") else ""))
        searchable(dlg.w["asset"][1])
        if dlg.exec():
            v = dlg.values()
            try:
                s.lend(v["asset"], v["borrower"], v["date_out"], v["due"], v["purpose"], v["department"], v["note"])
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.win.refresh()
            self.win.go(self.win.pages.index(self))

    def back(self):
        lid = selected_id(self.t)
        if lid is None:
            return need_selection(self)
        dlg = FormDialog(self, T("คืนครุภัณฑ์"), [
            ("date", "วันที่คืน", "date"), ("cond", "สภาพเมื่อคืน", "edit-combo", DB.INSPECT_RESULTS[:3])])
        if dlg.exec():
            v = dlg.values()
            self.win.store.give_back(lid, v["date"], v["cond"])
            self.win.refresh()

    def pdf(self):
        self.win.preview(R.loans_report(self.win.store, self.open_only.isChecked()))


class InspectPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("ตรวจสอบประจำปี", "ข้อ 213 — คณะกรรมการตรวจสอบพัสดุตรวจนับพัสดุคงเหลือ "
                      "ณ วันสิ้นปีงบประมาณ (30 ก.ย.) แล้วรายงานภายใน 30 วันทำการ")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        top.addWidget(QLabel(T("ปีงบประมาณ")))
        self.fy = QSpinBox()
        self.fy.setRange(2500, 2700)
        self.fy.setValue(TD.fiscal_year(TD.today()) - 1)   # the year just ended
        self.fy.valueChanged.connect(self.refresh)
        top.addWidget(self.fy)
        top.addSpacing(20)
        top.addWidget(QLabel(T("ตั้งผลที่เลือกเป็น")))
        self.result = QComboBox()
        for r in DB.INSPECT_RESULTS:
            self.result.addItem(T(r), r)
        top.addWidget(self.result)
        b = QPushButton(T("บันทึกผลการตรวจ"))
        b.setObjectName("primary")
        b.clicked.connect(self.save)
        top.addWidget(b)
        top.addStretch(1)
        lay.addLayout(top)
        self.t = table(["เลขรหัสครุภัณฑ์", "รายการ ", "สถานที่ตั้ง", "ผู้รับผิดชอบ", "สถานะ", "ผลการตรวจ",
                        "หมายเหตุ", "ที่มา · ตรวจรับ · ประกัน · หลักประกัน"], stretch=1)
        lay.addWidget(search_box("ค้นหา (เลขรหัส / ชื่อ / สถานที่ / ผู้รับผิดชอบ / ผลการตรวจ)…", [self.t]))
        from PySide6.QtWidgets import QAbstractItemView
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lay.addWidget(self.t, 1)
        row, _ = buttons((None, None), ("พิมพ์ PDF", self.pdf), ("ส่งออกตาราง", self.export))
        lay.addLayout(row)

    def refresh(self):
        s = self.win.store
        rows = s.inspection(self.fy.value())
        gs = [s.asset_guarantee(x["asset"]["id"]) for x in rows]
        fill(self.t, [[x["asset"]["number"], x["asset"]["name"], x["asset"]["location"], x["asset"]["custodian"],
                       T(x["asset"]["status"]), T(x["result"]) if x["result"] else T("ยังไม่ได้ตรวจ"), x["note"],
                       s.guarantee_short(g)]
                      for x, g in zip(rows, gs)], ids=[x["asset"]["id"] for x in rows])
        for r, g in enumerate(gs):
            if g and g["w_state"] == "อยู่ในระยะประกัน":
                self.t.item(r, 7).setForeground(QColor("#1E7B3A"))
            elif g and "ยังไม่ระบุ" in (g["w_state"], g["b_state"]):
                self.t.item(r, 7).setForeground(QColor("#B26A00"))
        for r, x in enumerate(rows):
            if not x["result"]:
                self.t.item(r, 5).setForeground(Qt.darkYellow)

    def save(self):
        rows = sorted({i.row() for i in self.t.selectedIndexes()})
        if not rows:
            return need_selection(self)
        for r in rows:
            aid = self.t.item(r, 0).data(Qt.UserRole)
            self.win.store.inspect(self.fy.value(), aid, self.result.currentData())
        self.win.refresh()

    def pdf(self):
        self.win.preview(R.inspection_report(self.win.store, self.fy.value()))

    def export(self):
        save_report(self, R.inspection_report(self.win.store, self.fy.value()), "xlsx")


class ReportPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("รายงาน", "รายงานเป็นแบบฟอร์มราชการภาษาไทย")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(px(360))
        self.kinds = [("บัญชีครุภัณฑ์", lambda s: R.asset_list(s)),
                      ("รายงานค่าเสื่อมราคาประจำปี", lambda s: R.depreciation_year(s, self.fy.value())),
                      ("รายงานวัสดุคงเหลือ", lambda s: R.material_balance(s)),
                      ("ทะเบียนการยืมพัสดุ", lambda s: R.loans_report(s)),
                      ("รายงานผลการตรวจสอบพัสดุประจำปี", lambda s: R.inspection_report(s, self.fy.value())),
                      ("ทะเบียนการจำหน่ายพัสดุ", lambda s: R.disposal_report(s)),
                      ("รายงานสถานะการใช้จ่ายงบประมาณ", lambda s: R.budget_status(s, self.fy.value())),
                      ("สถานะงบประมาณตามหมวด", lambda s: R.budget_status(s, self.fy.value(), "category")),
                      ("ทะเบียนคุมการจัดซื้อจัดจ้าง", lambda s: R.proc_register(s, self.fy.value())),
                      ("ทะเบียนคุมการเบิกจ่ายเงิน", lambda s: R.payment_register(s, self.fy.value())),
                      ("ทะเบียนคุมสัญญาจ้างเหมาบุคคล", lambda s: HR.hire_register(s, self.fy.value())),
                      ("สรุปงบจ้างเหมาบุคคลแยกตามกอง", lambda s: HR.division_summary(s, self.fy.value()))]
        for k, _ in self.kinds:
            self.list.addItem(T(k))
        self.list.currentRowChanged.connect(self.show)
        side = QVBoxLayout()
        fyrow = QHBoxLayout()
        fyrow.addWidget(QLabel(T("ปีงบประมาณ")))
        self.fy = QSpinBox()
        self.fy.setRange(2500, 2700)
        self.fy.setValue(TD.fiscal_year(TD.today()))
        self.fy.valueChanged.connect(lambda: self.show(self.list.currentRow()))
        fyrow.addWidget(self.fy)
        side.addLayout(fyrow)
        side.addWidget(self.list, 1)
        brow, _ = buttons(("พิมพ์ PDF", self.pdf, True), ("Word", self.docx), ("Excel", self.xlsx))
        side.addLayout(brow)
        top.addLayout(side)
        self.view = QTextBrowser()
        self.view.setStyleSheet("background: white;")
        top.addWidget(self.view, 1)
        lay.addLayout(top, 1)
        self.current = None

    def show(self, i):
        if i < 0:
            return
        self.current = self.kinds[i][1](self.win.store)
        self.view.setHtml(self.current.html())

    def open(self, rep):
        self.current = rep
        self.list.blockSignals(True)
        self.list.clearSelection()
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        self.view.setHtml(rep.html())

    def refresh(self):
        if self.list.currentRow() >= 0:
            self.show(self.list.currentRow())

    def pdf(self):
        if self.current:
            save_report(self, self.current, "pdf")

    def xlsx(self):
        if self.current:
            save_report(self, self.current, "xlsx")

    def docx(self):
        if self.current:
            save_report(self, self.current, "docx")


class SettingsPage(QWidget):
    KEYS = [("org_name", "ชื่อหน่วยงาน"), ("org_code", "รหัสหน่วยงาน"), ("org_address", "ที่อยู่")]
    SIGN = [("officer", "เจ้าหน้าที่"), ("head_officer", "หัวหน้าเจ้าหน้าที่"),
            ("head", "หัวหน้าหน่วยงานของรัฐ")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = page("ตั้งค่า")
        QVBoxLayout(self).addWidget(w)
        cols = QHBoxLayout()
        lay.addLayout(cols, 1)
        left = QVBoxLayout()
        cols.addLayout(left, 1)
        self.e = {}
        g = QGroupBox(T("ข้อมูลหน่วยงาน"))
        f = QFormLayout(g)
        for k, label in self.KEYS:
            self.e[k] = QLineEdit()
            f.addRow(T(label), self.e[k])
        left.addWidget(g)
        g = QGroupBox(T("ผู้ลงนาม — ค่าเริ่มต้นของหน่วยงาน และแยกตามกอง"))
        f = QFormLayout(g)
        for k, label in self.SIGN:
            self.e[k] = QLineEdit()
            self.e[k + "_pos"] = QLineEdit()
            r = QHBoxLayout()
            r.addWidget(self.e[k], 3)
            r.addWidget(self.e[k + "_pos"], 2)
            f.addRow(T(label), r)
        self.signers = table(["กอง/สำนัก", "เจ้าหน้าที่", "หัวหน้าเจ้าหน้าที่", "หัวหน้าหน่วยงานของรัฐ"], stretch=0)
        self.signers.setMinimumHeight(px(150))
        self.signers.doubleClicked.connect(self.edit_signers)
        f.addRow(self.signers)
        row, _ = buttons(("ผู้ลงนามของกอง…", self.edit_signers, True), ("เอกสารแนบทั้งหมด…", self.documents))
        f.addRow(row)
        left.addWidget(g)
        g = QGroupBox(T("การคิดค่าเสื่อมและเลขรหัส"))
        f = QFormLayout(g)
        for k, label in [("threshold", "เกณฑ์ราคาบันทึกเป็นสินทรัพย์ (บาท)"), ("salvage", "ราคาซาก (บาท)"),
                         ("number_format", "รูปแบบเลขรหัสครุภัณฑ์")]:
            self.e[k] = QLineEdit()
            f.addRow(T(label), self.e[k])
        hint = QLabel("{org} = รหัสหน่วยงาน · {type} = รหัสประเภท · {seq:04d} = ลำดับ · {fy} = ปีงบประมาณ")
        hint.setObjectName("hint")
        f.addRow(hint)
        left.addWidget(g)
        g = QGroupBox(T("การจัดซื้อจัดจ้างและการเบิกจ่าย"))
        f = QFormLayout(g)
        for k, label in [("specific_limit", "วงเงินวิธีเฉพาะเจาะจง (บาท)"),
                         ("wht_rate", "ภาษีหัก ณ ที่จ่าย (%)"), ("wht_min", "หักภาษีเมื่อจ่ายตั้งแต่ (บาท)"),
                         ("fine_rate", "ค่าปรับซื้อ/เช่า (% ต่อวัน)"), ("fine_rate_hire", "ค่าปรับจ้าง (% ต่อวัน)")]:
            self.e[k] = QLineEdit()
            f.addRow(T(label), self.e[k])
        left.addWidget(g)
        b = QPushButton(T("บันทึกการตั้งค่า"))
        b.setObjectName("primary")
        b.clicked.connect(self.save)
        left.addWidget(b)
        left.addStretch(1)
        g = QGroupBox(T("ประเภทครุภัณฑ์และอายุการใช้งาน (ตามประกาศของหน่วยงาน)"))
        v = QVBoxLayout(g)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.RichText)
        v.addWidget(self.notice)
        self.cats = table(["รหัส", "ประเภท (จำนวนรายการ)", "อายุการใช้งาน (ปี)", "หมายเหตุ"], stretch=3)
        from PySide6.QtWidgets import QAbstractItemView
        self.cats.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.cats.cellDoubleClicked.connect(self._cat_click)
        self.cats.setWordWrap(True)
        v.addWidget(self.cats, 1)
        legend = QLabel(f"<span style='background:#D3E8FB'>&nbsp;{T('ฟ้าอ่อน = มีในประกาศ (ปรับอายุให้ตรงแล้ว)')}&nbsp;</span> "
                        f"<span style='background:#FFF3B0'>&nbsp;{T('เหลือง = ไม่มีในประกาศ')}&nbsp;</span> "
                        f"<span style='background:#FDE3C8'>&nbsp;{T('ส้ม = เพิ่มตามประกาศ')}&nbsp;</span> · "
                        f"{T('ดับเบิลคลิกชื่อประเภทเพื่อดูรายการ')}")
        legend.setTextFormat(Qt.RichText)
        legend.setWordWrap(True)
        v.addWidget(legend)
        row, _ = buttons(("ชนิดย่อย/อายุเฉพาะ…", self.items), ("แนบประกาศใหม่…", self.attach),
                         ("ประกาศทุกฉบับ (เดิม/ใหม่)…", self.open_notice),
                         ("ใช้ประกาศ อบต.ไม้ขาว 2565", self.apply_notice),
                         ("ปรับอายุครุภัณฑ์ทุกรายการ", self.reapply))
        v.addLayout(row)
        cols.addWidget(g, 2)

    def refresh(self):
        st = self.win.store.settings()
        for k, e in self.e.items():
            e.setText(st.get(k, ""))
        s = self.win.store
        sig = s.division_signers()
        divs = s.divisions()

        def cell(did, role):
            n, p = sig.get(did, {}).get(role, ("", ""))
            return " · ".join(x for x in (n, p) if x) or T("(ค่าเริ่มต้น)")
        fill(self.signers, [[d["name"]] + [cell(d["id"], r) for r, _ in self.SIGN] for d in divs],
             ids=[d["id"] for d in divs])
        rows = s.categories("asset")
        counts = {r["category_id"]: r["n"] for r in s.q("SELECT category_id, COUNT(*) AS n FROM assets "
                                                        "WHERE status<>'จำหน่ายแล้ว' GROUP BY category_id")}
        fill(self.cats, [[c["code"], f"{c['name']}  ({counts.get(c['id'], 0):,} {T('รายการ')})",
                          f"{c['life_years']:g}", c["notice_note"] or T("แจ้งสถานะ: ยังไม่ได้เทียบกับประกาศ")]
                         for c in rows], ids=[c["id"] for c in rows])
        colors = {"match": "#D3E8FB", "missing": "#FFF3B0", "added": "#FDE3C8"}
        from PySide6.QtGui import QColor as _C
        for i, c in enumerate(rows):
            col = colors.get(c["notice_status"] or "")
            for j in range(4):
                it = self.cats.item(i, j)
                if j != 2:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if col:
                    it.setBackground(_C(col))
            self.cats.item(i, 1).setForeground(_C("#1A5FA6"))
            self.cats.item(i, 1).setToolTip(T("ดับเบิลคลิกเพื่อดูรายการครุภัณฑ์ประเภทนี้"))
        self.cats.resizeRowsToContents()
        alln = s.notices_status()
        act = [(i, n) for i, n in enumerate(alln, 1) if n["active"]]
        self.notice.setText((f"<b>{T('ประกาศที่ใช้บังคับ')}:</b><br>" + "<br>".join(
            f"{T('ฉบับที่')} {i} {n['title']} {T('ลว.')} {TD.thai(n['notice_date'], False)}"
            + (f" <i>({T('แก้ไขเพิ่มเติม')})</i>" if (n["mode"] or "replace") == "amend" else "") for i, n in act)
            + (f"<br><span style='color:{MUTED}'>{T('ฉบับที่ถูกยกเลิกแล้ว')} {len(alln) - len(act)} {T('ฉบับ — ดูได้ที่ «ประกาศทุกฉบับ»')}</span>"
               if len(alln) > len(act) else "")) if act else
            T("ยังไม่ได้แนบประกาศกำหนดอายุการใช้งาน — กด «แนบประกาศใหม่…»"))

    def edit_signers(self, *_):
        from .pages_docs import SignersDialog
        if SignersDialog(self, self.win.store, selected_id(self.signers)).exec():
            self.refresh()

    def documents(self):
        from .pages_docs import AttachmentsDialog
        AttachmentsDialog(self, self.win.store).exec()
        self.refresh()

    def _cat_click(self, r, c):
        if c == 1:
            cid = self.cats.item(r, 0).data(Qt.UserRole)
            self.win.go(self.win.pages.index(self.win.assets))
            self.win.assets.show_state(None, cid)

    def items(self):
        cid = selected_id(self.cats)
        if cid is None:
            return need_selection(self)
        if LifeItemsDialog(self, self.win.store, cid).exec():
            self.refresh()

    def attach(self):
        from .pages_notices import attach_new_notice
        if attach_new_notice(self, self.win.store):
            self.refresh()
            self.win.refresh()

    def open_notice(self):
        from .pages_notices import NoticesDialog
        NoticesDialog(self, self.win.store).exec()
        self.refresh()
        self.win.refresh()

    def apply_notice(self):
        if QMessageBox.question(self, PRODUCT_TH, T("ปรับประเภทและอายุการใช้งานตามประกาศ อบต.ไม้ขาว 3 ต.ค. 2565 "
                                                    "และปรับอายุครุภัณฑ์ทุกรายการ?")) != QMessageBox.Yes:
            return
        s = self.win.store
        s.apply_life_notice()
        n = s.reapply_lives()
        QMessageBox.information(self, PRODUCT_TH, T(f"ปรับแล้ว — ครุภัณฑ์เปลี่ยนอายุ {n:,} รายการ"))
        self.win.refresh()

    def reapply(self):
        n = self.win.store.reapply_lives()
        QMessageBox.information(self, PRODUCT_TH, T(f"ปรับอายุการใช้งานตามตารางแล้ว — เปลี่ยน {n:,} รายการ"))
        self.win.refresh()

    def save(self):
        s = self.win.store
        for k, e in self.e.items():
            s.set_setting(k, e.text().strip())
        for r in range(self.cats.rowCount()):
            try:
                life = float(self.cats.item(r, 2).text())
            except ValueError:
                life = 5
            name = self.cats.item(r, 1).text().split("  (")[0]
            s.save_category("asset", self.cats.item(r, 0).text(), name, life,
                            self.cats.item(r, 0).data(Qt.UserRole))
        QMessageBox.information(self, PRODUCT_TH, T("บันทึกแล้ว"))
        self.win.refresh()


class LifeItemsDialog(QDialog):
    """ชนิดย่อยที่ประกาศกำหนดอายุต่างจากประเภท (เช่น กล้องวงจรปิด 5 ปี ในครุภัณฑ์สำนักงาน) — คำค้นใช้จับคู่ชื่อรายการ."""

    def __init__(self, parent, store, cid):
        super().__init__(parent)
        self.s, self.cid = store, cid
        c = store.one("SELECT * FROM categories WHERE id=?", (cid,))
        self.setWindowTitle(T("ชนิดย่อยและอายุเฉพาะ") + f" — {c['code']} {c['name']}")
        lay = QVBoxLayout(self)
        lab = QLabel(T(f"อายุทั่วไปของประเภทนี้ {c['life_years']:g} ปี · ชนิดย่อยด้านล่างใช้อายุของตัวเองเมื่อชื่อรายการมี "
                       "«คำค้น» (คั่นด้วย ,)"))
        lab.setWordWrap(True)
        lay.addWidget(lab)
        self.t = table(["ชนิดย่อย/รายการ", "อายุ (ปี)", "คำค้น", "หมายเหตุ"], stretch=0)
        lay.addWidget(self.t, 1)
        row, _ = buttons(("เพิ่ม", self.add, True), ("แก้ไข", self.edit), ("ลบ", self.delete))
        lay.addLayout(row)
        from PySide6.QtWidgets import QDialogButtonBox
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText(T("ปิด"))
        bb.rejected.connect(self.accept)
        lay.addWidget(bb)
        self.load()
        fit_to_screen(self, px(1000), px(560))

    def load(self):
        rows = self.s.life_items(self.cid)
        fill(self.t, [[r["name"], f"{r['life_years']:g}", r["keywords"], r["note"]] for r in rows],
             ids=[r["id"] for r in rows])

    def _dlg(self, v):
        dlg = FormDialog(self, T("ชนิดย่อย"), [("name", "ชนิดย่อย/รายการ", "text"), ("life_years", "อายุ (ปี)", "num"),
                                               ("keywords", "คำค้นในชื่อรายการ (คั่นด้วย ,)", "text"),
                                               ("note", "หมายเหตุ", "text")], v)
        return dlg.values() if dlg.exec() else None

    def add(self):
        v = self._dlg(dict(life_years=5))
        if v:
            self.s.save_life_item(dict(v, category_id=self.cid))
            self.load()

    def edit(self):
        iid = selected_id(self.t)
        if iid is None:
            return need_selection(self)
        r = self.s.one("SELECT * FROM life_items WHERE id=?", (iid,))
        v = self._dlg(dict(r))
        if v:
            self.s.save_life_item(v, iid)
            self.load()

    def delete(self):
        iid = selected_id(self.t)
        if iid and QMessageBox.question(self, PRODUCT_TH, T("ลบชนิดย่อยนี้?")) == QMessageBox.Yes:
            self.s.delete_life_item(iid)
            self.load()


# ============================================================ main window
NAV = ["หน้าหลัก", "งบประมาณ", "จัดซื้อจัดจ้าง", "จ้างเหมาบุคคล", "สถิติ", "ครุภัณฑ์", "วัสดุ", "ยืม-คืน", "ตรวจสอบประจำปี", "รายงาน", "ตั้งค่า"]


class MainWindow(QMainWindow):
    def __init__(self, path=None):
        super().__init__()
        self.cfg = QSettings("Venit", "VenitSupply")
        path = path or self.cfg.value("last_db") or str(default_db())
        self.store = DB.Store(path)
        self.cfg.setValue("last_db", str(path))
        self.setWindowTitle(f"{PRODUCT_TH} ({PRODUCT_EN}) {__version__}")
        icon = asset_path("venitsupply.png")
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        fit_to_screen(self, 1500, 920)
        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setStyleSheet(f"background:{NAVY};")
        side.setFixedWidth(px(230))
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 14, 0, 10)
        brand = QLabel(f"<div style='color:white; font-size:{pt(22)}pt'><b>{T('พัสดุเวนิช')}</b></div>"
                       f"<div style='color:#C9A14A; font-size:{pt(12)}pt'>{PRODUCT_TH if i18n.LANG == 'en' else PRODUCT_EN}</div>"
                       f"<div style='color:#AFC0D2; font-size:{pt(11)}pt'>{T('โปรแกรมบริหารพัสดุภาคเวนิช FC')}</div>")
        brand.setAlignment(Qt.AlignCenter)
        sv.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        for n in NAV:
            QListWidgetItem(T(n), self.nav)
        sv.addWidget(self.nav, 1)
        ver = QLabel(f"<span style='color:#7F93A8; font-size:{pt(10)}pt'>{__version__}<br>"
                     f"© 2569 {DEVELOPER}</span>")
        ver.setAlignment(Qt.AlignCenter)
        sv.addWidget(ver)
        h.addWidget(side)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        from .pages_budget import BudgetPage, ProcPage, StatsPage
        self.home = HomePage(self)
        self.budget = BudgetPage(self)
        self.procs = ProcPage(self)
        from .pages_hire import HirePage
        self.hire = HirePage(self)
        self.stats = StatsPage(self)
        self.assets = AssetPage(self)
        self.materials = MaterialPage(self)
        self.loans = LoanPage(self)
        self.inspect = InspectPage(self)
        self.reports = ReportPage(self)
        self.settings_page = SettingsPage(self)
        self.pages = [self.home, self.budget, self.procs, self.hire, self.stats, self.assets, self.materials, self.loans, self.inspect, self.reports,
                      self.settings_page]
        for p in self.pages:
            self.stack.addWidget(scrolled(p))
        self.nav.currentRowChanged.connect(self.go)
        self._menus()
        mf = self.menuBar().font()
        mf.setPointSizeF(pt(15))                  # เมนูขนาดเดียวกับตัวอักษรทั้งโปรแกรม
        self.menuBar().setFont(mf)
        self.nav.setCurrentRow(0)
        self._backfill()
        self.refresh()

    def _menus(self):
        m = self.menuBar().addMenu(T("ไฟล์"))
        for text, fn in [("ฐานข้อมูลใหม่…", self.new_db), ("เปิดฐานข้อมูล…", self.open_db)]:
            a = QAction(T(text), self)
            a.triggered.connect(fn)
            m.addAction(a)
        m.addSeparator()
        a = QAction(T("ออก"), self)
        a.triggered.connect(self.close)
        m.addAction(a)
        lang = self.menuBar().addMenu(T("ภาษา"))
        for code, name in (("th", "ไทย"), ("en", "English")):
            a = QAction(name, self)
            a.setCheckable(True)
            a.setChecked(i18n.LANG == code)
            a.triggered.connect(lambda _=False, c=code: self.switch_lang(c))
            lang.addAction(a)
        view = self.menuBar().addMenu(T("มุมมอง"))
        zm = view.addMenu(T("ขนาดตัวอักษร (เฉพาะเครื่องนี้)"))
        cur = int(self.cfg.value("ui_zoom", 100))
        for z in ZOOMS:
            a = QAction(f"{z} %" + (T(" (มาตรฐาน)") if z == 100 else ""), self)
            a.setCheckable(True)
            a.setChecked(z == cur)
            a.triggered.connect(lambda _=False, v=z: self.set_zoom(v))
            zm.addAction(a)
        hm = self.menuBar().addMenu(T("ช่วยเหลือ"))
        a = QAction(T("เกี่ยวกับโปรแกรม"), self)
        a.triggered.connect(self.about)
        hm.addAction(a)

    def _backfill(self):
        """ลงทะเบียนครุภัณฑ์/วัสดุย้อนหลังจากการซื้อที่ตรวจรับหรือเบิกจ่ายแล้ว (เจ้าของอนุมัติ 13 พ.ย. 2569);
        ส่วนราชการครบทุกกองและมาตรฐานกำหนดตำแหน่ง อบต.ไม้ขาว (เจ้าของสั่ง 25 พ.ย. 2569)."""
        try:
            mp = self.store.ensure_manpower()
        except Exception:  # noqa: BLE001
            mp = {}
        try:
            self.store.ensure_lifecycle()
        except Exception:  # noqa: BLE001
            pass
        if mp.get("units") or mp.get("positions") or mp.get("standards"):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(300, lambda: QMessageBox.information(
                self, PRODUCT_TH, f"เติมโครงสร้างส่วนราชการตามแผนอัตรากำลัง 2570–2572 ให้แล้ว: เพิ่ม {mp.get('units', 0)} "
                f"หน่วยงาน {mp.get('positions', 0)} ตำแหน่ง (ของเดิมไม่ถูกลบ) และมาตรฐานกำหนดตำแหน่ง "
                f"{mp.get('standards', 0)} ข้อ — ดูได้ที่หน้า «จ้างเหมาบุคคล»"))
        fixed = self.store.setting("import_dept_repaired_n") or "0"
        if fixed not in ("0", "", "shown"):
            from PySide6.QtCore import QTimer
            msg = (f"แก้กองของครุภัณฑ์ที่นำเข้าจากบัญชีผลการตรวจสอบให้ตรงกับไฟล์แล้ว {fixed} รายการ "
                   "(รุ่นก่อนอ่านหัวกองที่มีเลขหน้าในแถวเดียวกันไม่ได้)" if fixed != "-1" else
                   "ครุภัณฑ์ที่นำเข้าจากบัญชีผลการตรวจสอบด้วยรุ่นก่อน อาจอยู่ผิดกอง (เช่น ครุภัณฑ์สำรวจของกองช่าง"
                   "แสดงเป็นกองการศึกษา) เพราะรุ่นก่อนอ่านหัวกองที่มีเลขหน้าไม่ได้\n\nแก้ได้โดย: หน้า «ครุภัณฑ์» → "
                   "«นำเข้าผลตรวจสอบ (Excel)» → เลือกไฟล์บัญชีเดิมอีกครั้ง — โปรแกรมจะแก้กองและสถานะให้ตรงไฟล์ "
                   "(ไม่เพิ่มรายการซ้ำ)")
            QTimer.singleShot(500, lambda: QMessageBox.information(self, PRODUCT_TH, msg))
            self.store.set_setting("import_dept_repaired_n", "shown")
        try:
            n = self.store.register_missing()
        except Exception:  # noqa: BLE001 — never block opening the file
            return
        if n:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(400, lambda: QMessageBox.information(
                self, PRODUCT_TH, f"ลงทะเบียนครุภัณฑ์/รับวัสดุเข้าคลังย้อนหลังให้แล้ว {n} รายการ\n"
                "จากการซื้อที่ตรวจรับหรือเบิกจ่ายแล้ว — ดูได้ที่หน้า «ครุภัณฑ์» และ «วัสดุ»"))
            self.refresh()

    def go(self, i):
        if self.nav.currentRow() != i:
            self.nav.setCurrentRow(i)
        self.stack.setCurrentIndex(i)
        self.pages[i].refresh()

    def refresh(self):
        self.pages[self.stack.currentIndex()].refresh()

    def preview(self, rep):
        self.go(self.pages.index(self.reports))
        self.reports.open(rep)

    def set_zoom(self, z):
        """เปลี่ยนขนาดตัวอักษรทุกหน้า แล้วเปิดหน้าต่างใหม่ทันที (เก็บค่าแยกแต่ละเครื่อง)."""
        self.cfg.setValue("ui_zoom", int(z))
        QApplication.instance().setStyleSheet(make_style())
        w = MainWindow(self.store.path)
        w.showMaximized() if self.isMaximized() else w.show()
        QApplication.instance()._main = w
        self.close()

    def switch_lang(self, code):
        self.cfg.setValue("lang", code)
        i18n.set_lang(code)
        w = MainWindow(self.store.path)
        w.show()
        QApplication.instance()._main = w
        self.close()

    def new_db(self):
        path, _ = QFileDialog.getSaveFileName(self, T("ฐานข้อมูลใหม่…"), str(default_db().parent),
                                              "พัสดุเวนิช (*.vsdb)")
        if path:
            if not path.endswith(".vsdb"):
                path += ".vsdb"
            self.switch_db(path)

    def open_db(self):
        path, _ = QFileDialog.getOpenFileName(self, T("เปิดฐานข้อมูล…"), str(default_db().parent),
                                              "พัสดุเวนิช (*.vsdb)")
        if path:
            self.switch_db(path)

    def switch_db(self, path):
        self.store.close()
        self.store = DB.Store(path)
        self.cfg.setValue("last_db", path)
        self.go(0)
        self._backfill()

    def about(self):
        QMessageBox.about(self, T("เกี่ยวกับโปรแกรม"),
                          f"<h2>{PRODUCT_TH} ({PRODUCT_EN})</h2><p>รุ่น {__version__}</p>"
                          f"<p>โปรแกรมบริหารพัสดุภาครัฐ ตามระเบียบกระทรวงการคลังว่าด้วยการจัดซื้อจัดจ้าง"
                          f"และการบริหารพัสดุภาครัฐ พ.ศ. 2560 หมวด 9</p>"
                          f"<p>ผู้พัฒนา {DEVELOPER} {QUALIFICATION}<br>{FREE_USE}</p>"
                          "<p>สัญญาอนุญาต GPL-3.0</p>")

    def closeEvent(self, e):  # noqa: N802 (Qt)
        self.store.close()
        super().closeEvent(e)


def selftest(out_dir) -> int:
    """Used by the installer build: data, reports, PDF writing and the PDF reader all load."""
    from . import demo
    import importlib
    importlib.import_module("pdfminer.high_level")      # the PDF reader must be bundled
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    s = demo.fill(DB.Store(":memory:"))
    assert round(s.ordinance(2570)["amount"]) == 205000000
    pid = s.procurements(2570)[0]["id"]
    for name, rep in (("budget", R.budget_status(s, 2570, "plan")), ("request", R.proc_request(s, pid)),
                      ("assets", R.asset_list(s))):
        R.to_pdf(rep, out / f"{name}.pdf")
        assert (out / f"{name}.pdf").stat().st_size > 1000
    R.to_xlsx(R.proc_register(s, 2570), out / "register.xlsx")
    n = s.one("SELECT COUNT(*) AS n FROM duties WHERE parent_id IS NULL")["n"]
    assert n > 1000, f"position standards not bundled ({n})"            # data/standards_maikhao.json
    from . import hire_reports as HR
    R.to_docx(HR.manpower_report(s), out / "manpower.docx")
    importlib.import_module("openpyxl")                  # นำเข้าบัญชีผลการตรวจสอบพัสดุ (Excel)
    assert s.ensure_lifecycle() is not None and s.current_notice() is not None, "useful-life notice not bundled"
    from . import license as L                           # อายุการใช้งาน 1 ปี / รหัสผ่านต่ออายุ
    lic = L.License(path=out / "license.json", backups=[], registry=False, traces=[])
    assert lic.days_left >= 364 and L.password_ok(lic.machine, "a@b.co", 1, L.password_for(lic.machine, "a@b.co", 1))
    (out / "selftest-ok.txt").write_text(f"{PRODUCT_EN} {__version__} OK", encoding="utf-8")
    return 0


def main(argv=None):
    argv = argv if argv is not None else sys.argv
    if "--selftest" in argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication(argv)
        i = argv.index("--selftest")
        return selftest(argv[i + 1] if len(argv) > i + 1 else "selftest")
    app = QApplication(argv)
    app.setApplicationName(PRODUCT_EN)
    app.setStyleSheet(make_style())
    i18n.set_lang(QSettings("Venit", "VenitSupply").value("lang", "th"))
    path = next((a for a in argv[1:] if a.endswith(".vsdb")), None)
    if not os.environ.get("VENIT_NO_LICENSE"):
        from . import license as L
        try:
            if not L.require(None):                    # ครบ 1 ปีแล้วไม่ได้ใส่รหัสผ่าน: ปิดโปรแกรม
                return 0
        except Exception:  # noqa: BLE001 — a broken record must not stop the program
            pass
    w = MainWindow(path)
    app._main = w
    g = app.primaryScreen().availableGeometry() if app.primaryScreen() else None
    if g is not None and (g.width() < 1600 or g.height() < 950):
        w.showMaximized()                 # small or scaled screens: use all of it
    else:
        w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
