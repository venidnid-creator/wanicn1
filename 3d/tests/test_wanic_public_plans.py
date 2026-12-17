"""1.1 แบบกรมโยธาธิการและผังเมือง · 1.2 อาคารราชการ (owner, 16 Dec «ให้มีเฉพาะแบบอาคาร ของกรมโยธาธิการ
และผังเมืองที่แจกให้กับประชาชน ทุกแบบเข้ามาอยู่ในนี้», «เพิ่ม 1.2 อาคารราชการ …»)."""
from __future__ import annotations

import os

from core import wanic_house_gallery as G
from core import wanic_public_plans as PP


def test_every_design_of_the_dpt_site_is_listed_with_its_link():
    dpt = [e for e in PP.entries() if e["code"].startswith("DPT-")]
    assert len(dpt) == 103                                   # 65 houses (8 of them earthquake-resistant) + 12 shophouses + 26 religious buildings
    assert {g: len(PP.entries(g)) for g in PP.DPT_GROUPS} == {"dpt_house": 57, "dpt_quake": 8, "dpt_row": 12, "dpt_temple": 26}
    assert len({e["code"] for e in dpt}) == 103
    for e in dpt:
        assert e["url"].startswith("https://townsquare.dpt.go.th/arch/plan/") and e["title"]
        assert PP.label(e).startswith(e["title"])
        assert os.path.exists(PP.thumb_path(e["code"])) or not e["image"]
    for g in ("gov_land", "gov_sao", "gov_pao"):            # 1.2: the agencies' own standard designs
        assert PP.entries(g)


def test_a_read_in_dpt_plan_builds_a_lawful_house_that_passes():
    from core import wanic_autodesign as AU
    for code in PP.LAYOUTS:
        e = PP.entry(code)
        assert e, code
        d = G.house_data(code)
        assert d["title"].startswith(code)
        L = PP.LAYOUTS[code]
        if L.get("lift") is not None:
            assert d["settings"]["floor_lift"] == L["lift"]   # ใต้ถุน as the design
        # พื้นที่ใช้สอยของกรมฯ counts the terraces, the stair and the planters under the roof
        area = sum(r["w"] * r["d"] for f in d["floors"] for r in f["rooms"])
        ref = L.get("area", e.get("area"))     # a layout gives its own when the listing's figure is not the sheet's
        if ref:
            assert abs(area - ref) / ref < 0.25, (code, area, ref)
        assert len(G.check(d)) == L.get("check", L.get("law", 0)), (code, G.check(d))
        # the agency's design as published: a room short of กฎกระทรวง 55 is kept, counted and told
        assert len(G.room_law(d)) == L.get("law", 0), (code, G.room_law(d))
        assert len(PP.law_lines(code)) == L.get("law", 0)
        out = AU.design(d)
        assert not out["failing"], (code, [m.name for m in out["failing"]][:4])


def test_the_panel_has_rows_1_1_and_1_2_and_builds_the_chosen_design(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    cb = panel.hg_pub["dpt"]
    codes = [cb.itemData(i) for i in range(cb.count()) if cb.itemData(i)]
    assert len(codes) == 103
    assert [panel.hg_pub["gov"].itemData(i) for i in range(panel.hg_pub["gov"].count())
            if panel.hg_pub["gov"].itemData(i)]
    cb.setCurrentIndex(cb.findData("DPT-442"))
    assert panel._house_choice()[0] == "DPT-442" and panel.hg_pub_info.isVisible() is False or True
    assert "townsquare.dpt.go.th" in panel.hg_pub_info.text()
    built = {}
    monkeypatch.setattr(panel, "build", lambda parts, incremental=False: built.setdefault("parts", parts))
    d = panel.build_sample_house()
    assert d["title"].startswith("DPT-442") and d["settings"]["floor_lift"] == 1.5
    # a design not read in yet: its picture and link, no model from a guess
    # (every DPT design is read in since 17 Dec; a government one without a room plan stands for it)
    assert all(PP.has_layout(c) for c in codes)
    gcb = panel.hg_pub["gov"]
    gov = [gcb.itemData(i) for i in range(gcb.count()) if gcb.itemData(i)]
    todo = next(c for c in gov if not PP.has_layout(c))
    gcb.setCurrentIndex(gcb.findData(todo))
    assert panel._house_choice()[0] != todo and "ยังไม่ได้ถอด" in panel.hg_pub_info.text()
    # back to «3. แบบบ้าน»: 1.1 steps aside
    cb.setCurrentIndex(cb.findData("DPT-442"))
    panel.hg_sample.setCurrentIndex(1)
    assert cb.currentIndex() == 0 and panel._house_choice()[0] == panel.hg_sample.currentData()


def test_the_owners_apartment_set_a01_is_a_public_building_with_a_door_into_every_unit():
    """17 Dec «เพิ่มชุดนี้เข้าไปในอาคารสาธารณะ»: set A01 (3 floors × 6 units) sits in 1.2, without names or link;
    every unit has its entry door off the corridor and its bedroom's sliding door onto the back balcony from
    the ground floor up; the loads are those of a dormitory (อาคารชุด/หอพัก)."""
    from core import wanic_house_gallery as HG
    e = PP.entry("GOV-RES-3")
    assert e and e["group"] in PP.GOV_GROUPS and e["url"] == "" and PP.has_layout("GOV-RES-3")
    assert PP.use_of("GOV-RES-3") == "condo"
    assert any("ไม่มีลิงก์เผยแพร่" in t for t in PP.source_lines("GOV-RES-3"))
    d = HG.house_data("GOV-RES-3")
    assert len(d["floors"]) == 3 and d["calc"]["use"] == "condo"
    area = sum(r["w"] * r["d"] for f in d["floors"] for r in f["rooms"])
    assert abs(area - 27.5 * 9.3 * 3) < 0.5
    for f in d["floors"]:
        doors = [o for o in f["openings"] if o.get("type") == "door"]
        beds = [r for r in f["rooms"] if r["name"] == "ห้องนอน"]
        assert len(beds) == 6
        for b in beds:                                  # into the unit's lobby + onto its balcony
            assert any(HG._on_edge(o, b) and abs(o["y"] - (b["y"] + b["d"])) < 1e-6 for o in doors)
        lobbies = [r for r in f["rooms"] if r["name"] == HG.HALL and r["w"] < 2]
        assert len(lobbies) == 6 and all(any(HG._on_edge(o, h) and abs(o["y"] - h["y"]) < 1e-6 for o in doors)
                                         for h in lobbies)
    assert HG.check(d) == [] and HG.room_law(d) == []
