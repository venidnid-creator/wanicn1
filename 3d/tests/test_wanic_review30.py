"""Owner's screenshots of 29 Dec (บ้านผู้ประสบภัย แบบที่ 2 and every model): fittings inside their walls, the front
door, the gable's barge board in place of its edge rafter with fascia at both corners, pipes round the structure."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_catalog as CAT          # noqa: E402
from core import wanic_house_gallery as HG     # noqa: E402
from core import wanic_mep as M                # noqa: E402
from core import wanic_relief_plans as RP      # noqa: E402
from core import wanic_building as B           # noqa: E402


def test_small_bathroom_fittings_stay_inside():
    for w, d in ((1.2, 1.5), (1.5, 1.2), (1.2, 1.8), (1.5, 2.0), (2.0, 2.5)):
        for ops in ((), [("door", w / 2, d, 0.7)], [("door", 0.0, d / 2, 0.7), ("window", w / 2, 0.0, 0.6)]):
            for code, x, y, _dr in CAT.bathroom_layout(w, d, ops=ops):
                assert -1e-6 <= x <= w + 1e-6 and -1e-6 <= y <= d + 1e-6, (w, d, code, x, y)
                h = CAT._HALF.get(code, 0.0)
                if code in ("WC1", "LV", "SH", "RSH"):
                    assert min(x, w - x, y, d - y) >= min(h, w / 2, d / 2) - 1e-6 or \
                        min(x, w - x) >= h - 1e-6 or min(y, d - y) >= h - 1e-6, (w, d, code, x, y)


def test_every_relief_house_has_an_outside_door():
    for code in RP.LAYOUTS:
        f = HG.house_data(code)["floors"][0]
        rs = f["rooms"]
        X0, X1 = min(r["x"] for r in rs), max(r["x"] + r["w"] for r in rs)
        Y0, Y1 = min(r["y"] for r in rs), max(r["y"] + r["d"] for r in rs)
        outs = [o for o in f["openings"] if o["type"] == "door" and
                (min(abs(o["x"] - X0), abs(o["x"] - X1)) < 0.01 or min(abs(o["y"] - Y0), abs(o["y"] - Y1)) < 0.01
                 or any(r["name"] == "ระเบียง" and r["x"] - 0.01 <= o["x"] <= r["x"] + r["w"] + 0.01 and
                        r["y"] - 0.01 <= o["y"] <= r["y"] + r["d"] + 0.01 for r in rs))]
        assert outs, code


def test_relief_type_2_front_door_where_the_steps_are():
    f = HG.house_data("REL-300-2")["floors"][0]
    assert any(o["type"] == "door" and abs(o["y"]) < 0.01 for o in f["openings"])


def test_gable_edge_is_a_barge_board_not_a_rafter():
    d = HG.house_data("REL-300-2")
    s = B.settings_of(d)
    assert s["fascia"] and B.gable_barge_only(s)
    lines = B.roof_lines(d)
    lines = lines[0] if isinstance(lines, tuple) else lines
    raf = lines.get("rafter") if isinstance(lines, dict) else None
    if raf is None:
        return
    xs = [p[0] for seg in raf for p in seg]
    rs = d["floors"][0]["rooms"]
    x_edge = max(r["x"] + r["w"] for r in rs) + float(s["overhang"])
    assert all(abs(x - x_edge) > 0.02 for x in xs)
    assert lines.get("barge")


def test_pipe_goes_round_a_column_with_elbows():
    box = (1.9, -0.1, -1.0, 2.1, 0.1, 1.0)
    legs = M.round_structure([((0.0, 0.0, 0.0), (4.0, 0.0, -0.04))], 100.0, [box])
    assert len(legs) == 5
    assert not any(M._leg_box_hit(a, b, box, 0.05) for a, b in legs)
    assert legs[-1][1] == (4.0, 0.0, -0.04) and legs[0][0] == (0.0, 0.0, 0.0)
    zs = [a[2] for a, _b in legs] + [legs[-1][1][2]]
    assert all(z1 <= z0 + 1e-9 for z0, z1 in zip(zs, zs[1:]))          # a drain still falls


def test_inner_porch_roof_laps_over_the_outer():
    """Image 545 (28 Dec): two porch roofs that meet — the inner one sits above, its rain onto the outer one."""
    from core import wanic_minimal as MN
    d = HG.house_data("H1", style="mwood")
    f = d["floors"][0]
    f["rooms"].append(dict(f["rooms"][0], id="px2", x=4.0, y=0.0, w=1.2, d=1.5))
    ps = [p for p in MN.pieces(d) if p["kind"] == "porch_roof"]
    assert len(ps) == 2
    a, b = ps
    ba, bb = MN._plan_box(a), MN._plan_box(b)
    ox0, oy0, ox1, oy1 = max(ba[0], bb[0]), max(ba[1], bb[1]), min(ba[2], bb[2]), min(ba[3], bb[3])
    assert ox1 > ox0 and oy1 > oy0
    inner = next(p for p in ps if p.get("lift"))
    outer = a if inner is b else b
    for x in (ox0, ox1):
        for y in (oy0, oy1):
            assert MN._sheet_z(inner, x, y) - MN.SHEET_T >= MN._sheet_z(outer, x, y) + MN.LAP_CLEAR - 1e-6
    assert inner["lift"] < 0.15                         # just over it, not a storey up
