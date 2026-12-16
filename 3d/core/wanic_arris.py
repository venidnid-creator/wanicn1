"""งานฉาบปูนโครงสร้างและจับเซี้ยม (owner, 16 Dec «เพิ่มวัสดุในการจับเซี้ยม จับเหลี่ยมเสา ให้มีใน BOQ
ด้วย ประมาณ 3 เซ็นติเมตร ตามมาตรฐาน»).

จับเซี้ยม = set the straight edge of a corner before plastering (มุมเสา มุมขอบหน้าต่าง มุมวงกบประตู):
a galvanised corner bead (เหล็กเซี้ยมกันมุมฉาบ) on the arris and a mortar strip about 3 cm wide on each
side of it.  ว480 2.3.1.2 prices «ฉาบปูนโครงสร้าง เสา คาน (รวมงานขับเซี้ยม)» per ตร.ม., so the labour is in
the structure-plaster lines (the column and beam faces and the opening reveals) and the edge lines carry
only their material.

Everything here is measured from the model: the column faces the walls leave bare, the beam faces above
the walls, the opening reveals, the column arrises and the opening edges on both wall faces.
"""
from __future__ import annotations

import math

EDGE_W = 0.03            #: ปูนจับเซี้ยม กว้างด้านละ 3 ซม. (the owner, «ประมาณ 3 เซ็นติเมตร»)
BEAD = "เหล็กเซี้ยมกันมุมฉาบ (Corner Bead) กัลวาไนซ์ ยาว 2.40 ม."
BEAD_PVC = "เซี้ยมกันมุมฉาบ PVC ยาว 2.40 ม."
BEAD_WASTE = 5.0         #: % — 2.40 m lengths cut to the edges
READY = "ปูนฉาบสำเร็จรูปสำหรับจับเซี้ยม (ต่อ กก.)"
MORTAR_KG_M3 = 1700.0    #: ปูนฉาบผสมน้ำแล้ว ≈ 1,700 กก./ลบ.ม.
#: วิธีจับเซี้ยม (คลิปของเจ้าของ 16 Dec: ปูนล้วนขึงเอ็น · เซี้ยมสำเร็จรูป PVC หรือโลหะ · ปูนจับเซี้ยมสำเร็จรูป)
METHODS = {"steel": ("เหล็กเซี้ยมกันมุม", BEAD), "pvc": ("เซี้ยม PVC", BEAD_PVC),
           "mortar": ("ปูนล้วน (ขึงเอ็นตั้งสัน)", "")}
MORTARS = {"site": "ปูนฉาบผสมเอง", "ready": "ปูนฉาบสำเร็จรูปสำหรับจับเซี้ยม"}


def edge_rate(s, prices, pp, po=0.015) -> tuple:
    """(บาท/ม., Thai text of the make-up, basis) of one metre of จับเซี้ยม by the chosen method."""
    meth = (s or {}).get("edge_bead") or "steel"
    meth = meth if meth in METHODS else "steel"
    mor = (s or {}).get("edge_mortar") or "site"
    mor = mor if mor in MORTARS else "site"
    name, key = METHODS[meth]
    t = max(float(po or 0.015), 0.01)
    bead = float(prices.get(key) or 0.0) * (1 + BEAD_WASTE / 100.0) if key else 0.0
    if mor == "ready":
        kg = 2 * EDGE_W * t * MORTAR_KG_M3
        mortar = kg * float(prices.get(READY) or 0.0)
        mtxt = f"{MORTARS[mor]} {kg:.2f} กก./ม."
    else:
        mortar = pp * 2 * EDGE_W * (t / 0.015)
        mtxt = f"{MORTARS[mor]} 2 × {EDGE_W:g} ม. = {2 * EDGE_W:g} ตร.ม./ม."
    text = (f"{name} + {MORTARS[mor]}" if key else f"{name} ด้วย{MORTARS[mor]}")
    basis = (f"ความยาวมุม × ({name} 1 ม. เผื่อ {BEAD_WASTE:g}% + " if key else "ความยาวมุม × (") \
        + mtxt + ")"
    return bead + mortar, text, basis


def _dirs(E, c, tol=0.06):
    """Unit directions of the walls that meet column ``c`` on its floor."""
    out = []
    x, y = float(c["x"]), float(c["y"])
    for wl in E["walls"]:
        if wl["floor"] != c["floor"]:
            continue
        (x0, y0), (x1, y1) = wl["p0"], wl["p1"]
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-6:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        t = (x - x0) * ux + (y - y0) * uy
        off = abs((x - x0) * uy - (y - y0) * ux)
        if off > tol or t < -tol or t > L + tol:
            continue
        if t > tol:
            out.append(((-ux, -uy), wl))
        if t < L - tol:
            out.append(((ux, uy), wl))
    return out


def _arrises(dirs, flush: bool) -> int:
    """Outside corners of a column: all four when it stands proud of the walls, else by the walls."""
    if not flush:
        return 4
    n = len(dirs)
    if n == 0:
        return 4
    if n == 1:
        return 2
    if n == 2:
        (a, _), (b, _) = dirs
        return 0 if a[0] * b[0] + a[1] * b[1] < -0.5 else 1
    return 0


def quantities(E, s, B) -> dict:
    """{"col_int","col_ext","beam_int","beam_ext","reveal": ตร.ม., "col_edge","open_edge": ม.}."""
    lib, H, n = E["lib"], float(E["H"]), int(E["n"])
    q = dict(col_int=0.0, col_ext=0.0, beam_int=0.0, beam_ext=0.0, reveal=0.0,
             col_edge=0.0, open_edge=0.0)
    if not s.get("walls"):
        return q
    for c in E["columns"]:
        b = float(lib[c["mark"]]["b"])
        above = "RB1" if c["floor"] == n - 1 else "B1"
        h = max(float(c["z1"]) - float(c["z0"]) - float(lib[above]["h"]), 0.0)
        if h <= 0:
            continue
        d = _dirs(E, c)
        ext = any(wl.get("exterior") for _u, wl in d) or not d
        tw = max((B.wall_spec(s, bool(wl.get("exterior")))["t"] for _u, wl in d), default=0.0)
        bare = max(4 * b - len(d) * min(tw, b), 0.0) * h
        if ext and d:                       # the outer face and its sides outside, the rest inside
            q["col_ext"] += bare / 2
            q["col_int"] += bare / 2
        elif ext:                           # a free-standing post (porch, car port)
            q["col_ext"] += bare
        else:
            q["col_int"] += bare
        q["col_edge"] += _arrises(d, tw >= b - 1e-6) * h
    col_b = float(lib["C1"]["b"])
    for wl in E["walls"]:
        bh = float(lib[wl["beam"]]["h"])
        face = max(float(wl["L"]) - col_b, 0.0) * bh
        if wl.get("exterior"):
            q["beam_ext"] += face
            q["beam_int"] += face
        else:
            q["beam_int"] += 2 * face
        T = B.wall_spec(s, bool(wl.get("exterior")))["T"]
        for op in wl["openings"]:
            w, h, _sill = B.opening_size(op, s)
            door = _sill <= 0.05
            per = (2 * h + w) if door else 2 * (h + w)
            q["reveal"] += per * T
            q["open_edge"] += 2 * per       # both wall faces
    return q
