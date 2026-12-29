# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Gable trusses on the walls and symmetric; ทรงไทย, จั่วซ้อน; timber frames."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B
from core import wanic_partprice as PP


def _data(roof, **kw):
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4),
                               dict(name="ห้องนั่งเล่น", x=4, y=0, w=4, d=4)]
    d["settings"].update(roof=roof, pitch=35.0, overhang=1.0, **kw)
    return d


def test_gable_trusses_stand_on_the_walls_not_out_on_the_overhang():
    L = B.roof_lines(_data("gable"))
    xs = sorted({round(p[0][0], 3) for p in L["post"]})
    assert xs[0] == 0.0 and xs[-1] == 8.0         # the gable walls, none out at -1.0 / 9.0
    ties = {round(seg[0][0], 3) for seg in L["tie"]}
    assert min(ties) >= 0.0 and max(ties) <= 8.0


def test_each_truss_is_symmetric_about_the_ridge():
    L = B.roof_lines(_data("gable"))
    yc = 2.0
    for x in (0.0, 4.0, 8.0):
        st = sorted(round(m[0][1] - yc, 3) for m in L["strut"] if abs(m[0][0] - x) < 1e-6)
        assert st == sorted(-v for v in st) and st
        br = sorted(round(m[1][1] - yc, 3) for m in L["brace"] if abs(m[0][0] - x) < 1e-6)
        assert br == sorted(-v for v in br)


def test_thai_roof_is_steep_with_a_skirt_each_side():
    L = B.roof_lines(_data("thai"))
    top = max(p[2] for poly in L["skin"] for p in poly)
    g = B.roof_lines(_data("gable"))
    assert top > max(p[2] for poly in g["skin"] for p in poly)      # steeper
    low = min(p[2] for poly in L["skin"] for p in poly)
    assert low < min(p[2] for poly in g["skin"] for p in poly) + 0.5
    assert len(L["skin"]) >= 4                                        # 2 slopes + 2 skirts


def test_double_gable_adds_a_lower_front_gable_running_the_same_way():
    L = B.roof_lines(_data("double"))
    ridges = sorted(L["ridge"], key=lambda r: -r[0][2])
    assert len(ridges) >= 2
    main, front = ridges[0], ridges[-1]
    assert front[0][2] < main[0][2]
    assert abs(front[0][1] - front[1][1]) < 1e-6                      # along x, like the main ridge
    assert min(front[0][0], front[1][0]) < -1.0                       # out in front of the gable


def test_timber_frame_members_are_timber_and_priced_by_volume():
    d = _data("gable", **B.TIMBER_FRAME)
    groups, _c = B.build(d, ("roof",))
    raft = next(g for g in groups if g.ext[B.EXT_KEY]["kind"] == "rafter")
    rows = dict(map(tuple, raft.ext[B.EXT_KEY]["info"]))
    assert "ไม้" in rows["หน้าตัด"] and "โครงหลังคาไม้" in rows["ชนิด"]
    assert PP._qty(raft, "rafter", raft.ext[B.EXT_KEY]["info"])[0] == "timber"
    assert all(B.is_timber(v) for v in B.TIMBER_FRAME.values())


def test_a_separate_lower_building_gets_its_own_roof():
    """owner 27 Nov: «กรณีสร้างอาคารแยก แล้วโครงหลังคาไม่สร้างตาม» — a one-storey room beside a
    two-storey building is roofed at its own height."""
    import copy as _c
    from core import wanic_building as B
    d = B.default_data()
    main = [dict(name="a", x=0, y=0, w=5, d=4), dict(name="b", x=5, y=0, w=5, d=4)]
    f0 = _c.deepcopy(d["floors"][0])
    f0["rooms"] = main + [dict(name="c", x=14, y=0, w=5, d=4)]
    f1 = _c.deepcopy(d["floors"][0])
    f1["rooms"] = _c.deepcopy(main)
    d["floors"] = [f0, f1]
    d["settings"]["roof"] = "hip"
    assert [(len(r), n) for r, n in B.roof_zones(d)] == [(2, 2), (1, 1)]
    L = B.roof_lines(d)
    assert (14.0, 0.0, 19.0, 4.0) in L["rects"]
    H = float(B.settings_of(d)["floor_h"])
    assert any(abs(h[2] - H) < 1e-6 for h in L["heads"]) and any(abs(h[2] - 2 * H) < 1e-6 for h in L["heads"])
    assert min(p[2] for seg in L["rafter"] for p in seg if 14 <= p[0] <= 19) < 2 * H


def test_the_soffit_of_each_roof_part_at_its_own_eave():
    """owner 27 Nov: «ปรับฝ้าภายนอกใหม่» — a lower separate building has its soffit under its own
    eave, not hanging at the other roof's level; none inside the taller building's walls."""
    import copy as _c
    from core import wanic_building as B
    d = B.default_data()
    main = [dict(name="a", x=0, y=0, w=5, d=4), dict(name="b", x=5, y=0, w=5, d=4)]
    f0 = _c.deepcopy(d["floors"][0])
    f0["rooms"] = main + [dict(name="c", x=14, y=0, w=5, d=4)]
    f1 = _c.deepcopy(d["floors"][0])
    f1["rooms"] = _c.deepcopy(main)
    d["floors"] = [f0, f1]
    d["settings"]["roof"] = "hip"
    parts = B.soffit_parts(d)
    assert len(parts) == 2
    (hi_cells, z_hi), (lo_cells, z_lo) = sorted(parts, key=lambda p: -p[1])
    H = float(B.settings_of(d)["floor_h"])
    assert z_hi > z_lo + H * 0.8
    assert all(c[0] >= 13 for c in lo_cells) and all(c[2] <= 11 for c in hi_cells)


def test_a_lean_to_drains_to_the_chosen_side_in_one_plane():
    """owner 27 Nov: «น้ำฝนจะต้องไหลออกไปด้านหลังอาคาร ด้านข้างซ้าย ด้านข้างขวา»."""
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=5, d=4), dict(name="b", x=5, y=0, w=5, d=4),
                               dict(name="c", x=0, y=4, w=5, d=4)]
    d["settings"]["roof"] = "shed"
    for drain, axis, low_at_max in (("back", 1, True), ("front", 1, False), ("left", 0, False),
                                    ("right", 0, True)):
        d["settings"]["shed_drain"] = drain
        L = B.roof_lines(d)
        pts = [p for poly in L["skin"] for p in poly]
        lo = min(pts, key=lambda p: p[2])
        hi = max(pts, key=lambda p: p[2])
        assert (lo[axis] > hi[axis]) == low_at_max, drain
        # one plane: z is a function of that axis alone
        k = (hi[2] - lo[2]) / (hi[axis] - lo[axis])
        assert all(abs(p[2] - (lo[2] + k * (p[axis] - lo[axis]))) < 1e-6 for p in pts), drain


def _l_plan(roof):
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4.0, d=4.0),
                               dict(id="r2", name="ห้องนอน 2", x=4.0, y=0, w=4.0, d=4.0),
                               dict(id="r3", name="ห้องนั่งเล่น", x=0, y=4.0, w=8.0, d=4.0),
                               dict(id="r4", name="ระเบียง", x=8.0, y=4.0, w=3.0, d=4.0)]
    d["settings"].update(roof=roof, pitch=10.0 if roof == "thai" else 30.0, overhang=1.0)
    return d


def test_thai_skirts_all_round_within_a_metre_and_every_gable_boarded():
    """Owner, 2 Dec: ปีกนกไม่เกิน 1 ม. · หลังคายื่นรับด้านหน้า-หลังจั่ว · แผ่นกันน้ำปิดจั่วพร้อมโครง."""
    from core import wanic_building as B
    d = _l_plan("thai")
    s = B.settings_of(d)
    assert s["pitch"] >= B.THAI_PITCH
    L = B.roof_lines(d)
    xs = [q[0] for p in L["skin"] for q in p]
    assert min(xs) >= -B.SKIRT_MAX - 1e-6                 # the gable-end skirt, no more than 1 m out
    assert any(all(q[0] < -0.3 for q in p) for p in L["skin"])
    assert len(B.gable_cladding(L, s)) == 3                # both main gables and the porch's


def test_double_gable_has_one_front_gable_and_all_gables_boarded():
    from core import wanic_building as B
    d = _l_plan("double")
    s = B.settings_of(d)
    L = B.roof_lines(d)
    cl = B.gable_cladding(L, s)
    assert len(cl) == 4 and all(c["area"] > 1.0 for c in cl)


def test_shed_is_locked_at_ten_degrees_and_closed_over_the_porch():
    from core import wanic_building as B
    d = _l_plan("shed")
    assert B.settings_of(d)["pitch"] <= B.SHED_MAX_PITCH
    assert any(i.get("open_side") for i in B.gable_infill(d))


def _manila_L():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=4, w=4, d=4), dict(name="ห้องนอน 2", x=4, y=4, w=4, d=4),
                               dict(name="ห้องนั่งเล่น", x=8, y=4, w=4, d=4), dict(name="ระเบียง", x=0, y=0, w=4, d=4)]
    d["settings"].update(roof="manila", pitch=45.0, overhang=0.5, tile="R7")
    return d


def test_manila_L_has_no_small_gable_inside_the_other_wing():
    """Owner, 3 Dec «หลังคาทรงนี้ช่วยตัดส่วนที่เกิดออก»: the corner where two wings overlap is hipped."""
    L = B.roof_lines(_manila_L())
    boxes = [(r[0] - 0.5, r[1] - 0.5, r[2] + 0.5, r[3] + 0.5) for r in L["rects"]]
    assert len(L["gable"]) == 2                       # the two free ends only
    for tri in L["gable"]:
        ax, ay = tri[2][0], tri[2][1]
        assert sum(b[0] - 1e-6 <= ax <= b[2] + 1e-6 and b[1] - 1e-6 <= ay <= b[3] + 1e-6 for b in boxes) == 1


def test_manila_ridge_reaches_the_gable_apex_and_the_caps_meet_on_a_mitre():
    """«เติมส่วนนี้ให้เต็มชุด · จัดรูปให้เข้าเหลี่ยมสวยงามทุกจุด»."""
    import math
    L = B.roof_lines(_manila_L())
    ends = [p for a, b in L["ridge"] for p in (a, b)]
    for tri in L["gable"]:
        assert any(math.dist(tri[2], p) < 1e-6 for p in ends)
    kinds = [k for k, _p, _n in B.cap_specials(L)]
    assert "verge_end" not in kinds                  # no end piece lying on a hip
    feet = [min(seg, key=lambda q: q[2]) for seg in L["barge"]]
    mit = B.cap_mitres(L)
    assert len(mit) == len(feet) == 4
    from core import wanic_roofclip as RC
    assert RC.accessories(L)["verge_end"] == 0


def _nordic_L():
    d = _manila_L()
    d["settings"].update(roof="nordic", overhang=0.15)
    return d


def test_cap_end_pieces_close_their_own_cap_along_its_line():
    """Owner, 3 Dec «หลังคาทรงนี้แก้ไข ให้วัสดุ ถูกที่สวยงาม ปลายๆ ทุกอันครับ»: the verge foot (ปิดชาย) and the
    ridge's gable end (ปิดจั่ว) are noses on their own cap, pointing out along it — no flat dome across the
    slope, nothing behind the end, no wider than the cap."""
    import math
    from PySide6.QtGui import QVector3D
    L = B.roof_lines(_nordic_L())
    specials = B.cap_specials(L)
    assert {k for k, _p, _n in specials} >= {"verge_end", "gable_end"}
    r = 0.13 * 1.07
    for kind, pt, name in specials:
        far = B._end_line(L, kind, pt)
        assert far is not None, kind                       # every end piece knows its cap
        g = B.cap_end(pt, far, r, (0.2, 0.3, 0.4), name, 0.05)
        _a, _b, t, side, up = B._frame_of([far, pt])
        c = QVector3D(*pt) + up * 0.05
        for f in g.mesh.faces:
            for v in f.vertices:
                p = getattr(v, "position", v)
                assert QVector3D.dotProduct(p - c, t) >= -1e-6           # only out past the end
                assert (p - c).length() <= r + 1e-6
        assert math.isclose(QVector3D.dotProduct(t, QVector3D(*far) - QVector3D(*pt)),
                            -(QVector3D(*far) - QVector3D(*pt)).length(), rel_tol=1e-6)


def test_verge_caps_meet_on_a_plumb_mitre_and_the_gable_shows_no_plate():
    L = B.roof_lines(_nordic_L())
    mit = B.verge_mitres(L)
    assert len(mit) == 3                                    # one at each gable's apex
    for _p, n in mit:
        assert abs(n[2]) < 1e-6                             # a plumb plane between the two verges
    s = B.settings_of(_nordic_L())
    apex = [j for j in B.fish_joints(L, s) if len(j) > 5 and j[5] == "apex"]
    outer = [j for j in apex if j[6] is not None]
    if B.gable_barge_only(s):
        # owner 29 Dec: an open gable has no rafter at its edge (the barge board closes the purlins) — no plate
        assert outer == []
        return
    assert len(outer) == 3                                  # the apex joint of each of the 3 gables
    for x, y, _z, (ux, uy), half, _k, side in outer:
        # the plate's side of the rafter is the roof's side: a step that way is under the roof
        px, py = x + (-uy) * side * 0.5, y + ux * side * 0.5
        assert any(r[0] - 0.2 <= px <= r[2] + 0.2 and r[1] - 0.2 <= py <= r[3] + 0.2 for r in L["rects"])


def test_double_gable_front_comes_down_to_the_eave_on_plates_and_a_tie():
    """Owner, 3 Dec «หลังคาลงให้เต็ม มีเหล็กอะเส หรือ ขื่อรองรับ มีฝ้า ภายนอก»."""
    d = _manila_L()
    d["settings"].update(roof="double", overhang=0.5)
    L = B.roof_lines(d)
    assert len(L["front_rects"]) == 1
    eave_z = {round(a[2], 3) for a, b in L["eave"]}
    assert len(eave_z) == 1                                 # the front gable's eave is the main eave
    fx0, fy0, fx1, fy1 = L["front_rects"][0][:4]
    on = lambda p: fx0 - 0.7 <= p[0] <= fx1 + 0.7 and fy0 - 0.7 <= p[1] <= fy1 + 0.7   # noqa: E731
    assert any(on(a) and on(b) for a, b in L["tie"])
    assert sum(on(a) and on(b) for a, b in L["plate"]) >= 2
