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
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QTextEdit, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from core import wanic_fieldbook as FB
from core import wanic_adjust as AD
from core import wanic_landsurvey as LS
from core import wanic_mapping as MP
from core import wanic_satpeg as SP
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


def _holeless(geom, depth: int = 0):
    """A (multi)polygon cut into pieces without holes — a mesh face has none, so a ring-shaped edge band (a road that
    touches no other) would otherwise be filled in: each piece with a hole is split across through the hole."""
    from shapely.geometry import LineString, MultiPolygon, Polygon
    from shapely.ops import split
    polys = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    out = []
    for p in polys:
        if not isinstance(p, Polygon) or p.is_empty:
            continue
        if not p.interiors or depth > 6:
            out.append(p)
            continue
        c = Polygon(p.interiors[0]).representative_point()
        x0, y0, x1, y1 = p.bounds
        for cutter in (LineString([(c.x, y0 - 1), (c.x, y1 + 1)]), LineString([(x0 - 1, c.y), (x1 + 1, c.y)])):
            pieces = split(p, cutter)
            if len(pieces.geoms) > 1:
                out += list(_holeless(MultiPolygon([g for g in pieces.geoms if isinstance(g, Polygon)]), depth + 1).geoms)
                break
        else:
            out.append(p)
    return MultiPolygon(out) if out else MultiPolygon()


def _selected_chain(scene):
    """The selected chain of edges as world (x, y, z), or a Thai reason (as the road panel's; plugins are loaded
    by path, so it is not imported from there)."""
    from core.group import iter_placements
    from core.sweep import order_path_edges
    edges = [e for e in scene.selection if hasattr(e, "v0") and hasattr(e, "v1")]
    if not edges:
        # owner 1 Jan «เมื่อผู้ใช้ลากเส้น ให้เก็บค่าพิกัด … ให้เข้าใจว่าเป็นเส้นแนวถนนที่จะสร้าง»: nothing selected → the
        # line drawn last (the loose edges joined to the newest one) is the road's line
        loose = [e for e in getattr(scene.mesh, "edges", []) if not e.faces]
        if loose:
            last = loose[-1]
            chain, todo = {last}, [last]
            while todo:
                e = todo.pop()
                for v in (e.v0, e.v1):
                    for e2 in v.edges:
                        if e2 not in chain and not e2.faces:
                            chain.add(e2)
                            todo.append(e2)
            edges = list(chain)
    if not edges:
        return "วาดเส้นแนวถนนทับภาพจริงด้วยเครื่องมือเส้น (เส้นต่อกันเป็นสายเดียว) แล้วกดสร้างถนนจากเส้น"
    got = order_path_edges(edges)
    if got is None:
        return "เส้นที่เลือกต้องต่อกันเป็นสายเดียว (ไม่แตกกิ่ง ไม่ขาดตอน)"
    pts, _closed = got
    group = getattr(scene, "edit_group", None)
    matrix = None
    if group is not None:
        for top in scene.groups:
            for g, m in iter_placements(top):
                if g is group:
                    matrix = m
        matrix = matrix or getattr(group, "xform", None)
    if matrix is not None:
        pts = [matrix.map(q) for q in pts]
    return [(float(q.x()), float(q.y()), float(q.z())) for q in pts]


def _table(cols, rows):
    t = QTableWidget(rows, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.horizontalHeader().setStretchLastSection(True)
    t.setMinimumHeight(170)
    return t


def _hull(pts):
    """The convex hull of [(x, y, tag)], counter-clockwise (Andrew's monotone chain)."""
    p = sorted(set(pts), key=lambda q: (q[0], q[1]))
    if len(p) < 3:
        return p

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def _cells(t, cols=None):
    """The rows of a table that have every cell filled, as text."""
    out = []
    for r in range(t.rowCount()):
        vals = [(t.item(r, c).text().strip() if t.item(r, c) else "") for c in range(cols or t.columnCount())]
        if all(vals):
            out.append(vals)
    return out


class _TraceView(QLabel):
    """The document's picture; a left click puts the next peg, a right click takes the last one back. The wheel
    zooms about the cursor (owner 1 Jan «ขยายให้ใหญ่ขึ้น เพื่อการวางหมุดได้ชัดและตรงมากขึ้น»), a drag with the
    middle button moves the picture, and a magnifier follows the cursor."""

    def __init__(self, dlg, pix):
        super().__init__()
        self.dlg = dlg
        self.pix = pix
        self.setPixmap(pix)
        self.setFixedSize(pix.size())
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self._drag = None

    def mousePressEvent(self, ev):
        p = ev.position() if hasattr(ev, "position") else ev.pos()
        if ev.button() == Qt.MiddleButton:
            self._drag = (ev.globalPosition() if hasattr(ev, "globalPosition") else ev.globalPos())
            return
        if ev.button() == Qt.RightButton:
            if self.dlg.points:
                self.dlg.points.pop()
        else:
            k = self.dlg.k
            self.dlg.points.append((p.x() / k, p.y() / k))
        self.dlg.redraw()

    def mouseMoveEvent(self, ev):
        p = ev.position() if hasattr(ev, "position") else ev.pos()
        if self._drag is not None:
            g = ev.globalPosition() if hasattr(ev, "globalPosition") else ev.globalPos()
            sc = self.dlg.scroll
            sc.horizontalScrollBar().setValue(sc.horizontalScrollBar().value() - int(g.x() - self._drag.x()))
            sc.verticalScrollBar().setValue(sc.verticalScrollBar().value() - int(g.y() - self._drag.y()))
            self._drag = g
            return
        self.dlg.loupe_at(p.x() / self.dlg.k, p.y() / self.dlg.k)

    def mouseReleaseEvent(self, ev):
        self._drag = None

    def wheelEvent(self, ev):
        p = ev.position() if hasattr(ev, "position") else ev.pos()
        self.dlg.zoom_by(1.25 if ev.angleDelta().y() > 0 else 0.8, (p.x(), p.y()))
        ev.accept()


class _TraceDialog:
    """Click the pegs on the deed's sketch in order round the parcel."""

    def __new__(cls, parent, path, rnw=None):
        from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton
        from core import wanic_landdoc as LD

        class D(QDialog):
            def __init__(self):
                super().__init__(parent)
                self.setWindowTitle("คลิกหมุดบนรูปเอกสารที่ดิน")
                self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
                self.points = []
                data, _w, _h = LD.image_of(path)
                src = QPixmap()
                src.loadFromData(data)
                # the picture kept whole (up to 4,000 px) so a zoom stays sharp; the points are in its pixels / ``base``
                self.base = min(1.0, 4000.0 / max(src.width(), src.height(), 1))
                self.orig = src if self.base >= 1.0 else src.scaled(int(src.width() * self.base),
                                                                    int(src.height() * self.base),
                                                                    Qt.KeepAspectRatio, Qt.SmoothTransformation)
                scr = QGuiApplication.primaryScreen()
                av = scr.availableGeometry() if scr is not None else None
                W, H = (int(av.width() * 0.92), int(av.height() * 0.9)) if av is not None else (1400, 900)
                self.resize(W, H)
                # the display scale on the original picture's pixels (``k``, as the clicks have always used)
                self.z = min(1.0, (W - 360) / max(self.orig.width(), 1), (H - 300) / max(self.orig.height(), 1))
                self.z = max(self.z, 0.05)
                self.k = self.z * self.base
                self.src = self._scaled()
                v = QVBoxLayout(self)
                v.addWidget(QLabel("คลิกซ้ายที่หมุดตามลำดับรอบแปลง (คลิกขวา = ลบหมุดล่าสุด) · หมุนลูกกลิ้ง = ขยาย/ย่อ "
                                   "ตรงเคอร์เซอร์ · กดปุ่มกลางค้างแล้วลาก = เลื่อนภาพ · ช่องขยายด้านขวาช่วยวางให้ตรง · "
                                   "ขนาดแปลงจะปรับให้ได้เนื้อที่ตามที่กรอกไว้ ถ้าไม่กรอกเนื้อที่ ใช้มาตราส่วนรูปและ DPI"))
                zrow = QHBoxLayout()
                for lab, fn in (("➕ ขยาย", lambda: self.zoom_by(1.25)), ("➖ ย่อ", lambda: self.zoom_by(0.8)),
                                ("⤢ พอดีหน้าต่าง", self.zoom_fit), ("1:1 ขนาดจริง", lambda: self.zoom_to(1.0))):
                    b = QPushButton(lab)
                    b.clicked.connect(lambda _=False, f=fn: f())
                    zrow.addWidget(b)
                self.zlab = QLabel()
                zrow.addWidget(self.zlab)
                zrow.addStretch(1)
                v.addLayout(zrow)
                mid = QHBoxLayout()
                self.view = _TraceView(self, self.src)
                sc = QScrollArea()
                sc.setWidget(self.view)
                sc.setAlignment(Qt.AlignCenter)
                self.scroll = sc
                mid.addWidget(sc, 1)
                side = QVBoxLayout()
                side.addWidget(QLabel("<b>ช่องขยาย ×4</b> (ตามเคอร์เซอร์)"))
                self.loupe = QLabel()
                self.loupe.setFixedSize(300, 300)
                self.loupe.setStyleSheet("border: 2px solid #444; background: #fff;")
                side.addWidget(self.loupe)
                side.addStretch(1)
                mid.addLayout(side)
                v.addLayout(mid, 1)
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
                # เนื้อที่ตามเอกสาร here as well (owner 28 Dec: the error came only after OK, the clicks lost) —
                # the deed's «เนื้อที่ … ไร่ … งาน … ตารางวา» sizes the parcel
                r0, g0, w0 = rnw or (0, 0, 0.0)
                self.rai = _num(0, 100000, 0, r0, suffix=" ไร่")
                self.ngan = _num(0, 3, 0, g0, suffix=" งาน")
                self.wa = _num(0, 99.9, 1, w0, 0.1, " ตร.ว.")
                ar = QHBoxLayout()
                for w_ in (self.rai, self.ngan, self.wa):
                    ar.addWidget(w_)
                f.insertRow(1, "เนื้อที่ตามเอกสาร (ดูในโฉนด)", ar)
                v.addLayout(f)
                self.msg = QLabel("")
                self.msg.setWordWrap(True)
                v.addWidget(self.msg)
                bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
                bb.accepted.connect(self.try_accept)
                bb.rejected.connect(self.reject)
                v.addWidget(bb)
                self.redraw()

            # ---- the zoom ------------------------------------------------------------------------------------
            def _scaled(self):
                return self.orig.scaled(max(int(self.orig.width() * self.z), 1), max(int(self.orig.height() * self.z), 1),
                                        Qt.KeepAspectRatio, Qt.SmoothTransformation)

            def zoom_to(self, z, at=None):
                """The picture at ``z`` × its pixels; ``at`` (view pixels) stays under the cursor."""
                z = max(0.05, min(float(z), 8.0))
                sc = self.scroll
                if at is not None:
                    ox = at[0] / self.z
                    oy = at[1] / self.z
                    vx = at[0] - sc.horizontalScrollBar().value()
                    vy = at[1] - sc.verticalScrollBar().value()
                self.z = z
                self.k = self.z * self.base
                self.src = self._scaled()
                self.view.setFixedSize(self.src.size())
                self.redraw()
                if at is not None:
                    sc.horizontalScrollBar().setValue(int(ox * z - vx))
                    sc.verticalScrollBar().setValue(int(oy * z - vy))
                return self.z

            def zoom_by(self, f, at=None):
                return self.zoom_to(self.z * f, at)

            def zoom_fit(self):
                vp = self.scroll.viewport().size()
                return self.zoom_to(min((vp.width() - 8) / max(self.orig.width(), 1),
                                        (vp.height() - 8) / max(self.orig.height(), 1)))

            def loupe_at(self, x, y):
                """×4 of the picture round (x, y) in original pixels, a cross at the middle."""
                s = 300 / 4.0 / self.base
                x0, y0 = (x - s / 2) * self.base, (y - s / 2) * self.base
                crop = self.orig.copy(int(x0), int(y0), int(s * self.base), int(s * self.base))
                pm = crop.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                qp = QPainter(pm)
                qp.setPen(QPen(QColor(220, 0, 0), 1))
                qp.drawLine(150, 0, 150, 300)
                qp.drawLine(0, 150, 300, 150)
                qp.setPen(QPen(QColor(220, 0, 0), 2))
                for i, (px, py) in enumerate(self.points):
                    lx, ly = (px * self.base - x0) * 4, (py * self.base - y0) * 4
                    if 0 <= lx <= 300 and 0 <= ly <= 300:
                        qp.drawEllipse(int(lx) - 6, int(ly) - 6, 12, 12)
                        qp.drawText(int(lx) + 8, int(ly) - 8, str(i + 1))
                qp.end()
                self.loupe.setPixmap(pm)

            def rnw(self):
                r = (int(self.rai.value()), int(self.ngan.value()), float(self.wa.value()))
                return r if any(r) else None

            def why_not(self) -> str:
                """What is still missing before the pegs can be sized ('' = ready)."""
                if len(self.points) < 3:
                    return "คลิกหมุดบนรูปอย่างน้อย 3 หมุด"
                if self.rnw():
                    return ""
                if self.scale.value() and not self.dpi.value():
                    return ("เลือกมาตราส่วนแล้ว ต้องใส่ความละเอียดภาพสแกน (dpi) ด้วย — ภาพถ่ายจากมือถือไม่มีค่านี้ "
                            "ให้กรอกเนื้อที่ตามเอกสารแทน")
                if not self.scale.value():
                    return ("ยังไม่ได้กำหนดขนาดแปลง: กรอกเนื้อที่ตามเอกสาร (ไร่ งาน ตร.ว. ที่เขียนในโฉนด) "
                            "หรือมาตราส่วนรูปแปลง (เช่น 1 : 1,000) พร้อม dpi ของภาพสแกน")
                return ""

            def try_accept(self):
                why = self.why_not()
                if why:
                    self.msg.setText(f"คลิกแล้ว {len(self.points)} หมุด — ⚠ {why}")
                    self.msg.setStyleSheet("color: #B91C1C; font-weight: 600;")
                    return
                self.accept()

            def redraw(self):
                pm = self.src.copy()
                qp = QPainter(pm)
                qp.setPen(QPen(QColor(200, 0, 0), 2))
                q = [(x * self.k, y * self.k) for x, y in self.points]
                r_ = max(4, min(9, int(6 * self.z ** 0.3)))
                for i, (x, y) in enumerate(q):
                    qp.drawEllipse(int(x) - r_, int(y) - r_, 2 * r_, 2 * r_)
                    qp.drawText(int(x) + 7, int(y) - 7, str(i + 1))
                    if i:
                        qp.drawLine(int(q[i - 1][0]), int(q[i - 1][1]), int(x), int(y))
                if len(q) >= 3:
                    qp.drawLine(int(q[-1][0]), int(q[-1][1]), int(q[0][0]), int(q[0][1]))
                qp.end()
                self.view.setPixmap(pm)
                self.msg.setText(f"คลิกแล้ว {len(self.points)} หมุด")
                self.zlab.setText(f"ขยาย {self.z * 100:.0f}%")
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
        for name, build in (("พิกัด / UTM", self._tab_coords), ("เอกสารที่ดิน → หมุด", self._tab_landdoc), ("ทิศ มุม ปรับแก้ รายงาน", self._tab_parcel), ("แผนที่ / เส้นโครง", self._tab_map), ("ยีออเดซี", self._tab_geodesy),
                            ("งานสำรวจ 1 (โซ่-เทป เข็มทิศ)", self._tab_survey1),
                            ("สมุดสนาม", self._tab_fieldbook), ("วงรอบ", self._tab_traverse), ("ระดับ", self._tab_level), ("สมุดระดับ", self._tab_level_book),
                            ("สายระดับ ไป–กลับ", self._tab_level_line),
                            ("ความสูง GNSS → รทก.", self._tab_gnss),
                            ("จุดสำรวจ → รทก.", self._tab_points),
                            ("วางโค้งราบ", self._tab_curve), ("โค้งดิ่ง / ยกโค้ง", self._tab_vertical),
                            ("วางผัง / ปริมาตรดิน", self._tab_setout), ("ข่ายงาน CPM", self._tab_network),
                            ("ปรับแก้ลีสท์สแควร์", self._tab_adjust), ("โครงข่ายพิกัดราบ", self._tab_plane),
                            ("โดรน / ภาพถ่าย", self._tab_uav),
                            ("วัดบนภาพถ่าย", self._tab_photo),
                            ("เนื้อที่", self._tab_area), ("รังวัดที่ดิน (กรมที่ดิน)", self._tab_dol), ("หมุดดาวเทียม (กรมที่ดิน)", self._tab_peg), ("รายงานแปลงที่ดิน", self._tab_land),
                            ("ธรณีฟิสิกส์", self._tab_geophys),
                            ("มาตรฐาน / กฎหมาย", self._tab_law)):
            w = QWidget()
            build(w)
            sc = QScrollArea()
            sc.setWidget(w)
            sc.setWidgetResizable(True)
            self.tabs.addTab(sc, name)
        # owner 1 Jan «เมื่อแสดงเนื้อที่แล้ว เมนูย่อยต่าง ๆ ให้แสดงข้อมูลได้เลย โดยอ้างอิงจากเนื้อที่ที่สร้างแล้ว»: a tab opened
        # fills itself from the parcel of «เอกสารที่ดิน → หมุด»
        self.tabs.currentChanged.connect(lambda i: _safe(self, lambda: self.fill_from_parcel(i)))
        pick = QToolButton()                          # the tabs no longer fit in one line: all of them in a menu
        pick.setText("ทุกหัวข้อ ▾")
        pick.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(pick)
        for i in range(self.tabs.count()):
            menu.addAction(self.tabs.tabText(i), lambda i=i: self.tabs.setCurrentIndex(i))
        pick.setMenu(menu)
        self.tabs.setCornerWidget(pick)
        # owner 2 Jan «ให้เพิ่มปุ่มการทำงานทุกปุ่ม รัน 1 2 3 ทุกงาน ว่าเริ่มงานจากจุดไหน»: every button numbered
        from core import wanic_steps as _ST
        self.steps_missing = _ST.apply(self, "survey")

    def _parcel_centre(self):
        """(E, N, zone, datum, how) of the parcel's middle: the pegs when on real coordinates (tied or in the table),
        else the deed's sheet (approximate); None when neither."""
        from core import wanic_parcel as PA
        pegs = self.landdoc_pegs() if hasattr(self, "ld_tab") else []
        z_, d_ = (self.ld_zone.currentData() or 47), (self.ld_datum.currentText() or "WGS84")
        if len(pegs) >= 3:
            pts = [(e, n) for _m, e, n in pegs]
            if not PA._real(pts) and (self.pa_k1.text().strip() if hasattr(self, "pa_k1") else ""):
                known = self._pa_known()
                t_ = PA.tie(pts, known, [m for m, _e, _n in pegs]) if known else None
                if t_:
                    pts = t_["pts"]
            if PA._real(pts):
                return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), z_, d_, "กลางแปลง")
        u = ((getattr(self, "ld_doc", None) or {}).get("deed_links") or {}).get("utm")
        if u:
            return u[0], u[1], u[2], "WGS84", "กลางระวางในโฉนด (โดยประมาณ)"
        return None

    def fill_from_parcel(self, i) -> str:
        """The tab ``i`` filled from the parcel (when there is one); returns the tab's name when it was filled."""
        name = self.tabs.tabText(i) if 0 <= i < self.tabs.count() else ""
        pegs = self.landdoc_pegs() if hasattr(self, "ld_tab") else []
        links = ((getattr(self, "ld_doc", None) or {}).get("deed_links") or {}).get("utm")
        if len(pegs) < 3 and not links:
            return ""
        # a tab is filled once for a parcel: what the user types there afterwards (measured angles, own points) stays
        # until the parcel itself changes (review 1 Jan)
        sig = (tuple((m, round(e, 4), round(n, 4)) for m, e, n in pegs), tuple(links or ()),
               self.pa_k1.text().strip() if hasattr(self, "pa_k1") else "")
        filled = self.__dict__.setdefault("_tab_filled", {})
        if filled.get(name) == sig:
            return ""
        filled[name] = sig
        done = ""
        if name.startswith("ทิศ มุม") and len(pegs) >= 3:
            self.parcel_run()
            done = name
        elif name == "เนื้อที่" and len(pegs) >= 3:
            self._area_from_parcel()
            self.area()
            done = name
        elif name == "รายงานแปลงที่ดิน" and len(pegs) >= 3:
            self._area_from_parcel()
            self.lr_from_area()
            done = name
        elif name == "วงรอบ" and len(pegs) >= 3:
            # owner 1 Jan «1 ไร่กว่า กับ 6 ไร่กว่า เช็คข้อมูลอีกที»: the tab showed its sample loop (a 100 m square);
            # now the parcel's own sides and the angles to the right at every peg
            self._traverse_from_parcel()
            self.traverse()
            self.t_out.appendPlainText("\n(มุมและระยะคำนวณจากหมุดของแปลงในแท็บ «เอกสารที่ดิน → หมุด» — แก้เป็นค่าที่วัดจริง"
                                       "ในสนามได้ แล้วกดคำนวณใหม่)")
            done = name
        elif (name.startswith("งานสำรวจ 1") or name == "สมุดสนาม") and len(pegs) >= 3:
            # owner 1 Jan (the tabs showed the course book's examples): the parcel's sides — what the compass, the
            # chain and the theodolite should read on it, from the pegs' coordinates (to type the field values over)
            pts = [(e, n) for _m, e, n in pegs]
            k = len(pts)

            def az(a, b):
                return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0

            def dms_(x):
                x = round(x * 3600.0) % (360 * 3600)
                d, r = divmod(int(x), 3600)
                mi, se = divmod(r, 60)
                return f"{d} {mi:02d} {se:02d}"
            fore = [az(pts[i], pts[(i + 1) % k]) for i in range(k)]
            right = [(fore[i] - (fore[i - 1] + 180.0)) % 360.0 for i in range(k)]
            if name.startswith("งานสำรวจ 1"):
                self.s1["brg"].setText(", ".join(f"{a:.2f}" for a in fore))
                self.s1["ang"].setText(", ".join(f"{fore[i]:.2f}, {(fore[i - 1] + 180.0) % 360.0:.2f}" for i in range(k)))
                self.s1["next"].setText(", ".join([f"{fore[0]:.2f}"] + [f"{right[i]:.2f}" for i in range(1, k)]))
                self.s1_out.clear()
                self.survey1()
                self.s1_out.appendPlainText("\n(ภาคของทิศ มุม และภาคของทิศต่อไป คำนวณจากหมุดของแปลงในแท็บ «เอกสารที่ดิน → หมุด» "
                                            "— มาตราส่วน เทป อุณหภูมิ ความละเอียด และสิ่งกีดขวาง ยังเป็นตัวอย่างในเอกสาร "
                                            "ใส่ค่าที่วัดในสนามแทน)")
            else:
                from core import wanic_fieldbook as FB_
                m_ = self.f_method.currentData()
                order = FB_.ORDERS[m_]
                th = right[0]                                  # at the first peg: back sight the last, fore the second
                for r_, (target, face) in enumerate(order):
                    base = 0.0 if r_ < len(order) / 2 else 90.0
                    rd = base + (th if target.startswith("B") else 0.0) + (180.0 if face.startswith("R") else 0.0)
                    self.f_h.setItem(r_, 2, QTableWidgetItem(dms_(rd)))
                for r_ in range(2):
                    self.f_v.setItem(r_, 0, QTableWidgetItem("90 00 00"))
                    self.f_v.setItem(r_, 1, QTableWidgetItem("270 00 00"))
                to_b = self.f_to.currentIndex() == 0
                L_ = math.dist(pts[0], pts[1]) if to_b else math.dist(pts[0], pts[-1])
                self.f_sd.setText(f"{L_:.3f} {L_:.3f}")
                self.f_hi.setValue(0.0)
                self.f_ht.setValue(0.0)
                self.f_out.clear()
                self.fieldbook()
                self.f_out.appendPlainText(f"\n(ตั้งกล้องที่หมุด {pegs[0][0]} · A = หมุด {pegs[-1][0]} · B = หมุด {pegs[1][0]} — "
                                           "ค่าอ่านคำนวณจากพิกัดหมุดของแปลง ยังไม่ใช่ค่าวัดจริง พิมพ์ค่าที่อ่านในสนามทับ)")
            done = name
        elif name == "ระดับ" and len(pegs) >= 2:
            # owner 1 Jan (the tab kept its sample): a level loop round the parcel's pegs from their Z — the staff
            # readings that carry the height from peg to peg (BS 1.500, FS = BS − the rise), closing on the first
            rows_ = [r for r in self.landdoc_rows() if len(r) > 3]
            zs = [r[3] for r in rows_]
            if len(zs) < 2 or any(z is None for z in zs):
                return ""
            self.l_rl.setValue(zs[0])
            self.l_close.setValue(zs[0])
            pts = [(r[1], r[2]) for r in rows_]
            per = sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))
            self.l_km.setValue(max(0.001, per / 1000.0))
            self.l_tab.clearContents()
            self.l_tab.setRowCount(max(10, len(zs) + 1))
            for i in range(len(zs)):
                rise = zs[(i + 1) % len(zs)] - zs[i]
                self.l_tab.setItem(i, 0, QTableWidgetItem("1.500"))
                self.l_tab.setItem(i, 1, QTableWidgetItem(f"{1.5 - rise:.3f}"))
            self.l_out.clear()
            self.level()
            self.l_out.appendPlainText("\n(ค่าเริ่มจาก Z ของหมุด " + " → ".join(r[0] for r in rows_) + " → " + rows_[0][0] +
                                       " ในแท็บ «เอกสารที่ดิน → หมุด» — BS/FS คำนวณจากผลต่างระดับ ใส่ค่าอ่านไม้สต๊าฟจริงแทน)")
            done = name
        elif name in ("สมุดระดับ", "สายระดับ ไป–กลับ") and len(pegs) >= 2:
            # owner 1 Jan: a level loop round the parcel's pegs from their Z (three-wire book / forward-back line)
            rows_ = [r for r in self.landdoc_rows() if len(r) > 3]
            zs = [r[3] for r in rows_]
            if len(zs) < 2 or any(z is None for z in zs):
                return ""
            pts = [(r[1], r[2]) for r in rows_]
            k = len(zs)
            rises = [zs[(i + 1) % k] - zs[i] for i in range(k)]
            dists = [math.dist(pts[i], pts[(i + 1) % k]) for i in range(k)]
            if name == "สมุดระดับ":
                self.b_mode.setCurrentIndex(max(self.b_mode.findData("wires"), 0))
                self.b_start.setValue(zs[0])
                self.b_close.setValue(zs[0])
                self.b_tab.clearContents()
                self.b_tab.setRowCount(max(10, k))
                for i in range(k):
                    half = dists[i] / 2.0 / 100.0 / 2.0             # stadia: distance = 100 × (top − bottom)
                    bs, fs = 1.500, 1.500 - rises[i]
                    vals = (bs + half, bs, bs - half, fs + half, fs, fs - half)
                    for c_, v_ in enumerate(vals):
                        self.b_tab.setItem(i, c_, QTableWidgetItem(f"{v_:.3f}"))
                self.b_out.clear()
                self.level_book()
                self.b_out.appendPlainText("\n(ตั้งกล้องกึ่งกลางแต่ละด้านของแปลง จาก Z ของหมุด " + " → ".join(r[0] for r in rows_) +
                                           f" → {rows_[0][0]} — ค่าอ่านคำนวณจากระดับและระยะ ใส่ค่าอ่านจริงแทน)")
            else:
                self.v_start.setValue(zs[0])
                self.v_close.setValue(zs[0])
                self.v_tab.clearContents()
                self.v_tab.setRowCount(max(6, k))
                for i in range(k):
                    for c_, v_ in enumerate((rows_[(i + 1) % k][0], f"{max(0.001, dists[i] / 1000.0):.3f}",
                                             f"{rises[i]:+.3f}", f"{-rises[i]:+.3f}")):
                        self.v_tab.setItem(i, c_, QTableWidgetItem(v_))
                self.v_out.clear()
                self.level_line()
                self.v_out.appendPlainText("\n(สายระดับรอบแปลงจาก Z ของหมุด — ผลต่างระดับทำไป/ทำกลับคำนวณ ใส่ค่าที่เดินระดับจริงแทน)")
            done = name
        elif name.startswith("วางผัง") and len(pegs) >= 3:
            # owner 1 Jan: set the parcel's pegs out again — the instrument on the first peg, the back sight on the
            # last, every other peg to be placed (angle to the right and the distance to measure)
            rows_ = [(pegs[0])] + [pegs[-1]] + list(pegs[1:-1])
            self.o_tab.clearContents()
            self.o_tab.setRowCount(max(14, len(rows_) + 2))
            for i, (m_, e_, n_) in enumerate(rows_):
                for c_, v_ in enumerate((m_, f"{n_:.3f}", f"{e_:.3f}")):
                    self.o_tab.setItem(i, c_, QTableWidgetItem(v_))
            real_ = abs(pegs[0][1]) > 1e5
            c = self._parcel_centre() if real_ else None
            if c is not None:
                self.o_ground.setCurrentIndex(max(self.o_ground.findData(c[2]), 0))
                zs = [r[3] for r in self.landdoc_rows() if len(r) > 3 and r[3] is not None]
                self.o_h.setValue(sum(zs) / len(zs) if zs else 0.0)
            else:
                self.o_ground.setCurrentIndex(0)
            self.setout()
            done = name
        elif name.startswith("จุดสำรวจ") and len(pegs) >= 3:
            # owner 1 Jan: the parcel's pegs as the survey points (name, N, E, Z), the first peg with a Z as the BM
            rows_ = [r for r in self.landdoc_rows()]
            self.p_in.setPlainText("\n".join(f"{r[0]},{r[2]:.3f},{r[1]:.3f}," + (f"{r[3]:.3f}" if len(r) > 3 and r[3] is not None
                                                                              else "") for r in rows_))
            bm = next((r for r in rows_ if len(r) > 3 and r[3] is not None), None)
            if bm is not None:
                self.p_bm.setText(bm[0])
                self.p_rl.setValue(bm[3])
                try:
                    self.points()
                except ValueError:
                    pass
            done = name
        elif name.startswith("ความสูง GNSS") and len(pegs) >= 1:
            c = self._parcel_centre()
            if c is None:
                return ""
            _E, _N, z_, d_, _how = c
            dat_ = d_ if d_ in S.DATUMS else "WGS84"
            rows_ = [r for r in self.landdoc_rows()]
            if not (abs(rows_[0][1]) > 1e5):
                return ""

            def dms_(x):
                t_ = abs(x) * 3600.0
                dd, rem = divmod(t_, 3600.0)
                mm, ss = divmod(rem, 60.0)
                return f"{int(dd)} {int(mm):02d} {ss:07.4f}"
            self.n_tab.clearContents()
            self.n_tab.setRowCount(max(12, len(rows_)))
            for i, r in enumerate(rows_):
                la, lo = S.from_utm(r[1], r[2], z_, dat_)[:2]
                if dat_ == "Indian 1975":
                    la, lo, _h = S.shift(la, lo, 0, "Indian 1975", "WGS84", "KMR102")
                for c_, v_ in enumerate((r[0], dms_(la), dms_(lo))):
                    self.n_tab.setItem(i, c_, QTableWidgetItem(v_))
                if i == 0 and len(r) > 3 and r[3] is not None:
                    self.n_tab.setItem(i, 5, QTableWidgetItem(f"{r[3]:.3f}"))
            done = name
        elif name == "ยีออเดซี" and len(pegs) >= 2:
            # owner 1 Jan (the tab showed Bangkok → Chiang Mai): the parcel's two pegs farthest apart, on WGS 84
            c = self._parcel_centre()
            if c is None:
                return ""
            _E, _N, z_, d_, _how = c
            dat_ = d_ if d_ in S.DATUMS else "WGS84"
            a_, b_ = max(((p, q) for p in pegs for q in pegs), key=lambda t: math.dist(t[0][1:], t[1][1:]))
            real_ = abs(a_[1]) > 1e5 or abs(a_[2]) > 1e5

            def dms_(x):
                t_ = abs(x) * 3600.0
                dd, rem = divmod(t_, 3600.0)
                mm, ss = divmod(rem, 60.0)
                return f"{'-' if x < 0 else ''}{int(dd)} {int(mm):02d} {ss:07.4f}"
            if not real_:
                return ""
            for (m_, e_, n_), (la_w, lo_w) in ((a_, self.g_p1), (b_, self.g_p2)):
                la, lo = S.from_utm(e_, n_, z_, dat_)[:2]
                if dat_ == "Indian 1975":
                    la, lo, _h = S.shift(la, lo, 0, "Indian 1975", "WGS84", "KMR102")
                la_w.setText(dms_(la))
                lo_w.setText(dms_(lo))
            zs = [r[3] for r in self.landdoc_rows() if len(r) > 3 and r[3] is not None]
            if zs:
                self.g_h.setValue(sum(zs) / len(zs))
            self.g_ell.setCurrentIndex(max(self.g_ell.findText("WGS84"), 0))
            self.g_out.clear()
            self.geodesy()
            self.g_out.appendPlainText(f"\n(จุดที่ 1 = หมุด {a_[0]} · จุดที่ 2 = หมุด {b_[0]} — 2 หมุดของแปลงที่ห่างกันมากที่สุด "
                                       "จากแท็บ «เอกสารที่ดิน → หมุด» · ความสูง h = ค่า Z เฉลี่ยของหมุด ถ้ามี)")
            done = name
        elif name.startswith("แผนที่") or name.startswith("พิกัด"):
            c = self._parcel_centre()
            if c is None:
                return ""
            E, N, z_, d_, how = c
            if name.startswith("แผนที่"):
                self.m_E.setValue(E)
                self.m_N.setValue(N)
                self.m_zone.setCurrentIndex(max(self.m_zone.findData(z_), 0))
                self.m_dat.setCurrentText(d_ if d_ in ("WGS84", "Indian 1975") else "WGS84")
                raw = ((getattr(self, "ld_doc", None) or {}).get("fields") or {}).get("rawang")
                if raw:
                    self.m_land.setText(str(raw).replace(" ", "").split("-")[0])
                else:                                      # owner 1 Jan: the sample sheet stayed — the parcel's own
                    try:
                        from core import wanic_parcel as PA_
                        la_, lo_ = S.from_utm(E, N, z_, d_ if d_ in S.DATUMS else "WGS84")[:2]
                        if d_ == "Indian 1975":
                            la_, lo_, _h = S.shift(la_, lo_, 0, "Indian 1975", "WGS84", "KMR102")
                        self.m_land.setText(PA_.land_sheets(la_, lo_)["no"])
                    except Exception:                      # noqa: BLE001 — the sheet is a help
                        pass
                self.to_mgrs()
                self.m_out.appendPlainText(f"\n(ค่าจาก{how} ของแปลงในแท็บ «เอกสารที่ดิน → หมุด»)")
            else:
                self.c_E.setValue(E)
                self.c_N.setValue(N)
                if hasattr(self, "c_zone"):
                    self.c_zone.setCurrentIndex(max(self.c_zone.findData(z_), 0))
                # owner 1 Jan (screenshot: E N of the parcel but the latitude/longitude of the sample in Bangkok): the
                # parcel's latitude and longitude too, in the datum of its coordinates, and the result shown at once
                dat_ = d_ if d_ in S.DATUMS else "WGS84"
                self.c_datum.setCurrentText(dat_)
                la_, lo_ = S.from_utm(E, N, z_, dat_)[:2]

                def _dms_txt(x):
                    t_ = abs(x) * 3600.0
                    dd, rem = divmod(t_, 3600.0)
                    mm, ss = divmod(rem, 60.0)
                    if round(ss, 4) >= 60.0:
                        mm, ss = mm + 1, 0.0
                    return f"{'-' if x < 0 else ''}{int(dd)} {int(mm):02d} {ss:07.4f}"
                self.c_lat.setText(_dms_txt(la_))
                self.c_lon.setText(_dms_txt(lo_))
                self.c_out.clear()
                self.grid_to_geo()
                self.c_out.appendPlainText(f"\n(ค่าจาก{how} ของแปลงในแท็บ «เอกสารที่ดิน → หมุด» — ละติจูด ลองจิจูดคำนวณจาก "
                                           f"E N นี้ในพื้นหลักฐาน {dat_})")
            done = name
        if not done and (len(pegs) >= 3 or links):
            self._example_banner(i)
        return done

    EXAMPLE_TABS = ("วางโค้งราบ", "โค้งดิ่ง", "ข่ายงาน CPM", "ปรับแก้ลีสท์สแควร์", "โครงข่ายพิกัดราบ", "โดรน", "วัดบนภาพถ่าย",
                    "ธรณีฟิสิกส์", "หมุดดาวเทียม", "รังวัดที่ดิน")

    def _example_banner(self, i):
        """A tab the parcel does not fill (owner 1 Jan, tab by tab): say at its top that its numbers are an example."""
        name = self.tabs.tabText(i)
        if not any(name.startswith(t) for t in self.EXAMPLE_TABS):
            return
        sc = self.tabs.widget(i)
        w = sc.widget() if hasattr(sc, "widget") else None
        lay = w.layout() if w is not None else None
        if lay is None or getattr(w, "_example_banner", None) is not None:
            return
        lb = QLabel("ⓘ ตัวเลขในแท็บนี้เป็นตัวอย่างจากตำรา/มาตรฐาน ไม่ได้มาจากแปลงที่ดินในแท็บ «เอกสารที่ดิน → หมุด» — "
                    "ใส่ค่าที่วัดหรือออกแบบของงานจริงแทน")
        lb.setWordWrap(True)
        lb.setStyleSheet("background:#fff4cc; border:1px solid #e0b000; padding:4px;")
        try:
            if hasattr(lay, "insertRow"):
                lay.insertRow(0, lb)
            else:
                lay.insertWidget(0, lb)
        except Exception:                                  # noqa: BLE001
            return
        w._example_banner = lb

    def _traverse_from_parcel(self):
        """The traverse table from the parcel's pegs: the start at the first peg, the back-sight azimuth of the last
        side, at every peg the angle to the right from the back sight to the fore sight and the side's length."""
        import math as _m
        pegs = self.landdoc_pegs()
        pts = [(e, n) for _m_, e, n in pegs]
        k = len(pts)

        def az(a, b):
            return _m.degrees(_m.atan2(b[0] - a[0], b[1] - a[1])) % 360.0

        def dms(x):
            x = round(x * 3600.0)
            d, r = divmod(int(x), 3600)
            mi, se = divmod(r, 60)
            return f"{d} {mi:02d} {se:02d}"
        self.t_E.setValue(pts[0][0])
        self.t_N.setValue(pts[0][1])
        az_in = az(pts[-1], pts[0])
        self.t_az.setText(dms(az_in))
        self.t_tab.clearContents()
        self.t_tab.setRowCount(max(8, k + 1))
        for i in range(k):
            a_in = az(pts[i - 1], pts[i])
            a_out = az(pts[i], pts[(i + 1) % k])
            ang = (a_out - a_in - 180.0) % 360.0
            self.t_tab.setItem(i, 0, QTableWidgetItem(dms(ang)))
            self.t_tab.setItem(i, 1, QTableWidgetItem(f"{_m.dist(pts[i], pts[(i + 1) % k]):.3f}"))

    def _area_from_parcel(self):
        pegs = self.landdoc_pegs()
        self.a_tab.clearContents()
        self.a_tab.setRowCount(max(12, len(pegs) + 1))
        for r, (m, e, n) in enumerate(pegs):
            for c, t_ in enumerate((m, f"{e:.3f}", f"{n:.3f}")):
                self.a_tab.setItem(r, c, QTableWidgetItem(t_))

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
             "   ระวางย่อย:  " + " · ".join(f"1:{q:,} แผ่น {MP.land_part(*ind, q)}" for q in (2000, 1000, 500)),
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
        w = r["size"]
        self.m_E.setValue(r["E"] + w / 2)
        self.m_N.setValue(r["N"] + w / 2)
        t = [f"ระวางที่ดิน {r['no']}{' มาตราส่วน 1:4,000' if w == 2000 else ''} โซน {r['zone']}N — กว้างยาว {w:,} ม. ({w * w / 1600:,.2f} ไร่)"]
        for n, e, q in (("ซ้ายล่าง", 0, 0), ("ขวาล่าง", w, 0), ("ซ้ายบน", 0, w), ("ขวาบน", w, w)):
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

    def _tab_survey1(self, w):
        """งานสำรวจ 1 (owner 30 Dec, the vocational course book): scale, tape, precision, bearings, obstacle — each
        filled with the book's own example, so the answer reads against the book."""
        from PySide6.QtWidgets import QLineEdit
        v = QVBoxLayout(w)
        v.addWidget(QLabel("ค่าเริ่มต้นเป็นตัวอย่างในเอกสาร «งานสำรวจ 1» (รหัส 2106-2106) — แก้ตัวเลขแล้วกดคำนวณ"))
        f = QFormLayout()
        self.s1 = {}
        for key, label, val in (
                ("scale", "มาตราส่วน: ระยะบนแผนที่ (ซม.), ระยะจริง (ม.)", "7, 140"),
                ("tape", "เทปไม่ได้มาตรฐาน: ระยะที่วัด, ความยาวเทปจริง, ความยาวเทประบุ (ม.)", "278.520, 49.950, 50"),
                ("temp", "อุณหภูมิ: ระยะ (ม.), อุณหภูมิขณะวัด, อุณหภูมิมาตรฐานของเทป (°C), α ของเทป (/°C ตามคู่มือเทป)",
                 "278.520, 35, 20, "),
                ("prec", "ความละเอียดการวัด 2 ครั้ง (ม.)", "273.805, 273.682"),
                ("brg", "ภาคของทิศ (องศา) → มุมทิศ / ทิศกลับ", "60, 135, 210, 310"),
                ("ang", "มุมจากภาคของทิศ: ทิศหน้า, ทิศหลัง (คู่ละ 2 ค่า)", "140, 55, 60, 320"),
                ("next", "ภาคของทิศต่อไป: ภาคของทิศเริ่ม, มุม, มุม, …", "150, 115, 140, 110"),
                ("obs", "เลี่ยงสิ่งกีดขวาง: มุม α, BC, CD (ม.)", "50, 35.50, 35.50")):
            e_ = QLineEdit(val)
            self.s1[key] = e_
            f.addRow(label, e_)
        v.addLayout(f)
        b = QPushButton("คำนวณทั้งหมด")
        b.clicked.connect(lambda: _safe(self, self.survey1))
        v.addWidget(b)
        self.s1_out = _out()
        v.addWidget(self.s1_out)

    def survey1(self):
        from core import wanic_survey1 as V

        def nums(k):
            return [float(x) for x in self.s1[k].text().replace(" ", "").split(",") if x]

        def src(k):
            return f"  [ที่มา: งานสำรวจ 1 {V.PAGES[k]}]"
        o = []
        md, gd = nums("scale")[:2]
        o.append(f"มาตราส่วน RF = ระยะบนแผนที่ / ระยะจริง = {md:g} ซม. / ({gd:g} × 100) ซม. = 1 : {V.rf(md, gd):,.0f}"
                 + src("scale"))
        m, ta, tn = nums("tape")[:3]
        o.append(f"ระยะถูก = ระยะผิด × เทปผิด / เทปถูก = {m:,.3f} × {ta:g} / {tn:g} = {V.tape_true(m, ta, tn):,.3f} ม."
                 + src("tape"))
        tv = nums("temp")
        if len(tv) >= 4 and tv[3]:
            L, t, t0, al = tv[:4]
            ct = V.tape_temperature(L, t, t0, al)
            o.append(f"แก้อุณหภูมิ Ct = α (T − T₀) L = {al:.7f} × ({t:g} − {t0:g}) × {L:,.3f} = {ct:+.4f} ม. → {L + ct:,.4f} ม."
                     "  [ที่มา: α และ T₀ ตามคู่มือผู้ผลิตเทปที่ใช้ — เอกสารงานสำรวจ 1 ไม่ได้ให้ค่า]")
        else:
            o.append("แก้อุณหภูมิ: ใส่ค่า α และอุณหภูมิมาตรฐานจากคู่มือผู้ผลิตเทปที่ใช้ (เอกสารงานสำรวจ 1 ไม่ได้ให้ค่า "
                     "โปรแกรมจึงไม่ใส่ค่าแทน)")
        d1, d2 = nums("prec")[:2]
        r = V.precision(d1, d2)
        ok = "ละเอียด (1:10,000–1:30,000)" if r["ratio"] >= 10000 else "ธรรมดา (1:3,000–1:5,000)" if r["ratio"] >= 3000 else \
            "ต่ำกว่าเกณฑ์งานธรรมดา 1:3,000 — วัดใหม่"
        o.append(f"ความคลาดเคลื่อน = ผลต่าง / ระยะประมาณ = {r['diff']:.3f} / {r['approx']} = 1 : {r['ratio']:,} → {ok} · "
                 f"ค่าเฉลี่ย {r['mean']:,.3f} ม." + src("precision"))
        o.append("มุมทิศ (Bearing) และภาคของทิศกลับ: " + " · ".join(
            f"{a:g}° = {V.bearing(a)}, กลับ {V.back_azimuth(a):g}° = {V.bearing(V.back_azimuth(a))}" for a in nums("brg"))
                 + src("bearing"))
        a = nums("ang")
        o.append("มุม = ภาคของทิศหน้า (+360°) − ภาคของทิศหลัง: " + " · ".join(
            f"{a[i]:g}{' + 360' if a[i] < a[i + 1] else ''} − {a[i + 1]:g} = {V.angle_at(a[i], a[i + 1]):g}°"
            for i in range(0, len(a) - 1, 2)) + src("angle"))
        n_ = nums("next")
        az, seq = n_[0], []
        for ang in n_[1:]:
            nx = V.next_azimuth(az, ang)
            seq.append(f"{az:g} + {ang:g} {'−' if az + ang >= 180 else '+'} 180 = {nx:g}°")
            az = nx
        o.append("ภาคของทิศต่อไป = ภาคของทิศมา + มุม ± 180°: " + " → ".join(seq) + src("next"))
        al, bc, cd = (nums("obs") + [None])[:3]
        ob = V.obstacle(al, bc, cd)
        o.append(f"เลี่ยงสิ่งกีดขวาง: มุม BCD = 180° − 2α = {ob['angle_C']:g}° · BD = CD / sin B × sin C = "
                 f"{cd or bc:g} / sin {al:g}° × sin {ob['angle_C']:g}° = {ob['BD']:,.3f} ม." + src("obstacle"))
        o.append(f"ที่มา: {V.SOURCE}")
        self.s1_out.setPlainText("\n".join(o))
        return o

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
            off = [abs((s["mean"] - r["angle"] + 180) % 360 - 180) * 3600 for s in r["sets"]]
        else:
            r = FB.drdr(read)
            off = [abs(r["correction_sec"])] * 2
            lines.append(f"ชุดที่ 1 (A→B) {S.dms(r['raw'][0])} · ชุดที่ 2 (B→A) {S.dms(r['raw'][1])}")
            lines.append(f"ผลรวมคลาดเคลื่อนจาก 360°: {r['misclosure_sec']:+.2f}″ · ค่าแก้มุมละ "
                         f"{r['correction_sec']:+.2f}″")
        lines.append(f"มุมราบเวียนขวา A→B = {S.dms(r['angle'])}")
        if len(off) > 1:
            lines.append(f"แต่ละชุดต่างจากค่าเฉลี่ยมากสุด {max(off):.1f}″ · เกณฑ์หมุดหลักฐานแผนที่ กรมที่ดิน {SP.SET_SEC:g}″ (พ.ศ. 2547 ข้อ 45): "
                         + ("ผ่าน" if max(off) <= SP.SET_SEC + 1e-6 else "ไม่ผ่าน"))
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
        if self.t_cls.currentData() == "dol":
            lines += [f"  ⚠ {x} (ข้อ ๔)" for x in LS.check_line(r["length"], len(ang))]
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
        # owner 30 Dec (Contour.pdf step 3, without another program): the points and the contours to DXF
        self.p_ci = _num(0.05, 10, 2, 0.25, 0.05, " ม.")
        self.p_ci.setToolTip("ช่วงเส้นชั้นความสูง — เส้นหลัก (สีแดง มีค่ากำกับ) ทุก 4 ช่วง")
        row.addWidget(QLabel("ช่วงเส้นชั้นความสูง"))
        row.addWidget(self.p_ci)
        b3 = QPushButton("บันทึก DXF (จุด + ค่าระดับ + เส้นชั้นความสูง)…")
        b3.clicked.connect(lambda: _safe(self, self.points_dxf))
        row.addWidget(b3)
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

    def points_dxf(self, path=None):
        from core import wanic_survey1 as V
        if not self.p_res:
            self.points()
        if path is None:
            from PySide6.QtWidgets import QFileDialog
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกจุดสำรวจและเส้นชั้นความสูง", "contour.dxf", "DXF (*.dxf)")
            if not path:
                return None
        txt, info = V.points_dxf(self.p_res, self.p_ci.value())
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(txt)
        lv = info["levels"]
        self.p_out.appendPlainText(
            f"\nบันทึก DXF: {path}\nจุด {info['points']:,} จุด (ชั้น POINTS, PT_NAME, PT_LEVEL — ค่าระดับเป็น รทก.) · "
            f"พื้นผิวสามเหลี่ยม {info['triangles']:,} รูป · เส้นชั้นความสูง {info['contours']:,} เส้น"
            + (f" ระดับ {lv[0]:.2f}–{lv[-1]:.2f} ม. ทุก {self.p_ci.value():g} ม." if lv else "")
            + "\nเปิดใน AutoCAD ได้เลย — พิกัดเป็น E N จริง ทิศเหนือขึ้นบน"
            + "\nที่มาของขั้นตอน: ผูกค่าระดับเข้า รทก. ผ่านหมุด BM แล้วแปลงจุดเป็นแบบ CAD ตามเอกสาร «การทำงานสำรวจที่ดินเพื่อวางผัง"
              "โครงการ และการเขียน CONTOUR» · เส้นชั้นความสูงจากโครงข่ายสามเหลี่ยม (TIN) ประมาณค่าเชิงเส้นระหว่างจุดสำรวจ")
        return path, info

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
        off = LS.check_uav_plan(r["gsd"], self.u_ov.value(), self.u_sd.value())
        t.append("ระเบียบ UAV กรมที่ดิน พ.ศ. 2564 (แผนที่ 1:500): " + (" · ".join(off) if off else "GSD ส่วนซ้อน และส่วนเกยอยู่ในเกณฑ์"))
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

    # ---- measuring on photographs ------------------------------------------------------
    def _tab_photo(self, w):
        v = QVBoxLayout(w)

        def part(title, rows, button, run):
            t = QLabel(title)
            t.setWordWrap(True)
            v.addWidget(t)
            f = QFormLayout()
            v.addLayout(f)
            for name, x in rows:
                f.addRow(name, x)
            self._buttons(v, (button, run))
            out = QLabel()
            out.setWordWrap(True)
            out.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.addWidget(out)
            return out
        mm = dict(suffix=" มม.")
        self.ph_dd, self.ph_r, self.ph_H = _num(0, 1000, 3, 2.5, **mm), _num(0, 1000, 3, 85, **mm), _num(1, 20000, 2, 750, suffix=" ม.")
        self.ph_lean = part("<b>ความสูงวัตถุจากภาพเดียว</b> — ยอดและฐานต้องเห็นทั้งคู่และอยู่ในแนวดิ่งเดียวกัน เช่น อาคาร เสา ปล่อง",
                            (("ระยะเยื้องจากฐานถึงยอดบนภาพ d", self.ph_dd), ("ระยะจากจุดกลางภาพถึงยอด r", self.ph_r),
                             ("ความสูงบินเหนือฐานวัตถุ H", self.ph_H)), "คำนวณความสูงจากภาพเดียว", self.photo_lean)
        self.ph_pb, self.ph_dp = _num(0, 1000, 3, 92, **mm), _num(-1000, 1000, 3, 1.4, **mm)
        self.ph_H2 = _num(1, 20000, 2, 2295, suffix=" ม.")
        self.ph_pair = part("<b>ความสูงวัตถุจากภาพคู่สามมิติ</b> — h = H·dP / (Pb + dP)",
                            (("พารัลแลกซ์ที่ฐานวัตถุ Pb", self.ph_pb), ("ผลต่างพารัลแลกซ์ ยอด − ฐาน dP", self.ph_dp),
                             ("ความสูงบินเหนือฐานวัตถุ H", self.ph_H2)), "คำนวณความสูงจากภาพคู่", self.photo_pair)
        self.ph_x, self.ph_y = _num(-1000, 1000, 3, 45.975, **mm), _num(-1000, 1000, 3, 23.754, **mm)
        self.ph_f = _num(0.1, 1000, 3, 153.126, **mm)
        self.ph_E, self.ph_N, self.ph_Z0, self.ph_Z = (_num(-1e7, 1e7, 3, x, suffix=" ม.") for x in (4000, 2100, 2000, 250))
        self.ph_k = _num(-360, 360, 4, 0, suffix=" °")
        self.ph_pt = part("<b>พิกัดบนพื้นดินจากภาพถ่ายดิ่ง</b> — ใช้ได้เมื่อกล้องไม่เอียงและทราบระดับของจุด",
                          (("พิกัดบนภาพ x", self.ph_x), ("พิกัดบนภาพ y", self.ph_y), ("ความยาวโฟกัส f", self.ph_f),
                           ("จุดเปิดถ่าย E", self.ph_E), ("จุดเปิดถ่าย N", self.ph_N), ("จุดเปิดถ่าย ระดับ", self.ph_Z0),
                           ("ระดับของจุดบนพื้นดิน", self.ph_Z), ("มุมหมุนภาพ κ (ทวนเข็ม)", self.ph_k)),
                          "คำนวณพิกัดพื้นดิน", self.photo_point)
        self.ph_f2, self.ph_H3 = _num(0.1, 1000, 3, 153, **mm), _num(1, 20000, 2, 2295, suffix=" ม.")
        self.ph_b, self.ph_s = _num(0.1, 20000, 2, 1380, suffix=" ม."), _num(0.01, 1000, 2, 10, suffix=" ไมครอน")
        self.ph_acc = part("<b>ความถูกต้องที่คาดได้จากภาพคู่</b>",
                           (("ความยาวโฟกัส f", self.ph_f2), ("ความสูงบิน H", self.ph_H3), ("ระยะระหว่างจุดเปิดถ่าย b", self.ph_b),
                            ("σ ของการวัดพิกัดบนภาพ", self.ph_s)), "คำนวณความถูกต้อง", self.photo_accuracy)
        t = QLabel("<i>ที่มา: การรังวัดด้วยภาพดิจิทัล (ผศ. ดร. ไพศาล สันติธรรมนนท์) บทที่ 2 และ 4 · Aerial Photography and Image "
                   "Interpretation บทที่ 2 และ 6</i>")
        t.setWordWrap(True)
        v.addWidget(t)
        v.addStretch(1)

    def photo_lean(self):
        self.ph_lean.setText(f"ความสูงวัตถุ h = d·H / r = <b>{UA.lean_height(self.ph_dd.value(), self.ph_r.value(), self.ph_H.value()):,.2f} ม.</b>")

    def photo_pair(self):
        h = UA.parallax_height(self.ph_dp.value(), self.ph_pb.value(), self.ph_H2.value())
        self.ph_pair.setText(f"ความสูงวัตถุ h = <b>{h:,.2f} ม.</b>")

    def photo_point(self):
        E, N = UA.ground_point(self.ph_x.value(), self.ph_y.value(), self.ph_f.value(), self.ph_E.value(), self.ph_N.value(),
                               self.ph_Z0.value(), self.ph_Z.value(), self.ph_k.value())
        m = (self.ph_Z0.value() - self.ph_Z.value()) / self.ph_f.value() * 1000
        self.ph_pt.setText(f"E <b>{E:,.3f}</b> · N <b>{N:,.3f}</b> · มาตราส่วนภาพที่จุดนี้ 1:{m:,.0f}")

    def photo_accuracy(self):
        r = UA.stereo_accuracy(self.ph_f2.value(), self.ph_H3.value(), self.ph_b.value(), self.ph_s.value())
        self.ph_acc.setText(f"σ ทางราบ <b>±{r['xy']:.3f} ม.</b> · σ ทางดิ่ง <b>±{r['z']:.3f} ม.</b> · "
                            f"สูตรประมาณ 0.15 ‰ ของ H สำหรับจุดทั่วไป ±{r['z_rule']:.3f} ม.")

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

    def _tab_plane(self, w):
        v = QVBoxLayout(w)
        t = QLabel("<b>ปรับแก้โครงข่ายพิกัดราบ</b> — ระยะ มุม และอะซิมุท พร้อมกันด้วยลีสท์สแควร์ · ถ้าใช้พิกัด UTM ให้ทอนระยะ"
                   "เป็นระยะบนแผนที่ก่อน")
        t.setWordWrap(True)
        v.addWidget(t)
        self.pn_fix = _table(["จุด", "E (ม.)", "N (ม.)", "ทราบค่า / ประมาณ"], 20)
        self.pn_fix.setMaximumHeight(170)
        self._put(self.pn_fix, (("A", "1000.000", "1000.000", "ทราบค่า"), ("B", "1400.000", "1000.000", "ทราบค่า")))
        v.addWidget(self.pn_fix)
        t = QLabel("ชนิด: ระยะ · มุม · อะซิมุท — มุมวัดตามเข็มนาฬิกาจากจุดหลังไปจุดหน้า เขียนได้ทั้ง 45 30 15 และ 45.5042 · "
                   "σ ของระยะเป็น มม. ของมุมเป็นวินาที")
        t.setWordWrap(True)
        v.addWidget(t)
        self.pn_obs = _table(["ชนิด", "ตั้งกล้อง", "จุดหลัง (มุม)", "จุดหน้า", "ค่าที่วัด", "σ"], 200)
        self.pn_obs.setMinimumHeight(260)
        self._put(self.pn_obs, (("ระยะ", "A", "", "C", "316.232", 3), ("ระยะ", "B", "", "C", "424.261", 3),
                                ("มุม", "A", "C", "B", "71 33 58", 5), ("มุม", "B", "A", "C", "45 00 04", 5),
                                ("มุม", "C", "B", "A", "63 26 02", 5)))
        v.addWidget(self.pn_obs)
        self.pn_pts = self._result_table(["จุด", "E ปรับแก้ (ม.)", "N ปรับแก้ (ม.)", "σE (มม.)", "σN (มม.)", "วงรี a (มม.)",
                                          "b (มม.)", "อะซิมุทแกน a"])
        self._buttons(v, ("ปรับแก้โครงข่ายราบ", self.adjust_plane),
                      ("บันทึก CSV…", lambda: self._save_table(self.pn_pts, "พิกัดปรับแก้.csv")))
        self.pn_out = _out()
        self.pn_out.setMaximumHeight(90)
        v.addWidget(self.pn_out)
        self.pn_pts.setMinimumHeight(170)
        v.addWidget(self.pn_pts)
        self.pn_res = self._result_table(["ค่าที่วัด", "วัดได้", "ค่าแก้", "ปรับแก้แล้ว", "ค่าแก้มาตรฐาน"])
        self.pn_res.setMinimumHeight(220)
        v.addWidget(self.pn_res)

    def adjust_plane(self):
        fixed, rough = {}, {}
        for r, c in self._cells(self.pn_fix):
            if not c[0]:
                raise ValueError(f"ตารางจุด แถวที่ {r}: ต้องกรอกชื่อจุด")
            if c[0] in fixed or c[0] in rough:
                raise ValueError(f"จุด {c[0]} กรอกพิกัดซ้ำ")
            if c[3] not in ("", "ทราบค่า", "ประมาณ"):
                raise ValueError(f"ตารางจุด แถวที่ {r}: ช่องสุดท้ายต้องเป็น «ทราบค่า» หรือ «ประมาณ»")
            (rough if c[3] == "ประมาณ" else fixed)[c[0]] = tuple(self._floats(r, c[1:3]))
        obs = []
        for r, c in self._cells(self.pn_obs):
            try:
                val = float(c[4].replace(",", "")) if c[0] == AD.DIST else S.parse_angle(c[4])
            except ValueError:
                raise ValueError(f"ค่าที่วัดแถวที่ {r}: อ่านค่าที่วัดไม่ได้") from None
            obs.append((*c[:4], val, self._floats(r, c[5:])[0]))
        n = AD.plane_network(fixed, obs, rough)
        t = [f"ค่าที่วัด n = {n['n']} · ตัวไม่ทราบค่า u = {n['u']} · ค่าที่วัดเกิน r = {n['r']} · คำนวณซ้ำ {n['steps']} รอบ"]
        if n["r"]:
            t.append(f"σ₀ = {n['s0']:.2f}  (ใกล้ 1 แสดงว่าค่า σ ที่กรอกตรงกับผลการวัดจริง)")
            big = [self._sight(o) for o in n["obs"] if n["r"] > 1 and o["t"] and o["t"] > 3]
            if big:
                t.append("⚠ ค่าแก้มาตรฐานเกิน 3 ควรตรวจหรือวัดใหม่: " + ", ".join(big))
        else:
            t.append("⚠ ไม่มีค่าที่วัดเกิน จึงตรวจความผิดพลาดไม่ได้ — σ ของจุดมาจากค่าที่กรอกเท่านั้น")
        self.pn_out.setPlainText("\n".join(t))
        self._fill(self.pn_pts, [(k, f"{p['E']:,.4f}", f"{p['N']:,.4f}", *(["หมุดหลักฐาน", "-", "-", "-", "-"] if p["fixed"] else
                                  [*(f"{p[x] * 1000:.1f}" for x in ("sE", "sN", "a", "b")), f"{p['az']:.0f}°"]))
                                 for k, p in n["points"].items()])
        rows = []
        for o in n["obs"]:
            d = o["kind"] == AD.DIST
            show = (lambda x: f"{x:,.4f} ม.") if d else S.dms
            rows.append((self._sight(o), show(o["value"]), f"{o['v']:+.1f} " + ("มม." if d else "″"), show(o["adj"]),
                         "-" if o["t"] is None else f"{o['t']:.2f}"))
        self._fill(self.pn_res, rows)

    @staticmethod
    def _sight(o):
        return f"{o['kind']} " + (f"{o['from']}–{o['at']}–{o['to']}" if o["from"] else f"{o['at']} → {o['to']}")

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

    # ---- the Department of Lands' RTK regulation -----------------------------------------
    def _tab_dol(self, w):
        from PySide6.QtWidgets import QCheckBox
        v = QVBoxLayout(w)
        note = QLabel("ตรวจงานรังวัดเฉพาะรายตามระเบียบกรมที่ดิน: RTK GNSS Network พ.ศ. 2562 · เก็บรายละเอียดแปลง พ.ศ. 2542 · "
                      "สอบเขต แบ่งแยก รวมโฉนด พ.ศ. 2566\nกรอกหน้า 1–4 แล้วกด «คำนวณและตรวจ» · ตัวเลขในตารางเป็นตัวอย่างจากแบบท้ายระเบียบ")
        note.setWordWrap(True)
        v.addWidget(note)
        self._buttons(v, ("คำนวณและตรวจ", self.dol), ("บันทึกรายการคำนวณ PDF…", self.save_dol), ("ล้างตาราง", self.dol_clear))
        f = QFormLayout()
        self.d_zone = QComboBox()
        for z in S.THAI_ZONES:
            self.d_zone.addItem(f"โซน {z}", z)
        self.d_datum = QComboBox()
        self.d_datum.addItems(list(S.DATUMS))
        self.d_H = _num(-100, 3000, 3, 0, suffix=" ม.")
        self.d_info = QLineEdit()
        self.d_info.setPlaceholderText("เช่น แบ่งแยก โฉนดเลขที่ … ผู้รังวัด … วันที่ …")
        for t_, x in (("โซน UTM", self.d_zone), ("พื้นหลักฐาน", self.d_datum), ("ค่าระดับเฉลี่ย (H)", self.d_H), ("หัวรายงาน", self.d_info)):
            f.addRow(t_, x)
        v.addLayout(f)
        pages = QTabWidget()
        v.addWidget(pages, 1)
        lay = []
        for t_ in ("1 หมุดดาวเทียม", "2 ระยะคู่หมุด", "3 โยงยึดหลักเขต", "4 แปลงที่ดิน"):
            q = QWidget()
            pages.addTab(q, t_)
            lay.append(QVBoxLayout(q))

        def words(k, t_):
            x = QLabel(t_)
            x.setWordWrap(True)
            lay[k].addWidget(x)
        words(0, "หนึ่งแถวต่อการรับสัญญาณหนึ่งครั้ง หมุดละ 3 แถว ครั้งละไม่น้อยกว่า 60 วินาที · รวมหมุดตรวจสอบ (CHK) ที่รับก่อนเริ่มงาน")
        self.d_shots = _table(["หมุด", "N", "E", "PDOP", "RMS (ซม.)", "Fixed (ใช่/ไม่ใช่)", "วินาที"], 24)
        lay[0].addWidget(self.d_shots)
        g = QFormLayout()
        self.d_chk = QLineEdit()
        self.d_chk.setPlaceholderText("ชื่อหมุด, N ที่ทราบ, E ที่ทราบ")
        g.addRow("หมุดตรวจสอบ RTK Network", self.d_chk)
        lay[0].addLayout(g)
        words(1, "ระยะที่วัดบนพื้นดินระหว่างคู่หมุด เทียบกับระยะจากพิกัด (แบบ ร.ว.80 ข)")
        self.d_pairs = _table(["จากหมุด", "ไปหมุด", "ระยะที่วัดได้ (ม.)"], 8)
        lay[1].addWidget(self.d_pairs)
        self.d_short = QCheckBox("หัวหน้าฝ่ายรังวัดอนุญาตให้คู่หมุดห่างน้อยกว่า 100 ม. (ไม่น้อยกว่า 50 ม.)")
        lay[1].addWidget(self.d_short)
        words(2, "มุมตามเข็มนาฬิกาจากธงหลัง ระยะราบบนพื้นดิน (แบบ ร.ว.25 ง) · ตั้งกล้องที่หมุดลอยหรือจุดที่โยงไว้แถวก่อนหน้าได้ · "
                 "ใส่พิกัดเดิมเพื่อตรวจหลักเขต · «D งานเดิม» คือระยะจากหมุดดาวเทียมถึงหลักเขตในงานเดิม ว่าง = รับสัญญาณโดยตรง")
        self.d_ties = _table(["ตั้งกล้อง", "ธงหลัง", "หลักเขต", "มุม (° ′ ″)", "ระยะ (ม.)", "N เดิม", "E เดิม", "D งานเดิม"], 24)
        lay[2].addWidget(self.d_ties)
        words(3, "หลักเขตเรียงรอบแปลง · N, E เว้นว่างถ้าคำนวณไว้ในหน้า 1 หรือ 3 · ระยะที่วัดไปหลักถัดไปใช้ตรวจรอบแปลง")
        self.d_ring = _table(["หลักเขต", "N", "E", "ระยะที่วัดไปหลักถัดไป (ม.)"], 24)
        lay[3].addWidget(self.d_ring)
        g = QFormLayout()
        self.d_deed = QLineEdit()
        self.d_deed.setPlaceholderText("ไร่-งาน-ตารางวา เช่น 0-1-29.3")
        g.addRow("เนื้อที่ตามโฉนดเดิม", self.d_deed)
        self.d_parts = QLineEdit()
        self.d_parts.setPlaceholderText("ตร.ม. ที่คำนวณได้ เช่น แยก 1 = 200.15; แยก 2 = 150.40; คงเหลือ = 166.78")
        g.addRow("แบ่งแยก (ข้อ 13.3)", self.d_parts)
        lay[3].addLayout(g)
        self.d_out = QTextBrowser()
        self.d_out.setMinimumHeight(320)
        v.addWidget(self.d_out, 2)
        x = LS.example()
        self.d_H.setValue(x["H"])
        for t_, rows in ((self.d_shots, x["shots"]), (self.d_pairs, x["pairs"]), (self.d_ties, x["ties"]), (self.d_ring, x["ring"])):
            self._put(t_, rows)

    def dol_clear(self):
        for t_ in (self.d_shots, self.d_pairs, self.d_ties, self.d_ring):
            t_.clearContents()
        for x in (self.d_chk, self.d_deed, self.d_parts, self.d_info):
            x.clear()
        self.d_out.clear()

    @staticmethod
    def _rows(t):
        out = []
        for r in range(t.rowCount()):
            c = [(t.item(r, k).text().strip() if t.item(r, k) else "") for k in range(t.columnCount())]
            if any(c):
                out.append((r + 1, c))
        return out

    def dol(self) -> str:
        H, zone, datum = self.d_H.value(), self.d_zone.currentData(), self.d_datum.currentText()
        html, bad = [], []

        table, verdict = self._check_writers(html, bad)
        # 1 the satellite pegs
        groups = {}
        for r, c in self._rows(self.d_shots):
            N, E, pdop, rms, sec = self._floats(r, [c[1], c[2], c[3], c[4], c[6]])
            if not c[0] or c[5] not in ("ใช่", "ไม่ใช่"):
                raise ValueError(f"หน้า 1 แถวที่ {r}: ใส่ชื่อหมุด และ Fixed เป็น «ใช่» หรือ «ไม่ใช่»")
            groups.setdefault(c[0], []).append({"N": N, "E": E, "pdop": pdop, "rms": rms, "fixed": c[5] == "ใช่", "sec": sec})
        at, reach, rows, notes = {}, {}, [], []
        for name, shots in groups.items():
            k = LS.check_peg(name, shots)
            at[name], reach[name] = (k["N"], k["E"]), 0.0
            rows.append([name, f"{k['N']:,.3f}", f"{k['E']:,.3f}", k["times"], f"{k['d'] * 100:.1f}", verdict(name, k["why"])])
        if rows:
            table("หมุดดาวเทียม (ร.ว.80 ก)", ("หมุด", "N เฉลี่ย", "E เฉลี่ย", "ครั้ง", "ต่างกันมากสุด (ซม.)", "ผล"), rows)
        chk = self.d_chk.text().strip()
        if chk:
            c = [x.strip() for x in chk.replace(";", ",").split(",")]
            if len(c) != 3 or c[0] not in at:
                raise ValueError("หมุดตรวจสอบ: กรอก ชื่อหมุด, N, E โดยไม่ใส่จุลภาคในตัวเลข และต้องมีผลรับสัญญาณของหมุดนี้ในตารางหน้า 1")
            k = LS.check_known(tuple(self._floats("หมุดตรวจสอบ", c[1:])), at[c[0]])
            html.append(f"<p>ตรวจเครื่องรับที่หมุด {c[0]}: ต่างจากค่าที่ทราบ {k['d'] * 100:.1f} ซม. (เกณฑ์ ±4 ซม.) — "
                        + verdict(c[0], [] if k["passes"] else ["เครื่องรับคลาดเคลื่อนเกิน 4 ซม."]) + "</p>")
        elif rows:
            notes.append("ยังไม่ได้กรอกการตรวจเครื่องรับที่หมุดตรวจสอบ RTK Network (ข้อ ๗)")
        ring_rows = self._rows(self.d_ring)
        given = [tuple(self._floats(r, c[1:3])) for r, c in ring_rows if c[1] or c[2]]
        base = list(at.values()) or given
        if not base:
            raise ValueError("ยังไม่มีพิกัดหมุดดาวเทียมหรือหลักเขต")
        F = LS.factors(base, H, zone, datum)

        def find(name, page, r):
            if name not in at:
                raise ValueError(f"หน้า {page} แถวที่ {r}: ไม่พบพิกัดของ «{name}»")
            return at[name]
        # 2 the pairs
        rows = []
        for r, c in self._rows(self.d_pairs):
            k = LS.check_pair(find(c[0], 2, r), find(c[1], 2, r), self._floats(r, c[2:3])[0], F["CK"], self.d_short.isChecked())
            rows.append([f"{c[0]} – {c[1]}", f"{k['grid']:,.3f}", f"{k['ground']:,.3f}", f"{k['measured']:,.3f}", f"{k['diff']:.3f}",
                         f"{k['allow']:.3f}", verdict(f"{c[0]}–{c[1]}", k["why"])])
        if rows:
            table("ระยะคู่หมุด (ร.ว.80 ข)", ("คู่หมุด", "ระยะกริด", "ระยะจริง", "ระยะที่วัด", "ต่าง", "ยอมรับ", "ผล"), rows)
        # 3 the ties
        rows, checks = [], []
        for r, c in self._rows(self.d_ties):
            st, bs = find(c[0], 3, r), find(c[1], 3, r)
            if not c[2] or c[2] in at:
                raise ValueError(f"หน้า 3 แถวที่ {r}: ชื่อหลักเขตว่างหรือซ้ำกับจุดที่มีแล้ว")
            s = self._floats(r, c[4:5])[0]
            k = LS.tie(st, bs, S.parse_angle(c[3]), s, F["CK"])
            at[c[2]], reach[c[2]] = (k["N"], k["E"]), reach[c[0]] + s
            rows.append([f"{c[0]} → {c[2]}", S.dms(k["az"]), f"{s:,.3f}", f"{k['grid']:,.3f}", f"{k['dN']:,.3f}", f"{k['dE']:,.3f}",
                         f"{k['N']:,.3f}", f"{k['E']:,.3f}", verdict(c[2], LS.tie_faults(s, k["base"]))])
            if c[5] or c[6]:
                old = tuple(self._floats(r, c[5:7]))
                q = LS.check_old(at[c[2]], old, reach[c[2]], self._floats(r, c[7:8])[0] if c[7] else 0.0)
                checks.append([c[2], f"{old[0]:,.3f}", f"{old[1]:,.3f}", f"{q['d'] * 100:.1f}", f"{q['allow'] * 100:.1f}",
                               "ใช้พิกัดเดิม" if q["passes"] else verdict(c[2], ["พิกัดต่างจากเดิมเกินเกณฑ์ ต้องตรวจสอบ"])])
        if rows:
            table("โยงยึดหลักเขต (ร.ว.25 ง)", ("จาก → หลักเขต", "ภาคของทิศ", "ระยะที่วัด", "ระยะปรับแก้", "ระยะตั้ง", "ระยะราบ", "N", "E", "ผล"), rows)
        if checks:
            table("ตรวจพิกัดหลักเขตเดิม (ข้อ ๑๔)", ("หลักเขต", "N เดิม", "E เดิม", "ต่าง (ซม.)", "เกณฑ์ (ซม.)", "ผล"), checks)
        # 4 the parcel
        if ring_rows:
            pts = [(c[0] or str(r), *(self._floats(r, c[1:3]) if c[1] or c[2] else find(c[0], 4, r))) for r, c in ring_rows]
            a = LS.area(pts, F["CK"])
            rows = [[pts[0][0], "", f"{pts[0][1]:,.3f}", f"{pts[0][2]:,.3f}", "", ""]]
            rows += [[n, f"{dN:,.3f}", f"{N:,.3f}", f"{E:,.3f}", f"{e2:,.3f}", f"{p:,.3f}"] for n, dN, N, E, e2, p, _s in a["rows"]]
            table("คำนวณเนื้อที่ (ร.ว.25 จ)", ("หลักเขต", "ต่างเหนือ", "N", "E", "ผลบวก E", "ผลคูณ"), rows)
            html.append(f"<p>เนื้อที่ในระบบ ยู ที เอ็ม {a['grid']:,.3f} ตร.ม. ÷ (C² × K²) = <b>{a['ground']:,.3f} ตร.ม. = {a['text']}</b></p>")
            rows = []
            for (r, c), n0, row in zip(ring_rows, pts, a["rows"]):
                if c[3]:
                    s, e = self._floats(r, c[3:4])[0], 0.0
                    if s <= 0:
                        raise ValueError(f"หน้า 4 แถวที่ {r}: ระยะต้องมากกว่า 0")
                    e = LS.side_allowance(s)
                    d = abs(s - row[6])
                    rows.append([f"{n0[0]} – {row[0]}", f"{row[6]:,.3f}", f"{s:,.3f}", f"{d:.3f}", f"{e:.3f}",
                                 verdict(f"{n0[0]}–{row[0]}", [] if d <= e else ["ระยะรอบแปลงเกินเกณฑ์"])])
            if rows:
                table("ตรวจระยะรอบแปลง", ("ด้าน", "จากพิกัด", "ที่วัดได้", "ต่าง", "เกณฑ์", "ผล"), rows)
            if len(rows) < len(pts):
                notes.append("ยังวัดระยะรอบแปลงไม่ครบทุกด้าน (ระเบียบ พ.ศ. ๒๕๖๖ ข้อ ๒๖)")
            deed = self._lr_deed_m2(self.d_deed.text())
            if deed:
                q = LS.check_deed(a["ground"], deed)
                html.append(f"<p>เทียบเนื้อที่เดิม {LS.official_area(deed)}: ต่าง {q['diff'] / 4:+,.2f} ตารางวา เกณฑ์ ±{q['allow'] / 4:,.2f} ตารางวา — "
                            + ("ไม่เกินเกณฑ์ ถือว่าเนื้อที่เดิมถูกต้อง" if q["passes"] else verdict("เนื้อที่", ["ต่างจากเดิมเกินเกณฑ์"])) + "</p>")
            parts = []
            for t_ in filter(None, (x.strip() for x in self.d_parts.text().split(";"))):
                n, _eq, m2 = t_.rpartition("=")
                parts.append((n.strip() or f"แปลงที่ {len(parts) + 1}", self._floats("แบ่งแยก", [m2.strip()])[0]))
            if parts:
                q = LS.divide(a["ground"], parts)
                rows = [[n, f"{m2:,.3f}", LS.official_area(m2), LS.official_area(u), verdict(n, [] if ok else ["ต่างจากที่คำนวณได้เกินเกณฑ์"])]
                        for n, m2, u, ok in q["rows"]]
                same = abs(q["sum"] - q["whole"]) < .01
                rows.append(["รวม", f"{sum(p[1] for p in parts):,.3f}", "", LS.official_area(q["sum"]),
                             verdict("ผลรวมแปลงแยก", [] if same else [f"ไม่เท่าแปลงรวม {LS.official_area(q['whole'])}"])])
                table("แบ่งแยก: ผลรวมต้องเท่าแปลงรวม (ข้อ ๑๓.๓)", ("แปลง", "ตร.ม. ที่คำนวณได้", "ปัดเศษ", "เนื้อที่ที่ใช้", "ผล"), rows)
        top = f"<p>C = {F['C']:.6f} · K = {F['K']:.6f} · C × K = {F['CK']:.6f} · โซน {zone} · {datum}</p>"
        out = self._check_summary(bad) + "".join(f"<p>ยังขาด: {x}</p>" for x in notes) + top + "".join(html)
        self.d_out.setHtml(out)
        return out

    @staticmethod
    def _check_writers(html, bad):
        """table(title, heads, rows) adds to ``html``; verdict(name, faults) gives the words of a result, faults kept in ``bad``."""
        def table(title, heads, rows):
            html.append(f"<h3>{title}</h3><table border='1' cellpadding='3' cellspacing='0' width='100%'><thead><tr>"
                        + "".join(f"<th>{h}</th>" for h in heads) + "</tr></thead>"
                        + "".join("<tr>" + "".join(f"<td align='{'left' if isinstance(c, str) and not c.lstrip('+-')[:1].isdigit() else 'right'}'>{c}</td>"
                                                   for c in row) + "</tr>" for row in rows) + "</table>")

        def verdict(name, why):
            bad.extend(f"{name}: {x}" for x in why)
            return "ผ่าน" if not why else "<b><font color='#B42318'>ไม่ผ่าน</font></b> " + " · ".join(why)
        return table, verdict

    @staticmethod
    def _check_summary(bad):
        return ("<p><b><font color='#1F7A4D'>รายการที่กรอกผ่านเกณฑ์ทุกข้อ</font></b></p>" if not bad else
                f"<p><b><font color='#B42318'>ไม่ผ่าน {len(bad)} ข้อ</font></b></p><ul>" + "".join(f"<li>{x}</li>" for x in bad) + "</ul>")

    def save_dol(self, path=None):
        self._save_check(self.dol(), "รายการคำนวณและตรวจงานรังวัดที่ดิน", self.d_info.text(), f"{LS.RTK} (แก้ไขโดยฉบับที่ ๒ พ.ศ. ๒๕๖๖) · {LS.DETAIL} · {LS.DEED}",
                         ("โยงยึดหลักเขต", "คำนวณเนื้อที่"), "รายการคำนวณรังวัดที่ดิน.pdf", path)

    def _save_check(self, body, title, info, laws, breaks, name, path):
        from html import escape

        from PySide6.QtCore import QMarginsF
        from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
        from PySide6.QtWidgets import QFileDialog
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกรายการคำนวณ", name, "PDF (*.pdf)")
        if not path:
            return
        for t_ in breaks:                                               # a new page, so that no table loses its heading
            body = body.replace("<h3>" + t_, "<h3 style='page-break-before:always'>" + t_)
        who = self.lr_info["engineer"].text().strip(), self.lr_info["qualification"].text().strip()
        wr = QPdfWriter(path)
        wr.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter))
        wr.setResolution(150)
        doc = QTextDocument()
        doc.setHtml("<style>body{font-family:'TH Sarabun New','TH SarabunPSK','Laksaman','Tahoma','Loma';font-size:11pt}</style>"
                    f"<h2>{title}</h2><p>{escape(info)}</p>{body}"
                    f"<p>อ้างอิง: {laws}</p>"
                    "<p>เครื่องมือช่วยคำนวณ — งานราชการต้องใช้โปรแกรมและแบบพิมพ์ที่กรมที่ดินรับรอง</p>"
                    f"<p align='right'>ผู้คำนวณ {escape(who[0])}<br>{escape(who[1])}</p>")
        doc.print_(wr)

    # ---- the Department of Lands' satellite pegs, regulation of 2553 ---------------------
    def _tab_peg(self, w):
        v = QVBoxLayout(w)
        note = QLabel("ตรวจงานหมุดหลักฐานแผนที่โดยระบบดาวเทียม: Static · Rapid Static · RTK · ภาคของทิศ ตามระเบียบกรมที่ดิน พ.ศ. 2553 และ พ.ศ. 2547\n"
                      "กรอกเฉพาะหน้าที่ใช้ ตารางที่ว่างจะข้ามไป · ตัวเลขในตารางเป็นตัวอย่าง")
        note.setWordWrap(True)
        v.addWidget(note)
        self._buttons(v, ("คำนวณและตรวจ", self.peg), ("บันทึกรายการคำนวณ PDF…", self.save_peg), ("ล้างตาราง", self.peg_clear))
        pages = QTabWidget()
        v.addWidget(pages, 1)
        lay = []
        for t_ in ("1 การรับสัญญาณ", "2 ตรวจสถานีฐาน", "3 หมุด 3 หมุด", "4 ภาคของทิศ", "5 รูปปิดบรรจบ", "6 รหัสหมุด",
                   "7 หมุดเดิม", "8 ดาว / ดวงอาทิตย์", "9 แผนเวลา"):
            q = QWidget()
            pages.addTab(q, t_)
            lay.append(QVBoxLayout(q))

        def words(k, t_):
            x = QLabel(t_)
            x.setWordWrap(True)
            lay[k].addWidget(x)
        f = QFormLayout()
        lay[0].addLayout(f)
        self.pg_method = QComboBox()
        for k, m in SP.METHODS.items():
            self.pg_method.addItem(m["name"], k)
        f.addRow("วิธีรับสัญญาณ", self.pg_method)
        self.pg_km = _num(0.001, 1000, 3, 4.2, suffix=" กม.")
        f.addRow("ความยาวเส้นฐาน", self.pg_km)
        self.pg_val = {}
        for k, x in (("freq", 2), ("sats", 8), ("mask", 15), ("rate", 15), ("minutes", 60), ("gdop", 3.2), ("times", 2), ("gap", 60), ("ctrl_h", 3),
                     ("ctrl_v", 4), ("lines", 3), ("sd", .012), ("res_h", .035), ("res_v", .06)):
            label, unit, _w = SP.FIELDS[k]
            self.pg_val[k] = _num(0, 100000, 3 if unit == "ม." else 1 if k in ("gdop", "minutes", "rate", "mask") else 0, x, suffix=f" {unit}".rstrip())
            f.addRow(label, self.pg_val[k])
        self.pg_fixed = QComboBox()
        self.pg_fixed.addItems(["Fixed", "ไม่ใช่ Fixed"])
        f.addRow("ผลการคำนวณพิกัด", self.pg_fixed)
        words(1, "ตรวจค่าพิกัดสถานีฐานกับหมุดอื่นที่ทราบค่า · ชนิดหมุดเว้นว่างได้ถ้ารหัสถูกตามระเบียบ หรือใส่ Static, Rapid Static, RTK, หมุดพยาน")
        self.pg_base = _table(["หมุดตรวจสอบ", "ชนิด", "N ที่ทราบ", "E ที่ทราบ", "N ที่วัดได้", "E ที่วัดได้"], 8)
        lay[1].addWidget(self.pg_base)
        g = QFormLayout()
        lay[2].addLayout(g)
        self.pg_use = QComboBox()
        for k, x in SP.SPACING.items():
            self.pg_use.addItem(f"{x[0]} (ไม่น้อยกว่า {x[2]:g} ม.)", k)
        self.pg_use.setCurrentIndex(2)
        self.pg_zone = QComboBox()
        for z in S.THAI_ZONES:
            self.pg_zone.addItem(f"โซน {z}", z)
        self.pg_datum = QComboBox()
        self.pg_datum.addItems(list(S.DATUMS))
        self.pg_H = _num(-100, 3000, 3, 0, suffix=" ม.")
        for t_, x in (("ใช้งาน", self.pg_use), ("โซน UTM", self.pg_zone), ("พื้นหลักฐาน", self.pg_datum), ("ค่าระดับเฉลี่ย (H)", self.pg_H)):
            g.addRow(t_, x)
        words(2, "หมุดเรียงรอบสามเหลี่ยม · มุมภายในและระยะบนพื้นดินที่วัดด้วยกล้อง ใช้ตรวจกับค่าจากพิกัด (ร.ว.75 ก) เว้นว่างได้")
        self.pg_tri = _table(["หมุด", "N", "E", "มุมที่วัดได้ (° ′ ″)", "ระยะที่วัดไปหมุดถัดไป (ม.)"], 3)
        lay[2].addWidget(self.pg_tri)
        words(3, "พิกัดจากการรับสัญญาณ 2 ช่วงเวลา แถวละหนึ่งช่วง เรียงเป็นคู่ (ร.ว.78 ก)")
        self.pg_az = _table(["จาก → ไป", "N จาก", "E จาก", "N ไป", "E ไป"], 8)
        lay[3].addWidget(self.pg_az)
        words(4, "เวกเตอร์เส้นฐานเรียงตามทางเดินรอบรูปปิด (ม.)")
        self.pg_loop = _table(["เส้นฐาน", "ΔX", "ΔY", "ΔZ"], 12)
        lay[4].addWidget(self.pg_loop)
        words(5, "พิมพ์รหัสหมุดเพื่ออ่านชนิดและจังหวัด คั่นด้วยจุลภาค")
        self.pg_code = QLineEdit("D10053, D11145/1, T5900001, V0800001, E020001")
        lay[5].addWidget(self.pg_code)
        lay[5].addStretch(1)
        words(6, "ตรวจหมุดหลักฐานแผนที่เดิมก่อนใช้ออกหรือเข้าบรรจบ (ระเบียบ พ.ศ. 2547 ข้อ 48: มุม 30″ ระยะ 1:10,000)")
        self.pg_old = _table(["หมุด", "มุมเดิม (° ′ ″)", "มุมที่วัดได้", "ระยะเดิม (ม.)", "ระยะที่วัดได้"], 8)
        lay[6].addWidget(self.pg_old)
        self.pg_body = QComboBox()
        for k, x in SP.ASTRO.items():
            self.pg_body.addItem(f"{x[0]} (ไม่เกิน {x[1]:g}″ ไม่น้อยกว่า {x[2]} {'หน้า' if k == 'star' else 'ชุด'})", k)
        self.pg_body.setCurrentIndex(1)
        g = QFormLayout()
        g.addRow("รังวัดจาก", self.pg_body)
        lay[7].addLayout(g)
        words(7, "ภาคของทิศที่คำนวณได้ แถวละหนึ่งหน้า (ดาว) หรือหนึ่งชุด (ดวงอาทิตย์) · งานดาวใช้คอลัมน์แรก (พ.ศ. 2547 ข้อ 43–44)")
        self.pg_astro = _table(["ดาว หรือภาคเช้า (° ′ ″)", "ภาคบ่าย (° ′ ″)"], 32)
        self.pg_astro.setColumnWidth(0, 200)
        lay[7].addWidget(self.pg_astro)
        words(8, "จำนวนวันทำการอย่างช้าตามปริมาณงานขั้นต่ำของกรมที่ดิน (พ.ศ. 2547 ข้อ 36–42) ใช้ประมาณเวลางาน")
        g = QFormLayout()
        lay[8].addLayout(g)
        self.pg_work = {}
        for k, x in SP.WORK.items():
            self.pg_work[k] = _num(0, 100000, 2 if k == "km" else 0, 0, suffix=f" {x[1]}")
            g.addRow(f"{x[0]} (วันละ {x[2]:g})", self.pg_work[k])
        self.pg_party = _num(1, 100, 0, 1, suffix=" หน่วย")
        g.addRow("จำนวนหน่วยสำรวจ", self.pg_party)
        lay[8].addStretch(1)
        self.pg_out = QTextBrowser()
        self.pg_out.setMinimumHeight(320)
        v.addWidget(self.pg_out, 2)
        self.pg_method.currentIndexChanged.connect(self._peg_method)
        self._peg_method()
        x = SP.example()
        self.pg_zone.setCurrentIndex(S.THAI_ZONES.index(x["zone"]))
        self.pg_datum.setCurrentText(x["datum"])
        self.pg_H.setValue(x["H"])
        for t_, rows in ((self.pg_base, x["base"]), (self.pg_tri, x["pegs"]), (self.pg_az, x["azimuth"]), (self.pg_loop, x["loop"]),
                         (self.pg_old, x["old"]), (self.pg_astro, x["astro"])):
            self._put(t_, rows)

    def _peg_method(self):
        k = self.pg_method.currentData()
        on = SP.fields(k)
        for n, x in self.pg_val.items():
            x.setEnabled(n in on)
        self.pg_fixed.setEnabled(bool(SP.METHODS[k].get("fixed")))

    def peg_clear(self):
        for t_ in (self.pg_base, self.pg_tri, self.pg_az, self.pg_loop, self.pg_old, self.pg_astro):
            t_.clearContents()
        for x in self.pg_work.values():
            x.setValue(0)
        self.pg_code.clear()
        self.pg_out.clear()

    def peg(self) -> str:
        html, bad = [], []
        table, verdict = self._check_writers(html, bad)
        m, km = self.pg_method.currentData(), self.pg_km.value()
        M = SP.METHODS[m]
        rows = [[a, b, c, verdict(a, [] if ok else [f"{b} ({c})"])]
                for a, b, c, ok in SP.check_session(m, km, {k: x.value() for k, x in self.pg_val.items()}, self.pg_fixed.currentIndex() == 0)]
        table(f"การรับสัญญาณ {M['name']}", ("รายการ", "ค่าที่ใช้", "เกณฑ์", "ผล"), rows)
        html.append(f"<p>เส้นฐาน {km:g} กม. เครื่องรับต้องคลาดเคลื่อนไม่เกิน ±({M['mm']} มม. + 1 ppm) = ±{SP.receiver_error(m, km) * 1000:.1f} มม. "
                    f"({M['page']})</p>")
        rows, kinds = [], {t_: k for k, t_ in SP.KIND_TH.items()}
        for r, c in self._rows(self.pg_base):
            if c[1] and c[1] not in kinds:
                raise ValueError(f"หน้า 2 แถวที่ {r}: ชนิดหมุดใช้ {', '.join(kinds)}")
            n = self._floats(r, c[2:6])
            k = SP.check_base(c[0], n[:2], n[2:], kinds.get(c[1], ""))
            rows.append([c[0], SP.KIND_TH[k["kind"]], f"{n[2] - n[0]:+.3f}", f"{n[3] - n[1]:+.3f}", f"{k['d']:.3f}", f"{k['limit']:.2f}",
                         verdict(c[0], [] if k["passes"] else [f"ต่างจากค่าที่ทราบ {k['d']:.3f} ม."])])
        if rows:
            table("ตรวจสถานีฐาน", ("หมุดตรวจสอบ", "ชนิด", "ΔN", "ΔE", "ต่างทางราบ (ม.)", "เกณฑ์ (ม.)", "ผล"), rows)
        given = self._rows(self.pg_tri)
        if given:
            pegs = [(c[0] or str(r), *self._floats(r, c[1:3]), S.parse_angle(c[3]) if c[3] else None, self._floats(r, c[4:5])[0] if c[4] else None)
                    for r, c in given]
            zone, datum = self.pg_zone.currentData(), self.pg_datum.currentText()
            F = LS.factors([p[1:3] for p in pegs], self.pg_H.value(), zone, datum)
            least = SP.SPACING[self.pg_use.currentData()][2]
            rows = []
            for k, p in zip(SP.triangle(pegs, F["CK"], least), pegs):
                rows.append([f"{k['name']} → {k['next']}", f"{p[1]:,.3f}", f"{p[2]:,.3f}", S.dms(k["az"]), f"{k['ground']:,.3f}",
                             f"{k['d_dist']:+.3f}" if "d_dist" in k else "", S.dms(k["angle"]), f"{k['d_sec']:+.1f}″" if "d_sec" in k else "",
                             verdict(k["name"], k["why"])])
            table("หมุดดาวเทียม 3 หมุด (ร.ว.75 ก)", ("จาก → ไป", "N", "E", "ภาคของทิศ", "ระยะราบ", "วัดต่าง (ม.)", "มุมที่คำนวณได้", "วัดต่าง", "ผล"), rows)
            html.append(f"<p>C = {F['C']:.9f} · K เฉลี่ย = {F['K']:.9f} · โซน {zone} · {datum} · เกณฑ์ระยะ 1:5,000 มุม 30″</p>")
        given = self._rows(self.pg_az)
        if len(given) % 2:
            raise ValueError("หน้า 4: ภาคของทิศต้องมี 2 ช่วงเวลาต่อหนึ่งคู่หมุด")
        rows = []
        for (r1, a), (r2, b) in zip(given[::2], given[1::2]):
            if a[0] != b[0]:
                raise ValueError(f"หน้า 4 แถวที่ {r1} และ {r2}: ต้องเป็นคู่หมุดเดียวกัน")
            p, q = self._floats(r1, a[1:5]), self._floats(r2, b[1:5])
            if p[:2] == p[2:] or q[:2] == q[2:]:
                raise ValueError(f"หน้า 4 แถวที่ {r1}–{r2}: หมุดต้นทางกับปลายทางมีพิกัดเดียวกัน")
            k = SP.check_azimuth((p[:2], p[2:]), (q[:2], q[2:]))
            rows.append([a[0], S.dms(k["first"]), S.dms(k["second"]), f"{k['sec']:.1f}″", "20″", S.dms(k["mean"]),
                         verdict(a[0], [] if k["passes"] else [f"ภาคของทิศต่างกัน {k['sec']:.1f}″"])])
        if rows:
            table("ภาคของทิศจากการรับสัญญาณ 2 ช่วงเวลา", ("จาก → ไป", "ช่วงที่ 1", "ช่วงที่ 2", "ต่าง", "เกณฑ์", "เฉลี่ย", "ผล"), rows)
        given = self._rows(self.pg_loop)
        if given:
            k = SP.loop([self._floats(r, c[1:4]) for r, c in given])
            x, y, z = k["miss"]
            table("รูปปิดบรรจบ", ("เส้นฐาน", "ความยาวรวม (ม.)", "ผลรวม ΔX", "ΔY", "ΔZ", "ความคลาดเคลื่อน", "เกณฑ์", "ผล"),
                  [[f"{len(given)} เส้น", f"{k['length']:,.3f}", f"{x:.3f}", f"{y:.3f}", f"{z:.3f}",
                    f"1:{k['ratio']:,.0f}" if k["e"] else "0", "1:100,000", verdict("รูปปิด", [] if k["passes"] else [f"บรรจบ 1:{k['ratio']:,.0f}"])]])
        rows = []
        for c in filter(None, (x.strip() for x in self.pg_code.text().split(","))):
            k = SP.decode(c)
            rows.append([c, k["text"], k["province"] or "–", "ถูกต้อง"] if k else [c, "–", "–", verdict(c, ["รหัสไม่ตรงตามระเบียบ"])])
        if rows:
            table("รหัสหมุด (ภาคผนวก ข)", ("รหัส", "ชนิด", "จังหวัด", "ผล"), rows)
        rows = []
        for r, c in self._rows(self.pg_old):
            d0, d1 = self._floats(r, c[3:5])
            k = SP.check_old_pegs(S.parse_angle(c[1]), S.parse_angle(c[2]), d0, d1)
            rows.append([c[0] or str(r), f"{k['sec']:+.1f}″", f"{k['d']:+.3f}", f"1:{k['ratio']:,.0f}" if k["d"] else "ตรงกัน",
                         verdict(c[0] or str(r), [] if k["passes"] else ["ห้ามใช้เป็นหมุดออกหรือเข้าบรรจบ"])])
        if rows:
            table("หมุดหลักฐานแผนที่เดิม (พ.ศ. ๒๕๔๗ ข้อ ๔๘)", ("หมุด", "มุมต่าง (30″)", "ระยะต่าง (ม.)", "ระยะ (1:10,000)", "ผล"), rows)
        given = self._rows(self.pg_astro)
        if given:
            body = self.pg_body.currentData()
            k = SP.check_astro(body, *[[S.parse_angle(c[i]) for _r, c in given if c[i]] for i in range(1 if body == "star" else 2)])
            table(f"ภาคของทิศจาก{SP.ASTRO[body][0]} (พ.ศ. ๒๕๔๗ ข้อ ๔๓–๔๔)", ("ช่วง", "จำนวน", "เฉลี่ย", "ความคลาดเคลื่อนคาดคะเน", "เกณฑ์"),
                  [[x["name"], x["n"], S.dms(x["mean"]), f"{x['pe']:.2f}″", f"{k['limit']:g}″"] for x in k["rows"]])
            html.append("<p>" + (f"ภาคเช้ากับภาคบ่ายต่างกัน {k['noon']:.1f}″ (เกณฑ์ 60″) — " if k["noon"] is not None else "")
                        + verdict("ภาคของทิศทางดาราศาสตร์", k["why"]) + "</p>")
        work = {n: x.value() for n, x in self.pg_work.items()}
        if any(work.values()):
            k = SP.working_days(work, int(self.pg_party.value()))
            table("แผนเวลา (พ.ศ. ๒๕๔๗ ข้อ ๓๖–๔๒)", ("งาน", "ปริมาณ", "ขั้นต่ำต่อวัน", "วันทำการ"),
                  [[SP.WORK[n][0], f"{x:g} {SP.WORK[n][1]}", f"{SP.WORK[n][2]:g}", f"{k['share'][n]:.2f}"] for n, x in work.items() if x])
            html.append(f"<p>{self.pg_party.value():.0f} หน่วย ใช้เวลาไม่เกิน <b>{k['days']} วันทำการ</b> "
                        "(เส้นโครงงานใช้ค่าที่มากกว่าระหว่างจำนวนหมุดกับระยะทาง)</p>")
        out = self._check_summary(bad) + "".join(html)
        self.pg_out.setHtml(out)
        return out

    def save_peg(self, path=None):
        self._save_check(self.peg(), "รายการตรวจงานหมุดหลักฐานแผนที่โดยระบบดาวเทียม", "", f"{SP.LAW} · {SP.PEG_WORK}",
                         ("ตรวจสถานีฐาน", "ภาคของทิศจากการ", "หมุดหลักฐานแผนที่เดิม"),
                         "รายการตรวจหมุดดาวเทียม.pdf", path)

    # ---- the client's report on a parcel ----------------------------------------------
    LR_INFO = (("project", "ชื่องาน / ชื่อแปลง", ""), ("client", "จัดทำสำหรับ (ลูกค้า)", ""), ("place", "ที่ตั้ง (ตำบล อำเภอ จังหวัด)", ""),
               ("deed_no", "เอกสารสิทธิ / เลขที่ดิน", ""), ("date", "วันที่สำรวจ", ""), ("bench", "ระดับอ้างอิง (หมุด BM)", ""),
               ("method", "วิธีและเครื่องมือสำรวจ", ""), ("accuracy", "ความถูกต้องที่ตรวจได้", ""), ("note", "หมายเหตุ", ""),
               ("engineer", "ผู้สำรวจ", "นายเวนิช ธัมมะวงษ์"), ("qualification", "คุณวุฒิ", "วิศวกรสำรวจ"),
               ("licence", "เลขที่ใบอนุญาต (ถ้ามี)", ""), ("phone", "โทรศัพท์", ""), ("contact", "ช่องทางติดต่ออื่น", ""))
    LR_KEEP = ("engineer", "qualification", "licence", "phone", "contact", "method")

    def _tab_land(self, w):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QCheckBox

        from core import wanic_land_report_pdf as LP
        v = QVBoxLayout(w)
        note = QLabel("รายงาน PDF สำหรับลูกค้า: ที่ตั้ง แนวเขต พิกัด N E Z ความสูง ความลาดเอียง ทิศทางน้ำ รูปตัด งานดิน และงานที่ทำต่อได้ "
                      "— กรอก 3 หน้าด้านล่างแล้วกด «บันทึกรายงาน PDF…» · ช่องที่เว้นว่างจะไม่พิมพ์ลงรายงาน")
        note.setWordWrap(True)
        v.addWidget(note)
        self._buttons(v, ("คำนวณ", self.land), ("บันทึกรายงาน PDF…", self.save_land))
        self._buttons(v, ("เปิดงาน…", self.lr_open_job), ("บันทึกงาน…", self.lr_save_job), ("ใส่แปลงตัวอย่าง", self.lr_example))
        pages = QTabWidget()
        v.addWidget(pages, 1)
        a, b, c = QWidget(), QWidget(), QWidget()
        for t_, q in (("1 หมุดเขต", a), ("2 จุดระดับในแปลง", b), ("3 ข้อมูลในรายงาน", c)):
            pages.addTab(q, t_)
        va = QVBoxLayout(a)
        va.addWidget(QLabel("เรียงหมุดตามลำดับรอบแปลง · «ด้านถัดไปติดกับ» คือด้านจากหมุดนี้ไปหมุดถัดไป · Z เว้นว่างได้ถ้ามีจุดระดับล้อมรอบ"))
        self.lr_corners = _table(["หมุด", "N", "E", "Z", "ด้านถัดไปติดกับ"], 12)
        va.addWidget(self.lr_corners)
        self._buttons(va, ("เปิดแนวเขตจากไฟล์…", self.lr_open_corners), ("ใช้หมุดจากแท็บ «เนื้อที่»", self.lr_from_area),
                      ("เพิ่มแถว", lambda: self.lr_corners.insertRow(self.lr_corners.rowCount())))
        vb = QVBoxLayout(b)
        vb.addWidget(QLabel("ชื่อจุด, N, E, Z ทีละบรรทัด (จุดยิ่งมากและกระจายทั่วแปลง ผิวดินยิ่งใกล้ของจริง)"))
        self.lr_spots = QPlainTextEdit()
        vb.addWidget(self.lr_spots)
        self._buttons(vb, ("เปิดไฟล์จุดสำรวจ…", self.lr_open_spots), ("ใช้จุดจากแท็บ «จุดสำรวจ → รทก.»", self.lr_from_points))
        f = QFormLayout(c)
        st = QSettings("WANICNSURVEY", "land_report")
        self.lr_info = {}
        for key, label, default in self.LR_INFO:
            e = QLineEdit(str(st.value(key, default) or "") if key in self.LR_KEEP else default)
            self.lr_info[key] = e
            f.addRow(label, e)
        self.lr_zone = QComboBox()
        self.lr_zone.addItem("พิกัดสมมติ (ไม่มีแผนที่และละติจูด–ลองจิจูด)", 0)
        for z in S.THAI_ZONES:
            self.lr_zone.addItem(f"UTM โซน {z}", z)
        self.lr_zone.setCurrentIndex(1)
        self.lr_datum = QComboBox()
        self.lr_datum.addItems(list(S.DATUMS))
        f.addRow("ระบบพิกัด", self.lr_zone)
        f.addRow("พื้นหลักฐาน", self.lr_datum)
        self.lr_deed = QLineEdit()
        self.lr_deed.setPlaceholderText("ไร่-งาน-ตารางวา เช่น 5-2-30")
        f.addRow("เนื้อที่ตามเอกสารสิทธิ", self.lr_deed)
        self.lr_road = QLineEdit()
        self.lr_road.setPlaceholderText("ระดับเดียวกับค่า Z เช่น 314.20")
        f.addRow("ระดับถนนหน้าแปลง (ม.)", self.lr_road)
        self.lr_map = QCheckBox("ดาวน์โหลดภาพถ่ายดาวเทียม (ส่งตำแหน่งแปลงไปยังผู้ให้บริการแผนที่)")
        self.lr_map.setChecked(True)
        f.addRow(self.lr_map)
        self.lr_photos = QPlainTextEdit()
        self.lr_photos.setPlaceholderText("ไฟล์ภาพ | คำบรรยาย  ทีละบรรทัด")
        self.lr_photos.setMaximumHeight(80)
        f.addRow("ภาพถ่ายสถานที่", self.lr_photos)
        pick = QPushButton("เลือกภาพถ่าย…")
        pick.clicked.connect(lambda: _safe(self, self.lr_add_photos))
        f.addRow(pick)
        self.lr_services = QPlainTextEdit("\n".join(" | ".join(x) for x in LP.SERVICES))
        self.lr_services.setMaximumHeight(120)
        f.addRow("งานที่เสนอทำต่อ\n(หัวข้อ | รายละเอียด)", self.lr_services)
        self.lr_out = _out()
        self.lr_out.setMaximumHeight(170)
        v.addWidget(self.lr_out)
        self._lr_sample = False

    def _lr_corner_rows(self):
        out = []
        for r in range(self.lr_corners.rowCount()):
            v = [(self.lr_corners.item(r, c).text().strip() if self.lr_corners.item(r, c) else "") for c in range(5)]
            if any(v):
                out.append((r + 1, v))
        return out

    def _lr_set_corners(self, rows):
        self.lr_corners.clearContents()
        self.lr_corners.setRowCount(max(12, len(rows) + 2))
        self._put(self.lr_corners, rows)

    @staticmethod
    def _lr_deed_m2(t):
        t = t.strip()
        if not t:
            return 0.0
        try:
            r, n, q = (float(x.replace(",", "")) for x in t.split("-"))
        except ValueError:
            raise ValueError("เนื้อที่ตามเอกสารสิทธิ ให้กรอกแบบ ไร่-งาน-ตารางวา เช่น 5-2-30") from None
        if min(r, n, q) < 0 or not math.isfinite(r + n + q):
            raise ValueError("เนื้อที่ตามเอกสารสิทธิไม่ถูกต้อง")
        return r * 1600 + n * 400 + q * 4

    def _lr_land(self):
        from core import wanic_land_report as LR
        corners = []
        for r, v in self._lr_corner_rows():
            N, E = self._floats(r, v[1:3])
            corners.append((v[0] or f"P{len(corners) + 1}", N, E, self._floats(r, v[3:4])[0] if v[3] else None, v[4]))
        text = self.lr_spots.toPlainText()
        spots = S.parse_points(text)
        used = sum(1 for x in text.splitlines() if x.strip())
        corners, filled = LR.fill_heights(corners, spots)
        return LR.analyse(corners, spots), filled, used - len(spots)

    def _lr_values(self):
        road = self.lr_road.text().strip()
        return (self.lr_zone.currentData() or None, self.lr_datum.currentText(), self._lr_deed_m2(self.lr_deed.text()),
                self._floats("ระดับถนน", [road])[0] if road else None)

    def land(self):
        from core import wanic_land_report as LR
        land, filled, skipped = self._lr_land()
        zone, datum, deed, road = self._lr_values()
        pos = LR.position(land, zone, datum)
        out = [f"เนื้อที่ {land.area:,.3f} ตร.ม. = {S.rai_text(land.area)} · รอบแปลง {land.perimeter:,.3f} ม.",
               f"ระดับต่ำสุด {land.zmin[0]:.3f} · สูงสุด {land.zmax[0]:.3f} · เฉลี่ย {land.zmean:.3f} ม.",
               f"ความลาดเฉลี่ย {land.slope_mean:.2f} % · ชันที่สุด {land.slope_max:.2f} %"]
        if pos:
            out.append(f"กลางแปลง {pos['mid'][0]:.7f}, {pos['mid'][1]:.7f} (WGS84)")
        out += [f"{a}: {b}" for a, b in LR.findings(land, deed, road, pos and pos["ground_area"])]
        if filled:
            out.append("ระดับหมุดที่ประมาณจากจุดข้างเคียง: " + ", ".join(filled))
        if land.bare:
            out.append("ควรเก็บระดับตามแนวเขตเพิ่ม (ด้านที่ไม่มีจุดระดับเป็นช่วงยาว): " + ", ".join(land.bare))
        if skipped:
            out.append(f"ข้ามบรรทัดจุดระดับที่อ่านไม่ได้ {skipped} บรรทัด")
        self.lr_out.setPlainText("\n".join(out))
        return land

    def save_land(self, path=None):
        from datetime import date
        from PySide6.QtCore import QSettings
        from PySide6.QtGui import QImageReader
        from PySide6.QtWidgets import QFileDialog

        from core import wanic_land_report_pdf as LP
        self.land()
        land, filled, _skipped = self._lr_land()
        zone, datum, deed, road = self._lr_values()
        info = {k: e.text().strip() for k, e in self.lr_info.items()}
        if not info["engineer"]:
            raise ValueError("กรอกชื่อผู้สำรวจในหน้า «3 ข้อมูลในรายงาน» ก่อน")
        if filled:
            info["note"] = " · ".join(t for t in (info["note"], "ระดับของหมุด " + ", ".join(filled) + " ประมาณจากจุดระดับข้างเคียง") if t)
        info["date"] = info["date"] or f"{date.today().day}/{date.today().month}/{date.today().year + 543} (วันที่จัดทำ)"
        info["sample"] = self._lr_sample
        photos = []
        for line in self.lr_photos.toPlainText().splitlines():
            if line.strip():
                name, _bar, cap = line.partition("|")
                reader = QImageReader(name.strip())
                reader.setAutoTransform(True)
                size = reader.size()
                if size.isValid() and max(size.width(), size.height()) > 1800:
                    reader.setScaledSize(size.scaled(1800, 1800, Qt.KeepAspectRatio))
                img = reader.read()
                if img.isNull():
                    raise ValueError(f"เปิดภาพไม่ได้: {name.strip()}")
                photos.append((img, cap.strip()))
        if not path:
            name = "".join(ch if ch not in '\\/:*?"<>|' else "-" for ch in info["project"]) or "แปลงที่ดิน"
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกรายงาน", f"รายงานสำรวจ {name}.pdf", "PDF (*.pdf)")
        if not path:
            return None
        maps, wanted = [], self.lr_map.isChecked() and zone and not self._lr_sample
        if wanted:
            maps = self._lr_satellite(land, zone, datum)
        services = [tuple(x.strip() for x in line.partition("|")[::2]) for line in self.lr_services.toPlainText().splitlines() if line.strip()]
        n = LP.write(path, land, info, zone=zone, datum=datum, deed=deed, road=road, maps=maps, photos=photos, services=services)
        st = QSettings("WANICNSURVEY", "land_report")
        for k in self.LR_KEEP:
            st.setValue(k, self.lr_info[k].text().strip())
        self.lr_out.appendPlainText(f"\nบันทึกรายงาน {n} หน้าแล้ว: {path}"
                                    + ("\nไม่ได้ภาพถ่ายดาวเทียม รายงานจึงไม่มีหน้าที่ตั้งบนแผนที่ — ตรวจอินเทอร์เน็ตแล้วบันทึกใหม่" if wanted and not maps else ""))
        return n

    def _lr_satellite(self, land, zone, datum):
        import threading

        from PySide6.QtWidgets import QApplication, QProgressDialog

        from core import wanic_land_report_pdf as LP
        box = {"maps": []}

        def work():
            try:
                box["maps"] = LP.satellite(land, zone, datum)
            except Exception as e:                          # noqa: BLE001 -- the report is written without the picture
                print("satellite:", e, flush=True)
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        dlg = QProgressDialog("กำลังดาวน์โหลดภาพถ่ายดาวเทียมของแปลง…", "ข้ามแผนที่", 0, 0, self)
        dlg.setMinimumDuration(400)
        while thread.is_alive():
            QApplication.processEvents()
            if dlg.wasCanceled():
                dlg.close()
                return []
            thread.join(0.05)
        dlg.close()
        return box["maps"]

    def lr_open_corners(self, path=None):
        from PySide6.QtWidgets import QFileDialog, QInputDialog

        from core import wanic_landcheck as LC
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "เปิดแนวเขต", "", "แนวเขตแปลง (*.kml *.kmz *.geojson *.json *.dxf *.csv)")
        if not path:
            return
        got = LC.read_file(path, self.lr_zone.currentData() or 47, self.lr_datum.currentText())
        if not got:
            raise ValueError("ไม่พบแนวเขตแปลงในไฟล์นี้")
        k = 0
        if len(got) > 1:
            names = [f"{i}. {p.number or 'ไม่ทราบเลขที่ดิน'} — {S.rai_text(abs(LC._area(p.ring)))}" for i, p in enumerate(got, 1)]
            t, ok = QInputDialog.getItem(self, "เลือกแปลง", "ไฟล์นี้มีหลายแปลง", names, 0, False)
            if not ok:
                return
            k = names.index(t)
        self._lr_set_corners([(f"P{i}", f"{y:.3f}", f"{x:.3f}", "", "") for i, (x, y) in enumerate(got[k].ring, 1)])
        self._lr_sample = False
        self.lr_out.setPlainText(f"อ่านแนวเขต {len(got[k].ring)} หมุด — กรอก Z ของหมุด หรือใส่จุดระดับล้อมรอบแปลง")

    def lr_from_area(self):
        rows = _cells(self.a_tab)
        self._lr_set_corners([(m, n, e, "", "") for m, e, n in rows])
        self._lr_sample = False

    def lr_open_spots(self, path=None):
        from PySide6.QtWidgets import QFileDialog
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "เปิดจุดสำรวจ", "", "จุดสำรวจ (*.csv *.txt)")
        if not path:
            return
        with open(path, "rb") as f:
            raw = f.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp874", "replace")
        pts = S.parse_points(text)
        if not pts:
            raise ValueError("ไม่พบจุดในไฟล์ (ต้องเป็น ชื่อจุด, N, E, Z)")
        self.lr_spots.setPlainText("\n".join(f"{n},{N:.3f},{E:.3f},{Z:.3f}" for n, N, E, Z in pts))
        self._lr_sample = False

    def lr_from_points(self):
        if not self.p_res:
            self.points()
        self.lr_spots.setPlainText("\n".join(f"{n},{N:.3f},{E:.3f},{Z:.3f}" for n, N, E, Z in self.p_res))
        self._lr_sample = False

    def lr_add_photos(self):
        from PySide6.QtWidgets import QFileDialog
        names, _ = QFileDialog.getOpenFileNames(self, "เลือกภาพถ่าย", "", "ภาพ (*.jpg *.jpeg *.png *.webp)")
        for n in names:
            self.lr_photos.appendPlainText(f"{n} | ")

    def lr_job(self) -> dict:
        return {"wanic_land_report": 1, "corners": [v for _r, v in self._lr_corner_rows()], "spots": self.lr_spots.toPlainText(),
                "info": {k: e.text() for k, e in self.lr_info.items()}, "zone": self.lr_zone.currentData(),
                "datum": self.lr_datum.currentText(), "deed": self.lr_deed.text(), "road": self.lr_road.text(),
                "map": self.lr_map.isChecked(), "photos": self.lr_photos.toPlainText(), "services": self.lr_services.toPlainText(),
                "sample": self._lr_sample}

    def lr_set_job(self, d):
        if not isinstance(d, dict) or not d.get("wanic_land_report"):
            raise ValueError("ไฟล์นี้ไม่ใช่งานรายงานแปลงที่ดิน")
        self._lr_set_corners(d.get("corners", []))
        self.lr_spots.setPlainText(d.get("spots", ""))
        for k, e in self.lr_info.items():
            if k in d.get("info", {}):
                e.setText(str(d["info"][k]))
        self.lr_zone.setCurrentIndex(max(0, self.lr_zone.findData(d.get("zone", 47))))
        self.lr_datum.setCurrentIndex(max(0, self.lr_datum.findText(d.get("datum", "WGS84"))))
        self.lr_deed.setText(d.get("deed", ""))
        self.lr_road.setText(d.get("road", ""))
        self.lr_map.setChecked(bool(d.get("map", True)))
        self.lr_photos.setPlainText(d.get("photos", ""))
        if "services" in d:
            self.lr_services.setPlainText(d["services"])
        self._lr_sample = bool(d.get("sample"))
        self.lr_out.clear()

    def lr_save_job(self, path=None):
        import json

        from PySide6.QtWidgets import QFileDialog
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกงาน", "งานรายงานแปลงที่ดิน.json", "งานรายงานแปลงที่ดิน (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.lr_job(), f, ensure_ascii=False, indent=1)

    def lr_open_job(self, path=None):
        import json

        from PySide6.QtWidgets import QFileDialog
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "เปิดงาน", "", "งานรายงานแปลงที่ดิน (*.json)")
        if path:
            with open(path, encoding="utf-8") as f:
                self.lr_set_job(json.load(f))

    def lr_example(self):
        """An invented parcel: the report it makes is stamped «ตัวอย่าง»."""
        if self._lr_corner_rows() or self.lr_spots.toPlainText().strip():
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self, TITLE, "แทนที่ข้อมูลที่กรอกไว้ด้วยแปลงตัวอย่างหรือไม่") != QMessageBox.Yes:
                return
        from core.wanic_land_report import example
        corners, spots, info = example()
        d = self.lr_job()
        d.update(corners=[[c[0], f"{c[1]:.3f}", f"{c[2]:.3f}", f"{c[3]:.3f}", c[4]] for c in corners], sample=True, zone=47,
                 datum="WGS84", deed="5-3-60", road="314.20", photos="",
                 spots="\n".join(f"{n},{N:.3f},{E:.3f},{Z:.3f}" for n, N, E, Z in spots))
        d["info"].update(info)
        self.lr_set_job(d)
        self.land()

    # ---- land document → pegs (owner, 23 Dec) -----------------------------------------
    def _tab_landdoc(self, w):
        """Attach the land document (deed / น.ส.3ก / survey sheet as PDF or photo, or a parcel file), read the
        pegs and the stated area, correct them in the table, then make the pegs in the model."""
        v = QVBoxLayout(w)
        lb_ = QLabel("แนบเอกสารที่ดิน (โฉนด น.ส.3ก ใบรังวัด — PDF หรือภาพถ่าย, หรือไฟล์แปลง KML/KMZ/"
                     "GeoJSON/DXF/CSV) แล้วโปรแกรมอ่านพิกัดหมุดหลักเขตและเนื้อที่ตามเอกสาร — "
                     "ตรวจ/แก้ตัวเลขในตารางก่อนกด «สร้างหมุด»")
        lb_.setWordWrap(True)                              # the side tray is narrow: the buttons stay in view
        v.addWidget(lb_)
        row = QHBoxLayout()
        self.ld_path = QLineEdit()
        self.ld_path.setPlaceholderText("ยังไม่ได้แนบเอกสาร")
        self.ld_path.setReadOnly(True)
        bp = QPushButton("📎 แนบเอกสารที่ดิน…")
        bp.clicked.connect(lambda: _safe(self, self.landdoc_pick))
        row.addWidget(self.ld_path, 1)
        row.addWidget(bp)
        # owner 29 Dec: the parcel's zoning colour, what may be built, the province's notices — and LandsMaps
        bz = QPushButton("🏙 ผังเมืองและข้อกำหนดที่ดิน…")
        bz.setToolTip("ที่ดินอยู่ในพื้นที่สีอะไร สร้างอะไรได้ ห้ามอะไร ตามประกาศของจังหวัด (อ้างอิงข้อ) · เปิด LandsMaps "
                      "จากเลขโฉนด แล้ววางค่าพิกัดแปลง")
        bz.clicked.connect(lambda: _safe(self, self.zoning_open))
        row.addWidget(bz)
        bzp = QPushButton("🎨 สีผังเมืองบนแปลง")
        bzp.setToolTip("ระบายสีผังเมืองบนแปลงในโมเดล และบอกว่าสร้างอะไรได้/ห้ามอะไร ตามข้อของประกาศ")
        bzp.clicked.connect(lambda: _safe(self, self.zoning_on_parcel))
        row.addWidget(bzp)
        bcp = QPushButton("📍 หมุดหลักฐานจังหวัด…")
        bcp.setToolTip("หมุดหลักฐานแผนที่ (N E Z) ของจังหวัดที่ใกล้แปลง — นำเข้ารายการหมุดจากไฟล์ แล้วใช้เป็นจุดเริ่มวงรอบ")
        bcp.clicked.connect(lambda: _safe(self, self.control_pegs_open))
        row.addWidget(bcp)
        # owner 1 Jan (LandsMaps screenshot «ต้องการแบบนี้»): the parcel's own data from LandsMaps — the site lets no
        # program read it, so it opens with the search ready and the user pastes the «ข้อมูลแปลงที่ดิน» box back
        blm = QPushButton("🌐 ข้อมูลแปลงจาก LandsMaps…")
        blm.setToolTip("เปิด landsmaps.dol.go.th พร้อมคำค้น «จังหวัด อำเภอ เลขโฉนด» (คัดลอกไว้ให้) → กดค้นหา → คลุมข้อความในกล่อง "
                       "«ข้อมูลแปลงที่ดิน» ทั้งหมด คัดลอกมาวาง — โปรแกรมใช้ ระวาง ตำบล อำเภอ จังหวัด เนื้อที่ และ «ค่าพิกัดแปลง» "
                       "วางแปลงตรงตำแหน่งจริง (ละเอียดกว่าตำแหน่งจากระวาง)")
        blm.clicked.connect(lambda: _safe(self, self.landdoc_landsmaps))
        row.addWidget(blm)
        # owner 30 Dec: «เพิ่มปุ่มรองรับ .csv เมื่อนำเข้ามาให้สร้างเป็นรูปแผนที่ มีค่าพิกัด และสัญลักษณ์มาตรฐาน»
        v.addLayout(row)
        row = QHBoxLayout()
        bc = QPushButton("📥 นำเข้า CSV…")
        bc.setToolTip("ไฟล์หมุด .csv/.txt: ชื่อ, E, N (, Z) — มีหัวตารางหรือไม่มีก็ได้ (ลำดับ N, E ของกล้องสำรวจก็อ่านได้)"
                      " แล้วสร้างแผนที่แปลงให้ทันที")
        bc.clicked.connect(lambda: _safe(self, self.landdoc_csv))
        row.addWidget(bc)
        bm = QPushButton("🗺 แผนที่แปลง…")
        bm.setToolTip("แผนที่ A3 ตามแบบการทำแผนที่: กริดพิกัด UTM ที่ขอบระวาง ทิศเหนือ มาตราส่วนและแถบมาตราส่วน "
                      "สัญลักษณ์ ตารางพิกัดหมุดและด้าน กรอบชื่อ — บันทึกเป็น PDF และ PNG")
        bm.clicked.connect(lambda: _safe(self, self.landdoc_map))
        row.addWidget(bm)
        row.addStretch(1)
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
        # owner 31 Dec «เพิ่มปุ่มส่งออกรายงาน ข้อมูลทั้งหมดเกี่ยวกับการสำรวจในที่ดินแปลงนี้ รวมทั้งแหล่งที่มาของการคำนวณ»
        row.addStretch(1)
        v.addLayout(row)
        # owner 2 Jan «รายงาน ให้แยกปุ่ม 3 ปุ่ม»: the parcel alone · the roads alone · both in one book — a row of their own
        row = QHBoxLayout()
        row.addWidget(QLabel("ส่งออกรายงาน PDF:"))
        brp = QPushButton("📄 1. รายงานแปลงที่ดิน…")
        brp.setToolTip("รายงาน PDF ของแปลงนี้อย่างเดียว: เอกสารที่ดินและที่มาของหมุด ตำแหน่งแปลง หมุด ด้าน มุม การปิดวงรอบ "
                       "การปรับแก้ เกณฑ์ชั้นงาน แบบคำนวณเนื้อที่ ภาพดาวเทียม พิกัด ระวาง ผังเมือง และแหล่งที่มาของการคำนวณ")
        brp.clicked.connect(lambda: _safe(self, lambda: self.landdoc_report(scope="parcel")))
        row.addWidget(brp)
        brr = QPushButton("🛣 2. รายงานถนน…")
        brr.setToolTip("รายงาน PDF ของถนนในโมเดลอย่างเดียว: ตารางโค้งทุกโค้ง หน้าคำนวณแต่ละโค้ง (รูป สูตร การวางโค้ง) "
                       "สรุปความเร็วผ่านโค้ง และแหล่งที่มาของสูตร — ไม่ต้องมีหมุดแปลง")
        brr.clicked.connect(lambda: _safe(self, lambda: self.landdoc_report(scope="road")))
        row.addWidget(brr)
        brb = QPushButton("📚 3. รายงานรวมแปลงและถนน…")
        brb.setToolTip("รายงานแปลงที่ดินและรายงานถนนรวมในเล่มเดียว มีปกและสารบัญ")
        brb.clicked.connect(lambda: _safe(self, lambda: self.landdoc_report(scope="both")))
        row.addWidget(brb)
        self.ld_report_btns = (brp, brr, brb)
        row.addStretch(1)
        v.addLayout(row)
        self.ld_tab = _table(["หมุด", "E (ม.)", "N (ม.)", "Z (ม.)", "ใช้"], 12)
        self.ld_tab.setToolTip("ติ๊กช่อง «ใช้» เฉพาะหมุดหลักเขตของแปลง (กี่หมุดก็ได้ ตั้งแต่ 3 หมุด) — หมุดที่ไม่ติ๊ก "
                               "ไม่นำไปคิดเนื้อที่ แผนที่ รายงาน และไม่สร้างในโมเดล · Z ไม่ใส่ก็ได้")
        v.addWidget(self.ld_tab)
        # owner 30 Dec: «ต้องให้มี ช่องติ๊กเลือก เปิด-ปิด หมุด N E Z … จะมากกว่า 4 หมุดก็ได้»
        row = QHBoxLayout()
        for t_, how in (("☑ ใช้ทุกหมุด", "all"), ("☐ ไม่ใช้ทุกหมุด", "none"),
                        ("⬡ เลือกอัตโนมัติ: หมุดขอบนอก", "hull")):
            b_ = QPushButton(t_)
            b_.clicked.connect(lambda _c=False, h=how: _safe(self, lambda: self.landdoc_tick(h)))
            row.addWidget(b_)
        # owner 30 Dec «เรียงหมุดที่ติ๊กรอบแปลงอัตโนมัติ»
        b_ = QPushButton("↻ เรียงหมุดรอบแปลง")
        b_.setToolTip("เรียงหมุดที่ติ๊กให้ต่อกันรอบแปลงโดยแนวเขตไม่ตัดกันเอง: ใช้ลำดับในตารางถ้าไม่ตัดกัน · ถ้าตัดกัน "
                      "เรียงตามเลขหมุด · ถ้าไม่มีเลขหมุด เรียงจากรูปแปลง (ตรวจกับรูปแปลงในโฉนด)")
        b_.clicked.connect(lambda: _safe(self, self.landdoc_order))
        row.addWidget(b_)
        for t_, d_ in (("▲", -1), ("▼", 1)):
            b_ = QPushButton(t_)
            b_.setMaximumWidth(34)
            b_.setToolTip("เลื่อนหมุดที่เลือกขึ้น/ลง 1 แถว")
            b_.clicked.connect(lambda _c=False, d=d_: _safe(self, lambda: self.landdoc_move(d)))
            row.addWidget(b_)
        self.ld_count = QLabel("")
        row.addWidget(self.ld_count)
        row.addStretch(1)
        v.addLayout(row)
        self.ld_tab.itemChanged.connect(lambda _it: self._ld_count())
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
        bsd = QPushButton("✂ แบ่งแปลง / หักทางสาธารณะ…")
        bsd.setToolTip("แบ่งที่ดินเป็นกี่แปลงเท่า ๆ กัน และหักแนวทางสาธารณะกว้างตามที่กรอก ตามด้านที่เลือกจากขอบที่ดิน")
        bsd.clicked.connect(lambda: _safe(self, self.subdivide_open))
        row.addWidget(bsd)
        v.addLayout(row)
        # owner 31 Dec «วัดที่ดินมากกว่า 1 แปลง ใช้บางหมุดที่ติดต่อกันเป็นหมุดเดียวกัน ให้สร้างรูปแต่ละแปลง และแยกรายงาน»
        lb_m = QLabel("หลายแปลง (หมุดที่ติดกันใช้ร่วมกันได้): ใส่ชื่อแปลง หมุดรอบแปลงตามลำดับจากตารางด้านบน "
                      "(คั่นด้วย ,) และเนื้อที่ตามเอกสาร ไร่-งาน-ตร.ว. (ไม่ใส่ก็ได้)")
        lb_m.setWordWrap(True)
        v.addWidget(lb_m)
        self.ld_multi = _table(["ชื่อแปลง", "หมุดรอบแปลง (เช่น หมุด 1, หมุด 2, หมุด 5, หมุด 6)", "เนื้อที่ตามเอกสาร"], 4)
        self.ld_multi.setToolTip("แต่ละแถว = 1 แปลง · หมุดที่อยู่ในหลายแปลงคือหมุดร่วม (สร้างในโมเดลครั้งเดียว) · "
                                 "แปลงที่ซ้อนทับกันโปรแกรมจะเตือน")
        self.ld_multi.setMaximumHeight(150)
        v.addWidget(self.ld_multi)
        row = QHBoxLayout()
        bm1 = QPushButton("➕ เพิ่มแถวแปลง")
        bm1.clicked.connect(lambda: self.ld_multi.setRowCount(self.ld_multi.rowCount() + 1))
        bm2 = QPushButton("🧩 สร้างทุกแปลงในโมเดล")
        bm2.setToolTip("สร้างหมุด แนวเขต ผิวที่ดิน ชื่อแปลง และเนื้อที่ของทุกแปลงในโมเดล ในตำแหน่งจริงเทียบกัน")
        bm2.clicked.connect(lambda: _safe(self, self.landdoc_make_many))
        bm3 = QPushButton("📄 ส่งออกรายงานแยกแปลง…")
        bm3.setToolTip("รายงาน PDF แปลงละ 1 ไฟล์ ในโฟลเดอร์ที่เลือก (ทุกหน้าเหมือนรายงานแปลงเดียว และบอกหมุดร่วมกับแปลงข้างเคียง)")
        bm3.clicked.connect(lambda: _safe(self, self.landdoc_report_many))
        for b_ in (bm1, bm2, bm3):
            row.addWidget(b_)
        row.addStretch(1)
        v.addLayout(row)
        # owner 31 Dec «นำภาพมาวางในรัศมี 50 เมตร และให้สร้างถนนตามแนวภาพ … ภาพในผังบริเวณจะได้ตรงกับพื้นที่จริง»
        row = QHBoxLayout()
        # owner 1 Jan «พื้นหลังที่ดินเป็นพื้นที่จริงตามรูปภาพ รัศมีจากขอบที่ดินทุกทาง 50 100 150 200 เมตร เพื่อใช้ดูทิศทางไหล
        # ของน้ำ และสร้างเส้นถนนพอสังเขป»: the picture's reach, rings at every 50 m out to it, and the water's way
        row.addWidget(QLabel("รัศมีจากขอบแปลง"))
        self.ld_radius = QComboBox()
        for r_ in (50, 100, 150, 200):
            self.ld_radius.addItem(f"{r_} ม.", r_)
        row.addWidget(self.ld_radius)
        bsat = QPushButton("🛰 ภาพจริงรอบแปลง → โมเดล + ผังบริเวณ")
        bsat.setToolTip("ภาพถ่ายดาวเทียมของแปลงและรอบแปลง 50 ม. วางในโมเดลตรงพิกัดหมุด (ใต้หมุดและแนวเขต) และใน"
                        "แบบผังบริเวณ · แผนที่ถนนรอบแปลง 250 ม. ใช้เป็นแผนที่สังเขปในแบบ — ต้องผูกพิกัดจริงก่อน")
        bsat.clicked.connect(lambda: _safe(self, self.landdoc_imagery))
        row.addWidget(bsat)
        row.addWidget(QLabel("ถนน กว้าง"))
        self.ld_road_w = _num(1.0, 60.0, 2, 6.0, 0.5, " ม.")
        row.addWidget(self.ld_road_w)
        self.ld_road_name = QLineEdit("ถนนสาธารณะ")
        self.ld_road_name.setMaximumWidth(180)
        row.addWidget(self.ld_road_name)
        brd = QPushButton("🛣 สร้างถนนจากเส้นที่เลือก")
        brd.setToolTip("วาดเส้นกึ่งกลางถนนทับภาพจริงด้วยเครื่องมือเส้น เลือกเส้นนั้น แล้วกดปุ่มนี้: ได้ผิวถนนตามความกว้าง"
                       " ในโมเดล และถนนจริงในแบบผังบริเวณ (ด้านแปลงที่ติดถนนเลือกให้อัตโนมัติ)")
        brd.clicked.connect(lambda: _safe(self, self.landdoc_road))
        row.addWidget(brd)
        # owner 1 Jan (the small tracks drawn red on the picture): a secondary track — another colour, joined to the
        # main roads at its ends
        btr = QPushButton("🟫 สร้างทางรอง (ทางดิน) จากเส้นที่ลาก")
        btr.setToolTip("ลากเส้นตามทางเล็ก/ทางดินบนภาพจริง แล้วกดปุ่มนี้: ได้ทางรองสีน้ำตาล กว้างตามช่อง «ทางรอง กว้าง» "
                       "ปลายทางที่อยู่ใกล้ถนนหลัก (ไม่เกิน 15 ม.) ต่อเข้าถนนหลักให้เอง ทุกหักมุมเป็นโค้ง")
        btr.clicked.connect(lambda: _safe(self, self.landdoc_track))
        row.addWidget(btr)
        row.addWidget(QLabel("ทางรอง กว้าง"))
        self.ld_track_w = _num(1.0, 20.0, 2, 4.0, 0.5, " ม.")
        row.addWidget(self.ld_track_w)
        # owner 1 Jan «โฉนดมีทางสาธารณะ แต่ไม่สร้าง»: the road the deed's sketch draws along a side of the parcel,
        # built from the side itself — no line to draw
        bmap = QPushButton("🗺 สร้างถนนตามแผนที่ (ในรัศมี)")
        bmap.setToolTip("ลากแนวถนนทุกสายจากแผนที่ถนนในรัศมีที่เลือก สร้างผิวถนนกว้างตามช่อง พร้อมเส้นขอบถนนสีแดง "
                        "ในโมเดลและแบบผังบริเวณ — แนวพอสังเขป")
        bmap.clicked.connect(lambda: _safe(self, self.landdoc_roads_from_map))
        row.addWidget(bmap)
        bnm = QPushButton("✏ ชื่อซอย / เลขถนน…")
        bnm.clicked.connect(lambda: _safe(self, self.road_names_edit))
        row.addWidget(bnm)
        bside = QPushButton("🛣 สร้างถนนตามด้านที่ติดถนน (ในโฉนด)…")
        bside.setToolTip("เลือกด้านแปลงที่รูปแผนที่ในโฉนดเขียนว่าติดถนน/ทางสาธารณะ (เช่น หมุด 4 → หมุด 5) — ได้ผิวถนน"
                         "กว้างตามที่กรอก ขนานด้านนั้นนอกแปลง ในโมเดลและแบบผังบริเวณ · เลือกได้หลายด้าน (ถนนหัวมุม)")
        bside.clicked.connect(lambda: _safe(self, self.landdoc_road_sides))
        row.addWidget(bside)
        row.addStretch(1)
        v.addLayout(row)
        # owner 1 Jan «ปุ่มหมุดให้เลือก 1 ถึง 5 ตารางเมตร ให้มีสีต่างจากหมุดที่ดิน … N E Z อ้างอิงหมุดที่ดิน … มีปุ่มเปิด-ปิด
        # โดยมีรัศมีเท่ากับภาพแรก»: spot heights on a grid over the parcel and the chosen radius
        row = QHBoxLayout()
        row.addWidget(QLabel("จุดระดับตาราง ทุก"))
        self.ld_grid = QComboBox()
        for g_ in (1, 2, 3, 4, 5):
            self.ld_grid.addItem(f"{g_} × {g_} ม.", g_)
        self.ld_grid.setCurrentIndex(4)
        row.addWidget(self.ld_grid)
        bg = QPushButton("📍 สร้างจุดระดับ (ในรัศมีที่เลือก)")
        bg.setToolTip("จุดสีส้มทุก 1–5 ม. คลุมแปลงและรัศมีที่เลือก (เท่าภาพจริงรอบแปลง) — N E ตามพิกัดหมุดที่ดิน Z จากแบบจำลอง"
                      "ความสูง ปรับให้ตรงค่า Z ของหมุดที่ดินเมื่อมี · ใช้ดูทางน้ำ ส่งออก CSV และเส้นชั้นความสูงได้")
        bg.clicked.connect(lambda: _safe(self, self.landdoc_grid))
        row.addWidget(bg)
        # owner 1 Jan «ให้มีปุ่มเปิดปิด ทางน้ำไหล, หมุดสร้างเอง ด้วยครับ»: one switch each
        self.ld_grid_show = QCheckBox("แสดงจุดระดับ (หมุดสร้างเอง)")
        self.ld_grid_show.setChecked(True)
        self.ld_grid_show.toggled.connect(lambda on: _safe(self, lambda: self.grid_visible(on)))
        row.addWidget(self.ld_grid_show)
        self.ld_flow_show = QCheckBox("แสดงทางน้ำไหล")
        self.ld_flow_show.setChecked(True)
        self.ld_flow_show.toggled.connect(lambda on: _safe(self, lambda: self.flow_visible(on)))
        row.addWidget(self.ld_flow_show)
        # owner 1 Jan «เพิ่มช่องจุดกึ่งกลางถนนทุกเส้น และให้มีระยะเลือกได้ 5 10 15 20 25 30 เมตร เพื่อแสดงแต่ละ sta ตามมาตรฐาน
        # งานทาง ทช.»
        self.ld_sta_show = QCheckBox("จุดกึ่งกลางถนน (STA) ทุก")
        self.ld_sta_show.setChecked(False)
        self.ld_sta_step = QComboBox()
        for m_ in (5, 10, 15, 20, 25, 30):
            self.ld_sta_step.addItem(f"{m_} ม.", m_)
        self.ld_sta_step.setCurrentIndex(4)
        self.ld_sta_show.toggled.connect(lambda on: _safe(self, lambda: self.road_stations(on)))
        self.ld_sta_step.currentIndexChanged.connect(
            lambda _i: _safe(self, lambda: self.road_stations(True)) if self.ld_sta_show.isChecked() else None)
        row.addWidget(self.ld_sta_show)
        row.addWidget(self.ld_sta_step)
        bx = QPushButton("💾 ส่งออกจุดระดับ CSV + เส้นชั้นความสูง DXF…")
        bx.clicked.connect(lambda: _safe(self, self.grid_export))
        row.addWidget(bx)
        row.addStretch(1)
        v.addLayout(row)
        # owner 1 Jan «จากทิศทางน้ำไหล ให้วิเคราะห์ด้วยว่าจะถมดินสูงประมาณกี่เซนติเมตร น้ำจะได้ไม่ท่วมบ้าน»
        row = QHBoxLayout()
        row.addWidget(QLabel("ระดับหลังถนนหน้าแปลง"))
        self.fill_road = _num(-100, 3000, 3, 0.0, 0.01, " ม.")
        self.fill_road.setSpecialValueText("อ่านจากแผนที่")
        row.addWidget(self.fill_road)
        row.addWidget(QLabel("ระดับน้ำท่วมสูงสุดที่เคยเกิด"))
        self.fill_flood = _num(-100, 3000, 3, 0.0, 0.01, " ม.")
        self.fill_flood.setSpecialValueText("ไม่ทราบ")
        row.addWidget(self.fill_flood)
        row.addWidget(QLabel("ระยะเผื่อ"))
        self.fill_free = _num(0.0, 2.0, 2, 0.30, 0.05, " ม.")
        row.addWidget(self.fill_free)
        bf = QPushButton("🏠 วิเคราะห์ความสูงถมดิน")
        bf.clicked.connect(lambda: _safe(self, self.fill_advice))
        row.addWidget(bf)
        row.addStretch(1)
        v.addLayout(row)
        # owner 30 Dec «และมาตราส่วนด้วย เพื่อให้ง่ายต่อการทำงานต่อในจอคอมพิวเตอร์»: the working scale sizes the peg
        # symbols and the boundary in the model; the labels can be left out where the pegs crowd
        row = QHBoxLayout()
        row.addWidget(QLabel("มาตราส่วนงาน"))
        self.ld_scale = QComboBox()
        self.ld_scale.addItem("อัตโนมัติ (พอดีกระดาษ A3)", 0)
        from core import wanic_landdoc as _LD
        for k_ in _LD.SCALES:
            self.ld_scale.addItem(f"1:{k_:,}", k_)
        self.ld_scale.setToolTip("ขนาดสัญลักษณ์หมุด (กว้าง 3 มม. บนกระดาษ) และความหนาแนวเขตในโมเดลตามมาตราส่วนนี้")
        row.addWidget(self.ld_scale)
        self.ld_show_names = QCheckBox("ชื่อหมุด")
        self.ld_show_names.setChecked(True)
        self.ld_show_sides = QCheckBox("ความยาวด้าน")
        self.ld_show_sides.setChecked(True)
        for w_ in (self.ld_show_names, self.ld_show_sides):
            w_.setToolTip("แสดงป้ายนี้ในโมเดล — ปิดเมื่อหมุดถี่จนป้ายทับกัน")
            row.addWidget(w_)
        row.addStretch(1)
        # owner 30 Dec: «สร้างปุ่มกด 2 ปุ่ม ให้วิ่งไปหาที่ดินในตำแหน่ง และสร้างผิวที่ดินด้วย» — a row of their own
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("ดูตำแหน่งแปลง:"))
        ge = QPushButton("🌍 Google Earth")
        ge.setToolTip("ไปที่แปลงบน Google Earth: หมุดทุกหมุดพร้อมชื่อ และผิวที่ดิน (พื้นสีเขียว แนวเขตสีแดง) จากไฟล์ KML "
                      "— พิกัดที่ปรับแก้แล้ว แปลงเป็นละติจูด/ลองจิจูด WGS 84")
        ge.clicked.connect(lambda: _safe(self, self.landdoc_earth))
        row.addWidget(ge)
        gm = QPushButton("🗺 Google Maps")
        gm.setToolTip("ไปที่แปลงบน Google Maps (กลางแปลง) — ผิวแปลง: นำไฟล์ KML ที่โปรแกรมสร้างเข้า Google My Maps")
        gm.clicked.connect(lambda: _safe(self, self.landdoc_maps))
        row.addWidget(gm)
        # owner 31 Dec «เมื่อผู้ใช้กดปุ่ม ให้โปรแกรมไปหาตำแหน่งที่ดินและสร้างพื้นที่ได้ด้วย»
        gf = QPushButton("🔎 หาตำแหน่งที่ดินและสร้างแปลง…")
        gf.setToolTip("วางค่าพิกัดแปลงจาก LandsMaps (ละติจูด, ลองจิจูด) หรือลิงก์ Google Maps หรือเลขระวางในโฉนด — "
                      "โปรแกรมผูกพิกัดหมุด สร้างหมุดและผิวที่ดินในโมเดล แล้วเปิด Google Earth ที่แปลง")
        gf.clicked.connect(lambda: _safe(self, self.landdoc_find))
        row.addWidget(gf)
        row.addStretch(1)
        v.addLayout(row)
        self.ld_out = _out()
        v.addWidget(self.ld_out)
        self.ld_doc = {}

    def landdoc_load(self, path: str, review=None):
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
        self.ld_fill(pegs)
        r_, g_, w_ = doc.get("rnw") or (0, 0, 0.0)
        self.ld_rai.setValue(r_)
        self.ld_ngan.setValue(g_)
        self.ld_wa.setValue(w_)
        # owner 1 Jan «ต้องอ่านให้หมดทุกข้อมูล และนำมาใช้ให้ผู้ใช้ทำงานง่ายที่สุด»: what was read is shown in a form to
        # check, then used everywhere (area, peg names, road, province, location, L7018, zoning)
        import os as _os
        if review is None:
            review = not _os.environ.get("WANIC_OFFLINE")
        if _os.path.splitext(path)[1].lower() in (".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"):
            f = self.landdoc_review(ask=review)
            if f is None:
                return doc
        if not pegs:
            self.ld_out.appendPlainText(f"\nอ่านจาก: {doc.get('how', '')} · ไม่มีค่าพิกัดหมุดในเอกสาร — กด «คลิกหมุดบนรูป"
                                        "เอกสาร…» (ชื่อหมุดและเนื้อที่เติมให้แล้ว) หรือกรอก E, N ในตาราง")
            return doc
        self.landdoc_area()
        return doc

    #: the form's rows: (key, label)
    DEED_ROWS = (("deed", "โฉนดเลขที่"), ("book", "เล่ม"), ("page", "หน้า"), ("parcel", "เลขที่ดิน"),
                 ("survey", "หน้าสำรวจ"), ("rawang", "ระวาง (เช่น 4625 II 2498-2)"),
                 ("rawang_scale", "มาตราส่วนในระวาง 1 :"), ("tambon", "ตำบล (ที่ตั้งที่ดิน)"),
                 ("amphoe", "อำเภอ (ที่ตั้งที่ดิน)"), ("province", "จังหวัด (ที่ตั้งที่ดิน)"),
                 ("peg_names", "ชื่อหมุดตามลำดับรอบแปลง (คั่นด้วยช่องว่าง)"), ("roads", "ถนน / ทางสาธารณะที่ติดแปลง"))

    def landdoc_review(self, ask=True, edits=None):
        """The deed's data in a form to check (``ask``) — then used: the area boxes, the peg names of the click
        dialog, the road's name, the job's province, the zoning province, and the place in Thailand from the sheet
        (lat/long, N E in both datums, the L7018 sheet, the provincial notices' zone). ``edits``: values (tests)."""
        doc = dict(getattr(self, "ld_doc", None) or {})
        f = dict(doc.get("fields") or {})
        vals = {k: (" ".join(f[k]) if k == "peg_names" and isinstance(f.get(k), list)
                    else " · ".join(f[k]) if k == "roads" and isinstance(f.get(k), list) else str(f.get(k) or ""))
                for k, _l in self.DEED_ROWS}
        rnw = self.landdoc_rnw() or tuple(doc.get("rnw") or ()) or (0, 0, 0.0)
        if ask:
            from PySide6.QtWidgets import QDialog, QDialogButtonBox
            dlg = QDialog(self)
            dlg.setWindowTitle("ข้อมูลที่อ่านได้จากเอกสารที่ดิน — ตรวจ/แก้แล้วกด ตกลง")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel(f"อ่านจาก: {doc.get('how', '')} · ช่องว่าง = อ่านไม่ได้ ให้กรอกจากโฉนด "
                                 "(OCR จากภาพถ่ายอาจผิด — ตรวจทุกช่อง)"))
            fl = QFormLayout()
            boxes = {}
            for k, lab in self.DEED_ROWS:
                boxes[k] = QLineEdit(vals[k])
                fl.addRow(lab, boxes[k])
            ar = QHBoxLayout()
            rai, ngan, wa = (_num(0, 100000, 0, rnw[0], suffix=" ไร่"), _num(0, 3, 0, rnw[1], suffix=" งาน"),
                             _num(0, 99.9, 1, rnw[2], 0.1, " ตร.ว."))
            for w_ in (rai, ngan, wa):
                ar.addWidget(w_)
            fl.addRow("เนื้อที่ (ไร่ งาน ตร.ว.)", ar)
            lay.addLayout(fl)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            dlg.resize(760, 520)
            if not dlg.exec():
                return None
            vals = {k: b.text().strip() for k, b in boxes.items()}
            rnw = (int(rai.value()), int(ngan.value()), float(wa.value()))
        if edits:
            vals.update({k: v for k, v in edits.items() if k in vals})
            rnw = edits.get("rnw", rnw)
        return self.landdoc_use(vals, rnw)

    def landdoc_landsmaps(self, text=None, open_=True):
        """LandsMaps' «ข้อมูลแปลงที่ดิน» pasted (``text``; None: a window with the site opened and a paste box) →
        the deed's fields, the area, and the pegs placed on «ค่าพิกัดแปลง» (WGS 84, the parcel's middle)."""
        from core import wanic_site as SI
        f = dict(((getattr(self, "ld_doc", None) or {}).get("fields") or {}))
        if text is None:
            from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QPlainTextEdit
            q = SI.landsmaps_query(f.get("province") or "", f.get("amphoe") or "", f.get("deed") or "")
            dlg = QDialog(self)
            dlg.setWindowTitle("ข้อมูลแปลงจาก LandsMaps (กรมที่ดิน)")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel("1) กด «เปิด LandsMaps» — เลือกจังหวัด อำเภอ ใส่เลขโฉนด (คัดลอกไว้ให้แล้ว: «" + q + "») กดค้นหา\n"
                                 "2) คลุมข้อความในกล่อง «ข้อมูลแปลงที่ดิน» ตั้งแต่ เลขโฉนดที่ดิน ถึง ค่าพิกัดแปลง → คัดลอก\n"
                                 "3) วางในช่องด้านล่าง แล้วกด ตกลง"))
            ob = QPushButton("🌐 เปิด LandsMaps")

            def go():
                import os as _os
                QApplication.clipboard().setText(q)
                if not _os.environ.get("WANIC_OFFLINE"):
                    from PySide6.QtCore import QUrl
                    from PySide6.QtGui import QDesktopServices
                    QDesktopServices.openUrl(QUrl("https://landsmaps.dol.go.th/"))
            ob.clicked.connect(go)
            lay.addWidget(ob)
            box = QPlainTextEdit()
            box.setPlaceholderText("วางข้อความจากกล่อง «ข้อมูลแปลงที่ดิน» ที่นี่")
            lay.addWidget(box, 1)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            dlg.resize(640, 420)
            if not dlg.exec():
                return None
            text = box.toPlainText()
        info = SI.parse_landsmaps(text or "")
        if not info:
            raise ValueError("อ่านข้อความจาก LandsMaps ไม่ได้ — คัดลอกทั้งกล่อง «ข้อมูลแปลงที่ดิน»")
        raw = str(info.get("rawang") or "")
        import re
        m = re.match(r"^\s*(\d{4}\s*(?:IV|I{1,3})\s*\d{4})(?:-0?(\d{1,2}))?\s*(?:\((\d+)\))?", raw)
        vals = {}
        if m:
            vals["rawang"] = re.sub(r"\s+", " ", m.group(1)) + (f"-{int(m.group(2))}" if m.group(2) else "")
            if m.group(3):
                vals["rawang_scale"] = m.group(3)
        for k_ in ("tambon", "amphoe", "province"):
            if info.get(k_):
                vals[k_] = info[k_]
        for k_ in ("deed", "survey", "parcel"):
            v_ = str(info.get(k_) or "")
            if v_ and "x" not in v_.lower():               # LandsMaps hides the digits: keep the deed's own
                vals[k_] = v_
        self.landdoc_use(vals, info.get("rnw"))
        ll = info.get("latlon")
        if ll:
            from core import wanic_survey as S_
            u = S_.to_utm(ll[0], ll[1], "WGS84")
            self.ld_doc.setdefault("deed_links", {}).update(latlon=tuple(ll), utm=(u["E"], u["N"], u["zone"]),
                                                              approx_m=0.0)
            self.ld_doc["landsmaps"] = info
            from core import wanic_parcel as PA_
            lines = [f"ค่าพิกัดแปลงจาก LandsMaps (กลางแปลง): {ll[0]:.8f}, {ll[1]:.8f} (WGS 84) · UTM โซน {u['zone']} "
                     f"N {u['N']:,.3f} E {u['E']:,.3f}", PA_.z_line(ll[0], ll[1]).strip()]
            # the deed's sheet is the authority (owner 1 Jan «โดยยึดระวางเป็นหลัก»): LandsMaps' point is checked against it
            fr = (PA_.deed_links(self.ld_doc.get("fields") or {}) or {}).get("frame")
            use_ll = True
            if fr:
                chk = PA_.in_sheet(fr, ll[0], ll[1])
                if chk["inside"]:
                    lines.append(f"ตรวจกับระวาง {fr[5]}: ค่าพิกัดแปลงอยู่ในกรอบระวาง ✓ (ห่างขอบใกล้สุด {chk['margin_m']:,.0f} ม.)")
                else:
                    use_ll = False
                    lines.append(f"⚠ ค่าพิกัดแปลงของ LandsMaps อยู่นอกกรอบระวาง {fr[5]} ({-chk['margin_m']:,.0f} ม.) — ยึดระวาง"
                                 "เป็นหลัก: ผูกที่กลางระวาง ตรวจเลขระวางหรือแปลงที่ค้นใน LandsMaps อีกครั้ง")
            if len(self.landdoc_pegs()) >= 3 and not self._real_quiet_table() and not use_ll:
                self._ld_tie(self._with_sheet_scale(str(self.ld_doc["fields"]["rawang"])))
                lines += self.table_to_real("กลางระวางในโฉนด (โดยประมาณ)")
            elif len(self.landdoc_pegs()) >= 3 and not self._real_quiet_table():
                self._ld_tie(f"{ll[0]:.8f}, {ll[1]:.8f}")
                lines.append("ผูกพิกัดหมุดที่ค่าพิกัดแปลงของ LandsMaps แล้ว — ทุกแท็บ ผังเมือง Google ใช้ตำแหน่งนี้")
                lines += self.table_to_real("ค่าพิกัดแปลงของ LandsMaps")
            self.ld_out.appendPlainText("\n".join(lines))
        return info

    def table_to_real(self, how: str) -> list:
        """The peg table written on real coordinates once the parcel is tied (owner 1 Jan «จะได้รู้ว่าที่ดินที่นำเข้ามา
        อยู่ที่ไหน N E Z อะไร จึงจะคำนวณได้»): every peg's UTM E N in the tie's datum, and Z from the elevation tiles
        where the table has none. Lines for the output box."""
        from core import wanic_parcel as PA
        self.pa_res = None
        res = self.parcel_run()
        t_ = res.get("tie")
        if not t_:
            return []
        zs = {nm: z for nm, _e, _n, z in self.landdoc_rows()}
        z_, d_ = self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84"
        rows, got_z = [], 0
        for nm, (e, n) in zip(res["names"], t_["pts"]):
            z = zs.get(nm)
            if z is None:
                la, lo = S.from_utm(e, n, z_, d_)[:2]
                if d_ != "WGS84":
                    la, lo, _h = S.shift(la, lo, 0.0, d_, "WGS84", "KMR102")
                z = PA.dem_height(la, lo)
                if z is not None:
                    z = round(z, 2)
                    got_z += 1
            rows.append((nm, e, n, z))
        self.ld_fill(rows)
        self.pa_res = None
        out = [f"ตารางหมุดเป็นพิกัดจริงแล้ว ({how} · {d_} โซน {z_}):"]
        out += [f"  {nm}: N {n:,.3f} E {e:,.3f}" + (f" Z {z:,.2f}" if z is not None else " Z —") for nm, e, n, z in rows]
        out.append(f"  Z: {PA.SOURCE_DEM}" if got_z else "  Z: ต่ออินเทอร์เน็ตเพื่ออ่านระดับประมาณ หรือเดินระดับจากหมุด รทก.")
        return out

    def _real_quiet_table(self) -> bool:
        from core import wanic_parcel as PA
        return PA._real([(e, n) for _m, e, n in self.landdoc_pegs()])

    def landdoc_use(self, vals: dict, rnw=None) -> dict:
        """The checked deed data put to use; the lines of what was done in the output box."""
        from core import wanic_parcel as PA
        f = dict((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        for k, v in vals.items():
            if k == "peg_names":
                f[k] = [x for x in str(v).replace(",", " ").split() if x]
            elif k == "roads":
                f[k] = [x.strip() for x in str(v).split("·") if x.strip()]
            else:
                f[k] = str(v or "").strip()
        self.ld_doc = dict(getattr(self, "ld_doc", None) or {}, fields=f)
        lines = ["ข้อมูลจากเอกสารที่ดิน (ตรวจแล้ว):"]
        if rnw and any(rnw):
            self.ld_rai.setValue(int(rnw[0]))
            self.ld_ngan.setValue(int(rnw[1]))
            self.ld_wa.setValue(float(rnw[2]))
            lines.append(f"  เนื้อที่ {rnw[0]} ไร่ {rnw[1]} งาน {rnw[2]:g} ตร.ว. → ใช้ปรับขนาดแปลงเมื่อคลิกหมุดบนรูป")
        if f.get("peg_names"):
            lines.append("  ชื่อหมุด " + " ".join(f["peg_names"]) + " → เติมในหน้าต่างคลิกหมุดบนรูป")
        if f.get("roads"):
            self.ld_road_name.setText(f["roads"][0])
            lines.append(f"  ถนนที่ติดแปลง «{f['roads'][0]}» → ชื่อถนนในโมเดล/ผังบริเวณ (กด «สร้างถนนตามด้านที่ติดถนน»)")
        prov = f.get("province") or ""
        if prov:
            try:
                from core import wanic_zoning as Z
                Z.set_province(prov)
                lines.append(f"  จังหวัด{prov} → ผังเมืองและประกาศจังหวัดที่ใช้ตรวจ")
            except Exception:                              # noqa: BLE001
                pass
            pn = self._building_panel()
            if pn is not None:
                d = pn.data()
                if not d.get("province"):
                    d["province"] = prov
                    if f.get("amphoe"):
                        d["district"] = f["amphoe"]
                    pn._write(d)
                    lines.append(f"  จังหวัดที่ก่อสร้างของงาน = {prov} (แรงลม แผ่นดินไหว ราคาวัสดุ)")
        links = PA.deed_links(f)
        self.ld_doc["deed_links"] = {k: v for k, v in links.items() if k != "zoning"}
        lines += links["lines"]
        self.ld_out.appendPlainText("\n".join(lines))
        return f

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
            dlg = _TraceDialog(self, path, self.landdoc_rnw())
            pn_ = ((getattr(self, "ld_doc", None) or {}).get("fields") or {}).get("peg_names") or []
            if pn_ and not dlg.names.text().strip():
                dlg.names.setText(" ".join(pn_))           # the deed's peg numbers, in the order checked
            sc_ = ((getattr(self, "ld_doc", None) or {}).get("fields") or {}).get("rawang_scale")
            if sc_ and str(sc_).isdigit():
                dlg.scale.setValue(float(sc_))
            if not dlg.exec():
                return None
            px_pts, scale, dpi, north = dlg.points, dlg.scale.value(), dlg.dpi.value(), dlg.north.value()
            names = [t.strip() for t in dlg.names.text().replace(",", " ").split()]
            r_ = dlg.rnw()
            if r_:                                       # the area typed in the dialog to the panel's boxes
                self.ld_rai.setValue(r_[0])
                self.ld_ngan.setValue(r_[1])
                self.ld_wa.setValue(r_[2])
        else:
            scale, dpi, north = 0.0, 0.0, 0.0
        rnw = self.landdoc_rnw()
        if len(px_pts) < 3:
            raise ValueError("คลิกหมุดอย่างน้อย 3 หมุด")
        if not rnw and not (scale and dpi):
            raise ValueError("กรอกเนื้อที่ตามเอกสาร (ไร่ งาน ตร.ว.) หรือมาตราส่วนของรูปแปลง เพื่อกำหนดขนาด")
        lab_ = ((getattr(self, "ld_doc", None) or {}).get("fields") or {}).get("sketch_labels") or []
        by_lab = LD.names_by_labels(px_pts, [tuple(x) for x in lab_]) if lab_ else []
        if sum(1 for x in by_lab if x) >= max(2, len(px_pts) // 2):
            # owner 1 Jan: each clicked peg named after the number printed beside it on the sketch; a peg with no
            # number read keeps «หมุด n» to be typed (not a number read elsewhere on the page)
            names = [x for x in by_lab]
            miss = [i + 1 for i, x in enumerate(by_lab) if not x]
        else:
            miss = []
        pegs = LD.from_trace(px_pts, names, rnw, 0.0, north, scale, dpi)
        self.ld_fill(pegs)
        if by_lab and any(by_lab):
            self.ld_out.appendPlainText("\nชื่อหมุดจากตัวเลขข้างหมุดบนรูปแผนที่ในโฉนด: " + ", ".join(
                f"{i + 1}={x}" for i, x in enumerate(by_lab) if x) + (
                f" — หมุดที่ {', '.join(str(i) for i in miss)} อ่านเลขไม่ได้ พิมพ์ชื่อในตาราง" if miss else "") +
                " · ตรวจกับโฉนดทุกหมุด")
        self.ld_doc = dict(self.ld_doc or {}, how="คลิกหมุดบนรูปเอกสาร ขนาดตาม" +
                           ("เนื้อที่ในเอกสาร" if rnw else f"มาตราส่วน 1:{scale:,.0f}"))
        self.landdoc_area()
        # the deed's sheet places the pegs at once (approximate) when nothing better is given (owner 1 Jan)
        f_ = (self.ld_doc.get("fields") or {})
        if f_.get("rawang") and not self.pa_k1.text().strip():
            try:
                if self._ld_tie(self._with_sheet_scale(str(f_["rawang"]))):
                    self.ld_out.appendPlainText("ผูกพิกัดหมุดโดยประมาณจากระวางในโฉนดแล้ว — ใส่ค่าพิกัดแปลงจาก LandsMaps หรือ "
                                                "หมุดที่รู้พิกัดเพื่อให้ตรงตำแหน่ง")
                    self.ld_out.appendPlainText("\n".join(self.table_to_real("กลางระวางในโฉนด (โดยประมาณ)")))
            except ValueError as e:
                self.ld_out.appendPlainText(f"ยังผูกพิกัดจากระวางไม่ได้: {e}")
        return pegs

    def ld_fill(self, pegs, used=None):
        """The peg table from [(name, E, N[, Z])], every peg ticked «ใช้» (or those in ``used``)."""
        t = self.ld_tab
        t.blockSignals(True)
        t.clearContents()
        t.setRowCount(max(12, len(pegs) + 2))
        for r, p in enumerate(pegs):
            nm, e, n = p[0], p[1], p[2]
            z = p[3] if len(p) > 3 else None
            for c, t_ in enumerate((str(nm), f"{e:.3f}", f"{n:.3f}", "" if z is None else f"{z:.3f}")):
                t.setItem(r, c, QTableWidgetItem(t_))
            t.setItem(r, 4, self._tick(used is None or r in used))
        t.blockSignals(False)
        self._ld_count()

    @staticmethod
    def _tick(on: bool):
        it = QTableWidgetItem("")
        it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        it.setCheckState(Qt.Checked if on else Qt.Unchecked)
        return it

    def landdoc_rows(self, all_=False):
        """[(name, E, N, Z or None)] of the filled rows — only the ticked ones unless ``all_``; a row with no tick box
        (typed by hand) counts as ticked."""
        out = []
        t = self.ld_tab
        for r in range(t.rowCount()):
            vals = [(t.item(r, c).text().strip() if t.item(r, c) else "") for c in range(4)]
            if not all(vals[:3]):
                continue
            ck = t.item(r, 4)
            if not all_ and ck is not None and ck.checkState() == Qt.Unchecked:
                continue
            try:
                e, n = float(vals[1].replace(",", "")), float(vals[2].replace(",", ""))
            except ValueError:
                raise ValueError(f"แถว {r + 1}: ค่า E หรือ N ไม่ใช่ตัวเลข") from None
            z = None
            if vals[3]:
                try:
                    z = float(vals[3].replace(",", ""))
                except ValueError:
                    z = None
            out.append((vals[0], e, n, z))
        return out

    def landdoc_pegs(self):
        """The ticked pegs as [(name, E, N)] — or, while one parcel of several is worked, that parcel's pegs."""
        one = getattr(self, "_ld_only", None)
        if one is not None:
            return list(one["pegs"])
        return [(nm, e, n) for nm, e, n, _z in self.landdoc_rows()]

    def landdoc_parcels(self) -> list:
        """The parcels of the «หลายแปลง» table on the pegs of the whole table — tied to real coordinates first when
        the table is local and a known peg is given, so every parcel lands where it is."""
        from core import wanic_parcel as PA
        t = self.ld_multi
        rows = [tuple((t.item(r, c).text() if t.item(r, c) else "") for c in range(3)) for r in range(t.rowCount())]
        table = [(nm, e, n) for nm, e, n, _z, _on in self._ld_all_rows()]
        known = {}
        if table and not PA._real([(e, n) for _m, e, n in table]) and self.pa_k1.text().strip():
            known = self._pa_known()
            tied = known and PA.tie([(e, n) for _m, e, n in table], known, [m for m, _e, _n in table])
            if tied:
                table = [(m, e, n) for (m, _e, _n), (e, n) in zip(table, tied["pts"])]
        out = PA.parse_parcels(rows, table)
        if not out:
            raise ValueError("ใส่แปลงในตาราง «หลายแปลง» อย่างน้อย 1 แปลง (ชื่อ และหมุดรอบแปลง)")
        return out

    def _ld_one(self, parcel):
        """Work on one parcel of several (pegs, the document's area); None goes back to the table."""
        self._ld_only = parcel
        self.pa_res = None

    def _ld_count(self):
        if not hasattr(self, "ld_count"):
            return
        try:
            a, u = len(self.landdoc_rows(True)), len(self.landdoc_rows())
        except ValueError:
            return
        self.ld_count.setText(f"ใช้ {u} จาก {a} หมุด" if a else "")

    def _ld_all_rows(self):
        """Every filled row: (name, E, N, Z or None, ticked)."""
        t = self.ld_tab
        out = []
        for r in range(t.rowCount()):
            vals = [(t.item(r, c).text().strip() if t.item(r, c) else "") for c in range(4)]
            if not all(vals[:3]):
                continue
            ck = t.item(r, 4)
            on = ck is None or ck.checkState() != Qt.Unchecked
            z = float(vals[3].replace(",", "")) if vals[3] else None
            out.append((vals[0], float(vals[1].replace(",", "")), float(vals[2].replace(",", "")), z, on))
        return out

    def landdoc_order(self):
        """The ticked pegs in order round the parcel (PA.order_ring_how), first in the table; the others after."""
        from core import wanic_parcel as PA
        rows = self._ld_all_rows()
        on = [r for r in rows if r[4]]
        if len(on) < 3:
            raise ValueError("ติ๊กหมุดหลักเขตอย่างน้อย 3 หมุดก่อน")
        ring, how = PA.order_ring_how(on)
        off = [r for r in rows if not r[4]]
        self.ld_fill([r[:4] for r in ring] + [r[:4] for r in off], used=set(range(len(ring))))
        k = PA.crossings([(r[1], r[2]) for r in ring])
        txt = self.landdoc_area()
        note = f"เรียงหมุด {len(ring)} หมุดรอบแปลง{how} (ตามเข็มนาฬิกา เริ่มที่ {ring[0][0]})"
        if how == "ตามรูปแปลง":
            note += " — เรียงจากตำแหน่งหมุด แปลงที่มีมุมหักเข้าอาจได้รูปต่างจากโฉนด ตรวจกับรูปแปลงในโฉนด แล้วใช้ ▲ ▼ แก้ได้"
        if k:
            note += f" · ⚠ แนวเขตยังตัดกันเอง {k} ครั้ง — ใช้ ▲ ▼ เลื่อนหมุดให้ตรงลำดับในโฉนด"
        self.ld_out.setPlainText(note + "\n\n" + txt)
        return ring, how

    def landdoc_move(self, d: int):
        """Move the selected row up (−1) or down (+1)."""
        t = self.ld_tab
        r = t.currentRow()
        q = r + d
        if r < 0 or q < 0 or q >= t.rowCount():
            return None
        t.blockSignals(True)
        for c in range(t.columnCount()):
            a, b = t.takeItem(r, c), t.takeItem(q, c)
            if b is not None:
                t.setItem(r, c, b)
            if a is not None:
                t.setItem(q, c, a)
        t.blockSignals(False)
        t.setCurrentCell(q, 0)
        self._ld_count()
        return q

    def landdoc_tick(self, how: str):
        """Tick every peg, none, or — «อัตโนมัติ» — the outer ones (the convex hull of all the rows: a parcel's
        corners when the file also holds points inside it; a re-entrant corner is ticked by hand)."""
        t = self.ld_tab
        rows = [r for r in range(t.rowCount()) if all(t.item(r, c) and t.item(r, c).text().strip() for c in range(3))]
        on = set(rows)
        if how == "none":
            on = set()
        elif how == "hull":
            pts = [(float(t.item(r, 1).text().replace(",", "")), float(t.item(r, 2).text().replace(",", "")), r)
                   for r in rows]
            on = {r for _x, _y, r in _hull(pts)}
        t.blockSignals(True)
        for r in rows:
            t.setItem(r, 4, self._tick(r in on))
        t.blockSignals(False)
        self._ld_count()
        if how == "hull" and len(on) >= 3:
            self.landdoc_order()                         # the outer pegs, round the lot
        elif len(on) >= 3:
            self.landdoc_area()
        return sorted(on)

    def zoning_open(self, show=True):
        """ผังเมืองและข้อกำหนดที่ดิน (plugins.wanic_zoning_ui) opened on the parcel (owner 1 Jan «เมื่อนำเข้ามา ให้แสดงข้อมูล
        ได้เลย»): the province of the deed (else the job's), the parcel's middle — its pegs when tied, else the deed's
        sheet — so the colour, the notices' area and the distance to the shore show at once."""
        from plugins.wanic_zoning_ui import ZoningDialog
        f = ((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        prov = str(f.get("province") or "")
        if not prov:
            try:
                pn = self._building_panel()
                prov = str(pn.data().get("province") or "") if pn is not None else ""
            except Exception:                              # noqa: BLE001 — the province is a help
                prov = ""
        e = n = None
        z_ = None
        try:
            c = self._parcel_centre()
            if c is not None:
                e, n = c[0], c[1]
                if c[3] == "Indian 1975":                  # the notices' maps are on WGS 84
                    la, lo = S.from_utm(e, n, c[2], "Indian 1975")[:2]
                    la, lo, _h = S.shift(la, lo, 0, "Indian 1975", "WGS84", "KMR102")   # กมร. 102-2551
                    u = S.to_utm(la, lo, "WGS84", c[2])
                    e, n = u["E"], u["N"]
            zs = [r[3] for r in self.landdoc_rows() if len(r) > 3 and r[3] is not None]
            z_ = sum(zs) / len(zs) if zs else None
        except Exception:                                  # noqa: BLE001 — the dialog opens without a position
            e = n = None
        dlg = ZoningDialog(self, prov, e, n, z_)
        if show:
            dlg.exec()
            try:                                           # what was chosen there goes on the parcel (owner 1 Jan)
                if dlg.colour.currentData() and len(self.landdoc_pegs()) >= 3:
                    self.zoning_on_parcel(prov, dlg.colour.currentData(),
                                          dlg.area.currentData() if dlg.area.count() else None)
            except Exception:                              # noqa: BLE001 — the colour on the parcel is a help
                pass
        return dlg

    def subdivide_open(self):
        """แบ่งแปลง / หักทางสาธารณะ (owner 1 Jan): the user types how many lots, the way's width and the sides it runs
        along (from the parcel's edge), and the side the lots face."""
        from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QSpinBox
        sides = self.road_sides()
        if len(sides) < 3:
            raise ValueError("ต้องมีหมุดรอบแปลงอย่างน้อย 3 หมุดในตาราง")
        try:                                               # each side with the way it faces: «… — ด้านทิศใต้»
            from core import wanic_parcel as PA
            pg_ = self.landdoc_pegs()
            fc_ = {s_["i"]: s_["face"] for s_ in PA._sides([m for m, _e, _n in pg_], [(e, n) for _m, e, n in pg_])}
            sides = [(f"{lab} — ด้านทิศ{fc_[i]}" if i in fc_ else lab, i) for lab, i in sides]
        except Exception:                                  # noqa: BLE001 — the labels are a help
            pass
        dlg = QDialog(self)
        dlg.setWindowTitle("แบ่งแปลงที่ดิน / หักเป็นทางสาธารณะ")
        lay = QVBoxLayout(dlg)
        tip = QLabel("ตัวอย่าง: แบ่ง 4 แปลง · ทางกว้าง 6.00 ม. ตามด้านทิศใต้ (ด้านที่ติดถนน) · แปลงหันหน้าออกทาง — "
                     "โปรแกรมหักแถบทางกว้างตามที่กรอกเข้ามาจากขอบที่ดินตามด้านที่ติ๊ก แล้วแบ่งที่เหลือเป็นแปลงเนื้อที่เท่ากัน "
                     "ทุกแปลงติดทาง")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        f = QFormLayout()
        n_ = QSpinBox()
        n_.setRange(1, 200)
        n_.setValue(4)
        f.addRow("จำนวนแปลงที่จะแบ่ง", n_)
        w_ = QDoubleSpinBox()
        w_.setRange(0.0, 50.0)
        w_.setDecimals(2)
        w_.setSuffix(" ม.")
        w_.setValue(6.0)
        f.addRow("ทางสาธารณะกว้าง (0 = ไม่หัก)", w_)
        lay.addLayout(f)
        lay.addWidget(QLabel("ทางอยู่ตามด้านใดของแปลง (เลือกได้หลายด้าน):"))
        boxes = []
        for lab, i in sides:
            cb = QCheckBox(lab)
            boxes.append((cb, i))
            lay.addWidget(cb)
        fr = QComboBox()
        for lab, i in sides:
            fr.addItem(lab, i)
        f2 = QFormLayout()
        f2.addRow("แปลงหันหน้าออกด้าน (แนวแบ่งตั้งฉากกับด้านนี้)", fr)
        lay.addLayout(f2)
        nm = QLineEdit()
        nm.setPlaceholderText("ชื่อแปลง คั่นด้วยเว้นวรรค (ว่าง = แปลงที่ 1, 2, …)")
        lay.addWidget(nm)

        def pick(_c=None):
            on = [i for cb, i in boxes if cb.isChecked()]
            if on and fr.currentData() not in on:
                fr.setCurrentIndex(fr.findData(on[0]))
        for cb, _i in boxes:
            cb.toggled.connect(pick)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not dlg.exec():
            return None
        return self.subdivide(n_.value(), w_.value(), [i for cb, i in boxes if cb.isChecked()], fr.currentData(),
                              nm.text().split())

    def subdivide(self, lots: int, way_w: float = 0.0, way_sides=(), front=None, names=None) -> dict:
        """The lots and the public way in the model (faces on the ground, a label on each) and the table in the
        panel's output; the result kept in ``self._subdiv`` (core.wanic_subdivide)."""
        from core import wanic_subdivide as SD
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        pegs = self.landdoc_pegs()
        o = (pegs[0][1], pegs[0][2])
        ring = [(e - o[0], n - o[1]) for _m, e, n in pegs]
        r = SD.subdivide(ring, lots, way_w, way_sides, front, names)
        # the new pegs (owner 1 Jan «ให้สร้างหมุดใหม่ สีไม่เหมือนหมุดเดิม … หมุดใดใช้ร่วมกันให้หมายเหตุ»): every corner
        # of every lot and of the way, the deed's pegs kept by name, the rest ม1, ม2, …
        pieces = {lot["name"]: lot["ring"] for lot in r["lots"]}
        for k_, part in enumerate(r["way_parts"]):
            pieces["ทางสาธารณะ" + (f" {k_ + 1}" if len(r["way_parts"]) > 1 else "")] = part
        orig_local = [(m_, e - o[0], n - o[1]) for m_, e, n in pegs]
        N = SD.name_pegs(pieces, orig_local)
        r["pegs"] = N
        keep = [row for row in self._ld_all_rows() if row[0] not in {q[0] for q in N["new"]}]
        rows_ = [row[:4] for row in keep] + [(nm, x + o[0], y + o[1], None) for nm, x, y in N["new"]]
        self.ld_fill(rows_, used={i for i, row in enumerate(keep) if row[4]})
        t_ = self.ld_multi
        t_.setRowCount(max(4, len(N["rings"])))
        for i_, (piece, ring_) in enumerate(N["rings"].items()):
            a_ = next((lot["area"] for lot in r["lots"] if lot["name"] == piece), None)
            if a_ is None:
                a_ = r["way_area"] if len(r["way_parts"]) == 1 else None
            rnw_ = ""
            if a_:
                wa = a_ / 4.0
                rr, rem = divmod(wa, 400.0)
                gg, ww = divmod(rem, 100.0)
                rnw_ = f"{int(rr)}-{int(gg)}-{ww:.1f}"
            for c_, v_ in enumerate((piece, ", ".join(q[0] for q in ring_), rnw_)):
                t_.setItem(i_, c_, QTableWidgetItem(v_))
        groups, labels = [], []
        cols = ((0.78, 0.90, 0.62), (0.95, 0.85, 0.55), (0.70, 0.85, 0.95), (0.95, 0.72, 0.70))
        for k, lot in enumerate(r["lots"]):
            m = Mesh()
            fc = m.add_face([_V(x, y, 0.013) for x, y in lot["ring"]])
            if fc is not None:
                fc.attrs.update({"color": cols[k % len(cols)], "mat": "แปลงแบ่งย่อย"})
            g = Group(m, name=f"{lot['name']} เนื้อที่ {lot['rai']} ({lot['area']:,.2f} ตร.ม.)")
            g.ext = {"wanic_subdivide": {"lot": k, "area": lot["area"]}}
            groups.append(g)
            cx = sum(x for x, _y in lot["ring"]) / len(lot["ring"])
            cy = sum(y for _x, y in lot["ring"]) / len(lot["ring"])
            labels.append(((cx, cy), f"{lot['name']}\n{lot['rai']}"))
        from core import wanic_landdoc as LD_
        sc_ = int(self.ld_scale.currentData() or 0) if hasattr(self, "ld_scale") else 0
        sc_ = sc_ or LD_.scale_for([(m_, x, y) for m_, x, y in orig_local])
        for g_ in LD_.groups([(nm, x, y) for nm, x, y in N["new"]], scale=sc_, new_pegs={q[0] for q in N["new"]}):
            if g_.name.startswith("หมุดหลักเขต"):
                g_.name = f"หมุดใหม่ (แบ่งแยก) {len(N['new'])} หมุด"
                g_.ext = {"wanic_subdivide": {"pegs": [list(q) for q in N["new"]]}}
                groups.append(g_)
        r0_ = LD_.size_at(sc_)
        for nm, x, y in N["new"]:
            labels.append(((x + 1.6 * r0_, y + 1.6 * r0_), nm))
        for part in r["way_parts"]:
            m = Mesh()
            fc = m.add_face([_V(x, y, 0.016) for x, y in part])
            if fc is not None:
                fc.attrs.update({"color": (0.55, 0.55, 0.57), "mat": "ทางสาธารณะ"})
            g = Group(m, name=f"ทางสาธารณะ กว้าง {way_w:.2f} ม. เนื้อที่ {SD.rai_text(r['way_area'])}")
            g.ext = {"wanic_subdivide": {"way": True, "area": r["way_area"]}}
            groups.append(g)
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import (AddTextLabelCommand, CompoundCommand, DeleteGroupCommand, DeleteTextLabelsCommand,
                                      InsertGroupCommand)
            from core.textlabel import TextLabel
            from core import wanic_landdoc as LD
            sc = self.app.scene
            old = [x for x in getattr(sc, "groups", []) or [] if (getattr(x, "ext", None) or {}).get("wanic_subdivide")]
            tl = [TextLabel(_V(x, y, 0.08), _V(0.0, 0.0, 1.2), t, LD.LAYER) for (x, y), t in labels]
            oldl = [t for t in getattr(self, "_subdiv_labels", []) or [] if t in (sc.text_labels or [])]
            cmds = [DeleteGroupCommand(x) for x in old] + ([DeleteTextLabelsCommand(oldl)] if oldl else [])
            cmds += [InsertGroupCommand(g) for g in groups] + [AddTextLabelCommand(t) for t in tl]
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self._subdiv_labels = tl
            self.app.viewport.update()
        lines = [f"\nแบ่งแปลง: เนื้อที่เดิม {SD.rai_text(r['area'])} ({r['area']:,.2f} ตร.ม.)"]
        if r["way_area"]:
            lines.append(f"  หักทางสาธารณะกว้าง {way_w:.2f} ม. ตามด้าน " +
                         ", ".join(lab for lab, i in self.road_sides() if i in [int(x) for x in way_sides]) +
                         f": {SD.rai_text(r['way_area'])} ({r['way_area']:,.2f} ตร.ม.)")
        lines.append(f"  เหลือแบ่ง {SD.rai_text(r['net'])} ({r['net']:,.2f} ตร.ม.) เป็น {len(r['lots'])} แปลงเท่ากัน")
        for lot in r["lots"]:
            lines.append(f"  {lot['name']}: {lot['rai']} ({lot['area']:,.2f} ตร.ม.) · หน้ากว้างประมาณ {lot['width']:,.2f} ม. "
                         f"· ลึกประมาณ {lot['depth']:,.2f} ม." + (f" · ติดทาง {lot['front']:,.2f} ม." if r["way_area"] else ""))
            lines.append("     มุมแปลง (E, N): " + " · ".join(f"({x + o[0]:,.3f}, {y + o[1]:,.3f})" for x, y in lot["ring"]))
        lines.append(f"  หมุดใหม่ {len(N['new'])} หมุด (สีส้ม ต่างจากหมุดเดิมสีดำ) ใส่ในตารางหมุดแล้ว (ไม่ติ๊ก — แปลงเดิมยังใช้หมุด"
                     "เดิม): " + " · ".join(f"{nm} ({x + o[0]:,.3f}, {y + o[1]:,.3f})" for nm, x, y in N["new"]))
        for piece, ring_ in N["rings"].items():
            lines.append(f"  {piece}: หมุด " + ", ".join(q[0] for q in ring_))
        if N["shared"]:
            lines.append("  หมุดร่วม: " + " · ".join(f"{k_} (ร่วมกับ {', '.join(v_)})" for k_, v_ in N["shared"].items()))
        lines.append("  ตาราง «หลายแปลง» ใส่ทุกแปลงแล้ว — กด «📄 ส่งออกรายงานแยกแปลง…» ได้รายงานแปลงละไฟล์ (ระยะ อะซิมุท แบริ่ง "
                     "ทุกหมุด และหมายเหตุหมุดร่วม)")
        # ระเบียบกรมที่ดิน ว่าด้วยการรังวัดสอบเขต แบ่งแยก และรวมโฉนดที่ดิน พ.ศ. 2566 (owner 2 Jan, the regulation sent):
        # ข้อ 13.1 each area to 0.1 ตารางวา, five up · ข้อ 13.3 the parts add up to the whole, each within its allowance ·
        # ข้อ 19 the listing «เนื้อที่รวม … แยก 1 หน้าสำรวจ … เนื้อที่ … คงเหลือ …», the public way as «แบ่งหักที่สาธารณประโยชน์»
        from core import wanic_landsurvey as LS
        parts = [(lot["name"], lot["area"]) for lot in r["lots"]] + (
            [("ทางสาธารณะ", r["way_area"])] if r["way_area"] else [])
        dv = LS.divide(r["area"], parts)
        r["official"] = dv

        def wa_text(wa):
            return LS.official_area(wa * 4.0)
        lines.append(f"\n  รายการแบ่งแยก (ระเบียบกรมที่ดิน พ.ศ. 2566 ข้อ 19 · เนื้อที่ตามข้อ 13.1 และ 13.3):")
        lines.append(f"    เนื้อที่รวม {wa_text(dv['whole'])}")
        left = dv["whole"]
        for k, (nm, _a, wa, ok) in enumerate(dv["rows"], 1):
            left -= wa
            what = "แบ่งหักที่สาธารณประโยชน์" if nm == "ทางสาธารณะ" else "หน้าสำรวจ ............"
            lines.append(f"    แยก {k} {what} ({nm}) เนื้อที่ {wa_text(wa)} · คงเหลือ {wa_text(max(left, 0.0))}"
                         + ("" if ok else " ⚠ ต่างจากที่คำนวณเกินเกณฑ์"))
        lines.append(f"    รวมแปลงแยก {wa_text(dv['sum'])} = เนื้อที่รวม" if abs(dv["sum"] - dv["whole"]) < 1e-6 else
                     f"    ⚠ รวมแปลงแยก {wa_text(dv['sum'])} ไม่เท่าเนื้อที่รวม — เกินเกณฑ์เฉลี่ยความคลาดเคลื่อน รังวัดตรวจสอบใหม่")
        lines.append("    ข้อ 17: เขียนแผนที่ ขีดเส้นสีแดงด้านในรอบแปลงเดิม แปลงแยกขีดเส้นสีเขียวด้านในตามลำดับ · "
                     "ข้อ 15.3: หลักเขตเดิมเขียน «เก่า» สีดำ หลักที่ปักแทนเขียน «เก่าหายปักใหม่» สีแดง")
        for t in r["notes"]:
            lines.append("  ⚠ " + t)
        lines.append("  แนวแบ่งเป็นการออกแบบเบื้องต้น — การแบ่งแยกจริงต้องรังวัดโดยเจ้าพนักงานที่ดินหรือช่างรังวัดเอกชนที่ได้รับอนุญาต")
        self.ld_out.appendPlainText("\n".join(lines))
        self._subdiv = r
        return r

    def _job_province(self) -> str:
        f = ((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        prov = str(f.get("province") or "")
        if not prov:
            try:
                pn = self._building_panel()
                prov = str(pn.data().get("province") or "") if pn is not None else ""
            except Exception:                              # noqa: BLE001
                prov = ""
        return prov

    def control_pegs_near(self, province: str = None, k: int = 5) -> list:
        """The province's control pegs nearest the parcel: [(name, peg, metres, azimuth)] (core.wanic_controlpegs)."""
        from core import wanic_controlpegs as CP
        prov = province or self._job_province()
        c = self._parcel_centre()
        if c is None:
            raise ValueError("ยังไม่ทราบตำแหน่งแปลง — ผูกหมุดแปลงกับพิกัดจริงก่อน (หมุดที่รู้พิกัด หรือค่าพิกัดจาก LandsMaps)")
        e, n, zone, datum = c[0], c[1], c[2], c[3]
        out = []
        for name, p, d, az in CP.near(prov, e, n, k=k * 3, zone=zone):
            if (p.get("datum") or "WGS84") != datum:       # the list's datum to the parcel's (กมร. 102-2551)
                la, lo = S.from_utm(p["E"], p["N"], int(p.get("zone") or zone), p["datum"])[:2]
                la, lo, _h = S.shift(la, lo, 0, p["datum"], datum, "KMR102")
                u = S.to_utm(la, lo, datum, zone)
                p = dict(p, E=u["E"], N=u["N"], datum=datum, note=f"แปลงจาก {p['datum']}")
                d = math.hypot(p["E"] - e, p["N"] - n)
                az = math.degrees(math.atan2(p["E"] - e, p["N"] - n)) % 360.0
            out.append((name, p, d, az))
        return sorted(out, key=lambda x: x[2])[:k]

    def control_pegs_use(self, a: str, b: str, province: str = None):
        """Peg ``a`` as the traverse's start and ``b`` its back sight (the azimuth a → b) in the traverse tab."""
        from core import wanic_controlpegs as CP
        P = dict((nm, p) for nm, p, _d, _az in self.control_pegs_near(province, k=50))
        if a not in P or b not in P:
            raise ValueError("เลือกหมุดหลักฐาน 2 หมุด (จุดตั้งกล้องและหมุดส่องหลัง)")
        pa, pb = P[a], P[b]
        self.t_E.setValue(pa["E"])
        self.t_N.setValue(pa["N"])
        self.t_az.setText(CP.azimuth_dms((pa["E"], pa["N"]), (pb["E"], pb["N"])))
        self.ld_out.appendPlainText(f"\nเริ่มวงรอบที่หมุดหลักฐาน {a} (E {pa['E']:,.3f} N {pa['N']:,.3f}"
                                    + (f" Z {pa['Z']:.3f}" if pa.get("Z") is not None else "") +
                                    f") ส่องหลังไป {b} อาซิมุท {self.t_az.text()} — ที่มา: {pa.get('source', '')}")
        return pa, pb

    def control_pegs_open(self):
        """หมุดหลักฐานจังหวัด: import a list, see the pegs near the parcel, pick two to start the traverse."""
        from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout
        from core import wanic_controlpegs as CP
        prov = self._job_province()
        dlg = QDialog(self)
        dlg.setWindowTitle(f"หมุดหลักฐานแผนที่ จังหวัด{prov or '?'}")
        lay = QVBoxLayout(dlg)
        info = QLabel()
        info.setWordWrap(True)
        lay.addWidget(info)
        t = QTableWidget(0, 7)
        t.setHorizontalHeaderLabels(["หมุด", "E", "N", "Z", "ห่างแปลง (ม.)", "ทิศจากแปลง", "ที่มา"])
        lay.addWidget(t)
        row = QHBoxLayout()
        bimp = QPushButton("นำเข้ารายการหมุด (CSV/Excel/PDF)…")
        cancels = QCheckBox("แทนทั้งชุด (ฉบับเก่ายกเลิก)")
        buse = QPushButton("ใช้ 2 หมุดที่เลือกเป็นจุดเริ่มวงรอบ")
        for w_ in (bimp, cancels, buse):
            row.addWidget(w_)
        lay.addLayout(row)

        def fill():
            try:
                rows = self.control_pegs_near(prov, k=10)
                msg = ""
            except ValueError as ex:
                rows, msg = [(nm, p, None, None) for nm, p in list(CP.pegs(prov).items())[:50]], str(ex)
            t.setRowCount(len(rows))
            for i, (nm, p, d, az) in enumerate(rows):
                vals = [nm, f"{p['E']:,.3f}", f"{p['N']:,.3f}", "" if p.get("Z") is None else f"{p['Z']:.3f}",
                        "" if d is None else f"{d:,.1f}", "" if az is None else f"{az:.1f}°",
                        f"{p.get('source', '')} {p.get('issued', '')}".strip() + (f" ({p['note']})" if p.get("note") else "")]
                for j, v_ in enumerate(vals):
                    t.setItem(i, j, QTableWidgetItem(v_))
            t.resizeColumnsToContents()
            info.setText(" · ".join(x for x in (f"{len(CP.pegs(prov))} หมุดในจังหวัด{prov}" if prov else
                                                 "ยังไม่ทราบจังหวัดของงาน", CP.due(prov) if prov else "", msg) if x))

        def imp():
            path, _f = QFileDialog.getOpenFileName(dlg, "รายการหมุดหลักฐานแผนที่", "",
                                                   "รายการหมุด (*.csv *.tsv *.txt *.xlsx *.xls *.pdf)")
            if not path:
                return
            r = CP.import_list(prov, path, cancels=cancels.isChecked())
            self.ld_out.appendPlainText(f"\nนำเข้าหมุดหลักฐานจังหวัด{prov}: ใหม่ {r['added']} ปรับปรุง {r['updated']} "
                                        f"คงเดิม {r['kept']} (รวม {r['count']} หมุด)")
            fill()

        def use():
            sel = sorted({i.row() for i in t.selectedIndexes()})
            if len(sel) != 2:
                raise ValueError("เลือก 2 แถว: จุดตั้งกล้อง แล้วหมุดส่องหลัง")
            self.control_pegs_use(t.item(sel[0], 0).text(), t.item(sel[1], 0).text(), prov)
            dlg.accept()
        bimp.clicked.connect(lambda: _safe(self, imp))
        buse.clicked.connect(lambda: _safe(self, use))
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not prov:
            raise ValueError("ยังไม่ทราบจังหวัดของงาน — นำเข้าโฉนดหรือเลือกจังหวัดในแผงอาคารก่อน")
        fill()
        dlg.resize(820, 420)
        dlg.exec()
        return dlg

    # the colours of the land-use plans (กฎกระทรวง/ประกาศผังเมืองรวม: the legend of the map)
    ZONE_RGB = (("เขียวมะกอก", (0.50, 0.50, 0.00)), ("เขียวอ่อน", (0.62, 0.86, 0.50)), ("เขียว", (0.10, 0.62, 0.15)),
                ("เหลือง", (1.00, 0.92, 0.20)), ("ส้ม", (1.00, 0.60, 0.15)), ("น้ำตาลอ่อน", (0.80, 0.62, 0.42)),
                ("น้ำตาล", (0.60, 0.33, 0.13)), ("แดง", (0.90, 0.12, 0.12)), ("ม่วงอ่อน", (0.80, 0.62, 0.90)),
                ("ม่วง", (0.55, 0.20, 0.70)), ("เม็ดมะปราง", (0.93, 0.55, 0.40)), ("ชมพู", (1.00, 0.62, 0.75)),
                ("น้ำเงิน", (0.10, 0.25, 0.75)), ("ฟ้า", (0.45, 0.75, 0.95)), ("เทา", (0.75, 0.75, 0.75)))

    def zoning_on_parcel(self, province: str = None, colour: str = None, area: str = None):
        """The plan's colour on the parcel in the model and what may be built there (owner 1 Jan «สีผังเมืองบนแปลง และบอก
        ว่าสร้างอะไรได้»): the parcel tinted in its land-use colour (read from the notice's map where the program has
        it, else the colour chosen in the zoning window), its name on it, and every building use checked — ✓ main use
        · ✗ a prohibition (with its article) · ⚠ other use within the share the article allows."""
        from core import wanic_zoning as Z
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ต้องมีหมุดแปลงอย่างน้อย 3 หมุด")
        f = ((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        prov = province or str(f.get("province") or "")
        if not prov:
            pn = self._building_panel()
            prov = str(pn.data().get("province") or "") if pn is not None else ""
        src = "เลือกในหน้าตรวจผังเมือง"
        if not colour:
            dlg = self.zoning_open(show=False)
            w = getattr(dlg, "where", {}) or {}
            colour = w.get("colour") or ""
            src = f"แผนที่ท้ายประกาศ ({w.get('plan_doc', '')})"
            if not area and dlg.area.count():
                area = dlg.area.currentData()
        if not colour:
            raise ValueError("ยังไม่ทราบสีผังเมืองของแปลง — เปิด «ผังเมืองและข้อกำหนดที่ดิน» เลือกสีที่ดินตามแผนที่ผังเมือง "
                             "(LandsMaps ชั้น «ผังเมือง») แล้วกดปิด")
        base = str(colour).partition("|")[0]
        rgb = next((c for k, c in self.ZONE_RGB if k in base), (0.85, 0.85, 0.85))
        o = (pegs[0][1], pegs[0][2])
        ring = [(e - o[0], n - o[1]) for _m, e, n in pegs]
        m = Mesh()
        fc = m.add_face([_V(x, y, 0.012) for x, y in ring])
        if fc is None:
            raise ValueError("สร้างพื้นสีบนแปลงไม่ได้ — ตรวจลำดับหมุดรอบแปลง")
        fc.attrs.update({"color": rgb, "mat": "สีผังเมือง", "alpha": 0.55})
        z = next((z for z in Z.plan_zones(prov, area) if Z._norm(z.get("colour")) == Z._norm(base)), None)
        kind = (z or {}).get("name") or ""
        uses = []
        for u in Z.USES:
            res = Z.check(prov, colour, u, area=area)
            st = [s_ for s_, _t in res]
            arts = [t for s_, t in res if s_ == "ห้าม"]
            if "ห้าม" in st:
                uses.append(("✗", u, arts[0].replace("ห้าม: ", "")[:160]))
            elif "ได้" in st:
                uses.append(("✓", u, "การใช้ประโยชน์หลักของที่ดินประเภทนี้"))
            else:
                uses.append(("⚠", u, "กิจการอื่น — ทำได้ตามสัดส่วน/เงื่อนไขของข้อนี้"))
        g = Group(m, name=f"ผังเมือง: ที่ดิน{base}" + (f" ({kind})" if kind else ""))
        g.ext = {"wanic_zoning_parcel": {"province": prov, "colour": colour, "area": area, "kind": kind,
                                          "doc": (z or {}).get("doc", ""), "article": (z or {}).get("article", ""),
                                          "source": src, "uses": uses}}
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import AddTextLabelCommand, CompoundCommand, DeleteGroupCommand, DeleteTextLabelsCommand
            from core.textlabel import TextLabel
            from core import wanic_landdoc as LD
            sc = self.app.scene
            old = [x for x in getattr(sc, "groups", []) or [] if (getattr(x, "ext", None) or {}).get("wanic_zoning_parcel")]
            cx = sum(x for x, _y in ring) / len(ring)
            cy = sum(y for _x, y in ring) / len(ring)
            lab = TextLabel(_V(cx, cy, 0.08), _V(0.0, 0.0, 1.5), f"ที่ดิน{base}" + (f" · {kind}" if kind else ""), LD.LAYER)
            oldl = [t for t in getattr(self, "_zoning_label", []) or [] if t in (sc.text_labels or [])]
            cmds = [DeleteGroupCommand(x) for x in old] + ([DeleteTextLabelsCommand(oldl)] if oldl else [])
            from core.history import InsertGroupCommand
            cmds += [InsertGroupCommand(g), AddTextLabelCommand(lab)]
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self._zoning_label = [lab]
            self.app.viewport.update()
        self.ld_out.appendPlainText(
            f"\nผังเมืองบนแปลง: ที่ดิน{base}" + (f" ประเภท{kind}" if kind else "") +
            (f" — {(z or {}).get('doc', '')} {(z or {}).get('article', '')}" if z else "") + f" (สีจาก{src})\n"
            "สร้างอะไรได้บ้าง:\n" + "\n".join(f"  {a} {u}: {t}" for a, u, t in uses) +
            "\n  (✓ ใช้ประโยชน์หลัก · ✗ มีข้อห้ามในข้อนี้ — อ่านข้อยกเว้น · ⚠ ทำได้ตามเงื่อนไข) — ยืนยันกับสำนักงานโยธาธิการ"
            "และผังเมืองจังหวัดก่อนยื่นขออนุญาต")
        return g

    def landdoc_rnw(self):
        one = getattr(self, "_ld_only", None)
        if one is not None:
            return one.get("rnw")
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

    # ---- the parcel: directions, angles, closure, adjustment, report (owner 30 Dec) ----------------------------
    def _tab_parcel(self, w):
        """One set of pegs — the «เอกสารที่ดิน → หมุด» table — for every number here, the model and the report."""
        from core import wanic_parcel as PA
        v = QVBoxLayout(w)
        v.addWidget(QLabel("ใช้หมุดชุดเดียวกับแท็บ «เอกสารที่ดิน → หมุด»: ระยะ อะซิมุท แบริ่ง ΔE ΔN ทิศของด้าน "
                           "มุมภายใน มุมเบี่ยงเบน ตรวจการปิดวงรอบ ปรับแก้ ผูกพิกัดจริง เนื้อที่ ผังเมือง และรายงาน PDF"))
        f = QFormLayout()
        self.pa_method = QComboBox()
        self.pa_method.addItem("กฎเข็มทิศ (Bowditch) — แก้ตามความยาวด้าน", "bowditch")
        self.pa_method.addItem("กฎทรานซิต (Transit) — แก้ตาม |ΔE| |ΔN|", "transit")
        f.addRow("วิธีปรับแก้", self.pa_method)
        self.pa_order = QComboBox()
        for k_, (t_, r_) in PA.ORDERS.items():
            self.pa_order.addItem(f"{k_} — มุม {t_:g}″√n · อัตราส่วน 1:{r_:,}", k_)
        self.pa_order.setCurrentIndex(max(0, self.pa_order.findData(PA.DEFAULT_ORDER)))
        f.addRow("เกณฑ์ความถูกต้อง (FGCC)", self.pa_order)
        kr = QHBoxLayout()
        self.pa_k1, self.pa_k2 = QLineEdit(), QLineEdit()
        self.pa_k1.setPlaceholderText("หมุดที่รู้พิกัด: ชื่อ, E, N  เช่น หมุด 1, 430000.000, 870000.000")
        self.pa_k2.setPlaceholderText("หมุดที่ 2 (ถ้ามี — หมุนและปรับมาตราส่วนด้วย)")
        kr.addWidget(self.pa_k1, 1)
        kr.addWidget(self.pa_k2, 1)
        f.addRow("ผูกพิกัดจริง (UTM)", kr)
        v.addLayout(f)
        row = QHBoxLayout()
        b1 = QPushButton("🧮 คำนวณ ทิศ มุม ปิดวงรอบ ปรับแก้")
        b1.clicked.connect(lambda: _safe(self, self.parcel_run))
        b2 = QPushButton("✔ ใช้พิกัดที่ปรับแก้/ผูกแล้ว กับตารางหมุด")
        b2.setToolTip("แทนค่า E N ในแท็บ «เอกสารที่ดิน → หมุด» ด้วยค่าที่ผูกพิกัดจริง (หรือปรับแก้) — แล้วกด "
                      "«สร้างหมุดและผิวที่ดินในโมเดล» ใหม่ ทุกแท็บและผังบริเวณใช้ค่าเดียวกัน")
        b2.clicked.connect(lambda: _safe(self, self.parcel_apply))
        b3 = QPushButton("📄 รายงาน PDF…")
        b3.clicked.connect(lambda: _safe(self, self.parcel_report))
        # owner 30 Dec: the adjusted pegs on Google Earth and Google Maps, one button each
        b4 = QPushButton("🌍 Google Earth")
        b4.setToolTip("เปิดไฟล์ KML (หมุดทุกหมุด + แนวเขต) ด้วย Google Earth ในเครื่อง และเปิด Google Earth บนเว็บที่ตำแหน่งแปลง "
                      "— ใช้พิกัดที่ปรับแก้และผูกพิกัดจริงแล้ว แปลงเป็นละติจูด/ลองจิจูด WGS 84")
        b4.clicked.connect(lambda: _safe(self, self.parcel_earth))
        b5 = QPushButton("🗺 Google Maps")
        b5.setToolTip("เปิด Google Maps ที่กลางแปลง (ละติจูด/ลองจิจูด WGS 84 จากพิกัดที่ปรับแก้)")
        b5.clicked.connect(lambda: _safe(self, self.parcel_maps))
        for b_ in (b1, b2, b3, b4, b5):
            row.addWidget(b_)
        v.addLayout(row)
        self.pa_out = QTextEdit()
        self.pa_out.setReadOnly(True)
        self.pa_out.setMinimumHeight(360)
        v.addWidget(self.pa_out, 1)
        self.pa_res = None

    def _pa_known(self) -> dict:
        if getattr(self, "_ld_only", None) is not None:
            return {}                                    # the parcels were tied with the whole table
        out = {}
        for e_ in (self.pa_k1, self.pa_k2):
            t_ = e_.text().strip()
            if not t_:
                continue
            parts = [x.strip() for x in t_.replace("\t", ",").split(",") if x.strip()]
            if len(parts) == 1:
                parts = t_.split()
            try:
                nums = [float(x.replace(" ", "")) for x in parts]
            except ValueError:
                nums = None
            if nums is not None and len(nums) == 2:
                # «E, N» with no name (owner 30 Dec): the peg in the table with those very values, else the first
                # ticked peg
                pegs = self.landdoc_pegs()
                hit = next((nm for nm, e, n in pegs if abs(e - nums[0]) < 0.0015 and abs(n - nums[1]) < 0.0015), None)
                if hit is None and not pegs:
                    raise ValueError("ใส่หมุดในตารางก่อน")
                out[hit or pegs[0][0]] = (nums[0], nums[1])
                continue
            try:
                if len(parts) < 3:
                    raise ValueError
                out[parts[0]] = (float(parts[1].replace(" ", "")), float(parts[2].replace(" ", "")))
            except ValueError:
                # owner 1 Jan (the report stopped on «4625»): a sheet number, a lat/long or a link in the box is
                # read as such; anything else is left out with a note — the report goes on in local coordinates
                from core import wanic_parcel as PA
                try:
                    loc = PA.locate(self._with_sheet_scale(t_), self.landdoc_pegs())
                except ValueError:                          # fewer than 3 pegs yet
                    loc = None
                if loc is not None:
                    out.update(loc["known"])
                    continue
                sh = PA.l7018_of(t_)
                note = (self._l7018_note(sh) if sh else
                        f"⚠ ช่องหมุดที่รู้พิกัด «{t_}» อ่านไม่ได้ — ไม่ได้ใช้ (รายงานเป็นพิกัดท้องถิ่น) · ใส่ ชื่อ, E, N "
                        "หรือ ละติจูด, ลองจิจูด หรือเลขระวางพร้อมมาตราส่วน เช่น 4625 II 2400-2 (1:1000)")
                out_box = getattr(self, "ld_out", None)
                if out_box is not None and note not in out_box.toPlainText():
                    out_box.appendPlainText(note)
        return out

    def parcel_run(self):
        from core import wanic_parcel as PA
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ใส่หมุดในแท็บ «เอกสารที่ดิน → หมุด» อย่างน้อย 3 หมุดก่อน")
        rnw = self.landdoc_rnw()
        deed = (rnw[0] * 1600 + rnw[1] * 400 + rnw[2] * 4) if rnw else None
        res = PA.analyse(pegs, self.pa_method.currentData(), self.pa_order.currentData(), self._pa_known(), deed)
        self.pa_res = res
        txt = PA.lines(res)
        z = self._pa_zoning(res)
        if z:
            txt += [""] + z
        self.pa_out.setPlainText("\n".join(txt))
        return res

    def _pa_zoning(self, res) -> list:
        """The zoning base data at the parcel's middle, once it sits on real coordinates."""
        t_ = res.get("tie")
        pts = t_["pts"] if t_ else res["pts"]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        if not (100_000 < cx < 900_000 and 100_000 < cy < 2_500_000):
            return ["ผังเมือง: ยังไม่ได้ผูกพิกัดจริง — ใส่หมุดที่รู้พิกัด UTM อย่างน้อย 1 หมุด"]
        try:
            from core import wanic_zoning as Z
            prov = Z.chosen_province()
            w_ = Z.locate(prov, cx, cy) if prov else {"notes": []}
        except Exception:                                  # noqa: BLE001 — the zoning is a help
            return []
        o = [f"ผังเมือง ณ กลางแปลง (E {cx:,.2f} N {cy:,.2f}) จังหวัด{prov or '-'}:"]
        if w_.get("colour"):
            o.append(f"  ที่ดิน{w_['colour']} ({w_['plan_doc']})")
        if w_.get("env_label"):
            o.append(f"  เขตคุ้มครองสิ่งแวดล้อม บริเวณที่ {w_['env_label']} ({w_['env_doc']})")
        if w_.get("shore_m") is not None:
            o.append(f"  ห่างแนวชายฝั่งทะเลประมาณ {w_['shore_m']:,.0f} ม.")
        o += [f"  {n_}" for n_ in w_.get("notes") or []]
        try:                                               # distances from the parcel's boundary (owner 30 Dec)
            from core import wanic_parcel_map as PM_
            rows = PM_.distances(prov, res) if prov else []
            if rows:
                o.append("ระยะจากแนวเขตแปลง (จุดที่ใกล้ที่สุด เป็นเส้นตรง):")
                o += [f"  {r_['name']}: {r_['d']:,.0f} ม." for r_ in rows[:10]]
        except Exception:                                  # noqa: BLE001 — a help
            pass
        if len(o) == 1:
            o.append("  ยังไม่มีข้อมูลแผนที่ท้ายประกาศของจังหวัดนี้ — ตั้งจังหวัดในหน้าต่าง «ผังเมืองและข้อกำหนดที่ดิน»")
        return o

    def _pa_geo(self):
        from core import wanic_parcel as PA
        res = self.pa_res or self.parcel_run()
        rows = PA.geo(res, self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84")
        if not rows:
            raise ValueError("ยังไม่ได้ผูกพิกัดจริง — ใส่หมุดที่รู้พิกัด UTM อย่างน้อย 1 หมุด (หรือนำเข้า CSV ที่เป็นพิกัด UTM)")
        return res, rows

    def parcel_maps(self, open_=True):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from core import wanic_parcel as PA
        _res, rows = self._pa_geo()
        url = PA.maps_url(rows)
        if open_:
            QDesktopServices.openUrl(QUrl(url))
        self.pa_out.append(f"\nGoogle Maps: {url}\n" + "\n".join(
            PA.utm_steps_text(rows, self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84")
            + [""] + PA.sheets_text(rows)))
        return url

    def parcel_earth(self, path=None, open_=True):
        import os
        import tempfile
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from core import wanic_parcel as PA
        _res, rows = self._pa_geo()
        path = path or os.path.join(tempfile.gettempdir(), "WANICNSURVEY_แปลงที่ดิน.kml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(PA.kml(rows, "แปลงที่ดิน"))
        url = PA.earth_url(rows)
        if open_:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))     # Google Earth Pro, when it is installed
            QDesktopServices.openUrl(QUrl(url))                    # and Google Earth on the web, at the parcel
        self.pa_out.append(f"\nGoogle Earth: {url}\nไฟล์ KML ({len(rows)} หมุด): {path}\n" + "\n".join(
            PA.utm_steps_text(rows, self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84")
            + [""] + PA.sheets_text(rows)))
        return path, url

    def parcel_apply(self):
        res = self.pa_res or self.parcel_run()
        t_ = res.get("tie")
        pts = t_["pts"] if t_ else res["closure"]["adjusted"]
        zs = {nm: z for nm, _e, _n, z in self.landdoc_rows()}
        self.ld_fill([(nm, p[0], p[1], zs.get(nm)) for nm, p in zip(res["names"], pts)])
        self.pa_out.append("\nใช้ค่า" + ("ที่ผูกพิกัดจริง" if t_ else "ที่ปรับแก้") + "กับตารางหมุดแล้ว — กด «สร้างหมุดและผิว"
                           "ที่ดินในโมเดล» ในแท็บเอกสารที่ดินอีกครั้ง")
        self.pa_res = None

    def parcel_report(self):
        from core import wanic_parcel_report as PR
        res = self.pa_res or self.parcel_run()
        path, _ = QFileDialog.getSaveFileName(self, "รายงานการคำนวณแปลงที่ดิน", "รายงานแปลงที่ดิน.pdf", "PDF (*.pdf)")
        if not path:
            return
        info = {"project": self.ld_path.text().strip() if hasattr(self, "ld_path") else "",
                "engineer": "", "qualification": ""}
        try:
            from core import wanic_calc as C_
            d0 = getattr(C_, "DEFAULTS", None) or {}
            info["engineer"] = d0.get("engineer", "")
            info["qualification"] = d0.get("qualification", "")
        except Exception:                                  # noqa: BLE001 — the report's footer only
            pass
        try:
            from core import wanic_parcel as PA
            info["geo"] = PA.geo(res, self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84")
            info["zone"], info["datum"] = self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84"
        except Exception:                                  # noqa: BLE001 — the table is a help
            info["geo"] = []
        info["road_curves"] = self.road_curves_all()        # owner 1 Jan: every curve in the report (ทช.)
        info["road_origin"] = self._road_origin()
        info["stake_arc"] = float(self.ld_sta_step.currentData() or 25) if hasattr(self, "ld_sta_step") else 25.0
        n = PR.write(path, res, info, self._pa_zoning(res))
        self.pa_out.append(f"\nบันทึกรายงาน {n} หน้า: {path}")

    def _ld_real(self, ask=True) -> bool:
        """The pegs on real coordinates: UTM already in the table, a known peg in the parcel tab, or one asked now."""
        from core import wanic_parcel as PA
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน")
        if PA._real([(e, n) for _nm, e, n in pegs]) or (self.pa_k1.text().strip() and self._pa_known()):
            return True                                    # a box that reads as nothing is not a tie (owner 1 Jan)
        if not ask:
            return False
        from PySide6.QtWidgets import QInputDialog
        t_, ok = QInputDialog.getText(self, "ผูกพิกัดจริง", f"ตารางหมุดเป็นพิกัดท้องถิ่น — ใส่อย่างใดอย่างหนึ่ง:\n"
                                      f"• พิกัด UTM ของหมุดที่รู้ค่า: ชื่อหมุด, E, N  (เช่น {pegs[0][0]}, 432400.000, 871500.000)\n"
                                      "• ค่าพิกัดแปลงจาก LandsMaps หรือจุดบน Google Maps: ละติจูด, ลองจิจูด (เช่น 7.912345, 98.354321)"
                                      " หรือวางลิงก์ Google Maps\n• เลขระวางในโฉนด (เช่น 4624 I 2874-07 (1:1000)) — ได้ตำแหน่งโดยประมาณ",
                                      text=(self.ld_doc or {}).get("rawang", "") if hasattr(self, "ld_doc") else "")
        if not ok or not t_.strip():
            return False
        return self._ld_tie(t_.strip())

    def _with_sheet_scale(self, text: str) -> str:
        """A sheet number typed without its scale takes the deed's «มาตราส่วนในระวาง» when the deed was read."""
        import re
        f = ((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        sc = str(f.get("rawang_scale") or "").replace(",", "")
        if sc and re.match(r"^\s*\d{4}\s*(IV|I{1,3}|[1-4])\s*\d{4}\s*-\s*\d{1,2}\s*$", text) and "1:" not in text:
            return f"{text.strip()} (1:{sc})"
        return text

    def _ld_tie(self, text: str) -> bool:
        """A latitude/longitude, a Google Maps link or a sheet number → the pegs tied there; else «name, E, N»."""
        from core import wanic_parcel as PA
        text = self._with_sheet_scale(text)
        loc = PA.locate(text, self.landdoc_pegs())
        if loc is None:
            import re
            parts = [x for x in re.split(r"[,\t]+", text) if x.strip()]
            try:
                ok = len(parts) >= 3 and all(float(x.replace(" ", "")) or True for x in parts[1:3])
            except ValueError:
                ok = False
            sh = PA.l7018_of(text)
            if not ok and sh:                          # owner 1 Jan: «4625» is an L7018 sheet, not a peg
                self.ld_out.appendPlainText(self._l7018_note(sh))
                return False
            if not ok:
                if re.match(r"^\s*\d{4}\b", text):
                    raise ValueError(f"เลขระวาง «{text}» ต้องมีมาตราส่วนด้วย เช่น 4625 II 2400-2 (1:1000) — หมายเลขแผ่นย่อย "
                                     "(-1, -2 …) ขึ้นกับมาตราส่วน ดูมาตราส่วนที่พิมพ์ในโฉนดหรือรูปแผนที่")
                raise ValueError(f"อ่านตำแหน่ง «{text}» ไม่ได้ — ใส่ ชื่อหมุด, E, N หรือ ละติจูด, ลองจิจูด "
                                 "หรือลิงก์ Google Maps หรือเลขระวางพร้อมมาตราส่วน")
            self.pa_k1.setText(text)
            return True
        (nm, (E, N)), = loc["known"].items()
        self.ld_zone.setCurrentIndex(max(self.ld_zone.findData(loc["zone"]), 0))
        self.ld_datum.setCurrentText(loc["datum"])
        self.pa_k1.setText(f"{nm}, {E:.3f}, {N:.3f}")
        self.pa_k2.clear()
        self.ld_doc = dict(getattr(self, "ld_doc", None) or {}, located=loc)
        self.ld_out.appendPlainText("ตำแหน่งแปลง: " + loc["how"] + f"\nผูก {nm} ที่ E {E:,.3f} N {N:,.3f} "
                                    f"({loc['datum']} โซน {loc['zone']}) · ทิศของรูปแปลงตามเอกสาร (ทิศเหนือขึ้น)"
                                    f"\nที่มา: {PA.SOURCE_LOCATE}")
        return True

    def landdoc_report(self, path=None, scope="both"):
        """The whole survey of this parcel as one PDF, with its sources (owner 31 Dec); ``scope`` (owner 2 Jan):
        "parcel" the parcel alone, "road" the roads alone (no pegs needed), "both" the two in one book."""
        from core import wanic_parcel as PA, wanic_parcel_report as PR
        if scope == "road":
            return self._road_report(path)
        if len(self.landdoc_pegs()) < 3:
            raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน — แนบเอกสารที่ดิน นำเข้า CSV หรือคลิกหมุดบนรูปเอกสาร")
        if path is None:
            name = "รายงานแปลงที่ดินและถนน.pdf" if scope == "both" else "รายงานแปลงที่ดิน.pdf"
            path, _ = QFileDialog.getSaveFileName(self, PR.SCOPES.get(scope, "รายงานการสำรวจแปลงที่ดิน"), name, "PDF (*.pdf)")
            if not path:
                return None
        self.pa_res = None
        res = self.parcel_run()
        z_, d_ = self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84"
        doc = dict(getattr(self, "ld_doc", None) or {})
        rnw = self.landdoc_rnw()
        if rnw:
            doc["rnw"] = rnw
        one = getattr(self, "_ld_only", None)
        if one is not None:
            doc["parcel_name"] = one["name"]
            doc["shared"] = one.get("shared") or {}
            doc["fields"] = dict(doc.get("fields") or {})
        info = {"project": self.ld_path.text().strip(), "engineer": "", "qualification": "", "doc": doc,
                "zone": z_, "datum": d_, "opener": getattr(self, "_report_opener", None),
                "book": True}                            # a cover and contents (owner 31 Dec)
        try:
            from core import wanic_calc as C_
            d0 = getattr(C_, "DEFAULTS", None) or {}
            info["engineer"], info["qualification"] = d0.get("engineer", ""), d0.get("qualification", "")
        except Exception:                                  # noqa: BLE001 — the footer only
            pass
        real = PA._real([p for p in (res.get("tie") or {}).get("pts") or res["pts"]])
        info["geo"] = PA.geo(res, z_, d_) if real else []
        info["road_curves"] = self.road_curves_all() if scope != "parcel" else []   # owner 1 Jan: every curve (ทช.)
        info["road_origin"] = self._road_origin()
        info["stake_arc"] = float(self.ld_sta_step.currentData() or 25) if hasattr(self, "ld_sta_step") else 25.0
        info["scope"] = scope
        n = PR.write(path, res, info, self._pa_zoning(res))
        self.ld_out.appendPlainText(f"\nบันทึก{PR.SCOPES.get(scope, 'รายงานแปลงที่ดิน')} {n} หน้า: {path}" +
                                    ("" if real else "\n(ยังไม่ผูกพิกัดจริง — รายงานไม่มีหน้าละติจูด/ลองจิจูดและระวาง: "
                                                     "กด «หาตำแหน่งที่ดินและสร้างแปลง» ก่อน)"))
        return n

    def _road_report(self, path=None):
        """The roads' report alone (owner 2 Jan): every curve of the roads in the model, no parcel needed."""
        from core import wanic_parcel_report as PR
        curves = self.road_curves_all()
        if not curves:
            raise ValueError("ยังไม่มีถนนที่มีโค้งในโมเดล — สร้างถนนก่อน (ถนนตามแผนที่ หรือ สร้างถนนจากเส้นที่เลือก)")
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, PR.SCOPES["road"], "รายงานถนน.pdf", "PDF (*.pdf)")
            if not path:
                return None
        info = {"road_curves": curves, "road_origin": self._road_origin(), "book": True,
                "stake_arc": float(self.ld_sta_step.currentData() or 25) if hasattr(self, "ld_sta_step") else 25.0}
        try:
            from core import wanic_calc as C_
            d0 = getattr(C_, "DEFAULTS", None) or {}
            info["engineer"], info["qualification"] = d0.get("engineer", ""), d0.get("qualification", "")
        except Exception:                                  # noqa: BLE001 — the footer only
            pass
        n = PR.write_roads(path, info)
        self.ld_out.appendPlainText(f"\nบันทึก{PR.SCOPES['road']} {n} หน้า ({len(curves)} โค้ง): {path}")
        return n

    def _ld_frames(self):
        """(table pegs, real pegs, zone, datum, to_table(E, N)) — the table's grid and the real one (the same when
        the table is on UTM; a tie by the known peg otherwise)."""
        from core import wanic_parcel as PA
        table = self.landdoc_pegs()
        if len(table) < 3:
            raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน")
        z_, d_ = self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84"
        if PA._real([(e, n) for _m, e, n in table]):
            return table, table, z_, d_, (lambda E, N: (E, N))
        known = self._pa_known()
        names = [m for m, _e, _n in table]
        t = PA.tie([(e, n) for _m, e, n in table], known, names)
        if not t:
            raise ValueError("ยังไม่ได้ผูกพิกัดจริง — กด «หาตำแหน่งที่ดินและสร้างแปลง» หรือใส่หมุดที่รู้พิกัดก่อน")
        real = [(m, e, n) for m, (e, n) in zip(names, t["pts"])]
        i0 = names.index(t["known"][0])
        E0, N0 = t["pts"][i0]
        c, s_ = math.cos(math.radians(t["rot"])), math.sin(math.radians(t["rot"]))
        sc = t["scale"] or 1.0
        p0 = table[i0][1], table[i0][2]

        def to_table(E, N):
            u, w = (E - E0) / sc, (N - N0) / sc
            return p0[0] + c * u - s_ * w, p0[1] + s_ * u + c * w
        return table, real, z_, d_, to_table

    def _building_panel(self):
        return getattr(getattr(self.app, "window", None), "_wanic_building", None) if self.app is not None else None

    def _site_info_put(self, **kw):
        """Into the building's drawing info (the site plan reads it) — or kept here when there is no building."""
        pn = self._building_panel()
        if pn is None:
            self.ld_doc = dict(getattr(self, "ld_doc", None) or {}, **kw)
            return False
        d = pn.data()
        info = d.setdefault("drawing_info", {})
        info.update(kw)
        lot = info.get("site_lot")
        if isinstance(lot, dict) and kw.get("site_roads"):
            from core import wanic_site_imagery as SIM
            r0 = kw["site_roads"][-1]
            try:
                lot["road_edge"] = SIM.nearest_edge([tuple(p) for p in lot["pts"]], [tuple(p) for p in r0["pts"]])
            except (KeyError, TypeError, ValueError):
                pass
            lot["road_w"], lot["road_name"] = r0["w"], r0["name"]
        pn._write(d)
        return True

    def landdoc_imagery(self, opener=None):
        """The satellite picture of the parcel and 50 m round it into the model at the pegs' place (under the pegs
        and the boundary), and with the street map of 250 m round it into the site plan (owner 31 Dec)."""
        import base64
        import hashlib
        import os
        from core import wanic_site_imagery as SIM
        from core.image_plane import ImagePlane
        table, real, z_, d_, to_table = self._ld_frames()
        opener = opener or getattr(self, "_report_opener", None)
        radius = float(self.ld_radius.currentData() or 50) if hasattr(self, "ld_radius") else 50.0
        sat = SIM.picture(real, z_, d_, radius, "esri", opener)
        if sat is None:
            raise ValueError("ไม่ได้ภาพถ่ายดาวเทียม — ต่ออินเทอร์เน็ตแล้วกดใหม่")
        street = SIM.picture(real, z_, d_, 250.0, "esri_street", opener)
        corners_t = [to_table(E, N) for E, N in sat["corners"]]
        o = (table[0][1], table[0][2])                     # the model's (0, 0): the first peg, as the pegs
        mc = [(x - o[0], y - o[1]) for x, y in corners_t]
        folder = os.path.join(os.path.expanduser("~"), "WANICNSURVEY", "ภาพดาวเทียม")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, hashlib.sha1(sat["png"]).hexdigest()[:16] + ".png")
        with open(path, "wb") as f:
            f.write(sat["png"])
        from PySide6.QtGui import QVector3D as _V
        z0 = 0.013                                         # over the land face (0.01), under the road and the pegs
        img = ImagePlane(path, _V(mc[0][0], mc[0][1], z0), _V(mc[1][0] - mc[0][0], mc[1][1] - mc[0][1], 0.0),
                         _V(mc[3][0] - mc[0][0], mc[3][1] - mc[0][1], 0.0), sat["h"] / max(sat["w"], 1),
                         name="ภาพจริงรอบแปลง", layer="ภาพดาวเทียม")
        rec = {"png": base64.b64encode(sat["png"]).decode("ascii"), "corners": [list(p) for p in corners_t],
               "m_px": sat["m_px"], "source": sat["source"], "zoom": sat["zoom"]}
        st = None
        if street:
            st = {"png": base64.b64encode(street["png"]).decode("ascii"),
                  "corners": [list(to_table(E, N)) for E, N in street["corners"]], "source": street["source"]}
        put = self._site_info_put(site_imagery=rec, site_streetmap=st)
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import AddImagePlaneCommand
            sc = self.app.scene
            for old in [i for i in list(getattr(sc, "image_planes", []) or []) if getattr(i, "name", "") == img.name]:
                sc.image_planes.remove(old)                  # the earlier picture of the parcel replaced
            self.app.viewport.history.execute(AddImagePlaneCommand(img))
            self.app.viewport.update()
        w_m = math.dist(mc[0], mc[1])
        h_m = math.dist(mc[0], mc[3])
        self.ld_out.appendPlainText(
            f"\nภาพจริงรอบแปลง: {w_m:,.1f} × {h_m:,.1f} ม. (แปลง + รอบแปลง {radius:g} ม.) ระดับซูม {sat['zoom']} "
            f"≈ {sat['m_px']:.2f} ม./จุดภาพ — วางในโมเดลตรงพิกัดหมุดแล้ว (ชั้น «ภาพดาวเทียม» ปิด/เปิดได้)\n"
            + ("ใส่ในแบบผังบริเวณและแผนที่สังเขปแล้ว" if put else
               "ยังไม่มีอาคารในแผงออกแบบอาคาร — ภาพจะเข้าแบบผังบริเวณเมื่อสร้างอาคารแล้วกดปุ่มนี้อีกครั้ง")
            + f"\nขั้นต่อไป: วาดเส้นกึ่งกลางถนนทับภาพ เลือกเส้น แล้วกด «สร้างถนนจากเส้นที่เลือก»\nที่มา: {SIM.SOURCE}")
        self.ld_out.appendPlainText("\n".join(self.radius_rings(radius) + self.flow_arrow(radius)))
        return img, rec, st

    def landdoc_grid(self, spacing=None, radius=None, height=None):
        """The spot heights in the model as one group of orange marks (not the land pegs' black), their N E Z kept."""
        from core import wanic_parcel as PA
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        if not self._real_quiet():
            if not self._ld_real():
                return None
        table, real, z_, d_, to_table = self._ld_frames()
        spacing = float(spacing or self.ld_grid.currentData() or 5)
        radius = float(radius or self.ld_radius.currentData() or 50)
        pz = {nm: z for nm, _e, _n, z in self.landdoc_rows() if z is not None}
        res = PA.grid_points(real, radius, spacing, z_, d_, height, pz or None)
        o = (table[0][1], table[0][2])
        m = Mesh()
        s_ = min(0.35, spacing * 0.2)
        for _nm, E, N, _Z in res["points"]:
            x, y = to_table(E, N)
            x, y = x - o[0], y - o[1]
            f = m.add_face([_V(x - s_, y - s_, 0.025), _V(x + s_, y - s_, 0.025), _V(x + s_, y + s_, 0.025),
                            _V(x - s_, y + s_, 0.025)])
            if f is not None:
                f.attrs.update({"color": (1.0, 0.45, 0.05), "mat": "จุดระดับ (โปรแกรมสร้าง)"})
        g = Group(m, name=f"จุดระดับตาราง {spacing:g} × {spacing:g} ม. รัศมี {radius:g} ม. ({res['n']:,} จุด)")
        g.ext = {"wanic_grid_points": {"spacing": spacing, "radius": radius, "zone": z_, "datum": d_,
                                       "points": res["points"], "offset": res["offset"]}}
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand
            sc = self.app.scene
            old = [x for x in getattr(sc, "groups", []) or [] if (getattr(x, "ext", None) or {}).get("wanic_grid_points")]
            self.app.viewport.history.execute(CompoundCommand([DeleteGroupCommand(x) for x in old]
                                                              + [InsertGroupCommand(g)]))
            self.app.viewport.update()
        self._grid = g
        # the water's way over the points: an arrow per cell, blue, with the points (owner 1 Jan)
        cell = max(15.0, round(radius / 6 / 5) * 5)
        field = PA.flow_field(res["points"], cell)
        am = Mesh()
        from core import wanic_site_imagery as SIM
        for E, N, az, _sl in field:
            x, y = to_table(E, N)
            x, y = x - o[0], y - o[1]
            a = math.radians(az)
            L = cell * 0.35
            tail = (x - L * math.sin(a), y - L * math.cos(a))
            tip = (x + L * math.sin(a), y + L * math.cos(a))
            hl = cell * 0.18
            left = (tip[0] - hl * math.sin(a - 0.55), tip[1] - hl * math.cos(a - 0.55))
            right = (tip[0] - hl * math.sin(a + 0.55), tip[1] - hl * math.cos(a + 0.55))
            for p1, p2 in ((tail, tip), (left, tip), (right, tip)):
                q = SIM.road_strip([p1, p2], max(0.25, cell * 0.03))
                f = am.add_face([_V(px_, py_, 0.03) for px_, py_ in q])
                if f is not None:
                    f.attrs.update({"color": (0.1, 0.45, 0.95), "mat": "ทิศทางน้ำไหล"})
        ga = Group(am, name=f"ลูกศรทิศทางน้ำไหล ({len(field)} ช่อง {cell:g} × {cell:g} ม.)")
        ga.ext = {"wanic_grid_points": {"arrows": True, "field": field}}
        if self.app is not None and getattr(self.app, "viewport", None) is not None and field:
            from core.history import InsertGroupCommand
            self.app.viewport.history.execute(InsertGroupCommand(ga))
            self.app.viewport.update()
        self._grid_arrows = ga
        self._compass(radius, o, to_table, real)
        self.ld_grid_show.setChecked(True)
        self.ld_flow_show.setChecked(True)
        zs = [p[3] for p in res["points"] if p[3] is not None]
        if field:
            import collections
            names = ["เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้", "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก",
                     "ตะวันตกเฉียงเหนือ"]
            cnt = collections.Counter(names[int((az + 22.5) // 45) % 8] for _e, _n, az, _s in field)
            self.ld_out.appendPlainText(f"\nลูกศรทิศทางน้ำไหล (สีน้ำเงิน) {len(field)} ช่อง ช่องละ {cell:g} × {cell:g} ม.: "
                                        + " · ".join(f"ไปทิศ{k} {v}" for k, v in cnt.most_common(4)))
        self.ld_out.appendPlainText(
            f"\nจุดระดับตาราง {spacing:g} × {spacing:g} ม. ในรัศมี {radius:g} ม. จากขอบแปลง: {res['n']:,} จุด (สีส้ม — "
            f"โปรแกรมสร้าง ต่างจากหมุดที่ดินสีดำ) · N E ตามพิกัดหมุดที่ดิน ({d_} โซน {z_})"
            + (f" · Z {min(zs):,.2f}–{max(zs):,.2f} ม." if zs else " · Z: ต่ออินเทอร์เน็ตเพื่ออ่านระดับ")
            + f"\nที่มา Z: {res['source']} — แบบจำลองละเอียดประมาณ 30 ม. ค่าระหว่างนั้นเป็นค่าเฉลี่ยถ่วง")
        return g

    def _show(self, gs, on: bool):
        gs = [g for g in gs if g is not None]
        if not gs or self.app is None or getattr(self.app, "viewport", None) is None:
            return
        from core.history import HideCommand
        gs = [g for g in gs if bool(getattr(g, "hidden", False)) != (not on)]
        if gs:
            self.app.viewport.history.execute(HideCommand(gs, not on))
            self.app.viewport.update()

    def flow_visible(self, on: bool):
        """The water's arrows (over the spot heights and the one from the parcel's middle) on or off."""
        sc = getattr(self.app, "scene", None) if self.app is not None else None
        mid = [g for g in (getattr(sc, "groups", []) or [] if sc is not None else [])
               if ((getattr(g, "ext", None) or {}).get("wanic_radius_ring") or {}).get("flow")]
        self._show([getattr(self, "_grid_arrows", None)] + mid, on)

    def _compass(self, radius, o, to_table, real):
        """ทิศกำกับ (owner 1 Jan «ให้มีทิศกำกับด้วย»): a north arrow and น. ต. ใ. ตต. round the parcel at the radius."""
        from core.group import Group
        from core.mesh import Mesh
        from core import wanic_site_imagery as SIM
        from PySide6.QtGui import QVector3D as _V
        cx = sum(e for _m, e, _n in real) / len(real)
        cy = sum(n for _m, _e, n in real) / len(real)
        x, y = to_table(cx, cy)
        x, y = x - o[0], y - o[1]
        R = radius + 25.0
        m = Mesh()
        ax, ay = x + R * 0.75, y + R * 0.75                  # the north arrow beside the NE ring
        L = max(12.0, radius * 0.12)
        for p1, p2 in (((ax, ay - L), (ax, ay + L)), ((ax - L * 0.3, ay + L * 0.6), (ax, ay + L)),
                       ((ax + L * 0.3, ay + L * 0.6), (ax, ay + L))):
            f = m.add_face([_V(px_, py_, 0.03) for px_, py_ in SIM.road_strip([p1, p2], max(0.5, L * 0.06))])
            if f is not None:
                f.attrs.update({"color": (0.05, 0.05, 0.05), "mat": "ทิศ"})
        g = Group(m, name="ทิศเหนือ (ลูกศร)")
        g.ext = {"wanic_grid_points": {"compass": True}}
        labels = [((x, y + R), "น. (N)"), ((x + R, y), "ต. (E)"), ((x, y - R), "ใ. (S)"), ((x - R, y), "ตต. (W)"),
                  ((ax, ay + L + 4), "N")]
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import AddTextLabelCommand, CompoundCommand, InsertGroupCommand
            from core.textlabel import TextLabel
            from core import wanic_landdoc as LD
            from core.history import DeleteTextLabelsCommand
            new = [TextLabel(_V(px_, py_, 0.05), _V(0.0, 0.0, 0.8), t_, LD.LAYER) for (px_, py_), t_ in labels]
            cmds = [InsertGroupCommand(g)] + [AddTextLabelCommand(t_) for t_ in new]
            old_l = [t_ for t_ in getattr(self, "_compass_labels", []) or []
                     if t_ in (getattr(self.app.scene, "text_labels", None) or [])]
            if old_l:
                cmds.insert(0, DeleteTextLabelsCommand(old_l))   # the earlier compass replaced, not doubled
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self._compass_labels = new
            self.app.viewport.update()
        self._compass_g = g
        return labels

    def fill_advice(self, height=None) -> dict:
        """How high to fill the parcel so the house stays dry: the ground inside the parcel (the spot heights, held to
        the pegs' Z), the road in front (typed, else the street map's road nearest the parcel on the elevation tiles),
        the highest flood known (typed), plus the margin — the fill is what lifts the lowest ground to the highest of
        road + margin and flood + margin. Lines and numbers; approximate where the heights come from the tiles."""
        from core import wanic_parcel as PA
        g = getattr(self, "_grid", None)
        if g is None:
            g = self.landdoc_grid(spacing=2, radius=50, height=height)
        gp = g.ext["wanic_grid_points"]
        pts = [p for p in gp["points"] if p[3] is not None]
        pegs = self.landdoc_pegs()
        table, real, z_, d_, to_table = self._ld_frames()
        poly = [(e, n) for _m, e, n in real]

        def inside(x, y):
            c = False
            for i in range(len(poly)):
                (x1, y1), (x2, y2) = poly[i], poly[i - 1]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    c = not c
            return c
        ins = [p for p in pts if inside(p[1], p[2])]
        if not ins:
            raise ValueError("ไม่มีจุดระดับในแปลง — สร้างจุดระดับ (ตาราง 1–2 ม.) ก่อน")
        zs = [p[3] for p in ins]
        g_mean, g_min, g_max = sum(zs) / len(zs), min(zs), max(zs)
        road = float(self.fill_road.value()) or None
        road_how = "ที่กรอก"
        if road is None:
            out = [p for p in pts if not inside(p[1], p[2])]
            # the road: the spot heights within 12 m outside the parcel on the downhill side (where the water goes)
            fl = PA.flow_field(gp["points"], 15.0)
            az = None
            if fl:
                sx = sum(math.sin(math.radians(a_)) for _e, _n, a_, _s in fl)
                cy = sum(math.cos(math.radians(a_)) for _e, _n, a_, _s in fl)
                az = math.degrees(math.atan2(sx, cy)) % 360
            cx = sum(x for x, _y in poly) / len(poly)
            cyy = sum(y for _x, y in poly) / len(poly)

            def dist_edge(x, y):
                best = 1e9
                for i in range(len(poly)):
                    (x1, y1), (x2, y2) = poly[i - 1], poly[i]
                    dx, dy = x2 - x1, y2 - y1
                    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / max(dx * dx + dy * dy, 1e-9)))
                    best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
                return best
            near = [p for p in out if dist_edge(p[1], p[2]) <= 12.0 and
                    (az is None or math.cos(math.radians(math.degrees(math.atan2(p[1] - cx, p[2] - cyy)) - az)) > 0.3)]
            if near:
                road = sorted(p[3] for p in near)[len(near) // 2]
                road_how = "จากจุดระดับรอบแปลงด้านท้ายน้ำ (ประมาณ)"
        flood = float(self.fill_flood.value()) or None
        free = float(self.fill_free.value())
        cands = [("พื้นดินในแปลงสูงสุด", g_max)]
        if road is not None:
            cands.append((f"หลังถนน {road:.2f} + เผื่อ {free:.2f}", road + free))
        if flood is not None:
            cands.append((f"น้ำท่วมสูงสุด {flood:.2f} + เผื่อ {free:.2f}", flood + free))
        why, target = max(cands, key=lambda c: c[1])
        fill_mean = max(0.0, target - g_mean)
        fill_max = max(0.0, target - g_min)
        cell = gp["spacing"] ** 2
        vol = sum(max(0.0, target - z) for z in zs) * cell
        approx = not any(r[3] is not None for r in self.landdoc_rows()) or not self.fill_road.value()
        lines = ["", "วิเคราะห์ความสูงถมดิน (ไม่ให้น้ำท่วมบ้าน):",
                 f"  ระดับดินในแปลง: เฉลี่ย {g_mean:.2f} ม. ต่ำสุด {g_min:.2f} ม. สูงสุด {g_max:.2f} ม. ({len(zs)} จุด)",
                 f"  ระดับหลังถนนหน้าแปลง: " + (f"{road:.2f} ม. ({road_how})" if road is not None else "ไม่ทราบ"),
                 f"  ระดับน้ำท่วมสูงสุดที่เคยเกิด: " + (f"{flood:.2f} ม." if flood is not None else "ไม่ทราบ (ถามผู้ใหญ่บ้าน/อบต.)"),
                 f"  ระดับดินถมที่แนะนำ: {target:.2f} ม. (ตาม{why})",
                 f"  ➜ ถมดินสูงเฉลี่ยประมาณ {fill_mean * 100:,.0f} ซม. (จุดต่ำสุดถม {fill_max * 100:,.0f} ซม.) "
                 f"ปริมาณดินถมแน่นประมาณ {vol:,.0f} ลบ.ม. — ดินหลวมที่ต้องสั่งมากกว่านี้ตามการยุบตัวของดินแต่ละชนิด",
                 "  หลักคิด: ระดับดินถมต้องสูงกว่าทั้งหลังถนนหน้าแปลงและระดับน้ำท่วมที่เคยเกิด ด้วยระยะเผื่อที่กำหนด — "
                 "ระดับพื้นชั้น 1 ของบ้านยกสูงจากดินถมอีกตามแบบ (ค่าเริ่มของโปรแกรม 0.60 ม.)"]
        if approx:
            lines.append("  ⚠ ระดับมาจากแบบจำลองความสูง (±5–10 ม.) ใช้กำหนดเป็นเซนติเมตรไม่ได้ — เดินระดับหมุดที่ดินและหลังถนน "
                         "(ใส่ Z ในตารางหมุดและช่องระดับหลังถนน) แล้วกดใหม่ ผลจึงใช้ได้จริง")
        self.ld_out.appendPlainText("\n".join(lines))
        return {"target": target, "fill_mean_m": fill_mean, "fill_max_m": fill_max, "volume_m3": vol, "road": road,
                "ground": (g_mean, g_min, g_max), "why": why, "approx": approx}

    def grid_visible(self, on: bool):
        """The spot heights made by the program on or off (the land pegs stay)."""
        self._show([getattr(self, "_grid", None)], on)

    def grid_export(self, path=None):
        """The spot heights to CSV (name, N, E, Z) and their contours to DXF (the same as «งานสำรวจ 1»)."""
        from core import wanic_survey1 as S1
        g = getattr(self, "_grid", None)
        if g is None:
            raise ValueError("ยังไม่ได้สร้างจุดระดับ — กด «สร้างจุดระดับ» ก่อน")
        pts = [p for p in g.ext["wanic_grid_points"]["points"] if p[3] is not None]
        if not pts:
            raise ValueError("จุดระดับยังไม่มีค่า Z — ต่ออินเทอร์เน็ตแล้วสร้างใหม่")
        if path is None:
            path, _f = QFileDialog.getSaveFileName(self, "ส่งออกจุดระดับ", "จุดระดับรอบแปลง.csv", "CSV (*.csv)")
            if not path:
                return None
        import os
        # in or outside the parcel, and how far from its boundary (inside +, outside −) — for the fill and the plan
        poly = None
        try:
            from shapely.geometry import Point, Polygon
            _t, real, *_r = self._ld_frames()
            if len(real) >= 3:
                poly = Polygon([(e, n) for _m, e, n in real]).buffer(0)
        except Exception:                                    # no pegs in the table: no column
            poly = None
        with open(path, "w", encoding="utf-8-sig") as fh:
            fh.write("name,N,E,Z" + (",ตำแหน่ง,ระยะถึงแนวเขต (ม.)" if poly is not None else "") + "\n")
            for nm, E, N, Z in pts:
                row = f"{nm},{N:.3f},{E:.3f},{Z:.3f}"
                if poly is not None:
                    pt = Point(E, N)
                    inside = poly.covers(pt)
                    d = poly.exterior.distance(pt)
                    row += f",{'ในแปลง' if inside else 'นอกแปลง'},{d if inside else -d:.2f}"
                fh.write(row + "\n")
        sp = g.ext["wanic_grid_points"]["spacing"]
        interval = 0.5 if sp <= 2 else 1.0
        txt, info = S1.points_dxf([(nm, N, E, Z) for nm, E, N, Z in pts], interval=interval)
        dxf = os.path.splitext(path)[0] + " เส้นชั้นความสูง.dxf"
        with open(dxf, "w", encoding="utf-8") as fh:
            fh.write(txt)
        self.ld_out.appendPlainText(f"ส่งออกจุดระดับ {len(pts):,} จุด: {path}\nเส้นชั้นความสูงทุก {interval:g} ม. "
                                    f"({info['contours']:,} ช่วง): {dxf}")
        return path, dxf

    def _ring_groups(self, rings, arrow=None):
        """Thin strips on the ground for the rings (and the water's arrow), one undoable step, earlier ones replaced."""
        from core import wanic_site_imagery as SIM
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        gs = []
        for r_, ring in rings:
            m = Mesh()
            pts = ring + [ring[0]]
            for a, b in zip(pts, pts[1:]):
                q = SIM.road_strip([a, b], 0.25)
                f = m.add_face([_V(x, y, 0.02) for x, y in q])
                if f is not None:
                    f.attrs.update({"color": (0.95, 0.85, 0.15), "mat": "เส้นรัศมี"})
            g = Group(m, name=f"รัศมีจากขอบแปลง {r_:g} ม.")
            g.ext = {"wanic_radius_ring": {"r": r_}}
            gs.append(g)
        if arrow:
            m = Mesh()
            for a, b in zip(arrow, arrow[1:]):
                q = SIM.road_strip([a, b], 0.8)
                f = m.add_face([_V(x, y, 0.03) for x, y in q])
                if f is not None:
                    f.attrs.update({"color": (0.1, 0.45, 0.95), "mat": "ทิศทางน้ำไหล"})
            g = Group(m, name="ทิศทางน้ำไหล")
            g.ext = {"wanic_radius_ring": {"flow": True}}
            gs.append(g)
        if self.app is not None and getattr(self.app, "viewport", None) is not None and gs:
            from core.history import CompoundCommand, DeleteGroupCommand, InsertGroupCommand
            sc = self.app.scene
            old = [g for g in getattr(sc, "groups", []) or [] if (getattr(g, "ext", None) or {}).get("wanic_radius_ring")]
            self.app.viewport.history.execute(CompoundCommand([DeleteGroupCommand(g) for g in old]
                                                              + [InsertGroupCommand(g) for g in gs]))
            self.app.viewport.update()
        return gs

    def radius_rings(self, radius: float) -> list:
        """Rings 50 m apart out to ``radius`` round the parcel's boundary (the outline grown by each distance — on the
        hull of the pegs, a parcel's dent filled), in the model; lines for the output box."""
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            return []
        o = (pegs[0][1], pegs[0][2])
        pts = _hull([(e - o[0], n - o[1], m) for m, e, n in pegs])
        pts = [(x, y) for x, y, _m in pts]
        rings = []
        r_ = 50.0
        while r_ <= radius + 1e-6:
            cloud = [(x + r_ * math.cos(math.radians(a)), y + r_ * math.sin(math.radians(a)))
                     for x, y in pts for a in range(0, 360, 10)]
            ring = [(x, y) for x, y, _t in _hull([(x, y, 0) for x, y in cloud])]
            rings.append((r_, ring))
            r_ += 50.0
        self._ring_groups(rings)
        self._rings = rings
        return [f"เส้นรัศมีจากขอบแปลง: " + " · ".join(f"{r:g} ม." for r, _g in rings) + " (เส้นสีเหลืองบนพื้น ชั้นโมเดล)"]

    def flow_arrow(self, radius: float) -> list:
        """The water's way over the parcel from the elevation tiles: an arrow from the middle downhill, in the model."""
        from core import wanic_parcel as PA
        c = self._parcel_centre()
        if c is None:
            return []
        E, N, z_, d_, _how = c
        la, lo = S.from_utm(E, N, z_, d_)[:2]
        if d_ != "WGS84":
            la, lo, _h = S.shift(la, lo, 0.0, d_, "WGS84", "KMR102")
        w = PA.water_flow((la, lo), max(radius, 50.0))
        if w is None:
            return ["ทิศทางน้ำไหล: ต่ออินเทอร์เน็ตเพื่ออ่านระดับพื้นจากแบบจำลองความสูง"]
        pegs = self.landdoc_pegs()
        o = (pegs[0][1], pegs[0][2])
        cx = sum(e for _m, e, _n in pegs) / len(pegs) - o[0]
        cy = sum(n for _m, _e, n in pegs) / len(pegs) - o[1]
        L = max(radius * 0.6, 30.0)
        a = math.radians(w["azimuth"])
        tip = (cx + L * math.sin(a), cy + L * math.cos(a))
        left = (tip[0] - 6 * math.sin(a - 0.5), tip[1] - 6 * math.cos(a - 0.5))
        right = (tip[0] - 6 * math.sin(a + 0.5), tip[1] - 6 * math.cos(a + 0.5))
        self._ring_groups(getattr(self, "_rings", []), [(cx, cy), tip, left, tip, right])
        if w["flat"]:
            return [f"ทิศทางน้ำไหล: พื้นเกือบราบ (ลาด {w['slope_pct']:.1f} %) — ที่มา: {PA.SOURCE_DEM}"]
        return [f"ทิศทางน้ำไหล: ไปทางทิศ{w['dir_th']} (อะซิมุท {w['azimuth']:.0f}°) ลาดเฉลี่ย {w['slope_pct']:.1f} % "
                f"(ต่างระดับราว {w['drop_m']:.1f} ม. ในรัศมี {max(radius, 50.0):g} ม.) — ลูกศรสีน้ำเงินในโมเดล · ที่มา: "
                f"{PA.SOURCE_DEM}"]

    def landdoc_road(self, pts=None, clip=None, outside=False, cut=None, edge_of=None, style=None, width=None):
        """A road from the centre line drawn on the picture (the selected edges): its surface in the model at its
        width, and the road in the site plan with the lot edge it fronts (owner 31 Dec)."""
        from core import wanic_site_imagery as SIM
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        if pts is None:
            pts = _selected_chain(self.app.scene) if self.app is not None else "ไม่มีโมเดล"
            if isinstance(pts, str):
                if len(self.landdoc_pegs()) >= 3:      # owner 1 Jan: no line drawn → the side the road runs along
                    return self.landdoc_road_sides()
                raise ValueError(pts)
        xy = [(float(p[0]), float(p[1])) for p in pts]
        w = float(width or self.ld_road_w.value())
        sty = dict({"inside": (0.30, 0.30, 0.32), "outside": (0.58, 0.58, 0.60), "edge": (0.9, 0.1, 0.1),
                    "mat": "ผิวถนน", "edge_mat": "ขอบถนน", "kind": "ถนน"}, **(style or {}))
        name = self.ld_road_name.text().strip() or "ถนนสาธารณะ"
        ring = SIM.road_strip(xy, w)
        m = Mesh()
        if clip is True:
            # owner 1 Jan «การสร้างถนน ให้สร้างในที่ดิน ในแปลงเท่านั้น ห้ามออกนอกแปลงที่ดิน»: a road along the parcel's
            # sides is cut to its boundary (a line the user draws is the road's line as drawn, wherever it runs)
            clip = None
            pg_ = self.landdoc_pegs()
            if len(pg_) >= 3:
                o_ = (pg_[0][1], pg_[0][2])
                clip = [(e - o_[0], n - o_[1]) for _m, e, n in pg_]
        # owner 1 Jan «แยกกัน ระหว่างถนนในแปลง กับถนนนอกแปลง»: the strip split at the parcel's boundary — the part
        # inside and the part outside are two objects, each with its own colour, length and area
        from shapely.geometry import LineString as _Line, Polygon as _Poly
        pg_ = self.landdoc_pegs()
        P_ = None
        if len(pg_) >= 3:
            o_ = (pg_[0][1], pg_[0][2])
            try:
                P_ = _Poly([(e - o_[0], n - o_[1]) for _m, e, n in pg_]).buffer(0)
            except Exception:                              # noqa: BLE001
                P_ = None
        S_ = _Poly(ring).buffer(0)
        if cut is not None:                                # the part other roads already cover (a junction)
            S_ = S_.difference(cut)
            if S_.is_empty or S_.area < 0.01:
                raise ValueError("ถนนเส้นนี้ทับถนนเส้นอื่นทั้งหมด")

        def rings_of(gm):
            return [[tuple(map(float, c)) for c in list(q.exterior.coords)[:-1]]
                    for q in (getattr(gm, "geoms", None) or [gm]) if not q.is_empty and q.area > 0.01]
        if P_ is not None and not P_.is_empty:
            inside, outside_ = rings_of(S_.intersection(P_)), rings_of(S_.difference(P_))
            cl = _Line(xy)
            L_in, L_out = cl.intersection(P_).length, cl.difference(P_).length
        else:
            inside, outside_ = [], [ring]
            L_in, L_out = 0.0, sum(math.dist(xy[i], xy[i + 1]) for i in range(len(xy) - 1))
        if clip is True or clip:
            # a road along the parcel's sides (owner 1 Jan «ให้สร้างในที่ดิน ในแปลงเท่านั้น ห้ามออกนอกแปลงที่ดิน»)
            outside_, L_out = [], 0.0
            if not inside:
                raise ValueError("แนวถนนอยู่นอกแปลงที่ดินทั้งหมด — ถนนตามด้านแปลงสร้างได้เฉพาะในแปลง")

        def build(parts, colour, label, L_):
            m_ = Mesh()
            for part in parts:
                f = m_.add_face([_V(x, y, 0.017) for x, y in part])
                if f is None:
                    raise ValueError("สร้างผิวถนนไม่ได้ — แนวถนนตัดกันเองหรือเลี้ยวแคบเกินความกว้าง")
                f.attrs.update({"color": colour, "mat": sty["mat"], "where": label})
            # the road's edges in red (owner 1 Jan «เส้นขอบถนนสีแดง»): thin red bands just inside each edge — on the
            # network's outline only when the roads are joined (no red line across a junction)
            if edge_of is not None:
                band = edge_of.boundary.buffer(0.20)
                for part in parts:
                    for q in rings_of(_holeless(band.intersection(_Poly(part).buffer(0)))):
                        fe = m_.add_face([_V(x, y, 0.019) for x, y in q])
                        if fe is not None:
                            fe.attrs.update({"color": sty["edge"], "mat": sty["edge_mat"]})
                parts_done = True
            else:
                parts_done = False
            for part in ([] if parts_done else parts):
                pp = _Poly(part).buffer(0)
                n_p = len(part)
                for j in range(n_p):
                    try:
                        q = SIM.road_strip([part[j], part[(j + 1) % n_p]], 0.20)
                        qq = _Poly(q).intersection(pp)
                        q = [tuple(map(float, c)) for c in list(qq.exterior.coords)[:-1]] if qq.area > 1e-4 else None
                    except Exception:                      # noqa: BLE001
                        q = None
                    if not q:
                        continue
                    fe = m_.add_face([_V(x, y, 0.019) for x, y in q])
                    if fe is not None:
                        fe.attrs.update({"color": sty["edge"], "mat": sty["edge_mat"]})
            area_ = sum(_Poly(pt).area for pt in parts)
            g_ = Group(m_, name=f"{label}: {name} กว้าง {w:.2f} ม. ยาว {L_:,.2f} ม.")
            g_.ext = {"wanic_site_road": {"pts": [list(p) for p in xy], "w": w, "name": name, "where": label,
                                          "length": L_, "area": area_}}
            return g_
        made_g = []
        if inside:
            made_g.append(build(inside, sty["inside"], f"{sty['kind']}ในแปลง", L_in))
        if outside_:
            made_g.append(build(outside_, sty["outside"], f"{sty['kind']}นอกแปลง", L_out))
        g = made_g[0]
        table = self.landdoc_pegs()
        o = (table[0][1], table[0][2]) if table else (0.0, 0.0)
        roads = []
        pn = self._building_panel()
        if pn is not None:
            roads = list((pn.data().get("drawing_info") or {}).get("site_roads") or [])
        roads = [r_ for r_ in roads if r_.get("name") != name] + [
            {"pts": [[x + o[0], y + o[1]] for x, y in xy], "w": w, "name": name}]
        put = self._site_info_put(site_roads=roads)
        if self.app is not None and getattr(self.app, "viewport", None) is not None:
            from core.history import CompoundCommand, InsertGroupCommand
            self.app.viewport.history.execute(CompoundCommand([InsertGroupCommand(x) for x in made_g]))
            self.app.viewport.update()
        self.ld_out.appendPlainText(f"\nสร้าง{name} กว้าง {w:.2f} ม.: " + " · ".join(
            x.ext["wanic_site_road"]["where"] + f" ยาว {x.ext['wanic_site_road']['length']:,.2f} ม. เนื้อที่ "
            f"{x.ext['wanic_site_road']['area']:,.2f} ตร.ม." for x in made_g)
                                    + (" — ใส่ในแบบผังบริเวณแล้ว (ด้านแปลงที่ติดถนน: ด้านที่ใกล้แนวถนนที่สุด)" if put else
                                       " — ยังไม่มีอาคาร: แบบผังบริเวณจะใช้ถนนนี้เมื่อสร้างอาคาร"))
        # the other half of the same road (kept on the panel, not in the model: a group in ``ext`` would not save)
        if not hasattr(self, "_road_parts"):
            self._road_parts = {}
        for x in made_g:
            self._road_parts[id(x)] = made_g
        return g, roads

    def road_sides(self) -> list:
        """The sides of the parcel [(label, i)] for the road picker: «หมุด 4 → หมุด 5 (69.54 ม.)»."""
        pegs = self.landdoc_pegs()
        out = []
        for i in range(len(pegs)):
            a, b = pegs[i], pegs[(i + 1) % len(pegs)]
            out.append((f"{a[0]} → {b[0]} ({math.dist(a[1:], b[1:]):,.2f} ม.)", i))
        return out

    def landdoc_roads_from_map(self, opener=None):
        """Every road of the street map in the chosen radius, traced (owner 1 Jan «สร้างเส้นทางถนนโดยมีเส้นขอบถนนสีแดง
        ตามรูปภาพ»): each at the width typed, its edges red, in the model and the site plan. Approximate: the map's
        centre line; a road's own width comes from the survey or the deed."""
        from core import wanic_site_imagery as SIM
        if not self._real_quiet() and not self._ld_real():
            return []
        table, real, z_, d_, to_table = self._ld_frames()
        radius = float(self.ld_radius.currentData() or 50) if hasattr(self, "ld_radius") else 50.0
        st = SIM.picture(real, z_, d_, radius, "esri_street", opener or getattr(self, "_report_opener", None))
        if st is None:
            raise ValueError("ไม่ได้แผนที่ถนน — ต่ออินเทอร์เน็ตแล้วกดใหม่")
        lines = SIM.road_lines(st["png"])
        corners = [to_table(E, N) for E, N in st["corners"]]
        o = (table[0][1], table[0][2])
        made = []
        base = self.ld_road_name.text().strip() or "ถนนสาธารณะ"
        # the names and numbers (owner 1 Jan «หากมีชื่อซอยให้ใส่ด้วย» · «เลขถนนให้ใส่ด้วย»): read on the map a zoom out,
        # where it prints them along the roads; the road in front of the parcel takes the deed's road when unread
        named = []
        try:
            st17 = SIM.picture(real, z_, d_, max(radius, 600.0), "esri_street", opener or getattr(self, "_report_opener", None))
            if st17 is not None:
                l17 = SIM.road_lines(st17["png"], raw=True)
                n17 = SIM.road_names(st17["png"], l17)
                c17 = [to_table(E, N) for E, N in st17["corners"]]
                for ln, nm in zip(SIM.pixels_to_grid(l17, c17, st17["w"], st17["h"]), n17):
                    if nm:
                        named.append(([(x - o[0], y - o[1]) for x, y in ln], nm))
        except Exception:                                  # noqa: BLE001 — the names are a help
            named = []
        deed_roads = ((getattr(self, "ld_doc", None) or {}).get("fields") or {}).get("roads") or []
        pegs_m = [(e - o[0], n - o[1]) for _m, e, n in self.landdoc_pegs()]

        def name_of(xy, k):
            best = None
            for ln, nm in named:
                d = sum(min(math.dist(p, q) for q in ln) for p in xy) / len(xy)
                if d < 20.0 and (best is None or d < best[0]):
                    best = (d, nm)
            if best:
                return best[1]
            if deed_roads and k == front:
                return deed_roads[0]
            return f"ถนนตามแผนที่ {k + 1}"
        grid_lines = SIM.pixels_to_grid(lines, corners, st["w"], st["h"])
        # the deed's road: the one nearest the parcel only (the road the sketch draws the parcel on)
        front, fd = None, 1e9
        for k, ln in enumerate(grid_lines):
            xy = [(x - o[0], y - o[1]) for x, y in ln]
            d = min((math.dist(p, q) for p in xy for q in pegs_m), default=1e9)
            if d < fd and d < 25.0:
                front, fd = k, d
        self._named_found = len(named)
        # owner 1 Jan «ไม่ให้ถนนล้ำกัน ให้ดูสวยงาม และจุดที่มีโค้ง ให้โค้งสวยงาม … คำนวณแต่ละโค้ง»: every bend a circular
        # curve (core.wanic_road_curves), then the roads joined into one surface — each road keeps only what the ones
        # before it do not cover, and the red edge runs on the outline of the whole network, not across a junction
        from core import wanic_road_curves as RC
        from shapely.geometry import Polygon as _Poly
        from shapely.ops import unary_union as _union
        w_ = float(self.ld_road_w.value())
        plan = []
        for k, ln in enumerate(grid_lines):
            xy = [(x - o[0], y - o[1]) for x, y in ln]
            if len(xy) < 2 or sum(math.dist(xy[i], xy[i + 1]) for i in range(len(xy) - 1)) < 10:
                continue
            sm, cv = RC.fillet(xy, simplify=max(3.0, w_ / 2.0))
            try:
                strip = _Poly(SIM.road_strip(sm, w_)).buffer(0)
            except Exception:                              # noqa: BLE001 — a line too tight for the width
                continue
            plan.append((k, xy, sm, cv, strip))
        net = _union([q[4] for q in plan]) if plan else None
        taken = None
        curve_txt = []
        for k, xy, sm, cv, strip in plan:
            self.ld_road_name.setText(name_of(xy, k))
            try:
                g_r = self.landdoc_road(sm, outside=True, cut=taken, edge_of=net)
                made.append(g_r)
                g_r[0].ext["wanic_site_road"]["curves"] = [
                    {kk: (list(v) if isinstance(v, tuple) else v) for kk, v in c.items()} for c in cv]
                curve_txt += RC.curve_lines(self.ld_road_name.text(), cv, 0.0, o)
            except ValueError:
                pass
            finally:
                self.ld_road_name.setText(base)
            taken = strip if taken is None else taken.union(strip)
        self._made_roads = made
        self._curve_marks(made)
        import os as _os
        if made and not _os.environ.get("WANIC_OFFLINE"):
            self.road_names_edit()                         # the names and numbers checked/typed at once
        self._road_labels(made)
        self.ld_out.appendPlainText(f"\nสร้างถนนตามแผนที่ถนน {len(made)} สาย ในรัศมี {radius:g} ม. (ขอบถนนสีแดง กว้าง "
                                    f"{self.ld_road_w.value():.2f} ม. ตามช่องความกว้าง) — แนวถนนพอสังเขปจากแผนที่ "
                                    f"{st.get('source', 'Esri World Street Map')} ตรวจ/แก้ความกว้างตามการรังวัด")
        if curve_txt:
            self.ld_out.appendPlainText("\nโค้งถนน (ทุกหักมุมเป็นโค้งวงกลม — รัศมีมากที่สุดที่เส้นสัมผัสพอดีกับแนวตรงสองข้าง · "
                                        "ในโมเดล: PC จุดเริ่มโค้งสีเขียว · PT จุดสิ้นสุดโค้งสีน้ำเงิน · PI สีเหลือง · "
                                        "สถานี = ระยะตามแนวถนนจากต้นสาย):\n"
                                        + "\n".join(curve_txt) + f"\n  ที่มา: {RC.SOURCE}\n  แนวและรัศมีมาจากแผนที่ถนน "
                                        "(ประมาณ) — ความเร็วเป็นค่าสูงสุดตามรัศมี ใช้ออกแบบจริงต้องรังวัดแนวถนนก่อน")
        return made

    TRACK_STYLE = {"inside": (0.55, 0.40, 0.24), "outside": (0.70, 0.55, 0.36), "edge": (0.36, 0.22, 0.10),
                   "mat": "ผิวทางรอง (ทางดิน)", "edge_mat": "ขอบทางรอง", "kind": "ทางรอง"}
    JOIN_REACH = 15.0

    def landdoc_track(self, pts=None, width=None):
        """ทางรอง (ทางดิน): the line the user drew along a small track, its ends carried onto the nearest main road's
        centre line when within JOIN_REACH m, every bend a curve, built brown (TRACK_STYLE) beside — not over — the
        main roads."""
        from core import wanic_road_curves as RC
        from shapely.geometry import LineString as _Line, Point as _Pt, Polygon as _Poly
        from shapely.ops import unary_union as _union
        from core import wanic_site_imagery as SIM
        if pts is None:
            pts = _selected_chain(self.app.scene) if self.app is not None else "ไม่มีโมเดล"
            if isinstance(pts, str):
                raise ValueError(pts)
        xy = [(float(p[0]), float(p[1])) for p in pts]
        w = float(width or self.ld_track_w.value())
        mains, strips = [], []
        pool = list((getattr(self.app.scene, "groups", []) or []) if self.app is not None and getattr(
            self.app, "scene", None) is not None else [])
        pool += [g_ for g_, _r in (getattr(self, "_made_roads", None) or []) if g_ not in pool]
        pool += [g_ for g_ in (getattr(self, "_tracks", None) or []) if g_ not in pool]
        for g in pool:
            r_ = (g.ext or {}).get("wanic_site_road") or {}
            if r_.get("pts"):                               # main roads and the tracks built before
                ln = [tuple(p[:2]) for p in r_["pts"]]
                if len(ln) >= 2:
                    mains.append((_Line(ln), "ทางรอง" if str(r_.get("where", "")).startswith("ทางรอง") else "ถนนหลัก"))
                    try:
                        strips.append(_Poly(SIM.road_strip(ln, float(r_.get("w") or 6.0))).buffer(0))
                    except Exception:                      # noqa: BLE001
                        pass
        joined = []
        for end in (0, -1):
            p = _Pt(xy[end])
            near = min(mains, key=lambda L_: L_[0].distance(p), default=None)
            if near is not None and near[0].distance(p) <= self.JOIN_REACH:
                q = near[0].interpolate(near[0].project(p))
                if q.distance(p) > 0.01:
                    if end == 0:
                        xy.insert(0, (q.x, q.y))
                    else:
                        xy.append((q.x, q.y))
                joined.append(("ต้นทาง" if end == 0 else "ปลายทาง") + f"เข้า{near[1]}")
        sm, cv = RC.fillet(xy, simplify=max(1.0, w / 2.0)) if len(xy) >= 3 else (xy, [])
        cut = _union(strips) if strips else None
        net = _Poly(SIM.road_strip(sm, w)).buffer(0)
        if cut is not None:
            net = net.union(cut)
        name0 = self.ld_road_name.text()
        self.ld_road_name.setText("ทางรอง (ทางดิน)")
        try:
            g, roads = self.landdoc_road(sm, outside=True, cut=cut, edge_of=net, style=self.TRACK_STYLE, width=w)
        finally:
            self.ld_road_name.setText(name0)
        g.ext["wanic_site_road"]["curves"] = [{k: (list(v) if isinstance(v, tuple) else v) for k, v in c.items()}
                                              for c in cv]
        self._tracks = (getattr(self, "_tracks", None) or []) + [g]
        self.ld_out.appendPlainText(f"ทางรองต่อ{' และ'.join(joined)}" if joined else
                                    f"ทางรองไม่ได้ต่อถนน (ปลายทั้งสองห่างถนนหลักและทางรองเกิน {self.JOIN_REACH:g} ม.)")
        if cv:
            self.ld_out.appendPlainText("\n".join(RC.curve_lines("ทางรอง (ทางดิน)", cv, 0.0, self._road_origin())))
        return g, roads

    def _road_origin(self):
        pg_ = self.landdoc_pegs() if hasattr(self, "ld_tab") else []
        return (pg_[0][1], pg_[0][2]) if pg_ else (0.0, 0.0)

    def road_curves_all(self):
        """Every curve of every road in the model (or of the roads just built) for the report: [(road, curve)]."""
        seen, out = set(), []
        groups = list(getattr(self.app.scene, "groups", []) or []) if self.app is not None and getattr(
            self.app, "scene", None) is not None else []
        groups += [g for g, _r in (getattr(self, "_made_roads", None) or [])]
        for g in groups:
            r_ = (g.ext or {}).get("wanic_site_road") or {}
            key = (r_.get("name"), tuple(map(tuple, r_.get("pts") or [])))
            if not r_.get("curves") or key in seen:
                continue
            seen.add(key)
            out += [(r_.get("name", ""), c) for c in r_["curves"]]
        return out

    def road_stations(self, on: bool = True, step=None, roads=None):
        """จุดกึ่งกลางถนน (STA) every ``step`` m on the centre line of every road in the model: a small magenta mark and
        «0+025» beside it, the first at 0+000 and the last at the road's end; off → removed. Returns [(road, sta, x, y)]."""
        from core import wanic_road_curves as RC
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        step = float(step or self.ld_sta_step.currentData() or 25)
        sc = self.app.scene if self.app is not None and getattr(self.app, "viewport", None) is not None else None
        if roads is None:
            seen, roads = set(), []
            for g in (getattr(sc, "groups", []) or []) if sc is not None else []:
                r_ = (g.ext or {}).get("wanic_site_road") or {}
                key = (r_.get("name"), tuple(map(tuple, r_.get("pts") or [])))
                if r_.get("pts") and key not in seen:
                    seen.add(key)
                    roads.append((r_.get("name", ""), [tuple(p[:2]) for p in r_["pts"]]))
        out = []
        m = Mesh()
        labels = []
        if on:
            for name, pts in roads:
                L = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
                marks = [k * step for k in range(int(L // step) + 1)]
                if L - marks[-1] > 0.5:
                    marks.append(L)
                acc, j = 0.0, 0
                for s_ in marks:
                    while j < len(pts) - 2 and acc + math.dist(pts[j], pts[j + 1]) < s_:
                        acc += math.dist(pts[j], pts[j + 1])
                        j += 1
                    a, b = pts[j], pts[j + 1]
                    seg = math.dist(a, b) or 1.0
                    t = max(0.0, min(1.0, (s_ - acc) / seg))
                    x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                    ux, uy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
                    q = [(x - uy * 0.6 - ux * 0.15, y + ux * 0.6 - uy * 0.15), (x + uy * 0.6 - ux * 0.15, y - ux * 0.6 - uy * 0.15),
                         (x + uy * 0.6 + ux * 0.15, y - ux * 0.6 + uy * 0.15), (x - uy * 0.6 + ux * 0.15, y + ux * 0.6 + uy * 0.15)]
                    f = m.add_face([_V(px, py, 0.026) for px, py in q])
                    if f is not None:
                        f.attrs.update({"color": (0.85, 0.10, 0.75), "mat": "จุดกึ่งกลางถนน STA"})
                    out.append((name, s_, x, y))
                    labels.append(((x + uy * 1.2, y - ux * 1.2), RC.sta(s_)))
        if sc is None:
            self._sta_data = (m, labels)
            return out
        from core.history import (AddTextLabelCommand, CompoundCommand, DeleteGroupCommand, DeleteTextLabelsCommand,
                                  InsertGroupCommand)
        from core.textlabel import TextLabel
        from core import wanic_landdoc as LD
        old = [x for x in getattr(sc, "groups", []) or [] if (getattr(x, "ext", None) or {}).get("wanic_road_sta")]
        oldl = [t for t in getattr(self, "_sta_labels", []) or [] if t in (sc.text_labels or [])]
        cmds = [DeleteGroupCommand(x) for x in old] + ([DeleteTextLabelsCommand(oldl)] if oldl else [])
        tl = []
        if m.faces:
            g_ = Group(m, name=f"จุดกึ่งกลางถนน STA ทุก {step:g} ม. ({len(out)} จุด)")
            g_.ext = {"wanic_road_sta": {"step": step, "n": len(out)}}
            g_.ifc = {"class": "IfcAnnotation", "name": "จุดกึ่งกลางถนน STA"}
            cmds.append(InsertGroupCommand(g_))
            tl = [TextLabel(_V(x, y, 0.08), _V(0.0, 0.0, 0.6), t, LD.LAYER) for (x, y), t in labels]
            cmds += [AddTextLabelCommand(t) for t in tl]
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self.app.viewport.update()
        self._sta_labels = tl
        if on:
            self.ld_out.appendPlainText(f"\nจุดกึ่งกลางถนน STA ทุก {step:g} ม.: {len(out)} จุด บน {len(roads)} สาย "
                                        "(สถานี กม.+ม. นับจากต้นสายตามแนวกึ่งกลาง · จุดสุดท้ายที่ปลายสาย)")
        return out

    def _curve_marks(self, made):
        """The start and the end of every curve marked on the road (owner 1 Jan «ให้มีจุดเริ่มต้นโค้ง และจุดสิ้นสุดโค้ง
        ด้วย … ทำสัญลักษณ์ไว้ด้วย … และให้รายงานว่าโค้งกี่องศา»): PC a green disc, PT a blue disc, the PI a small yellow
        one, with «PC n» / «PT n» and, at the PI, «โค้ง n Δ … R … L …»; the earlier marks replaced."""
        from core import wanic_road_curves as RC
        from core.group import Group
        from core.mesh import Mesh
        from PySide6.QtGui import QVector3D as _V
        m = Mesh()
        labels = []
        n = 0

        def disc(c, r, colour, mat):
            pts = [(c[0] + r * math.cos(2 * math.pi * k / 16), c[1] + r * math.sin(2 * math.pi * k / 16)) for k in range(16)]
            f = m.add_face([_V(x, y, 0.024) for x, y in pts])
            if f is not None:
                f.attrs.update({"color": colour, "mat": mat})
        for g, _r in made:
            road = (g.ext or {}).get("wanic_site_road") or {}
            for c in road.get("curves") or []:
                n += 1
                disc(c["pc"], 0.9, (0.10, 0.70, 0.20), "จุดเริ่มโค้ง PC")
                disc(c["pt"], 0.9, (0.10, 0.35, 0.90), "จุดสิ้นสุดโค้ง PT")
                disc(c["pi"], 0.5, (1.00, 0.85, 0.10), "จุดตัดแนว PI")
                labels.append((c["pc"], f"PC{n}"))
                labels.append((c["pt"], f"PT{n}"))
                labels.append((c["pi"], f"โค้ง {n}: Δ {RC._dms(c['delta'])} R {c['R']:,.0f} ม. L {c['L']:,.2f} ม."))
        if self.app is None or getattr(self.app, "viewport", None) is None:
            self._curve_mark_data = (m, labels)
            return m, labels
        from core.history import (AddTextLabelCommand, CompoundCommand, DeleteGroupCommand, DeleteTextLabelsCommand,
                                  InsertGroupCommand)
        from core.textlabel import TextLabel
        from core import wanic_landdoc as LD
        sc = self.app.scene
        old = [x for x in getattr(sc, "groups", []) or [] if (getattr(x, "ext", None) or {}).get("wanic_curve_marks")]
        oldl = [t for t in getattr(self, "_curve_labels", []) or [] if t in (sc.text_labels or [])]
        cmds = [DeleteGroupCommand(x) for x in old] + ([DeleteTextLabelsCommand(oldl)] if oldl else [])
        tl = []
        if m.faces:
            g_ = Group(m, name=f"จุดเริ่ม/สิ้นสุดโค้ง {n} โค้ง (PC เขียว · PT น้ำเงิน · PI เหลือง)")
            g_.ext = {"wanic_curve_marks": {"n": n}}
            g_.ifc = {"class": "IfcAnnotation", "name": "จุดเริ่ม/สิ้นสุดโค้ง"}   # a mark, not a material (as the pegs)
            cmds.append(InsertGroupCommand(g_))
            tl = [TextLabel(_V(x + 1.2, y + 1.2, 0.08), _V(0.0, 0.0, 0.8), t, LD.LAYER) for (x, y), t in labels]
            cmds += [AddTextLabelCommand(t) for t in tl]
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self.app.viewport.update()
        self._curve_labels = tl
        return m, labels

    def road_names_edit(self, values=None):
        """ชื่อซอย / เลขถนน of every road built (owner 1 Jan): a table prefilled from the map's labels and the deed —
        the name and the road number typed where the map did not print them; ``values`` [(name, number)] for tests."""
        made = getattr(self, "_made_roads", None) or []
        if not made:
            raise ValueError("ยังไม่ได้สร้างถนน — กด «สร้างถนนตามแผนที่» ก่อน")
        import re
        rows = []
        for g, _r in made:
            nm = ((g.ext or {}).get("wanic_site_road") or {}).get("name", "")
            m = re.search(r"(\d{1,4})\s*$", nm) if nm.startswith("ทางหลวง") else None
            rows.append(("" if nm.startswith("ถนนตามแผนที่") else re.sub(r"\s*\d{1,4}\s*$", "", nm) if m else nm,
                         m.group(1) if m else ""))
        if values is None:
            from PySide6.QtWidgets import QDialog, QDialogButtonBox
            dlg = QDialog(self)
            dlg.setWindowTitle("ชื่อซอย / เลขถนน")
            lay = QVBoxLayout(dlg)
            lb_ = QLabel("ตรวจ/กรอกชื่อถนนหรือซอย และเลขถนน (ทางหลวงชนบท ทางหลวงแผ่นดิน) — ที่โปรแกรมอ่านจากแผนที่และโฉนด"
                         "เติมไว้แล้ว ช่องว่าง = ไม่มีชื่อ")
            lb_.setWordWrap(True)
            lay.addWidget(lb_)
            t = QTableWidget(len(rows), 3)
            t.setHorizontalHeaderLabels(["ถนน (ยาว)", "ชื่อถนน / ซอย", "เลขถนน"])
            for r_, ((g, _r), (nm, no)) in enumerate(zip(made, rows)):
                L = re.search(r"ยาว ([\d,.]+) ม\.", g.name)
                it = QTableWidgetItem(f"สายที่ {r_ + 1} ({L.group(1) if L else '-'} ม.)")
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(r_, 0, it)
                t.setItem(r_, 1, QTableWidgetItem(nm))
                t.setItem(r_, 2, QTableWidgetItem(no))
            from PySide6.QtWidgets import QHeaderView
            hh = t.horizontalHeader()
            hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
            hh.setSectionResizeMode(1, QHeaderView.Stretch)
            hh.setSectionResizeMode(2, QHeaderView.Interactive)
            t.setColumnWidth(2, 110)
            lay.addWidget(t)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            dlg.resize(620, 360)
            if not dlg.exec():
                return None
            values = [((t.item(r_, 1).text() if t.item(r_, 1) else "").strip(),
                       (t.item(r_, 2).text() if t.item(r_, 2) else "").strip()) for r_ in range(len(rows))]
        pn = self._building_panel()
        site = list((pn.data().get("drawing_info") or {}).get("site_roads") or []) if pn is not None else []
        for k, ((g, _r), (nm, no)) in enumerate(zip(made, values)):
            r_ = g.ext.setdefault("wanic_site_road", {})
            old = r_.get("name", "")
            full = (f"{nm} {no}".strip() if nm.startswith("ทางหลวง") else
                    (f"{nm} (ถนนหมายเลข {no})" if nm and no else (f"ถนนหมายเลข {no}" if no else nm))) or old
            r_["name"] = full
            for g_p in (getattr(self, "_road_parts", {}) or {}).get(id(g), [g]):
                g_p.name = re.sub(r"^((?:ถนน(?:ใน|นอก)แปลง: )?).*?(?= กว้าง )", lambda m_: m_.group(1) + full, g_p.name)
                g_p.ext.setdefault("wanic_site_road", {})["name"] = full
            for srd in site:
                if srd.get("name") == old:
                    srd["name"] = full
        if pn is not None and site:
            self._site_info_put(site_roads=site)
        self._road_labels(made)
        return [((g.ext or {}).get("wanic_site_road") or {}).get("name") for g, _r in made]

    def _road_labels(self, made):
        """The roads' names written on them in the model (the middle of each), the earlier ones replaced."""
        if self.app is None or getattr(self.app, "viewport", None) is None:
            return []
        from core.history import AddTextLabelCommand, CompoundCommand, DeleteTextLabelsCommand
        from core.textlabel import TextLabel
        from core import wanic_landdoc as LD
        from PySide6.QtGui import QVector3D as _V
        new = []
        for g, _roads in made:
            r_ = (g.ext or {}).get("wanic_site_road") or {}
            pts = r_.get("pts") or []
            if len(pts) < 2 or r_.get("name", "").startswith("ถนนตามแผนที่"):
                continue
            mid = pts[len(pts) // 2]
            new.append(TextLabel(_V(mid[0], mid[1], 0.06), _V(0.0, 0.0, 1.0), r_["name"], LD.LAYER))
        old = [t for t in getattr(self, "_road_text", []) or [] if t in (self.app.scene.text_labels or [])]
        cmds = ([DeleteTextLabelsCommand(old)] if old else []) + [AddTextLabelCommand(t) for t in new]
        if cmds:
            self.app.viewport.history.execute(CompoundCommand(cmds))
            self.app.viewport.update()
        self._road_text = new
        return new

    def landdoc_road_sides(self, sides=None):
        """The road along the parcel's sides ``sides`` (indices of the peg table's sides; None: asked): the strip the
        road's width in from the side — inside the parcel, cut to its boundary (owner 1 Jan «การสร้างถนนให้สร้างในที่ดิน
        ในแปลงเท่านั้น ห้ามออกนอกแปลงที่ดิน») — built as «สร้างถนนจากเส้นที่เลือก»."""
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ใส่หมุดรอบแปลงอย่างน้อย 3 หมุดก่อน")
        if sides is None:
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QListWidget, QListWidgetItem
            dlg = QDialog(self)
            dlg.setWindowTitle("ด้านแปลงที่ติดถนน (ดูรูปแผนที่ในโฉนด)")
            lay = QVBoxLayout(dlg)
            lay.addWidget(QLabel("ติ๊กด้านที่รูปแผนที่ในโฉนดเขียนว่าติด «ถนน…» หรือ «ทางสาธารณะประโยชน์» (ถนนหัวมุมติ๊กได้ 2 ด้าน)"))
            lst = QListWidget()
            for lab, i in self.road_sides():
                it = QListWidgetItem(lab)
                it.setData(Qt.UserRole, i)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Unchecked)
                lst.addItem(it)
            lay.addWidget(lst)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            lay.addWidget(bb)
            if not dlg.exec():
                return []
            sides = [lst.item(r).data(Qt.UserRole) for r in range(lst.count())
                     if lst.item(r).checkState() == Qt.Checked]
        if not sides:
            raise ValueError("ยังไม่ได้เลือกด้านที่ติดถนน")
        w = float(self.ld_road_w.value())
        o = (pegs[0][1], pegs[0][2])
        xy = [(e - o[0], n - o[1]) for _m, e, n in pegs]
        area2 = sum(xy[i][0] * xy[(i + 1) % len(xy)][1] - xy[(i + 1) % len(xy)][0] * xy[i][1] for i in range(len(xy)))
        ccw = area2 > 0
        base = self.ld_road_name.text().strip() or "ถนนสาธารณะ"
        made = []
        for k, i in enumerate(sorted(set(int(x) for x in sides))):
            (ax, ay), (bx, by) = xy[i % len(xy)], xy[(i + 1) % len(xy)]
            L = math.hypot(bx - ax, by - ay)
            if L < 1e-6:
                continue
            ux, uy = (bx - ax) / L, (by - ay) / L
            nx, ny = (-uy, ux) if ccw else (uy, -ux)               # into the parcel (owner 1 Jan: roads inside only)
            d = w / 2
            a = (ax + nx * d - ux * w, ay + ny * d - uy * w)
            b = (bx + nx * d + ux * w, by + ny * d + uy * w)       # cut to the boundary by landdoc_road
            if len(sides) > 1:
                self.ld_road_name.setText(f"{base} {k + 1}")
            try:
                made.append(self.landdoc_road([a, b], clip=True))
            finally:
                self.ld_road_name.setText(base)
        return made

    def landdoc_make_many(self):
        """Every parcel of the «หลายแปลง» table into the model at its real place against the others: the shared pegs
        once, each parcel's boundary, ground, name and area (one undo; earlier land groups replaced)."""
        from core import wanic_landdoc as LD, wanic_parcel as PA
        from core.history import (AddTextLabelCommand, CompoundCommand, DeleteGroupCommand,
                                  DeleteTextLabelsCommand, InsertGroupCommand)
        from core.textlabel import TextLabel
        from PySide6.QtGui import QVector3D as _V
        parcels = self.landdoc_parcels()
        bad = PA.overlaps(parcels)
        allp = {m: (m, e, n) for p in parcels for m, e, n in p["pegs"]}
        origin = (parcels[0]["pegs"][0][1], parcels[0]["pegs"][0][2])
        loc_all = LD.local(list(allp.values()), origin)
        sc_ = int(self.ld_scale.currentData() or 0) if hasattr(self, "ld_scale") else 0
        sc_ = sc_ or LD.scale_for(loc_all)
        gs, labels, named = [], [], set()
        nm_ = self.ld_show_names.isChecked() if hasattr(self, "ld_show_names") else True
        sd_ = self.ld_show_sides.isChecked() if hasattr(self, "ld_show_sides") else True
        lines = []
        for p in parcels:
            loc = LD.local(p["pegs"], origin)
            new_ = {q[0] for q in ((getattr(self, "_subdiv", None) or {}).get("pegs") or {}).get("new", [])}
            for g in LD.groups(loc, scale=sc_, new_pegs=new_):
                g.ext = {"wanic_landdoc": {"origin": list(origin), "datum": self.ld_datum.currentText(),
                                           "zone": self.ld_zone.currentData(), "parcel": p["name"],
                                           "pegs": [list(q) for q in p["pegs"]]}}
                gs.append(g)
            pegnames = {m for m, _e, _n in p["pegs"]}
            xs_, ys_ = [q[1] for q in loc_all], [q[2] for q in loc_all]
            near = max(3.0, 0.12 * max(max(xs_) - min(xs_), max(ys_) - min(ys_), 1.0))
            for x, y, z, t_ in LD.labels(loc, p["pegs"], p.get("rnw"), names=nm_, sides=sd_):
                if t_ in pegnames:
                    if t_ in named:
                        continue                          # a shared peg is named once
                    named.add(t_)
                elif t_.startswith("ยาว") and any(t_ == u and ((x - a) ** 2 + (y - b) ** 2) ** .5 < near
                                                   for a, b, _c, u in labels):
                    continue                              # review 31 Dec: a shared side's length once
                labels.append((x, y, z, t_))
            cx = sum(q[1] for q in loc) / len(loc)
            cy = sum(q[2] for q in loc) / len(loc)
            sp_ = max(max(q[1] for q in loc) - min(q[1] for q in loc), max(q[2] for q in loc) - min(q[2] for q in loc))
            labels.append((cx, cy + max(1.0, sp_ / 14.0), 0.0, f"▣ {p['name']}"))   # above the area, not on it
            a = abs(PA.signed_area([(e, n) for _m, e, n in p["pegs"]]))
            sh = ", ".join(f"{k} (ร่วมกับ {', '.join(v)})" for k, v in p["shared"].items())
            lines.append(f"{p['name']}: {len(p['pegs'])} หมุด · เนื้อที่ {a:,.2f} ตร.ม. = {PA.rai(a)}"
                         + (f" · หมุดร่วม {sh}" if sh else ""))
        txt = "\n".join([f"หลายแปลง {len(parcels)} แปลง · หมุดทั้งหมด {len(allp)} หมุด"] + lines +
                        ([f"⚠ แปลงซ้อนทับกัน: {' · '.join(a + ' กับ ' + b for a, b in bad)} — ตรวจลำดับหมุดหรือพิกัด"]
                         if bad else []))
        if self.app is None or getattr(self.app, "viewport", None) is None:
            self.ld_out.setPlainText(txt)
            return gs, labels
        sc = self.app.scene
        cmds = [DeleteGroupCommand(g) for g in list(sc.groups) if "wanic_landdoc" in (getattr(g, "ext", None) or {})]
        old = [lb for lb in getattr(sc, "text_labels", []) or [] if getattr(lb, "layer", None) == LD.LAYER]
        if old:
            cmds.append(DeleteTextLabelsCommand(old))
        cmds += [InsertGroupCommand(g) for g in gs]
        for x, y, z, t_ in labels:
            cmds.append(AddTextLabelCommand(TextLabel(_V(x, y, z), _V(0.0, 0.0, 0.8), t_, LD.LAYER)))
        self.app.viewport.history.execute(CompoundCommand(cmds))
        nfy = getattr(self.app.viewport, "notify_scene_changed", None)
        if callable(nfy):
            nfy()
        self.app.viewport.update()
        self.ld_out.setPlainText(txt + f"\n\nสร้าง {len(parcels)} แปลงในโมเดลแล้ว (หมุดแรกของแปลงแรก = จุด 0,0)")
        return gs, labels

    def landdoc_report_many(self, folder=None):
        """One report per parcel of the «หลายแปลง» table, into ``folder`` (owner 31 Dec «แยกรายงานออกจากกัน»)."""
        import os
        import re
        parcels = self.landdoc_parcels()
        if folder is None:
            folder = QFileDialog.getExistingDirectory(self, "โฟลเดอร์สำหรับรายงานแยกแปลง")
            if not folder:
                return None
        out = []
        try:
            for p in parcels:
                self._ld_one(p)
                safe = re.sub(r'[\\/:*?"<>|]+', "_", p["name"]).strip() or "แปลง"
                path = os.path.join(folder, f"รายงานแปลงที่ดิน_{safe}.pdf")
                n = self.landdoc_report(path)
                out.append((p["name"], path, n))
        finally:
            self._ld_one(None)
        self.ld_out.appendPlainText("\nรายงานแยกแปลง:\n" + "\n".join(f"  {a}: {n} หน้า — {b}" for a, b, n in out))
        return out

    def landdoc_find(self, text=None, open_=True):
        """Find the land and make it: tie the pegs (LandsMaps point, Google link or sheet), make the pegs and the
        ground in the model, then Google Earth at the parcel (owner 31 Dec)."""
        from core import wanic_zoning as Z
        if len(self.landdoc_pegs()) < 3:
            raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน — แนบเอกสารที่ดิน นำเข้า CSV หรือคลิกหมุดบนรูปเอกสาร")
        if text is None:
            from PySide6.QtWidgets import QInputDialog
            import webbrowser
            if open_:
                webbrowser.open(Z.LANDSMAPS)
            d_ = getattr(self, "ld_doc", None) or {}
            hint = " · ".join(f"{k} {d_[k]}" for k in ("deed", "parcel", "rawang") if d_.get(k))
            text, ok = QInputDialog.getText(self, "หาตำแหน่งที่ดิน",
                                            "เปิด LandsMaps แล้ว — ค้นแปลงด้วยจังหวัด อำเภอ เลขที่ดิน/เลขโฉนด แล้วคัดลอก"
                                            "ค่าพิกัดแปลง (ละติจูด, ลองจิจูด) มาวาง\nหรือวางลิงก์ Google Maps ที่แปลง หรือเลขระวาง "
                                            "(ได้ตำแหน่งโดยประมาณ)" + (f"\nจากเอกสาร: {hint}" if hint else ""),
                                            text=d_.get("rawang", ""))
            if not ok or not text.strip():
                return None
        from core import wanic_parcel as PA
        pegs = self.landdoc_pegs()
        if PA._real([(e, n) for _nm, e, n in pegs]):
            # review 31 Dec: pegs already on UTM (a CSV, a survey) are not moved — the point is only compared
            ll = PA.parse_latlon(text)
            if ll:
                from core import wanic_survey as S_
                z_ = self.ld_zone.currentData() or 47
                u = S_.to_utm(ll[0], ll[1], self.ld_datum.currentText() or "WGS84", z_)
                cx = sum(e for _n, e, _n2 in pegs) / len(pegs)
                cy = sum(n for _n, _e, n in pegs) / len(pegs)
                note = (f"หมุดในตารางเป็นพิกัด UTM อยู่แล้ว — ไม่เลื่อนหมุด · จุดที่วางห่างกลางแปลง "
                                            f"{((u['E'] - cx) ** 2 + (u['N'] - cy) ** 2) ** .5:,.1f} ม.")
            else:
                note = ("หมุดในตารางเป็นพิกัด UTM อยู่แล้ว — ไม่เลื่อนหมุด")
        else:
            note = ""
            self.pa_k1.clear()
            self._ld_tie(text.strip())
        self.landdoc_make()
        if note:
            self.ld_out.appendPlainText(note)
        return self.landdoc_earth(open_=open_)

    def landdoc_earth(self, path=None, open_=True):
        if not self._real_quiet() and self._deed_place_url(True, open_):
            return None
        if not self._ld_real():
            return None
        self.pa_res = None
        out = self.parcel_earth(path, open_)
        self.ld_out.appendPlainText("Google Earth: เปิดไฟล์ KML ที่แปลง (หมุด + ผิวที่ดิน) และ Google Earth บนเว็บที่ตำแหน่งแปลง\n"
                                    f"{out[1]}\nไฟล์ KML: {out[0]}")
        self._ld_steps()
        return out

    def _l7018_note(self, sh) -> str:
        """An L7018 sheet typed where a peg goes: what it is, and whether the parcel lies on it."""
        lon0, lat0, lon1, lat1 = sh["bounds"]
        txt = (f"«{sh['sheet']}» คือระวางแผนที่ L7018 1:50,000 ({sh['title']} · ละติจูด {lat0:.2f}°–{lat1:.2f}° "
               f"ลองจิจูด {lon0:.2f}°–{lon1:.2f}°) ไม่ใช่หมุด — ไม่ใช้ผูกพิกัดหมุด (กรอบระวางกว้างหลายกิโลเมตร)")
        ll = ((getattr(self, "ld_doc", None) or {}).get("deed_links") or {}).get("latlon")
        if ll:
            inside = lat0 <= ll[0] <= lat1 and lon0 <= ll[1] <= lon1
            txt += (" · ตรวจแล้ว แปลงอยู่ในระวางนี้ ✓" if inside else " · ⚠ แปลงไม่อยู่ในระวางนี้ — ตรวจเลขระวาง")
        from core import wanic_parcel as PA
        frame = PA.sheet_frame_text(sh)
        return (txt + " · ผูกพิกัดด้วยค่าพิกัดแปลงจาก LandsMaps หรือเลขระวางที่ดินในโฉนด (เช่น 4625 II 2498-2)\n"
                + "\n".join(frame))

    def _real_quiet(self) -> bool:
        try:
            return self._ld_real(ask=False)
        except ValueError:                                  # fewer than 3 pegs yet
            return False

    def _deed_place_url(self, earth=False, open_=True):
        """The deed's place (from its sheet) on Google when the pegs are not tied yet (owner 1 Jan «เชื่อมต่อไปยัง
        Google ให้ใช้แผนที่»); None when the deed gave no place."""
        ll = ((getattr(self, "ld_doc", None) or {}).get("deed_links") or {}).get("latlon")
        if not ll:
            return None
        lat, lon = ll
        url = (f"https://earth.google.com/web/@{lat:.6f},{lon:.6f},60a,1500d,35y,0h,0t,0r" if earth else
               f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}")
        import os as _os
        if open_ and not _os.environ.get("WANIC_OFFLINE"):
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(url))
        self.ld_out.appendPlainText(f"{'Google Earth' if earth else 'Google Maps'} ที่ตำแหน่งตามระวางในโฉนด (โดยประมาณ — "
                                    f"ยังไม่ได้ผูกพิกัดหมุด): {url}")
        return url

    def landdoc_maps(self, open_=True):
        import os
        import tempfile
        from core import wanic_parcel as PA
        if not self._real_quiet():
            url = self._deed_place_url(False, open_)
            if url:
                return url
        if not self._ld_real():
            return None
        self.pa_res = None
        url = self.parcel_maps(open_)
        _res, rows = self._pa_geo()
        kml = os.path.join(tempfile.gettempdir(), "WANICNSURVEY_แปลงที่ดิน.kml")
        with open(kml, "w", encoding="utf-8") as f:
            f.write(PA.kml(rows, "แปลงที่ดิน"))
        self.ld_out.appendPlainText(f"Google Maps: {url}\nผิวแปลงบน Google Maps: เปิด mymaps.google.com → สร้างแผนที่ใหม่ → "
                                    f"นำเข้า → เลือกไฟล์ {kml}")
        self._ld_steps()
        return url

    def _ld_steps(self):
        """How the UTM became the latitude/longitude Google reads (owner 30 Dec): the first peg worked, a table of all."""
        from core import wanic_parcel as PA
        z_, d_ = self.ld_zone.currentData() or 47, self.ld_datum.currentText() or "WGS84"
        _res, rows = self._pa_geo()
        lines = [""] + PA.utm_steps_text(rows, z_, d_) + ["", "ตารางแปลงค่าพิกัดทุกหมุด (UTM → WGS 84):"]
        lines += [f"  {nm}: E {e:,.3f} N {n:,.3f} → {PA.latlon_dms(lat, 'N', 'S')} {PA.latlon_dms(lon, 'E', 'W')} "
                  f"({lat:.7f}, {lon:.7f})" for nm, e, n, lat, lon in rows]
        lines += [""] + PA.sheets_text(rows)                      # the L7018 sheet (owner 30 Dec)
        self.ld_out.appendPlainText("\n".join(lines))

    def landdoc_csv(self, path=None, map_to=None):
        """Pegs from a CSV into the table, the area, then the parcel's map (owner 30 Dec)."""
        from core import wanic_parcel as PA
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "นำเข้าหมุดจากไฟล์ CSV / Excel", "",
                                                  "CSV / TXT / Excel (*.csv *.txt *.xlsx);;ทุกไฟล์ (*)")
            if not path:
                return None
        raw = open(path, "rb").read()
        if str(path).lower().endswith(".xlsx"):              # owner 30 Dec: CSV2.xlsx, CSV2_CL.xlsx
            from core import wanic_province as PV
            text = PA.rows_to_text(PV.rows_from_xlsx(raw))
        else:
            for enc in ("utf-8-sig", "cp874", "utf-16"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                raise ValueError("อ่านไฟล์ไม่ได้ — บันทึกเป็น CSV UTF-8")
        pts = PA.parse_csv(text)
        if len(pts) < 3:
            raise ValueError("ไฟล์มีหมุดน้อยกว่า 3 หมุด — ต้องมี ชื่อ, E, N ทุกแถว")
        topo = PA.looks_topo(pts)
        self.ld_fill(pts, used=set() if topo else None)
        self.ld_doc = dict(self.ld_doc or {}, how=f"นำเข้าจากไฟล์ {path}" + "".join(f" · {w}" for w in PA.SWAPPED))
        if topo:
            # survey shots, not pegs (owner 30 Dec «ถ้าส่งไฟล์เข้าโปรแกรมเรา จะจัดการอย่างไร»): nothing ticked, no
            # parcel map — say what the file is and where it is used
            self.ld_out.setPlainText(
                f"อ่านจาก: {path}\n"
                f"ไฟล์นี้เป็นจุดสำรวจภูมิประเทศ {topo['n']:,} จุด (มีค่าระดับ Z {topo['z']:,} จุด) ไม่ใช่หมุดหลักเขตของแปลง "
                f"— ต่อจุดตามลำดับในไฟล์แล้วแนวเขตตัดกันเอง {topo['cross']:,} ครั้ง จึงยังไม่ติ๊กหมุดใด\n\n"
                "ใช้ได้ 2 ทาง:\n"
                "1. ทำแปลงที่ดิน: ติ๊กช่อง «ใช้» เฉพาะหมุดหลักเขต เรียงรอบแปลง (หรือกด «เลือกอัตโนมัติ: หมุดขอบนอก») "
                "แล้วกด «คำนวณเนื้อที่»\n"
                "2. ทำพื้นผิวดิน เส้นชั้นความสูง รูปตัด ปริมาณดินขุด-ถม: แท็บ «ถนน» → «นำเข้าจุดสำรวจ» เลือกไฟล์เดียวกัน "
                "(รองรับ CSV และ Excel) — จุดที่มีรหัส CL ใช้เป็นแนวทางให้เอง ถ้าไม่มี ให้เขียนเส้นแนวทางในโมเดล")
            return None
        self.landdoc_area()
        return self.landdoc_map(map_to)

    def landdoc_map(self, path=None):
        from core import wanic_parcel as PA, wanic_parcel_map as PM
        pegs = self.landdoc_pegs()
        if len(pegs) < 3:
            raise ValueError("ใส่หมุดอย่างน้อย 3 หมุดก่อน (หรือกด «นำเข้า CSV…»)")
        known = {}
        try:
            known = self._pa_known()
        except Exception:                                  # noqa: BLE001 — the tie is optional here
            known = {}
        res = PA.analyse(pegs, known=known)
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "บันทึกแผนที่แปลงที่ดิน", "แผนที่แปลงที่ดิน.pdf", "PDF (*.pdf)")
            if not path:
                return res
        import datetime as _dt
        th_m = ("มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน", "กรกฎาคม", "สิงหาคม", "กันยายน",
                "ตุลาคม", "พฤศจิกายน", "ธันวาคม")
        t_ = _dt.date.today()
        f_ = ((getattr(self, "ld_doc", None) or {}).get("fields") or {})
        # owner 1 Jan (the map sheet came with «ที่ตั้ง -»): the deed's sub-district, district and province, its numbers
        place_ = " ".join(x for x in (f"ต.{f_['tambon']}" if f_.get("tambon") else "",
                                      f"อ.{f_['amphoe']}" if f_.get("amphoe") else "",
                                      f"จ.{f_['province']}" if f_.get("province") else "") if x)
        proj_ = " · ".join(x for x in (f"โฉนดเลขที่ {f_['deed']}" if f_.get("deed") else "",
                                       f"เลขที่ดิน {f_['parcel']}" if f_.get("parcel") else "",
                                       f"ระวาง {f_['rawang']}" if f_.get("rawang") else "") if x)
        info = {"project": proj_, "place": place_, "zone": self.ld_zone.currentData(), "datum": self.ld_datum.currentText(),
                "date": f"{t_.day} {th_m[t_.month - 1]} {t_.year + 543}"}
        try:
            from core import wanic_calc as C_
            info["engineer"] = (getattr(C_, "DEFAULTS", {}) or {}).get("engineer", "")
        except Exception:                                  # noqa: BLE001
            pass
        prov = ""
        try:                                               # the province of the job, else the one the user set
            w_ = self.window()
            panel = getattr(w_, "building_panel", None)
            if panel is not None and hasattr(panel, "data"):
                prov = str(panel.data().get("province") or "")
        except Exception:                                  # noqa: BLE001
            prov = ""
        if not prov:
            prov = str(f_.get("province") or "")
        if not prov:
            from core import wanic_zoning as Z
            prov = Z.chosen_province()
        info["province"] = prov
        PM.write_pdf(path, res, info)
        png = str(path)[:-4] + ".png" if str(path).lower().endswith(".pdf") else str(path) + ".png"
        files = PM.write_png(png, res, info)
        n_ = len(files)
        self.ld_out.appendPlainText(
            f"แผนที่แปลงที่ดิน {n_} แผ่น: {path} และ {', '.join(files)}"
            + ("" if n_ > 1 else " — แผ่นผังเมือง/เขตคุ้มครองสิ่งแวดล้อมจะเพิ่มเมื่อหมุดเป็นพิกัด UTM จริง และจังหวัด"
                                 "มีแผนที่ท้ายประกาศในโปรแกรม (ตอนนี้: ภูเก็ต)"))
        return res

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
        sc_ = int(self.ld_scale.currentData() or 0) if hasattr(self, "ld_scale") else 0
        sc_ = sc_ or LD.scale_for(loc)
        gs = LD.groups(loc, scale=sc_)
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
        nm_ = self.ld_show_names.isChecked() if hasattr(self, "ld_show_names") else True
        sd_ = self.ld_show_sides.isChecked() if hasattr(self, "ld_show_sides") else True
        for x, y, z, t_ in LD.labels(loc, pegs, self.landdoc_rnw(), names=nm_, sides=sd_):
            cmds.append(AddTextLabelCommand(TextLabel(_V(x, y, z), _V(0.0, 0.0, 0.8), t_, LD.LAYER)))
        self.app.viewport.history.execute(CompoundCommand(cmds))
        nfy = getattr(self.app.viewport, "notify_scene_changed", None)
        if callable(nfy):
            nfy()
        self.app.viewport.update()
        self.ld_out.setPlainText(txt + f"\n\nสร้างหมุด {len(pegs)} หมุดในโมเดลแล้ว (หมุดแรก = จุด 0,0 ของโมเดล) · "
                                       f"มาตราส่วนงาน 1:{sc_:,} — สัญลักษณ์หมุดกว้าง {2 * LD.size_at(sc_):.2f} ม.")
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
