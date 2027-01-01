"""WANIC «ขั้นตอนออกแบบโครงสร้าง คสล.» — the design screen of the owner's approved sample (31 Dec, «ทำหน้าตาโปรแกรมจริงให้
เหมือนภาพตัวอย่างนี้», the artifact «WANICNSURVEY 2027 — ตัวอย่างหน้าจอเพื่ออนุมัติ», page 2):

* on the left, the design steps in building order, numbered 1–8 (grid → footings and piles → stubs → ground beams → slabs
  → columns and beams → roof frame → rebar / BOQ); a step picked opens its page of «สร้างเอง ทีละส่วน» on the right
  and selects its pieces in the model (the step's colour on screen);
* above them the roof styles as chips (จั่ว ปั้นหยา เพิงหมาแหงน มะนิลา ทรงไทย จั่วซ้อน ดาดฟ้า คสล.) with the pitch
  and the overhang — the building's own roof setting (wanic_building), else the self-built roof's type;
* below, «คุณสมบัติชิ้นส่วน»: the piece selected in the model, its sizes and bars, and «ตรวจเหล็กเสริม» — what the
  calculation book says of it (wanic_struct_summary.piece_report, the same figures as the book);
* ไทย / EN for this screen.

Nothing here designs on its own: every figure comes from the program's calculation, the building panel and the
self-build panel."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from core.wanic_ui import safe

TITLE = "ขั้นตอนออกแบบโครงสร้าง"

#: the steps: (Thai, English, the self-build page, what the step's pieces are — (ext part, kind) pairs)
STEPS = (
    ("กริดและเส้นแกน", "Grid and axes", "grid", (("structure", "grid"),)),
    ("ฐานราก + เสาเข็ม", "Footings + piles", "footing", (("structure", "footing"), ("structure", "pile"))),
    ("ตอม่อ", "Stub columns", "stump", (("structure", "stump"),)),
    ("คานคอดิน", "Ground beams", "stump", (("structure", "ground_beam"),)),
    ("พื้น คสล.", "RC slabs", "slab", (("structure", "slab"),)),
    ("เสาและคานชั้นบน", "Columns and beams", "column", (("structure", "column"), ("structure", "beam"))),
    ("โครงหลังคา", "Roof frame", "roof_frame", (("roof", None),)),
    ("เหล็กเสริม / BOQ", "Rebar / BOQ", None, (("rebar", None),)),
)

#: the roof chips: (key of the building's roofs, Thai, English, the self-build roof type)
ROOFS = (("gable", "จั่ว", "Gable", "gable"), ("hip", "ปั้นหยา", "Hip", "hip"), ("shed", "เพิงหมาแหงน", "Shed", "shed"),
         ("manila", "มะนิลา", "Manila", "gable"), ("thai", "ทรงไทย", "Thai", "gable"),
         ("double", "จั่วซ้อน", "Double gable", "gable"), ("flat", "ดาดฟ้า คสล.", "RC flat", "flat"))

TEXT = {
    "th": {"title": "ออกแบบโครงสร้าง คสล.", "other": "EN", "steps": "ขั้นตอนการออกแบบ", "roof": "ทรงหลังคา",
           "pitch": "ความชัน", "overhang": "ชายคายื่น", "m": "ม.", "props": "คุณสมบัติชิ้นส่วน",
           "none": "คลิกชิ้นส่วนในโมเดล (เสา คาน พื้น ฐานราก หลังคา) เพื่อดูขนาด เหล็กเสริม และผลตรวจ",
           "check": "ตรวจเหล็กเสริม", "same": "เลือกทุกตัวชนิดนี้", "book": "ผลคำนวณเต็ม",
           "nocalc": "ชิ้นนี้ยังไม่มีผลคำนวณ — สร้างแบบในแผง «ออกแบบอาคาร» หรือกด «🧮 คำนวณโครงสร้าง» ในแผงสร้างเอง",
           "ref": "ตัวคำนวณของโปรแกรม: มาตรฐาน วสท. / มยผ. 1101–1106 · กฎกระทรวง พ.ศ. 2566 — ตัวเลขเดียวกับรายการคำนวณ",
           "picked": "ขั้นที่ {n}: {name} — เลือกชิ้นส่วน {k} ชิ้นในโมเดล", "boq": "เปิดตาราง BOQ"},
    "en": {"title": "RC structure design", "other": "ไทย", "steps": "Design steps", "roof": "Roof style",
           "pitch": "Pitch", "overhang": "Overhang", "m": "m", "props": "Member properties",
           "none": "Click a member in the model (column, beam, slab, footing, roof) to see its size, rebar and check",
           "check": "Rebar check", "same": "Select all of this type", "book": "Full calculation",
           "nocalc": "No calculation for this member yet — design it in «ออกแบบอาคาร» or press «🧮 คำนวณโครงสร้าง»",
           "ref": "The program's calculation: EIT / DPT 1101–1106 standards · Ministerial Regulation 2023 — "
                  "the same figures as the calculation book",
           "picked": "Step {n}: {name} — {k} members selected in the model", "boq": "Open the BOQ table"},
}


#: the picked step and roof stand out as in the sample: the accent (the window's highlight colour, which follows
#: the start screen's theme) as a frame, the text bold
STEP_STYLE = ("QPushButton { text-align: left; padding-left: 10px; border-radius: 8px; border: 1px solid transparent; }"
              " QPushButton:checked { border: 2px solid palette(highlight); font-weight: 700; }")
CHIP_STYLE = ("QToolButton { border-radius: 14px; padding: 2px 8px; border: 1px solid palette(mid); }"
              " QToolButton:checked { background: palette(highlight); color: palette(highlighted-text);"
              " border: 1px solid palette(highlight); font-weight: 700; }")


def step_kinds(i: int) -> tuple:
    return STEPS[i][3]


def pieces_of_step(scene, i: int) -> list:
    """The groups of the model a step stands for: the building's generated pieces of its kinds, and the pieces built
    by hand with the self-build panel (its page's part)."""
    from core import wanic_building as B
    out = []
    want = step_kinds(i)
    page = STEPS[i][2]
    for g in getattr(scene, "groups", []) or []:
        if getattr(g, "hidden", False):
            continue
        ext = getattr(g, "ext", None) or {}
        t = ext.get(B.EXT_KEY) or {}
        part, kind = t.get("part"), t.get("kind")
        hit = False
        for p_, k_ in want:
            if part == p_ and (k_ is None or kind == k_ or (k_ == "ground_beam" and kind == "beam"
                                                              and str(t.get("mark", "")).upper().startswith("GB"))):
                hit = True
        if kind == "beam" and str(t.get("mark", "")).upper().startswith("GB") and ("structure", "beam") in want:
            hit = False                                   # a ground beam is step 4, not step 6
        if i == 1 and ext.get("wanic_rebar_tool"):          # a footing (and its piles) from the «เหล็กฐาน» tab
            hit = True
        sb = ext.get("wanic_selfbuild") or {}
        if sb and page and (sb.get("part") == page or (i == 1 and sb.get("part") == "pile")
                            or (i == 5 and sb.get("part") == "beam") or (i == 3 and sb.get("part") == "stump"
                                                                          and sb.get("type") in ("gb", "gb_out"))
                            or (i == 2 and sb.get("part") == "stump" and sb.get("type") == "stump")
                            or (i == 6 and sb.get("part") in ("roof", "roof_frame"))):
            hit = True
            if i == 2 and sb.get("type") in ("gb", "gb_out"):
                hit = False
            if i == 3 and sb.get("part") == "stump" and sb.get("type") == "stump":
                hit = False                               # a stump is step 3, not the ground beams' step 4
        if hit:
            out.append(g)
    return out


class StepsPanel(QWidget):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.lang = "th"
        self.step = 0
        self._sel_key = None
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        top = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet("font-size: 15px; font-weight: 700")
        top.addWidget(self.title, 1)
        self.lang_btn = QPushButton()
        self.lang_btn.setMinimumHeight(30)
        self.lang_btn.clicked.connect(lambda _=False: safe(self, self.flip_lang))
        top.addWidget(self.lang_btn)
        v.addLayout(top)
        # the roof chips
        self.roof_lab = QLabel()
        self.roof_lab.setStyleSheet("font-weight: 600")
        v.addWidget(self.roof_lab)
        rg = QGridLayout()
        rg.setSpacing(4)
        self.roof_btns = []
        for i, (key, th, en, _sb) in enumerate(ROOFS):
            b = QToolButton()
            b.setCheckable(True)
            b.setAutoRaise(False)
            b.setMinimumHeight(30)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.setStyleSheet(CHIP_STYLE)
            b.clicked.connect(lambda _=False, k=key: safe(self, lambda: self.pick_roof(k)))
            self.roof_btns.append((key, b))
            rg.addWidget(b, i // 4, i % 4)
        v.addLayout(rg)
        self.pitch_lab = QLabel()
        v.addWidget(self.pitch_lab)
        # the steps
        self.steps_lab = QLabel()
        self.steps_lab.setStyleSheet("font-weight: 600; margin-top: 6px")
        v.addWidget(self.steps_lab)
        self.step_btns = []
        for i in range(len(STEPS)):
            b = QPushButton()
            b.setCheckable(True)
            b.setMinimumHeight(38)
            b.setStyleSheet(STEP_STYLE)
            b.clicked.connect(lambda _=False, k=i: safe(self, lambda: self.pick_step(k)))
            self.step_btns.append(b)
            v.addWidget(b)
        # the selected member
        self.props_lab = QLabel()
        self.props_lab.setStyleSheet("font-weight: 600; margin-top: 6px")
        v.addWidget(self.props_lab)
        self.sel_name = QLabel()
        self.sel_name.setWordWrap(True)
        self.sel_name.setStyleSheet("font-size: 14px; font-weight: 700")
        v.addWidget(self.sel_name)
        self.sel_info = QPlainTextEdit()
        self.sel_info.setReadOnly(True)
        self.sel_info.setMinimumHeight(150)
        v.addWidget(self.sel_info, 1)
        row = QHBoxLayout()
        self.same_btn = QPushButton()
        self.same_btn.clicked.connect(lambda _=False: safe(self, self.select_same))
        row.addWidget(self.same_btn)
        self.book_btn = QPushButton()
        self.book_btn.clicked.connect(lambda _=False: safe(self, self.full_calc))
        row.addWidget(self.book_btn)
        v.addLayout(row)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.ref = QLabel()
        self.ref.setWordWrap(True)
        self.ref.setStyleSheet("font-size: 11px")
        v.addWidget(self.ref)
        self._timer = QTimer(self)
        self._timer.setInterval(700)
        self._timer.timeout.connect(lambda: safe(self, self.watch_selection))
        self._timer.start()
        self.retext()

    # ---- words ----------------------------------------------------------------------------------------------------
    def t(self, key):
        return TEXT[self.lang][key]

    def flip_lang(self):
        self.lang = "en" if self.lang == "th" else "th"
        self.retext()

    def retext(self):
        en = self.lang == "en"
        self.title.setText(self.t("title"))
        self.lang_btn.setText(self.t("other"))
        self.roof_lab.setText(self.t("roof"))
        for (key, b), (_k, th, eng, _sb) in zip(self.roof_btns, ROOFS):
            b.setText(eng if en else th)
        self.steps_lab.setText(self.t("steps"))
        for i, b in enumerate(self.step_btns):
            b.setText(f"{i + 1}   {STEPS[i][1] if en else STEPS[i][0]}")
            b.setChecked(i == self.step)
        self.props_lab.setText(self.t("props"))
        self.same_btn.setText(self.t("same"))
        self.book_btn.setText(self.t("book"))
        self.ref.setText(self.t("ref"))
        self.refresh_roof()
        self._sel_key = None
        self.watch_selection()

    # ---- the roof -------------------------------------------------------------------------------------------------
    def _building(self):
        return getattr(getattr(self.app, "window", None), "_wanic_building", None)

    def _has_rooms(self) -> bool:
        pn = self._building()
        try:
            return bool(pn is not None and any(f.get("rooms") for f in pn.data().get("floors") or []))
        except Exception:                                  # noqa: BLE001 - no building document
            return False

    def _raise_building(self):
        from PySide6.QtWidgets import QDockWidget
        w = self._building()
        while w is not None and not isinstance(w, QDockWidget):
            w = w.parentWidget()
        if w is not None:
            shown = getattr(self.app.window, "set_tray_shown", None)
            if callable(shown):
                shown(w, True)
            w.show()
            w.raise_()

    def current_roof(self) -> str:
        if self._has_rooms():
            s = self._building().data().get("settings") or {}
            return "flat" if s.get("roof_slab") else str(s.get("roof") or "")
        sb = getattr(getattr(self.app, "window", None), "_wanic_selfbuild", None)
        if sb is not None:
            from core import wanic_selfbuild as S
            sp = S.pieces(self.app.scene).get("roof")
            return {"flat": "flat"}.get((sp or {}).get("type"), (sp or {}).get("type") or "")
        return ""

    def refresh_roof(self):
        cur = self.current_roof()
        for key, b in self.roof_btns:
            b.setChecked(key == cur)
        pitch, ov = None, None
        if self._has_rooms():
            s = self._building().data().get("settings") or {}
            pitch, ov = s.get("pitch"), s.get("overhang")
        else:
            sb = getattr(getattr(self.app, "window", None), "_wanic_selfbuild", None)
            if sb is not None:
                pitch, ov = sb.d.get("pitch"), sb.d.get("overhang")
        if pitch is not None:
            self.pitch_lab.setText(f"{self.t('pitch')} {float(pitch):g}° · {self.t('overhang')} "
                                   f"{float(ov or 0):.2f} {self.t('m')}")
        else:
            self.pitch_lab.setText("")

    def pick_roof(self, key):
        """A roof chip: the designed building's roof type (its own rules — locks, pitch floors — then the roof built
        again); with no building, the roof page of «สร้างเอง ทีละส่วน» on that type."""
        if self._has_rooms():
            pn = self._building()
            c = getattr(pn, "roof", None)                    # the panel's own roof box: its rules (lock, pitch, nordic)
            i_ = c.findData(key) if c is not None else -1
            if i_ >= 0:
                if c.currentIndex() == i_:
                    pn._save_settings()
                else:
                    c.setCurrentIndex(i_)
            else:
                d = pn.data()
                s_ = d.setdefault("settings", {})
                old = s_.get("roof")
                from core import wanic_building as B
                s_["roof"] = key
                s_.update(B.roof_change_settings(old, s_))
                pn._write(d)
            pn.build(("structure", "roof"))
        else:
            show = getattr(getattr(self.app, "window", None), "_wanic_selfbuild_show", None)
            sb = getattr(getattr(self.app, "window", None), "_wanic_selfbuild", None)
            if show is not None and sb is not None:
                show("roof")
                sbt = dict((k_, s_) for k_, _t, _e, s_ in ROOFS)[key]
                for b in sb.types.buttons():
                    if b.property("key") == sbt:
                        b.setChecked(True)
        self.refresh_roof()

    # ---- the steps ------------------------------------------------------------------------------------------------
    def pick_step(self, i):
        self.step = i
        for k, b in enumerate(self.step_btns):
            b.setChecked(k == i)
        page = STEPS[i][2]
        show = getattr(getattr(self.app, "window", None), "_wanic_selfbuild_show", None)
        if i == len(STEPS) - 1:
            pn = self._building()
            if self._has_rooms() and pn is not None and not getattr(self, "_quiet", False):
                pn.open_boq()
            elif show is not None:
                show("grid")
                sb = self.app.window._wanic_selfbuild
                sb.refresh()                                # its BOQ table of the pieces built by hand
        elif self._has_rooms():
            self._raise_building()                          # a designed building: its own panel on the right
        elif show is not None and page:
            # owner 1 Jan «คานบนไม่มี»: a step of two parts goes on to its second once the first is built
            # (เสา → คาน, ฐานราก → เสาเข็ม), so the beams are not left out
            from core import wanic_selfbuild as S_
            built = {(getattr(g, "ext", None) or {}).get(S_.EXT, {}).get("part")
                     for g in getattr(self.app.scene, "groups", []) or [] if not getattr(g, "hidden", False)}
            page = {5: "beam" if "column" in built and "beam" not in built else page,
                    1: "pile" if "footing" in built and "pile" not in built else page}.get(i, page)
            show(page)
            if i == 3:                                      # คานคอดิน: the ground-beam type of the stump page
                sb = self.app.window._wanic_selfbuild
                for b in sb.types.buttons():
                    if b.property("key") == "gb":
                        b.setChecked(True)
        got = pieces_of_step(self.app.scene, i)
        sc = self.app.scene
        sel = getattr(sc, "selection", None)
        if sel is not None:
            sel.clear()
            for g in got:
                sel.add(g)
            sc.version = getattr(sc, "version", 0) + 1
        vp = getattr(self.app, "viewport", None)
        if vp is not None:
            vp.update()
        en = self.lang == "en"
        self.status.setText(self.t("picked").format(n=i + 1, name=STEPS[i][1] if en else STEPS[i][0], k=len(got)))
        return got

    # ---- the selected member --------------------------------------------------------------------------------------
    def _selected(self):
        from core import wanic_building as B
        sc = self.app.scene
        sel = list(getattr(sc, "selection", None) or [])
        last = getattr(sc, "last_selected", None)
        if last in sel:
            sel.remove(last)
            sel.insert(0, last)
        for g in sel:
            ext = getattr(g, "ext", None) or {}
            if ext.get(B.EXT_KEY) or ext.get("wanic_selfbuild"):
                return g
        return None

    def watch_selection(self):
        if not self.isVisible() and self._sel_key is not None:
            return
        g = self._selected()
        key = (id(g), len(getattr(self.app.scene, "selection", None) or []), self.lang)
        if key == self._sel_key:
            return
        self._sel_key = key
        self.show_member(g)

    def show_member(self, g) -> str:
        """The member's name, sizes and bars, and what the calculation says of it."""
        from core import wanic_building as B
        if g is None:
            self.sel_name.setText("—")
            self.sel_info.setPlainText(self.t("none"))
            return ""
        ext = getattr(g, "ext", None) or {}
        t = ext.get(B.EXT_KEY) or {}
        self.sel_name.setText(str(getattr(g, "name", "") or t.get("mark", "")))
        rows = [f"{k}: {v}" for k, v in (t.get("info") or [])]
        sb = ext.get("wanic_selfbuild") or {}
        if sb:
            rows += [f"{a}: {c:,.3f} {b}" for a, b, c in (sb.get("qty") or [])]
        check = ""
        if t and self._has_rooms():
            try:
                from core import wanic_calc as C
                from core import wanic_struct_summary as SS
                d = self._building().data()
                stamp = B.struct_stamp(d)
                if getattr(self, "_res_stamp", None) != stamp:   # one analysis per change of the model, not per click
                    self._res, self._res_stamp = C.analyse(d), stamp
                res = self._res
                check = SS.piece_report(t, SS.centre_of(g), res)
            except Exception as e:                          # noqa: BLE001 - shown, never a crash
                check = f"({e})"
        txt = "\n".join(rows) + f"\n\n— {self.t('check')} —\n" + (check or self.t("nocalc"))
        self.sel_info.setPlainText(txt.strip())
        return txt

    def select_same(self) -> int:
        """Every member of the selected one's mark (a size is set per mark, so a change applies to all of them)."""
        from core import wanic_building as B
        g = self._selected()
        if g is None:
            return 0
        mark = ((g.ext or {}).get(B.EXT_KEY) or {}).get("mark")
        sbp = ((g.ext or {}).get("wanic_selfbuild") or {}).get("part")
        sc = self.app.scene
        same = [h for h in sc.groups if not getattr(h, "hidden", False) and (
            (mark and ((h.ext or {}).get(B.EXT_KEY) or {}).get("mark") == mark) or
            (sbp and ((h.ext or {}).get("wanic_selfbuild") or {}).get("part") == sbp))]
        sc.selection.clear()
        for h in same:
            sc.selection.add(h)
        sc.version = getattr(sc, "version", 0) + 1
        self.app.viewport.update()
        self.status.setText(f"{len(same)} × {mark or sbp}")
        return len(same)

    def full_calc(self):
        pn = self._building()
        if pn is not None and self._has_rooms():
            return pn.piece_result()
        self.status.setText(self.t("nocalc"))
        return ""


def setup(app) -> None:
    from PySide6.QtWidgets import QFrame, QScrollArea
    from core import wanic_tabs
    panel = StepsPanel(app)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidget(panel)
    dock = app.add_panel(TITLE, scroll, icon=wanic_tabs.icon_key(TITLE), start_hidden=True)
    app.window._wanic_struct_steps = panel

    def show(_checked=False):
        win = app.window
        mv = getattr(win, "move_dock", None)
        if callable(mv):                                    # the steps on the left, as the approved sample
            mv(dock, Qt.LeftDockWidgetArea)
        app.show_panel(dock)
        dock.raise_()
        sb = getattr(win, "_wanic_selfbuild_show", None)
        if panel._has_rooms():
            panel._raise_building()                         # a designed building: its own panel on the right
        elif callable(sb):                                  # the step's page on the right
            sb(STEPS[panel.step][2] or "grid")
        panel.refresh_roof()
    app.window._wanic_struct_steps_show = show
    app.on_document_changed(lambda *_a: safe(panel, panel.refresh_roof))
    app.add_menu_action("WANIC ขั้นตอนออกแบบโครงสร้าง คสล. (1–8)…", show,
                        tip="หน้าจอออกแบบโครงสร้างทีละขั้น: ขั้นตอนด้านซ้าย ทรงหลังคา คุณสมบัติชิ้นส่วน และผลตรวจเหล็กเสริม")
