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
