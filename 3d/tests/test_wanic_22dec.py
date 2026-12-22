"""Owner 22 Dec: «ทางขึ้นบันไดยังไม่เจาะพื้น» (the finishes over a stair opening), «ท่อปะปา และท่อน้ำทิ้ง …
ไม่ขวางทางเดิน และห้องใช้สอย» (pipes up through a storey hug a wall), and «เลือกทั้งหมด … อัปเดตโมเดล» brings
everything to pass (the car port's column, the roof members — none lost under the stair row)."""
import math

from core import wanic_building as B
from core import wanic_calc as C
from core import wanic_carport as CP
from core import wanic_fail_view as FV
from core import wanic_house_gallery as G
from core import wanic_mep as M
from core import wanic_rc as R
from core import wanic_tiling as T


def _in_well(E, groups):
    H, n = E["H"], 0
    for k, hs in B.holes_by_floor(E).items():
        for g in groups:
            for f in g.mesh.faces:
                c = f.centroid()
                n += sum(1 for x0, y0, x1, y1 in hs
                         if x0 + 0.03 < c.x() < x1 - 0.03 and y0 + 0.03 < c.y() < y1 - 0.03 and abs(c.z() - k * H) < 0.15)
    return n


def test_no_screed_or_tiles_over_a_stair_opening():
    d = G.house_data("DPT-400")
    E = B.elements(d)
    assert B.holes_by_floor(E)
    groups = [g for g, _k in T.members(E)]
    assert groups and _in_well(E, groups) == 0


def _pipes(code):
    cap = []
    orig = M._pipes_group

    def spy(Bm, legs, *a, **kw):
        cap.append(list(legs))
        return orig(Bm, legs, *a, **kw)
    M._pipes_group = spy
    try:
        d = G.house_data(code)
        E = B.elements(d)
        M.members(d, E)
    finally:
        M._pipes_group = orig
    return E, cap


def test_pipes_up_through_a_storey_stand_against_a_wall():
    E, cap = _pipes("GOV-RES-3")
    H = E["H"]
    seen = 0
    for legs in cap:
        for a, b in legs:
            if math.hypot(a[0] - b[0], a[1] - b[1]) > 1e-3:
                continue
            z0, z1 = sorted((a[2], b[2]))
            for k in range(E["n"]):
                if z0 < k * H + 0.3 and z1 > k * H + 2.0 and B.room_at(E["floors"][k]["rooms"], a[0], a[1]):
                    seen += 1
                    dw = min(M._seg_dist(a[0], a[1], w["p0"], w["p1"]) for w in E["walls"] if w["floor"] == k)
                    assert dw <= M.WALL_HUG_MAX + 1e-6, (k, a, dw)
    assert seen


def test_wall_spot_keeps_clear_of_doors_and_hugs_every_storey():
    d = G.house_data("DPT-400")
    E = B.elements(d)
    p = M.wall_spot(E, 6.0, 6.0, [0])
    assert p is not None
    ds = [M._seg_dist(p[0], p[1], w["p0"], w["p1"]) for w in E["walls"] if w["floor"] == 0]
    assert M.WALL_HUG - 0.03 <= min(ds) <= M.WALL_HUG_MAX
    for o in E["openings"]:
        if o["floor"] == 0 and o["type"] != "window":
            assert math.hypot(p[0] - o["op"]["x"], p[1] - o["op"]["y"]) >= float(o["w"]) / 2 + 0.15 - 1e-6


def _windy_carport():
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 1)
    d["settings"]["carport"] = "3"
    d.setdefault("calc", {})["wind"] = 120
    return d


def test_carport_column_sizes_up_until_it_passes():
    d = _windy_carport()
    bad = [m for m in CP.checks(d, C.basis(d)) if m.name.startswith("เสาโรงจอดรถ")]
    assert bad and bad[0].ratio > 1.0                     # □ 100×100×3.2 at 113 %
    trial, rows = FV.proposals(d)
    keys = [r["key"] for r in rows]
    assert FV.CARPORT_COL in keys
    FV.apply_chosen(d, trial, keys)
    assert tuple(CP.col(d)) != CP.COL
    L = CP.layout(d)
    assert L["col_lbl"] in L["frame_text"].replace("เสาเหล็กกล่อง ", "เสาเหล็กกล่อง □ ")
    assert not [m for m in C.analyse(d)["members"] if not m.ok]


def test_select_all_rows_keep_roof_and_notes_out_of_the_stair_row():
    d = _windy_carport()
    trial, rows = FV.proposals(d)
    stair = [r for r in rows if r["key"] == FV.STAIRS]
    assert all(r["change"].startswith("บันได") for r in stair)
    roof = [r for r in rows if str(r["key"]).startswith(FV.ROOF)]
    assert roof
    FV.apply_chosen(d, trial, [r["key"] for r in rows])
    for r in roof:
        k = r["key"][len(FV.ROOF):]
        assert d["settings"][k] == trial["settings"][k]
