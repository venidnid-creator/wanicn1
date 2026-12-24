# SPDX-License-Identifier: GPL-3.0-or-later
"""ฐานรากร่วมหลายเสา (owner, 24 Dec «ทำฐานรากร่วมหลายเสาในโปรแกรมเลยครับ»): the review of DPT-449 แบบที่ 14
found five columns 1 m apart whose caps overlapped — the program combined only two."""
import math

from core import wanic_combined as CF


FIVE = [(14.4, 7.0), (15.5, 6.0), (15.5, 7.0), (16.5, 6.0), (16.5, 7.0)]


def test_the_clusters_of_touching_footings_are_found_through_their_neighbours():
    sq = {p: (1.1, 1.1) for p in FIVE}
    sq[(20.0, 7.0)] = (1.0, 1.0)                                  # alone
    sq[(3.0, 3.0)], sq[(3.0, 3.9)] = (1.0, 1.0), (1.0, 1.0)       # a plain pair on a grid line
    assert CF.groups(sq) == [[(3.0, 3.0), (3.0, 3.9)], sorted(FIVE)]
    assert CF.multi(sq) == [sorted(FIVE)]
    assert CF.pairs(sq) == ([((3.0, 3.0), (3.0, 3.9))], [])        # the cluster is no longer «วิศวกรออกแบบเอง»


def test_a_pile_cap_under_five_columns_spreads_the_load_evenly_and_covers_every_column():
    Pus = [14000.0, 22000.0, 26000.0, 18000.0, 21000.0]
    r = CF.design_group(FIVE, Pus, 1.4, [0.25] * 5, 12000.0, piles=True, pile_b=0.18)
    assert r["ok"], r["notes"]
    tot = sum(Pus) / 1.4
    # centred on the resultant: the pile grid is symmetric about it — every pile takes the same
    assert math.isclose(r["cx"], sum(P * x for P, (x, _y) in zip(Pus, FIVE)) / sum(Pus), abs_tol=1e-3)
    assert abs(sum(dx for dx, _dy in r["pile_xy"])) < 1e-6 and abs(sum(dy for _dx, dy in r["pile_xy"])) < 1e-6
    assert r["piles"] * 12000.0 >= tot
    for x, y in FIVE:                                              # 0.15 m of concrete beyond every column
        assert abs(x - r["cx"]) + 0.125 + 0.15 <= r["w"] / 2 + 1e-6
        assert abs(y - r["cy"]) + 0.125 + 0.15 <= r["l"] / 2 + 1e-6
    sp = max(3 * 0.18, 0.60)
    xs = sorted({dx for dx, _ in r["pile_xy"]})
    ys = sorted({dy for _, dy in r["pile_xy"]})
    assert all(b - a >= sp - 1e-6 for a, b in zip(xs, xs[1:])) and all(b - a >= sp - 1e-6 for a, b in zip(ys, ys[1:]))
    assert any("ฐานรากร่วม 5 เสา" in n for n in r["notes"])


def test_a_footing_on_the_soil_under_three_columns_keeps_the_bearing_and_passes_the_slab():
    pts = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)]
    r = CF.design_group(pts, [20000.0, 15000.0, 15000.0], 1.4, [0.20] * 3, 10.0, depth=1.5)
    assert r["ok"] and r["q"] <= 10.0 + 1e-6
    ck = CF.group_check(pts, [20000.0, 15000.0, 15000.0], [0.2] * 3, r["cx"], r["cy"], r["w"], r["l"], r["t"])
    assert ck["V1"] <= ck["Vc1"] and ck["V2"] <= ck["Vc2"]


def test_the_model_designs_a_multi_column_footing_and_every_output_follows_it(tmp_path):
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_calc_cards as CC
    from core import wanic_cutting as CU
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [1.0, 1.0, 4.0], [1.0, 4.0], 2)               # columns 1 m apart: the caps touch
    out = AU.design(d)
    assert not out["failing"]
    many = [cf for cf in d["combined_footings"] if len(cf["nodes"]) >= 3]
    assert many
    E = B.elements(d)
    ft = {f["mark"]: f for f in E["footings"]}
    for cf in many:
        f = ft[cf["mark"]]
        assert sorted(map(tuple, f["nodes"])) == sorted(map(tuple, cf["nodes"]))
        assert len(B.pile_points(E["lib"][cf["mark"]], f["x"], f["y"])) == int(E["lib"][cf["mark"]]["piles"])
    res = C.analyse(d)
    for cf in many:                                               # the slab is checked, not only the piles
        m = next(m for m in res["members"] if m.name.startswith(f"{cf['mark']} ที่"))
        assert m.ok and m.strength is not None
    rows = {r["mark"]: r for r in CC.footing_rows(res, d, True)}
    assert all(rows[cf["mark"]]["nbar"] >= rows[cf["mark"]]["need"] for cf in many)
    marks = {cf["mark"] for cf in many}
    assert marks <= {i.mark for i in CU.items(E)}


def test_a_long_row_is_cut_into_footings_of_a_few_columns_that_keep_clear():
    """DPT-364: 13 columns 1.2–1.5 m apart on one line made a 16.65 m cap (a footing is at most 8 m): runs of
    ≤ 6 m, each centred on its own columns (the pile loads linear for the off-centre resultant), apart."""
    xs = [0.0, 1.3, 2.8, 4.0, 5.2, 6.7, 8.0, 9.3, 10.8, 12.0, 13.2, 14.7, 16.0]
    row = [(x, 10.5) for x in xs]
    runs = CF.split(row, [0.2] * len(row))
    assert len(runs) > 1 and sorted(p for r in runs for p in r) == row and all(len(r) >= 2 for r in runs)
    caps = []
    for r in runs:
        Pus = [12000.0 + 3000.0 * i for i in range(len(r))]         # uneven: the resultant off the middle
        c = CF.design_group(r, Pus, 1.4, [0.2] * len(r), 8000.0, piles=True, hold=0)
        assert c["ok"], c["notes"]
        assert c["w"] <= CF.GROUP_LONG + 1e-6
        assert math.isclose(c["cx"], (r[0][0] + r[-1][0]) / 2, abs_tol=0.03)
        caps.append((c["cx"] - c["w"] / 2, c["cx"] + c["w"] / 2))
    for (a0, a1), (b0, b1) in zip(caps, caps[1:]):
        assert b0 - a1 >= CF.GAP - 1e-6
