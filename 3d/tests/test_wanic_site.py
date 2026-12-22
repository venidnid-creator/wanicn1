# SPDX-License-Identifier: GPL-3.0-or-later
"""ผังบริเวณจากหมุดโฉนด (owner, 1 Dec): area in ไร่-งาน-วา, setbacks to every edge, the fence on the
pegs with its gate on the road, the site plan's tables."""
import math

import pytest

from core import wanic_building as B
from core import wanic_drawings as D
from core import wanic_fence as FE
from core import wanic_site as SI

E0, N0 = 700120.0, 1520040.0
PEGS = [("ส.1", E0, N0), ("ส.2", E0 + 52.0, N0 + 1.5), ("ส.3", E0 + 60.5, N0 - 14.0), ("ส.4", E0 + 3.5, N0 - 17.0)]


def _data(fence="steel", rot=3.0):
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4), dict(name="ห้องนั่งเล่น", x=4, y=0, w=5, d=4)]
    d["settings"]["fence"] = fence
    d["drawing_info"] = {"site_lot": {"pts": [[e, n] for _, e, n in PEGS], "names": [p[0] for p in PEGS],
                                      "origin": [E0 + 4.5, N0 - 15.0], "rot": rot, "road_edge": 3, "road_w": 6.0}}
    return d


def test_area_in_rai_ngan_wa():
    assert SI.rai_ngan_wa(1600 + 400 * 2 + 4 * 24.8) == (1, 2, 24.8)
    c = SI.checks(_data())
    assert c["lot_area"] == pytest.approx(899.125, abs=0.01)
    assert c["rng"] == (0, 2, 24.8)


def test_setback_to_every_edge_and_the_two_metre_rule():
    c = SI.checks(_data())
    assert c["inside"]
    d = [round(e["dist"], 2) for e in c["edges"]]
    assert len(d) == 4 and c["edges"][3]["road"]
    side = c["edges"][2]                                  # ส.3-ส.4: 1.94 m from the rear wall
    assert side["dist"] < 2.0 and not side["ok"]
    assert c["edges"][0]["ok"]


def test_survey_to_building_and_back():
    s = SI.site_of(_data())
    for p in s["pts"]:
        q = SI.to_survey(s, SI.to_building(s, p))
        assert q == pytest.approx(p)


def test_the_fence_follows_the_pegs_and_the_gate_is_on_the_road():
    d = _data()
    fc = FE.fence_of(d)
    lot = SI.lot_of(d)
    total = sum(math.dist(a, b) for a, b in fc["runs"]) + math.dist(*fc["gate_seg"])
    perim = sum(math.dist(lot[i], lot[(i + 1) % 4]) for i in range(4))
    assert total == pytest.approx(perim, abs=0.01)
    ga, gb = fc["gate_seg"]
    ra, rb = lot[3], lot[0]
    for g in (ga, gb):                                    # on the road edge
        assert SI._seg_dist(g, ra, rb)[0] < 1e-6
    assert FE.quantities(fc)["gate_w"] == pytest.approx(4.0)
    assert FE.members(d)                                   # the 3-D builds


def test_pegs_pasted_from_a_survey():
    t = "ส.1 700120.000 1520040.000\n700172,1520041.5\n\nหมุด ก  700180.5\t1520026"
    p = SI.parse_pegs(t)
    assert [x[0] for x in p] == ["ส.1", "หมุด 2", "หมุด ก"]
    assert p[1][1:] == (700172.0, 1520041.5)


def test_the_site_plan_draws_the_deed():
    d = _data()
    sheets = D.build_set(d, {"project": "t"}, ("A",))
    sh = next(s for s in sheets if s.title.startswith("ผังบริเวณ"))
    t = " ".join(sh.texts())
    assert "เนื้อที่ดิน 0 ไร่ 2 งาน 24.8 ตารางวา" in t
    assert "700,172.000" in t and "ส.4-ส.1 ถนน" in t
    assert "(น้อยกว่า 2.00)" in t


def test_without_pegs_the_old_site_plan():
    d = _data()
    d["drawing_info"] = {}
    assert SI.lot_of(d) is None and "gate_seg" not in (FE.fence_of(d) or {})


def test_lot_by_sides_by_area_and_the_building_placed():
    """Owner, 2 Dec (the site-plan workflow of his video): a lot from its sides (closed by the compass rule) or
    from the deed's area and a shape, fitted to the deed's area; the building set back from the road."""
    sides = [(20, 90), (30, 0), (20, 270), (30.05, 180)]
    p = SI.lot_from_sides(sides)
    assert len(p) == 4 and SI.misclosure(sides) == pytest.approx(0.05)
    assert abs(SI.area(SI.fit_area(p, 640.0))) == pytest.approx(640.0)
    A = SI.area_of_rnw(0, 1, 60)
    assert A == pytest.approx(640.0)
    for shp in SI.SHAPES:
        assert abs(SI.area(SI.lot_from_area(A, shp, 16.0))) == pytest.approx(A)
    lot = [(0, 0), (20, 0), (20, 30), (0, 30)]
    o, r = SI.place(lot, 0, (0, 0, 9, 9), 3.0, 2.0)
    assert o == pytest.approx((2.0, 3.0)) and r == pytest.approx(0.0)
    o, r = SI.place(lot, 3, (0, 0, 9, 9), 4.0, 1.0)            # the road on the west side
    s = {"origin": o, "rot": r}
    q = SI.to_survey(s, (0.0, 0.0))
    assert q[0] == pytest.approx(4.0)                        # 4 m in from the west road line
    assert SI.parse_bearing("90 30 00") == pytest.approx(90.5)


def test_pegs_traced_on_the_deed_photo_and_named_with_numbers():
    """Owner, 2 Dec: clicked on the deed's photo — scaled by the first side, turned to the deed's north."""
    px = [(100, 500), (300, 500), (300, 200), (100, 200)]
    p = SI.from_image(px, 20.0, 0.0)
    assert p[1] == pytest.approx((20.0, 0.0)) and abs(SI.area(p)) == pytest.approx(600.0)
    q = SI.from_image(px, 20.0, 90.0)                       # the deed's north to the photo's right
    assert q[1][0] == pytest.approx(0.0, abs=1e-9) and q[1][1] == pytest.approx(20.0)
    assert [n for n, _e, _n in SI.parse_pegs("หมุด 1 0 0\nหมุด 2 10 0\nหมุด 3 10 5")] == ["หมุด 1", "หมุด 2", "หมุด 3"]


def test_landsmaps_box_is_read_and_the_law_sets_the_setbacks():
    """Owner, 2 Dec: โฉนด → LandsMaps (จังหวัด อำเภอ เลขที่) → ไร่-งาน-ตร.ว. → ผังบริเวณ ระยะร่นตามกฎหมาย."""
    from core import wanic_site as S
    box = ("เลขโฉนดที่ดิน xxxx11\nหน้าสำรวจ xxxx46\nเลขที่ดิน xxxx22\nระวาง 4625 I 2214-12 (1000)\n"
           "ตำบล โคกกลอย\nอำเภอ ตะกั่วทุ่ง\nจังหวัด พังงา\nเนื้อที่ ๐ ไร่ ๒ งาน ๓๘.๑ ตารางวา\n"
           "ราคาประเมินที่ดิน 1,500 บาทต่อตารางวา\nพิกัดแปลง 8.27704228,98.30632710")
    info = S.parse_landsmaps(box)
    assert info["rnw"] == (0, 2, 38.1) and abs(info["area"] - 952.4) < 1e-6
    assert (info["amphoe"], info["province"], info["tambon"]) == ("ตะกั่วทุ่ง", "พังงา", "โคกกลอย")
    assert info["latlon"] == (8.27704228, 98.3063271) and info["price"] == 1500.0
    assert S.landsmaps_query("พังงา", "ตะกั่วทุ่ง", "3630") == "พังงา ตะกั่วทุ่ง 3630"
    lot = S.fit_area(S.lot_from_area(500.0, "rect"), info["area"])
    assert abs(abs(S.area(lot)) - 952.4) < 1e-3
    assert S.road_setback(4.0)[0] == 1.0 and S.road_setback(8.0)[0] == 0.0
    law = S.legal_setbacks(4.0)
    assert law["front"] == 2.0 and law["side"] == 2.0
    assert S.legal_setbacks(4.0, tall=True)["side"] == 3.0


def test_a_narrow_lot_puts_the_building_where_every_side_keeps_two_metres():
    """The deed of the owner's video (โฉนด 3630, 0-2-38.1): 7.67 m at the road, wider inside — a house 5 m
    wide goes in until both sides keep 2.00 m, the nearest such place to the road."""
    from core import wanic_site as S
    lot = [(0.0, 0.0), (103.369, 24.915), (103.369, 14.207), (1.68, -7.488)]
    r = S.legal_place(lot, 3, (0, 0, 5, 8), 2.0, 2.0)
    assert r["ok"] and r["side"] >= 2.0 - 1e-6 and r["road"] >= 2.0 - 1e-6
    ins, dr, ds = S.clearances(lot, 3, (0, 0, 5, 8), r["front"] - 0.5, r["left"])
    assert not (ins and ds >= 2.0)                       # half a metre nearer the road would not pass
    wide = [(0, 0), (20, 0), (20, 30), (0, 30)]
    assert S.legal_place(wide, 0, (0, 0, 8, 10), 2.0, 2.0)["front"] == 2.0


def test_setbacks_follow_ministerial_regulation_55_as_amended_to_68():
    """owner 16 Dec (กฎกระทรวงฉบับที่ 55 แก้ไขถึงฉบับที่ 68): ข้อ 41 ถนน < 6 ม. ห่างกึ่งกลาง 3 ม.; อาคารสูงเกิน
    2 ชั้น/8 ม. หรืออาคารแถว: ถนน < 10 ม. ห่างกึ่งกลาง 6 ม., 10–20 ม. 1/10 ของความกว้าง, > 20 ม. 2 ม.;
    ข้อ 42 แหล่งน้ำ 3 / 6 / 12 ม.; ข้อ 36 บ้านแถว หน้า 3 ม. หลัง 2 ม.; ข้อ 44 สูงไม่เกิน 2 เท่าของระยะถึงเขตถนน
    ฝั่งตรงข้าม; ข้อ 33 ที่ว่าง ≥ 30 % ของพื้นที่ชั้นที่มากที่สุด."""
    from core import wanic_site as S
    assert abs(S.road_setback(5.0)[0] - 0.5) < 1e-9
    assert S.road_setback(6.0)[0] == 0.0 and S.road_setback(6.0, big=True)[0] == 3.0
    assert S.road_setback(4.0, big=True)[0] == 4.0
    assert abs(S.road_setback(15.0, big=True)[0] - 1.5) < 1e-9 and S.road_setback(30.0, big=True)[0] == 2.0
    assert S.is_big(3, 9.0) and S.is_big(2, 8.5) and not S.is_big(2, 6.0) and S.is_big(1, 3.0, row=True)
    assert [S.water_setback(w)[0] for w in (5.0, 12.0)] == [3.0, 6.0] and S.water_setback(0, True)[0] == 12.0
    law = S.legal_setbacks(8.0, row=True, water_w=8.0)
    assert law["front"] == 3.0 and law["back"] == 2.0 and law["water"] == 3.0
    assert any("ข้อ 36" in t for t in law["notes"]) and any("ข้อ 42" in t for t in law["notes"])
    assert S.height_limit(2.0, 4.0) == 12.0


def test_the_lot_dialog_takes_a_public_water_and_a_row_house_gets_its_setbacks(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from core import wanic_house_gallery as G
    from plugins.wanic_building import BuildingPanel, SiteLotDialog
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    panel._write(G.house_data("WANICNSURVEY-ROW3-1-001"))
    dlg = SiteLotDialog(panel, {"mode": "pegs", "pegs_text": "0 0\n30 0\n30 30\n0 30", "road_w": 8.0})
    dlg.water_edge.setValue(3)
    dlg.water_w.setValue(12.0)
    dlg._legal_setbacks()
    txt = dlg.lm_msg.text()
    assert "ข้อ 41 (2)" in txt and "ข้อ 36" in txt and "ข้อ 42" in txt and "6.00 ม." in txt
    v = dlg.result_lot()
    assert v["water_edge"] == 2 and v["water_w"] == 12.0 and v["water_large"] is False
