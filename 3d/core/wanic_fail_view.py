# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ไม่ผ่าน — เลือกวิธีแก้: after a calculation with members that fail, the
user is told at once which marks fail and why (the load that acts against the
load they can take), sees the change the advice makes to each, ticks the ones
to apply — and the program applies them and rebuilds the model.

``proposals(data)`` works on a copy (the fixes of every mark are found
together, as their loads change with each other's sizes); the dialog only
chooses which of them go back into the document."""
from __future__ import annotations

import copy

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from core import wanic_advice as AD
from core import wanic_building as B
from core import wanic_calc as C

#: the QSettings key of «แสดงอัตโนมัติ»
AUTO_KEY = "wanic/fail_dialog_auto"
KIND_TH = {"footing": "ฐานราก", "stump": "ตอม่อ", "column": "เสา", "beam": "คาน", "slab": "พื้น"}
STAIRS = "__stairs__"
CARPORT = "ฐานรากโรงจอดรถ"
CARPORT_COL = "เสาโรงจอดรถ"
NOTE = "__note__"
ROOF = "หลังคา:"


def auto_enabled() -> bool:
    try:
        return str(QSettings().value(AUTO_KEY, "true")).lower() in ("true", "1", "yes")
    except Exception:                                 # noqa: BLE001 - no settings: on
        return True


GROUP_TH = {"beam": "คาน", "column": "เสา", "slab": "พื้น", "footing": "ฐานราก", "roof": "โครงหลังคา",
            "stair": "บันได", "carport": "โรงจอดรถ"}


def failing(res_all) -> list:
    """The members that fail, worst first."""
    return sorted((m for m in res_all.get("members") or [] if not m.ok), key=lambda m: -m.ratio)


def signature(res_all) -> tuple:
    """What fails now — the dialog opens by itself again only when it changes."""
    return tuple(sorted(m.name for m in failing(res_all)))


def proposals(data) -> tuple:
    """(trial document, [row]) — each row a dict: key (mark or STAIRS), kind,
    the change in words, why it failed in plain words, worst ratio."""
    from core import wanic_autodesign as AU
    trial = copy.deepcopy(data)
    lib_bad = AU.detail_failing(data)                 # step 8's detailing checks count too (owner 23 Dec)
    if not failing(C.analyse(data)) and not lib_bad:   # «ผ่านทุกชิ้น» only when a fresh analysis says so
        return trial, []
    out = AU.design(trial)
    lines = out["lines"]
    res = C.analyse(data)
    if not lines:
        return trial, [{"key": m.name.split()[0], "kind": GROUP_TH.get(m.group, m.group), "change":
                        "แก้อัตโนมัติไม่ได้ — ต้องแก้เอง (ดับเบิลคลิกแถวในขั้น 9)", "why": m.plain_text(),
                        "ratio": m.ratio, "failing": True, "manual": True} for m in failing(res)]
    worst = {}
    for m in failing(res):
        mark = m.name.split()[0]
        if mark not in worst or m.ratio > worst[mark].ratio:
            worst[mark] = m
    from core import wanic_advice as AD
    before, after = B.library_of(data), B.library_of(trial)
    rows = []
    for line in lines:
        mark = line.split(" ", 1)[0]
        for key_ in (CARPORT, CARPORT_COL):             # the car port's footing / column (settings, not a mark)
            if line.startswith(key_):
                m = next((m_ for m_ in failing(res) if m_.name.startswith(key_)), None)
                rows.append({"key": key_, "kind": "โรงจอดรถ", "change": line.split(": ", 1)[-1],
                             "why": m.plain_text() if m else "", "ratio": m.ratio if m else 1.0,
                             "failing": m is not None})
                break
        else:
            key_ = None
        if key_:
            continue
        if mark in after:
            m = worst.get(mark)
            rows.append({"key": mark, "kind": KIND_TH.get(after[mark].get("kind"), after[mark].get("kind", "")),
                         "change": line.split(": ", 1)[-1],
                         "why": m.plain_text() if m else "ข้อกำหนดเหล็กเสริม/สัดส่วน (ปรับให้ครบตามมาตรฐาน)",
                         "ratio": m.ratio if m else 1.0, "failing": m is not None or mark in lib_bad})
        elif line.split(":", 1)[0].strip() in AD.ROOF_KEYS:   # a roof member (a setting): its own row, applied
            word = line.split(":", 1)[0].strip()             # (it fell in the stair row and was lost, 22 Dec)
            m = next((m_ for m_ in failing(res) if m_.group == "roof" and m_.name.startswith(word)), None)
            rows.append({"key": ROOF + AD.ROOF_KEYS[word], "kind": "โครงหลังคา", "change": line.split(": ", 1)[-1],
                         "why": m.plain_text() if m else "ปรับให้ประหยัด (ยังผ่าน)", "ratio": m.ratio if m else 0.5,
                         "failing": m is not None})
        elif not line.startswith("บันได"):            # a word for no mark (footings too close, the sway …): told,
            rows.append({"key": NOTE, "kind": "หมายเหตุ", "change": line,   # not mistaken for the stair (22 Dec)
                         "why": "ข้อสังเกตจากการออกแบบอัตโนมัติ (ไม่มีชิ้นส่วนให้ปรับ)", "ratio": 0.0,
                         "failing": False, "note": True})
        else:                                         # a stair line
            if not any(r["key"] == STAIRS for r in rows):
                rows.append({"key": STAIRS, "kind": "บันได", "change": line, "why": "ขนาดขั้น/ท้องบันได/เหล็ก",
                             "ratio": 1.0, "failing": True})
            else:
                next(r for r in rows if r["key"] == STAIRS)["change"] += " · " + line
    for m in out["failing"]:                          # still failing after every round: said, never hidden
        rows.append({"key": m.name.split()[0], "kind": GROUP_TH.get(m.group, m.group),
                     "change": "ยังไม่ผ่านหลังปรับอัตโนมัติ — ต้องแก้เอง", "why": m.plain_text(),
                     "ratio": m.ratio, "failing": True, "manual": True})
    rows.sort(key=lambda r: (not r["failing"], -r["ratio"]))
    assert before is not None
    return trial, rows


def apply_chosen(data, trial, keys) -> int:
    """Copy the chosen marks (and the stairs) from the trial into ``data``."""
    keys = set(keys)
    lib = dict(data.get("library") or {})
    tlib = trial.get("library") or {}
    n = 0
    # the grouped marks per column point, only for the roles chosen (F → footings, C → columns,
    # PC → stumps), with the new marks the grouping made (F2, C2 …)
    def _role(k):
        mk = str(k).split(" ", 1)[0]
        if mk.startswith("PC"):
            return "PC"
        if mk.startswith("F") and mk[1:].isdigit():
            return "F"
        if mk.startswith("C") and mk[1:].isdigit():
            return "C"
        return None
    roles = {r for r in map(_role, keys) if r}
    if roles:
        assign = copy.deepcopy(data.get("assign") or {})
        for node, rec in (trial.get("assign") or {}).items():
            for r in roles:
                if r in rec:
                    assign.setdefault(node, {})[r] = rec[r]
        data["assign"] = assign
        kinds = {"F": "footing", "C": "column", "PC": "stump"}
        for mk, sp in tlib.items():
            if mk not in lib and any(sp.get("kind") == kinds[r] for r in roles):
                lib[mk] = copy.deepcopy(sp)
    for k in keys:
        if k == NOTE:
            continue
        if str(k).startswith(ROOF):                   # a roof member's section (and single/double) from the trial
            sk = str(k)[len(ROOF):]
            ts = trial.get("settings") or {}
            for kk in (sk, f"dbl_{sk}", f"{sk}_sp"):     # the spacing chosen with it (roof_spacing, 29 Dec)
                if kk in ts:
                    data.setdefault("settings", {})[kk] = copy.deepcopy(ts[kk])
            n += 1
            continue
        if k in (CARPORT, CARPORT_COL):
            sk = "carport_foot" if k == CARPORT else "carport_col"
            fc = (trial.get("settings") or {}).get(sk)
            if fc:
                data.setdefault("settings", {})[sk] = list(fc)
                n += 1
        elif k == STAIRS:
            for f, tf in zip(data.get("floors") or [], trial.get("floors") or []):
                if "stairs" in tf:
                    f["stairs"] = copy.deepcopy(tf["stairs"])
            n += 1
        elif k in tlib:
            lib[k] = copy.deepcopy(tlib[k])
            n += 1
    data["library"] = lib
    return n


class FailDialog(QDialog):
    """The failing marks, why, and the change for each — ticked by default."""

    def __init__(self, parent, res_all, rows):
        super().__init__(parent)
        self.setWindowTitle("ไม่ผ่าน — เลือกวิธีแก้ แล้วปรับโมเดลให้อัตโนมัติ")
        self.setMinimumSize(1100, 560)
        self.rows = rows
        lay = QVBoxLayout(self)
        bad = failing(res_all)
        head = QLabel(f"<b>ผลคำนวณ: ไม่ผ่าน {len(bad)} รายการ</b> — โปรแกรมหาวิธีแก้ให้แล้ว {sum(1 for r_ in rows if not r_.get('note'))} เบอร์ "
                      "(เบอร์เดียวกันใช้ทั้งอาคาร จึงแก้ครั้งเดียวได้ทุกต้น/ทุกตัว) · ติ๊กเลือกที่ต้องการ แล้วกด "
                      "«ปรับที่เลือก» — ขนาดและเหล็กจะถูกแก้ โมเดลสร้างใหม่ และคำนวณซ้ำให้เอง (Undo ได้)")
        head.setWordWrap(True)
        head.setStyleSheet("background:#FEF2F2;color:#991B1B;padding:8px;border-radius:6px")
        lay.addWidget(head)
        self.table = QTableWidget(len(rows), 5)
        self.table.setHorizontalHeaderLabels(["แก้", "เบอร์", "ชนิด", "ทำไมไม่ผ่าน (อธิบายง่าย)",
                                              "แนะนำให้ปรับเป็น"])
        self.table.verticalHeader().hide()
        hh = self.table.horizontalHeader()
        for c in (0, 1, 2):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setWordWrap(True)
        for r, row in enumerate(rows):
            it = QTableWidgetItem()
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked)
            self.table.setItem(r, 0, it)
            if row.get("note"):
                it.setCheckState(Qt.Unchecked)
                it.setFlags(Qt.ItemIsEnabled)
            for c, text in ((1, {STAIRS: "บันได", NOTE: "—"}.get(row["key"], str(row["key"]).replace(ROOF, ""))), (2, row["kind"]),
                            (3, row["why"]), (4, row["change"])):
                cell = QTableWidgetItem(text)
                cell.setFlags(Qt.ItemIsEnabled)
                if c == 3 and row["failing"]:
                    dark = self.palette().base().color().lightness() < 128
                    cell.setForeground(QColor("#FCA5A5") if dark else QColor("#B91C1C"))
                self.table.setItem(r, c, cell)
        self.table.resizeRowsToContents()
        lay.addWidget(self.table, 1)
        tips = QLabel("คำแนะนำเรียงจากที่เกินกำลังมากที่สุด · แถวที่ไม่ติ๊กจะไม่ถูกแก้ (แก้เองได้ภายหลังที่ขั้น 2–6 หรือ "
                      "ดับเบิลคลิกแถวในขั้น 9) · ทุกค่าคิดตาม วสท. 011008 / ACI 318 และเหล็กสมมาตร ระยะเรียงตามข้อกำหนด")
        tips.setWordWrap(True)
        lay.addWidget(tips)
        row = QHBoxLayout()
        for text, state in (("เลือกทั้งหมด", Qt.Checked), ("ไม่เลือกเลย", Qt.Unchecked)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, s=state: self._tick_all(s))
            row.addWidget(b)
        self.auto = QCheckBox("แสดงหน้าต่างนี้อัตโนมัติทุกครั้งที่คำนวณแล้วไม่ผ่าน")
        self.auto.setChecked(auto_enabled())
        row.addWidget(self.auto)
        row.addStretch(1)
        ok = QPushButton("✅ ปรับที่เลือก และอัปเดตโมเดล")
        ok.setStyleSheet("font-weight:700")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        later = QPushButton("ไว้ทีหลัง (แก้เอง)")
        later.clicked.connect(self.reject)
        row.addWidget(ok)
        row.addWidget(later)
        lay.addLayout(row)
        self.finished.connect(self._remember)

    def _tick_all(self, state):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(state)

    def _remember(self, *_a):
        try:
            QSettings().setValue(AUTO_KEY, self.auto.isChecked())
        except Exception:                             # noqa: BLE001
            pass

    def chosen(self) -> list:
        return [self.rows[r]["key"] for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == Qt.Checked]
