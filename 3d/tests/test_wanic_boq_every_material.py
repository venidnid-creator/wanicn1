"""Owner 27 Dec «ทุกวัสดุ ต้องมีใน Boq»: every material the model lays has its line in the BOQ — the soffit's fixings,
the AC's indoor mounting plate, the sarking under the tiles when the roof has one, and every other kind."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_boq_review as BR
from core import wanic_building as B
from core import wanic_house_gallery as G
from core import wanic_quantities as Q


def _lines(d):
    out = []
    for _lab, dd in Q.boq_parts(d):
        out += Q.compute(dd)["lines"]
    return out


@pytest.mark.parametrize("code", ["WANICNSURVEY-CABIN1L-1-008", "WANICNSURVEY-POOL5-2-003", "BIZ-CAFE-4",
                                  "WANICNSURVEY-WOOD1-1-001", "WANICNSURVEY-MANILA-1-001"])
def test_every_material_of_the_model_is_in_the_bill(code):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    d = G.house_data(code)
    groups, _ = B.build(d, ("structure", "roof"))
    rows = BR.check_model_kinds(_lines(d), groups)
    assert rows and rows[0][0], rows[0][2]


def test_the_sarking_soffit_fixings_and_ac_plate_have_lines():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    d["settings"]["sarking"] = True
    B.build(d, ("structure", "roof"))
    assert d["model_measure"].get("soffit_fix", 0) > 0
    ls = _lines(d)
    assert any("Sarking" in ln["desc"] for ln in ls)
    sof = [ln for ln in ls if ln["desc"].startswith("ฝ้าชายคาระแนง")]
    assert sof and "อุปกรณ์ยึด" in sof[0]["desc"] and "จุดตามโมเดล" in sof[0]["basis"]
    assert any("แผ่นยึดคอยล์เย็น" in ln["desc"] for ln in ls if ln["desc"].startswith("เครื่องปรับอากาศ"))


def test_a_placed_bathroom_and_bedroom_bill_every_piece(monkeypatch):
    """Rooms placed in the panel carry their furniture and bathroom pieces (the glass screen, the wet zone): each
    is a line of the bill, and the review finds no model material missing from the BOQ."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    for x, y in ((1.5, 1.5), (4.6, 1.4)):
        panel.place_room(x, y)
    d = panel.data()
    rm = d["floors"][0]["rooms"][1]
    rm["name"] = "ห้องน้ำ"
    panel._write(d)
    panel.fill_standard_sets(relayout=True)
    panel.build(("structure", "roof"))
    groups = list(scene.groups)
    kinds = {BR._rec(g).get("kind") for g in BR._leaves(groups)}
    ls = _lines(panel.data())
    rows = BR.check_model_kinds(ls, groups)
    assert rows[0][0], rows[0][2]
    assert "fixture" in kinds and "furniture" in kinds, kinds
    assert any(ln["desc"].startswith("ครุภัณฑ์: ") for ln in ls)
    fx = [f.get("type") for fl in panel.data()["floors"] for f in fl.get("fixtures") or []]
    for t, word in (("GP", "ฉากกั้นอาบน้ำ"), ("WZ", "โซนเปียกฝักบัว")):
        if t in fx:
            assert any(word in ln["desc"] for ln in ls), t
