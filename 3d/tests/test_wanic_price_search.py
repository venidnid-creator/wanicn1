"""ค้นหาราคาที่ขาดจาก สนค. (owner 22 Dec «หาไม่มีในราคาพาณิชย์จังหวัด ให้โปรแกรมหาราคาวัสดุในจังหวัดมาใส่ได้เลย
โดยแจ้งแหล่งที่มา») — no network: the สนค. answers are made up here in the site's own shape."""
import os

import pytest

from core import wanic_province as P


def _rec(name, unit, price, code="0"):
    return {"commodityNameTH": name, "unitName": unit, "commodityCode": code,
            "years": [{"year": 2569, "months": [{"priceCur": price, "month": 11}]}]}


LISTS = {
    "40": [_rec("คอนกรีตผสมเสร็จ มอก. 213-2560 กำลังอัดประลัยรูปลูกบาศก์ 210 กก./ตร.ซม. (ทรงกระบอก 180 กก./ตร.ซม.)",
                "ลบ.ม.", 2617.81),
           _rec("คอนกรีตผสมเสร็จ มอก. 213-2560 กำลังอัดประลัยรูปลูกบาศก์ 280 กก./ตร.ซม. (ทรงกระบอก 240 กก./ตร.ซม.)",
                "ลบ.ม.", 2724.54)],
    "41": [_rec("ทรายหยาบ", "ลบ.ม.", 520.0)],                      # อุดรธานี borders ขอนแก่น
    "10": [_rec("หินย่อย เบอร์ 1-2", "ลบ.ม.", 610.0)],              # ส่วนกลาง
}


class FakeHttp:
    def __init__(self):
        self.calls = []

    def __call__(self, path, body=None):
        self.calls.append((path, body))
        if path == "/api/cmip/master":
            return {"types": [{"type": c, "latestYear": 2569, "latestMonth": 11} for c in LISTS]}
        if path == "/api/cmip/filter":
            return LISTS.get(body["Types"][0], [])
        raise AssertionError(path)


@pytest.fixture(autouse=True)
def online(monkeypatch):
    monkeypatch.delenv("WANIC_OFFLINE", raising=False)


def test_whole_province_list_in_one_request():
    http = FakeHttp()
    items, lab, src = P.fetch_tpso("ขอนแก่น", http=http)
    assert lab == "พ.ย. 2569" and len(items) == 2
    assert "สนค." in src and "ขอนแก่น" in src and "พ.ย. 2569" in src
    body = [b for p, b in http.calls if p == "/api/cmip/filter"][0]
    assert body["Types"] == ["40"] and body["Period"]["StartYear"] == 2569 and body["Period"]["StartMonth"] == 11


def test_strength_is_the_cube_strength_not_the_tis_number():
    assert P._strength("คอนกรีตผสมเสร็จ มอก. 213-2560 กำลังอัดประลัยรูปลูกบาศก์ 280 กก./ตร.ซม.") == "280"
    items, _lab, _s = P.fetch_tpso("ขอนแก่น", http=FakeHttp())
    got = P.match(items, ["คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)"], {"คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)": "ลบ.ม."})
    assert got["คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)"][0] == pytest.approx(2724.54)


def test_search_province_then_neighbour_then_central_with_sources():
    keys = ["คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)", "ทรายหยาบ", "หินเบอร์ 1-2", "สีน้ำอะครีลิค ภายใน (ต่อ ตร.ม.)"]
    units = {keys[0]: "ลบ.ม.", keys[1]: "ลบ.ม.", keys[2]: "ลบ.ม.", keys[3]: "ตร.ม."}
    out = P.search_missing("ขอนแก่น", keys, units, have={}, http=FakeHttp())
    assert out[keys[0]][3] == "พาณิชย์" and "จังหวัดขอนแก่น" in out[keys[0]][2]
    assert out[keys[1]][3] == "ข้างเคียง" and out[keys[1]][4] == "อุดรธานี" and out[keys[1]][0] == 520.0
    assert out[keys[2]][3] == "ส่วนกลาง" and "ส่วนกลาง" in out[keys[2]][2]
    assert keys[3] not in out                                  # no list has it: stays missing, nothing guessed


def test_search_leaves_priced_items_alone():
    keys = ["ทรายหยาบ"]
    out = P.search_missing("ขอนแก่น", keys, {"ทรายหยาบ": "ลบ.ม."}, have={"ทรายหยาบ": 450.0}, http=FakeHttp())
    assert out == {}


def test_offline_says_so():
    os.environ["WANIC_OFFLINE"] = "1"
    try:
        with pytest.raises(P.FetchError):
            P.fetch_tpso("ขอนแก่น", http=FakeHttp())
    finally:
        del os.environ["WANIC_OFFLINE"]
