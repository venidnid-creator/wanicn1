# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""อ่านค่าโครงสร้างจากแบบ เสาเข็ม → หลังคา (owner, 3 Dec): the values of the tab from the sheets' text —
the tokens are what the PDF's text or the OCR of a drawing printed with lettering as lines gives."""
from __future__ import annotations

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_pdfplan as PP
from core import wanic_spec_read as SR


def _t(x, y, text, w=None, h=8):
    return (x, y, x + (w if w is not None else 6 * len(text)), y + h, text, 0.9)


NOTES = [_t(50, 50, "1. Fc' = 210 n. /g.tlau. (28 u)"), _t(50, 70, "(3.1.1) aneana 2n 0.15 a. 2 6.00 a."),
         _t(50, 90, "SD-40"), _t(900, 700, "S-01")]
FOOT = [_t(100, 100 + 20 * i, s) for i, s in enumerate(("(F1.30x1.30),C1", "(F1.30x1.30),C1", "(F1.30x1.30),C1",
                                                          "(F0.90x0.90),C1", "(F1.50x1.50),C1"))] + \
       [_t(900, 700, "S-02"), _t(850, 650, "1: 100")]
# a beam section titled «B1 1:20»: the width across the top, the depth written up the side (a tall box)
SECT = [_t(556, 214, "B1", 18, 15), _t(610, 214, "1: 20", 34, 14), _t(589, 83, "L0.15*", 23, 8),
        _t(568, 135, ".40", 8, 12), _t(600, 564, "RB1", 28, 14), _t(655, 564, "1: 20", 35, 14),
        _t(633, 434, "0.20", 24, 8), _t(612, 485, ".50", 8, 13), _t(900, 700, "S-08")]
ELEV = [_t(100, 100, "±0.00"), _t(100, 90, "+0.60"), _t(100, 50, "+3.65"), _t(100, 20, "+6.65"),
        _t(300, 90, "+0.60"), _t(100, 10, "30°")]


def test_the_values_are_read_with_their_pages():
    f = SR.parse({32: NOTES, 33: FOOT, 39: SECT, 13: ELEV}, {32: "S-01", 33: "S-02", 39: "S-08", 13: "A-07"})
    assert f["fc"]["value"] == 210 and f["fy"]["value"] == 4000
    assert (f["pile_b"]["value"], f["pile_len"]["value"], f["pile_b"]["page"]) == (0.15, 6.0, 33)
    assert f["foundation"]["value"] == "pile"
    assert f["footing_wl"]["value"] == (1.3, 1.3) and f["footing_wl"]["page"] == 34
    assert f["b"]["value"] == "15×40" and f["rb"]["value"] == "20×50"
    assert f["floor_lift"]["value"] == 0.6 and f["floor_h"]["value"] == 3.05
    assert f["pitch"]["value"] == 30


def test_the_tab_and_the_building_take_them():
    f = SR.parse({32: NOTES, 33: FOOT, 39: SECT}, {})
    spec = SR.to_spec(f, {"footing": "100×100×35", "b": "20×40"})
    assert spec["footing"] == "130×130×35" and spec["b"] == "15×40" and spec["pile_len"] == 6.0
    spec.update(fc=210.0, fy=4000.0)
    d = B.default_data()
    PP.apply_spec(d, spec)
    lib = B.library_of(d)
    assert (lib["B1"]["b"], lib["B1"]["h"]) == (0.15, 0.40)
    assert (lib["F1"]["w"], lib["F1"]["t"]) == (1.3, 0.35)
    b_ = C.basis(d)
    assert b_["fc"] == 210.0 and b_["fy_db"] == 4000.0 and not b_.get("auto")
    assert b_["ll_floor"] == C.auto_values({})["ll_floor"]             # the rest as the auto values gave


def test_sheet_numbers_and_scale_from_a_title_block():
    code, scales = SR._code_scale([_t(0, 0, "S - 02"), _t(0, 0, "1: 100"), _t(0, 0, "19/10/59")])
    assert code == "S-02" and scales == [100]


def test_each_footing_takes_the_size_written_at_its_column():
    """ข4 (owner 3 Dec): the footing plan's sizes per column onto the building's footings, F1 the commonest."""
    from core import wanic_rc as R
    f = SR.parse({33: FOOT}, {33: "S-02"})
    assert len(f["footing_at"]["value"]) == 5 and f["footing_at"]["page"] == 34
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [3.0], 1)
    at = [(0.0, 0.0, 1.3, 1.3), (4.0, 0.0, 1.3, 1.3), (8.0, 0.0, 1.5, 1.5),
          (0.05, 3.0, 0.9, 0.9), (4.0, 2.95, 1.3, 1.3), (8.0, 3.0, 0.9, 0.9)]
    shifted = [(x + 0.4, y - 0.2, w, l) for x, y, w, l in at]      # the plan's frame off the building's
    assert PP.apply_footing_marks(d, shifted) == 6
    lib = B.library_of(d)
    got = {}
    for ft in B.elements(d)["footings"]:
        m = B.node_mark(d, lib, ft["x"], ft["y"], "F")
        got[(round(ft["x"], 1), round(ft["y"], 1))] = (m, lib[m]["w"])
    assert got[(0.0, 0.0)] == ("F1", 1.3) and got[(8.0, 0.0)][1] == 1.5 and got[(8.0, 3.0)][1] == 0.9
    assert sorted(m for m, _w in got.values()).count("F1") == 3


def test_each_footing_size_takes_the_thickness_beside_its_section():
    """ข1 (owner 3 Dec): «F1.30x1.30  1:20» under a footing section — its thickness is the dimension left of
    the footing (written across or up the side); not the stump's widths above it; F1 takes its own."""
    sec = [_t(195, 402, "F1.30x1.30", 100, 10), _t(325, 401, "1:20", 20, 10),
           _t(80, 268, "0.25", 18, 9), _t(226, 190, "0.20", 18, 9), _t(80, 150, "1.50", 18, 9),
           _t(673, 401, "F0.60x0.60", 100, 10), _t(804, 401, "1:20", 20, 10), _t(630, 275, "+0.20→", 10, 32)]
    f = SR.parse({43: sec, 33: FOOT}, {43: "S-13", 33: "S-02"})
    assert f["footing_t_by"]["value"] == {(1.3, 1.3): 0.25, (0.6, 0.6): 0.20}
    assert f["footing_t"]["value"] == 0.25                        # 1.30×1.30 is the commonest size
    assert SR.to_spec(f, {"footing": "100×100×35"})["footing"] == "130×130×25"
    d = B.default_data()
    from core import wanic_rc as R
    R.apply_grid(d, [4.0], [3.0], 1)
    PP.apply_footing_marks(d, [(0, 0, 1.3, 1.3), (4, 0, 1.3, 1.3), (0, 3, 0.6, 0.6), (4, 3, 1.3, 1.3)],
                           thick=[(1.3, 1.3, 0.25), (0.6, 0.6, 0.2)])
    lib = B.library_of(d)
    assert (lib["F1"]["t"], lib["F2"]["w"], lib["F2"]["t"]) == (0.25, 0.6, 0.2)
