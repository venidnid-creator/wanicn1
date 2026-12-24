# SPDX-License-Identifier: GPL-3.0-or-later
"""A drone survey drawn on the plan: flight lines, exposures and ground control, over the rectangle that holds an area.

The figures are those of the 3D program's «โดรน / ภาพถ่าย» tab (วสท. 012033-19 and กรมโยธาธิการและผังเมือง): GSD =
100·H·SW / (f·IW), two exposures beyond each end, control points by class of camera."""
from __future__ import annotations

import math

from core.actions import AddEntityCommand
from core.commands import CompositeCommand
from core.hatch_boundary import point_in_polygon
from core.layers import NewLayerCommand

LAYERS = {"line": ("TERRENO-FLIGHT", 4), "photo": ("TERRENO-PHOTO", 8), "gcp": ("TERRENO-GCP", 1)}
#: class of camera: (control points at least, their spacing in m)
GRADES = {"CONSUMER": (9, 500.0), "PROFESSIONAL": (5, 1000.0), "SURVEY": (3, 2000.0)}
EXTRA = 2
MAX_PHOTOS = 20000


def frame(polygon) -> tuple[tuple[float, float], tuple[float, float], float, float]:
    """The smallest rectangle round the polygon: a corner, the unit vector of its long side, its length and width."""
    from ezdxf.math import convex_hull_2d

    hull = [(p.x, p.y) for p in convex_hull_2d([(p[0], p[1]) for p in polygon])]
    best = None
    for a, b in zip(hull, hull[1:] + hull[:1]):
        side = math.hypot(b[0] - a[0], b[1] - a[1])
        if side < 1e-9:
            continue
        ux, uy = (b[0] - a[0]) / side, (b[1] - a[1]) / side
        along = [p[0] * ux + p[1] * uy for p in hull]
        across = [-p[0] * uy + p[1] * ux for p in hull]
        box = (min(along), max(along), min(across), max(across))
        size = (box[1] - box[0]) * (box[3] - box[2])
        if best is None or size < best[0] - 1e-6:
            best = size, ux, uy, box
    if best is None or best[0] < 1e-6:
        raise ValueError("the area has no size")
    _size, ux, uy, (a0, a1, c0, c1) = best
    if a1 - a0 < c1 - c0:                         # the long side leads: turn a quarter
        ux, uy, a0, a1, c0, c1 = -uy, ux, c0, c1, -a1, -a0
    return (a0 * ux - c0 * uy, a0 * uy + c0 * ux), (ux, uy), a1 - a0, c1 - c0


def _ceil(x: float) -> int:
    return math.ceil(x - 1e-9)


def plan(polygon, camera, height: float, overlap: float, sidelap: float, grade: str) -> dict:
    """``camera``: focal length, sensor width and height (mm), picture width and height (pixels)."""
    f, sw, sh, iw, ih = camera
    if min(f, sw, sh, iw, ih, height) <= 0 or not (0 <= overlap < 100 and 0 <= sidelap < 100):
        raise ValueError("camera")
    corner, (ux, uy), length, width = frame(polygon)
    gsd = height * sw * 100 / (f * iw)
    base, gap = gsd * ih / 100 * (1 - overlap / 100), gsd * iw / 100 * (1 - sidelap / 100)
    strips, per = _ceil(width / gap) + 1, _ceil(length / base) + 1 + 2 * EXTRA
    if strips * per > MAX_PHOTOS:
        raise OverflowError(strips * per)

    def at(a, c):
        return corner[0] + a * ux - c * uy, corner[1] + a * uy + c * ux
    # both spare parts shared by the two sides, so the block sits centred on the area
    a0, c0 = (length - (per - 1) * base) / 2, (width - (strips - 1) * gap) / 2
    lines = [[at(a0 + j * base, c0 + i * gap) for j in range(per)] for i in range(strips)]
    lines = [line[::-1] if i % 2 else line for i, line in enumerate(lines)]        # there and back
    return {"gsd": gsd, "base": base, "gap": gap, "lines": lines, "photos": strips * per,
            "distance": strips * (per - 1) * base + (strips - 1) * gap,
            "gcp": control(polygon, at, length, width, grade)}


def control(polygon, at, length: float, width: float, grade: str) -> list[tuple[float, float]]:
    """Control points at the corners, no further apart than the class allows, and in the middle; a point of the
    rectangle outside the area moves to the nearest edge."""
    least, gap = GRADES[grade]
    k = 3 if least > 5 else 2
    n, m = max(_ceil(length / gap) + 1, k), max(_ceil(width / gap) + 1, k)
    out = [at(length * i / (n - 1), width * j / (m - 1)) for j in range(m) for i in range(n)]
    if len(out) < least:
        out.append(at(length / 2, width / 2))
    pts = [(p[0], p[1]) for p in polygon]
    moved = []
    for p in out:
        if not point_in_polygon(pts, p):
            p = min((_nearest(a, b, p) for a, b in zip(pts, pts[1:] + pts[:1])), key=lambda q: math.dist(p, q))
        if all(math.dist(p, q) > min(length, width) / 20 for q in moved):
            moved.append(p)
    return moved


def _nearest(a, b, p):
    dx, dy = b[0] - a[0], b[1] - a[1]
    q = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / q)) if q else 0.0
    return a[0] + t * dx, a[1] + t * dy


def _survey_point(name: str, p):
    """A survey point where the Topography plugin is there to make one: PEXPORT then lists it by its name."""
    from .actions import topography

    topo = topography()
    if topo is None:
        return lambda msp: msp.add_point((*p, 0.0))
    return topo._point_factory(topo.SurveyPoint(name, p[0], p[1], 0.0, "GCP"))


def draw(document, found) -> CompositeCommand:
    commands = [NewLayerCommand(name, color=color) for name, color in LAYERS.values() if name not in document.doc.layers]
    h = min(found["gap"], found["base"]) / 4
    path = [p for line in found["lines"] for p in (line[0], line[-1])]

    def text(label, place):
        def make(msp):
            entity = msp.add_text(label, height=h * 2)
            entity.set_placement(place)
            return entity
        return make
    commands.append(AddEntityCommand("FLIGHT", lambda msp: msp.add_lwpolyline(path), layer=LAYERS["line"][0]))
    for i, line in enumerate(found["lines"], 1):
        commands.append(AddEntityCommand("FLIGHT-NO", text(str(i), line[0]), layer=LAYERS["line"][0]))
        for p in line:
            commands.append(AddEntityCommand("PHOTO", lambda msp, p=p: msp.add_circle(p, h / 3), layer=LAYERS["photo"][0]))
    for i, p in enumerate(found["gcp"], 1):
        layer = LAYERS["gcp"][0]
        commands += [AddEntityCommand("GCP", lambda msp, p=p: msp.add_circle(p, h), layer=layer),
                     AddEntityCommand("GCP", _survey_point(f"GCP{i}", p), layer=layer),
                     AddEntityCommand("GCP", text(f"GCP{i}", (p[0] + h * 1.4, p[1] + h * .4)), layer=layer)]
    return CompositeCommand("flight plan", commands)
