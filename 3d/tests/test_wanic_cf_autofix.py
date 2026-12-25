"""Owner, 16 Dec: «รายการคำนวณยังไม่ผ่าน ช่วยแก้ไขให้ผ่านด้วย … ผมต้องการให้คุณแก้ไข ออโต้ได้เลย» — CF2–CF5 failed
at 115–120 % and the car port footing at 100 %, and «แก้ไขให้ผ่าน» said it could not. The combined footings are
now sized for the gross bearing the check uses (the soil back-filled over them), the car port footing grows by
itself, and the drawings of the owner's บ้านญี่ปุ่น (lean-to roof) read right."""
import os

os.environ.setdefault("WANIC_OFFLINE", "1")

from core import wanic_autodesign as AU
from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_carport as CP
from core import wanic_combined as CF
from core import wanic_drawings as D


def _between():
    """Two bedrooms either side of a 1.20 m bathroom — columns 1.20 apart, combined footings, soil 10 t/m²."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [
        dict(id="a", name="ห้องนอน", x=0, y=0, w=4, d=4), dict(id="b", name="ห้องน้ำ", x=4, y=0, w=1.2, d=4),
        dict(id="c", name="ห้องนอน", x=5.2, y=0, w=4, d=4), dict(id="e", name="ห้องนั่งเล่น", x=0, y=4, w=9.2, d=4)]
    d.setdefault("calc", {})["soil"] = 10.0
    d["foundation"] = "spread"
    return d


def test_combined_design_counts_the_backfill():
    args = ((0.0, 0.0), (1.2, 0.0), 30000.0, 30000.0, 1.4, 0.2, 0.2, 10.0)
    bare = CF.design(*args)
    deep = CF.design(*args, depth=1.5)
    assert deep["w"] * deep["l"] > bare["w"] * bare["l"]           # the back-fill over it needs more area
    soil = (deep["w"] * deep["l"] - 2 * 0.04) * (1.5 - deep["t"]) * 1800.0
    q = (60000.0 / 1.4 + deep["w"] * deep["l"] * deep["t"] * 2400.0 + soil) / (deep["w"] * deep["l"]) / 1000
    assert q <= 10.0 + 1e-6


def test_auto_fix_passes_the_combined_footings():
    d = _between()
    out = AU.design(d)
    assert any(ln.startswith("CF") for ln in out["lines"])
    res = C.analyse(d)
    cf = [m for m in res["members"] if m.group == "footing" and m.name.startswith("CF")]
    assert cf and all(m.ok for m in cf), [(m.name, m.ratio) for m in cf]


def test_footing_needs_150mm_over_its_bars():
    spec = {"w": 1.2, "l": 1.2, "t": 0.15, "bars": "DB12@0.15"}
    b_ = C.basis(B.default_data())
    r = C.footing_struct(spec, 20000.0, 0.2, b_, 240.0)
    assert r["r"] >= C.D_MIN_SOIL / r["d"] - 1e-9 > 1.0
    ok = C.footing_struct(dict(spec, t=0.30), 20000.0, 0.2, b_, 240.0)
    assert ok["d"] >= C.D_MIN_SOIL


def test_car_port_footing_grows_until_it_passes():
    from core import wanic_minimal as MN
    d = MN.set_data("D24")
    d["settings"].update(carport="2", carport_side="right", carport_foot=[0.5, 0.15, 0.45])
    # owner 25 Dec (the permit set): never thinner than 0.25 ม. — ACI 318 ข้อ 13.3.1.2, 15 ซม. over the mesh
    assert CP.foot(d) == (0.5, CP.FOOT_T_MIN, 0.55)
    res = C.analyse(d)
    assert any(m.group == "carport" and m.name.startswith("ฐานรากโรงจอดรถ") and not m.ok for m in res["members"])
    line = AU.design_carport_footing(d, res)
    assert line.startswith("ฐานรากโรงจอดรถ")
    res = C.analyse(d)
    cp = [m for m in res["members"] if m.group == "carport" and m.name.startswith("ฐานรากโรงจอดรถ")]
    assert cp and all(m.ok for m in cp)
    w, t, depth = CP.foot(d)
    assert w <= CP.FOOT_MAX[0] and t <= CP.FOOT_MAX[1] and depth <= CP.FOOT_MAX[2]


def test_fail_view_offers_and_applies_the_car_port_footing():
    from core import wanic_fail_view as FV
    from core import wanic_minimal as MN
    d = MN.set_data("D24")
    d["settings"].update(carport="2", carport_side="right", carport_foot=[0.5, 0.15, 0.45])
    trial, rows = FV.proposals(d)
    row = next(r for r in rows if r["key"] == FV.CARPORT)
    FV.apply_chosen(d, trial, [row["key"]])
    assert CP.foot(d) == CP.foot(trial) != (0.5, 0.15, 0.45)


def test_roof_label_and_top_level():
    assert D.roof_label("หลังคาเหล็กรีดลอน") == "หลังคาเหล็กรีดลอน"          # not «หลังคาหลังคา…»
    assert D.roof_label("กระเบื้องลอนคู่") == "หลังคากระเบื้องลอนคู่"
    assert D._top_label({"settings": {"roof": "shed"}}) == "ระดับหลังคาสูงสุด"   # a lean-to has no อกไก่
    assert D._top_label({"settings": {"roof": "gable"}}) == "ระดับหลังอกไก่"


def test_lean_to_room_is_clear_to_the_board_underside():
    d = B.default_data()
    d["settings"]["roof"] = "shed"
    E = B.elements(d)
    k = E["n"] - 1
    assert abs(B.ceiling_z(E, k) - (k + 1) * E["H"] - 0.009) < 1e-9        # board on top of the roof beams
    assert abs(D.ceiling_under(E, k) - (k + 1) * E["H"]) < 1e-9            # 3000 clear, not 3009
    d["settings"]["roof"] = "gable"
    E = B.elements(d)
    assert D.ceiling_under(E, k) == B.ceiling_z(E, k)


def _crowded():
    """Columns 1.20 m and 1.50 m apart at one corner (the owner's บ้านญี่ปุ่น grid 4.5 / 5.7, 0 / 1.5): the
    single footings grown for the load touch two others — no pair can be combined."""
    d = B.default_data()
    d["floors"][0]["rooms"] = [
        dict(id="a", name="ห้องนอน", x=0, y=0, w=4.5, d=1.5), dict(id="b", name="ห้องน้ำ", x=4.5, y=0, w=1.2, d=1.5),
        dict(id="c", name="ห้องนอน", x=5.7, y=0, w=3.5, d=1.5), dict(id="e", name="ห้องนั่งเล่น", x=0, y=1.5, w=9.2, d=4)]
    d.setdefault("calc", {})["soil"] = 10.0
    return d


def test_footing_clashes_finds_touching_footings():
    need = {(0.0, 0.0): (1.0, 0.3), (1.2, 0.0): (1.0, 0.3), (5.0, 0.0): (1.0, 0.3)}
    out = AU.footing_clashes({"library": {}}, need, {1.0: "F1"}, [1.0])
    assert len(out) == 1 and "ห่าง 0.20 ม." in out[0]


def test_crowded_spread_footings_go_on_piles():
    # the owner, 16 Dec: «การขยายฐานรากต้องไม่ชนกัน หากชนกัน หรือชิดกันมาก ให้ใช้เสาเข็มแทน»
    d = _crowded()
    out = AU.design(d)
    assert B.foundation_mode(d) == "pile", out["lines"][:5]
    assert any("ใช้ฐานรากบนเสาเข็มแทน" in ln or "เสาเข็ม" in ln for ln in out["lines"] if ln.startswith("F"))
    assert not out["failing"], [(m.name, m.ratio) for m in out["failing"]]
    forced = _crowded()
    forced["foundation"] = "spread"                     # the user's own choice stays, with the warning
    out = AU.design(forced)
    assert B.foundation_mode(forced) == "spread"
    tight = [ln for ln in out["lines"] if "ชนหรือชิดกันเกินไป" in ln]
    assert not tight or "ควรเปลี่ยนเป็นฐานรากบนเสาเข็ม" in tight[0]


def test_pile_cap_deep_enough_over_its_bars():
    """16 Dec review of the owner's 2-storey pool villa: F1 on one pile 0.40 m thick had d = 23.4 cm — a
    cap on piles is at least 30 cm deep over its bottom bars (ACI 318 13.4.2.1), and the row says which
    check of the cap governs."""
    from core import wanic_building as B
    from core import wanic_calc as C
    for n in (1, 2, 3, 4):
        assert B.pile_cap_size(n, 0.18)["t"] >= 0.50 - 1e-9
    b_ = C.basis({})
    thin = {"w": 0.50, "l": 0.50, "t": 0.40, "piles": 1, "bars": "DB16@0.115"}
    r = C.footing_struct(thin, 9859.0, 0.25, b_, 240.0, 0.18)
    assert r["d"] < 0.30 and r["r"] > 1.0 and "ความลึก d" in r["gov"]
    ok = dict(thin, t=0.50)
    assert C.footing_struct(ok, 9859.0, 0.25, b_, 240.0, 0.18)["d"] >= 0.30 - 1e-9


def test_no_slab_designed_in_the_stair_well():
    """The calc leaves the stair well open like the model and the BOQ (16 Dec review: «S2 บันได 2.00×3.00»
    on floor 2)."""
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_house_gallery as G
    d = G.house_data("WANICNSURVEY-GABLE-2-086")
    assert B.holes_by_floor(B.elements(d)).get(1)
    ms = C.analyse(d)
    ms = ms if isinstance(ms, list) else ms.get("members", ms)
    assert sum(1 for m in ms if m.group == "slab" and "บันได" in m.name) == 1     # the ground slab only
