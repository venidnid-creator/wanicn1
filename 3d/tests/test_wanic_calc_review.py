# SPDX-License-Identifier: GPL-3.0-or-later
"""A user's review, 9 Dec «รายการคำนวณยังไม่ค่อยถูก … ต้องเชคดีๆ»: the checks the calculation was missing."""
import math

import pytest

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
        # clear of the wall at x = 4.9 (a wall down a flight is cut away — owner 20 Dec «บันไดไม่ตัดผนัง»)
        d["floors"][0]["stairs"] = [{"id": "s1", "x": 5.6, "y": 0.3, "dir": 1}]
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
    roof = (D_ * (C.tile_weight(s) + C.roof_frame_kg(s)) / math.cos(math.radians(float(s["pitch"]))) + L_ * b_["ll_roof"]) * \
        (9.8 + 2 * o) * (6.9 + 2 * o)
    cols = sum(D_ * float(lib[c["mark"]]["b"]) * float(lib[c["mark"]]["h"]) * gc * abs(c["z1"] - c["z0"])
               for c in E["columns"] + E["stumps"])
    hand = slab + beams + walls + roof + cols
    prog = sum(P for _k, P in res["columns"])
    # review 23 Dec: a support the continuous beam lifts off takes the simple-span reaction (the envelope,
    # more than the weight by design); without that the sum is the weight
    env = sum(Rs - Rc for _b, _j, Rc, Rs in res["uplift_env"])
    assert res["uplift_env"] and env > 0
    assert abs(prog - env - hand) / hand < 0.03, (prog, env, hand)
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
    # the reference F1 used fs 1,700 (ld 14.57); the owner (22 Dec) uses SD40 fs 1,700 too → ld = 1700·1.2/(4·35)
    assert abs(bd["u"] - 35.0) < 1e-9 and abs(bd["ld"] - 1700.0 * 1.2 / (4 * 35.0)) < 0.01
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
    txt = subprocess.run(["pdftotext", "-enc", "UTF-8", str(out), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    for tag in ("Info (", "Loads (", "Detail-column-1", "Detail-footing-1", "Detail-slab-1"):
        assert tag in txt
    assert "Tel. : 0999" in txt and "ภย.1" in txt and "Section A-A" in txt, _font_report()


def _font_report():
    """What font the book's Thai text got on this machine (the Windows runner once lost Thai in the PDF)."""
    from PySide6.QtGui import QFontDatabase, QFontInfo
    from core import wanic_calc_book as CB
    fi = QFontInfo(CB._font(30))
    fams = [f for f in QFontDatabase.families() if any(k in f for k in ("Sarabun", "Tahoma", "Leelawadee", "Laksaman"))]
    return f"book font → {fi.family()} (exact {fi.exactMatch()}); Thai-capable installed: {fams}"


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


# ---- course items (Lessons 1–18 WSD 2024) — 9 Dec «ทำทั้งหมดเลยครับ» ---------------------------

def test_wind_follows_the_terrain_and_the_height():
    # กฎกระทรวง 2566: in town 60/80/120/160 by ≤ 10/20/40/80 m; open land and the coast 100/120/160/200
    assert C.wind_by_law("urban", 8.0) == 60.0 and C.wind_by_law("urban", 15.0) == 80.0
    assert C.wind_by_law("urban", 30.0) == 120.0 and C.wind_by_law("open", 8.0) == 100.0
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 2)
    d.setdefault("calc", {})["terrain"] = "open"
    assert C.analyse(d)["basis"]["wind"] == 100.0
    d["calc"] = {"wind": 75.0}                                 # typed by hand, no terrain: kept
    assert C.analyse(d)["basis"]["wind"] == 75.0


def test_wsd_beam_stops_at_mc_without_compression_steel():
    fc, fs, b, dd, dp = 240.0, 2000.0, 20.0, 35.0, 4.0
    _n, k, j, Rr = C.wsd_kjr(fc, fs)
    assert abs(k - 1 / (1 + fs / (2.04e6 / (15100 * math.sqrt(fc)) * C.WSD_FC_RATIO * fc))) < 1e-9
    assert abs(j - (1 - k / 3)) < 1e-12
    Mc = Rr * b * dd * dd
    small = 1.0
    assert abs(C.wsd_moment(small, 0.0, fs, b, dd, dp, fc) - small * fs * j * dd) < 1e-6
    # much more tension steel and no compression bars: never past Mc = Rbd²
    assert abs(C.wsd_moment(20.0, 0.0, fs, b, dd, dp, fc) - Mc) < 1e-6
    # with compression steel it carries more
    assert C.wsd_moment(20.0, 6.0, fs, b, dd, dp, fc) > Mc


def test_pile_cap_is_checked_like_the_course():
    b_ = C.basis(B.default_data())
    spec = {"kind": "footing", "w": 1.4, "l": 0.6, "t": 0.5, "piles": 2, "bars": "DB16@0.15", "pile_b": 0.22}
    r = C.pile_cap_struct(spec, 30000.0, 0.2, b_, 240.0, 0.22)
    assert r["Mu"] > 0 and r["As"] > 0 and r["r"] < 9.9 and "Pp" in r
    assert abs(r["Pp"] - 15000.0) < 1e-6
    # F1 on one pile at least twice the pile thick; a cap on more piles ≥ 35 cm
    assert B.pile_cap_size(1, 0.26)["t"] >= 0.52 - 1e-9 and B.pile_cap_size(2, 0.26)["t"] >= 0.35


def test_slab_notes_follow_the_course():
    rm = {"name": "ระเบียง", "x": 0.0, "y": 0.0, "w": 3.0, "d": 1.5}
    n = C.slab_notes(rm, {"floor": 1}, 0.10, 290.0, 300.0, 0.0)
    assert any("2 ชั้น" in s for s in n)
    rm2 = {"name": "ห้องเก็บของ", "x": 0.0, "y": 0.0, "w": 4.0, "d": 4.0}
    assert any("3" in s and "DL" in s.upper() or "3 เท่า" in s for s in C.slab_notes(rm2, {"floor": 1}, 0.10, 100.0, 400.0, 0.0))
    # one-way minimum: simple L/20 · one end continuous L/24 · both L/28 · cantilever L/10
    fy = 4000.0
    t20 = C.slab_tmin(2.0, 6.0, True, 4, fy)
    t28 = C.slab_tmin(2.0, 6.0, True, 0, fy)
    assert t20 > t28
    assert C.slab_tmin(1.0, 4.0, True, 3, fy, cant=True) >= C.slab_tmin(1.0, 4.0, True, 3, fy)


def test_roof_deflection_limits_per_member():
    b_ = {"defl": 180.0, "defl_purlin": 240.0, "defl_rafter": 360.0, "defl_ridge": 240.0}
    assert C.defl_div(b_, "purlin") == 240.0 and C.defl_div(b_, "rafter") == 360.0
    assert C.defl_div(dict(b_, defl=400.0), "purlin") == 400.0      # never looser than the basis


def test_lean_to_chain_purlin_rafter_wall_plate():
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 1)
    d.setdefault("settings", {})["roof"] = "shed"
    names = [m.name for m in C.analyse(d)["members"] if m.group == "roof"]
    assert any(n.startswith("แป") for n in names) and any(n.startswith("จันทัน") for n in names)
    assert any(n.startswith("อเส") for n in names)
    assert not any(n.startswith(("อกไก่", "ตะเฆ่", "คานรับดั้ง", "ค้ำยัน")) for n in names)
    # the 3-D's lean-to frame (a tie, the post at the high wall, the strut half way) is designed too
    mem = [m for m in C.analyse(d)["members"] if m.group == "roof"]
    assert any(m.name.startswith("ขื่อ") for m in mem)
    assert all("ผนังสูง" in m.note for m in mem if m.name.startswith("ดั้ง"))
    plate = next(m for m in C.analyse(d)["members"] if m.name.startswith("อเส"))
    # owner 26 Dec: on the ring beam the rafters' weight goes into the beam; the plate takes the wind's lift
    assert "คานรับหลังคา" in plate.demand and "แรงยกจากลม" in plate.demand


def test_key_plan_tributary_and_controlled_work():
    from core import wanic_calc_plans as KP
    rooms = [{"x": 0.0, "y": 0.0, "w": 4.0, "d": 4.0}]
    t = KP.tributary([(0, 0), (4, 0), (0, 4), (4, 4)], rooms)
    assert all(abs(a - 4.0) < 1e-9 for a in t.values())
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 3)
    cw = KP.control_work(d)
    assert cw["controlled"] and "ภาคี" in cw["level"]
    d2 = B.default_data()
    R.apply_grid(d2, [4.0, 4.0], [4.0], 1)
    assert not KP.control_work(d2)["controlled"]


def test_spt_piles_and_the_new_sections():
    from core import wanic_pile as P
    assert P.SECTIONS["S22"][3] == 0.0484 and P.SECTIONS["S26"][3] == 0.0676
    log = P.EXAMPLE_LOG
    a, b = P.spt_capacity(log, "S22", 6.0), P.spt_capacity(log, "S22", 10.0)
    assert b["Qa"] > a["Qa"] > 0 and abs(a["Qa"] - a["Qult"] / 3.0) < 1e-9
    L = P.spt_length(log, "S22", 15.0)
    assert L is not None and P.spt_capacity(log, "S22", L)["Qa"] >= 15.0 * 1000 - 1e-6 or \
        P.spt_capacity(log, "S22", L)["Qa"] >= 15.0 - 1e-6
    # clay: skin α·Su, tip 9Su · sand (Meyerhof): skin 0.2N ≤ 10, tip 40N
    assert P.spt_unit("CL", 5)[2] == "clay" and abs(P.spt_unit("CL", 5)[1] - 9 * 3.0) < 1e-9
    assert P.spt_unit("SM", 60)[0] == 10.0


def test_precast_planks_from_the_maker_table():
    from core import wanic_precast_catalog as PC
    c = PC.select(4.0, 300.0)
    assert c and c["allow"] >= 300.0 and c["mx"] >= 4.0
    # read at the next longer tabulated span, never in between
    e = PC.TABLES["HC80x300/205.6"]
    assert PC.allow_at(e, "2Ø4", 2.1) == 930.0 and PC.allow_at(e, "2Ø4", 9.0) == 0.0
    assert not PC.select(30.0, 300.0)
    # the house's PS1 picks its plank by itself
    spc = dict(B.DEFAULT_LIB["PS1"])
    ch = C.precast_choice(spc, 3.5, 250.0)
    assert ch["key"] and ch["allow"] >= 250.0 and "CPAC" in ch["label"]
    assert C.precast_choice(dict(spc, pc_type="manual"), 3.5, 250.0)["allow"] == 300.0


def test_piboon_solid_and_hollow_planks_from_their_catalogue():
    """Piboon Concrete catalogue (2 pages from the owner): HC 80×600 untopped/5 cm topping and the
    solid plank 50×350 — case 1 (no props) picked by auto, case 3 (propped) only by name."""
    from core import wanic_precast_catalog as PC
    sp = PC.TABLES["PB-SP50x350/240"]
    assert PC.allow_at(sp, "6Ø4", 3.0) == 808.0 and PC.allow_at(sp, "4Ø4", 3.5) == 0.0
    assert PC.allow_at(PC.TABLES["PB-HC80x600/260"], "8Ø5", 5.0) == 427.0
    assert PC.allow_at(PC.TABLES["PB-HC80x600/140"], "6Ø5", 3.0) == 737.0
    c = PC.select(3.0, 400.0, 0.05, maker="Piboon")
    assert c["key"] == "PB-SP50x350/240" and c["wire"] == "4Ø4" and c["allow"] == 437.0
    assert PC.select(4.2, 300.0, 0.05, maker="Piboon")["key"] == "PB-HC80x600/260"   # past the unpropped plank
    assert not PC.select(4.2, 300.0, 0.05, maker="Piboon").get("key", "").endswith("ค้ำยัน")
    assert PC.select(3.0, 400.0)["key"].startswith("HC")                         # CPAC stays the default
    spc = dict(B.DEFAULT_LIB["PS1"], pc_maker="Piboon")
    ch = C.precast_choice(spc, 3.0, 400.0)
    assert "แผ่นตัน 50x350" in ch["label"] and "พิบูลย์คอนกรีต" in ch["label"]
    ch = C.precast_choice(dict(spc, pc_type="PB-SP50x350/240-ค้ำยัน"), 4.0, 300.0)
    assert ch["allow"] == 301.0 and "ค้ำยัน" in ch["label"]


def test_ground_slab_follows_lesson_10():
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    for rm in d["floors"][0]["rooms"]:
        rm["slab"] = "S1"
    gs = [m for m in C.analyse(d)["members"] if "พื้นวางบนดิน" in m.name]
    assert gs and all(m.ok for m in gs)
    lib = B.library_of(d)
    lib["S1"] = dict(lib["S1"], t=0.08, bars="RB9@0.35")
    d["library"] = lib
    bad = [m for m in C.analyse(d)["members"] if "พื้นวางบนดิน" in m.name]
    assert bad and not any(m.ok for m in bad)
    from core import wanic_advice as A
    ch, _tips = A.ground_slab_fix(d, "S1")
    assert ch["t"] >= 0.10 and R.parse_bar(ch["bars"]).s <= 0.30 + 1e-9


def test_column_tie_size_by_the_main_bars():
    ok = R.check("C1", {"kind": "column", "b": 0.3, "h": 0.3, "main": "4-DB25", "tie": "RB9@0.20"})
    small = R.check("C1", {"kind": "column", "b": 0.3, "h": 0.3, "main": "4-DB25", "tie": "RB6@0.20"})
    assert ok.ok and not small.ok and any("ปลอก ≥ 9" in c.text or "≥ 9 มม." in c.text for c in small.checks)


def test_five_piles_are_five_and_spacing_is_checked():
    assert len(B.pile_points({"piles": 5, "w": 1.5, "l": 1.5, "pile_b": 0.22}, 0, 0)) == 5
    b_ = C.basis(B.default_data())
    tight = {"w": 0.9, "l": 0.5, "t": 0.5, "piles": 2, "bars": "DB16@0.15"}
    r = C.pile_cap_struct(tight, 20000.0, 0.2, b_, 240.0, 0.22)
    assert any("3D" in x for x in r["extra"])


def test_seismic_detailing_from_the_small_building_manual():
    from core import wanic_seismic_detail as SD
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 2)
    d["province"] = "เชียงใหม่"
    assert SD.applies(d)
    rows = {m: (k, ok, t) for m, k, ok, t in SD.checks(d)}
    assert rows["C1"][1] and "@0.075" in rows["C1"][2] and "135°" in rows["C1"][2]
    lib = B.library_of(d)
    lib["C1"] = dict(lib["C1"], b=0.15, h=0.15)
    d["library"] = lib
    rows = {m: (k, ok, t) for m, k, ok, t in SD.checks(d)}
    assert not rows["C1"][1] and "20 ซม." in rows["C1"][2]


def test_column_ties_closer_at_the_ends_in_the_seismic_area():
    zs = R.column_tie_z(0.0, 3.0, 0.15, True)
    gaps = [(a, b - a) for a, b in zip(zs, zs[1:])]
    assert all(g <= 0.075 + 1e-9 for a, g in gaps if a < 0.5 - 1e-9 or a >= 2.5 - 1e-9)
    assert all(g <= 0.20 + 1e-9 for _a, g in gaps)
    assert R.column_tie_count(3.0, 0.15) == 21 and R.column_tie_count(3.0, 0.15, True) > 21
    from core import wanic_cutting as CU
    d = B.default_data()
    R.apply_grid(d, [4.0], [4.0], 1)

    def ties():
        return sum(it.count for it in CU.items(B.elements(d)) if it.bar == "ปลอก" and it.group == "เสา")
    n0 = ties()
    d["province"] = "เชียงใหม่"
    assert ties() > n0 > 0


# ---- the course's worked examples by hand (owner, 9 Dec «ตรวจสอบหมดแล้ว เข้าใจถูกแล้วใช่หรือไม่») ----

def test_wsd_allowable_stresses_of_the_2024_notice(monkeypatch):
    # ประกาศ มท. 30 ส.ค. 2567: fc ≤ 0.45 fc′ (≤ 65 ksc without the quality-control note); RB ≤ 1,200;
    # deformed fy < 4,000: 0.5 fy ≤ 1,500; fy ≥ 4,000: ≤ 2,000; column steel 0.40 fy ≤ 2,100 (tied ≤ 1,750)
    # the program uses 0.375fc′ (owner 22 Dec), under the notice's 0.45fc′ limit
    assert C.WSD_FC_RATIO == 0.375 and C.wsd_fc(240.0) == 90.0 and C.wsd_fc(240.0, qc=False) == 65.0
    assert C.wsd_fs(2400.0, "RB") == 1200.0 and C.wsd_fs(3000.0) == 1500.0
    assert C.wsd_fs(3900.0) == 1500.0 and C.wsd_fs(4000.0) == 1700.0
    assert C.wsd_fs_col(4000.0) == 1600.0 and C.wsd_fs_col(6000.0) * 0.85 <= 1750.0 + 1e-9
    # the course sheet (fc′ 210, SD40 fs 1,500, its fc = 0.45fc′): n 9.31 · k 0.370 · j 0.877 · R 15.32 ksc
    monkeypatch.setattr(C, "WSD_FC_RATIO", 0.45)
    n, k, j, Rr = C.wsd_kjr(210.0, 1500.0)
    assert abs(n - 9.31) < 0.02 and abs(k - 0.370) < 0.002 and abs(j - 0.877) < 0.002 and abs(Rr - 15.32) < 0.05
    # Lesson 11 stair slab d 8.5 cm, DB12@0.10: Mc = Rbd² 1,106.6 · Ms 1,264.3 kg-m
    assert abs(C.wsd_mc(210.0, 1500.0, 100.0, 8.5) / 100 - 1106.6) < 2.0
    assert abs(11.31 * 1500.0 * j * 8.5 / 100 - 1264.3) < 1.0


def test_short_column_of_the_course():
    # C2 20×20, 4-DB12, fc′ 173, SD40: P = 0.85·Ag·(0.25fc′ + 0.40fy·ρg) = 20,857.5 kg
    b_ = {"method": "WSD", "fc": 173.0, "fy_db": 4000.0, "fy_rb": 2400.0}
    assert abs(C.column_capacity({"b": 0.2, "h": 0.2, "main": "4-DB12"}, b_, 173.0) - 20857.5) < 1.0


def test_slender_column_of_the_course():
    # 30×30, 8-DB20, lu 5 m, P 30 t, M 1 t-m (fc′ 240, fy 3,900): lu/r 57.7 → R 0.608, P/R 49,332;
    # e 3.3 < eb ≈ 13.1 cm → compression governs, fa/Fa + fb/Fb ≈ 0.65–0.67 (the course 0.652)
    b_ = {"method": "WSD", "fc": 240.0, "fy_db": 3900.0, "fy_rb": 2350.0}
    w = C.wsd_column_check({"b": 0.3, "h": 0.3, "main": "8-DB20"}, b_, 240.0, 30000.0, 1000.0, 5.0)
    assert abs(w["lu_r"] - 57.74) < 0.05 and abs(w["R"] - 0.608) < 0.001
    assert abs(w["eb"] - 13.06) < 0.3 and 0.64 < w["r"] < 0.70
    # a much shorter one is a short column: R = 1
    assert C.wsd_column_check({"b": 0.3, "h": 0.3, "main": "8-DB20"}, b_, 240.0, 30000.0, 0.0, 0.5)["R"] == 1.0


def test_four_pile_cap_of_the_course(monkeypatch):
    monkeypatch.setattr(C, "WSD_FC_RATIO", 0.45)               # the course sheet's fc = 0.45fc′ (program: 0.375)
    # F4: 1.50 × 1.50 × 0.50, four I-30 piles 0.90 apart, column 25, P 87,165 kg (fc′ 210, fy 3,900):
    # M = n·P·L₀ = 2 × 21,791 × 0.325 = 14,164 kg-m → 14-DB16; t ≥ 35 cm (not 2 × the pile: that is F1's)
    b_ = {"method": "WSD", "fc": 210.0, "fy_db": 3900.0, "fy_rb": 2350.0}
    sp = {"w": 1.5, "l": 1.5, "t": 0.5, "piles": 4, "bars": "14-DB16", "pile_b": 0.3}
    pts = B.pile_points(sp, 0.0, 0.0)
    assert abs(abs(pts[0][0]) - 0.45) < 1e-9
    r = C.pile_cap_struct(sp, 87165.0, 0.25, b_, 210.0, 0.30)
    assert abs(r["Mu"] - 14164.3) < 1.0 and r["need"] == 14 and r["r_t"] < 1.0
    assert not any("3D" in x for x in r["extra"])
    assert B.pile_cap_size(4, 0.30)["t"] == 0.50 and B.pile_cap_size(1, 0.35)["t"] >= 0.70


def test_the_column_card_in_the_book_uses_the_members_check():
    # «แก้ทั้ง 2 ข้อ» 9 Dec: the card judged P alone while the members took M and the long column too
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 2)
    d.setdefault("calc", {})["method"] = "WSD"
    res = C.analyse(d)
    cards = res["cards"]
    assert cards and all("r" in c and "M" in c and c["Lu"] > 0 for c in cards)
    b_ = res["basis"]
    for c in cards:
        cap = C.column_capacity(c["spec"], b_, b_["fc"])
        assert c["r"] >= c["P"] / C.wsd_column_check(c["spec"], b_, b_["fc"], c["P"], 0.0, c["Lu"])["cap"] - 1e-9
        assert cap > 0


def test_the_drawings_state_quality_control_when_the_calculation_uses_it():
    from core import wanic_drawings as D
    d = B.default_data()
    R.apply_grid(d, [4.0], [4.0], 1)
    d.setdefault("calc", {})["method"] = "WSD"
    note = D.qc_notes(B.elements(d))
    assert note and "ควบคุมคุณภาพ" in note[0] and "65" in note[0]
    d["calc"]["qc"] = False
    assert D.qc_notes(B.elements(d)) == []
    assert C.wsd_fc(240.0, False) == 65.0
    # the stump cover on the notes: 5 cm when its bars are over 16 mm
    lib = B.library_of(d)
    st = next(m for m, v in lib.items() if v.get("kind") == "stump")
    lib[st] = dict(lib[st], main="4-DB20")
    d["library"] = lib
    assert D.stump_cover_text(B.elements(d)) == "5.0 ซม."


def test_a_column_bent_both_ways_is_checked_on_both_axes():
    """9 Dec «เสารับโมเมนต์สองแกน»: the beams of both directions bend a corner column at once —
    WSD fa/Fa + fbx/Fb + fby/Fb (ACI 318-63 1404), SDM the load contour (Bresler, α 1.15); never
    less than the old one-axis check."""
    spec = {"b": 0.2, "h": 0.2, "main": "4-DB12", "tie": "RB6@0.15"}
    one = C.wsd_column_check(spec, WSD, 240.0, 12000.0, 400.0, 2.6)
    two = C.wsd_column_check(spec, WSD, 240.0, 12000.0, 400.0, 2.6, (400.0, 400.0))
    assert two["r"] > one["r"] and "สองแกน" in two["text"]
    assert C.wsd_column_check(spec, WSD, 240.0, 12000.0, 400.0, 2.6, (400.0, 0.0))["r"] == pytest.approx(one["r"])
    r1 = C.pm_ratio(C.pm_curve(spec, SDM), 800.0, 15000.0)
    r2 = C.biaxial_ratio(spec, SDM, 15000.0, 800.0, 800.0)
    assert r2 > r1 > 0
    # a rectangular column: the curve across its long side is the stronger one
    rect = dict(spec, b=0.2, h=0.4, main="6-DB12")
    assert C.pm_mcap(C.pm_curve(rect, SDM, depth="h"), 10000.0) > C.pm_mcap(C.pm_curve(rect, SDM, depth="b"), 10000.0)


def test_the_corner_column_of_the_house_gets_its_two_moments():
    d = _grid()
    d["calc"] = {"method": "WSD"}
    res = C.analyse(d)
    corner = next(m for m in res["members"] if m.group == "column" and "(0.00, 0.00)" in m.name)
    assert "สองแกน" in corner.note and len(corner.capacity) < 50      # the table cell short, the working in the note
    assert getattr(corner, "wsd", None) and min(corner.wsd["Mxy"]) > 0


def test_the_sway_moments_are_magnified():
    """9 Dec «เสาโครงเซ»: Q = ΣP·Δ/(V·h) of the storey from the frame's own drift, δs = 1/(1 − Q)."""
    from core import wanic_lateral as LT
    d = _grid()
    d["lateral"] = {"eq_on": True}
    for c in LT.analyse(d)["checks"]:
        assert c["ds"] >= 1.0 and c["Q"] >= 0.0
        if c["Q"] < 1 / 3:
            assert c["ds"] == pytest.approx(1 / (1 - c["Q"]))


def test_the_slab_bars_keep_the_cracks_fine():
    """ACI 318 24.3.2 with fs = ⅔fy: SD40 ≤ 0.32 m, SR24 ≤ 0.53 m (the 3t / 0.45 m rule governs it)."""
    assert R.crack_smax(R.parse_bar("DB12@0.20"), 0.02) == pytest.approx(0.321, abs=0.002)
    assert R.crack_smax(R.parse_bar("RB9@0.20"), 0.02) == pytest.approx(0.535, abs=0.002)
    bad = R.check("S9", {"kind": "slab", "t": 0.15, "bars": "DB12@0.35"})
    assert any("รอยร้าว" in c.text and not c.ok for c in bad.checks)


def test_the_footing_notes_follow_the_calculation():
    """9 Dec: the spread-footing note said 10 t/m² while the calculation took the 5 entered; the pile
    heads go 7.5 cm (group) / 15 cm (single) into the cap (กฎกระทรวงฐานราก 2566 ข้อ 22), not 5 cm."""
    from core import wanic_drawings as D
    d = _grid()
    d["calc"] = {"soil": 7.0}
    E = B.elements(d)
    E["_data"] = d
    assert D.soil_of(E) == 7.0
    assert any("7 ตัน/ตร.ม." in ln for ln in D.s_notes(E) if isinstance(ln, str))
    import inspect
    from core import wanic_std_sheets as SS
    assert "0.075 ม. (เข็มกลุ่ม) / 0.15 ม. (เข็มเดี่ยว)" in inspect.getsource(SS.footing_notes)


def test_the_pile_heads_go_into_the_cap():
    """กฎกระทรวงฐานราก 2566 ข้อ 22: a group 7.5 cm, a single pile 15 cm into the cap — the 3D pile, the
    mesh on the heads, the calc's d and the cutting list's turn-up all agree; the pile length kept."""
    assert R.pile_embed({"piles": 4}) == 0.075 and R.pile_embed({"piles": 1}) == 0.15
    assert R.pile_embed({}) == 0.0 and R.mesh_bottom_cover({}) == R.COVER["footing"]
    assert R.mesh_bottom_cover({"piles": 1}) == 0.15
    d = _grid()
    lib = dict(B.library_of(d)["F1"], piles=4)
    d.setdefault("library", {})["F1"] = lib
    E = B.elements(d)
    f0 = next(f for f in E["footings"] if f["mark"] == "F1")
    emb = R.pile_embed(lib)
    mem, _ = B.structure_members(d)
    g = next(m for m in mem if "เสาเข็ม" in m.name)
    zs = [float(getattr(v, "co", v).z()) for f in g.mesh.faces for v in f.vertices]
    assert max(zs) == pytest.approx(float(f0["z0"]) + emb, abs=1e-4)
    assert max(zs) - min(zs) == pytest.approx(float(lib.get("pile_len") or 6.0), abs=1e-4)


def test_a_frame_column_bends_in_double_curvature():
    """The course (Lesson 12, no sway): single curvature R = 1.07 − 0.008·lu/r, double curvature
    R = 1.32 − 0.006·lu/r — a storey column held by beams at both ends; a stump keeps the single."""
    spec = {"b": 0.2, "h": 0.2, "main": "4-DB12", "tie": "RB6@0.15"}
    one = C.wsd_column_check(spec, WSD, 240.0, 12000.0, 300.0, 3.0)
    two = C.wsd_column_check(spec, WSD, 240.0, 12000.0, 300.0, 3.0, double=True)
    lu_r = 300.0 / (20.0 / math.sqrt(12.0))
    assert one["R"] == pytest.approx(min(1.0, 1.07 - 0.008 * lu_r))
    assert two["R"] == pytest.approx(min(1.0, 1.32 - 0.006 * lu_r)) and two["r"] < one["r"]
    d = _grid()
    d["calc"] = {"method": "WSD"}
    res = C.analyse(d)
    col = next(m for m in res["members"] if m.group == "column" and "ตอม่อ" not in m.name)
    stump = next(m for m in res["members"] if m.group == "column" and "ตอม่อ" in m.name)
    assert "โค้งสองทาง" in col.note and "โค้งทางเดียว" in stump.note


def test_the_pile_75mm_off_is_a_check():
    """กฎกระทรวงฐานราก 2566 ข้อ 28: the most loaded pile with one pile 75 mm off ≤ 1.10 × its safe load —
    part of the pile member's ratio; the auto-design adds a pile when it is not."""
    d = _grid()
    d["foundation"] = "pile"
    from core import wanic_advice as AD
    AD.apply_fixes(d)
    res = C.analyse(d)
    piles = [m for m in res["members"] if m.group == "footing" and "เข็ม" in m.name and "ต้น" in m.name]
    assert piles and all(m.ok for m in piles)
    assert any("ข้อ 28" in m.note for m in piles)


def _house(sx, sy, floors, method="SDM", foundation="spread"):
    d = B.default_data()
    R.apply_grid(d, sx, sy, floors)
    d["foundation"] = foundation
    d["calc"] = {"method": method}
    return d


def test_the_auto_design_closes_the_stirrups_for_av_min():
    """Av ≥ 3.5·bw·s/fy where Vu > Vc/2 (ACI 11.5.5): a WSD ground beam that only lacked the least
    stirrups stayed at 1.35 after «ออกแบบอัตโนมัติ» — the spacing now closes until it passes, and a WSD
    beam's strength is written Ma / Va (not φMn / φVn)."""
    from core import wanic_autodesign as AU
    d = _house([4.9, 4.9], [4.9, 2.0], 1, "WSD")
    out = AU.design(d)
    gb = [m for m in out["res"]["members"] if m.group == "beam" and m.name.startswith("GB")]
    assert gb and all(m.ok for m in gb)
    assert all(m.capacity.startswith("Ma ล่าง") and "φ" not in m.capacity for m in gb)


def test_the_wall_plate_and_the_hip_are_laid_double_when_the_largest_c_fails():
    """อเส / ตะเฆ่สัน past the largest C of the catalogue: the auto-design lays the same C two back to back
    (as the 3D and the BOQ already draw a «วางคู่» member) and the calc counts the two."""
    from core import wanic_autodesign as AU
    # owner 26 Dec (the roof handout): the plate lies on the RC ring beam along its whole length — the rafters'
    # weight goes into the beam, the plate bends only under the wind's lift between its hold-downs, so a 6 m
    # bay no longer needs a double plate; it is held at the column heads or by J-bolts between them
    d = _house([6.0, 6.0], [5.0, 5.0], 1)
    res = C.analyse(d)
    plate = [m for m in res["members"] if m.name.startswith("อเส")]
    assert plate and all(m.ok and "คานรับหลังคา" in m.demand for m in plate)
    assert all("หัวเสา" in m.capacity or "J-bolt" in m.capacity for m in plate)
    d2 = _house([3.5, 4.5, 3.5, 4.0], [4.0, 4.0, 3.0], 1)
    d2.setdefault("settings", {})["roof"] = "hip"
    out2 = AU.design(d2)
    hips = [m for m in out2["res"]["members"] if m.name.startswith("ตะเฆ่สัน")]
    assert hips and all(m.ok for m in hips)


def test_a_spread_footing_too_big_for_the_bay_is_told_to_go_on_piles():
    """Soil 5 t/m² under three storeys on a 6 m bay: the spread footing would need more than the bay —
    the advice (with the footing's own weight, as the auto-design) says piles, not a too-small size."""
    from core import wanic_advice as AD
    from core import wanic_autodesign as AU
    d = _house([6.0, 6.0], [5.0, 5.0], 3)
    d["calc"] = {**(d.get("calc") or {}), "soil": 5.0}      # the default is 10 since 20 Dec: this site is soft
    out = AU.design(d)
    bad = [m for m in out["res"]["members"] if m.group == "footing" and not m.ok]
    assert bad
    tips = [t for _n, ts in AD.advise(out["res"], d) for t in ts if "ฐานราก" in t]
    assert tips and all("เสาเข็ม" in t and "ขยายฐานเป็น 4." not in t for t in tips)
    d2 = _house([6.0, 6.0], [5.0, 5.0], 3, foundation="auto")
    d2["calc"] = {**(d2.get("calc") or {}), "soil": 5.0}
    assert not AU.design(d2)["failing"]


def test_sizes_typed_wrong_never_stop_the_calc():
    """Owner, 9 Dec: a roof beam typed a few cm deep stopped the calc («math domain error»). Now it is named as a
    failing item, the rest is computed with the standard size, and «แก้ไขให้ผ่าน» puts the standard back."""
    import copy
    from core import wanic_advice as A
    d = B.default_data()
    R.apply_grid(d, [3.0, 3.0], [3.0], 1)
    for v in (0.03, "", 40, "abc"):
        d["library"] = {"RB1": {"h": v}, "C1": {"main": "xx"}}
        res = C.analyse(d)
        names = [m.name for m in res["members"] if not m.ok]
        assert "RB1 ค่าที่ใส่ผิด: ลึก" in names and "C1 ค่าที่ใส่ผิด: เหล็ก main" in names
        assert len(res["members"]) > 10
    d["library"] = {"RB1": {"h": 0.03}}
    d3 = copy.deepcopy(d)
    A.apply_fixes(d3)
    assert B.library_of(d3)["RB1"]["h"] >= 0.15
    assert not [m for m in C.analyse(d3)["members"] if "ค่าที่ใส่ผิด" in m.name]


def test_member_bar_panel_draws():
    """A member with no force diagram shows its demand/capacity bar (never a blank panel)."""
    from PySide6.QtGui import QImage, QPainter
    from core import wanic_calc_view as V
    d = B.default_data()
    R.apply_grid(d, [3.0, 3.0], [3.0], 1)
    ms = C.analyse(d)["members"]
    w = V.DiagramWidget()
    w.resize(600, 300)
    w.show_member(ms[0])
    img = QImage(600, 300, QImage.Format_ARGB32)
    w.render(img)
    assert w.res["kind"] == "_bar"


def test_fix_adds_bars_first_then_grows_the_beam_within_limits():
    """Owner, 9 Dec: «แก้ไขให้ผ่าน» — top/bottom bars first (ρ ≤ 0.5ρb, one row, ≤ DB20), then a deeper beam
    up to h_max (L/8, 0.40–0.80 m), then wider to b_max — never bigger than that."""
    from core import wanic_advice as A
    assert A.beam_limits(4.0, 0.40, 0.20) == (0.50, 0.25)
    assert A.beam_limits(6.0, 0.40, 0.20) == (0.75, 0.40)
    assert A.beam_limits(9.0, 0.40, 0.20)[0] == 0.80
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.5], 1)
    d["calc"] = dict(d.get("calc") or {}, soil=10.0)
    A.apply_fixes(d)
    lib = B.library_of(d)
    # 4 m spans: with fc = 0.375fc′ (owner 22 Dec) GB1 needs one step deeper, never past L/8
    assert 0.40 - 1e-9 <= lib["GB1"]["h"] <= A.beam_limits(4.0, 0.40, 0.20)[0] + 1e-9
    assert not [m for m in C.analyse(d)["members"] if not m.ok]
    d = B.default_data()
    R.apply_grid(d, [5.0, 5.0], [5.0, 5.0], 2)
    d["calc"] = dict(d.get("calc") or {}, soil=10.0, method="WSD")
    A.apply_fixes(d)
    lib = B.library_of(d)
    for mk in ("GB1", "B1"):
        assert lib[mk]["h"] <= A.beam_limits(5.0, 0.40, 0.20)[0] + 1e-9
        assert max(R.parse_bar(lib[mk]["top"]).d, R.parse_bar(lib[mk]["bot"]).d) <= A.BEAM_BAR_MAX
    assert not [m for m in C.analyse(d)["members"] if not m.ok]


def test_roof_steel_made_as_light_as_still_passes():
    """Owner, 9 Dec ข้อ 2: rafters/wall plate/hip no heavier than needed, every roof member still passing."""
    from core import wanic_advice as A
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.5], 1)
    d["settings"]["roof"] = "hip"
    lines = A.apply_fixes(d)
    s = B.settings_of(d)
    assert C.section(s["rafter"])["kg_m"] < C.section("C 150×65×20×3.2")["kg_m"]
    assert any("เบาลง ยังผ่าน" in ln for ln in lines)
    roof = [m for m in C.analyse(d)["members"] if m.group == "roof"]
    assert roof and all(m.ok for m in roof)


def test_first_build_is_designed_once():
    d = B.default_data()
    R.apply_grid(d, [4.0], [4.0], 1)
    assert B.needs_first_design(d)
    d["auto_designed"] = True
    assert not B.needs_first_design(d)
    d2 = B.default_data()
    R.apply_grid(d2, [4.0], [4.0], 1)
    d2["library"] = {"C1": {"b": 0.3}}                           # the user's own sizes: never redesigned
    assert not B.needs_first_design(d2)


def test_beams_never_wider_than_the_columns():
    """Owner, 9 Dec: a beam the fix widened is never wider than its columns — the columns grow to it (and get
    the bars of the bigger section)."""
    from core import wanic_advice as A
    d = B.default_data()
    R.apply_grid(d, [6.0, 6.0], [5.0], 2)
    d["calc"] = dict(d.get("calc") or {}, soil=10.0, method="WSD")
    A.apply_fixes(d)
    lib = B.library_of(d)
    wb = max(v["b"] for v in lib.values() if v["kind"] == "beam")
    wc = min(v["b"] for v in lib.values() if v["kind"] in ("column", "stump"))
    assert wb <= wc + 1e-9
    assert not [m for m in C.analyse(d)["members"] if not m.ok]
    assert all(r.ok for r in R.check_library(lib).values())


def test_punching_matches_the_afes_sheet_of_the_real_set():
    """ไม้ขาว p. 89 (AFES 5.5.2, F1 on one PHC 0.25 pile): fc′ 280, b0 2,774.6 mm, d 443.65 mm, φ 0.85 —
    φVc1 278,537 · φVc2 389,760 · φVc3 185,691 kg; φVc the least."""
    import pytest
    from core import wanic_calc as C
    vc, (v1, v2, v3) = C.punch_vc(280.0, 2.7746, 0.44365, 0.85, True, 1.0, 40)
    assert v1 == pytest.approx(278537, rel=0.005)
    assert v2 == pytest.approx(389760, rel=0.025)
    assert v3 == pytest.approx(185691, rel=0.005)
    assert vc == min(v1, v2, v3)
    # the perimeter clipped at the footing's edges: a 0.25 stump on a 0.50-wide two-pile cap, d 0.41
    b0, n_in, al = C.crit_b0(0.0, 0.0, 0.25 + 0.41, 1.10, 0.50)
    assert n_in == 2 and al == 20 and b0 == pytest.approx(2 * 0.50)
    b0, n_in, al = C.crit_b0(0.0, 0.0, 0.66, 1.6, 1.6)
    assert n_in == 4 and al == 40 and b0 == pytest.approx(4 * 0.66)


def test_footing_afes_page_numbers_agree_with_the_card():
    from core import wanic_building as B, wanic_rc as R, wanic_advice as A, wanic_calc as C
    from core import wanic_calc_cards as CC
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 2)
    d["foundation"] = "pile"
    A.apply_fixes(d)
    res = C.analyse(d)
    lib = B.elements(d)["lib"]
    rows = CC.footing_rows(res, d, True)
    assert rows
    for r in rows:
        if r.get("nodes"):
            continue
        af = CC.footing_afes(r, lib[r["mark"]], d, res["basis"])
        ok = af["stab"]["ok"] and all(x["ok"] and x["v_ok"] for x in af["dirs"]) and af["punch"]["ok"]
        pp = af.get("pile_punch") or {}
        ok = ok and pp.get("r", 0.0) <= 1 + 1e-9
        assert ok == r["ok"], r["mark"]
        assert max(x["Mu"] for x in af["dirs"]) == pytest_approx(r["Mu"])


def pytest_approx(v):
    import pytest
    return pytest.approx(v, rel=1e-6, abs=1e-6)


def test_design_values_auto_use_from_rooms_and_remembered(tmp_path, monkeypatch):
    """Owner 15 Dec «ค่าเริ่มต้นที่ใช้ในการออกแบบ ทำให้เป็นออโต้» (ก)(ข)(ค)."""
    from core import wanic_calc as C
    room = lambda n: {"name": n, "x": 0, "y": 0, "w": 3, "d": 3}
    assert C.guess_use({"floors": [{"rooms": [room("ห้องนอน 1"), room("ห้องน้ำ")]}]}) == "house"
    assert C.guess_use({"floors": [{"rooms": [room("ห้องพัก 101")]}]}) == "condo"
    assert C.guess_use({"floors": [{"rooms": [room("ห้องเรียน 1")]}]}) == "school"
    assert C.guess_use({"floors": [{"rooms": [room(f"ห้องนอน {i}") for i in range(6)]}]}) == "condo"
    b = C.basis({"floors": [{"rooms": [room("ห้องสมุด")]}]})
    assert b["use"] == "library" and b["ll_floor"] == 600.0 and b["use_guessed"]
    b = C.basis({"calc": {"use": "office"}, "floors": [{"rooms": [room("ห้องสมุด")]}]})
    assert b["use"] == "office"                       # the user's choice is kept
    monkeypatch.setenv("WANIC_CONFIG_DIR", str(tmp_path))
    assert C.remembered() == {}
    C.remember({"fc": 280.0, "soil": 12.0, "project": "บ้านนาย ก", "engineer": "นาย ข"})
    assert C.remembered() == {"fc": 280.0, "soil": 12.0, "engineer": "นาย ข"}


def test_earthquake_columns_get_bars_before_a_bigger_section():
    """Owner 16 Dec (the DPT earthquake house 2, 2 storeys, 20×20 cm columns 4-DB16): in เชียงใหม่ the
    sway is taken by more bars first — the columns no longer grow to 60×60 cm with the least bars."""
    from core import wanic_house_gallery as G
    from core import wanic_autodesign as AU
    from core import wanic_lateral as LT
    d = G.house_data("DPT-413")
    d["province"] = "เชียงใหม่"
    out = AU.design(d)
    assert not out["failing"]
    lib = B.library_of(d)
    cols = [sp for sp in lib.values() if sp.get("kind") in ("column", "stump")]
    assert max(float(sp["b"]) for sp in cols) <= 0.30 + 1e-9
    assert "_lat_as" not in d
    assert not AU.lateral_bad(d)[0]
    assert all(c["ratio"] <= 1.0 for c in LT.analyse(d)["checks"])


def test_ground_beams_hold_the_column_feet_and_footings_stay_dpt_size():
    """Owner 16 Dec (the DPT earthquake house 2, ดินรับได้ 10 ตัน/ตร.ม., ฐานลึก 1.00 ม.: F1.00–F1.60): the
    stumps stand pinned on their spread footings and the ground beams take the column feet, so the
    footings are not sized for the whole base moment; the sway's footing sizes survive the gravity
    re-run and every lateral check passes."""
    from core import wanic_house_gallery as G
    from core import wanic_autodesign as AU
    from core import wanic_lateral as LT
    from core import wanic_frame as FR
    d = G.house_data("DPT-413")
    d["province"] = "เชียงใหม่"
    d["foundation"] = "spread"
    d.setdefault("calc", {})["soil"] = 10.0
    d.setdefault("library", {}).setdefault("F1", {})["depth"] = 1.0
    out = AU.design(d)
    assert not out["failing"]
    lat = LT.analyse(d)
    assert lat["ground_beams"] and all(g["ratio"] <= 1.0 for g in lat["ground_beams"])
    assert all(f["ratio"] <= 1.0 for f in lat["footings"])
    lib = B.library_of(d)
    used = {f_["mark"] for f_ in B.elements(d)["footings"]}       # the footings built (a mark left unused is not)
    sides = [float(sp["w"]) for mk, sp in lib.items() if sp.get("kind") == "footing" and mk in used
             and not str(sp.get("mark", mk)).startswith("CF") and float(sp.get("w", 0)) == float(sp.get("l", -1))]
    assert sides and max(sides) <= 2.0 + 1e-9
    f = FR.frames(d, "X", lat["eq"]["X"]["F"], 240.0)
    assert f["pinned"] > 0 and f["base"] and all(v[0] < 1.0 for v in f["base"].values())   # pinned feet: M ≈ 0


def test_public_building_use_and_room_live():
    """แบบสาธารณะ: ประเภทการใช้อาคารตามกฎกระทรวง 2566 ข้อ 11 (วัด มัสยิด โบสถ์ = ที่ชุมนุมคน 400, สำนักงาน 250,
    ตึกแถว 300) และห้องประชุม/ที่ละหมาด/ห้องเก็บสารบบ ในอาคารอื่นได้น้ำหนักจรของห้องนั้น"""
    from core import wanic_public_plans as PP, wanic_calc as C
    assert PP.use_of("DPT-375") == "assembly" and PP.use_of("DPT-458") == "assembly"
    assert PP.use_of("GOV-SAO-1") == "office" and PP.use_of("DPT-362") == "shophouse"
    assert PP.use_of("DPT-426") == ""
    b = {"use": "office", "ll_floor": 250.0}
    assert C.room_live(b, {"name": "ห้องประชุมสภา"})[0] == 400.0
    assert C.room_live(b, {"name": "ห้องเก็บสารบบ"})[0] == 500.0
    assert C.room_live({"use": "house", "ll_floor": 200.0}, {"name": "ห้องอเนกประสงค์"})[0] == 200.0
    data = {"floors": [{"rooms": [{"name": "ห้องพักรับรอง"}, {"name": "ห้องสำนักงาน 1"}]}]}
    assert C.guess_use(data) == "office"
    assert any("ข้อ 11" in t for t in PP.source_lines("DPT-457"))


# ---- 24 Dec: the owner's files, items 21/22 ----

def test_a_book_with_a_failing_member_is_a_draft_not_for_approval(tmp_path):
    """Item 22: the old book of อาคาร 1 showed «ไม่ผ่าน 1 จาก 93» under «ISSUED FOR APPROVAL»."""
    import subprocess
    from core.wanic_calc_book import make_book
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    info = {k: C.basis(d).get(k, "") for k in C.INFO_KEYS}
    res = C.analyse(d)
    res["members"][0].ratio = 1.5                      # one member fails
    n = sum(1 for m in res["members"] if not m.ok)
    out = tmp_path / "b.pdf"
    make_book(res, d, out, info)
    txt = subprocess.run(["pdftotext", "-enc", "UTF-8", "-l", "2", str(out), "-"],
                         capture_output=True).stdout.decode("utf-8", "replace")
    assert "DRAFT" in txt and f" {n} ชิ" in txt and "อนุญาต" in txt and "ISSUED FOR APPROVAL" not in txt, _font_report()
