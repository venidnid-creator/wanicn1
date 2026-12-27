# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แบ็กอัพชีต (owner 26 Dec): the take-off member by member, piles to roof, summed and checked against the BOQ."""
from __future__ import annotations

import io
import zipfile

from core import wanic_backup as BK
from core import wanic_quantities as Q
from core import wanic_takeoff as T


def _house(pile=False):
    from core import wanic_house_gallery as G
    from core import wanic_autodesign as AU
    d = G.house_data("DPT-413")
    d["province"] = "ขอนแก่น"
    if pile:
        d["foundation"] = "pile"
    AU.design(d)
    return d


def test_every_member_is_listed_and_every_part_equals_the_boq():
    r = Q.compute(_house())
    parts = BK.build(r)
    titles = [p["title"] for p in parts]
    for want in ("ขุดดิน", "คอนกรีตฐานราก", "เสาตอม่อ", "คานคอดิน", ". เสา", "คานชั้นบน", "คานหลังคา", "พื้น",
                 "รายการอื่น"):
        assert any(want in t for t in titles), want
    ok, n = BK.summary(parts)
    assert n >= 10 and ok == n
    foot = next(p for p in parts if "คอนกรีตฐานราก" in p["title"])
    assert len(foot["rows"]) == len(__import__("core.wanic_building", fromlist=["x"]).elements(_house())["footings"])
    assert all("-" in row["where"] for row in foot["rows"])                  # on the grid: «C-1»
    gb = next(p for p in parts if "คานคอดิน" in p["title"])
    assert "→" in gb["rows"][0]["where"] and "ครึ่งเสา" in gb["rows"][0]["how"]
    # nothing in the bill is left out: the structural lines and the rest together are every line
    rest = next(p for p in parts if "รายการอื่น" in p["title"])
    checked = {d for p in parts for c in p["checks"] for d in c.get("descs") or []}   # bar checks: no line
    assert len(rest["rows"]) + len(checked) == len(r["lines"])


def test_piles_are_counted_per_footing():
    r = Q.compute(_house(pile=True))
    parts = BK.build(r)
    pile = next((p for p in parts if "เสาเข็ม" in p["title"]), None)
    assert pile and pile["checks"] and all(c["ok"] for c in pile["checks"])


def test_the_sheet_is_in_the_workbook_with_signatures():
    r = Q.compute(_house())
    td = {"rates": Q.to_rates(r), "settings": {"project": "ทดสอบ"}}
    xb = T.boq_xlsx_bytes(T.compute([], td), T.settings_of(td), backup=r)
    z = zipfile.ZipFile(io.BytesIO(xb))
    assert "แบ็กอัพชีต" in z.read("xl/workbook.xml").decode("utf-8")
    sh = T.backup_sheet(r)
    text = " ".join(str(c) for row in sh.rows for c, _st in row)
    assert "ผู้ถอดแบบคำนวณปริมาณงาน" in text and "✔ ตรงกับ BOQ" in text


def test_every_part_has_a_picture_in_the_sheet():
    """รูปประกอบ (owner 26 Dec): one picture a structural part, with the first member's sizes, in the workbook."""
    from core import wanic_backup_pics as BP
    r = Q.compute(_house())
    parts = [p for p in BK.build(r) if p.get("sec")]
    for p in parts:
        png = BP.picture(p["sec"], p["dims"], p["mark"])
        assert png and png[:8] == b"\x89PNG\r\n\x1a\n", p["title"]
    sh = T.backup_sheet(r)
    # a picture a member type (one for the footing's other parts); a type with nothing to draw has none
    want = sum(1 for p in parts for i, cd in enumerate(p["cards"][:1 if p["sec"] in T.ONE_CARD else T.MAX_CARDS])
               if (i == 0 or p["sec"] not in T.PIC_ONCE) and BP.picture(p["sec"], {**cd["dims"], "bars": cd["row"].get("bars") or []}, cd["mark"]))
    assert len(sh.images) == want >= len(parts)
    td = {"rates": Q.to_rates(r), "settings": {}}
    z = zipfile.ZipFile(io.BytesIO(T.boq_xlsx_bytes(T.compute([], td), T.settings_of(td), backup=r)))
    names = z.namelist()
    assert sum(n.startswith("xl/media/") for n in names) == want
    assert any(n.startswith("xl/drawings/drawing") for n in names)
    assert "image/png" in z.read("[Content_Types].xml").decode()


def test_every_trade_is_taken_off_piece_by_piece():
    """Owner 26 Dec (the reference screens, «ทุกๆ งาน»): walls, wall tiles, stairs, doors and windows, floors,
    ceilings, the roof frame and the roof planes each member by member, a card a type, the bars a member —
    and every part, its bars too, equal to the BOQ."""
    r = Q.compute(_house(pile=True))
    parts = BK.build(r)
    by = {p.get("sec"): p for p in parts}
    for sec in ("wall", "stair", "opening", "floor", "ceiling", "roof_steel", "roof"):
        assert sec in by and by[sec]["rows"] and by[sec]["cards"], sec
        assert all(c["ok"] for c in by[sec]["checks"]), sec
    ok, n = BK.summary(parts)
    assert ok == n
    bars = [c for p in parts for c in p["checks"] if c["line"].startswith("เหล็กเสริม")]
    assert bars and all(c["ok"] for c in bars)                 # each member's bars add up to the BOQ's
    beam = by["beam"]["cards"][0]
    assert any("เหล็กปลอก" in t for t in beam["lines"]) and any("เหล็กบน" in t for t in beam["lines"])
    wall = by["wall"]["cards"][0]["lines"]
    assert any("ช่องเปิด" in t for t in wall) and by["wall"]["rollup"]
    roof = by["roof"]["cards"][0]["lines"]
    assert any("cos" in t for t in roof)
    foot = by["footing"]["cards"][0]["lines"]
    assert any("ผังเข็ม" in t for t in foot)
    from core import wanic_backup_pics as BP
    for sec in ("wall", "stair", "opening", "floor", "ceiling", "roof_steel", "roof", "column", "beam"):
        cd = by[sec]["cards"][0]
        png = BP.picture(sec, {**cd["dims"], "bars": cd["row"].get("bars") or []}, cd["mark"])
        assert png and png[:4] == b"\x89PNG", sec


def test_the_trade_tables_equal_the_backup_sheet_and_are_in_the_workbook():
    """ตารางถอดแบบแยกหมวด (owner 27 Dec, the two take-off workbooks): one row a member type, every quantity a
    column — each column total is the same number as its part of the แบ็กอัพชีต."""
    r = Q.compute(_house(pile=True))
    tabs = {t["title"]: t for t in BK.tables(r)}
    rows = r["backup"]
    qty = lambda sec: round(sum(x["qty"] for x in rows if x["sec"] == sec), 3)
    f = tabs["ก. ฐานราก"]
    assert abs(f["total"][12] - qty("footing")) < 0.01 and abs(f["total"][13] - qty("footing_form")) < 0.01
    # ถมดินคืน (owner 27 Dec): the holes less the stumps below the ground = the bill's line
    st = tabs["ข. เสาตอม่อ"]
    assert abs(f["total"][9] - st["total"][7] - qty("fill")) < 0.01
    fill = next(p for p in BK.build(r) if p.get("sec") == "fill")
    assert fill["checks"] and all(c["ok"] for c in fill["checks"])
    assert abs(f["total"][8] - qty("dig")) < 0.01 and f["total"][1] == sum(1 for x in rows if x["sec"] == "footing")
    assert abs(tabs["ค. เสา (แยกชั้น)"]["total"][6] - qty("column")) < 0.01
    beam = tabs["ง. คาน"]
    assert abs(beam["total"][6] - qty("ground_beam") - qty("beam") - qty("roof_beam")) < 0.01
    assert abs(tabs["ช. ผนัง"]["total"][8] - qty("wall")) < 0.01
    assert abs(tabs["ญ. ประตู-หน้าต่าง"]["total"][8] - qty("opening")) < 0.01
    # owner 27 Dec (the takeoff workbooks): lintels by size, fixtures room by room, the PE sheet — each part
    # adds up to its bill line
    for sec_ in ("lintel", "sanitary", "plastic"):
        part = next((p for p in BK.build(r) if p.get("sec") == sec_), None)
        assert part and part["checks"] and all(c["ok"] for c in part["checks"]), sec_
    summ = next(t for k, t in tabs.items() if k.startswith("ฐ."))
    assert sum(1 for x in summ["rows"] if isinstance(x, list)) == len(r["lines"])
    assert any(isinstance(x, dict) for x in summ["rows"])                  # the หมวดงาน headings
    td = {"rates": Q.to_rates(r), "settings": {"project": "ทดสอบ"}}
    xb = T.boq_xlsx_bytes(T.compute([], td), T.settings_of(td), backup=r)
    assert "ตารางถอดแบบ" in zipfile.ZipFile(io.BytesIO(xb)).read("xl/workbook.xml").decode("utf-8")


def test_the_parts_are_numbered_without_gaps():
    """Review 28 Dec: a house on spread footings, one storey, no stair — «ไม่มีหมวด 1, 10, 13»."""
    import re
    parts = BK.build(Q.compute(_house()))
    majors = [int(m.group(1)) for m in (re.match(r"(\d+)\. ", p["title"]) for p in parts) if m]
    assert majors == list(range(1, len(majors) + 1))
