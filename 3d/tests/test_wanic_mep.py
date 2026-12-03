# SPDX-License-Identifier: GPL-3.0-or-later
"""ระบบไฟฟ้า/เครื่องกล: where the units hang."""
import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")



def test_the_ac_hangs_clear_of_the_windows():
    """owner 30 Nov: «ชุดวางอุปกรณ์ ให้จัดใหม่ไม่ให้วางในทางประตู หรือหน้าต่าง» — one spot for the
    3-D, the EE and the M sheets, off every opening of its wall."""
    from core import wanic_building as B
    from core import wanic_mep as MEP
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.8, d=4.8)]
    d["floors"][0]["openings"] = [dict(id="o1", type="window", style="W1", x=0, y=2.4, w=1.2, h=1.1, sill=0.9),
                                  dict(id="o2", type="window", style="W1", x=4.8, y=2.4, w=1.2, h=1.1, sill=0.9),
                                  dict(id="o3", type="window", style="W1", x=2.4, y=0, w=1.2, h=1.1, sill=0.9),
                                  dict(id="o4", type="door", style="D1", x=2.4, y=4.8, w=0.9, h=2.0)]
    E = B.elements(d)
    rec = next(r for r in MEP.plan({}, E) if r["ac"])
    wl = rec["ac_wall"]
    x, y = MEP.ac_point(E, wl)
    for sd, op in B._openings_on(wl["p0"], wl["p1"], wl["openings"]):
        assert abs(math.dist((x, y), (float(op["x"]), float(op["y"])))) >= 0.6 + 0.42 - 1e-6


def test_points_placed_on_the_drawing_are_the_rooms_own():
    """Owner, 3 Dec (PDF import, item 1): lights, switches, sockets, the AC and the consumer unit placed where
    the drawing has them — counted, modelled, wired and billed as placed; a kind not placed stays automatic."""
    from core import wanic_building as B
    from core import wanic_mep as M
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.0, d=4.0)]
    d["floors"][0]["openings"] = [dict(id="o1", type="door", style="D1", x=2.0, y=0.0, w=0.9, h=2.0)]
    auto = M.plan(d)[0]
    d["floors"][0]["elec"] = [{"type": "light", "x": 1.0, "y": 1.0}, {"type": "light", "x": 3.0, "y": 3.0},
                              {"type": "light", "x": 3.0, "y": 1.0}, {"type": "outlet", "x": 3.95, "y": 2.0},
                              {"type": "panel", "x": 0.6, "y": 0.0}, {"type": "ac", "x": 2.0, "y": 3.95}]
    E = B.elements(d)
    rec = M.plan(d, E)[0]
    assert rec["lights"] == 3 and rec["outlets"] == 1 and rec["switches"] == auto["switches"] and rec["ac"]
    assert sorted(M.lamp_points(E, rec)) == sorted([(1.0, 1.0), (3.0, 3.0), (3.0, 1.0)])
    outs = [dv for dv in M.room_devices(E, rec) if dv["kind"] == "outlet"]
    assert len(outs) == 1 and outs[0]["n"] == (-1, 0)                  # on the east wall, facing in
    assert abs(M.panel_spot(E, [rec])["x"] - 0.6) < 0.3
