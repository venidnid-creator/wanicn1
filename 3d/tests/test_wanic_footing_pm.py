"""ฐานรากแผ่รับโมเมนต์ — checked against the owner's sheet «Isolate_Foundation_Design_Rev_A» F1."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import wanic_footing_pm as FP  # noqa: E402


def _sheet(**kw):
    f = FP.FootingPM(P=10, Hx=2, Hy=2, Mx=5, My=5, Pu=20, Hux=0, Huy=0, Mux=10, Muy=10, fc=300, fy=4000,
                     gc=2.4, gs=1.92, Lx=3, Ly=3, Lz=0.45, cover=0.075, Cx=0.5, Cy=0.5, C1=0.3, C2=0.75,
                     qa=30, mu=0.4, db=0.016)
    for k, v in kw.items():
        setattr(f, k, v)
    return f, FP.design(f)


def test_soil_and_stability_match_the_sheet():
    _f, r = _sheet()
    assert abs(r["T2"] - 20.35) < 1e-6 and abs(r["T3"] - 32.95) < 1e-6
    assert abs(r["MX"] - 8.0) < 1e-9 and abs(r["MY"] - 8.0) < 1e-9
    assert abs(r["q0"] - 3.66111) < 1e-4
    assert abs(r["qmax"] - 7.21667) < 1e-4 and abs(r["qmin"] - 0.10556) < 1e-4
    assert abs(r["fs_slide"] - 2.87792) < 1e-4 and abs(r["fs_slide_soil"] - 4.65983) < 1e-4
    assert abs(r["fs_ot_x"] - 3.815625) < 1e-6


def test_slab_matches_the_sheet():
    _f, r = _sheet()
    x = r["X"]
    assert abs(x["Mu"] - 10.41667) < 1e-4 and abs(x["Vu1"] - 11.77333) < 1e-4
    assert abs(x["phiVc1"] - 85.91) < 0.05
    assert abs(r["Vu2"] - 19.44444) < 1e-4 and abs(r["b0"] - 3.468) < 1e-9
    assert abs(r["phiVc2"] - 198.62) < 0.05
    assert abs(x["Ru"] - 2.86439) < 1e-3 and abs(x["As_req"] - 7.93) < 0.01
    assert abs(x["As"] - 24.3) < 1e-6 and x["n"] == 13
    assert r["ratio"] <= 1.0


def test_uplift_and_overturning_fail():
    _f, r = _sheet(Mx=40, My=0, Hx=0, Hy=0)
    assert r["qmin"] < 0 and r["ratios"]["q_min"] > 1 and r["ratios"]["overturn_x"] > 1
    assert len(FP.lines(_f, r)) == 10


def test_lateral_analysis_checks_the_spread_footings():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_building as B, wanic_lateral as LT, wanic_rc as R
    from core.wanic_lateral_view import footing_rows, summary
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    d["lateral"] = {"eq_on": False}
    lat = LT.analyse(d)
    assert lat["footings"], "every spread footing under a ground-floor column gets the lateral check"
    f = lat["footings"][0]
    assert f["case"] in ("D + 0.75(L + W)", "0.6D + W") and len(f["lines"]) == 10
    assert len(footing_rows(lat)) == len(lat["footings"])
    assert any("ฐานรากแผ่" in ln for ln in summary(lat))
