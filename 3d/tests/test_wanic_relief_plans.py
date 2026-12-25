"""ข.4 บ้านช่วยเหลือผู้ประสบภัย (owner 25 Dec «อาคารช่วยเหลือ ผู้ประสบภัย … อย่างละ 5 หลัง สร้างเมนูใหม่ ให้มีห้องน้ำ
ด้วยครับ» + «ถ้าราคาไม่ได้ ให้ปรับเป็นราคาที่เป็นไปได้ 2 แสน ถึง 4 แสน»): 11 budgets × 5 plans, a bathroom in every one,
the BOQ (materials + labour) within the budget."""

from __future__ import annotations

import pytest

from core import wanic_house_gallery as G
from core import wanic_public_plans as PP
from core import wanic_relief_plans as RL

CODES = [e["code"] for e in RL.ENTRIES]


def test_five_plans_for_every_budget_from_2_to_4_hundred_thousand():
    assert RL.BUDGETS == tuple(range(200000, 400001, 20000)) and len(CODES) == 55 == len(set(CODES))
    for b in RL.BUDGETS:
        mine = [e for e in RL.ENTRIES if e["price"] == b]
        assert len(mine) == 5 and len({e["title"] for e in mine}) == 5
    assert PP.REL_GROUPS == ("rel_house",) and len(PP.entries("rel_house")) == 55
    for c in CODES:
        assert PP.is_public(c) and PP.has_layout(c) and PP.source_lines(c)[1].startswith("แบบของโปรแกรม")


@pytest.mark.parametrize("code", CODES)
def test_every_plan_has_a_bathroom_and_rooms_of_the_law(code):
    d = G.house_data(code)
    names = [r["name"] for r in d["floors"][0]["rooms"]]
    assert RL.BATH in names and RL.BED in names
    assert G.check(d) == [] and G.room_law(d) == []
    assert d["budget"] == RL.budget_of(code) and d["boq_options"]["furniture"] is False
    s = d["settings"]
    assert s["ceiling_type"] == "none" and s["tile"] == "R7" and s["floor_lift"] == 0.80 and s["walk_w"] == 0.0


def test_the_measured_cost_is_within_the_budget_and_grows_with_it():
    assert len(RL.AREAS) == 55
    for k in range(1, 6):
        last, had = 0.0, True
        for b in RL.BUDGETS:
            asked, kitchen, area, cost = RL.AREAS[(b, k)]
            assert cost <= b, (b, k, cost)
            # a larger budget: a larger house, or the kitchen corner the budget below could not pay for
            assert area >= last - 1e-6 or (kitchen and not had), (b, k)
            e = PP.entry(f"REL-{b // 1000}-{k}")
            assert abs(e["area"] - area) < 1e-6
            last, had = area, kitchen
    assert RL.AREAS[(400000, 5)][2] > 2 * RL.AREAS[(200000, 5)][2]


@pytest.mark.parametrize("code", ["REL-200-1", "REL-300-3", "REL-400-5"])
def test_the_structure_passes(code):
    from core import wanic_autodesign as AU
    out = AU.design(G.house_data(code))
    assert not out["failing"], [m.name for m in out["failing"]][:4]


def test_plan_1_is_the_owners_picture():
    """«น่าจะหลังประมาณนี้» (owner's picture, 25 Dec): a room in front with its door and window, the bathroom
    behind, an open side porch for a motorbike once the budget allows, the stepped minimal roof, white walls and
    black frames."""
    small, big = PP.LAYOUTS["REL-200-1"], PP.LAYOUTS["REL-400-1"]
    assert big["roof"] == "mini2" and big["style"] == "modern" and small["roof"] == "shed"
    rooms = big["floors"][0]
    bed = next(r for r in rooms if r[0] == RL.BED)
    bath = next(r for r in rooms if r[0] == RL.BATH)
    porch = next(r for r in rooms if r[0] == RL.PORCH)
    assert bed[2] == 0 and bath[2] >= bed[4] - 1e-6               # the room at the front, the bathroom behind
    assert porch[1] >= bed[3] - 1e-6 and 1.5 <= porch[3] <= 2.5     # the porch on the side, a motorbike wide
    assert "จอดรถจักรยานยนต์" in PP.entry("REL-400-1")["title"]


def test_the_budget_line():
    ok, t = RL.budget_check("REL-200-1", 199000.0)
    assert ok and "งบ 200,000 บาท" in t and "อยู่ในงบ" in t
    ok, t = RL.budget_check(200000, 215000.0, missing=3)
    assert not ok and "เกินงบ 15,000 บาท" in t and "ยังไม่มีราคา 3 รายการ" in t
    assert RL.budget_check("REL-200-1", 0)[0] is False


def test_the_panel_menu_and_the_boq_line(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BoqDialog, BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    cb = panel.hg_pub["rel"]
    codes = [cb.itemData(i) for i in range(cb.count()) if cb.itemData(i)]
    assert codes == CODES
    cb.setCurrentIndex(cb.findData("REL-200-1"))
    assert "จะสร้าง: <b>ข." in panel.hg_using.text()
    monkeypatch.setattr(panel, "build", lambda parts, incremental=False: None)
    d = panel.build_sample_house()
    assert d["budget"] == 200000
    assert "💰 งบ 200,000 บาท" in BoqDialog(panel).cover.text()
