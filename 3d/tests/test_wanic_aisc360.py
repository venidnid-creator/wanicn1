"""AISC 360-16 Table B4.1: width-to-thickness classes of the roof steel and their effect."""
from core import wanic_calc as C

FY, E = 2400.0, 2.04e6


def test_lipped_channel_compact_in_flexure():
    a = C.aisc_b4("C 100×50×20×2.3", FY, E)
    assert a["flex"] == "compact" and a["kb"] == 1.0
    names = [n for n, *_ in a["els"]]
    assert names == ["ปีก (ยึดด้วยลิป)", "เอว", "ลิป"]


def test_slender_web_in_compression_reduces_fa():
    a = C.aisc_b4("C 150×50×20×2.3", FY, E)
    assert a["comp"] == "slender" and 0.6 < a["Q"] < 0.75
    sec = C.section("C 150×50×20×2.3")
    b_ = {"fb_timber": 120.0, "fy_steel": FY, "e_steel": E}
    pa, klr = C._axial_cap(sec, 1.0, b_)
    full = C._aisc_fa(klr, FY, E) * sec["A"] * 1e4
    assert abs(pa / full - a["Q"]) < 1e-9


def test_noncompact_and_slender_reduce_fb():
    # a hand-made thin box: (100 − 3·1.0)/1.0 = 97 > 1.40√(E/Fy) ≈ 40.8 → slender
    import core.wanic_building as B
    orig = B.steel_lookup
    try:
        B.steel_lookup = lambda lab: ("box", {"H": 100, "B": 100, "t": 1.0})
        a = C.aisc_b4("thin box", FY, E)
        assert a["flex"] == "slender" and a["kb"] < 0.7
        B.steel_lookup = lambda lab: ("box", {"H": 100, "B": 100, "t": 2.8})
        a = C.aisc_b4("box", FY, E)                  # (100−8.4)/2.8 = 32.7, λp 32.6 < λ < λr 40.8
        assert a["flex"] == "noncompact" and 0.7 < a["kb"] < 1.0
    finally:
        B.steel_lookup = orig


def test_timber_is_not_classified():
    assert C.aisc_b4("ไม้ 2\"×6\" (50×150)", FY, E) is None


def test_roof_book_lists_every_steel_section():
    from core import wanic_building as B
    from core import wanic_rc as R
    data = B.default_data()
    R.apply_grid(data, [4.9, 4.9], [4.9, 2.0], 1)
    out = C.analyse(data)["members"]
    rows = [m for m in out if m.name.startswith("หน้าตัดเหล็ก")]
    assert rows and all(m.ratio <= 1.0 for m in rows)
    assert all("AISC 360-16" in m.note for m in rows)


def test_guide_wall_plate_example_21_steps():
    """คู่มือ 21 ขั้น หน้า 32–33: ▭ 100×50×2.3, Fy 2,500 — λf = 18.74, λw = 40.48 (compact),
    Vn = 0.6Fy·Aw = 6,900 kg, Vc = Vn/1.67 = 4,132 kg."""
    a = C.aisc_b4("▭ 100×50×2.3", 2500.0, 2.0e6)
    lf, lw = a["els"][0][1], a["els"][1][1]
    assert abs(lf - 18.74) < 0.01 and abs(lw - 40.48) < 0.01 and a["flex"] == "compact"
    sec = C.section("▭ 100×50×2.3")
    va = C.va_allow(sec, {"fy_steel": 2500.0, "fb_timber": 120.0})
    assert abs(va - 4132) < 1


def test_solar_panels_load_the_roof_and_down():
    from core import wanic_building as B
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    base = sum(P for _k, P in C.analyse(d)["columns"])
    d.setdefault("settings", {})["solar_kg"] = 15.0
    assert B.settings_of(d)["solar_kg"] == 15.0
    more = sum(P for _k, P in C.analyse(d)["columns"])
    assert more > base + 15.0 * 8 * 4 * 0.9           # ≈ 15 kg/m² over the roof reaches the columns


def test_load_path_links_every_member_roof_to_soil():
    """Owner 14 Dec: «รับแรงมาจากไหน ถ่ายลงอะไร รับน้ำหนักได้ไหม» — every roof member names where its load
    comes from and goes to; the chain covers roof → beams → columns → footings."""
    from core import wanic_building as B
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    res = C.analyse(d)
    for m in res["members"]:
        if m.group == "roof":
            fr, to = C.load_path(m.name, "roof")
            assert fr and to, m.name
    links = [r[0] for r in C.path_summary(res["members"])]
    for need in ("โครงหลังคา", "คาน", "เสา", "ฐานราก"):
        assert need in links
    assert links.index("โครงหลังคา") < links.index("คาน") < links.index("เสา") < links.index("ฐานราก")


def test_apartment_corridors_and_stairs_carry_400():
    """กฎกระทรวง 2566 ข้อ 11 กลุ่มอยู่อาศัย: อาคารอยู่อาศัยรวม/หอพัก ห้องโถง บันได ช่องทางเดิน 400, ห้องนอน 200;
    บ้านพักอาศัย บันได 200 (the engineer's set «ไม้ขาว» used 400 for its corridors)."""
    from core import wanic_stair as ST
    condo = {"ll_floor": 200.0, "use": "condo"}
    house = {"ll_floor": 200.0, "use": "house"}
    assert C.room_live(condo, {"name": "ทางเดินกลาง"})[0] == 400.0
    assert C.room_live(condo, {"name": "ห้องนอน 1"})[0] == 200.0
    assert C.room_live(condo, {"name": "ห้องเก็บของ"})[0] == 500.0
    assert C.room_live(house, {"name": "ทางเดิน"})[0] == 200.0
    assert ST.params({}, condo)["stair_ll"] == 400.0
    assert ST.params({}, house)["stair_ll"] == ST.LL_STAIR


def test_purlin_weak_axis_uses_075fy_when_flange_compact():
    b_ = C.basis({})
    fy = b_["fy_steel"]
    c = C.section("C 150×50×20×2.3")
    assert abs(C.fby_allow(c, b_) - 0.75 * fy) < 1e-6
    box = C.section("▭ 100×50×2.3")
    assert C.fby_allow(box, b_) == C.fb_allow(box, b_)


def test_beam_min_steel_and_stirrup_spacing():
    from core import wanic_rc as R
    b_ = C.basis({})
    # 4/3 of the need is enough; otherwise 14/fy·bd
    assert abs(C.beam_as_min(1.0, 0.2, 0.34, 4000, 240) - 4 / 3) < 1e-9
    assert abs(C.beam_as_min(5.0, 0.2, 0.34, 4000, 240) - 14 / 4000 * 20 * 34) < 1e-9
    cap = C.beam_capacity({"b": 0.2, "h": 0.4, "bot": "2-DB12", "top": "2-DB12", "stir": "RB6@0.20"}, b_, 240)
    assert C.stir_smax(0.4 * cap["Vc"], cap, 240, 0.2, b_) is None
    assert abs(C.stir_smax(cap["Vc"], cap, 240, 0.2, b_) - cap["d"] / 2) < 1e-9


def test_upper_storeys_keep_the_ground_column_section_and_pass():
    """Owner 21 Dec «ถ้าหน้าตัดเสา มีขนาดไม่เท่ากัน ให้มีขนาดเสา เท่ากัน» (replaces the 14 Dec smaller upper
    columns): every upper column has the section of the ground column under it — only its bars may be lighter."""
    from core import wanic_building as B, wanic_rc as R, wanic_advice as A
    d = B.default_data()
    R.apply_grid(d, [5.0, 5.0, 5.0], [4.0, 4.0], 4)
    A.apply_fixes(d)
    E = B.elements(d)
    lib = B.library_of(d)
    ground = {(round(c["x"], 3), round(c["y"], 3)): lib[c["mark"]] for c in E["columns"] if c["floor"] == 0}
    ups = [c for c in E["columns"] if c["floor"] >= 1]
    assert ups
    for c in ups:
        g = ground[(round(c["x"], 3), round(c["y"], 3))]
        sp = lib[c["mark"]]
        assert (sp["b"], sp.get("h", sp["b"])) == (g["b"], g.get("h", g["b"])), c["mark"]
    res = C.analyse(d)
    assert all(m.ok for m in res["members"])
    one = B.default_data()
    R.apply_grid(one, [4.0, 4.0], [4.0], 1)
    A.apply_fixes(one)
    assert "CU1" not in B.library_of(one)
