"""The program against the standards, clause by clause (owner 15 Dec «ตรวจสอบกับ วสท กับ มยผ …»):
กฎกระทรวงการรับน้ำหนัก … 2566 ข้อ 6–8, 11, 13, 14 · ประกาศ มท. 2567 (WSD) · วสท. 011008 / ACI 318 (SDM) ·
มยผ. 1101-64 ตาราง 13 (ระยะหุ้ม) · มยผ. 1311-50 (ลม) · มยผ. 1301/1302-61 (แผ่นดินไหว). Every number here was
read from the standard's own text; a change that breaks one of them breaks the conformance."""
import math

import pytest

from core import wanic_calc as C
from core import wanic_frame_line as FL
from core import wanic_lateral as LT
from core import wanic_rc as R


def test_phi_by_ministerial_regulation_2566_clause_8():
    assert C.PHI == {"flex": (0.90, 0.75), "tension": (0.90, 0.75), "spiral": (0.75, 0.625),
                     "tied": (0.70, 0.60), "shear": (0.85, 0.70), "bearing": (0.70, 0.60)}
    assert C.phi({"qc": True}, "flex") == 0.90 and C.phi({"qc": False}, "flex") == 0.75


def test_load_combinations_clause_6_and_7():
    w = {c[0]: c[2:] for c in FL.COMBOS["WSD"]}
    s = {c[0]: c[2:] for c in FL.COMBOS["SDM"]}
    assert w["U1"] == (1.0, 1.0, 0.0) and w["U2"] == (1.0, 0.75, 0.75) and w["U3"] == (0.6, 0.0, 1.0)
    assert s["U4"] == (1.4, 1.7, 0.0) and s["U6"] == (0.9, 0.0, 1.6)
    assert s["U5"] == pytest.approx((0.75 * 1.4, 0.75 * 1.7, 1.6))


def test_live_loads_clause_11_minimums():
    occ = {k: ll for k, _th, ll, _no in C.OCCUPANCY}
    law = {"house": 200, "condo": 200, "office": 250, "shophouse": 300, "retail": 400, "school": 250,
           "assembly": 400, "library": 600, "warehouse": 500, "parking": 300, "parking_bus": 800}
    for k, v in law.items():
        assert occ[k] >= v, k
    assert occ["hospital"] >= 300                      # ห้องพักผู้ป่วยรวม 300, โถง 400
    lobby = C.ROOM_LIVE[0][1]
    assert lobby["condo"] >= 400 and lobby["office"] >= 300 and lobby["assembly"] >= 500
    assert C.LL_CANOPY == 100.0


def test_live_load_reduction_clause_13_and_14():
    assert C.LL_REDUCTION == (0.0, 0.0, 0.0, 0.10, 0.20, 0.30, 0.40, 0.50)
    for use in ("school", "hospital", "assembly", "library", "warehouse", "parking"):
        assert C.no_reduction_use({"use": use}), use
    assert not C.reduces_live({"use": "house", "ll_reduce": True, "ll_floor": 600.0})   # > 500 kg/m²


def test_wsd_allowables_interior_ministry_2567():
    # 0.375fc′ (owner 22 Dec), under the notice's 0.45fc′ limit
    assert C.wsd_fc(240) == pytest.approx(90.0) and C.wsd_fc(240, qc=False) == pytest.approx(65.0)
    assert C.WSD_FC_RATIO <= 0.45
    assert C.wsd_fs(2400, "RB") == 1200.0 and C.wsd_fs(3000) == 1500.0 and C.wsd_fs(4000) == 1700.0
    assert C.wsd_fs_col(4000) == pytest.approx(1600.0) and C.wsd_fs_col(6000) * 0.85 <= 1750.0 + 1e-9


def test_sdm_flexure_and_shear_limits_aci_318_eit():
    assert C.rho_bal(240, 4000) == pytest.approx(0.0262, abs=2e-4)
    assert C.rho_bal(350, 4000) < C.rho_bal(280, 4000) * 350 / 280          # β1 drops above 280 ksc
    b, d = 0.20, 0.35
    assert C.beam_as_min(10.0, b, d, 4000, 240) == pytest.approx(14 / 4000 * 20 * 35)
    assert C.beam_as_min(1.0, b, d, 4000, 240) == pytest.approx(4 / 3)       # ACI 10.5.3
    cap = {"d": d, "Vc": 0.85 * 0.53 * math.sqrt(240) * 20 * 35}
    bb = {"method": "SDM", "qc": True}
    assert C.stir_smax(cap["Vc"] * 1.2, cap, 240, b, bb) == pytest.approx(d / 2)
    assert C.stir_smax(cap["Vc"] * 5.0, cap, 240, b, bb) == pytest.approx(d / 4)
    assert C.stir_smax(cap["Vc"] * 0.4, cap, 240, b, bb) is None


def test_punching_shear_aci_11_12():
    v, (v1, v2, v3) = C.punch_vc(240, 1.6, 0.2, 1.0, True)
    base = math.sqrt(240) * 160 * 20
    assert v1 == pytest.approx(1.59 * base) and v2 == pytest.approx(0.27 * 7 * base) and v3 == pytest.approx(1.06 * base)
    assert v == v3
    assert C.punch_vc(240, 1.6, 0.2, 1.0, False)[0] == pytest.approx(v / 2)


def test_slab_method_2_coefficients_and_minimum_thickness():
    assert C.SLAB_COEF[0][0] == (0.033, 0.025, 0.0) and C.SLAB_COEF[4][5] == (0.0, 0.083, 0.055)
    assert C.slab_tmin(4.0, 5.0, False, 0, 4000) == pytest.approx(0.10)
    assert C.slab_tmin(2.0, 2.0, False, 0, 4000) == pytest.approx(0.09)
    assert C.slab_tmin(2.4, 6.0, True, 3, 4000) == pytest.approx(max(0.08, 2.4 / 20 * C.fy_factor(4000)))
    assert C.beam_hmin(4.2, False, False, False, 4000) == pytest.approx(4.2 / 16 * C.fy_factor(4000))
    assert C.beam_hmin(4.2, True, True, False, 4000) == pytest.approx(4.2 / 21 * C.fy_factor(4000))
    assert C.fy_factor(4218.4) == pytest.approx(1.0, abs=1e-3)               # ACI table is for 60 ksi


def test_cover_by_dpt_1101_64_table_13():
    assert R.COVER["footing"] == 0.075 and R.COVER["slab"] == 0.020
    assert R.COVER["beam"] == 0.030 and R.COVER["column"] == 0.035
    assert R.COVER["slab_ext"] == 0.040                                     # (2) สัมผัสดินหรือถูกแดดฝน
    assert R.cover_of({"main": "4-DB12"}, "stump") == 0.040 and R.cover_of({"main": "4-DB20"}, "stump") == 0.050
    gb = {"kind": "beam", "ground": 1, "top": "2-DB12", "bot": "3-DB12", "h": 0.4, "stir": "RB6@0.15"}
    assert R.cover_of(gb, "beam") == 0.040
    assert R.cover_of(dict(gb, bot="3-DB20"), "beam") == 0.050
    assert R.beam_depth(gb) == pytest.approx(0.4 - 0.040 - 0.006 - 0.006)
    assert R.beam_depth(dict(gb, ground=0)) == pytest.approx(0.4 - 0.030 - 0.006 - 0.006)


def test_ground_beams_carry_their_soil_cover_from_the_library():
    from core import wanic_building as B
    lib = B.library_of({})
    assert lib["GB1"].get("ground") == 1 and not lib["B1"].get("ground")


def test_wind_dpt_1311_50_and_the_2566_table():
    assert C.WIND_LAW[:3] == ((10.0, 60.0, 100.0), (20.0, 80.0, 120.0), (40.0, 120.0, 160.0))
    assert LT.WIND_ZONES["1"] == (25.0, 1.0) and LT.WIND_ZONES["4A"] == (25.0, 1.2)
    p = dict(LT.DEFAULTS, wind_std="new", wind_zone="1", terrain="A", Iw=1.0)
    out = LT.wind(p, [(1, 3.0, 1000.0)], 10.0)
    q = 0.5 * 1.25 * 25 ** 2 / 9.81
    assert out["p"][0] == pytest.approx(q * 0.9 * 2.0 * 1.3)


def test_seismic_dpt_1301_1302_61_lower_bounds_and_period():
    assert LT.site_factors("D", 0.25, 0.1) == (1.6, 2.4)
    assert {k: v[1] for k, v in LT.SYSTEMS.items()} == {"rc_omf": 3.0, "rc_imf": 5.0, "rc_smf": 8.0, "steel_omf": 3.5}
    levels = [(1, 3.0, 50000.0), (2, 6.0, 40000.0)]
    p = dict(LT.DEFAULTS, eq_on=True, standard="new", Ss=1.5, S1=0.7, site="B", system="rc_smf", I=1.0)
    r = LT.seismic(p, levels, 10.0)
    SDS, SD1 = 2 / 3 * 1.0 * 1.5, 2 / 3 * 1.0 * 0.7
    assert r["T"] == pytest.approx(0.02 * 6.0)
    assert r["C"] >= 0.044 * SDS - 1e-12 and r["C"] >= 0.5 * 0.7 / 8.0 - 1e-12
    low = dict(p, Ss=0.05, S1=0.02, site="A")
    assert LT.seismic(low, levels, 10.0)["C"] == pytest.approx(0.01)
    st = LT.seismic(dict(p, system="steel_omf"), levels, 10.0)
    assert st["T"] == pytest.approx(min(0.03 * 6.0, 0.0466 * 6.0 ** 0.9))
    assert sum(r["F"]) == pytest.approx(r["V"])


def test_exterior_beams_take_the_weather_cover():
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)]
    lib = B.library_of(d)
    assert "RB1" in B.outer_beam_marks(d, lib) and lib["RB1"].get("exterior") == 1
    assert R.cover_of(lib["RB1"], "beam") == 0.040                          # ตาราง 13 (2)
    assert R.cover_of(dict(lib["RB1"], bot="2-DB20"), "beam") == 0.050
    assert R.cover_of({"kind": "beam", "bot": "2-DB12"}, "beam") == 0.030  # inside: ตาราง 13 (3)


def test_impact_loads_clause_16_raise_the_beam_load():
    from core import wanic_building as B
    from core import wanic_beamload_view as V
    assert B.impact_factor({"impact": "lift"}) == 2.0 and B.impact_factor({"impact": "motor"}) == 1.2
    assert B.impact_factor({"impact": "recip"}) == 1.5 and B.impact_factor({"impact": "hung"}) == 1.33
    assert B.impact_factor({}) == 1.0
    q = {"level": 1, "axis": "x", "line": 0.0, "a": 2.0, "b": 2.0, "P": 1000.0, "type": "D", "note": "ลิฟต์",
         "impact": "lift"}
    assert V.row_to_load(V.load_to_row(q)) == q
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4)]
    base = C.analyse(d)["beams"]
    d["beam_loads"] = [dict(q, level=1)]
    with_ = C.analyse(d)["beams"]
    d["beam_loads"] = [dict(q, level=1, impact="")]
    plain = C.analyse(d)["beams"]

    def total(beams):
        return sum(sum(r.reactions) for r in beams.values())
    extra = total(with_) - total(base)
    assert extra == pytest.approx(2.0 * (total(plain) - total(base)), rel=1e-6)   # +100 % of the same load
    assert total(plain) > total(base)


def test_wind_uplift_uses_06D_plus_W_without_one_third_increase():
    """กฎกระทรวง 2566 ข้อ 6 (WSD) U3 = 0.6D + W: the uplift on a purlin is the suction less 0.6 of
    the dead load, checked at the plain allowable stress (review of the 15 Dec calc book)."""
    import math
    from core import wanic_purlin as P
    s = P.CATALOG[0]
    L, sp, pitch, dead, wind = 1.2, 1.0, 20.0, 10.0, 60.0
    ru = P.purlin_check(s, L, sp, pitch, dead, 0.0, wind, 0)[3]
    up = 0.7 * wind * sp - 0.6 * (dead * sp + s.kg_m) * math.cos(math.radians(pitch))
    assert ru == pytest.approx(up * L * L / 8 * 100 / s.Sx / (0.60 * P.FY))


def test_concrete_note_follows_the_calc_fc_and_dxf_keeps_fc_prime():
    """Review 15 Dec: the S-01 note said cylinder 210 while the calc used fc′ 240; the DXF wrote «fc?»."""
    from core import wanic_drawings as D
    assert D.cube_of(240) == 280 and D.cube_of(210) == 240 and D.cube_of(180) == 210
    assert D.fc_of({"_data": {}}) == pytest.approx(240.0)
    t = D.dxf_text("fc′ 240 ≥ 30 ✓")
    assert "?" not in t and t.startswith("fc'") and "\\U+2265" in t and "\\U+2713" in t
    t.encode("cp874")


def test_a_column_pulled_up_is_checked_not_crashed():
    """Owner 15 Dec (3 storeys, a 1.5 m bay beside 6 m): «math domain error» — the short end span is lifted
    by the long one, the column pulls up on its footing. The calc now goes on: the column in tension on the
    P-M line to φAs·fy, the footing's weight and soil against the pull (FS 1.5), and the auto-design sizes it."""
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    d = B.default_data()
    R.apply_grid(d, [3.5] * 8, [1.5, 6.0], 3)
    d["settings"]["roof"] = "shed"
    d["settings"]["soil"] = 10.0
    res = C.analyse(d)
    up = [m for m in res["members"] if "แรงถอน" in m.name]
    assert up and all(m.qty > 0 for m in up)
    cols = [m for m in res["members"] if m.group == "column" and m.demand.startswith("Pu = -")]
    assert cols and all(m.ratio < 9.0 for m in cols)
    out = AU.design(d)
    assert not [m for m in out["failing"] if "แรงถอน" in m.name or m.group in ("column", "footing")]
    # the shed roof over the 6 m bay: with C 200 / C 250 in the tables the whole house passes
    assert not out["failing"]


def test_pm_curve_runs_to_pure_tension():
    spec = {"b": 0.2, "h": 0.2, "main": "4-DB12"}
    b_ = C.basis({})
    cur = C.pm_curve(spec, b_)
    assert cur[-1][0] == 0.0 and cur[-1][1] == pytest.approx(-0.90 * 4 * 1.131 * 4000, rel=0.01)
    assert C.pm_ratio(cur, 0.0, -0.5 * 0.90 * 4 * 1.131 * 4000) == pytest.approx(0.5, rel=0.02)


def test_lap_is_the_longer_of_myp_and_aci_class_b():
    """Owner 15 Dec «ทำ»: laps never shorter than ACI 318 class B (1.3 ℓd, ℓd = fy/(2.1√fc′) db to DB20)."""
    db12 = R.Bar("DB", 12, 0, 0.0, "DB12")
    ld_d = 4000 / (6.706 * 240 ** 0.5)                 # ℓd/db at fc′ 240, SD40 ≈ 38.5
    assert R.lap_length(db12) == pytest.approx(math.ceil(1.3 * ld_d) * 0.012)
    assert R.lap_length(db12) > 36 * 0.012              # longer than มยผ. 36d
    assert R.lap_length(R.Bar("RB", 9, 0, 0.0, "RB9")) == pytest.approx(0.468)   # round bars 52d unchanged
    assert str(R.db_lap_d(20)) in R.lap_text() and "ACI 318" in R.lap_text()


def test_footing_pressure_counts_the_backfill():
    """Owner 15 Dec «ทำ»: q = (P + footing + soil over it at 1.8 t/m³) / A — the allowable taken as gross."""
    from core import wanic_building as B
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    res = C.analyse(d)
    m = next(m for m in res["members"] if m.picture and "soil" in m.picture)
    pic = m.picture
    assert pic["soil"] > 0 and "ดินถมบนฐาน" in m.note
    assert pic["q"] == pytest.approx(pic["P"] / (pic["w"] * pic["l"]) / 1000)


def test_autodesign_sizes_the_columns_for_the_provinces_earthquake():
    """Owner 16 Dec: a frame that fails under the province's earthquake is made larger until it passes —
    the upper-storey section never undoes it."""
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0, 4.0], [4.0, 4.0], 3)
    d["province"] = "เชียงราย"
    d["lateral"] = {"site": "E", "Ss": 1.5, "S1": 0.6}
    out = AU.design(d)
    assert AU.lateral_bad(d) == ([], [])
    assert any("แผ่นดินไหวของจังหวัด" in w for w in out["lines"])
