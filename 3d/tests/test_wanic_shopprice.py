"""สืบราคาร้านค้า กึ่งอัตโนมัติ (owner 25 Dec «ค้นหา จาก แหล่งขายในจังหวัดที่เลือก … ในจังหวัดก่อน หากไม่มี ค่อย สืบจาก
จังหวัดข้างเคียง … โดยให้แจ้งแหล่งที่มาด้วย» + «ทำแบบกึ่งอัตโนมัติ»): the shop's page opens in the user's browser,
the user types the price, the program converts the unit and writes the source. Nothing is guessed."""
import datetime as dt

import pytest

from core import wanic_quantities as Q
from core import wanic_shopprice as SP


def test_the_search_words_and_the_shop_pages():
    assert SP.query("ไม้ค้ำยันยูคาลิปตัส ศก. 3\" ยาว 3 ม.") == "ไม้ค้ำยันยูคาลิปตัส ศก. 3\" ยาว 3 ม."
    assert SP.query("สีน้ำอะครีลิค ภายใน (ต่อ ตร.ม.)") == "สีน้ำอะครีลิค ภายใน"
    assert SP.query("D1 ประตูบานเปิดเดี่ยว ไม้ 0.90×2.00 ม. — บาน") == "ประตูบานเปิดเดี่ยว ไม้ 0.90x2.00 ม. บาน"
    assert SP.query("ก๊อกสนาม ½\"") == "ก๊อกสนาม 1/2\""
    u = SP.search_url("โกลบอลเฮ้าส์", "ทรายหยาบ")
    assert u.startswith("https://globalhouse.co.th/search?keyword=") and "%E0%B8%97" in u
    assert SP.search_url("ไทวัสดุ", "ทราย หยาบ").endswith("/search/%E0%B8%97%E0%B8%A3%E0%B8%B2%E0%B8%A2%20"
                                                        "%E0%B8%AB%E0%B8%A2%E0%B8%B2%E0%B8%9A")
    assert "ฉะเชิงเทรา" in __import__("urllib.parse").parse.unquote_plus(SP.search_url(SP.LOCAL, "ทราย", "ฉะเชิงเทรา"))
    with pytest.raises(KeyError):
        SP.search_url("ร้านที่ไม่มี", "x")


def test_the_province_first_then_its_neighbours():
    pl = SP.places("ฉะเชิงเทรา")
    assert pl[0] == ("ฉะเชิงเทรา", "ฉะเชิงเทรา (จังหวัดที่ก่อสร้าง)")
    labels = dict(pl)
    assert labels["ชลบุรี"] == "ชลบุรี (ข้างเคียง)" and "ห่าง" in labels["เชียงใหม่"]
    near = [p for p, lab in pl if lab.endswith("(ข้างเคียง)")]
    assert pl.index(("ชลบุรี", "ชลบุรี (ข้างเคียง)")) <= len(near)
    assert len(pl) == 77 and SP.places("") == []


def test_the_shop_unit_into_the_boq_unit():
    assert SP.pack_amount("ทรายหยาบ บรรจุ 25 กก./ถุง", "ถุง", "กก.") == 25
    assert SP.pack_amount("ท่อ PVC ยาว 4 เมตร", "ท่อน", "ม.") == 4
    assert SP.pack_amount("ทรายหยาบ ขนาด 25 กก.", "ถุง", "ลบ.ม.") is None      # only the user can say
    assert SP.per_unit(99.0, 25) == pytest.approx(3.96)
    with pytest.raises(ValueError):
        SP.per_unit(99.0, 0)


def test_the_price_and_its_source_reach_the_bill():
    d = {"province": "ฉะเชิงเทรา", "prices": {"ทรายถม": 300.0}}
    v = SP.record(d, "ทรายหยาบ", "โกลบอลเฮ้าส์", "ฉะเชิงเทรา", "ชลบุรี", "ทรายหยาบ (ส่งเป็นคิว)", 650.0, "คิว",
                  1.0, "ลบ.ม.", "https://globalhouse.co.th/x", day=dt.date(2026, 12, 25))
    assert v == 650.0 and d["prices"]["ทรายหยาบ"] == 650.0 and d["prices"]["ทรายถม"] == 300.0
    assert d["price_src"]["ทรายหยาบ"] == "ร้านค้า"
    n = d["price_note"]["ทรายหยาบ"]
    assert "โกลบอลเฮ้าส์ สาขาฉะเชิงเทรา จ.ชลบุรี (ไม่พบในจังหวัดที่ก่อสร้าง)" in n
    assert "฿650.00/คิว = 1 ลบ.ม." in n and "25 ธ.ค. 2569" in n and n.endswith("https://globalhouse.co.th/x")
    line = Q.market_note("ฉะเชิงเทรา", "ร้านค้า", 650.0, n)
    assert line.startswith("ไม่พบราคาที่จังหวัดฉะเชิงเทราประกาศ — ใช้ราคาร้านค้า (") and "ชลบุรี" in line
    assert "ร้านค้า" in Q.SOURCE_TH
    assert SP.todo(d, ["ทรายหยาบ", "หินเบอร์ 1-2", "ทรายถม"]) == ["หินเบอร์ 1-2"]


def test_the_window_saves_one_price_and_moves_on(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from core.scene import Scene
    from plugins.wanic_building import BoqDialog, BuildingPanel
    from tests.test_wanic_building import _App
    monkeypatch.setenv("WANIC_PRICE_DIR", str(tmp_path / "books"))
    monkeypatch.setenv("WANIC_OFFLINE", "1")
    msgs = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: msgs.append(a[2])))
    panel = BuildingPanel(_App(Scene()))
    panel.place_room(1.5, 1.5)
    boq = BoqDialog(panel)
    d0 = panel.data()
    d0["province"] = "ฉะเชิงเทรา"                       # no online fetch in the test
    panel._write(d0)
    boq.recompute()
    from plugins.wanic_building import ShopPriceDialog
    need = dict(boq.result["need"])
    dlg = ShopPriceDialog(boq, panel.data(), need)
    n0 = dlg.items.count()
    assert n0 == len(need) and "ยังไม่มีราคา" in dlg.head.text()
    k = dlg.current()
    assert dlg.q.text() == SP.query(k)
    assert dlg.open_shop("โฮมโปร").startswith("https://www.homepro.co.th/search?q=")
    assert dlg.shop.currentText() == "โฮมโปร"
    assert dlg.save_one() == 0.0 and msgs                  # no product name: no source, nothing saved
    dlg.product.setText("สินค้าทดสอบ บรรจุ 25 กก./ถุง")
    dlg.unit.setText("ถุง")
    dlg.price.setValue(100.0)
    if dlg.amount.value() == 0:
        dlg.amount.setValue(2.0)
    v = dlg.save_one()
    assert v > 0 and dlg.saved == 1 and dlg.items.count() == n0 - 1
    d = panel.data()
    assert d["price_src"][k] == "ร้านค้า" and "โฮมโปร" in d["price_note"][k] and d["prices"][k] == v
