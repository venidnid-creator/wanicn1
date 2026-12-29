"""No column in a stair's flight (owner 27 Dec «เสาวางกลางบันไดไม่ถูกต้อง ขยับบันได หรือ ย้ายเสา หากไม่ได้ ให้เอาเสาออก»)."""
from core import wanic_house_gallery as G, wanic_building as B


def _in_flights(d):
    E = B.elements(d)
    s, bad = E["settings"], []
    for k, f in enumerate(E["floors"]):
        for st in f.get("stairs") or []:
            for b in B.stair_flight_boxes(st, s):
                for c in E["columns"]:
                    if b[0] + 0.05 < c["x"] < b[2] - 0.05 and b[1] + 0.05 < c["y"] < b[3] - 0.05 \
                            and c["z0"] < (k + 1) * E["H"] and c["z1"] > k * E["H"]:
                        bad.append((k, c["x"], c["y"]))
    return E, bad


def test_cafe_stair_clear_of_columns_and_beams():
    d = G.house_data("BIZ-CAFE-4")
    E, bad = _in_flights(d)
    assert bad == []
    fb = B.stair_flight_boxes(d["floors"][0]["stairs"][0], E["settings"])
    for bm in E["beams"]:
        if bm["level"] < 1:
            continue
        mx = (bm["p0"][0] + bm["p1"][0]) / 2
        my = (bm["p0"][1] + bm["p1"][1]) / 2
        assert not any(f[0] + 0.1 < mx < f[2] - 0.1 and f[1] + 0.1 < my < f[3] - 0.1 for f in fb)


def test_inside_column_in_a_flight_is_taken_out():
    d = G.house_data("BIZ-CAFE-4")
    d["floors"][0]["stairs"][0]["x"] = 5.4          # a stair moved by hand onto the kitchen's column line
    E, bad = _in_flights(d)
    assert bad == []
    # the kitchen / bathroom corner (the café's stair room 2.50 m wide since 29 Dec: 1.20 m flights, ข้อ 24)
    assert (6.2, 5.45) not in {(c["x"], c["y"]) for c in E["columns"]}
    assert (6.2, 5.45) in {(c["x"], c["y"]) for c in B.elements(G.house_data("BIZ-CAFE-4"))["columns"]}
