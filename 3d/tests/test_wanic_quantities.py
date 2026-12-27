# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""BOQ ตามหลักเกณฑ์ 2569: the measuring rules, waste, labour and hand-off.

Expected numbers are worked by hand from the criteria (กรมบัญชีกลาง 2569,
ส่วนที่ 4 pp. 63–72) and ว480; WANIC tools are signed by นายเวนิช ธัมมะวงษ์
วิศวกรสำรวจ.
"""
from __future__ import annotations

import io
import math
import zipfile

from core import wanic_building as B
from core import wanic_quantities as Q
from core import wanic_recipes2569 as RC
from core import wanic_std2569 as S
from core import wanic_takeoff as T
from core import wanic_sign


def close(a, b, tol=1e-6):
    return math.isclose(a, b, rel_tol=tol, abs_tol=1e-6)


def _one_room():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", name="ห้องนอน", x=0, y=0, w=3.0,
                                    d=3.0)]
    d["settings"]["floor_lift"] = 0.0          # the slab on the ground, as before
    return d


def _by(result, start):
    return [ln for ln in result["lines"] if ln["desc"].startswith(start)]


def test_rules_from_the_criteria():
    assert S.q2(1.005) == 1.01 and S.q2(2.344) == 2.34
    net, tot, _how = S.excavation(1.0, 1.0, 1.5)
    assert close(net, 1.5) and close(tot, 1.95)            # +30 %
    net, tot, _how = S.excavation(1.0, 1.0, 2.5)
    assert close(net, 2.0 * 2.0 * 2.5) and close(tot, net)  # +0.50 m/side
    assert S.REBAR_WASTE["RB6"] == 5 and S.REBAR_WASTE["DB12"] == 9
    assert S.REBAR_WASTE["DB25"] == 15
    assert S.parse_bar("4-DB12") == (4, "DB12", None)
    assert S.parse_bar("RB6@0.15") == (None, "RB6", 0.15)
    assert S.parse_bar("xx") is None
    assert S.bar_count(1.0, 0.15) == 7
    assert S.steel_pieces(12.0, "gable")[1] == 3            # 12.36 m
    assert S.steel_pieces(17.5, "hip")[1] == 4              # 18.375 m
    prices = {"ไม้อัดดำ หนา 20 มม.": 520, "ไม้ยาง 1½\"×3\"": 420,
              "ตะปูตอกไม้ 3\"": 38}
    assert close(S.formwork_unit_price(prices), 403.74)
    assert close(S.wall_area(3.0, 0.2, 3.0, 0.4, 1.8), 2.8 * 2.6 - 1.8)
    assert S.labour("1.7a") == 421 and S.labour("1.10.2") == 3900
    assert S.excavation_labour_code(17.0, 1.5) == "1.3.1c"
    assert S.excavation_labour_code(150.0, 0.8) == "1.3.1a"


def test_recipes_were_transcribed():
    assert len(RC.RECIPES) >= 250
    brick = RC.find("6.1")
    assert brick["unit"] == "ตร.ม."
    assert brick["items"][0]["qty"] == 138
    k3 = RC.find("2.2")
    assert k3["items"][0]["qty"] == 320                     # ค.3 cement kg
    cost, missing = RC.unit_cost(RC.find("1.1"), {
        "ปูนซีเมนต์ผสม (มอก. 80/2566)": 2.6, "ทรายหยาบ": 480,
        "หินเบอร์ 1-2": 560})
    assert not missing
    assert close(cost, 260 * 2.6 + 0.62 * 480 + 1.03 * 560 + 180 * 0.0164)


def test_one_room_house_quantities():
    d = _one_room()
    r = Q.compute(d)
    exc = _by(r, "งานขุดดินฐานราก")[0]
    assert close(exc["net"], 4 * 1.0 * 1.0 * 1.5) and exc["waste"] == 30
    assert exc["qty"] == 7.8
    assert exc["lab"] == 181                                # small job
    fill = _by(r, "งานถมดินคืน")[0]
    assert close(fill["net"], 7.8 - 4 * 0.3 - 4 * 0.2 * 0.2 * 1.2)
    sand = _by(r, "ทรายรองก้นหลุม")[0]
    assert sand["waste"] == 25 and sand["qty"] == S.q2(4 * 0.05 * 1.25)
    footing = _by(r, "คอนกรีตโครงสร้าง ผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์) — ฐานราก")[0]
    assert close(footing["net"], 4 * 0.3) and footing["lab"] == 421
    # Beams between column faces: 4 spans × (3 − 0.2) at each level.
    gb = _by(r, "คอนกรีตโครงสร้าง ผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์) — คานคอดิน")[0]
    assert close(gb["net"], 4 * 2.8 * 0.2 * 0.4)
    # Slab between beams.
    s1 = _by(r, "คอนกรีตโครงสร้าง ผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์) — พื้นวางบนดิน")[0]
    assert close(s1["net"], 2.8 * 2.8 * 0.10)
    # Walls: (c-c − column) × (floor to floor − roof beam), no openings.
    wall = _by(r, "ผนังภายนอก — ผนังก่ออิฐมอญ")[0]
    assert close(wall["net"], 4 * 2.8 * 2.6) and wall["lab"] == 104
    assert not _by(r, "ผนังภายใน —")
    ext = _by(r, "ฉาบปูนเรียบ ผนังภายนอก")[0]
    inn = _by(r, "ฉาบปูนเรียบ ผนังภายใน")[0]
    assert close(ext["net"], wall["net"]) and close(inn["net"], wall["net"])
    # Rebar waste by size, tie wire 30 kg per tonne.
    db12 = _by(r, "เหล็กเสริม DB12")[0]
    assert db12["waste"] == 9 and close(db12["lab"], 3.9)
    total = sum(ln["qty"] for ln in r["lines"]
                if ln["desc"].startswith("เหล็กเสริม "))
    tie = _by(r, "ลวดผูกเหล็ก")[0]
    assert close(tie["net"], total * 30 / 1000)
    # Roof steel in 6 m pieces, hip waste 5 %.
    steel = _by(r, "โครงหลังคาเหล็ก")
    assert steel and all("ท่อน" in ln["basis"] for ln in steel)
    roofing = _by(r, "กระเบื้องคอนกรีต (ลอนสเปน)")[0]
    assert roofing["waste"] == 5 and roofing["unit"] == "แผ่น"
    area = _by(r, "ค่าแรงมุงกระเบื้องคอนกรีต")[0]
    assert close(roofing["net"], area["net"] * 10.0)       # 10 แผ่น/ตร.ม. (คู่มือผู้ผลิต)
    assert area["lab"] == 76
    caps = _by(r, "ครอบตะเข้สัน —")[0]
    assert caps["waste"] == 3 and caps["unit"] == "แผ่น"
    assert all(ln["qty"] == round(ln["qty"], 2) for ln in r["lines"])


def test_openings_and_interior_walls():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", x=0, y=0, w=3, d=3),
                               dict(id="b", x=3, y=0, w=3, d=3)]
    d["floors"][0]["openings"] = [{"id": "o1", "type": "door", "x": 1.5,
                                   "y": 0.0}]
    r = Q.compute(d)
    outer = _by(r, "ผนังภายนอก — ผนังก่ออิฐมอญ")[0]
    inner = _by(r, "ผนังภายใน — ผนังก่ออิฐมอญ")[0]
    # Less the door and its concrete band (2 posts × 2.10 + lintel 0.90).
    assert close(outer["net"] + inner["net"],
                 7 * 2.8 * 2.6 - 0.9 * 2.0 - 5.1 * 0.10)
    assert close(inner["net"], 2.8 * 2.6)
    band = _by(r, "เอ็นทับหลัง ค.ส.ล. ขนาด")[0]
    assert close(band["net"], 5.1) and band["lab"] == 51
    inn = _by(r, "ฉาบปูนเรียบ ผนังภายใน")[0]
    ext = _by(r, "ฉาบปูนเรียบ ผนังภายนอก")[0]
    # The middle wall is plastered on both faces, inside.
    assert close(inn["net"] - ext["net"], 2 * 2.8 * 2.6)
    frame = _by(r, "D1 ประตูบานเปิดเดี่ยว ไม้ 0.90×2.00 ม. — วงกบ")[0]
    leaf = _by(r, "D1 ประตูบานเปิดเดี่ยว ไม้ 0.90×2.00 ม. — บาน")[0]
    assert frame["qty"] == 1 and close(frame["lab"], 1.8 * 103)
    assert leaf["qty"] == 1 and close(leaf["lab"], 1.8 * 108)
    assert _by(r, "D1 ประตูบานเปิดเดี่ยว ไม้ 0.90×2.00 ม. — อุปกรณ์")[0]["lab"] \
        == 103


def test_member_library_and_marks():
    d = _one_room()
    d["library"] = {"F2": {"kind": "footing", "w": 1.5, "l": 1.5, "t": 0.4,
                           "depth": 1.5, "bars": "DB16@0.15", "sand": 0.05,
                           "lean": 0.05, "piles": 4, "pile_b": 0.18,
                           "pile_len": 6.0}}
    d["assign"] = {B.node_key(0, 0): {"F": "F2"}}
    E = B.elements(d)
    marks = sorted(e["mark"] for e in E["footings"])
    assert marks == ["F1", "F1", "F1", "F2"]
    assert B.marks_of(B.library_of(d), "footing") == ["F1", "F2"]
    r = Q.compute(d)
    footing = _by(r, "คอนกรีตโครงสร้าง ผสมเสร็จ 280 กก./ตร.ซม. (ลูกบาศก์) — ฐานราก")[0]
    assert close(footing["net"], 3 * 0.3 + 1.5 * 1.5 * 0.4)
    piles = _by(r, "เสาเข็ม")[0]
    assert piles["qty"] == 4 and piles["unit"] == "ต้น"
    assert _by(r, "เหล็กเสริม DB16")
    # A wrong mark falls back to the default.
    d["assign"] = {B.node_key(0, 0): {"F": "C1"}}
    assert {e["mark"] for e in B.elements(d)["footings"]} == {"F1"}


def test_hand_off_to_pr_forms_keeps_the_totals_and_signature():
    d = _one_room()
    d["prices"] = dict(S.SAMPLE_PRICES)
    r = Q.compute(d)
    td = T.default_data()
    td["rates"] = Q.to_rates(r)
    res = T.compute([], td)
    assert close(res["subtotal"], r["totals"]["total"], 1e-6)
    assert {ln["category"] for ln in res["lines"]} <= {th for _k, th, _r in r["groups"]}
    data = T.boq_xlsx_bytes(res, T.settings_of(td))
    z = zipfile.ZipFile(io.BytesIO(data))
    text = "".join(z.read(n).decode("utf-8") for n in z.namelist()
                   if n.startswith("xl/worksheets/"))
    assert wanic_sign.NAME in text and wanic_sign.ROLE in text
    assert "ผู้ถอดแบบและคำนวณราคา" in text
    assert wanic_sign.FULL in Q.csv_text(r)


def test_empty_plan():
    r = Q.compute(B.default_data())
    assert r["lines"] == [] and r["notes"]


def test_fascia_doors_windows_sanitary_and_bathroom_tiles():
    from core import wanic_catalog as CAT
    d = B.default_data()
    d["floors"][0]["rooms"] = [
        dict(id="a", name="ห้องนอน", x=0, y=0, w=4, d=3),
        dict(id="b", name="ห้องน้ำ", x=4, y=0, w=2, d=3)]
    d["floors"][0]["openings"] = [
        {"id": "o1", "type": "door", "style": "D3", "x": 4.0, "y": 1.5},
        {"id": "o2", "type": "window", "style": "W1", "x": 2.0, "y": 3.0,
         "w": 1.5, "h": 1.2},
        {"id": "o3", "type": "window", "style": "W2", "x": 0.0, "y": 1.5}]
    d["floors"][0]["fixtures"] = [
        {"id": "x1", "type": "WC1", "x": 5.0, "y": 2.5},
        {"id": "x2", "type": "LV", "x": 5.5, "y": 2.5}]
    r = Q.compute(d)
    # A custom-sized window keeps its size; its glass is billed in ตร.ฟ.
    glass = _by(r, "W1 หน้าต่างบานเปิดคู่ ไม้ 1.50×1.20 ม. — กระจก")[0]
    assert glass["unit"] == "ตร.ฟ."
    assert close(glass["net"], 1.5 * 1.2 * 0.7 * CAT.SQFT_PER_M2)
    assert _by(r, "W1 หน้าต่างบานเปิดคู่ ไม้ 1.50×1.20 ม. — บาน")[0]["qty"] == 2
    # Prefab bathroom door leaf: ว480 2.5.3 บานสำเร็จรูป 77 บาท/ตร.ม.
    leaf = _by(r, "D3 ")[1]
    assert close(leaf["lab"], 0.7 * 2.0 * 77)
    alu = _by(r, "W2 ")
    assert len(alu) == 1 and alu[0]["unit"] == "ชุด"
    # Sanitary ware with ว480 2.6 labour.
    wc = _by(r, "โถส้วมนั่งราบ")[0]
    assert wc["qty"] == 1 and wc["lab"] == 461
    # Bathroom wall tiles to 2.00 m less the door, on a sand-cement base — round the clear room as the model
    # lays them (owner 25 Dec): outside walls flush with the columns, the inside wall t/2 + plaster in, and
    # the side walls between the front and back tiles
    from core import wanic_tiling as TL
    tile = _by(r, "ผนังบุกระเบื้อง")[0]
    cw, cd = 2.0 - 0.05, 3.0
    assert close(tile["net"], 2 * cw * 2.0 + 2 * (cd - 2 * TL.WALL_TILE_T) * 2.0 - 0.7 * 2.0)
    base = _by(r, "ฉาบปูนทรายรองพื้น")[0]
    assert close(base["net"], tile["net"])
    # Floors by room type: 8"x8" in the bathroom.
    # ห้องน้ำ: ceramic 12" dry process in เทาอ่อน on a 4 cm screed, with waterproofing (owner, 16 Dec)
    fl = [ln for ln in r["lines"] if ln["desc"].startswith("พื้นปูกระเบื้องดินเผาเคลือบเซรามิค (สีธรรมดา) ขนาด 12")]
    assert fl and fl[0]["desc"].endswith("สีเทาอ่อน")
    assert [ln for ln in r["lines"] if "(หนา 4 ซม.)" in ln["desc"] and ln["desc"].startswith("ปูนทรายรองพื้น")]
    assert _by(r, CAT.WATERPROOF_TEXT)
    # เชิงชาย around the hip roof's eaves (with the 0.6 m overhang).
    fascia = _by(r, "เชิงชาย")[0]
    assert close(fascia["net"], 2 * (6 + 1.2) + 2 * (3 + 1.2))
    assert fascia["lab"] == 74


def test_gable_roof_has_barge_boards():
    d = _one_room()
    d["settings"]["roof"] = "gable"
    lines = B.roof_lines(d)
    assert len(lines["eave"]) == 2 and len(lines["barge"]) == 4
    r = Q.compute(d)
    assert _by(r, "ปั้นลม")[0]["net"] > 0


def test_window_band_and_tile_choice():
    d = _one_room()
    d["floors"][0]["openings"] = [{"id": "o1", "type": "window",
                                   "style": "W1", "x": 1.5, "y": 0.0}]
    r = Q.compute(d)
    # Window 1.20×1.10 at sill 0.90: posts 2 × (2.10 − 0.80) + 2 × 1.20.
    assert close(_by(r, "เอ็นทับหลัง ค.ส.ล. ขนาด")[0]["net"], 2 * 1.3 + 2 * 1.2)
    d["settings"]["tile"] = "R3"
    d["settings"]["roof"] = "gable"
    r = Q.compute(d)
    sheet = _by(r, "กระเบื้องไฟเบอร์ซีเมนต์ลอนคู่ 0.50×1.20")[0]
    lab = _by(r, "ค่าแรงมุงกระเบื้องไฟเบอร์")[0]
    assert sheet["waste"] == 3 and lab["lab"] == 46
    assert close(sheet["net"], lab["net"] * 2.27)        # ลอนคู่ 1.20 ม.: 2.27 แผ่น/ตร.ม.
    assert _by(r, "ครอบข้าง/ครอบปั้นลม")
    d["settings"]["tiles_m2"] = 2.5
    r = Q.compute(d)
    sheet = _by(r, "กระเบื้องไฟเบอร์ซีเมนต์ลอนคู่ 0.50×1.20")[0]
    assert close(sheet["net"], lab["net"] * 2.5)


def test_l_roofs_are_trimmed_not_overlapping():
    from core import wanic_roofclip as RCL
    from core.wanic_roofclip import _area
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", x=0, y=0, w=8, d=4),
                               dict(id="b", x=0, y=4, w=3, d=4)]
    s = B.settings_of(d)
    plan = (9.2 * 5.2) + (4.2 * 4.0)                 # L plan with eaves
    slope = plan / math.cos(math.radians(s["pitch"]))
    for kind in ("hip", "gable"):
        d["settings"]["roof"] = kind
        lines = B.roof_lines(d)
        # The covering is the L once — nothing doubled under a neighbour.
        assert close(sum(_area(p) for p in lines["skin"]), slope, 1e-6)
        assert lines["valley"] > 1.0
        rects = lines["rects"]
        ov = s["overhang"]
        parts = [B._roof_rect(r, lines["z0"], s) for r in rects]
        roofs = [RCL.Roof((r[0] - ov, r[1] - ov, r[2] + ov, r[3] + ov),
                          p["skin"]) for r, p in zip(rects, parts)]
        # No member pokes through the other roof: every kept rafter's
        # middle is on or above every roof surface there.
        for a, b in lines["rafter"] + lines["hip"] + lines["ridge"]:
            m = tuple((a[k] + b[k]) / 2 for k in range(3))
            for r in roofs:
                h = r.height(m[0], m[1])
                assert h is None or h <= m[2] + 0.01
    acc = RCL.accessories(B.roof_lines(d))           # gable L
    assert acc["gable_end"] == 3 and acc["verge_end"] == 6
    d["settings"]["roof"] = "hip"
    acc = RCL.accessories(B.roof_lines(d))
    # An L has 5 outside corners (a hip foot each) and 1 inside corner (the
    # valley): the hip that used to be capped there lay flat in the wing's
    # slope — a valley drawn on the wrong side.
    assert acc["three_way"] == 3 and acc["hip_end"] == 5


def test_monier_accessories_and_valley_in_boq():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="a", x=0, y=0, w=8, d=4),
                               dict(id="b", x=0, y=4, w=3, d=4)]
    r = Q.compute(d)
    assert _by(r, "ครอบโค้งสามทาง")[0]["qty"] == 3
    assert _by(r, "ครอบโค้งหางมน")[0]["qty"] == 5
    valley = _by(r, "รางน้ำตะเข้สำเร็จรูป")[0]
    assert valley["lab"] == 26 and valley["net"] > 1
    ridge = _by(r, "ครอบสัน —")[0]
    assert close(ridge["net"], _by(r, "ค่าแรงครอบสัน")[0]["net"] * 3.3)
    sq = _one_room()                                 # 3×3 hip: a pyramid
    assert _by(Q.compute(sq), "ครอบโค้งสี่ทาง")[0]["qty"] == 1


def test_prices_are_zero_until_the_province_and_missing_lines_are_named():
    """BOQ: every price 0 until the province is chosen; then each line that
    has a material or a labour rate without a price says so (orange)."""
    from core import wanic_quantities as Q
    from core import wanic_rc as R
    d = {"floors": [{"rooms": []}], "settings": {}}
    R.apply_grid(d, [4, 4], [4], 1, [])
    d["prices"] = {"DB12": 24.0}
    gated = Q.priced(d)
    assert gated["zero"] and gated["totals"]["total"] == 0
    assert all(ln["mat"] == 0 and ln["lab"] == 0 for ln in gated["lines"])
    assert Q.compute(d)["totals"]["total"] > 0                  # the plain bill is unchanged
    d["province"] = "ขอนแก่น"
    res = Q.priced(d)
    assert not res["zero"] and res["totals"]["total"] > 0
    miss = Q.missing_lines(res)
    assert miss and res["missing"] == len(miss)
    assert all(set(ln["missing"]) <= {"ค่าวัสดุ", "ค่าแรง"} for ln in miss)
    db12 = [ln for ln in res["lines"] if ln["mat_key"] == "DB12"]
    assert db12 and not db12[0]["missing"]                      # priced: not orange


def test_ceiling_only_on_the_top_floor():
    """ค3: ฝ้าเพดานเฉพาะชั้นบนสุด — the floors below show the slab soffit
    (plastered and painted in the BOQ); bathrooms below keep a ceiling."""
    from core import wanic_building as B
    from core import wanic_quantities as Q
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0], 2)
    d["floors"][0]["rooms"][0]["name"] = "ห้องน้ำ"
    E = B.elements(d)
    top = E["n"] - 1
    for e in E["slabs"]:
        on = B.ceiling_on(E, e["room"], e["floor"]) != "none"
        assert on == (e["floor"] == top or B.is_wet(e["room"])), (e["floor"], e["room"].get("name"))
    names = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any("ท้องพื้น" in n and "ฉาบ" in n for n in names)


def test_each_room_its_own_skirting():
    """ค7: บัวเชิงผนังหลายแบบ — a type dragged onto a room is that room's (the
    3D trim and the BOQ by type); «none» takes it off; the others keep the
    house's when it is on."""
    from core import wanic_building as B
    from core import wanic_quantities as Q
    from core import wanic_rc as R
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0, 4.0], [4.0], 1)
    rooms = d["floors"][0]["rooms"]
    rooms[0]["skirting"] = "granite"
    rooms[1]["skirting"] = "none"
    s = B.settings_of(d)
    assert B.room_skirting(s, rooms[0]) == "granite" and B.room_skirting(s, rooms[1]) is None
    descs = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any("หินแกรนิต" in t for t in descs)
    d["settings"]["skirting"] = True
    d["settings"]["skirting_type"] = "pvc"
    descs = [ln["desc"] for ln in Q.compute(d)["lines"]]
    assert any("หินแกรนิต" in t for t in descs) and any("พี วี ซี" in t for t in descs)


def test_bedroom_set_is_furniture_not_billed():
    """ค10: ห้องนอนชุดมาตรฐาน — bed, bedside tables, wardrobe, TV … in the
    model and the plan, never in the construction BOQ."""
    from core import wanic_building as B
    from core import wanic_catalog as CAT
    from core import wanic_quantities as Q
    items = CAT.bedroom_layout(4.0, 4.5)
    codes = [c for c, *_r in items]
    assert "BED" in codes and codes.count("NS") == 2 and "WR" in codes and "TV" in codes
    assert all(c in CAT.FURNITURE for c in codes)
    assert CAT.bedroom_layout(3.0, 3.0)[0][0] == "BED1" or CAT.bedroom_layout(3.0, 3.0)[0][0] == "BED"
    d = B.default_data()
    d["floors"] = [{"rooms": [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4, d=4.5)], "openings": [], "stairs": [],
                    "fixtures": [{"id": f"x{i}", "type": c, "x": x, "y": y, "dir": dr}
                                 for i, (c, x, y, dr) in enumerate(items, 1)]}]
    lines = Q.compute(d)["lines"]
    # owner 27 Nov: never in the construction work (หมวด 1–15) — billed only as ครุภัณฑ์ (หมวด 16)
    work = " ".join(ln["desc"] for ln in lines if ln.get("cat") != 16)
    assert "เตียง" not in work and "ตู้เสื้อผ้า" not in work
    assert all(ln.get("cat") == 16 for ln in lines if ln.get("furniture"))
    gs, count = B.build(d, ("structure",))
    assert count.get("furniture", 0) == len(items) or sum(
        1 for g in gs if (g.ext or {}).get(B.EXT_KEY, {}).get("kind") == "furniture") == len(items)


def test_every_line_needs_both_prices_unless_one_sided():
    """ง1: ทุกรายการต้องมีทั้งราคาวัสดุและค่าแรง — a line with no labour code
    is «ยังไม่มีราคา ค่าแรง» until priced; labour-only / material-only lines
    by nature say so in their note."""
    from core import wanic_quantities as Q
    assert Q.one_sided("ค่าแรงมุงกระเบื้อง", "ตร.ม.", "") == "lab"
    assert Q.one_sided("งานขุดดินฐานราก", "ลบ.ม.", "") == "lab"
    assert Q.one_sided("ไม้ค้ำยัน — คาน", "ต้น", "") == "mat"
    assert Q.one_sided("งานถมดินคืน (ใช้ดินที่ขุด)", "ลบ.ม.", "") == "none"
    assert Q.one_sided("ท่อลงน้ำ PVC", "ม.", "") is None
    b = Q._Bill(prices={"ท่อ": 100.0}, labour={}, zero=False)
    ln = b.add("roof", "ท่อลงน้ำ PVC", 3.0, "ม.", mat_key="ท่อ")
    assert ln["missing"] == ["ค่าแรง"]                       # no labour code: still needs a labour price
    ln = b.add("roof", "ค่าแรงมุงกระเบื้อง", 3.0, "ตร.ม.", lab=50.0)
    assert ln["missing"] == [] and ln["note"] == "ค่าแรงอย่างเดียว"


def test_the_price_search_status_counts_materials_and_lines():
    """owner 27 Nov: after the province's and the neighbours' prices are in, how many are left —
    as kinds of material and as BOQ lines (not the same numbers)."""
    from core import wanic_building as B
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="a", x=0, y=0, w=4, d=4)]
    d["province"] = "ขอนแก่น"
    r0 = Q.priced(d)
    need = list(r0["need"])
    d["prices"] = {need[0]: 100.0, need[1]: 200.0, need[2]: 50.0}
    d["price_src"] = {need[0]: "พาณิชย์", need[1]: "ข้างเคียง", need[2]: "ข้างเคียง"}
    d["price_item"] = {need[1]: "จ.มหาสารคาม: x", need[2]: "จ.กาฬสินธุ์: y"}
    r = Q.priced(d)
    st = Q.price_status(d, r)
    assert st["need"] == len(need) and st["priced"] >= 3
    assert st["neighbours"] == {"มหาสารคาม": 1, "กาฬสินธุ์": 1}
    assert st["by"]["พาณิชย์จังหวัดข้างเคียง"] == 2
    assert len(st["missing"]) == st["need"] - st["priced"]
    assert st["missing_lines"] == len(Q.missing_lines(r))
    text = Q.csv_text(r, st)
    assert text.splitlines()[0].startswith("สถานะการหาราคาวัสดุ")
    assert "จังหวัดมหาสารคาม" in text and "บรรทัด BOQ ที่ยังไม่มีราคา" in text and "สถานะราคา" in text


def test_furniture_is_billed_as_bought_equipment_with_vat_not_factor_f():
    """owner 27 Nov: furniture in the BOQ — no Factor F, VAT 7 %, labour at most 30 % of the
    material bought, editable."""
    from core import wanic_building as B
    from core import wanic_categories as CG
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนอน", x=0, y=0, w=4, d=4)]
    d["floors"][0]["fixtures"] = [{"id": "a", "type": "BED", "x": 2, "y": 3, "dir": 0},
                                  {"id": "b", "type": "NS", "x": 0.9, "y": 3.7, "dir": 0},
                                  {"id": "c", "type": "NS", "x": 3.1, "y": 3.7, "dir": 0}]
    d["province"] = "ขอนแก่น"
    name = "เตียงนอน 5 ฟุต พร้อมหัวเตียง"
    d["prices"] = {Q.FURN_KEY + name: 10000.0}
    r = Q.priced(d)
    bed = next(ln for ln in r["lines"] if ln["desc"] == "ครุภัณฑ์: " + name)
    assert bed["cat"] == 16 and 16 in CG.NO_F and 16 in CG.ADD_VAT
    assert bed["mat"] == 10000.0 and bed["lab"] == 3000.0                 # 30 % by default
    ns = next(ln for ln in r["lines"] if ln.get("furniture") == "NS")
    assert ns["qty"] == 2 and ns["missing"]                                 # orange until priced
    d["boq_options"] = {"furn_lab_pct": 50}                                 # never over 30 %
    assert next(ln for ln in Q.priced(d)["lines"] if ln.get("furniture") == "BED")["lab"] == 3000.0
    d["boq_options"] = {"furn_lab_pct": 10}
    assert next(ln for ln in Q.priced(d)["lines"] if ln.get("furniture") == "BED")["lab"] == 1000.0
    t = r["totals"]
    assert t["equip"] >= bed["total"] and abs(t["equip_vat"] - round(t["equip"] * 0.07, 2)) < 0.02


def test_por4_of_the_lines_still_without_a_price():
    """owner 30 Nov: «ปุ่มพิมพ์ เฉพาะรายการที่ไม่พบราคาวัสดุ ให้ออกมาในรูป ปร.4»."""
    from core import wanic_drawings as D
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนอน", x=0, y=0, w=4, d=4)]
    d["province"] = "ภูเก็ต"
    pages = D.build_missing_prices(d, {"project": "ทดสอบ"})
    assert pages
    t = " ".join(" ".join(p.texts()) for p in pages)
    assert "แบบ ปร.4" in t and "ยังไม่มี" in t and "วัสดุที่ยังไม่มีราคา" in t and "ค่างานต้นทุน × Factor F" not in t


def test_boq_concrete_is_cube_280_as_the_design():
    """Owner 15 Dec «ใช้คอนกรีตลูกบาศก์ 280»: the calc designs at fc′ 240 (cylinder) = cube 280, so the BOQ
    prices cube 280 ready-mixed, or ค.4 (240 cylinder / 280 cube) when mixed on site."""
    from core import wanic_quantities as Q, wanic_recipes2569 as RC, wanic_std2569 as S
    assert "280" in Q.CONCRETE and "ลูกบาศก์" in Q.CONCRETE
    assert Q.CONCRETE in dict(S.PRICE_KEYS)
    assert "280 กก./ตร.ซม. รูปลูกบาศก์" in RC.find("2.3")["name"]


def test_the_boq_goes_out_with_missing_prices_marked():
    """owner 25 Dec «แม้ว่าจะมีค่าวัสดุค่าแรงไม่ครบให้ส่งออกพร้อมกับแบบแปลนและส่งออก BOQ ได้เลยเพื่อให้ผู้ใช้ไปตรวจสอบ»:
    the ปร.1 sheets are made even with no price at all, every unpriced line says so in its remark and the
    summary warns that the total is not complete."""
    from core import wanic_drawings as D
    from core import wanic_house_gallery as G
    d = G.house_data("REL-200-1")
    res = Q.priced(d)
    for ln in res["lines"]:
        ln["missing"] = []
    for ln in res["lines"][:2]:                        # two lines with no price of their material
        ln["missing"] = ["ค่าวัสดุ"]
    left = Q.missing_lines(res)
    assert len(left) == 2
    summary, body = D.boq_rows(res)
    notes = {cells[1]: cells[9] for kind, cells in body if kind == "item"}
    assert all("ยังไม่มีราคา" in notes[ln["desc"]] for ln in left)
    assert any(f"ยังไม่มีราคา {len(left)} รายการ" in cells[1] for _k, cells in summary)
    assert D.build_boq(d, {}, res)


def test_paint_order_in_gallons():
    """Owner 26 Dec (the paint maker's guide): water paint ≈ 35 m² a coat a gallon (3.785 L), primer 1 +
    topcoat 2 coats — the BOQ row says how many gallons to buy."""
    from core import wanic_quantities as Q
    assert Q.paint_gallons(35.0, 1) == 1 and Q.paint_gallons(36.0, 1) == 2 and Q.paint_gallons(140.0, 2) == 8
    assert "รองพื้น 4 กล. + ทับหน้า 8 กล." in Q.paint_buy(140.0) and Q.paint_buy(0.0) == ""
