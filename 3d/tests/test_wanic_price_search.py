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


# owner 25 Dec «ผมหมายถึงทุกจังหวัด ที่ผู้ใช้ได้เลือก»: what no nearby list carries comes from the nearest province
# that announces it, any province, named with the price; the lists' own words (อัน, ดวง, 1 x 4.0 ตร.มม.) are read
def test_the_nearest_other_province_fills_what_no_nearby_list_has():
    far = "นราธิวาส"
    LISTS[P.CODES[far]] = [_rec("อิฐมอญ ขนาด 7x 16 x 3.5 ซม.", "ก้อน", 1.30)]
    try:
        key = "อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม."
        out = P.search_missing("ขอนแก่น", [key], {key: "ก้อน"}, have={}, http=FakeHttp())
        assert out[key][3] == "จังหวัดอื่น" and out[key][4] == far and out[key][0] == 1.30
        assert "จังหวัดนราธิวาส" in out[key][2] and "ห่าง" in out[key][2]
    finally:
        del LISTS[P.CODES[far]]


def test_provinces_by_distance():
    d = P.distances("ขอนแก่น")
    assert d["ขอนแก่น"] == 0 and d["อุดรธานี"] == 1 and d["นราธิวาส"] > d["นครราชสีมา"]
    order = P.by_distance("ขอนแก่น")
    assert len(order) == len(P.PROVINCES) - 1 and order.index("อุดรธานี") < order.index("นราธิวาส")


ROWS = [
    ("อิฐมอญ บรรจุ 100 ก้อน/ถุง ขนาด 6 x 14 x 3 ซม.", "100 ก้อน/ถุง", 168.0),
    ("สายไฟฟ้า 60227 IEC01 THW แรงดัน 450/750 โวลท์ สายกลมแกนเดี่ยว ยาว 100 เมตร ขนาด 1 x 4.0 ตร.มม.", "ม้วน", 2917.82),
    ("สวิตช์ไฟฟ้าทางเดียว 15A 250V", "อัน", 34.2),
    ("โคมไฟดาวน์ไลท์ LED ชนิดฝังฝ้า ขนาด 6 นิ้ว กำลังไฟฟ้า 18 วัตต์", "ดวง", 289.72),
    ("โคมไฟดาวน์ไลท์ LED ชนิดฝังฝ้า ขนาด 4 นิ้ว กำลังไฟฟ้า 9 วัตต์", "ดวง", 186.92),
    ("มาตรวัดน้ำ ชนิดใบพัด ต่อด้วยเกลียว ขนาด 1/2\"", "เครื่อง", 1055.61),
    ("มาตรวัดน้ำ ชนิดใบพัด ต่อด้วยเกลียว ขนาด 3/4\"", "เครื่อง", 1383.64),
    ("ก๊อกน้ำบอลสนาม ขนาด 1/2 นิ้ว", "อัน", 157.94),
    ("ท่อเหล็กร้อยสายไฟ ชนิดบาง EMT ขนาดเส้นผ่านศูนย์กลาง 1/2 นิ้ว ยาว 3 เมตร", "ท่อน", 99.0),
    ("ตะแกรงเหล็กเส้นกลมผิวเรียบ สี่เหลี่ยมจัตุรัส ศก. 4.0 มม. ขนาดตาราง 0.25 x 0.25 ม.", "ตร.ม.", 27.0),
    ("ตะแกรงเหล็กเส้นกลมผิวเรียบ สี่เหลี่ยมจัตุรัส ศก. 4.0 มม. ขนาดตาราง 0.20 x 0.20 ม.", "ตร.ม.", 33.0),
    ("ถังบำบัดน้ำเสีย ขนาด 1,600 ลิตร", "ใบ", 9000.0),
    ("เบรกเกอร์ ขนาด 10 A รุ่น HB", "อัน", 107.0),
    ("เบรกเกอร์ ขนาด 20 A รุ่น HB", "อัน", 108.0),
    ("ปูนซีเมนต์ผสม สำหรับงานก่อ ฉาบ และเท มอก. 80-2566 บรรจุ 40 กก./ถุง", "ตัน", 2400.0),
]


def test_the_list_words_reach_the_boq_keys():
    keys = {"สาย THW 4 ตร.มม.": "ม.", "สวิตช์ทางเดียว 1 ช่อง": "ชุด", "ดวงโคม LED ดาวน์ไลท์ 18 W": "ชุด",
            "มาตรวัดน้ำ ½\"": "ชุด", "ก๊อกสนาม ½\"": "ชุด", "ท่อ EMT 1/2 นิ้ว": "ม.",
            "ตะแกรงเหล็กสำเร็จรูป (Wire Mesh) Ø 4 มม. @ 0.20 ม.": "ตร.ม.", "เบรกเกอร์ลูกย่อย 1P": "ชุด",
            "ปูนซีเมนต์ผสม (Silica Cement)": "กก.",
            "อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม.": "ก้อน",
            "ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)": "ชุด"}
    got = P.match(ROWS, list(keys), keys)
    assert got["สาย THW 4 ตร.มม."][0] == pytest.approx(29.1782)            # 100 m coil → per m
    assert got["สวิตช์ทางเดียว 1 ช่อง"][0] == 34.2                           # อัน = ชุด
    assert got["ดวงโคม LED ดาวน์ไลท์ 18 W"][0] == 289.72                     # the 18 W one, not the 9 W
    assert got["มาตรวัดน้ำ ½\""][0] == 1055.61 and got["ก๊อกสนาม ½\""][0] == 157.94
    assert got["ท่อ EMT 1/2 นิ้ว"][0] == pytest.approx(33.0)                 # 3 m length → per m
    assert got["ตะแกรงเหล็กสำเร็จรูป (Wire Mesh) Ø 4 มม. @ 0.20 ม."][0] == 33.0   # the 0.20 mesh
    assert got["เบรกเกอร์ลูกย่อย 1P"][0] == 108.0
    assert got["ปูนซีเมนต์ผสม (Silica Cement)"][0] == pytest.approx(2.4)
    # another size is another thing: no 6 x 14 brick for a 7 x 16 one, no 1,600 litre tank for a 600
    assert "อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม." not in got
    assert "ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)" not in got


def test_the_central_list_is_matched_quickly():
    import time
    rows = [(f"วัสดุทดสอบรายการที่ {i} ขนาด {i % 97} มม. ยาว {i % 13} เมตร", "อัน", 10.0 + i) for i in range(6000)]
    keys = [f"รายการที่ไม่มีในบัญชี {i}" for i in range(100)]
    t = time.time()
    P.match(rows, keys, {k: "ชุด" for k in keys})
    assert time.time() - t < 20                    # was 5 minutes on ส่วนกลาง's 5,453 rows


def test_prices_follow_the_2569_notice_clause_9():
    """ประกาศหลักเกณฑ์และวิธีการกำหนดราคากลางงานก่อสร้าง 2569 ข้อ 9: an item announced twice takes the lowest
    (9.3.1); a missing one takes the LOWEST of the bordering provinces (9.3.2); ส่วนกลาง (กรุงเทพฯ นนทบุรี
    ปทุมธานี สมุทรปราการ) uses the central list (9.2.1); further away is a reference to survey (9.3.3)."""
    from core import wanic_province as P
    two = [("ทรายหยาบ", "ลบ.ม.", 520.0), ("ทรายหยาบ", "ลบ.ม.", 480.0)]
    assert P.match(two, ["ทรายหยาบ"], {"ทรายหยาบ": "ลบ.ม."})["ทรายหยาบ"][0] == 480.0
    nb = P.neighbours("ขอนแก่น")
    assert len(nb) >= 2
    lists = {nb[0]: [("ทรายหยาบ", "ลบ.ม.", 700.0)], nb[1]: [("ทรายหยาบ", "ลบ.ม.", 650.0)]}

    def fetch(prov):
        return lists.get(prov, []), "พ.ย. 2569", "test"
    out = P.search_missing("ขอนแก่น", ["ทรายหยาบ"], {"ทรายหยาบ": "ลบ.ม."}, have={}, fetch=fetch)
    assert out["ทรายหยาบ"][0] == 650.0 and out["ทรายหยาบ"][4] == nb[1] and "ต่ำสุด" in out["ทรายหยาบ"][2]
    asked = []

    def fetch_c(prov):
        asked.append(prov)
        return ([("ทรายหยาบ", "ลบ.ม.", 600.0)] if prov == "กรุงเทพมหานคร" else []), "พ.ย. 2569", "test"
    out = P.search_missing("นนทบุรี", ["ทรายหยาบ"], {"ทรายหยาบ": "ลบ.ม."}, have={}, fetch=fetch_c)
    assert asked[0] == "กรุงเทพมหานคร" and out["ทรายหยาบ"][3] == "ส่วนกลาง"
    far = P.by_distance("ขอนแก่น")[-1]

    def fetch_f(prov):
        return ([("ทรายหยาบ", "ลบ.ม.", 900.0)] if prov == far else []), "พ.ย. 2569", "test"
    out = P.search_missing("ขอนแก่น", ["ทรายหยาบ"], {"ทรายหยาบ": "ลบ.ม."}, have={}, fetch=fetch_f)
    assert "สืบราคา" in out["ทรายหยาบ"][2]
