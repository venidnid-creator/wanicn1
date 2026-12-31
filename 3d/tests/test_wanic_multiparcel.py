"""Owner 31 Dec: «วัดที่ดินจำนวนมากกว่า 1 แปลง ใช้บางหมุดที่ติดต่อกันเป็นหมุดเดียวกัน ให้สร้างรูปแต่ละแปลง และแยกรายงาน
ออกจากกัน» — parcels from one peg table, shared pegs once, one report each."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("WANIC_OFFLINE", "1")             # the street-map tiles: the tests give their own

#   P4 ── P3 ── P6
#   │  A   │  B  │
#   P1 ── P2 ── P5
TABLE = [("P1", 0.0, 0.0), ("P2", 40.0, 0.0), ("P3", 40.0, 30.0), ("P4", 0.0, 30.0), ("P5", 80.0, 0.0),
         ("P6", 80.0, 30.0)]


def test_parcels_share_pegs():
    from core import wanic_parcel as P
    ps = P.parse_parcels([("A", "P1, P2, P3, P4", "0-3-0"), ("B", "P2, P5, P6, P3", ""), ("", "", "")], TABLE)
    assert [p["name"] for p in ps] == ["A", "B"]
    assert ps[0]["rnw"] == (0, 3, 0.0) and ps[1]["rnw"] is None
    assert ps[0]["shared"] == {"P2": ["B"], "P3": ["B"]}
    assert not P.overlaps(ps)
    over = P.parse_parcels([("A", "P1, P2, P3, P4", ""), ("C", "P1, P5, P6, P4", "")], TABLE)
    assert P.overlaps(over) == [("A", "C")]


@pytest.mark.parametrize("rows, msg", [([("A", "P1, P2, P9", "")], "ไม่มีหมุด P9"),
                                       ([("A", "P1, P2", "")], "อย่างน้อย 3"),
                                       ([("A", "P1, P3, P2, P4", "")], "ตัดกันเอง"),
                                       ([("A", "P1, P2, P3", "1-5-0")], "ไร่-งาน-ตร.ว."),
                                       ([("A", "P1, P2, P3", ""), ("A", "P2, P5, P6", "")], "ชื่อแปลงซ้ำ")])
def test_bad_parcels_are_named(rows, msg):
    from core import wanic_parcel as P
    with pytest.raises(ValueError, match=msg):
        P.parse_parcels(rows, TABLE)


def _panel():
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    QApplication.instance() or QApplication([])
    from plugins.wanic_survey import SurveyPanel
    sp = SurveyPanel()
    sp.ld_rai.setValue(0)
    sp.ld_ngan.setValue(3)
    sp.landdoc_trace([(x, y) for _n, x, y in TABLE], [n for n, _x, _y in TABLE])
    for i, (nm, e, n) in enumerate(TABLE):                # the table as measured (the trace rescales)
        sp.ld_tab.item(i, 1).setText(f"{e:.3f}")
        sp.ld_tab.item(i, 2).setText(f"{n:.3f}")
    for r, row in enumerate([("A", "P1, P2, P3, P4", "0-3-0"), ("B", "P2, P5, P6, P3", "0-3-0")]):
        for c, t in enumerate(row):
            sp.ld_multi.setItem(r, c, QTableWidgetItem(t))
    return sp


def test_the_model_has_every_parcel_and_each_shared_peg_named_once():
    sp = _panel()
    gs, labels = sp.landdoc_make_many()
    assert {g.ext["wanic_landdoc"]["parcel"] for g in gs} == {"A", "B"}
    texts = [t for *_xyz, t in labels]
    assert texts.count("P2") == 1 and texts.count("P3") == 1
    assert "▣ A" in texts and "▣ B" in texts
    assert "หมุดร่วม P2 (ร่วมกับ B)" in sp.ld_out.toPlainText() or "P2 (ร่วมกับ B)" in sp.ld_out.toPlainText()


def test_one_report_per_parcel_tied_through_the_whole_table(tmp_path):
    sp = _panel()
    sp.pa_k1.setText("P5, 430000.000, 875000.000")       # the known peg is only in parcel B
    out = sp.landdoc_report_many(str(tmp_path))
    assert [a for a, _p, _n in out] == ["A", "B"]
    for _a, p, n in out:
        assert os.path.getsize(p) > 5000 and n >= 9        # tied: the map and latitude pages are there
    assert getattr(sp, "_ld_only") is None and len(sp.landdoc_pegs()) == 6
    ps = sp.landdoc_parcels()
    assert abs(ps[0]["pegs"][0][1] - 429920.0) < 1e-6      # A's P1 = 80 m west of P5
