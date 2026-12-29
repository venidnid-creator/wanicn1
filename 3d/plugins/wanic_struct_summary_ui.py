# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""หน้าต่าง «สรุปโครงสร้าง» (owner 29 Dec): the ratio of every kind of member, the members working hardest, the
pieces counted as concrete / steel work, the reinforcing steel per bar size — and the legend of the ratio map."""
from __future__ import annotations

from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QTabWidget, QVBoxLayout, QWidget,
)

from core import wanic_struct_summary as S


def _table(headers, rows, colour_col=None):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            if isinstance(v, float):
                txt = f"{v:,.2f}" if j == colour_col else f"{v:,.1f}"
            else:
                txt = str(v)
            it = QTableWidgetItem(txt)
            if j == colour_col and isinstance(v, float):
                c = S.band_of(v)[0]
                it.setBackground(QColor.fromRgbF(*c))
                it.setForeground(QColor("white"))
            t.setItem(i, j, it)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def legend_widget() -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(QLabel("อัตราส่วนการใช้งาน:"))
    for _top, col, label in S.BANDS:
        sw = QLabel(f"  {label}  ")
        sw.setStyleSheet("background:%s;color:white;border-radius:4px;padding:2px" % QColor.fromRgbF(*col).name())
        lay.addWidget(sw)
    lay.addStretch(1)
    return w


class StructSummaryDialog(QDialog):
    """The summary of one analysis of ``data`` (``res`` = wanic_calc.analyse(data)); ``groups`` the 3-D pieces."""

    def __init__(self, data, res, groups=(), parent=None, paint=None):
        super().__init__(parent)
        self.setWindowTitle("📊 สรุปโครงสร้าง — อัตราส่วนการใช้งาน · ชิ้นส่วน · เหล็กเสริม")
        self.resize(900, 620)
        self._text = S.text_report(data, res)
        lay = QVBoxLayout(self)
        rows = S.by_group(res)
        bad = sum(r[3] for r in rows)
        head = QLabel(("✅ ทุกชิ้นผ่าน (อัตราส่วน ≤ 1.00)" if not bad else
                       f"⚠ ไม่ผ่าน {bad} รายการ — กด «คำนวณโครงสร้างใหม่ทุกรายการ» ให้โปรแกรมขยายขนาดให้ผ่าน")
                      + " · อัตราส่วน = แรงที่เกิด ÷ กำลังที่รับได้ ตามรายการคำนวณ")
        head.setWordWrap(True)
        head.setStyleSheet("font-weight:bold;color:%s" % ("#15803D" if not bad else "#B91C1C"))
        lay.addWidget(head)
        lay.addWidget(legend_widget())
        tabs = QTabWidget()
        tabs.addTab(_table(["ชนิดชิ้นส่วน", "จำนวนรายการ", "อัตราส่วนสูงสุด", "ไม่ผ่าน", "ชิ้นที่รับแรงมากที่สุด"],
                           rows, colour_col=2), "อัตราส่วนตามชนิด")
        tabs.addTab(_table(["อัตราส่วน", "ชนิด", "ชิ้นส่วน"], S.worst(res, 25), colour_col=0),
                    "ชิ้นที่รับแรงมากที่สุด 25 อันดับ")
        cnt = S.piece_counts(groups)
        crow = [(w, k, n) for w, d in cnt.items() for k, n in d.items()]
        tabs.addTab(_table(["งาน", "ชิ้นส่วน", "จำนวน (ชิ้นในโมเดล)"], crow), "ชิ้นส่วนในโมเดล")
        try:
            rb = S.rebar_by_size(data)
        except Exception:                               # noqa: BLE001 - no concrete in the model
            rb = []
        tabs.addTab(_table(["ขนาดเหล็ก", "ความยาวรวม (ม.)", "น้ำหนัก (กก.)"], rb), "เหล็กเสริมตามขนาด")
        lay.addWidget(tabs, 1)
        bb = QDialogButtonBox()
        if paint is not None:
            b = QPushButton("🌡 ระบายสีโมเดลตามอัตราส่วน")
            b.clicked.connect(lambda: paint(True))
            bb.addButton(b, QDialogButtonBox.ActionRole)
            b2 = QPushButton("คืนสีเดิม")
            b2.clicked.connect(lambda: paint(False))
            bb.addButton(b2, QDialogButtonBox.ActionRole)
        cp = QPushButton("📋 คัดลอกสรุป")
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self._text))
        bb.addButton(cp, QDialogButtonBox.ActionRole)
        bb.addButton(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
