import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from venitsupply import budget as B  # noqa: E402
from venitsupply import hire as H  # noqa: E402
from venitsupply.db import Store  # noqa: E402


def _store():
    s = Store()
    s.import_ordinance(B.read_table(os.path.join(os.path.dirname(B.__file__), "data", "maikhao_2570.csv")))
    s.seed_structure()
    s.assign_divisions(2570)
    return s


def test_structure_crud():
    s = Store()
    assert s.seed_structure() == 7
    tops = s.divisions()
    assert [d["name"] for d in tops][:2] == ["สำนักปลัด", "กองคลัง"] and len(tops) == 7
    edu = next(d for d in tops if d["name"].startswith("กองการศึกษา"))
    subs = [d["name"] for d in s.divisions(all_levels=True) if edu["id"] in [u["id"] for u in s.chain(d["id"])]]
    assert "ศูนย์พัฒนาเด็กเล็กตำบลไม้ขาว" in subs
    new = s.save_division(dict(kind="กอง", name="กองยุทธศาสตร์และงบประมาณ"))
    unit = s.save_division(dict(kind="ฝ่าย", name="ฝ่ายแผนงาน", parent_id=new))
    assert s.top_division(unit)["id"] == new
    with pytest.raises(ValueError):
        s.delete_division(new)                     # has a sub-unit
    pos = s.save_position(dict(division_id=unit, title="ผู้ช่วยนักวิเคราะห์นโยบายและแผน"))
    s.save_position(dict(title="ผู้ช่วยนักวิเคราะห์ฯ"), pos)
    s.delete_position(pos)
    s.delete_division(unit)
    s.delete_division(new)
    assert len(s.divisions()) == 7
    assert H.classify("ผู้ช่วยเจ้าพนักงานธุรการ") == ("ทั่วไป", "พนักงานจ้างตามภารกิจ")
    assert H.classify("นักวิชาการพัสดุ") == ("วิชาการ", "ข้าราชการ/พนักงานส่วนท้องถิ่น")
    with pytest.raises(ValueError):
        s.seed_structure()                         # only once unless replace=True


def test_budget_assigned_to_divisions():
    s = _store()
    names = {d["id"]: d["name"] for d in s.divisions()}
    rows = s.budget_items(2570)
    left = [b for b in rows if not b["division_id"]]
    assert len(left) <= 10                  # no marker anywhere in their «งาน»: the officer picks the กอง
    assert all(b["task"] in ("งานไฟฟ้าและประปา", "งานบำบัดน้ำเสีย") for b in left)
    hire = {(names[b["division_id"]], b["task"]): b["amount"] for b in rows if b["name"] == H.HIRE_ITEM}
    assert hire[("กองคลัง", "งานบริหารงานคลัง")] == 500000
    assert hire[("สำนักปลัด", "งานป้องกันและบรรเทาสาธารณภัย")] == 1800000
    assert hire[("กองการศึกษา ศาสนา และวัฒนธรรม", "งานระดับก่อนวัยเรียนและประถมศึกษา")] == 1400000
    fin = next(d for d in s.divisions() if d["name"] == "กองคลัง")
    assert s.division_budget(2570, fin["id"], hire_only=True)["budget"] == 500000
    assert s.hire_budget_items(2570, fin["id"])[0]["name"] == H.HIRE_ITEM


def test_workload_and_job_value():
    s = _store()
    fin = next(d for d in s.divisions() if d["name"] == "กองคลัง")
    jid = s.save_job(dict(division_id=fin["id"], title="ผู้ช่วยงานพัสดุ", line="ทั่วไป",
                          qualification="ปวส./อนุปริญญา", difficulty=5))
    s.set_tasks(jid, [("การจัดหา", 20, 1200), ("ตรวจรับ", 20, 1200), ("การเบิกจ่าย", 20, 1200),
                      ("การทำทะเบียนพัสดุ", 20, 1400)])
    w = s.workload(jid)
    assert w["rows"][0]["share"] == 0.29 and w["rows"][3]["share"] == 0.34      # 24,000 / 82,800
    assert w["fte"] == 1.21
    v = s.job_value(s.job(jid))
    assert v["base"] == 11500 and v["suggested"] == 12100 and v["daily"] == round(12100 / 30, 2)
    s.set_hire_rates([("ทั่วไป", "ปวส./อนุปริญญา", 12000)])
    assert s.job_value(s.job(jid))["suggested"] == 12600


def test_months_partial_and_full():
    plan = list(H.month_iter(H._dt.date(2026, 10, 16), H._dt.date(2027, 1, 31)))
    assert plan[0] == ("2026-10", 16, False) and plan[1] == ("2026-11", 30, True)
    assert plan[-1] == ("2027-01", 30, True)
    s = Store()
    m = s.plan_months("2026-10-16", "2027-01-31", 12000)
    assert m[0]["amount"] == 6400.0 and sum(x["amount"] for x in m) == 6400 + 3 * 12000


def test_contract_flow_by_division():
    s = _store()
    fin = next(d for d in s.divisions() if d["name"] == "กองคลัง")
    item = s.hire_budget_items(2570, fin["id"])[0]
    jid = s.save_job(dict(division_id=fin["id"], title="ผู้ช่วยงานพัสดุ", line="ทั่วไป", qualification="ปวส./อนุปริญญา"))
    cid = s.save_contract(dict(job_id=jid, division_id=fin["id"], budget_item_id=item["id"], person="นายทดสอบ ระบบ",
                               id_card="1234567890123", start="2026-10-01", end="2027-09-30", monthly=12000))
    c = s.contract(cid)
    assert c["contract_no"] == "1/2570" and s.procurement(c["proc_id"])["amount"] == 144000
    assert s.procurement(c["proc_id"])["division_id"] == fin["id"]
    assert s.balance(item["id"])["reserved"] == 144000
    with pytest.raises(ValueError):                 # across two fiscal years
        s.save_contract(dict(job_id=jid, division_id=fin["id"], budget_item_id=item["id"], person="ข",
                             start="2027-09-01", end="2027-10-31", monthly=10000))
    with pytest.raises(ValueError):                 # more than the กอง's budget
        s.save_contract(dict(job_id=jid, division_id=fin["id"], budget_item_id=item["id"], person="ค",
                             start="2026-10-01", end="2027-09-30", monthly=40000))
    s.sign_contract(cid, "2026-10-01")
    assert s.balance(item["id"])["committed"] == 144000
    assert s.inspect_month(cid, "2026-10") == 12000
    s.pay_month(cid, "2026-10", "2026-10-31", "ฎ.1/2570")
    assert s.balance(item["id"])["paid"] == 12000
    assert s.inspect_month(cid, "2026-11", days=20) == 8000            # 12,000 / 30 × 20
    s.pay_month(cid, "2026-11")
    with pytest.raises(ValueError):
        s.pay_month(cid, "2026-12")                                     # not inspected
    for mth in [x["month"] for x in s.months(cid)][2:]:
        s.inspect_month(cid, mth)
        s.pay_month(cid, mth)
    assert s.contract(cid)["status"] == "สิ้นสุด"
    assert s.balance(item["id"])["paid"] == 140000
    assert s.balance(item["id"])["available"] == 500000 - 140000      # unpaid days back to the budget
    summ = {x["division"]["name"]: x for x in s.hire_summary(2570)}
    assert summ["กองคลัง"]["paid"] == 140000 and summ["กองคลัง"]["contracts"] == 1


def test_hire_documents():
    from venitsupply import hire_reports as HR
    assert HR.baht_text(12500.5) == "หนึ่งหมื่นสองพันห้าร้อยบาทห้าสิบสตางค์"
    assert HR.baht_text(144000) == "หนึ่งแสนสี่หมื่นสี่พันบาทถ้วน"
    assert HR.baht_text(21) == "ยี่สิบเอ็ดบาทถ้วน" and HR.baht_text(1_000_001) == "หนึ่งล้านหนึ่งบาทถ้วน"
    s = _store()
    fin = next(d for d in s.divisions() if d["name"] == "กองคลัง")
    item = s.hire_budget_items(2570, fin["id"])[0]
    jid = s.save_job(dict(division_id=fin["id"], title="ผู้ช่วยงานพัสดุ", line="ทั่วไป", qualification="ปวส./อนุปริญญา"))
    s.set_tasks(jid, [("การจัดหา", 20, 1200), ("ตรวจรับ", 20, 1200)])
    cid = s.save_contract(dict(job_id=jid, division_id=fin["id"], budget_item_id=item["id"], person="นายทดสอบ ระบบ",
                               start="2026-10-16", end="2027-09-30", monthly=12000, bank="กรุงไทย"))
    s.sign_contract(cid, "2026-10-15")
    s.inspect_month(cid, "2026-10", date="2026-10-31")
    docs = [HR.workload_sheet(s, jid), HR.tor(s, jid), HR.bk06(s, jid, s.contract(cid)), HR.hire_request(s, cid),
            HR.contract_doc(s, cid), HR.monthly_inspection(s, cid, "2026-10"), HR.hire_register(s, 2570),
            HR.division_summary(s, 2570)]
    html = [d.html().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")) for d in docs]
    assert "0.58" in html[0]                                       # 2 × 24,000 / 82,800 → 0.29 + 0.29
    assert "ว 727" in html[1] and "10. การกำหนดระยะเวลารับประกัน" in html[1]
    assert "แบบ บก.06" in html[2] and "500,000.00" in html[2]
    assert "ข้อ 22" in html[3] and "ผู้อำนวยการกองคลัง" in html[3]
    assert "ข้อ 8 การบังคับค่าเสียหาย" in html[4] and "วันละ 400.00 บาท" in html[4] and "12 (สิบสอง) งวด" in html[4] and "11 (สิบเอ็ด) เดือน 16 (สิบหก) วัน" in html[4]
    assert "6,400.00" in html[5] and "16" in html[5]
    assert "1/2570" in html[6] and "กองคลัง" in html[7]


def test_hire_page_builds(tmp_path):
    """หน้าจอจ้างเหมาบุคคลเปิดได้ทุกแท็บกับข้อมูลตัวอย่าง (ไม่มีจอ: offscreen)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from venitsupply import app as A, demo
    qa = QApplication.instance() or QApplication([])
    path = str(tmp_path / "h.vsdb")
    demo.fill(Store(path)).close()
    w = A.MainWindow(path)
    h = w.hire
    w.go(w.pages.index(h))
    h.fy.setValue(2570)
    for tab in (h.summ, h.org, h.jobs, h.cons):
        h.tabs.setCurrentWidget(tab)
    assert h.summ.t.rowCount() == 8                       # 7 ส่วนราชการ + รวม
    for tab in (h.std, h.ana):
        h.tabs.setCurrentWidget(tab)
    assert h.ana.t.rowCount() > 100
    h.tabs.setCurrentWidget(h.cons)
    h.cons.t.selectRow(0)
    assert h.cons.months.rowCount() == 12
    h.tabs.setCurrentWidget(h.jobs)
    h.jobs.t.selectRow(next(r for r in range(h.jobs.t.rowCount()) if h.jobs.t.item(r, 0).text().split("\n")[0] == "กองคลัง"))
    assert "1.1" in h.jobs.result.text()
    w.go(w.pages.index(w.procs))
    w.procs.fy.setValue(2570)
    w.procs.div.setCurrentIndex(w.procs.div.findText("กองคลัง"))
    assert w.procs.t.rowCount() >= 1
    w.close()
    qa.processEvents()


def test_manpower_structure_from_plan():
    """แผนอัตรากำลัง 3 ปี (2570–2572) อบต.ไม้ขาว: กรอบ 211 (ไม่รวมปลัด/รองปลัด) ว่าง 34 ตามบัญชีจัดคนลงสู่ตำแหน่ง."""
    s = Store()
    n = s.seed_manpower()
    assert n["frame"] == 211 and n["vacant"] == 34
    got = {d["name"]: s.unit_analysis(d["id"]) for d in s.divisions()}
    assert {k: v["frame"] for k, v in got.items()} == {
        "สำนักปลัด": 66, "กองคลัง": 24, "กองช่าง": 34, "กองสาธารณสุขและสิ่งแวดล้อม": 39,
        "กองการศึกษา ศาสนา และวัฒนธรรม": 36, "กองสวัสดิการสังคม": 10, "หน่วยตรวจสอบภายใน": 2}
    assert {k: v["vacant"] for k, v in got.items()} == {
        "สำนักปลัด": 5, "กองคลัง": 5, "กองช่าง": 7, "กองสาธารณสุขและสิ่งแวดล้อม": 8,
        "กองการศึกษา ศาสนา และวัฒนธรรม": 7, "กองสวัสดิการสังคม": 1, "หน่วยตรวจสอบภายใน": 1}
    units = {d["name"]: d["id"] for d in s.divisions(all_levels=True)}
    steps = [r[0] for r in s.route(units["งานทะเบียนทรัพย์สินและพัสดุ"])]
    assert steps == ["ผู้เสนอ", "ความเห็นหัวหน้าฝ่ายการเงินและบัญชี", "ความเห็นเจ้าหน้าที่",
                     "ความเห็นผู้อำนวยการกองคลัง/หัวหน้าเจ้าหน้าที่", "ความเห็นปลัด", "คำสั่ง"]
    steps = [r[0] for r in s.route(units["งานป้องกันและบรรเทาสาธารณภัย"])]
    assert steps[1:3] == ["ความเห็นหัวหน้าฝ่ายป้องกันและบรรเทาสาธารณภัย", "ความเห็นหัวหน้าสำนักปลัด"]
    with pytest.raises(ValueError):
        s.save_position(dict(division_id=units["งานบัญชี"], title="x", count=1, occupied=2))


def test_standard_paste_and_workload_need():
    from venitsupply import manpower as M
    items = M.parse_standard("หน้าที่และความรับผิดชอบหลัก\nปฏิบัติงาน…\n๑. ด้านการปฏิบัติการ\n๑.๑ งานหนึ่ง\nต่อบรรทัด\n"
                             "1.2 งานสอง\n๒. ด้านการวางแผน\n๒.๑ วางแผน\n๓. ด้านการประสานงาน\n๓.๑ ประสาน\n"
                             "๔. ด้านการบริการ\nให้คำแนะนำ\nคุณสมบัติเฉพาะสำหรับตำแหน่ง\nไม่เอา")
    assert items == [("ด้านการปฏิบัติการ", "งานหนึ่ง ต่อบรรทัด"), ("ด้านการปฏิบัติการ", "งานสอง"),
                     ("ด้านการวางแผน", "วางแผน"), ("ด้านการประสานงาน", "ประสาน"), ("ด้านการบริการ", "ให้คำแนะนำ")]
    assert M.parse_standard(M.SAMPLE_STANDARD[1])[7][0] == "ด้านการปฏิบัติการ" and len(M.parse_standard(
        M.SAMPLE_STANDARD[1])) == 14
    assert M.base_title("นักวิชาการพัสดุ (ปก./ชก.)") == "นักวิชาการพัสดุ" and M.need_people(2.49) == 2
    assert M.need_people(2.5) == 3 and M.need_people(0.2) == 1 and M.need_people(0) == 0
    s = Store()
    s.seed_manpower()
    units = {d["name"]: d["id"] for d in s.divisions(all_levels=True)}
    pos = next(p for p in s.positions(units["งานทะเบียนทรัพย์สินและพัสดุ"]) if p["title"] == "เจ้าพนักงานพัสดุ")
    assert s.import_standard("เจ้าพนักงานพัสดุ (ปง./ชง.)", "๑. ด้านการปฏิบัติการ\n๑.๑ จัดซื้อจัดจ้าง\n๑.๒ ทะเบียนพัสดุ\n"
                             "๒. ด้านการวางแผน\n๒.๑ แผนจัดซื้อ") == 3
    rows = s.load_rows_from_standard(pos["id"])
    assert [r["task"] for r in rows] == ["จัดซื้อจัดจ้าง", "ทะเบียนพัสดุ", "แผนจัดซื้อ"]     # ค่าว่าง: เจ้าหน้าที่เติมเอง
    assert s.position_analysis(pos["id"])["need"] is None
    rows[0].update(minutes=90, volume=1500)      # 1.63
    rows[1].update(minutes=60, volume=1200)      # 0.87
    s.set_pos_load(pos["id"], rows[:2])
    a = s.position_analysis(pos["id"])
    assert a["fte"] == 2.5 and a["need"] == 3 and a["occupied"] == 2 and a["short"] == 1 and a["vacant"] == 0
    assert s.unit_analysis(units["กองคลัง"])["short"] == 1
    jid = s.job_from_position(pos["id"], units["กองคลัง"])
    assert s.job(jid)["title"] == "ปฏิบัติงานด้านทะเบียนทรัพย์สินและพัสดุ"
    assert [t["volume"] for t in s.tasks(jid)] == [300, 240] and s.workload(jid)["fte"] == 0.5   # เฉพาะส่วนที่เกิน 0.5 คน
    assert [t["side"] for t in s.tasks(jid)] == ["ด้านการปฏิบัติการ"] * 2
    did = s.duties("เจ้าพนักงานพัสดุ")[0]["id"]
    s.save_duty(dict(text="จัดซื้อจัดจ้างผ่าน e-GP"), did)                      # แก้ในมาตรฐาน → ภาระงาน/งานจ้างตาม
    assert s.pos_load(pos["id"])[0]["task"] == "จัดซื้อจัดจ้างผ่าน e-GP" == s.tasks(jid)[0]["task"]
    s.delete_duty(did)
    assert len(s.pos_load(pos["id"])) == 1


def test_word_excel_and_memos(tmp_path):
    import zipfile
    from venitsupply import demo, hire_reports as HR, reports as R
    s = demo.fill(Store())
    c = s.contracts(2570)[0]
    memo = HR.hire_approval_memo(s, c["id"]).html().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789"))
    assert "บันทึกข้อความ" in memo and "1. เรื่องเดิม" in memo and "ว 877" in memo and "4.2 เห็นควรมอบหมายให้" in memo
    assert "ความเห็นปลัด" in memo and "แผนงานแผนงาน" not in memo
    assert "รายงานผลการดำเนินการจัดทำร่างขอบเขตของงาน" in HR.tor_report_memo(s, c["id"]).html()
    assert "แบบ บก.06" in HR.price_report_memo(s, c["id"]).html().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789"))
    rep = HR.manpower_report(s)
    assert "211" in rep.html()
    pid = s.q("SELECT id FROM positions WHERE title='เจ้าพนักงานพัสดุ'")[0]["id"]
    for r, name in ((HR.hire_approval_memo(s, c["id"]), "m"), (rep, "a"), (HR.position_workload_sheet(s, pid), "w"),
                    (HR.tor(s, c["job_id"], contract=c), "t"), (HR.contract_doc(s, c["id"]), "c")):
        R.to_docx(r, tmp_path / f"{name}.docx")
        R.to_xlsx(r, tmp_path / f"{name}.xlsx")
        with zipfile.ZipFile(tmp_path / f"{name}.docx") as z:
            xml = z.read("word/document.xml").decode("utf-8")
            assert "TH SarabunPSK" in xml and "<w:tbl>" in xml or name in ("m", "t", "c")
    with zipfile.ZipFile(tmp_path / "w.xlsx") as z:
        x = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "<f>C5*D5</f>" in x and "ROUND(E5/82800,2)" in x and "SUM(F" in x
    assert "เอกสารหมายเลข 5" in HR.position_history_sheet(s, pid).html()


def test_thai_dates_be():
    """วันที่ พ.ศ.: พิมพ์ได้หลายแบบ ปีผิดไม่ยอมรับ ไม่มีปีเพี้ยน (2295)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from venitsupply.widgets import ThaiDateEdit, parse_be
    QApplication.instance() or QApplication([])
    d = H._dt.date
    for s in ("1/10/2569", "1/10/69", "๑/๑๐/๒๕๖๙", "1 ต.ค. 2569", "1 ตุลาคม 2569", "1-10-2569", "1/10/2026"):
        assert parse_be(s) == d(2026, 10, 1), s
    for s in ("31/2/2569", "1/10/2295", "", "abc"):
        assert parse_be(s) is None
    w = ThaiDateEdit("")
    assert w.iso() == str(d.today()) and w.edit.text().endswith(str(d.today().year + 543))
    w.set_iso("1752-09-14")                                        # ค่าต่ำสุดเก่าของ QDateEdit → ใช้วันนี้
    assert w.iso() == str(d.today())
    w.edit.setText("30/9/2570")
    w._typed()
    assert w.iso() == "2027-09-30" and w.edit.text() == "30/9/2570"


def test_budget_year_no_crossing():
    """งบประมาณปีไหนใช้ปีนั้น: ขอ/อนุมัติ/ก่อหนี้ในปีเท่านั้น; ตรวจรับ/เบิกจ่ายข้ามปีได้เมื่อก่อหนี้แล้ว."""
    s = _store()
    item = next(b for b in s.budget_items(2570) if b["category"] == "วัสดุ" or b["name"] == "วัสดุสำนักงาน")
    with pytest.raises(ValueError, match="ปีงบประมาณ พ.ศ. 2571"):
        s.save_procurement(dict(kind="ซื้อ", title="x", budget_item_id=item["id"], amount=1000,
                                date_request="2027-10-05"))
    pid = s.save_procurement(dict(kind="ซื้อ", title="x", budget_item_id=item["id"], amount=1000,
                                  date_request="2027-09-20"))
    with pytest.raises(ValueError, match="ห้ามข้ามปี"):
        s.approve(pid, "2027-10-01")
    s.approve(pid, "2027-09-21")
    with pytest.raises(ValueError, match="ห้ามข้ามปี"):
        s.order(pid, "ร้าน", 1000, date="2027-10-02")
    s.order(pid, "ร้าน", 1000, date="2027-09-25")
    s.inspect_proc(pid, "2027-10-10")                              # เบิกเหลื่อมปี: ก่อหนี้ไว้แล้วในปี 2570
    s.pay(pid, date="2027-10-15")
    assert s.procurement(pid)["status"] == "เบิกจ่ายแล้ว" and s.balance(item["id"])["paid"] >= 1000


def test_merge_structure_and_bundled_standards():
    """ไฟล์ที่เจ้าหน้าที่สร้าง «คลัง» ไว้เอง: เติมครบทุกกองโดยไม่ลบของเดิม + มาตรฐานกำหนดตำแหน่ง 98 ตำแหน่ง."""
    s = Store()
    s.set_setting("org_name", "องค์การบริหารส่วนตำบลไม้ขาว")
    own = s.save_division(dict(kind="กอง", name="คลัง"))
    s.save_position(dict(division_id=own, title="ผู้อำนวยการกอง", count=1, occupied=1))
    out = s.ensure_manpower()
    tops = {d["name"]: d for d in s.divisions()}
    assert len(tops) == 7 and tops["กองคลัง"]["id"] == own and "คลัง" in tops["กองคลัง"]["aliases"]
    assert out["standards"] == 1019 + 25                                        # + พนักงานจ้าง 8 ตำแหน่ง and s.ensure_manpower() == dict(units=0, positions=0, standards=0)   # ครั้งเดียว
    assert any(p["title"] == "ผู้อำนวยการกอง" for p in s.positions(own))                               # ของเดิมอยู่ครบ
    assert s.unit_analysis(own)["frame"] == 25                                                           # 24 + 1 ของเดิม
    assert s.standard_for("ผู้ช่วยเจ้าพนักงานพัสดุ") == "เจ้าพนักงานพัสดุ"
    assert [r["duty"]["text"] for r in s.duty_rows("พนักงานขับรถยนต์")][0] == "ขับรถยนต์"
    assert len(s.duty_rows("ผู้ดูแลเด็ก (ทักษะ)")) == 3 and s.duty_rows("พนักงานดับเพลิง (ภารกิจ)")
    assert not s.q("SELECT 1 FROM duties WHERE title LIKE 'นักบริหารงาน%'")       # ไม่ใช้สายบริหาร/อำนวยการ
    head = next(p for p in s.positions(own) if p["is_head"])
    a = s.position_analysis(head["id"])
    # เจ้าของ 25 ธ.ค. 2569: ปริมาณงานจ้างเหมาเฉพาะสายวิชาการ/ทั่วไป (ไม่รวมบริหาร อำนวยการ ครู พนักงานจ้าง)
    assert a["excluded"] and s.unit_analysis(own)["positions"] == 9
    from venitsupply import manpower as M
    allpos = [p for d in s.descendants(own) for p in s.positions(d)]
    for p in allpos:
        assert M.workload_eligible(p) == ((p["kind"] in M.WORKLOAD_KINDS or not p["kind"]) and not M.is_executive(p))
    emp = [p for p in allpos if p["kind"] in (M.STAFF["ภ"], M.STAFF["จ"], M.STAFF["ค"])]
    assert emp and all(s.position_analysis(p["id"])["excluded"] for p in emp)
    import pytest
    with pytest.raises(ValueError):
        s.job_from_position(emp[0]["id"])
    rows = s.duty_rows("นักวิชาการพัสดุ")
    assert rows[0]["no"] == "1.1" and any(r["level"] == 1 and r["no"].count(".") == 2 for r in rows)
    units = {d["name"]: d["id"] for d in s.divisions(all_levels=True)}
    pos = next(p for p in s.positions(units["งานทะเบียนทรัพย์สินและพัสดุ"]) if p["title"] == "ผู้ช่วยเจ้าพนักงานพัสดุ")
    load = s.load_rows_from_standard(pos["id"])
    assert load and all(r["side"] in ("ด้านการปฏิบัติการ", "ด้านการบริการ") for r in load)
    heads = [r for r in load if r["kind"] == "head"]
    leaves = [r for r in load if r["kind"] == "leaf"]
    assert leaves and all(r["minutes"] == 0 for r in leaves)                 # เจ้าหน้าที่เติมเอง
    main = s.q("SELECT id FROM duties WHERE title='เจ้าพนักงานพัสดุ' AND parent_id IS NULL ORDER BY seq")[0]["id"]
    sub = s.save_duty(dict(parent_id=main, text="จัดซื้อวัสดุสำนักงาน"))
    load2 = s.load_rows_from_standard(pos["id"])
    assert len([r for r in load2 if r["kind"] == "head"]) == len(heads) + (0 if any(
        h["duty_id"] == main for h in heads) else 1)
    assert any(r["duty_id"] == sub and r["no"].count(".") == 2 for r in load2)
    s.delete_duty(main)
    assert not s.q("SELECT 1 FROM duties WHERE id=?", (sub,))


def test_propose_subs():
    from venitsupply.manpower import propose_subs
    subs = propose_subs("ตรวจสอบ ปรับปรุงแก้ไข ซ่อมแซม บำรุงรักษาในงานด้านการช่างต่าง ๆ เช่น ถนน สะพาน ทางเท้า "
                        "และสิ่งสาธารณประโยชน์อื่นๆ เพื่อให้เป็นไปตามบทบัญญัติของกฎหมาย")
    assert subs[:2] == ["ตรวจสอบ ปรับปรุงแก้ไข ซ่อมแซม บำรุงรักษา — ถนน", "ตรวจสอบ ปรับปรุงแก้ไข ซ่อมแซม บำรุงรักษา — สะพาน"]
    assert propose_subs("วางแผนการทำงานที่รับผิดชอบ เพื่อให้งานสำเร็จ") == []


def test_empty_standards_listed():
    """11 ตำแหน่งที่ยังไม่มีมาตรฐาน: ใส่ชื่อไว้เป็นค่าว่าง ให้เพิ่มข้อมูลได้."""
    s = Store()
    s.set_setting("org_name", "องค์การบริหารส่วนตำบลไม้ขาว")
    s.ensure_manpower()
    titles = s.duty_titles()
    for t in ("คนงานประจำรถบรรทุกขยะ", "นายช่างโยธา", "ครู", "แม่บ้าน", "พนักงานกู้ชีพ"):
        assert t in titles and s.empty_standard(t)
    s.save_duty(dict(title="แม่บ้าน", side="ด้านการปฏิบัติการ", text="ทำความสะอาดสำนักงาน"))
    assert not s.empty_standard("แม่บ้าน")


def test_hire_count_is_need_minus_occupied(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: นักทรัพยากรบุคคล ปริมาณงานต้องการ 5 คน มีตำแหน่ง 3 คนครอง 2 → จ้างเหมาเพิ่มได้ 3 คน."""
    from venitsupply import manpower as M
    from venitsupply.hire_reports import proposal_text
    s = Store(str(tmp_path / "h.vsdb"))
    did = s.save_division(dict(parent_id=None, kind="กอง", name="สำนักปลัด"))
    pid = s.save_position(dict(division_id=did, title="นักทรัพยากรบุคคล", level="ปก./ชก.", line="วิชาการ",
                               kind=M.STAFF["ว"], count=3, occupied=2))
    per = float(s.setting("work_minutes_year") or 82800)
    s.set_pos_load(pid, [dict(task="งานบุคคล", minutes=60, volume=per * 5 / 60)])
    a = s.position_analysis(pid)
    assert (a["need"], a["frame"], a["occupied"], a["hire"]) == (5, 3, 2, 3)
    assert "จ้างเหมาบุคคลเพิ่มได้ 3 คน" in proposal_text(a)
    assert s.unit_analysis(did)["hire"] == 3


def test_contract_uses_own_kong_hire_item(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: จ้างเหมาบุคคล เลือกหมวดจ้างเหมาบริการของแต่ละกอง — ใช้รายการงบของกองอื่นไม่ได้."""
    from venitsupply import demo
    s = Store(str(tmp_path / "c.vsdb"))
    demo.fill(s)
    fy = s.q("SELECT MAX(fy) AS y FROM budget_items")[0]["y"]
    kongs = [d for d in s.divisions() if s.hire_budget_items(fy, d["id"])]
    assert len(kongs) >= 2
    a, b = kongs[0], kongs[1]
    assert all(x["division_id"] == a["id"] for x in s.hire_budget_items(fy, a["id"]))
    other = s.hire_budget_items(fy, b["id"])[0]
    start, end = f"{fy - 543 - 1}-10-01", f"{fy - 543}-03-31"
    with pytest.raises(ValueError, match="ต้องใช้หมวดค่าจ้างเหมาบริการ"):
        s.save_contract(dict(division_id=a["id"], budget_item_id=other["id"], person="ทดสอบ",
                             start=start, end=end, monthly=9000))


def test_workload_dialog_keeps_data_and_clears(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: บันทึกแล้วข้อมูลต้องคงอยู่ (รวมช่องที่กำลังพิมพ์) · ปิดโดยไม่บันทึกต้องถาม · ปุ่มลบข้อมูล."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    from venitsupply import demo
    from venitsupply import manpower as M
    from venitsupply.db import Store
    from venitsupply.pages_manpower import WorkloadDialog
    app = QApplication.instance() or QApplication([])
    p = str(tmp_path / "w.vsdb")
    s = Store(p)
    demo.fill(s)
    pid = next(x["id"] for x in s.positions() if M.workload_eligible(x) and not s.pos_load(x["id"]))
    d = WorkloadDialog(None, s, pid)
    d.show()
    r = next(i for i in range(d.t.rowCount()) if d.t.item(i, 0).data(Qt.UserRole))
    d.t.item(r, 2).setText("50")
    d.t.setCurrentCell(r, 1)
    d.t.editItem(d.t.item(r, 1))
    QTest.keyClicks(d.t.indexWidget(d.t.currentIndex()), "80")        # ยังไม่กด Enter
    d.accept()
    s.con.close()
    s = Store(p)
    assert [(x["minutes"], x["volume"]) for x in s.pos_load(pid)] == [(80.0, 50.0)]
    d = WorkloadDialog(None, s, pid)
    assert d.t.item(r, 1).text() == "80" and d.t.item(r, 2).text() == "50"
    d.t.item(r, 7).setText("9")
    asked = []
    orig = QMessageBox.question
    QMessageBox.question = staticmethod(lambda *a, **k: asked.append(a[2]) or QMessageBox.Save)
    try:
        d.reject()                                                     # ปิดโดยไม่กดบันทึก → ถาม → บันทึก
        assert asked and s.pos_load(pid)[0]["y3"] == 9
        d = WorkloadDialog(None, s, pid)
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
        d.clear_all()
        assert not s.pos_load(pid) and d.t.item(r, 1).text() == ""
        asked.clear()
        QMessageBox.question = staticmethod(lambda *a, **k: asked.append(1) or QMessageBox.Discard)
        d.reject()
        assert not asked                                               # ไม่มีอะไรค้าง → ไม่ถาม
    finally:
        QMessageBox.question = orig
    assert app is not None


def test_job_from_position_goes_to_its_kong(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: จ้างงานในกองไหน ให้ไปขึ้นกองนั้น (งานพัฒนารายได้ → กองคลัง)."""
    from PySide6.QtWidgets import QApplication, QMessageBox
    from venitsupply import demo
    from venitsupply import manpower as M
    from venitsupply.db import Store
    from venitsupply.app import MainWindow
    app = QApplication.instance() or QApplication([])
    p = str(tmp_path / "k.vsdb")
    s = Store(p)
    demo.fill(s)
    pos = next(x for x in s.positions() if M.workload_eligible(x) and s.top_division(x["division_id"])["name"] == "กองคลัง"
               and x["division_id"] != s.top_division(x["division_id"])["id"])
    rows = [r for r in s.load_rows_from_standard(pos["id"]) if r.get("kind") == "leaf"][:2]
    s.set_pos_load(pos["id"], [dict(r, minutes=600, volume=100) for r in rows])
    kong = s.top_division(pos["division_id"])
    jid = s.job_from_position(pos["id"])
    assert jid in [j["id"] for j in s.jobs(kong["id"])]                 # กองรวมงาน/ฝ่ายในกอง
    s.con.close()
    w = MainWindow(p)
    h = w.hire
    h.refresh()
    first = h.div.findData(next(d["id"] for d in w.store.divisions() if d["id"] != kong["id"]))
    h.div.setCurrentIndex(first)                                       # เดิมเลือกสำนักปลัดไว้
    org = h.org
    h.tabs.setCurrentWidget(org)

    def pick(tree, did):
        for it in tree.findItems("*", __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.MatchWildcard
                                 | __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.MatchRecursive):
            if it.data(0, 256) == did:
                tree.setCurrentItem(it)
                tree.itemClicked.emit(it, 0)
                return
    pick(org.tree, pos["division_id"])
    assert h.did() == kong["id"]                                       # เลือกงานในต้นไม้ → ช่องกองตาม
    h.div.blockSignals(True)
    h.div.setCurrentIndex(first)                                       # จำลองช่องกองยังเป็นกองอื่น
    h.div.blockSignals(False)
    for r in range(org.pos.rowCount()):
        if org.pos.item(r, 0).data(256) == pos["id"]:
            org.pos.selectRow(r)
    orig = QMessageBox.information
    QMessageBox.information = staticmethod(lambda *a, **k: 0)
    try:
        org.make_job()
    finally:
        QMessageBox.information = orig
    assert h.did() == kong["id"] and h.tabs.currentWidget() is h.jobs
    sel = h.jobs.jid()
    assert sel and w.store.top_division(w.store.job(sel)["division_id"])["id"] == kong["id"]
    assert app is not None


def test_job_tor_pulls_budget_and_extra_sections(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: แท็บ TOR ดึงข้อมูลการจ้างกับงบประมาณของกองในปีนั้น · เพิ่มหัวข้อทีละข้อ (ข้อ 11 …)."""
    from PySide6.QtWidgets import QApplication, QDialog
    from venitsupply import demo, hire_reports as HR
    from venitsupply import manpower as M
    from venitsupply import pages_casefile as PC
    app = QApplication.instance() or QApplication([])
    s = Store(str(tmp_path / "t.vsdb"))
    demo.fill(s)
    fy = 2570
    j = next(x for x in s.jobs() if x["division_id"]
             and s.hire_budget_items(fy, s.top_division(x["division_id"])["id"]))
    bid = s.hire_budget_items(fy, s.top_division(j["division_id"])["id"])[0]["id"]
    t = HR.tor_texts(s, dict(j), fy, bid, today=__import__("datetime").date(2026, 9, 1))
    assert "ประจำปีงบประมาณ พ.ศ. 2570" in t["background"] and "คงเหลือ" in t["background"]
    assert "1 ต.ค. 2569" in t["tor_delivery"] or "ตุลาคม 2569" in t["tor_delivery"]
    assert "บาท" in t["tor_budget"] and s.budget_item(bid)["name"] in t["tor_budget"]
    # หน้าต่าง: ดึงข้อมูลมาใส่ + เพิ่มหัวข้อ 11
    seen = {}

    def fake_exec(dlg):
        bar = dlg.findChildren(PC.ExtraSections)[0]
        btn = [b for b in dlg.findChildren(PC.QPushButton) if "ดึงข้อมูล" in b.text()][0]
        btn.click()
        seen["bg"] = dlg.w["background"][1].toPlainText()
        rec = bar.add("การลา", "ลาได้ตามระเบียบ")
        seen["no"] = rec[1].text()
        return QDialog.Accepted
    orig = PC.TabbedForm.exec
    PC.TabbedForm.exec = fake_exec
    try:
        fields = [("division_id", "กอง", "combo", [(d["id"], d["name"]) for d in s.divisions(all_levels=True)]),
                  ("title", "งาน", "text")]
        v, tor = PC.job_dialog(None, s, fields, dict(j), j["id"], fy=fy)
    finally:
        PC.TabbedForm.exec = orig
    assert seen["bg"].startswith("1.1 ข้อบัญญัติ") and seen["no"] == "11."
    assert tor["budget_item_id"] == bid and tor["tor_extra"] == [["การลา", "ลาได้ตามระเบียบ"]]
    s.save_job(v, j["id"])
    s.set_case_info("job", j["id"], tor)
    html = HR.tor(s, j["id"]).before
    assert "11. การลา" in html and html.count("1.1 ข้อบัญญัติ") == 1
    assert M is not None and app is not None


def test_tor_qualifications_section_64_and_add_line(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: ข้อ 3 ใช้คุณสมบัติตามมาตรา 64 และเพิ่มบรรทัดได้."""
    from PySide6.QtWidgets import QApplication, QDialog
    from venitsupply import demo, hire_reports as HR
    from venitsupply import pages_casefile as PC
    app = QApplication.instance() or QApplication([])
    s = Store(str(tmp_path / "q.vsdb"))
    demo.fill(s)
    j = s.jobs()[0]
    q = HR.tor_texts(s, dict(j), 2570)["qualifications"].splitlines()
    assert len(q) == len(HR.QUAL_64) and q[0] == "3.1 มีความสามารถตามกฎหมาย" and "ผลประโยชน์ร่วมกัน" in q[6]
    seen = {}

    def fake_exec(dlg):
        b = [x for x in dlg.findChildren(PC.QPushButton) if "เพิ่มบรรทัด" in x.text()][0]
        b.click()
        w = dlg.w["qualifications"][1]
        w.insertPlainText("มีสุขภาพแข็งแรง")
        b.click()
        seen["t"] = w.toPlainText()
        return QDialog.Accepted
    orig = PC.TabbedForm.exec
    PC.TabbedForm.exec = fake_exec
    try:
        PC.job_dialog(None, s, [("title", "งาน", "text")], dict(j), j["id"], fy=2570)
    finally:
        PC.TabbedForm.exec = orig
    lines = seen["t"].splitlines()
    n = len(HR.QUAL_64)
    assert lines[n] == f"3.{n + 1} มีสุขภาพแข็งแรง" and lines[n + 1].startswith(f"3.{n + 2}")
    assert "มาตรา 106" not in HR.tor(s, j["id"]).before and app is not None


def test_tor_item10_cites_v727(tmp_path):
    from venitsupply import demo, hire_reports as HR
    s = Store(str(tmp_path / "w.vsdb"))
    demo.fill(s)
    j = s.jobs()[0]
    assert "ว 727" in HR.tor_texts(s, dict(j), 2570)["tor_warranty"]
    assert "0405.2/ว 727 ลงวันที่ 22 กันยายน 2569" in HR.tor(s, j["id"]).before.split("10.")[-1]


def test_memo_layout_follows_saraban(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: บันทึกข้อความจัดหน้าตามระเบียบงานสารบรรณ."""
    import subprocess, shutil
    from PySide6.QtWidgets import QApplication
    from venitsupply import demo, hire_reports as HR, reports as R
    app = QApplication.instance() or QApplication([])
    s = Store(str(tmp_path / "m.vsdb"))
    demo.fill(s)
    rep = HR.hire_approval_memo(s, s.q("SELECT id FROM hire_contracts")[0]["id"])
    h = rep.html()
    assert rep.margins_mm == (30, 15, 20, 20) and "font-size:16pt" in h and "font-size:29pt" in h
    assert "<hr>" not in h and "text-indent:148px" in h and "font-size:20pt'>ส่วนราชการ" in h
    s.set_setting("garuda_png", "iVBORw0KGgo=")
    assert "data:image/png;base64,iVBORw0KGgo=" in HR.hire_approval_memo(s, s.q("SELECT id FROM hire_contracts")[0]["id"]).html()
    s.set_setting("garuda_png", "")
    pdf = tmp_path / "m.pdf"
    R.to_pdf(rep, pdf)
    R.to_docx(rep, tmp_path / "m.docx")
    if shutil.which("pdftotext"):
        box = subprocess.run(["pdftotext", "-bbox", "-f", "1", "-l", "1", str(pdf), "-"], capture_output=True,
                             encoding="utf-8", errors="ignore").stdout or ""
        xs = [float(x) for x in __import__("re").findall(r'xMin="([\d.]+)"', box)]
        if xs:                                              # pdftotext บางเครื่อง (Windows) ไม่ให้ -bbox
            assert 83 < min(xs) < 90                       # ขอบซ้าย 3 ซม. (85 pt)
        if shutil.which("pdfinfo"):
            m = __import__("re").search(r"Pages:\s+(\d+)", subprocess.run(
                ["pdfinfo", str(pdf)], capture_output=True, encoding="utf-8", errors="ignore").stdout or "")
            pages = int(m.group(1)) if m else 0
            if pages > 1:
                p2 = subprocess.run(["pdftotext", "-f", "2", "-l", "2", str(pdf), "-"], capture_output=True,
                                    encoding="utf-8", errors="ignore").stdout or ""
                assert not p2.strip() or "๒" in "".join(p2.splitlines()[:3]) or "2" in "".join(p2.splitlines()[:3])
    assert app is not None


def test_official_documents_have_no_program_footer(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: บันทึกข้อความ/เอกสารราชการไม่ต้องมีบรรทัด «พิมพ์เมื่อ … พัสดุเวนิช …» ท้ายเอกสาร."""
    from venitsupply import demo, hire_reports as HR, reports as R
    s = Store(str(tmp_path / "f.vsdb"))
    demo.fill(s)
    cid = s.q("SELECT id FROM hire_contracts")[0]["id"]
    assert "พิมพ์เมื่อ" not in HR.hire_approval_memo(s, cid).html()
    j = s.jobs()[0]
    assert "พิมพ์เมื่อ" not in HR.tor(s, j["id"]).html()
    assert "พิมพ์เมื่อ" in R.asset_list(s).html()                    # ทะเบียน/รายงานภายในยังมี


def test_memo_word_has_garuda_page_numbers_and_thai_spacing(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: ใส่ครุฑตามระเบียบงานสารบรรณ · ระยะตัวอักษรไม่ห่างมาก (Thai distributed) · เลขหน้า."""
    import zipfile
    from venitsupply import demo, hire_reports as HR, reports as R
    s = Store(str(tmp_path / "f.vsdb"))
    demo.fill(s)
    cid = s.q("SELECT id FROM hire_contracts")[0]["id"]
    rep = HR.hire_approval_memo(s, cid)
    assert "data:image/png;base64," in rep.html()                   # ครุฑมาตรฐานในชุดโปรแกรม
    out = tmp_path / "m.docx"
    R.to_docx(rep, str(out))
    z = zipfile.ZipFile(out)
    doc = z.read("word/document.xml").decode()
    assert "word/media/image1.png" in z.namelist() and "<w:drawing>" in doc
    assert 'w:jc w:val="both"' not in doc and "thaiDistribute" in doc
    assert "word/header1.xml" in z.namelist() and "<w:titlePg/>" in doc
    assert 'w:sz w:val="58"' in doc and 'w:sz w:val="40"' in doc       # 29 pt และ 20 pt
    s.set_setting("garuda_png", "none")
    assert "data:image/png" not in HR.hire_approval_memo(s, cid).html()


def test_contract_follows_announced_form(tmp_path):
    """เจ้าของ 25 ธ.ค. 2569: สัญญาจ้างบุคคลใช้แบบตามประกาศ กวจ. (ฉบับที่ 3) ราชกิจจาฯ 21 ก.ย. 2569."""
    from venitsupply import demo, hire_reports as HR
    s = Store(str(tmp_path / "f.vsdb"))
    demo.fill(s)
    cid = s.q("SELECT id FROM hire_contracts")[0]["id"]
    r = HR.contract_doc(s, cid)
    h = r.html().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789"))
    assert "(ประเภทจ้างเหมาบริการบุคคลธรรมดา)" in h and "พิมพ์เมื่อ" not in h
    for t in ("ข้อ 1 ข้อตกลงว่าจ้าง", "ข้อ 2 เอกสารอันเป็นส่วนหนึ่งของสัญญา", "ข้อ 3 การจ่ายเงินค่าจ้าง",
              "ข้อ 4 กำหนดเวลาการทำงานและสิทธิของผู้ว่าจ้างในการบอกเลิกสัญญา", "ข้อ 5 การจ้างช่วง",
              "ข้อ 6 ความรับผิดชอบของผู้รับจ้าง", "ข้อ 7 การตรวจรับงานจ้างบริการ",
              "ข้อ 8 การบังคับค่าเสียหาย และค่าใช้จ่าย", "2.1 ผนวก 1 (รายละเอียดของงานที่จ้างบริการ)",
              "รับผิดชดใช้ค่าสินไหมทดแทน", "ประกอบการขอรับเงินค่าจ้างนั้น", "การใช้สิทธิบอกเลิกสัญญานี้ไม่กระทบ"):
        assert t in h, t
    assert "(สิบสอง) งวด" in h.translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙","0123456789"))
    assert h.count("พยาน") >= 3 and r.margins_mm == (25, 15, 20, 20)
    assert HR.num_text(12) == "สิบสอง" and HR.num_text(21) == "ยี่สิบเอ็ด"


def test_blank_contract_form_is_complete(tmp_path):
    """แบบสัญญาเปล่าตามประกาศครบ: แบบสัญญา, หมายเลข (1)–(7), อนึ่ง, วิธีปฏิบัติ, เลขไทย."""
    from venitsupply import demo, hire_reports as HR
    s = Store(str(tmp_path / "f.vsdb"))
    demo.fill(s)
    h = HR.contract_doc(s, None, blank=True).html()
    assert "แบบสัญญา" in h and "วิธีปฏิบัติเกี่ยวกับสัญญาจ้างงานบริการ" in h and "อนึ่ง" in h
    for k in "๑๒๓๔๕๖๗":
        assert f"({k})" in h
    assert "ฯลฯ" in h and "ตำบล/แขวง" in h and "ถึงวัน" in h and "ตั้งแต่เวลา" in h
    assert HR.split_address("12/3 ถนนเทพกระษัตรี ตำบลไม้ขาว อำเภอถลาง จังหวัดภูเก็ต 83110") == dict(
        no="12/3", road="เทพกระษัตรี", sub="ไม้ขาว", dist="ถลาง", prov="ภูเก็ต")
    assert HR.work_hours_parts("วันจันทร์ถึงวันศุกร์ เวลา 08.30 น. ถึง 16.30 น.") == ("จันทร์", "ศุกร์", "08.30", "16.30")


def _insp_book(path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "บัญชี4 พร้อมใช้งาน"
    ws.append(["ลำดับ", "หมายเลขครุภัณฑ์", "รายการ", "ได้รับมาเมื่อ", "ราคาที่ได้มา"])
    ws.append(["กองการศึกษา"])
    ws.append([1, "400-50-0001", "โต๊ะทำงาน", "01 ตุลาคม 2549", 3000])
    ws.append(["กองช่าง", None, None, None, None, 14])          # หัวกองที่มีเลขหน้าในแถวเดียวกัน
    ws.append([2, "078-50-0001", "กล้องวัดระดับ", "01 ตุลาคม 2549", 34000, 15])
    ws.append([3, "079-51-0002", "กล้องวัดมุมและระยะทาง", "01 ตุลาคม 2550", 364500, 15])
    wb.save(path)


def test_inspection_import_kong_header_with_page_number(tmp_path):
    """เจ้าของ 30 ธ.ค. 2569: ครุภัณฑ์สำรวจต้องอยู่กองช่าง (หัวกองมีเลขหน้า) · ไฟล์ที่นำเข้าด้วยรุ่นเก่าแก้กองให้เอง."""
    p = tmp_path / "b.xlsx"
    _insp_book(p)
    s = Store(str(tmp_path / "f.vsdb"))
    s.import_inspection_xlsx(str(p))
    dept = lambda n: s.one("SELECT d.name FROM assets a JOIN departments d ON d.id=a.department_id "
                           "WHERE a.number=?", (n,))["name"]
    assert dept("078-50-0001") == "กองช่าง" and dept("079-51-0002") == "กองช่าง" and dept("400-50-0001") == "กองการศึกษา"
    # จำลองข้อมูลที่นำเข้าด้วยรุ่นเก่า (ค้างอยู่กองการศึกษา) + ไฟล์ที่เก็บไว้ในโปรแกรม
    edu = s.one("SELECT id FROM departments WHERE name='กองการศึกษา'")["id"]
    s.con.execute("UPDATE assets SET department_id=?", (edu,))
    s.attach_file("ครุภัณฑ์", str(p), title="บัญชีผลการตรวจสอบพัสดุประจำปี (ไฟล์ที่นำเข้า)")
    s.set_setting("import_dept_repaired", "")
    assert s.repair_import_departments() == 2 and dept("078-50-0001") == "กองช่าง"
    assert s.repair_import_departments() == 0                     # ครั้งเดียว
    # ไม่มีไฟล์เก็บไว้: นำเข้าไฟล์เดิมอีกครั้งก็แก้กองได้ ไม่เพิ่มรายการซ้ำ
    s.con.execute("UPDATE assets SET department_id=?", (edu,))
    st = s.import_inspection_xlsx(str(p))
    assert st["added"] == 0 and st["updated"] == 3 and dept("079-51-0002") == "กองช่าง"


def test_excel_export_ready_to_print(tmp_path):
    """เจ้าของ 30 ธ.ค. 2569: ส่งออกตารางแล้วพิมพ์ได้ทันที A4/A3 (พอดีความกว้าง หัวตารางซ้ำทุกหน้า เส้นตาราง เลขหน้า)."""
    import zipfile
    from venitsupply import demo, reports as R
    s = demo.fill(Store())
    for paper, code in (("A4", 9), ("A3", 8)):
        p = tmp_path / f"a_{paper}.xlsx"
        R.to_xlsx(R.asset_list(s), str(p), paper=paper)
        z = zipfile.ZipFile(p)
        sh, wb = z.read("xl/worksheets/sheet1.xml").decode(), z.read("xl/workbook.xml").decode()
        assert f'paperSize="{code}"' in sh and 'fitToWidth="1"' in sh and 'fitToHeight="0"' in sh
        assert "_xlnm.Print_Titles" in wb and "<mergeCell " in sh and "&amp;P / &amp;N" in sh
        assert 'customWidth="1"' in sh and "<borders count=\"2\">" in z.read("xl/styles.xml").decode()


def test_memo_thai_digits_whole_document(tmp_path):
    """เจ้าของ 30 ธ.ค. 2569: บันทึกข้อความใช้เลขไทยทั้งฉบับ."""
    import re as _re
    from venitsupply import demo, hire_reports as HR
    s = demo.fill(Store())
    r = HR.hire_approval_memo(s, s.contracts(2570)[0]["id"])
    text = _re.sub(r"<[^>]+>", "", r.head_html + r.before)
    assert r.thai_digits and not _re.search(r"[0-9]", text) and "๑. เรื่องเดิม" in text
