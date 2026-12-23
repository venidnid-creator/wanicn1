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
from core import wanic_adjust as AD
from core import wanic_mapping as MP
from core import wanic_setout as SO
from core import wanic_uav as UA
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


class _TraceView(QLabel):
    """The document's picture; a left click puts the next peg, a right click takes the last one back."""

    def __init__(self, dlg, pix):
        super().__init__()
        self.dlg = dlg
        self.pix = pix
        self.setPixmap(pix)
        self.setFixedSize(pix.size())

    def mousePressEvent(self, ev):
        p = ev.position() if hasattr(ev, "position") else ev.pos()
        if ev.button() == Qt.RightButton:
            if self.dlg.points:
                self.dlg.points.pop()
        else:
            k = self.dlg.k
            self.dlg.points.append((p.x() / k, p.y() / k))
        self.dlg.redraw()


class _TraceDialog:
    """Click the pegs on the deed's sketch in order round the parcel."""

    def __new__(cls, parent, path):
        from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        from core import wanic_landdoc as LD

        class D(QDialog):
            def __init__(self):
                super().__init__(parent)
                self.setWindowTitle("คลิกหมุดบนรูปเอกสารที่ดิน")
                self.points = []
                data, _w, _h = LD.image_of(path)
                src = QPixmap()
                src.loadFromData(data)
                self.k = min(1.0, 900.0 / max(src.width(), 1), 700.0 / max(src.height(), 1))
                self.src = src.scaled(int(src.width() * self.k), int(src.height() * self.k),
                                      Qt.KeepAspectRatio, Qt.SmoothTransformation)
                v = QVBoxLayout(self)
                v.addWidget(QLabel("คลิกซ้ายที่หมุดตามลำดับรอบแปลง (คลิกขวา = ลบหมุดล่าสุด) · ขนาดแปลงจะปรับให้ได้"
                                   "เนื้อที่ตามที่กรอกไว้ ถ้าไม่กรอกเนื้อที่ ใช้มาตราส่วนรูปและ DPI ด้านล่าง"))
                self.view = _TraceView(self, self.src)
                sc = QScrollArea()
                sc.setWidget(self.view)
                v.addWidget(sc, 1)
                f = QFormLayout()
                self.names = QLineEdit()
                self.names.setPlaceholderText("เลขหมุดตามลำดับที่คลิก เช่น 7455 5100 5243 … (เว้นว่าง = หมุด 1, 2, …)")
                f.addRow("เลขหมุด", self.names)
                self.scale = _num(0, 100000, 0, 0, 500, "")
                self.scale.setPrefix("1 : ")
                self.scale.setSpecialValueText("ไม่ใช้ (ใช้เนื้อที่ตามเอกสาร)")
                self.dpi = _num(0, 2400, 0, 0, 50, " dpi")
                self.dpi.setSpecialValueText("-")
                self.north = _num(-360, 360, 1, 0, 1, " °")
                f.addRow("มาตราส่วนรูปแปลง", self.scale)
                f.addRow("ความละเอียดภาพสแกน", self.dpi)
                f.addRow("ลูกศรทิศเหนือ (ตามเข็มจากด้านบนรูป)", self.north)
                v.addLayout(f)
                self.msg = QLabel("")
                v.addWidget(self.msg)
                bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
                bb.accepted.connect(self.accept)
                bb.rejected.connect(self.reject)
                v.addWidget(bb)
                self.redraw()

            def redraw(self):
                pm = self.src.copy()
                qp = QPainter(pm)
                qp.setPen(QPen(QColor(200, 0, 0), 2))
                q = [(x * self.k, y * self.k) for x, y in self.points]
                for i, (x, y) in enumerate(q):
                    qp.drawEllipse(int(x) - 5, int(y) - 5, 10, 10)
                    qp.drawText(int(x) + 7, int(y) - 7, str(i + 1))
                    if i:
                        qp.drawLine(int(q[i - 1][0]), int(q[i - 1][1]), int(x), int(y))
                if len(q) >= 3:
                    qp.drawLine(int(q[-1][0]), int(q[-1][1]), int(q[0][0]), int(q[0][1]))
                qp.end()
                self.view.setPixmap(pm)
                self.msg.setText(f"คลิกแล้ว {len(self.points)} หมุด")
        return D()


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
        for name, build in (("พิกัด / UTM", self._tab_coords), ("เอกสารที่ดิน → หมุด", self._tab_landdoc), ("แผนที่ / เส้นโครง", self._tab_map), ("ยีออเดซี", self._tab_geodesy),
                            ("สมุดสนาม", self._tab_fieldbook), ("วงรอบ", self._tab_traverse), ("ระดับ", self._tab_level), ("สมุดระดับ", self._tab_level_book),
                            ("สายระดับ ไป–กลับ", self._tab_level_line),
                            ("ความสูง GNSS → รทก.", self._tab_gnss),
                            ("จุดสำรวจ → รทก.", self._tab_points),
                            ("วางโค้งราบ", self._tab_curve), ("โค้งดิ่ง / ยกโค้ง", self._tab_vertical),
                            ("วางผัง / ปริมาตรดิน", self._tab_setout), ("ข่ายงาน CPM", self._tab_network),
                            ("ปรับแก้ลีสท์สแควร์", self._tab_adjust), ("โดรน / ภาพถ่าย", self._tab_uav),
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
            lines.append(f"แปลงเป็น {dst} — ค่าแปลง {S.shift_note(src, dst, code)}:")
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
        other = S.THAI_ZONES[1 - S.THAI_ZONES.index(z)]
        o = S.to_utm(la, lo, dat, zone=other)
        more = f"\nโซนข้างเคียง {other}N:  E {o['E']:,.3f}  N {o['N']:,.3f}"
        if dst != dat:
            la2, lo2, _h = S.shift(la, lo, 0.0, dat, dst, code)
            v = S.to_utm(la2, lo2, dst, zone=z)
            more = (f"\nแปลงเป็น {dst} — ค่าแปลง {S.shift_note(dat, dst, code)}:\n"
                    f"→ φ {S.dms(la2)} ({la2:.9f}°)  λ {S.dms(lo2)} ({lo2:.9f}°)\n"
                    f"UTM {dst} โซน {z}N:  E {v['E']:,.3f}  N {v['N']:,.3f}")
        self.c_out.setPlainText(f"{dat} โซน {z}N: E {self.c_E.value():,.3f}  N {self.c_N.value():,.3f}\n"
                                f"→ φ {S.dms(la)} ({la:.9f}°)  λ {S.dms(lo)} ({lo:.9f}°)\n"
                                f"ตัวคูณมาตราส่วน k {u['k']:.8f} · มุมบรรจบกริด γ {S.dms(u['convergence'])}" + more)

    # ---- maps, directions, projections --------------------------------------------------
    def _tab_map(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>พิกัดทหาร (MGRS) ระวางแผนที่ 1:50,000 (WGS84 ชุด L7018) และระวางที่ดิน 1:4,000 (Indian 1975)</b>"))
        f = QFormLayout()
        v.addLayout(f)
        self.m_ref = QLineEdit("47P PR 62000 21000")
        self.m_E, self.m_N = _num(0, 1e6, 3, 662000, suffix=" ม."), _num(0, 1e7, 3, 1521000, suffix=" ม.")
        self.m_zone = QComboBox()
        for z in S.THAI_ZONES:
            self.m_zone.addItem(f"โซน {z}", z)
        self.m_dat = QComboBox()
        self.m_dat.addItems(["WGS84", "Indian 1975"])
        self.m_land = QLineEdit("4936II9400")
        for t_, x in (("พิกัด MGRS", self.m_ref), ("หรือ E", self.m_E), ("N", self.m_N), ("โซน", self.m_zone),
                      ("พื้นหลักฐานของ E, N", self.m_dat), ("หรือเลขระวางที่ดิน 1:4,000", self.m_land)):
            f.addRow(t_, x)
        self._buttons(v, ("MGRS → UTM", self.from_mgrs), ("UTM → MGRS และเลขระวาง", self.to_mgrs),
                      ("เลขระวางที่ดิน → พิกัด", self.from_land))
        self.m_out = _out()
        self.m_out.setMinimumHeight(240)
        v.addWidget(self.m_out)
        v.addWidget(QLabel("<b>ทิศทาง</b> — อะซิมุท ภาคทิศ (แบริ่ง) และทิศเหนือจริง / กริด / แม่เหล็ก"))
        f = QFormLayout()
        v.addLayout(f)
        self.z_dir = QLineEdit("S 25 30 00 E")
        self.z_north = QComboBox()
        for t_, k in (("ทิศเหนือกริด", "grid"), ("ทิศเหนือจริง", "true"), ("ทิศเหนือแม่เหล็ก", "magnetic")):
            self.z_north.addItem(t_, k)
        self.z_conv, self.z_decl = QLineEdit("0"), QLineEdit("0")
        for t_, x in (("อะซิมุท หรือแบริ่ง (เช่น S 25 30 00 E)", self.z_dir), ("วัดจาก", self.z_north),
                      ("มุมบรรจบกริด γ (ตะวันออก + / ตะวันตก −)", self.z_conv),
                      ("มุมเยื้องแม่เหล็กจากทิศเหนือจริง (ตะวันออก + / ตะวันตก −)", self.z_decl)):
            f.addRow(t_, x)
        self._buttons(v, ("แปลงทิศทาง", self.directions))
        self.z_out = _out()
        self.z_out.setMinimumHeight(110)
        v.addWidget(self.z_out)
        v.addWidget(QLabel("<b>เส้นโครงแผนที่กำหนดเอง</b>"))
        f = self.j_form = QFormLayout()
        v.addLayout(f)
        self.j_kind = QComboBox()
        for t_, k in (("Transverse Mercator", "TM"), ("Mercator", "MERC"), ("Lambert conformal conic", "LCC")):
            self.j_kind.addItem(t_, k)
        self.j_a, self.j_f = _num(6e6, 7e6, 3, 6378137, suffix=" ม."), _num(100, 1000, 9, 298.257223563)
        self.j_ell = QComboBox()
        for n, e in S.ELLIPSOIDS.items():
            self.j_ell.addItem(n, (e.a, e.inv_f))
        self.j_ell.addItem("กำหนดเอง", None)
        self.j_ell.currentIndexChanged.connect(self._map_ell)
        self.j_lon0, self.j_lat0 = QLineEdit("98"), QLineEdit("15")
        self.j_lat1, self.j_lat2 = QLineEdit("12"), QLineEdit("14")
        self.j_k0 = _num(0.5, 2, 10, 1.0)
        self.j_x0, self.j_y0 = _num(-1e8, 1e8, 3, 0, suffix=" ม."), _num(-1e8, 1e8, 3, 0, suffix=" ม.")
        self.j_lat, self.j_lon = QLineEdit("14 40 02.56897"), QLineEdit("98 08 20.98563")
        self.j_x, self.j_y = _num(-1e8, 1e8, 3, 0, suffix=" ม."), _num(-1e8, 1e8, 3, 0, suffix=" ม.")
        for t_, x in (("เส้นโครง", self.j_kind), ("ทรงรี", self.j_ell), ("a", self.j_a), ("1/f", self.j_f),
                      ("เมริเดียนกลาง", self.j_lon0), ("ละติจูดจุดกำเนิด (Mercator: ละติจูดที่มาตราส่วนจริง)", self.j_lat0),
                      ("เส้นขนานมาตรฐาน 1", self.j_lat1), ("เส้นขนานมาตรฐาน 2 (เท่ากับ 1 = เส้นเดียว)", self.j_lat2),
                      ("ตัวคูณมาตราส่วน k₀", self.j_k0), ("ค่าเท็จ X₀", self.j_x0), ("ค่าเท็จ Y₀", self.j_y0),
                      ("ละติจูด", self.j_lat), ("ลองจิจูด", self.j_lon), ("x", self.j_x), ("y", self.j_y)):
            f.addRow(t_, x)
        self.j_kind.currentIndexChanged.connect(self._map_form)
        self._map_ell()
        self._map_form()
        self._buttons(v, ("ภูมิศาสตร์ → x, y", self.project), ("x, y → ภูมิศาสตร์", self.unproject))
        self.j_out = _out()
        self.j_out.setMinimumHeight(100)
        v.addWidget(self.j_out)

    def _map_form(self, *_):
        for x in (self.j_lat1, self.j_lat2):
            self.j_form.setRowVisible(x, self.j_kind.currentData() == "LCC")

    def _map_ell(self, *_):
        d = self.j_ell.currentData()
        for x, i in ((self.j_a, 0), (self.j_f, 1)):
            x.setEnabled(d is None)
            if d:
                x.setValue(d[i])

    def from_mgrs(self):
        r = MP.from_mgrs(self.m_ref.text())
        self.m_dat.setCurrentText("WGS84")
        la, lo = S.from_utm(r["E"], r["N"], r["zone"])
        if r["zone"] in S.THAI_ZONES:
            self.m_zone.setCurrentIndex(S.THAI_ZONES.index(r["zone"]))
            self.m_E.setValue(r["E"])
            self.m_N.setValue(r["N"])
        self.m_out.setPlainText(f"UTM WGS84 โซน {r['zone']}N:  E {r['E']:,.0f}  N {r['N']:,.0f}\n"
                                f"(มุมล่างซ้ายของจัตุรัสกว้าง {r['size']:,} ม.)\nφ {S.dms(la)}  λ {S.dms(lo)}")

    def to_mgrs(self):
        E, N, z, dat = self.m_E.value(), self.m_N.value(), self.m_zone.currentData(), self.m_dat.currentText()
        other = "Indian 1975" if dat == "WGS84" else "WGS84"
        la, lo, _h = S.shift(*S.from_utm(E, N, z, dat), 0, dat, other)
        o = S.to_utm(la, lo, other, z)
        ind = (E, N) if dat == "Indian 1975" else (o["E"], o["N"])
        if dat != "WGS84":
            E, N = o["E"], o["N"]
        k = MP.land_sheet(*ind, z)
        self.m_land.setText(k["no"])
        t = [f"WGS84 โซน {z}N:  E {E:,.3f}  N {N:,.3f}", f"Indian 1975 โซน {z}N:  E {ind[0]:,.3f}  N {ind[1]:,.3f}",
             f"ระวางที่ดิน 1:4,000:  {k['no']}  (Indian 1975  E {k['E']:,.0f}–{k['E'] + 2000:,.0f}  "
             f"N {k['N']:,.0f}–{k['N'] + 2000:,.0f}, 2,500 ไร่)",
             f"MGRS ละเอียด 1 ม.:  {MP.mgrs(E, N, z)}", f"MGRS ละเอียด 100 ม.:  {MP.mgrs(E, N, z, 3)}"]
        la, lo = S.from_utm(E, N, z)
        s = MP.sheet(la, lo)
        t.append(f"ระวาง 1:50,000 ชุด L7018 หมายเลข {s['no']}")
        for n, a, b in s["corners"]:
            u = S.to_utm(a, b, zone=z)
            t.append(f"   {n}: φ {S.dms(a)}  λ {S.dms(b)}   E {u['E']:,.3f}  N {u['N']:,.3f}")
        self.m_out.setPlainText("\n".join(t))

    def from_land(self):
        r = MP.from_land_sheet(self.m_land.text())
        self.m_zone.setCurrentIndex(S.THAI_ZONES.index(r["zone"]))
        self.m_dat.setCurrentText("Indian 1975")
        self.m_E.setValue(r["E"] + 1000)
        self.m_N.setValue(r["N"] + 1000)
        t = [f"ระวางที่ดิน {r['no']} มาตราส่วน 1:4,000 โซน {r['zone']}N — กว้างยาว 2 กม. (2,500 ไร่)"]
        for n, e, q in (("ซ้ายล่าง", 0, 0), ("ขวาล่าง", 2000, 0), ("ซ้ายบน", 0, 2000), ("ขวาบน", 2000, 2000)):
            a = S.from_utm(r["E"] + e, r["N"] + q, r["zone"], "Indian 1975")
            la, lo, _h = S.shift(*a, 0, "Indian 1975", "WGS84")
            u = S.to_utm(la, lo, zone=r["zone"])
            t.append(f"   {n}: Indian 1975 E {r['E'] + e:,.0f} N {r['N'] + q:,.0f} · WGS84 E {u['E']:,.3f} N {u['N']:,.3f}")
        self.m_out.setPlainText("\n".join(t + ["ช่อง E, N ใส่จุดกลางระวางให้แล้ว"]))

    def directions(self):
        def signed(e):
            t = e.text().strip()
            return S.parse_angle(t) if t else 0.0
        az = MP.parse_direction(self.z_dir.text())
        d = MP.directions(az, self.z_north.currentData(), signed(self.z_conv), signed(self.z_decl))
        t = [f"อะซิมุท {S.dms(az)} = แบริ่ง {MP.bearing(az)} = {az * 6400 / 360:.2f} มิลเลียม = {az / 0.9:.4f} เกรด",
             f"อะซิมุทกลับ {S.dms((az + 180) % 360)} = แบริ่ง {MP.bearing(az + 180)}"]
        t += [f"จาก{n}: {S.dms(d[k])}" for n, k in (("ทิศเหนือจริง", "true"), ("ทิศเหนือกริด", "grid"),
                                                     ("ทิศเหนือแม่เหล็ก", "magnetic"))]
        self.z_out.setPlainText("\n".join(t))

    def _projection(self):
        a = S.parse_angle
        return MP.Projection(self.j_kind.currentData(), S.Ellipsoid("", self.j_a.value(), self.j_f.value()),
                             a(self.j_lon0.text()), a(self.j_lat0.text()), self.j_k0.value(), self.j_x0.value(),
                             self.j_y0.value(), a(self.j_lat1.text()), a(self.j_lat2.text()))

    def project(self):
        x, y, k, g = self._projection().forward(S.parse_angle(self.j_lat.text()), S.parse_angle(self.j_lon.text()))
        self.j_x.setValue(x)
        self.j_y.setValue(y)
        self.j_out.setPlainText(f"x {x:,.3f}  y {y:,.3f} ม.\nตัวคูณมาตราส่วน k {k:.8f} · มุมบรรจบกริด γ {S.dms(g)}")

    def unproject(self):
        p = self._projection()
        la, lo = p.inverse(self.j_x.value(), self.j_y.value())
        k = p.forward(la, lo)[2]
        self.j_out.setPlainText(f"φ {S.dms(la)} ({la:.9f}°)  λ {S.dms(lo)} ({lo:.9f}°)\nตัวคูณมาตราส่วน k {k:.8f}")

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
                      ("บันทึก CSV…", lambda: self._save_table(self.vc_tab, "vertical_curve.csv")))
        self.vc_out = _out()
        self.vc_out.setMinimumHeight(80)
        v.addWidget(self.vc_out)
        self.vc_tab = self._result_table(["จุด", "STA", "x (ม.)", "ระดับแนวลาด g₁ (ม.)", "y (ม.)", "ระดับบนโค้ง (ม.)"])
        v.addWidget(self.vc_tab)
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
        self.vc_out.setPlainText(t)
        self._fill(self.vc_tab, [(n, SO.sta_text(s), f"{x:.3f}", f"{g:.3f}", f"{y + 0.0:.3f}".replace("-0.000", "0.000"),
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
        g = QFormLayout()
        self.o_ground = QComboBox()
        self.o_ground.addItem("พิกัดสมมติ / พื้นดิน — ไม่ทอนระยะ", None)
        for z in S.THAI_ZONES:
            self.o_ground.addItem(f"พิกัด UTM โซน {z} — ทอนเป็นระยะพื้นดิน", z)
        self.o_h = _num(-500, 9000, 2, 0.0, suffix=" ม.")
        g.addRow("ชนิดพิกัด", self.o_ground)
        g.addRow("ความสูงเฉลี่ยของพื้นที่ (ใช้เมื่อเป็น UTM)", self.o_h)
        v.addLayout(g)
        self._buttons(v, ("คำนวณมุมและระยะวางผัง", self.setout),
                      ("บันทึก CSV…", lambda: self._save_table(self.o_res, "setout.csv")))
        self.o_out = QLabel()
        v.addWidget(self.o_out)
        self.o_res = self._result_table(["จุด", "มุมขวาจากธงหลัง", "ระยะกริด (ม.)", "ระยะพื้นดินที่ต้องวัด (ม.)", "อะซิมุท"])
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
        v.addWidget(QLabel("<b>ปริมาตรจากเนื้อที่ในเส้นชั้นความสูง</b> (อ่างเก็บน้ำ เขื่อน กองดิน) — วิธีพื้นที่ปลาย"))
        f = QFormLayout()
        self.o_areas = QLineEdit("4300 6800 9500 10900")
        self.o_ci = _num(0.01, 1000, 2, 10.0, suffix=" ม.")
        f.addRow("เนื้อที่แต่ละเส้น เรียงตามระดับ (ตร.ม.)", self.o_areas)
        f.addRow("ช่วงชั้นความสูง", self.o_ci)
        v.addLayout(f)
        self._buttons(v, ("คำนวณปริมาตร", self.contour_volume))
        self.o_cv = QLabel()
        v.addWidget(self.o_cv)
        v.addWidget(QLabel("<b>การทำระดับสอบกลับ</b> (ข้ามหุบเขา แม่น้ำ) — ใส่ค่าอ่านไม้หลายค่าได้ คั่นด้วยช่องว่าง โปรแกรมเฉลี่ยให้"))
        f = QFormLayout()
        self.o_rec = [QLineEdit(t_) for t_ in ("1.245", "1.723 1.724 1.723 1.725 1.724",
                                               "1.248 1.249 1.247 1.247 1.248", "1.726")]
        for t_, x in zip(("ตั้งกล้องฝั่ง A: ไม้ A", "ตั้งกล้องฝั่ง A: ไม้ B", "ตั้งกล้องฝั่ง B: ไม้ A",
                          "ตั้งกล้องฝั่ง B: ไม้ B"), self.o_rec):
            f.addRow(t_, x)
        v.addLayout(f)
        self._buttons(v, ("คำนวณระดับสอบกลับ", self.reciprocal))
        self.o_rc = QLabel()
        v.addWidget(self.o_rc)

    def setout(self):
        pts = [(n, float(a.replace(",", "")), float(b.replace(",", ""))) for n, a, b in _cells(self.o_tab)]
        if len(pts) < 3:
            raise ValueError("ต้องมีจุดตั้งกล้อง ธงหลัง และจุดที่จะวางอย่างน้อย 1 จุด")
        r = SO.polar(pts[0][1:], pts[1][1:], pts[2:])
        cf, note = 1.0, ""
        if self.o_ground.currentData():
            la, lo = S.from_utm(pts[0][2], pts[0][1], self.o_ground.currentData())
            if not (5 <= la <= 21 and 97 <= lo <= 106):
                raise ValueError("จุดตั้งกล้องไม่อยู่ในประเทศไทย — ตรวจลำดับ N, E และโซน")
            k = S.to_utm(la, lo, zone=self.o_ground.currentData())["k"]
            R = S.mean_radius(la, S.WGS84)
            cf = k * R / (R + self.o_h.value())
            note = f"<br>ตัวคูณรวม {cf:.8f} (k {k:.8f} × ความสูง {cf / k:.8f}) · ระยะพื้นดิน = ระยะกริด ÷ ตัวคูณรวม"
        self.o_out.setText(f"ตั้งกล้องที่ {pts[0][0]} ส่อง {pts[1][0]} ตั้ง 0°00′00″ · ระยะตรวจ {r['back_dist']:.3f} ม. · "
                           f"อะซิมุท {S.dms(r['back_az'])}" + note)
        self._fill(self.o_res, [(n, S.dms(q), f"{d:.3f}", f"{d / cf:.3f}", S.dms(z)) for n, q, d, z in r["points"]])

    @staticmethod
    def _numbers(e):
        return [float(t_) for t_ in e.text().split()]

    def contour_volume(self):
        a = self._numbers(self.o_areas)
        self.o_cv.setText(f"V = d/2 (A₁ + Aₙ + 2ΣA) = <b>{SO.end_areas(a, self.o_ci.value()):,.2f}</b> ลบ.ม.")

    def reciprocal(self):
        r = SO.reciprocal(*[self._numbers(e) for e in self.o_rec])
        w = "สูงกว่า" if r["dh"] > 0 else "ต่ำกว่า"
        self.o_rc.setText("ค่าเฉลี่ย {:.4f}, {:.4f} · {:.4f}, {:.4f}".format(*r["means"])
                          + f"<br>ต่างระดับปรากฏ {r['d1']:+.4f} และ {r['d2']:+.4f} → ต่างระดับจริง A→B <b>{r['dh']:+.4f}</b> ม. "
                          f"(B {w} A {abs(r['dh']):.4f} ม.) · คลาดเคลื่อนของแนวเล็ง {r['error'] * 1000:+.1f} มม.")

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
    # ---- drone survey -------------------------------------------------------------------
    @staticmethod
    def _cells(t):
        """The rows that have anything in them: (row number, texts)."""
        for r in range(t.rowCount()):
            c = [(t.item(r, k).text().strip() if t.item(r, k) else "") for k in range(t.columnCount())]
            if any(c):
                yield r + 1, c

    @staticmethod
    def _put(t, rows):
        for r, vals in enumerate(rows):
            for c, x in enumerate(vals):
                t.setItem(r, c, QTableWidgetItem(str(x)))

    @staticmethod
    def _floats(r, c):
        try:
            v = [float(x.replace(",", "")) for x in c]
        except ValueError:
            raise ValueError(f"แถวที่ {r}: ต้องกรอกตัวเลขให้ครบทุกช่อง") from None
        if not all(map(math.isfinite, v)):
            raise ValueError(f"แถวที่ {r}: ตัวเลขไม่ถูกต้อง")
        return v

    def _tab_uav(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>วางแผนบินถ่ายภาพ</b> — ตาม วสท. 012033-19 และมาตรฐานกรมโยธาธิการและผังเมือง"))
        f = QFormLayout()
        v.addLayout(f)
        self.u_grade = QComboBox()
        for k, g in UA.GRADES.items():
            self.u_grade.addItem(g[0], k)
        self.u_grade.setCurrentIndex(1)
        self.u_f, self.u_sw, self.u_sh = (_num(0.1, 1000, 3, x, suffix=" มม.") for x in (16, 23.6, 15.6))
        self.u_iw, self.u_ih = (_num(1, 100000, 0, x, suffix=" พิกเซล") for x in (6000, 4000))
        self.u_ah, self.u_av = (_num(0.1, 10000, 1, x, suffix=" ซม.") for x in (10, 20))
        self.u_h = _num(1, 10000, 2, 90, suffix=" ม.")
        self.u_L, self.u_B = (_num(1, 1e6, 1, x, suffix=" ม.") for x in (600, 400))
        self.u_ov, self.u_sd = (_num(0, 99, 0, x, suffix=" %") for x in (80, 70))
        self.u_v = _num(0.1, 200, 1, 8, suffix=" ม./วินาที")
        self.u_bat = _num(1, 600, 0, 20, suffix=" นาที")
        for t_, x in (("ประเภทกล้อง", self.u_grade), ("ทางยาวโฟกัส f (ค่าจริง)", self.u_f), ("เซนเซอร์ กว้าง", self.u_sw),
                      ("เซนเซอร์ สูง", self.u_sh), ("ภาพ กว้าง", self.u_iw), ("ภาพ สูง", self.u_ih),
                      ("ความถูกต้องทางราบที่ต้องการ (95 %)", self.u_ah), ("ความถูกต้องทางดิ่งที่ต้องการ (95 %)", self.u_av)):
            f.addRow(t_, x)
        self._buttons(v, ("หาความสูงบินจากความถูกต้องที่ต้องการ", self.uav_gsd))
        f = QFormLayout()
        v.addLayout(f)
        for t_, x in (("ความสูงบินเหนือพื้นดิน H", self.u_h), ("ความยาวพื้นที่ (ตามแนวบิน)", self.u_L),
                      ("ความกว้างพื้นที่", self.u_B), ("ส่วนซ้อน", self.u_ov), ("ส่วนเกย", self.u_sd),
                      ("ความเร็วบิน", self.u_v), ("เวลาบินต่อแบตเตอรี่", self.u_bat)):
            f.addRow(t_, x)
        self._buttons(v, ("คำนวณแผนการบิน", self.uav_plan))
        self.u_out = _out()
        self.u_out.setMinimumHeight(240)
        v.addWidget(self.u_out)
        v.addWidget(QLabel("<b>ตรวจความถูกต้องของแผนที่ด้วยจุดตรวจสอบ</b> — จุดที่ไม่ได้ใช้ในการประมวลผล (ควรมีอย่างน้อย 20 จุด)"))
        self.u_tab = _table(["จุด", "N แผนที่", "E แผนที่", "Z แผนที่", "N สำรวจ", "E สำรวจ", "Z สำรวจ"], 40)
        self.u_tab.setMinimumHeight(210)
        self._put(self.u_tab, (("CP1", 1000.021, 2000.018, 50.04, 1000, 2000, 50), ("CP2", 1099.976, 2050.025, 51.17, 1100, 2050, 51.2),
                               ("CP3", 1200.015, 1999.982, 49.95, 1200, 2000, 49.9)))
        v.addWidget(self.u_tab)
        f = QFormLayout()
        self.u_scale = _num(1, 1e6, 0, 1000)
        self.u_ci = _num(0.01, 1000, 2, 1.0, suffix=" ม.")
        f.addRow("มาตราส่วนแผนที่ 1 :", self.u_scale)
        f.addRow("ช่วงชั้นความสูง", self.u_ci)
        v.addLayout(f)
        self._buttons(v, ("คำนวณความถูกต้อง", self.uav_check))
        self.u_acc = _out()
        self.u_acc.setMinimumHeight(190)
        v.addWidget(self.u_acc)

    def uav_gsd(self):
        g = UA.gsd_for(self.u_ah.value(), self.u_av.value(), self.u_grade.currentData())
        h = UA.height(g, self.u_f.value(), self.u_sw.value(), self.u_iw.value())
        self.u_h.setValue(h)
        self.u_out.setPlainText(f"GSD ไม่เกิน {g:.2f} ซม./พิกเซล → บินสูงไม่เกิน {h:,.1f} ม."
                                + (f"\nเพดานบินทั่วไป {UA.CEILING:g} ม. — ถ้าไม่ได้ขออนุญาต ให้ใส่ H = {UA.CEILING:g} ม."
                                   if h > UA.CEILING else ""))

    def uav_plan(self):
        r = UA.plan(f=self.u_f.value(), sw=self.u_sw.value(), sh=self.u_sh.value(), iw=self.u_iw.value(), ih=self.u_ih.value(),
                    h=self.u_h.value(), length=self.u_L.value(), width=self.u_B.value(), overlap=self.u_ov.value(),
                    sidelap=self.u_sd.value(), speed=self.u_v.value(), grade=self.u_grade.currentData(), battery=self.u_bat.value())
        t = [f"GSD {r['gsd']:.2f} ซม./พิกเซล · ภาพหนึ่งใบคลุม {r['across']:.1f} × {r['along']:.1f} ม.",
             f"ระยะระหว่างภาพ {r['base']:.1f} ม. (ถ่ายทุก {r['interval']:.1f} วินาที) · ระยะระหว่างแนวบิน {r['spacing']:.1f} ม.",
             f"แนวบิน {r['strips']} แนว × {r['per_strip']} ภาพ = {r['photos']:,} ภาพ (รวมเผื่อหัวท้ายแนวละ 2 ภาพ)",
             f"ระยะบิน {r['distance'] / 1000:.2f} กม. ≈ {r['minutes']:.0f} นาที · {r['flights']} เที่ยวบิน (ไม่รวมขึ้น–ลง)",
             f"ความเร็วชัตเตอร์ให้ภาพเลื่อนไม่เกิน 1 พิกเซล: เร็วกว่า 1/{math.ceil(1 / r['shutter'])} วินาที",
             f"ความถูกต้องที่คาดได้ (95 %): ทางราบ {r['acc_h']:.1f} ซม. · ทางดิ่ง {r['acc_v']:.1f} ซม.",
             f"จุดควบคุมภาคพื้นดิน อย่างน้อย {r['gcp']} จุด ห่างกันไม่เกิน {r['gcp_gap']:,} ม. "
             f"รังวัดให้ถูกต้อง {r['gcp_acc_h']:.1f} ซม. (ราบ) {r['gcp_acc_v']:.1f} ซม. (ดิ่ง)",
             f"เป้าจุดควบคุม กว้างไม่น้อยกว่า {r['target'][0]:.0f} ซม. (วสท. 15 GSD) หรือ {r['target'][1]:.0f} ซม. (กรมโยธาฯ 25 GSD)"]
        t += [f"⚠ {x}" for x in r["warn"]]
        self.u_out.setPlainText("\n".join(t))

    def uav_check(self):
        rows = [(c[0] or str(r), *self._floats(r, c[1:])) for r, c in self._cells(self.u_tab)]
        r = UA.accuracy(rows)
        sc, ci = self.u_scale.value(), self.u_ci.value()

        def cls(x, limit):
            k = UA.map_class(x, limit)
            return f"ชั้น {k}" if k else "ไม่ผ่านชั้น 3"
        t = [f"{n}: ΔN {a:+.3f}  ΔE {b:+.3f}  ΔZ {c:+.3f} ม." for n, a, b, c in r["rows"]]
        t += [f"ค่าเฉลี่ย ΔN {r['mean'][0]:+.3f}  ΔE {r['mean'][1]:+.3f}  ΔZ {r['mean'][2]:+.3f} ม.",
              f"RMSE N {r['rmse_n']:.3f} · E {r['rmse_e']:.3f} · ราบรวม {r['rmse_r']:.3f} · ดิ่ง {r['rmse_z']:.3f} ม.",
              f"ความถูกต้องที่ความเชื่อมั่น 95 %: ทางราบ {r['h95']:.3f} ม. · ทางดิ่ง {r['v95']:.3f} ม.",
              f"แผนที่ 1:{sc:,.0f} ทางราบ: {cls(max(r['rmse_n'], r['rmse_e']), sc * 0.00025)} (ชั้น 1 ≤ {sc * 0.00025:.3f} ม.)",
              f"ช่วงชั้นความสูง {ci:g} ม. ทางดิ่ง: {cls(r['rmse_z'], ci / 3)} (ชั้น 1 ≤ {ci / 3:.3f} ม.) · "
              f"จุดระดับบนแบบจำลอง: {cls(r['rmse_z'], ci / 6)} (ชั้น 1 ≤ {ci / 6:.3f} ม.)"]
        if r["n"] < 20:
            t.append(f"⚠ มีจุดตรวจสอบ {r['n']} จุด — มาตรฐานให้ใช้อย่างน้อย 20 จุด")
        if not r["ratio_ok"]:
            t.append("⚠ RMSE ของ N และ E ต่างกันมาก ค่าความถูกต้องทางราบ 95 % เป็นค่าประมาณ")
        self.u_acc.setPlainText("\n".join(t))

    # ---- least squares ------------------------------------------------------------------
    def _tab_adjust(self, w):
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<b>ปรับแก้โครงข่ายระดับ</b> — น้ำหนัก = 1/ระยะ · ใช้ได้หลายวงรอบและหลายหมุดหลักฐานพร้อมกัน"))
        self.ls_fix = _table(["หมุดที่ทราบค่า", "ระดับ (ม.)"], 6)
        self._put(self.ls_fix, (("A", 100),))
        self.ls_fix.setMaximumHeight(170)
        v.addWidget(self.ls_fix)
        self.ls_tab = _table(["จากหมุด", "ถึงหมุด", "ต่างระดับ (ม.)", "ระยะ (กม.)"], 100)
        self.ls_tab.setMinimumHeight(220)
        self._put(self.ls_tab, (("A", "B", 10.60, 1.0), ("B", "C", 5.42, 0.7), ("C", "D", -8.47, 0.8), ("D", "A", -7.31, 0.5)))
        v.addWidget(self.ls_tab)
        self.ls_hts = self._result_table(["หมุด", "ระดับปรับแก้ (ม.)", "σ (มม.)"])
        self._buttons(v, ("ปรับแก้โครงข่าย", self.adjust),
                      ("บันทึก CSV…", lambda: self._save_table(self.ls_hts, "ระดับปรับแก้.csv")))
        self.ls_out = _out()
        v.addWidget(self.ls_out)
        self.ls_hts.setMinimumHeight(190)
        v.addWidget(self.ls_hts)
        self.ls_res = self._result_table(["สาย", "ต่างระดับ (ม.)", "ค่าแก้ (มม.)", "ปรับแก้แล้ว (ม.)", "ค่าแก้มาตรฐาน"])
        self.ls_res.setMinimumHeight(190)
        v.addWidget(self.ls_res)
        v.addWidget(QLabel("<b>ค่าวัดซ้ำ</b> — คั่นด้วยช่องว่าง"))
        self.ls_vals = QLineEdit("99.98 99.99 100.00 100.01 100.02")
        v.addWidget(self.ls_vals)
        self._buttons(v, ("หาค่าเฉลี่ยและความเชื่อมั่น", self.repeat))
        self.ls_rep = QLabel()
        v.addWidget(self.ls_rep)

    def adjust(self):
        fixed = {}
        for r, c in self._cells(self.ls_fix):
            if not c[0]:
                raise ValueError(f"หมุดที่ทราบค่า แถวที่ {r}: ต้องกรอกชื่อหมุด")
            if c[0] in fixed:
                raise ValueError(f"หมุด {c[0]} กรอกค่าระดับซ้ำ")
            fixed[c[0]] = self._floats(r, c[1:])[0]
        lines = []
        for r, c in self._cells(self.ls_tab):
            if not c[0] or not c[1]:
                raise ValueError(f"สายระดับแถวที่ {r}: ต้องกรอกชื่อหมุดต้นและปลาย")
            lines.append((c[0], c[1], *self._floats(r, c[2:])))
        n = AD.level_network(fixed, lines)
        t = [f"สายระดับ n = {n['n']} · หมุดที่ต้องหา u = {n['u']} · ค่าที่วัดเกิน r = {n['r']}"]
        if n["r"]:
            t.append(f"σ₀ = ±{n['s0'] * 1000:.2f} มม. ต่อ √กม.")
            big = [f"{x['from']} → {x['to']}" for x in n["lines"] if n["r"] > 1 and x["t"] and x["t"] > 3]
            if big:
                t.append("⚠ ค่าแก้มาตรฐานเกิน 3 ควรตรวจหรือวัดใหม่: " + ", ".join(big))
        else:
            t.append("⚠ ไม่มีค่าที่วัดเกิน จึงตรวจและปรับแก้ไม่ได้ — ต้องวัดให้เข้าบรรจบ")
        self.ls_out.setPlainText("\n".join(t))
        self._fill(self.ls_hts, [(k, f"{h:.4f}", "หมุดหลักฐาน" if k in fixed else
                                 "-" if n["sd"][k] is None else f"{n['sd'][k] * 1000:.1f}") for k, h in n["levels"].items()])
        self._fill(self.ls_res, [(f"{x['from']} → {x['to']}", f"{x['dh']:+.4f}", f"{x['v'] * 1000:+.1f}", f"{x['adj']:+.4f}",
                                 "-" if x["t"] is None else f"{x['t']:.2f}") for x in n["lines"]])

    def repeat(self):
        r = AD.repeated(self._numbers(self.ls_vals))
        self.ls_rep.setText(f"n {r['n']} · ค่าเฉลี่ย <b>{r['mean']:.4f}</b> · σ ของการวัดหนึ่งครั้ง ±{r['s']:.4f} · "
                           f"σ ของค่าเฉลี่ย ±{r['sm']:.4f} · ที่ 95 % ±{r['e95']:.4f}")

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

    # ---- land document → pegs (owner, 23 Dec) -----------------------------------------
    def _tab_landdoc(self, w):
        """Attach the land document (deed / น.ส.3ก / survey sheet as PDF or photo, or a parcel file), read the
        pegs and the stated area, correct them in the table, then make the pegs in the model."""
        v = QVBoxLayout(w)
        v.addWidget(QLabel("แนบเอกสารที่ดิน (โฉนด น.ส.3ก ใบรังวัด — PDF หรือภาพถ่าย, หรือไฟล์แปลง KML/KMZ/"
                           "GeoJSON/DXF/CSV) แล้วโปรแกรมอ่านพิกัดหมุดหลักเขตและเนื้อที่ตามเอกสาร — "
                           "ตรวจ/แก้ตัวเลขในตารางก่อนกด «สร้างหมุด»"))
        row = QHBoxLayout()
        self.ld_path = QLineEdit()
        self.ld_path.setPlaceholderText("ยังไม่ได้แนบเอกสาร")
        self.ld_path.setReadOnly(True)
        bp = QPushButton("📎 แนบเอกสารที่ดิน…")
        bp.clicked.connect(lambda: _safe(self, self.landdoc_pick))
        row.addWidget(self.ld_path, 1)
        row.addWidget(bp)
        v.addLayout(row)
        row = QHBoxLayout()
        self.ld_zone = QComboBox()
        for z in S.THAI_ZONES:
            self.ld_zone.addItem(f"โซน {z}", z)
        self.ld_datum = QComboBox()
        self.ld_datum.addItems(["WGS84", "Indian 1975"])
        row.addWidget(QLabel("พื้นหลักฐาน"))
        row.addWidget(self.ld_datum)
        row.addWidget(QLabel("โซน UTM"))
        row.addWidget(self.ld_zone)
        row.addStretch(1)
        v.addLayout(row)
        self.ld_tab = _table(["หมุด", "E (ม.)", "N (ม.)"], 12)
        v.addWidget(self.ld_tab)
        row = QHBoxLayout()
        self.ld_rai = _num(0, 100000, 0, 0, suffix=" ไร่")
        self.ld_ngan = _num(0, 3, 0, 0, suffix=" งาน")
        self.ld_wa = _num(0, 99.9, 1, 0, 0.1, " ตร.ว.")
        row.addWidget(QLabel("เนื้อที่ตามเอกสาร"))
        for w_ in (self.ld_rai, self.ld_ngan, self.ld_wa):
            row.addWidget(w_)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        b1 = QPushButton("คำนวณเนื้อที่ (ไร่ – งาน – ตารางวา)")
        b1.clicked.connect(lambda: _safe(self, self.landdoc_area))
        b3 = QPushButton("✏️ คลิกหมุดบนรูปเอกสาร…")
        b3.setToolTip("ด้านหลังโฉนดมีรูปแปลงและเลขหมุด แต่ไม่มีพิกัด: คลิกหมุดบนรูปตามลำดับรอบแปลง "
                      "แล้วโปรแกรมย่อ/ขยายรูปแปลงให้ได้เนื้อที่ตามเอกสาร (หรือตามมาตราส่วนรูป)")
        b3.clicked.connect(lambda: _safe(self, self.landdoc_trace))
        row.addWidget(b3)
        b2 = QPushButton("📍 สร้างหมุดและผิวที่ดินในโมเดล")
        b2.setToolTip("วางหมุดหลักเขต (สัญลักษณ์วงกลมแบ่ง 4 ส่วน) แนวเขต ความยาวแต่ละด้าน และเนื้อที่ ลงบนพื้นดิน — "
                      "หมุดแรกอยู่ที่จุด (0, 0) ของโมเดล แกน x ไปทางทิศตะวันออก")
        b2.clicked.connect(lambda: _safe(self, self.landdoc_make))
        row.addWidget(b1)
        row.addWidget(b2)
        v.addLayout(row)
        self.ld_out = _out()
        v.addWidget(self.ld_out)
        self.ld_doc = {}

    def landdoc_load(self, path: str):
        from core import wanic_landdoc as LD
        doc = LD.read(path, int(self.ld_zone.currentData() or 47), self.ld_datum.currentText())
        self.ld_doc = doc
        self.ld_path.setText(path)
        if doc.get("zone") in S.THAI_ZONES:
            self.ld_zone.setCurrentIndex(self.ld_zone.findData(doc["zone"]))
        if doc.get("datum"):
            i = self.ld_datum.findText(doc["datum"])
            if i >= 0:
                self.ld_datum.setCurrentIndex(i)
        pegs = doc.get("pegs") or []
        self.ld_tab.clearContents()
        self.ld_tab.setRowCount(max(12, len(pegs) + 2))
        for r, (n, e, nn) in enumerate(pegs):
            for c, t_ in enumerate((str(n), f"{e:.3f}", f"{nn:.3f}")):
                self.ld_tab.setItem(r, c, QTableWidgetItem(t_))
        r_, g_, w_ = doc.get("rnw") or (0, 0, 0.0)
        self.ld_rai.setValue(r_)
        self.ld_ngan.setValue(g_)
        self.ld_wa.setValue(w_)
        if not pegs:
            self.ld_out.setPlainText(f"อ่านจาก: {doc.get('how', '')}\nไม่พบพิกัดหมุดในเอกสาร — "
                                     "กรอกชื่อหมุดและค่า E, N จากตารางในเอกสารลงในตารางด้านบน")
            return doc
        self.landdoc_area()
        return doc

    def landdoc_pick(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(
            self, "แนบเอกสารที่ดิน", "",
            "เอกสารที่ดิน (*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp *.kml *.kmz *.geojson *.json *.dxf *.csv *.txt)")
        if path:
            self.landdoc_load(path)

    def landdoc_trace(self, px_pts=None, names=None):
        """Click the pegs on the document's picture (a dialog), then the table gets them in metres, scaled
        to the area typed (the deed's) — or to the sketch's scale when no area is given."""
        from core import wanic_landdoc as LD
        path = self.ld_path.text().strip()
        if px_pts is None:
            if not path:
                raise ValueError("แนบเอกสารที่ดิน (ภาพถ่ายหรือ PDF) ก่อน")
            dlg = _TraceDialog(self, path)
            if not dlg.exec():
                return None
            px_pts, scale, dpi, north = dlg.points, dlg.scale.value(), dlg.dpi.value(), dlg.north.value()
            names = [t.strip() for t in dlg.names.text().replace(",", " ").split()]
        else:
            scale, dpi, north = 0.0, 0.0, 0.0
        rnw = self.landdoc_rnw()
        if len(px_pts) < 3:
            raise ValueError("คลิกหมุดอย่างน้อย 3 หมุด")
        if not rnw and not (scale and dpi):
            raise ValueError("กรอกเนื้อที่ตามเอกสาร (ไร่ งาน ตร.ว.) หรือมาตราส่วนของรูปแปลง เพื่อกำหนดขนาด")
        pegs = LD.from_trace(px_pts, names, rnw, 0.0, north, scale, dpi)
        self.ld_tab.clearContents()
        self.ld_tab.setRowCount(max(12, len(pegs) + 2))
        for r, (n, e, nn) in enumerate(pegs):
            for c, t_ in enumerate((str(n), f"{e:.3f}", f"{nn:.3f}")):
                self.ld_tab.setItem(r, c, QTableWidgetItem(t_))
        self.ld_doc = dict(self.ld_doc or {}, how="คลิกหมุดบนรูปเอกสาร ขนาดตาม" +
                           ("เนื้อที่ในเอกสาร" if rnw else f"มาตราส่วน 1:{scale:,.0f}"))
        self.landdoc_area()
        return pegs

    def landdoc_pegs(self):
        out = []
        for n, e, nn in _cells(self.ld_tab):
            out.append((n, float(e.replace(",", "")), float(nn.replace(",", ""))))
        return out

    def landdoc_rnw(self):
        r = (int(self.ld_rai.value()), int(self.ld_ngan.value()), float(self.ld_wa.value()))
        return r if any(r) else None

    def landdoc_area(self):
        from core import wanic_landdoc as LD
        doc = dict(self.ld_doc or {})
        doc["rnw"] = self.landdoc_rnw()
        doc.setdefault("how", "กรอกเอง")
        doc["datum"] = self.ld_datum.currentText()
        doc["zone"] = self.ld_zone.currentData()
        txt = LD.report(doc, self.landdoc_pegs())
        self.ld_out.setPlainText(txt)
        return txt

    def landdoc_make(self):
        """The pegs, the boundary and the labels into the model, one undo; the earlier ones replaced."""
        from core import wanic_landdoc as LD
        from core.history import (AddTextLabelCommand, CompoundCommand, DeleteGroupCommand,
                                  DeleteTextLabelsCommand, InsertGroupCommand)
        from core.textlabel import TextLabel
        from PySide6.QtGui import QVector3D as _V
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ต้องมีหมุดอย่างน้อย 3 หมุด (ชื่อ E N ครบทุกช่อง)")
        loc = LD.local(pegs)
        gs = LD.groups(loc)
        for g in gs:
            g.ext = {"wanic_landdoc": {"origin": [pegs[0][1], pegs[0][2]], "datum": self.ld_datum.currentText(),
                                       "zone": self.ld_zone.currentData(), "pegs": [list(p) for p in pegs]}}
        txt = self.landdoc_area()
        if self.app is None or getattr(self.app, "viewport", None) is None:
            return gs
        sc = self.app.scene
        cmds = [DeleteGroupCommand(g) for g in list(sc.groups) if "wanic_landdoc" in (getattr(g, "ext", None) or {})]
        old = [lb for lb in getattr(sc, "text_labels", []) or [] if getattr(lb, "layer", None) == LD.LAYER]
        if old:
            cmds.append(DeleteTextLabelsCommand(old))
        cmds += [InsertGroupCommand(g) for g in gs]
        for x, y, z, t_ in LD.labels(loc, pegs, self.landdoc_rnw()):
            cmds.append(AddTextLabelCommand(TextLabel(_V(x, y, z), _V(0.0, 0.0, 0.8), t_, LD.LAYER)))
        self.app.viewport.history.execute(CompoundCommand(cmds))
        nfy = getattr(self.app.viewport, "notify_scene_changed", None)
        if callable(nfy):
            nfy()
        self.app.viewport.update()
        self.ld_out.setPlainText(txt + f"\n\nสร้างหมุด {len(pegs)} หมุดในโมเดลแล้ว (หมุดแรก = จุด 0,0 ของโมเดล)")
        return gs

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
        self.g_phys_out = _out()
        f.addRow(self.g_phys_out)

    def gravity(self):
        r = S.gravity_anomaly(self.p_g.value(), S.parse_angle(self.p_lat.text()), self.p_h.value(), self.p_rho.value())
        self.g_phys_out.setPlainText(
            f"ความโน้มถ่วงปกติ GRS80 (Somigliana) {r['normal']:,.3f} mGal\n"
            f"แก้อิสระอากาศ +{S.FREE_AIR_MGAL_PER_M} mGal/ม. × h · ค่าผิดปกติอิสระอากาศ {r['free_air']:+,.3f} mGal\n"
            f"แก้บูแกร์ 2πGρh = {S.bouguer_slab(self.p_h.value(), self.p_rho.value()):.3f} mGal · "
            f"ค่าผิดปกติบูแกร์อย่างง่าย {r['bouguer']:+,.3f} mGal")

    def resist(self):
        k_ = self.p_arr.currentData()
        rho = S.apparent_resistivity(k_, self.p_R.value(), a=self.p_a.value(), ab2=self.p_ab.value(),
                                     mn2=self.p_mn.value(), n=int(self.p_n.value()))
        self.g_phys_out.setPlainText(f"สภาพต้านทานไฟฟ้าปรากฏ ρa = {rho:,.3f} Ω·ม. ({self.p_arr.currentText()})")

    def refraction(self):
        z = S.refraction_depth(self.p_v1.value(), self.p_v2.value(), ti=self.p_ti.value())
        self.g_phys_out.setPlainText(f"ความลึกถึงชั้นที่ 2: z = ti·V1·V2 / (2√(V2² − V1²)) = {z:.3f} ม.")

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
