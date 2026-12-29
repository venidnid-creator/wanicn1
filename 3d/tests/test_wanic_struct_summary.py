"""สรุปโครงสร้าง (owner 29 Dec): ratio bands, per-kind table, ratio map of the 3-D pieces, rebar by size."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_struct_summary as S     # noqa: E402


def test_bands_run_green_to_red():
    assert S.band_of(0.3)[0] == S.BANDS[0][1]
    assert S.band_of(0.95)[0] == S.BANDS[3][1]
    assert S.band_of(1.2)[0] == S.BANDS[-1][1]
    assert S.band_of(None)[0] == S.NO_RESULT


def test_summary_of_a_house():
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_house_gallery as HG
    d = HG.house_data("REL-300-2")
    res = C.analyse(d)
    rows = S.by_group(res)
    names = [r[0] for r in rows]
    assert "คาน" in names and "เสา / ตอม่อ" in names and "ฐานราก" in names
    assert names.index("โครงหลังคาเหล็ก") < names.index("ฐานราก")          # load path order
    rb = S.rebar_by_size(d)
    assert rb[-1][0] == "รวม" and rb[-1][2] > 0
    assert abs(rb[-1][2] - sum(r[2] for r in rb[:-1])) < 0.5
    gs, _ = B.build(d)
    cols = S.ratio_colours(gs, res)
    have = [v[1] for v in cols.values() if v[1] is not None]
    assert len(have) >= 0.8 * len(cols)                 # nearly every structural piece has its ratio
    cnt = S.piece_counts(gs)
    assert cnt["งานคอนกรีต"].get("เสา") and cnt["งานเหล็กรูปพรรณ"].get("จันทัน")
    txt = S.text_report(d, res)
    assert "อัตราส่วนการใช้งาน" in txt and "เหล็กเสริมตามขนาด" in txt


def test_dialog_builds():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_calc as C
    from core import wanic_house_gallery as HG
    from plugins.wanic_struct_summary_ui import StructSummaryDialog
    d = HG.house_data("REL-300-2")
    dlg = StructSummaryDialog(d, C.analyse(d), (), paint=lambda on: None)
    assert dlg.windowTitle().startswith("📊")


def test_panel_ratio_view_paints_and_restores():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_building as B
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    from tests.test_wanic_building_detail import _data
    scene = Scene()
    app = _App(scene)
    app.set_document_data(_data())
    panel = BuildingPanel(app)
    panel.build(("structure", "roof"))
    groups = B.generated(scene)
    before = {id(g): getattr(g, "material", None) for g in groups}
    panel.ratio_btn.setChecked(True)
    shown = [g for g in groups if not g.hidden]
    assert shown
    cols = {c for _t, c, _l in S.BANDS} | {S.NO_RESULT}
    assert all(tuple(g.material["color"]) in cols for g in shown)
    panel.ratio_btn.setChecked(False)
    assert not any(g.hidden for g in groups)
    assert all(getattr(g, "material", None) == before[id(g)] for g in groups)


def test_picked_piece_shows_its_calc_and_buttons_do_not_overlap():
    """«ผลคำนวณชิ้นที่เลือก»: a selected column / beam shows the calc book's figures; the view box grid holds no
    two widgets in one cell (the ratio / diagram rows once sat on the opacity / toggles rows)."""
    from PySide6.QtWidgets import QApplication, QGridLayout
    QApplication.instance() or QApplication([])
    from core import wanic_building as B
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    from tests.test_wanic_building_detail import _data
    scene = Scene()
    app = _App(scene)
    app.set_document_data(_data())
    panel = BuildingPanel(app)
    panel._quiet_dialogs = True
    lay = panel.ratio_btn.parentWidget().layout()
    assert isinstance(lay, QGridLayout)
    cells = {}
    for i in range(lay.count()):
        r, c, rs, cs = lay.getItemPosition(i)
        for rr in range(r, r + rs):
            for cc in range(c, c + cs):
                assert (rr, cc) not in cells, f"two widgets in row {rr} column {cc}"
                cells[(rr, cc)] = i
    assert "ยังไม่ได้เลือก" in panel.piece_result()
    panel.build(("structure", "roof"))
    gs = B.generated(scene)
    def pick(kind):
        g = next(g for g in gs if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == kind)
        scene.selection.clear()
        scene.selection.add(g)
        scene.last_selected = g
        return panel.piece_result()
    assert "จันทัน จันทัน" not in pick("rafter")
    col = pick("column")
    assert "อัตราส่วนสูงสุด" in col and "กำลังที่รับได้" in col and col.startswith("เสา")
    beam = pick("beam")
    assert "อัตราส่วนสูงสุด" in beam and "M+" in beam and "Va" in beam
    wall = next((g for g in gs if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "wall"), None)
    if wall is not None:
        scene.selection.clear()
        scene.selection.add(wall)
        assert "ไม่มีรายการคำนวณ" in panel.piece_result()


def test_changed_model_is_designed_to_pass_on_the_next_build(monkeypatch):
    """Owner 29 Dec «ต้องการให้โปรแกรมคำนวณให้ผ่านตั้งแต่ครั้งแรกเลย»: rooms made much bigger after the first build →
    «สร้าง/อัปเดต» checks again and designs what fails; a build with no change does not run the design."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_fail_view as FV
    from core import wanic_calc as C
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    from tests.test_wanic_building_detail import _data
    scene = Scene()
    app = _App(scene)
    app.set_document_data(_data())
    panel = BuildingPanel(app)
    panel.build(("structure", "roof"))
    d = panel.data()
    assert d.get("auto_designed") and B.calc_current(d)
    calls = []
    real = AU.design
    monkeypatch.setattr(AU, "design", lambda data, *a, **k: calls.append(1) or real(data, *a, **k))
    panel.build(("structure", "roof"))                 # nothing changed: no check, no design
    assert not calls
    d = panel.data()
    for f in d["floors"]:
        for rm in f.get("rooms") or []:
            rm["w"] = float(rm["w"]) * 1.6
            rm["d"] = float(rm["d"]) * 1.6
    panel._write(d)
    assert FV.failing(C.analyse(panel.data()))          # the bigger plan fails on the old sizes
    panel.build(("structure", "roof"))
    assert calls
    assert not FV.failing(C.analyse(panel.data()))
    assert "ปรับให้ผ่านอัตโนมัติ" in panel.status.text()


def test_users_own_sizes_that_fail_are_designed_to_pass_on_build():
    """Owner 29 Dec «ต้องออกแบบอาคารตามรายการคำนวณโครงสร้าง … วสท มยผ»: a model with the user's own (too small) beam
    sizes is not left failing — «สร้าง/อัปเดต» designs it to pass."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_calc as C
    from core import wanic_fail_view as FV
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    from tests.test_wanic_building_detail import _data
    d = _data()
    d["library"] = {"GB1": {"kind": "beam", "b": 0.15, "h": 0.20, "top": "2-DB12", "bot": "2-DB12",
                            "stir": "RB6@0.20", "ground": 1}}
    assert FV.failing(C.analyse(d))
    scene = Scene()
    app = _App(scene)
    app.set_document_data(d)
    panel = BuildingPanel(app)
    panel.build(("structure", "roof"))
    assert not FV.failing(C.analyse(panel.data()))
