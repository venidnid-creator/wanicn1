# SPDX-License-Identifier: GPL-3.0-or-later
"""หนังสือรับรองผลงานก่อสร้าง (owner, 22 Dec «เพิ่มเมนู ออกหนังสือรับรองผลงานก่อสร้าง ทำแบบฟอร์มให้ผู้ใช้ได้กรอก
ครับ» — «อ้างอิงแหล่งข้อมูลมาจากที่นี้ ปรับเพิ่มเติมได้»)."""
import pymupdf
import pytest

from readwanicn import certify as C
from readwanicn import procure as P


def _project():
    return P.Project(title="ก่อสร้างห้องน้ำอาคารอเนกประสงค์ หมู่ที่ 3", agency="อบต.ไม้ขาว",
                     contractor="หจก. ตัวอย่างก่อสร้าง", contract_no="12/2569", contract_date="2026-11-15",
                     project_no="69119012345", work_type="road", mid_price=742171.45, offer=728000,
                     start="2026-11-16", days=90)


def test_the_project_fills_the_certificate_and_the_agency_lines_are_kept():
    base = C.Cert(address="ตำบลไม้ขาว", signer="นายก", position="นายก อบต.", issuer="เดิม")
    c = C.from_project(_project(), base)
    assert (c.project, c.issuer, c.company, c.contract_no) == (
        "ก่อสร้างห้องน้ำอาคารอเนกประสงค์ หมู่ที่ 3", "อบต.ไม้ขาว", "หจก. ตัวอย่างก่อสร้าง", "12/2569")
    assert c.value == 728000 and c.project_no == "69119012345"
    assert c.address == "ตำบลไม้ขาว" and c.signer == "นายก"           # not in the project: kept
    assert c.end_date == "2027-02-13"                                   # 16 Nov + 90 days (the 90th day)
    assert [(w.kind, w.amount) for w in c.works] == [("งานก่อสร้างทาง", 728000)]
    assert C.Cert.from_dict(c.to_dict()) == c


def test_the_letter_follows_the_comptroller_general_form():
    c = C.from_project(_project())
    c.tax_id, c.delivered, c.issue_date, c.signer = "0833560001234", "2027-02-10", "2027-03-01", "นายตัวอย่าง"
    html = C.render(c, thai=False)
    for text in ("หนังสือรับรองผลงานก่อสร้าง", "หนังสือฉบับนี้ให้ไว้เพื่อรับรองว่า", "เลขที่เสียภาษี",
                 "เลขที่คุมสัญญา", "สิ้นสุดสัญญาวันที่", "<b>13 กุมภาพันธ์ 2570</b>", "728,000.00",
                 "เจ็ดแสนสองหมื่นแปดพันบาทถ้วน", "ส่งมอบงานงวดสุดท้าย", "และมีการตรวจรับงานงวดสุดท้ายแล้ว",
                 "ได้ทำงานแล้วเสร็จเป็นไปตามแบบรูปรายการงานก่อสร้างและสัญญาจ้างทุกประการ",
                 "โดยมีประเภทผลงานก่อสร้าง", "วงเงินที่รับรองผลงาน", "รายละเอียดประเภทผลงานก่อสร้างตามเอกสารแนบ",
                 "ให้ไว้ ณ วันที่", "(นายตัวอย่าง)", "ใบแจ้งปริมาณงานและราคาของการส่งมอบงานทั้งสัญญา"):
        assert text in html, text
    assert C.DOTS in html                                     # เลขที่คุมสัญญา not given: dots to fill by hand
    assert "๗๒๘,๐๐๐.๐๐" in C.render(c, thai=True)
    # a joint venture: each line says whose work it is
    c.joint = True
    c.works = [C.Work("งานก่อสร้างทาง", 500000, "บริษัท ดีดี จำกัด"), C.Work("งานก่อสร้างสะพาน ประเภท ๔", 228000, "บริษัท มายน์ จำกัด")]
    html = C.render(c, thai=False)
    assert "- <b>งานก่อสร้างทาง</b> เป็นผลงานของ <b>บริษัท ดีดี จำกัด</b>" in html
    assert "เป็นผลงานของ <b>บริษัท มายน์ จำกัด</b>" in html


def test_checks_before_the_letter_is_made():
    c = C.Cert(tax_id="12345", value=100, works=[C.Work("งานก่อสร้างทาง", 150)], joint=True)
    issues = " ".join(C.check(c))
    assert "13 หลัก" in issues and "เกินมูลค่าตามสัญญา" in issues and "ชื่อนิติบุคคล" in issues
    assert "เป็นผลงานของ" in issues
    assert len(C.BRANCHES) == 11 and "งานก่อสร้างขุดลอกและบำรุงรักษาร่องน้ำภายในประเทศ" in C.BRANCHES


def test_the_form_window_prefills_shows_one_page_and_saves(tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from readwanicn.certify_view import CertDialog
    from readwanicn.docedit import register_thai_fonts
    from readwanicn.ui import asset
    QApplication.instance() or QApplication([])
    fam = register_thai_fonts(asset)
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    sent = []
    d = CertDialog(_project(), asset("garuda.png"), settings=settings, family=fam, open_in_editor=sent.append)
    assert d.inputs["project"].text() == _project().title and d.value.value() == 728000
    assert d.dates["end_date"].iso() == "2027-02-13"
    assert d.table.isColumnHidden(1)                          # «เป็นผลงานของ» only for a joint venture
    d.joint.setChecked(True)
    assert not d.table.isColumnHidden(1)
    d.joint.setChecked(False)
    d.inputs["signer"].setText("นายตัวอย่าง ใจดี")
    d.inputs["address"].setText("ตำบลไม้ขาว อำเภอถลาง จังหวัดภูเก็ต")
    d.refresh()
    assert d.page_count() == 1 and not d.pages.pixmap().isNull()
    pdf = d.save_pdf(str(tmp_path / "c.pdf"))
    text = pymupdf.open(pdf)[0].get_text()
    assert "หมายเหตุ" in text and "ใบแจ" in text and pymupdf.open(pdf).page_count == 1
    docx = d.save_docx(str(tmp_path / "c.docx"))
    import docx as D
    assert "หนังสือรับรองผลงานก่อสร้าง" in "\n".join(p.text for p in D.Document(docx).paragraphs)
    d.inputs["no"].setText("001/2570")
    d.cert().save(tmp_path / "a.rwcert.json")
    assert C.Cert.load(tmp_path / "a.rwcert.json").no == "001/2570"
    # the agency's own lines come back next time
    again = CertDialog(None, settings=settings, family=fam)
    assert again.inputs["signer"].text() == "นายตัวอย่าง ใจดี" and again.inputs["address"].text().startswith("ตำบล")
    d.to_editor()
    assert sent and "หนังสือรับรองผลงานก่อสร้าง" in sent[0] and d.sent
