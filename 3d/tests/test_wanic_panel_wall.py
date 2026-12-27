"""The consumer unit hangs on a wall (owner 27 Dec «จุดนี้คืออะไร เก็บเข้ามุม หรือ เสาให้เรียบร้อย»): never on the
open front of a carport or porch, in the air beside a column."""
from core import wanic_house_gallery as G, wanic_building as B, wanic_mep as M


def _spot(d):
    E = B.elements(d)
    sp = M.panel_spot(E, M.plan(d, E))
    rm, k = sp["rec"]["room"], sp["rec"]["floor"]
    return E, sp, rm, k


def test_panel_not_on_open_carport():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008")
    d["floors"][0]["openings"] = []                          # no door drawn yet
    d["floors"][0]["rooms"].insert(0, {"name": "ที่จอดรถ", "x": 6.2, "y": 0.0, "w": 4.0, "d": 5.0})
    E, sp, rm, k = _spot(d)
    assert rm["name"] != "ที่จอดรถ"
    for dx in (-0.2, 0.0, 0.2):
        assert M.has_wall(E, k, sp["x"] + dx, float(rm["y"]), tol=0.02)


def test_panel_by_the_door_as_before():
    E, sp, rm, k = _spot(G.house_data("WANICNSURVEY-CABIN1L-1-008"))
    assert rm["name"] == "ห้องนอนใหญ่" and abs(sp["x"] - 3.3) < 0.06
