# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Review 23 Dec: «แก้ไขให้ผ่าน» also fixes the detailing checks of step 8
(«ตรวจเหล็กเบอร์ PC1 ✗» while the fix said nothing failed), and a door on an
inner wall opens into the room it serves."""
from __future__ import annotations

import math

from core import wanic_autodesign as AU
from core import wanic_building as B
from core import wanic_opening_sym as OS
from core import wanic_rc as R


def _house():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนั่งเล่น", x=0, y=0, w=5, d=4),
                  dict(id="r2", name="ห้องนอน", x=0, y=4, w=5, d=4)]
    return d


def test_a_crowded_stump_is_failing_and_the_fix_makes_it_pass():
    d = _house()
    lib = dict(d.get("library") or {})
    pc = dict(B.library_of(d)["PC1"], b=0.25, h=0.25, main="12-DB12")
    lib["PC1"] = pc
    d["library"] = lib
    assert not R.check("PC1", pc).ok                 # 3.7 cm between the bars, 4 cm the least
    assert "PC1" in AU.detail_failing(d)
    lines = AU.detail_fix(d)
    assert any(w.startswith("PC1 ") for w in lines)
    new = B.library_of(d)["PC1"]
    assert R.check("PC1", new).ok
    # never weaker: the same steel or more
    a0, a1 = R.parse_bar("12-DB12"), R.parse_bar(new["main"])
    assert a1.n * a1.area >= a0.n * a0.area - 1e-9
    assert "PC1" not in AU.detail_failing(d)


def test_an_inner_door_opens_into_the_bedroom_not_the_hall():
    rooms = [{"x": 0, "y": 0, "w": 6, "d": 2, "name": "โถงทางเดิน"},
             {"x": 0, "y": 2, "w": 3, "d": 3, "name": "ห้องนอน"}]
    n = OS.into_side((0.5, 2.0), (1.5, 2.0), rooms)
    assert n[1] > 0                                    # +y: into the bedroom


def test_an_unpriced_bill_says_so_on_the_pr4_and_the_summary():
    from core import wanic_quantities as Q
    from core import wanic_takeoff as T
    res = {"missing": 204, "lines": [{}] * 230}
    w = T.missing_word(res)
    assert "204" in w and "230" in w and "ยังไม่ใช่ราคากลาง" in w
    assert T.missing_word({"missing": 0, "lines": []}) == ""
    notes = Q.parts_notes([("อาคารหลัก", res), ("โรงจอดรถ", {"missing": 0})])
    assert len(notes) == 1 and "อาคารหลัก" in notes[0]
    assert notes[0] in Q.parts_summary_csv([("อาคารหลัก", 1.0, 2.0, 3.0, 1.3, 3.9)], "", notes)


def test_the_pool_has_no_steps_in_the_water_a_depth_mark_rescue_gear_and_the_grid_goes_round_it():
    """Owner 23 Dec: the grid lines off the pool, the depth written, rescue gear, nothing standing in the water."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_gridlines as GL
    from core import wanic_house_gallery as G
    from core import wanic_pool as PL
    d = G.house_data("WANICNSURVEY-POOL3-2-002")
    L = PL.layout(d)
    assert L is not None
    names = [g.name for g in PL.members(d)]
    assert any(n.startswith("ตัวเลขบอกความลึก 1.40 M") for n in names)
    assert any(n.startswith("อุปกรณ์ช่วยชีวิต") for n in names)
    assert not any("ขั้นบันไดลงสระ" in n for n in names)
    q = PL.quantities(d)
    assert q["equip"]["ring"] == 1 and q["equip"]["hook"] == 1 and "conc_steps" not in q
    x0, y0, W, D = L["x0"], L["y0"], L["W"], L["D"]
    for g in PL.members(d):
        if g.name.startswith(("อุปกรณ์ช่วยชีวิต", "ฝักบัว")):
            assert not any(x0 < v.position.x() < x0 + W and y0 < v.position.y() < y0 + D for v in g.mesh.vertices)
    dx0, dy0, dx1, dy1 = L["deck"]
    for g in GL.members(d):
        assert not any(dx0 + 0.05 < v.position.x() < dx1 - 0.05 and dy0 + 0.05 < v.position.y() < dy1 - 0.05
                       for v in g.mesh.vertices), g.name


def test_a_land_document_gives_the_pegs_the_area_and_the_pegs_in_the_model(tmp_path):
    """Owner, 23 Dec: «แนบเอกสารที่ดิน … สร้างหมุดโดยอ้างอิงจากเอกสาร และแสดง ไร่ - งาน - ตารางวา»; the peg is
    the four-quarter symbol, «เล็กกว่านี้ พอประมาณ»."""
    import pymupdf
    from core import wanic_landdoc as LD
    from core import wanic_site as SI
    pdf = tmp_path / "deed.pdf"
    doc = pymupdf.open()
    pg = doc.new_page()
    font = None
    for f_ in ("/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf", "fonts/Sarabun-Regular.ttf"):
        import os
        if os.path.exists(f_):
            font = f_
            break
    lines = ["โฉนดที่ดิน เลขที่ 6235 เลขที่ดิน 7455 หน้าสำรวจ 512",
             "เนื้อที่ 1 ไร่ 0 งาน 0 ตารางวา  พิกัด WGS84 โซน 47",
             "หมุดหลักเขต  E  N",
             "7455  500000.000  1500000.000", "5100  500040.000  1500000.000",
             "5243  500040.000  1500040.000", "7433  500000.000  1500040.000"]
    for i, t in enumerate(lines):
        if font:
            pg.insert_text((50, 60 + 20 * i), t, fontsize=11, fontfile=font, fontname="th")
        else:
            pg.insert_text((50, 60 + 20 * i), t, fontsize=11)
    doc.save(str(pdf))
    d = LD.read(str(pdf))
    assert [p[0] for p in d["pegs"]] == ["7455", "5100", "5243", "7433"]
    assert d["pegs"][1][1:] == (500040.0, 1500000.0)
    if font:
        assert d["rnw"] == (1, 0, 0.0) and d["fields"]["deed"] == "6235" and d["zone"] == 47
    s = LD.summary(d["pegs"], (1, 0, 0.0))
    assert abs(s["area"] - 1600.0) < 1e-6 and s["rnw"] == (1, 0, 0.0) and abs(s["diff_wa"]) < 1e-9
    rep = LD.report(d, d["pegs"])
    assert "1 ไร่ 0 งาน 0.0 ตารางวา" in rep
    # a text with a dash area and N before E
    t = LD.parse_text("เนื้อที่ 2-1-45.5 ไร่\nหมุด N E\nส.ข.1 1520040.000 700120.000")
    assert t["rnw"] == (2, 1, 45.5) and t["pegs"] == [("ส.ข.1", 700120.0, 1520040.0)]
    assert abs(SI.area_of_rnw(2, 1, 45.5) - (3200 + 400 + 182.0)) < 1e-9
    # the pegs in the model: four quarters each (two black), on the ground, the size as asked
    loc = LD.local(d["pegs"])
    assert loc[0][1:] == (0.0, 0.0) and loc[2][1:] == (40.0, 40.0)
    gs = LD.groups(loc)
    names = [g.name for g in gs]
    assert names[1].startswith("หมุดหลักเขต 4") and "แนวเขตที่ดินตามเอกสาร" in names
    m = gs[1].mesh
    blacks = [f for f in m.faces if f.attrs.get("color") == LD.INK]
    assert len(m.faces) == 4 * 5 and len(blacks) == 4 * 3          # 2 black quarters + the ring, per peg
    xs = [v.position.x() for v in m.vertices]
    assert 0.25 <= LD.PEG_R <= 0.35 and max(xs) <= 40.0 + LD.PEG_R + 1e-6
    lab = [t for *_p, t in LD.labels(loc, d["pegs"], (1, 0, 0.0))]
    assert "7455" in lab and "ยาว 40.00 ม." in lab and any("เนื้อที่ 1 ไร่ 0 งาน 0.0 ตารางวา" in t for t in lab)


def test_the_survey_panel_reads_the_document_and_makes_the_pegs(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = tmp_path / "pegs.csv"
    p.write_text("หมุด,E,N\nA,0,0\nB,20,0\nC,20,20\nD,0,20\nเนื้อที่ 0 ไร่ 1 งาน 0 ตารางวา\n", encoding="utf-8")
    sp = SurveyPanel()
    assert any(sp.tabs.tabText(i) == "เอกสารที่ดิน → หมุด" for i in range(sp.tabs.count()))
    sp.landdoc_load(str(p))
    assert [r[0] for r in sp.landdoc_pegs()] == ["A", "B", "C", "D"]
    assert sp.landdoc_rnw() == (0, 1, 0.0)
    assert "เนื้อที่จากพิกัดหมุด 400.00 ตร.ม. = 0 ไร่ 1 งาน 0.0 ตารางวา" in sp.ld_out.toPlainText()
    gs = sp.landdoc_make()
    assert len(gs) == 3 and gs[0].ext["wanic_landdoc"]["pegs"][1] == ["B", 20.0, 0.0]


def test_the_site_plan_draws_the_peg_symbol():
    from core import wanic_drawings as D
    sh = D.Sheet("A-00", "x")
    D.peg_symbol(sh, (10.0, 10.0))
    kinds = [it[0] for it in sh.items]
    assert kinds.count("fill") == 2 and kinds.count("circle") == 1 and kinds.count("line") == 2


def test_a_deed_sketch_clicked_becomes_pegs_and_a_land_surface_of_the_deed_area():
    """Owner, 23 Dec: «หลักฐานที่ดิน หมุด จำนวนเนื้อที่ ให้สร้างเป็นพื้นผิวตามหมุด» — the deed's back has the
    sketch and the peg numbers only; the clicked shape is scaled to the deed's area."""
    from core import wanic_landdoc as LD
    from core import wanic_site as SI
    px = [(100, 100), (300, 100), (300, 250), (100, 250)]          # a 4:3 parcel on the picture
    pegs = LD.from_trace(px, ["7455", "5100", "5243"], (1, 2, 0.0))
    assert [p[0] for p in pegs] == ["7455", "5100", "5243", "หมุด 4"]
    a = abs(SI.area([(e, n) for _m, e, n in pegs]))
    assert abs(a - 2400.0) < 0.05                                    # 1-2-00 = 2,400 m²
    assert abs(math.dist(pegs[0][1:], pegs[1][1:]) / math.dist(pegs[1][1:], pegs[2][1:]) - 4 / 3) < 1e-3
    assert pegs[2][2] < 0                                            # the picture's down is south
    by_scale = LD.from_trace(px, None, None, scale=4000, dpi=200)
    assert abs(by_scale[1][1] - 200 * 0.0254 / 200 * 4000) < 1e-3   # 200 px at 200 dpi, 1:4000 = 101.6 m
    gs = LD.groups(LD.local(pegs))
    land = next(g for g in gs if g.name.startswith("ผิวที่ดินตามหมุด"))
    assert "1-2-0.0 ไร่" in land.name and len(land.mesh.faces) == 1
    assert land.ifc["class"] == "IfcSite"


def test_the_survey_panel_traces_the_sketch():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(1)
    pegs = sp.landdoc_trace([(0, 0), (20, 0), (20, 20), (0, 20)], ["A", "B", "C", "D"])
    assert [p[0] for p in pegs] == ["A", "B", "C", "D"] and abs(pegs[1][1] - 20.0) < 1e-3
    assert "0 ไร่ 1 งาน 0.0 ตารางวา" in sp.ld_out.toPlainText()
    assert len(sp.landdoc_make()) == 3


def test_a_lifting_support_takes_the_simple_span_reaction_and_the_ratios_say_what_governs():
    """Review 23 Dec ข.4: −146 / −934 kg were taken off the corner columns → the simple-span reaction; ข.5: the
    brace 41 %, the J-bolt 50 % — the percentage now says which check governs; ข.8: the stand-in Ss/S1."""
    from core import wanic_calc as C
    sp = [C.Span(4.9, 1000.0), C.Span(2.0, 100.0)]
    cont = C.solve_beam(sp).reactions
    simp = C.simple_reactions(sp)
    assert cont[-1] < 0 < simp[-1] and abs(sum(simp) - (4900 + 200)) < 1e-6
    m = C.Member("roof", "ค้ำยัน", "แรงอัด C = 185 กก.", "Pa = 5,377 กก.", 0.41, qty=185.0, qty_unit="กก.",
                 strength=185 / 5377)
    t = m.plain_text()
    assert "รับได้ ≈ 5,377 กก." in t and "คุมด้วยเกณฑ์อื่น" in t
    from core import wanic_lateral as LT
    assert "ss_assumed" in LT.params_of({})
