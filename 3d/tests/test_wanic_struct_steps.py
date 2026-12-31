"""The step-by-step RC design screen (owner 31 Dec «ทำหน้าตาโปรแกรมจริงให้เหมือนภาพตัวอย่างนี้»)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication([])


def _panels():
    from PySide6.QtWidgets import QMainWindow
    from core.scene import Scene
    from plugins.wanic_selfbuild_panel import SelfBuildPanel
    from plugins.wanic_struct_steps import StepsPanel
    from tests.test_wanic_building import _App
    app = _App(Scene())
    win = QMainWindow()
    app.window = win
    sb = SelfBuildPanel(app)
    win._wanic_selfbuild = sb
    win._wanic_selfbuild_show = lambda part=None: sb.show_part(part) if part else None
    st = StepsPanel(app)
    st._quiet = True
    return app, sb, st


def test_eight_steps_and_seven_roofs_in_two_languages():
    from plugins.wanic_struct_steps import STEPS, ROOFS
    _app_, _sb, st = _panels()
    assert len(STEPS) == 8 and len(ROOFS) == 7
    assert st.step_btns[0].text().startswith("1") and "กริด" in st.step_btns[0].text()
    st.flip_lang()
    assert "Grid" in st.step_btns[0].text() and st.lang_btn.text() == "ไทย"
    assert [b.text() for _k, b in st.roof_btns][-1] == "RC flat"


def test_a_step_opens_its_page_and_selects_its_pieces():
    app, sb, st = _panels()
    sb.types.buttons()[3].setChecked(True)                          # grid 3 × 2
    sb.make()
    sb.show_part("column")
    sb.make()
    got = st.pick_step(5)                                            # columns and beams
    assert sb.part() == "column"
    assert got and all(g in app.scene.selection for g in got)
    assert all((g.ext or {}).get("wanic_selfbuild", {}).get("part") in ("column", "beam") for g in got)
    st.pick_step(0)
    assert sb.part() == "grid" and len(app.scene.selection) >= 1


def test_the_selected_member_shows_its_quantities():
    app, sb, st = _panels()
    sb.types.buttons()[0].setChecked(True)
    sb.make()
    sb.show_part("column")
    cols = sb.make()
    app.scene.selection.clear()
    app.scene.selection.add(cols[0])
    txt = st.show_member(st._selected())
    assert "คอนกรีตเสา" in txt and "ตรวจเหล็กเสริม" in txt
    assert st.select_same() == len(cols)


def test_roof_chip_without_a_building_goes_to_the_roof_page():
    app, sb, st = _panels()
    sb.types.buttons()[0].setChecked(True)
    sb.make()
    st.pick_roof("hip")
    assert sb.part() == "roof" and sb.type_key() == "hip"


def test_roof_chip_goes_through_the_building_panel(monkeypatch):
    """Review 31 Dec: with a designed building, a roof chip turns the panel's own «แบบหลังคา» box (its lock, pitch and
    nordic rules), so the box and the data agree; the flat roof sets the roof slab."""
    from PySide6.QtWidgets import QMessageBox
    from plugins.wanic_building import BuildingPanel
    from core import wanic_building as B
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    app, sb, st = _panels()
    pn = BuildingPanel(app)
    app.window._wanic_building = pn
    d = pn.data()
    d["floors"][0]["rooms"] = [{"id": 1, "name": "ห้อง", "x": 0, "y": 0, "w": 4, "d": 4}]
    pn._write(d)
    monkeypatch.setattr(pn, "build", lambda *a, **k: None)
    st.pick_roof("hip")
    assert pn.roof.currentData() == "hip" and pn.data()["settings"]["roof"] == "hip"
    st.pick_roof("flat")
    s = pn.data()["settings"]
    assert pn.roof.currentData() == B.FLAT_ROOF and s["roof"] == B.FLAT_ROOF and s.get("roof_slab")
    assert st.current_roof() == "flat"
