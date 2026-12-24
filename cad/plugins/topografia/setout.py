# SPDX-License-Identifier: GPL-3.0-or-later
"""Setting out an axis: simple curves fitted at its corners, a peg at every station and at each PC and PT, and the
angle and distance to turn to each from one instrument station. The arithmetic is pure; :func:`draw` is one undo step."""
from __future__ import annotations

import math
from dataclasses import dataclass

from core import tables
from core.actions import AddEntityCommand
from core.commands import CompositeCommand
from core.i18n import tr
from core.surveying import cad_to_azimuth, format_dms

from . import actions
from .alignment import format_station
from .points import SurveyPoint

MAX_PEGS = 2000


@dataclass(frozen=True)
class Curve:
    delta: float             # degrees, + to the left
    radius: float

    @property
    def tangent(self) -> float:
        return self.radius * math.tan(math.radians(abs(self.delta)) / 2)

    @property
    def length(self) -> float:
        return self.radius * math.radians(abs(self.delta))


@dataclass(frozen=True)
class Peg:
    station: float
    x: float
    y: float
    kind: str = ""           # PC, PT, PI, "" for a plain station


def vertices(entity) -> list[tuple[float, float, float]]:
    """``(x, y, bulge)`` of a line or an open polyline."""
    kind = entity.dxftype()
    if kind == "LINE":
        return [(p.x, p.y, 0.0) for p in (entity.dxf.start, entity.dxf.end)]
    if kind == "LWPOLYLINE":
        raw = list(entity.get_points("xyb"))
    else:
        raw = [(v.dxf.location.x, v.dxf.location.y, v.dxf.get("bulge", 0.0)) for v in entity.vertices]
    out = []
    for x, y, b in raw:
        if out and math.hypot(x - out[-1][0], y - out[-1][1]) < 1e-9:
            out[-1] = (x, y, b)
        else:
            out.append((x, y, b))
    return out


def fit(verts, radius: float) -> list[tuple[float, float, float]]:
    """A curve of ``radius`` at every corner between two straight sides; arcs already drawn stay as they are."""
    out = [verts[0]]
    used = 0.0                                    # what the curve before took from this side
    for a, b, c in zip(verts, verts[1:], verts[2:]):
        d1, d2 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        turn = math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1])
        if a[2] or b[2] or abs(turn) < math.radians(0.01):
            out.append(b)
            used = 0.0
            continue
        l1, l2 = math.hypot(*d1), math.hypot(*d2)
        t = radius * math.tan(abs(turn) / 2)
        if t + used > l1 + 1e-9 or t > l2 + 1e-9:
            raise ValueError(tr("The curve does not fit: tangent {t:.2f} m, side {side:.2f} m.",
                                t=t, side=min(l1 - used, l2)))
        out.append((b[0] - d1[0] / l1 * t, b[1] - d1[1] / l1 * t, math.tan(turn / 4)))
        out.append((b[0] + d2[0] / l2 * t, b[1] + d2[1] / l2 * t, 0.0))
        used = t
    out.append(verts[-1])
    return out


def _sides(verts):
    """``(start, end, bulge, length)``, sides of no length left out."""
    for a, b in zip(verts, verts[1:]):
        chord = math.hypot(b[0] - a[0], b[1] - a[1])
        if chord < 1e-9:
            continue
        half = 2 * math.atan(a[2])                # half the arc's angle, + to the left
        yield a, b, a[2], chord * half / math.sin(half) if a[2] else chord


def curves(verts) -> list[Curve]:
    out = []
    for a, b, bulge, _length in _sides(verts):
        if bulge:
            delta = 4 * math.atan(bulge)
            chord = math.hypot(b[0] - a[0], b[1] - a[1])
            out.append(Curve(math.degrees(delta), chord / 2 / abs(math.sin(delta / 2))))
    return out


def _on(side, s: float) -> tuple[float, float]:
    """The point ``s`` metres along a side: on an arc by the deflection s/2R from its tangent and its chord."""
    a, b, bulge, length = side
    if not bulge:
        return a[0] + (b[0] - a[0]) * s / length, a[1] + (b[1] - a[1]) * s / length
    whole = 4 * math.atan(bulge)
    part = whole * s / length
    heading = math.atan2(b[1] - a[1], b[0] - a[0]) - whole / 2 + part / 2
    chord = 2 * abs(length / whole) * math.sin(abs(part) / 2)
    return a[0] + chord * math.cos(heading), a[1] + chord * math.sin(heading)


def pegs(verts, step: float, start: float = 0.0) -> list[Peg]:
    """Every multiple of ``step`` of the chainage, the two ends, and each PC, PT and corner."""
    sides = list(_sides(verts))
    if not sides or step <= 0:
        raise ValueError(tr("The axis has no length."))
    if sum(s[3] for s in sides) / step > MAX_PEGS:
        raise ValueError(tr("More than {max} pegs: use a larger step.", max=MAX_PEGS))
    out, at = [Peg(start, *sides[0][0][:2], "PC" if sides[0][2] else "")], start
    for i, side in enumerate(sides):
        end = at + side[3]
        k = math.floor(at / step + 1e-9) + 1
        while k * step < end - 1e-6:
            if k * step > at + 1e-6:
                out.append(Peg(k * step, *_on(side, k * step - at)))
            k += 1
        after = sides[i + 1] if i + 1 < len(sides) else None
        if side[2]:
            kind = "PT" if after is None or not after[2] else "PCC" if side[2] * after[2] > 0 else "PRC"
        else:
            kind = "" if after is None else "PC" if after[2] else "PI"
        out.append(Peg(end, side[1][0], side[1][1], kind))
        at = end
    return out


def turn_to(station, back, point) -> tuple[float | None, float]:
    """The angle to the right from the back-sight, and the distance; no angle on the station itself."""
    dist = math.hypot(point[0] - station[0], point[1] - station[1])
    if dist < 0.0005:
        return None, 0.0

    def azimuth(p):
        return cad_to_azimuth(math.degrees(math.atan2(p[1] - station[1], p[0] - station[0])))
    return (azimuth(point) - azimuth(back)) % 360.0, dist


def table_rows(found, names, station=None, back=None) -> list[list[str]]:
    rows = []
    for peg, name in zip(found, names):
        row = [name, format_station(peg.station, 3), peg.kind, f"{peg.x:.3f}", f"{peg.y:.3f}"]
        if station is not None:
            angle, dist = turn_to(station, back, (peg.x, peg.y))
            row += ["-" if angle is None else format_dms(angle), f"{dist:.3f}"]
        rows.append(row)
    return rows


def peg_names(document, count: int) -> list[str]:
    """``S1, S2...``, going on after the pegs the drawing already has."""
    last = 0
    for point in actions.survey_points(document):
        if point.name[:1] == "S" and point.name[1:].isdigit():
            last = max(last, int(point.name[1:]))
    return [f"S{last + i}" for i in range(1, count + 1)]


def draw(document, found, names, insert, text_height=1.0, verts=None, station=None, back=None) -> CompositeCommand:
    """The pegs as survey points (PEXPORT writes them for the instrument), the table, and the fitted axis if given."""
    style = actions.LabelStyle(text_height=text_height, labels=("number", "description"))
    commands = actions.layer_commands(document, ("point", "number", "description", "table", "stations"))
    commands += actions.point_display_commands(document, style)
    if verts is not None:
        commands.append(AddEntityCommand("SETOUT-AXIS", lambda msp: msp.add_lwpolyline(verts, format="xyb"),
                                         layer=actions.LAYERS["stations"][0]))
    for peg, name in zip(found, names):
        desc = f"{peg.kind} {format_station(peg.station, 3)}".strip()
        commands += actions.point_commands(SurveyPoint(name, peg.x, peg.y, 0.0, desc), style)
    if insert is not None:
        h = text_height
        heads = [tr("POINT"), tr("STATION"), tr("TYPE"), tr("EAST"), tr("NORTH")]
        widths = [8 * h, 14 * h, 8 * h, 15 * h, 16 * h]
        if station is not None:
            heads += [tr("ANGLE RIGHT"), tr("DISTANCE")]
            widths += [16 * h, 14 * h]
        rows = table_rows(found, names, station, back)
        table = tables.insert_table(insert, cols=len(heads), col_width=12 * h, data_rows=len(rows), row_height=2 * h,
                                    text_height=h, title=tr("SETTING OUT"), headers=heads, data=rows, col_widths=widths)
        for command in table.commands:
            command.layer = actions.LAYERS["table"][0]
        commands += table.commands
    return CompositeCommand("setting out", commands)
