# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The dialog of :mod:`core.wanic_eq_tools`: pick a tool, type its values, read the checks; or read an
ETABS / CSV force table and take each member's envelope."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QPushButton, QTextEdit, QVBoxLayout, QWidget)

from core import wanic_eq_tools as T


class EqToolsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("เครื่องมือต้านแผ่นดินไหว / เสริมกำลัง")
        self.resize(900, 640)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.pick = QComboBox()
        for k, (name, _f, _s) in T.TOOLS.items():
            self.pick.addItem(name, k)
        left.addWidget(self.pick)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        left.addWidget(self.form_host, 1)
        row = QHBoxLayout()
        self.go = QPushButton("คำนวณ")
        self.csv_btn = QPushButton("นำเข้าแรง ETABS/CSV…")
        row.addWidget(self.go)
        row.addWidget(self.csv_btn)
        left.addLayout(row)
        lay.addLayout(left, 2)
        self.out = QTextEdit()
        self.out.setReadOnly(True)
        lay.addWidget(self.out, 3)
        self.edits = {}
        self.pick.currentIndexChanged.connect(self._build)
        self.go.clicked.connect(self.calc)
        self.csv_btn.clicked.connect(self.import_csv)
        self._build()

    def _build(self):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.edits = {}
        for k, label, unit, dflt in T.TOOLS[self.key()][2]:
            e = QLineEdit(f"{dflt:g}")
            self.edits[k] = e
            self.form.addRow(f"{label}" + (f" ({unit})" if unit else ""), e)
        self.calc()

    def key(self) -> str:
        return self.pick.currentData()

    def values(self) -> dict:
        out = {}
        for k, e in self.edits.items():
            try:
                out[k] = float(e.text().replace(",", ""))
            except ValueError:
                pass
        return out

    def calc(self):
        try:
            r = T.run(self.key(), self.values())
        except (ValueError, ZeroDivisionError, KeyError) as ex:
            self.out.setPlainText(f"ค่าที่กรอกใช้ไม่ได้: {ex}")
            return None
        txt = [r["title"], ""] + r["lines"] + [""]
        txt += [("✔ ผ่าน  " if o else "✘ ไม่ผ่าน  ") + t for o, t in r["checks"]]
        txt += ["", "สรุป: " + ("ผ่านทุกข้อ" if r["ok"] else "มีข้อที่ไม่ผ่าน — ปรับขนาด/เหล็ก/จำนวนชั้นแล้วคำนวณใหม่")]
        self.out.setPlainText("\n".join(txt))
        return r

    def import_csv(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "ตารางแรงจาก ETABS (.csv)", "", "CSV (*.csv *.txt)")
        if not path:
            return []
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            rows = T.envelope(f.read())
        if not rows:
            self.out.setPlainText("ไม่พบคอลัมน์ Story / Label / P V2 V3 T M2 M3 ในไฟล์")
            return rows
        keys = ("P", "V2", "V3", "T", "M2", "M3")
        lines = ["ค่าสูงสุดของแต่ละชิ้นส่วน (ทุกกรณีน้ำหนัก ทุกตำแหน่ง · หน่วยตามไฟล์)", "",
                 "ชั้น\tชิ้นส่วน\t" + "\t".join(keys)]
        for r in rows:
            lines.append(f"{r['story']}\t{r['label']}\t" + "\t".join(f"{r[k]:.2f}" if k in r else "-" for k in keys))
        self.out.setPlainText("\n".join(lines))
        return rows
