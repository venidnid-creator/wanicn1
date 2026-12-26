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
    for want in ("ขุดดิน", "คอนกรีตฐานราก", "เสาตอม่อ", "คานคอดิน", "9. เสา", "คานชั้นบน", "คานหลังคา", "พื้น",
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
    checked = sum(len(c["line"].split(" + ")) for p in parts for c in p["checks"])
    assert len(rest["rows"]) + checked == len(r["lines"])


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
    assert len(sh.images) == len(parts)
    td = {"rates": Q.to_rates(r), "settings": {}}
    z = zipfile.ZipFile(io.BytesIO(T.boq_xlsx_bytes(T.compute([], td), T.settings_of(td), backup=r)))
    names = z.namelist()
    assert sum(n.startswith("xl/media/") for n in names) == len(parts)
    assert any(n.startswith("xl/drawings/drawing") for n in names)
    assert "image/png" in z.read("[Content_Types].xml").decode()
