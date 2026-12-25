import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from venitsupply import budget as B  # noqa: E402
from venitsupply import procurement as P  # noqa: E402
from venitsupply.db import Store  # noqa: E402

FY = 2570


def item(s, name, amount, cat="ค่าวัสดุ", typ="วัสดุสำนักงาน", grp="งบดำเนินงาน"):
    return s.save_budget_item(dict(fy=FY, plan="แผนงานบริหารงานทั่วไป", task="งานบริหารทั่วไป",
                                   grp=grp, category=cat, type=typ, name=name, amount=amount))


def test_budget_balance_and_transfer():
    s = Store()
    a = item(s, "จัดซื้อวัสดุสำนักงาน", 100000)
    b = item(s, "จัดซื้อวัสดุคอมพิวเตอร์", 50000, typ="วัสดุคอมพิวเตอร์")
    s.transfer(a, b, 20000, "2026-11-01", "โอน 1/2570")
    assert s.balance(a)["budget"] == 80000 and s.balance(b)["budget"] == 70000
    with pytest.raises(ValueError):
        s.transfer(a, b, 90000)
    s.delete_change(s.budget_changes(a)[0]["id"])           # removes the pair too
    assert s.balance(b)["budget"] == 50000
    roll = s.budget_summary(FY, "category")
    assert roll[0]["budget"] == 150000 and roll[0]["count"] == 2


def test_procurement_flow_controls_money():
    s = Store()
    a = item(s, "จัดซื้อวัสดุสำนักงาน", 100000)
    pid = s.save_procurement(dict(kind="ซื้อ", title="ซื้อกระดาษ", budget_item_id=a,
                                  date_request="2026-11-02", method=P.suggest_method(30000)),
                             lines=[dict(name="กระดาษ A4", qty=200, unit="รีม", unit_price=150,
                                         target="material")])
    p = s.procurement(pid)
    assert p["number"] == "ซ.001/2570" and p["amount"] == 30000 and p["method"] == "วิธีเฉพาะเจาะจง"
    assert s.balance(a)["reserved"] == 30000 and s.balance(a)["available"] == 70000
    chk = s.check_budget(a, 50000)
    assert chk["available"] == 70000 and chk["after"] == 20000
    with pytest.raises(ValueError):
        s.save_procurement(dict(kind="ซื้อ", title="เกินงบ", budget_item_id=a, amount=80000))
    s.approve(pid, "2026-11-03")
    s.order(pid, "ร้านตัวอย่าง", 29000, "ซ.001/2570", "2026-11-05", "2026-11-10")
    bal = s.balance(a)
    assert bal["reserved"] == 0 and bal["committed"] == 29000 and bal["available"] == 71000
    fine = s.inspect_proc(pid, "2026-11-12")                 # 2 days late, 0.2 %/day
    assert fine == round(29000 * 0.002 * 2, 2)
    assert s.materials()[0]["qty"] == 200
    pay = s.pay(pid, date="2026-11-20", voucher_no="ฎ.15/2570")
    row = s.payments(pid)[0]
    assert row["id"] == pay and row["wht"] == round(29000 / 1.07 * 0.01, 2)
    assert row["net"] == round(29000 - row["wht"] - fine, 2)
    assert s.procurement(pid)["status"] == "เบิกจ่ายแล้ว"
    assert s.balance(a)["paid"] == 29000 and s.balance(a)["available"] == 71000
    with pytest.raises(ValueError):
        s.delete_budget_item(a)


def test_hire_rent_exchange_assets():
    s = Store()
    eq = item(s, "จัดซื้อเครื่องคอมพิวเตอร์", 60000, cat="ค่าครุภัณฑ์", typ="ครุภัณฑ์คอมพิวเตอร์",
              grp="งบลงทุน")
    cat = s.categories("asset")[10]["id"]
    old = s.save_asset(dict(name="คอมพิวเตอร์เครื่องเก่า", category_id=cat, price=20000,
                            acquire_date="2019-01-01"))
    pid = s.save_procurement(dict(kind="แลกเปลี่ยน", title="แลกเปลี่ยนคอมพิวเตอร์", budget_item_id=eq,
                                  exchange_asset_id=old, date_request="2026-12-01"),
                             lines=[dict(name="คอมพิวเตอร์ใหม่", qty=2, unit="เครื่อง", unit_price=12000,
                                         target="asset", category_id=cat)])
    s.approve(pid)
    s.order(pid, "บริษัทตัวอย่าง", 24000)
    s.inspect_proc(pid, "2026-12-10")
    assert s.asset(old)["status"] == "จำหน่ายแล้ว" and s.asset(old)["disposal_method"] == "แลกเปลี่ยน"
    assert len([a for a in s.assets() if a["name"] == "คอมพิวเตอร์ใหม่"]) == 2
    svc = item(s, "จ้างเหมาบริการ", 100000, cat="ค่าใช้สอย", typ="รายจ่ายเพื่อให้ได้มาซึ่งบริการ")
    h = s.save_procurement(dict(kind="จ้าง", title="จ้างทำความสะอาด", budget_item_id=svc, amount=60000,
                                date_request="2026-10-05"))
    s.approve(h)
    s.order(h, "นายจ้าง ตัวอย่าง", 60000, date="2026-10-06", vendor_vat=False)
    s.pay(h, 20000, "2026-11-30")                            # monthly instalments
    s.pay(h, 20000, "2026-12-31")
    assert s.procurement(h)["status"] == "ก่อหนี้ผูกพัน"
    assert s.balance(svc)["committed"] == 20000 and s.balance(svc)["paid"] == 40000
    assert s.payments(h)[0]["wht"] == 200.0                   # no VAT: 1 % of 20,000
    with pytest.raises(ValueError):
        s.pay(h, 30000)
    r = s.save_procurement(dict(kind="เช่า", title="เช่าเครื่องถ่ายเอกสาร", budget_item_id=svc, amount=30000,
                                rent_from="2026-10-01", rent_to="2027-09-30"))
    assert s.procurement(r)["number"] == "ช.001/2570"
    s.cancel(r, "ไม่ใช้แล้ว")
    assert s.balance(svc)["reserved"] == 0


def test_statistics():
    s = Store()
    a = item(s, "วัสดุ", 500000)
    a69 = s.save_budget_item(dict(fy=2569, plan="ก", task="ข", grp="งบดำเนินงาน", category="ค่าวัสดุ",
                                  type="วัสดุสำนักงาน", name="วัสดุ", amount=500000))
    for d, amt in (("2025-11-10", 10000), ("2026-11-03", 20000), ("2026-11-03", 5000), ("2026-12-01", 7000)):
        bid = a69 if d < "2025-10-01" or d < "2026-10-01" and d.startswith("2025") else a
        pid = s.save_procurement(dict(kind="ซื้อ", title="x", budget_item_id=bid, amount=amt, date_request=d))
        s.approve(pid, d)
        s.order(pid, "ร้าน", amt, date=d)
        s.pay(pid, date=d)
    day = s.stats("day", year=2026, month=11)
    assert len(day) == 30 and day[2]["count"] == 2 and day[2]["paid"] == 25000
    mon = s.stats("month", fy=2570)
    assert mon[0]["label"].startswith("ต.ค.") and mon[1]["committed"] == 25000 and mon[2]["paid"] == 7000
    yr = s.stats("year", fy_from=2569, fy_to=2570)
    assert [y["paid"] for y in yr] == [10000, 32000]
    br = s.breakdown(2569, 2570, "method")
    assert br[0]["count"] == 4 and br[0]["paid"] == 42000


def test_import_table(tmp_path):
    from venitsupply import xlsx
    p = tmp_path / "b.xlsx"
    xlsx.write(p, [("งบ", [["แผนงาน", "งาน", "งบ", "หมวด", "ประเภท", "รายการ", "จำนวนเงิน"],
                           ["แผนงานบริหารงานทั่วไป", "งานบริหารทั่วไป", "งบดำเนินงาน", "ค่าวัสดุ",
                            "วัสดุสำนักงาน", "ค่าวัสดุสำนักงาน", 120000],
                           ["", "", "", "", "วัสดุคอมพิวเตอร์", "ค่าวัสดุคอมพิวเตอร์", "50,000"]])])
    s = Store()
    assert s.import_budget(FY, B.read_table(p)) == 2
    rows = s.budget_items(FY)
    assert rows[1]["category"] == "ค่าวัสดุ" and rows[1]["amount"] == 50000
    c = tmp_path / "b.csv"
    c.write_text("แผนงาน,งาน,งบ,หมวด,ประเภท,รายการ,จำนวนเงิน\nก,ข,ค,ค่าใช้สอย,ง,จ,\"1,000\"\n", encoding="utf-8")
    assert s.import_budget(2571, B.read_table(c)) == 1
    assert s.copy_budget_year(FY, 2572) == 2


def test_budget_reports():
    from venitsupply import reports as R
    s = Store()
    a = item(s, "จัดซื้อวัสดุสำนักงาน", 100000)
    pid = s.save_procurement(dict(kind="ซื้อ", title="ซื้อกระดาษ", budget_item_id=a, reason="ใช้ในสำนักงาน"),
                             lines=[dict(name="กระดาษ", qty=10, unit="รีม", unit_price=150)])
    s.approve(pid)
    s.order(pid, "ร้าน ก", 1500, due_date="2026-12-01")
    s.inspect_proc(pid, "2026-11-20", register=False)
    s.pay(pid, date="2026-11-21")
    req = R.proc_request(s, pid).html()
    assert "ข้อ 22" in req and "คงเหลือหลังครั้งนี้" in req and "98,500.00" in req
    for rep in (R.purchase_order(s, pid), R.inspection_doc(s, pid), R.proc_register(s, FY),
                R.payment_register(s, FY), R.budget_status(s, FY), R.budget_status(s, FY, "category"),
                R.stats_report(s, s.stats("month", fy=FY), "สถิติ", "")):
        assert "นายเวนิช" in rep.html()


def _maikhao(year):
    return B.read_table(os.path.join(os.path.dirname(B.__file__), "data", f"maikhao_{year}.csv"))


PLANS_2570 = {"แผนงานบริหารงานทั่วไป": 43090770, "แผนงานการรักษาความสงบภายใน": 12701580,
              "แผนงานการศึกษา": 27769330, "แผนงานสาธารณสุข": 7697460, "แผนงานสังคมสงเคราะห์": 3773160,
              "แผนงานเคหะและชุมชน": 19480040, "แผนงานสร้างความเข้มแข็งของชุมชน": 4422200,
              "แผนงานการศาสนา วัฒนธรรม และนันทนาการ": 8646280, "แผนงานอุตสาหกรรมและการโยธา": 40828020,
              "แผนงานการพาณิชย์": 7454460, "แผนงานงบกลาง": 29136700}


def test_maikhao_each_year_its_own_ordinance():
    """ข้อบัญญัติ อบต.ไม้ขาว: ปี 2570 = 205,000,000 (ตรงข้อ 4 ทุกแผนงาน), ปี 2569 = 198,806,800;
    แต่ละปีใช้ข้อบัญญัติของปีนั้น มีคำชี้แจง และโครงสร้างต่างกันได้."""
    from venitsupply import reports as R
    s = Store()
    got = s.import_ordinance(_maikhao(2570), agency="อบต.ไม้ขาว")
    assert got["fy"] == 2570 and s.budget_years() == [2570]          # 2569 column is reference only
    assert ("จ่ายจริง", 2567) in got["history"] and ("ประมาณการ", 2569) in got["history"]
    plans = {r["key"][0]: round(r["budget"]) for r in s.budget_summary(2570, "plan")}
    assert plans == PLANS_2570
    assert s.ordinance(2570)["total"] == 205000000 and s.ordinance(2570)["agency"] == "อบต.ไม้ขาว"
    with_detail = [b for b in s.budget_items(2570) if b["detail"]]
    assert len(with_detail) >= 460
    pc = next(b for b in s.budget_items(2570) if b["name"] == "วัสดุคอมพิวเตอร์" and b["task"] == "งานบริหารทั่วไป")
    assert pc["detail"].startswith("เพื่อจ่ายเป็นเงินค่าวัสดุคอมพิวเตอร์") and "\uf70a" not in pc["detail"]
    heads, _ = s.compare_years("plan")
    assert heads == [(2567, "จ่ายจริง"), (2568, "จ่ายจริง"), (2569, "ประมาณการ"), (2570, "งบประมาณ")]
    got69 = s.import_ordinance(_maikhao(2569))
    assert got69["fy"] == 2569 and s.budget_years() == [2569, 2570]
    assert round(sum(b["amount"] for b in s.budget_items(2569))) == 198806800
    heads, _ = s.compare_years("plan")
    assert heads[-2:] == [(2569, "งบประมาณ"), (2570, "งบประมาณ")]      # its own ordinance wins
    assert "งบประมาณ 2569" in R.budget_compare(s, "category").html()
    names69 = {b["name"] for b in s.budget_items(2569)}
    names70 = {b["name"] for b in s.budget_items(2570)}
    assert names69 != names70                                        # structures differ by year
    again = s.import_ordinance(_maikhao(2570), replace=True)
    assert again["budget"] == got["budget"] and round(s.ordinance(2570)["amount"]) == 205000000


def test_procurement_uses_its_own_year():
    s = Store()
    a70 = item(s, "วัสดุสำนักงาน", 10000)
    with pytest.raises(ValueError):
        s.save_procurement(dict(kind="ซื้อ", title="ปีผิด", budget_item_id=a70, amount=100,
                                date_request="2026-05-01"))        # fiscal 2569
    assert s.save_procurement(dict(kind="ซื้อ", title="ปีถูก", budget_item_id=a70, amount=100,
                                   date_request="2026-11-01"))


def test_ordinance_tool_header():
    rows = [["แผนงาน", "งาน", "งบ", "หมวด", "ประเภท", "รายการ", "ประมาณการ 2571", "หมายเหตุ", "คำชี้แจง"],
            ["ก", "ข", "งบดำเนินงาน", "ค่าวัสดุ", "วัสดุสำนักงาน", "วัสดุสำนักงาน", "1,000.00", "", "เพื่อจ่าย"],
            ["ก", "ข", "งบดำเนินงาน", "ค่าวัสดุ", "วัสดุอื่น", "วัสดุอื่น", "0", "", ""]]
    s = Store()
    assert s.import_ordinance(rows) == {"fy": 2571, "budget": 1, "history": {}}
    assert s.budget_items(2571)[0]["detail"] == "เพื่อจ่าย"
    with pytest.raises(ValueError):
        s.import_ordinance([["แผนงาน", "งาน"]])


def test_reflow_and_thai_fix():
    from venitsupply import ordinance_pdf as tool
    assert tool.fix_thai("เพื่อจ\uf70aาย ตําบล") == "เพื่อจ่าย ตำบล"
    assert tool.reflow(["เพื่อจ่ายเป็นค่า", "วัสดุ", "- เป็นไปตาม", "ระเบียบ"]) == \
        "เพื่อจ่ายเป็นค่าวัสดุ\n- เป็นไปตามระเบียบ"
    assert tool.HEADER.search("ค่าเช่าบ้าน จำนวน 550,000 บาท")
    assert tool.HEADER.search("ค่าเช่าบ้าน 550,000 จำนวน บาท")
    assert not tool.HEADER.search("อัตราเดือนละ 45,000 บาท จำนวน 12 เดือน")


def test_dialog_table_reader():
    from venitsupply.pages_ordinance import rows_to_items
    items, meta = rows_to_items(_maikhao(2570))
    assert meta["fy"] == 2570 and round(meta["total"]) == 205000000 and meta["details"] >= 460


def test_read_pdf_if_available():
    """อ่านไฟล์ PDF จริง (ถ้ามีในเครื่อง: ตั้ง VENIT_ORDINANCE_PDF=ไฟล์.pdf)."""
    pdf = os.environ.get("VENIT_ORDINANCE_PDF")
    if not pdf or not os.path.exists(pdf):
        pytest.skip("ไม่มีไฟล์ PDF ข้อบัญญัติในเครื่องทดสอบ")
    from venitsupply import ordinance_pdf as O
    items, meta = O.read_ordinance(pdf)
    assert meta["total_stated"] and abs(meta["total"] - meta["total_stated"]) < 1
    s = Store()
    got = s.import_ordinance(O.to_rows(items, meta))
    assert got["fy"] == meta["fy"]


def test_auto_register_assets_and_materials():
    """ค่าครุภัณฑ์ → ทะเบียนครุภัณฑ์, ค่าวัสดุ → บัญชีวัสดุ เมื่อตรวจรับ (ไม่ต้องตั้งค่าเอง)."""
    s = Store()
    eq = item(s, "จัดซื้อเครื่องคอมพิวเตอร์", 100000, cat="ค่าครุภัณฑ์",
              typ="ครุภัณฑ์คอมพิวเตอร์หรืออิเล็กทรอนิกส์", grp="งบลงทุน")
    pc = s.save_procurement(dict(kind="ซื้อ", title="ซื้อคอมพิวเตอร์", budget_item_id=eq, amount=45000,
                                 date_request="2026-11-13"))
    s.approve(pc)
    s.order(pc, "นาย บี", 45000)
    s.inspect_proc(pc, "2026-11-13", register=True)
    a = [x for x in s.assets() if x["name"] == "คอมพิวเตอร์"]
    assert len(a) == 1 and a[0]["price"] == 45000 and a[0]["category"] == "ครุภัณฑ์คอมพิวเตอร์"
    mat = item(s, "วัสดุสำนักงาน", 50000)
    pm = s.save_procurement(dict(kind="ซื้อ", title="ซื้อกระดาษ A4", budget_item_id=mat,
                                 date_request="2026-11-13"),
                            lines=[dict(name="กระดาษ A4", qty=10, unit="รีม", unit_price=120)])
    s.approve(pm)
    s.order(pm, "ร้าน", 1200)
    s.pay(pm)                                    # paid without a separate inspection: still recorded
    m = [x for x in s.materials() if x["name"] == "กระดาษ A4"]
    assert m and m[0]["qty"] == 10 and m[0]["category"] == "วัสดุสำนักงาน"
    hire = item(s, "ค่าซ่อม", 50000, cat="ค่าใช้สอย", typ="ค่าบำรุงรักษาและซ่อมแซม")
    ph = s.save_procurement(dict(kind="จ้าง", title="จ้างซ่อม", budget_item_id=hire, amount=5000))
    s.approve(ph)
    s.order(ph, "ช่าง", 5000)
    s.inspect_proc(ph)
    assert not s.lines(ph)                       # services are not registered
    st = s.proc_stage(FY)
    assert st[eq][0] == 2 and st[mat][0] == 3 and st[hire][0] == 2


def test_backfill_and_mixed_stages():
    s = Store()
    eq = item(s, "จัดซื้อเครื่องคอมพิวเตอร์", 100000, cat="ค่าครุภัณฑ์", typ="ครุภัณฑ์คอมพิวเตอร์", grp="งบลงทุน")
    p1 = s.save_procurement(dict(kind="ซื้อ", title="คอมพิวเตอร์", budget_item_id=eq, amount=45000))
    s.approve(p1)
    s.order(p1, "นาย บี", 45000)
    s.run("UPDATE procurements SET status='เบิกจ่ายแล้ว' WHERE id=?", (p1,))   # an older version's record
    assert not s.assets()
    assert s.register_missing() == 1 and len(s.assets()) == 1
    assert s.register_missing() == 0                              # only once
    p2 = s.save_procurement(dict(kind="ซื้อ", title="จอภาพ", budget_item_id=eq, amount=5000))
    st = s.proc_stage(FY)[eq]
    assert st[0] == 1 and "รอตรวจรับ 1" in st[1] and "เบิกจ่ายแล้ว 1" in st[1]
    s.cancel(p2)
    assert s.proc_stage(FY)[eq][0] == 3


def test_proc_division_staff_installments_committee():
    """กองผู้จัดหา · ผู้จัดทำจากรายชื่อเจ้าหน้าที่ · จำนวนงวด · ผู้ตรวจรับ 1 คน / คณะกรรมการ 3–5 คน · เงินคงเหลือทั้งหมวด."""
    import pytest
    from venitsupply import procurement as P, reports as R
    s = Store()
    s.set_setting("org_name", "องค์การบริหารส่วนตำบลไม้ขาว")
    s.import_ordinance(B.read_table(os.path.join(os.path.dirname(B.__file__), "data", "maikhao_2570.csv")))
    s.ensure_manpower()
    s.assign_divisions(2570)
    fin = next(d for d in s.divisions() if d["name"] == "กองคลัง")
    unit = next(d for d in s.divisions(all_levels=True) if d["name"] == "งานทะเบียนทรัพย์สินและพัสดุ")
    s.save_staff(dict(division_id=unit["id"], name="นายหนึ่ง ทดสอบ", position="เจ้าพนักงานพัสดุ"))
    assert [r["name"] for r in s.staff(fin["id"])] == ["นายหนึ่ง ทดสอบ"]          # รวมหน่วยงานย่อย
    item = next(b for b in s.budget_items(2570) if b["division_id"] == fin["id"] and b["category"] == "ค่าวัสดุ")
    cb = s.category_balance(item["id"])
    assert cb["category"] == "ค่าวัสดุ" and cb["division"] == "กองคลัง" and cb["available"] >= item["amount"]
    base = dict(kind="ซื้อ", title="x", budget_item_id=item["id"], amount=1000, date_request="2026-11-20",
                division_id=fin["id"], preparer="นายหนึ่ง ทดสอบ", preparer_pos="เจ้าพนักงานพัสดุ", installments=3)
    with pytest.raises(ValueError, match="3–5"):
        s.save_procurement(dict(base, inspect_mode=P.INSPECT_MODES[1], committee_members=[("ก", "", "ประธานกรรมการ")]))
    with pytest.raises(ValueError, match="1 คน"):
        s.save_procurement(dict(base, inspect_mode=P.INSPECT_MODES[0], committee_members=[("ก", "", ""), ("ข", "", "")]))
    mem = [("นายก", "นักวิชาการพัสดุ", "ประธานกรรมการ"), ("นายข", "", "กรรมการ"), ("นายค", "", "กรรมการ")]
    pid = s.save_procurement(dict(base, inspect_mode=P.INSPECT_MODES[1], committee_members=mem))
    p = s.procurement(pid)
    assert p["installments"] == 3 and P.parse_members(p["committee_members"]) == mem and "นายก" in p["committee"]
    html = R.proc_request(s, pid).html()
    assert "คณะกรรมการตรวจรับพัสดุ" in html and "3 งวด" in html and "นายหนึ่ง ทดสอบ" in html


def test_material_page_pulls_from_procurement():
    """การจัดซื้อวัสดุ: ข้อมูลมาจากการจัดซื้อ ตรวจรับแล้วแสดงในบัญชีวัสดุเลย (เจ้าของ 25 ธ.ค. 2569)."""
    s = Store()
    mat = item(s, "วัสดุสำนักงาน", 50000, cat="หมวดค่าวัสดุ")          # เขียนหมวดต่างจากปกติก็รู้จัก
    pm = s.save_procurement(dict(kind="ซื้อ", title="ซื้อหมึกพิมพ์", budget_item_id=mat, date_request="2026-11-13"),
                            lines=[dict(name="หมึกพิมพ์ HP 680", qty=4, unit="ตลับ", unit_price=450)])
    s.approve(pm)
    s.order(pm, "ร้าน ก", 1800)
    mp = s.material_purchases()
    assert len(mp) == 1 and not mp[0]["done"] and not [m for m in s.materials() if m["name"] == "หมึกพิมพ์ HP 680"]
    s.inspect_proc(pm, "2026-11-20")
    m = [m for m in s.materials() if m["name"] == "หมึกพิมพ์ HP 680"]
    assert m and m[0]["qty"] == 4 and s.material_purchases()[0]["registered"] == 1


def test_guarantee_shown_with_received_items():
    """ตรวจรับแล้ว: ครุภัณฑ์/วัสดุแจ้งวันตรวจรับ ประกันความชำรุดบกพร่อง และหลักประกันสัญญา (เจ้าของ 25 ธ.ค. 2569)."""
    s = Store()
    eq = item(s, "จัดซื้อเครื่องพิมพ์", 50000, cat="ค่าครุภัณฑ์", typ="ครุภัณฑ์คอมพิวเตอร์หรืออิเล็กทรอนิกส์",
              grp="งบลงทุน")
    pc = s.save_procurement(dict(kind="ซื้อ", title="ซื้อเครื่องพิมพ์", budget_item_id=eq, amount=40000,
                                 date_request="2026-11-13"))
    s.approve(pc)
    s.order(pc, "ร้าน ข", 40000)
    g = s.guarantee(pc, "2026-11-20")
    assert g["w_state"] == "ยังไม่ระบุ" and g["b_state"] == "ยังไม่ระบุ"       # ต้องแจ้งให้ชัด
    s.save_guarantee(pc, dict(warranty_months=12, bond_kind="หนังสือค้ำประกันของธนาคาร", bond_amount=2000,
                              bond_no="LG-1"))
    s.inspect_proc(pc, "2026-11-20")
    aid = [a for a in s.assets() if a["name"] == "เครื่องพิมพ์"][0]["id"]
    g = s.asset_guarantee(aid, "2027-01-01")
    assert g["inspect_date"] == "2026-11-20" and g["w_state"] == "อยู่ในระยะประกัน"
    assert str(g["end"]) == "2027-11-20" and g["b_state"] == "ถือไว้" and str(g["return_from"]) == "2027-11-21"
    assert s.asset_guarantee(aid, "2027-11-25")["b_state"] == "ถึงกำหนดคืน"
    assert "ตรวจรับ 20 พ.ย. 2569" in s.guarantee_short(g)
    s.con.execute("UPDATE assets SET status='ชำรุด' WHERE id=?", (aid,))
    assert "ระยะประกัน" in s.suggestion(s.asset(aid))
    mat = item(s, "วัสดุสำนักงาน", 50000)
    pm = s.save_procurement(dict(kind="ซื้อ", title="ซื้อกระดาษ", budget_item_id=mat, date_request="2026-11-13"),
                            lines=[dict(name="กระดาษ B5", qty=5, unit="รีม", unit_price=100)])
    s.approve(pm)
    s.order(pm, "ร้าน", 500)
    s.save_guarantee(pm, dict(warranty_months=0, bond_kind="ไม่มีหลักประกัน"))
    s.inspect_proc(pm, "2026-11-21")
    mid = [m for m in s.materials() if m["name"] == "กระดาษ B5"][0]["id"]
    mg = s.material_guarantees(mid)
    assert mg and mg[0]["w_state"] == "ไม่มี" and mg[0]["b_state"] == "ไม่มี"
    from venitsupply import reports as R
    assert "LG-1" in R.guarantee_register(s, 2570).html()


def test_proc_budget_choices_follow_category_and_balance(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: จัดซื้อจัดจ้างทุกกรณีสัมพันธ์กับหมวดการเบิกจ่ายที่มีเงินคงเหลือ."""
    from venitsupply import demo, procurement as P
    from venitsupply.db import Store
    s = Store(str(tmp_path / "b.vsdb"))
    demo.fill(s)
    fy = s.q("SELECT MAX(fy) AS y FROM budget_items")[0]["y"]
    for kind, cats in P.KIND_CATEGORIES.items():
        rows = s.proc_budget_choices(fy, kind)
        assert rows and all(x["item"]["category"] in cats for x in rows)
        assert all(x["usable"] == (x["available"] > 0) for x in rows)
        assert all(abs(x["available"] - s.balance(x["item"]["id"])["available"]) < 0.01 for x in rows)
    allc = s.proc_budget_choices(fy, "ซื้อ", category="*")
    assert len(allc) >= len(s.proc_budget_choices(fy, "ซื้อ"))
    tot = s.category_totals(fy)
    assert abs(sum(tot.values()) - sum(x["available"] for x in allc)) < 0.01
