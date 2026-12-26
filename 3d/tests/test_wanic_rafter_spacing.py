"""ระยะจันทัน (owner 26 Dec «ระยะจันทัน สั่งแล้ว ไม่ขยับ»): the set spacing moves the rafters; on a minimal roof
a value over the 0.80 m limit is shown back as 0.80 in the field, not dropped without a word."""
from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from core import wanic_building as B
from core import wanic_house_gallery as G
from core.scene import Scene
from tests.test_wanic_building import _App

_app = QApplication.instance() or QApplication([])


def _rafters(d):
    gs, _c = B.build(d, ("roof",))
    return [g for g in gs if ((g.ext or {}).get(B.EXT_KEY) or {}).get("kind") == "rafter"]


def test_a_closer_spacing_lays_more_rafters_on_a_minimal_roof():
    d = G.house_data("WANICNSURVEY-MINIMAL-1-008")
    d["settings"]["roof"] = "mini3"
    n = {}
    for sp in (0.8, 0.5, 1.5):
        e = copy.deepcopy(d)
        e["settings"]["rafter_sp"] = sp
        n[sp] = len(_rafters(e))
    assert n[0.5] > n[0.8]
    assert n[1.5] == n[0.8]                      # the minimal roof's limit


def test_the_field_shows_the_limit_on_a_minimal_roof():
    from plugins.wanic_building import BuildingPanel
    panel = BuildingPanel(_App(Scene()))
    i = panel.roof.findData("mini3")
    assert i >= 0
    panel.roof.setCurrentIndex(i)
    f = panel.fields["rafter_sp"]
    f.setValue(1.20)
    panel._rafter_cap()
    assert abs(f.value() - B.MINI_RAFTER_SP) < 1e-9
    assert "ไม่เกิน" in panel.status.text()
    f.setValue(0.55)
    panel._rafter_cap()
    assert abs(f.value() - 0.55) < 1e-9
