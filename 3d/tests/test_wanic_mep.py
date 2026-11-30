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
