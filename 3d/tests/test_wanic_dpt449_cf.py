"""DPT-449 แบบที่ 14 (owner 1 Jan «ให้ผมเพิ่มฐานรากร่วมหลายเสา (ฐานเดียวรับเสาทั้ง 5 ต้น) พร้อมรายการคำนวณ แบบ และ BOQ»):
the 5 columns 1 m apart at (14.40–16.50, 6.00–7.00) stand on one combined footing, designed, drawn, cut and billed."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_the_five_close_columns_share_one_footing_in_every_output():
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_calc_cards as CC
    from core import wanic_cutting as CU
    from core import wanic_drawings as D
    from core import wanic_house_gallery as G
    from core import wanic_quantities as Q
    d = G.house_data("DPT-449")
    out = AU.design(d)
    assert not out["failing"]
    five = {(14.4, 7.0), (15.5, 6.0), (15.5, 7.0), (16.5, 6.0), (16.5, 7.0)}
    cf = next(c for c in d["combined_footings"] if {tuple(p) for p in c["nodes"]} == five)
    mk = cf["mark"]
    E = B.elements(d)
    f = next(f for f in E["footings"] if f["mark"] == mk)
    assert {tuple(p) for p in f["nodes"]} == five                  # the model: one footing under the five
    lib = E["lib"][mk]
    assert int(lib["piles"]) == len(B.pile_points(lib, f["x"], f["y"])) >= 5
    res = C.analyse(d)
    m = next(m for m in res["members"] if m.name.startswith(f"{mk} ที่"))
    assert m.ok and m.strength is not None                         # the calc book: the slab checked, it passes
    rows = {r["mark"]: r for r in CC.footing_rows(res, d, True)}
    assert rows[mk]["nbar"] >= rows[mk]["need"]
    assert mk in {i.mark for i in CU.items(E)}                     # the cutting list
    sh = D.Sheet("S-02", "แปลนฐานราก", "1:100", "S")
    D.s_foundation(sh, E)
    assert any(it[0] == "text" and mk in str(it[2]) for it in sh.items)   # the footing plan
    q = Q.compute(d)
    conc = next(ln for ln in q["lines"] if ln["desc"].startswith("คอนกรีตโครงสร้าง") and ln["desc"].endswith("ฐานราก"))
    assert f"{mk}: {lib['w']:g}×{lib['l']:g}×{lib['t']:g} × 1" in conc["basis"]     # the bill: its concrete, its size
    heads = [ln for ln in q["lines"] if ln["desc"].startswith("ตัดหัวเสาเข็ม") and f"({mk})" in ln["desc"]]
    assert heads and heads[0]["qty"] == int(lib["piles"])


def test_grid_bubbles_of_close_lines_do_not_overlap():
    """The footing plan of DPT-449: grid lines 0.40–0.60 m apart at 1:125 — their bubbles step out, clear."""
    from core import wanic_building as B
    from core import wanic_drawings as D
    from core import wanic_house_gallery as G
    d = G.house_data("DPT-449")
    E = B.elements(d)
    sh = D.Sheet("S-02", "แปลนฐานราก", "1:100", "S")
    D.s_foundation(sh, E)
    cs = [it[1] for it in sh.items if it[0] == "circle" and it[2] == "grid"]
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            assert ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 >= a[2] + b[2] - 1e-6, (a, b)
