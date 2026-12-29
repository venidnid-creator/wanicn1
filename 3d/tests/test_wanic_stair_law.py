# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""บันไดตามกฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) ข้อ 23 / ข้อ 24 (owner 29 Dec «นำข้อกำหนดเหล่านี้ใส่ในโปรแกรม»; the
text as the DPT's manual for local officers quotes it, pp. 121–125)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")

from core import wanic_stair as ST     # noqa: E402


def _job(use, floors_area=((10, 10), (10, 10)), stairs=1, names=None):
    fl = []
    for k, (w, d) in enumerate(floors_area):
        fl.append({"rooms": [{"name": (names or {}).get(k, "ห้อง"), "x": 0, "y": 0, "w": w, "d": d}],
                   "stairs": [{"id": f"s{i}"} for i in range(stairs)] if k == 0 else []})
    return {"floors": fl, "calc": {"use": use}}


def test_house_is_clause_23_and_others_clause_24():
    h = ST.law_rule(_job("house"))
    assert h["clause"] == "ข้อ 23" and (h["riser"], h["going"], h["width"], h["flight"], h["head"]) == \
        (0.20, 0.22, 0.80, 3.00, 1.90)
    o = ST.law_rule(_job("office"))
    assert o["clause"] == "ข้อ 24" and (o["riser"], o["going"], o["width"], o["flight"], o["head"]) == \
        (0.18, 0.25, 1.20, 4.00, 2.10)


def test_width_by_the_area_above_and_the_gatherings():
    big = ((20, 20), (20, 20))                                   # 400 ตร.ม. above
    assert ST.law_rule(_job("office", big))["width"] == 1.50     # one stair: 1.50 ม.
    assert ST.law_rule(_job("office", big, stairs=2))["width"] == 1.20   # two stairs: 1.20 ม. each
    hall = _job("assembly", ((25, 25), (5, 5)), names={0: "หอประชุม"})   # 625 ตร.ม. of hall
    assert ST.law_rule(hall)["width"] == 3.00
    assert ST.law_rule(_job("assembly", ((25, 25), (5, 5)), stairs=2, names={0: "หอประชุม"}))["width"] == 1.50


def test_the_check_uses_the_rule_and_every_public_stair_passes():
    lay = {"R": 0.19, "g": 0.24, "w": 1.0, "flights": [{"n": 9}], "landings": []}
    assert all(r[3] for r in ST.geometry_checks(lay, ST.LAW_HOUSE)[:4])
    bad = [r[0] for r in ST.geometry_checks(lay, ST.LAW_OTHER) if not r[3] and "แนะนำ" not in r[2]]
    assert len(bad) == 3                                         # riser, going, width fail ข้อ 24
    from core import wanic_calc as C
    from core import wanic_house_gallery as HG
    for code in ("DPT-371", "DPT-387", "BIZ-CAFE-4"):
        d = HG.house_data(code)
        b_ = C.basis(d)
        r_ = ST.law_rule(d, b_)
        assert r_["clause"] == "ข้อ 24", code
        for dz in ST.designs(d, b_):
            assert all(o for _a, _v, lim, o in ST.geometry_checks(dz["layout"], r_) if "แนะนำ" not in lim), code


def test_a_narrow_stair_room_holds_the_drawings_single_flight():
    """Owner 29 Dec «ให้วางเป็นบันไดช่วงเดียวตามแบบต้นฉบับ»: the DPT's 1.20 m stair room takes a straight flight of the
    law's width wall to wall (DPT-362: 17 risers of 17.6 cm, 4.25 m), not a U standing out in the hall."""
    from core import wanic_building as B
    from core import wanic_house_gallery as HG
    d = HG.house_data("DPT-362")
    s = B.settings_of(d)
    room = next(o for o in d["floors"][0]["rooms"] if o["name"] == HG.STAIR)
    st = d["floors"][0]["stairs"][0]
    assert st["type"] == "straight" and st["w"] >= 1.20 - 1e-9
    lay = B.stair_layout(st, s)
    xs, ys = [p[0] for p in lay["rect"]], [p[1] for p in lay["rect"]]
    assert room["x"] - 1e-6 <= min(xs) and max(xs) <= room["x"] + room["w"] + 1e-6
    assert room["y"] - 1e-6 <= min(ys) and max(ys) <= room["y"] + room["d"] + 1e-6
    assert lay["R"] <= 0.18 + 1e-9 and lay["n"] * lay["R"] <= 4.0 + 1e-9
