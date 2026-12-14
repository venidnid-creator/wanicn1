# SPDX-License-Identifier: GPL-3.0-or-later
"""แบบโครงสร้างจากผลออกแบบ: beam lines, profiles, footings, columns, slabs."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B
from core import wanic_drawings as D
from core import wanic_rc as R
from core import wanic_struct_sheets as SS


def _house():
    d = R.apply_grid(B.default_data(), [4.9, 4.9], [4.9], 2)
    d["settings"]["roof"] = "hip"
    d["library"] = {"B1": {"top": "4-DB16", "bot": "3-DB16", "h": 0.5}}
    return d


def test_beam_lines_join_the_spans_of_a_grid_line():
    E = B.elements(_house())
    lines = SS.beam_lines(E)
    ga = [ln for ln in lines if ln["level"] == 1 and ln["dir"] == "x"]
    assert ga and all(len(ln["spans"]) == 2 for ln in ga)
    assert SS.line_name(E, ga[0]).startswith("แนวแกน")
    assert sum(len(x) for x in SS.beam_sheets(E)) == len(lines)


def test_profile_shows_extra_bars_and_sections():
    E = B.elements(_house())
    ln = next(ln for ln in SS.beam_lines(E) if ln["level"] == 1 and len(ln["spans"]) == 2)
    sh = D.Sheet("S-99", "x", "1:30", "S")
    SS.beam_profile(sh, E, ln, 20, 270, 330)
    texts = sh.texts()
    # the owner: as the calc book — every bar of the settings at L, M and R, through the span
    assert "4-DB16 ตลอดแนว" in texts and "3-DB16 ตลอดแนว" in texts and "L/4" not in texts
    assert texts.count("4-DB16") == 6 and texts.count("3-DB16") == 6     # the six sections
    from core import wanic_rc as R
    zone, es = R.end_stirrups(E["lib"]["B1"])
    assert any(t == f"ป.RB6 ปลายคาน 2h @{R.spacing(es)} · กลางช่วง @0.15" for t in texts)
    assert sh.count("circle", "rebar") >= 6 * 4    # six sections with their bars


def test_the_set_has_the_new_structural_sheets():
    titles = [s.title for s in D.build_set(_house(), {"project": "ทดสอบ"}) if s.group == "S"]
    for t in ("รายละเอียดพื้น รอยต่อเสา ครีบ คสล.", "รายละเอียดคาน",
              "รายละเอียดการเสริมเหล็กคานทั่วไป"):
        assert t in titles, t
    assert any(t.startswith("รายละเอียดฐานราก F") for t in titles)      # named by its footings


def test_beam_plan_shows_levels():
    sh = [s for s in D.build_set(_house(), {"project": "x"}) if s.title == "แปลนคาน พื้นชั้น 2"][0]
    assert any("+3.00" in t for t in sh.texts())


def test_the_drawings_show_what_the_calc_book_checked():
    """The owner (25 พ.ย. 69): what passed in the calc book is what the S sheets
    (PDF and DXF: one list of items) show — the same bars, counts and
    spacings, written the same (0.125 never rounded to 0.12)."""
    import re
    from core import wanic_rc as R
    d = R.apply_grid(B.default_data(), [4.9, 4.9], [4.9, 2.0], 2)
    d["settings"]["roof"] = "hip"
    lib = {k: dict(v) for k, v in B.elements(d)["lib"].items()}
    lib["F1"].update(w=1.5, l=1.5, t=0.4, bars="DB16@0.125")
    for k in ("PC1", "C1"):
        lib[k].update(b=0.25, h=0.25, main="6-DB16", tie="RB9@0.175")
    for k in ("GB1", "B1", "RB1"):
        lib[k].update(b=0.25, h=0.5, top="3-DB16", bot="4-DB16", stir="RB9@0.125")
    for k in ("S1", "S2"):
        lib[k].update(t=0.12, bars="RB12@0.175")
    d["library"] = lib
    t = " | ".join(x for s in D.build_set(d, {"project": "x"}, ("S",)) for x in s.texts())
    for want in ("DB16@0.125", "RB9 มม.@0.125", "กลางช่วง @0.125", "RB9 มม.@0.175", "RB12 มม.@0.175",
                 "3-DB16", "4-DB16", "6 DB16"):
        assert want in t, want
    zone, es = R.end_stirrups(lib["B1"])
    assert f"@{R.spacing(es)}" in t and f"2h = {zone:.2f}" in t
    assert not re.search(r"@0\.12(?!5)|@0\.17(?!5)|@0\.062", t)          # never rounded


def test_one_change_updates_the_calc_the_drawings_the_boq_and_the_cutting_list():
    """The owner (25 พ.ย. 69): «แก้ไข 1 จุด อัปเดตทั้งหมด» — one stirrup spacing or
    footing mesh in the settings, and the calc book, the drawings, the BOQ and
    the cutting list all count the same bars."""
    from core import wanic_calc as C
    from core import wanic_calc_cards as CC
    from core import wanic_cutting as CU
    from core import wanic_rc as R
    d = R.apply_grid(B.default_data(), [4.0, 4.0], [4.0], 1)
    lib = {k: dict(v) for k, v in B.elements(d)["lib"].items()}
    lib["F1"].update(w=1.4, l=1.4, bars="DB12@0.125")
    lib["GB1"].update(h=0.5, stir="RB6@0.20")
    d["library"] = lib
    E = B.elements(d)
    cut = CU.items(E)
    # footings: the calc book's bars = the cutting list's = the drawing's
    n = R.mesh_count(1.4, 0.125)
    assert all(r["nbar"] == n for r in CC.footing_rows(C.analyse(d), d) if r["mark"] == "F1")
    nf = sum(1 for f in E["footings"] if f["mark"] == "F1")
    assert {it.count // nf for it in cut if it.mark == "F1" and "ตะแกรง" in it.bar} == {n}     # per footing
    t = " ".join(x for s in D.build_set(d, {"project": "x"}, ("S",)) for x in s.texts())
    assert f"({n}×{n} เส้น)" in t
    # beam stirrups: the closer ends counted alike by the cutting list and the BOQ
    gb = [e for e in E["beams"] if e["mark"] == "GB1"]
    spans = sorted({round(abs(e["p1"][0] - e["p0"][0]) + abs(e["p1"][1] - e["p0"][1]), 3) for e in gb})
    want = sum(R.stirrup_count(L, lib["GB1"]) for L in spans)
    got = [it for it in cut if it.mark == "GB1" and it.bar == "เหล็กปลอก"]
    assert got and sum(it.count for it in got) >= want > sum(int(L / 0.20) + 1 for L in spans)
    # one change: closer stirrups → more stirrups in the cutting list and more RB6 in the BOQ
    from core import wanic_quantities as Q
    kg = lambda dd: sum(ln["qty"] for ln in Q.priced(dd)["lines"] if "RB6" in str(ln.get("mat_key") or ""))  # noqa: E731
    before_cut, before_kg = sum(it.count for it in got), kg(d)
    d["library"]["GB1"]["stir"] = "RB6@0.15"
    got2 = [it for it in CU.items(B.elements(d)) if it.mark == "GB1" and it.bar == "เหล็กปลอก"]
    assert sum(it.count for it in got2) > before_cut and kg(d) > before_kg


def test_stirrups_have_two_hooks_and_bars_reach_the_dxf():
    """Owner 14 Dec: «ต้องมี 2 งอ ไม่ใช่ 1 งอ» and «ใส่เหล็กยืนมาด้วย» — every stirrup closes with two 135°
    hooks; the round bars (fills) come out in the DXF; each beam section is cut and named on the elevation."""
    from core import wanic_drawings as D

    class Sh:
        def __init__(self):
            self.items = []

        def line(self, a, b, layer="x", w=0.2, dash=False):
            self.items.append(("line", (a[0], a[1], b[0], b[1]), layer, w, dash))

    sh = Sh()
    D.stirrup_hooks(sh, 10.0, 10.0, 50.0)
    hooks = [it for it in sh.items if it[0] == "line"]
    assert len(hooks) == 2
    (ax, ay, bx, by), (cx, cy, dx, dy) = hooks[0][1], hooks[1][1]
    assert (ax, ay) != (cx, cy) and abs((bx - ax) - (dx - cx)) < 1e-9          # side by side, parallel
    out = []
    dot = [(5 + 0.7 * __import__("math").cos(i * 0.5236), 5 + 0.7 * __import__("math").sin(i * 0.5236))
           for i in range(12)]
    D._dxf_item(lambda c, v: out.append((c, v)), ("fill", dot, "hatch", 0.0), 0.0)
    assert sum(1 for c, v in out if c == 0 and v == "SOLID") == 10
    assert any(c == 0 and v == "POLYLINE" for c, v in out)


def test_s01_bar_table_and_one_way_span_arrow():
    from core import wanic_drawings as D
    rows = D.bar_rows()
    assert [r[0] for r in rows][:3] == ["RB6", "RB9", "DB12"]
    assert rows[2][2] == "144 มม."                       # 12d of DB12

    class Sh:
        def __init__(self):
            self.n = 0

        def line(self, *a, **k):
            self.n += 1
    v = lambda x, y: (x * 10, y * 10)                    # noqa: E731
    sh = Sh()
    assert D.span_arrow(sh, v, {"x": 0, "y": 0, "w": 1.5, "d": 4.0}, (7.5, 20)) and sh.n == 5
    assert not D.span_arrow(Sh(), v, {"x": 0, "y": 0, "w": 3.0, "d": 4.0}, (15, 20))
