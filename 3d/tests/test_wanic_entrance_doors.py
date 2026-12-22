# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข้อ 57 (owner, 20 Dec, 20 photos): ประตูทางเข้าหลัก — pivot and double leaves, side lights on one or both
sides, transoms, glass grids, grooved / slatted / herringbone faces, long pull bars; in the 3D, the picker's
thumbnails and the BOQ."""
from __future__ import annotations

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import wanic_building as B
from core import wanic_catalog as CAT
from core import wanic_quantities as Q

CODES = [f"D{i}" for i in range(301, 321)]


def test_twenty_entrance_sets_in_their_family():
    for c in CODES:
        sp = CAT.OPENING_TYPES[c]
        assert sp["kind"] == "door" and sp["family"] == CAT.ENTRANCE_FAMILY
        assert sp["handle"] == "bar"
    assert sum(1 for c in CODES if CAT.OPENING_TYPES[c].get("pivot")) == 3
    assert {CAT.OPENING_TYPES[c].get("face") for c in CODES} >= {"hgroove", "vgroove", "vglass", "chevron",
                                                                  "pinstripe"}
    assert {CAT.OPENING_TYPES[c].get("side_kind") for c in CODES} >= {"glass", "grid", "slit", "slat"}
    assert "D101" in CAT.OPENING_TYPES and CAT.OPENING_TYPES["D101"]["family"] != CAT.ENTRANCE_FAMILY


def test_side_panels_on_both_sides_and_their_glass():
    sp = CAT.OPENING_TYPES["D305"]                    # double leaf, clear side lights both sides
    assert CAT.side_panels(sp, 2.80) == [(0.0, 0.50), (2.30, 0.50)]
    assert math.isclose(CAT.side_glass_area(sp, 2.80, 2.40), 2 * 0.50 * 2.40)
    assert CAT.side_panels(CAT.OPENING_TYPES["D301"], 1.70) == [(0.0, 0.45)]
    assert CAT.side_panels({"side": 0.4}, 1.3) == [(0.9, 0.4)]          # the old sets: on the right
    slit = CAT.OPENING_TYPES["D315"]
    assert math.isclose(CAT.side_glass_area(slit, 2.90, 2.40), 2 * 0.14 * 2.40)
    assert CAT.side_glass_area(CAT.OPENING_TYPES["D312"], 2.80, 2.40) == 0.0   # slats: no glass


def test_grids_of_side_lights_and_transom_are_measured():
    sp = CAT.OPENING_TYPES["D304"]                    # grid side lights (2x6) + transom grid (10x2)
    hh = 2.80 - 0.45
    want = 2 * ((2 - 1) * hh + (6 - 1) * 0.50) + (10 - 1) * 0.45 + (2 - 1) * 2.80
    assert math.isclose(CAT.grid_length(sp, 2.80, 2.80), want)
    extra = CAT.opening_extras(sp, 2.80, 2.80)
    assert "มือจับก้านยาว" in extra and "ติดตายข้าง 2 ข้าง" in extra and "เซาะร่องแนวนอน" in extra


@pytest.mark.parametrize("code", CODES)
def test_every_set_builds_in_3d_at_its_size(code):
    sp = CAT.OPENING_TYPES[code]
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนั่งเล่น", x=0, y=0, w=6, d=5)]
    d["floors"][0]["openings"] = [{"id": "o1", "type": "door", "style": code, "x": 3.0, "y": 0.0}]
    groups, count = B.structure_members(d)
    door = next(g for g in groups if g.ext[B.EXT_KEY]["kind"] == "door")
    ps = [v.position for v in door.mesh.vertices]
    assert count["door"] == 1 and code in door.name
    hh = max(p.z() for p in ps) - min(p.z() for p in ps)
    assert 2.29 <= hh <= sp["h"] + 1e-6                   # its height, under the beam of a 3.00 m storey
    assert math.isclose(max(p.x() for p in ps) - min(p.x() for p in ps), sp["w"], abs_tol=0.02)
    # far more pieces than a plain leaf: grooves, slats, bars
    assert len(door.mesh.faces) > 60


def test_both_side_lights_are_glass_in_the_model():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนั่งเล่น", x=0, y=0, w=6, d=5)]
    d["floors"][0]["openings"] = [{"id": "o1", "type": "door", "style": "D305", "x": 3.0, "y": 0.0}]
    groups, _ = B.structure_members(d)
    door = next(g for g in groups if g.ext[B.EXT_KEY]["kind"] == "door")
    glass_x = [getattr(v, "position", v).x() for f in door.mesh.faces if f.attrs.get("opacity") for v in f.vertices]
    assert min(glass_x) < 3.0 - 1.40 + 0.6 and max(glass_x) > 3.0 + 1.40 - 0.6   # a light at each side


def test_thumbnail_shows_both_side_lights_and_the_face():
    sk = CAT.opening_sketch(CAT.OPENING_TYPES["D305"])
    fixed = [r for r in sk if r[4] == "fixed"]
    assert any(r[2] < 0.25 for r in fixed) and any(r[0] > 0.75 for r in fixed)
    leaves = [r for r in sk if r[4] == "leaf"]
    assert len(leaves) == 2 and all(0.15 < r[0] < 0.85 for r in leaves)
    assert sum(1 for r in sk if r[4] == "bar") > 10                     # the grooves


def test_the_boq_bills_the_side_glass():
    d = B.default_data()
    d["floors"][0]["rooms"] = [dict(name="ห้องนั่งเล่น", x=0, y=0, w=6, d=5)]
    d["floors"][0]["openings"] = [{"id": "o1", "type": "door", "style": "D305", "x": 3.0, "y": 0.0}]
    r = Q.compute(d)
    ln = next(ln for ln in r["lines"] if "D305" in ln["desc"] and "ช่องแสงข้าง" in ln["desc"])
    assert math.isclose(ln["qty"], 2 * 0.50 * 2.40 * CAT.SQFT_PER_M2, rel_tol=1e-3)   # the BOQ's 2 decimals
