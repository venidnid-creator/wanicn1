# SPDX-License-Identifier: GPL-3.0-or-later
"""ค่ายมวย (owner 29 Dec): 3 sizes × (steel portal frame | arched truss past the columns)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_boxing as BX, wanic_building as B, wanic_dome as DM


def _job(size="L", frame="portal", house=False):
    d = B.default_data()
    if not house:
        d["floors"] = []
    d["boxing"] = {"on": True, "size": size, "frame": frame}
    return d


@pytest.mark.parametrize("size", ["S", "M", "L"])
def test_portal_frame_passes_every_check(size):
    r = BX.design(_job(size))
    assert r["members"] and all(m.ratio <= 1.0 for m in r["members"]), [(m.name, m.ratio) for m in r["members"]]
    assert r["W"] == BX.SIZES[size]["W"]


@pytest.mark.parametrize("size", ["S", "M", "L"])
def test_arch_truss_camp_passes_with_its_overhang(size):
    r = DM.design(_job(size, "arch"))
    assert not r["problems"] and all(m.ratio <= 1.0 + 1e-6 for m in r["members"])
    assert r["L"]["overhang"] > 1.0 and r["L"]["col_h"] == 4.0
    xs = [x for x, _y in r["truss"]["t"].nodes]
    assert min(xs) < -1.0 and max(xs) > r["L"]["span"] + 1.0     # the arch runs past both column lines


def test_portal_frame_is_in_equilibrium():
    d = BX.design(_job("M"))
    c1 = d["best"]["cases"][0]                                   # D + L
    W, bay = d["W"], d["bay"]
    total = (d["dead"] * bay + d["sec"].kg_m + d["live"] * bay) * W
    assert abs(c1["R_l"][1] + c1["R_r"][1] - total) < 0.01 * total
    assert abs(c1["R_l"][0] + c1["R_r"][0]) < 0.01 * total     # the thrusts balance


def test_layout_has_rings_bags_and_rooms():
    lay = BX.layout(BX.params_of(_job("L")))
    assert len(lay["rings"]) == 2 and len(lay["bags"]) == 12 and len(lay["rooms"]) == 4
    for x0, y0, s in lay["rings"]:
        assert 0 < x0 and x0 + s < lay["L"] and 0 < y0 and y0 + s < lay["W"]


@pytest.mark.parametrize("frame", ["portal", "arch"])
def test_bill_calc_model_and_drawings(frame):
    from core import wanic_calc as C, wanic_drawings as D, wanic_quantities as Q
    d = _job("M", frame)
    q = Q.compute(d)
    descs = " ".join(ln["desc"] for ln in q["lines"])
    for w in ("ค่ายมวย", "เวทีมวย", "กระสอบทราย", "ฐานราก", "เสา"):
        assert w in descs, w
    assert [t for t, _d in Q.boq_parts(d)] == [BX.TAG]
    ms = [m for m in C.analyse(_job("M", frame, house=True))["members"] if m.group in ("boxing", "dome")]
    assert len(ms) >= 7 and all(m.ratio <= 1.0 + 1e-6 for m in ms)
    gs, count = B.build(d)
    assert count.get("boxing")
    titles = [s.title for s in D.build_set(d, {"project": "x"})]
    assert "แปลนพื้นค่ายมวย" in titles and any(t.startswith("รูปตัดโครง") for t in titles)


def test_off_by_default():
    d = B.default_data()
    assert not BX.enabled(d) and BX.members(d) == [] and BX.bill_rows(d) == []
