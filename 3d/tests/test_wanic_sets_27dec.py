"""The sets of 27 Dec (the owner's pictures): จั่วซ้อนขาว-ไม้ระแนง, มินิมอลต่างระดับขาว-ไม้ฝา, หมาแหงนตลอดแนวขาว-ไม้ฝา
1–4 bedrooms each its own menu item, พูลวิลล่าตัวยู 2–8 bedrooms with the pool in the courtyard — and every roof can
be changed on a built house (owner «ทุกทรงหลังคา … เมื่อผู้ใช้ต้องการเปลียนหลังคา ให้สามารถเปลียนได้ เมื่อกดปุ่มอับเดส»)."""
import pytest

from core import wanic_boq_review as BR
from core import wanic_building as B
from core import wanic_house_catalog as HC
from core import wanic_house_gallery as G
from core import wanic_minimal as MN
from core import wanic_pool as PL
from core import wanic_quantities as Q


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _lines(d):
    out = []
    for _lab, dd in Q.boq_parts(d):
        out += Q.compute(dd)["lines"]
    return out


def test_each_set_is_its_own_menu_item_with_1_to_4_bedrooms():
    for fam in ("gwood", "mwood", "swood"):
        for n in (1, 2, 3, 4):
            cs = HC.codes(f"{fam}{n}")
            assert len(cs) == 15, (fam, n)
            assert all(HC.kind_of(c) == f"{fam}{n}" for c in cs)
            assert all(G.summary_of(HC.catalog()[c])["bed"] == n for c in cs[:3])
    cs = sorted(HC.codes("upool"))
    assert [G.summary_of(HC.catalog()[c])["bed"] for c in cs] == list(range(2, 9))


@pytest.mark.parametrize("code,kit,roof", [("WANICNSURVEY-GWOOD2-1-001", "GW", "double"),
                                           ("WANICNSURVEY-MWOOD2-1-001", "MW", "mini4"),
                                           ("WANICNSURVEY-SWOOD2-1-001", "SW", "shed")])
def test_colours_and_facade_as_the_pictures(code, kit, roof):
    d = G.house_data(code)
    s = d["settings"]
    assert s["facade_kit"] == kit and s["roof"] == roof and s["tile"] == "R7"
    assert MN.active(d)
    kinds = {p["kind"] for p in MN.pieces(d)}
    assert "ring" in kinds and ("stone" in kinds or "breeze" in kinds)
    if kit == "GW":
        assert "porch_roof" not in kinds and "stone" in kinds
        lines = B.roof_lines(d)
        fr = lines["front_rects"][0]
        bed = MN.front_room(d)
        assert abs(fr[0] - float(bed["x"])) < 1e-6 and abs(fr[2] - float(bed["x"]) - float(bed["w"])) < 1e-6
        assert any(B.slat_gable(c, lines, B.settings_of(d)) for c in B.gable_cladding(lines, B.settings_of(d)))
        assert B.gable_glass(d, lines)
    from core import wanic_porch as PO
    assert all(not p["rails"] for p in PO.porch_of(d))        # an open low porch, as the pictures


@pytest.mark.parametrize("code", ["WANICNSURVEY-GWOOD2-1-001", "WANICNSURVEY-SWOOD2-1-001",
                                  "WANICNSURVEY-UPOOL-1-002"])
def test_every_material_in_the_bill(code):
    _app()
    d = G.house_data(code)
    groups, _ = B.build(d, ("structure", "roof"))
    rows = BR.check_model_kinds(_lines(d), groups)
    assert rows[0][0], rows[0][2]


def test_u_villa_pool_in_the_courtyard_and_rooms_by_law():
    for c in sorted(HC.codes("upool")):
        d = G.house_data(c)
        assert not G.room_law(d), (c, G.room_law(d)[:2])
        L = PL.layout(d)
        cx0, cy0, cx1, cy1 = d["settings"]["pool"]["court"]
        assert cx0 + 1.0 <= L["x0"] and L["x0"] + L["W"] <= cx1 - 1.0, c
        assert cy0 + 1.0 <= L["y0"] and L["y0"] + L["D"] <= cy1 - 1.0, c
        rooms = d["floors"][0]["rooms"]
        assert not any(cx0 + 1e-6 < float(r["x"]) + float(r["w"]) / 2 < cx1 - 1e-6 and
                       float(r["y"]) + float(r["d"]) / 2 < cy1 - 1e-6 for r in rooms), c


@pytest.mark.parametrize("code", ["WANICNSURVEY-GWOOD2-1-001", "WANICNSURVEY-MWOOD2-1-001",
                                  "WANICNSURVEY-UPOOL-1-002"])
def test_every_roof_type_builds_on_the_house(code):
    for roof in (k for k in B.ROOF_TYPES if k != "none"):
        d = G.house_data(code)
        old = d["settings"]["roof"]
        d["settings"]["roof"] = roof
        d["settings"].update(B.roof_change_settings(old, d["settings"]))
        lines = B.roof_lines(d)
        assert lines and lines.get("skin"), (code, roof)
        if roof in B.ROOF_PITCH_FLOOR and str(old).startswith("mini"):
            assert float(d["settings"]["pitch"]) >= B.ROOF_PITCH_FLOOR[roof]


def test_changing_the_roof_of_a_locked_set_on_the_panel(monkeypatch):
    """A ready-made set is locked; choosing another roof on the panel frees it, and the update builds that roof."""
    _app()
    from PySide6.QtWidgets import QMessageBox

    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    scene = Scene()
    panel = BuildingPanel(_App(scene))
    code = next(iter(MN.SETS))
    panel.load_house_set(code)
    assert panel.data()["settings"].get("set_lock") is True
    panel.roof.setCurrentIndex(panel.roof.findData("hip"))
    panel._save_settings()
    s = panel.data()["settings"]
    assert s["roof"] == "hip" and s.get("set_lock") is False
    assert B.settings_of(panel.data())["roof"] == "hip"
    assert float(s["pitch"]) >= B.ROOF_PITCH_FLOOR["hip"]
    panel.build(("structure", "roof"), incremental=True)
    kinds = {BR._rec(g).get("kind") for g in BR._leaves(list(scene.groups))}
    assert "hip" in kinds or "ridge" in kinds


def test_mw_arch_wall_and_gw_counter_are_built_and_in_the_boq():
    """Owner 27 Dec pictures: MW's arched white wall with its breeze-block screen at the porch end, GW's wood
    counter on the stone post — in the model and each a BOQ row."""
    from core import wanic_minimal as MN
    mw = G.house_data(HC.codes("mwood2")[0])
    kinds = [p["kind"] for p in MN.pieces(mw)]
    assert "arch" in kinds and "lattice" in kinds
    descs = [q[0] for q in MN.quantities(mw)]
    assert MN.ARCH_TEXT in descs and MN.LATTICE_TEXT in descs
    gw = G.house_data(HC.codes("gwood2")[0])
    assert "counter" in [p["kind"] for p in MN.pieces(gw)]
    assert MN.COUNTER_TEXT in [q[0] for q in MN.quantities(gw)]


def test_set_plans_of_every_bedroom_count_follow_the_picture():
    """1–4 bedrooms each start with the picture's layout: porch on the front left, the master bedroom on the
    front beside it; 3–4 bedrooms deeper than wide (the gables face the street)."""
    for n in (1, 2, 3, 4):
        for fam in (f"gwood{n}", f"mwood{n}", f"swood{n}"):
            e = HC.catalog()[HC.codes(fam)[0]]
            rooms = e["floors"][0]
            assert rooms[0][0] == "ระเบียง" and (rooms[0][1], rooms[0][2]) == (0.0, 0.0)
            assert any(r[0] == "ห้องนอนใหญ่" and r[2] == 0.0 for r in rooms)
            assert G.summary_of(e)["bed"] == n
            if n >= 3:
                W = max(r[1] + r[3] for r in rooms)
                D = max(r[2] + r[4] for r in rooms)
                assert D > W
            d = G.house_data(HC.codes(fam)[0])
            assert G.check(d) == [] and G.room_law(d) == []
