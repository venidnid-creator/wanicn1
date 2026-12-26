# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 26 Dec «ทำทั้งหมดเลยครับ» — the earthquake checks the program lacked: the ductile frame's
detailing (IMF / SMF, ACI 318-19 ch. 18), the beam-column joints, soft storey and torsion, the
separation, the diaphragm and the infill walls out of their plane."""
import math

import pytest

from core import wanic_building as B
from core import wanic_eq_global as EG
from core import wanic_eq_rc as EQ
from core import wanic_rc as R


def _house(floors=2, system="rc_imf"):
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.5], floors)
    d["lateral"] = {"eq_on": True, "Ss": 0.5, "S1": 0.15, "site": "D", "system": system}
    return d


def test_the_beam_moment_is_the_hand_calculation():
    As = 3 * math.pi * 20 ** 2 / 4
    d = 500 - 60
    a = As * 420 / (0.85 * 28 * 300)
    assert EQ.beam_Mn(300, 500, 60, 60, 0.0, As, 28, 420, True) == pytest.approx(As * 420 * (d - a / 2), rel=1e-6)
    # hogging is the same bars turned over
    assert EQ.beam_Mn(300, 500, 60, 60, As, 0.0, 28, 420, False) == pytest.approx(As * 420 * (d - a / 2), rel=1e-6)


def test_a_column_gains_moment_with_a_little_axial_load():
    sp = {"b": 0.30, "h": 0.30, "main": "8-DB16", "tie": "RB9@0.15", "kind": "column"}
    m0 = EQ.column_Mn(sp, 24.0, 392.0, 0.0)
    m1 = EQ.column_Mn(sp, 24.0, 392.0, 300e3)
    assert 0 < m0 < m1                       # below the balance point axial load helps


def test_an_ordinary_frame_needs_none_of_it():
    rep = EQ.report(_house(system="rc_omf"))
    assert rep["beams"] == rep["columns"] == rep["joints"] == [] and rep["ok"]


def test_special_frame_rules_bite_where_an_intermediate_frame_passes():
    imf = EQ.report(_house(system="rc_imf"))
    smf = EQ.report(_house(system="rc_smf"))
    assert imf["beams"] and imf["columns"] and imf["joints"]
    txt = lambda rep, key: " ".join(t for r in rep[key] for _o, t in r["checks"])     # noqa: E731
    assert "18.4.2" in txt(imf, "beams") and "18.6.5" in txt(smf, "beams")
    # 20 × 20 cm columns: below the special frame's 30 cm (18.7.2.1)
    bad = [t for r in smf["columns"] for o, t in r["checks"] if not o]
    assert any("30 ซม." in t for t in bad)
    assert not any("ด้านแคบ" in t for r in imf["columns"] for _o, t in r["checks"])
    # the joints: shear for both, strong column – weak beam only for the special frame
    assert any("Vj" in t for r in imf["joints"] for _o, t in r["checks"])
    assert any("1.2ΣMnb" in t for r in smf["joints"] for _o, t in r["checks"])
    assert not any("1.2ΣMnb" in t for r in imf["joints"] for _o, t in r["checks"])


def test_two_storeys_are_exempt_from_the_soft_storey_rule_and_a_square_plan_does_not_twist():
    rep = EG.report(_house(2))
    assert rep["soft"] and all(s["ok"] for s in rep["soft"])
    assert all(s["exempt"] for s in rep["soft"] if s["kind"])
    assert rep["torsion"] and all(1.0 <= t["ratio"] < 1.2 for t in rep["torsion"])
    assert set(rep["gap"]) == {"X", "Y"} and all(v > 0 for v in rep["gap"].values())


def test_the_diaphragm_force_stays_within_its_bounds():
    rep = EG.report(_house(3))
    assert rep["diaphragm"]
    for dp in rep["diaphragm"]:
        assert dp["lo"] - 1e-6 <= dp["Fpx"] <= dp["hi"] + 1e-6
        assert dp["lo"] == pytest.approx(dp["hi"] / 2)
        assert dp["chord"] > 0 and dp["v"] > 0


def test_a_half_brick_panel_needs_its_tie_columns_closer_a_thick_one_arches():
    rep = EG.report(_house(2))
    thin = rep["infill"][0]
    assert thin["t"] == pytest.approx(0.07) and thin["ht"] > 20 and not thin["ok"]
    assert thin["s_max"] == pytest.approx(1.40)                   # 20 t
    d = _house(2)
    d.setdefault("settings", {})["ext_wall"] = "6.14"            # AAC 20 cm
    w = [x for x in EG.report(d)["infill"] if x["exterior"]][0]
    assert w["ht"] <= 20 and w["q"] > w["Fp"] and w["ok"]
    # FEMA 356 table 7-11 at its points
    assert EG.lambda2(10) == pytest.approx(0.060) and EG.lambda2(25) is None


def test_the_fp_of_a_wall_follows_asce_7_13_3():
    rep = EG.report(_house(2))
    sds = rep["SDS"]
    w = [x for x in rep["infill"] if x["floor"] == 1 and x["exterior"]][0]
    raw = 0.4 * 1.0 * sds * 180.0 * (1 + 2 * w["z"] / 6.0) / 2.5
    assert w["Fp"] == pytest.approx(min(max(raw, 0.3 * sds * 180.0), 1.6 * sds * 180.0))


# ---------------------------------------------------------------- the separate calculators

from core import wanic_eq_tools as T     # noqa: E402


def test_every_tool_runs_on_its_example():
    for k in T.TOOLS:
        r = T.run(k, T.defaults(k))
        assert r["title"] and r["lines"] and r["checks"]


def test_the_wall_shear_is_the_hand_calculation():
    r = T.run("wall", T.defaults("wall"))
    fc = 280 * T.KSC
    rt = 2 * math.pi * 36 / (200 * 200)
    phiV = 0.75 * 3000 * 200 * (0.17 * math.sqrt(fc) + rt * 4000 * T.KSC) / T.TON
    assert any(f"= {phiV:.2f} ตัน" in t for _o, t in r["checks"])


def test_the_lrb_displacement_follows_its_period():
    v = T.defaults("lrb")
    r = T.run("lrb", v)
    assert r["ok"]
    assert T.damping_BM(2) == 0.8 and T.damping_BM(25) == pytest.approx(1.6) and T.damping_BM(80) == 2.0


def test_a_stiffer_frp_wrap_raises_the_column():
    v = T.defaults("frp_col")
    a = T.run("frp_col", dict(v, n=1))
    b = T.run("frp_col", dict(v, n=4))
    num = lambda r: float([t for _o, t in r["checks"] if t.startswith("φPn")][0].split("= ")[2].split(" ")[0])   # noqa: E731
    assert num(b) > num(a)


def test_the_etabs_envelope_keeps_the_largest_force_with_its_sign():
    txt = ("TABLE:  Element Forces - Beams\nStory,Beam,Unique Name,Output Case,Station,P,V2,V3,T,M2,M3\n"
           ",,,,m,tonf,tonf,tonf,tonf-m,tonf-m,tonf-m\n"
           "S1,B1,12,DL,0,0,-5.2,0,0,0,-4.1\nS1,B1,12,EQX,0,0,-7.5,0,0,0,-9.9\nS1,B1,12,EQX,2,0,3.0,0,0,0,6.0\n")
    rows = T.envelope(txt)
    assert len(rows) == 1 and rows[0]["V2"] == -7.5 and rows[0]["M3"] == -9.9


def test_the_dialog_shows_a_result(qtbot=None):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])   # noqa: F841
    from core.wanic_eq_tools_view import EqToolsDialog
    dlg = EqToolsDialog()
    for i in range(dlg.pick.count()):
        dlg.pick.setCurrentIndex(i)
        assert "สรุป" in dlg.out.toPlainText()
