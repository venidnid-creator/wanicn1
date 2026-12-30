# SPDX-License-Identifier: GPL-3.0-or-later
"""Owner 30 Dec: the building put on the deed's pegs in the model → the site plan on that lot, with the setback from
every lot edge; the pile groups balanced on the column."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QVector3D  # noqa: E402

from core import wanic_building as B, wanic_landdoc as LD, wanic_site as SI  # noqa: E402


def _moved(groups, dx, dy):
    for g in groups:
        for v in g.mesh.vertices:
            v.position = QVector3D(v.position.x() + dx, v.position.y() + dy, v.position.z())


def test_lot_from_model_places_the_building_where_it_stands():
    from core import wanic_house_gallery as HG
    d = HG.house_data("WANICNSURVEY-GABLE-1-012")
    pegs = [("หมุด 1", 600000.0, 1500000.0), ("หมุด 2", 600040.0, 1500000.0), ("หมุด 3", 600040.0, 1500030.0),
            ("หมุด 4", 600000.0, 1500030.0)]
    land = LD.groups(LD.local(pegs))
    for g in land:
        g.ext = {"wanic_landdoc": {"origin": [pegs[0][1], pegs[0][2]], "pegs": [list(p) for p in pegs]}}
    bg, _n = B.build(d)
    _moved(bg, 12.0, 8.0)                                   # the user moved the house onto the lot
    lot = SI.lot_from_model(land + bg, d)
    assert lot and lot["from_model"] and len(lot["pts"]) == 4
    assert abs(lot["origin"][0] - 600012.0) < 1e-6 and abs(lot["origin"][1] - 1500008.0) < 1e-6
    data = dict(d, drawing_info={"site_lot": lot})
    C = SI.checks(data, B.elements(data))
    assert len(C["edges"]) == 4
    assert all(e["dist"] > 0 for e in C["edges"])           # every edge has its setback, measured
    assert SI.lot_from_model(bg, d) is None                 # no pegs, no lot


def test_pile_groups_balanced():
    for n in range(1, 10):
        for f in ({"piles": n, "w": 2.0, "l": 2.0, "pile_e": 0.35}, {"piles": n, "w": 2.0, "l": 2.0}):
            pts = B.pile_points(f, 1.0, 2.0)
            assert len(pts) == n
            assert abs(sum(p[0] for p in pts) / n - 1.0) < 1e-9 and abs(sum(p[1] for p in pts) / n - 2.0) < 1e-9


def test_lot_from_model_with_the_building_turned():
    import math
    from core import wanic_house_gallery as HG
    d = HG.house_data("WANICNSURVEY-GABLE-1-012")
    pegs = [("หมุด 1", 0.0, 0.0), ("หมุด 2", 60.0, 0.0), ("หมุด 3", 60.0, 50.0), ("หมุด 4", 0.0, 50.0)]
    land = LD.groups(LD.local(pegs))
    for g in land:
        g.ext = {"wanic_landdoc": {"origin": [0.0, 0.0], "pegs": [list(p) for p in pegs]}}
    for turn in (30.0, -15.0, 90.0):
        bg, _n = B.build(d)
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        for g in bg:
            for v in g.mesh.vertices:
                x, y = v.position.x(), v.position.y()
                v.position = QVector3D(20.0 + x * c - y * s, 15.0 + x * s + y * c, v.position.z())
        lot = SI.lot_from_model(land + bg, d)
        assert abs(lot["rot"] - turn) < 0.05, (turn, lot["rot"])
        assert abs(lot["origin"][0] - 20.0) < 0.05 and abs(lot["origin"][1] - 15.0) < 0.05
        # every corner of the building, back into the survey frame, is where the model has it
        data = dict(d, drawing_info={"site_lot": lot})
        C = SI.checks(data, B.elements(data))
        assert len(C["edges"]) == 4 and all(e["dist"] > 0 for e in C["edges"])
