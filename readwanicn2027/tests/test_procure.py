# SPDX-License-Identifier: GPL-3.0-or-later
"""ว651 price reduction, ว124 work plan, ว78 domestic-material plans: reading the bill
from a spreadsheet, a document and a PDF, the arithmetic, the reports and the window."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("READWANICN_OFFLINE", "1")

import pymupdf
import pytest

from readwanicn import procure as P

ASSETS = os.path.join(os.path.dirname(__file__), "..", "assets")

# a ปร.4 shaped like the e-GP export: two header rows, numbered headings, material + labour
HEAD = [["ลำดับที่", "รายการ", "จำนวน", "หน่วย", "ค่าวัสดุ", "", "ค่าแรงงาน", "", "รวม", "หมายเหตุ"],
        ["", "", "", "", "ราคาต่อหน่วย", "จำนวนเงิน", "ราคาต่อหน่วย", "จำนวนเงิน", "ค่าวัสดุและแรงงาน", ""]]
LINES = [
    [1, "1. งานก่อสร้างอาคาร"],
    [2, "   1.1 งานโครงสร้าง"],
    [3, "      1.1.1 คอนกรีตผสมเสร็จ (Cube 240 ksc.)", 10, "ลบ.ม.", 3000, 30000, 400, 4000, 34000],
    [4, "      1.1.2 เหล็กข้ออ้อย DB 12 มม. (SD40)", 1000, "กก.", 22, 22000, 4, 4000, 26000],
    [5, "      1.1.3 เหล็กกล่อง 100 x 100 x 3.2 mm. (8.70 kg/m. +/-)", 10, "ท่อน", 1500, 15000, "", "", 15000],
    [6, "      1.1.4 แผ่นเหล็ก Plate 250 X 250 X 15 มม.", 4, "แผ่น", 600, 2400, "", "", 2400],
    [7, "      1.1.5 ทาสีกันสนิมเหล็ก", 20, "ตร.ม.", 80, 1600, 40, 800, 2400],
    [8, "   1.2 งานสถาปัตยกรรม"],
    [9, "      1.2.1 ผนังก่ออิฐมอญ", 100, "ตร.ม.", 150, 15000, 100, 10000, 25000],
    [10, "      1.2.2 เหล็กตะแกรง Wire Mesh Ø 4 mm. @ 0.20 m.#", 50, "ตร.ม.", 60, 3000, 20, 1000, 4000],
]
COST = 34000 + 26000 + 15000 + 2400 + 2400 + 25000 + 4000          # 108,800
FOOT = [["", "", "", "", "", "", "", "f", 1.3015]]


def _rows():
    return [["แบบ ปร.4"], ["ชื่อโครงการ/งานก่อสร้าง  ก่อสร้างอาคารทดสอบ ตำบลทดสอบ"],
            ["หน่วยงานเจ้าของโครงการ/งานก่อสร้าง  องค์การบริหารส่วนตำบลทดสอบ"]] + HEAD + LINES + FOOT


def _xlsx(path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "ต้นฉบับ"
    for r in _rows():
        ws.append(r)
    wb.save(path)


def _docx(path):
    import docx
    d = docx.Document()
    d.add_paragraph("ชื่อโครงการ ก่อสร้างอาคารทดสอบ")
    t = d.add_table(rows=0, cols=10)
    for r in HEAD + LINES:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = str(v)
    d.save(path)


def _pdf(path):
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)
    font = os.path.join(ASSETS, "Laksaman.ttf")
    widths = [40, 280, 50, 45, 70, 70, 70, 70, 80, 40]
    y = 40
    for r in HEAD[:1] + LINES:
        x = 20
        for i, w in enumerate(widths):
            page.draw_rect(pymupdf.Rect(x, y, x + w, y + 18), width=0.5)
            v = r[i] if i < len(r) else ""
            if i == 0 and r is HEAD[0]:
                v = "ลำดับที่"
            page.insert_text((x + 2, y + 13), str(v), fontsize=8, fontfile=font, fontname="th")
            x += w
        y += 18
    doc.save(path)


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# -- arithmetic -------------------------------------------------------------------------------

def test_reduction_matches_the_651_examples():
    # ว651 ตัวอย่างงานก่อสร้างทาง: 2,376,181.32 / 2,200,000 / ค่าใช้จ่ายพิเศษ 500,000 → ร้อยละ 9.39
    r = P.reduction(2_376_181.32, 2_200_000, 500_000)
    assert r.mid_net == 1_876_181.32 and r.offer_net == 1_700_000 and r.diff == 176_181.32
    assert round(r.pct_down, 2) == 9.39
    # ตัวอย่างชลประทาน → ร้อยละ 4.20
    assert round(P.reduction(3_109_714.96, 3_000_000, 500_000).pct_down, 2) == 4.20
    # ตัวอย่าง 3 จังหวัดชายแดนภาคใต้: ราคากลาง 25,181,816 บวกเพิ่มร้อยละ 5 = 26,440,906.80
    s = P.reduction(25_181_816, 24_800_000, 1_000_000, P.SOUTH_UPLIFT)
    assert s.mid_net == 25_390_906.80 and s.offer_net == 23_750_000 and s.diff == 1_640_906.80
    # the owner's sheet: 4,831,709.89 → 4,790,000 = ลดลง 41,709.89, 0.86 %, คงเหลือ 99.14 %
    o = P.reduction(4_831_709.89, 4_790_000)
    assert o.diff == 41_709.89 and round(o.pct_down, 2) == 0.86 and round(o.pct_left, 2) == 99.14


def _building_example() -> P.Project:
    """ว651 ตัวอย่างงานก่อสร้างอาคาร: 16,230,000 × 1.2592 + ครุภัณฑ์ 3,500,000 × 1.07 + พิเศษ 1,000,000."""
    items = [P.Item("1 งานก่อสร้างอาคาร", header=True, code="1", level=1),
             P.Item("1.1 เสาเหล็กกล่อง", "ท่อน", 100, cost=5_000_000, code="1.1", level=2),
             P.Item("1.2 แผงกั้นห้อง", "ชุด", 100, cost=4_000_000, code="1.2", level=2),
             P.Item("1.3 งานอื่น", "งาน", 1, cost=7_230_000, code="1.3", level=2),
             P.Item("2 งานครุภัณฑ์จัดซื้อ", header=True, code="2", level=1),
             P.Item("2.1 โต๊ะ", "ตัว", 50, cost=2_000_000, code="2.1", level=2, equip=True),
             P.Item("2.2 เก้าอี้", "ตัว", 50, cost=1_500_000, code="2.2", level=2, equip=True),
             P.Item("3 ค่าใช้จ่ายพิเศษตามข้อกำหนด", header=True, code="3", level=1),
             P.Item("3.1 ค่าใช้จ่ายสำหรับอุปกรณ์พิเศษ", "งาน", 1, cost=500_000, code="3.1", level=2, special=True),
             P.Item("3.2 ค่าใช้จ่ายที่เกิดจากการกำหนดให้ใช้ร้านพิเศษ", "งาน", 1, cost=500_000, code="3.2", level=2,
                    special=True)]
    return P.Project(items=items, factor=1.2592, mid_price=25_181_816, offer=24_800_000)


def test_651_spreads_the_offer_over_every_line():
    p = _building_example()
    res = P.compute_651(p)
    assert res.factor == 1.2592
    assert res.mid_total == 25_181_816.0
    groups = {g[0]: g for g in res.groups}
    assert groups["งานก่อสร้าง"][3] == 20_436_816.0
    assert groups["งานครุภัณฑ์จัดซื้อ"][3] == 3_745_000.0
    assert groups["ค่าใช้จ่ายพิเศษตามข้อกำหนด"][3] == 1_000_000.0
    # ค่าใช้จ่ายพิเศษ is not reduced; the rest adds up to the offer to the satang
    assert [r.reduced for r in res.rows if r.item.special] == [500_000.0, 500_000.0]
    assert res.reduced_total == 24_800_000.0
    assert round(res.red.pct_down, 2) == 1.58
    adj = res.rows[res.adjust_row]
    assert not adj.item.special and abs(adj.adjusted) < 0.0001 * res.reduced_total
    for r in res.rows:
        if not r.item.header and r.item.qty:
            assert r.unit_price == P.round_down(r.reduced / r.item.qty)     # ว651: ตัดเศษ
    sub = P.subtotals(res.rows, "reduced")
    assert abs(sub[0] + sub[4] + sub[7] - 24_800_000) < 0.005


def test_651_south_adds_five_per_cent():
    p = _building_example()
    p.work_type = "building_south"
    res = P.compute_651(p)
    assert res.mid_up_total == 26_440_906.80
    assert [r.reduced for r in res.rows if r.item.special] == [525_000.0, 525_000.0]
    assert res.reduced_total == 24_800_000.0


def test_124_plan_and_checkpoints():
    p = _building_example()
    P.auto_plan(p, 8)
    p.days = 240
    plan = P.compute_124(p)
    assert plan.months == 8 and plan.days == [30] * 8
    assert not plan.bad_lines
    assert abs(plan.acc_money[-1] - 24_800_000) < 0.05 and abs(plan.acc_plan[-1] - 100) < 1e-6
    assert all(b >= a for a, b in zip(plan.acc_plan, plan.acc_plan[1:]))
    assert [c[3] for c in plan.checks] == [25.0, 65.0, 85.0]
    assert plan.checks[0][1] == 3                     # day 120 of 240 is the end of month 4
    assert P.month_days(3, 75) == [30, 30, 15]


def test_78_weights_and_rates(tmp_path):
    p = P.read_bill(_write(tmp_path, "bill.xlsx", _xlsx))
    p.offer = P.r2(p.mid_price * 0.97)
    w = P.compute_78(p)
    steel = {it.code: t for it, t, _d in w.steel}
    assert set(steel) == {"1.1.2", "1.1.3", "1.1.4", "1.2.2"}          # not ทาสีกันสนิมเหล็ก
    assert steel["1.1.2"] == pytest.approx(1.0)                         # 1,000 กก.
    assert steel["1.1.3"] == pytest.approx(10 * 8.70 * 6 / 1000)        # kg/m × 6 m a bar
    assert steel["1.1.4"] == pytest.approx(4 * 0.25 * 0.25 * 0.015 * 7850 / 1000)
    assert steel["1.2.2"] == pytest.approx(50 * 2 / 0.2 * 3.14159265 * 0.004 ** 2 / 4 * 7850 / 1000, rel=1e-6)
    assert w.mat_pct == 100.0 and w.steel_pct == 100.0 and w.mat_ok and w.steel_ok
    it = next(i for i, _t, _d in w.steel if i.code == "1.1.2")
    it.domestic = 50.0
    assert not P.compute_78(p).steel_ok
    assert P.compute_78(p).exempt.startswith("วงเงินจ้าง")             # under 500,000 baht


def test_baht_text():
    assert P.baht_text(4_790_000) == "สี่ล้านเจ็ดแสนเก้าหมื่นบาทถ้วน"
    assert P.baht_text(121.25) == "หนึ่งร้อยยี่สิบเอ็ดบาทยี่สิบห้าสตางค์"
    assert P.num("๑,๒๓๔.๕๐") == 1234.5 and P.num("-") is None


# -- reading --------------------------------------------------------------------------------

def _write(tmp_path, name, fn):
    path = tmp_path / name
    fn(str(path))
    return str(path)


@pytest.mark.parametrize("name,fn", [("bill.xlsx", _xlsx), ("bill.docx", _docx), ("bill.pdf", _pdf)])
def test_read_bill_from_spreadsheet_document_and_pdf(tmp_path, name, fn):
    p = P.read_bill(_write(tmp_path, name, fn))
    leaves = p.leaves
    assert len(leaves) == 7
    assert p.cost_total == pytest.approx(COST)
    assert [it.code for it in p.items][:3] == ["1", "1.1", "1.1.1"]
    assert p.items[0].header and p.items[1].header and not p.items[2].header
    assert leaves[0].qty == 10 and leaves[0].unit == "ลบ.ม."
    if name == "bill.xlsx":
        assert p.factor == 1.3015
        assert p.mid_price == P.r2(COST * 1.3015)
        assert p.title.startswith("ก่อสร้างอาคารทดสอบ")
        assert p.agency == "องค์การบริหารส่วนตำบลทดสอบ"


def test_project_saves_and_loads(tmp_path):
    p = _building_example()
    P.auto_plan(p, 4)
    p.items[1].kg_per_unit = 52.2
    path = tmp_path / "งาน.rwprice.json"
    p.save(path)
    q = P.Project.load(path)
    assert q.to_dict() == p.to_dict()
    assert q.items[5].equip and q.items[8].special and q.items[1].kg_per_unit == 52.2


# -- reports and window ------------------------------------------------------------------------

def test_reports_pdf_and_spreadsheet(app, tmp_path):
    from openpyxl import load_workbook

    from readwanicn import procure_report as R
    p = _building_example()
    p.title = "อาคารทดสอบ"
    P.auto_plan(p, 6)
    p.days = 180
    for kind, sheets in (("651", 2), ("124", 1), ("78", 3)):
        files = R.write(kind, p, tmp_path / f"r{kind}.pdf", "Laksaman")
        doc = pymupdf.open(str(files[0]))
        text = "".join(pg.get_text() for pg in doc)
        assert doc.page_count >= 1 and "หน้า 1/" in text
        assert len(load_workbook(files[1]).sheetnames) == sheets
        if kind == "651":
            assert "24,800,000.00" in text and "1.57" in text
        if kind == "124":
            assert "ACC PLAN" in text
        if kind == "78":
            assert "ภาคผนวก 3" in text
    p.work_type = "road"
    files = R.write("651", p, tmp_path / "road.pdf", "Laksaman", xlsx=False)
    assert "สะพาน และท" in "".join(pg.get_text() for pg in pymupdf.open(str(files[0])))


def test_window_fills_and_edits(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QStandardPaths, Qt

    from readwanicn import procure_view as V
    monkeypatch.setattr(V, "store_dir", lambda: tmp_path)
    QStandardPaths.setTestModeEnabled(True)
    p = P.read_bill(_write(tmp_path, "bill.xlsx", _xlsx))
    p.offer = 130_000
    dlg = V.ProcureDialog("Laksaman", project=p)
    assert dlg.t651.rowCount() == len(p.items)
    assert dlg.kind.currentData() == "building"
    dlg.months.setValue(3)
    assert dlg.t124.columnCount() == 5 + 3 and P.compute_124(p).months == 3
    assert dlg.p.days == 90
    # tick a line as ครุภัณฑ์: its factor becomes 1.07
    dlg.t651.item(2, 9).setCheckState(Qt.Checked)
    assert p.items[2].equip and P.compute_651(p).rows[2].factor == P.VAT_FACTOR
    # untick a steel line in ว78
    row = next(i for i, it in enumerate(dlg._rows78) if it.code == "1.1.2")
    dlg.t78.item(row, 4).setCheckState(Qt.Unchecked)
    assert not p.items[3].is_steel
    dlg.save_project(quiet=True)
    assert dlg.path and dlg.path.exists()
    pd = V.PriceDialog(p)
    pd.mid.setText("150,000")
    pd.offer.setText("140,000")
    assert pd.down.text() == "10,000.00" and pd.pct_down.text() == "6.66" and pd.pct_left.text() == "93.34"
    pd.accept()
    assert p.mid_price == 150_000 and p.offer == 140_000
    for w in (pd, dlg):
        w.deleteLater()


# -- 2027.4.1: dates, construction order, actual progress, CSV, Arabic digits -----------------------

def test_thai_dates_and_month_labels():
    assert P.thai_date("2026-11-14") == "14 พฤศจิกายน 2569"
    assert P.thai_date("๑๔ พย.๒๕๖๙") == "14 พย.2569"            # free text kept, digits made Arabic
    assert P.month_labels("2026-11-14", 3) == ["พ.ย. 69", "ธ.ค. 69", "ม.ค. 70"]
    assert P.month_labels("", 3) == []


def _house() -> P.Project:
    L = lambda code, name, unit="งาน", qty=1, cost=0.0, **kw: P.Item(  # noqa: E731
        f"{code} {name}", unit, qty, cost=cost, code=code, level=code.count(".") + 1, **kw)
    H = lambda code, name: P.Item(f"{code} {name}", header=True, code=code, level=code.count(".") + 1)  # noqa
    items = [H("1", "งานก่อสร้างอาคาร"), L("1.1", "งานวางผัง สำรวจ ปรับพื้นที่", "ตร.ม.", 100, 5_000),
             H("1.2", "งานฐานราก"), L("1.2.1", "งานขุดดิน", "ลบ.ม.", 50, 20_000),
             L("1.2.2", "คอนกรีตโครงสร้าง", "ลบ.ม.", 10, 40_000),
             H("1.3", "งานเสาและคาน"), L("1.3.1", "คอนกรีตโครงสร้าง", "ลบ.ม.", 20, 120_000),
             H("1.4", "งานหลังคา"), L("1.4.1", "กระเบื้องหลังคา", "ตร.ม.", 200, 80_000),
             H("1.5", "งานผนัง"), L("1.5.1", "ผนังก่ออิฐมอญ", "ตร.ม.", 300, 90_000),
             H("1.6", "งานระบบไฟฟ้า"), L("1.6.1", "เดินสายไฟ", "จุด", 40, 60_000),
             H("1.7", "งานตกแต่ง"), L("1.7.1", "ทาสีภายนอก", "ตร.ม.", 600, 50_000),
             L("1.8", "ประตูหน้าต่าง", "ชุด", 10, 70_000),
             H("2", "งานรั้วและลาน"), L("2.1", "รั้วคอนกรีต", "ม.", 100, 100_000),
             H("3", "งานป้ายชื่อและครุภัณฑ์"), L("3.1", "ป้ายชื่ออาคาร", "ป้าย", 1, 30_000),
             L("3.2", "โต๊ะเก้าอี้", "ชุด", 10, 40_000, equip=True)]
    return P.Project(items=items, factor=1.3, mid_price=0, offer=0)


def test_plan_follows_the_order_of_construction():
    p = _house()
    p.mid_price = P.r2(p.cost_total * 1.3) + P.r2(p.equip_total * P.VAT_FACTOR)
    p.offer = P.r2(p.mid_price * 0.98)
    P.auto_plan(p, 8)

    def first(code):
        it = next(i for i in p.items if i.code == code)
        assert abs(sum(it.plan) - 100) < 0.01
        return next(m for m, v in enumerate(it.plan) if v > 0)
    assert first("1.1") == 0 and first("1.2.1") <= 1
    assert first("1.2.1") <= first("1.3.1") <= first("1.4.1")
    assert first("1.3.1") < first("1.7.1") and first("1.5.1") < first("1.7.1")
    assert first("1.7.1") <= first("1.8")
    assert first("2.1") > first("1.2.1")                         # external works after the start
    for code in ("3.1", "3.2"):                                  # sign and equipment: last month
        it = next(i for i in p.items if i.code == code)
        assert it.plan == [0.0] * 7 + [100.0]
    plan = P.compute_124(p)
    assert not plan.bad_lines and abs(plan.acc_plan[-1] - 100) < 1e-6
    assert all(b >= a for a, b in zip(plan.acc_plan, plan.acc_plan[1:]))


def test_actual_progress_line():
    p = _house()
    p.mid_price, p.offer = 1_000_000, 950_000
    P.auto_plan(p, 4)
    p.actual = [10.0, 20.5]
    plan = P.compute_124(p)
    assert plan.acc_actual[:2] == [10.0, 30.5] and plan.acc_actual[2:] == [None, None]
    assert plan.diff[1] == pytest.approx(30.5 - plan.acc_plan[1])


def test_csv_and_arabic_digits(app, tmp_path):
    import csv

    from readwanicn import procure_report as R
    p = _building_example()
    p.title = "อาคาร ระยะที่ ๓"
    P.auto_plan(p, 4)
    files = R.write_csv("651", p, tmp_path / "w651.csv")
    assert len(files) == 2 and all(f.exists() for f in files)
    rows = list(csv.reader(open(files[0], encoding="utf-8-sig")))
    flat = " ".join(" ".join(r) for r in rows)
    assert "ระยะที่ 3" in flat and "๓" not in flat
    assert any("24800000.00" in c for r in rows for c in r)      # numbers without commas, ready to edit
    for kind, n in (("124", 1), ("78", 3)):
        assert len(R.write_csv(kind, p, tmp_path / f"w{kind}.csv")) == n
    assert "๓" not in R.to_html(R.report_651(p)[0], "Laksaman")


def _road():
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    L = lambda c, n, u, q, cost, **k: P.Item(n, u, q, cost=cost, code=c, level=c.count(".") + 1, **k)  # noqa
    H = lambda c, n: P.Item(n, header=True, code=c, level=c.count(".") + 1)  # noqa
    items = [H("1", "งานทาง"), L("1.1", "งานถางป่าขุดตอ", "ตร.ม.", 2880, 5800), L("1.2", "งานตัดดิน", "ลบ.ม.", 180, 9700),
             L("1.3", "งานพื้นทางหินคลุก", "ลบ.ม.", 406, 550000), L("1.4", "งานลาดแอสฟัลต์ไพรม์โค้ต", "ตร.ม.", 2587, 125000),
             L("1.5", "งานชั้นผิวทางแอสฟัลต์คอนกรีต", "ตร.ม.", 2541, 1120000), L("1.6", "งานตีเส้นจราจร", "ตร.ม.", 142, 43000),
             H("2", "งานสะพาน"), L("2.1", "ค่าตัดและสกัดหัวเสาเข็ม", "ต้น", 10, 3950),
             L("2.2", "งานเสาตอม่อ+คาน+กำแพงกันดิน", "SET", 2, 165000),
             L("2.3", "คานสะพานอัดแรง Plank Girder", "คาน", 8, 229000), L("2.4", "ราวสะพาน คสล.", "เมตร", 16, 38000),
             L("3", "งานป้ายประชาสัมพันธ์โครงการ", "ป้าย", 1, 2620),
             L("4", "ค่าใช้จ่ายพิเศษตามข้อกำหนดฯ", "", 1, 14445, special=True)]
    p = P.Project(items=items, factor=1.2655, work_type="road")
    p.mid_price = P.r2(sum(i.cost for i in items if not i.header and not i.special) * 1.2655) + 14445
    p.offer, p.start = 2_700_000, "2026-11-20"
    return p


def test_plan_has_work_in_every_month_in_road_order():
    p = _road()
    P.auto_plan(p, 8)
    plan = P.compute_124(p)
    assert all(m > 0 for m in plan.money)                        # money in every month of the contract
    assert abs(plan.acc_plan[-1] - 100) < 1e-6 and not plan.bad_lines
    first = {it.code: next(m for m, v in enumerate(it.plan) if v > 0) for it in p.leaves}
    assert first["1.1"] == 0 and first["1.2"] <= first["1.3"] <= first["1.4"] <= first["1.5"] <= first["1.6"]
    assert first["2.1"] <= first["2.2"] <= first["2.3"] <= first["2.4"]
    assert next(i for i in p.leaves if i.code == "3").plan[0] >= 50      # ป้ายประชาสัมพันธ์โครงการ: put up first
    assert all(abs(v - 12.5) < 0.01 for v in next(i for i in p.leaves if i.code == "4").plan)
    k = next(c for w, c, _a, _n in plan.checks if "1 ใน 2" in w)
    assert plan.acc_plan[k] >= 25


def test_651_adjusted_line_grey_and_noted(app):
    from readwanicn import procure_report as R
    p = _road()
    res = P.compute_651(p)
    assert res.adjust_row >= 0
    note = R.adjust_note(res)
    assert "ลำดับที่" in note and "แรเงาสีเทา" in note
    a = R.report_651(p)[0]
    texts = [b.text for b in a.blocks if isinstance(b, R.Para)]
    assert any("ลำดับที่" in t for t in texts)
    rows = [row for b in a.blocks if isinstance(b, R.Table) for row in b.body]
    assert any(any(c.bg == R.GREY and "(*)" in c.text for c in row) for row in rows)


def test_work_plan_and_a4_sheets(app, tmp_path):
    from openpyxl import load_workbook

    from readwanicn import procure_report as R
    p = _road()
    P.auto_plan(p, 8)
    rep = R.report_work(p)[0]
    table = next(b for b in rep.blocks if isinstance(b, R.Table))
    assert len(table.head[0]) == 7 + 8 and len(table.head[1]) == 8
    bars = [c for row in table.body for c in row if c.bg == R.BAR]
    assert bars
    assert R.bar_halves([0, 30, 70, 0]) == [False, False, False, True, True, True, False, False]
    for kind in ("651", "124", "work", "78"):
        f = R.write_sheet(kind, p, tmp_path / f"{kind}.xlsx")[0]
        wb = load_workbook(f)
        for ws in wb.worksheets:
            assert int(ws.page_setup.paperSize) == 9 and ws.sheet_properties.pageSetUpPr.fitToPage
            assert ws.page_setup.fitToWidth == 1
    assert R.write_sheet("651", p, tmp_path / "x.csv")[0].suffix == ".csv"
    assert R.write("work", p, tmp_path / "work.pdf", "Laksaman")[0].exists()


def test_sheets_with_excel_control_characters(app, tmp_path):
    """Names read from an Excel bill can hold \\x0b (Alt+Enter) and other control characters:
    the .xlsx must still be written (they were refused and nothing was saved)."""
    from readwanicn import procure_report as R
    p = _road()
    P.auto_plan(p, 8)
    p.items[1].name = "งานถางป่า\x0bขุดตอ\x01"
    assert P.text("ก\x0bข\x1f") == "ก ข"
    for kind in ("651", "124", "work", "78"):
        f = R.write_sheet(kind, p, tmp_path / f"{kind}.xlsx")[0]
        assert f.exists() and f.stat().st_size > 1000
    R.WRITE_ERRORS.clear()
    files = R.write("651", p, tmp_path / "r651.pdf", "Laksaman")
    assert not R.WRITE_ERRORS and any(str(f).endswith(".xlsx") for f in files)


def test_procure_window_clear_for_a_new_job(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox

    from readwanicn import procure_view as V
    monkeypatch.setattr(V, "store_dir", lambda: tmp_path)
    p = _road()
    d = V.ProcureDialog("Laksaman", lambda *_: None, None, project=p)
    d.settings = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    assert d.t651.rowCount() > 0
    assert d.clear_project(ask=True)
    assert not d.p.items and d.path is None and d.t651.rowCount() == 0
    assert d.settings.value("procure/last") == "" and "ยังไม่ได้รับข้อมูล" in d.src.text()
    assert list(tmp_path.glob("*.rwprice.json"))                 # the old job was saved first
    d.close()


def test_factor_f_kept_as_in_the_boq(tmp_path):
    """The F of the BOQ (a column F / FN on every line) is used exactly — not worked back
    from the ราคากลาง entered (1.3432 stayed 1.3432, not 1.3400)."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["ลำดับ", "รายการ", "หน่วย", "จำนวน", "ราคาต่อหน่วย", "ราคาทุน", "FN", "ราคาต่อหน่วย × FN", "ราคากลาง"])
    ws.append([1, "งานถางป่าขุดตอ", "ตร.ม.", 6900, 1.95, 13455, 1.3432, 2.61, 13473.37])
    ws.append([2, "งานตัดดิน", "ลบ.ม.", 1800, 51.96, 93528, 1.3432, 69.79, 125626.80])
    f = tmp_path / "boq.xlsx"
    wb.save(f)
    p = P.read_bill(f)
    assert p.factor == 1.3432 and all(it.factor == 1.3432 for it in p.leaves)
    p.mid_price, p.offer = 140_000.0, 135_000.0                # a rounded ราคากลาง typed in
    res = P.compute_651(p)
    assert res.factor == 1.3432 and all(r.factor == 1.3432 for r in res.rows if not r.item.header)


def test_w78_steel_only_with_a_weight():
    """ภาคผนวก 2 lists steel whose weight is known; reinforced-concrete pipes are a material,
    and a steel-named line without a weight goes to ภาคผนวก 1."""
    L = lambda n, u, q, c: P.Item(n, u, q, cost=c, code="", level=1)  # noqa: E731
    items = [L("งานท่อกลมคอนกรีตเสริมเหล็ก (R.C.PIPE CULVERTS) ขนาด 0.40 ม.", "ม.", 24, 48000),
             L("เหล็กข้ออ้อย DB 12 มม. (SD40)", "กก.", 1000, 26000),
             L("ราวเหล็กกันตก", "ม.", 20, 30000)]
    p = P.Project(items=items, factor=1.3, mid_price=135_200, offer=130_000, days=120)
    w = P.compute_78(p)
    mats = [i.name for i, _a, _d in w.materials]
    steel = [i.name for i, _t, _d in w.steel]
    assert any("ท่อกลม" in n for n in mats) and not any("ท่อกลม" in n for n in steel)
    assert steel == ["เหล็กข้ออ้อย DB 12 มม. (SD40)"] and all(t is not None for _i, t, _d in w.steel)
    assert "ราวเหล็กกันตก" in mats and [i.name for i in w.missing_weight] == ["ราวเหล็กกันตก"]


def test_a_road_bill_with_two_factors_and_a_code_column(tmp_path):
    """แบบสรุปราคากลางงานทาง: ลำดับที่ตามสัญญา + ลำดับที่ 1.1.1 in two columns, FN per part (ทาง 1.3432 ·
    ท่อเหลี่ยม 1.252), the e-GP heading in one cell — the ราคากลาง is the bill's own."""
    import csv
    rows = [["", "", "แบบสรุปราคากลางงานก่อสร้างทาง  สะพาน และท่อเหลี่ยม"],
            ["", "", "โครงการ/งานก่อสร้าง   ประกวดราคาจ้างก่อสร้างโครงการถนนสาย ก ด้วยวิธี e-bidding / "
                     "โครงการถนนสาย ก     หน่วยงานเจ้าของโครงการ/งานก่อสร้าง   อบต.ตัวอย่าง / อบต.ตัวอย่าง"],
            ["ลำดับที่ตามสัญญา", "ลำดับที่", "รายการ", "หน่วย", "จำนวน", "ราคาต่อหน่วย", "ราคาทุน", "FN",
             "ราคาต่อหน่วย × FN", "ราคากลาง"],
            ["", "1", "งานถนน", "", "", "", "", "", "", ""],
            ["", "1.1", "งานดิน", "", "", "", "", "", "", ""],
            ["1", "1.1.1", "งานตัดดิน", "ลบ.ม.", "1800", "51.96", "93528", "1.3432", "69.79", "125626.80"],
            ["", "2", "งานท่อลอดเหลี่ยม", "", "", "", "", "", "", ""],
            ["2", "2.1", "คอนกรีตโครงสร้าง", "ลบ.ม.", "27.32", "3178.22", "86828.97", "1.252", "3979.13",
             "108709.87"],
            ["", "", "", "", "", "", "", "", "TOTAL", "234336.67"]]
    path = tmp_path / "road.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)
    p = P.read_bill(path)
    assert p.title == "โครงการถนนสาย ก" and p.agency == "อบต.ตัวอย่าง" and p.work_type == "road"
    assert [(i.code, i.level, i.no) for i in p.items] == [("1", 1, ""), ("1.1", 2, ""), ("1.1.1", 3, "1"),
                                                          ("2", 1, ""), ("2.1", 2, "2")]
    assert p.mid_price == 234336.67 == P.bill_mid(p)              # not ค่างานต้นทุนรวม × 1.3432
    assert P.factor_text(p) == "1.3432 / 1.2520" and p.rounding == "down"   # 93,528 × 1.3432 = 125,626.8096 → .80
    p.offer = 230000
    res = P.compute_651(p)
    assert res.reduced_total == 230000 and all(abs(r.adjusted) < 0.0001 * 230000 for r in res.rows)
    sub = P.subtotals(res.rows, "mid")
    assert [round(sub[i], 2) for i, r in enumerate(res.rows) if r.item.header] == [125626.8, 125626.8, 108709.87]
    names = [g[0] for g in res.groups]
    assert names[:2] == ["งานก่อสร้าง (Factor F 1.3432)", "งานก่อสร้าง (Factor F 1.2520)"]
    p.items[2].mid = 125626.90                                   # the file's column says otherwise: tell the user
    assert any("ลำดับ 1 125,626.80 ≠ 125,626.90" in w for w in P.compute_651(p).warnings)
    old = P.Project(title="/งานก่อสร้าง ประกวดราคาจ้าง X / โครงการ X หน่วยงานเจ้าของโครงการ/งานก่อสร้าง ก / ก")
    again = P.Project.from_dict(old.to_dict())
    assert again.title == "โครงการ X" and again.agency == "ก"


def test_a_heading_adds_only_its_own_numbers():
    """2.2 → 2.2.1 → 2.2.1.1, then 2.3 … are lines of 2, not of 2.2 (level of the code, not the next heading)."""
    items = [P.Item("งานท่อ", header=True, code="2", level=1),
             P.Item("งานพื้นทาง", header=True, code="2.2", level=2),
             P.Item("วัสดุรองพื้น", header=True, code="2.2.1", level=3),
             P.Item("ทรายหยาบ", unit="ลบ.ม.", qty=1, cost=100, code="2.2.1.1", level=4),
             P.Item("คอนกรีตหยาบ", unit="ลบ.ม.", qty=1, cost=200, code="2.3", level=2),
             P.Item("เหล็กเสริม", unit="กก.", qty=1, cost=300, code="2.4", level=2)]
    p = P.Project(items=items, factor=1.0, mid_price=600, offer=600)
    res = P.compute_651(p)
    assert P.subtotals(res.rows, "cost") == {0: 600, 1: 100, 2: 100}


def test_rebar_by_the_metre_and_a_wrong_unit():
    joint = P.Item(name="รอยต่อเผื่อหด (Contraction Joint - RB 15 มม.)", unit="เมตร", qty=440)
    assert abs(P.kg_per_unit(joint) - 1.387) < 0.001                     # 0.00617 × 15²
    typo = P.Item(name="- เหล็กกลม RB 9 มม. (SR 24)", unit="ลบ.ม.", qty=4.39)
    assert P.kg_per_unit(typo) is None and P.wrong_steel_unit(typo)
    assert not P.wrong_steel_unit(P.Item(name="เหล็กกลม RB 9 มม.", unit="กก.", qty=1))


def test_651_of_26_september_2568_examples():
    """The building and road examples of ว651 (26 ก.ย. 2568): ร้อยละตัดเศษ 2 ตำแหน่ง, every line × (1 − ร้อยละ/100)
    cut to satang, the largest line takes the rest, ราคาต่อหน่วยตัดเศษ, ค่าใช้จ่ายพิเศษไม่ปรับลด."""
    L = [("ถางป่า", "ตร.ม.", 1000, 1970.00, 2428.87, 2.42), ("ทรายรอง", "ลบ.ม.", 150, 53868.00, 66415.48, 442.76),
         ("ผิวคอนกรีต", "ลบ.ม.", 3014.60, 1089295.56, 1343017.65, 445.50),
         ("รอยต่อตามยาว", "เมตร", 500, 44580.00, 54964.03, 109.92),
         ("GUARD RAIL", "เมตร", 48, 62400.00, 76934.84, 1602.80), ("Rumble Strips", "แห่ง", 4, 13524.00, 16674.14, 4168.53)]
    items = [P.Item(name=n, unit=u, qty=q, cost=c, no=str(i + 1), code=str(i + 1), level=1)
             for i, (n, u, q, c, _r, _u) in enumerate(L)]
    items.append(P.Item(name="ค่าธรรมเนียม", unit="แห่ง", qty=1, cost=500000, special=True, no="7", code="7", level=1))
    p = P.Project(items=items, factor=1.3607, offer=2_200_000 - 2_376_181.32 + 1_772_342.86 + 500_000, work_type="road")
    p.mid_price = P.bill_mid(p)
    res = P.compute_651(p)
    assert res.red.ratio == 1 - res.red.pct_shown / 100 and res.reduced_total == P.r2(p.offer)
    for (_n, _u, q, _c, want, unit), r in zip(L, res.rows):
        if r is not res.rows[res.adjust_row]:
            assert r.reduced == P.round_down(r.mid * res.red.ratio) and r.unit_price == P.round_down(r.reduced / q)
    assert res.rows[-1].reduced == 500000.0
    # the building example's numbers exactly
    r = P.reduction(25_181_816.0, 24_800_000.0, 1_000_000.0)
    assert r.pct_shown == 1.57 and r.ratio == 0.9843
    assert P.round_down(1_007_360 * r.ratio) == 991_544.44 and P.round_down(12_394.30 / 80) == 154.92
    assert P.round_down(2_140_000 * r.ratio) == 2_106_402.00


def test_651_summary_table_caption_names_the_agency():
    """ว651 example: «ตาราง : สรุปราคากลางโครงการงานก่อสร้าง ...ทาง กรมกอไก่...» — the agency follows the kind of work."""
    from readwanicn import procure_report as R
    items = [P.Item(name="งานดิน", unit="ลบ.ม.", qty=10, cost=1000, no="1", code="1", level=1)]
    p = P.Project(items=items, factor=1.3, offer=1200, work_type="road", agency="องค์การบริหารส่วนตำบลไม้ขาว")
    p.mid_price = P.bill_mid(p)
    texts = [b.text for b in R.report_651(p)[0].blocks if isinstance(b, R.Para)]
    assert "ตาราง : สรุปราคากลางโครงการงานก่อสร้างทาง สะพาน และท่อเหลี่ยม องค์การบริหารส่วนตำบลไม้ขาว" in texts
    p.agency = ""
    texts = [b.text for b in R.report_651(p)[0].blocks if isinstance(b, R.Para)]
    assert "ตาราง : สรุปราคากลางโครงการงานก่อสร้างทาง สะพาน และท่อเหลี่ยม" in texts


def test_hide_the_contract_day_when_printing():
    """«ปิดวันที่ตอนพิมพ์»: the signing day may move, so ว651 สิ่งที่ส่งมาด้วย 2 prints «ลงวันที่ ........ มกราคม 2570»
    — month and year kept, the day left to be written; the setting is saved with the project."""
    from readwanicn import procure_report as R
    items = [P.Item(name="งานดิน", unit="ลบ.ม.", qty=10, cost=1000, no="1", code="1", level=1)]
    p = P.Project(items=items, factor=1.3, offer=1200, work_type="road", contract_no="5/2570", contract_date="2027-01-08")
    p.mid_price = P.bill_mid(p)
    assert P.contract_date_text(p) == "8 มกราคม 2570"
    p.hide_day = True
    assert P.contract_date_text(p) == "........ มกราคม 2570"
    texts = [b.text for b in R.report_651(p)[1].blocks if isinstance(b, R.Para)]
    assert any("ลงวันที่ ........ มกราคม 2570" in t for t in texts)
    assert P.Project.from_dict(p.to_dict()).hide_day is True
    p.contract_date = ""
    assert P.contract_date_text(p) == "................"


def test_southern_provinces_for_road_work_too():
    """A road job in ปัตตานี (owner's bill: ราคากลาง 662,801.92, «บวกเพิ่ม 5% ของราคากลาง (เฉพาะ 3 จังหวัดชายแดนภาคใต้)»
    = 695,942.02): every kind of work can be in the 3 southern provinces — each line's ราคากลาง × 1.05 before ว651
    reduces it, and the bill's own 5 % line turns it on."""
    from readwanicn import procure_report as R
    items = [P.Item(name="งานดินถมคันทาง", unit="ลบ.ม.", qty=50.4, cost=20760.26, no="1", code="1.2", level=2),
             P.Item(name="ผิวทางคอนกรีต", unit="ตร.ม.", qty=336, cost=465735.57, no="2", code="1.4", level=2)]
    p = P.Project(items=items, factor=1.3624, offer=600000, work_type="road")
    p.mid_price = P.bill_mid(p)
    assert p.uplift == 1.0
    p.south = True
    assert p.is_south and p.uplift == 1.05
    res = P.compute_651(p)
    assert res.mid_up_total == P.r2(P.r2(p.mid_price) * 1.05) and res.groups[0][4] == res.mid_up_total
    assert res.reduced_total == 600000.0
    assert all(abs(r.mid_up - r.mid * 1.05) < 1e-6 for r in res.rows)
    texts = [b.text for b in R.report_651(p)[0].blocks if isinstance(b, R.Para)]
    assert P.SOUTH_NOTE in texts
    assert P.is_south_bill([["รวมค่าวัสดุและค่าแรงงาน"], ["บวกเพิ่ม 5% ของราคากลาง (เฉพาะ 3 จังหวัดชายแดนภาคใต้)"]])
    assert not P.is_south_bill([["ถนนลาดยาง จังหวัดภูเก็ต"]])
    assert P.Project.from_dict(p.to_dict()).is_south


def test_egp_pdf_pieces():
    """A ราคากลาง PDF from e-GP (JasperReports, landscape printed on a turned page): the heading «รายการงานก่อสร้าง»,
    a code alone on its line starts a heading, «label   value» title lines, «หน่วยงาน/หน่วยงาน» once, and the
    project name without «ประกวดราคาจ้างก่อสร้าง … ด้วยวิธีประกวดราคาอิเล็กทรอนิกส์ (e-bidding)»."""
    rows = [["ลำดับที่", "รายการงานก่อสร้าง", "หน่วย", "จำนวน", "ราคาต่อหน่วย", "ราคาทุน", "FN", "ราคาต่อหน่วย", "ราคากลาง"]]
    assert P._find_header(rows) == 0
    joined = P._join_wrapped([["3", "1.2.2.1.1 งานรองพื้นทาง (SOIL", "ลบ.ม.", "2,490.000"], ["", "AGGREGATE SUBBASE)", "", ""],
                              ["", "1.2.2.2", "", ""], ["", "งานวัสดุรองใต้ผิวทางคอนกรีต", "", ""]])
    assert [r[1] for r in joined] == ["1.2.2.1.1 งานรองพื้นทาง (SOIL AGGREGATE SUBBASE)", "1.2.2.2 งานวัสดุรองใต้ผิวทางคอนกรีต"]
    words = [(20, 50, 120, 60, "ชื่อโครงการ/งานก่อสร้าง"), (150, 50, 400, 60, "ประกวดราคาจ้างก่อสร้างโครงการก่อสร้างถนน"),
             (150, 66, 300, 76, "ยาว 2,490 เมตร"), (20, 100, 160, 110, "หน่วยงานเจ้าของโครงการ/งานก่อสร้าง"),
             (190, 100, 400, 110, "อบต.กวางโจน/อบต.กวางโจน")]
    lines = P._head_lines(words)
    assert lines[0] == ["ชื่อโครงการ/งานก่อสร้าง", "ประกวดราคาจ้างก่อสร้างโครงการก่อสร้างถนน ยาว 2,490 เมตร"]
    assert P._one_of("อบต.กวางโจน/อบต.กวางโจน") == "อบต.กวางโจน"
    assert P.egp_title("ประกวดราคาจ้างก่อสร้างโครงการก่อสร้างถนน คสล. หมู่ที่ 15 ด้วยวิธีประกวดราคาอิเล็กทรอนิกส์ (e-bidding)") \
        == "โครงการก่อสร้างถนน คสล. หมู่ที่ 15"
    assert P.egp_title("โครงการก่อสร้างถนนลาดยาง") == "โครงการก่อสร้างถนนลาดยาง"


def test_summary_sheet_with_unit_mid_and_total_mid_columns():
    """«แบบสรุปผลการกำหนดราคากลาง» (ปริมาณ | ราคา/หน่วย | ราคาทุน | Factor F | ราคากลางต่อหน่วย | รวมราคากลาง): the money is
    «รวม ราคากลาง», lines priced with no quantity («-») are not in the job, the sheet's unrounded figures add up as
    they are (629,086.51), and headings left with no line under them go."""
    rows = [["โครงการงานก่อสร้าง", "", "เสริมผิวแอสฟัลท์ติกคอนกรีต"],
            ["หน่วยงานเจ้าของโครงการงานก่อสร้าง", "", "องค์การบริหารส่วนตำบลกวางโจน"],
            ["ที่", "รายการ", "หน่วย", "ปริมาณ", "ราคา / หน่วย", "ราคาทุน", "Factor F", "ราคากลาง", "รวม"],
            ["", "", "", "งาน", "Unit Cost", "", "หรือ VAT", "ต่อหน่วย", "ราคากลาง"],
            ["", "1.งานดิน (EARTHWORK)"],
            [1.1, "งานถางป่าและขุดตอ (CLEARING AND GRUBBING)", "ตร.ม.", None, None, 0, None, 0, 0],
            ["", "(1) งานถางป่าและขุดตอขนาดกลาง", "ตร.ม.", 0, 3.99, 0, 1.3624, 5.435976, 0],
            ["", "2. งานผิวทาง (SURFACE COURSES)"],
            [2.1, "ผิวทางแอสฟัลต์ติกคอนกรีต (ASPHALT CONCRETE)"],
            ["", "(1) Tack Coat", "ตร.ม.", 1292, 19.353516, 25004.742672, 1.3624, 26.367230, 34066.4614163328],
            ["", "(3) Asphaltic Concrete (หนา 4 cm.)", "ตร.ม.", 1292, 321.362, 415199.9137444765, 1.3624, 437.8238,
             565668.3624854748],
            ["", "(1) เส้นจราจรชนิด THERMOPLASTIC", "ตร.ม.", 74.29, 290, 21544.1, 1.3624, 395.096, 29351.681839999997],
            ["", "TOTAL", "", "", "", "", "", "", 629086.5057418076]]
    items = P.parse_rows(rows)
    names = [it.name for it in items]
    assert "(1) งานถางป่าและขุดตอขนาดกลาง" not in names
    leaves = [it for it in items if not it.header]
    assert len(leaves) == 3 and leaves[0].mid == 34066.4614163328
    p = P.Project(items=P.drop_empty_heads(items), factor=1.3624)
    p.rounding = P.guess_rounding(p.items)
    assert p.rounding == "" and P.r2(P.bill_mid(p)) == 629086.51
    assert not any(it.header and "EARTHWORK" in it.name for it in p.items)


def test_road_paving_stage_in_order():
    """แผนการทำงานงานถนน คสล.: ทรายรองใต้ผิวก่อนเทผิว, รอยต่อทำพร้อมผิวคอนกรีต (เดือนเดียวกัน), ไหล่ทางหลังผิวทาง."""
    L = [("1.1 งานดินถมคันทาง", "ลบ.ม.", 8964, 1349978.4), ("1.2 งานรองพื้นทางวัสดุมวลรวม", "ลบ.ม.", 2490, 455271.6),
         ("1.3 งานทรายรองใต้ผิวทางคอนกรีต (SAND CUSHION UNDER CONCRETE PAVEMENT)", "ลบ.ม.", 622.5, 616997.1),
         ("1.4 งานไหล่ทางวัสดุมวลรวม (SOIL AGGREGATE SHOULDER)", "ลบ.ม.", 498, 105167.64),
         ("1.5 ผิวทางปอร์ตแลนด์ซีเมนต์คอนกรีต (PORTLAND CEMENT CONCRETE PAVEMENT)", "ตร.ม.", 12450, 4609239.0),
         ("1.6 รอยต่อเผื่อหดตามขวาง (CONTRACTION JOINT)", "เมตร", 1120, 154929.6)]
    items = [P.Item(name=n, unit=u, qty=q, cost=c, no=str(i + 1), code=n.split()[0], level=2)
             for i, (n, u, q, c) in enumerate(L)]
    p = P.Project(items=items, factor=1.3352, offer=5_000_000, work_type="road")
    p.mid_price = P.bill_mid(p)
    P.auto_plan(p, 6)
    first = lambda it: next(k for k, x in enumerate(it.plan) if x > 0)          # noqa: E731
    last = lambda it: max(k for k, x in enumerate(it.plan) if x > 0)            # noqa: E731
    sand, shoulder, slab, joint = items[2], items[3], items[4], items[5]
    assert first(sand) <= first(slab) and last(sand) <= first(slab)
    assert joint.plan == slab.plan
    assert first(shoulder) >= last(slab) - 1 and last(shoulder) >= last(slab)


def test_concrete_road_joints_are_steel_by_the_metre():
    """รอยต่อเผื่อขยาย/เผื่อหด/ตามยาว ของผิวคอนกรีต (หน่วย เมตร) เป็นเหล็กในภาคผนวก 2: น้ำหนักจากเหล็กเดือย/เหล็กยึด
    ตามแบบมาตรฐาน (RB 19 ยาว 0.50 @ 0.30 = 3.710 กก./ม.) — กรอก กก./หน่วย เองได้."""
    e = P.Item(name="1.2.3.1.2 รอยต่อเผื่อขยายตามขวาง (EXPANSION JOINT)", unit="เมตร", qty=120, cost=26403.6, no="7")
    c = P.Item(name="1.2.3.1.3 รอยต่อเผื่อหดตามขวาง (CONTRACTION JOINT)", unit="เมตร", qty=1120, cost=154929.6, no="8")
    t = P.Item(name="รอยต่อตามยาว (LONGITUDINAL JOINT)", unit="เมตร", qty=500, cost=44580, no="9")
    br = P.Item(name="รอยต่อสะพาน (EXPANSION JOINT)", unit="เมตร", qty=10, cost=5000, no="10")
    assert e.is_steel and c.is_steel and t.is_steel and not br.is_steel
    assert round(P.kg_per_unit(e), 3) == 3.710 and round(P.kg_per_unit(t), 3) == round(0.888 * 0.5 / 0.75, 3)
    p = P.Project(items=[e, c, t, br], factor=1.3352, offer=200000, work_type="road")
    p.mid_price = P.bill_mid(p)
    w = P.compute_78(p)
    assert round(w.steel_t, 4) == round((120 + 1120) * P.kg_per_unit(e) / 1000 + 500 * P.kg_per_unit(t) / 1000, 4)
    c.kg_per_unit = 2.0
    assert P.kg_per_unit(c) == 2.0


def test_irrigation_summary_cost_per_unit_is_not_the_cost():
    """แบบสรุปราคากลางงานก่อสร้างชลประทาน: «ค่างานต้นทุนต่อหน่วย (บาท)» ก่อน «ค่างานต้นทุน (บาท)» และ «ราคากลางต่อหน่วย» ก่อน
    «ราคากลาง» — the money columns are the second of each pair (เดิมอ่านได้ 19,777.70 แทน 3,589,737.58); the repeated
    «ช่องที่ 1 | ช่องที่ 2 …» row is not a line; one run of numbers over headings and lines → lines 1, 2, 3 …"""
    rows = [["", "แบบสรุปราคากลางงานก่อสร้างชลประทาน"],
            ["", "ช่องที่ 1", "ช่องที่ 2", "ช่องที่ 3", "ช่องที่ 4", "ช่องที่ 5", "ช่องที่ 6", "ค่า", "ช่องที่ 7"],
            ["", "ลำดับ", "รายการ", "ปริมาณ", "หน่วย", "ค่างานต้นทุน", "ค่างานต้นทุน", "Factor F", "ราคากลาง", "", "หมายเหตุ"],
            ["", "ที่", "", "", "", "ต่อหน่วย (บาท)", "(บาท)", "", "ราคากลางต่อหน่วย", "ราคากลาง", ""],
            ["", 1, "งานดินขุด"],
            ["", 2, "งานดินขุดด้วยเครื่องจักร", 1365, "ลบ.ม.", 35.63, 48634.95, 1.3562, 48.32, 65958.71],
            ["", 3, "งาน GABION"],
            ["", 4, "กล่องลวด PVC Gabion Box 2 x 1 x 1 ม.", 700, "ลบ.ม.", 1853.17, 1297219.0, 1.3562, 2513.26, 1759288.4],
            ["", "ช่องที่ 1", "ช่องที่ 2", "ช่องที่ 3"]]
    items = P.parse_rows(rows)
    leaves = [it for it in items if not it.header]
    assert [it.cost for it in leaves] == [48634.95, 1297219.0] and [it.mid for it in leaves] == [65958.71, 1759288.4]
    assert not any("ช่องที่" in it.name for it in items)


def test_angle_and_galvanised_pipe_weights_from_their_size():
    """ว78: เหล็กฉาก 75x75x6 มม. ยาว 6 ม. = 6.85 กก./ม. × 6 (ตาราง มอก. 1227) · ท่อเหล็กอาบสังกะสี 3 นิ้ว = 8.37 กก./ม. × 6 ม./ท่อน."""
    a = P.Item(name="เหล็กฉาก 3 นิ้ว (75x75 มม.) หนา 6 มม.มอก.ยาว 6 ม.", unit="ท่อน", qty=18)
    g = P.Item(name="ท่อเหล็กกลมอาบสังกะสี ขนาด ศก. 3 นิ้ว", unit="ท่อน", qty=1)
    odd = P.Item(name="เหล็กฉาก 80x80 มม. หนา 8 มม.", unit="ม.", qty=1)
    assert a.is_steel and round(P.kg_per_unit(a), 2) == 41.10
    assert round(P.kg_per_unit(g), 2) == 50.22
    assert round(P.kg_per_unit(odd), 3) == round((80 + 80 - 8) * 8 * 7850 / 1e6, 3)
