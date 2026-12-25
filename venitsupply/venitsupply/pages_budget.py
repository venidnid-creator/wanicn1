# SPDX-License-Identifier: GPL-3.0-or-later
"""หน้าจองบประมาณ (ข้อบัญญัติ), จัดซื้อจัดจ้าง และสถิติ."""
from __future__ import annotations


from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from html import escape

from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QSpinBox, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextBrowser, QToolTip, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import PRODUCT_TH
from . import budget as B
from . import procurement as P
from . import reports as R
from . import thaidate as TD
from .i18n import T
from .widgets import (MUTED, NAVY, FormDialog, fit_to_screen, pt, px, scrolled, ThaiDateEdit, error, fill, need_selection,
                      selected_id, table)

RED, GREEN = "#C72B1E", "#0E7F4F"


def _page(title, hint=""):
    from .app import page
    return page(title, hint)


def _buttons(*specs):
    from .app import buttons
    return buttons(*specs)


def fy_spin(value=None):
    s = QSpinBox()
    s.setRange(2500, 2700)
    s.setValue(value or TD.fiscal_year(TD.today()))
    return s


def m(v) -> str:
    return f"{float(v or 0):,.2f}"


class MoneyCard(QFrame):
    def __init__(self, label):
        super().__init__()
        self.setObjectName("card")
        v = QVBoxLayout(self)
        self.val = QLabel("0.00")
        self.val.setObjectName("cardvalue")
        lab = QLabel(T(label))
        lab.setObjectName("cardlabel")
        v.addWidget(self.val)
        v.addWidget(lab)

    def set(self, value, color=None):
        self.val.setText(m(value))
        self.val.setStyleSheet(f"color:{color}" if color else "")


class BudgetBox(QGroupBox):
    """มีเงินเท่าไร — ครั้งนี้ — เหลือเท่าไร."""

    ROWS = [("budget", "งบประมาณหลังโอน"), ("used", "ใช้ไป/ผูกพัน/จองไว้ (รายการอื่น)"),
            ("available", "คงเหลือก่อนครั้งนี้"), ("this", "ครั้งนี้"), ("after", "คงเหลือหลังครั้งนี้")]

    def __init__(self):
        super().__init__(T("ตรวจสอบงบประมาณ"))
        g = QGridLayout(self)
        self.v = {}
        for i, (k, label) in enumerate(self.ROWS):
            g.addWidget(QLabel(T(label)), i, 0)
            lab = QLabel("-")
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lab.setStyleSheet("font-weight:bold")
            g.addWidget(lab, i, 1)
            self.v[k] = lab
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        g.addWidget(self.bar, len(self.ROWS), 0, 1, 2)
        self.path = QLabel("")
        self.path.setObjectName("hint")
        self.path.setWordWrap(True)
        g.addWidget(self.path, len(self.ROWS) + 1, 0, 1, 2)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.RichText)
        self.detail.setStyleSheet(f"font-size:{pt(12)}pt; color:#33415C; background:#F7F4EC; padding:4px;"
                                  "border-radius:6px")
        g.addWidget(self.detail, len(self.ROWS) + 2, 0, 1, 2)

    def show_for(self, store, bid, this, exclude=None):
        if not bid:
            for lab in self.v.values():
                lab.setText("-")
            self.path.setText(T("ยังไม่ได้เลือกรายการงบประมาณ"))
            self.detail.setText("")
            self.bar.setValue(0)
            return None
        b = store.balance(bid, exclude_proc=exclude)
        it = store.budget_item(bid)
        after = b["available"] - this
        vals = dict(budget=b["budget"], used=b["paid"] + b["committed"] + b["reserved"],
                    available=b["available"], this=this, after=after)
        for k, v in vals.items():
            self.v[k].setText(m(v) + " " + T("บาท"))
        self.v["after"].setStyleSheet(f"font-weight:bold; color:{RED if after < 0 else GREEN}")
        used = vals["used"] + this
        self.bar.setValue(int(min(100, used / b["budget"] * 100)) if b["budget"] else 0)
        self.bar.setFormat(f"{T('ใช้')} %p%")
        self.path.setText(f"ข้อบัญญัติปี {it['fy']}: {it['plan']} › {it['task']} › {it['grp']} › "
                          f"{it['category']} › {it['type']}")
        det = (it["detail"] or "").strip()
        if det:
            short = det if len(det) <= 420 else det[:420] + "…"
            self.detail.setText(f"<b>{T('คำชี้แจง')}</b><br>" + escape(short).replace("\n", "<br>"))
            self.detail.setToolTip(det)
        else:
            self.detail.setText(f"<i>{T('ไม่มีคำชี้แจง')}</i>")
        return after


# ================================================================ budget
class BudgetPage(QWidget):
    COLS = ["รายการ", "ตามข้อบัญญัติ", "โอน/เพิ่มเติม", "งบหลังโอน", "จองเงิน", "ก่อหนี้ผูกพัน",
            "เบิกจ่ายแล้ว", "คงเหลือ", "% ใช้", "การจัดหา"]
    # แถบสีตามขั้นการจัดหาที่ยังค้างอยู่ (เจ้าของกำหนด 13 พ.ย. 2569)
    STAGE_COLORS = {1: "#E2E2E2", 2: "#FDE3C8", 3: "#D3E8FB"}
    STAGE_NAMES = {1: "จัดซื้อ/จัดจ้างแล้ว รอตรวจรับ", 2: "ตรวจรับแล้ว", 3: "เบิกจ่ายแล้ว"}

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = _page("งบประมาณ", "ข้อบัญญัติงบประมาณรายจ่าย — แผนงาน › งาน › งบ › หมวด › ประเภท › รายการ "
                       "· คงเหลือ = งบหลังโอน − จองเงิน − ก่อหนี้ผูกพัน − เบิกจ่ายแล้ว")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        top.addWidget(QLabel(T("ปีงบประมาณ")))
        self.fy = fy_spin()
        self.fy.valueChanged.connect(self.refresh)
        top.addWidget(self.fy)
        self.years = QComboBox()
        self.years.setMinimumWidth(px(190))
        self.years.setToolTip(T("ข้อบัญญัติที่มีในโปรแกรม"))
        self.years.activated.connect(lambda i: self.fy.setValue(self.years.itemData(i)))
        top.addWidget(self.years)
        self.cards = {}
        for k in ("งบประมาณหลังโอน", "จองเงิน + ก่อหนี้ผูกพัน", "เบิกจ่ายแล้ว", "คงเหลือ"):
            self.cards[k] = MoneyCard(k)
            top.addWidget(self.cards[k], 1)
        lay.addLayout(top)
        orow = QHBoxLayout()
        self.ord = QLabel("")
        self.ord.setWordWrap(True)
        self.ord.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.ord.setOpenExternalLinks(True)
        orow.addWidget(self.ord, 1)
        ob = QPushButton(T("ข้อมูลข้อบัญญัติ…"))
        ob.clicked.connect(self.edit_ordinance)
        orow.addWidget(ob)
        lay.addLayout(orow)
        legend = QLabel("  ".join(
            f"<span style='background:{c}; border:1px solid #BBB'>&nbsp;&nbsp;&nbsp;&nbsp;</span> {T(n)}"
            for c, n in ((self.STAGE_COLORS[k], self.STAGE_NAMES[k]) for k in (1, 2, 3))))
        legend.setTextFormat(Qt.RichText)
        lay.addWidget(legend)
        from PySide6.QtGui import QGuiApplication
        scr = QGuiApplication.primaryScreen()
        narrow = scr is not None and scr.availableGeometry().width() < 1700
        # จอไม่กว้าง: คำชี้แจงอยู่ใต้ตาราง ให้ตารางเห็นครบทุกคอลัมน์ (เจ้าของ 22 ธ.ค. «ดูได้ครบทุกข้อมูล»)
        split = QSplitter(Qt.Vertical if narrow else Qt.Horizontal)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T(c) for c in self.COLS])
        self.tree.setAlternatingRowColors(True)
        h = self.tree.header()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setStretchLastSection(False)
        h.setMinimumSectionSize(px(40))
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit())
        self.tree.currentItemChanged.connect(lambda *_: self.show_detail())
        split.addWidget(self.tree)
        self.info = QTextBrowser()
        self.info.setStyleSheet("background:white; border:1px solid #DCD6C8; border-radius:8px;")
        split.addWidget(self.info)
        split.setSizes([px(480), px(130)] if narrow else [1100, 360])
        lay.addWidget(split, 1)
        row, _ = _buttons(("เพิ่มรายการ", self.add, True), ("แก้ไข", self.edit), ("ลบ", self.delete),
                          (None, None), ("โอนงบประมาณ", self.transfer), ("เพิ่ม/ลดงบประมาณ", self.change),
                          ("ประวัติการโอน", self.history), ("นำเข้าข้อบัญญัติ", self.import_),
                          ("คัดลอกจากปีก่อน", self.copy), ("รายงาน", self.report))
        lay.addLayout(row)

    def refresh(self):
        s = self.win.store
        fy = self.fy.value()
        self.years.blockSignals(True)
        self.years.clear()
        for y in s.ordinance_years():
            self.years.addItem(f"{T('ข้อบัญญัติปี')} {y}", y)
        self.years.setCurrentIndex(self.years.findData(fy))
        self.years.blockSignals(False)
        o = s.ordinance(fy)
        if o["items"]:
            src = f" · <a href='{escape(o['source'])}'>{T('ต้นฉบับ')}</a>" if o["source"] else ""
            self.ord.setText(f"<b>{escape(o['title'] or T('ข้อบัญญัติปี') + ' ' + str(fy))}</b>"
                             f"{' · ' + escape(o['agency']) if o['agency'] else ''} · {o['items']:,} "
                             f"{T('รายการ')} · {T('รวมตามข้อบัญญัติ')} {m(o['amount'])} {T('บาท')}{src}")
        else:
            self.ord.setText(f"<span style='color:{RED}'>ยังไม่มีข้อบัญญัติปีงบประมาณ {fy} — "
                             "กด «นำเข้าข้อบัญญัติ» หรือ «คัดลอกจากปีก่อน» แล้วแก้ไขให้ตรงข้อบัญญัติปีนี้ "
                             "(แต่ละปีโครงสร้างไม่จำเป็นต้องเหมือนกัน)</span>")
        self.tree.clear()
        self.info.setHtml("")
        rows = s.budget_summary(fy)
        stages = s.proc_stage(fy)
        tot = dict(budget=0, reserved=0, committed=0, paid=0, available=0)
        nodes = {}
        sums = {}

        def node(path):
            if path in nodes:
                return nodes[path]
            parent = node(path[:-1]) if len(path) > 1 else None
            it = QTreeWidgetItem([path[-1]])
            f = it.font(0)
            f.setBold(True)
            it.setFont(0, f)
            if parent is None:
                self.tree.addTopLevelItem(it)
            else:
                parent.addChild(it)
            nodes[path] = it
            sums[path] = [0.0] * 7
            return it

        for r in rows:
            b = r["item"]
            path = (b["plan"], b["task"], b["grp"], b["category"], b["type"])
            if b["type"] == b["name"]:          # ประเภทที่เป็นรายการเดียว — ไม่ต้องซ้อนอีกชั้น
                path = path[:4]
            parent = node(path)
            vals = [r["approved"], r["changes"], r["budget"], r["reserved"], r["committed"], r["paid"],
                    r["available"]]
            leaf = QTreeWidgetItem([b["name"]] + [m(v) for v in vals] + [self._pct(r)])
            leaf.setData(0, Qt.UserRole, b["id"])
            if b["id"] in stages:
                stage, text = stages[b["id"]]
                leaf.setText(9, text)
                color = QColor(self.STAGE_COLORS[stage])
                for c in range(len(self.COLS)):
                    leaf.setBackground(c, color)
            leaf.setToolTip(0, f"{b['type']} › {b['name']}" + (f"\n{b['note']}" if b["note"] else ""))
            self._style(leaf, r["available"])
            parent.addChild(leaf)
            for i in range(1, len(path) + 1):
                acc = sums[path[:i]]
                for j, v in enumerate(vals):
                    acc[j] += v
            for k in tot:
                tot[k] += r[k]
        for path, vals in sums.items():
            it = nodes[path]
            for j, v in enumerate(vals):
                it.setText(j + 1, m(v))
            used = vals[3] + vals[4] + vals[5]
            it.setText(8, f"{used / vals[2] * 100:.1f}" if vals[2] else "-")
            self._style(it, vals[6])
        self.tree.expandToDepth(3)
        self.cards["งบประมาณหลังโอน"].set(tot["budget"])
        self.cards["จองเงิน + ก่อหนี้ผูกพัน"].set(tot["reserved"] + tot["committed"])
        self.cards["เบิกจ่ายแล้ว"].set(tot["paid"])
        self.cards["คงเหลือ"].set(tot["available"], GREEN)

    @staticmethod
    def _pct(r):
        used = r["reserved"] + r["committed"] + r["paid"]
        return f"{used / r['budget'] * 100:.1f}" if r["budget"] else "-"

    def _style(self, it, available):
        for c in range(1, 9):
            it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        it.setForeground(7, QColor(RED if available < 0 else GREEN))

    def current(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def dialog(self, title, values):
        plans = [n for _, n in B.PLANS]
        dlg = FormDialog(self, title, [
            ("plan", "แผนงาน", "edit-combo", plans), ("task", "งาน", "edit-combo", B.TASKS),
            ("grp", "งบ", "edit-combo", B.GROUPS), ("category", "หมวด", "edit-combo", B.CATEGORIES),
            ("type", "ประเภท", "edit-combo", []), ("name", "รายการ/โครงการ", "multi"),
            ("amount", "จำนวนเงินตามข้อบัญญัติ (บาท)", "money"), ("detail", "คำชี้แจง", "multi"),
            ("note", "หมายเหตุ", "text")], values)
        grp, cat, typ = dlg.w["grp"][1], dlg.w["category"][1], dlg.w["type"][1]

        def on_cat():
            cur = typ.currentText() or values.get("type", "")
            typ.blockSignals(True)
            typ.clear()
            typ.addItems(B.STRUCTURE.get(grp.currentText(), {}).get(cat.currentText(), []))
            typ.setEditText(cur)
            typ.blockSignals(False)

        def on_grp():
            cur = cat.currentText() or values.get("category", "")
            cat.blockSignals(True)
            cat.clear()
            cat.addItems(list(B.STRUCTURE.get(grp.currentText(), {})) or B.CATEGORIES)
            if cur in [cat.itemText(i) for i in range(cat.count())] or grp.currentText() not in B.STRUCTURE:
                cat.setEditText(cur)
            cat.blockSignals(False)
            on_cat()

        grp.currentTextChanged.connect(on_grp)
        cat.currentTextChanged.connect(on_cat)
        on_grp()
        return dlg

    def add(self):
        cur = self.current()
        base = dict(self.win.store.budget_item(cur)) if cur else {}
        base.update(name="", amount=0, note="", detail="")
        dlg = self.dialog(T("เพิ่มรายการงบประมาณ"), base)
        if dlg.exec():
            try:
                self.win.store.save_budget_item(dict(dlg.values(), fy=self.fy.value()))
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.refresh()

    def edit(self):
        bid = self.current()
        if not bid:
            return need_selection(self)
        dlg = self.dialog(T("แก้ไข"), dict(self.win.store.budget_item(bid)))
        if dlg.exec():
            try:
                self.win.store.save_budget_item(dlg.values(), bid)
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.refresh()

    def delete(self):
        bid = self.current()
        if not bid:
            return need_selection(self)
        if QMessageBox.question(self, PRODUCT_TH, T("ลบรายการนี้?")) == QMessageBox.Yes:
            try:
                self.win.store.delete_budget_item(bid)
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.refresh()

    def _items(self):
        return [(b["id"], f"{b['task']} › {b['type']} › {b['name'][:50]}  "
                 f"({T('คงเหลือ')} {m(self.win.store.balance(b['id'])['available'])})")
                for b in self.win.store.budget_items(self.fy.value())]

    def transfer(self):
        dlg = FormDialog(self, T("โอนงบประมาณ"), [
            ("src", "โอนลดจาก", "combo", self._items()), ("dst", "โอนเพิ่มให้", "combo", self._items()),
            ("amount", "จำนวนเงิน (บาท)", "money"), ("date", "วันที่", "date"),
            ("doc", "เลขที่คำสั่ง/บันทึก", "text"), ("note", "หมายเหตุ", "text")], dict(src=self.current()))
        if dlg.exec():
            v = dlg.values()
            try:
                self.win.store.transfer(v["src"], v["dst"], v["amount"], v["date"], v["doc"], v["note"])
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.refresh()

    def change(self):
        dlg = FormDialog(self, T("เพิ่ม/ลดงบประมาณ"), [
            ("item", "รายการ", "combo", self._items()), ("kind", "ชนิด", "combo", B.CHANGE_KINDS[2:]),
            ("amount", "จำนวนเงิน (บาท)", "money"), ("date", "วันที่", "date"),
            ("doc", "เลขที่เอกสาร", "text"), ("note", "หมายเหตุ", "text")], dict(item=self.current()))
        if dlg.exec():
            v = dlg.values()
            try:
                self.win.store.change_budget(v["item"], v["kind"], v["amount"], v["date"], v["doc"], v["note"])
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self.refresh()

    def history(self):
        rows = self.win.store.budget_changes(fy=self.fy.value())
        d = QDialog(self)
        d.setWindowTitle(T("ประวัติการโอน"))
        fit_to_screen(d, 1100, 520)
        v = QVBoxLayout(d)
        t = table(["วันที่", "ชนิด", "รายการ", "จำนวนเงิน", "เลขที่เอกสาร", "หมายเหตุ"], stretch=2)
        fill(t, [[TD.thai(c["date"]), c["kind"], f"{c['type']} › {c['name']}", float(c["amount"]), c["doc_no"],
                  c["note"]] for c in rows], ids=[c["id"] for c in rows])
        v.addWidget(t)
        row, _ = _buttons(("ลบรายการที่เลือก", lambda: self._del_change(t, d)), (None, None),
                          ("ปิด", d.accept))
        v.addLayout(row)
        d.exec()
        self.refresh()

    def _del_change(self, t, d):
        cid = selected_id(t)
        if cid and QMessageBox.question(d, PRODUCT_TH, T("ลบรายการนี้?")) == QMessageBox.Yes:
            self.win.store.delete_change(cid)
            t.removeRow(t.currentRow())

    def show_detail(self):
        bid = self.current()
        it = self.tree.currentItem()
        if not it:
            return
        if not bid:
            self.info.setHtml(f"<h3>{escape(it.text(0))}</h3><p>{T('งบหลังโอน')} {it.text(3)} {T('บาท')}<br>"
                              f"{T('คงเหลือ')} {it.text(7)} {T('บาท')}</p>")
            return
        s = self.win.store
        b = s.budget_item(bid)
        bal = s.balance(bid)
        det = escape(b["detail"] or "").replace("\n", "<br>") or f"<i>{T('ไม่มีคำชี้แจง')}</i>"
        procs = s.q("SELECT number, title, status, amount, contract_amount FROM procurements "
                    "WHERE budget_item_id=? ORDER BY id", (bid,))
        plist = "".join(f"<li>{escape(p['number'])} {escape(p['title'][:50])} — {escape(p['status'])} "
                        f"{m(p['contract_amount'] or p['amount'])}</li>" for p in procs)
        self.info.setHtml(
            f"<p style='color:{MUTED}'>{T('ข้อบัญญัติปี')} {b['fy']} · {escape(b['plan'])} › {escape(b['task'])} › "
            f"{escape(b['grp'])} › {escape(b['category'])} › {escape(b['type'])}</p>"
            f"<h3>{escape(b['name'])}</h3>"
            f"<p>{T('ตามข้อบัญญัติ')} <b>{m(b['amount'])}</b> · {T('งบหลังโอน')} <b>{m(bal['budget'])}</b> · "
            f"{T('คงเหลือ')} <b style='color:{GREEN}'>{m(bal['available'])}</b> {T('บาท')}</p>"
            f"<p><b>{T('คำชี้แจง')}</b><br>{det}</p>"
            + (f"<p style='color:{MUTED}'>{escape(b['note'])}</p>" if b["note"] else "")
            + (f"<p><b>{T('การจัดซื้อจัดจ้างที่ใช้รายการนี้')}</b></p><ul>{plist}</ul>" if plist else ""))

    def edit_ordinance(self):
        fy = self.fy.value()
        o = self.win.store.ordinance(fy)
        dlg = FormDialog(self, f"{T('ข้อมูลข้อบัญญัติ…')} {fy}", [
            ("title", "ชื่อข้อบัญญัติ", "text"), ("agency", "หน่วยงาน", "text"),
            ("source", "ที่มา (ลิงก์/เลขที่ประกาศ)", "text"), ("total", "งบประมาณรายจ่ายทั้งสิ้น (บาท)", "money"),
            ("note", "หมายเหตุ", "multi")],
            dict(o, title=o["title"] or f"ข้อบัญญัติงบประมาณรายจ่ายประจำปีงบประมาณ พ.ศ. {fy}"))
        if dlg.exec():
            self.win.store.save_ordinance(fy, **dlg.values())
            self.refresh()

    def import_(self):
        """อ่านข้อบัญญัติ (PDF หรือตาราง) ของปีงบประมาณที่เลือก แสดงรายการให้ตรวจ แล้วจึงบันทึก."""
        from .pages_ordinance import OrdinanceDialog
        dlg = OrdinanceDialog(self, self.fy.value())
        if dlg.exec():
            self.fy.setValue(dlg.fy.value())
            self.refresh()

    def copy(self):
        fy = self.fy.value()
        if QMessageBox.question(self, PRODUCT_TH, f"คัดลอกโครงสร้างงบประมาณปี {fy - 1} มาเป็นปี {fy} "
                                "(รวมจำนวนเงิน — แก้ไขภายหลังได้)?") == QMessageBox.Yes:
            n = self.win.store.copy_budget_year(fy - 1, fy)
            QMessageBox.information(self, PRODUCT_TH, f"{T('คัดลอกแล้ว')} {n} {T('รายการ')}")
            self.refresh()

    def report(self):
        menu = QMenu(self)
        for label, level in (("ทุกรายการ", None), ("สรุปตามแผนงาน", "plan"), ("สรุปตามงาน", "task"),
                             ("สรุปตามงบ", "grp"), ("สรุปตามหมวด", "category"), ("สรุปตามประเภท", "type")):
            menu.addAction(T(label), lambda lv=level: self.win.preview(
                R.budget_status(self.win.store, self.fy.value(), lv)))
        menu.addSeparator()
        for label, level in (("เปรียบเทียบหลายปี ตามแผนงาน", "plan"), ("เปรียบเทียบหลายปี ตามหมวด", "category"),
                             ("เปรียบเทียบหลายปี ตามประเภท", "type")):
            menu.addAction(T(label), lambda lv=level: self.win.preview(R.budget_compare(self.win.store, lv)))
        menu.exec(self.cursor().pos())


# =========================================================== procurement
class LineTable(QTableWidget):
    """รายละเอียดพัสดุ: รายการ จำนวน หน่วย ราคา ลงทะเบียนเป็น ประเภท."""

    HEAD = ["รายการ", "จำนวน", "หน่วย", "ราคาต่อหน่วย", "จำนวนเงิน", "ลงทะเบียนเป็น", "ประเภท"]
    TARGETS = [("", "ไม่ลงทะเบียน"), ("asset", "ครุภัณฑ์"), ("material", "วัสดุ")]

    def __init__(self, store, on_change):
        super().__init__(0, len(self.HEAD))
        self.store = store
        self.on_change = on_change
        self.setHorizontalHeaderLabels([T(h) for h in self.HEAD])
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c, wd in ((5, 130), (6, 190)):
            h.setSectionResizeMode(c, QHeaderView.Fixed)
            self.setColumnWidth(c, wd)
        self.verticalHeader().setVisible(False)
        self.itemChanged.connect(self._changed)
        self._busy = False

    def add(self, name="", qty=1, unit="", price=0.0, target="", category_id=None):
        self._busy = True
        r = self.rowCount()
        self.insertRow(r)
        for c, v in enumerate([name, f"{qty:g}", unit, f"{price:,.2f}", ""]):
            it = QTableWidgetItem(v)
            if c in (1, 3, 4):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if c == 4:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.setItem(r, c, it)
        tc = QComboBox()
        for k, label in self.TARGETS:
            tc.addItem(T(label), k)
        tc.setCurrentIndex(max(0, tc.findData(target)))
        cc = QComboBox()
        self.setCellWidget(r, 5, tc)
        self.setCellWidget(r, 6, cc)
        tc.currentIndexChanged.connect(lambda *_: self._cats(tc, cc))
        self._cats(tc, cc, category_id)
        self._busy = False
        self._changed()

    def _cats(self, tc, cc, cid=None):
        cc.clear()
        kind = tc.currentData()
        if kind:
            for c in self.store.categories(kind):
                cc.addItem(f"{c['code']} {c['name']}", c["id"])
            if cid:
                cc.setCurrentIndex(max(0, cc.findData(cid)))
        cc.setEnabled(bool(kind))

    @staticmethod
    def _num(it):
        try:
            return float((it.text() if it else "0").replace(",", "") or 0)
        except ValueError:
            return 0.0

    def _changed(self, *_):
        if self._busy:
            return
        self._busy = True
        for r in range(self.rowCount()):
            amt = self._num(self.item(r, 1)) * self._num(self.item(r, 3))
            if self.item(r, 4):
                self.item(r, 4).setText(f"{amt:,.2f}")
        self._busy = False
        self.on_change()

    def total(self):
        return round(sum(self._num(self.item(r, 1)) * self._num(self.item(r, 3))
                         for r in range(self.rowCount())), 2)

    def values(self):
        out = []
        for r in range(self.rowCount()):
            name = self.item(r, 0).text().strip() if self.item(r, 0) else ""
            if not name:
                continue
            out.append(dict(name=name, qty=self._num(self.item(r, 1)), unit=self.item(r, 2).text().strip(),
                            unit_price=self._num(self.item(r, 3)), target=self.cellWidget(r, 5).currentData(),
                            category_id=self.cellWidget(r, 6).currentData()))
        return out


class ProcDialog(QDialog):
    def __init__(self, page, pid=None, kind="ซื้อ"):
        super().__init__(page)
        self.page = page
        self.store = s = page.win.store
        self.pid = pid
        p = dict(s.procurement(pid)) if pid else dict(kind=kind, vendor_vat=1)
        self.locked = bool(pid) and p.get("status") not in ("ขออนุมัติ", "อนุมัติแล้ว")
        self.setWindowTitle(f"{T('จัดซื้อจัดจ้าง')} — {p.get('number') or T('รายการใหม่')}")
        fit_to_screen(self, 1500, 860)
        # ตัวอักษรหน้าต่างนี้เล็กกว่าทั้งโปรแกรมเล็กน้อย (เจ้าของแจ้งว่าใหญ่เกินไป)
        self.setStyleSheet(f"* {{ font-size: {pt(13)}pt; }} QSpinBox, QDoubleSpinBox {{ font-size: {pt(13.5)}pt; }}")
        body = QWidget()
        outer = QHBoxLayout(body)
        root = QVBoxLayout(self)
        root.addWidget(scrolled(body), 1)
        left = QVBoxLayout()
        outer.addLayout(left, 3)
        f = QFormLayout()
        left.addLayout(f)
        self.kind = QComboBox()
        for k in P.KINDS:
            self.kind.addItem(T(k), k)
        self.kind.setCurrentIndex(P.KINDS.index(p.get("kind") or kind))
        self.date = ThaiDateEdit(p.get("date_request"))
        r1 = QHBoxLayout()
        r1.addWidget(self.kind)
        r1.addWidget(QLabel(T("วันที่")))
        r1.addWidget(self.date)
        self.number = QLineEdit(p.get("number") or "")
        self.number.setPlaceholderText(T("เว้นว่างให้โปรแกรมออกเลขให้"))
        r1.addWidget(QLabel(T("เลขที่")))
        r1.addWidget(self.number)
        f.addRow(T("ประเภทการจัดหา"), r1)
        self.title = QLineEdit(p.get("title") or "")
        self.reason = QPlainTextEdit(p.get("reason") or "")
        self.reason.setFixedHeight(px(96))
        self._auto_title = self._auto_reason = None     # ข้อความที่โปรแกรมเติมให้ (แก้เองแล้วไม่เขียนทับ)
        self.div = QComboBox()
        self.div.addItem(T("— ทุกกอง —"), None)
        for d in s.divisions():
            self.div.addItem(d["name"], d["id"])
        cur_div = p.get("division_id")
        if not cur_div and p.get("budget_item_id"):
            bi = s.budget_item(p["budget_item_id"])
            cur_div = bi["division_id"] if bi is not None and "division_id" in bi.keys() else None
        if cur_div:
            top = s.top_division(cur_div)
            cur_div = top["id"] if top else cur_div
        if not cur_div and not pid and getattr(page, "div", None) is not None:
            cur_div = page.div.currentData()
        self.div.setCurrentIndex(max(0, self.div.findData(cur_div)))
        self.preparer = QComboBox()
        self.preparer.setEditable(True)
        self.preparer.setMinimumContentsLength(30)
        self.preparer.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self._fill_staff(p.get("preparer"), p.get("preparer_pos"))
        staff_btn = QPushButton(T("รายชื่อเจ้าหน้าที่…"))
        staff_btn.clicked.connect(self._edit_staff)
        dr = QHBoxLayout()
        dr.addWidget(self.div, 1)
        dr.addWidget(QLabel(T("ผู้จัดทำ")))
        dr.addWidget(self.preparer, 2)
        dr.addWidget(staff_btn)
        f.addRow(T("กอง/สำนัก"), dr)
        fy = page.fy.value()
        if not pid and TD.fiscal_year(self.date.iso()) != fy:      # a request for another year
            start, end = TD.fiscal_range(fy)
            self.date.set_iso(str(min(max(TD.today(), start), end)))
        self.bitem = QComboBox()
        self.bitem.setMinimumContentsLength(40)
        self.fy_label = QLabel("")
        self.fy_label.setObjectName("hint")
        self._fill_items(p.get("budget_item_id"))
        self.date.dateChanged.connect(lambda *_: self._fill_items(self.bitem.currentData(), keep_name=True))
        self.div.currentIndexChanged.connect(self._div_changed)
        br = QHBoxLayout()
        self.bcat = QComboBox()                   # หมวดการเบิกจ่ายที่มีเงินคงเหลือ (เจ้าของ 25 ธ.ค. 2569)
        self.bcat.setToolTip(T("หมวดรายจ่าย — แสดงเงินคงเหลือรวมของกอง · รายการที่เงินคงเหลือหมดเลือกไม่ได้"))
        br.addWidget(self.bcat)
        br.addWidget(self.bitem, 1)
        br.addWidget(self.fy_label)
        f.addRow(T("1. งบประมาณจากข้อบัญญัติ"), br)
        self._fill_cats()
        self._fill_items(self.bitem.currentData())
        self.bcat.currentIndexChanged.connect(lambda *_: self._fill_items(self.bitem.currentData()))
        self.kind.currentIndexChanged.connect(self._kind_cats)
        f.addRow(T("รายการ/โครงการ"), self.title)
        f.addRow(T("2. เหตุผลและความจำเป็น"), self.reason)
        src = QLabel(T("ที่มา: ชื่อรายการและเหตุผลเติมจากรายการและคำชี้แจงในข้อบัญญัติเมื่อเลือกงบประมาณ — แก้ไขได้"))
        src.setObjectName("hint")
        src.setWordWrap(True)
        f.addRow("", src)
        self.lines = LineTable(s, self.update_box)
        left.addWidget(QLabel(f"<b>{T('รายละเอียดพัสดุ')}</b>"))
        left.addWidget(self.lines, 1)
        lr, _ = _buttons(("เพิ่มแถว", self._add_line), ("ลบแถว", self._del_line), (None, None))
        left.addLayout(lr)
        g = QFormLayout()
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 1e12)
        self.amount.setDecimals(2)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setValue(p.get("amount") or 0)
        self.auto = QCheckBox(T("ใช้ยอดรวมจากรายละเอียดพัสดุ"))
        self.auto.setChecked(not pid)
        ar = QHBoxLayout()
        ar.addWidget(self.amount, 1)
        ar.addWidget(self.auto)
        g.addRow(T("วงเงินที่จะจัดหา (รวม VAT)"), ar)
        self.median = QDoubleSpinBox()
        self.median.setRange(0, 1e12)
        self.median.setGroupSeparatorShown(True)
        self.median.setValue(p.get("median_price") or 0)
        g.addRow(T("ราคากลาง (บาท)"), self.median)
        self.method = QComboBox()
        self.method.addItems(P.METHODS)
        if p.get("method"):
            self.method.setCurrentText(p["method"])
        self.method_hint = QLabel("")
        self.method_hint.setObjectName("hint")
        mr = QHBoxLayout()
        mr.addWidget(self.method, 1)
        mr.addWidget(self.method_hint)
        g.addRow(T("วิธีจัดซื้อจัดจ้าง"), mr)
        self.due = ThaiDateEdit(p.get("due_date") or str(TD.today()))
        g.addRow(T("กำหนดเวลาที่ต้องการใช้/ส่งมอบ"), self.due)
        self.requester = QLineEdit(p.get("requester") or "")
        g.addRow(T("ผู้ขอ/หน่วยงานที่ขอ"), self.requester)
        self.inst = QSpinBox()
        self.inst.setRange(1, 60)
        self.inst.setSuffix(" " + T("งวด"))
        self.inst.setValue(int(p.get("installments") or 1))
        g.addRow(T("จำนวนงวดงาน/งวดเงิน"), self.inst)
        self.mode = QComboBox()
        for k, lab in ((P.INSPECT_MODES[0], "ผู้ตรวจรับพัสดุ (1 คน)"),
                       (P.INSPECT_MODES[1], "คณะกรรมการตรวจรับพัสดุ (3–5 คน)")):
            self.mode.addItem(T(lab), k)
        members = P.parse_members(p.get("committee_members"))
        if not members and (p.get("committee") or "").strip():
            members = [(p["committee"].strip(), "", "")]
        mode = p.get("inspect_mode") or (P.INSPECT_MODES[1] if len(members) > 1 else P.INSPECT_MODES[0])
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        g.addRow(T("การตรวจรับ"), self.mode)
        self.members = QTableWidget(0, 3)
        self.members.setHorizontalHeaderLabels([T("ชื่อ-สกุล"), T("ตำแหน่ง"), T("หน้าที่")])
        hh = self.members.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        self.members.verticalHeader().setVisible(False)
        self.members.setMaximumHeight(px(190))
        for mem in members:
            self._add_member(*mem)
        mb = QHBoxLayout()
        mb.addWidget(self.members, 1)
        mbv = QVBoxLayout()
        for text, fn in (("เพิ่ม", lambda: self._add_member()), ("ลบ", self._del_member)):
            b = QPushButton(T(text))
            b.clicked.connect(fn)
            mbv.addWidget(b)
        mbv.addStretch(1)
        mb.addLayout(mbv)
        self.mem_hint = QLabel()
        self.mem_hint.setObjectName("hint")
        mw = QWidget()
        mvl = QVBoxLayout(mw)
        mvl.setContentsMargins(0, 0, 0, 0)
        mvl.addLayout(mb)
        mvl.addWidget(self.mem_hint)
        g.addRow(T("ผู้ตรวจรับ/คณะกรรมการ"), mw)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        if not members:
            self._mode_changed()
        self._member_hint()
        self.egp = QLineEdit(p.get("egp_no") or "")
        g.addRow(T("เลขที่โครงการ e-GP"), self.egp)
        self.rent_from = ThaiDateEdit(p.get("rent_from") or str(TD.today()))
        self.rent_to = ThaiDateEdit(p.get("rent_to") or str(TD.fiscal_range(fy)[1]))
        rr = QHBoxLayout()
        rr.addWidget(self.rent_from)
        rr.addWidget(QLabel(T("ถึง")))
        rr.addWidget(self.rent_to)
        self.rent_row = QWidget()
        self.rent_row.setLayout(rr)
        g.addRow(T("ระยะเวลาเช่า"), self.rent_row)
        self.exch = QComboBox()
        self.exch.addItem("—", None)
        for a in s.assets(include_disposed=False):
            self.exch.addItem(f"{a['number']} {a['name']}", a["id"])
        if p.get("exchange_asset_id"):
            self.exch.setCurrentIndex(max(0, self.exch.findData(p["exchange_asset_id"])))
        g.addRow(T("พัสดุที่นำไปแลกเปลี่ยน"), self.exch)
        self.note = QLineEdit(p.get("note") or "")
        g.addRow(T("หมายเหตุ"), self.note)
        # right: the money
        right = QVBoxLayout()
        outer.addLayout(right, 2)
        self.box = BudgetBox()
        right.addWidget(self.box)
        self.cat_label = QLabel()
        self.cat_label.setTextFormat(Qt.RichText)
        self.cat_label.setWordWrap(True)
        right.addWidget(self.cat_label)
        right.addLayout(g)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        right.addWidget(self.warn)
        right.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(T("บันทึก"))
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText(T("ยกเลิก"))
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)                      # always visible below the scroll area
        for ln in (s.lines(pid) if pid else []):
            self.lines.add(ln["name"], ln["qty"], ln["unit"], ln["unit_price"], ln["target"], ln["category_id"])
        if not pid:
            self.lines.add()
        for sig in (self.amount.valueChanged, self.bitem.currentIndexChanged, self.auto.toggled,
                    self.kind.currentIndexChanged):
            sig.connect(self.update_box)
        self.bitem.currentIndexChanged.connect(self._item_picked)
        self.median.valueChanged.connect(lambda *_: setattr(self, "_median_touched", True))
        if not pid:
            self._item_picked()
            self._default_people()
        if self.locked:
            for wdg in (self.kind, self.bitem, self.lines, self.amount, self.median, self.method, self.auto, self.div,
                        self.inst):
                wdg.setEnabled(False)
            self.warn.setText(T("ออกใบสั่ง/ทำสัญญาแล้ว — แก้ไขได้เฉพาะหมายเหตุ ผู้ตรวจรับ กำหนดส่ง และเลข e-GP"))
        self.update_box()

    def _fill_items(self, current=None, keep_name=False):
        """รายการงบประมาณของข้อบัญญัติปีเดียวกับวันที่ขอ (แต่ละปีใช้ข้อบัญญัติของปีนั้น)."""
        s = self.store
        fy = TD.fiscal_year(self.date.iso())
        old = s.budget_item(current) if current else None
        self.bitem.blockSignals(True)
        self.bitem.clear()
        self.bitem.addItem(T("— เลือกรายการงบประมาณ —"), None)
        did = self.div.currentData() if hasattr(self, "div") else None
        cat = self.bcat.currentData() if hasattr(self, "bcat") else "*"
        kind = self.kind.currentData() if hasattr(self, "kind") else None
        model = self.bitem.model()
        for x in s.proc_budget_choices(fy, kind, did, cat):
            b, av = x["item"], x["available"]
            self.bitem.addItem(f"{b['category']} › {b['task']} › {b['type']} › {b['name'][:55]} "
                               f"({T('คงเหลือ')} {m(av)})", b["id"])
            k = self.bitem.count() - 1
            tip = b["detail"][:400] if b["detail"] else ""
            if not x["usable"] and (old is None or old["id"] != b["id"]):
                model.item(k).setEnabled(False)      # เงินคงเหลือหมด — เลือกไม่ได้
                tip = T("เงินคงเหลือหมด — โอนงบเพิ่มก่อน") + ("\n" + tip if tip else "")
            self.bitem.setItemData(k, tip, Qt.ToolTipRole)
        i = 0
        if old is not None:
            i = self.bitem.findData(old["id"])
            if i < 0 and keep_name:          # same item in the new year's ordinance, if it is there
                for b in s.budget_items(fy, procurement_only=True):
                    if (b["task"], b["type"], b["name"]) == (old["task"], old["type"], old["name"]):
                        i = self.bitem.findData(b["id"])
                        break
            if i < 0 and not keep_name and old["fy"] == fy:
                self.bitem.addItem(f"{old['task']} › {old['type']} › {old['name'][:60]}", old["id"])
                i = self.bitem.count() - 1
        self.bitem.setCurrentIndex(max(0, i))
        self.bitem.blockSignals(False)
        n = self.bitem.count() - 1
        self.fy_label.setText(f"{T('ข้อบัญญัติปี')} {fy}" + ("" if n else f" — {T('ยังไม่มีในโปรแกรม')}"))
        if hasattr(self, "box"):
            self.update_box()

    def _default_people(self):
        """ที่มาของผู้ขอและผู้จัดทำ: ชื่อกอง และเจ้าหน้าที่ของกอง (ตั้งค่า › ผู้ลงนามของกอง)."""
        did = self.div.currentData()
        if did and not self.requester.text().strip():
            self.requester.setText(self.div.currentText())
        if not self.preparer.currentText().strip():
            name, pos = self.store.signer("officer", did)
            if name:
                self.preparer.setEditText(f"{name} — {pos}" if pos else name)

    def _item_picked(self, *_):
        """เลือกรายการงบประมาณ → เติมชื่อรายการและเหตุผลจากข้อบัญญัติ (ช่องที่ผู้ใช้พิมพ์เองไม่เขียนทับ)."""
        if self.locked or not self.bitem.currentData():
            return
        it = self.store.budget_item(self.bitem.currentData())
        if it is None:
            return
        if not self.div.currentData() and "division_id" in it.keys() and it["division_id"]:
            top = self.store.top_division(it["division_id"])     # กองมาจากรายการงบประมาณ
            if top is not None and self.div.findData(top["id"]) >= 0:
                self.div.setCurrentIndex(self.div.findData(top["id"]))
        title = it["name"].strip()
        det = (it["detail"] or "").strip()
        reason = (f"เพื่อจ่ายเป็น{title} ตามข้อบัญญัติงบประมาณรายจ่ายประจำปีงบประมาณ พ.ศ. {it['fy']} "
                  + " ".join(x if x.startswith(pre) else pre + x for pre, x in
                             (("แผนงาน", it["plan"] or ""), ("งาน", it["task"] or "")) if x))
        if det:
            reason += "\nคำชี้แจง: " + det
        cur_t, cur_r = self.title.text().strip(), self.reason.toPlainText().strip()
        if not cur_t or cur_t == self._auto_title:
            self.title.setText(title)
            self._auto_title = title
        if not cur_r or cur_r == self._auto_reason:
            self.reason.setPlainText(reason)
            self._auto_reason = reason

    # ---- กอง / ผู้จัดทำ / ผู้ตรวจรับ
    def _fill_cats(self):
        if not hasattr(self, "bcat"):
            return
        keep = self.bcat.currentData()
        fy = TD.fiscal_year(self.date.iso())
        did = self.div.currentData() if hasattr(self, "div") else None
        tot = self.store.category_totals(fy, did)
        kind = self.kind.currentData()
        self.bcat.blockSignals(True)
        self.bcat.clear()
        rel = sum(v for k, v in tot.items() if k in P.KIND_CATEGORIES.get(kind, ()))
        self.bcat.addItem(f"{T('หมวดที่ใช้')}{T(kind or '')} ({T('คงเหลือ')} {m(rel)})", None)
        for c in [c for c in B.PROCUREMENT_CATEGORIES if c in tot]:
            i = self.bcat.count()
            self.bcat.addItem(f"{T(c)} ({T('คงเหลือ')} {m(tot[c])})", c)
            if tot[c] <= 0:
                self.bcat.setItemData(i, QColor("#A0A0A0"), Qt.ForegroundRole)
        self.bcat.addItem(T("ทุกหมวด"), "*")
        i = self.bcat.findData(keep)
        self.bcat.setCurrentIndex(i if i >= 0 else 0)
        self.bcat.blockSignals(False)

    def _kind_cats(self, *_):
        self._fill_cats()
        self._fill_items(self.bitem.currentData())

    def _div_changed(self, *_):
        self._fill_cats()
        self._fill_items(self.bitem.currentData(), keep_name=True)
        self._fill_staff(self.preparer.currentText())
        if not self.pid:
            self._default_people()

    def _staff_rows(self, all_divisions=False):
        did = None if all_divisions else self.div.currentData()
        return self.store.staff(did)

    def _fill_staff(self, current=None, pos=None):
        self.preparer.blockSignals(True)
        self.preparer.clear()
        self.preparer.addItem("", ("", ""))
        for r in self._staff_rows():
            self.preparer.addItem(f"{r['name']} — {r['position']}" if r["position"] else r["name"],
                                  (r["name"], r["position"] or ""))
        if current:
            i = next((k for k in range(self.preparer.count()) if (self.preparer.itemData(k) or ("",))[0] == current
                      or self.preparer.itemText(k) == current), -1)
            if i >= 0:
                self.preparer.setCurrentIndex(i)
            else:
                self.preparer.setEditText(f"{current} — {pos}" if pos else current)
        self.preparer.blockSignals(False)

    def _prep(self):
        txt = self.preparer.currentText().strip()
        i = self.preparer.findText(txt)
        if i >= 0 and self.preparer.itemData(i):
            return self.preparer.itemData(i)
        name, _, pos = txt.partition(" — ")
        return name.strip(), pos.strip()

    def _edit_staff(self):
        from .pages_manpower import StaffDialog
        did = self.div.currentData()
        if not did:
            return QMessageBox.information(self, PRODUCT_TH, T("เลือกกองก่อน แล้วจึงแก้รายชื่อเจ้าหน้าที่ของกอง"))
        StaffDialog(self, self.store, did).exec()
        self._fill_staff(self.preparer.currentText())

    def _add_member(self, name="", pos="", role=""):
        r = self.members.rowCount()
        self.members.insertRow(r)
        names = QComboBox()
        names.setEditable(True)
        names.addItem("", "")
        for s_ in self._staff_rows(all_divisions=True):
            names.addItem(s_["name"], s_["position"] or "")
        names.setEditText(name)
        names.activated.connect(lambda i, c=names, row=r: self._member_picked(c))
        self.members.setCellWidget(r, 0, names)
        self.members.setItem(r, 1, QTableWidgetItem(pos))
        roles = QComboBox()
        roles.setEditable(True)
        roles.addItems([""] + P.COMMITTEE_ROLES + ["ผู้ตรวจรับพัสดุ"])
        roles.setEditText(role)
        self.members.setCellWidget(r, 2, roles)
        self._member_hint()

    def _member_picked(self, combo):
        for r in range(self.members.rowCount()):
            if self.members.cellWidget(r, 0) is combo:
                pos = combo.currentData()
                if pos and not (self.members.item(r, 1) and self.members.item(r, 1).text().strip()):
                    self.members.setItem(r, 1, QTableWidgetItem(pos))

    def _del_member(self):
        r = self.members.currentRow()
        if r < 0:
            r = self.members.rowCount() - 1
        if r >= 0:
            self.members.removeRow(r)
        self._member_hint()

    def _mode_changed(self, *_):
        committee = self.mode.currentData() == P.INSPECT_MODES[1]
        want = 3 if committee else 1
        while self.members.rowCount() < want:
            self._add_member()
        if not committee:
            while self.members.rowCount() > 1:
                self.members.removeRow(self.members.rowCount() - 1)
        roles = ([P.COMMITTEE_ROLES[0]] + [P.COMMITTEE_ROLES[1]] * 4) if committee else ["ผู้ตรวจรับพัสดุ"]
        for r in range(self.members.rowCount()):
            c = self.members.cellWidget(r, 2)
            if c is None:
                continue
            cur = c.currentText().strip()
            if not committee or not cur or cur == "ผู้ตรวจรับพัสดุ":
                c.setEditText(roles[min(r, len(roles) - 1)])
        self._member_hint()

    def _members(self):
        out = []
        for r in range(self.members.rowCount()):
            name = self.members.cellWidget(r, 0).currentText().strip()
            pos = self.members.item(r, 1).text().strip() if self.members.item(r, 1) else ""
            role = self.members.cellWidget(r, 2).currentText().strip()
            if name:
                out.append((name, pos, role))
        return out

    def _member_hint(self, *_):
        if not hasattr(self, "mem_hint"):
            return
        committee = self.mode.currentData() == P.INSPECT_MODES[1]
        n = self.members.rowCount()
        ok = (3 <= n <= 5) if committee else n == 1
        self.mem_hint.setText(f"<span style='color:{GREEN if ok else RED}'>"
                              + (T(f"คณะกรรมการ {n} คน (ต้อง 3–5 คน)") if committee else T(f"ผู้ตรวจรับ {n} คน (1 คน)"))
                              + "</span>")

    def _del_line(self):
        r = self.lines.currentRow()
        if r >= 0:
            self.lines.removeRow(r)
            self.update_box()

    def _add_line(self):
        self.lines.add()
        self._last_target = None
        self.update_box()

    def _auto_targets(self):
        """Lines bought with ค่าครุภัณฑ์/ค่าวัสดุ go to the asset register / stock card by themselves."""
        kind, cid = self.store.target_for(self.bitem.currentData(), self.kind.currentData())
        if getattr(self, "_last_target", None) == (kind, cid):
            return
        self._last_target = (kind, cid)
        for r in range(self.lines.rowCount()):
            tc, cc = self.lines.cellWidget(r, 5), self.lines.cellWidget(r, 6)
            if tc is None:
                continue
            tc.setCurrentIndex(max(0, tc.findData(kind)))
            if cid is not None and cc.findData(cid) >= 0:
                cc.setCurrentIndex(cc.findData(cid))

    def update_box(self, *_):
        if not self.locked and hasattr(self, "bitem"):
            self._auto_targets()
        if self.auto.isChecked():
            self.amount.blockSignals(True)
            self.amount.setValue(self.lines.total())
            self.amount.blockSignals(False)
        kind = self.kind.currentData()
        self.rent_row.setEnabled(kind == "เช่า")
        self.exch.setEnabled(kind == "แลกเปลี่ยน")
        limit = self.store.fnum("specific_limit", P.SPECIFIC_LIMIT)
        sug = P.suggest_method(self.amount.value(), limit)
        self.method_hint.setText(f"{T('แนะนำ')}: {sug.replace('วิธี', '')}")
        if not self.pid and not getattr(self, "_method_touched", False):
            self.method.blockSignals(True)
            self.method.setCurrentText(sug)
            self.method.blockSignals(False)
        if not self.pid and not getattr(self, "_median_touched", False):
            self.median.blockSignals(True)
            self.median.setValue(self.amount.value())       # ราคากลาง: เริ่มจากวงเงิน แก้ได้
            self.median.blockSignals(False)
        after = self.box.show_for(self.store, self.bitem.currentData(), self.amount.value(), self.pid)
        cb = self.store.category_balance(self.bitem.currentData()) if self.bitem.currentData() else {}
        if cb:
            who = f" {T('ของ')}{cb['division']}" if cb["division"] else ""
            self.cat_label.setText(f"{T('เงินคงเหลือทั้งหมวด')}{cb['category']}{who} {T('ปี')} {cb['fy']}: "
                                   f"<b>{m(cb['available'])}</b> {T('บาท')} "
                                   f"({T('จากงบ')} {m(cb['budget'])} · {cb['items']} {T('รายการ')})")
        else:
            self.cat_label.setText("")
        if not self.locked:
            if after is not None and after < 0:
                self.warn.setText(f"<b style='color:{RED}'>{T('งบประมาณไม่พอ')} — {T('ขาด')} {m(-after)} {T('บาท')}</b>")
            elif self.method.currentText() == P.METHODS[0] and self.amount.value() > limit:
                self.warn.setText(f"<span style='color:{RED}'>วงเงินเกิน {limit:,.0f} บาท — "
                                  "วิธีเฉพาะเจาะจงใช้ได้เฉพาะกรณีตามมาตรา 56 (2) (ก)–(ฉ)</span>")
            else:
                self.warn.setText("")

    def save(self):
        if not self.bitem.currentData() and QMessageBox.question(
                self, PRODUCT_TH, T("ยังไม่ได้เลือกรายการงบประมาณ — บันทึกต่อหรือไม่?")) != QMessageBox.Yes:
            return
        kind = self.kind.currentData()
        d = dict(kind=kind, number=self.number.text().strip(), title=self.title.text().strip(),
                 reason=self.reason.toPlainText().strip(), budget_item_id=self.bitem.currentData(),
                 amount=self.amount.value(), median_price=self.median.value(),
                 method=self.method.currentText(), date_request=self.date.iso(), due_date=self.due.iso(),
                 requester=self.requester.text().strip(),
                 division_id=self.div.currentData(), installments=self.inst.value(),
                 inspect_mode=self.mode.currentData(), committee_members=self._members(),
                 preparer=self._prep()[0], preparer_pos=self._prep()[1],
                 egp_no=self.egp.text().strip(), note=self.note.text().strip(),
                 rent_from=self.rent_from.iso() if kind == "เช่า" else None,
                 rent_to=self.rent_to.iso() if kind == "เช่า" else None,
                 exchange_asset_id=self.exch.currentData() if kind == "แลกเปลี่ยน" else None)
        if not self.pid:
            d["fy"] = TD.fiscal_year(d["date_request"])
        try:
            self.pid = self.store.save_procurement(d, None if self.locked else self.lines.values(), self.pid)
        except Exception as exc:  # noqa: BLE001
            return error(self, exc)
        self.accept()


class OptDate(QWidget):
    """วันที่ที่เว้นว่างได้ (ติ๊กเพื่อระบุ)."""

    def __init__(self, value=None, label="ระบุ"):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.on = QCheckBox(T(label))
        self.d = ThaiDateEdit(value)
        self.on.setChecked(bool(value))
        self.d.setEnabled(bool(value))
        self.on.toggled.connect(self.d.setEnabled)
        h.addWidget(self.on)
        h.addWidget(self.d, 1)

    def iso(self):
        return self.d.iso() if self.on.isChecked() else None


class GuaranteeFields(QWidget):
    """ระยะประกันความชำรุดบกพร่อง + หลักประกันสัญญา (ข้อ 166–169) — ต้องเลือกให้ชัดว่ามีหรือไม่."""

    def __init__(self, store, pid, with_return=False):
        super().__init__()
        p = store.procurement(pid)
        f = QFormLayout(self)
        f.setContentsMargins(0, px(6), 0, 0)
        cap = QLabel(T("<b>ประกันความชำรุดบกพร่อง · หลักประกันสัญญา</b> (ระบุให้ชัด — แสดงในหน้าครุภัณฑ์ วัสดุ ยืม-คืน "
                       "และตรวจสอบประจำปี)"))
        cap.setTextFormat(Qt.RichText)
        cap.setWordWrap(True)
        f.addRow(cap)
        self.has_w = QComboBox()
        self.has_w.addItems([T("มีการรับประกันความชำรุดบกพร่อง"), T("ไม่มีการรับประกันความชำรุดบกพร่อง")])
        self.wm = QSpinBox()
        self.wm.setRange(1, 240)
        self.wm.setSuffix(T(" เดือน (นับถัดจากวันตรวจรับ)"))
        m = p["warranty_months"]
        if m is None:
            m = store.default_warranty_months(pid)
            m = 12 if m is None and p["kind"] in ("ซื้อ", "แลกเปลี่ยน") else m
        self.has_w.setCurrentIndex(0 if m else 1)
        self.wm.setValue(int(m or 12))
        self.has_w.currentIndexChanged.connect(lambda i: self.wm.setEnabled(i == 0))
        self.wm.setEnabled(self.has_w.currentIndex() == 0)
        f.addRow(T("ประกันความชำรุดบกพร่อง"), self.has_w)
        f.addRow(T("ระยะเวลารับประกัน"), self.wm)
        self.kind = QComboBox()
        for k in P.BOND_KINDS:
            self.kind.addItem(T(k), k)
        total = float(p["contract_amount"] or p["amount"] or 0)
        self.kind.setCurrentIndex(max(0, self.kind.findData(p["bond_kind"] or P.BOND_NONE)))
        self.amt = QDoubleSpinBox()
        self.amt.setRange(0, 1e12)
        self.amt.setGroupSeparatorShown(True)
        self.amt.setDecimals(2)
        self.amt.setValue(float(p["bond_amount"] or round(total * 0.05, 2)))
        self.no, self.issuer, self.note = QLineEdit(p["bond_no"] or ""), QLineEdit(p["bond_issuer"] or ""), \
            QLineEdit(p["bond_note"] or "")
        self.note.setPlaceholderText(T("เช่น ไม่เรียกหลักประกัน — ส่งมอบครบภายใน 5 วันทำการ (ข้อ 168)"))
        self.bdate = ThaiDateEdit(p["bond_date"] or p["order_date"])
        self.until = OptDate(p["bond_until"])
        f.addRow(T("หลักประกันสัญญา (ข้อ 166)"), self.kind)
        f.addRow(T("จำนวนเงิน (ร้อยละ 5 ข้อ 167)"), self.amt)
        f.addRow(T("เลขที่ / ธนาคารหรือผู้ออก"), self._pair(self.no, self.issuer))
        f.addRow(T("วันที่รับหลักประกัน"), self.bdate)
        f.addRow(T("หลักประกันมีผลถึง"), self.until)
        f.addRow(T("หมายเหตุ"), self.note)
        self.ret = None
        if with_return:
            self.ret = OptDate(p["bond_return_date"], "คืนแล้ว")
            f.addRow(T("วันที่คืนหลักประกัน (ข้อ 169)"), self.ret)
        self.kind.currentIndexChanged.connect(self._en)
        self._en()

    @staticmethod
    def _pair(a, b):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(a, 1)
        h.addWidget(b, 2)
        return w

    def _en(self):
        on = self.kind.currentData() != P.BOND_NONE
        for w in (self.amt, self.no, self.issuer, self.bdate, self.until) + ((self.ret,) if self.ret else ()):
            w.setEnabled(on)

    def values(self):
        on = self.kind.currentData() != P.BOND_NONE
        d = dict(warranty_months=self.wm.value() if self.has_w.currentIndex() == 0 else 0,
                 bond_kind=self.kind.currentData(), bond_amount=self.amt.value() if on else 0,
                 bond_no=self.no.text().strip() if on else "", bond_issuer=self.issuer.text().strip() if on else "",
                 bond_date=self.bdate.iso() if on else None, bond_until=self.until.iso() if on else None,
                 bond_note=self.note.text().strip())
        if self.ret is not None:
            d["bond_return_date"] = self.ret.iso() if on else None
        return d


class ProcPage(QWidget):
    HEAD = ["เลขที่", "วันที่ขอ", "ประเภท", "รายการ/โครงการ", "วิธี", "วงเงิน", "ผู้ขาย/ผู้รับจ้าง",
            "ตามใบสั่ง/สัญญา", "เบิกจ่ายแล้ว", "กำหนดส่ง", "สถานะ", "กอง"]

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = _page("จัดซื้อจัดจ้าง", "ซื้อ · จ้าง · เช่า · แลกเปลี่ยน — ขออนุมัติ › อนุมัติ (จองเงิน) › "
                       "ใบสั่ง/สัญญา (ก่อหนี้ผูกพัน) › ตรวจรับ › เบิกจ่าย · ทุกขั้นตรวจยอดคงเหลือของข้อบัญญัติ")
        QVBoxLayout(self).addWidget(w)
        top = QHBoxLayout()
        top.addWidget(QLabel(T("ปีงบประมาณ")))
        self.fy = fy_spin()
        self.fy.valueChanged.connect(self.refresh)
        top.addWidget(self.fy)
        self.kind = QComboBox()
        self.kind.addItem(T("ทุกประเภท"), None)
        for k in P.KINDS:
            self.kind.addItem(T(k), k)
        self.status = QComboBox()
        self.status.addItem(T("ทุกสถานะ"), None)
        for k in P.STATUSES:
            self.status.addItem(T(k), k)
        self.div = QComboBox()                   # แยกตามกอง (จากรายการงบของกอง)
        self.div.addItem(T("ทุกกอง"), None)
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("ค้นหา…"))
        for wdg in (self.kind, self.status, self.div):
            wdg.currentIndexChanged.connect(self.refresh)
            top.addWidget(wdg)
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        lay.addLayout(top)
        sp = QSplitter(Qt.Vertical)
        self.t = table(self.HEAD, stretch=3)
        self.t.itemSelectionChanged.connect(self.detail)
        self.t.doubleClicked.connect(lambda *_: self.edit())
        sp.addWidget(self.t)
        bottom = QWidget()
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        self.box = BudgetBox()
        bl.addWidget(self.box, 2)
        self.pays = table(["วันที่", "เลขที่ใบสำคัญ", "จำนวนเงิน", "ภาษีหัก ณ ที่จ่าย", "ค่าปรับ", "จ่ายสุทธิ"],
                          stretch=1)
        pg = QGroupBox(T("การเบิกจ่าย"))
        QVBoxLayout(pg).addWidget(self.pays)
        bl.addWidget(pg, 3)
        sp.addWidget(bottom)
        sp.setSizes([440, 360])
        lay.addWidget(sp, 1)
        new = QPushButton(T("รายการใหม่"))
        new.setObjectName("primary")
        nm = QMenu(new)
        for k in P.KINDS:
            nm.addAction(T("ขอ" + k), lambda kk=k: self.new(kk))
        new.setMenu(nm)
        row, btns = _buttons(("แก้ไข", self.edit), ("ลบ", self.delete), (None, None),
                             ("อนุมัติ", self.approve), ("ออกใบสั่ง/ทำสัญญา", self.order),
                             ("ตรวจรับ", self.inspect), ("หลักประกัน · ประกัน…", self.guarantee),
                             ("เบิกจ่ายเงิน", self.pay), ("ยกเลิก", self.cancel),
                             ("แฟ้มเอกสาร 1–9 (สารบัญ)…", self.casefile), ("พิมพ์เอกสาร", self.print_menu),
                             ("รายงาน สขร.1 รายเดือน", self.skr1), ("เอกสารแนบ…", self.docs))
        row.insertWidget(0, new)
        lay.addLayout(row)

    def refresh(self):
        s = self.win.store
        cur = self.div.currentData()
        tops = s.divisions()
        if [self.div.itemData(i) for i in range(1, self.div.count())] != [d["id"] for d in tops]:
            self.div.blockSignals(True)
            self.div.clear()
            self.div.addItem(T("ทุกกอง"), None)
            for d in tops:
                self.div.addItem(d["name"], d["id"])
            self.div.setCurrentIndex(max(0, self.div.findData(cur)))
            self.div.blockSignals(False)
            cur = self.div.currentData()
        self.div.setVisible(bool(tops))
        top_of = {}

        def top(did):
            if did and did not in top_of:
                t = s.top_division(did)
                top_of[did] = (t["id"], t["name"]) if t else (None, "")
            return top_of.get(did, (None, ""))
        rows = s.procurements(self.fy.value(), self.kind.currentData(), self.status.currentData(),
                              self.search.text().strip())
        if cur:
            rows = [p for p in rows if top(p["div_id"])[0] == cur]
        fill(self.t, [[p["number"], TD.thai(p["date_request"]), T(p["kind"]), p["title"],
                       (p["method"] or "").replace("วิธี", ""), float(p["amount"] or 0), p["vendor"],
                       float(p["contract_amount"] or 0), float(s.paid(p["id"])), TD.thai(p["due_date"]),
                       T(p["status"]), top(p["div_id"])[1]] for p in rows], ids=[p["id"] for p in rows])
        colors = {"ขออนุมัติ": "#B45309", "อนุมัติแล้ว": "#1A5FA6", "ก่อหนี้ผูกพัน": "#6D28D9",
                  "ตรวจรับแล้ว": "#0E7F4F", "เบิกจ่ายแล้ว": "#55657A", "ยกเลิก": RED}
        for r, p in enumerate(rows):
            self.t.item(r, 10).setForeground(QColor(colors.get(p["status"], NAVY)))
        self.detail()

    def pid(self):
        return selected_id(self.t)

    def select_pid(self, pid):
        """เลือกรายการจัดซื้อ (เมื่อกดลิงก์จากหน้าครุภัณฑ์/วัสดุ/ยืม-คืน)."""
        p = self.win.store.procurement(pid)
        if p is None:
            return
        fy = TD.fiscal_year(TD.parse(p["date_request"]))
        if fy and self.fy.value() != fy:
            self.fy.setValue(fy)
        for r in range(self.t.rowCount()):
            it = self.t.item(r, 0)
            if it is not None and it.data(Qt.UserRole) == pid:
                self.t.selectRow(r)
                self.t.scrollToItem(it)
                return

    def detail(self):
        pid = self.pid()
        s = self.win.store
        if not pid:
            self.box.show_for(s, None, 0)
            self.pays.setRowCount(0)
            return
        p = s.procurement(pid)
        self.box.show_for(s, p["budget_item_id"], 0 if p["status"] == "ยกเลิก" else
                          max(0.0, (p["contract_amount"] or p["amount"] or 0) - s.paid(pid))
                          if p["status"] != "เบิกจ่ายแล้ว" else 0.0, exclude=pid)
        pays = s.payments(pid)
        fill(self.pays, [[TD.thai(x["date"]), x["voucher_no"], float(x["amount"]), float(x["wht"]),
                          float(x["fine"]), float(x["net"])] for x in pays], ids=[x["id"] for x in pays])

    def new(self, kind):
        if ProcDialog(self, None, kind).exec():
            self.win.refresh()

    def edit(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        if ProcDialog(self, pid).exec():
            self.win.refresh()

    def _do(self, fn, *a, **k):
        try:
            fn(*a, **k)
        except Exception as exc:  # noqa: BLE001
            error(self, exc)
            return False
        self.win.refresh()
        return True

    def delete(self):
        pid = self.pid()
        if pid and QMessageBox.question(self, PRODUCT_TH, T("ลบรายการนี้?")) == QMessageBox.Yes:
            self._do(self.win.store.delete_procurement, pid)

    def approve(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        dlg = FormDialog(self, T("อนุมัติ"), [("date", "วันที่อนุมัติ", "date")])
        if dlg.exec():
            self._do(self.win.store.approve, pid, dlg.values()["date"])

    def order(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        p = self.win.store.procurement(pid)
        ctype = P.CONTRACT_TYPES[2] if (p["amount"] or 0) > 100000 else P.CONTRACT_TYPES[0]
        dlg = FormDialog(self, T("ออกใบสั่ง/ทำสัญญา"), [
            ("vendor", "ผู้ขาย/ผู้รับจ้าง", "text"), ("tax", "เลขประจำตัวผู้เสียภาษี", "text"),
            ("vat", "จดทะเบียนภาษีมูลค่าเพิ่ม", "combo", [(1, "ใช่"), (0, "ไม่ใช่")]),
            ("ctype", "รูปแบบ", "combo", P.CONTRACT_TYPES), ("amount", "จำนวนเงินตามใบสั่ง/สัญญา", "money"),
            ("no", "เลขที่ใบสั่ง/สัญญา", "text"), ("date", "วันที่", "date"), ("due", "กำหนดส่งมอบ", "date"),
            ("egp", "เลขที่โครงการ e-GP", "text")],
            dict(vendor=p["vendor"], tax=p["vendor_tax_id"], vat=p["vendor_vat"], ctype=ctype,
                 amount=p["amount"], no=p["number"], due=p["due_date"], egp=p["egp_no"]))
        if dlg.exec():
            v = dlg.values()
            self._do(self.win.store.order, pid, v["vendor"], v["amount"], v["no"], v["date"], v["due"],
                     v["ctype"], v["egp"], v["vat"], v["tax"])

    def inspect(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        s = self.win.store
        dlg = FormDialog(self, T("ตรวจรับ"), [
            ("date", "วันที่ตรวจรับ", "date"), ("fine", "ค่าปรับ (บาท)", "money"), ("note", "หมายเหตุ", "text")],
            dict(fine=s.fine_for(pid, TD.today())))
        dw, fw = dlg.w["date"][1], dlg.w["fine"][1]
        dw.dateChanged.connect(lambda *_: fw.setValue(s.fine_for(pid, dw.iso())))
        reg = QCheckBox(T("ลงทะเบียนครุภัณฑ์/รับวัสดุเข้าคลังตามรายการที่เลือกไว้"))
        reg.setChecked(True)
        dlg.add_row(reg)
        gw = GuaranteeFields(s, pid)              # ต้องระบุให้ชัด: ประกันความชำรุดบกพร่อง · หลักประกันสัญญา
        dlg.add_row(gw)
        if dlg.exec():
            v = dlg.values()
            try:
                s.save_guarantee(pid, gw.values())
            except Exception as exc:  # noqa: BLE001
                return error(self, exc)
            self._do(s.inspect_proc, pid, v["date"], v["note"], v["fine"], reg.isChecked())

    def guarantee(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        s = self.win.store
        d = QDialog(self)
        d.setWindowTitle(T("หลักประกันสัญญา · ประกันความชำรุดบกพร่อง"))
        v = QVBoxLayout(d)
        info = QLabel()
        info.setWordWrap(True)
        v.addWidget(info)
        gw = GuaranteeFields(s, pid, with_return=True)
        v.addWidget(gw)
        def show():
            g = s.guarantee(pid)
            info.setText(T(f"{g['insp_text']}\n{g['w_text']}\n{g['b_text']}"))
        show()
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText(T("บันทึก"))
        bb.button(QDialogButtonBox.Cancel).setText(T("ยกเลิก"))
        bb.rejected.connect(d.reject)
        def save():
            try:
                s.save_guarantee(pid, gw.values())
            except Exception as exc:  # noqa: BLE001
                return error(d, exc)
            d.accept()
        bb.accepted.connect(save)
        v.addWidget(bb)
        fit_to_screen(d, px(1100), px(800))
        if d.exec():
            self.win.refresh()

    def pay(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        s = self.win.store
        p = s.procurement(pid)
        left = round((p["contract_amount"] or p["amount"] or 0) - s.paid(pid), 2)
        dlg = FormDialog(self, T("เบิกจ่ายเงิน"), [("date", "วันที่", "date"), ("amount", "จำนวนเงิน (บาท)", "money"),
                                                ("voucher", "เลขที่ใบสำคัญ/ฎีกา", "text"), ("note", "หมายเหตุ", "text")],
                         dict(amount=left))
        info = QLabel()
        aw = dlg.w["amount"][1]

        def upd():
            tax = P.wht(aw.value(), bool(p["vendor_vat"]), s.fnum("wht_rate", 1) / 100, s.fnum("wht_min", P.WHT_MIN))
            taken = sum(x["fine"] for x in s.payments(pid))
            fine = max(0.0, (p["fine"] or 0) - taken)
            info.setText(f"{T('คงค้างตามใบสั่ง/สัญญา')} {m(left)} · {T('ภาษีหัก ณ ที่จ่าย')} {m(tax)} · "
                         f"{T('ค่าปรับ')} {m(fine)} · <b>{T('จ่ายสุทธิ')} {m(aw.value() - tax - fine)}</b>")
        aw.valueChanged.connect(upd)
        upd()
        dlg.add_row(info)
        if dlg.exec():
            v = dlg.values()
            self._do(s.pay, pid, v["amount"], v["date"], v["voucher"], v["note"])

    def cancel(self):
        pid = self.pid()
        if not pid:
            return need_selection(self)
        dlg = FormDialog(self, T("ยกเลิก"), [("reason", "เหตุผล", "text")])
        if dlg.exec():
            self._do(self.win.store.cancel, pid, dlg.values()["reason"])

    def skr1(self):
        """แบบ สขร. 1 รายเดือน — เลือกเดือน และกอง (หรือรวมทุกกอง)."""
        s = self.win.store
        fy = self.fy.value()
        months = []                                   # ต.ค. ปีก่อน … ก.ย. ปีงบประมาณ
        for i in range(12):
            mo = (9 + i) % 12 + 1
            yr = fy - 1 if mo >= 10 else fy
            months.append((f"{yr}-{mo}", f"{TD.MONTHS[mo - 1]} {yr}"))
        t = TD.today()
        cur = f"{t.year + 543}-{t.month}"
        divs = [(None, "รวมทุกกอง")] + [(d["id"], d["name"]) for d in s.divisions()]
        dlg = FormDialog(self, T("รายงาน สขร. 1 — สรุปผลการดำเนินการจัดซื้อจัดจ้างในรอบเดือน"),
                         [("month", "เดือน", "combo", months), ("div", "กอง/สำนัก", "combo", divs)],
                         dict(month=cur if any(k == cur for k, _ in months) else months[0][0],
                              div=self.div.currentData()))
        if dlg.exec():
            v = dlg.values()
            yr, mo = (int(x) for x in v["month"].split("-"))
            did = v["div"]
            self.win.preview(R.skr1_report(s, yr, mo, did))

    def casefile(self):
        """แฟ้มเอกสารเรียงตามขั้นตอน (เจ้าของ 22 ธ.ค. 2569): กรอกข้อมูลตามหนังสือสั่งการ แก้ไขแบบ Word รวมเล่มมีสารบัญ."""
        from .pages_casefile import CaseFileDialog
        pid = self.pid()
        if not pid:
            return need_selection(self)
        CaseFileDialog(self, self.win.store, "proc", pid).exec()

    def docs(self):
        from .pages_docs import AttachmentsDialog
        pid = self.pid()
        label = ""
        if pid:
            p = self.win.store.procurement(pid)
            label = f"{p['number']} {p['title']}"
        AttachmentsDialog(self, self.win.store, "จัดซื้อจัดจ้าง" if pid else None, pid, label).exec()

    def print_menu(self):
        pid = self.pid()
        s = self.win.store
        menu = QMenu(self)
        if pid:
            p = s.procurement(pid)
            menu.addAction(T(f"รายงานขอ{p['kind']}"), lambda: self.win.preview(R.proc_request(s, pid)))
            if p["order_date"]:
                menu.addAction(T("ใบสั่ง/สัญญา"), lambda: self.win.preview(R.purchase_order(s, pid)))
            if p["inspect_date"]:
                menu.addAction(T("ใบตรวจรับพัสดุ"), lambda: self.win.preview(R.inspection_doc(s, pid)))
            menu.addSeparator()
        menu.addAction(T("ทะเบียนคุมการจัดซื้อจัดจ้าง"), lambda: self.win.preview(R.proc_register(s, self.fy.value())))
        menu.addAction(T("ทะเบียนคุมการเบิกจ่ายเงิน"), lambda: self.win.preview(R.payment_register(s, self.fy.value())))
        menu.addAction(T("ทะเบียนคุมหลักประกันสัญญา · ประกันความชำรุดบกพร่อง"),
                       lambda: self.win.preview(R.guarantee_register(s, self.fy.value())))
        menu.exec(self.cursor().pos())


# ============================================================ statistics
SERIES = [("requested", "วงเงินที่ขอ", "#2A78D6"), ("committed", "ก่อหนี้ผูกพัน", "#EB6834"),
          ("paid", "เบิกจ่ายแล้ว", "#1BAF7A")]


class BarChart(QWidget):
    """Grouped bars, one axis, legend, hover tooltip — drawn with QPainter."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.setMinimumHeight(300)
        self.setMouseTracking(True)
        self._hits = []

    def set_rows(self, rows):
        self.rows = rows
        self.update()

    @staticmethod
    def _nice(v):
        if v <= 0:
            return 1.0
        import math
        e = 10 ** math.floor(math.log10(v))
        for k in (1, 2, 2.5, 5, 10):
            if v <= k * e:
                return k * e
        return 10 * e

    def paintEvent(self, _):  # noqa: N802 (Qt)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#FCFCFB"))
        f = QFont(self.font())
        f.setPointSize(11)
        p.setFont(f)
        W, H = self.width(), self.height()
        left, right, top, bottom = 96, 16, 40, 34
        x = left
        for _, label, color in SERIES:       # legend
            p.setBrush(QColor(color))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(x, 12, 14, 14), 3, 3)
            p.setPen(QColor("#0B0B0B"))
            p.drawText(QPointF(x + 20, 24), T(label))
            x += 30 + p.fontMetrics().horizontalAdvance(T(label)) + 18
        self._hits = []
        if not self.rows:
            return
        vmax = self._nice(max(max(r[k] for k, _, _ in SERIES) for r in self.rows))
        ph = H - top - bottom
        pw = W - left - right
        p.setPen(QPen(QColor("#E4E2DC"), 1))
        for i in range(5):
            y = top + ph - ph * i / 4
            p.drawLine(QPointF(left, y), QPointF(W - right, y))
            p.setPen(QColor("#52514E"))
            p.drawText(QRectF(0, y - 10, left - 8, 20), Qt.AlignRight | Qt.AlignVCenter, f"{vmax * i / 4:,.0f}")
            p.setPen(QPen(QColor("#E4E2DC"), 1))
        n = len(self.rows)
        slot = pw / n
        bw = max(2.0, min(28.0, (slot * 0.8 - 4) / 3))
        step = max(1, int(n / 16) + (1 if n > 16 else 0))
        for i, r in enumerate(self.rows):
            x0 = left + i * slot + (slot - (bw * 3 + 4)) / 2
            for j, (k, label, color) in enumerate(SERIES):
                h = ph * r[k] / vmax
                rect = QRectF(x0 + j * (bw + 2), top + ph - h, bw, h)
                if h > 0:
                    path = QPainterPath()
                    rad = min(4.0, bw / 2, h)
                    path.addRoundedRect(rect.adjusted(0, 0, 0, rad), rad, rad)
                    p.save()
                    p.setClipRect(QRectF(rect.left(), rect.top(), rect.width(), h))
                    p.fillPath(path, QColor(color))
                    p.restore()
                self._hits.append((QRectF(x0 + j * (bw + 2) - 1, top, bw + 2, ph), r, label, r[k]))
            if i % step == 0:
                p.setPen(QColor("#52514E"))
                p.drawText(QRectF(left + i * slot - 20, top + ph + 4, slot + 40, 22), Qt.AlignHCenter, r["label"])
        p.setPen(QPen(QColor("#8A8984"), 1))
        p.drawLine(QPointF(left, top + ph), QPointF(W - right, top + ph))

    def mouseMoveEvent(self, e):  # noqa: N802 (Qt)
        for rect, r, label, v in self._hits:
            if rect.contains(e.position()):
                QToolTip.showText(e.globalPosition().toPoint(),
                                  f"<b>{r['label']}</b><br>{T(label)}: {v:,.2f} {T('บาท')}<br>"
                                  f"{T('จำนวนรายการขอ')}: {r['count']}", self)
                return
        QToolTip.hideText()


class StatsPage(QWidget):
    MODES = [("day", "รายวัน"), ("month", "รายเดือน"), ("year", "รายปี (หลายปี)")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        w, lay = _page("สถิติ", "สถิติการจัดซื้อจัดจ้างและการเบิกจ่าย รายวัน รายเดือน รายปี เทียบได้หลายปี")
        QVBoxLayout(self).addWidget(w)
        from .widgets import FlowRow
        top = FlowRow()                         # จอเล็ก: ช่องเลือกขึ้นบรรทัดใหม่ ไม่ดันหน้าต่างให้กว้างเกินจอ
        self.mode = QComboBox()
        for k, label in self.MODES:
            self.mode.addItem(T(label), k)
        self.mode.setCurrentIndex(1)
        top.addWidget(self.mode)
        self.month = QComboBox()
        for i, name in enumerate(TD.MONTHS):
            self.month.addItem(name, i + 1)
        self.month.setCurrentIndex(TD.today().month - 1)
        self.year = QSpinBox()
        self.year.setRange(2500, 2700)
        self.year.setValue(TD.today().year + 543)
        self.fy = fy_spin()
        self.fy_from = fy_spin(TD.fiscal_year(TD.today()) - 4)
        self.lab_month = QLabel(T("เดือน"))
        self.lab_fy = QLabel(T("ปีงบประมาณ"))
        self.lab_to = QLabel(T("ถึง"))
        for wdg in (self.lab_month, self.month, self.year, self.lab_fy, self.fy_from, self.lab_to, self.fy):
            top.addWidget(wdg)
        top.addStretch(1)
        _, bs = _buttons(("พิมพ์ PDF", self.pdf), ("ส่งออกตาราง", self.xlsx))
        for b in bs:
            top.addWidget(b)
        lay.addLayout(top)
        for sig in (self.mode.currentIndexChanged, self.month.currentIndexChanged, self.year.valueChanged,
                    self.fy.valueChanged, self.fy_from.valueChanged):
            sig.connect(self.refresh)
        self.cards = {}
        cr = QHBoxLayout()
        for k in ("จำนวนรายการขอ", "วงเงินที่ขอ", "ก่อหนี้ผูกพัน", "เบิกจ่ายแล้ว"):
            self.cards[k] = MoneyCard(k)
            cr.addWidget(self.cards[k])
        lay.addLayout(cr)
        sp = QSplitter(Qt.Vertical)
        self.chart = BarChart()
        sp.addWidget(self.chart)
        tabs = QWidget()
        tl = QHBoxLayout(tabs)
        tl.setContentsMargins(0, 0, 0, 0)
        self.t = table(["ช่วงเวลา", "จำนวน", "วงเงินที่ขอ", "ก่อหนี้ผูกพัน", "เบิกจ่ายแล้ว"], stretch=0)
        tl.addWidget(self.t, 2)
        self.br = {}
        tabs2 = QTabWidget()
        for key, label in (("method", "ตามวิธี"), ("kind", "ตามประเภท"), ("category", "ตามหมวด"),
                           ("vendor", "ตามผู้ขาย/ผู้รับจ้าง")):
            bt = table([label, "จำนวน", "วงเงินที่ขอ", "ก่อหนี้ผูกพัน", "เบิกจ่ายแล้ว"], stretch=0)
            tabs2.addTab(bt, T(label))
            self.br[key] = bt
        tl.addWidget(tabs2, 3)
        sp.addWidget(tabs)
        sp.setSizes([380, 300])
        lay.addWidget(sp, 1)
        self.rows = []

    def refresh(self):
        s = self.win.store
        mode = self.mode.currentData()
        for wdg in (self.lab_month, self.month, self.year):
            wdg.setVisible(mode == "day")
        for wdg in (self.lab_fy, self.fy):
            wdg.setVisible(mode != "day")
        for wdg in (self.fy_from, self.lab_to):
            wdg.setVisible(mode == "year")
        if mode == "day":
            self.rows = s.stats("day", year=self.year.value() - 543, month=self.month.currentData())
            f0 = f1 = TD.fiscal_year(f"{self.year.value() - 543}-{self.month.currentData():02d}-01")
            self.sub = f"{T('เดือน')} {self.month.currentText()} {self.year.value()}"
        elif mode == "month":
            self.rows = s.stats("month", fy=self.fy.value())
            f0 = f1 = self.fy.value()
            self.sub = f"{T('ปีงบประมาณ')} {self.fy.value()}"
        else:
            f0, f1 = sorted((self.fy_from.value(), self.fy.value()))
            self.rows = s.stats("year", fy_from=f0, fy_to=f1)
            self.sub = f"{T('ปีงบประมาณ')} {f0}–{f1}"
        self.chart.set_rows(self.rows)
        fill(self.t, [[r["label"], r["count"], float(r["requested"]), float(r["committed"]), float(r["paid"])]
                      for r in self.rows])
        self.cards["จำนวนรายการขอ"].val.setText(f"{sum(r['count'] for r in self.rows):,}")
        self.cards["วงเงินที่ขอ"].set(sum(r["requested"] for r in self.rows))
        self.cards["ก่อหนี้ผูกพัน"].set(sum(r["committed"] for r in self.rows))
        self.cards["เบิกจ่ายแล้ว"].set(sum(r["paid"] for r in self.rows))
        for key, bt in self.br.items():
            rows = s.breakdown(f0, f1, key)
            fill(bt, [[(T(x["label"]) or "-").replace("วิธี", ""), x["count"], float(x["amount"]),
                       float(x["committed"]), float(x["paid"])] for x in rows])

    def report(self):
        mode = dict(self.MODES)[self.mode.currentData()]
        return R.stats_report(self.win.store, self.rows, f"สถิติการจัดซื้อจัดจ้าง{mode}", self.sub)

    def pdf(self):
        self.win.preview(self.report())

    def xlsx(self):
        from .app import save_report
        save_report(self, self.report(), "xlsx")


__all__ = ["BudgetPage", "ProcPage", "StatsPage", "MUTED", "QAbstractItemView"]
