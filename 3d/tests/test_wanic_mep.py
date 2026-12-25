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


def test_a_lamp_drawn_over_the_stair_opening_moves_to_the_ceiling_beside_it():
    """ค1 (owner, 3 Dec): no lamp hangs in the stair's opening, even one placed on the imported drawing."""
    from core import wanic_building as B_
    from core import wanic_mep as M_
    from core import wanic_rc as R_
    from core import wanic_stair_auto as SA
    d = B_.default_data()
    R_.apply_grid(d, [4.0, 4.0], [4.0, 3.0], 2)
    st, _r = SA.design(d)
    SA.apply(d, st)
    E = B_.elements(d)
    hx0, hy0, hx1, hy1 = B_.holes_by_floor(E)[1][0]
    cx, cy = (hx0 + hx1) / 2, (hy0 + hy1) / 2
    d["floors"][0].setdefault("elec", []).append({"type": "light", "x": cx, "y": cy})
    E = B_.elements(d)
    recs = [r for r in M_.plan(d, E) if r["floor"] == 0 and any(el["type"] == "light" for el in r.get("placed") or [])]
    assert recs
    for rec in recs:
        for px, py in M_.lamp_points(E, rec):
            assert not (hx0 - 0.3 < px < hx1 + 0.3 and hy0 - 0.3 < py < hy1 + 0.3)


def test_the_outdoor_unit_is_never_on_the_front():
    """Owner, 25 Dec «แอร์ต้องอยู่ด้านข้าง โชว์หน้าบ้าน ต้องสวย»: a side wall, or the wall under the car port."""
    from core import wanic_house_catalog as HC, wanic_house_gallery as HG, wanic_building as B
    for code in ("WANICNSURVEY-MINIMAL-1-003", "WANICNSURVEY-MINIMAL-1-057"):
        e = HC.catalog()[code]
        gs = B.build(HG.house_data(code, e["style"], e["roof"]))[0]
        outs = [g for g in gs if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "ac_out"]
        assert outs, code
        for g in outs:
            assert min(v.position.y() for v in g.mesh.vertices) > -0.05, (code, g.name)
