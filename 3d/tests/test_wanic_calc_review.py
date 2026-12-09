# SPDX-License-Identifier: GPL-3.0-or-later
"""A user's review, 9 Dec «รายการคำนวณยังไม่ค่อยถูก … ต้องเชคดีๆ»: the checks the calculation was missing."""
import math

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_rc as R

SDM = {"method": "SDM", "fc": 240.0, "fy_db": 4000.0, "fy_rb": 2400.0, "qc": True}
WSD = dict(SDM, method="WSD")


def test_beam_depth_from_the_bars():
    spec = {"b": 0.2, "h": 0.4, "bot": "2-DB20", "top": "2-DB12", "stir": "RB9@0.15"}
    assert abs(R.beam_depth(spec) - (0.4 - 0.03 - 0.009 - 0.010)) < 1e-9
    assert abs(C.beam_capacity(spec, SDM, 240.0)["d"] - R.beam_depth(spec)) < 1e-12


def test_balanced_steel_by_hand():
    # fc′ 240, fy 4,000: β1 0.85 → ρb = 0.85·0.85·240/4000 · 6120/10120 = 0.02622
    assert abs(C.rho_bal(240.0, 4000.0) - 0.85 * 0.85 * 240 / 4000 * 6120 / 10120) < 1e-12
    assert abs(C.rho_bal(350.0, 4000.0) / C.rho_bal(280.0, 4000.0) - 0.80 / 0.85 * 350 / 280) < 1e-9


def test_over_reinforced_beam_gains_no_strength():
    a = {"b": 0.2, "h": 0.3, "bot": "6-DB25", "top": "2-DB12", "stir": "RB6@0.10"}
    b = dict(a, bot="8-DB25")
    ca, cb = C.beam_capacity(a, SDM, 240.0), C.beam_capacity(b, SDM, 240.0)
    assert "bot" in ca["over"] and abs(ca["bot"] - cb["bot"]) < 1e-6
    d = R.beam_depth(a) * 100
    As = 0.75 * C.rho_bal(240.0, 4000.0) * 20 * d
    aa = As * 4000 / (0.85 * 240 * 20)
    assert abs(ca["bot"] - 0.9 * As * 4000 * (d - aa / 2) / 100) < 1e-6


def test_stirrups_count_no_more_than_2_1_root_fc():
    spec = {"b": 0.2, "h": 0.4, "bot": "3-DB16", "top": "2-DB12", "stir": "RB9@0.025"}
    cap = C.beam_capacity(spec, SDM, 240.0)
    d = R.beam_depth(spec) * 100
    assert abs(cap["V"] - 0.85 * (0.53 + 2.1) * math.sqrt(240) * 20 * d) < 1e-6


def test_footing_slab_shear_and_punching_by_hand():
    spec = {"w": 1.2, "l": 1.2, "t": 0.3, "bars": "DB12@0.15"}
    Pu, c = 40000.0, 0.2
    r = C.footing_struct(spec, Pu, c, SDM, 240.0)
    d = 0.3 - 0.075 - 0.012
    qu = Pu / 1.44
    assert abs(r["V1"] - qu * 1.2 * ((1.2 - c) / 2 - d)) < 1e-6
    assert abs(r["V2"] - qu * (1.44 - (c + d) ** 2)) < 1e-6
    assert abs(r["Vc2"] - 0.85 * 1.06 * math.sqrt(240) * 4 * (c + d) * 100 * d * 100) < 1e-6
    w = C.footing_struct(spec, Pu, c, WSD, 240.0)                  # WSD punching 0.53 √fc′
    assert abs(w["Vc2"] - 0.53 * math.sqrt(240) * 4 * (c + d) * 100 * d * 100) < 1e-6
    thin = C.footing_struct(dict(spec, t=0.2), 60000.0, c, SDM, 240.0)
    assert thin["r"] > 1.0


def test_the_model_fails_a_footing_the_book_fails():
    from core import wanic_building as B
    data = B.default_data()
    R.apply_grid(data, [4.9, 4.9], [4.9, 2.0], 2)
    data["foundation"] = "spread"
    res = C.analyse(data)
    for m in res["members"]:
        if m.group == "footing" and m.picture and "struct" in m.picture:
            assert m.ratio >= m.picture["struct"]["r"] - 1e-9
            break
    else:
        raise AssertionError("no footing with its slab check")


def _grid(stair=False, free=False):
    from core import wanic_building as B
    d = B.default_data()
    R.apply_grid(d, [4.9, 4.9], [4.9, 2.0], 2)
    d["foundation"] = "spread"
    if stair:
        d["floors"][0]["stairs"] = [{"id": "s1", "x": 5.2, "y": 0.3, "dir": 1}]
    if free:
        d["free"] = {"beams": [{"pts": [[2.45, 0, 3.0], [2.45, 4.9, 3.0]], "mark": "B1"}]}
    return d


def test_the_building_weighs_what_reaches_the_footings():
    """Roof → slabs → beams → columns → footings, and back: the sum at the footings is the weight of
    every part, by hand (9 Dec: the moment-equivalent slab load made it 15 % more, the roof 31 %)."""
    from core import wanic_building as B
    d = _grid()
    res = C.analyse(d)
    b_ = res["basis"]
    D_, L_ = C.factors(b_)
    E = B.elements(d)
    s, lib, gc = E["settings"], E["lib"], b_["concrete"]
    slab = sum((D_ * (float(lib[sl["mark"]].get("t", .1)) * gc + b_["finish"]) + L_ * b_["ll_floor"])
               * sl["room"]["w"] * sl["room"]["d"] for sl in E["slabs"])
    beams = sum(D_ * float(r.spec["b"]) * float(r.spec["h"]) * gc * sum(sp.L for sp in r.spans)
                for r in res["beams"].values())
    walls = sum(D_ * b_["wall_kg_m2"] * (float(s["floor_h"]) - 0.4) * math.dist(w["p0"], w["p1"])
                for w in E["walls"])
    o = float(s["overhang"])
    roof = (D_ * C.tile_weight(s) / math.cos(math.radians(float(s["pitch"]))) + L_ * b_["ll_roof"]) * \
        (9.8 + 2 * o) * (6.9 + 2 * o)
    cols = sum(D_ * float(lib[c["mark"]]["b"]) * float(lib[c["mark"]]["h"]) * gc * abs(c["z1"] - c["z0"])
               for c in E["columns"] + E["stumps"])
    hand = slab + beams + walls + roof + cols
    prog = sum(P for _k, P in res["columns"])
    assert abs(prog - hand) / hand < 0.03, (prog, hand)
    for r in res["beams"].values():                     # each beam: the loads on it = its reactions
        assert abs(sum(C._span_loads(sp)[0] for sp in r.spans) - sum(r.reactions)) < 1.0


def test_a_stair_weighs_on_the_columns():
    a = sum(P for _k, P in C.analyse(_grid())["columns"])
    b = sum(P for _k, P in C.analyse(_grid(stair=True))["columns"])
    assert b > a + 1000


def test_a_free_beam_slab_is_not_counted_twice():
    a = sum(P for _k, P in C.analyse(_grid())["columns"])
    b = sum(P for _k, P in C.analyse(_grid(free=True))["columns"])
    own = 1.4 * 0.2 * 0.4 * 2400 * 4.9
    assert own < b - a < own + 0.03 * a                # its own weight, no second copy of the slab


def test_lipped_channel_from_the_table():
    s = C.section("C 75×45×15×2.3")
    assert s["table"] and abs(s["S"] - 9.32e-6) < 1e-12 and abs(s["kg_m"] - 3.08) < 1e-9


# ---- 9 Dec: the seven items from the reference calc book (ตรวจรายการคำนวณตัวอย่าง) ----

def test_purlin_bends_both_axes_and_takes_the_wind_across_the_slope():
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    res = C.analyse(d)
    pur = next(m for m in res["members"] if m.group == "roof" and m.name.startswith("แป ")
               and "แรงยก" not in m.name)
    assert "My" in pur.demand and "แกนรอง" in pur.demand and "P(n)" in pur.note
    raf = next(m for m in res["members"] if m.group == "roof" and m.name.startswith("จันทัน ")
               and "แรงยก" not in m.name)
    assert "P(n)" in raf.note and "My" not in raf.demand


def test_a_section_knows_its_weak_axis_and_its_deep_way():
    c = C.section("C 100×50×20×2.3")
    assert 5.5e-6 < c["Sy"] < 7.0e-6                      # JIS Zy 6.06 cm³
    box = C.section("▭ 100×50×2.3")
    assert box["S"] > box["Sy"] and 15e-6 < box["S"] < 19e-6


def test_footing_bond_and_anchorage_like_the_reference():
    from core import wanic_rc as R
    b_ = C.basis({"calc": {"method": "WSD", "fc": 173.0, "fy_db": 4000.0}})
    bd = C.bond(R.parse_bar("DB12@0.25"), b_, 173.0, 2815.12, 0.20, 3, 0.40 - 0.075)
    assert abs(bd["u"] - 35.0) < 1e-9 and abs(bd["ld"] - 14.57) < 0.01      # the reference F1
    assert bd["r"] < 1.0 and not bd["hook"]


def test_the_book_has_the_designer_the_loads_the_details(tmp_path):
    import subprocess
    from core import wanic_rc as R
    from core.wanic_calc_book import make_book
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    d.setdefault("calc", {}).update(owner="เจ้าของ", phone="0999", license_no="ภย.1")
    info = {k: C.basis(d).get(k, "") for k in C.INFO_KEYS}
    out = tmp_path / "b.pdf"
    make_book(C.analyse(d), d, out, info)
    txt = subprocess.run(["pdftotext", str(out), "-"], capture_output=True, text=True).stdout
    for tag in ("Info (", "Loads (", "Detail-column-1", "Detail-footing-1", "Detail-slab-1"):
        assert tag in txt
    assert "Tel. : 0999" in txt and "ภย.1" in txt and "Section A-A" in txt


# ---- 9 Dec: QuickDesign (DrawExcel / EST) ----

def test_beam_moments_go_into_the_columns_by_their_stiffness():
    res = C.analyse(_grid())
    assert res["col_frame"] and all(v >= 0 for v in res["col_frame"].values())
    assert any(abs(m) > 50 for r in res["beams"].values() for m in (getattr(r, "joint_M", None) or []))
    # a spring at a joint: the fixed-end moment shared, the far span gets less than a pin would give it
    sp = [C.Span(4.0, 1000.0), C.Span(4.0, 1000.0)]
    free, held = C.solve_beam(sp), C.solve_beam(sp, springs=[1e9, 0.0, 1e9])
    assert held.joint_M[0] < -100 and held.Mmax < free.Mmax


def test_hipped_roof_lists_hip_rafters_king_posts_and_the_sloping_area():
    d = _grid()
    d.setdefault("settings", {})["roof"] = "hip"
    names = [m.name for m in C.analyse(d)["members"] if m.group == "roof"]
    assert any(n.startswith("พื้นที่หลังคา") for n in names)
    assert any("ตะเฆ่สัน" in n for n in names) and any("ดั้ง" in n for n in names)


def test_private_boq_takes_the_preliminaries_site_and_air_con():
    from core import wanic_private_est as P
    d = _grid()
    base = P.compute(d)["total"]
    d["private_est"] = {"extras": {"ค่าเซ็นแบบวิศวกร": {"qty": 1, "lab": 10000},
                                   "เครื่องปรับอากาศ 12,000 BTU พร้อมติดตั้ง": {"qty": 2, "mat": 15000},
                                   "รั้วอิฐบล็อก": {"qty": 0, "mat": 900}}}
    r = P.compute(d)
    got = {ln["desc"]: ln for _n, _c, lines in r["cats"] for ln in lines if ln.get("extra")}
    assert set(got) == {"ค่าเซ็นแบบวิศวกร", "เครื่องปรับอากาศ 12,000 BTU พร้อมติดตั้ง"}   # qty 0 is left out
    assert got["เครื่องปรับอากาศ 12,000 BTU พร้อมติดตั้ง"]["total"] == 30000 and r["total"] > base + 40000


def test_one_footing_size_for_the_whole_building():
    from core import wanic_autodesign as AU
    d = _grid()
    AU.design(d)
    marks = {f["mark"] for f in B.elements(d)["footings"] if not f["mark"].startswith("CF")}
    d2 = _grid()
    d2["footing_one_size"] = True
    AU.design(d2)
    used = {f["mark"] for f in B.elements(d2)["footings"] if not f["mark"].startswith("CF")}
    assert len(used) == 1 and len(marks) >= 1                 # footings that overlap still combine (CF)
    side = float(B.library_of(d2)[used.pop()]["w"])
    assert side >= max(float(B.library_of(d)[m]["w"]) for m in marks) - 1e-9


def test_a_timber_stair_checks_its_treads_and_stringers():
    from core import wanic_stair as ST
    d = _grid(stair=True)
    d["floors"][0]["stairs"][0].update(material="timber")
    dz = ST.designs(d)[0]
    names = [m.name for m in dz["members"]]
    assert dz["timber"] and any("ลูกนอนไม้" in n for n in names) and any("แม่บันไดไม้" in n for n in names)
    assert not any("คานรับชานพัก" in n for n in names) and not ST.bar_pieces(d)
    thin = dict(d["floors"][0]["stairs"][0], stringer="0.025x0.10")
    worse = ST.design(thin, B.settings_of(d), C.basis(d))
    assert max(m.ratio for m in worse["members"] if "แม่บันได" in m.name) > \
        max(m.ratio for m in dz["members"] if "แม่บันได" in m.name)
