# SPDX-License-Identifier: GPL-3.0-or-later
"""LANDSHEET and STATELAND: the Department of Lands' sheets 1:4,000 and the One Map layers, headless and in the window."""
from __future__ import annotations

import math

import pytest

from core.commands import History
from core.document import Document
from core.georef import Georef, SetGeorefCommand
from plugins.terreno import landsheet as L
from plugins.terreno import tools
from tools.base import ToolContext

WGS = Georef(47, True)
# the middle of sheet 4936II9400 on WGS84, as the 3D program's survey panel gives it
MIDDLE = (594667.213, 1501302.813)


class _Harness:
    def __init__(self, georef=WGS):
        self.document = Document.new()
        self.history = History(self.document)
        if georef:
            self.history.execute(SetGeorefCommand(georef))
        self.finished, self.echoed, self.prompts = False, [], []
        services = type("S", (), {"document": self.document, "window": None})()
        self.ctx = ToolContext(execute=self.history.execute, prompt=self.prompts.append, echo=self.echoed.append,
                               finish=lambda: setattr(self, "finished", True), undo_last=self.history.undo,
                               services=services)

    def run(self, name):
        tool = tools.TOOL_CLASSES[name](self.ctx)
        tool.start()
        return tool

    @property
    def msp(self):
        return self.document.doc.modelspace()


def box(x, y, r):
    return [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]


def test_the_manuals_example_and_the_3d_programs_corners():
    assert L.number(594000, 1500000, 47) == "4936II9400"
    (name, corners), = L.sheets(WGS, box(*MIDDLE, 100))
    assert name == "4936II9400"
    assert corners[0] == pytest.approx((593667.213, 1500302.811), abs=0.002)
    assert corners[2] == pytest.approx((595667.214, 1502302.814), abs=0.002)


def test_numbers_agree_with_the_1_50000_grid_in_both_zones():
    everest = L.EVEREST_1830
    for lat, lon, sheet in ((13.6, 100.6, "5136II"), (13.8, 100.6, "5136I"), (13.6, 100.4, "5036II"),
                            (18.8, 98.9, "4746I"), (18.6, 98.6, "4746II"), (15.2, 104.8, "5939II")):
        zone = 47 if lon < 102 else 48
        e, n = L.datum.utm_forward(lat, lon, zone, True, everest)
        # 1:50,000: column 49 at 99.5°E, row 36 at 13.5°N, half a degree each; quarters clockwise from the north-east
        col, row = math.floor(lon * 2) - 150, math.floor(lat * 2) + 9
        east, north = lon * 2 % 1 >= .5, lat * 2 % 1 >= .5
        q = {(1, 1): "I", (1, 0): "II", (0, 0): "III", (0, 1): "IV"}[int(east), int(north)]
        assert L.number(e, n, zone).startswith(f"{col}{row}{q}")


def test_only_the_sheets_the_area_really_touches():
    x, y = MIDDLE
    assert len(L.sheets(WGS, box(x, y, 1500))) == 9
    # a triangle over the lower left half leaves out the far corner
    r = 2900
    names = [n for n, _c in L.sheets(WGS, [(x - r, y - r), (x + r, y - r), (x - r, y + r)])]
    assert "4936II9400" in names and "4936II9602" not in names


def test_landsheet_draws_frames_and_numbers_and_undoes():
    h = _Harness()
    tool = h.run("LANDSHEET")
    tool.on_selection([])
    tool.on_point((MIDDLE[0] - 1500, MIDDLE[1] - 100))
    tool.on_point((MIDDLE[0] + 100, MIDDLE[1] + 100))
    assert not h.finished and "2000" in h.prompts[-1]
    tool.on_enter()
    assert h.finished and "4936II9400" in h.echoed[-1] and "4936II9200" in h.echoed[-1]
    assert sorted(t.dxf.text for t in h.msp.query("TEXT")) == ["4936II9200", "4936II9400"]
    assert {e.dxf.layer for e in h.msp} == {L.LAYER} and len(h.msp.query("LWPOLYLINE")) == 2
    h.history.undo()
    assert not len(h.msp) and L.LAYER not in h.document.doc.layers


def test_landsheet_refuses_what_it_cannot_do():
    for georef in (None, Georef(19), Georef(47)):          # none, Peru, and the southern hemisphere
        h = _Harness(georef)
        h.run("LANDSHEET")
        assert h.finished and h.echoed and not len(h.msp)
    h = _Harness()
    tool = h.run("LANDSHEET")
    tool.on_selection([])
    tool.on_point((500000, 1000000))
    tool.on_point((600000, 1500000))
    tool.on_enter()
    assert h.finished and not len(h.msp) and "400" in h.echoed[-1]


def test_a_drawing_on_indian_1975_keeps_whole_kilometres():
    pytest.importorskip("pyproj")
    (name, corners), = L.sheets(Georef(crs="EPSG:24047"), box(595000, 1501000, 100))
    assert name == "4936II9400" and corners[0] == (594000, 1500000)


def test_stateland_makes_the_layers_and_moves_the_lines():
    h = _Harness(None)
    tool = h.run("STATELAND")
    tool.on_selection([])
    tool.on_enter()
    layers = h.document.doc.layers
    assert all(L.layer_name(c) in layers for c in L.STATE_LAND) and h.finished
    one = layers.get("ONEMAP")
    assert (one.color, one.dxf.linetype, one.dxf.lineweight) == (1, "DASHDOT", 211)
    assert layers.get("ONEMAP-LR").description.endswith("(ส.ป.ก.)")
    assert all(layers.get(L.layer_name(c)).dxf.linetype in h.document.doc.linetypes for c in L.STATE_LAND)
    line = h.msp.add_line((0, 0), (1, 1), dxfattribs={"layer": "0", "color": 3})
    tool = h.run("STATELAND")
    tool.on_selection([line])
    assert tool.on_option("xx") and line.dxf.layer == "0"
    tool.on_option("fd")
    assert (line.dxf.layer, line.dxf.color) == ("ONEMAP-FD", 256)
    h.history.undo()
    assert (line.dxf.layer, line.dxf.color) == ("0", 3)
    h.history.undo()
    assert "ONEMAP-FD" not in layers


def test_both_run_from_the_window(qapp):
    from views.main_window import MainWindow

    win = MainWindow()
    try:
        win.new_document("m")
        win.tools._execute(SetGeorefCommand(WGS))
        win.dispatcher.submit("LANDSHEET")
        win.tools.on_text("")
        win.tools.on_text("594600,1501200")
        win.tools.on_text("594700,1501300")
        win.tools.on_text("")
        msp = win.document.doc.modelspace()
        assert [t.dxf.text for t in msp.query("TEXT")] == ["4936II9400"]
        win.dispatcher.submit("LANDSHEET")
        win.tools.on_text("")
        win.tools.on_text("594600,1501200")
        win.tools.on_text("594610,1501210")
        win.tools.on_text("1000")
        assert [t.dxf.text for t in msp.query("TEXT")][1:] == ["4936II9400-10 (1:1000)"]
        win.dispatcher.submit("STATELAND")
        win.tools.on_text("")
        win.tools.on_text("NP")
        assert "ONEMAP-NP" in win.document.doc.layers and "ONEMAP-NP" in win._layers_panel._rows
    finally:
        if win.document is not None:
            win.document.dirty = False
        win.close()


def test_the_larger_scales_are_numbered_from_the_upper_left():
    e, n = 594000, 1500000
    for scale, first, last, count in ((2000, 1, 4, 4), (1000, 1, 16, 16), (500, 1, 64, 64)):
        size = 2000 / L.SCALES[scale]
        assert L.part_number(e, n + 2000 - size, 47, scale) == f"4936II9400-{first} (1:{scale})"
        assert L.part_number(e + 2000 - size, n, 47, scale) == f"4936II9400-{last} (1:{scale})"
        found = L.sheets(WGS, box(*MIDDLE, 999), scale)
        assert [name for name, _c in found] == [f"4936II9400-{k + 1} (1:{scale})" for k in range(count)]
    # figure 3 of the regulation: the second row of the 1:1,000 sheets starts at 5
    assert L.part_number(e, n + 1000, 47, 1000) == "4936II9400-5 (1:1000)"


def test_landsheet_asks_the_scale():
    h = _Harness()
    tool = h.run("LANDSHEET")
    tool.on_selection([])
    tool.on_point((MIDDLE[0] - 10, MIDDLE[1] - 10))
    tool.on_point((MIDDLE[0] + 10, MIDDLE[1] + 10))
    assert tool.on_option("3000") and not h.finished and not len(h.msp)
    tool.on_option("1:2,000")
    assert h.finished and [t.dxf.text[-11:] for t in h.msp.query("TEXT")] == [f"-{k} (1:2000)" for k in (1, 2, 3, 4)]
    assert {x.dxf.layer for x in h.msp} == {"TERRENO-LANDSHEET-2000"}
    h.history.undo()
    assert not len(h.msp)
