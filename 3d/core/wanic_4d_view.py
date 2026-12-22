# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The 4D player over the 3D view (owner, 3 Dec «แสดงอาคาร 4D สวยๆ อลังการ»).

A dark glass panel on the viewport: the working day and its date, what is being built, the progress by
value (the plan's S-curve) and the money in place, a small bar chart of the plan with the day line
running across it, and the controls — play / pause, back to the start, to the end, a time bar to drag,
how long the whole play takes, the camera going round the building, the pieces being built glowing.
The pieces appear on the day the plan builds them (:mod:`core.wanic_4d`); the walls are brick red
until plastered and cement grey until painted. Nothing is written to the undo list: closing the panel
puts every piece, colour and the camera back as they were.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFrame, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QSlider, QVBoxLayout, QWidget)

from core import wanic_4d as F4

PANEL_CSS = """
#p4d { background: rgba(14, 18, 28, 218); border: 1px solid rgba(249, 115, 22, 160); border-radius: 12px; }
#p4d QLabel { color: #E5E7EB; background: transparent; }
#p4d #title { font-size: 15px; font-weight: bold; color: #FDBA74; }
#p4d #day { font-size: 22px; font-weight: bold; color: white; }
#p4d #date { font-size: 12px; color: #93C5FD; }
#p4d #doing { font-size: 13px; font-weight: bold; color: #FB923C; }
#p4d #money { font-size: 12px; color: #A7F3D0; }
#p4d QPushButton { background: #1F2937; color: white; border: 1px solid #374151; border-radius: 6px;
                   padding: 4px 9px; font-weight: bold; }
#p4d QPushButton:hover { background: #374151; }
#p4d #play { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #DC2626, stop:1 #F97316); border: none; }
#p4d QCheckBox, #p4d QComboBox, #p4d QDateEdit { color: #E5E7EB; }
#p4d QComboBox, #p4d QDateEdit { background: #111827; border: 1px solid #374151; border-radius: 4px; padding: 1px 4px; }
#p4d QProgressBar { background: #111827; border: 1px solid #374151; border-radius: 6px; height: 16px;
                    color: white; text-align: center; font-weight: bold; }
#p4d QProgressBar::chunk { border-radius: 5px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                           stop:0 #16A34A, stop:1 #84CC16); }
#p4d QSlider::groove:horizontal { height: 6px; background: #374151; border-radius: 3px; }
#p4d QSlider::sub-page:horizontal { background: #F97316; border-radius: 3px; }
#p4d QSlider::handle:horizontal { background: white; width: 14px; margin: -5px 0; border-radius: 7px; }
"""

#: one colour a plan task (the Gantt rows and the HUD)
TASK_COLORS = {"site": "#A3A3A3", "earth": "#A16207", "frame": "#2563EB", "roof": "#7C3AED", "wall": "#DC2626",
               "mep": "#0891B2", "open": "#CA8A04", "finish": "#16A34A", "paint": "#DB2777",
               "outside": "#65A30D", "other": "#6B7280"}

SPEEDS = (("เร็ว 20 วินาที", 20.0), ("ปกติ 40 วินาที", 40.0), ("ช้า 80 วินาที", 80.0), ("ละเอียด 160 วินาที", 160.0))


class MiniGantt(QWidget):
    """The plan's bars, one row a task, critical ones edged red; the day line runs across."""

    def __init__(self, tl, parent=None):
        super().__init__(parent)
        self.tl, self.day = tl, 0.0
        rows = len(tl.tasks) or 1
        self.setFixedHeight(min(170, 12 * rows + 8))

    def set_day(self, day):
        self.day = day
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        tl, w, h = self.tl, self.width(), self.height()
        p.fillRect(self.rect(), QColor(17, 24, 39, 200))
        tasks = tl.tasks
        if not tasks or not tl.days:
            p.end()
            return
        lab = 118
        rh = (h - 6) / len(tasks)
        f = QFont(self.font())
        f.setPointSizeF(7.0)
        p.setFont(f)
        sx = (w - lab - 6) / tl.days
        for i, t in enumerate(tasks):
            y = 3 + i * rh
            base = t.key.rstrip("0123456789")
            col = QColor(TASK_COLORS.get(base, "#6B7280"))
            done = self.day >= t.ef
            on = t.es <= self.day < t.ef
            p.setPen(QColor("#F9FAFB") if on else QColor("#9CA3AF"))
            p.drawText(QRectF(3, y, lab - 6, rh), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(t.name, Qt.ElideRight, lab - 6))
            x0, x1 = lab + t.es * sx, lab + t.ef * sx
            bg = QColor(col)
            bg.setAlpha(70)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(x0, y + 1.5, max(2.0, x1 - x0), rh - 3), 2, 2)
            fill = min(max(self.day, t.es), t.ef)
            if fill > t.es:
                c2 = QColor(col)
                c2.setAlpha(255 if (on or done) else 120)
                p.setBrush(c2)
                p.drawRoundedRect(QRectF(x0, y + 1.5, max(2.0, (fill - t.es) * sx), rh - 3), 2, 2)
            if getattr(t, "critical", False):
                p.setPen(QPen(QColor("#EF4444"), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x0, y + 1.5, max(2.0, x1 - x0), rh - 3), 2, 2)
        x = lab + self.day * sx
        p.setPen(QPen(QColor("#FDE047"), 2))
        p.drawLine(int(x), 0, int(x), h)
        p.end()


class Player4D(QFrame):
    """The 4D panel: owns the timeline, the clock and everything it changed on the model."""

    def __init__(self, viewport, timeline, start_date: str = ""):
        super().__init__(viewport)
        self.vp, self.tl = viewport, timeline
        self.setObjectName("p4d")
        self.setStyleSheet(PANEL_CSS)
        self.day = 0.0
        self.playing = False
        self._state: dict = {}                 # id(piece) → "hidden" / "glow" / "done" / colour key
        self._saved_cam = self._camera_now()
        self._saved = {}                       # id(group) → (hidden, material)
        self._others = []                      # formwork / rebar groups hidden while playing
        self._yaw0 = None
        self._last = None
        self._build_ui(start_date)
        self._centre()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self.adjustSize()
        self.move(14, 14)
        self.show()
        self.raise_()
        self.apply(0.0, force=True)

    # -- layout -----------------------------------------------------------------------------------
    def _build_ui(self, start_date):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(5)
        top = QHBoxLayout()
        md = getattr(self.tl, "mode", "")
        t = QLabel("🏗 ก่อสร้างทีละขั้น · เสาเข็ม → หลังคา" if md == "sequence"
                   else "💰 อาคาร 5D · โมเดล + แผนงาน + ค่าก่อสร้าง" if md == "cost"
                   else "🎬 อาคาร 4D · ก่อสร้างตามแผนงาน")
        t.setObjectName("title")
        top.addWidget(t)
        top.addStretch(1)
        close = QPushButton("✕")
        close.setToolTip("ปิด 4D — กลับเป็นโมเดลปกติ (ทุกชิ้น สี มุมกล้องเดิม)")
        close.clicked.connect(self.close_player)
        top.addWidget(close)
        lay.addLayout(top)
        self.l_day = QLabel()
        self.l_day.setObjectName("day")
        lay.addWidget(self.l_day)
        self.l_date = QLabel()
        self.l_date.setObjectName("date")
        lay.addWidget(self.l_date)
        self.l_doing = QLabel()
        self.l_doing.setObjectName("doing")
        self.l_doing.setWordWrap(True)
        self.l_doing.setMinimumHeight(34)
        lay.addWidget(self.l_doing)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        lay.addWidget(self.bar)
        self.l_money = QLabel()
        self.l_money.setObjectName("money")
        lay.addWidget(self.l_money)
        self.gantt = MiniGantt(self.tl, self)
        lay.addWidget(self.gantt)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.sliderMoved.connect(lambda v: self.seek(self.tl.days * v / 1000.0))
        self.slider.sliderPressed.connect(self.pause)
        lay.addWidget(self.slider)
        row = QHBoxLayout()
        b0 = QPushButton("⏮")
        b0.setToolTip("กลับไปวันเริ่มงาน")
        b0.clicked.connect(lambda: self.seek(0.0))
        self.b_play = QPushButton("▶ เล่น")
        self.b_play.setObjectName("play")
        self.b_play.clicked.connect(self.toggle)
        b1 = QPushButton("⏭")
        b1.setToolTip("ไปวันแล้วเสร็จ")
        b1.clicked.connect(lambda: self.seek(self.tl.days))
        self.speed = QComboBox()
        for name, sec in SPEEDS:
            self.speed.addItem(name, sec)
        self.speed.setCurrentIndex(1)
        self.speed.setToolTip("เวลาที่ใช้เล่นตั้งแต่วันเริ่มจนแล้วเสร็จ")
        for w in (b0, self.b_play, b1, self.speed):
            row.addWidget(w)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.c_orbit = QCheckBox("🎥 กล้องหมุนรอบ")
        self.c_orbit.setChecked(True)
        self.c_glow = QCheckBox("✨ ไฮไลต์งานที่กำลังทำ")
        self.c_glow.setChecked(True)
        self.c_glow.toggled.connect(lambda _on: self.apply(self.day, force=True))
        row2.addWidget(self.c_orbit)
        row2.addWidget(self.c_glow)
        lay.addLayout(row2)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("วันเริ่มงาน"))
        from PySide6.QtCore import QDate
        self.start = QDateEdit()
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("dd/MM/yyyy")
        d = QDate.fromString(start_date, "yyyy-MM-dd") if start_date else QDate.currentDate()
        self.start.setDate(d if d.isValid() else QDate.currentDate())
        self.start.dateChanged.connect(lambda _d: self._hud())
        row3.addWidget(self.start)
        row3.addStretch(1)
        lay.addLayout(row3)
        self.setFixedWidth(430)

    # -- the model --------------------------------------------------------------------------------
    def _groups(self):
        return [p.ref for p in self.tl.pieces]

    def _centre(self):
        bb = [getattr(p, "bounds", None) for p in self.tl.pieces]
        bb = [b for b in bb if b]
        if not bb:
            self.c, self.R = (0.0, 0.0, 2.0), 15.0
            return
        x0, y0, z0 = (min(b[i] for b in bb) for i in range(3))
        x1, y1, z1 = (max(b[i] for b in bb) for i in range(3, 6))
        # the building, not the grass and the yard round it
        core = [b for p, b in zip(self.tl.pieces, bb) if p.task not in ("site", "outside")] or bb
        cx0, cy0 = min(b[0] for b in core), min(b[1] for b in core)
        cx1, cy1, cz1 = max(b[3] for b in core), max(b[4] for b in core), max(b[5] for b in core)
        self.c = ((cx0 + cx1) / 2, (cy0 + cy1) / 2, max(1.0, cz1 * 0.4))
        self.R = max(8.0, 1.35 * math.hypot(cx1 - cx0, cy1 - cy0, cz1))

    def _camera_now(self):
        cam = self.vp.camera
        return (cam.target.__class__(cam.target), cam.distance, cam.yaw, cam.pitch, cam.perspective)

    def _set(self, g, hidden=None, color=None, restore=False):
        key = id(g)
        if key not in self._saved:
            self._saved[key] = (g, bool(getattr(g, "hidden", False)), getattr(g, "material", None))
        if restore:
            _g, h, m = self._saved[key]
            g.hidden, g.material = h, m
            return
        if hidden is not None:
            g.hidden = hidden
        if color == "orig":
            g.material = self._saved[key][2]
        elif color is not None:
            mat = dict(self._saved[key][2] or {})
            mat["color"] = tuple(color)
            mat.pop("texture", None)
            g.material = mat

    def _want(self, p, day):
        """(hidden, colour key) of a piece on ``day``."""
        if day < p.start - 1e-9 or (day < p.day - 1e-9 and not self.c_glow.isChecked()):
            return True, None
        if day < p.day - 1e-9:
            return False, "glow"
        if p.task == "wall" and p.step == 0:
            return False, "brick"
        if p.task == "wall" and p.step == 1 and day < self._paint_day:
            return False, "cement"
        return False, "orig"

    def apply(self, day, force=False):
        """Show the model as it stands on ``day``."""
        from core.history import _dirty_group_chunks
        self.day = max(0.0, min(self.tl.days, day))
        if not hasattr(self, "_paint_day"):
            ps = [s0 for s0, _s1, key, _st, _n in self.tl.steps if key.startswith("paint")]
            self._paint_day = min(ps) if ps else max((p.day for p in self.tl.pieces if p.task == "wall"),
                                                      default=0.0)
            for g in self.vp.scene.groups:              # forms and bars are not part of the show
                rec = ((getattr(g, "ext", None) or {}).get("wanic_building")) or {}
                if rec.get("part") in ("formwork", "rebar") and not g.hidden:
                    self._set(g, hidden=True)
                    self._others.append(g)
        changed = False
        colours = {"glow": F4.GLOW, "brick": F4.BRICK, "cement": F4.CEMENT, "orig": "orig", None: None}
        for p in self.tl.pieces:
            want = self._want(p, self.day)
            if not force and self._state.get(id(p)) == want:
                continue
            self._state[id(p)] = want
            self._set(p.ref, hidden=want[0], color=colours[want[1]])
            changed = True
        if changed:
            sc = self.vp.scene
            _dirty_group_chunks(sc)
            sc.version += 1
            sel = getattr(sc, "selection", None)
            if sel is not None:
                for p in self.tl.pieces:
                    if p.ref.hidden:
                        sel.discard(p.ref)
        self._hud()
        self.vp.update()

    def _hud(self):
        tl, d = self.tl, self.day
        n = int(math.ceil(d)) if d > 0 else 0
        wk = int(math.ceil(max(n, 1) / max(tl.week, 1)))
        self.l_day.setText(f"วันที่ {n:,} / {int(math.ceil(tl.days)):,}   ·   สัปดาห์ {wk}")
        iso = self.start.date().toString("yyyy-MM-dd")
        self.l_date.setText("📅 " + F4.date_of(iso, max(n - 1, 0), tl.week)
                            + f"   →   แล้วเสร็จ {F4.date_of(iso, max(int(math.ceil(tl.days)) - 1, 0), tl.week)}")
        doing = tl.doing(d) if d < tl.days else []
        self.l_doing.setText("🔨 " + " · ".join(doing[:3]) if doing else
                             ("🏁 แล้วเสร็จ พร้อมส่งมอบ" if d >= tl.days - 1e-9 else "🚧 เริ่มงาน"))
        pc = tl.progress(d)
        self.bar.setValue(int(pc * 10))
        self.bar.setFormat(f"ความก้าวหน้า {pc:.1f} %")
        if tl.value and getattr(tl, "mode", "") == "cost":
            self.l_money.setText(cost_text(tl, d))
        elif tl.value:
            self.l_money.setText(f"💰 มูลค่างานสะสม {tl.value * pc / 100:,.0f} บาท  จาก {tl.value:,.0f} บาท")
        else:
            self.l_money.setText(f"🧱 ชิ้นส่วนที่ก่อสร้างแล้ว {len(tl.shown(d)):,} / {len(tl.pieces):,}")
        self.gantt.set_day(d)
        if not self.slider.isSliderDown():
            self.slider.blockSignals(True)
            self.slider.setValue(int(1000 * d / tl.days) if tl.days else 1000)
            self.slider.blockSignals(False)

    # -- the clock --------------------------------------------------------------------------------
    def toggle(self):
        self.pause() if self.playing else self.play()

    def play(self):
        if self.day >= self.tl.days - 1e-9:
            self.apply(0.0)
        self.playing = True
        self._last = time.monotonic()
        self.b_play.setText("⏸ หยุด")
        self._timer.start()

    def pause(self):
        self.playing = False
        self.b_play.setText("▶ เล่น")
        self._timer.stop()

    def seek(self, day):
        self.apply(day)
        self._orbit(0.0)

    def _tick(self):
        now = time.monotonic()
        dt, self._last = now - (self._last or now), now
        sec = float(self.speed.currentData() or 40.0)
        day = self.day + dt * self.tl.days / sec
        if day >= self.tl.days:
            day = self.tl.days
            self.pause()
        self.apply(day)
        self._orbit(dt)

    def _orbit(self, dt):
        if not self.c_orbit.isChecked():
            return
        from PySide6.QtGui import QVector3D
        if self._yaw0 is None:
            self._yaw0 = math.radians(225.0)
        self._yaw0 += dt * math.radians(9.0)            # a turn in 40 s
        frac = self.day / self.tl.days if self.tl.days else 1.0
        el = math.radians(38.0 - 14.0 * frac)            # from high over the footings down to eye level
        cx, cy, cz = self.c
        cz = cz * (0.35 + 0.65 * frac)
        r = self.R
        eye = QVector3D(cx + r * math.cos(el) * math.cos(self._yaw0), cy + r * math.cos(el) * math.sin(self._yaw0),
                        cz + r * math.sin(el))
        self.vp.camera.perspective = True
        self.vp.camera.place(eye, QVector3D(cx, cy, cz))
        self.vp.update()

    # -- end --------------------------------------------------------------------------------------
    def close_player(self):
        from core.history import _dirty_group_chunks
        self.pause()
        for _key, (g, _h, _m) in list(self._saved.items()):
            self._set(g, restore=True)
        sc = self.vp.scene
        _dirty_group_chunks(sc)
        sc.version += 1
        tgt, dist, yaw, pitch, persp = self._saved_cam
        cam = self.vp.camera
        cam.target, cam.distance, cam.yaw, cam.pitch, cam.perspective = tgt, dist, yaw, pitch, persp
        n = getattr(self.vp, "notify_scene_changed", None)
        if callable(n):
            n()
        self.vp.update()
        if getattr(self.vp, "_player4d", None) is self:
            self.vp._player4d = None
        self.deleteLater()


def bounds_of(g):
    """(xmin, ymin, zmin, xmax, ymax, zmax) of a group in the world, None when empty."""
    from core.group import world_mesh
    try:
        m = world_mesh(g)
    except Exception:
        m = getattr(g, "mesh", None)
    xs, ys, zs = [], [], []
    for f in getattr(m, "faces", None) or ():
        for v in f.vertices:
            q = getattr(v, "position", v)
            xs.append(q.x())
            ys.append(q.y())
            zs.append(q.z())
    if not xs:
        return None
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def cost_text(tl, day: float) -> str:
    """5D (owner 20 Dec «เพิ่มปุ่ม 5D»): the money of the plan on ``day`` — paid to date, this week's, still to
    pay, and the work whose money is being spent now with its own value (the priced BOQ through the CPM plan)."""
    pc = tl.progress(day)
    paid = tl.value * pc / 100.0
    wk = max(int(getattr(tl, "week", 6) or 6), 1)
    before = tl.value * tl.progress(max(day - wk, 0.0)) / 100.0
    lines = [f"💰 จ่ายแล้ว {paid:,.0f} บาท ({pc:.1f} %) · สัปดาห์นี้ {paid - before:,.0f} บาท · "
             f"คงเหลือ {tl.value - paid:,.0f} บาท จากงบ {tl.value:,.0f} บาท"]
    plan = getattr(tl, "plan", None)
    now = [t_ for t_ in (getattr(plan, "tasks", None) or []) if t_.days and t_.es - 1e-9 <= day < t_.ef]
    if now:
        lines.append("🧾 กำลังจ่าย: " + " · ".join(f"{t_.name} {t_.value:,.0f} บาท" for t_ in now[:3]))
    return "\n".join(lines)


def timeline_for(scene, data, mode: str = "plan"):
    """The 4D timeline of the building groups in ``scene`` on the plan of ``data``'s priced BOQ —
    or, ``mode="sequence"``, in the strict build order from the piles to the roof, one step at a time."""
    from core import wanic_building as B
    from core import wanic_schedule as SC
    items = []
    for g in B.generated(scene):
        rec = (g.ext or {}).get(B.EXT_KEY) or {}
        b = bounds_of(g)
        if b is None:
            continue
        items.append((g, rec.get("part", ""), rec.get("kind", ""), rec.get("mark", ""), b))
    plan = None
    sv = (data or {}).get("schedule") or {}
    if mode == "sequence":
        tl = F4.sequence(items, int(sv.get("week", 6)))
        for p, it in zip(tl.pieces, items):
            p.bounds = it[4]
        return tl
    try:
        from core import wanic_quantities as Q
        res = Q.priced(data)
        plan = SC.plan(res, data, float(sv.get("wage", 400)), int(sv.get("week", 6)), sv.get("crews") or None)
        if not plan.days:
            plan = None
    except Exception:
        plan = None
    tl = F4.build(items, plan, int(sv.get("week", 6)))
    for p, it in zip(tl.pieces, items):
        p.bounds = it[4]
    return tl


def open_player(viewport, data, mode: str = "plan"):
    """Open (or reopen) the 4D panel on ``viewport`` for the building ``data`` (``mode``: "plan" — on
    the CPM plan; "cost" — the same plan with its money, 5D; "sequence" — step by step from the piles to
    the roof)."""
    old = getattr(viewport, "_player4d", None)
    if old is not None:
        try:
            old.close_player()
        except RuntimeError:
            pass
    tl = timeline_for(viewport.scene, data, "plan" if mode == "cost" else mode)
    tl.mode = mode
    start = str(((data or {}).get("schedule") or {}).get("start") or "")
    pl = Player4D(viewport, tl, start)
    viewport._player4d = pl
    pl.play()
    return pl
