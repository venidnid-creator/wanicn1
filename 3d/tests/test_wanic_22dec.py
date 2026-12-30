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


def test_no_gable_stud_beside_a_column_that_goes_on_up_and_studs_flush_with_the_column():
    """Image 479 «เสาเหล็กน่าจะเกินมา»: no stud where a column stands on up beside it; image 492 «ขยับให้ชิดใน
    แนวดิ่ง ยึดเสาเป็นหลัก»: a stud's outer face in line with the column's."""
    d = G.house_data("DPT-400")
    E = B.elements(d)
    cb = float(E["lib"]["C1"]["b"])
    studs = B.gable_studs(d)
    for st in studs:
        assert not any(c["z1"] > st["z0"] + 0.3 and math.hypot(c["x"] - st["x"], c["y"] - st["y"]) < cb / 2 + 0.05
                       for c in E["columns"]), st
    xs = sorted({round(c["x"], 3) for c in E["columns"]})
    outer = [st for st in studs if st.get("wall") and abs(st["x"] - xs[-1]) < 0.2]
    for st in outer:                                   # the stud's outer face is the column's outer face
        a_ = float(st.get("a") or 0.15)
        assert abs((st["x"] + a_ / 2) - (xs[-1] + cb / 2)) < 0.03 or abs(st["x"] - xs[-1]) > 0.06


def test_an_uncovered_part_of_a_room_gets_its_own_roof():
    """Image 493 «วัสดุที่เกินมาให้สร้างให้เสร็จ ใส่หลังคา แป จันทัน»: DPT-400's car-port strip (beams, no upper room
    over it) under a roof."""
    zones = B.roof_zones(G.house_data("DPT-400"))
    parts = [r for rooms, _n in zones for r in rooms if r.get("part_of")]
    assert parts
    assert any(r["x"] <= 5.0 and r["x"] + r["w"] >= 8.5 and r["y"] < 0.5 for r in parts)


def test_rake_board_foot_meets_the_eave_fascia_bottom():
    """18 Dec «ปรับเชิงชายให้ด้านล่างเท่ากัน»: the ปั้นลม is deeper by the purlin it covers, so at the corner its
    bottom is the เชิงชาย's bottom."""
    d = G.house_data("WANICNSURVEY-GABLE-1-001")
    gs, _n = B.build(d)
    fas = [[v for f in g.mesh.faces for v in f.vertices] for g in gs if g.ext[B.EXT_KEY].get("kind") == "fascia"]
    bar = [[v for f in g.mesh.faces for v in f.vertices] for g in gs if g.ext[B.EXT_KEY].get("kind") == "barge"]
    assert bar and fas
    for bv in bar:
        lo = min(bv, key=lambda v: v.z())
        near = [min(v.z() for v in fv) for fv in fas
                if min(math.hypot(lo.x() - w.x(), lo.y() - w.y()) for w in fv) < 0.15]
        assert near and abs(lo.z() - min(near)) < 0.02


def test_downpipe_runs_level_under_the_soffit_with_hangers():
    """18 Dec image 422 «ปรับปรุงท่อรับน้ำฝนใหม่ ตามแนวเส้นสีแดง โดยมีอุปกรณ์ยึดกับโครงหลังคา»: down, level back
    under the soffit, down the wall — and straps up to the roof frame."""
    d = G.house_data("DPT-446")
    out = B.gutter_members(d, B.roof_lines(d), B.settings_of(d))
    names = [g.name for g, _k in out]
    assert any(n.startswith("เหล็กแขวนท่อลงน้ำ") for n in names)


def test_steps_up_to_a_raised_floor_are_a_waist_slab_of_12_cm_that_passes():
    """18 Dec image 430 «ผมต้องการให้ส่วนที่ขีดสีแดงออก บันไดจะมีความหนาประมาณ 12 เซนติเมตร ให้คำนวณโครงสร้างด้วย»."""
    from core import wanic_porch as PO
    d = G.house_data("DPT-465")
    s = B.settings_of(d)
    lift = B.floor_lift(s)
    st = [p for p in PO.porch_of(d) if p["steps"]][0]["steps"]
    assert PO.is_waist(st, lift)
    wz = PO.waist(st, lift, C.basis(d), s)
    assert wz["t"] == PO.WAIST_T and wz["ratio"] <= 1.0
    assert wz["span"] / (20 if wz["n_sp"] == 1 else 24) <= wz["t"] + 1e-9
    # the profile is open underneath: far less concrete than a solid block of the same steps
    solid = sum(st["w"] * st["g"] * (lift - j * st["R"]) for j in range(1, st["n"]))
    assert PO.quantities(d)["conc"] < 0.6 * solid
    names = [m.name for m in C.analyse(d)["members"]]
    assert any("ท้องบันได" in n for n in names)


def test_one_way_down_and_a_deck_on_posts_gets_its_steps():
    """18 Dec «ให้มีบันไดทางลงด้านเดียว» (each unit of a row: its front steps only) and image 454 «ถ้าเป็นอาคาร
    ลักษณะนี้ให้มีบันไดขึ้นด้วยครับ ทุกหลัง» (a ชาน is a porch)."""
    from core import wanic_porch as PO
    d = G.house_data("DPT-374")
    steps = [p for p in PO.porch_of(d) if p["steps"]]
    assert len(steps) == int(B.settings_of(d).get("row_units") or 4)
    assert all(p["steps"]["edge"][2] == (0.0, -1.0) for p in steps)
    assert PO.is_porch({"name": "ชาน"}) and not PO.is_porch({"name": "ชานพัก"})


def test_stair_rail_balusters_no_wider_than_the_balcony_rail():
    """18 Dec image 418 «ปรับเป็นราวเหล็กตามเลข 2»: the steps' rail has balusters every BALUSTER_SP."""
    from core import wanic_porch as PO
    d = G.house_data("DPT-465")
    rail = [g for g in PO.members(d) if g.name.startswith("ราวจับบันไดหน้าบ้าน เหล็กกล่องดำ 2 ข้าง")][0]
    st = [p for p in PO.porch_of(d) if p["steps"]][0]["steps"]
    assert len(rail.mesh.faces) / 6 >= 2 * (st["run"] / PO.BALUSTER_SP)


def test_ac_outdoor_unit_never_inside_a_room_and_devices_have_plates():
    """18 Dec image 431 «จัดวางห้องน้ำใหม่ครับ ต้องไม่ซ้อนกัน» (a bedroom's outdoor unit stood in the bathroom) and
    image 450 «อุปกรณ์ไฟฟ้า ให้เสมือนจริง» (box, cover plate, rocker / sockets)."""
    d = G.house_data("DPT-446")
    E = B.elements(d)
    gs, _n = B.build(d)
    lift = B.floor_lift(B.settings_of(d))
    for g in gs:
        if g.ext[B.EXT_KEY].get("kind") != "ac_out":
            continue
        vs = [v for f in g.mesh.faces for v in f.vertices]
        x, y = sum(v.x() for v in vs) / len(vs), sum(v.y() for v in vs) / len(vs)
        k = max(0, min(E["n"] - 1, int((max(v.z() for v in vs) - lift - 0.3) // E["H"])))
        assert B.room_at(E["floors"][k]["rooms"], x, y) is None
    sw = {"kind": "switch", "p": (1.0, 0.0), "n": (0, 1), "z": 1.2,
          "box": (0.965, 0.0, 1.14, 1.035, M.DEVICE_DEPTH, 1.26, "device")}
    parts = M.device_parts(sw)
    assert len(parts) == 3 and parts[1][6] == "plate" and parts[2][6] == "rocker"
    ou = dict(sw, kind="outlet")
    assert [b[6] for b in M.device_parts(ou)].count("socket") == 2


def test_minimal_porch_roof_has_its_frame_drawn():
    """18 Dec images 445–447 «จุดนี้จะต้องมี จันทัน และ แป เก็บรายละเอียดเล็ก ๆ น้อย ๆ ด้วยครับ ทุกหลัง»."""
    from core import wanic_minimal as MN
    d = G.house_data("WANICNSURVEY-WOOD1-1-001")
    pcs = [p for p in MN.pieces(d) if p["kind"] == "porch_roof" and not p.get("skirt")]
    assert pcs
    for pc in pcs:
        assert len(pc["frame"]) >= 4 + 1 and pc["sides"]          # edge beams, rafters, purlins; closed sides
    assert any("แป" in r[0] and "แปทุก" in r[4] for r in MN.quantities(d))


def test_garden_tap_sits_on_the_wall_clear_of_the_facade_trims():
    """18 Dec image 449 «ทาสี และเก็บวัสดุ ก๊อกน้ำ ท่อ ไม่ให้ยืนออกมา»: the back tap of the white-wood house moves
    off its trims, 2.5 cm off the wall's face, with a painted riser."""
    d = G.house_data("WANICNSURVEY-WOOD1-1-001")
    E = B.elements(d)
    tx, ty = M.tap_spot(E, 0.0, 1)
    assert tx > 1.0
    gs, _n = B.build(d)
    tap = [g for g in gs if g.ext[B.EXT_KEY].get("kind") == "tap"][0]
    assert len(tap.mesh.faces) >= 2 * 4 * 6


def test_a_porch_open_to_the_hall_gets_its_wall_and_door():
    """18 Dec image 453 «ใส่ประตูให้ครบด้วยครับ»: the ชาน of DPT-419 met its corridor with no wall and no door."""
    d = G.house_data("DPT-419")
    added = [o for f in d["floors"] for o in f["openings"] if str(o.get("id", "")).startswith("oe")]
    assert added and all(o["type"] == "door" for o in added)
    E = B.elements(d)
    for o in added:
        assert any(w["floor"] == 0 and B._on_edge({"x": min(w["p0"][0], w["p1"][0]), "y": min(w["p0"][1], w["p1"][1]),
                                                     "w": abs(w["p1"][0] - w["p0"][0]),
                                                     "d": abs(w["p1"][1] - w["p0"][1])}, o["x"], o["y"])
                   for w in E["walls"])
    # a stair beside a porch stays open (the way up to it); public buildings keep their open ways
    assert not B.entry_edge({"name": "บันได"}, {"name": "ระเบียง"})
    assert B.open_edge([{"name": "ระเบียง"}, {"name": "โถงทางเดิน"}], 2, public=True)
    assert not B.open_edge([{"name": "ระเบียง"}, {"name": "โถงทางเดิน"}], 2, public=False)


def test_auto_doors_and_windows_by_the_house_style():
    """18 Dec image 461 «ให้ผู้ใช้เลือกว่า ใส่ประตู หน้าต่าง ออโต้ … ตามทรงบ้านแต่ละชนิด»."""
    d = G.house_data("WANICNSURVEY-HIP-1-001")
    mine = {"type": "window", "x": 0.0, "y": 1.0, "style": "W1", "id": "o99"}
    d["floors"][0]["openings"] = [mine]
    n = G.auto_openings(d, 0)
    ops = d["floors"][0]["openings"]
    assert n > 5 and mine in ops
    assert any(o["type"] == "door" for o in ops) and any(o["type"] == "window" and o.get("auto") for o in ops)
    assert G.auto_openings(d, 0) == n and len(d["floors"][0]["openings"]) == len(ops)   # again: the same


def test_house_pictures_follow_the_program():
    """18 Dec image 439 «เลือกรูปที่ 1 แต่มารูปที่ 2 ช่วยตรวจสอบให้ตรงปก»: a picture an older program rendered is
    not shown — the cache name carries the program's stamp."""
    from core import wanic_house_render as HR
    d = G.house_data("WANICNSURVEY-HIP-1-001")
    key = HR.cache_key("WANICNSURVEY-HIP-1-001", d, (300, 240))
    assert key.startswith(f"WANICNSURVEY-HIP-1-001_{HR.code_stamp()}_")


def test_no_rake_board_inside_a_roof_and_one_board_per_verge():
    """18 Dec image 462 «ปรับจุดนี้ให้ด้วยครับ»: the shed roof of a minimal house had a rake board across its front
    overhang (where two pieces of one plane meet) and a step at the corner."""
    d = G.house_data("WANICNSURVEY-MINIMAL-1-001")
    L = B.roof_lines(d)
    xs = sorted(round(b[0][0], 2) for b in L["barge"])
    assert xs == [-0.6, 10.3]
    assert all(abs(b[0][1] - b[-1][1]) > 13 for b in L["barge"])


def test_5d_money_line():
    """20 Dec «เพิ่มปุ่ม 5D»: the player's money on a day — paid, this week, still to pay, the work being paid."""
    from types import SimpleNamespace as N
    from core import wanic_4d as F4
    from core import wanic_4d_view as V
    plan = N(days=100, tasks=[N(name="งานฐานราก", days=10, es=0, ef=10, value=50000.0)], progress=lambda dd: dd)
    tl = F4.Timeline(pieces=[], days=100, tasks=[], week=6, value=1_000_000.0, plan=plan)
    tl.mode = "cost"
    t = V.cost_text(tl, 5)
    assert "จ่ายแล้ว 50,000 บาท" in t and "คงเหลือ 950,000" in t and "งานฐานราก 50,000" in t


def test_pile_caps_get_their_own_mesh():
    """22 Dec (item 9, footing bars vs the calc): every pile cap took F1's bars of an earlier round (DB16@0.085
    on a 1.10 × 1.20 m cap of 3 piles); a cap now starts from the standard mesh and gets what its own
    calculation needs plus the 2 spare bars, still passing."""
    from core import wanic_autodesign as AU, wanic_calc as C
    d = G.house_data("DPT-400")
    # on piles as set: «auto» picks them only when the spread footings crowd (16 Dec), and DPT-400's
    # CF1/F3 gap sits near that 0.30 m line — it moved past it when B1 went 0.25 wide (DB20 cap, 25 Dec)
    d["foundation"] = "pile"
    AU.design(d)
    lib = B.library_of(d)
    caps = {k: v for k, v in lib.items() if v.get("kind") == "footing" and int(v.get("piles") or 0) >= 3}
    # its own mesh, never tighter than 0.10 m (owner 30 Dec: a bigger bar before a closer one)
    from core import wanic_rc as R_
    assert caps and all(R_.parse_bar(v["bars"]).s >= AU.FOOT_S_MIN - 1e-9 for v in caps.values())
    assert not [m for m in C.analyse(d)["members"] if m.group == "footing" and m.ratio > 1.0]


def test_the_three_new_sets_of_the_owners_pictures():
    """20–21 Dec: 58 grey-white minimal 1/2/3 bedrooms × 15, 59 the dark lean-to cabin 1–3 bedrooms L and I × 15,
    60 the white gable T16A 1–3 bedrooms × 10 — each its own plan, its bedrooms, its shape, its colours."""
    from core import wanic_house_catalog as HC
    cat = HC.catalog()
    want = {**{f"grey{n}": 15 for n in (1, 2, 3)}, **{f"cabin{n}{s}": 15 for n in (1, 2, 3) for s in "li"},
            **{f"arch{n}": 10 for n in (1, 2, 3)}}
    for fam, n in want.items():
        cs = HC.codes(fam)
        assert len(cs) == n and len({str(cat[c]["floors"]) for c in cs}) == n
        beds = HC.SET_FAMILIES[fam][1]
        assert all(G.summary_of(cat[c])["bed"] == beds for c in cs)
        if fam.startswith("cabin"):
            assert all(HC.shape_of(cat[c]["floors"]) == fam[-1].upper() for c in cs)
            assert all(cat[c]["roof"] == "shed" for c in cs)
        assert HC.kind_of(cs[0]) == fam
    d = G.house_data("WANICNSURVEY-CABIN2L-1-001")
    assert d["settings"]["paint"] == "C1" and d["settings"]["roof"] == "shed"
    d = G.house_data("WANICNSURVEY-ARCH1-1-001")
    assert d["settings"]["paint"] == "T1" and d["settings"]["facade_kit"] == "T16"
    assert d["settings"]["tile_color"] == "น้ำตาลเทา"
    ops = [o.get("style") for f in d["floors"] for o in f["openings"]]
    assert "W43" in ops                                    # the round window in its panel
    assert G.house_data("WANICNSURVEY-GREY1-1-001")["settings"]["paint"] in ("G1", "G2")
