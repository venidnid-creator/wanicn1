# SPDX-License-Identifier: GPL-3.0-or-later
"""SETOUT and FLIGHTPLAN: the arithmetic against known curves, then the commands headless and in the window."""
from __future__ import annotations

import math

import pytest

from core.actions import add_polyline
from core.commands import History
from core.document import Document
from plugins.terreno import flightplan as F
from plugins.topografia import actions
from plugins.topografia import setout as X
from plugins.topografia import tools as topo_tools
from tools.base import ToolContext


class _Harness:
    def __init__(self):
        self.document = Document.new()
        self.history = History(self.document)
        self.finished, self.echoed, self.prompts = False, [], []
        services = type("S", (), {"document": self.document, "window": None})()
        self.ctx = ToolContext(execute=self.history.execute, prompt=self.prompts.append, echo=self.echoed.append,
                               finish=lambda: setattr(self, "finished", True), undo_last=self.history.undo,
                               services=services)
        self.msp = self.document.doc.modelspace()


L_SHAPE = [(0, 0, 0), (200, 0, 0), (200, 200, 0)]           # east, then a left turn to the north


def test_a_ninety_degree_curve():
    v = X.fit(L_SHAPE, 100)
    (c,) = X.curves(v)
    assert (c.delta, c.radius, c.tangent) == pytest.approx((90, 100, 100)) and c.length == pytest.approx(50 * math.pi)
    p = X.pegs(v, 25, 1000)
    assert [q.kind for q in p if q.kind] == ["PC", "PT"]
    pc, pt = (q for q in p if q.kind)
    assert (pc.station, pc.x, pc.y) == pytest.approx((1100, 100, 0))
    assert (pt.station, pt.x, pt.y) == pytest.approx((1100 + 50 * math.pi, 200, 100))
    assert p[-1].station == pytest.approx(1200 + 50 * math.pi)
    for q in p:
        if pc.station < q.station < pt.station:             # on the circle about (100, 100), 25 m apart along it
            assert math.hypot(q.x - 100, q.y - 100) == pytest.approx(100)
            a = (q.station - 1100) / 100
            assert (q.x, q.y) == pytest.approx((100 + 100 * math.sin(a), 100 - 100 * math.cos(a)))
    stations = [q.station for q in p]
    assert stations == sorted(stations) and len(set(stations)) == len(stations) and 1100 in [round(s, 6) for s in stations]


def test_right_turns_big_arcs_and_curves_that_meet():
    v = X.fit([(0, 0, 0), (200, 0, 0), (200, -200, 0)], 50)
    assert X.curves(v)[0].delta == pytest.approx(-90)
    mid = [q for q in X.pegs(v, 1) if 150 < q.station < 150 + 25 * math.pi]
    assert all(math.hypot(q.x - 150, q.y + 50) == pytest.approx(50) for q in mid)
    big = [(0, 0, math.tan(math.radians(270) / 4)), (0, 100, 0)]     # three quarters of a circle
    r = X.curves(big)[0].radius
    assert X.pegs(big, 10)[-1].station == pytest.approx(r * math.radians(270))
    d = [math.dist((a.x, a.y), (b.x, b.y)) for a, b in zip(X.pegs(big, 1), X.pegs(big, 1)[1:-1])]
    assert max(d) - min(d) < 1e-9
    s = X.fit([(0, 0, 0), (100, 0, 0), (100, 100, 0), (200, 100, 0)], 50)          # left then right, tangent to tangent
    assert [q.kind for q in X.pegs(s, 25) if q.kind] == ["PC", "PRC", "PT"]
    with pytest.raises(ValueError):
        X.fit([(0, 0, 0), (100, 0, 0), (100, 100, 0), (200, 100, 0)], 51)
    with pytest.raises(ValueError):
        X.pegs(L_SHAPE, 0.001)


def test_the_angle_is_to_the_right_of_the_back_sight():
    assert X.turn_to((0, 0), (0, 10), (10, 0)) == pytest.approx((90, 10))
    assert X.turn_to((0, 0), (10, 0), (0, 10)) == pytest.approx((270, 10))
    assert X.turn_to((0, 0), (0, 10), (0, 0)) == (None, 0.0)


def test_setout_draws_pegs_table_and_axis_and_undoes():
    h = _Harness()
    axis = h.msp.add_lwpolyline([p[:2] for p in L_SHAPE])
    tool = topo_tools.TOOL_CLASSES["SETOUT"](h.ctx)
    tool.start()
    tool.on_selection([axis])
    tool.on_option("500")                                    # too big: said, and asked again
    assert "500" in h.echoed[-1] and not h.finished
    tool.on_option("100")
    tool.on_option("50")
    tool.on_option("1+000")
    tool.on_enter()
    tool.on_point((0, 0))
    tool.on_point((0, 0))                                    # a back-sight on the instrument is refused
    tool.on_point((0, 100))
    tool.on_point((300, 0))
    assert h.finished
    pts = actions.survey_points(h.document)
    assert [p.name for p in pts] == [f"S{i}" for i in range(1, len(pts) + 1)]
    assert [p.desc for p in pts if p.desc[:2] in ("PC", "PT")] == ["PC 1+100.000", "PT 1+257.080"]
    texts = {t.dxf.text for t in h.msp.query("TEXT")} | {t.text for t in h.msp.query("MTEXT")}
    assert "90°00'00\"" in texts and "100.000" in texts
    assert any(e.has_arc for e in h.msp.query("LWPOLYLINE"))
    h.history.undo()
    assert len(h.msp) == 1


FIELD = [(0, 0), (600, 0), (600, 400), (0, 400)]
CAMERA = (16, 23.6, 15.6, 6000, 4000)


def test_the_flight_plan_agrees_with_the_3d_program():
    """600 × 400 m, H 90, 80/70 %: GSD 2.2125 cm, a base 17.7 m, lines 39.825 m apart."""
    r = F.plan(FIELD, CAMERA, 90, 80, 70, "PROFESSIONAL")
    assert (r["gsd"], r["base"], r["gap"]) == pytest.approx((2.2125, 17.7, 39.825))
    assert len(r["lines"]) == math.ceil(400 / 39.825) + 1 and len(r["lines"][0]) == math.ceil(600 / 17.7) + 5
    xs = [p[0] for line in r["lines"] for p in line]
    ys = [p[1] for line in r["lines"] for p in line]
    assert min(xs) < 0 and max(xs) > 600 and min(ys) <= 0 and max(ys) >= 400
    assert abs(r["lines"][0][-1][0] - r["lines"][1][0][0]) < 1e-6        # there and back
    assert len(r["gcp"]) == 5 and [len(F.plan(FIELD, CAMERA, 90, 80, 70, g)["gcp"]) for g in ("CONSUMER", "SURVEY")] == [9, 4]


def test_a_turned_field_and_an_odd_shape():
    a = math.radians(30)
    turned = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in FIELD]
    r, q = F.plan(turned, CAMERA, 90, 80, 70, "SURVEY"), F.plan(FIELD, CAMERA, 90, 80, 70, "SURVEY")
    assert r["photos"] == q["photos"] and r["distance"] == pytest.approx(q["distance"])
    ell = [(0, 0), (600, 0), (600, 100), (100, 100), (100, 400), (0, 400)]
    for p in F.plan(ell, CAMERA, 90, 80, 70, "CONSUMER")["gcp"]:
        assert F.point_in_polygon(ell, p) or min(math.dist(p, F._nearest(s, e, p)) for s, e in zip(ell, ell[1:] + ell[:1])) < 1e-6
    with pytest.raises(ValueError):
        F.plan([(0, 0), (1, 0), (2, 0)], CAMERA, 90, 80, 70, "SURVEY")


def test_both_run_from_the_window(qapp):
    from views.main_window import MainWindow

    win = MainWindow()
    try:
        win.new_document("m")
        msp = win.document.doc.modelspace()
        win.dispatcher.submit("FLIGHTPLAN")
        for t in ("", "0,0", "600,400", "16,23.6,15.6,6000,4000", "90", "80,70", "S"):
            win.tools.on_text(t)
        assert len([e for e in msp if e.dxf.layer == "TERRENO-PHOTO"]) == F.plan(FIELD, CAMERA, 90, 80, 70, "SURVEY")["photos"]
        assert "TERRENO-GCP" in win._layers_panel._rows
        assert "GCP1" in [p.name for p in actions.survey_points(win.document)]
        win.new_document("n")
        win.tools._execute(add_polyline([(0, 0), (200, 0), (200, 200)]))
        win.viewport.zoom_extents()
        win.dispatcher.submit("SETOUT")
        win.tools.on_click(60.0, 0.0)
        win.tools.on_text("")
        for t in ("50", "25", "1+250", "1", "0,0", "0,100", "300,300"):
            win.tools.on_text(t)
        pts = actions.survey_points(win.document)
        assert len(pts) > 10 and pts[0].desc == "1+250.000"
    finally:
        if win.document is not None:
            win.document.dirty = False
        win.close()
