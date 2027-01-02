"""แบบบ้านตัวอย่าง (owner, 15 Dec «เลือกทรงหลังคา เลือกสไตล์ ตัวอย่างบ้านที่จะสร้าง … กดให้สร้างขึ้นทันที
โดยใส่ประตูหน้าต่าง ห้องน้ำ ห้องนอน ทางเดิน และอื่น ๆ ให้ครบ»)."""
from __future__ import annotations

import pytest

from core import wanic_building as B
from core import wanic_house_render as HR  # noqa: E402
from core import wanic_house_gallery as G


@pytest.mark.parametrize("code", list(G.SAMPLES))
def test_every_sample_is_a_complete_house_of_at_most_two_storeys(code):
    for style in G.STYLES:
        d = G.house_data(code, style)
        assert 1 <= len(d["floors"]) <= 2
        assert G.check(d) == [], (code, style, G.check(d))
        names = [r["name"] for f in d["floors"] for r in f["rooms"]]
        assert any(n.startswith("ห้องนอน") for n in names) and "ห้องน้ำ" in names
        assert G.HALL in names                                  # a corridor / hall to every room
        ops = [o for f in d["floors"] for o in f["openings"]]
        assert sum(o["type"] == "door" for o in ops) >= 5 and sum(o["type"] == "window" for o in ops) >= 5
        st = G.STYLES[style]
        # the style's own doors and windows from the catalogue
        styles = {o.get("style") for o in ops}
        assert st["inner"] in styles and st["bath"] in styles
        assert d["settings"]["tile_color"] == st["tile"]


def test_doors_sit_on_a_wall_both_rooms_share():
    d = G.house_data("H1", "modern")
    rooms = d["floors"][0]["rooms"]
    bath = [r for r in rooms if r["name"] == "ห้องน้ำ"]
    for r in bath:                                            # each bathroom has its own door
        assert any(o["type"] == "door" and o["style"] == "D3" and (
            abs(o["x"] - r["x"]) < 1e-6 or abs(o["x"] - r["x"] - r["w"]) < 1e-6 or
            abs(o["y"] - r["y"]) < 1e-6 or abs(o["y"] - r["y"] - r["d"]) < 1e-6)
            for o in d["floors"][0]["openings"])
    front = [o for o in d["floors"][0]["openings"] if o.get("style") == G.STYLES["modern"]["front"]]
    assert front and front[0]["y"] == 1.5                     # the front door from the porch


def test_a_two_storey_sample_has_its_stair_in_the_stair_room():
    d = G.house_data("H3", "muji", "gable")
    st = d["floors"][0]["stairs"]
    assert len(st) == 1
    room = [r for r in d["floors"][0]["rooms"] if r["name"] == G.STAIR][0]
    lay = B.stair_layout(st[0], B.settings_of(d))
    xs = [p[0] for p in lay["rect"]]
    ys = [p[1] for p in lay["rect"]]
    assert room["x"] - 1e-6 <= min(xs) and max(xs) <= room["x"] + room["w"] + 1e-6
    assert room["y"] - 1e-6 <= min(ys) and max(ys) <= room["y"] + room["d"] + 1e-6
    assert lay["R"] <= 0.20 and lay["g"] >= 0.22               # กฎกระทรวง ฉบับที่ 55
    assert d["settings"]["roof"] == "gable"


@pytest.mark.parametrize("code,roof", [("H1", "hip"), ("H2", "mini4"), ("H3", "nordic"), ("H4", "thai")])
def test_the_sample_is_designed_to_pass(code, roof):
    d, rep = G.designed_house(code, "tropical", roof)
    assert rep["error"] is None
    assert rep["failing"] == [], [(m.name, round(m.ratio, 2)) for m in rep["failing"]]


def test_a_tall_king_post_gets_a_section_that_carries_it():
    """A 45° roof: the king post 4.75 m tall — KL/r over 200 on a C 100 — becomes a box tube."""
    from core import wanic_advice as AD
    from core import wanic_calc as C
    d = G.house_data("H2", "nordic", "nordic")
    d["settings"]["pitch"] = 45.0             # the ready-made house keeps its ridge low (owner 18 Dec); a user's 45°
    res = C.analyse(d)
    post = [m for m in res["members"] if m.name.startswith("ดั้ง")][0]
    assert not post.ok
    fx = AD.member_fix(res, d, post)
    assert fx["changes"].get("post")
    d["settings"].update(fx["changes"])
    post2 = [m for m in C.analyse(d)["members"] if m.name.startswith("ดั้ง")][0]
    assert post2.ok


def test_the_site_plan_and_the_picture_go_together_on_the_card():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    for code in G.SAMPLES:
        for roof in ("hip", "gable", "shed", "mini4", "thai", "manila", "double"):
            img = G.card_image(code, "classic", roof, (480, 210))
            assert img.width() == 480 and not img.isNull()
            # the left half is the plan (lawn green somewhere), the right half the picture (sky)
            left = img.pixelColor(4, 4)
            right = img.pixelColor(480 - 6, 4)
            assert left.green() > left.red() and right.blue() > right.red()


def test_the_panel_builds_the_chosen_house_at_once(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    assert panel.hg_sample.count() == len(G.SAMPLES) + 200 and panel.hg_style.count() == len(G.STYLES)
    panel.hg_style.setCurrentIndex(panel.hg_style.findData("muji"))
    assert panel.hg_roof.currentData() == "gable"            # the style brings its roof
    panel.hg_roof.setCurrentIndex(panel.hg_roof.findData("hip"))
    panel.hg_sample.setCurrentIndex(panel.hg_sample.findData("H3"))
    built = {}
    monkeypatch.setattr(panel, "build", lambda parts, incremental=False: built.setdefault("parts", parts))
    d = panel.build_sample_house()
    assert built["parts"] == ("structure", "roof")
    assert len(d["floors"]) == 2 and d["settings"]["roof"] == "hip"
    assert d["settings"]["tile_color"] == G.STYLES["muji"]["tile"]
    fx = [it for f in d["floors"] for it in f.get("fixtures") or []]
    assert len(fx) >= 10                                     # bathrooms, kitchen, beds … furnished
    assert d["floors"][0]["stairs"]


# ---------------------------------------------------------------------------
# the catalogue of 1,600 houses, the 3-D pictures of the four sides
# ---------------------------------------------------------------------------

from core import wanic_house_catalog as HC  # noqa: E402


def test_the_catalogue_has_100_houses_of_each_roof_family_and_storeys():
    c = HC.catalog()
    assert len(c) == 8 * 2 * 100 + 3 * 100 + 5 * 100 + 5 * 50 + sum(v[2] for v in HC.SET_FAMILIES.values()) + len(HC.UPOOL_BEDS)  # + the 20–21 Dec sets; + the rows of 2 / 3 / 4 units + the pool villas (16 Dec)
    for fam in HC.FAMILIES:
        for n in (1, 2):
            got = HC.codes(fam, n)
            assert len(got) == 100 and all(c[k]["storeys"] == n and len(c[k]["floors"]) == n for k in got)
            assert len({(str(c[k]["floors"]), c[k]["style"]) for k in got}) == 100     # 100 different houses
    assert {c[k]["roof"] for k in HC.codes("minimal")} == {"mini1", "mini2", "mini3", "mini4"}


def test_every_catalogue_house_is_complete_and_not_controlled_work_by_its_rooms():
    for code, e in HC.catalog().items():
        d = G.house_data(code)
        assert G.check(d) == [], code
        assert len(d["floors"]) <= 2 and float(d["settings"].get("floor_h", 3.0)) < 4.0
        for f in d["floors"]:
            for r in f["rooms"]:
                if r["name"] != HC.HALL:                 # a hall has the room corners of both sides along it
                    assert max(r["w"], r["d"]) <= HC.MAX_SIDE + 1e-6, (code, r)
        if len(d["floors"]) == 2:
            assert d["floors"][0]["stairs"]


@pytest.mark.parametrize("fam", list(HC.FAMILIES))
def test_a_house_of_each_family_designs_to_pass_and_is_not_controlled_work(fam):
    from core import wanic_calc_plans as CP
    for n in (1, 2):
        code = HC.codes(fam, n)[(len(fam) * 7 + n) % 100]
        d, rep = G.designed_house(code)
        assert not rep["error"] and not rep["failing"], (code, [m.name for m in rep["failing"]])
        cw = CP.control_work(d, rep["res"])
        assert not cw["controlled"], (code, cw["why"])


def test_four_sides_are_rendered_and_kept(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_RENDER_CACHE", str(tmp_path))
    from core import wanic_house_render as R
    d = G.house_data("WANICNSURVEY-SHED-1-001")
    got = R.cached("WANICNSURVEY-SHED-1-001", d, (160, 110), sides=True)
    assert [n for n, _i in got] == ["ด้านหน้า", "ด้านขวา", "ด้านหลัง", "ด้านซ้าย"]
    for _n, img in got:
        assert img.width() == 160 and not img.isNull()
        sky, lawn = img.pixelColor(80, 2), img.pixelColor(80, 108)
        assert sky.blue() > sky.red() and lawn.green() > lawn.red()
    assert got[0][1] != got[2][1]                            # the front is not the back
    assert len(list(tmp_path.iterdir())) == 4
    again = R.cached("WANICNSURVEY-SHED-1-001", d, (160, 110), sides=True)     # from the folder this time
    assert again[1][1].size() == got[1][1].size()


def test_the_panel_shows_the_four_sides_and_the_picker_pages(tmp_path, monkeypatch):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    monkeypatch.setenv("WANIC_RENDER_SYNC", "1")
    from core import wanic_house_render as R
    calls = []

    def fake(code, data, size=(480, 320), sides=False):
        calls.append(code)
        img = QImage(size[0], size[1], QImage.Format_ARGB32)
        img.fill(0xFF6699CC)
        return [(n, img) for n, _a in R.SIDES] if sides else img
    monkeypatch.setattr(R, "cached", fake)
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel, HousePicker
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    panel.choose_house("WANICNSURVEY-THAI-2-007")
    assert panel.hg_sample.currentData() == "WANICNSURVEY-THAI-2-007" and panel.hg_roof.currentData() == "thai"
    assert panel.hg_style.currentData() == HC.catalog()["WANICNSURVEY-THAI-2-007"]["style"]
    assert len(panel._hg_views) == 4 and all(b.isEnabled() for b in panel.hg_side_b)
    panel._house_side(2)
    assert panel.hg_side_b[2].isChecked() and not panel.hg_side_b[0].isChecked()
    panel.hg_floors.setCurrentIndex(panel.hg_floors.findData(1))
    assert all(c[0] == "H" and c in ("H1", "H2") or c.startswith("WANICNSURVEY-THAI-1-")
               for c in (panel.hg_sample.itemData(i) for i in range(panel.hg_sample.count())))
    panel.hg_car.setCurrentIndex(panel.hg_car.findData("2"))
    panel.hg_mirror.setChecked(True)
    d0 = G.house_data("WANICNSURVEY-THAI-2-007")
    d1 = G.house_data("WANICNSURVEY-THAI-2-007", **panel._house_extra())
    assert d1["settings"]["carport"] == "2"
    W = max(r["x"] + r["w"] for r in d0["floors"][0]["rooms"])
    assert sorted(round(W - r["x"] - r["w"], 2) for r in d0["floors"][0]["rooms"]) == \
        sorted(round(r["x"], 2) for r in d1["floors"][0]["rooms"])        # the plan left for right
    assert G.check(d1) == []
    sheet = panel.house_sheet(show=False)
    assert sheet.width() == 1400 * HR.SHEET_K and not sheet.isNull()      # drawn twice as sharp (16 Dec)
    dlg = HousePicker(panel, "modern", "thai", "WANICNSURVEY-THAI-2-007")
    assert dlg.fam.currentData() == "thai" and dlg.storeys.currentData() == 2
    assert dlg.page_l.text().startswith("หน้า 1/9") and len(dlg.buttons) == 12
    dlg._go(1)
    assert "WANICNSURVEY-THAI-2-013" in dlg.buttons and dlg.page_l.text().startswith("หน้า 2/9")
    dlg.fam.setCurrentIndex(dlg.fam.findData("minimal"))
    assert all(c.startswith("WANICNSURVEY-MINIMAL-2-") for c in dlg.buttons)
    dlg._pick("WANICNSURVEY-MINIMAL-2-003")
    panel.choose_house(dlg.code)
    assert panel.hg_roof.currentData() == HC.catalog()["WANICNSURVEY-MINIMAL-2-003"]["roof"]


def test_the_rough_budget_follows_the_area_like_the_owners_pictures():
    from core import wanic_house_render as R
    small = [c for c in HC.codes("gable", 1) if HC.catalog()[c]["carport"] == ""
             and G.summary(c)["area"] < 50][0]
    d = G.house_data(small)
    b = R.budget(d)
    assert 400_000 < b < 900_000                      # 0.6–0.7 ลบ. for 42–48 ตร.ม. in the owner's pictures


def test_plan_has_grid_and_sizes_in_mm():
    """Owner 15 Dec «แปลน ให้มีกริดลายบอกระยะด้วย … ความกว้าง ความยาวห้องกี่มิลลิเมตร»: the grid lines are the
    wall lines of the plan, the spans between them add up to the house, and the plan shows the red grid."""
    d = G.house_data("WANICNSURVEY-HIP-2-012")
    rooms = d["floors"][0]["rooms"]
    xs, ys = G.grid_lines(rooms)
    assert len(xs) >= 3 and len(ys) >= 3
    assert abs((xs[-1] - xs[0]) - (max(r["x"] + r["w"] for r in rooms) - min(r["x"] for r in rooms))) < 1e-6
    assert all(b - a > 0.30 for a, b in zip(xs, xs[1:])) and all(b - a > 0.30 for a, b in zip(ys, ys[1:]))
    img = G.plan_image("WANICNSURVEY-HIP-2-012", None, (420, 520))
    red = sum(1 for x in range(0, 420, 2) for y in range(0, 520, 2)
              if (lambda c: c.red() > 150 and c.green() < 90 and c.blue() < 90)(img.pixelColor(x, y)))
    assert red > 50


def test_furnished_plans_of_both_floors():
    """Owner 15 Dec «ในผังบริเวณ ชั้น 1 ชั้น 2 ใส่เฟอร์นิเจอร์ และอุปกรณ์ตามตัวอย่าง»: every room kind gets its
    pieces, the head wall has no door, and a two-storey house shows both floors in one picture."""
    from core import wanic_house_furnish as FU
    d = G.house_data("WANICNSURVEY-HIP-2-012")
    for fl in d["floors"]:
        for r in fl["rooms"]:
            dr = FU.doors_of(r, fl["openings"])
            side = FU.head_side(r, dr)
            assert side in dr
            if any(not v for v in dr.values()):
                assert not dr[side]
    one = G.plans_image("WANICNSURVEY-NORDIC-1-005", None, (240, 280))
    two = G.plans_image("WANICNSURVEY-HIP-2-012", None, (480, 280))
    assert one.width() == 240 and two.width() == 480
    # wood floors of the bedrooms are in the picture
    wood = sum(1 for x in range(0, 480, 3) for y in range(0, 280, 3)
               if (lambda c: 0.70 < c.redF() < 0.86 and 0.52 < c.greenF() < 0.68 and c.blueF() < 0.50)(two.pixelColor(x, y)))
    assert wood > 100


def test_heights_in_mm():
    """Owner 15 Dec «เพิ่มเติมให้มีความสูงด้วย»: the levels of each floor, the eave and the ridge."""
    from core import wanic_house_render as R
    lv = R.levels({"floor_h": 3.0, "floor_lift": 0.6}, 2, 9.524)
    assert [mm for _n, mm in lv] == [0, 600, 3600, 6600, 9524]


def test_sheet_says_the_price_depends_on_the_province():
    """Owner 15 Dec: «ราคาค่าก่อสร้างขึ้นอยู่กับราคาวัสดุและค่าแรงแต่ละจังหวัด» under the rough budget."""
    from core import wanic_house_render as R
    import inspect
    assert "แต่ละจังหวัด" in R.PRICE_NOTE and "PRICE_NOTE" in inspect.getsource(R.sheet)


def test_province_is_row_4_and_goes_into_the_design(monkeypatch):
    """Owner 16 Dec «เลือกจังหวัดที่สร้าง ในช่องที่ 4 ใต้ 3 และให้นำรายการคำนวณโครงสร้างของแต่ละจังหวัดเข้ามาใช้»."""
    from PySide6.QtWidgets import QApplication, QFormLayout, QLabel
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    form = panel.hg_prov.parentWidget().parentWidget().layout()
    assert isinstance(form, QFormLayout)
    rows = [form.itemAt(r, QFormLayout.LabelRole).widget().text() for r in range(form.rowCount())
            if form.itemAt(r, QFormLayout.LabelRole) and isinstance(form.itemAt(r, QFormLayout.LabelRole).widget(), QLabel)]
    assert rows == ["จังหวัดที่สร้าง", "ปรับเพิ่ม"]              # ขั้นที่ 2, its own box (owner 25 Dec «แยกเป็นสัดส่วน»)
    assert form.parentWidget().title().startswith("ขั้นที่ 2")
    outer = form.parentWidget().parentWidget().layout()
    boxes = [outer.itemAt(r, QFormLayout.SpanningRole).widget() for r in range(outer.rowCount())]
    assert boxes.index(panel.hg_box_a) < boxes.index(panel.hg_box_b) < boxes.index(form.parentWidget())
    # the box in use is framed and named in ขั้นที่ 3
    assert "จะสร้าง: <b>ก." in panel.hg_using.text() and "2E7D4F" in panel.hg_box_a.styleSheet()
    cb = panel.hg_pub["biz"]
    cb.setCurrentIndex(next(i for i in range(cb.count()) if cb.itemData(i)))
    assert "จะสร้าง: <b>ข." in panel.hg_using.text() and "2E7D4F" in panel.hg_box_b.styleSheet()
    assert "2E7D4F" not in panel.hg_box_a.styleSheet()
    panel.hg_sample.setCurrentIndex(1)
    assert "จะสร้าง: <b>ก." in panel.hg_using.text() and not cb.currentData()
    panel.hg_prov.setCurrentIndex(panel.hg_prov.findData("เชียงราย"))
    assert "บริเวณ 3" in panel.hg_prov_info.text() and "มยผ. 1311-50" in panel.hg_prov_info.text()
    monkeypatch.setattr(panel, "build", lambda parts, incremental=False: None)
    d = panel.build_sample_house()
    assert d["province"] == "เชียงราย" and "lateral" not in d


@pytest.mark.parametrize("prov", ["เชียงราย", "ภูเก็ต"])
def test_a_house_designed_for_the_province_passes_its_wind_and_earthquake(prov):
    from core import wanic_autodesign as AU
    from core import wanic_lateral as L
    d, rep = G.designed_house("WANICNSURVEY-HIP-2-001", province=prov)
    assert not rep["failing"] and L.wanted(d)
    assert AU.lateral_bad(d) == ([], [])


# ---------------------------------------------------------------------------
# บ้านแถว 2 / 3 / 4 คูหา (owner 16 Dec «หลังคาหลายๆ ทรง อย่าง 100 แบบ», «เปลี่ยนเป็นบ้านแถว»)
# ---------------------------------------------------------------------------

def test_rows_of_2_3_4_units_100_each_under_many_roofs():
    c = HC.catalog()
    for fam, (_t, units) in HC.ROW_FAMILIES.items():
        got = HC.codes(fam)
        assert len(got) == 100 and all(c[k]["units"] == units for k in got)
        assert len({c[k]["roof"] for k in got}) >= 10                       # every roof shape
        assert len({(str(c[k]["floors"]), c[k]["roof"], c[k]["style"]) for k in got}) == 100
        assert {c[k]["storeys"] for k in got} == {1, 2}


@pytest.mark.parametrize("code", ["WANICNSURVEY-ROW2-1-001", "WANICNSURVEY-ROW3-2-004", "WANICNSURVEY-ROW4-1-007"])
def test_a_row_has_a_front_door_and_stair_per_unit_and_nothing_on_a_party_wall(code):
    e = HC.catalog()[code]
    d = G.house_data(code)
    assert G.check(d) == []
    st = G.STYLES[e["style"]]
    g0 = d["floors"][0]
    spans = sorted({(min(r["x"] for r, u in zip(g0["rooms"], e["unit_of"][0]) if u == k),
                     max(r["x"] + r["w"] for r, u in zip(g0["rooms"], e["unit_of"][0]) if u == k))
                    for k in range(e["units"])})
    party = [a for a, _b in spans[1:]]
    for f in d["floors"]:
        assert not [o for o in f["openings"] if any(abs(o["x"] - x) < 1e-6 for x in party)]
    for a, b in spans:                                   # each unit its own front door
        assert any(o["type"] == "door" and o["style"] == st["front"] and a < o["x"] < b for o in g0["openings"])
    if e["storeys"] == 2:
        assert len(g0["stairs"]) == e["units"]


@pytest.mark.parametrize("code", ["WANICNSURVEY-ROW2-2-001", "WANICNSURVEY-ROW3-1-010", "WANICNSURVEY-ROW4-1-002"])
def test_a_row_designs_to_pass_and_is_not_controlled_work(code):
    from core import wanic_calc_plans as CP
    d, rep = G.designed_house(code)
    assert not rep["failing"], [(m.name, m.ratio) for m in rep["failing"]]
    assert not CP.control_work(d, rep["res"])["controlled"]


def test_sheet_says_the_cost_per_square_metre():
    """Owner 16 Dec «เพิ่มข้อความ ค่าก่อสร้าง ตารางเมตรละ....บาท»."""
    from core import wanic_house_render as R
    d1, d2 = G.house_data("WANICNSURVEY-NORDIC-1-005"), G.house_data("WANICNSURVEY-HIP-2-001")
    assert R.rate_text(d1) == "ค่าก่อสร้าง ตารางเมตรละ 14,000 บาท"
    assert R.rate_text(d2) == "ค่าก่อสร้าง ตารางเมตรละ 14,500 บาท"


def test_the_panel_lists_the_rows_by_kind(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    panel.hg_kind.setCurrentIndex(panel.hg_kind.findData("row3"))
    codes = [panel.hg_sample.itemData(i) for i in range(panel.hg_sample.count())]
    assert len(codes) == 100 and all(HC.catalog()[c]["units"] == 3 for c in codes)
    assert panel.hg_roof.currentData() == HC.catalog()[panel.hg_sample.currentData()]["roof"]
    panel.choose_house("WANICNSURVEY-ROW2-1-005")
    assert panel.hg_kind.currentData() == "row2" and panel.hg_sample.currentData() == "WANICNSURVEY-ROW2-1-005"


def test_every_room_of_every_catalogue_house_is_as_large_as_the_law_asks():
    """owner 16 Dec «ตรวจดูว่า แต่ละห้องที่สร้างขึ้นมา มีความกว้าง หรือ มีพื้นที่ ไม่น้อยกว่า พรบ.ควบคุมอาคาร และ
    กฎกระทรวง… เช่น ห้องนอน ต้องไม่น้อยกว่า 8 ตารางเมตร»: ห้องนอน ≥ 8 ตร.ม. กว้าง ≥ 2.50 ม., ห้องน้ำ ≥ 1.50 ตร.ม.
    กว้าง ≥ 0.90 ม. in all 1,900 plans; the doors and windows of a sample of each kind ≥ 10 % of the room."""
    from core import wanic_house_catalog as HC
    law = HC.ROOM_LAW
    for code, e in HC.catalog().items():
        for k, fl in enumerate(e["floors"]):
            for n, _x, _y, w, d in fl:
                if n.startswith("ห้องนอน"):
                    assert w * d >= law["bed_area"] - 1e-6 and min(w, d) >= law["bed_side"] - 1e-6, (code, k, n, w, d)
                if n.startswith("ห้องน้ำ"):
                    assert w * d >= law["bath_area"] - 1e-6 and min(w, d) >= law["bath_side"] - 1e-6, (code, k, w, d)
        if HC.is_row(code):
            W = max(x + w for _n, x, _y, w, _d in e["floors"][0])
            assert W / e["units"] >= law["row_front"] - 1e-6, code
    for code in ("H1", "H2", "H3", "H4", "WANICNSURVEY-HIP-1-041", "WANICNSURVEY-HIP-2-010",
                 "WANICNSURVEY-MINIMAL-1-055", "WANICNSURVEY-ROW2-1-003", "WANICNSURVEY-ROW2-2-005",
                 "WANICNSURVEY-ROW4-2-007"):
        assert G.room_law(G.house_data(code)) == [], code


def test_room_law_names_a_small_bedroom_and_the_precheck_warns():
    from core import wanic_precheck as PC
    d = G.house_data("H1")
    bed = next(r for r in d["floors"][0]["rooms"] if r["name"].startswith("ห้องนอน"))
    bed["w"], bed["d"] = 2.4, 3.0
    got = G.room_law(d)
    assert any("เล็กกว่า 8 ตร.ม." in p for p in got) and any("2.50 ม." in p for p in got), got
    d["settings"]["floor_h"] = 2.4
    assert any("ระยะดิ่ง" in p for p in G.room_law(d))
    rep = PC.check(d, built=False)
    it = next(i for i in rep.items if i.name.startswith("ขนาดห้องตามกฎกระทรวง"))
    assert not it.ok and "ไม่ถึงเกณฑ์" in it.note and rep.law
    assert not any("ขนาดห้อง" in m for m in rep.missing)          # a warning: the calculation is not blocked
    assert G.room_law_lines(G.house_data("H2"))[-1] == "ทุกห้องผ่านขนาดขั้นต่ำตามกฎหมาย"


# ---------------------------------------------------------------------------
# พูลวิลล่า 2–6 ห้องนอน (owner 16 Dec «… ไม่เกิน 2 ชั้น มาอย่างละ 100 หลัง หลังคา หลายๆ ทรง มีสระว่ายน้ำ
# มีอุปกรณ์ในสระว่ายน้ำ»)
# ---------------------------------------------------------------------------

def test_pool_villas_of_2_to_6_bedrooms_100_each_under_many_roofs():
    c = HC.catalog()
    for fam, (_t, beds) in HC.POOL_FAMILIES.items():
        got = HC.codes(fam)
        assert len(got) == 100 and all(c[k]["pool"] and HC.is_pool(k) and not HC.is_row(k) for k in got)
        assert all(G.summary_of(c[k])["bed"] == beds and c[k]["storeys"] in (1, 2) for k in got)
        assert len({c[k]["roof"] for k in got}) >= 10
        assert len({(str(c[k]["floors"]), c[k]["roof"], c[k]["style"]) for k in got}) == 100
        assert {c[k]["storeys"] for k in got} == {1, 2}
        assert all(HC.kind_of(k) == fam for k in got)


@pytest.mark.parametrize("code", ["WANICNSURVEY-POOL2-1-001", "WANICNSURVEY-POOL4-2-001",
                                  "WANICNSURVEY-POOL6-2-010"])
def test_a_pool_villa_has_its_pool_with_equipment_in_the_model_and_the_boq(code):
    from core import wanic_building as B
    from core import wanic_pool as PL
    from core import wanic_quantities as Q
    d = G.house_data(code)
    assert G.check(d) == [] and G.room_law(d) == []
    L = PL.layout(d)
    hy1 = max(r["y"] + r["d"] for r in d["floors"][0]["rooms"])
    assert L["y0"] >= hy1 + PL.GAP - 1e-6 and L["volume"] < PL.VOL_MAX
    assert all(ok for _w, ok, _t in PL.checks(d))
    # the sliding door of the dining room onto the deck
    assert any(o["style"] == "D10" and abs(o["y"] - hy1) < 1e-6 for o in d["floors"][0]["openings"])
    gs, count = B.build(d)
    kinds = {(g.ext or {}).get(B.EXT_KEY, {}).get("kind") for g in gs}
    assert {"pool", "pool_equip"} <= kinds and count["pool"] >= 8
    names = " ".join(g.name for g in gs)
    for part in ("น้ำในสระ", "อุปกรณ์ในสระ", "ระบบกรองและท่อสระ", "ลานสระไม้เทียม"):
        assert part in names
    lines = [ln["desc"] for ln in Q.compute(d)["lines"]]
    for desc, _k in PL.EQUIP:
        assert any(desc in x for x in lines), desc
    assert any("กระเบื้องโมเสค" in x for x in lines) and any("ผนังสระ คสล." in x for x in lines)


def test_a_pool_villa_designs_to_pass_and_is_not_controlled_work():
    from core import wanic_calc_plans as CP
    d, rep = G.designed_house("WANICNSURVEY-POOL5-2-003")
    assert not rep["failing"], [(m.name, m.ratio) for m in rep["failing"]]
    assert not CP.control_work(d, rep["res"])["controlled"]


def test_the_stairs_are_checked_by_the_law_too():
    d = G.house_data("WANICNSURVEY-POOL3-2-001")
    assert G.room_law(d) == []
    d["floors"][0]["stairs"][0]["w"] = 0.70
    assert any("ข้อ 23" in p for p in G.room_law(d))


def test_the_panel_lists_the_pool_villas_by_kind(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    panel = BuildingPanel(_App(Scene()))
    panel.hg_kind.setCurrentIndex(panel.hg_kind.findData("pool4"))
    codes = [panel.hg_sample.itemData(i) for i in range(panel.hg_sample.count())]
    assert len(codes) == 100 and all(HC.is_pool(c) for c in codes)
    assert panel.hg_kind.findText("บ้านแถว 2 คูหา") >= 0


def test_model_in_the_colours_of_its_picture():
    """Owner, 16 Dec «ภาพที่ออกมา ผมต้องการให้เหมือนกับรูปภาพต้นฉบับ ตอนเลือก … ทั้งประตู หน้าต่าง»: the built
    model of a sample house wears the colours of its render — white walls and black frames for โคโลเนียล."""
    from core import wanic_house_render as R
    d = G.house_data("WANICNSURVEY-HIP-1-020")
    s = B.settings_of(d)
    groups, _n = B.build(d, ("structure",))
    pal = R._palette(s, s["house_style"])
    seen = {}

    def walk(g, k=None):
        e = (g.ext or {}).get(B.EXT_KEY) if isinstance(getattr(g, "ext", None), dict) else None
        k = (e or {}).get("kind") or k
        if g.mesh is not None and k in ("wall", "window"):
            for f in g.mesh.faces:
                a = f.attrs or {}
                seen.setdefault(k, set()).add((tuple(round(c, 3) for c in a.get("color") or ()),
                                               a.get("opacity") is not None))
        for ch in g.children or []:
            walk(ch, k)
    for g in groups:
        walk(g)
    assert seen["wall"] == {(tuple(round(c, 3) for c in pal["wall"]), False)}
    frames = {c for c, glass in seen["window"] if not glass}
    assert frames == {tuple(round(c, 3) for c in pal["frame"])}
    assert {c for c, glass in seen["window"] if glass} == {G.GLASS}
    plain = B.default_data()                            # a house the user draws keeps its own colours
    assert G.paint_model(B.build(plain, ("structure",))[0], B.settings_of(plain)) == 0


def test_the_panel_shows_two_sections_through_a_bathroom(monkeypatch):
    """Owner, 16 Dec «เพิ่มปุ่มรูปตัดอาคารให้ตัดผ่านห้องน้ำและให้แสดงรูปตัดอาคาร อย่างน้อย ให้เห็น 2 รูป»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    from core import wanic_drawings as D
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    d = G.house_data("WANICNSURVEY-HIP-1-020")
    sh = D.build_sections(d)[0]
    texts = " ".join(sh.texts())
    assert "รูปตัด ก-ก (ตัดผ่านห้องน้ำ)" in texts and "รูปตัด ข-ข" in texts
    panel = BuildingPanel(_App(Scene()))
    i = panel.hg_sample.findData("WANICNSURVEY-HIP-1-020")
    if i >= 0:
        panel.hg_sample.setCurrentIndex(i)
    assert len(panel.hg_cut_bs) == 2
    img = panel._house_sections(0)                     # a 3-D cut-away, not the drawing sheet
    assert img is not None and (img.width(), img.height()) == (900, 600)
    assert panel.hg_cut_bs[0].isChecked() and not panel.hg_cut_bs[1].isChecked()
    assert not any(b.isChecked() for b in panel.hg_side_b)
    assert panel.hg_preview.pixmap() is not None and not panel.hg_preview.pixmap().isNull()
    img2 = panel._house_sections(1)
    assert img2 is not None and img2 is not img and panel.hg_cut_bs[1].isChecked()
    panel._house_side(1)                                # a side again: the section buttons let go
    assert not any(b.isChecked() for b in panel.hg_cut_bs) and panel.hg_side_b[1].isChecked()
    assert panel._house_sections_big() is not None


def test_cut_away_through_the_bathroom():
    """The first cut passes through a bathroom; the second through a room, not the corridor; both pictures
    show what is inside (fixtures and furniture) and the cut drops the faces on the eye's side."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import numpy as np
    from core import wanic_building as B
    from core import wanic_house_render as HR
    d = G.house_data("WANICNSURVEY-HIP-1-020")
    cuts = HR.section_cuts(d)
    assert [c["title"] for c in cuts] == list(HR.CUT_TITLES)
    rooms = B.elements(d)["floors"][0]["rooms"]

    def crossed(c):
        ax = c["axis"]
        return [r for r in rooms if (float(r[ax]) <= c["at"] <= float(r[ax]) + float(r["w" if ax == "x" else "d"]))]
    assert any(B.is_wet(r) for r in crossed(cuts[0]))
    assert all(r["name"] != "โถงทางเดิน" for r in crossed(cuts[1]))
    sq = np.array([[0, 0, 0], [2, 0, 0], [2, 0, 1], [0, 0, 1]], float)     # a wall across the cut
    faces, lines = HR._cut_faces([(sq, [], (1, 1, 1), np.array([0, 1.0, 0]))], 0, 1.0, 1.0)
    assert faces and float(np.min(faces[0][0][:, 0])) >= 1.0 - 1e-9 and lines
    views = HR.section_views(d, (300, 200))
    assert len(views) == 2 and all(img.width() == 300 for _t, img in views)


def test_the_septic_tank_keeps_3_m_from_the_pool():
    """owner 16 Dec «ขยับสระออกมาอีก อย่าให้ทับกับถังบำบัดน้ำเสีย … ให้ห่างจากสระไม่น้อยกว่า 3 เมตร … ทุกอาคารที่มีสระ»:
    the tank (and the grease trap) at least 3 m from the pool's coping and its pit, in every pool house."""
    from core import wanic_mep as M
    got = []
    orig = M.tank_spot

    def spy(*a, **k):
        r = orig(*a, **k)
        got.append((r, a[3], k.get("r", a[4] if len(a) > 4 else M.TANK_R)))
        return r
    pools = [c for c in HC.codes() if HC.is_pool(c)]
    assert pools
    for code in pools[::25]:
        got.clear()
        d = G.house_data(code)
        E = B.elements(d)
        M.tank_spot = spy
        try:
            M.install_members(d, E, M.plan(d, E))
        finally:
            M.tank_spot = orig
        assert got and M.pool_keepout(d) is not None, code
        for pt, keep, r in got:
            assert M.clear_of_pool(pt, r, keep), (code, pt, keep)
    # the rule itself: 2.9 m from the edge fails, 3.0 m passes
    keep = (0.0, 0.0, 4.0, 8.0)
    assert not M.clear_of_pool((4.0 + 2.9 + M.TANK_R, 4.0), M.TANK_R, keep)
    assert M.clear_of_pool((4.0 + 3.0 + M.TANK_R, 4.0), M.TANK_R, keep)


def test_public_access_lines():
    """อารยสถาปัตย์ในอาคารสาธารณะ: ทางลาด 1:12 ถึงพื้นอาคาร ห้องน้ำผู้พิการมีวงหมุน ø 1.50 ม. และประตู ≥ 0.90 ม."""
    from core import wanic_house_gallery as G
    d = G.house_data("GOV-SAO-1")
    lines = G.access_lines(d)
    assert any("1:12" in t and "8.40" in t for t in lines)
    assert not any("ห้องน้ำสำหรับผู้พิการ" in t for t in lines)       # its door is 0.90, the room 2.00 m wide
    assert any("ไม่มีห้องน้ำสำหรับผู้พิการ" in t for t in G.access_lines(G.house_data("DPT-458")))
    assert G.access_lines(G.house_data("DPT-426")) == []               # a house: not a public building


def test_public_ramp_model_and_boq():
    """ทางลาดผู้ใช้รถเข็นของอาคารสาธารณะ (แบบอารยสถาปัตย์ กรมโยธาฯ แผ่น 12): ลาด 1:12 ถึงพื้นอาคาร กว้าง 1.30 ม.
    รวมยกขอบ ในโมเดล 3 มิติ และ BOQ เท่ากัน · บ้านไม่มี"""
    from core import wanic_house_gallery as G, wanic_access as AC, wanic_quantities as Q
    d = G.house_data("DPT-458")
    p = AC.plan(d)
    assert abs(p["length"] - p["rise"] * 12) < 1e-6
    assert abs(sum(abs(r["x_hi"] - r["x_lo"]) for r in p["runs"]) - p["length"]) < 1e-6
    for r in p["runs"]:                                  # every run at 1:12
        assert abs(abs(r["x_hi"] - r["x_lo"]) - (r["z_hi"] - r["z_lo"]) * 12) < 1e-6
    assert [g.name for g in AC.members(d)][0].startswith("ทางลาดผู้ใช้รถเข็น")
    lines = [l for l in Q.compute(d)["lines"] if "ทางลาดผู้ใช้รถเข็น" in l["desc"]]
    assert lines and any(l["unit"] == "ม." for l in lines)
    assert AC.plan(G.house_data("DPT-426")) is None


def test_a_ramp_never_breaks_into_stubs_on_a_short_front():
    """Review 17 Dec: a front long enough for one run but not for a run and its turning landing (the
    crematorium DPT-390, front 6 m, rise 2.50 m) gave 42 stubs of 0.7 m and 41 landings — it is one straight
    run out from the door's landing instead; on every public design each run of a turning ramp is ≥ 2 m
    (the last one may be shorter) and the runs add up to rise × 12."""
    from core import wanic_access as AC, wanic_house_gallery as HG

    def with_ramp(code):
        d = HG.house_data(code)
        d["settings"]["ramp"] = True          # the crematoria take none (owner 17 Dec): their short front still tried
        return d
    p = AC.plan(with_ramp("DPT-390"))
    assert len(p["runs"]) == 1 and p["runs"][0].get("out") and not p["turns"]
    for code in ("DPT-390", "DPT-383", "DPT-380", "GOV-RES-3", "DPT-391", "DPT-458"):
        p = AC.plan(with_ramp(code))
        lens = [AC._run_len(r) for r in p["runs"]]
        assert abs(sum(lens) - p["rise"] * AC.SLOPE) < 0.05
        assert all(L >= AC.MIN_RUN - 1e-6 for L in lens[:-1]) and len(p["turns"]) == len(lens) - 1


def test_every_house_is_painted_like_its_picture_and_billed_by_colour():
    """Owner, 17 Dec «ทาสีให้เหมือนกับรูปต้นฉบับ … เพื่อความเป็นมืออาชีพ» · «ให้สีเข้ากับทรงบ้าน หวาน ๆ บ้าง
    แข็ง ๆ บ้าง» · «และคิดค่า Boq ด้วย ทุกหลัง»: every sample house has a paint scheme that suits its style;
    every face of the model the picture shows has the picture's colour; the BOQ names the colours."""
    from core import wanic_building as B
    from core import wanic_house_catalog as HC
    from core import wanic_house_render as R
    from core import wanic_paint as PA
    from core import wanic_quantities as Q
    codes = HC.codes()
    keys = [G.house_data(c)["settings"]["paint"] for c in codes[::60]]
    assert set(keys) & set(PA.SWEET) and set(keys) & set(PA.STRONG)        # sweet ones and strong ones
    for c in codes[::60]:
        d = G.house_data(c)
        st = d["settings"]["house_style"]
        k = d["settings"]["paint"]
        assert k in (PA.SWEET if st in PA.SWEET_STYLES else PA.STRONG if st in PA.STRONG_STYLES else PA.SCHEMES)
    d = G.house_data("H3")
    s = B.settings_of(d)
    sc = PA.scheme(s)
    pal = R._palette(s, s["house_style"])
    groups, _n = B.build(d)
    seen = set()

    def walk(g, kind=None):
        e = (g.ext or {}).get(B.EXT_KEY) if isinstance(getattr(g, "ext", None), dict) else None
        k_ = (e or {}).get("kind") or kind
        own = (g.material or {}).get("color") if isinstance(getattr(g, "material", None), dict) else None
        if g.mesh is not None and k_ in R.WALL_KINDS + R.ACCENT_KINDS + R.TRIM_KINDS + R.ROOF_SKIN:
            for f in g.mesh.faces:
                want = R.face_color(k_, f, own, pal, G._face_area(f))
                got = (f.attrs or {}).get("color")
                assert got is not None and all(abs(a - b) < 1e-6 for a, b in zip(got[:3], want[:3])), (k_, got, want)
                seen.add(k_)
        for ch in g.children or []:
            walk(ch, k_)

    for g in groups:
        walk(g)
    assert {"wall", "plinth", "fascia"} <= seen
    lines = [ln["desc"] for ln in Q.compute(d)["lines"] if "ทาสีน้ำอะครีลิค" in ln["desc"]]
    assert any(f"ภายนอก สี{sc['wall_name']}" in t for t in lines)
    assert any(f"แถบสีฐานผนัง สี{sc['accent_name']}" in t for t in lines)
    assert any(f"ภายใน สี{sc['inside_name']}" in t for t in lines)


def test_no_brick_wall_in_the_roof_space_along_a_ridge():
    """Owner, 17 Dec «ยังมีวัสดุ ที่เกินมา ช่วยแก้ไขด้วยครับ ทุกหลัง»: an inside wall 0.11 m off the ridge of a
    hip roof was taken for a step between two roofs and closed up to the rafters (brick and steel posts in the
    roof space). Only a real step closes an inside wall."""
    from core import wanic_building as B
    d = G.house_data("WANICNSURVEY-POOL3-1-011")
    assert not [i for i in B.gable_infill(d) if not i["wall"].get("exterior")]
    _g, count = B.roof_members(d)
    assert not count.get("infill") and not count.get("band")


def test_no_brick_wall_where_a_wing_ridge_runs_into_the_main_roof():
    """The same check (owner, 17 Dec): a wing's ridge running into the main roof's slope (a T) is one roof
    surface — no inside wall is closed up to it. A real step between two roofs still is (a manila porch)."""
    from core import wanic_building as B
    d = G.house_data("WANICNSURVEY-THAI-1-057")
    assert not [i for i in B.gable_infill(d) if i.get("wall") and not i["wall"].get("exterior")]
    d = G.house_data("WANICNSURVEY-MANILA-1-013")
    assert [i for i in B.gable_infill(d) if i.get("wall") and not i["wall"].get("exterior")]


def test_white_wood_minimal_houses_of_1_to_5_bedrooms_50_each():
    """Owner 20 Dec «เพิ่มมินิมอลเข้าไปอีก อย่างละ 50 หลัง 1 -5 ห้องนอน» · «สีให้โดดเด่น»."""
    c = HC.catalog()
    for fam, (_t, beds) in HC.WOOD_FAMILIES.items():
        got = HC.codes(fam)
        assert len(got) == HC.WOOD_PER == 50
        assert all(HC.is_wood(k) and HC.kind_of(k) == fam and c[k]["storeys"] == 1 for k in got)
        assert all(G.summary_of(c[k])["bed"] == beds for k in got)
        assert {c[k]["facade"] for k in got} == {"WS", "WO"}


@pytest.mark.parametrize("code", ["WANICNSURVEY-WOOD1-1-001", "WANICNSURVEY-WOOD3-1-002",
                                  "WANICNSURVEY-WOOD5-1-003"])
def test_a_white_wood_house_builds_its_facade_in_vivid_colours_and_bills_it(code):
    from core import wanic_building as B
    from core import wanic_quantities as Q
    d = G.house_data(code)
    s = d["settings"]
    assert G.check(d) == [] and G.room_law(d) == []
    assert s["facade_kit"] in ("WS", "WO") and s["paint"] in ("W1", "W2")
    gs, _ = B.build(d)
    kinds = {(g.ext or {}).get(B.EXT_KEY, {}).get("kind") for g in gs}
    assert {"facade", "canopy"} <= kinds
    lines = " ".join(ln["desc"] for ln in Q.compute(d)["lines"])
    for part in ("ระแนงไม้สำเร็จรูปลายไม้", "ขอบหน้าต่างกลม", "เสาบล็อกช่องลม", "หลังคาระเบียง"):
        assert part in lines, part


def test_a_ready_made_roof_is_not_too_tall():
    """Owner 18 Dec «หลังคาทรงนี้ ผมต้องการให้ปรับไม่สูงมากนัก … แรงลม»: the ridge of a catalogue house stands no
    more than ROOF_RISE_MAX over its walls, the pitch never under the tile's least."""
    import math
    for code in ("WANICNSURVEY-POOL2-1-008", "WANICNSURVEY-POOL2-1-009", "WANICNSURVEY-POOL2-1-010"):
        d = G.house_data(code)
        s = B.settings_of(d)
        rooms = d["floors"][-1]["rooms"]
        run = min(max(r["x"] + r["w"] for r in rooms) - min(r["x"] for r in rooms),
                  max(r["y"] + r["d"] for r in rooms) - min(r["y"] for r in rooms)) / 2
        rise = run * math.tan(math.radians(s["pitch"]))
        assert s["pitch"] >= B.ROOF_PITCH_FLOOR[s["roof"]] - 1e-6
        assert rise <= B.ROOF_RISE_MAX[s["roof"]] + 1e-6 or s["pitch"] <= B.ROOF_PITCH_FLOOR[s["roof"]] + 1e-6


def test_nothing_stands_on_the_pool_floor():
    """Owner 2 Jan «ที่วงสีแดงไว้เอาออก สระว่ายน้ำจะต้องไม่มีวัสดุอะไรในสระ»: no lane line, the main drain flush."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_house_gallery as G
    from core import wanic_pool as PL
    d = G.house_data("WANICNSURVEY-POOL4-1-007")
    L = PL.layout(d)
    x0, y0, W, D = L["x0"], L["y0"], L["W"], L["D"]
    gs = PL.members(d)
    floor = min(v.position.z() for g in gs if g.name.startswith("กระเบื้องโมเสคสระ") for v in g.mesh.vertices)
    for g in gs:
        if g.name.startswith(("กระเบื้องโมเสคสระ", "อุปกรณ์ในสระ")):
            # over the floor, away from the walls (the ladder, lights and inlets stand at the walls): ≤ 2 cm up
            inner = [v.position for v in g.mesh.vertices if x0 + 0.5 < v.position.x() < x0 + W - 0.5
                     and y0 + 0.4 < v.position.y() < y0 + D - 0.4]
            assert all(p.z() <= floor + 0.0125 + 1e-6 for p in inner), g.name


def test_the_rooms_match_the_name():
    """Owner 2 Jan «แก้ไขห้องน้ำ ห้องนอนให้ตรงกันด้วย»: the bedrooms and bathrooms the name says are the plan's."""
    import re
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_house_gallery as G
    from core import wanic_house_catalog as HC
    codes = list(G.SAMPLES) + list(HC.catalog())[::25]
    for c in codes:
        nm = G.SAMPLES[c]["name"] if c in G.SAMPLES else HC.catalog()[c]["name"]
        d = G.house_data(c)
        rooms = [r["name"] for f in d["floors"] for r in f["rooms"]]
        for word in ("ห้องนอน", "ห้องน้ำ"):
            m = re.search(r"(\d+)\s*" + word, nm)
            if m:
                assert sum(r.startswith(word) for r in rooms) == int(m.group(1)), (c, word)


def test_the_will_build_line_follows_a_house_picked_in_the_gallery():
    """Owner 2 Jan: «จะสร้าง: ก. H1 · 2 ห้องนอน» stayed while the pool villa picked in the gallery was shown and built."""
    import os
    os.environ["WANIC_OFFLINE"] = "1"
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BuildingPanel
    from tests.test_wanic_building import _App
    bp = BuildingPanel(_App(Scene()))
    assert "H1" in bp.hg_using.text()
    bp.choose_house("WANICNSURVEY-POOL4-1-007")
    assert bp._house_choice()[0] == "WANICNSURVEY-POOL4-1-007"
    assert "WANICNSURVEY-POOL4-1-007" in bp.hg_using.text() and "H1" not in bp.hg_using.text()


def test_the_ladder_steps_reach_down_and_the_ring_is_round():
    """Owner 2 Jan «เพิ่มขั้นบันได» and «ห่วงยางให้เหมือนจริง»."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_house_gallery as G
    from core import wanic_pool as PL
    d = G.house_data("WANICNSURVEY-POOL4-1-007")
    L = PL.layout(d)
    n = PL.ladder_treads(L)
    gap = ((L["z_top"] - 0.30) - (L["z_bot"] + 0.30)) / (n - 1)
    assert n >= 4 and 0.18 <= gap <= 0.28
    ring = [g for g in PL.members(d) if g.name.startswith("อุปกรณ์ช่วยชีวิต")][0]
    reds = [f for f in ring.mesh.faces if f.attrs.get("color") == (0.86, 0.16, 0.12)]
    assert len(reds) >= 100                                # a round tube of many faces, not 8 boxes
