# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
# WANICNSURVEY 3D — «งานสำรวจ» (owner, 19 Dec: «เพิ่มเมนูงานสำรวจ … เมอเกเตอร์ ยีออเดซี ยีออพิสิก …
# การสำรวจ ในประเทศไทย มีมาตรฐานอะไรบ้าง ใส่เข้ามาได้เลย»; 20 Dec: the Department of Lands' page on the law
# of land surveying).
"""แผงงานสำรวจ: พิกัดและเส้นโครงแผนที่ · ยีออเดซี · วงรอบ · ระดับ · เนื้อที่ · ธรณีฟิสิกส์ · มาตรฐานและกฎหมาย.
The computations are :mod:`core.wanic_survey`; the standards and the law are :mod:`core.wanic_survey_std`."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from core import wanic_fieldbook as FB
from core import wanic_setout as SO
from core import wanic_survey as S
from core import wanic_survey_std as STD
from core.wanic_ui import safe as _safe

TITLE = "งานสำรวจ"


def _num(lo, hi, dec, val, step=1.0, suffix=""):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    if suffix:
        w.setSuffix(suffix)
    return w


def _out():
    o = QPlainTextEdit()
    o.setReadOnly(True)
    o.setMinimumHeight(150)
    return o


def _table(cols, rows):
    t = QTableWidget(rows, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.horizontalHeader().setStretchLastSection(True)
    t.setMinimumHeight(170)
    return t


def _cells(t, cols=None):
    """The rows of a table that have every cell filled, as text."""
    out = []
    for r in range(t.rowCount()):
        vals = [(t.item(r, c).text().strip() if t.item(r, c) else "") for c in range(cols or t.columnCount())]
        if all(vals):
            out.append(vals)
    return out


class SurveyPanel(QWidget):
    def __init__(self, app=None):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        head = QLabel("📐 งานสำรวจ — พิกัด เส้นโครงแผนที่ ยีออเดซี วงรอบ ระดับ เนื้อที่ ธรณีฟิสิกส์ "
                      "มาตรฐานและกฎหมายการรังวัด")
        head.setWordWrap(True)
        head.setStyleSheet("font-weight: 600;")
        lay.addWidget(head)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        for name, build in (("พิกัด / UTM", self._tab_coords), ("ยีออเดซี", self._tab_geodesy),
                            ("สมุดสนาม", self._tab_fieldbook), ("วงรอบ", self._tab_traverse), ("ระดับ", self._tab_level), ("สมุดระดับ", self._tab_level_book),
                            ("สายระดับ ไป–กลับ", self._tab_level_line),
                            ("ความสูง GNSS → รทก.", self._tab_gnss),
                            ("จุดสำรวจ → รทก.", self._tab_points),
                            ("วางโค้งราบ", self._tab_curve), ("โค้งดิ่ง / ยกโค้ง", self._tab_vertical),
                            ("วางผัง / ปริมาตรดิน", self._tab_setout), ("ข่ายงาน CPM", self._tab_network),
                            ("เนื้อที่", self._tab_area), ("ธรณีฟิสิกส์", self._tab_geophys),
                            ("มาตรฐาน / กฎหมาย", self._tab_law)):
            w = QWidget()
            build(w)
            sc = QScrollArea()
            sc.setWidget(w)
            sc.setWidgetResizable(True)
            self.tabs.addTab(sc, name)
        pick = QToolButton()                          # the tabs no longer fit in one line: all of them in a menu
        pick.setText("ทุกหัวข้อ ▾")
        pick.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(pick)
        for i in range(self.tabs.count()):
            menu.addAction(self.tabs.tabText(i), lambda i=i: self.tabs.setCurrentIndex(i))
        pick.setMenu(menu)
        self.tabs.setCornerWidget(pick)

    # ---- coordinates -------------------------------------------------------------
    def _tab_coords(self, w):
        f = QFormLayout(w)
        self.c_datum = QComboBox()
        self.c_datum.addItems(list(S.DATUMS))
        self.c_to = QComboBox()
        self.c_to.addItems(list(S.DATUMS))
        self.c_shift = QComboBox()
        for code, v in S.INDIAN75_TO_WGS84.items():
            self.c_shift.addItem(v[0], code)
        self.c_lat = QLineEdit("13 45 22.68")
        self.c_lon = QLineEdit("100 30 06.48")
        self.c_h = _num(-500, 9000, 3, 0.0, suffix=" ม.")
        self.c_E = _num(0, 1e7, 3, 0.0, suffix=" ม.")
        self.c_N = _num(0, 1e7, 3, 0.0, suffix=" ม.")
        self.c_zone = QComboBox()
        for z in S.THAI_ZONES:
            self.c_zone.addItem(f"โซน {z} (เมริเดียนกลาง {S.central_meridian(z):.0f}° ตะวันออก)", z)
        f.addRow("พื้นหลักฐาน (datum) ต้นทาง", self.c_datum)
        f.addRow("ละติจูด (องศา ลิปดา ฟิลิปดา)", self.c_lat)
        f.addRow("ลองจิจูด", self.c_lon)
        f.addRow("ความสูงเหนือทรงรี h", self.c_h)
        f.addRow("แปลงเป็นพื้นหลักฐาน", self.c_to)
        f.addRow("ค่าแปลงพื้นหลักฐาน", self.c_shift)
        b = QPushButton("ภูมิศาสตร์ → UTM / Mercator")
        b.clicked.connect(lambda: _safe(self, self.geo_to_grid))
        f.addRow(b)
        f.addRow(QLabel("— หรือจากพิกัดฉาก UTM —"))
        f.addRow("E (ตะวันออก)", self.c_E)
        f.addRow("N (เหนือ)", self.c_N)
        f.addRow("โซน", self.c_zone)
        b2 = QPushButton("UTM → ภูมิศาสตร์")
        b2.clicked.connect(lambda: _safe(self, self.grid_to_geo))
        f.addRow(b2)
        self.c_out = _out()
        f.addRow(self.c_out)

    def geo_to_grid(self):
        lat, lon = S.parse_angle(self.c_lat.text()), S.parse_angle(self.c_lon.text())
        src, dst = self.c_datum.currentText(), self.c_to.currentText()
        code = self.c_shift.currentData()
        la2, lo2, h2 = S.shift(lat, lon, self.c_h.value(), src, dst, code)
        lines = [f"ต้นทาง {src}: φ {S.dms(lat)}  λ {S.dms(lon)}  h {self.c_h.value():.3f} ม."]
        if src != dst:
            lines.append(f"แปลงเป็น {dst} — ค่าแปลง {S.INDIAN75_TO_WGS84[code][0]}:")
            lines.append(f"   φ {S.dms(la2)}  λ {S.dms(lo2)}  h {h2:.3f} ม.")
        for dat, la, lo in ((src, lat, lon),) + (((dst, la2, lo2),) if src != dst else ()):
            u = S.to_utm(la, lo, dat)
            lines.append(f"UTM {dat} โซน {u['zone']}N" + (f" (EPSG:{u['epsg']})" if u["epsg"] else "")
                         + f":  E {u['E']:,.3f}  N {u['N']:,.3f}")
            lines.append(f"   ตัวคูณมาตราส่วน k {u['k']:.8f} · มุมบรรจบกริด γ {S.dms(u['convergence'])}")
        x, y, k = S.mercator(lat, lon, ell=S.DATUMS[src][0])
        lines.append(f"Mercator (ทรงรี {S.DATUMS[src][0].name}): x {x:,.3f}  y {y:,.3f}  k {k:.6f}")
        wx, wy = S.web_mercator(la2 if dst == "WGS84" else lat, lo2 if dst == "WGS84" else lon)
        lines.append(f"Web Mercator (EPSG:3857, แผนที่เว็บ): x {wx:,.3f}  y {wy:,.3f}")
        self.c_out.setPlainText("\n".join(lines))

    def grid_to_geo(self):
        z = self.c_zone.currentData()
        dat = self.c_datum.currentText()
        la, lo = S.from_utm(self.c_E.value(), self.c_N.value(), z, dat)
        u = S.to_utm(la, lo, dat, zone=z)
        dst, code = self.c_to.currentText(), self.c_shift.currentData()
        more = ""
        if dst != dat:
            la2, lo2, _h = S.shift(la, lo, 0.0, dat, dst, code)
            v = S.to_utm(la2, lo2, dst, zone=z)
            more = (f"\nแปลงเป็น {dst} — ค่าแปลง {S.INDIAN75_TO_WGS84[code][0]}:\n"
                    f"→ φ {S.dms(la2)} ({la2:.9f}°)  λ {S.dms(lo2)} ({lo2:.9f}°)\n"
                    f"UTM {dst} โซน {z}N:  E {v['E']:,.3f}  N {v['N']:,.3f}")
        self.c_out.setPlainText(f"{dat} โซน {z}N: E {self.c_E.value():,.3f}  N {self.c_N.value():,.3f}\n"
                                f"→ φ {S.dms(la)} ({la:.9f}°)  λ {S.dms(lo)} ({lo:.9f}°)\n"
                                f"ตัวคูณมาตราส่วน k {u['k']:.8f} · มุมบรรจบกริด γ {S.dms(u['convergence'])}" + more)

    # ---- geodesy -------------------------------------------------------------------
    def _tab_geodesy(self, w):
        f = QFormLayout(w)
        self.g_ell = QComboBox()
        self.g_ell.addItems(list(S.ELLIPSOIDS))
        self.g_p1 = (QLineEdit("13 45 22.68"), QLineEdit("100 30 06.48"))
        self.g_p2 = (QLineEdit("18 47 24.00"), QLineEdit("98 58 48.00"))
        self.g_h = _num(-500, 9000, 3, 10.0, suffix=" ม.")
        f.addRow("ทรงรี", self.g_ell)
        f.addRow("จุดที่ 1 ละติจูด", self.g_p1[0])
        f.addRow("จุดที่ 1 ลองจิจูด", self.g_p1[1])
        f.addRow("จุดที่ 2 ละติจูด", self.g_p2[0])
        f.addRow("จุดที่ 2 ลองจิจูด", self.g_p2[1])
        f.addRow("ความสูงเฉลี่ยของแนว h (ตัวคูณความสูง)", self.g_h)
        b = QPushButton("คำนวณระยะ อะซิมุท และตัวคูณรวม")
        b.clicked.connect(lambda: _safe(self, self.geodesy))
        f.addRow(b)
        self.g_out = _out()
        f.addRow(self.g_out)

    def geodesy(self):
        ell = S.ELLIPSOIDS[self.g_ell.currentText()]
        la1, lo1 = (S.parse_angle(e.text()) for e in self.g_p1)
        la2, lo2 = (S.parse_angle(e.text()) for e in self.g_p2)
        s, a1, a2 = S.inverse(la1, lo1, la2, lo2, ell)
        dat = "Indian 1975" if ell is S.EVEREST_1830 else "WGS84"
        cf = S.combined_factor((la1 + la2) / 2, (lo1 + lo2) / 2, self.g_h.value(), dat)
        self.g_out.setPlainText(
            f"ระยะบนทรงรี {ell.name} (Vincenty): {s:,.4f} ม.\n"
            f"อะซิมุทไป {S.dms(a1)} · อะซิมุทกลับ {S.dms(a2)}\n"
            f"ตัวคูณมาตราส่วน k {cf['k']:.8f} × ตัวคูณความสูง R/(R+h) {cf['ef']:.8f} = ตัวคูณรวม {cf['cf']:.8f}\n"
            f"ระยะกริดโดยประมาณ = ระยะพื้นดิน × ตัวคูณรวม")

    # ---- the field book of a traverse station ------------------------------------------
    #: the worked examples of the owner's forms: circle readings, zenith pairs, slope distances, Hi, Ht, target
    F_EXAMPLES = {
        "LLRR": (("0 00 10", "65 24 58", "245 25 04", "180 00 02", "90 00 10", "155 24 55", "335 24 52", "270 00 04"),
                 (("74 30 00", "285 30 02"),), "50.435 50.432", 1.50, 1.25, 1),
        "DRDR": (("0 00 20.0", "180 00 22.5", "334 28 44.5", "154 28 36.0", "90 00 20.0", "270 00 25.0", "115 32 07.5",
                  "295 32 07.0"),
                 (("89 35 33.5", "270 24 28.0"), ("89 35 39.0", "270 24 26.0")), "284.228 284.228 284.228", 0.0, 0.0, 1),
    }

    def _tab_fieldbook(self, w):
        v = QVBoxLayout(w)
        note = QLabel("ลดค่าสมุดสนามทีละสถานี: A = ที่หมายหลัง, B = ที่หมายหน้า มุมที่ได้คือมุมเวียนขวาจาก A ไป B "
                      "ตัวเลขที่แสดงเป็นตัวอย่าง พิมพ์ทับได้ (องศา ลิปดา ฟิลิปดา เว้นวรรค)")
        note.setWordWrap(True)
        v.addWidget(note)
        f = QFormLayout()
        self.f_method = QComboBox()
        self.f_method.addItem("LLRR (ซ้าย ซ้าย ขวา ขวา)", "LLRR")
        self.f_method.addItem("DRDR (โรงเรียนแผนที่ กรมแผนที่ทหาร)", "DRDR")
        f.addRow("แบบการจด", self.f_method)
        v.addLayout(f)
        self.f_h = _table(["ที่หมาย", "หน้ากล้อง", "ค่าอ่านจานองศาราบ"], 8)
        self.f_h.setMinimumHeight(280)
        v.addWidget(self.f_h)
        self.f_v = _table(["จานองศาดิ่ง หน้าซ้าย", "จานองศาดิ่ง หน้าขวา"], 2)
        self.f_v.setFixedHeight(100)
        self.f_v.setColumnWidth(0, 170)
        v.addWidget(self.f_v)
        f = QFormLayout()
        self.f_sd = QLineEdit()
        self.f_to = QComboBox()
        self.f_to.addItems(["B (ที่หมายหน้า)", "A (ที่หมายหลัง)"])
        self.f_hi = _num(0, 10, 3, 0.0, 0.01, " ม.")
        self.f_ht = _num(0, 10, 3, 0.0, 0.01, " ม.")
        f.addRow("ระยะลาด SD (ม.) เว้นวรรคแต่ละค่า", self.f_sd)
        f.addRow("มุมดิ่งและระยะวัดไปที่", self.f_to)
        f.addRow("ความสูงกล้อง Hi", self.f_hi)
        f.addRow("ความสูงเป้าเล็ง Ht", self.f_ht)
        v.addLayout(f)
        row = QHBoxLayout()
        b = QPushButton("คำนวณสมุดสนาม")
        b.clicked.connect(lambda: _safe(self, self.fieldbook))
        row.addWidget(b)
        b2 = QPushButton("ส่งเข้าแท็บวงรอบ")
        b2.clicked.connect(lambda: _safe(self, self.fieldbook_to_traverse))
        row.addWidget(b2)
        b3 = QPushButton("เริ่มวงรอบใหม่")
        b3.clicked.connect(lambda: _safe(self, self.fieldbook_restart))
        row.addWidget(b3)
        v.addLayout(row)
        self.f_out = _out()
        self.f_out.setMinimumHeight(240)
        v.addWidget(self.f_out)
        self._f_sent, self._f_ahead, self._f_closing = 0, True, 0.0
        self.f_method.currentIndexChanged.connect(self._fieldbook_form)
        self._fieldbook_form()

    def _fieldbook_form(self, *_):
        """The form of the chosen method, filled with its worked example."""
        m = self.f_method.currentData()
        circle, vert, sd, hi, ht, to = self.F_EXAMPLES[m]
        for r, ((target, face), text) in enumerate(zip(FB.ORDERS[m], circle)):
            for c, t in enumerate((target, face)):
                it = QTableWidgetItem(t)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.f_h.setItem(r, c, it)
            self.f_h.setItem(r, 2, QTableWidgetItem(text))
        for r in range(2):
            for c in range(2):
                self.f_v.setItem(r, c, QTableWidgetItem(vert[r][c] if r < len(vert) else ""))
        self.f_sd.setText(sd)
        self.f_hi.setValue(hi)
        self.f_ht.setValue(ht)
        self.f_to.setCurrentIndex(to)
        self.f_out.clear()

    def fieldbook(self):
        m = self.f_method.currentData()
        read = [S.parse_angle(row[2]) for row in _cells(self.f_h)]
        lines = []
        if m == "LLRR":
            r = FB.llrr(read)
            for i, s in enumerate(r["sets"], 1):
                lines.append(f"ชุดที่ {i}: หน้าซ้าย {S.dms(s['left'])} · หน้าขวา {S.dms(s['right'])} · "
                             f"เฉลี่ย {S.dms(s['mean'])}")
        else:
            r = FB.drdr(read)
            lines.append(f"ชุดที่ 1 (A→B) {S.dms(r['raw'][0])} · ชุดที่ 2 (B→A) {S.dms(r['raw'][1])}")
            lines.append(f"ผลรวมคลาดเคลื่อนจาก 360°: {r['misclosure_sec']:+.2f}″ · ค่าแก้มุมละ "
                         f"{r['correction_sec']:+.2f}″")
        lines.append(f"มุมราบเวียนขวา A→B = {S.dms(r['angle'])}")
        z = FB.zenith([(S.parse_angle(a), S.parse_angle(b)) for a, b in _cells(self.f_v)])
        for i, p in enumerate(z["pairs"], 1):
            lines.append(f"มุมดิ่งคู่ที่ {i}: คลาดเคลื่อนจาก 360° {p['misclosure_sec']:+.2f}″ · Z {S.dms(p['z'])}")
        d = FB.distance([float(t) for t in self.f_sd.text().replace(",", " ").split()], z["z"], self.f_hi.value(),
                        self.f_ht.value())
        lines.append(f"มุมเซนิทเฉลี่ย Z = {S.dms(z['z'])} · มุมดิ่ง V = {S.dms(90.0 - z['z'])}")
        lines.append(f"ระยะลาดเฉลี่ย {d['sd']:.4f} ม. (ต่างกันมากสุด {d['spread_mm']:.1f} มม.)")
        lines.append(f"ระยะราบ HD = SD · sin Z = {d['hd']:.4f} ม. (ไป {self.f_to.currentText()})")
        lines.append(f"ผลต่างระดับ = SD · cos Z + Hi − Ht = {d['dh']:+.4f} ม.")
        self.f_out.setPlainText("\n".join(lines))
        return r["angle"], d["hd"]

    def fieldbook_restart(self):
        """The next station sent is the first of a new traverse."""
        self._f_sent = 0
        self.t_tab.clearContents()
        self.f_out.setPlainText("ล้างตารางวงรอบแล้ว สถานีถัดไปที่ส่งจะเป็นสถานีแรก")

    def fieldbook_to_traverse(self):
        """The station as the next row of the traverse, whose rows hold the angle and the leg AHEAD. A distance
        measured to the back target is the leg of the row before; that of the first station is the leg that closes
        the loop, so it stays on the last row until the next station moves it down."""
        angle, hd = self.fieldbook()
        ahead = self.f_to.currentIndex() == 0
        if self._f_sent and ahead != self._f_ahead:
            raise ValueError("วงรอบเดียวกันต้องวัดระยะไปทางเดียวกันทุกสถานี (ที่หมายหน้า หรือที่หมายหลัง)")
        if not self._f_sent:
            self.t_tab.clearContents()           # the traverse tab's own example
        r = self._f_sent
        if r >= self.t_tab.rowCount():
            self.t_tab.setRowCount(r + 1)
        d, rest = divmod(round(angle * 360000.0), 360000)
        mi, cs = divmod(rest, 6000)
        self.t_tab.setItem(r, 0, QTableWidgetItem(f"{d} {mi:02d} {cs / 100:05.2f}"))
        if ahead:
            self.t_tab.setItem(r, 1, QTableWidgetItem(f"{hd:.3f}"))
        else:
            if r == 0:
                self._f_closing = hd
            else:
                self.t_tab.setItem(r - 1, 1, QTableWidgetItem(f"{hd:.3f}"))
            self.t_tab.setItem(r, 1, QTableWidgetItem(f"{self._f_closing:.3f}"))
        self._f_ahead = ahead
        self._f_sent = r + 1
        self.f_out.appendPlainText(f"ส่งเข้าแท็บวงรอบ แถวที่ {r + 1} แล้ว" + (
            "" if ahead else " — ระยะไปที่หมายหลังลงเป็นระยะของแถวก่อนหน้า ส่วนระยะของสถานีแรกเป็นเส้นปิดวงรอบ "
                             "(แถวสุดท้าย) ต้องส่งครบทุกสถานีตามลำดับก่อนคำนวณ"))

    # ---- traverse ------------------------------------------------------------------
    def _tab_traverse(self, w):
        v = QVBoxLayout(w)
        f = QFormLayout()
        self.t_E = _num(-1e7, 1e7, 3, 1000.0, suffix=" ม.")
        self.t_N = _num(-1e7, 1e7, 3, 1000.0, suffix=" ม.")
        self.t_az = QLineEdit("0 00 00")
        self.t_cls = QComboBox()
        for k_, c in {**STD.TRAVERSE_CLASSES, **STD.RTSD_TRAVERSE}.items():
            self.t_cls.addItem(c["name"], k_)
        f.addRow("จุดเริ่ม E", self.t_E)
        f.addRow("จุดเริ่ม N", self.t_N)
        f.addRow("อะซิมุทแนวหลัง (กลับทาง)", self.t_az)
        f.addRow("เกณฑ์ความคลาดเคลื่อน", self.t_cls)
        v.addLayout(f)
        v.addWidget(QLabel("มุมราบวัดทางขวา และระยะราบ (วงรอบปิดกลับจุดเริ่ม)"))
        self.t_tab = _table(["มุม (° ′ ″)", "ระยะ (ม.)"], 8)
        for r, (a, d) in enumerate((("90 00 00", "100.000"), ("90 00 05", "100.010"), ("89 59 55", "99.990"),
                                    ("90 00 00", "100.020"))):
            self.t_tab.setItem(r, 0, QTableWidgetItem(a))
            self.t_tab.setItem(r, 1, QTableWidgetItem(d))
        v.addWidget(self.t_tab)
        b = QPushButton("คำนวณและปรับแก้วงรอบ (Bowditch)")
        b.clicked.connect(lambda: _safe(self, self.traverse))
        v.addWidget(b)
        self.t_out = _out()
        v.addWidget(self.t_out)

    def traverse(self):
        rows = _cells(self.t_tab)
        ang = [S.parse_angle(a) for a, _d in rows]
        dist = [float(d) for _a, d in rows]
        r = S.traverse((self.t_E.value(), self.t_N.value()), S.parse_angle(self.t_az.text()), ang, dist)
        cls = {**STD.TRAVERSE_CLASSES, **STD.RTSD_TRAVERSE}[self.t_cls.currentData()]
        ok = STD.check_traverse(r, len(ang), cls)
        lines = [f"มุมคลาดเคลื่อน {r['angular_misclosure_sec']:+.1f}″ · ระยะคลาดเคลื่อน {r['linear_misclosure']:.4f} ม. "
                 f"(ΔE {r['fE']:+.4f}, ΔN {r['fN']:+.4f}) · ความยาวรวม {r['length']:,.3f} ม.",
                 f"อัตราส่วนความถูกต้อง 1 : {r['ratio']:,.0f}"]
        lines += [f"เกณฑ์ {cls['name']}: " + ("ผ่าน ✓" if ok["passes"] else "ไม่ผ่าน ✗")] + ok["notes"]
        lines.append(f"ที่มา: {cls['source']}")
        lines.append("จุดหลังปรับแก้:")
        for i, (e, n) in enumerate(r["points"]):
            lines.append(f"  {i:>2}  E {e:,.4f}  N {n:,.4f}")
        lines.append(f"เนื้อที่ในวงรอบ {S.area(r['points'][:-1]):,.3f} ตร.ม. = {S.rai_text(S.area(r['points'][:-1]))}")
        self.t_out.setPlainText("\n".join(lines))

    # ---- levelling -----------------------------------------------------------------
    def _tab_level(self, w):
        v = QVBoxLayout(w)
        f = QFormLayout()
        self.l_rl = _num(-1000, 9000, 4, 10.0, suffix=" ม.")
        self.l_close = _num(-1000, 9000, 4, 10.0, suffix=" ม.")
        self.l_km = _num(0.001, 1000, 3, 1.0, suffix=" กม.")
        self.l_cls = QComboBox()
        for k_, c in STD.LEVEL_CLASSES.items():
            self.l_cls.addItem(c["name"], k_)
        f.addRow("ค่าระดับหมุดเริ่ม", self.l_rl)
        f.addRow("ค่าระดับหมุดปิด", self.l_close)
        f.addRow("ระยะทางเดินระดับ K", self.l_km)
        f.addRow("เกณฑ์", self.l_cls)
        v.addLayout(f)
        self.l_tab = _table(["BS (ม.)", "FS (ม.)"], 10)
        for r, (a, b_) in enumerate((("1.523", "1.211"), ("1.402", "1.706"), ("0.988", "0.995"))):
            self.l_tab.setItem(r, 0, QTableWidgetItem(a))
            self.l_tab.setItem(r, 1, QTableWidgetItem(b_))
        v.addWidget(self.l_tab)
        b = QPushButton("คำนวณค่าระดับ")
        b.clicked.connect(lambda: _safe(self, self.level))
        v.addWidget(b)
        self.l_out = _out()
        v.addWidget(self.l_out)

    def level(self):
        rows = _cells(self.l_tab)
        cls = STD.LEVEL_CLASSES[self.l_cls.currentData()]
        r = S.levelling(self.l_rl.value(), [a for a, _ in rows], [b for _, b in rows], self.l_close.value(),
                        self.l_km.value(), cls["c_mm"])
        lines = [f"หมุดที่ {i}: {v_:.4f} ม." for i, v_ in enumerate(r["rls"])]
        lines.append(f"ค่าคลาดเคลื่อนปิด {r['misclosure_mm']:+.1f} มม.")
        if r["allowance_mm"] is not None:
            lines.append(f"เกณฑ์ {cls['name']}: ±{cls['c_mm']:g}√K = ±{r['allowance_mm']:.1f} มม. → "
                         + ("ผ่าน ✓" if r["passes"] else "ไม่ผ่าน ✗"))
        lines.append(f"ที่มา: {cls['source']}")
        self.l_out.setPlainText("\n".join(lines))

    # ---- a level line, run forward and back ---------------------------------------------
    #: วิชาการระดับ, the field book of BM.1–BM.2 (that of BM.X–BM.1 is not used: its printed back-sights sum to
    #: 13.382, not the 13.392 written under them) and หน้า 52–53 (the line BM.X–BM.Y)
    V_BOOK = (("1.453 1.463 1.473 1.483 1.493 1.404 1.414", "1.424 1.434 1.444 1.454 1.464 1.474 1.450"),
              ("1.447 1.457 1.467 1.477 1.487 1.497 1.407", "1.448 1.458 1.468 1.478 1.488 1.498 1.437"))
    V_LINE = (("BM.1", "1.0", "-0.376", "+0.379"), ("BM.2", "0.7", "+0.039", "-0.036"),
              ("BM.3", "0.7", "-0.137", "+0.135"), ("BM.Y", "0.8", "+0.310", "-0.312"))

    def _tab_level_line(self, w):
        v = QVBoxLayout(w)
        note = QLabel("สายระดับที่ทำไปและทำกลับทุกตอน ระหว่างหมุดที่ทราบค่าสองหมุด (วงรอบระดับ: ใส่ค่าหมุดปิดเท่าหมุดเริ่ม) "
                      "ตัวเลขที่แสดงเป็นตัวอย่าง พิมพ์ทับได้")
        note.setWordWrap(True)
        v.addWidget(note)
        f = QFormLayout()
        self.v_cls = QComboBox()
        for k_, c in STD.RTSD_LEVEL.items():
            self.v_cls.addItem(f"{c['name']} · ไป–กลับ {c['section_mm']:g}√K · บรรจบ {c['line_mm']:g}√K มม.", k_)
        self.v_cls.setCurrentIndex(self.v_cls.count() - 1)
        self.v_start = _num(-1000, 9000, 4, 100.0, suffix=" ม.")
        self.v_close = _num(-1000, 9000, 4, 99.85, suffix=" ม.")
        f.addRow("เกณฑ์กรมแผนที่ทหาร", self.v_cls)
        f.addRow("ค่าระดับหมุดเริ่ม", self.v_start)
        f.addRow("ค่าระดับหมุดปิด", self.v_close)
        v.addLayout(f)
        v.addWidget(QLabel("1) สมุดสนามของตอน (ไม้หลัง/ไม้หน้า เว้นวรรคแต่ละค่า)"))
        f = QFormLayout()
        self.v_name = QLineEdit("BM.2")
        self.v_km = _num(0.001, 1000, 3, 0.7, 0.1, " กม.")
        self.v_read = [QLineEdit(t) for pair in self.V_BOOK for t in pair]
        f.addRow("ถึงหมุด", self.v_name)
        f.addRow("ระยะของตอน", self.v_km)
        for label, e in zip(("ทำไป: ไม้หลัง (+)", "ทำไป: ไม้หน้า (−)", "ทำกลับ: ไม้หลัง (+)", "ทำกลับ: ไม้หน้า (−)"),
                            self.v_read):
            f.addRow(label, e)
        v.addLayout(f)
        b = QPushButton("คำนวณตอนนี้และเพิ่มลงตาราง")
        b.clicked.connect(lambda: _safe(self, self.level_section))
        v.addWidget(b)
        v.addWidget(QLabel("2) ตารางสายระดับ (กรอกผลต่างระดับเองก็ได้)"))
        self.v_tab = _table(["ถึงหมุด", "ระยะ (กม.)", "ทำไป (ม.)", "ทำกลับ (ม.)"], 6)
        self.v_tab.setMinimumHeight(220)
        for r, row in enumerate(self.V_LINE):
            for c, t in enumerate(row):
                self.v_tab.setItem(r, c, QTableWidgetItem(t))
        v.addWidget(self.v_tab)
        b = QPushButton("คำนวณและปรับแก้สายระดับ")
        b.clicked.connect(lambda: _safe(self, self.level_line))
        v.addWidget(b)
        self.v_out = _out()
        self.v_out.setMinimumHeight(260)
        v.addWidget(self.v_out)
        self._v_sent = 0

    @staticmethod
    def _section_text(name, s):
        return (f"ถึง {name}: ไป {s['forward']:+.4f} · กลับ {s['back']:+.4f} · ต่างกัน {s['diff_mm']:+.1f} มม. "
                f"(เกณฑ์ ±{s['allowance_mm']:.1f}) " + ("ผ่าน ✓" if s["passes"] else "ไม่ผ่าน ✗ ต้องรังวัดตอนนี้ใหม่")
                + f" · เฉลี่ย {s['mean']:+.4f} ม.")

    def level_section(self):
        cls = STD.RTSD_LEVEL[self.v_cls.currentData()]
        bs, fs, bs2, fs2 = ([float(t) for t in e.text().replace(",", " ").split()] for e in self.v_read)
        s = FB.level_section(FB.run(bs, fs), FB.run(bs2, fs2), self.v_km.value(), cls["section_mm"])
        if not self._v_sent:
            self.v_tab.clearContents()           # the example line
        r = self._v_sent
        if r >= self.v_tab.rowCount():
            self.v_tab.setRowCount(r + 1)
        name = self.v_name.text().strip() or f"หมุด {r + 1}"
        for c, t in enumerate((name, f"{s['km']:g}", f"{s['forward']:+.4f}", f"{s['back']:+.4f}")):
            self.v_tab.setItem(r, c, QTableWidgetItem(t))
        self._v_sent = r + 1
        self.v_out.setPlainText(self._section_text(name, s) + f"\nเพิ่มลงตารางแถวที่ {r + 1} แล้ว")

    def level_line(self):
        cls = STD.RTSD_LEVEL[self.v_cls.currentData()]
        rows = [(n, float(k_), float(a), float(b)) for n, k_, a, b in _cells(self.v_tab)]
        r = FB.level_line(self.v_start.value(), self.v_close.value(), rows, cls["section_mm"], cls["line_mm"])
        lines = [self._section_text(s["name"], s) for s in r["sections"]]
        lines.append(f"ระยะรวม {r['km']:g} กม. · ค่าระดับหมุดปิดที่วัดได้ {r['raw_close']:.4f} ม. · "
                     f"คลาดเคลื่อนบรรจบ {r['misclosure_mm']:+.1f} มม.")
        lines.append(f"เกณฑ์บรรจบ {cls['line_mm']:g}√{r['km']:g} = ±{r['allowance_mm']:.1f} มม. → "
                     + ("ผ่าน ✓" if r["passes"] else "ไม่ผ่าน ✗"))
        if not (r["passes"] and r["sections_pass"]):
            lines.append("⚠ เกินเกณฑ์: ค่าระดับด้านล่างใช้ดูเท่านั้น ต้องตรวจหรือรังวัดใหม่ก่อนนำไปใช้")
        lines.append(f"ค่าแก้ตามระยะ {r['corr_per_km']:+.5f} ม./กม.")
        lines += [f"  {s['name']}: ค่าแก้ {s['corr']:+.4f} → ค่าระดับ {s['rl']:.4f} ม." for s in r["sections"]]
        lines.append(f"ที่มา: {cls['source']}")
        self.v_out.setPlainText("\n".join(lines))

    # ---- three-wire and profile levelling books ------------------------------------------
    #: the owner's three-wire book (GEODETIC LEVELING, 3 มิ.ย. 65) and ตัวอย่างที่ 3.5 of วิศวกรรมสำรวจ มรภ.อุดรธานี
    B_WIRES = (("1.134", "1.000", "0.866", "1.314", "1.134", "0.956"), ("1.574", "1.491", "1.406", "1.478", "1.396", "1.314"),
               ("1.263", "1.156", "1.048", "1.350", "1.234", "1.120"), ("1.853", "1.713", "1.572", "1.932", "1.813", "1.696"),
               ("1.569", "1.448", "1.329", "1.323", "1.227", "1.131"))
    B_PROFILE = (("BM6", "2.868", "", ""), ("2+000", "", "2.06", ""), ("2+025", "", "1.63", ""), ("2+050", "", "1.62", ""),
                 ("2+075", "", "1.41", ""), ("2+100", "", "1.01", ""), ("TP15", "1.977", "", "0.982"),
                 ("2+125", "", "1.73", ""), ("2+150", "", "1.70", ""), ("2+175", "", "1.67", ""),
                 ("2+200", "", "1.60", ""), ("2+225", "", "1.31", ""), ("BM7", "", "", "0.540"))

    def _tab_level_book(self, w):
        v = QVBoxLayout(w)
        f = QFormLayout()
        self.b_mode = QComboBox()
        self.b_mode.addItem("ระดับ 3 สายใย", "wires")
        self.b_mode.addItem("ระดับตามยาว BS – IFS – FS (ค่าระดับแนวเล็ง HI)", "profile")
        self.b_start = _num(-1000, 9000, 4, 100.0, suffix=" ม.")
        self.b_close = _num(-1000, 9000, 4, 100.0, suffix=" ม.")
        self.b_km = _num(0.001, 1000, 3, 0.225, 0.1, " กม.")
        self.b_cls = QComboBox()
        for k_, c in STD.RTSD_LEVEL.items():
            self.b_cls.addItem(f"{c['name']} · {c['line_mm']:g}√K มม.", k_)
        self.b_cls.setCurrentIndex(self.b_cls.count() - 1)
        f.addRow("แบบการจด", self.b_mode)
        f.addRow("ค่าระดับหมุดเริ่ม", self.b_start)
        f.addRow("ค่าระดับหมุดปิด (วงรอบ: เท่าหมุดเริ่ม)", self.b_close)
        f.addRow("ระยะทาง K (3 สายใยคิดให้เอง)", self.b_km)
        f.addRow("เกณฑ์กรมแผนที่ทหาร", self.b_cls)
        v.addLayout(f)
        note = QLabel("ตัวเลขที่แสดงเป็นตัวอย่าง พิมพ์ทับได้")
        v.addWidget(note)
        self.b_tab = QTableWidget(0, 0)
        self.b_tab.setMinimumHeight(330)
        v.addWidget(self.b_tab)
        row = QHBoxLayout()
        for text, fn in (("คำนวณสมุดระดับ", self.level_book), ("เพิ่มแถว", self._level_book_row),
                         ("ล้างตาราง", self.b_tab.clearContents)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn: _safe(self, fn))
            row.addWidget(b)
        v.addLayout(row)
        self.b_out = _out()
        self.b_out.setMinimumHeight(260)
        v.addWidget(self.b_out)
        self.b_mode.currentIndexChanged.connect(self._level_book_form)
        self._level_book_form()

    def _level_book_row(self):
        self.b_tab.setRowCount(self.b_tab.rowCount() + 1)

    def _level_book_form(self, *_):
        wires = self.b_mode.currentData() == "wires"
        cols = (["BS บน", "BS กลาง", "BS ล่าง", "FS บน", "FS กลาง", "FS ล่าง"] if wires
                else ["จุด/สถานี", "BS ไม้หลัง", "IFS", "FS ไม้หน้า"])
        rows = self.B_WIRES if wires else self.B_PROFILE
        self.b_tab.clear()
        self.b_tab.setColumnCount(len(cols))
        self.b_tab.setRowCount(max(len(rows), 10))
        self.b_tab.setHorizontalHeaderLabels(cols)
        self.b_tab.horizontalHeader().setStretchLastSection(True)
        for r, row in enumerate(rows):
            for c, t in enumerate(row):
                self.b_tab.setItem(r, c, QTableWidgetItem(t))
        self.b_start.setValue(100.0 if wires else 270.273)
        self.b_close.setValue(100.0 if wires else 273.6)
        self.b_km.setEnabled(not wires)
        self.b_out.clear()

    def _level_book_rows(self):
        """Every row with something in it, blanks kept, so that a half-filled row is refused and not skipped."""
        t = self.b_tab
        rows = [[(t.item(r, c).text().strip() if t.item(r, c) else "") for c in range(t.columnCount())]
                for r in range(t.rowCount())]
        return [r for r in rows if any(r)]

    def level_book(self):
        cls = STD.RTSD_LEVEL[self.b_cls.currentData()]
        rows = self._level_book_rows()
        if self.b_mode.currentData() == "wires":
            for i, r in enumerate(rows, 1):
                if not all(r):
                    raise ValueError(f"ตั้งกล้องครั้งที่ {i}: กรอกค่าสายใยไม่ครบ 6 ค่า")
            r = FB.three_wire([[float(t) for t in row] for row in rows], self.b_start.value(), self.b_close.value(),
                              cls["line_mm"])
            lines = []
            for i, s in enumerate(r["setups"], 1):
                lines.append(f"ตั้งกล้อง {i}: BS {s['bs']:.4f} ({s['bs_dist']:.1f} ม., ต่าง {s['bs_diff_mm']:+.1f} มม.) · "
                             f"FS {s['fs']:.4f} ({s['fs_dist']:.1f} ม., ต่าง {s['fs_diff_mm']:+.1f} มม.) · "
                             f"ΔH {s['dh']:+.4f} · ค่าระดับปรับแก้ {s['rl']:.4f} ม.")
            lines.append(f"ระยะไม้หลัง {r['bs_m']:.1f} ม. · ไม้หน้า {r['fs_m']:.1f} ม. · รวม K = {r['km']:.4f} กม. · "
                         f"ΣΔH {r['dh']:+.4f} ม.")
            km, mis, allow, ok = r["km"], r["misclosure_mm"], r["allowance_mm"], r["passes"]
        else:
            num = [(r[0], *(float(t) if t else None for t in r[1:])) for r in rows]
            r = FB.profile(num, self.b_start.value())
            lines = [f"{s['name']}: ค่าระดับ {s['rl']:.3f} ม." + (f" · HI {s['hi']:.3f}" if s["hi"] is not None else "")
                     for s in r["rows"]]
            lines.append(f"ΣBS {r['sum_bs']:.3f} − ΣFS {r['sum_fs']:.3f} = {r['sum_bs'] - r['sum_fs']:+.3f} ม. "
                         "(ค่าระดับยังไม่ปรับแก้)")
            km = self.b_km.value()
            mis, allow = (r["close"] - self.b_close.value()) * 1000.0, cls["line_mm"] * km ** 0.5
            ok = abs(mis) <= allow + 1e-9
        lines.append(f"คลาดเคลื่อนบรรจบ {mis:+.1f} มม. · เกณฑ์ {cls['line_mm']:g}√{km:.3f} = ±{allow:.1f} มม. → "
                     + ("ผ่าน ✓" if ok else "ไม่ผ่าน ✗ ต้องตรวจหรือรังวัดใหม่"))
        self.b_out.setPlainText("\n".join(lines))

    # ---- total-station points onto the datum (ข้อ 64) ---------------------------------
    def _tab_points(self, w):
        v = QVBoxLayout(w)
        note = QLabel("วางข้อมูลจากกล้อง Total Station (CSV: ชื่อจุด, N, E, Z ทีละบรรทัด) แล้วระบุจุดที่เป็นหมุด BM "
                      "และค่าระดับ รทก. ของหมุด — โปรแกรมบวกผลต่าง (รทก. − Z ที่วัดได้) ให้ทุกจุด ตามขั้นตอนเขียน "
                      "CONTOUR ที่ส่งมา · ใช้ต่อในงานถนน/ผังบริเวณได้ทันที")
        note.setWordWrap(True)
        v.addWidget(note)
        from PySide6.QtWidgets import QPlainTextEdit, QLineEdit
        self.p_in = QPlainTextEdit("1,1000.000,2000.000,19.850\n2,1012.500,2003.200,19.420\n"
                                   "12,1020.000,2010.000,19.608")
        self.p_in.setMinimumHeight(120)
        v.addWidget(self.p_in)
        f = QFormLayout()
        self.p_bm = QLineEdit("12")
        self.p_rl = _num(-1000, 9000, 4, 101.261, suffix=" ม. รทก.")
        f.addRow("ชื่อจุดหมุด BM", self.p_bm)
        f.addRow("ค่าระดับหมุด BM", self.p_rl)
        v.addLayout(f)
        row = QHBoxLayout()
        b = QPushButton("ถ่ายระดับเข้า รทก.")
        b.clicked.connect(lambda: _safe(self, self.points))
        row.addWidget(b)
        b2 = QPushButton("บันทึก CSV…")
        b2.clicked.connect(lambda: _safe(self, self.save_points))
        row.addWidget(b2)
        v.addLayout(row)
        self.p_out = _out()
        v.addWidget(self.p_out)
        self.p_res = []

    def points(self):
        pts = S.parse_points(self.p_in.toPlainText())
        if not pts:
            raise ValueError("ยังไม่มีจุดสำรวจ (ชื่อจุด, N, E, Z)")
        r = S.link_to_bm(pts, self.p_bm.text(), self.p_rl.value())
        self.p_res = r["points"]
        lines = [f"ผลต่างระดับที่หมุด {self.p_bm.text()}: {self.p_rl.value():.4f} − "
                 f"{next(p[3] for p in pts if p[0] == self.p_bm.text().strip()):.4f} = {r['diff']:+.4f} ม.",
                 f"จุดทั้งหมด {len(pts)} จุด"]
        lines += [f"{n}: N {N:.3f}  E {E:.3f}  Z {Z:.4f} ม. รทก." for n, N, E, Z in self.p_res[:200]]
        self.p_out.setPlainText("\n".join(lines))

    def save_points(self):
        if not self.p_res:
            self.points()
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกจุดสำรวจ (รทก.)", "points_msl.csv", "CSV (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig") as fh:
                fh.write("ชื่อจุด,N,E,Z\n" + S.points_csv(self.p_res))

    # ---- GNSS heights ----------------------------------------------------------------
    def _tab_gnss(self, w):
        v = QVBoxLayout(w)
        note = QLabel("H (รทก.) = h (ความสูงเหนือทรงรีจาก GNSS) − N (ความสูงจีออยด์) · ค่า N ได้จากโปรแกรม TGM2017 "
                      "ของกรมแผนที่ทหาร: บันทึก INPUT.DAT → เปิดโปรแกรม TGM2017 → อ่าน OUTPUT.DAT กลับเข้าตาราง\n"
                      "ใส่ «H ที่ทราบ» ที่หมุดระดับ: หมุดแรกเป็นหมุดอ้างอิงของวิธีสัมพัทธ์ (ห่างไม่เกิน 10 กม.) "
                      "หมุดถัดไปใช้ตรวจสอบ · ตัวเลขในตารางเป็นตัวอย่าง")
        note.setWordWrap(True)
        v.addWidget(note)
        self.n_tab = _table(["หมุด", "ละติจูด", "ลองจิจูด", "h (ม.)", "N (ม.)", "H ที่ทราบ (ม.)"], 12)
        self.n_tab.setMinimumHeight(260)
        for r, vals in enumerate((("BM01", "13 05 47", "101 10 20", "32.115", "-28.500", "60.580"),
                                  ("GPS1", "13 07 10", "101 11 05", "35.420", "-28.460", ""),
                                  ("GPS2", "13 12 30", "101 12 00", "38.905", "-28.390", ""))):
            for c, t_ in enumerate(vals):
                self.n_tab.setItem(r, c, QTableWidgetItem(t_))
        v.addWidget(self.n_tab)
        row = QHBoxLayout()
        for text, fn in (("บันทึก INPUT.DAT…", self.gnss_save), ("อ่าน OUTPUT.DAT…", self.gnss_load),
                         ("คำนวณค่าระดับ รทก.", self.gnss)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn: _safe(self, fn))
            row.addWidget(b)
        v.addLayout(row)
        self.n_out = _out()
        self.n_out.setMinimumHeight(240)
        v.addWidget(self.n_out)

    def _gnss_rows(self, need):
        """The rows with a name as text; ``need`` = the columns a row must have filled."""
        out = []
        for r in range(self.n_tab.rowCount()):
            c = [(self.n_tab.item(r, k).text().strip() if self.n_tab.item(r, k) else "") for k in range(6)]
            if not any(c):
                continue
            miss = [self.n_tab.horizontalHeaderItem(k).text() for k in range(need) if not c[k]]
            if miss:
                raise ValueError(f"แถวที่ {r + 1} ยังไม่ได้กรอก {', '.join(miss)}")
            out.append(c)
        names = [c[0] for c in out]
        if len(set(names)) != len(names):
            raise ValueError("มีชื่อหมุดซ้ำกันในตาราง")
        if not out:
            raise ValueError("ยังไม่มีหมุดในตาราง")
        return out

    def gnss_save(self):
        from PySide6.QtWidgets import QFileDialog
        text = S.tgm_input([(c[0], S.parse_angle(c[1]), S.parse_angle(c[2])) for c in self._gnss_rows(3)])
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกไฟล์สำหรับโปรแกรม TGM2017", "INPUT.DAT", "DAT (*.DAT *.dat)")
        if path:
            with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
                fh.write(text)

    def gnss_load(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "อ่านค่า N จากโปรแกรม TGM2017", "OUTPUT.DAT", "DAT (*.DAT *.dat *.txt)")
        if path:
            with open(path, encoding="utf-8", errors="replace") as fh:
                self.gnss_fill(S.tgm_output(fh.read()))

    def gnss_fill(self, ns):
        """The N of each mark into the table, by its name; an N of the example must not stay beside a real one."""
        hit = 0
        for r in range(self.n_tab.rowCount()):
            it = self.n_tab.item(r, 0)
            if it is None or not it.text().strip():
                continue
            n = ns.get(it.text().strip())
            hit += n is not None
            self.n_tab.setItem(r, 4, QTableWidgetItem("" if n is None else f"{n:.4f}"))
        self.n_out.setPlainText(f"อ่านค่า N จากไฟล์ {len(ns)} หมุด · ใส่เข้าตาราง {hit} หมุด (หมุดที่ไม่มีในไฟล์เว้นว่างไว้)")

    def gnss(self):
        r = S.gnss_levels([(c[0], S.parse_angle(c[1]), S.parse_angle(c[2]), float(c[3]), float(c[4]),
                            float(c[5]) if c[5] else None) for c in self._gnss_rows(5)])
        lines = ["วิธีสัมบูรณ์  H = h − N"]
        lines += [f"   {p['name']}: {p['h']:.3f} − ({p['N']:.3f}) = {p['H_abs']:.3f} ม. รทก." for p in r["points"]]
        if r["ref"]:
            lines += ["", f"วิธีสัมพัทธ์ เทียบหมุด {r['ref']}  H₂ = H₁ + (h₂ − h₁) − (N₂ − N₁)",
                      f"   ค่าที่ทราบ − ค่าสัมบูรณ์ ที่หมุดอ้างอิง = {r['offset']:+.3f} ม."]
            for p in r["points"]:
                if p["name"] == r["ref"]:
                    continue
                t = f"   {p['name']}: {p['H_rel']:.3f} ม. รทก. · ห่าง {p['dist'] / 1000:.2f} กม."
                if p["far"]:
                    t += " · ⚠ เกิน 10 กม. ความถูกต้องลดลง"
                if p["check"] is not None:
                    t += f" · ต่างจากค่าที่ทราบ {p['check'] * 1000:+.0f} มม."
                lines.append(t)
        else:
            lines += ["", "ยังไม่มีหมุดที่ทราบค่า H — ใส่อย่างน้อย 1 หมุดเพื่อคำนวณแบบสัมพัทธ์"]
        lines += ["", "TGM2017 ถูกต้องราว 5–10 ซม. ในที่ราบ และราว 20 ซม. ในภูเขา (เอกสารวิชาการสำรวจจีออเดซึก) — "
                  "งานที่ต้องการละเอียดกว่านี้ให้เดินระดับด้วยกล้อง"]
        self.n_out.setPlainText("\n".join(lines))

    # ---- tables of results ---------------------------------------------------------------
    def _buttons(self, lay, *pairs):
        row = QHBoxLayout()
        for text, fn in pairs:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn: _safe(self, fn))
            row.addWidget(b)
        lay.addLayout(row)

    @staticmethod
    def _result_table(cols):
        t = _table(cols, 0)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setMinimumHeight(300)
        return t

    @staticmethod
    def _fill(t, rows):
        t.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                it = QTableWidgetItem(str(v))
                if j:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(i, j, it)
        t.resizeColumnsToContents()

    def _save_table(self, t, name):
        if not t.rowCount():
            raise ValueError("ยังไม่มีผลคำนวณให้บันทึก")
        import csv
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกตาราง", name, "CSV (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh)
                w.writerow([t.horizontalHeaderItem(c).text() for c in range(t.columnCount())])
                for r in range(t.rowCount()):
                    w.writerow([t.item(r, c).text() if t.item(r, c) else "" for c in range(t.columnCount())])

    # ---- horizontal curves -----------------------------------------------------------------
    def _tab_curve(self, w):
        v = QVBoxLayout(w)
        f = QFormLayout()
        v.addLayout(f)
        self.k_mode = QComboBox()
        for t_, k in (("โค้งเดี่ยว (Simple curve)", "one"),
                      ("สองโค้งต่อกัน — กำหนดโค้งที่ 1 โปรแกรมหารัศมีโค้งที่ 2", "fit"),
                      ("สองโค้งต่อกัน — รัศมีเท่ากัน โปรแกรมหารัศมีให้", "same"),
                      ("สองโค้ง — กำหนดรัศมีทั้งสอง (มีเส้นตรงคั่นได้)", "both"),
                      ("โค้งกลับ ระหว่างเส้นสัมผัสขนาน", "parallel")):
            self.k_mode.addItem(t_, k)
        self.k_pi = QLineEdit("10+800.50")
        self.k_d1, self.k_d2 = QLineEdit("69 30 00"), QLineEdit("36 30 00")
        self.k_s1, self.k_s2 = QComboBox(), QComboBox()
        for c in (self.k_s1, self.k_s2):
            c.addItem("เลี้ยวขวา (RT)", 1)
            c.addItem("เลี้ยวซ้าย (LT)", -1)
        self.k_given = QComboBox()
        for t_, k in (("รัศมี R (ม.)", "R"), ("องศาโค้ง D (องศา ต่อส่วนโค้ง 100 ม.)", "D"),
                      ("ระยะ E จาก P.I. ถึงกลางโค้ง (ม.)", "E"), ("ระยะสัมผัส T (ม.)", "T")):
            self.k_given.addItem(t_, k)
        self.k_given.setCurrentIndex(1)
        self.k_v1 = _num(0, 1e6, 4, 22.0)
        self.k_r2 = _num(0, 1e6, 3, 200.0, suffix=" ม.")
        self.k_dist = _num(0, 1e6, 3, 400.0, suffix=" ม.")
        self.k_p, self.k_len = _num(0, 1e5, 3, 10.0, suffix=" ม."), _num(0, 1e5, 3, 80.0, suffix=" ม.")
        self.k_step = _num(0.5, 1000, 2, 25.0, suffix=" ม.")
        self.k_ne = (QLineEdit(), QLineEdit(), QLineEdit())
        for e, t_ in zip(self.k_ne, ("N ของ P.I.", "E ของ P.I.", "อะซิมุทแนวเข้าโค้ง")):
            e.setPlaceholderText(t_)

        def pair(a, b):
            h = QHBoxLayout()
            h.addWidget(a)
            h.addWidget(b)
            q = QWidget()
            q.setLayout(h)
            h.setContentsMargins(0, 0, 0, 0)
            return q
        self.k_form = f
        f.addRow("รูปแบบ", self.k_mode)
        f.addRow("STA ของ P.I. (โค้งที่ 1)", self.k_pi)
        self.k_rows = {"d1": pair(self.k_d1, self.k_s1), "v1": pair(self.k_given, self.k_v1),
                       "d2": pair(self.k_d2, self.k_s2), "dist": self.k_dist, "r2": self.k_r2,
                       "p": self.k_p, "len": self.k_len}
        for k, t_ in (("d1", "มุมเห Δ (โค้งที่ 1)"), ("v1", "กำหนดโค้งด้วย"), ("d2", "มุมเห Δ โค้งที่ 2"),
                      ("dist", "ระยะระหว่าง P.I.1 – P.I.2"), ("r2", "รัศมีโค้งที่ 2"),
                      ("p", "ระยะห่างของเส้นขนาน p"), ("len", "ความยาว P.C.–P.T. ตามแนวขนาน d")):
            f.addRow(t_, self.k_rows[k])
        f.addRow("หมุดทุกระยะ", self.k_step)
        h = QHBoxLayout()
        for e in self.k_ne:
            h.addWidget(e)
        f.addRow("พิกัด (ถ้ามี)", h)
        self._buttons(v, ("คำนวณตารางวางโค้ง", self.curve),
                      ("บันทึก CSV…", lambda: self._save_table(self.k_tab, "curve_setout.csv")))
        self.k_out = _out()
        self.k_out.setMinimumHeight(170)
        v.addWidget(self.k_out)
        self.k_tab = self._result_table(["จุด", "STA", "ส่วนโค้ง a (ม.)", "มุมเห d/2", "มุมเหสะสม Σd/2",
                                         "คอร์ดจากหมุดก่อน (ม.)", "คอร์ดจาก P.C. (ม.)", "N", "E"])
        v.addWidget(self.k_tab)
        self.k_mode.currentIndexChanged.connect(self._curve_form)
        self._curve_form()

    def _curve_form(self, *_):
        show = {"one": ("d1", "v1"), "fit": ("d1", "v1", "d2", "dist"), "same": ("d1", "d2", "dist"),
                "both": ("d1", "v1", "d2", "dist", "r2"), "parallel": ("d1", "p", "len")}[self.k_mode.currentData()]
        for k, x in self.k_rows.items():
            self.k_form.setRowVisible(x, k in show)
        self.k_d1.setEnabled(self.k_mode.currentData() != "parallel")      # only the side is asked there

    def curve(self):
        mode, pi, step = self.k_mode.currentData(), SO.sta(self.k_pi.text()), self.k_step.value()
        side, s2 = self.k_s1.currentData(), self.k_s2.currentData()
        txt = [e.text().strip() for e in self.k_ne]
        if any(txt) and not all(txt):
            raise ValueError("พิกัด: กรอก N, E ของ P.I. และอะซิมุทให้ครบทั้งสามช่อง หรือเว้นว่างทั้งหมด")
        ne = (float(txt[0].replace(",", "")), float(txt[1].replace(",", ""))) if all(txt) else None
        az = S.parse_angle(txt[2]) if ne else None
        lines = []
        if mode == "parallel":
            p = SO.parallel_reverse(self.k_p.value(), self.k_len.value())
            r = SO.two_curves(pi, p["delta"], side, p["delta"], -side, p["dist"], step=step, pi_ne=ne, az=az)
        else:
            d1 = S.parse_angle(self.k_d1.text())
            R1 = SO.radius(self.k_v1.value(), self.k_given.currentData(), d1) if mode != "same" else None
            if mode == "one":
                r = {"kind": "โค้งเดี่ยว", "gap": 0, "curves": [SO.curve(
                    pi - R1 * math.tan(math.radians(d1) / 2), d1, R1, step, side, ne, az)]}
            else:
                r = SO.two_curves(pi, d1, side, S.parse_angle(self.k_d2.text()), s2, self.k_dist.value(), R1,
                                  self.k_r2.value() if mode == "both" else None, step, ne, az)
        lines.append(r["kind"] + (f" · เส้นตรงคั่นระหว่างโค้ง {r['gap']:.3f} ม." if r["gap"] > 5e-4 else ""))
        rows = []
        for i, c in enumerate(r["curves"], 1):
            name = f"โค้งที่ {i}: " if len(r["curves"]) > 1 else ""
            lines += [f"{name}Δ {S.dms(c['delta'])} {'RT' if c['side'] > 0 else 'LT'}  R {c['R']:.3f}  D {S.dms(c['D'])}",
                      f"   T {c['T']:.3f}  L {c['L']:.3f}  E {c['E']:.3f}  M {c['M']:.3f}  คอร์ดยาว {c['LC']:.3f} ม.",
                      f"   P.C. {SO.sta_text(c['pc'])}  P.T. {SO.sta_text(c['pt'])}  "
                      f"ตรวจ: Σd/2 ที่ P.T. = Δ/2 = {S.dms(c['delta'] / 2)}"]
            for n, s, a, d, t, ch, lc, N, E in c["rows"]:
                rows.append((f"{n}{i if n and len(r['curves']) > 1 else ''}", SO.sta_text(s), f"{a:.3f}", S.dms(d), S.dms(t),
                             f"{ch:.3f}", f"{lc:.3f}", "" if N is None else f"{N:.3f}", "" if E is None else f"{E:.3f}"))
        lines.append("ตั้งกล้องที่ P.C. ส่องไป P.I. ตั้ง 0° แล้วเปิดมุมเหสะสม วัดคอร์ดจากหมุดก่อน (เทป) หรือจาก P.C. (Total Station)"
                     + (" · โค้งที่ 2 ตั้งที่ P.C.2 ส่องไป P.I.2" if len(r["curves"]) > 1 else ""))
        self.k_out.setPlainText("\n".join(lines))
        self._fill(self.k_tab, rows)

    # ---- vertical curve, superelevation ----------------------------------------------------------
    def _tab_vertical(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>โค้งดิ่งสมมาตร</b> — y = (x/ℓ)²·e,  e = (g₂ − g₁)L/800"))
        f = QFormLayout()
        v.addLayout(f)
        self.v_pvi = QLineEdit("10+500")
        self.v_z = _num(-500, 9000, 3, 100.0, suffix=" ม.")
        self.v_g1, self.v_g2 = _num(-30, 30, 3, 1.0, suffix=" %"), _num(-30, 30, 3, -2.0, suffix=" %")
        self.v_L = _num(1, 1e5, 3, 200.0, suffix=" ม.")
        self.v_step = _num(0.5, 1000, 2, 25.0, suffix=" ม.")
        for t_, x in (("STA ของ P.V.I.", self.v_pvi), ("ระดับ P.V.I.", self.v_z), ("ลาดเข้า g₁", self.v_g1),
                      ("ลาดออก g₂", self.v_g2), ("ความยาวโค้ง L", self.v_L), ("ทุกระยะ", self.v_step)):
            f.addRow(t_, x)
        self._buttons(v, ("คำนวณโค้งดิ่ง", self.vertical),
                      ("บันทึก CSV…", lambda: self._save_table(self.v_tab, "vertical_curve.csv")))
        self.v_out = _out()
        self.v_out.setMinimumHeight(80)
        v.addWidget(self.v_out)
        self.v_tab = self._result_table(["จุด", "STA", "x (ม.)", "ระดับแนวลาด g₁ (ม.)", "y (ม.)", "ระดับบนโค้ง (ม.)"])
        v.addWidget(self.v_tab)
        v.addWidget(QLabel("<b>การยกโค้ง (Superelevation)</b> — ช่วงยกโค้ง 1 : S,  S = 75 + 1.5V  (ตามบทเรียน; "
                           "งานออกแบบถนนใช้แบบ ทถ-2-104)"))
        f = QFormLayout()
        v.addLayout(f)
        self.e_pc, self.e_pt = QLineEdit("10+077.498"), QLineEdit("10+358.828")
        self.e_side = QComboBox()
        self.e_side.addItem("เลี้ยวขวา (RT)", 1)
        self.e_side.addItem("เลี้ยวซ้าย (LT)", -1)
        self.e_V, self.e_R = _num(10, 150, 0, 80, suffix=" กม./ชม."), _num(1, 1e6, 3, 716.197, suffix=" ม.")
        self.e_w, self.e_c = _num(1, 60, 2, 6.0, suffix=" ม."), _num(0.1, 10, 2, 2.0, suffix=" %")
        self.e_e = _num(0, 12, 2, 0.0, suffix=" %")
        self.e_e.setSpecialValueText("คำนวณให้ (0.004V²/R ปัดขึ้น)")
        self.e_z = _num(-500, 9000, 3, 100.0, suffix=" ม.")
        for t_, x in (("STA P.C.", self.e_pc), ("STA P.T.", self.e_pt), ("ทิศโค้ง", self.e_side),
                      ("ความเร็วออกแบบ V", self.e_V), ("รัศมี R", self.e_R), ("ความกว้างผิวจราจร P", self.e_w),
                      ("ลาดหลังทาง", self.e_c), ("ยกโค้ง e", self.e_e), ("ระดับศูนย์กลางถนน (คงที่)", self.e_z)):
            f.addRow(t_, x)
        self._buttons(v, ("คำนวณการยกโค้ง", self.superelevation),
                      ("บันทึก CSV…", lambda: self._save_table(self.e_tab, "superelevation.csv")))
        self.e_out = _out()
        self.e_out.setMinimumHeight(110)
        v.addWidget(self.e_out)
        self.e_tab = self._result_table(["จุด", "STA", "ขอบซ้าย (ม.)", "ศูนย์กลาง (ม.)", "ขอบขวา (ม.)"])
        v.addWidget(self.e_tab)

    def vertical(self):
        r = SO.vertical(SO.sta(self.v_pvi.text()), self.v_z.value(), self.v_g1.value(), self.v_g2.value(),
                        self.v_L.value(), self.v_step.value())
        t = f"{'โค้งคว่ำ (Crest)' if r['crest'] else 'โค้งหงาย (Sag)'} · e {r['e']:+.3f} ม. · K = L/A = {r['K']:.2f}"
        t += f"\nP.V.C. {SO.sta_text(r['pvc'])}  P.V.T. {SO.sta_text(r['pvt'])}"
        if r["turn"]:
            t += f"\n{r['turn'][0]} STA {SO.sta_text(r['turn'][1])}  ระดับ {r['turn'][5]:.3f} ม."
        self.v_out.setPlainText(t)
        self._fill(self.v_tab, [(n, SO.sta_text(s), f"{x:.3f}", f"{g:.3f}", f"{y + 0.0:.3f}".replace("-0.000", "0.000"),
                                 f"{z:.3f}") for n, s, x, g, y, z in r["rows"]])

    def superelevation(self):
        r = SO.superelevation(SO.sta(self.e_pc.text()), SO.sta(self.e_pt.text()), self.e_side.currentData(),
                              self.e_V.value(), self.e_R.value(), self.e_w.value(), self.e_c.value() / 100,
                              self.e_e.value() / 100 or None, self.e_z.value())
        t = [f"S = {r['S']:.0f} (1 : {r['S']:.0f}, ช่วงลาดปกติ 1 : {2 * r['S']:.0f}) · 0.004V²/R = {r['need']:.4f} → ใช้ e {r['e']:.3f} ม./ม.",
             f"Tangent runout {r['runout']:.3f} ม. + Runoff {r['runoff']:.3f} ม. = Ls {r['Ls']:.3f} ม. (ครึ่งหนึ่งอยู่ก่อน P.C.)",
             "NC ลาดปกติ · HC ขอบนอกเสมอศูนย์กลาง · FC เอียงข้างเดียวเท่าลาดปกติ · FS ยกเต็มที่"]
        if r["e"] < r["need"] - 1e-9:
            t.append(f"⚠ e ที่กำหนดน้อยกว่า 0.004V²/R = {r['need']:.4f}")
        self.e_out.setPlainText("\n".join(t))
        self._fill(self.e_tab, [(n, SO.sta_text(s), f"{a:.3f}", f"{b:.3f}", f"{c:.3f}") for n, s, a, b, c in r["rows"]])

    # ---- setting-out, spot levels ---------------------------------------------------------------------
    def _tab_setout(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>วางผังจากพิกัด</b> — แถวแรก = จุดตั้งกล้อง แถวที่ 2 = ธงหลัง (ตั้ง 0°) แถวถัดไป = จุดที่จะวาง"))
        self.o_tab = _table(["จุด", "N", "E"], 14)
        for r, vals in enumerate((("A", "500", "100"), ("D", "500", "80"), ("6", "504", "96"), ("3", "507", "96"))):
            for c, t_ in enumerate(vals):
                self.o_tab.setItem(r, c, QTableWidgetItem(t_))
        v.addWidget(self.o_tab)
        self._buttons(v, ("คำนวณมุมและระยะวางผัง", self.setout),
                      ("บันทึก CSV…", lambda: self._save_table(self.o_res, "setout.csv")))
        self.o_out = QLabel()
        v.addWidget(self.o_out)
        self.o_res = self._result_table(["จุด", "มุมขวาจากธงหลัง", "ระยะราบ (ม.)", "อะซิมุท"])
        self.o_res.setMinimumHeight(170)
        v.addWidget(self.o_res)
        f = QFormLayout()
        self.o_bm, self.o_bs = _num(-500, 9000, 3, 0.0, suffix=" ม."), _num(0, 10, 3, 1.6, suffix=" ม.")
        self.o_want = _num(-500, 9000, 3, 0.5, suffix=" ม.")
        v.addWidget(QLabel("<b>ถ่ายระดับที่ต้องการลงหลัก</b>"))
        f.addRow("ระดับหมุด BM", self.o_bm)
        f.addRow("อ่านไม้ที่ BM (B.S.)", self.o_bs)
        f.addRow("ระดับที่ต้องการ", self.o_want)
        v.addLayout(f)
        self._buttons(v, ("หาค่าอ่านไม้ F.S.", self.staff))
        self.o_fs = QLabel()
        v.addWidget(self.o_fs)
        v.addWidget(QLabel("<b>ปริมาตรดินจากตารางจุดระดับ (Spot level)</b> — บรรทัดละแถว คั่นด้วยช่องว่าง ใส่ - ตรงที่ไม่มีจุด"))
        self.o_grid = QPlainTextEdit("3.16 3.23 3.40 3.35 -\n3.12 3.16 3.19 3.18 3.22\n3.11 3.24 3.17 3.14 3.16\n"
                                     "3.20 3.10 3.15 3.21 3.12")
        self.o_grid.setMinimumHeight(110)
        v.addWidget(self.o_grid)
        f = QFormLayout()
        self.o_dx, self.o_dy = _num(0.1, 1000, 3, 5.0, suffix=" ม."), _num(0.1, 1000, 3, 5.0, suffix=" ม.")
        self.o_z, self.o_price = _num(-500, 9000, 3, 0.0, suffix=" ม."), _num(0, 1e6, 2, 0.0, suffix=" บาท/ลบ.ม.")
        for t_, x in (("ระยะจุดตามแถว (แนวนอน)", self.o_dx), ("ระยะระหว่างแถว", self.o_dy),
                      ("ระดับที่ต้องการ", self.o_z), ("ราคาต่อ ลบ.ม. (ถ้ามี)", self.o_price)):
            f.addRow(t_, x)
        v.addLayout(f)
        self._buttons(v, ("คำนวณปริมาตรดิน", self.grid_volume))
        self.o_vol = _out()
        v.addWidget(self.o_vol)

    def setout(self):
        pts = [(n, float(a.replace(",", "")), float(b.replace(",", ""))) for n, a, b in _cells(self.o_tab)]
        if len(pts) < 3:
            raise ValueError("ต้องมีจุดตั้งกล้อง ธงหลัง และจุดที่จะวางอย่างน้อย 1 จุด")
        r = SO.polar(pts[0][1:], pts[1][1:], pts[2:])
        self.o_out.setText(f"ตั้งกล้องที่ {pts[0][0]} ส่อง {pts[1][0]} ตั้ง 0°00′00″ · ระยะตรวจ {r['back_dist']:.3f} ม. · "
                           f"อะซิมุท {S.dms(r['back_az'])}")
        self._fill(self.o_res, [(n, S.dms(q), f"{d:.3f}", S.dms(z)) for n, q, d, z in r["points"]])

    def staff(self):
        fs = SO.staff_reading(self.o_bm.value(), self.o_bs.value(), self.o_want.value())
        self.o_fs.setText(f"H.I. = {self.o_bm.value() + self.o_bs.value():.3f} ม. → เลื่อนไม้จนอ่านได้ F.S. = <b>{fs:.3f}</b> ม.")

    def grid_volume(self):
        r = SO.grid_volume(SO.parse_grid(self.o_grid.toPlainText()), self.o_dx.value(), self.o_dy.value(), self.o_z.value())
        t = [f"ตารางที่มีครบ 4 มุม {r['cells']} ช่อง · เนื้อที่ {r['area']:,.2f} ตร.ม.",
             "Σh₁ {:.3f} · Σh₂ {:.3f} · Σh₃ {:.3f} · Σh₄ {:.3f}   (h = ระดับดินเดิม − ระดับที่ต้องการ)".format(*r["sums"]),
             f"V = A/4 (Σh₁ + 2Σh₂ + 3Σh₃ + 4Σh₄) = {r['net']:+,.3f} ลบ.ม.",
             f"ดินขุด {r['cut']:,.3f} ลบ.ม. · ดินถม {r['fill']:,.3f} ลบ.ม. (ปริมาตรแน่น ยังไม่เผื่อการยุบตัว)"]
        if r["unused"]:
            t.append(f"⚠ มี {r['unused']} จุดไม่ได้ใช้ เพราะไม่อยู่ในช่องที่มีครบ 4 มุม")
        if self.o_price.value():
            t.append(f"ค่างาน (ขุด + ถม) = {(r['cut'] + r['fill']) * self.o_price.value():,.2f} บาท")
        self.o_vol.setPlainText("\n".join(t))

    # ---- the network --------------------------------------------------------------------------------
    def _tab_network(self, w):
        v = QVBoxLayout(w)
        note = QLabel("กรอกกิจกรรม ระยะเวลา และกิจกรรมก่อนหน้า (คั่นด้วย ,) — โปรแกรมหา ES EF LS LF ระยะลอยตัว และสายวิกฤต · "
                      "แผนงานจากใบ BOQ อยู่ที่ «แผนงานก่อสร้าง (CPM)» ในหน้าประมาณราคา")
        note.setWordWrap(True)
        v.addWidget(note)
        self.w_tab = _table(["กิจกรรม", "รายละเอียด", "เวลา (วัน)", "กิจกรรมก่อนหน้า"], 40)
        self.w_tab.setMinimumHeight(330)
        ex = (("A", "ฐานราก", 2, ""), ("B", "ก่ออิฐ", 4, "A"), ("C", "หลังคา", 1, "B"),
              ("D", "วงกบประตู หน้าต่าง", 1, "B"), ("E", "ท่อน้ำดี น้ำเสีย", 3, "B"), ("F", "ฉาบปูน", 1, "C, D"),
              ("G", "ติดบานประตู หน้าต่าง", 1, "F"), ("H", "ไฟฟ้า", 1, "F"), ("I", "งานตกแต่ง", 2, "E, G, H"),
              ("J", "ทำความสะอาด ส่งมอบงาน", 1, "I"))
        for r, vals in enumerate(ex):
            for c, t_ in enumerate(vals):
                self.w_tab.setItem(r, c, QTableWidgetItem(str(t_)))
        v.addWidget(self.w_tab)
        self._buttons(v, ("คำนวณข่ายงาน", self.network),
                      ("บันทึก CSV…", lambda: self._save_table(self.w_res, "cpm.csv")))
        self.w_out = _out()
        self.w_out.setMinimumHeight(90)
        v.addWidget(self.w_out)
        self.w_res = self._result_table(["กิจกรรม", "เวลา", "ES", "EF", "LS", "LF", "TF", "FF", "วิกฤต"])
        v.addWidget(self.w_res)
        from core.wanic_schedule_view import GanttWidget
        self.w_bar = GanttWidget()
        v.addWidget(self.w_bar)

    def network(self):
        rows = []
        for r in range(self.w_tab.rowCount()):
            c = [(self.w_tab.item(r, k).text().strip() if self.w_tab.item(r, k) else "") for k in range(4)]
            if not any(c):
                continue
            if not c[0] or not c[2]:
                raise ValueError(f"แถวที่ {r + 1}: ต้องกรอกชื่อกิจกรรมและเวลา")
            try:
                days = int(c[2])
            except ValueError:
                raise ValueError(f"แถวที่ {r + 1}: เวลาต้องเป็นจำนวนวันเต็ม") from None
            rows.append((c[0], c[1], days, [p.strip() for p in c[3].split(",") if p.strip() and p.strip() != "-"]))
        n = SO.network(rows)
        t = [f"ระยะเวลาโครงการ {n['days']} วัน"]
        t += [f"สายวิกฤต: {' → '.join(p)}" for p in n["paths"]]
        if len(n["paths"]) >= 20:
            t.append("(แสดง 20 สายแรก)")
        self.w_out.setPlainText("\n".join(t))
        self._fill(self.w_res, [(a["name"], a["days"], a["es"], a["ef"], a["ls"], a["lf"], a["tf"], a["ff"],
                                 "✓" if a["critical"] else "") for a in n["tasks"]])
        from core import wanic_schedule as SC
        tasks = [SC.Task(a["name"], f"{a['name']} {a['text']}".strip(), (), days=a["days"], es=a["es"], ef=a["ef"],
                         ls=a["ls"], lf=a["lf"]) for a in n["tasks"]]
        self.w_bar.set(SC.Plan(tasks, n["days"], 7, 0.0))

    # ---- area ----------------------------------------------------------------------
    def _tab_area(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("พิกัดหมุดเขตตามลำดับรอบแปลง (E, N เมตร)"))
        self.a_tab = _table(["หมุด", "E", "N"], 12)
        for r, (n, e, nn) in enumerate((("ก", "0", "0"), ("ข", "40", "0"), ("ค", "40", "40"), ("ง", "0", "40"))):
            for c, t_ in enumerate((n, e, nn)):
                self.a_tab.setItem(r, c, QTableWidgetItem(t_))
        v.addWidget(self.a_tab)
        b = QPushButton("คำนวณเนื้อที่ (ไร่ – งาน – ตารางวา)")
        b.clicked.connect(lambda: _safe(self, self.area))
        v.addWidget(b)
        self.a_out = _out()
        v.addWidget(self.a_out)

    def area(self):
        rows = _cells(self.a_tab)
        pts = [(float(e), float(n)) for _m, e, n in rows]
        m2 = S.area(pts)
        per = sum(((pts[i][0] - pts[i - 1][0]) ** 2 + (pts[i][1] - pts[i - 1][1]) ** 2) ** 0.5
                  for i in range(len(pts)))
        self.a_out.setPlainText(f"เนื้อที่ {m2:,.3f} ตร.ม. = {S.rai_text(m2)}\nความยาวรอบแปลง {per:,.3f} ม.\n"
                                "1 ไร่ = 4 งาน = 400 ตารางวา = 1,600 ตร.ม. · 1 ตารางวา = 4 ตร.ม.")

    # ---- geophysics ----------------------------------------------------------------
    def _tab_geophys(self, w):
        f = QFormLayout(w)
        f.addRow(QLabel("<b>ความโน้มถ่วง (gravity)</b>"))
        self.p_lat = QLineEdit("13 45 00")
        self.p_g = _num(9.7e5, 9.9e5, 3, 978300.0, suffix=" mGal")
        self.p_h = _num(-500, 9000, 3, 10.0, suffix=" ม.")
        self.p_rho = _num(1000, 4000, 0, 2670, suffix=" kg/m³")
        f.addRow("ละติจูด", self.p_lat)
        f.addRow("ค่าความโน้มถ่วงที่วัดได้", self.p_g)
        f.addRow("ความสูงสถานี", self.p_h)
        f.addRow("ความหนาแน่นหิน", self.p_rho)
        b = QPushButton("ค่าผิดปกติอิสระอากาศ / บูแกร์")
        b.clicked.connect(lambda: _safe(self, self.gravity))
        f.addRow(b)
        f.addRow(QLabel("<b>สภาพต้านทานไฟฟ้าปรากฏ (resistivity)</b>"))
        self.p_arr = QComboBox()
        for t_, k_ in (("เวนเนอร์ (Wenner)", "wenner"), ("ชลัมเบอร์เจอร์ (Schlumberger)", "schlumberger"),
                       ("ไดโพล–ไดโพล", "dipole")):
            self.p_arr.addItem(t_, k_)
        self.p_R = _num(0, 1e6, 4, 2.5, suffix=" Ω")
        self.p_a = _num(0.01, 1e4, 3, 10.0, suffix=" ม.")
        self.p_ab = _num(0.01, 1e4, 3, 50.0, suffix=" ม.")
        self.p_mn = _num(0.01, 1e4, 3, 2.0, suffix=" ม.")
        self.p_n = _num(1, 20, 0, 1)
        f.addRow("รูปแบบขั้วไฟฟ้า", self.p_arr)
        f.addRow("ค่าความต้านทาน R = ΔV/I", self.p_R)
        f.addRow("ระยะขั้ว a (เวนเนอร์ / ไดโพล)", self.p_a)
        f.addRow("AB/2 (ชลัมเบอร์เจอร์)", self.p_ab)
        f.addRow("MN/2 (ชลัมเบอร์เจอร์)", self.p_mn)
        f.addRow("n (ไดโพล)", self.p_n)
        b2 = QPushButton("คำนวณ ρa")
        b2.clicked.connect(lambda: _safe(self, self.resist))
        f.addRow(b2)
        f.addRow(QLabel("<b>คลื่นไหวสะเทือนหักเห 2 ชั้น (seismic refraction)</b>"))
        self.p_v1 = _num(100, 8000, 0, 500, suffix=" ม./วินาที")
        self.p_v2 = _num(100, 8000, 0, 2000, suffix=" ม./วินาที")
        self.p_ti = _num(0, 10, 4, 0.02, suffix=" วินาที")
        f.addRow("V1", self.p_v1)
        f.addRow("V2", self.p_v2)
        f.addRow("เวลาตัดแกน ti", self.p_ti)
        b3 = QPushButton("ความลึกชั้นที่ 2")
        b3.clicked.connect(lambda: _safe(self, self.refraction))
        f.addRow(b3)
        self.p_out = _out()
        f.addRow(self.p_out)

    def gravity(self):
        r = S.gravity_anomaly(self.p_g.value(), S.parse_angle(self.p_lat.text()), self.p_h.value(), self.p_rho.value())
        self.p_out.setPlainText(
            f"ความโน้มถ่วงปกติ GRS80 (Somigliana) {r['normal']:,.3f} mGal\n"
            f"แก้อิสระอากาศ +{S.FREE_AIR_MGAL_PER_M} mGal/ม. × h · ค่าผิดปกติอิสระอากาศ {r['free_air']:+,.3f} mGal\n"
            f"แก้บูแกร์ 2πGρh = {S.bouguer_slab(self.p_h.value(), self.p_rho.value()):.3f} mGal · "
            f"ค่าผิดปกติบูแกร์อย่างง่าย {r['bouguer']:+,.3f} mGal")

    def resist(self):
        k_ = self.p_arr.currentData()
        rho = S.apparent_resistivity(k_, self.p_R.value(), a=self.p_a.value(), ab2=self.p_ab.value(),
                                     mn2=self.p_mn.value(), n=int(self.p_n.value()))
        self.p_out.setPlainText(f"สภาพต้านทานไฟฟ้าปรากฏ ρa = {rho:,.3f} Ω·ม. ({self.p_arr.currentText()})")

    def refraction(self):
        z = S.refraction_depth(self.p_v1.value(), self.p_v2.value(), ti=self.p_ti.value())
        self.p_out.setPlainText(f"ความลึกถึงชั้นที่ 2: z = ti·V1·V2 / (2√(V2² − V1²)) = {z:.3f} ม.")

    # ---- standards and law ---------------------------------------------------------
    def _tab_law(self, w):
        v = QVBoxLayout(w)
        t = QTextBrowser()
        t.setOpenExternalLinks(True)
        t.setHtml(STD.html())
        t.setMinimumHeight(420)
        v.addWidget(t)


def setup(app) -> None:
    panel = SurveyPanel(app)
    from core import wanic_tabs
    dock = app.add_panel(TITLE, panel, icon=wanic_tabs.icon_key(TITLE), start_hidden=True)
    app.window._wanic_survey = panel

    def show():
        app.show_panel(dock)
        dock.raise_()

    app.add_menu_action("WANIC งานสำรวจ…", show,
                        tip="พิกัด UTM / Mercator ยีออเดซี วงรอบ ระดับ เนื้อที่ ธรณีฟิสิกส์ "
                            "มาตรฐานและกฎหมายการรังวัด")
