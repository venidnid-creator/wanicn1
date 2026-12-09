"""Owner, 9 Dec: «หลังคาซ้อนกัน ช่วยแก้ไขไม่ให้ซ้อนกัน · ให้มีสโลบ ทางรถขึ้นไปจอดด้วย» — มินิมอล ชุดที่ 3 roofs
the house and its car port room in ONE plane with no eave / fascia running across the sheets, and every car
port (the room of the plan or the free-standing one) gets a concrete ramp at its drive-in edge."""
import os

os.environ.setdefault("WANIC_OFFLINE", "1")

from core import wanic_building as B
from core import wanic_carport as CP
from core import wanic_minimal as MN


def _mini3():
    d = MN.set_data("D24")
    s = d["settings"]
    for k in ("house_set", "set_lock"):
        s.pop(k, None)
    s.update(roof="mini3", overhang=0.6)
    B.ensure_carport(d)
    return d


def _inside(p, box, e=0.02):
    return box[0] + e < p[0] < box[2] - e and box[1] + e < p[1] < box[3] - e


def test_mini3_no_eave_across_the_other_roof():
    d = _mini3()
    L = B.roof_lines(d)
    rects = L["rects"]
    assert len(rects) == 2
    ov = 0.6
    boxes = [(r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov) for r in rects]
    for k in ("eave", "barge"):
        for a, b in L[k]:
            for t in (0.25, 0.5, 0.75):
                p = tuple(a[i] + (b[i] - a[i]) * t for i in range(2))
                # an edge of the whole roof lies on the outline, never out in the face of a part
                assert not any(_inside(p, bx) for bx in boxes), (k, a, b)


def test_mini3_room_has_a_ramp():
    d = _mini3()
    rs = CP.ramps(d)
    assert len(rs) == 1
    r = rs[0]
    assert r["side"] == "front" and abs(r["edge"] - 3.5) < 1e-6
    assert r["len"] >= CP.RAMP_MIN and r["len"] / r["rise"] >= CP.RAMP_RUN - 1e-6
    assert len(CP.ramp_members(d)) == 1


def test_free_standing_car_port_ramp_and_boq():
    d = MN.set_data("D24")
    d["settings"].update(carport="2", carport_side="right")
    rs = CP.ramps(d)
    assert len(rs) == 1 and abs(rs[0]["edge"] - 6.0) < 1e-6 and rs[0]["y1"] == CP.layout(d)["y0"]
    from core import wanic_quantities as Q
    lines = [ln for ln in Q.compute(d)["lines"] if CP.RAMP_TEXT in ln["desc"]]
    assert lines and CP.TAG in lines[0]["desc"]
    assert abs(lines[0]["qty"] - CP.ramp_volume(d)) < 1e-6


def test_no_car_port_no_ramp():
    d = MN.set_data("D24")
    assert CP.ramps(d) == []
