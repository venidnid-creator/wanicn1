# SPDX-License-Identifier: GPL-3.0-or-later
"""น้ำหนักเพิ่มบนคาน · คานยื่น · Checkload."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import wanic_building as B  # noqa: E402
from core import wanic_calc as C  # noqa: E402
from core import wanic_rc as R  # noqa: E402
from core import wanic_access as AC  # noqa: E402
from core import wanic_house_gallery as G  # noqa: E402


def _house():
    d = B.default_data()
    R.apply_grid(d, [4.9, 4.9], [4.9, 2.0], 2)
    return d


def test_part_length_load_by_hand():
    r = C.solve_beam([C.Span(4, 0, U=[(0, 2, 1000)])])
    assert [round(x) for x in r.reactions] == [1500, 500]
    assert abs(r.Mmax - 1125) < 2
    full = C.solve_beam([C.Span(4, 0, U=[(0, 4, 1000)])])
    assert abs(full.Mmax - 2000) < 1


def test_cantilever_by_hand():
    r = C.solve_beam([C.Span(4, 0), C.Span(1, 0, [(1.0, 1000)], cant="R")])
    assert round(r.Mmin) == -1000 and [round(x) for x in r.reactions] == [-250, 1250]
    assert r.supports == [0.0, 4.0]
    lft = C.solve_beam([C.Span(1, 0, [(0.0, 1000)], cant="L"), C.Span(4, 0)])
    assert [round(x) for x in lft.reactions] == [1250, -250] and lft.supports == [1.0, 5.0]
    alone = C.solve_beam([C.Span(2, 1000, cant="R")])
    assert round(alone.Mmin) == -2000 and alone.reactions == [2000.0]


def test_cantilever_and_loads_in_the_building():
    d = _house()
    d["calc"] = {"method": "SDM"}                 # the factored loads (1.7L) this test reads
    d["cantilevers"] = [{"level": 1, "x": 9.8, "y": 0.0, "dir": "+x", "L": 1.5}]
    d["beam_loads"] = [{"level": 1, "axis": "x", "line": 0.0, "a": 10.5, "b": 11.3, "w": 300, "type": "D"},
                       {"level": 1, "axis": "x", "line": 0.0, "a": 2.0, "b": 2.0, "P": 800, "type": "L"}]
    E = B.elements(d)
    cb = [b for b in E["beams"] if b.get("cant")]
    assert len(cb) == 1 and cb[0]["p1"] == (11.3, 0.0) and cb[0]["mark"] == "B1"
    res = C.analyse(d)
    m = next(m for m in res["members"] if "คานยื่น" in m.name)
    br = m.diagram
    assert br.spans[-1].cant == "R" and br.spans[0].P == [(2.0, 800 * 1.7)]
    assert len(br.reactions) == 3
    # the cantilever's load reaches the column at x = 9.8
    base = dict(C.analyse(_house())["columns"])
    now = dict(res["columns"])
    assert now[(9.8, 0.0)] > base[(9.8, 0.0)]


def test_checkload():
    d = _house()
    ck = C.checkload(d, C.analyse(d))
    assert len(ck["rows"]) == 9 and ck["area"] > 0
    assert 450 <= ck["mean"] <= 1600
    assert abs(sum(r["WA"] for r in ck["rows"]) - ck["total"]) < 1.0
    assert all("note" in r for r in ck["rows"])


def test_dialog_rows_round_trip():
    from core import wanic_beamload_view as V
    q = {"level": 1, "axis": "y", "line": 4.9, "a": 1.0, "b": 1.0, "P": 1100.0, "type": "D", "note": "ถังน้ำ"}
    assert V.row_to_load(V.load_to_row(q)) == q
    w = {"level": 0, "axis": "x", "line": 0.0, "a": 0.0, "b": 4.9, "w": 540.0, "type": "L", "note": ""}
    assert V.row_to_load(V.load_to_row(w)) == w
    c = {"level": 1, "x": 9.8, "y": 0.0, "dir": "-y", "L": 1.2}
    assert V.row_to_cant(V.cant_to_row(c)) == c
    assert V.row_to_load(["2", "x", "0", "1", "1", "จุด", "0", "คงที่", ""]) is None
    lines = V.beam_lines(_house())
    assert any(t.startswith("คานชั้น 2") for t, *_r in lines)


def _balcony_house():
    import copy
    from core import wanic_house_gallery as G
    d = G.house_data("H1")
    f2 = copy.deepcopy(d["floors"][0])
    f2["rooms"] = [dict(r) for r in d["floors"][0]["rooms"] if r["name"] != "ระเบียง"]
    f2["rooms"].append({"name": "ระเบียง", "x": 5.2, "y": -1.5, "w": 3.8, "d": 1.5})
    for k in ("openings", "stairs", "fixtures", "elec", "runs"):
        f2[k] = []
    d["floors"].append(f2)
    return d


def test_a_balcony_past_the_floor_below_hangs_on_cantilever_beams_and_its_load_reaches_the_columns():
    """17 Dec «ทุกชิ้นส่วน จะต้องมี แรงกระทำ แรงรับ การถ่ายโหลด»: an upper balcony sticking out 1.50 m past the
    ground floor has no column or footing under its outer corners — the beams from the building's columns cantilever
    out to them, the edge beam and the posts above rest on the tips, and every kilogram still reaches the ground."""
    import copy
    from core import wanic_autodesign as AD
    d = _balcony_house()
    E = B.elements(d)
    out_ = [(5.2, -1.5), (9.0, -1.5)]
    assert set(E["hang"]) == set(out_)
    assert not [f for f in E["footings"] if (f["x"], f["y"]) in out_]
    assert {c["floor"] for c in E["columns"] if (c["x"], c["y"]) in out_} == {1}      # the posts above, on the tips
    cb = [e for e in E["beams"] if e.get("cant")]
    assert sorted(e["p1"] for e in cb) == out_ and all(e["level"] == 1 for e in cb)
    res = C.analyse(d)
    runs = [m for m in res["members"] if "คานยื่น" in m.name]
    assert len(runs) == 2
    tip = [t for r in res["beam_runs"] if "คานยื่น" in r["name"] for _ab, sp in r["segs"] for t, _v in sp.src
           if t.startswith("ที่ปลายคานยื่น")]
    assert len(tip) == 2
    posts = copy.deepcopy(d)
    posts["settings"]["cant_balcony"] = False                  # the same balcony on posts down to footings
    with_posts = sum(P for _k, P in C.analyse(posts)["columns"])
    hanging = sum(P for _k, P in res["columns"])
    assert abs(with_posts - hanging) / with_posts < 0.01       # the same weight, less two posts of their own
    assert not AD.design(d)["failing"]


def test_every_member_states_its_dead_and_live_load_by_the_law():
    """17 Dec «Dl. และ ll … ตามมาตรฐาน และ กฎหมาย กฎกระทรวง»: every member of the calc carries its unfactored DL and
    LL with where it comes from — the live loads by กฎกระทรวง 2566 ข้อ 11 — and the book prints them."""
    d = _balcony_house()
    res = C.analyse(d)
    assert res["members"] and all(m.dl and m.ll for m in res["members"])
    slab = next(m for m in res["members"] if m.group == "slab" and "ระเบียง" in m.name)
    assert "ข้อ 11" in slab.ll and "2,400" in slab.dl
    col = next(m for m in res["members"] if m.group == "column" and "ตอม่อ" not in m.name)
    assert "ตัน" in col.dl and "ข้อ 11" in col.ll
    assert all("DL" in c and "LL" in c for c in res["cards"])


def test_an_rc_cantilever_slab_is_designed_and_its_load_reaches_the_beam_and_the_columns():
    """17 Dec «ทำสามชิ้นนี้ต่อ» — พื้นยื่น ค.ส.ล.: a slab fixed along one beam, free on its three other edges, is in
    the model (3-D, BOQ) and the calc: Mu = wuL²/2 on its top bars, the least thickness L/10, the live load of a
    concrete canopy by กฎกระทรวง 2566 ข้อ 11, its whole load w·L onto the beam it hangs from and so to the columns;
    with a slab behind the beam the root moment goes into it, with none the beam's torsion is checked (ACI 318-99)."""
    from core import wanic_quantities as Q
    d = _balcony_house()
    base = sum(P for _k, P in C.analyse(d)["columns"])
    d["cant_slabs"] = [{"level": 1, "x": 0.0, "y": 10.0, "w": 3.0, "dir": "+y", "L": 1.2}]
    E = B.elements(d)
    cs = [s_ for s_ in E["slabs"] if s_.get("cant_slab")]
    assert len(cs) == 1 and cs[0]["room"]["y"] == 10.0 and cs[0]["room"]["d"] == 1.2
    assert not [s_ for s_ in B.room_slabs(E) if s_.get("cant_slab")]        # no tiles, ceiling or room tag
    res = C.analyse(d)
    m = next(m for m in res["members"] if "กันสาด ค.ส.ล." in m.name)
    assert m.ok and "wuL²/2" in m.demand and "L/10" in m.note and "ข้อ 11" in m.ll and "100" in m.ll
    assert "พื้นช่วงใน" in m.note                                          # the slab behind takes the root moment
    assert not [x for x in res["members"] if "แรงบิด" in x.name]
    src = [t for r in res["beam_runs"] for _ab, sp in r["segs"] for t, _v in sp.src if t.startswith("พื้นยื่น")]
    assert src
    added = sum(P for _k, P in res["columns"]) - base
    t = float(E["lib"]["SC1"]["t"])
    D_, L_ = C.factors(res["basis"])
    want = (D_ * (t * res["basis"]["concrete"] + res["basis"]["finish"]) + L_ * C.LL_CANOPY) * 1.2 * 3.0
    assert 0.9 * want < added < 1.3 * want
    vol = [ln for ln in Q.compute(d)["lines"] if ln["desc"].endswith("พื้นชั้นบน") and "คอนกรีต" in ln["desc"]]
    vol0 = [ln for ln in Q.compute(_balcony_house())["lines"] if ln["desc"].endswith("พื้นชั้นบน") and "คอนกรีต" in ln["desc"]]
    assert vol and vol0 and vol[0]["qty"] - vol0[0]["qty"] > 0.25
    # a canopy with no slab behind its beam: the beam's torsion
    h = G.house_data("H1")
    h["cant_slabs"] = [{"level": 1, "x": 0.0, "y": 0.0, "w": 3.0, "dir": "-y", "L": 1.0}]
    tor = [x for x in C.analyse(h)["members"] if "แรงบิด" in x.name]
    assert len(tor) == 1 and "ACI 318-99" in tor[0].note and tor[0].dl and tor[0].ll


def test_the_steel_door_canopy_and_the_ramp_have_their_loads_and_checks():
    """17 Dec «ทำสามชิ้นนี้ต่อ» — กันสาดเหล็กหน้าประตู: the front tube and the arms by ASD (0.6Fy, L/defl), the roof's
    live load and the wind's lift, the whole canopy down the wall onto the ground beam; ทางลาดผู้ใช้รถเข็น: its slab
    on the fill as a ground slab with its bars in the BOQ, the soil under it against the site's value, the walkway's
    live load by the building's use (ข้อ 11)."""
    from core import wanic_quantities as Q
    d = G.house_data("H1")
    d["floors"][0]["rooms"] = [r for r in d["floors"][0]["rooms"] if r["name"] != "ระเบียง"]
    assert B.canopy_spots(B.elements(d))
    res = C.analyse(d)
    can = [m for m in res["members"] if m.name.startswith("กันสาดหน้าประตู")]
    assert len(can) == 2 and all(m.ok and "ข้อ 11" in m.ll and m.dl for m in can)
    assert any(B.CANOPY_ARM in m.name for m in can)
    gb = [t for r in res["beam_runs"] if r["level"] == 0 for _ab, sp in r["segs"] for t, _v in sp.src
          if t.startswith("กันสาด")]
    assert len(gb) == 2
    p = G.house_data("DPT-384")
    res = C.analyse(p)
    ramp = [m for m in res["members"] if m.name.startswith("ทางลาดผู้ใช้รถเข็น")]
    assert len(ramp) == 1 and all(m.ok and "ข้อ 11" in m.ll and m.dl and "แรงกดดิน" in m.note for m in ramp)
    assert ramp[0].soil[0] < ramp[0].soil[1]
    assert any(f"{AC.BARS}@" in ln["desc"] and ln["qty"] > 0 for ln in Q.compute(p)["lines"])


def test_the_autodesign_gives_the_canopy_beam_closed_stirrups_for_its_torsion():
    """17 Dec: a concrete canopy on a roof beam with no slab behind it twists the beam — «แก้ให้ผ่าน» picks the
    lightest closed stirrup (or a deeper beam) that holds the torsion, and says so."""
    from core import wanic_autodesign as AD
    h = G.house_data("H1")
    h["cant_slabs"] = [{"level": 1, "x": 0.0, "y": 0.0, "w": 3.0, "dir": "-y", "L": 1.0}]
    assert [m for m in C.analyse(h)["members"] if getattr(m, "tor", None) and not m.ok]
    out = AD.design(h)
    assert not out["failing"]
    assert any("แรงบิด" in ln for ln in out["lines"])


def test_the_crematoria_and_the_bell_towers_take_no_ramp():
    """17 Dec «เว้นฌาปนสถาน หอระฆัง»: no wheelchair ramp, no ramp line in the advice, nothing in the BOQ for them —
    the other public buildings keep theirs."""
    from core import wanic_public_plans as PP
    from core import wanic_quantities as Q
    for code in PP.NO_RAMP:
        d = G.house_data(code)
        assert AC.plan(d) is None and not AC.checks(d, C.basis(d))
        assert not [x for x in G.access_lines(d) if x.startswith("ทางลาด")]
        assert not [ln for ln in Q.compute(d)["lines"] if "ทางลาด" in ln["desc"]]
    assert AC.plan(G.house_data("DPT-384"))


def test_the_canopy_beam_gets_torsion_side_bars_in_the_calc_the_cutting_list_and_the_boq():
    """24 Dec (owner «เริ่มทำข้อจำกัดทั้ง 5 เรื่อง»): Al of the torsion (ACI 318-99 11.6.3.7, the minimum 11.6.5.3) is
    checked against the beam's side bars «web»; the autodesign picks them; the cutting list and the BOQ count them."""
    from core import wanic_autodesign as AD
    from core import wanic_building as B
    from core import wanic_cutting as CU
    h = G.house_data("H1")
    h["cant_slabs"] = [{"level": 1, "x": 0.0, "y": 0.0, "w": 3.0, "dir": "-y", "L": 1.0}]
    tm = [m for m in C.analyse(h)["members"] if getattr(m, "tor", None)]
    assert tm and "Al" in tm[0].tor and "เหล็กข้าง" in tm[0].note
    out = AD.design(h)
    assert not out["failing"]
    lib = B.library_of(h)
    mk = [m for m in C.analyse(h)["members"] if getattr(m, "tor", None)][0].tor["mark"]
    assert lib[mk].get("web"), lib[mk]
    assert any("รับแรงบิด" in str(it) for it in CU.items(B.elements(h)))
    from core import wanic_quantities as Q
    before = dict(h, library={k: {kk: vv for kk, vv in v.items() if kk != "web"} for k, v in h["library"].items()})
    kg = lambda d: sum(ln["qty"] for ln in Q.compute(d)["lines"] if "เหล็ก" in ln["desc"] and ln["unit"] == "กก.")  # noqa: E731
    assert kg(h) > kg(before)


def test_the_cantilever_slab_dialog_reads_its_rows_and_adds_one_along_a_beam_line():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from core import wanic_beamload_view as BV
    h = G.house_data("H1")
    h["cant_slabs"] = [{"level": 1, "x": 0.0, "y": 0.0, "w": 3.0, "dir": "-y", "L": 1.0}]
    dlg = BV.CantSlabDialog(None, h)
    assert dlg.cant_slabs() == [{"level": 1, "x": 0.0, "y": 0.0, "w": 3.0, "dir": "-y", "L": 1.0}]
    dlg.add_from_pick()
    got = dlg.cant_slabs()
    assert len(got) == 2 and got[1]["w"] > 0 and got[1]["dir"] in ("+x", "+y")
    assert B_cs(h, got)


def B_cs(h, got):
    from core import wanic_building as B
    h = dict(h, cant_slabs=got)
    return len(B.cant_slabs(h)) == 2


def test_the_grid_line_beams_stiffen_the_lateral_frame_and_reach_the_cutting_list():
    """24 Dec: the beams on grid lines with no wall (17 Dec (4)) are members of the lateral frame and of the bar
    runs — GOV-RES-3 drifts more without them."""
    from core import wanic_building as B
    from core import wanic_cutting as CU
    from core import wanic_frame as F
    d = G.house_data("GOV-RES-3")
    E = B.elements(d)
    gb = [e for e in E["beams"] if e.get("grid_beam")]
    assert gb
    f = [3000.0] * len(F.frames(d, "X", [1.0] * 3)["delta"])
    with_ = F.frames(d, "X", f)["delta"][-1]
    orig = B.grid_beam_segments
    try:
        B.grid_beam_segments = lambda *a, **k: []
        without = F.frames(d, "X", f)["delta"][-1]
    finally:
        B.grid_beam_segments = orig
    assert with_ < 0.9 * without
    marks = {e["mark"] for e in gb}
    assert all(any(m in str(it) for it in CU.items(E)) for m in marks)
