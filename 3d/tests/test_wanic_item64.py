"""ข้อ 64: what the owner's papers add — the boring-log advice for piles (วิศวกรรมฐานราก pp. 368–371) and
the least vertical-curve length (the VER table of the owner's highway design workbook)."""
from core import wanic_pile as PL
from core import wanic_pile_advice as PA
from core import wanic_road_vc as VC


LOG = [[1.5, "CL", 3, 0, 37, 50, 0], [9, "CH", 2, 0, 98, 57, 0], [15, "SM", 35, 0, 0, 0, 15],
       [20, "CL", 20, 0, 25, 45, 0]]


def _bad(rows):
    return [t for ok, t in rows if not ok]


def test_a_driven_pile_reads_the_log():
    rows = PA.advise(LOG, "I30", 17.0, 0.30)
    assert rows[0][0] and "CL" in rows[0][1]                      # tip in a 5 m layer ≥ 5 × 0.30
    bad = _bad(rows)
    assert any("N = 35 > 30" in t for t in bad)                  # 6 m of dense sand to drive through
    assert any("ขีดจำกัดเหลว" in t and "1.5–9" in t for t in bad)  # no splice in the clay at its liquid limit
    assert not any("37%" in t for t in bad)                      # w 37 < LL 50: not flagged


def test_the_tip_layer_must_be_thick_and_not_over_softer_ground():
    log = [[5, "CL", 4], [6, "SP", 25], [12, "CH", 3]]
    bad = _bad(PA.advise(log, "S30", 5.5, 0.30))
    assert any("< 5–6 เท่า" in t for t in bad)                    # 1 m of sand < 1.5 m
    assert any("อ่อนกว่า" in t for t in bad)                        # soft clay under it


def test_a_dry_bored_pile_keeps_out_of_sand_and_needs_clay_under_its_tip():
    bad = _bad(PA.advise(LOG, "B50", 12.0, 0.50))
    assert any("ระบบเปียก" in t for t in bad)
    rows = PA.advise(LOG, "B50", 17.0, 0.50)
    assert all(ok for ok, _t in rows)                            # 3 m of clay under ≥ 2.5 × 0.5
    thin = _bad(PA.advise([[10, "CL", 8], [11, "CL", 15], [20, "SP", 40]], "B60", 10.5, 0.60))
    assert any("กดทะลุ" in t for t in thin)                       # 0.5 m < 1.5 m


def test_the_pile_panel_keeps_the_extra_log_columns():
    from core import wanic_pile_view as V
    log = V.parse_log("1.5 CL 3; 9 CH 2 0 98 57; 15 SM 35 0 0 0 15")
    assert log[1] == [9.0, "CH", 2.0, 0.0, 98.0, 57.0] and log[2][-1] == 15.0
    assert V.parse_log(V.log_text(log)) == log
    assert PL.spt_capacity(log, "I22", 12.0)["Qa"] > 0           # the capacity reads the first four columns


def test_the_least_vertical_curve_follows_the_table():
    assert VC.min_length(0.0, 1.0, 50) == 50
    assert VC.min_length(2.2, 0.0, 90) == 140                    # crest, A 2.2 → the 3 % row
    assert VC.min_length(0.0, 2.2, 90) == 80                     # sag
    assert VC.min_length(0.0, 24.0, 90) == 740 and VC.min_length(24.0, 0.0, 90) == 1110
    assert VC.min_length(0.0, 5.5, 75) == 150                    # 6 % row, the 80 km/h column
    assert VC.min_length(0.0, 30.0, 60) is None and VC.min_length(0, 2, 100) is None
    assert len(VC.SAG) == len(VC.CREST) == len(VC.GRADES) == 25


def test_a_short_vertical_curve_is_reported():
    from core.road import profile as P
    curves = P.vertical_curves([(0.0, 10.0), (200.0, 18.0), (400.0, 10.0)], [0.0, 50.0, 0.0])
    out = VC.check(curves, 80)
    assert out and out[0][1].startswith("โค้งยอด") and out[0][3] == 250 and abs(out[0][4] - 8.0) < 1e-9
    assert not VC.check(P.vertical_curves([(0.0, 10.0), (200.0, 18.0), (400.0, 10.0)], [0.0, 120.0, 0.0]), 50)
