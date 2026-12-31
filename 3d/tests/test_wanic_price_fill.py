"""Owner 31 Dec: «ถ้าไม่มีในพาณิชย์จังหวัดและจังหวัดข้างเคียง … ให้มีราคาที่ขาดอยู่ทั้งหมดถ้าเป็นไปได้ และมีปุ่มนำราคาไป
ใช้ในโครงการนี้ … โดยมีหมายเหตุว่าเอาราคามาจากแหล่งใด» + «ต้องหาวิธีให้ครบ จากร้านค้าภายในจังหวัดหรือจังหวัดข้างเคียง»."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")


def _shop(products):
    def opener(url, data, timeout):
        import re
        gq = json.loads(data.decode("utf-8"))["query"]
        q = json.loads(re.search(r'search:("(?:[^"\\]|\\.)*")', gq).group(1))
        items = [{"name": n, "sku": str(i), "url_key": f"p{i}",
                  "price_range": {"minimum_price": {"final_price": {"value": v}}}}
                 for i, (n, v) in enumerate(products) if any(w in n for w in q.split())]
        return json.dumps({"data": {"products": {"items": items}}}).encode("utf-8")
    return opener


def test_the_shop_finds_the_item_not_its_accessory_and_counts_a_pack():
    from core import wanic_shopprice as SP
    op = _shop([("แป้นครอบกำแพงสต๊อปวาล์ว แบบนูน", 66), ("สต๊อปวาล์ว 1/2 นิ้ว ทองเหลือง", 180),
                ("สกรู K657 5X40MM. 22ตัว", 44), ("ถังบำบัดน้ำเสีย WAVE ZAD 600L", 3890)])
    got = SP.shop_auto(['สต๊อปวาล์ว ½"', "ตะปูเกลียว", "ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)"],
                       {'สต๊อปวาล์ว ½"': "ชุด", "ตะปูเกลียว": "ตัว",
                        "ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)": "ชุด"}, "ภูเก็ต", op)
    assert got['สต๊อปวาล์ว ½"'][0] == 180.0                          # not the cover plate at 66
    assert got["ตะปูเกลียว"][0] == 2.0                                # 44 บาท ÷ 22 ตัว
    assert got["ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)"][0] == 3890.0
    w = got["ถังบำบัดน้ำเสียสำเร็จรูป 600 ลิตร (พร้อมติดตั้ง)"][2]
    assert "บุญถาวร" in w and "ราคาหน้าเว็บ" in w and "ตรวจรุ่น" in w


def test_apply_writes_the_price_and_its_source_for_the_boq():
    from core import wanic_shopprice as SP
    d = {"province": "ภูเก็ต", "prices": {"DB12": 22.19}}
    found = {"คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)": (3080.0, "คอนกรีตผสมเสร็จ … 280", "สนค. จังหวัดภูเก็ต เดือน พ.ย. 2569",
                                                         "พาณิชย์", "ภูเก็ต"),
             "DB12": (30.0, "x", "y", "พาณิชย์", "ภูเก็ต")}
    assert SP.apply_found(d, found) == 1                                # DB12 already had a price: kept
    k = "คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)"
    assert d["prices"][k] == 3080.0 and d["price_src"][k] == "พาณิชย์" and "พ.ย. 2569" in d["price_note"][k]
    assert d["prices"]["DB12"] == 22.19


def test_steel_sheet_by_its_printed_weight():
    from core import wanic_province as P
    f = P.unit_factor("เหล็กแผ่นเรียบดำ หนา 6 มม. ขนาด 4' x 8' หนัก 140 กก./แผ่น", "แผ่น", "กก.")
    assert abs(f - 1 / 140) < 1e-12


def test_steel_plate_priced_from_the_phuket_list_by_weight():
    from core import wanic_province as P
    items = [("เหล็กแผ่นเรียบดำ หนา 3 มม. ขนาด 4' x 8' หนัก 70 กก./แผ่น", "แผ่น", 2100.0),
             ("เหล็กแผ่นเรียบดำ หนา 6 มม. ขนาด 4' x 8' หนัก 140 กก./แผ่น", "แผ่น", 3800.0)]
    got = P.match(items, ["เหล็กแผ่นดำ (เพลท/ประกับ)"], {"เหล็กแผ่นดำ (เพลท/ประกับ)": "กก."})
    assert abs(got["เหล็กแผ่นดำ (เพลท/ประกับ)"][0] - 3800 / 140) < 1e-3     # the lowest per kg (ข้อ 9.3.1)


def test_the_dialog_lists_the_finds_and_puts_them_into_the_project():
    from PySide6.QtWidgets import QApplication, QLabel, QWidget
    QApplication.instance() or QApplication([])
    from plugins.wanic_building import ShopPriceDialog

    class _Panel:
        def __init__(self):
            self.status, self.written = QLabel(), None

        def _write(self, d):
            self.written = d

    class _Boq(QWidget):
        def __init__(self):
            super().__init__()
            self.panel = _Panel()
    k = "คอนกรีตผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์)"
    d = {"province": "ภูเก็ต", "prices": {}}
    boq = _Boq()
    dlg = ShopPriceDialog(boq, d, {k: "ลบ.ม.", "ทรายหยาบ": "ลบ.ม."})
    dlg.find_all(search=lambda: {k: (3080.0, "คอนกรีต 280", "สนค. จังหวัดภูเก็ต เดือน พ.ย. 2569", "พาณิชย์", "ภูเก็ต")})
    assert dlg.apply_btn.isEnabled() and "1 รายการ" in dlg.apply_btn.text()
    assert dlg.items.item(0).text().startswith("✓")
    assert dlg.apply_all() == 1 and boq.panel.written["prices"][k] == 3080.0
    assert dlg.items.count() == 1 and dlg.current() == "ทรายหยาบ"


def test_a_grade_the_list_lacks_takes_the_next_stronger_one():
    """Owner 31 Dec: «คอนกรีต 280 มีในพาณิชย์ แต่ถอดวัสดุเป็น 240 ให้ปรับเป็น 280 ได้เลย วัสดุอื่น ๆ ก็เหมือนกัน»."""
    from core import wanic_province as P
    items = [("คอนกรีตผสมเสร็จ มอก. 213-2560 กำลังอัดประลัยรูปลูกบาศก์ 280 กก./ตร.ซม.", "ลบ.ม.", 3080.0),
             ("คอนกรีตผสมเสร็จ มอก. 213-2560 กำลังอัดประลัยรูปลูกบาศก์ 210 กก./ตร.ซม.", "ลบ.ม.", 2960.0),
             ('ท่อ พีวีซี แข็ง ท่อประปา ชั้น 13.5 ยาว 4 เมตร เส้นผ่านศูนย์กลาง 3/4" ตราหนึ่ง', "ท่อน", 80.0),
             ('ท่อ พีวีซี แข็ง ท่อประปา ชั้น 5 ยาว 4 เมตร เส้นผ่านศูนย์กลาง 3/4" ตราหนึ่ง', "ท่อน", 40.0)]
    c, t = "คอนกรีตผสมเสร็จ 240 กก./ตร.ซม. (ลูกบาศก์)", 'ท่อ PVC 3/4" ชั้น 8.5'
    got = P.match(items, [c, t], {c: "ลบ.ม.", t: "ม."})
    assert got[c][0] == 3080.0 and got[c][1].startswith("ปรับเป็นคอนกรีต 280")      # never the weaker 210
    assert got[t][0] == 20.0 and "ชั้น 13.5" in got[t][1]                           # a stronger class first
    only5 = [items[0], items[3]]
    g = P.match(only5, [t], {t: "ม."})                     # a pipe is not structure: a weaker class, said so
    assert g[t][0] == 10.0 and "ต่ำกว่าแบบ" in g[t][1]
    no_up = [items[1]]
    assert c not in P.match(no_up, [c], {c: "ลบ.ม."})          # concrete (structure) never takes a weaker grade
    k = "คอนกรีตผสมเสร็จ 210 กก./ตร.ซม. (ลูกบาศก์)"
    assert P.match(items, [k], {k: "ลบ.ม."})[k] == (2960.0, items[1][0])            # the grade itself when listed
