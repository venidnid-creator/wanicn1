# SPDX-License-Identifier: GPL-3.0-or-later
"""น้ำหนักเพิ่มบนคาน · คานยื่น · Checkload."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import wanic_building as B  # noqa: E402
from core import wanic_calc as C  # noqa: E402
from core import wanic_rc as R  # noqa: E402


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
