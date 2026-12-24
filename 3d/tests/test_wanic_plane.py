# SPDX-License-Identifier: GPL-3.0-or-later
"""Least squares that is not linear: the slides' triangle and curve fit, then networks of distances, angles and azimuths."""
import math
import random

import numpy as np
import pytest

from core import wanic_adjust as A

D, G, Z = A.DIST, A.ANGLE, A.AZIMUTH


def test_the_right_angled_triangle_of_the_slides():
    """Sides 3.1, 3.9 and hypotenuse 5.1: X 3.1367, Y 3.9462, v 0.0367 0.0462 −0.0590."""
    def model(x):
        h = math.hypot(*x)
        return np.array([[1, 0], [0, 1], x / h]), np.array([3.1 - x[0], 3.9 - x[1], 5.1 - h])
    r = A.nonlinear(model, [3, 4], [1, 1, 1])
    assert r["r"] == 1 and np.allclose(r["x"], [3.1367, 3.9462], atol=6e-5)
    assert np.allclose(r["v"], [.0367, .0462, -.0590], atol=6e-5)


TRUE = {"A": (662000., 1521000.), "B": (662400., 1521050.), "C": (662380., 1521410.), "D": (661950., 1521390.), "E": (662200., 1521230.)}


def seen(kind, s, f, t, noise=0.):
    a, c = TRUE[s], TRUE[t]
    v = math.dist(a, c) if kind == D else A._az(a, c) - (A._az(a, TRUE[f]) if kind == G else 0)
    return kind, s, f, t, (v + noise * .003 if kind == D else (v + noise * 5 / 3600) % 360), 3 if kind == D else 5


WHO = [(D, a, "", b) for a, b in ("AE", "BE", "CE", "DE", "BC", "CD", "DA")] + [
    (G, "A", "B", "E"), (G, "A", "E", "D"), (G, "B", "C", "E"), (G, "C", "D", "E"), (G, "D", "A", "E"), (G, "E", "A", "B")]


def test_exact_readings_give_back_the_true_points():
    fixed = {k: TRUE[k] for k in "AB"}
    r = A.plane_network(fixed, [seen(*w) for w in WHO])
    assert r["r"] == 13 - 6 and r["s0"] < 1e-3
    for k in "CDE":
        assert math.dist((r["points"][k]["E"], r["points"][k]["N"]), TRUE[k]) < 1e-5


def test_noise_gives_sigma_zero_about_one_and_true_errors_inside_the_ellipse():
    rnd = random.Random(7)
    fixed, s2, hit, m = {k: TRUE[k] for k in "AB"}, [], 0, 200
    for _ in range(m):
        r = A.plane_network(fixed, [seen(*w, noise=rnd.gauss(0, 1)) for w in WHO])
        s2.append(r["s0"] ** 2)
        p = r["points"]["C"]
        dE, dN, t = p["E"] - TRUE["C"][0], p["N"] - TRUE["C"][1], math.radians(p["az"])
        along, across = dE * math.sin(t) + dN * math.cos(t), dE * math.cos(t) - dN * math.sin(t)
        hit += (along / (p["a"] / r["s0"])) ** 2 + (across / (p["b"] / r["s0"])) ** 2 < 1
    assert abs(sum(s2) / m - 1) < .12
    assert abs(hit / m - .393) < .1                 # one-sigma ellipse holds 39.3 %


def test_a_blunder_stands_out():
    obs = [seen(*w) for w in WHO]
    obs[4] = (*obs[4][:4], obs[4][4] + .10, 3)      # 10 cm wrong on B–C
    r = A.plane_network({k: TRUE[k] for k in "AB"}, obs)
    assert max(r["obs"], key=lambda o: o["t"] or 0) is r["obs"][4] and r["obs"][4]["v"] < 0


def test_intersection_azimuths_and_trilateration():
    fixed = {k: TRUE[k] for k in "AB"}
    r = A.plane_network(fixed, [seen(Z, "A", "", "E"), seen(Z, "B", "", "E")])
    assert r["r"] == 0 and r["s0"] is None and math.dist((r["points"]["E"]["E"], r["points"]["E"]["N"]), TRUE["E"]) < 1e-5
    two = [seen(D, "A", "", "E"), seen(D, "B", "", "E")]
    with pytest.raises(ValueError, match="ประมาณ"):
        A.plane_network(fixed, two)                 # either side of A–B: the user has to say which
    r = A.plane_network(fixed, two, {"E": (662210, 1521200)})
    assert math.dist((r["points"]["E"]["E"], r["points"]["E"]["N"]), TRUE["E"]) < 1e-5


def test_what_cannot_be_adjusted():
    fixed = {k: TRUE[k] for k in "AB"}
    for f, obs in (({}, [seen(D, "A", "", "E")]), (fixed, [seen(D, "A", "", "B")]), (fixed, [seen(D, "A", "", "E")]),
                   (fixed, [("x", "A", "", "E", 1, 1)]), (fixed, [(D, "A", "", "E", 1, 0)]), (fixed, [(G, "A", "", "E", 1, 1)]),
                   ({"A": TRUE["A"]}, [seen(D, "A", "", "E"), seen(D, "A", "", "E")]),
                   ({**fixed, "Q": (0, 0)}, [seen(*w) for w in WHO])):
        with pytest.raises(ValueError):
            A.plane_network(f, obs, {"E": TRUE["E"]} if "E" in obs[0] else None)


def test_the_tab():
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    p = SurveyPanel()
    p.adjust_plane()
    assert "r = 3" in p.pn_out.toPlainText() and p.pn_pts.item(2, 0).text() == "C"
    e, n = (float(p.pn_pts.item(2, c).text().replace(",", "")) for c in (1, 2))
    assert math.dist((e, n), (1100, 1300)) < .01
    assert p.pn_res.rowCount() == 5
