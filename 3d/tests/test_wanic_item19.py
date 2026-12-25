"""ข้อ 18–19: ตรวจทาน BOQ ตามหลักเกณฑ์กรมบัญชีกลาง เทียบโมเดล · ราคาเสาเข็มในคุณสมบัติชิ้นส่วน."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core import wanic_boq_review as RV  # noqa: E402
from core import wanic_std2569 as S  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _ln(desc, net, waste, unit="กก.", ref="หลักเกณฑ์", group="rebar"):
    return {"desc": desc, "net": net, "waste": waste, "qty": S.q2(net * (1 + waste / 100.0)), "unit": unit,
            "ref": ref, "basis": "x", "group": group}


def test_rules_catch_wrong_waste_and_tie_wire():
    lines = [_ln("เหล็กเสริม DB12", 1000.0, 9.0), _ln("เหล็กเสริม RB6", 100.0, 7.0),
             _ln("ลวดผูกเหล็ก", 10.0, 0.0)]
    rows = RV.check_lines(lines)
    bad = [r for r in rows if not r[0]]
    assert any("RB6" in r[0 + 1] or "RB6" in r[2] for r in bad)            # RB6 is 5 %, not 7 %
    assert any(r[1] == "ลวดผูกเหล็ก" for r in bad)                          # 10 kg ≠ 1,197 kg × 30/1,000


def test_rules_pass_a_correct_bill():
    lines = [_ln("เหล็กเสริม DB12", 1000.0, 9.0), _ln("เหล็กเสริม RB6", 100.0, 5.0)]
    kg = sum(ln["qty"] for ln in lines)
    lines.append(_ln("ลวดผูกเหล็ก", S.q2(kg * 30 / 1000.0), 0.0))
    lines.append(_ln("งานขุดดินฐานราก", 10.0, 30.0, "ลบ.ม.", "หลักเกณฑ์ 4.1 ข้อ 1 (ลึก ≤ 2 ม. เผื่อ 30%)", "earth"))
    rev = RV.review({"lines": lines})
    assert rev["issues"] == 0, rev["rows"]
    assert "ผ่านทุกข้อ" in RV.html(rev)
    d = RV.store({}, rev)
    assert d["boq_review"]["lines"] == 4


def test_quantity_must_be_net_times_waste():
    ln = _ln("งานขุดดินฐานราก", 10.0, 30.0, "ลบ.ม.")
    ln["qty"] = 12.0
    assert any("≠ สุทธิ" in r[2] for r in RV.check_lines([ln]))


def test_sample_house_bill_agrees_with_rules_and_model(app):
    from core import wanic_building as B
    from core import wanic_house_gallery as HG
    from core import wanic_quantities as Q
    d = HG.house_data(carport=True)
    groups = B.build(d)[0]                # the model first: the bill takes the pipes it measured (25 Dec)
    res = Q.compute(d)
    rev = RV.review(res, groups)
    bad = [r for r in rev["rows"] if not r[0] and r[1] != "ราคา"]
    assert not bad, bad
    names = {r[1] for r in rev["rows"]}
    assert {"คอนกรีตฐานราก", "คอนกรีตเสา", "คอนกรีตคาน", "คอนกรีตบันได"} <= names   # front steps measured too


def test_carport_bars_have_their_tie_wire(app):
    """30 กก./ตัน of every bar [G p.66] — the separate car port's bars too (found by the review)."""
    from core import wanic_house_gallery as HG
    from core import wanic_quantities as Q
    res = Q.compute(HG.house_data("WANICNSURVEY-GABLE-1-095"))
    assert any(ln["desc"].startswith("โรงจอดรถ") and ln["desc"].endswith(": ลวดผูกเหล็ก") for ln in res["lines"])
    wire = [r for r in RV.check_lines(res["lines"]) if r[1] == "ลวดผูกเหล็ก"]
    assert wire and wire[0][0], wire


def test_pile_part_has_its_price_row(app):
    from core import wanic_building as B
    from core import wanic_house_gallery as HG
    from core import wanic_partprice as PP
    from core import wanic_quantities as Q
    d = HG.house_data(carport=True)
    d.setdefault("library", {})
    d["library"]["F1"] = {**(d["library"].get("F1") or {}), "piles": 2}
    d["piles"] = {"types": {}}
    keys = {ln["mat_key"] for ln in Q.compute(d)["lines"] if ln.get("mat_key")}

    def walk(g):
        yield g
        for k in getattr(g, "children", None) or []:
            yield from walk(k)
    pile = next(g for top in B.build(d)[0] for g in walk(top)
                if (((g.ext or {}).get(B.EXT_KEY)) or {}).get("kind") == "pile")
    key = dict(pile.ext[B.EXT_KEY]["info"])["รายการราคา"]
    assert key in keys                                           # the same key as its BOQ line
    rows = dict(PP.price_rows(pile, PP.unit_rates(d)))
    assert rows["ปริมาณ"] == "1.000 ต้น" and rows["ราคาวัสดุ/หน่วย"].startswith("ยังไม่มีราคา")
    d.setdefault("prices", {})[key] = 1500.0
    rows = dict(PP.price_rows(pile, PP.unit_rates(d)))
    assert rows["ราคาวัสดุ/หน่วย"] == "1,500.00 บาท/ต้น"


def test_cutting_list_tie_wire_matches_the_bill():
    from core import wanic_rc as R
    assert R.TIE_WIRE_KG_PER_T == S.TIE_WIRE_PER_TONNE == 30.0
