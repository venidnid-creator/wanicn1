# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""The building model as a 2D drawing set (A, S, SN, EE, M sheets)."""
from __future__ import annotations

import re

from core import wanic_building as B
from core import wanic_drawings as D


def house():
    """Two storeys, an L plan, doors, windows, a stair and a bathroom."""
    d = B.default_data()
    g = [dict(id="r1", name="ห้องนั่งเล่น", x=0, y=0, w=5, d=4),
         dict(id="r2", name="ห้องครัว", x=5, y=0, w=3.5, d=4),
         dict(id="r3", name="ห้องน้ำ", x=5, y=4, w=3.5, d=2.3),
         dict(id="r4", name="ห้องนอน", x=0, y=4, w=5, d=4.3)]
    ops = [dict(id="o1", type="door", style="D2", x=2.5, y=0, w=1.6, h=2.0),
           dict(id="o2", type="window", style="W2", x=6.75, y=0, w=1.4, h=1.2,
                sill=0.9),
           dict(id="o3", type="door", style="D1", x=2.5, y=4, w=0.9, h=2.0),
           dict(id="o4", type="door", style="D3", x=6.0, y=4, w=0.7, h=2.0),
           dict(id="o5", type="window", style="W1", x=0, y=6.0, w=1.2, h=1.1,
                sill=0.9)]
    fx = [dict(id="x1", type="WC1", x=7.8, y=5.8, dir=0),
          dict(id="x2", type="LV", x=6.0, y=6.0, dir=0)]
    d["settings"]["floor_lift"] = 0.0          # ground floor on the ground
    d["floors"] = [
        {"rooms": g, "openings": ops, "fixtures": fx,
         "stairs": [dict(id="s1", x=4.2, y=2.0, dir=1, w=1.0)]},
        {"rooms": [dict(r, id=r["id"] + "u", name="ห้องนอน" if i < 2 else
                        r["name"]) for i, r in enumerate(g)],
         "openings": [dict(o, id=o["id"] + "u") for o in ops[1:]],
         "fixtures": [dict(f, id=f["id"] + "u") for f in fx], "stairs": []}]
    return d


INFO = {"project": "บ้านพักอาศัย 2 ชั้น", "owner": "นายทดสอบ",
        "location": "จังหวัดลพบุรี", "drawing_no": "WN-001"}


def test_the_whole_set_numbered_like_the_standard_drawings():
    S = D.build_set(house(), INFO)
    codes = [s.code for s in S]
    assert codes[:2] == ["ปก", "สารบัญ"]                 # cover and contents first
    assert codes[2:7] == ["A-01", "A-02", "A-03", "A-04", "A-05"]
    titles = [s.title for s in S]
    assert titles[2:5] == ["สารบัญแบบ รายการวัสดุ", "รายการประกอบแบบ", "ผังบริเวณ"]   # as the standard sets
    for g in ("A-", "S-", "SN-", "EE-", "M-"):
        assert any(c.startswith(g) for c in codes), g
    dw = [s for s in S if s.group not in ("BOQ", "G")]
    assert [s.number for s in dw] == list(range(1, len(dw) + 1))
    titles = [s.title for s in S]
    for t in ("ผังบริเวณ", "แปลนพื้นชั้น 1", "แปลนพื้นชั้น 2", "แปลนหลังคา",
              "รูปตัด ก-ก", "รูปตัด ข-ข", "แปลนฐานราก", "แปลนโครงหลังคา",
              "ตารางฐานราก เสา คาน พื้น", "แปลนระบบสุขาภิบาลชั้น 1",
              "แปลนไฟฟ้าแสงสว่าง ชั้น 2", "แปลนเต้ารับไฟฟ้า ชั้น 2"):
        assert t in titles, t
    assert any(t.startswith("แบบขยายห้องน้ำ WC.1") for t in titles)       # the standard's WC.n
    assert any(t.startswith("รูปตัดห้องน้ำ WC.1") for t in titles)
    # Elevations: all four faces.
    joined = " ".join(titles)
    for t in ("รูปด้านหน้า", "รูปด้านหลัง", "รูปด้านซ้าย", "รูปด้านขวา"):
        assert t in joined


def test_every_sheet_has_the_title_block_and_signature():
    S = D.build_set(house(), INFO)
    drawings = [s for s in S if s.group not in ("BOQ", "G")]
    for s in S:
        if s.group in ("BOQ", "G"):
            _in_bounds(s)
            continue
        t = s.texts()
        assert s.code in t and str(s.number) in t and \
            f"/ {len(drawings)}" in t
        assert "บ้านพักอาศัย 2 ชั้น" in t and "WN-001" in t
        assert "(นายเวนิช ธัมมะวงษ์)" in t and "วิศวกรสำรวจ" in t
        assert "เจ้าของอาคาร" in t and "(นายทดสอบ)" in t     # owner, 8 Dec: its own box
        for role in ("สถาปัตยกรรม", "โครงสร้าง", "สุขาภิบาล", "ไฟฟ้า",
                     "เครื่องกล"):
            assert role in t
        # a sheet with no scale says so in words (review 23 Dec), never a bare «-»
        assert (s.scale in t) if str(s.scale).strip() not in ("", "-") else ("ไม่ตามมาตราส่วน" in t)
        _in_bounds(s)


def _in_bounds(s):
    """Everything inside the A3 sheet."""
    if True:
        for it in s.items:
            pts = []
            if it[0] == "line":
                pts = [it[1][:2], it[1][2:]]
            elif it[0] in ("poly", "fill"):
                pts = it[1]
            for x, y in pts:
                assert -1 <= x <= D.PAPER[0] + 1 and -1 <= y <= D.PAPER[1] + 1, \
                    (s.code, it[0])


def test_floor_plan_content():
    S = {s.code: s for s in D.build_set(house(), INFO)}
    p1 = next(s for s in S.values() if s.title == "แปลนพื้นชั้น 1")
    t = p1.texts()
    for name in ("ห้องนั่งเล่น", "ห้องครัว", "ห้องน้ำ", "ห้องนอน"):
        assert name in t
    assert "ป1" in t and "น1" in t                 # door / window codes
    assert "5000" in t and "3500" in t             # grid dimensions (mm, owner 10 Dec)
    assert {"1", "2", "3", "A", "B"} <= set(t)     # grid bubbles
    assert p1.count("arc") >= 2                    # door swings
    assert p1.scale == "1:100"
    assert "±0.00" in t                              # room tag: □ floor · level · ○ ceiling
    assert "ST.1" in t and "ดูแบบขยาย" in t          # the stair detail tag, as the standard plans


def test_schedules_and_systems():
    S = {s.code: s for s in D.build_set(house(), INFO)}
    sched = next(s for s in S.values() if s.title.startswith("ตารางประตู"))
    t = " ".join(sched.texts())
    assert "ป1" in t and "น1" in t and "จำนวน" in t and "พ1" in t
    st = next(s for s in S.values() if s.title.startswith("ตารางฐานราก"))
    t = st.texts()
    assert "GB1" in t and "C1" in t                           # the column schedule and the beam sections
    ee = next(s for s in S.values() if s.code == "EE-01")
    t = " ".join(ee.texts())
    assert "สัญลักษณ์งานระบบไฟฟ้า" in t and "รายละเอียดข้อกำหนด" in t
    t = " ".join(next(s for s in S.values() if s.code == "EE-02").texts())
    assert "kWh METER" in t and "RCBO" in t and "IEC 01" in t
    sn = next(s for s in S.values() if s.title == "แปลนระบบสุขาภิบาลชั้น 1")
    t = " ".join(sn.texts())
    assert "ถังบำบัด" in t and "Ø4\"S" in t and "Ø2\"W" in t
    m = next(s for s in S.values() if s.group == "M")
    assert "WALL TYPE" in " ".join(m.texts())             # the standard's M: wall-type units


def test_only_the_chosen_families():
    S = D.build_set(house(), INFO, ("S",))
    assert S and all(s.group == "S" for s in S)
    assert D.build_set(B.default_data(), INFO) == []


def test_dxf_holds_every_sheet_in_thai():
    S = D.build_set(house(), INFO)
    b = D.dxf_bytes(S)
    text = b.decode("cp874")
    assert "$DWGCODEPAGE\n3\nANSI_874" in text
    assert text.count("\n0\nTEXT\n") == sum(s.count("text") for s in S)
    assert "แปลนพื้นชั้น 1" in text and "%%c" in text and "?" not in \
        "".join(re.findall(r"\n1\n([^\n]*)", text))
    assert text.rstrip().endswith("EOF")
    # sheets side by side
    xs = [float(m) for m in re.findall(r"\n10\n([-\d.]+)", text)]
    assert max(xs) > (len(S) - 1) * D.PAPER[0]


def test_thai_wrap_keeps_syllables():
    lines = D._wrap("การติดตั้งให้เป็นไปตามมาตรฐานการติดตั้งทางไฟฟ้าสำหรับ"
                    "ประเทศไทยและข้อกำหนดของการไฟฟ้าส่วนภูมิภาค", 20)
    assert all(len(x) <= 20 for x in lines)
    marks = "ัิีึืุูำ่้๊๋์็ะา"
    assert all(x[0] not in marks for x in lines)
    assert "".join(lines) == ("การติดตั้งให้เป็นไปตามมาตรฐานการติดตั้งทางไฟฟ้า"
                              "สำหรับประเทศไทยและข้อกำหนดของการไฟฟ้าส่วนภูมิภาค")


def test_the_book_ends_with_por4():
    from core import wanic_std2569 as STD
    d = house()
    d["prices"] = {k: STD.sample_price(k) for k, _u in STD.PRICE_KEYS}
    d.update(province="ลพบุรี", price_month="ก.ย. 2569")
    S = D.build_set(d, dict(INFO, preparer="นายเวนิช ธัมมะวงษ์"))
    boq = [s for s in S if s.group == "BOQ"]
    assert boq and S[-len(boq):] == boq                   # at the end
    assert [s.code for s in boq] == [f"ปร.1-{i}" for i in
                                     range(1, len(boq) + 1)]
    first = " ".join(boq[0].texts())
    for t in ("แบบ ปร.1", "ค่างานต้นทุน", "สรุปงาน",
              "2. งานดิน", "3. งานฐานราก", "รวมค่าวัสดุและค่าแรงงาน", "ค่างานต้นทุน × Factor F",
              "รวมเป็นเงินทั้งสิ้น (รวม Factor F แล้ว)", "ราคานี้รวม Factor F แล้ว",
              "สถานที่ก่อสร้าง  จังหวัดลพบุรี", "แบบเลขที่  WN-001",
              "สำนักงานพาณิชย์จังหวัดลพบุรี", "หน่วย : บาท", "ราคาหน่วยละ",
              "จำนวนเงิน", "ค่าแรงงาน", f"แผ่นที่ 1 / {len(boq)}"):
        assert t in first, t
    allt = " ".join(t for s in boq for t in s.texts())
    assert "งานเตรียมพื้นที่" in allt and "งานดิน" in allt
    assert "ผู้ประมาณราคา" in " ".join(boq[-1].texts())
    # The summary total is the BOQ's total.
    from core import wanic_quantities as Q
    tt = Q.compute(d)["totals"]
    total = tt["total"]
    assert f"{total:,.2f}" in first
    assert tt["F"] > 1.0 and f"{tt['with_f']:,.2f}" in first and f"× {tt['F']:.4f}" in first
    # Without prices: the department's blank form.
    S2 = D.build_set(d, dict(INFO, boq_prices=False), ("BOQ",))
    assert S2 and all(s.group == "BOQ" for s in S2)
    assert f"{total:,.2f}" not in " ".join(S2[0].texts())


def test_simple_sections_leave_the_frame_to_the_structural_set():
    """family10 pp. 18–19: the architects' sections name only the roof and refer the frame to the S set."""
    d = house()
    d["settings"]["roof"] = "gable"
    for simple, want, gone in ((True, "โครงหลังคา ดูแบบวิศวกรรมโครงสร้าง", "แป "),
                               (False, "แป ", "โครงหลังคา ดูแบบวิศวกรรมโครงสร้าง")):
        S = D.build_set(d, dict(INFO, simple_sections=simple), ("A",))
        t = " ".join(" ".join(s.texts()) for s in S if s.title.startswith("รูปตัด ก-ก"))
        assert want in t and gone not in t, simple


def test_riser_and_load_schedule_match_the_panel():
    """family10 p. 65: the riser and the load schedule, the same circuits as the panel sheet."""
    from core import wanic_std_ee as EES
    S = D.build_set(house(), INFO, ("EE",))
    sh = next(s for s in S if s.title == "ไดอะแกรมไฟฟ้าแนวดิ่งและตารางโหลด")
    t = " ".join(sh.texts())
    E = D.elements(house()) if hasattr(D, "elements") else B.elements(house())
    P = EES.circuits(E)
    assert f"{P['va']:,}" in t and P["main"] in t
    assert len(EES.floor_loads(E)) == E["n"]
    assert sum(f["lights"] for f in EES.floor_loads(E)) == sum(int(c["load"].split()[0]) for c in P["circuits"]
                                                               if c["kind"] == "light")


def test_takeoff_pages_from_the_roof_to_the_piles():
    """Owner, 2 Dec: «แบบก่อสร้างพิมพ์เพื่อหารายการวัสดุ … ครบ ตั้งแต่หลังคา ถึงเสาเข็ม» — behind every plan a page of
    what was taken off, then a page showing where each piece is."""
    import copy
    from core import wanic_building as B
    from core import wanic_drawings as D
    d = B.default_data()
    rooms = [dict(id="r1", name="บันได", x=0, y=0, w=4, d=5), dict(id="r2", name="ห้องนอน", x=4, y=0, w=5, d=5)]
    d["floors"] = [dict(copy.deepcopy(d["floors"][0]), rooms=copy.deepcopy(rooms)) for _ in range(2)]
    d["floors"][0]["stairs"] = [{"id": "s1", "x": 1.6, "y": 2.4, "type": "U"}]
    sheets = D.build_set(d, {"project": "t", "takeoff_pages": True}, ("A", "S"))
    titles = [s.title for s in sheets]
    for plan in ("แปลนพื้นชั้น 1", "แปลนหลังคา", "แปลนฐานราก", "แปลนคานคอดิน พื้นชั้น 1", "แปลนคานหลังคา",
                 "แปลนโครงหลังคา"):
        i = titles.index(plan)
        assert titles[i + 1] == f"รายการวัสดุที่ถอดได้ — {plan}" and titles[i + 2] == f"ตำแหน่งในอาคาร — {plan}"
        if plan != "แปลนหลังคา":                       # a picture of every item (owner, 2 Dec)
            assert titles[i + 3].startswith(f"รูปประกอบรายการ — {plan}")
    t = " ".join(sheets[titles.index("รายการวัสดุที่ถอดได้ — แปลนฐานราก")].texts())
    assert "C1 ชั้น 1" in t and "F1" in t and "PC1" in t
    t = " ".join(sheets[titles.index("รายการวัสดุที่ถอดได้ — แปลนพื้นชั้น 1")].texts())
    assert "ST.1" in t
    t = " ".join(sheets[titles.index("รายการวัสดุที่ถอดได้ — แปลนโครงหลังคา")].texts())
    assert "จันทัน" in t and "แป" in t
    assert not any(s.title.startswith("รายการวัสดุ") for s in D.build_set(d, {"project": "t"}, ("A",)))


def test_dxf_has_no_empty_layer_and_converts_to_r2010():
    """Review 28 Dec: 8 empty layers in the R12 file; an R2010 copy for the CADs that read R12 badly."""
    import io
    import ezdxf
    S = D.build_set(house(), INFO)
    b = D.dxf_bytes(S)
    text = b.decode("cp874")
    table = text.split("\n2\nLAYER\n", 1)[1].split("\n0\nENDTAB\n", 1)[0]
    names = set(re.findall(r"\n0\nLAYER\n2\n([^\n]+)", "\n" + table))
    body = text.split("\n2\nENTITIES\n", 1)[1]
    used = set(re.findall(r"\n8\n([^\n]+)", body)) | {"0"}
    assert names and names <= used | {"0"}
    for empty in ("MASK", "SATTEXT", "HALO", "PHOTO"):
        if empty not in used:
            assert empty not in names
    doc = ezdxf.read(io.StringIO(D.dxf_r2010(b).decode("utf-8")))
    assert doc.dxfversion == "AC1024"
    assert any("แปลนพื้นชั้น 1" in (e.dxf.get("text", "") or "") for e in doc.modelspace().query("TEXT"))
