# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 นายเวนิช ธัมมะวงษ์ (วิศวกรสำรวจ) — WANICNSURVEY
"""สร้างเอง ทีละส่วน (owner 30 Dec: «ผมต้องการเพิ่มชุดข้อมูล ลักษณะ คลิก เลือก วาง ให้มีทุกวัสดุ เริ่มจากกริด
ให้ผู้ใช้ได้หัดสร้างเอง» … «เสาเข็ม ไปจนถึง หลังคา»): each part of a building from the grid to the roof, as the
footing panel does it — pick a type from its picture, set its sizes, and put it in the model at a point or on every
node of the grid built here. The pieces are tagged as the building's own (part, kind, layer), so they show, hide
and select as those do; each piece carries its quantities, which the panel lists as a BOQ.

The sizes offered first are the program's design defaults (``wanic_building.DEFAULT_SETTINGS``); the stair keeps
กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) ข้อ 22 (ลูกตั้ง ≤ 20 ซม., ลูกนอน ≥ 22 ซม., กว้าง ≥ 80 ซม.), the roof the least
pitch of its covering (``wanic_calc.cover_min_pitch``). A piece built here is not designed: the panel says to
check it with the calculation (แผง «ออกแบบอาคาร» or the member checks) before it is built."""
from __future__ import annotations

import math

EXT = "wanic_selfbuild"
SOURCE_DEFAULTS = "ค่าเริ่มต้นการออกแบบของโปรแกรม (wanic_building.DEFAULT_SETTINGS) — ปรับตามรายการคำนวณ"
SOURCE_STAIR = "กฎกระทรวง ฉบับที่ 55 (พ.ศ. 2543) ข้อ 22: ลูกตั้งไม่เกิน 20 ซม. ลูกนอนไม่น้อยกว่า 22 ซม. กว้างไม่น้อยกว่า 80 ซม."
NOT_DESIGNED = "ชิ้นที่สร้างเองยังไม่ได้ตรวจกำลัง — ตรวจด้วยรายการคำนวณก่อนก่อสร้าง"

CONCRETE = (0.78, 0.78, 0.76)
COLOURS = {"pile": (0.62, 0.62, 0.60), "concrete": CONCRETE, "wall": (0.86, 0.80, 0.72), "plaster": (0.93, 0.92, 0.88),
           "door": (0.55, 0.36, 0.20), "frame": (0.35, 0.25, 0.18), "glass": (0.62, 0.80, 0.90), "steel": (0.45, 0.47, 0.50),
           "roof": (0.70, 0.30, 0.22)}

#: part → (label, layer, [(type key, type name)])
PARTS = {
    "grid": ("กริด", "เส้นกริด", [("1x1", "1 × 1 ช่อง"), ("2x1", "2 × 1 ช่อง"), ("2x2", "2 × 2 ช่อง"), ("3x2", "3 × 2 ช่อง"),
                                   ("3x3", "3 × 3 ช่อง"), ("4x3", "4 × 3 ช่อง"), ("row", "ห้องแถว 4 คูหา"),
                                   ("custom", "กำหนดระยะเอง")]),
    "pile": ("เสาเข็ม", "เสาเข็ม", [("square", "เข็มสี่เหลี่ยมตัน"), ("round", "เข็มกลม (เจาะ/สปัน)"),
                                    ("i", "เข็มรูปตัวไอ"), ("hex", "เข็มหกเหลี่ยมกลวง")]),
    "footing": ("ฐานราก", "ฐานราก", []),                 # the footing panel's own types (wanic_rebar_tool.TYPES)
    "stump": ("ตอม่อ/คานคอดิน", "ตอม่อ", [("stump", "ตอม่อ"), ("gb", "คานคอดิน ทุกแนวกริด"), ("gb_out", "คานคอดิน รอบนอก")]),
    "column": ("เสา", "เสา", [("square", "เสาสี่เหลี่ยมจัตุรัส"), ("rect", "เสาสี่เหลี่ยมผืนผ้า"), ("round", "เสากลม"),
                              ("steel", "เสาเหล็ก (กล่อง)")]),
    "beam": ("คาน", "คาน", [("all", "คาน ทุกแนวกริด"), ("x", "คาน แนวแกน 1 2 3 …"), ("y", "คาน แนวแกน A B C …"),
                            ("out", "คาน รอบนอก")]),
    "slab": ("พื้น", "พื้น", [("all", "พื้นหล่อในที่ ทั้งผัง"), ("bay", "พื้นหล่อในที่ 1 ช่อง"), ("plank", "แผ่นพื้นสำเร็จรูป ทั้งผัง"),
                              ("ground", "พื้นวางบนดิน ทั้งผัง")]),
    "stair": ("บันได", "บันได", [("straight", "บันไดช่วงตรง"), ("L", "บันไดตัว L"), ("U", "บันไดสองช่วง (U)")]),
    "wall": ("ผนัง", "ผนัง", [("out", "ผนังรอบนอก"), ("all", "ผนัง ทุกแนวกริด"), ("x", "ผนัง แนวแกน 1 2 3 …"),
                              ("y", "ผนัง แนวแกน A B C …")]),
    "opening": ("ประตู-หน้าต่าง", "ประตู-หน้าต่าง", [("door", "ประตูบานเปิดเดี่ยว"), ("door2", "ประตูบานเปิดคู่"),
                                                  ("window", "หน้าต่างบานเลื่อน"), ("vent", "ช่องแสง/ช่องลม")]),
    "roof_frame": ("โครงหลังคา", "โครงหลังคา", [("gable", "จั่ว"), ("hip", "ปั้นหยา"), ("shed", "เพิงหมาแหงน")]),
    "roof": ("หลังคา", "หลังคา", [("gable", "หลังคาจั่ว"), ("hip", "หลังคาปั้นหยา"), ("shed", "หลังคาเพิงหมาแหงน"),
                                  ("flat", "หลังคาแบน (ดาดฟ้า)")]),
}
ORDER = list(PARTS)


def defaults() -> dict:
    """Every size the panel starts with, from the program's design defaults."""
    from core import wanic_building as B
    s = B.DEFAULT_SETTINGS
    return {"sx": "4.00, 4.00", "sy": "4.00, 4.00", "ext": 1.0,
            "pile_b": float(s.get("pile_b", 0.18)) if "pile_b" in s else 0.18, "pile_len": 6.0,
            "floor_lift": float(s["floor_lift"]), "foot_depth": float(s["footing_depth"]),
            "foot_t": float(s["footing_t"]),
            "stump_b": float(s["stump"]),
            "gb_b": float(s["gb_b"]), "gb_h": float(s["gb_h"]),
            "col_b": float(s["col"]), "col_h": float(s["col"]), "col_len": float(s["floor_h"]),
            "b_b": float(s["b_b"]), "b_h": float(s["b_h"]), "level": float(s["floor_h"]),
            "slab_t": float(s["slab_t"]), "bay": "1, 1",
            "stair_w": 1.00, "riser": float(s["riser_max"]), "going": float(s["going"]), "stair_t": float(s["stair_t"]),
            "stair_h": float(s["floor_h"]),
            "wall_t": float(s["wall_t"]), "wall_h": float(s["floor_h"]) - float(s["b_h"]),
            "door_w": float(s["door_w"]), "door_h": float(s["door_h"]), "win_w": float(s["win_w"]),
            "win_h": float(s["win_h"]), "sill": float(s["win_sill"]),
            "pitch": float(s["pitch"]), "overhang": float(s["overhang"]), "rafter_sp": float(s["rafter_sp"]),
            "purlin_sp": float(s["purlin_sp"])}


# ---- geometry ---------------------------------------------------------------------------------------------------
def _prism(mesh, poly, z0, z1, x0=0.0, y0=0.0):
    from core import wanic_rebar_tool as T
    T._prism(mesh, poly, z0, z1, x0, y0, 0.0)


def _box(mesh, x0, y0, x1, y1, z0, z1):
    _prism(mesh, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def _bar(mesh, a, b, w, z0, z1):
    """A straight member of width ``w`` from plan point a to b, between z0 and z1."""
    L = math.dist(a, b)
    if L < 1e-6:
        return
    nx, ny = -(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2
    _prism(mesh, [(a[0] - nx, a[1] - ny), (b[0] - nx, b[1] - ny), (b[0] + nx, b[1] + ny), (a[0] + nx, a[1] + ny)], z0, z1)


def _circle(r, n=20):
    return [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _group(mesh, name, part, kind, layer, colour, spec, qty, info=None):
    from core import wanic_building as B
    from core.group import Group
    g = Group(mesh, name=name)
    g.material = {"color": colour}
    g.layer = layer
    B._tag(g, "structure" if part not in ("roof", "roof_frame") else "roof", kind, name, info or [], key=name)
    g.ext[EXT] = {"part": part, "type": spec.get("type"), "qty": [list(q) for q in qty],
                  "spec": {k: v for k, v in spec.items() if isinstance(v, (int, float, str))}}
    return g


def spacings(text) -> list:
    """«4.00, 3.50, 4» → [4.0, 3.5, 4.0]; every spacing > 0."""
    out = []
    for t in str(text or "").replace(";", ",").replace(" ", ",").split(","):
        if t.strip():
            v = float(t)
            if v <= 0:
                raise ValueError("ระยะกริดต้องมากกว่า 0")
            out.append(v)
    return out


GRID_PRESET = {"1x1": ([4.0], [4.0]), "2x1": ([4.0, 4.0], [4.0]), "2x2": ([4.0, 4.0], [4.0, 4.0]),
               "3x2": ([4.0, 4.0, 4.0], [4.0, 4.0]), "3x3": ([4.0, 4.0, 4.0], [4.0, 4.0, 4.0]),
               "4x3": ([4.0, 4.0, 4.0, 4.0], [4.0, 4.0, 4.0]), "row": ([4.0, 4.0, 4.0, 4.0], [12.0])}


def grid_lines(spec) -> tuple:
    """(xs, ys) absolute, from the type's spacings (or the user's) and the point given."""
    t = spec.get("type", "2x2")
    if t in GRID_PRESET and not spec.get("own"):
        sx, sy = GRID_PRESET[t]
    else:
        sx, sy = spacings(spec.get("sx")), spacings(spec.get("sy"))
    x0, y0 = (list(spec.get("at") or (0, 0, 0)) + [0, 0])[:2]
    xs, ys = [x0], [y0]
    for d in sx:
        xs.append(xs[-1] + d)
    for d in sy:
        ys.append(ys[-1] + d)
    return xs, ys


def grids(scene) -> list:
    """The grids built with this panel in the scene: [(xs, ys, z)], newest last."""
    out = []
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT) or {}
        if e.get("part") == "grid" and e.get("xs") and not getattr(g, "hidden", False):
            out.append((e["xs"], e["ys"], e.get("z", 0.0)))
    return out


def nodes(xs, ys) -> list:
    return [(x, y) for x in xs for y in ys]


def segments(xs, ys, which="all") -> list:
    """The grid's bays as segments: along the number lines (x const), the letter lines (y const), both, or round
    the outside."""
    out = []
    if which in ("all", "x"):
        out += [((x, ys[j]), (x, ys[j + 1])) for x in xs for j in range(len(ys) - 1)]
    if which in ("all", "y"):
        out += [((xs[i], y), (xs[i + 1], y)) for y in ys for i in range(len(xs) - 1)]
    if which == "out":
        out += [((x, ys[j]), (x, ys[j + 1])) for x in (xs[0], xs[-1]) for j in range(len(ys) - 1)]
        out += [((xs[i], y), (xs[i + 1], y)) for y in (ys[0], ys[-1]) for i in range(len(xs) - 1)]
    return out


# ---- the parts --------------------------------------------------------------------------------------------------
def build(part: str, spec: dict, grid=None) -> list:
    """The groups of one part. ``spec``: "type", the sizes, "at" (x, y, z) and "where" ("point" | "grid");
    ``grid`` (xs, ys, z) the grid to stand on (the newest one built here) for "grid" and the line-based parts."""
    f = globals().get("_build_" + part)
    if f is None:
        raise ValueError(f"ยังไม่มีชุด {part}")
    return f(dict(spec), grid)


def _pts(spec, grid):
    at = (list(spec.get("at") or (0, 0, 0)) + [0, 0, 0])[:3]
    if spec.get("where") == "grid":
        if not grid:
            raise ValueError("ยังไม่มีกริดในโมเดล — สร้างกริดในหน้า «กริด» ก่อน หรือเลือก «วางที่จุด»")
        return nodes(grid[0], grid[1]), grid[2]
    return [(at[0], at[1])], at[2]


def levels(spec, z_ground: float) -> dict:
    """The levels of the build from the original ground (the grid's level): the footing's base (ฐานรากลึก), its top,
    and the ground floor (ระดับพื้นชั้น 1 = หลังคานคอดิน) — as the building panel builds them."""
    base = z_ground - float(spec.get("foot_depth") or 1.5)
    return {"ground": z_ground, "base": base, "foot_top": base + float(spec.get("foot_t") or 0.30),
            "floor": z_ground + float(spec.get("floor_lift") or 0.0)}


def _need_grid(grid):
    if not grid:
        raise ValueError("ส่วนนี้วางตามแนวกริด — สร้างกริดในหน้า «กริด» ก่อน")
    return grid


def _build_grid(spec, _grid):
    from core.mesh import Mesh
    from core import wanic_gridlines as GL
    from core import wanic_building as B
    xs, ys = grid_lines(spec)
    z = float((list(spec.get("at") or (0, 0, 0)) + [0, 0, 0])[2]) + GL.Z
    ext = float(spec.get("ext") or 1.0)
    ink = {"color": GL.INK, "mat": "เส้นกริด"}
    paper = {"color": GL.PAPER, "mat": "เส้นกริด"}
    m = Mesh()
    a_lo, a_hi, b_lo, b_hi = ys[0] - ext, ys[-1] + ext, xs[0] - ext, xs[-1] + ext
    for i, x in enumerate(xs):
        GL._dashed(m, (x, a_lo), (x, a_hi), z, ink)
        GL._bubble(m, x, a_lo - GL.R, z, str(i + 1), ink, paper)
        GL._bubble(m, x, a_hi + GL.R, z, str(i + 1), ink, paper)
    for j, y in enumerate(ys):
        GL._dashed(m, (b_lo, y), (b_hi, y), z, ink)
        GL._bubble(m, b_lo - GL.R, y, z, B.axis_name(j), ink, paper)
        GL._bubble(m, b_hi + GL.R, y, z, B.axis_name(j), ink, paper)
    yl = a_lo - 2 * GL.R - 0.35                       # the spacings in millimetres, as on the drawings
    for v0, v1 in zip(xs, xs[1:]):
        GL._text(m, GL._mm(v1 - v0), (v0 + v1) / 2, yl, z, GL.DIM_H, ink)
    xl = b_lo - 2 * GL.R - 0.60
    for v0, v1 in zip(ys, ys[1:]):
        GL._text(m, GL._mm(v1 - v0), xl, (v0 + v1) / 2, z, GL.DIM_H, ink)
    name = f"กริด {len(xs) - 1} × {len(ys) - 1} ช่อง ({xs[-1] - xs[0]:.2f} × {ys[-1] - ys[0]:.2f} ม.)"
    g = _group(m, name, "grid", "grid", "เส้นกริด", GL.INK, spec,
               [("ความยาวเส้นกริด (อ้างอิง ไม่คิดราคา)", "ม.",
                 (len(xs) * (a_hi - a_lo) + len(ys) * (b_hi - b_lo)))],
               [("แกน", f"1–{len(xs)} × A–{B.axis_name(len(ys) - 1)}"), ("ระยะ x", ", ".join(f"{d:.2f}" for d in
                                                                                         (b - a for a, b in zip(xs, xs[1:])))),
                ("ระยะ y", ", ".join(f"{d:.2f}" for d in (b - a for a, b in zip(ys, ys[1:]))))])
    g.ext[EXT].update(xs=xs, ys=ys, z=z - GL.Z)
    return [g]


def _pile_poly(t, b):
    if t == "round":
        return _circle(b / 2)
    if t == "hex":
        return _circle(b / 2, 6)
    if t == "i":
        f, w = b, b * 0.30
        return [(-f / 2, -f / 2), (f / 2, -f / 2), (f / 2, -f / 2 + w), (w / 2, -f / 2 + w), (w / 2, f / 2 - w),
                (f / 2, f / 2 - w), (f / 2, f / 2), (-f / 2, f / 2), (-f / 2, f / 2 - w), (-w / 2, f / 2 - w),
                (-w / 2, -f / 2 + w), (-f / 2, -f / 2 + w)]
    return [(-b / 2, -b / 2), (b / 2, -b / 2), (b / 2, b / 2), (-b / 2, b / 2)]


def _area(poly):
    return abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly)))) / 2


def _build_pile(spec, grid):
    from core.mesh import Mesh
    pts, zg = _pts(spec, grid)
    z = levels(spec, zg)["base"]                       # the pile's head under the footing
    t, b, L = spec.get("type", "square"), float(spec["pile_b"]), float(spec["pile_len"])
    poly = _pile_poly(t, b)
    out = []
    for i, (x, y) in enumerate(pts):
        m = Mesh()
        _prism(m, poly, z - L, z, x, y)
        name = f"{dict(PARTS['pile'][2])[t]} {b:.2f} ม. ยาว {L:.2f} ม. #{i + 1}"
        out.append(_group(m, name, "pile", "pile", "เสาเข็ม", COLOURS["pile"], spec,
                          [("เสาเข็ม " + dict(PARTS["pile"][2])[t] + f" {b:.2f} ม.", "ต้น", 1), ("ความยาวเข็ม", "ม.", L)],
                          [("ขนาด", f"{b:.2f} ม."), ("ยาว", f"{L:.2f} ม."), ("หัวเข็มที่ระดับ", f"{z:+.2f} ม.")]))
    return out


def _build_footing(spec, grid):
    from core import wanic_rebar_tool as T
    pts, zg = _pts(spec, grid)
    z = levels(spec, zg)["base"]
    sp = T.default_spec()
    sp.update({k: v for k, v in spec.items() if k in sp})
    sp["stump"] = 0.0                                  # the stump is its own part (ตอม่อ) up to the ground beam
    out = []
    for x, y in pts:
        sp["at"] = (x, y, z)
        gs = T.build(sp)
        gs[0].ext[EXT] = {"part": "footing", "type": sp.get("type"), "qty": [list(q) for q in T.boq(sp)], "spec": {}}
        out += gs
    return out


def _build_stump(spec, grid):
    from core.mesh import Mesh
    t = spec.get("type", "stump")
    out = []
    if t == "stump":
        pts, zg = _pts(spec, grid)
        lv = levels(spec, zg)
        b = float(spec["stump_b"])
        z0, z1 = lv["foot_top"], lv["floor"] - float(spec["gb_h"])
        h = z1 - z0
        if h <= 0.0:
            raise ValueError("ตอม่อสูงไม่พอ — ฐานรากลึกน้อยกว่าความลึกคานคอดิน ตรวจระดับฐานรากและพื้นชั้น 1")
        for i, (x, y) in enumerate(pts):
            m = Mesh()
            _box(m, x - b / 2, y - b / 2, x + b / 2, y + b / 2, z0, z1)
            out.append(_group(m, f"ตอม่อ {b:.2f} × {b:.2f} ม. สูง {h:.2f} ม. #{i + 1}", "stump", "stump", "ตอม่อ",
                              CONCRETE, spec, [("คอนกรีตตอม่อ", "ลบ.ม.", b * b * h), ("ไม้แบบตอม่อ", "ตร.ม.", 4 * b * h)],
                              [("จาก", f"หลังฐานราก {z0:+.2f} ม."), ("ถึง", f"ใต้คานคอดิน {z1:+.2f} ม.")]))
        return out
    xs, ys, z = _need_grid(grid)
    b, h = float(spec["gb_b"]), float(spec["gb_h"])
    top = levels(spec, z)["floor"]                     # หลังคานคอดิน = ระดับพื้นชั้น 1
    for i, (a, c) in enumerate(segments(xs, ys, "all" if t == "gb" else "out")):
        L = math.dist(a, c)
        m = Mesh()
        _bar(m, a, c, b, top - h, top)
        out.append(_group(m, f"คานคอดิน {b:.2f} × {h:.2f} ม. ยาว {L:.2f} ม. #{i + 1}", "stump", "ground_beam",
                          "คานคอดิน", CONCRETE, spec,
                          [("คอนกรีตคานคอดิน", "ลบ.ม.", b * h * L), ("ไม้แบบคานคอดิน", "ตร.ม.", (2 * h + b) * L)]))
    return out


def _build_column(spec, grid):
    from core.mesh import Mesh
    pts, zg = _pts(spec, grid)
    z = levels(spec, zg)["floor"]
    t = spec.get("type", "square")
    b = float(spec["col_b"])
    h = float(spec["col_h"]) if t == "rect" else b
    H = float(spec["col_len"])
    poly = _circle(b / 2) if t == "round" else [(-b / 2, -h / 2), (b / 2, -h / 2), (b / 2, h / 2), (-b / 2, h / 2)]
    a = _area(poly)
    out = []
    for i, (x, y) in enumerate(pts):
        m = Mesh()
        _prism(m, poly, z, z + H, x, y)
        if t == "steel":
            qty = [("เสาเหล็กกล่อง " + f"{b * 1000:.0f}×{b * 1000:.0f} มม.", "ม.", H)]
            col = COLOURS["steel"]
        else:
            per = math.pi * b if t == "round" else 2 * (b + h)
            qty = [("คอนกรีตเสา", "ลบ.ม.", a * H), ("ไม้แบบเสา", "ตร.ม.", per * H)]
            col = CONCRETE
        name = f"{dict(PARTS['column'][2])[t]} {b:.2f}" + (f" × {h:.2f}" if t == "rect" else "") + f" ม. สูง {H:.2f} ม. #{i + 1}"
        out.append(_group(m, name, "column", "column", "เสา", col, spec, qty))
    return out


def _build_beam(spec, grid):
    from core.mesh import Mesh
    xs, ys, z = _need_grid(grid)
    b, h, top = float(spec["b_b"]), float(spec["b_h"]), levels(spec, z)["floor"] + float(spec["level"])
    out = []
    for i, (a, c) in enumerate(segments(xs, ys, spec.get("type", "all"))):
        L = math.dist(a, c)
        m = Mesh()
        _bar(m, a, c, b, top - h, top)
        out.append(_group(m, f"คาน {b:.2f} × {h:.2f} ม. ยาว {L:.2f} ม. #{i + 1}", "beam", "beam", "คาน", CONCRETE, spec,
                          [("คอนกรีตคาน", "ลบ.ม.", b * h * L), ("ไม้แบบคาน", "ตร.ม.", (2 * h + b) * L)]))
    return out


def _build_slab(spec, grid):
    from core.mesh import Mesh
    xs, ys, z = _need_grid(grid)
    t = spec.get("type", "all")
    th = float(spec["slab_t"])
    fl = levels(spec, z)["floor"]
    top = fl if t == "ground" else fl + float(spec["level"])
    if t == "bay":
        i, j = [int(v) - 1 for v in spacings(spec.get("bay") or "1, 1")[:2]]
        if not (0 <= i < len(xs) - 1 and 0 <= j < len(ys) - 1):
            raise ValueError(f"ช่องที่ {i + 1}, {j + 1} ไม่อยู่ในกริด ({len(xs) - 1} × {len(ys) - 1} ช่อง)")
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
    else:
        x0, x1, y0, y1 = xs[0], xs[-1], ys[0], ys[-1]
    A = (x1 - x0) * (y1 - y0)
    m = Mesh()
    _box(m, x0, y0, x1, y1, top - th, top)
    name = f"{dict(PARTS['slab'][2])[t]} หนา {th:.2f} ม. ({A:,.2f} ตร.ม.)"
    if t == "plank":
        qty = [("แผ่นพื้นสำเร็จรูป", "ตร.ม.", A), ("คอนกรีตทับหน้า", "ลบ.ม.", A * 0.05)]
    else:
        qty = [("คอนกรีตพื้น", "ลบ.ม.", A * th), ("ไม้แบบพื้น", "ตร.ม.", 0.0 if t == "ground" else A)]
        if t == "ground":
            qty.append(("ทรายรองพื้น", "ลบ.ม.", A * 0.05))
    return [_group(m, name, "slab", "slab", "พื้น", CONCRETE, spec, qty)]


def _build_stair(spec, grid):
    from core.mesh import Mesh
    at = (list(spec.get("at") or (0, 0, 0)) + [0, 0, 0])[:3]
    at[2] = levels(spec, at[2])["floor"]               # from the ground floor up
    w, R0, g, t, H = (float(spec[k]) for k in ("stair_w", "riser", "going", "stair_t", "stair_h"))
    if R0 > 0.20 + 1e-9 or g < 0.22 - 1e-9 or w < 0.80 - 1e-9:
        raise ValueError("บันไดไม่เป็นไปตาม " + SOURCE_STAIR)
    n = max(2, math.ceil(H / R0 - 1e-9))
    R = H / n
    typ = spec.get("type", "straight")
    flights = [(n, (0.0, 0.0), (1.0, 0.0), 0.0)]
    if typ in ("L", "U"):
        n1 = (n + 1) // 2
        land = max(1.0, w)
        if typ == "L":
            flights = [(n1, (0.0, 0.0), (1.0, 0.0), 0.0), (n - n1, (n1 * g + land / 2, w / 2), (0.0, 1.0), n1 * R)]
        else:
            flights = [(n1, (0.0, 0.0), (1.0, 0.0), 0.0), (n - n1, (n1 * g, w), (-1.0, 0.0), n1 * R)]
    m = Mesh()
    conc = 0.0
    for k, (x0, y0), (dx, dy), z0 in flights:
        nx, ny = -dy, dx
        for s in range(k):
            a = (at[0] + x0 + dx * s * g, at[1] + y0 + dy * s * g)
            c = (a[0] + dx * g, a[1] + dy * g)
            mid0 = (a[0] - nx * w / 2, a[1] - ny * w / 2)
            poly = [mid0, (c[0] - nx * w / 2, c[1] - ny * w / 2), (c[0] + nx * w / 2, c[1] + ny * w / 2),
                    (a[0] + nx * w / 2, a[1] + ny * w / 2)]
            _prism(m, poly, at[2] + z0 + s * R, at[2] + z0 + (s + 1) * R)
        L_ = k * g
        conc += w * (math.hypot(L_, k * R) * t + 0.5 * k * R * g)
    if typ in ("L", "U"):
        n1 = flights[0][0]
        land = max(1.0, w)
        lx0 = at[0] + n1 * g
        ly0, ly1 = (at[1] - w / 2, at[1] + w / 2 + land - w) if typ == "L" else (at[1] - w / 2, at[1] + 1.5 * w)
        _box(m, lx0, ly0, lx0 + land, ly1, at[2] + n1 * R - t, at[2] + n1 * R)
        conc += land * (ly1 - ly0) * t
    name = f"{dict(PARTS['stair'][2])[typ]} กว้าง {w:.2f} ม. {n} ลูกตั้ง × {R * 100:.1f} ซม. ลูกนอน {g * 100:.0f} ซม."
    return [_group(m, name, "stair", "stair", "บันได", CONCRETE, spec,
                   [("คอนกรีตบันได (ประมาณ)", "ลบ.ม.", conc)],
                   [("ลูกตั้ง", f"{R * 100:.1f} ซม. ≤ 20 ซม."), ("ลูกนอน", f"{g * 100:.0f} ซม. ≥ 22 ซม."),
                    ("ที่มา", SOURCE_STAIR)])]


def _build_wall(spec, grid):
    from core.mesh import Mesh
    xs, ys, z = _need_grid(grid)
    t, H = float(spec["wall_t"]), float(spec["wall_h"])
    base = levels(spec, z)["floor"]                    # on the ground beam (the ground floor)
    out = []
    for i, (a, c) in enumerate(segments(xs, ys, spec.get("type", "out"))):
        L = math.dist(a, c)
        m = Mesh()
        _bar(m, a, c, t, base, base + H)
        out.append(_group(m, f"ผนัง หนา {t:.2f} ม. สูง {H:.2f} ม. ยาว {L:.2f} ม. #{i + 1}", "wall", "wall", "ผนัง",
                          COLOURS["wall"], spec, [("ผนังก่อ", "ตร.ม.", L * H), ("ฉาบปูน 2 ด้าน", "ตร.ม.", 2 * L * H)]))
    return out


def _build_opening(spec, grid):
    from core.mesh import Mesh
    at = (list(spec.get("at") or (0, 0, 0)) + [0, 0, 0])[:3]
    typ = spec.get("type", "door")
    along_y = bool(spec.get("along_y"))
    if typ in ("door", "door2"):
        w, h, sill = float(spec["door_w"]) * (2 if typ == "door2" else 1), float(spec["door_h"]), 0.0
    else:
        w, h, sill = float(spec["win_w"]), float(spec["win_h"]), float(spec["sill"])
        if typ == "vent":
            h = min(h, 0.40)
    d = max(float(spec.get("wall_t") or 0.10), 0.10)
    m = Mesh()
    fr = 0.05
    z0 = levels(spec, at[2])["floor"] + sill

    def B_(u0, u1, z_a, z_b, t_=d):
        if along_y:
            _box(m, at[0] - t_ / 2, at[1] + u0, at[0] + t_ / 2, at[1] + u1, z_a, z_b)
        else:
            _box(m, at[0] + u0, at[1] - t_ / 2, at[0] + u1, at[1] + t_ / 2, z_a, z_b)
    B_(-w / 2, -w / 2 + fr, z0, z0 + h)
    B_(w / 2 - fr, w / 2, z0, z0 + h)
    B_(-w / 2, w / 2, z0 + h - fr, z0 + h)
    if typ != "door" and typ != "door2":
        B_(-w / 2, w / 2, z0, z0 + fr)
    leaf = Mesh()
    lt = 0.035 if typ in ("door", "door2") else 0.006
    for u0, u1 in (((-w / 2 + fr, w / 2 - fr),) if typ != "door2" else ((-w / 2 + fr, 0.0), (0.0, w / 2 - fr))):
        if along_y:
            _box(leaf, at[0] - lt / 2, at[1] + u0, at[0] + lt / 2, at[1] + u1, z0 + (fr if typ not in ("door", "door2") else 0),
                 z0 + h - fr)
        else:
            _box(leaf, at[0] + u0, at[1] - lt / 2, at[0] + u1, at[1] + lt / 2,
                 z0 + (fr if typ not in ("door", "door2") else 0), z0 + h - fr)
    name = f"{dict(PARTS['opening'][2])[typ]} {w:.2f} × {h:.2f} ม."
    qty = [(dict(PARTS["opening"][2])[typ] + f" {w:.2f} × {h:.2f} ม.", "ชุด", 1), ("วงกบ", "ม.", 2 * h + (2 if typ not in ("door", "door2") else 1) * w)]
    g1 = _group(m, name + " (วงกบ)", "opening", "opening", "ประตู-หน้าต่าง", COLOURS["frame"], spec, qty,
                [("หมายเหตุ", "ผนังไม่ถูกเจาะช่อง — วางในช่องที่เว้นไว้")])
    g2 = _group(leaf, name + (" (บานประตู)" if typ in ("door", "door2") else " (บานกระจก)"), "opening",
                "door" if typ in ("door", "door2") else "window", "ประตู-หน้าต่าง",
                COLOURS["door"] if typ in ("door", "door2") else COLOURS["glass"], spec, [])
    return [g1, g2]


def _roof_box(spec, grid):
    xs, ys, z = _need_grid(grid)
    ov = float(spec["overhang"])
    top = levels(spec, z)["floor"] + float(spec["level"])
    return xs[0] - ov, ys[0] - ov, xs[-1] + ov, ys[-1] + ov, top


def _build_roof_frame(spec, grid):
    from core.mesh import Mesh
    x0, y0, x1, y1, top = _roof_box(spec, grid)
    typ = spec.get("type", "gable")
    pitch = math.radians(float(spec["pitch"]))
    sp, ps = float(spec["rafter_sp"]), float(spec["purlin_sp"])
    W = y1 - y0
    rise = (W if typ == "shed" else W / 2) * math.tan(pitch)
    m = Mesh()
    sec = 0.10
    rafters, L_r = 0, 0.0
    ym = (y0 + y1) / 2
    tn = math.tan(pitch)
    dh = min(W / 2, (x1 - x0) / 2)                   # a hip's run along x
    segs = []
    x = x0
    while x <= x1 + 1e-6:
        if typ == "shed":
            segs.append(((x, y0, top), (x, y1, top + rise)))
        elif typ == "hip":
            # a common rafter between the hips; past them a jack rafter, up to the hip only
            reach = min(1.0, min(x - x0, x1 - x) / dh) if dh > 1e-9 else 1.0
            if reach > 1e-3:
                yh = (ym - y0) * reach
                segs += [((x, y0, top), (x, y0 + yh, top + yh * tn)), ((x, y1, top), (x, y1 - yh, top + yh * tn))]
        else:
            segs += [((x, y0, top), (x, ym, top + rise)), ((x, y1, top), (x, ym, top + rise))]
        x += sp
    if typ == "hip":                                   # the end slopes' jack rafters, square to the end eaves
        y = y0 + sp
        while y < y1 - 1e-6:
            xh = min(y - y0, y1 - y) / max(W / 2, 1e-9) * dh
            if xh > 1e-3:
                segs += [((x0, y, top), (x0 + xh, y, top + xh * tn)), ((x1, y, top), (x1 - xh, y, top + xh * tn))]
            y += sp
    for a, b in segs:
        _sloped(m, a, b, sec)
        L_r += math.dist(a, b)
        rafters += 1
    # ridge / purlins along x
    purl, L_p = 0, 0.0
    run = W if typ == "shed" else W / 2
    k = 0
    while k * ps <= run / math.cos(pitch) + 1e-6:
        d = k * ps * math.cos(pitch)
        zz = top + d * math.tan(pitch) + sec
        # a hip roof's purlins stop at the hips, and the end slopes have their own, along y
        xo = d * dh / max(W / 2, 1e-9) if typ == "hip" else 0.0
        if x1 - xo - (x0 + xo) > 0.05:
            for y in ((y0 + d,) if typ == "shed" else (y0 + d, y1 - d)):
                _box(m, x0 + xo, y - 0.025, x1 - xo, y + 0.025, zz, zz + 0.05)
                L_p += x1 - x0 - 2 * xo
                purl += 1
        if typ == "hip" and (y1 - d) - (y0 + d) > 0.05:
            for xe in (x0 + xo, x1 - xo):
                _box(m, xe - 0.025, y0 + d, xe + 0.025, y1 - d, zz, zz + 0.05)
                L_p += (y1 - d) - (y0 + d)
                purl += 1
        k += 1
    L_h = 0.0
    if typ == "hip":                                   # ตะเฆ่: corner to the ridge's end, four of them
        ym, d = (y0 + y1) / 2, min(W / 2, (x1 - x0) / 2)
        for cx, cy, rx in ((x0, y0, x0 + d), (x0, y1, x0 + d), (x1, y0, x1 - d), (x1, y1, x1 - d)):
            a, b = (cx, cy, top), (rx, ym, top + rise)
            _sloped(m, a, b, sec)
            L_h += math.dist(a, b)
        _box(m, x0 + d, ym - 0.05, x1 - d, ym + 0.05, top + rise, top + rise + 0.15)
    elif typ != "shed":
        _box(m, x0, (y0 + y1) / 2 - 0.05, x1, (y0 + y1) / 2 + 0.05, top + rise, top + rise + 0.15)
    name = f"โครงหลังคา{dict(PARTS['roof_frame'][2])[typ]} ชัน {math.degrees(pitch):.0f}° (จันทันห่าง {sp:.2f} ม.)"
    qty = [("จันทัน (เหล็กรูปพรรณ)", "ม.", L_r), ("แป (เหล็กรูปพรรณ)", "ม.", L_p)]
    if typ == "gable":
        qty.append(("อกไก่", "ม.", x1 - x0))
    elif typ == "hip":
        qty += [("อกไก่", "ม.", max(x1 - x0 - 2 * min(W / 2, (x1 - x0) / 2), 0.0)), ("ตะเฆ่", "ม.", L_h)]
    return [_group(m, name, "roof_frame", "rafter", "โครงหลังคา", COLOURS["steel"], spec, qty,
                   [("จันทัน", f"{rafters} ตัว"), ("แป", f"{purl} แนว"), ("หมายเหตุ", NOT_DESIGNED)])]


def _sloped(m, a, b, s):
    """A square member of side ``s`` from 3-D point a to b, its top on the line."""
    from PySide6.QtGui import QVector3D as V
    d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    L = math.sqrt(sum(c * c for c in d))
    if L < 1e-6:
        return
    side = (0.0, 0.0, 0.0)
    h = math.hypot(d[0], d[1])
    ux, uy = (-d[1] / h, d[0] / h) if h > 1e-9 else (1.0, 0.0)
    side = (ux * s / 2, uy * s / 2, 0.0)
    corners = []
    for sx_, dz in ((-1, 0.0), (1, 0.0), (1, -s), (-1, -s)):
        corners.append((side[0] * sx_, side[1] * sx_, dz))
    A = [V(a[0] + c[0], a[1] + c[1], a[2] + c[2]) for c in corners]
    Bq = [V(b[0] + c[0], b[1] + c[1], b[2] + c[2]) for c in corners]
    m.add_face(A[::-1])
    m.add_face(Bq)
    for i in range(4):
        m.add_face([A[i], A[(i + 1) % 4], Bq[(i + 1) % 4], Bq[i]])


def _build_roof(spec, grid):
    from core.mesh import Mesh
    from PySide6.QtGui import QVector3D as V
    x0, y0, x1, y1, top = _roof_box(spec, grid)
    typ = spec.get("type", "gable")
    pitch = math.radians(float(spec["pitch"]))
    W, Lx = y1 - y0, x1 - x0
    m = Mesh()
    zt = top + 0.10 + 0.05
    if typ == "flat":
        _box(m, x0, y0, x1, y1, top, top + 0.10)
        A = Lx * W
        qty = [("พื้นหลังคาคอนกรีต (ดาดฟ้า)", "ตร.ม.", A), ("กันซึมดาดฟ้า", "ตร.ม.", A)]
        name = f"หลังคาแบน (ดาดฟ้า) {Lx:.2f} × {W:.2f} ม."
    else:
        if typ == "shed":
            rise = W * math.tan(pitch)
            planes = [[(x0, y0, zt), (x1, y0, zt), (x1, y1, zt + rise), (x0, y1, zt + rise)]]
        elif typ == "gable":
            rise = W / 2 * math.tan(pitch)
            ym = (y0 + y1) / 2
            planes = [[(x0, y0, zt), (x1, y0, zt), (x1, ym, zt + rise), (x0, ym, zt + rise)],
                      [(x1, y1, zt), (x0, y1, zt), (x0, ym, zt + rise), (x1, ym, zt + rise)]]
        else:
            rise = W / 2 * math.tan(pitch)
            ym, d = (y0 + y1) / 2, min(W / 2, Lx / 2)
            ra, rb = x0 + d, x1 - d
            planes = [[(x0, y0, zt), (x1, y0, zt), (rb, ym, zt + rise), (ra, ym, zt + rise)],
                      [(x1, y1, zt), (x0, y1, zt), (ra, ym, zt + rise), (rb, ym, zt + rise)],
                      [(x0, y1, zt), (x0, y0, zt), (ra, ym, zt + rise)],
                      [(x1, y0, zt), (x1, y1, zt), (rb, ym, zt + rise)]]
        A = 0.0
        for pl in planes:
            m.add_face([V(*p) for p in pl])
            m.add_face([V(p[0], p[1], p[2] - 0.01) for p in reversed(pl)])
            A += _area3(pl)
        qty = [("วัสดุมุงหลังคา (ตามพื้นที่ลาด)", "ตร.ม.", A)]
        if typ != "shed":
            qty.append(("ครอบสันหลังคา", "ม.", (x1 - x0) if typ == "gable" else (rb - ra) + 4 * math.hypot(d, W / 2)))
        name = f"{dict(PARTS['roof'][2])[typ]} ชัน {math.degrees(pitch):.0f}° ({A:,.2f} ตร.ม.)"
    from core import wanic_calc as C
    cov = spec.get("cover") or "กระเบื้องคอนกรีต"
    info = [("ระยะยื่นชายคา", f"{float(spec['overhang']):.2f} ม.")]
    try:
        pmin = C.COVER_MIN_PITCH.get("คอนกรีต") if "คอนกรีต" in cov else None
        if pmin and typ != "flat" and math.degrees(pitch) < pmin:
            info.append(("⚠ ความชัน", f"น้อยกว่าที่วัสดุมุง{cov}ต้องการ ({pmin:g}°)"))
    except Exception:                                   # noqa: BLE001 - the note is a help
        pass
    return [_group(m, name, "roof", "skin", "หลังคา", COLOURS["roof"], spec, qty, info)]


def _area3(pl):
    ax = ay = az = 0.0
    for i in range(len(pl)):
        p, q = pl[i], pl[(i + 1) % len(pl)]
        ax += (p[1] - q[1]) * (p[2] + q[2])
        ay += (p[2] - q[2]) * (p[0] + q[0])
        az += (p[0] - q[0]) * (p[1] + q[1])
    return 0.5 * math.sqrt(ax * ax + ay * ay + az * az)


def boq(scene) -> list:
    """[(piece, item, unit, quantity)] of every piece built with this panel in the scene (not hidden)."""
    out = []
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT)
        if e and not getattr(g, "hidden", False):
            for item, unit, q in e.get("qty") or []:
                out.append((g.name, item, unit, float(q)))
    return out


def totals(rows) -> list:
    """The BOQ summed by item and unit."""
    acc = {}
    for _p, item, unit, q in rows:
        acc[(item, unit)] = acc.get((item, unit), 0.0) + q
    return [(i, u, q) for (i, u), q in acc.items()]
