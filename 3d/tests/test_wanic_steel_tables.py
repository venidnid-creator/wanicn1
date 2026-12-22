"""Owner 22 Dec: the steel tables (มอก. 1227/1228/107) and the steel-frame design handbook's tables."""
import pytest

from core import wanic_steel_tables as T
from core import wanic_portal_tables as P


def test_section_tables_read_from_the_sheets():
    assert len(T.TABLE) >= 240
    assert T.row("H 200×100×5.5×8")[:6] == (27.16, 1840, 134, 184, 27, 21.3)
    assert T.row("C 100×50×20×2.3")[:6] == (5.172, 80.7, 19, 16.1, 6.06, 4.06)
    assert T.row("□ 100×100×3.2")[0] == 12.13 and T.row("□ 100×100×3.2")[3] == pytest.approx(187 / 5, rel=1e-3)
    assert T.row('ø 1/2" (21.7×2.0)') == T.row('ø 1/2" (21.7×2)')
    assert T.row("L 50×50×5")[5] == 3.77
    assert {r[8] for r in T.TABLE.values()} == {"h", "i", "c", "l", "lc", "box", "pipe"}


def test_handbook_worked_example():
    """คู่มือ หน้า «ตัวอย่างการใช้คู่มือ»: 20 m wide, 7 m high, crane 3 t → table 2 row 5 and table 6 row 5."""
    f = P.select(20, 7, 3)
    assert (f["table"], f["frame"], f["stiffener"], f["lateral"], f["a1"], f["a2"], f["kg"]) == \
        (2, "H 400×200×8×13", 15, "H 250×125×6×9", 400, 1600, 2772)
    g = P.footing(20, 7, 3)
    assert (g["table"], g["size"], g["pedestal"], g["AS1"], g["AS2"], g["AS3"], g["bolts"], g["plate"]) == \
        (6, (1.60, 2.60, 0.50), (0.25, 0.60), "DB16@0.20", "DB16@0.20", "6DB25", "8ø25", "25×250×600")


def test_handbook_rounds_up_and_stops_past_its_tables():
    assert P.select(18, 8)["span"] == 20 and P.select(18, 8)["height"] == 9
    assert P.select(31, 7) is None and P.select(20, 10) is None and P.select(20, 7, 6) is None
    assert P.FS_BASIS["fs_db"] == 1700.0 and P.FS_BASIS["fs_rb"] == 1200.0
    for rows in (P.FRAMES, P.CRANE_FRAMES):
        for r in rows:
            assert r[3] in T.TABLE and r[5] in T.TABLE
    assert "เกินตารางคู่มือ" in P.lines(40, 7)[0]


def test_thin_table_sizes_are_not_offered_to_the_automatic_design():
    from core import wanic_building as B, wanic_calc as C
    offered = {n for n, _f, _p in B.steel_presets()}
    assert "C 100×50×20×1.6" not in offered and "C 75×45×15×2.3" in offered
    assert "H 400×200×8×13" in offered or C.aisc_b4("H 400×200×8×13", 2450, 2.04e6)["comp"] == "slender"
    assert B.steel_lookup("C 100×50×20×1.6") == ("lc", {"H": 100.0, "B": 50.0, "C": 20.0, "t": 1.6})
    s = C.section("H 400×200×8×13")
    assert s["table"] and abs(s["S"] - 1190e-6) < 1e-12 and s["kg_m"] == 66.0
