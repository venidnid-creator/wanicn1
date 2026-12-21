"""2026.12.21.1: นำเข้าบัญชีตรวจสอบ (แถวไม่มีลำดับ/ส่วนประกอบ), ผู้ลงนามแยกกอง, เอกสารแนบ, สขร.1, อายุการใช้งาน."""
import datetime as dt

import pytest

from venitsupply import demo
from venitsupply import license as L
from venitsupply import reports as R
from venitsupply.db import Store


def test_import_rows_without_seq_and_components(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "บัญชี4 พร้อมใช้งาน"
    ws.append(["บัญชีที่ 4"])
    ws.append(["ลำดับ", "หมายเลขครุภัณฑ์", "รายการ", "ได้รับมาเมื่อ", "ราคาที่ได้มา"])
    ws.append(["สำนักปลัด"])
    ws.append([1, "108-69-0010/1", "ชุดควบคุมเสียงตามสาย", "12 พฤษภาคม 2569", 207242.61])
    ws.append([None, "108-69-0010/2", "ชุดเครื่องรับสัญญาณ ประกอบด้วย", "12 พฤษภาคม 2569", 36367.09])
    ws.append([2, None, "1. เครื่องรับสัญญาณลูกข่าย", None, None])
    ws.append([3, None, "2. เครื่องสำรองไฟฟ้า", None, None])
    ws.append(["กองการศึกษา"])
    ws.append([4, "400-69-0001", "โต๊ะทำงาน", "1 ตุลาคม 2568", 5000])
    f = tmp_path / "a.xlsx"
    wb.save(f)
    s = Store(tmp_path / "a.vsdb")
    s.ensure_lifecycle()
    st = s.import_inspection_xlsx(f)
    assert st["total"] == 3 and st["components"] == 2
    a = s.one("SELECT a.*, d.name AS dn FROM assets a LEFT JOIN departments d ON d.id=a.department_id "
              "WHERE number='108-69-0010/2'")
    assert a is not None and "เครื่องรับสัญญาณลูกข่าย" in a["note"] and a["dn"] == "สำนักปลัด"
    assert s.one("SELECT d.name FROM assets a JOIN departments d ON d.id=a.department_id "
                 "WHERE number='400-69-0001'")["name"] == "กองการศึกษา"
    assert s.import_inspection_xlsx(f)["added"] == 0          # นำเข้าซ้ำ: ไม่เพิ่มรายการซ้ำ


def test_repair_bad_dates_and_division_signers(tmp_path):
    s = demo.fill(Store(tmp_path / "b.vsdb"))
    pid = s.procurements()[0]["id"]
    s.con.execute("UPDATE procurements SET due_date='1752-09-14' WHERE id=?", (pid,))
    s.con.commit()
    assert s.repair_procurements() >= 1
    assert s.procurement(pid)["due_date"] is None
    did = s.save_division(dict(name="กองทดสอบ"))
    sub = s.save_division(dict(name="งานย่อย", parent_id=did, kind="งาน"))
    s.set_division_signers(did, {"officer": ("นาย ก", "เจ้าพนักงานพัสดุ"), "head": ("", "")})
    assert s.signer("officer", sub) == ("นาย ก", "เจ้าพนักงานพัสดุ")
    assert s.signer("head", did) == (s.setting("head"), s.setting("head_pos"))      # ว่าง = ค่าของหน่วยงาน


def test_attachments_kept_as_files(tmp_path):
    s = Store(tmp_path / "c.vsdb")
    a1 = s.attach_file("จัดซื้อจัดจ้าง", b"v1", title="ใบเสนอราคา", filename="q.pdf", ref_id=7)
    a2 = s.attach_file("จัดซื้อจัดจ้าง", b"v2", title="ใบเสนอราคา", filename="q.pdf", ref_id=7)
    rows = s.attachments("จัดซื้อจัดจ้าง", 7)
    assert {r["id"] for r in rows} == {a1, a2}                # ทุกฉบับ ไม่ทับกัน
    assert all(r["file"].exists() for r in rows)
    assert (tmp_path / "c_เอกสารแนบ").is_dir()
    s.attach_notice("ประกาศ", "2565-10-03", b"%PDF", filename="n.pdf")
    assert any(r["source"] == "n" for r in s.attachments())
    s.delete_attachment("a", a1)
    assert len(s.attachments("จัดซื้อจัดจ้าง")) == 1


def test_skr1_monthly(tmp_path):
    s = demo.fill(Store(tmp_path / "d.vsdb"))
    p = next(p for p in s.procurements() if p["order_date"])
    y, m = int(p["order_date"][:4]) + 543, int(p["order_date"][5:7])
    r = R.skr1_report(s, y, m)
    assert r.header[0] == "ลำดับที่" and any(row[1] for row in r.rows)
    assert "สขร" in r.html()
    R.to_xlsx(r, tmp_path / "skr.xlsx")
    assert "ไม่มีการจัดซื้อจัดจ้าง" in R.skr1_report(s, 2500, 1).html()


def test_license_one_year_then_password(tmp_path):
    f = tmp_path / "lic.json"
    day0 = dt.date(2027, 1, 1)
    lic = L.License(path=f, today=day0, backups=[], registry=False, traces=[])
    assert lic.days_left == 365 and not lic.expired and not lic.renewable
    later = L.License(path=f, today=day0 + dt.timedelta(days=366), backups=[], registry=False, traces=[])
    assert later.expired and later.request_n == 1
    pw = L.password_for(later.machine, "user@example.com", 1)
    assert later.sign_in("user@example.com", "wrong", True) == "password"
    assert later.sign_in("user@example.com", pw, True) == "renewed" and not later.expired
    assert later.machine.startswith("VS-")
