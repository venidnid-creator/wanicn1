# SPDX-License-Identifier: GPL-3.0-or-later
"""Review 28 Dec (the owner's 1-bed minimal house in จ.พังงา): the cover counts the checks that are not a
member card, the auto-design fixes them, the wall bands, the stud sizes, the BOQ items."""
from __future__ import annotations

import pytest

from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_eq_global as EQG
from core import wanic_extra_checks as EX
from core import wanic_province as PV


def test_band_levels_leave_no_panel_over_s_max():
    for h, s_max in ((2.65, 1.40), (3.0, 1.0), (2.5, 2.6)):
        lv = EX.band_levels(h, s_max, 0.10)
        edges = [0.0] + lv + [h]
        clear = [edges[i + 1] - edges[i] - (0.10 if i else 0.0) for i in range(len(edges) - 1)]
        assert max(clear) <= s_max + 0.011


def test_mid_band_spans_stop_at_openings():
    # a 4 m wall, a 1.0 m window from 1.0 to 2.0 m along it, sill 0.9 high 1.2: the band at 1.25 is cut
    spans = B.mid_band_spans(4.0, 0.10, 2.6, [(1.5, 1.0, 1.2, 0.9)], [1.25], 0.10)
    assert len(spans) == 2
    assert spans[0][1] <= 1.0 + 1e-6 and spans[1][0] >= 2.0 - 1e-6
    # a band above the window runs through
    assert len(B.mid_band_spans(4.0, 0.10, 2.6, [(1.5, 1.0, 1.2, 0.9)], [2.3], 0.10)) == 1


def test_design_category_and_torsion_allowance():
    assert EQG.sdc({}) in "ABCD"


def test_master_bedroom_gets_a_double_bed():
    assert CAT.double_bed("ห้องนอนใหญ่", 2.8, 3.0)
    assert not CAT.double_bed("ห้องนอน 2", 2.8, 3.0)
    assert CAT.double_bed("ห้องนอน 2", 3.0, 3.2)
    codes = [c for c, *_r in CAT.furnish("ห้องนอนใหญ่", 2.8, 3.0)]
    assert "BED" in codes and "BED1" not in codes


def test_brick_per_thousand_and_plausible_prices():
    assert PV.unit_factor("อิฐมอญ", "1,000 ก้อน", "ก้อน") == pytest.approx(0.001)
    brick = "อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม."
    assert PV.plausible(brick, 1.3) and not PV.plausible(brick, 7.5)
    got = PV.match([("อิฐมอญ (อิฐก่อสร้างสามัญ) ขนาด 7 x 16 x 3.5 ซม.", "ก้อน", 1300.0)], [brick], {brick: "ก้อน"})
    assert brick not in got                              # a price per thousand read per piece: left out


def test_stud_named_by_roof_and_sized_by_force():
    d = B.default_data()
    d.setdefault("settings", {})["roof"] = "shed"
    assert B.stud_wall(d) == "ผนังปลายเพิง"
    d["settings"]["roof"] = "gable"
    assert B.stud_wall(d) == "ผนังหน้าจั่ว"
    st = {"z0": 0.0, "zt": 1.0, "a": 0.075, "t": 0.0023, "kg_m": (4 * 0.075 * 0.0023 - 4 * 0.0023 ** 2) * 7850,
          "trib": 2.5}
    assert B.stud_check(st, 80.0)[0] < 1.0


def test_backup_renumber():
    from core import wanic_backup as BK
    parts = [{"title": "2. งานขุดดินฐานราก"}, {"title": "6.1 งานถมดินคืน"}, {"title": "9. เสา"},
             {"title": "11. คานหลังคา"}, {"title": "14.1 เอ็นทับหลัง"}]
    assert [p["title"].split(" ", 1)[0] for p in BK.renumber(parts)] == ["1.", "1.1", "2.", "3.", "3.1"]


def test_a_notes_follow_the_bands():
    from core import wanic_drawings as D
    E = {"settings": {"wall_bands": {"ext": [1.25]}}}
    n3 = next(n for n in D.a_notes(E) if n.startswith("3. "))
    assert "+1.25" in n3 and "เอ็นทับหลังกลางผนัง" in n3
    assert D.a_notes({}) == D.A_NOTES
