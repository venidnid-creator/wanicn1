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


def test_torsion_follows_mpy_1301_1302_61():
    """Owner 31 Dec «ให้ถูกต้อง» (มยผ. 1301/1302-61): (1ก)/(1ข) are not barred in category ง (ข้อ 2.4.3 (1) bars only
    vertical 5ข) — Ax amplifies the accidental torsion (ข้อ 3.5.3), the diaphragm's connections take × 1.25 (ข้อ 2.4.3
    (4)); over 2 storeys in ง the equivalent static method is not allowed (ตาราง 2.7-1); the columns take the twist."""
    from core import wanic_eq_global as EQG
    from core import wanic_lateral as LT
    d = _data(split=False)
    lat = LT.analyse(d)
    rep = EQG.report(d, lat)
    t = next(x for x in rep["torsion"] if x["dir"] == "Y")
    assert t["cat"] == "D" and t["ratio"] > 1.2 and t["ok"] and "ข้อ 3.5.3" in t["kind"] and "1.25" in t["kind"]
    assert any(dp["k125"] == 1.25 for dp in rep["diaphragm"])
    tw = [c["torsion"] for c in lat["checks"] if c["action"] == "แผ่นดินไหว" and c["dir"] == "Y"]
    assert tw and tw[0] > 1.0
    assert all(c["torsion"] == 1.0 for c in lat["checks"] if c["action"] == "ลม")
    import copy
    d3 = copy.deepcopy(d)
    for _ in range(2):
        d3["floors"].append(copy.deepcopy(d["floors"][0]))
    t3 = [x for x in EQG.torsion(d3, {"params": lat["params"]}) if x["kind"] and x["kind"].startswith("บิด")]
    assert all(not x["ok"] and "ตาราง 2.7-1" in x["kind"] for x in t3)
