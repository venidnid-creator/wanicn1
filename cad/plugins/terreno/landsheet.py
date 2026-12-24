# SPDX-License-Identifier: GPL-3.0-or-later
"""The Department of Lands (Thailand) on the drawing, headless: its UTM sheets 1:4,000 with their numbers, and the
layers of state-land boundaries in the colours of the One Map project.

Both come from คู่มือการใช้งาน GIS สำหรับการบริหารจัดการที่ดิน, กรมที่ดิน, พ.ศ. 2564 (ข้อ 2.1.2 and the annex). A sheet
is 50 × 50 cm, 2 × 2 km on Indian 1975 UTM; its number is that of the L7017 1:50,000 sheet its lower left corner lies
on, then the last two figures of the corner's km, E and N: 4936II9400.

The larger scales cut that sheet into 4 (1:2,000), 16 (1:1,000) or 64 (1:500), numbered from the upper left along the
rows: 4936II9400-11 (1:1000) — ระเบียบกรมที่ดินว่าด้วยการสร้างและการใช้ระวางแผนที่ พ.ศ. 2547, ข้อ 20 and รูปที่ 3."""
from __future__ import annotations

import math

from core.actions import AddEntityCommand, SetPropertyCommand
from core.commands import CompositeCommand
from core.layers import LayerPropertyCommand, NewLayerCommand
from core.linetypes import LoadLinetypesCommand
from core.xdata import APPID, ensure_appid

from . import datum

SIZE = 2000.0
#: scale: sheets along one side of a 1:4,000 sheet
SCALES = {4000: 1, 2000: 2, 1000: 4, 500: 8}
MAX_SHEETS = 400
LAYER = "TERRENO-LANDSHEET"
TAG = "LAND-SHEET"
EVEREST_1830 = datum.Ellipsoid("Everest 1830 (1937 Adjustment)", 6377276.345, 300.8017)

#: code: (whose boundary, ACI colour nearest to the printed one, linetype, lineweight in 1/100 mm). The annex prints
#: One Map 3 mm wide; 2.11 mm is the widest a DXF lineweight goes.
STATE_LAND = {
    "ONEMAP": ("แนวเขต One Map", 1, "DASHDOT", 211),
    "FD": ("กรมป่าไม้", 1, "Continuous", 200),
    "LDD": ("กรมพัฒนาที่ดิน", 94, "Continuous", 200),
    "LR": ("สำนักงานการปฏิรูปที่ดินเพื่อเกษตรกรรม (ส.ป.ก.)", 40, "Continuous", 200),
    "NP": ("กรมอุทยานแห่งชาติ สัตว์ป่า และพันธุ์พืช", 5, "Continuous", 200),
    "CP": ("กรมส่งเสริมสหกรณ์", 200, "Continuous", 200),
    "TD": ("กรมธนารักษ์", 7, "Continuous", 200),
    "NS": ("กรมทรัพยากรทางทะเลและชายฝั่ง", 140, "Continuous", 200),
    "DOL": ("กรมที่ดิน", 220, "Continuous", 200),
    "SD": ("กรมพัฒนาสังคมและสวัสดิการ", 24, "Continuous", 200),
    "TAMBON": ("เขตตำบล (กรมการปกครอง)", 7, "DASHDOT", 100),
    "AMPHOE": ("เขตอำเภอ (กรมการปกครอง)", 7, "DASHED", 100),
    "CHANGWAT": ("เขตจังหวัด (กรมการปกครอง)", 7, "DIVIDE", 100),
}


def zone_of(georef) -> int | None:
    """The Indian 1975 zone the sheets of this drawing are counted in: 47, 48, or None away from Thailand."""
    zone = georef.zone if georef.is_utm and georef.northern else 0
    if georef.crs:
        head, _, code = georef.crs.partition(":")
        if head.upper() == "EPSG" and code in ("24047", "24048", "32647", "32648"):
            zone = int(code[-2:])
    return zone if zone in (47, 48) else None


def to_indian(georef, zone: int, x: float, y: float) -> tuple[float, float]:
    lat, lon = datum.drawing_to_latlon(georef, x, y)
    back = tuple(-s for s in datum.INDIAN1975_SHIFT)
    lat, lon = datum.shift_datum(lat, lon, back, datum.WGS84, EVEREST_1830)
    return datum.utm_forward(lat, lon, zone, True, EVEREST_1830)


def from_indian(georef, zone: int, e: float, n: float) -> tuple[float, float]:
    if georef.crs.upper() == f"EPSG:240{zone}":
        return e, n
    lat, lon = datum.utm_inverse(e, n, zone, True, EVEREST_1830)
    lat, lon = datum.shift_datum(lat, lon, datum.INDIAN1975_SHIFT, EVEREST_1830, datum.WGS84)
    return datum.latlon_to_drawing(georef, lat, lon)


def number(e: float, n: float, zone: int) -> str:
    """The number of the sheet whose lower left corner is ``e, n`` (Indian 1975, metres)."""
    lat, lon = datum.utm_inverse(e, n, zone, True, EVEREST_1830)
    col, row = math.floor(lon * 2), math.floor(lat * 2)
    east, north = lon * 2 - col >= .5, lat * 2 - row >= .5
    quarter = {(True, True): "I", (True, False): "II", (False, False): "III", (False, True): "IV"}[east, north]
    return f"{col - 150}{row + 9}{quarter}{int(e) // 1000 % 100:02d}{int(n) // 1000 % 100:02d}"


def part_number(e: float, n: float, zone: int, scale: int) -> str:
    """The number of the sheet of ``scale`` whose lower left corner is ``e, n``."""
    k = SCALES[scale]
    if k == 1:
        return number(e, n, zone)
    size = SIZE / k
    col, row = int(e % SIZE // size), int(n % SIZE // size)
    return f"{number(e // SIZE * SIZE, n // SIZE * SIZE, zone)}-{(k - 1 - row) * k + col + 1} (1:{scale})"


def layer_of(scale: int) -> str:
    return LAYER if scale == 4000 else f"{LAYER}-{scale}"


def _touches(polygon, x0, y0, size=SIZE) -> bool:
    """Whether the polygon shares ground with the sheet at ``x0, y0`` (clipped side by side, more than 1 m²)."""
    pts = list(polygon)
    for axis, limit, keep in ((0, x0, 1), (0, x0 + size, -1), (1, y0, 1), (1, y0 + size, -1)):
        out = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            da, db = (a[axis] - limit) * keep, (b[axis] - limit) * keep
            if da >= 0:
                out.append(a)
            if da * db < 0:
                t = da / (da - db)
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        pts = out
        if not pts:
            return False
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2 > 1.0


def count_box(georef, polygon, scale=4000) -> int:
    """How many sheets the polygon's box spans: known before any of them is worked out."""
    pts = [to_indian(georef, zone_of(georef), *p[:2]) for p in polygon]
    size = SIZE / SCALES[scale]
    spans = [math.floor(max(c) / size) - math.floor(min(c) / size) + 1 for c in zip(*pts)]
    return spans[0] * spans[1]


def sheets(georef, polygon, scale=4000) -> list[tuple[str, list[tuple[float, float]]]]:
    """``(number, corners in the drawing)`` of every sheet the polygon touches, west to east from the north down."""
    zone, size = zone_of(georef), SIZE / SCALES[scale]
    pts = [to_indian(georef, zone, *p[:2]) for p in polygon]
    lo, hi = [min(c) for c in zip(*pts)], [max(c) for c in zip(*pts)]
    out = []
    for j in range(math.floor(hi[1] / size), math.floor(lo[1] / size) - 1, -1):
        for i in range(math.floor(lo[0] / size), math.floor(hi[0] / size) + 1):
            e, n = i * size, j * size
            if _touches(pts, e, n, size):
                corners = [from_indian(georef, zone, e + a, n + b)
                           for a, b in ((0, 0), (size, 0), (size, size), (0, size))]
                out.append((part_number(e, n, zone, scale), corners))
    return out


def draw(document, found, scale=4000) -> CompositeCommand:
    """The frames and their numbers on their own layer, one undo step."""
    layer = layer_of(scale)
    colour = {4000: 30, 2000: 3, 1000: 4, 500: 6}[scale]
    height = SIZE / SCALES[scale] / 20
    commands = [] if layer in document.doc.layers else [NewLayerCommand(layer, color=colour)]
    for name, corners in found:
        def frame(msp, name=name, corners=corners):
            ensure_appid(msp.doc)
            entity = msp.add_lwpolyline(corners, close=True)
            entity.set_xdata(APPID, [(1000, TAG), (1000, name)])
            return entity

        def label(msp, name=name, corners=corners):
            from ezdxf.enums import TextEntityAlignment

            entity = msp.add_text(name, height=height)
            centre = [sum(c) / 4 for c in zip(*corners)]
            entity.set_placement(centre, align=TextEntityAlignment.MIDDLE_CENTER)
            return entity

        commands += [AddEntityCommand("LAND-SHEET", frame, layer=layer),
                     AddEntityCommand("LAND-SHEET-NO", label, layer=layer)]
    return CompositeCommand("land sheets", commands)


def layer_name(code: str) -> str:
    return f"ONEMAP-{code}" if code != "ONEMAP" else code


def boundary_layers(document, codes, entities=()) -> CompositeCommand:
    """The layers of ``codes`` where the drawing lacks them, and ``entities`` moved to the first of them."""
    have = document.doc.layers
    new = [c for c in codes if layer_name(c) not in have]
    types = sorted({STATE_LAND[c][2] for c in new} - {"Continuous"})
    commands = [LoadLinetypesCommand(types)] if types else []
    for code in new:
        owner, colour, linetype, weight = STATE_LAND[code]
        commands += [NewLayerCommand(layer_name(code), colour, linetype, weight),
                     LayerPropertyCommand(layer_name(code), "description", owner)]
    if entities:
        for prop, value in (("layer", layer_name(codes[0])), ("color", 256), ("linetype", "ByLayer"),
                            ("lineweight", -1)):
            commands.append(SetPropertyCommand(list(entities), prop, value))
    return CompositeCommand("state land layers", commands)
