# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""แสดงอาคาร 4D (owner, 3 Dec «เพิ่มอีก 1 ปุ่ม … แสดงอาคารที่สร้างให้โมเดลในรูป 4D สวยๆ อลังการ»): the model
built up on the project's own CPM plan, and everything put back when it closes."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core import wanic_4d as F4
from core import wanic_building as B
from core import wanic_quantities as Q
from core import wanic_rc as R
from core import wanic_schedule as SC
from core import wanic_std2569 as S

_KEEP = []


def _job(n=2):
    d = B.default_data()
    R.apply_grid(d, [4.0, 4.0], [4.0, 3.0], n)
    d["province"] = "ขอนแก่น"
    d["prices"] = {k: S.sample_price(k) for k in S.SAMPLE_PRICES}
    return d


def test_pieces_go_to_the_task_that_builds_them():
    assert F4.classify("structure", "footing") == ("earth", 1)
    assert F4.classify("structure", "beam", "GB1") == ("frame", 0)
    assert F4.classify("structure", "beam", "B1") == ("frame", 2)
    assert F4.classify("roof", "tiebeam")[0] == "roof"             # a roof's tie beam is not the frame's
    assert F4.classify("roof", "tiles") == ("roof", 4)
    assert F4.classify("structure", "plaster") == ("wall", 1)
    assert F4.classify("structure", "ground_rod")[0] == "mep"
    assert F4.classify("roof", "eave_gutter")[0] == "outside"


def _items(d):
    import math
    out = []
    for i, (part, kind, mark, z0, z1) in enumerate((
            ("structure", "footing", "F1", -1.5, -1.2), ("structure", "stump", "PC1", -1.2, -0.2),
            ("structure", "beam", "GB1", -0.4, 0.0), ("structure", "column", "C1", 0.0, 3.0),
            ("structure", "beam", "B1", 2.6, 3.0), ("structure", "slab", "S1", 2.9, 3.0),
            ("structure", "column", "C1", 3.0, 6.0), ("structure", "beam", "RB1", 5.6, 6.0),
            ("roof", "rafter", "", 6.0, 7.5), ("roof", "tiles", "", 6.1, 7.6),
            ("structure", "wall", "", 0.0, 2.6), ("structure", "plaster", "", 0.0, 2.6))):
        x = math.cos(i) * 2
        out.append((f"g{i}", part, kind, mark, (x, 0.0, z0, x + 0.2, 0.2, z1)))
    return out


def test_the_frame_rises_floor_by_floor_on_the_plan_days():
    d = _job(2)
    plan = SC.plan(Q.priced(d), d)
    assert plan.days > 0
    tl = F4.build(_items(d), plan)
    by = {p.ref: p for p in tl.pieces}
    seq = ["g0", "g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "g9"]
    days = [by[k].day for k in seq]
    assert days == sorted(days)                                       # footing … roof, in order
    assert by["g3"].floor == 0 and by["g6"].floor == 1
    t = {x.key: x for x in plan.tasks}
    assert t["frame0"].es <= by["g3"].start and by["g5"].day <= t["frame0"].ef + 1e-9
    assert t["frame1"].es - 1e-9 <= by["g6"].start
    assert by["g10"].day < by["g11"].day                              # walls, then the plaster on them
    assert tl.days == plan.days and tl.value > 0
    assert tl.progress(tl.days) == 100.0 and tl.progress(0) == 0.0
    assert len(tl.shown(tl.days)) == len(tl.pieces) and not tl.shown(-1)
    assert tl.doing(by["g3"].start + 1e-3)                            # the HUD says what is going on


def test_without_prices_the_usual_order_still_plays():
    tl = F4.build(_items(None), None)
    assert tl.days > 0 and tl.tasks                                  # the Gantt has its rows
    order = [p.day for p in sorted(tl.pieces, key=lambda p: p.ref)]
    assert max(order) == tl.days
    assert F4.date_of("2026-12-03", 0) == "3 ธ.ค. 2569"
    assert F4.date_of("2026-12-05", 1) == "7 ธ.ค. 2569"               # Sunday off on a 6-day week


def test_4d_button_plays_the_building_and_puts_everything_back():
    from views.main_window import MainWindow
    win = MainWindow(defer_extensions=True)
    _KEEP.append(win)
    win.show()
    QApplication.processEvents()
    win.load_extensions()
    QApplication.processEvents()
    bp = win._wanic_building
    bp._write(_job(1))
    bp.build(("structure", "roof"))
    groups = B.generated(win.viewport.scene)
    assert groups
    cam = win.viewport.camera
    before = (cam.target.x(), cam.target.y(), cam.distance, cam.yaw, cam.pitch)
    mats = {id(g): getattr(g, "material", None) for g in groups}
    bp.show_4d()
    pl = win.viewport._player4d
    assert pl is not None and pl.tl.days > 0
    pl.pause()
    pl.seek(0.0)
    assert any(g.hidden for g in groups)                             # nothing built yet but the site
    mid = next(p for p in pl.tl.pieces if p.task == "wall" and p.step == 0)
    pl.seek(mid.day + 1e-6)
    assert not mid.ref.hidden and mid.ref.material["color"] == F4.BRICK
    pl.seek(pl.tl.days)
    assert not any(g.hidden for g in groups)
    pl.close_player()
    QApplication.processEvents()
    assert win.viewport._player4d is None
    assert not any(g.hidden for g in groups)
    assert all(getattr(g, "material", None) == mats[id(g)] for g in groups)
    assert (cam.target.x(), cam.target.y(), cam.distance, cam.yaw, cam.pitch) == before


def test_sequence_builds_from_the_piles_to_the_roof_floor_by_floor():
    """ลำดับขั้นตอนการก่อสร้าง (owner, 3 Dec «การสร้าง ให้สร้างจากเสาเข็มถึงหลังคา»): one step after the other."""
    tl = F4.sequence(_items(None))
    names = [s[4].split(": ", 1)[1] for s in tl.steps]
    assert names[:3] == ["ขุดดิน เทฐานราก", "หล่อตอม่อ", "หล่อคานคอดิน"]
    assert names.index("หล่อเสา ชั้น 1") < names.index("หล่อคาน ชั้น 2") < names.index("เทพื้น ค.ส.ล. ชั้น 2") \
        < names.index("หล่อเสา ชั้น 2") < names.index("หล่อคานรับหลังคา") < names.index("โครงหลังคา จันทัน") \
        < names.index("มุงหลังคา") < names.index("ก่อผนัง ชั้น 1")
    for (a0, a1, *_r), (b0, _b1, *_s) in zip(tl.steps, tl.steps[1:]):
        assert a1 <= b0 + 1e-9                                       # never two steps at once
    by = {p.ref: p for p in tl.pieces}
    assert by["g0"].day < by["g1"].day < by["g3"].day < by["g6"].day < by["g8"].day < by["g10"].day
    assert tl.progress(tl.days) == 100.0 and tl.steps[0][4].startswith("ขั้นที่ 1/")
