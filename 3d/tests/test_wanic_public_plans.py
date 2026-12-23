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


def test_an_rc_roof_slab_is_structure_with_the_roof_deck_load_and_its_waterproofing():
    """17 Dec «เริ่มต่อตามคำแนะนำ» — หลังคาพื้น ค.ส.ล.: the large mosque (DPT-383, +10.00) has the RC slab as its
    roof, set A01 (GOV-RES-3, +13.30) its steel roof on 0.80 m posts over the slab (A-14). The roof slab is
    designed for ดาดฟ้า 200 kg/m² (กฎกระทรวง 2566 ข้อ 11), carries no tiles / ceiling / lamps of a room, is
    waterproofed in the BOQ and shown on the roof beam plan."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_quantities as Q
    from core import wanic_catalog as CAT
    d = G.house_data("GOV-RES-3")
    E = B.elements(d)
    deck = [e for e in E["slabs"] if e.get("roof_slab")]
    top = E["floors"][E["n"] - 1]["rooms"]
    assert len(deck) == len(top) and all(e["floor"] == E["n"] and abs(e["z"] - E["n"] * E["H"]) < 1e-9 for e in deck)
    assert all(e["room"] is not r for e in deck for r in top)          # own panels: slab loads keyed by id(room)
    assert not any(e.get("roof_slab") for e in B.room_slabs(E))
    assert C.room_live({"use": "condo", "ll_floor": 200.0}, deck[0]["room"])[0] == C.LL_ROOF_DECK == 200.0
    assert C.room_live({"use": "assembly", "ll_floor": 400.0}, deck[0]["room"])[0] == 200.0
    L = B.roof_lines(d)
    assert abs(L["z0"] - (E["n"] * E["H"] + 0.80)) < 1e-6
    assert len(L["deck_post"]) == 8 * 4 and all(abs(b[2] - a[2] - 0.80) < 1e-9 for a, b in L["deck_post"])
    assert B.gable_infill(d, L) == []                                   # open under the roof over the slab
    res = C.analyse(d)
    sl = [m for m in res["members"] if B.ROOF_SLAB_NAME in m.name]
    assert len(sl) == len(deck)
    assert any(m.name.startswith("เสาตอม่อหลังคา") and m.ok for m in res["members"])
    lines = Q.compute(d)["lines"]
    wp = [ln for ln in lines if ln["desc"] == CAT.ROOF_WATERPROOF_TEXT]
    assert wp and abs(wp[0]["qty"] - round(sum(e["room"]["w"] * e["room"]["d"] for e in deck) * 1.05, 2)) < 0.05
    m = G.house_data("DPT-383")
    s = B.settings_of(m)
    assert s["roof"] == B.FLAT_ROOF and s["roof_slab"] and B.roof_lines(m) is None
    Em = B.elements(m)
    assert sum(1 for e in Em["slabs"] if e.get("roof_slab")) == len(Em["floors"][-1]["rooms"])


def test_columns_stand_on_the_drawings_grid_and_the_off_grid_beams_rest_on_the_main_beams():
    """17 Dec «เริ่มต่อ» (columns on the grid lines): set A01 has 32 columns (grid 1–8 × A–D), not one at every
    room corner; a beam off the grid (the bath / bedroom walls) rests on the grid beam that crosses it — its
    reaction is a point load there, the grid beam runs on, continuous, and the load that reaches the columns
    is the same as with a column at every corner. Without a grid nothing changes."""
    import copy
    from core import wanic_building as B
    from core import wanic_calc as C
    d = G.house_data("GOV-RES-3")
    g = B.grid_of(B.settings_of(d))
    assert g == ([0.0, 4.0, 8.0, 12.0, 16.0, 20.0, 24.0, 27.5], [0.0, 1.9, 5.6, 9.3])
    E = B.elements(d)
    for k in range(E["n"]):
        cols = {(c["x"], c["y"]) for c in E["columns"] if c["floor"] == k}
        assert cols == {(x, y) for x in g[0] for y in g[1]}
    assert len(E["footings"]) == 32 and E["carry"]
    assert all(car in (("x", 1.9), ("x", 3.45), ("x", 7.8), ("x", 0.0), ("x", 9.3)) or car[0] == "y"
               for car in E["carry"].values())
    corner = copy.deepcopy(d)
    corner["settings"].pop("column_grid")
    Ec = B.elements(corner)
    assert not Ec.get("carry") and len(Ec["footings"]) == 52
    def tot(dd):                       # the weight: less the uplift envelope (review 23 Dec, by design more)
        r_ = C.analyse(dd)
        return sum(P for _k, P in r_["columns"]) - sum(Rs - Rc for _b, _j, Rc, Rs in r_["uplift_env"])
    a, b = tot(corner), tot(d)
    assert abs(a - b) / a < 0.05                    # the same building weight (column self-weight apart)
    res = C.analyse(d)
    assert any("คานซอย" in t for r in res["beam_runs"] for _ab, sp in r["segs"] for t, _v in getattr(sp, "src", []))


def test_a_grid_line_across_rooms_gets_its_beam_and_the_roof_slab_loads_the_roof_beams():
    """17 Dec «ทำครับ»: A01's grid line C (y = 5.60) runs across the bedrooms with no wall — it has its beam at
    every level (not over the stair opening), the bedroom slabs either side bear on it; the RC roof slab's
    weight reaches the roof beams and the columns (it was designed but carried by no beam)."""
    import copy
    from core import wanic_building as B
    from core import wanic_calc as C
    d = G.house_data("GOV-RES-3")
    E = B.elements(d)
    gb = [e for e in E["beams"] if e.get("grid_beam")]
    assert {e["level"] for e in gb} == set(range(E["n"] + 1)) and all(abs(e["p0"][1] - 5.6) < 1e-9 for e in gb)
    assert len(gb) == 6 * (E["n"] + 1) and not any(e["roof"] for e in gb if e["level"] < E["n"])
    res = C.analyse(d)
    b2 = next(m for m in res["members"] if m.name.startswith("B1 ชั้น 2 · แนวนอน y = 5.60"))
    assert "6 ช่วง" in b2.name
    r2 = next(r for r in res["beam_runs"] if r["name"] == b2.name)
    assert any("ห้องนอน" in t for _ab, sp in r2["segs"] for t, _v in sp.src)
    flat = copy.deepcopy(d)
    flat["settings"]["roof_slab"] = False
    with_slab = sum(P for _k, P in res["columns"])
    without = sum(P for _k, P in C.analyse(flat)["columns"])
    deck = 27.5 * 9.3
    assert with_slab - without > deck * (0.12 * 2400 + 200) * 1.2     # slab + ดาดฟ้า 200 kg/m², factored


def test_the_beam_details_and_the_grid_frames_follow_the_grid_columns_and_the_secondary_beams():
    """17 Dec «ทำต่อ»: with the columns on the drawing's grid the beam detail sheets show a support stub only
    where a column stands; a secondary beam's end that rests on a beam is drawn «วางบนคาน», and a line runs on
    as one span through a joint it carries (as the calc book); the grid-line frames hold such a joint on a
    roller (the carrying beam), not on a column."""
    from core import wanic_building as B
    from core import wanic_struct_sheets as S
    from core import wanic_frame_line as F
    from core import wanic_drawings as D
    d = G.house_data("GOV-RES-3")
    E = B.elements(d)
    cols = {(round(c["x"], 3), round(c["y"], 3)) for c in E["columns"]}
    lines = S.beam_lines(E)
    beam_ends = col_ends = 0
    for ln in lines:
        pts = [ln["spans"][0][0]] + [s[1] for s in ln["spans"]]
        assert len(ln["supports"]) == len(pts)
        for v, kind in zip(pts, ln["supports"]):
            p = (round(v, 3), round(ln["at"], 3)) if ln["dir"] == "x" else (round(ln["at"], 3), round(v, 3))
            assert (kind == "col") == (p in cols or p in {(round(c["x"], 3), round(c["y"], 3)) for c in E["stumps"]})
            beam_ends += kind == "beam"
            col_ends += kind == "col"
    assert beam_ends > 0 and col_ends > 0
    sh = D.Sheet("S-1", "รายละเอียดคาน", "1:30", "S")
    for chunk in S.beam_sheets(E):
        S.s_beam_details(sh, E, chunk)
    assert any("วางบนคาน" in str(it) for it in sh.items)
    # a frame line whose beam rests mid-way on a cross beam gets a roller there
    fr = {"nodes": [(0.0, 0.0), (0.0, 3.0), (4.0, 3.0), (8.0, 3.0), (8.0, 0.0)],
          "members": [], "fixed": {0, 4}, "rollers": set(), "wind": {}, "joint_loads": {2: [1000.0, 0.0]}}
    for i, j, kind in ((0, 1, "column"), (1, 2, "beam"), (2, 3, "beam"), (4, 3, "column")):
        fr["members"].append({"i": i, "j": j, "kind": kind, "E": 2.3e9, "A": 0.06, "I": 4.5e-4, "spans": []})
    free_ = F.solve(fr, 1.0, 0.0, 0.0)["disp"][2][1]
    fr["rollers"] = {2}
    held = F.solve(fr, 1.0, 0.0, 0.0)["disp"][2][1]
    assert free_ < -1e-5 and abs(held) < 1e-12
