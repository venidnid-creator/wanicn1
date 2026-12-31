"""Owner 31 Dec: «กรณีโรงจอดรถ … เพิ่มเสา 1 ต้น ก็จะไม่เข้าข่ายวิศวกรรมควบคุมแล้ว» — a car port side of 5 m or more
gets a column on the house's wall line, so every span is under 5 m (กฎกระทรวงกำหนดวิศวกรรมควบคุม พ.ศ. 2550 ข้อ (๑));
review 31 Dec: the torsion fix grows one mark per edge line until it passes."""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("WANIC_OFFLINE", "1")


def _data(split=True):
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ระเบียง", x=0, y=0, w=3.0, d=1.5),
                               dict(name="ห้องนั่งเล่น", x=0, y=1.5, w=3.0, d=3.5),
                               dict(name="ห้องนอนใหญ่", x=3.0, y=0, w=2.8, d=3.0),
                               dict(name="ห้องน้ำ", x=3.0, y=3.0, w=2.8, d=2.0),
                               dict(name="ครัว", x=0, y=5.0, w=3.0, d=1.0),
                               dict(name="ซักล้าง", x=3.0, y=5.0, w=2.8, d=1.0),
                               dict(name="ที่จอดรถ", x=5.8, y=0, w=3.5, d=6.0)]
    d["settings"]["province"] = "ภูเก็ต"
    d.setdefault("drawing_info", {})["location"] = "จังหวัดภูเก็ต"
    if not split:
        d["settings"]["carport_split"] = False
    return d


def test_the_car_port_gets_a_column_on_the_house_line():
    from core import wanic_building as B
    E = B.elements(_data())
    cols = {(round(c["x"], 2), round(c["y"], 2)) for c in E["columns"]}
    assert (9.3, 3.0) in cols                              # the open side, on the house's wall line y = 3.00
    assert max(math.dist(b["p0"], b["p1"]) for b in E["beams"] if b["p0"][0] > 5.7 and b["p1"][0] > 5.7) < 5.0
    E2 = B.elements(_data(split=False))
    assert (9.3, 3.0) not in {(round(c["x"], 2), round(c["y"], 2)) for c in E2["columns"]}


def test_no_longer_controlled_work():
    from core import wanic_calc_plans as CP
    assert not CP.control_work(_data())["controlled"]
    assert CP.control_work(_data(split=False))["controlled"]


def test_an_even_split_when_no_wall_line_helps():
    from core import wanic_building as B
    rooms = [dict(name="ห้องนอน", x=0, y=0, w=3.0, d=9.0), dict(name="โรงจอดรถ", x=3.0, y=0, w=3.0, d=9.0)]
    pts = B.carport_nodes(rooms)
    assert pts == [(6.0, 4.5)]


def test_the_torsion_fix_passes_with_one_mark_per_line():
    from core import wanic_eq_global as EQG
    from core import wanic_extra_checks as EX
    from core import wanic_lateral as LT
    d = _data()
    EX.fix(d)
    rep = EQG.report(d, LT.analyse(d))
    assert all(t["ok"] for t in rep["torsion"])
