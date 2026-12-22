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
    assert keys[:3] == ["s1", "s1a", "s2"] and "s6" in keys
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
