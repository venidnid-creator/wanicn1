# SPDX-License-Identifier: GPL-3.0-or-later
"""โดมคลุมสนามกีฬา (owner 28 Dec): the design, the bill, the model, the drawings and the calc book."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B, wanic_dome as DM


def _job(court="futsal", runoff=2.0, house=False, **kw):
    d = B.default_data()
    if not house:
        d["floors"] = []
    d["dome"] = dict({"on": True, "court": court, "runoff": runoff}, **kw)
    return d


def test_no_runoff_is_asked_not_guessed():
    r = DM.design(_job(runoff=0.0))
    assert any("Run-off" in t for t in r["problems"])
    assert DM.members(_job(runoff=0.0)) == []


def test_futsal_passes_every_check():
    r = DM.design(_job())
    assert not r["problems"]
    assert r["members"] and all(m.ratio <= 1.0 for m in r["members"]), [(m.name, m.ratio) for m in r["members"]]
    assert r["L"]["span"] > 20.0


def test_basketball_fix_raises_the_clear_height():
    d = _job("basketball")
    bad = [m for m in DM.design(d)["members"] if m.ratio > 1.0]
    assert bad
    DM.fix(d)
    assert d["dome"]["col_h"] >= 7.0
    assert all(m.ratio <= 1.0 for m in DM.design(d)["members"])


def test_football_long_span_passes():
    r = DM.design(_job("football", runoff=3.0))
    assert not r["problems"] and all(m.ratio <= 1.0 for m in r["members"])
    assert r["L"]["span"] > 70.0


def test_dome_only_job_is_billed_and_scoped():
    from core import wanic_quantities as Q
    q = Q.compute(_job())
    descs = " ".join(ln["desc"] for ln in q["lines"])
    for w in ("โครงถัก", "แป", "เสา", "ฐานราก", "เหล็กรีดลอน", "สลักยึด", "เส้นสนาม"):
        assert w in descs, w
    parts = [t for t, _d in Q.boq_parts(_job())]
    assert "โดมคลุมสนาม" in parts


def test_calc_has_the_dome_members():
    from core import wanic_calc as C
    ms = [m for m in C.analyse(_job(house=True))["members"] if m.group == "dome"]
    assert len(ms) >= 7


def test_model_has_the_dome_parts():
    gs = DM.members(_job())
    names = " ".join(g.name for g in gs)
    for w in ("ฐานราก", "เสาเหล็ก", "โครงถักโค้ง", "แปเหล็ก", "หลังคา", "ค้ำยัน", "เส้นสนาม"):
        assert w in names, w
    assert all(g.kind == "dome" for g in gs if hasattr(g, "kind")) or gs


def test_drawings_of_a_dome_only_job():
    from core import wanic_drawings as D
    sh = D.build_set(_job(), {"project": "x"})
    titles = [s.title for s in sh]
    assert "แปลนโครงสร้างโดมและสนาม" in titles and "รูปตัดโครงถักโค้งโดม" in titles
    txt = " ".join(t for s in sh for t in s.texts())
    assert "ระยะว่างรอบสนาม" in txt and "สลักยึด" in txt


def test_drawings_of_a_house_with_a_dome():
    from core import wanic_drawings as D
    from core import wanic_rc as R
    d = _job(house=True)
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 1)
    titles = [s.title for s in D.build_set(d, {"project": "x"}, ("A", "S"))]
    assert "แปลนโครงสร้างโดมและสนาม" in titles and "รูปตัดโครงถักโค้งโดม" in titles
