"""1.3 อาคารพาณิชย์ โรงงาน โกดัง (owner 25 Dec «ผมต้องให้เพิ่ม โรงงาน ซ่อม รถ โรงงานรับซื้อของเก่า โกดัง ,
ร้านกาแฟ น่ารัก ๆ หลายแบบ , ร้านกาแฟ ร้านสะดวกซื้อ หลายแบบ ประมาณ 20 แบบ» + «เพิ่มเป็นเมนูใหม่ ได้เลย»)."""

from __future__ import annotations

import pytest

from core import wanic_biz_plans as BZ
from core import wanic_house_gallery as G
from core import wanic_public_plans as PP

CODES = [e["code"] for e in BZ.ENTRIES]


def test_about_twenty_designs_in_five_groups_of_the_new_menu():
    assert len(CODES) >= 20 and len(set(CODES)) == len(CODES)
    assert set(PP.BIZ_GROUPS) == {"biz_garage", "biz_scrap", "biz_ware", "biz_cafe", "biz_store"}
    for g in PP.BIZ_GROUPS:
        assert len(PP.entries(g)) >= 3, g                     # «หลายแบบ» in every group
        assert g in PP.GROUPS
    assert len(PP.entries("biz_cafe")) >= 5                    # ร้านกาแฟน่ารัก ๆ หลายแบบ
    for c in CODES:
        assert PP.is_public(c) and PP.has_layout(c) and PP.entry(c)["area"] > 0
        assert "(ยังไม่ได้ถอดแปลน" not in PP.label(PP.entry(c))
        assert PP.source_lines(c)[1].startswith("แบบของโปรแกรม")


def test_the_loads_follow_the_use():
    assert PP.use_of("BIZ-WH-2") == "warehouse"                # คลังสินค้า โรงงาน 500 กก./ตร.ม.
    assert PP.use_of("BIZ-GAR-1") == "warehouse"
    assert PP.use_of("BIZ-CAFE-1") == "retail"                 # พื้นที่ขายปลีก 400 กก./ตร.ม.
    assert PP.use_of("BIZ-MART-1") == "retail"


@pytest.mark.parametrize("code", CODES)
def test_every_design_builds_with_a_door_into_every_room_and_passes(code):
    from core import wanic_autodesign as AU
    d = G.house_data(code)
    assert d["title"].startswith(code)
    assert G.check(d) == [], G.check(d)
    assert G.room_law(d) == []
    out = AU.design(d)
    assert not out["failing"], [m.name for m in out["failing"]][:4]


def test_an_open_bay_has_no_wall_inside_and_one_front_door():
    from core import wanic_building as B
    d = G.house_data("BIZ-WH-1")
    rooms = d["floors"][0]["rooms"]
    bays = [r for r in rooms if r["name"] == BZ.WARE]
    assert len(bays) == 4 and all(B.split_room(r["name"]) for r in bays)
    doors = [o for o in d["floors"][0]["openings"] if o["type"] == "door"]
    assert any(abs(o["y"]) < 1e-6 for o in doors)              # on the front wall (y = 0)
