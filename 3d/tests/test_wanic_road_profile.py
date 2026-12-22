# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""ข้อ 56 (owner, 19–20 Dec): ถนน คสล. / ถนนลาดยาง ตามมาตรฐาน ทช. / ทล. in the Profile panel — the layers of
the standard tables, the shoulders in their material, dowels, tie bars, mesh and forms in the model, and a BOQ
measured from the very pieces placed."""
from __future__ import annotations

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core import wanic_pavement as V
from core import wanic_road_detail as WD
from core import wanic_road_profile as RP
from core.bim import face_set_volume
from core.history import History
from core.scene import Scene

_app = QApplication.instance() or QApplication([])


def _spec(**kw):
    s = RP.default_spec()
    s.update(path=[(0.0, 0.0, 0.0), (50.0, 0.0, 0.0)])
    s.update(kw)
    return s


def _row(boq, word):
    return next(r for r in boq if word in r[0])


def test_the_drr_table_gives_the_layers_by_adt_and_cbr():
    layers, note = RP.standard_layers(_spec(adt=1000, cbr=4))
    assert [round(t, 2) for _n, t, _c in layers] == [0.20, 0.10, 0.20, 0.20]
    assert "ทถ-2-201(1)" in note
    layers, _ = RP.standard_layers(_spec(standard="drr-ac-t", adt=1500, cbr=6, years=7))
    assert layers[0][1] == 0.05 and "AC" in layers[0][0]
    assert isinstance(RP.build(_spec(adt=999999)), str)          # beyond the table: a reason, no road
    layers, _ = RP.standard_layers(_spec(standard="doh-rc", thick=[0.28]))
    assert layers[0][1] == 0.28                                   # the user's thickness


def test_concrete_road_pieces_and_quantities():
    got = RP.pieces(_spec())
    names = [p[0] for p in got["parts"]]
    assert any("ไหล่ทางหินคลุก (ซ้าย)" == n for n in names) and any("ไหล่ทางหินคลุก (ขวา)" == n for n in names)
    assert any("Dowel RB25" in n for n in names) and any("Tie bar DB12" in n for n in names)
    assert any("เหล็กตะแกรง" in n for n in names) and "ไม้แบบข้าง" in names
    b = got["boq"]
    # the slab: 6.00 × 0.20 × 50 m + 5 %
    assert math.isclose(_row(b, "คอนกรีต fc'")[2], 6.0 * 0.20 * 50 * 1.05, rel_tol=1e-9)
    # dowels: 4 joints × 2 lanes × ((3.00 − 0.30) / 0.30 + 1) — the road panel's own count
    assert got["joints"] == 4 and got["dowels"] == 4 * 2 * 10
    assert _row(b, "Dowel RB25")[2] == 80
    ds = RP._design(_spec(), got["layers"], 50.0)
    assert WD.quantities(ds)["bay"]["dowels"] * 4 == got["dowels"]
    assert got["ties"] == 100 and _row(b, "Tie bar DB12 ยาว")[2] == 100
    assert math.isclose(_row(b, "ไม้แบบข้าง")[2], 2 * 50 * 0.20)
    assert _row(b, "ยาแนวรอยต่อ")[2] == (4 * 6.0 + 50.0) * WD.SEAL_L_PER_M


def test_the_model_is_the_boq():
    gs = RP.build(_spec())
    slab = next(g for g in gs if g.name.endswith("ผิวทางคอนกรีตเสริมเหล็ก"))
    assert math.isclose(face_set_volume(list(slab.mesh.faces)), 6.0 * 0.20 * 50, rel_tol=1e-6)
    rec = RP.record(gs[0])
    conc = _row(rec["boq"], "คอนกรีต fc'")[2]
    assert math.isclose(conc, face_set_volume(list(slab.mesh.faces)) * 1.05, rel_tol=1e-6)
    layers = {g.layer for g in gs}
    assert {"ไม้แบบ", "เหล็กเดือย", "เหล็กยึด", "เหล็กเสริม"} <= layers
    assert all(RP.record(g)["road"] == rec["road"] for g in gs)


def test_steel_follows_the_standard_tables():
    (d_l, s_l), (d_t, s_t), (dd, dl, dsp), lo, tr = RP._steel(_spec(), RP.standard_layers(_spec())[0])
    t = V.temperature_steel(20, 3.0)
    assert lo == t["long"] and tr == t["trans"]
    row = next(r for r in V.DOWELS if 20 <= r[0])
    assert (dd, dl, dsp) == (row[1], row[2] / 100, row[3] / 100)


def test_an_l_shaped_line_mitres_and_keeps_the_volume():
    sp = _spec(path=[(0, 0, 0), (30, 0, 0), (30, 40, 0)], steel=False)
    gs = RP.build(sp)
    slab = next(g for g in gs if g.name.endswith("ผิวทางคอนกรีตเสริมเหล็ก"))
    assert math.isclose(face_set_volume(list(slab.mesh.faces)), 6.0 * 0.20 * 70, rel_tol=1e-6)
    assert not any("เหล็กตะแกรง" in g.name for g in gs)
    assert _row(RP.record(gs[0])["boq"], "เหล็กเสริมตะแกรง")[2] > 0      # the BOQ still counts the steel


def test_asphalt_road_prime_and_tack_over_what_they_cover():
    got = RP.pieces(_spec(standard="doh-ac", shoulder_material="same"))
    b = got["boq"]
    ac = _row(b, "Binder")[2]
    assert math.isclose(_row(b, "PRIME COAT")[2], ac)
    assert math.isclose(_row(b, "TACK COAT")[2], _row(b, "Wearing")[2])
    assert ac >= 8.0 * 50                                        # it covers the shoulders too
    assert not any("Dowel" in r[0] for r in b)


def test_the_panel_box_builds_and_lists_the_boq(monkeypatch):
    from core.wanic_road_profile_ui import RoadStandardBox

    class _Vp:
        def __init__(self, scene):
            self.scene = scene
            self.history = History(scene)

        def update(self):
            pass

        def flash_status(self, *a):
            self.last = a

    class _App:
        def __init__(self):
            self.scene = Scene()
            self.viewport = _Vp(self.scene)
    app = _App()
    box = RoadStandardBox(app, lambda: ([(0.0, 0.0, 0.0), (20.0, 0.0, 0.0)], False))
    assert box.layers.rowCount() == 4
    box.layers.item(0, 1).setText("25")
    gs = box.make()
    assert gs and all(g in app.scene.groups for g in gs)
    assert box.boq.rowCount() == len(RP.roads(app.scene)[0]["boq"])
    assert "หนา 25 ซม." in RP.roads(app.scene)[0]["boq"][1][0]
    assert {"ถนน: ผิวทางคอนกรีตเสริมเหล็ก", "ไม้แบบ"} <= {ly.name for ly in app.scene.layers}
    app.viewport.history.undo()
    assert not RP.roads(app.scene)
    assert RP.boq_csv([("x", [("a", "ม.", 1.0)])]).startswith("﻿")
