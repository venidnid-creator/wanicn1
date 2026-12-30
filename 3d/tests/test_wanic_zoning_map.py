# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec: the base data from the maps of the Phuket notices — E N → the land colour, the environmental area,
the distance to the shore."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_zoning as Z  # noqa: E402


def test_old_town_is_area_4_1():
    from georef.datum import utm_forward
    e, n = utm_forward(7.8853, 98.3880, 47)[:2]          # Thalang Road, WGS 84
    w = Z.locate("ภูเก็ต", e, n)
    assert w["env_label"] == "4ก" and w["city"] == "ก"


def test_hills_forest_and_area_6_forbid():
    w = Z.locate("ภูเก็ต", 424800, 867000)
    assert w["colour"] == "สีเขียวอ่อนมีเส้นทแยงสีขาว" and w["env_no"] == "6"
    res = Z.check("ภูเก็ต", w["colour"], "บ้านเดี่ยว", env_no=w["env_no"])
    assert any(s == "ห้าม" and "บริเวณที่ 6" in t for s, t in res)


def test_sea_and_off_map():
    w = Z.locate("ภูเก็ต", 421000, 885000)
    assert w["env_no"] == "8" and w["shore_m"] is not None
    assert any("นอก" in t for t in w["notes"])            # the 2558 plan map does not reach there
    assert Z.locate("ภูเก็ต", 600000, 1500000).get("env_no") is None
    assert Z.locate("เชียงใหม่", 500000, 2080000) == {"notes": []}


def test_amendment_2558_percent_of_plot():
    res = Z.check("ภูเก็ต", "สีเหลือง", "บ้านเดี่ยว")
    assert any("ร้อยละ 30 ของแปลงที่ดินที่ยื่นขออนุญาต" in t for _s, t in res)
    assert any("ฉบับที่ 4" in d["title"] for d in Z.documents("ภูเก็ต"))
