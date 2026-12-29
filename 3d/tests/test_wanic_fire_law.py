# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""บันไดหนีไฟ กฎกระทรวง ฉบับที่ 55 ข้อ 25, 27–31 (owner 29 Dec «นำข้อกำหนดเหล่านี้ใส่ในโปรแกรม»)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")

from core import wanic_fire_law as FL     # noqa: E402


def _job(storeys, use="office", deck=0.0, fire=None, h=3.0):
    fl = [{"rooms": [{"name": "ห้อง", "x": 0, "y": 0, "w": 10, "d": 10}], "stairs": []} for _ in range(storeys)]
    if deck:
        fl[-1]["rooms"].append({"name": "ดาดฟ้า", "x": 0, "y": 0, "w": deck, "d": 1.0})
    fl[0]["stairs"] = [{"id": "sa1", "x": 2, "y": 2, "w": 1.2, "type": "U", "dir": 1}]
    if fire:
        fl[0]["stairs"].append(dict({"id": "sf1", "x": 8, "y": 8, "type": "straight", "dir": 1, "fire": True}, **fire))
    return {"floors": fl, "calc": {"use": use}, "settings": {"floor_h": h}}


def test_when_a_fire_stair_is_needed():
    assert FL.needed(_job(4))[0] and not FL.needed(_job(3))[0]
    assert FL.needed(_job(3, deck=20.0))[0] and not FL.needed(_job(3, deck=12.0))[0]   # ดาดฟ้า > 16 ตร.ม.
    assert any(c == "กฎกระทรวง ฉบับที่ 33" and not ok for c, ok, _t, _f in FL.checks(_job(8, h=3.5)))  # > 23 ม.


def test_checks_and_fails():
    miss = FL.checks(_job(4))
    assert [ok for c, ok, _t, _f in miss if c == "ข้อ 27"] == [False]
    assert FL.fails(_job(4)) and "ข้อ 27" in FL.fails(_job(4))[0][0]
    ok = FL.checks(_job(4, fire={"w": 0.9}))
    assert all(o for _c, o, _t, _f in ok), ok
    narrow = FL.checks(_job(4, fire={"w": 0.7}))
    assert [o for c, o, _t, _f in narrow if c == "ข้อ 30"] == [False]                 # inside ≥ 0.80 ม.
    outside = FL.checks(_job(4, fire={"w": 0.7, "outside": True}))
    assert [o for c, o, _t, _f in outside if c == "ข้อ 29"] == [True]                 # outside ≥ 0.60 ม.
    assert FL.checks(_job(2)) == []                                                     # a low building: nothing


def test_reach_of_an_apartment_building():
    d = _job(3, use="condo")
    d["floors"][0]["rooms"] = [{"name": "ห้องพัก", "x": 0, "y": 0, "w": 60, "d": 10}]
    rows = [r for r in FL.checks(d) if r[0] == "ข้อ 25"]
    assert rows and not rows[0][1]                                                      # 60 ม. long, one stair at 2 ม.
