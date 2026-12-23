# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""Review 23 Dec: «แก้ไขให้ผ่าน» also fixes the detailing checks of step 8
(«ตรวจเหล็กเบอร์ PC1 ✗» while the fix said nothing failed), and a door on an
inner wall opens into the room it serves."""
from __future__ import annotations

from core import wanic_autodesign as AU
from core import wanic_building as B
from core import wanic_opening_sym as OS
from core import wanic_rc as R


def _house():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(id="r1", name="ห้องนั่งเล่น", x=0, y=0, w=5, d=4),
                  dict(id="r2", name="ห้องนอน", x=0, y=4, w=5, d=4)]
    return d


def test_a_crowded_stump_is_failing_and_the_fix_makes_it_pass():
    d = _house()
    lib = dict(d.get("library") or {})
    pc = dict(B.library_of(d)["PC1"], b=0.25, h=0.25, main="12-DB12")
    lib["PC1"] = pc
    d["library"] = lib
    assert not R.check("PC1", pc).ok                 # 3.7 cm between the bars, 4 cm the least
    assert "PC1" in AU.detail_failing(d)
    lines = AU.detail_fix(d)
    assert any(w.startswith("PC1 ") for w in lines)
    new = B.library_of(d)["PC1"]
    assert R.check("PC1", new).ok
    # never weaker: the same steel or more
    a0, a1 = R.parse_bar("12-DB12"), R.parse_bar(new["main"])
    assert a1.n * a1.area >= a0.n * a0.area - 1e-9
    assert "PC1" not in AU.detail_failing(d)


def test_an_inner_door_opens_into_the_bedroom_not_the_hall():
    rooms = [{"x": 0, "y": 0, "w": 6, "d": 2, "name": "โถงทางเดิน"},
             {"x": 0, "y": 2, "w": 3, "d": 3, "name": "ห้องนอน"}]
    n = OS.into_side((0.5, 2.0), (1.5, 2.0), rooms)
    assert n[1] > 0                                    # +y: into the bedroom
