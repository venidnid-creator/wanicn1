# SPDX-License-Identifier: GPL-3.0-or-later
"""The 10 Dec review of house 10122569 (docs/reviews/2026-12-10-review-house-10122569.md): one test per fix."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core import wanic_building as B  # noqa: E402
from core import wanic_rc as R  # noqa: E402


def _l_house():
    d = B.default_data()
    R.apply_grid(d, [2.0, 1.5, 3.0, 1.0, 4.0], [3.0, 2.0, 2.0], 1)
    d["settings"]["roof"] = "hip"
    fl = d["floors"][0]
    fl["rooms"] = [r for r in fl["rooms"] if not (float(r["x"]) >= 6.49 and float(r["y"]) < 2.99)]
    d["drawing_info"] = {"project": "บ้าน", "owner": "ทดสอบ", "location": "จ.พังงา"}
    return d


def test_one_lap_and_cover_text_for_every_document():
    """8, 10: the laps of the notes, the details and the cutting list, the covers of the book and the notes."""
    assert f"RB {R.LAP_D['RB']}d" in R.lap_short() and "40d" not in R.lap_short()
    t = R.cover_text()
    assert f"เสา {R.COVER['column'] * 100:g} ซม." in t and f"ตอม่อ {R.COVER['stump'] * 100:g} ซม." in t


def test_seismic_hook_reads_75_mm():
    """9: the 135° hook 6d ≥ 75 mm (ACI 318), as the cutting list."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core",
                            "wanic_seismic_detail.py"), encoding="utf-8").read()
    assert "6d ≥ 5 ซม." not in src and "6d ≥ 75 มม." in src


def test_footings_30_cm_apart_become_one():
    """3: two footings 10 cm (and up to 30 cm) apart cannot be dug apart — one combined footing."""
    from core import wanic_combined as CF
    sq = {(0.0, 0.0): (0.9, 0.9), (1.0, 0.0): (0.9, 0.9)}           # 10 cm clear
    assert CF.pairs(sq)[0]
    sq = {(0.0, 0.0): (0.9, 0.9), (1.2, 0.0): (0.9, 0.9)}           # 30 cm clear
    assert CF.pairs(sq)[0]
    sq = {(0.0, 0.0): (0.9, 0.9), (1.5, 0.0): (0.9, 0.9)}           # 60 cm clear
    assert not CF.pairs(sq)[0]


def test_phang_nga_ties_close_at_the_column_ends():
    """1, 4: the province reaches the detailing — @0.10 over 50 cm at both ends in the seismic area."""
    from core import wanic_seismic_detail as SD
    d = _l_house()
    assert SD.applies(d)
    assert R.column_tie_count(3.0, 0.15, True) > R.column_tie_count(3.0, 0.15, False)


def test_roof_plan_of_an_l_house_draws_no_hidden_seams():
    """5: the seam between two pieces of one roof plane is no line; the hidden eave is not drawn."""
    from core import wanic_drawings as D
    d = _l_house()
    L = B.roof_lines(B.elements(d))
    pl = D._skin_planes(L["skin"])
    z = L["eave"][0][0][2]
    # the front wing's eave line carried on across the back wing: under its roof, so not seen
    assert D.visible_runs(pl, (-0.6, 2.4, z), (7.1, 2.4, z)) == []
    # every skin edge drawn is either a crease (two planes) or the roof's outline
    for poly in L["skin"]:
        for i in range(len(poly)):
            for p, q in D.visible_runs(pl, poly[i], poly[(i + 1) % len(poly)], crease=True):
                assert p != q


def test_the_roof_is_held_down():
    """6: the rafter seat and the column head are checked against the wind's uplift."""
    from core import wanic_calc as C
    res = C.analyse(_l_house())
    names = [m.name for m in res["members"]]
    assert any(n.startswith("จุดยึดจันทันกับอะเส") for n in names)
    head = next(m for m in res["members"] if m.name.startswith("เพลทหัวเสา"))
    assert head.ok


def test_tributary_falls_back_to_half_way_areas():
    """12: rooms that miss the column grid no longer give «A 0.00» on every column."""
    from core import wanic_calc_plans as KP
    nodes = [(0.0, 0.0), (4.0, 0.0), (0.0, 4.0), (4.0, 4.0)]
    far = [{"x": 10.0, "y": 10.0, "w": 1.0, "d": 1.0}]
    assert all(abs(a - 4.0) < 1e-9 for a in KP.tributary(nodes, far).values())


def test_footing_plan_labels_do_not_overlap():
    """14: the «(F w×l),C» labels of close footings are placed clear of one another."""
    from core import wanic_drawings as D
    d = _l_house()
    E = B.elements(d)
    sh = D.Sheet("S-02", "แปลนฐานราก", "1:100", "S")
    D.s_foundation(sh, E)
    boxes = []
    for it in sh.items:
        if it[0] == "text" and str(it[2]).startswith(("(F", "F", "(CF", "CF")):
            (x, y), txt, h, al = it[1], str(it[2]), float(it[3]), it[4]
            w = len(txt) * h * 0.62
            x0 = x - w / 2 if al == "center" else (x if al == "left" else x - w)
            boxes.append((x0, y, x0 + w, y + h))
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert not (a[0] < b[2] - 0.2 and b[0] < a[2] - 0.2 and a[1] < b[3] - 0.2 and b[1] < a[3] - 0.2), (a, b)


def test_southern_coast_takes_wind_zone_4a():
    """6 (มยผ. 1311-50): the typhoon provinces of the south default to zone 4A, the rest to zone 1."""
    from core import wanic_lateral as L
    assert L.wind_zone_of("จ.พังงา") == "4A" and L.wind_zone_of("ภูเก็ต") == "4A"
    assert L.wind_zone_of("ขอนแก่น") == "1"


def test_a_lone_close_pair_is_combined_not_piled():
    """2: one close pair → a combined footing; a row of three crowding → piles."""
    pair = {(0.0, 0.0): 1.0, (1.0, 0.0): 1.0, (5.0, 0.0): 1.0}
    row = {(0.0, 0.0): 1.0, (1.0, 0.0): 1.0, (2.0, 0.0): 1.0}
    assert B.crowd_pairs(pair) and not B.crowd_needs_piles(pair)
    assert B.crowd_needs_piles(row)


def test_combined_footing_narrows_to_the_room_beside_it():
    """3: a combined footing with another 1.70 m beside it is made narrower and longer, never squared."""
    from core import wanic_combined as CF
    from core import wanic_advice as AD
    free = CF.design((0.0, 0.0), (1.0, 0.0), 60000, 60000, 1.5, 0.2, 0.2, 10.0)
    tight = CF.design((0.0, 0.0), (1.0, 0.0), 60000, 60000, 1.5, 0.2, 0.2, 10.0, b_max=1.0)
    assert free["l"] > 1.0 >= tight["l"] and tight["w"] >= free["w"]
    s = AD.balance_spec({"kind": "footing", "w": tight["w"], "l": tight["l"], "combined": True})
    assert s["w"] != s["l"]


def test_dxf_dimensions_are_real_dimension_objects_in_mm():
    """18: a dimension chain is one DIMENSION a CAD can pick (its lines and text in a *D block), its text in mm."""
    import ezdxf
    from ezdxf import recover
    import io
    from core import wanic_drawings as D
    sh = D.Sheet("A-01", "t")
    D.dim_chain(sh, lambda x, y: (10 + x * 10, 10 + y * 10), [0.0, 4.0, 7.5], 0.0, "x")
    b = D.dxf_bytes([sh])
    doc, aud = recover.read(io.BytesIO(b))
    assert not aud.has_errors
    dims = doc.modelspace().query("DIMENSION")
    assert [d.dxf.text for d in dims] == ["4000", "3500"]
    assert len(doc.modelspace().query("LINE")) == 0              # every line of it inside the blocks
    assert all(len(list(d.get_geometry_block())) == 6 for d in dims)
    assert ezdxf.__version__


def test_coastal_province_roof_wind_is_open_ground():
    """The roof's wind in a 4A province as open / coastal ground (100 kg/m²), as the lateral chapter."""
    from core import wanic_calc as C
    d = _l_house()
    assert C.basis(d)["terrain"] == "open" and C.basis(d)["wind"] >= 100
    d["drawing_info"]["location"] = "จ.ขอนแก่น"
    assert C.basis(d)["terrain"] == "urban"


def test_pdf_import_snaps_rooms_to_grid_bubble_centres():
    """The owner's own exported plan (10 Dec) crashed the import: a grid bubble is its (x, y) centre."""
    from types import SimpleNamespace
    from core import wanic_pdfplan as PP
    pg = SimpleNamespace(columns=[], walls=[], grid={"1": (0.0, 9.0), "2": (3.5, 9.0), "A": (-1.0, 0.0)},
                         rooms=[{"x": 0.05, "y": 0.04, "w": 3.40, "d": 2.0}])
    PP.snap_rooms(pg)
    r = pg.rooms[0]
    assert abs(r["x"]) < 1e-9 and abs(r["x"] + r["w"] - 3.5) < 1e-9 and abs(r["y"]) < 1e-9


def test_pdf_import_thai_tone_marks_from_qt_pdf():
    """Qt-exported PDFs read back the raised tone marks as stray codes — restore them (owner 10 Dec)."""
    from core.wanic_pdfplan import clean
    assert clean("แปลนพื'นชั'น") == "แปลนพื้นชั้น"
    assert clean("ห้องนั4งเล่น") == "ห้องนั่งเล่น"
    assert clean("ห้องนั,งเล่น") == "ห้องนั่งเล่น"
    assert clean("เครื#องกล") == "เครื่องกล"
    assert clean("เลขที!แบบ") == "เลขที่แบบ"
    assert clean("พื\x19น") == "พื้น"
    assert clean("ห้องนํ'า") == "ห้องน้ำ"
    # ordinary text keeps its digits and commas
    assert clean("ชั้น 4 ห้อง") == "ชั้น 4 ห้อง"
    assert clean("2,400") == "2,400"
    assert clean("ห้องอาบนํา") == "ห้องอาบน้ำ"
    assert clean("นำเข้า") == "นำเข้า"


def test_pdf_import_lines_sheets_on_grid_and_adds_missed_rooms():
    """Sheets of one floor with grid bubbles line up without a click; a room the plan sheet missed comes from
    another sheet of that floor; the EE sheet's circuit labels are not rooms; bathrooms snap to grid lines."""
    from core import wanic_pdfplan as PP
    g = {"1": (10.0, 30.0), "2": (12.0, 30.0), "3": (14.0, 30.0), "A": (5.0, 10.0), "B": (5.0, 13.0)}
    plan = PP.Page(index=0, title="แปลนพื้นชั้น 1", grid=dict(g),
                   rooms=[{"name": "ห้องน้ำ", "x": 10.1, "y": 10.1, "w": 1.8, "d": 2.8}])
    plan.kind = "plan"
    PP.snap_rooms(plan)
    assert (plan.rooms[0]["w"], plan.rooms[0]["d"]) == (2.0, 3.0)
    # the EE sheet: drawn 5 m to the right, same grid
    g2 = {k: (v[0] + 5, v[1]) for k, v in g.items()}
    ee = PP.Page(index=1, title="แปลนไฟฟ้า ชั้น 1", grid=g2, elec=[{"type": "light", "x": 16, "y": 11}],
                 rooms=[{"name": "ห้องนอน", "x": 17.0, "y": 10.0, "w": 2.0, "d": 3.0},
                        {"name": "8/LP", "x": 15.0, "y": 10.0, "w": 2.0, "d": 3.0}])
    ee.kind = "elec"
    d = PP.to_building([plan, ee], None, {0: 0, 1: 0})
    names = sorted(r["name"] for r in d["floors"][0]["rooms"])
    assert names == ["ห้องนอน", "ห้องน้ำ"]
    bed = next(r for r in d["floors"][0]["rooms"] if r["name"] == "ห้องนอน")
    assert abs(bed["x"] - 2.0) < 1e-6 and abs(bed["y"]) < 1e-6


def test_two_hundred_doors_and_windows_build_and_price():
    """Owner, 10 Dec «เพิ่มเติมประตู ทรงมินิมอล ทรงนอดิก ทรงสแปน … สัก 200 ตัวอย่าง หน้าต่างด้วย»: 200 doors
    (D101–D300) and 200 windows (W101–W300) in the popular styles; each builds in 3D, prices in the bill and
    its name prints on a sheet (cp874)."""
    from core import wanic_catalog as C, wanic_building as B, wanic_quantities as Q
    for kind, p in (("door", "D"), ("window", "W")):
        codes = [c for c in C.OPENING_TYPES if c[0] == p and 101 <= int(c[1:]) <= 300]   # D301– = ประตูทางเข้าหลัก (ข้อ 57)
        assert len(codes) == 200
        fams = {C.OPENING_TYPES[c]["family"] for c in codes}
        assert {"มินิมอล", "นอร์ดิก", "สเปน", "โมเดิร์น", "ลอฟต์", "ญี่ปุ่น-มูจิ"} <= fams
        assert len({C.OPENING_TYPES[c]["name"] + str(C.OPENING_TYPES[c]["w"]) for c in codes}) == 200
        for c in codes:
            sp = C.OPENING_TYPES[c]
            sp["name"].encode("cp874")
            assert sp["frame"] in ("alu", "wood", "teak") and sp["leaf"] in ("alu", "wood", "teak", "prefab", "none")
        for k0 in range(0, 200, 50):                       # four walls' worth at a time
            ops, x = [], 1.0
            for i, c in enumerate(codes[k0:k0 + 50]):
                w = C.OPENING_TYPES[c]["w"]
                ops.append({"id": f"o{i}", "type": kind, "style": c, "x": x + w / 2, "y": 0.0})
                x += w + 0.8
            d = B.default_data()
            d["floors"] = [{"rooms": [dict(name="ห้องนั่งเล่น", x=0, y=0, w=round(x + 1), d=6)], "openings": ops}]
            groups, _n = B.structure_members(d)
            names = [g.name for g in groups if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == kind]
            for c in codes[k0:k0 + 50]:
                assert any(n.startswith(c + " ") for n in names), c
            lines = Q.compute(d)["lines"]
            for c in codes[k0:k0 + 50]:
                assert any(ln["desc"].startswith(c + " ") for ln in lines), c


def test_design_stresses_follow_the_standards():
    """Owner, 10 Dec «เหล็ก RB DB … ค่าที่ใช้จะอยู่ 50 เปอร์เซ็นต์ ตรวจคอนกรีตด้วย และเหล็กรูปพรรณ»: fy is the yield
    strength (มอก. 20/24); WSD allows half of it (ประกาศ มท. 2567), SDM uses it × φ; concrete 0.375fc′ by the owner 22 Dec (≤ 65 without
    quality control); structural steel ASD 0.60Fy."""
    from core import wanic_calc as C
    assert C.wsd_fs(2400.0, "RB") == 1200.0                     # 50 % of SR24
    assert C.wsd_fs(4000.0, "DB") == 1700.0                     # SD40: 1,700 (owner 22 Dec)
    assert C.wsd_fs(3000.0, "DB") == 1500.0                     # 50 % of SD30
    assert abs(C.wsd_fc(240.0, True) - 90.0) < 1e-9
    assert C.wsd_fc(240.0, False) == 65.0
    b = C.basis({})
    assert (b["fy_db"], b["fy_rb"], b["fc"], b["fy_steel"]) == (4000.0, 2400.0, 240.0, 2450.0)
