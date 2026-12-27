"""เจาะประตูออโต้ (owner 27 Dec): a porch whose steps lead up to a wall with no door gets a door into the room."""
from core import wanic_house_gallery as G


def _plan():
    return {"floors": [{"rooms": [
        {"id": "r1", "name": "ห้องนอน 1", "x": 0.0, "y": 2.0, "w": 3.0, "d": 3.5},
        {"id": "r2", "name": "ห้องนั่งเล่น", "x": 3.0, "y": 2.0, "w": 3.5, "d": 3.5},
        {"id": "r3", "name": "ห้องน้ำ", "x": 6.5, "y": 2.0, "w": 1.5, "d": 2.0},
        {"id": "p1", "name": "ชาน 1", "x": 0.0, "y": 0.0, "w": 2.5, "d": 2.0},
        {"id": "p2", "name": "ระเบียงหน้าบ้าน", "x": 3.0, "y": 0.0, "w": 3.5, "d": 2.0},
    ], "openings": [{"id": "o1", "type": "door", "x": 4.75, "y": 2.0, "style": "D1"}]}], "settings": {}}


def test_the_porch_without_a_door_gets_one_and_the_users_door_stays():
    d = _plan()
    assert G.porch_doors(d) == 1
    ops = d["floors"][0]["openings"]
    assert ops[0]["id"] == "o1" and ops[0]["x"] == 4.75
    new = ops[1]
    assert new["type"] == "door" and new.get("auto")
    assert abs(new["y"] - 2.0) < 1e-6 and 0.0 < new["x"] < 2.5        # porch 1 → bedroom 1
    assert G.porch_doors(d) == 0                                       # once only


def test_never_into_a_bathroom():
    d = {"floors": [{"rooms": [
        {"id": "r3", "name": "ห้องน้ำ", "x": 0.0, "y": 2.0, "w": 2.0, "d": 2.0},
        {"id": "p1", "name": "ชาน", "x": 0.0, "y": 0.0, "w": 2.0, "d": 2.0}]}], "settings": {}}
    assert G.porch_doors(d) == 0


def test_a_public_design_is_left_as_its_drawing():
    d = G.house_data("DPT-447")
    n = len(d["floors"][0].get("openings") or [])
    assert G.porch_doors(d) == 0
    assert len(d["floors"][0].get("openings") or []) == n


def test_the_cabin_porch_steps_lead_to_a_door():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-001")
    assert G.porch_doors(d) == 1
    new = d["floors"][0]["openings"][-1]
    assert new["type"] == "door" and abs(new["y"] - 1.5) < 1e-6
