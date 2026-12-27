"""Two column lines a few cm apart become one (owner 27 Dec: grid 2 and 3 0.10 m apart, two rows of footings)."""
from core import wanic_building as B
from core import wanic_house_gallery as G


def _plan():
    return {"floors": [{"rooms": [
        {"id": "a", "name": "ห้องนอน", "x": 0.0, "y": 0.0, "w": 3.1, "d": 3.0},
        {"id": "b", "name": "ห้องนั่งเล่น", "x": 3.2, "y": 0.0, "w": 3.0, "d": 3.0},
        {"id": "c", "name": "ห้องครัว", "x": 3.2, "y": 3.0, "w": 3.0, "d": 3.0},
        {"id": "e", "name": "ห้องน้ำ", "x": 0.0, "y": 3.0, "w": 3.2, "d": 3.0},
    ], "openings": [{"id": "o", "type": "door", "x": 3.1, "y": 1.5, "style": "D1"}]}], "settings": {}}


def test_close_lines_become_one_and_the_rooms_follow():
    d = _plan()
    mv = B.merge_close_lines(d)
    assert mv == [("x", 3.1, 3.2)]
    a, b = d["floors"][0]["rooms"][:2]
    assert abs(a["x"] + a["w"] - 3.2) < 1e-9 and abs(b["x"] - 3.2) < 1e-9
    assert abs(d["floors"][0]["openings"][0]["x"] - 3.2) < 1e-9
    E = B.elements(d)
    xs = sorted({round(f["x"], 3) for f in E["footings"]})
    assert all(q - p >= 0.25 for p, q in zip(xs, xs[1:])), xs
    assert B.merge_close_lines(d) == []


def test_the_cabin_porch_lines_up_and_a_public_design_stays():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    assert B.merge_close_lines(d)
    d2 = G.house_data("DPT-463")
    assert B.merge_close_lines(d2) == []
