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
    assert sb.part() == "beam"                                       # columns stand: on to the beams (1 Jan)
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


def test_stumps_stand_on_every_grid_node_and_belong_to_step_3():
    """Owner 1 Jan «มีหลายขั้นตอนที่ยังสร้างไม่ครบ»: the stump page built one stump at the point only; now every grid
    node (as piles, footings and columns), and step 3 picks the stumps, step 4 the ground beams alone."""
    from plugins.wanic_struct_steps import pieces_of_step
    app, sb, st = _panels()
    sb.types.buttons()[3].setChecked(True)                          # grid 3 × 2 → 12 nodes
    sb.make()
    sb.show_part("stump")
    for b in sb.types.buttons():
        b.setChecked(b.property("key") == "stump")
    assert sb.where.currentData() == "grid"
    assert len(sb.make()) == 12
    for b in sb.types.buttons():
        b.setChecked(b.property("key") == "gb")
    gb = sb.make()
    assert len(pieces_of_step(app.scene, 2)) == 12
    assert len(pieces_of_step(app.scene, 3)) == len(gb)


def test_footings_from_the_rebar_tab_are_step_2():
    from core.scene import Scene  # noqa: F401
    from plugins.wanic_struct_steps import pieces_of_step
    app, _sb, _st = _panels()

    class G:
        hidden = False
        ext = {"wanic_rebar_tool": {"role": "concrete"}}
    app.scene.groups.append(G())
    assert len(pieces_of_step(app.scene, 1)) == 1 and not pieces_of_step(app.scene, 2)


def test_roof_frame_has_its_truss_and_wall_plates():
    """Owner 1 Jan «โครงถักไม่มี · อะเส อื่น ๆ อีกหลายชุด»."""
    from core import wanic_selfbuild as S
    sp = S.defaults()
    for t, n in (("gable", 4), ("hip", 2), ("shed", 4)):
        sp["type"] = t
        out = S.build("roof_frame", sp, ([0, 4, 8, 11.5], [0, 4, 7], 0.0))
        truss = out[-1]
        q = {a: v for a, _u, v in truss.ext[S.EXT]["qty"]}
        assert f"({n} ชุด)" in truss.name and q["อะเส (เหล็กรูปพรรณ)"] == 37.0
        assert q["ดั้ง (เหล็กรูปพรรณ)"] > 0 and q["ค้ำยัน (เหล็กรูปพรรณ)"] > 0


def test_step_6_goes_on_to_the_beams_once_the_columns_stand():
    """Owner 1 Jan «คานบนไม่มี»: step 6 opened the column page only."""
    app, sb, st = _panels()
    sb.types.buttons()[0].setChecked(True)
    sb.make()
    st.pick_step(5)
    assert sb.part() == "column"
    sb.where.setCurrentIndex(1)
    sb.make()
    st.pick_step(5)
    assert sb.part() == "beam"
