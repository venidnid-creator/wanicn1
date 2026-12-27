"""A lean-to over an L (owner 27 Dec «ยื่นออกมารับ เฉพาะจุดที่วงกลม เพื่อให้สมดุลกัน ไม่ใช่ยื่นออกมาจนสุดมุม»): the open
corner stays open, but the house's rafter runs on under the next part's side barge and carries it — one long
rafter, never a short one hanging on the purlins — and the calc checks that longer cantilever."""
from core import wanic_house_gallery as G, wanic_building as B, wanic_calc as C


def _house():
    d = G.house_data("WANICNSURVEY-CABIN1L-1-008", mirror=True)
    d["settings"]["rafter_sp"] = 1.2
    d["settings"]["purlin_sp"] = 0.8
    return d


def test_corner_stays_open_rafter_under_barge():
    r = B.roof_lines(_house())
    assert len(r["rects"]) == 2                              # the L keeps its open corner
    notch = [b for b in r["barge"] if abs(b[0][0] - 2.3) < 0.05]
    assert notch
    under = [a for a in r["rafter"] if abs(a[0][0] - 2.35) < 0.05]
    assert len(under) == 1
    ys = sorted(p[1] for p in under[0])
    assert ys[0] < -0.7 and ys[1] > 7.2                      # front eave to back eave in one piece
    assert not [a for a in r["rafter"] if a[0][0] < 2.3 and min(p[1] for p in a) < 0.6]   # nothing past it


def test_notch_cantilever_in_the_calc():
    d = _house()
    info = C.shed_info(B.settings_of(d), d["floors"][0]["rooms"])
    assert abs(info["notch"] - 1.5) < 0.11
    raf = [m for m in C.analyse(d)["members"] if m.name.startswith("จันทัน C") and " — " not in m.name]
    assert raf and "ชายคายื่น 2.3" in raf[0].demand


def test_plain_rectangle_no_notch():
    d = _house()
    assert C.shed_info(B.settings_of(d), [{"x": 0, "y": 0, "w": 6, "d": 5}])["notch"] == 0.0
