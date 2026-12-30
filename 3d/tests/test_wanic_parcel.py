# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec: one set of pegs → directions, angles, azimuths, bearings, closure, adjustment, tie, report."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import wanic_parcel as P  # noqa: E402

RECT = [("ก", 0.0, 0.0), ("ข", 100.0, 0.0), ("ค", 100.0, 50.0), ("ง", 0.0, 50.0)]
PEGS = [("หมุด 1", 0.0, 0.0), ("หมุด 2", 2.448, 3.427), ("หมุด 3", 29.376, 6.854), ("หมุด 4", 54.835, 7.344),
        ("หมุด 5", 64.627, 11.261), ("หมุด 6", 70.992, 23.011), ("หมุด 7", 79.805, 37.210),
        ("หมุด 8", 82.742, 44.064), ("หมุด 9", 95.0, 60.0), ("หมุด 10", 98.0, 85.0), ("หมุด 11", 30.0, 98.0)]


def test_rectangle_both_ways():
    for pegs in (RECT, list(reversed(RECT))):
        r = P.analyse(pegs)
        assert abs(r["area"] - 5000.0) < 1e-9
        assert all(abs(a["interior"] - 90.0) < 1e-9 for a in r["angles"])
        assert abs(r["angle_mis_sec"]) < 1e-6 and r["closure"]["linear"] < 1e-9
        faces = {s["from"]: s["face"] for s in r["sides"]}
    r = P.analyse(RECT)
    assert [s["face"] for s in r["sides"]] == ["ใต้", "ตะวันออก", "เหนือ", "ตะวันตก"]
    assert r["sides"][0]["bearing"] == "N 90°00′00″ E" and r["sides"][1]["az_dms"] == "0°00′00″"
    assert P.dms(1620.0, wrap=False) == "1,620°00′00″"


def test_closure_and_both_adjustments_close_the_loop():
    for m in ("bowditch", "transit"):
        r = P.analyse(PEGS, m)
        c = r["closure"]
        assert abs(sum(c["cE"]) + c["fE"]) < 1e-9 and abs(sum(c["cN"]) + c["fN"]) < 1e-9
        assert c["linear"] < 0.02 and r["ratio_ok"] and r["angle_ok"]
        assert max(abs(a[0] - p[0]) + abs(a[1] - p[1]) for a, p in zip(c["adjusted"], r["pts"])) < 0.02
    assert abs(r["area"] - 5928.4648) < 1e-3 and r["area_rai"] == "3 ไร่ 2 งาน 82.1 ตารางวา"


def test_tie_one_and_two_pegs():
    r = P.analyse(RECT, known={"ก": (430000.0, 870000.0)})
    assert r["tie"]["pts"][2] == (430100.0, 870050.0)
    r = P.analyse(RECT, known={"ก": (430000.0, 870000.0), "ข": (430000.0, 869900.0)})   # turned 90° clockwise
    t = r["tie"]
    assert abs(t["rot"] - 90.0) < 1e-9 and abs(t["scale"] - 1.0) < 1e-12
    assert abs(t["pts"][2][0] - 430050.0) < 1e-6 and abs(t["pts"][2][1] - 869900.0) < 1e-6


def test_report_pdf(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_parcel_report as PR
    r = P.analyse(PEGS, known={"หมุด 1": (430000.0, 870000.0)}, deed_m2=5928.8)
    n = PR.write(tmp_path / "r.pdf", r, {"project": "ทดสอบ"}, ["ผังเมือง: ทดสอบ"])
    assert n >= 4 and (tmp_path / "r.pdf").stat().st_size > 5000
    assert any("กฎเข็มทิศ" in t for t in P.lines(r))
