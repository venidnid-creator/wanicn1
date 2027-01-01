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
    "deck": ("คานยื่น+พื้นยื่น", "คานยื่น", [("y0", "ยื่นด้านหน้า (แนว A)"), ("y1", "ยื่นด้านหลัง (แนวสุดท้าย)"),
                                         ("x0", "ยื่นด้านซ้าย (แนว 1)"), ("x1", "ยื่นด้านขวา (แนวสุดท้าย)")]),
    "stair": ("บันได", "บันได", [("straight", "บันไดช่วงตรง"), ("L", "บันไดตัว L"), ("U", "บันไดสองช่วง (U)")]),
    "wall": ("ผนัง", "ผนัง", [("out", "ผนังรอบนอก"), ("all", "ผนัง ทุกแนวกริด"), ("x", "ผนัง แนวแกน 1 2 3 …"),
                              ("y", "ผนัง แนวแกน A B C …")]),
    "opening": ("ประตู-หน้าต่าง", "ประตู-หน้าต่าง", [("door", "ประตูบานเปิดเดี่ยว"), ("door2", "ประตูบานเปิดคู่"),
                                                  ("window", "หน้าต่างบานเลื่อน"), ("vent", "ช่องแสง/ช่องลม")]),
    "roof_frame": ("โครงหลังคา", "โครงหลังคา", [("gable", "จั่ว"), ("hip", "ปั้นหยา"), ("shed", "เพิงหมาแหงน")]),
    "roof": ("หลังคา", "หลังคา", [("gable", "หลังคาจั่ว"), ("hip", "หลังคาปั้นหยา"), ("shed", "หลังคาเพิงหมาแหงน"),
                                  ("flat", "หลังคาแบน (ดาดฟ้า)")]),
    "ceiling": ("ฝ้าเพดาน", "ฝ้าเพดาน", [("cline", "ฝ้ายิปซัมฉาบเรียบ (ซีลาย)"), ("tbar", "ฝ้ายิปซัม ทีบาร์"),
                                          ("fc", "ฝ้าไฟเบอร์ซีเมนต์ (ห้องเปียก)"), ("soffit", "ฝ้าชายคา")]),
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
            "deck_L": 1.50, "deck_lvl": 0.0, "deck_from": 0.0, "deck_to": 0.0, "deck_t": float(s["slab_t"]),
            "tile": 0.0, "dl": 0.0, "ll": 0.0, "dk_tile": 0.0, "dk_dl": 0.0, "dk_ll": 0.0,
            "pitch": float(s["pitch"]), "overhang": float(s["overhang"]), "rafter_sp": float(s["rafter_sp"]),
            "purlin_sp": float(s["purlin_sp"]), "ceil_h": float(s["floor_h"]) - float(s["b_h"])}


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


# ---- minimum reinforcement of a piece built here (owner 1 Jan «มีวัสดุอุปกรณ์ครบไหม») ------------------------------
#: where the preliminary steel comes from — the calculation («คำนวณโครงสร้าง») then designs the real bars
SOURCE_REBAR = ("เหล็กเสริมเบื้องต้น = ปริมาณขั้นต่ำตามมาตรฐาน: เสา/ตอม่อ ≥ 1 % ของหน้าตัด อย่างน้อย 4 เส้น (เสากลม 6) "
                "ปลอกห่าง ≤ 16 db, 48 dปลอก, ด้านแคบ — ACI 318 ข้อ 10.9.1–10.9.2, 7.10.5 · คาน As ≥ 14 bd/fy บน-ล่าง อย่างน้อย "
                "2 เส้น ปลอกห่าง ≤ d/2 — ACI 318 ข้อ 10.5.1, 11.5.5 · พื้น/บันได เหล็กกันร้าว ≥ 0.0020 bh สองทาง ห่าง ≤ 3h และ "
                "45 ซม. — ACI 318 ข้อ 7.12.2 (วสท. 1008 ตามกัน) · ระยะหุ้ม: พื้น 2 ซม. คาน/เสา 4 ซม. ติดดิน 5 ซม. — ACI 318 "
                "ข้อ 7.7.1 · น้ำหนักเหล็ก มอก. 20/24 (มยผ. 1103) · ลวดผูก 30 กก./ตัน (หลักเกณฑ์กรมบัญชีกลาง) · เผื่อตัด 5 % — "
                "กด «คำนวณโครงสร้าง» เพื่อออกแบบเหล็กจริงตามน้ำหนัก")
FY_DB, FY_RB = 4000.0, 2400.0                      # SD40, SR24 (ksc)
AREA = {6: 0.283, 9: 0.636, 12: 1.131, 16: 2.011, 20: 3.142}


def _kg_m(kind: str, d: int) -> float:
    from core.wanic_std2569 import kg_per_m
    return kg_per_m(kind, d)


def _bar_rows(bars: dict) -> list:
    """{("DB", 12): metres, …} → the BOQ rows: each size in kg (with 5 % cutting waste) and the tie wire."""
    from core import wanic_rc as R
    rows, kg_all = [], 0.0
    for (kind, d), m in sorted(bars.items(), key=lambda kv: (kv[0][0] != "DB", kv[0][1])):
        if m <= 0:
            continue
        w = _kg_m(kind, d)
        kg = m * w * (1 + R.WASTE)
        kg_all += kg
        rows.append((f"เหล็กเสริม {kind}{d} เบื้องต้น (ยาวรวม {m:,.2f} ม. · {w:.3f} กก./ม. · เผื่อตัด 5%)", "กก.", kg))
    if kg_all:
        rows.append(("ลวดผูกเหล็ก", "กก.", kg_all / 1000.0 * R.TIE_WIRE_KG_PER_T))
    return rows


def column_bars(b: float, h: float, H: float, round_: bool = False, cover: float = 0.04) -> dict:
    """A column / stump: main bars ≥ 1 % Ag, at least 4 (6 round), DB12 or DB16; ties RB6 at the smallest of 16 db,
    48 d_tie and the least side (to 5 cm down), hooks 135° 2 × 10 cm."""
    Ag = (math.pi * b * b / 4.0 if round_ else b * h) * 1e4
    need = 0.01 * Ag
    for d in (12, 16, 20):
        n = max(6 if round_ else 4, math.ceil(need / AREA[d]))
        if n <= (10 if round_ else 8):
            break
    if not round_ and n % 2:
        n += 1
    s = min(16 * d / 1000.0, 48 * 0.006, min(b, h))
    s = max(0.10, math.floor(s / 0.05 + 1e-9) * 0.05)
    per = (math.pi * (b - 2 * cover) if round_ else 2 * ((b - 2 * cover) + (h - 2 * cover))) + 0.20
    return {("DB", d): n * (H + 0.40), ("RB", 6): (math.floor(H / s + 1e-9) + 1) * per}


def beam_bars(b: float, h: float, L: float, cover: float = 0.04) -> dict:
    """A beam: top and bottom each ≥ 14 bd/fy, at least 2 × DB12 (DB16 when more than 4 are needed), run through with
    0.40 m anchor; stirrups RB6 at d/2 (≤ 0.20 m, to 5 cm down)."""
    d_eff = h - cover - 0.012
    need = 14.0 / FY_DB * b * 100 * d_eff * 100
    d = 12
    n = max(2, math.ceil(need / AREA[12]))
    if n > 4:
        d, n = 16, max(2, math.ceil(need / AREA[16]))
    s = max(0.10, math.floor(min(d_eff / 2.0, 0.20) / 0.05 + 1e-9) * 0.05)
    per = 2 * ((b - 2 * cover) + (h - 2 * cover)) + 0.20
    return {("DB", d): 2 * n * (L + 0.40), ("RB", 6): (math.floor(L / s + 1e-9) + 1) * per}


def slab_bars(A: float, lx: float, ly: float, t: float, cover: float = 0.02) -> dict:
    """A slab (or a stair's waist): RB9 both ways at ρ = 0.0020 (SR24), spacing ≤ 3h and 0.45 m (to 2.5 cm down)."""
    need = 0.0020 * 100 * t * 100                       # cm² per metre
    s = min(AREA[9] / need, 3 * t, 0.45)
    s = max(0.10, math.floor(s / 0.025 + 1e-9) * 0.025)
    m = (ly / s + 1) * (lx + 0.20) + (lx / s + 1) * (ly + 0.20)
    return {("RB", 9): m}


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
                              CONCRETE, spec, [("คอนกรีตตอม่อ", "ลบ.ม.", b * b * h), ("ไม้แบบตอม่อ", "ตร.ม.", 4 * b * h)]
                              + _bar_rows(column_bars(b, b, h, cover=0.05)),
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
                          [("คอนกรีตคานคอดิน", "ลบ.ม.", b * h * L), ("ไม้แบบคานคอดิน", "ตร.ม.", (2 * h + b) * L)]
                          + _bar_rows(beam_bars(b, h, L, cover=0.05)), [("ที่มาเหล็ก", SOURCE_REBAR)]))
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
            qty = [("คอนกรีตเสา", "ลบ.ม.", a * H), ("ไม้แบบเสา", "ตร.ม.", per * H)] + _bar_rows(
                column_bars(b, h, H, round_=(t == "round")))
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
                          [("คอนกรีตคาน", "ลบ.ม.", b * h * L), ("ไม้แบบคาน", "ตร.ม.", (2 * h + b) * L)]
                          + _bar_rows(beam_bars(b, h, L)), [("ที่มาเหล็ก", SOURCE_REBAR)]))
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
        qty += _bar_rows(slab_bars(A, x1 - x0, y1 - y0, th))
    if float(spec.get("tile") or 0) > 0:
        qty.append(("ปูกระเบื้องพื้น (รวมปูนทราย)", "ตร.ม.", A))
    return [_group(m, name, "slab", "slab", "พื้น", CONCRETE, spec, qty, [("ที่มาเหล็ก", SOURCE_REBAR)])]


#: where the deck's numbers come from (owner 31 Dec «ทุกข้อมูลจะต้องมีที่มา»)
SOURCE_DECK = ("น้ำหนักจรขั้นต่ำ: กฎกระทรวงกำหนดการรับน้ำหนัก ความต้านทาน ความคงทนของอาคาร และพื้นดินที่รองรับอาคาร "
               "พ.ศ. 2566 ข้อ 11 (ค่าที่ผู้ใช้ใส่ต่ำกว่านี้ใช้ค่ากฎกระทรวง) · กระเบื้องและน้ำหนักคงที่อื่น: ค่าที่ผู้ใช้กำหนด "
               "(ให้ใช้น้ำหนักจากผู้ผลิต/ตารางน้ำหนักวัสดุ) · พื้นทางเดียว/สองทางและการถ่ายน้ำหนักลงคาน: วสท. วิธีสัมประสิทธิ์ "
               "(ตัวคำนวณพื้นของโปรแกรม) · คานยื่นลึก ≥ L/8: ACI 318 ตาราง 9.5(a)")


def deck_range(xs, ys, side, a=0, b=0) -> tuple:
    """The grid lines along the deck's side it runs over: bays ``a``..``b`` (1-based, 0 = to the end) →
    (the coordinates along the line)."""
    st = list(xs if side in ("y0", "y1") else ys)
    n = len(st) - 1
    a = int(a or 1)
    b = int(b or n)
    if not (1 <= a <= b <= n):
        raise ValueError(f"ช่วงคานยื่นช่องที่ {a}–{b} ไม่อยู่ในกริด (ด้านนี้มี {n} ช่อง)")
    return st[a - 1:b + 1]


def deck_edge(xs, ys, side, a=0, b=0):
    """The deck's line on the grid: (x, y, w, dir) — its start, its length along the line, out which way."""
    st = deck_range(xs, ys, side, a, b)
    if side in ("y0", "y1"):
        return st[0], (ys[0] if side == "y0" else ys[-1]), st[-1] - st[0], "-y" if side == "y0" else "+y"
    return (xs[0] if side == "x0" else xs[-1]), st[0], st[-1] - st[0], "-x" if side == "x0" else "+x"


def _build_deck(spec, grid):
    """คานยื่น + พื้นยื่น (owner 31 Dec): a cantilever beam out of every grid point on one side, an edge beam over their
    tips and the slab on them — at the ground beams' level (0) or the beams' (1)."""
    from core.mesh import Mesh
    xs, ys, z = _need_grid(grid)
    side = spec.get("type", "y0")
    L, t = float(spec["deck_L"]), float(spec["deck_t"])
    if L <= 0 or L > 3.0 + 1e-9:
        raise ValueError("ระยะยื่นต้องมากกว่า 0 และไม่เกิน 3.00 ม.")
    lv = levels(spec, z)
    up = int(round(float(spec.get("deck_lvl") or 0)))
    top = lv["floor"] + (float(spec["level"]) if up else 0.0)
    b, h = (float(spec["b_b"]), float(spec["b_h"])) if up else (float(spec["gb_b"]), float(spec["gb_h"]))
    a_, b_ = int(float(spec.get("deck_from") or 0)), int(float(spec.get("deck_to") or 0))
    x0, y0, w, d = deck_edge(xs, ys, side, a_, b_)
    dx, dy = {"-y": (0, -1), "+y": (0, 1), "-x": (-1, 0), "+x": (1, 0)}[d]
    st = deck_range(xs, ys, side, a_, b_)
    pts = [(v, y0) if dy else (x0, v) for v in st]
    tips = [(p[0] + dx * L, p[1] + dy * L) for p in pts]
    out = []
    # the cantilever the main member, out to the edge beam's outer face; the edge beam between the cantilevers'
    # sides — no concrete in both (owner 31 Dec «ให้คานที่ยื่นออกมาเป็นหลัก และคานที่ฝากไม่ให้วัสดุอมกัน»)
    for i, (p, q) in enumerate(zip(pts, tips)):
        m = Mesh()
        _bar(m, p, (q[0] + dx * b / 2, q[1] + dy * b / 2), b, top - h, top)
        out.append(_group(m, f"คานยื่น {b:.2f} × {h:.2f} ม. ยื่น {L:.2f} ม. #{i + 1}", "deck", "beam", "คาน", CONCRETE,
                          spec, [("คอนกรีตคาน", "ลบ.ม.", b * h * (L + b / 2)), ("ไม้แบบคาน", "ตร.ม.", (2 * h + b) * (L + b / 2))]
                          + _bar_rows(beam_bars(b, h, L + b / 2))))
    for i, (p, q) in enumerate(zip(tips, tips[1:])):
        ex, ey = (q[0] - p[0]) / math.dist(p, q), (q[1] - p[1]) / math.dist(p, q)
        p = (p[0] + ex * b / 2, p[1] + ey * b / 2)
        q = (q[0] - ex * b / 2, q[1] - ey * b / 2)
        Lb = math.dist(p, q)
        m = Mesh()
        _bar(m, p, q, b, top - h, top)
        out.append(_group(m, f"คานขอบปลายคานยื่น {b:.2f} × {h:.2f} ม. ยาว {Lb:.2f} ม. #{i + 1}", "deck", "beam", "คาน",
                          CONCRETE, spec, [("คอนกรีตคาน", "ลบ.ม.", b * h * Lb), ("ไม้แบบคาน", "ตร.ม.", (2 * h + b) * Lb)]
                          + _bar_rows(beam_bars(b, h, Lb))))
    rx0, rx1 = sorted((pts[0][0], tips[-1][0]))
    ry0, ry1 = sorted((pts[0][1], tips[-1][1]))
    A = (rx1 - rx0) * (ry1 - ry0)
    m = Mesh()
    _box(m, rx0, ry0, rx1, ry1, top - t, top)
    qty = [("คอนกรีตพื้น", "ลบ.ม.", A * t), ("ไม้แบบพื้น", "ตร.ม.", A)] + _bar_rows(
        slab_bars(A, rx1 - rx0, ry1 - ry0, t))
    if float(spec.get("dk_tile", spec.get("tile")) or 0) > 0:
        qty.append(("ปูกระเบื้องพื้น", "ตร.ม.", A))
    out.append(_group(m, f"พื้นยื่นบนคานยื่น หนา {t:.2f} ม. ({A:,.2f} ตร.ม.)", "deck", "slab", "พื้น", CONCRETE, spec, qty,
                      info=[("ที่มา", SOURCE_DECK)]))
    return out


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
    soffit = riser = rail = 0.0
    bars = {}
    for k, (x0, y0), (dx, dy), z0 in flights:
        slope = math.hypot(k * g, k * R)
        soffit += w * slope
        riser += k * w * R
        rail += slope
        for kk, v in slab_bars(w * slope, w, slope, t).items():
            bars[kk] = bars.get(kk, 0.0) + v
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
        soffit += land * (ly1 - ly0)
        rail += land + (ly1 - ly0 - w if typ == "L" else 0.0)
        for kk, v in slab_bars(land * (ly1 - ly0), land, ly1 - ly0, t).items():
            bars[kk] = bars.get(kk, 0.0) + v
    name = f"{dict(PARTS['stair'][2])[typ]} กว้าง {w:.2f} ม. {n} ลูกตั้ง × {R * 100:.1f} ซม. ลูกนอน {g * 100:.0f} ซม."
    return [_group(m, name, "stair", "stair", "บันได", CONCRETE, spec,
                   [("คอนกรีตบันได (ประมาณ)", "ลบ.ม.", conc), ("ไม้แบบท้องบันได/ชานพัก", "ตร.ม.", soffit),
                    ("ไม้แบบลูกตั้ง", "ตร.ม.", riser), ("ราวบันได (ข้างเดียว)", "ม.", rail)] + _bar_rows(bars),
                   [("ลูกตั้ง", f"{R * 100:.1f} ซม. ≤ 20 ซม."), ("ลูกนอน", f"{g * 100:.0f} ซม. ≥ 22 ซม."),
                    ("ที่มา", SOURCE_STAIR), ("ที่มาเหล็ก", SOURCE_REBAR)])]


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
                          COLOURS["wall"], spec, [("ผนังก่อ", "ตร.ม.", L * H), ("ฉาบปูน 2 ด้าน", "ตร.ม.", 2 * L * H),
                                                  ("ทาสีรองพื้น + สีทับหน้า 2 ด้าน", "ตร.ม.", 2 * L * H)]))
        out[-1].ext[EXT].update(seg=[list(a), list(c)], base=base, H=H, t=t)
    return out


# ---- the openings cut the walls (owner 31 Dec «ทำต่อทุกข้อที่ทำได้») ------------------------------------------------
def _wall_holes(w, holes) -> list:
    """The openings in one wall: [(u0, u1, z0, z1)] along it from its start, clipped to it."""
    (ax, ay), (cx, cy) = w["seg"]
    L = math.hypot(cx - ax, cy - ay)
    if L < 1e-6:
        return []
    ux, uy = (cx - ax) / L, (cy - ay) / L
    along_y_wall = abs(ux) < 0.5
    out = []
    for h in holes:
        if bool(h["along_y"]) != along_y_wall:
            continue
        dx, dy = h["x"] - ax, h["y"] - ay
        u = dx * ux + dy * uy
        off = abs(-dx * uy + dy * ux)
        if off > float(w["t"]) / 2 + 0.06 or u < -1e-6 or u > L + 1e-6:
            continue
        u0, u1 = max(u - h["w"] / 2, 0.0), min(u + h["w"] / 2, L)
        z0, z1 = max(h["z0"], w["base"]), min(h["z0"] + h["h"], w["base"] + w["H"])
        if u1 - u0 > 1e-3 and z1 - z0 > 1e-3:
            out.append((u0, u1, z0, z1))
    return sorted(out)


def wall_mesh(w, cut):
    """The wall's solid less its openings: full-height pieces between them, the parts under the sills and over the
    heads. → (mesh, net area)."""
    from core.mesh import Mesh
    (ax, ay), (cx, cy) = w["seg"]
    L = math.hypot(cx - ax, cy - ay)
    ux, uy = (cx - ax) / L, (cy - ay) / L
    t, z0w, z1w = float(w["t"]), float(w["base"]), float(w["base"]) + float(w["H"])
    m = Mesh()

    def piece(u0, u1, z0, z1):
        if u1 - u0 > 1e-4 and z1 - z0 > 1e-4:
            _bar(m, (ax + ux * u0, ay + uy * u0), (ax + ux * u1, ay + uy * u1), t, z0, z1)
    u = 0.0
    area = L * (z1w - z0w)
    for u0, u1, h0, h1 in cut:
        piece(u, u0, z0w, z1w)
        piece(u0, u1, z0w, h0)
        piece(u0, u1, h1, z1w)
        area -= (u1 - u0) * (h1 - h0)
        u = max(u, u1)
    piece(u, L, z0w, z1w)
    return m, area


def rework_walls(groups) -> list:
    """Every wall built here that an opening built here stands in, made again with its holes:
    [(group, mesh, qty)] — the masonry and plaster less the openings."""
    holes = [e["hole"] for g in groups for e in [(getattr(g, "ext", None) or {}).get(EXT) or {}]
             if e.get("hole") and not getattr(g, "hidden", False)]
    out = []
    for g in groups:
        e = (getattr(g, "ext", None) or {}).get(EXT) or {}
        if e.get("part") != "wall" or not e.get("seg") or getattr(g, "hidden", False):
            continue
        cut = _wall_holes(e, holes)
        if [list(c) for c in cut] == [list(c) for c in e.get("cut") or []]:
            continue
        m, area = wall_mesh(e, cut)
        out.append((g, m, [["ผนังก่อ (หักช่องเปิด)" if cut else "ผนังก่อ", "ตร.ม.", area],
                           ["ฉาบปูน 2 ด้าน", "ตร.ม.", 2 * area]], [list(c) for c in cut]))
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
    from core import wanic_building as B
    band = float(B.DEFAULT_SETTINGS.get("band", 0.10))
    wh = float(spec.get("wall_h") or 2.6)
    Lb = B.band_length(w, h, sill, typ in ("door", "door2"), band, wh)
    qty = [(dict(PARTS["opening"][2])[typ] + f" {w:.2f} × {h:.2f} ม.", "ชุด", 1), ("วงกบ", "ม.", 2 * h + (2 if typ not in ("door", "door2") else 1) * w),
           (f"เสาเอ็น-ทับหลัง ค.ส.ล. {band * 100:.0f} × {d * 100:.0f} ซม.", "ม.", Lb)]
    g1 = _group(m, name + " (วงกบ)", "opening", "opening", "ประตู-หน้าต่าง", COLOURS["frame"], spec, qty,
                [("หมายเหตุ", "เจาะช่องผนังที่สร้างด้วยแผงนี้ให้อัตโนมัติ (หักพื้นที่ผนังก่อ/ฉาบ)")])
    g1.ext[EXT]["hole"] = {"x": at[0], "y": at[1], "along_y": along_y, "w": w, "z0": z0, "h": h}
    g2 = _group(leaf, name + (" (บานประตู)" if typ in ("door", "door2") else " (บานกระจก)"), "opening",
                "door" if typ in ("door", "door2") else "window", "ประตู-หน้าต่าง",
                COLOURS["door"] if typ in ("door", "door2") else COLOURS["glass"], spec, [])
    return [g1, g2]


def _build_ceiling(spec, grid):
    """ฝ้าเพดาน over the whole grid at «ceil_h» (the types and their frames: wanic_building.CEILING_TYPES), the cornice
    round it; ฝ้าชายคา under the eaves (the overhang) at the wall plate."""
    from core.mesh import Mesh
    from core import wanic_building as B
    xs, ys, z = _need_grid(grid)
    fl = levels(spec, z)["floor"]
    t = spec.get("type", "cline")
    x0, x1, y0, y1 = xs[0], xs[-1], ys[0], ys[-1]
    m = Mesh()
    if t == "soffit":
        ov = float(spec.get("overhang") or 0.0)
        if ov <= 0:
            raise ValueError("ชายคายื่น 0 ม. — ไม่มีฝ้าชายคา")
        zc = fl + float(spec.get("level") or 3.0) - 0.01
        for a in ((x0 - ov, y0 - ov, x1 + ov, y0), (x0 - ov, y1, x1 + ov, y1 + ov), (x0 - ov, y0, x0, y1), (x1, y0, x1 + ov, y1)):
            _box(m, a[0], a[1], a[2], a[3], zc - 0.01, zc)
        A = (x1 - x0 + 2 * ov) * (y1 - y0 + 2 * ov) - (x1 - x0) * (y1 - y0)
        qty = [("ฝ้าชายคา ไฟเบอร์ซีเมนต์ (ระแนง/แผ่นเรียบ) พร้อมโครงคร่าว", "ตร.ม.", A)]
        name = f"ฝ้าชายคา ยื่น {ov:.2f} ม. ({A:,.2f} ตร.ม.)"
    else:
        zc = fl + float(spec.get("ceil_h") or 2.6)
        _box(m, x0, y0, x1, y1, zc - 0.01, zc)
        A = (x1 - x0) * (y1 - y0)
        nm, _code, frame, a_, b_ = B.CEILING_TYPES[t]
        qty = [(nm, "ตร.ม.", A), (B.CORNICE[0], "ม.", 2 * ((x1 - x0) + (y1 - y0)))]    # the item holds its frame
        name = f"{dict(PARTS['ceiling'][2])[t]} สูง {zc - fl:.2f} ม. ({A:,.2f} ตร.ม.)"
    return [_group(m, name, "ceiling", "ceiling", "ฝ้าเพดาน", (0.96, 0.96, 0.94), spec, qty)]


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
    # owner 1 Jan «โครงถักไม่มี · อะเส อื่น ๆ อีกหลายชุด»: the truss under the rafters, as the building panel's roof —
    # อะเส on the outer grid lines, and on every grid line across: ขื่อ, ดั้ง and ค้ำยัน from the king post to the rafters
    xs, ys, _z = _need_grid(grid)
    tm = Mesh()
    gx0, gx1, gy0, gy1 = xs[0], xs[-1], ys[0], ys[-1]
    wp = 0.10
    L_wp = 0.0
    for (a, b) in (((gx0, gy0), (gx1, gy0)), ((gx0, gy1), (gx1, gy1)), ((gx0, gy0), (gx0, gy1)), ((gx1, gy0), (gx1, gy1))):
        _box(tm, min(a[0], b[0]) - wp / 2, min(a[1], b[1]) - wp / 2, max(a[0], b[0]) + wp / 2, max(a[1], b[1]) + wp / 2,
             top - wp, top)
        L_wp += math.dist(a, b)
    L_tie = L_king = L_strut = 0.0
    n_truss = 0
    Wg = gy1 - gy0
    for xg in xs:
        if typ == "hip" and (xg - x0 < dh - 1e-6 or x1 - xg < dh - 1e-6):
            continue                                   # a hip's end bays have jack rafters, no full truss
        n_truss += 1
        _box(tm, xg - 0.025, gy0, xg + 0.025, gy1, top, top + 0.10)                      # ขื่อ (a pair of C)
        L_tie += Wg
        if typ == "shed":
            yk, hk = gy1, (gy1 - y0) * tn
        else:
            yk, hk = ym, (ym - y0) * tn
        _box(tm, xg - 0.04, yk - 0.04, xg + 0.04, yk + 0.04, top + 0.10, top + hk)        # ดั้ง
        L_king += max(hk - 0.10, 0.0)
        sides = ((gy0,) if typ == "shed" else (gy0, gy1))
        for ye in sides:                               # ค้ำยัน: the king post's foot to the rafter's middle
            ymid = (ye + yk) / 2
            zr = top + (abs(ymid - (y0 if ye == gy0 else y1))) * tn
            a_, b_ = (xg, yk, top + 0.10), (xg, ymid, zr - sec)
            _sloped(tm, a_, b_, 0.05)
            L_strut += math.dist(a_, b_)
    truss_qty = [("อะเส (เหล็กรูปพรรณ)", "ม.", L_wp), ("ขื่อ (เหล็กรูปพรรณ คู่)", "ม.", 2 * L_tie),
                 ("ดั้ง (เหล็กรูปพรรณ)", "ม.", L_king), ("ค้ำยัน (เหล็กรูปพรรณ)", "ม.", L_strut)]
    truss = _group(tm, f"โครงถัก อะเส ขื่อ ดั้ง ค้ำยัน ({n_truss} ชุด)", "roof_frame", "truss", "โครงหลังคา",
                   COLOURS["steel"], spec, truss_qty,
                   [("โครงถัก", f"{n_truss} ชุด ตามแนวกริด"), ("อะเส", f"{L_wp:.2f} ม. รอบนอก"), ("หมายเหตุ", NOT_DESIGNED)])
    name = f"โครงหลังคา{dict(PARTS['roof_frame'][2])[typ]} ชัน {math.degrees(pitch):.0f}° (จันทันห่าง {sp:.2f} ม.)"
    qty = [("จันทัน (เหล็กรูปพรรณ)", "ม.", L_r), ("แป (เหล็กรูปพรรณ)", "ม.", L_p)]
    if typ == "gable":
        qty.append(("อกไก่", "ม.", x1 - x0))
    elif typ == "hip":
        qty += [("อกไก่", "ม.", max(x1 - x0 - 2 * min(W / 2, (x1 - x0) / 2), 0.0)), ("ตะเฆ่", "ม.", L_h)]
    return [_group(m, name, "roof_frame", "rafter", "โครงหลังคา", COLOURS["steel"], spec, qty,
                   [("จันทัน", f"{rafters} ตัว"), ("แป", f"{purl} แนว"), ("หมายเหตุ", NOT_DESIGNED)]), truss]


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
        rake = math.hypot(W / 2 if typ == "gable" else W, rise)
        if typ == "gable":
            fas, gut = 2 * Lx + 4 * rake, 2 * Lx
        elif typ == "hip":
            fas = gut = 2 * (Lx + W)
        else:
            fas, gut = 2 * Lx + 2 * rake, Lx
        qty += [("เชิงชาย/ปั้นลม", "ม.", fas), ("รางน้ำชายคา", "ม.", gut),
                ("ท่อระบายน้ำฝน (ลงทุกมุมชายคาต่ำ)", "ท่อ", 4 if typ != "shed" else 2)]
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


# ---- to the calculation (owner 31 Dec «ทำปุ่มคำนวณโครงสร้าง») ------------------------------------------------------
ROOF_MAP = {"gable": "gable", "hip": "hip", "shed": "shed", "flat": "mini1"}


def pieces(scene) -> dict:
    """The newest spec of each part built here (not hidden): {part: spec}."""
    out = {}
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT)
        if e and not getattr(g, "hidden", False):
            out[e["part"]] = dict(e.get("spec") or {}, type=e.get("type"))
    return out


def deck_specs(scene) -> list:
    """Every deck built here (not hidden), once each: its spec — several sides, or parts of one."""
    out, seen = [], set()
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT)
        if not e or e.get("part") != "deck" or getattr(g, "hidden", False):
            continue
        sp = dict(e.get("spec") or {}, type=e.get("type"))
        key = (sp.get("type"), sp.get("deck_from"), sp.get("deck_to"), sp.get("deck_lvl"), sp.get("deck_L"))
        if key not in seen:
            seen.add(key)
            out.append(sp)
    return out


def to_building_data(scene) -> tuple:
    """The self-built set as the building panel's job — the calculation engine's own input: one room per bay of
    the newest grid, and the settings from the sizes the user chose (columns, beams, ground beams, slab, walls,
    levels, roof). → (data, [(what, the user's value, note)]); raises when there is no grid."""
    import copy
    from core import wanic_building as B
    gr = grids(scene)
    if not gr:
        raise ValueError("ยังไม่มีกริด — สร้างกริดในหน้า «กริด» ก่อน แล้วจึงคำนวณ")
    xs, ys, _z = gr[-1]
    pc = pieces(scene)
    d = B.default_data()
    s = copy.deepcopy(d["settings"])
    used = []

    allp = {}
    for g in getattr(scene, "groups", []) or []:
        e = (getattr(g, "ext", None) or {}).get(EXT)
        if e and not getattr(g, "hidden", False):
            allp.setdefault(e["part"], []).append(e.get("spec") or {})

    def take(part, key, skey, label, conv=float):
        vals = sorted({float(sp[key]) for sp in allp.get(part, []) if sp.get(key) not in (None, "")})
        if vals:
            # several sizes of one part: the largest, the safe side (owner 31 Dec) — the design then sizes it
            s[skey] = conv(vals[-1])
            used.append((label, f"{s[skey]:g}" if isinstance(s[skey], float) else str(s[skey]),
                         "จากชิ้นที่สร้างเอง" if len(vals) == 1 else
                         f"สร้างไว้ {len(vals)} ขนาด ({', '.join(f'{v:g}' for v in vals)}) — ใช้ขนาดใหญ่สุด (ด้านปลอดภัย)"))
    for part in ("column", "beam", "stump", "wall", "slab", "deck", "roof", "roof_frame", "pile", "footing"):
        if part in pc:
            sp = pc[part]
            for k in ("floor_lift", "foot_depth", "foot_t"):
                if sp.get(k) not in (None, ""):
                    s[{"floor_lift": "floor_lift", "foot_depth": "footing_depth", "foot_t": "footing_t"}[k]] = float(sp[k])
    take("column", "col_b", "col", "เสา (กว้าง)")
    take("column", "col_len", "floor_h", "ความสูงชั้น (เสาสูง)")
    take("beam", "b_b", "b_b", "คาน กว้าง")
    take("beam", "b_h", "b_h", "คาน ลึก")
    take("stump", "gb_b", "gb_b", "คานคอดิน กว้าง")
    take("stump", "gb_h", "gb_h", "คานคอดิน ลึก")
    take("stump", "stump_b", "stump", "ตอม่อ (กว้าง)")
    take("slab", "slab_t", "slab_t", "พื้น หนา")
    take("wall", "wall_t", "wall_t", "ผนัง หนา")
    roof = pc.get("roof") or pc.get("roof_frame")
    if roof:
        s["roof"] = ROOF_MAP.get(roof.get("type"), "hip")
        used.append(("หลังคา", B.ROOF_TYPES.get(s["roof"], s["roof"]),
                     "หลังคาแบนยังไม่มีในตัวคำนวณ — ใช้หลังคาเรียบ (เพิงลาดต่ำ) ที่ใกล้ที่สุด" if roof.get("type") == "flat"
                     else "จากชิ้นที่สร้างเอง"))
        for k, sk, lb in (("pitch", "pitch", "ความชันหลังคา (องศา)"), ("overhang", "overhang", "ชายคายื่น"),
                          ("rafter_sp", "rafter_sp", "จันทันห่าง"), ("purlin_sp", "purlin_sp", "แปห่าง")):
            if roof.get(k) not in (None, ""):
                s[sk] = float(roof[k])
                used.append((lb, f"{s[sk]:g}", "จากชิ้นที่สร้างเอง"))
    if pc.get("ceiling", {}).get("type") in B.CEILING_TYPES:
        s["ceiling_type"] = pc["ceiling"]["type"]
        used.append(("ฝ้าเพดาน", B.CEILING_TYPES[s["ceiling_type"]][0], "จากชิ้นที่สร้างเอง"))
    if "wall" in pc:
        s["walls"] = True
        s["inner_walls"] = pc["wall"].get("type") != "out"
    for k, lb in (("floor_lift", "ระดับพื้นชั้น 1 จากดินเดิม"), ("footing_depth", "ฐานรากลึก")):
        used.append((lb, f"{s[k]:g}", "จากชิ้นที่สร้างเอง" if any(k2 in sp for sp in pc.values()
                                                                for k2 in ("floor_lift", "foot_depth")) else "ค่าเริ่มต้น"))
    if "pile" in pc:
        used.append(("เสาเข็ม", f"{float(pc['pile'].get('pile_b') or 0):g} × ยาว {float(pc['pile'].get('pile_len') or 0):g}",
                     "จำนวนและขนาดเข็มต่อฐาน ออกแบบตามน้ำหนักจริงในรายการคำนวณ"))
    sl = pc.get("slab")
    floor_loads = {k: float(sl.get(k) or 0.0) for k in ("tile", "dl", "ll")} if sl else {}
    if floor_loads and any(floor_loads.values()):
        used.append(("น้ำหนักบนพื้น", f"กระเบื้อง {floor_loads['tile']:g} · คงที่อื่น {floor_loads['dl']:g} · "
                     f"จร {floor_loads['ll']:g} กก./ตร.ม.", "พื้นถ่ายลงคาน (ทางเดียว/สองทาง) → เสา → ฐานราก"))
    d["cant_decks"] = []
    for dk in deck_specs(scene):
        a_, b_ = int(float(dk.get("deck_from") or 0)), int(float(dk.get("deck_to") or 0))
        x0, y0, w, dr = deck_edge(xs, ys, dk.get("type", "y0"), a_, b_)
        lvl = int(round(float(dk.get("deck_lvl") or 0)))
        loads = {k: float(dk.get("dk_" + k, dk.get(k)) or 0.0) for k in ("tile", "dl", "ll")}
        d["cant_decks"].append({"level": lvl, "x": x0, "y": y0, "w": w, "dir": dr, "L": float(dk["deck_L"]),
                                "name": "พื้นยื่นบนคานยื่น", "loads": loads})
        used.append(("คานยื่น+พื้นยื่น", f"{dict(PARTS['deck'][2]).get(dk.get('type'), '')} ยื่น {float(dk['deck_L']):g} ม. · "
                     f"กระเบื้อง {loads['tile']:g} · คงที่อื่น {loads['dl']:g} · จร {loads['ll']:g} กก./ตร.ม.",
                     ("" if not (a_ or b_) else f"ช่อง {a_ or 1}–{b_ or 'สุดท้าย'} · ")
                     + "พื้น → คานยื่น + คานหลัก + คานขอบ → เสา → ฐานราก"))
    if not d["cant_decks"]:
        d.pop("cant_decks")
    s["carport"] = "none"                     # what the user built, nothing added (no car-port question on build)
    d["settings"] = s
    rooms = []
    k = 1
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            rooms.append({"id": k, "name": f"ห้อง {B.axis_name(j)}{i + 1}", "x": xs[i], "y": ys[j],
                          "w": xs[i + 1] - xs[i], "d": ys[j + 1] - ys[j]})
            if floor_loads and any(floor_loads.values()):
                rooms[-1]["loads"] = dict(floor_loads)
            k += 1
    d["floors"][0]["rooms"] = rooms
    d["selfbuild"] = {"xs": xs, "ys": ys}
    return d, used
