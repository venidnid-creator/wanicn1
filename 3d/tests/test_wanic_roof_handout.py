# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 26 Dec — a professional's roof design handout compared with the program: the rafter's eave is a
cantilever (its moment and the larger load on the wall plate), the hip's eave too, the covering's weight
with the battens, sarking and a ceiling under the rafters, sag rods past 3 m, and each covering's pitch
and spacings."""
import pytest

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_rc as R


def _house(**st):
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.5], 1)
    d.setdefault("settings", {}).update(st)
    return d


def _roof(d, start):
    return [m for m in C.analyse(d)["members"] if m.group == "roof" and m.name.startswith(start)]


def test_the_handout_rafter_numbers():
    # handout p.7: w 135 kg/m, eave 1.20, back span 2.00 → reactions 345.6 / 86.4, M− 97.2, M+ 27.648
    w, a, L = 135.0, 1.2, 2.0
    R_far = w * L / 2 - w * a * a / (2 * L)
    assert R_far == pytest.approx(86.4)
    assert w * (L + a) - R_far == pytest.approx(345.6)
    assert w * a * a / 2 == pytest.approx(97.2)
    assert R_far ** 2 / (2 * w) == pytest.approx(27.648)


def test_a_long_eave_is_checked_and_loads_the_wall_plate():
    short = _roof(_house(overhang=0.3), "อเส")[0]
    long_ = _roof(_house(overhang=1.2), "อเส")[0]
    assert long_.ratio > short.ratio * 1.3
    raf = [m for m in _roof(_house(overhang=1.2), "จันทัน") if "แรงลม" not in m.name][0]
    assert "ชายคายื่น" in raf.demand and "แรงลงอเส" in raf.demand
    hip = _roof(_house(overhang=1.2), "ตะเฆ่สัน")[0]
    assert "ช่วงยื่นชายคา" in hip.demand


def test_the_fix_to_pass_doubles_the_wall_plate_like_the_handout():
    from core import wanic_advice as A
    d = _house(overhang=1.2)
    A.apply_fixes(d)
    assert all(m.ratio <= 1.0 for m in C.analyse(d)["members"] if m.group == "roof")


def test_the_covering_weights():
    s = B.settings_of(_house(tile="R1"))
    base = C.tile_weight(s)
    assert base == pytest.approx(54.0)                           # concrete tile, handout 54 kg/m²
    assert C.tile_weight(dict(s, sarking=True)) == pytest.approx(base + 6.0)
    assert C.tile_weight(dict(s, roof_ceiling=True)) == pytest.approx(base + 25.0)
    frame = C.roof_frame_kg(s)
    assert frame == pytest.approx(C.section(s["purlin"])["kg_m"] / s["purlin_sp"]
                                  + C.section(s["rafter"])["kg_m"] / s["rafter_sp"])
    # the ridge carries the purlins and rafters now: a sarking adds to it
    r0 = _roof(_house(), "อกไก่")[0].ratio
    r1 = _roof(_house(sarking=True), "อกไก่")[0].ratio
    assert r1 > r0


def test_sag_rods_past_three_metres():
    d = _house(rafter_sp=3.5, roof="gable")
    p = [m for m in _roof(d, "แป") if "แรงลม" not in m.name][0]
    assert "เหล็กยึดแป RB9 1 แนว" in p.demand
    p1 = [m for m in _roof(_house(), "แป") if "แรงลม" not in m.name][0]
    assert "เหล็กยึดแป" not in p1.demand


def test_the_covering_row_warns_on_pitch_and_facing():
    row = _roof(_house(tile="R1", pitch=30.0), "วัสดุมุง")[0]
    assert "35°" in row.capacity and row.ratio == 0.0
    row = _roof(_house(tile="R1", pitch=38.0, purlin_face="eave"), "วัสดุมุง")[0]
    assert "35°" not in row.capacity and "หันปากลง" in row.capacity
    assert "shear center" in row.note
