# SPDX-License-Identifier: GPL-3.0-or-later
"""A user's review, 9 Dec «รายการคำนวณยังไม่ค่อยถูก … ต้องเชคดีๆ»: the checks the calculation was missing."""
import math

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
