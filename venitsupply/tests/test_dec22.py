"""2026.12.22.1: แฟ้มเอกสารตามขั้นตอน (หนังสือสั่งการ ว 322/ว 159/ว 124/ว 78/ว 206) แก้ไขแบบ Word รวมเล่มมีสารบัญ."""
import zipfile

import pytest

from venitsupply import casefile as CF
from venitsupply import demo
from venitsupply import hire_reports as HR
from venitsupply.db import Store


@pytest.fixture()

def store():
    s = demo.fill(Store(":memory:"))
    s.ensure_manpower()
    return s


def test_case_info_round_trip(store):
    pid = store.procurements(2570)[0]["id"]
    store.set_case_info("proc", pid, {"tor_by": "นายทดสอบ", "survey_rows": [["กระดาษ", 2, "รีม", 120, 125, 130, ""]]})
    info = store.case_info("proc", pid)
    assert info["tor_by"] == "นายทดสอบ"
    c = CF.ProcCase(store, pid)
    assert c.value("tor_by") == "นายทดสอบ"
    vendors, rows = c.survey()
    assert rows[0][0] == "กระดาษ"
    store.set_case_info("proc", pid, {"tor_by": ""})
    assert "tor_by" not in store.case_info("proc", pid) or not store.case_info("proc", pid)["tor_by"]


def test_steps_build_in_order(store):
    pid = store.procurements(2570)[0]["id"]
    st = CF.steps(store, "proc", pid)
    assert [x["n"] for x in st] == list(range(1, len(st) + 1))
    assert st[0]["key"] == "s1" and len(st) >= 7
    for x in st:
        html, land, edited = CF.step_html(store, "proc", pid, x)
        assert "<" in html and not edited
    cid = store.con.execute("select id from hire_contracts").fetchone()[0]
    keys = [x["key"] for x in CF.steps(store, "contract", cid)]
    assert keys[:4] == ["s0", "s1", "s1a", "s2"] and "s6" in keys
    # TOR ข้อ 5–10 ของงานจ้างเหมาบุคคลใช้ค่าที่ผู้ใช้กรอก
    jid = store.contract(cid)["job_id"]
    store.set_case_info("job", jid, {"tor_fine": "ปรับวันละ 100 บาท"})
    assert "ปรับวันละ 100 บาท" in HR.tor(store, jid, cid).html()


def test_edit_save_and_clear(store):
    pid = store.procurements(2570)[0]["id"]
    st = CF.steps(store, "proc", pid)[0]
    store.save_case_edit("proc", pid, "s1", "<html><body><p>ฉบับแก้ไข</p></body></html>")
    html, _, edited = CF.step_html(store, "proc", pid, st)
    assert edited and "ฉบับแก้ไข" in html and "s1" in store.case_edits("proc", pid)
    store.clear_case_edit("proc", pid, "s1")
    assert not CF.step_html(store, "proc", pid, st)[2]


def test_booklet_pdf_and_docx(store, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from venitsupply.pages_casefile import booklet_docx, booklet_pdf
    pid = store.procurements(2570)[0]["id"]
    steps = CF.steps(store, "proc", pid)
    entries = booklet_pdf(store, "proc", pid, steps, tmp_path / "b.pdf")
    assert entries[0][3] == 3                       # ปก 1 สารบัญ 2 เอกสารเริ่มหน้า 3
    assert all(a[3] < b[3] for a, b in zip(entries, entries[1:]))
    data = (tmp_path / "b.pdf").read_bytes()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") + \
        data.count(b"/Type/Page") >= entries[-1][3] or len(data) > 20000
    booklet_docx(store, "proc", pid, steps, tmp_path / "b.docx")
    xml = zipfile.ZipFile(tmp_path / "b.docx").read("word/document.xml").decode()
    assert xml.count("<w:pageBreakBefore/>") >= len(steps) + 1 and "สารบัญ" in xml


def test_docx_reads_editor_html(tmp_path):
    from venitsupply import docx as DX
    html = ("<html><body><p><span style=' font-weight:700;'>หนา</span> ปกติ "
            "<span style=' font-style:italic; text-decoration: underline;'>เอียง</span></p>"
            "<p style='page-break-before:always'>หน้าใหม่</p></body></html>")
    DX.write(tmp_path / "e.docx", html)
    xml = zipfile.ZipFile(tmp_path / "e.docx").read("word/document.xml").decode()
    assert "<w:b/>" in xml and "<w:i/>" in xml and "<w:u " in xml and "<w:pageBreakBefore/>" in xml
    i = xml.index("ปกติ")
    assert "<w:b/>" not in xml[xml.rindex("<w:r>", 0, i):i]


def test_documents_follow_owner_samples(store):
    """ตามตัวอย่างของเจ้าของ (ส่งซ้ำ 25 ธ.ค. 2569): เรื่อง «ขออนุมัติจัดจ้าง…» ไม่ซ้ำคำกริยา, ข้อระเบียบตามประเภทงาน,
    ข้อพิจารณาอ้างเลขข้อ, บันทึกรายงานผล (ขั้น 2, 4) ไม่ผ่านเจ้าหน้าที่, จ้างเหมาบุคคลอ้าง ว 9636 ทุกฉบับหลัก."""
    import re as _re
    pid = store.procurements(2570)[0]["id"]
    store.con.execute("update procurements set kind='จ้าง', title='จ้างซ่อมแซมรถยนต์ส่วนกลาง', amount=15200 where id=?",
                      (pid,))
    st = {x["key"]: x for x in CF.steps(store, "proc", pid)}
    s1 = _ar(CF.step_html(store, "proc", pid, st["s1"])[0])
    assert "ขออนุมัติจัดจ้างซ่อมแซมรถยนต์ส่วนกลาง" in s1 and "จ้างจ้าง" not in s1
    assert "21382" in s1 and "ว 804" in s1 and "ว 877" not in s1      # ซ่อม/บำรุง + วงเงินไม่เกิน 50,000
    assert _re.search(r"ตามข้อ 3\.\d+ ข้อ 3\.\d+ ข้อ 3\.\d+ ในส่วนที่เกี่ยวข้อง", s1)
    for k in ("s2", "s4"):
        assert "ความเห็นเจ้าหน้าที่" not in _ar(CF.step_html(store, "proc", pid, st[k])[0])
    assert "มอบหมายให้เจ้าหน้าที่ดำเนินการต่อไป" in _ar(CF.step_html(store, "proc", pid, st["s4"])[0])
    cid = store.con.execute("select id from hire_contracts").fetchone()[0]
    for x in CF.steps(store, "contract", cid):
        if x["key"] in ("s1", "s1a", "s2", "s3", "s4", "s5"):
            assert "9636" in _ar(CF.step_html(store, "contract", cid, x)[0]), x["key"]


def test_memo_parts_editable(store):
    """ชื่อ ตำแหน่ง ส่วนหัว เรื่องเดิม ข้อเท็จจริง ข้อกฎหมาย ข้อพิจารณา แก้ไข/เพิ่มเติมได้ (เจ้าของ 25 ธ.ค. 2569)."""
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from venitsupply.pages_casefile import MemoEditDialog
    pid = store.procurements(2570)[0]["id"]
    st = CF.steps(store, "proc", pid)[0]
    rep = st["build"]()
    d = MemoEditDialog(None, store, "proc", pid, st, rep.memo_parts)
    d.head["subject"].setText("ขออนุมัติจัดจ้างทดสอบแก้เรื่อง")
    d.secs[1][2].setPlainText("ข้อเท็จจริงที่ผู้ใช้เขียนเอง\nย่อหน้าที่สองที่เพิ่ม")
    d.secs[2][2].appendPlainText("3.99 หนังสือสั่งการที่เพิ่มเอง") if hasattr(d.secs[2][2], "appendPlainText") \
        else d.secs[2][2].setPlainText(d.secs[2][2].toPlainText() + "\n3.99 หนังสือสั่งการที่เพิ่มเอง")
    d._add_section("5. ข้อเสนอเพิ่มเติม", "")
    d.secs[-1][2].setPlainText("ข้อความหัวข้อใหม่")
    d.sig.item(0, 1).setText("นายผู้เสนอ แก้ชื่อ")
    d.sig.item(0, 2).setText("ตำแหน่งที่แก้")
    d._add_sig(["ความเห็นรองปลัด", "นายรอง ทดสอบ", "รองปลัด"])
    d.save()
    html = _ar(CF.step_html(store, "proc", pid, st)[0])
    for t in ("ขออนุมัติจัดจ้างทดสอบแก้เรื่อง", "ข้อเท็จจริงที่ผู้ใช้เขียนเอง", "ย่อหน้าที่สองที่เพิ่ม", "3.99 หนังสือ",
              "5. ข้อเสนอเพิ่มเติม", "ข้อความหัวข้อใหม่", "นายผู้เสนอ แก้ชื่อ", "ตำแหน่งที่แก้", "ความเห็นรองปลัด"):
        assert t in html, t
    ov = CF.memo_override(store, "proc", pid, "s1")
    assert "dept" not in ov and "subject" in ov             # เก็บเฉพาะส่วนที่แก้
    store.set_case_info("proc", pid, {"s1.memo": ""})
    assert "ทดสอบแก้เรื่อง" not in _ar(CF.step_html(store, "proc", pid, st)[0])


def test_buy_and_hire_have_their_own_headings(store):
    """ซื้อ/แลกเปลี่ยน = รายละเอียดคุณลักษณะเฉพาะ (Spec), จ้าง/เช่า = ขอบเขตของงาน (TOR) — ระเบียบฯ ข้อ 21 (25 ธ.ค. 2569)."""
    pid = store.procurements(2570)[0]["id"]
    for kind, want, not_want in (("ซื้อ", "รายละเอียดคุณลักษณะเฉพาะของพัสดุ", "4. ขอบเขตของงาน"),
                                 ("จ้าง", "4. ขอบเขตของงาน", "รายละเอียดคุณลักษณะเฉพาะของพัสดุ (Specification)")):
        store.con.execute("update procurements set kind=?, title='คอมพิวเตอร์โน้ตบุ๊ก' where id=?", (kind, pid))
        st = {x["key"]: x for x in CF.steps(store, "proc", pid)}
        s3 = _ar(CF.step_html(store, "proc", pid, st["s3"])[0])
        s2 = _ar(CF.step_html(store, "proc", pid, st["s2"])[0])
        s1 = _ar(CF.step_html(store, "proc", pid, st["s1"])[0])
        assert want in s3 and not_want not in s3, kind
        if kind == "ซื้อ":
            assert "ผู้จัดทำรายละเอียดคุณลักษณะเฉพาะ" in s1 and "ผู้จัดทำรายละเอียดคุณลักษณะเฉพาะ" in s2
            assert "ผู้ขายไม่สามารถ" in s3 and "ผู้รับจ้างไม่สามารถ" not in s3 and "5. กำหนดเวลาส่งมอบพัสดุ" in s3
        else:
            assert "ผู้จัดทำร่างขอบเขตของงาน" in s1 and "Terms of Reference" in s2
            assert "ผู้รับจ้างไม่สามารถ" in s3 and "ผู้ขายไม่สามารถ" not in s3 and "5. กำหนดเวลาแล้วเสร็จ/ส่งมอบงาน" in s3


def test_outsider_needs_reason_clause_26(store):
    """แต่งตั้งจากคนในหน่วยงานก่อน บุคคลภายนอกต้องมีเหตุผลความจำเป็น ตามระเบียบฯ ข้อ 26 (เจ้าของ 25 ธ.ค. 2569)."""
    pid = store.procurements(2570)[0]["id"]
    st = CF.steps(store, "proc", pid)[0]
    html = _ar(CF.step_html(store, "proc", pid, st)[0])
    assert "(บุคคลภายนอก)" not in html and "ข้อ 26" not in html          # ค่าเริ่มต้น = บุคคลในหน่วยงาน
    store.set_case_info("proc", pid, {"inspector": "นายช่าง ภายนอก", "inspector_src": "นอก",
                                      "outsider_reason": "หน่วยงานไม่มีบุคลากรที่มีความรู้ด้านช่างไฟฟ้า"})
    html = _ar(CF.step_html(store, "proc", pid, st)[0])
    assert "นายช่าง ภายนอก" in html and "(บุคคลภายนอก)" in html
    assert "หน่วยงานไม่มีบุคลากรที่มีความรู้ด้านช่างไฟฟ้า" in html and "ข้อ 26" in html
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from venitsupply.pages_casefile import CaseInfoDialog
    store.set_case_info("proc", pid, {"outsider_reason": ""})
    d = CaseInfoDialog(None, store, "proc", pid)
    warned = []
    QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a))
    d.save()
    assert warned and d.result() == 0                      # ไม่ให้บันทึกถ้าไม่มีเหตุผล


def test_hire_starts_from_position_standard_workload(store):
    """ตัวตั้งต้นของจ้างเหมาบุคคล = ปริมาณงานตามมาตรฐานกำหนดตำแหน่ง ในโครงสร้างงานบุคคล (เจ้าของ 25 ธ.ค. 2569)."""
    store.ensure_manpower()
    cid = store.con.execute("select id from hire_contracts limit 1").fetchone()[0]
    st = CF.steps(store, "contract", cid)
    assert st[0]["key"] == "s0" and "มาตรฐานกำหนดตำแหน่ง" in st[0]["label"]
    assert "บัญชีแสดงการคำนวณจำนวนอัตรากำลัง" in CF.step_html(store, "contract", cid, st[0])[0]
    s1 = CF.step_html(store, "contract", cid, [x for x in st if x["key"] == "s1"][0])[0]
    assert "ตามมาตรฐานกำหนดตำแหน่ง" in s1 and "ภาระงานเทียบได้" in s1


def test_life_notices_cancel_or_amend(store):
    """ประกาศใหม่ยกเลิกหรือไม่ยกเลิกฉบับเดิม — ใช้ทั้งเก่าและใหม่ อ้างอิงได้ (เจ้าของ 25 ธ.ค. 2569)."""
    from venitsupply import lifecycle as LC
    assert LC.detect_mode("ให้ยกเลิกประกาศองค์การบริหารส่วนตำบล ลงวันที่ 3 ตุลาคม 2565")[0] == "replace"
    assert LC.detect_mode("ให้ยกเลิกความในข้อ 3 และให้ใช้ความต่อไปนี้แทน")[0] == "amend"
    assert LC.detect_mode("ประกาศ (ฉบับที่ 2) แก้ไขเพิ่มเติม")[0] == "amend"
    assert LC.detect_mode("ไม่มีข้อความ")[0] is None
    store.run("DELETE FROM life_notices")                 # เริ่มทดสอบจากว่าง (ผู้ใช้ลบฉบับเดิมไม่ได้)
    cats = {c["code"]: c for c in store.categories("asset")}
    a, b = sorted(cats)[:2]
    n1 = store.attach_notice("ประกาศ ก", "2022-10-03", b"%PDF-1", "a.pdf", mode="replace")
    store.set_notice_lives(n1, [(a, "A", 5), (b, "B", 8)])
    n2 = store.attach_notice("ประกาศ ข (แก้ไขเพิ่มเติม)", "2025-01-10", b"%PDF-2", "b.pdf", mode="amend",
                             evidence="แก้ไขเพิ่มเติม")
    store.set_notice_lives(n2, [(a, "A", 7)])
    eff = store.effective_lives()
    assert eff[a]["life"] == 7 and eff[a]["notice"]["id"] == n2 and eff[a]["prev"][0][0] == 5
    assert eff[b]["life"] == 8 and eff[b]["notice"]["id"] == n1          # ฉบับเดิมยังใช้ส่วนที่ไม่ได้แก้
    store.apply_notices()
    note = {c["code"]: c for c in store.categories("asset")}[a]["notice_note"]
    assert "ฉบับที่ 2" in note and "แก้ไขจาก 5 ปี" in note and "ฉบับที่ 1" in note
    st = {n["id"]: n for n in store.notices_status()}
    assert st[n1]["active"] and "ใช้บังคับ 1 ประเภท" in st[n1]["status"] and "ใช้ฉบับที่ 2 แทน" in st[n1]["status"]
    n3 = store.attach_notice("ประกาศ ค (ยกเลิก)", "2026-05-01", b"%PDF-3", "c.pdf", mode="replace")
    store.set_notice_lives(n3, [(a, "A", 4)])
    st = {n["id"]: n for n in store.notices_status()}
    assert not st[n1]["active"] and not st[n2]["active"] and "ถูกยกเลิกโดย ประกาศ ค" in st[n1]["status"]
    eff = store.effective_lives()
    assert eff[a]["life"] == 4 and b not in eff
    from venitsupply.pages_notices import compare_report
    h = compare_report(store).html()
    assert "ฉบับที่ 3" in h and "ถูกยกเลิกโดย" in h



def test_old_notices_kept_for_audit(store):
    """เจ้าของ 25 ธ.ค. 2569: เมื่อแนบประกาศใหม่ ให้ประกาศเดิมยังอยู่ ไม่ลบ ไว้สำหรับตรวจสอบ."""
    import pytest
    before = {n["id"] for n in store.notices()}
    n1 = store.attach_notice("ประกาศ เดิม", "2023-10-01", b"%PDF-old", "old.pdf", mode="replace")
    n2 = store.attach_notice("ประกาศ ใหม่", "2026-10-01", b"%PDF-new", "new.pdf", mode="replace")
    ids = {n["id"] for n in store.notices()}
    assert before | {n1, n2} == ids                       # ฉบับเดิมทุกฉบับยังอยู่
    assert store.notice_data(n1) == b"%PDF-old"           # เปิดไฟล์ฉบับเดิมได้
    st = {n["id"]: n for n in store.notices_status()}
    assert not st[n1]["active"] and "ถูกยกเลิกโดย ประกาศ ใหม่" in st[n1]["status"]
    with pytest.raises(ValueError, match="ตรวจสอบ"):
        store.delete_notice(n1)
    for b in before:
        assert not store.notice_deletable(b)[0]
    assert store.notice_deletable(n2)[0]                  # ฉบับที่แนบล่าสุด (แนบผิด) ลบได้
    store.delete_notice(n2)
    assert n1 in {n["id"] for n in store.notices()}



def test_new_notice_overrides_matching_items_only(store):
    """เจ้าของ 25 ธ.ค. 2569: รายการที่ตรงกับรายการเดิมใช้ประกาศชุดใหม่ ที่ไม่มีให้ประกาศเดิมใช้บังคับต่อไปจนกว่าจะยกเลิก."""
    from venitsupply import lifecycle as LC
    store.run("DELETE FROM life_notices")
    cats = {c["code"]: c["name"] for c in store.categories("asset")}
    codes = sorted(cats)[:4]
    n1 = store.attach_notice("ฉบับเดิม", "2022-10-03", b"%PDF", "a.pdf", mode="replace")
    store.set_notice_lives(n1, [(c, cats[c], 5) for c in codes])
    n2 = store.attach_notice("ฉบับใหม่", "2026-12-25", b"%PDF", "b.pdf", mode="amend")
    st = {n["id"]: n for n in store.notices_status()}
    assert "ยังไม่มีอัตรา" in st[n2]["status"] and st[n1]["used"] == 4          # ยังไม่กรอก → ฉบับเดิมทั้งหมด
    # อ่านอัตราจากตาราง: รหัส/ชื่อ + อายุ (เลขไทยก็ได้)
    text = f"{codes[0]}\t{cats[codes[0]]}\t๘\n{cats[codes[1]]}   10 ปี\nอื่น ๆ 3"
    rates = LC.parse_notice_rates(text, cats)
    assert rates == {codes[0]: 8.0, codes[1]: 10.0}
    store.set_notice_lives(n2, [(c, cats[c], v) for c, v in rates.items()])
    eff = store.effective_lives()
    assert eff[codes[0]]["life"] == 8 and eff[codes[0]]["notice"]["id"] == n2
    assert eff[codes[2]]["life"] == 5 and eff[codes[2]]["notice"]["id"] == n1    # ไม่มีในฉบับใหม่ → ฉบับเดิม
    st = {n["id"]: n for n in store.notices_status()}
    assert st[n1]["active"] and st[n2]["active"]
    assert "ใช้บังคับ 2 ประเภท" in st[n1]["status"] and "2 ประเภทใช้ฉบับที่ 2 แทน" in st[n1]["status"]
    assert st[n2]["status"].startswith("ใช้บังคับ 2 ประเภท")


def test_empty_new_notice_not_filled_on_reopen(tmp_path):
    """ประกาศใหม่ที่ยังไม่กรอกอัตรา ต้องไม่ถูกเติมด้วยอัตราเดิมเมื่อเปิดไฟล์ใหม่ (ไม่ทับประกาศเดิม)."""
    from venitsupply.db import Store
    p = str(tmp_path / "r.vsdb")
    s = Store(p)
    s.ensure_lifecycle()
    n2 = s.attach_notice("ฉบับใหม่", "2026-12-25", b"%PDF", "b.pdf", mode="amend")
    s.con.close()
    s = Store(p)
    assert not s.notice_lives(n2)
    st = {n["id"]: n for n in s.notices_status()}
    assert "ยังไม่มีอัตรา" in st[n2]["status"]


def _ar(h):
    """บันทึกข้อความใช้เลขไทยทั้งฉบับ — แปลงกลับเป็นเลขอารบิกเพื่อเทียบข้อความในการทดสอบ."""
    return h.translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789"))
