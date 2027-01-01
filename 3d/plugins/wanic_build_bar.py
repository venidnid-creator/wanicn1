# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แถบเครื่องมือ «WANIC สร้างทีละส่วน» (owner, 20 Dec, ข้อ 61: «สร้างเอ็กเทนชั่นเสริมด้วยภาษาไพทอน … มีไอคอน
ตั้งแต่ กริด เสาเข็ม ถึง หลังคา ให้ผู้ใช้เลือกสร้างได้ตามความชอบ» — «ปรับให้ผู้ใช้ใช้งานได้ง่ายกว่านี้»).

One icon per part of the building, in the order it is built — grid, piles, footings, stumps and ground beams,
columns, beams, slabs, stairs, walls, doors and windows, the roof frame, the roof — then the bars, the formwork,
everything, and the BOQ. A click on a part puts it in the model (the building is designed and built the first
time, the parts not chosen yet stay hidden); a second click takes it out again. Nothing is deleted: the parts
are shown and hidden (undoable), so the calculation book, the drawings and the BOQ stay those of the whole
building. The work is the building panel's (plugins/wanic_building.py); this is only a quicker way in."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QMessageBox, QToolBar

TITLE = "WANIC สร้างทีละส่วน"
OBJECT_NAME = "wanic_build_bar"

ROOF_FRAME = ("wallplate", "tiebeam", "rbeam", "post", "strut", "brace", "rafter", "hip", "valley", "ridge",
              "purlin", "fishplate", "postcap", "headplate")
ROOF_SKIN = ("tiles", "cap", "skin", "fascia", "soffit", "soffit_frame", "soffit_fix", "soffit_vent", "eave_gutter",
             "downspout", "downspout_hanger", "gutter", "gable", "gable_board", "infill", "sheet", "canopy", "barge")
#: (owner 25 Dec «ให้มีฝ้า และ จุดอื่น ๆ ด้วยครับ จะได้ดูง่ายขึ้น») — the rest of the house, by trade
CEILING = ("ceiling", "ceiling_frame", "coffer", "led_cove", "cornice")
ELECTRIC = ("light", "light_out", "outlet", "panel", "conduit", "meter", "ground_rod", "fan")
PLUMBING = ("pipe_supply", "pipe_drain", "drain_pipe", "manhole", "septic", "grease", "tap", "fixture",
            "drain_ring")
AIRCON = ("ac", "ac_out", "ac_bracket")
SITE = ("grass", "walkway", "carport", "sign", "fence", "gate", "pool", "pool_equip")

#: (key, label, tip, view kinds) in the order the building goes up; kinds None: an action of its own
STEPS = [
    ("grid", "กริด", "เส้นกริดเสา (แกน A B C … / 1 2 3 …)", ("grid",)),
    ("pile", "เสาเข็ม", "เสาเข็มใต้ฐานราก ตามการคำนวณ", ("pile",)),
    ("footing", "ฐานราก", "ฐานรากทุกตำแหน่ง", ("footing",)),
    ("stump", "ตอม่อ/คานคอดิน", "ตอม่อและคานคอดิน", ("stump", "ground_beam")),
    ("column", "เสา", "เสาทุกชั้น", ("column", "stair_post")),
    ("beam", "คาน", "คานทุกชั้น คานทับหลัง เอ็นรัด", ("beam", "band", "stair_beam")),
    ("slab", "พื้น", "พื้นทุกชั้น ปูนทรายปรับระดับ กระเบื้องพื้น", ("slab", "screed", "floor_tile")),
    ("stair", "บันได", "บันได ราวบันได บันไดขึ้นหน้าบ้าน",
     ("stair", "stair_rail", "stair_finish", "porch_step", "porch_rail", "fire_stair")),
    ("wall", "ผนัง", "ผนัง ฉาบปูน กระเบื้องผนัง", ("wall", "plaster", "plinth", "wall_tile", "trim")),
    ("opening", "ประตู-หน้าต่าง", "ประตู หน้าต่าง ทุกชุด", ("opening", "door", "window")),
    ("roof_frame", "โครงหลังคา", "อะเส ขื่อ ดั้ง จันทัน แป ค้ำยัน", ROOF_FRAME),
    ("roof", "หลังคา", "วัสดุมุง ครอบ เชิงชาย ฝ้าชายคา รางน้ำ", ROOF_SKIN),
    ("ceiling", "ฝ้า", "ฝ้าเพดานทุกห้อง โครงคร่าวฝ้า ฝ้าหลุม ไฟซ่อนฝ้า", CEILING),
    ("electric", "ไฟฟ้า", "ดวงโคม สวิตช์ เต้ารับ ตู้ไฟ ท่อร้อยสาย มิเตอร์ หลักดิน พัดลม", ELECTRIC),
    ("plumbing", "ประปา-สุขาภิบาล", "ท่อประปา ท่อระบายน้ำ บ่อพัก ถังบำบัด ถังดักไขมัน ก๊อกน้ำ สุขภัณฑ์", PLUMBING),
    ("aircon", "แอร์", "เครื่องปรับอากาศ คอยล์เย็น คอยล์ร้อน ขาแขวน", AIRCON),
    ("site", "งานภายนอก", "สนามหญ้า ทางเดิน โรงจอดรถ รั้ว สระว่ายน้ำ ป้าย", SITE),
    # (owner 29 Dec «เพิ่มปุ่มสร้าง ค่ายมวย กับ สนามฟุตบอล»): the two buildings of their own, one click in
    ("boxing", "ค่ายมวย", "สร้างค่ายมวย 3 ขนาด (เล็ก กลาง ใหญ่) โครงข้อแข็งเหล็กหรือโครงถักโค้ง พร้อมเวทีมวย กระสอบทราย "
     "ห้องน้ำ — คำนวณ แบบ และ BOQ แยกอาคาร", None),
    ("football", "สนามฟุตบอล", "สร้างสนามฟุตบอล 11 คน ขนาดตามกติกา IFAB (105 × 68 ม.) พร้อมโดมโครงถักโค้งคลุมสนาม — "
     "เปลี่ยนเป็นฟุตซอล บาสเกตบอล วอลเลย์บอล แบดมินตัน หรือลานอเนกประสงค์ได้ในหน้าต่าง · คำนวณและ BOQ แยกอาคาร", None),
    None,
    ("rebar", "เหล็กเสริม", "แสดงเหล็กเสริมในคอนกรีต (ตามรายการคำนวณ)", None),
    ("formwork", "ไม้แบบ", "แสดงไม้แบบ", None),
    ("hide_sel", "ซ่อน/แสดง", "คลิกเลือกวัสดุในโมเดลแล้วกด: ซ่อน · กดอีกครั้ง (ไม่ได้เลือก): แสดงกลับคืน", None),
    ("all", "ทั้งหมด", "สร้าง/แสดงทุกส่วนของอาคาร", None),
    ("boq", "BOQ", "ปริมาณงานและราคา (ปร.4 / ปร.5)", None),
]
_KINDS = {k: kinds for k, _l, _t, kinds in (s for s in STEPS if s) if kinds}
#: the parts «สร้างเอง ทีละส่วน» builds by hand (plugins.wanic_selfbuild_panel)
SELF_PARTS = ("grid", "pile", "footing", "stump", "column", "beam", "slab", "stair", "wall", "opening",
              "roof_frame", "roof")


# -- the icons: drawn, so they follow the size and the theme --------------------------------------------------
def _icon(key: str, px: int = 32) -> QIcon:
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(px / 32.0, px / 32.0)
    from PySide6.QtWidgets import QApplication
    ink = QApplication.palette().windowText().color()         # the outlines in the theme's ink (dark or light)
    grey, conc, dark = QColor("#8A9199"), QColor("#B9BEC4"), ink
    wood, red, roof = QColor("#B7793F"), QColor("#C0392B"), QColor("#B5523B")
    pen = QPen(dark, 1.4)
    p.setPen(pen)

    def rect(x, y, w, h, c):
        p.setBrush(c)
        p.drawRect(QRectF(x, y, w, h))
    if key == "grid":
        p.setPen(QPen(grey, 1.2, Qt.DashLine))
        for x in (9, 16, 23):
            p.drawLine(QPointF(x, 8), QPointF(x, 28))
        for y in (13, 20, 27):
            p.drawLine(QPointF(4, y), QPointF(29, y))
        p.setPen(QPen(dark, 1.2))
        p.setBrush(QColor("#FFFFFF"))
        for x in (9, 16, 23):
            p.drawEllipse(QPointF(x, 5), 3.2, 3.2)
    elif key == "pile":
        for x in (8, 19):
            path = QPainterPath(QPointF(x, 3))
            path.lineTo(x + 5, 3)
            path.lineTo(x + 5, 25)
            path.lineTo(x + 2.5, 30)
            path.lineTo(x, 25)
            path.closeSubpath()
            p.setBrush(conc)
            p.drawPath(path)
    elif key == "footing":
        rect(3, 20, 26, 8, conc)
        rect(13, 6, 6, 14, conc)
        p.setPen(QPen(grey, 1))
        p.drawLine(QPointF(2, 29.5), QPointF(30, 29.5))
    elif key == "stump":
        rect(2, 16, 28, 6, conc)
        rect(5, 22, 5, 8, conc)
        rect(22, 22, 5, 8, conc)
        p.setPen(QPen(QColor("#3E7D3A"), 1.4))
        p.drawLine(QPointF(1, 25), QPointF(31, 25))
    elif key == "column":
        rect(12, 3, 8, 26, conc)
        p.setPen(QPen(red, 1))
        for y in (8, 13, 18, 23):
            p.drawLine(QPointF(12.5, y), QPointF(19.5, y))
    elif key == "beam":
        rect(2, 10, 28, 9, conc)
        rect(3, 19, 5, 10, conc)
        rect(24, 19, 5, 10, conc)
    elif key == "slab":
        path = QPainterPath(QPointF(2, 20))
        path.lineTo(11, 11)
        path.lineTo(30, 11)
        path.lineTo(21, 20)
        path.closeSubpath()
        p.setBrush(conc)
        p.drawPath(path)
        rect(2, 20, 19, 4, QColor("#9DA3AA"))
    elif key == "stair":
        path = QPainterPath(QPointF(3, 29))
        for i in range(5):
            path.lineTo(3 + i * 5.5, 29 - (i + 1) * 5)
            path.lineTo(3 + (i + 1) * 5.5, 29 - (i + 1) * 5)
        path.lineTo(30.5, 29)
        path.closeSubpath()
        p.setBrush(conc)
        p.drawPath(path)
    elif key == "wall":
        brick = QColor("#C8734E")
        for r in range(5):
            off = 0 if r % 2 == 0 else -4.5
            for c in range(4):
                rect(2 + off + c * 9, 4 + r * 5, 9, 5, brick)
    elif key == "opening":
        rect(9, 3, 14, 26, QColor("#D8A066"))
        p.setBrush(QColor("#BFE3F2"))
        p.drawRect(QRectF(12, 6, 8, 7))
        p.setBrush(dark)
        p.drawEllipse(QPointF(20, 18), 1.2, 1.2)
    elif key == "roof_frame":
        p.setPen(QPen(wood, 2.2))
        p.drawLine(QPointF(2, 25), QPointF(16, 6))
        p.drawLine(QPointF(16, 6), QPointF(30, 25))
        p.drawLine(QPointF(2, 25), QPointF(30, 25))
        p.drawLine(QPointF(16, 6), QPointF(16, 25))
        p.drawLine(QPointF(9, 15.5), QPointF(16, 25))
        p.drawLine(QPointF(23, 15.5), QPointF(16, 25))
    elif key == "roof":
        path = QPainterPath(QPointF(1, 22))
        path.lineTo(16, 5)
        path.lineTo(31, 22)
        path.closeSubpath()
        p.setBrush(roof)
        p.drawPath(path)
        rect(6, 22, 20, 7, QColor("#EFE6D8"))
    elif key == "ceiling":
        rect(2, 6, 28, 5, QColor("#F4F4F2"))
        p.setPen(QPen(grey, 1))
        for x in (8, 16, 24):
            p.drawLine(QPointF(x, 2), QPointF(x, 6))
        p.setPen(QPen(QColor("#F1C40F"), 1.6))
        p.setBrush(QColor("#FFF3B0"))
        p.drawEllipse(QPointF(16, 15), 3, 3)
        p.setPen(QPen(grey, 1, Qt.DashLine))
        p.drawLine(QPointF(4, 29), QPointF(28, 29))
    elif key == "electric":
        path = QPainterPath(QPointF(18, 2))
        path.lineTo(7, 18)
        path.lineTo(15, 18)
        path.lineTo(12, 30)
        path.lineTo(25, 12)
        path.lineTo(17, 12)
        path.closeSubpath()
        p.setBrush(QColor("#F1C40F"))
        p.drawPath(path)
    elif key == "plumbing":
        p.setPen(QPen(QColor("#2E86C1"), 3))
        p.drawLine(QPointF(4, 10), QPointF(20, 10))
        p.drawLine(QPointF(20, 10), QPointF(20, 18))
        p.setPen(pen)
        p.setBrush(QColor("#5DADE2"))
        path = QPainterPath(QPointF(20, 20))
        path.quadTo(26, 28, 20, 29)
        path.quadTo(14, 28, 20, 20)
        p.drawPath(path)
    elif key == "aircon":
        rect(3, 7, 26, 12, QColor("#FFFFFF"))
        p.setPen(QPen(grey, 1))
        p.drawLine(QPointF(6, 15), QPointF(26, 15))
        p.setPen(QPen(QColor("#5DADE2"), 1.4))
        for x in (10, 16, 22):
            p.drawLine(QPointF(x, 21), QPointF(x - 2, 28))
    elif key == "site":
        p.setBrush(QColor("#6AB04C"))
        p.drawRect(QRectF(1, 22, 30, 8))
        p.setBrush(QColor("#2E8B57"))
        p.drawEllipse(QPointF(9, 13), 6, 7)
        p.setBrush(QColor("#8B5A2B"))
        p.drawRect(QRectF(8, 19, 2, 4))
        rect(18, 14, 11, 8, QColor("#F2EEE6"))
    elif key == "boxing":                                         # a ring: corner posts, three ropes, a glove
        rect(3, 22, 26, 5, QColor("#2E86C1"))
        p.setPen(QPen(dark, 1.6))
        for x in (4, 28):
            p.drawLine(QPointF(x, 22), QPointF(x, 8))
        p.setPen(QPen(red, 1.4))
        for y in (11, 15, 19):
            p.drawLine(QPointF(4, y), QPointF(28, y))
        p.setPen(pen)
        p.setBrush(red)
        p.drawEllipse(QPointF(16, 9), 5, 5)
        rect(13, 13, 6, 3, QColor("#F2EEE6"))
    elif key == "football":                                       # the pitch: halfway line, centre circle, goals
        p.setBrush(QColor("#3C9D4A"))
        p.drawRect(QRectF(2, 7, 28, 19))
        p.setPen(QPen(QColor("#FFFFFF"), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(16, 7), QPointF(16, 26))
        p.drawEllipse(QPointF(16, 16.5), 4, 4)
        p.drawRect(QRectF(2, 12, 5, 9))
        p.drawRect(QRectF(25, 12, 5, 9))
        p.setPen(pen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(24, 26), 3.5, 3.5)
    elif key == "hide_sel":
        p.setBrush(QColor("#FFFFFF"))
        path = QPainterPath(QPointF(2, 16))
        path.quadTo(16, 2, 30, 16)
        path.quadTo(16, 30, 2, 16)
        p.drawPath(path)
        p.setBrush(dark)
        p.drawEllipse(QPointF(16, 16), 4, 4)
        p.setPen(QPen(red, 2.2))
        p.drawLine(QPointF(5, 27), QPointF(27, 5))
    elif key == "rebar":
        p.setPen(QPen(red, 2))
        for x in (8, 14, 18, 24):
            p.drawLine(QPointF(x, 3), QPointF(x, 29))
        p.setPen(QPen(QColor("#E67E22"), 1.4))
        for y in (7, 13, 19, 25):
            p.drawRect(QRectF(6, y, 20, 2.5))
    elif key == "formwork":
        for i, c in enumerate(("#D9A55B", "#C89148", "#D9A55B", "#C89148")):
            rect(4 + i * 6.2, 4, 6, 24, QColor(c))
        p.setPen(QPen(dark, 1.6))
        p.drawLine(QPointF(2, 10), QPointF(30, 10))
        p.drawLine(QPointF(2, 22), QPointF(30, 22))
    elif key == "all":
        path = QPainterPath(QPointF(3, 15))
        path.lineTo(16, 4)
        path.lineTo(29, 15)
        path.closeSubpath()
        p.setBrush(roof)
        p.drawPath(path)
        rect(6, 15, 20, 14, QColor("#F2EEE6"))
        rect(13, 20, 6, 9, QColor("#D8A066"))
    elif key == "boq":
        rect(6, 3, 20, 26, QColor("#FFFFFF"))
        p.setPen(QPen(grey, 1.2))
        for y in (9, 14, 19, 24):
            p.drawLine(QPointF(9, y), QPointF(23, y))
        p.setPen(QPen(QColor("#2E7D4F"), 1.6))
        p.drawText(QRectF(6, 3, 20, 8), Qt.AlignCenter, "฿")
    p.end()
    return QIcon(pm)


class BuildBar:
    """The toolbar and what its icons do. ``app``: the extension API (window, scene, viewport)."""

    def __init__(self, app):
        self.app = app
        self.actions: dict = {}
        self.bar = None

    # ---- the building panel --------------------------------------------------------------------------------
    def panel(self):
        return getattr(getattr(self.app, "window", None), "_wanic_building", None)

    def _groups(self):
        from core import wanic_building as B
        return B.generated(self.app.scene, B.VIEW_PARTS)

    def _kind_of(self):
        from core import wanic_building as B
        pn = self.panel()
        E = B.elements(pn.data())
        H, lift, _n = E["H"], B.floor_lift(E["settings"]), E["n"]
        return lambda g: B.view_key(g, H, lift)[0]

    def _has_rooms(self) -> bool:
        pn = self.panel()
        try:
            return any(f.get("rooms") for f in pn.data().get("floors", []))
        except Exception:                                  # noqa: BLE001 - no building panel
            return False

    def open_selfbuild(self, part: str) -> bool:
        show = getattr(getattr(self.app, "window", None), "_wanic_selfbuild_show", None)
        if callable(show):
            show(part)
            return True
        return False

    def _from_selfbuild(self) -> bool:
        """Pieces built with «สร้างเอง ทีละส่วน» shown in the model (and a grid among them)."""
        from core import wanic_selfbuild as S
        return bool(S.grids(self.app.scene)) and any(
            (getattr(g, "ext", None) or {}).get(S.EXT) and not getattr(g, "hidden", False)
            for g in getattr(self.app.scene, "groups", []) or [])

    def _selfbuild_calc(self) -> bool:
        sb = getattr(getattr(self.app, "window", None), "_wanic_selfbuild", None)
        if sb is None:
            return False
        out = sb.calc_structure() or {}
        self._refresh()
        return bool(out.get("rebuilt")) and bool(self._designed())

    def _designed(self):
        """The building panel's own pieces (the self-built ones carry the same tag, and no bars)."""
        from core import wanic_selfbuild as S
        return [g for g in self._groups() if not (getattr(g, "ext", None) or {}).get(S.EXT)]

    def _ensure_built(self, keep) -> bool:
        """The whole building designed and built when nothing is yet — every part but ``keep`` hidden then."""
        if self._groups():
            return True
        pn = self.panel()
        d = pn.data()
        if not any(f.get("rooms") for f in d.get("floors", [])):
            QMessageBox.information(pn, TITLE, "ยังไม่มีห้องในผัง — วางห้องในแผง «WANIC ออกแบบอาคาร» ก่อน "
                                               "หรือเลือกแบบบ้านตัวอย่าง แล้วกดไอคอนอีกครั้ง")
            return False
        pn.build(("structure", "roof"))
        if not self._groups():
            return False
        kind = self._kind_of()
        want = set(keep)
        hide = [g for g in self._groups() if kind(g) not in want and not getattr(g, "hidden", False)]
        if hide:
            from core.history import HideCommand
            self.app.viewport.history.execute(HideCommand(hide, hidden=True))
        for key, act in self.actions.items():
            kinds = _KINDS.get(key)
            if kinds is not None:
                act.blockSignals(True)
                act.setChecked(bool(set(kinds) & want))
                act.blockSignals(False)
        self._refresh()
        return True

    def _refresh(self):
        vp = self.app.viewport
        self.app.scene.version += 1
        n = getattr(vp, "notify_scene_changed", None)
        if callable(n):
            n()
        vp.update()

    # ---- the icons -------------------------------------------------------------------------------------------
    def toggle(self, key: str, on: bool) -> int:
        """Put a part in the model (``on``) or take it out; returns how many pieces changed."""
        from core.history import HideCommand
        pn = self.panel()
        if pn is None:
            if on and key in SELF_PARTS:
                self.open_selfbuild(key)
            return 0
        kinds = set(_KINDS[key])
        if on and not self._groups() and key in SELF_PARTS and not self._has_rooms():
            # (owner 30 Dec «คลิก เลือก วาง ให้มีทุกวัสดุ … ให้ผู้ใช้ได้หัดสร้างเอง»): no building designed yet —
            # the part's page of «สร้างเอง ทีละส่วน» opens, to pick, size and place it by hand
            act = self.actions.get(key)
            if act is not None:
                act.blockSignals(True)
                act.setChecked(False)
                act.blockSignals(False)
            self.open_selfbuild(key)
            return 0
        if on and not self._groups():
            return 1 if self._ensure_built(kinds) else 0
        kind = self._kind_of()
        gs = [g for g in self._groups() if kind(g) in kinds and bool(getattr(g, "hidden", False)) == on]
        if gs:
            self.app.viewport.history.execute(HideCommand(gs, hidden=not on))
            self._refresh()
        f = getattr(self.app.viewport, "flash_status", None)
        label = next(s[1] for s in STEPS if s and s[0] == key)
        if callable(f):
            f(f"{'สร้าง/แสดง' if on else 'ซ่อน'}{label} {len(gs)} ชิ้น")
        return len(gs)

    def run(self, key: str) -> None:
        pn = self.panel()
        if pn is None:
            return
        if key in ("rebar", "formwork") and not self._designed() and self._from_selfbuild():
            # owner 1 Jan «เหล็กเสริมไม่แสดง»: pieces built one by one carry no bars until calculated — the set goes
            # through the calculation (sizes to pass, the model built again from it), then the bars are shown
            if not self._selfbuild_calc():
                return
            btn = pn.rebar_btn if key == "rebar" else pn.form_btn
            btn.setChecked(True)
            return
        if key == "rebar":
            if self._ensure_built(()):
                pn.rebar_btn.setChecked(not pn.rebar_btn.isChecked())
        elif key == "formwork":
            if self._ensure_built(()):
                pn.form_btn.setChecked(not pn.form_btn.isChecked())
        elif key == "all":
            if not self._groups():
                pn.build(("structure", "roof"))
            pn.show_everything()
            for k, act in self.actions.items():
                if k in _KINDS:
                    act.blockSignals(True)
                    act.setChecked(True)
                    act.blockSignals(False)
        elif key == "boq":
            pn.open_boq()
        elif key in ("boxing", "football"):
            self.open_building(key)
        elif key == "hide_sel":
            self.hide_or_show()

    def open_building(self, key: str, run=True):
        """«ค่ายมวย» / «สนามฟุตบอล»: the window of that building, ticked on (and the football pitch chosen) — OK
        puts it in the job (calc, drawings, BOQ of its own) and builds it in the model at once — with or without a
        house. Returns the window (``run`` False: not shown)."""
        from plugins.wanic_building import BoxingDialog, DomeDialog
        pn = self.panel()
        dlg = BoxingDialog(pn) if key == "boxing" else DomeDialog(pn)
        dlg.on.setChecked(True)
        if key == "football":
            i = dlg.court.findData("football")
            if i >= 0:
                dlg.court.setCurrentIndex(i)
        if run and dlg.exec() and pn is not None:
            pn.build(("structure", "roof"))              # OK: the camp / the pitch is in the model at once
            pn.look("iso")                               # the 3-D view, the whole job in sight
        return dlg

    def hide_or_show(self) -> int:
        """(owner 25 Dec «กดเลือก วัสดุ และ กดปุ่มให้หาย กดอีกที่ให้ปรากฎ»): what is selected is hidden
        (not deleted, undoable); a press with nothing selected brings back what this button hid last.
        Returns how many pieces changed (− when shown again)."""
        from core.history import HideCommand
        scene, vp = self.app.scene, self.app.viewport
        sel = [e for e in list(getattr(scene, "selection", []) or [])
               if hasattr(e, "hidden") and not e.hidden]
        stack = self.__dict__.setdefault("_hidden_stack", [])
        f = getattr(vp, "flash_status", None)
        if sel:
            vp.history.execute(HideCommand(sel, True))
            stack.append(sel)
            scene.selection.clear()
            msg, n = f"ซ่อน {len(sel)} ชิ้น — กด «ซ่อน/แสดง» อีกครั้งเพื่อให้กลับมา", len(sel)
        else:
            back = []
            while stack and not back:
                back = [e for e in stack.pop() if getattr(e, "hidden", False)]
            if back:
                vp.history.execute(HideCommand(back, False))
            msg = f"แสดงกลับคืน {len(back)} ชิ้น" if back else "คลิกเลือกวัสดุในโมเดลก่อน แล้วกด «ซ่อน/แสดง»"
            n = -len(back)
        if hasattr(vp, "update"):
            vp.update()
        if callable(f):
            f(msg)
        return n

    def build(self):
        window = getattr(self.app, "window", None)
        if window is None or not hasattr(window, "addToolBar"):
            return None
        bar = QToolBar(TITLE, window)
        bar.setObjectName(OBJECT_NAME)
        bar.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)      # the names under the icons: easier to use
        from core.wanic_ui import safe
        for step in STEPS:
            if step is None:
                bar.addSeparator()
                continue
            key, label, tip, kinds = step
            act = QAction(_icon(key), label, bar)
            act.setToolTip(f"{label} — {tip}")
            act.setStatusTip(tip)
            if kinds is not None:
                act.setCheckable(True)
                act.toggled.connect(lambda on, k=key: safe(self.panel() or window, lambda: self.toggle(k, on)))
            else:
                act.triggered.connect(lambda _c=False, k=key: safe(self.panel() or window, lambda: self.run(k)))
            bar.addAction(act)
            self.actions[key] = act
        # a row of its own under the model (the top rows are full): every icon shows; the user can drag it
        window.addToolBar(Qt.BottomToolBarArea, bar)
        restore = getattr(self.app, "restore_toolbar_layout", None)
        if restore is not None:
            try:
                restore()
            except Exception:                                    # noqa: BLE001 - the default place then
                pass
        self.bar = bar
        return bar


def setup(app) -> None:
    bb = BuildBar(app)
    bar = bb.build()
    if bar is None:
        return
    app.window._wanic_build_bar = bb

    def show():
        bar.show()
        bar.raise_()
    app.add_menu_action("WANIC แถบสร้างทีละส่วน (กริด → หลังคา)", show,
                        tip="ไอคอนสร้างทีละส่วน ตั้งแต่กริด เสาเข็ม ฐานราก เสา คาน พื้น บันได ผนัง "
                            "ประตูหน้าต่าง โครงหลังคา ถึงหลังคา")
