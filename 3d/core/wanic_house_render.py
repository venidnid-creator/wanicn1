"""ภาพเรนเดอร์บ้านตัวอย่าง (owner, 15 Dec «สร้างออกมาให้มีเลนเดอร์ด้วย»): the house's own 3-D model (wanic_building
.build — the same walls, doors, windows, roof the program builds) drawn in perspective from the front corner,
lit by the sun, on a lawn with a gravel band, a stepping-stone walk to the porch, trees and shrubs — no
OpenGL (it runs offscreen and on every Windows machine): the faces are projected with numpy and painted far
to near with QPainter (walls keep their window holes).

``render(data, size)`` → QImage; ``cached(code, data, size)`` keeps each picture in the user's folder so a
gallery of hundreds of houses renders each one once.
"""
from __future__ import annotations

import hashlib
import json
import math
import os

import numpy as np

#: parts that are not seen from outside (inside the walls, under the roof skin, in the ground)
HIDDEN = {"footing", "pile", "stump", "ceiling", "ceiling_frame", "coffer", "led_cove", "grid", "fishplate",
          "headplate", "purlin", "rafter", "tiebeam", "post", "strut", "brace", "wallplate", "hip", "ridge",
          "valley", "soffit_fix", "soffit_frame", "gable_frame", "conduit", "light", "light_out", "outlet",
          "panel", "ground_rod", "fan", "tap", "meter", "septic", "manhole", "pipe_drain", "pipe_supply",
          "grease", "drain_pipe", "grass", "sign", "ac", "ac_bracket", "stair_rail", "stair", "stair_finish",
          "rebar", "fixture", "furniture", "elec", "plaster", "beam", "slab", "skirting", "cornice",
          "gutter_hanger", "battens", "lath"}

ROOF_SKIN = ("skin", "tiles", "cap")

#: what the 3-D picture needs of a build (fast: no services, no tile-by-tile roof, no plaster skins)
FAST = {"mep": False, "tiles_3d": False, "plaster_3d": False, "grid_3d": False, "fence": "none"}


def _palette(s, style):
    from core import wanic_catalog as CAT
    from core import wanic_house_gallery as G
    st = G.STYLES.get(style) or G.STYLES[G.DEFAULT_STYLE]
    tile = CAT.TILE_COLORS.get(s.get("tile_color") or st["tile"]) or (0.45, 0.45, 0.47)
    wall = st["wall"]
    trim = st.get("fascia", (0.96, 0.96, 0.95))
    return {"wall": wall, "tile": tile, "trim": trim, "frame": st["trim"], "glass": (0.32, 0.42, 0.50),
            "wood": (0.72, 0.50, 0.30), "deck": (0.70, 0.50, 0.32), "concrete": (0.80, 0.79, 0.76),
            "dark": (0.22, 0.22, 0.24)}


def _kind_color(kind, pal, area):
    if kind in ("wall", "column", "band", "infill", "plinth", "facade", "porch_wall", "parapet"):
        return pal["wall"]
    if kind in ("skin", "tiles", "cap", "canopy_skin", "carport_skin", "porch_roof"):
        return pal["tile"]
    if kind in ("fascia", "barge", "soffit", "gable_board", "eave_gutter", "downspout", "canopy"):
        return pal["trim"]
    if kind == "window":
        return pal["glass"] if area > 0.12 else pal["frame"]
    if kind == "door":
        return pal["door"] if area > 0.25 else pal["frame"]
    if kind in ("porch_step", "porch", "step", "deck"):
        return pal["deck"]
    if kind in ("porch_rail", "rail"):
        return pal["dark"]
    if kind in ("walkway",):
        return pal["concrete"]
    return pal["concrete"]


def _faces(groups, s, style):
    """[(points (n,3) array, holes [arrays], rgb)] of every visible face of the model."""
    from core.group import world_mesh
    from core import wanic_catalog as CAT
    from core import wanic_house_gallery as G
    pal = _palette(s, style)
    st = G.STYLES.get(style) or G.STYLES[G.DEFAULT_STYLE]
    front = CAT.OPENING_TYPES.get(st["front"]) or {}
    pal["door"] = pal["glass"] if (front.get("glass") or 0) > 0.5 else pal["wood"]
    out = []

    def walk(g, kind=None):
        e = (g.ext or {}).get("wanic_building") if isinstance(getattr(g, "ext", None), dict) else None
        k = (e or {}).get("kind") or kind
        if k in HIDDEN or getattr(g, "hidden", False):
            return
        mesh = world_mesh(g) if g.mesh is not None else None
        own = (g.material or {}).get("color") if isinstance(g.material, dict) else None
        if mesh is not None:
            for f in mesh.faces:
                pts = np.array([(v.x(), v.y(), v.z()) for v in f.vertices], float)
                if len(pts) < 3:
                    continue
                holes = [np.array([(v.x(), v.y(), v.z()) for v in h], float) for h in f.holes]
                n = _normal(pts)
                area = 0.5 * np.linalg.norm(np.cross(pts[1:] - pts[0], np.roll(pts[1:] - pts[0], -1, 0)).sum(0))
                fm = (f.attrs or {}).get("material")
                col = (fm or {}).get("color") if isinstance(fm, dict) else None
                if k in ROOF_SKIN:                       # the tile colour of the style, not the sarking's
                    col = pal["tile"] if k != "cap" else tuple(ch * 0.85 for ch in pal["tile"])
                if col is None and k in ("pool", "pool_equip"):    # the pool's own colours (water, tiles, deck)
                    col = (f.attrs or {}).get("color")
                col = col or own or _kind_color(k, pal, area)
                out.append((pts, holes, tuple(col), n))
        for ch in getattr(g, "children", None) or []:
            if g.mesh is None or not getattr(g, "xform", None):
                walk(ch, k)

    for g in groups:
        walk(g)
    return out


def _normal(p):
    n = np.zeros(3)
    q = np.roll(p, -1, 0)
    n[0] = ((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])).sum()
    n[1] = ((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])).sum()
    n[2] = ((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1])).sum()
    L = np.linalg.norm(n)
    return n / L if L > 1e-12 else np.array([0.0, 0.0, 1.0])


def build_groups(data):
    """The model of the house, fast settings (what the picture shows is the same)."""
    import copy
    from core import wanic_building as B
    d = copy.deepcopy(data)
    d["settings"] = dict(d.get("settings") or {}, **FAST)
    groups, _n = B.build(d, ("structure", "roof"))
    return groups, B.settings_of(d)


def render(data, size=(640, 420), style=None, azimuth=-32.0, elevation=7.0, groups=None, heights=True):
    """The house of ``data`` as a picture: perspective from the front-left corner (azimuth from the front,
    degrees), the sun from the front-right; the lot in lawn with a gravel band and a walk to the porch."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                               QPolygonF, QRadialGradient)
    s0 = data.get("settings") or {}
    style = style or s0.get("house_style") or "modern"
    if groups is None:
        groups, s = build_groups(data)
    else:
        from core import wanic_building as B
        s = B.settings_of(data)
    faces = _faces(groups, s, style)
    W, H = size
    img = QImage(W, H, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, H * 0.62)
    sky.setColorAt(0, QColor(118, 170, 222))
    sky.setColorAt(1, QColor(226, 238, 246))
    p.fillRect(0, 0, W, H, sky)
    if not faces:
        p.end()
        return img
    allp = np.vstack([f[0] for f in faces])
    lo, hi = allp.min(0), allp.max(0)
    c = (lo + hi) / 2
    c[2] = lo[2] + (hi[2] - lo[2]) * 0.55
    R = float(np.linalg.norm(hi - lo)) / 2
    az, el = math.radians(azimuth), math.radians(elevation)
    # the front of the plan is y 0 (low y): the eye stands in front (−y) and to one side
    d_ = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    fov = math.radians(34)
    dist = R / math.sin(fov / 2) * 0.98
    eye = c + d_ * dist
    fwd = (c - eye) / np.linalg.norm(c - eye)
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f_px = (min(W, H * 1.25) / 2) / math.tan(fov / 2)

    def proj(P):
        P = np.atleast_2d(P) - eye
        z = P @ fwd
        z = np.maximum(z, 0.05)
        x = (P @ right) / z * f_px + W / 2
        y = -(P @ up) / z * f_px + H * 0.47
        return np.stack([x, y], 1), z

    def poly(P):
        xy, _z = proj(P)
        return QPolygonF([QPointF(float(a), float(b)) for a, b in xy])

    # the horizon and the lawn
    g0 = lo[2] - 0.02
    hdir = np.array([fwd[0], fwd[1], 0.0])
    hdir /= max(1e-9, float(np.linalg.norm(hdir)))
    hz = float(proj(np.array([eye[0], eye[1], g0]) + hdir * 3000.0)[0][0, 1])     # the horizon, any side
    # tree line far behind
    p.setPen(Qt.NoPen)
    rng = np.random.default_rng(int(abs(hash(round(float(R), 2))) % 10000))
    for k in range(18):
        x = rng.uniform(0, W)
        r = rng.uniform(H * 0.05, H * 0.11)
        p.setBrush(QColor(int(rng.uniform(60, 90)), int(rng.uniform(110, 140)), int(rng.uniform(70, 90))))
        p.drawEllipse(QPointF(x, hz - r * 0.35), r * 1.2, r)
    lawn = QLinearGradient(0, hz, 0, H)
    lawn.setColorAt(0, QColor(112, 160, 82))
    lawn.setColorAt(1, QColor(84, 150, 60))
    p.setBrush(lawn)
    p.drawRect(QRectF(0, hz, W, H - hz))
    # the gravel band round the house and the walk to the porch
    plan_lo, plan_hi = lo.copy(), hi.copy()
    m = 1.0
    band = np.array([[plan_lo[0] - m, plan_lo[1] - m, g0], [plan_hi[0] + m, plan_lo[1] - m, g0],
                     [plan_hi[0] + m, plan_hi[1] + m, g0], [plan_lo[0] - m, plan_hi[1] + m, g0]])
    p.setBrush(QColor(196, 192, 184))
    p.drawPolygon(poly(band))
    porch = [r for r in (data["floors"][0].get("rooms") or []) if r["name"] == "ระเบียง"]
    px = (porch[0]["x"] + porch[0]["w"] / 2) if porch else c[0]
    p.setBrush(QColor(224, 222, 214))
    for k in range(6):
        y = plan_lo[1] - m - 0.5 - k * 0.75
        st_ = np.array([[px - 0.45, y - 0.25, g0], [px + 0.45, y - 0.25, g0], [px + 0.45, y + 0.2, g0],
                        [px - 0.45, y + 0.2, g0]])
        p.drawPolygon(poly(st_))
    # the shadow of the house on the ground (the sun from the front-right, high)
    sun = np.array([0.45, -0.55, 0.70])
    sun /= np.linalg.norm(sun)
    tops = allp[allp[:, 2] > lo[2] + 0.5]
    if len(tops):
        sh = tops - np.outer((tops[:, 2] - g0) / sun[2], sun)
        sh[:, 2] = g0
        pts = np.vstack([sh[:, :2], allp[:, :2]])
        hull = _hull(pts)
        p.setBrush(QColor(30, 50, 20, 70))
        p.drawPolygon(poly(np.column_stack([hull, np.full(len(hull), g0)])))
    # the faces, far to near
    items = []
    for pts, holes, col, n in faces:
        ctr = pts.mean(0)
        to_eye = eye - ctr
        nn = n if n @ to_eye >= 0 else -n
        lam = max(0.0, float(nn @ sun))
        sky_l = 0.5 + 0.5 * nn[2]
        k_ = 0.78 + 0.20 * lam + 0.06 * sky_l
        rgb = tuple(min(255, int(255 * ch * k_)) for ch in col[:3])
        depth = float(np.linalg.norm(to_eye))
        items.append((depth, pts, holes, rgb))
    items.sort(key=lambda t: -t[0])
    edge = QPen(QColor(60, 60, 60, 22), 0.5)
    for depth, pts, holes, rgb in items:
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        path.addPolygon(poly(pts))
        path.closeSubpath()
        for h in holes:
            path.addPolygon(poly(h))
            path.closeSubpath()
        p.setBrush(QColor(*rgb))
        p.setPen(edge)
        p.drawPath(path)
    # shrubs along the front (when the front is seen), a tree on each flank of the picture
    front_seen = d_[1] < -0.2
    for k, fx in enumerate(np.linspace(plan_lo[0] - 0.6, plan_hi[0] + 0.6, 7)):
        if not front_seen or abs(fx - px) < 1.2:
            continue
        ctr = np.array([fx, plan_lo[1] - 0.7, g0 + 0.35])
        xy, z = proj(ctr)
        r = 0.45 * f_px / z[0]
        gr = QRadialGradient(QPointF(xy[0, 0] - r * 0.3, xy[0, 1] - r * 0.3), r * 1.3)
        gr.setColorAt(0, QColor(96, 160, 70))
        gr.setColorAt(1, QColor(40, 96, 40))
        p.setBrush(gr)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(xy[0, 0], xy[0, 1]), r * 1.25, r)
    flank = np.array([right[0], right[1]]) / max(1e-9, float(np.hypot(right[0], right[1])))
    back = -np.array([d_[0], d_[1]]) / max(1e-9, float(np.hypot(d_[0], d_[1])))
    trees = [c[:2] + flank * sg * (R * 0.95 + 1.5) + back * (R * 0.35) for sg in (-1, 1)]
    for tx, ty in trees:
        base = np.array([tx, ty, g0])
        top = base + [0, 0, 3.2]
        (bx, by), zb = proj(base)[0][0], proj(base)[1][0]
        (tx2, ty2) = proj(top)[0][0]
        p.setPen(QPen(QColor(110, 80, 55), max(2.0, 0.18 * f_px / zb)))
        p.drawLine(QPointF(bx, by), QPointF(tx2, ty2))
        r = 1.5 * f_px / zb
        gr = QRadialGradient(QPointF(tx2 - r * 0.3, ty2 - r * 0.4), r * 1.4)
        gr.setColorAt(0, QColor(110, 170, 80))
        gr.setColorAt(1, QColor(46, 100, 44))
        p.setBrush(gr)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(tx2, ty2), r, r * 0.9)
    if heights:
        _heights(p, proj, s, len(data.get("floors") or [1]), plan_lo, plan_hi, g0, hi[2], W, H)
    p.end()
    return img


def levels(settings, storeys, ridge):
    """The levels of a house above the ground, in mm: [(name, mm)] — the floor of each storey, the top of
    the walls (the eave) and the ridge (owner, 15 Dec «เพิ่มเติมให้มีความสูงด้วย»)."""
    fh = float(settings.get("floor_h") or 3.0)
    lift = float(settings.get("floor_lift") or 0.6)
    out = [("ดิน", 0)]
    for k in range(storeys):
        out.append((f"พื้นชั้น {k + 1}", round((lift + k * fh) * 1000)))
    out.append(("ชายคา", round((lift + storeys * fh) * 1000)))
    if ridge * 1000 > out[-1][1] + 150:
        out.append(("สันหลังคา", round(ridge * 1000)))
    return out


def _heights(p, proj, s, storeys, lo, hi, g0, ztop, W, H):
    """A height chain in mm beside the corner of the house on the left of the picture: a tick at each
    level, the level written beside it and the height of each step between."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
    corners = [np.array([x, y]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1])]
    xy = [float(proj(np.array([c_[0], c_[1], g0]))[0][0, 0]) for c_ in corners]
    k = int(np.argmin(xy))
    lv = levels(s, storeys, ztop - g0)
    pts = [proj(np.array([corners[k][0], corners[k][1], g0 + mm / 1000.0]))[0][0] for _n, mm in lv]
    fpx = max(8, min(13, int(H / 30)))
    f = QFont()
    f.setPixelSize(fpx)
    f.setBold(True)
    fm = QFontMetrics(f)
    lw = max(fm.horizontalAdvance(f"+{mm}") for _n, mm in lv) + 6
    # the chain stands just left of the house, never closer to the edge than its labels need
    xl = max(min(float(x) for x, _y in pts) - 10.0, lw + 10.0 + W * 0.12)   # clear of a cropped edge
    pts = [(xl, float(y)) for _x, y in pts]
    p.setFont(f)
    ink = QColor(170, 30, 30)
    p.setPen(QPen(ink, 1.4))
    p.drawLine(QPointF(*pts[0]), QPointF(*pts[-1]))
    used = []
    for i, ((name, mm), (x, y)) in enumerate(zip(lv, pts)):
        p.setPen(QPen(ink, 1.4))
        p.drawLine(QPointF(x - 5, y), QPointF(x + 5, y))
        t = "±0" if mm == 0 else f"+{mm}"
        w = fm.horizontalAdvance(t) + 6
        box = QRectF(x - w - 6, y - fpx * 0.7, w, fpx * 1.4)
        if i == 0 and len(pts) > 1 and abs(pts[1][1] - y) < fpx * 1.5:
            box.moveTop(y + 2)                           # the ground under its tick, the floor above
        if box.top() < H * 0.11:                         # clear of the side's name in the corner
            box.moveTop(H * 0.11)
        if any(box.intersects(u) for u in used):
            continue
        used.append(box)
        p.fillRect(box, QColor(255, 255, 255, 215))
        p.setPen(ink)
        p.drawText(box, Qt.AlignCenter, t)
    # the height of each step, beside the line
    f2 = QFont(f)
    f2.setBold(False)
    f2.setPixelSize(max(7, fpx - 2))
    p.setFont(f2)
    for (n0, a), (n1, b), (x0, y0), (x1, y1) in zip(lv, lv[1:], pts, pts[1:]):
        if abs(y1 - y0) < fpx * 1.6:
            continue
        t = f"{b - a}"
        tw = QFontMetrics(f2).horizontalAdvance(t) + 4
        box = QRectF((x0 + x1) / 2 + 4, (y0 + y1) / 2 - fpx * 0.6, tw, fpx * 1.2)
        p.fillRect(box, QColor(255, 255, 255, 190))
        p.setPen(QColor(60, 60, 60))
        p.drawText(box, Qt.AlignCenter, t)


#: the four sides of the house the user can look at: (name, azimuth from the front, degrees)
SIDES = (("ด้านหน้า", -32.0), ("ด้านขวา", 58.0), ("ด้านหลัง", 148.0), ("ด้านซ้าย", -122.0))


def views(data, size=(480, 320), style=None):
    """[(side name, picture)] of the four sides (owner, 15 Dec «เพิ่มรูปภาพให้เห็นทั้ง 4 ด้าน»), the model
    built once."""
    groups, _s = build_groups(data)
    return [(name, render(data, size, style, azimuth=az, groups=groups)) for name, az in SIDES]


def _hull(pts):
    pts = sorted(set(map(tuple, np.round(pts, 3))))
    if len(pts) < 3:
        return np.array(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for q in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1])


def cache_dir() -> str:
    base = os.environ.get("WANIC_RENDER_CACHE") or os.path.join(os.path.expanduser("~"), ".wanicnsurvey",
                                                                 "house_renders")
    os.makedirs(base, exist_ok=True)
    return base


def cache_key(code, data, size) -> str:
    raw = json.dumps({"f": data.get("floors"), "s": data.get("settings"), "z": list(size), "v": 2},
                     sort_keys=True, ensure_ascii=False, default=str)
    return f"{code}_{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]}.png"


def cached(code, data, size=(480, 320), sides=False):
    """The picture of a house from the cache (the front, or ``sides`` = all four [(name, picture)]),
    rendered and kept the first time."""
    from PySide6.QtGui import QImage
    key = cache_key(code, data, size)[:-4]
    paths = [os.path.join(cache_dir(), f"{key}_{k}.png") for k in range(4 if sides else 1)]
    imgs = [QImage(pth) if os.path.exists(pth) else None for pth in paths]
    if all(i is not None and not i.isNull() for i in imgs):
        return list(zip([n for n, _a in SIDES], imgs)) if sides else imgs[0]
    if sides:
        got = views(data, size)
    else:
        got = [(SIDES[0][0], render(data, size, azimuth=SIDES[0][1]))]
    for pth, (_n, img) in zip(paths, got):
        try:
            img.save(pth)
        except Exception:                               # noqa: BLE001 - a read-only folder: no cache, still a picture
            pass
    return got if sides else got[0][1]


#: บาท/ตร.ม. under the roof for the rough budget on the sheet (the owner's pictures, 15 Dec: 0.63 ลบ. / 45.5,
#: 1.2 ลบ. / 85, 1.66 ลบ. / 123 ตร.ม. ≈ 13,500–14,300) — the real price is the house's BOQ
RATE = {1: 14000.0, 2: 14500.0}


def budget(data) -> float:
    """A rough construction budget (บาท) of a house: the floor area (porches at half) × RATE."""
    floors = data.get("floors") or []
    area = sum(float(r["w"]) * float(r["d"]) * (0.5 if r["name"] == "ระเบียง" else 1.0)
               for f in floors for r in f.get("rooms") or [] if not str(r["name"]).startswith(("ที่จอดรถ", "โรงจอดรถ")))
    car = str((data.get("settings") or {}).get("carport") or "")
    extra = {"1": 3.5 * 6.0, "2": 36.0, "3": 51.0}.get(car, 0.0) * 6000.0
    from core import wanic_pool as PL                  # พูลวิลล่า: the pool by its water, the deck by its area
    pq = PL.quantities(data)
    if pq:
        extra += pq["area"] * POOL_RATE + pq["deck"] * DECK_RATE
    return area * RATE.get(min(len(floors), 2) or 1, 14000.0) + extra


#: บาท per ตร.ม. of water (shell, tiles, filter and equipment) and of deck — a rough market figure
POOL_RATE, DECK_RATE = 20000.0, 3500.0


def rate_of(data) -> float:
    """บาท/ตร.ม. the rough budget uses (owner 16 Dec «เพิ่มข้อความ ค่าก่อสร้าง ตารางเมตรละ....บาท»)."""
    return RATE.get(min(len(data.get("floors") or []), 2) or 1, 14000.0)


def rate_text(data) -> str:
    return f"ค่าก่อสร้าง ตารางเมตรละ {rate_of(data):,.0f} บาท"


def _money(v) -> str:
    return f"{v / 1e6:.2f} ลบ." if v >= 1e6 else f"{v / 1e5:.1f} แสน"


#: under the rough budget on the sheet (owner, 15 Dec)
PRICE_NOTE = "ราคาค่าก่อสร้างขึ้นอยู่กับราคาวัสดุและค่าแรงแต่ละจังหวัด"


def sheet(code, data, views_, plan, size=(1400, 990)):
    """The house on one sheet like the owner's pictures (15 Dec): the front large, the other three sides, the
    plan, and the boxes — the code, the style and roof, the size, bedrooms and bathrooms, the area and the rough
    budget."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
    from core import wanic_building as B
    from core import wanic_house_gallery as G
    W, H = size
    img = QImage(W, H, QImage.Format_ARGB32)
    img.fill(QColor(250, 248, 242))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    m, gap = 24, 14
    top = H * 0.74
    pw = (W - 2 * m - gap) * 0.30
    vw = W - 2 * m - gap - pw

    big = QRectF(m + pw + gap, m, vw, (top - m - gap) * 0.62)
    small_h = (top - m - gap) - big.height() - gap
    sw = (vw - 2 * gap) / 3
    rects = [big] + [QRectF(m + pw + gap + k * (sw + gap), big.bottom() + gap, sw, small_h) for k in range(3)]
    for (name, im), r in zip(views_, rects):
        sc = im.scaled(int(r.width()), int(r.height()), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        sx, sy = (sc.width() - r.width()) / 2, (sc.height() - r.height()) / 2
        p.drawImage(r, sc, QRectF(sx, sy, r.width(), r.height()))
        p.setPen(QPen(QColor(255, 255, 255), 3))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.setFont(QFont("Tahoma", 11 if r is big else 9))
        p.setPen(QColor(40, 40, 40))
        p.fillRect(QRectF(r.left() + 6, r.top() + 6, 90 if r is big else 70, 22), QColor(255, 255, 255, 200))
        p.drawText(QRectF(r.left() + 6, r.top() + 6, 90 if r is big else 70, 22), Qt.AlignCenter, name)
    pr = QRectF(m, m, pw, top - m - gap)
    pl = plan.scaled(int(pr.width()), int(pr.height()), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p.fillRect(pr, QColor(236, 240, 228))
    p.drawImage(QRectF(pr.left() + (pr.width() - pl.width()) / 2, pr.top() + (pr.height() - pl.height()) / 2,
                       pl.width(), pl.height()), pl)
    sm = G.sample_of(code)
    sx = G.summary_of(sm)
    s = B.settings_of(data)
    st = G.STYLES.get(s.get("house_style")) or G.STYLES[G.DEFAULT_STYLE]
    car = str(s.get("carport") or "")
    boxes = [("รหัสแบบบ้าน", code.replace("WANICNSURVEY-", "WANICNSURVEY-\n", 1)), ("ขนาด", f"กว้าง {sx['W']:.2f}\nลึก {sx['D']:.2f} ม."),
             ("คูหา" if sm.get("units") else "ห้อง", (f"{sm['units']} คูหา · คูหาละ {sx['bed'] // sm['units']} นอน {sx['bath'] // sm['units']} น้ำ"
                      if sm.get("units") else f"{sx['bed']} นอน {sx['bath']} น้ำ")
              + (f"\nจอดรถ {car} คัน" if car in ("1", "2", "3") else "")
              + (f"\nสระว่ายน้ำ {sm['pool']['w']:.1f}×{sm['pool']['d']:.1f} ม." if sm.get("pool") else "")
              + f"\nพื้นที่ {sx['area']:.0f} ตร.ม."),
             ("งบก่อสร้างโดยประมาณ", f"{_money(budget(data))}\n(ราคาจริงดู BOQ)"),
             ("สไตล์ / หลังคา", f"{st['name'].split(' (')[0]}\n{G.ROOFS.get(s.get('roof'), s.get('roof')).split(' (')[0]}")]
    bw = (W - 2 * m - gap * (len(boxes) - 1)) / len(boxes)
    for k, (head, body) in enumerate(boxes):
        r = QRectF(m + k * (bw + gap), top + 6, bw, H - top - m - 6)
        p.fillRect(r, QColor(203, 214, 196) if k % 2 == 0 else QColor(222, 214, 198))
        p.setPen(QColor(50, 50, 50))
        p.setFont(QFont("Tahoma", 12, QFont.Bold))
        p.drawText(QRectF(r.left(), r.top() + 10, r.width(), 30), Qt.AlignCenter, head)
        p.setFont(QFont("Tahoma", 17 if k == 0 else 14, QFont.Bold if k == 0 else QFont.Normal))
        p.drawText(QRectF(r.left() + 6, r.top() + 44, r.width() - 12, r.height() - 50),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, body)
        if k == 3:                                    # owner, 15 Dec: the price is not the same everywhere
            # owner 16 Dec «เพิ่มข้อความ ค่าก่อสร้าง ตารางเมตรละ....บาท»: the rate the budget uses
            p.setFont(QFont("Tahoma", 12, QFont.Bold))
            p.setPen(QColor(30, 90, 55))
            p.drawText(QRectF(r.left() + 6, r.top() + 106, r.width() - 12, 48),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, rate_text(data).replace(" ตาราง", "\nตาราง", 1))
            p.setFont(QFont("Tahoma", 11))
            p.setPen(QColor(150, 40, 30))
            p.drawText(QRectF(r.left() + 10, r.top() + 156, r.width() - 20, r.height() - 162),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, PRICE_NOTE)
            p.setPen(QColor(50, 50, 50))
    p.setFont(QFont("Tahoma", 9))
    p.setPen(QColor(90, 90, 90))
    p.drawText(QRectF(m, H - m + 4, W - 2 * m, 18), Qt.AlignRight,
               "ไม่เกิน 2 ชั้น · ช่วงคานไม่ถึง 5 ม. · ไม่เป็นงานวิศวกรรมควบคุม (กฎกระทรวง พ.ศ. 2550) · WANICNSURVEY")
    p.end()
    return img
