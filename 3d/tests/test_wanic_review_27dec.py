"""Review 27 Dec («แก้ไขทุกข้อ»): the owner's set CABIN1L — a concrete tile on a 10° lean-to, the method's labels,
the car port's margin, the main cable for the meter, no grease trap without a kitchen, the 2564 safety rule."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_autodesign as AU
from core import wanic_calc as C
from core import wanic_house_gallery as G


def _cover(d):
    return next(m for m in C.analyse(d)["members"] if m.name.startswith("วัสดุมุง"))


def test_a_tile_on_a_flat_lean_to_fails_and_the_fix_lays_metal_sheet():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008", mirror=True)
    s = d["settings"]
    s["tile"], s["pitch"] = "R1", 10.0
    m = _cover(d)
    assert not m.ok and m.ratio > 1.0                     # 10° < 17°: the tiles leak
    out = AU.design(d)
    assert d["settings"]["tile"] == C.FLAT_COVER
    assert any(ln.startswith("วัสดุมุง:") for ln in out["lines"])
    assert not out["failing"]


def test_tile_spacing_is_brought_within_the_makers():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008", mirror=True)
    s = d["settings"]
    s["tile"], s["rafter_sp"], s["purlin_sp"] = "R7", 1.2, 2.0           # metal sheet: purlins ≤ 1.50
    assert not _cover(d).ok
    AU.design(d)
    assert d["settings"]["purlin_sp"] <= 1.50 + 1e-9
    assert _cover(d).ok


def test_the_labels_follow_the_method():
    from core import wanic_calc_book as CB
    rows = {k: v for k, v in CB.WSD_ROWS.items()}
    assert any("1007-34" in v[1] for v in rows.values())
    assert ("5 ฐานราก", "วสท. 011008 · ผลเจาะสำรวจดิน") in rows
    src = open(os.path.join(os.path.dirname(C.__file__), "wanic_calc_view.py"), encoding="utf-8").read()
    assert "น้ำหนักใช้งาน D + L (WSD" in src and "fy_db'] / 100" in src


def test_the_car_port_keeps_a_ten_percent_margin():
    assert AU.CARPORT_USE <= 0.90
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008", mirror=True)
    AU.design(d)
    for m in C.analyse(d)["members"]:
        if m.group == "carport" and (m.name.startswith("เสาโรงจอดรถ") or m.name.startswith("ฐานรากโรงจอดรถ")):
            assert m.ratio <= 0.90 + 1e-6, (m.name, m.ratio)


def test_the_main_cable_is_never_thinner_than_the_meter_asks():
    from core import wanic_building as B
    from core import wanic_std_ee as EE
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008", mirror=True)
    P = EE.circuits(B.elements(d))
    need = EE.METER_MAIN[P["meter"]][0]
    assert P["main_wire"] >= need
    assert EE.METER_MAIN["15(45)A"][0] == 16


def test_the_safety_notes_name_the_2564_rule():
    from core import wanic_drawings as D
    txt = " ".join(D.SAFETY_NOTES)
    assert "งานก่อสร้าง พ.ศ. 2564" in txt and "อาชีวอนามัย" in txt
