# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 28–29 Dec: unit-material breakdown in the back-up sheet, canopy lap, roof past the fascia, …"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_quantities as Q, wanic_recipes2569 as RC


def test_recipe_breakdown_multiplies_every_material():
    rc = RC.find("6.1")
    prices = {it["name"]: 2.0 for it in rc["items"] if "price" not in it}
    b = Q.recipe_breakdown("6.1", prices)
    assert b["code"] == "6.1" and b["unit"] == rc["unit"]
    for row, it in zip(b["rows"], rc["items"]):
        if it.get("qty") is not None and not row["flag"]:
            assert abs(row["amount"] - round(it["qty"] * row["price"], 2)) < 0.01
    assert abs(b["total"] - sum(r["amount"] for r in b["rows"])) < 0.02


def test_missing_and_odd_prices_are_named_not_counted():
    rc = RC.find("6.1")
    brick = rc["items"][0]["name"]
    b = Q.recipe_breakdown("6.1", {brick: 7500.0})          # a price per 1,000 read as per brick
    row = b["rows"][0]
    assert row["flag"] and row["amount"] == 0.0
    assert any(r["flag"] == "ยังไม่มีราคา" for r in b["rows"][1:])


def test_backup_sheet_lists_the_recipes_of_the_bill():
    from core import wanic_building as B, wanic_rc as R, wanic_takeoff as T
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 1)
    q = Q.compute(d)
    assert q["recipes"] and all(r["rows"] for r in q["recipes"])
    sh = T.backup_sheet(q, pictures=False)
    text = " ".join(str(c) for row in sh.rows for c in row if c)
    assert "ค่าวัสดุมวลรวมต่อหน่วย" in text and "สูตร 6.1" in text and "รวมค่าวัสดุมวลรวม" in text


def _bb(g):
    vs = [(v.x(), v.y(), v.z()) for f in g.mesh.faces for v in f.vertices]
    return (min(p[0] for p in vs), max(p[0] for p in vs), min(p[1] for p in vs), max(p[1] for p in vs))


def test_high_roof_sheet_runs_past_its_fascia_over_the_step():
    from core import wanic_building as B, wanic_house_gallery as HG
    d = HG.house_data("WANICNSURVEY-MWOOD1-1-001")
    gs, _ = B.build(d)
    roofs = sorted((g for g in gs if g.name.split(" ·")[0] == "หลังคา"), key=lambda g: -max(v.z() for f in g.mesh.faces
                                                                          for v in f.vertices))
    hi, lo = roofs[0], roofs[1]
    # the fascia of the high roof that stands over the low roof
    edge = _bb(hi)[3]
    fas = [g for g in gs if g.name.split(" ·")[0] == "เชิงชาย"]
    over = [b for b in map(_bb, fas) if _bb(lo)[2] < b[3] < _bb(lo)[3]]
    assert over, "no fascia over the step"
    assert abs(edge - max(b[3] for b in over) - B.DRIP_PAST) < 0.02


def test_location_dialog_searches_by_province_district_subdistrict():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from georef.tiles import PRESETS
    from views.location_dialog import LocationDialog
    dl = LocationDialog(PRESETS["esri_imagery"], 13.75, 100.5)
    asked = []
    dl._geocoder.search = asked.append
    dl._prov.setCurrentIndex(dl._prov.findData("ภูเก็ต"))
    assert dl._dist.findData("ถลาง") > 0
    dl._dist.setCurrentIndex(dl._dist.findData("ถลาง"))
    dl._tambon.setText("เทพกระษัตรี")
    dl._admin_search()
    assert asked[-1] == "ตำบลเทพกระษัตรี อำเภอถลาง จังหวัดภูเก็ต"


def test_base_map_defaults_to_the_sharp_zoom():
    import re
    src = open(os.path.join(os.path.dirname(__file__), "..", "views", "tray.py"), encoding="utf-8").read()
    assert re.search(r"self\._zoom\.setValue\(18\)", src)


# ---- review of the owner's 1-bed split-level set (29 Dec «แก้ 6 ข้อ») ---------------------------------------

def _h13():
    from core import wanic_house_gallery as HG
    return HG.house_data("WANICNSURVEY-MWOOD1-1-013")


def test_backup_follows_the_hidden_layers_like_the_bill():
    from core import wanic_backup as BK, wanic_building as B
    d = _h13()
    B.build(d)
    d["_view"] = [k for k, _t, _v in B.VIEW_KINDS if k != "wall"]
    ok, n = BK.summary(BK.build(Q.compute(d)))
    assert ok == n


def test_bill_summary_names_the_trades_without_prices():
    from core import wanic_building as B, wanic_drawings as D
    d = _h13()
    d["province"] = "อุบลราชธานี"
    txt = " ".join(t for s in D.build_boq(d, {}) for t in s.texts())
    if "ยังไม่มีราคา" in txt:
        assert "หมวด" in txt and "สืบราคาร้านค้า" in txt


def test_sheet_roof_has_sheet_purlin_spacing():
    from core import wanic_building as B
    s = B.settings_of(_h13())
    assert B._is_sheet(s["tile"]) and s["purlin_sp"] == B.SHEET_PURLIN_SP
    d = B.default_data()                     # a concrete-tile roof keeps its battens
    assert B.settings_of(d)["purlin_sp"] <= 0.35


def test_autodesign_keeps_bars_to_the_section_and_lightens_the_roof():
    from core import wanic_autodesign as AD, wanic_building as B, wanic_calc as C, wanic_rc as R
    d = _h13()
    AD.design(d)
    for mk, sp in B.library_of(d).items():
        if sp.get("kind") in ("column", "stump") and sp.get("main"):
            bar = R.parse_bar(sp["main"])
            assert bar.d <= float(sp["b"]) * 1000 / 12 + 1e-6, (mk, sp)
    assert not [m for m in C.analyse(d)["members"] if not m.ok]
    B.build(d)
    roof_kg = sum(ln["qty"] for ln in Q.compute(d)["lines"] if ln["desc"].startswith("โครงหลังคาเหล็ก"))
    assert roof_kg < 1600


def test_footing_plan_labels_do_not_overlap():
    from core import wanic_autodesign as AD, wanic_drawings as D
    d = _h13()
    AD.design(d)
    sh = [s for s in D.build_set(d, {"project": "x"}, ("S",)) if s.title == "แปลนฐานราก"][0]
    boxes = []
    for it in sh.items:
        if it[0] == "text" and it[5] == "struct" and it[2][:2] in ("(F", "F1", "F2", "F3", "F4", "CF", "(C"):
            (x, y), t, h, al = it[1], it[2], it[3], it[4]
            tw = len(t) * h * 0.56
            xa = x - tw / 2 if al == "center" else (x if al == "left" else x - tw)
            boxes.append((xa, y, xa + tw, y + h))
    assert boxes
    assert not [(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]
                if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]


def test_roof_spacing_is_chosen_within_the_rules_and_passes():
    """Owner 29 Dec «จันทันและแป … ทำระยะห่างได้เลย ตามแรงที่รับได้ … เป็นไปตาม วสท และตัวอย่างที่เคยสั่งให้»."""
    from core import wanic_autodesign as AD, wanic_building as B, wanic_calc as C
    d = _h13()
    AD.design(d)
    s = B.settings_of(d)
    assert float(s["rafter_sp"]) <= B.MINI_RAFTER_SP + 1e-9          # the minimal sets: rafters ≤ 0.80 m
    assert 0.35 < float(s["purlin_sp"]) <= 1.50 + 1e-9                 # a metal sheet: the maker's ≤ 1.50 m
    assert not [m for m in C.analyse(d)["members"] if m.group == "roof" and not m.ok]


def test_concrete_tile_keeps_its_battens():
    from core import wanic_autodesign as AD, wanic_building as B, wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 1)
    AD.roof_spacing(d)
    s = B.settings_of(d)
    if "คอนกรีต" in str(__import__("core.wanic_catalog", fromlist=["x"]).ROOF_TILES.get(s["tile"], {}).get("name")):
        assert float(s["purlin_sp"]) <= 0.35 and float(s["rafter_sp"]) <= 1.00 + 1e-9
