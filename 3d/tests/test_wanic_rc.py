# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ออกแบบโครงสร้าง คสล.: bar notation, the detailing checks, the fixes
and the reinforcement take-off."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import wanic_building as B
from core import wanic_rc as R


def test_bars_read_as_the_drawings_write_them():
    b = R.parse_bar("4-DB12")
    assert (b.kind, b.d, b.n, b.s) == ("DB", 12, 4, 0.0)
    b = R.parse_bar("RB9@0.20")
    assert (b.kind, b.d, b.n, b.s) == ("RB", 9, 0, 0.20)
    assert R.parse_bar("SD40 16") is None or R.parse_bar("SD16").kind == "DB"
    assert R.parse_bar("hello") is None
    assert R.parse_bar("DB12").kg_m == pytest.approx(0.888, abs=0.001)
    assert R.lap_length(R.parse_bar("DB12")) == pytest.approx(0.612)       # max(มยผ. 36 d, ACI class B 51 d)
    assert R.lap_length(R.parse_bar("RB6")) == pytest.approx(0.312)         # 52 d (≥ 0.30 m)
    assert R.lap_length(R.parse_bar("DB6")) == pytest.approx(0.306)         # ACI 51 d (≥ 0.30 m)
    assert R.lap_length(R.parse_bar("RB9")) == pytest.approx(0.468)        # owner's S-01: round bars 2 × SD30 26 d = 52 d


def test_the_standard_marks_and_what_fails():
    lib = B.DEFAULT_LIB
    assert R.check("F1", lib["F1"]).ok and R.check("C1", lib["C1"]).ok and R.check("S1", lib["S1"]).ok
    assert R.check("GB1", lib["GB1"]).ok and lib["GB1"]["bot"] == "3-DB12"     # the default passes as it is
    gb = R.check("GB", dict(lib["GB1"], bot="2-DB12"))
    assert not gb.ok and any("14/fy" in line for line in gb.lines())          # 2-DB12 in 0.20×0.40
    assert not R.check("C", dict(kind="column", b=0.3, h=0.3, main="4-DB12", tie="RB6@0.15")).ok
    assert not R.check("S", dict(kind="slab", t=0.10, bars="RB6@0.30")).ok
    assert not R.check("F", dict(kind="footing", w=1, l=1, t=0.30, bars="DB12@0.50")).ok
    bad = R.check("X", dict(kind="beam", b=0.2, h=0.4, top="?", bot="3-DB12", stir="RB6@0.15"))
    assert any("อ่านไม่ได้" in line for line in bad.lines())


def test_suggest_passes_without_changing_the_size():
    for spec in (B.DEFAULT_LIB["GB1"], dict(kind="slab", t=0.12, bars="RB6@0.30"),
                 dict(kind="column", b=0.3, h=0.3, main="4-DB12", tie="RB6@0.20"),
                 dict(kind="footing", w=1.2, l=1.2, t=0.30, bars="DB12@0.50")):
        new = R.suggest(spec)
        assert R.check("?", new).ok, new
        assert all(new[k] == spec[k] for k in ("b", "h", "t", "w", "l") if k in spec)
    assert R.suggest(B.DEFAULT_LIB["GB1"])["bot"] == "3-DB12"


def test_takeoff_by_bar_size_and_concrete():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)]
    E = B.elements(d)
    T = R.takeoff(E)
    assert set(T["bars"]) == {"DB12", "RB6", "RB9"}
    assert T["kg"] == pytest.approx(sum(v["kg"] for v in T["bars"].values()))
    assert T["wire"] == pytest.approx(T["kg"] / 1000 * 30)      # 30 กก./ตัน หลักเกณฑ์กรมบัญชีกลาง หน้า 66
    assert T["concrete"]["column"] == pytest.approx(6 * 0.2 * 0.2 * 3.0)
    assert sum(v["n"] for k, v in T["by_mark"].items() if k == "F1") == 6
    assert R.grid_axes(E) == ([0.0, 4.0, 8.0], [0.0, 4.0])
    assert R.axis_names(3, True) == ["A", "B", "C"] and R.axis_names(28, True)[26] == "AA"


def test_report_workbook(tmp_path):
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4)]
    R.report_xlsx(B.elements(d), tmp_path / "rc.xlsx")
    import zipfile
    with zipfile.ZipFile(tmp_path / "rc.xlsx") as z:
        book = z.read("xl/workbook.xml").decode("utf-8")
        assert len([n for n in z.namelist() if n.startswith("xl/worksheets/sheet")]) == 3
    for name in ("ตรวจเหล็กเสริม", "ปริมาณตามเบอร์", "เหล็กเสริมตามขนาด"):
        assert name in book


def test_spread_footings_or_piles_both_designed_to_pass():
    """owner 27 Nov: choose spread footings or piles — both designed to pass, the model follows;
    3 storeys and up go on I piles by default."""
    import copy as _c
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    d = B.default_data()
    rooms = [dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)]
    d["floors"] = [dict(_c.deepcopy(d["floors"][0]), rooms=_c.deepcopy(rooms)) for _ in range(3)]
    d["settings"]["roof"] = "hip"
    d["foundation"] = "pile"
    assert B.foundation_mode(d) == "pile"
    out = AU.design(d)
    feet = {k: v for k, v in B.library_of(d).items() if v["kind"] == "footing"}
    assert not out["failing"] and all(int(v["piles"]) >= 1 and v["pile"] == "P1" for v in feet.values())
    for v in feet.values():                         # the cap fits its piles
        sz = B.pile_cap_size(int(v["piles"]), 0.18)
        assert (v["w"], v["l"]) == (sz["w"], sz["l"])
        pts = B.pile_points(v, 0.0, 0.0)
        assert len(pts) == int(v["piles"])
        assert all(abs(x) <= v["w"] / 2 and abs(y) <= v["l"] / 2 for x, y in pts)
    d["foundation"] = "spread"
    # 16 Dec: with the columns' own weight added the 5 t/m² soil left the middle pair 0.00 m apart (a combined
    # footing 10.25 m long — not real); spread footings need firmer soil here, the site value the user enters
    d.setdefault("calc", {})["soil"] = 7.0
    out = AU.design(d)
    feet = {k: v for k, v in B.library_of(d).items() if v["kind"] == "footing"}
    assert not out["failing"] and all(int(v.get("piles") or 0) == 0 for v in feet.values())
    assert max(v["w"] for v in feet.values()) > 2.0
    two = B.default_data()
    two["floors"][0]["rooms"] = _c.deepcopy(rooms)
    assert B.foundation_mode(two) == "spread"


def test_auto_foundation_by_the_soil_and_two_spare_footing_bars():
    """owner 30 Nov: «ไม่ต้องคำนึงว่าอาคารจะมีกี่ชั้น ให้คำนึงถึงแรงต้านของดิน» — spread footings that
    crowd go on I piles; every footing gets the bars it needs + 2; a too-shallow long beam is deepened."""
    import copy as _c
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_calc as C
    from core import wanic_calc_cards as CC
    assert B.footings_crowd({(0, 0): 2.2, (2.4, 0): 2.2}) and not B.footings_crowd({(0, 0): 1.0, (4.0, 0): 1.2})
    d = B.default_data()
    rooms = [dict(name="ห้องนอน", x=0, y=0, w=4.8, d=4.8), dict(name="ห้องน้ำ", x=4.8, y=0, w=2.4, d=2.4),
             dict(name="ห้องอาบน้ำ", x=4.8, y=2.4, w=2.4, d=2.4), dict(name="ห้องนอน", x=0, y=4.8, w=7.2, d=4.8)]
    d["floors"] = [dict(_c.deepcopy(d["floors"][0]), rooms=_c.deepcopy(rooms)) for _ in range(2)]
    d["calc"] = {"soil": 5.0}                                    # a soft site (the default is 10 since 20 Dec)
    out = AU.design(d)
    assert not out["failing"]
    assert B.foundation_mode(d) == "pile"                       # the 2.4 m bays crowd the footings
    for r in CC.footing_rows(C.analyse(d), d, critical=True):
        assert r["nbar"] >= r["need"] + AU.FOOTING_SPARE_BARS, r["mark"]


def test_the_code_alone_by_default_and_the_reserve_as_an_option():
    """owner 27 Nov: «แก้ไข ใช้มาตรฐาน วสท.» — 100 % of the strength by default; 50 % (a reserve of
    1×) only when chosen, then auto-design brings every member within it."""
    import copy as _c
    from core import wanic_autodesign as AU
    from core import wanic_building as B
    from core import wanic_calc as C
    assert C.basis({})["max_use"] == 1.0
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4), dict(name="b", x=4, y=0, w=4, d=4)]
    d["settings"]["roof"] = "gable"
    base = _c.deepcopy(d)
    AU.design(base)
    assert all(m.limit == 1.0 for m in C.analyse(base)["members"])
    d["calc"] = {"max_use": 0.5}
    out = AU.design(d)
    assert not out["failing"]
    for m in out["res"]["members"]:
        if m.limit < 1.0:
            assert (m.strength if m.strength is not None else m.ratio) <= 0.5 + 1e-9
    assert "_design" not in d["calc"]


def test_precast_planks_by_choice_wet_rooms_cast_with_dowels_and_shorter_walls():
    """owner 1 Dec: «ให้ผู้ใช้ได้เลือกว่า เป็นพื้นหล่อในที่หรือพื้นสำเร็จรูป · ห้องน้ำ ห้องอาบน้ำ หล่อในที่เท่านั้น · topping 5 ซม.
    ตะแกรง ลูกปูนหนุน · หนวดกุ้ง @0.20 ยาว 1.50 · ผนังหักลบความสูงพื้น»."""
    import copy as _c
    from core import wanic_building as B
    from core import wanic_quantities as Q
    d = B.default_data()
    rooms = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4, d=4), dict(id="r2", name="ห้องน้ำ", x=4, y=0, w=2, d=4)]
    d["floors"] = [dict(_c.deepcopy(d["floors"][0]), rooms=_c.deepcopy(rooms)) for _ in range(2)]
    cast = Q.compute(d)
    d["settings"]["slab_system"] = "precast"
    E = B.elements(d)
    marks = {(e["floor"], e["room"]["name"]): e["mark"] for e in E["slabs"]}
    assert marks[(1, "ห้องนอน")] == "PS1" and marks[(1, "ห้องน้ำ")] != "PS1"
    pre = Q.compute(d)
    descs = [ln["desc"] for ln in pre["lines"]]
    assert any("หนวดกุ้ง" in t for t in descs) and any("ลูกปูนหนุน" in t for t in descs)
    wall = lambda r: sum(ln["qty"] for ln in r["lines"] if "ผนังก่อ" in ln["desc"])   # noqa: E731
    assert wall(pre) < wall(cast)


def test_cross_ties_where_bars_stand_over_15cm_apart_and_weights_by_the_table():
    """owner 1 Dec: the standard tie patterns (ปลอกกากบาท when a bar is > 15 cm from a held one) and the
    มอก. weights per metre."""
    from core import wanic_rc as R
    from core import wanic_cutting as CT
    assert R.column_cross_ties(0.30, 0.30, 0.04, R.parse_bar("8-DB16")) == []
    assert len(R.column_cross_ties(0.60, 0.60, 0.04, R.parse_bar("12-DB16"))) == 4
    pts = R.column_bar_points(0.6, 0.6, 0.04, 12)
    assert len({round(p[0], 3) for p in pts if abs(p[1] + 0.26) < 1e-6}) == 4         # 4 a face, even
    assert R.parse_bar("DB16").kg_m == 1.578 and R.parse_bar("RB9").kg_m == 0.499
    assert CT.kg_m("DB25") == 3.853 and CT.kg_m("RB6") == 0.222


def test_bent_up_slab_bars_one_source():
    """เหล็กคอม้า (owner's list): every other bottom bar cranked at Ln/5 over the beam — the take-off and the
    cutting list change by the same, the top bars over the beams halve."""
    import copy
    from core import wanic_building as B
    from core import wanic_cutting as CT
    from core import wanic_rc as R
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4), dict(name="ห้องนั่งเล่น", x=4, y=0, w=5, d=4)]
    d["floors"].append(copy.deepcopy(d["floors"][0]))
    res = {}
    for v in ("0", "1"):
        d["settings"]["slab_bentup"] = v
        E = B.elements(d)
        rows = CT.items(E)
        res[v] = (R.takeoff(E)["kg"], sum(r.total * CT.kg_m(r.size) for r in rows) * (1 + R.WASTE),
                  sum(p[-1] for p in R.slab_top_pieces(E)), rows, E)
    assert res["0"][2] > res["1"][2] >= res["0"][2] // 2
    dt, dc = res["1"][0] - res["0"][0], res["1"][1] - res["0"][1]
    assert abs(dt - dc) < 0.03 * abs(dt) + 1.0
    bent = R.slab_bent_bars(res["1"][4])
    assert bent and all(b["shape"][0][1] > b["shape"][2][1] or b["outer"][0] for b in bent)
    assert any("คอม้า" in r.bar for r in res["1"][3]) and not R.slab_bent_bars(res["0"][4])


def test_column_bars_keep_the_clear_gap():
    """ACI 25.2.3 / วสท.: column bars ≥ 1.5 db and ≥ 4 cm apart — 12-DB12 in 25×25 is too tight (≈ 3.7 cm)."""
    tight = R.check("PC2", {"kind": "stump", "b": 0.25, "h": 0.25, "main": "12-DB12", "tie": "RB6@0.15"})
    assert any(not c.ok and "แน่นไป" in c.text for c in tight.checks)
    ok = R.check("PC2", {"kind": "stump", "b": 0.25, "h": 0.25, "main": "8-DB16", "tie": "RB6@0.15"})
    assert all(c.ok for c in ok.checks if "ช่องว่าง" in c.text)
    gap, gmin = R.col_clear(0.25, 0.25, R.parse_bar("12-DB12"), 6, 0.04)
    assert gap == pytest.approx(0.0367, abs=1e-3) and gmin == pytest.approx(0.04)


def test_slab_cover_inside_and_outside():
    """Owner's S-01 ข้อ 5: พื้นภายใน 20 มม. · พื้นภายนอก (and on the ground) 40 มม. — มยผ. 1101-64 ตาราง 13 (2) — the calc d follows."""
    assert R.slab_cover({"kind": "slab", "ground": 0}) == pytest.approx(0.020)
    assert R.slab_cover({"kind": "slab", "ground": 1}) == pytest.approx(0.040)
    assert R.slab_cover({"kind": "slab", "exterior": 1}) == pytest.approx(0.040)
    assert R.slab_cover({"kind": "slab", "exterior": "1", "cover": 0.04}) == pytest.approx(0.040)
    assert R.slab_cover(None) == pytest.approx(0.020)
    assert R.slab_cover({"kind": "slab", "ground": 0}, {"name": "ระเบียง 1"}) == pytest.approx(0.040)
    assert R.slab_cover({"kind": "slab", "ground": 0}, {"name": "ห้องนอน 1"}) == pytest.approx(0.020)


def test_suggest_never_crowds_a_column():
    """9 Dec: a crowded stump got «one more bar» until 40-DB28 in 25×25 — now fewer, bigger bars (≤ DB25) or
    a bigger section, the tie sized for the bars."""
    for sp in ({"kind": "stump", "b": 0.25, "h": 0.25, "main": "12-DB12", "tie": "RB6@0.15"},
               {"kind": "column", "b": 0.25, "h": 0.25, "main": "20-DB20", "tie": "RB6@0.15"}):
        o = R.suggest(sp)
        assert R.check("x", o).ok
        m = R.parse_bar(o["main"])
        assert m.d <= 25 and m.n * m.area <= 0.08 * o["b"] * o["h"] * 1e4
