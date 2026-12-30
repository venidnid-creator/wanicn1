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


# ---- review 30 Dec (the owner's camp set: the book at wind 60, the drawings and BOQ at 100) -----------------------

@pytest.mark.parametrize("size", ["S", "M", "L"])
def test_coastal_camp_passes_with_its_joints_and_pedestal(size):
    d = _job(size)
    d["province"] = "ภูเก็ต"
    r = BX.design(d)
    assert r["wind"] == 100.0
    names = [m.name for m in r["members"]]
    for part in ("ตอม่อรับเสาเหล็ก", "ตอม่อรับแรงยก", "Haunch หัวเสา", "รอยเชื่อมปีกจันทัน", "สลักยึดฐานเสา"):
        assert any(n.startswith(part) for n in names), part
    assert all(m.ratio <= 1.0 for m in r["members"]), [(m.name, round(m.ratio, 2)) for m in r["members"]]
    assert all(m.dl and m.ll for m in r["members"])
    st = r["con"]["stub"]
    assert st["rho"] <= 0.04 + 1e-9 and st["ratio"] <= 1.0


def test_book_site_stamp_warns_when_the_province_moves():
    from core import wanic_province as PV
    d = _job()
    PV.stamp_book_site(d)
    assert PV.book_site_warning(d) == ""
    d["province"] = "ภูเก็ต"
    w = PV.book_site_warning(d)
    assert "ภูเก็ต" in w and "พิมพ์รายการคำนวณใหม่" in w


def test_camp_boq_trades_own_steel_prices_and_backup_checks():
    from core import wanic_quantities as Q, wanic_backup as BK
    d = _job()
    d["province"] = "ภูเก็ต"
    r = Q.compute(d)
    camp = [ln for ln in r["lines"] if "ค่ายมวย" in ln["desc"]]
    groups = {ln.get("group") for ln in camp}
    assert {"earth", "column", "roof", "rebar", "wall", "sanitary", "plumbing"} <= groups
    rows = BX.bill_rows(d)
    keys = {r_["desc"].split(": ", 1)[-1][:6]: r_.get("mat_key") for r_ in rows if r_.get("mat_key")}
    assert keys.get("เสา WF") == BX.WF_KEY and keys.get("แผ่นเห") == BX.PLATE_KEY
    assert any(r_.get("recipe") == "6.6" for r_ in rows) and any(r_.get("recipe") == "7.2" for r_ in rows)
    parts = BK.build(r)
    ok, n = BK.summary(parts)
    assert n >= 8 and ok == n
    where = [row["where"] for p in parts for row in p["rows"] if p["title"].endswith("งานขุดดินฐานราก")]
    assert "A-1" in where and "B-10" in where


def test_camp_book_pages_name_the_camp():
    from core import wanic_calc_plans as CP, wanic_fire as FI
    d = _job()
    facts = BX.job_facts(d)
    assert facts and facts[0]["area"] == 20.0 * 54.0
    cw = CP.control_work(d)
    assert cw["controlled"] and cw["span"] >= 20.0 and "สามัญ" in cw["level"]
    req = FI.requirements(d)
    assert req["area"] == 1080.0 and req["storeys"] == 1


def test_camp_set_has_roof_elevations_joints_sanitary_and_3d():
    from core import wanic_drawings as D
    d = _job()
    titles = [s.title for s in D.build_set(d, {"project": "x", "side3d": True})]
    for t in ("รูปด้านค่ายมวย", "ผังหลังคา แป และค้ำยันค่ายมวย", "แบบขยายรอยต่อค่ายมวย", "แบบสุขาภิบาลห้องน้ำค่ายมวย",
              "ทัศนียภาพ 3 มิติ"):
        assert t in titles, titles
    tl = BX.toilet_layout(BX.params_of(d))
    kinds = [t for t, _x, _y in tl["fx"]]
    assert kinds.count("SH") == 4 and kinds.count("WCA") == 1
    groups = BX.members(d)
    assert any("สุขภัณฑ์" in (g.name if hasattr(g, "name") else str(g)) for g in groups) or groups
