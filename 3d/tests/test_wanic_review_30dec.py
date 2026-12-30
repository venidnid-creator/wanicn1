# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec: the front gable left open over the entry, column bars on two faces only, the ground beam
widened without its least stirrups, footing meshes too close."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_autodesign as AU, wanic_building as B, wanic_house_gallery as HG, wanic_rc as R

CODE = "WANICNSURVEY-GABLE-1-012"


def test_main_gable_boarded_down_to_the_front_gables():
    d = HG.house_data(CODE)
    lines, s = B.roof_lines(d), B.settings_of(d)
    front = [c for c in B.gable_cladding(lines, s) if abs(c["p0"][1] - c["p1"][1]) < 1e-6 and 0.5 < c["p0"][1] < 1.5]
    assert front and front[0].get("prof"), "the main gable over the porch/bedroom gables is boarded down"
    old_base = 4.0                                     # it stopped above the higher front ridge (zb 4.10)
    assert front[0]["zb"] < old_base and front[0]["L"] > 7.5


def test_column_bars_symmetric_on_four_faces():
    for n in (8, 12, 16):
        pts = R.column_bar_points(0.40, 0.40, 0.045, n)
        xs = sorted(round(p[0], 4) for p in pts)
        ys = sorted(round(p[1], 4) for p in pts)
        assert xs == sorted(-x for x in xs) and ys == sorted(-y for y in ys)
        cx = 0.40 / 2 - 0.045
        per_face = [sum(1 for p in pts if abs(p[1] + cx) < 1e-6), sum(1 for p in pts if abs(p[1] - cx) < 1e-6),
                    sum(1 for p in pts if abs(p[0] + cx) < 1e-6), sum(1 for p in pts if abs(p[0] - cx) < 1e-6)]
        assert len(set(per_face)) == 1, (n, per_face)


def test_widened_ground_beam_gets_its_least_stirrups():
    d = HG.house_data(CODE)
    assert AU._min_stirrup(d, "RB6@0.15", 0.25) == "RB6@0.15"
    assert AU._min_stirrup(d, "RB6@0.15", 0.35) == "RB6@0.1"


def test_gable_house_passes_after_design_with_footing_mesh_at_least_10_cm():
    from core import wanic_calc as C
    d = HG.house_data(CODE)
    d["province"] = "ภูเก็ต"
    AU.design(d)
    r = C.analyse(d)
    assert not [m.name for m in r["members"] if not m.ok] and not (r.get("extra") or [])
    for mk, sp in B.library_of(d).items():
        if sp.get("kind") == "footing" and sp.get("bars"):
            assert R.parse_bar(sp["bars"]).s >= AU.FOOT_S_MIN - 1e-9, (mk, sp["bars"])


def test_unpriced_boq_cells_show_dashes():
    from core import wanic_drawings as D, wanic_quantities as Q, wanic_takeoff as T
    d = HG.house_data(CODE)
    r = Q.priced(d)
    _s, body = D.boq_rows(r)
    assert any(D.DASH in cells for _k, cells in body)
    ln = next(x for x in r["lines"] if x.get("missing") and "ค่าแรง" in x["missing"])
    assert T.price_dash(ln, "lab") == T.PRICE_DASH
    td = {"settings": {}, "rates": Q.to_rates(r)}
    sh = T._pr1(T.compute([], td), T.settings_of(td))
    assert any(c == T.PRICE_DASH for row in sh.rows for c, _st in row)
