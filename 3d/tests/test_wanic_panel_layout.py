"""Owner 29 Dec: buttons over one another in «มุมมองโครงสร้าง», the export buttons of the BOQ window below the
screen, no district beside the province in ขั้นที่ 2."""
import pytest


@pytest.fixture
def panel(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    return BuildingPanel(_App(Scene()))


def test_no_two_cells_of_a_grid_share_a_place(panel):
    from PySide6.QtWidgets import QGridLayout
    for g in panel.findChildren(QGridLayout):
        seen = {}
        for i in range(g.count()):
            r, c, rs, cs = g.getItemPosition(i)
            for cell in ((y, x) for y in range(r, r + rs) for x in range(c, c + cs)):
                it = g.itemAt(i).widget() or g.itemAt(i).layout()
                assert cell not in seen, (cell, it, seen[cell])
                seen[cell] = it


def test_the_export_buttons_stay_in_a_low_boq_window(panel):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication
    from plugins.wanic_building import BoqDialog
    panel.place_room(1.5, 1.5)
    dlg = BoqDialog(panel)
    dlg.resize(1300, 640)
    dlg.show()
    QApplication.processEvents()
    assert dlg.height() <= 640 and len(dlg.export_buttons) == 7
    for b in dlg.export_buttons:
        assert b.isVisible() and b.mapTo(dlg, QPoint(0, b.height())).y() <= dlg.height()
        assert b.mapTo(dlg, QPoint(b.width(), 0)).x() <= dlg.width()
    dlg.close()


def test_the_district_is_picked_beside_the_province(panel, monkeypatch):
    from core import wanic_lateral as L
    prov, dist = panel.hg_prov, panel.hg_dist
    assert not dist.isEnabled()
    prov.setCurrentIndex(prov.findData("เชียงราย"))
    assert dist.isEnabled() and "ค่าสูงสุดของจังหวัด" in panel.hg_prov_info.text()
    dist.setCurrentIndex(dist.findData("ขุนตาล"))
    assert "Ss 0.769g S1 0.175g (อ.ขุนตาล)" in panel.hg_prov_info.text()
    panel.refresh()                                  # not built yet: the choice stays
    assert dist.currentData() == "ขุนตาล"
    monkeypatch.setattr(panel, "build", lambda parts, incremental=False: None)
    d = panel.build_sample_house()
    p = L.params_of(d)
    assert d["lateral"]["district"] == "ขุนตาล" and (p["Ss"], p["S1"]) == (0.769, 0.175)
    dist.setCurrentIndex(dist.findData("ดอยหลวง"))   # the plan is in that province: taken at once
    assert L.params_of(panel.data())["Ss"] == 1.015
    d = panel.data()                                 # changed elsewhere (the BOQ window, a file): shown here
    d["province"], d["lateral"] = "ชลบุรี", {"district": "บ่อทอง"}
    panel._write(d)
    assert prov.currentData() == "ชลบุรี" and dist.currentData() == "บ่อทอง"
    prov.setCurrentIndex(prov.findData("กรุงเทพมหานคร"))
    assert not dist.isEnabled() and "แอ่งกรุงเทพ โซน 5" in panel.hg_prov_info.text()
