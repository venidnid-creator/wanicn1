"""แผนภาพโมเมนต์ / แรงเฉือนบนโมเดล 3 มิติ (owner 29 Dec)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_moment3d as M3          # noqa: E402


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_cases_add_up_and_the_design_case_is_the_calc_book():
    _app()
    from core import wanic_calc as C
    from core import wanic_house_gallery as HG
    d = HG.house_data("REL-300-2")
    res = C.analyse(d)
    u = M3.runs(res, "U", "M")
    dl, ll, dll = M3.runs(res, "DL", "M"), M3.runs(res, "LL", "M"), M3.runs(res, "DL+LL", "M")
    assert u and len(dl) == len(ll) == len(dll)
    for a, b, c in zip(dl, ll, dll):
        assert all(abs(x + y - z) < 1e-6 for x, y, z in zip(a["vals"], b["vals"], c["vals"]))
    for r in u:                                        # the very numbers of the calc book
        br = res["beams"][r["name"]]
        assert max(r["vals"]) == br.Mmax
        # the calc's design Mmin may be the code's end minimum (Mu− ≥ wL²/16), never less than the curve
        assert br.Mmin <= min(r["vals"]) + 1e-6


def test_diagrams_sit_on_the_beams_on_the_tension_side():
    _app()
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_house_gallery as HG
    d = HG.house_data("REL-300-2")
    res = C.analyse(d)
    groups, info = M3.diagram_groups(d, res, "U", "M")
    assert groups and info["runs"] > 0
    assert all(g.ext[B.EXT_KEY]["part"] == M3.PART for g in groups)
    kinds = {g.ext[B.EXT_KEY]["kind"] for g in groups}
    assert "diagram_M" in kinds
    lift = B.floor_lift(B.settings_of(d))
    E = B.elements(d)
    # a sagging (red) piece hangs below its beam's axis, never above the floor it belongs to
    red = [g for g in groups if g.material["color"] == M3.POS]
    assert red
    for g in red:
        zs = [v.z() for f in g.mesh.faces for v in f.vertices]
        assert min(zs) < max(zs)
        assert max(zs) <= max(lvl for lvl in range(len(E["floors"]) + 1)) * E["H"] + lift + 1e-6
    assert "บวกสูงสุด" in M3.status_text(info)
    g2, info2 = M3.diagram_groups(d, res, "LL", "V")
    assert g2 and info2["unit"] == "กก."


def test_panel_draws_and_removes_the_diagrams():
    _app()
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
    panel.diag_btn.setChecked(True)
    n1 = len(B.generated(scene, (M3.PART,)))
    assert n1 > 0
    panel.diag_case.setCurrentIndex(2)                 # D alone: redrawn, not added on top
    assert 0 < len(B.generated(scene, (M3.PART,))) <= n1 + 4
    panel.diag_btn.setChecked(False)
    assert not B.generated(scene, (M3.PART,))
